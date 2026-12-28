"""The ground as one mesh: flat but for the pond and the stream, whose banks get their own finer points.

    blender -b --factory-startup -P art/basin.py      writes art/build/ground.npz
"""
import sys
from pathlib import Path

import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import zona as Z  # noqa: E402

x0, z0, w, d = Z.RECT
FAR = 3200.0


def height(x, z):
    """Same as waterCourse() in src/sim/water.ts."""
    p, q = np.asarray(x, np.float32), np.asarray(z, np.float32)
    t = Z.water_depth_t(p, q)
    pond = np.where(Z.inside(p, q, Z.POND_S), Z.line_dist(p, q, Z.POND_S, True)[0], 0)
    stream = Z.STREAM_HALF - Z.line_dist(p, q, Z.STREAM_S)[0]
    bed = np.maximum(np.clip(pond / 16, 0, 1) * 2.2, np.clip(stream / Z.STREAM_HALF, 0, 1) * 1.3)
    dry = np.zeros(p.shape, bool)
    for bx, bz, yaw, hw, hd in Z.BRIDGES:
        dry |= Z.box_dist(dict(x=bx, z=bz, yaw=yaw, hw=hw, hd=hd), p, q) < 0
    return np.where(dry, 0, np.where(t < 1, Z.WATER_Y * t**1.5, Z.WATER_Y - bed)), np.where(dry, 0, t)


g = Z.Raster(1 / 1.5, reach=14.0)
near = np.maximum(Z.STREAM_HALF + Z.STREAM_BANK + 1.5 - g.dist(Z.STREAM_S), np.where(g.inside(Z.POND_S), 9, Z.POND_BANK + 1.5 - g.dist(Z.POND_S, True)))
deep = np.maximum(Z.STREAM_HALF - 3.5 - g.dist(Z.STREAM_S), np.where(g.inside(Z.POND_S), g.dist(Z.POND_S, True) - 3, -9))
i, j = np.nonzero(near > 0)
keep = (deep[i, j] < 0) | ((i % 4 == 0) & (j % 4 == 0))
pts = [np.c_[g.x[j[keep]], g.z[i[keep]]]]
# Sharp points along the culvert's ends, where the bank stops at a wall.
for bx, bz, yaw, hw, hd in Z.BRIDGES:
    b = dict(x=bx, z=bz, yaw=yaw)
    u = np.linspace(-hd, hd, 33)
    for s in (-1, 1):
        for e in (-0.03, 0.03):
            pts.append(np.c_[Z.to_world(b, np.full(33, s * (hw + e)), u)])
coarse = np.stack(np.meshgrid(np.linspace(x0, x0 + w, 65), np.linspace(z0, z0 + d, 35)), -1).reshape(-1, 2)
a = np.clip(((coarse - [x0, z0]) / 1.5).astype(int), 0, [g.shape[1] - 1, g.shape[0] - 1])
pts.append(coarse[near[a[:, 1], a[:, 0]] < -3])
pts.append(np.array([(sx * FAR + (x0 + w / 2), sz * FAR + (z0 + d / 2)) for sx in (-1, -0.33, 0.33, 1) for sz in (-1, -0.33, 0.33, 1) if max(abs(sx), abs(sz)) == 1]))
p = np.unique(np.round(np.concatenate(pts), 3), axis=0)
v, _, f, *_ = delaunay_2d_cdt([Vector(q) for q in p], [], [], 0, 1e-4)
v = np.array([tuple(q) for q in v])
f = np.array([tuple(q) for q in f])
y, t = height(v[:, 0], v[:, 1])
e = 0.25
nx = (height(v[:, 0] - e, v[:, 1])[0] - height(v[:, 0] + e, v[:, 1])[0]) / (2 * e)
nz = (height(v[:, 0], v[:, 1] - e)[0] - height(v[:, 0], v[:, 1] + e)[0]) / (2 * e)
n = np.c_[nx, np.ones(len(v)), nz]
n /= np.linalg.norm(n, axis=1, keepdims=True)
a, b, c = (v[f[:, k]] for k in range(3))
turn = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]) > 0
f[turn] = f[turn][:, ::-1]  # facing up, with z pointing south
np.savez(HERE / "build/ground.npz", pos=np.c_[v[:, 0], y, v[:, 1]].astype(np.float32), nor=n.astype(np.float32), wet=t.astype(np.float32), tri=f.astype(np.int32))
print("GROUND", len(v), "points", len(f), "triangles, lowest", y.min().round(2))
