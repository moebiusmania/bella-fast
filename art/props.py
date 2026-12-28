"""The things that stand around: each function models one of them at the origin, facing +z, for the game to repeat.
Paint with glow = TINT takes the colour of each copy."""
import math

import numpy as np

import mesh
from mesh import mix, shade
from town import CREAM, DARK, GLASS, INK, LAMP, STEEL, WHITE, YELLOW, tyre

TINT = 1
RED = "#e8392b"
WOOD = "#d3a871"


def wheel(k, r, t, x, z, hub=WHITE):
    with k.at(x, r, z, math.pi / 2 if x > 0 else -math.pi / 2):
        tyre(k, r, t, hub=hub)


def container(k):
    L, W, H = 6.06, 2.44, 2.59
    for z, yaw in ((W / 2 - 0.06, 0), (-W / 2 + 0.06, math.pi)):
        with k.at(0, 0, z, yaw):
            n = 22
            for i in range(n):  # pressed ribs, real ones: they are seen from close by
                x0 = -L / 2 + 0.16 + (L - 0.32) * i / n
                w = (L - 0.32) / n
                k.box(w * 0.62, H - 0.34, 0.07, x0 + w / 2, 0.17, 0, "#ffffff", r=0.03, glow=TINT, skip="bt")
            k.quad((-L / 2 + 0.1, 0.1, -0.01), (L / 2 - 0.1, 0.1, -0.01), (L / 2 - 0.1, H - 0.1, -0.01), (-L / 2 + 0.1, H - 0.1, -0.01), "#e4e4e4", glow=TINT, div=1.4)
    k.box(L - 0.1, 0.06, W - 0.1, 0, H - 0.08, 0, "#f0f0f0", "roof", 0.02, div=1.5, glow=TINT)
    for x in (-L / 2 + 0.08, L / 2 - 0.08):
        for z in (-W / 2 + 0.08, W / 2 - 0.08):
            k.box(0.17, H, 0.17, x, 0, z, "#dcdcdc", r=0.03, glow=TINT)
    for y in (0, H - 0.16):
        for z in (-W / 2 + 0.07, W / 2 - 0.07):
            k.box(L - 0.2, 0.16, 0.15, 0, y, z, "#dcdcdc", r=0.03, glow=TINT)
        for x in (-L / 2 + 0.07, L / 2 - 0.07):
            k.box(0.15, 0.16, W - 0.2, x, y, 0, "#dcdcdc", r=0.03, glow=TINT)
    for s in (-1, 1):
        with k.at(s * (L / 2 - 0.05), 0, 0, s * math.pi / 2):
            for e in (-1, 1):
                k.box(W / 2 - 0.16, H - 0.32, 0.05, e * (W / 4 - 0.03), 0.16, 0, "#f4f4f4", r=0.03, glow=TINT, div=1.4)
                if s > 0:
                    for q in (0.3, 0.75):
                        k.tube([(e * q, 0.1, 0.06), (e * q, H - 0.1, 0.06)], 0.025, STEEL, sides=6)
                        k.box(0.26, 0.06, 0.05, e * q + 0.1, 1.05, 0.08, STEEL, r=0.015)


def cab(k, w, h, d, z, color="#ffffff"):
    """Rounded truck cab, nose at +z."""
    k.box(w, h * 0.52, d, 0, 0.55, z, color, r=0.16, glow=TINT)
    k.box(w * 0.94, h * 0.5, d * 0.86, 0, 0.5 + h * 0.48, z - d * 0.06, color, r=0.2, glow=TINT)
    f = z + d * 0.37
    k.box(w * 0.8, h * 0.32, 0.06, 0, 0.5 + h * 0.56, f + 0.01, GLASS, "glass", 0.03)
    for s in (-1, 1):
        k.box(0.05, h * 0.3, d * 0.44, s * w * 0.472, 0.5 + h * 0.56, z + 0.02, GLASS, "glass", 0.02)
        k.cyl(0.14, 0.06, s * w * 0.34, 0.95, z + d / 2 + 0.0, "#fff6df", seg=14, pitch=math.pi / 2, glow=LAMP)
        k.box(0.16, 0.34, 0.1, s * (w / 2 + 0.16), 0.55 + h * 0.6, z + d * 0.36, INK, r=0.04)
        k.box(0.22, 0.08, 0.05, s * w * 0.36, 0.72, z + d / 2, "#ff9a3c", r=0.02)
    k.box(w * 0.42, 0.26, 0.06, 0, 0.84, z + d / 2, INK, "shutter", 0.02)
    k.box(w * 1.02, 0.3, 0.34, 0, 0.36, z + d / 2 - 0.08, "#565b66", r=0.1)


def truck(k):
    k.box(2.0, 0.22, 8.6, 0, 0.72, -0.2, DARK, r=0.05)
    cab(k, 2.4, 2.35, 2.1, 3.4)
    k.box(2.5, 2.75, 6.1, 0, 0.95, -1.1, WHITE, "sheet", 0.1, div=2)
    k.box(2.54, 0.6, 5.7, 0, 1.75, -1.1, "#ffffff", r=0.04, glow=TINT, div=2)
    k.box(2.54, 0.14, 6.14, 0, 0.9, -1.1, STEEL, r=0.04)
    for z in (3.2, -2.1, -3.2):
        for s in (-1, 1):
            wheel(k, 0.5, 0.34, s * 1.02, z)
            k.box(0.5, 0.1, 1.2, s * 1.0, 1.02, z, INK, "rubber", 0.05)
    for s in (-1, 1):
        k.box(0.3, 0.14, 0.06, s * 0.9, 0.8, -4.18, "#e5332a", r=0.02, glow=LAMP)


def van(k):
    k.box(1.9, 0.95, 4.7, 0, 0.36, -0.05, "#ffffff", r=0.2, glow=TINT)
    k.box(1.82, 1.15, 3.3, 0, 1.08, -0.7, "#ffffff", r=0.22, glow=TINT)
    with k.at(0, 1.12, 1.16, pitch=-0.62):
        k.box(1.7, 0.92, 0.5, 0, -0.08, -0.12, "#ffffff", r=0.14, glow=TINT)
        k.box(1.48, 0.7, 0.06, 0, 0.06, 0.14, GLASS, "glass", 0.03)
    for s in (-1, 1):
        k.box(0.05, 0.52, 0.95, s * 0.915, 1.38, 0.35, GLASS, "glass", 0.02)
        k.cyl(0.15, 0.06, s * 0.66, 0.78, 2.28, "#fff6df", seg=14, pitch=math.pi / 2, glow=LAMP)
        k.box(0.12, 0.42, 0.06, s * 0.82, 0.75, -2.4, "#e5332a", r=0.02, glow=LAMP)
        k.box(0.1, 0.14, 0.16, s * 1.02, 1.36, 0.96, INK, r=0.04)
        k.box(0.03, 0.16, 4.0, s * 0.955, 0.66, -0.1, INK, "rubber", 0.01)
        for z in (1.45, -1.5):
            wheel(k, 0.35, 0.24, s * 0.82, z)
    for z in (2.24, -2.34):
        k.box(1.94, 0.3, 0.26, 0, 0.32, z, "#565b66", r=0.1)
    k.box(0.72, 0.2, 0.05, 0, 0.8, 2.3, INK, "shutter", 0.02)


def skip(k):
    for s in (-1, 1):
        with k.at(0, 0, 0):
            k.quad((-1.25, 0.12, s * 0.78), (1.25, 0.12, s * 0.78), (1.7, 1.35, s * 0.95), (-1.7, 1.35, s * 0.95), "#ffffff", glow=TINT)
            k.quad((-1.25, 0.12, s * 0.74), (-1.7, 1.35, s * 0.9), (1.7, 1.35, s * 0.9), (1.25, 0.12, s * 0.74), "#b8b8b8", glow=TINT)
    for s in (-1, 1):
        a, b = (s * 1.25, 0.12), (s * 1.7, 1.35)
        k.quad((*a, -0.78 * s), (*b, -0.95 * s), (*b, 0.95 * s), (*a, 0.78 * s), "#ffffff", glow=TINT)
        k.quad((*a, 0.76 * s), (*b, 0.92 * s), (*b, -0.92 * s), (*a, -0.76 * s), "#b8b8b8", glow=TINT)
    k.box(2.5, 0.12, 1.56, 0, 0.06, 0, DARK, r=0.03)
    for z in (-0.95, 0.95):
        k.box(3.5, 0.12, 0.14, 0, 1.28, z, "#ffffff", r=0.04, glow=TINT)
        for x in (-0.7, 0, 0.7):
            k.box(0.1, 1.2, 0.1, x, 0.14, z * 0.93, "#ffffff", r=0.03, glow=TINT, pitch=0.14 * (1 if z > 0 else -1))
    for x in (-1.7, 1.7):
        k.box(0.14, 0.12, 1.95, x, 1.28, 0, "#ffffff", r=0.04, glow=TINT)
    for i, (x, z, r, c) in enumerate(((-0.8, 0.1, 0.5, "#b99a72"), (0.1, -0.2, 0.55, "#a9a59c"), (0.9, 0.2, 0.45, "#c98a5a"), (0.4, 0.4, 0.35, "#8fa3ad"), (-0.3, 0.4, 0.4, "#d8c9a8"))):
        k.box(r, r, r * 1.3, x, 0.75, z, c, "plaster", 0.05, yaw=i * 1.3, pitch=0.4 * i)


def forklift(k):
    k.box(1.1, 0.75, 1.7, 0, 0.35, -0.2, "#ffb703", r=0.14)
    k.box(1.0, 0.62, 0.5, 0, 0.6, -0.95, INK, r=0.14)
    k.box(0.6, 0.12, 0.5, 0, 1.12, -0.3, INK, "rubber", 0.05)
    k.box(0.6, 0.55, 0.12, 0, 1.2, -0.58, INK, "rubber", 0.05, pitch=-0.15)
    for sx in (-1, 1):
        k.tube([(sx * 0.48, 1.0, 0.5), (sx * 0.46, 2.1, 0.25), (sx * 0.46, 2.12, -0.75), (sx * 0.48, 1.1, -0.95)], 0.05, INK)
        k.box(0.1, 2.3, 0.14, sx * 0.34, 0.12, 0.82, DARK, r=0.03)
        k.box(0.13, 0.05, 1.15, sx * 0.26, 0.12, 1.42, STEEL, r=0.02)
        wheel(k, 0.3, 0.22, sx * 0.5, 0.45, YELLOW)
        wheel(k, 0.26, 0.2, sx * 0.48, -0.75, YELLOW)
    k.box(0.98, 0.05, 1.02, 0, 2.1, -0.25, INK, r=0.02)
    k.box(0.8, 0.5, 0.06, 0, 0.16, 0.9, DARK, r=0.02)
    k.ball(0.09, 0, 2.24, -0.6, "#ff9a3c", glow=LAMP, seg=10, rings=6)


def tank(k):
    with k.at(0, 1.35, 0, pitch=math.pi / 2):
        k.lathe([(0, -2.75), (0.7, -2.65), (1.1, -2.3), (1.1, -0.35), (1.1, 0.35), (1.1, 2.3), (0.7, 2.65), (0, 2.75)], seg=22, soft=0.7, bands=[WHITE, WHITE, WHITE, mix(RED, "#ffffff", 0.1), WHITE, WHITE, WHITE])
    for z in (-1.6, 1.6):
        k.box(1.9, 0.55, 0.34, 0, 0, z, "#c4c0b6", "concrete", 0.05)
    k.cyl(0.24, 0.34, 0, 2.38, 0.9, STEEL, "roof", seg=12)
    k.tube([(0, 2.4, -0.8), (0, 2.75, -0.8), (0.5, 2.75, -0.8), (1.25, 2.3, -0.8), (1.28, 0.2, -0.8)], 0.06, STEEL)


def pallet(k, y=0.0, yaw=0.0, x=0.0, z=0.0):
    with k.at(x, y, z, yaw):
        for i in range(5):
            k.box(1.2, 0.03, 0.13, 0, 0.115, -0.4 + i * 0.2, WOOD, "wood", 0.008)
        for i in (-1, 0, 1):
            k.box(0.12, 0.085, 0.8, i * 0.52, 0.03, 0, shade(WOOD, 0.88), "wood", 0.01)
            k.box(0.12, 0.025, 0.8, i * 0.52, 0, 0, WOOD, "wood", 0.006)


def pallets(k):
    for i in range(9):
        pallet(k, i * 0.146, (i * 37 % 11 - 5) * 0.012, (i * 53 % 7 - 3) * 0.008)


def crates(k):
    def crate(s, x, y, z, yaw):
        with k.at(x, y, z, yaw):
            k.box(s - 0.06, s - 0.06, s - 0.06, 0, 0.03, 0, WOOD, "wood", 0.02)
            for a in range(4):
                with k.at(0, 0, 0, a * math.pi / 2):
                    k.box(s, 0.13, 0.06, 0, 0, s / 2 - 0.02, shade(WOOD, 1.12), "wood", 0.015, spin=True)
                    k.box(s, 0.13, 0.06, 0, s - 0.13, s / 2 - 0.02, shade(WOOD, 1.12), "wood", 0.015, spin=True)
                    k.box(0.12, s - 0.2, 0.05, -s / 2 + 0.05, 0.1, s / 2 - 0.02, shade(WOOD, 1.08), "wood", 0.015)

    crate(1.05, -0.42, 0, 0, 0.06)
    crate(0.85, 0.62, 0, 0.08, -0.12)
    crate(0.75, -0.3, 1.05, 0.05, 0.3)


def pipes(k):
    r = 0.24
    for row, n in enumerate((4, 3, 2)):
        for i in range(n):
            x, y = (i - (n - 1) / 2) * 2 * r, r + row * r * 1.74 + 0.1
            with k.at(x, y, -3, pitch=math.pi / 2):
                k.lathe([(r * 0.8, 0.0), (r, 0.0), (r, 6.0), (r * 0.8, 6.0), (r * 0.8, 5.5)], color="#ffffff", seg=14, glow=TINT, soft=0.02)
                k.lathe([(0, 0.3), (r * 0.8, 0.3), (r * 0.8, 0)], color="#30323a", seg=14)
    for z in (-2, 2):
        k.box(2.2, 0.1, 0.16, 0, 0, z, WOOD, "wood", 0.02)
        for s in (-1, 1):
            k.box(0.1, 1.3, 0.1, s * 1.04, 0, z, DARK, r=0.02)


def barrel(k, x=0.0, y=0.0, z=0.0, color="#ffffff", glow=TINT):
    with k.at(x, y, z):
        k.lathe([(0, 0.02), (0.27, 0.02), (0.3, 0.0), (0.3, 0.05), (0.285, 0.07), (0.285, 0.28), (0.305, 0.3), (0.285, 0.32), (0.285, 0.56), (0.305, 0.58), (0.285, 0.6), (0.285, 0.82), (0.3, 0.84), (0.3, 0.89), (0.27, 0.87), (0, 0.87)], color=color, seg=16, glow=glow, soft=0.06)
        k.cyl(0.035, 0.03, 0.15, 0.87, 0, STEEL, seg=8, bevel=0.01)


def barrels(k):
    barrel(k, -0.34, 0, 0.1)
    barrel(k, 0.33, 0, 0.2, "#ffc42e", 0)
    barrel(k, 0.05, 0, -0.42)


def tyres(k):
    for i in range(5):
        with k.at((i * 37 % 5 - 2) * 0.02, 0.1 + i * 0.2, (i * 53 % 5 - 2) * 0.02, pitch=math.pi / 2):
            tyre(k, 0.32, 0.2, hub=None, color=INK if i % 2 else "#3d3f49")
    with k.at(0.52, 0.31, 0.12, 0.9, -0.28):
        tyre(k, 0.32, 0.2, hub=None)


def cartons(k):
    for x, y, z, s, a in ((-0.3, 0, 0, 0.62, 0.1), (0.35, 0, 0.1, 0.5, -0.3), (-0.2, 0.56, 0.02, 0.44, 0.5)):
        with k.at(x, y, z, a):
            k.box(s, s * 0.9, s, 0, 0, 0, "#cf9f68", "plaster", 0.02)
            k.box(s * 1.006, s * 0.906, 0.07, 0, 0, 0, "#e8d29c", "paint", 0.01)


def spool(k):
    for y in (0.0, 0.92):
        k.lathe([(0, 0), (0.68, 0), (0.7, 0.02), (0.7, 0.07), (0.68, 0.09), (0, 0.09)], 0, y, 0, WOOD, "wood", 20)
    k.lathe([(0.4, 0.09), (0.48, 0.2), (0.48, 0.8), (0.4, 0.92)], color="#ffffff", layer="shutter", seg=18, glow=TINT)


def bale(k):
    with k.at(0, 0.8, -0.65, pitch=math.pi / 2):
        k.lathe([(0, 0), (0.74, 0), (0.82, 0.08), (0.82, 1.22), (0.74, 1.3), (0, 1.3)], color="#e3bd5b", layer="crop", seg=22, soft=0.13)
    for z in (-0.3, 0.3):
        with k.at(0, 0.8, z, pitch=math.pi / 2):
            k.lathe([(0.825, -0.02), (0.835, 0), (0.825, 0.02)], color="#f6efdc", seg=22)


def cone(k):
    k.box(0.42, 0.05, 0.42, 0, 0, 0, "#f2622a", "rubber", 0.02)
    k.lathe([(0.15, 0.04), (0.118, 0.2), (0.086, 0.36), (0.066, 0.46), (0.05, 0.54), (0.032, 0.63), (0.02, 0.65), (0, 0.65)], seg=16, bands=["#f2622a", WHITE, "#f2622a", WHITE, "#f2622a", "#f2622a", "#f2622a"], soft=0.03)


def lamp(k):
    """Street light: the arm reaches +z, over the road."""
    k.box(0.5, 0.3, 0.5, 0, -0.05, 0, "#c4c0b6", "concrete", 0.05)
    k.lathe([(0.13, 0.2), (0.12, 1.1), (0.085, 1.25), (0.06, 8.3)], color="#7f97a3", seg=12)
    a = np.linspace(0, math.pi / 2, 7)
    k.tube(np.r_[[(0, 8.2, 0)], np.c_[0 * a, 8.3 + 0.7 * np.sin(a), 0.7 - 0.7 * np.cos(a)], [(0, 9.02, 2.1)]], 0.055, "#7f97a3")
    k.box(0.34, 0.14, 0.95, 0, 8.95, 2.45, "#6c838f", r=0.06)
    k.box(0.26, 0.05, 0.7, 0, 8.92, 2.45, "#fff2d0", r=0.02, glow=LAMP)


def pole(k):
    """Power line: wires run along local z, at the heights WIRES in the game."""
    k.lathe([(0.24, 0), (0.13, 11)], color="#bdb9ae", layer="concrete", seg=10)
    for y in (9.6, 10.5):
        k.box(2.2, 0.14, 0.14, 0, y, 0, "#8a7a66", "wood", 0.03, spin=True)
        for x in (-0.95, 0.95):
            k.lathe([(0.05, 0), (0.09, 0.03), (0.05, 0.09), (0.085, 0.13), (0.045, 0.2), (0, 0.22)], x, y + 0.14, 0, "#7fb8a8", "glass", 10)
    k.box(0.45, 0.75, 0.4, 0, 6.8, 0.28, "#d8dbd6", r=0.06)


def post(k, h):
    k.tube([(0, 0, 0), (0, h, 0)], 0.035, "#c8ced2", "paint", 8)


def stop(k, letters):
    post(k, 2.7)
    a = np.arange(8) * math.pi / 4 + math.pi / 8
    for r, z, c in ((0.42, 0.04, WHITE), (0.385, 0.05, "#d8271c")):
        k.extrude(np.c_[r * np.cos(a), 2.4 + r * np.sin(a)], 0.022, z=z, color=c)
    letters(k, "STOP", 0, 2.4, 0.072, 0.6, 0.24, WHITE, font=0, glow=0, depth=0.012)
    k.extrude(np.c_[0.42 * np.cos(a), 2.4 + 0.42 * np.sin(a)], 0.02, z=-0.055 + 0.03, color=STEEL)


def limit(k, letters):
    post(k, 2.6)
    for r, z, c in ((0.34, 0.04, "#d8271c"), (0.26, 0.055, WHITE)):
        k.lathe([(0, 0.02), (r, 0.02), (r, 0)], 0, 2.35, z, c, seg=24, pitch=math.pi / 2, soft=0)
    letters(k, "50", 0, 2.35, 0.078, 0.36, 0.26, INK, font=0, glow=0, depth=0.01)
    k.lathe([(0, 0.0), (0.34, 0.0)], 0, 2.35, 0.03, STEEL, seg=24, pitch=-math.pi / 2)


def marker(k):
    """The white roadside post with its black band and red eye."""
    k.lathe([(0.075, 0), (0.07, 0.62), (0.069, 0.82), (0.065, 0.95), (0.03, 1.02), (0, 1.03)], seg=10, bands=[WHITE, INK, WHITE, WHITE, WHITE], soft=0.1)
    for s, c in ((1, "#ff3b2a"), (-1, "#fff3d6")):
        k.box(0.055, 0.12, 0.02, 0, 0.66, s * 0.066, c, r=0.008, glow=LAMP)


def block(k):
    """One rounded barrier of the circuit, 2.9 m along x. Red or white by copy."""
    k.box(2.88, 0.62, 0.62, 0, 0.0, 0, "#ffffff", r=0.14, glow=TINT, div=1.5)
    k.box(2.8, 0.5, 0.34, 0, 0.5, 0, "#ffffff", r=0.13, glow=TINT, div=1.5)
    for s in (-1, 1):
        k.box(0.36, 0.14, 0.64, s * 0.85, 0, 0, INK, "rubber", 0.03)


def fence(k):
    """Three metres of guard rail along x, its good side towards +z. The zone ends here."""
    for x in (-0.76, 0.76):
        k.box(0.13, 0.74, 0.16, x, 0, -0.13, "#e9e2d2", r=0.035)
        k.box(0.17, 0.05, 0.2, x, 0.73, -0.13, "#cfc7b4", r=0.02)
        k.box(0.08, 0.17, 0.1, x, 0.5, -0.03, STEEL, r=0.02)
    for y in (0.42, 0.61):  # the two waves of the beam
        k.box(3.02, 0.14, 0.07, 0, y, 0.035, "#dfe5ea", r=0.034, div=1.5)
    k.box(3.0, 0.1, 0.03, 0, 0.535, 0.02, "#aeb8c2", r=0.012)
    for s in (-1, 1):
        k.box(0.09, 0.09, 0.02, 0.76 * s, 0.535, 0.045, "#ff5a36" if s > 0 else "#fff3d6", r=0.01, glow=LAMP)


def buoy(k):
    """Three metres of float line on the water, its surface at y = 0. Orange or white by copy."""
    k.lathe([(0, -0.3), (0.3, -0.24), (0.42, -0.02), (0.36, 0.2), (0.2, 0.34), (0.1, 0.37), (0.09, 0.47), (0, 0.49)], seg=18, color="#ffffff", glow=TINT)
    k.lathe([(0.425, -0.06), (0.43, 0.0), (0.425, 0.05)], seg=18, color=INK)
    k.tube([(-1.5, 0.0, 0), (-0.9, -0.05, 0), (0, 0.02, 0), (0.9, -0.05, 0), (1.5, 0.0, 0)], 0.028, "#f3e3b8", sides=6)
    for x in (-0.95, 0.95):
        k.ball(0.11, x, 0.0, 0, "#ffd36a", seg=10, rings=6)


def tyrewall(k):
    """Stacks of painted tyres for the outside of corners, 3 m along x."""
    r, t = 0.31, 0.22
    ring = [(r * 0.55, t), (r * 0.6, 0), (r * 0.88, 0), (r, t * 0.22), (r, t * 0.78), (r * 0.88, t), (r * 0.55, t)]
    for j in range(5):
        for i in range(4):
            c = [RED, WHITE, INK, "#ffc42e", INK][(j + i) % 5] if i in (1, 3) else INK
            k.lathe(ring if i == 3 else ring[2:6], (j - 2) * 0.6, i * t, 0, c, "rubber", 14)


def chevron(k):
    """Corner arrow board, pointing towards local -x."""
    for x in (-0.8, 0.8):
        k.box(0.1, 1.1, 0.1, x, 0, -0.06, STEEL, r=0.02)
    k.box(2.3, 0.95, 0.1, 0, 0.75, 0, "#23242c", r=0.05)
    for i in range(3):
        x = -0.7 + i * 0.7
        for s in (-1, 1):
            o = [(x - 0.28, 1.225), (x + 0.02, 1.225), (x + 0.36, 1.225 + s * 0.38), (x + 0.06, 1.225 + s * 0.38)]
            k.extrude(o, 0.02, z=0.045, color=YELLOW)


def stand(k):
    """Small grandstand facing +z, 12 m wide, with a striped roof."""
    for i in range(6):
        k.box(12, 0.42 + i * 0.42, 0.85, 0, 0, -i * 0.85, "#d9d4c8", "concrete", 0.04, div=3)
        for j in range(16):
            x = -5.6 + j * 0.75 + (0.35 if j > 7 else 0)
            c = ["#2f6fdc", RED, YELLOW, "#24a866"][(j // 4 + i // 2) % 4]
            k.box(0.52, 0.1, 0.46, x, 0.42 + i * 0.42, -i * 0.85 + 0.05, c, r=0.04)
            k.box(0.52, 0.42, 0.09, x, 0.5 + i * 0.42, -i * 0.85 - 0.18, c, r=0.04, pitch=-0.12)
    for x in (-5.9, 0.15, 5.9):
        k.tube([(x, 0, -5.0), (x, 5.6, -5.0), (x, 6.0, -4.6), (x, 6.5, 0.4)], 0.1, WHITE)
        k.tube([(x, 0, 0.2), (x, 0, 0.2 + 1e-3)], 0.1, WHITE)
    for i in range(20):
        c = RED if i % 2 else WHITE
        k.box(0.622, 0.09, 6.3, -5.9 + 0.62 * i, 6.12, -2.1, c, "plaster", 0.02, pitch=-0.1)
        k.box(0.622, 0.4, 0.06, -5.9 + 0.62 * i, 6.16, 1.02, c, "plaster", 0.02)
    k.box(12.2, 0.1, 0.1, 0, 1.0, 0.75, WHITE, r=0.03)
    for i in range(9):
        k.box(0.08, 1.0, 0.08, -6 + i * 1.5, 0, 0.75, WHITE, r=0.02)


def gantry(k, letters):
    """Start arch over a 14 m road; the banner faces -z and +z."""
    W = 9.6
    for s in (-1, 1):
        k.box(1.5, 0.5, 1.5, s * W, 0, 0, "#c4c0b6", "concrete", 0.08)
        for dx in (-0.4, 0.4):
            for dz in (-0.4, 0.4):
                k.box(0.17, 7.8, 0.17, s * W + dx, 0.4, dz, "#2f6fdc", r=0.05, div=2)
        for i in range(9):  # lattice
            y = 0.8 + i * 0.85
            for dz in (-0.4, 0.4):
                k.tube([(s * W - 0.4, y, dz), (s * W + 0.4, y + 0.8, dz)], 0.045, "#4a87e6", sides=6)
            for dx in (-0.4, 0.4):
                k.tube([(s * W + dx, y, 0.4), (s * W + dx, y + 0.8, -0.4)], 0.045, "#4a87e6", sides=6)
        k.tube([(s * W, 8.1, 0), (s * W, 11.0, 0)], 0.05, WHITE)
        k.ball(0.14, s * W, 11.05, 0, YELLOW, seg=10, rings=6)
        for i in range(3):  # il tricolore
            x0 = s * W + 0.05 + i * 0.62
            k.box(0.62, 1.15, 0.03, x0 + 0.31, 9.75, 0.05 * math.sin(i * 1.7), ["#1f9a55", WHITE, "#d8322a"][i], "plaster", 0.01, yaw=0.12 * math.sin(i * 2.1))
    for y in (6.1, 8.05):
        for z in (-0.4, 0.4):
            k.box(2 * W + 0.6, 0.16, 0.16, 0, y, z, "#2f6fdc", r=0.05, div=3)
    for z, yaw in ((0.5, 0), (-0.5, math.pi)):
        with k.at(0, 0, z, yaw):
            k.box(2 * W - 1.5, 1.95, 0.12, 0, 6.2, 0, YELLOW, r=0.05, div=3)
            k.box(2 * W - 1.5, 0.16, 0.16, 0, 6.12, 0.01, RED, r=0.04)
            k.box(2 * W - 1.5, 0.16, 0.16, 0, 8.06, 0.01, RED, r=0.04)
            letters(k, "BELLA FAST!", 0, 7.2, 0.06, 11, 1.5, RED, font=0, glow=0, depth=0.12)
            for s in (-1, 1):
                for i in range(4):
                    for j in range(4):
                        k.box(0.4, 0.4, 0.04, s * (W - 1.65) + (i - 1.5) * 0.4 - s * 0.0, 6.4 + j * 0.4, 0.06, INK if (i + j) % 2 else WHITE, r=0.004)
    for i in range(5):  # start lights
        x = (i - 2) * 0.72
        k.box(0.6, 0.62, 0.3, x, 5.42, 0.42, INK, r=0.08)
        k.lathe([(0, 0.05), (0.2, 0.03), (0.21, 0)], x, 5.73, 0.58, "#e5332a", seg=16, pitch=math.pi / 2, glow=LAMP)


PLAIN = dict(container=container, truck=truck, van=van, skip=skip, forklift=forklift, tank=tank, pallets=pallets, crates=crates, pipes=pipes, barrels=barrels,
             tyres=tyres, cartons=cartons, spool=spool, bale=bale, cone=cone, lamp=lamp, pole=pole, marker=marker, block=block, fence=fence, buoy=buoy, tyrewall=tyrewall, chevron=chevron, stand=stand)
LETTERED = dict(stop=stop, limit=limit, gantry=gantry)


def build(name, letters):
    k = mesh.Kit()
    if name in PLAIN:
        PLAIN[name](k)
    else:
        LETTERED[name](k, letters)
    return k


if __name__ == "__main__":
    for n in (*PLAIN, *LETTERED):
        a = build(n, lambda *a, **kw: None).arrays()
        print(n, len(a[0]), len(a[6]), np.round(a[0].min(0), 2), np.round(a[0].max(0), 2))
