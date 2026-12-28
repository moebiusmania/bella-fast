"""Procedural clean body for the Fiat Panda scene.

Run headless on models/fiat_panda_3d.blend:
    blender -b models/fiat_panda_3d.blend -P models/panda_body_build.py -- OUT.blend

Proportions are traced from drafts/views/03_side_left.png (k = 0.00365 m/px,
front wheel centre x=-1.10, ground z=0). Car faces -X, +Z up.
The old AI-generated body is moved to a hidden, render-excluded collection.
"""
import bpy, bmesh, math, sys
import numpy as np
from mathutils import Vector

OUT = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else None
D = bpy.data
SC = bpy.context.scene

def interp(pts, x):
    xs, ys = zip(*pts)
    return float(np.interp(x, xs, ys))

# ---------------------------------------------------------------- profile
ZT = [(-1.60, 0.87), (-1.52, 0.905), (-1.30, 0.95), (-1.00, 0.99), (-0.84, 1.03), (-0.76, 1.06),
      (-0.74, 1.075), (-0.36, 1.565), (-0.32, 1.605), (-0.26, 1.622), (0.0, 1.628), (1.20, 1.628),
      (1.27, 1.62), (1.31, 1.60), (1.34, 1.57), (1.585, 1.07), (1.62, 1.0), (1.66, 0.98)]
ZB = [(-1.60, 0.32), (-1.50, 0.26), (-1.40, 0.25), (1.50, 0.25), (1.62, 0.30), (1.66, 0.32)]
WL = [(-1.60, 0.735), (-1.45, 0.765), (-1.0, 0.775), (1.3, 0.78), (1.55, 0.77), (1.66, 0.74)]
WT = [(-1.60, 0.70), (-0.76, 0.71), (-0.34, 0.63), (1.30, 0.63), (1.58, 0.65), (1.62, 0.70), (1.66, 0.70)]
XS = [-1.60, -1.575, -1.53, -1.45, -1.30, -1.10, -0.95, -0.84, -0.78, -0.74, -0.66, -0.56, -0.46,
      -0.38, -0.34, -0.30, -0.24, -0.10, 0.15, 0.45, 0.75, 1.00, 1.18, 1.25, 1.30, 1.34, 1.40,
      1.47, 1.54, 1.585, 1.615, 1.64, 1.66]

def section(x, shrink=1.0):
    zb, zt, wl, wt = interp(ZB, x), interp(ZT, x), interp(WL, x), interp(WT, x)
    zbelt = min(1.02, zt - 0.07)
    h = zt - zbelt
    z5, z6 = zbelt + 0.15 * h, zbelt + 0.88 * h
    w5 = wl - 0.02 - 0.05 * min(max((h - 0.1) / 0.4, 0), 1)
    half = [(0.0, zb), (wl - 0.07, zb), (wl - 0.01, zb + 0.03), (wl, zb + 0.10), (wl, zbelt - 0.06),
            (wl - 0.004, zbelt), (w5, z5), (wt, z6), (wt - 0.06, zt), (wt * 0.5, zt + 0.006), (0.0, zt + 0.008)]
    loop = half + [(-y, z) for y, z in reversed(half[1:-1])]
    if shrink != 1.0:
        zc = (zb + zt) / 2
        loop = [(y * shrink, zc + (z - zc) * shrink) for y, z in loop]
    return [(x, y, z) for y, z in loop]

def build_loft():
    bm = bmesh.new()
    rings = []
    # front cap (concentric coplanar loops), body stations, rear cap
    for s in (0.0, 0.4, 0.75):
        rings.append(section(XS[0], s))
    for x in XS:
        rings.append(section(x, 0.985 if x in (XS[0], XS[-1]) else 1.0))
    for s in (0.75, 0.4, 0.0):
        rings.append(section(XS[-1], s))
    vrings = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(vrings[0])
    for a, b in zip(vrings, vrings[1:]):
        for j in range(n):
            q = [a[j], a[(j + 1) % n], b[(j + 1) % n], b[j]]
            try:
                bm.faces.new(q)
            except ValueError:
                pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    # degenerate faces after collapsing the cap centres
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = D.meshes.new("PandaBody_cage")
    bm.to_mesh(me); bm.free()
    return me

# ---------------------------------------------------------------- helpers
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

def prism(bm, poly3_a, poly3_b):
    va = [bm.verts.new(p) for p in poly3_a]
    vb = [bm.verts.new(p) for p in poly3_b]
    n = len(va)
    bm.faces.new(va); bm.faces.new(list(reversed(vb)))
    for i in range(n):
        bm.faces.new([va[i], vb[i], vb[(i + 1) % n], va[(i + 1) % n]])

def box(bm, c, size):
    r = bmesh.ops.create_cube(bm, size=1.0)
    for v in r['verts']:
        v.co = Vector((c[0] + v.co.x * size[0], c[1] + v.co.y * size[1], c[2] + v.co.z * size[2]))

def seg_slab(bm, p, q, ylo, yhi, t=0.005):
    """thin slab along segment p->q in the xz plane, spanning y in [ylo, yhi]"""
    p, q = Vector(p), Vector(q)
    d = (q - p).normalized(); nrm = Vector((-d.y, d.x)) * t / 2
    ext = d * 0.004
    quad = [p - ext + nrm, q + ext + nrm, q + ext - nrm, p - ext - nrm]
    prism(bm, [(a.x, ylo, a.y) for a in quad], [(a.x, yhi, a.y) for a in quad])

def new_obj(name, me, mats, parent, coll):
    if name in D.objects:
        D.objects.remove(D.objects[name])
    o = D.objects.new(name, me)
    coll.objects.link(o)
    for m in mats:
        me.materials.append(D.materials[m])
    o.parent = parent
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
        e.smooth = e.calc_face_angle(0) < lim
    bm.to_mesh(me); bm.free()

# ---------------------------------------------------------------- windows (2D)
WS_O, WS_T = Vector((-0.74, 1.075)), Vector((-0.36, 1.565))
RW_O, RW_T = Vector((1.585, 1.07)), Vector((1.34, 1.57))

def plane_map(O, T, outward):
    d2 = (T - O).normalized()
    d = Vector((d2.x, 0, d2.y)); Y = Vector((0, 1, 0))
    n = Y.cross(d) if outward == 'front' else d.cross(Y)
    if (outward == 'front' and n.x > 0) or (outward == 'rear' and n.x < 0):
        n = -n
    o3 = Vector((O.x, 0, O.y))
    return lambda u, v, w=0.0: o3 + Y * u + d * v + n * w, (T - O).length

def ws_poly(L, wb, wt_, vb=0.012, vt=None):
    vt = L - 0.02 if vt is None else vt
    return fillet([(-wb, vb), (wb, vb), (wt_, vt), (-wt_, vt)], [0.05, 0.05, 0.07, 0.07])

FRONT_WIN = fillet([(-0.43, 1.06), (0.42, 1.06), (0.42, 1.53), (-0.195, 1.53)], [0.02, 0.04, 0.04, 0.05])
QTR_WIN = fillet([(0.53, 1.06), (1.18, 1.06), (1.245, 1.535), (0.53, 1.535)], [0.03, 0.10, 0.05, 0.03])

def side_y(z):  # outer greenhouse surface at height z (from section P5..P6)
    return 0.74 - 0.247 * (z - 1.11)

# ---------------------------------------------------------------- build
def main():
    car = D.objects['FiatPanda']
    coll = car.users_collection[0]
    old = D.collections.get('Old_AI_Body') or D.collections.new('Old_AI_Body')
    if old.name not in SC.collection.children:
        SC.collection.children.link(old)
    for n in [o.name for o in D.objects if o.name.startswith(('Surround_', 'Seal_', 'Glass_', 'ArchLip_', 'ArchLiner_'))] + ['Front_Panel', 'Front_Bumper']:
        o = D.objects.get(n)
        if o is None: continue
        if n.startswith(('Glass_', 'ArchLip_', 'ArchLiner_', 'Seal_', 'Surround_')):
            D.objects.remove(o)
        else:
            for c in o.users_collection: c.objects.unlink(o)
            old.objects.link(o)
    # old AI body: keep as hidden reference, new body takes over its role as the car root
    root = D.objects.get('Panda') or D.objects.new('Panda', None)
    if root.name not in coll.objects: coll.objects.link(root)
    for o in D.objects:
        if o.parent == car:
            mw = o.matrix_world.copy(); o.parent = root; o.matrix_world = mw
    for c in car.users_collection: c.objects.unlink(car)
    old.objects.link(car)
    vl = bpy.context.view_layer.layer_collection.children.get(old.name)
    if vl: vl.exclude = True
    old.hide_render = True

    # wheels: smaller (r=0.285), placed per side reference
    for wn, x in (('Wheel_FL', -1.10), ('Wheel_FR', -1.10), ('Wheel_RL', 1.083), ('Wheel_RR', 1.083)):
        w = D.objects[wn]; s = 1 if w.location.y > 0 else -1
        w.location = (x, s * 0.655, 0.31)
        w.scale = (0.945, 1.0, 0.945)
    WC = {k: D.objects['Wheel_' + k].location.copy() for k in ('FL', 'FR', 'RL', 'RR')}

    # body loft -> subsurf -> skin
    body = new_obj('Body', build_loft(), ['Body_LightGrey'], root, coll)
    m = body.modifiers.new('sub', 'SUBSURF'); m.levels = m.render_levels = 3
    m = body.modifiers.new('skin', 'SOLIDIFY'); m.thickness = 0.025; m.offset = -1; m.use_even_offset = True
    bake(body)

    # cutters
    cbm = bmesh.new()
    wsm, wsL = plane_map(WS_O, WS_T, 'front')
    pol = ws_poly(wsL, 0.58, 0.53, 0.012, wsL - 0.01)
    prism(cbm, [wsm(p.x, p.y, -0.15) for p in pol], [wsm(p.x, p.y, 0.15) for p in pol])
    rwm, rwL = plane_map(RW_O, RW_T, 'rear')
    pol = ws_poly(rwL, 0.58, 0.52, 0.02, rwL - 0.04)
    prism(cbm, [rwm(p.x, p.y, -0.15) for p in pol], [rwm(p.x, p.y, 0.15) for p in pol])
    for s in (1, -1):
        for poly in (FRONT_WIN, QTR_WIN):
            prism(cbm, [(p.x, s * 0.45, p.y) for p in poly], [(p.x, s * 1.0, p.y) for p in poly])
        for k, L in WC.items():
            if (L.y > 0) != (s > 0): continue
            circ = [(L.x + 0.375 * math.cos(a), L.z + 0.375 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 64, endpoint=False)]
            prism(cbm, [(x, s * 0.45, z) for x, z in circ], [(x, s * 1.0, z) for x, z in circ])
        # door seam
        door = [(-0.66, 0.39), (-0.66, 0.98), (-0.461, 1.076), (-0.23, 1.55), (-0.21, 1.575), (0.50, 1.575), (0.50, 0.39)]
        door = fillet(door + [], [0.04, 0.05, 0.02, 0.02, 0.03, 0.04, 0.04], n=3)
        for a, b in zip(door, door[1:] + door[:1]):
            seg_slab(cbm, a, b, s * 0.45, s * 1.0)
        # hood side seams (thin in y)
        box(cbm, (-1.21, s * 0.665, 0.98), (0.82, 0.005, 0.45))
        # tailgate verticals
        box(cbm, (1.62, s * 0.60, 0.82), (0.30, 0.005, 0.40))
    box(cbm, (-0.80, 0, 1.05), (0.005, 1.33, 0.30))      # cowl seam
    box(cbm, (-1.58, 0, 0.855), (0.16, 1.44, 0.005))     # hood front edge
    box(cbm, (1.65, 0, 0.62), (0.20, 1.20, 0.005))       # tailgate bottom
    bmesh.ops.recalc_face_normals(cbm, faces=cbm.faces)
    cme = D.meshes.new('cutters'); cbm.to_mesh(cme); cbm.free()
    cut = new_obj('BodyCutters', cme, [], None, coll)
    cut.hide_render = True
    b = body.modifiers.new('cut', 'BOOLEAN'); b.operation = 'DIFFERENCE'; b.solver = 'EXACT'
    b.object = cut; b.use_self = True; b.use_hole_tolerant = True
    bake(body)
    D.objects.remove(cut); D.meshes.remove(cme)
    smooth_sharp(body.data)

    # glass panes + rubber seals
    def pane(name, pts3, thick=0.004):
        bm = bmesh.new(); vs = [bm.verts.new(p) for p in pts3]; bm.faces.new(vs)
        me = D.meshes.new(name); bm.to_mesh(me); bm.free()
        o = new_obj(name, me, ['Glass_Clear'], root, coll)
        m = o.modifiers.new('t', 'SOLIDIFY'); m.thickness = thick; m.offset = 0
        return o
    def seal(name, outer3, inner3):
        bm = bmesh.new(); a = [bm.verts.new(p) for p in outer3]; c = [bm.verts.new(p) for p in inner3]; n = len(a)
        for i in range(n): bm.faces.new([a[i], a[(i + 1) % n], c[(i + 1) % n], c[i]])
        me = D.meshes.new(name); bm.to_mesh(me); bm.free()
        for p in me.polygons: p.use_smooth = True
        o = new_obj(name, me, ['Seal_Rubber'], root, coll)
        m = o.modifiers.new('t', 'SOLIDIFY'); m.thickness = 0.012; m.offset = -1
        return o
    def inset(poly, d):
        c = sum(poly, Vector((0, 0))) / len(poly)
        return [p + (c - p).normalized() * d for p in poly]

    for nm, mp, L, wb, wt_, vb, vt in (('windshield', wsm, wsL, 0.58, 0.53, 0.012, wsL - 0.01), ('rear', rwm, rwL, 0.58, 0.52, 0.02, rwL - 0.04)):
        po = ws_poly(L, wb, wt_, vb, vt)
        pane('Glass_' + nm, [mp(p.x, p.y, -0.012) for p in ws_poly(L, wb + 0.015, wt_ + 0.015, vb - 0.015, (vt or L - 0.02) + 0.015)])
        seal('Seal_' + nm, [mp(p.x, p.y, -0.003) for p in po], [mp(p.x, p.y, -0.003) for p in inset(po, 0.02)])
    for s, side in ((1, 'R'), (-1, 'L')):
        for nm, po in (('front', FRONT_WIN), ('quarter', QTR_WIN)):
            big = inset(po, -0.015)
            pane(f'Glass_{nm}_{side}', [(p.x, s * (side_y(p.y) - 0.012), p.y) for p in big])
            seal(f'Seal_{nm}_{side}', [(p.x, s * (side_y(p.y) - 0.003), p.y) for p in po],
                 [(p.x, s * (side_y(p.y) - 0.003), p.y) for p in inset(po, 0.02)])

    # bumpers (U shape in plan, bevelled)
    def bumper(name, xf, xb, z0, z1, front):
        sgn = -1 if front else 1
        outer = [(xb, 0.81), (xf, 0.81), (xf, -0.81), (xb, -0.81)]
        inner = [(xb, -0.70), (xf - sgn * 0.11, -0.70), (xf - sgn * 0.11, 0.70), (xb, 0.70)]
        po = fillet(outer, [0, 0.16, 0.16, 0], 8)[:]
        pi = fillet(inner, [0, 0.06, 0.06, 0], 6)
        poly = po + pi
        bm = bmesh.new(); vs = [bm.verts.new((x, y, z0)) for x, y in poly]
        f = bm.faces.new(vs)
        ex = bmesh.ops.extrude_face_region(bm, geom=[f])
        for v in [e for e in ex['geom'] if isinstance(e, bmesh.types.BMVert)]: v.co.z = z1
        bmesh.ops.holes_fill(bm, edges=bm.edges, sides=0)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
        me = D.meshes.new(name); bm.to_mesh(me); bm.free()
        o = new_obj(name, me, ['Bumper_Plastic'], root, coll)
        m = o.modifiers.new('bev', 'BEVEL'); m.width = 0.03; m.segments = 4; m.limit_method = 'ANGLE'
        m.harden_normals = False
        bake(o); smooth_sharp(o.data, 50)
        return o
    bumper('Front_Bumper', -1.745, -1.45, 0.27, 0.62, True)
    bumper('Rear_Bumper', 1.755, 1.45, 0.27, 0.60, False)
    for n in ('Indicator_L', 'Indicator_R', 'Front_Plate'):
        o = D.objects[n]; o.location.x -= 0.016

    # tail lights, rear plate, door handles
    def rbox(name, c, size, mat, bev=0.01):
        bm = bmesh.new(); box(bm, c, size); me = D.meshes.new(name); bm.to_mesh(me); bm.free()
        o = new_obj(name, me, [mat], root, coll)
        m = o.modifiers.new('bev', 'BEVEL'); m.width = bev; m.segments = 3
        bake(o); smooth_sharp(o.data, 50); return o
    for s, side in ((1, 'R'), (-1, 'L')):
        rbox('TailLight_' + side, (1.662, s * 0.665, 0.79), (0.03, 0.13, 0.30), 'TailLight', 0.012)
        rbox('Door_Handle_' + side, (0.40, s * 0.784, 0.90), (0.14, 0.022, 0.03), 'Plastic_Dark', 0.009)
    rbox('Rear_Plate', (1.664, 0.0, 0.735), (0.02, 0.40, 0.11), 'Plate', 0.006)

    # arch liners
    blk = 'Wheel_Black'
    for k, L in WC.items():
        s = 1 if L.y > 0 else -1
        bm = bmesh.new(); R = 0.362; segs = 40; rows = []
        for i in range(segs + 1):
            a = math.radians(-25 + 230 * i / segs)
            rows.append((bm.verts.new((L.x + R * math.cos(a), s * 0.40, L.z + R * math.sin(a))),
                         bm.verts.new((L.x + R * math.cos(a), s * 0.77, L.z + R * math.sin(a)))))
        for i in range(segs): bm.faces.new([rows[i][0], rows[i][1], rows[i + 1][1], rows[i + 1][0]])
        cv = bm.verts.new((L.x, s * 0.40, L.z))
        for i in range(segs): bm.faces.new([cv, rows[i][0], rows[i + 1][0]])
        me = D.meshes.new('ArchLiner_' + k); bm.to_mesh(me); bm.free()
        new_obj('ArchLiner_' + k, me, [blk], root, coll)

    for side in ('L', 'R'):
        for part in ('Mirror_Housing_', 'Mirror_Glass_'):
            o = D.objects.get(part + side)
            if o:
                c = sum((Vector(b) for b in o.bound_box), Vector()) / 8
                for v in o.data.vertices:
                    v.co = c + (v.co - c) * 1.45
    # bigger lamps, bolder grille slats (scaled about each part's own centre)
    def rescale(o, f):
        c = sum((Vector(b) for b in o.bound_box), Vector()) / 8
        for v in o.data.vertices:
            d = v.co - c
            v.co = c + Vector((d.x * f[0], d.y * f[1], d.z * f[2]))
    for side in ('L', 'R'):
        sy = 1 if 'R' == side else -1
        for part, k in (('Headlight_Bezel_', 1.22), ('Headlight_Rim_', 1.3), ('Headlight_Lens_', 1.3)):
            o = D.objects[part + side]; rescale(o, (1.0, k, k))
            for v in o.data.vertices: v.co.y += sy * 0.035
    for n in [f'Grille_Slat_{i}' for i in range(5)] + ['Grille_Back', 'Grille_Frame']:
        rescale(D.objects[n], (1.0, 1.12, 1.0 if 'Slat' not in n else 1.6))
    # interior mirror off the new windshield
    rv = D.objects.get('Rearview_Mirror')
    if rv:
        mw = rv.matrix_world.copy(); mw.translation = Vector((-0.40, 0, 1.47)); rv.matrix_world = mw

    tris = sum(len(p.vertices) - 2 for p in body.data.polygons)
    print("BODY tris", tris, "dims", tuple(round(v, 3) for v in body.dimensions))

main()
if OUT:
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
