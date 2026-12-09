"""Calibration of the AltIMU-10 v6 WITHOUT the encoder, as on a robot or a drone where there is no reference.

Only two references are used: rest (the angular velocity is zero) and gravity (it measures 1 g in every still
position). The procedure has been validated on the bench, where the encoder is used only to check the result.

1. Still segments: found automatically (gyroscope steady and accelerometer steady for several seconds).
2. Gyroscope bias: mean of the gyroscope in the first still segment (as at power-up).
3. Accelerometer, in the plane of rotation: gains and offsets of the two in-plane axes from an ellipse fit
   ((a_i − b_i)/s_i)² + ((a_j − b_j)/s_j)² = 1 over the still positions (no angle needed). The third axis is
   (almost) parallel to the rotation axis: it is never vertical, so its gain and offset cannot be found, and
   it is not needed for the angle.
4. Rotation axis u: the direction of the gyroscope vector while it moves (first singular vector). Projecting on
   u makes the mounting angle of the board irrelevant: ω = u·(g − bias) / k.
5. Gyroscope scale k: full turns from rest to rest (the accelerometer guarantees N·360° exactly, independently
   of its own calibration); if there are none, the changes of angle between still positions (less precise).
6. Zero of the angle: the first still position (hanging pendulum; upright robot).
7. Distance r from the axis to the sensor: measured (ruler). r > 0 when the sensor is below the axis at the
   zero position (pendulum); r < 0 when it is above (inverted pendulum; not tested).

Angles in degrees, angular velocities in °/s, accelerations in g.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict, field

import numpy as np

from . import estimators as E

G = 9.80665


# ------------------------------------------------------------------------------------------------ still segments
def find_still(g, a, rate, win_s=1.0, gyro_dps=1.5, acc_std_g=0.004, min_s=3.0, trim_s=0.5, merge_g=0.01):
    """Indices (i0, i1) of the still segments: in a window of win_s, the gyroscope stays within gyro_dps of its
    median at the beginning and the norm of the accelerometer varies less than acc_std_g. Segments shorter than
    min_s are dropped, trim_s is removed at each end, and consecutive segments at the same position are merged."""
    from numpy.lib.stride_tricks import sliding_window_view as swv
    n = max(int(round(win_s * rate)), 3)
    ref = np.median(g[: max(n, int(rate))], axis=0)

    def pad(x):
        return np.concatenate([np.full(n // 2, x[0]), x, np.full(n - n // 2 - 1, x[-1])])
    gmax = swv(pad(np.linalg.norm(g - ref, axis=1)), n).max(axis=1)
    astd = swv(pad(np.linalg.norm(a, axis=1)), n).std(axis=1)
    still = (gmax < gyro_dps) & (astd < acc_std_g)
    edges = np.flatnonzero(np.diff(np.r_[0, still.astype(int), 0]))
    trim = int(round(trim_s * rate))
    segs = [(s + trim, e - trim) for s, e in zip(edges[::2], edges[1::2]) if (e - s) / rate > min_s]
    merged = []
    for s, e in segs:
        if merged and np.abs(a[s:e].mean(0) - a[merged[-1][0]:merged[-1][1]].mean(0)).max() < merge_g \
                and (s - merged[-1][1]) / rate < 5.0:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    return merged


# ------------------------------------------------------------------------------------------------ calibration
@dataclass
class SelfCalibration:
    gyro_bias_dps: list            # bias of the three gyro axes (°/s), first still segment
    axis: list                     # unit rotation axis u in sensor coordinates (gyro)
    gyro_scale: float              # k: ω = u·(g − bias) / k
    plane: list                    # indices (i, j) of the two accelerometer axes in the plane of rotation
    acc_offset_g: list             # offsets of those two axes (g)
    acc_gain: list                 # gains of those two axes
    radial: list                   # unit vector (sensor coordinates): specific force direction at the zero position
    tangential: list               # unit vector of increasing angle in the plane of rotation
    theta0_deg: float              # accelerometer angle of the zero position (subtracted)
    r_m: float                     # distance axis-sensor (signed, see the module docstring)
    scale_source: str = ""
    still_positions: list = field(default_factory=list)   # (t0, t1, angle_deg) of the still segments
    turns: list = field(default_factory=list)              # per transition: gyro integral, accel angle, k

    def to_json(self, path):
        with open(path, "w") as f:
            json.dump(asdict(self), f, indent=1)

    @staticmethod
    def from_json(path):
        with open(path) as f:
            return SelfCalibration(**json.load(f))

    def summary(self):
        i, j = self.plane
        ax = "xyz"
        u = np.array(self.axis)
        tilt = np.degrees(np.arccos(min(1.0, float(np.abs(u).max()))))
        return (f"gyro bias at power-up: ({', '.join(f'{b:+.3f}' for b in self.gyro_bias_dps)}) °/s\n"
                f"rotation axis u = ({', '.join(f'{c:+.4f}' for c in self.axis)}): {tilt:.2f}° from the "
                f"{ax[int(np.argmax(np.abs(u)))]} axis of the board\n"
                f"gyro scale k = {self.gyro_scale:.5f} ({self.scale_source})\n"
                f"accelerometer {ax[i]}: offset {self.acc_offset_g[0] * 1000:+.1f} mg, gain {self.acc_gain[0]:.4f}; "
                f"{ax[j]}: offset {self.acc_offset_g[1] * 1000:+.1f} mg, gain {self.acc_gain[1]:.4f}\n"
                f"zero of the angle: accelerometer angle {self.theta0_deg:+.3f}° at the first still position\n"
                f"r = {self.r_m * 1000:.1f} mm (measured)")


def _fit_ellipse(m, wts):
    """Offsets and gains of two axes such that ((m − b)/s) has norm 1 (m: N×2 means of the still positions)."""
    from scipy.optimize import least_squares

    def res(p):
        c = (m - p[:2]) / p[2:]
        return wts * (np.linalg.norm(c, axis=1) - 1.0)
    p = least_squares(res, [0.0, 0.0, 1.0, 1.0]).x
    return p[:2], p[2:], res(p) / wts


def _calibrated(a, cal):
    """Accelerometer with the in-plane axes corrected (the third axis is left as it is)."""
    ac = np.array(a, float, copy=True)
    i, j = cal.plane
    ac[:, i] = (a[:, i] - cal.acc_offset_g[0]) / cal.acc_gain[0]
    ac[:, j] = (a[:, j] - cal.acc_offset_g[1]) / cal.acc_gain[1]
    return ac


def _static_angle(ac_mean, cal):
    return np.degrees(np.arctan2(ac_mean @ np.array(cal.tangential), ac_mean @ np.array(cal.radial)))


def calibrate_still(d, r_m, segs=None):
    """Calibration from a recording with still positions in the plane of rotation and some motion between them
    (d: dict of uniform_grid()). The gyro scale comes from the changes of angle between still positions; use
    scale_from_turns() with a recording of full turns for a better value."""
    t, g, a, rate = d["t"], d["g"], d["a"], d["rate"]
    segs = find_still(g, a, rate) if segs is None else segs
    if len(segs) < 3:
        raise ValueError(f"only {len(segs)} still positions found: at least 3, spread around the turn, are needed")
    s0, e0 = segs[0]
    bias = g[s0:e0].mean(0)
    # rotation axis: gyro vector while it moves (outside the still segments)
    moving = np.ones(len(t), bool)
    for s, e in segs:
        moving[s:e] = False
    gm = g[moving] - bias
    gm = gm[np.linalg.norm(gm, axis=1) > 5.0]
    u = np.linalg.svd(gm, full_matrices=False)[2][0]
    k_ax = int(np.argmax(np.abs(u)))
    u = u if u[k_ax] > 0 else -u
    plane = [c for c in range(3) if c != k_ax]
    # accelerometer: ellipse fit on the means of the still positions (each position weighted by √duration, capped)
    m = np.array([a[s:e].mean(0) for s, e in segs])
    wts = np.array([np.sqrt((e - s) / rate) for s, e in segs])
    wts = np.minimum(wts, np.median(wts))
    off, gain, _ = _fit_ellipse(m[:, plane], wts)
    cal = SelfCalibration(bias.tolist(), u.tolist(), 1.0, plane, off.tolist(), gain.tolist(), [1, 0, 0], [0, 1, 0],
                          0.0, float(r_m))
    ac = _calibrated(a, cal)
    # radial direction: specific force at the zero position, in the plane normal to u; tangential = u × radial,
    # with the sign that makes the angle increase when u·ω > 0
    f0 = ac[s0:e0].mean(0)
    rr = f0 - u * (u @ f0)
    rr /= np.linalg.norm(rr)
    tt = np.cross(u, rr)
    cal.radial, cal.tangential = rr.tolist(), tt.tolist()
    w_raw = (g - bias) @ u
    ang = [_static_angle(ac[s:e].mean(0), cal) for s, e in segs]
    for (sa, ea), (sb, eb), ta, tb in zip(segs[:-1], segs[1:], ang[:-1], ang[1:]):
        integ = np.trapezoid(w_raw[(sa + ea) // 2:(sb + eb) // 2], dx=d["dt"])
        if abs(integ) > 20:
            if np.sign(((tb - ta + 180) % 360) - 180) != np.sign(integ):
                cal.tangential = (-tt).tolist()
            break
    ang = [_static_angle(ac[s:e].mean(0), cal) for s, e in segs]
    cal.theta0_deg = float(ang[0])
    cal.still_positions = [(float(t[s]), float(t[e - 1]), float(((x - ang[0] + 180) % 360) - 180))
                           for (s, e), x in zip(segs, ang)]
    k, rows = _scale(d, cal, segs, min_deg=30.0)
    cal.gyro_scale, cal.turns = k, rows
    cal.scale_source = f"changes of angle between {len(rows)} pairs of still positions"
    return cal


def _scale(d, cal, segs, min_deg, max_s=60.0):
    """Gyro scale from the transitions between consecutive still segments: ∫u·(g − bias)dt / Δθ_accelerometer.
    The bias is interpolated linearly between the two still segments (removes a slow drift). The number of
    full turns is taken from the gyro integral. Transitions longer than max_s are not used (the drift of the
    bias during a long motion is not known)."""
    g, a, dt = d["g"], d["a"], d["dt"]
    u = np.array(cal.axis)
    ac = _calibrated(a, cal)
    rows = []
    for (sa, ea), (sb, eb) in zip(segs[:-1], segs[1:]):
        ia, ib = (sa + ea) // 2, (sb + eb) // 2
        if (sb - ea) * dt > max_s:
            continue
        ba, bb = g[sa:ea].mean(0), g[sb:eb].mean(0)
        frac = (np.arange(ia, ib) - ia) / max(ib - ia, 1)
        bias = ba[None, :] * (1 - frac[:, None]) + bb[None, :] * frac[:, None]
        integ = float(np.trapezoid((g[ia:ib] - bias) @ u, dx=dt))
        dacc = _static_angle(ac[sb:eb].mean(0), cal) - _static_angle(ac[sa:ea].mean(0), cal)
        dacc = float(dacc + 360.0 * np.round((integ - dacc) / 360.0))
        if abs(dacc) >= min_deg:
            rows.append(dict(t0=float(d["t"][ia]), t1=float(d["t"][ib]), gyro_deg=integ, acc_deg=dacc, k=integ / dacc))
    if not rows:
        raise ValueError("no rotation between still positions to estimate the gyro scale")
    num = sum(r["gyro_deg"] * r["acc_deg"] for r in rows)
    den = sum(r["acc_deg"] ** 2 for r in rows)
    return num / den, rows


def scale_from_turns(d, cal):
    """Gyro scale from a recording of full turns between still positions (rest, one turn, rest, one turn back,
    rest...). Only transitions of about one turn or more are used. Returns (k, rows)."""
    segs = find_still(d["g"], d["a"], d["rate"])
    k, rows = _scale(d, cal, segs, min_deg=300.0)
    return k, rows


# ------------------------------------------------------------------------------------------------ signals
def signals(d, cal, causal=True):
    """ω (°/s) along the rotation axis, α (°/s²), and the accelerometer angle θ_acc (°) compensated for the
    centripetal (r·ω²) and tangential (r·α) accelerations, zero at the first still position.
    α: estimators.angular_acceleration (causal, real time) or, with causal=False, centred over 40 ms (offline)."""
    dt = d["dt"]
    w = (d["g"] - np.array(cal.gyro_bias_dps)) @ np.array(cal.axis) / cal.gyro_scale
    wr = np.radians(w)
    if causal:
        al = E.angular_acceleration(wr, dt)
    else:
        al = E.savgol_derivative(wr, dt, window_s=0.04, order=2)
    ac = _calibrated(d["a"], cal)
    fr = ac @ np.array(cal.radial)
    ft = ac @ np.array(cal.tangential)
    th = np.degrees(np.arctan2(ft - cal.r_m * al / G, fr - cal.r_m * wr ** 2 / G)) - cal.theta0_deg
    return w, np.degrees(al), th
