"""Models every building of the plan: pastel sheet-metal sheds, saw-tooth factories, plaster offices, and what is
painted, bolted and piled on them. Front is local +z. See mesh.Kit for the shapes."""
import math
import random

import numpy as np

import mesh
from mesh import mix, shade

WHITE, CREAM, INK, STEEL, DARK = "#f6f3ea", "#efe6d2", "#33343f", "#aeb6bd", "#4a505c"
ROOFS = ["#c9a59a", "#9db4c0", "#b9b3c6", "#a7bfae", "#d2b48c", "#a3adb8"]
GLASS = "#4f7f96"
WARM, COOL, LAMP = 90, 150, 255  # glow: what is lit at night
YELLOW = "#ffc42e"


def lit(rnd, chance=0.34):
    return rnd.choice((WARM, WARM, COOL)) if rnd.random() < chance else 0


# ---------------------------------------------------------------- walls

def cladding(k, u0, u1, y0, t0, t1, colors, stripes, rnd, layer="sheet"):
    """Wall panel facing +z between u0 and u1, from y0 up to a top that slopes from t0 to t1; sheets change colour."""
    span = u1 - u0
    n = max(1, round(span / (1.2 if stripes else 4.8)))
    if stripes:  # runs of one to three sheets, the main colour about half the time
        cols = []
        while len(cols) < n:
            c = colors[0] if rnd.random() < 0.45 else rnd.choice(colors[1:])
            cols += [mix(c, "#ffffff", rnd.uniform(0, 0.12))] * rnd.choice((1, 1, 2, 3))
        cols = cols[:n]
    else:
        cols = [mix(colors[0], colors[1], rnd.uniform(0, 0.16)) for _ in range(n)]
    rows = max(1, math.ceil((max(t0, t1) - y0) / 2.7))
    for i, c in enumerate(cols):
        a, b = u0 + span * i / n, u0 + span * (i + 1) / n
        ta, tb = t0 + (t1 - t0) * i / n, t0 + (t1 - t0) * (i + 1) / n
        ua, s = [], np.linspace(0, 1, rows + 1)
        pos = np.concatenate([np.c_[np.full(rows + 1, a), y0 + (ta - y0) * s, np.zeros(rows + 1)], np.c_[np.full(rows + 1, b), y0 + (tb - y0) * s, np.zeros(rows + 1)]])
        m = rows + 1
        tris = [t for r in range(rows) for t in ((r, m + r, m + r + 1), (r, m + r + 1, r + 1))]
        k.add(pos, np.tile([0, 0, 1.0], (2 * m, 1)), pos[:, :2] - [u0, 0], tris, c, layer)


def section(b):
    """Roof cross-section [(u, height above the eaves)...] over the span, which axis the span is along, its rise."""
    w, d, kind = b["w"], b["d"], b["kind"]
    along_x = {"gable": w <= d * 1.25, "twin": True, "mono": False, "saw": w >= d, "barrel": w <= d, "flat": True}[kind]
    s = w if along_x else d
    if kind == "gable":
        r = s * 0.17
        return [(-s / 2, 0), (0, r), (s / 2, 0)], along_x
    if kind == "twin":
        n = max(2, round(s / 19))
        t = s / n
        return [(-s / 2 + t * i / 2, (i % 2) * t * 0.19) for i in range(2 * n + 1)], along_x
    if kind == "mono":
        return [(-s / 2, 0), (s / 2, min(2.6, s * 0.13))], along_x
    if kind == "barrel":
        n, r = 12, s * 0.2
        return [(-s / 2 * math.cos(math.pi * i / n), r * math.sin(math.pi * i / n) ** 0.9) for i in range(n + 1)], along_x
    if kind == "saw":
        n = max(3, round(s / 9.5))
        t = s / n
        out = []
        for i in range(n):
            out += [(-s / 2 + i * t, 0), (-s / 2 + (i + 0.86) * t, 2.9)]
        return out + [(s / 2, 0)], along_x
    return [(-s / 2, 0), (s / 2, 0)], along_x


def walls(k, b, colors, rnd, layer):
    w, d, h = b["w"], b["d"], b["h"]
    prof, along_x = section(b)
    if b["kind"] == "flat":
        h += 0.9  # parapet
    sides = [(0, d / 2, 0, w, "x", 1), (0, -d / 2, math.pi, w, "x", -1), (w / 2, 0, math.pi / 2, d, "z", -1), (-w / 2, 0, -math.pi / 2, d, "z", 1)]
    for x, z, yaw, span, axis, sg in sides:
        with k.at(x, 0, z, yaw):
            if (axis == "x") == along_x and b["kind"] != "flat":
                pts = prof if sg > 0 else [(-u, y) for u, y in reversed(prof)]
                for (u0, y0), (u1, y1) in zip(pts[:-1], pts[1:]):
                    if u1 - u0 > 0.05:
                        cladding(k, u0, u1, 0.3, h + y0, h + y1, colors, b["stripes"], rnd, layer)
            else:
                lift = max(y for _, y in prof) if b["kind"] == "mono" and z > 0 else 0
                cladding(k, -span / 2, span / 2, 0.3, h + lift, h + lift, colors, b["stripes"], rnd, layer)


def roof(k, b, color, trim, rnd):
    w, d, h = b["w"], b["d"], b["h"]
    prof, along_x = section(b)
    L = d if along_x else w
    over, big = 0.45, b["size"] != "small"
    if b["kind"] == "flat":
        k.box(w - 0.5, 0.3, d - 0.5, 0, h - 0.1, 0, shade(color, 0.92), "concrete", 0.05, div=9)
        for x, z, bw, bd in ((0, d / 2, w + 0.35, 0.5), (0, -d / 2, w + 0.35, 0.5), (w / 2, 0, 0.5, d - 0.2), (-w / 2, 0, 0.5, d - 0.2)):
            k.box(bw, 0.28, bd, x, h + 0.82, z, trim, r=0.08, div=8)
        return
    with k.at(yaw=0 if along_x else -math.pi / 2):
        for i, ((u0, y0), (u1, y1)) in enumerate(zip(prof[:-1], prof[1:])):
            du, dy = u1 - u0, y1 - y0
            ln, a = math.hypot(du, dy), math.atan2(dy, du)
            if b["kind"] == "saw" and dy < 0:  # the steep side of a tooth is all window
                m = max(2, round(L / 5))
                for j in range(m):
                    c = L / m
                    with k.at((u0 + u1) / 2, h + (y0 + y1) / 2, -L / 2 + (j + 0.5) * c, math.pi / 2):
                        with k.at(pitch=-(a + math.pi / 2)):
                            k.quad((-c / 2 + 0.2, -ln / 2 + 0.3, 0.06), (c / 2 - 0.2, -ln / 2 + 0.3, 0.06), (c / 2 - 0.2, ln / 2 - 0.25, 0.06), (-c / 2 + 0.2, ln / 2 - 0.25, 0.06), GLASS, "glass", lit(rnd, 0.6))
                            k.ring(c, ln, 0.22, 0.16, 0, -ln / 2, 0, WHITE)
                continue
            e0 = over if i == 0 and b["kind"] != "saw" else 0
            e1 = over if i == len(prof) - 2 and b["kind"] != "saw" else 0.25 if b["kind"] == "saw" else 0
            c = (e1 - e0) / 2
            with k.at((u0 + u1) / 2, h + (y0 + y1) / 2 + 0.02, 0, roll=a):
                k.box(ln + e0 + e1 + (0.03 if b["kind"] == "barrel" else 0), 0.2, L + 2 * over, c, 0, 0, color, "roof", 0.05 if b["kind"] != "barrel" else 0.01, div=4 if ln < 14 else 6, spin=True)
                if b["kind"] != "barrel" and ln > 3:  # painted edge boards at both ends
                    for s in (-1, 1):
                        k.box(ln + e0 + e1 + 0.12, 0.34, 0.14, c, -0.1, s * (L / 2 + over), trim, r=0.04)
                if b["kind"] in ("gable", "twin", "mono") and big:
                    for j in range(int(L / 7)):  # light strips
                        z = -L / 2 + (j + 0.5) * L / int(L / 7)
                        k.box(ln * 0.5, 0.12, 1.1, 0, 0.18, z, "#a9c9d4", "glass", 0.04, glow=lit(rnd, 0.5))
        if b["kind"] in ("gable", "twin"):
            for i in range(1, len(prof) - 1, 2):
                k.box(0.62, 0.16, L + 2 * over + 0.1, prof[i][0], h + prof[i][1] + 0.14, 0, trim, r=0.06, div=8)
                for j in range(max(1, int(L / 11)) if big else rnd.randrange(2)):  # spinning vents along the ridge
                    z = -L / 2 + (j + 0.5) * L / max(1, int(L / 11))
                    k.cyl(0.26, 0.4, prof[i][0], h + prof[i][1] + 0.26, z, STEEL, seg=12)
                    k.ball(0.42, prof[i][0], h + prof[i][1] + 0.95, z, "#dfe4e6", "roof", 14, 6, 0.8)
        if b["kind"] == "barrel":
            for s in (-1, 1):  # painted hoops at the ends
                pts = [(u, h + y + 0.1, s * (L / 2 + over)) for u, y in prof]
                k.tube(pts, 0.17, trim)
        # Gutters along the eaves, with a pipe down at each end.
        ends = [prof[0]] if b["kind"] == "mono" else [prof[0], prof[-1]]
        if b["kind"] != "saw":
            for u, y in ends:
                s = 1 if u > 0 else -1
                gx = u + s * (over + 0.05)
                k.box(0.2, 0.18, L + 0.6, gx, h + y - 0.24 - over * 0.2, 0, WHITE, r=0.07, div=8)
                for e in (-1, 1):
                    z = e * (L / 2 - 0.45)
                    k.tube([(gx, h + y - 0.2, z), (gx, h + y - 0.55, z), (u + s * 0.16, h + y - 0.95, z), (u + s * 0.16, 0.25, z), (u + s * 0.4, 0.1, z)], 0.075, WHITE, sides=6)


# ---------------------------------------------------------------- openings and fittings (on a wall facing +z)

def window(k, x, y, w, h, rnd, frame=WHITE, panes=2, chance=0.34):
    k.quad((x - w / 2 + 0.05, y + 0.05, 0.035), (x + w / 2 - 0.05, y + 0.05, 0.035), (x + w / 2 - 0.05, y + h - 0.05, 0.035), (x - w / 2 + 0.05, y + h - 0.05, 0.035), GLASS, "glass", lit(rnd, chance))
    k.ring(w, h, 0.13, 0.13, x, y, 0, frame)
    for i in range(1, panes):
        k.box(0.08, h - 0.2, 0.09, x - w / 2 + w * i / panes, y + 0.1, 0.05, frame, r=0.025)
    k.box(w + 0.3, 0.12, 0.3, x, y - 0.12, 0.12, shade(frame, 0.92), "concrete", 0.04)


def door(k, x, w, h, color, frame, rnd, lamp=True, posts=True):
    """Roller door with its frame, hood, lamp and yellow guard posts."""
    k.box(w, h, 0.12, x, 0.02, 0.03, color, "shutter", 0.03, div=2.6)
    k.box(w * 0.98, 0.2, 0.18, x, 0.04, 0.06, shade(color, 0.75), "rubber", 0.05)
    for s in (-1, 1):
        k.box(0.34, h + 0.36, 0.36, x + s * (w / 2 + 0.15), 0, 0.12, frame, r=0.06, div=3)
        if posts:
            px = x + s * (w / 2 + 0.75)
            k.lathe([(0.13, 0), (0.13, 0.32), (0.13, 0.48), (0.13, 0.66), (0.13, 0.82), (0.13, 0.98), (0.07, 1.05), (0, 1.06)], px, 0, 0.9, seg=9, bands=[YELLOW, INK, YELLOW, INK, YELLOW, YELLOW, YELLOW])
    k.box(w + 0.95, 0.42, 0.42, x, h + 0.1, 0.14, frame, r=0.08, div=3)
    k.box(w + 1.3, 0.12, 1.15, x, h + 0.56, 0.55, shade(frame, 0.95), "roof", 0.04, pitch=0.16)
    k.box(w + 0.8, 0.1, 1.6, x, 0.0, 0.7, "#c9c5ba", "concrete", 0.04)
    if lamp:
        wall_lamp(k, x, h + 1.35)


def wall_lamp(k, x, y):
    k.tube([(x, y, 0), (x, y + 0.25, 0.3), (x, y + 0.2, 0.75)], 0.035, INK, sides=6)
    k.lathe([(0.02, 0.16), (0.1, 0.16), (0.3, 0)], x, y + 0.02, 0.78, INK, seg=14)
    k.ball(0.13, x, y + 0.03, 0.78, "#fff3d6", "paint", 10, 6, 0.8, LAMP)


def small_door(k, x, color, rnd, frame=WHITE):
    k.box(1.05, 2.15, 0.1, x, 0.02, 0.04, color, "paint", 0.03)
    k.ring(1.32, 2.32, 0.14, 0.14, x, 0, 0, frame)
    k.quad((x - 0.28, 1.35, 0.1), (x + 0.28, 1.35, 0.1), (x + 0.28, 1.95, 0.1), (x - 0.28, 1.95, 0.1), GLASS, "glass", lit(rnd, 0.5))
    k.ball(0.05, x + 0.4, 1.02, 0.14, STEEL, seg=8, rings=5)
    k.box(1.5, 0.14, 0.9, x, 0, 0.45, "#c9c5ba", "concrete", 0.04)
    k.box(1.6, 0.1, 0.85, x, 2.5, 0.4, shade(color, 1.1), "paint", 0.04, pitch=0.12)


def aircon(k, x, y, z=0.32):
    k.box(0.95, 0.68, 0.4, x, y, z, "#eceeea", r=0.07)
    with k.at(x - 0.14, y + 0.34, z + 0.2):
        k.lathe([(0.28, 0), (0.28, 0.02), (0.22, 0.03)], color=DARK, seg=14, pitch=math.pi / 2)
        k.lathe([(0, 0.0), (0.22, 0.012)], color="#262a33", seg=14, pitch=math.pi / 2)


def board(k, letters, text, x, y, width, height, paint, rnd, lit_=True):
    """Shop sign: a rounded board with raised letters."""
    k.box(width, height, 0.22, x, y, 0.16, paint, r=0.1)
    k.ring(width - 0.12, height - 0.12, 0.07, 0.035, x, y + 0.06, 0.27, WHITE)
    letters(k, text, x, y + height / 2, 0.27, width * 0.88, height * 0.62, WHITE if paint not in ("#ffb703",) else INK, font=rnd.randrange(4), glow=LAMP if lit_ else 0)


def awning(k, x, y, w, depth, a, b):
    n = max(4, round(w / 0.55))
    for i in range(n):
        u = x - w / 2 + w * (i + 0.5) / n
        c = a if i % 2 else b
        k.box(w / n + 0.01, 0.05, depth, u, y - 0.18, depth / 2 - 0.05, c, "plaster", 0.02, pitch=0.3)
        k.box(w / n + 0.01, 0.28, 0.04, u, y - 0.62, depth * 0.955 - 0.05, c, "plaster", 0.018)


# ---------------------------------------------------------------- what they make, on the roof

def pencil(k, h, r, color, **kw):
    with k.at(**kw):
        k.lathe([(0, 0), (r * 0.9, 0), (r, 0.12), (r, h * 0.1)], color="#f39aa5", seg=6)
        k.lathe([(r * 1.04, h * 0.1), (r * 1.04, h * 0.17)], color="#d6c07a", seg=12, layer="roof")
        k.lathe([(r, h * 0.17), (r, h * 0.78)], color=color, seg=6)
        k.lathe([(r, h * 0.78), (r * 0.32, h * 0.94)], color="#eccf9f", seg=12, layer="wood")
        k.lathe([(r * 0.32, h * 0.94), (0, h)], color=color, seg=10)


def tyre(k, r, t, color=INK, hub=STEEL, **kw):
    """Standing tyre facing +z."""
    with k.at(**kw):
        with k.at(pitch=math.pi / 2):
            k.lathe([(r * 0.56, -t / 2), (r * 0.9, -t / 2), (r, -t * 0.28), (r, t * 0.28), (r * 0.9, t / 2), (r * 0.56, t / 2), (r * 0.52, t * 0.3), (r * 0.52, -t * 0.3), (r * 0.56, -t / 2)], color=color, layer="rubber", seg=28, soft=r * 0.3)
            if hub:
                k.lathe([(0, t * 0.2), (r * 0.2, t * 0.24), (r * 0.42, t * 0.1), (r * 0.54, t * 0.3)], color=hub, layer="roof", seg=24)


def spring(k, r, h, turns, wire, color, **kw):
    a = np.linspace(0, turns * 2 * math.pi, turns * 18)
    with k.at(**kw):
        k.tube(np.c_[r * np.cos(a), wire + (h - 2 * wire) * a / a[-1], r * np.sin(a)], wire, color, sides=9)


def cog(k, r, t, teeth, color, **kw):
    with k.at(**kw):
        with k.at(pitch=math.pi / 2):
            k.lathe([(r * 0.34, -t / 2), (r * 0.82, -t / 2), (r * 0.86, -t * 0.42), (r * 0.86, t * 0.42), (r * 0.82, t / 2), (r * 0.34, t / 2), (r * 0.34, -t / 2)], color=color, seg=30, soft=0.2)
        for i in range(teeth):
            a = 2 * math.pi * i / teeth
            with k.at(roll=a):
                k.box(r * 0.3, r * 0.22, t * 0.92, 0, r * 0.82, 0, color, r=0.07)


def bolt(k, r, h, color, **kw):
    with k.at(**kw):
        k.lathe([(0, 0), (r * 0.5, 0), (r * 0.56, 0.1), (r * 0.56, h * 0.75)], color=STEEL, layer="shutter", seg=18)
        k.lathe([(0, h * 0.75), (r * 0.94, h * 0.75), (r, h * 0.78), (r, h * 0.97), (r * 0.9, h), (0, h)], color=color, seg=6)
        k.lathe([(r * 0.58, h * 0.32), (r * 1.02, h * 0.32), (r * 1.06, h * 0.35), (r * 1.06, h * 0.5), (r * 1.02, h * 0.53), (r * 0.58, h * 0.53)], color=shade(color, 0.85), seg=6)


def flash(k, h, color, **kw):
    pts = [(0.1, 1.0), (-0.32, 0.45), (-0.04, 0.45), (-0.14, 0.0), (0.34, 0.62), (0.05, 0.62), (0.26, 1.0)]
    with k.at(**kw):
        o = [(x * h, y * h) for x, y in pts]
        for tri in ((0, 1, 2), (0, 2, 5), (0, 5, 6), (2, 3, 4), (2, 4, 5)):
            k.extrude([o[i] for i in tri], 0.5, z=-0.25, color=color, caps=True)


def bucket(k, r, h, color, **kw):
    with k.at(**kw):
        k.lathe([(0, 0), (r * 0.86, 0), (r * 0.9, 0.08), (r, h - 0.14), (r * 1.06, h - 0.1), (r * 1.06, h), (r * 0.96, h), (r * 0.93, h * 0.9), (0, h * 0.9)], color=STEEL, layer="roof", seg=24)
        k.lathe([(r * 0.965, h * 0.45), (r * 1.03, h * 0.9)], color=color, seg=24)
        k.ball(r * 0.95, 0, h * 0.88, 0, color, seg=18, squash=0.22)
        for a, l in ((0.5, 0.7), (0.9, 0.45), (1.25, 0.62), (2.0, 0.4)):  # drips
            x, z = r * 1.07 * math.cos(a), r * 1.07 * math.sin(a)
            k.tube([(x, h, z), (x * 1.02, h * (1 - l * 0.5), z * 1.02), (x, h * (1 - l), z)], 0.13, color)
        a = np.linspace(0, math.pi, 14)
        k.tube(np.c_[r * 1.05 * np.cos(a), h + r * 0.9 * np.sin(a) * 0.9, 0 * a], 0.06, DARK)


def bottle(k, h, color, label, **kw):
    r = h * 0.15
    with k.at(**kw):
        k.lathe([(0, 0), (r * 0.9, 0), (r, 0.12), (r, h * 0.55), (r * 0.42, h * 0.74), (r * 0.36, h * 0.92), (r * 0.44, h * 0.93), (r * 0.44, h * 0.97), (r * 0.36, h)], color=color, layer="glass", seg=20)
        k.lathe([(r * 1.02, h * 0.18), (r * 1.02, h * 0.46)], color=label, layer="plaster", seg=20)
        k.ball(r * 0.44, 0, h, 0, "#d9b36b", seg=12)


def icecubes(k, s, **kw):
    with k.at(**kw):
        for x, y, z, a, q in ((-0.55, 0, 0, 0.2, 1), (0.6, 0, 0.1, -0.3, 0.92), (0.0, 0.95, 0.05, 0.5, 0.85)):
            k.box(s * q, s * q, s * q, x * s, y * s, z * s, "#bfe9f7", "glass", s * 0.12, yaw=a, glow=0)


def cone(k, h, **kw):
    with k.at(**kw):
        k.lathe([(0.02, 0), (h * 0.24, h * 0.6)], color="#e2a95c", layer="wood", seg=18)
        k.lathe([(h * 0.24, h * 0.58), (h * 0.27, h * 0.6), (h * 0.27, h * 0.65), (h * 0.2, h * 0.67)], color="#c98a45", seg=18)
        k.ball(h * 0.24, 0, h * 0.74, 0, "#ffd9e2", seg=16)
        k.ball(h * 0.2, 0.02, h * 0.95, 0.02, "#fff3cf", seg=16)
        k.ball(h * 0.06, 0.02, h * 1.17, 0.02, "#e8392b", seg=10)


def trade(k, name, accent):
    """The firm's trade, about 4 to 6 m tall, standing at the origin."""
    n = name.lower()
    if "matite" in n:
        for i, (c, t) in enumerate(zip(("#e8392b", YELLOW, "#24a866", "#2f6fdc", "#8e5bd6"), (0.24, 0.1, 0, -0.1, -0.24))):
            pencil(k, 7.5 - abs(i - 2) * 0.7, 0.55, c, x=(i - 2) * 1.35, roll=t)
    elif "gomm" in n or "ruote" in n or "gommista" in n:
        tyre(k, 2.4, 1.3, y=2.4)
        for s in (-1, 1):  # it is pleased to see you
            k.ball(0.42, s * 0.78, 3.5, 0.72, WHITE, seg=14)
            k.ball(0.19, s * 0.74, 3.46, 1.08, INK, seg=10)
        a = np.linspace(math.pi * 1.12, math.pi * 1.88, 12)
        k.tube(np.c_[1.75 * np.cos(a), 2.5 + 1.75 * np.sin(a), np.full(12, 0.7)], 0.1, WHITE)
    elif "bullon" in n or "ferramenta" in n or "trafil" in n or "martelli" in n:
        bolt(k, 1.7, 5.4, accent)
    elif "ingranaggi" in n or "cuscinetti" in n or "officin" in n or "valvol" in n:
        cog(k, 2.3, 0.9, 11, accent, y=2.55)
        cog(k, 1.3, 0.8, 7, YELLOW, x=3.1, y=1.6, roll=0.2)
    elif "moll" in n:
        spring(k, 1.4, 5.2, 6, 0.24, accent)
    elif "saldature" in n or "elettrauto" in n:
        flash(k, 5.2, YELLOW)
    elif "vernici" in n or "carrozzeria" in n:
        bucket(k, 1.7, 3.4, accent)
    elif "frigor" in n:
        icecubes(k, 2.3)
    elif "lambrusco" in n or "bar" in n:
        if "bar" in n:
            cone(k, 3.2)
        else:
            bottle(k, 7.2, "#5c2a45", CREAM)
    elif "imballaggi" in n or "cartiera" in n:
        for x, y, z, s, a in ((-1, 0, 0, 2.2, 0.15), (1.4, 0, 0.2, 1.8, -0.25), (-0.4, 2.2, 0, 1.6, 0.5)):
            k.box(s, s * 0.9, s, x, y, z, "#d0a06a", "plaster", 0.05, yaw=a)
            k.box(s * 1.01, s * 0.905, 0.22, x, y, z, "#ecd9a8", "paint", 0.02, yaw=a)
    elif "tubi" in n:
        k.tube([(-2.4, 0, 0), (-2.4, 1.8, 0), (-2.1, 2.7, 0), (-1.2, 3.1, 0), (0.6, 3.1, 0), (1.5, 3.4, 0), (1.8, 4.2, 0), (1.8, 5.2, 0)], 0.55, accent, sides=16)
        for x, y in ((-2.4, 0.9), (1.8, 4.9)):
            k.cyl(0.75, 0.35, x, y, 0, shade(accent, 0.8), seg=16)
    elif "zampone" in n or "leghe" in n or "lamiere" in n or "lattoneria" in n:
        for i, (x, y) in enumerate(((-1.4, 0), (0, 0), (1.4, 0), (-0.7, 0.95), (0.7, 0.95), (0, 1.9))):  # ingots
            k.box(1.3, 0.85, 3.2, x, y, 0, "#e9c04c" if i % 2 else "#f2d06b", "paint", 0.12)
    else:
        k.cyl(1.5, 3.2, 0, 1.4, 0, accent, "sheet", seg=22)
        k.lathe([(1.75, 0), (0, 1.0)], 0, 4.55, 0, WHITE, seg=22)
        for a in range(4):
            c, s = math.cos(a * 1.571 + 0.78), math.sin(a * 1.571 + 0.78)
            k.box(0.2, 1.5, 0.2, 1.1 * c, 0, 1.1 * s, DARK)


# ---------------------------------------------------------------- one building

def front(b):
    """The stretch of the front wall that an office wing leaves free."""
    w, a = b["w"], b.get("annex")
    if not a:
        return -w / 2 + 0.6, w / 2 - 0.6
    return (-w / 2 + 0.6, a["x"] - a["w"] / 2 - 0.4) if a["x"] > 0 else (a["x"] + a["w"] / 2 + 0.4, w / 2 - 0.6)


def door_places(b):
    f0, f1 = front(b)
    if b["size"] == "small":
        return [float(np.clip(b.get("drive", 0), f0 + 2.15, f1 - 2.15))]
    n = max(1, min(5, int((f1 - f0) / 9.6)))
    return [f0 + (i + 0.5) * (f1 - f0) / n for i in range(n)]

def building(k, b, palettes, letters):
    rnd = random.Random(b["seed"])
    w, d, h, big = b["w"], b["d"], b["h"], b["size"] != "small"
    colors, accent = list(palettes[b["pal"]]), b["accent"]
    trim = WHITE if rnd.random() < 0.6 else mix(accent, "#ffffff", 0.25)
    office = b.get("office")
    layer = "plaster" if office else "sheet"
    if office:
        colors = [rnd.choice([CREAM, "#f1d9c0", "#e6dcc8", "#f3e4bd"]), WHITE]
        b = dict(b, stripes=False)
    prof, along_x = section(b)
    front_top = h + (max(y for _, y in prof) if b["kind"] == "mono" else 0)
    with k.at(b["x"], 0, b["z"], b["yaw"]):
        walls(k, b, colors, rnd, layer)
        roof(k, b, rnd.choice(ROOFS), trim, rnd)
        # Concrete foot and corner posts.
        for x, z, bw, bd in ((0, d / 2, w + 0.2, 0.16), (0, -d / 2, w + 0.2, 0.16), (w / 2, 0, 0.16, d), (-w / 2, 0, 0.16, d)):
            k.box(bw, 0.62, bd, x, -0.1, z, "#c4c0b6", "concrete", 0.04, div=5)
        for sx in (-1, 1):
            for sz in (-1, 1):
                top = h + (0.9 if b["kind"] == "flat" else 0) + (front_top - h if sz > 0 else 0)
                k.box(0.3, top, 0.3, sx * w / 2, 0, sz * d / 2, trim, r=0.06, div=3)

        annex = b.get("annex")
        f0, f1 = front(b)

        with k.at(0, 0, d / 2):  # the front
            dw, dh = (4.6, min(4.8, h - 1.9)) if big else (3.1, min(3.1, h - 1.3))
            span = f1 - f0
            at = door_places(b)
            dcol = accent if rnd.random() < 0.5 else mix(colors[1], accent, 0.35)
            for x in at:
                door(k, x, dw, dh, dcol, trim if trim != WHITE else shade(accent, 0.95), rnd)
            named, y0 = b.get("name"), dh + 1.75
            room = front_top - y0 - 0.35
            if named:
                sh = float(np.clip(room, 0.95, 2.1 if big else 1.15))
                sw = min(span * 0.92, max(4.2 if not big else 7, len(named) * sh * 0.62))
                sx = (f0 + f1) / 2 if big else 0
                board(k, letters, named, sx, front_top - sh - 0.4, sw, sh, accent, rnd)
            # Windows where there is wall left.
            if big:
                edges = [f0] + [v for x in at for v in (x - dw / 2 - 1.1, x + dw / 2 + 1.1)] + [f1]
                for a, c in zip(edges[::2], edges[1::2]):
                    if c - a > 2.4:
                        for j in range(int((c - a) / 2.3)):
                            window(k, a + (j + 0.5) * (c - a) / int((c - a) / 2.3), 1.5, 1.6, 1.5, rnd, trim)
            else:
                for s in (-1, 1):
                    x = at[0] + s * (dw / 2 + 2.3)
                    if f0 + 0.9 < x < f1 - 0.9:
                        if s == 1:
                            small_door(k, x, mix(accent, "#ffffff", 0.15), rnd)
                        else:
                            window(k, x, 1.2, 1.4, 1.2, rnd, trim, chance=0.6)
                            if rnd.random() < 0.6:  # geraniums
                                k.box(1.3, 0.24, 0.3, x, 0.86, 0.26, "#c8693f", "plaster", 0.05)
                                for j in range(6):
                                    k.ball(0.15, x - 0.5 + j * 0.2, 1.18 + rnd.uniform(-0.03, 0.05), 0.28, rnd.choice(["#e8392b", "#ff7f9a", "#5da344", "#5da344"]), seg=7, rings=4)
            if named == "Bar Sport":
                awning(k, 0, 3.55, w * 0.8, 2.2, "#e8392b", WHITE)

        if annex:  # offices: two storeys of plaster with long windows
            with k.at(annex["x"], 0, d / 2 + annex["d"] / 2):
                aw, ad, ah = annex["w"], annex["d"], annex["h"]
                paint = rnd.choice([CREAM, WHITE, mix(accent, "#ffffff", 0.72)])
                k.box(aw, ah, ad, 0, 0, 0, paint, "plaster", 0.12, div=2.6)
                k.box(aw + 0.5, 0.36, ad + 0.5, 0, ah - 0.05, 0, accent, r=0.1, div=5)
                k.box(aw + 0.14, 0.5, ad + 0.14, 0, -0.05, 0, "#bdb8ae", "concrete", 0.05, div=5)
                with k.at(0, 0, ad / 2):
                    m = max(2, int((aw - 1) / 2.4))
                    for i in range(m):
                        x = -aw / 2 + 0.6 + (i + 0.5) * (aw - 1.2) / m
                        if ah > 5:
                            window(k, x, ah - 2.1, (aw - 1.2) / m - 0.35, 1.35, rnd, WHITE, 2, 0.5)
                        if i == m // 2:
                            k.quad((x - 0.95, 0.1, 0.06), (x + 0.95, 0.1, 0.06), (x + 0.95, 2.45, 0.06), (x - 0.95, 2.45, 0.06), GLASS, "glass", WARM)
                            k.ring(2.2, 2.6, 0.15, 0.16, x, 0, 0, accent)
                            k.box(0.1, 2.4, 0.12, x, 0.05, 0.08, accent, r=0.03)
                            k.box(3.1, 0.2, 1.7, x, 2.78, 0.8, accent, r=0.07)
                            k.box(2.8, 0.14, 1.5, x, 0, 0.8, "#c9c5ba", "concrete", 0.04)
                        else:
                            window(k, x, 1.0, (aw - 1.2) / m - 0.35, 1.45, rnd, WHITE, 2, 0.5)
                for s in (-1, 1):
                    with k.at(s * aw / 2, 0, 0, s * math.pi / 2):
                        window(k, 0, ah - 2.1, 2.2, 1.3, rnd)
                aircon(k, aw / 2 - 1.5, ah + 0.3, -1)

        # The long sides and the back: high windows, a door, pipes, fans.
        for x, z, yaw, span, name in ((w / 2, 0, math.pi / 2, d, "r"), (-w / 2, 0, -math.pi / 2, d, "l"), (0, -d / 2, math.pi, w, "b")):
            if "silos" in b and ((b["silos"]["side"] > 0) == (name == "r")) and name != "b":
                continue
            with k.at(x, 0, z, yaw):
                step = 4.4 if big else 3.4
                m = int((span - 2) / step)
                wy, wh = (h * 0.56, min(1.5, h * 0.24)) if big else (h * 0.42, 1.1)
                for i in range(m):
                    u = -span / 2 + 1 + (i + 0.5) * (span - 2) / m
                    if office:
                        window(k, u, 1.2, 1.9, 1.6, rnd, chance=0.4)
                        if h > 6.5:
                            window(k, u, 4.6, 1.9, 1.6, rnd, chance=0.4)
                    elif rnd.random() < 0.8:
                        window(k, u, wy, 2.6 if big else 1.4, wh, rnd, trim, 3 if big else 2)
                if span > 9:
                    small_door(k, -span / 2 + 2.6, mix(accent, "#ffffff", 0.2), rnd)
                    aircon(k, span / 2 - 2.2, 2.6)
                    if rnd.random() < 0.5:
                        u = span / 2 - 3.8
                        k.tube([(u, 0.4, 0.22), (u, h - 0.6, 0.22), (u, h - 0.2, 0.5), (u, h + 1.6, 0.5)], 0.17, STEEL, "roof", 10)
                        k.lathe([(0.34, 0), (0.02, 0.22)], u, h + 1.72, 0.5, STEEL, seg=12)

        if "chimney" in b:
            c = b["chimney"]
            n = 7
            prof_ = [(c["r"] * (1 - 0.32 * i / n), c["h"] * i / n) for i in range(n + 1)]
            with k.at(c["x"], 0, c["z"]):
                k.lathe(prof_ + [(prof_[-1][0] - 0.2, c["h"])], color=WHITE, seg=22, bands=["#e4573f" if i % 2 else WHITE for i in range(n)] + [DARK])
                k.box(c["r"] * 2.7, 0.7, c["r"] * 2.7, 0, 0, 0, "#c4c0b6", "concrete", 0.08)
                for y in (c["h"] * 0.55, c["h"] * 0.985):
                    k.lathe([(c["r"] * 0.9, 0), (c["r"] * 0.98, 0.05), (c["r"] * 0.98, 0.2), (c["r"] * 0.7, 0.25)], 0, y, 0, STEEL, seg=22)
                k.ball(0.17, 0, c["h"] + 0.3, prof_[-1][0], "#ff4a3a", seg=8, rings=5, glow=LAMP)
        if "silos" in b:
            s = b["silos"]
            for i in range(s["n"]):
                with k.at(s["side"] * (w / 2 + s["r"] + 0.6), 0, s["z"] + i * (2 * s["r"] + 0.5)):
                    r, sh = s["r"], s["h"]
                    k.lathe([(0.5, 1.6), (r, 3.2), (r, sh * 0.42), (r, sh * 0.62), (r, sh), (0.5, sh + 1.1), (0.0, sh + 1.15)], color=WHITE, layer="shutter", seg=24, bands=["#e9e5da", WHITE, accent, WHITE, "#dcd8cc", "#dcd8cc"])
                    for a in range(4):
                        ca, sa = math.cos(a * math.pi / 2 + 0.785) * r * 0.86, math.sin(a * math.pi / 2 + 0.785) * r * 0.86
                        k.box(0.26, 3.5, 0.26, ca, 0, sa, DARK, r=0.04)
                    k.box(r * 2, 0.24, r * 2, 0, 0, 0, "#c4c0b6", "concrete", 0.05)
                    for e in (-0.22, 0.22):
                        k.tube([(e, 1, r + 0.12), (e, sh + 0.2, r + 0.12)], 0.03, YELLOW, sides=5)
                    for y in np.arange(1.4, sh, 0.5):
                        k.box(0.44, 0.04, 0.04, 0, y, r + 0.12, YELLOW, r=0.01)
        # Machines on flat roofs.
        if b["kind"] == "flat":
            for _ in range(2 + int(w * d / 900)):
                x, z = rnd.uniform(-w / 2 + 3, w / 2 - 3), rnd.uniform(-d / 2 + 3, d / 2 - 3)
                k.box(2.6, 1.3, 2.0, x, h + 0.2, z, "#e6e8e4", r=0.12)
                k.cyl(0.75, 0.22, x, h + 1.5, z, DARK, seg=18)
                if rnd.random() < 0.4:
                    k.tube([(x + 1.2, h + 0.8, z), (x + 3, h + 0.8, z), (x + 3.4, h + 0.4, z)], 0.3, STEEL, "roof", 10)
        if b.get("name") and (big or b["name"] in ("Bar Sport", "Gommista", "Elettrauto", "Carrozzeria", "Ferramenta")):
            # Over the front, on a small platform so that it stands level on any roof.
            zf = d / 2 - 3.2
            u = 0 if along_x else zf
            y = h + np.interp(u, [p[0] for p in prof], [p[1] for p in prof]) if b["kind"] != "flat" else h + 0.2
            low = h + (0 if b["kind"] != "flat" else 0.2)
            x = 0.0 if along_x and b["kind"] in ("gable", "barrel", "flat", "saw") else (f0 + f1) / 2 * 0.6
            if along_x and b["kind"] in ("twin", "saw"):
                y = h + 3.6
            k.box(5.2 if big else 2.6, 0.24, 2.6, x, y + 0.35, zf, DARK, r=0.05)
            for sx in (-1, 1):
                for sz in (-1, 1):
                    k.box(0.2, y + 0.4 - low + 0.6, 0.2, x + sx * (2.2 if big else 1.0), low - 0.6, zf + sz * 1.0, DARK, r=0.03)
            with k.at(x, y + 0.58, zf):
                scale = 1.0 if big else 0.62
                t = mesh.Kit()
                trade(t, b["name"], accent)
                if (a := t.arrays()) is not None:
                    pos, nor, col, uv, lay, glow, tris = a
                    k.parts.append(None)  # placeholder keeps the order obvious
                    k.parts.pop()
                    r, o = k.stack[-1]
                    k.parts.append((pos * scale @ r.T + o, nor @ r.T, col, uv * scale, lay, glow, tris + k.count))
                    k.count += len(pos)
