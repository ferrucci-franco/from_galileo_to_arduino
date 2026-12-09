#!/usr/bin/env python3
"""Analyse a recording of the bench (encoder + AltIMU-10 v6): calibration of the IMU against the encoder,
then comparison of the angle and angular-velocity estimators.

    python analyze_imu.py recording.csv [--free 23.5] [--out results/]
    python analyze_imu.py --simulate [--out results/]      # synthetic recording, true angle known

The CSV is the one saved by the web app Pendulum IMU (https://ferrucci-lab.com/pendulum-imu/) or by
acquire_imu.py. --free: time (s) at which the pendulum is released (start of the free oscillation); the
metrics are then given separately for the motion by hand and for the free oscillation.
--mode causal (default): only estimators that can run in real time (sample k uses samples <= k); the latency of
the IMU sample is compensated by prediction, x + tau*x'. --mode all: also the offline (non-causal) estimators:
centred derivatives of the encoder, Kalman RTS smoother, compensated tilt with a centred derivative of omega.
The calibration is an offline fit in both modes (done once, like the auto-tune of the web app).
Outputs: calibration and metrics on the console, figures (PNG), calibration (calibration.txt) and the processed
data (estimates.csv: one row per sample, encoder, calibrated IMU and every estimate) in --out.
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from galileo_imu import estimators as E                       # noqa: E402
from galileo_imu import protocol as P, record as R            # noqa: E402

# column names of estimates.csv (no commas or spaces: any spreadsheet reads it)
COLUMNS = {
    "gyro integration": "theta_gyro_int_deg",
    "accelerometer tilt": "theta_acc_deg",
    "accel. tilt, compensated": "theta_acc_comp_deg",
    "complementary": "theta_complementary_deg",
    "complementary PI": "theta_complementary_pi_deg",
    "Kalman (IMU only)": "theta_kalman_deg",
    "encoder, backward difference": "omega_enc_diff_dps",
    "encoder, causal Savitzky–Golay": "omega_enc_savgol_dps",
    "gyroscope (calibrated)": "omega_gyro_dps",
    "encoder + gyro (Kalman)": "omega_enc_gyro_kf_dps",
    # offline (non-causal), --mode all
    "accel. tilt, compensated, centred α [offline]": "theta_acc_comp_centred_deg",
    "encoder, central difference [offline]": "omega_enc_central_diff_dps",
    "encoder, centred Savitzky–Golay [offline]": "omega_enc_savgol_centred_dps",
    "encoder + gyro (Kalman RTS) [offline]": "omega_enc_gyro_rts_dps",
}


def column(label):
    return COLUMNS.get(label.split(" (τ")[0], label)


def load(args):
    if args.simulate:
        from galileo_imu import simulate as S
        data, truth = S.simulate_stream(t_end=args.duration, seed=args.seed)
        parser, rec = P.StreamParser(), R.Recorder()
        for kind, obj in parser.feed(data):
            rec.add(kind, obj)
        path = os.path.join(args.out, "simulated_recording.csv")
        with open(path, "w") as f:
            f.write(rec.to_csv())
        df, meta = R.load_csv(path)
        print(f"Simulated recording written to {path} ({len(df)} samples, {parser.stats.lost_samples} lost)")
        return df, meta, truth, (args.free if args.free is not None else 23.0)
    df, meta = R.load_csv(args.csv)
    if meta.get("mode") == 0 or df["gx_dps"].isna().all():
        raise SystemExit("This recording has no IMU data (TP mode): record it in IMU mode.")
    free = args.free if args.free is not None else meta.get("release_s")
    if free is not None:
        print(f"Release (start of the free oscillation) at {free:.2f} s")
    return df, meta, None, free


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="?")
    ap.add_argument("--simulate", action="store_true")
    ap.add_argument("--duration", type=float, default=60.0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--free", type=float, default=None, help="release time (s): start of the free oscillation")
    ap.add_argument("--tau", type=float, default=1.0, help="time constant of the complementary filter (s)")
    ap.add_argument("--zeta", type=float, default=1.0,
                    help="damping of the PI estimator (Kp = 1/tau, Ki = (Kp/2ζ)²); default 1")
    ap.add_argument("--keep-bias", action="store_true",
                    help="do not remove the gyro bias measured at rest (as if it had not been measured): "
                         "shows the permanent error of the P filter and the bias estimate of the PI")
    ap.add_argument("--mode", choices=("causal", "all"), default="causal",
                    help="causal: only real-time estimators (default); all: also the offline (non-causal) ones")
    ap.add_argument("--out", default="results")
    ap.add_argument("--no-plots", action="store_true")
    args = ap.parse_args()
    if not args.simulate and not args.csv:
        ap.error("give a CSV file or --simulate")
    os.makedirs(args.out, exist_ok=True)

    df, meta, truth, t_free = load(args)
    d = E.uniform_grid(df, rate=meta.get("rate"))
    t, dt = d["t"], d["dt"]
    cpr = meta.get("cpr", 1000)
    deg_count = 360.0 / (4 * cpr)
    motion = (0, t_free) if t_free else None
    cal = E.calibrate(d, motion=motion)
    print("\n== Calibration\n" + cal.summary())

    tau = cal.delay_ms * 1e-3
    w, fr, ft = E.imu_signals(d, cal)
    if args.keep_bias:
        w = w + cal.gyro_sign * cal.gyro_bias_dps[cal.gyro_axis] / cal.gyro_scale
        print("Gyro bias NOT removed (--keep-bias)")
    print(f"Mode: {args.mode}" + (" (real-time estimators only)" if args.mode == "causal" else
                                   " (real-time and offline estimators)"))
    th_enc = d["theta_enc"]
    th0 = E.shift(th_enc, dt, -tau)[0]
    est = {
        "gyro integration": E.gyro_integration(w, dt, th0),
        "accelerometer tilt": E.accel_tilt(fr, ft),
        "accel. tilt, compensated": E.accel_tilt_compensated(fr, ft, w, dt, cal.r_m),
    }
    est[f"complementary (τ={args.tau:g} s)"] = E.complementary(w, est["accel. tilt, compensated"], dt, args.tau)
    kp, ki = E.pi_gains(args.tau, args.zeta)
    th_pi, b_pi = E.complementary_pi(w, est["accel. tilt, compensated"], dt, kp, ki)
    est[f"complementary PI (τ={args.tau:g} s, ζ={args.zeta:g})"] = th_pi
    est["Kalman (IMU only)"] = E.kalman_imu(w, est["accel. tilt, compensated"], dt)[0]
    if args.mode == "all":
        est["accel. tilt, compensated, centred α [offline]"] = E.accel_tilt_compensated(fr, ft, w, dt, cal.r_m,
                                                                                        causal=False)
    print(f"PI estimator: Kp = {kp:.4g} 1/s, Ki = {ki:.4g} 1/s²; bias estimate at the end {b_pi[-1]:+.4f} °/s")
    # the IMU sample is tau older than the encoder: causal prediction x + tau·x' (x' = ω for the angles,
    # α (causal derivative of ω) for ω) brings every IMU estimate to the time of the encoder
    al = E.angular_acceleration(w, dt)
    est = {k: E.predict(v, w, tau) for k, v in est.items()}
    w_pred = E.predict(w, al, tau)

    rates = {
        "encoder, backward difference": E.backward_difference(th_enc, dt),
        "encoder, causal Savitzky–Golay": E.causal_derivative(th_enc, dt, window_s=0.06),
        "gyroscope (calibrated)": w_pred,
    }
    _, rates["encoder + gyro (Kalman)"], b_f = E.kalman_rts_encoder_gyro(th_enc, w_pred, dt,
                                                                         deg_per_count=deg_count, smooth=False)
    w_ref_offline = E.savgol_derivative(th_enc, dt)
    if args.mode == "all":
        rates["encoder, central difference [offline]"] = E.finite_difference(th_enc, dt)
        rates["encoder, centred Savitzky–Golay [offline]"] = w_ref_offline
        rates["encoder + gyro (Kalman RTS) [offline]"] = E.kalman_rts_encoder_gyro(
            th_enc, E.shift(w, dt, tau), dt, deg_per_count=deg_count)[1]

    # reference: truth (simulation), or the encoder alone (real data). For the rate the reference is the
    # centred Savitzky–Golay derivative of the encoder (offline: a reference for scoring, not an estimator); it
    # has its own noise (quantisation, ~1 °/s), so the errors of the rate estimates are upper bounds. (The
    # encoder + gyro fusion is not used as a reference: it contains the gyroscope, compared then with itself.)
    if truth is not None:
        th_ref = np.interp(t, truth["t"] - truth["t"][0], truth["theta_deg"])
        w_ref = np.interp(t, truth["t"] - truth["t"][0], truth["omega_dps"])
        ref_name = "true values (simulation)"
        w_ref_key = None
        est = {"encoder": th_enc, **est}
    else:
        w_ref_key = "encoder, centred Savitzky–Golay [offline]"
        th_ref, w_ref = th_enc, w_ref_offline
        ref_name = "encoder (angle) and its centred Savitzky–Golay derivative (rate, offline)"
    phases = {"all": t >= cal.rest_s}
    if t_free:
        phases = {"by hand": (t >= cal.rest_s) & (t < t_free), "free oscillation": t >= t_free + 0.5}

    print(f"\n== Angle estimators: RMS error (°) against {ref_name}")
    print(f"{'estimator':46s}" + "".join(f"{p:>18s}" for p in phases))
    for k, v in est.items():
        print(f"{k:46s}" + "".join(f"{E.rms(E.angle_diff(v[m], th_ref[m])):18.3f}" for m in phases.values()))
    print(f"\n== Angular velocity: RMS difference (°/s) against {ref_name}")
    print(f"{'estimate':46s}" + "".join(f"{p:>18s}" for p in phases))
    for k, v in rates.items():
        if k == w_ref_key:
            continue
        print(f"{k:46s}" + "".join(f"{E.rms(v[m] - w_ref[m]):18.3f}" for m in phases.values()))

    # processed data: one row per sample, on the encoder time base
    fr_cal, ft_cal = fr, ft                     # as measured (the IMU sample is tau older than the encoder)
    phase = np.full(len(t), "motion", dtype=object)
    phase[t < cal.rest_s] = "rest"
    if t_free:
        phase[(t >= cal.rest_s) & (t < t_free)] = "hand"
        phase[t >= t_free] = "free"
    cols = {"t_s": t, "phase": phase, "theta_enc_deg": th_enc,
            "acc_tan_g": ft_cal, "acc_rad_g": fr_cal}
    cols.update({column(k): v for k, v in est.items() if k != "encoder"})
    cols["bias_pi_dps"] = b_pi
    cols.update({column(k): v for k, v in rates.items()})
    cols["gyro_residual_bias_dps"] = b_f
    if truth is not None:
        cols["theta_true_deg"], cols["omega_true_dps"] = th_ref, w_ref
    else:
        cols["omega_ref_dps"] = w_ref           # reference for scoring the rates (offline), not an estimator
    # errors of every angle estimate against the reference (encoder, or truth in simulation), wrapped to ±180°,
    # and of every rate estimate against its reference
    for k, v in est.items():
        if k != "encoder":
            cols["err_" + column(k).removeprefix("theta_")] = E.angle_diff(v, th_ref)
    for k, v in rates.items():
        if k != w_ref_key:
            cols["err_" + column(k)] = v - w_ref
    path = os.path.join(args.out, "estimates.csv")
    pd.DataFrame(cols).to_csv(path, index=False, float_format="%.6g")
    with open(os.path.join(args.out, "calibration.txt"), "w") as f:
        f.write(cal.summary() + "\n")
    print(f"\nProcessed data written to {path}")

    if not args.no_plots:
        plots(args.out, t, th_ref, est, w_ref, rates, d, cal, t_free, ref_name)


def plots(out, t, th_ref, est, w_ref, rates, d, cal, t_free, ref_name):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(3, 1, figsize=(12, 10), sharex=True)
    axs[0].plot(t, th_ref, "k", lw=2.2, label="reference")
    for k, v in est.items():
        if k != "encoder":
            axs[0].plot(t, v, lw=1, label=k)
    axs[0].set_ylabel("θ (°)")
    axs[0].legend(loc="upper right", fontsize=8)
    axs[0].set_title(f"Angle estimators — reference: {ref_name}")
    for k, v in est.items():
        if k != "encoder":
            axs[1].plot(t, E.angle_diff(v, th_ref), lw=1, label=k)
    axs[1].set_ylabel("error (°)")
    axs[1].set_ylim(-30, 30)
    axs[2].plot(t, w_ref, "k", lw=2, label="reference")
    axs[2].plot(t, rates["gyroscope (calibrated)"], lw=1, label="gyroscope")
    axs[2].set_ylabel("θ' (°/s)")
    axs[2].set_xlabel("t (s)")
    axs[2].legend(loc="upper right", fontsize=8)
    for ax in axs:
        ax.grid(alpha=0.3)
        ax.axvline(cal.rest_s, color="grey", ls=":")
        if t_free:
            ax.axvline(t_free, color="grey", ls="--")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "angle_estimators.png"), dpi=130)

    # zoom on a turning point of the free oscillation: the quantisation of the encoder shows in θ'
    t0 = (t_free or cal.rest_s) + 10.0
    w_enc = rates["encoder, backward difference"]
    m = (t > t0) & (t < t0 + 2.0)
    if m.sum() > 10:
        i = np.argmin(np.abs(np.where(m, w_ref, np.inf)))
        z = (t > t[i] - 0.25) & (t < t[i] + 0.25)
        fig, ax = plt.subplots(figsize=(10, 5))
        ax.plot(t[z], w_enc[z], ".-", lw=0.8, label="encoder, backward difference")
        for k in ("encoder, causal Savitzky–Golay", "gyroscope (calibrated)", "encoder + gyro (Kalman)"):
            ax.plot(t[z], rates[k][z], lw=1.5, label=k)
        ax.plot(t[z], w_ref[z], "k--", lw=1, label="reference")
        ax.set_xlabel("t (s)")
        ax.set_ylabel("θ' (°/s)")
        ax.set_title("Angular velocity near a turning point")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(os.path.join(out, "angular_velocity_zoom.png"), dpi=130)

    w_enc_s = E.savgol_derivative(d["theta_enc"], d["dt"])
    w = cal.gyro_sign * (d["g"][:, cal.gyro_axis] - cal.gyro_bias_dps[cal.gyro_axis])
    mm = (t >= cal.rest_s) & (t <= (t_free or t[-1]))
    tau, taus, errs = E.estimate_delay(w_enc_s[mm], w[mm], d["dt"])
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(taus * 1e3, errs / errs.min(), lw=1.5)
    ax.axvline(tau * 1e3, color="r", ls="--", label=f"τ = {tau * 1e3:.1f} ms")
    ax.set_xlabel("delay of the IMU sample τ (ms)")
    ax.set_ylabel("residual / minimum")
    ax.set_yscale("log")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(out, "delay_estimation.png"), dpi=130)
    print(f"Figures written to {out}/")


if __name__ == "__main__":
    main()
