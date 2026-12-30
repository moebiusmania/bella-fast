"""Builds the UFO: a film saucer of the fifties with its little green driver.

    blender -b --factory-startup --python-exit-code 1 -P models/ufo_build.py      writes models/ufo.blend
    ... -- /tmp/ufo [front rear driver under inside]                                              and pictures of it

Like the other car: nose along -X, up +Z, ground at z=0, metres, everything under one empty. Here shapes are written in the
game's axes (x to the driver's left, y up, z ahead) and turned on the way into Blender. Materials carry the names that
art/hero.py knows. Steering_Wheel and Driver_Head have their origin where they turn. Plates and number need art/build/glyphs.npz.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "art"))
import mesh  # noqa: E402
import signs  # noqa: E402
from hero import LOOK  # noqa: E402

TAU = 2 * math.pi
turn = lambda p: (-p[2], -p[0], p[1])  # game to Blender

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
for m in list(bpy.data.materials):
    bpy.data.materials.remove(m)
car = bpy.data.collections.new("UFO")
bpy.context.scene.collection.children.link(car)
root = bpy.data.objects.new("UFO", None)
root.empty_display_size = 0.4
car.objects.link(root)


def material(name):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    color, rough, metal, kind = LOOK[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    c = [((v / 255 + 0.055) / 1.055) ** 2.4 if v > 10 else v / 255 / 12.92 for v in mesh.rgb(color)]
    if kind == 1:  # the lacquer of the first paint on offer
        c, metal, rough = [0.74, 0.78, 0.82], 0.85, 0.16
        b.inputs["Coat Weight"].default_value = 1.0
    b.inputs["Base Color"].default_value = (*c, 1)
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metal
    if name == "Glass":
        b.inputs["Transmission Weight"].default_value, b.inputs["IOR"].default_value = 1.0, 1.02
    if kind in (2, 3, 5, 6):
        b.inputs["Emission Color"].default_value = (*c, 1)
        b.inputs["Emission Strength"].default_value = {2: 3.0, 3: 0.6, 5: 1.6, 6: 2.5}[kind]
    return m


class Shape:
    """One object of the model, put together from pieces, each with its own material."""

    def __init__(self, name, origin=(0, 0, 0)):
        self.name, self.origin, self.bm, self.mats = name, Vector(turn(origin)), bmesh.new(), []

    def add(self, verts, faces, mat, out=None):
        """`out`: a point inside the piece, or a direction: its faces, as a whole, look away from the one or along the other.
        "as is" keeps them; without it the piece is taken for a closed one."""
        if mat not in self.mats:
            self.mats.append(mat)
        vs = [self.bm.verts.new(Vector(turn(v)) - self.origin) for v in verts]
        made = []
        for f in faces:
            f = [vs[i] for i in f]
            f = [v for i, v in enumerate(f) if (v.co - f[i - 1].co).length > 1e-7]
            if len(f) > 2:
                q = self.bm.faces.new(f)
                q.material_index, q.smooth = self.mats.index(mat), True
                made.append(q)
        if out == "as is":
            return self
        if out is not None:
            lean = 0.0
            for q in made:
                q.normal_update()
                d = Vector(turn(out[1])) if out[0] == "along" else (q.calc_center_median() - (Vector(turn(out[1])) - self.origin)).normalized()
                lean += q.normal.dot(d) * q.calc_area()
            if lean < 0:
                for q in made:
                    q.normal_flip()
        else:
            # Welded first: loose corners would leave the sides unaware of each other.
            bmesh.ops.remove_doubles(self.bm, verts=vs, dist=1e-6)
            bmesh.ops.recalc_face_normals(self.bm, faces=[q for q in made if q.is_valid])
        return self

    def done(self):
        bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=1e-6)
        bmesh.ops.dissolve_degenerate(self.bm, edges=self.bm.edges, dist=1e-5)
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(material(m))
        me.set_sharp_from_angle(angle=math.radians(38))
        ob = bpy.data.objects.new(self.name, me)
        ob.location, ob.parent = self.origin, root
        car.objects.link(ob)
        return ob

    # ------------------------------------------------------------ pieces

    def grid(self, rows, mat, closed=True, frame=None, out=None):
        """Rows of points; neighbours are joined. `frame` moves the points first."""
        n, k = len(rows[0]), len(rows)
        pts = [p if frame is None else frame(p) for r in rows for p in r]
        span = n if closed else n - 1
        return self.add(pts, [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(k - 1) for j in range(span)], mat, out)

    def lathe(self, profile, mat, seg=64, frame=None, out=None):
        """Turned about y. A profile that ends on the axis closes itself."""
        a = np.arange(seg) * TAU / seg
        return self.grid([[(r * math.sin(t), y, r * math.cos(t)) for t in a] for r, y in profile], mat, True, frame, out)

    def ring(self, r, y, a, b, mat, seg=64, sides=12, frame=None):
        """Fat hoop about y: its section is an ellipse of half sizes a (across) and b (up)."""
        loop = [(r + a * math.cos(t), y + b * math.sin(t)) for t in np.linspace(0, TAU, sides + 1)]
        return self.lathe(loop, mat, seg, frame)

    def ball(self, at, r, mat, seg=16, rings=10, frame=None, bend=None):
        r = (r,) * 3 if np.isscalar(r) else r
        def place(p):
            q = np.array(p) * r
            q = bend(q, p) if bend else q
            q = frame(q) if frame else q
            return tuple(np.array(q) + at)
        prof = [(math.cos(t), math.sin(t)) for t in np.linspace(-math.pi / 2, math.pi / 2, rings + 1)]
        return self.lathe([(max(0.0, c) if abs(c) > 1e-9 else 0.0, s) for c, s in prof], mat, seg, place)

    def tube(self, path, r, mat, sides=10, caps=True, flat=1.0):
        """Round bar along a smooth path, `r` one radius or one for each point; ends are rounded."""
        p = np.array(path, float)
        r = np.full(len(p), r) if np.isscalar(r) else np.array(r, float)
        t = np.gradient(p, axis=0)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        if caps:
            k = np.array([1.0, 0.7, 0.0])
            lift = np.array([0.0, 0.7, 1.0])
            p = np.concatenate([[p[0] - t[0] * r[0] * lift[i] for i in (2, 1)], p, [p[-1] + t[-1] * r[-1] * lift[i] for i in (1, 2)]])
            r = np.concatenate([[r[0] * k[2], r[0] * k[1]], r, [r[-1] * k[1], r[-1] * k[2]]])
            t = np.concatenate([[t[0]] * 2, t, [t[-1]] * 2])
        up = np.array([1.0, 0, 0]) if abs(t[len(t) // 2][0]) < 0.8 else np.array([0, 1.0, 0])
        rows = []
        for q, d, s in zip(p, t, r):
            u = up - d * np.dot(up, d)
            u /= np.linalg.norm(u)
            v = np.cross(d, u)
            rows.append([tuple(q + s * (u * math.cos(w) + v * math.sin(w) * flat)) for w in np.arange(sides) * TAU / sides])
        return self.grid(rows, mat)

    def box(self, size, mat, frame, r=0.02, steps=3):
        """Rounded box about its middle."""
        h = np.array(size) / 2
        r = min(r, *h)
        rows = []
        for t in np.linspace(-math.pi / 2, math.pi / 2, 2 * steps + 2):
            turns = [(q * math.pi / 2 + w, sx, sz) for q, (sx, sz) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))) for w in np.linspace(0, math.pi / 2, steps + 1)]
            rows.append([(sx * (h[0] - r) + r * math.cos(t) * math.cos(w), math.copysign(h[1] - r, t) + r * math.sin(t), sz * (h[2] - r) + r * math.cos(t) * math.sin(w)) for w, sx, sz in turns])
        n = len(rows[0])
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(rows) - 1) for j in range(n)]
        faces += [tuple(range(n)), tuple(range((len(rows) - 1) * n, len(rows) * n))]
        return self.add([frame(p) for row in rows for p in row], faces, mat)


def stand(at, yaw=0.0, pitch=0.0, roll=0.0):
    """A frame: turned as three.js does ('YXZ'), then moved."""
    m, at = mesh.turn(yaw, pitch, roll), np.array(at, float)
    return lambda p: tuple(m @ np.array(p, float) + at)


def fillet(points, radii, steps=5):
    """A profile with its corners rounded."""
    out = []
    for i, (p, r) in enumerate(zip(points, radii)):
        p = np.array(p, float)
        if r == 0 or i in (0, len(points) - 1):
            out.append(tuple(p))
            continue
        a, b = np.array(points[i - 1]) - p, np.array(points[i + 1]) - p
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        k = min(r, la * 0.49, lb * 0.49)
        s, e = p + a / la * k, p + b / lb * k
        out += [tuple(s * (1 - t) ** 2 + p * 2 * t * (1 - t) + e * t * t) for t in np.linspace(0, 1, steps + 1)]
    return out


def curve(points, n):
    """A smooth path through some points (Catmull-Rom)."""
    p = np.array(points, float)
    p = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
    out = []
    for u in np.linspace(0, len(p) - 3, n):
        i = min(int(u), len(p) - 4)
        t = u - i
        a, b, c, d = p[i:i + 4]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.array(out)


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
    k = mesh.Kit()
    signs.letters(k, "SPAZIO", 0, 0, 0.0101, 0.41, 0.078, "#26262c", font=3, depth=0.004)
    p, n, _, _, _, _, t = k.arrays()
    s.add([f(q) for q in p], t.tolist(), "Black", "as is")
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

# ---------------------------------------------------------------- numbers, file, picture

tris = {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in car.objects if o.type == "MESH"}
co = np.concatenate([np.array([o.matrix_world @ v.co for v in o.data.vertices]) + np.array(o.location) for o in car.objects if o.type == "MESH"])
print("CAR ufo", sum(tris.values()), "triangles", co.min(0).round(3), co.max(0).round(3))
print("CAR", tris)

world = bpy.data.worlds.new("Studio")
world.use_nodes = True
next(n for n in world.node_tree.nodes if n.type == "BACKGROUND").inputs[0].default_value = (0.62, 0.60, 0.72, 1)
sc = bpy.context.scene
sc.world = world
stage = bpy.data.collections.new("Studio")
sc.collection.children.link(stage)
floor = bpy.data.meshes.new("Floor")
floor.from_pydata([(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)], [], [(0, 1, 2, 3)])
m = bpy.data.materials.new("Floor")
m.use_nodes = True
next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (0.55, 0.52, 0.62, 1)
floor.materials.append(m)
stage.objects.link(bpy.data.objects.new("Floor", floor))
sun = bpy.data.lights.new("Sun", "SUN")
sun.energy, sun.angle, sun.color = 2.6, 0.25, (1.0, 0.93, 0.84)
o = bpy.data.objects.new("Sun", sun)
o.rotation_euler = (0.75, 0.25, -0.9)
stage.objects.link(o)
cam = bpy.data.cameras.new("Camera")
cam.lens = 50
eye = bpy.data.objects.new("Camera", cam)
stage.objects.link(eye)
sc.camera = eye


def aim(at, to, lens=50):
    eye.location, cam.lens = turn(at), lens
    eye.rotation_euler = (Vector(turn(to)) - eye.location).to_track_quat("-Z", "Y").to_euler()


aim((3.0, 1.9, 5.2), (0, 0.82, 0))
sc.render.engine = "CYCLES"
sc.cycles.samples, sc.cycles.use_denoising = 64, True
sc.view_settings.view_transform = "Khronos PBR Neutral"
sc.render.resolution_x, sc.render.resolution_y = 1100, 760
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "models/ufo.blend"), compress=True)
if "--" in sys.argv:
    import light

    light.gpu()
    sc.cycles.samples, sc.render.resolution_x, sc.render.resolution_y = 20, 900, 620
    out, *names = sys.argv[sys.argv.index("--") + 1:]
    views = dict(front=((3.0, 1.9, 5.2), (0, 0.82, 0), 50), rear=((-2.6, 2.4, -5.4), (0, 0.8, 0), 50), driver=((0.7, 1.55, 1.75), (0, 1.2, 0), 50), under=((1.9, 0.25, 4.6), (0, 0.6, 0), 45), inside=((0, 1.27, -0.08), (0, 1.17, 1), 20))
    for name in names or views:
        for o in ("Driver_Head", "Glass_Dome"):
            bpy.data.objects[o].hide_render = name == "inside"
        cam.clip_start = 0.03
        aim(*views[name])
        sc.render.filepath = f"{out}_{name}.png"
        bpy.ops.render.render(write_still=True)
