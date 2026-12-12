"""Shape scan: read ANY surface form (bumps, hollows, creases) of any part of a mesh, by numbers.

General companion of shape_card.py (torso-specific). Per sample point: principal curvatures k1>=k2 from a weighted least-squares QUADRIC fit
over a Euclidean neighbourhood of radius r at SEVERAL scales (default 5,15,40 mm); Koenderink shape index S=(2/pi)*atan2(k1+k2,k1-k2) in
[-1,1] (cup <-5/8, trough <-3/8, rut <-1/8, saddle, saddle_ridge, ridge, dome >5/8; convex = positive, normals must point OUT) and curvedness
C=sqrt((k1^2+k2^2)/2) (radius equivalent 1/C). The DETAIL layer is the signed height of the point over its own quadric fit at the LARGEST scale
(+ bump, - hollow; a cylinder or sphere gives 0, so limbs are not reported as ridges). Features:
  creases  valley/ridge polylines: elongated connected sets of trough/ridge-like, curved, detail-bearing samples, traced along max curvature
           (length, width, depth mean/max from detail, sharpness radius 1/C, location, region);
  blobs    connected regions of dome/cup (seeded at |S|>=5/8, grown while |S|>=1/2 = both curvatures same sign): centre, radius (area-equivalent),
           height/depth over the SURROUNDING RING (quadric fit of the 2R..3R ring), class dome/cone/cup/pit (peak/median curvedness >=2.5 = cone/pit).
Regions: whole object, vertex group (`group:Name`), bbox (`bbox:x0,y0,z0,x1,y1,z1` world m), or auto body-part map for a T-pose humanoid
(head neck chest breast_L/R back lumbar abdomen pelvis glute_L/R arm_upper/fore/hand_L/R leg_upper/lower/foot_L/R; heights z/H, bands |x|/H,
front = -Y, L = +X). Every feature carries its region and z/H span.
Sampling: meshes over --cap vertices (default 150000) are voxel-thinned to <= cap samples (one vertex per cell, reported); each scale then uses a
pool thinned to cell r/3.5 and K<=40 neighbours; where the sample spacing is coarser than the scale the window grows to >=8 points (reported
as `undersampled_pct`: scale is then not trustworthy). Units: CLI/JSON in mm/cm as named; internal metres.
Commands (CLI after `--`; run via run_in_blender.py; or `import shape_scan as ss; ss.run(cmd="scan", object="Body", ...)`):
  scan  --object X [--region all|breast_L|group:G|bbox:..] [--scales 5,15,40] [--cap N] [--out scan.json] [--map scan.png] [--map-scale 15]
        [--label-map labels.png] [--bodymap auto|on|off] [--front -Y] [--min-depth 1.5mm] [--min-length 2cm] [--top 12]
        writes scan.json (per-region class shares per scale, curvedness percentiles, detail extremes, features by strength) + scan.npz (arrays for diff).
  diff  A B [--out-md d.md] [--out-png d.png] [--clip 5]  A/B = scan .json or an object name; closest-point point-to-plane deviation (mm, + = B outward
        of A), per-region shape-index/curvedness change, NEW/MISSING/CHANGED features. Markdown + deviation-map PNG.
  query --object X|--scan s.json (--feature valley|ridge|crease|cup|pit|dome|cone|blob [--region R] [--min-depth 2mm] [--min-length ..] [--min-radius ..])
        | (--point x,y,z [--scales ..])   -> numbers for a typed question.
v2 (JSON `version`: 2; every v1 key unchanged, new keys only):
  folds    kind="valley" + fold=True + wall_angle_deg: creases whose one wall is steep or OVERHANGING (gluteal fold, inframammary fold, groin).
           A tangent-plane quadric cannot see an overhang, so per-sample directional cues are used: kc (88th pct concave curvature toward the
           neighbours) and T (5th pct of n.n_j normal spread); candidates kc*r>=fold_k (0.9) and T<=fold_t (0.42), traced like creases; depth =
           wall height over the path along the local normal (depth_max_mm). Features whose walls fold back > fold_maxang (140 deg, fingers/ears)
           or deeper than 1.5x max_depth are rejected as thin parts; walls < fold_minang (100 deg: chest wall ~75) or paths < fold_minlen (8 cm:
           forearm crease) are not body folds. Fold pins use the outward direction from the body axis for the view test (under-bust shows in front).
  cone     blob class works for peaked bumps (peak/median curvedness >= 2.5), see tests.
  where    each feature has `index` (= pin number), `hint` (what to fix) and `location`: region, landmark (nearest body landmark; bbox_center
           without a body map), offset_mm, world_center_m, vertex_ids (ORIGINAL mesh vertex indices near the centre, for selecting in Edit Mode).
           JSON also has `landmarks`; meta.seconds_features.
  scan  --pins pins.png [--pins-top 30] [--out-md scan.md]  front/back/side views with numbered pins (all folds first, then strongest); the
        number is the feature index in JSON/markdown. --out-md = numbered markdown: location, vertex ids, fix. query --feature fold.
  map   percentile-clipped (floor p35, ceiling p97 of curvedness; floor reported as map.curvedness_floor_1_per_m), flats light grey.
  speed full female body (~100k verts, cap 150000) about 48 s headless (v1: 154 s).
Test: blender -b --factory-startup -P tests/blender/test_shape_scan.py (exit 0 = pass).
"""
import argparse
import heapq
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

CLASSES = ["cup", "trough", "rut", "saddle", "saddle_ridge", "ridge", "dome"]
EDGES = np.array([-5 / 8, -3 / 8, -1 / 8, 1 / 8, 3 / 8, 5 / 8])
PARTS = ["head", "neck", "chest", "breast_L", "breast_R", "back", "lumbar", "abdomen", "pelvis", "glute_L", "glute_R",
         "arm_upper_L", "arm_upper_R", "arm_fore_L", "arm_fore_R", "hand_L", "hand_R", "leg_upper_L", "leg_upper_R",
         "leg_lower_L", "leg_lower_R", "foot_L", "foot_R", "other"]
DEF = dict(scales="5,15,40", cap=150000, bodymap="auto", front="-Y", min_depth="1.5mm", min_length="2cm", min_height="1mm", max_depth="40mm",
           crease_r=6.0, blob_r=16.0, flat=0.02, top=12, map_scale=None, map_height=640, flip_normals=False, region=None,
           fold_k=0.9, fold_t=0.42, fold_maxang=140, fold_minang=100, fold_minlen="8cm", pins=None, pins_top=30, out_md=None)


# ------------------------------------------------------------------ small helpers
def mm(v):
    return round(float(v) * 1000.0, 2)


def plen(s):
    """'2mm' '1.5cm' '0.003' (metres) or a number -> metres."""
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s).strip().lower()
    for u, f in (("mm", 1e-3), ("cm", 1e-2), ("m", 1.0)):
        if s.endswith(u):
            return float(s[:-len(u)]) * f
    return float(s)


def scales_m(s):
    if isinstance(s, str):
        s = [float(x) for x in s.split(",") if x.strip()]
    return [float(x) / 1000.0 for x in s]


def skey(r):
    return ("%g" % (r * 1000.0))


def opts(kw):
    o = dict(DEF)
    o.update({k: v for k, v in kw.items() if v is not None})
    o["scales"] = scales_m(o["scales"])
    for k in ("min_depth", "min_length", "min_height", "max_depth"):
        o[k] = plen(o[k])
    return o


# ------------------------------------------------------------------ mesh
def mesh_arrays(ob):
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
    return V, F


def vnormals_area(V, F):
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    fn = np.cross(b - a, c - a)
    n = len(V)
    N = np.zeros((n, 3))
    va = np.zeros(n)
    fa = np.linalg.norm(fn, axis=1) * 0.5
    for k in range(3):
        for j in range(3):
            N[:, j] += np.bincount(F[:, k], weights=fn[:, j], minlength=n)
        va += np.bincount(F[:, k], weights=fa / 3.0, minlength=n)
    L = np.linalg.norm(N, axis=1)
    N /= np.maximum(L, 1e-30)[:, None]
    return N, va


def vox_key(P, cell, lo):
    k = np.floor((P - lo) / cell).astype(np.int64)
    d = k.max(0) + 2
    return (k[:, 0] * d[1] + k[:, 1]) * d[2] + k[:, 2]


def voxel_pick(P, cell):
    lo = P.min(0)
    u, first = np.unique(vox_key(P, cell, lo), return_index=True)
    return np.sort(first)


def sample_mesh(V, vA, cap):
    n = len(V)
    if n <= cap:
        return np.arange(n), np.arange(n), 0.0
    cell = math.sqrt(vA.sum() / cap) * 0.9
    lo = V.min(0)
    for _ in range(14):
        key = vox_key(V, cell, lo)
        u, first, inv = np.unique(key, return_index=True, return_inverse=True)
        if len(u) <= cap * 1.1:
            break
        cell *= 1.07
    return first, inv, cell


# ------------------------------------------------------------------ curvature core
def class_of(S):
    return np.digitize(S, EDGES)


def fit_scale(Pc, Nc, spacing, r, Q, QN, kmax=40, min_n=8, chunk=6000):
    """Weighted quadric fit at scale r for query points Q (normals QN) over cloud Pc. Returns dict k1,k2,S,C,D,reff."""
    cell = r / 3.5
    if cell > spacing * 1.2:
        pool = voxel_pick(Pc, cell)
        esp = cell
    else:
        pool = np.arange(len(Pc))
        esp = spacing
    PP = Pc[pool]
    tree = KDTree(len(PP))
    for i, p in enumerate(PP):
        tree.insert(p, i)
    tree.balance()
    K = int(min(len(PP), np.clip(math.ceil(math.pi * r * r / esp ** 2 * 1.1), min_n + 4, kmax)))
    nq = len(Q)
    flat = [(x[1], x[2]) for p in Q for x in tree.find_n(p, K)]
    flat = np.asarray(flat).reshape(nq, K, 2)
    idx = flat[..., 0].astype(np.int64)
    dist = flat[..., 1]
    reff = np.maximum(np.minimum(dist[:, -1], r), dist[:, min(min_n, K) - 1])
    reff = np.maximum(reff, 1e-9)
    PN = Nc[pool]
    out = {k: np.empty(nq) for k in ("k1", "k2", "D", "kc", "T")}
    for c0 in range(0, nq, chunk):
        sl = slice(c0, min(nq, c0 + chunk))
        n = QN[sl]
        a = np.where(np.abs(n[:, :1]) > 0.9, np.array([[0.0, 1.0, 0.0]]), np.array([[1.0, 0.0, 0.0]]))
        t1 = np.cross(n, a)
        t1 /= np.linalg.norm(t1, axis=1)[:, None]
        t2 = np.cross(n, t1)
        rel = PP[idx[sl]] - Q[sl][:, None, :]
        rf = reff[sl][:, None]
        u = np.einsum("ckj,cj->ck", rel, t1) / rf
        v = np.einsum("ckj,cj->ck", rel, t2) / rf
        h = np.einsum("ckj,cj->ck", rel, n)
        d = dist[sl]
        w = np.exp(-2.5 * (d / rf) ** 2) * (d <= rf * 1.0001)
        # fold cues (valid on overhangs where the height-field quadric is not): kc = 88th pct over neighbours of the concave
        # curvature estimate 2*h/d^2 toward that neighbour (+ = neighbour lies ABOVE the tangent plane); T = 5th pct of n.n_j
        # (normal spread across the window; small = walls facing each other)
        ok = (d >= 0.3 * rf) & (d <= rf * 1.0001)
        kap = np.where(ok, 2 * h / np.maximum(d, 1e-9) ** 2, -1e9)
        kap.sort(axis=1)
        out["kc"][sl] = np.maximum(kap[:, max(0, kap.shape[1] - 1 - int(0.12 * kap.shape[1]))], 0)
        dn = np.where(ok, np.einsum("ckj,cj->ck", PN[idx[sl]], n), 2.0)
        dn.sort(axis=1)
        out["T"][sl] = dn[:, min(2, dn.shape[1] - 1)]
        B =np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], axis=-1)
        A = np.einsum("ck,cki,ckj->cij", w, B, B)
        tr = np.trace(A, axis1=1, axis2=2)[:, None, None]
        A = A + np.eye(6)[None] * (1e-7 * tr)
        rhs = np.einsum("ck,cki,ck->ci", w, B, h)
        co = np.linalg.solve(A, rhs[..., None])[..., 0]
        rr = reff[sl]
        p_, q_ = co[:, 1] / rr, co[:, 2] / rr
        ww = np.sqrt(1 + p_ * p_ + q_ * q_)
        L, M, Nn = 2 * co[:, 3] / rr ** 2 / ww, co[:, 4] / rr ** 2 / ww, 2 * co[:, 5] / rr ** 2 / ww
        E, F_, G = 1 + p_ * p_, p_ * q_, 1 + q_ * q_
        det = E * G - F_ * F_
        s11, s12 = (G * L - F_ * M) / det, (G * M - F_ * Nn) / det
        s21, s22 = (-F_ * L + E * M) / det, (-F_ * M + E * Nn) / det
        tr2 = (s11 + s22) / 2
        dis = np.sqrt(np.maximum(tr2 ** 2 - (s11 * s22 - s12 * s21), 0))
        e1, e2 = tr2 + dis, tr2 - dis
        out["k1"][sl] = -e2
        out["k2"][sl] = -e1
        out["D"][sl] = -co[:, 0]
    k1, k2 = out["k1"], out["k2"]
    out["S"] = (2 / math.pi) * np.arctan2(k1 + k2, k1 - k2)
    out["C"] = np.sqrt((k1 ** 2 + k2 ** 2) / 2)
    out["reff"] = reff
    return out


# ------------------------------------------------------------------ graph
class Graph:
    def __init__(self, P, k=8):
        n = len(P)
        tree = KDTree(n)
        for i, p in enumerate(P):
            tree.insert(p, i)
        tree.balance()
        self.tree = tree
        kk = min(k + 1, n)
        fl = np.asarray([(x[1], x[2]) for p in P for x in tree.find_n(p, kk)]).reshape(n, kk, 2)
        src = np.repeat(np.arange(n), kk - 1)
        dst = fl[:, 1:, 0].astype(np.int64).ravel()
        key = np.unique(np.concatenate([src * n + dst, dst * n + src]))
        self.src, self.dst = key // n, key % n
        self.n = n
        self.w = np.linalg.norm(P[self.src] - P[self.dst], axis=1)
        self.ip = np.concatenate([[0], np.cumsum(np.bincount(self.src, minlength=n))])
        self._l = None

    def lists(self):
        if self._l is None:
            self._l = (self.ip.tolist(), self.dst.tolist(), self.w.tolist())
        return self._l


def components(G, mask):
    keep = mask[G.src] & mask[G.dst]
    s, d = G.src[keep], G.dst[keep]
    lab = np.arange(G.n)
    if len(s) == 0:
        return lab
    us, starts = np.unique(s, return_index=True)
    while True:
        mn = np.minimum.reduceat(lab[d], starts)
        new = lab.copy()
        new[us] = np.minimum(lab[us], mn)
        new = new[new]
        new = new[new]
        if np.array_equal(new, lab):
            break
        lab = new
    return lab


def comp_groups(lab, mask, min_size):
    idx = np.where(mask)[0]
    l = lab[idx]
    order = np.argsort(l, kind="stable")
    ls = l[order]
    u, st, cnt = np.unique(ls, return_index=True, return_counts=True)
    groups = [(idx[order[s:s + c]]) for s, c in zip(st, cnt) if c >= min_size]
    groups.sort(key=lambda g: -len(g))
    return groups


def _dijk(G, start, ns, kn):
    ip, ix, wl = G.lists()
    dist = {start: 0.0}
    prev = {start: -1}
    h = [(0.0, start)]
    while h:
        d, u = heapq.heappop(h)
        if d > dist[u]:
            continue
        for e in range(ip[u], ip[u + 1]):
            v = ix[e]
            if v in ns:
                nd = d + wl[e] * (1.15 - kn[v])
                if nd < dist.get(v, 1e18):
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(h, (nd, v))
    return dist, prev


# ------------------------------------------------------------------ body map
def label_bodymap(P, bb0, bb1, front="-Y"):
    H = bb1[2] - bb0[2]
    f = (P[:, 2] - bb0[2]) / H
    sx = (P[:, 0] - (bb0[0] + bb1[0]) / 2) / H
    ax = np.abs(sx)
    left = sx >= 0
    tm = (ax < 0.11) & (f > 0.47) & (f < 0.8)
    ys = P[tm, 1] if tm.sum() > 20 else P[:, 1]
    ymid = (np.percentile(ys, 2) + np.percentile(ys, 98)) / 2
    fy = (ymid - P[:, 1]) / H * (1 if front == "-Y" else -1)
    ix = {n: i for i, n in enumerate(PARTS)}
    lab = np.full(len(P), ix["other"], np.int16)

    def put(c, base, lr=False):
        if lr:
            lab[c & left] = ix[base + "_L"]
            lab[c & ~left] = ix[base + "_R"]
        else:
            lab[c] = ix[base]

    t = ax <= 0.11
    put(t & (f > 0.47) & (f <= 0.555) & (fy >= 0), "pelvis")
    put(t & (f > 0.555) & (f <= 0.665) & (fy >= 0), "abdomen")
    put(t & (f > 0.665) & (f <= 0.815) & (fy >= 0), "chest")
    put(t & (f > 0.665) & (f < 0.79) & (fy >= 0) & (ax > 0.02), "breast", True)
    put(t & (f > 0.50) & (f <= 0.60) & (fy < 0), "lumbar")
    put(t & (f > 0.60) & (f <= 0.815) & (fy < 0), "back")
    put(f <= 0.47, "leg_upper", True)
    put((f <= 0.27), "leg_lower", True)
    put((f <= 0.06), "foot", True)
    put((ax <= 0.115) & (f > 0.41) & (f <= 0.50) & (fy < 0), "glute", True)
    arm = (ax > 0.11) & (f > 0.6) & (f < 0.9)
    put(arm, "arm_upper", True)
    put(arm & (ax > 0.27), "arm_fore", True)
    put(arm & (ax > 0.40), "hand", True)
    put((f > 0.815) & (ax < 0.065), "neck")
    put(f > 0.865, "head")
    return lab


# ------------------------------------------------------------------ build scan
class Scan:
    pass


def build_scan(ob, o):
    t0 = time.time()
    V, F = mesh_arrays(ob)
    N, vA = vnormals_area(V, F)
    if o["flip_normals"]:
        N = -N
    first, inv, cell = sample_mesh(V, vA, o["cap"])
    P, Nn = V[first], N[first]
    area = np.bincount(inv, weights=vA, minlength=len(first)) if cell > 0 else vA.copy()
    n = len(P)
    spacing = math.sqrt(vA.sum() / n)
    s = Scan()
    s.P, s.N, s.area, s.spacing, s.inv, s.V0 = P, Nn, area, spacing, inv, None
    s.bb0, s.bb1 = V.min(0), V.max(0)
    s.H = float(s.bb1[2] - s.bb0[2])
    bm = o["bodymap"]
    if bm == "auto":
        bm = "on" if (s.H > 0.8 and s.H >= 1.3 * (s.bb1[1] - s.bb0[1])) else "off"
    s.bodymap = bm
    s.lab = label_bodymap(P, s.bb0, s.bb1, o["front"]) if bm == "on" else np.zeros(n, np.int16)
    s.names = PARTS if bm == "on" else ["all"]
    s.G = Graph(P)
    s.sc = {}
    s.scales = o["scales"]
    s.t_curv = {}
    for r in s.scales:
        t1 = time.time()
        s.sc[r] = fit_scale(P, Nn, spacing, r, P, Nn)
        s.t_curv[skey(r)] = round(time.time() - t1, 2)
    s.big = max(s.scales)
    s.D = s.sc[s.big]["D"]
    s.meta = dict(object=ob.name, n_vertices=int(len(V)), n_tris=int(len(F)), n_samples=int(n),
                  sampling=("all vertices" if cell == 0 else "voxel-thinned, one vertex per cell"), cap=int(o["cap"]),
                  cell_mm=mm(cell), spacing_mm=mm(spacing), scales_mm=[float(skey(r)) for r in s.scales], bodymap=bm,
                  H_m=round(s.H, 4), z0_m=round(float(s.bb0[2]), 4), front=o["front"], detail_scale_mm=float(skey(s.big)),
                  undersampled_pct={skey(r): round(100 * float((s.sc[r]["reff"] > 1.3 * r).mean()), 1) for r in s.scales},
                  seconds_curvature=s.t_curv)
    s.vid, s._coarse = first, {}
    t1 = time.time()
    s.landmarks = body_landmarks(s) if bm == "on" else {}
    s.feats = find_features(s, o)
    s.meta["seconds_features"] = round(time.time() - t1, 2)
    s.meta["seconds_total"] = round(time.time() - t0, 2)
    return s


# ------------------------------------------------------------------ features
def zh(s, z):
    return round(float((z - s.bb0[2]) / s.H), 3)


def region_of(s, nodes):
    b = np.bincount(s.lab[nodes], minlength=len(s.names))
    return s.names[int(b.argmax())]


def side_words(s, nodes, c, region):
    if region not in s.names:
        return ""
    m = s.lab == s.names.index(region)
    if m.sum() < 10:
        return ""
    ws = []
    P = s.P[m]
    xc = (s.bb0[0] + s.bb1[0]) / 2
    if region.endswith("_L") or region.endswith("_R"):
        ax = np.abs(P[:, 0] - xc)
        fr = (abs(c[0] - xc) - ax.min()) / max(ax.max() - ax.min(), 1e-9)
        ws.append("medial" if fr < 0.34 else "lateral" if fr > 0.66 else "")
    fr = (c[2] - P[:, 2].min()) / max(np.ptp(P[:, 2]), 1e-9)
    ws.append("lower" if fr < 0.34 else "upper" if fr > 0.66 else "")
    fr = (c[1] - P[:, 1].min()) / max(np.ptp(P[:, 1]), 1e-9)
    fr_front = fr if s.meta["front"] == "+Y" else 1 - fr
    ws.append("front" if fr_front > 0.66 else "back" if fr_front < 0.34 else "")
    return " ".join(w for w in ws if w)


def find_features(s, o):
    out = []
    for r in s.scales:
        for kind in ("valley", "ridge", "fold"):
            out += find_creases(s, r, kind, o)
        for kind in ("dome", "cup"):
            out += find_blobs(s, r, kind, o)
    out = dedupe(out, s)
    for i, f in enumerate(out):
        f["index"] = i
        f["location"] = locate(s, f)
        f["hint"] = hint_for(f)
    return out


def hint_for(f):
    """Short 'how to fix' text per feature (what the artist can do about it, or confirm it is intended)."""
    if f["type"] == "crease":
        if f.get("fold"):
            return ("fold: walls meet at %.0f deg, wall height %.1f mm. Intended (inframammary/gluteal/groin/armpit)? keep and check the loop runs along the fold; "
                    "unintended pinch -> sculpt Smooth/Relax along the path, or Inflate the walls apart" % (f.get("wall_angle_deg", 0), f["depth_mean_mm"]))
        if f["kind"] == "valley":
            return "valley %.1f mm deep: if unwanted, sculpt Fill/Inflate along the points or Smooth; if wanted, check sharpness radius vs. the pose" % f["depth_max_mm"]
        return "ridge %.1f mm high: if unwanted, sculpt Flatten/Smooth along the points; a ridge on a limb usually means a seam/loop pinch" % f["depth_max_mm"]
    if f["height_mm"] > 0:
        return "%s %.1f mm high: if unwanted, sculpt Flatten/Smooth inside the ring; else check against the reference" % (f["cls"], f["height_mm"])
    return "%s %.1f mm deep: if unwanted, sculpt Fill/Inflate inside the ring; else check against the reference" % (f["cls"], abs(f["height_mm"]))


# ------------------------------------------------------------------ landmarks + location
def body_landmarks(s):
    """Named body landmarks (world m) derived from the body-part labels; {} when the bodymap is off."""
    if s.bodymap != "on":
        return {}
    P, lab = s.P, s.lab
    ix = {n: i for i, n in enumerate(PARTS)}
    H = s.H
    xc = (s.bb0[0] + s.bb1[0]) / 2
    f = (P[:, 2] - s.bb0[2]) / H
    ax = np.abs(P[:, 0] - xc) / H
    fy = (-P[:, 1] if s.meta["front"] == "-Y" else P[:, 1])
    z = P[:, 2]
    L = {}

    def reg(n):
        return lab == ix[n]

    def top(name, m, pick):
        if m.sum() >= 5:
            i = np.where(m)[0]
            L[name] = P[i[int(np.argmax(pick[i]))]]

    def cen(name, m):
        if m.sum() >= 5:
            L[name] = P[m].mean(0)

    top("head_top", np.ones(len(P), bool), z)
    cen("head_center", reg("head"))
    top("nose_tip", reg("head"), fy)
    cen("neck_mid", reg("neck"))
    top("sternal_notch", reg("neck") & (ax < 0.02) & (fy > np.median(fy[reg("neck")]) if reg("neck").any() else False), -z)
    top("c7", reg("neck") & (ax < 0.02) & (fy < np.median(fy[reg("neck")]) if reg("neck").any() else False), -z)
    top("navel", reg("abdomen") & (ax < 0.012), fy)
    top("pubis", reg("pelvis") & (ax < 0.015), -z)
    top("sacrum", reg("lumbar") & (ax < 0.012), -fy)
    top("crotch", (reg("leg_upper_L") | reg("leg_upper_R")) & (ax < 0.03), z)
    for sd in ("L", "R"):
        arm = reg("arm_upper_" + sd) | reg("arm_fore_" + sd) | reg("hand_" + sd)
        top("shoulder_" + sd, reg("arm_upper_" + sd), z)
        cen("elbow_" + sd, arm & (np.abs(ax - 0.27) < 0.012))
        cen("wrist_" + sd, arm & (np.abs(ax - 0.40) < 0.012))
        top("hand_tip_" + sd, reg("hand_" + sd), ax)
        top("nipple_" + sd, reg("breast_" + sd), fy)
        top("breast_bottom_" + sd, reg("breast_" + sd) & (fy > np.median(fy[reg("breast_" + sd)]) if reg("breast_" + sd).any() else False), -z)
        top("glute_apex_" + sd, reg("glute_" + sd), -fy)
        leg = reg("leg_upper_" + sd) | reg("leg_lower_" + sd) | reg("foot_" + sd)
        top("knee_" + sd, leg & (np.abs(f - 0.27) < 0.012), fy)
        cen("ankle_" + sd, leg & (np.abs(f - 0.06) < 0.01))
        top("heel_" + sd, reg("foot_" + sd), -fy)
        top("toe_" + sd, reg("foot_" + sd), fy)
    return {k: [round(float(x), 4) for x in v] for k, v in L.items()}


def locate(s, f):
    """Location block of a feature: region, nearest landmark + offset (mm, world axes), words, world centre, representative vertex ids."""
    c = np.array(f["center"])
    lm = getattr(s, "landmarks", None) or {}
    if not lm:
        lm = {"bbox_center": [float(x) for x in (s.bb0 + s.bb1) / 2]}
    names = list(lm)
    A = np.array([lm[n] for n in names])
    i = int(np.argmin(np.linalg.norm(A - c, axis=1)))
    d = (c - A[i]) * 1000.0
    fr = -1.0 if s.meta.get("front", "-Y") == "-Y" else 1.0      # world dy sign of "toward front"
    words = "%.1f cm %s, %.1f cm %s, %.1f cm %s" % (abs(d[2]) / 10, "above" if d[2] > 0 else "below", abs(d[0]) / 10, "toward L(+X)" if d[0] > 0 else "toward R(-X)",
                                                     abs(d[1]) / 10, "front" if d[1] * fr > 0 else "back")
    return dict(region=f["region"], where=f.get("where", ""), landmark=names[i], offset_mm=[round(float(x), 1) for x in d], distance_mm=round(float(np.linalg.norm(d)), 1),
                offset_words=words, world_center_m=[round(float(x), 4) for x in c], vertex_ids=f.get("vertex_ids", []))


def ids_of(s, nodes, k=6, centre=None):
    """Original-mesh vertex indices of k samples spread over `nodes` (sample ids); first = closest to `centre` when given."""
    vid = getattr(s, "vid", None)
    nodes = np.asarray(nodes)
    if vid is None or len(nodes) == 0:
        return []
    if centre is not None:
        o = np.argsort(np.linalg.norm(s.P[nodes] - centre, axis=1))
        o = o[:max(1, (len(o) + 3) // 4)]  # inner quarter: elongated blobs must not report far-away tips
        pick = [nodes[o[0]]] + [nodes[o[j]] for j in np.linspace(0, len(o) - 1, k)[1:].astype(int)]
    else:
        pick = nodes[np.linspace(0, len(nodes) - 1, min(k, len(nodes))).astype(int)]
    return [int(vid[j]) for j in dict.fromkeys(int(p) for p in pick)]


def find_creases(s, r, kind, o):
    S = s.sc[r]
    D = s.D
    fold = kind == "fold"
    if fold:
        if "kc" not in S:
            return []
        kc = S["kc"]
    else:
        kc = -S["k2"] if kind == "valley" else S["k1"]
    cthr = 1.0 / (o["crease_r"] * r)
    flat = S["C"] * r < o["flat"]
    if fold:
        cand = (kc * r >= o["fold_k"]) & (S["T"] <= o["fold_t"])
    elif kind == "valley":
        cand = (S["S"] <= -0.15) & (S["C"] >= cthr) & (D <= -0.3 * o["min_depth"]) & (kc > 0) & ~flat
    else:
        cand = (S["S"] >= 0.15) & (S["C"] >= cthr) & (D >= 0.3 * o["min_depth"]) & (kc > 0) & ~flat
    if cand.sum() < 6:
        return []
    lab = components(s.G, cand)
    res = []
    for nodes in comp_groups(lab, cand, 6)[:150]:
        ns = set(nodes.tolist())
        kmax = kc[nodes].max()
        kn = dict(zip(nodes.tolist(), (kc[nodes] / kmax).tolist()))
        d0, _ = _dijk(s.G, int(nodes[np.argmax(kc[nodes])]), ns, kn)
        a = max(d0, key=d0.get)
        d1, prev = _dijk(s.G, a, ns, kn)
        b = max(d1, key=d1.get)
        path = []
        u = b
        while u != -1:
            path.append(u)
            u = prev[u]
        pts = s.P[path]
        if len(pts) >= 5:
            k = 5
            ker = np.ones(k) / k
            sm = np.stack([np.convolve(np.pad(pts[:, j], k // 2, mode="edge"), ker, mode="valid") for j in range(3)], 1)
            sm[0], sm[-1] = pts[0], pts[-1]
        else:
            sm = pts
        length = float(np.linalg.norm(np.diff(sm, axis=0), axis=1).sum())
        ar = float(s.area[nodes].sum())
        width = ar / max(length, 1e-9)
        if length < o["min_length"] or length < 2.5 * width:
            continue
        sgn = -1 if kind != "ridge" else 1
        ang = None
        if fold:
            dep, ang = fold_depth(s, sm, float(np.clip(1.6 * r, 0.018, 0.035)))
        else:
            lat = max(2.5 * width, 3.0 * r)
            dep = cross_depth(s, sm, lat, sgn)
        if dep is None or len(dep) == 0:
            continue
        dmax = float(dep.max())
        if dmax < o["min_depth"] or float(dep.mean()) > o["max_depth"] or dmax > 1.5 * o["max_depth"]:   # implausible = thin part / open edge
            continue
        cpk = float(kc[nodes].max() if fold else S["C"][nodes].max())
        c = s.P[nodes].mean(0)
        region = region_of(s, nodes)
        sel = np.linspace(0, len(sm) - 1, min(16, len(sm))).astype(int)
        # path vertices: nodes nearest the smoothed path points (original mesh ids)
        pv = ids_of(s, [int(s.G.tree.find(tuple(p))[1]) for p in sm[sel]], 8)
        feat = dict(type="crease", kind="valley" if fold else kind, scale_mm=float(skey(r)), length_mm=mm(length), width_mm=mm(width),
                    depth_mean_mm=mm(max(dep.mean(), 0)), depth_max_mm=mm(dmax), sharpness_radius_mm=mm(1 / max(cpk, 1e-9)),
                    center=[round(float(x), 4) for x in c], zH=[zh(s, s.P[nodes, 2].min()), zh(s, s.P[nodes, 2].max())],
                    region=region, where=side_words(s, nodes, c, region), points=[[round(float(x), 4) for x in p] for p in sm[sel]],
                    vertex_ids=pv, strength=length * max(dep.mean(), 0))
        if fold:
            wa = round(math.degrees(math.acos(float(np.clip(np.min(ang), -1, 1)))), 1)
            if wa > o["fold_maxang"]:      # opposite-facing walls = a thin part (finger, ear, lip), not a body fold
                continue
            if wa < o["fold_minang"] or length < plen(o["fold_minlen"]):   # chest wall ~75 deg / short forearm crease: not a body fold
                continue
            feat["fold"] = True
            feat["wall_angle_deg"] = wa
        res.append(feat)
    return res


def fold_depth(s, path, W):
    """Wall height of a fold along its path: 90th percentile of the height of the points within W of a path point above the
    path point along the local (bisector) normal; also the normal spread (5th pct of n.n_c). Works on overhangs."""
    out, ang = [], []
    step = max(1, len(path) // 14)
    for i in range(0, len(path), step):
        c = path[i]
        n = s.N[s.G.tree.find(tuple(c))[1]]
        ids = np.array([x[1] for x in s.G.tree.find_range(tuple(c), W)], dtype=np.int64)
        if len(ids) < 8:
            continue
        out.append(max(float(np.percentile((s.P[ids] - c) @ n, 90)), 0.0))
        ang.append(float(np.percentile(s.N[ids] @ n, 5)))
    return np.array(out), ang


def coarse(s, cell):
    """Cached KDTree over a voxel-thinned subset of the samples (ids = sample indices); full tree when cell is fine."""
    if cell <= 1.2 * s.spacing:
        return s.G.tree, np.arange(len(s.P))
    key = round(cell, 4)
    if key not in s._coarse:
        ids = voxel_pick(s.P, cell)
        t = KDTree(len(ids))
        for i, j in enumerate(ids):
            t.insert(tuple(s.P[j]), i)
        t.balance()
        s._coarse[key] = (t, np.asarray(ids, dtype=np.int64))
    return s._coarse[key]


def cross_depth(s, path, lat, sgn):
    """Depth of a crease along its path: reference quadric fitted to samples at lateral distance >= lat from the path
    (so the crease itself and its own length do not bias the reference); depth = sgn*(fit(point) - height), + = deeper/higher."""
    pp = path[np.linspace(0, len(path) - 1, min(60, len(path))).astype(int)]
    tree, cid = coarse(s, lat / 6.0)
    out = []
    step = max(1, len(path) // 14)
    for i in range(0, len(path), step):
        c = path[i]
        near = tree.find_range(tuple(c), 2.4 * lat)
        ids = np.array([cid[x[1]] for x in near if x[2] >= 0.5 * lat], dtype=np.int64)
        if len(ids) < 8:
            continue
        dp = np.linalg.norm(s.P[ids][:, None] - pp[None], axis=2).min(1)
        ids = ids[dp >= lat]
        if len(ids) < 8:
            continue
        n = s.N[s.G.tree.find(tuple(c))[1]]
        a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
        t1 = np.cross(n, a)
        t1 /= np.linalg.norm(t1)
        t2 = np.cross(n, t1)
        rel = s.P[ids] - c
        u, v, h = rel @ t1 / lat, rel @ t2 / lat, rel @ n
        B = np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], 1) if len(ids) >= 18 else np.stack([np.ones_like(u), u, v], 1)
        co = np.linalg.lstsq(B, h, rcond=None)[0]
        out.append(sgn * -co[0] if sgn > 0 else co[0] * 1.0)
    # valley (sgn -1): fit(0) - 0 = co[0] > 0 means point sits below the reference -> depth = co[0]; ridge: point above -> -co[0]
    return np.array([max(x, 0.0) for x in out])


def find_blobs(s, r, kind, o):
    S = s.sc[r]
    Sx, C = S["S"], S["C"]
    cthr = 1.0 / (o["blob_r"] * r)
    flat = C * r < o["flat"]
    if kind == "dome":
        cand, seed = (Sx >= 0.5) & (C >= cthr) & ~flat, Sx >= 0.625
    else:
        cand, seed = (Sx <= -0.5) & (C >= cthr) & ~flat, Sx <= -0.625
    if cand.sum() < 4:
        return []
    lab = components(s.G, cand)
    res = []
    groups = comp_groups(lab, cand, 4)
    groups.sort(key=lambda g: -float(s.area[g].sum() * C[g].max()))
    for nodes in groups[:250]:
        if seed[nodes].sum() < 2:
            continue
        ar = float(s.area[nodes].sum())
        R = math.sqrt(ar / math.pi)
        if R < 1.2 * s.spacing or R > 6 * r:
            continue
        w = s.area[nodes]
        cen = (s.P[nodes] * w[:, None]).sum(0) / w.sum()
        nrm = s.N[nodes].mean(0)
        nrm /= max(np.linalg.norm(nrm), 1e-9)
        h = ring_height(s, cen, nrm, R, nodes, kind)
        if h is None or abs(h) < o["min_height"] or abs(h) > o["max_depth"]:
            continue
        if (kind == "dome") != (h > 0):   # class sign must agree with the measured height
            continue
        cpk = float(C[nodes].max())
        peak = cpk / max(float(np.median(C[nodes])), 1e-9)
        cls = ("cone" if peak >= 2.5 else "dome") if kind == "dome" else ("pit" if peak >= 2.5 else "cup")
        region = region_of(s, nodes)
        res.append(dict(type="blob", cls=cls, scale_mm=float(skey(r)), radius_mm=mm(R), height_mm=mm(h), peak_curvedness=round(cpk, 1),
                        peak_radius_mm=mm(1 / cpk), peakedness=round(peak, 2), center=[round(float(x), 4) for x in cen],
                        zH=[zh(s, s.P[nodes, 2].min()), zh(s, s.P[nodes, 2].max())], region=region,
                        where=side_words(s, nodes, cen, region), vertex_ids=ids_of(s, nodes, 6, cen), strength=abs(h) * R))
    return res


def ring_height(s, cen, nrm, R, nodes, kind):
    ids = []
    for lo, hi in ((3.0, 4.5), (2.2, 3.4), (1.6, 3.8), (1.4, 5.0)):
        near = s.G.tree.find_range(tuple(cen), hi * R)
        ids = np.array([x[1] for x in near if x[2] >= lo * R], dtype=np.int64)
        if len(ids) >= 14:
            break
    if len(ids) < 8:
        return None
    a = np.array([1.0, 0, 0]) if abs(nrm[0]) < 0.9 else np.array([0, 1.0, 0])
    t1 = np.cross(nrm, a)
    t1 /= np.linalg.norm(t1)
    t2 = np.cross(nrm, t1)

    def loc(ix):
        rel = s.P[ix] - cen
        return rel @ t1 / R, rel @ t2 / R, rel @ nrm

    u, v, h = loc(ids)
    B = np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], 1) if len(ids) >= 14 else np.stack([np.ones_like(u), u, v], 1)
    co = np.linalg.lstsq(B, h, rcond=None)[0]
    um, vm, hm = loc(nodes)
    Bm = np.stack([np.ones_like(um), um, vm, um * um, um * vm, vm * vm], 1)[:, :len(co)]
    ex = hm - Bm @ co
    return float(np.percentile(ex, 98)) if kind == "dome" else float(np.percentile(ex, 2))


def dedupe(feats, s):
    feats.sort(key=lambda f: -f["strength"])
    kept = []
    for f in feats:
        dup = False
        for g in kept:
            if f["type"] != g["type"]:
                continue
            if f["type"] == "blob":
                if (f["height_mm"] > 0) != (g["height_mm"] > 0):
                    continue
                d = np.linalg.norm(np.array(f["center"]) - np.array(g["center"])) * 1000
                ratio = max(f["radius_mm"], g["radius_mm"]) / max(min(f["radius_mm"], g["radius_mm"]), 1e-6)
                if d < 0.6 * max(f["radius_mm"], g["radius_mm"]) and ratio < 1.8:
                    dup = True
                    # prefer the finest scale that still sees (>=85 pct of) the depth: coarse windows blur radius and depth
                    if f["scale_mm"] < g["scale_mm"] and abs(f["height_mm"]) >= 0.85 * abs(g["height_mm"]):
                        kept[kept.index(g)] = f
                    break
            else:
                if f["kind"] != g["kind"]:
                    continue
                A, B = np.array(f["points"]), np.array(g["points"])
                dm = np.linalg.norm(A[:, None] - B[None], axis=2).min(1)
                tol = 0.5 * max(f["scale_mm"], g["scale_mm"]) / 1000.0 + 0.004
                if (dm < tol).mean() >= 0.5:
                    dup = True
                    if f.get("fold") and not g.get("fold"):    # the fold cue confirms the quadric valley: keep one feature, tagged
                        g["fold"] = True
                        g["wall_angle_deg"] = f["wall_angle_deg"]
                        g["depth_max_mm"] = max(g["depth_max_mm"], f["depth_max_mm"])
                    break
        if not dup:
            kept.append(f)
    return kept


# ------------------------------------------------------------------ regions
def parse_regions(s, specs, ob=None):
    """name -> bool mask over samples."""
    P = s.P
    out = {}
    if not specs:
        out["all"] = np.ones(len(P), bool)
        if s.bodymap == "on":
            for i, nme in enumerate(PARTS):
                m = s.lab == i
                if m.sum() > 0:
                    out[nme] = m
        return out
    if isinstance(specs, str):
        specs = [specs] if specs.startswith("bbox:") else [x for x in specs.replace(";", ",").split(",") if x]
    for sp in specs:
        if sp == "all":
            out["all"] = np.ones(len(P), bool)
        elif sp.startswith("bbox:"):
            b = [float(x) for x in sp[5:].split(",")]
            out[sp] = np.all((P >= b[:3]) & (P <= b[3:]), axis=1)
        elif sp.startswith("group:") and ob is not None and s.inv is not None:
            gi = ob.vertex_groups[sp[6:]].index
            vm = np.zeros(len(ob.data.vertices), bool)
            for v in ob.data.vertices:
                if any(g.group == gi and g.weight > 0.5 for g in v.groups):
                    vm[v.index] = True
            m = np.zeros(len(P), bool)
            m[s.inv[vm]] = True
            out[sp] = m
        elif sp in PARTS and s.bodymap == "on":
            out[sp] = s.lab == PARTS.index(sp)
        else:
            raise ValueError("unknown region " + sp)
    return out


def region_stats(s, regs, top):
    res = {}
    for name, m in regs.items():
        if m.sum() == 0:
            continue
        w = s.area[m]
        tot = float(w.sum())
        e = dict(n_samples=int(m.sum()), area_cm2=round(tot * 1e4, 1), scales={})
        for r in s.scales:
            S = s.sc[r]
            cls = class_of(S["S"][m])
            fl = S["C"][m] * r < 0.02
            cls = np.where(fl, 7, cls)
            sh = {nme: round(100 * float(w[cls == i].sum()) / tot, 1) for i, nme in enumerate(CLASSES)}
            sh["flat"] = round(100 * float(w[cls == 7].sum()) / tot, 1)
            Cm = S["C"][m]
            pc = np.percentile(Cm, [5, 25, 50, 75, 95, 99])
            e["scales"][skey(r)] = dict(class_share_pct=sh, curvedness_pctl={k: round(float(v), 2) for k, v in zip(("p5", "p25", "p50", "p75", "p95", "p99"), pc)},
                                        radius_p50_mm=mm(1 / max(pc[2], 1e-9)))
        D = s.D[m]
        ii = np.where(m)[0]
        lo, hi = ii[D.argmin()], ii[D.argmax()]
        e["detail_mm"] = dict(scale_mm=float(skey(s.big)), min=mm(D.min()), min_at=[round(float(x), 4) for x in s.P[lo]], min_zH=zh(s, s.P[lo, 2]),
                              max=mm(D.max()), max_at=[round(float(x), 4) for x in s.P[hi]], max_zH=zh(s, s.P[hi, 2]))
        fl_ = [f for f in s.feats if m[nearest_sample(s, f["center"])]]
        e["creases"] = [strip(f) for f in fl_ if f["type"] == "crease"][:top]
        e["blobs"] = [strip(f) for f in fl_ if f["type"] == "blob"][:top]
        res[name] = e
    return res


def strip(f):
    return {k: v for k, v in f.items() if k != "strength"}


def nearest_sample(s, c):
    return s.G.tree.find(tuple(c))[1]


# ------------------------------------------------------------------ rendering
STOPS = np.array([-1, -0.5, 0, 0.5, 1.0])
RGB = np.array([[0.05, 0.2, 1.0], [0.0, 0.8, 1.0], [0.1, 0.8, 0.2], [1.0, 0.85, 0.0], [1.0, 0.1, 0.05]])


def shape_colors(S, C, r, cref, clo=0.0):
    """Shape-index hue, percentile-clipped: clo..cref curvedness maps 0..1; flat areas stay light grey so a full body is readable."""
    col = np.stack([np.interp(S, STOPS, RGB[:, j]) for j in range(3)], 1)
    m = np.clip((C - clo) / max(cref - clo, 1e-9), 0, 1)[:, None] ** 0.7
    return (1 - m) * 0.86 + m * col * 0.95


def dev_colors(d, clip):
    t = np.clip(d / clip, -1, 1)[:, None]
    neg, pos, mid = np.array([0.1, 0.25, 1.0]), np.array([1.0, 0.15, 0.1]), np.array([0.92, 0.92, 0.92])
    return np.where(t < 0, mid + (-t) * (neg - mid), mid + t * (pos - mid))


VIEWS = {"front": 0.0, "side": 90.0, "back": 180.0, "3/4": 35.0}


def proj(P, ang):
    a = math.radians(ang)
    rr, cc = np.array([math.cos(a), math.sin(a), 0.0]), np.array([math.sin(a), -math.cos(a), 0.0])
    return P @ rr, P[:, 2], P @ cc, cc


DIGITS = {"0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001111001111", "4": "101101111001001",
          "5": "111100111001111", "6": "111100111101111", "7": "111001001001001", "8": "111101111101111", "9": "111101111001111"}


def draw_pin(img, x, y, num, color, rad=11):
    """Numbered disc: white fill, coloured ring, black 3x5 digits (scale 2) - no font dependency."""
    h, w, _ = img.shape
    yy, xx = np.ogrid[max(0, y - rad):min(h, y + rad + 1), max(0, x - rad):min(w, x + rad + 1)]
    d2 = (xx - x) ** 2 + (yy - y) ** 2
    blk = img[max(0, y - rad):min(h, y + rad + 1), max(0, x - rad):min(w, x + rad + 1)]
    blk[d2 <= rad * rad] = color
    blk[d2 <= (rad - 3) ** 2] = 1.0
    txt = str(num)
    tw = len(txt) * 8 - 2
    x0, y0 = x - tw // 2, y - 5
    for k, ch in enumerate(txt):
        bits = DIGITS[ch]
        for i in range(15):
            if bits[i] == "1":
                px, py = x0 + k * 8 + (i % 3) * 2, y0 + (i // 3) * 2
                if 0 <= px < w - 1 and 0 <= py < h - 1:
                    img[py:py + 2, px:px + 2] = 0.0


def render_sheet(P, N, col, spacing, mask, hpx=400, marks=None, views=None, pins=None):
    panels = []
    pts = P[mask] if mask is not None and mask.any() else P
    vv = pts[:, 2]
    pad = 0.04 * np.ptp(vv)
    v0, v1 = vv.min() - pad, vv.max() + pad
    mpp = (v1 - v0) / hpx
    k = int(np.clip(math.ceil(0.75 * spacing / mpp), 0, 3))
    for vname, ang in ((n, VIEWS[n]) for n in (views or VIEWS)):
        u, v, d, c = proj(P, ang)
        us = proj(pts, ang)[0]
        u0, u1 = us.min() - pad, us.max() + pad
        wpx = int((u1 - u0) / mpp) + 1
        img = np.full((hpx, wpx, 3), 0.94)
        face = N @ c
        ix = ((u - u0) / mpp).astype(int)
        iy = ((v1 - v) / mpp).astype(int)
        shade = (0.6 + 0.4 * np.clip(face, 0, 1))[:, None]
        cc = np.clip(col * shade, 0, 1)
        offs = [(dx, dy) for dx in range(-k, k + 1) for dy in range(-k, k + 1)]
        sel = np.where(face > -0.1)[0]
        X = np.concatenate([ix[sel] + dx for dx, dy in offs])
        Y = np.concatenate([iy[sel] + dy for dx, dy in offs])
        Dp = np.concatenate([d[sel]] * len(offs))
        CC = np.concatenate([cc[sel]] * len(offs))
        o2 = np.argsort(-Dp, kind="stable")  # far first, near painted last
        X, Y, CC = X[o2], Y[o2], CC[o2]
        g = (X >= 0) & (X < wpx) & (Y >= 0) & (Y < hpx)
        img[Y[g], X[g]] = CC[g]
        for m in marks or []:
            pp = np.array(m["pts"])
            if len(pp) == 0:
                continue
            uu, vv_, dd, _ = proj(pp, ang)
            facing = (np.array(m["nrm"]) @ c) > 0.15
            xx = ((uu - u0) / mpp).astype(int)
            yy = ((v1 - vv_) / mpp).astype(int)
            for xi, yi, fc in zip(xx, yy, facing):
                if fc and 1 <= xi < wpx - 1 and 1 <= yi < hpx - 1:
                    img[yi - 1:yi + 2, xi - 1:xi + 2] = m["color"]
        for pn in pins or []:
            pu, pv, _, _ = proj(np.array([pn["pt"]]), ang)
            xi, yi = int((pu[0] - u0) / mpp), int((v1 - pv[0]) / mpp)
            if float(np.array(pn["nrm"]) @ c) > pn.get("vis", 0.15) and 12 <= xi < wpx - 12 and 12 <= yi < hpx - 12:
                draw_pin(img, xi, yi, pn["num"], pn["color"])
        panels.append(img)
        panels.append(np.full((hpx, 6, 3), 0.5))
    return np.concatenate(panels[:-1], axis=1)


def save_png(path, rgb):
    h, w, _ = rgb.shape
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    img = bpy.data.images.new("ss_tmp", w, h, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    a = np.ones((h, w, 4), np.float32)
    a[..., :3] = np.clip(rgb[::-1], 0, 1)
    img.pixels.foreach_set(a.ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def feature_marks(s, feats, nb=14):
    marks = []
    cr = [f for f in feats if f["type"] == "crease"][:nb]
    bl = [f for f in feats if f["type"] == "blob"][:nb]
    for f in cr:
        pts = np.array(f["points"])
        dense = np.concatenate([np.linspace(pts[i], pts[i + 1], 5) for i in range(len(pts) - 1)]) if len(pts) > 1 else pts
        nr = np.array([s.N[nearest_sample(s, p)] for p in dense])
        marks.append(dict(pts=dense, nrm=nr, color=(0, 0, 0) if f["kind"] == "valley" else (1, 1, 1)))
    for f in bl:
        c = np.array(f["center"])
        n = s.N[nearest_sample(s, c)]
        a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
        t1 = np.cross(n, a)
        t1 /= np.linalg.norm(t1)
        t2 = np.cross(n, t1)
        R = f["radius_mm"] / 1000.0
        th = np.linspace(0, 2 * math.pi, 40, endpoint=False)
        ring = c + R * (np.cos(th)[:, None] * t1 + np.sin(th)[:, None] * t2)
        marks.append(dict(pts=ring, nrm=np.repeat(n[None], len(ring), 0), color=(1, 0, 1)))
    return marks


# ------------------------------------------------------------------ IO
def save_scan(s, o, regs, path):
    j = dict(tool="shape_scan", version=2, meta=dict(s.meta), landmarks=getattr(s, "landmarks", {}),
             options={k: (v if k != "scales" else [float(skey(x)) for x in v]) for k, v in o.items() if k != "region"},
             regions=region_stats(s, regs, o["top"]),
             features=[dict(strip(f), strength=round(f["strength"], 8)) for f in s.feats])
    base = os.path.splitext(path)[0]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    np.savez_compressed(base + ".npz", P=s.P, N=s.N, area=s.area, lab=s.lab, spacing=s.spacing, bb0=s.bb0, bb1=s.bb1,
                        **{"%s_%s" % (q, skey(r)): s.sc[r][q].astype(np.float32) for r in s.scales for q in ("k1", "k2", "D", "S", "C")})
    j["npz"] = base + ".npz"
    with open(path, "w") as fh:
        json.dump(j, fh, indent=1, default=lambda x: float(x) if isinstance(x, (np.floating, np.integer)) else str(x))
    return j


def load_scan(path):
    j = json.load(open(path))
    z = np.load(j["npz"])
    s = Scan()
    s.P, s.N, s.area, s.lab, s.spacing = z["P"], z["N"], z["area"], z["lab"], float(z["spacing"])
    s.bb0, s.bb1 = z["bb0"], z["bb1"]
    s.H = float(s.bb1[2] - s.bb0[2])
    s.meta = j["meta"]
    s.bodymap = s.meta["bodymap"]
    s.names = PARTS if s.bodymap == "on" else ["all"]
    s.scales = [x / 1000.0 for x in s.meta["scales_mm"]]
    s.sc = {r: {q: z["%s_%s" % (q, skey(r))].astype(np.float64) for q in ("k1", "k2", "D", "S", "C")} for r in s.scales}
    s.big = max(s.scales)
    s.D = s.sc[s.big]["D"]
    s.feats = j["features"]
    s.G = Graph(s.P)
    s.inv = None
    s.landmarks, s.vid, s._coarse = j.get("landmarks", {}), None, {}
    return s


def get_scan(spec, o):
    if str(spec).lower().endswith(".json"):
        return load_scan(spec), None
    name = spec[4:] if str(spec).startswith("obj:") else spec
    ob = bpy.data.objects[name]
    return build_scan(ob, o), ob


# ------------------------------------------------------------------ commands
PIN_COL = {"valley": (0.1, 0.3, 1.0), "ridge": (1.0, 0.55, 0.0), "dome": (0.9, 0.1, 0.1), "cone": (0.9, 0.1, 0.1),
           "cup": (0.0, 0.75, 0.85), "pit": (0.0, 0.75, 0.85), "fold": (0.85, 0.0, 0.85)}


def pin_features(s, feats, top):
    """Features to pin: all folds first (max 12), then the strongest of the rest, up to `top`."""
    fo = [f for f in feats if f.get("fold")][:12]
    rest = [f for f in feats if not f.get("fold")][:max(0, top - len(fo))]
    return fo + rest


def make_pins(s, feats):
    pins = []
    for f in feats:
        if f["type"] == "crease":
            pt = np.array(f["points"][len(f["points"]) // 2])
            key = "fold" if f.get("fold") else f["kind"]
        else:
            pt = np.array(f["center"])
            key = f["cls"]
        nrm, vis = s.N[nearest_sample(s, pt)], 0.15
        if f.get("fold"):     # surface normal of an under-bust/under-glute fold faces down/away, so use the OUTWARD direction from the body axis
            out = np.array([pt[0] - 0.5 * (s.bb0[0] + s.bb1[0]), pt[1] - 0.5 * (s.bb0[1] + s.bb1[1]), 0.0])
            nrm, vis = out / max(np.linalg.norm(out), 1e-9), 0.3
        pins.append(dict(pt=pt, nrm=nrm, num=f["index"], color=PIN_COL.get(key, (0.5, 0.5, 0.5)), vis=vis))
    return pins


def write_md(s, feats, path, pinned=None):
    L = ["# shape_scan v2 - %s" % s.meta.get("object", ""), "", "Pin number = feature index. Colours: valley blue, ridge orange, dome/cone red, cup/pit cyan, fold magenta.", ""]
    for f in feats:
        loc = f.get("location", {})
        L.append("%d. %s" % (f["index"], fmt_feat(f)))
        L.append("   - where: %s of %s (offset mm %s), world centre %s m" % (loc.get("offset_words", ""), loc.get("landmark", ""), loc.get("offset_mm", ""), loc.get("world_center_m", "")))
        L.append("   - vertex ids: %s" % ", ".join(str(x) for x in loc.get("vertex_ids", [])))
        L.append("   - fix: %s" % f.get("hint", ""))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")


def cmd_scan(**kw):
    o = opts(kw)
    ob = bpy.data.objects[kw["object"]]
    s = build_scan(ob, o)
    regs = parse_regions(s, o["region"], ob)
    out = kw.get("out")
    if out:
        save_scan(s, o, regs, out)
    res = dict(ok=True, meta=s.meta, out=out, regions=list(regs.keys()))
    res["top_creases"] = [strip(f) for f in s.feats if f["type"] == "crease"][:8]
    res["top_blobs"] = [strip(f) for f in s.feats if f["type"] == "blob"][:8]
    res["n_creases"] = sum(f["type"] == "crease" for f in s.feats)
    res["n_blobs"] = sum(f["type"] == "blob" for f in s.feats)
    mp = kw.get("map")
    if mp:
        mask = None
        if o["region"]:
            mask = np.zeros(len(s.P), bool)
            for m in regs.values():
                mask |= m
        want = (float(o["map_scale"]) / 1000.0) if o["map_scale"] else s.scales[len(s.scales) // 2]
        r = min(s.scales, key=lambda x: abs(x - want))
        S = s.sc[r]
        cref = float(np.percentile(S["C"], 97))
        clo = float(np.percentile(S["C"], 35))
        col = shape_colors(S["S"], S["C"], r, cref, clo)
        save_png(mp, render_sheet(s.P, s.N, col, s.spacing, mask, o["map_height"], feature_marks(s, s.feats)))
        res["map"] = dict(path=mp, scale_mm=float(skey(r)), curvedness_ref_1_per_m=round(cref, 1), curvedness_floor_1_per_m=round(clo, 1))
    pp = kw.get("pins")
    if pp or kw.get("out_md"):
        sel = pin_features(s, s.feats, int(o["pins_top"]))
        if pp:
            grey = np.full((len(s.P), 3), 0.8)
            save_png(pp, render_sheet(s.P, s.N, grey, s.spacing, None, max(o["map_height"], 700), None, ("front", "back", "side"), make_pins(s, sel)))
            res["pins"] = dict(path=pp, pinned=[f["index"] for f in sel])
        if kw.get("out_md"):
            write_md(s, sel, kw["out_md"])
            res["out_md"] = kw["out_md"]
    res["n_folds"] = sum(bool(f.get("fold")) for f in s.feats)
    lm = kw.get("label_map")
    if lm:
        pal = np.random.RandomState(3).rand(len(s.names), 3) * 0.8 + 0.15
        save_png(lm, render_sheet(s.P, s.N, pal[s.lab], s.spacing, None, o["map_height"]))
        res["label_map"] = lm
    if kw.get("keep"):
        res["_scan"] = s
    return res


def fmt_feat(f, verb=""):
    loc = "%s %s" % (f["region"], f.get("where", ""))
    if f.get("location", {}).get("landmark"):
        loc += " near %s" % f["location"]["landmark"]
    z = "z/H %.2f-%.2f" % tuple(f["zH"])
    if f["type"] == "crease":
        if f.get("fold"):
            verb += "FOLD(wall %.0f deg) " % f.get("wall_angle_deg", 0)
        return "%s%s %.1f mm deep (max %.1f), %.1f cm long, %.1f mm wide, sharpness radius %.1f mm, %s, %s [scale %g mm]" % (
            verb, f["kind"], f["depth_mean_mm"], f["depth_max_mm"], f["length_mm"] / 10, f["width_mm"], f["sharpness_radius_mm"], loc.strip(), z, f["scale_mm"])
    return "%s%s %s %.1f mm, radius %.1f mm, peak 1/C %.1f mm, %s, %s [scale %g mm]" % (
        verb, f["cls"], "height" if f["height_mm"] > 0 else "depth", abs(f["height_mm"]), f["radius_mm"], f["peak_radius_mm"], loc.strip(), z, f["scale_mm"])


def match_feats(fa, fb):
    chg = []
    miss = []
    usedb = set()
    for a in fa:
        best, bc = None, 1e9
        for j, b in enumerate(fb):
            if j in usedb or a["type"] != b["type"]:
                continue
            if a["type"] == "blob":
                if (a["height_mm"] > 0) != (b["height_mm"] > 0):
                    continue
                d = np.linalg.norm(np.array(a["center"]) - np.array(b["center"])) * 1000
                rr = max(a["radius_mm"], b["radius_mm"]) / max(min(a["radius_mm"], b["radius_mm"]), 1e-6)
                if d > max(a["radius_mm"], b["radius_mm"], 12) or rr > 2.5:
                    continue
                cost = d / max(a["radius_mm"], b["radius_mm"], 12) + math.log(rr)
            else:
                if a["kind"] != b["kind"]:
                    continue
                A, B = np.array(a["points"]), np.array(b["points"])
                dm = np.linalg.norm(A[:, None] - B[None], axis=2).min(1)
                if (dm < 0.012).mean() < 0.5:
                    continue
                cost = float(dm.mean())
            if cost < bc:
                best, bc = j, cost
        if best is None:
            miss.append(a)
            continue
        usedb.add(best)
        b = fb[best]
        if a["type"] == "blob":
            rr = b["radius_mm"] / a["radius_mm"]
            dh = abs(b["height_mm"] - a["height_mm"])
            if a["cls"] != b["cls"] or rr < 0.8 or rr > 1.25 or dh > max(1.0, 0.25 * max(abs(a["height_mm"]), abs(b["height_mm"]))):
                chg.append((a, b))
        else:
            lr = b["length_mm"] / a["length_mm"]
            dd = abs(b["depth_mean_mm"] - a["depth_mean_mm"])
            if lr < 0.8 or lr > 1.25 or dd > max(1.0, 0.25 * max(a["depth_mean_mm"], b["depth_mean_mm"])):
                chg.append((a, b))
    new = [b for j, b in enumerate(fb) if j not in usedb]
    return new, miss, chg


def cmd_diff(**kw):
    o = opts(kw)
    A, oba = get_scan(kw["a"], o)
    B, obb = get_scan(kw["b"], o)
    nb = np.array([B.G.tree.find(tuple(p))[1] for p in A.P])
    dev = np.einsum("ij,ij->i", B.P[nb] - A.P, B.N[nb])
    clip = float(kw.get("clip") or 5.0) / 1000.0
    regs = parse_regions(A, o["region"], oba)
    shared = [r for r in A.scales if any(abs(r - q) < 1e-9 for q in B.scales)]
    lines = ["# Shape diff: %s -> %s" % (kw["a"], kw["b"]), "",
             "Deviation = signed point-to-plane distance from each A sample to B's closest surface (mm); + = B is OUTWARD of A, - = B is inward. "
             "Scales (mm): %s. A: %d samples (spacing %.2f mm, %s); B: %d samples (spacing %.2f mm)." % (
                 ", ".join(skey(r) for r in shared), len(A.P), A.spacing * 1000, A.meta["sampling"], len(B.P), B.spacing * 1000), ""]
    ad = np.abs(dev)
    lines.append("Global: mean |dev| %.2f mm, p95 |dev| %.2f mm, max out %.2f mm, max in %.2f mm." % (
        ad.mean() * 1000, np.percentile(ad, 95) * 1000, dev.max() * 1000, -dev.min() * 1000))
    r0 = shared[len(shared) // 2]
    lines += ["", "## Per region (shape index and curvedness at scale %g mm; dS = S_B - S_A, dC = median C_B / C_A)" % (r0 * 1000), "",
              "| region | area cm2 | mean dev mm | p5 / p95 mm | max out mm | max in mm | dS mean | dC ratio |", "|---|---|---|---|---|---|---|---|"]
    rstat = {}
    for name, m in regs.items():
        if m.sum() < 5:
            continue
        d = dev[m]
        dS = (B.sc[r0]["S"][nb] - A.sc[r0]["S"])[m]
        cr = np.median(B.sc[r0]["C"][nb][m] / np.maximum(A.sc[r0]["C"][m], 1e-9))
        x = dict(area_cm2=round(float(A.area[m].sum()) * 1e4, 1), mean_mm=mm(d.mean()), p5_mm=mm(np.percentile(d, 5)), p95_mm=mm(np.percentile(d, 95)),
                 max_out_mm=mm(d.max()), max_in_mm=mm(-d.min()), dS_mean=round(float(dS.mean()), 3), dC_ratio=round(float(cr), 3))
        rstat[name] = x
        lines.append("| %s | %s | %s | %s / %s | %s | %s | %s | %s |" % (name, x["area_cm2"], x["mean_mm"], x["p5_mm"], x["p95_mm"], x["max_out_mm"], x["max_in_mm"], x["dS_mean"], x["dC_ratio"]))
    inreg = None
    if o["region"]:
        inreg = np.zeros(len(A.P), bool)
        for m in regs.values():
            inreg |= m
    fa, fb = list(A.feats), list(B.feats)
    if inreg is not None:
        fa = [f for f in fa if inreg[nearest_sample(A, f["center"])]]
    new, miss, chg = match_feats(fa, fb)
    if inreg is not None:
        new = [f for f in new if inreg[nearest_sample(A, f["center"])]]
    lines += ["", "## Features", "", "NEW: %d, MISSING: %d, CHANGED: %d (top 25 each by strength)" % (len(new), len(miss), len(chg)), "", "### NEW (in B, not in A)"]
    lines += ["- " + fmt_feat(f, "new ") for f in new[:25]] or ["- none"]
    lines += ["", "### MISSING (in A, gone in B)"] + (["- " + fmt_feat(f, "missing ") for f in miss[:25]] or ["- none"])
    lines += ["", "### CHANGED"]
    for a, b in chg[:25]:
        if a["type"] == "blob":
            lines.append("- blob changed %s->%s: radius %.1f->%.1f mm, %s %.1f->%.1f mm, %s %s, z/H %.2f-%.2f" % (
                a["cls"], b["cls"], a["radius_mm"], b["radius_mm"], "height" if a["height_mm"] > 0 else "depth", abs(a["height_mm"]), abs(b["height_mm"]),
                a["region"], a.get("where", ""), *a["zH"]))
        else:
            lines.append("- %s changed: depth %.1f->%.1f mm, length %.1f->%.1f cm, %s %s, z/H %.2f-%.2f" % (
                a["kind"], a["depth_mean_mm"], b["depth_mean_mm"], a["length_mm"] / 10, b["length_mm"] / 10, a["region"], a.get("where", ""), *a["zH"]))
    if not chg:
        lines.append("- none")
    md = kw.get("out_md")
    if md:
        os.makedirs(os.path.dirname(os.path.abspath(md)), exist_ok=True)
        open(md, "w").write("\n".join(lines) + "\n")
    png = kw.get("out_png")
    if png:
        save_png(png, render_sheet(A.P, A.N, dev_colors(dev, clip), A.spacing, inreg, o["map_height"]))
    return dict(ok=True, n_new=len(new), n_missing=len(miss), n_changed=len(chg), dev_mean_abs_mm=mm(ad.mean()), dev_max_out_mm=mm(dev.max()),
                dev_max_in_mm=mm(-dev.min()), regions=rstat, md=md, png=png, clip_mm=clip * 1000,
                new=[fmt_feat(f) for f in new[:10]], missing=[fmt_feat(f) for f in miss[:10]])


def cmd_query(**kw):
    o = opts(kw)
    if kw.get("point"):
        ob = bpy.data.objects[kw["object"]]
        V, F = mesh_arrays(ob)
        N, vA = vnormals_area(V, F)
        if o["flip_normals"]:
            N = -N
        p = np.array([float(x) for x in kw["point"].split(",")])
        first, inv, cell = sample_mesh(V, vA, o["cap"])
        sp = math.sqrt(vA.sum() / len(first))
        P, Nn = V[first], N[first]
        t = KDTree(len(P))
        for i, q in enumerate(P):
            t.insert(q, i)
        t.balance()
        j = t.find(tuple(p))[1]
        out = []
        for r in o["scales"]:
            q = fit_scale(P, Nn, sp, r, P[j:j + 1], Nn[j:j + 1])
            Sv, Cv = float(q["S"][0]), float(q["C"][0])
            cl = "flat" if Cv * r < o["flat"] else CLASSES[int(class_of(np.array([Sv]))[0])]
            out.append(dict(scale_mm=float(skey(r)), S=round(Sv, 3), C=round(Cv, 2), radius_mm=mm(1 / max(Cv, 1e-9)), k1=round(float(q["k1"][0]), 2),
                            k2=round(float(q["k2"][0]), 2), detail_mm=mm(q["D"][0]), cls=cl, reff_mm=mm(q["reff"][0])))
        return dict(ok=True, point_used=[round(float(x), 4) for x in P[j]], dist_to_sample_mm=mm(np.linalg.norm(P[j] - p)), results=out)
    s = load_scan(kw["scan"]) if kw.get("scan") else build_scan(bpy.data.objects[kw["object"]], o)
    ft = (kw.get("feature") or "blob").lower()
    fs = s.feats
    if ft == "fold":
        fs = [f for f in fs if f.get("fold")]
    elif ft in ("valley", "ridge"):
        fs = [f for f in fs if f["type"] == "crease" and f["kind"] == ft]
    elif ft == "crease":
        fs = [f for f in fs if f["type"] == "crease"]
    elif ft in ("cup", "pit", "dome", "cone"):
        fs = [f for f in fs if f["type"] == "blob" and f["cls"] == ft]
    else:
        fs = [f for f in fs if f["type"] == "blob"]
    if kw.get("region"):
        m = np.zeros(len(s.P), bool)
        for v in parse_regions(s, kw["region"]).values():
            m |= v
        fs = [f for f in fs if m[nearest_sample(s, f["center"])]]
    md = plen(kw["min_depth"]) * 1000 if kw.get("min_depth") else None
    ml = plen(kw["min_length"]) * 1000 if kw.get("min_length") else None
    mr = plen(kw["min_radius"]) * 1000 if kw.get("min_radius") else None
    keep = []
    for f in fs:
        dep = f["depth_max_mm"] if f["type"] == "crease" else abs(f["height_mm"])
        if md is not None and dep < md:
            continue
        if ml is not None and f["type"] == "crease" and f["length_mm"] < ml:
            continue
        if mr is not None and f["type"] == "blob" and f["radius_mm"] < mr:
            continue
        keep.append(f)
    return dict(ok=True, n=len(keep), features=[strip(f) for f in keep[:30]], text=[fmt_feat(f) for f in keep[:30]])


def run(cmd="scan", **kw):
    return {"scan": cmd_scan, "diff": cmd_diff, "query": cmd_query}[cmd](**kw)


def main():
    ap = argparse.ArgumentParser(description="Shape scan: curvature, shape index, creases, blobs, diff, query")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--scales", default=None, help="mm list, default 5,15,40")
        p.add_argument("--cap", type=int, default=None)
        p.add_argument("--region", default=None, help="comma list: all|part|group:G|bbox:x0,y0,z0,x1,y1,z1")
        p.add_argument("--bodymap", default=None, help="auto|on|off")
        p.add_argument("--front", default=None)
        p.add_argument("--min-depth", dest="min_depth", default=None)
        p.add_argument("--max-depth", dest="max_depth", default=None, help="reject implausible features deeper than this (default 40mm)")
        p.add_argument("--min-length", dest="min_length", default=None)
        p.add_argument("--min-height", dest="min_height", default=None)
        p.add_argument("--top", type=int, default=None)
        p.add_argument("--flip-normals", dest="flip_normals", action="store_true", default=None)
        p.add_argument("--map-height", dest="map_height", type=int, default=None)

    p = sub.add_parser("scan")
    p.add_argument("--object", required=True)
    p.add_argument("--out")
    p.add_argument("--map")
    p.add_argument("--map-scale", dest="map_scale", type=float, default=None)
    p.add_argument("--label-map", dest="label_map")
    p.add_argument("--pins", help="PNG: front/back/side views with numbered pins (number = feature index in JSON/markdown)")
    p.add_argument("--pins-top", dest="pins_top", type=int, default=None)
    p.add_argument("--out-md", dest="out_md", help="numbered markdown: location, vertex ids, how to fix")
    common(p)
    p = sub.add_parser("diff")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--out-md", dest="out_md")
    p.add_argument("--out-png", dest="out_png")
    p.add_argument("--clip", type=float, default=5.0, help="mm for full colour")
    common(p)
    p = sub.add_parser("query")
    p.add_argument("--object")
    p.add_argument("--scan")
    p.add_argument("--feature")
    p.add_argument("--point")
    p.add_argument("--min-radius", dest="min_radius")
    common(p)
    ns = ap.parse_args(bx.argv())
    try:
        bx.emit(run(**vars(ns)))
    except Exception as e:
        import traceback
        traceback.print_exc()
        bx.emit({"ok": False, "error": "%s: %s" % (type(e).__name__, e)})
        if bpy.app.background:
            sys.exit(1)


if __name__ == "__main__":
    main()
