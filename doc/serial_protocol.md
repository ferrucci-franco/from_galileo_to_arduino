# Serial protocol — firmware `galileo_to_arduino_imu` (v2)

This document is the contract between the Arduino firmware
([`Arduino/galileo_to_arduino_imu`](../Arduino/galileo_to_arduino_imu/)), the web application
[Pendulum IMU](https://ferrucci-lab.com/pendulum-imu/) and the Python tools in [`python/`](../python/).

## 1. Overview

| Item | Value |
|---|---|
| Link | USB serial, **115200 baud, 8N1**, no flow control |
| Boards | Arduino UNO R3 (bench design), Arduino Mega 2560 (some benches; same pins, same code) |
| Reset | Opening the port resets the board (DTR auto-reset): it always starts in **mode 0** |
| Mode 0 (default, "TP") | ASCII, 50 Hz, identical to firmware v1 — the lab session TP_GALILEE_v02 and the app [Pendulum Analyser](https://ferrucci-lab.com/pendulum/) work unchanged |
| Mode 1 ("IMU") | Binary frames, 50/100/200 Hz, raw encoder counts + raw AltIMU-10 v6 data; entered only on request (`#IMU`) |
| Commands | ASCII lines from the PC, starting with `#`, ending with `\n` (a `\r` is ignored), at most 40 characters, case-insensitive |

The PC never needs to send anything in mode 0: a program that only reads (the TP app) sees exactly the
firmware v1 output.

## 2. Mode 0 — ASCII (default)

Every 20 ms the board sends one line:

```
Time: 1234 ms, Angle: -12.3\r\n
```

- `Time`: tick counter × 20 ms since the last reset.
- `Angle`: encoder angle in degrees, one decimal, `counts × 360 / (4 × CPR)`, CPR = 1000.

Replies to commands are ASCII lines that start with `#` (data lines start with `Time:`), for example
`#OK CFG rate=200 gyro=1000 acc=8 mag=4 cpr=1000 imu=7 mode=0`.

## 3. Commands

| Command | Mode | Reply | Effect |
|---|---|---|---|
| `#VER` | 0, 1 | `#OK VER galileo_to_arduino_imu 2.0 board=MEGA2560 cpr=1000` | Firmware identification (`board=UNO` on an UNO) |
| `#GET` | 0, 1 | `#OK CFG rate=… gyro=… acc=… mag=… cpr=… imu=… mode=…` | Current configuration; `imu` = bit mask of the sensors found (see §6) |
| `#CFG RATE <Hz>` | 0, 1 | `#OK CFG …` or `#ERR …` | Sampling rate of mode 1: **50, 100, 200** |
| `#CFG GYRO <dps>` | 0, 1 | idem | Gyroscope full scale: **125, 250, 500, 1000, 2000** °/s |
| `#CFG ACC <g>` | 0, 1 | idem | Accelerometer full scale: **2, 4, 8, 16** g |
| `#CFG MAG <gauss>` | 0, 1 | idem | Magnetometer full scale: **4, 8, 12, 16** gauss |
| `#IMU` | 0 | `#OK IMU` then binary frames, or `#ERR NO_IMU` | Probes the AltIMU-10 v6 on I²C, configures it and enters mode 1. Without the LSM6DSO the board stays in mode 0 |
| `#STOP` | 1 | `#OK STOP` (text frame), then ASCII lines | Back to mode 0 |
| `#ZERO` | 0, 1 | `#OK ZERO` | Sets the encoder count to 0 (same as the push button) |

Any other line gives `#ERR UNKNOWN`; a value outside the list gives `#ERR VALUE` and changes nothing.

Defaults after each reset: `rate=200 gyro=1000 acc=8 mag=4`. The configuration is not stored in EEPROM.

In mode 1 the replies are sent as **text frames** (type `0x10`, §4), never as raw ASCII, so that the PC needs
only one parser.

## 4. Mode 1 — binary frames

All frames have the same envelope; multi-byte numbers are **little-endian**:

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | Sync `0xA5 0x5A` |
| 2 | 1 | Type |
| 3 | 1 | `len` = payload length in bytes |
| 4 | len | Payload |
| 4 + len | 2 | CRC-16/CCITT-FALSE of bytes 2 … 3+len (type, len, payload): polynomial 0x1021, initial value 0xFFFF, no reflection, no final XOR (check value of `"123456789"` = `0x29B1`) |

The receiver searches for the sync bytes, checks `len` against the type and the CRC, and resynchronises on the
next `0xA5 0x5A` after any error.

### Type `0x01` — fast sample (len 22, frame 28 bytes), every sampling period

| Offset in payload | Type | Field |
|---|---|---|
| 0 | u8 | `seq`: sample counter, +1 at every timer tick (mod 256); a gap means lost samples |
| 1 | u8 | `flags` (below) |
| 2 | u32 | `t_us`: `micros()` latched in the timer interrupt, together with the encoder count |
| 6 | i32 | `enc`: encoder count (4 counts per line, `4 × CPR` per turn) |
| 10 | 3 × i16 | `gx, gy, gz`: LSM6DSO gyroscope, raw |
| 16 | 3 × i16 | `ax, ay, az`: LSM6DSO accelerometer, raw |

`flags`: bit 0 = push button pressed (the count was reset); bit 1 = I²C read error (IMU values repeat the
last good sample); bits 4–7 = `cfg_id` of the configuration in force (§5).

### Type `0x02` — slow sample (len 18, frame 24 bytes), after every 10th fast frame

| Offset | Type | Field |
|---|---|---|
| 0 | u8 | `seq` of the fast frame it follows |
| 1 | u8 | `flags`: bits 4–7 = `cfg_id`; bit 2 = no magnetometer; bit 3 = no barometer; bit 1 = I²C error |
| 2 | u32 | `t_us` at the end of the reading |
| 6 | 3 × i16 | `mx, my, mz`: LIS3MDL magnetometer, raw |
| 12 | i32 | `p`: LPS22DF pressure, raw (24-bit value, sign-extended) |
| 16 | i16 | `temp`: LPS22DF temperature, raw |

### Type `0x03` — configuration (len 16, frame 22 bytes)

Sent when mode 1 starts and after every accepted `#CFG`.

| Offset | Type | Field |
|---|---|---|
| 0 | u8 | `cfg_id` (0–15, +1 at every change) |
| 1 | u8 | firmware major (2) |
| 2 | u8 | firmware minor (0) |
| 3 | u8 | `imu` mask: bit 0 LSM6DSO, bit 1 LIS3MDL, bit 2 LPS22DF |
| 4 | u16 | sampling rate (Hz) |
| 6 | u16 | LSM6DSO output data rate (Hz): 104, 208 or 416 (about 2 × the sampling rate) |
| 8 | u16 | gyroscope full scale (°/s) |
| 10 | u8 | accelerometer full scale (g) |
| 11 | u8 | magnetometer full scale (gauss) |
| 12 | u16 | encoder CPR |
| 14 | u8 | slow-frame divider (10) |
| 15 | u8 | reserved (0) |

### Type `0x10` — text (len 1–60)

ASCII reply to a command, same text as in mode 0 (`#OK …`, `#ERR …`).

## 5. From raw values to physical units

Each sample carries `cfg_id`: always apply the scale factors of the configuration frame with the same `cfg_id`.

| Quantity | Conversion |
|---|---|
| Encoder angle | `θ [°] = enc × 360 / (4 × CPR)` |
| Gyroscope | `ω [°/s] = raw × S_g`; S_g = 4.375, 8.75, 17.5, 35, 70 m°/s per LSB for 125, 250, 500, 1000, 2000 °/s |
| Accelerometer | `a [g] = raw × S_a`; S_a = 0.061, 0.122, 0.244, 0.488 mg per LSB for 2, 4, 8, 16 g |
| Magnetometer | `B [gauss] = raw / S_m`; S_m = 6842, 3421, 2281, 1711 LSB per gauss for 4, 8, 12, 16 gauss |
| Pressure | `p [hPa] = raw / 4096` |
| Temperature | `T [°C] = raw / 100` |
| Time | `t [s] = t_us × 1e-6`, unwrapped (it wraps every 71.6 min) |

Sensitivities: LSM6DSO, LIS3MDL and LPS22DF datasheets (STMicroelectronics).

## 6. Sensors and their configuration (AltIMU-10 v6, Pololu #2863)

| Sensor | I²C address | WHO_AM_I | Setting in mode 1 |
|---|---|---|---|
| LSM6DSO (gyro + accel) | 0x6B | 0x6C | CTRL3_C = BDU + IF_INC; ODR 104/208/416 Hz for 50/100/200 Hz sampling |
| LIS3MDL (magnetometer) | 0x1E | 0x3D | Ultra-high performance X, Y, Z; 80 Hz; continuous; BDU |
| LPS22DF (barometer) | 0x5D | 0xB4 | 50 Hz, 4 averages; register auto-increment |

The board only needs the LSM6DSO to enter mode 1; the other two are optional (flags in the slow frame).

## 7. Bandwidth

At 115200 baud, 8N1: 11 520 bytes/s.

| Rate | Fast frames | Slow frames | Total | Load |
|---|---|---|---|---|
| 50 Hz | 1 400 B/s | 120 B/s | 1 520 B/s | 13 % |
| 100 Hz | 2 800 B/s | 240 B/s | 3 040 B/s | 26 % |
| 200 Hz | 5 600 B/s | 480 B/s | 6 080 B/s | 53 % |

## 8. Timing

- A Timer1 interrupt at the sampling rate increments `seq` and latches the encoder count and `micros()`.
- The main loop then reads the LSM6DSO (12 bytes at 400 kHz, < 0.5 ms) and sends the frame; the IMU sample is the
  last one produced by the sensor, at most one ODR period (2.4 ms at 200 Hz) older than `t_us`. This small, almost
  constant delay is estimated on the PC (cross-correlation with the encoder, see `python/`).
- If the loop has not sent a sample when the next tick comes, that sample is lost and `seq` shows the gap.
- The 7-segment display is refreshed at 10 Hz in mode 1.

## 9. Example session

```
PC  → #GET
Arduino → #OK CFG rate=200 gyro=1000 acc=8 mag=4 cpr=1000 imu=0 mode=0
PC  → #CFG GYRO 500
Arduino → #OK CFG rate=200 gyro=500 acc=8 mag=4 cpr=1000 imu=0 mode=0
PC  → #IMU
Arduino → #OK IMU
Arduino → [0x03 config] [0x01 fast] [0x01 fast] … [0x01 fast] [0x02 slow] …
PC  → #STOP
Arduino → [0x10 "#OK STOP"]
Arduino → Time: 4520 ms, Angle: 3.1   (ASCII again)
```
