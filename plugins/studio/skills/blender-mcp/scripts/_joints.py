"""_joints - geometry behind joint_check and joint_place: mesh cleaning, winding number, voxel solid, plane sections, body landmarks, joint rules, X-ray.

numpy only, no bpy. The landmark and joint functions work in the canonical frame: x = character's left, y = back, z = up,
height 1, feet at 0, mid plane x = 0. canonical() makes that frame, propose() runs the whole chain in the caller's frame.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _pix as px  # noqa: E402

def tri_pixels(P, w, h, block=1500000):
    """Pixels whose centre lies in the 2D triangles P (n,3,2): yields (triangle index, x, y, barycentric (k,3))."""
    lo = np.clip(np.ceil(P.min(1) - 0.5), 0, None).astype(np.int64)
    hi = np.minimum(np.floor(P.max(1) - 0.5).astype(np.int64), [w - 1, h - 1])
    s = hi - lo + 1
    n = np.where((s > 0).all(1), s[:, 0] * s[:, 1], 0)
    a, b, c = P[:, 0], P[:, 1], P[:, 2]
    den = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    n[np.abs(den) < 1e-12] = 0
    i0, cs = 0, np.concatenate([[0], np.cumsum(n)])
    while i0 < len(P):
        i1 = max(int(np.searchsorted(cs, cs[i0] + block, side="right")) - 1, i0 + 1)
        t = np.repeat(np.arange(i0, i1), n[i0:i1])
        if len(t):
            k = np.arange(len(t)) - np.repeat(cs[i0:i1] - cs[i0], n[i0:i1])
            x, y = lo[t, 0] + k % s[t, 0], lo[t, 1] + k // s[t, 0]
            qx, qy = x + 0.5, y + 0.5
            w1 = ((qx - a[t, 0]) * (c[t, 1] - a[t, 1]) - (qy - a[t, 1]) * (c[t, 0] - a[t, 0])) / den[t]
            w2 = ((b[t, 0] - a[t, 0]) * (qy - a[t, 1]) - (b[t, 1] - a[t, 1]) * (qx - a[t, 0])) / den[t]
            ok = (w1 >= 0) & (w2 >= 0) & (w1 + w2 <= 1)
            yield t[ok], x[ok], y[ok], np.stack([1 - w1[ok] - w2[ok], w1[ok], w2[ok]], 1)
        i0 = i1


def labels(n, E):
    """Connected component label (0..k-1) of n nodes joined by the edges E (m,2)."""
    lab = np.arange(n)
    if len(E):
        a, b = E[:, 0], E[:, 1]
        while True:
            m = np.minimum(lab[a], lab[b])
            new = lab.copy()
            np.minimum.at(new, lab[a], m)
            np.minimum.at(new, lab[b], m)
            while True:
                nn = new[new]
                if (nn == new).all():
                    break
                new = nn
            new = new[lab]
            if (new == lab).all():
                break
            lab = new
    return np.unique(lab, return_inverse=True)[1].ravel()


def clean_mesh(V, F, tol=1e-6):
    """Weld, drop degenerate faces, turn inside-out shells. Returns V, F, face shell label, hole share per shell
    (area of the flat caps that would close it / its own area: 0 closed, about 1 a flat sheet)."""
    size = float(np.linalg.norm(np.ptp(V, 0)))
    _, first, inv = np.unique(np.round((V - V.min(0)) / (size * tol)), axis=0, return_index=True, return_inverse=True)
    V, F = V[first], inv.ravel()[F]
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
    lab = labels(len(V), np.concatenate([F[:, :2], F[:, 1:]]))[F[:, 0]]
    lab = np.unique(lab, return_inverse=True)[1].ravel()
    k = lab.max() + 1
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    cr = np.cross(B - A, C - A) / 2
    area = np.bincount(lab, np.linalg.norm(cr, axis=1), k)
    cen = np.stack([np.bincount(lab, ((A + B + C) / 3)[:, i] * np.linalg.norm(cr, axis=1), k) for i in range(3)], 1) / np.maximum(area, 1e-30)[:, None]
    vol = np.bincount(lab, np.einsum("ij,ij->i", A - cen[lab], cr) / 3, k)
    flip = vol < 0
    F = np.where(flip[lab][:, None], F[:, [0, 2, 1]], F)
    # open edges: half edges without a partner
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    el = np.tile(lab, 3)
    key, rev = E[:, 0] * len(V) + E[:, 1], E[:, 1] * len(V) + E[:, 0]
    op = ~np.isin(key, rev)
    hole = np.zeros(k)
    if op.any():
        Eo, eo = E[op], el[op]
        lp = labels(len(V), Eo)[Eo[:, 0]]
        lp = np.unique(lp, return_inverse=True)[1].ravel()
        m = lp.max() + 1
        c0 = np.stack([np.bincount(lp, V[Eo[:, 0], i], m) for i in range(3)], 1) / np.bincount(lp, minlength=m)[:, None]
        x = np.cross(V[Eo[:, 0]] - c0[lp], V[Eo[:, 1]] - c0[lp]) / 2
        cap = np.linalg.norm(np.stack([np.bincount(lp, x[:, i], m) for i in range(3)], 1), axis=1)
        own = np.zeros(m, int)
        own[lp] = eo
        hole = np.bincount(own, cap, k)
    return V, F, lab, hole / np.maximum(area, 1e-30)


def winding(V, F, P, block=3000000):
    """Generalised winding number around every point of P: about 1 inside, 0 outside, also for meshes with holes."""
    P = np.atleast_2d(P)
    out, n = np.zeros(len(P)), max(1, block // max(len(F), 1))
    for i in range(0, len(P), n):
        q = P[i:i + n, None]
        a, b, c = V[F[:, 0]][None] - q, V[F[:, 1]][None] - q, V[F[:, 2]][None] - q
        la, lb, lc = (np.sqrt(np.einsum("ijk,ijk->ij", x, x)) for x in (a, b, c))
        num = np.einsum("ijk,ijk->ij", a, np.cross(b, c))
        den = la * lb * lc + np.einsum("ijk,ijk->ij", a, b) * lc + np.einsum("ijk,ijk->ij", b, c) * la + np.einsum("ijk,ijk->ij", c, a) * lb
        out[i:i + n] = np.arctan2(num, den).sum(1) / (2 * np.pi)
    return out


class Solid:
    """Voxel solid of a triangle soup: signed crossings along the three axes, averaged, so small holes and overlapping shells do no harm."""
    OFF = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if (x, y, z) != (0, 0, 0)])

    def __init__(self, V, F, h, pad=2):
        self.h, self.o = h, V.min(0) - (pad + 0.3137) * h
        self.shape = tuple(int(x) for x in np.ceil((V.max(0) - self.o) / h).astype(int) + pad)
        G = (V - self.o) / h
        w = np.zeros(self.shape, np.float32)
        for a in range(3):
            u, v = [i for i in range(3) if i != a]
            nu, nv, na = self.shape[u], self.shape[v], self.shape[a]
            T = G[F]
            P = T[:, :, [u, v]]
            sg = np.sign((P[:, 1, 0] - P[:, 0, 0]) * (P[:, 2, 1] - P[:, 0, 1]) - (P[:, 1, 1] - P[:, 0, 1]) * (P[:, 2, 0] - P[:, 0, 0])) * (1 if a != 1 else -1)
            D = np.zeros(nu * nv * (na + 1), np.float32)
            for t, x, y, b in tri_pixels(P, nu, nv):
                dep = (T[t, :, a] * b).sum(1)
                k = np.clip(np.ceil(dep - 0.5), 0, na).astype(np.int64)      # voxels 0..k-1 have the crossing above them
                D += np.bincount((x * nv + y) * (na + 1) + k, sg[t], len(D)).astype(np.float32)
            D = D.reshape(nu, nv, na + 1)
            tot = D.sum(2, keepdims=True)
            C = tot - np.cumsum(D, 2)[:, :, :na]                             # crossings above voxel k
            w += np.moveaxis(C - tot / 2, 2, a) / 3
        self.mask = w > 0.5
        self.idx = np.argwhere(self.mask)
        self.id = np.full(self.shape, -1, np.int32)
        self.id[tuple(self.idx.T)] = np.arange(len(self.idx))
        self.P = self.o + (self.idx + 0.5) * h
        self.nb = np.stack([self.id[tuple((self.idx + d).T)] for d in self.OFF], 1)
        self.nw = np.linalg.norm(self.OFF, axis=1) * h

    def at(self, P):
        """Index of the solid voxel that holds each point (-1 outside)."""
        i = np.floor((np.atleast_2d(P) - self.o) / self.h).astype(int)
        ok = ((i >= 0) & (i < self.shape)).all(1)
        i = np.where(ok[:, None], i, 0)
        return np.where(ok, self.id[tuple(i.T)], -1)

    def geodesic(self, src, allow=None):
        """Distance through the solid from the voxels src; allow = mask of voxels that may be entered."""
        d = np.full(len(self.P), np.inf)
        src = np.atleast_1d(src)
        d[src] = 0
        fr = src
        while len(fr):
            nb = self.nb[fr]
            v = d[fr][:, None] + self.nw[None]
            ok = nb >= 0
            if allow is not None:
                ok &= allow[np.maximum(nb, 0)]
            t, v = nb[ok], v[ok]
            better = v < d[t] - 1e-9
            t, v = t[better], v[better]
            np.minimum.at(d, t, v)
            fr = np.unique(t)
        return d

    def path(self, d, i):
        """Voxel path of steepest descent from voxel i to the source of the field d."""
        out = [int(i)]
        while d[i] > 0:
            nb = self.nb[i]
            ok = nb >= 0
            j = nb[ok][np.argmin(d[nb[ok]] + 1e-3 * self.nw[ok])]
            if d[j] >= d[i]:
                break
            i = int(j)
            out.append(i)
        return np.array(out)


def _flood(M, r, c):
    """Connected region (4-neighbour) of the mask M that holds cell (r, c)."""
    R = np.zeros_like(M)
    R[r, c] = True
    n0 = 0
    while True:
        for ax in (1, 0):
            m, s = (M, R) if ax else (M.T, R.T)
            st = m.copy()
            st[:, 1:] &= ~m[:, :-1]
            rid = np.cumsum(st.ravel()).reshape(m.shape) * m                 # run number, 0 = background
            hit = np.bincount(rid.ravel(), s.ravel(), rid.max() + 1) > 0
            hit[0] = False
            s = hit[rid]
            R = s if ax else s.T
        n = R.sum()
        if n == n0:
            return R
        n0 = n


def section(V, F, p, n, f, rmax, res=72):
    """Cut the mesh with the plane (p, n) and measure the region of the cut that holds p (or the nearest one).
    f = direction of 'front'. Returns None if nothing is cut, else c (centroid), area, r (equal-area radius), front/back/side extents measured from p
    along f and s = n x f, pca (long axis, ratio), clip (True if the region touches the window), hit (p itself is inside)."""
    n = n / np.linalg.norm(n)
    f = f - n * (f @ n)
    f = f / np.linalg.norm(f)
    s = np.cross(n, f)
    d = (V - p) @ n
    neg = d < 0
    k = neg[F].sum(1)
    Fc = F[(k == 1) | (k == 2)]                                              # every cut triangle counts: the inside test needs the whole outline
    dF = d[Fc]
    neg = dF < 0
    if not len(Fc):
        return None
    X = np.stack([(V[Fc] - p) @ s, (V[Fc] - p) @ f], 2)                      # (s, f) is right handed about n
    q = np.zeros((len(Fc), 3, 2))
    has = np.zeros((len(Fc), 3), bool)
    for k in range(3):
        j = (k + 1) % 3
        has[:, k] = neg[:, k] != neg[:, j]
        t = dF[:, k] / np.where(has[:, k], dF[:, k] - dF[:, j], 1)
        q[:, k] = X[:, k] + t[:, None] * (X[:, j] - X[:, k])
    # the edge that goes from below (neg) to above comes first or last: gives a consistent direction for outward faces
    up = np.array([[neg[:, k] & ~neg[:, (k + 1) % 3]] for k in range(3)])[:, 0].T
    a = q[np.arange(len(q)), np.argmax(up, 1)]
    b = q[np.arange(len(q)), np.argmax(has & ~up, 1)]
    cell = 2 * rmax / res
    y0, y1 = (a[:, 1] + rmax) / cell - 0.5, (b[:, 1] + rmax) / cell - 0.5
    lo, hi = np.minimum(y0, y1), np.maximum(y0, y1)
    r0, r1 = np.clip(np.ceil(lo), 0, res).astype(int), np.clip(np.ceil(hi), 0, res).astype(int)
    cnt = np.maximum(r1 - r0, 0)
    e = np.repeat(np.arange(len(a)), cnt)
    row = r0[e] + np.arange(len(e)) - np.repeat(np.cumsum(cnt) - cnt, cnt)
    tt = (row - y0[e]) / (y1[e] - y0[e])
    x = (a[e, 0] + tt * (b[e, 0] - a[e, 0]) + rmax) / cell - 0.5
    k = np.clip(np.ceil(x), 0, res).astype(int)
    D = np.zeros((res, res + 1))
    np.add.at(D, (row, k), np.sign(y1[e] - y0[e]))
    W = D.sum(1, keepdims=True) - np.cumsum(D, 1)[:, :res]                   # signed crossings to the right of each cell
    M = np.abs(W) > 0.5
    if not M.any():
        return None
    c0 = res / 2 - 0.5
    r_, c_ = int(round(c0)), int(round(c0))
    hit = bool(M[r_, c_])
    if not hit:
        I = np.argwhere(M)
        r_, c_ = I[((I - c0) ** 2).sum(1).argmin()]
    R = _flood(M, r_, c_)
    I = np.argwhere(R)
    xy = (np.stack([I[:, 1], I[:, 0]], 1) + 0.5) * cell - rmax               # (s, f)
    m = xy.mean(0)
    C = np.cov((xy - m).T) if len(xy) > 2 else np.eye(2) * cell ** 2
    C = C + np.eye(2) * cell ** 2 / 12
    w, Ev = np.linalg.eigh(C)
    area = len(xy) * cell ** 2
    return dict(c=p + s * m[0] + f * m[1], area=area, r=float(np.sqrt(area / np.pi)), s=(xy[:, 0].min() - cell / 2, xy[:, 0].max() + cell / 2),
                f=(xy[:, 1].min() - cell / 2, xy[:, 1].max() + cell / 2), long=s * Ev[0, 1] + f * Ev[1, 1], ratio=float(np.sqrt(w[1] / w[0])),
                clip=bool(R[0].any() or R[-1].any() or R[:, 0].any() or R[:, -1].any()), hit=hit, side=s, front=f, cell=cell, mask=R)


UP, LEFT, FRONT = np.array([0, 0, 1.0]), np.array([1.0, 0, 0]), np.array([0, -1.0, 0])


def keep_shells(V, F, lab, hole):
    """Drop open sheets (capes, skirts, hair cards) when the closed rest still is a whole body."""
    op = hole >= 0.12
    if not op.any() or op.all():
        return np.ones(len(F), bool)
    G = F[~op[lab]]
    a, b = V[G].reshape(-1, 3), V[F].reshape(-1, 3)
    return ~op[lab] if (np.ptp(a, 0) >= [0.8 * np.ptp(b[:, 0]), 0, 0.93 * np.ptp(b[:, 2])]).all() else np.ones(len(F), bool)


def smooth(P, k):
    P = np.array(P, float)
    for _ in range(k):
        P[1:-1] = (P[:-2] + 2 * P[1:-1] + P[2:]) / 4
    return P


def arclen(P):
    return np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])


class Body:
    def __init__(self, V, F, n=1.2e5):
        self.V, F, lab, hole = clean_mesh(V, F)
        keep = keep_shells(self.V, F, lab, hole)
        self.F, self.shell = F[keep], np.unique(lab[keep], return_inverse=True)[1].ravel()
        S = Solid(self.V, self.F, 1 / 90)
        self.S = S = Solid(self.V, self.F, float(np.clip((len(S.P) * S.h ** 3 / n) ** (1 / 3), 1 / 230, 1 / 110)))
        self.h = S.h
        # connected pieces of every horizontal voxel layer
        I = np.arange(len(S.P))
        E = np.concatenate([np.stack([I, S.nb[:, k]], 1) for k in np.flatnonzero(S.OFF[:, 2] == 0)[:4]])
        self.lab = lab = labels(len(I), E[E[:, 1] >= 0])
        n = lab.max() + 1
        cnt = np.bincount(lab, minlength=n)
        k = np.zeros(n, int)
        k[lab] = S.idx[:, 2]
        lo, hi = np.full((n, 3), np.inf), np.full((n, 3), -np.inf)
        np.minimum.at(lo, lab, S.P)
        np.maximum.at(hi, lab, S.P)
        c = np.stack([np.bincount(lab, S.P[:, i], n) for i in range(3)], 1) / cnt[:, None]
        mid = np.abs(S.P[:, 0]) <= S.h * 0.75
        md = np.bincount(lab[mid], minlength=n) * S.h / max(1, len(np.unique(S.idx[mid, 0])))
        self.pc = dict(k=k, n=cnt, lo=lo - S.h / 2, hi=hi + S.h / 2, c=c, mid=md, z=c[:, 2])
        self.nz = S.shape[2]
        self.z = S.o[2] + (np.arange(self.nz) + 0.5) * S.h
        # per layer: the piece on the mid plane: width, depth, area, mid depth, centre y, piece id, lo y, hi y
        pr = np.full((self.nz, 8), np.nan)
        for i in np.flatnonzero(md > 0):
            if np.isnan(pr[k[i], 0]) or md[i] > pr[k[i], 3]:
                pr[k[i]] = (hi[i, 0] - lo[i, 0] + S.h, hi[i, 1] - lo[i, 1] + S.h, cnt[i] * S.h ** 2, md[i], c[i, 1], i, lo[i, 1] - S.h / 2, hi[i, 1] + S.h / 2)
        self.pr = pr


def neck_level(B):
    """Going down from the crown: widest part of the head, then the narrowest level before the shoulders open."""
    w, z = B.pr[:, 0], B.z
    ok = np.flatnonzero(~np.isnan(w) & (z > 0.3))[::-1]
    top, best, bk = 0.0, np.inf, None
    for k in ok:
        if bk is None:
            top = max(top, w[k])
        if w[k] < 0.86 * top and w[k] < best and z[k] < z[ok[0]] - 0.05:
            best, bk = w[k], k
        if bk is not None and w[k] > 1.45 * best:
            break
    return bk, top


def crotch_level(B):
    """Lowest level from which the mid plane stays filled for 5 % of the height. Thighs that touch or overlap fill it only partly (up to 0.68 of
    the depth in the tests), a pelvis fills 0.7 or more; from there down to where the filling ends."""
    q = np.nan_to_num(B.pr[:, 3] / B.pr[:, 1])
    n = max(3, int(round(0.05 / B.h)))
    for k in range(B.nz):
        if B.z[k] > 0.02 and (q[k:k + n] >= 0.7).all():
            j = k
            while j > 0 and q[j - 1] >= 0.45 and B.z[k] - B.z[j - 1] <= 0.02:
                j -= 1
            return j
    return None


def leg_track(B, ck):
    """Follow the piece of each foot upwards, layer by layer, to the crotch. {side: dict of arrays by height} and the mask of leg voxels."""
    p, S = B.pc, B.S
    out, leg = {}, np.zeros(len(S.P), bool)
    up = np.flatnonzero(S.OFF[:, 2] == 1)
    for s, sg in (("L", 1), ("R", -1)):
        c = np.flatnonzero((p["z"] < 0.06) & (p["c"][:, 0] * sg > 0) & (p["k"] < ck))
        if not len(c):
            return None, leg
        k0 = p["k"][c].min()
        c = c[p["k"][c] <= k0 + 1]
        c = c[p["k"][c] == p["k"][c].max()]
        cur = [int(c[np.argmax(p["n"][c])])]
        chain = [cur]
        for k in range(p["k"][cur[0]] + 1, ck):
            nb = S.nb[np.flatnonzero(np.isin(B.lab, cur))][:, up]
            nx = [int(i) for i in np.unique(B.lab[nb[nb >= 0]]) if p["c"][i, 0] * sg > 0]
            if not nx:
                break
            cur = nx
            chain.append(cur)
        big = [max(q, key=lambda i: p["n"][i]) for q in chain]
        leg |= np.isin(B.lab, [i for q in chain for i in q])
        out[s] = dict(z=p["z"][big], x=p["c"][big, 0], y=p["c"][big, 1], a=p["n"][big] * S.h ** 2, w=(p["hi"] - p["lo"])[big, 0], d=(p["hi"] - p["lo"])[big, 1],
                      front=p["lo"][big, 1], back=p["hi"][big, 1], out=(p["hi"] if sg > 0 else p["lo"])[big, 0], inn=(p["lo"] if sg > 0 else p["hi"])[big, 0])
    return out, leg


def torso_seed(B, leg, zn, zc):
    S = B.S
    m = ~leg & (np.abs(S.P[:, 0]) < 0.03) & (np.abs(S.P[:, 2] - (0.45 * zc + 0.55 * zn)) < 0.03)
    src = np.flatnonzero(m)
    c = S.P[src].mean(0)
    return int(src[((S.P[src] - c) ** 2).sum(1).argmin()])


def level_sets(S, d, step):
    """Connected pieces of the level sets of the distance field d: piece label per voxel, voxel count and centre per piece."""
    fin = np.isfinite(d)
    lev = np.where(fin, np.floor(np.where(fin, d, 0) / step), -1).astype(int)
    I = np.arange(len(d))
    E = np.concatenate([np.stack([I, S.nb[:, k]], 1) for k in range(13)])
    E = E[(E[:, 1] >= 0)]
    E = E[(lev[E[:, 0]] == lev[E[:, 1]]) & (lev[E[:, 0]] >= 0)]
    lab = labels(len(d), E)
    n = np.bincount(lab)
    return lab, n, np.stack([np.bincount(lab, S.P[:, k]) for k in range(3)], 1) / n[:, None]


def limb_sections(B, path, ls, step, f=FRONT, rmin=0.018, lmin=0.06):
    """Centreline of a limb from its tip inwards: centres of the level sets along the path until they open into the trunk, then plane sections
    across that line. Returns centres (n,3) and sections."""
    lab, cnt, cen = ls
    q = lab[path]
    q = q[np.concatenate([[True], q[1:] != q[:-1]])]
    rad = np.sqrt(cnt[q] * B.h ** 3 / step / np.pi)
    end = len(q)
    s = step * np.arange(len(q))
    found = False
    side = cen[q][:, 0] * np.sign(B.S.P[path[0], 0])
    for i in range(4, len(q) - 1):                  # the trunk: the level set closes around the body, its centre jumps to the mid plane
        if s[i] > lmin and (side[i] < 0.45 * side[i - 1] and rad[i] > rmin and side[i - 1] > 0.02):
            base, end, found = np.median(rad[max(1, i - 9):max(2, i - 3)]), i, True
            while end > 6 and rad[end - 1] > 1.18 * base and i - end < 3:
                end -= 1
            break
    k = int(np.argmax(np.maximum.accumulate(cnt[q[:end]]) > 2))
    C, r0 = cen[q[k:end]], rad[k:end]
    if len(C) < 5:
        return C, [None] * len(C), found
    C = smooth(np.vstack([B.S.P[path[0]], C]), 5)
    s0 = arclen(C)
    g = np.linspace(0, s0[-1], max(8, int(round(s0[-1] / step)) + 1))
    C = np.stack([np.interp(g, s0, C[:, k]) for k in range(3)], 1)
    r0 = np.maximum(np.interp(g, s0[1:], r0), 0.006)
    sec = [None] * len(C)
    for it in range(3):
        w = max(1, int(round(np.median(r0) / step)))
        T = np.array([C[min(len(C) - 1, i + w)] - C[max(0, i - w)] for i in range(len(C))])
        T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-12)
        N = C.copy()
        for i in range(len(C)):
            x = section(B.V, B.F, C[i], T[i], f if abs(T[i] @ f) < 0.95 else UP, 3.2 * r0[i])
            if x is not None and (x["r"] > 2.0 * r0[i] or np.linalg.norm(x["c"] - C[i]) > 0.8 * r0[i]):
                x = None
            sec[i] = x
            if x is not None:
                N[i] = x["c"]
        C = smooth(N, 1 if it < 2 else 0)
        s = arclen(C)
    while len(C) > 6 and sec[-1] is None:
        C, sec = C[:-1], sec[:-1]
    return C, sec, found


def exit_dist(V, F, p, d):
    """Length of the ray from p along d until it leaves the solid (0 if p is outside): walks the signed crossings, so inner shells do not stop it."""
    d = d / np.linalg.norm(d)
    a = V[F[:, 0]]
    e1, e2 = V[F[:, 1]] - a, V[F[:, 2]] - a
    q = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, q)
    ok = np.abs(det) > 1e-14
    inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
    s = p - a
    u = np.einsum("ij,ij->i", s, q) * inv
    r = np.cross(s, e1)
    v = r @ d * inv
    t = np.einsum("ij,ij->i", e2, r) * inv
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-9)
    if not hit.any():
        return 0.0
    t, sg = t[hit], -np.sign(det[hit])              # + when the ray leaves through an outward face
    o = np.argsort(t)
    left = sg.sum() - np.cumsum(sg[o])              # winding number after each crossing
    if sg.sum() < 0.5:
        return 0.0
    k = np.flatnonzero(left < 0.5)
    return float(t[o][k[0]]) if len(k) else float(t.max())


def arm_solid(B, zn):
    """Voxel solid without the shells that belong to the head (hair, hood, hat, beard), so that no arm tip is looked for there."""
    F, V = B.F, B.V
    lab = B.shell
    k = lab.max() + 1
    if k == 1:
        return B.S, F
    T = V[F]
    ar = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    up = np.bincount(lab, ar * (T[:, :, 2].mean(1) > zn), k) / np.maximum(np.bincount(lab, ar, k), 1e-12)
    top = np.full(k, -1.0)
    np.maximum.at(top, lab, T[:, :, 2].max(1))
    head = (up > 0.5) & (top > zn + 0.03)
    if not head.any() or head.all():
        return B.S, F
    G = F[~head[lab]]
    return Solid(V, G, B.h), G


def arms(B, leg, zn, zc, step=0.011):
    """Tip, centreline and sections of both arms. Candidates for the tip are the points where the distance through the body has a local maximum,
    below the neck and outside the legs. The longest limb-like branch wins; a sheet (cape, hair) or a bulge of the trunk does not count."""
    S, F = arm_solid(B, zn)
    if S is not B.S:
        lg = np.zeros(len(S.P), bool)
        i = B.S.at(S.P)
        lg[i >= 0] = leg[i[i >= 0]]
        leg = lg
    B = Arm(B.V, F, S)
    allow = ~leg & (S.P[:, 2] < zn)
    d = S.geodesic(torso_seed(B, leg, zn, zc), allow)
    ls = level_sets(S, d, step)
    fin = np.isfinite(d)
    nd = np.where(S.nb >= 0, d[np.maximum(S.nb, 0)], -1)
    nd[~np.isfinite(nd)] = -1
    peak = fin & (d >= nd.max(1) - 1e-9)
    out = {}
    for s, sg in (("L", 1), ("R", -1)):
        free = (S.P[:, 0] * sg > 0.02) & peak
        best = None
        for _ in range(6):
            q = np.where(free, d + np.abs(S.P[:, 0]), -1)
            q[~fin] = -1
            i = int(q.argmax())
            if q[i] <= 0:
                break
            C, sec, found = limb_sections(B, S.path(d, i), ls, step)
            r = np.array([x["r"] if x else np.nan for x in sec])
            ra = np.array([x["ratio"] if x else np.nan for x in sec])
            v = ra[len(C) // 3:]
            a = dict(tip=S.P[i], C=C, sec=sec, s=arclen(C), r=r, ratio=ra, geo=float(d[i]), found=found, sheet=float(np.nanmedian(v)) if np.isfinite(v).any() else 9.0)
            ok = found and a["sheet"] < 3 and np.isfinite(r).mean() > 0.6 and np.nanmedian(r) < 0.08
            a["rank"] = a["s"][-1] * (1 if ok else 0.1)
            if best is None or a["rank"] > best["rank"]:
                best = a
            if ok and a["s"][-1] > 0.2:
                break
            free &= np.linalg.norm(S.P - S.P[i], axis=1) > 0.10
        out[s] = best
    return out


class Arm:
    """The part of a Body that the limb functions need, with another solid."""
    def __init__(self, V, F, S):
        self.V, self.F, self.S, self.h = V, F, S, S.h


def unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def ramp(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return float(t * t * (3 - 2 * t))


def fit_line(P):
    c = P.mean(0)
    u = np.linalg.svd(P - c)[2][0]
    return c, u * np.sign(u @ (P[-1] - P[0]))


def at(s, C, q):
    return np.array([np.interp(q, s, C[:, k]) for k in range(3)])


SIDE = (("L", 1), ("R", -1))


class G:
    def __init__(s, v):
        s.__dict__.update({k: v[k] for k in ("V", "F", "z", "pr", "nk", "ck", "L", "A", "h", "legP")})
        s.zn, s.zc = s.z[s.nk], s.z[s.ck]

    def ex(s, p, d):
        return exit_dist(s.V, s.F, np.asarray(p, float), np.asarray(d, float))


def leg_joints(B, L, sg):
    zc = B.zc
    f = lambda k, z: float(np.interp(z, L["z"], L[k]))
    sep = L["inn"] * sg > -0.5 * B.h
    zs = L["z"][sep].max() if sep.any() else zc
    top = min(zs, zc)
    w = sep & (L["z"] > top - 0.06) & (L["z"] <= top - 0.008)
    if w.sum() < 3:
        w = L["z"] > zc - 0.05
    xt, yt, rt = np.median(L["x"][w]), np.median(L["y"][w]), float(np.sqrt(np.median(L["a"][w]) / np.pi))
    zh = zc + 0.049
    k = int(np.argmin(np.abs(B.z - zh)))
    ylo, yhi = B.pr[k, 6], B.pr[k, 7]
    hip = np.array([xt, 0.5 * (yt + 0.005) + 0.5 * (yhi - 0.48 * (yhi - ylo)), zh])
    fp = B.legP[(B.legP[:, 2] < 0.03) & (B.legP[:, 0] * sg > 0)]
    c = fp[:, :2].mean(0)
    e = np.linalg.eigh(np.cov((fp[:, :2] - c).T))[1][:, 1]
    e = e * (1 if e[1] < 0 else -1)
    if abs(e[1]) < 0.7:
        e = np.array([0.0, -1.0])
    t = (fp[:, :2] - c) @ e
    ln = float(np.ptp(t) + B.h)
    heel, toe = c + e * t.min(), c + e * t.max()
    zz = np.linspace(0.02, min(0.22, 0.8 * zc), 60)
    fr = np.interp(zz, L["z"], L["front"])
    p0, p1 = np.array([fr[0], zz[0]]), np.array([fr[-1], zz[-1]])
    d = unit(p1 - p0)
    crease = zz[int(np.argmax((fr - p0[0]) * d[1] - (zz - p0[1]) * d[0]))]
    za = float(np.clip(0.33 * ln, 0.02, max(crease, 0.03)))
    q = (L["z"] > za + 0.03) & (L["z"] < za + 0.45 * (zc - za))
    yax = np.polyval(np.polyfit(L["z"][q], L["y"][q], 1), za) if q.sum() >= 4 else f("y", za)
    ha = heel + e * 0.23 * ln
    ank = np.array([f("x", za), 0.5 * ha[1] + 0.5 * yax, za])
    zk = hip[2] - 0.495 * (hip[2] - za)
    knee = np.array([f("x", zk), f("back", zk) - 0.55 * (f("back", zk) - f("front", zk)), zk])
    return dict(hip=hip, knee=knee, ankle=ank, ball=np.array([*(toe - e * 0.30 * ln), 0.012]), toe=np.array([*(toe - e * 0.02 * ln), 0.012])), dict(foot=np.array([*e, 0.0]), len=ln, rt=rt, crease=crease)


def run_len(M):
    """For every cell the number of filled cells in a row from it towards the end of axis 1 (itself included)."""
    n = M.shape[1]
    idx = np.where(~M, np.arange(n), n)
    nxt = np.minimum.accumulate(idx[:, ::-1], 1)[:, ::-1]
    return np.where(M, nxt - np.arange(n), 0)


def shoulder(B, A, sg):
    """Shoulder centre by a weighted fit on the frontal cut through the arm: depth under the top skin, depth inside the outer skin (arm hanging),
    offset from the axis of the upper arm, distance from the armpit along that axis."""
    C, s, r = A["C"], A["s"], A["r"]
    k = s > 0.75 * s[-1]
    k[-1] = False
    ra = float(np.nanmedian(r[k])) if np.isfinite(r[k]).any() else float(np.nanmedian(r))
    c, u = fit_line(C[k])
    a = c + u * ((C[-1] - c) @ u)
    ang = float(np.degrees(np.arcsin(np.clip(u[2], -1, 1))))
    lat, X = unit(np.cross(u, np.cross(UP, u))), LEFT * sg
    ts = np.arange(-0.04, 0.14, 0.004)
    down = np.array([B.ex(a + t * u, -lat) for t in ts])
    j = next((i for i in range(len(ts)) if down[i] > 1.5 * ra or (down[i] == 0 and ts[i] > 0.02)), None)
    td = ts[j] if j is not None else 0.045
    fat = max(0.0, ra - 0.028)
    hang = ramp(ang, 16, 36)
    du, dx = 0.015 + 0.6 * ra, 0.020 + 0.75 * ra
    t0 = td + 0.004 + 0.011 * hang + 2.2 * fat
    y = (a + u * t0)[1]
    for it in range(2):
        p0 = a + u * t0
        x = section(B.V, B.F, np.array([p0[0], y, p0[2]]), -FRONT, UP, 0.16, 160)
        if x is None:
            break
        M = x["mask"]                                                      # rows = up, columns = along side = (-FRONT) x UP
        n, cell = M.shape[0], x["cell"]
        gu = (np.arange(n) + 0.5) * cell - 0.16
        col = x["side"][0] * gu + p0[0]
        Z, Xc = np.meshgrid(gu + p0[2], col, indexing="ij")
        up = run_len(M.T).T * cell
        out = (run_len(M) if x["side"][0] * sg > 0 else run_len(M[:, ::-1])[:, ::-1]) * cell
        up = np.minimum(up, B.zn - Z)
        rx, rz = Xc - a[0], Z - a[2]
        n2 = np.hypot(u[0], u[2])
        t, q = (rx * u[0] + rz * u[2]) / n2, rx * lat[0] / max(np.hypot(lat[0], lat[2]), 1e-6) + rz * lat[2] / max(np.hypot(lat[0], lat[2]), 1e-6)
        sq, st = 0.006 + 0.022 * hang, 0.014 + 2.5 * fat
        cost = ((up - du) / 0.007) ** 2 + hang * ((out - dx) / 0.010) ** 2 + ((q - 0.004 - 0.010 * hang) / sq) ** 2 + ((t - t0) / st) ** 2
        cost = np.where(M & (Xc * sg > 0.02), cost, np.inf)
        i = np.unravel_index(int(np.argmin(cost)), cost.shape)
        S = np.array([Xc[i], y, Z[i]])
        dy = 0.5 * (B.ex(S, -FRONT) - B.ex(S, FRONT))
        y = y + np.clip(dy, -0.03, 0.03)
        S[1] = y
    else:
        return S, ra, dict(ang=ang, ra=ra, a=a, u=u, td=float(td), cost=float(cost[i]))
    return a + u * t0, ra, dict(ang=ang, ra=ra, a=a, u=u, td=float(td), cost=99.0)


def arm_joints(B, A, sg):
    C, s, r, ratio = A["C"], A["s"], A["r"], A["ratio"]
    S, ra, info = shoulder(B, A, sg)
    ss = np.concatenate([s, [s[-1] + max(np.linalg.norm(S - C[-1]), 0.005)]])
    CC = np.vstack([C, S])
    L = ss[-1]
    prior = 0.29 * L
    q = np.flatnonzero((s > 0.2 * L) & (s < 0.38 * L) & np.isfinite(r))
    sw = prior
    if len(q) >= 3:
        i0 = q[np.argmin(r[q])]
        m1, m2 = (s > 0.38 * L) & (s < 0.6 * L), (s > 0.08 * L) & (s <= s[i0])
        fore = np.nanmedian(r[m1]) if np.isfinite(r[m1]).any() else ra
        palm = np.nanmax(r[m2]) if np.isfinite(r[m2]).any() else r[i0]
        info["pinch"] = float(r[i0] / min(fore, palm))
        if r[i0] < 0.93 * min(fore, palm):
            i = i0
            while i > 0 and r[i - 1] < 1.12 * r[i0] and s[i - 1] > 0.2 * L:
                i -= 1
            sw = 0.7 * s[i] + 0.3 * prior
    W = at(ss, CC, sw)
    m = (s > sw + 0.012) & (s < s[-1] - 0.005)
    P, sp = C[m], s[m]
    best, E, fr = np.inf, None, 0.5
    for se in np.linspace(sw + 0.3 * (L - sw), sw + 0.7 * (L - sw), 41):
        t1 = np.where(sp <= se, (sp - sw) / (se - sw), (L - sp) / (L - se))[:, None]
        base = np.where((sp <= se)[:, None], (1 - t1) * W, (1 - t1) * S)
        E0 = (t1 * (P - base)).sum(0) / max((t1 ** 2).sum(), 1e-9)
        sse = ((P - base - t1 * E0) ** 2).sum() / max(len(P), 1)
        frac = (L - se) / (L - sw)
        cost = 6 * sse / 0.0016 ** 2 + ((frac - 0.505) / 0.03) ** 2
        if cost < best:
            best, E, fr = cost, E0, frac
    v1, v2 = unit(E - S), unit(W - E)
    bend = float(np.degrees(np.arccos(np.clip(v1 @ v2, -1, 1))))
    straight = unit(np.cross(unit(W - S), FRONT))
    hinge = straight
    if bend > 6:
        n_ = unit(np.cross(v1, v2))
        if n_ @ straight > 0:
            hinge = unit(ramp(bend, 6, 16) * n_ + (1 - ramp(bend, 6, 16)) * straight)
    info.update(bend=bend, frac=float(fr), sw=float(sw / L), L=float(L))
    return dict(shoulder=S, elbow=E, wrist=W), hinge, info


def neck_joints(B, J):
    w, z, nk, zn = B.pr[:, 0], B.z, B.nk, B.zn
    w0 = np.nanmin(w[max(0, nk - 2):nk + 3])
    lo = lambda f: next((z[i] for i in range(nk, 0, -1) if w[i] > f * w0), zn - 0.04)
    zb = 0.35 * lo(1.25) + 0.65 * lo(2.5)
    yn, ys = B.pr[nk, 4], 0.5 * (J["shoulder.L"][1] + J["shoulder.R"][1])
    chibi = ramp(w0, 0.11, 0.17)                     # a neck hidden under a big head: the level is that of the collar
    k = np.abs(z - zn) < 0.016
    base = np.array([0, (1 - chibi) * (yn + 0.018) + chibi * ys, (1 - chibi) * zb + chibi * zn])
    head = np.array([0, (1 - chibi) * (yn + 0.005) + chibi * ys, max(zn + 0.017, base[2] + 0.01)])
    return dict(neck=base, head=head)


def solve(v, sym=True):
    B = G(v)
    J, H, info = {}, {}, dict(zn=B.zn, zc=B.zc)
    for s, sg in SIDE:
        j, i = leg_joints(B, B.L[s], sg)
        J.update({f"{k}.{s}": p for k, p in j.items()})
        info["leg." + s] = i
        H[f"knee.{s}"] = unit(np.cross(i["foot"], unit(j["ankle"] - j["hip"])))
        j, h, i = arm_joints(B, B.A[s], sg)
        J.update({f"{k}.{s}": p for k, p in j.items()})
        H[f"elbow.{s}"] = h
        info["arm." + s] = i
    J.update(neck_joints(B, J))
    if sym:
        M = np.array([-1.0, 1, 1])
        for k in [k for k in J if k.endswith(".L")]:
            J[k] = (J[k] + J[k[:-1] + "R"] * M) / 2
            J[k[:-1] + "R"] = J[k] * M
        for k in ("knee", "elbow"):
            H[k + ".L"] = unit(H[k + ".L"] - H[k + ".R"] * M)
            H[k + ".R"] = -H[k + ".L"] * M
    return J, H, info

def frame(up, front):
    """Rows left, back, up: canonical = R @ world."""
    up, front = unit(up), np.asarray(front, float)
    front = unit(front - up * (front @ up))
    return np.stack([np.cross(up, front), -front, up])


def mid_plane(V, tol=0.012):
    """x of the mirror plane of points in the frame() orientation, and the share of points that have a mirror partner within tol."""
    P = V[np.linspace(0, len(V) - 1, min(len(V), 6000)).astype(int)]
    key = lambda Q: np.unique(np.floor(Q / tol).astype(np.int64) @ np.array([1, 4096, 4096 ** 2]))
    cell = key((P[:, None] + tol * np.array([(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)])).reshape(-1, 3))
    lo, hi = P[:, 0].min(), P[:, 0].max()
    best = (-1.0, 0.5 * (lo + hi))
    for c in [0.5 * (lo + hi)] + [float(q) for q in np.quantile(P[:, 0], np.linspace(0.42, 0.58, 17))] + [float(P[:, 0].mean())]:
        Q = P * [-1, 1, 1] + [2 * c, 0, 0]
        k = np.floor(Q / tol).astype(np.int64) @ np.array([1, 4096, 4096 ** 2])
        s = float(np.isin(k, cell).mean())
        if s > best[0] + 0.01:
            best = (s, c)
    return best[1], best[0]


def canonical(V, up, front, mid=None):
    """Points in the canonical frame plus the way back: P_world = (P / k + c) @ R. Returns Vc, R, c, k, mirror share."""
    R = frame(up, front)
    Q = V @ R.T
    k = 1 / np.ptp(Q[:, 2])
    share = 1.0
    if mid is None:
        mid, share = mid_plane((Q - Q.min(0)) * k)
        mid = mid / k + Q[:, 0].min()
    c = np.array([mid, 0.5 * (Q[:, 1].min() + Q[:, 1].max()), Q[:, 2].min()])
    return (Q - c) * k, R, c, k, share


def propose(V, F, up=(0, 0, 1), front=(0, -1, 0)):
    """Joints of a bare upright humanoid mesh, arms away from the body. Returns ({joint: world point}, {hinge: world axis}, info).
    Raises ValueError with the missing landmark when the body cannot be read."""
    Vc, R, c, k, share = canonical(np.asarray(V, float), up, front)
    B = Body(Vc, F)
    nk, _ = neck_level(B)
    if nk is None:
        raise ValueError("no neck found: the mesh is not an upright humanoid, or --up/--front is wrong")
    ck = crotch_level(B)
    if ck is None:
        raise ValueError("no crotch found: legs closed, a long skirt or robe, or not upright. Use the body mesh without clothes")
    L, leg = leg_track(B, ck)
    if L is None:
        raise ValueError("no two feet found left and right of the mid plane: check --front, remove props and ground")
    A = arms(B, leg, B.z[nk], B.z[ck])
    for s in "LR":
        if A[s] is None or A[s]["rank"] < 0.15:
            raise ValueError(f"no free arm on side {s}: the arm must stand away from the body (T-pose or A-pose)")
    v = dict(V=B.V, F=B.F, z=B.z, pr=B.pr, nk=nk, ck=ck, L=L, A=A, h=B.h, legP=B.S.P[leg])
    foot = v["legP"][v["legP"][:, 2] < 0.03][:, 0]
    if min((foot > 0).sum(), (foot < 0).sum()) < 5:
        raise ValueError("no foot on the ground plane on one side: remove helper geometry, props and ground from the mesh")
    raw, _, _ = solve(v, sym=False)
    J, H, info = solve(v)
    lost = [j for j, p in J.items() if not np.isfinite(p).all()]
    if lost:
        raise ValueError(f"no usable shape around {lost}: use a closed body mesh")
    M = np.array([-1.0, 1, 1])
    info["side_gap"] = {j: float(np.linalg.norm(raw[j + ".L"] - raw[j + ".R"] * M)) for j in ("hip", "knee", "ankle", "shoulder", "elbow", "wrist")}
    info["mirror"] = share
    info["height"] = 1 / k
    return {j: (p / k + c) @ R for j, p in J.items()}, {j: h @ R for j, h in H.items()}, info


def vnormals(V, F):
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    N = np.stack([np.bincount(F.ravel(), np.repeat(n[:, k], 3), len(V)) for k in range(3)], 1)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-20)


def xray(V, F, N, right, up, box, scale):
    """Fresnel X-ray: every surface layer adds light where it is seen edge-on. box = (umin, vmin, umax, vmax) in world units."""
    r, u = np.asarray(right, float), np.asarray(up, float)
    d = np.cross(r, u)
    w, h = int(np.ceil((box[2] - box[0]) * scale)), int(np.ceil((box[3] - box[1]) * scale))
    P = np.stack([(V @ r - box[0]) * scale, (box[3] - V @ u) * scale], 1)
    rim, lay = np.zeros(w * h), np.zeros(w * h)
    for t, x, y, b in tri_pixels(P[F], w, h):
        nn = (N[F[t]] * b[..., None]).sum(1)
        c = np.abs(nn @ d) / np.maximum(np.linalg.norm(nn, axis=1), 1e-9)
        i = y * w + x
        rim += np.bincount(i, (1 - np.minimum(c, 1)) ** 2.5, w * h)
        lay += np.bincount(i, minlength=w * h)
    rim, lay = rim.reshape(h, w), lay.reshape(h, w)
    g = 1 - np.exp(-1.1 * rim)
    a = np.zeros((h, w, 3)) + np.array([0.07, 0.08, 0.10])
    a += (lay > 0)[..., None] * np.array([0.07, 0.09, 0.12]) + g[..., None] * np.array([0.55, 0.70, 0.85])
    return np.clip(a, 0, 1), P

def views(up, front):
    up, front = np.asarray(up, float), np.asarray(front, float)
    left = np.cross(up, front)
    return {"front": (left, up), "side": (-front, up), "top": (left, -front)}


def picture(V, F, joints, path, up, front, bones=(), bad=(), extra=None, size=760):
    """X-ray sheet front / side / top. joints {name: point}; bones = pairs of names; bad = names drawn red; extra {name: point} drawn as blue rings."""
    N = vnormals(V, F)
    P = np.array(list(joints.values()))
    tiles, names = [], []
    for name, (r, u) in views(up, front).items():
        r, u = unit(r), unit(u)
        a = np.concatenate([V, P])
        lo, hi = np.array([(a @ r).min(), (a @ u).min()]), np.array([(a @ r).max(), (a @ u).max()])
        m = 0.03 * (hi - lo).max()
        sc = size / ((hi - lo).max() + 2 * m)
        box = (lo[0] - m, lo[1] - m, hi[0] + m, hi[1] + m)
        img, _ = xray(V, F, N, r, u, box, sc)
        to = lambda p: ((p @ r - box[0]) * sc, (box[3] - p @ u) * sc)
        for i, j in bones:
            if i in joints and j in joints:
                px.line(img, to(joints[i]), to(joints[j]), (0.95, 0.75, 0.25), 1)
        for q in (extra or {}).values():
            px.disc(img, to(q), 5, (0.3, 0.6, 1.0))
        for k, q in joints.items():
            px.disc(img, to(q), 4 if k in bad else 3, (1.0, 0.2, 0.15) if k in bad else (0.3, 1.0, 0.4))
        full = np.zeros((size, size, 3)) + 0.05
        h, w = min(size, img.shape[0]), min(size, img.shape[1])
        y0, x0 = (size - h) // 2, (size - w) // 2
        full[y0:y0 + h, x0:x0 + w] = img[:h, :w]
        tiles.append(full)
        names.append(name)
    return px.save(path, px.sheet(tiles, 3, names))


# ---------- judging existing joints ----------
PAIRS = ("hip", "knee", "ankle", "ball", "toe", "clavicle", "shoulder", "elbow", "wrist")
DIGITS = ("thumb", "index", "middle", "ring", "pinky")
BONES = [(f"{a}.{s}", f"{b}.{s}") for a, b in (("hip", "knee"), ("knee", "ankle"), ("ankle", "ball"), ("ball", "toe"), ("clavicle", "shoulder"), ("shoulder", "elbow"),
                                                ("elbow", "wrist")) + tuple((f"{f}{a}", f"{f}{b}") for f in DIGITS for a, b in ((1, 2), (2, 3), (3, "_tip"))) for s in "LR"]
BONES += [("pelvis", "neck"), ("neck", "head"), ("head", "crown")]
CHAINS = {"knee": ("hip", "ankle"), "elbow": ("shoulder", "wrist"), **{f"{f}{k}": (f"{f}{k - 1}", f"{f}3" if k == 2 else f"{f}_tip") for f in DIGITS[1:] for k in (2, 3)}}
# front fraction (0 back skin, 1 front skin): target, accepted range. Hand-made rigs differ, so these two tables give warnings, not errors
FRONT_FRACTION = {"hip": (0.50, 0.40, 0.60), "knee": (0.58, 0.44, 0.78), "ankle": (0.42, 0.30, 0.55), "wrist": (0.50, 0.38, 0.62),
                  "elbow": (0.38, 0.25, 0.55), "shoulder": (0.50, 0.38, 0.70), "digit": (0.50, 0.35, 0.70)}
# distance from the section centre / equal-area radius
ECCENTRIC = {"knee": 0.60, "elbow": 0.60, "wrist": 0.45, "ankle": 0.50, "digit": 0.65}
# segment length in % of the body height, realistic adults
LENGTHS = {("hip", "knee"): (21, 26), ("knee", "ankle"): (22.5, 26), ("shoulder", "elbow"): (13.5, 17), ("elbow", "wrist"): (13.5, 16.5)}
WIDTHS = {"hip": (8.5, 13.5), "shoulder": (18, 23)}
LANDMARK = dict(hip=3.5, knee=3.0, ankle=3.0, shoulder=3.5, elbow=3.0, wrist=3.0, neck=3.5, head=3.5)      # % of height, warning


def bend_at(a, b, c):
    """Bend in degrees at b, unit normal u x v, and the offset of b from the line a-c."""
    u, v = unit(b - a), unit(c - b)
    n = np.cross(u, v)
    w = unit(c - a)
    return float(np.degrees(np.arctan2(np.linalg.norm(n), u @ v))), unit(n), (b - a) - w * ((b - a) @ w)


def judge(V, F, joints, axes=None, lengths=None, up=(0, 0, 1), front=(0, -1, 0), style="realistic", landmarks=True, unit_mm=1000.0):
    """Findings for joints {common name: world point}, axes {name: rows local X, Y, Z in world}, lengths {name: bone length}.
    Returns dict(findings, checked, not_checked, hinge_axis, proposal)."""
    M = np.array([-1.0, 1, 1])
    R = frame(up, front)
    pairs = [j[:-2] for j in joints if j.endswith(".L") and j[:-1] + "R" in joints]
    if not pairs:
        raise ValueError("no left/right joint pair is mapped: pass --map")
    mid = float(np.median([(R @ (np.asarray(joints[j + ".L"], float) + joints[j + ".R"]))[0] / 2 for j in pairs]))
    Vc, R, c, k, _ = canonical(np.asarray(V, float), up, front, mid)
    Vc, Fc, _, _ = clean_mesh(Vc, F)
    J = {j: (R @ np.asarray(p, float) - c) * k for j, p in joints.items()}
    X = {j: np.asarray(a, float) @ R.T for j, a in (axes or {}).items()}
    out, skipped = [], {}
    world = lambda p: (np.asarray(p) / k + c) @ R
    mm = lambda d: float(d / k * unit_mm)

    def add(level, check, j, value, limit, fix, to=None):
        f = dict(level=level, check=check, joint=j, value=round(float(value), 2), limit=limit, fix=fix)
        if to is not None:
            f["move_mm"] = [round(mm(q), 1) for q in (np.asarray(to) - J[j]) @ R]
            f["to"] = [float(f"{q:.6g}") for q in world(to)]
        out.append(f)

    # sides
    swapped = [j for j in pairs if J[j + ".L"][0] < J[j + ".R"][0] - 0.004]
    if swapped and len(swapped) == len(pairs):
        for j in swapped:
            add("error", "side", j + ".L", J[j + ".L"][0] * 100, "> 0 %H", "every left joint lies on the right: --front is wrong or all side names are swapped")
    else:
        for j in swapped:
            add("error", "side", j + ".L", J[j + ".L"][0] * 100, "> 0 %H", "left and right are swapped: rename the two bones", J[j + ".R"])
    for j in swapped:                                                  # judge the rest as if the names were right
        for d in (J, X):
            if j + ".L" in d and j + ".R" in d:
                d[j + ".L"], d[j + ".R"] = d[j + ".R"], d[j + ".L"]

    # zero length
    for j, q in (lengths or {}).items():
        if q * k < 1e-3:
            add("error", "length", j, mm(q * k), "> 0.1 %H", "zero-length bone: move the tail to the next joint")

    # body rules
    prop = {}
    if landmarks:
        try:
            P, _, _ = propose(V, F, up, front)
            prop = {j: (R @ p - c) * k for j, p in P.items()}
        except ValueError as e:
            skipped["landmark"] = str(e)
    else:
        skipped["landmark"] = "switched off"
    for j, lim in LANDMARK.items():
        for n in (j + ".L", j + ".R", j):
            if n in J and n in prop:
                d = float(np.linalg.norm(J[n] - prop[n])) * 100
                if d > lim:
                    add("error" if d > 2.5 * lim else "warning", "landmark", n, d, f"<= {lim} %H", "far from where the body shape puts this joint: look at the picture, then move it", prop[n])

    # inside, front fraction, centring
    solid = [j for j in J if not j.endswith(("_tip.L", "_tip.R")) and j.split(".")[0] not in ("toe", "ball", "crown", "pelvis")]
    inside = dict(zip(solid, winding(Vc, Fc, np.array([J[j] for j in solid])) > 0.5))
    for j in solid:
        b, s = (j[:-2], j[-2:]) if j[-2:] in (".L", ".R") else (j, "")
        kind = "digit" if b[:-1] in DIGITS[1:] and b[-1] in "23" else b
        p, x, to = J[j], None, prop.get(j)
        if kind in ECCENTRIC or kind == "hip":
            n = UP
            if kind not in ("ankle", "hip"):
                a, e = CHAINS[b] if b in CHAINS else ("elbow", "middle1")
                if a + s not in J:
                    continue
                n = unit(p - J[a + s])
                n = unit(n + unit(J[e + s] - p)) if e + s in J else n
            f = FRONT if abs(n @ FRONT) < 0.8 else UP
            w = 0.022 if kind == "digit" else 0.12 if kind != "hip" else 0.25
            x = section(Vc, Fc, p, n, f, w, 96)
            if x is not None and x["clip"] and kind != "hip":
                x = section(Vc, Fc, p, n, f, 2 * w, 128)
            to = x["c"] if x is not None else to
        if not inside[j]:
            gap = float(np.linalg.norm(Vc - p, axis=1).min())
            add("error", "inside", j, gap * 100, "0 %H from the skin", "the joint lies outside the body: move it to the middle of the limb", to)
            continue
        if x is not None and not x["hit"]:                              # overlapping or open shells: the outline around the joint cannot be read
            skipped["section " + j] = "no clean cross-section here"
            continue
        if kind == "shoulder":
            y0, y1 = exit_dist(Vc, Fc, p, -FRONT), exit_dist(Vc, Fc, p, FRONT)
            ff, depth, ax = y0 / max(y0 + y1, 1e-9), y0 + y1, FRONT
        elif x is not None:
            depth, ax = x["f"][1] - x["f"][0], x["front"]
            ff = -x["f"][0] / depth
        else:
            continue
        t, w0, w1 = FRONT_FRACTION[kind]
        if not w0 <= ff <= w1:
            add("warning", "front_fraction", j, ff, f"{w0}-{w1}", f"too close to the {'back' if ff < t else 'front'} skin: move along the depth to {t}", p + ax * (t - ff) * depth)
        if kind in ECCENTRIC:
            ecc, most = float(np.linalg.norm(x["c"] - p)) / x["r"], ECCENTRIC[kind]
            if ecc > most:
                lat = x["side"] * ((x["c"] - p) @ x["side"])
                add("warning", "centring", j, ecc, f"<= {most} radius", "off the axis of the limb: move to the middle sideways, keep the front fraction", p + lat + ax * (t - ff) * depth)

    # left against right
    for j in pairs:
        a, b = J[j + ".L"], J[j + ".R"]
        g = float(np.linalg.norm(a * M - b))
        if g > 1e-3:
            bad = {q["joint"] for q in out if q["check"] != "side"}
            s, o = (".L", b * M) if j + ".L" in bad and j + ".R" not in bad else (".R", a * M)
            if j in prop or j + ".L" in prop:
                s, o = (".L", b * M) if np.linalg.norm(a - prop[j + ".L"]) > np.linalg.norm(b - prop[j + ".R"]) else (".R", a * M)
            add("error" if g > 0.01 else "warning", "symmetry", j + s, mm(g), f"<= {mm(1e-3):.3g} mm", "left and right differ: mirror the good side", o)

    # pre-bend and hinge axis
    dev = {}
    for b, (a, e) in CHAINS.items():
        for s in (".L", ".R"):
            if not all(q + s in J for q in (a, b, e)):
                continue
            p, sg = J[b + s], 1 if s == ".L" else -1
            deg, n, off = bend_at(J[a + s], p, J[e + s])
            limb, rev = b in ("knee", "elbow"), False
            if limb:
                d = FRONT if b == "knee" else -FRONT
                half = float(np.linalg.norm(J[e + s] - J[a + s])) / 2
                good = p - off + d * half * np.tan(np.radians(1.5))
                if deg < 1:
                    add("warning", "pre_bend", b + s, deg, ">= 1 deg", f"straight limb gives IK no plane: move the {b} {'forward' if b == 'knee' else 'back'}", good)
                elif deg > 1.5 and off @ d < -0.3 * np.linalg.norm(off):
                    rev = True
                    add("error", "pre_bend", b + s, -deg, "> 0 deg", f"the {b} bends the wrong way: move it {'forward' if b == 'knee' else 'back'} across the line {a}-{e}", good)
            if b + s not in X:
                continue
            bent = deg > (8 if limb else 10) and not rev
            y = unit(J[e + s] - p)
            if bent:
                h = n
            elif limb:
                h = LEFT if b == "knee" else np.cross(unit(J[e + s] - J[a + s]), FRONT)
            else:
                continue
            h = unit(h - y * (h @ y))
            ang = [float(np.degrees(np.arccos(min(1.0, abs(unit(X[b + s][i]) @ h))))) for i in (0, 2)]
            dev.setdefault(b if limb else "digits", []).append((b + s, ang, bent, h, deg))
    hinge_axis = {}
    for b, L in dev.items():
        i = int(np.argmin(np.sum([q[1] for q in L], 0)))
        hinge_axis[b] = "XZ"[i]
        for j, ang, bent, h, deg in L:
            w, e = (40, 999) if b == "digits" else (8, 20) if bent else (15, 999)      # a guessed axis gives a warning only
            if ang[i] > w:
                add("error" if ang[i] > e else "warning", "hinge", j, ang[i], f"<= {w} deg", f"local {'XZ'[i]} is not the bend axis: turn the roll so that it is")
                out[-1]["hinge"] = [round(float(q), 4) for q in h @ R]

    # roll mirrored
    rows = []
    for j in pairs:
        if j + ".L" in X and j + ".R" in X:
            y, z = unit(X[j + ".R"][1]), X[j + ".L"][2] * M
            z, zr = unit(z - y * (z @ y)), unit(X[j + ".R"][2])
            rows.append((j, float(np.degrees(np.arccos(np.clip(z @ zr, -1, 1))))))
    if rows:
        flip = np.median([a for _, a in rows]) > 90
        for j, a in rows:
            a = 180 - a if flip else a
            if a > 1:
                add("error" if a > 10 else "warning", "roll_mirror", j + ".R", a, "<= 1 deg", "roll differs from the mirrored left bone: symmetrize or copy the roll")

    # proportions
    if style == "realistic":
        for (a, b), (lo, hi) in LENGTHS.items():
            v = [float(np.linalg.norm(J[a + s] - J[b + s])) * 100 for s in (".L", ".R") if a + s in J and b + s in J]
            if v and not lo <= np.mean(v) <= hi:
                add("advice", "proportion", b + ".L", np.mean(v), f"{lo}-{hi} %H", f"{a}-{b} length is outside realistic adults")
        for a, (lo, hi) in WIDTHS.items():
            if a in pairs:
                v = float(np.linalg.norm(J[a + ".L"] - J[a + ".R"])) * 100
                if not lo <= v <= hi:
                    add("advice", "proportion", a + ".L", v, f"{lo}-{hi} %H", f"{a} spacing is outside realistic adults")
    else:
        skipped["proportion"] = "stylised body"
    if not X:
        skipped["hinge, roll_mirror"] = "no bone axes"
    rank = dict(error=0, warning=1, advice=2)
    out.sort(key=lambda q: rank[q["level"]])
    return dict(findings=out, not_checked=skipped, hinge_axis=hinge_axis, proposal={j: world(p) for j, p in prop.items()})
