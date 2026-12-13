"""Model card: UNDERSTAND and DESCRIBE any mesh (hard-surface, organic, stylized) by its parts and numbers, and compare it to a plan.

Stage 3 of the modelling chain  reference -> measures -> plan -> build -> check.  One call gives card.json + card.md (<= 60 lines,
biggest parts first) + parts_sheet.png.  Units: JSON/MD in mm / cm2 / cm3 / deg; internal metres.  Z up, front = -Y, L = +X (character's left).
Why: the modeller must know "what is it built from, how big, how symmetric, how clean" without reading vertices, and after each build
round see "fix X by Y mm" against the plan in ONE call.

Usage (headless, one call = md + json + sheet [+ compare]):
  blender -b f.blend -P model_card.py -- card --objects Crate [--out DIR] [--plan plan.json] [--no-sheet] [--no-qa] [--deep] [--name N]
  blender -b f.blend -P model_card.py -- compare --a cardA.json|OBJ --b plan.json|cardB.json|OBJ [--out DIR]
  python model_card.py compare --a A.json --b plan.json      (plain python + numpy, no Blender: <1 s)
  API: import model_card as mc; r = mc.run(objects=["Crate"], out="D:/x", plan=None) -> {"card":{..}, "paths":{..}, "timings_s":{..}, "md":str}
       mc.compare(plan_or_card_A, card_B) -> {"matched":[..], "missing":[..], "extra":[..], "fixes":[<=10 strings], "md": str}
  CLI prints one "@@JSON@@" line with paths + timings + the fix list.

What a card holds
  parts      loose shells / materials / objects, then per freeform shell: hard-edge patches (crease split) or Reeb segments (geodesic level
             sets of a voxel graph = limbs, head, ears of organic bodies).  Per part: bbox, OBB, centroid, area, volume, tris, thickness
             (inward rays), bevel chamfer width, genus/boundary loops, name guessed from position/aspect (humanoid: head torso arm_L leg_L ...).
  primitive  best of plane/slab, box (oriented), cylinder, cone, sphere, capsule, torus, lathe (axis + profile), sweep (curved tube) or
             "freeform"; params in mm, fit error rms_mm and rms_pct of the part's largest extent; alternatives listed.
             Accepted when rms_pct <= 2.0 (lathe 0.8 + must be rotationally symmetric, sweep 3.0); simplest sufficient primitive wins.
  structure  mirror symmetry per axis (RMS / p95 / max asymmetry mm via closest-surface distance; centre = bbox or centroid, best chosen),
             repeated elements (same primitive + dims within 1.5 %/1 mm -> count + centres), holes (genus, boundary loops),
             bevels, concave crease chains (panel lines / grooves), shape language (curvedness histogram, flat/curved/sharp shares, thickness).
  topology   tris/quads/ngons, poles (valence 3 / 5 / 6+), non-manifold, boundary edges, loose verts, degenerate faces, flipped shells,
             optional qa_check (--no-qa to skip).  --deep adds shape_scan features.
Speed: art_bench meshes a few seconds; > 150k-tri meshes are vertex-clustered to a proxy first (card says "proxy": true).

Plan JSON (schema "model_plan/1"; a card is also accepted as plan, so card A can be the target for B):
  {"schema":"model_plan/1","name":"Crate","units":"mm","bbox_mm":[600,400,400],            # bbox optional (x,y,z)
   "parts":[{"id":"post","role":"post","prim":"box","size_mm":[400,40,40],                   # box/slab/freeform: size_mm (any order)
             "count":4,"centers_mm":[[280,180,200],...],                                     # count and/or centers_mm optional, world mm
             "tol_mm":2},
            {"id":"leg","prim":"cylinder","r_mm":20,"h_mm":300,"center_mm":[0,0,150]}]}
  prim params: box/slab/freeform size_mm[3]; cylinder r_mm,h_mm; cone r0_mm,r1_mm,h_mm; sphere r_mm; capsule r_mm,h_mm (total length);
  torus R_mm,r_mm; lathe h_mm,rmax_mm[,profile_mm]; sweep h_mm,r_mm[,bend_mm].  Matching is greedy by type + size (+ centre).
Compare output: per-part diffs (mm, %), missing / extra parts, bbox diff, and a ranked list "fix X by Y mm" (<= 10, biggest first).
Test: blender -b --factory-startup -P tests/blender/test_model_card.py (exit 0 = pass).
"""
import argparse
import heapq
import json
import math
import os
import sys
import time

import numpy as np

try:
    import bpy
    from mathutils.bvhtree import BVHTree
    from mathutils.kdtree import KDTree
except ImportError:  # compare mode works without Blender
    bpy = None

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import body_seg  # noqa: E402  skeleton / humanoid segmentation helpers
MARK = "@@JSON@@"
MM = 1000.0
OK_PCT = 2.0         # hard primitive accepted up to this % of size
OK_PCT_SOFT = 3.0     # lathe / sweep
ORDER = ["plane", "slab", "box", "cylinder", "cone", "sphere", "capsule", "torus", "lathe", "sweep"]


# ------------------------------------------------------------------ small helpers
def _r(x, n=2):
    if isinstance(x, (list, tuple, np.ndarray)):
        return [_r(v, n) for v in x]
    return round(float(x), n)


def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


def components(n, a, b):
    """Connected-component labels (min label) of n nodes and edges a-b, numpy pointer jumping."""
    lab = np.arange(n)
    if len(a) == 0:
        return lab
    while True:
        m = np.minimum(lab[a], lab[b])
        new = lab.copy()
        np.minimum.at(new, a, m)
        np.minimum.at(new, b, m)
        new = new[new]
        if np.array_equal(new, lab):
            return lab
        lab = new


def relabel(lab):
    u, inv = np.unique(lab, return_inverse=True)
    return inv.ravel(), len(u)


# ------------------------------------------------------------------ mesh extraction
class Mesh:
    pass


def extract(objs):
    """World-space numpy mesh of evaluated objects: V, T(tris), per-tri object/material, polygon sizes, edges."""
    dg = bpy.context.evaluated_depsgraph_get()
    Vs, Ts, tobj, tmat, psz, edges, names, mats = [], [], [], [], [], [], [], []
    base = 0
    for oi, ob in enumerate(objs):
        eo = ob.evaluated_get(dg)
        me = eo.to_mesh()
        names.append(ob.name)
        mw = np.array(eo.matrix_world)
        nv = len(me.vertices)
        V = np.empty(nv * 3, np.float32)
        me.vertices.foreach_get("co", V)
        V = V.reshape(-1, 3).astype(float) @ mw[:3, :3].T + mw[:3, 3]
        me.calc_loop_triangles()
        nt = len(me.loop_triangles)
        T = np.empty(nt * 3, np.int32)
        me.loop_triangles.foreach_get("vertices", T)
        pi = np.empty(nt, np.int32)
        me.loop_triangles.foreach_get("polygon_index", pi)
        npoly = len(me.polygons)
        mi = np.empty(npoly, np.int32)
        me.polygons.foreach_get("material_index", mi)
        ls = np.empty(npoly, np.int32)
        me.polygons.foreach_get("loop_total", ls)
        E = np.empty(len(me.edges) * 2, np.int32)
        me.edges.foreach_get("vertices", E)
        Vs.append(V)
        Ts.append(T.reshape(-1, 3) + base)
        tobj.append(np.full(nt, oi, np.int32))
        tmat.append(mi[pi] if npoly else np.zeros(nt, np.int32))
        psz.append(ls)
        edges.append(E.reshape(-1, 2) + base)
        mats.append([s.material.name if s.material else "" for s in ob.material_slots])
        base += nv
        eo.to_mesh_clear()
    m = Mesh()
    m.V = np.concatenate(Vs)
    m.T = np.concatenate(Ts)
    m.tobj = np.concatenate(tobj)
    m.tmat = np.concatenate(tmat)
    m.psz = np.concatenate(psz)
    m.E = np.concatenate(edges)
    m.names, m.mats = names, mats
    m.proxy = False
    m.src_tris = len(m.T)
    m.src_verts = len(m.V)
    return m


def proxy_mesh(m, cell):
    """Vertex-cluster decimation for huge meshes (analysis proxy)."""
    ijk = np.floor((m.V - m.V.min(0)) / cell).astype(np.int64)
    key = (ijk[:, 0] * 73856093) ^ (ijk[:, 1] * 19349663) ^ (ijk[:, 2] * 83492791)
    _, inv = np.unique(key, return_inverse=True)
    inv = inv.ravel()
    cnt = np.bincount(inv)
    V2 = np.stack([np.bincount(inv, m.V[:, k]) for k in range(3)], 1) / cnt[:, None]
    T2 = inv[m.T]
    ok = (T2[:, 0] != T2[:, 1]) & (T2[:, 1] != T2[:, 2]) & (T2[:, 0] != T2[:, 2])
    k = np.sort(T2[ok], axis=1)
    n2 = len(V2) + 1
    _, ui = np.unique(k[:, 0].astype(np.int64) * n2 * n2 + k[:, 1].astype(np.int64) * n2 + k[:, 2], return_index=True)
    sel = np.nonzero(ok)[0][ui]
    p = Mesh()
    p.V, p.T = V2, T2[sel]
    p.tobj, p.tmat, p.names, p.mats = m.tobj[sel], m.tmat[sel], m.names, m.mats
    p.psz = np.full(len(sel), 3, np.int32)
    ed = np.concatenate([p.T[:, [0, 1]], p.T[:, [1, 2]], p.T[:, [2, 0]]])
    p.E = np.unique(np.sort(ed, axis=1), axis=0)
    p.proxy, p.src_tris, p.src_verts = True, m.src_tris, m.src_verts
    p.src_psz, p.src_E = m.psz, m.E
    return p


def tri_geom(V, T):
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    cr = np.cross(b - a, c - a)
    ar = 0.5 * np.linalg.norm(cr, axis=1)
    nr = cr / np.maximum(2 * ar, 1e-18)[:, None]
    return nr, ar, (a + b + c) / 3


def tri_adjacency(T):
    """Pairs (t1,t2) of triangles sharing an edge (manifold pairs) and the edge vertex ids."""
    nt = len(T)
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    tid = np.tile(np.arange(nt), 3)
    k = np.sort(e, axis=1)
    key = k[:, 0].astype(np.int64) * (int(T.max()) + 1) + k[:, 1]
    o = np.argsort(key, kind="stable")
    ks, ts, es = key[o], tid[o], k[o]
    same = ks[1:] == ks[:-1]
    i = np.nonzero(same)[0]
    return ts[i], ts[i + 1], es[i]


# ------------------------------------------------------------------ sampling + OBB
def sample_surface(V, T, tris, n, rng):
    nr, ar, _ = tri_geom(V, T[tris])
    cum = np.cumsum(ar)
    if cum[-1] <= 0:
        cum = np.arange(1, len(tris) + 1, dtype=float)
    pick = np.minimum(np.searchsorted(cum, rng.random(n) * cum[-1]), len(tris) - 1)
    u, v = rng.random(n), rng.random(n)
    f = u + v > 1
    u[f], v[f] = 1 - u[f], 1 - v[f]
    tt = T[tris[pick]]
    S = V[tt[:, 0]] + (V[tt[:, 1]] - V[tt[:, 0]]) * u[:, None] + (V[tt[:, 2]] - V[tt[:, 0]]) * v[:, None]
    return S, nr[pick]


def obb(S):
    """Oriented bounding box (min volume over PCA / world frames, per-axis min-area rectangle) -> centre, R (cols by desc extent), ext."""
    c = S.mean(0)
    X = S - c
    w, U = np.linalg.eigh(X.T @ X)
    U = U[:, ::-1]
    best = None
    for fi, base in enumerate([np.eye(3), U]):     # world frame first: wins ties
        for k in range(3):
            a = base[:, k]
            b = base[:, (k + 1) % 3]
            c2 = np.cross(a, b)
            q = np.stack([X @ b, X @ c2], 1)
            ea = np.ptp(X @ a)

            def area(th, q=q):
                cs, sn = np.cos(th), np.sin(th)
                return np.ptp(q[:, 0] * cs + q[:, 1] * sn) * np.ptp(-q[:, 0] * sn + q[:, 1] * cs)
            if fi == 0:
                t0 = 0.0
            else:
                ths = np.deg2rad(np.arange(0, 90, 3.0))
                t0 = ths[int(np.argmin([area(t) for t in ths]))]
                fine = t0 + np.deg2rad(np.arange(-3, 3.01, 0.5))
                t0 = fine[int(np.argmin([area(t) for t in fine]))]
            vol = ea * area(t0)
            cs, sn = math.cos(t0), math.sin(t0)
            R = np.stack([b * cs + c2 * sn, -b * sn + c2 * cs, a], 1)
            if best is None or vol < best[0] * 0.995:
                best = (vol, R)
    R = best[1]
    q = (S - c) @ R
    lo, hi = q.min(0), q.max(0)
    ext = hi - lo
    ctr = c + R @ ((lo + hi) / 2)
    o = np.argsort(-ext)
    R, ext = R[:, o], ext[o]
    if np.linalg.det(R) < 0:
        R[:, 2] *= -1
    return ctr, R, ext


def box_wire(ctr, R, ext):
    h = ext / 2
    cs = np.array([[sx * h[0], sy * h[1], sz * h[2]] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]) @ R.T + ctr
    idx = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
    return [np.array([cs[i], cs[j]]) for i, j in idx]


def circle_pts(o, e1, e2, r, n=32):
    t = np.linspace(0, 2 * math.pi, n + 1)
    return o + r * (np.cos(t)[:, None] * e1 + np.sin(t)[:, None] * e2)


def perp_basis(a):
    h = np.array([1.0, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1.0, 0])
    e1 = _unit(np.cross(a, h))
    return e1, np.cross(a, e1)


# ------------------------------------------------------------------ primitive fits
def poly_dist(rho, z, poly):
    """Distance of 2D points (rho,z) to a polyline (m,2)."""
    P = np.stack([rho, z], 1)
    best = np.full(len(P), 1e9)
    for i in range(len(poly) - 1):
        a, b = poly[i], poly[i + 1]
        ab = b - a
        L2 = float(ab @ ab)
        t = np.clip(((P - a) @ ab) / L2, 0, 1) if L2 > 1e-18 else np.zeros(len(P))
        best = np.minimum(best, np.linalg.norm(P - (a + t[:, None] * ab), axis=1))
    return best


def _result(typ, d, L, **kw):
    rms = float(np.sqrt(np.mean(d ** 2)))
    return dict(type=typ, rms=rms, pct=100 * rms / max(L, 1e-9), **kw)


def fit_box(S, ctr, R, ext, L):
    q = (S - ctr) @ R
    d = np.min(ext / 2 - np.abs(q), axis=1)
    kind = "box"
    if ext[2] < 0.003 * L:
        kind = "plane"
    elif ext[2] < 0.12 * ext[1]:
        kind = "slab"
    return _result(kind, d, L, ctr=ctr, R=R, ext=ext, wire=box_wire(ctr, R, ext))


def circle_fit(x, y):
    A = np.stack([2 * x, 2 * y, np.ones_like(x)], 1)
    sol, *_ = np.linalg.lstsq(A, x * x + y * y, rcond=None)
    return sol[0], sol[1], math.sqrt(max(sol[2] + sol[0] ** 2 + sol[1] ** 2, 1e-12))


def _axes(R):
    ded = []
    for a in [R[:, i] for i in range(3)] + [np.eye(3)[:, i] for i in range(3)]:
        if not any(abs(float(a @ b)) > 0.995 for b in ded):
            ded.append(a)
    return ded


def _rings(o, a, e1, e2, rs, zs):
    return [circle_pts(o + a * z, e1, e2, max(r, 1e-6)) for r, z in zip(rs, zs)] + \
           [np.array([o + a * zs[0] + rs[0] * e, o + a * zs[1] + rs[1] * e]) for e in (e1, -e1, e2, -e2)]


def fit_round(S, N, R, L):
    """cylinder / cone / capsule about each candidate axis (Kasa circle on side samples)."""
    res = {}
    c0 = S.mean(0)
    for a in _axes(R):
        e1, e2 = perp_basis(a)
        q = S - c0
        z = q @ a
        z0, z1 = z.min(), z.max()
        h = z1 - z0
        if h < 1e-9:
            continue
        side = (np.abs(N @ a) < 0.35) & (z > z0 + 0.02 * h) & (z < z1 - 0.02 * h)
        if side.sum() < 20:
            side = np.ones(len(S), bool)
        cx, cy, r = circle_fit(q[side] @ e1, q[side] @ e2)
        o = c0 + cx * e1 + cy * e2
        qq = S - o
        z = qq @ a
        rho = np.linalg.norm(qq - np.outer(z, a), axis=1)
        z0, z1 = z.min(), z.max()
        h = z1 - z0
        d = poly_dist(rho, z, np.array([[0, z0], [r, z0], [r, z1], [0, z1]]))
        cand = _result("cylinder", d, L, origin=o, axis=a, r=r, h=h, wire=_rings(o, a, e1, e2, [r, r], [z0, z1]))
        if "cylinder" not in res or cand["rms"] < res["cylinder"]["rms"]:
            res["cylinder"] = cand
        if side.sum() >= 20:
            A = np.stack([np.ones(side.sum()), z[side] - z0], 1)
            (r0, sl), *_ = np.linalg.lstsq(A, rho[side], rcond=None)
            r1 = r0 + sl * h
            r0c, r1c = max(r0, 0.0), max(r1, 0.0)
            if max(r0c, r1c) > 0:
                d = poly_dist(rho, z, np.array([[0, z0], [r0c, z0], [r1c, z1], [0, z1]]))
                cand = _result("cone", d, L, origin=o, axis=a, r0=r0c, r1=r1c, h=h, wire=_rings(o, a, e1, e2, [r0c, r1c], [z0, z1]))
                if abs(r1c - r0c) < 0.12 * max(r0c, r1c):      # nearly a cylinder: do not call it a cone
                    cand["rms"] *= 3
                    cand["pct"] *= 3
                if "cone" not in res or cand["rms"] < res["cone"]["rms"]:
                    res["cone"] = cand
        if h >= 2 * r * 0.98:
            pts = [[0, z0]] + [[r * math.cos(t), z0 + r + r * math.sin(t)] for t in np.linspace(-math.pi / 2, 0, 9)] + \
                  [[r * math.cos(t), z1 - r + r * math.sin(t)] for t in np.linspace(0, math.pi / 2, 9)] + [[0, z1]]
            d = poly_dist(rho, z, np.array(pts))
            cand = _result("capsule", d, L, origin=o, axis=a, r=r, h=h, wire=_rings(o, a, e1, e2, [r, r], [z0 + r, z1 - r]))
            if "capsule" not in res or cand["rms"] < res["capsule"]["rms"]:
                res["capsule"] = cand
    return res


def fit_sphere(S, L):
    A = np.concatenate([2 * S, np.ones((len(S), 1))], 1)
    sol, *_ = np.linalg.lstsq(A, (S ** 2).sum(1), rcond=None)
    c = sol[:3]
    r = math.sqrt(max(sol[3] + c @ c, 1e-12))
    d = np.linalg.norm(S - c, axis=1) - r
    w = [circle_pts(c, np.eye(3)[:, i], np.eye(3)[:, (i + 1) % 3], r) for i in range(3)]
    return _result("sphere", d, L, ctr=c, r=r, wire=w)


def fit_torus(S, R, L):
    best = None
    for a in [R[:, 2], R[:, 0]]:
        e1, e2 = perp_basis(a)
        ctr = (S.min(0) + S.max(0)) / 2
        q = S - ctr
        z = q @ a
        rho = np.linalg.norm(q - np.outer(z, a), axis=1)
        sol, *_ = np.linalg.lstsq(np.stack([rho, np.ones_like(rho)], 1), rho ** 2 + z ** 2, rcond=None)
        Rr = sol[0] / 2
        r2 = sol[1] + Rr * Rr
        if Rr <= 0 or r2 <= 0 or math.sqrt(r2) >= Rr:
            continue
        r = math.sqrt(r2)
        d = np.sqrt((rho - Rr) ** 2 + z ** 2) - r
        w = [circle_pts(ctr, e1, e2, Rr + r), circle_pts(ctr, e1, e2, Rr - r), circle_pts(ctr + a * r, e1, e2, Rr),
             circle_pts(ctr - a * r, e1, e2, Rr)]
        c = _result("torus", d, L, ctr=ctr, axis=a, R=Rr, r=r, wire=w)
        if best is None or c["rms"] < best["rms"]:
            best = c
    return best


def lathe_residual(pts, L, rad_frac=0.02, cap=1500):
    """Local-line residual of a 2D (rho,z) cloud: ~0 when the cloud is a thin curve (surface of revolution)."""
    if len(pts) > cap:
        pts = pts[np.random.default_rng(1).choice(len(pts), cap, replace=False)]
    kd = KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert((p[0], p[1], 0.0), i)
    kd.balance()
    rad = rad_frac * L
    res = np.zeros(len(pts))
    for i, p in enumerate(pts):
        nb = [ix for _, ix, _ in kd.find_range((p[0], p[1], 0.0), rad)]
        if len(nb) < 4:
            res[i] = 0.5 * rad    # isolated point = not on a thin curve
            continue
        Q = pts[nb]
        Qm = Q - Q.mean(0)
        w, U = np.linalg.eigh(Qm.T @ Qm)
        res[i] = abs((p - Q.mean(0)) @ U[:, 0])
    return res


def order_profile(pts, L):
    """Greedy chain through a (rho,z) cloud, then Douglas-Peucker."""
    if len(pts) > 1200:
        pts = pts[np.random.default_rng(2).choice(len(pts), 1200, replace=False)]
    left = np.ones(len(pts), bool)
    cur = int(np.argmin(pts[:, 1] * 10 + pts[:, 0]))
    chain = [cur]
    left[cur] = False
    while left.any():
        idx = np.nonzero(left)[0]
        j = idx[int(np.argmin(np.linalg.norm(pts[idx] - pts[cur], axis=1)))]
        chain.append(j)
        left[j] = False
        cur = j
    C = pts[chain]

    def dp(P, tol):
        if len(P) < 3:
            return [0, len(P) - 1]
        a, b = P[0], P[-1]
        ab = b - a
        L2 = float(ab @ ab)
        t = np.clip(((P - a) @ ab) / L2, 0, 1) if L2 > 1e-18 else np.zeros(len(P))
        d = np.linalg.norm(P - (a + t[:, None] * ab), axis=1)
        k = int(np.argmax(d))
        if d[k] <= tol:
            return [0, len(P) - 1]
        l, r = dp(P[:k + 1], tol), dp(P[k:], tol)
        return l[:-1] + [k + i for i in r]
    return C[dp(C, 0.012 * L)]


def _profile_hollow(pts, L):
    zb = np.round(pts[:, 1] / (0.02 * L))
    for zv in np.unique(zb):
        r = np.sort(pts[zb == zv, 0])
        if len(r) > 1 and np.max(np.diff(r)) > 0.04 * L:
            return True
    return False


def fit_lathe(S, R, L):
    best = None
    c0 = S.mean(0)
    for a in _axes(R):
        q = S - c0
        z = q @ a
        rho = np.linalg.norm(q - np.outer(z, a), axis=1)
        qf = 0.003 * L
        key = np.stack([np.round(rho / qf), np.round(z / qf)], 1).astype(np.int64)
        pts = np.unique(key, axis=0) * qf
        res = lathe_residual(pts, L)
        rms = float(np.sqrt(np.mean(res ** 2)))
        if best is None or rms < best["rms"]:
            best = dict(rms=rms, axis=a, rho=rho, z=z, pts=pts)
    a = best["axis"]
    e1, e2 = perp_basis(a)
    prof = order_profile(best["pts"], L)
    zz = best["z"]
    # profile-distance check: a real lathe cloud lies on the (simplified) profile polyline; a blob does not
    cp = best["pts"]
    if len(cp) > 3000:
        cp = cp[np.random.default_rng(4).choice(len(cp), 3000, replace=False)]
    dmin = np.full(len(cp), np.inf)
    for k in range(len(prof) - 1):
        a0, b0 = prof[k], prof[k + 1]
        ab = b0 - a0
        l2 = float(ab @ ab)
        t = np.clip(((cp - a0) @ ab) / l2, 0, 1) if l2 > 1e-18 else np.zeros(len(cp))
        dmin = np.minimum(dmin, np.linalg.norm(cp - (a0 + t[:, None] * ab), axis=1))
    best["rms"] = max(best["rms"], float(np.sqrt(np.mean(dmin ** 2))))
    # rotational-symmetry check: rotated copies (90, 180 deg about the axis) must land on the surface
    kd = KDTree(len(S))
    for i, p in enumerate(S):
        kd.insert((float(p[0]), float(p[1]), float(p[2])), i)
    kd.balance()
    sub = S[np.random.default_rng(5).choice(len(S), min(len(S), 1200), replace=False)] - c0
    zs = sub @ a
    xs, ys = sub @ e1, sub @ e2
    dr = []
    for (cx, cy) in ((-ys, xs), (-xs, -ys)):
        for pnt in c0 + np.outer(zs, a) + np.outer(cx, e1) + np.outer(cy, e2):
            dr.append(kd.find((float(pnt[0]), float(pnt[1]), float(pnt[2])))[2])
    rot = float(np.sqrt(np.mean(np.square(dr))))
    if 100 * rot / max(L, 1e-9) > 2.0:
        best["rms"] = max(best["rms"], rot)
    prof_out = np.stack([prof[:, 0], prof[:, 1] - zz.min()], 1)
    w = [circle_pts(c0 + a * p[1], e1, e2, max(p[0], 1e-6)) for p in prof[::max(1, len(prof) // 8)]] + \
        [np.array([c0 + a * p[1] + p[0] * e for p in prof]) for e in (e1, -e1)]
    return dict(type="lathe", rms=best["rms"], pct=100 * best["rms"] / max(L, 1e-9), axis=a, origin=c0, h=float(np.ptp(zz)),
                rmax=float(best["rho"].max()), profile=prof_out, hollow=bool(_profile_hollow(best["pts"], L)), wire=w)


def fit_sweep(S, ctr, R, ext, L):
    a = R[:, 0]
    e1, e2 = perp_basis(a)
    z = (S - ctr) @ a
    nb = 24
    edges = np.linspace(z.min(), z.max(), nb + 1)
    bi = np.clip(np.digitize(z, edges) - 1, 0, nb - 1)
    cen, rad, errs = [], [], []
    for b in range(1, nb - 1):
        m = bi == b
        if m.sum() < 12:
            continue
        P = S[m]
        x, y = (P - ctr) @ e1, (P - ctr) @ e2
        cx, cy = x.mean(), y.mean()
        rho = np.hypot(x - cx, y - cy)
        r = float(np.median(rho))
        errs.append(rho - r)
        cen.append(ctr + a * z[m].mean() + cx * e1 + cy * e2)
        rad.append(r)
    if len(errs) < 6:
        return None
    err = np.concatenate(errs)
    cen = np.array(cen)
    dev = np.linalg.norm(np.cross(cen - cen[0], _unit(cen[-1] - cen[0])), axis=1)
    w = [cen] + [circle_pts(cen[i], *perp_basis(_unit(cen[min(i + 1, len(cen) - 1)] - cen[max(i - 1, 0)])), rad[i], 20)
                 for i in range(0, len(cen), max(1, len(cen) // 6))]
    rms = float(np.sqrt(np.mean(err ** 2)))
    return dict(type="sweep", rms=rms, pct=100 * rms / L, h=float(ext[0]), r=float(np.mean(rad)),
                r_min=float(min(rad)), r_max=float(max(rad)), bend=float(dev.max()), wire=w,
                cen=cen, rad=np.array(rad))


def fit_part(S, N, L, lite=False):
    """Fit all primitives; return (picked type or None, fits dict, obb)."""
    ctr, R, ext = obb(S)
    fits = {}
    b = fit_box(S, ctr, R, ext, L)
    fits[b["type"]] = b
    if b["pct"] > 0.8:
        fits.update(fit_round(S, N, R, L))
        fits["sphere"] = fit_sphere(S, L)
        t = fit_torus(S, R, L)
        if t:
            fits["torus"] = t
    if not lite and min(f["pct"] for f in fits.values()) > OK_PCT:
        fits["lathe"] = fit_lathe(S, R, L)
        sw = fit_sweep(S, ctr, R, ext, L)
        if sw:
            fits["sweep"] = sw
    best_pct = min(f["pct"] for f in fits.values())
    pick = None
    for t in ORDER:
        f = fits.get(t)
        if not f:
            continue
        lim = {"lathe": 0.8, "sweep": OK_PCT_SOFT}.get(t, OK_PCT)
        if f["pct"] <= lim and f["pct"] <= best_pct * 1.6 + 0.15:
            pick = t
            break
    if lite and pick in ("cylinder", "cone", "capsule", "sphere", "torus"):
        pick = None    # an organic patch is open: a round primitive fitted to it is a coincidence, keep it freeform
    # bend-aware upgrade: an elongated round part that bends is a sweep (centreline + radius profile), not a straight cone
    if pick in ("cylinder", "cone", "capsule") and ext[0] > 2.5 * ext[1]:
        sw = fits.get("sweep") or (None if lite else fit_sweep(S, ctr, R, ext, L))
        if sw and sw["bend"] / max(sw["h"], 1e-9) >= 0.04 and sw["pct"] <= OK_PCT_SOFT and sw["pct"] <= 0.7 * fits[pick]["pct"] + 0.05:
            fits["sweep"] = sw
            pick = "sweep"
    return pick, fits, (ctr, R, ext)


# ------------------------------------------------------------------ segmentation
def split_by_adjacency(T, tris, allow):
    """Labels (aligned with tris) of components joined by shared edges whose tri pair passes allow(t1,t2)."""
    t1, t2, _ = tri_adjacency(T[tris])
    ok = allow(tris[t1], tris[t2]) if len(t1) else np.zeros(0, bool)
    return relabel(components(len(tris), t1[ok], t2[ok]))[0]


def dijkstra(adj, src, n):
    d = np.full(n, np.inf)
    d[src] = 0.0
    h = [(0.0, src)]
    while h:
        du, u = heapq.heappop(h)
        if du > d[u]:
            continue
        for v, w in adj[u]:
            nd = du + w
            if nd < d[v]:
                d[v] = nd
                heapq.heappush(h, (nd, v))
    return d


def reeb_segments(V, T, tris, max_seg=14, merge=0.018):
    """Limb/segment detection on a single organic shell: geodesic level sets of a voxel graph. -> (tri labels, info) or None."""
    verts = np.unique(T[tris])
    P = V[verts]
    diag = float(np.linalg.norm(P.max(0) - P.min(0)))
    s = diag / 90
    ijk = np.floor((P - P.min(0)) / s).astype(np.int64)
    _, vc = np.unique(ijk, axis=0, return_inverse=True)
    vc = vc.ravel()
    nc = int(vc.max()) + 1
    cnt = np.bincount(vc, minlength=nc)
    cpos = np.stack([np.bincount(vc, P[:, k], minlength=nc) for k in range(3)], 1) / cnt[:, None]
    vmap = np.full(len(V), -1, np.int64)
    vmap[verts] = vc
    tv = vmap[T[tris]]
    ed = np.concatenate([tv[:, [0, 1]], tv[:, [1, 2]], tv[:, [2, 0]]])
    ed = ed[ed[:, 0] != ed[:, 1]]
    ed = np.unique(np.sort(ed, axis=1), axis=0)
    w = np.linalg.norm(cpos[ed[:, 0]] - cpos[ed[:, 1]], axis=1)
    adj = [[] for _ in range(nc)]
    for (u, v), ww in zip(ed.tolist(), w.tolist()):
        adj[u].append((v, ww))
        adj[v].append((u, ww))
    d0 = dijkstra(adj, 0, nc)
    a = int(np.argmax(np.where(np.isfinite(d0), d0, -1)))
    da = dijkstra(adj, a, nc)
    b = int(np.argmax(np.where(np.isfinite(da), da, -1)))
    db = dijkstra(adj, b, nc)
    ecc = np.maximum(da, db)
    ecc[~np.isfinite(ecc)] = 1e9
    root = int(np.argmin(ecc))
    d = dijkstra(adj, root, nc)
    ok = np.isfinite(d)
    if ok.sum() < 20:
        return None
    wb = max(1.6 * s, diag / 40)
    band = np.where(ok, np.floor(np.where(ok, d, 0) / wb), -1).astype(np.int64)
    same = (band[ed[:, 0]] == band[ed[:, 1]]) & (band[ed[:, 0]] >= 0)
    comp = components(nc, ed[same, 0], ed[same, 1])
    links = set()
    for i in np.where((band[ed[:, 1]] == band[ed[:, 0]] + 1) & (band[ed[:, 0]] >= 0))[0]:
        links.add((int(comp[ed[i, 0]]), int(comp[ed[i, 1]])))
    for i in np.where((band[ed[:, 0]] == band[ed[:, 1]] + 1) & (band[ed[:, 1]] >= 0))[0]:
        links.add((int(comp[ed[i, 1]]), int(comp[ed[i, 0]])))
    parent, children = {}, {}
    for p, c in sorted(links):
        children.setdefault(p, []).append(c)
        parent.setdefault(c, p)
    cband = {}
    for c in set(comp[ok].tolist()):
        cband[c] = int(band[np.nonzero(comp == c)[0][0]])
    comps = sorted(cband, key=lambda c: cband[c])
    seg_of, seg_par = {}, {}
    nseg = 0
    for c in comps:
        p = parent.get(c)
        if p is None or p not in seg_of:
            seg_of[c] = nseg
            seg_par[nseg] = None
            nseg += 1
        elif len(children[p]) == 1:
            seg_of[c] = seg_of[p]
        else:
            seg_of[c] = nseg
            seg_par[nseg] = seg_of[p]
            nseg += 1
    cell_seg = np.full(nc, -1, np.int64)
    for c in comps:
        cell_seg[comp == c] = seg_of[c]
    while True:
        sc = np.bincount(cell_seg[cell_seg >= 0], minlength=nseg)
        bl = {}
        for c in comps:
            bl.setdefault(seg_of[c], set()).add(cband[c])
        live = [k for k in seg_par if sc[k] > 0]
        if len(live) <= 1:
            break
        cand = [k for k in live if (sc[k] < merge * nc or len(bl.get(k, ())) < 2 or len(live) > max_seg)]
        if not cand:
            break
        k = min(cand, key=lambda x: sc[x])
        p = seg_par[k]
        if p is None:
            ch = [x for x in live if seg_par[x] == k]
            if ch:
                p = max(ch, key=lambda x: sc[x])
                seg_par[p] = None
            else:   # detached island: fold into the biggest other segment
                p = max((x for x in live if x != k), key=lambda x: sc[x])
        cell_seg[cell_seg == k] = p
        for x in list(seg_par):
            if seg_par[x] == k:
                seg_par[x] = p
        seg_par.pop(k)
        for c in comps:
            if seg_of[c] == k:
                seg_of[c] = p
    live = sorted(set(cell_seg[cell_seg >= 0].tolist()))
    if len(live) < 2:
        return None
    remap = {k: i for i, k in enumerate(live)}
    cs = np.array([remap.get(int(x), -1) for x in cell_seg])
    vs = cs[vmap[T[tris]]]
    lab = vs[:, 0].copy()
    bad = lab < 0
    lab[bad] = vs[bad, 1]
    lab[lab < 0] = 0
    root_seg = remap.get(int(cell_seg[root]), 0)
    info = [dict(parent=(remap.get(seg_par[k]) if seg_par.get(k) is not None else None), cells=cpos[cell_seg == k],
                 is_root=remap[k] == root_seg) for k in live]
    return lab, info


def humanoid_names(segs, lo, hi):
    """Names for Reeb segments when the structure looks like a body (torso + head + 2 arms + 2 legs); else None."""
    H = hi - lo
    t = next((i for i, s in enumerate(segs) if s["is_root"]), None)
    if t is None:
        return None
    roles = {t: "torso"}
    n_arm = n_leg = n_head = 0
    tc = segs[t]["cells"].mean(0)
    for i, s in enumerate(segs):
        if i == t:
            continue
        end = s["cells"][np.argmax(np.linalg.norm(s["cells"] - tc, axis=1))]
        f = (end[2] - lo[2]) / H[2]
        u = abs(end[0] - (lo[0] + hi[0]) / 2) / H[0]
        side = "L" if end[0] > (lo[0] + hi[0]) / 2 else "R"
        if f > 0.85 and u < 0.12:
            roles[i], n_head = "head", n_head + 1
        elif f < 0.35 and u < 0.35:
            roles[i], n_leg = f"leg_{side}", n_leg + 1
        elif u > 0.15 and f >= 0.35:
            roles[i], n_arm = f"arm_{side}", n_arm + 1
    return roles if (n_head >= 1 and n_arm >= 2 and n_leg >= 2) else None


# ------------------------------------------------------------------ naming
def side_words(c, lo, hi, thr=0.18):
    t = (c - (lo + hi) / 2) / np.maximum(hi - lo, 1e-9)
    w = []
    if t[2] > thr:
        w.append("top")
    elif t[2] < -thr:
        w.append("bottom")
    if t[1] < -thr:
        w.append("front")
    elif t[1] > thr:
        w.append("back")
    if t[0] > thr:
        w.append("L")
    elif t[0] < -thr:
        w.append("R")
    return w


def role_of(pr, ext, axis):
    if pr == "sphere":
        return "ball"
    if pr in ("slab", "plane"):
        return "panel"
    s = np.sort(ext)[::-1]
    if pr == "box":
        if s[0] > 3 * s[1]:
            return "post" if abs(axis[2]) > 0.8 else "bar"
        return "block"
    if pr in ("cylinder", "capsule"):
        return "rod" if s[0] > 4 * s[1] else "drum"
    return {"cone": "cone", "torus": "ring", "lathe": "turned_body", "sweep": "tube"}.get(pr, "form")


def name_unique(names, base):
    if base not in names:
        return base
    i = 2
    while f"{base}_{i}" in names:
        i += 1
    return f"{base}_{i}"


# ------------------------------------------------------------------ topology + structure
def topology(m, qa_res=None):
    T, V = m.T, m.V
    nr, ar, ct = tri_geom(V, T)
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    k = np.sort(e, axis=1)
    key = k[:, 0].astype(np.int64) * (len(V) + 1) + k[:, 1]
    ue, cnt = np.unique(key, return_counts=True)
    used = np.zeros(len(V), bool)
    used[T.ravel()] = True
    sz = getattr(m, "src_psz", m.psz)
    out = dict(tris_total=int(m.src_tris), verts_total=int(m.src_verts),
               polys=dict(tris=int((sz == 3).sum()), quads=int((sz == 4).sum()), ngons=int((sz > 4).sum())),
               boundary_edges=int((cnt == 1).sum()), nonmanifold_edges=int((cnt > 2).sum()),
               loose_verts=int((~used).sum()) if not m.proxy else 0, degenerate_tris=int((ar < 1e-10).sum()))
    E = getattr(m, "src_E", m.E)
    if not m.proxy:
        val = np.bincount(E.ravel(), minlength=len(V))
        bnd = np.zeros(len(V), bool)
        uk = ue[cnt == 1]
        bnd[uk // (len(V) + 1)] = True
        bnd[uk % (len(V) + 1)] = True
        inter = used & ~bnd
        out["poles"] = dict(valence3=int((inter & (val == 3)).sum()), valence5=int((inter & (val == 5)).sum()),
                            valence6plus=int((inter & (val >= 6)).sum()))
    out["quad_pct"] = round(100 * (sz == 4).sum() / max(len(sz), 1), 1)
    po = sum(out["poles"].values()) if "poles" in out else None
    out["edge_flow_note"] = (f"{out['quad_pct']}% quads" + (f", {po} poles ({po / max(len(V), 1) * 1000:.1f}/1000 verts)" if po is not None else "")
                             + ("; mostly tris (scan/decimated?)" if out["quad_pct"] < 20 else ""))
    if qa_res:
        out["qa"] = qa_res
    return out


def genus_info(T, tris):
    sub = T[tris]
    verts, inv = np.unique(sub, return_inverse=True)
    sub = inv.reshape(-1, 3)
    e = np.concatenate([sub[:, [0, 1]], sub[:, [1, 2]], sub[:, [2, 0]]])
    k = np.sort(e, axis=1)
    key = k[:, 0].astype(np.int64) * (len(verts) + 1) + k[:, 1]
    ue, cnt = np.unique(key, return_counts=True)
    chi = len(verts) - len(ue) + len(sub)
    be = ue[cnt == 1]
    loops = 0
    if len(be):
        a, b = be // (len(verts) + 1), be % (len(verts) + 1)
        lab = components(len(verts), a, b)
        loops = len(np.unique(lab[np.unique(np.concatenate([a, b]))]))
    g = (2 - chi - loops) / 2
    return dict(boundary_loops=int(loops), genus=int(round(g)) if g >= 0 and abs(g - round(g)) < 1e-6 else None,
                closed=bool(loops == 0 and (cnt == 2).all()))


def curvature_stats(V, T, L, ar, nr):
    nv = len(V)
    vn = np.zeros((nv, 3))
    for k in range(3):
        np.add.at(vn, T[:, k], nr * ar[:, None])
    vn /= np.maximum(np.linalg.norm(vn, axis=1), 1e-18)[:, None]
    e = np.unique(np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1), axis=0)
    ln = np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1)
    ang = np.arccos(np.clip(np.einsum("ij,ij->i", vn[e[:, 0]], vn[e[:, 1]]), -1, 1))
    kk = ang / np.maximum(ln, 1e-9)
    kv = (np.bincount(e[:, 0], kk, minlength=nv) + np.bincount(e[:, 1], kk, minlength=nv)) / np.maximum(np.bincount(e.ravel(), minlength=nv), 1)
    va = np.zeros(nv)
    for k in range(3):
        np.add.at(va, T[:, k], ar / 3)
    kL = kv * L
    bins = [0, 0.5, 2, 5, 15, 1e9]
    names = ["flat(R>2L)", "gentle(R 0.5-2L)", "round(R 0.2-0.5L)", "tight(R 0.07-0.2L)", "sharp(R<0.07L)"]
    hist = [float(va[(kL >= bins[i]) & (kL < bins[i + 1])].sum() / max(va.sum(), 1e-12)) for i in range(5)]
    return dict(histogram={n: round(100 * h, 1) for n, h in zip(names, hist)}, flat_pct=round(100 * hist[0], 1),
                curved_pct=round(100 * (1 - hist[0] - hist[4]), 1), sharp_pct=round(100 * hist[4], 1))


# ------------------------------------------------------------------ main card
def _palette(n):
    out = []
    for i in range(n):
        h = (i * 0.61803) % 1.0
        s, v = (0.65, 0.95) if i % 2 == 0 else (0.45, 0.8)
        k = int(h * 6)
        f = h * 6 - k
        p, q, t = v * (1 - s), v * (1 - f * s), v * (1 - (1 - f) * s)
        out.append([(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][k % 6])
    return np.array(out)


def _dims_vec(p):
    pr = p["pick"] or "freeform"
    f = p["fits"].get(pr) or min(p["fits"].values(), key=lambda x: x["pct"])
    ext = p["obb"][2]
    if pr in ("box", "slab", "plane", "freeform"):
        return np.sort(ext)[::-1]
    if pr in ("cylinder", "capsule"):
        return np.array([f["r"], f["h"]])
    if pr == "cone":
        return np.array([f["r0"], f["r1"], f["h"]])
    if pr == "sphere":
        return np.array([f["r"]])
    if pr == "torus":
        return np.array([f["R"], f["r"]])
    if pr == "lathe":
        return np.array([f["h"], f["rmax"]])
    return np.array([f["h"], f["r"]])


def _matname(m, p):
    try:
        ms = m.mats[p["obj"]]
        return ms[p["mat"]] if p["mat"] < len(ms) else ""
    except Exception:
        return ""


def _prim_json(pr, f, p):
    ext = p["obb"][2]
    d = dict(type=pr, rms_mm=_r(f["rms"] * MM, 3), rms_pct=_r(f["pct"], 2))
    if pr in ("box", "slab", "plane"):
        d["size_mm"] = _r(np.sort(ext)[::-1] * MM, 1)
    elif pr in ("cylinder", "capsule"):
        d.update(r_mm=_r(f["r"] * MM, 1), h_mm=_r(f["h"] * MM, 1), axis=_r(f["axis"], 3))
    elif pr == "cone":
        d.update(r0_mm=_r(f["r0"] * MM, 1), r1_mm=_r(f["r1"] * MM, 1), h_mm=_r(f["h"] * MM, 1), axis=_r(f["axis"], 3))
    elif pr == "sphere":
        d.update(r_mm=_r(f["r"] * MM, 1), center_mm=_r(f["ctr"] * MM, 1))
    elif pr == "torus":
        d.update(R_mm=_r(f["R"] * MM, 1), r_mm=_r(f["r"] * MM, 1), axis=_r(f["axis"], 3))
    elif pr == "lathe":
        d.update(h_mm=_r(f["h"] * MM, 1), rmax_mm=_r(f["rmax"] * MM, 1), axis=_r(f["axis"], 3), hollow=f["hollow"],
                 profile_mm=_r(f["profile"] * MM, 1))
    elif pr == "sweep":
        d.update(h_mm=_r(f["h"] * MM, 1), r_mm=_r(f["r"] * MM, 1), r_range_mm=_r([f["r_min"] * MM, f["r_max"] * MM], 1),
                 bend_mm=_r(f["bend"] * MM, 1))
        if f.get("cen") is not None:   # extra keys only: spline control points + radius profile (backward compatible)
            ci_ = np.unique(np.linspace(0, len(f["cen"]) - 1, 8).round().astype(int))
            d["centreline_mm"] = _r(f["cen"][ci_] * MM, 1)
            d["radius_profile_mm"] = _r(f["rad"][ci_] * MM, 1)
            cz_ = f["cen"][np.argsort(f["cen"][:, 2])]
            dxy_ = np.linalg.norm(cz_[:, :2] - cz_[0, :2], axis=1)
            # lean_mm: sideways drift of the centreline from the vertical through its lower end (what a modeller calls "the bend");
            # bend_mm (above): curvature = max deviation from the straight chord
            d["lean_mm"] = _r(float(dxy_.max()) * MM, 1)
    else:
        d["size_mm"] = _r(np.sort(ext)[::-1] * MM, 1)
        d["note"] = "no primitive fits; closest: %s" % min(p["fits"].items(), key=lambda kv: kv[1]["pct"])[0]
    return d


def lateral_appendages(V, T, tris, lab, info, frac=0.72, min_tris=0.015):
    """Convex lateral protrusions (ears, wings, horns): triangles beyond `frac` of the half-width on each X side become their own
    segment, so a symmetric shell always yields a mirrored pair (the Reeb split alone finds only one side of an ear pair)."""
    cx = V[T[tris]][:, :, 0].mean(1)
    lo_, hi_ = float(cx.min()), float(cx.max())
    mid, half = (lo_ + hi_) / 2, (hi_ - lo_) / 2
    lab = np.array(lab)
    info = list(info)
    for s in (1, -1):
        m = s * (cx - mid) > frac * half
        if m.sum() >= min_tris * len(tris):
            lab[m] = len(info)
            info.append(dict(info[0], role=None, parent=None))
    # drop segments emptied by the override, renumber densely
    used = np.unique(lab)
    remap = {int(u): k for k, u in enumerate(used)}
    lab = np.array([remap[int(x)] for x in lab]) if len(used) != lab.max() + 1 else lab
    return lab, [info[int(u)] for u in used]


def face_features(V, T, tris, lab, info, min_tris=0.012):
    """Generic head/face parts by concavity: eye sockets (L/R, +X = L) = the strongest concave patches on the upper front half, off-centre;
    muzzle = the low central front block.  Front = -Y.  Segments get info['tag']; returns (lab, info) renumbered densely."""
    Tl = T[tris]
    P = V[Tl]
    c = P.mean(1)
    lo_, hi_ = c.min(0), c.max(0)
    mid, ext = (lo_ + hi_) / 2, np.maximum(hi_ - lo_, 1e-9)
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    vid, inv = np.unique(Tl, return_inverse=True)
    inv = inv.reshape(-1, 3)
    vn = np.zeros((len(vid), 3))
    for k in range(3):
        np.add.at(vn, inv[:, k], n)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    vp = V[vid]
    acc, cnt = np.zeros_like(vp), np.zeros(len(vid))
    for a, b in ((0, 1), (1, 2), (2, 0)):
        for i, j in ((a, b), (b, a)):
            np.add.at(acc, inv[:, i], vp[inv[:, j]])
            np.add.at(cnt, inv[:, i], 1)
    hv = ((acc / cnt[:, None] - vp) * vn).sum(1)        # > 0: neighbours lie outside the surface = concave
    for _ in range(3):                                   # smooth over the edge graph
        sm, sc = hv.copy(), np.ones(len(vid))
        for a, b in ((0, 1), (1, 2), (2, 0)):
            for i, j in ((a, b), (b, a)):
                np.add.at(sm, inv[:, i], hv[inv[:, j]])
                np.add.at(sc, inv[:, i], 1)
        hv = sm / sc
    ht = hv[inv].mean(1)
    xr, yr, zr = (c[:, 0] - mid[0]) / ext[0], (c[:, 1] - mid[1]) / ext[1], (c[:, 2] - lo_[2]) / ext[2]
    lab = np.array(lab)
    info = list(info)
    t1, t2 = body_seg.tri_pairs(Tl)
    zone = (yr < -0.05) & (zr > 0.4) & (np.abs(xr) > 0.06) & (np.abs(xr) < 0.42)
    thr = np.percentile(ht[zone], 88) if zone.sum() > 50 else np.inf
    cand = zone & (ht > max(thr, 1e-9))
    for s, tag in ((1, "eye_socket_L"), (-1, "eye_socket_R")):
        m = cand & (s * xr > 0)
        if m.sum() < min_tris * len(tris):
            continue
        ok = m[t1] & m[t2]
        comp = body_seg.components(len(tris), t1[ok], t2[ok])
        comp = np.where(m, comp, -1)
        cs = np.bincount(comp[m])
        keep = comp == int(np.argmax(cs))
        if keep.sum() >= min_tris * len(tris):
            lab[keep] = len(info)
            info.append(dict(info[0], role=None, parent=None, tag=tag))
    mz = (yr < -0.22) & (zr < 0.5) & (np.abs(xr) < 0.25) & ~np.isin(lab, [i for i, d in enumerate(info) if d.get("tag")])
    if mz.sum() >= 0.03 * len(tris) and not any(d.get("tag") == "muzzle" for d in info):
        lab[mz] = len(info)
        info.append(dict(info[0], role=None, parent=None, tag="muzzle"))
    used = np.unique(lab)
    remap = {int(u): k for k, u in enumerate(used)}
    return np.array([remap[int(x)] for x in lab]), [info[int(u)] for u in used]


def organic_role(p, par, ext):
    """Name of a generic organic segment from its place in the parent shell + convex appendage test; None = fall back to position words.
    ear: reaches the shell's lateral extreme, is off-centre and flat  (-> ear_L / ear_R);  core: the biggest, central segment;
    muzzle: small, low, in front of the core;  brow: front, upper."""
    pc = (par["bmin"] + par["bmax"]) / 2
    pw = par["bmax"] - par["bmin"]
    xr = (p["centroid"][0] - pc[0]) / max(pw[0], 1e-9)
    zr = (p["centroid"][2] - par["bmin"][2]) / max(pw[2], 1e-9)
    yr = (p["centroid"][1] - pc[1]) / max(pw[1], 1e-9)
    reach = max(abs(p["bmax"][0] - pc[0]), abs(p["bmin"][0] - pc[0])) / max(pw[0] / 2, 1e-9)
    se = np.sort(ext)[::-1]
    flat = se[2] / max(se[0], 1e-9)
    if abs(xr) > 0.2 and reach > 0.9 and flat < 0.8:
        return "ear" + ("_L" if xr > 0 else "_R")
    if abs(xr) > 0.2 and reach > 0.9:
        return "side_lobe" + ("_L" if xr > 0 else "_R")
    if yr < -0.12 and zr < 0.45:
        return "muzzle"
    if yr < -0.12 and zr >= 0.55:
        return "brow"
    return None


def build_card(objs, name=None, qa=True, deep=False, qa_names=None, max_tris=150000):
    tm = {}
    t0 = time.time()

    def lap(k):
        nonlocal t0
        tm[k] = round(time.time() - t0, 2)
        t0 = time.time()
    m = extract(objs)
    lap("extract")
    if len(m.T) > max_tris:
        diag = float(np.linalg.norm(m.V.max(0) - m.V.min(0)))
        m = proxy_mesh(m, diag / 330)
        lap("proxy")
    V, T = m.V, m.T
    uv = np.unique(T)
    lo, hi = V[uv].min(0), V[uv].max(0)
    size = hi - lo
    Lm = float(np.linalg.norm(size))
    nr, ar, ct = tri_geom(V, T)
    rng = np.random.default_rng(0)
    warnings = []

    def same(t1, t2):
        return (m.tobj[t1] == m.tobj[t2]) & (m.tmat[t1] == m.tmat[t2])
    lab = split_by_adjacency(T, np.arange(len(T)), same)
    nsh = int(lab.max()) + 1
    area_sh = np.bincount(lab, ar, minlength=nsh)
    order = np.argsort(-area_sh)
    shells = [int(i) for i in order if area_sh[i] >= 0.0002 * ar.sum()][:120]
    if nsh - len(shells):
        warnings.append(f"{nsh - len(shells)} tiny shells (<0.02% area) ignored")
    a_, b_, c_ = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    sh_vol = np.bincount(lab, np.einsum("ij,ij->i", a_, np.cross(b_, c_)) / 6, minlength=nsh)
    # global edge adjacency (tri pairs) with dihedral angle + concavity
    t1, t2, ev = tri_adjacency(T)
    ang = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", nr[t1], nr[t2]), -1, 1)))
    eln = np.linalg.norm(V[ev[:, 0]] - V[ev[:, 1]], axis=1)
    mid = (V[ev[:, 0]] + V[ev[:, 1]]) / 2
    conc = np.einsum("ij,ij->i", ct[t2] - mid, nr[t1]) > 1e-7
    lap("shells")
    parts = []

    def add_part(tris, kind, shell, parent=None):
        S, N = sample_surface(V, T, tris, int(np.clip(len(tris) * 8, 400, 30000 if kind == "shell" else 8000)), rng)
        Pv = V[np.unique(T[tris])]
        pick, fits, ob = fit_part(S, N, float(np.ptp(S, axis=0).max()) or 1e-6,
                                lite=(kind == "segment" and parent is not None and not parts[parent].get("hum_named")))
        a = float(ar[tris].sum())
        parts.append(dict(tris=tris, kind=kind, shell=shell, S=S, N=N, pick=pick, fits=fits, obb=ob, parent=parent, area=a,
                          centroid=(ct[tris] * ar[tris, None]).sum(0) / max(a, 1e-18), bmin=Pv.min(0), bmax=Pv.max(0),
                          obj=int(m.tobj[tris[0]]), mat=int(m.tmat[tris[0]]), children=[], seg_role=None, seg_parent=None))
        return len(parts) - 1
    for s in shells:
        tris = np.nonzero(lab == s)[0]
        p = parts[add_part(tris, "shell", s)]
        p["vol"] = float(abs(sh_vol[s]))
        p["flipped"] = bool(sh_vol[s] < 0)
        p.update(genus_info(T, tris))
    lap("fit_shells")
    humanoid = False
    for pi in range(len(parts)):
        p = parts[pi]
        if p["pick"] is not None or len(p["tris"]) < 400 or p["parent"] is not None:
            continue
        tris = p["tris"]
        inp = np.zeros(len(T), bool)
        inp[tris] = True
        e_in = inp[t1] & inp[t2]
        hard_frac = float(eln[e_in & (ang > 35)].sum() / max(eln[e_in].sum(), 1e-12))
        sub = None
        hum_res = None
        if len(tris) >= 3000 and size[2] >= 0.8 * max(size[0], 1e-9) * 0.5:
            t_h = time.time()
            try:
                hum_res = body_seg.humanoid_segments(V, T, tris, lo, hi, debug=bool(os.environ.get("MC_DEBUG")))
            except Exception as e:  # never let the skeleton path kill the card
                warnings.append(f"humanoid segmentation failed: {e}")
            tm["humanoid_try"] = round(tm.get("humanoid_try", 0) + time.time() - t_h, 2)
        if hum_res is not None:
            sub = ("segment", hum_res[0], np.arange(len(hum_res[1])), hum_res[1])
            p["hum_extra"] = hum_res[2]
            p["hum_named"] = True
        elif hard_frac > 0.04:
            def al(a, b):
                return np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", nr[a], nr[b]), -1, 1))) < 35
            lb = split_by_adjacency(T, tris, al)
            na = np.bincount(lb, ar[tris])
            big = np.nonzero(na > 0.03 * na.sum())[0]
            if 2 <= len(big) <= 12:
                sub = ("crease", lb, big, None)
        if sub is None:
            r = reeb_segments(V, T, tris, max_seg=3, merge=0.05)
            if r is not None:
                rl = body_seg.keep_largest(T[tris], body_seg.smooth_tri_labels(T[tris], np.asarray(r[0]), 4))
                rl, inf2 = lateral_appendages(V, T, tris, rl, r[1])
                rl, inf2 = face_features(V, T, tris, rl, inf2)
                sub = ("segment", rl, np.arange(len(inf2)), inf2)
        if sub is None:
            continue
        kind, lb, big, info = sub
        ids = {}
        for g in big:
            tr = tris[lb == g]
            if len(tr) >= 20:
                ids[int(g)] = add_part(tr, kind, p["shell"], parent=pi)
        p["children"] = list(ids.values())
        if kind == "segment":
            if p.get("hum_named"):
                hn = {g: info[g]["role"] for g in ids}
                p["seg_role"] = "body"
            else:
                hn = humanoid_names(info, lo, hi)
            humanoid = humanoid or hn is not None
            for g, ci in ids.items():
                parts[ci]["seg_role"] = hn.get(g) if hn else None
                parts[ci]["org_tag"] = info[g].get("tag")
                par = info[g]["parent"]
                parts[ci]["seg_parent"] = ids.get(par) if par is not None else None
    lap("split")
    names = set()
    ordp = sorted(range(len(parts)), key=lambda i: -parts[i]["area"])
    for i in ordp:
        p = parts[i]
        ctr, R, ext = p["obb"]
        pr = p["pick"] or "freeform"
        org = None
        if not p["seg_role"] and p["kind"] == "segment" and p["parent"] is not None:
            par_ = parts[p["parent"]]
            sibs = par_["children"]
            org = p.get("org_tag") or ("core" if i == max(sibs, key=lambda c: parts[c]["area"]) else organic_role(p, par_, ext))
        if p["seg_role"]:
            base = p["seg_role"]
        elif org:
            base = org
        else:
            role = role_of(pr, ext, R[:, 0]) if pr != "freeform" else {"crease": "patch", "segment": "segment"}.get(p["kind"], "form")
            base = "_".join([role] + side_words(p["centroid"], lo, hi)) if len(parts) > 1 else role
            if p["kind"] == "shell" and i == ordp[0] and len(shells) > 1 and pr in ("box", "lathe", "freeform", "cylinder"):
                base = "body" if pr != "lathe" else "body_lathe"
        p["name"] = name_unique(names, base)
        names.add(p["name"])
    seq = sorted([i for i, p in enumerate(parts) if p["parent"] is None], key=lambda i: -parts[i]["area"])
    final = []
    for i in seq:
        final.append(i)
        final += sorted(parts[i]["children"], key=lambda c: -parts[c]["area"])
    num = {pi: k + 1 for k, pi in enumerate(final)}
    lap("naming")
    bvh = BVHTree.FromPolygons([tuple(v) for v in V.tolist()], [tuple(t) for t in T.tolist()], epsilon=0.0)
    lap("bvh")
    for p in parts:
        S, N = p["S"], p["N"]
        th = []
        for j in range(0, len(S), max(1, len(S) // 100)):
            h = bvh.ray_cast(tuple(S[j] - N[j] * 1e-5), tuple(-N[j]))
            if h[0] is not None:
                th.append(h[3])
        p["thick"] = (float(np.min(th)), float(np.median(th)), float(np.max(th))) if len(th) > 5 else None
        tris = p["tris"]
        inp = np.zeros(len(T), bool)
        inp[tris] = True
        e_in = inp[t1] & inp[t2]
        cc = e_in & conc & (ang > 25)
        p["grooves"] = []
        if cc.sum() > 3:
            a, b = ev[cc, 0], ev[cc, 1]
            lbl = components(len(V), a, b)
            _, ci = np.unique(lbl[a], return_inverse=True)
            cl = np.bincount(ci.ravel(), eln[cc])
            p["grooves"] = [round(float(x) * MM, 1) for x in sorted(cl, reverse=True)[:5] if x > 0.03 * Lm]
        if p["pick"] in ("box", "slab"):
            ctr, R, ext = p["obb"]
            ch = (np.abs(nr[tris] @ R)).max(1) < 0.9
            if ch.sum() >= 8:
                tt = T[tris[ch]]
                A, B, C = V[tt[:, 0]], V[tt[:, 1]], V[tt[:, 2]]
                ls = np.stack([np.linalg.norm(B - A, axis=1), np.linalg.norm(C - B, axis=1), np.linalg.norm(A - C, axis=1)], 1)
                hmin = (2 * ar[tris[ch]][:, None] / np.maximum(ls, 1e-12)).min(1)
                wv = float(np.median(hmin))
                p["bevel"] = dict(chamfer_width_mm=_r(wv * MM, 2), offset_mm=_r(wv * MM / math.sqrt(2), 2), faces=int(ch.sum()))
    lap("details")
    symm = []
    Sg, _ = sample_surface(V, T, np.arange(len(T)), 3000, rng)
    cen_bb = (lo + hi) / 2
    cen_ct = (ct * ar[:, None]).sum(0) / ar.sum()
    for ax, nm in enumerate("XYZ"):
        best = None
        for lbl, c in (("bbox", cen_bb), ("centroid", cen_ct)):
            Q = Sg.copy()
            Q[:, ax] = 2 * c[ax] - Q[:, ax]
            d = np.array([(bvh.find_nearest(tuple(q))[3] or 0.0) for q in Q])
            cand = dict(axis=nm, plane_at_mm=_r(c[ax] * MM, 1), centre=lbl, rms_mm=_r(float(np.sqrt(np.mean(d ** 2))) * MM, 2),
                        p95_mm=_r(float(np.percentile(d, 95)) * MM, 2), max_mm=_r(float(d.max()) * MM, 2))
            if best is None or cand["rms_mm"] < best["rms_mm"]:
                best = cand
        best["symmetric"] = bool(best["p95_mm"] < 0.01 * Lm * MM)
        symm.append(best)
    lap("symmetry")
    reps, done = [], set()
    pd = {i: (parts[i]["pick"] or "freeform", _dims_vec(parts[i])) for i in range(len(parts))}
    for a in range(len(parts)):
        if a in done or parts[a]["children"] or parts[a]["pick"] is None:
            continue
        grp = [a]
        for b in range(a + 1, len(parts)):
            if b in done or parts[b]["children"]:
                continue
            (ta, da), (tb, db) = pd[a], pd[b]
            if ta == tb and len(da) == len(db) and np.all(np.abs(da - db) <= np.maximum(0.015 * np.maximum(da, db), 0.001)):
                grp.append(b)
        if len(grp) > 1:
            done.update(grp)
            reps.append(dict(count=len(grp), prim=pd[a][0], dims_mm=_r(pd[a][1] * MM, 1), parts=[num[g] for g in grp],
                             centers_mm=[_r(parts[g]["centroid"] * MM, 1) for g in grp]))
    reps.sort(key=lambda r: -r["count"])
    lap("repeats")
    shape_lang = curvature_stats(V, T, float(size.max()), ar, nr)
    allth = [p["thick"] for p in parts if p["thick"]]
    if allth:
        shape_lang["thickness_mm"] = dict(min=_r(min(x[0] for x in allth) * MM, 2), median=_r(float(np.median([x[1] for x in allth])) * MM, 2),
                                          max=_r(max(x[2] for x in allth) * MM, 1))
    lap("shape_language")
    qa_res = None
    if qa and qa_names and m.src_tris <= 400000:
        try:
            import qa_check
            r = qa_check.run(objects=qa_names, profile="game")
            qa_res = dict(passed=bool(r.get("pass", r.get("passed"))), errors=[str(x)[:120] for x in (r.get("errors") or [])[:5]],
                          warnings=[str(x)[:120] for x in (r.get("warnings") or [])[:5]])
        except Exception as ex:
            qa_res = dict(error=f"{type(ex).__name__}: {str(ex)[:100]}")
        lap("qa_check")
    topo = topology(m, qa_res)
    topo["flipped_shells"] = [num[i] for i, p in enumerate(parts) if p.get("flipped")]
    if topo["flipped_shells"]:
        warnings.append(f"flipped normals on parts {topo['flipped_shells']}")
    if topo["nonmanifold_edges"]:
        warnings.append(f"{topo['nonmanifold_edges']} non-manifold edges (shared by >2 tris)")
    lap("topology")
    out_parts = []
    for pi in final:
        p = parts[pi]
        ctr, R, ext = p["obb"]
        pr = p["pick"] or "freeform"
        f = p["fits"].get(pr) or min(p["fits"].values(), key=lambda x: x["pct"])
        prim = _prim_json(pr, f, p)
        prim["alternatives"] = [dict(type=k, rms_pct=_r(v, 2)) for k, v in
                                sorted(((k, v["pct"]) for k, v in p["fits"].items() if k != pr), key=lambda x: x[1])[:3]]
        jp = dict(id=num[pi], name=p["name"], parent=num.get(p["seg_parent"] if p["seg_parent"] is not None else p["parent"]),
                  kind=p["kind"], tris=int(len(p["tris"])),
                  bbox_mm=dict(min=_r(p["bmin"] * MM, 1), max=_r(p["bmax"] * MM, 1), size=_r((p["bmax"] - p["bmin"]) * MM, 1)),
                  centroid_mm=_r(p["centroid"] * MM, 1), area_cm2=_r(p["area"] * 1e4, 1),
                  volume_cm3=_r(p["vol"] * 1e6, 1) if p.get("vol") and p.get("closed") else None,
                  obb=dict(center_mm=_r(ctr * MM, 1), size_mm=_r(ext * MM, 1), axes=_r(R.T, 3)),
                  material=_matname(m, p), prim=prim)
        if p["kind"] == "segment" and p.get("seg_role") and len(p["S"]) > 50:
            sp_ = p["seg_parent"]
            up_ = (p["centroid"] - parts[sp_]["centroid"]) if sp_ is not None else np.array([0.0, 0.0, 1.0])
            if p["seg_role"] in ("pelvis", "abdomen", "chest", "head", "neck"):
                up_ = np.array([0.0, 0.0, 1.0])
            if p["seg_role"].startswith(("thigh", "shin")):
                up_ = np.array([0.0, 0.0, -1.0])      # proximal (hip) -> distal (floor)
            try:
                jp["sections"] = body_seg.section_metrics(p["S"], ctr, R, up_)
            except Exception:
                pass
        if p["kind"] == "shell":
            jp["genus"], jp["boundary_loops"], jp["closed"] = p.get("genus"), p.get("boundary_loops"), p.get("closed")
        if p["thick"]:
            jp["thickness_mm"] = dict(min=_r(p["thick"][0] * MM, 2), median=_r(p["thick"][1] * MM, 2), max=_r(p["thick"][2] * MM, 1))
        if p.get("bevel"):
            jp["bevel"] = p["bevel"]
        if p["grooves"]:
            jp["grooves_len_mm"] = p["grooves"]
        out_parts.append(jp)
    proportions = None
    if humanoid:
        byn = {pp["name"]: pp for pp in out_parts}
        Hh = float(size[2]) * MM
        hd = byn.get("head")
        fmt = lambda k: byn[k]["sections"]["length_mm"] if k in byn and "sections" in byn[k] else None
        arm = [fmt(k + "_L") for k in ("upper_arm", "forearm", "hand")]
        leg = [fmt(k + "_L") for k in ("thigh", "shin", "foot")]
        proportions = dict(height_mm=_r(Hh, 1), arm_span_over_height=_r((2 * sum(arm) + byn["chest"]["bbox_mm"]["size"][0] if float(size[0]) * MM < 0.85 * Hh and all(arm) and "chest" in byn else float(size[0]) * MM) / Hh, 3),  # A / mild pose: arm chain + shoulder width, not the bbox
                           head_heights=_r(Hh / hd["bbox_mm"]["size"][2], 2) if hd else None,
                           head_plus_neck_over_height=_r((byn["head"]["bbox_mm"]["size"][2] + byn["neck"]["bbox_mm"]["size"][2]) / Hh, 3) if hd and "neck" in byn else None,
                           arm_len_over_height=_r(sum(arm) / Hh, 3) if all(arm) else None,
                           leg_len_over_height=_r(sum(leg[:2]) / Hh, 3) if all(leg[:2]) else None,
                           upper_arm_mm=arm[0], forearm_mm=arm[1], hand_mm=arm[2], thigh_mm=leg[0], shin_mm=leg[1], foot_mm=leg[2],
                           joints_mm=next((p_.get("hum_extra", {}).get("joints_mm") for p_ in parts if p_.get("hum_extra")), None))
    holes = [dict(part=num[i], name=parts[i]["name"], genus=parts[i]["genus"], boundary_loops=parts[i]["boundary_loops"])
             for i in final if parts[i]["kind"] == "shell" and ((parts[i].get("genus") or 0) > 0 or parts[i].get("boundary_loops", 0) > 0)]
    bev = [pp["bevel"]["offset_mm"] for pp in out_parts if pp.get("bevel")]
    card = dict(schema="model_card/1", name=name or "+".join(m.names)[:40], units="mm", objects=m.names,
                bbox_mm=dict(min=_r(lo * MM, 1), max=_r(hi * MM, 1), size=_r(size * MM, 1)), proxy=m.proxy, humanoid=humanoid,
                parts=out_parts, repeated=reps,
                structure=dict(symmetry=symm, holes=holes,
                               bevel=dict(parts=len(bev), offset_mm_median=_r(float(np.median(bev)), 2)) if bev else None,
                               grooves=[dict(part=pp["id"], lengths_mm=pp["grooves_len_mm"]) for pp in out_parts if pp.get("grooves_len_mm")],
                               shape_language=shape_lang),
                topology=topo, warnings=warnings)
    if proportions:
        card["proportions"] = proportions
    if deep:
        try:
            import shape_scan as ss
            r = ss.run(cmd="scan", object=objs[0].name)
            card["deep"] = {k: v for k, v in r.items() if isinstance(v, (int, float, str, list, dict))}
        except Exception as ex:
            card["deep"] = dict(error=f"{type(ex).__name__}: {str(ex)[:100]}")
        lap("deep")
    card["_internal"] = dict(parts=parts, final=final, num=num, V=V, T=T, lo=lo, hi=hi)
    card["timings_s"] = tm
    return card


# ------------------------------------------------------------------ markdown
def prim_text(pt):
    t = pt["type"]
    if t in ("box", "slab", "plane", "freeform"):
        return f"{t} " + "x".join(f"{v:g}" for v in pt["size_mm"])
    if t in ("cylinder", "capsule"):
        return f"{t} r{pt['r_mm']:g} h{pt['h_mm']:g}"
    if t == "cone":
        return f"cone r{pt['r0_mm']:g}->{pt['r1_mm']:g} h{pt['h_mm']:g}"
    if t == "sphere":
        return f"sphere r{pt['r_mm']:g}"
    if t == "torus":
        return f"torus R{pt['R_mm']:g} r{pt['r_mm']:g}"
    if t == "lathe":
        return f"lathe h{pt['h_mm']:g} rmax{pt['rmax_mm']:g}" + (" hollow" if pt.get("hollow") else "")
    if t == "sweep":
        return f"tube h{pt['h_mm']:g} r{pt['r_mm']:g} bend{pt['bend_mm']:g}" + (f" lean{pt['lean_mm']:g}" if pt.get("lean_mm") else "")
    return t


def card_md(c, maxlines=60):
    L = []
    b = c["bbox_mm"]["size"]
    tp = c["topology"]
    L.append(f"# Card: {c['name']}  ({b[0]:g} x {b[1]:g} x {b[2]:g} mm, X x Y x Z)")
    kinds = {}
    for p in c["parts"]:
        kinds[p["prim"]["type"]] = kinds.get(p["prim"]["type"], 0) + 1
    L.append(f"{tp['tris_total']} tris{' (analysed on a clustered proxy)' if c['proxy'] else ''}; {len(c['parts'])} parts: "
             + ", ".join(f"{v} {k}" for k, v in sorted(kinds.items(), key=lambda x: -x[1])) + ".")
    sy = [s for s in c["structure"]["symmetry"] if s["symmetric"]]
    L.append("Symmetry: " + (", ".join(f"{s['axis']}" for s in sy) if sy else "none within 1% of size") + "  | "
             + ", ".join(f"{s['axis']} rms {s['rms_mm']:g}/max {s['max_mm']:g} mm" for s in c["structure"]["symmetry"]))
    L.append("")
    if c["repeated"]:
        L.append("## Built from (repeated elements)")
        for r in c["repeated"][:6]:
            L.append(f"- {r['count']}x {r['prim']} {'x'.join(f'{v:g}' for v in r['dims_mm'])} mm  parts #{','.join(map(str, r['parts'][:8]))}")
        L.append("")
    L.append("## Parts (largest first)  id name | primitive mm | centroid mm | fit error")
    room = maxlines - len(L) - 12
    shown = c["parts"][:max(6, room)]
    for p in shown:
        pt = p["prim"]
        extra = ""
        if p.get("bevel"):
            extra += f" bevel {p['bevel']['offset_mm']:g}"
        if p.get("genus"):
            extra += f" genus {p['genus']}"
        if p.get("thickness_mm") and p["kind"] == "shell" and pt["type"] in ("lathe", "freeform", "sweep"):
            extra += f" wall {p['thickness_mm']['median']:g}"
        sec = p.get("sections")
        if sec and sec.get("mid"):
            extra += f" | len {sec['length_mm']:g} mid {sec['mid']['width_mm']:g}x{sec['mid']['depth_mm']:g} circ {sec['mid']['circ_mm']:g}"
        L.append(f"{'  ' if p['parent'] is not None else ''}{p['id']} {p['name']} | {prim_text(pt)} | "
                 f"{','.join(f'{v:g}' for v in p['centroid_mm'])} | {pt['rms_mm']:g}mm {pt['rms_pct']:g}%{extra}")
    pr_ = c.get("proportions")
    if pr_:
        L.append(f"Proportions: H {pr_['height_mm']:g} mm, {pr_['head_heights']:g} heads, arm span/H {pr_['arm_span_over_height']:g}, "
                 f"arm/H {pr_['arm_len_over_height']}, leg/H {pr_['leg_len_over_height']}; "
                 f"upper arm {pr_['upper_arm_mm']} forearm {pr_['forearm_mm']} hand {pr_['hand_mm']} thigh {pr_['thigh_mm']} shin {pr_['shin_mm']} foot {pr_['foot_mm']} mm")
    if len(c["parts"]) > len(shown):
        L.append(f"... +{len(c['parts']) - len(shown)} smaller parts (see card.json)")
    L.append("")
    st = c["structure"]
    sl = st["shape_language"]
    L.append("## Structure")
    L.append(f"- Shape: flat {sl['flat_pct']}% / curved {sl['curved_pct']}% / sharp {sl['sharp_pct']}%"
             + (f"; thickness min {sl['thickness_mm']['min']:g} med {sl['thickness_mm']['median']:g} max {sl['thickness_mm']['max']:g} mm"
                if "thickness_mm" in sl else ""))
    if st["bevel"]:
        L.append(f"- Bevels: {st['bevel']['parts']} parts, median offset {st['bevel']['offset_mm_median']:g} mm")
    L.append("- Holes: " + (", ".join(f"#{h['part']} genus {h['genus']}/{h['boundary_loops']} open loops" for h in st["holes"][:5])
                            if st["holes"] else "none (all shells closed, genus 0)"))
    if st["grooves"]:
        L.append("- Grooves/panel lines: " + "; ".join(f"#{g['part']} {g['lengths_mm'][:3]} mm" for g in st["grooves"][:4]))
    L.append("## Topology")
    po = tp.get("poles")
    pl = tp["polys"]
    L.append(f"- {tp['edge_flow_note']}" + (f"; poles v3 {po['valence3']} / v5 {po['valence5']} / v6+ {po['valence6plus']}" if po else "")
             + f"; tris/quads/ngons {pl['tris']}/{pl['quads']}/{pl['ngons']}")
    L.append(f"- boundary edges {tp['boundary_edges']}, non-manifold {tp['nonmanifold_edges']}, loose verts {tp['loose_verts']}, "
             f"degenerate {tp['degenerate_tris']}, flipped shells {tp['flipped_shells'] or 'none'}")
    q = tp.get("qa")
    if q:
        L.append("- qa_check: " + (f"{'PASS' if q.get('passed') else 'FAIL'} {'; '.join(q.get('errors', [])[:2])}" if "passed" in q else q.get("error", "")))
    for w in c["warnings"][:3]:
        L.append(f"- WARN {w}")
    L.append(f"_timings s: {c['timings_s']}_")
    return "\n".join(L[:maxlines])


# ------------------------------------------------------------------ sheet
def draw_text(img, text, x, y, color=(0, 0, 0), scale=2):
    import review_shots as rs
    h, w, _ = img.shape
    for i, ch in enumerate(text):
        g = rs._glyph(ch)
        for r in range(7):
            for bb in range(5):
                if g[r][bb] if not isinstance(g[r], int) else (g[r] >> (4 - bb)) & 1:
                    yy, xx = y + r * scale, x + (i * 6 + bb) * scale
                    if 0 <= yy < h - scale and 0 <= xx < w - scale:
                        img[yy:yy + scale, xx:xx + scale] = color


def draw_poly(img, P2, color):
    h, w, _ = img.shape
    for i in range(len(P2) - 1):
        a, b = P2[i], P2[i + 1]
        n = int(max(abs(b - a).max(), 1)) + 1
        pts = a + (b - a) * np.linspace(0, 1, n)[:, None]
        x, y = pts[:, 0].astype(int), pts[:, 1].astype(int)
        ok = (x >= 0) & (x < w) & (y >= 0) & (y < h)
        img[y[ok], x[ok]] = color


def render_sheet(card, path, panel=480):
    import shape_scan as ss
    I = card["_internal"]
    parts, final, num, V, T = I["parts"], I["final"], I["num"], I["V"], I["T"]
    lo, hi = I["lo"], I["hi"]
    leaves = [i for i in final if not parts[i]["children"]]
    cols = _palette(len(final))
    colof = {pi: cols[k] for k, pi in enumerate(final)}
    P, Nn, C, ID, KK_l = [], [], [], [], []
    rng = np.random.default_rng(3)
    tot = sum(parts[i]["area"] for i in leaves)
    sc = panel / (float((hi - lo).max()) * 1.12)
    for i in leaves:
        nsm = int(np.clip(120000 * parts[i]["area"] / tot, 300, 60000))
        S, N = sample_surface(V, T, parts[i]["tris"], nsm, rng)
        KK_l.append(np.full(len(S), int(np.clip(np.ceil(0.8 * np.sqrt(parts[i]["area"] / len(S)) * sc), 1, 3))))
        P.append(S)
        Nn.append(N)
        C.append(np.tile(colof[i], (len(S), 1)))
        ID.append(np.full(len(S), num[i]))
    P, Nn, C, ID, KK = map(np.concatenate, (P, Nn, C, ID, KK_l))
    cen = (lo + hi) / 2
    sc = panel / (float((hi - lo).max()) * 1.12)
    views = [("FRONT", np.array([1, 0, 0.0]), np.array([0, 0, 1.0]), np.array([0, -1.0, 0])),
             ("SIDE", np.array([0, 1, 0.0]), np.array([0, 0, 1.0]), np.array([1.0, 0, 0])),
             ("TOP", np.array([1, 0, 0.0]), np.array([0, 1, 0.0]), np.array([0, 0, 1.0]))]
    pan = []
    for vn, ru, uu, cam in views:
        img = np.full((panel, panel, 3), 0.93)

        def prj(X):
            q = X - cen
            return np.stack([panel / 2 + (q @ ru) * sc, panel / 2 - (q @ uu) * sc], 1)
        q = prj(P)
        dep = (P - cen) @ cam
        sh = 0.45 + 0.55 * np.abs(Nn @ _unit(cam + 0.5 * uu + 0.35 * ru))
        idb = np.zeros((panel, panel), np.int32)
        # adaptive splat (radius from sample spacing) + deterministic nearest-wins z-buffer
        zb = np.full(panel * panel, np.inf)
        fimg, fid = img.reshape(-1, 3), idb.reshape(-1)
        far = np.argsort(-dep, kind="stable")          # far -> near: last write (nearest) wins
        qx, qy = q[far, 0].astype(int), q[far, 1].astype(int)
        dpf, colf, idf, kf = dep[far], C[far] * sh[far, None], ID[far], KK[far]
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                m = (kf >= max(abs(dx), abs(dy)))
                if not m.any():
                    continue
                px = np.clip(qy[m] + dy, 0, panel - 1) * panel + np.clip(qx[m] + dx, 0, panel - 1)
                dd = dpf[m]
                w = dd < zb[px]
                px, dd = px[w], dd[w]
                zb[px] = dd
                fimg[px] = colf[m][w]
                fid[px] = idf[m][w]
        for pi in leaves:
            f = parts[pi]["fits"].get(parts[pi]["pick"]) if parts[pi]["pick"] else None
            for pl in (f["wire"] if f and f["pct"] <= OK_PCT else []):   # wireframes only for trustworthy fits (<= 2 %)
                draw_poly(img, prj(pl), (0.05, 0.05, 0.05))
        for pi in leaves[:40]:
            cp = prj(parts[pi]["centroid"][None])[0]
            xi, yi = int(cp[0]), int(cp[1])
            if 12 <= xi < panel - 12 and 12 <= yi < panel - 12 and (idb[yi - 5:yi + 6, xi - 5:xi + 6] == num[pi]).any():
                ss.draw_pin(img, xi, yi, num[pi], colof[pi], rad=9)
        draw_text(img, vn, 6, 6, (0, 0, 0), 2)
        pan.append(img)
    lg = np.full((panel, panel, 3), 1.0)
    draw_text(lg, card["name"][:34], 8, 6, (0, 0, 0), 2)
    b = card["bbox_mm"]["size"]
    draw_text(lg, f"{b[0]:g} x {b[1]:g} x {b[2]:g} mm", 8, 24, (0.2, 0.2, 0.2), 2)
    inv = {v: k for k, v in num.items()}
    y = 46
    step = 17
    for p in card["parts"]:
        if y > panel - 16:
            draw_text(lg, "...", 8, y, (0, 0, 0), 2)
            break
        lg[y:y + 10, 8:22] = colof[inv[p["id"]]]
        draw_text(lg, f"{p['id']} {p['name'][:14]} {prim_text(p['prim'])}"[:36], 28, y, (0, 0, 0), 2)
        y += step
    ss.save_png(path, np.concatenate([np.concatenate(pan[:2], 1), np.concatenate([pan[2], lg], 1)], 0))
    return path


# ------------------------------------------------------------------ compare
def _norm_prim(p):
    pr = p["prim"]
    if isinstance(pr, dict):
        t, q = pr["type"], pr
        c = p.get("obb", {}).get("center_mm") or p.get("centroid_mm")
    else:
        t, q, c = pr, p, p.get("center_mm")
    if t == "plane":
        t = "slab"
    keys = {"box": ["size_mm"], "slab": ["size_mm"], "freeform": ["size_mm"], "cylinder": ["r_mm", "h_mm"],
            "cone": ["r0_mm", "r1_mm", "h_mm"], "sphere": ["r_mm"], "capsule": ["r_mm", "h_mm"], "torus": ["R_mm", "r_mm"],
            "lathe": ["h_mm", "rmax_mm"], "sweep": ["h_mm", "r_mm"]}.get(t, [])
    dims = {}
    for k in keys:
        if k in q:
            if k == "size_mm":
                for nm, v in zip("abc", sorted([float(x) for x in q[k]], reverse=True)):
                    dims[nm] = v
            else:
                dims[k[:-3]] = float(q[k])
    return dict(type=t, dims=dims, center=c, name=str(p.get("name") or p.get("id") or p.get("role") or t),
                num=p.get("id") if isinstance(p.get("id"), int) else None, tol=p.get("tol_mm"))


def _expand_plan(plan):
    out = []
    for p in plan["parts"]:
        cs = p.get("centers_mm")
        if cs is None and p.get("center_mm") is not None:
            cs = [p["center_mm"]]
        n = max(int(p.get("count", 1)), len(cs) if cs else 1)
        for k in range(n):
            q = dict(p)
            q["center_mm"] = cs[k] if cs and k < len(cs) else None
            q["id"] = str(p.get("id", p.get("role", "part"))) + (f"_{k + 1}" if n > 1 else "")
            out.append(q)
    return out


COMPAT = {("box", "slab"): 0.15, ("box", "freeform"): 0.4, ("slab", "freeform"): 0.4, ("cylinder", "capsule"): 0.3, ("cylinder", "cone"): 0.2,
          ("cylinder", "lathe"): 0.25, ("cylinder", "sweep"): 0.25, ("cone", "lathe"): 0.25, ("lathe", "sweep"): 0.25,
          ("sphere", "lathe"): 0.3, ("capsule", "sweep"): 0.25, ("capsule", "lathe"): 0.3, ("cone", "sweep"): 0.3}


def _parts_of(x):
    return _expand_plan(x) if str(x.get("schema", "")).startswith("model_plan") else x["parts"]


def _bbox(x):
    b = x.get("bbox_mm")
    return b.get("size") if isinstance(b, dict) else b


def compare(a, b, a_label="target", b_label="model", top=10):
    """a = target (plan or reference card), b = current model card. Pure numpy/json (no bpy)."""
    t0 = time.time()
    A = [_norm_prim(p) for p in _parts_of(a)]
    B = [_norm_prim(p) for p in _parts_of(b)]
    szA, szB = _bbox(a), _bbox(b)
    Lref = max(max(szA or [0]), max(szB or [0]), 1.0)
    costs = []
    for i, x in enumerate(A):
        for j, y in enumerate(B):
            c = 0.0 if x["type"] == y["type"] else COMPAT.get((x["type"], y["type"]), COMPAT.get((y["type"], x["type"]), 3.0))
            c += sum(abs(x["dims"][k] - y["dims"][k]) for k in set(x["dims"]) & set(y["dims"])) / Lref
            if x["center"] is not None and y["center"] is not None:
                c += float(np.linalg.norm(np.array(x["center"], float) - np.array(y["center"], float))) / Lref
            costs.append((c, i, j))
    costs.sort()
    ua, ub, pairs = set(), set(), []
    for c, i, j in costs:
        if i in ua or j in ub or c > 2.5:
            continue
        ua.add(i)
        ub.add(j)
        pairs.append((i, j))
    rows, fixes = [], []
    ref = lambda y: f"'{y['name']}'" + (f"(#{y['num']})" if y["num"] else "")
    for i, j in pairs:
        x, y = A[i], B[j]
        d = {k: dict(target=_r(x["dims"][k], 1), have=_r(y["dims"][k], 1), diff_mm=_r(x["dims"][k] - y["dims"][k], 2),
                     pct=_r(100 * (x["dims"][k] - y["dims"][k]) / max(x["dims"][k], 1e-6), 1)) for k in sorted(set(x["dims"]) & set(y["dims"]))}
        cd = _r(np.array(x["center"], float) - np.array(y["center"], float), 1) if x["center"] is not None and y["center"] is not None else None
        rows.append(dict(target=x["name"], have=y["name"], have_id=y["num"], type_target=x["type"], type_have=y["type"], dims=d, center_shift_mm=cd))
        tol = x["tol"] if x["tol"] is not None else max(1.0, 0.01 * max(list(x["dims"].values()) or [0]))
        if x["type"] != y["type"] and COMPAT.get((x["type"], y["type"]), COMPAT.get((y["type"], x["type"]))) not in (0.15, None) and x["type"] != "freeform":
            fixes.append((1e5, f"rebuild {ref(y)} as {x['type']} (it is {y['type']}) = target '{x['name']}'"))
        for k, v in d.items():
            if abs(v["diff_mm"]) > tol:
                fixes.append((abs(v["diff_mm"]), f"{ref(y)} {k}: {v['have']:g} -> {v['target']:g} mm ({v['diff_mm']:+g})"))
        if cd is not None and float(np.linalg.norm(cd)) > tol:
            fixes.append((float(np.linalg.norm(cd)), f"move {ref(y)} by ({cd[0]:+g}, {cd[1]:+g}, {cd[2]:+g}) mm"))
    missing = [dict(name=A[i]["name"], type=A[i]["type"], dims=A[i]["dims"], center=A[i]["center"]) for i in range(len(A)) if i not in ua]
    extra = [dict(name=B[j]["name"], id=B[j]["num"], type=B[j]["type"], dims=B[j]["dims"], center=B[j]["center"]) for j in range(len(B)) if j not in ub]
    for m_ in missing:
        fixes.append((max(list(m_["dims"].values()) or [0]) + 1e4, f"ADD {m_['type']} '{m_['name']}' "
                      + " ".join(f"{k}={v:g}" for k, v in m_["dims"].items()) + " mm" + (f" at {_r(m_['center'], 1)}" if m_["center"] else "")))
    for e in extra:
        fixes.append((max(list(e["dims"].values()) or [0]) + 5e3, f"REMOVE or justify extra {e['type']} {ref(dict(name=e['name'], num=e['id']))} "
                      + " ".join(f"{k}={v:g}" for k, v in e["dims"].items()) + " mm"))
    bb = None
    if szA and szB:
        bb = dict(target=szA, have=szB, diff_mm=_r(np.array(szA) - np.array(szB), 1))
        for ax, (u, v) in enumerate(zip(szA, szB)):
            if abs(u - v) > max(1.0, 0.01 * u):
                fixes.append((abs(u - v), f"model bbox {'XYZ'[ax]}: {v:g} -> {u:g} mm ({u - v:+g})"))
    fixes.sort(key=lambda f: -f[0])
    ranked = [f[1] for f in fixes[:top]]
    md = [f"## Compare  target={a_label}  vs  model={b_label}",
          f"{len(pairs)} matched, {len(missing)} missing, {len(extra)} extra" + (f"; bbox target {szA} have {szB}" if bb else "")]
    for r in sorted(rows, key=lambda r: -max([abs(v["diff_mm"]) for v in r["dims"].values()] or [0]))[:8]:
        ds = ", ".join(f"{k} {v['diff_mm']:+g}mm({v['pct']:+g}%)" for k, v in r["dims"].items() if abs(v["diff_mm"]) > 0.05)
        md.append(f"- {r['have']} ~ {r['target']}: {ds or 'ok'}")
    md.append("## Fix list (ranked, biggest first)")
    md += [f"{k + 1}. {t}" for k, t in enumerate(ranked)] or ["(none: within tolerance)"]
    return dict(matched=rows, missing=missing, extra=extra, bbox=bb, fixes=ranked, md="\n".join(md), seconds=round(time.time() - t0, 3))


def strip(card):
    return {k: v for k, v in card.items() if not k.startswith("_")}


def _load_any(x):
    if isinstance(x, dict):
        return x
    if isinstance(x, str) and x.lower().endswith(".json") and os.path.isfile(x):
        with open(x, encoding="utf-8") as f:
            return json.load(f)
    if bpy is not None and isinstance(x, str) and x in bpy.data.objects:
        return strip(build_card([bpy.data.objects[x]], name=x, qa=False))
    raise ValueError(f"cannot load card/plan from {x!r}")


# ------------------------------------------------------------------ run / CLI
def run(objects=None, object=None, out=None, plan=None, sheet=True, qa=True, deep=False, name=None, **_):
    t0 = time.time()
    names = objects or ([object] if object else [o.name for o in bpy.data.objects if o.type == "MESH"])
    if isinstance(names, str):
        names = [names]
    card = build_card([bpy.data.objects[n] for n in names], name=name or (names[0] if len(names) == 1 else None), qa=qa, deep=deep, qa_names=names)
    out = out or os.path.join(os.environ.get("TEMP", "."), "model_card_" + card["name"])
    os.makedirs(out, exist_ok=True)
    paths = {}
    t1 = time.time()
    if sheet:
        paths["sheet"] = render_sheet(card, os.path.join(out, "parts_sheet.png"))
    card["timings_s"]["sheet"] = round(time.time() - t1, 2)
    comp = None
    if plan:
        comp = compare(_load_any(plan), strip(card), "plan", "model")
        card["compare"] = dict(fixes=comp["fixes"], matched=len(comp["matched"]), missing=len(comp["missing"]), extra=len(comp["extra"]),
                               bbox=comp["bbox"], seconds=comp["seconds"])
        paths["compare_md"] = os.path.join(out, "compare.md")
        with open(paths["compare_md"], "w", encoding="utf-8") as f:
            f.write(comp["md"] + "\n")
    card["timings_s"]["total"] = round(time.time() - t0, 2)
    md = card_md(card) + ("\n" + comp["md"] if comp else "")
    paths["md"], paths["json"] = os.path.join(out, "card.md"), os.path.join(out, "card.json")
    with open(paths["md"], "w", encoding="utf-8") as f:
        f.write(md + "\n")
    cj = strip(card)
    with open(paths["json"], "w", encoding="utf-8") as f:
        json.dump(cj, f, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    return dict(card=cj, paths=paths, timings_s=card["timings_s"], md=md, _card=card, fixes=comp["fixes"] if comp else None)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="model card")
    p.add_argument("cmd", choices=["card", "compare"])
    p.add_argument("--objects", nargs="*")
    p.add_argument("--name")
    p.add_argument("--out")
    p.add_argument("--plan")
    p.add_argument("--no-sheet", action="store_true")
    p.add_argument("--no-qa", action="store_true")
    p.add_argument("--deep", action="store_true")
    p.add_argument("--a")
    p.add_argument("--b")
    a = p.parse_args(argv)
    if a.cmd == "card":
        r = run(objects=a.objects, out=a.out, plan=a.plan, sheet=not a.no_sheet, qa=not a.no_qa, deep=a.deep, name=a.name)
        print(MARK + json.dumps(dict(paths=r["paths"], timings_s=r["timings_s"], fixes=r["fixes"], parts=len(r["card"]["parts"])), default=str), flush=True)
    else:
        t0 = time.time()
        c = compare(_load_any(a.a), _load_any(a.b))
        if a.out:
            os.makedirs(a.out, exist_ok=True)
            with open(os.path.join(a.out, "compare.md"), "w", encoding="utf-8") as f:
                f.write(c["md"] + "\n")
            with open(os.path.join(a.out, "compare.json"), "w", encoding="utf-8") as f:
                json.dump(c, f, indent=1, default=str)
        print(c["md"])
        print(MARK + json.dumps(dict(fixes=c["fixes"], seconds=round(time.time() - t0, 3))), flush=True)


if __name__ == "__main__":
    main()
