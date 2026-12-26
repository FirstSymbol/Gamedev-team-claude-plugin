"""joint_check.py and joint_place.py on a synthetic body with known joints: a sound rig passes, seeded faults are named, joints are found again.
Run: blender -b --factory-startup --python-exit-code 1 -P tests/blender/test_joint_check.py"""
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testpaths as tp  # noqa: E402
import _joints as jt  # noqa: E402
import joint_check as jc  # noqa: E402
import joint_place as jp  # noqa: E402

FAILS = []
H = 1.75
# joints of the left side and the middle, metres, facing -Y
J0 = {"hip": (.092, .005, .92), "knee": (.095, -.012, .50), "ankle": (.098, .022, .075), "ball": (.10, -.10, .025), "toe": (.10, -.16, .025),
      "shoulder": (.18, .012, 1.43), "elbow": (.36, .032, 1.24), "wrist": (.53, .002, 1.05), "neck": (0, .015, 1.50), "head": (0, .0, 1.58)}
NAMES = {"hip": "thigh", "knee": "shin", "ankle": "foot", "ball": "toe", "shoulder": "upper_arm", "elbow": "forearm", "wrist": "hand"}
CHAIN = [("hip", "knee"), ("knee", "ankle"), ("ankle", "ball"), ("ball", "toe"), ("shoulder", "elbow"), ("elbow", "wrist"), ("wrist", None)]


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def tube(P, R, n=20):
    """Closed tube through the points P with (side, front) radii R; the ends are rounded off."""
    P, R = np.array(P, float), np.array([(r, r) if np.isscalar(r) else r for r in R], float)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    g = np.linspace(0, s[-1], max(8, int(s[-1] / 0.02)))
    C = np.stack([np.interp(g, s, P[:, k]) for k in range(3)], 1)
    Q = np.stack([np.interp(g, s, R[:, k]) for k in range(2)], 1)
    end = np.minimum(g, s[-1] - g) / np.maximum(Q.max(1), 1e-6)
    Q *= np.sqrt(np.clip(1 - (1 - np.minimum(end, 1)) ** 2, 0.02, 1))[:, None]
    T = np.gradient(C, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    f = np.array([0, -1.0, 0]) if abs(T[:, 1]).mean() < 0.7 else np.array([0, 0, 1.0])
    F = f - T * (T @ f)[:, None]
    F /= np.linalg.norm(F, axis=1, keepdims=True)
    S = np.cross(F, T)
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    V = (C[:, None] + S[:, None] * (np.cos(a)[None, :, None] * Q[:, None, :1]) + F[:, None] * (np.sin(a)[None, :, None] * Q[:, None, 1:])).reshape(-1, 3)
    m, faces = len(C), []
    for i in range(m - 1):
        for k in range(n):
            faces.append((i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k))
    return V, faces + [tuple(range(n))[::-1], tuple(range((m - 1) * n, m * n))]


def body():
    j = {k: np.array(v) for k, v in J0.items()}
    parts = [tube([(0, .01, .86), (0, .01, .95), (0, .005, 1.12), (0, .01, 1.33), (0, .015, 1.46), (0, .015, 1.50)], [(.14, .10), (.165, .11), (.13, .09), (.165, .11), (.13, .07), (.06, .06)], 32),
             tube([(0, .015, 1.40), (0, .012, 1.52), (0, .0, 1.60)], [.055, .052, .05]),
             tube([(0, -.01, 1.52), (0, -.01, 1.63), (0, -.01, H)], [(.055, .07), (.075, .095), (.06, .08)], 24)]
    for s in (1, -1):
        m = lambda p: np.asarray(p) * [s, 1, 1]
        hand = j["wrist"] + (j["wrist"] - j["elbow"]) / np.linalg.norm(j["wrist"] - j["elbow"]) * .17
        parts += [tube([m(j["hip"] + [0, 0, .04]), m(j["hip"] + [0, 0, -.06]), m(j["knee"] + [0, .006, 0]), m(j["ankle"] + [0, .012, .22]), m(j["ankle"]), m(j["ankle"] - [0, 0, .06])],
                       [.080, .082, .055, .052, .038, .036]),
                  tube([m((.098, .075, .035)), m((.098, .03, .035)), m((.10, -.10, .03)), m((.10, -.18, .024))], [(.03, .035), (.036, .035), (.044, .03), (.03, .022)]),
                  tube([m((.10, .012, 1.41)), m(j["shoulder"]), m(j["elbow"] - [0, .008, 0]), m(j["wrist"]), m(j["wrist"] * .7 + hand * .3), m(hand)],
                       [.055, .056, .040, .027, (.022, .042), (.012, .03)])]
    V, F, n = [], [], 0
    for v, f in parts:
        V.append(v)
        F += [tuple(int(i) + n for i in q) for q in f]
        n += len(v)
    me = bpy.data.meshes.new("Body")
    me.from_pydata(np.concatenate(V).tolist(), [], F)
    ob = bpy.data.objects.new("Body", me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def rig(name="Rig", move=None, roll=None, swap=()):
    """Armature on the known joints; move {'elbow.L': (dx, dy, dz)}, roll {'forearm.L': degrees}, swap = joints whose sides are exchanged."""
    old = bpy.data.objects.get(name)
    if old:
        bpy.data.objects.remove(old)
    P = {f"{k}.{s}": np.array(v) * [sg, 1, 1] for k, v in J0.items() if v[0] for s, sg in (("L", 1), ("R", -1))}
    P.update({k: np.array(v) for k, v in J0.items() if not v[0]})
    for k, d in (move or {}).items():
        P[k] = P[k] + d
    for k in swap:
        P[k + ".L"], P[k + ".R"] = P[k + ".R"], P[k + ".L"]
    data = bpy.data.armatures.new(name)
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    for a, b, n in (("neck", P["head"], "neck"), ("head", P["head"] + [0, 0, .15], "head")):
        e = data.edit_bones.new(n)
        e.head, e.tail = Vector(P[a]), Vector(b)
    for s, sg in (("L", 1), ("R", -1)):
        for a, b in CHAIN:
            p, q = P[f"{a}.{s}"], P[f"{b}.{s}"] if b else P[f"wrist.{s}"] + (P[f"wrist.{s}"] - P[f"elbow.{s}"]) * .3
            c = ("hip", "knee", "ankle") if a in ("hip", "knee", "ankle", "ball") else ("shoulder", "elbow", "wrist")
            _, h, _ = jt.bend_at(*(np.array(J0[k]) * [sg, 1, 1] for k in c))
            y = jt.unit(q - p)
            e = data.edit_bones.new(f"{NAMES[a]}.{s}")
            e.head, e.tail = Vector(p), Vector(q)
            e.align_roll(Vector(np.cross(jt.unit(h - y * (h @ y)), y)))
            e.roll += np.radians((roll or {}).get(e.name, 0))
    bpy.ops.object.mode_set(mode="OBJECT")
    return ob


def judge(landmarks=False, **kw):
    rig(**kw)
    return jc.run(armature="Rig", meshes=["Body"], landmarks=landmarks)


def named(r, joint, *checks):
    return any(f["joint"] == joint and f["check"] in checks and f["level"] == "error" for f in r["findings"])


bpy.data.batch_remove(list(bpy.data.objects))
ob = body()
png = os.path.join(tp.scratch("joint_check"), "xray.png")
rig()
r = jc.run(armature="Rig", meshes=["Body"], png=png)
check(r["verdict"] == "PASS" and not r["missing"], f"sound rig passes, all main joints read from the names {r['counts']} {[(f['check'], f['joint'], f['value']) for f in r['findings']][:6]}")
check("landmark" not in r["not_checked"], "body landmarks were read")
check(r["hinge_axis"].get("knee") == "X" and r["hinge_axis"].get("elbow") == "X", f"hinge found on local X {r['hinge_axis']}")
check(os.path.getsize(png) > 20000, "x-ray picture written")
os.remove(png)

r = judge(move={"elbow.L": (0, -.07, 0)})
check(r["verdict"] == "FAIL" and named(r, "elbow.L", "inside", "symmetry", "pre_bend"), "fault 1: elbow 4 % of the height too far forward is named")
f = next((f for f in r["findings"] if f["joint"] == "elbow.L" and f["check"] == "symmetry"), None)
check(f is not None and abs(f["move_mm"][1] - 70) < 1, f"  the fix says 70 mm back {f and f['move_mm']}")
r = judge(move={"knee.L": (0, .045, 0), "knee.R": (0, .045, 0)})
check(named(r, "knee.L", "pre_bend") and named(r, "knee.R", "pre_bend"), "fault 2: knees bent backwards are named")
r = judge(roll={"forearm.L": 40})
check(named(r, "elbow.L", "hinge") and named(r, "elbow.R", "roll_mirror"), "fault 3: forearm roll off by 40 degrees is named")
r = judge(swap=("ankle",))
check(named(r, "ankle.L", "side"), "fault 4: swapped ankles are named")
r = judge(move={"hip.L": (.09, 0, 0), "hip.R": (-.09, 0, 0)})
check(named(r, "hip.L", "inside") and named(r, "hip.R", "inside"), "fault 5: hips outside the body are named")

# the bare mesh, small, turned and moved: the joints are found at the same places of the body
T = Matrix.Translation((3, -2, .5)) @ Matrix.Rotation(np.pi / 2, 4, "Z") @ Matrix.Scale(0.01, 4)
ob.matrix_world = T
bpy.context.view_layer.update()
r = jp.run(meshes=["Body"], front="X", armature="RIG_new")
Ti = np.array(T.inverted())
err = {}
for k, v in J0.items():
    if k not in ("ball", "toe"):
        q = (Ti @ np.append(r["joints"][k + ".L" if v[0] else k], 1))[:3]
        err[k] = round(float(np.linalg.norm(q - v)) / H * 100, 1)
check(max(err.values()) < 5 and np.median(list(err.values())) < 2.5, f"joint_place on a turned x0.01 body, error in % of height {err}")
r = jc.run(armature="RIG_new", meshes=["Body"], front="X", landmarks=False)
check(r["verdict"] == "PASS", f"the proposed armature passes joint_check {[(f['level'], f['check'], f['joint'], f['value']) for f in r['findings']]}")

print("RESULT:", "FAILED " + str(len(FAILS)) if FAILS else "ALL PASS")
sys.exit(1 if FAILS else 0)
