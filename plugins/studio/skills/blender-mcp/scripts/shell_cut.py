"""shell_cut.py - split a dense closed skin mesh along an analytic surface with a CLEAN rim and caps ON the cut surface.

Why: cutting a body skin with a field (plane / cylinder / sphere / any f(p)) the naive way (split every crossing triangle at the
interpolated zero, rim = the crossing polyline, cap = rings of the same vertices) follows the dense irregular triangles of the
skin: sawtooth rims, slivers and spikes, ragged caps, "frilly" edges (7 android joint passes failed by eye for this reason).
This tool cuts EXACTLY (crossing points refined on the real field, rim on the surface to ~1e-12), but then REBUILDS a strip
next to the rim: the rim is resampled uniformly (default 2 mm), optionally faired ON the cut surface (tolerance), a regular
quad ring strip joins it to the untouched skin, and the cap is a patch of the cut surface itself (concentric rings inward,
core triangulated), so mating parts match; a clearance offsets each part's rim and cap by +-clearance/2 along the field.

Pipeline per part (interval of the field [lo, hi] of the skin region it keeps):
 1. sliver snap: skin vertices closer than sliver*spacing to the zero crossing of an edge are moved onto it (no tiny tris);
 2. exact marching-triangles split at the rim level and at the strip's outer level (field distance strip*spacing);
 3. rim loop -> uniform resample -> optional fairing (Taubin, displacement <= fair_tol, projected back on the surface);
 4. strip: regular quad rows (projected on the original skin) + a zipper row to the irregular outer loop;
 5. cap: chart of the surface (cylinder phi/x, sphere azimuthal, plane u/v, generic = PCA plane + Newton), rings shrunk
    inward, core ngon triangulated (bmesh beauty); optional chamfer ring at the rim edge;
 6. orientation made consistent from the untouched skin faces; validation (below) is returned and printed.
Limits: the rim loops must be closed, single-valued in the chart (a loop that wraps round a whole cylinder is refused);
the input must be a closed manifold triangle mesh; `strip` assumes a distance-like field (|grad f| ~ 1).

Validation dict (per part and merged): boundary_edges, nonmanifold_edges, flipped_edges (0 = consistent normals), volume>0,
components, rim max_turn_deg / max_dev_mm (Taubin-smoothed reference) / spacing cv / surface error, cap_err_max,
tri_quality_min near the rim (4*sqrt(3)*A/sum l^2, 1 = equilateral), short rim edges.

Usage (headless, from a skill script or a generator):
  import shell_cut as sc
  res = sc.shell_cut(V, F, sc.Cylinder([0.105, -0.0554, 0.475], [1, 0, 0], 0.05925), spacing=0.002, clearance=0.0006)
  res["parts"][0]["V"], res["parts"][0]["polys"]; res["validation"]; sc.to_blender(res, prefix="Knee_")
  band: sc.shell_cut(V, F, surface, band=(-0.004, 0.004))  -> 3 parts neg / mid / pos
CLI: blender -b --factory-startup --python shell_cut.py -- --npz body.npz [--blend f.blend --obj Name] \
       --surface cylinder:px,py,pz,ax,ay,az,R | sphere:cx,cy,cz,R | plane:px,py,pz,nx,ny,nz [--band lo,hi] \
       [--spacing 0.002 --clearance 0 --fair 0.0005 --chamfer 0 --strip 2.5] [--out parts.blend] [--json out.json]
Surface sign: positive field = outside the cylinder/sphere (invert=True flips) / along the plane normal.
Tests: tests/blender/test_shell_cut.py
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # _live_guard

try:
    import bpy
    import bmesh
    from mathutils.bvhtree import BVHTree
except ImportError:  # pure numpy use (no skin projection / ngon triangulation)
    bpy = bmesh = BVHTree = None

INF = float("inf")


# ----------------------------------------------------------------------------- surfaces
class Field:
    """Generic signed field f(P)->(n,) wrapped as a surface; level L surface = {f == L}."""

    kind = "field"

    def __init__(self, fn):
        self.fn = fn

    def __call__(self, P):
        return np.asarray(self.fn(np.asarray(P, float).reshape(-1, 3)), float)

    def grad(self, P, h=1e-6):
        P = np.asarray(P, float).reshape(-1, 3)
        g = np.zeros_like(P)
        for k in range(3):
            d = np.zeros(3)
            d[k] = h
            g[:, k] = (self(P + d) - self(P - d)) / (2 * h)
        return g

    def project(self, P, L, iters=6):
        P = np.asarray(P, float).copy()
        for _ in range(iters):
            g = self.grad(P)
            P -= ((self(P) - L) / np.maximum((g * g).sum(1), 1e-18))[:, None] * g
        return P

    def chart(self, Q, L):
        c = Q.mean(0)
        _, _, vt = np.linalg.svd(Q - c, full_matrices=False)
        e1, e2 = vt[0], vt[1]
        return _Chart(lambda P: np.stack([(P - c) @ e1, (P - c) @ e2], 1),
                      lambda uv: self.project(c + uv[:, :1] * e1 + uv[:, 1:2] * e2, L))


class _Chart:
    def __init__(self, to_uv, to_xyz):
        self.to_uv, self.to_xyz = to_uv, to_xyz


def _basis(a):
    a = np.asarray(a, float)
    a = a / np.linalg.norm(a)
    t = np.array([1.0, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1.0, 0])
    e1 = np.cross(a, t)
    e1 /= np.linalg.norm(e1)
    return a, e1, np.cross(a, e1)


class Plane(Field):
    kind = "plane"

    def __init__(self, point, normal):
        self.p0 = np.asarray(point, float)
        self.n, self.e1, self.e2 = _basis(normal)

    def __call__(self, P):
        return (np.asarray(P, float).reshape(-1, 3) - self.p0) @ self.n

    def project(self, P, L, iters=1):
        P = np.asarray(P, float)
        return P - (((P - self.p0) @ self.n) - L)[:, None] * self.n

    def chart(self, Q, L):
        return _Chart(lambda P: np.stack([(P - self.p0) @ self.e1, (P - self.p0) @ self.e2], 1),
                      lambda uv: self.p0 + L * self.n + uv[:, :1] * self.e1 + uv[:, 1:2] * self.e2)


class Cylinder(Field):
    """Infinite cylinder, axis through `point` along `axis`, radius R. f = dist - R (outside positive; invert flips)."""
    kind = "cylinder"

    def __init__(self, point, axis, R, invert=False):
        self.p0 = np.asarray(point, float)
        self.a, self.e1, self.e2 = _basis(axis)
        self.R, self.sgn = float(R), (-1.0 if invert else 1.0)

    def _rad(self, P):
        d = np.asarray(P, float).reshape(-1, 3) - self.p0
        t = d @ self.a
        return d - t[:, None] * self.a, t

    def __call__(self, P):
        r, _ = self._rad(P)
        return self.sgn * (np.linalg.norm(r, axis=1) - self.R)

    def radius_at(self, L):
        return self.R + self.sgn * L

    def project(self, P, L, iters=1):
        r, t = self._rad(P)
        n = np.maximum(np.linalg.norm(r, axis=1), 1e-12)
        return self.p0 + t[:, None] * self.a + r / n[:, None] * self.radius_at(L)

    def chart(self, Q, L):
        rad = self.radius_at(L)
        r, t = self._rad(Q)
        ph = np.arctan2(r @ self.e2, r @ self.e1)
        ph0 = math.atan2(np.sin(ph).mean(), np.cos(ph).mean())
        if np.ptp(((ph - ph0 + np.pi) % (2 * np.pi)) - np.pi) > 1.8 * np.pi:
            raise ValueError("rim wraps round the whole cylinder: no single-patch cap")

        def to_uv(P):
            r, t = self._rad(P)
            p = np.arctan2(r @ self.e2, r @ self.e1)
            return np.stack([rad * (((p - ph0 + np.pi) % (2 * np.pi)) - np.pi), t], 1)

        def to_xyz(uv):
            p = ph0 + uv[:, 0] / rad
            return (self.p0 + uv[:, 1:2] * self.a
                    + rad * (np.cos(p)[:, None] * self.e1 + np.sin(p)[:, None] * self.e2))

        return _Chart(to_uv, to_xyz)


class Sphere(Field):
    """Sphere centre/R, f = dist - R (outside positive; invert flips)."""
    kind = "sphere"

    def __init__(self, centre, R, invert=False):
        self.c = np.asarray(centre, float)
        self.R, self.sgn = float(R), (-1.0 if invert else 1.0)

    def __call__(self, P):
        return self.sgn * (np.linalg.norm(np.asarray(P, float).reshape(-1, 3) - self.c, axis=1) - self.R)

    def radius_at(self, L):
        return self.R + self.sgn * L

    def project(self, P, L, iters=1):
        d = np.asarray(P, float) - self.c
        return self.c + d / np.maximum(np.linalg.norm(d, axis=1), 1e-12)[:, None] * self.radius_at(L)

    def chart(self, Q, L):
        rad = self.radius_at(L)
        w = (Q - self.c) / np.linalg.norm(Q - self.c, axis=1)[:, None]
        n0 = w.mean(0)
        if np.linalg.norm(n0) < 1e-6:
            raise ValueError("rim encloses more than a hemisphere: no single-patch cap")
        n0, e1, e2 = _basis(n0)
        if np.arccos(np.clip(w @ n0, -1, 1)).max() > 2.8:
            raise ValueError("rim spans too much of the sphere")

        def to_uv(P):
            w = (P - self.c) / np.linalg.norm(P - self.c, axis=1)[:, None]
            th, ps = np.arccos(np.clip(w @ n0, -1, 1)), np.arctan2(w @ e2, w @ e1)
            return np.stack([rad * th * np.cos(ps), rad * th * np.sin(ps)], 1)

        def to_xyz(uv):
            th, ps = np.hypot(uv[:, 0], uv[:, 1]) / rad, np.arctan2(uv[:, 1], uv[:, 0])
            w = (np.cos(th)[:, None] * n0 + np.sin(th)[:, None] * (np.cos(ps)[:, None] * e1 + np.sin(ps)[:, None] * e2))
            return self.c + rad * w

        return _Chart(to_uv, to_xyz)


def as_surface(s):
    return s if isinstance(s, Field) else Field(s)


# ----------------------------------------------------------------------------- mesh helpers
def _vol(V, F):
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)


def _edge_keys(F, n):
    a = F.ravel().astype(np.int64)
    b = np.roll(F, -1, 1).ravel().astype(np.int64)
    return np.minimum(a, b) * n + np.maximum(a, b), a, b


def _loops(F):
    """Ordered boundary loops (directed, region on the left) of a triangle set."""
    if len(F) == 0:
        return []
    n = int(F.max()) + 1
    key, a, b = _edge_keys(F, n)
    _, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    m = cnt[inv] == 1
    nxt = {}
    for x, y in zip(a[m].tolist(), b[m].tolist()):
        nxt.setdefault(x, []).append(y)
    out = []
    while nxt:
        s = next(iter(nxt))
        loop, cur = [s], s
        while True:
            lst = nxt.get(cur)
            if not lst:
                break
            y = lst.pop()
            if not lst:
                del nxt[cur]
            if y == s:
                break
            loop.append(y)
            cur = y
        if len(loop) >= 3:
            out.append(np.array(loop))
    return out


def _components(F):
    """Connected-component label per face (vertex label propagation + pointer jumping)."""
    if len(F) == 0:
        return np.zeros(0, int)
    lab = np.arange(int(F.max()) + 1)
    while True:
        m = lab[F].min(1)
        new = lab.copy()
        for k in range(3):
            np.minimum.at(new, F[:, k], m)
        new = new[new]
        if (new == lab).all():
            break
        lab = new
    return lab[F[:, 0]]


def _bisect(fn, A, B, L, it=52):
    """A: positive end (f-L >= 0), B: negative end. Returns t in [0,1] from A, f(A+t(B-A)) = L to ~1e-15."""
    lo, hi = np.zeros(len(A)), np.ones(len(A))
    for _ in range(it):
        mid = 0.5 * (lo + hi)
        ok = fn(A + mid[:, None] * (B - A)) - L >= 0
        lo, hi = np.where(ok, mid, lo), np.where(ok, hi, mid)
    return 0.5 * (lo + hi)


def split_iso(P, T, fn, L, snap_len=0.0):
    """Exact split of every triangle crossing {fn == L}. Zero-valued vertices count as positive side.
    Returns P2, T2 (original rows kept, new vertices appended, degenerate pieces dropped), n_snapped."""
    P = np.array(P, float)
    T = np.asarray(T, np.int64)
    g = fn(P) - L
    nsnap = 0
    if snap_len > 0:
        key, a, b = _edge_keys(T, len(P))
        uk, ix = np.unique(key, return_index=True)
        ea, eb = a[ix], b[ix]
        x = (g[ea] >= 0) != (g[eb] >= 0)
        ea, eb = ea[x], eb[x]
        swap = g[ea] < 0
        u, w = np.where(swap, eb, ea), np.where(swap, ea, eb)
        live = g[u] > 0
        u, w = u[live], w[live]
        if len(u):
            t = _bisect(fn, P[u], P[w], L)
            ln = np.linalg.norm(P[w] - P[u], axis=1)
            du, dw = t * ln, (1 - t) * ln
            cand_v = np.where(du <= dw, u, w)
            cand_d = np.minimum(du, dw)
            cand_x = P[u] + t[:, None] * (P[w] - P[u])
            sel = cand_d < snap_len
            cand_v, cand_d, cand_x = cand_v[sel], cand_d[sel], cand_x[sel]
            order = np.lexsort((cand_d, cand_v))      # per vertex: smallest distance first
            cv, cx = cand_v[order], cand_x[order]
            first = np.concatenate([[True], cv[1:] != cv[:-1]]) if len(cv) else np.zeros(0, bool)
            P[cv[first]] = cx[first]
            g[cv[first]] = 0.0
            nsnap = int(first.sum())
    pos = g >= 0
    key, a, b = _edge_keys(T, len(P))
    uk, ix = np.unique(key, return_index=True)
    ea, eb = a[ix], b[ix]
    x = pos[ea] != pos[eb]
    uk, ea, eb = uk[x], ea[x], eb[x]
    u, w = np.where(pos[ea], ea, eb), np.where(pos[ea], eb, ea)
    vid = u.copy()
    new = g[u] > 0
    newP = np.zeros((0, 3))
    if new.any():
        t = _bisect(fn, P[u[new]], P[w[new]], L)
        newP = P[u[new]] + t[:, None] * (P[w[new]] - P[u[new]])
        vid[new] = len(P) + np.arange(new.sum())
    k = pos[T].sum(1)
    idx = np.nonzero((k == 1) | (k == 2))[0]
    keep = np.ones(len(T), bool)
    keep[idx] = False
    P2 = np.vstack([P, newP]) if len(newP) else P
    if len(idx) == 0:
        return P2, T, nsnap
    tri, sg = T[idx], pos[T[idx]]
    lone = np.where(k[idx] == 1, sg.argmax(1), (~sg).argmax(1))
    rot = (lone[:, None] + np.arange(3)) % 3
    tr = np.take_along_axis(tri, rot, 1)
    v0, v1, v2 = tr[:, 0], tr[:, 1], tr[:, 2]

    def ev(p, q):
        kk = np.minimum(p, q) * len(P) + np.maximum(p, q)
        return vid[np.searchsorted(uk, kk)]

    p01, p02 = ev(v0, v1), ev(v0, v2)
    nt = np.concatenate([np.stack([v0, p01, p02], 1), np.stack([p01, v1, v2], 1), np.stack([p01, v2, p02], 1)])
    ok = (nt[:, 0] != nt[:, 1]) & (nt[:, 1] != nt[:, 2]) & (nt[:, 2] != nt[:, 0])
    return P2, np.vstack([T[keep], nt[ok]]), nsnap


def _resample(Q, n, closed=True):
    Qc = np.vstack([Q, Q[:1]]) if closed else Q
    seg = np.linalg.norm(np.diff(Qc, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    t = np.linspace(0, s[-1], n, endpoint=not closed)
    return np.stack([np.interp(t, s, Qc[:, k]) for k in range(Qc.shape[1])], 1)


def _plen(Q):
    return float(np.linalg.norm(np.roll(Q, -1, 0) - Q, axis=1).sum())


def _fair(Q, surf, L, tol, iters=80):
    if tol <= 0:
        return Q
    X = Q.copy()
    for _ in range(iters):
        for lam in (0.5, -0.53):
            X = X + lam * (0.5 * (np.roll(X, 1, 0) + np.roll(X, -1, 0)) - X)
        d = X - Q
        n = np.linalg.norm(d, axis=1)
        X = Q + d * np.minimum(1.0, tol / np.maximum(n, 1e-15))[:, None]
        X = surf.project(X, L)
    return X


def _best_shift(A, B):
    """Cyclic shift s of B minimising sum |A_i - B_(i+s)|^2 (equal lengths)."""
    n = len(A)
    cost = [((A - np.roll(B, -s, 0)) ** 2).sum() for s in range(n)]
    return int(np.argmin(cost))


class _VB:
    """Appends new points after the base vertex array; returns global indices."""

    def __init__(self, P):
        self.P, self.n0, self.extra = P, len(P), []

    def add(self, pts):
        i = self.n0 + sum(len(e) for e in self.extra)
        self.extra.append(np.asarray(pts, float).reshape(-1, 3))
        return np.arange(i, i + len(pts))

    def all(self):
        return np.vstack([self.P] + self.extra) if self.extra else self.P

    def pt(self, idx):
        return self.all()[idx]


def _bridge(pa, ia, pb, ib):
    """Faces joining two closed rings (points, global idx). Equal counts -> quads, else a zipper of triangles."""
    na, nb = len(ia), len(ib)
    if na == nb:
        s = _best_shift(pa, pb)
        ib = np.roll(ib, -s)
        return [[int(ia[i]), int(ia[(i + 1) % na]), int(ib[(i + 1) % na]), int(ib[i])] for i in range(na)]
    j0 = int(np.argmin(np.linalg.norm(pb - pa[0], axis=1)))
    ib, pb = np.roll(ib, -j0), np.roll(pb, -j0, 0)
    out, i, j = [], 0, 0
    while i < na or j < nb:
        if i == na:
            adv_a = False
        elif j == nb:
            adv_a = True
        else:
            adv_a = np.linalg.norm(pa[(i + 1) % na] - pb[j % nb]) <= np.linalg.norm(pa[i % na] - pb[(j + 1) % nb])
        if adv_a:
            out.append([int(ia[i % na]), int(ia[(i + 1) % na]), int(ib[j % nb])])
            i += 1
        else:
            out.append([int(ia[i % na]), int(ib[(j + 1) % nb]), int(ib[j % nb])])
            j += 1
    return out


def _weld_map(A, tol):
    """rep[i] = lowest index among points within tol of point i (KD-tree; BVH projection error is ~1e-6)."""
    from mathutils.kdtree import KDTree
    kd = KDTree(len(A))
    for i, p in enumerate(A):
        kd.insert((float(p[0]), float(p[1]), float(p[2])), i)
    kd.balance()
    rep = np.arange(len(A))
    for i, p in enumerate(A):
        for _, j, _ in kd.find_range((float(p[0]), float(p[1]), float(p[2])), tol):
            if j < rep[i]:
                rep[i] = j
    return rep


def _drop_degenerate(polys):
    """Collapse repeated vertex indices inside a face (a projected row point that landed on an outer vertex) and drop
    faces that shrink below 3 vertices."""
    out = []
    for p in polys:
        q = [p[0]]
        for v in p[1:]:
            if v != q[-1]:
                q.append(v)
        if len(q) > 1 and q[0] == q[-1]:
            q.pop()
        if len(q) >= 3 and len(set(q)) == len(q):
            out.append(q)
    return out


def _tri_core(uv):
    """Triangulate the polygon uv (n,2) -> (m,3) local indices (bmesh beauty; fan fallback)."""
    n = len(uv)
    if n == 3:
        return np.array([[0, 1, 2]])
    if bmesh is not None:
        bm = bmesh.new()
        vs = [bm.verts.new((float(p[0]), float(p[1]), 0.0)) for p in uv]
        for i, v in enumerate(vs):
            v.index = i
        bm.faces.new(vs)
        bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY", ngon_method="BEAUTY")
        tris = np.array([[v.index for v in f.verts] for f in bm.faces])
        bm.free()
        return tris
    return np.array([[0, i, i + 1] for i in range(1, n - 1)])


def _quality(P, tris):
    a, b, c = P[tris[:, 0]], P[tris[:, 1]], P[tris[:, 2]]
    A = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    l2 = ((b - a) ** 2).sum(1) + ((c - b) ** 2).sum(1) + ((a - c) ** 2).sum(1)
    return 4 * math.sqrt(3) * A / np.maximum(l2, 1e-30)


def _triangulate(polys):
    out = []
    for p in polys:
        for k in range(1, len(p) - 1):
            out.append((p[0], p[k], p[k + 1]))
    return np.array(out, np.int64).reshape(-1, 3)


def _orient(fixed, new):
    """Flip faces of `new` (lists) so directed edges pair up, flood-filled from the oriented `fixed` triangles."""
    if not new:
        return new
    ed = {}
    for fi, p in enumerate(new):
        for i in range(len(p)):
            a, b = p[i], p[(i + 1) % len(p)]
            ed.setdefault((a, b) if a < b else (b, a), []).append(fi)
    seen = [False] * len(new)
    stack = []
    if len(fixed):
        fa, fb = fixed.ravel(), np.roll(fixed, -1, 1).ravel()
        keys = np.array([k[0] * 2 ** 31 + k[1] for k in ed.keys()], dtype=np.int64)
        fk = np.minimum(fa, fb).astype(np.int64) * 2 ** 31 + np.maximum(fa, fb)
        hit = np.isin(fk, keys)
        stack = [(int(x), int(y)) for x, y in zip(fa[hit], fb[hit])]

    def flood():
        while stack:
            a, b = stack.pop()
            for fi in ed.get((a, b) if a < b else (b, a), []):
                if seen[fi]:
                    continue
                p = new[fi]
                n = len(p)
                if any(p[i] == a and p[(i + 1) % n] == b for i in range(n)):
                    new[fi] = p = p[::-1]
                seen[fi] = True
                stack.extend((p[i], p[(i + 1) % n]) for i in range(n))

    flood()
    for s in range(len(new)):
        if not seen[s]:
            seen[s] = True
            p = new[s]
            stack.extend((p[i], p[(i + 1) % len(p)]) for i in range(len(p)))
            flood()
    return new


def _rim_metrics(R, spacing):
    """Jaggedness of a closed rim polyline R (n,3)."""
    t1 = R - np.roll(R, 1, 0)
    t2 = np.roll(R, -1, 0) - R
    cs = (t1 * t2).sum(1) / np.maximum(np.linalg.norm(t1, axis=1) * np.linalg.norm(t2, axis=1), 1e-30)
    turn = np.degrees(np.arccos(np.clip(cs, -1, 1)))
    X = R.copy()
    for _ in range(8):
        for lam in (0.5, -0.53):
            X = X + lam * (0.5 * (np.roll(X, 1, 0) + np.roll(X, -1, 0)) - X)
    seg = np.linalg.norm(t2, axis=1)
    return {"n": len(R), "max_turn_deg": round(float(turn.max()), 3), "p95_turn_deg": round(float(np.percentile(turn, 95)), 3),
            "max_dev_mm": round(float(np.linalg.norm(R - X, axis=1).max() * 1000), 4),
            "spacing_mean_mm": round(float(seg.mean() * 1000), 4), "spacing_cv": round(float(seg.std() / seg.mean()), 4),
            "short_edges": int((seg < 0.15 * spacing).sum())}


def raw_rims(V, F, surface, level=0.0, snap=0.0):
    """The rim of a plain exact split (no cleanup) = the 'old' cut: list of (n,3) polylines on {f == level}."""
    surface = as_surface(surface)
    V, F = np.asarray(V, float), np.asarray(F, np.int64)
    if _vol(V, F) < 0:
        F = F[:, ::-1].copy()
    P, T, _ = split_iso(V, F, surface, level, snap)
    pos = (surface(P)[T] >= level - 1e-12).all(1)
    return [P[l] for l in _loops(T[pos])], P, T, pos


# ----------------------------------------------------------------------------- one part
def _clean_keep(T, keep, nv):
    """Make the kept skin's boundary a set of simple loops: demote faces touching a pinch vertex (>2 boundary edges),
    then keep only the largest connected piece per region piece (drops islands that would leave holes)."""
    keep = keep.copy()
    for _ in range(8):
        idx = np.nonzero(keep)[0]
        if len(idx) == 0:
            break
        Tk = T[idx]
        key, a, b = _edge_keys(Tk, nv)
        _, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
        bd = cnt[inv] == 1
        deg = np.bincount(a[bd], minlength=nv) + np.bincount(b[bd], minlength=nv)
        bad = deg > 2
        hit = bad[Tk].any(1)
        # ears: kept faces with >=2 boundary edges stick into the strip and make a spike in the outer loop
        nb = bd.reshape(-1, 3).sum(1)
        hit |= nb >= 2
        if not hit.any():
            break
        keep[idx[hit]] = False
    idx = np.nonzero(keep)[0]
    if len(idx):
        comp = _components(T[idx])
        cnts = np.bincount(comp)
        # per spatial piece keep every component that is large relative to the biggest (islands are tiny)
        ok = cnts >= max(8, 0.02 * cnts.max())
        keep[idx[~ok[comp]]] = False
    return keep


def _near_rim(P, Tr, loops, d):
    """Bool per triangle of Tr: centroid within euclidean distance d of any rim loop (loops = vertex-index arrays)."""
    if not loops:
        return np.zeros(len(Tr), bool)
    S = np.vstack([_resample(P[lp], max(8, int(_plen(P[lp]) / (d / 4)))) for lp in loops])
    mark = np.zeros(len(P), bool)
    for lp in loops:
        mark[lp] = True
    e = np.linalg.norm(P[Tr[:, 0]] - P[Tr[:, 1]], axis=1)
    hops = int(math.ceil(d / max(float(np.percentile(e, 25)), 1e-6))) + 2
    for _ in range(hops):
        mark[Tr[mark[Tr].any(1)].ravel()] = True
    cf = np.nonzero(mark[Tr].any(1))[0]
    C = P[Tr[cf]].mean(1)
    if bpy is not None:
        from mathutils.kdtree import KDTree
        kd = KDTree(len(S))
        for i, s in enumerate(S):
            kd.insert(tuple(s), i)
        kd.balance()
        dist = np.array([kd.find(tuple(c))[2] for c in C])
    else:
        dist = np.array([np.linalg.norm(S - c, axis=1).min() for c in C])
    out = np.zeros(len(Tr), bool)
    out[cf[dist < d]] = True
    return out


def _part(V0, F0, surf, lo, hi, o, bvh, name):
    sp, d = o["spacing"], o["strip"] * o["spacing"]
    if lo > -INF and hi < INF:
        d = min(d, 0.4 * (hi - lo))
    P, T = V0, F0
    nsnap = 0
    for L in [x for x in (lo, hi) if abs(x) != INF]:
        P, T, ns = split_iso(P, T, surf, L, o["sliver"] * sp)
        nsnap += ns
    fv = surf(P)
    fc = fv[T].mean(1)
    region = (fc > lo) & (fc < hi)
    rf = np.nonzero(region)[0]
    rim_loops = _loops(T[region])
    # strip = region faces within d (euclidean, so it is the same width on oblique/tangent skin) of a rim
    strip = np.zeros(len(T), bool)
    strip[rf[_near_rim(P, T[region], rim_loops, d)]] = True
    keep = _clean_keep(T, region & ~strip, len(P))
    fixed_mask = keep.copy()
    comp = _components(T[region])
    comp_keep = set(comp[keep[rf]].tolist())
    for ci in set(comp.tolist()) - comp_keep:      # tiny component fully inside the strip: keep it raw
        fixed_mask[rf[comp == ci]] = True
    out_loops = _loops(T[keep])
    comp_of_vertex = {}
    for fi, ci in zip(rf.tolist(), comp.tolist()):
        for v in T[fi]:
            comp_of_vertex[int(v)] = ci
    vb = _VB(P)
    new = []
    rims, cap_idx, fails = [], [], []
    used_out = set()

    def lvl_of(lp, outer):
        m = float(fv[lp].mean())
        c = [(abs(m - L), (L, sg)) for L, sg in ((lo, 1), (hi, -1)) if abs(L) != INF]
        return min(c)[1]

    for lp in rim_loops:
        L, sg = lvl_of(lp, False)
        raw = P[lp]
        fallback = comp_of_vertex.get(int(lp[0])) not in comp_keep
        outer = None
        if not fallback:
            best = None
            for j, ol in enumerate(out_loops):
                if j in used_out or lvl_of(ol, True) != (L, sg):
                    continue
                dd = np.linalg.norm(P[ol].mean(0) - raw.mean(0))
                if best is None or dd < best[0]:
                    best = (dd, j)
            if best is None:
                fallback = True
            else:
                used_out.add(best[1])
                outer = out_loops[best[1]]
        if fallback:
            Q, rim_idx = raw, lp
        else:
            n = max(8, int(round(_plen(raw) / sp)))
            Q = surf.project(_resample(raw, n), L)
            Q = _fair(Q, surf, L, o["fair_tol"])
            Q = surf.project(_resample(Q, n), L)
        chart = None
        if o["cap"]:
            try:
                chart = surf.chart(Q, L)
            except ValueError as e:
                fails.append(str(e))
        if not fallback:
            n = len(Q)
            O = _resample(P[outer], n)
            O = np.roll(O, -_best_shift(Q, O), 0)
            w = min(o["chamfer"], 0.6 * d)
            fr = [w / d + (1 - w / d) * j / o["rows"] for j in range(o["rows"])] if w > 0 else \
                [j / o["rows"] for j in range(o["rows"])]
            rows = []
            for f_ in fr:
                pts = Q + f_ * (O - Q)
                if bvh is not None and f_ > 0:
                    pts = np.array([bvh.find_nearest(tuple(p))[0] for p in pts])
                rows.append(pts)
            ridx = [vb.add(r) for r in rows]
            rim_idx = ridx[0]
            for k in range(len(ridx) - 1):
                new += _bridge(rows[k], ridx[k], rows[k + 1], ridx[k + 1])
            new += _bridge(rows[-1], ridx[-1], P[outer], outer)
        rims.append((L, sg, vb.pt(rim_idx) if not fallback else Q))
        if chart is not None:
            base_idx = rim_idx
            uv0 = chart.to_uv(Q)
            cur_pts = vb.pt(base_idx)
            if (not fallback) and o["chamfer"] > 0:
                ctr = uv0.mean(0)
                tg = np.roll(uv0, -1, 0) - np.roll(uv0, 1, 0)
                nr = np.stack([-tg[:, 1], tg[:, 0]], 1)
                nr /= np.maximum(np.linalg.norm(nr, axis=1), 1e-12)[:, None]
                nr *= np.sign(((ctr - uv0) * nr).sum(1).mean())
                uv0 = uv0 + o["chamfer"] * nr
                bp = chart.to_xyz(uv0)
                bi = vb.add(bp)
                new += _bridge(cur_pts, base_idx, bp, bi)
                base_idx, cur_pts = bi, bp
            cap_idx.append(np.asarray(base_idx))
            ctr = uv0.mean(0)
            _, _, vt = np.linalg.svd(uv0 - ctr, full_matrices=False)
            c0 = (uv0 - ctr) @ vt.T
            h = np.abs(c0).max(0)
            prev_idx, prev_pts = base_idx, cur_pts
            k = 1
            while True:
                lam = 1 - k * sp / h
                if (lam <= 0).any() or (lam * h).min() < 1.2 * sp:
                    break
                u = ctr + (c0 * lam) @ vt
                nk = max(6, int(round(_plen(np.c_[u, np.zeros(len(u))]) / sp)))
                u = _resample(np.c_[u, np.zeros(len(u))], nk)[:, :2]
                pk = chart.to_xyz(u)
                ik = vb.add(pk)
                cap_idx.append(ik)
                new += _bridge(prev_pts, prev_idx, pk, ik)
                prev_idx, prev_pts = ik, pk
                k += 1
            tri = _tri_core(chart.to_uv(prev_pts))
            new += [[int(prev_idx[a]), int(prev_idx[b]), int(prev_idx[c])] for a, b, c in tri]
    A = vb.all()
    fixed = T[fixed_mask]
    # weld coincident points (a BVH-projected row point can land exactly on an outer-loop vertex)
    rep = _weld_map(A, 2e-5)
    fixed = rep[fixed]
    new = [[int(rep[i]) for i in p] for p in new]
    cap_idx = [rep[np.asarray(c, np.int64)] for c in cap_idx]
    new = _drop_degenerate(new)
    new = _orient(fixed, new)
    faces = [list(map(int, t)) for t in fixed] + new
    used = np.unique(np.concatenate([np.asarray(p, np.int64) for p in faces]))
    remap = -np.ones(len(A), np.int64)
    remap[used] = np.arange(len(used))
    polys = [[int(remap[i]) for i in p] for p in faces]
    ci = np.unique(np.concatenate([remap[np.asarray(c, np.int64)].ravel() for c in cap_idx])) if cap_idx else np.zeros(0, np.int64)
    return {"name": name, "V": A[used], "polys": polys, "n_fixed": len(fixed), "lo": lo, "hi": hi, "snapped": nsnap,
            "rims": rims, "cap_idx": ci, "cap_fail": fails}


def _validate(part, surf, o):
    V, polys = part["V"], part["polys"]
    tri = _triangulate(polys)
    nv = len(V)
    ek, da = [], []
    for p in polys:
        for i in range(len(p)):
            a, b = p[i], p[(i + 1) % len(p)]
            ek.append(min(a, b) * nv + max(a, b))
            da.append(a * nv + b)
    _, cnt = np.unique(np.array(ek), return_counts=True)
    _, dc = np.unique(np.array(da), return_counts=True)
    comps = int(len(np.unique(_components(tri)))) if len(tri) else 0
    rims = []
    for L, sg, R in part["rims"]:
        m = _rim_metrics(R, o["spacing"])
        m["level"] = round(float(L), 6)
        m["surface_err_max"] = float(np.abs(surf(R) - L).max())
        rims.append(m)
    cap_err = 0.0
    lv = np.array([L for L, _, _ in part["rims"]])
    if len(part["cap_idx"]) and len(lv):
        fvv = surf(V[part["cap_idx"]])
        cap_err = float(np.min(np.abs(fvv[:, None] - lv[None]), axis=1).max())
    nf = part["n_fixed"]
    newp = polys[nf:]
    qn = _quality(V, _triangulate(newp)) if newp else np.array([1.0])
    ne = [np.linalg.norm(V[p[i]] - V[p[(i + 1) % len(p)]]) for p in newp for i in range(len(p))]
    return {"name": part["name"], "verts": nv, "faces": len(polys), "boundary_edges": int((cnt == 1).sum()),
            "nonmanifold_edges": int((cnt > 2).sum()), "flipped_edges": int((dc > 1).sum()), "volume": round(_vol(V, tri), 9),
            "components": comps, "rims": rims, "cap_err_max": cap_err, "tri_quality_min": round(float(qn.min()), 4),
            "tri_quality_p05": round(float(np.percentile(qn, 5)), 4),
            "short_edges_new": int((np.array(ne) < 0.15 * o["spacing"]).sum()) if ne else 0,
            "snapped_verts": part["snapped"], "cap_fail": part["cap_fail"]}


def shell_cut(V, F, surface, band=None, clearance=0.0, spacing=0.002, strip=2.5, rows=None, fair_tol=0.0005, chamfer=0.0,
              sliver=0.15, cap=True, names=None, verbose=True):
    """Split closed skin (V,F) along `surface` (Plane/Cylinder/Sphere/Field/callable); parts are ordered by increasing field.
    band=(lo,hi): three parts neg/mid/pos (soft-insert strip between iso-values lo and hi), else two parts neg/pos.
    clearance: each part's rim+cap sit clearance/2 inside its own side. spacing: rim vertex spacing (m); strip: remesh width in
    spacings; fair_tol: max rim displacement while fairing (m, 0 = off); chamfer: bevel width at the rim edge (m).
    Returns {"parts": [{name, V, polys, ...}], "validation": {...}, "ok": bool}."""
    surf = as_surface(surface)
    V, F = np.asarray(V, float), np.asarray(F, np.int64)
    if _vol(V, F) < 0:
        F = F[:, ::-1].copy()
    bl = list(band) if band else [0.0]
    nm = names or (["neg", "mid", "pos"] if band else ["neg", "pos"])
    o = {"spacing": spacing, "strip": strip, "fair_tol": fair_tol, "chamfer": chamfer, "sliver": sliver, "cap": cap,
         "rows": rows or max(2, int(round(strip)))}
    bvh = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(f) for f in F]) if BVHTree is not None else None
    parts, vals = [], []
    for i in range(len(bl) + 1):
        lo = bl[i - 1] + clearance / 2 if i > 0 else -INF
        hi = bl[i] - clearance / 2 if i < len(bl) else INF
        p = _part(V, F, surf, lo, hi, o, bvh, nm[i])
        parts.append(p)
        vals.append(_validate(p, surf, o))
    ok = all(v["boundary_edges"] == 0 and v["nonmanifold_edges"] == 0 and v["flipped_edges"] == 0 and v["volume"] > 0
             and not v["cap_fail"] for v in vals)
    res = {"parts": parts, "ok": ok, "validation": {"ok": ok, "n_parts": len(parts),
                                                    "n_components": sum(v["components"] for v in vals), "parts": vals}}
    if verbose:
        print_validation(res["validation"])
    return res


def print_validation(val):
    print("SHELL_CUT| ok=%s parts=%d components=%d" % (val["ok"], val["n_parts"], val["n_components"]))
    for v in val["parts"]:
        print("  %-5s verts %d faces %d  boundary %d nonmanifold %d flipped %d vol %.6f comps %d  cap_err %.2e  tri_q_min %.3f p05 %.3f"
              " short_edges %d snapped %d%s" % (v["name"], v["verts"], v["faces"], v["boundary_edges"], v["nonmanifold_edges"],
                                               v["flipped_edges"], v["volume"], v["components"], v["cap_err_max"], v["tri_quality_min"],
                                               v["tri_quality_p05"], v["short_edges_new"], v["snapped_verts"],
                                               ("  CAP_FAIL " + "; ".join(v["cap_fail"])) if v["cap_fail"] else ""))
        for r in v["rims"]:
            print("    rim L=%+.5f n=%d turn max %.2f p95 %.2f deg  dev max %.4f mm  spacing %.3f mm cv %.3f  surf_err %.1e"
                  % (r["level"], r["n"], r["max_turn_deg"], r["p95_turn_deg"], r["max_dev_mm"], r["spacing_mean_mm"], r["spacing_cv"],
                     r["surface_err_max"]))


def to_blender(res, prefix="SC_", collection=None):
    """Create one mesh object per part (names prefix+part name). Returns the objects."""
    objs = []
    for p in res["parts"]:
        me = bpy.data.meshes.new(prefix + p["name"])
        me.from_pydata([tuple(v) for v in p["V"]], [], [tuple(f) for f in p["polys"]])
        me.update()
        ob = bpy.data.objects.new(prefix + p["name"], me)
        (collection or bpy.context.scene.collection).objects.link(ob)
        objs.append(ob)
    return objs


def mesh_arrays(ob):
    me = ob.data
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", V)
    me.calc_loop_triangles()
    T = np.empty(len(me.loop_triangles) * 3, np.int64)
    me.loop_triangles.foreach_get("vertices", T)
    return V.reshape(-1, 3), T.reshape(-1, 3)


def _parse_surface(s):
    k, v = s.split(":")
    v = [float(x) for x in v.split(",")]
    if k == "plane":
        return Plane(v[:3], v[3:6])
    if k == "cylinder":
        return Cylinder(v[:3], v[3:6], v[6])
    if k == "sphere":
        return Sphere(v[:3], v[3])
    raise ValueError(k)


def run(npz=None, obj=None, surface=None, out=None, json_out=None, **kw):
    """Headless/MCP dict API: load (npz keys v,f | bpy object name), cut, optionally write parts to a .blend / json.
    out: the SC_* parts alone go to a new .blend (_live_guard.write_objects); the open file is never saved or re-pointed and,
    in the live Blender, the temporary parts are removed again (call to_blender(res) yourself to keep them in the scene)."""
    if npz:
        d = np.load(npz)
        V, F = d["v"].astype(float), d["f"].astype(np.int64)
    else:
        V, F = mesh_arrays(bpy.data.objects[obj])
    res = shell_cut(V, F, _parse_surface(surface) if isinstance(surface, str) else surface, **kw)
    if out:
        import _live_guard as lg
        col = bpy.data.collections.new("SC_parts")  # not linked to any scene of the open file
        objs = to_blender(res, collection=col)
        lg.write_objects(out, objs, scene_name="SC_parts")
        if not lg.is_background():  # leave the human's file as it was
            for ob in objs:
                me = ob.data
                bpy.data.objects.remove(ob, do_unlink=True)
                bpy.data.meshes.remove(me)
            bpy.data.collections.remove(col)
    if json_out:
        with open(json_out, "w") as fh:
            json.dump(res["validation"], fh, indent=1)
    return res["validation"]


def main():
    import argparse
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--npz")
    ap.add_argument("--blend")
    ap.add_argument("--obj")
    ap.add_argument("--surface", required=True)
    ap.add_argument("--band")
    ap.add_argument("--spacing", type=float, default=0.002)
    ap.add_argument("--clearance", type=float, default=0.0)
    ap.add_argument("--fair", type=float, default=0.0005)
    ap.add_argument("--chamfer", type=float, default=0.0)
    ap.add_argument("--strip", type=float, default=2.5)
    ap.add_argument("--out")
    ap.add_argument("--json")
    n = ap.parse_args(a)
    if n.blend:
        import _live_guard as lg
        lg.open_blend(n.blend)
    val = run(npz=n.npz, obj=n.obj, surface=n.surface, out=n.out, json_out=n.json,
              band=tuple(float(x) for x in n.band.split(",")) if n.band else None, spacing=n.spacing, clearance=n.clearance,
              fair_tol=n.fair, chamfer=n.chamfer, strip=n.strip)
    print("@@JSON@@" + json.dumps(val))


if __name__ == "__main__":
    main()
