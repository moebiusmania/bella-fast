"""Builds the zone's geometry from the plan: the town that never moves, the road paint, and one of each repeated prop.

    python3 art/zone.py        writes art/build/{town,marks,props}.npz for light.py (Blender) and pack.py
"""
import json
import math
import random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

import country
import mesh
import props
import signs
import town
import zona as Z

OUT = Path(__file__).resolve().parent / "build"
plan = json.loads((Z.MAPS / "plan.json").read_text())
CHUNK = 160.0
KEYS = ("pos", "nor", "col", "uv", "layer", "glow", "tri")
WHITE, YELLOW, BLUE = "#f7f4ea", "#ffcb3d", "#4f8fe0"


def packed(k):
    """Joined arrays, plus which triangles belong to small parts: those are only drawn from close by."""
    small = np.concatenate([np.full(len(p[6]), float(np.linalg.norm(np.ptp(p[0], axis=0))) < 2.3) for p in k.parts])
    a = k.arrays()
    return (a[0].astype(np.float32), a[1].astype(np.float32), a[2].round().clip(0, 255).astype(np.uint8), a[3].astype(np.float32), a[4].astype(np.uint8), a[5].astype(np.uint8), a[6].astype(np.int32), small)


def make(job):
    kind, args = job
    k = mesh.Kit()
    if kind == "building":
        town.building(k, args, plan["palettes"], signs.letters)
        at = (args["x"], args["z"])
    elif kind == "far":
        name, x, z, yaw = args
        with k.at(x, 0, z, yaw):
            country.KINDS[name](k, random.Random(int(x * 7 + z)))
        at = (x, z)
    elif kind == "field":
        country.field(k, *args)
        at = args[:2]
    elif kind == "bridge":
        country.bridge(k, *args)
        at = args[:2]
    elif kind == "billboard":
        country.billboard(k, signs.letters, *args)
        at = args[1:3]
    elif kind == "viaduct":
        country.viaduct(k, signs.letters)
        at = None
    else:
        return props_one(args)
    return at, packed(k)


def props_one(name):
    return name, packed(props.build(name, signs.letters))


# ---------------------------------------------------------------- road paint

def strip(k, a, b, half, color, wear=0):
    """Straight painted bar from a to b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = (b - a) / max(np.hypot(*(b - a)), 1e-9)
    n = np.array([-d[1], d[0]]) * half
    p = [a - n, b - n, b + n, a + n]
    k.add([(q[0], 0, q[1]) for q in p], np.tile([0, 1.0, 0], (4, 1)), p, [(0, 1, 2), (0, 2, 3)], color, "paint", wear)


def follow(k, line, off, half, color, keep):
    """Painted line at an offset along a street, broken where `keep` says no."""
    q = Z.resample(line, 2.0)
    t = np.gradient(q, axis=0)
    t /= np.hypot(*t.T)[:, None]
    n = np.c_[t[:, 1], -t[:, 0]]
    mid = q + n * off
    ok = keep(mid[:, 0], mid[:, 1])
    a, b = mid - n * half, mid + n * half
    pos = np.empty((2 * len(q), 3))
    pos[0::2], pos[1::2] = np.c_[a[:, 0], 0 * a[:, 0], a[:, 1]], np.c_[b[:, 0], 0 * b[:, 0], b[:, 1]]
    i = np.flatnonzero(ok[:-1] & ok[1:]) * 2
    k.add(pos, np.tile([0, 1.0, 0], (len(pos), 1)), pos[:, [0, 2]], np.r_[np.c_[i, i + 1, i + 3], np.c_[i, i + 3, i + 2]], color)


def road_paint():
    k = mesh.Kit()
    edge = lambda x, z: Z.road_edge(x.astype(np.float32), z.astype(np.float32))
    for lines, half in ((Z.MAIN, Z.MAIN_HALF), (Z.SIDE + Z.OUTER, Z.SIDE_HALF)):
        for line in lines:
            for s in (-1, 1):
                follow(k, line, s * (half - 0.42), 0.075, WHITE, lambda x, z: np.abs(edge(x, z) - 0.42) < 0.25)
            q = Z.resample(line, 1.5)
            e = edge(q[:, 0], q[:, 1])
            for i in range(1, len(q) - 3, 5):  # three metres of paint, four and a half of road
                if abs(e[i] - half) < 0.4 and abs(e[i + 2] - half) < 0.4:
                    strip(k, q[i], q[i + 2], 0.075, WHITE)
    for l in Z.SIDE:
        for end, nxt in ((l[0], l[1]), (l[-1], l[-2])):
            t = (nxt - end) / np.hypot(*(nxt - end))
            n = np.array([t[1], -t[0]])
            # Only where this end meets a wider road.
            if edge(np.array([end[0]]), np.array([end[1]]))[0] < Z.SIDE_HALF + 1:
                continue
            c = end + t * 9.4
            strip(k, c - n * 0.25, c - n * 4.1, 0.28, WHITE)  # the lane that arrives keeps to its right
            for i in range(8):
                m = end + t * 12.4 + n * (-3.85 + i * 1.1)
                strip(k, m - t * 1.4, m + t * 1.4, 0.27, WHITE)
            c = end + t * 17.5 - n * 2.15
            with k.at(c[0], 0, c[1], math.atan2(t[0], t[1])):  # STOP, long letters for low eyes
                with k.at(pitch=-math.pi / 2):
                    signs.letters(k, "STOP", 0, 0, 0, 3.2, 1.5, WHITE, font=0, depth=0.0, flat=True)
                    p = list(k.parts[-1])
                n_ = 4
                for j in range(1, n_ + 1):  # stretch along the road
                    p = list(k.parts[-j])
                    u = np.array([t[0], 0, t[1]])
                    c3 = np.array([c[0], 0, c[1]])
                    p[0] = p[0] + np.outer((p[0] - c3) @ u, u) * 0.9
                    k.parts[-j] = tuple(p)
    # Arrows down the avenues, and slow-down teeth before the bends are left to the painter's day off.
    for line in Z.MAIN:
        q = Z.resample(line, 4.0)
        for i in range(12, len(q) - 12, 30):
            t = (q[i + 1] - q[i - 1]) / np.hypot(*(q[i + 1] - q[i - 1]))
            n = np.array([t[1], -t[0]])
            for s in (-1, 1):  # traffic keeps right: with x east and z south, right of t is -n
                c, u = q[i + (6 if s > 0 else 0)] - n * s * 3.3, t * s
                if abs(edge(c[:1], c[1:])[0] - 3.7) > 0.6:
                    continue
                strip(k, c - u * 1.9, c + u * 0.7, 0.09, WHITE)
                m = np.array([-u[1], u[0]])
                tri = [c + u * 2.2, c + u * 0.7 - m * 0.42, c + u * 0.7 + m * 0.42]
                k.add([(p[0], 0, p[1]) for p in tri], np.tile([0, 1.0, 0], (3, 1)), tri, [(0, 1, 2)], WHITE)
    for b in plan["buildings"]:  # yellow bays before the big roller doors, white stalls by the offices
        x0, z0, x1, z1 = b["yard"]
        big = b["size"] != "small"
        at = lambda x, z: np.array(Z.to_world(b, x, z))
        if big:
            for x in town.door_places(b):
                for s in (-1, 1):
                    strip(k, at(x + s * 2.7, b["d"] / 2 + 1.8), at(x + s * 2.7, b["d"] / 2 + 8.2), 0.07, YELLOW)
                strip(k, at(x - 2.7, b["d"] / 2 + 8.2), at(x + 2.7, b["d"] / 2 + 8.2), 0.07, YELLOW)
                for j in range(5):
                    strip(k, at(x - 2.6 + j * 1.04, b["d"] / 2 + 1.9), at(x - 1.6 + j * 1.04, b["d"] / 2 + 2.9), 0.07, YELLOW)
        if "annex" in b:
            a = b["annex"]
            m = int(a["w"] / 3.1)
            for i in range(m + 1):
                x = a["x"] - a["w"] / 2 + 0.45 + i * 3.1
                if abs(x - b.get("drive", 0)) > 5:
                    strip(k, at(x, z1 - 5.6), at(x, z1 - 1.0), 0.05, WHITE if i % 4 else BLUE)
    a = k.arrays()
    return dict(pos=a[0][:, [0, 2]].astype(np.float32), col=a[2].round().astype(np.uint8), tri=a[6].astype(np.int32))


def circuit_kerbs():
    """Striped kerbs hugging the corners: (x, z, across 0..1, along in metres, height)."""
    c = Z.CIRCUIT[:-1]
    n = len(c)
    d1 = (np.roll(c, -1, 0) - np.roll(c, 1, 0)) / 2
    t = d1 / np.hypot(*d1.T)[:, None]
    nor = np.c_[t[:, 1], -t[:, 0]]
    turnrate = np.cross(np.c_[np.roll(t, 4, 0), np.zeros(n)], np.c_[np.roll(t, -4, 0), np.zeros(n)])[:, 2] / 16  # signed curvature
    tight = np.abs(turnrate) > 1 / 130
    on = np.convolve(np.r_[tight[-6:], tight, tight[:6]], np.ones(13), "valid") > 0
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(np.vstack([c, c[:1]]), axis=0).T))]
    return c, nor, on, s[:-1], turnrate


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    jobs = [("building", b) for b in plan["buildings"]] + [("far", f) for f in plan["far"]] + [("field", f) for f in plan["fields"]]
    jobs += [("bridge", b) for b in plan["bridges"]] + [("billboard", b) for b in plan["billboards"]] + [("viaduct", None)]
    names = [*props.PLAIN, *props.LETTERED]
    with ProcessPoolExecutor() as pool:
        paint = pool.submit(road_paint)
        done = list(pool.map(make, jobs, chunksize=2))
        single = dict(pool.map(props_one, names))
        np.savez(OUT / "marks.npz", **paint.result())
    parts, chunk, base = [[] for _ in range(8)], [], 0
    for at, a in done:
        n = len(a[0])
        if at is None:  # the motorway is long: each of its vertices' neighbourhoods goes to its own chunk
            c = a[0][a[6][:, 0]][:, [0, 2]]
        else:
            c = np.tile(np.asarray(at, float), (len(a[6]), 1))
        chunk.append((np.floor(c / CHUNK) + 64).astype(int) @ [1000, 1])
        for i in range(8):
            parts[i].append(a[i] + base if i == 6 else a[i])
        base += n
    np.savez(OUT / "town.npz", **{k: np.concatenate(p) for k, p in zip((*KEYS, "small"), parts)}, chunk=np.concatenate(chunk).astype(np.int32))
    np.savez(OUT / "props.npz", **{f"{n}/{k}": v for n, a in single.items() for k, v in zip((*KEYS, "small"), a)})
    tris, small = sum(len(p) for p in parts[6]), sum(p.sum() for p in parts[7])
    print(f"town: {base} vertices, {tris} triangles ({small} of them small parts), {len(np.unique(np.concatenate(chunk)))} chunks; props: {sum(len(a[0]) for a in single.values())} vertices; paint: {len(np.load(OUT / 'marks.npz')['tri'])} triangles")
