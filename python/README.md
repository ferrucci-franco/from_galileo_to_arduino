# Python tools — encoder + AltIMU-10 v6

Tools for the bench with the AltIMU-10 v6 (firmware [`Arduino/galileo_to_arduino_imu`](../Arduino/galileo_to_arduino_imu/),
protocol [`doc/serial_protocol.md`](../doc/serial_protocol.md)). The encoder (4000 counts per turn, no drift) is the
reference against which the IMU is calibrated and the angle estimators are scored.

| File | Role |
|---|---|
| `galileo_imu/protocol.py` | CRC-16, frames (encoder and decoder), incremental stream parser (ASCII mode 0 and binary mode 1) |
| `galileo_imu/record.py` | Samples → table in physical units; CSV format shared with the web app |
| `galileo_imu/simulate.py` | Synthetic recording (pendulum + encoder + IMU), byte-identical to the firmware: tests without hardware |
| `galileo_imu/estimators.py` | Calibration of the IMU against the encoder; angle and angular-velocity estimators |
| `acquire_imu.py` | Records the bench from Python (pyserial) and saves the CSV |
| `analyze_imu.py` | Calibration + comparison of the estimators on a CSV (or on a simulated recording) |
| `tests/test_protocol.py` | Tests (`python -m pytest python/tests`) |

The first-generation scripts (PyQt GUI, analysis of the angle only) are in [`../v00_python/`](../v00_python/).

## Installation

```
pip install numpy scipy pandas matplotlib pyserial pytest
```

## Recording

Either with the web app [Pendulum IMU](https://ferrucci-lab.com/pendulum-imu/) (Chrome or Edge, button
*Enregistrer le CSV*), or from Python:

```
python acquire_imu.py --list
python acquire_imu.py --port COM5 --seconds 60 --rate 200 --gyro 1000 --acc 8 -o recording.csv
```

Protocol of a recording:

1. **Rest, 3–5 s**: gyroscope bias and direction of gravity (the pendulum hanging, θ ≈ 0).
2. **Motion by hand, 20–30 s**: rich excitation, used to calibrate the IMU against the encoder (axis, sign,
   scale factor, delay, distance r from the axis). No knocks on the rod (vibration, flexion), no full turns
   (the IMU cable).
3. **Release**: bring the pendulum to about 90°, hold it, release it, let it swing. Free oscillation: validation
   of the estimators with the parameters fixed in phase 2, and data for the physics (period, damping, friction).

In the web app, *Marquer le lâcher* writes the release time in the CSV (`release_s`), which `analyze_imu.py`
uses to separate the two phases.

## Analysis

```
python analyze_imu.py recording.csv            # or --free 23.5 to give the release time
python analyze_imu.py --simulate               # synthetic recording: the true angle is known
```

It prints the calibration and the RMS errors of each estimator, and writes figures (PNG), the estimates (CSV)
and the calibration in `results/`.

### Calibration (encoder as reference)

| Parameter | Method |
|---|---|
| Gyroscope bias (3 axes) | Mean over the rest at the beginning |
| Axis of the pendulum and sign | Gyroscope axis best correlated with dθ/dt of the encoder |
| Delay of the IMU sample | Least squares between the gyroscope and dθ/dt over a 0.1 ms grid of delays |
| Scale factor | Least squares gyroscope = k · dθ/dt |
| Accelerometer axes | Radial: carries gravity at rest; tangential: the third axis, sign against sin θ |
| Distance r axis–sensor | Least squares on f_t = r·θ'' + g·sin θ and f_r = −r·θ'² − g·cos θ |
| Mounting angle | Accelerometer angle minus encoder angle at rest |

### Estimators

| Estimator | Idea | Weak point |
|---|---|---|
| Gyroscope integration | θ = θ₀ + ∫ω dt | Drifts with any residual bias or scale error |
| Accelerometer tilt | Angle of gravity in the sensor plane | Wrong as soon as the pendulum accelerates (centripetal and tangential accelerations) |
| Compensated tilt | Same, after removing r·θ'² and r·θ'' computed from the gyroscope | Needs r; noise of θ'' |
| Complementary filter | Gyroscope at high frequency, compensated tilt at low frequency (time constant τ) | Choice of τ |
| Kalman filter (IMU only) | State [θ, bias], gyroscope as input, compensated tilt as measurement | Choice of the noise variances |
| Encoder + gyroscope (Kalman + RTS smoother) | State [θ, θ', bias]; encoder angle and gyroscope rate as measurements | Uses the encoder: an estimator of θ', not an IMU-only estimator |

### Results on a simulated recording (`--simulate`, 200 Hz, ±1000 °/s, ±8 g)

RMS error against the true values:

| Angle (°) | by hand | free oscillation |
|---|---|---|
| encoder (quantisation 0.09°) | 0.054 | 0.052 |
| gyroscope integration | 0.076 | 0.132 |
| accelerometer tilt | 25.7 | 3.57 |
| compensated tilt | 0.31 | 0.16 |
| complementary filter (τ = 1 s) | 0.038 | 0.034 |
| Kalman (IMU only) | 0.046 | 0.032 |

| Angular velocity (°/s) | by hand | free oscillation |
|---|---|---|
| encoder, finite difference | 3.54 | 3.70 |
| encoder, Savitzky–Golay | 0.99 | 0.99 |
| gyroscope (calibrated) | 0.51 | 0.37 |

The simulation recovers the parameters it was given: bias (0.6, −0.4, 0.9) °/s, scale factor 1.012, delay 1.5 ms
(mean of the age of the IMU sample), r = 50 mm, mounting angle 1.5°. On the real bench the numbers will differ;
the method is the same.

![Angle estimators on a simulated recording](../media/python_imu/angle_estimators.png)
![Angular velocity near a turning point](../media/python_imu/angular_velocity_zoom.png)
