"""Makes the game's UFO from models/ufo.blend: its parts as arrays, with baked shade.

    blender -b --factory-startup -P art/ufo.py      writes art/build/ufo.npz and src/render/ufo.json
"""
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import light  # noqa: E402
from hero import arrays, game, group, save, shade  # noqa: E402

light.start(128)
with bpy.data.libraries.load(str(HERE.parent / "models/ufo.blend")) as (_, wanted):
    wanted.collections = ["UFO"]
bpy.context.scene.collection.children.link(wanted.collections[0])
bpy.context.view_layer.update()
obs = {o.name: o for o in bpy.context.scene.objects if o.type == "MESH"}
turning = {"steer": "Steering_Wheel", "head": "Driver_Head"}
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
save("ufo", arrays(parts, seen, {k: np.array(pivot[n]) for k, n in turning.items()}), pivots=pivot, steerAxis=axis)
