"""Thumb hinge axes from the MESH: the cross-section of each thumb phalanx is wider side-to-side (nail width) than
nail-to-pad, so its MAJOR cross-section axis is the flexion hinge and the MINOR axis points nail <-> pad.
Report the angle between the current control local Z (flex axis in this rig) and the mesh hinge; with --fix, re-roll every
bone of the thumb chain (ORG/DEF/MCH/controls, both sides) so local Z = mesh hinge, with the sign that makes +Z flex
the tip toward the pad (palm side). blender -b -P thumb_axes.py -- IN.blend [--fix OUT.blend]"""
import math
import re
import sys

import bpy
import numpy as np
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=a[0])
rig = bpy.data.objects["RIG_Human"]
arm = rig.data
mo = next(o for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers) and len(o.data.vertices) > 5000)
gn = {vg.index: vg.name for vg in mo.vertex_groups}
Mw = mo.matrix_world
Rw = rig.matrix_world


def dom(v):
    b = max(v.groups, key=lambda g: g.weight, default=None)
    return gn.get(b.group) if b else None


D = [dom(v) for v in mo.data.vertices]
CO = np.array([tuple(Mw @ v.co) for v in mo.data.vertices])


def hinge(s, j):
    """mesh hinge axis (world) + pad direction for thumb.0j"""
    b = arm.bones[f"DEF-thumb.0{j}.{s}"]
    h, t = Rw @ b.head_local, Rw @ b.tail_local
    y = (t - h).normalized()
    ids = [i for i, d in enumerate(D) if d == f"DEF-thumb.0{j}.{s}"]
    pts = CO[ids]
    rel = pts - np.array(h)
    yy = np.array(y)
    along = rel @ yy
    keep = (along > 0.2 * b.length) & (along < 0.85 * b.length)
    perp = rel[keep] - np.outer(along[keep], yy)
    cov = np.cov(perp.T)
    w, v = np.linalg.eigh(cov)
    major = Vector(v[:, 2]).normalized()            # widest = hinge
    minor = Vector(v[:, 1]).normalized()            # nail <-> pad (thinner); eigen 0 is ~along y (projected out)
    # pad side = the minor direction pointing toward the palm centre (middle metacarpal mid point)
    pm = arm.bones[f"ORG-palm.02.{s}"] if f"ORG-palm.02.{s}" in arm.bones else arm.bones[f"ORG-hand.{s}"]
    palm_c = Rw @ ((pm.head_local + pm.tail_local) / 2)
    mid = (h + t) / 2
    pad = minor if minor.dot(palm_c - mid) > 0 else -minor
    # hinge sign: rotating about +Z by a small angle moves the tip toward the pad: d(tip) = Z x (tip-head)
    z = major if major.cross(y).dot(pad) > 0 else -major
    ratio = math.sqrt(w[2] / max(w[1], 1e-12))
    return z, pad, y, ratio, len(ids)


fix = "--fix" in a
targets = {}
for s in "LR":
    for j in (1, 2, 3):
        z, pad, y, ratio, n = hinge(s, j if j > 1 else 2)   # metacarpal: use the proximal phalanx plane (CMC flex plane)
        ctrl = arm.bones[f"thumb.0{j}.{s}"]
        cz = (Rw.to_3x3() @ ctrl.matrix_local.to_3x3().col[2]).normalized()
        ang = math.degrees(cz.angle(z))
        if cz.dot(z) < 0:          # keep each side's sign convention (R flexes about -Z): only remove the tilt
            z = -z
        print(f"AXIS thumb.0{j}.{s}: mesh hinge vs ctrl local Z {math.degrees(cz.angle(z)):5.1f} deg (cross-section width/thickness {ratio:.2f}, {n} verts)")
        targets[(s, j)] = z

if fix:
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    inv = Rw.inverted().to_3x3()
    n_roll = 0
    for eb in arm.edit_bones:
        m = re.search(r"thumb\.0([123])(_master|_drv)?\.([LR])$", eb.name)
        if not m:
            continue
        j, s = int(m.group(1)), m.group(3)
        if j == 1:                 # CMC (2-axis saddle joint) keeps its axes; only the two hinges are re-rolled
            continue
        zl = (inv @ targets[(s, j)]).normalized()
        eb.align_roll(zl)
        n_roll += 1
    bpy.ops.object.mode_set(mode="POSE")
    print("ROLLED", n_roll)
    bpy.ops.wm.save_as_mainfile(filepath=a[a.index("--fix") + 1], compress=True)
    print("SAVED")
