"""The workshop of the menus: "Officina Bella Fast", modelled and lit by its lamps, windows and the open door.

    blender -b --factory-startup -P art/garage.py -- 256        writes art/build/garage.npz (pack.py garage packs it)
    blender -b --factory-startup -P art/garage.py -- look out.png
The car stands at the origin with its nose to +z, on the turntable.
"""
import math
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import light  # noqa: E402
import mesh  # noqa: E402
import props  # noqa: E402
import signs  # noqa: E402
from mesh import mix, rgb, shade  # noqa: E402
from town import tyre  # noqa: E402

TEAL, CREAM, RED, YELLOW, INK, STEEL, WOOD, BLUE = "#4f9d9c", "#f3e7cc", "#e2382a", "#ffc72c", "#2b2c38", "#b4bcc2", "#c98f57", "#1a4fa3"
BULB, NEON = 255, 90
X, BACK, FRONT, H = 6.0, -4.6, 7.0, 4.3
rnd = np.random.default_rng(3)
k = mesh.Kit()


def wall(w):
    """One wall facing +z, w wide, centred: teal to the waist, cream above, a red line between."""
    k.quad((-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, 1.3, 0), (-w / 2, 1.3, 0), TEAL, "plaster", div=0.3)
    k.quad((-w / 2, 1.3, 0), (w / 2, 1.3, 0), (w / 2, H, 0), (-w / 2, H, 0), CREAM, "plaster", div=0.3)
    k.box(w, 0.1, 0.03, 0, 1.28, 0.012, RED, r=0.012, div=0.5)
    k.box(w, 0.16, 0.05, 0, 0, 0.02, shade(TEAL, 0.55), r=0.015, div=0.5)


def window(x, y, w, h):
    with k.at(x, y, 0):
        k.quad((-w / 2, 0, 0.02), (w / 2, 0, 0.02), (w / 2, h, 0.02), (-w / 2, h, 0.02), "#cfe6f5", glow=BULB)
        k.ring(w + 0.16, h + 0.16, 0.11, 0.09, 0, -0.08, 0, "#ffffff")
        n = round(w / 0.55)
        for i in range(1, n):
            k.box(0.045, h, 0.05, -w / 2 + w * i / n, 0, 0.04, "#ffffff", r=0.01)
        k.box(w, 0.045, 0.05, 0, h / 2, 0.04, "#ffffff", r=0.01)
        k.box(w + 0.3, 0.05, 0.2, 0, -0.12, 0.08, WOOD, "wood", 0.015)


def spanner(x, y, s, color=STEEL, roll=0.0):
    with k.at(x, y, 0.06, roll=roll):
        k.box(0.035 * s, 0.3 * s, 0.018, 0, 0, 0, color, r=0.008)
        for e in (0, 0.3 * s):
            a = np.linspace(-0.9, math.pi + 0.9, 12) + (math.pi if e == 0 else 0) + math.pi
            k.tube(np.c_[0.035 * s * np.cos(a), e + 0.035 * s * np.sin(a), 0 * a], 0.013 * s, color, sides=6)


def hammer(x, y):
    k.box(0.035, 0.32, 0.03, x, y, 0.06, WOOD, "wood", 0.012)
    k.box(0.16, 0.055, 0.055, x, y + 0.3, 0.06, INK, r=0.015)


def screwdriver(x, y, color):
    k.cyl(0.024, 0.12, x, y + 0.16, 0.06, color, seg=8, bevel=0.01)
    k.cyl(0.008, 0.17, x, y, 0.06, STEEL, seg=6, bevel=0.002)


def tin(x, y, z, r, h, color, band=None):
    k.cyl(r, h, x, y, z, color, seg=14, bevel=0.008)
    if band:
        k.lathe([(r + 0.002, h * 0.3), (r + 0.004, h * 0.32), (r + 0.004, h * 0.72), (r + 0.002, h * 0.74)], x, y, z, band, seg=14)


def bench(w):
    k.box(w, 0.07, 0.72, 0, 0.86, 0.38, WOOD, "wood", 0.02, div=0.4)
    for x in (-w / 2 + 0.08, w / 2 - 0.08):
        for z in (0.09, 0.66):
            k.box(0.08, 0.86, 0.08, x, 0, z, shade(TEAL, 0.6), r=0.015)
    k.box(w - 0.2, 0.04, 0.6, 0, 0.22, 0.38, shade(WOOD, 0.8), "wood", 0.015, div=0.4)
    with k.at(w * 0.36, 0.93, 0.6):  # vice
        k.box(0.16, 0.08, 0.2, 0, 0, 0, BLUE, r=0.02)
        for z in (-0.06, 0.08):
            k.box(0.2, 0.12, 0.05, 0, 0.08, z, BLUE, r=0.015)
        k.tube([(0, 0.1, 0.1), (0, 0.1, 0.22)], 0.015, STEEL, sides=6)
        k.tube([(-0.09, 0.1, 0.2), (0.09, 0.1, 0.2)], 0.009, STEEL, sides=6)
    with k.at(-w * 0.12, 0.93, 0.36, 0.15):  # tool box
        k.box(0.5, 0.2, 0.24, 0, 0, 0, RED, r=0.02)
        k.box(0.52, 0.06, 0.26, 0, 0.19, 0, shade(RED, 0.85), r=0.02)
        k.tube([(-0.12, 0.25, 0), (-0.12, 0.31, 0), (0.12, 0.31, 0), (0.12, 0.25, 0)], 0.011, INK, sides=6)
    tin(-w * 0.36, 0.93, 0.3, 0.09, 0.22, YELLOW, INK)
    tin(-w * 0.28, 0.93, 0.44, 0.07, 0.16, "#ffffff", RED)
    tin(-w * 0.42, 0.93, 0.5, 0.055, 0.13, "#69b7a4")
    for i in range(3):
        k.box(0.42, 0.24, 0.42, -w * 0.32 + i * 0.52, 0.26, 0.38, ["#cf9f68", BLUE, "#d9a86f"][i], "plaster" if i != 1 else "paint", 0.02)


def shelves(w):
    for x in (-w / 2, w / 2):
        for z in (0.06, 0.6):
            k.box(0.06, 2.35, 0.06, x, 0, z, BLUE, r=0.012, div=0.6)
    for y in (0.3, 1.0, 1.62, 2.25):
        k.box(w, 0.045, 0.62, 0, y, 0.33, shade(STEEL, 0.95), r=0.012, div=0.35)
    for i in range(4):  # tyres in a row, two decks
        for y in (0.345, 1.045):
            with k.at(-w / 2 + 0.28 + i * 0.36, y + 0.3, 0.34, math.pi / 2 + 0.05 * rnd.normal()):
                tyre(k, 0.3, 0.2, hub=None, color="#34353f")
    x = -w / 2 + 0.15
    while x < w / 2 - 0.15:
        r = 0.06 + 0.05 * rnd.random()
        tin(x + r, 1.665, 0.3 + 0.2 * rnd.random(), r, 0.14 + 0.2 * rnd.random(), str(rnd.choice([RED, YELLOW, "#69b7a4", "#ffffff", BLUE, "#f08a3c"])), str(rnd.choice([INK, "#ffffff", RED])))
        x += 2 * r + 0.03
    for i in range(2):
        k.box(0.5, 0.32, 0.45, -w / 2 + 0.4 + i * 0.7, 2.3, 0.33, "#cf9f68", "plaster", 0.02)


def chest():
    k.box(0.95, 0.16, 0.5, 0, 0.0, 0.28, INK, r=0.02)
    k.box(0.95, 0.86, 0.5, 0, 0.14, 0.28, RED, r=0.03)
    y = 0.18
    for h in (0.24, 0.17, 0.17, 0.1, 0.1):
        k.box(0.86, h - 0.02, 0.03, 0, y, 0.535, shade(RED, 1.12), r=0.01)
        k.box(0.5, 0.022, 0.03, 0, y + h - 0.055, 0.56, STEEL, r=0.008)
        y += h
    k.box(0.98, 0.04, 0.53, 0, 1.0, 0.28, INK, "rubber", 0.012)
    tin(-0.3, 1.04, 0.25, 0.07, 0.2, "#69b7a4", "#ffffff")
    spanner(0.12, 1.02, 0.9, roll=0)


def poster(x, y, w, h, ground, draw):
    with k.at(x, y, 0.01):
        k.box(w, h, 0.02, 0, 0, 0, ground, r=0.004, div=0.4)
        k.ring(w + 0.07, h + 0.07, 0.045, 0.045, 0, -0.035, 0, shade(WOOD, 0.75), "wood", 0.01)
        with k.at(0, 0, 0.012):
            draw(w, h)


def disc(x, y, r, color, z=0.0):
    a = np.linspace(0, 2 * math.pi, 29)[:-1]
    k.add(np.c_[x + r * np.cos(a), y + r * np.sin(a), np.full(28, z)], np.tile([0, 0, 1], (28, 1)), np.c_[np.cos(a), np.sin(a)], [(0, i, i + 1) for i in range(1, 27)], color)


def sunrise(w, h):
    disc(0, h * 0.52, w * 0.3, YELLOW, 0.002)
    k.quad((-w / 2 + 0.03, 0.03, 0.004), (w / 2 - 0.03, 0.03, 0.004), (w / 2 - 0.03, h * 0.42, 0.004), (-w / 2 + 0.03, h * 0.42, 0.004), "#5da05a")
    k.quad((-w * 0.2, 0.03, 0.006), (w * 0.2, 0.03, 0.006), (w * 0.015, h * 0.42, 0.006), (-w * 0.015, h * 0.42, 0.006), INK)
    signs.letters(k, "GRAN PREMIO", 0, h * 0.9, 0, w * 0.82, 0.12, "#ffffff", 0, depth=0.01)
    signs.letters(k, "DEL PO", 0, h * 0.79, 0, w * 0.6, 0.12, "#ffffff", 0, depth=0.01)


def flag(w, h):
    for i in range(4):
        for j in range(5):
            if (i + j) % 2:
                a, b = -w / 2 + w * i / 4, h * 0.3 + h * 0.62 * j / 5
                k.quad((a, b, 0.002), (a + w / 4, b, 0.002), (a + w / 4, b + h * 0.62 / 5, 0.002), (a, b + h * 0.62 / 5, 0.002), INK)
    signs.letters(k, "PAVIA 1983", 0, h * 0.15, 0, w * 0.86, 0.15, RED, 0, depth=0.01)


def bend(w, h):
    a = np.linspace(-0.3, 2.2, 20)
    for r, c, z in ((w * 0.56, "#ffffff", 0.002), (w * 0.53, "#4a505c", 0.003), (w * 0.24, "#ffffff", 0.004), (w * 0.21, "#e8b64c", 0.005)):
        disc(-w * 0.08, h * 0.4, r * 0.8, c, z)
    signs.letters(k, "CURVA!", 0, h * 0.88, 0, w * 0.8, 0.2, "#ffffff", 0, depth=0.01)


def lamp(x, z):
    k.tube([(x, H, z), (x, 3.45, z)], 0.012, INK, sides=5)
    k.lathe([(0.03, 0.34), (0.09, 0.3), (0.13, 0.2), (0.42, 0.02), (0.43, 0.0), (0.41, 0.0), (0.12, 0.17), (0, 0.2)], x, 3.12, z, RED, seg=26, soft=0.05, bands=[RED, RED, RED, RED, "#ffffff", "#ffffff", "#ffffff"])
    k.ball(0.1, x, 3.16, z, "#fff1cf", seg=14, rings=8, glow=BULB)


def build():
    # Floor: worn cream and sage tiles.
    T = 0.6
    for i in range(int(2 * X / T)):
        for j in range(int((FRONT - BACK) / T) + 1):
            a, b = -X + i * T, BACK + j * T
            c = shade(["#efe4cb", "#a9c4b6"][(i + j) % 2], 0.95 + 0.07 * rnd.random())
            k.quad((a, 0, min(b + T, FRONT)), (a + T, 0, min(b + T, FRONT)), (a + T, 0, b), (a, 0, b), c, "tiles", div=0.2)
    # Turntable with its hazard rim.
    a = np.linspace(0, 2 * math.pi, 49)
    for i in range(48):
        c = YELLOW if i % 2 else INK
        k.lathe([(2.42, 0), (2.42, 0.075), (2.38, 0.09), (2.22, 0.09)], color=c, seg=2, arc=(a[i], a[i + 1]), soft=0.05)
    for r0, r1, c in ((2.22, 1.6, "#5a606d"), (1.6, 1.52, CREAM), (1.52, 1.0, "#5a606d"), (1.0, 0.5, "#5a606d"), (0.5, 0.0, "#5a606d")):
        k.lathe([(r0, 0.09), (r1, 0.09)], color=c, layer="concrete" if c != CREAM else "paint", seg=48)

    with k.at(0, 0, BACK):
        wall(2 * X)
        window(-4.35, 2.45, 2.2, 1.1), window(4.35, 2.45, 2.2, 1.1)
        with k.at(0, 1.95, 0.0):
            k.box(4.7, 1.55, 0.1, 0, 0, 0.05, BLUE, r=0.05, div=0.4)
            k.ring(4.6, 1.45, 0.045, 0.03, 0, 0.05, 0.1, "#ffffff", bevel=0.01)
            signs.letters(k, "Officina", 0, 1.17, 0.1, 2.2, 0.27, "#ffffff", 0, depth=0.05)
            signs.letters(k, "Bella Fast!", 0, 0.58, 0.1, 4.0, 0.62, "#ff5a36", 0, NEON, depth=0.1)
        with k.at(-3.0, 1.45, 0.0):  # pegboard
            k.box(2.5, 0.82, 0.03, 0, 0, 0.02, mix(WOOD, CREAM, 0.45), "plaster", 0.008, div=0.3)
            for i in range(6):
                spanner(-1.05 + i * 0.13, 0.22 + 0.02 * i, 1.35 - i * 0.13)
            hammer(-0.18, 0.25), hammer(0.02, 0.25)
            for i, c in enumerate((RED, YELLOW, BLUE, "#69b7a4", RED)):
                screwdriver(0.24 + i * 0.09, 0.3, c)
            with k.at(0.95, 0.42, 0.06):
                a = np.linspace(0, 2 * math.pi, 25)[:-1]
                k.tube(np.c_[0.2 * np.cos(a), 0.2 * np.sin(a), 0 * a], 0.03, "#f08a3c", closed=True)
                k.tube(np.c_[0.15 * np.cos(a), 0.15 * np.sin(a), 0 * a + 0.04], 0.026, "#f08a3c", closed=True)
        with k.at(-3.0, 0, 0):
            bench(3.0)
        with k.at(3.4, 0, 0):
            shelves(2.2)
        with k.at(1.35, 0, 0):
            chest()
        with k.at(0.35, 0, 0.55):
            props.barrel(k, 0, 0, 0, BLUE, 0)
    for side in (-1, 1):
        with k.at(side * X, 0, (FRONT + BACK) / 2, -side * math.pi / 2):
            wall(FRONT - BACK)
            if side < 0:
                poster(3.7, 1.7, 1.0, 1.4, "#ef7a4a", sunrise)
                poster(2.2, 1.7, 1.0, 1.4, "#f7f0de", flag)
                poster(0.7, 1.7, 1.0, 1.4, "#3d86b8", bend)
                with k.at(4.6, 0, 0.75):
                    props.tyres(k)
                with k.at(2.2, 0, 0.45):
                    props.cartons(k)
                with k.at(0.4, 0, 0.6, 0.2):
                    props.crates(k)
            else:
                window(-3.6, 1.95, 2.6, 1.3), window(-0.2, 1.95, 2.6, 1.3)
                with k.at(-2.4, 0, 0.7):
                    props.tyres(k)
                with k.at(-4.6, 0, 0.6):
                    props.barrels(k)
                with k.at(-1.0, 0, 0.6):
                    props.cone(k)
                with k.at(-0.4, 0, 0.75, 0.4):
                    props.cone(k)
    # The open door, all daylight: what the car's nose mirrors.
    with k.at(0, 0, FRONT, math.pi):
        for x in (-4.6, 4.6):
            with k.at(x, 0, 0):
                wall(2.8)
        k.quad((-3.2, 3.5, 0), (3.2, 3.5, 0), (3.2, H, 0), (-3.2, H, 0), CREAM, "plaster", div=0.3)
        k.quad((-3.2, 0, -0.3), (3.2, 0, -0.3), (3.2, 3.5, -0.3), (-3.2, 3.5, -0.3), "#dcecf7", glow=BULB)
        k.ring(6.7, 3.75, 0.2, 0.1, 0, -0.1, 0, RED)
    # Ceiling, beams, lamps, bunting.
    k.quad((-X, H, BACK), (X, H, BACK), (X, H, FRONT), (-X, H, FRONT), "#f7efdd", "plaster", div=0.5)
    for z in (-3.0, -0.6, 1.8, 4.2):
        k.box(2 * X, 0.24, 0.16, 0, H - 0.24, z, WOOD, "wood", 0.02, div=0.5)
    for x, z in ((-2.3, 0.9), (2.3, 0.9), (0, -1.6), (0, 3.4)):
        lamp(x, z)
    for z, sag in ((-2.2, 0.26), (2.6, 0.4)):
        t = np.linspace(0, 1, 34)
        y = H - 0.28 - sag * 4 * t * (1 - t)
        x = -X + 2 * X * t
        k.tube(np.c_[x, y, np.full(34, z)], 0.008, "#ffffff", sides=5)
        for i in range(1, 32):
            c = ("#1f9e55", "#fbfaf4", RED)[i % 3]
            p = [(x[i], y[i], z), (x[i + 1], y[i + 1], z), ((x[i] + x[i + 1]) / 2, (y[i] + y[i + 1]) / 2 - 0.34, z + 0.02)]
            for s in (1, -1):
                k.add(np.array(p) + [0, 0, 0.002 * s], np.tile([0, 0, s], (3, 1)), np.zeros((3, 2)), [(0, 1, 2)], c)
    return k.arrays()


def area(name, x, y, z, yaw, w, h, power, color, down=False):
    d = bpy.data.lights.new(name, "AREA")
    d.shape, d.size, d.size_y, d.energy, d.color = "RECTANGLE", w, h, power, [float(v) for v in light.hexlin(color)]
    o = bpy.data.objects.new(name, d)
    o.location = (x, -z, y)
    o.rotation_euler = (0, 0, 0) if down else (math.pi / 2, 0, yaw + math.pi)
    bpy.context.scene.collection.objects.link(o)


args = sys.argv[sys.argv.index("--") + 1:]
light.start(64)
pos, nor, col, uv, layer, glow, tri = build()
glow = np.asarray(glow).copy()
glow[glow == props.TINT] = 0
P, N = light.flip(pos.astype(np.float32)), light.flip(nor.astype(np.float32))
room = light.mesh_from("Room", P, tri, light.lin(col / 255), None, None, N)
room.data.materials.append(light.paint("Room"))
w = light.sky(None)
bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs[1].default_value = 0.0
area("Door", 0, 1.75, FRONT - 0.1, 0, 6.2, 3.3, 420, "#dcecff")
for x in (-4.35, 4.35):
    area("Window", x, 3.0, BACK + 0.15, math.pi, 2.1, 1.0, 45, "#cfe6ff")
for z in (4.8, 1.4):
    area("Side", X - 0.15, 2.6, z, -math.pi / 2 + math.pi, 2.5, 1.2, 90, "#fff0d8")
for x, z in ((-2.3, 0.9), (2.3, 0.9), (0, -1.6), (0, 3.4)):
    area("Bulb", x, 3.08, z, 0, 0.6, 0.6, 75, "#ffd9a0", True)
area("Sign", 0, 2.55, BACK + 0.3, math.pi, 4, 0.6, 16, "#ff6a3c")
if args[0] == "look":
    c = bpy.data.objects.new("Eye", bpy.data.cameras.new("Eye"))
    from mathutils import Vector

    c.location, c.data.lens = (3.4, -5.9, 1.5), 24
    c.rotation_euler = (Vector((0, 0.5, 1.2)) - c.location).to_track_quat("-Z", "Y").to_euler()
    s = bpy.context.scene
    s.collection.objects.link(c)
    s.camera, s.render.filepath, s.cycles.samples, s.cycles.use_denoising = c, args[1], 96, True
    s.render.resolution_x, s.render.resolution_y = 1280, 720
    bpy.ops.render.render(write_still=True)
else:
    f = light.feelers(P, N, tri)
    light.bake(f, {"DIRECT", "INDIRECT"}, int(args[0]), "VERTEX_COLORS")
    v = light.read(f)
    v, hidden = light.settle(v, P, N, tri, 0.16)
    # Panels whose corners all lie under a frame: the light of the nearest corner that faces the same way.
    dark = np.flatnonzero(v.max(1) < 0.01)
    lit = np.flatnonzero(~hidden)
    for part in np.array_split(dark, max(1, len(dark) // 200)):
        d = ((pos[part, None] - pos[None, lit]) ** 2).sum(2) + 4 * (nor[part] @ nor[lit].T < 0.8)
        v[part] = v[lit[d.argmin(1)]]
    print("ART filled", len(dark))
    on = (np.hypot(pos[:, 0], pos[:, 2]) < 2.2) & (nor[:, 1] > 0.9) & (pos[:, 1] < 0.12) & (pos[:, 1] > 0.08)
    print("ART garage", len(pos), len(tri), "turntable light", v[on].mean(0).round(3), "brightest", np.percentile(v, 99.5).round(2))
    np.savez(HERE / "build/garage.npz", pos=pos, nor=nor, col=col, uv=uv, layer=layer, glow=glow, tri=tri, light=v, floor=v[on].mean(0))
