"""Turns the sign fonts into little meshes, one per character, for signs.py to set text with.

    blender -b --factory-startup -P art/glyphs.py
"""
import string
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
FONTS = ["lilita-one", "titan-one", "carter-one", "bowlby-one"]
CHARS = string.ascii_letters + string.digits + "&'.,!?-/:èàùòé°"

out = {}
for f, name in enumerate(FONTS):
    font = bpy.data.fonts.load(str(HERE.parent / f"node_modules/@fontsource/{name}/files/{name}-latin-400-normal.woff2"))

    def width(text):
        c = bpy.data.curves.new("w", "FONT")
        c.body, c.font = text, font
        o = bpy.data.objects.new("w", c)
        bpy.context.scene.collection.objects.link(o)
        bpy.context.view_layer.update()
        w = o.dimensions.x
        bpy.data.objects.remove(o)
        return w

    base = width("HH")
    for ch in CHARS:
        c = bpy.data.curves.new("g", "FONT")
        c.body, c.font, c.extrude, c.resolution_u = ch, font, 0.5, 3
        o = bpy.data.objects.new("g", c)
        bpy.context.scene.collection.objects.link(o)
        bpy.context.view_layer.update()
        me = o.to_mesh()
        me.calc_loop_triangles()
        v = np.array([p.co for p in me.vertices], float).reshape(-1, 3)
        pos, nor, tri = [], [], []
        seen = {}
        for t in me.loop_triangles:
            n = np.round(np.array(t.normal), 3)
            if n[2] < -0.5:  # nobody sees the back
                continue
            ids = []
            for i in t.vertices:
                k = (i, *n)
                if k not in seen:
                    seen[k] = len(pos)
                    pos.append(v[i] + [0, 0, 0.5]), nor.append(n)
                ids.append(seen[k])
            tri.append(ids)
        k = f"{f}_{ord(ch)}"
        out[k + "_p"], out[k + "_n"], out[k + "_t"] = np.array(pos, np.float32).reshape(-1, 3), np.array(nor, np.float32).reshape(-1, 3), np.array(tri, np.int32).reshape(-1, 3)
        out[k + "_w"] = np.float32(width("H" + ch + "H") - base)  # how far the pen moves
        o.to_mesh_clear()
        bpy.data.objects.remove(o)
    out[f"{f}_space"] = np.float32(width("H H") - base)
np.savez_compressed(HERE / "build/glyphs.npz", **out)
print("GLYPHS", len(FONTS), "fonts,", sum(len(v) for k, v in out.items() if k.endswith("_t")), "triangles")
