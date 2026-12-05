import bpy, sys, os, math, json
from mathutils import Vector, Matrix, Euler
HERE = os.path.dirname(os.path.abspath(__file__))
# Scratch dir: $HAND_SCR, else ./out next to this script. Owner files: $HAND_DIR.
SCR = os.environ.get("HAND_SCR") or os.path.join(HERE, "out")
os.makedirs(SCR, exist_ok=True)
sys.path.insert(0, HERE)
import fistlib as fl
HAND_DIR = os.environ.get("HAND_DIR") or os.path.expanduser("~/OneDrive/Desktop/Human Template/rig-for-owner")
OUT = os.path.join(HAND_DIR, "hand_rig_v3.blend")
R = math.radians
rig = bpy.data.objects["RIG_Human"]; arm = rig.data; me = bpy.data.objects["Human_Mesh"]
SIDES, FING = fl.SIDES, fl.FING
TL = 0.045  # track length (m)
REPORT = {}

# ---------------------------------------------------------------- 1. weights
coords = [v.co.copy() for v in me.data.vertices]
own = fl.owners(arm, coords)
fl.hist(me, "before")
REPORT["w_before"] = fl.measure(arm, me, own, "before")
fl.fix(arm, me, own)
fl.hist(me, "after")
REPORT["w_after"] = fl.measure(arm, me, own, "after")

# ---------------------------------------------------------------- 2. geometry facts (rest)
def ax_of(n, i):  # world axis i of bone rest matrix
    return Vector(arm.bones[n].matrix_local.col[i][:3]).normalized()

def proj(v, a):
    v = v - a * v.dot(a)
    return v.normalized()

def sang(u, v, a):  # signed angle u->v about axis a
    u, v = proj(u, a), proj(v, a)
    return math.atan2(u.cross(v).dot(a), u.dot(v))

info = {}
for s in SIDES:
    hand = arm.bones[f"ORG-hand.{s}"].head_local.copy()
    mcp0 = arm.bones[f"ORG-f_middle.01.{s}"].head_local
    dorsal = Vector((1.0 if mcp0.x > 0 else -1.0, 0, 0))
    palm = -dorsal
    info[s] = dict(hand=hand, dorsal=dorsal, palm=palm)
    for f in FING:
        ns = [f"ORG-f_{f}.0{i}.{s}" for i in (1, 2, 3)]
        a = ax_of(ns[0], 0)
        sign = 1 if a.cross(ax_of(ns[0], 1)).dot(palm) > 0 else -1
        u0 = arm.bones[ns[0]].head_local - hand
        dirs = [arm.bones[n].tail_local - arm.bones[n].head_local for n in ns]
        rest = [sign * math.degrees(sang(u0, dirs[0], a)), sign * math.degrees(sang(dirs[0], dirs[1], a)), sign * math.degrees(sang(dirs[1], dirs[2], a))]
        info[s][f] = dict(sign=sign, rest=rest, mcp=arm.bones[ns[0]].head_local.copy(), ydir=ax_of(ns[0], 1))
    print("@@F", s, {f: (info[s][f]["sign"], [round(x, 1) for x in info[s][f]["rest"]]) for f in FING})

# ---------------------------------------------------------------- 3. widgets
wcol = rig.pose.bones["f_index.01.L"].custom_shape.users_collection[0]

def mkshape(name, verts, edges):
    if name in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[name])
    m = bpy.data.meshes.new(name); m.from_pydata(verts, edges, [])
    o = bpy.data.objects.new(name, m); wcol.objects.link(o); return o

def circ(plane, n=28, r=1.0):
    vs = [((r * math.cos(2 * math.pi * i / n), 0, r * math.sin(2 * math.pi * i / n)) if plane == "XZ" else (r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), 0)) for i in range(n)]
    return vs, [(i, (i + 1) % n) for i in range(n)]

v, e = circ("XZ"); w_ring = mkshape("WGT-curl_ring", v, e)
v, e = circ("XY"); k = len(v)
v += [(-.5, 0, 0), (.5, 0, 0), (0, -.5, 0), (0, .5, 0)]; e += [(k, k + 1), (k + 2, k + 3)]
w_handle = mkshape("WGT-curl_handle", v, e)
tv = [(0, 0, 0), (0, 1, 0), (-.14, 0, 0), (.14, 0, 0), (-.14, 1, 0), (.14, 1, 0), (-.08, .5, 0), (.08, .5, 0), (0, .5, 0)]
w_track = mkshape("WGT-curl_track", tv, [(0, 1), (2, 3), (4, 5), (6, 7)])

# ---------------------------------------------------------------- 4. new bones
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.object.select_all(action="DESELECT"); rig.select_set(True); bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
eb = arm.edit_bones
coll = arm.collections.new("Fingers Curl"); coll.is_visible = True
for s in SIDES:
    I = info[s]
    for f in FING + ("thumb",):
        if f == "thumb":
            st = arm.bones[f"ORG-thumb.02.{s}"].head_local + I["dorsal"] * 0.03 + Vector((0, -0.03, 0))
            d = -ax_of(f"ORG-thumb.01.{s}", 1)
        else:
            st = I[f]["mcp"] + I["dorsal"] * 0.035
            d = -I[f]["ydir"]
        d = (d - I["dorsal"] * d.dot(I["dorsal"])).normalized()
        for nm in (f"curltrack_{f}.{s}", f"curl_{f}.{s}"):
            b = eb.new(nm); b.head = st; b.tail = st + d * TL
            b.align_roll(I["dorsal"]); b.parent = eb[f"ORG-hand.{s}"]; b.use_deform = False
            coll.assign(b)
bpy.ops.object.mode_set(mode="OBJECT")
P = rig.pose.bones

def colour(pb, n, sel, act):
    pb.color.palette = "CUSTOM"; pb.color.custom.normal = n; pb.color.custom.select = sel; pb.color.custom.active = act

def shape(pb, wgt, scale, bone_size=False):
    pb.custom_shape = wgt; pb.use_custom_shape_bone_size = bone_size
    pb.custom_shape_scale_xyz = (scale, scale, scale)
    try: pb.custom_shape_wire_width = 3.0
    except Exception: pass

def add_curl(pbname, target, amps):  # amps: {'x':deg,'z':deg}
    c = P[pbname].constraints.new("TRANSFORM"); c.name = "Curl_" + target.split(".")[0]
    c.target = rig; c.subtarget = target; c.target_space = "LOCAL"; c.owner_space = "LOCAL"
    c.map_from = "LOCATION"; c.from_min_y = 0.0; c.from_max_y = TL
    c.map_to = "ROTATION"; c.mix_mode_rot = "ADD"; c.use_motion_extrapolate = False
    for a in "xyz":
        setattr(c, f"map_to_{a}_from", "Y"); setattr(c, f"to_min_{a}_rot", 0.0); setattr(c, f"to_max_{a}_rot", R(amps.get(a, 0.0)))
    return c

def limit_rot(pb, rng):  # rng: axis -> (lo,hi) deg ; others locked to 0
    pb.rotation_mode = "XZY"
    pb.lock_location = (True, True, True); pb.lock_scale = (True, True, True)
    pb.lock_rotation = tuple(a not in rng or rng[a] == (0, 0) for a in "xyz")
    c = pb.constraints.new("LIMIT_ROTATION"); c.name = "JointLimit"; c.owner_space = "LOCAL"; c.use_transform_limit = True
    for a in "xyz":
        lo, hi = rng.get(a, (0, 0))
        setattr(c, f"use_limit_{a}", True); setattr(c, f"min_{a}", R(lo)); setattr(c, f"max_{a}", R(hi))

def sgn(rngt, sign):
    return rngt if sign > 0 else (-rngt[1], -rngt[0])

amp_info = {}
CONS = {}
for s in SIDES:
    I = info[s]
    for f in FING + ("thumb",):
        h = P[f"curl_{f}.{s}"]; t = P[f"curltrack_{f}.{s}"]
        h.rotation_mode = "XYZ"; h.lock_location = (True, False, True); h.lock_rotation = (True, True, True); h.lock_scale = (True, True, True)
        c = h.constraints.new("LIMIT_LOCATION"); c.name = "SliderTrack"; c.owner_space = "LOCAL"; c.use_transform_limit = True
        c.use_min_x = c.use_max_x = c.use_min_y = c.use_max_y = c.use_min_z = c.use_max_z = True
        c.min_x = c.max_x = c.min_z = c.max_z = 0.0; c.min_y = 0.0; c.max_y = TL
        shape(h, w_handle, 0.0075); shape(t, w_track, 1.0, True)
        colour(h, (1.0, 0.55, 0.05), (1.0, 0.8, 0.3), (1.0, 0.9, 0.5)); colour(t, (0.25, 0.25, 0.3), (0.4, 0.4, 0.45), (0.5, 0.5, 0.55))
        arm.bones[t.name].hide_select = True
        h["curl"] = 0.0
        h.id_properties_ui("curl").update(min=0.0, max=1.0, description="0..1 curl (read-only: follows the handle)")
        fc = h.driver_add('["curl"]'); d = fc.driver; d.type = "SCRIPTED"; d.expression = f"y/{TL}"
        var = d.variables.new(); var.name = "y"; var.type = "TRANSFORMS"
        var.targets[0].id = rig; var.targets[0].bone_target = h.name; var.targets[0].transform_type = "LOC_Y"; var.targets[0].transform_space = "LOCAL_SPACE"
        rng = 0.0
    for f in FING:
        sign, rest = I[f]["sign"], I[f]["rest"]
        amps = [85 - rest[0], 85 - rest[1], 50 - rest[2]]
        amp_info[f"{s}.{f}"] = [round(a, 1) for a in amps]
        for j, a in zip((1, 2, 3), amps):
            CONS[(s, f, j)] = (add_curl(f"MCH-f_{f}.0{j}_drv.{s}", f"curl_{f}.{s}", {"x": sign * a}), sign * a)
        # joint controls
        limit_rot(P[f"f_{f}.01.{s}"], {"x": sgn((-20, 90), sign), "z": (-20, 20)})
        limit_rot(P[f"f_{f}.02.{s}"], {"x": sgn((-5, 100), sign)})
        limit_rot(P[f"f_{f}.03.{s}"], {"x": sgn((-5, 80), sign)})
        # master: same limits, no twist/spread/translation/scale
        limit_rot(P[f"f_{f}.01_master.{s}"], {"x": sgn((-5, 100), sign)})
        rr = 0.0145 if f != "pinky" else 0.012
        for j, k in zip((1, 2, 3), (1.0, 0.88, 0.76)):
            pb = P[f"f_{f}.0{j}.{s}"]; shape(pb, w_ring, rr * k); colour(pb, (0.2, 0.75, 1.0), (0.6, 0.9, 1.0), (0.8, 1, 1))
        pbm = P[f"f_{f}.01_master.{s}"]; colour(pbm, (0.7, 0.4, 1.0), (0.85, 0.65, 1), (0.9, 0.8, 1))
        for n in (f"MCH-f_{f}.01_drv.{s}", f"MCH-f_{f}.02_drv.{s}", f"MCH-f_{f}.03_drv.{s}", f"MCH-f_{f}.01.{s}", f"MCH-f_{f}.02.{s}", f"MCH-f_{f}.03.{s}"):
            arm.bones[n].hide_select = True
    # thumb joint controls: axes read from the rest bones; hinge axis = local Z (flex, per study)
    add_curl(f"MCH-thumb.02_drv.{s}", f"curl_thumb.{s}", {"x": 45.0, "z": 10.0})
    for j, k in zip((1, 2, 3), (1.0, 0.88, 0.76)):
        pb = P[f"thumb.0{j}.{s}"]; shape(pb, w_ring, 0.016 * k); colour(pb, (0.2, 0.75, 1.0), (0.6, 0.9, 1.0), (0.8, 1, 1))
    zs = 1 if ax_of(f"ORG-thumb.02.{s}", 2).cross(ax_of(f"ORG-thumb.02.{s}", 1)).dot(I["palm"]) > 0 else -1
    # NB: hinge sign = +1 when rotation about +Z carries the thumb toward the palm
    limit_rot(P[f"thumb.01.{s}"], {"x": (-60, 60), "z": (-60, 60)})
    limit_rot(P[f"thumb.02.{s}"], {"z": sgn((-10, 80), -zs)})
    limit_rot(P[f"thumb.03.{s}"], {"z": sgn((-10, 80), -zs)})
    pbm = P[f"thumb.01_master.{s}"]; colour(pbm, (0.7, 0.4, 1.0), (0.85, 0.65, 1), (0.9, 0.8, 1))
    for n in (f"MCH-thumb.01_drv.{s}", f"MCH-thumb.02_drv.{s}", f"MCH-thumb.03_drv.{s}", f"MCH-thumb.01.{s}", f"MCH-thumb.02.{s}", f"MCH-thumb.03.{s}"):
        arm.bones[n].hide_select = True
    I["zs"] = zs
print("@@F curl amplitudes (deg, minus rest flexion)", amp_info)

# ---------------------------------------------------------------- 5. thumb tuning
bpy.context.view_layer.update()
def pos(n, t=1.0):
    pb = P[n]; return pb.matrix @ Vector((0, pb.length * t, 0))

def tune(s):
    for f in FING + ("thumb",):
        P[f"curl_{f}.{s}"].location.y = TL
    best = None
    c = next(c for c in P[f"MCH-thumb.02_drv.{s}"].constraints if c.type == "TRANSFORM")
    for sx in (1, -1):
        for sz in (1, -1):
            for ax in (30, 35, 40, 45, 50, 55, 60, 65, 70, 80):
                for az in (0, 5, 10, 15, 20, 30):
                    c.to_max_x_rot = R(sx * ax); c.to_max_z_rot = R(sz * az)
                    bpy.context.view_layer.update()
                    tip = pos(f"DEF-thumb.03.{s}")
                    d = min((tip - pos(f"DEF-f_{ff}.02.{s}", t / 10)).length for ff in ("index", "middle") for t in range(11))
                    dev_ = (tip - I_pos[s]).dot(info[s]["dorsal"])
                    sc = abs(d - 0.012) + 0.0001 * abs(az - 10) + 0.0001 * abs(ax - 47)
                    if best is None or sc < best[0]:
                        best = (sc, sx * ax, sz * az, d)
    c.to_max_x_rot = R(best[1]); c.to_max_z_rot = R(best[2])
    for f in FING + ("thumb",):
        P[f"curl_{f}.{s}"].location.y = 0
    bpy.context.view_layer.update()
    print("@@F thumb tune", s, "x", best[1], "z", best[2], "tip-to-middle-phalanx axis dist mm", round(best[3] * 1000, 1))
    return best
I_pos = {s: info[s]["hand"] for s in SIDES}
for s in SIDES:
    REPORT["thumb_" + s] = tune(s)[1:]

# ---------------------------------------------------------------- 5b. sink metric (bench logic) + PIP/DIP cap
import numpy as np
from mathutils.bvhtree import BVHTree
gn = {vg.index: vg.name for vg in me.vertex_groups}

def evmesh():
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get(); e = me.evaluated_get(dg); m = e.to_mesh()
    co = [v.co.copy() for v in m.vertices]; e.to_mesh_clear(); return co

def dom(vi):
    g = me.data.vertices[vi].groups
    return gn[max(g, key=lambda x: x.weight).group] if g else ""
domn = [dom(i) for i in range(len(me.data.vertices))]
polys_ = [tuple(p.vertices) for p in me.data.polygons]
SINK = {}
for s in ("L",):
    npalm = info[s]["palm"]
    import re as _re
    hp = {g for g, n in gn.items() if _re.match(r"^DEF[-_.]", n) and _re.search(r"hand|palm", n, _re.I) and n.endswith("." + s)}
    print("@@S palm groups", sorted(gn[g] for g in hp))
    palm_v = {v.index for v in me.data.vertices if sum(g.weight for g in v.groups if g.group in hp) > 0.05}
    rest_co = evmesh()
    # palm side only: vertex normal facing the palm normal
    pv = {i for i in palm_v if me.data.vertices[i].normal.dot(npalm) > 0.0}
    ptr = [p for p in polys_ if all(v in pv for v in p)]
    dist_v = [i for i, n in enumerate(domn) if n.startswith("DEF-f_") and n.endswith(f".{s}") and (".02." in n or ".03." in n)]
    SINK[s] = (npalm, ptr, dist_v)
    print("@@S palm verts", len(pv), "palm polys", len(ptr), "distal verts", len(dist_v))

def sunk(co, s="L"):
    npalm, ptr, dv = SINK[s]
    ids = sorted({v for p in ptr for v in p}); mp = {v: k for k, v in enumerate(ids)}
    t = BVHTree.FromPolygons([co[v] for v in ids], [tuple(mp[v] for v in p) for p in ptr])
    n = 0
    for i in dv:
        loc, nn, _, dd = t.find_nearest(co[i])
        if loc is not None and dd < 0.03 and (co[i] - loc).dot(npalm) < -0.003:
            n += 1
    return n / len(dv)

def set_sliders(v):
    for s in SIDES:
        for f in FING + ("thumb",):
            P[f"curl_{f}.{s}"].location.y = v * TL

def set_k(kp, kd):
    for (s, f, j), (c, a) in CONS.items():
        c.to_max_x_rot = R(a * (1.0 if j == 1 else (kp if j == 2 else kd)))

base_sunk = sunk(evmesh())
chosen = (1.0, 1.0)
for kp, kd in ((1, 1), (1, .95), (.95, .95), (.95, .9), (.92, .9), (.92, .85), (.9, .85), (.9, .8), (.88, .8), (.86, .78)):
    set_k(kp, kd); set_sliders(1.0)
    sv = sunk(evmesh()) - base_sunk
    print("@@S k PIP", kp, "DIP", kd, "sunk_frac above rest", round(sv, 4))
    chosen = (kp, kd)
    if sv <= 0.02:
        break
set_sliders(0.0)
set_k(*chosen)
REPORT["sink_k"] = chosen
for (s, f, j), (c, a) in CONS.items():
    if j > 1:
        amp_info[f"{s}.{f}.{j}"] = round(a * (chosen[0] if j == 2 else chosen[1]), 1)
print("@@S chosen k", chosen)
set_sliders(0.5); print("@@S sunk at 0.5", round(sunk(evmesh()) - base_sunk, 4)); set_sliders(0.0)

# ---------------------------------------------------------------- 6. UI / README / save
for t in list(bpy.data.texts):
    if t.name == "README_owner":
        bpy.data.texts.remove(t)
txt = bpy.data.texts.new("README_owner"); txt.use_fake_user = True
txt.write(open(SCR + "/readme_owner.txt", encoding="utf-8").read())
for c in arm.collections_all:
    if c.name in ("MCH", "ORG", "DEF"):
        c.is_visible = False
rig.show_in_front = True
for o in bpy.data.objects:
    o.select_set(False)
rig.select_set(True); bpy.context.view_layer.objects.active = rig
hc = info["L"]["hand"] + (arm.bones["ORG-f_middle.01.L"].head_local - info["L"]["hand"]) * 1.0
for scr in bpy.data.screens:
    for ar in scr.areas:
        if ar.type == "VIEW_3D":
            for sp in ar.spaces:
                if sp.type == "VIEW_3D":
                    r3 = sp.region_3d; r3.view_perspective = "PERSP"; r3.view_location = hc + Vector((0, 0, -0.03)); r3.view_distance = 0.32
                    r3.view_rotation = Euler((math.pi / 2, 0, math.pi / 2)).to_quaternion()
                    sp.overlay.show_bones = True
os.makedirs(os.path.dirname(OUT), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=OUT)
json.dump(REPORT, open(SCR + "/build_report.json", "w"), default=str)
print("@@F saved", OUT)
