"""Animate car1_3d.blend: lights off/on, wheel spin + steering, body roll in a fast curve.

Run after car1_build.py (idempotent, re-running replaces the animation):
    blender -b models/car1_3d.blend --python models/car1_animate.py -- --save

Rig: a Panda_Body empty (child of Panda, at the roll centre) carries every car part
except the wheels, so the body rolls while the wheels stay on the ground.
Car faces -X; the curve is a right-hand turn (towards +Y), so the body rolls to -Y.
"""
import math
import sys

import bpy

D = bpy.data
FPS = 60
DURATION = 10.4               # seconds
ROLL_CENTRE_Z = 0.30          # roll axis height (m), about the hub height
WHEEL_TURNS = 20              # whole turns over the clip, so frame END == frame START (loops)


def fr(t):
    """seconds -> frame"""
    return 1 + round(t * FPS)


FPS_START, FPS_END = fr(0), fr(DURATION)

# timeline: (seconds, value)
LIGHTS = [(0, 0.0), (0.46, 0.0), (0.54, 1.0), (8.42, 1.0), (8.5, 0.0), (9.25, 0.0), (9.33, 1.0)]
STEER_DEG = [(0, 0), (3.62, 0), (4.21, -18), (5.79, -18), (6.37, 0)]
ROLL_DEG = [(0, 0), (3.79, 0), (4.54, 4.0), (5.87, 4.0), (6.54, -0.6), (7.04, 0.3), (7.46, 0)]
SQUAT_Z = [(0, 0), (3.79, 0), (4.54, -0.012), (5.87, -0.012), (6.62, 0)]   # body settles under load


def set_interp(idblock, kind):
    ad = idblock.animation_data
    if not (ad and ad.action):
        return
    from bpy_extras import anim_utils
    cb = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    for fc in cb.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = kind


def clear(idblock):
    if idblock.animation_data:
        idblock.animation_data_clear()


def body_rig():
    root = D.objects['Panda']
    body = D.objects.get('Panda_Body')
    if body is None:
        body = D.objects.new('Panda_Body', None)
        body.empty_display_type = 'ARROWS'
        body.empty_display_size = 0.5
        for c in root.users_collection:
            c.objects.link(body)
        body.parent = root
        body.location = (0.0, 0.0, ROLL_CENTRE_Z)
    bpy.context.view_layer.update()
    movers = [o for o in root.children if o is not body and not o.name.startswith('Wheel_')]
    movers += [D.objects[n] for n in ('HeadL', 'HeadR') if n in D.objects and D.objects[n].parent is None]
    for o in movers:
        mw = o.matrix_world.copy()
        o.parent = body
        o.matrix_parent_inverse = body.matrix_world.inverted() @ mw @ o.matrix_basis.inverted()
    body.rotation_mode = 'XYZ'
    return body


def animate_body(body):
    clear(body)
    for f, d in ROLL_DEG:
        body.rotation_euler = (math.radians(d), 0, 0)
        body.keyframe_insert('rotation_euler', index=0, frame=fr(f))
    for f, dz in SQUAT_Z:
        body.location.z = ROLL_CENTRE_Z + dz
        body.keyframe_insert('location', index=2, frame=fr(f))
    body.rotation_euler = (0, 0, 0)
    body.location.z = ROLL_CENTRE_Z


def animate_wheels():
    spin = -WHEEL_TURNS * 2 * math.pi           # negative Y spin rolls the car towards -X
    for k in ('FL', 'FR', 'RL', 'RR'):
        w = D.objects['Wheel_' + k]
        clear(w)
        w.rotation_mode = 'XYZ'
        for f, a in ((FPS_START, 0.0), (FPS_END, spin)):
            w.rotation_euler[1] = a
            w.keyframe_insert('rotation_euler', index=1, frame=f)
        set_interp(w, 'LINEAR')
        if k in ('FL', 'FR'):
            for f, d in STEER_DEG:
                w.rotation_euler[2] = math.radians(d)
                w.keyframe_insert('rotation_euler', index=2, frame=fr(f))
            # keep spin linear, steering eased
            from bpy_extras import anim_utils
            cb = anim_utils.action_get_channelbag_for_slot(w.animation_data.action, w.animation_data.action_slot)
            for kp in cb.fcurves.find('rotation_euler', index=2).keyframe_points:
                kp.interpolation = 'BEZIER'
        w.rotation_euler = (0, 0, 0)


def animate_lights():
    targets = []   # (id to key, data path owner, attr, on value)
    for mname in ('Lamp', 'TailLight'):
        m = D.materials[mname]
        bsdf = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        sock = bsdf.inputs['Emission Strength']
        on = m.get('emit_on', sock.default_value)
        m['emit_on'] = on                      # remember the lit value across re-runs
        targets.append((m.node_tree, sock, 'default_value', on))
    for n in ('HeadL', 'HeadR'):
        li = D.objects[n].data
        on = li.get('energy_on', li.energy)
        li['energy_on'] = on
        targets.append((li, li, 'energy', on))
    for idb, owner, attr, on in targets:
        clear(idb)
        for f, v in LIGHTS:
            setattr(owner, attr, on * v)
            owner.keyframe_insert(attr, frame=fr(f))
        setattr(owner, attr, on)
        set_interp(idb, 'LINEAR')


def main():
    sc = bpy.context.scene
    sc.render.fps, sc.render.fps_base = FPS, 1.0
    sc.frame_start, sc.frame_end = FPS_START, FPS_END
    animate_body(body_rig())
    animate_wheels()
    animate_lights()
    sc.frame_set(FPS_START)
    if '--save' in sys.argv:
        bpy.ops.wm.save_mainfile()


main()
