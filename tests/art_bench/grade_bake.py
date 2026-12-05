"""Grade the `bake` case: how well Low + the agent's tangent-space normal map reproduce the hidden reference high.

Usage: blender -b --factory-startup --python grade_bake.py -- --normal out/normal.png [--high out/high.blend]
           [--low out/inputs/bake/low.blend] [--ref out/refs/bake_high.blend] [--out score.json] [--case bake]
Scoring is documented in README.md ("bake" case). Deterministic (fixed seed), no rendering.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
import artbench_lib as L
import bake_lib as B

POOL = 300000          # candidate texel-centre points on Low (area weighted)
N_FLAT, N_DETAIL = 10000, 10000
DETAIL_DEG = 4.0       # reference normal deviates from Low's by more than this -> "detail" sample
CELL = 0.04            # m, detail samples are stratified over cells of this size (every feature counts)
RAY_UP, RAY_MAX = 0.03, 0.07
ERR_SCALE_DEG = 8.0    # score = 0.6 * exp(-mean_err / ERR_SCALE_DEG) + ...
SEAM_TEXELS = 3.0
W_MEAN, W_PCT, W_SEAM = 0.6, 0.2, 0.2
HIGH_CHAMFER_SCALE = 0.003


def arg(args, key, default=None):
    return args[args.index(key) + 1] if key in args else default


# --------------------------------------------------------------- loading
def load_low(path):
    bpy.ops.wm.open_mainfile(filepath=path)
    ob = bpy.data.objects.get("Low") or next(o for o in bpy.data.objects if o.type == 'MESH')
    me = ob.data
    uvl = me.uv_layers.active
    me.calc_loop_triangles()
    me.calc_tangents(uvmap=uvl.name)
    nv, nl, nt, npoly = len(me.vertices), len(me.loops), len(me.loop_triangles), len(me.polygons)
    co = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(nv, 3).astype(np.float64)
    mw = np.array(ob.matrix_world)
    R = mw[:3, :3]
    co = co @ R.T + mw[:3, 3]
    tri_v = np.empty(nt * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tri_v)
    tri_l = np.empty(nt * 3, np.int32)
    me.loop_triangles.foreach_get("loops", tri_l)
    tri_p = np.empty(nt, np.int32)
    me.loop_triangles.foreach_get("polygon_index", tri_p)
    uv = np.empty(nl * 2, np.float32)
    try:
        uvl.uv.foreach_get("vector", uv)
    except Exception:
        uvl.data.foreach_get("uv", uv)
    tan = np.empty(nl * 3, np.float32)
    me.loops.foreach_get("tangent", tan)
    nor = np.empty(nl * 3, np.float32)
    me.loops.foreach_get("normal", nor)
    sgn = np.empty(nl, np.float32)
    me.loops.foreach_get("bitangent_sign", sgn)
    ls = np.empty(npoly, np.int32)
    me.polygons.foreach_get("loop_start", ls)
    lt = np.empty(npoly, np.int32)
    me.polygons.foreach_get("loop_total", lt)
    d = {"co": co, "tri_v": tri_v.reshape(-1, 3), "tri_l": tri_l.reshape(-1, 3), "tri_p": tri_p,
         "uv": uv.reshape(-1, 2).astype(np.float64),
         "tan": tan.reshape(-1, 3).astype(np.float64) @ R.T, "nor": nor.reshape(-1, 3).astype(np.float64) @ R.T,
         "sgn": sgn.astype(np.float64), "ls": ls, "lt": lt, "tris": int(nt)}
    return d


def load_normal_map(path):
    """Returns (rgb float (H,W,3) row 0 = BOTTOM like Blender, info dict). Non-Color: raw values."""
    img = bpy.data.images.load(path, check_existing=False)
    img.colorspace_settings.name = 'Non-Color'
    try:
        img.alpha_mode = 'CHANNEL_PACKED'
    except Exception:
        pass
    W, H = img.size
    arr = np.empty(W * H * 4, np.float32)
    img.pixels.foreach_get(arr)
    arr = arr.reshape(H, W, 4)
    info = {"width": int(W), "height": int(H), "depth_bits_per_pixel": int(img.depth), "is_float": bool(img.is_float),
            "channels": int(img.channels)}
    return arr, info


# --------------------------------------------------------------- sampling
def tri_geometry(low):
    a, b, c = (low["co"][low["tri_v"][:, i]] for i in range(3))
    cr = np.cross(b - a, c - a)
    area = 0.5 * np.linalg.norm(cr, axis=1)
    fn = cr / np.maximum(2 * area, 1e-12)[:, None]
    return a, b, c, area, fn


def make_pool(low, W, H, seed=1):
    rng = np.random.default_rng(seed)
    a, b, c, area, fn = tri_geometry(low)
    use = fn[:, 1] < 0.5                                   # everything except the back face (+Y)
    p = np.where(use, area, 0.0)
    p = p / p.sum()
    ti = rng.choice(len(p), size=POOL, p=p)
    r1, r2 = rng.random(POOL), rng.random(POOL)
    s = np.sqrt(r1)
    u0, u1, u2 = 1 - s, s * (1 - r2), s * r2
    L3 = low["tri_l"][ti]
    uv = low["uv"][L3]                                      # (N,3,2)
    uvp = u0[:, None] * uv[:, 0] + u1[:, None] * uv[:, 1] + u2[:, None] * uv[:, 2]
    # snap to the centre of the texel containing the point (this is where a bake evaluates), re-solve barycentrics
    uvs = (np.floor(uvp * [W, H]) + 0.5) / [W, H]
    v0, v1, v2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0], uvs - uv[:, 0]
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    ok = np.abs(den) > 1e-14
    den = np.where(ok, den, 1.0)
    w1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
    w2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
    w0 = 1 - w1 - w2
    ok &= (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
    ti, w0, w1, w2, uvs = ti[ok], w0[ok], w1[ok], w2[ok], uvs[ok]
    L3 = low["tri_l"][ti]

    def mix(arr):
        return w0[:, None] * arr[L3[:, 0]] + w1[:, None] * arr[L3[:, 1]] + w2[:, None] * arr[L3[:, 2]]

    P = w0[:, None] * a[ti] + w1[:, None] * b[ti] + w2[:, None] * c[ti]
    T, N = mix(low["tan"]), mix(low["nor"])
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-12)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    sg = low["sgn"][L3[:, 0]]
    return {"P": P, "Nf": fn[ti], "T": T, "N": N, "sgn": sg, "uv": uvs, "poly": low["tri_p"][ti]}


def ref_normals(bvh, P, Nf):
    """Normal of the reference high at the first hit of a ray cast from 3 cm above Low along -N."""
    from mathutils import Vector
    out = np.zeros_like(P)
    hit = np.zeros(len(P), bool)
    o = P + Nf * RAY_UP
    for i in range(len(P)):
        d = Vector(-Nf[i])
        loc, nor, _, _ = bvh.ray_cast(Vector(o[i]), d, RAY_MAX)
        if loc is not None:
            n = np.array(nor)
            if n.dot(-Nf[i]) > 0:                          # hit normal should oppose the ray direction
                n = -n
            out[i] = n
            hit[i] = True
    return out, hit


def decode(rgb, T, N, sgn, flip_g=False):
    x, y, z = rgb[:, 0] * 2 - 1, rgb[:, 1] * 2 - 1, rgb[:, 2] * 2 - 1
    if flip_g:
        y = -y
    Bt = sgn[:, None] * np.cross(N, T)
    v = T * x[:, None] + Bt * y[:, None] + N * z[:, None]
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)


def ang(a, b):
    return np.degrees(np.arccos(np.clip((a * b).sum(1), -1, 1)))


def border_info(low, uv, poly, W, H):
    """Distance (texels) to the nearest edge of the sample's UV island (= polygon), nearest-edge foot and outward dir."""
    K = int(low["lt"].max())
    ea = np.zeros((len(low["lt"]), K, 2))
    eb = np.zeros_like(ea)
    cen = np.zeros((len(low["lt"]), 2))
    for p in range(len(low["lt"])):
        s, n = int(low["ls"][p]), int(low["lt"][p])
        pts = low["uv"][s:s + n] * [W, H]
        cen[p] = pts.mean(0)
        for k in range(K):
            ea[p, k] = pts[k % n]
            eb[p, k] = pts[(k + 1) % n] if k < n else pts[1 % n]
    q = uv * [W, H]
    best = np.full(len(q), 1e9)
    foot = np.zeros_like(q)
    for k in range(K):
        A, Bp = ea[poly, k], eb[poly, k]
        ab = Bp - A
        t = np.clip(((q - A) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-12), 0, 1)
        f = A + ab * t[:, None]
        d = np.linalg.norm(q - f, axis=1)
        m = d < best
        best = np.where(m, d, best)
        foot = np.where(m[:, None], f, foot)
    out = foot - cen[poly]
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)
    return best, foot, out


def wpercentile(x, w, q):
    o = np.argsort(x)
    cw = np.cumsum(w[o])
    cw /= cw[-1]
    return float(x[o][min(len(x) - 1, int(np.searchsorted(cw, q)))])


# --------------------------------------------------------------- grading
def grade_bake(normal_path, low_path, ref_path, high_path=None, case=None):
    case = case or {}
    out = {"case": "bake"}
    # 1) reference high
    bpy.ops.wm.open_mainfile(filepath=ref_path)
    ref = L.extract(L.mesh_objects())
    ref.diag = float(np.linalg.norm(ref.size))
    # 2) Low + its tangents
    low = load_low(low_path)
    # 3) normal map
    if not os.path.isfile(normal_path):
        out.update(total=0.0, error="no normal map file")
        return out
    try:
        img, info = load_normal_map(normal_path)
    except Exception as e:
        out.update(total=0.0, error=f"normal map unreadable: {type(e).__name__}: {e}")
        return out
    H, W = img.shape[:2]
    comp = {"map": info}
    if not np.isfinite(img).all():
        out.update(total=0.0, error="normal map contains NaN/Inf", components=comp)
        return out

    pool = make_pool(low, W, H)
    n_pool = len(pool["P"])
    rn, hit = ref_normals(ref.bvh, pool["P"], pool["Nf"])
    for k in pool:
        pool[k] = pool[k][hit]
    rn = rn[hit]
    comp["pool_points"], comp["pool_rays_missed"] = int(n_pool), int(n_pool - hit.sum())

    uvp = pool["uv"]
    ix = np.clip(np.floor(uvp[:, 0] * W).astype(int), 0, W - 1)
    iy = np.clip(np.floor(uvp[:, 1] * H).astype(int), 0, H - 1)
    rgb = img[iy, ix, :3].astype(np.float64)
    vec = decode(rgb, pool["T"], pool["N"], pool["sgn"])
    err = ang(vec, rn)
    err_flip = ang(decode(rgb, pool["T"], pool["N"], pool["sgn"], flip_g=True), rn)
    detail = ang(rn, pool["Nf"]) > DETAIL_DEG

    # eval set: N_FLAT flat samples + detail samples stratified over spatial cells (every feature weighs the same)
    rng = np.random.default_rng(7)
    flat_idx = np.flatnonzero(~detail)
    flat_idx = rng.choice(flat_idx, size=min(N_FLAT, len(flat_idx)), replace=False) if len(flat_idx) else flat_idx
    det_idx = np.flatnonzero(detail)
    P = pool["P"]
    cells = {}
    for i in det_idx:
        cells.setdefault((int(P[i, 0] // CELL), int(P[i, 2] // CELL), int(P[i, 1] // 0.05)), []).append(i)
    per_cell = max(1, N_DETAIL // max(1, len(cells)))
    sel, wts = [], []
    for key in sorted(cells):
        idx = np.array(cells[key])
        take = rng.choice(idx, size=min(per_cell, len(idx)), replace=False)
        sel.extend(take.tolist())
        wts.extend([1.0 / (len(cells) * len(take))] * len(take))
    sel = np.array(sel, int)
    wts = np.array(wts)
    if len(flat_idx) and len(sel):
        e_all = np.concatenate([err[flat_idx], err[sel]])
        w_all = np.concatenate([np.full(len(flat_idx), 0.5 / len(flat_idx)), 0.5 * wts])
        ef_all = np.concatenate([err_flip[flat_idx], err_flip[sel]])
    elif len(flat_idx):
        e_all, w_all, ef_all = err[flat_idx], np.full(len(flat_idx), 1.0 / len(flat_idx)), err_flip[flat_idx]
    else:
        e_all, w_all, ef_all = err[sel], wts, err_flip[sel]
    w_all = w_all / w_all.sum()
    mean_err = float(np.sum(w_all * e_all))
    pct15 = float(np.sum(w_all * (e_all > 15)))
    p90 = wpercentile(e_all, w_all, 0.90)
    mean_flip = float(np.sum(w_all * ef_all))
    comp.update(mean_err_deg=mean_err, p90_err_deg=p90, pct_gt15=pct15,
                mean_err_flat_deg=float(err[flat_idx].mean()) if len(flat_idx) else None,
                mean_err_detail_deg=float(np.sum(wts * err[sel]) / wts.sum()) if len(sel) else None,
                n_flat=int(len(flat_idx)), n_detail=int(len(sel)), detail_cells=len(cells),
                mean_err_if_green_flipped_deg=mean_flip,
                directx_green_suspected=bool(mean_flip < 0.6 * mean_err and mean_err > 5))

    # seams: error within SEAM_TEXELS of an island border vs interior, plus validity of the padding outside it
    dist, foot, outward = border_info(low, uvp, pool["poly"], W, H)
    near = dist <= SEAM_TEXELS
    inner = ~near
    b_err = float(err[near].mean()) if near.sum() else 0.0
    i_err = float(err[inner].mean()) if inner.sum() else 0.0
    excess = max(0.0, b_err - i_err)
    q = (foot + outward * 2.0)[near][:6000]
    qx = np.clip(np.floor(q[:, 0]).astype(int), 0, W - 1)
    qy = np.clip(np.floor(q[:, 1]).astype(int), 0, H - 1)
    pv = img[qy, qx, :3].astype(np.float64) * 2 - 1
    ln = np.linalg.norm(pv, axis=1)
    pad_ok = float(np.mean((ln > 0.8) & (ln < 1.2) & (pv[:, 2] > 0.2))) if len(pv) else 1.0
    seam_clean = 0.5 * math.exp(-excess / 15.0) + 0.5 * pad_ok
    comp.update(seam_border_mean_err_deg=b_err, seam_interior_mean_err_deg=i_err, seam_excess_deg=excess,
                seam_border_samples=int(near.sum()), padding_valid_frac=pad_ok)

    # map validity
    isl = rgb  # decoded texels at sample points (island interiors)
    nlen = np.linalg.norm(isl * 2 - 1, axis=1)
    blue_ok = float(np.mean(isl[:, 2] > 0.5))
    len_dev = float(np.median(np.abs(nlen - 1.0)))
    exp_size = int(case.get("map_size", 2048))
    size_mult = 1.0 if (W == exp_size and H == exp_size) else (0.85 if W == H else 0.7)
    blue_mult = min(1.0, blue_ok / 0.9)
    norm_mult = 1.0 if len_dev < 0.1 else 0.85
    bits_ok = info["depth_bits_per_pixel"] in (24, 32, 48, 64)
    validity = size_mult * blue_mult * norm_mult * (1.0 if bits_ok else 0.9)
    comp.update(blue_gt_half_frac=blue_ok, vector_len_median_dev=len_dev, size_expected=exp_size,
                bits_ok=bits_ok, map_validity=validity)

    mean_score = math.exp(-mean_err / ERR_SCALE_DEG)
    pct_score = 1.0 - pct15
    core = W_MEAN * mean_score + W_PCT * pct_score + W_SEAM * seam_clean

    # the agent's High (sanity gate: 0.9 .. 1.0)
    hs = 0.0
    hi = {"present": False}
    if high_path and os.path.isfile(high_path):
        try:
            bpy.ops.wm.open_mainfile(filepath=high_path)
            objs = [o for o in bpy.data.objects if o.name == "High" and o.type == 'MESH'] or L.mesh_objects()
            if objs:
                cand = L.extract(objs)
                rel = np.abs(cand.size - ref.size) / np.maximum(ref.size, 1e-9)
                bbox_score = max(0.0, 1.0 - 5.0 * float(rel.mean()))
                cs = L.sample_surface(cand, 2)
                rs = L.sample_surface(ref, 1)
                cd = 0.5 * (L.mean_nearest(ref.bvh, cs) + L.mean_nearest(cand.bvh, rs)) / ref.diag
                ch_score = math.exp(-cd / HIGH_CHAMFER_SCALE)
                hs = 0.5 * bbox_score + 0.5 * ch_score
                hi = {"present": True, "tris": int(cand.tris), "bbox_size": [float(x) for x in cand.size],
                      "bbox_rel_err": [float(x) for x in rel], "chamfer_norm": float(cd),
                      "bbox_score": bbox_score, "chamfer_score": ch_score, "score": hs,
                      "over_budget": bool(cand.tris > case.get("high_tri_budget", 2000000)), "nan": not cand.finite}
        except Exception as e:
            hi = {"present": False, "error": f"{type(e).__name__}: {e}"}
    high_mult = 0.9 + 0.1 * hs
    if hi.get("over_budget"):
        high_mult *= 0.8
    comp["high"] = hi

    total = core * validity * high_mult
    out.update(components=comp,
               scores=dict(mean_err=mean_score, pct_gt15=pct_score, seam=seam_clean, core=core, high=hs),
               weights=dict(mean_err=W_MEAN, pct_gt15=W_PCT, seam=W_SEAM),
               multipliers=dict(validity=validity, high=high_mult),
               total=float(max(0.0, min(1.0, total))))
    return out


def main():
    args = L.script_args()
    case = L.load_case(arg(args, "--case", "bake"))
    normal = arg(args, "--normal")
    low = arg(args, "--low", os.path.join(L.OUT_DIR, "inputs", "bake", "low.blend"))
    ref = arg(args, "--ref", os.path.join(L.OUT_DIR, "refs", "bake_high.blend"))
    high = arg(args, "--high")
    out = arg(args, "--out", os.path.join(os.path.dirname(normal or "."), "score.json"))
    ab = lambda p: os.path.abspath(p) if p else p      # open_mainfile changes what relative paths resolve against
    normal, low, ref, high, out = ab(normal), ab(low), ab(ref), ab(high), ab(out)
    try:
        result = grade_bake(normal, low, ref, high, case)
    except Exception as e:  # unreadable/corrupt input scores 0, never crashes the bench
        result = {"case": "bake", "total": 0.0, "error": f"{type(e).__name__}: {e}"}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print("SCORE_JSON " + json.dumps(result))


if __name__ == "__main__":
    main()
