"""Lights the zone with Cycles: everything the sun does not hit directly (sky, bounces, street lamps) is worked out here.

    blender -b --factory-startup -P art/light.py -- bake day|night|fog [samples]     art/build/light_<mood>.npz
    blender -b --factory-startup -P art/light.py -- props [samples]                  art/build/light_props.npz
    blender -b --factory-startup -P art/light.py -- look <mood> <out.png> x,y,z x,y,z [lens]   a path-traced picture

The game adds the sun itself, with live shadows. All values are radiosity of a white surface.
"""
import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import zona as Z  # noqa: E402

plan = json.loads((Z.MAPS / "plan.json").read_text())
moods = json.loads((Z.ROOT / "src/render/moods.json").read_text())
TINTS = json.loads((Z.ROOT / "src/render/tints.json").read_text())
scene = bpy.context.scene
T0 = time.time()


def say(*a):
    print("ART", f"{time.time() - T0:5.1f}s", *a, flush=True)


def lin(a):
    a = np.asarray(a, np.float32)
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4).astype(np.float32)


def hexlin(h):
    return lin([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])


def flip(p):
    """Game axes (y up) to Blender's (z up)."""
    return np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1)


def gpu():
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            return kind
    return "CPU"


def start(samples):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    scene.render.engine = "CYCLES"
    say("device", gpu())
    c = scene.cycles
    c.samples, c.use_denoising, c.use_adaptive_sampling = samples, False, False
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transparent_max_bounces = 5, 4, 1, 4
    c.sample_clamp_indirect = 4.0
    c.caustics_reflective = c.caustics_refractive = False
    c.use_auto_tile = False
    scene.view_settings.view_transform = "Khronos PBR Neutral"


# ---------------------------------------------------------------- meshes and materials

def mesh_from(name, pos, tri, col=None, glow=None, layer=None, normals=None):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(pos))
    me.vertices.foreach_set("co", np.asarray(pos, np.float32).ravel())
    me.loops.add(tri.size)
    me.loops.foreach_set("vertex_index", tri.astype(np.int32).ravel())
    me.polygons.add(len(tri))
    me.polygons.foreach_set("loop_start", np.arange(0, tri.size, 3, dtype=np.int32))
    me.update(calc_edges=True)
    if normals is not None:
        me.polygons.foreach_set("use_smooth", np.ones(len(tri), bool))
        me.normals_split_custom_set_from_vertices(normals.tolist() if len(normals) < 2e5 else normals)
    if col is not None:
        a = me.attributes.new("col", "FLOAT_COLOR", "POINT")
        a.data.foreach_set("color", np.c_[col, np.ones(len(col), np.float32)].astype(np.float32).ravel())
    for n, v in (("glow", glow), ("layer", layer)):
        if v is not None:
            me.attributes.new(n, "FLOAT", "POINT").data.foreach_set("value", v.astype(np.float32))
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def paint(name, tinted=False, lit=False, shiny=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    n, l = t.nodes, t.links
    bsdf = next(x for x in n if x.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 0.6 if shiny else 1.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.35 if shiny else 0.0
    col = n.new("ShaderNodeAttribute")
    col.attribute_name = "col"
    out = col.outputs["Color"]
    glow = n.new("ShaderNodeAttribute")
    glow.attribute_name = "glow"
    if tinted:
        tint = n.new("ShaderNodeObjectInfo")
        mul = n.new("ShaderNodeMix")
        mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
        is_one = n.new("ShaderNodeMath")
        is_one.operation = "COMPARE"
        is_one.inputs[1].default_value, is_one.inputs[2].default_value = 1.0, 0.5
        l.new(glow.outputs["Fac"], is_one.inputs[0])
        l.new(is_one.outputs[0], mul.inputs[0])
        sockets = [s for s in mul.inputs if s.type == "RGBA"]
        l.new(out, sockets[0]), l.new(tint.outputs["Color"], sockets[1])
        out = next(s for s in mul.outputs if s.type == "RGBA")
    l.new(out, bsdf.inputs["Base Color"])
    if lit:
        # Lit windows and lamps: glow 90 = warm room, 150 = cool room, 255 = bulb.
        ramp = n.new("ShaderNodeMath")
        ramp.operation = "GREATER_THAN"
        ramp.inputs[1].default_value = 50.0
        l.new(glow.outputs["Fac"], ramp.inputs[0])
        scale = n.new("ShaderNodeMath")
        scale.operation = "MULTIPLY"
        scale.inputs[1].default_value = lit
        l.new(ramp.outputs[0], scale.inputs[0])
        bsdf.inputs["Emission Color"].default_value = (1.0, 0.66, 0.32, 1)
        l.new(scale.outputs[0], bsdf.inputs["Emission Strength"])
    return m


def flat(name, color):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value, b.inputs["Specular IOR Level"].default_value = 1.0, 0.0
    return m


def ground():
    """Flat ground painted from the ground map; the pond and the stream as pale blue."""
    x0, z0, w, d = Z.RECT
    im = bpy.data.images.load(str(Z.ROOT / "public/zona/ground.webp"))
    im.colorspace_settings.name = "Non-Color"
    W, H = im.size
    a = np.empty(W * H * 4, np.float32)
    im.pixels.foreach_get(a)
    a = a.reshape(H, W, 4)[::2, ::2]
    r = Z.Raster(1.0, reach=12.0)
    water = np.maximum(Z.STREAM_HALF - r.dist(Z.STREAM_S), np.where(r.inside(Z.POND_S), 1, -r.dist(Z.POND_S, True)))[::-1]
    c = np.empty((*a.shape[:2], 4), np.float32)
    c[:] = (*hexlin("#86b356"), 1)
    for mask, col in ((a[..., 2] > 0.55, "#b39b73"), (a[..., 1] > 0.5, "#c6c0b3"), (a[..., 0] > 0.5, "#70737c"), (water > 0, "#5f9fb0")):
        c[mask, :3] = hexlin(col)
    img = bpy.data.images.new("GroundColor", c.shape[1], c.shape[0], float_buffer=True)
    img.colorspace_settings.name = "Linear Rec.709"
    img.pixels.foreach_set(c.ravel())
    far = 2600.0
    m = bpy.data.materials.new("Ground")
    m.use_nodes = True
    t = m.node_tree
    b = next(x for x in t.nodes if x.type == "BSDF_PRINCIPLED")
    b.inputs["Roughness"].default_value, b.inputs["Specular IOR Level"].default_value = 1.0, 0.0
    tex, geo, mp = t.nodes.new("ShaderNodeTexImage"), t.nodes.new("ShaderNodeNewGeometry"), t.nodes.new("ShaderNodeMapping")
    tex.image, tex.extension = img, "EXTEND"
    mp.inputs["Location"].default_value = (-x0 / w, 1 + z0 / d, 0)
    mp.inputs["Scale"].default_value = (1 / w, 1 / d, 1)
    t.links.new(geo.outputs["Position"], mp.inputs[0])
    t.links.new(mp.outputs[0], tex.inputs[0])
    t.links.new(tex.outputs[0], b.inputs["Base Color"])
    g = mesh_from("Ground", np.array([(-far, -far, 0), (far, -far, 0), (far, far, 0), (-far, far, 0)], np.float32), np.array([(0, 1, 2), (0, 2, 3)]))
    g.data.materials.append(m)
    return g


# ---------------------------------------------------------------- the scene

def town(lit):
    a = np.load(HERE / "build/town.npz")
    col = lin(a["col"] / 255)
    glass = a["layer"] == 7
    col[glass] *= 0.6
    ob = mesh_from("Town", flip(a["pos"]), a["tri"], col, a["glow"], None, flip(a["nor"]))
    ob.data.materials.append(paint("Town", lit=lit, shiny=True))
    return a, ob


def shapes():
    """Everything that is repeated: props, trees, parked cars."""
    cars = {k.replace("low/", "car/"): v for k, v in np.load(HERE / "build/car.npz").items() if k.startswith("low/")}
    return dict(np.load(HERE / "build/props.npz")) | dict(np.load(HERE / "build/trees.npz")) | cars


def prop_meshes(lit):
    a, out = shapes(), {}
    names = dict.fromkeys(k.split("/")[0] for k in a)
    m = paint("Props", tinted=True, lit=lit, shiny=True)
    for n in names:
        ob = mesh_from(n, flip(a[n + "/pos"]), a[n + "/tri"], lin(a[n + "/col"] / 255), a[n + "/glow"] * (n[:-1] not in ("plane", "poplar", "willow")), None, flip(a[n + "/nor"]))
        ob.data.materials.append(m)
        out[n] = ob.data
        bpy.data.objects.remove(ob)
    return out


def instance(name, me, x, z, yaw, scale=1.0, tint=None):
    ob = bpy.data.objects.new(name, me)
    ob.matrix_world = Matrix.Translation((x, -z, 0)) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Scale(scale, 4)
    if tint:
        ob.color = (*hexlin(tint), 1)
    scene.collection.objects.link(ob)
    return ob


def furnish(lit, circuit=False):
    a, ob = town(lit)
    say("town", len(a["pos"]))
    g = ground()
    me = prop_meshes(lit)
    for kind, x, z, yaw, tint in plan["props"]:
        instance(kind, me[kind], x, z, yaw, 1, TINTS[tint % len(TINTS)])
    for kind, rows in (("lamp", plan["lamps"]), ("pole", plan["poles"]), ("marker", plan["delineators"])):
        for r in rows:
            instance(kind, me[kind], *r)
    for kind, *r in plan["signs"]:
        instance(kind, me[kind], *r)
    for o in scene.collection.objects:
        if o.name.split(".")[0] == "lamp":
            o.visible_shadow = False  # or each head would shade the bulb inside it
    for kind, x, z, yaw, k in plan["fence"]:
        if kind in me:
            instance(kind, me[kind], x, z, yaw, 1, "#ffffff")
    for kind, x, z, yaw, s in plan["trees"]:
        instance(kind, me[kind + "1"], x, z, yaw, s)
    return a, ob, g, me


def sky(mood):
    world = bpy.data.worlds.new("Sky")
    scene.world = world
    world.use_nodes = True
    t = world.node_tree
    bg = next(n for n in t.nodes if n.type == "BACKGROUND")
    if mood:
        c = np.load(HERE / "build/sky.npz")[moods[mood]["bake"]]
        im = bpy.data.images.new("Sky", c.shape[1], c.shape[0], float_buffer=True)
        im.colorspace_settings.name = "Linear Rec.709"
        im.pixels.foreach_set(np.concatenate([c, np.ones((*c.shape[:2], 1), np.float32)], -1).ravel())
        tex = t.nodes.new("ShaderNodeTexEnvironment")
        tex.image = im
        t.links.new(tex.outputs[0], bg.inputs[0])
    else:
        bg.inputs[0].default_value = (1, 1, 1, 1)
    return world


def sun(mood):
    m = moods[mood]
    e, a = math.radians(m["elevation"]), math.radians(m["azimuth"])
    toward = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
    d = bpy.data.lights.new("Sun", "SUN")
    d.energy, d.angle, d.color = m["sunLight"], math.radians(1.2), [float(v) for v in hexlin(m["sun"])]
    ob = bpy.data.objects.new("Sun", d)
    ob.rotation_euler = toward.to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(ob)
    return ob


LAMP_COLOR, LAMP_POWER = "#ffb765", 3000.0


def street_lamps():
    d = bpy.data.lights.new("Street", "SPOT")
    d.energy, d.color, d.spot_size, d.spot_blend, d.shadow_soft_size = LAMP_POWER, [float(v) for v in hexlin(LAMP_COLOR)], math.radians(150), 0.7, 0.25
    out = []
    for x, z, yaw in plan["lamps"]:
        ob = bpy.data.objects.new("Street", d)
        ob.location = (x + math.sin(yaw) * 2.45, -(z + math.cos(yaw) * 2.45), 8.8)
        scene.collection.objects.link(ob)
        out.append(ob)
    return out


# ---------------------------------------------------------------- baking

def bake(ob, passes, samples, target):
    scene.cycles.samples = samples
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.bake(type="DIFFUSE", pass_filter=passes, target=target, use_clear=True, margin=0)


def unseen(ob):
    """Seen by camera rays, of which a bake has none: what no ray can see at all is not baked either."""
    for ray in ("diffuse", "glossy", "transmission", "volume_scatter", "shadow"):
        setattr(ob, "visible_" + ray, False)


def feelers(pos, nor, tri):
    """A tiny triangle for every vertex, turned to its normal, held just off the surface and drawn a little towards
    the middle of its faces: what it receives is that vertex's light, wherever corners touch."""
    pull, n = np.zeros_like(pos), np.zeros(len(pos), np.float32)
    mid = pos[tri].mean(1)
    for i in range(3):
        np.add.at(pull, tri[:, i], mid)
        np.add.at(n, tri[:, i], 1)
    d = pull / np.maximum(n, 1)[:, None] - pos
    ln = np.linalg.norm(d, axis=1, keepdims=True)
    at = pos + d * np.minimum(0.18, 0.12 / np.maximum(ln, 1e-6)) + nor * 0.025
    a = np.cross(nor, np.where(np.abs(nor[:, :1]) > 0.8, [[0, 1.0, 0]], [[1.0, 0, 0]]))
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    b, s = np.cross(nor, a), 0.012
    p = np.stack([at + a * s, at - a * s * 0.5 + b * s * 0.87, at - a * s * 0.5 - b * s * 0.87], 1).reshape(-1, 3)
    ob = mesh_from("Feelers", p, np.arange(len(p)).reshape(-1, 3))
    ob.data.color_attributes.active_color = ob.data.color_attributes.new("Light", "FLOAT_COLOR", "CORNER")
    ob.data.materials.append(flat("White", (1, 1, 1)))
    unseen(ob)
    return ob


def read(ob):
    out = np.empty(len(ob.data.loops) * 4, np.float32)
    ob.data.color_attributes["Light"].data.foreach_get("color", out)
    return out.reshape(-1, 3, 4)[..., :3].mean(1)


def settle(light, pos, nor, tri, floor):
    """Vertices buried in something else saw nothing: give them their neighbours' light. Then calm the noise."""
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    e = np.unique(np.sort(e, 1), axis=0)
    e = e[np.einsum("ij,ij->i", nor[e[:, 0]], nor[e[:, 1]]) > 0.5]
    e = np.concatenate([e, e[:, ::-1]])
    good = light.max(1) > floor
    n = len(light)

    def around(v, w):
        s = np.stack([np.bincount(e[:, 0], w[e[:, 1]] * v[e[:, 1], c], n) for c in range(3)], 1)
        return s, np.bincount(e[:, 0], w[e[:, 1]], n)

    say("buried", int((~good).sum()))
    hidden = ~good
    for _ in range(12):
        s, w = around(light, good.astype(np.float32))
        fill = ~good & (w > 0)
        if not fill.any():
            break
        light[fill] = (s[fill] / w[fill][:, None])
        good |= fill
    s, w = around(light, np.ones(n, np.float32))
    return (light * 2 + s * 0.6 / np.maximum(w, 1)[:, None] * np.minimum(w, 1)[:, None]) / (2 + 0.6 * np.minimum(w, 1))[:, None], hidden


def bake_zone(mood, samples):
    start(samples)
    night = moods[mood]["lamps"]
    a, ob, g, _ = furnish(6.0 if mood == "night" else 3.0 if night else 0)
    pos, nor, tri = flip(a["pos"]), flip(a["nor"]), a["tri"]
    feel = feelers(pos, nor, tri)
    # The ground's own light, as a picture over the map: half a metre to the pixel.
    x0, z0, w, d = Z.RECT
    W, H = (4096, 2176)
    sheet = mesh_from("Sheet", np.array([(x0, -(z0 + d), 0.03), (x0 + w, -(z0 + d), 0.03), (x0 + w, -z0, 0.03), (x0, -z0, 0.03)], np.float32), np.array([(0, 1, 2), (0, 2, 3)]))
    sheet.data.uv_layers.new(name="uv").data.foreach_set("uv", np.array([0, 0, 1, 0, 1, 1, 0, 0, 1, 1, 0, 1], np.float32))
    m = flat("Sheet", (1, 1, 1))
    im = bpy.data.images.new("Sheet", W, H, float_buffer=True)
    im.colorspace_settings.name = "Linear Rec.709"
    node = m.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = im
    m.node_tree.nodes.active = node
    sheet.data.materials.append(m)
    unseen(sheet)

    def take(passes, k):
        bake(feel, passes, k, "VERTEX_COLORS")
        v = read(feel)
        say("  vertices", v.mean(0).round(3))
        bake(sheet, passes, k, "IMAGE_TEXTURES")
        p = np.empty(W * H * 4, np.float32)
        im.pixels.foreach_get(p)
        p = p.reshape(H, W, 4)[..., :3].copy()
        say("  ground", p.mean((0, 1)).round(3))
        return v, p

    world = sky(mood)
    lamps = street_lamps() if night else []
    v, p = take({"DIRECT", "INDIRECT"}, samples)
    floor = float(np.median(p.max(-1))) * 0.03
    scene.world = None
    for l in lamps:
        l.hide_render = True
    for mat in bpy.data.materials:
        b = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if mat.node_tree else None
        if b and b.inputs["Emission Strength"].is_linked:
            mat.node_tree.links.remove(b.inputs["Emission Strength"].links[0])
            b.inputs["Emission Strength"].default_value = 0
    sun(mood)
    v2, p2 = take({"INDIRECT"}, max(8, samples // 2))
    v, hidden = settle(v + v2, pos, nor, tri, floor)
    np.savez(HERE / f"build/light_{mood}.npz", town=v.astype(np.float32), hidden=hidden, ground=(p + p2)[::-1].astype(np.float16))
    say("done", mood)


def bake_props(samples):
    """Each prop alone on open ground under an even white sky: how much of the sky each vertex sees, and how much of
    the ground. The game turns those into light with the sky and the ground of wherever it stands."""
    start(samples)
    a = shapes()
    names = list(dict.fromkeys(k.split("/")[0] for k in a))
    me = prop_meshes(0)
    world = sky(None)
    g = mesh_from("Floor", np.array([(-900, -900, 0), (900, -900, 0), (900, 900, 0), (-900, 900, 0)], np.float32), np.array([(0, 1, 2), (0, 2, 3)]))
    g.data.materials.append(flat("Black", (0, 0, 0)))
    out, feel, spans, at = {}, [], [], 0
    for i, n in enumerate(names):  # all at once, far apart
        x, z = (i % 6) * 90.0 - 225, (i // 6) * 90.0 - 225
        instance(n, me[n], x, z, 0, 1, "#d8d8d8")
        p = flip(a[n + "/pos"])
        feel.append((p + [x, -z, 0], flip(a[n + "/nor"]), a[n + "/tri"] + at))
        spans.append((n, at, at + len(p)))
        at += len(p)
    pos, nor, tri = (np.concatenate(v).astype(np.float32 if i < 2 else np.int32) for i, v in enumerate(zip(*feel)))
    f = feelers(pos, nor, tri)
    bake(f, {"DIRECT", "INDIRECT"}, samples, "VERTEX_COLORS")
    up = read(f).mean(1)
    # Now only the ground shines.
    scene.world = None
    m = bpy.data.materials["Black"]
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (1, 1, 1, 1), 1.0
    bake(f, {"DIRECT", "INDIRECT"}, samples, "VERTEX_COLORS")
    down = read(f).mean(1)
    l, _ = settle(np.stack([up, down, up], 1), pos, nor, tri, 0.015)
    for n, i, j in spans:
        out[n] = l[i:j, :2].astype(np.float32)
    np.savez(HERE / "build/light_props.npz", **out)
    say("props", {n: tuple(out[n].mean(0).round(2)) for n in names[:4]})


def look(mood, path, eye, at, lens=30.0):
    start(96)
    furnish(6.0 if mood == "night" else 0)
    sky(mood)
    sun(mood)
    if moods[mood]["lamps"]:
        street_lamps()
    cam = bpy.data.cameras.new("Eye")
    cam.lens, cam.clip_end = lens, 4000
    ob = bpy.data.objects.new("Eye", cam)
    e, t = Vector((eye[0], -eye[2], eye[1])), Vector((at[0], -at[2], at[1]))
    ob.location, ob.rotation_euler = e, (t - e).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(ob)
    scene.camera = ob
    scene.cycles.use_denoising, scene.cycles.use_adaptive_sampling = True, True
    r = scene.render
    r.resolution_x, r.resolution_y, r.filepath = 1280, 720, path
    bpy.ops.render.render(write_still=True)
    say("looked", path)


if __name__ == "__main__":
    job, *args = sys.argv[sys.argv.index("--") + 1:]
    if job == "bake":
        bake_zone(args[0], int(args[1]) if len(args) > 1 else 48)
    elif job == "props":
        bake_props(int(args[0]) if args else 256)
    else:
        look(args[0], args[1], *([float(v) for v in a.split(",")] for a in args[2:4]), *(float(a) for a in args[4:]))
