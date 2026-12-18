"""Generate the wiring diagram of the 'From Galileo to Arduino' bench as SVG.

Usage: python3 make_wiring_diagram.py OUT.svg [--board uno|mega] [--lang en|fr|es] [--app] [--imu]
       python3 make_wiring_diagram.py --all      (every diagram of this folder, SVG + PNG)

  --board  uno (Arduino UNO R3, the bench as designed) or mega (Arduino Mega 2560, same pins, same firmware)
  --lang   language of the texts (en, fr, es)
  --app    version for the Pendulum Analyser web app: no CPR, baud rate or sampling time, simpler legend
  --imu    with the AltIMU-10 v6 on the pendulum arm (I2C)
Pin assignment taken from Arduino/galileo_to_arduino/galileo_to_arduino.ino.
"""
import math
import os
import subprocess
import sys

def opt(name, default):
    a = sys.argv[1:]
    return a[a.index(name) + 1] if name in a else default


if "--all" in sys.argv[1:]:
    here = os.path.dirname(os.path.abspath(__file__))
    jobs = [("wiring_diagram_uno.svg", ["--board", "uno"]),
            ("wiring_diagram_mega.svg", ["--board", "mega"]),
            ("wiring_diagram_uno_altimu.svg", ["--board", "uno", "--imu"]),
            ("wiring_diagram_mega_altimu.svg", ["--board", "mega", "--imu"])]
    jobs += [(f"app/wiring_app_uno_{l}.svg", ["--board", "uno", "--app", "--lang", l]) for l in ("en", "fr", "es")]
    os.makedirs(os.path.join(here, "app"), exist_ok=True)
    for out_name, args in jobs:
        out_path = os.path.join(here, out_name)
        subprocess.run([sys.executable, os.path.abspath(__file__), out_path] + args, check=True)
        if not out_name.startswith("app/"):
            subprocess.run(["rsvg-convert", "-w", "1500", "-o", out_path[:-4] + ".png", out_path], check=True)
        print(out_name)
    sys.exit(0)

IMU = "--imu" in sys.argv[2:]
APP = "--app" in sys.argv[2:]
BOARD = opt("--board", "uno")
LANG = opt("--lang", "en")
assert BOARD in ("uno", "mega") and LANG in ("en", "fr", "es")
BOARD_NAME = {"uno": "Arduino UNO R3", "mega": "Arduino Mega 2560"}[BOARD]

TXT = {
    "title": {"en": "From Galileo to Arduino — wiring diagram", "fr": "From Galileo to Arduino — schéma de câblage",
              "es": "From Galileo to Arduino — diagrama de cableado"},
    "title_imu": {"en": "From Galileo to Arduino — wiring diagram with AltIMU-10 v6",
                  "fr": "From Galileo to Arduino — schéma de câblage avec AltIMU-10 v6",
                  "es": "From Galileo to Arduino — diagrama de cableado con AltIMU-10 v6"},
    "sub": {"en": "{b} · incremental encoder · MAX7219 display · front panel · PC (web app)",
            "fr": "{b} · codeur incrémental · afficheur MAX7219 · face avant · PC (application web)",
            "es": "{b} · encoder incremental · display MAX7219 · panel frontal · PC (aplicación web)"},
    "sub_imu": {"en": "{b} · incremental encoder · MAX7219 display · front panel · AltIMU-10 v6 (I²C) · PC (web app)",
                "fr": "{b} · codeur incrémental · afficheur MAX7219 · face avant · AltIMU-10 v6 (I²C) · PC (application web)",
                "es": "{b} · encoder incremental · display MAX7219 · panel frontal · AltIMU-10 v6 (I²C) · PC (aplicación web)"},
    "app_name": {"en": "Pendulum Analyser", "fr": "Analyseur de Pendule", "es": "Analizador de Péndulo"},
    "pc": {"en": "PC — web app {a}", "fr": "PC — application web {a}", "es": "PC — aplicación web {a}"},
    "pc_url": {"en": "ferrucci-lab.com/pendulum (Chrome / Edge)", "fr": "ferrucci-lab.com/pendulum (Chrome / Edge)",
               "es": "ferrucci-lab.com/pendulum (Chrome / Edge)"},
    "pc_link": {"en": "USB serial · 115200 baud · one angle every 20 ms",
                "fr": "USB série · 115200 bauds · un angle toutes les 20 ms",
                "es": "USB serie · 115200 baudios · un ángulo cada 20 ms"},
    "pc_link_app": {"en": "USB cable (serial link)", "fr": "Câble USB (liaison série)", "es": "Cable USB (enlace serie)"},
    "display": {"en": "MAX7219 — 8-digit 7-segment display", "fr": "MAX7219 — afficheur 8 chiffres à 7 segments",
                "es": "MAX7219 — display de 8 dígitos de 7 segmentos"},
    "panel": {"en": "Front panel", "fr": "Face avant", "es": "Panel frontal"},
    "b_copy": {"en": "B copy", "fr": "Copie de B", "es": "Copia de B"},
    "a_copy": {"en": "A copy", "fr": "Copie de A", "es": "Copia de A"},
    "scope": {"en": "scope", "fr": "oscillo", "es": "osciloscopio"},
    "button": {"en": "Push button", "fr": "Bouton-poussoir", "es": "Pulsador"},
    "zero": {"en": "angle = 0", "fr": "angle = 0", "es": "ángulo = 0"},
    "encoder": {"en": "Incremental encoder — 1000 CPR", "fr": "Codeur incrémental — 1000 CPR",
                "es": "Encoder incremental — 1000 CPR"},
    "encoder_app": {"en": "Incremental encoder", "fr": "Codeur incrémental", "es": "Encoder incremental"},
    "nc": {"en": "n.c.", "fr": "n.c.", "es": "n.c."},
    "connections": {"en": "Connections", "fr": "Connexions", "es": "Conexiones"},
}


def tr(key, **kw):
    return TXT[key][LANG].format(**kw)


W, H = 1500, 1000
FONT = "Helvetica, Arial, 'DejaVu Sans', sans-serif"
out = []


def add(s):
    out.append(s)


def text(x, y, s, size=12, fill="#222", anchor="middle", weight="normal", rotate=None, extra=""):
    tr = f' transform="rotate({rotate} {x} {y})"' if rotate is not None else ""
    add(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" fill="{fill}" '
        f'text-anchor="{anchor}" font-weight="{weight}"{tr} {extra}>{s}</text>')


def rpath(pts, r=12):
    """Polyline with rounded corners."""
    d = f"M {pts[0][0]} {pts[0][1]}"
    for i in range(1, len(pts) - 1):
        (x0, y0), (x1, y1), (x2, y2) = pts[i - 1], pts[i], pts[i + 1]
        l1 = math.hypot(x1 - x0, y1 - y0)
        l2 = math.hypot(x2 - x1, y2 - y1)
        rr = min(r, l1 / 2, l2 / 2)
        ax, ay = x1 - (x1 - x0) / l1 * rr, y1 - (y1 - y0) / l1 * rr
        bx, by = x1 + (x2 - x1) / l2 * rr, y1 + (y2 - y1) / l2 * rr
        d += f" L {ax:.1f} {ay:.1f} Q {x1} {y1} {bx:.1f} {by:.1f}"
    d += f" L {pts[-1][0]} {pts[-1][1]}"
    return d


def wire(pts, color, width=4.5):
    d = rpath(pts)
    add(f'<path d="{d}" fill="none" stroke="#1d1d1d" stroke-opacity="0.45" stroke-width="{width + 2.5}" '
        f'stroke-linecap="round" stroke-linejoin="round"/>')
    add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" '
        f'stroke-linecap="round" stroke-linejoin="round"/>')
    for (x, y) in (pts[0], pts[-1]):
        add(f'<circle cx="{x}" cy="{y}" r="3.2" fill="#1d1d1d"/>')


def gnd(x, y):
    """Ground symbol hanging from (x, y)."""
    add(f'<g stroke="#1d1d1d" stroke-width="2.2" stroke-linecap="round">'
        f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + 10}"/>'
        f'<line x1="{x - 10}" y1="{y + 10}" x2="{x + 10}" y2="{y + 10}"/>'
        f'<line x1="{x - 6}" y1="{y + 15}" x2="{x + 6}" y2="{y + 15}"/>'
        f'<line x1="{x - 2.5}" y1="{y + 20}" x2="{x + 2.5}" y2="{y + 20}"/></g>')


def vcc(x, y):
    """+5V flag hanging from (x, y)."""
    add(f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + 8}" stroke="#c0392b" stroke-width="2.2"/>')
    add(f'<rect x="{x - 16}" y="{y + 8}" width="32" height="17" rx="4" fill="#c0392b"/>')
    text(x, y + 21, "5V", 11, "#fff", weight="bold")


# ---------------------------------------------------------------- canvas
add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">')
add("""<defs>
<linearGradient id="metal" x1="0" y1="0" x2="1" y2="1">
 <stop offset="0" stop-color="#f4f6f7"/><stop offset="0.5" stop-color="#aab3b9"/><stop offset="1" stop-color="#e3e7ea"/></linearGradient>
<radialGradient id="btn" cx="0.4" cy="0.35" r="0.7">
 <stop offset="0" stop-color="#ffffff"/><stop offset="0.6" stop-color="#b9c1c7"/><stop offset="1" stop-color="#7d868c"/></radialGradient>
<linearGradient id="board" x1="0" y1="0" x2="0" y2="1">
 <stop offset="0" stop-color="#00a2a8"/><stop offset="1" stop-color="#008a90"/></linearGradient>
<linearGradient id="pcb" x1="0" y1="0" x2="0" y2="1">
 <stop offset="0" stop-color="#2459b8"/><stop offset="1" stop-color="#1b4592"/></linearGradient>
<filter id="sh" x="-5%" y="-5%" width="110%" height="115%">
 <feDropShadow dx="0" dy="3" stdDeviation="3" flood-opacity="0.25"/></filter>
<filter id="glow"><feGaussianBlur stdDeviation="1.4" result="b"/>
 <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
</defs>""")
add(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
add(f'<rect x="8" y="8" width="{W - 16}" height="{H - 16}" rx="16" fill="#fbfcfd" stroke="#dfe4e8"/>')
text(W / 2, 50, tr("title_imu" if IMU else "title"), 27, "#1d2b36", weight="bold")
text(W / 2, 78, tr("sub_imu" if IMU else "sub", b=BOARD_NAME), 15, "#5d6d7e")

# ---------------------------------------------------------------- Arduino board (UNO R3 or Mega 2560)
# The headers D0..D13, POWER and A0.. sit at the same place on both boards, so the wires are the same.
BX, BY, BH = 330, 520, 370
BW = 700 if BOARD == "mega" else 530
add(f'<g filter="url(#sh)"><rect x="{BX}" y="{BY}" width="{BW}" height="{BH}" rx="14" fill="url(#board)" stroke="#00666b" stroke-width="2"/></g>')
for hx, hy in ((BX + 22, BY + 22), (BX + BW - 22, BY + BH - 22), (BX + 22, BY + BH - 22), (BX + BW - 60, BY + 22)):
    add(f'<circle cx="{hx}" cy="{hy}" r="8" fill="#fbfcfd" stroke="#c9a34a" stroke-width="3"/>')
# USB-B and DC jack
add(f'<rect x="296" y="556" width="62" height="58" rx="4" fill="url(#metal)" stroke="#7f8c8d" stroke-width="1.5"/>')
add('<rect x="304" y="570" width="34" height="30" rx="3" fill="#2d3436"/>')
add('<rect x="300" y="790" width="66" height="54" rx="5" fill="#1e1e1e"/>')
add('<circle cx="320" cy="817" r="10" fill="#3d3d3d"/>')
if BOARD == "mega":
    add('<g transform="rotate(45 850 705)"><rect x="805" y="660" width="90" height="90" rx="4" fill="#1e1e1e"/>'
        '<circle cx="818" cy="673" r="4" fill="#3a3a3a"/></g>')
    text(850, 709, "ATmega2560", 9, "#c8c8c8")
    text(395, 700, "ARDUINO", 36, "#ffffff", anchor="start", weight="bold", extra='letter-spacing="2"')
    text(397, 735, "MEGA 2560", 24, "#e8fbfb", anchor="start", weight="bold", extra='letter-spacing="3"')
else:
    # ATmega328P in DIP-28
    add('<rect x="650" y="688" width="170" height="44" rx="3" fill="#1e1e1e"/>')
    add('<circle cx="660" cy="710" r="4" fill="#3a3a3a"/>')
    for k in range(14):
        for yy in (683, 732):
            add(f'<rect x="{656 + k * 12}" y="{yy}" width="6" height="5" fill="#b9c1c7"/>')
    text(735, 714, "ATmega328P", 10, "#c8c8c8")
    text(395, 700, "ARDUINO", 36, "#ffffff", anchor="start", weight="bold", extra='letter-spacing="2"')
    text(397, 735, "UNO R3", 24, "#e8fbfb", anchor="start", weight="bold", extra='letter-spacing="3"')

PITCH = 18
pins = {}


def header(labels, x0, y, label_side):
    n = len(labels)
    add(f'<rect x="{x0 - 10}" y="{y - 10}" width="{(n - 1) * PITCH + 20}" height="20" rx="2" fill="#1f1f1f"/>')
    for i, lab in enumerate(labels):
        x = x0 + i * PITCH
        add(f'<rect x="{x - 4}" y="{y - 4}" width="8" height="8" fill="#5a5a5a" stroke="#8a8a8a" stroke-width="0.8"/>')
        if lab:
            pins.setdefault(lab, (x, y))
            if label_side == "below":
                text(x + 3.5, y + 16, lab, 9, "#ffffff", anchor="end", rotate=-90)
            else:
                text(x + 3.5, y - 16, lab, 9, "#ffffff", anchor="start", rotate=-90)


TY = 540
header(["SCL", "SDA", "AREF", "GND", "13", "12", "11", "10", "9", "8"], 440, TY, "below")
header(["7", "6", "5", "4", "3", "2", "TX 1", "RX 0"], 620, TY, "below")
text(673, 612, "DIGITAL (PWM ~)", 10, "#e8fbfb", weight="bold")
BYB = 870
header(["", "IOREF", "RESET", "3.3V", "5V", "GND", "GND", "VIN"], 560, BYB, "above")
text(623, 806, "POWER", 10, "#e8fbfb", weight="bold")
if BOARD == "mega":
    header(["14", "15", "16", "17", "18", "19", "20", "21"], 764, TY, "below")
    text(827, 612, "COMMUNICATION", 10, "#e8fbfb", weight="bold")
    header(["A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7"], 712, BYB, "above")
    header(["A8", "A9", "A10", "A11", "A12", "A13", "A14", "A15"], 856, BYB, "above")
    text(847, 806, "ANALOG IN", 10, "#e8fbfb", weight="bold")
    # right double header 22..53 (decorative)
    add('<rect x="982" y="566" width="38" height="282" rx="2" fill="#1f1f1f"/>')
    for r in range(17):
        for cx in (992, 1010):
            add(f'<rect x="{cx - 4}" y="{575 + r * 16 - 4}" width="8" height="8" fill="#5a5a5a" stroke="#8a8a8a" stroke-width="0.8"/>')
    text(1001, 560, "22–53", 9, "#e8fbfb", weight="bold")
else:
    header(["A0", "A1", "A2", "A3", "A4", "A5"], 712, BYB, "above")
    text(757, 806, "ANALOG IN", 10, "#e8fbfb", weight="bold")


def hl(pin, color):
    x, y = pins[pin]
    add(f'<circle cx="{x}" cy="{y}" r="8" fill="none" stroke="{color}" stroke-width="3"/>')


# ---------------------------------------------------------------- PC + USB
add('<g filter="url(#sh)"><rect x="48" y="588" width="204" height="130" rx="8" fill="#2d3436"/></g>')
add('<rect x="58" y="598" width="184" height="110" rx="3" fill="#f4f7fb"/>')
add('<rect x="58" y="598" width="184" height="16" fill="#1f6feb"/>')
text(64, 610, tr("app_name"), 10, "#fff", anchor="start", weight="bold")
sine = " ".join(f"{70 + i * 2:.1f},{662 - 34 * math.exp(-i / 45) * math.cos(i / 6.5):.1f}" for i in range(80))
add(f'<polyline points="{sine}" fill="none" stroke="#d63031" stroke-width="2"/>')
add('<line x1="70" y1="662" x2="232" y2="662" stroke="#b2bec3" stroke-width="1"/>')
add('<path d="M 30 718 L 270 718 L 282 738 L 18 738 Z" fill="#636e72"/>')
add('<rect x="120" y="721" width="60" height="5" rx="2" fill="#4a5459"/>')
text(150, 762, ("PC — " + tr("app_name")) if APP else tr("pc", a=tr("app_name")), 13, "#1d2b36", weight="bold")
if not APP:
    text(150, 780, tr("pc_url"), 12, "#5d6d7e")
add('<path d="M 270 728 C 285 728 285 586 300 586" fill="none" stroke="#2d3436" stroke-width="8" stroke-linecap="round"/>')
text(150, 800 if not APP else 780, tr("pc_link_app" if APP else "pc_link"), 12, "#5d6d7e")

# ---------------------------------------------------------------- MAX7219 display
add('<g filter="url(#sh)"><rect x="40" y="140" width="360" height="150" rx="8" fill="url(#pcb)" stroke="#143470" stroke-width="1.5"/></g>')
add('<rect x="58" y="156" width="324" height="92" rx="4" fill="#111111"/>')
SEG = {"-": "g", "1": "bc", "2": "abged", "3": "abgcd", "7": "abc", " ": ""}


def digit(x, y, ch, w=26, h=56, t=5.5):
    on = SEG[ch]
    segs = {"a": (t, 0, w - 2 * t, t), "b": (w - t, t, t, h / 2 - 1.5 * t), "c": (w - t, h / 2 + 0.5 * t, t, h / 2 - 1.5 * t),
            "d": (t, h - t, w - 2 * t, t), "e": (0, h / 2 + 0.5 * t, t, h / 2 - 1.5 * t), "f": (0, t, t, h / 2 - 1.5 * t),
            "g": (t, h / 2 - t / 2, w - 2 * t, t)}
    add(f'<g transform="translate({x} {y}) skewX(-7)">')
    for k, (sx, sy, sw, sh) in segs.items():
        col = "#ff3b2f" if k in on else "#2a1110"
        flt = ' filter="url(#glow)"' if k in on else ""
        add(f'<rect x="{sx:.1f}" y="{sy:.1f}" width="{sw:.1f}" height="{sh:.1f}" rx="2" fill="{col}"{flt}/>')
    add(f'<circle cx="{w + 4}" cy="{h - 2}" r="2.6" fill="#3a1412"/></g>')


for i, ch in enumerate("     -37"):
    digit(72 + i * 38, 174, ch)
text(220, 132, tr("display"), 14, "#1d2b36", weight="bold")
DISP = {"VCC": 220, "GND": 250, "DIN": 280, "CS": 310, "CLK": 340}
for name, x in DISP.items():
    add(f'<rect x="{x - 5}" y="{276}" width="10" height="10" fill="#d4af37" stroke="#8a6d1a"/>')
    text(x, 268, name, 10, "#ffffff", weight="bold")

# ---------------------------------------------------------------- front panel (A): green sockets + button
add('<g filter="url(#sh)"><rect x="715" y="150" width="300" height="150" rx="10" fill="#262626"/></g>')
text(865, 138, tr("panel"), 14, "#1d2b36", weight="bold")


def banana(x, y, color, dark):
    add(f'<circle cx="{x}" cy="{y}" r="27" fill="url(#metal)" stroke="#6c757d"/>')
    add(f'<circle cx="{x}" cy="{y}" r="20" fill="{color}" stroke="{dark}" stroke-width="3"/>')
    add(f'<circle cx="{x}" cy="{y}" r="7" fill="#d9b44a" stroke="#8a6d1a" stroke-width="1.5"/>')
    add(f'<circle cx="{x}" cy="{y}" r="3" fill="#2b2b2b"/>')


banana(770, 205, "#2ecc71", "#1e8449")
banana(850, 205, "#2ecc71", "#1e8449")
text(770, 256, tr("b_copy"), 12, "#ffffff", weight="bold")
text(850, 256, tr("a_copy"), 12, "#ffffff", weight="bold")
text(770, 272, tr("scope"), 10, "#b2bec3")
text(850, 272, tr("scope"), 10, "#b2bec3")
# push button with blue LED ring
add('<circle cx="950" cy="205" r="31" fill="url(#metal)" stroke="#6c757d"/>')
add('<circle cx="950" cy="205" r="24" fill="none" stroke="#4aa3ff" stroke-width="4" filter="url(#glow)"/>')
add('<circle cx="950" cy="205" r="19" fill="url(#btn)" stroke="#8a949a"/>')
text(950, 256, tr("button"), 12, "#ffffff", weight="bold")
text(950, 272, tr("zero"), 10, "#b2bec3")

# ---------------------------------------------------------------- front panel (B): red + black sockets
add('<g filter="url(#sh)"><rect x="1305" y="150" width="170" height="150" rx="10" fill="#262626"/></g>')
text(1390, 138, tr("panel"), 14, "#1d2b36", weight="bold")
banana(1350, 205, "#e74c3c", "#922b21")
banana(1430, 205, "#2b2b2b", "#000000")
add('<circle cx="1430" cy="205" r="20" fill="none" stroke="#555" stroke-width="2"/>')
text(1350, 256, "TX", 12, "#ffffff", weight="bold")
text(1350, 272, tr("scope"), 10, "#b2bec3")
text(1430, 256, "GND", 12, "#ffffff", weight="bold")
text(1430, 272, tr("scope"), 10, "#b2bec3")

# ---------------------------------------------------------------- encoder
EX, EY = 1160, 192
text(EX, 100, tr("encoder_app" if APP else "encoder"), 14, "#1d2b36", weight="bold")
add(f'<g filter="url(#sh)"><circle cx="{EX}" cy="{EY}" r="78" fill="url(#metal)" stroke="#6c757d" stroke-width="1.5"/></g>')
add(f'<circle cx="{EX}" cy="{EY}" r="64" fill="#2f3640"/>')
add(f'<circle cx="{EX}" cy="{EY}" r="58" fill="#dfe6e9"/>')
for k in range(48):
    a = 2 * math.pi * k / 48
    x1, y1 = EX + 46 * math.cos(a), EY + 46 * math.sin(a)
    x2, y2 = EX + 56 * math.cos(a), EY + 56 * math.sin(a)
    add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#2f3640" stroke-width="3.2"/>')
add(f'<circle cx="{EX}" cy="{EY}" r="40" fill="#b2bec3"/>')
add(f'<circle cx="{EX}" cy="{EY}" r="13" fill="url(#metal)" stroke="#57606f" stroke-width="2"/>')
add(f'<rect x="{EX - 2}" y="{EY - 13}" width="4" height="9" fill="#57606f"/>')
# cable + terminal block
add(f'<path d="M {EX} {EY + 78} L {EX} 292" stroke="#2d3436" stroke-width="10" stroke-linecap="round"/>')
add('<rect x="1066" y="290" width="186" height="32" rx="5" fill="#3d4448"/>')
ENC = {"B": 1085, "A": 1115, "Z": 1145, "+V": 1190, "0V": 1225}
for name, x in ENC.items():
    add(f'<circle cx="{x}" cy="316" r="4.5" fill="#d4af37" stroke="#8a6d1a"/>')
    text(x, 304, name, 10, "#ffffff", weight="bold")

# ---------------------------------------------------------------- wires
C = {"DIN": "#7d5fff", "CS": "#a4b0be", "CLK": "#57606f",
     "A": "#e67e22", "B": "#2e86de", "BTN": "#16a085", "TX": "#c0392b"}
# display (leaves the module downwards, enters D10..D12 from above)
wire([(340, 286), (340, 330), (566, 330), (566, TY - 4)], C["CLK"])
wire([(310, 286), (310, 350), (548, 350), (548, TY - 4)], C["CS"])
wire([(280, 286), (280, 370), (530, 370), (530, TY - 4)], C["DIN"])
wire([(220, 286), (220, 300), (185, 300), (185, 316)], "#c0392b", 3.5)
vcc(185, 316)
wire([(250, 286), (250, 318)], "#1d1d1d", 3.5)
gnd(250, 318)
# front panel A
wire([(638, TY - 4), (638, 345), (770, 345), (770, 300)], C["B"])
wire([(656, TY - 4), (656, 365), (850, 365), (850, 300)], C["A"])
wire([(674, TY - 4), (674, 385), (935, 385), (935, 300)], C["BTN"])
wire([(966, 300), (966, 318)], "#1d1d1d", 3.5)
gnd(966, 318)
# encoder
wire([(692, TY - 4), (692, 405), (1085, 405), (1085, 320)], C["B"])
wire([(710, TY - 4), (710, 425), (1115, 425), (1115, 320)], C["A"])
wire([(1190, 320), (1190, 332)], "#c0392b", 3.5)
vcc(1190, 332)
wire([(1225, 320), (1225, 334)], "#1d1d1d", 3.5)
gnd(1225, 334)
add('<line x1="1145" y1="320" x2="1145" y2="342" stroke="#95a5a6" stroke-width="3" stroke-dasharray="4 3"/>')
add('<line x1="1139" y1="342" x2="1151" y2="342" stroke="#95a5a6" stroke-width="3"/>')
text(1145, 360, tr("nc"), 11, "#7f8c8d")
# front panel B
wire([(728, TY - 4), (728, 445), (1350, 445), (1350, 300)], C["TX"])
wire([(1430, 300), (1430, 318)], "#1d1d1d", 3.5)
gnd(1430, 318)
# Arduino power pins
x5, y5 = pins["5V"]
xg, yg = 650, BYB  # first GND pin of the power header
wire([(x5, y5 + 4), (x5, 912), (596, 912), (596, 922)], "#c0392b", 3.5)
vcc(596, 922)
wire([(xg, yg + 4), (xg, 912), (690, 912), (690, 924)], "#1d1d1d", 3.5)
gnd(690, 924)

for p, c in (("12", C["DIN"]), ("11", C["CS"]), ("10", C["CLK"]), ("6", C["B"]), ("5", C["A"]), ("4", C["BTN"]),
             ("3", C["B"]), ("2", C["A"]), ("TX 1", C["TX"]), ("5V", "#c0392b")):
    hl(p, c)
add(f'<circle cx="{xg}" cy="{yg}" r="8" fill="none" stroke="#1d1d1d" stroke-width="3"/>')


# wire labels (pin names next to the vertical segments above the header)
def tag(x, y, s, color):
    w = 7.2 * len(s) + 10
    add(f'<rect x="{x - w / 2}" y="{y - 11}" width="{w}" height="16" rx="8" fill="#ffffff" stroke="{color}" stroke-width="1.6"/>')
    text(x, y + 1, s, 10.5, color, weight="bold")


for x, s, c, y in ((530, "D12", C["DIN"], 488), (548, "D11", "#7f8c8d", 470), (566, "D10", C["CLK"], 488),
                   (638, "D6", C["B"], 470), (656, "D5", C["A"], 488), (674, "D4", C["BTN"], 470),
                   (692, "D3", C["B"], 488), (710, "D2", C["A"], 470), (728, "D1", C["TX"], 488)):
    tag(x, y, s, c)

# ---------------------------------------------------------------- AltIMU-10 v6 (optional)
if IMU:
    add('<g filter="url(#sh)"><rect x="60" y="392" width="190" height="96" rx="6" fill="#1d4fa0" stroke="#123a7a" stroke-width="1.5"/></g>')
    add('<rect x="84" y="420" width="30" height="30" rx="2" fill="#1e1e1e"/>')
    add('<rect x="132" y="424" width="22" height="22" rx="2" fill="#1e1e1e"/>')
    add('<rect x="170" y="428" width="16" height="16" rx="2" fill="#1e1e1e"/>')
    text(99, 466, "LSM6DSO", 8.5, "#dfe8ff")
    text(143, 466, "LIS3MDL", 8.5, "#dfe8ff")
    text(178, 478, "LPS22DF", 8.5, "#dfe8ff")
    text(84, 410, "AltIMU-10 v6", 11, "#ffffff", anchor="start", weight="bold")
    text(155, 382, "AltIMU-10 v6 — on the pendulum arm", 13, "#1d2b36", weight="bold")
    text(155, 506, "gyro + accel · magnetometer · barometer", 11, "#5d6d7e")
    IMUP = {"SDA": 410, "SCL": 430, "VIN": 450, "GND": 470}
    for name, y in IMUP.items():
        add(f'<rect x="{240}" y="{y - 5}" width="10" height="10" fill="#d4af37" stroke="#8a6d1a"/>')
        text(234, y + 4, name, 9.5, "#ffffff", anchor="end", weight="bold")
    C_SDA, C_SCL = "#e84393", "#fdcb6e"
    sx, sy = pins["SDA"]
    cx_, cy_ = pins["SCL"]
    wire([(sx, sy - 4), (sx, 410), (250, 410)], C_SDA)
    wire([(cx_, cy_ - 4), (cx_, 430), (250, 430)], C_SCL)
    wire([(250, 450), (300, 450), (300, 456)], "#c0392b", 3.5)
    vcc(300, 456)
    wire([(250, 470), (272, 470), (272, 478)], "#1d1d1d", 3.5)
    gnd(272, 478)
    hl("SDA", C_SDA)
    hl("SCL", C_SCL)

# ---------------------------------------------------------------- legend
LX, LY = 1062, 520
add(f'<rect x="{LX}" y="{LY}" width="413" height="440" rx="12" fill="#ffffff" stroke="#dfe4e8"/>')
text(LX + 20, LY + 32, tr("connections"), 17, "#1d2b36", anchor="start", weight="bold")
L = {  # legend: full version (repository) in English, app version in three languages
    "A": {"en": "Encoder A (interrupt, pull-up)", "app": {"en": "Encoder, channel A", "fr": "Codeur, voie A", "es": "Encoder, canal A"}},
    "B": {"en": "Encoder B (interrupt, pull-up)", "app": {"en": "Encoder, channel B", "fr": "Codeur, voie B", "es": "Encoder, canal B"}},
    "BTN": {"en": "Push button to GND (pull-up)", "app": {"en": "Push button (angle = 0)", "fr": "Bouton-poussoir (angle = 0)", "es": "Pulsador (ángulo = 0)"}},
    "CA": {"en": "Copy of A → green socket", "app": {"en": "Copy of A → green socket", "fr": "Copie de A → douille verte", "es": "Copia de A → ficha verde"}},
    "CB": {"en": "Copy of B → green socket", "app": {"en": "Copy of B → green socket", "fr": "Copie de B → douille verte", "es": "Copia de B → ficha verde"}},
    "TX": {"en": "Serial frame → red socket", "app": {"en": "Serial data → red socket", "fr": "Données série → douille rouge", "es": "Datos serie → ficha roja"}},
    "5V": {"en": "Encoder +V, display VCC", "app": {"en": "Encoder +V, display VCC", "fr": "Codeur +V, afficheur VCC", "es": "Encoder +V, display VCC"}},
    "GND": {"en": "Encoder 0V, display, button, black socket", "app": {"en": "Encoder 0V, display, button, black socket", "fr": "Codeur 0V, afficheur, bouton, douille noire", "es": "Encoder 0V, display, pulsador, ficha negra"}},
}


def lg(k):
    return L[k]["app"][LANG] if APP else L[k]["en"]


rows = [
    (C["A"], "D2", lg("A")),
    (C["B"], "D3", lg("B")),
    (C["BTN"], "D4", lg("BTN")),
    (C["A"], "D5", lg("CA")),
    (C["B"], "D6", lg("CB")),
    (C["TX"], "D1 (TX)", lg("TX")),
    (C["CLK"], "D10", "MAX7219 CLK"),
    (C["CS"], "D11", "MAX7219 CS"),
    (C["DIN"], "D12", "MAX7219 DIN"),
    ("#c0392b", "5V", lg("5V") + (", IMU VIN" if IMU else "")),
    ("#1d1d1d", "GND", lg("GND") if not IMU else "Encoder 0V, display, button, socket, IMU"),
]
if IMU:
    rows[9:9] = [("#e84393", "SDA", "AltIMU-10 v6 SDA (I²C data)"), ("#fdcb6e", "SCL", "AltIMU-10 v6 SCL (I²C clock)")]
ROW = 24 if IMU else 27
for i, (col, pin, desc) in enumerate(rows):
    y = LY + 66 + i * ROW
    add(f'<line x1="{LX + 22}" y1="{y - 4}" x2="{LX + 52}" y2="{y - 4}" stroke="{col}" stroke-width="5" stroke-linecap="round"/>')
    text(LX + 64, y, pin, 12.5, "#1d2b36", anchor="start", weight="bold")
    text(LX + 132, y, desc, 12.5, "#34495e", anchor="start")
ny = LY + 66 + len(rows) * ROW + 6
add(f'<line x1="{LX + 20}" y1="{ny - 14}" x2="{LX + 393}" y2="{ny - 14}" stroke="#dfe4e8"/>')
NOTES = {
    "z": {"en": "Encoder Z (index) is not connected.", "fr": "La voie Z (index) du codeur n’est pas connectée.",
          "es": "El canal Z (índice) del encoder no está conectado."},
    "panel": {"en": "Both front-panel drawings are the same panel.", "fr": "Les deux faces avant dessinées sont le même panneau.",
              "es": "Los dos paneles frontales dibujados son el mismo panel."},
}
if APP:
    notes = [NOTES["z"][LANG], NOTES["panel"][LANG]]
elif IMU:
    notes = ["SDA/SCL next to AREF = D20/D21 (Mega) = A4/A5 (UNO).",
             "IMU VDD and SA0 not connected. Encoder Z not connected.",
             "Both front-panel drawings are the same panel."]
else:
    notes = ["Encoder Z (index) is not connected.",
             "Both front-panel drawings are the same panel.",
             "UNO R3 and Mega 2560: same pins, same firmware.",
             "Firmware: Arduino/galileo_to_arduino (encoder_CPR = 1000)."]
for i, s in enumerate(notes):
    text(LX + 22, ny + 6 + i * 19, s, 11.5, "#5d6d7e", anchor="start")
gnd(LX + 228, LY + 14)
text(LX + 244, LY + 33, "= GND", 11, "#5d6d7e", anchor="start")
vcc(LX + 336, LY + 12)
text(LX + 358, LY + 33, "= 5 V", 11, "#5d6d7e", anchor="start")

add("</svg>")
open(sys.argv[1], "w").write("\n".join(out))
