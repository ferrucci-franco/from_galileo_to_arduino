"""Tests of the protocol codec and of the analysis on a simulated recording (python -m pytest python/tests)."""
import os
import random
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from galileo_imu import protocol as P, record as R, simulate as S, estimators as E   # noqa: E402


def test_crc_check_value():
    assert P.crc16(b"123456789") == 0x29B1


def test_frame_lengths():
    assert len(P.encode_fast(1, 0, 0, 0, (0, 0, 0), (0, 0, 0))) == 28
    assert len(P.encode_slow(1, 0, 0, (0, 0, 0), 0, 0)) == 24
    assert len(P.encode_config(P.Config())) == 22


def test_roundtrip_with_noise_and_chunks():
    frames = [P.encode_fast(i, 0x30, 1000 * i, -i, (i, -i, 2 * i), (3, 4, 5)) for i in range(1, 200)]
    data = b"Time: 0 ms, Angle: 0.0\r\n#OK IMU\r\n" + P.encode_config(P.Config(cfg_id=3))
    for i, f in enumerate(frames):
        data += f
        if i == 50:
            data += b"\x00\xA5\x13garbage"                       # noise between frames
        if i == 80:
            bad = bytearray(f)
            bad[10] ^= 0xFF                                       # corrupted copy: CRC error, then resync
            data += bytes(bad)
    data += P.encode_text("#OK STOP") + b"Time: 20 ms, Angle: 1.5\r\n"
    p = P.StreamParser()
    ev = []
    rnd = random.Random(1)
    i = 0
    while i < len(data):
        n = rnd.randint(1, 40)
        ev += p.feed(data[i:i + n])
        i += n
    fast = [o for k, o in ev if k == "fast"]
    assert len(fast) == 199
    assert [s.seq for s in fast] == list(range(1, 200))
    assert fast[10].enc == -11 and fast[10].g == (11, -11, 22)
    assert p.stats.crc_errors == 1
    assert ev[-1] == ("line", "Time: 20 ms, Angle: 1.5")
    assert p.mode == 0


def test_simulation_calibration_and_estimators(tmp_path):
    data, truth = S.simulate_stream(t_end=40, seed=3)
    p, rec = P.StreamParser(), R.Recorder()
    for k, o in p.feed(data):
        rec.add(k, o)
    path = tmp_path / "sim.csv"
    path.write_text(rec.to_csv())
    df, meta = R.load_csv(path)
    assert meta["rate"] == 200 and meta["gyro_fs"] == 1000
    d = E.uniform_grid(df, rate=200)
    cal = E.calibrate(d, motion=(0, 23))
    assert cal.gyro_axis == 2 and cal.gyro_sign == 1
    assert abs(cal.gyro_scale - 1.012) < 0.003
    assert 0.8 < cal.delay_ms < 2.2
    assert abs(cal.r_m - 0.05) < 0.003
    np.testing.assert_allclose(cal.gyro_bias_dps, truth["gyro_bias_dps"], atol=0.02)
    # accelerometer gains and offsets (body x radial, y tangential; signed axes as in the calibration)
    assert abs(cal.acc_M[0][0] - truth["acc_gain"][1]) < 0.005 and abs(cal.acc_M[1][1] - truth["acc_gain"][0]) < 0.005
    assert abs(cal.acc_b_g[0] - cal.acc_tan_sign * truth["acc_bias_g"][1]) < 0.005
    assert abs(cal.acc_b_g[1] - cal.acc_radial_sign * truth["acc_bias_g"][0]) < 0.005
    w, fr, ft = E.imu_signals(d, cal)
    th_acc = E.accel_tilt_compensated(fr, ft, w, d["dt"], cal.r_m)
    th_c = E.shift(E.complementary(w, th_acc, d["dt"], 1.0), d["dt"], cal.delay_ms * 1e-3)
    th_ref = np.interp(d["t"], truth["t"] - truth["t"][0], truth["theta_deg"])
    m = d["t"] > 24
    assert E.rms(E.angle_diff(th_c[m], th_ref[m])) < 0.2
    assert E.angle_diff(370.0, 5.0) == 5.0 and E.angle_diff(-179.0, 179.0) == 2.0
