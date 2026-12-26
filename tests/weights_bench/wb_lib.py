"""Shared numpy helpers of the weights bench: rotations, plane rings, closed volumes, linear blend skinning. No pack tool in here."""
import numpy as np


# ---------------------------------------------------------------- vectors and rigid motions
def unit(v):
    v = np.asarray(v, float)
    return v / max(float(np.linalg.norm(v)), 1e-30)


def rot(axis, deg):
    a, t = unit(axis), np.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * (K @ K)


def rot_between(d0, d1):
    """(axis, degrees) of the smallest rotation d0 -> d1."""
    d0, d1 = unit(d0), unit(d1)
    c = np.cross(d0, d1)
    s = np.linalg.norm(c)
    if s < 1e-9:
        c = np.cross(d0, [1, 0, 0] if abs(d0[0]) < 0.9 else [0, 1, 0])
    return unit(c), float(np.degrees(np.arctan2(s, d0 @ d1)))


def about(p, R):
    """4x4 of the rotation R about the point p."""
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, np.asarray(p, float) - R @ np.asarray(p, float)
    return M


def fk(head, parent, rots):
    """World deltas (nb,4,4) of a pose. rots = {bone index: [3x3 in rest world axes, ...]}, each about the bone's own rest head."""
    n = len(head)
    G, done = np.tile(np.eye(4), (n, 1, 1)), np.zeros(n, bool)

    def go(b):
        if done[b]:
            return
        p = parent[b]
        P = np.eye(4)
        if p >= 0:
            go(p)
            P = G[p]
        L = np.eye(4)
        for R in rots.get(b, []):
            L = about(head[b], R) @ L
        G[b] = P @ L
        done[b] = True
    for b in range(n):
        go(b)
    return G


def lbs(V, W, D):
    """Linear blend skinning. V (n,3) rest, W (n,nb), D (nb,4,4) rest -> posed."""
    M = (W @ D.reshape(len(D), 16)).reshape(-1, 4, 4)
    return np.einsum("nij,nj->ni", M[:, :3, :3], V) + M[:, :3, 3]


# ---------------------------------------------------------------- topology
def weld_ids(V, eps):
    """Vertices closer than about eps get one id: same cell in one of two shifted grids, chained by union."""
    n = len(V)
    A, B = [], []
    for off in (0.0, 0.5):
        _, first, inv = np.unique(np.floor(V / eps + off).astype(np.int64), axis=0, return_index=True, return_inverse=True)
        A.append(np.arange(n))
        B.append(first[inv.ravel()])
    return components(n, np.concatenate(A), np.concatenate(B))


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


def edges_of(T):
    e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
    return np.unique(e, axis=0)


def areas(V, T):
    return 0.5 * np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1)


def vert_area(V, T):
    a = np.repeat(areas(V, T) / 3, 3)
    return np.bincount(T.ravel(), a, minlength=len(V))


def normals(V, T):
    f = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    n = np.zeros_like(V)
    for k in range(3):
        np.add.at(n, T[:, k], f)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)


# ---------------------------------------------------------------- plane ring and closed volume
def ring(V, T, p, a, near):
    """Loop where the plane (p, a) cuts the welded triangles T, the one round `near`: (i, j, lam) in loop order, or None."""
    s = (V - p) @ a
    s = np.where(np.abs(s) < 1e-12, 1e-12, s)
    st = s[T] > 0
    cut = T[st.any(1) & ~st.all(1)]
    if not len(cut):
        return None
    nx, n = {}, len(V)
    for t in cut:
        k = []
        for i, j in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            if (s[i] > 0) != (s[j] > 0):
                k.append(int(min(i, j)) * n + int(max(i, j)))
        if len(k) == 2 and k[0] != k[1]:
            nx.setdefault(k[0], []).append(k[1])
            nx.setdefault(k[1], []).append(k[0])
    seen, best = set(), None
    u = unit(np.cross(a, [1, 0, 0] if abs(a[0]) < 0.9 else [0, 1, 0]))
    w = np.cross(a, u)
    for k0 in nx:
        if k0 in seen:
            continue
        loop, k = [k0], k0
        seen.add(k0)
        while True:
            step = [q for q in nx[k] if q not in seen]
            if not step:
                break
            k = step[0]
            seen.add(k)
            loop.append(k)
        if len(loop) < 3:
            continue
        L = np.array(loop)
        i, j = L // n, L % n
        lam = s[i] / (s[i] - s[j])
        P = V[i] + (V[j] - V[i]) * lam[:, None]
        Q = np.stack([(P - near) @ u, (P - near) @ w], 1)
        ang = np.arctan2(Q[:, 1], Q[:, 0])
        turn = abs(((np.diff(np.append(ang, ang[0])) + np.pi) % (2 * np.pi) - np.pi).sum()) / (2 * np.pi)
        far = np.linalg.norm(Q, axis=1)
        key = (turn < 0.5, float(far.min() if turn < 0.5 else far.mean()))      # loops round the point first, then the closest
        if best is None or key < best[0]:
            best = (key, (i, j, lam))
    return best[1] if best else None


def ring_pts(V, r):
    i, j, lam = r
    return V[i] + (V[j] - V[i]) * lam[:, None]


def loop_area(P):
    """Length of the vector area: exact for planar loops, the projected area for bent ones."""
    Q = P - P.mean(0)
    return 0.5 * float(np.linalg.norm(np.cross(Q, np.roll(Q, -1, 0)).sum(0)))


def boundary(T):
    """Directed boundary edges of an oriented triangle set (i -> j whose twin is missing)."""
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    m = int(T.max()) + 1 if len(T) else 1
    k, r = e[:, 0] * m + e[:, 1], e[:, 1] * m + e[:, 0]
    return e[~np.isin(k, r)]


def closed_volume(V, T, B, lab):
    """Volume of the triangles T closed by a fan per boundary loop (B = boundary edges, lab = loop id of every edge)."""
    c0 = V[T].reshape(-1, 3).mean(0)
    X = V - c0
    v = np.einsum("ij,ij->i", X[T[:, 0]], np.cross(X[T[:, 1]], X[T[:, 2]])).sum()
    if len(B):
        n = lab.max() + 1
        cnt = np.maximum(np.bincount(lab, minlength=n), 1)
        C = np.stack([np.bincount(lab, X[B[:, 0], k], minlength=n) for k in range(3)], 1) / cnt[:, None]
        v += np.einsum("ij,ij->i", C[lab], np.cross(X[B[:, 1]], X[B[:, 0]])).sum()
    return v / 6


def loop_ids(B):
    if not len(B):
        return np.zeros(0, int)
    u, inv = np.unique(B.ravel(), return_inverse=True)
    inv = inv.reshape(-1, 2)
    lab = components(len(u), inv[:, 0], inv[:, 1])
    return lab[inv[:, 0]]


# ---------------------------------------------------------------- fits
def rigid_residual(P, Q):
    """Largest distance left after the best rigid motion P -> Q (Kabsch)."""
    a, b = P - P.mean(0), Q - Q.mean(0)
    U, _, Vt = np.linalg.svd(a.T @ b)
    S = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt)) or 1])
    return float(np.linalg.norm(a @ (U @ S @ Vt) - b, axis=1).max())


def nearest(Q, P, k=1, block=2_000_000):
    """Brute-force k nearest points of P for every Q: (index, distance)."""
    out_i, out_d = [], []
    step = max(block // max(len(P), 1), 1)
    pp = (P * P).sum(1)
    for s in range(0, len(Q), step):
        q = Q[s:s + step]
        d = (q * q).sum(1)[:, None] + pp - 2 * q @ P.T
        i = np.argpartition(d, min(k, d.shape[1]) - 1, 1)[:, :k] if k < d.shape[1] else np.argsort(d, 1)
        dd = np.take_along_axis(d, i, 1)
        o = np.argsort(dd, 1)
        out_i.append(np.take_along_axis(i, o, 1))
        out_d.append(np.sqrt(np.maximum(np.take_along_axis(dd, o, 1), 0)))
    return np.concatenate(out_i), np.concatenate(out_d)
