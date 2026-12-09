#!/usr/bin/env python3
"""Calibrate the AltIMU-10 v6 WITHOUT the encoder (as on a robot), then check the result against the encoder.

    python calibrate_no_encoder.py still.csv [--turns turns.csv] [--r-mm 66] [--free 227.4] [--mode causal|all]
                                   [--delay-ms 2.7] [--out results_no_encoder]

still.csv: recording in IMU mode with the board still in several positions spread around the turn (for
           instance hanging, about +90°, upside down, about −90°, each 10-20 s), then any motion.
turns.csv: (optional, recommended) rest, one full turn, rest, one full turn back, rest... It gives the gyro
           scale to about 0.03 %; without it the scale comes from the still positions (about 0.5 %).
--r-mm:    distance from the rotation axis to the accelerometer chip, measured with a ruler.

The calibration uses only rest and gravity (see galileo_imu/selfcal.py). The encoder is used afterwards, only
to measure the error of the estimates.
The estimates are causal (real time): α is a causal derivative of ω, and the latency of the IMU sample with
respect to the encoder (--delay-ms; by default measured by correlation with the encoder) is compensated by
prediction, θ + τ·ω and ω + τ·α. --mode all adds the compensated tilt with a centred (offline) derivative of ω.

Outputs in --out: calibration_no_encoder.json, and for each recording <name>_no_encoder.csv (one row per sample:
encoder, ω, α, compensated accelerometer angle, P and PI estimates, bias estimate of the PI, errors).
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from galileo_imu import estimators as E, record as R, selfcal as S      # noqa: E402


def load(path):
    df, meta = R.load_csv(path)
    if meta.get("mode") == 0 or df["gx_dps"].isna().all():
        raise SystemExit(f"{path}: no IMU data (TP mode)")
    return E.uniform_grid(df, rate=meta.get("rate")), meta


def evaluate(path, d, meta, cal, args, free=None):
    t, dt = d["t"], d["dt"]
    w, al, th_acc = S.signals(d, cal)
    kp, ki = E.pi_gains(args.tau, args.zeta)
    th_p, _ = E.complementary_pi(w, th_acc, dt, kp, 0.0)
    th_pi, b_pi = E.complementary_pi(w, th_acc, dt, kp, ki)
    enc = d["theta_enc"]
    has_enc = np.ptp(enc) > 0.5
    segs = S.find_still(d["g"], d["a"], d["rate"])
    phase = np.full(len(t), "motion", dtype=object)
    if free is None:
        free = meta.get("release_s")
    if free is not None:
        phase[t < free] = "hand"
        phase[t >= free] = "free"
    for s, e in segs:
        phase[s:e] = "still"
    cols = {"t_s": t, "phase": phase, "theta_enc_deg": enc, "omega_dps": w, "alpha_dps2": al,
            "theta_acc_comp_deg": th_acc, "theta_p_deg": th_p, "theta_pi_deg": th_pi, "bias_pi_dps": b_pi}
    thetas = ["theta_acc_comp_deg", "theta_p_deg", "theta_pi_deg"]
    if args.mode == "all":
        cols["theta_acc_comp_centred_deg"] = S.signals(d, cal, causal=False)[2]
        thetas.append("theta_acc_comp_centred_deg")
    name = os.path.splitext(os.path.basename(path))[0]
    if os.path.exists(os.path.join(args.out, f"{name}_no_encoder.csv")) and name in evaluate.done:
        name += "_2"
    evaluate.done.add(name)
    print(f"\n== {name}: {t[-1]:.1f} s, {len(segs)} still segments")
    # latency of the IMU sample: given, or measured with the encoder (offline, like a calibration)
    if args.delay_ms is not None:
        tau = args.delay_ms * 1e-3
    elif has_enc:
        tau = E.estimate_delay(E.savgol_derivative(enc, dt), w, dt)[0]
    else:
        tau = 0.0
    print(f"latency of the IMU sample, compensated by prediction (θ + τ·ω, ω + τ·α): {tau * 1e3:.1f} ms")
    for key in thetas:
        cols[key] = E.predict(cols[key], w, tau)
    cols["omega_dps"] = E.predict(w, al, tau)
    if has_enc:
        labs = []
        for key in thetas:
            lab = "err_" + key.removeprefix("theta_")
            cols[lab] = E.angle_diff(cols[key], enc)
            labs.append(lab)
        print(f"{'RMS error (°)':28s}" + "".join(f"{p:>10s}" for p in ("still", "motion", "hand", "free")))
        for lab in labs:
            line = f"{lab:28s}"
            for p in ("still", "motion", "hand", "free"):
                m = phase == p
                line += f"{E.rms(cols[lab][m]):10.3f}" if m.any() else f"{'':>10s}"
            print(line)
    print(f"PI bias estimate at the end: {b_pi[-1]:+.4f} °/s (Kp = {kp:.3g}, Ki = {ki:.3g})")
    out = os.path.join(args.out, f"{name}_no_encoder.csv")
    pd.DataFrame(cols).to_csv(out, index=False, float_format="%.6g")
    print(f"written: {out}")


evaluate.done = set()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("still")
    ap.add_argument("--turns", default=None)
    ap.add_argument("--r-mm", type=float, default=66.0)
    ap.add_argument("--free", type=float, default=None, help="release time in still.csv (s), if not marked")
    ap.add_argument("--tau", type=float, default=1.0, help="time constant of the P part (s): Kp = 1/tau")
    ap.add_argument("--zeta", type=float, default=1.0, help="damping of the PI loop: Ki = (Kp/2ζ)²")
    ap.add_argument("--mode", choices=("causal", "all"), default="causal",
                    help="causal: real-time estimates only (default); all: also the offline compensated tilt")
    ap.add_argument("--delay-ms", type=float, default=None,
                    help="latency of the IMU sample (ms); default: measured with the encoder if it moves, else 0")
    ap.add_argument("--out", default="results_no_encoder")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    d, meta = load(args.still)
    cal = S.calibrate_still(d, args.r_mm / 1000.0)
    print("== Still positions (angle from the accelerometer, zero = first position)")
    for t0, t1, ang in cal.still_positions:
        print(f"  {t0:7.1f} - {t1:7.1f} s   {ang:+8.2f}°")
    print("== Gyro scale from the still positions:")
    for r in cal.turns:
        print(f"  {r['t0']:7.1f} - {r['t1']:7.1f} s   gyro {r['gyro_deg']:+9.3f}°   accelerometer {r['acc_deg']:+9.3f}°   k {r['k']:.5f}")
    dt_turns = None
    if args.turns:
        dt_turns, meta_t = load(args.turns)
        k, rows = S.scale_from_turns(dt_turns, cal)
        print("== Gyro scale from the full turns:")
        for r in rows:
            print(f"  {r['t0']:7.1f} - {r['t1']:7.1f} s   gyro {r['gyro_deg']:+9.3f}°   accelerometer {r['acc_deg']:+9.3f}°   k {r['k']:.5f}")
        ks = np.array([r["k"] for r in rows])
        print(f"  k = {k:.5f} ± {ks.std(ddof=1) if len(ks) > 1 else 0:.5f} ({len(rows)} turns)")
        cal.gyro_scale, cal.turns = float(k), rows
        cal.scale_source = f"{len(rows)} full turns, {os.path.basename(args.turns)}"
    print("\n== Calibration without encoder\n" + cal.summary())
    cal.to_json(os.path.join(args.out, "calibration_no_encoder.json"))

    evaluate(args.still, d, meta, cal, args, free=args.free)
    if dt_turns is not None:
        evaluate(args.turns, dt_turns, meta_t, cal, args)


if __name__ == "__main__":
    main()
