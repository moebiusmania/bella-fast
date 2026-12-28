"""Cleans up the three tree models: same shapes, closed smooth skin, fresh paint after the concept art, three sizes of detail.

    blender -b --factory-startup -P art/trees.py [-- preview.png]      writes art/build/trees.npz
"""
import math
import sys
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector, kdtree, noise

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from mesh import LAYER, rgb  # noqa: E402

ROOT = HERE.parent
# height in metres, voxel, triangles of the three sizes of detail, leaves from dark to light, bark
KINDS = {
    "plane": dict(h=12.0, voxel=0.11, tris=(15000, 2600, 420), leaf=("#47803f", "#74a856", "#9cc870"), split=0.40),
    "poplar": dict(h=20.0, voxel=0.13, tris=(11000, 2000, 340), leaf=("#588f40", "#86b653", "#b4d272"), split=0.19),
    "willow": dict(h=9.0, voxel=0.075, tris=(16000, 2800, 460), leaf=("#8ba45a", "#b9c677", "#dfdc97"), split=0.0),
}


def load(kind, height):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.import_scene.gltf(filepath=str(ROOT / f"models/trees/{kind}.glb"))
    ob = next(o for o in bpy.context.scene.objects if o.type == "MESH")
    me = ob.data
    me.transform(ob.matrix_world)
    ob.parent, ob.matrix_world = None, ((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))
    v = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", v)
    v = v.reshape(-1, 3)
    foot = v[v[:, 2] < v[:, 2].min() + 0.06 * np.ptp(v[:, 2])]
    v = (v - [foot[:, 0].mean(), foot[:, 1].mean(), v[:, 2].min()]) * (height / np.ptp(v[:, 2]))
    me.vertices.foreach_set("co", v.astype(np.float32).ravel())
    # The old picture still tells wood from leaf.
    img = next(i for i in bpy.data.images if i.size[0] > 0)
    px = np.empty(len(img.pixels), np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(img.size[1], img.size[0], 4)
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers[0].data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2) % 1
    li = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", li)
    c = px[(uv[:, 1] * (img.size[1] - 1)).astype(int), (uv[:, 0] * (img.size[0] - 1)).astype(int), :3]
    col = np.zeros((len(v), 3))
    col[li] = c
    me.update()
    return ob, v, col


def arrays(me):
    me.calc_loop_triangles()
    v = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", v)
    t = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", t)
    n = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("normal", n)
    return v.reshape(-1, 3), t.reshape(-1, 3), n.reshape(-1, 3)


def shrink(ob, tris):
    dg = bpy.context.evaluated_depsgraph_get()
    d = ob.modifiers.new("d", "DECIMATE")
    d.show_viewport = False
    dg.update()
    now = ob.evaluated_get(dg).data
    now.calc_loop_triangles()
    d.ratio, d.show_viewport = min(1, tris / len(now.loop_triangles)), True
    dg.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.remove(d)
    return me


def drop_crumbs(me):
    """Bubbles inside the crown and stray crumbs: nobody sees them, and they keep the small sizes from getting small."""
    bm = bmesh.new()
    bm.from_mesh(me)
    seen, parts = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        stack, part = [f], []
        seen.add(f.index)
        while stack:
            g = stack.pop()
            part.append(g)
            for e in g.edges:
                for q in e.link_faces:
                    if q.index not in seen:
                        seen.add(q.index)
                        stack.append(q)
        parts.append(part)
    big = max(len(p) for p in parts)
    volume = lambda p: sum(f.calc_area() * f.calc_center_median().dot(f.normal) for f in p) / 3
    gone = [f for p in parts if len(p) < 0.012 * big or volume(p) < 0 for f in p]
    print("TREE pieces", len(parts), "kept", len(parts) - sum(len(p) < 0.012 * big or volume(p) < 0 for p in parts))
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(me)
    bm.free()


def balloons(me, k):
    """The plane's crown lost its clumps to the old scan: puff them up again, like the concept's."""
    v, _, n = arrays(me)
    r, y = np.hypot(v[:, 0], v[:, 1]), v[:, 2] / k["h"]
    crown = ease(y, 0.36, 0.46) * ease(n[:, 2] * 0.5 + r / (0.25 * k["h"]), 0.35, 0.9)
    rng = np.random.default_rng(5)
    pick, left = [], np.flatnonzero(crown > 0.5)
    rng.shuffle(left)
    size = rng.uniform(0.95, 1.7, len(left))
    for i, q in zip(left, size):  # centres of the clumps, spread over the crown
        if all(np.linalg.norm(v[i] - v[j]) > 0.62 * (q + z) for j, z in pick):
            pick.append((i, q))
    c, s = v[[i for i, _ in pick]], np.array([z for _, z in pick])
    d = np.min(np.linalg.norm(v[:, None] - c[None], axis=2) / s[None], axis=1)
    puff = np.sqrt(np.clip(1 - (np.clip(d, 0, 0.98)) ** 2, 0, 1)) * 0.75 - 0.2
    me.vertices.foreach_set("co", (v + n * (puff * crown)[:, None]).astype(np.float32).ravel())
    me.update()
    print("TREE clumps", len(pick))


def ease(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def paint(kind, k, v, n, wood):
    """Leaves run from deep green inside and below to sunny tips; every clump leans to its own tone."""
    lo, mid, hi = (rgb(c) for c in k["leaf"])
    h = k["h"]
    y = v[:, 2] / h
    r = np.hypot(v[:, 0], v[:, 1])
    top = ease(0.55 * n[:, 2] + 0.9 * (y - 0.5) + 0.25 * r / r.max(), -0.45, 0.85)[:, None]
    leaf = np.where(top < 0.5, lo + (mid - lo) * top * 2, mid + (hi - mid) * (top * 2 - 1))
    own = np.array([noise.noise(Vector(p * (0.55, 0.55, 0.45)) + Vector((7, 3, 1))) for p in v])[:, None]
    leaf = leaf * (1 + 0.16 * own) + np.array([26, 6, -14]) * np.clip(own, 0, 1)
    if kind == "willow":  # long tresses turn straw yellow at the ends
        leaf += (rgb("#efe08c") - leaf) * (ease(-y, -0.55, -0.2)[:, None] * 0.6)
    if kind == "plane":  # its camouflage is a picture of its own
        bark = np.tile(rgb("#efe6d0"), (len(v), 1))
        up = ease(v[:, 2], 3.2, 5.2)[:, None]
        bark = bark * (1 - up) + rgb("#9a6d50") * up
    elif kind == "poplar":
        bark = np.tile(rgb("#cfc8bb"), (len(v), 1)) * (0.94 + 0.08 * own)
    else:
        bark = np.tile(rgb("#93735a"), (len(v), 1)) * (0.95 + 0.12 * np.sin(np.arctan2(v[:, 1], v[:, 0]) * 9)[:, None] * 0.6)
    return np.clip(leaf * (1 - wood[:, None]) + bark * wood[:, None], 0, 255)


def finish(kind, k, v, t, n, wood):
    """Split along the axes for the leaf picture's sake, and into the game's axes."""
    col = paint(kind, k, v, n, wood)
    fn = np.abs(np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]))
    axis = np.argmax(fn * [1, 1, 0.85], 1)
    key = t + axis[:, None] * len(v)
    ids, tri = np.unique(key, return_inverse=True)
    vi, ax = ids % len(v), ids // len(v)
    p = v[vi]
    uv = np.where((ax == 0)[:, None], p[:, [1, 2]], np.where((ax == 1)[:, None], p[:, [0, 2]], p[:, [0, 1]]))
    flip = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype(np.float32)
    # 'glow' carries how much a point sways: leaves far from the trunk the most.
    sway = np.clip((v[:, 2] / k["h"]) * 0.6 + np.hypot(v[:, 0], v[:, 1]) / 8, 0, 1) * (1 - wood)
    return dict(pos=flip(p), nor=flip(n[vi]), col=col[vi].round().astype(np.uint8), uv=uv.astype(np.float32), layer=np.where(wood[vi] > 0.5, LAYER["camo" if kind == "plane" else "bark"], LAYER["leaf"]).astype(np.uint8),
                glow=(sway[vi] * 255).astype(np.uint8), tri=tri.reshape(-1, 3).astype(np.int32), small=np.zeros(len(t), bool))


out = {}
for kind, k in KINDS.items():
    ob, v0, c0 = load(kind, k["h"])
    tree = kdtree.KDTree(len(v0))
    for i, p in enumerate(v0):
        tree.insert(p, i)
    tree.balance()
    green = (c0[:, 1] - 0.5 * (c0[:, 0] + c0[:, 2])) / np.maximum(c0.max(1), 0.05)
    bm = bmesh.new()  # the file splits its vertices along texture seams: close the skin again
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.004 * k["h"] / 10)
    bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    print("TREE", kind, "open edges", sum(not e.is_manifold for e in bm.edges), "of", len(bm.edges))
    bm.to_mesh(ob.data)
    bm.free()
    m = ob.modifiers.new("r", "REMESH")
    m.mode, m.voxel_size, m.use_smooth_shade = "VOXEL", k["voxel"], True
    s = ob.modifiers.new("s", "SMOOTH")
    s.factor, s.iterations = 0.5, 9 if kind != "willow" else 5
    dg = bpy.context.evaluated_depsgraph_get()
    clean = bpy.data.objects.new(kind, bpy.data.meshes.new_from_object(ob.evaluated_get(dg)))
    bpy.context.scene.collection.objects.link(clean)
    bpy.data.objects.remove(ob)
    drop_crumbs(clean.data)
    if kind == "plane":
        balloons(clean.data, k)
    for level, tris in enumerate(k["tris"]):
        if level == 2:  # from afar only the outline counts: melt the clumps together first
            m = clean.modifiers.new("r", "REMESH")
            m.mode, m.voxel_size = "VOXEL", 0.05 * k["h"] if kind != "poplar" else 0.03 * k["h"]
            q = clean.modifiers.new("s", "SMOOTH")
            q.factor, q.iterations = 0.5, 3
        me = shrink(clean, tris)
        v, t, n = arrays(me)
        if level == 2:  # melting ate the foot of the trunk
            v[v[:, 2] < 0.1 * k["h"], 2] = -0.4
        r, y = np.hypot(v[:, 0], v[:, 1]), v[:, 2] / k["h"]
        g = np.array([np.mean([green[i] for _, i, _ in tree.find_n(p, 5)]) for p in v])
        if kind == "willow":
            wood = ((r < 0.115 * k["h"] + 0.2 * np.clip(0.12 - y, 0, 1) * k["h"]) & (y < 0.5)).astype(float)
        else:
            cone = r < (0.12 if kind == "plane" else 0.05) * k["h"] + np.clip(y - 0.2, 0, 1) * k["h"] * (0.9 if kind == "plane" else 0.0)
            wood = ((y < k["split"]) & cone).astype(float)
            if kind == "plane":
                wood = np.where((y > 0.3) & (g > 0.12) & (n[:, 2] < -0.3) & (r > 0.16 * k["h"]), 0, wood)
        for key, a in finish(kind, k, v, t, n, wood).items():
            out[f"{kind}{level}/{key}"] = a
        print("TREE", kind, level, len(v), len(t), "wood", round(float(wood.mean()), 3))
np.savez(HERE / "build/trees.npz", **out)

if "--" in sys.argv:
    import light
    light.start(64)
    x = -26.0
    for kind in KINDS:
        for level in range(3):
            a = {q: out[f"{kind}{level}/{q}"] for q in ("pos", "nor", "col", "tri", "glow")}
            ob = light.mesh_from(kind, light.flip(a["pos"]) + [x, level * 0.0, 0], a["tri"], light.lin(a["col"] / 255), None, None, light.flip(a["nor"]))
            m = bpy.data.materials.get("Tree") or light.paint("Tree")
            ob.data.materials.append(m)
            x += {"plane": 11, "poplar": 5.5, "willow": 9.5}[kind] * (0.62 if level else 1)
    g = light.mesh_from("G", np.array([(-400, -400, 0), (400, -400, 0), (400, 400, 0), (-400, 400, 0)], np.float32), np.array([(0, 1, 2), (0, 2, 3)]))
    g.data.materials.append(light.flat("G", light.hexlin("#8fbb5e")))
    light.sky("day"), light.sun("day")
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    cam.data.lens, cam.location = 34, (4, -58, 6)
    cam.rotation_euler = (math.radians(92.5), 0, 0)
    sc = bpy.context.scene
    sc.collection.objects.link(cam)
    sc.camera, sc.cycles.use_denoising = cam, True
    sc.render.resolution_x, sc.render.resolution_y, sc.render.filepath = 1500, 620, sys.argv[-1]
    bpy.ops.render.render(write_still=True)
