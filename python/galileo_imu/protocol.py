"""Serial protocol of firmware galileo_to_arduino_imu v2 (see doc/serial_protocol.md).

- crc16(): CRC-16/CCITT-FALSE.
- build_frame() / encode_*(): frames exactly as the firmware sends them (used by the simulator and the tests).
- StreamParser: incremental decoder of the byte stream, in mode 0 (ASCII lines) and mode 1 (binary frames).
- Scale factors to physical units.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

SYNC = b"\xA5\x5A"
T_FAST, T_SLOW, T_CONFIG, T_TEXT = 0x01, 0x02, 0x03, 0x10
PAYLOAD_LEN = {T_FAST: 22, T_SLOW: 18, T_CONFIG: 16}

# Sensitivities (STMicroelectronics datasheets)
GYRO_DPS_PER_LSB = {125: 4.375e-3, 250: 8.75e-3, 500: 17.5e-3, 1000: 35e-3, 2000: 70e-3}
ACC_G_PER_LSB = {2: 0.061e-3, 4: 0.122e-3, 8: 0.244e-3, 16: 0.488e-3}
MAG_LSB_PER_GAUSS = {4: 6842.0, 8: 3421.0, 12: 2281.0, 16: 1711.0}


def crc16(data: bytes, crc: int = 0xFFFF) -> int:
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection, no final XOR)."""
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def build_frame(ftype: int, payload: bytes) -> bytes:
    body = bytes([ftype, len(payload)]) + payload
    return SYNC + body + struct.pack("<H", crc16(body))


@dataclass
class Config:
    cfg_id: int = 0
    fw_major: int = 2
    fw_minor: int = 0
    imu_mask: int = 7
    rate: int = 200
    odr: int = 416
    gyro_fs: int = 1000
    acc_fs: int = 8
    mag_fs: int = 4
    cpr: int = 1000
    slow_div: int = 10

    @property
    def gyro_scale(self) -> float:
        return GYRO_DPS_PER_LSB[self.gyro_fs]

    @property
    def acc_scale(self) -> float:
        return ACC_G_PER_LSB[self.acc_fs]

    @property
    def mag_scale(self) -> float:
        return 1.0 / MAG_LSB_PER_GAUSS[self.mag_fs]

    @property
    def deg_per_count(self) -> float:
        return 360.0 / (4 * self.cpr)


def encode_config(c: Config) -> bytes:
    p = struct.pack("<BBBBHHHBBHBB", c.cfg_id, c.fw_major, c.fw_minor, c.imu_mask, c.rate, c.odr, c.gyro_fs,
                    c.acc_fs, c.mag_fs, c.cpr, c.slow_div, 0)
    return build_frame(T_CONFIG, p)


def encode_fast(seq, flags, t_us, enc, g, a) -> bytes:
    p = struct.pack("<BBIi6h", seq & 0xFF, flags & 0xFF, t_us & 0xFFFFFFFF, enc, *g, *a)
    return build_frame(T_FAST, p)


def encode_slow(seq, flags, t_us, m, p_raw, temp_raw) -> bytes:
    p = struct.pack("<BBI3hih", seq & 0xFF, flags & 0xFF, t_us & 0xFFFFFFFF, *m, p_raw, temp_raw)
    return build_frame(T_SLOW, p)


def encode_text(text: str) -> bytes:
    return build_frame(T_TEXT, text.encode("ascii"))


@dataclass
class FastSample:
    seq: int
    flags: int
    t_us: int
    enc: int
    g: tuple
    a: tuple

    @property
    def cfg_id(self):
        return self.flags >> 4


@dataclass
class SlowSample:
    seq: int
    flags: int
    t_us: int
    m: tuple
    p_raw: int
    temp_raw: int


@dataclass
class ParserStats:
    frames: int = 0
    crc_errors: int = 0
    bad_len: int = 0
    skipped_bytes: int = 0
    lost_samples: int = 0


@dataclass
class StreamParser:
    """Incremental decoder. feed(bytes) returns a list of events:
    ('line', str) in mode 0, ('fast', FastSample), ('slow', SlowSample), ('config', Config), ('text', str).
    Mode 0 -> 1 when the line '#OK IMU' arrives; mode 1 -> 0 on the text frame '#OK STOP'."""
    mode: int = 0
    buf: bytearray = field(default_factory=bytearray)
    stats: ParserStats = field(default_factory=ParserStats)
    last_seq: int | None = None

    def feed(self, data: bytes) -> list:
        self.buf += data
        out = []
        while True:
            if self.mode == 0:
                i = self.buf.find(b"\n")
                if i < 0:
                    break
                line = self.buf[:i].decode("ascii", "replace").strip("\r")
                del self.buf[:i + 1]
                out.append(("line", line))
                if line.startswith("#OK IMU"):
                    self.mode = 1
                    self.last_seq = None
                continue
            # mode 1
            j = self.buf.find(SYNC)
            if j < 0:
                keep = 1 if self.buf[-1:] == b"\xA5" else 0
                self.stats.skipped_bytes += len(self.buf) - keep
                del self.buf[:len(self.buf) - keep]
                break
            if j > 0:
                self.stats.skipped_bytes += j
                del self.buf[:j]
            if len(self.buf) < 4:
                break
            ftype, ln = self.buf[2], self.buf[3]
            exp = PAYLOAD_LEN.get(ftype)
            if (exp is not None and ln != exp) or (ftype == T_TEXT and not 1 <= ln <= 60) or \
                    (exp is None and ftype != T_TEXT):
                self.stats.bad_len += 1
                del self.buf[:2]
                continue
            if len(self.buf) < 6 + ln:
                break
            body = bytes(self.buf[2:4 + ln])
            crc = self.buf[4 + ln] | (self.buf[5 + ln] << 8)
            if crc16(body) != crc:
                self.stats.crc_errors += 1
                del self.buf[:2]
                continue
            del self.buf[:6 + ln]
            self.stats.frames += 1
            pl = body[2:]
            if ftype == T_FAST:
                v = struct.unpack("<BBIi6h", pl)
                s = FastSample(v[0], v[1], v[2], v[3], v[4:7], v[7:10])
                if self.last_seq is not None:
                    self.stats.lost_samples += (s.seq - self.last_seq - 1) & 0xFF
                self.last_seq = s.seq
                out.append(("fast", s))
            elif ftype == T_SLOW:
                v = struct.unpack("<BBI3hih", pl)
                out.append(("slow", SlowSample(v[0], v[1], v[2], v[3:6], v[6], v[7])))
            elif ftype == T_CONFIG:
                v = struct.unpack("<BBBBHHHBBHBB", pl)
                out.append(("config", Config(*v[:11])))
            else:
                text = pl.decode("ascii", "replace")
                out.append(("text", text))
                if text.startswith("#OK STOP"):
                    self.mode = 0
        return out
