"""Calibration of the AltIMU-10 v6 against the encoder, and angle / angular-velocity estimators.

All functions work on numpy arrays sampled on a uniform grid (see uniform_grid()). Angles in degrees,
angular velocities in °/s, accelerations of the accelerometer in g.

Calibration (calibrate()):
  1. rest at the beginning (encoder still): gyroscope bias, direction of gravity;
  2. gyroscope axis parallel to the pendulum axis: the axis best correlated with dθ/dt of the encoder, and its sign;
  3. delay of the IMU sample with respect to the encoder (least squares over a fine grid of delays);
  4. scale factor of that gyroscope axis;
  5. accelerometer axes: radial (along the arm, sign such that it reads -1 g hanging at rest) and tangential;
     distance r from the axis to the sensor, from f_t = r·θ'' + g·sin θ and f_r = -r·θ'² - g·cos θ, together
     with the errors of the accelerometer in the plane of the swing: [f_t, f_r]_measured = M·[f_t, f_r] + b
     (M: gains, cross-axis terms and mounting angle; b: offsets). Without M and b, a gain or offset error of a
     few % (within the LSM6DSO tolerances) is absorbed by the centripetal term r·θ'², always positive, and r
     comes out several mm too large.

Estimators of θ using the IMU only (the encoder is the reference):
  gyro_integration, accel_tilt, accel_tilt_compensated, complementary (P), complementary_pi (PI, Mahony: also
  estimates the gyro bias), kalman_imu.
Fusion encoder + gyroscope for θ' (better than differentiating the quantised encoder): kalman_rts_encoder_gyro
(forward Kalman filter, or with the RTS smoother).

Causality: every estimator above is causal (sample k uses samples ≤ k, as in real time) except
savgol_derivative and finite_difference (centred windows) and kalman_rts_encoder_gyro(smooth=True); their causal
counterparts are causal_derivative, backward_difference and kalman_rts_encoder_gyro(smooth=False). The latency
of the IMU sample (a few ms) is compensated causally with predict(). The calibration itself is an offline fit
(done once, like the auto-tune of the web app): it may use any sample.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np

G = 9.80665
D2R = np.pi / 180.0


# ------------------------------------------------------------------------------------------------ data prep
def uniform_grid(df, rate=None):
    """Resample a recording on a uniform time grid (fills the lost samples by linear interpolation).
    Returns a dict of arrays: t, theta_enc, g (N×3), a (N×3), and 'lost' (bool, True where interpolated)."""
    t = df["t_s"].to_numpy(float)
    if rate is None:
        rate = 1.0 / np.median(np.diff(t))
        rate = min((50, 100, 200), key=lambda r: abs(r - rate))
    dt = 1.0 / rate
    tg = np.arange(0.0, t[-1] + 0.5 * dt, dt)
    k = np.round(t / dt).astype(int)
    lost = np.ones(len(tg), bool)
    lost[np.clip(k, 0, len(tg) - 1)] = False

    def lin(col):
        return np.interp(tg, t, df[col].to_numpy(float))
    return dict(t=tg, dt=dt, rate=rate, theta_enc=lin("theta_enc_deg"),
                g=np.column_stack([lin(c) for c in ("gx_dps", "gy_dps", "gz_dps")]),
                a=np.column_stack([lin(c) for c in ("ax_g", "ay_g", "az_g")]), lost=lost)


def savgol_derivative(x, dt, window_s=0.06, order=3, deriv=1):
    """Savitzky–Golay derivative (deriv=1 or 2) of a uniformly sampled signal, centred window: NOT causal
    (uses (window − 1)/2 future samples). Offline only (calibration, reference)."""
    from scipy.signal import savgol_filter
    w = max(order + 2, int(round(window_s / dt)) | 1)
    return savgol_filter(x, w, order, deriv=deriv, delta=dt)


def finite_difference(x, dt):
    """Central difference (x_{k+1} − x_{k−1}) / 2dt: NOT causal (uses the next sample)."""
    return np.gradient(x, dt)


def causal_derivative(x, dt, window_s=0.06, order=2):
    """Causal Savitzky–Golay derivative: least-squares polynomial of degree `order` through the last
    n = window_s/dt samples (odd), differentiated at the newest one. Uses only past and present samples (real
    time); exact, without lag, for polynomials up to that degree; noisier than the centred version. Before the
    first n samples, x[0] is repeated."""
    from scipy.signal import savgol_coeffs
    n = max(order + 2, int(round(window_s / dt)) | 1)
    h = savgol_coeffs(n, order, deriv=1, delta=dt, pos=n - 1, use="dot")
    xp = np.concatenate([np.full(n - 1, x[0]), x])
    return np.convolve(xp, h[::-1], "valid")


def angular_acceleration(w, dt):
    """Causal θ'' from ω: least-squares parabola through the last 40 ms (9 samples at 200 Hz), differentiated at
    the newest sample (no lag for a quadratic signal). A straight line over 35 ms is slightly better on the bench
    but lags by 15 ms and is clearly worse on the simulated recording."""
    return causal_derivative(w, dt, window_s=0.04, order=2)


def backward_difference(x, dt):
    """(x_k − x_{k−1}) / dt: the simplest causal derivative (delay dt/2)."""
    return np.concatenate([[0.0], np.diff(x) / dt])


def predict(x, rate, tau):
    """Causal compensation of a latency tau (s): x(t) ≈ x(t − tau) + tau·x'(t − tau), where x and its
    derivative `rate` are the delayed signals (for an angle from the IMU, rate = ω of the gyroscope)."""
    return x + tau * rate


def shift(x, dt, tau):
    """x(t + tau) by linear interpolation (edges held)."""
    n = np.arange(len(x)) * dt
    return np.interp(n + tau, n, x)


# ------------------------------------------------------------------------------------------------ calibration
@dataclass
class Calibration:
    rest_s: float
    gyro_bias_dps: tuple
    gyro_axis: int
    gyro_sign: int
    gyro_scale: float
    delay_ms: float
    acc_radial_axis: int
    acc_radial_sign: int
    acc_tan_axis: int
    acc_tan_sign: int
    r_m: float
    theta_rest_deg: float
    acc_M: tuple = ((1.0, 0.0), (0.0, 1.0))   # [f_t, f_r]_measured = M·[f_t, f_r] + b (signed axes)
    acc_b_g: tuple = (0.0, 0.0)               # offsets b (g), tangential and radial
    acc_mount_deg: float = 0.0                # rotation part of M (informative: already corrected by M)

    def summary(self):
        ax = "xyz"
        (mtt, mtr), (mrt, mrr) = self.acc_M
        return (f"rest at start: {self.rest_s:.2f} s, encoder angle {self.theta_rest_deg:.2f}°\n"
                f"gyro bias: ({', '.join(f'{b:+.3f}' for b in self.gyro_bias_dps)}) °/s\n"
                f"gyro axis of the pendulum: {'+' if self.gyro_sign > 0 else '-'}{ax[self.gyro_axis]}, "
                f"scale factor {self.gyro_scale:.4f} (gyro / encoder)\n"
                f"delay of the IMU sample: {self.delay_ms:+.2f} ms\n"
                f"accelerometer: radial {'+' if self.acc_radial_sign > 0 else '-'}{ax[self.acc_radial_axis]}, "
                f"tangential {'+' if self.acc_tan_sign > 0 else '-'}{ax[self.acc_tan_axis]}, r = {self.r_m * 1000:.1f} mm\n"
                f"accelerometer errors (corrected): gain tangential {mtt:.4f}, radial {mrr:.4f}; "
                f"offset tangential {self.acc_b_g[0] * 1000:+.1f} mg, radial {self.acc_b_g[1] * 1000:+.1f} mg; "
                f"mounting angle {self.acc_mount_deg:+.2f}°; cross terms {mtr:+.4f}, {mrt:+.4f}")

    def as_dict(self):
        return asdict(self)


def find_rest(theta_enc, dt, min_s=0.5):
    """Length of the initial interval where the encoder does not move (s)."""
    moved = np.nonzero(np.abs(theta_enc - theta_enc[0]) > 0.2)[0]
    n = moved[0] if len(moved) else len(theta_enc)
    n = max(int(n - 0.2 / dt), 0)                       # keep away from the start of the motion
    return n * dt if n * dt >= min_s else 0.0


def estimate_delay(w_ref, w_meas, dt, max_ms=25.0, step_ms=0.1):
    """Delay tau (s) such that w_meas(t + tau) best matches k·w_ref(t) + c (least squares).
    tau > 0: the IMU sample is older than the encoder latch."""
    taus = np.arange(-max_ms, max_ms + step_ms / 2, step_ms) * 1e-3
    errs = []
    A = np.column_stack([w_ref, np.ones_like(w_ref)])
    for tau in taus:
        y = shift(w_meas, dt, tau)
        coef, res, *_ = np.linalg.lstsq(A, y, rcond=None)
        errs.append(np.sum((A @ coef - y) ** 2))
    errs = np.array(errs)
    return taus[int(np.argmin(errs))], taus, errs


def _acc_affine(ftm, frm, th, om, al, r, w=None):
    """For a lever arm r, least-squares fit of [f_t, f_r]_measured = M·[f_t, f_r] + b (all in m/s²).
    Returns (M, b, sum of squared residuals, residual norm per sample)."""
    ft = r * al + G * np.sin(th)
    fr = -r * om ** 2 - G * np.cos(th)
    X = np.column_stack([ft, fr, np.ones_like(ft)])
    if w is not None:
        X, ftm, frm = X[w], ftm[w], frm[w]
    ct = np.linalg.lstsq(X, ftm, rcond=None)[0]
    cr = np.linalg.lstsq(X, frm, rcond=None)[0]
    et, er = X @ ct - ftm, X @ cr - frm
    M = np.array([[ct[0], ct[1]], [cr[0], cr[1]]])
    return M, np.array([ct[2], cr[2]]), float(et @ et + er @ er), np.hypot(et, er)


def _fit_lever_arm(ftm, frm, th, om, al, keep=None):
    """r (m) minimising the residual of _acc_affine (variable projection: M and b are linear for a given r)."""
    from scipy.optimize import minimize_scalar
    grid = np.arange(0.0, 0.601, 0.005)
    cost = [_acc_affine(ftm, frm, th, om, al, r, keep)[2] for r in grid]
    i = int(np.argmin(cost))
    lo, hi = grid[max(i - 1, 0)], grid[min(i + 1, len(grid) - 1)]
    res = minimize_scalar(lambda r: _acc_affine(ftm, frm, th, om, al, r, keep)[2], bounds=(lo, hi),
                          method="bounded", options={"xatol": 1e-5})
    return float(res.x)


def calibrate(d, motion=None):
    """d: output of uniform_grid(). motion: (t0, t1) interval used for axis/delay/scale (default: everything
    after the rest). Returns a Calibration."""
    t, dt, th = d["t"], d["dt"], d["theta_enc"]
    g, a = d["g"], d["a"]
    rest_s = find_rest(th, dt)
    nr = max(int(rest_s / dt), 1)
    bias = g[:nr].mean(axis=0) if rest_s > 0 else np.zeros(3)
    f_rest = a[:nr].mean(axis=0)
    w_enc = savgol_derivative(th, dt)
    m = (t >= (motion[0] if motion else rest_s)) & (t <= (motion[1] if motion else t[-1]))
    gc = g - bias
    corr = [np.corrcoef(w_enc[m], gc[m, i])[0, 1] for i in range(3)]
    ax = int(np.argmax(np.abs(corr)))
    sign = 1 if corr[ax] > 0 else -1
    w_g = sign * gc[:, ax]
    tau, *_ = estimate_delay(w_enc[m], w_g[m], dt)
    w_g_al = shift(w_g, dt, tau)
    A = np.column_stack([w_enc[m], np.ones(m.sum())])
    k, c = np.linalg.lstsq(A, w_g_al[m], rcond=None)[0]
    # accelerometer: the radial axis carries gravity at rest (pendulum hanging, θ ≈ 0)
    others = [i for i in range(3) if i != ax]
    rad = max(others, key=lambda i: abs(f_rest[i]))
    tan = [i for i in others if i != rad][0]
    th_rest = th[:nr].mean()
    rad_sign = 1 if f_rest[rad] * (-np.cos(th_rest * D2R)) > 0 else -1
    th_r = shift(th, dt, -tau) * D2R                  # encoder aligned to the IMU sample time
    om_r = shift(w_enc, dt, -tau) * D2R
    al_r = shift(savgol_derivative(th, dt, deriv=2, window_s=0.1), dt, -tau) * D2R
    ft = a[:, tan] * G
    tan_sign = 1 if np.corrcoef(ft[m], np.sin(th_r[m]))[0, 1] > 0 else -1
    ft = tan_sign * ft
    fr = rad_sign * a[:, rad] * G
    # accelerometer: lever arm r, gains / cross terms M and offsets b, over the rest and the motion
    ma = (t >= (motion[0] if motion else 0.0)) & (t <= (motion[1] if motion else t[-1]))
    args = (ft[ma], fr[ma], th_r[ma], om_r[ma], al_r[ma])
    r = _fit_lever_arm(*args)
    # one robust pass: drop the samples far from the model (knocks on the rod, cable pulled, ...)
    resid = _acc_affine(*args, r)[3]
    mad = np.median(np.abs(resid - np.median(resid)))
    keep = resid < np.median(resid) + 6 * 1.4826 * max(mad, 1e-6)
    r = _fit_lever_arm(*args, keep=keep)
    Mt, bt = _acc_affine(*args, r, keep)[:2]
    mount = np.degrees(np.arctan2(Mt[1, 0] - Mt[0, 1], Mt[0, 0] + Mt[1, 1]))
    return Calibration(rest_s, tuple(float(b) for b in bias), ax, sign, float(k), float(tau * 1e3),
                       rad, rad_sign, tan, tan_sign, r, float(th_rest),
                       tuple(tuple(float(v) for v in row) for row in Mt), tuple(float(v / G) for v in bt),
                       float(mount))


def imu_signals(d, cal: Calibration, use_scale=True, use_acc_cal=True):
    """Calibrated pendulum-axis rate (°/s) and radial / tangential specific force (g), on the IMU time base.
    use_acc_cal: correct the gains, cross terms, mounting angle and offsets of the accelerometer (M, b)."""
    w = cal.gyro_sign * (d["g"][:, cal.gyro_axis] - cal.gyro_bias_dps[cal.gyro_axis])
    if use_scale:
        w = w / cal.gyro_scale
    fr = cal.acc_radial_sign * d["a"][:, cal.acc_radial_axis]
    ft = cal.acc_tan_sign * d["a"][:, cal.acc_tan_axis]
    if use_acc_cal:
        Mi = np.linalg.inv(np.array(cal.acc_M))
        y = np.vstack([ft - cal.acc_b_g[0], fr - cal.acc_b_g[1]])
        ft, fr = Mi @ y
    return w, fr, ft


# ------------------------------------------------------------------------------------------------ estimators
def gyro_integration(w, dt, theta0):
    """θ = θ0 + ∫ω dt (trapezoids): exact at short term, drifts with any residual bias."""
    return theta0 + np.concatenate([[0.0], np.cumsum(0.5 * (w[1:] + w[:-1]) * dt)])


def accel_tilt(fr, ft):
    """Angle of gravity in the sensor plane: exact at rest, wrong when the pendulum accelerates."""
    return np.degrees(np.arctan2(ft, -fr))


def accel_tilt_compensated(fr, ft, w, dt, r, causal=True):
    """Same, after removing the centripetal (r·θ'²) and tangential (r·θ'') accelerations computed from the
    gyroscope (needs r from the calibration). θ'': angular_acceleration() (causal) or, with causal=False, a
    centred Savitzky–Golay derivative over 40 ms (offline)."""
    om = w * D2R
    al = angular_acceleration(om, dt) if causal else savgol_derivative(om, dt, window_s=0.04)
    return np.degrees(np.arctan2(ft - r * al / G, -(fr + r * om ** 2 / G)))


def complementary(w, theta_acc, dt, tau_s=1.0, theta0=None):
    """θ_k = α (θ_{k-1} + ω dt) + (1 - α) θ_acc, α = τ / (τ + dt): gyroscope at high frequency, accelerometer
    at low frequency (crossover 1 / (2π τ))."""
    alpha = tau_s / (tau_s + dt)
    out = np.empty_like(theta_acc)
    x = theta_acc[0] if theta0 is None else theta0
    for i in range(len(out)):
        if i:
            x = x + 0.5 * (w[i] + w[i - 1]) * dt          # trapezoid: no half-sample lag
            # bring the accelerometer angle to the same turn as the estimate (atan2 wraps at ±180°)
            ta = theta_acc[i] + 360.0 * np.round((x - theta_acc[i]) / 360.0)
            x = alpha * x + (1 - alpha) * ta
        out[i] = x
    return out


def pi_gains(tau_s=1.0, zeta=1.0):
    """Gains of the PI estimator from the time constant of the proportional part (Kp = 1/τ, the same as the
    complementary filter) and the damping ζ of the second-order loop s² + Kp·s + Ki: ωn = Kp/(2ζ), Ki = ωn²."""
    kp = 1.0 / tau_s
    wn = kp / (2.0 * zeta)
    return kp, wn * wn


def complementary_pi(w, theta_acc, dt, kp=1.0, ki=0.25, theta0=None, bias0=0.0):
    """Complementary filter with a PI correction (Mahony): the integral of the error estimates the gyro bias b̂
    and removes it, so a constant bias leaves no permanent error (the P filter keeps b·τ). Loop polynomial
    s² + Kp·s + Ki = s² + 2ζωn·s + ωn². Discrete form, predict then correct, gyroscope integrated with
    trapezoids (no half-sample lag):
        p = θ_{k-1} + dt·((ω_k + ω_{k-1})/2 − b̂_{k-1});  e = θ_acc,k − p;  θ_k = p + Kp·dt·e;  b̂_k = b̂_{k-1} − Ki·dt·e
    Returns (θ, b̂) in ° and °/s. With ki = 0 it is the P complementary filter with τ = 1/kp."""
    n = len(theta_acc)
    th = np.empty(n)
    bias = np.empty(n)
    x = theta_acc[0] if theta0 is None else theta0
    b = bias0
    th[0], bias[0] = x, b
    for i in range(1, n):
        p = x + dt * (0.5 * (w[i] + w[i - 1]) - b)
        ta = theta_acc[i] + 360.0 * np.round((p - theta_acc[i]) / 360.0)   # same turn as the estimate
        e = ta - p
        x = p + kp * dt * e
        b = b - ki * dt * e
        th[i], bias[i] = x, b
    return th, bias


def kalman_imu(w, theta_acc, dt, q_theta=0.05, q_bias=1e-4, r_acc=4.0, theta0=None):
    """Kalman filter, state [θ, b] (b = residual gyro bias), input ω_gyro, measurement θ_acc.
    q_theta (°²/s), q_bias (°²/s³): process noise densities; r_acc (°²): variance of the accelerometer angle."""
    x = np.array([theta_acc[0] if theta0 is None else theta0, 0.0])
    Pm = np.diag([r_acc, 1.0])
    F = np.array([[1.0, -dt], [0.0, 1.0]])
    Q = np.diag([q_theta * dt, q_bias * dt])
    H = np.array([1.0, 0.0])
    th = np.empty(len(w))
    bias = np.empty(len(w))
    for i in range(len(w)):
        if i:
            x = F @ x + np.array([0.5 * (w[i] + w[i - 1]) * dt, 0.0])
            Pm = F @ Pm @ F.T + Q
            z = theta_acc[i] + 360.0 * np.round((x[0] - theta_acc[i]) / 360.0)
            S = H @ Pm @ H + r_acc
            K = Pm @ H / S
            x = x + K * (z - x[0])
            Pm = Pm - np.outer(K, H @ Pm)
        th[i], bias[i] = x
    return th, bias


def kalman_rts_encoder_gyro(theta_enc, w_gyro, dt, deg_per_count=0.09, gyro_noise_dps=0.1, q_alpha=2e5,
                            q_bias=1e-3, smooth=True):
    """Fusion of encoder angle and gyroscope rate, forward Kalman filter (causal; smooth=False) + Rauch–Tung–
    Striebel smoother (smooth=True: uses the whole recording, offline).
    State [θ, ω, b]: θ' = ω, ω' = white noise (density q_alpha, (°/s²)²/Hz), b' = white noise (q_bias).
    Measurements: θ_enc = θ + quantisation (variance Δ²/12), ω_gyro = ω + b + noise.
    Returns (θ, ω, b), filtered or smoothed. The rate is much less noisy than the derivative of the encoder at low speed."""
    n = len(theta_enc)
    F = np.array([[1, dt, 0], [0, 1, 0], [0, 0, 1.0]])
    Q = np.array([[dt ** 3 / 3, dt ** 2 / 2, 0], [dt ** 2 / 2, dt, 0], [0, 0, 0]]) * q_alpha
    Q[2, 2] = q_bias * dt
    H = np.array([[1.0, 0, 0], [0, 1.0, 1.0]])
    R = np.diag([deg_per_count ** 2 / 12, gyro_noise_dps ** 2])
    xs = np.zeros((n, 3))
    Ps = np.zeros((n, 3, 3))
    xp = np.zeros((n, 3))
    Pp = np.zeros((n, 3, 3))
    x = np.array([theta_enc[0], 0.0, 0.0])
    P = np.diag([1.0, 100.0, 1.0])
    for i in range(n):
        if i:
            x = F @ x
            P = F @ P @ F.T + Q
        xp[i], Pp[i] = x, P
        z = np.array([theta_enc[i], w_gyro[i]])
        S = H @ P @ H.T + R
        K = P @ H.T @ np.linalg.inv(S)
        x = x + K @ (z - H @ x)
        P = (np.eye(3) - K @ H) @ P
        xs[i], Ps[i] = x, P
    if not smooth:
        return xs[:, 0], xs[:, 1], xs[:, 2]
    for i in range(n - 2, -1, -1):
        C = Ps[i] @ F.T @ np.linalg.inv(Pp[i + 1])
        xs[i] = xs[i] + C @ (xs[i + 1] - xp[i + 1])
        Ps[i] = Ps[i] + C @ (Ps[i + 1] - Pp[i + 1]) @ C.T
    return xs[:, 0], xs[:, 1], xs[:, 2]


def angle_diff(a, b):
    """a - b in degrees, brought to [-180, 180): an angle and the same angle ± 360° are equal."""
    return (np.asarray(a) - np.asarray(b) + 180.0) % 360.0 - 180.0


def rms(x):
    x = np.asarray(x)
    return float(np.sqrt(np.mean(x[np.isfinite(x)] ** 2)))
