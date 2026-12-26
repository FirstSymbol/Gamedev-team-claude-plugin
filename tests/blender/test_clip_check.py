"""clip_check and clip_sheet on a procedural biped: clean clips pass, each seeded fault is named at its frame and bone, pictures and scene are right.

Run: blender -b --factory-startup --python-exit-code 1 -P tests/blender/test_clip_check.py
Exit 0 = pass. Set STUDIO_TEST_KEEP to a folder to keep the pictures.
"""
import contextlib
import io
import json
import os
import re
import runpy
import shutil
import struct
import sys
import tempfile
import time

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts")
sys.path[:0] = [os.path.join(HERE, "..", "anim_bench"), SCRIPTS]
import caserig  # noqa: E402
import clip_check  # noqa: E402
import clip_sheet  # noqa: E402
import faults  # noqa: E402
import grade_clips  # noqa: E402
import proc_biped  # noqa: E402

T0 = time.time()
bad = []


def ok(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        bad.append(what)


def raises(kind, text, what, **kw):
    try:
        clip_check.run(**kw)
    except kind as e:
        ok(text in str(e), f"{what}: {e}"[:150])
    else:
        ok(False, f"{what}: no error")


def state():
    sc = bpy.context.scene
    return (sc.name, sc.frame_current, sorted(o.name for o in bpy.data.objects), len(bpy.data.meshes), len(bpy.data.scenes), len(bpy.data.cameras), len(bpy.data.materials),
            [tuple(round(x, 6) for r in pb.matrix_basis for x in r) for o in bpy.data.objects if o.type == "ARMATURE" for pb in o.pose.bones])


def gif_info(path):
    """(width, height, frames, seconds) read from the bytes."""
    with open(path, "rb") as f:
        b = f.read()
    assert b[:6] == b"GIF89a"
    d = [struct.unpack("<H", b[m.start() + 4:m.start() + 6])[0] for m in re.finditer(rb"\x21\xf9\x04[\x00-\xff]{4}\x00\x2c", b)]
    return (*struct.unpack("<HH", b[6:10]), len(d), sum(d) / 100)


tmp = os.environ.get("STUDIO_TEST_KEEP") or tempfile.mkdtemp(prefix="clip_check_", dir=os.environ.get("STUDIO_TEST_TMP"))
os.makedirs(tmp, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
rig, body = proc_biped.build()
clips = proc_biped.clips()
bpy.context.scene.render.fps = int(proc_biped.FPS)
bpy.context.scene.frame_set(7)

# --- clean clips
acts, clean = {}, {}
for n, (t, c) in clips.items():
    acts[n] = caserig.write_action(rig, t, "A_Proc_" + n)
rig.animation_data.action = acts["Idle"]
for pb in rig.pose.bones:
    pb.matrix_basis.identity()
before = state()
for n, (t, c) in clips.items():
    r = clip_check.run(rig=rig.name, action=acts[n].name, full=True)["clips"][0]
    clean[n] = r
    ok(not r["fails"], f"clean {n}: {r['verdict']} fails {r['fails']} warns {r['warns']}")
    ok(r["kind"] == ("loop" if t.loop else "shot"), f"clean {n}: kind {r['kind']}")
ok(state() == before and rig.animation_data.action == acts["Idle"], "scene, frame, pose and active action are unchanged")
i = clean["Walk"]["info"]
ok(i["gait"] == "walk" and abs(i["speed_mps"] - 1.2) < 0.04, f"walk speed {i['speed_mps']} m/s, built for 1.2")
g = next(x for x in clean["Jump"]["checks"] if x["id"] == "fall_time")
ok(abs(g["gravity"] - 9.81) < 1.0, f"jump gravity {g['gravity']}, built for 9.81")

# --- one seeded fault at a time
CASES = [("foot_slide", "Walk1"), ("foot_slide", "Punch"), ("foot_through_floor", "Idle"), ("floating", "Punch"), ("knee_pop", "Walk1"), ("backward_knee", "Idle"), ("off_axis_elbow", "Punch"),
         ("hand_flip", "Idle"), ("jerk_spike", "Walk"), ("stuck_frames", "Walk"), ("dropped_closing_key", "Walk"), ("seam_pop", "Idle"), ("root_drift", "Walk"), ("scale_key", "Punch"),
         ("fall_time", "Jump"), ("foot_gap", "Walk"), ("off_balance", "Idle"), ("twinning", "Punch"), ("linear_spacing", "Punch"), ("arm_phase", "Walk")]  # a digit picks another place for the same fault
for name, key in CASES:
    clip = key.rstrip("0123456789")
    t, c = clips[clip]
    f, truth = faults.seed(name, t, "visible", c, "proc/" + key)
    if f is None:
        ok(False, f"{name} on {clip}: cannot be seeded: {truth}")
        continue
    a = caserig.write_action(rig, f, f"A_{clip}_case")
    r = clip_check.run(rig=rig.name, action=a.name, full=True)["clips"][0]
    need = ("FAIL",) if truth["cls"] == "hard" else ("FAIL", "WARN")
    hits = [x for x in r["checks"] if x["id"] in truth["checks"] and x["status"] in need and x["id"] not in clean[clip]["fails"] + clean[clip]["warns"]]
    placed = [x for x in hits if all(grade_clips.fits(truth, None if x.get("frame") is None else x["frame"] - 1, x.get("bone"), t.roles))]
    x = (placed or hits or [dict(id="nothing", value=None)])[0]
    ok(bool(placed) and bool(x.get("advice")), f"{name} on {clip}: {x['id']} {x['value']} frame {x.get('frame')} bone {x.get('bone')}")
    bpy.data.actions.remove(a)

# --- wrong speed: the walk played twice as fast; nothing moves
r = clip_check.run(rig=rig.name, action=acts["Walk"].name, fps=60, full=True)["clips"][0]
ok("gait_speed" in r["warns"], f"walk at double speed: {[x.get('signs') for x in r['checks'] if x['id'] == 'gait_speed']}")
t = clips["Idle"][0].copy()
t.M[:] = t.M[:1]
a = caserig.write_action(rig, t, "A_Still")
r = clip_check.run(rig=rig.name, action=a.name, kind="shot", full=True)["clips"][0]
ok("stuck" in r["warns"], "a clip without movement is named")
bpy.data.actions.remove(a)

# --- object transform must not matter
keep = rig.matrix_world.copy()
for s, rot, loc in ((0.01, 0.0, (0, 0, 0)), (100.0, 2.0, (300, -200, 0))):
    rig.scale, rig.rotation_euler, rig.location = (s, s, s), (0, 0, rot), loc
    bpy.context.view_layer.update()
    r = clip_check.run(rig=rig.name, action=acts["Walk"].name, leg_m=clean["Walk"]["leg_m"], full=True)["clips"][0]
    d = [x["id"] for x, y in zip(r["checks"], clean["Walk"]["checks"]) if x["id"] == y["id"] and x["status"] != y["status"]]
    ok(not d and abs(r["info"]["speed_mps"] - 1.2) < 0.04, f"rig scaled x{s:g}, turned and moved: same result {d}")
rig.matrix_world = keep
bpy.context.view_layer.update()

# --- errors say what to do
raises(ValueError, "no action", "unknown action", rig=rig.name, action="Nope")
raises(ValueError, "no armature", "unknown rig", rig="Nope")

# --- the command line prints one marked line
argv, sys.argv = sys.argv, ["blender", "--", "--rig", rig.name, "--action", acts["Jump"].name, "--out", os.path.join(tmp, "jump.json")]
s = io.StringIO()
with contextlib.redirect_stdout(s):
    runpy.run_path(os.path.join(SCRIPTS, "clip_check.py"), run_name="__main__")
sys.argv = argv
lines = [x for x in s.getvalue().splitlines() if x.startswith("@@JSON@@")]
ok(len(lines) == 1 and json.loads(lines[0][8:])["ok"] and os.path.isfile(os.path.join(tmp, "jump.json")), "command line: one JSON line and the report file")

# --- the sheet, on a clip with a fault so that a close-up is drawn
f, truth = faults.seed("knee_pop", clips["Walk"][0], "visible", clips["Walk"][1], "proc/Walk1")
a = caserig.write_action(rig, f, "A_Proc_Walk_pop")
rig.animation_data.action = acts["Idle"]
before = state()
r = clip_sheet.run(rig=rig.name, action=a.name, out=os.path.join(tmp, "walk_pop.png"), cols=6)["clips"][0]
import _pix  # noqa: E402
im = _pix.load(r["files"]["sheet"])
ok(max(im.shape[:2]) <= 2576 and list(im.shape[1::-1]) == r["size"] and im[..., :3].std() > 0.1, f"sheet {r['size']} in {r['sheet_s']} s, gif {r['gif_s']} s")
ok("joint_pop" in r["fails"] and r["close_ups"] >= 1, f"{r['close_ups']} close-up(s), verdict {r['verdict']} {r['fails']}")
w, h, n, sec = gif_info(r["files"]["gif"])
ok(n > 10 and abs(sec - (f.T - 1) / proc_biped.FPS) < 0.03, f"GIF {w}x{h}, {n} frames, {sec} s; the clip lasts {(f.T - 1) / proc_biped.FPS:.2f} s")
ok(state() == before, "the sheet leaves nothing behind")
bpy.data.actions.remove(a)

# --- the file that ships: a loop whose range leaves out the closing key loses it in the FBX
for n in ("Idle", "Jump", "Punch"):
    bpy.data.actions.remove(acts[n])
walk = acts["Walk"]
rig.animation_data.action = walk
last = clips["Walk"][0].T
for end in (last, last - 1):
    walk.use_frame_range = True
    walk.frame_start, walk.frame_end = 1, end
    bpy.ops.export_scene.fbx(filepath=os.path.join(tmp, f"walk_{end}.fbx"), object_types={"ARMATURE", "MESH"}, add_leaf_bones=False, bake_anim_use_nla_strips=False,
                             bake_anim_use_all_actions=True, bake_anim_simplify_factor=0.0)
for end, status in ((last, "PASS"), (last - 1, "FAIL")):
    r = clip_check.run(file=os.path.join(tmp, f"walk_{end}.fbx"), all=True, kind="loop", full=True)["clips"][0]
    k = next(x for x in r["checks"] if x["id"] == "loop_key")
    ok(k["status"] == status and abs(r["seconds"] - (end - 1) / proc_biped.FPS) < 0.01, f"FBX with action range 1..{end}, re-imported: {r['samples']} samples, loop_key {k['status']}, all fails {r['fails']}")

if not os.environ.get("STUDIO_TEST_KEEP"):
    shutil.rmtree(tmp, ignore_errors=True)
print(f"{'FAILED ' + str(len(bad)) if bad else 'PASS'} test_clip_check in {time.time() - T0:.1f} s", flush=True)
sys.exit(1 if bad else 0)
