"""Synthetic recording of the bench: pendulum + encoder + AltIMU-10 v6, as bytes identical to the firmware.

Protocol of a recording (see the discussion in the README of python/):
  1. rest (bias of the gyroscope, direction of gravity),
  2. motion by hand (rich excitation: calibration of the IMU against the encoder),
  3. release and free oscillation (validation, physics).

The true angle is known, so the estimators can be scored exactly. Sensor model: quantisation of the encoder
(4 x CPR counts per turn), gyroscope bias + scale error + white noise, accelerometer with the centripetal and
tangential accelerations of a point at distance r from the axis, small misalignment, delay of the IMU sample
(at most one ODR period) and a few lost frames.
"""
from __future__ import annotations

import numpy as np

from . import protocol as P

G = 9.80665


def pendulum_truth(t_end=60.0, rest=3.0, hand=20.0, w0=4.62, beta=0.04, coulomb=0.08, theta0=0.0,
                   release_deg=90.0, dt=1e-3, seed=1):
    """Integrate θ'' = -w0² sin θ - beta θ' - coulomb sign(θ') + u(t) with RK4.
    u(t): zero at rest, band-limited random torque (per unit inertia) by hand, the hand then brings the
    pendulum to release_deg and holds it (last 3 s of the hand phase), then zero (free oscillation)."""
    rng = np.random.default_rng(seed)
    n = int(round(t_end / dt)) + 1
    t = np.arange(n) * dt
    # hand torque: filtered noise (~0-2.5 Hz), smooth on/off, plus a slow "drift" so the motion is varied
    white = rng.standard_normal(n)
    u = np.zeros(n)
    a = np.exp(-2 * np.pi * 2.5 * dt)
    for i in range(1, n):
        u[i] = a * u[i - 1] + (1 - a) * white[i]
    u *= 6.0 / (np.std(u[(t > rest) & (t < rest + hand)]) + 1e-12)
    win = np.clip((t - rest) / 0.5, 0, 1) * np.clip((rest + hand - 3.0 - t) / 0.5, 0, 1)
    u *= win

    def f(th, om, ui):
        return om, -w0 ** 2 * np.sin(th) - beta * om - coulomb * np.tanh(om / 0.02) + ui

    th = np.zeros(n)
    om = np.zeros(n)
    al = np.zeros(n)
    th[0] = theta0
    for i in range(n - 1):
        # soft stops at ±150° while moved by hand (the IMU cable forbids full turns)
        ui = u[i] - (300.0 * (th[i] - np.sign(th[i]) * 2.6) if abs(th[i]) > 2.6 and win[i] > 0 else 0.0)
        if rest + hand - 3.0 < t[i] < rest + hand:       # bring to the release angle and hold
            ui = w0 ** 2 * np.sin(th[i]) - 30.0 * (th[i] - np.radians(release_deg)) - 10.0 * om[i]
        k1 = f(th[i], om[i], ui)
        k2 = f(th[i] + 0.5 * dt * k1[0], om[i] + 0.5 * dt * k1[1], ui)
        k3 = f(th[i] + 0.5 * dt * k2[0], om[i] + 0.5 * dt * k2[1], ui)
        k4 = f(th[i] + dt * k3[0], om[i] + dt * k3[1], ui)
        th[i + 1] = th[i] + dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
        om[i + 1] = om[i] + dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        al[i] = k1[1]
    al[-1] = al[-2]
    return t, th, om, al


def simulate_stream(t_end=60.0, rate=200, gyro_fs=1000, acc_fs=8, mag_fs=4, cpr=1000, r=0.05, seed=1,
                    loss=0.002, gyro_bias_dps=(0.6, -0.4, 0.9), gyro_scale_err=0.012, misalign_deg=1.5,
                    gyro_noise_dps=0.06, acc_noise_g=0.0012, acc_gain=(1.012, 0.986, 1.0),
                    acc_bias_g=(0.018, -0.011, 0.004), mount_sign=+1, **truth_kw):
    """Return (bytes, truth dict). The bytes are what the board sends after the PC writes '#IMU':
    some ASCII lines of mode 0, '#OK IMU', a configuration frame, then fast and slow frames."""
    rng = np.random.default_rng(seed + 100)
    t, th, om, al = pendulum_truth(t_end=t_end, seed=seed, **truth_kw)
    odr = {50: 104, 100: 208, 200: 416}[rate]
    cfg = P.Config(cfg_id=0, rate=rate, odr=odr, gyro_fs=gyro_fs, acc_fs=acc_fs, mag_fs=mag_fs, cpr=cpr)
    out = bytearray()
    for k in range(3):                                   # a few mode-0 lines before the command
        out += f"Time: {k * 20} ms, Angle: 0.0\r\n".encode()
    out += b"#OK IMU\r\n"
    out += P.encode_config(cfg)

    # small rotation between body axes (x radial, y tangential, z along the axis) and sensor axes
    ang = np.radians(misalign_deg)
    Rm = np.array([[np.cos(ang), -np.sin(ang), 0], [np.sin(ang), np.cos(ang), 0], [0, 0, 1]]) @ \
        np.array([[1, 0, 0], [0, np.cos(ang), -np.sin(ang)], [0, np.sin(ang), np.cos(ang)]])
    period = 1.0 / rate
    n_s = int(t_end * rate)
    t_us0 = 1_234_567
    dt_truth = t[1] - t[0]
    gs, as_, ms = cfg.gyro_scale, cfg.acc_scale, cfg.mag_scale
    bias = np.array(gyro_bias_dps)
    sent = 0
    truth = {"t": [], "theta_deg": [], "omega_dps": [], "alpha_dps2": []}

    def interp(x, tt):
        i = min(max(int(tt / dt_truth), 0), len(x) - 2)
        f = tt / dt_truth - i
        return x[i] * (1 - f) + x[i + 1] * f

    for k in range(n_s):
        tk = k * period + rng.normal(0, 4e-6)            # small jitter of the timer interrupt
        seq = (k + 1) & 0xFF
        theta = interp(th, tk)
        enc = int(np.floor(np.degrees(theta) * 4 * cpr / 360.0))
        # IMU sample: produced by the sensor up to one ODR period before the latch, + 0.3 ms of bus
        ti = max(tk - rng.uniform(0, 1.0 / odr) - 3e-4, 0.0)
        th_i, om_i, al_i = interp(th, ti), interp(om, ti), interp(al, ti)
        w_body = np.array([0.0, 0.0, mount_sign * om_i])
        # specific force (accelerometer) in body axes, in g
        f_body = np.array([-r * om_i ** 2 - G * np.cos(th_i), r * al_i + G * np.sin(th_i), 0.0]) / G
        w_s = (1 + gyro_scale_err) * (Rm @ np.degrees(w_body)) + bias + rng.normal(0, gyro_noise_dps, 3)
        f_s = np.asarray(acc_gain) * (Rm @ f_body) + np.asarray(acc_bias_g) + rng.normal(0, acc_noise_g, 3)
        g_raw = tuple(int(np.clip(np.round(v / gs), -32768, 32767)) for v in w_s)
        a_raw = tuple(int(np.clip(np.round(v / as_), -32768, 32767)) for v in f_s)
        truth["t"].append(tk)
        truth["theta_deg"].append(np.degrees(theta))
        truth["omega_dps"].append(np.degrees(interp(om, tk)))
        truth["alpha_dps2"].append(np.degrees(interp(al, tk)))
        if rng.random() < loss:
            continue                                     # lost sample: seq jumps
        t_us = (t_us0 + int(round(tk * 1e6))) & 0xFFFFFFFF
        out += P.encode_fast(seq, 0, t_us, enc, g_raw, a_raw)
        sent += 1
        if sent % cfg.slow_div == 0:
            b_body = np.array([0.45 * np.cos(th_i + 0.3), 0.45 * np.sin(th_i + 0.3), -0.2]) + [0.05, -0.02, 0.01]
            m_raw = tuple(int(np.round(v / ms)) for v in (Rm @ b_body + rng.normal(0, 0.002, 3)))
            p_hpa = 1013.25 + 1.2 * G * r * np.cos(th_i) / 100 + rng.normal(0, 0.005)
            out += P.encode_slow(seq, 0, t_us + 900, m_raw, int(round(p_hpa * 4096)),
                                 int(round(24.5 * 100 + rng.normal(0, 2))))
    out += P.encode_text("#OK STOP")
    out += b"Time: 0 ms, Angle: 0.0\r\n"
    truth = {k: np.array(v) for k, v in truth.items()}
    truth.update(dict(r=r, gyro_bias_dps=bias, gyro_scale_err=gyro_scale_err, rate=rate,
                      acc_gain=np.asarray(acc_gain), acc_bias_g=np.asarray(acc_bias_g)))
    return bytes(out), truth
