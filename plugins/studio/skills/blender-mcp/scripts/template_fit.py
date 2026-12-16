"""Template fit: put a known-good base body onto ANY humanoid mesh and show, per body region, where and by how many mm it deviates.

Idea: a defect is only a defect after PROPORTIONS are matched. So the script works in two steps and reports them separately.
  Step 1 PROPORTIONS (scale-normalised ratios target/template, never counted as shape defects): height, arm span, width / depth of the
    body slice at 14 heights (|x| < 0.16 H window, 1..99 percentile), landmark heights hip / waist / neck (z/H).
  Step 2 FIT of the template onto the target after step 1:
    a) uniform scale (H ratio) + alignment (xy centroid, feet z, then 5 median-translation ICP rounds),
    b) piecewise-linear z stretch through the landmarks (0, hip, waist, neck, 1),
    c) per-region AFFINE (head, torso, arm L/R, leg L/R; soft membership, trimmed point-to-point least squares, 6 rounds): this is the
       "proportion fit" of limb lengths / thickness. A bump smaller than a region is NOT absorbed by it,
    d) DEVIATION = signed distance from every template point (after a-c) to the closest target point along the template normal
       (normal-compatible hits only; coverage is reported). + = the target surface is OUT of the template (bump / fat / wide),
       - = IN (dent / thin / flat). This is the table and the heat-map,
    e) non-rigid refinement (embedded deformation, coarse-to-fine nodes 0.06 / 0.03 / 0.015 H, normal displacement, graph-smoothed): the
       template is morphed onto the target; its residual says how much the fit could not explain (topology, clothes, outliers) and the
       smoothed field is the "how to move" (saved with --save-npz).
Region names come from shape_scan.label_bodymap (imported, not duplicated). Frame: metres, up +Z, front -Y, body symmetric about x = 0.
Outputs (--out dir): template_fit.json, template_fit.md, template_fit_heat.png (front / back / +X side, diverging blue = in, white = 0,
red = out, colour range = 98th percentile of |deviation|, region labels = name + signed mean mm), optional template_fit_fit.npz.
Per region: n points, coverage %, signed mean mm, p95 of |d| mm, max (signed value of the largest |d|) mm, fit residual p95 mm after the
non-rigid step; plus HOTSPOTS (top local extrema: region, position, mm, half-height radius) = the "where and how to correct" list.
Commands (Blender required: BVH + the shape_scan label function; the template blend is opened read-only and never saved):
  blender -b --factory-startup -P template_fit.py -- fit --target-blend t.blend [--target-object NAME] --out dir
        [--template base_body.blend] [--template-object NAME] [--n-points 40000] [--no-nonrigid] [--views front,back,side]
        [--mpp 2.6] [--save-npz]
  default template = $STUDIO_HUMAN_TEMPLATE (the project's base-body .blend); none set -> pass --template.
  object default = the mesh with most vertices in the file.
  import: run(template_arrays=(V, F), target_arrays=(V, F), out=...) (arrays in metres; safe in the live Blender).
  run(target_blend=...) opens files, so it is HEADLESS ONLY (refused in the live Blender by _live_guard).
Limits: needs a standing T/A-pose humanoid of similar pose (hits farther than 0.06 H or against the normal are dropped and counted in
coverage); target winding must be outward (auto-flipped when the mean normal points inward); deviations of regions that the template
labelling cuts differently from the target (label fractions of H) shift between neighbouring regions.
"""
import argparse
import json
import math
import os
import struct
import sys
import time
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
MARK = "@@JSON@@"
DEFAULT_TEMPLATE = os.environ.get("STUDIO_HUMAN_TEMPLATE")  # the project's base-body .blend; None -> pass --template
LEVELS = [0.04, 0.10, 0.20, 0.30, 0.40, 0.47, 0.52, 0.57, 0.62, 0.68, 0.74, 0.80, 0.86, 0.92]
GROUPS = ["head", "torso", "arm_L", "arm_R", "leg_L", "leg_R"]
PART_GROUP = {"head": "head", "neck": "head", "arm_upper_L": "arm_L", "arm_fore_L": "arm_L", "hand_L": "arm_L",
              "arm_upper_R": "arm_R", "arm_fore_R": "arm_R", "hand_R": "arm_R", "leg_upper_L": "leg_L", "leg_lower_L": "leg_L",
              "foot_L": "leg_L", "leg_upper_R": "leg_R", "leg_lower_R": "leg_R", "foot_R": "leg_R"}


# ------------------------------------------------------------------ mesh helpers
def vnormals(V, F):
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, F[:, k], fn)
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    return N / np.maximum(ln, 1e-12)


def tri_area(V, F):
    return 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1).sum()


def orient_outward(V, F):
    """flip the winding when the mean normal points to the body centre (BVH normals are used for the compatibility test)."""
    N = vnormals(V, F)
    if float(np.einsum("ij,ij->i", N, V - V.mean(0)).sum()) < 0:
        return V, F[:, ::-1].copy(), True
    return V, F, False


def mesh_from_object(ob):
    import bpy
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    n = len(me.vertices)
    V = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", V)
    me.calc_loop_triangles()
    t = len(me.loop_triangles)
    F = np.empty(t * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", F)
    ev.to_mesh_clear()
    M = np.array(ob.matrix_world)
    V = V.reshape(n, 3).astype(np.float64) @ M[:3, :3].T + M[:3, 3]
    F = F.reshape(t, 3)
    if np.linalg.det(M[:3, :3]) < 0:
        F = F[:, ::-1]
    return V, np.ascontiguousarray(F)


def load_mesh(path, name=None):
    """open a .blend READ-ONLY (never saved) and return (V, F, object name); name=None -> the mesh with most vertices.
    Headless only (opening a file replaces the live session): live callers pass template_arrays/target_arrays."""
    import bpy
    import _live_guard as lg
    if not path:
        raise ValueError("no .blend given: pass --template/--target-blend or set $STUDIO_HUMAN_TEMPLATE")
    lg.open_blend(path, load_ui=False)
    obs = [o for o in bpy.data.objects if o.type == "MESH"]
    if name:
        ob = bpy.data.objects[name]
    else:
        ob = max(obs, key=lambda o: len(o.data.vertices))
    V, F = mesh_from_object(ob)
    return V, F, ob.name


def subsample(V, N, n_target):
    """voxel clustering -> ~n_target vertex indices (first vertex of each cell, deterministic)."""
    if len(V) <= n_target:
        return np.arange(len(V))
    lo = V.min(0)
    ext = V.max(0) - lo
    cell = float(np.cbrt(np.prod(np.maximum(ext, 1e-6)) / n_target)) * 0.35
    for _ in range(6):
        key = np.floor((V - lo) / cell).astype(np.int64)
        k = (key[:, 0] * 100003 + key[:, 1]) * 100019 + key[:, 2]
        _, first = np.unique(k, return_index=True)
        if 0.7 * n_target <= len(first) <= 1.4 * n_target:
            break
        cell *= math.sqrt(len(first) / n_target)
    return np.sort(first)


# ------------------------------------------------------------------ step 1: proportions
def slice_stats(V, order, zs, f, H, z0, xc, win=0.16, band=0.005):
    lo = np.searchsorted(zs, z0 + (f - band) * H)
    hi = np.searchsorted(zs, z0 + (f + band) * H)
    idx = order[lo:hi]
    if len(idx) < 8:
        return float("nan"), float("nan")
    p = V[idx]
    p = p[np.abs(p[:, 0] - xc) < win * H]
    if len(p) < 8:
        return float("nan"), float("nan")
    w = np.percentile(p[:, 0], 99) - np.percentile(p[:, 0], 1)
    d = np.percentile(p[:, 1], 99) - np.percentile(p[:, 1], 1)
    return float(w), float(d)


def proportions_of(V):
    z0 = float(V[:, 2].min())
    H = float(V[:, 2].max() - z0)
    order = np.argsort(V[:, 2])
    zs = V[order, 2]
    xc = float((V[:, 0].min() + V[:, 0].max()) / 2)
    rows = {"H": H, "arm_span_H": float((V[:, 0].max() - V[:, 0].min()) / H), "depth_total_H": float((V[:, 1].max() - V[:, 1].min()) / H)}
    for f in LEVELS:
        w, d = slice_stats(V, order, zs, f, H, z0, xc)
        rows["width_%.2f" % f] = w / H
        rows["depth_%.2f" % f] = d / H
    fg = np.arange(0.30, 0.955, 0.005)
    wc = np.array([slice_stats(V, order, zs, f, H, z0, xc, band=0.004)[0] for f in fg]) / H
    k = np.ones(5) / 5.0
    wv = np.where(np.isnan(wc), np.nanmean(wc), wc)
    ws = np.convolve(np.pad(wv, 2, mode="edge"), k, mode="valid")

    def arg(lo, hi, fn):
        m = (fg >= lo) & (fg <= hi)
        i = np.where(m)[0]
        return float(fg[i[fn(ws[i])]])
    rows["hip_f"] = arg(0.45, 0.58, np.argmax)
    rows["waist_f"] = arg(0.58, 0.70, np.argmin)
    rows["neck_f"] = arg(0.82, 0.95, np.argmin)
    return rows, z0, H


def compare_proportions(a, b):
    """a = template, b = target. ratio_norm = target / template of the H-normalised value; landmarks as difference of z/H."""
    out = []
    for k in a:
        if k == "H":
            out.append(dict(name="height_m", template=round(a[k], 4), target=round(b[k], 4), ratio=round(b[k] / a[k], 4),
                            kind="size", note="uniform scale applied; NOT a shape defect"))
        elif k.endswith("_f"):
            out.append(dict(name=k.replace("_f", "_z_over_H"), template=round(a[k], 4), target=round(b[k], 4),
                            ratio=round(b[k] - a[k], 4), kind="landmark_diff", note="z/H difference (+ = target higher)"))
        else:
            r = b[k] / a[k] if a[k] and not math.isnan(a[k]) and not math.isnan(b[k]) else float("nan")
            out.append(dict(name=k, template=round(a[k], 4), target=round(b[k], 4), ratio=round(r, 4), kind="ratio_norm",
                            note="" if (math.isnan(r) or abs(r - 1) < 0.03) else "differs > 3 %"))
    return out


# ------------------------------------------------------------------ BVH correspondences
class Target:
    def __init__(self, V, F):
        from mathutils.bvhtree import BVHTree
        self.V = V
        self.bvh = BVHTree.FromPolygons([tuple(v) for v in V.tolist()], [tuple(t) for t in F.tolist()])

    def hits(self, P, N, dmax, compat=0.3):
        n = len(P)
        H = np.zeros((n, 3))
        ok = np.zeros(n, bool)
        fn = self.bvh.find_nearest
        for i in range(n):
            r = fn(P[i].tolist(), dmax)
            if r[0] is None:
                continue
            h = r[1]
            if (r[1][0] * N[i, 0] + r[1][1] * N[i, 1] + r[1][2] * N[i, 2]) <= compat:
                continue
            H[i] = r[0]
            ok[i] = True
        return H, ok


def corr(tg, P, N, dmax, compat=0.3):
    """closest target point per template point; kept when the target face normal agrees with the template normal.
    Returns hit points, valid mask, signed normal distance d = (hit - p) . n (+ = target out)."""
    H, ok = tg.hits(P, N, dmax, compat)
    d = np.einsum("ij,ij->i", H - P, N)
    return H, ok, d


# ------------------------------------------------------------------ step 2: fit
def nn_graph(P, k):
    from mathutils.kdtree import KDTree
    kd = KDTree(len(P))
    for i, p in enumerate(P):
        kd.insert(p.tolist(), i)
    kd.balance()
    idx = np.zeros((len(P), k), np.int64)
    dist = np.zeros((len(P), k))
    for i, p in enumerate(P):
        r = kd.find_n(p.tolist(), k)
        for j, (_, ii, dd) in enumerate(r):
            idx[i, j] = ii
            dist[i, j] = dd
    return kd, idx, dist


def soft_membership(P, group_idx, nbr):
    W = np.zeros((len(P), len(GROUPS)))
    W[np.arange(len(P)), group_idx] = 1.0
    for _ in range(2):
        W = W[nbr].mean(1)
    return W / np.maximum(W.sum(1, keepdims=True), 1e-9)


def affine_stage(P, N, tg, W, dmax, rounds=6, trim=0.15, reg=0.01):
    P = P.copy()
    info = {}
    for it in range(rounds):
        Hh, ok, d = corr(tg, P, N, dmax)
        disp = np.zeros_like(P)
        for g, name in enumerate(GROUPS):
            w = W[:, g] * ok
            if w.sum() < 60:
                continue
            res = np.linalg.norm(Hh - P, axis=1)
            thr = np.quantile(res[w > 0.3], 1 - trim) if (w > 0.3).sum() > 20 else np.inf
            w = w * (res <= thr)
            sw = w.sum()
            c = (w[:, None] * P).sum(0) / sw
            X = P - c
            Q = Hh - c
            Xa = np.hstack([X, np.ones((len(P), 1))])
            sig2 = float((w * (X ** 2).sum(1)).sum() / sw)
            L = np.diag([reg * sw * sig2] * 3 + [0.0])
            M0 = np.vstack([np.eye(3), np.zeros((1, 3))])
            A = Xa.T @ (w[:, None] * Xa) + L
            B = Xa.T @ (w[:, None] * Q) + L @ M0
            M = np.linalg.solve(A + 1e-12 * np.eye(4), B)
            disp += W[:, [g]] * (Xa @ M - X)
            info[name] = dict(scale_xyz=[round(float(np.linalg.norm(M[:3, j])), 4) for j in range(3)],
                              shift_mm=[round(float(v) * 1000, 2) for v in M[3]])
        P = P + disp
    return P, info


def nonrigid_stage(P0, N, tg, H, dmax, iters=3):
    """embedded deformation, coarse to fine; returns fitted positions."""
    from mathutils.kdtree import KDTree
    Q = P0.copy()
    for sp_f in (0.06, 0.03, 0.015):
        sp = sp_f * H
        lo = Q.min(0)
        key = np.floor((Q - lo) / sp).astype(np.int64)
        k = (key[:, 0] * 100003 + key[:, 1]) * 100019 + key[:, 2]
        uk, inv = np.unique(k, return_inverse=True)
        cnt = np.bincount(inv).astype(float)
        nodes = np.stack([np.bincount(inv, weights=Q[:, a]) / cnt for a in range(3)], 1)
        kd = KDTree(len(nodes))
        for i, p in enumerate(nodes):
            kd.insert(p.tolist(), i)
        kd.balance()
        kk = 5
        ni = np.zeros((len(Q), kk), np.int64)
        nw = np.zeros((len(Q), kk))
        for i, p in enumerate(Q):
            for j, (_, ii, dd) in enumerate(kd.find_n(p.tolist(), kk)):
                ni[i, j] = ii
                nw[i, j] = math.exp(-(dd / sp) ** 2 * 0.5)
        nw /= np.maximum(nw.sum(1, keepdims=True), 1e-12)
        nb = np.zeros((len(nodes), 6), np.int64)
        for i, p in enumerate(nodes):
            for j, (_, ii, dd) in enumerate(kd.find_n(p.tolist(), 6)):
                nb[i, j] = ii
        for _ in range(iters):
            Hh, ok, d = corr(tg, Q, N, dmax)
            u = np.where(ok[:, None], d[:, None] * N, 0.0)
            num = np.zeros((len(nodes), 3))
            den = np.zeros(len(nodes))
            for j in range(kk):
                np.add.at(num, ni[:, j], nw[:, [j]] * u)
                np.add.at(den, ni[:, j], nw[:, j] * ok)
            if not (den > 0).any():     # no node has a valid hit: nothing to move this round
                break
            t = num / np.maximum(den, 1e-9)[:, None] * (den > 0.3 * np.median(den[den > 0]))[:, None]
            for _ in range(2):
                t = 0.5 * t + 0.5 * t[nb].mean(1)
            Q = Q + (nw[:, :, None] * t[ni]).sum(1)
    return Q


# ------------------------------------------------------------------ statistics
def region_stats(labels, parts, d, ok, d_fit, ok_fit):
    rows = []
    for i, name in enumerate(parts):
        m = labels == i
        n = int(m.sum())
        if n == 0:
            continue
        mv = m & ok
        row = dict(region=name, n=n, coverage_pct=round(100.0 * mv.sum() / n, 1))
        if mv.sum() >= 3:
            v = d[mv] * 1000
            j = int(np.argmax(np.abs(v)))
            row.update(mean_mm=round(float(v.mean()), 2), p95_mm=round(float(np.percentile(np.abs(v), 95)), 2), max_mm=round(float(v[j]), 2),
                       min_mm=round(float(v.min()), 2), top_mm=round(float(v.max()), 2))
        else:
            row.update(mean_mm=None, p95_mm=None, max_mm=None, min_mm=None, top_mm=None)
        mf = m & ok_fit
        row["fit_resid_p95_mm"] = round(float(np.percentile(np.abs(d_fit[mf] * 1000), 95)), 2) if mf.sum() >= 3 else None
        rows.append(row)
    rows.sort(key=lambda r: -(abs(r["max_mm"]) if r["max_mm"] is not None else -1))
    return rows


def hotspots(P, d, ok, labels, parts, H, top=6):
    cand = np.where(ok)[0]
    if len(cand) == 0:
        return []
    cand = cand[np.argsort(-np.abs(d[cand]))[:4000]]
    chosen = []
    for i in cand:
        if abs(d[i]) < 0.002:
            break
        if all(np.linalg.norm(P[i] - P[j]) > 0.05 * H / 1.66 for j in chosen):
            chosen.append(i)
        if len(chosen) >= top:
            break
    out = []
    for i in chosen:
        near = np.where(ok & (np.linalg.norm(P - P[i], axis=1) < 0.12 * H / 1.66) & (np.sign(d) == np.sign(d[i])) & (np.abs(d) >= 0.5 * abs(d[i])))[0]
        r50 = float(np.linalg.norm(P[near] - P[i], axis=1).max()) if len(near) else 0.0
        side = "OUT of" if d[i] > 0 else "IN to"
        out.append(dict(region=parts[labels[i]], xyz_m=[round(float(v), 4) for v in P[i]], d_mm=round(float(d[i]) * 1000, 2),
                        radius_half_mm=round(r50 * 1000, 1),
                        fix=("target is %.1f mm %s the template here (half-height radius ~%.0f mm); pull the target %s by %.1f mm to match"
                             % (abs(d[i]) * 1000, side, r50 * 1000, "in" if d[i] > 0 else "out", abs(d[i]) * 1000))))
    return out


# ------------------------------------------------------------------ rendering
FONT = {
    "0": [14, 17, 19, 21, 25, 17, 14], "1": [4, 12, 4, 4, 4, 4, 14], "2": [14, 17, 1, 2, 4, 8, 31], "3": [31, 2, 4, 2, 1, 17, 14],
    "4": [2, 6, 10, 18, 31, 2, 2], "5": [31, 16, 30, 1, 1, 17, 14], "6": [6, 8, 16, 30, 17, 17, 14], "7": [31, 1, 2, 4, 8, 8, 8],
    "8": [14, 17, 17, 14, 17, 17, 14], "9": [14, 17, 17, 15, 1, 2, 12], "A": [14, 17, 17, 31, 17, 17, 17], "B": [30, 17, 17, 30, 17, 17, 30],
    "C": [14, 17, 16, 16, 16, 17, 14], "D": [30, 17, 17, 17, 17, 17, 30], "E": [31, 16, 16, 30, 16, 16, 31], "F": [31, 16, 16, 30, 16, 16, 16],
    "G": [14, 17, 16, 23, 17, 17, 15], "H": [17, 17, 17, 31, 17, 17, 17], "I": [14, 4, 4, 4, 4, 4, 14], "J": [7, 2, 2, 2, 2, 18, 12],
    "K": [17, 18, 20, 24, 20, 18, 17], "L": [16, 16, 16, 16, 16, 16, 31], "M": [17, 27, 21, 21, 17, 17, 17], "N": [17, 17, 25, 21, 19, 17, 17],
    "O": [14, 17, 17, 17, 17, 17, 14], "P": [30, 17, 17, 30, 16, 16, 16], "Q": [14, 17, 17, 17, 21, 18, 13], "R": [30, 17, 17, 30, 20, 18, 17],
    "S": [15, 16, 16, 14, 1, 1, 30], "T": [31, 4, 4, 4, 4, 4, 4], "U": [17, 17, 17, 17, 17, 17, 14], "V": [17, 17, 17, 17, 17, 10, 4],
    "W": [17, 17, 17, 21, 21, 27, 17], "X": [17, 17, 10, 4, 10, 17, 17], "Y": [17, 17, 10, 4, 4, 4, 4], "Z": [31, 1, 2, 4, 8, 16, 31],
    "-": [0, 0, 0, 31, 0, 0, 0], "+": [0, 4, 4, 31, 4, 4, 0], ".": [0, 0, 0, 0, 0, 12, 12], "_": [0, 0, 0, 0, 0, 0, 31], " ": [0] * 7,
    ":": [0, 12, 12, 0, 12, 12, 0], "/": [1, 1, 2, 4, 8, 16, 16], "=": [0, 0, 31, 0, 31, 0, 0], "<": [2, 4, 8, 16, 8, 4, 2],
    ">": [8, 4, 2, 1, 2, 4, 8],
}


def text_mask(s, scale=2):
    s = s.upper()
    w = len(s) * 6 * scale
    m = np.zeros((7 * scale, max(w - scale, 1)), bool)
    for ci, ch in enumerate(s):
        g = FONT.get(ch, FONT[" "])
        for r in range(7):
            for c in range(5):
                if g[r] >> (4 - c) & 1:
                    m[r * scale:(r + 1) * scale, (ci * 6 + c) * scale:(ci * 6 + c + 1) * scale] = True
    return m


def put_text(img, s, x, y, scale=2, color=(0, 0, 0), halo=True, center=True):
    m = text_mask(s, scale)
    h, w = m.shape
    x0 = int(x - w / 2) if center else int(x)
    y0 = int(y - h / 2) if center else int(y)
    H, W = img.shape[:2]
    if x0 < 0 or y0 < 0 or x0 + w >= W or y0 + h >= H:
        x0 = max(0, min(x0, W - w - 2))
        y0 = max(0, min(y0, H - h - 2))
    if halo:
        hm = np.zeros((h + 4, w + 4), bool)
        for dy in range(5):
            for dx in range(5):
                hm[dy:dy + h, dx:dx + w] |= m
        sub = img[max(y0 - 2, 0):y0 - 2 + h + 4, max(x0 - 2, 0):x0 - 2 + w + 4]
        hm = hm[:sub.shape[0], :sub.shape[1]]
        sub[hm] = (1, 1, 1)
    sub = img[y0:y0 + h, x0:x0 + w]
    sub[m[:sub.shape[0], :sub.shape[1]]] = color


def heat(d, clip):
    t = np.clip(d / clip, -1, 1)[:, None]
    blue = np.array([0.10, 0.35, 0.80])
    red = np.array([0.85, 0.12, 0.08])
    white = np.ones(3)
    return np.where(t < 0, white + (-t) * (blue - white), white + t * (red - white))


def save_png(path, rgb):
    a = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
    h, w, _ = a.shape
    raw = b"".join(b"\x00" + a[y].tobytes() for y in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


VIEWS = {  # name: (screen-x axis sign, depth sign, facing normal)
    "front": ((0, 1.0), (1, 1.0), np.array([0, -1.0, 0]), "FRONT"),
    "back": ((0, -1.0), (1, -1.0), np.array([0, 1.0, 0]), "BACK"),
    "side": ((1, 1.0), (0, -1.0), np.array([1.0, 0, 0]), "SIDE +X (LEFT)"),
}


def render(P, N, d, ok, labels, parts, rows, views, mpp, path, clip):
    mpp = mpp / 1000.0
    z0, z1 = P[:, 2].min(), P[:, 2].max()
    margin = 40
    hpx = int((z1 - z0) / mpp) + 2 * margin + 60
    panels = []
    col = np.where(ok[:, None], heat(np.where(ok, d, 0), clip), np.array([[0.55, 0.55, 0.55]]))
    mean_by = {r["region"]: r for r in rows}
    for vn in views:
        (ax, asg), (dx, dsg), nv, title = VIEWS[vn]
        sx = asg * P[:, ax]
        lo, hi = sx.min(), sx.max()
        wpx = int((hi - lo) / mpp) + 2 * margin
        img = np.full((hpx, wpx, 3), 0.93)
        face = (N @ nv) > 0.15
        idx = np.where(face)[0]
        px = ((sx[idx] - lo) / mpp).astype(int) + margin
        py = ((z1 - P[idx, 2]) / mpp).astype(int) + margin + 30
        dep = dsg * P[idx, dx]
        order = np.argsort(-dep)
        shade = 0.72 + 0.28 * np.clip(N[idx] @ nv, 0, 1)
        cc = col[idx] * shade[:, None]
        sp = max(2, int(round(0.0065 * (P[:, 2].max() - P[:, 2].min()) / 1.66 * 1.6 / mpp / 1.5)))
        for oy in range(sp):
            for ox in range(sp):
                yy = np.clip(py[order] + oy, 0, hpx - 1)
                xx = np.clip(px[order] + ox, 0, wpx - 1)
                img[yy, xx] = cc[order]
        put_text(img, title, wpx / 2, 14, 2)
        cands = []
        for i, name in enumerate(parts):
            r = mean_by.get(name)
            if not r or r["mean_mm"] is None:
                continue
            sel = idx[labels[idx] == i]
            if len(sel) < 20:
                continue
            cands.append((len(sel), "%s %+.0f" % (name, r["mean_mm"]), ((sx[sel] - lo) / mpp).mean() + margin,
                          ((z1 - P[sel, 2]) / mpp).mean() + margin + 30))
        boxes = []                      # placed label rectangles (x0, y0, x1, y1); big regions first, collisions get a vertical offset, else skipped
        for _, txt, cx, cy in sorted(cands, key=lambda c: -c[0]):
            tw, th = len(txt) * 6 + 4, 11
            for off in (0, -12, 12, -24, 24):
                b = (cx - tw / 2, cy + off - th / 2, cx + tw / 2, cy + off + th / 2)
                if all(b[2] < o[0] or b[0] > o[2] or b[3] < o[1] or b[1] > o[3] for o in boxes):
                    boxes.append(b)
                    put_text(img, txt, cx, cy + off, 1)
                    break
        panels.append(img)
        panels.append(np.full((hpx, 4, 3), 0.5))
    img = np.concatenate(panels[:-1], axis=1)
    # colour bar
    bw = min(360, img.shape[1] - 40)
    bar = heat(np.linspace(-clip, clip, bw), clip)
    y0 = img.shape[0] - 28
    img[y0:y0 + 10, 20:20 + bw] = bar[None]
    put_text(img, "-%.1f MM (TARGET IN)" % (clip * 1000), 20 + 80, y0 - 8, 1)
    put_text(img, "0", 20 + bw / 2, y0 + 20, 1)
    put_text(img, "+%.1f MM (TARGET OUT)" % (clip * 1000), 20 + bw - 80, y0 - 8, 1)
    put_text(img, "GREY = NO VALID HIT", 20 + bw + 110, y0 + 5, 1)
    save_png(path, img)
    return img.shape


# ------------------------------------------------------------------ core
def fit_arrays(Vt, Ft, Vg, Fg, n_points=40000, nonrigid=True, log=None):
    """template (Vt, Ft) onto target (Vg, Fg), metres. Returns dict with arrays and tables."""
    from shape_scan import label_bodymap, PARTS
    t0 = time.time()
    tm = {}

    def tick(k):
        tm[k] = round(time.time() - t0, 2)
        if log:
            log("%s %.1fs" % (k, tm[k]))
    Vt, Ft, flip_t = orient_outward(Vt, Ft)
    Vg, Fg, flip_g = orient_outward(Vg, Fg)
    pt, zt0, Ht = proportions_of(Vt)
    pg, zg0, Hg = proportions_of(Vg)
    props = compare_proportions(pt, pg)
    tick("proportions")
    N0 = vnormals(Vt, Ft)
    sel = subsample(Vt, N0, n_points)
    P = Vt[sel].copy()
    N = N0[sel]
    s = Hg / Ht
    P = (P - np.array([0, 0, zt0])) * s + np.array([0, 0, zg0])
    cg = Vg.mean(0)
    ct = ((Vt - np.array([0, 0, zt0])) * s + np.array([0, 0, zg0])).mean(0)
    P[:, :2] += (cg - ct)[:2]
    knots_t = np.array([0, pt["hip_f"], pt["waist_f"], pt["neck_f"], 1.0]) * Hg + zg0
    knots_g = np.array([0, pg["hip_f"], pg["waist_f"], pg["neck_f"], 1.0]) * Hg + zg0
    if np.all(np.diff(knots_t) > 0) and np.all(np.diff(knots_g) > 0):
        P[:, 2] = np.interp(P[:, 2], knots_t, knots_g)
    tg = Target(Vg, Fg)
    tick("bvh")
    dmax = 0.06 * Hg
    for _ in range(5):
        Hh, ok, d = corr(tg, P, N, dmax)
        if ok.sum() < 10:
            break
        P[:, :2] += np.median((Hh - P)[ok][:, :2], axis=0)
    tick("align")
    bb0, bb1 = P.min(0), P.max(0)
    lab0 = label_bodymap(P, bb0, bb1, front="-Y")
    gi = np.array([GROUPS.index(PART_GROUP.get(PARTS[l], "torso")) for l in lab0])
    kd, nbr, _ = nn_graph(P, 12)
    W = soft_membership(P, gi, nbr)
    P1, ainfo = affine_stage(P, N, tg, W, dmax)
    tick("affine")
    Hh, ok, d = corr(tg, P1, N, dmax)
    labels = label_bodymap(P1, P1.min(0), P1.max(0), front="-Y")
    Q = P1
    if nonrigid:
        Q = nonrigid_stage(P1, N, tg, Hg, dmax)
    Hf, okf, df = corr(tg, Q, N, dmax)
    tick("nonrigid")
    rows = region_stats(labels, PARTS, d, ok, df, okf)
    hs = hotspots(P1, d, ok, labels, PARTS, Hg)
    allv = np.abs(d[ok]) * 1000
    glob = dict(coverage_pct=round(100.0 * ok.mean(), 1), mean_mm=round(float(d[ok].mean() * 1000), 3) if ok.any() else None,
                p95_mm=round(float(np.percentile(allv, 95)), 2) if ok.any() else None,
                max_abs_mm=round(float(allv.max()), 2) if ok.any() else None,
                fit_resid_p95_mm=round(float(np.percentile(np.abs(df[okf]) * 1000, 95)), 2) if okf.any() else None)
    return dict(P=P1, N=N, d=d, ok=ok, labels=labels, parts=PARTS, Q=Q, d_fit=df, ok_fit=okf, rows=rows, hotspots=hs, props=props,
                fit=dict(scale=round(s, 5), z_knots_template_f=[round(float(v), 4) for v in knots_t / Hg - zg0 / Hg],
                         z_knots_target_f=[round(float(v), 4) for v in knots_g / Hg - zg0 / Hg], affine=ainfo, flipped_template=flip_t,
                         flipped_target=flip_g, n_points=len(P), nonrigid=bool(nonrigid)),
                glob=glob, H=Hg, timing=tm)


def to_md(res, meta):
    L = ["# Template fit", "", "Template: %s ; target: %s ; %d points ; %.1f s" % (meta["template"], meta["target"], res["fit"]["n_points"], meta["time_s"]),
         "Sign: + = target surface OUT of the (proportion-matched) template, - = IN. Global: coverage %(coverage_pct)s %%, mean %(mean_mm)s mm, "
         "p95 |d| %(p95_mm)s mm, max |d| %(max_abs_mm)s mm, fit residual p95 %(fit_resid_p95_mm)s mm." % res["glob"], "",
         "## Step 1 proportions (target / template, H-normalised; NOT shape defects)", "", "| item | template | target | ratio | note |", "|---|---|---|---|---|"]
    for r in res["props"]:
        L.append("| %s | %s | %s | %s | %s |" % (r["name"], r["template"], r["target"], r["ratio"], r["note"]))
    L += ["", "Applied: uniform scale %s, z knots (template z/H -> target z/H) %s -> %s." % (res["fit"]["scale"], res["fit"]["z_knots_template_f"], res["fit"]["z_knots_target_f"]),
          "", "## Step 2 deviation per region (mm, after proportions)", "",
          "| region | n | cover % | mean | p95 | max | fit resid p95 |", "|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        L.append("| %s | %d | %s | %s | %s | %s | %s |" % (r["region"], r["n"], r["coverage_pct"], r["mean_mm"], r["p95_mm"], r["max_mm"], r["fit_resid_p95_mm"]))
    L += ["", "## Hotspots (where and how to correct)", ""]
    for h in res["hotspots"]:
        L.append("- %s at %s: %+.1f mm. %s" % (h["region"], h["xyz_m"], h["d_mm"], h["fix"]))
    L += ["", "Region affine (scale of the 3 axes, shift mm) = the part of the difference taken as proportion:", ""]
    for k, v in res["fit"]["affine"].items():
        L.append("- %s: scale %s, shift %s" % (k, v["scale_xyz"], v["shift_mm"]))
    return "\n".join(L) + "\n"


def run(cmd="fit", template=None, template_object=None, target_blend=None, target_object=None, out=None, n_points=40000, nonrigid=True,
        views="front,back,side", mpp=2.6, save_npz=False, template_arrays=None, target_arrays=None, **_):
    if cmd != "fit":
        return {"ok": False, "error": "unknown cmd %r" % cmd}
    t0 = time.time()
    tname = gname = "arrays"
    if template_arrays is not None:
        Vt, Ft = template_arrays
    else:
        template = template or DEFAULT_TEMPLATE
        Vt, Ft, tname = load_mesh(template, template_object)
    if target_arrays is not None:
        Vg, Fg = target_arrays
    else:
        Vg, Fg, gname = load_mesh(target_blend, target_object)
    res = fit_arrays(np.asarray(Vt, float), np.asarray(Ft), np.asarray(Vg, float), np.asarray(Fg), n_points, nonrigid)
    meta = dict(template="%s:%s" % (template, tname) if template else tname, target="%s:%s" % (target_blend, gname) if target_blend else gname,
                time_s=round(time.time() - t0, 1))
    files = {}
    clip = max(0.001, float(np.percentile(np.abs(res["d"][res["ok"]]), 98))) if res["ok"].any() else 0.005
    out_d = dict(ok=True, meta=meta, timing=res["timing"], global_=res["glob"], proportions=res["props"], regions=res["rows"],
                 hotspots=res["hotspots"], fit=res["fit"], heat_clip_mm=round(clip * 1000, 2))
    if out:
        os.makedirs(out, exist_ok=True)
        vs = [v for v in views.split(",") if v in VIEWS]
        files["png"] = os.path.join(out, "template_fit_heat.png")
        render(res["P"], res["N"], res["d"], res["ok"], res["labels"], res["parts"], res["rows"], vs, mpp, files["png"], clip)
        files["json"] = os.path.join(out, "template_fit.json")
        files["md"] = os.path.join(out, "template_fit.md")
        with open(files["md"], "w", encoding="utf-8") as f:
            f.write(to_md(res, meta))
        if save_npz:
            files["npz"] = os.path.join(out, "template_fit_fit.npz")
            np.savez_compressed(files["npz"], P_matched=res["P"], P_fitted=res["Q"], d=res["d"], ok=res["ok"], labels=res["labels"], normals=res["N"])
        out_d["files"] = files
        with open(files["json"], "w", encoding="utf-8") as f:
            json.dump(out_d, f, indent=1, default=lambda o: float(o) if isinstance(o, np.floating) else str(o))
    out_d["arrays"] = res if template_arrays is not None else None
    return out_d


def _parser():
    p = argparse.ArgumentParser(description="fit a base body to a humanoid and report per-region deviation")
    sp = p.add_subparsers(dest="cmd", required=True)
    f = sp.add_parser("fit")
    f.add_argument("--template", default=DEFAULT_TEMPLATE)
    f.add_argument("--template-object", dest="template_object", default=None)
    f.add_argument("--target-blend", dest="target_blend", required=True)
    f.add_argument("--target-object", dest="target_object", default=None)
    f.add_argument("--out", required=True)
    f.add_argument("--n-points", dest="n_points", type=int, default=40000)
    f.add_argument("--no-nonrigid", dest="nonrigid", action="store_false")
    f.add_argument("--views", default="front,back,side")
    f.add_argument("--mpp", type=float, default=2.6, help="mm per pixel of the heat-map")
    f.add_argument("--save-npz", dest="save_npz", action="store_true")
    return p


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    args = vars(_parser().parse_args(argv))
    try:
        res = run(log=None, **args)
        res.pop("arrays", None)
    except Exception as e:
        import traceback
        res = {"ok": False, "error": "%s: %s" % (type(e).__name__, e), "tb": traceback.format_exc().splitlines()[-4:]}
    slim = {k: v for k, v in res.items() if k in ("ok", "meta", "timing", "global_", "files", "heat_clip_mm", "error", "tb")}
    slim["regions_top"] = res.get("regions", [])[:6]
    print(MARK + json.dumps(slim, separators=(",", ":"), default=str), flush=True)
    if not res.get("ok", True):
        sys.exit(1)


if __name__ == "__main__":
    main()
