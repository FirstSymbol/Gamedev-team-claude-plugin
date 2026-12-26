"""gait_clip: walk and run on a biped built in code (rotated, scaled, off origin), judged by the bench metrics; optional real rig.

Run: blender -b --factory-startup --python-exit-code 1 -P tests/blender/test_gait_clip.py
The judge (tests/clipgen_bench/metrics.py, grade_clip.py) does not import the tool. The real rig is skipped when the asset is missing.
"""
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "clipgen_bench"))
from _testpaths import SCRIPTS  # noqa: E402,F401
import gait_clip as T  # noqa: E402
import grade_clip as GC  # noqa: E402

T0, FAIL = time.time(), []


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name, info, flush=True)
    if not ok:
        FAIL.append(name)


def biped(rename=None, flip=False):
    """A 1.75 m stick figure facing -Y with box feet. Mixamo style names; flip = the .L names sit on the right side."""
    bones = [("Root", None, (0, 0, 0), (0, 0.2, 0)), ("Hips", "Root", (0, 0, 0.95), (0, 0, 1.05)), ("Spine", "Hips", (0, 0, 1.05), (0, 0, 1.25)),
             ("Spine1", "Spine", (0, 0, 1.25), (0, 0, 1.45)), ("Neck", "Spine1", (0, 0, 1.45), (0, 0, 1.55)), ("Head", "Neck", (0, 0, 1.55), (0, 0, 1.75))]
    for side, x in (("Left", 1), ("Right", -1)):
        q = {"Left": "Right", "Right": "Left"}[side] if flip else side
        bones += [(q + "UpLeg", "Hips", (0.1 * x, 0, 0.90), (0.1 * x, -0.01, 0.49)), (q + "Leg", q + "UpLeg", (0.1 * x, -0.01, 0.49), (0.1 * x, 0, 0.08)),
                  (q + "Foot", q + "Leg", (0.1 * x, 0, 0.08), (0.1 * x, -0.13, 0.02)), (q + "ToeBase", q + "Foot", (0.1 * x, -0.13, 0.02), (0.1 * x, -0.20, 0.02)),
                  (q + "Arm", "Spine1", (0.18 * x, 0, 1.42), (0.46 * x, 0, 1.42)), (q + "ForeArm", q + "Arm", (0.46 * x, 0, 1.42), (0.72 * x, 0, 1.42)),
                  (q + "Hand", q + "ForeArm", (0.72 * x, 0, 1.42), (0.90 * x, 0, 1.42))]
    arm = bpy.data.objects.new("Biped", bpy.data.armatures.new("Biped"))
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for n, p, h, t in bones:
        b = arm.data.edit_bones.new((rename or {}).get(n, n))
        b.head, b.tail = h, t
        b.parent = arm.data.edit_bones[(rename or {}).get(p, p)] if p else None
    bpy.ops.object.mode_set(mode="OBJECT")
    co, faces, group = [], [], {}
    for n, p, h, t in bones:
        x = h[0]
        if n.endswith("Foot"):
            lo, hi = (x - 0.045, -0.13, 0), (x + 0.045, 0.06, 0.08)
        elif n.endswith("ToeBase"):
            lo, hi = (x - 0.045, -0.20, 0), (x + 0.045, -0.13, 0.04)
        else:
            continue
        i = len(co)
        co += [(a, b, c) for c in (lo[2], hi[2]) for a, b in ((lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1]))]
        faces += [[i + k for k in f] for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))]
        group[n] = list(range(i, i + 8))
    me = bpy.data.meshes.new("Feet")
    me.from_pydata(co, [], faces)
    ob = bpy.data.objects.new("Feet", me)
    bpy.context.scene.collection.objects.link(ob)
    for n, ix in group.items():
        ob.vertex_groups.new(name=(rename or {}).get(n, n)).add(ix, 1.0, "REPLACE")
    ob.parent = arm
    ob.modifiers.new("Armature", "ARMATURE").object = arm
    return arm


ROLE = {"pelvis": "Hips", "chest": "Spine1", "head": "Head"}
for s_, w_ in (("L", "Left"), ("R", "Right")):
    ROLE.update({f"{a}.{s_}": w_ + b for a, b in (("thigh", "UpLeg"), ("shank", "Leg"), ("foot", "Foot"), ("toe", "ToeBase"), ("uarm", "Arm"), ("farm", "ForeArm"), ("hand", "Hand"))})
SPEC = {"front": [0, -1, 0], "bones": ROLE}


def judge(arm, r, spec, kind, tag, band):
    g = GC.M.gait(GC.tracks(arm, spec, r["action"], speed=r["speed_mps"], leg_m=r["leg_m"]), kind)
    check(f"{tag}: the tool calls it clean", r["ok"], r["problems"])
    check(f"{tag}: one contact per foot, half a cycle apart", g["contacts"] == [1, 1] and abs(g["step_phase"] - 0.5) < 0.03, (g["contacts"], g["step_phase"]))
    check(f"{tag}: planted feet slide under 1 mm per frame (p95)", g["slide_mm"]["p95"] < 1.0, g["slide_mm"])
    check(f"{tag}: feet stay above the ground", g["penetration_mm"] < 6, g["penetration_mm"])
    check(f"{tag}: loop closed", g["seam_deg"] < 0.1 and g["seam_mm"] < 0.1, (g["seam_deg"], g["seam_mm"]))
    check(f"{tag}: thigh and knee follow the measured curves", min(g["in_band"]["thigh"], g["in_band"]["knee"]) >= band, g["in_band"])
    check(f"{tag}: knees bend forwards, hips lowest and highest at the right time", g["knee_range"][0] > 0 and g["bounce_phase_ok"], g["knee_range"])
    if kind == "walk":
        check(f"{tag}: arms swing against the legs", max(abs(a) for a in g["arm_leg_phase_deg"]) < 30, g["arm_leg_phase_deg"])


bpy.ops.wm.read_factory_settings(use_empty=True)
arm = biped()
for kind, v in (("walk", 0.9), ("walk", 1.3), ("run", 3.0)):
    judge(arm, T.run(armature="Biped", gait=kind, speed=v, fps=30), SPEC, kind, f"built {kind} {v}", 0.75)

# the same clip on a rotated, scaled, moved object must be the same action
def heads():
    out = []
    for f in (1, 6, 12, 20, 27):
        bpy.context.scene.frame_set(f)
        out.append([pb.head[:] for pb in arm.pose.bones])
    return np.array(out)


T.run(armature="Biped", speed=1.3, leg_m=0.9, name="Still")
h0 = heads()
arm.matrix_world = Matrix.Translation(Vector((5, -3, 2))) @ Matrix.Rotation(1.1, 4, "Z") @ Matrix.Scale(0.01, 4)
r = T.run(armature="Biped", speed=1.3, leg_m=0.9, name="Moved")
d = float(np.abs(heads() - h0).max())
check("object rotation, scale 0.01 and position change nothing", r["ok"] and d < 1e-3, (d, r["problems"]))
arm.matrix_world = Matrix()

r = T.run(armature="Biped", speed=1.3, root_motion=True, name="Travel")
bpy.context.scene.frame_set(1)
y0 = arm.pose.bones["Root"].head.y
bpy.context.scene.frame_set(r["frames"][1])
check("root motion moves the root by one stride", r["ok"] and abs((y0 - arm.pose.bones["Root"].head.y) - r["stride_m"]) < 1e-3, (r["stride_m"], r["problems"]))

for tag, kw, word in (("a speed outside the data", {"speed": 4.0}, "outside the data"), ("a missing speed", {}, "--speed"), ("an unknown armature", {"speed": 1.3, "armature": "Nobody"}, "no armature")):
    try:
        T.run(**{"armature": "Biped", **kw})
        check(f"{tag} is refused", False)
    except ValueError as e:
        check(f"{tag} is refused", word in str(e), e)

# a broken clip must be reported: hips pushed forward on one key makes the feet slide
clean = T.C.key_bones
T.C.key_bones = lambda a, cb, ch, f0: clean(a, cb, {b: (None if l_ is None else l_ + 0.02 * np.sin(np.arange(len(l_)))[:, None], q) for b, (l_, q) in ch.items()}, f0)
r = T.run(armature="Biped", speed=1.3, name="Broken")
T.C.key_bones = clean
check("sliding feet are reported", not r["ok"], r["problems"])

bpy.ops.wm.read_factory_settings(use_empty=True)
arm = biped(flip=True)
r = T.run(armature="Biped", speed=1.3, fps=30)
check("left names on the right side", r["ok"] and any("right side" in n for n in r["notes"]), r["notes"])
bpy.ops.wm.read_factory_settings(use_empty=True)
odd = {"LeftUpLeg": "bone_a", "LeftLeg": "bone_b"}
arm = biped(rename=odd)
try:
    T.run(armature="Biped", speed=1.3, fps=30)
    check("unknown leg names are refused", False)
except ValueError as e:
    check("unknown leg names are refused", "thigh.L" in str(e), e)
r = T.run(armature="Biped", speed=1.3, fps=30, roles={"thigh.L": "bone_a", "shank.L": "bone_b"})
check("a role map fixes unknown names", r["ok"], r["problems"])

for rig, band in (("quaternius_human", 0.75), ("rpg_warrior", 0.75)):
    spec = GC.specs()[rig]
    if not GC.find(spec, GC.asset_dirs()):
        print("SKIP", rig, "is not in tests/rig_bench/assets (or set STUDIO_RIG_ASSETS)")
        continue
    arm = GC.load(spec, GC.asset_dirs())
    judge(arm, T.run(armature=arm.name, speed=1.3, fps=30, leg_m=0.9), spec, "walk", rig, band)

print(f"{time.time() - T0:.1f} s")
if FAIL:
    print("FAIL test_gait_clip:", "; ".join(FAIL))
    sys.exit(1)
print("PASS test_gait_clip")
