"""Export the Panda rig (body + 4 wheels, rest pose, no animation) from car1_3d.blend for the game.
Run: bun run export:car
"""
import os, sys

import bpy

out = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
sc = bpy.context.scene
sc.frame_set(sc.frame_start)
for o in bpy.data.objects:
    if o.animation_data: o.animation_data.action = None   # rest pose, game drives motion
root = bpy.data.objects["Panda"]
keep = {root, *root.children_recursive}
bpy.ops.object.select_all(action="DESELECT")
for o in keep:
    if o.type == "MESH" or o.type == "EMPTY": o.select_set(True)
bpy.ops.export_scene.gltf(filepath=out, use_selection=True, export_apply=True, export_animations=False,
    export_lights=False, export_cameras=False, export_yup=True, export_draco_mesh_compression_enable=False)
