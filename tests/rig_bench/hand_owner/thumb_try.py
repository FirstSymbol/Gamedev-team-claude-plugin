"""Thumb slider rework on hand_rig_v3: the slider must CURL the thumb (MCP + IP flex), not only swing it at the base.
blender -b -P thumb_try.py -- --ax 30 --az 10 --f2 40 --f3 60 --out DIR [--save OUT.blend] [--side L]
ax/az: thumb.02 adduction (X) / flex (Z) already there; f2/f3: extra flex of thumb.02 / thumb.03 about the hinge (into the palm)."""
import math
import os
import sys

import bpy
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
g = lambda k, d=None: a[a.index(k) + 1] if k in a else d
SRC = g("--src") or os.path.join(os.environ.get("HAND_DIR") or os.path.expanduser("~/OneDrive/Desktop/Human Template/rig-for-owner"), "hand_rig_v3.blend")
bpy.ops.wm.open_mainfile(filepath=SRC)
rig = bpy.data.objects["RIG_Human"]
P = rig.pose.bones
R = math.radians
ax, az, f1x, f2, f3 = (float(g("--ax", 45)), float(g("--az", 10)), float(g("--f1x", 0)), float(g("--f2", 0)), float(g("--f3", 0)))
out = g("--out")
TL = None


def zs_of(s):
    # flex direction: thumb.02 limit range was set to sgn((-10,80), -zs) -> the side with the 80 is "into the palm"
    c = next(c for c in P[f"thumb.02.{s}"].constraints if c.name == "JointLimit")
    return 1 if c.max_z > abs(c.min_z) else -1


def curl_con(bone, target):
    for c in P[bone].constraints:
        if c.type == "TRANSFORM" and c.subtarget == target:
            return c
    c = P[bone].constraints.new("TRANSFORM")
    c.name = "Curl_thumb"
    c.target = rig; c.subtarget = target; c.target_space = "LOCAL"; c.owner_space = "LOCAL"
    c.map_from = "LOCATION"; c.from_min_y = 0.0
    ref = next(cc for cc in P[f"MCH-thumb.02_drv.{target[-1]}"].constraints if cc.type == "TRANSFORM")
    c.from_max_y = ref.from_max_y
    c.map_to = "ROTATION"; c.mix_mode_rot = "ADD"; c.use_motion_extrapolate = False
    for k in "xyz":
        setattr(c, f"map_to_{k}_from", "Y"); setattr(c, f"to_min_{k}_rot", 0.0); setattr(c, f"to_max_{k}_rot", 0.0)
    return c


for s in "LR":
    t = f"curl_thumb.{s}"
    zs = zs_of(s)
    sx = 1 if a.count("--mirror") == 0 or s == "L" else 1
    c2 = curl_con(f"MCH-thumb.02_drv.{s}", t)
    old_x = math.degrees(c2.to_max_x_rot)
    sgn_x = 1 if old_x >= 0 else -1
    c2.to_max_x_rot = R(sgn_x * ax)
    c2.to_max_z_rot = R(zs * az) + R(zs * f2)
    c3 = curl_con(f"MCH-thumb.03_drv.{s}", t)
    c3.to_max_x_rot = 0.0; c3.to_max_z_rot = R(zs * f3)
    if f1x:
        c1 = curl_con(f"MCH-thumb.01_drv.{s}", t)
        c1.to_max_x_rot = R(sgn_x * f1x)
    print("THUMB", s, "zs", zs, "x", round(sgn_x * ax), "z02", round(zs * (az + f2)), "z03", round(zs * f3))


def hand_frame(s):
    hd = lambda n: rig.matrix_world @ rig.data.bones[n].head_local
    c = (hd(f"ORG-f_middle.01.{s}") + hd(f"ORG-hand.{s}")) / 2
    along = (hd(f"ORG-f_middle.01.{s}") - hd(f"ORG-hand.{s}")).normalized()
    lat = (hd(f"ORG-f_index.01.{s}") - hd(f"ORG-f_pinky.01.{s}")).normalized()
    nrm = along.cross(lat).normalized()
    return c, along, lat, nrm


if out:
    os.makedirs(out, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_x = sc.render.resolution_y = 640
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "SINGLE"
    sc.render.film_transparent = False
    for o in sc.objects:
        if o.type == "ARMATURE" or o.name.startswith("WGT"):
            o.hide_render = True
    cam = bpy.data.objects.new("CamT", bpy.data.cameras.new("CamT"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 0.17
    cam.data.clip_start = 0.01
    s = g("--side", "L")
    for val in (0.0, 1.0):
        for f in ("index", "middle", "ring", "pinky", "thumb"):
            h = P[f"curl_{f}.{s}"]
            lim = next(c for c in h.constraints if c.type == "LIMIT_LOCATION")
            h.location.y = lim.max_y * val
        bpy.context.view_layer.update()
        c, along, lat, nrm = hand_frame(s)
        c = c + along * 0.02
        for name, d in (("radial", lat), ("palm", -nrm), ("front", along), ("back", nrm)):
            cam.location = c + d * 0.5
            cam.rotation_euler = (-d).to_track_quat("-Z", "Z").to_euler()
            sc.render.filepath = os.path.join(out, f"v{int(val)}_{name}.png")
            bpy.ops.render.render(write_still=True)
    for f in ("index", "middle", "ring", "pinky", "thumb"):
        P[f"curl_{f}.{s}"].location.y = 0
if g("--save"):
    for o in list(bpy.data.objects):
        if o.name == "CamT":
            bpy.data.objects.remove(o)
    bpy.ops.wm.save_as_mainfile(filepath=g("--save"), compress=True)
    print("SAVED", g("--save"))
