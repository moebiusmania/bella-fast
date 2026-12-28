"""Balloon clouds like the ones in the concept paintings: heaps of balls melted into one skin, flat underneath.

    blender -b --factory-startup -P art/clouds.py      writes art/build/clouds.npz
"""
import math
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import light  # noqa: E402

light.start(64)
out = {}
for c in range(5):
    rnd = np.random.default_rng(40 + c)
    long = [1.0, 1.5, 0.75, 1.9, 1.2][c]
    balls = []
    for i in range(int(9 + 6 * long)):
        t = rnd.uniform(-1, 1)
        r = (0.2 + 0.24 * rnd.random()) * (1 - 0.55 * abs(t) ** 1.5)
        balls.append((t * long, rnd.uniform(-0.22, 0.22) * (1 - abs(t)), r * 0.75, r))
    for i in range(3):  # the towers
        t = rnd.uniform(-0.35, 0.35)
        balls.append((t * long, rnd.uniform(-0.1, 0.1), 0.34 + 0.16 * rnd.random(), 0.3 + 0.1 * rnd.random()))
    me = bpy.data.meshes.new("Cloud")
    ob = bpy.data.objects.new("Cloud", me)
    bpy.context.scene.collection.objects.link(ob)
    import bmesh

    bm = bmesh.new()
    for x, y, z, r in balls:
        v = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=r)["verts"]
        for q in v:
            q.co.x += x
            q.co.y += y
            q.co.z += z
            if q.co.z < 0.02:
                q.co.z = 0.02 + (q.co.z - 0.02) * 0.25
    bm.to_mesh(me)
    bm.free()
    for kind, kw in (("REMESH", dict(mode="VOXEL", voxel_size=0.028)), ("SMOOTH", dict(factor=0.6, iterations=5)), ("DECIMATE", dict(ratio=0.3))):
        m = ob.modifiers.new(kind, kind)
        for k, v in kw.items():
            setattr(m, k, v)
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    me.calc_loop_triangles()
    p = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", p)
    n = np.empty(len(me.vertices) * 3, np.float32)
    me.vertex_normals.foreach_get("vector", n)
    t = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", t)
    p, n, t = (a.reshape(-1, 3) for a in (p, n, t))
    # How deep between its neighbours a point lies: creases go soft and blue.
    near = np.zeros(len(p))
    for x, y, z, r in balls:
        near += np.clip(1.25 - np.linalg.norm(p + n * 0.09 - (x, y, z), axis=1) / r, 0, 0.5)
    open_ = np.clip(1 - near, 0.15, 1)
    yup = lambda a: a[:, [0, 2, 1]] * (1, 1, -1)
    q, m = yup(p).astype(np.float32), yup(n).astype(np.float32)
    out |= {f"cloud{c}/pos": q, f"cloud{c}/nor": m, f"cloud{c}/col": np.full((len(p), 3), 255, np.uint8), f"cloud{c}/layer": np.zeros(len(p), np.uint8),
            f"cloud{c}/shade": np.c_[open_, np.clip(q[:, 1] / q[:, 1].max(), 0, 1)].astype(np.float32), f"cloud{c}/tri": t}
    print("ART cloud", c, len(p), len(t), q.min(0).round(2), q.max(0).round(2))
    bpy.data.objects.remove(ob)
np.savez(HERE / "build/clouds.npz", **out)
