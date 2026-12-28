"""Mesh building in plain numpy: rounded shapes with paint, surface layer and metre UVs on every vertex.

Everything is in the game's axes (y up, metres). Big faces keep their own normals and the narrow bevels between
them blend from one to the next, so a box of 44 triangles catches light along its edges like a rounded one.
"""
import math

import numpy as np

from textures import LAYERS

LAYER = {k: i for i, k in enumerate(LAYERS)}


def rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float)


def shade(h, k):
    """Lighter (k > 1) or darker paint, as a new hex colour."""
    c = rgb(h) if isinstance(h, str) else np.asarray(h, float)
    c = c * k if k <= 1 else 255 - (255 - c) * (2 - k)
    return "#" + "".join(f"{int(np.clip(v, 0, 255)):02x}" for v in c)


def mix(a, b, t):
    return "#" + "".join(f"{int(v):02x}" for v in rgb(a) * (1 - t) + rgb(b) * t)


def turn(yaw=0.0, pitch=0.0, roll=0.0):
    """Yaw about y, then pitch about x, then roll about z (three.js 'YXZ')."""
    cy, sy, cx, sx, cz, sz = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch), math.cos(roll), math.sin(roll)
    return np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]) @ np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])


class Kit:
    """Collects shapes. `at()` moves the frame that following shapes are placed in."""

    def __init__(self):
        self.parts, self.count = [], 0
        self.stack = [(np.eye(3), np.zeros(3))]

    def at(self, x=0.0, y=0.0, z=0.0, yaw=0.0, pitch=0.0, roll=0.0):
        return _Frame(self, turn(yaw, pitch, roll), np.array([x, y, z], float))

    def add(self, pos, nor, uv, tris, color, layer="paint", glow=0):
        pos, nor, tris = np.asarray(pos, float), np.asarray(nor, float), np.asarray(tris, int)
        if not len(tris):
            return
        # Wind every triangle to face the way its normals point, whatever order it was listed in.
        a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
        flip = np.einsum("ij,ij->i", np.cross(b - a, c - a), nor[tris].sum(1)) < 0
        tris = np.where(flip[:, None], tris[:, [0, 2, 1]], tris)
        r, t = self.stack[-1]
        n = len(pos)
        col = np.broadcast_to(rgb(color) if isinstance(color, str) else np.asarray(color, float), (n, 3))
        lay = np.full(n, LAYER[layer] if isinstance(layer, str) else layer)
        self.parts.append((pos @ r.T + t, nor @ r.T, col, np.asarray(uv, float), lay, np.broadcast_to(glow, n), tris + self.count))
        self.count += n

    def arrays(self):
        """pos, normal, colour (sRGB bytes), uv, layer, glow, triangles."""
        if not self.parts:
            return None
        return [np.concatenate(p) for p in zip(*self.parts)]

    # ------------------------------------------------------------ shapes

    def box(self, w, h, d, x=0.0, y=0.0, z=0.0, color="#ffffff", layer="paint", r=0.05, div=0.0, yaw=0.0, pitch=0.0, roll=0.0, glow=0, spin=False, skip=""):
        """Rounded box standing on y, centred on x and z. `div` splits big faces for the baked light; `spin` turns the
        texture a quarter; `skip` leaves faces out ('b' = bottom, 't' = top)."""
        s = np.array([w, h, d], float)
        r = min(r, *(s * 0.49))
        half, n = s / 2, [1 if not div else max(1, math.ceil(v / div)) for v in s]
        pos, nor, uv, tris, ids, base = [], [], [], [], {}, 0
        for a in range(3):
            u, v = [(2, 1), (0, 2), (0, 1)][a]
            for sg in (-1, 1):
                gu, gv = np.meshgrid(np.linspace(-half[u] + r, half[u] - r, n[u] + 1), np.linspace(-half[v] + r, half[v] - r, n[v] + 1), indexing="ij")
                p = np.empty(gu.shape + (3,))
                p[..., a], p[..., u], p[..., v] = sg * half[a], gu, gv
                m = np.zeros_like(p)
                m[..., a] = sg
                t = np.stack([gu + half[u], gv + half[v]], -1)
                ids[a, sg] = np.arange(gu.size).reshape(gu.shape) + base
                base += gu.size
                pos.append(p.reshape(-1, 3)), nor.append(m.reshape(-1, 3)), uv.append((t[..., ::-1] if spin else t).reshape(-1, 2))
                if (a == 1 and sg < 0 and "b" in skip) or (a == 1 and sg > 0 and "t" in skip):
                    continue
                g = ids[a, sg]
                q = np.stack([g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]], -1).reshape(-1, 4)
                tris += [q[:, [0, 1, 2]], q[:, [0, 2, 3]]]

        def rim(a, sg, b, sb):
            """Vertices of face (a, sg) along its border towards side sb of axis b."""
            u, v = [(2, 1), (0, 2), (0, 1)][a]
            g = ids[a, sg]
            k = -1 if sb > 0 else 0
            return g[k, :] if b == u else g[:, k]

        for a, b in ((0, 1), (0, 2), (1, 2)):
            for sa in (-1, 1):
                for sb in (-1, 1):
                    if ("b" in skip and ((a == 1 and sa < 0) or (b == 1 and sb < 0))) or ("t" in skip and ((a == 1 and sa > 0) or (b == 1 and sb > 0))):
                        continue
                    p, q = rim(a, sa, b, sb), rim(b, sb, a, sa)
                    tris += [np.stack([p[:-1], p[1:], q[1:]], -1), np.stack([p[:-1], q[1:], q[:-1]], -1)]
        for sx in (-1, 1):
            for sy in (-1, 1):
                if (sy < 0 and "b" in skip) or (sy > 0 and "t" in skip):
                    continue
                for sz in (-1, 1):
                    k = lambda v: -1 if v > 0 else 0
                    tris.append([[ids[0, sx][k(sz), k(sy)], ids[1, sy][k(sx), k(sz)], ids[2, sz][k(sx), k(sy)]]])
        with self.at(x, y, z, yaw, pitch, roll):
            with self.at(0, h / 2, 0):
                self.add(np.concatenate(pos), np.concatenate(nor), np.concatenate(uv), np.concatenate(tris), color, layer, glow)

    def lathe(self, profile, x=0.0, y=0.0, z=0.0, color="#ffffff", layer="paint", seg=20, glow=0, soft=0.13, arc=(0, 2 * math.pi), yaw=0.0, pitch=0.0, roll=0.0, bands=None):
        """Turned shape: profile of (radius, height). Pieces shorter than `soft` are bevels and blend their neighbours."""
        p = np.asarray(profile, float)
        d = np.diff(p, axis=0)
        ln = np.hypot(d[:, 0], d[:, 1])
        fn = np.stack([d[:, 1], -d[:, 0]], -1) / np.maximum(ln, 1e-9)[:, None]
        a = np.linspace(*arc, seg + 1)
        ca, sa = np.cos(a), np.sin(a)
        with self.at(x, y, z, yaw, pitch, roll):
            run = 0.0
            for i in range(len(d)):
                if ln[i] < 1e-6:
                    continue
                n0 = n1 = fn[i]
                if ln[i] < soft:
                    n0 = fn[i - 1] if i > 0 else fn[i]
                    n1 = fn[i + 1] if i + 1 < len(d) else fn[i]
                rows = max(1, math.ceil(ln[i] / 2.6))
                pos, nor, uv = [], [], []
                for k in range(rows + 1):
                    t = k / rows
                    r_, y_ = p[i] + d[i] * t
                    m = n0 * (1 - t) + n1 * t
                    m = m / max(np.hypot(*m), 1e-9)
                    pos.append(np.stack([r_ * ca, np.full_like(ca, y_), r_ * sa], -1))
                    nor.append(np.stack([m[0] * ca, np.full_like(ca, m[1]), m[0] * sa], -1))
                    uv.append(np.stack([a * max(p[i][0], p[i + 1][0]), np.full_like(a, run + ln[i] * t)], -1))
                run += ln[i]
                g = np.arange((rows + 1) * (seg + 1)).reshape(rows + 1, seg + 1)
                q = np.stack([g[:-1, :-1], g[:-1, 1:], g[1:, 1:], g[1:, :-1]], -1).reshape(-1, 4)
                tr = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
                pos = np.concatenate(pos)
                area = np.linalg.norm(np.cross(pos[tr[:, 1]] - pos[tr[:, 0]], pos[tr[:, 2]] - pos[tr[:, 0]]), axis=1)
                self.add(pos, np.concatenate(nor), np.concatenate(uv), tr[area > 1e-9], bands[i] if bands else color, layer, glow)

    def cyl(self, r, h, x=0.0, y=0.0, z=0.0, color="#ffffff", layer="paint", seg=16, bevel=0.04, top=None, **kw):
        t = r if top is None else top
        b = min(bevel, h * 0.4, r * 0.6)
        self.lathe([(0, 0), (r - b, 0), (r, b), (t, h - b), (t - b, h), (0, h)], x, y, z, color, layer, seg, **kw)

    def ball(self, r, x=0.0, y=0.0, z=0.0, color="#ffffff", layer="paint", seg=14, rings=8, squash=1.0, glow=0):
        th = np.linspace(-math.pi / 2, math.pi / 2, rings + 1)
        a = np.linspace(0, 2 * math.pi, seg + 1)
        n = np.stack([np.outer(np.cos(th), np.cos(a)), np.outer(np.sin(th), np.ones_like(a)), np.outer(np.cos(th), np.sin(a))], -1)
        g = np.arange((rings + 1) * (seg + 1)).reshape(rings + 1, seg + 1)
        q = np.stack([g[:-1, :-1], g[:-1, 1:], g[1:, 1:], g[1:, :-1]], -1).reshape(-1, 4)
        with self.at(x, y, z):
            m = n / np.array([1, squash, 1])
            self.add((n * [r, r * squash, r]).reshape(-1, 3), (m / np.linalg.norm(m, axis=-1, keepdims=True)).reshape(-1, 3), np.stack(np.meshgrid(a * r, th * r), -1).reshape(-1, 2), np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]), color, layer, glow)

    def tube(self, points, r, color="#ffffff", layer="paint", sides=8, closed=False, glow=0):
        """Round bar along a path."""
        p = np.asarray(points, float)
        t = np.gradient(p, axis=0) if not closed else np.roll(p, -1, 0) - np.roll(p, 1, 0)
        t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
        up = np.where(np.abs(t[:, 1:2]) > 0.95, [[1.0, 0, 0]], [[0, 1.0, 0]])
        a = np.cross(t, up)
        a /= np.linalg.norm(a, axis=1, keepdims=True)
        b = np.cross(a, t)
        th = np.linspace(0, 2 * math.pi, sides + 1)
        n = a[:, None] * np.cos(th)[None, :, None] + b[:, None] * np.sin(th)[None, :, None]
        pos = p[:, None] + n * r
        run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        uv = np.stack(np.broadcast_arrays(th[None] * r, run[:, None]), -1)
        g = np.arange(len(p) * (sides + 1)).reshape(len(p), sides + 1)
        if closed:
            g = np.vstack([g, g[:1]])
        q = np.stack([g[:-1, :-1], g[:-1, 1:], g[1:, 1:], g[1:, :-1]], -1).reshape(-1, 4)
        self.add(pos.reshape(-1, 3), n.reshape(-1, 3), uv.reshape(-1, 2), np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]), color, layer, glow)

    def quad(self, a, b, c, d, color="#ffffff", layer="paint", glow=0, uv=None, div=0.0):
        """Flat patch a-b-c-d; its normal follows (b-a) x (d-a)."""
        a, b, c, d = (np.asarray(v, float) for v in (a, b, c, d))
        n = np.cross(b - a, d - a)
        n /= np.linalg.norm(n)
        lu, lv = np.linalg.norm(b - a), np.linalg.norm(d - a)
        nu, nv = (max(1, math.ceil(l / div)) if div else 1 for l in (lu, lv))
        s, t = (v[..., None] for v in np.meshgrid(np.linspace(0, 1, nu + 1), np.linspace(0, 1, nv + 1)))
        pos = (a * (1 - s) + b * s) * (1 - t) + (d * (1 - s) + c * s) * t
        g = np.arange((nu + 1) * (nv + 1)).reshape(nv + 1, nu + 1)
        q = np.stack([g[:-1, :-1], g[:-1, 1:], g[1:, 1:], g[1:, :-1]], -1).reshape(-1, 4)
        u0, v0 = (0, 0) if uv is None else uv
        self.add(pos.reshape(-1, 3), np.broadcast_to(n, (pos.size // 3, 3)), np.concatenate([u0 + s * lu, v0 + t * lv], -1).reshape(-1, 2), np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]), color, layer, glow)

    def ring(self, w, h, t, depth, x=0.0, y=0.0, z=0.0, color="#ffffff", layer="paint", bevel=0.02):
        """Picture frame on a wall facing +z: outer size w x h, bars t wide, standing `depth` proud of z."""
        out = [(-w / 2, 0), (w / 2, 0), (w / 2, h), (-w / 2, h)]
        inn = [(-w / 2 + t, t), (w / 2 - t, t), (w / 2 - t, h - t), (-w / 2 + t, h - t)]
        grow = lambda p, k: [(px + (k if px > 0 else -k), py + (k if py > h / 2 else -k)) for px, py in p]
        prof = [(out, 0.0, "o"), (out, depth - bevel, "o"), (grow(out, -bevel), depth, "f"), (grow(inn, bevel), depth, "f"), (inn, depth - bevel, "i"), (inn, 0.0, "i")]
        pos, nor, uv, tris = [], [], [], []
        for k in range(4):
            m = (k + 1) % 4
            e = np.array(out[m]) - np.array(out[k])
            e = e / np.hypot(*e)
            side = np.array([e[1], -e[0], 0.0])
            base = len(pos)
            for pts, dz, face in prof:
                n = np.array([0, 0, 1.0]) if face == "f" else side if face == "o" else -side
                for px, py in (pts[k], pts[m]):
                    pos.append((px, py, dz)), nor.append(n), uv.append((px * e[0] + py * e[1], dz + px * e[1] - py * e[0]))
            for s in range(5):
                a = base + 2 * s
                tris += [(a, a + 1, a + 3), (a, a + 3, a + 2)]
        with self.at(x, y, z):
            self.add(pos, nor, uv, tris, color, layer)

    def extrude(self, outline, depth, x=0.0, y=0.0, z=0.0, yaw=0.0, color="#ffffff", layer="paint", caps=True):
        """Convex outline in the xy plane pushed along +z by depth."""
        o = np.asarray(outline, float)
        n = len(o)
        with self.at(x, y, z, yaw):
            for i in range(n):
                a, b = o[i], o[(i + 1) % n]
                self.quad((*a, 0), (*b, 0), (*b, depth), (*a, depth), color, layer)
                pos, m = self.parts[-1][0], self.parts[-1][1]
                # Outwards is away from the middle.
                r, t = self.stack[-1]
                mid = r @ np.array([*o.mean(0), depth / 2]) + t
                if np.dot(m[0], pos.mean(0) - mid) < 0:
                    p = list(self.parts[-1])
                    p[1], p[6] = -m, p[6][:, [0, 2, 1]]
                    self.parts[-1] = tuple(p)
            if caps:
                for zc, s in ((0, -1), (depth, 1)):
                    self.add(np.c_[o, np.full(n, zc)], np.tile([0, 0, s], (n, 1)), o, [(0, i, i + 1) for i in range(1, n - 1)], color, layer)


class _Frame:
    def __init__(self, kit, r, t):
        self.kit, self.r, self.t = kit, r, t

    def __enter__(self):
        r, t = self.kit.stack[-1]
        self.kit.stack.append((r @ self.r, r @ self.t + t))
        return self.kit

    def __exit__(self, *_):
        self.kit.stack.pop()
