#!/usr/bin/env python3
"""Record the bench in IMU mode from Python (alternative to the web app), and save the same CSV format.

    python acquire_imu.py --port COM5 --seconds 60 --rate 200 --gyro 1000 --acc 8 -o recording.csv
    python acquire_imu.py --list                     # list the serial ports

Suggested protocol: keep the pendulum still for 3–5 s (gyroscope bias), move it by hand for 20–30 s without
hitting it and without full turns, bring it to about 90°, hold it a moment and release it; note the release
time and pass it to analyze_imu.py --free.
Needs pyserial (pip install pyserial).
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from galileo_imu import protocol as P, record as R            # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--rate", type=int, default=200, choices=[50, 100, 200])
    ap.add_argument("--gyro", type=int, default=1000, choices=[125, 250, 500, 1000, 2000])
    ap.add_argument("--acc", type=int, default=8, choices=[2, 4, 8, 16])
    ap.add_argument("--mag", type=int, default=4, choices=[4, 8, 12, 16])
    ap.add_argument("-o", "--output", default=time.strftime("imu_%Y-%m-%d_%H-%M-%S.csv"))
    args = ap.parse_args()

    import serial
    import serial.tools.list_ports
    if args.list or not args.port:
        for p in serial.tools.list_ports.comports():
            print(f"{p.device:12s} {p.description}")
        if not args.port:
            return
    ser = serial.Serial(args.port, 115200, timeout=0.05)
    print("Waiting for the board (reset on port opening)…")
    time.sleep(2.0)
    ser.reset_input_buffer()
    parser, rec = P.StreamParser(), R.Recorder()

    def command(text, expect="#"):
        ser.write((text + "\n").encode())
        t0 = time.time()
        while time.time() - t0 < 2.0:
            for kind, obj in parser.feed(ser.read(256)):
                if kind in ("line", "text") and obj.startswith(expect):
                    return obj
                rec.add(kind, obj)
        raise SystemExit(f"no reply to {text}")

    print(command("#VER"))
    for name, val in (("RATE", args.rate), ("GYRO", args.gyro), ("ACC", args.acc), ("MAG", args.mag)):
        reply = command(f"#CFG {name} {val}")
        if not reply.startswith("#OK"):
            raise SystemExit(reply)
    reply = command("#IMU")
    print(reply)
    if not reply.startswith("#OK IMU"):
        raise SystemExit("IMU not found: check the AltIMU-10 v6 wiring (SDA/SCL, 5V, GND)")
    print(f"Recording {args.seconds:g} s… (Ctrl+C to stop earlier)")
    t0 = time.time()
    try:
        while time.time() - t0 < args.seconds:
            for kind, obj in parser.feed(ser.read(512)):
                rec.add(kind, obj)
            sys.stdout.write(f"\r{time.time() - t0:6.1f} s  {len(rec.rows):7d} samples  "
                             f"lost {parser.stats.lost_samples}  CRC errors {parser.stats.crc_errors}")
            sys.stdout.flush()
    except KeyboardInterrupt:
        pass
    ser.write(b"#STOP\n")
    time.sleep(0.2)
    ser.close()
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(rec.to_csv())
    print(f"\nSaved {len(rec.rows)} samples to {args.output}")


if __name__ == "__main__":
    main()
