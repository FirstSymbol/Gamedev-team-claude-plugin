"""Thumb hinge proof: camera looks ALONG the mesh hinge axis of the thumb (so a true flexion stays in the image plane), then
looks at the nail (so any sideways drift shows). Poses: thumb.02 / thumb.03 bent by R Z (left hand, +Z) 0 / 40 / 80.
Also prints how much of the tip motion is sideways (along the mesh hinge). blender -b -P thumb_hinge_view.py -- IN OUTDIR"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=a[0])
out = a[1]
os.makedirs(out, exist_ok=True)
rig = bpy.data.objects["RIG_Human"]
P, arm, Rw = rig.pose.bones, rig.data, rig.matrix_world
mo = next(o for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers) and len(o.data.vertices) > 5000)
gn = {vg.index: vg.name for vg in mo.vertex_groups}
s = "L"
dom = [gn.get(max(v.groups, key=lambda g: g.weight).group) if v.groups else None for v in mo.data.vertices]
CO = np.array([tuple(mo.matrix_world @ v.co) for v in mo.data.vertices])


def mesh_hinge(j):
    b = arm.bones[f"DEF-thumb.0{j}.{s}"]
    h, t = Rw @ b.head_local, Rw @ b.tail_local
    y = np.array((t - h).normalized())
    pts = CO[[i for i, d in enumerate(dom) if d == f"DEF-thumb.0{j}.{s}"]] - np.array(h)
    al = pts @ y
    k = (al > 0.2 * b.length) & (al < 0.85 * b.length)
    perp = pts[k] - np.outer(al[k], y)
    w, v = np.linalg.eigh(np.cov(perp.T))
    return Vector(v[:, 2]).normalized(), Vector(v[:, 1]).normalized(), (h + t) / 2


def tip():
    bpy.context.view_layer.update()
    return (Rw @ P[f"DEF-thumb.03.{s}"].tail).copy()


hz3, nail3, mid3 = mesh_hinge(3)
hz2, nail2, mid2 = mesh_hinge(2)
for j, hz in ((2, hz2), (3, hz3)):
    t0 = tip()
    P[f"thumb.0{j}.{s}"].rotation_euler = (0, 0, math.radians(60))
    d = tip() - t0
    P[f"thumb.0{j}.{s}"].rotation_euler = (0, 0, 0)
    print(f"HINGE thumb.0{j}: tip moved {d.length*1000:.1f} mm, sideways share {abs(d.normalized().dot(hz)):.2f}")

sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.render.resolution_x = sc.render.resolution_y = 420
for o in sc.objects:
    if o.type == "ARMATURE" or o.name.startswith("WGT"):
        o.hide_render = True
cam = bpy.data.objects.new("CamT", bpy.data.cameras.new("CamT"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = 0.11; cam.data.clip_start = 0.01
c = mid2
yb = (Rw @ arm.bones[f"DEF-thumb.02.{s}"].tail_local - Rw @ arm.bones[f"DEF-thumb.02.{s}"].head_local).normalized()


def look(d, up):
    z = d.normalized(); y = (up - z * up.dot(z)).normalized(); x = y.cross(z)
    cam.matrix_world = Matrix.Translation(c + z * 0.4) @ Matrix((x, y, z)).transposed().to_4x4()


for tag, z2, z3 in (("a_rest", 0, 0), ("b_40", 40, 40), ("c_80", 55, 80)):
    P[f"thumb.02.{s}"].rotation_euler = (0, 0, math.radians(z2))
    P[f"thumb.03.{s}"].rotation_euler = (0, 0, math.radians(z3))
    bpy.context.view_layer.update()
    for vn, d in (("1side", hz2), ("2nail", -nail2)):
        look(d, yb)
        sc.render.filepath = os.path.join(out, f"{vn}_{tag}.png")
        bpy.ops.render.render(write_still=True)
