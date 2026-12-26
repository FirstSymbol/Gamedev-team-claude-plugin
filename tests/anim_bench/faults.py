"""faults.py - put ONE known fault into a clean pose track and write down the true answer.

numpy only; never imports the tool under test. seed(name, track, level, contacts, key) returns (new track, truth) or (None, reason).
Sizes are given in millimetres for a body with a 900 mm leg and scaled to the rig. 'visible' is the strength an eye notices
in normal playback, 'mild' is about a quarter to a third of it (reported, not required).
truth: checks (ids that count as a hit), frames [a, b] or None (whole clip), parts (words of which one must be in the reported bone), amount measured here.
"""
import hashlib

import numpy as np

from tracks import align, bump, mat, quat, rot, rotvec, slerp, smooth

HARD, STYLE = "hard", "style"
FAULTS = {  # name: (class, accepted checks, mild, visible, unit)
    "foot_slide": (HARD, ("foot_slide",), 15, 60, "mm per stance"),
    "foot_through_floor": (HARD, ("floor_penetration",), 9, 35, "mm"),
    "floating": (HARD, ("floating",), 10, 40, "mm"),
    "knee_pop": (HARD, ("joint_pop", "spike", "hinge_backward"), 5, 18, "deg for 1-2 frames"),
    "backward_knee": (HARD, ("hinge_backward",), 6, 25, "deg past straight"),
    "off_axis_elbow": (HARD, ("hinge_off_axis",), 12, 45, "deg sideways"),
    "hand_flip": (HARD, ("rotation_jump",), 40, 170, "deg in one frame"),
    "jerk_spike": (HARD, ("spike", "rotation_jump"), 4, 16, "deg, one frame"),
    "stuck_frames": (HARD, ("stuck", "spike", "rotation_jump"), 1, 3, "repeated frames"),
    "dropped_closing_key": (HARD, ("loop_key", "loop_pop"), 1, 2, "frames cut at the end"),
    "seam_pop": (HARD, ("loop_pop", "loop_key"), 2.5, 12, "deg between last and first key"),
    "root_drift": (HARD, ("root_drift", "loop_pop"), 12, 70, "mm per cycle"),
    "scale_key": (HARD, ("scale_keys",), 1.5, 12, "percent"),
    "fall_time": (HARD, ("fall_time",), 1.25, 1.7, "x the time gravity needs"),
    "foot_gap": (HARD, ("foot_gap",), 12, 60, "mm between shin and foot"),
    "off_balance": (HARD, ("balance",), 35, 130, "mm of the centre of mass outside the feet"),
    "twinning": (STYLE, ("twinning",), 0.5, 1.0, "share of a mirrored copy"),
    "linear_spacing": (STYLE, ("linear_spacing",), 0.5, 1.0, "share of straight lines between poses 8 frames apart"),
    "arm_phase": (STYLE, ("arm_leg_phase",), 60, 180, "deg of the cycle"),
    "uneven_steps": (STYLE, ("step_timing",), 0.55, 0.66, "share of the cycle in one of the two steps"),
    "no_settle": (STYLE, ("timing",), 0.5, 1.0, "clip cut at this share of its peak speed"),
}


class Body:
    """Axes and sizes of the rig in armature space. Facing comes from the clip: many clips are turned against the rest pose."""

    def __init__(self, t):
        self.t, self.up = t, t.up / np.linalg.norm(t.up)
        H = t.rest_head
        s, f = H("thigh.L") - H("thigh.R"), np.zeros(3)
        for side in "LR":
            i = t.b("foot." + side)
            tip = H("toe." + side) if t.has("toe." + side) else t.rest[i, :3, 3] + t.rest[i, :3, 1] * t.lengths[i]
            f += tip - H("foot." + side)
        if t.has("front_thigh.L"):
            f = H("front_thigh.L") - H("thigh.L")
        flip = np.sign(f @ np.cross(s, self.up)) or 1.0  # mirrored rigs
        m = t.head("thigh.L") - t.head("thigh.R")
        m = m - (m @ self.up)[:, None] * self.up
        m = (m / np.maximum(np.linalg.norm(m, axis=1), 1e-12)[:, None]).mean(0)
        if np.linalg.norm(m) > 0.5:
            s = m
        s = s - (s @ self.up) * self.up
        self.left = s / np.linalg.norm(s)
        self.fwd = np.cross(self.left, self.up) * flip
        sole = min(float(self._low_rest(side)) for side in "LR")
        self.L = t.leg_length() + max(float(H("foot.L") @ self.up) - sole, 0)

    def _low_rest(self, side):
        t, p = self.t, []
        for r in ("foot.", "toe."):
            i = t.b(r + side)
            if i is not None:
                p += [t.rest[i, :3, 3] @ self.up, (t.rest[i, :3, 3] + t.rest[i, :3, 1] * t.lengths[i]) @ self.up]
        return min(p)

    def mm(self, v):
        return v * self.L / 900.0


class Pick:
    """Repeatable choices that depend only on the case name."""

    def __init__(self, key):
        self.r = np.random.default_rng(int(hashlib.md5(key.encode()).hexdigest()[:8], 16))

    def __call__(self, seq):
        return seq[int(self.r.integers(len(seq)))]


def _turn(t, role, R, weight=None):
    """Turn a joint and everything below it about its own head by the world rotations R (T,3,3)."""
    i = t.b(role)
    t.turn(t.subtree(i), t.M[:, i, :3, 3].copy(), R)


def _set_turn(t, role, want):
    """Give a bone the rotation-from-rest `want` (T,3,3), children follow."""
    i = t.b(role)
    now = t.M[:, i, :3, :3] @ t.rest[i, :3, :3].T
    _turn(t, role, want @ now.transpose(0, 2, 1))


def _legs(t):
    return ["", "front_"] if t.has("front_thigh.L", "front_shin.L", "front_foot.L") else [""]


def _windows(t, contacts, least=4):
    """[(foot, a, b)] planted phases: hand-written ones from cases.json, else feet that never leave the floor."""
    out = []
    for foot, runs in contacts.items():
        if foot not in ("L", "R", "front_L", "front_R"):
            continue
        out += [(foot, a, min(b, t.T - 1)) for a, b in runs if min(b, t.T - 1) - a + 1 >= least]
    return out


def _foot_shift(t, B, foot, off):
    """Move one foot by off (T,3) and keep the others. When a leg gets too short the whole body sinks a little, as an animator would do it."""
    goals = {}
    for p in _legs(t):
        for s in "LR":
            goals[p + s] = t.head(p + "foot." + s) + (off if p + s == foot else 0)
    roles = lambda f: [f[:-1] + r + f[-1] for r in ("thigh.", "shin.", "foot.")]  # noqa: E731
    sink = np.zeros(t.T)
    for f, g in goals.items():
        a, b, c = roles(f)
        reach = 0.9985 * np.maximum(np.linalg.norm(t.head(b) - t.head(a), axis=1) + np.linalg.norm(t.head(c) - t.head(b), axis=1), 0)
        v = t.head(a) - g
        h = v @ B.up
        flat2 = (v ** 2).sum(1) - h ** 2
        sink = np.maximum(sink, h - np.sqrt(np.maximum(reach ** 2 - flat2, 0)))
    if sink.max() > 1e-4 * B.L:
        n = t.T
        w = np.arange(-6, 7)
        k = np.arange(n)[:, None] + w[None]
        k = np.mod(k, n - 1) if t.loop else np.clip(k, 0, n - 1)
        soft = (sink[k] * (1 - smooth(np.abs(w) / 7.0))[None]).max(1)
        t.move(list(range(len(t.names))), -B.up * np.maximum(soft, sink)[:, None])
    for f, g in goals.items():
        a, b, c = roles(f)
        if np.abs(g - t.head(c)).max() > 1e-6 * B.L:
            t.reach(a, b, c, g)


def _ramp(T, a, b, back, loop):
    """0 -> 1 linearly over a..b, then eased back to 0 over `back` frames; a loop may do the way back across the seam."""
    w = np.zeros(T)
    n = T - 1
    for k in range(a, b + 1):
        w[k] = (k - a) / max(b - a, 1)
    for k in range(1, back + 1):
        i = b + k
        if i > n:
            if not loop:
                break
            i -= n
        w[i] = 1 - smooth(k / back)
    if loop:
        w[n] = w[0] = max(w[0], w[n])
    return w


# ---------------------------------------------------------------- the faults
def foot_slide(t, B, amt, C, pick):
    W = _windows(t, C)
    if not W:
        return None, "no planted phase"
    foot, a, b = pick(W)
    if b - a > 24:  # a foot that stands all the time slides for part of the clip
        a = a + 3 + pick(range(max((b - a) // 3, 1)))
        b = a + 14
    d = pick([B.fwd, -B.fwd, B.left])
    nxt = min([r[0] for r in C[foot] if r[0] > b], default=t.T - 1 + (min(r[0] for r in C[foot]) if t.loop else 99))
    back = max(min(nxt - b - 1, 12), 2)
    end = b + back
    if b + back > t.T - 1 and not t.loop:
        w = _ramp(t.T, a, b, 2, False)
        w[b:] = 1  # stays displaced until the end of a one-shot clip
        end = b
    else:
        w = _ramp(t.T, a, b, back, t.loop)
    _foot_shift(t, B, foot, d * (w * B.mm(amt))[:, None])
    return dict(frames=[a, end], parts=[foot], period=t.T - 1 if t.loop else None)


def _height(t, B, amt, C, pick, sign):
    W = _windows(t, C, 3)
    if not W:
        return None, "no planted phase"
    if pick([0, 1]):
        foot, a, b = pick(W)
        n = t.T - 1
        w = bump(t.T, a - 3, b + 3, 3)
        if b >= n - 1 and a <= 1:
            w = np.ones(t.T)
        elif t.loop and (a < 3 or b > n - 3):
            w = np.maximum(bump(t.T, a - 3 + n, b + 3 + n, 3), np.maximum(bump(t.T, a - 3 - n, b + 3 - n, 3), bump(t.T, a - 3, b + 3, 3)))
        else:
            w[max(a, 0):b + 1] = 1
        _foot_shift(t, B, foot, sign * B.up * (w * B.mm(amt))[:, None])
        return dict(frames=[a, b], parts=[foot])
    t.move(list(range(len(t.names))), sign * B.up * B.mm(amt))
    return dict(frames=None, parts=None)


def foot_through_floor(t, B, amt, C, pick):
    return _height(t, B, amt, C, pick, -1)


def floating(t, B, amt, C, pick):
    return _height(t, B, amt, C, pick, 1)


def _flex_target(t, a, b, c, flex):
    """Ankle position on the present hip-ankle line that gives the flexion angle `flex` (T,) in degrees."""
    H, K, A = t.head(a), t.head(b), t.head(c)
    la, lb = np.linalg.norm(K - H, axis=1), np.linalg.norm(A - K, axis=1)
    d = np.sqrt(np.maximum(la ** 2 + lb ** 2 + 2 * la * lb * np.cos(np.radians(flex)), 0))
    n = A - H
    return H + n / np.linalg.norm(n, axis=1)[:, None] * d[:, None]


def knee_pop(t, B, amt, C, pick):
    side = pick("LR")
    a, b, c = "thigh." + side, "shin." + side, "foot." + side
    fx = t.flexion(a, b, c)
    k = np.arange(3, t.T - 4)
    if len(k) < 3:
        return None, "clip too short"
    f = int(k[fx[k].argmin()])
    n = pick([1, 2])
    want = fx.copy()
    want[f:f + n] += amt
    _reach_flex(t, a, b, c, want)
    return dict(frames=[f - 1, f + n], parts=[side])


def _bend_dir(t, a, b, c):
    """Unit vector of the present bend (knee side) and the hip-ankle axis."""
    H, K, A = t.head(a), t.head(b), t.head(c)
    n = A - H
    n = n / np.linalg.norm(n, axis=1)[:, None]
    k = K - H
    k = k - (k * n).sum(1, keepdims=True) * n
    return k / np.maximum(np.linalg.norm(k, axis=1), 1e-12)[:, None], n


def _reach_flex(t, a, b, c, want):
    """Give the hinge the signed flexion `want`; negative values bend the wrong way. Frames that stay the same are not touched."""
    now = t.flexion(a, b, c)
    k, _ = _bend_dir(t, a, b, c)
    good = now > 4
    if not good.any():
        return False
    idx = np.where(good)[0]
    k = k[idx[np.abs(np.arange(t.T)[:, None] - idx[None]).argmin(1)]]
    goal = _flex_target(t, a, b, c, np.abs(want))
    same = np.abs(want - now) < 1e-3
    goal[same] = t.head(c)[same]
    t.reach(a, b, c, goal, bend=np.where((want < 0)[:, None], -k, k))
    return True


def backward_knee(t, B, amt, C, pick):
    sides = [(p + "thigh." + s, p + "shin." + s, p + "foot." + s) for p in _legs(t) for s in "LR"]
    if t.has("upperarm.L", "forearm.L", "hand.L", "upperarm.R", "forearm.R", "hand.R"):
        sides += [("upperarm." + s, "forearm." + s, "hand." + s) for s in "LR"]
    a, b, c = pick(sides)
    fx = t.flexion(a, b, c)
    n = min(max(int(0.3 * t.T), 7), 14)
    if t.T < n + 4:
        return None, "clip too short"
    s = int(min(range(2, t.T - n - 1), key=lambda i: fx[i:i + n].mean()))  # where the limb is straightest
    w = bump(t.T, s, s + n, 3)
    if not _reach_flex(t, a, b, c, fx * (1 - w) - amt * w):
        return None, "limb never bends"
    return dict(frames=[s, s + n], parts=[a, b, c], deg=float(amt))


def off_axis_elbow(t, B, amt, C, pick):
    side = pick("LR")
    if not t.has("upperarm." + side, "forearm." + side, "hand." + side):
        return None, "no arm"
    fx = t.flexion("upperarm." + side, "forearm." + side, "hand." + side)
    if np.median(fx) < 12:
        return None, "arm is straight: a sideways bend cannot be told from a turned arm"
    E, H, S = t.head("forearm." + side), t.head("hand." + side), t.head("upperarm." + side)
    u, d = E - S, H - E
    n = np.cross(u, d)
    n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
    d = d / np.linalg.norm(d, axis=1)[:, None]
    m = min(max(int(0.4 * t.T), 8), 24)
    s = pick(range(1, max(t.T - m - 1, 2)))
    w = bump(t.T, s, s + m, 4)
    _turn(t, "forearm." + side, rot(np.cross(d, n), pick([-1, 1]) * amt * w))
    return dict(frames=[s, s + m], parts=["arm." + side])


def hand_flip(t, B, amt, C, pick):
    side = pick("LR")
    if not t.has("hand." + side):
        return None, "no hand"
    i = t.b("hand." + side)
    f = pick(range(4, max(t.T - 7, 5)))
    e = min(f + pick([3, 6, 9]), t.T - 3)
    w = np.zeros(t.T)
    w[f:e] = 1
    _turn(t, "hand." + side, rot(t.M[:, i, :3, 1], amt * w))
    return dict(frames=[f - 1, e], parts=["hand." + side])


def jerk_spike(t, B, amt, C, pick):
    r = pick([x for x in ("upperarm.L", "upperarm.R", "chest", "head", "forearm.R", "neck") if t.has(x)])
    f = pick(range(3, t.T - 4))
    w = np.zeros(t.T)
    w[f] = 1
    _turn(t, r, rot(pick([B.left, B.fwd]), amt * w))
    return dict(frames=[f - 1, f + 1], parts=[r])


def stuck_frames(t, B, amt, C, pick):
    q = t.basis()[1]
    v = np.linalg.norm(rotvec(mat(q[:-1]).swapaxes(-1, -2) @ mat(q[1:])), axis=-1).max(1)
    k = np.arange(3, t.T - 6)
    if len(k) < 3 or v[k].max() < 3:
        return None, "nothing moves"
    k = k[v[k] > 0.6 * v[k].max()]
    f = int(pick(list(k)))
    i = np.arange(t.T)
    i[f:f + int(amt) + 1] = f
    t.M = t.M[i]
    return dict(frames=[f, f + int(amt) + 1], parts=None)


def dropped_closing_key(t, B, amt, C, pick):
    if not t.loop:
        return None, "not a loop"
    q = t.basis()[1]
    seam = np.linalg.norm(rotvec(mat(q[0]).swapaxes(-1, -2) @ mat(q[-1 - int(amt)])), axis=-1).max()
    if seam < 1.5:
        return None, "the seam moves too little to be seen"
    t.M, t.S = t.M[:-int(amt)], t.S[:-int(amt)]
    return dict(frames=None, parts=None, deg=float(seam))


def seam_pop(t, B, amt, C, pick):
    if not t.loop:
        return None, "not a loop"
    r = pick([x for x in ("upperarm.L", "chest", "upperarm.R", "head", "neck") if t.has(x)])
    _turn(t, r, rot(pick([B.left, B.fwd]), amt * np.linspace(0, 1, t.T)))
    return dict(frames=None, parts=None, deg=float(amt))


def root_drift(t, B, amt, C, pick):
    if not t.loop:
        return None, "not a loop"
    d = pick([B.left, -B.left, B.fwd])
    t.move(list(range(len(t.names))), d * (np.linspace(0, 1, t.T) * B.mm(amt))[:, None])
    return dict(frames=None, parts=None)


def scale_key(t, B, amt, C, pick):
    r = pick([x for x in ("hand.L", "head", "forearm.R", "chest", "foot.L") if t.has(x)])
    f = pick(range(1, max(t.T - 8, 2)))
    w = bump(t.T, f, f + 7, 2)
    t.S[:, t.b(r)] *= 1 + (w * amt / 100)[:, None]
    return dict(frames=[f, f + 7], parts=[r])


def fall_time(t, B, amt, C, pick):
    air = (C or {}).get("air")
    if not air:
        return None, "no airborne phase"
    a, b = pick(air)
    k = amt if pick([0, 1]) else 1 / amt
    n = max(int(round((b - a) * k)), 2)
    f = np.concatenate([np.arange(a), a + (b - a) * np.arange(n) / n, np.arange(b, t.T)])
    return t.at(f), dict(frames=[a, a + n], parts=None, factor=round(n / (b - a), 2))


def foot_gap(t, B, amt, C, pick):
    p, s = pick(_legs(t)), pick("LR")
    a, b, c = p + "thigh." + s, p + "shin." + s, p + "foot." + s
    H, K, A = t.head(a), t.head(b), t.head(c)
    f = int(np.linalg.norm(A - H, axis=1)[2:-2].argmax()) + 2
    w = bump(t.T, f - 5, f + 5, 4)
    d = A - K
    t.move(t.subtree(t.b(c)), d / np.linalg.norm(d, axis=1)[:, None] * (w * B.mm(amt))[:, None])
    return dict(frames=[max(f - 5, 0), min(f + 5, t.T - 1)], parts=[c, b])


def _mass(t):
    """Rough centre of mass (T,3): trunk, head, arms and legs lumped at joints."""
    P = lambda r: t.head(r)  # noqa: E731
    x = 0.30 * P("pelvis") + 0.28 * P("chest") + 0.08 * P("head")
    for s in "LR":
        x = x + 0.05 * P("forearm." + s) + 0.09 * P("thigh." + s) + 0.09 * P("shin." + s) - 0.06 * P("foot." + s) * 0
    return x / (0.66 + 2 * 0.23)


def _lean(t, B, d, deg):
    """Whole body turned stiffly about the ankles towards d; the feet stay flat where they are."""
    t = t.copy()
    piv = (t.head("foot.L") + t.head("foot.R")) / 2
    feet = {s: t.subtree(t.b("foot." + s)) for s in "LR"}
    keep = {s: t.head("foot." + s) for s in "LR"}
    rest = {s: t.M[:, feet[s]].copy() for s in "LR"}
    w = np.ones(t.T) if t.loop else bump(t.T, 0, t.T + 7, 8)
    t.turn(list(range(len(t.names))), piv, rot(np.cross(B.up, d), deg * w))
    for s in "LR":
        t.reach("thigh." + s, "shin." + s, "foot." + s, keep[s], keep_end=False)
        rest[s][..., :3, 3] += (t.head("foot." + s) - keep[s])[:, None]  # sole stays flat; the leg may be too short by a little
        t.M[:, feet[s]] = rest[s]
    return t


def off_balance(t, B, amt, C, pick):
    W = [w for w in _windows(t, C, 12)]
    if {w[0] for w in W} != set("LR") or not all(b - a >= t.T - 4 for _, a, b in W) or not t.has("chest", "head", "forearm.L"):
        return None, "needs both feet planted"
    line = (t.head("foot.L") - t.head("foot.R")).mean(0)
    line = line - (line @ B.up) * B.up
    d = np.cross(line, B.up)  # across the line between the feet, where the support is narrow
    d = d / np.linalg.norm(d) * pick([-1, 1])
    toe = [t.tail("toe." + s) if t.has("toe." + s) else t.tail("foot." + s) for s in "LR"]
    pts = np.concatenate([t.head("foot." + s) for s in "LR"] + toe).reshape(4, t.T, 3) @ d
    edge = pts.max(0) + (0.06 * B.L)  # front of the support along d, with some flesh
    for deg in range(2, 50):
        u = _lean(t, B, d, deg)
        out = (_mass(u) @ d - edge)[t.T // 2:].min()
        if out > B.mm(amt):
            return u, dict(frames=None, parts=None, lean_deg=deg)
    return None, "cannot be tipped over"


def twinning(t, B, amt, C, pick):
    if not t.has("chest", "upperarm.L", "upperarm.R", "forearm.L", "forearm.R"):
        return None, "no arms"
    src, dst = pick([("L", "R"), ("R", "L")])
    c = t.b("chest")
    Cr = t.M[:, c, :3, :3] @ t.rest[c, :3, :3].T
    left = t.rest_head("upperarm.L") - t.rest_head("upperarm.R")  # mirror plane of the rest pose
    left = left / np.linalg.norm(left)
    S = np.eye(3) - 2 * np.outer(left, left)
    from_rest = lambda r: t.M[:, t.b(r), :3, :3] @ t.rest[t.b(r), :3, :3].T  # noqa: E731
    want = {}
    for r in ("clavicle.", "upperarm.", "forearm.", "hand."):
        if t.has(r + src, r + dst):
            want[r + dst] = Cr @ (S @ (Cr.transpose(0, 2, 1) @ from_rest(r + src)) @ S)
    old = {r: from_rest(r) for r in want}
    arms = [t.M[:, t.b(r + src), :3, 1] for r in ("upperarm.", "forearm.")]
    move = max(np.degrees(np.arccos(np.clip((v @ v.T).min(), -1, 1))) for v in arms)
    apart = np.linalg.norm(rotvec(old["upperarm." + dst].swapaxes(-1, -2) @ want["upperarm." + dst]), axis=1).max()
    if move < 15 or apart < 25:
        return None, "arms hardly move or already do the same"
    for r, w in want.items():
        _set_turn(t, r, mat(slerp(quat(old[r]), quat(w), amt)))
    return dict(frames=None, parts=None)


def linear_spacing(t, B, amt, C, pick):
    if not t.has("chest"):
        return None, "no chest"
    n = t.T - 1
    k = np.unique(np.round(np.linspace(0, n, max(int(round(n * 30 / t.fps / 8)), 2) + 1)).astype(int))
    if len(k) < 3:
        return None, "clip too short"
    loc, q, _ = t.basis()
    f = np.arange(t.T)
    j = np.clip(np.searchsorted(k, f, side="right") - 1, 0, len(k) - 2)
    w = (f - k[j]) / (k[j + 1] - k[j])
    part = t.subtree(t.b("chest"))
    q2 = slerp(q[k[j]], q[k[j + 1]], np.repeat(w[:, None], q.shape[1], 1))
    q2 = slerp(q, q2, amt)
    q[:, part] = q2[:, part]
    move = np.linalg.norm(rotvec(mat(q[0]).swapaxes(-1, -2)[None] @ mat(q)), axis=-1)[:, part].max()
    if move < 12:
        return None, "the upper body hardly moves"
    return t.from_basis(loc, q), dict(frames=None, parts=None)


def arm_phase(t, B, amt, C, pick):
    if not t.loop or not (C or {}).get("gait") or not t.has("upperarm.L", "upperarm.R"):
        return None, "not a gait loop with arms"
    n = t.T - 1
    loc, q, _ = t.basis()
    f = (np.arange(t.T) + amt / 360 * n) % n
    j, w = np.floor(f).astype(int), f - np.floor(f)
    qs = slerp(q[j], q[j + 1], np.repeat(w[:, None], q.shape[1], 1))
    for s in "LR":
        for i in t.subtree(t.b("upperarm." + s)):
            q[:, i] = qs[:, i]
    return t.from_basis(loc, q), dict(frames=None, parts=None)


def uneven_steps(t, B, amt, C, pick):
    if not t.loop or not (C or {}).get("gait"):
        return None, "not a gait loop"
    n = t.T - 1
    land = next((r[0] for f in ("R", "L") for r in C.get(f, []) if r[0] > 1), 0)  # the slow half starts when a foot lands
    x = np.mod(np.arange(t.T) - land, n) / n
    f = np.mod(land + np.interp(x, [0, amt, 1], [0, 0.5, 1]) * n, n)
    return t.at(f), dict(frames=None, parts=None)


def no_settle(t, B, amt, C, pick):
    if t.loop or (C or {}).get("gait"):
        return None, "not a one-shot action"
    r = next((x for x in ("hand.R", "hand.L", "head") if t.has(x)), None)
    p = np.concatenate([t.head(x) for x in ("hand.R", "hand.L", "head") if t.has(x)], 1)
    v = np.linalg.norm(np.diff(p, axis=0).reshape(t.T - 1, -1, 3), axis=2).max(1)
    f = int(v.argmax())
    if r is None or f < 6 or v.max() * t.fps < B.mm(900):
        return None, "no fast action"
    if amt < 1:
        late = np.where(v[f:] < amt * v[f])[0]
        f = f + (int(late[0]) if len(late) else 0)
    if f + 2 >= t.T - 2:
        return None, "action ends the clip already"
    t.M, t.S = t.M[:f + 2], t.S[:f + 2]
    return dict(frames=[f, f + 1], parts=None)


def seed(name, track, level, contacts=None, key=""):
    """(faulty copy, truth) or (None, reason). contacts: {"L": [[a, b], ...], "air": [[a, b]], "gait": true} in track frames."""
    kind, checks, mild, visible, unit = FAULTS[name]
    t = track.copy()
    out = globals()[name](t, Body(track), dict(mild=mild, visible=visible)[level], contacts or {}, Pick(name + "|" + key))
    if out is None or isinstance(out, tuple) and out[0] is None:
        return None, (out or (None, "not possible"))[1]
    if isinstance(out, tuple):
        t, truth = out
    else:
        truth = out
    t.loop = track.loop
    truth = {k: _plain(v) for k, v in truth.items()}
    truth.update(fault=name, level=level, cls=kind, checks=list(checks), unit=unit, measured=measure(track, t, truth))
    return t, truth


def _plain(v):
    return [_plain(x) for x in v] if isinstance(v, (list, tuple)) else v.item() if isinstance(v, np.generic) else v


def measure(a, b, truth):
    """What really changed: largest joint shift (mm at a 900 mm leg) and largest bone turn (deg) between clean and faulty frames."""
    n = min(a.T, b.T)
    L = Body(a).L
    d = np.linalg.norm(a.M[:n, :, :3, 3] - b.M[:n, :, :3, 3], axis=2)
    r = np.linalg.norm(rotvec(a.M[:n, :, :3, :3].swapaxes(-1, -2) @ b.M[:n, :, :3, :3]), axis=2)
    return dict(shift_mm=round(float(d.max() / L * 900), 1), turn_deg=round(float(r.max()), 1), frames=[a.T, b.T])


__all__ = ["FAULTS", "seed", "Body", "align"]
