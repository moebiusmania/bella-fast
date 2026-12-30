"""Builds the UFO: a film saucer of the fifties with its little green driver.

    blender -b --factory-startup --python-exit-code 1 -P models/ufo_build.py      writes models/ufo.blend
    ... -- /tmp/ufo [front rear driver under inside]                                              and pictures of it

The shapes and their axes are explained in shapes.py. Steering_Wheel and Driver_Head have their origin where they turn.
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shapes import TAU, Shape, begin, curve, fillet, finish, letters, mesh, signs, stand  # noqa: E402

begin("UFO", [0.74, 0.78, 0.82], 0.85, 0.16)

# ---------------------------------------------------------------- the disc: two fat lenses, a chrome hoop between them

EDGE, MID = 1.35, 0.70
top = lambda r: MID + 0.02 + 0.32 * max(0.0, 1 - (r / EDGE) ** 2) ** 0.72
low = lambda r: MID - 0.02 - 0.35 * max(0.0, 1 - (r / EDGE) ** 2) ** 0.72
COLLAR = 0.635  # where the glass stands


def on_top(r, a, off=0.0):
    """A place on the upper shell, `off` proud of it."""
    s = (top(r + 1e-3) - top(r - 1e-3)) / 2e-3
    k = off / math.hypot(1, s)
    return ((r - s * k) * math.sin(a), top(r) + k, (r - s * k) * math.cos(a))


SEG = 96
s = Shape("Shell")
s.lathe([(r, top(r)) for r in np.r_[np.linspace(COLLAR, 1.2, 9), 1.26, 1.3, 1.325]], "Paint", SEG, out=("from", (0, 0.4, 0)))
s.lathe([(r, low(r)) for r in np.r_[1.325, 1.3, 1.26, np.linspace(1.2, 0.56, 9)]], "Paint", SEG, out=("from", (0, 1.0, 0)))
s.done()
Shape("Rim").ring(EDGE - 0.035, MID, 0.082, 0.088, "Chrome", SEG, 16).ring(EDGE - 0.062, MID + 0.088, 0.014, 0.014, "Rubber", SEG, 8).ring(EDGE - 0.062, MID - 0.088, 0.014, 0.014, "Rubber", SEG, 8).done()

# Joints between the panels, rivets round the collar.
s = Shape("Seams")
for i in range(8):
    a = (i + 0.25) * TAU / 8
    for r0, r1 in ((0.70, 0.825), (1.065, 1.262)) if i in (2, 5) else ((0.70, 1.262),):  # broken off round the number
        rows = [[on_top(r, a + w * 0.0055 / r, 0.0016) for w in (-1, 1)] for r in np.linspace(r0, r1, 12)]
        s.grid(rows, "Black", False, out=("along", (0, 1, 0)))
for r in (0.80,):
    rows = [[on_top(r + w * 0.0045, a, 0.0016) for a in np.arange(SEG) * TAU / SEG] for w in (-1, 1)]
    s.grid(rows, "Black", True, out=("along", (0, 1, 0)))
s.done()
s = Shape("Rivets")
for i in range(32):
    a = (i + 0.5) * TAU / 32
    s.ball(on_top(0.75, a, 0.001), (0.0125, 0.008, 0.0125), "Chrome", 8, 6)
s.done()

# Bulbs that chase each other round, each in a chrome cup.
s = Shape("Bulbs")
for i in range(16):
    a = i * TAU / 16
    r = 1.10
    tilt = math.atan2(top(r - 0.01) - top(r + 0.01), 0.02)
    f = stand(on_top(r, a), a, tilt)
    s.lathe(fillet([(0.0, -0.01), (0.074, -0.01), (0.074, 0.02), (0.05, 0.026), (0.046, 0.0)], [0, 0, 0.016, 0.008, 0], 3), "Chrome", 20, f)
    s.lathe([(0.05 * math.cos(t), 0.008 + 0.047 * math.sin(t)) for t in np.linspace(0, math.pi / 2, 7)], ("Bulb_Coral", "Bulb_Amber", "Bulb_Mint", "Bulb_Sky")[i % 4], 16, f, out=("from", on_top(r, a, -0.1)))
s.done()

# Racing number, painted on: of course.
s = Shape("Number")
for a0 in (TAU / 4 + TAU / 32, -TAU / 4 - TAU / 32):
    r0 = 0.945
    put = lambda x, y, off: on_top(r0 - y, a0 + x / r0, off)
    n = 32
    pts = [put(q * math.cos(t), q * math.sin(t), 0.0022) for q in (0.03, 0.06, 0.09, 0.112) for t in np.arange(n) * TAU / n] + [put(0, 0, 0.0022)]
    s.add(pts, [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(3) for j in range(n)] + [(4 * n, (j + 1) % n, j) for j in range(n)], "Plate", ("along", (0, 1, 0)))
    k = mesh.Kit()
    signs.letters(k, "51", 0, 0, 0, 0.15, 0.115, "#26262c", font=3, flat=True)
    p, _, _, _, _, _, t = k.arrays()
    s.add([put(x, y, 0.0055) for x, y, _ in p], t.tolist(), "Black", ("along", (0, 1, 0)))
s.done()

# ---------------------------------------------------------------- underneath: ring of light, pods, rocket pipes

s = Shape("Belly")
s.lathe(fillet([(0.575, low(0.56) + 0.02), (0.59, low(0.56) - 0.012), (0.53, low(0.5) - 0.02), (0.50, low(0.5) + 0.02)], [0, 0.02, 0.02, 0], 4), "Chrome", 64, out=("from", (0, 0.8, 0)))
s.lathe(fillet([(0.51, 0.335), (0.49, 0.312), (0.36, 0.306), (0.33, 0.335)], [0, 0.03, 0.03, 0], 4), "Emitter", 64, out=("from", (0, 0.8, 0)))
s.lathe(fillet([(0.345, 0.335), (0.33, 0.312), (0.22, 0.300), (0.12, 0.268), (0.0, 0.262)], [0, 0.02, 0.05, 0.05, 0], 5), "Chrome", 48, out=("from", (0, 0.8, 0)))
s.done()
s = Shape("Pods")
for i in range(3):
    a = (i + 0.5) * TAU / 3
    at = (0.80 * math.sin(a), low(0.80) - 0.005, 0.80 * math.cos(a))
    s.ball(at, 0.155, "Paint", 28, 16)
    s.ring(0.158, 0.0, 0.018, 0.022, "Chrome", 32, 8, stand(np.array(at) + (0, -0.012, 0)))
s.done()
s = Shape("Rockets")
for x in (-0.3, 0.3):
    f = stand((x, 0.50, -0.86), 0, -math.pi / 2)  # y now runs towards the tail
    s.lathe(fillet([(0.0, 0.0), (0.05, 0.02), (0.072, 0.16), (0.055, 0.34), (0.088, 0.47), (0.072, 0.475), (0.045, 0.36), (0.0, 0.34)], [0, 0.03, 0.08, 0.06, 0.012, 0.01, 0.02, 0], 4), "Chrome", 24, f)
    s.lathe([(0.0, 0.352), (0.046, 0.365)], "Black", 24, f, out=("along", (0, 0, -1)))
    s.ring(0.071, 0.2, 0.012, 0.014, "Bumper", 24, 8, f)
s.done()

# ---------------------------------------------------------------- lamps and plates on the rim

for name, back, spread, r, lens in (("Headlights", 0, 0.42, 0.118, "Lamp"), ("Tail_Lamps", math.pi, 0.36, 0.082, "TailLight")):
    s = Shape(name)
    for q in (-1, 1):
        a = back + q * spread
        f = stand((1.315 * math.sin(a), MID, 1.315 * math.cos(a)), back + q * spread * 0.45, math.pi / 2)  # y now runs outwards
        s.lathe(fillet([(0.0, -0.13), (r * 0.7, -0.12), (r * 1.17, 0.0), (r * 1.17, 0.11), (r * 0.98, 0.125), (r * 0.95, 0.095)], [0, 0.05, 0.05, 0.025, 0.01, 0], 5), "Chrome", 32, f)
        s.lathe([(r * 0.98 * math.cos(t), 0.098 + r * 0.42 * math.sin(t)) for t in np.linspace(0, math.pi / 2, 8)], lens, 28, f, out=("from", f((0, -0.5, 0))))
    s.done()
for name, yaw in (("Front_Plate", 0.0), ("Rear_Plate", math.pi)):
    z = 1.418
    f = stand((z * math.sin(yaw), MID, z * math.cos(yaw)), yaw)
    s = Shape(name)
    s.box((0.50, 0.145, 0.03), "Bumper", lambda p: f((p[0], p[1], p[2] - 0.012)), 0.014)
    s.box((0.47, 0.118, 0.02), "Plate", f, 0.008)
    letters(s, "SPAZIO", 0.41, 0.078, f, 0.0101)
    s.done()

# ---------------------------------------------------------------- dome

FOOT, HIGH = top(COLLAR) + 0.012, 0.60
Shape("Collar").lathe(fillet([(COLLAR - 0.055, FOOT - 0.06), (COLLAR - 0.055, FOOT + 0.024), (COLLAR + 0.03, FOOT + 0.024), (COLLAR + 0.055, FOOT - 0.05)], [0, 0.022, 0.03, 0], 5), "Chrome", SEG, out=("from", (0, 0.9, 0))).done()
skin = lambda t, k=1.0: ((COLLAR - 0.02) * k * math.cos(t) ** 0.88, FOOT + 0.01 + HIGH * k * math.sin(t))
Shape("Glass_Dome").lathe([skin(t) for t in np.linspace(0, math.pi / 2 - 0.1, 22)], "Glass", 72, out=("from", (0, 1.0, 0))).done()
peak = FOOT + 0.01 + HIGH
s = Shape("Antenna")
s.lathe(fillet([(0.0, peak - 0.03), (0.10, peak - 0.03), (0.105, peak - 0.008), (0.05, peak + 0.022), (0.02, peak + 0.05), (0.0, peak + 0.05)], [0, 0.01, 0.012, 0.02, 0.01, 0], 4), "Chrome", 32)
s.tube([(0, peak + y, 0) for y in (0.03, 0.09, 0.15)], 0.0095, "Chrome", 10)
s.ball((0, peak + 0.175, 0), 0.04, "Bulb_Coral", 20, 12)
s.done()

# ---------------------------------------------------------------- cabin

FLOOR = 0.52
Shape("Tub").lathe(fillet([(COLLAR - 0.045, FOOT + 0.004), (COLLAR - 0.06, FOOT - 0.075), (COLLAR - 0.06, FLOOR), (0.0, FLOOR)], [0, 0.02, 0.09, 0], 5), "Seat_Tan", SEG, out=("along", (0, 1, 0))).done()
s = Shape("Seat")
s.box((0.36, 0.14, 0.34), "Seat_Tan", stand((0, 0.63, -0.12)), 0.06, 5)
s.box((0.36, 0.44, 0.13), "Seat_Tan", stand((0, 0.86, -0.32), 0, 0.12), 0.06, 5)
s.done()

# Dashboard: a fat cream roll that follows the glass.
s = Shape("Dashboard")
arc = np.linspace(-1.05, 1.05, 25)
rows = []
for a in arc:
    end = min(1.0, (1.05 - abs(a)) / 0.12)
    k = 0.55 + 0.45 * math.sqrt(max(0.0, 1 - (1 - end) ** 2))
    rows.append([((0.478 + 0.092 * k * math.copysign(abs(math.cos(t)) ** 0.7, math.cos(t))) * math.sin(a), 0.925 + 0.082 * k * math.copysign(abs(math.sin(t)) ** 0.7, math.sin(t)), (0.478 + 0.092 * k * math.copysign(abs(math.cos(t)) ** 0.7, math.cos(t))) * math.cos(a)) for t in np.arange(20) * TAU / 20])
s.grid(rows, "Headliner")
for row in (rows[0], rows[-1]):
    s.add(row, [tuple(range(20))], "Headliner", ("from", (0, 0.925, 0.4)))
s.done()
s = Shape("Dials")
for a, r, face in ((0.0, 0.058, "Radar"), (0.34, 0.044, "Gauge"), (-0.34, 0.044, "Gauge")):
    f = stand((0.462 * math.sin(a), 0.992, 0.462 * math.cos(a)), a + math.pi, -0.42)
    g = lambda p, f=f: f((p[0], p[2], p[1]))  # y runs out of the dial, towards the driver
    s.lathe(fillet([(0.0, -0.05), (r * 0.8, -0.05), (r * 1.2, -0.02), (r * 1.2, 0.012), (r * 1.0, 0.014), (r * 0.98, 0.004)], [0, 0.02, 0.012, 0.010, 0.004, 0], 4), "Chrome", 28, g)
    s.lathe([(0.0, 0.006), (r, 0.006)], face, 28, g, out=("from", g((0, -0.4, 0))))
    s.tube([g((math.sin(0.7) * r * d, 0.0095, math.cos(0.7) * r * d)) for d in (0.0, 0.4, 0.8)], 0.0032, "Plate", 6)
for i, (x, m) in enumerate(((-0.66, "Bulb_Amber"), (-0.79, "Bulb_Sky"), (0.66, "Bulb_Coral"), (0.79, "Bulb_Mint"))):
    s.ball((0.462 * math.sin(x), 1.003, 0.462 * math.cos(x)), (0.018, 0.013, 0.018), m, 12, 8)
s.done()
s = Shape("Lever")
s.tube(curve([(-0.24, FLOOR, 0.12), (-0.25, 0.72, 0.14), (-0.27, 0.87, 0.10)], 8), 0.012, "Chrome", 10)
s.ball((-0.272, 0.90, 0.09), 0.036, "Knob", 16, 10)
s.done()

MY, MZ = 1.455, 0.30
s = Shape("Mirror")
f = stand((0, MY, MZ), 0, 0.12)
s.box((0.19, 0.058, 0.03), "Plastic_Dark", f, 0.014)
s.box((0.172, 0.043, 0.006), "Mirror", lambda p: f((p[0], p[1], p[2] - 0.0145)), 0.003, 2)
s.tube([(0, MY, MZ + 0.01), (0, MY + 0.018, MZ + 0.035), (0, MY + 0.03, MZ + 0.062)], 0.008, "Plastic_Dark", 8)
s.done()

# ---------------------------------------------------------------- the driver

NECK = (0.0, 1.035, -0.10)
HEAD, BIG = np.array([0.0, 1.262, -0.07]), 1.14
s = Shape("Driver")
s.lathe([(0.0, 0.66), (0.09, 0.665), (0.135, 0.71), (0.142, 0.78), (0.128, 0.87), (0.108, 0.95), (0.082, 1.0), (0.045, 1.025), (0.0, 1.03)], "Jersey", 24, stand((0, 0, -0.13)))
s.tube(curve([(0, 1.0, -0.125), (0, 1.05, -0.105), (0, 1.1, -0.09)], 5), 0.034, "Skin", 12)
for q in (-1, 1):
    s.tube(curve([(q * 0.085, 0.965, -0.12), (q * 0.165, 0.90, -0.04), (q * 0.19, 0.92, 0.08), (q * 0.147, 1.027, 0.192)], 14), np.linspace(0.042, 0.033, 14), "Jersey", 12)
    s.tube([(q * 0.151, 1.019, 0.182), (q * 0.147, 1.028, 0.192), (q * 0.144, 1.034, 0.200)], 0.037, "Plate", 12)  # cuff
    s.ball((q * 0.137, 1.062, 0.236), (0.036, 0.034, 0.036), "Skin", 14, 10)
    for j, d in enumerate((-0.028, 0.0, 0.028)):  # three fingers over the rim of the wheel
        c = np.array([q * 0.134, 1.066, 0.246]) + np.array([q * -0.35, 0.85, 0.3]) * d
        s.tube(curve([c, c + (q * -0.002, 0.012, 0.028), c + (q * -0.012, -0.004, 0.045)], 6), 0.0135, "Skin", 8)
s.ring(0.066, 0, 0.034, 0.033, "Scarf", 24, 12, stand((0, 1.035, -0.108), 0, 0.12))
for x, l in ((0.035, 0.27), (-0.015, 0.21)):  # its ends stream behind
    path = curve([(x, 1.05, -0.165), (x * 1.6, 1.115, -0.235), (x * 2.6 + 0.02, 1.135, -0.235 - l * 0.5), (x * 3.4, 1.105, -0.235 - l)], 14)
    s.tube(path, np.linspace(0.024, 0.036, 14), "Scarf", 12, flat=0.34)
s.done()

s = Shape("Driver_Head", NECK)


def skull(q, p):
    """A pear upside down: broad brow, small chin."""
    t = p[1]
    k = 0.90 + 0.20 * t - 0.10 * t * t + (0.10 if t > 0 else 0.0) * t * (1 - t)
    return np.array([q[0] * k, q[1] * (1.0 if t > 0 else 1.06), q[2] * k + 0.012 * (1 - t)])


s.ball(HEAD, np.array((0.198, 0.175, 0.178)) * BIG, "Skin", 36, 22, bend=skull)
for q in (-1, 1):
    f = stand((0, 0, 0), q * 0.50, -0.02, q * 0.42)
    at = HEAD + np.array((q * 0.084, -0.010, 0.131)) * BIG
    s.ball(at, np.array((0.052, 0.073, 0.036)) * BIG, "Eye", 24, 16, f)
    s.ball(at + np.array((-0.008 + q * 0.008, 0.028, 0.033)) * BIG, np.array((0.0115, 0.0125, 0.006)) * BIG, "Glint", 10, 8, f)
    p = curve([HEAD + (q * 0.070, 0.165, -0.01), HEAD + (q * 0.095, 0.222, -0.02), HEAD + (q * 0.128, 0.250, -0.012)], 8)
    s.tube(p, 0.0085, "Skin", 8)
    s.ball(p[-1] + (q * 0.004, 0.006, 0), 0.0215, "Jersey", 14, 10)
smile = [HEAD + np.array((x, -0.106 + 6.0 * x * x, 0.1505 - 2.2 * x * x)) * BIG for x in np.linspace(-0.042, 0.042, 9)]
s.tube(smile, 0.0062, "Mouth", 8)
s.done()

# Steering wheel, square to the line from the driver's chest.
WHEEL, LEAN = (0.0, 0.985, 0.212), 0.62
s = Shape("Steering_Wheel", WHEEL)
f = stand(WHEEL, 0, LEAN - math.pi / 2)  # y now runs towards the driver, up and back
s.ring(0.158, 0, 0.0155, 0.0155, "Plastic_Dark", 40, 10, f)
s.lathe(fillet([(0.0, -0.03), (0.04, -0.028), (0.045, 0.006), (0.0, 0.014)], [0, 0.01, 0.012, 0], 4), "Chrome", 24, f)
for a in (TAU / 4, -TAU / 4, math.pi):
    s.tube([f((math.sin(a) * d, -0.006 + 0.004 * d / 0.15, math.cos(a) * d)) for d in (0.035, 0.09, 0.15)], 0.0105, "Chrome", 8, flat=1.0)
s.done()
s = Shape("Column")
s.tube([f((0, y, 0)) for y in (-0.03, -0.12, -0.2)], 0.018, "Plastic_Dark", 12)
s.done()

finish(dict(front=((3.0, 1.9, 5.2), (0, 0.82, 0), 50), rear=((-2.6, 2.4, -5.4), (0, 0.8, 0), 50), driver=((0.7, 1.55, 1.75), (0, 1.2, 0), 50),
            under=((1.9, 0.25, 4.6), (0, 0.6, 0), 45), inside=((0, 1.27, -0.08), (0, 1.17, 1), 20)), hide=("Driver_Head", "Glass_Dome"))
