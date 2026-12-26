"""tracks.py - pose tracks for the animation bench: rotation maths, forward and inverse kinematics, resampling.

numpy only, no bpy, and no import of the tool under test. A Track holds the armature-space matrix of every bone on every frame.
Faults edit those matrices; basis() turns them back into location / quaternion / scale keys of a constraint-free rig.
"""
import numpy as np


# ---------- rotations (last axes 3x3, quaternions w x y z) ----------
def quat(R):
    """Rotation matrices (..., 3, 3) -> unit quaternions (..., 4)."""
    R = np.asarray(R, float)
    m = R.reshape(-1, 3, 3)
    q = np.empty((len(m), 4))
    d = np.stack([m[:, 0, 0] + m[:, 1, 1] + m[:, 2, 2], m[:, 0, 0], m[:, 1, 1], m[:, 2, 2]], 1)
    k = d.argmax(1)
    for c in range(4):
        s = k == c
        if not s.any():
            continue
        a = m[s]
        if c == 0:
            t = np.sqrt(np.maximum(1 + d[s, 0], 1e-20)) * 2
            q[s] = np.stack([t / 4, (a[:, 2, 1] - a[:, 1, 2]) / t, (a[:, 0, 2] - a[:, 2, 0]) / t, (a[:, 1, 0] - a[:, 0, 1]) / t], 1)
        else:
            i = c - 1
            j, l = (i + 1) % 3, (i + 2) % 3
            t = np.sqrt(np.maximum(1 + a[:, i, i] - a[:, j, j] - a[:, l, l], 1e-20)) * 2
            v = np.empty((s.sum(), 4))
            v[:, 0] = (a[:, l, j] - a[:, j, l]) / t
            v[:, 1 + i] = t / 4
            v[:, 1 + j] = (a[:, j, i] + a[:, i, j]) / t
            v[:, 1 + l] = (a[:, l, i] + a[:, i, l]) / t
            q[s] = v
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    q[q[:, 0] < 0] *= -1
    return q.reshape(R.shape[:-2] + (4,))


def mat(q):
    q = np.asarray(q, float)
    q = q / np.linalg.norm(q, axis=-1, keepdims=True)
    w, x, y, z = np.moveaxis(q, -1, 0)
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], -1),
                     np.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], -1),
                     np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1)], -2)


def rot(axis, deg):
    """Rotation about `axis` (..., 3) by degrees (broadcast)."""
    a = np.asarray(axis, float)
    a = a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-12)
    h = np.radians(np.asarray(deg, float)) / 2
    a, h = np.broadcast_arrays(a, h[..., None] if np.ndim(deg) else h)
    h = h[..., 0]
    return mat(np.concatenate([np.cos(h)[..., None], a * np.sin(h)[..., None]], -1))


def rotvec(R):
    """Rotation matrices -> rotation vectors in degrees."""
    q = quat(R)
    s = np.linalg.norm(q[..., 1:], axis=-1)
    ang = 2 * np.degrees(np.arctan2(s, q[..., 0]))
    return q[..., 1:] / np.maximum(s, 1e-12)[..., None] * ang[..., None]


def align(a, b):
    """Smallest rotation that takes direction a onto direction b."""
    a = a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-12)
    b = b / np.maximum(np.linalg.norm(b, axis=-1, keepdims=True), 1e-12)
    v = np.cross(a, b)
    s, c = np.linalg.norm(v, axis=-1), (a * b).sum(-1)
    return rot(np.where(s[..., None] > 1e-9, v, np.array([1.0, 0, 0])), np.degrees(np.arctan2(s, c)))


def slerp(p, q, t):
    d = (p * q).sum(-1, keepdims=True)
    q = np.where(d < 0, -q, q)
    d = np.clip(np.abs(d), 0, 1)
    w = np.arccos(d)
    s = np.sin(w)
    t = np.asarray(t, float)[..., None] if np.ndim(t) else t
    lin = s < 1e-5
    s = np.where(lin, 1, s)
    r = np.where(lin, p * (1 - t) + q * t, (np.sin((1 - t) * w) * p + np.sin(t * w) * q) / s)
    return r / np.linalg.norm(r, axis=-1, keepdims=True)


def smooth(x):
    """0..1 ease with zero speed and acceleration at both ends (minimum-jerk curve)."""
    x = np.clip(x, 0, 1)
    return x ** 3 * (10 - 15 * x + 6 * x * x)


def bump(n, a, b, ramp=None):
    """Window of n frames: 0 outside a..b, 1 in the middle, eased over `ramp` frames at both ends."""
    f = np.arange(n, dtype=float)
    r = max(ramp if ramp is not None else (b - a) / 3.0, 1e-6)
    return smooth((f - a) / r) * smooth((b - f) / r)


# ---------- tracks ----------
class Track:
    """names, parent (index or -1), rest (B,4,4), M (T,B,4,4), fps, roles {role: bone name}, loop flag, up/forward axes."""

    def __init__(self, names, parent, rest, M, fps, roles, loop=False, lengths=None, up=(0, 0, 1), scale=None):
        self.names, self.parent = list(names), list(parent)
        self.rest, self.M, self.fps = np.array(rest, float), np.array(M, float), float(fps)
        self.roles, self.loop = dict(roles), loop
        self.lengths = np.array(lengths if lengths is not None else np.zeros(len(names)), float)
        self.up = np.asarray(up, float)
        self.S = np.ones((len(self.M), len(self.names), 3)) if scale is None else np.array(scale, float)
        self.ix = {n: i for i, n in enumerate(self.names)}

    def copy(self):
        return Track(self.names, self.parent, self.rest, self.M, self.fps, self.roles, self.loop, self.lengths, self.up, self.S)

    @property
    def T(self):
        return len(self.M)

    def b(self, role):
        n = self.roles.get(role, role)
        return self.ix.get(n)

    def has(self, *roles):
        return all(self.b(r) is not None for r in roles)

    def subtree(self, i):
        out = [i]
        for k in range(len(self.names)):
            p = k
            while p >= 0 and p != i:
                p = self.parent[p]
            if p == i and k != i:
                out.append(k)
        return out

    def head(self, role):
        return self.M[:, self.b(role), :3, 3].copy()

    def tail(self, role):
        i = self.b(role)
        return self.M[:, i, :3, 3] + self.M[:, i, :3, 1] * self.lengths[i]

    def rest_head(self, role):
        return self.rest[self.b(role), :3, 3].copy()

    # ----- local channels
    def basis(self):
        """Location (T,B,3), quaternion (T,B,4, sign continuous) and scale keys that rebuild M on a constraint-free rig."""
        T, B = self.T, len(self.names)
        loc, q = np.zeros((T, B, 3)), np.zeros((T, B, 4))
        for i in range(B):
            p = self.parent[i]
            rel = self.rest[i] if p < 0 else np.linalg.inv(self.rest[p]) @ self.rest[i]
            base = rel[None].repeat(T, 0) if p < 0 else self.M[:, p] @ rel
            m = np.linalg.inv(base) @ self.M[:, i]
            loc[:, i], q[:, i] = m[:, :3, 3], quat(m[:, :3, :3])
        for t in range(1, T):
            f = (q[t] * q[t - 1]).sum(-1) < 0
            q[t, f] *= -1
        return loc, q, self.S

    def from_basis(self, loc, q, scale=None):
        """New Track of the same rig from local channels."""
        T, B = len(loc), len(self.names)
        M = np.zeros((T, B, 4, 4))
        L = np.zeros((T, B, 4, 4))
        L[..., :3, :3], L[..., :3, 3], L[..., 3, 3] = mat(q), loc, 1
        done = set()
        while len(done) < B:
            for i in range(B):
                p = self.parent[i]
                if i in done or (p >= 0 and p not in done):
                    continue
                M[:, i] = (self.rest[i] if p < 0 else M[:, p] @ (np.linalg.inv(self.rest[p]) @ self.rest[i])) @ L[:, i]
                done.add(i)
        return Track(self.names, self.parent, self.rest, M, self.fps, self.roles, self.loop, self.lengths, self.up,
                     np.ones((T, B, 3)) if scale is None else scale)

    def at(self, frames):
        """Pose at fractional frames (slerp in local space), a new Track."""
        f = np.clip(np.asarray(frames, float), 0, self.T - 1)
        i = np.minimum(np.floor(f).astype(int), max(self.T - 2, 0))
        j = np.minimum(i + 1, self.T - 1)
        w = f - i
        loc, q, s = self.basis()
        ww = w[:, None, None]
        return self.from_basis(loc[i] * (1 - ww) + loc[j] * ww, slerp(q[i], q[j], np.repeat(w[:, None], q.shape[1], 1)),
                               s[i] * (1 - ww) + s[j] * ww)

    # ----- edits in armature space
    def move(self, bones, d):
        """Shift a set of bones by d (T,3) or (3,)."""
        X = self.M[:, bones]
        X[..., :3, 3] += np.broadcast_to(d, (self.T, 3))[:, None]
        self.M[:, bones] = X

    def turn(self, bones, pivot, R):
        """Rotate a set of bones about pivot (T,3) by R (T,3,3)."""
        X = np.zeros((self.T, 4, 4))
        X[:, :3, :3], X[:, 3, 3] = R, 1
        X[:, :3, 3] = pivot - np.einsum("tij,tj->ti", R, pivot)
        self.M[:, bones] = X[:, None] @ self.M[:, bones]

    def limb(self, a, b, c):
        """Bone index sets that move with a two-bone limb: (upper only, lower only, end and everything below it)."""
        ia, ib, ic = self.b(a), self.b(b), self.b(c)
        end = self.subtree(ic)
        low = [k for k in self.subtree(ib) if k not in end]
        up = [k for k in self.subtree(ia) if k not in end and k not in low]
        return up, low, end

    def reach(self, a, b, c, target, bend=None, keep_end=True, weight=None):
        """Two-bone IK: bring the end joint (head of c) to target (T,3). The bend plane stays unless `bend` (T,3) is given.
        The end bone keeps its world rotation. weight (T,) limits the change to some frames."""
        up, low, end = self.limb(a, b, c)
        H, K, A = self.head(a), self.head(b), self.head(c)
        if weight is not None:
            target = A + (target - A) * np.asarray(weight, float)[:, None]
        la, lb = np.linalg.norm(K - H, axis=1), np.linalg.norm(A - K, axis=1)
        d = target - H
        dist = np.linalg.norm(d, axis=1)
        n = d / np.maximum(dist, 1e-12)[:, None]
        dc = np.clip(dist, np.abs(la - lb) + 1e-9, (la + lb) * (1 - 1e-7))
        k = K - H if bend is None else np.broadcast_to(bend, K.shape)
        k = k - (k * n).sum(1, keepdims=True) * n
        kl = np.linalg.norm(k, axis=1)
        ok = kl > 1e-5 * la
        if not ok.all():  # straight limb: borrow the plane from the nearest bent frame
            g = np.where(ok)[0]
            if len(g):
                near = g[np.abs(np.arange(len(k))[:, None] - g[None]).argmin(1)]
                k = np.where(ok[:, None], k, k[near])
                k = k - (k * n).sum(1, keepdims=True) * n
        k = k / np.maximum(np.linalg.norm(k, axis=1), 1e-12)[:, None]
        x = (la ** 2 + dc ** 2 - lb ** 2) / (2 * dc)
        y = np.sqrt(np.maximum(la ** 2 - x ** 2, 0))
        K2 = H + n * x[:, None] + k * y[:, None]
        A2 = H + n * dc[:, None]
        same = np.linalg.norm(target - A, axis=1) + np.linalg.norm(K2 - K, axis=1) < 1e-9 * (la + lb)
        R1 = align(K - H, K2 - H)
        R1[same] = np.eye(3)
        self.turn(up, H, R1)
        Rl = align(A - K, A2 - K2)
        Rl[same] = np.eye(3)
        self.turn(low, K, Rl)
        self.move(low, K2 - K)
        if keep_end:
            self.move(end, target - A)
        else:
            self.turn(end, A, Rl)
            self.move(end, A2 - A)
        return A2

    # ----- simple measures used to place faults (independent of the tool)
    def leg_length(self):
        a, b, c = (self.rest_head(r + ".L") for r in ("thigh", "shin", "foot"))
        return float(np.linalg.norm(a - b) + np.linalg.norm(b - c))

    def flexion(self, a, b, c):
        """Angle between the two limb segments in degrees, 0 = straight."""
        u, v = self.head(b) - self.head(a), self.head(c) - self.head(b)
        return np.degrees(np.arctan2(np.linalg.norm(np.cross(u, v), axis=1), (u * v).sum(1)))

    def low_height(self, side, front=False):
        """Lowest of ankle, toe joint and toe tip along `up` for one foot."""
        p = "front_" if front else ""
        h = [self.head(p + "foot." + side) @ self.up, self.tail(p + "foot." + side) @ self.up]
        if self.b(p + "toe." + side) is not None:
            h.append(self.tail(p + "toe." + side) @ self.up)
        return np.min(h, 0)

    def stances(self, side, tol=0.03, front=False, least=3):
        """Runs of frames in which the foot stays within tol x leg length of its own lowest level."""
        h = self.low_height(side, front)
        ok = h < np.percentile(h, 3) + tol * self.leg_length()
        out, s = [], None
        for i, v in enumerate(list(ok) + [False]):
            if v and s is None:
                s = i
            elif not v and s is not None:
                if i - s >= least:
                    out.append((s, i - 1))
                s = None
        return out
