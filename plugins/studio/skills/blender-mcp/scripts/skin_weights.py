"""Bind meshes to an existing armature with weights measured inside the body: at most 4 influences, no skin shared through air.

Every vertex is owned by the bone that is closest through the inside of the body, so a leg or arm that only comes near another limb takes
nothing from it. Every joint then gets one blend band whose width follows the girth of the limb. Holes, flipped faces, unwelded triangles and
overlapping shells are allowed. All meshes named in --meshes are solved as one body. Parts named in --rigid get one bone per loose piece.
Existing weights of this armature are replaced; vertex groups that are not bones stay. No control bone gets weight.
  blender -b f.blend -P skin_weights.py -- --armature Rig --meshes Body [Shirt ...] [--rigid Sword=hand.R Helmet] [--rigid-islands]
          [--width 1.0] [--save out.blend]
  MCP: import skin_weights; print(skin_weights.run(armature="Rig", meshes=["Body"], rigid=["Sword=hand.R"]))
"""
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import bpy
    import _bpyx as bx
except ImportError:      # the numeric part also runs outside Blender (bench, tests)
    bpy = bx = None

CELLS = 128              # body grid: longest side / CELLS
FINE = 2.6               # cells per limb radius a thin bone (finger, tail tip) must get, else it is solved on its own finer grid
DROP = 1e-4


# ---------------------------------------------------------------- small geometry
def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-30)


def components(n, a, b):
    lab = np.arange(n)
    while len(a):
        m = np.minimum(lab[a], lab[b])
        new = lab.copy()
        np.minimum.at(new, a, m)
        np.minimum.at(new, b, m)
        new = new[new]
        if np.array_equal(new, lab):
            break
        lab = new
    return np.unique(lab, return_inverse=True)[1].ravel()


def weld(V, eps):
    """One id for vertices closer than about eps."""
    n, A, B = len(V), [], []
    for off in (0.0, 0.5):
        _, first, inv = np.unique(np.floor(V / eps + off).astype(np.int64), axis=0, return_index=True, return_inverse=True)
        A.append(np.arange(n))
        B.append(first[inv.ravel()])
    return components(n, np.concatenate(A), np.concatenate(B))


def tri_normals(V, T):
    return np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])


def vert_sum(T, x, n):
    x = np.asarray(x, float)
    if x.ndim == 1:
        return np.bincount(T.ravel(), np.repeat(x, 3), minlength=n)
    return np.stack([np.bincount(T.ravel(), np.repeat(x[:, k], 3), minlength=n) for k in range(x.shape[1])], 1)


def seg_dist(P, a, b):
    """Distance of the points P to the segment a-b and the position 0..1 of the closest point."""
    ab = b - a
    t = np.clip((P - a) @ ab / max(float(ab @ ab), 1e-30), 0, 1)
    return np.linalg.norm(P - a - t[:, None] * ab, axis=1), t


# ---------------------------------------------------------------- the solid: a grid with exact surface crossings
AX = ((1, 2), (2, 0), (0, 1))
BACK = ((2, 0, 1), (1, 2, 0), (0, 1, 2))


def crossings(V, T, o, h, dim):
    """Where the lattice lines through the cell centres cross the surface: per axis (line, position in cells, triangle, side)."""
    P = (V[T] - o) / h - 0.5
    N = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    out = []
    for a in range(3):
        u, v = AX[a]
        pu, pv, pa = P[:, :, u], P[:, :, v], P[:, :, a]
        lu, hu = np.maximum(np.ceil(pu.min(1)), 0), np.minimum(np.floor(pu.max(1)), dim[u] - 1)
        lv, hv = np.maximum(np.ceil(pv.min(1)), 0), np.minimum(np.floor(pv.max(1)), dim[v] - 1)
        cu, cv = (hu - lu + 1).astype(int), (hv - lv + 1).astype(int)
        cnt = np.where((cu > 0) & (cv > 0) & (np.abs(N[:, a]) > 1e-12), cu * cv, 0)
        t = np.repeat(np.arange(len(T)), cnt)
        k = np.arange(len(t)) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        iu, iv = lu[t] + k // np.maximum(cv[t], 1), lv[t] + k % np.maximum(cv[t], 1)
        w = np.stack([((pu[t, (q + 1) % 3] - iu) * (pv[t, (q + 2) % 3] - iv) - (pu[t, (q + 2) % 3] - iu) * (pv[t, (q + 1) % 3] - iv)) / N[t, a]
                      for q in range(3)], 1)
        ok = (w >= 0).all(1)
        out.append((iu[ok].astype(int) * dim[v] + iv[ok].astype(int), (w * pa[t]).sum(1)[ok], t[ok], np.where(N[t[ok], a] < 0, 1.0, -1.0)))
    return out


class Grid:
    """Cells whose centre is inside the body and the open ways between them.

    Inside = mean winding number over six directions, so holes, open shells and overlapping shells still make a solid.
    A way between two neighbouring centres is closed when it leaves the body in between: a gap thinner than a cell still separates limbs.
    """

    def __init__(g, V, T, h, lo=None, hi=None, flip=None):
        lo, hi = V.min(0) if lo is None else lo, V.max(0) if hi is None else hi
        g.h, g.o = h, lo - h * (2 + np.array([0.0137, 0.0271, 0.0193]))       # jitter: no line runs exactly through an edge
        g.dim = np.ceil((hi - g.o) / h + 2).astype(int)
        cr = crossings(V, T, g.o, h, g.dim)
        g.flip = np.ones(len(T)) if flip is None else flip
        W, Q = g.winding(cr)
        if flip is None:
            g.repair(V, T, cr, W, Q)
            W, Q = g.winding(cr)
        inside = W >= 0.5
        g.id = np.full(g.dim, -1)
        g.id[inside] = np.arange(int(inside.sum()))
        g.n = int(inside.sum())
        g.P = (np.stack(np.nonzero(inside), 1) + 0.5) * h + g.o
        g.nb = np.full((g.n, 6), g.n)                                         # index n = closed
        for a, (line, x, t, s) in enumerate(cr):
            u, v = AX[a]
            i, m = np.floor(x).astype(int), g.dim[a] - 1
            ok = (i >= 0) & (i < m)
            key, sg, size = line[ok] * m + i[ok], (s * g.flip[t])[ok], g.dim[u] * g.dim[v] * m
            cut = ((np.bincount(key[sg > 0], minlength=size) > 0) & (np.bincount(key[sg < 0], minlength=size) > 0))
            cut = cut.reshape(g.dim[u], g.dim[v], m).transpose(BACK[a])
            i = list(np.nonzero(np.take(inside, range(m), a) & np.take(inside, range(1, m + 1), a) & ~cut))
            p = g.id[tuple(i)]
            i[a] = i[a] + 1
            q = g.id[tuple(i)]
            g.nb[p, 2 * a + 1], g.nb[q, 2 * a] = q, p

    def winding(g, cr):
        W, Q = np.zeros(g.dim), np.zeros(g.dim)
        for a, (line, x, t, s) in enumerate(cr):
            u, v = AX[a]
            n, m = g.dim[u] * g.dim[v], g.dim[a] + 1
            key = line * m + np.clip(np.floor(x).astype(int) + 1, 0, g.dim[a])
            S = np.cumsum(np.bincount(key, s * g.flip[t], minlength=n * m).reshape(n, m), 1)
            C = np.cumsum(np.bincount(key, minlength=n * m).reshape(n, m), 1)
            shp = (g.dim[u], g.dim[v], g.dim[a])
            W += (S[:, :-1] - S[:, -1:] / 2).reshape(shp).transpose(BACK[a]) / 3
            Q += ((C[:, :-1] % 2 + (C[:, -1:] - C[:, :-1]) % 2) / 2).reshape(shp).transpose(BACK[a]) / 3
        return W, Q

    def repair(g, V, T, cr, W, Q):
        """Turn faces whose normal points into the body (inside-out parts, random flips)."""
        n = tri_normals(V, T)
        c, n = V[T].mean(1), n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
        look = lambda F, d: F[tuple(np.clip(np.floor((c + n * d[:, None] * g.h - g.o) / g.h).astype(int), 0, g.dim - 1).T)] >= 0.5
        for _ in range(4):
            s = 0.8 * g.flip
            out, inn = look(W, s), look(W, -s)
            bad = (out & ~inn) | (~out & ~inn & look(Q, s) & ~look(Q, -s))
            if bad.mean() < 2e-4:
                break
            g.flip = np.where(bad, -g.flip, g.flip)
            W, _ = g.winding(cr)

    def cell(g, X):
        i = np.floor((X - g.o) / g.h).astype(int)
        ok, r = ((i >= 0) & (i < g.dim)).all(1), np.full(len(X), -1)
        r[ok] = g.id[tuple(i[ok].T)]
        return r

    def spread(g, src, d0, lab, reach):
        """Nearest source along open ways (first-order Eikonal update): distance and owner of every cell.
        Every open way costs its length. Do not add a penalty for cells at the skin: US patent 9836879 claims that step."""
        d, l = np.full(g.n + 1, np.inf), np.full(g.n + 1, -1)
        o = np.argsort(-d0)
        d[src[o]], l[src[o]] = d0[o], lab[o]
        act = np.zeros(g.n + 1, bool)
        act[src] = True
        while act.any():
            c = np.unique(g.nb[np.nonzero(act[:-1])[0]])
            c = c[c < g.n]
            q, lq = d[g.nb[c]], l[g.nb[c]]
            a = np.minimum(q[:, 0::2], q[:, 1::2])
            la = np.where(q[:, 0::2] <= q[:, 1::2], lq[:, 0::2], lq[:, 1::2])
            o = np.argsort(a, 1)
            a, la = np.take_along_axis(a, o, 1), np.take_along_axis(la, o, 1)
            a0, la0 = a[:, 0], la[:, 0]
            h = g.h
            a1 = np.where((la[:, 1] == la0) & np.isfinite(a[:, 1]), a[:, 1], 1e18)       # only ways to the same bone may join
            a2 = np.where((la[:, 2] == la0) & np.isfinite(a[:, 2]), a[:, 2], 1e18)
            a1, a2 = np.minimum(a1, a2), np.maximum(a1, a2)
            new = a0 + h
            new = np.where(new > a1, (a0 + a1 + np.sqrt(np.maximum(2 * h * h - (a0 - a1) ** 2, 0))) / 2, new)
            s = a0 + a1 + a2
            new = np.where(new > a2, (s + np.sqrt(np.maximum(s * s - 3 * (a0 * a0 + a1 * a1 + a2 * a2 - h * h), 0))) / 3, new)
            new = np.where(new > reach[la0], np.inf, new)
            up = new < d[c] - 1e-6 * h
            act[:] = False
            act[c[up]] = True
            d[c[up]], l[c[up]] = new[up], la0[up]
        return d[:-1], l[:-1]

    def blur(g, x, sigma):
        """Diffuse the cell field x inside the body; returns it and the spread (standard deviation) really applied. Local: only near changes."""
        steps = max(int(round(3 * (sigma / g.h) ** 2)), 1)
        x = np.append(x.astype(np.float32), 0)
        ok = g.nb < g.n
        near = (ok & (np.abs(x[g.nb] - x[:-1, None]) > 1e-6)).any(1)
        for _ in range(int(4 * sigma / g.h) + 2):
            grow = np.append(near, False)
            near = near | (grow[g.nb] & ok).any(1)
        c = np.nonzero(near)[0]
        nb = np.where(ok[c], g.nb[c], c[:, None])
        for _ in range(steps):
            x[c] += (x[nb].sum(1) - 6 * x[c]) / 6
        return x[:-1], g.h * math.sqrt(steps / 3 + 1 / 12)

    def sampler(g, X, N, use):
        """Rows (cells, coefficients) that read a cell field at the points X from the inner side: a local straight-line fit, exact for linear fields."""
        n, r = len(X), 2
        base = np.floor((X - g.o) / g.h).astype(int)
        off = np.array([(i, j, k) for i in range(-r, r + 1) for j in range(-r, r + 1) for k in range(-r, r + 1)])
        C, K = np.full((n, len(off)), g.n), np.zeros((n, len(off)), np.float32)
        D = np.zeros((n, len(off), 3), np.float32)
        for k, e in enumerate(off):
            i = base + e
            ok = ((i >= 0) & (i < g.dim)).all(1)
            c = np.full(n, -1)
            c[ok] = g.id[tuple(i[ok].T)]
            q = ((i + 0.5) * g.h + g.o - X) / g.h
            d = np.linalg.norm(q, axis=1)
            ok = (c >= 0) & (d < 2.4) & ((q * N).sum(1) < 0.15)
            ok[ok] = use[c[ok]]
            C[ok, k], K[ok, k], D[:, k] = c[ok], np.exp(-(d[ok] / 1.3) ** 2), q
        # only cells that an open way joins to the closest one: the limb across a thin gap is not read
        hit = np.zeros((n, len(off)), bool)
        hit[np.arange(n), K.argmax(1)] = True
        hit, G = (hit & (C < g.n)).reshape(n, 5, 5, 5), C.reshape(n, 5, 5, 5)
        way = np.append(g.nb < g.n, np.zeros((1, 6), bool), 0)
        for _ in range(4):
            for a in range(3):
                lo, up = [slice(None)] * 4, [slice(None)] * 4
                lo[a + 1], up[a + 1] = slice(0, 4), slice(1, 5)
                lo, up = tuple(lo), tuple(up)
                go = way[G[lo], 2 * a + 1] & (G[up] < g.n)
                hit[up] |= hit[lo] & go
                hit[lo] |= hit[up] & go
        K = np.where(hit.reshape(n, -1), K, 0)
        found = np.clip(K.sum(1) / 6, 0, 1)      # 1 = about half a ball of cells to read, 0 = nothing
        A = np.concatenate([np.ones((n, len(off), 1), np.float32), D], 2)
        M = np.einsum("nk,nki,nkj->nij", K, A, A).astype(float)
        M += np.diag([1e-6, 0.02, 0.02, 0.02]) * (K.sum(1) + 1e-3)[:, None, None]
        a = np.linalg.solve(M, np.tile(np.eye(4)[:, :1], (n, 1, 1)))[:, :, 0]
        co = (np.einsum("nki,ni->nk", A, a) * K).astype(np.float32)
        s = co.sum(1, keepdims=True)
        co /= np.where(np.abs(s) > 1e-6, s, 1)
        keep = np.argsort(-np.abs(co), 1)[:, :40]
        C, co = np.take_along_axis(C, keep, 1), np.take_along_axis(co, keep, 1)
        return C, co, found


class Surface:
    """Smoothing on the welded skin by a length in world units; vertices with little support are filled from their neighbours."""

    def __init__(s, U, T):
        i, j, w = [], [], []
        for k in range(3):
            a, b, c = T[:, k], T[:, (k + 1) % 3], T[:, (k + 2) % 3]
            p, q = U[b] - U[a], U[c] - U[a]
            cot = np.clip((p * q).sum(1) / np.maximum(np.linalg.norm(np.cross(p, q), axis=1), 1e-30), 0.05, 20) / 2
            i += [b, c]
            j += [c, b]
            w += [cot, cot]
        n = s.n = len(U)
        key, inv = np.unique(np.concatenate(i) * n + np.concatenate(j), return_inverse=True)
        w = np.bincount(inv.ravel(), np.concatenate(w))
        i, j = key // n, key % n
        # rows sorted by degree: the k-th neighbours of all rows that have one are one slice
        deg = np.bincount(i, minlength=n)
        s.order = np.argsort(-deg, kind="stable")
        rank = np.empty(n, int)
        rank[s.order] = np.arange(n)
        k = np.arange(len(i)) - (np.cumsum(deg) - deg)[i]
        o = np.lexsort((rank[i], k))
        cnt = np.bincount(k)
        s.rows = [(m, rank[j[o[e:e + m]]], w[o[e:e + m]]) for m, e in zip(cnt.tolist(), (np.cumsum(cnt) - cnt).tolist())]

    def smooth(s, X, mass, length, it=120, tol=3e-4):
        """Minimise mass * (Y - X)^2 + length^2 * |grad Y|^2."""
        X, L2 = X[s.order].astype(np.float32), (length ** 2)[s.order]
        m = mass[s.order]
        m = np.maximum(m, 1e-9 * m.max()).astype(np.float32)[:, None]
        D = m.copy()
        rows = []
        for q, j, w in s.rows:
            c = (w * (L2[:q] + L2[j]) / 2).astype(np.float32)[:, None]
            D[:q] += c
            rows.append((q, j, c))

        def A(Y):
            R = D * Y
            for q, j, c in rows:
                R[:q] -= c * Y[j]
            return R
        Y = X.copy()
        R = m * X - A(Y)
        P = R / D
        rz = (R * P).sum(0)
        end = tol ** 2 * float((m * X * X).sum(0).max())
        for _ in range(it):
            Q = A(P)
            al = rz / np.maximum((P * Q).sum(0), 1e-30)
            Y += al * P
            R -= al * Q
            Z = R / D
            new = (R * Z).sum(0)
            if (new < end).all():
                break
            P = Z + new / np.maximum(rz, 1e-30) * P
            rz = new
        out = np.empty_like(Y)
        out[s.order] = np.maximum(Y, 0)
        return out

    def smooth_sparse(s, W, mass, length):
        """The same for a wide table of local columns: columns that never come near each other are solved as one."""
        near = np.zeros((s.n, W.shape[1]), bool)
        near[:] = W[s.order] > 1e-5
        for _ in range(5):
            grow = near.copy()
            for q, j, _ in s.rows:
                grow[:q] |= near[j]
            near = grow
        f = near.astype(np.float32)
        hit = f.T @ f > 0
        group = []
        for b in np.argsort(-near.sum(0)):
            for q in group:
                if not hit[b, q].any():
                    q.append(b)
                    break
            else:
                group.append([b])
        Y = s.smooth(np.stack([W[:, q].sum(1) for q in group], 1), mass, length)
        out, at = np.zeros_like(W), np.empty_like(near)
        at[s.order] = near
        for k, q in enumerate(group):
            out[:, q] = np.where(at[:, q], Y[:, k][:, None], 0)
        return out


def read(C, co, x):
    return (np.append(x, 0)[C] * co).sum(1)


# ---------------------------------------------------------------- the skeleton
_q = np.linspace(-4, 4, 801)
_PHI = np.array([0.5 * (1 + math.erf(v / math.sqrt(2))) for v in _q])


def to_distance(s, sigma):
    """A step blurred by sigma, read backwards: signed distance to the step."""
    return np.interp(s, _PHI, _q) * sigma


def ramp(x, soft=0.35):
    """0..1 over -1..1: straight in the middle, rounded over the share `soft` at both ends. Straight = least stretch for a given width."""
    a, x = soft, np.clip(x, -1, 1)
    k = 1 / (2 - a)
    y = np.abs(x)
    e = np.maximum(y - (1 - a), 0)
    return 0.5 + np.sign(x) * k * (y - e * e / (2 * a))


class Skeleton:
    def __init__(s, bones, size):
        s.names = [b["name"] for b in bones]
        s.head, s.tail = np.array([b["head"] for b in bones], float), np.array([b["tail"] for b in bones], float)
        s.par = np.array([b["parent"] for b in bones], int)
        s.n, s.size = len(bones), size
        s.len = np.linalg.norm(s.tail - s.head, axis=1)
        s.dir = unit(s.tail - s.head)
        s.kids = [np.nonzero(s.par == i)[0] for i in range(s.n)]
        s.sub = np.eye(s.n, dtype=bool)               # sub[c, b]: b lies in the subtree of c
        for b in range(s.n):
            p, k = s.par[b], 0
            while p >= 0 and k < s.n:
                s.sub[p, b] = True
                p, k = s.par[p], k + 1
        s.buried = np.zeros(s.n, bool)
        s.links()

    def links(s):
        """Segments that carry a bone's influence: the bone itself, and the way from a bone to a child that starts away from it."""
        s.seg, s.come = [(s.head[b], s.tail[b], b) for b in range(s.n)], np.zeros((s.n, 3))
        for c in range(s.n):
            p = s.par[c]
            if p < 0:
                s.come[c] = s.dir[c]
                continue
            _, t = seg_dist(s.head[c][None], s.head[p], s.tail[p])
            q = s.head[p] + t[0] * (s.tail[p] - s.head[p])
            gap = s.head[c] - q
            if np.linalg.norm(gap) > 0.01 * s.size:
                s.seg.append((q, s.head[c], p))
                s.come[c] = unit(gap)
            else:
                s.come[c] = s.dir[p]

    def sources(s, g):
        """Cells the segments run through, their distance and owner."""
        best = {}
        for k, (a, b, o) in enumerate(s.seg):          # the first n segments are the bones themselves
            n = max(int(np.linalg.norm(b - a) / g.h * 3), 2)
            c = np.unique(g.cell(a + (b - a) * np.linspace(0, 1, n)[:, None]))
            c = c[c >= 0]
            d, t = seg_dist(g.P[c], a, b)
            for i, x, u in zip(c.tolist(), d.tolist(), t.tolist()):
                own = s.par[o] if s.buried[o] and u < 0.7 and s.par[o] >= 0 and k < s.n else o
                if i not in best or x < best[i][0]:
                    best[i] = (x, own)
        k = np.array(list(best), int)
        return k, np.array([best[i][0] for i in k.tolist()]), np.array([best[i][1] for i in k.tolist()], int)


# ---------------------------------------------------------------- weights
WIDTH = dict(limb=1.35, hub=1.35, trunk=0.8)


def solve(V, T, bones, width=1.0, cells=CELLS, soft=0.35, fine=FINE, smooth=0.3):
    """V (n,3), T (m,3) world space, bones [dict(name, head, tail, parent index or -1)] -> weights (n x bones), facts."""
    size = float(np.ptp(V, axis=0).max())
    w = weld(V, 2e-6 * size)
    first = np.unique(w, return_index=True)[1]
    U, Tw = V[first], w[T]
    Tw = Tw[(Tw[:, 0] != Tw[:, 1]) & (Tw[:, 1] != Tw[:, 2]) & (Tw[:, 0] != Tw[:, 2])]
    sk = Skeleton(bones, size)
    g = Grid(U, Tw, size / cells)
    Tw = np.where(g.flip[:, None] > 0, Tw, Tw[:, ::-1])
    fn = tri_normals(U, Tw)
    N, va = unit(vert_sum(Tw, fn, len(U))), vert_sum(Tw, np.linalg.norm(fn, axis=1) / 6, len(U))
    info = {}

    # who owns which skin: coarse for the body, then finer and finer round the bones that are thin for their grid
    skin = np.full(len(U), -1)
    lv = [Level(g, sk, U, N, np.arange(len(U)), None)]
    lv[0].label(skin)
    sk.r = girth(sk, U, va, skin)
    leaf = np.array([len(k) == 0 and p >= 0 for k, p in zip(sk.kids, sk.par)])
    prof = near_surface(sk, U, Tw)
    thin = np.median(prof[:, 3:8], 1)
    r = np.fmin(sk.r, thin * 1.6)
    sk.buried = leaf & (np.where(np.isfinite(sk.r), sk.r, 1e9) > 0.55 * sk.len) & (thin > 0.3 * sk.len)
    if sk.buried.any():
        lv[0].label(skin)
    where = np.zeros(sk.n, int)
    for k in range(1, 5):
        h = g.h / 2 ** k
        need = (r < fine * h * 2) & ~sk.buried & (thin > 0.25 * h)
        for grp in clusters(sk, need):
            pad = 2.5 * np.nanmax(r[grp]) + 3 * h
            P = np.concatenate([sk.head[grp], sk.tail[grp], sk.head[grp]])
            lo, hi = P.min(0) - pad, P.max(0) + pad
            if np.prod((hi - lo) / h) > 3e6:
                info.setdefault("coarse", []).append(sk.names[grp[0]])
                continue
            t = ((U[Tw].max(1) > lo) & (U[Tw].min(1) < hi)).all(1)
            v = np.nonzero(((U > lo + h) & (U < hi - h)).all(1))[0]
            if t.sum() < 4 or not len(v):
                continue
            f = Grid(U, Tw[t], h, lo, hi, np.ones(int(t.sum())))
            lv.append(Level(f, sk, U, N, v, lv[where[grp[0]]]))
            lv[-1].label(skin)
            where[grp] = len(lv) - 1
    sk.r = girth(sk, U, va, skin)

    # every joint: share of the skin that follows the child side
    S = np.where(skin[:, None] >= 0, sk.sub.T[np.maximum(skin, 0)], 0).astype(float)
    J = joints(sk, U, va, skin, width)
    for c, j in J.items():
        lv[where[c]].joint(c, j, S, soft)
    W, lost = strays(compose(sk, S), Tw, va)
    trust = np.zeros(len(U))          # how well the finest grid that reads a vertex supports it
    for L in lv:
        trust[L.v] = np.where(L.found > 0, L.found, trust[L.v])
    r = np.where(np.isfinite(sk.r), sk.r, np.nanmedian(sk.r))
    sf = Surface(U, Tw)
    ln = sf.smooth(np.where(skin >= 0, r[np.maximum(skin, 0)], 0)[:, None], va * (skin >= 0) + 1e-3 * va, np.full(len(U), 0.5 * np.median(r)))[:, 0]
    W = sf.smooth_sparse(W, va * trust ** 2 * (1 - lost) ** 4, smooth * ln)
    s = W.sum(1, keepdims=True)
    W = np.where(s > 1e-6, W / np.maximum(s, 1e-6), 0)
    return limit(W)[w], info


class Level:
    """One grid, the owner of each of its cells, and the skin vertices that can read it."""

    def __init__(s, g, sk, U, N, verts, coarse):
        s.g, s.sk, s.U, s.N, s.v, s.coarse = g, sk, U, N, verts, coarse

    def label(s, skin):
        g, sk = s.g, s.sk
        src, d0, lab = sk.sources(g)
        if s.coarse is not None:          # what enters through the walls of the small box: ask the coarser grid
            i = np.floor((g.P - g.o) / g.h).astype(int)
            wall = np.nonzero(((i <= 2) | (i >= g.dim - 3)).any(1))[0]
            c = s.coarse.g.cell(g.P[wall])
            ok = c >= 0
            ok[ok] = s.coarse.own[c[ok]] >= 0
            src, d0, lab = np.append(src, wall[ok]), np.append(d0, s.coarse.d[c[ok]]), np.append(lab, s.coarse.own[c[ok]])
        s.d, s.own = g.spread(src, d0, lab, np.where(sk.buried, 0.6 * sk.len, np.inf)) if len(src) else (np.full(g.n, np.inf), np.full(g.n, -1))
        s.C, s.co, s.found = g.sampler(s.U[s.v], s.N[s.v], s.own >= 0)
        top = np.take_along_axis(s.C, np.abs(s.co).argmax(1)[:, None], 1)[:, 0]
        ok = (s.found > 0) & (top < g.n)
        skin[s.v[ok]] = s.own[top[ok]]

    def joint(s, c, j, S, soft):
        g, sk, own = s.g, s.sk, s.own
        x = np.where(own >= 0, sk.sub[c][np.maximum(own, 0)], 0).astype(np.float32)
        if not x.any() or x.all():
            return
        if not sk.buried[c]:      # exact cut near the joint: cells the plane runs through are shared
            near = np.nonzero(((own == c) | (own == sk.par[c])) & (np.linalg.norm(g.P - j["at"], axis=1) < 1.6 * j["r"] + 2 * g.h))[0]
            t = (g.P[near] - j["at"]) @ j["n"] / g.h
            use = np.ones(len(near), bool) if j["kind"] != "hub" else np.abs(tie_gap(sk, g.P[near], c)) < 0.3 * g.h
            x[near[use]] = np.clip(0.5 + t[use], 0, 1)
        y, sg = g.blur(x, max(0.5 * j["h"], 1.1 * g.h))
        ok = s.found > 0
        S[s.v[ok], c] = ramp(to_distance(np.clip(read(s.C[ok], s.co[ok], y), 0, 1), sg) / j["h"], soft)


PROFILE = np.linspace(0, 1, 11)


def near_surface(sk, U, Tw):
    """Distance to the closest skin along every bone (bones x 11 places): how thick the body is round it."""
    P = np.concatenate([U, U[Tw].mean(1)] + [(U[Tw[:, i]] + U[Tw[:, (i + 1) % 3]]) / 2 for i in range(3)])
    P = P[np.random.default_rng(0).permutation(len(P))[:60000]].astype(np.float32)
    out = np.zeros((sk.n, len(PROFILE)))
    for b in range(sk.n):
        q = (sk.head[b] + (sk.tail[b] - sk.head[b]) * PROFILE[:, None]).astype(np.float32)
        lo, hi = q.min(0), q.max(0)
        d = np.maximum(np.maximum(lo - P, P - hi), 0)
        m = np.sqrt((d * d).sum(1))
        near = P[m <= np.partition(m, min(400, len(m) - 1))[min(400, len(m) - 1)] + 0.05 * sk.size]
        out[b] = np.sqrt(((near[None] - q[:, None]) ** 2).sum(2).min(1))
    return out


def clusters(sk, need):
    """Thin bones that hang together, or on the same parent, share one grid."""
    ids = np.nonzero(need)[0]
    a, b = [], []
    for i in ids:
        for k in ids:
            if sk.par[i] == k or (i < k and sk.par[i] == sk.par[k] and sk.par[i] >= 0 and np.linalg.norm(sk.head[i] - sk.head[k]) < 2 * (sk.len[i] + sk.len[k])):
                a.append(i)
                b.append(k)
    lab = components(sk.n, np.array(a, int), np.array(b, int))
    return [ids[lab[ids] == q] for q in np.unique(lab[ids])]


def girth(sk, U, va, skin):
    """Mean distance of the owned skin from each bone (nan = owns nothing)."""
    r = np.full(sk.n, np.nan)
    for b in range(sk.n):
        m = np.nonzero(skin == b)[0]
        if len(m) > 3:
            q, t = seg_dist(U[m], sk.head[b], sk.tail[b])
            i = (t > 0.02) & (t < 0.98)
            i = i if i.sum() > 3 else np.ones(len(q), bool)
            r[b] = np.average(q[i], weights=va[m][i] + 1e-18)
    return r


def tie_gap(sk, P, c):
    """Distance to the parent side minus distance to the child: ~0 on the outer side of a bent joint, where only the plane can decide."""
    dp = np.min([seg_dist(P, a, b)[0] for a, b, o in sk.seg if o == sk.par[c]], 0)
    return dp - seg_dist(P, sk.head[c], sk.tail[c])[0]


def joints(sk, U, va, skin, width):
    """Cut plane, girth, kind and half width of the blend for every joint."""
    J = {}
    for c in range(sk.n):
        p = sk.par[c]
        if p < 0:
            continue
        n = unit(sk.come[c] + sk.dir[c]) if sk.come[c] @ sk.dir[c] > -0.9 else sk.dir[c]
        hub = np.linalg.norm(sk.head[c] - sk.tail[p]) > 0.25 * np.nanmax([sk.r[c] if sk.r[c] == sk.r[c] else 0, 0.01 * sk.size])
        # girth at the joint: skin of both bones close to the plane; for hubs the child a little way out
        o = sk.head[c] + (sk.dir[c] * min(sk.r[c], 0.4 * sk.len[c]) if hub and sk.r[c] == sk.r[c] else 0)
        m = np.nonzero((skin == c) | (skin == p) if not hub else skin == c)[0]
        q = U[m] - o
        ax = n if not hub else sk.dir[c]
        t = q @ ax
        rad = np.linalg.norm(q - np.outer(t, ax), axis=1)
        guess = np.nanmean([sk.r[c], sk.r[p]]) if np.isfinite([sk.r[c], sk.r[p]]).any() else 0.02 * sk.size
        near = (np.abs(t) < 0.5 * guess) & (rad < 2.2 * guess)
        r = float(np.average(rad[near], weights=va[m][near] + 1e-18)) if near.sum() > 3 else float(guess)
        kind = "hub" if hub else "trunk" if r > 0.55 * min(sk.len[c], sk.len[p]) else "limb"
        room = 0.62 * min(sk.len[c], sk.len[p] if not hub else 1e9)
        J[c] = dict(n=n, r=r, kind=kind, at=sk.head[c], h=max(min(WIDTH[kind] * width * r, room), 1e-3 * sk.size))
    return J


def compose(sk, S):
    """Joint shares -> bone weights: a bone keeps what reaches it and does not go on to its children."""
    order, todo = [], [b for b in range(sk.n) if sk.par[b] < 0]
    while todo:
        b = todo.pop()
        order.append(b)
        todo += list(sk.kids[b])
    A = np.zeros_like(S)
    W = np.zeros_like(S)
    for b in order:
        if sk.par[b] < 0:
            A[:, b] = S[:, b]
        k = sk.kids[b]
        if len(k):
            q = np.minimum(S[:, k], A[:, b][:, None])
            t = q.sum(1)
            A[:, k] = q * np.minimum(1, A[:, b] / np.maximum(t, 1e-12))[:, None]
        W[:, b] = np.maximum(A[:, b] - A[:, k].sum(1), 0)
    return W


def strays(W, Tw, va):
    """Share of every vertex's weight that sits in small patches cut off from the bone's own skin (a hand that touches the thigh); W without them."""
    n, W, lost = len(W), W.copy(), np.zeros(len(W))
    a, b = Tw[:, [0, 1, 2]].ravel(), Tw[:, [1, 2, 0]].ravel()
    isl = components(n, a, b)
    for k in range(W.shape[1]):
        on = W[:, k] > 0.02
        e = on[a] & on[b]
        if not e.any():
            continue
        c = components(n, a[e], b[e])
        mass = np.bincount(c, va * W[:, k])
        main = int(mass.argmax())
        bad = on & (c != main) & (mass[c] < 0.3 * mass[main]) & (isl == isl[np.nonzero(c == main)[0][0]])
        lost[bad] += W[bad, k]
        W[bad, k] = 0
    return W, np.clip(lost, 0, 1)


def limit(W, k=4):
    """At most k influences: lower every weight by the (k+1)-th before cutting, so nothing jumps where the order changes."""
    if W.shape[1] > k:
        cut = np.partition(W, -k - 1, axis=1)[:, -k - 1][:, None]
        W = np.maximum(W - cut, 0)
    W = np.where(W < DROP, 0, W)
    return W / np.maximum(W.sum(1, keepdims=True), 1e-12)


# ---------------------------------------------------------------- parts, gaps
def closest(Q, P):
    """Index of and distance to the closest point of P for every Q."""
    i, d = np.zeros(len(Q), int), np.zeros(len(Q))
    pp, step = (P * P).sum(1), max(4_000_000 // max(len(P), 1), 1)
    for k in range(0, len(Q), step):
        q = Q[k:k + step]
        m = (q * q).sum(1)[:, None] + pp - 2 * q @ P.T
        i[k:k + step] = m.argmin(1)
        d[k:k + step] = np.sqrt(np.maximum(m.min(1), 0))
    return i, d


def host(X, V, W, bones):
    """The bone of a hard part: a leaf bone that starts inside it (eye, jaw piece), else the main bone of the skin it touches."""
    lo, hi = X.min(0), X.max(0)
    parents = {b["parent"] for b in bones}
    inside = [k for k, b in enumerate(bones) if k not in parents and (b["head"] > lo).all() and (b["head"] < hi).all()]
    if len(inside) == 1:
        return inside[0]
    i, d = closest(X, V)
    k = np.argsort(d)[:max(len(X) // 10, 3)]          # only where the part touches the body
    return int(W[i[k]].sum(0).argmax())


def bind(V, T, bones, hard=None, **kw):
    """V, T, bones as in solve(); hard = part id per vertex (-1 = soft) and {part id: bone index or None} -> weights, facts."""
    part, given = hard if hard is not None else (np.full(len(V), -1), {})
    soft = np.nonzero(part < 0)[0]
    if len(soft) < 4:
        raise ValueError("no soft mesh left to solve: --meshes needs the body")
    new = np.full(len(V), -1)
    new[soft] = np.arange(len(soft))
    Ts = new[T[(part[T] < 0).all(1)]]
    Ws, info = solve(V[soft], Ts, bones, **kw)
    none = Ws.sum(1) < 0.5
    if none.all():
        raise ValueError("the armature does not lie inside the mesh: no bone reaches any skin; check position and scale of the rig")
    if none.any():
        Ws[none] = Ws[~none][closest(V[soft][none], V[soft][~none])[0]]
    info["filled"] = int(none.sum())
    W, parts = np.zeros((len(V), len(bones))), {}
    W[soft] = Ws
    for q in np.unique(part[part >= 0]).tolist():
        m = part == q
        b = given.get(q)
        b = host(V[m], V[soft], Ws, bones) if b is None else b
        W[m] = 0
        W[m, b] = 1
        parts[q] = b
    return W, info, parts


# ---------------------------------------------------------------- Blender
def deform_bones(arm):
    """Deform bones in world space with their nearest deform parent (rigs hang them on control bones, so look for a twin or the closest bone)."""
    M = np.array(arm.matrix_world)
    at = lambda v: M[:3, :3] @ np.array(v) + M[:3, 3]
    use = [b for b in arm.data.bones if b.use_deform]
    ix = {b.name: i for i, b in enumerate(use)}
    H, L = np.array([at(b.head_local) for b in use]).reshape(-1, 3), np.array([at(b.tail_local) for b in use]).reshape(-1, 3)
    eps = 1e-3 * float(np.ptp(np.concatenate([H, L]), axis=0).max()) if use else 0
    par, loose = np.full(len(use), -1), []
    under = lambda i, k: k >= 0 and (k == i or under(i, par[k]))
    for b in use:
        i, p = ix[b.name], b.parent
        while p and par[i] < 0:
            twin = [k for k in np.nonzero(np.linalg.norm(H - at(p.head_local), axis=1) + np.linalg.norm(L - at(p.tail_local), axis=1) < eps)[0].tolist() if not under(i, k)]
            par[i] = ix[p.name] if p.name in ix else twin[0] if twin else -1
            p = p.parent
        if par[i] < 0 and b.parent:
            loose.append(i)
    for i in loose:
        k = [q for q in range(len(use)) if not under(i, q)]
        if k:
            d = [seg_dist(H[i][None], H[q], L[q])[0][0] for q in k]
            par[i] = k[int(np.argmin(d))]
    return [dict(name=b.name, head=H[i], tail=L[i], parent=int(par[i])) for i, b in enumerate(use)]


def mesh_world(ob):
    me = ob.data
    me.calc_loop_triangles()
    V, T = np.empty(len(me.vertices) * 3), np.empty(len(me.loop_triangles) * 3, np.int32)
    me.vertices.foreach_get("co", V)
    me.loop_triangles.foreach_get("vertices", T)
    M, T = np.array(ob.matrix_world), T.reshape(-1, 3).astype(int)
    return V.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3], T if np.linalg.det(M[:3, :3]) > 0 else T[:, ::-1]


def write(ob, arm, bones, W):
    mine = {b.name for b in arm.data.bones}
    for g in [g for g in ob.vertex_groups if g.name in mine]:
        ob.vertex_groups.remove(g)
    for k, b in enumerate(bones):
        v = np.nonzero(W[:, k])[0]
        if len(v):
            g = ob.vertex_groups.new(name=b["name"])
            for i, x in zip(v.tolist(), W[v, k].tolist()):
                g.add((i,), x, "REPLACE")
    if not any(m.type == "ARMATURE" and m.object == arm for m in ob.modifiers):
        m = ob.modifiers.new("Armature", "ARMATURE")
        m.object = arm
        ob.modifiers.move(len(ob.modifiers) - 1, 0)
    if ob.parent != arm:
        M = ob.matrix_world.copy()
        ob.parent, ob.parent_type = arm, "OBJECT"
        ob.matrix_parent_inverse = arm.matrix_world.inverted()
        ob.matrix_world = M


def run(armature=None, meshes=None, rigid=None, rigid_islands=False, width=1.0, **_):
    bx.object_mode()
    arm = bpy.data.objects.get(armature)
    if arm is None or arm.type != "ARMATURE":
        raise ValueError(f"{armature!r} is not an armature in this file")
    if not 0.5 <= width <= 2:
        raise ValueError("--width must be 0.5..2")
    host_of = dict((x.rsplit("=", 1) if "=" in x and x not in bpy.data.objects else (x, None)) for x in rigid or [])
    obs = bx.objects([m for m in meshes or [] if m not in host_of]) if meshes else []
    if not obs:
        raise ValueError("--meshes needs at least one soft mesh")
    obs += bx.objects(list(host_of)) if host_of else []
    if any(o.type != "MESH" for o in obs):
        raise ValueError("only mesh objects can be bound")
    if any(o.data.users > 1 for o in obs):
        raise ValueError(f"mesh data is shared by several objects, make it single-user first: {[o.name for o in obs if o.data.users > 1]}")
    bones = deform_bones(arm)
    if not bones:
        raise ValueError("the armature has no deform bones")
    names = [b["name"] for b in bones]
    wrong = [b for b in host_of.values() if b is not None and b not in names]
    if wrong:
        raise ValueError(f"--rigid names bones that are not deform bones of {arm.name}: {wrong}")
    bpy.context.view_layer.update()
    Vs, Ts, part, given, label, n = [], [], [], {}, {}, 0
    for ob in obs:
        V, T = mesh_world(ob)
        if not len(T):
            raise ValueError(f"{ob.name} has no faces")
        q = np.full(len(V), -1)
        if ob.name in host_of or rigid_islands:
            w = weld(V, 2e-6 * max(float(np.ptp(V, axis=0).max()), 1e-12))
            isl = components(w.max() + 1, w[T[:, [0, 1]]].ravel(), w[T[:, [1, 2]]].ravel())[w]
            body = -1 if ob.name in host_of else int(np.bincount(isl).argmax())
            for i in np.unique(isl).tolist():
                if i != body:
                    k = len(label)
                    q[isl == i] = k
                    label[k] = f"{ob.name}#{i}"
                    if host_of.get(ob.name):
                        given[k] = names.index(host_of[ob.name])
        Vs.append(V)
        Ts.append(T + n)
        part.append(q)
        n += len(V)
    t0 = time.time()
    W, info, parts = bind(np.concatenate(Vs), np.concatenate(Ts), bones, (np.concatenate(part), given), width=width)
    n, report, warn = 0, {}, []
    for ob, V in zip(obs, Vs):
        w = W[n:n + len(V)]
        n += len(V)
        write(ob, arm, bones, w)
        report[ob.name] = dict(verts=len(V), influences_max=int((w > 0).sum(1).max()), influences_mean=round(float((w > 0).sum(1).mean()), 2), unweighted=int((w.sum(1) < 0.99).sum()))
        other = [m.name for m in ob.modifiers if m.type == "ARMATURE" and m.object != arm]
        if other:
            warn.append(f"{ob.name}: other armature modifiers still deform it: {other}")
        if any(m.type == "ARMATURE" and m.use_deform_preserve_volume for m in ob.modifiers):
            warn.append(f"{ob.name}: Preserve Volume is on; engines skin without it, turn it off before you judge the pose")
    empty = [names[b] for b in np.nonzero(W.sum(0) < 1e-6)[0]]
    if empty:
        warn.append(f"deform bones without skin (fine for end bones, else check that they lie inside the mesh): {empty}")
    if info["filled"]:
        warn.append(f"{info['filled']} vertices could not be reached through the body and copy the closest skin (thin or flat pieces)")
    if info.get("coarse"):
        warn.append(f"too long for a fine grid, solved coarser: {info['coarse']}")
    return {"ok": True, "armature": arm.name, "bones": len(bones), "meshes": report, "rigid": {label[k]: names[b] for k, b in parts.items()},
            "roots": [b["name"] for b in bones if b["parent"] < 0], "warnings": warn, "secs": round(time.time() - t0, 1)}


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--armature", required=True)
    p.add_argument("--meshes", nargs="+", required=True, help="body and clothes, solved together as one solid")
    p.add_argument("--rigid", nargs="*", default=None, help="hard objects, one bone per loose piece; OBJECT=BONE sets the bone")
    p.add_argument("--rigid-islands", action="store_true", help="every loose piece of --meshes except the largest of each object is hard")
    p.add_argument("--width", type=float, default=1.0, help="blend width factor of all joints, 0.5..2")
    p.add_argument("--save", default=None)
    bx.cli(run, p)
