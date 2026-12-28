"""Brand-new Fiat Panda: body, glass, interior and wheels, built procedurally.

    blender -b models/fiat_panda_3d.blend -P models/panda_build.py -- OUT.blend

Keeps only the stage of the input file (camera, lights, cyc, world, render and
compositor settings). Every previous car object, collection and material is removed,
then the car is rebuilt under the empty 'Panda' in collection 'Panda_Car', and the
camera and lights are set to the values matched against drafts/fiat_panda_pixar.png.

Proportions come from drafts/views/* and from target points of
drafts/fiat_panda_pixar.png back-projected through the solved camera.
Car faces -X, +Z up, ground z=0, metres. Visible (driver) side is -Y.

Wheels: Wheel_FL/FR/RL/RR, origins at the hub centres; spin = rotation_euler[1],
steer = rotation_euler[2] (front wheels), Euler XYZ.
"""
import bpy, bmesh, math, sys
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

OUT = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else None
D = bpy.data
SC = bpy.context.scene
STAGE = {'Camera', 'Light', 'Rim', 'SideFill', 'FloorGlow', 'HeadL', 'HeadR', 'Cyc'}

# ------------------------------------------------------------------ key dimensions
WR = 0.32                                    # wheel radius
WHEELS = {'FL': (-1.09, -1), 'FR': (-1.09, 1), 'RL': (1.18, -1), 'RR': (1.18, 1)}
TRACK_Y = 0.655
ARCH_R = 0.38
BELT = 1.09
HL_Y, HL_Z, HL_R = 0.53, 0.785, 0.118         # headlights
FRONT_X = -1.665                             # body front face
REAR_X = 1.735

def interp(pts, x):
    xs, ys = zip(*pts)
    return float(np.interp(x, xs, ys))

ZT = [(-1.665, 0.915), (-1.65, 0.94), (-1.62, 0.953), (-1.58, 0.96), (-1.45, 0.975), (-1.20, 1.00),
      (-0.95, 1.03), (-0.82, 1.052), (-0.77, 1.07), (-0.75, 1.08), (-0.30, 1.60), (-0.25, 1.624),
      (-0.15, 1.636), (1.15, 1.636), (1.30, 1.626), (1.40, 1.608), (1.47, 1.582), (1.525, 1.552), (1.70, 1.05),
      (1.72, 1.0), (1.735, 0.95)]
ZB = [(-1.665, 0.37), (-1.60, 0.31), (-1.48, 0.28), (1.58, 0.28), (1.68, 0.32), (1.735, 0.37)]
WL = [(-1.665, 0.725), (-1.65, 0.752), (-1.62, 0.768), (-1.45, 0.778), (-1.2, 0.782), (1.45, 0.782),
      (1.62, 0.772), (1.70, 0.755), (1.735, 0.72)]
WT = [(-1.665, 0.62), (-0.75, 0.70), (-0.30, 0.635), (1.45, 0.635), (1.60, 0.65), (1.735, 0.66)]
XS = [-1.665, -1.65, -1.62, -1.58, -1.52, -1.45, -1.35, -1.20, -1.05, -0.92, -0.84, -0.79, -0.75,
      -0.70, -0.64, -0.56, -0.48, -0.40, -0.34, -0.30, -0.26, -0.20, -0.10, 0.10, 0.40, 0.70, 1.00,
      1.20, 1.32, 1.40, 1.46, 1.50, 1.54, 1.58, 1.62, 1.66, 1.69, 1.71, 1.725, 1.735]

def section(x, shrink=1.0):
    zb, zt, wl, wt = interp(ZB, x), interp(ZT, x), interp(WL, x), interp(WT, x)
    # hood / deck shape: vertical side, crisp shoulder, slightly crowned top
    # (fender character line at zt-0.09, rounded shoulder above it)
    H = [(0, zb), (wl - 0.07, zb), (wl - 0.012, zb + 0.03), (wl, zb + 0.10), (wl, zt - 0.11),
         (wl - 0.001, zt - 0.09), (wl - 0.022, zt - 0.045), (wl - 0.045, zt - 0.015), (wl - 0.085, zt + 0.002),
         (wl - 0.20, zt + 0.010), (wl * 0.4, zt + 0.016), (0, zt + 0.018)]
    # greenhouse shape: side to the belt, tumblehome glass band, rounded roof edge
    h = max(zt - BELT, 0.0)
    s = min(h / 0.5, 1.0)
    G = [(0, zb), (wl - 0.07, zb), (wl - 0.012, zb + 0.03), (wl, zb + 0.10), (wl, BELT - 0.08),
         (wl - 0.002, BELT - 0.02), (wl - 0.03, BELT + 0.02 * s), (wl - 0.05, BELT + 0.06 * s),
         (wt, zt - 0.07 * s), (wt - 0.035, zt - 0.012 * s), (wt * 0.45, zt + 0.006), (0, zt + 0.008)]
    t = min(max((zt - (BELT + 0.01)) / 0.10, 0.0), 1.0)
    half = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1]) for a, b in zip(H, G)]
    loop = half + [(-y, z) for y, z in reversed(half[1:-1])]
    if shrink != 1.0:
        zc = (zb + zt) / 2
        loop = [(y * shrink, zc + (z - zc) * shrink) for y, z in loop]
    return [(x, y, z) for y, z in loop]

def side_y(z):
    """outer greenhouse surface (|y|) at height z"""
    return float(np.interp(z, [1.07, 1.11, 1.15, 1.565, 1.62], [0.778, 0.752, 0.732, 0.637, 0.60]))

# ------------------------------------------------------------------ generic helpers
def fillet(pts, radii, n=6):
    out = []
    P = [Vector(p) for p in pts]
    for i, B in enumerate(P):
        A, C = P[i - 1], P[(i + 1) % len(P)]
        r = radii[i] if isinstance(radii, (list, tuple)) else radii
        u, v = (A - B).normalized(), (C - B).normalized()
        th = math.acos(max(-1, min(1, u.dot(v))))
        if r <= 0 or th < 1e-3:
            out.append(B); continue
        t = r / math.tan(th / 2)
        p1, p2 = B + u * t, B + v * t
        c = B + (u + v).normalized() * (r / math.sin(th / 2))
        a1, a2 = math.atan2(*(p1 - c).yx), math.atan2(*(p2 - c).yx)
        da = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
        for k in range(n + 1):
            a = a1 + da * k / n
            out.append(c + Vector((math.cos(a), math.sin(a))) * r)
    return out

def rrect(w, h, r, n=5):
    """rounded rectangle centred at 0 (2D)"""
    return fillet([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], r, n)

def inset(poly, d):
    c = sum(poly, Vector((0, 0))) / len(poly)
    return [p + (c - p).normalized() * d for p in poly]

def prism(bm, a3, b3):
    va = [bm.verts.new(p) for p in a3]
    vb = [bm.verts.new(p) for p in b3]
    n = len(va)
    bm.faces.new(va); bm.faces.new(list(reversed(vb)))
    for i in range(n):
        bm.faces.new([va[i], vb[i], vb[(i + 1) % n], va[(i + 1) % n]])

def box(bm, c, size):
    r = bmesh.ops.create_cube(bm, size=1.0)
    for v in r['verts']:
        v.co = Vector((c[0] + v.co.x * size[0], c[1] + v.co.y * size[1], c[2] + v.co.z * size[2]))

def seg_slab(bm, p, q, ylo, yhi, t=0.005):
    p, q = Vector(p), Vector(q)
    d = (q - p).normalized(); nrm = Vector((-d.y, d.x)) * t / 2
    ext = d * 0.004
    quad = [p - ext + nrm, q + ext + nrm, q + ext - nrm, p - ext - nrm]
    prism(bm, [(a.x, ylo, a.y) for a in quad], [(a.x, yhi, a.y) for a in quad])

COLL = {}
def coll(name):
    if name not in COLL:
        c = D.collections.new(name)
        COLL['Panda_Car'].children.link(c)
        COLL[name] = c
    return COLL[name]

def new_obj(name, me, mats, cname='Body', parent=None):
    o = D.objects.new(name, me)
    coll(cname).objects.link(o)
    for m in mats:
        me.materials.append(MAT[m])
    o.parent = parent or ROOT
    return o

def mesh_obj(name, build, mats, cname='Body', smooth=None):
    bm = bmesh.new(); build(bm)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = D.meshes.new(name); bm.to_mesh(me); bm.free()
    o = new_obj(name, me, mats, cname)
    if smooth is not None:
        smooth_sharp(me, smooth)
    return o

def bake(o):
    dg = bpy.context.evaluated_depsgraph_get()
    me = D.meshes.new_from_object(o.evaluated_get(dg))
    old = o.data
    o.modifiers.clear(); o.data = me
    if old.users == 0:
        D.meshes.remove(old)

def smooth_sharp(me, deg=38):
    bm = bmesh.new(); bm.from_mesh(me)
    for f in bm.faces: f.smooth = True
    lim = math.radians(deg)
    for e in bm.edges:
        e.smooth = (not e.is_boundary) and e.is_manifold and e.calc_face_angle(0) < lim
    bm.to_mesh(me); bm.free()

def rbox(name, c, size, mat, bev=0.01, cname='Body', rot=None, sub=0):
    """bevelled box; rot = Euler tuple applied about its own centre"""
    def b(bm): box(bm, (0, 0, 0), size)
    o = mesh_obj(name, b, [mat], cname)
    m = o.modifiers.new('bev', 'BEVEL'); m.width = bev; m.segments = 3
    if sub:
        m = o.modifiers.new('sub', 'SUBSURF'); m.levels = m.render_levels = sub
    bake(o); smooth_sharp(o.data, 50)
    o.location = c
    if rot: o.rotation_euler = rot
    return o

def plate_obj(name, poly2, mat, frame, thick, cname='Body', bev=0.004):
    """extrude a 2D polygon placed by frame(u, v, w) -> 3D point, w in [0, thick]"""
    def b(bm):
        prism(bm, [frame(p.x, p.y, 0.0) for p in poly2], [frame(p.x, p.y, thick) for p in poly2])
    o = mesh_obj(name, b, [mat], cname)
    if bev:
        m = o.modifiers.new('bev', 'BEVEL'); m.width = bev; m.segments = 2; m.limit_method = 'ANGLE'
        bake(o)
    smooth_sharp(o.data, 45)
    return o

def lathe_bm(bm, prof, axis_pt, seg=48, mat_idx=None):
    """revolve (r, a) profile around the Y axis through axis_pt; a is the offset along Y"""
    rings = []
    poles = {j: bm.verts.new((axis_pt[0], axis_pt[1] + a, axis_pt[2])) for j, (r, a) in enumerate(prof) if r == 0}
    for i in range(seg):
        t = 2 * math.pi * i / seg; ct, st = math.cos(t), math.sin(t)
        rings.append([poles[j] if j in poles else bm.verts.new((axis_pt[0] + r * ct, axis_pt[1] + a, axis_pt[2] + r * st))
                      for j, (r, a) in enumerate(prof)])
    for i in range(seg):
        A, B = rings[i], rings[(i + 1) % seg]
        for j in range(len(prof) - 1):
            q = []
            for v in (A[j], A[j + 1], B[j + 1], B[j]):
                if v not in q: q.append(v)
            if len(q) < 3: continue
            f = bm.faces.new(q)
            if mat_idx: f.material_index = mat_idx[j]

def torus_bm(bm, R, r, M, seg=48, rseg=12):
    rings = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        rings.append([bm.verts.new(M @ Vector(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b))))
                      for b in [2 * math.pi * k / rseg for k in range(rseg)]])
    for i in range(seg):
        A, B = rings[i], rings[(i + 1) % seg]
        for k in range(rseg):
            bm.faces.new([A[k], B[k], B[(k + 1) % rseg], A[(k + 1) % rseg]])

# ------------------------------------------------------------------ materials
MAT = {}
def mat(name, col, rough=0.5, metal=0.0, coat=0.0, emit=None, estr=0.0, spec=0.5):
    m = D.materials.new(name)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Specular IOR Level'].default_value = spec
    if coat:
        b.inputs['Coat Weight'].default_value = coat
        b.inputs['Coat Roughness'].default_value = 0.12
    if emit:
        b.inputs['Emission Color'].default_value = (*emit, 1)
        b.inputs['Emission Strength'].default_value = estr
    m.diffuse_color = (*col, 1)
    MAT[name] = m
    return m

def glass_mat(name, tint=(0.93, 0.92, 0.93)):
    m = D.materials.new(name); nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    tr = nt.nodes.new('ShaderNodeBsdfTransparent'); tr.inputs['Color'].default_value = (*tint, 1)
    gl = nt.nodes.new('ShaderNodeBsdfGlossy'); gl.inputs['Roughness'].default_value = 0.04
    lw = nt.nodes.new('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = 0.12
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['To Min'].default_value = 0.16; mr.inputs['To Max'].default_value = 0.6
    mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(lw.outputs['Fresnel'], mr.inputs['Value']); nt.links.new(mr.outputs['Result'], mx.inputs['Fac'])
    nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(gl.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs[0])
    m.surface_render_method = 'BLENDED'; m.diffuse_color = (0.6, 0.6, 0.65, 0.3)
    MAT[name] = m

def make_materials():
    mat('Paint', (0.30, 0.298, 0.292), 0.38, coat=0.25)
    mat('Bumper', (0.03, 0.029, 0.027), 0.6)
    mat('Plastic_Dark', (0.09, 0.085, 0.085), 0.45)
    mat('Plastic_Grey', (0.32, 0.31, 0.30), 0.45)
    mat('Grille', (0.50, 0.49, 0.48), 0.42)
    mat('Black', (0.012, 0.012, 0.012), 0.8)
    mat('Rubber', (0.025, 0.024, 0.024), 0.6)
    mat('Tire', (0.028, 0.027, 0.026), 0.78)
    mat('Hubcap', (0.48, 0.475, 0.47), 0.3, metal=0.5)
    mat('Steel_Rim', (0.30, 0.30, 0.31), 0.4, metal=0.5)
    mat('Chrome', (0.85, 0.85, 0.86), 0.12, metal=1.0)
    mat('Lamp', (1.0, 0.9, 0.65), 0.1, emit=(1.0, 0.86, 0.55), estr=30.0)
    mat('Indicator', (1.0, 0.33, 0.06), 0.25, emit=(1.0, 0.30, 0.04), estr=1.2)
    mat('TailLight', (0.75, 0.06, 0.02), 0.2, emit=(1.0, 0.12, 0.03), estr=1.5)
    mat('Reflector', (0.7, 0.03, 0.02), 0.2)
    mat('Plate', (0.78, 0.76, 0.73), 0.5)
    mat('Mirror', (0.9, 0.9, 0.92), 0.02, metal=1.0)
    mat('Seat_Tan', (0.42, 0.21, 0.11), 0.7, spec=0.3)
    mat('Seat_Dark', (0.14, 0.07, 0.04), 0.7)
    mat('Trim', (0.55, 0.51, 0.47), 0.6)
    mat('Headliner', (0.68, 0.65, 0.61), 0.8)
    mat('Dash', (0.06, 0.058, 0.056), 0.55)
    mat('Carpet', (0.05, 0.045, 0.04), 0.9)
    mat('Gauge', (0.02, 0.02, 0.022), 0.3, emit=(1.0, 0.7, 0.4), estr=0.3)
    glass_mat('Glass')

# ------------------------------------------------------------------ cleanup
def clear_old_car():
    for o in list(D.objects):
        if o.name not in STAGE:
            D.objects.remove(o, do_unlink=True)
    for c in list(D.collections):
        if c.name not in ('Collection', 'GlowReceivers'):
            D.collections.remove(c)
    for _ in range(4):
        D.orphans_purge(do_local_ids=True, do_linked_ids=False, do_recursive=True)
    # headlight spot lamps: static (no keyframes), placed in the new lamps
    for n, s in (('HeadL', -1), ('HeadR', 1)):
        o = D.objects.get(n)
        if not o: continue
        if o.data.animation_data: o.data.animation_data_clear()
        o.data.energy = 20.0
        o.location = (-1.72, s * HL_Y, HL_Z)
    for m in list(D.materials):
        if m.users == 0:
            D.materials.remove(m)

# ------------------------------------------------------------------ body shell
def build_loft():
    bm = bmesh.new(); rings = []
    for s in (0.0, 0.4, 0.75):
        rings.append(section(XS[0], s))
    for x in XS:
        rings.append(section(x, 0.985 if x in (XS[0], XS[-1]) else 1.0))
    for s in (0.75, 0.4, 0.0):
        rings.append(section(XS[-1], s))
    vr = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(vr[0])
    for a, b in zip(vr, vr[1:]):
        for j in range(n):
            try:
                bm.faces.new([a[j], a[(j + 1) % n], b[(j + 1) % n], b[j]])
            except ValueError:
                pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = D.meshes.new('Body'); bm.to_mesh(me); bm.free()
    return me

WS_O, WS_T = Vector((-0.75, 1.08)), Vector((-0.30, 1.60))
RW_O, RW_T = Vector((1.70, 1.05)), Vector((1.525, 1.552))

def plane_map(O, T, outward):
    d2 = (T - O).normalized()
    d = Vector((d2.x, 0, d2.y)); Y = Vector((0, 1, 0))
    n = Y.cross(d)
    if (outward == 'front' and n.x > 0) or (outward == 'rear' and n.x < 0):
        n = -n
    o3 = Vector((O.x, 0, O.y))
    return (lambda u, v, w=0.0: o3 + Y * u + d * v + n * w), (T - O).length

def trap(wb, wt_, vb, vt, rb=0.05, rt=0.07):
    return fillet([(-wb, vb), (wb, vb), (wt_, vt), (-wt_, vt)], [rb, rb, rt, rt])

FRONT_WIN = fillet([(-0.395, 1.115), (0.48, 1.115), (0.44, 1.555), (-0.20, 1.555)], [0.02, 0.03, 0.04, 0.05])
QTR_WIN = fillet([(0.69, 1.10), (1.38, 1.12), (1.235, 1.55), (0.585, 1.555)], [0.03, 0.10, 0.07, 0.03])
def windshield(skin, wsm, wsL):
    """Glass and rubber gasket bent to the body. The smoothed loft strays from the flat WS_O-WS_T plane (+14 mm at the
    cowl, -14 mm at the upper corners), so flat parts would leave gaps at the pillars: depths (w) are measured from the
    body's outer skin (BVH of the uncut shell) instead."""
    n = wsm(0, 0, 1) - wsm(0, 0, 0)
    def loop(bm, poly, w):
        return [bm.verts.new(skin.ray_cast(wsm(p.x, p.y, 0.3), -n)[0] + n * w) for p in poly]
    def bend(poly):                                  # split the four long edges so they can follow the skin
        out = []
        for a, b in zip(poly, poly[1:] + poly[:1]):
            k = 24 if (b - a).length > 0.1 else 1
            out += [a.lerp(b, i / k) for i in range(k)]
        return out
    def bridge(bm, a, b):
        for i in range(len(a)): bm.faces.new([a[i - 1], a[i], b[i], b[i - 1]])
    hole = trap(0.62, 0.55, 0.02, wsL - 0.02)

    def glass(bm):                                   # concentric rings, tucked 15 mm into the shell all round
        rim = bend(inset(hole, -0.015)); c = sum(rim, Vector((0, 0))) / len(rim)
        faces = []
        for w in (-0.010, -0.014):
            rings = [loop(bm, [c.lerp(p, k) for p in rim], w) for k in (1, 0.9, 0.8, 0.65, 0.5, 0.35, 0.2, 0.1)]
            for a, b in zip(rings, rings[1:]): bridge(bm, a, b)
            bm.faces.new(rings[-1]); faces.append(rings[0])
        bridge(bm, *faces)
    mesh_obj('Glass_windshield', glass, ['Glass'], 'Glass', smooth=38)

    def gasket(bm):                                  # wraps the cut edge, from just inside the cabin to 10 mm proud
        out, inn = bend(hole), bend(inset(hole, 0.022))
        ls = [loop(bm, *a) for a in ((out, -0.027), (out, 0.010), (inn, 0.010), (inn, -0.027))]
        for a, b in zip(ls, ls[1:] + ls[:1]): bridge(bm, a, b)
    mesh_obj('Seal_windshield', gasket, ['Rubber'], 'Glass', smooth=38)

DOOR = [(-0.565, 0.39), (-0.585, 1.0), (-0.43, 1.085), (-0.235, 1.575), (-0.205, 1.595), (0.56, 1.595),
        (0.625, 1.03), (0.625, 0.40)]

def build_body():
    wsm, wsL = plane_map(WS_O, WS_T, 'front')
    rwm, rwL = plane_map(RW_O, RW_T, 'rear')
    body = new_obj('Body', build_loft(), ['Paint'])
    m = body.modifiers.new('sub', 'SUBSURF'); m.levels = m.render_levels = 3
    m = body.modifiers.new('skin', 'SOLIDIFY'); m.thickness = 0.025; m.offset = -1; m.use_even_offset = True
    bake(body)
    skin = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())

    cbm = bmesh.new()
    pol = trap(0.62, 0.55, 0.02, wsL - 0.02)
    prism(cbm, [wsm(p.x, p.y, -0.15) for p in pol], [wsm(p.x, p.y, 0.15) for p in pol])
    pol = trap(0.56, 0.53, 0.05, rwL - 0.045)
    prism(cbm, [rwm(p.x, p.y, -0.15) for p in pol], [rwm(p.x, p.y, 0.15) for p in pol])
    for s in (1, -1):
        for poly in (FRONT_WIN, QTR_WIN):
            prism(cbm, [(p.x, s * 0.45, p.y) for p in poly], [(p.x, s * 1.0, p.y) for p in poly])
        for k, (x, ws) in WHEELS.items():
            if ws != s: continue
            circ = [(x + ARCH_R * math.cos(a), WR + ARCH_R * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 72, endpoint=False)]
            prism(cbm, [(cx, s * 0.45, cz) for cx, cz in circ], [(cx, s * 1.0, cz) for cx, cz in circ])
        door = fillet(DOOR, [0.05, 0.05, 0.02, 0.02, 0.03, 0.04, 0.02, 0.06], n=3)
        for a, b in zip(door, door[1:] + door[:1]):
            seg_slab(cbm, a, b, s * 0.45, s * 1.0)
        box(cbm, (-1.23, s * 0.688, 1.0), (0.86, 0.005, 0.40))         # hood / fender seam
        box(cbm, (1.70, s * 0.625, 1.10), (0.20, 0.005, 1.0))         # tailgate sides
    box(cbm, (-0.80, 0, 1.06), (0.005, 1.40, 0.30))                   # cowl seam
    box(cbm, (-1.66, 0, 0.93), (0.14, 1.40, 0.005))                  # hood front edge
    box(cbm, (1.72, 0, 0.615), (0.14, 1.25, 0.005))                   # tailgate bottom
    bmesh.ops.recalc_face_normals(cbm, faces=cbm.faces)
    cme = D.meshes.new('cutters'); cbm.to_mesh(cme); cbm.free()
    cut = D.objects.new('cutters', cme); SC.collection.objects.link(cut)
    b = body.modifiers.new('cut', 'BOOLEAN'); b.operation = 'DIFFERENCE'; b.solver = 'EXACT'
    b.object = cut; b.use_self = True; b.use_hole_tolerant = True
    bake(body)
    D.objects.remove(cut); D.meshes.remove(cme)
    smooth_sharp(body.data, 38)

    # glass + rubber surrounds
    def pane(name, pts3):
        bm = bmesh.new(); bm.faces.new([bm.verts.new(p) for p in pts3])
        me = D.meshes.new(name); bm.to_mesh(me); bm.free()
        o = new_obj(name, me, ['Glass'], 'Glass')
        m = o.modifiers.new('t', 'SOLIDIFY'); m.thickness = 0.004; m.offset = 0
        bake(o)
        return o
    def seal(name, outer3, inner3):
        bm = bmesh.new(); a = [bm.verts.new(p) for p in outer3]; c = [bm.verts.new(p) for p in inner3]; n = len(a)
        for i in range(n): bm.faces.new([a[i], a[(i + 1) % n], c[(i + 1) % n], c[i]])
        me = D.meshes.new(name); bm.to_mesh(me); bm.free()
        o = new_obj(name, me, ['Rubber'], 'Glass')
        m = o.modifiers.new('t', 'SOLIDIFY'); m.thickness = 0.012; m.offset = -1
        bake(o)
        for p in o.data.polygons: p.use_smooth = True
        return o
    windshield(skin, wsm, wsL)
    po = trap(0.56, 0.53, 0.05, rwL - 0.045)
    pane('Glass_rear', [rwm(p.x, p.y, -0.012) for p in inset(po, -0.015)])
    seal('Seal_rear', [rwm(p.x, p.y, -0.002) for p in po], [rwm(p.x, p.y, -0.002) for p in inset(po, 0.022)])
    for s, side in ((1, 'R'), (-1, 'L')):
        for nm, po in (('front', FRONT_WIN), ('quarter', QTR_WIN)):
            pane(f'Glass_{nm}_{side}', [(p.x, s * (side_y(p.y) - 0.012), p.y) for p in inset(po, -0.015)])
            seal(f'Seal_{nm}_{side}', [(p.x, s * (side_y(p.y) - 0.002), p.y) for p in po],
                 [(p.x, s * (side_y(p.y) - 0.002), p.y) for p in inset(po, 0.022)])
    return wsm, wsL, rwm, rwL

def arch_flares():
    """rounded lip around each wheel opening, blending to zero at both ends"""
    prof = [(0.0, 0.0), (0.004, 0.013), (0.014, 0.022), (0.034, 0.024), (0.055, 0.014), (0.072, 0.0)]
    for k, (x, s) in WHEELS.items():
        def b(bm, x=x, s=s):
            n = 40; rows = []
            for i in range(n + 1):
                a = math.radians(-4 + 188 * i / n)
                taper = min(1.0, math.sin(math.pi * i / n) * 3.0)
                row = []
                for dr, dy in prof:
                    r = ARCH_R - 0.004 + dr
                    px, pz = x + r * math.cos(a), WR + r * math.sin(a)
                    yb = interp(WL, px) - 0.006
                    row.append(bm.verts.new((px, s * (yb + dy * taper), pz)))
                rows.append(row)
            for i in range(n):
                for j in range(len(prof) - 1):
                    bm.faces.new([rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]])
        o = mesh_obj('Flare_' + k, b, ['Paint'])
        for p in o.data.polygons: p.use_smooth = True
        m = o.modifiers.new('t', 'SOLIDIFY'); m.thickness = 0.01; m.offset = -1
        bake(o)
        for p in o.data.polygons: p.use_smooth = True
        # inner liner (black wheel well)
        def lb(bm, x=x, s=s):
            R = ARCH_R - 0.012; segs = 44; rows = []
            for i in range(segs + 1):
                a = math.radians(-8 + 196 * i / segs)
                rows.append((bm.verts.new((x + R * math.cos(a), s * 0.38, WR + R * math.sin(a))),
                             bm.verts.new((x + R * math.cos(a), s * 0.775, WR + R * math.sin(a)))))
            for i in range(segs): bm.faces.new([rows[i][0], rows[i][1], rows[i + 1][1], rows[i + 1][0]])
            cv = bm.verts.new((x, s * 0.38, WR))
            for i in range(segs): bm.faces.new([cv, rows[i][0], rows[i + 1][0]])
        mesh_obj('ArchLiner_' + k, lb, ['Black'])

def bumper(name, xf, xb, z0, z1, front, half=0.805):
    sgn = -1 if front else 1
    outer = [(xb, half), (xf, half), (xf, -half), (xb, -half)]
    inner = [(xb, -half + 0.10), (xf - sgn * 0.10, -half + 0.10), (xf - sgn * 0.10, half - 0.10), (xb, half - 0.10)]
    poly = fillet(outer, [0, 0.17, 0.17, 0], 8) + fillet(inner, [0, 0.07, 0.07, 0], 6)
    bm = bmesh.new(); f = bm.faces.new([bm.verts.new((x, y, z0)) for x, y in poly])
    ex = bmesh.ops.extrude_face_region(bm, geom=[f])
    for v in [e for e in ex['geom'] if isinstance(e, bmesh.types.BMVert)]: v.co.z = z1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    me = D.meshes.new(name); bm.to_mesh(me); bm.free()
    o = new_obj(name, me, ['Bumper'])
    m = o.modifiers.new('bev', 'BEVEL'); m.width = 0.035; m.segments = 4; m.limit_method = 'ANGLE'
    bake(o); smooth_sharp(o.data, 50)
    return o

def front_end():
    fx = FRONT_X
    yz = lambda u, v, w: Vector((fx - w, u, v))           # front face frame: u=y, v=z, w outward (-x)
    bumper('Front_Bumper', -1.80, -1.43, 0.30, 0.65, True)
    for s, side in ((-1, 'L'), (1, 'R')):
        c = Vector((s * HL_Y, HL_Z))
        # square lamp surround, chrome ring, glowing lens
        plate_obj('Headlight_Housing_' + side, [p + c for p in rrect(0.285, 0.26, 0.05)], 'Grille',
                  lambda u, v, w: yz(u, v, w - 0.004), 0.018)
        def ring(bm, c=c):
            M = Matrix.Translation(yz(c.x, c.y, 0.026)) @ Matrix.Rotation(math.radians(90), 4, 'Y')
            torus_bm(bm, HL_R, 0.014, M, 48, 10)
        o = mesh_obj('Headlight_Ring_' + side, ring, ['Chrome'])
        for p in o.data.polygons: p.use_smooth = True
        def lens(bm, c=c):
            r = bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
            for v in r['verts']:
                v.co = yz(c.x + v.co.y * HL_R * 0.97, c.y + v.co.z * HL_R * 0.97, 0.014 + max(v.co.x, 0) * 0.035)
        o = mesh_obj('Headlight_Lens_' + side, lens, ['Lamp'])
        for p in o.data.polygons: p.use_smooth = True
        rbox('Indicator_' + side, (-1.808, s * 0.565, 0.43), (0.02, 0.12, 0.055), 'Indicator', 0.008)
    # grille: frame, dark back, five horizontal bars
    gc = Vector((0.0, 0.797))
    plate_obj('Grille_Frame', [p + gc for p in rrect(0.70, 0.235, 0.025)], 'Grille', lambda u, v, w: yz(u, v, w - 0.004), 0.022)
    plate_obj('Grille_Back', [p + gc for p in rrect(0.62, 0.18, 0.01)], 'Black', lambda u, v, w: yz(u, v, w + 0.016), 0.012, bev=0)
    for i in range(5):
        z = 0.725 + i * 0.036
        rbox(f'Grille_Bar_{i}', (fx - 0.026, 0, z), (0.02, 0.62, 0.02), 'Grille', 0.007)
    rbox('Front_Plate', (-1.807, 0.0, 0.44), (0.012, 0.40, 0.11), 'Plate', 0.006)

def rear_end():
    bumper('Rear_Bumper', 1.81, 1.56, 0.30, 0.60, False)
    for s, side in ((-1, 'L'), (1, 'R')):
        rbox('TailLight_' + side, (1.725, s * 0.672, 0.745), (0.035, 0.115, 0.25), 'TailLight', 0.02)
    rbox('Rear_Plate_Recess', (1.738, 0.0, 0.76), (0.012, 0.50, 0.17), 'Paint', 0.02)
    rbox('Rear_Plate', (1.748, 0.0, 0.75), (0.01, 0.40, 0.11), 'Plate', 0.006)
    rbox('Rear_Bumper_Plate', (1.812, 0.0, 0.47), (0.01, 0.38, 0.10), 'Plate', 0.006)
    def dot(bm):
        r = bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=0.028)
        for v in r['verts']: v.co = Vector((1.742 + max(v.co.x, 0) * 0.4, v.co.y, 0.93 + v.co.z))
    o = mesh_obj('Rear_Reflector', dot, ['Reflector'])
    for p in o.data.polygons: p.use_smooth = True

def side_parts(wsm, wsL, rwm, rwL):
    for s, side in ((-1, 'L'), (1, 'R')):
        rbox('Door_Handle_' + side, (0.45, s * 0.784, 0.94), (0.15, 0.024, 0.034), 'Plastic_Grey', 0.01)
        rbox('Mirror_Housing_' + side, (-0.50, s * 0.93, 1.17), (0.12, 0.21, 0.13), 'Plastic_Dark', 0.04, sub=1)
        rbox('Mirror_Glass_' + side, (-0.442, s * 0.935, 1.17), (0.004, 0.17, 0.10), 'Mirror', 0.002)
        rbox('Mirror_Arm_' + side, (-0.52, s * 0.80, 1.13), (0.06, 0.10, 0.05), 'Plastic_Dark', 0.015)
        # wipers resting on the windshield base
    for i, u0 in enumerate((-0.48, 0.02)):
        a, b = Vector((u0, 0.05)), Vector((u0 + 0.42, 0.13))
        d = (b - a).normalized(); nrm = Vector((-d.y, d.x)) * 0.008
        quad = [a + nrm, b + nrm, b - nrm, a - nrm]
        def wb(bm, quad=quad):
            prism(bm, [wsm(p.x, p.y, 0.006) for p in quad], [wsm(p.x, p.y, 0.026) for p in quad])
        mesh_obj(f'Wiper_{i}', wb, ['Plastic_Dark'])
    a, b = Vector((0.03, 0.10)), Vector((-0.36, 0.16))
    d = (b - a).normalized(); nrm = Vector((-d.y, d.x)) * 0.008
    quad = [a + nrm, b + nrm, b - nrm, a - nrm]
    mesh_obj('Wiper_Rear', lambda bm: prism(bm, [rwm(p.x, p.y, 0.006) for p in quad], [rwm(p.x, p.y, 0.024) for p in quad]), ['Plastic_Dark'])

# ------------------------------------------------------------------ interior
def interior():
    C = 'Interior'
    rbox('Floor', (0.35, 0, 0.33), (2.0, 1.40, 0.05), 'Carpet', 0.01, C)
    rbox('Tunnel', (-0.15, 0, 0.40), (0.9, 0.20, 0.12), 'Carpet', 0.04, C)
    rbox('Firewall', (-0.80, 0, 0.62), (0.04, 1.40, 0.55), 'Dash', 0.01, C)
    # dashboard
    rbox('Dash_Main', (-0.63, 0, 0.93), (0.26, 1.42, 0.22), 'Dash', 0.05, C)
    rbox('Dash_Top', (-0.62, 0, 1.055), (0.30, 1.40, 0.04), 'Dash', 0.02, C)
    rbox('Dash_Shelf', (-0.50, 0, 0.84), (0.10, 1.30, 0.03), 'Plastic_Grey', 0.01, C)
    rbox('Binnacle', (-0.53, -0.33, 1.09), (0.14, 0.30, 0.07), 'Dash', 0.03, C, sub=1)
    rbox('Gauges', (-0.468, -0.33, 1.05), (0.005, 0.24, 0.07), 'Gauge', 0.004, C)
    rbox('Radio', (-0.495, 0, 0.93), (0.01, 0.20, 0.06), 'Black', 0.004, C)
    # steering
    piv = Vector((-0.36, -0.33, 1.02)); tilt = math.radians(-62)
    def wheel(bm):
        M = Matrix.Translation(piv) @ Matrix.Rotation(tilt, 4, 'Y')
        torus_bm(bm, 0.165, 0.016, M, 48, 10)
        for k in range(3):
            a = math.radians(90 + 120 * k)
            p0 = M @ Vector((0.03 * math.cos(a), 0.03 * math.sin(a), 0)); p1 = M @ Vector((0.155 * math.cos(a), 0.155 * math.sin(a), 0))
            d = (p1 - p0).normalized(); side = d.cross(M.to_3x3() @ Vector((0, 0, 1))).normalized() * 0.012
            up = (M.to_3x3() @ Vector((0, 0, 1))) * 0.008
            q = [p0 + side + up, p1 + side + up, p1 - side + up, p0 - side + up]
            prism(bm, q, [v - up * 2 for v in q])
        r = bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=0.05, radius2=0.05, depth=0.04, matrix=M)
    o = mesh_obj('Steering_Wheel', wheel, ['Dash'], C)
    for p in o.data.polygons: p.use_smooth = True
    def col(bm):
        d = (piv - Vector((-0.62, -0.33, 0.88)))
        M = Matrix.Translation((piv + Vector((-0.62, -0.33, 0.88))) / 2) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.03, radius2=0.03, depth=d.length, matrix=M)
    mesh_obj('Steering_Column', col, ['Dash'], C, smooth=40)
    # gear lever + knob
    rbox('Gear_Lever', (-0.22, 0, 0.56), (0.015, 0.015, 0.22), 'Black', 0.006, C, rot=(0, math.radians(-15), 0))
    def knob(bm):
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=0.03, matrix=Matrix.Translation((-0.19, 0, 0.67)))
    o = mesh_obj('Gear_Knob', knob, ['Black'], C)
    for p in o.data.polygons: p.use_smooth = True
    for i, y in enumerate((-0.40, -0.30, -0.22)):
        rbox(f'Pedal_{i}', (-0.70, y, 0.48), (0.02, 0.06, 0.08), 'Black', 0.005, C, rot=(0, math.radians(-25), 0))
    # front seats
    for s, side in ((-1, 'L'), (1, 'R')):
        y = s * 0.34
        rbox(f'Seat_{side}_Base', (0.08, y, 0.43), (0.42, 0.40, 0.10), 'Seat_Dark', 0.02, C)
        rbox(f'Seat_{side}_Cushion', (0.06, y, 0.54), (0.50, 0.47, 0.13), 'Seat_Tan', 0.05, C, sub=1)
        rbox(f'Seat_{side}_Back', (0.36, y, 0.88), (0.13, 0.47, 0.62), 'Seat_Tan', 0.05, C, rot=(0, math.radians(-14), 0), sub=1)
        rbox(f'Seat_{side}_Headrest', (0.44, y, 1.30), (0.09, 0.27, 0.17), 'Seat_Tan', 0.04, C, rot=(0, math.radians(-10), 0), sub=1)
        rbox(f'Seat_{side}_Post', (0.44, y, 1.21), (0.02, 0.12, 0.06), 'Chrome', 0.005, C)
        # door cards and rear side trims
        rbox(f'DoorCard_{side}', (0.02, s * 0.735, 0.78), (1.10, 0.03, 0.56), 'Trim', 0.02, C)
        rbox(f'Armrest_{side}', (0.05, s * 0.71, 0.84), (0.40, 0.05, 0.05), 'Plastic_Grey', 0.015, C)
        rbox(f'RearTrim_{side}', (1.12, s * 0.735, 0.78), (0.95, 0.03, 0.56), 'Trim', 0.02, C)
    # rear bench
    rbox('Rear_Cushion', (1.12, 0, 0.56), (0.48, 1.20, 0.15), 'Seat_Tan', 0.05, C, sub=1)
    rbox('Rear_Back', (1.42, 0, 0.92), (0.13, 1.20, 0.58), 'Seat_Tan', 0.05, C, rot=(0, math.radians(-12), 0), sub=1)
    rbox('Parcel_Shelf', (1.62, 0, 1.08), (0.22, 1.30, 0.02), 'Dash', 0.005, C)
    rbox('Headliner', (0.60, 0, 1.575), (1.55, 1.10, 0.015), 'Headliner', 0.006, C)
    rbox('Rearview_Mirror', (-0.36, 0, 1.52), (0.025, 0.22, 0.06), 'Plastic_Dark', 0.015, C)
    li = D.lights.new('CabinLight', 'AREA'); li.energy = 25.0; li.size = 1.0; li.color = (1.0, 0.9, 0.8)
    o = D.objects.new('CabinLight', li); coll(C).objects.link(o); o.parent = ROOT
    o.location = (0.2, 0, 1.45)

# ------------------------------------------------------------------ wheels
TIRE = [(0.0, -0.086), (0.18, -0.086), (0.20, -0.096), (0.262, -0.106), (0.287, -0.097), (0.298, -0.077),
        (0.300, -0.03), (0.300, 0.03), (0.298, 0.077), (0.287, 0.097), (0.262, 0.106), (0.215, 0.104), (0.185, 0.098)]
HUB = [(0.185, 0.098), (0.178, 0.104), (0.168, 0.112), (0.150, 0.118), (0.128, 0.117), (0.118, 0.111),
       (0.108, 0.112), (0.085, 0.121), (0.055, 0.126), (0.050, 0.127), (0.047, 0.135), (0.025, 0.139), (0.0, 0.140)]

def wheels():
    for k, (x, s) in WHEELS.items():
        def b(bm, s=s):
            k_r = WR / 0.30
            prof = [(r * k_r, s * a) for r, a in TIRE + HUB[1:]]
            mi = [0] * (len(TIRE) - 1) + [1] * (len(HUB) - 1)
            lathe_bm(bm, prof, (0, 0, 0), 72, mi)
        o = mesh_obj('Wheel_' + k, b, ['Tire', 'Hubcap'], 'Wheels')
        for p in o.data.polygons: p.use_smooth = True
        o.location = (x, s * TRACK_Y, WR)
        o.rotation_mode = 'XYZ'

# ------------------------------------------------------------------ stage (camera + light match)
def aim(o, t):
    o.rotation_euler = (Vector(t) - o.location).to_track_quat('-Z', 'Y').to_euler()

def stage():
    """camera solved against drafts/fiat_panda_pixar.png; lights tuned against its colours"""
    cam = SC.camera
    cam.location = (-9.062, -9.9993, 2.6907); cam.rotation_euler = (1.43618, -0.00197, -0.73172)
    cam.data.lens = 125.55
    k = D.objects['Light']; k.data.energy = 800; k.data.color = (1.0, 0.98, 0.96)
    k.location = (-3.5, -2.0, 6.5); aim(k, (0, 0, 0.6))
    f = D.objects['SideFill']; f.data.energy = 40; f.data.color = (1.0, 0.92, 0.85)
    g = D.objects['FloorGlow']; g.data.energy = 20; g.data.color = (1.0, 0.18, 0.05)
    g.data.size, g.data.size_y = 1.4, 2.0; g.location = (-1.70, -0.30, 0.32); aim(g, (-1.70, -0.30, 0.0))
    for n in ('HeadL', 'HeadR'):
        D.objects[n].data.energy = 4.0
    nt = D.materials['Cyc_Pastel'].node_tree
    for n in nt.nodes:
        if n.type == 'MAP_RANGE' and abs(n.inputs['From Min'].default_value - 0.3) < 1e-3:
            n.inputs['To Max'].default_value = 0.55          # floor darker than the wall
    gl = next(n for n in SC.compositing_node_group.nodes if n.bl_idname == 'CompositorNodeGlare')
    gl.inputs['Threshold'].default_value = 1.0; gl.inputs['Strength'].default_value = 0.8
    gl.inputs['Size'].default_value = 0.7; gl.inputs['Tint'].default_value = (1.0, 0.85, 0.6, 1)
    SC.frame_set(20)

# ------------------------------------------------------------------ main
def main():
    global ROOT
    clear_old_car()
    make_materials()
    car = D.collections.new('Panda_Car'); SC.collection.children.link(car); COLL['Panda_Car'] = car
    ROOT = D.objects.new('Panda', None); car.objects.link(ROOT)
    ROOT.empty_display_type = 'PLAIN_AXES'
    wsm, wsL, rwm, rwL = build_body()
    arch_flares()
    front_end()
    rear_end()
    side_parts(wsm, wsL, rwm, rwL)
    interior()
    wheels()
    stage()
    bpy.context.view_layer.update()
    meshes = [o for o in car.all_objects if o.type == 'MESH']
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in meshes)
    print('BUILD objects', len(meshes), 'tris', tris, 'materials', len(MAT),
          'body dims', tuple(round(v, 3) for v in D.objects['Body'].dimensions))

main()
if OUT:
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
