"""atlas_clip: a made-up recording (T-pose BVH, drifting feet) onto an A-pose figure; library recordings when they are installed.

Run: blender -b --factory-startup --python-exit-code 1 -P tests/blender/test_atlas_clip.py
"""
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path[:0] = [HERE, os.path.join(HERE, "../../plugins/studio/skills/motion-atlas/scripts")]
from _testpaths import SCRIPTS  # noqa: E402,F401
import atlas_clip as T  # noqa: E402

T0, FAIL = time.time(), []


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name, "" if ok else info, flush=True)
    if not ok:
        FAIL.append(name)


def figure(drop=50.0, k=1.0):
    """A box figure facing -Y, arms `drop` degrees below horizontal, k = size."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 30
    c, s = math.cos(math.radians(drop)), -math.sin(math.radians(drop))
    at = lambda x, d: ((0.18 + d * c) * x, 0, 1.42 + d * s)  # noqa: E731
    bones = [("Root", None, (0, 0, 0), (0, 0.2, 0)), ("Hips", "Root", (0, 0, 0.95), (0, 0, 1.05)), ("Spine", "Hips", (0, 0, 1.05), (0, 0, 1.25)),
             ("Chest", "Spine", (0, 0, 1.25), (0, 0, 1.45)), ("Neck", "Chest", (0, 0, 1.45), (0, 0, 1.55)), ("Head", "Neck", (0, 0, 1.55), (0, 0, 1.75))]
    for q, x in (("Left", 1), ("Right", -1)):
        bones += [(q + "UpLeg", "Hips", (0.1 * x, 0, 0.90), (0.1 * x, -0.01, 0.49)), (q + "Leg", q + "UpLeg", (0.1 * x, -0.01, 0.49), (0.1 * x, 0, 0.08)),
                  (q + "Foot", q + "Leg", (0.1 * x, 0, 0.08), (0.1 * x, -0.13, 0.02)), (q + "ToeBase", q + "Foot", (0.1 * x, -0.13, 0.02), (0.1 * x, -0.20, 0.02)),
                  (q + "Arm", "Chest", at(x, 0), at(x, 0.28)), (q + "ForeArm", q + "Arm", at(x, 0.28), at(x, 0.54)), (q + "Hand", q + "ForeArm", at(x, 0.54), at(x, 0.72))]
    arm = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for n, p, h, t in bones:
        b = arm.data.edit_bones.new(n)
        b.head, b.tail = [v * k for v in h], [v * k for v in t]
        b.parent = arm.data.edit_bones[p] if p else None
    bpy.ops.object.mode_set(mode="OBJECT")
    co, faces, group = [], [], {}
    for n, p, h, t in bones[1:]:
        i, x = len(co), h[0]
        if n.endswith(("Foot", "ToeBase")):
            lo, hi = ((x - .045, -.13, 0), (x + .045, .06, .08)) if n.endswith("Foot") else ((x - .045, -.20, 0), (x + .045, -.13, .04))
        else:
            r = 0.09 if n in ("Hips", "Spine", "Chest") else 0.045
            lo, hi = np.minimum(h, t) - r * np.array([1, .7, 0]), np.maximum(h, t) + r * np.array([1, .7, 0])
        co += [(a * k, b * k, c_ * k) for c_ in (lo[2], hi[2]) for a, b in ((lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1]))]
        faces += [[i + v for v in f] for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))]
        group[n] = list(range(i, i + 8))
    me = bpy.data.meshes.new("Body")
    me.from_pydata(co, [], faces)
    ob = bpy.data.objects.new("Body", me)
    bpy.context.scene.collection.objects.link(ob)
    for n, ix in group.items():
        ob.vertex_groups.new(name=n).add(ix, 1.0, "REPLACE")
    ob.parent = arm
    ob.modifiers.new("Armature", "ARMATURE").object = arm
    return arm


def bvh(pose, n, hz=60, scale=100.0, arms=(1, 0)):
    """BVH text of an upright T-pose skeleton, y up, facing +z. pose(f) -> {joint: (z, x, y) degrees}, with "at": hips position in metres."""
    tree = ("Hips", (0, 0, 0), [("Spine", (0, .1, 0), [("Chest", (0, .2, 0), [
        ("Neck", (0, .2, 0), [("Head", (0, .1, 0), [])]),
        *[(s + "Arm", (.18 * x, .17, 0), [(s + "ForeArm", (.28 * x, 0, 0), [(s + "Hand", (.26 * x, 0, 0), [])])]) for s, x in (("Left", 1), ("Right", -1))]])]),
        *[(s + "UpLeg", (.1 * x, -.05, 0), [(s + "Leg", (0, -.41, 0), [(s + "Foot", (0, -.41, 0), [(s + "ToeBase", (0, -.06, .13), [])])])]) for s, x in (("Left", 1), ("Right", -1))]])
    head, order = ["HIERARCHY"], []

    def walk(node, d):
        name, off, kids = node
        tab = "  " * d
        head.append(f"{tab}{'JOINT' if d else 'ROOT'} {name}\n{tab}{{\n{tab}  OFFSET " + " ".join(f"{v * scale:.5f}" for v in off))
        head.append(f"{tab}  CHANNELS " + ("6 Xposition Yposition Zposition" if not d else "3") + " Zrotation Xrotation Yrotation")
        order.append(name)
        for q in kids:
            walk(q, d + 1)
        if not kids:
            head.append(f"{tab}  End Site\n{tab}  {{\n{tab}    OFFSET " + ("0 0 7" if "Toe" in name else "0 15 0" if name == "Head" else f"{12 if 'Left' in name else -12} 0 0") + f"\n{tab}  }}")
        head.append(tab + "}")
    walk(tree, 0)
    rows = []
    for f in range(n):
        p = pose(f)
        v = [x * scale for x in p.get("at", (0, .95, 0))]
        for j in order:
            v += list(p.get(j, (0, 0, 0)))
        rows.append(" ".join(f"{x:.6f}" for x in v))
    return "\n".join(head) + f"\nMOTION\nFrames: {n}\nFrame Time: {1 / hz:.8f}\n" + "\n".join(rows) + "\n"


def direction(arm, bone, frame):
    bpy.context.scene.frame_set(frame)
    pb = arm.pose.bones[bone]
    return (pb.tail - pb.head).normalized()


tmp = Path(tempfile.mkdtemp(prefix="atlas_clip_"))
try:
    # arms: T-pose recording -> A-pose rig. Left arm up over the head, right arm hangs, right elbow bent forward by 90 degrees
    (tmp / "arms.bvh").write_text(bvh(lambda f: {"LeftArm": (80, 0, 0), "RightArm": (80, 0, 0), "RightForeArm": (0, 0, 90)}, 30))
    for drop in (0.0, 50.0):
        arm = figure(drop)
        r = T.run(armature="Rig", bvh=str(tmp / "arms.bvh"), name="Arms", curl=0)
        up = direction(arm, "LeftArm", 5).angle(Vector((math.cos(math.radians(80)), 0, math.sin(math.radians(80)))))
        dn = direction(arm, "RightArm", 5).angle(Vector((-math.cos(math.radians(80)), 0, -math.sin(math.radians(80)))))
        fw = direction(arm, "RightForeArm", 5)
        check(f"arm directions from a T-pose recording, rest arms {drop:.0f} deg down", math.degrees(max(up, dn)) < 1 and fw.y < -0.95, (math.degrees(up), math.degrees(dn), fw[:]))
        check("no temporary armature stays behind", [o.name for o in bpy.data.objects if o.type == "ARMATURE"] == ["Rig"])
    check("the scene frame rate is kept and the length is right", bpy.context.scene.render.fps == 30 and abs(r["seconds"] - 29 / 60) < 0.04, r["seconds"])

    # standing person whose feet drift 3 mm per frame sideways with a turning trunk: the feet must stand
    (tmp / "drift.bvh").write_text(bvh(lambda f: {"at": (.0015 * f, .95 - .03 * math.sin(f / 9), 0), "Spine": (0, 10 * math.sin(f / 7), 0)}, 90))
    for k in (1.0, 0.01, 1.6):
        arm = figure(k=k)
        r = T.run(armature="Rig", bvh=str(tmp / "drift.bvh"), name="Drift")
        check(f"drifting feet are held, figure size {k}", r["ok"] and r["feet"]["slide_mm_max"] < 0.5 and r["feet"]["sink_mm"] < 1 and r["feet"]["float_mm"] < 2, (r["problems"], r["feet"], r["contacts"]))
    r = T.run(armature="Rig", bvh=str(tmp / "drift.bvh"), name="Free", feet="free")
    check("--feet free leaves them alone and says so", r["feet"] is None and any("as recorded" in n for n in r["notes"]), r["notes"])

    # a moved, turned, scaled object writes the same action
    arm = figure()
    r = T.run(armature="Rig", bvh=str(tmp / "drift.bvh"), name="Still")
    heads = lambda: np.array([arm.pose.bones[b].head[:] for b in ("Head", "LeftHand", "RightFoot")])  # noqa: E731
    bpy.context.scene.frame_set(20)
    a = heads()
    arm.matrix_world = Matrix.Translation((3, -2, 1)) @ Matrix.Rotation(1.0, 4, "Z") @ Matrix.Scale(0.01, 4)
    T.run(armature="Rig", bvh=str(tmp / "drift.bvh"), name="Moved")
    bpy.context.scene.frame_set(20)
    check("object position, turn and scale change nothing", float(np.abs(heads() - a).max()) < 1e-3, float(np.abs(heads() - a).max()))

    # a cycle: marching on the spot while the body travels; the loop must close and report the speed
    def march(f):
        w = 2 * math.pi * f / 60
        L, R = max(0, math.sin(w)), max(0, -math.sin(w))
        return {"at": (0, .95, 0), "LeftUpLeg": (0, -50 * L, 0), "LeftLeg": (0, 100 * L, 0), "LeftFoot": (0, -50 * L, 0),
                "RightUpLeg": (0, -50 * R, 0), "RightLeg": (0, 100 * R, 0), "RightFoot": (0, -50 * R, 0), "LeftArm": (-80, 0, 0), "RightArm": (80, 0, 0), "Spine": (0, 0, 8 * math.sin(w))}
    (tmp / "march.bvh").write_text(bvh(march, 200))
    arm = figure()
    r = T.run(armature="Rig", bvh=str(tmp / "march.bvh"), loop=True, name="March")
    check("a loop of one full cycle closes", r["ok"] and abs(r["seconds"] - 1.0) < 0.07 and r["feet"]["loop_gap_deg"] < 0.1, (r["seconds"], r["problems"], r["feet"], r["loop"]))
    check("each foot lands once per cycle and leaves markers", all(len(v) in (1, 2) for v in r["contacts"].values()) and len(bpy.data.actions[r["action"]].pose_markers) >= 2, r["contacts"])
    r = T.run(armature="Rig", bvh=str(tmp / "march.bvh"), mirror=True, name="Mirror")
    q = T.run(armature="Rig", bvh=str(tmp / "march.bvh"), name="Plain")
    check("mirror swaps the feet", r["contacts"]["L"] == q["contacts"]["R"], (r["contacts"], q["contacts"]))

    # a bent zero pose: hips and spine of the skeleton turned at rest, a standing frame puts the trunk straight
    (tmp / "bent.bvh").write_text(bvh(lambda f: {"Spine": (0, 40, 0)}, 40))
    arm = figure()
    T.run(armature="Rig", bvh=str(tmp / "bent.bvh"), name="Bent")
    bent = math.degrees(direction(arm, "Chest", 10).angle(Vector((0, 0, 1))))
    T.run(armature="Rig", bvh=str(tmp / "bent.bvh"), name="Straight", stand=3)
    flat = math.degrees(direction(arm, "Chest", 10).angle(Vector((0, 0, 1))))
    check("--stand makes a frame upright", bent > 35 and flat < 1, (bent, flat))

    # words, not tracebacks
    bad = (tmp / "broken.bvh")
    bad.write_text((tmp / "bent.bvh").read_text().rsplit(" ", 5)[0])
    for tag, kw, word in (("no source", {}, "give one of"), ("two sources", {"bvh": "x", "clip": "02_01"}, "give one of"), ("unknown rig", {"armature": "Nobody", "bvh": str(tmp / "bent.bvh")}, "no armature"),
                          ("frames outside", {"bvh": str(tmp / "bent.bvh"), "last": 999}, "frames 0 to"), ("a damaged file", {"bvh": str(bad)}, "damaged"),
                          ("root travel without a root", {"bvh": str(tmp / "bent.bvh"), "travel": "root", "roles": {"root": "Hips"}}, "root")):
        try:
            T.run(**{"armature": "Rig", **kw})
            check(f"{tag}: refused", False, "accepted")
        except ValueError as e:
            check(f"{tag}: refused in words", word in str(e), e)
    check("a refused file leaves no armature", [o.name for o in bpy.data.objects if o.type == "ARMATURE"] == ["Rig"], [o.name for o in bpy.data.objects])

    # real recordings
    full = next((p for p in [Path(os.environ.get("ATLAS_TEST_LIBRARY", "-")), *(Path.home() / ".claude/plugins/data").glob("studio*/motion-atlas")] if (p / "data/cmu_bvh.zip").is_file()), None)
    if full:
        os.environ["MOTION_ATLAS_DIR"] = str(full)
        arm = figure()
        r = T.run(armature="Rig", clip="02_01", loop=True, name="Walk")
        check("02_01 walk loop", r["ok"] and 0.95 < r["seconds"] < 1.25 and 1.0 < r["ground_speed"] < 1.45, (r["problems"], r["seconds"], r["ground_speed"]))
        for cid in ("M1_A01", "M2_A01", "F1_A01"):
            r = T.run(armature="Rig", clip=cid, last=30, name=cid)
            lean = max(math.degrees(direction(arm, b, 15).angle(Vector((0, 0, 1)))) for b in ("Spine", "Chest", "Neck", "Head"))
            check(f"{cid}: a standing person stands upright", r["ok"] and lean < 8 and r["hip_drop_mm"] < 30, (r["problems"], lean))
        for cid, kw in (("M2_G04", {}), ("M2_Extended2", {"last": 200}), ("74_03", {}), ("F1_D06", {})):
            r = T.run(armature="Rig", clip=cid, name=cid, **kw)
            check(f"{cid}: planted feet stand still", r["ok"], (r["problems"], r["feet"]))
    else:
        print("SKIP recordings: the full library is not installed here")
finally:
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
print(f"{'FAILED: ' + ', '.join(FAIL) if FAIL else 'all passed'} in {time.time() - T0:.1f} s")
sys.exit(bool(FAIL))
