# Bench recordings of 9 December 2026 — encoder + AltIMU-10 v6

Firmware v2 (`Arduino/galileo_to_arduino_imu`), IMU mode, 200 Hz, gyroscope ±1000 °/s, accelerometer ±8 g, web app
Pendulum IMU. No lost sample, no I²C error. The AltIMU is 66 mm from the axis (ruler); its housing was straightened
before these recordings (rotation axis 0.4° from the z axis of the board).

## Recordings

| File | Content |
|---|---|
| `pendulum_imu_2026-12-09_10-33-17.csv` | 917 s. Still positions, each 17–29 s, bar blocked: hanging (0°), +85°, −85°, −174°, +149°. Then motion by hand with full turns (172–227 s), release at 176° (227.4 s, not marked in the file), free oscillation until rest (≈ 514 s), rest until the end. |
| `pendulum_imu_2026-12-09_10-53-35.csv` | 238 s. Rest, then 8 full turns alternately in both directions, with a rest of about 20 s hanging between turns. Used for the gyro scale. |

Raw columns: see [`doc/serial_protocol.md`](../../doc/serial_protocol.md) and [`python/README.md`](../../python/README.md)
(`t_s`, `theta_enc_deg`, `gx_dps`… `az_g`, magnetometer, pressure).

## Processed data

### With the encoder as reference: `*_estimates.csv`, `*_calibration.txt`, `*_angle_estimators.png`

```
python python/analyze_imu.py data/2026-12-09/pendulum_imu_2026-12-09_10-33-17.csv --free 227.4 --out ...
python python/analyze_imu.py data/2026-12-09/pendulum_imu_2026-12-09_10-53-35.csv --out ...
```

One row per sample (encoder time base). Columns: `t_s`, `phase` (`rest`, `hand`, `free`), `theta_enc_deg`,
`acc_tan_g`, `acc_rad_g` (calibrated accelerometer), the angle estimates `theta_gyro_int_deg`, `theta_acc_deg`,
`theta_acc_comp_deg`, `theta_complementary_deg` (P, τ = 1 s), `theta_complementary_pi_deg` (PI, τ = 1 s, ζ = 1),
`theta_kalman_deg`, `bias_pi_dps`, the angular velocities `omega_*_dps`, `gyro_residual_bias_dps`, and the errors
against the encoder `err_*_deg` (wrapped to ±180°).

### Without the encoder: `*_no_encoder.csv`, `calibration_no_encoder.json`

```
python python/calibrate_no_encoder.py data/2026-12-09/pendulum_imu_2026-12-09_10-33-17.csv \
       --turns data/2026-12-09/pendulum_imu_2026-12-09_10-53-35.csv --r-mm 66 --free 227.4 --out ...
```

Calibration from the still positions (gyro bias, accelerometer gains and offsets, rotation axis) and from the
full turns (gyro scale), r from the ruler; the encoder is used only to compute the errors. Columns: `t_s`, `phase`
(`still`, `hand`, `free`, `motion`), `theta_enc_deg`, `omega_dps`, `alpha_dps2`, `theta_acc_comp_deg`,
`theta_p_deg` (P, τ = 1 s), `theta_pi_deg` (PI, τ = 1 s, ζ = 1), `bias_pi_dps`, `err_acc_comp_deg`, `err_p_deg`,
`err_pi_deg`. The IMU columns are aligned with the encoder with the delay found by correlation (≈ 3 ms).

## Results (RMS error against the encoder, °)

Recording 10-33-17:

| | by hand | free oscillation |
|---|---|---|
| calibrated with the encoder, P | 0.125 | 0.082 |
| calibrated with the encoder, PI | 0.131 | 0.083 |
| calibrated without the encoder, P | 0.213 | 0.103 |
| calibrated without the encoder, PI | 0.222 | 0.106 |

| Parameter | without encoder | with encoder |
|---|---|---|
| gyro bias z at power-up | 0.460 °/s | 0.460 °/s (0.36 °/s on 8 December) |
| gyro scale | 1.0045 ± 0.0003 (8 turns) | 1.0050 |
| accelerometer x: offset, gain | +15.9 mg, 1.0113 | +14.5 mg, 1.0110 |
| accelerometer y: offset, gain | −23.1 mg, 1.0025 | −23.2 mg, 1.0029 |
| r | 66 mm (ruler) | 65.0 mm |

![No encoder vs encoder](no_encoder_vs_encoder.png)

Observations: at ±85° the difference between IMU and encoder changes sign in both calibrations (±0.1 to 0.4°), and
between the turns the hanging rest angles differ by up to 0.2°: possibly a small twist between the bar and the
encoder shaft when the torque is large or after a turn (hypothesis, not checked).
