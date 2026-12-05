"""Case C evidence poses (blender -b): key a QA_C action on a COPY of a rig (rest, fist, jaw open, eyes look left / right,
rest) through the controls, for rig_capture.py. Usage:
  blender -b --factory-startup --python make_capture_c.py -- --blend rig.blend --out capture.blend [--rig RIG_Human]
The delivered file is never modified. Reuses the grader's control finders (finger controls, eye / jaw controls)."""
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grade_rig_c as C  # noqa: E402
import rigbench_lib as L  # noqa: E402

a = sys.argv[sys.argv.index("--") + 1:]
g = lambda k, d=None: a[a.index(k) + 1] if k in a else d
bpy.context.preferences.filepaths.use_scripts_auto_execute = True
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(g("--blend")))
rig = bpy.data.objects.get(g("--rig", "RIG_Human"))
P = C.G.Posing(rig)
ctrls = [pb for pb in rig.pose.bones if L.kind(pb.bone) == "CTRL"]
rig.animation_data_create()
rig.animation_data.action = bpy.data.actions.new("QA_C")


def key(frame):
    L.update()
    for pb in ctrls:
        pb.keyframe_insert("location", frame=frame)
        pb.keyframe_insert("rotation_quaternion" if pb.rotation_mode == "QUATERNION" else "rotation_euler", frame=frame)
        pb.keyframe_insert("scale", frame=frame)


SIGN = {sd: C.fist_sign(rig, sd, P)[0] for sd in "LR"}   # the grader's direction: fingers INTO the palm
print("FIST_SIGN", SIGN)


if "--thumb-pro" in a:
    # pro-rig thumb (study/hand-study.md): ONE adduction sweep at thumb.02 (control 1) about local X 45 deg + 10 deg flex about Z;
    # evidence of what the rest orientation of the thumb allows, instead of the grader's searched 4-slot pose
    C.thumb_curl = lambda *aa, **kk: [(1, 0, 1, 45), (1, 2, 1, 10)]


def fist():
    C.apply_fist(rig, "LR", P)       # the grader's own fist (sign + thumb axes found by search; --thumb-pro: the pro-rig thumb)


def jaw(deg=20):
    # same finder as grade_jaw (jaw or jaw_master control; Rigify names it either way); skip if the rig has none
    import re
    pb = next((p for p in rig.pose.bones if L.kind(p.bone) == "CTRL" and re.match(r"^jaw(master)?$", L.norm(p.name)[0])), None)
    if pb is None:
        print("CAPTURE_C no jaw control, jaw frame left at rest")
        return
    P.rotate(pb, pb.matrix.to_3x3() @ Vector((1, 0, 0)), deg)


def look(dx, dz=0.0):
    pb = next((p for p in rig.pose.bones if L.kind(p.bone) == "CTRL" and p.name in ("eyes", "eye_target", "eyes_target")), None)
    if pb is None:
        print("CAPTURE_C no eyes control, look frame left at rest")
        return
    P.translate(pb, (dx, 0, dz))


P.reset()
rig.data.pose_position = "POSE"
seq = [(1, lambda: None), (8, fist), (14, lambda: None), (20, jaw), (26, lambda: look(0.07)), (32, lambda: look(-0.07, 0.03)),
       (38, lambda: None)]
for fr, fn in seq:
    P.reset()
    fn()
    key(fr)
bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 38
P.reset()
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(g("--out")))
print("CAPTUREBLEND_C", rig.name)
