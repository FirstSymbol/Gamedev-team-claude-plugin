"""Grade the `suzanne_game` case: hero organic asset for a game = kept high sculpt + budgeted loop retopo + baked normal map.

Usage: blender -b --factory-startup --python grade_suzanne_game.py -- --candidate out/candidate.blend
           [--high out/high.blend] [--normal out/normal.png] [--out score.json]
No `--normal` (or a missing file) = the Candidate is judged with a flat map (its own interpolated normals).
Deterministic (fixed seeds), no render engine. Details and weights: README.md, section "suzanne_game".

total = (0.25 geometry + 0.25 topology + 0.30 normal_map + 0.20 relief) * map_validity * high_mult * directx_mult
 (a) geometry   = grade.py's grade_geo of `Candidate` vs the hidden Suzanne (IoU/chamfer/bbox, already x non-manifold/budget mult; 6000 tris)
 (b) topology   = 0.40 loops (>= 2 closed loops around eye L, eye R, mouth) + 0.25 quads (0 at <= 50 %, 1 at >= 90 % of FACES before
                  triangulation) + 0.15 poles (excess poles in the eye/mouth annuli + global pole share) + 0.10 X symmetry + 0.10 UV
                  (share of non-degenerate UV triangles x share of UVs inside 0..1). Zones come from the hidden reference.
 (c) normal_map = decode Candidate + normal.png (Candidate's own MikkTSpace basis, OpenGL) at 16k texel-centre points; per target
                  0.6 exp(-mean/6 deg) + 0.4 (1 - share > 15 deg) (mean/share weigh a "flat" and a "detail" half 50/50).
                  normal_map = 0.6 BAKE (target = the agent's own High at the closest point: cage, rays, UVs, tangents; 0 without
                  High) + 0.4 vs the hidden Suzanne's smooth normal (sculpt detail fidelity). DirectX check uses the High target.
 (d) relief     = front + 3/4 shaded renders of Candidate WITH the decoded map (ray-cast Lambert, same light as the input PNGs) vs the
                  input shaded PNGs, ref_compare structure correlation; divided by the hidden reference rendered the same way
                  (renderer-mismatch calibration, like shade_regrade.py); mean over the two views, clipped to 0..1.
 map_validity = size (2048 square 1, other square .85, non-square .7) x min(1, blue>0.5 share / .9) x (.85 if median |len-1| > .1)
                x (.9 non 8/16-bit); no map -> 1 (the normal_map/relief terms already punish it).
 high_mult    = 0.9 + 0.1 * (geometry score of `High` vs the hidden reference); x0.8 if High is missing or not denser than 3x Candidate's tris.
 directx_mult = 0.85 if flipping green lowers the mean angular error by > 10 % (and > 0.25 deg): a DirectX map.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
sys.path.insert(0, SCRIPTS)
import numpy as np
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
import artbench_lib as L
import bake_lib as B
import grade_bake as GB
import grade_retopo as GR
import retopo_lib as R
import ref_compare as RC

REF_BLEND = os.path.join(L.OUT_DIR, "refs", "suzanne.blend")
INPUT_DIR = os.path.join(L.OUT_DIR, "inputs", "suzanne")
ZONES_JSON = os.path.join(L.OUT_DIR, "refs", "suzanne_game_zones.json")    # HIDDEN, derived from the reference
WEIGHTS = {"geometry": 0.25, "topology": 0.25, "normal_map": 0.30, "relief": 0.20}
TOPO_W = {"loops": 0.40, "quads": 0.25, "poles": 0.15, "symmetry": 0.10, "uv": 0.10}
ERR_SCALE_DEG = 6.0
N_EVAL = 16000
MAX_GAP = 0.004               # m: normal samples further than this from the reference surface are skipped (valid_share term)
DETAIL_DEG = 4.0
RES = 384                      # relief render grid (the input PNGs are 768: 2x2 box average)
MAP_SIZE = 2048
HIGH_FACTOR = 3.0
VIEWS = {"front": ((0, 1, 0), (0, 0, 1)), "threequarter": ((-0.75, 1.0, -0.7), (0, 0, 1))}

_REF = None
_ZONES = None


def arg(args, key, default=None):
    return args[args.index(key) + 1] if key in args else default


def clip01(x):
    return float(min(1.0, max(0.0, x)))


# ------------------------------------------------------------------ hidden reference
def bary(P, A, Bv, C):
    v0, v1, v2 = Bv - A, C - A, P - A
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = np.where(np.abs(d00 * d11 - d01 * d01) < 1e-18, 1e-18, d00 * d11 - d01 * d01)
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    u = 1 - v - w
    u, v, w = (np.clip(x, 0, None) for x in (u, v, w))
    s = np.maximum(u + v + w, 1e-12)
    return u / s, v / s, w / s


def load_ref():
    """Hidden Suzanne: prepared geometry (artbench_lib) + area-weighted smooth vertex normals (cached per process)."""
    global _REF
    if _REF is not None:
        return _REF
    bpy.ops.wm.open_mainfile(filepath=REF_BLEND)
    ref = L.prepare_ref(L.extract(L.mesh_objects()))
    V, T = ref.V, ref.T
    fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    vn = np.zeros_like(V)
    for k in range(3):
        np.add.at(vn, T[:, k], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    if float(((V - ref.center) * vn).sum(1).mean()) < 0:      # make them point outwards
        vn = -vn
    ref.vn = vn
    ref.cache = {}
    _REF = ref
    return ref


def as_normal_target(g):
    """Any extracted mesh (the agent's own High) as a normal-lookup target like the reference: smooth vertex normals."""
    V, T = g.V, g.T
    fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    vn = np.zeros_like(V)
    for k in range(3):
        np.add.at(vn, T[:, k], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    center = (g.bmin + g.bmax) / 2
    if float(((V - center) * vn).sum(1).mean()) < 0:
        vn = -vn
    g.vn, g.center, g.cache = vn, center, {}
    return g


def ref_normals_idx(ref, P, idx):
    a, b, c = (ref.V[ref.T[idx, k]] for k in range(3))
    u, v, w = bary(P, a, b, c)
    n = u[:, None] * ref.vn[ref.T[idx, 0]] + v[:, None] * ref.vn[ref.T[idx, 1]] + w[:, None] * ref.vn[ref.T[idx, 2]]
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def ref_normals_at(ref, P):
    """Smooth reference normal at the closest surface point of each P."""
    loc = np.zeros_like(P)
    idx = np.zeros(len(P), np.int64)
    fn = ref.bvh.find_nearest
    for i, p in enumerate(P):
        r = fn(Vector(p))
        loc[i], idx[i] = (r[0], r[2]) if r[0] is not None else (p, 0)
    return ref_normals_idx(ref, loc, idx), np.linalg.norm(P - loc, axis=1)


def get_zones():
    """Eye/mouth zones in the Suzanne frame from the hidden reference (monkey control cage + the retopo case's definition,
    shifted by the difference of the two bbox offsets). Cached in out/refs/suzanne_game_zones.json."""
    global _ZONES
    if _ZONES is not None:
        return _ZONES
    if os.path.isfile(ZONES_JSON):
        _ZONES = json.load(open(ZONES_JSON, encoding="utf-8"))
        return _ZONES
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_monkey_add(size=0.2)
    ob = bpy.context.active_object
    m = ob.modifiers.new("s", 'SUBSURF')
    m.levels = 1
    me = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    co = np.array([v.co[:] for v in me.vertices])
    lo, hi = co.min(0), co.max(0)
    off = [float(-(lo[0] + hi[0]) / 2), float(-(lo[1] + hi[1]) / 2), float(-lo[2])]
    ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()
    bpy.data.objects.remove(ob, do_unlink=True)
    zones = R.monkey_zones(off)
    off2 = json.load(open(R.REF_JSON, encoding="utf-8"))["offset"]
    zones["mouth"]["centre"][0] += off[0] - off2[0]
    zones["mouth"]["centre"][2] += off[2] - off2[2]
    zones["offset"] = off
    json.dump(zones, open(ZONES_JSON, "w", encoding="utf-8"), indent=1)
    _ZONES = zones
    return zones


# ------------------------------------------------------------------ candidate loading (evaluated mesh, world space, MikkTSpace)
def load_cand(ob):
    """Like grade_bake.load_low but for any object, on the evaluated mesh (modifiers count)."""
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        uvl = me.uv_layers.active
        has_uv = uvl is not None
        me.calc_loop_triangles()
        if has_uv:
            me.calc_tangents(uvmap=uvl.name)
        nv, nl, nt, npoly = len(me.vertices), len(me.loops), len(me.loop_triangles), len(me.polygons)
        co = np.empty(nv * 3, np.float32)
        me.vertices.foreach_get("co", co)
        mw = np.array(ob.matrix_world)
        R3 = mw[:3, :3]
        co = co.reshape(nv, 3).astype(np.float64) @ R3.T + mw[:3, 3]
        tri_v = np.empty(nt * 3, np.int32)
        me.loop_triangles.foreach_get("vertices", tri_v)
        tri_l = np.empty(nt * 3, np.int32)
        me.loop_triangles.foreach_get("loops", tri_l)
        tri_p = np.empty(nt, np.int32)
        me.loop_triangles.foreach_get("polygon_index", tri_p)
        uv = np.zeros(nl * 2, np.float32)
        tan = np.zeros(nl * 3, np.float32)
        sgn = np.ones(nl, np.float32)
        if has_uv:
            try:
                uvl.uv.foreach_get("vector", uv)
            except Exception:
                uvl.data.foreach_get("uv", uv)
            me.loops.foreach_get("tangent", tan)
            me.loops.foreach_get("bitangent_sign", sgn)
        nor = np.empty(nl * 3, np.float32)
        me.loops.foreach_get("normal", nor)
        ls = np.empty(npoly, np.int32)
        me.polygons.foreach_get("loop_start", ls)
        lt = np.empty(npoly, np.int32)
        me.polygons.foreach_get("loop_total", lt)
        smooth = np.empty(npoly, bool)
        me.polygons.foreach_get("use_smooth", smooth)
    finally:
        ev.to_mesh_clear()
    return {"co": co, "tri_v": tri_v.reshape(-1, 3), "tri_l": tri_l.reshape(-1, 3), "tri_p": tri_p,
            "uv": uv.reshape(-1, 2).astype(np.float64), "tan": tan.reshape(-1, 3).astype(np.float64) @ R3.T,
            "nor": nor.reshape(-1, 3).astype(np.float64) @ R3.T, "sgn": sgn.astype(np.float64), "ls": ls, "lt": lt,
            "tris": int(nt), "has_uv": has_uv, "smooth_share": float(smooth.mean()) if npoly else 0.0}


# ------------------------------------------------------------------ (b) topology
def topology(ob, low, zones, ref):
    g = GR.mesh_geo(ob)
    nF = len(g.polys)
    comp, sc = {}, {}
    nq = sum(1 for p in g.polys if len(p) == 4)
    nt = sum(1 for p in g.polys if len(p) == 3)
    comp.update(faces=nF, quads=nq, tris_faces=nt, ngons=nF - nq - nt, quad_share=round(nq / max(nF, 1), 4),
                tris_after_triangulation=g.tris)
    bm = GR.build_bm(g)
    V = g.V
    y_front = float(ref.bmin[1] + ref.size[1] * 0.5)
    feats = {}
    for name in ("eye_L", "eye_R"):
        z = zones[name]
        feats[name] = dict(centre=(z["centre"][0], z["centre"][2]), scale=(1.0, 1.0), band=z["band_r"], pole=z["pole_annulus_r"])
    zm = zones["mouth"]
    feats["mouth"] = dict(centre=(zm["centre"][0], zm["centre"][2]), scale=tuple(zm["axes"]), band=zm["band_rho"],
                          pole=zm["pole_annulus_rho"])
    loops = GR.edge_loops(bm) if nF <= 30000 else []
    counts = {}
    for name, f in feats.items():
        counts[name] = len(GR.loop_stats(bm, V, loops, f["centre"], f["scale"], f["band"], y_front))
    comp.update(loops_per_feature=counts, closed_edge_loops_total=len(loops))
    sc["loops"] = float(np.mean([min(n, 2) / 2 for n in counts.values()]))
    sc["quads"] = clip01((nq / max(nF, 1) - 0.5) / 0.4)
    val = np.array([len(v.link_edges) for v in bm.verts])
    inter = np.array([GR.is_interior(v) for v in bm.verts])
    is_pole = inter & (val != 4)
    pole_share = float(is_pole.sum() / max(inter.sum(), 1))
    zone_poles = {}
    for name, f in feats.items():
        rr = np.hypot((V[:, 0] - f["centre"][0]) / f["scale"][0], (V[:, 2] - f["centre"][1]) / f["scale"][1])
        zone_poles[name] = int((is_pole & (rr >= f["pole"][0]) & (rr <= f["pole"][1]) & (V[:, 1] < y_front)).sum())
    n_zone = sum(max(0, n - 2) for n in zone_poles.values())
    comp.update(poles_total=int(is_pole.sum()), pole_share=round(pole_share, 4), zone_poles=zone_poles, zone_poles_excess=n_zone)
    sc["poles"] = 0.6 * math.exp(-n_zone / 8.0) + 0.4 * clip01(1 - (pole_share - 0.05) / 0.25)
    el = np.array([e.calc_length() for e in bm.edges]) if len(bm.edges) else np.array([1.0])
    tol = 0.35 * float(np.median(el))
    kd = KDTree(len(V))
    for i, p in enumerate(V):
        kd.insert(Vector(p), i)
    kd.balance()
    ok = sum(1 for p in V if kd.find(Vector((-p[0], p[1], p[2])))[2] <= tol)
    comp["symmetry_share"] = round(ok / max(len(V), 1), 4)
    sc["symmetry"] = float(ok / max(len(V), 1))
    bm.free()
    # UV
    if low["has_uv"]:
        uv = low["uv"][low["tri_l"]]                                   # (nt,3,2)
        ar = 0.5 * np.abs((uv[:, 1, 0] - uv[:, 0, 0]) * (uv[:, 2, 1] - uv[:, 0, 1]) - (uv[:, 2, 0] - uv[:, 0, 0]) * (uv[:, 1, 1] - uv[:, 0, 1]))
        nondeg = float((ar > 1e-10).mean())
        inside = float(((low["uv"] >= -1e-4) & (low["uv"] <= 1 + 1e-4)).all(1).mean())
        tot = float(ar.sum())            # unwrapped island area; mirrored X halves may overlap once (<= 2.0), more = overlap
        comp.update(uv_nondegenerate_share=round(nondeg, 4), uv_inside_01_share=round(inside, 4), uv_area_sum=round(tot, 4))
        sc["uv"] = nondeg * inside * min(1.0, 2.0 / max(tot, 1e-9))
    else:
        comp["uv_nondegenerate_share"] = 0.0
        sc["uv"] = 0.0
    total = sum(TOPO_W[k] * sc[k] for k in TOPO_W)
    return total, sc, comp


# ------------------------------------------------------------------ (c) normal map fidelity
def map_validity(rgb_pts, info, W, H):
    nlen = np.linalg.norm(rgb_pts * 2 - 1, axis=1)
    blue_ok = float(np.mean(rgb_pts[:, 2] > 0.5))
    len_dev = float(np.median(np.abs(nlen - 1.0)))
    size_mult = 1.0 if (W == MAP_SIZE and H == MAP_SIZE) else (0.85 if W == H else 0.7)
    bits_ok = info["depth_bits_per_pixel"] in (24, 32, 48, 64)
    v = size_mult * min(1.0, blue_ok / 0.9) * (1.0 if len_dev < 0.1 else 0.85) * (1.0 if bits_ok else 0.9)
    return v, dict(blue_gt_half_frac=round(blue_ok, 4), vector_len_median_dev=round(len_dev, 4), bits_ok=bool(bits_ok),
                   size_mult=size_mult)


def normal_fidelity(low, rgb, info, ref):
    W, H = (info["width"], info["height"]) if rgb is not None else (MAP_SIZE, MAP_SIZE)
    pool = GB.make_pool(low, W, H)
    n = len(pool["P"])
    if n < 100:
        return None
    rng = np.random.default_rng(3)
    sel = rng.choice(n, min(N_EVAL, n), replace=False)
    P, T, N, sg, uv = (pool[k][sel] for k in ("P", "T", "N", "sgn", "uv"))
    if rgb is None:
        col = np.tile(np.array([0.5, 0.5, 1.0]), (len(P), 1))
    else:
        ix = np.clip(np.floor(uv[:, 0] * W).astype(int), 0, W - 1)
        iy = np.clip(np.floor(uv[:, 1] * H).astype(int), 0, H - 1)
        col = rgb[iy, ix, :3].astype(np.float64)
    nr, dist = ref_normals_at(ref, P)
    # only points within MAX_GAP of the reference and on the same side (thin ears: the closest point can be the other
    # side of the shell); points further off are the geometry term's business
    ok = (dist <= MAX_GAP) & ((nr * N).sum(1) > 0)
    if ok.sum() < 100:
        return None
    P, T, N, sg, col, nr = P[ok], T[ok], N[ok], sg[ok], col[ok], nr[ok]
    valid_share = float(ok.mean())
    e = GB.ang(GB.decode(col, T, N, sg), nr)
    ef = GB.ang(GB.decode(col, T, N, sg, flip_g=True), nr)
    base = GB.ang(N, nr)
    detail = base > DETAIL_DEG

    def two_half(x, f=lambda a: a.mean()):
        if detail.sum() >= 50 and (~detail).sum() >= 50:
            return 0.5 * f(x[~detail]) + 0.5 * f(x[detail])
        return f(x)
    mean, mean_flip = two_half(e), two_half(ef)
    pct = two_half(e, lambda a: float((a > 15).mean()))
    out = {"mean_err_deg": float(mean), "pct_gt15": float(pct), "mean_err_green_flipped_deg": float(mean_flip),
           "mean_err_no_map_deg": float(two_half(base)), "p90_err_deg": float(np.percentile(e, 90)),
           "detail_share": float(detail.mean()), "samples": int(len(P)), "valid_share": valid_share}
    out["mean_err_flat_deg"] = float(e[~detail].mean()) if (~detail).any() else None
    out["mean_err_detail_deg"] = float(e[detail].mean()) if detail.any() else None
    valid, vinfo = (1.0, {}) if rgb is None else map_validity(col, info, W, H)
    out.update(vinfo)
    return out, valid


# ------------------------------------------------------------------ (d) relief render
def cast_hits(bvh, center, dirv, up, extent, N):
    d, right, up2 = L.view_basis(dirv, up)
    D = extent * 8.0
    bx, by, bz = Vector(center) - d * D
    rx, ry, rz = right
    ux, uy, uz = up2
    ray = bvh.ray_cast
    jj, ii, loc, idx = [], [], [], []
    for j in range(N):
        v = (0.5 - (j + 0.5) / N) * extent
        for i in range(N):
            u = ((i + 0.5) / N - 0.5) * extent
            p, _, k, _ = ray(Vector((bx + rx * u + ux * v, by + ry * u + uy * v, bz + rz * u + uz * v)), d, D * 2.0)
            if p is not None:
                jj.append(j)
                ii.append(i)
                loc.append(p[:])
                idx.append(k)
    return np.array(jj), np.array(ii), np.array(loc, np.float64).reshape(-1, 3), np.array(idx, np.int64)


def lambert(shape, jj, ii, nrm, dirv, up):
    d, right, up2 = L.view_basis(dirv, up)
    n = nrm.copy()
    n[(n @ np.array(d)) > 0] *= -1
    Ld = np.array((-d * 0.7 + up2 * 0.5 - right * 0.4).normalized())
    img = np.full(shape, 0.88, np.float32)
    img[jj, ii] = 0.18 + 0.82 * np.clip(n @ Ld, 0, 1)
    mask = np.zeros(shape, bool)
    mask[jj, ii] = True
    return img, mask


def bilinear(rgb, uv):
    H, W = rgb.shape[:2]
    x = np.clip(uv[:, 0] * W - 0.5, 0, W - 1)
    y = np.clip(uv[:, 1] * H - 0.5, 0, H - 1)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    x1, y1 = np.minimum(x0 + 1, W - 1), np.minimum(y0 + 1, H - 1)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    c = rgb[..., :3].astype(np.float64)
    return (c[y0, x0] * (1 - fx) * (1 - fy) + c[y0, x1] * fx * (1 - fy) + c[y1, x0] * (1 - fx) * fy + c[y1, x1] * fx * fy)


def cand_hit_normals(low, rgb, loc, idx):
    a, b, c = (low["co"][low["tri_v"][idx, k]] for k in range(3))
    u, v, w = bary(loc, a, b, c)
    Lp = low["tri_l"][idx]

    def mix(arr):
        return u[:, None] * arr[Lp[:, 0]] + v[:, None] * arr[Lp[:, 1]] + w[:, None] * arr[Lp[:, 2]]
    T, N = mix(low["tan"]), mix(low["nor"])
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-12)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    if rgb is None or not low["has_uv"]:
        return N
    col = bilinear(rgb, mix(low["uv"]))
    return GB.decode(col, T, N, low["sgn"][Lp[:, 0]])


def input_luma(view):
    path = os.path.join(INPUT_DIR, f"{view}_shaded.png")
    arr, info = GB.load_normal_map(path)
    a = arr[..., :3].mean(2)[::-1]                                   # rows top-first
    k = info["width"] // RES
    return a.reshape(RES, k, RES, k).mean((1, 3)).astype(np.float32)


def relief(low, rgb, ref):
    res = {}
    cbvh = BVHTree.FromPolygons(low["co"].tolist(), low["tri_v"].tolist())
    for vn, (d, up) in VIEWS.items():
        ext = float(ref.size.max()) * 1.2 if vn == "front" else ref.diag * 1.1
        key = ("view", vn)
        if key not in ref.cache:
            jj, ii, loc, idx = cast_hits(ref.bvh, ref.center, d, up, ext, RES)
            Lref, A = lambert((RES, RES), jj, ii, ref_normals_idx(ref, loc, idx), d, up)
            Lr = input_luma(vn)
            ref.cache[key] = (Lr, Lref, A, float(RC._shade_metrics(Lr, Lref, A, A)[0]))
        Lr, Lref, A, s_ref = ref.cache[key]
        jj, ii, loc, idx = cast_hits(cbvh, ref.center, d, up, ext, RES)
        if len(jj) == 0:
            res[vn] = {"shade": 0.0, "ref_shade": s_ref, "rel": 0.0}
            continue
        Lc, Bm = lambert((RES, RES), jj, ii, cand_hit_normals(low, rgb, loc, idx), d, up)
        s = float(RC._shade_metrics(Lr, Lc, A, Bm)[0])
        res[vn] = {"shade": round(s, 4), "ref_shade": round(s_ref, 4), "rel": round(clip01(s / max(s_ref, 1e-3)), 4)}
    return float(np.mean([v["rel"] for v in res.values()])), res


# ------------------------------------------------------------------ main grading
def grade(cand_path, high_path=None, normal_path=None):
    ref = load_ref()
    zones = get_zones()
    case = L.load_case("suzanne")
    case["name"] = "suzanne_game"
    res = {"case": "suzanne_game", "components": {}, "scores": {}, "multipliers": {}, "weights": dict(WEIGHTS),
           "topology_weights": dict(TOPO_W), "flags": []}
    c, m = res["components"], res["multipliers"]

    # High (kept sculpt): geometry vs the reference + must be much denser than the low
    high_tris, high_score, high_target = None, None, None
    if high_path and os.path.isfile(high_path):
        try:
            bpy.ops.wm.open_mainfile(filepath=high_path)
            hob = bpy.data.objects.get("High") or next((o for o in bpy.data.objects if o.type == 'MESH'), None)
            gh = L.extract([hob])
            hc = dict(case, tri_budget=10 ** 9, allowed_loose_parts=10)
            hs = L.grade_geo(ref, gh, hc)
            high_tris, high_score = gh.tris, hs["total"]
            high_target = as_normal_target(gh)
            c["high"] = {"tris": gh.tris, "geometry_total": round(high_score, 4), "name": hob.name}
        except Exception as e:
            res["flags"].append(f"high_unreadable: {type(e).__name__}: {e}")
    else:
        res["flags"].append("no_high_blend")

    # Candidate
    bpy.ops.wm.open_mainfile(filepath=cand_path)
    ob = bpy.data.objects.get("Candidate")
    if ob is None or ob.type != 'MESH':
        cands = [o for o in bpy.data.objects if o.type == 'MESH' and o.name != "High"]
        if not cands:
            res.update(total=0.0, error="no mesh object `Candidate`")
            return res
        ob = max(cands, key=lambda o: len(o.data.polygons))
        res["flags"].append("no_object_named_Candidate")
    rgb, info = None, None
    if normal_path and os.path.isfile(normal_path):
        rgb, info = GB.load_normal_map(normal_path)
        c["map"] = dict(info)
    else:
        res["flags"].append("no_normal_map (judged with a flat map)")
    g = L.extract([ob])
    geo = L.grade_geo(ref, g, case)
    c["geometry"] = geo.get("components", {})
    c["geometry_multipliers"] = geo.get("multipliers", {})
    s_geo = float(geo.get("total", 0.0))
    if g.tris == 0 or not g.finite:
        res.update(total=0.0, error="empty mesh or NaN")
        return res
    low = load_cand(ob)
    c["smooth_shaded_share"] = round(low["smooth_share"], 3)
    if not low["has_uv"]:
        res["flags"].append("no_uv_layer")

    s_topo, topo_scores, topo_comp = topology(ob, low, zones, ref)
    c["topology"] = topo_comp
    res["topology_scores"] = {k: round(v, 4) for k, v in topo_scores.items()}

    # normal map = 0.6 BAKE fidelity (map decoded on the low vs the agent's OWN High: cage, rays, UVs, tangents, green
    # channel) + 0.4 fidelity vs the hidden reference (how close the sculpted detail is to Suzanne). Scoring only vs the
    # reference punished a clean bake of a sculpt that differs from Suzanne (run 2026-12-02: map 11 deg > no map 9 deg).
    def nm_score(d):
        return (0.6 * math.exp(-d["mean_err_deg"] / ERR_SCALE_DEG) + 0.4 * (1.0 - d["pct_gt15"])) \
            * min(1.0, d["valid_share"] / 0.9)
    s_nm, valid, dx_mult = 0.0, 1.0, 1.0
    if low["has_uv"]:
        nf = normal_fidelity(low, rgb, info, ref)
        nh = normal_fidelity(low, rgb, info, high_target) if high_target is not None else None
        if nf is not None:
            nfd, valid = nf
            c["normal_map"] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in nfd.items()}
            s_ref = nm_score(nfd)
            dxd = nfd
            if nh is not None:
                nhd = nh[0]
                c["normal_map_vs_high"] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in nhd.items()}
                s_bake = nm_score(nhd)
                dxd = nhd                      # the green channel shows best against the source it was baked from
            else:
                s_bake = 0.0                   # no High: the bake cannot be verified
                res["flags"].append("bake_unverifiable_without_high")
            s_nm = 0.6 * s_bake + 0.4 * s_ref
            c["normal_map_split"] = {"bake_vs_high": round(s_bake, 4), "vs_reference": round(s_ref, 4)}
            if rgb is not None and dxd["mean_err_green_flipped_deg"] < 0.9 * dxd["mean_err_deg"] \
                    and dxd["mean_err_deg"] - dxd["mean_err_green_flipped_deg"] > 0.25:
                dx_mult = 0.85
                res["flags"].append("directx_green_suspected")
        else:
            res["flags"].append("no_valid_uv_samples")
    if low["has_uv"]:
        s_rel, rel_detail = relief(low, rgb, ref)
    else:
        s_rel, rel_detail = relief(low, None, ref)[0], {}
    c["relief"] = rel_detail

    hm = 0.9 + 0.1 * (high_score if high_score is not None else 0.0)
    if high_tris is None or high_tris < HIGH_FACTOR * g.tris:
        hm *= 0.8
        res["flags"].append(f"high_missing_or_not_denser (high {high_tris} tris vs low {g.tris}, need >= {HIGH_FACTOR}x)")
    m.update(map_validity=round(valid, 4), high=round(hm, 4), directx=dx_mult)
    res["scores"] = {"geometry": round(s_geo, 4), "topology": round(s_topo, 4), "normal_map": round(s_nm, 4),
                     "relief": round(s_rel, 4)}
    raw = sum(WEIGHTS[k] * res["scores"][k] for k in WEIGHTS)
    res["raw_weighted"] = round(raw, 4)
    res["total"] = round(clip01(raw * valid * hm * dx_mult), 4)
    return res


def main():
    args = L.script_args()
    cand = arg(args, "--candidate")
    out = arg(args, "--out", os.path.join(os.path.dirname(cand), "score.json"))
    try:
        ab = lambda p: os.path.abspath(p) if p else p       # noqa: E731  (Blender resolves relative paths against the .blend)
        result = grade(ab(cand), ab(arg(args, "--high")), ab(arg(args, "--normal")))
    except Exception as e:      # unreadable/corrupt candidate scores 0, never crashes the bench
        import traceback
        result = {"case": "suzanne_game", "total": 0.0, "error": f"{type(e).__name__}: {e}",
                  "trace": traceback.format_exc()[-800:]}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print("SCORE_JSON " + json.dumps(result))


if __name__ == "__main__":
    main()
