"""Builds the PROTECTOR: a chubby box of an off-roader, with nine seats inside and a rack on the roof.

    blender -b --factory-startup --python-exit-code 1 -P models/protector_build.py      writes models/protector.blend
    ... -- /tmp/protector [front rear side low top inside]                              and pictures of it

The shapes and their axes are explained in shapes.py. Steering_Wheel and Wheel_FL, FR, RL, RR have their origin where they turn.
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shapes import TAU, Shape, begin, curve, fillet, finish, inset, letters, rounded, stand  # noqa: E402

begin("Protector", [0.0137, 0.0685, 0.0423], 0.25, 0.26)

FRONT, REAR, TRACK, RADIUS, TREAD = 1.18, -1.16, 0.735, 0.40, 0.125  # axles, half track, wheels: radius, half width
NOSE, TAIL, SILL, WAIST, EAVES = 1.645, -1.80, 0.50, 1.17, 1.74
EDGE = 0.018
HUB, ARCH = 0.42, 0.48  # wheel arches: height of their middle, radius
HOUSE = 0.565  # half the room between the rear wheels
SIDES = (1, -1)

low = lambda y: 0.81 - 0.016 * ((y - 0.86) / 0.32) ** 2  # half width of the tub: a barrel
high = lambda y: 0.775 - 0.10 * (y - WAIST)  # and of the cabin: leans in
rake = lambda y: 0.605 - 0.27 * (y - WAIST)  # where the windscreen stands
flank = lambda q, half: lambda p: (q * (half(p[1]) + p[2]), p[1], p[0])  # panels of a side are drawn in (z, y)


def arch(z, first, last, n=18):
    return [(z + ARCH * math.cos(a), HUB + ARCH * math.sin(a)) for a in np.linspace(first, last, n)]


def rise(y):
    """The angle at which an arch reaches a height."""
    return math.asin((y - HUB) / ARCH)


def loop(a, b, n=16, e=0.6):
    """A plump oval, half sizes a and b."""
    p = lambda v: math.copysign(abs(v) ** e, v)
    return [(a * p(math.cos(t)), b * p(math.sin(t))) for t in (np.arange(n) + 0.5) * TAU / n]


# ---------------------------------------------------------------- tub: tail, doors, wings, each its own rounded panel

s = Shape("Tub")
for q in SIDES:
    side = flank(q, low)
    s.panel(rounded([(TAIL + 0.045, 0.58), (REAR - ARCH * math.cos(rise(0.58)), 0.58)], 0) + arch(REAR, math.pi - rise(0.58), rise(SILL)) + rounded([(-0.372, SILL), (-0.372, WAIST), (TAIL + 0.045, WAIST)], 0), "Paint", side, thick=0.05, edge=EDGE, steps=1)
    s.panel(rounded([(-0.358, SILL), (0.556, SILL), (0.556, WAIST), (-0.358, WAIST)], 0.03), "Paint", side, thick=0.05, edge=EDGE, steps=1)
    s.panel([(0.57, SILL)] + arch(FRONT, math.pi - rise(SILL), rise(0.70)) + [(NOSE - 0.03, 0.70), (NOSE - 0.03, 1.08), (0.57, 1.08)], "Paint", side, thick=0.05, edge=EDGE, steps=1)
    s.box((0.27, 0.17, NOSE - 0.57), "Paint", stand((q * 0.684, 1.075, (NOSE + 0.57) / 2)), 0.05, 5)  # the top of the wing
    s.tube([(q * 0.758, y, TAIL + 0.052) for y in np.linspace(0.60, 1.145, 5)], 0.05, "Paint", 16)  # corner post
s.panel(rounded([(-0.76, 0.58), (0.76, 0.58), (0.76, WAIST), (-0.76, WAIST)], 0.01), "Paint", lambda p: (p[0], p[1], TAIL - p[2]), thick=0.05, edge=EDGE, steps=1, cell=0.06)  # finely cut: little of it shows, and there it needs its light
s.box((1.60, 0.09, 0.06), "Paint", stand((0, 0.695, NOSE - 0.035)), 0.02)
s.done(True)

s = Shape("Arches")
for q in SIDES:
    for z, first, last, inner in ((FRONT, 0.46, math.pi + 0.06, 0.42), (REAR, -0.06, math.pi - 0.18, HOUSE)):  # the front ones leave room to steer
        rows = []
        for a in np.linspace(first, last, 26):
            k = min(1.0, 0.45 + 6 * min(a - first, last - a))
            rows.append([(q * (0.826 + 0.062 * x * k), HUB + (ARCH + 0.024 + y * k) * math.sin(a), z + (ARCH + 0.024 + y * k) * math.cos(a)) for x, y in loop(1.0, 0.036, 14, 0.7)])
        s.loft(rows, "Paint")
        # Behind it the dark of the wheelhouse.
        a = np.linspace(first - 0.35, last + 0.1, 20)
        r = ARCH - 0.004
        s.grid([[(q * x, HUB + r * math.sin(t), z + r * math.cos(t)) for t in a] for x in (inner, 0.79)], "Black", False, out=("to", (q * 0.6, HUB, z)))
        s.grid([[(q * inner, HUB + r * k * math.sin(t), z + r * k * math.cos(t)) for t in a] for k in (0.02, 1)], "Black", False, out=("along", (q, 0, 0)))
s.done(True)

s = Shape("Bonnet")
ends = np.linspace(-math.pi / 2, math.pi / 2, 15)
for half, thick, z0, z1, lift in ((0.555, 0.15, 0.60, NOSE + 0.018, 0.0), (0.37, 0.06, 0.66, NOSE - 0.07, 0.054)):
    rows = []
    for t in ends:
        k = math.cos(t) ** 0.28 if abs(t) < 1.57 else 0.0
        z = (z0 + z1) / 2 + (z1 - z0) / 2 * math.copysign(abs(math.sin(t)) ** 0.42, t)
        y = 1.208 - 0.045 * max(0.0, (z - z0) / (z1 - z0)) ** 1.6 + lift
        rows.append([(x * k, y - thick / 2 - 0.02 * (x / half) ** 2 + h * k, z) for x, h in loop(half, thick / 2, 28, 0.36)])
    s.grid(rows, "Paint")
s.done(True)

s = Shape("Scuttle")
s.box((1.53, 0.13, 0.11), "Paint", stand((0, 1.115, 0.585)), 0.03)
for q in SIDES:  # flaps under the windscreen that let the air in
    s.box((0.56, 0.05, 0.02), "Paint", stand((q * 0.36, 1.193, 0.612), 0, -0.26), 0.009)
s.done(True)

# ---------------------------------------------------------------- cabin

screen = lambda p: (p[0] * high(p[1]) / high(WAIST), p[1], rake(p[1]) + p[2])
back = lambda p: (p[0] * high(p[1]) / high(WAIST), p[1], TAIL + 0.028 - p[2])
gate = lambda p: (p[0], p[1], TAIL - 0.018 - p[2])
post = lambda y: rake(y) - 0.045  # where the front of the side ends
square = lambda a0, a1, b0, b1: [(a0, b0), (a1, b0), (a1, b1), (a0, b1)]
WINDOWS = {
    "Windscreen": (screen, square(-0.69, 0.69, 1.235, 1.685)),
    "Gate": (gate, square(-0.30, 0.30, 1.30, 1.645)),
    "Back_L": (back, square(0.49, 0.67, 1.27, 1.645)),
    "Back_R": (back, square(-0.67, -0.49, 1.27, 1.645)),
}
for q, n in zip(SIDES, "LR"):
    WINDOWS["Door_" + n] = (flank(q, high), [(-0.285, 1.24), (post(1.24) - 0.075, 1.24), (post(1.655) - 0.075, 1.655), (-0.285, 1.655)])
    WINDOWS["Side_" + n] = (flank(q, high), square(-1.62, -0.47, 1.25, 1.65))
pane = lambda name, by=0.0: rounded(inset(WINDOWS[name][1], by), 0.055)

s = Shape("Cabin")
for q, n in zip(SIDES, "LR"):
    side = flank(q, high)
    s.panel(rounded(square(TAIL + 0.07, -0.372, WAIST - 0.02, EAVES), 0.008), "Paint", side, [pane("Side_" + n)], edge=EDGE, steps=1)
    s.panel(rounded([(-0.358, WAIST - 0.02), (post(WAIST - 0.02), WAIST - 0.02), (post(EAVES), EAVES), (-0.358, EAVES)], 0.02), "Paint", side, [pane("Door_" + n)], edge=EDGE, steps=1)
    s.tube([(q * (high(y) - 0.036), y, rake(y) - 0.036) for y in np.linspace(WAIST - 0.01, EAVES - 0.01, 5)], 0.038, "Paint", 14)
    s.tube([(q * (high(y) - 0.045), y, TAIL + 0.075) for y in np.linspace(WAIST - 0.01, EAVES - 0.01, 5)], 0.046, "Paint", 14)
s.panel(rounded(square(-0.74, 0.74, WAIST - 0.02, EAVES), 0.01), "Paint", screen, [pane("Windscreen")], edge=EDGE, steps=1)
s.panel(rounded(square(-0.73, 0.73, WAIST - 0.02, EAVES), 0.01), "Paint", back, [pane("Gate", -0.02), pane("Back_L"), pane("Back_R")], edge=EDGE, steps=1)
s.panel(rounded(square(-0.42, 0.42, 0.61, 1.715), 0.05), "Paint", gate, [pane("Gate")], thick=0.05, edge=EDGE, steps=1)
s.done(True)

s = Shape("Roof")
MID, LONG = (TAIL + 0.03 + rake(EAVES) + 0.03) / 2, rake(EAVES) - TAIL + 0.04
s.pillow((1.50, 0.29, LONG), "Paint", lambda p: (p[0], EAVES + 0.005 + p[1] * (1 if p[1] > 0 else 0.06), MID + p[2]), (0.42, 0.14), 40, 20)
s.panel(rounded(square(-0.765, 0.765, MID - LONG / 2 - 0.012, MID + LONG / 2 + 0.012), 0.075), "Paint", lambda p: (p[0], EAVES + 0.017 + p[2], p[1]), thick=0.026, edge=0.012, steps=1, cell=0.3)  # gutter
s.done(True)
s = Shape("Skylights")  # the little windows along the shoulders of the roof
for q in SIDES:
    on = lambda t, z, off: (q * (0.75 * math.cos(t) ** 0.42 + off * math.cos(t)), EAVES + 0.005 + 0.145 * math.sin(t) ** 0.42 + off * math.sin(t), z)
    for t0, t1, a, off, mat in ((0.028, 0.60, 0.36, 0.004, "Rubber"), (0.05, 0.46, 0.335, 0.0075, "Gauge")):
        rows = [[on(t, -0.98 + z, off) for z in np.linspace(-a, a, 9)] for t in np.linspace(t0, t1, 8)]
        s.grid(rows, mat, False, out=("along", (q, 0.6, 0)))
s.done()

for name, (frame, _) in WINDOWS.items():
    Shape("Glass_" + name).panel(pane(name, 0.004), "Glass", lambda p, f=frame: f((p[0], p[1], p[2] - 0.016)), thick=0.008, edge=0.002, steps=0, cell=0.3).done()
s = Shape("Seals")
for name, (frame, _) in WINDOWS.items():
    s.panel(pane(name, -0.014), "Rubber", lambda p, f=frame: f((p[0], p[1], p[2] + 0.005)), [pane(name, 0.013)], thick=0.03, edge=0.006, steps=0, cell=0.5)
for q in SIDES:  # the sliding halves of the long windows
    s.box((0.02, 0.41, 0.026), "Rubber", stand((q * (high(1.45) - 0.014), 1.45, -1.045), 0, 0, q * 0.1), 0.006, 1)
# Behind the joints between panels: they should read as lines, not as light from the other side.
for q in SIDES:
    s.panel(square(-0.42, -0.31, 0.53, WAIST - 0.02), "Black", flank(q, lambda y: low(y) - 0.03), thick=0.02, edge=0.002, steps=0)
    s.panel(square(0.52, 0.62, 0.53, WAIST - 0.02), "Black", flank(q, lambda y: low(y) - 0.03), thick=0.02, edge=0.002, steps=0)
    s.panel(square(-0.41, -0.32, WAIST - 0.02, EAVES - 0.02), "Black", flank(q, lambda y: high(y) - 0.03), thick=0.012, edge=0.002, steps=0)
s.done(True)

# ---------------------------------------------------------------- face: grille, lamps, bumper, bull bar


def lamp(s, frame, r, lens, bezel="Chrome", deep=0.05, dome=0.3, seg=28):
    """A round lamp; the frame's y runs out of it."""
    s.lathe(fillet([(0.0, -deep), (r * 0.8, -deep), (r * 1.17, -deep * 0.3), (r * 1.17, 0.012), (r * 1.0, 0.022), (r * 0.95, 0.0)], [0, 0.04, 0.03, 0.012, 0.008, 0], 2), bezel, seg, frame)
    s.lathe([(r * 0.985 * math.cos(t), 0.004 + r * dome * math.sin(t)) for t in np.linspace(0, math.pi / 2, 5)], lens, seg, frame, out=("from", frame((0, -0.5, 0))))


ahead = lambda x, y, z: stand((x, y, z), 0, math.pi / 2)
astern = lambda x, y, z: stand((x, y, z), math.pi, math.pi / 2)
s = Shape("Grille")
s.box((0.84, 0.66, 0.96), "Black", stand((0, 0.77, 1.105)), 0.02, 1)
s.panel(rounded(square(-0.455, 0.455, 0.70, 1.085), 0.03), "Plastic_Dark", lambda p: (p[0], p[1], NOSE + 0.014 + p[2]), [rounded(square(-0.41, 0.41, 0.745, 1.045), 0.02)], thick=0.05, edge=0.012, steps=1)
for y in np.linspace(0.782, 1.008, 6):
    s.box((0.84, 0.019, 0.026), "Plastic_Dark", stand((0, y, NOSE - 0.014), 0, 0.35), 0.007, 2)
for q in SIDES:
    s.panel(rounded(square(q * 0.632 - 0.172, q * 0.632 + 0.172, 0.70, 1.085), 0.035), "Plastic_Dark", lambda p: (p[0], p[1], NOSE + 0.026 + p[2]), thick=0.05, edge=0.014, steps=1)
s.done(True)
s = Shape("Badge")
s.box((0.50, 0.052, 0.02), "Black", stand((0, 1.112, NOSE + 0.02)), 0.009)
letters(s, "PROTECTOR", 0.45, 0.032, stand((0, 1.112, NOSE + 0.02)), 0.0101, "Plate")
s.done()

s = Shape("Headlights")
for q in SIDES:
    lamp(s, ahead(q * 0.607, 0.892, NOSE + 0.04), 0.116, "Lamp")
    lamp(s, ahead(q * 0.768, 0.995, NOSE + 0.03), 0.025, "Lamp", "Plastic_Dark", 0.02, 0.45, 12)
    lamp(s, ahead(q * 0.768, 0.79, NOSE + 0.03), 0.025, "Indicator", "Plastic_Dark", 0.02, 0.45, 12)
    lamp(s, stand((q * low(0.93), 0.965, 0.80), q * math.pi / 2, math.pi / 2), 0.021, "Indicator", "Plastic_Dark", 0.02, 0.45, 12)
s.done()
s = Shape("Lamp_Guards")
for q in SIDES:
    for y in (0.735, 0.838, 0.946, 1.05):
        path = [(0.462, 0.0), (0.472, 0.05), (0.50, 0.072), (0.62, 0.078), (0.76, 0.072), (0.80, 0.05), (0.81, -0.01)]
        s.tube(curve([(q * x, y, NOSE + 0.026 + z) for x, z in path], 18), 0.0062, "Black", 6)
    for x in (0.50, 0.766):
        s.tube([(q * x, y, NOSE + 0.098) for y in (0.735, 0.89, 1.05)], 0.0062, "Black", 6)
s.done()

s = Shape("Front_Bumper")
s.box((1.77, 0.165, 0.17), "Bumper", stand((0, 0.575, NOSE + 0.095)), 0.04, 4)
s.box((0.95, 0.12, 0.03), "Black", stand((0, 0.455, NOSE + 0.045), 0, 0.35), 0.012)
bar = curve([(0.375, 0.62, 1.80), (0.375, 0.82, 1.822), (0.362, 0.96, 1.812), (0.30, 1.036, 1.80), (0.16, 1.054, 1.798), (0.0, 1.056, 1.798)], 18)
s.tube(np.concatenate([bar, bar[-2::-1] * (-1, 1, 1)]), 0.029, "Bumper", 14)
s.tube([(x, 0.775, 1.812) for x in np.linspace(-0.37, 0.37, 5)], 0.017, "Bumper", 10)
for q in SIDES:
    s.tube([(q * 0.158, y, 1.805) for y in (0.77, 0.80, 0.83)], 0.014, "Bumper", 8)
s.done(True)
s = Shape("Spot_Lamps")
for q in SIDES:
    lamp(s, ahead(q * 0.158, 0.902, 1.822), 0.094, "Lamp", "Bumper", 0.075, 0.24)
s.done()


def plate(name, frame):
    s = Shape(name)
    s.box((0.50, 0.128, 0.03), "Black", lambda p: frame((p[0], p[1], p[2] - 0.011)), 0.013)
    s.box((0.475, 0.106, 0.02), "Plate", frame, 0.008)
    letters(s, "PV 1990", 0.40, 0.066, frame, 0.0101)
    s.done()


plate("Front_Plate", stand((0, 0.575, NOSE + 0.19)))

# ---------------------------------------------------------------- flanks: snorkel, mirrors, steps, hinges, wipers

s = Shape("Snorkel")
pipe = curve([(-0.79, 0.985, 0.90), (-0.848, 0.995, 0.885), (-0.868, 1.07, 0.80), (-0.852, 1.20, 0.665), (-0.832, 1.45, 0.585), (-0.815, 1.70, 0.518), (-0.808, 1.86, 0.475)], 30)
s.tube(pipe, 0.041, "Plastic_Dark", 14)
way = np.gradient(pipe, axis=0)
for i in range(2, 12):  # the pleats of its elbow
    d = way[i] / np.linalg.norm(way[i])
    s.ring(0.043, 0, 0.009, 0.0085, "Plastic_Dark", 16, 8, stand(pipe[i], math.atan2(d[0], d[2]), math.acos(d[1])))
s.lathe(fillet([(0.0, -0.05), (0.045, -0.05), (0.058, -0.02), (0.058, 0.045), (0.074, 0.055), (0.07, 0.105), (0.0, 0.118)], [0, 0.01, 0.012, 0.01, 0.014, 0.03, 0], 4), "Plastic_Dark", 24, stand((-0.807, 1.89, 0.467), 0, -0.2))
s.done()

s = Shape("Mirrors")
for q in SIDES:
    s.tube(curve([(q * 0.79, 1.135, 0.50), (q * 0.87, 1.15, 0.52), (q * 0.93, 1.215, 0.53)], 8), 0.013, "Plastic_Dark", 8)
    f = stand((q * 0.955, 1.315, 0.53), -q * 0.12)
    s.pillow((0.165, 0.235, 0.085), "Plastic_Dark", f, 0.4, 20, 10)
    s.panel(rounded(square(-0.062, 0.062, -0.096, 0.096), 0.022), "Mirror", lambda p: f((p[0], p[1], -0.0405 - p[2])), thick=0.008, edge=0.003, steps=1, cell=1)
s.done(True)

s = Shape("Fittings")
for q in SIDES:
    s.pillow((0.13, 0.035, 1.16), "Plastic_Dark", stand((q * 0.865, 0.425, 0.01)), (0.5, 0.16), 14, 12)
    for z in (-0.42, 0.44):
        s.tube([(q * x, y, z) for x, y in ((0.60, 0.52), (0.72, 0.47), (0.86, 0.43))], 0.018, "Black", 8)
    s.box((0.022, 0.055, 0.17), "Plastic_Dark", stand((q * (low(1.03) + 0.004), 1.03, -0.245)), 0.01)  # door handle
    s.tube([(q * (low(1.03) + 0.022), 1.035, z) for z in (-0.31, -0.25, -0.18)], 0.011, "Black", 8)
    for y in (0.70, 1.02):
        s.box((0.028, 0.06, 0.10), "Plastic_Dark", stand((q * (low(y) + 0.004), y, 0.563)), 0.01)
    for z, y in ((FRONT - 0.525, 0.375), (REAR - 0.545, 0.40)):  # mud flaps
        s.box((0.27, 0.29, 0.016), "Rubber", stand((q * 0.735, y, z), 0, 0.05), 0.007, 1)
    s.box((0.02, 0.10, 0.17), "Plastic_Dark", stand((q * (low(1.0) + 0.004), 0.995, 0.965 if q < 0 else 0.98)), 0.008)  # air intake
    if q > 0:
        for y in (0.968, 0.995, 1.022):
            s.box((0.012, 0.010, 0.145), "Black", stand((q * (low(1.0) + 0.013), y, 0.98)), 0.004, 1)
for x in (-0.60, 0.12):  # wipers, parked
    glass = lambda a, b: screen((a, b, 0.012))
    s.tube([glass(x + 0.06, 1.20), glass(x + 0.20, 1.236), glass(x + 0.33, 1.262)], 0.007, "Black", 6)
    s.tube([glass(x + 0.05, 1.272), glass(x + 0.33, 1.262), glass(x + 0.50, 1.256)], 0.0085, "Black", 6)
    s.ball(glass(x + 0.06, 1.20), 0.017, "Black", 10, 6)
letters(s, "Td9", 0.15, 0.055, stand((low(1.05) - 0.001, 1.045, -0.55), math.pi / 2), 0, "Hubcap", 0.007)
letters(s, "Td9", 0.15, 0.055, stand((-low(1.05) + 0.001, 1.045, -0.55), -math.pi / 2), 0, "Hubcap", 0.007)
s.done(True)

# ---------------------------------------------------------------- tail: lamps, bumper, the spare on the door


def wheel(s, frame, both=True):
    """A fat tyre on a five-spoked wheel; the frame's y runs out of the car."""
    r, w = RADIUS - 0.012, TREAD
    tyre = fillet([(0.225, w * 0.78), (0.262, w * 0.96), (0.33, w * 1.0), (r, w * 0.80), (r + 0.002, 0.0), (r, -w * 0.80), (0.33, -w * 1.0), (0.262, -w * 0.96), (0.225, -w * 0.78)], [0, 0.02, 0.05, 0.045, 0, 0.045, 0.05, 0.02, 0], 2)
    s.lathe(tyre, "Tire", 44, frame, out=("from", frame((0, 0, 0))))
    m = 21
    for i in range(m):
        for side in (1, -1):
            a = (i + (0.25 if side > 0 else 0.75)) * TAU / m
            c, k = math.cos(a), math.sin(a)
            # A block of the tread, its outer end folded over the shoulder.
            t = lambda p: (lambda rr, along: frame((rr * k + along * c, p[1], rr * c - along * k)))(r + p[2], p[0])
            s.box((0.080, 0.080, 0.026), "Tire", lambda p: t((p[0] + 0.014 * side * p[1] / 0.039, side * 0.047 + p[1], p[2])), 0.001, 0)
            s.box((0.062, 0.030, 0.05), "Tire", lambda p: t((p[0], side * (w * 0.88 + p[1]), p[2] - 0.034 - 0.35 * p[1])), 0.001, 0)
    lip = [(0.232, w * 0.70), (0.236, w * 0.90), (0.222, w * 0.92), (0.204, w * 0.62), (0.200, w * 0.1)]
    s.lathe(fillet(lip, [0, 0.008, 0.01, 0.02, 0], 2), "Hubcap", 40, frame, out=("along", (np.array(frame((0, 1, 0))) - frame((0, 0, 0)))))
    s.lathe([(0.0, w * 0.12), (0.205, w * 0.12)], "Black", 32, frame, out=("along", (np.array(frame((0, 1, 0))) - frame((0, 0, 0)))))
    # Spokes: a dished plate with five holes.
    hole = lambda i: rounded([(d * math.sin(a), d * math.cos(a)) for d, a in ((0.088, i * TAU / 5 - 0.24), (0.182, i * TAU / 5 - 0.35), (0.188, i * TAU / 5), (0.182, i * TAU / 5 + 0.35), (0.088, i * TAU / 5 + 0.24))], [0.014, 0.022, 0.05, 0.022, 0.014], 2)
    disc = [(0.209 * math.sin(t), 0.209 * math.cos(t)) for t in np.arange(30) * TAU / 30]
    dish = lambda p: frame((p[0], w * 0.60 + p[2] - 0.9 * max(0.0, 0.15 - math.hypot(p[0], p[1])) ** 1.5, p[1]))
    s.panel(disc, "Hubcap", dish, [hole(i) for i in range(5)], thick=0.03, edge=0.009, steps=0, cell=0.09)
    s.lathe(fillet([(0.05, w * 0.4), (0.048, w * 0.70), (0.036, w * 0.76), (0.0, w * 0.77)], [0, 0.01, 0.01, 0], 4), "Hubcap", 24, frame, out=("from", frame((0, 0, 0))))
    for i in range(5):
        a = (i + 0.5) * TAU / 5
        s.lathe([(0.0105, w * 0.38), (0.0105, w * 0.50), (0.0, w * 0.52)], "Chrome", 6, lambda p, a=a: frame((p[0] + 0.068 * math.sin(a), p[1], p[2] + 0.068 * math.cos(a))), out=("from", frame((0.068 * math.sin(a), 0, 0.068 * math.cos(a)))))
    if both:  # the inner side, with its brake
        inwards = np.array(frame((0, 0, 0))) - frame((0, 1, 0))
        s.lathe(fillet([(0.226, -w * 0.78), (0.21, -w * 0.5), (0.15, -w * 0.45), (0.145, -w * 0.62), (0.0, -w * 0.62)], [0, 0.01, 0.01, 0.01, 0], 1), "Bumper", 28, frame, out=("along", inwards))


for q, n in ((1, "FL"), (-1, "FR"), (1, "RL"), (-1, "RR")):
    at = (q * TRACK, RADIUS, FRONT if n[0] == "F" else REAR)
    s = Shape("Wheel_" + n, at)
    wheel(s, stand(at, q * math.pi / 2, math.pi / 2))
    s.done(True)

SPARE = (0.0, 0.945, TAIL - 0.155)
s = Shape("Spare")
f = astern(*SPARE)
wheel(s, lambda p: f(tuple(np.array(p) * (0.94, 0.94, 0.94))), False)
s.tube([(0, SPARE[1], z) for z in (TAIL - 0.02, TAIL - 0.08, TAIL - 0.14)], 0.05, "Black", 10)
# What the law wants written on it, more or less.
f = stand((0, SPARE[1], SPARE[2] - 0.118), math.pi)
s.lathe(fillet([(0.0, -0.03), (0.206, -0.03), (0.212, -0.004), (0.196, 0.008), (0.0, 0.013)], [0, 0.006, 0.01, 0.01, 0], 4), "Plate", 48, lambda p: f((p[0], p[2], p[1])))
s.lathe(fillet([(0.180, 0.0085), (0.180, 0.013), (0.168, 0.0135), (0.168, 0.0095)], [0, 0.002, 0.002, 0], 2), "Black", 48, lambda p: f((p[0], p[2], p[1])), out=("along", (0, 0, -1)))
letters(s, "9", 0.2, 0.165, lambda p: f((p[0], p[1] + 0.032, p[2])), 0.0115)
letters(s, "POSTI", 0.17, 0.046, lambda p: f((p[0], p[1] - 0.096, p[2])), 0.011)
s.done(True)

s = Shape("Tail_Lamps")
for q in SIDES:
    s.panel(rounded(square(q * 0.625 - 0.082, q * 0.625 + 0.082, 0.655, 1.075), 0.04), "Plastic_Dark", lambda p: (p[0], p[1], TAIL - 0.014 - p[2]), thick=0.03, edge=0.01)
    lamp(s, astern(q * 0.625, 0.86, TAIL - 0.02), 0.058, "TailLight", "Chrome", 0.02, 0.4, 20)
    lamp(s, astern(q * 0.625, 0.997, TAIL - 0.02), 0.046, "Indicator", "Chrome", 0.02, 0.4, 20)
    lamp(s, astern(q * 0.625, 0.728, TAIL - 0.02), 0.042, "Reflector", "Chrome", 0.02, 0.4, 20)
s.done(True)
s = Shape("Rear_Bumper")
s.box((1.68, 0.135, 0.15), "Bumper", stand((0, 0.50, TAIL - 0.065)), 0.035, 4)
for y in (0.72, 1.12, 1.5):  # hinges and handle of the back door
    s.box((0.13, 0.055, 0.03), "Plastic_Dark", stand((0.43, y, TAIL - 0.028)), 0.011)
s.box((0.10, 0.05, 0.035), "Plastic_Dark", stand((-0.355, 1.215, TAIL - 0.034)), 0.013)
s.done(True)
plate("Rear_Plate", stand((0, 0.50, TAIL - 0.148), math.pi))

s = Shape("Underneath")
for q in SIDES:
    s.box((0.10, 0.12, 3.30), "Black", stand((q * 0.36, 0.49, -0.07)), 0.02, 1)
    s.tube(curve([(q * 0.47, 0.44, -1.0), (q * 0.47, 0.42, -1.5), (q * 0.47, 0.375, -1.72), (q * 0.47, 0.375, -1.90)], 14), 0.036, "Hubcap", 14)
    s.lathe([(0.0, 0.0), (0.030, 0.0)], "Black", 14, astern(q * 0.47, 0.375, -1.937), out=("along", (0, 0, -1)))
for z in (FRONT, REAR):
    s.tube([(x, RADIUS, z) for x in np.linspace(-0.62, 0.62, 5)], 0.045, "Black", 10)
    s.ball((0.14, RADIUS, z), (0.10, 0.115, 0.13), "Black", 16, 10)
s.box((1.50, 0.05, 1.20), "Black", stand((0, 0.565, -0.035)), 0.01, 1)
s.box((2 * HOUSE, 0.05, 1.18), "Black", stand((0, 0.565, -1.17)), 0.01, 1)
s.done(True)

# ---------------------------------------------------------------- roof rack

BED, RAIL = 1.965, 2.075
s = Shape("Rack")
hoop = rounded(square(-0.70, 0.70, -1.70, 0.44), 0.09, 6)
hoop = [((hoop[-1][0] + hoop[0][0]) / 2, (hoop[-1][1] + hoop[0][1]) / 2), *hoop, ((hoop[-1][0] + hoop[0][0]) / 2, (hoop[-1][1] + hoop[0][1]) / 2)]
for y, r in ((BED, 0.015), (2.02, 0.010), (RAIL, 0.015)):
    s.tube([(x, y, z) for x, z in hoop], r, "Hubcap", 8, up=(0, 1, 0))
for z in np.linspace(-1.62, 0.36, 7):
    for q in SIDES:
        s.tube([(q * 0.70, BED, z), (q * 0.70, RAIL, z)], 0.0095, "Hubcap", 6)
for x in np.linspace(-0.52, 0.52, 5):
    for z in (-1.70, 0.44):
        s.tube([(x, BED, z), (x, RAIL, z)], 0.0095, "Hubcap", 6)
for z in np.linspace(-1.55, 0.29, 12):
    s.box((1.40, 0.012, 0.05), "Hubcap", stand((0, BED - 0.004, z)), 0.005, 1)
for q in SIDES:
    for z in (-1.52, -0.98, -0.44, 0.10):
        for d in (-0.045, 0.045):
            s.tube([(q * 0.766, EAVES + 0.005, z + d), (q * 0.756, EAVES + 0.09, z + d), (q * 0.705, BED, z + d)], 0.010, "Hubcap", 6)
        s.box((0.035, 0.035, 0.13), "Hubcap", stand((q * 0.766, EAVES + 0.006, z)), 0.009, 1)
    s.tube([(q * 0.70, BED, 0.40), (q * 0.722, 1.72, 0.487), (q * 0.768, 1.215, 0.622)], 0.0125, "Hubcap", 8)
    s.box((0.045, 0.05, 0.03), "Hubcap", stand((q * 0.768, 1.205, 0.625)), 0.01, 1)
s.done()

# ---------------------------------------------------------------- inside: three rows of three

DRIVER = 0.43
s = Shape("Cabin_Floor")
s.box((1.52, 0.04, 1.20), "Carpet", stand((0, 0.61, -0.035)), 0.01, 1)
s.box((2 * HOUSE, 0.04, 1.18), "Carpet", stand((0, 0.61, -1.17)), 0.01, 1)
s.box((1.52, 0.60, 0.04), "Plastic_Dark", stand((0, 0.88, 0.545)), 0.01, 1)
s.box((1.40, 0.02, LONG - 0.12), "Headliner", stand((0, EAVES - 0.022, MID)), 0.008, 1)
for q in SIDES:
    a = np.linspace(0.2, math.pi - 0.2, 15)
    over = lambda x, k: [(q * x, HUB + (ARCH + 0.014) * k * math.sin(t), REAR + (ARCH + 0.014) * k * math.cos(t)) for t in a]
    s.grid([over(HOUSE - 0.01, 1), over(0.77, 1)], "Carpet", False, out=("from", (q * 0.6, HUB, REAR)))
    s.grid([over(HOUSE - 0.01, 0.4), over(HOUSE - 0.01, 1)], "Carpet", False, out=("along", (-q, 0, 0)))
    s.panel(rounded(square(-0.33, 0.50, 0.64, 1.13), 0.05), "Trim", flank(-q, lambda y: 0.052 - low(y)), thick=0.012, edge=0.005, steps=1)  # door cards
    s.tube([(q * 0.735, 1.0, z) for z in (-0.20, 0.0, 0.18)], 0.02, "Plastic_Dark", 10)
s.done(True)
s = Shape("Seats")
for z in (-0.17, -0.80, -1.41):
    gap, wide, middle = (0.45, 0.41, 0.36) if z > -0.5 else (0.362, 0.36, 0.34)  # at the back they sit between the wheels
    for x, k in ((-gap, wide), (0.0, middle), (gap, wide)):
        s.pillow((k, 0.15, 0.42), "Seat_Tan", stand((x, 0.86, z + 0.04), 0, -0.07), 0.34, 16, 8)
        s.pillow((k, 0.47, 0.13), "Seat_Tan", stand((x, 1.12, z - 0.17), 0, -0.13), 0.34, 16, 8)
        s.pillow((k * 0.68, 0.145, 0.095), "Seat_Dark", stand((x, 1.42, z - 0.215), 0, -0.13), 0.45, 16, 8)
        for d in (-0.05, 0.05):
            s.tube([(x + d, 1.33, z - 0.20), (x + d, 1.37, z - 0.207)], 0.007, "Chrome", 6, False)
    s.box((2 * gap + 0.3, 0.16, 0.36), "Plastic_Dark", stand((0, 0.71, z + 0.02)), 0.02, 1)
s.done(True)

s = Shape("Dashboard")
s.pillow((1.48, 0.12, 0.25), "Dash", stand((0, 1.115, 0.435)), (0.3, 0.12), 24, 14)
s.box((1.44, 0.17, 0.10), "Dash", stand((0, 1.0, 0.475)), 0.03)
s.pillow((0.42, 0.15, 0.13), "Plastic_Dark", stand((DRIVER, 1.185, 0.385), 0, -0.25), 0.3, 24, 12)
s.box((0.30, 0.135, 0.04), "Plastic_Dark", stand((0, 1.09, 0.315), 0, -0.2), 0.018)
s.tube(curve([(-0.62, 1.15, 0.335), (-0.60, 1.165, 0.285), (-0.42, 1.168, 0.275), (-0.24, 1.165, 0.285), (-0.22, 1.15, 0.335)], 16), 0.015, "Plastic_Dark", 10)  # something to hold on to
s.done(True)
s = Shape("Dials")


def dial(x, y, z, r, tilt, needle):
    f = stand((x, y, z), math.pi, tilt)
    g = lambda p: f((p[0], p[2], p[1]))  # y runs out of the dial, towards the driver
    s.lathe(fillet([(r * 0.95, -0.01), (r * 1.14, -0.008), (r * 1.14, 0.007), (r * 1.0, 0.009), (r * 0.98, 0.001)], [0, 0.004, 0.005, 0.003, 0], 3), "Chrome", 20, g, out=("along", (0, 0.2, -1)))
    s.lathe([(0.0, 0.002), (r, 0.002)], "Plate", 20, g, out=("along", (0, 0.2, -1)))
    for t in np.linspace(-2.2, 2.2, 9):
        s.tube([g((math.sin(t) * r * d, 0.0035, math.cos(t) * r * d)) for d in (0.78, 0.9)], 0.0016, "Black", 4)
    s.tube([g((math.sin(needle) * r * d, 0.0065, math.cos(needle) * r * d)) for d in (-0.15, 0.3, 0.75)], 0.0024, "Knob", 6)


dial(DRIVER + 0.092, 1.197, 0.3175, 0.052, 0.25, -1.6)
dial(DRIVER - 0.092, 1.197, 0.3175, 0.052, 0.25, -0.9)
dial(0.085, 1.107, 0.2915, 0.036, 0.2, 0.6)
dial(0.0, 1.107, 0.2915, 0.036, 0.2, -0.4)
dial(-0.085, 1.107, 0.2915, 0.036, 0.2, 1.2)
for i, m in enumerate(("Knob", "Plate", "Plate", "Jersey")):
    s.ball((-0.09 + 0.06 * i, 1.05, 0.293), (0.012, 0.012, 0.015), m, 10, 6)
s.done()
s = Shape("Levers")
for x, z, h, knob in ((0.13, 0.20, 1.0, "Black"), (-0.02, 0.16, 0.90, "Jersey"), (-0.10, 0.16, 0.86, "Knob")):
    s.tube(curve([(x, 0.63, z + 0.08), (x, 0.80, z + 0.06), (x, h, z)], 8), 0.010, "Chrome", 8)
    s.ball((x, h + 0.02, z - 0.006), 0.028, knob, 14, 10)
s.done()

WHEEL, LEAN = (DRIVER, 1.115, 0.20), 0.55
s = Shape("Steering_Wheel", WHEEL)
f = stand(WHEEL, 0, LEAN - math.pi / 2)  # y now runs towards the driver, up and back
s.ring(0.182, 0, 0.0165, 0.0165, "Plastic_Dark", 44, 10, f)
s.lathe(fillet([(0.0, -0.04), (0.048, -0.036), (0.056, -0.004), (0.0, 0.008)], [0, 0.01, 0.014, 0], 4), "Plastic_Dark", 24, f)
s.lathe(fillet([(0.030, 0.0), (0.027, 0.009), (0.0, 0.011)], [0, 0.004, 0], 3), "Hubcap", 20, f, out=("along", (0, 0.5, -1)))
for a in (TAU / 4, -TAU / 4, math.pi - 0.4, math.pi + 0.4):
    s.tube([f((math.sin(a) * d, -0.012 + 0.012 * d / 0.18, math.cos(a) * d)) for d in (0.04, 0.11, 0.177)], 0.0115, "Plastic_Dark", 8)
s.done()
s = Shape("Column")
s.tube([f((0, y, 0)) for y in (-0.04, -0.12, -0.21)], 0.024, "Plastic_Dark", 12)
for q in SIDES:
    s.tube([f((q * d, -0.07, 0.01)) for d in (0.02, 0.09, 0.15)], 0.0075, "Black", 8)
s.done()

s = Shape("Mirror")
f = stand((0, 1.615, 0.385), 0, 0.1)
s.pillow((0.23, 0.068, 0.034), "Plastic_Dark", f, 0.35, 20, 8)
s.panel(rounded(square(-0.104, 0.104, -0.026, 0.026), 0.012), "Mirror", lambda p: f((p[0], p[1], -0.0155 - p[2])), thick=0.006, edge=0.002, steps=1, cell=1)
s.tube([(0, 1.62, 0.395), (0, 1.66, 0.425), (0, 1.695, 0.435)], 0.009, "Plastic_Dark", 8)
# A little pine that has long since stopped smelling of anything.
s.tube([(0.03, 1.585, 0.38), (0.031, 1.55, 0.38), (0.032, 1.523, 0.38)], 0.0016, "Plate", 5)
tree = [(0.0, 0.045), (0.020, 0.018), (0.011, 0.018), (0.029, -0.010), (0.016, -0.010), (0.037, -0.040), (0.007, -0.040), (0.007, -0.055)]
s.panel(rounded([(x * 0.75, y * 0.75) for x, y in tree + [(-x, y) for x, y in tree[:0:-1]]], 0.002, 2), "Skin", lambda p: (0.032 + p[0], 1.49 + p[1], 0.38 + p[2]), thick=0.005, edge=0.0015, steps=0, cell=1)
s.done(True)

# ---------------------------------------------------------------- numbers, file, pictures

finish(dict(front=((3.6, 2.2, 6.0), (0, 1.0, 0), 50), photo=((-3.9, 1.9, 5.6), (0, 0.98, 0), 50), rear=((2.6, 2.5, -6.2), (0, 1.0, 0), 50), side=((8.5, 1.5, 0.0), (0, 1.0, 0), 55),
            low=((2.4, 0.35, 4.4), (0, 0.8, 0), 45), top=((2.0, 5.6, -4.2), (0, 1.3, -0.3), 50), wheel=((2.6, 0.7, 2.0), (0.8, 0.5, 1.1), 60), inside=((DRIVER, 1.47, -0.14), (DRIVER - 0.05, 1.36, 1), 20)), hide=[f"Glass_{n}" for n in WINDOWS])
