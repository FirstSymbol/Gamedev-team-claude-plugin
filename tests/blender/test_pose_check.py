"""pose_check.py: synthetic ground truth for rigid penetration/gap/void and skinned strain/volume loss.
Run: blender -b --factory-startup -P tests/blender/test_pose_check.py"""
import math
import os
import sys
import tempfile

import bpy
import bmesh

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts")))
import pose_check as pc  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m)
    for a in list(bpy.data.armatures):
        bpy.data.armatures.remove(a)


def box(name, x0, x1, y0, y1, z0, z1):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = x1 if v.co.x > 0 else x0
        v.co.y = y1 if v.co.y > 0 else y0
        v.co.z = z1 if v.co.z > 0 else z0
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def tube(name, z0, z1, r=0.03, seg=24):
    bm = bmesh.new()
    rings = []
    for z in (z0, z1):
        rings.append([bm.verts.new((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), z)) for i in range(seg)])
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((rings[0][i], rings[0][j], rings[1][j], rings[1][i]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def rigid_box(c_mm):
    clear()
    box("Plate", -0.1, 0.1, -0.1, 0.1, -0.05, 0.0)
    box("Box", -0.02, 0.02, -0.05, 0.05, c_mm / 1000.0, c_mm / 1000.0 + 0.04)
    parts = [dict(name="Plate", parent=None, pivot=[0, 0, 0], role="core"), dict(name="Box", parent="Plate", pivot=[0, 0, 0], role="core")]
    joints = [dict(name="J", part="Box", axis="y", sign=1, min=0, max=30)]
    return pc.Rigid(parts, joints, [], pc._cfg({}))


# ---- rigid penetration depth
rg = rigid_box(4.0)
r = rg.measure({"J": 10.0}, "J", "c4 10")
check(r["pen_inc_mm"] < 0.5, f"c=4mm theta=10: no collision (pen {r['pen_inc_mm']})")
r = rg.measure({"J": 30.0}, "J", "c4 30")
check(abs(r["pen_inc_mm"] - 6.54) <= 1.0, f"c=4mm theta=30: depth 6.54 +-1 mm (got {r['pen_inc_mm']})")
check(r["pen_pair"] == "Box|Plate" or r["pen_pair"] == "Plate|Box", f"pair reported ({r['pen_pair']})")
rg = rigid_box(0.0)
r = rg.measure({"J": 10.0}, "J", "c0 10")
check(abs(r["pen_inc_mm"] - 3.47) <= 1.0, f"no clearance theta=10: depth 3.47 +-1 mm (got {r['pen_inc_mm']})")
r = rg.measure({}, "J", "rest")
check(r["pen_inc_mm"] == 0 and r["gap_open_mm"] == 0 and r["void_delta_pct"] == 0, "rigid rest pose: all zeros")
rec = pc._score_rigid(dict(r, overshoot_deg=0.0), pc._cfg({}))
check(rec["score"] == 0 and not rec["fails"], "rigid rest score 0")
rg = rigid_box(4.0)
res = pc.check_rigid([dict(name="Plate", parent=None, pivot=[0, 0, 0], role="core"), dict(name="Box", parent="Plate", pivot=[0, 0, 0], role="core")],
                     [dict(name="J", part="Box", axis="y", sign=1, min=0, max=30)], [], None, pc._cfg({"steps": 3}))
check(any(p["fails"] for p in res["poses"]), "sweep to 30 deg flags the collision")
check(pc.summarize(res, pc._cfg({}))["verdict"] == "FAIL", "verdict FAIL")

# ---- cut-back shell: visible void
def tubes(gap_mm):
    clear()
    g = gap_mm / 2000.0
    tube("A", -0.2, -g)
    tube("B", g, 0.2)
    parts = [dict(name="A", parent=None, pivot=[0, 0, 0], role="shell"), dict(name="B", parent="A", pivot=[0, 0, 0], role="shell")]
    joints = [dict(name="J", part="B", axis="y", sign=1, min=0, max=10)]
    return pc.Rigid(parts, joints, [], pc._cfg({}))


rg = tubes(20.0)
r = rg.measure({}, "J", "cut")
check(abs(r["gap_pose_mm"] - 20.0) <= 2.0, f"gap 20 mm measured (got {r['gap_pose_mm']})")
check(r["void_pct"] > 5.0, f"cut-back shell void is visible ({r['void_pct']} %)")
rg = tubes(0.0)
r = rg.measure({}, "J", "closed")
check(r["gap_pose_mm"] < 1.0 and r["void_pct"] < 2.0, f"closed control: no gap/void (gap {r['gap_pose_mm']}, void {r['void_pct']})")

# ---- skinned elbow
def build_skin():
    clear()
    seg, nr, L, R = 24, 41, 2.0, 0.1
    bm = bmesh.new()
    rings = [[bm.verts.new((R * math.cos(2 * math.pi * i / seg), R * math.sin(2 * math.pi * i / seg), L * k / (nr - 1))) for i in range(seg)] for k in range(nr)]
    for k in range(nr - 1):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((rings[k][i], rings[k][j], rings[k + 1][j], rings[k + 1][i]))
    me = bpy.data.meshes.new("Cyl")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("Cyl", me)
    bpy.context.scene.collection.objects.link(ob)
    ad = bpy.data.armatures.new("Arm")
    arm = bpy.data.objects.new("Arm", ad)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    u = ad.edit_bones.new("upper")
    u.head, u.tail = (0, 0, 0), (0, 0, 1)
    lo = ad.edit_bones.new("lower")
    lo.head, lo.tail = (0, 0, 1), (0, 0, 2)
    lo.parent = u
    bpy.ops.object.mode_set(mode="OBJECT")
    gu, gl = ob.vertex_groups.new(name="upper"), ob.vertex_groups.new(name="lower")
    for v in me.vertices:
        w = min(max((v.co.z - 0.9) / 0.2, 0.0), 1.0)
        gu.add([v.index], 1.0 - w, "REPLACE")
        gl.add([v.index], w, "REPLACE")
    md = ob.modifiers.new("Arm", "ARMATURE")
    md.object = arm
    ob.parent = arm
    bpy.context.view_layer.update()
    return ob, arm


ob, arm = build_skin()
cfg = pc._cfg({"band_radius": 0.12})  # band = the 3 rings around the joint (the weight ramp)
sk = pc.Skin(ob, arm, cfg)
r = sk.measure("rest", joints=["lower"])
check(r["edge_max"] < 1.001 and r["area_p1"] > 0.999 and r["vol_loss_pct"] == 0 and r["selfpen_mm"] == 0, "skinned rest pose: all zeros")
r = sk.measure("bend90", eulers={"lower": [90.0, 0, 0]}, joints=["lower"])
print("bend90", {k: r[k] for k in ("edge_p99", "edge_max", "area_p1", "area_p99", "vol_loss_pct", "worst_joint", "selfpen_mm")})
check(r["vol_loss_pct"] > 20.0, f"bend 90 volume loss > 20 % ({r['vol_loss_pct']})")
check(r["worst_joint"] == "lower", f"worst joint is the elbow ({r['worst_joint']})")
check(r["edge_max"] > 1.3 or r["area_p1"] < 0.8, f"strain at the elbow (edge_max {r['edge_max']}, area_p1 {r['area_p1']})")
rec = pc._score_skin(r, cfg)
check(rec["fails"], f"skinned bend FAILs ({rec['fails']})")
r2 = sk.measure("rest2", joints=["lower"])
check(r2["vol_loss_pct"] == 0 and r2["edge_max"] < 1.001, "pose is reset between measurements")
over = sk.measure("over", eulers={"lower": [100.0, 0, 0]}, joints=["lower"], ranges={("lower", "x"): (0, 90)})
check(abs(over["overshoot_deg"] - 10.0) < 0.01, f"limit overshoot 10 deg ({over['overshoot_deg']})")

# ---- contact sheet (headless render) of both modes
tmp = tempfile.mkdtemp(prefix="pc_test_")
out = os.path.join(tmp, "sheet.png")
res = pc.check_skinned(ob, arm, [dict(bone="lower", axis="x", min=0, max=90)], None, False, cfg)
summ = pc.summarize(res, cfg, 3)
ranked = sorted(res["poses"], key=lambda p: -p["score"])[:2]
cells = pc._cells_skin(res, ranked, cfg, None, None)
pc.render_sheet(cells, out, 192, 2)
check(os.path.exists(out) and os.path.getsize(out) > 2000, "skinned contact sheet written")
md = pc.to_markdown(res, summ, cfg, "t", out)
check("Worst poses" in md and "lower" in md, "markdown report has the joint")

print("FAILED: %d" % len(FAILS) if FAILS else "ALL PASS")
sys.exit(1 if FAILS else 0)
