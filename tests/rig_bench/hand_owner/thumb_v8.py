"""Thumb fist tuning for v8 (red line of the owner's screenshot): thumb lies across index+middle middle phalanges.
blender -b -P thumb_v8.py -- --src IN.blend [--dump] [--sets "c1x,c1z,c2x,c2z,c3z;..."] [--render DIR] [--save OUT.blend]
Params are the LEFT-hand slider=1 amplitudes in degrees (right = same abs values, signs kept as stored in the file).
Per set prints: tip/IP position in hand frame (mm: u across toward index, v along fingers, w out of palm),
penetration depth (mm, thumb verts inside index/middle/ring/pinky faces) and min gap (mm). Path-agnostic (env HAND_DIR)."""
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index("--") + 1:]
g = lambda k, d=None: a[a.index(k) + 1] if k in a else d
SRC = g("--src") or os.path.join(os.environ.get("HAND_DIR") or os.path.expanduser("~/OneDrive/Desktop/Human Template/rig-for-owner"), "hand_rig_v7.blend")
bpy.ops.wm.open_mainfile(filepath=SRC)
rig = bpy.data.objects["RIG_Human"]
mesh = bpy.data.objects["Human_Mesh"]
P = rig.pose.bones
R = math.radians
FING = ("index", "middle", "ring", "pinky")


def con(bone, s, make=False):
    for c in P[bone].constraints:
        if c.type == "TRANSFORM" and c.subtarget == f"curl_thumb.{s}":
            return c
    if not make:
        return None
    c = P[bone].constraints.new("TRANSFORM")
    c.name = "Curl_thumb"
    c.target = rig; c.subtarget = f"curl_thumb.{s}"; c.target_space = "LOCAL"; c.owner_space = "LOCAL"
    c.map_from = "LOCATION"; c.from_min_y = 0.0
    c.from_max_y = con("MCH-thumb.02_drv." + s, s).from_max_y
    c.map_to = "ROTATION"; c.mix_mode_rot = "ADD"; c.use_motion_extrapolate = False
    for k in "xyz":
        setattr(c, f"map_to_{k}_from", "Y"); setattr(c, f"to_min_{k}_rot", 0.0); setattr(c, f"to_max_{k}_rot", 0.0)
    return c


def sg(v):
    return 1 if v >= 0 else -1


def dump():
    for s in "LR":
        for n in ("01", "02", "03"):
            b = P[f"thumb.{n}.{s}"]
            for c in b.constraints:
                if c.type == "LIMIT_ROTATION":
                    print("LIM", b.name, c.name, [round(math.degrees(v)) for v in (c.min_x, c.max_x, c.min_y, c.max_y, c.min_z, c.max_z)],
                          "use", c.use_limit_x, c.use_limit_y, c.use_limit_z, "inf", round(c.influence, 2))
            d = P[f"MCH-thumb.{n}_drv.{s}"]
            for c in d.constraints:
                if c.type == "TRANSFORM":
                    print("DRV", d.name, c.subtarget, [round(math.degrees(v)) for v in (c.to_max_x_rot, c.to_max_y_rot, c.to_max_z_rot)])
            print("LOCKS", b.name, tuple(b.lock_rotation), b.rotation_mode)


def apply(p, s="LR"):
    c1x, c1z, c2x, c2z, c3z = p
    for sd in s:
        k = 1 if sd == "L" else -1
        c1 = con(f"MCH-thumb.01_drv.{sd}", sd, True)
        c2 = con(f"MCH-thumb.02_drv.{sd}", sd)
        c3 = con(f"MCH-thumb.03_drv.{sd}", sd, True)
        c1.to_max_x_rot = R(c1x) * KX1[sd]; c1.to_max_z_rot = R(c1z) * k
        c2.to_max_x_rot = R(c2x) * KX2[sd]; c2.to_max_z_rot = R(c2z) * k
        c3.to_max_x_rot = 0.0; c3.to_max_z_rot = R(c3z) * k


KX1 = {s: sg(con(f"MCH-thumb.02_drv.{s}", s).to_max_x_rot) for s in "LR"}   # v7 signs: same for CMC and adduction
KX2 = dict(KX1)


def set_sliders(v):
    for f in ("index", "middle", "ring", "pinky", "thumb"):
        for s in "LR":
            h = P[f"curl_{f}.{s}"]
            h.location.y = next(c for c in h.constraints if c.type == "LIMIT_LOCATION").max_y * v
    bpy.context.view_layer.update()


def frame(s="L"):
    hd = lambda n: rig.matrix_world @ rig.data.bones[n].head_local
    along = (hd(f"ORG-f_middle.01.{s}") - hd(f"ORG-hand.{s}")).normalized()
    lat = (hd(f"ORG-f_index.01.{s}") - hd(f"ORG-f_pinky.01.{s}")).normalized()
    palm = along.cross(lat).normalized()
    c = (hd(f"ORG-f_middle.01.{s}") + hd(f"ORG-hand.{s}")) / 2
    return c, along, lat, palm


def groups_of(prefixes, s="L"):
    return {vg.index for vg in mesh.vertex_groups if any(vg.name == f"DEF-{p}.{s}" for p in prefixes)}


def measure(tag, s="L", quiet=False):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = mesh.evaluated_get(dg)
    me = ev.to_mesh()
    th = groups_of([f"thumb.0{i}" for i in (1, 2, 3)], s)
    fg = groups_of([f"f_{f}.0{i}" for f in FING for i in (1, 2, 3)], s)
    wm = mesh.matrix_world
    # group weights come from the ORIGINAL mesh (same vertex order)
    own = mesh.data.vertices
    tv, fv = set(), set()
    for v in own:
        wt = sum(x.weight for x in v.groups if x.group in th)
        wf = sum(x.weight for x in v.groups if x.group in fg)
        if wt > 0.6:
            tv.add(v.index)
        elif wf > 0.6:
            fv.add(v.index)
    verts = [wm @ v.co for v in me.vertices]
    ff = [tuple(p.vertices) for p in me.polygons if all(i in fv for i in p.vertices)]
    bvh = BVHTree.FromPolygons(verts, ff, epsilon=0.0)
    pen = 0.0; gap = 1e9; npen = 0
    nrm = {}
    for i in tv:
        loc, n, fi, d = bvh.find_nearest(verts[i])
        if loc is None:
            continue
        inside = (verts[i] - loc).dot(n) < 0
        if inside:
            pen = max(pen, d); npen += 1
        else:
            gap = min(gap, d)
    c, along, lat, palm = frame(s)
    tip = rig.matrix_world @ P[f"DEF-thumb.03.{s}"].tail
    ip = rig.matrix_world @ P[f"DEF-thumb.03.{s}"].head
    mcp = rig.matrix_world @ P[f"DEF-thumb.02.{s}"].head
    def uvw(p):
        d = p - c
        return tuple(round(x * 1000) for x in (d.dot(lat), d.dot(along), d.dot(palm)))
    ref = {}
    for f in ("index", "middle"):
        b = P[f"DEF-f_{f}.02.{s}"]
        ref[f] = (uvw(rig.matrix_world @ b.head), uvw(rig.matrix_world @ b.tail))
    if quiet:
        ev.to_mesh_clear()
        return pen, gap
    print(f"@@ {tag} tip(u,v,w mm) {uvw(tip)} ip {uvw(ip)} mcp {uvw(mcp)} pen {pen*1000:.1f}mm ({npen} v) gap {gap*1000:.1f}mm | idx.02 {ref['index']} mid.02 {ref['middle']}")
    ev.to_mesh_clear()
    return pen, gap


def render(out, name, views=("A",)):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    k = int(g("--res", 440)) / 440
    sc.render.resolution_x, sc.render.resolution_y = round(440 * k), round(520 * k)
    for o in sc.objects:
        if o.type == "ARMATURE" or o.name.startswith("WGT"):
            o.hide_render = True
    cam = bpy.data.objects.get("CamT") or bpy.data.objects.new("CamT", bpy.data.cameras.new("CamT"))
    if cam.name not in sc.collection.objects:
        sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"; cam.data.ortho_scale = 0.16; cam.data.clip_start = 0.01
    c, along, lat, palm = frame("L")
    c = c + along * 0.01
    for vn, (fwd, rad) in {"A": (0, 0), "B": (30, 0), "C": (55, 0), "D": (55, 25)}.items():
        if vn not in views:
            continue
        d = (palm * math.cos(R(fwd)) + along * math.sin(R(fwd))).normalized()
        d = (d * math.cos(R(rad)) + lat * math.sin(R(rad))).normalized()
        upv = (along - d * along.dot(d)).normalized()
        z = d; y = upv; x = y.cross(z)
        cam.matrix_world = Matrix.Translation(c + d * 0.5) @ Matrix((x, y, z)).transposed().to_4x4()
        sc.render.filepath = os.path.join(out, f"{name}_{vn}.png")
        bpy.ops.render.render(write_still=True)


def pos_uv(s="L"):
    c, along, lat, palm = frame(s)
    out = []
    for n, end in (("03", "head"), ("03", "tail")):
        p = rig.matrix_world @ getattr(P[f"DEF-thumb.{n}.{s}"], end)
        d = p - c
        out.append((d.dot(lat) * 1000, d.dot(along) * 1000, d.dot(palm) * 1000))
    return out


def optimise(n, seed):
    import random
    rnd = random.Random(seed)
    ipt = [float(x) for x in g("--ipt", "36,45").split(",")]
    tpt = [float(x) for x in g("--tpt", "15,43").split(",")]
    lo = [-10, -40, -10, -10, 0]; hi = [60, 40, 60, 60, 80]
    best = []
    for i in range(n):
        p = [rnd.uniform(l, h) for l, h in zip(lo, hi)]
        apply(p); set_sliders(1.0)
        ip, tip = pos_uv()
        e = math.hypot(ip[0] - ipt[0], ip[1] - ipt[1]) + math.hypot(tip[0] - tpt[0], tip[1] - tpt[1])
        if e > 30:
            continue
        pen, gap = measure("opt", quiet=True)
        cost = e + 6 * max(0, pen * 1000 - 1.0) + 3 * max(0, gap * 1000 - 2.0)
        best.append((cost, e, pen * 1000, gap * 1000, [round(x) for x in p]))
    best.sort()
    def cost_of(p):
        apply(p); set_sliders(1.0)
        ip, tip = pos_uv()
        e = math.hypot(ip[0] - ipt[0], ip[1] - ipt[1]) + math.hypot(tip[0] - tpt[0], tip[1] - tpt[1])
        pen, gap = measure("opt", quiet=True)
        return e + 6 * max(0, pen * 1000 - 1.0) + 3 * max(0, gap * 1000 - 2.0), e, pen * 1000, gap * 1000
    for k in range(min(3, len(best))):
        cur = list(best[k][4]); cc = cost_of(cur)
        for it in range(int(g("--refine", 150))):
            q = [min(h, max(l, x + rnd.gauss(0, 4))) for x, l, h in zip(cur, lo, hi)]
            cq = cost_of(q)
            if cq[0] < cc[0]:
                cur, cc = q, cq
        best.append((cc[0], cc[1], cc[2], cc[3], [round(x, 1) for x in cur]))
    best.sort()
    for b in best[:12]:
        print("@@OPT cost %.1f uv-err %.1f pen %.1f gap %.1f p %s" % b)


if "--dump" in a:
    dump()
if g("--opt"):
    optimise(int(g("--opt")), int(g("--seed", 1)))
sets = g("--sets")
if sets:
    for i, st in enumerate(sets.split(";")):
        p = [float(x) for x in st.split(",")]
        apply(p)
        set_sliders(float(g("--slider", 1.0)))
        measure(st)
        if g("--render"):
            os.makedirs(g("--render"), exist_ok=True)
            render(g("--render"), f"s{i}", tuple(g("--views", "A")))
if "--verify" in a:
    # L vs R mirror (world X flipped) of thumb joints, plus penetration/gap per side, at slider 0.5 and 1
    for v in (0.5, 1.0):
        set_sliders(v)
        for n in ("01", "02", "03"):
            pl = rig.matrix_world @ P[f"DEF-thumb.{n}.L"].tail
            pr = rig.matrix_world @ P[f"DEF-thumb.{n}.R"].tail
            print(f"@@V slider {v} thumb.{n} tail mirror error {(Vector((-pl.x, pl.y, pl.z)) - pr).length * 1000:.2f} mm")
        for s in "LR":
            measure(f"slider{v} {s}", s)
if g("--save"):
    cam =bpy.data.objects.get("CamT")
    if cam:
        bpy.data.objects.remove(cam)
    set_sliders(0.0)
    bpy.ops.wm.save_as_mainfile(filepath=g("--save"), compress=True)
    print("SAVED", g("--save"))
