"""Render the slider fist (all curl sliders = 1, LEFT hand) from views around the palm/front, to compare with the owner's
fist drawing. blender -b -P fist_views.py -- IN.blend OUTDIR [thumb overrides: --ax --f1x --f2 --f3 as in thumb_try]"""
import math
import os
import sys

import bpy
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
src, out = a[0], a[1]
g = lambda k, d=None: a[a.index(k) + 1] if k in a else d
bpy.ops.wm.open_mainfile(filepath=src)
os.makedirs(out, exist_ok=True)
rig = bpy.data.objects["RIG_Human"]
P = rig.pose.bones
R = math.radians


def con(bone, s):
    return next((c for c in P[bone].constraints if c.type == "TRANSFORM" and c.subtarget == f"curl_thumb.{s}"), None)


# optional thumb amplitude overrides (left hand; right mirrored by the stored signs)
for s in "LR":
    c1, c2, c3 = con(f"MCH-thumb.01_drv.{s}", s), con(f"MCH-thumb.02_drv.{s}", s), con(f"MCH-thumb.03_drv.{s}", s)
    sg = lambda v: 1 if v >= 0 else -1
    if g("--f1x") and c1:
        c1.to_max_x_rot = sg(c1.to_max_x_rot) * R(float(g("--f1x")))
    if g("--f1z") and c1:
        c1.to_max_z_rot = (1 if s == "L" else -1) * R(float(g("--f1z")))
    if g("--ax"):
        c2.to_max_x_rot = sg(c2.to_max_x_rot) * R(float(g("--ax")))
    if g("--f2"):
        c2.to_max_z_rot = sg(c2.to_max_z_rot) * R(float(g("--f2")))
    if g("--f3"):
        c3.to_max_z_rot = sg(c3.to_max_z_rot) * R(float(g("--f3")))
    print("THUMB", s, [round(math.degrees(v)) for v in (c1.to_max_x_rot, c1.to_max_z_rot, c2.to_max_x_rot, c2.to_max_z_rot, c3.to_max_z_rot)])

# optional finger target changes (deg added to MCP / PIP / DIP slider amplitude, sign kept)
dd = [float(g(k, 0)) for k in ("--dmcp", "--dpip", "--ddip")]
if any(dd):
    for s in "LR":
        for f in ("index", "middle", "ring", "pinky"):
            for j, dv in zip((1, 2, 3), dd):
                c = next(c for c in P[f"MCH-f_{f}.0{j}_drv.{s}"].constraints if c.type == "TRANSFORM" and c.subtarget == f"curl_{f}.{s}")
                v = c.to_max_x_rot
                c.to_max_x_rot = v + (1 if v >= 0 else -1) * R(dv)
    print("FINGERS +", dd)

for f in ("index", "middle", "ring", "pinky", "thumb"):
    for s in "LR":
        h = P[f"curl_{f}.{s}"]
        h.location.y = next(c for c in h.constraints if c.type == "LIMIT_LOCATION").max_y
bpy.context.view_layer.update()

sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.render.resolution_x, sc.render.resolution_y = 440, 520
for o in sc.objects:
    if o.type == "ARMATURE" or o.name.startswith("WGT"):
        o.hide_render = True
cam = bpy.data.objects.new("CamT", bpy.data.cameras.new("CamT"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = 0.16; cam.data.clip_start = 0.01
hd = lambda n: rig.matrix_world @ rig.data.bones[n].head_local
s = "L"
c = (hd(f"ORG-f_middle.01.{s}") + hd(f"ORG-hand.{s}")) / 2
along = (hd(f"ORG-f_middle.01.{s}") - hd(f"ORG-hand.{s}")).normalized()
lat = (hd(f"ORG-f_index.01.{s}") - hd(f"ORG-f_pinky.01.{s}")).normalized()
palm = along.cross(lat).normalized()          # +palm = palm side (checked on renders)
c = c + along * 0.01
views = {"A_palm": (0, 0), "B_palm_fwd30": (30, 0), "C_palm_fwd55": (55, 0), "D_fwd55_radial25": (55, 25)}
if "--allviews" in a:   # look for anything poking out: wrist side of the palm, ulnar side, back, fingertip end
    views = {"E_palm_from_wrist": (-50, 0), "F_ulnar": (0, -80), "G_back": (180, 0), "H_tips_end": (90, 0)}
for name, (fwd, rad) in views.items():
    d = (palm * math.cos(R(fwd)) + along * math.sin(R(fwd))).normalized()
    d = (d * math.cos(R(rad)) + lat * math.sin(R(rad))).normalized()
    cam.location = c + d * 0.5
    # keep the forearm "down" in frame like the drawing: up vector = along (fingers up)
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    upv = along - d * along.dot(d)
    m = cam.matrix_world.to_3x3()
    z = d.normalized(); y = upv.normalized(); x = y.cross(z)
    from mathutils import Matrix
    cam.matrix_world = Matrix.Translation(c + d * 0.5) @ Matrix((x, y, z)).transposed().to_4x4()
    sc.render.filepath = os.path.join(out, name + ".png")
    bpy.ops.render.render(write_still=True)
if g("--save"):
    bpy.data.objects.remove(cam)
    for f in ("index", "middle", "ring", "pinky", "thumb"):
        for s in "LR":
            P[f"curl_{f}.{s}"].location.y = 0
    bpy.ops.wm.save_as_mainfile(filepath=g("--save"), compress=True)
    print("SAVED", g("--save"))
