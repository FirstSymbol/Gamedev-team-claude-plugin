"""Headless test for skin_weights.py and skin_check.py on a small generated figure (trunk, two legs 8 mm apart, a hard box).
Run: "<blender>" -b --factory-startup -P tests/blender/test_skin_weights.py      PASS / FAIL per check, exit 1 on a failure.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testpaths as tp  # noqa: E402,F401  (puts the pack scripts on the path)
import skin_check as sc  # noqa: E402
import skin_weights as sw  # noqa: E402

FAILS = []


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{info}]" if info != "" else ""))
    if not ok:
        FAILS.append(name)


def figure(r=0.06, gap=0.008, seg=20, ring=0.02):
    """Trunk (ellipse) that ends in two separate legs: three closed tubes, the legs run up into the trunk."""
    V, F = [], []
    for cx, rx, ry, z0, z1 in ((0, 2 * r + gap / 2 + 0.01, r + 0.02, 0.85, 1.5), (r + gap / 2, r, r, 0, 0.95), (-r - gap / 2, r, r, 0, 0.95)):
        n, m, b = len(V), int(round((z1 - z0) / ring)), []
        for k in range(m + 1):
            V += [(cx + rx * math.cos(a), ry * math.sin(a), z0 + (z1 - z0) * k / m) for a in (2 * math.pi * i / seg for i in range(seg))]
        F += [(n + k * seg + i, n + k * seg + (i + 1) % seg, n + (k + 1) * seg + (i + 1) % seg, n + (k + 1) * seg + i) for k in range(m) for i in range(seg)]
        F += [tuple(n + i for i in reversed(range(seg))), tuple(n + m * seg + i for i in range(seg))]
    return V, F


def scene(scale=1.0):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    link = bpy.context.scene.collection.objects.link
    me = bpy.data.meshes.new("Body")
    me.from_pydata(*[figure()[0], [], figure()[1]])
    body = bpy.data.objects.new("Body", me)
    link(body)
    q = 0.03
    me = bpy.data.meshes.new("Box")
    me.from_pydata([(0.064 + x, -0.075 + y, 0.25 + z) for x in (-q, q) for y in (-0.02, 0.02) for z in (-q, q)], [],
                   [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    box = bpy.data.objects.new("Box", me)
    link(box)
    ad = bpy.data.armatures.new("Rig")
    rig = bpy.data.objects.new("Rig", ad)
    link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    x = 0.064
    for n, h, t, p in (("ctrl", (0, -0.3, 1), (0, -0.4, 1), None), ("hips", (0, 0, 0.95), (0, 0, 1.2), "ctrl"), ("chest", (0, 0, 1.2), (0, 0, 1.48), "hips"),
                       ("thigh.L", (x, 0, 0.92), (x, 0, 0.5), "ctrl"), ("shin.L", (x, 0, 0.5), (x, 0, 0.03), "thigh.L"),
                       ("thigh.R", (-x, 0, 0.92), (-x, 0, 0.5), "ctrl"), ("shin.R", (-x, 0, 0.5), (-x, 0, 0.03), "thigh.R")):
        b = ad.edit_bones.new(n)
        b.head, b.tail, b.parent = h, t, ad.edit_bones[p] if p else None
    bpy.ops.object.mode_set(mode="OBJECT")
    ad.bones["ctrl"].use_deform = False
    if scale != 1.0:
        M = Matrix.Translation((3, -2, 5)) @ Matrix.Rotation(0.7, 4, "X") @ Matrix.Diagonal((-scale, scale, scale, 1))
        for o in (body, box, rig):
            o.matrix_world = M
    bpy.context.view_layer.update()
    return body, box, rig


def table(ob):
    names = [g.name for g in ob.vertex_groups]
    W = np.zeros((len(ob.data.vertices), len(names)))
    for v in ob.data.vertices:
        for g in v.groups:
            W[v.index, g.group] = g.weight
    return W, names


body, box, rig = scene()
body.vertex_groups.new(name="ctrl")
body.vertex_groups.new(name="keep_me").add([0], 0.0, "REPLACE")
r = sw.run(armature="Rig", meshes=["Body"], rigid=["Box"])
W, names = table(body)
V = np.array([v.co for v in body.data.vertices])
w = lambda n: W[:, names.index(n)]
bone = [n for n in names if n != "keep_me"]
check("every vertex sums to 1 with at most 4 bones", np.abs(W.sum(1) - 1).max() < 1e-3 and (W > 0).sum(1).max() <= 4 and r["meshes"]["Body"]["unweighted"] == 0)
check("no control bone, other groups stay", "ctrl" not in names and "keep_me" in names, names)
leg = len(V) - 2 * 20 * 49
L, R = np.arange(len(V)) >= leg, V[:, 0] < 0
right = (V[:, 2] < 0.75) & L & R
left = (V[:, 2] < 0.75) & L & ~R
check("legs 8 mm apart share nothing", max(w("thigh.L")[right].max(), w("shin.L")[right].max(), w("thigh.R")[left].max(), w("shin.R")[left].max()) < 0.01)
knee = left & (np.abs(V[:, 2] - 0.5) < 0.011)
check("the knee line is shared about half and half", abs(w("shin.L")[knee].mean() - 0.5) < 0.1, round(float(w("shin.L")[knee].mean()), 3))
check("left and right are alike", abs(w("shin.L")[left].mean() - w("shin.R")[right].mean()) < 0.01)
B, bn = table(box)
check("the hard box has one bone, the shin it touches", r["rigid"] == {"Box#0": "shin.L"} and np.allclose(B.sum(1), 1) and (B > 0).sum() == 8, r["rigid"])
check("bound: modifier and parent, nothing moved", body.parent == rig and [m.type for m in body.modifiers] == ["ARMATURE"] and np.allclose(np.array(body.matrix_world), np.eye(4), atol=1e-6))
good = sc.run(armature="Rig", meshes=["Body"], bones=["shin.L", "shin.R"])
check("skin_check passes these knees", good["verdict"] == "PASS" and good["joints_tested"] == 2, (good["fails"], good["worst"][0]))

# the posed mesh of skin_check is what Blender shows
pb = rig.pose.bones["shin.L"]
pb.rotation_mode = "XYZ"
pb.rotation_euler.x = 1.0
bpy.context.view_layer.update()
ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
X = np.array([v.co for v in ev.data.vertices])
bl = sw.deform_bones(rig)
nm = [b["name"] for b in bl]
D = np.tile(np.eye(3, 4), (len(nm), 1, 1))
D[nm.index("shin.L")] = np.array(pb.matrix @ rig.data.bones["shin.L"].matrix_local.inverted())[:3]
check("skin_check poses the mesh like Blender does", np.abs(sc.skinned(V, sc.groups(body, nm), D) - X).max() < 1e-4, float(np.abs(sc.skinned(V, sc.groups(body, nm), D) - X).max()))
pb.rotation_euler.x = 0

deep = sc.run(armature="Rig", meshes=["Body"], poses={"knees": {"shin.L": [[1, 0, 0], 90], "shin.R": [[1, 0, 0], 130]}})
t = {q["joint"]: q["thickness"] for q in deep["worst"]}
over = [t["shin.L"] - math.cos(math.radians(45)), t["shin.R"] - math.cos(math.radians(65))]      # cos(angle / 2) is the floor of a two-bone joint; p5 sits a little above
check("exact poses: knee thickness sits just above cos(angle / 2)", min(over) > -0.005 and max(over) < 0.1 and "thickness" in deep["fails"], t)

# seeded faults must be found, each by its own sign
g = body.vertex_groups["shin.L"]
bad = np.nonzero(right & (V[:, 2] < 0.1))[0].tolist()
g.add(bad, 0.2, "REPLACE")
f = sc.run(armature="Rig", meshes=["Body"], bones=["shin.L"])
check("a stray influence is found and named", "stray_pct" in f["fails"] and f["worst"][0]["stray_at"]["group"] == "shin.L", f["worst"][0].get("stray_at"))
g.add(bad, 40.0, "REPLACE")
f = sc.run(armature="Rig", meshes=["Body"], bones=["shin.L"])
check("a patch of one leg that follows the other is found as torn edges", "torn_edges" in f["fails"] and good["worst"][0]["torn_edges"] == 0, f["worst"][0]["torn_edges"])
g.remove(bad)
for n in names:
    body.vertex_groups[n].remove([leg])
f = sc.run(armature="Rig", meshes=["Body"], bones=["shin.L"])
check("a vertex without weight is found", "unweighted" in f["fails"] and f["hygiene"]["unweighted"] == 1)
hard = (V[:, 2] < 0.5).astype(float)
for n, x in (("shin.L", hard), ("thigh.L", 1 - hard)):
    for i in np.nonzero(left)[0].tolist():
        body.vertex_groups[n].add([i], float(x[i]), "REPLACE")
f = sc.run(armature="Rig", meshes=["Body"], bones=["shin.L"])
check("a hard cut is found as stretch", "stretch_p99" in f["fails"] and f["worst"][0]["stretch_p99"] > 1.5 * good["worst"][0]["stretch_p99"], (good["worst"][0]["stretch_p99"], f["worst"][0]["stretch_p99"]))

# the same figure mirrored, turned, 100 times smaller gives the same weights
body, box, rig = scene(0.01)
sw.run(armature="Rig", meshes=["Body"])
W2, n2 = table(body)
d = np.abs(W2[:, [n2.index(n) for n in bone]] - W[:, [names.index(n) for n in bone]]).sum(1) / 2
check("negative scale x0.01, rotation and offset do not matter", float(d.mean()) < 0.02, round(float(d.mean()), 4))

# two soft meshes solved together, and a narrower band
body, box, rig = scene()
sw.run(armature="Rig", meshes=["Body", "Box"], width=0.6)
W3, n3 = table(body)
soft = lambda M, n: int(((M[left][:, n.index("shin.L")] > 0.05) & (M[left][:, n.index("shin.L")] < 0.95)).sum())
check("a smaller width gives a narrower knee, a second soft mesh is bound too", soft(W3, n3) < soft(W, names) and np.allclose(table(box)[0].sum(1), 1, atol=1e-3), (soft(W3, n3), soft(W, names)))

# failures are loud
for what, kw in (("a wrong rig name", dict(armature="nope", meshes=["Body"])), ("a wrong bone for a hard part", dict(armature="Rig", meshes=["Body"], rigid=["Box=nope"]))):
    try:
        sw.run(**kw)
        check(what + " is refused", False)
    except ValueError as e:
        check(what + " is refused", True, e)

print("RESULT: " + (f"{len(FAILS)} FAILED {FAILS}" if FAILS else "ALL PASS"))
sys.exit(bool(FAILS))
