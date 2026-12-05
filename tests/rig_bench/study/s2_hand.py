"""blender -b --factory-startup --disable-autoexec <file> --python s2_hand.py -- <spec> <out_blend>
Hand study + fist (fingers by documented curl axes, thumb by constrained search over its own FK controls). Saves a copy with action FistTest."""
import bpy, sys, os, math, random, re
from mathutils import Vector, Quaternion
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import study_lib as SL
spec, outblend = sys.argv[sys.argv.index("--") + 1:][:2]
S = SL.SPECS[spec]
rig = bpy.data.objects[S["rig"]]
B = rig.data.bones
P = rig.pose.bones
bpy.context.view_layer.objects.active = rig
for bn, d in S["props"].items():
    for k, v in d.items():
        P[bn][k] = v
bpy.context.view_layer.update()
fr = SL.palm_frame(rig, S)
o, X, Y, Z, L = fr
print("=== HAND", spec, "palm length (wrist->middle MCP) %.1f cm" % (L * 100))
print("palm frame in armature space: X(across->index)=%s Y(along)=%s Z(palmar)=%s" % (tuple(round(c, 2) for c in X), tuple(round(c, 2) for c in Y), tuple(round(c, 2) for c in Z)))
def loc(v):
    return SL.to_frame(v, fr)
def axes_in_frame(b):
    m = b.matrix_local.to_3x3()
    out = []
    for i in range(3):
        a = Vector(m.col[i])
        out.append((round(a.dot(X), 2), round(a.dot(Y), 2), round(a.dot(Z), 2)))
    return out
print("-- landmark positions in palm frame (cm; x across toward index, y along hand, z palmar):")
for k, n in S["mcp"].items():
    print("  MCP", k, SL.fmt(loc(B[n].head_local)))
idx_dir = (B[S["mcp"]["index"]].head_local - B[S["wrist"]].head_local).normalized()
print("-- THUMB chain (DEF):")
for n in S["thumb_def"]:
    b = B[n]
    h, t = loc(b.head_local), loc(b.tail_local)
    d = (t - h).normalized()
    elev = math.degrees(math.asin(max(-1, min(1, d.z))))
    az = math.degrees(math.atan2(d.x, d.y))
    ax = axes_in_frame(b)
    print("  %-16s head=%s tail=%s len=%.1f | dir elev from palm plane %.0f deg (+=palmar), azimuth from hand axis %.0f deg toward index(+)/pinky(-) | local X=%s Y=%s Z=%s | parent=%s" % (n, SL.fmt(h), SL.fmt(t), b.length * 100, elev, az, ax[0], ax[1], ax[2], b.parent.name if b.parent else None))
tm = B[S["thumb_def"][0]]
ixk = loc(B[S["mcp"]["index"]].head_local)
print("  thumb CMC(head) height vs index-knuckle plane z: %.1f cm; thumb MCP(joint2 head) z %.1f cm, x %.1f cm (index knuckle x %.1f)" % (loc(tm.head_local).z * 100, loc(B[S["thumb_def"][1]].head_local).z * 100, loc(B[S["thumb_def"][1]].head_local).x * 100, ixk.x * 100))
ang_mc_index = math.degrees((tm.tail_local - tm.head_local).angle(B[S["fing_def"]["index"][0]].tail_local - B[S["fing_def"]["index"][0]].head_local))
print("  angle thumb metacarpal vs index first bone: %.0f deg" % ang_mc_index)
print("-- INDEX/MIDDLE/PINKY first-bone local axes in frame:")
for f in ("index", "middle", "pinky"):
    n = S["fing_def"][f][0]
    print("  ", n, axes_in_frame(B[n]), "len %.1f %.1f %.1f" % tuple(B[m].length * 100 for m in S["fing_def"][f]))

def set_q(pb, q):
    pb.rotation_mode = 'QUATERNION'
    pb.rotation_quaternion = q
def clear(names):
    for n in names:
        pb = P[n]; pb.rotation_mode = 'QUATERNION'; pb.rotation_quaternion = Quaternion((1, 0, 0, 0)); pb.location = (0, 0, 0)
def tip(def_name):
    return rig.matrix_world @ P[def_name].tail
def upd():
    bpy.context.view_layer.update()

# probes: +30 deg about each local axis of each control, displacement of chain tip in frame
all_ctrl = {"thumb": (S["thumb_ctrl"], S["thumb_def"][-1])}
for f in ("index", "middle", "pinky"):
    all_ctrl[f] = (S["fing_ctrl"][f], S["fing_def"][f][-1])
curl = {}
print("-- PROBE: +30 deg about local axis of each control; tip displacement in palm frame (cm) [x across, y along, z palmar]")
for g, (ctrls, tipd) in all_ctrl.items():
    clear(ctrls); upd()
    t0 = tip(tipd)
    for c in ctrls:
        best = None
        for ai, an in enumerate("XYZ"):
            ax = Vector((0, 0, 0)); ax[ai] = 1
            set_q(P[c], Quaternion(ax, math.radians(30))); upd()
            d = tip(tipd) - t0
            dd = Vector((d.dot(X), d.dot(Y), d.dot(Z)))
            print("  %-14s +30 about local %s -> tip d=%s" % (c, an, SL.fmt(dd)))
            if best is None or abs(dd.z) > abs(best[1]):
                best = (ai, dd.z, an, dd)
            clear([c]); upd()
        curl[c] = (best[0], 1 if best[1] > 0 else -1)
        print("  => curl axis of %s = %s%s (palmar sign)" % (c, "+" if best[1] > 0 else "-", best[2]))

# constraints / rigify params / drivers summary
for n in S["thumb_ctrl"] + [S["thumb_ctrl"][0].replace("thumb.01", "thumb.01_master"), "ORG-thumb.01.L", "ORG-thumb.02.L", "MCH-thumb.01_drv.L", "MCH-thumb.01.L", "ORG-palm.01.L", "ORG-f_index.01.L", "MCH-f_index.01_drv.L", "f_index.01_master.L", "palm.L"]:
    pb = P.get(n)
    if not pb:
        continue
    cons = [(c.type, getattr(c, "subtarget", "")) for c in pb.constraints]
    print("  POSEBONE %-20s rotmode=%s lock_rot=%s lim_x=%s lim_z=%s cons=%s" % (n, pb.rotation_mode, tuple(pb.lock_rotation), pb.use_ik_limit_x, pb.use_ik_limit_z, cons))
meta = bpy.data.objects.get(S.get("meta", ""))
if meta:
    for pb in meta.pose.bones:
        rt = getattr(pb, "rigify_type", None) or getattr(pb.bone, "rigify_type", None)
        rp = getattr(pb, "rigify_parameters", None) or getattr(pb.bone, "rigify_parameters", None)
        if pb.name.endswith(".L") and (pb.name.startswith(("thumb.01", "f_index.01", "palm.01", "hand"))) and rt:
            pr = {}
            for k in rp.bl_rna.properties.keys():
                if k in ("rna_type", "name"):
                    continue
                try:
                    v = getattr(rp, k)
                    if isinstance(v, (int, float, str, bool)) and k.startswith(("primary", "make", "bbones", "super", "limb", "tweak", "skin", "ik", "fk", "finger", "thumb", "fk_", "rotation", "use", "extra", "bbone", "sik", "stretch", "segments")):
                        pr[k] = v
                except Exception:
                    pass
            print("  METARIG", pb.name, rt, pr)
    for n in ("thumb.01.L", "thumb.02.L", "thumb.03.L", "f_index.01.L", "palm.01.L", "hand.L"):
        b = meta.data.bones.get(n)
        if b:
            print("  METARIG bone %-10s head=%s tail=%s" % (n, SL.fmt(loc(b.head_local)), SL.fmt(loc(b.tail_local))))

# ---------------- fist ----------------
FING = dict(index=(80, 100, 65), middle=(85, 100, 65), ring=(90, 100, 65), pinky=(90, 100, 65))
allc = []
for f in ("index", "middle", "ring", "pinky"):
    for c, a in zip(S["fing_ctrl"][f], FING[f]):
        if c not in curl:  # ring: no probe done, use middle axes
            curl[c] = curl[S["fing_ctrl"]["middle"][S["fing_ctrl"][f].index(c)]]
        ai, sg = curl[c]
        ax = Vector((0, 0, 0)); ax[ai] = 1
        set_q(P[c], Quaternion(ax, sg * math.radians(a))); allc.append(c)
upd()
fingers_q = {c: P[c].rotation_quaternion.copy() for c in allc}
tc = S["thumb_ctrl"]
mid_idx = (rig.matrix_world @ P[S["fing_def"]["index"][1]].head + rig.matrix_world @ P[S["fing_def"]["index"][1]].tail) * 0.5
mid_mid = (rig.matrix_world @ P[S["fing_def"]["middle"][1]].head + rig.matrix_world @ P[S["fing_def"]["middle"][1]].tail) * 0.5
target = (mid_idx + mid_mid) * 0.5
fz = Vector((0, 0, 0))
# lift target 1 cm away from the finger surface (outward from palm centre)
palm_c = o + Y * (0.5 * L)
out_dir = (target - palm_c).normalized()
target = target + out_dir * 0.01
print("-- FIST targets: thumb tip target %s (palm frame cm)" % SL.fmt(loc(target)))
limits = [(60, 25, 60), (70, 10, 40), (80, 10, 30)]  # per thumb ctrl, max |deg| about local X,Y,Z
def cost(params):
    for c, p in zip(tc, params):
        q = Quaternion((1, 0, 0, 0))
        for ai in range(3):
            ax = Vector((0, 0, 0)); ax[ai] = 1
            q = q @ Quaternion(ax, math.radians(p[ai]))
        set_q(P[c], q)
    upd()
    t = tip(S["thumb_def"][-1])
    c = (t - target).length
    pen = 0.0
    for p, lim in zip(params, limits):
        for ai in range(3):
            pen += max(0, abs(p[ai]) - lim[ai]) * 0.002
    # thumb joint2 head must not lie below (dorsal to) palm plane: keep thumb palmar
    pen += 0.0005 * sum(abs(a) for p in params for a in p)
    return c + pen, c
random.seed(3)
best = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
for i, (ai, sg) in enumerate([curl[c] for c in tc]):
    best[i][ai] = sg * 30
bc, raw = cost(best)
step = 15.0
for it in range(500):
    cand = [list(x) for x in best]
    i = random.randrange(3); a = random.randrange(3)
    if a == 1 and i > 0:
        continue
    cand[i][a] = max(-limits[i][a], min(limits[i][a], cand[i][a] + random.uniform(-step, step)))
    cc, rw = cost(cand)
    if cc < bc:
        best, bc, raw = cand, cc, rw
    if it % 150 == 149:
        step *= 0.5
cost(best)
print("-- FIST thumb search result (deg about control local X,Y,Z): %s ; tip-to-target %.2f cm" % ([[round(a) for a in p] for p in best], raw * 100))
print("   thumb tip in palm frame after fist: %s ; index middle-phalanx mid: %s" % (SL.fmt(loc(tip(S["thumb_def"][-1]))), SL.fmt(loc(mid_idx))))
thumb_q = {c: P[c].rotation_quaternion.copy() for c in tc}
# build action: frame 1 rest, frame 10 fist
clear(allc + tc); upd()
rig.animation_data_create()
act = bpy.data.actions.new("FistTest")
rig.animation_data.action = act
for c in allc + tc:
    P[c].keyframe_insert("rotation_quaternion", frame=1)
for c, q in list(fingers_q.items()) + list(thumb_q.items()):
    P[c].rotation_quaternion = q
    P[c].keyframe_insert("rotation_quaternion", frame=10)
bpy.context.scene.frame_start = 1; bpy.context.scene.frame_end = 10
os.makedirs(os.path.dirname(outblend), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=outblend, copy=True)
print("saved", outblend)
