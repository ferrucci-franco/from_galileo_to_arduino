"""PI (Mahony) estimator and calibration without the encoder, on synthetic data with known errors."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from galileo_imu import estimators as E, selfcal as S      # noqa: E402

G = 9.80665


def test_pi_removes_bias_p_keeps_b_tau():
    dt, b = 0.005, 0.5
    t = np.arange(0, 120, dt)
    th = 30 * np.sin(2 * np.pi * 0.7 * t)
    w = np.gradient(th, dt) + b
    rng = np.random.default_rng(0)
    th_acc = th + rng.normal(0, 0.3, len(t))
    kp, ki = E.pi_gains(1.0, 1.0)
    assert (kp, ki) == (1.0, 0.25)
    th_p, _ = E.complementary_pi(w, th_acc, dt, kp, 0.0)
    th_pi, bh = E.complementary_pi(w, th_acc, dt, kp, ki)
    late = t > 60
    assert abs(np.mean(th_p[late] - th[late]) - b / kp) < 0.03      # P: permanent error b·τ
    assert abs(np.mean(th_pi[late] - th[late])) < 0.03              # PI: no permanent error
    assert abs(bh[-1] - b) < 0.03                                    # PI: estimates the bias


def _synthetic(angles, hold_s=12.0, move_s=4.0, turns=(), dt=0.005, k=1.0045, bias=(0.08, -0.49, 0.46),
               off=(0.016, -0.023), gain=(1.011, 1.0025), r=0.066, seed=1):
    """Still positions at the given angles, then full turns (+1 / -1) with rests in between."""
    seq = list(angles)
    for n in turns:
        seq.append(seq[-1] + 360.0 * n)
    th = [np.full(int(hold_s / dt), seq[0])]
    for a0, a1 in zip(seq[:-1], seq[1:]):
        x = np.linspace(0, 1, int(move_s / dt))
        th.append(a0 + (a1 - a0) * (x - np.sin(2 * np.pi * x) / (2 * np.pi)))     # smooth move
        th.append(np.full(int(hold_s / dt), a1))
    th = np.concatenate(th)
    t = np.arange(len(th)) * dt
    w = np.gradient(th, dt)
    al = np.gradient(w, dt)
    rng = np.random.default_rng(seed)
    thr, wr, alr = np.radians(th), np.radians(w), np.radians(al)
    fx = np.cos(thr) + r * wr ** 2 / G                 # reads +1 g hanging (x points to the axis)
    fy = -(np.sin(thr) + r * alr / G)
    a = np.column_stack([gain[0] * fx + off[0], gain[1] * fy + off[1], np.full(len(t), 0.01)])
    a += rng.normal(0, 0.0015, a.shape)
    g = np.column_stack([np.zeros(len(t)), np.zeros(len(t)), k * w]) + np.array(bias) + rng.normal(0, 0.05, (len(t), 3))
    return dict(t=t, dt=dt, rate=1 / dt, g=g, a=a, theta_enc=th, lost=np.zeros(len(t), bool))


def test_selfcal_recovers_offsets_gains_and_scale():
    d = _synthetic([0, 85, -85, -174, 149, 0])
    cal = S.calibrate_still(d, 0.066)
    assert len(cal.still_positions) == 6
    assert np.allclose(cal.acc_offset_g, [0.016, -0.023], atol=0.002)
    assert np.allclose(cal.acc_gain, [1.011, 1.0025], atol=0.002)
    assert np.allclose(cal.gyro_bias_dps, [0.08, -0.49, 0.46], atol=0.01)
    assert abs(cal.gyro_scale - 1.0045) < 0.003                       # from the still positions
    dt_ = _synthetic([0], turns=(1, -1, 1, -1))
    k, rows = S.scale_from_turns(dt_, cal)
    assert len(rows) == 4 and abs(k - 1.0045) < 0.0005                  # from full turns
    cal.gyro_scale = k
    w, al, th_acc = S.signals(d, cal)
    th, _ = E.complementary_pi(w, th_acc, d["dt"], 1.0, 0.25)
    assert E.rms(E.angle_diff(th, d["theta_enc"])) < 0.2


def test_causal_derivative_is_causal_and_exact_for_quadratics():
    dt = 0.005
    t = np.arange(400) * dt
    x = 3.0 + 2.0 * t - 5.0 * t ** 2
    d = E.causal_derivative(x, dt, window_s=0.06)
    assert np.allclose(d[20:], 2.0 - 10.0 * t[20:], atol=1e-9)
    # changing the future does not change the past
    y = x.copy()
    y[200:] += np.random.default_rng(0).normal(size=200)
    assert np.array_equal(E.causal_derivative(y, dt)[:200], d[:200])
    assert np.array_equal(E.backward_difference(y, dt)[:200], E.backward_difference(x, dt)[:200])
    wf = E.kalman_rts_encoder_gyro(y, np.zeros_like(y), dt, smooth=False)[1]
    assert np.array_equal(wf[:200], E.kalman_rts_encoder_gyro(x, np.zeros_like(x), dt, smooth=False)[1][:200])
