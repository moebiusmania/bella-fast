"""Makes the game's car from the exported model: the same shape with a quarter of the triangles, plates, baked shade.

    blender -b --factory-startup -P art/car.py [-- preview.png]      writes art/build/car.npz and src/render/car.json
"""
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import light  # noqa: E402
import mesh  # noqa: E402
import signs  # noqa: E402
from hero import COLORS, LOOK, NAMES, arrays, decimate, game, group, save, shade  # noqa: E402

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
axis = (axis * np.sign(axis[2])).round(4).tolist()  # away from the driver: right is clockwise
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
        signs.letters(k, "PV 1982", 0, 0, 0.0, (hi[0] - lo[0]) * 0.84, (hi[1] - lo[1]) * 0.6, "#26262c", font=3, depth=0.004)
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

about = {k: np.array(pivot["Steering_Wheel" if k == "steer" else "Wheel_" + k.upper()]) for k in ("steer", "fl", "fr", "rl", "rr")}
seen, root = shade(parts, obs, glass)
out = arrays(parts, seen, about)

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
c = COLORS[m].copy()
tint = m == NAMES.index("Paint")
c[tint] = 255
pane = m == NAMES.index("Glass")
c[pane] = mesh.rgb("#3d5a6b")
out |= {"low/pos": p.astype(np.float32), "low/nor": n.astype(np.float32), "low/col": c.astype(np.uint8), "low/uv": p[:, [0, 1]].astype(np.float32), "low/layer": np.where(pane, mesh.LAYER["glass"], 0).astype(np.uint8), "low/glow": tint.astype(np.uint8), "low/tri": t.astype(np.int32), "low/small": np.zeros(len(t), bool)}
print("CAR low", len(p), len(t), p.min(0).round(2), p.max(0).round(2))
save("car", out, pivots=pivot, steerAxis=axis)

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
            piv = about.get(k, np.zeros(3))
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
