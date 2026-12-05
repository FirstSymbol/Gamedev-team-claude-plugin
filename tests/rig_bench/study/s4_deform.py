"""blender -b --factory-startup --disable-autoexec out/<spec>_fist.blend --python s4_deform.py -- <spec> <render_dir>
Deformation test: edge-length ratio (posed/rest) over body mesh for FK poses + fist, and workbench renders."""
import bpy, sys, os, math
import numpy as np
from mathutils import Vector, Matrix
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import study_lib as SL
spec, rdir = sys.argv[sys.argv.index("--") + 1:][:2]
os.makedirs(rdir, exist_ok=True)
S = SL.SPECS[spec]
rig = bpy.data.objects[S["rig"]]
body = bpy.data.objects[S["body"]]
P = rig.pose.bones
sc = bpy.context.scene
is_rain = spec == "rain"

# --- make body visible/evaluable
def unexclude(lc):
    for c in lc.children:
        if True:
            c.exclude = False
            c.hide_viewport = False
        unexclude(c)
unexclude(bpy.context.view_layer.layer_collection)
for o in bpy.data.objects:
    o.hide_render = o.type != 'MESH' or o != body
    if o.type == 'MESH' and o != body:
        o.hide_viewport = True
body.hide_viewport = False; body.hide_render = False
try:
    body.hide_set(False)
except Exception:
    pass
for m in body.modifiers:
    m.show_viewport = (m.type == 'ARMATURE' and m.object == rig)
    m.show_render = m.show_viewport
rig.hide_viewport = False
try:
    rig.hide_set(False)
except Exception:
    pass
for c in bpy.data.collections:
    if c.name != "rain-rig-widgets":
        c.hide_viewport = False; c.hide_render = False
for ob in (body, rig):
    for uc in ob.users_collection:
        uc.hide_viewport = False
body.hide_viewport = False
bpy.context.view_layer.objects.active = rig
print("body visible:", body.visible_get(), "hide_get", body.hide_get())

def tag():
    rig.update_tag(refresh={'OBJECT', 'DATA'}); bpy.context.view_layer.update()

# --- FK switch + snap
def settle(frame):
    rig.update_tag(refresh={'OBJECT', 'DATA'}); sc.frame_set(frame); bpy.context.view_layer.update()
sc.frame_set(1); bpy.context.view_layer.update()
snap_names = [S["fk"][k] for k in ("upperarm", "forearm", "hand", "thigh", "shin")]
if is_rain:
    snap_names += ["FK-Foot.L"]
mats = {n: P[n].matrix.copy() for n in snap_names if n in P}
if is_rain:
    ip = P["Properties_IKFK"]
    ip["ik_arm_left"] = 0.0; ip["ik_leg_left"] = 0.0; ip["ik_fingers_left"] = 0.0
else:
    for bn in ("upper_arm_parent.L", "thigh_parent.L"):
        if bn in P and "IK_FK" in P[bn].keys():
            P[bn]["IK_FK"] = 1.0
settle(1)
for n in snap_names:
    if n in P:
        P[n].matrix = mats[n]; bpy.context.view_layer.update()
settle(1)
for n in snap_names:
    if n in P:
        P[n].matrix = mats[n]; bpy.context.view_layer.update()
print("=== DEFORM", spec, "FK snap err cm: ", {n: round((P[n].head - mats[n].translation).length * 100, 2) for n in snap_names if n in P})

dg = bpy.context.evaluated_depsgraph_get
def coords():
    d = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(d)
    me = ev.to_mesh()
    a = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", a)
    ev.to_mesh_clear()
    return a.reshape(-1, 3)
mw = np.array(body.matrix_world)
def world(a):
    return a @ mw[:3, :3].T + mw[:3, 3]
me0 = body.data
nv = len(me0.vertices)
ed = np.empty(len(me0.edges) * 2, dtype=np.int64); me0.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
sel = np.ones(nv, bool)
if "body" in body.vertex_groups and spec != "rain":
    gi = body.vertex_groups["body"].index
    sel = np.array([any(g.group == gi and g.weight > 0.5 for g in v.groups) for v in me0.vertices])
ed = ed[sel[ed[:, 0]] & sel[ed[:, 1]]]
tag(); sc.frame_set(1); bpy.context.view_layer.update()
rest = world(coords())
H = rest[sel][:, 2].max() - rest[sel][:, 2].min()
L0 = np.linalg.norm(rest[ed[:, 0]] - rest[ed[:, 1]], axis=1)
ok = L0 > 1e-4
print("body verts %d edges %d height %.2f m" % (sel.sum(), len(ed), H))
joints = {n: np.array(rig.data.bones[S["regions"][n]["jb"]].head_local) for n in S["regions"]}
def nearest_joint(p):
    best = min(joints.items(), key=lambda kv: np.linalg.norm(kv[1] - p))
    return best[0], np.linalg.norm(best[1] - p) * 100 * 1.75 / H

def measure(name):
    cur = world(coords())
    print("  [dbg] visible", body.visible_get(), "max vertex move cm %.1f" % (np.abs(cur - rest).max() * 100), "hand head z cm %.1f" % (P[S["hand"]].head.z * 100))
    L1 = np.linalg.norm(cur[ed[:, 0]] - cur[ed[:, 1]], axis=1)
    r = (L1[ok] / L0[ok])
    idx = np.argmax(r)
    mid = 0.5 * (cur[ed[ok][idx, 0]] + cur[ed[ok][idx, 1]])
    mi = np.argmin(r)
    midm = 0.5 * (cur[ed[ok][mi, 0]] + cur[ed[ok][mi, 1]])
    print("POSE %-14s stretch p99=%.2f p99.9=%.2f max=%.2f | frac>2.0=%.3f%% | compress p1=%.2f min=%.2f | max near %s (%.1f cm), min near %s (%.1f cm)" % (
        name, np.percentile(r, 99), np.percentile(r, 99.9), r.max(), 100 * np.mean(r > 2.0), np.percentile(r, 1), r.min(), *nearest_joint(rest_pt(mid)), *nearest_joint(rest_pt(midm))))
    return cur
def rest_pt(p):  # posed point -> just use as-is for nearest joint (joints are rest positions; fine for coarse label)
    return np.array(p)

def rot_world(pb, axis, deg, pivot=None):
    piv = Vector(pivot) if pivot is not None else pb.head.copy()
    M = Matrix.Translation(piv) @ Matrix.Rotation(math.radians(deg), 4, Vector(axis).normalized()) @ Matrix.Translation(-piv)
    pb.matrix = M @ pb.matrix
    bpy.context.view_layer.update()

# render setup
sc.render.engine = 'BLENDER_WORKBENCH'
sc.render.resolution_x = sc.render.resolution_y = 640
sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'SINGLE'; sc.display.shading.single_color = (0.85, 0.65, 0.55)
sc.display.shading.show_object_outline = False
sc.render.film_transparent = False
if sc.world is None:
    sc.world = bpy.data.worlds.new("w")
sc.world.color = (0.18, 0.2, 0.22)
cam_d = bpy.data.cameras.new("c"); cam_d.type = 'ORTHO'
cam = bpy.data.objects.new("c", cam_d); sc.collection.objects.link(cam); sc.camera = cam
def shot(path, center, direction, up, scale):
    direction = Vector(direction).normalized()
    cam.location = Vector(center) + direction * 2.0
    cam.rotation_euler = (-direction).to_track_quat('-Z', 'Y').to_euler() if False else ((-direction).to_track_quat('-Z', 'Y')).to_euler()
    # force the up vector
    z = direction; x = Vector(up).cross(z).normalized(); y = z.cross(x)
    cam.matrix_world = Matrix(((x[0], y[0], z[0], cam.location[0]), (x[1], y[1], z[1], cam.location[1]), (x[2], y[2], z[2], cam.location[2]), (0, 0, 0, 1)))
    cam_d.ortho_scale = scale; cam_d.clip_end = 10
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)

fr = SL.palm_frame(rig, S)
o, X, Y, Z, Lp = fr
c_hand = o + Y * (0.65 * Lp)
bl = rig.data.bones
sh = Vector(bl[S["regions"]["shoulder"]["jb"]].head_local)
def hand_shots(tag_):
    shot(os.path.join(rdir, "%s_%s_palm.png" % (spec, tag_)), c_hand, Z, Y, 2.5 * Lp)
    shot(os.path.join(rdir, "%s_%s_side.png" % (spec, tag_)), c_hand, X, Y, 2.5 * Lp)
    shot(os.path.join(rdir, "%s_%s_back.png" % (spec, tag_)), c_hand, -Z, Y, 2.5 * Lp)

# ---- rest, fist
settle(1); measure("rest")
hand_shots("rest")
settle(10); measure("fist"); hand_shots("fist")
settle(1)
# armpit pose renders (front view): rest and raised
def front_shot(tag_):
    shot(os.path.join(rdir, "%s_%s_front.png" % (spec, tag_)), sh + Vector((0, 0, -0.05 * H)), (0, -1, 0), (0, 0, 1), 0.55 * H)
def reset_fk():
    settle(1)
    for n in snap_names:
        if n in P:
            P[n].matrix = mats[n]; bpy.context.view_layer.update()
    for n in snap_names:
        if n in P:
            P[n].matrix = mats[n]; bpy.context.view_layer.update()
UP = Vector((0, 0, 1))
fk = S["fk"]
ua, fa, ha, th, sn = (P[fk[k]] for k in ("upperarm", "forearm", "hand", "thigh", "shin"))
armdir = (ua.tail - ua.head).normalized()
reset_fk(); front_shot("rest")
rot_world(ua, armdir.cross(UP), 90); measure("shoulder_up90"); front_shot("shoulderup90")
reset_fk(); rot_world(ua, UP, -90); measure("shoulder_fwd90")
reset_fk(); rot_world(ua, armdir.cross(UP), 135); measure("shoulder_up135")
reset_fk(); rot_world(fa, UP, -120); measure("elbow120")
reset_fk(); rot_world(sn, Vector((1, 0, 0)), 130); measure("knee130")
reset_fk(); rot_world(th, Vector((1, 0, 0)), -90); measure("hip_flex90")
reset_fk(); rot_world(th, Vector((0, -1, 0)), 45); measure("hip_abd45")
reset_fk()
fdir = (fa.tail - fa.head).normalized()
rot_world(ha, fdir, 90, pivot=ha.head.copy()); measure("handroll90")
reset_fk(); rot_world(ha, fdir, 90, pivot=ha.head.copy()); rot_world(fa, fdir, 45, pivot=fa.head.copy()); measure("roll_fa45+hand90")
reset_fk()
# neck/head turn if control exists
for hn in ("head", "FK-Head", "Head", "FK-Neck"):
    if hn in P:
        reset_fk(); rot_world(P[hn], UP, 70); measure("head_turn70(" + hn + ")"); break
