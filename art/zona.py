"""The industrial zone's traced shapes, as numpy: streets, circuit, water, fence, and distances to them.

Metres in the game's XZ plane (x = east, z = south); yaw turns about +Y as in three.js, so a building's
local (lx, lz) is at world (x + lx*cos + lz*sin, z - lx*sin + lz*cos) and its front faces local +z.
Shared by the planner (plan.py), the ground maps (ground.py) and the Blender builders. No bpy here.
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MAPS = ROOT / "src/maps/zona"
trace = json.loads((MAPS / "trace.json").read_text())
streets = json.loads((MAPS / "streets.json").read_text())

# Ground maps cover this rectangle: x0, z0, width, depth (metres), at 2 texels per metre.
RECT = (-1280.0, -640.0, 2048.0, 1088.0)

WATER_Y = -0.45
POND_BANK, STREAM_BANK, STREAM_HALF = 3.5, 2.5, 6.0
WALL = 13.0  # circuit barrier line, from its centreline


def px(points):
    ox, oz = trace["origin"]
    return (np.asarray(points, float) - (ox, oz)) * trace["scale"]


MAIN = [px(l) for l in streets["main"]]
SIDE = [px(l) for l in streets["side"]]
MAIN_HALF, SIDE_HALF = streets["mainHalf"], streets["sideHalf"]
OUTER = [px(l) for l in streets["outer"]]  # past the fence, only to look at
CIRCLE = (px([streets["circle"]["center"]])[0], streets["circle"]["inner"], streets["circle"]["outer"])
REGION = np.asarray(trace["region"], float)
POND = np.asarray(trace["pond"], float)
STREAM_RAW = np.asarray(trace["stream"], float)


def chaikin(p, closed, rounds):
    """Corner cutting; must match smooth() in src/sim/geom.ts, which the physics uses."""
    for _ in range(rounds):
        q = np.roll(p, -1, 0) if closed else p[1:]
        a = p if closed else p[:-1]
        out = np.empty((2 * len(a), 2))
        out[0::2], out[1::2] = a * 0.75 + q * 0.25, a * 0.25 + q * 0.75
        p = out if closed else np.vstack([p[:1], out, p[-1:]])
    return p


POND_S = chaikin(POND, True, 2)
STREAM_S = chaikin(STREAM_RAW, False, 2)


def catmull(points, per=60):
    """Closed centripetal Catmull-Rom, as three.js' CatmullRomCurve3 draws it."""
    p, out = np.asarray(points, float), []
    n = len(p)
    for i in range(n):
        p0, p1, p2, p3 = p[(i - 1) % n], p[i], p[(i + 1) % n], p[(i + 2) % n]
        d = [max(np.sum((b - a) ** 2) ** 0.25, 1e-4) for a, b in ((p0, p1), (p1, p2), (p2, p3))]
        t1 = ((p1 - p0) / d[0] - (p2 - p0) / (d[0] + d[1]) + (p2 - p1) / d[1]) * d[1]
        t2 = ((p2 - p1) / d[1] - (p3 - p1) / (d[1] + d[2]) + (p3 - p2) / d[2]) * d[1]
        t = np.linspace(0, 1, per, endpoint=False)[:, None]
        out.append(p1 + t1 * t + (-3 * p1 + 3 * p2 - 2 * t1 - t2) * t**2 + (2 * p1 - 2 * p2 + t1 + t2) * t**3)
    return np.vstack(out)


def resample(p, step, closed=False):
    p = np.vstack([p, p[:1]]) if closed else np.asarray(p, float)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    n = max(1, round(s[-1] / step))
    at = np.linspace(0, s[-1], n + 1)
    return np.c_[np.interp(at, s, p[:, 0]), np.interp(at, s, p[:, 1])]


# The motorway on its piers, beyond the fence.
VIADUCT, VIADUCT_HALF, VIADUCT_Y = resample([(395, 1100), (430, 425), (640, 60), (800, -260), (900, -560), (1010, -1500)], 30.0), 11.5, 7.0
CIRCUIT = resample(catmull(px(streets["circuit"])), 2.0, closed=True)


def line_dist(x, z, line, closed=False):
    """Distance from points to a polyline, and the nearest point on it."""
    x, z = np.asarray(x, np.float32), np.asarray(z, np.float32)
    p = np.vstack([line, line[:1]]) if closed else line
    best, nx, nz = np.full(x.shape, 1e9, np.float32), np.zeros_like(x), np.zeros_like(z)
    for (ax, az), (bx, bz) in zip(p[:-1], p[1:]):
        dx, dz = bx - ax, bz - az
        t = np.clip(((x - ax) * dx + (z - az) * dz) / max(dx * dx + dz * dz, 1e-9), 0, 1)
        qx, qz = ax + dx * t, az + dz * t
        d = np.hypot(x - qx, z - qz)
        m = d < best
        best, nx, nz = np.where(m, d, best), np.where(m, qx, nx), np.where(m, qz, nz)
    return best, nx, nz


class Raster:
    """A grid over RECT at `per` cells per metre, with distances that are exact up to `reach` metres and capped there.
    Each segment only touches the cells around it, which makes whole-map fields cheap."""

    def __init__(self, per=1.0, reach=64.0):
        x0, z0, w, d = RECT
        self.per, self.reach, self.shape = per, reach, (int(d * per), int(w * per))
        self.x = (np.arange(self.shape[1], dtype=np.float32) + 0.5) / per + x0
        self.z = (np.arange(self.shape[0], dtype=np.float32) + 0.5) / per + z0

    def window(self, lo, hi):
        x0, z0 = RECT[:2]
        i0, i1 = (int(np.clip((v - z0) * self.per, 0, self.shape[0])) for v in (lo[1] - self.reach, hi[1] + self.reach + 1))
        j0, j1 = (int(np.clip((v - x0) * self.per, 0, self.shape[1])) for v in (lo[0] - self.reach, hi[0] + self.reach + 1))
        return slice(i0, i1), slice(j0, j1)

    def dist(self, line, closed=False):
        p = np.vstack([line, line[:1]]) if closed else np.asarray(line)
        best = np.full(self.shape, self.reach, np.float32)
        for a, b in zip(p[:-1], p[1:]):
            w = self.window(np.minimum(a, b), np.maximum(a, b))
            if w[0].start >= w[0].stop or w[1].start >= w[1].stop:
                continue
            x, z = self.x[w[1]][None, :], self.z[w[0]][:, None]
            dx, dz = np.float32(b - a)
            t = np.clip(((x - np.float32(a[0])) * dx + (z - np.float32(a[1])) * dz) / max(dx * dx + dz * dz, 1e-9), 0, 1)
            np.minimum(best[w], np.hypot(x - np.float32(a[0]) - dx * t, z - np.float32(a[1]) - dz * t), out=best[w])
        return best

    def inside(self, poly):
        """Even-odd fill, one scanline at a time."""
        out = np.zeros(self.shape, bool)
        a, b = np.asarray(poly), np.roll(poly, 1, 0)
        for i, z in enumerate(self.z):
            m = (a[:, 1] > z) != (b[:, 1] > z)
            if m.any():
                cross = np.sort((b[m, 0] - a[m, 0]) * (z - a[m, 1]) / (b[m, 1] - a[m, 1]) + a[m, 0])
                out[i] = np.searchsorted(cross, self.x) % 2 == 1
        return out

    def road(self):
        """road_edge() over the whole grid."""
        best = np.full(self.shape, -self.reach, np.float32)
        for lines, half in ((MAIN, MAIN_HALF), (SIDE + OUTER, SIDE_HALF), ([CIRCUIT], MAIN_HALF)):
            for l in lines:
                np.maximum(best, half - self.dist(l), out=best)
        (cx, cz), inner, outer = CIRCLE
        r = np.hypot(self.x[None, :] - np.float32(cx), self.z[:, None] - np.float32(cz))
        return np.where(r < outer, np.minimum(np.maximum(best, outer - r), r - inner), np.maximum(best, np.minimum(outer - r, r - inner))).astype(np.float32)

    def boxes(self, items, reach=12.0, round_=0.0):
        """Signed distance to the nearest of many oriented boxes [x, z, yaw, hw, hd], positive inside, floored at -reach."""
        best = np.full(self.shape, -reach, np.float32)
        for x, z, yaw, hw, hd in items:
            m = np.hypot(hw, hd) + reach - self.reach
            w = self.window((x - m, z - m), (x + m, z + m))
            if w[0].start >= w[0].stop or w[1].start >= w[1].stop:
                continue
            b = dict(x=np.float32(x), z=np.float32(z), yaw=yaw, hw=hw - round_, hd=hd - round_)
            np.maximum(best[w], round_ - box_dist(b, self.x[w[1]][None, :], self.z[w[0]][:, None]), out=best[w])
        return best


def inside(x, z, poly):
    x, z = np.asarray(x, float), np.asarray(z, float)
    out = np.zeros(x.shape, bool)
    for (xi, zi), (xj, zj) in zip(poly, np.roll(poly, 1, 0)):
        if zi == zj:
            continue
        out ^= ((zi > z) != (zj > z)) & (x < (xj - xi) * (z - zi) / (zj - zi) + xi)
    return out


def road_edge(x, z):
    """Signed distance to the nearest tarmac edge, positive on the tarmac."""
    best = np.full(np.shape(x), -1e9, np.float32)
    for lines, half in ((MAIN, MAIN_HALF), (SIDE + OUTER, SIDE_HALF)):
        for l in lines:
            best = np.maximum(best, half - line_dist(x, z, l)[0])
    best = np.maximum(best, MAIN_HALF - line_dist(x, z, CIRCUIT)[0])
    (cx, cz), inner, outer = CIRCLE
    r = np.hypot(np.asarray(x) - cx, np.asarray(z) - cz)
    ring = np.minimum(outer - r, r - inner)
    # The lane runs up to the circle's middle on the trace: the island cuts it.
    return np.where(r < outer, np.minimum(np.maximum(best, outer - r), r - inner), np.maximum(best, ring)).astype(np.float32)


def bridges():
    """Where a street crosses the stream it runs over a culvert: oriented boxes [x, z, yaw, hw, hd] of solid ground."""
    out = []
    for l, half in ((MAIN[0], MAIN_HALF),):
        for a, b in zip(l[:-1], l[1:]):
            for c, d in zip(STREAM_S[:-1], STREAM_S[1:]):
                u, v = b - a, d - c
                k = u[0] * v[1] - u[1] * v[0]
                if abs(k) < 1e-9:
                    continue
                t, s = ((c[0] - a[0]) * v[1] - (c[1] - a[1]) * v[0]) / k, ((c[0] - a[0]) * u[1] - (c[1] - a[1]) * u[0]) / k
                if 0 <= t <= 1 and 0 <= s <= 1:
                    x, z = a + u * t
                    out.append([round(float(x), 2), round(float(z), 2), round(float(np.arctan2(u[0], u[1])), 4), half + 1.6, 12.0])
    return out


BRIDGES = bridges()


def water_depth_t(x, z):
    """0 on the flat ground, 1 at the waterline and beyond: how far down a bank. Same as Water in src/sim/water.ts
    (which also keeps the streets dry over their culverts)."""
    stream = 1 + (STREAM_HALF - line_dist(x, z, STREAM_S)[0]) / STREAM_BANK
    pond = np.where(inside(x, z, POND_S), 1, 1 - line_dist(x, z, POND_S, True)[0] / POND_BANK)
    return np.clip(np.maximum(stream, pond), 0, 1)


def to_world(b, lx, lz):
    c, s = np.cos(b["yaw"]), np.sin(b["yaw"])
    return b["x"] + lx * c + lz * s, b["z"] - lx * s + lz * c


def box_dist(b, x, z):
    """Signed distance to an oriented box {x, z, yaw, hw, hd}: negative inside."""
    c, s = np.cos(b["yaw"]), np.sin(b["yaw"])
    dx, dz = np.asarray(x) - b["x"], np.asarray(z) - b["z"]
    u, v = np.abs(dx * c - dz * s) - b["hw"], np.abs(dx * s + dz * c) - b["hd"]
    return np.hypot(np.maximum(u, 0), np.maximum(v, 0)) + np.minimum(np.maximum(u, v), 0)
