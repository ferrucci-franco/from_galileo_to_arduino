"""Turn decoded events into a table in physical units, and read/write the CSV format shared with the web app.

CSV format (one row per fast sample; the slow columns are filled only on the row whose seq matches a slow
frame, empty otherwise). Lines starting with '#' are metadata.

    # galileo_to_arduino_imu CSV v1
    # fw=2.0 rate=200 odr=416 gyro_fs=1000 acc_fs=8 mag_fs=4 cpr=1000 imu_mask=7
    t_s,seq,enc,theta_enc_deg,gx_dps,gy_dps,gz_dps,ax_g,ay_g,az_g,button,i2c_err,cfg_id,mx_gauss,my_gauss,mz_gauss,p_hPa,T_C
"""
from __future__ import annotations

import io

import numpy as np

from .protocol import Config, FastSample, SlowSample

COLUMNS = ["t_s", "seq", "enc", "theta_enc_deg", "gx_dps", "gy_dps", "gz_dps", "ax_g", "ay_g", "az_g",
           "button", "i2c_err", "cfg_id", "mx_gauss", "my_gauss", "mz_gauss", "p_hPa", "T_C"]


class Recorder:
    """Accumulates fast/slow samples; applies the scale factors of the configuration with the same cfg_id."""

    def __init__(self):
        self.configs: dict[int, Config] = {}
        self.rows: list[list] = []
        self.first_config: Config | None = None
        self._t0 = None
        self._t_prev = None
        self._wrap = 0
        self._last_seq_row: dict[int, int] = {}

    def add(self, kind, obj):
        if kind == "config":
            self.configs[obj.cfg_id] = obj
            if self.first_config is None:
                self.first_config = obj
        elif kind == "fast":
            self._add_fast(obj)
        elif kind == "slow":
            self._add_slow(obj)

    def _time(self, t_us):
        if self._t_prev is not None and t_us < self._t_prev and self._t_prev - t_us > 2 ** 31:
            self._wrap += 2 ** 32
        self._t_prev = t_us
        t = t_us + self._wrap
        if self._t0 is None:
            self._t0 = t
        return (t - self._t0) * 1e-6

    def _add_fast(self, s: FastSample):
        c = self.configs.get(s.cfg_id)
        if c is None:
            return                                 # no scale known yet: skip
        row = [self._time(s.t_us), s.seq, s.enc, s.enc * c.deg_per_count,
               *(v * c.gyro_scale for v in s.g), *(v * c.acc_scale for v in s.a),
               s.flags & 1, (s.flags >> 1) & 1, s.cfg_id] + [None] * 5
        self._last_seq_row[s.seq] = len(self.rows)
        self.rows.append(row)

    def _add_slow(self, s: SlowSample):
        c = self.configs.get(s.flags >> 4)
        i = self._last_seq_row.get(s.seq)
        if c is None or i is None:
            return
        row = self.rows[i]
        if not s.flags & 0x04:
            row[13:16] = [v * c.mag_scale for v in s.m]
        if not s.flags & 0x08:
            row[16] = s.p_raw / 4096.0
            row[17] = s.temp_raw / 100.0

    def metadata(self) -> str:
        c = self.first_config or Config()
        return (f"# galileo_to_arduino_imu CSV v1\n# fw={c.fw_major}.{c.fw_minor} rate={c.rate} odr={c.odr} "
                f"gyro_fs={c.gyro_fs} acc_fs={c.acc_fs} mag_fs={c.mag_fs} cpr={c.cpr} imu_mask={c.imu_mask}\n")

    def to_csv(self) -> str:
        out = io.StringIO()
        out.write(self.metadata())
        out.write(",".join(COLUMNS) + "\n")
        for r in self.rows:
            out.write(",".join(_fmt(v) for v in r) + "\n")
        return out.getvalue()


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    return f"{v:.6g}"


def load_csv(path):
    """Read a CSV written by the web app or by acquire_imu.py: returns (pandas.DataFrame, metadata dict)."""
    import pandas as pd
    meta = {}
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            if not line.startswith("#"):
                break
            for tok in line[1:].split():
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    try:
                        meta[k] = float(v) if "." in v else int(v)
                    except ValueError:
                        meta[k] = v
    df = pd.read_csv(path, comment="#", encoding="utf-8-sig")
    return df, meta
