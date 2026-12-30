"""What the cars built by a script share: shapes put together from pieces, and the studio they are saved and pictured in.

A car lies nose along -X, up +Z, ground at z=0, metres, everything under one empty. Here shapes are written in the game's axes
(x to the driver's left, y up, z ahead) and turned on the way into Blender. Materials carry the names that art/hero.py knows.
Plates and other words need art/build/glyphs.npz.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "art"))
import mesh  # noqa: E402
import signs  # noqa: E402
from hero import LOOK  # noqa: E402

TAU = 2 * math.pi
turn = lambda p: (-p[2], -p[0], p[1])  # game to Blender
car = root = lacquer = None


def begin(name, color, metal, rough):
    """An empty file for a car, and the first paint on offer for it (its colour linear)."""
    global car, root, lacquer
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)
    car = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(car)
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.4
    car.objects.link(root)
    lacquer = color, metal, rough


def material(name):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    color, rough, metal, kind = LOOK[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    c = [((v / 255 + 0.055) / 1.055) ** 2.4 if v > 10 else v / 255 / 12.92 for v in mesh.rgb(color)]
    if kind == 1:
        c, metal, rough = lacquer
        b.inputs["Coat Weight"].default_value = 1.0
    b.inputs["Base Color"].default_value = (*c, 1)
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metal
    if name == "Glass":
        b.inputs["Transmission Weight"].default_value, b.inputs["IOR"].default_value = 1.0, 1.02
    if kind in (2, 3, 5, 6):
        b.inputs["Emission Color"].default_value = (*c, 1)
        b.inputs["Emission Strength"].default_value = {2: 3.0, 3: 0.6, 5: 1.6, 6: 2.5}[kind]
    return m


class Shape:
    """One object of the model, put together from pieces, each with its own material."""

    def __init__(self, name, origin=(0, 0, 0)):
        self.name, self.origin, self.bm, self.mats = name, Vector(turn(origin)), bmesh.new(), []

    def add(self, verts, faces, mat, out=None):
        """`out`: "from" a point inside the piece, "to" a point outside, or "along" a direction: where its faces, as a whole, look.
        "as is" keeps them; without it the piece is taken for a closed one."""
        if mat not in self.mats:
            self.mats.append(mat)
        vs = [self.bm.verts.new(Vector(turn(v)) - self.origin) for v in verts]
        made = []
        for f in faces:
            f = [vs[i] for i in f]
            f = [v for i, v in enumerate(f) if (v.co - f[i - 1].co).length > 1e-7]
            if len(f) > 2:
                q = self.bm.faces.new(f)
                q.material_index, q.smooth = self.mats.index(mat), True
                made.append(q)
        if out == "as is":
            return self
        if out is not None:
            lean = 0.0
            for q in made:
                q.normal_update()
                d = Vector(turn(out[1])) if out[0] == "along" else (q.calc_center_median() - (Vector(turn(out[1])) - self.origin)).normalized()
                lean += q.normal.dot(d) * q.calc_area() * (-1 if out[0] == "to" else 1)
            if lean < 0:
                for q in made:
                    q.normal_flip()
        else:
            # Welded first: loose corners would leave the sides unaware of each other.
            bmesh.ops.remove_doubles(self.bm, verts=vs, dist=1e-6)
            bmesh.ops.recalc_face_normals(self.bm, faces=[q for q in made if q.is_valid])
        return self

    def done(self, flat=False):
        """`flat`: large faces stay flat, and the rounded edges between them take all of the turn."""
        bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=1e-6)
        bmesh.ops.dissolve_degenerate(self.bm, edges=self.bm.edges, dist=1e-5)
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(material(m))
        me.set_sharp_from_angle(angle=math.radians(38))
        ob = bpy.data.objects.new(self.name, me)
        ob.location, ob.parent = self.origin, root
        car.objects.link(ob)
        if flat:
            m = ob.modifiers.new("n", "WEIGHTED_NORMAL")
            m.keep_sharp, m.weight = True, 80
            ob.data = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
            ob.modifiers.clear()
            ob.data.name = self.name
        return ob

    # ------------------------------------------------------------ pieces

    def grid(self, rows, mat, closed=True, frame=None, out=None):
        """Rows of points; neighbours are joined. `frame` moves the points first."""
        n, k = len(rows[0]), len(rows)
        pts = [p if frame is None else frame(p) for r in rows for p in r]
        span = n if closed else n - 1
        return self.add(pts, [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(k - 1) for j in range(span)], mat, out)

    def lathe(self, profile, mat, seg=64, frame=None, out=None):
        """Turned about y. A profile that ends on the axis closes itself."""
        a = np.arange(seg) * TAU / seg
        return self.grid([[(r * math.sin(t), y, r * math.cos(t)) for t in a] for r, y in profile], mat, True, frame, out)

    def ring(self, r, y, a, b, mat, seg=64, sides=12, frame=None):
        """Fat hoop about y: its section is an ellipse of half sizes a (across) and b (up)."""
        loop = [(r + a * math.cos(t), y + b * math.sin(t)) for t in np.linspace(0, TAU, sides + 1)]
        return self.lathe(loop, mat, seg, frame)

    def ball(self, at, r, mat, seg=16, rings=10, frame=None, bend=None):
        r = (r,) * 3 if np.isscalar(r) else r
        def place(p):
            q = np.array(p) * r
            q = bend(q, p) if bend else q
            q = frame(q) if frame else q
            return tuple(np.array(q) + at)
        prof = [(math.cos(t), math.sin(t)) for t in np.linspace(-math.pi / 2, math.pi / 2, rings + 1)]
        return self.lathe([(max(0.0, c) if abs(c) > 1e-9 else 0.0, s) for c, s in prof], mat, seg, place)

    def tube(self, path, r, mat, sides=10, caps=True, flat=1.0, up=None):
        """Round bar along a smooth path, `r` one radius or one for each point; ends are rounded. A path that goes all ways needs
        an `up` that it never takes."""
        p = np.array(path, float)
        r = np.full(len(p), r) if np.isscalar(r) else np.array(r, float)
        t = np.gradient(p, axis=0)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        if caps:
            k = np.array([1.0, 0.7, 0.0])
            lift = np.array([0.0, 0.7, 1.0])
            p = np.concatenate([[p[0] - t[0] * r[0] * lift[i] for i in (2, 1)], p, [p[-1] + t[-1] * r[-1] * lift[i] for i in (1, 2)]])
            r = np.concatenate([[r[0] * k[2], r[0] * k[1]], r, [r[-1] * k[1], r[-1] * k[2]]])
            t = np.concatenate([[t[0]] * 2, t, [t[-1]] * 2])
        if up is None:
            up = (1, 0, 0) if abs(t[len(t) // 2][0]) < 0.8 else (0, 1, 0)
        up = np.array(up, float)
        rows = []
        for q, d, s in zip(p, t, r):
            u = up - d * np.dot(up, d)
            u /= np.linalg.norm(u)
            v = np.cross(d, u)
            rows.append([tuple(q + s * (u * math.cos(w) + v * math.sin(w) * flat)) for w in np.arange(sides) * TAU / sides])
        return self.grid(rows, mat)

    def box(self, size, mat, frame, r=0.02, steps=3):
        """Rounded box about its middle."""
        h = np.array(size) / 2
        r = min(r, *h)
        rows = []
        for t in np.linspace(-math.pi / 2, math.pi / 2, 2 * steps + 2):
            turns = [(q * math.pi / 2 + w, sx, sz) for q, (sx, sz) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))) for w in np.linspace(0, math.pi / 2, steps + 1)]
            rows.append([(sx * (h[0] - r) + r * math.cos(t) * math.cos(w), math.copysign(h[1] - r, t) + r * math.sin(t), sz * (h[2] - r) + r * math.cos(t) * math.sin(w)) for w, sx, sz in turns])
        n = len(rows[0])
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(rows) - 1) for j in range(n)]
        faces += [tuple(range(n)), tuple(range((len(rows) - 1) * n, len(rows) * n))]
        return self.add([frame(p) for row in rows for p in row], faces, mat)

    def loft(self, rows, mat, frame=None):
        """Closed loops one after the other, the first and the last filled in."""
        n, k = len(rows[0]), len(rows)
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(k - 1) for j in range(n)]
        return self.add([p if frame is None else frame(p) for r in rows for p in r], faces + [tuple(range(n)), tuple(range((k - 1) * n, k * n))], mat)

    def pillow(self, size, mat, frame, e=0.3, seg=24, rings=12):
        """Box about its middle, plump all over: the smaller `e` (one number, or one across and one along z), the squarer."""
        across, along = (e, e) if np.isscalar(e) else e
        p = lambda v, k: math.copysign(abs(v) ** k, v) if abs(v) > 1e-9 else 0.0
        h = np.array(size) / 2
        rows = [[(h[0] * p(math.cos(t), along) * p(math.cos(a), across), h[1] * p(math.cos(t), along) * p(math.sin(a), across), h[2] * p(math.sin(t), along)) for a in (np.arange(seg) + 0.5) * TAU / seg] for t in np.linspace(-math.pi / 2, math.pi / 2, rings + 1)]
        return self.grid(rows, mat, True, frame)

    def panel(self, outline, mat, frame, holes=(), thick=0.04, edge=0.014, steps=2, cell=0.16):
        """A plate with rounded edges, cut along an outline, with holes. `frame` takes (across, up, out) to its place, and may bend
        it; the face lies at out = 0. It is cut into cells, so that it can bend and has vertices enough to hold the light."""
        cu = bpy.data.curves.new("Panel", "CURVE")
        cu.dimensions, cu.fill_mode = "2D", "BOTH"
        cu.extrude, cu.bevel_depth, cu.bevel_resolution, cu.offset = thick / 2 - edge, edge, steps, -edge
        for loop in (outline, *holes):
            line = cu.splines.new("POLY")
            line.points.add(len(loop) - 1)
            line.use_cyclic_u = True
            for q, (a, b) in zip(line.points, loop):
                q.co = (a, b, 0, 1)
        ob = bpy.data.objects.new("Panel", cu)
        car.objects.link(ob)
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        bpy.data.objects.remove(ob)
        b = bmesh.new()
        b.from_mesh(me)
        bmesh.ops.remove_doubles(b, verts=b.verts, dist=1e-5)
        o = np.array(outline)
        for axis in (0, 1):
            lo, hi = o[:, axis].min(), o[:, axis].max()
            for c in np.linspace(lo, hi, max(1, round((hi - lo) / cell)) + 1)[1:-1]:
                bmesh.ops.bisect_plane(b, geom=[*b.verts, *b.edges, *b.faces], dist=1e-4, plane_co=[(c, 0, 0), (0, c, 0)][axis], plane_no=[(1, 0, 0), (0, 1, 0)][axis])
        b.verts.index_update()
        pts, faces = [frame((v.co.x, v.co.y, v.co.z - thick / 2)) for v in b.verts], [tuple(v.index for v in f.verts) for f in b.faces]
        b.free()
        at = np.array(frame((*o.mean(0), 0)))
        if np.linalg.det([np.array(frame((*(o.mean(0) + d[:2]), d[2]))) - at for d in np.eye(3) * 1e-3]) < 0:  # a frame that mirrors
            faces = [f[::-1] for f in faces]
        return self.add(pts, faces, mat, "as is")


def rounded(points, radii, steps=5):
    """A closed outline with its corners rounded, by one radius or one for each."""
    n = len(points)
    r = [radii] * n if np.isscalar(radii) else radii
    return [q for i in range(n) for q in (fillet([points[i - 1], points[i], points[(i + 1) % n]], [0, r[i], 0], steps)[1:-1])]


def inset(points, by):
    """A convex outline drawn in on all sides (or let out)."""
    p = np.array(points, float)
    d = np.roll(p, -1, 0) - p
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    n = np.stack([-d[:, 1], d[:, 0]], 1)
    n *= np.sign(((p.mean(0) - p) * n).sum(1))[:, None]
    m = np.roll(n, 1, 0) + n
    return [tuple(q) for q in p + m * by / (1 + (np.roll(n, 1, 0) * n).sum(1))[:, None]]


def stand(at, yaw=0.0, pitch=0.0, roll=0.0):
    """A frame: turned as three.js does ('YXZ'), then moved."""
    m, at = mesh.turn(yaw, pitch, roll), np.array(at, float)
    return lambda p: tuple(m @ np.array(p, float) + at)


def fillet(points, radii, steps=5):
    """A profile with its corners rounded."""
    out = []
    for i, (p, r) in enumerate(zip(points, radii)):
        p = np.array(p, float)
        if r == 0 or i in (0, len(points) - 1):
            out.append(tuple(p))
            continue
        a, b = np.array(points[i - 1]) - p, np.array(points[i + 1]) - p
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        k = min(r, la * 0.49, lb * 0.49)
        s, e = p + a / la * k, p + b / lb * k
        out += [tuple(s * (1 - t) ** 2 + p * 2 * t * (1 - t) + e * t * t) for t in np.linspace(0, 1, steps + 1)]
    return out


def curve(points, n):
    """A smooth path through some points (Catmull-Rom)."""
    p = np.array(points, float)
    p = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
    out = []
    for u in np.linspace(0, len(p) - 3, n):
        i = min(int(u), len(p) - 4)
        t = u - i
        a, b, c, d = p[i:i + 4]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.array(out)


def letters(s, text, width, height, frame, z=0.0, mat="Black", depth=0.004):
    """Raised letters on a shape, about the middle of its frame, `z` proud of it and facing that way."""
    k = mesh.Kit()
    signs.letters(k, text, 0, 0, z, width, height, "#26262c", font=3, depth=depth)
    p, _, _, _, _, _, t = k.arrays()
    return s.add([frame(q) for q in p], t.tolist(), mat, "as is")


def finish(views, hide=()):
    """Puts the car in a studio, seen as in the first of the views (name: from, to, lens), and saves it next to its script.
    With `-- /tmp/x [names]` it also takes the pictures; those called "inside" leave out the objects in `hide`."""
    obs = [o for o in car.objects if o.type == "MESH"]
    tris = {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in obs}
    bpy.context.view_layer.update()
    co = np.concatenate([np.array([o.matrix_world @ v.co for v in o.data.vertices]) for o in obs])
    print("CAR", car.name, sum(tris.values()), "triangles", co.min(0).round(3), co.max(0).round(3))
    print("CAR", tris)

    world = bpy.data.worlds.new("Studio")
    world.use_nodes = True
    next(n for n in world.node_tree.nodes if n.type == "BACKGROUND").inputs[0].default_value = (0.62, 0.60, 0.72, 1)
    sc = bpy.context.scene
    sc.world = world
    stage = bpy.data.collections.new("Studio")
    sc.collection.children.link(stage)
    floor = bpy.data.meshes.new("Floor")
    floor.from_pydata([(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)], [], [(0, 1, 2, 3)])
    m = bpy.data.materials.new("Floor")
    m.use_nodes = True
    next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (0.55, 0.52, 0.62, 1)
    floor.materials.append(m)
    stage.objects.link(bpy.data.objects.new("Floor", floor))
    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy, sun.angle, sun.color = 2.6, 0.25, (1.0, 0.93, 0.84)
    o = bpy.data.objects.new("Sun", sun)
    o.rotation_euler = (0.75, 0.25, -0.9)
    stage.objects.link(o)
    cam = bpy.data.cameras.new("Camera")
    eye = bpy.data.objects.new("Camera", cam)
    stage.objects.link(eye)
    sc.camera = eye

    def aim(at, to, lens):
        eye.location, cam.lens = turn(at), lens
        eye.rotation_euler = (Vector(turn(to)) - eye.location).to_track_quat("-Z", "Y").to_euler()

    aim(*next(iter(views.values())))
    sc.render.engine = "CYCLES"
    sc.cycles.samples, sc.cycles.use_denoising = 64, True
    sc.view_settings.view_transform = "Khronos PBR Neutral"
    sc.render.resolution_x, sc.render.resolution_y = 1100, 760
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / f"models/{car.name.lower()}.blend"), compress=True)
    if "--" not in sys.argv:
        return
    import light

    light.gpu()
    sc.cycles.samples, sc.render.resolution_x, sc.render.resolution_y = 20, 900, 620
    out, *names = sys.argv[sys.argv.index("--") + 1:]
    for name in names or views:
        for n in hide:
            bpy.data.objects[n].hide_render = name == "inside"
        cam.clip_start = 0.03
        aim(*views[name])
        sc.render.filepath = f"{out}_{name}.png"
        bpy.ops.render.render(write_still=True)
