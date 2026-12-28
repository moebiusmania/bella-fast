"""The app's icon: the car leaping out of a blue road sign, sun behind it. Writes public/icons/*.png.
Run: python3 scripts/gen_icon.py          (renders the car in Blender, then puts the picture together)
     python3 scripts/gen_icon.py --keep   (keeps the last render of the car)
"""
import math, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CAR = os.path.join(ROOT, "art", "build", "icon_car.png")
SIZE = 1024
CREAM = (0.86, 0.77, 0.6, 1)  # the game's paint, a little warmer


def render():
    """Inside Blender, on models/car1_3d.blend: the car alone, on nothing."""
    import bpy
    from mathutils import Euler, Vector

    sc = bpy.context.scene
    for o in bpy.data.objects:
        if o.animation_data: o.animation_data.action = None
        if o.type == "LIGHT" or o.name == "Cyc": o.hide_render = True
    root = bpy.data.objects["Panda"]
    root.rotation_mode = "XYZ"
    root.rotation_euler = Euler((math.radians(5), math.radians(11), root.rotation_euler.z))  # nose (-x) up, one side light
    paint = next(n for n in bpy.data.materials["Paint"].node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"]
    for l in list(paint.links): bpy.data.materials["Paint"].node_tree.links.remove(l)
    paint.default_value = CREAM

    def lamp(kind, name, energy, color, at, size):
        d = bpy.data.lights.new(name, kind)
        d.energy, d.color = energy, color
        if kind == "SUN": d.angle = size
        else: d.size = size
        o = bpy.data.objects.new(name, d)
        o.location = at
        o.rotation_euler = (Vector((0, 0, 0.7)) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(o)

    lamp("SUN", "Key", 4.2, (1.0, 0.93, 0.8), (-7, -5, 8), 0.12)
    lamp("AREA", "Back", 500, (1.0, 0.78, 0.4), (5, 3, 4), 3)
    lamp("AREA", "Front", 170, (0.7, 0.84, 1.0), (-5, 4, 1.0), 4)
    w = bpy.data.worlds.new("Icon")
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.62, 0.78, 1.0, 1)
    bg.inputs[1].default_value = 0.75
    sc.world = w

    cam = bpy.data.objects["Camera"]
    cam.constraints.clear()
    cam.parent = None
    cam.data.lens, cam.data.sensor_width = 40, 36
    cam.data.dof.use_dof = False
    cam.data.shift_x = cam.data.shift_y = 0
    cam.location = (-4.3, -2.75, 0.62)
    cam.rotation_euler = (Vector((-0.18, 0, 0.8)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    r = sc.render
    r.resolution_x = r.resolution_y = SIZE
    r.resolution_percentage = 100
    r.film_transparent = True
    r.use_compositing = r.use_sequencer = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.filepath = CAR
    sc.cycles.samples = 96
    sc.cycles.use_denoising = True
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try: prefs.compute_device_type = kind
        except TypeError: continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices: d.use = d.type == kind
            sc.cycles.device = "GPU"
            break
    bpy.ops.render.render(write_still=True)


def svg(body):
    """Draws an SVG with ImageMagick, as a PIL picture."""
    import io
    from PIL import Image
    src = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SIZE} {SIZE}" width="{SIZE}" height="{SIZE}">{body}</svg>'
    out = subprocess.run(["magick", "-background", "none", "svg:-", "png:-"], input=src.encode(), capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(out)).convert("RGBA").resize((SIZE, SIZE))


def compose():
    from PIL import Image, ImageFilter

    cx, cy = 512, 470
    rays = "".join(
        f'<path d="M{cx} {cy}L{cx + 1100 * math.cos(a - 0.105):.0f} {cy + 1100 * math.sin(a - 0.105):.0f}L{cx + 1100 * math.cos(a + 0.105):.0f} {cy + 1100 * math.sin(a + 0.105):.0f}Z" fill="#fff" opacity="0.13"/>'
        for a in (i * math.tau / 15 + 0.1 for i in range(15))
    )
    back = svg(
        f"""<defs>
          <radialGradient id="sky" cx="0.5" cy="0.44" r="0.75"><stop offset="0" stop-color="#3f9bf0"/><stop offset="0.55" stop-color="#1f63c4"/><stop offset="1" stop-color="#123a7c"/></radialGradient>
          <linearGradient id="sun" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe05a"/><stop offset="1" stop-color="#ff9d1f"/></linearGradient>
        </defs>
        <rect width="{SIZE}" height="{SIZE}" fill="url(#sky)"/>{rays}
        <circle cx="{cx}" cy="{cy}" r="336" fill="#fbfaf4"/><circle cx="{cx}" cy="{cy}" r="308" fill="url(#sun)"/>"""
    )
    # The plain, and the road it leaps from.
    road = svg(
        """<path d="M-40 1064L-40 812Q512 668 1064 812L1064 1064Z" fill="#6fb03a"/>
        <path d="M-40 812Q512 668 1064 812L1064 836Q512 692 -40 836Z" fill="#a9d65c"/>
        <path d="M430 700L594 700L1010 1064L14 1064Z" fill="#fbfaf4"/><path d="M441 700L583 700L958 1064L66 1064Z" fill="#3b3d4b"/>
        <path d="M500 790L524 790L528 838L496 838ZM492 880L532 880L540 952L484 952ZM478 1000L546 1000L556 1064L468 1064Z" fill="#ffc72c"/>"""
    )
    car = Image.open(CAR).convert("RGBA")
    car = car.crop(car.getbbox())
    k = 850 / car.width
    car = car.resize((850, round(car.height * k)), Image.LANCZOS)
    at = ((SIZE - car.width) // 2, 545 - car.height // 2)

    out = Image.alpha_composite(back, road)
    shade = svg('<ellipse cx="520" cy="905" rx="330" ry="46" fill="#10142c" opacity="0.62"/>').filter(ImageFilter.GaussianBlur(16))
    out = Image.alpha_composite(out, shade)
    # A white rim round the car, like a sticker: it keeps its shape at the size of a thumbnail.
    layer = Image.new("RGBA", out.size)
    layer.paste(car, at)
    alpha = layer.getchannel("A")
    rim = alpha.filter(ImageFilter.GaussianBlur(9)).point(lambda v: min(255, max(0, (v - 22) * 9)))
    out.paste(Image.new("RGBA", out.size, "#fbfaf4"), mask=rim)
    out = Image.alpha_composite(out, layer).convert("RGB")

    folder = os.path.join(ROOT, "public", "icons")
    os.makedirs(folder, exist_ok=True)
    for name, size in (("icon-512", 512), ("icon-192", 192), ("apple-touch-icon", 180), ("favicon", 48)):
        out.resize((size, size), Image.LANCZOS).save(os.path.join(folder, f"{name}.png"), optimize=True)
    # Android cuts its own shape out of the middle four fifths: the same picture, smaller, on more sky.
    small = out.resize((420, 420), Image.LANCZOS)
    wide = back.convert("RGB").resize((SIZE * 2, SIZE * 2)).filter(ImageFilter.GaussianBlur(60)).crop((512, 512, 1536, 1536)).resize((512, 512))
    fade = Image.new("L", (420, 420), 255)
    wide.paste(small, (46, 46), fade)
    wide.save(os.path.join(folder, "icon-maskable-512.png"), optimize=True)


if "bpy" in sys.modules or "blender" in os.path.basename(sys.argv[0]).lower():
    render()
else:
    if "--keep" not in sys.argv:
        subprocess.run(["blender", "-b", os.path.join(ROOT, "models", "car1_3d.blend"), "--python-exit-code", "1", "-P", os.path.abspath(__file__)], check=True, stdout=subprocess.DEVNULL)
    compose()
