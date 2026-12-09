# Python tools — encoder + AltIMU-10 v6

Tools for the bench with the AltIMU-10 v6 (firmware [`Arduino/galileo_to_arduino_imu`](../Arduino/galileo_to_arduino_imu/),
protocol [`doc/serial_protocol.md`](../doc/serial_protocol.md)). The encoder (4000 counts per turn, no drift) is the
reference against which the IMU is calibrated and the angle estimators are scored.

| File | Role |
|---|---|
| `galileo_imu/protocol.py` | CRC-16, frames (encoder and decoder), incremental stream parser (ASCII mode 0 and binary mode 1) |
| `galileo_imu/record.py` | Samples → table in physical units; CSV format shared with the web app |
| `galileo_imu/simulate.py` | Synthetic recording (pendulum + encoder + IMU), byte-identical to the firmware: tests without hardware |
| `galileo_imu/estimators.py` | Calibration of the IMU against the encoder; angle and angular-velocity estimators (P and PI complementary filters, Kalman) |
| `galileo_imu/selfcal.py` | Calibration of the IMU **without** the encoder (still positions + full turns), as on a robot |
| `acquire_imu.py` | Records the bench from Python (pyserial) and saves the CSV |
| `analyze_imu.py` | Calibration + comparison of the estimators on a CSV (or on a simulated recording) |
| `calibrate_no_encoder.py` | Calibration without the encoder, then the error of the estimates against the encoder |
| `tests/` | Tests (`python -m pytest python/tests`) |

Recordings of the bench and their processed data: [`../data/`](../data/).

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
python analyze_imu.py recording.csv --mode all # also the offline (non-causal) estimators
```

**Causality.** By default (`--mode causal`) every estimator can run in real time: the value at sample k uses
only samples ≤ k. The IMU sample is a few ms older than the encoder latch (delay found by the calibration); this
latency is compensated causally by prediction, θ + τ·ω for the angles and ω + τ·θ'' for the rate (θ'': causal
derivative of ω, parabola through the last 40 ms). `--mode all` adds the offline estimators, which use future
samples: compensated tilt with a centred derivative of ω, central difference and centred Savitzky–Golay
derivative of the encoder, Kalman + RTS smoother. The calibration is an offline fit in both modes (done once,
like the auto-tune of the web app).

It prints the calibration and the RMS errors of each estimator, and writes in `results/`: figures (PNG),
`calibration.txt`, and `estimates.csv`, the processed data (one row per sample, on the encoder time base):

| Column | Content |
|---|---|
| `t_s`, `phase` | time (s); `rest`, `hand` (before the release) or `free` (after) |
| `theta_enc_deg` | encoder angle (reference) |
| `acc_tan_g`, `acc_rad_g` | calibrated specific force, tangential and radial (g), as measured (≈ 3 ms behind the encoder) |
| `theta_gyro_int_deg`, `theta_acc_deg`, `theta_acc_comp_deg`, `theta_complementary_deg`, `theta_complementary_pi_deg`, `theta_kalman_deg` | angle estimates with the IMU only (causal) |
| `bias_pi_dps` | gyro bias estimated by the PI filter (what remains after the bias measured at rest) |
| `omega_enc_diff_dps` | θ' from the encoder, backward difference (θ<sub>k</sub> − θ<sub>k−1</sub>)/dt |
| `omega_enc_savgol_dps` | θ' from the encoder, causal Savitzky–Golay: parabola through the last 13 samples (60 ms), slope at the newest one |
| `omega_gyro_dps` | θ' from the calibrated gyroscope, latency compensated (ω + τ·θ'') |
| `omega_enc_gyro_kf_dps`, `gyro_residual_bias_dps` | θ' from the encoder + gyroscope fusion (forward Kalman filter, state [θ, θ', b]), and its residual gyro bias |
| `omega_ref_dps` | reference for scoring the rates: centred Savitzky–Golay derivative of the encoder (offline; not an estimator) |
| `err_gyro_int_deg` … `err_kalman_deg` | error of each angle estimate against the encoder (or the true angle in simulation), wrapped to ±180° |
| `err_omega_*` | error of each rate estimate against `omega_ref_dps` (or the true rate in simulation) |
| `--mode all` only: `theta_acc_comp_centred_deg`, `omega_enc_central_diff_dps`, `omega_enc_savgol_centred_dps`, `omega_enc_gyro_rts_dps` and their errors | offline estimators: compensated tilt with a centred derivative of ω, central difference, centred Savitzky–Golay (13 samples), Kalman + RTS smoother |

Options: `--tau` (time constant of the complementary filters, default 1 s), `--zeta` (damping of the PI, default 1:
K<sub>p</sub> = 1/τ, K<sub>i</sub> = (K<sub>p</sub>/2ζ)²), `--keep-bias` (do not remove the gyro bias measured at rest,
as if it had not been measured: shows the permanent error b·τ of the P filter and the bias estimate of the PI).

### Calibration (encoder as reference)

| Parameter | Method |
|---|---|
| Gyroscope bias (3 axes) | Mean over the rest at the beginning |
| Axis of the pendulum and sign | Gyroscope axis best correlated with dθ/dt of the encoder |
| Delay of the IMU sample | Least squares between the gyroscope and dθ/dt over a 0.1 ms grid of delays |
| Scale factor | Least squares gyroscope = k · dθ/dt |
| Accelerometer axes | Radial: carries gravity at rest; tangential: the third axis, sign against sin θ |
| Distance r axis–sensor, accelerometer gains, offsets, cross terms, mounting angle | Model [f_t, f_r]measured = M·[f_t, f_r] + b with f_t = r·θ'' + g·sin θ and f_r = −r·θ'² − g·cos θ. For a given r, M (2×2) and b by linear least squares; r minimises the residual. One robust pass discards outliers (knocks). |

The accelerometer errors must be in the model: without M and b, a gain or offset error of a few % (within the
LSM6DSO tolerances) is taken by the centripetal term r·θ'², which is always positive, and r comes out too large
(on the bench: 70 to 89 mm depending on the data, instead of 66 mm measured with a ruler).

### Estimators

| Estimator | Idea | Weak point |
|---|---|---|
| Gyroscope integration | θ = θ₀ + ∫ω dt | Drifts with any residual bias or scale error |
| Accelerometer tilt | Angle of gravity in the sensor plane | Wrong as soon as the pendulum accelerates (centripetal and tangential accelerations) |
| Compensated tilt | Same, after removing r·θ'² and r·θ'' computed from the gyroscope (θ'': causal derivative of ω) | Needs r; noise of θ'' |
| Complementary filter (P) | Gyroscope at high frequency, compensated tilt at low frequency (time constant τ) | A gyro bias b leaves a permanent error b·τ |
| Complementary filter PI (Mahony) | Same, plus an integral of the error that estimates the gyro bias and removes it; second-order loop s² + K<sub>p</sub>s + K<sub>i</sub> | Choice of τ and ζ |
| Kalman filter (IMU only) | State [θ, bias], gyroscope as input, compensated tilt as measurement | Choice of the noise variances |
| Encoder + gyroscope (Kalman filter) | State [θ, θ', bias]; encoder angle and gyroscope rate as measurements | Uses the encoder: an estimator of θ', not an IMU-only estimator |

All of them are causal. In `--mode all`, offline versions are added for comparison (centred derivatives, Kalman +
RTS smoother): they use future samples and cannot run in real time.

### Results on a simulated recording (`--simulate`, 200 Hz, ±1000 °/s, ±8 g)

RMS error against the true values (causal estimators; offline versions in brackets, `--mode all`):

| Angle (°) | by hand | free oscillation |
|---|---|---|
| encoder (quantisation 0.09°) | 0.054 | 0.052 |
| gyroscope integration | 0.076 | 0.132 |
| accelerometer tilt | 6.40 | 3.60 |
| compensated tilt | 0.69 [0.34] | 0.20 [0.17] |
| complementary filter P (τ = 1 s) | 0.049 | 0.037 |
| complementary filter PI (τ = 1 s, ζ = 1) | 0.049 | 0.041 |
| Kalman (IMU only) | 0.048 | 0.034 |

| Angular velocity (°/s) | by hand | free oscillation |
|---|---|---|
| encoder, backward difference [central difference] | 7.44 [3.54] | 7.54 [3.70] |
| encoder, causal Savitzky–Golay [centred] | 4.07 [0.99] | 1.80 [0.99] |
| gyroscope (calibrated) | 0.77 | 0.54 |
| encoder + gyroscope, Kalman [Kalman + RTS] | 0.77 [0.51] | 0.54 [0.37] |

The simulation recovers the parameters it was given: bias (0.6, −0.4, 0.9) °/s, scale factor 1.012, delay 1.5 ms
(mean of the age of the IMU sample), r = 50 mm, accelerometer gains 1.012 (radial) and 0.986 (tangential), offsets
+18 mg and −11 mg, mounting angle 1.5°.

![Angle estimators on a simulated recording](../media/python_imu/angle_estimators.png)
![Angular velocity near a turning point](../media/python_imu/angular_velocity_zoom.png)

### Results on the bench (8 December 2026, firmware v2, 200 Hz, ±1000 °/s, ±8 g)

Recording of 397 s: 15 s at rest, 50 s by hand, release at 93.5°, free oscillation until rest, 40 s at rest.
No lost sample, period 5.00 ± 0.02 ms, no I²C error.

Calibration: gyroscope axis +z, scale factor 1.003, delay 3.1 ms, bias identical (< 0.01 °/s) at the beginning and at
the end; r = 65.6 mm (66 mm measured with a ruler, from the axis to the LSM6DSO); accelerometer gains 1.011 (radial)
and 1.002 (tangential), offsets −19 mg (radial) and +25 mg (tangential), mounting angle 0.0°. A second recording gives
r = 65.8 mm and the same gains and offsets within 2 mg.

| RMS error against the encoder (°), causal estimators | by hand | free oscillation |
|---|---|---|
| gyroscope integration | 0.39 | 1.08 (drift: −1.3° after 5 min) |
| accelerometer tilt | 2.76 | 3.16 |
| compensated tilt (offline, centred θ'') | 1.23 (0.82) | 0.39 (0.32) |
| complementary filter P (τ = 1 s) | 0.12 | 0.08 |
| complementary filter PI (τ = 1 s, ζ = 1) | 0.13 | 0.08 |
| Kalman (IMU only) | 0.13 | 0.09 |

The causal θ'' makes the compensated tilt noisier, but the filters, which use it only at low frequency, do not
change (P: 0.12 / 0.08 offline as well).

Recording of 9 December 2026 (917 s, still positions, motion by hand with full turns, release at 176°; data in
[`../data/2026-12-09/`](../data/2026-12-09/)), RMS error against the encoder (°), by hand / free oscillation:

| | bias measured at rest | bias not removed (`--keep-bias`) |
|---|---|---|
| complementary filter P (τ = 1 s) | 0.125 / 0.084 | 0.472 / 0.484 |
| complementary filter PI (τ = 1 s, ζ = 1) | 0.130 / 0.085 | 0.130 / 0.085 (bias found: 0.468 °/s) |
| Kalman (IMU only) | 0.129 / 0.089 | 0.129 / 0.089 |

## Calibration without the encoder

On a robot or a drone there is no encoder: the IMU must be calibrated with only two references, **rest**
(ω = 0) and **gravity** (1 g in every still position). `calibrate_no_encoder.py` does it; on the bench the encoder is
then used only to measure the error of the result.

```
python calibrate_no_encoder.py still.csv --turns turns.csv --r-mm 66 [--free 227.4] [--delay-ms 3] [--mode all] --out results_no_encoder
```

Recordings (web app, IMU mode, 200 Hz, ±1000 °/s, ±8 g):

1. **still.csv**: still positions spread around the turn, each 10–20 s, the bar blocked and not touched (for instance
   hanging, about +90°, upside down, about −90°; the angles need not be exact), then any motion.
2. **turns.csv**: rest, one full turn, rest, one full turn back, rest… (the cables untwist). Each turn is exactly 360°,
   whatever the calibration of the accelerometer, so it gives the gyro scale to about 0.03 %.

What is computed (`galileo_imu/selfcal.py`): still segments found automatically; gyro bias in the first still
position; gains and offsets of the two accelerometer axes in the plane of rotation by an ellipse fit (no angle
needed); the rotation axis from the direction of the gyro vector while it moves (the mounting angle of the board no
longer matters); the gyro scale from the turns; the zero at the first still position; r measured with a ruler.

Results on the bench (9 December 2026):

| | without encoder | with encoder |
|---|---|---|
| accelerometer x: offset, gain | +15.9 mg, 1.0113 | +14.5 mg, 1.0110 |
| accelerometer y: offset, gain | −23.1 mg, 1.0025 | −23.2 mg, 1.0029 |
| gyro scale | 1.0045 ± 0.0003 (8 turns); 1.003 ± 0.005 from 90° steps | 1.0050 |
| r | 66 mm (ruler) | 65.0 mm |
| RMS error of the PI estimate (causal), by hand / free oscillation | 0.22° / 0.11° | 0.13° / 0.09° |

The gyro scale matters most: with the nominal value (1.000) the error in free oscillation is about 0.27°. The
estimates are causal; the latency of the IMU sample (about 3 ms, `--delay-ms`, by default measured with the
encoder) is compensated by prediction, θ + τ·ω. Without this compensation the error in free oscillation grows
from 0.08° to 0.34° (PI, 9 December): on a robot, use the value measured on the bench. `--mode all` adds the compensated tilt
with a centred (offline) θ''.

