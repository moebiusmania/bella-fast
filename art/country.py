"""What stands beyond the fence: farmhouses, a village church, houses, water towers, crops, the motorway. And the bridge."""
import math
import random

import numpy as np

import zona as Z
from mesh import mix, shade
from town import CREAM, DARK, GLASS, INK, LAMP, STEEL, WARM, WHITE, YELLOW, lit, trade

TILE, BRICK = "#cf7347", "#c0694c"
SHUTTER = ["#3f8f6a", "#5b8fb0", "#a8523c", "#7a9a4a"]


def gable(k, w, d, h, color, layer, x=0.0, z=0.0, rise=0.24, over=0.5, tile=TILE, div=2.6):
    """House body with a tiled roof whose ridge runs along x."""
    r = d * rise
    with k.at(x, 0, z):
        k.box(w, h, d, 0, 0, 0, color, layer, 0.06, div=div)
        for s in (-1, 1):
            k.add([(s * w / 2, h, -d / 2), (s * w / 2, h, d / 2), (s * w / 2, h + r, 0)], [[s, 0, 0]] * 3, [(-d / 2, h), (d / 2, h), (0, h + r)], [(0, 1, 2)], color, layer)
            a = math.atan2(r, d / 2)
            ln = math.hypot(r, d / 2) + over
            with k.at(0, h + r + 0.03, 0, 0 if s > 0 else math.pi):
                with k.at(pitch=a):
                    k.box(w + 2 * over, 0.18, ln, 0, 0, ln / 2, mix(tile, "#ffffff", 0.04 + 0.05 * s), "tiles", 0.05, div=4)
        k.lathe([(0.16, 0), (0.16, w + 2 * over)], -(w / 2 + over), h + r + 0.16, 0, shade(tile, 0.92), "tiles", 8, roll=-math.pi / 2)


def shuttered(k, x, y, rnd, color, w=0.95, h=1.35, open_=True):
    k.quad((x - w / 2, y, 0.03), (x + w / 2, y, 0.03), (x + w / 2, y + h, 0.03), (x - w / 2, y + h, 0.03), GLASS, "glass", lit(rnd, 0.5))
    k.ring(w + 0.16, h + 0.16, 0.1, 0.07, x, y - 0.08, 0, WHITE)
    for s in (-1, 1):
        k.box(w * 0.52, h, 0.06, x + s * (w * 0.5 + w * 0.3), y, 0.05, color, "shutter", 0.015)
    k.box(w + 0.35, 0.09, 0.24, x, y - 0.14, 0.09, "#d8d2c4", "concrete", 0.03)


def cascina(k, rnd):
    """Lombard farm: the house, a brick barn with arches, a round silo, all round a yard."""
    sh = rnd.choice(SHUTTER)
    gable(k, 22, 9, 6.8, rnd.choice(["#f0c987", "#eab39a", "#f3dfb4"]), "plaster", 0, -9)
    with k.at(0, 0, -4.5):
        for i in range(7):
            for y in (1.0, 4.2):
                if i == 3 and y < 2:
                    k.box(1.3, 2.4, 0.12, 0, 0, 0.04, sh, "wood", 0.03)
                    k.ring(1.6, 2.6, 0.15, 0.12, 0, 0, 0, WHITE)
                else:
                    shuttered(k, -9 + i * 3, y, rnd, sh)
    for x in (-6, 5):
        k.box(0.9, 1.9, 0.9, x, 7.6, -10.5, BRICK, "brick", 0.04)
        k.box(1.1, 0.2, 1.1, x, 9.5, -10.5, TILE, "tiles", 0.05)
    with k.at(-15.5, 0, 3, math.pi / 2):  # barn, open below behind brick arches
        gable(k, 20, 8, 7.2, BRICK, "brick", 0, 0)
        with k.at(0, 0, 4):
            for i in range(4):
                x = -7.5 + i * 5
                a = np.linspace(0, math.pi, 13)
                pts = np.r_[[(1.7, 0.0)], np.c_[1.7 * np.cos(a), 2.6 + 1.7 * np.sin(a)], [(-1.7, 0.0)]]
                k.add(np.c_[pts[:, 0] + x, pts[:, 1], np.full(len(pts), 0.03)], np.tile([0, 0, 1.0], (len(pts), 1)), pts, [(0, j, j + 1) for j in range(1, len(pts) - 1)], "#4b3a38", "brick")
                q = np.c_[pts[:, 0] * 1.06 + x, pts[:, 1], np.full(len(pts), 0.06)]
                k.tube(q, 0.13, mix(BRICK, "#ffffff", 0.35), "brick", 5)
                k.lathe([(0, 0), (0.42, 0)], x, 5.6, 0.04, "#4b3a38", "brick", 14, pitch=math.pi / 2)
    k.lathe([(2.1, 0), (2.1, 9), (1.4, 10.1), (0, 10.5)], 12, 0, 3, "#cfd6d8", "shutter", 20)
    for i in range(5):
        with k.at(6 + (i % 3) * 1.5, 0.75 + (i // 3) * 1.3, 8, math.pi / 2, pitch=math.pi / 2):
            k.lathe([(0, 0), (0.75, 0), (0.75, 1.3), (0, 1.3)], color="#e3bd5b", layer="crop", seg=16)
    for x, z, w, d in ((14.5, -9, 6, 0.35), (17.5, 2, 0.35, 22), (4, 13, 27, 0.35)):
        k.box(w, 1.5, d, x, 0, z, BRICK, "brick", 0.05, div=4)


def church(k, rnd):
    gable(k, 24, 12, 11, CREAM, "plaster", 0, 0, rise=0.3)
    gable(k, 22, 20, 6, mix(CREAM, "#e8b48f", 0.4), "plaster", 1, 0, rise=0.12)
    with k.at(12.02, 0, 0, math.pi / 2):  # the front
        k.box(13.4, 11.4, 0.6, 0, 0, 0.1, "#f3dcbc", "plaster", 0.08, div=3)
        k.add([(-7, 11.4, 0.4), (7, 11.4, 0.4), (0, 15.6, 0.4)], [[0, 0, 1]] * 3, [(-7, 0), (7, 0), (0, 4)], [(0, 1, 2)], "#f3dcbc", "plaster")
        for s in (-1, 1):
            k.box(0.7, 11.4, 0.4, s * 6.2, 0, 0.5, WHITE, "plaster", 0.06, div=3)
            k.box(0.7, 11.4, 0.4, s * 2.8, 0, 0.5, WHITE, "plaster", 0.06, div=3)
            k.box(8.4, 0.4, 0.8, s * 3.55, 13.35, 0.45, WHITE, "plaster", 0.06, roll=-s * 0.54)
        k.box(14.2, 0.5, 0.9, 0, 11.2, 0.4, WHITE, "plaster", 0.08)
        k.box(2.4, 4.2, 0.2, 0, 0, 0.4, "#8a5a3c", "wood", 0.04)
        k.ring(3.1, 4.7, 0.36, 0.35, 0, 0, 0.35, WHITE)
        with k.at(0, 8.2, 0.42):
            k.lathe([(0, 0), (1.35, 0)], color=GLASS, layer="glass", seg=24, pitch=math.pi / 2, glow=WARM)
            a = np.linspace(0, 2 * math.pi, 25)[:-1]
            k.tube(np.c_[1.45 * np.cos(a), 1.45 * np.sin(a), 0 * a], 0.16, WHITE, closed=True)
    with k.at(-8, 0, -9.5):  # campanile
        k.box(5, 26, 5, 0, 0, 0, BRICK, "brick", 0.08, div=3.2)
        for y in (9, 17.5, 25.6):
            k.box(5.5, 0.5, 5.5, 0, y, 0, "#eadcc4", "plaster", 0.08)
        for i in range(4):
            with k.at(0, 0, 0, i * math.pi / 2):
                for s in (-1, 1):
                    k.quad((s * 1.05 - 0.7, 19.4, 2.53), (s * 1.05 + 0.7, 19.4, 2.53), (s * 1.05 + 0.7, 23.6, 2.53), (s * 1.05 - 0.7, 23.6, 2.53), "#3a2d33", "plaster")
                    k.ring(1.7, 4.6, 0.18, 0.12, s * 1.05, 19.2, 2.5, "#eadcc4")
                with k.at(0, 13.6, 2.52):
                    k.lathe([(0, 0.02), (1.25, 0.02), (1.35, 0)], color=WHITE, seg=24, pitch=math.pi / 2, glow=WARM)
                    k.box(0.12, 0.95, 0.04, 0, 0, 0.05, INK, r=0.01)
                    k.box(0.1, 0.7, 0.04, 0.25, -0.15, 0.05, INK, r=0.01, roll=-1.9)
        k.lathe([(3.4, 0), (0.12, 7.5), (0, 7.6)], 0, 26, 0, TILE, "tiles", 4, yaw=math.pi / 4, soft=0)
        k.box(0.16, 1.9, 0.16, 0, 33.4, 0, INK, r=0.03)
        k.box(1.1, 0.16, 0.16, 0, 34.5, 0, INK, r=0.03)


def houses(k, rnd):
    x = -24
    for i in range(4):
        w, d, h = rnd.uniform(9, 12), rnd.uniform(8, 9.5), rnd.choice([6.2, 6.6, 3.8])
        z, sh = rnd.uniform(-3, 3), rnd.choice(SHUTTER)
        c = rnd.choice(["#f2b8a0", "#f3d58c", "#f6ead2", "#e9a07c", "#cfdcc0"])
        gable(k, w, d, h, c, "plaster", x, z)
        for face in (0, math.pi):
            with k.at(x, 0, z, face):
                with k.at(0, 0, d / 2):
                    for j in range(3):
                        for y in (0.95, 4.0) if h > 5 else (0.95,):
                            if j == 1 and y < 2 and face == 0:
                                k.box(1.05, 2.15, 0.1, 0, 0, 0.04, sh, "wood", 0.03)
                                k.box(2.0, 0.12, 1.1, 0, 2.6, 0.5, TILE, "tiles", 0.04, pitch=0.25)
                            else:
                                shuttered(k, (j - 1) * w * 0.3, y, rnd, sh)
        k.box(0.8, 1.6, 0.8, x + w * 0.25, h + d * 0.12, z - 1, BRICK, "brick", 0.04)
        k.box(w + 4, 0.8, 0.25, x, 0, z + d / 2 + 5, "#e6ddca", "plaster", 0.05, div=4)
        x += w + 5


def watertower(k, rnd):
    k.lathe([(3.2, 0), (1.7, 5), (1.5, 19), (2.2, 22), (7.2, 27), (7.5, 27.4), (7.5, 30.6), (7.2, 31), (4, 32.4), (0, 32.8)], seg=28, layer="concrete", soft=0.7,
            bands=["#d6d2c8"] * 5 + ["#e4573f", "#d6d2c8", "#d6d2c8", "#d6d2c8"])
    k.ball(0.25, 0, 33.2, 0, "#ff4a3a", glow=LAMP, seg=8, rings=5)


def field(k, x, z, yaw, hw, hd, seed):
    rnd = random.Random(seed)
    kind = rnd.choice(["wheat", "wheat", "maize", "sun"])
    c, h = {"wheat": ("#ecc65c", 0.85), "maize": ("#7fae48", 1.7), "sun": ("#8dae45", 1.25)}[kind]
    with k.at(x, 0, z, yaw):
        k.box(2 * hw, h, 2 * hd, 0, 0, 0, c, "crop", 0.25, div=7, skip="b")
        if kind == "sun":
            n = 260
            for _ in range(n):  # faces all turned the same way
                k.ball(0.42, rnd.uniform(-hw + 1, hw - 1), h + 0.15, rnd.uniform(-hd + 1, hd - 1), "#ffc928", "crop", 6, 4, 0.4)


def viaduct(k, letters):
    p, h, y = Z.VIADUCT, Z.VIADUCT_HALF, Z.VIADUCT_Y
    for i, (a, b) in enumerate(zip(p[:-1], p[1:])):
        d = b - a
        ln, m = float(np.hypot(*d)), (a + b) / 2
        with k.at(m[0], 0, m[1], math.atan2(d[0], d[1])):  # local z runs along the road
            k.box(2 * h, 0.6, ln + 0.4, 0, y - 0.6, 0, "#cfcabd", "concrete", 0.05, div=8)
            k.box(2 * h * 0.62, 1.1, ln + 0.4, 0, y - 1.6, 0, "#bdb8ab", "concrete", 0.1, div=8)
            k.box(2 * h - 1.2, 0.05, ln + 0.4, 0, y, 0, "#5d606a", "concrete", 0.01, div=8)
            for s in (-1, 1):
                k.box(0.4, 0.95, ln + 0.05, s * (h - 0.2), y, 0, "#dcd7ca", "concrete", 0.08, div=8)
                k.box(0.22, 0.12, ln, s * (h - 0.2), y + 1.1, 0, STEEL, "roof", 0.04)
            k.box(0.5, 0.8, ln, 0, y, 0, "#dcd7ca", "concrete", 0.1, div=8)
            for s in (-1, 1):
                k.lathe([(1.0, 0), (0.9, y - 2.0), (1.5, y - 1.3)], s * 4.2, 0, -ln / 2, "#c8c3b6", "concrete", 14)
            k.box(12.5, 0.9, 1.6, 0, y - 2.2, -ln / 2, "#c8c3b6", "concrete", 0.12)
            if i % 9 == 4:
                for s, face, t1, t2 in ((1, 0, "A7", "GENOVA"), (-1, math.pi, "A7", "MILANO")):
                    with k.at(s * 5.6, y, 0, face):
                        for e in (-1, 1):
                            k.box(0.2, 7.6, 0.2, e * 3.2, 0, 0, STEEL, r=0.04)
                        k.box(8, 2.9, 0.2, 0, 5.4, 0.1, "#1d8a4f", r=0.12)
                        k.ring(7.8, 2.7, 0.1, 0.03, 0, 5.5, 0.2, WHITE)
                        k.box(1.9, 0.9, 0.06, -2.5, 7.05, 0.2, "#157a43", r=0.06)
                        letters(k, t1, -2.5, 7.5, 0.24, 1.3, 0.55, WHITE, depth=0.03)
                        letters(k, t2, 0.4, 6.35, 0.2, 5.6, 0.95, WHITE, depth=0.03)


def bridge(k, x, z, yaw, hw, hd):
    """The culvert: stone walls holding the road up where the stream passes below, and parapets."""
    with k.at(x, 0, z, yaw):
        for s in (-1, 1):
            k.box(0.7, 2.6, 2 * hd - 2, s * (hw - 0.05), -2.6, 0, "#cdbfa6", "brick", 0.05, div=2.6)
            k.box(0.6, 0.85, 2 * hd - 3, s * (hw - 0.35), 0, 0, "#e0d3bb", "plaster", 0.08, div=2.6)
            k.box(0.85, 0.16, 2 * hd - 2.7, s * (hw - 0.35), 0.82, 0, "#efe7d6", "concrete", 0.05, div=2.6)
            for e in (-1, 1):
                k.box(0.95, 1.25, 0.95, s * (hw - 0.35), 0, e * (hd - 1.5), "#e0d3bb", "plaster", 0.08)
                k.ball(0.36, s * (hw - 0.35), 1.55, e * (hd - 1.5), "#efe7d6", "concrete", 12, 8)
            with k.at(s * (hw + 0.31), 0, 0, s * math.pi / 2):  # the arch
                a = np.linspace(0, math.pi, 15)
                pts = np.r_[[(4.2, -2.6)], np.c_[4.2 * np.cos(a), -1.75 + 1.35 * np.sin(a)], [(-4.2, -2.6)]]
                k.add(np.c_[pts, np.full(len(pts), 0.02)], np.tile([0, 0, 1.0], (len(pts), 1)), pts, [(0, j, j + 1) for j in range(1, len(pts) - 1)], "#23303a", "plaster")
                k.tube(np.c_[pts * [1.03, 1], np.full(len(pts), 0.04)], 0.2, "#efe7d6", "concrete", 6)


BOARDS = [
    ("Benvenuti!", "Zona industriale", "#2f6fdc", None, WHITE),
    ("Gelato!", "a 300 metri", "#ff8fa8", "Bar Sport", WHITE),
    ("Sagra del", "Cotechino", "#ffc42e", None, "#c8281c"),
    ("Pneumatici", "sempre felici", "#24a866", "Gomme", WHITE),
    ("Lambrusco", "frizzante, come te", "#8e3a6a", "Lambrusco", "#ffe9b0"),
    ("Molle", "che morale!", "#ff7b25", "Molle", WHITE),
    ("Nebbia?", "Noi ci siamo.", "#9db4c4", None, WHITE),
    ("Matite", "ben temperate", "#ffc42e", "Matite", INK),
    ("Vernici", "colora la vita", "#e8392b", "Vernici", WHITE),
    ("Bella Fast!", "piano, piano", "#2fa8a0", None, YELLOW),
]


def billboard(k, letters, i, x, z, yaw):
    big, small, paint, thing, ink = BOARDS[i % len(BOARDS)]
    with k.at(x, 0, z, yaw):
        for s in (-1, 1):
            k.box(0.3, 3.0, 0.3, s * 2.6, 0, -0.15, DARK, r=0.05)
            k.box(0.6, 0.3, 0.7, s * 2.6, 0, -0.15, "#c4c0b6", "concrete", 0.05)
            k.tube([(s * 2.6, 0.2, -1.6), (s * 2.6, 4.6, -0.25)], 0.07, DARK, sides=6)
        k.box(8.2, 4.1, 0.3, 0, 2.6, 0, WHITE, r=0.12, div=2.5)
        k.box(7.7, 3.6, 0.06, 0, 2.85, 0.15, paint, r=0.03, div=2.5)
        side = 1.6 if thing else 0
        letters(k, big, -side / 1.6, 5.2, 0.2, 7.0 - side, 1.35, ink, font=i % 4, depth=0.12)
        letters(k, small, -side / 1.6, 3.65, 0.2, 6.4 - side, 0.75, WHITE if ink != WHITE else shade(paint, 0.55), font=0, depth=0.08)
        k.box(8.4, 0.12, 0.9, 0, 2.5, 0.5, DARK, r=0.03)
        for j in range(3):
            k.box(0.34, 0.16, 0.24, -2.6 + j * 2.6, 2.62, 0.75, INK, r=0.04)
            k.box(0.26, 0.05, 0.16, -2.6 + j * 2.6, 2.77, 0.74, "#fff2d0", r=0.01, glow=LAMP)
        if thing:
            import mesh
            t = mesh.Kit()
            trade(t, thing, paint if paint != "#ffc42e" else "#e8392b")
            pos, nor, col, uv, lay, glow, tris = t.arrays()
            sc = 3.0 / max(pos[:, 1].max(), 0.1)
            r, o = k.stack[-1]
            k.parts.append(((pos * sc + [2.75, 2.75, 0.75]) @ r.T + o, nor @ r.T, col, uv * sc, lay, glow, tris + k.count))
            k.count += len(pos)


KINDS = dict(cascina=cascina, church=church, houses=houses, watertower=watertower)
