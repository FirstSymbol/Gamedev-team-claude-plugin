"""Shared helpers for the art bench. Runs INSIDE Blender (blender -b --python ...).

Contains: reference builders, deterministic ray-cast views, geometry extraction,
and the scoring function. No rendering engine is used anywhere.
"""
import json
import math
import os
import sys

import numpy as np
import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
CASES_DIR = os.path.join(HERE, "cases")
OUT_DIR = os.path.join(HERE, "out")

# ---- scoring weights (documented in README) ----
W_IOU, W_CHAMFER, W_BBOX = 0.35, 0.45, 0.20
CHAMFER_SCALE = 0.010  # chamfer/diag at which chamfer_score = exp(-1)
BBOX_SLOPE = 5.0        # mean relative size error * slope subtracted from 1
GRID = 256
N_SAMPLES = 20000


def script_args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def case_names():
    return sorted(d for d in os.listdir(CASES_DIR)
                  if os.path.isfile(os.path.join(CASES_DIR, d, "case.json")))


def load_case(name):
    with open(os.path.join(CASES_DIR, name, "case.json"), encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- builders
def clear_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m)


def obj_from_bm(bm, name, smooth=False):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def revolve(profile, seg=48, cx=0.0, cy=0.0, cfun=None, wave=None):
    """Closed lathe. profile = [(r, z, g)], r == 0 gives a pole. Last point connects to first."""
    bm = bmesh.new()
    rings = []
    for (r, z, g) in profile:
        ox, oy = (cfun(z) if cfun else (cx, cy))
        if r < 1e-9:
            v = bm.verts.new((ox, oy, z))
            rings.append([v] * seg)
        else:
            ring = []
            for k in range(seg):
                th = 2 * math.pi * k / seg
                zz = z + (wave(th, g) if (wave and g) else 0.0)
                ring.append(bm.verts.new((ox + r * math.cos(th), oy + r * math.sin(th), zz)))
            rings.append(ring)
    n = len(profile)
    for i in range(n):
        a, b = rings[i], rings[(i + 1) % n]
        for k in range(seg):
            k2 = (k + 1) % seg
            uniq = []
            for v in (a[k], a[k2], b[k2], b[k]):
                if not any(v is u for u in uniq):
                    uniq.append(v)
            if len(uniq) >= 3:
                try:
                    bm.faces.new(uniq)
                except ValueError:
                    pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def add_box(bm, c, size, bevel=0.0, segs=1):
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    bmesh.ops.scale(bm, vec=size, verts=verts)
    bmesh.ops.translate(bm, vec=c, verts=verts)
    if bevel > 0:
        b = min(bevel, 0.3 * min(size))
        edges = list({e for v in verts for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=edges, offset=b, segments=segs, affect='EDGES')


def build_vase():
    outer = [(0, 0, 0), (0.045, 0, 0), (0.05, 0.005, 0), (0.08, 0.06, 0), (0.09, 0.12, 0),
             (0.075, 0.19, 0), (0.04, 0.24, 0), (0.035, 0.27, 0), (0.045, 0.30, 0)]
    inner = [(0.037, 0.30, 0), (0.030, 0.27, 0), (0.034, 0.24, 0), (0.068, 0.19, 0),
             (0.082, 0.12, 0), (0.072, 0.06, 0), (0.0, 0.012, 0)]
    return obj_from_bm(revolve(outer + inner, seg=64), "Reference", smooth=True)


def build_crate():
    bm = bmesh.new()
    add_box(bm, (0, 0, 0.2), (0.56, 0.36, 0.36), 0.004)
    zs = (0.075, 0.2, 0.325)
    for z in zs:
        for sy in (-1, 1):
            add_box(bm, (0, sy * 0.19, z), (0.52, 0.02, 0.105), 0.003)
        for sx in (-1, 1):
            add_box(bm, (sx * 0.29, 0, z), (0.02, 0.32, 0.105), 0.003)
    for sx in (-1, 1):
        for sy in (-1, 1):
            add_box(bm, (sx * 0.28, sy * 0.18, 0.2), (0.04, 0.04, 0.40), 0.004)
    # two handles: rectangular frames (4 bars) on the +-X sides
    for sx in (-1, 1):
        x = sx * 0.31
        add_box(bm, (x, 0, 0.2 + 0.03), (0.02, 0.16, 0.015), 0.003)
        add_box(bm, (x, 0, 0.2 - 0.03), (0.02, 0.16, 0.015), 0.003)
        add_box(bm, (x, 0.0725, 0.2), (0.02, 0.015, 0.045), 0.003)
        add_box(bm, (x, -0.0725, 0.2), (0.02, 0.015, 0.045), 0.003)
    return obj_from_bm(bm, "Reference")


def build_mushroom():
    def stem_c(z):
        return (0.04 * math.sin(0.5 * math.pi * min(z / 0.17, 1.0)), 0.0)

    stem = [(0, 0, 0), (0.016, 0.004, 0), (0.028, 0.012, 0), (0.024, 0.04, 0), (0.019, 0.08, 0),
            (0.017, 0.12, 0), (0.018, 0.16, 0), (0, 0.17, 0)]
    bm = revolve(stem, seg=32, cfun=stem_c)
    cap = [(0, 0.235, 0), (0.03, 0.233, 0), (0.06, 0.222, 0), (0.085, 0.200, 0), (0.100, 0.172, 0),
           (0.105, 0.150, 0), (0.100, 0.138, 0), (0.090, 0.135, 1), (0.070, 0.140, 1),
           (0.050, 0.146, 1), (0.030, 0.152, 0.5), (0, 0.158, 0)]
    bm2 = revolve(cap, seg=72, cx=0.04, cy=0.0,
                  wave=lambda th, g: 0.004 * g * math.cos(36 * th))
    me2 = bpy.data.meshes.new("tmp")
    bm2.to_mesh(me2)
    bm2.free()
    bm.from_mesh(me2)
    bpy.data.meshes.remove(me2)
    return obj_from_bm(bm, "Reference", smooth=True)


def build_suzanne():
    bpy.ops.mesh.primitive_monkey_add(size=0.2)
    ob = bpy.context.active_object
    ob.name = "Reference"
    bpy.context.view_layer.objects.active = ob
    mod = ob.modifiers.new("sub", 'SUBSURF')
    mod.levels = 1
    bpy.ops.object.modifier_apply(modifier=mod.name)
    for p in ob.data.polygons:
        p.use_smooth = True
    co = np.empty(len(ob.data.vertices) * 3, np.float32)
    ob.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    lo, hi = co.min(0), co.max(0)
    off = Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
    ob.data.transform(__import__("mathutils").Matrix.Translation(off))
    ob.location = (0, 0, 0)
    bpy.context.view_layer.update()
    return ob


BUILDERS = {"vase": build_vase, "crate": build_crate, "mushroom": build_mushroom,
            "suzanne": build_suzanne}


def build_reference(case):
    clear_scene()
    return BUILDERS[case]()


# ------------------------------------------------------------ geometry
class Geo:
    pass


def extract(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    g = Geo()
    Vs, Ts, off = [], [], 0
    g.nonmanifold, g.edges, g.loose, g.finite = 0, 0, 0, True
    for ob in objs:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        try:
            n = len(me.vertices)
            if n == 0:
                continue
            me.calc_loop_triangles()
            co = np.empty(n * 3, np.float32)
            me.vertices.foreach_get("co", co)
            co = co.reshape(n, 3).astype(np.float64)
            mw = np.array(ob.matrix_world)
            co = co @ mw[:3, :3].T + mw[:3, 3]
            m = len(me.loop_triangles)
            tri = np.empty(m * 3, np.int32)
            me.loop_triangles.foreach_get("vertices", tri)
            if not np.isfinite(co).all():
                g.finite = False
                co = np.nan_to_num(co)
            Vs.append(co)
            Ts.append(tri.reshape(-1, 3).astype(np.int64) + off)
            off += n
            bm = bmesh.new()
            bm.from_mesh(me)
            g.edges += len(bm.edges)
            g.nonmanifold += sum(1 for e in bm.edges if len(e.link_faces) != 2)
            seen = set()
            for v in bm.verts:
                if v.index in seen:
                    continue
                g.loose += 1
                seen.add(v.index)
                st = [v]
                while st:
                    x = st.pop()
                    for e in x.link_edges:
                        o = e.other_vert(x)
                        if o.index not in seen:
                            seen.add(o.index)
                            st.append(o)
            bm.free()
        finally:
            ev.to_mesh_clear()
    if Vs:
        g.V, g.T = np.vstack(Vs), np.vstack(Ts)
    else:
        g.V, g.T = np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    g.tris = len(g.T)
    g.bvh = BVHTree.FromPolygons(g.V.tolist(), g.T.tolist()) if g.tris else None
    if g.tris:
        g.bmin, g.bmax = g.V.min(0), g.V.max(0)
    else:
        g.bmin = g.bmax = np.zeros(3)
    g.size = g.bmax - g.bmin
    return g


def mesh_objects():
    return [o for o in bpy.context.scene.objects if o.type == 'MESH']


def pick_candidate():
    objs = mesh_objects()
    named = [o for o in objs if o.name == "Candidate"]
    return (named, "Candidate") if named else (objs, "all_meshes_joined")


# ---------------------------------------------------------------- views
def view_basis(dirv, up):
    d = Vector(dirv).normalized()
    right = d.cross(Vector(up)).normalized()
    up2 = right.cross(d).normalized()
    return d, right, up2


def cast_view(bvh, center, dirv, up, extent, N, corners=None, normals=False):
    """Orthographic ray-cast grid. Returns mask (N,N) bool, normals (N,N,3), depth (N,N).
    Row 0 is the top of the image."""
    d, right, up2 = view_basis(dirv, up)
    D = extent * 8.0
    base = Vector(center) - d * D
    mask = np.zeros((N, N), bool)
    nrm = np.zeros((N, N, 3), np.float32) if normals else None
    dep = np.zeros((N, N), np.float32) if normals else None
    i0, i1, j0, j1 = 0, N, 0, N
    if corners is not None:
        us = [(Vector(c) - Vector(center)).dot(right) for c in corners]
        vs = [(Vector(c) - Vector(center)).dot(up2) for c in corners]
        i0 = max(0, int((min(us) / extent + 0.5) * N) - 2)
        i1 = min(N, int((max(us) / extent + 0.5) * N) + 3)
        j0 = max(0, int((0.5 - max(vs) / extent) * N) - 2)
        j1 = min(N, int((0.5 - min(vs) / extent) * N) + 3)
    bx, by, bz = base
    rx, ry, rz = right
    ux, uy, uz = up2
    ray = bvh.ray_cast
    for j in range(j0, j1):
        v = (0.5 - (j + 0.5) / N) * extent
        for i in range(i0, i1):
            u = ((i + 0.5) / N - 0.5) * extent
            loc, nor, idx, dist = ray(Vector((bx + rx * u + ux * v, by + ry * u + uy * v,
                                              bz + rz * u + uz * v)), d, D * 2.0)
            if loc is not None:
                mask[j, i] = True
                if normals:
                    nrm[j, i] = nor
                    dep[j, i] = dist
    return mask, nrm, dep


def shade(mask, nrm, dirv, up):
    d, right, up2 = view_basis(dirv, up)
    n = nrm.copy()
    for _ in range(2):  # box blur of the normal field inside the mask: fake smooth shading
        acc = np.zeros_like(n)
        cnt = np.zeros(mask.shape, np.float32)
        for dj in (-1, 0, 1):
            for di in (-1, 0, 1):
                m = np.roll(np.roll(mask, dj, 0), di, 1)
                acc += np.roll(np.roll(n * mask[..., None], dj, 0), di, 1)
                cnt += m
        n = np.where(mask[..., None], acc / np.maximum(cnt, 1)[..., None], 0)
    ln = np.linalg.norm(n, axis=2, keepdims=True)
    n = n / np.maximum(ln, 1e-9)
    dn = np.array(d)
    flip = (n @ dn) > 0
    n[flip] *= -1
    L = -d * 0.7 + up2 * 0.5 - right * 0.4
    L = np.array(L.normalized())
    s = 0.18 + 0.82 * np.clip(n @ L, 0, 1)
    img = np.empty(mask.shape + (3,), np.float32)
    img[...] = 0.88
    img[mask] = np.stack([s[mask] * 0.92, s[mask] * 0.95, s[mask]], axis=1)
    return img


def save_png(rgb, path):
    N = rgb.shape[0]
    img = bpy.data.images.new("tmp_png", N, N, alpha=False)
    rgba = np.ones((N, N, 4), np.float32)
    rgba[..., :3] = rgb[::-1]
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


GRADE_VIEWS = {"front": ((0, 1, 0), (0, 0, 1)),
               "side": ((-1, 0, 0), (0, 0, 1)),
               "top": ((0, 0, -1), (0, 1, 0))}


# -------------------------------------------------------------- scoring
def prepare_ref(ref):
    c = (ref.bmin + ref.bmax) / 2
    ref.center = c
    ref.diag = float(np.linalg.norm(ref.size))
    ref.extent = float(ref.size.max()) * 1.5
    ref.masks = {k: cast_view(ref.bvh, c, d, u, ref.extent, GRID)[0]
                 for k, (d, u) in GRADE_VIEWS.items()}
    ref.samples = sample_surface(ref, 1)
    return ref


def sample_surface(g, seed, n=N_SAMPLES):
    rng = np.random.default_rng(seed)
    a, b, c = g.V[g.T[:, 0]], g.V[g.T[:, 1]], g.V[g.T[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    if area.sum() <= 0:
        return np.zeros((0, 3))
    idx = rng.choice(len(area), size=n, p=area / area.sum())
    r1, r2 = rng.random(n), rng.random(n)
    s = np.sqrt(r1)
    u, v, w = 1 - s, s * (1 - r2), s * r2
    return a[idx] * u[:, None] + b[idx] * v[:, None] + c[idx] * w[:, None]


def mean_nearest(bvh, pts):
    tot = 0.0
    fn = bvh.find_nearest
    for p in pts:
        r = fn(Vector(p))
        tot += r[3] if r[0] is not None else 1e3
    return tot / max(len(pts), 1)


def grade_geo(ref, cand, case):
    """ref must be prepared. Returns dict with components and total (0..1)."""
    out = {"case": case["name"] if "name" in case else "?"}
    if cand.tris == 0:
        out.update(total=0.0, error="candidate has no triangles")
        return out
    comp = {}
    for k, (d, u) in GRADE_VIEWS.items():
        m = cast_view(cand.bvh, ref.center, d, u, ref.extent, GRID)[0]
        r = ref.masks[k]
        union = np.logical_or(m, r).sum()
        comp["iou_" + k] = float(np.logical_and(m, r).sum() / union) if union else 0.0
    ious = [comp["iou_front"], comp["iou_side"], comp["iou_top"]]
    comp["iou_mean"] = float(np.mean(ious))
    iou_score = float(np.mean([i ** 3 for i in ious]))
    cs = sample_surface(cand, 2)
    d1 = mean_nearest(ref.bvh, cs)
    d2 = mean_nearest(cand.bvh, ref.samples)
    cd = 0.5 * (d1 + d2) / ref.diag
    comp["chamfer_norm"] = float(cd)
    chamfer_score = math.exp(-cd / CHAMFER_SCALE)
    rel = np.abs(cand.size - ref.size) / np.maximum(ref.size, 1e-9)
    comp["bbox_size"] = [float(x) for x in cand.size]
    comp["bbox_rel_err"] = [float(x) for x in rel]
    bbox_score = max(0.0, 1.0 - BBOX_SLOPE * float(rel.mean()))
    base = W_IOU * iou_score + W_CHAMFER * chamfer_score + W_BBOX * bbox_score

    # non-manifold edges are only penalised beyond what the reference itself has
    nm_frac = max(0, cand.nonmanifold - getattr(ref, "nonmanifold", 0)) / max(cand.edges, 1)
    topo_mult = 1.0 - min(0.3, 10.0 * nm_frac)
    allowed = case.get("allowed_loose_parts", 1)
    if cand.loose > allowed:
        topo_mult *= 0.9
    budget = case.get("tri_budget", 10 ** 9)
    budget_mult = 1.0 if cand.tris <= budget else max(0.5, budget / cand.tris)
    comp.update(nonmanifold_edges=cand.nonmanifold, loose_parts=cand.loose,
                loose_allowed=allowed, tris=cand.tris, tri_budget=budget,
                nan=not cand.finite)
    total = base * topo_mult * budget_mult
    if not cand.finite:
        total = 0.0
    out.update(components=comp,
               scores=dict(iou=iou_score, chamfer=chamfer_score, bbox=bbox_score),
               weights=dict(iou=W_IOU, chamfer=W_CHAMFER, bbox=W_BBOX),
               multipliers=dict(topology=topo_mult, budget=budget_mult),
               total=float(max(0.0, min(1.0, total))))
    return out
