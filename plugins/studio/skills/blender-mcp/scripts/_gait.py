"""_gait - numpy-only human walk and run for gait_clip.py: measured joint curves in, planted feet and a carried body out.

Space: x = character's left, y = back, z = up, origin on the ground under the hips, unit = hip-joint height H. Every segment is a rotation
matrix whose identity is "standing upright, arms hanging, foot flat and pointing forward" (columns: hinge axis, normal, minus the long axis).
Method: the foot rolls without slipping over the real sole (heel, flat, ball, toe tip) at the measured foot pitch; the pelvis height and
fore-aft offset are solved so that the stance knee and thigh follow the measured curves on THIS leg length and foot; the swing leg is the
measured one bent onto the two contacts; a two-bone solver with an explicit knee direction closes the leg.
"""
import numpy as np

from _gait_data import RUN, RUN_STANCE, RUN_STEP, RUN_X, WALK, WALK_STANCE, WALK_STEP, WALK_WIDTH, WALK_X

D2R = np.pi / 180
G = 9.81
NO_SLIP = 0.955  # real heels still slide about 3 cm forward after touching down; a planted foot needs a step shorter by that much


# ------------------------------------------------------------------ small maths (batched)
def rx(a):
    a = np.asarray(a, float)
    c, s, o, i = np.cos(a), np.sin(a), np.zeros_like(a), np.ones_like(a)
    return np.stack([np.stack([i, o, o], -1), np.stack([o, c, -s], -1), np.stack([o, s, c], -1)], -2)


def ry(a):
    a = np.asarray(a, float)
    c, s, o, i = np.cos(a), np.sin(a), np.zeros_like(a), np.ones_like(a)
    return np.stack([np.stack([c, o, s], -1), np.stack([o, i, o], -1), np.stack([-s, o, c], -1)], -2)


def rz(a):
    a = np.asarray(a, float)
    c, s, o, i = np.cos(a), np.sin(a), np.zeros_like(a), np.ones_like(a)
    return np.stack([np.stack([c, -s, o], -1), np.stack([s, c, o], -1), np.stack([o, o, i], -1)], -2)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def limb(d, h):
    """Segment rotation from its long axis d (pointing to the far joint) and the hinge axis h (character's left at rest)."""
    z = -unit(d)
    x = unit(h - (h * z).sum(-1, keepdims=True) * z)
    return np.stack([x, np.cross(z, x), z], -1)


def mv(R, v):
    return np.einsum("...ij,...j->...i", R, v)


def two_bone(root, target, forward, l1, l2, stretch=0.9995):
    """(upper direction, lower direction, hinge, target distance / leg length). `forward` is where the middle joint points."""
    v = target - root
    d = np.linalg.norm(v, axis=-1, keepdims=True)
    e = v / np.maximum(d, 1e-9)
    D = np.clip(d, abs(l1 - l2) * 1.0005 + 1e-9, (l1 + l2) * stretch)
    f = unit(forward - (forward * e).sum(-1, keepdims=True) * e)
    c = np.clip((l1 * l1 + D * D - l2 * l2) / (2 * l1 * D), -1, 1)
    up = e * c + f * np.sqrt(1 - c * c)
    return up, unit(e * D - up * l1), np.cross(f, e), d[..., 0] / (l1 + l2)


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def series(tab, x, ph):
    """Evaluate one table channel at speed x and phases ph (0..1)."""
    kind, rows = tab
    r = np.asarray(rows, float)
    c = r[0] + r[1] * x + r[2] * x * x
    n = (len(c) - 1) // 2
    k = {"n": np.arange(1, n + 1), "e": 2 * np.arange(1, n + 1), "o": 2 * np.arange(n) + 1}[kind[0]]
    a = 2 * np.pi * np.asarray(ph, float)[..., None] * k
    return c[0] + np.cos(a) @ c[1:n + 1] + np.sin(a) @ c[n + 1:]


def hull_low(pts):
    """Lower convex hull of (forward, up) points, back to front."""
    p = sorted({(round(float(a), 6), round(float(b), 6)) for a, b in pts})
    h = []
    for q in p:
        while len(h) > 1 and (h[-1][0] - h[-2][0]) * (q[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0]) <= 1e-12:
            h.pop()
        h.append(q)
    return np.array(h)


class Roll:
    """A rigid sole (lower hull in the foot's own plane) rolling on the ground without slip. pose(angle) -> where a body point goes."""

    def __init__(self, hull, ref):
        """ref: hull abscissa that keeps its ground position while the sole lies flat."""
        self.h = hull
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(hull, axis=0), axis=1))]
        i = int(np.argmin(np.abs(hull[:, 0] - ref) + 10 * np.abs(hull[:, 1] - hull[:, 1].min())))
        self.g = s - s[i] + hull[i, 0]

    def __call__(self, th, pts):
        """th [n] radians (toes up +), pts [n, 2] or [2] in the flat pose -> [n, 2] in the rolled pose."""
        th = np.asarray(th, float)
        c, s = np.cos(th), np.sin(th)
        up = s[:, None] * self.h[:, 0] + c[:, None] * self.h[:, 1]
        i = np.argmin(up + 1e-9 * np.abs(self.h[:, 0] - self.h[:, 0].mean()), 1)
        d = np.broadcast_to(pts, (len(th), 2)) - self.h[i]
        return np.stack([self.g[i] + c * d[:, 0] - s * d[:, 1], s * d[:, 0] + c * d[:, 1]], -1)


class HumanGait:
    """geo (all in hip heights): hip [2,3], l1 [2], l2 [2], ankle_h, sole (hull of the whole foot), toe (hull of the toe part) or None,
    ball (forward, up) of the toe joint, hip_z. Side 0 is the character's left."""

    def __init__(self, geo, gait="walk", vhat=0.42, cycle=None):
        self.g, self.run = geo, gait == "run"
        self.T = RUN if self.run else WALK
        cx, dx = RUN_X if self.run else WALK_X
        lo, hi = ((0.60, 1.80) if self.run else (0.18, 0.72))
        self.vhat, self.x = vhat, (np.clip(vhat, lo, hi) - cx) / dx
        self.clamped = not lo <= vhat <= hi
        a, b = RUN_STEP if self.run else WALK_STEP
        step = a * np.clip(vhat, lo, hi) ** b * NO_SLIP
        base = 2 * step / np.clip(vhat, lo, hi)
        if vhat < lo:  # slower than the data: people keep shortening the step and slowing the cadence together
            base *= (lo / max(vhat, 0.02)) ** 0.6
        self.cycle = cycle or base  # in sqrt(H/g)
        self.stride = vhat * self.cycle
        st = RUN_STANCE if self.run else WALK_STANCE
        self.beta0 = float(np.clip(st[0] + st[1] * self.x + st[2] * self.x ** 2, 0.25, 0.75))
        beta = np.clip(self.beta0, 0.22, 0.80) if self.run else max(self.beta0, 0.52)
        self.beta, self.strike = np.array([beta, beta]), np.array([0.0, 0.5])
        self.width = max(0.040, 0.55 * geo["min_width"]) if self.run else max(WALK_WIDTH, geo["min_width"])
        self.toe_out = np.deg2rad(6.0)
        self.roll_foot = Roll(geo["sole"], geo["sole"][np.argmin(geo["sole"][:, 1]), 0])
        self.roll_toe = Roll(geo["toe"], geo["ball"][0]) if geo.get("toe") is not None else None
        self.u = np.zeros(6)
        self.lift = np.zeros(2)
        self.heel = [None, None]
        self._solve()

    # ---- phases
    def leg_phase(self, p, s):
        return np.mod(np.asarray(p, float) - self.strike[s], 1.0)

    def norm_phase(self, ph, s):
        """The leg's own phase mapped so that its toe-off meets the toe-off of the data."""
        b, b0 = self.beta[s], self.beta0
        return np.where(ph <= b, ph * b0 / b, b0 + (ph - b) * (1 - b0) / (1 - b))

    def c(self, name, ph):
        return series(self.T[name], self.x, ph)

    # ---- targets of the legs, degrees
    def leg_norm(self, ph, s):
        """Measured thigh and shank angle (deg)."""
        q = self.norm_phase(ph, s)
        return self.c("thigh", q), self.c("shank", q)

    def pitch(self, ph, s):
        """(foot pitch, toe pitch to the ground) in degrees; exactly flat between foot-flat and heel-off."""
        q = self.norm_phase(ph, s)
        f = self._foot(q)
        t = self.c("toe", q) if not self.run else self._run_toe(q, f)
        st = ph <= self.beta[s]
        flat = smooth((np.abs(f) - 2.0) / 6.0)
        w = np.where(st, 1.0, smooth(1 - (ph - self.beta[s]) / 0.05) + smooth((ph - 0.95) / 0.05))
        f = f * (1 + (flat - 1) * w)
        if self.heel[s] is not None:  # heel rise that lets the stance leg keep its measured bend on this rig
            b = self.beta[s]
            t0, v0 = self.heel[s]
            f = np.where(st, np.where(ph / b >= t0[0], np.interp(ph / b, t0, v0), np.maximum(f, 0)),
                         f + (v0[-1] - self._pushed(b, s)) * smooth(1 - (ph - b) / (0.35 * (1 - b))))
        # toes: with the heel up they stay on the ground until the last part of the stance; with the toes up they never go below the foot
        roll = smooth((ph / self.beta[s] - 0.80) / 0.20)
        tip = np.where(f < 0, np.maximum(np.minimum(t, 0) * roll, f), np.maximum(t, f))
        rest = np.where(f > 0, np.maximum(t, f), np.clip(t, f, f + 45))
        k = smooth((ph - self.beta[s]) / 0.10) * smooth((1 - ph) / 0.02 + 0.0)
        return f, np.where(st, tip, tip_end(self, s, ph, t, f, roll) * (1 - k) + rest * k)

    def _foot(self, q):
        """Measured foot pitch, smaller for a foot without a toe bone."""
        return self.c("foot", q) * (self.g.get("pitch_scale", 1.0) if self.roll_toe is None else 1.0)

    def _pushed(self, b, s):
        return float(self._foot(self.norm_phase(np.array([b]), s))[0])

    def _run_toe(self, q, f):
        """No toe marker in the running data: extended before landing, flat in stance, tip roll at the end, level with the foot in swing."""
        b = self.beta0
        return np.where(q < 0.45 * b, f + 10 * (1 - q / (0.45 * b)), np.where(q < b, -22 * smooth((q / b - 0.80) / 0.20), f + 22 * smooth(1 - (q - b) / 0.15) + 10 * smooth((q - 0.85) / 0.15)))

    # ---- contact
    def rolled(self, f_deg, t_deg):
        """Ankle (forward, up) from the planted ankle column for a foot pitch and a toe pitch in contact, and the toe joint."""
        f, t = np.deg2rad(f_deg), np.deg2rad(np.minimum(t_deg, 0))
        an = np.array([0.0, self.g["ankle_h"]])
        a_heel = self.roll_foot(np.maximum(f, 0) if self.roll_toe is not None else f, an)
        if self.roll_toe is None:
            return a_heel
        b0 = np.asarray(self.g["ball"], float)
        J = self.roll_toe(t, b0)
        d = an - b0
        c, s = np.cos(f), np.sin(f)
        a_ball = J + np.stack([c * d[0] - s * d[1], s * d[0] + c * d[1]], -1)
        return np.where((f > 0)[:, None], a_heel, a_ball)

    def heading(self, s):
        g = self.toe_out * (1 if s == 0 else -1)
        return np.array([np.sin(g), -np.cos(g), 0.0])

    def stance_ankle(self, ph, s):
        """Planted ankle in the frame that moves with the hips, [n, 3]."""
        f, t = self.pitch(np.minimum(ph, self.beta[s]), s)
        r = self.rolled(f, t)
        mid = self.beta[s] / 2 + self.u[1] / max(self.stride, 1e-6)
        y0 = self.stride * (mid - ph)  # forward position of the planted ankle column
        h = self.heading(s)
        out = r[:, :1] * h + np.stack([np.full(len(r), (1 if s == 0 else -1) * self.width / 2), -y0, r[:, 1]], -1)
        return out

    # ---- pelvis
    def pelvis(self, p):
        q, x = np.asarray(p, float), self.x
        e = 0.001
        up = series(self.T["up"], x, q)
        up = (up - self.T_mean("up")) * e
        a = 2 * np.pi * q
        u = self.u
        z = u[0] + up + u[2] * np.cos(2 * a) + u[3] * np.sin(2 * a) + u[4] * np.cos(4 * a) + u[5] * np.sin(4 * a)
        lat = self.c("lat", q) * e
        fwd = self.c("fwd", q) * e
        rot = self.c("rot", q) * D2R
        lst = self.c("list", q) * D2R
        tilt = (self.c("tilt", q) - (self.T_mean("tilt") if self.run else 0) + (6.0 if self.run else 0)) * D2R
        R = rz(-rot) @ ry(-lst) @ rx(tilt)
        return np.stack([lat, -fwd, z], -1), R

    def T_mean(self, name):
        r = np.asarray(self.T[name][1], float)
        return r[0, 0] + r[1, 0] * self.x + r[2, 0] * self.x ** 2

    def hip(self, p, s):
        P, R = self.pelvis(p)
        return P + mv(R, self.g["hip"][s] - self.g["hip"].mean(0)), R

    # ---- the ankle at any time
    def ankle(self, p, s):
        """Ankle path; a swing foot whose toes would dip below the ground is carried higher by that much."""
        A = self._path(p, s)
        sw = self.leg_phase(p, s) > self.beta[s]
        A[sw, 2] += np.maximum(-self.sole_low(p, s, A)[sw], 0)
        return A

    def _path(self, p, s):
        ph = self.leg_phase(p, s)
        out = np.zeros((len(ph), 3))
        st = ph <= self.beta[s]
        if st.any():
            out[st] = self.stance_ankle(ph[st], s)
        sw = ~st
        if sw.any():
            out[sw] = self._reach(ph[sw], s, self._free(ph[sw], s) + self._bend(ph[sw], s))
        return out

    def _free(self, ph, s):
        """Swing ankle straight from the measured thigh and shank, hung from this rig's hip."""
        th, sh = self.leg_norm(ph, s)
        H, _ = self.hip(ph + self.strike[s], s)
        a, b = np.deg2rad(th), np.deg2rad(sh)
        l1, l2 = self.g["l1"][s], self.g["l2"][s]
        sg = 1 if s == 0 else -1
        t = (ph - self.beta[s]) / (1 - self.beta[s])
        x = np.full(len(ph), sg * self.width / 2) + sg * 0.012 * np.sin(np.pi * t) ** 2
        return np.stack([x, H[:, 1] - l1 * np.sin(a) - l2 * np.sin(b), H[:, 2] - l1 * np.cos(a) - l2 * np.cos(b)], -1)

    def _bend(self, ph, s):
        """Cubic correction that joins the measured swing to both contacts in position and velocity, plus clearance."""
        b = self.beta[s]
        W, e = 1 - b, 1e-4
        a0 = self.stance_ankle(np.array([b - 2 * e, b - e]), s)
        f0 = self._free(np.array([b, b + e]), s)
        # the next contact: phase 0 of the following step, seen from this cycle
        a1 = self.stance_ankle(np.array([0.0, e]), s)
        f1 = self._free(np.array([1 - e, 1.0 - 1e-9]), s)
        va, vf = (a0[1] - a0[0]) / e, (f0[1] - f0[0]) / e
        d0, m0 = a0[1] + va * e - f0[0], (va - vf) * W
        d1, m1 = a1[0] - f1[1], ((a1[1] - a1[0]) - (f1[1] - f1[0])) / e * W
        t = ((ph - b) / W)[:, None]
        # position errors fade over the whole swing, speed differences only near the contact they belong to
        w0, w1 = 0.30, 0.28
        s0, s1 = np.clip(t / w0, 0, 1), np.clip((t - 1 + w1) / w1, 0, 1)
        c = (1 - smooth(t)) * d0 + smooth(t) * d1 + w0 * m0 * s0 * (1 - s0) ** 2 + w1 * m1 * s1 * s1 * (s1 - 1)
        c[:, 2] += self.lift[s] * 16 * (t[:, 0] * (1 - t[:, 0])) ** 2
        return c

    def _reach(self, ph, s, A):
        """Pull a swing ankle back along the leg when it is almost out of reach, more gently towards both contacts."""
        H, _ = self.hip(ph + self.strike[s], s)
        t = (ph - self.beta[s]) / (1 - self.beta[s])
        L = self.g["l1"][s] + self.g["l2"][s]
        v = A - H
        d = np.linalg.norm(v, axis=1)
        lim, k = 0.9992 * L, 0.004 * L
        x = np.maximum(d - (lim - k), 0)
        dd = np.where(x > 0, lim - k * np.exp(-x / k), d)
        return A + v * ((dd / d - 1) * np.where(d > lim, 1, smooth(t / 0.05) * smooth((1 - t) / 0.05)))[:, None]

    def sole_low(self, p, s, A):
        """Lowest sole point above the ground for phases p with the ankle at A."""
        f, t = self.pitch(self.leg_phase(p, s), s)
        f, t = np.deg2rad(f), np.deg2rad(t)
        an = np.array([0.0, self.g["ankle_h"]])
        rel = self.g["heel_part"] - an if self.roll_toe is not None else self.g["sole"] - an
        low = (np.sin(f)[:, None] * rel[:, 0] + np.cos(f)[:, None] * rel[:, 1]).min(1)
        if self.roll_toe is not None:
            b0 = np.asarray(self.g["ball"], float)
            d = b0 - an
            jz = np.sin(f) * d[0] + np.cos(f) * d[1]
            rt = self.g["toe"] - b0
            low = np.minimum(low, jz + (np.sin(t)[:, None] * rt[:, 0] + np.cos(t)[:, None] * rt[:, 1]).min(1))
        return A[:, 2] + low

    # ---- fit of the pelvis height
    def _knee(self, H, A, s):
        """Knee flexion and thigh angle (deg) of a leg from hip H to ankle A; a leg that cannot reach counts as bent backwards."""
        l1, l2 = self.g["l1"][s], self.g["l2"][s]
        d = np.linalg.norm(A - H, axis=1)
        L = l1 + l2
        k = 180 - np.degrees(np.arccos(np.clip((l1 * l1 + l2 * l2 - np.minimum(d, L * 0.99999) ** 2) / (2 * l1 * l2), -1, 1)))
        c = np.clip((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1, 1)
        e = (A - H) / d[:, None]
        return k - np.maximum(d / L - 0.9985, 0) * 2500, np.degrees(np.arctan2(-e[:, 1], -e[:, 2]) + np.arccos(c))

    def _solve(self):
        """Pelvis height curve and fore-aft offset from the first two thirds of each stance, then the heel rise that closes the last third."""
        g = self.g
        n = 60
        self.u[0] = g["hip_z"] * 0.975
        P = np.arange(n) / n
        act = [0, 1, 2, 3, 4, 5]
        reg = np.array([150, 150, 90, 90]) * (1.0 if not self.run else 5.0)

        def res(u):
            self.u = u
            r = []
            for s in (0, 1):
                ph = self.leg_phase(P, s)
                on = ph <= self.beta[s]
                H, _ = self.hip(P[on], s)
                k, ang = self._knee(H, self.stance_ankle(ph[on], s), s)
                th, sh = self.leg_norm(ph[on], s)
                w = 1 - 0.88 * smooth((ph[on] / self.beta[s] - 0.58) / 0.14)
                r.append(w * (k - np.maximum(th - sh, 3.0)))
                r.append((1 + 3 * w) * np.minimum(k - 1.5, 0))
                r.append(1.2 * w * (ang - th))
            r.append(reg * u[2:])
            return np.concatenate(r)

        u, lam = self.u.copy(), 1e-3
        f = res(u)
        for _ in range(40):
            J = np.zeros((len(f), len(act)))
            for j, i in enumerate(act):
                v = u.copy()
                v[i] += 1e-5
                J[:, j] = (res(v) - f) / 1e-5
            while True:
                A = J.T @ J
                v = u.copy()
                v[act] += np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-9), -J.T @ f)
                fn = res(v)
                if fn @ fn < f @ f or lam > 1e6:
                    break
                lam *= 5
            done = abs(f @ f - fn @ fn) < 1e-7 * (f @ f)
            if fn @ fn < f @ f:
                u, f = v, fn
            lam = max(lam * 0.2, 1e-9)
            if done:
                break
        self.u = u
        self.fit_rms = float(np.sqrt(np.mean(f ** 2)))
        for s in (0, 1):  # heel rise of the last part of the stance, as the smoothest path that keeps the measured knee
            t = np.linspace(0.54, 1, 33)
            ph = t * self.beta[s]
            H, _ = self.hip(ph + self.strike[s], s)
            th, sh = self.leg_norm(ph, s)
            want, raw = np.maximum(th - sh, 3.0), np.minimum(self._foot(self.norm_phase(ph, s)), 0)
            cand = -np.r_[np.arange(0, 12, 0.25), np.arange(12, 100, 0.5)]
            cost = np.zeros((len(cand), len(t)))
            for i, c in enumerate(cand):
                self.heel[s] = (t, np.full(len(t), c))
                k, _ = self._knee(H, self.stance_ankle(ph, s), s)
                cost[i] = (k - want) ** 2 + (0.8 * (c - raw)) ** 2
            cost[1:, 0] = 1e9
            d = cand[:, None] - cand[None, :]
            acc, back = cost[:, 0], []
            for j in range(1, len(t)):
                q = acc[None, :] + 1.5 * (d - (raw[j] - raw[j - 1])) ** 2 + np.where(d > 0.01, 40.0, 0)
                back.append(q.argmin(1))
                acc = q.min(1) + cost[:, j]
            i = int(acc.argmin())
            path = [i]
            for b in back[::-1]:
                i = int(b[i])
                path.append(i)
            c = cand[np.array(path[::-1])]
            ker = np.exp(-0.5 * (np.arange(-3, 4) / 1.3) ** 2)
            c = np.convolve(np.r_[np.zeros(3), c, c[-1] + (c[-1] - c[-2]) * np.arange(1, 4)], ker / ker.sum(), mode="valid")
            c[0] = 0.0
            self.heel[s] = (t, c)
        # swing clearance: about 1.3 % of the hip height is what people keep under the toe
        want = 0.013 if not self.run else 0.02
        for s in (0, 1):
            for _ in range(4):
                b = self.beta[s]
                ph = b + (1 - b) * np.linspace(0.28, 0.62, 40)
                bump = 16 * (((ph - b) / (1 - b)) * (1 - (ph - b) / (1 - b))) ** 2
                add = ((want - self.sole_low(ph + self.strike[s], s, self._path(ph + self.strike[s], s))) / bump).max()
                if add < 1e-4:
                    break
                self.lift[s] += add

    # ---- everything, at the phases p
    def sample(self, p):
        """Segment rotations and positions at global phases p (0..1, 1 = closing pose)."""
        p = np.asarray(p, float)
        g = self.g
        P, R = self.pelvis(p)
        n = len(p)
        out = {"pelvis_pos": P, "pelvis": R, "thigh": [], "shank": [], "foot": [], "toe": [], "uarm": [], "farm": [], "hand": [], "clav": [],
               "contact": np.zeros((2, n), bool), "foot_pitch": np.zeros((2, n)), "ankle": [], "stretch": np.zeros((2, n))}
        fw = -R[:, :, 1]
        for s in (0, 1):
            sg = 1 if s == 0 else -1
            H = P + mv(R, g["hip"][s] - g["hip"].mean(0))
            A = self.ankle(p, s)
            h = self.heading(s)
            ph = self.leg_phase(p, s)
            pole = unit(0.55 * h + 0.45 * fw)
            d1, d2, hinge, st = two_bone(H, A, pole, g["l1"][s], g["l2"][s])
            f, t = self.pitch(ph, s)
            yaw = rz(np.full(n, sg * self.toe_out))
            out["thigh"].append(limb(d1, hinge))
            out["shank"].append(limb(d2, hinge))
            out["foot"].append(yaw @ rx(-f * D2R))
            out["toe"].append(yaw @ rx(-t * D2R))
            out["ankle"].append(A)
            out["contact"][s] = ph <= self.beta[s] + 1e-9
            out["foot_pitch"][s], out["stretch"][s] = f, st
        self._upper(p, out)
        return out

    def _upper(self, q, out):
        n = len(q)
        c = self.c
        if self.run:
            k = np.clip((self.vhat - 0.6) / 0.9, 0, 1.2)
            # running trunk: no marker data in the set; chest counter-rotation and arm range from the literature values quoted in the notes
            trot = -(8.0 + 4.0 * k) * np.cos(2 * np.pi * (q - 0.02))
            tlist = -(2.0 + 1.0 * k) * np.sin(2 * np.pi * (q + 0.03))
            lean = 6.0 + 4.0 * k + 1.2 * np.cos(4 * np.pi * (q - 0.18))
        else:
            trot, tlist, lean = c("trot", q), c("tlist", q), c("lean", q)
        out["chest"] = rz(-trot * D2R) @ ry(-tlist * D2R) @ rx(lean * D2R)
        out["belly"] = rz(-0.25 * trot * D2R) @ ry(-0.1 * tlist * D2R) @ rx((lean * 0.8) * D2R)
        bob = np.cos(4 * np.pi * (q - 0.30))
        out["head"] = rz(-0.30 * trot * D2R) @ ry(-0.25 * tlist * D2R) @ rx((0.25 * lean + (2.0 if not self.run else 3.0) + (1.0 + 1.0 * self.run) * bob) * D2R)
        for s in (0, 1):
            sg = 1 if s == 0 else -1
            ph = np.mod(q - (0.0 if s == 0 else 0.5), 1.0)
            flex, abd, elb, pro = self.arm(ph)
            lag = 0.05
            _, _, e2, _ = self.arm(ph - lag)
            f2 = self.arm(ph - lag)[0]
            wrist = np.clip((f2 + e2) - (flex + elb), -14, 14) * 0.8
            iota = np.deg2rad(18.0 if not self.run else 26.0) * sg
            yaw = -0.6 * trot * D2R
            d = np.stack([sg * np.tan(np.deg2rad(abd)), -np.tan(np.deg2rad(np.clip(flex, -75, 75))), -np.ones(n)], -1)
            d = mv(rz(yaw), unit(d))
            h = mv(rz(yaw - iota), np.array([1.0, 0, 0]))
            out["uarm"].append(limb(d, h))
            U = out["uarm"][-1]
            hx, dd = U[:, :, 0], -U[:, :, 2]
            fwd = np.cross(dd, hx)
            e = np.deg2rad(elb)[:, None]
            d2 = np.cos(e) * dd + np.sin(e) * fwd
            F = limb(d2, hx)
            out["farm"].append(F)
            w = np.deg2rad(wrist + 6.0)
            out["hand"].append(F @ rz(np.full(n, -sg * np.deg2rad(pro))) @ rx(-w))
            sw = flex - flex.mean()
            out["clav"].append(rz(np.deg2rad(-0.12 * sw * sg)) @ ry(np.deg2rad(-sg * 0.06 * np.abs(sw))))

    def arm(self, ph):
        """(shoulder flexion, abduction, elbow flexion, forearm turn) in degrees on the phase of the same-side leg."""
        ph = np.mod(ph, 1.0)
        if self.run:
            k = np.clip((self.vhat - 0.6) / 0.9, 0, 1.2)
            A = (13.0 + 13.0 * k)
            a = 2 * np.pi * (ph - 0.47)
            return (-14.0 + 4 * k + A * np.cos(a) - 0.10 * A * np.cos(2 * a), 16.0 - 3 * np.cos(a),
                    98.0 + 9.0 * np.cos(a - 0.3), 12.0)
        f, b, e = self.c("arm", ph), self.c("abd", ph), self.c("elbow", ph)
        return f + ARM_REST[0], b - ARM_REST[1], np.maximum(e - ARM_REST[2], 6.0), 8.0


ARM_REST = (5.0, 7.0, 6.0)  # marker offsets of the standing trial: shoulder flexion, abduction, elbow (deg)


def tip_end(self, s, ph, t, f, roll):
    """Toe pitch at the end of stance, held into the first tenth of swing so that the toes leave without a jump."""
    b = self.beta[s]
    e = np.full(1, b)
    q = self.norm_phase(e, s)
    f1 = self.c("foot", q)
    t1 = (self.c("toe", q) if not self.run else self._run_toe(q, f1))
    return np.full(len(np.atleast_1d(ph)), float(np.maximum(np.minimum(t1, 0), f1)[0]))
