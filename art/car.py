"""Makes the game's car from the exported model: the same shape with a quarter of the triangles, plates, baked shade.

    blender -b --factory-startup -P art/car.py [-- preview.png]      writes art/build/car.npz and src/render/car.json
"""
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
import signs  # noqa: E402

# colour (as painted, sRGB), roughness, metal, what it is: 1 lacquer, 2 headlamp, 3 tail lamp, 4 indicator
LOOK = {
    "Paint": ("#ece7dc", 0.34, 0.0, 1), "Chrome": ("#eceef0", 0.1, 1.0, 0), "Mirror": ("#f2f4f6", 0.04, 1.0, 0), "Hubcap": ("#e4e6e6", 0.24, 0.3, 0),
    "Lamp": ("#fff3d2", 0.08, 0.0, 2), "TailLight": ("#e02a18", 0.12, 0.0, 3), "Indicator": ("#ff8a24", 0.14, 0.0, 4), "Reflector": ("#d8281c", 0.15, 0.0, 0),
    "Tire": ("#33333a", 0.86, 0.0, 0), "Rubber": ("#2b2b31", 0.8, 0.0, 0), "Black": ("#26262c", 0.8, 0.0, 0), "Bumper": ("#3a3b43", 0.62, 0.0, 0),
    "Plastic_Dark": ("#4a4a52", 0.48, 0.0, 0), "Plastic_Grey": ("#9a968f", 0.5, 0.0, 0), "Grille": ("#c9c6c0", 0.36, 0.2, 0), "Dash": ("#54525a", 0.6, 0.0, 0),
    "Gauge": ("#202126", 0.25, 0.0, 0), "Carpet": ("#5d5650", 0.95, 0.0, 0), "Headliner": ("#d9d3ca", 0.85, 0.0, 0), "Trim": ("#c9bfb2", 0.7, 0.0, 0),
    "Seat_Tan": ("#cf8a5c", 0.75, 0.0, 0), "Seat_Dark": ("#7a5038", 0.75, 0.0, 0), "Plate": ("#f4f1e6", 0.45, 0.0, 0), "Glass": ("#e2f0f2", 0.02, 0.0, 0),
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


light.start(128)
bpy.ops.import_scene.gltf(filepath=str(HERE.parent / "models/car1.glb"))
obs = {o.name: o for o in bpy.context.scene.objects if o.type == "MESH"}
pivot = {n: game(np.array(o.matrix_world.translation)).round(4).tolist() for n, o in obs.items() if n.startswith("Wheel") or n == "Steering_Wheel"}
decimate(obs["Body"], 0.25)
decimate(obs["Glass_windshield"], 0.35)
# The wheel in the driver's hands turns about its own middle, square to its rim.
p = group([obs["Steering_Wheel"]])[0]
pivot["Steering_Wheel"] = ((p.min(0) + p.max(0)) / 2).round(4).tolist()
axis = np.linalg.eigh(np.cov(p.T))[1][:, 0]
axis = (axis * -np.sign(axis[2])).round(4).tolist()
wheels = [n for n in obs if n.startswith("Wheel")]
glass = [n for n in obs if n.startswith("Glass")]
rest = [n for n in obs if n not in wheels + glass + ["Steering_Wheel"]]
parts = {"body": group([obs[n] for n in rest]), "glass": group([obs[n] for n in glass]), "steer": group([obs["Steering_Wheel"]])}
for n in wheels:
    parts[n[6:].lower()] = group([obs[n]])

# Number plates: Pavia, the year of the first model.
for n in ("Front_Plate", "Rear_Plate"):
    p = group([obs[n]])[0]
    lo, hi = p.min(0), p.max(0)
    front = n == "Front_Plate"
    k = mesh.Kit()
    with k.at((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, hi[2] if front else lo[2], 0 if front else np.pi):
        signs.letters(k, "PV 1983", 0, 0, 0.0, (hi[0] - lo[0]) * 0.84, (hi[1] - lo[1]) * 0.6, "#26262c", font=3, depth=0.004)
    a = k.arrays()
    b = parts["body"]
    parts["body"] = [np.concatenate([b[0], a[0]]), np.concatenate([b[1], a[1]]), np.concatenate([b[2], np.full(len(a[0]), NAMES.index("Black"))]), np.concatenate([b[3], a[6] + len(b[0])])]
    print("CAR plate", n, lo.round(2), hi.round(2))

# Liners in the wheel arches: without them one looks right through the car.
k = mesh.Kit()
for w in ("Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR"):
    x, y, z = pivot[w]
    s, a, r, x0, x1 = np.sign(x), np.linspace(-0.35, np.pi + 0.35, 15), 0.385, abs(x) - 0.17, abs(x) + 0.085
    c, h = z + r * np.cos(a), y + 0.02 + r * np.sin(a)
    for i in range(14):
        n = -np.array([0, np.sin((a[i] + a[i + 1]) / 2), np.cos((a[i] + a[i + 1]) / 2)])
        k.add([(s * x0, h[i], c[i]), (s * x1, h[i], c[i]), (s * x1, h[i + 1], c[i + 1]), (s * x0, h[i + 1], c[i + 1])], [n] * 4, np.zeros((4, 2)), [(0, 1, 2), (0, 2, 3)], "#26262c")
        k.add([(s * x0, y, z), (s * x0, h[i], c[i]), (s * x0, h[i + 1], c[i + 1])], [(s, 0, 0)] * 3, np.zeros((3, 2)), [(0, 1, 2)], "#26262c")
a = k.arrays()
b = parts["body"]
parts["body"] = [np.concatenate([b[0], a[0]]), np.concatenate([b[1], a[1]]), np.concatenate([b[2], np.full(len(a[0]), NAMES.index("Black"))]), np.concatenate([b[3], a[6] + len(b[0])])]

# A dark lining behind the slots of the doors: they should read as lines, not as light from the other side.
k = mesh.Kit()
for s in (-1, 1):
    for z0, z1, y0, y1 in ((0.5, 0.68, 0.36, 1.0), (-0.68, -0.54, 0.36, 1.0), (-0.68, 0.68, 0.34, 0.46)):
        k.add([(s * 0.752, y0, z0), (s * 0.752, y0, z1), (s * 0.752, y1, z1), (s * 0.752, y1, z0)], [(s, 0, 0)] * 4, np.zeros((4, 2)), [(0, 2, 1), (0, 3, 2)] if s > 0 else [(0, 1, 2), (0, 2, 3)], "#26262c")
a = k.arrays()
b = parts["body"]
parts["body"] = [np.concatenate([b[0], a[0]]), np.concatenate([b[1], a[1]]), np.concatenate([b[2], np.full(len(a[0]), NAMES.index("Black"))]), np.concatenate([b[3], a[6] + len(b[0])])]

# Shade: how much sky and how much ground every vertex sees, with the car standing on open ground.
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
# The scene still stands with its nose along -x: turn it as the arrays were.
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
shade, _ = light.settle(np.stack([up, down, up], 1), pos, nor, tri, 0.004)

out, col = {}, np.array([mesh.rgb(LOOK[n][0]) for n in NAMES])
for k, (p, n, m, t) in parts.items():
    s = shade[spans[k][0]:spans[k][1], :2] if k in spans else np.tile([0.8, 0.5], (len(p), 1))
    if k in pivot or "Wheel_" + k.upper() in pivot or k == "steer":
        p = p - pivot["Steering_Wheel" if k == "steer" else "Wheel_" + k.upper()]
    out |= {f"{k}/pos": p.astype(np.float32), f"{k}/nor": n.astype(np.float32), f"{k}/col": col[m].astype(np.uint8), f"{k}/layer": m.astype(np.uint8), f"{k}/tri": t.astype(np.int32), f"{k}/shade": s.astype(np.float32)}
    print("CAR", k, len(p), len(t))

# The little brothers parked about town: one simple piece, painted by the copy.
low = []
for n in rest + wheels + glass:
    if n in ("Body",) or n.startswith(("Wheel", "Flare", "Headlight_Lens", "Grille_Back", "Grille_Frame", "TailLight", "Front_Bumper", "Rear_Bumper", "Mirror_Housing", "Indicator", "Glass")):
        o = obs[n]
        o.parent, w = None, o.matrix_world.copy()
        o.matrix_world = w
        decimate(o, 0.05 if n == "Body" else 0.16 if n.startswith("Wheel") else 0.25)
        low.append(o)
root.rotation_euler = (0, 0, 0)
bpy.context.view_layer.update()
for o in low:
    o.matrix_world = root.matrix_world @ o.matrix_world
from mathutils import Matrix  # noqa: E402
for o in low:
    o.matrix_world = Matrix.Rotation(-np.pi / 2, 4, "Z") @ o.matrix_world
bpy.context.view_layer.update()
p, n, m, t = group(low)
c = col[m].copy()
tint = m == NAMES.index("Paint")
c[tint] = 255
pane = m == NAMES.index("Glass")
c[pane] = mesh.rgb("#3d5a6b")
out |= {"low/pos": p.astype(np.float32), "low/nor": n.astype(np.float32), "low/col": c.astype(np.uint8), "low/uv": p[:, [0, 1]].astype(np.float32), "low/layer": np.where(pane, mesh.LAYER["glass"], 0).astype(np.uint8), "low/glow": tint.astype(np.uint8), "low/tri": t.astype(np.int32), "low/small": np.zeros(len(t), bool)}
print("CAR low", len(p), len(t), p.min(0).round(2), p.max(0).round(2))
np.savez(HERE / "build/car.npz", **out)
(HERE.parent / "src/render/car.json").write_text(json.dumps(dict(note="Generated by art/car.py.", pivots=pivot, steerAxis=axis, materials=[dict(name=n, rough=LOOK[n][1], metal=LOOK[n][2], kind=LOOK[n][3]) for n in NAMES]), indent=1))

if "--" in sys.argv:
    for o in list(bpy.context.scene.objects):
        bpy.data.objects.remove(o)
    floor = light.mesh_from("Floor", np.array([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], np.float32), np.array([(0, 1, 2), (0, 2, 3)]))
    floor.data.materials.append(light.flat("F", light.hexlin("#8a8c92")))
    e = bpy.data.materials.new("Shade")  # the baked shade alone on one, the paint on the other
    e.use_nodes = True
    b = next(x for x in e.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    a = e.node_tree.nodes.new("ShaderNodeAttribute")
    a.attribute_name = "col"
    b.inputs["Base Color"].default_value = (0, 0, 0, 1)
    b.inputs["Specular IOR Level"].default_value = 0
    e.node_tree.links.new(a.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 1
    for x, what in ((-2.6, "paint"), (0.6, "shade"), (3.6, "low")):
        for k in ([k for k in parts if k != "glass"] if what != "low" else ["low"]):
            piv = np.array(pivot["Steering_Wheel"]) if k == "steer" else np.array(pivot["Wheel_" + k.upper()]) if "Wheel_" + k.upper() in pivot else np.zeros(3)
            c = light.lin(out[k + "/col"] / 255) if what != "shade" else np.repeat((out[k + "/shade"] @ [0.75, 0.35])[:, None], 3, 1).astype(np.float32)
            ob = light.mesh_from(k + what, light.flip(out[k + "/pos"] + piv.astype(np.float32) + np.array([x, 0, 0], np.float32)), out[k + "/tri"], c, None, None, light.flip(out[k + "/nor"]))
            ob.data.materials.append(e if what == "shade" else bpy.data.materials.get("Pp") or light.paint("Pp", shiny=True))
    light.sky("day"), light.sun("day")
    from mathutils import Vector
    sc = bpy.context.scene
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    cam.data.lens, cam.location = 34, (-4.5, -8.6, 3.0)
    cam.rotation_euler = (Vector((0.6, 0, 0.6)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(cam)
    sc.camera, sc.cycles.use_denoising = cam, True
    sc.render.resolution_x, sc.render.resolution_y, sc.render.filepath = 1500, 720, sys.argv[-1]
    bpy.ops.render.render(write_still=True)
