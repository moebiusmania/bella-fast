"""What the cars one can drive have in common: their materials, how meshes become arrays, their baked shade, their files."""
import json
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import light  # noqa: E402
import mesh  # noqa: E402

# colour (as painted, sRGB), roughness, metal, what it is: 1 lacquer, 2 headlamp, 3 tail lamp, 4 indicator, 5 chasing bulb,
# 6 glow of the hover ring. The shader knows them by their place in this list: add at the end.
LOOK = {
    "Paint": ("#ece7dc", 0.34, 0.0, 1), "Chrome": ("#eceef0", 0.1, 1.0, 0), "Mirror": ("#f2f4f6", 0.04, 1.0, 0), "Hubcap": ("#e4e6e6", 0.24, 0.3, 0),
    "Lamp": ("#fff3d2", 0.08, 0.0, 2), "TailLight": ("#e02a18", 0.12, 0.0, 3), "Indicator": ("#ff8a24", 0.14, 0.0, 4), "Reflector": ("#d8281c", 0.15, 0.0, 0),
    "Tire": ("#33333a", 0.86, 0.0, 0), "Rubber": ("#2b2b31", 0.8, 0.0, 0), "Black": ("#26262c", 0.8, 0.0, 0), "Bumper": ("#3a3b43", 0.62, 0.0, 0),
    "Plastic_Dark": ("#4a4a52", 0.48, 0.0, 0), "Plastic_Grey": ("#9a968f", 0.5, 0.0, 0), "Grille": ("#c9c6c0", 0.36, 0.2, 0), "Dash": ("#54525a", 0.6, 0.0, 0),
    "Gauge": ("#202126", 0.25, 0.0, 0), "Carpet": ("#5d5650", 0.95, 0.0, 0), "Headliner": ("#d9d3ca", 0.85, 0.0, 0), "Trim": ("#c9bfb2", 0.7, 0.0, 0),
    "Seat_Tan": ("#cf8a5c", 0.75, 0.0, 0), "Seat_Dark": ("#7a5038", 0.75, 0.0, 0), "Plate": ("#f4f1e6", 0.45, 0.0, 0), "Glass": ("#e2f0f2", 0.02, 0.0, 0),
    "Bulb_Coral": ("#ff6f5e", 0.12, 0.0, 5), "Bulb_Amber": ("#ffbe45", 0.12, 0.0, 5), "Bulb_Mint": ("#5fe0ae", 0.12, 0.0, 5), "Bulb_Sky": ("#5cb4ff", 0.12, 0.0, 5),
    "Emitter": ("#8ff5d0", 0.3, 0.0, 6), "Radar": ("#58d68f", 0.2, 0.0, 6), "Knob": ("#cf1f18", 0.12, 0.0, 0),
    "Skin": ("#86cc74", 0.46, 0.0, 0), "Eye": ("#0e0f14", 0.05, 0.0, 0), "Glint": ("#ffffff", 0.3, 0.0, 0), "Mouth": ("#3c7a45", 0.6, 0.0, 0),
    "Jersey": ("#f4c63a", 0.85, 0.0, 0), "Scarf": ("#d8352a", 0.8, 0.0, 0),
}
NAMES = list(LOOK)
game = lambda p: np.stack([-p[..., 1], p[..., 2], -p[..., 0]], -1)  # nose from -x to +z, up from z to y


def corners(ob, angle=38.0):
    """Vertices split wherever the surface has an edge."""
    me = ob.data
    if not me.has_custom_normals:
        me.set_sharp_from_angle(angle=np.radians(angle))
        me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
    me.calc_loop_triangles()
    v = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", v)
    n = np.empty(len(me.loops) * 3, np.float32)
    me.corner_normals.foreach_get("vector", n)
    t = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("loops", t)
    vi = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", vi)
    mi = np.empty(len(me.loop_triangles), np.int32)
    me.loop_triangles.foreach_get("material_index", mi)
    m = np.array([NAMES.index(s.material.name) for s in ob.material_slots])[mi]
    w = np.array(ob.matrix_world)
    p = v.reshape(-1, 3) @ w[:3, :3].T + w[:3, 3]
    q = n.reshape(-1, 3) @ np.linalg.inv(w[:3, :3])
    q /= np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-9)
    # Corner by corner. A few faces of the skin are inside out (the game draws fronts only, they would be holes), and slivers
    # leave some normals averaged across an edge: no corner leans further from its face than an edge allows.
    c = vi[t].reshape(-1, 3)
    f = np.cross(p[c[:, 1]] - p[c[:, 0]], p[c[:, 2]] - p[c[:, 0]])
    f /= np.maximum(np.linalg.norm(f, axis=1, keepdims=True), 1e-12)
    q = q[t].reshape(-1, 3, 3)
    wrong = (f * q.sum(1)).sum(1) < 0
    c[wrong], q[wrong], f[wrong] = c[wrong][:, ::-1], q[wrong][:, ::-1], -f[wrong]
    astray = ((q * f[:, None]).sum(2) < np.cos(np.radians(angle + 4))) & (np.abs(f).sum(1) > 0)[:, None]
    q[astray] = np.repeat(f[:, None], 3, 1)[astray]
    if wrong.any() or astray.any():
        print("CAR mended", ob.name, wrong.sum(), "faces", astray.sum(), "corners")
    c, q = c.ravel(), q.reshape(-1, 3)
    lm = np.repeat(m, 3)
    key = np.c_[c, np.round(q * 40).astype(int), lm]
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return game(p[c[first]]), game(q[first]), lm[first], inv.reshape(-1, 3)


def group(obs):
    pos, nor, mat, tri, base = [], [], [], [], 0
    for o in obs:
        p, n, m, t = corners(o)
        pos.append(p), nor.append(n), mat.append(m), tri.append(t + base)
        base += len(p)
    return [np.concatenate(a) for a in (pos, nor, mat, tri)]


def decimate(ob, ratio):
    """Fewer triangles. A GLB holds a vertex once per normal: weld first, or the pieces drift apart and tear."""
    m = bmesh.new()
    m.from_mesh(ob.data)
    bmesh.ops.remove_doubles(m, verts=m.verts, dist=1e-5)
    for f in m.faces:
        f.smooth = True
    m.to_mesh(ob.data)
    m.free()
    ob.modifiers.new("d", "DECIMATE").ratio = ratio
    ob.data.set_sharp_from_angle(angle=np.radians(38))
    n = ob.modifiers.new("n", "WEIGHTED_NORMAL")  # large panels stay flat, their rounded edges take the turn
    n.keep_sharp, n.weight = True, 80
    ob.data = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    ob.modifiers.clear()


def shade(parts, obs, glass):
    """How much sky and how much ground every vertex sees, with the car standing on open ground. Glass keeps out of it.
    Returns that for each part, and the empty that turned the scene (its nose is along -x) the way the arrays are."""
    floor = light.mesh_from("Floor", np.array([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], np.float32), np.array([(0, 1, 2), (0, 2, 3)]))
    floor.data.materials.append(light.flat("Black_", (0, 0, 0)))
    for n in glass:
        obs[n].hide_render = True
    for m in bpy.data.materials:  # an even, pale car: the shade is the paint's to colour
        if m.node_tree and m.name in LOOK:
            b = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
            for s in ("Metallic", "Coat Weight", "Transmission Weight"):
                b.inputs[s].default_value = 0
            for l in list(b.inputs["Base Color"].links):
                m.node_tree.links.remove(l)
            b.inputs["Base Color"].default_value = (*(light.hexlin(LOOK[m.name][0]) * 0.8), 1)
    order = [k for k in parts if k != "glass"]
    spans, at = {}, 0
    for k in order:
        spans[k] = (at, at + len(parts[k][0]))
        at += len(parts[k][0])
    pos = light.flip(np.concatenate([parts[k][0] for k in order]).astype(np.float32))
    nor = light.flip(np.concatenate([parts[k][1] for k in order]).astype(np.float32))
    tri = np.concatenate([parts[k][3] + spans[k][0] for k in order])
    root = bpy.data.objects.new("Turn", None)
    bpy.context.scene.collection.objects.link(root)
    for o in list(bpy.context.scene.objects):
        if o.parent is None and o not in (root, floor):
            o.parent = root
    root.rotation_euler = (0, 0, np.pi / 2)
    bpy.context.view_layer.update()
    light.sky(None)
    f = light.feelers(pos, nor, tri)
    light.bake(f, {"DIRECT", "INDIRECT"}, 256, "VERTEX_COLORS")
    up = light.read(f).mean(1)
    light.scene.world = None
    b = next(x for x in bpy.data.materials["Black_"].node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (1, 1, 1, 1), 1.0
    light.bake(f, {"DIRECT", "INDIRECT"}, 256, "VERTEX_COLORS")
    down = light.read(f).mean(1)
    seen, _ = light.settle(np.stack([up, down, up], 1), pos, nor, tri, 0.004)
    return {k: seen[spans[k][0]:spans[k][1], :2] if k in spans else np.tile([0.8, 0.5], (len(parts[k][0]), 1)) for k in parts}, root


COLORS = np.array([mesh.rgb(LOOK[n][0]) for n in NAMES])


def arrays(parts, seen, about):
    """The parts as art/pack.py wants them; those named in `about` around the point they turn on."""
    out = {}
    for k, (p, n, m, t) in parts.items():
        p = p - about.get(k, np.zeros(3))
        out |= {f"{k}/pos": p.astype(np.float32), f"{k}/nor": n.astype(np.float32), f"{k}/col": COLORS[m].astype(np.uint8), f"{k}/layer": m.astype(np.uint8), f"{k}/tri": t.astype(np.int32), f"{k}/shade": seen[k].astype(np.float32)}
        print("CAR", k, len(p), len(t))
    return out


def save(name, out, **spec):
    np.savez(HERE / f"build/{name}.npz", **out)
    put = lambda f, d: (HERE.parent / "src/render" / f).write_text(json.dumps(dict(note=f"Generated by art/{name}.py.") | d, indent=1))
    put(f"{name}.json", spec)
    put("materials.json", dict(note="Generated by art/hero.py.", materials=[dict(name=n, rough=LOOK[n][1], metal=LOOK[n][2], kind=LOOK[n][3]) for n in NAMES]))


def built(name, collection, turning):
    """All the way for a car that a script in models/ builds. `turning`: the parts that turn, and which objects they are."""
    light.start(128)
    with bpy.data.libraries.load(str(HERE.parent / f"models/{name}.blend")) as (_, wanted):
        wanted.collections = [collection]
    bpy.context.scene.collection.children.link(wanted.collections[0])
    bpy.context.view_layer.update()
    obs = {o.name: o for o in bpy.context.scene.objects if o.type == "MESH"}
    pivot = {n: game(np.array(obs[n].matrix_world.translation)).round(4).tolist() for n in turning.values()}
    glass = [n for n in obs if n.startswith("Glass")]
    parts = {"body": group([o for n, o in obs.items() if n not in glass + list(turning.values())]), "glass": group([obs[n] for n in glass])}
    parts |= {k: group([obs[n]]) for k, n in turning.items()}
    # The steering wheel turns square to its rim; the axis points away from the driver, so that right is clockwise.
    axis = np.linalg.eigh(np.cov(parts["steer"][0].T))[1][:, 0]
    axis = (axis * np.sign(axis[2])).round(4).tolist()
    for m in bpy.data.materials:  # its bulbs are lit in the model; in the game they shine by themselves
        if m.node_tree:
            next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Emission Strength"].default_value = 0
    seen, _ = shade(parts, obs, glass)
    save(name, arrays(parts, seen, {k: np.array(pivot[n]) for k, n in turning.items()}), pivots=pivot, steerAxis=axis)
