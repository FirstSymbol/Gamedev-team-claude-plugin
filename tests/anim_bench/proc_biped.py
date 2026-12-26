"""proc_biped.py - a small biped and four clean clips made in code, so that the committed tests need no assets.

clips() is numpy only: walk (in place, 1.2 m/s, true heel-ball-toe contacts), idle (breath and sway), jump (0.35 m, true gravity), punch
(anticipation, hit, hold, settle, joints one after another). build() needs Blender: it makes the armature and a skinned mesh.
Walk numbers: joint and pelvis curves of comfortable walking measured on 24 adults (WBDS data set, Fukuchi et al., PMC5922232).
"""
import math

import numpy as np

from tracks import Track, rot, smooth

FPS = 30
UP, LEFT, FWD = np.array([0, 0, 1.0]), np.array([1.0, 0, 0]), np.array([0, -1.0, 0])  # faces -Y
ROLES = {"root": "root", "pelvis": "pelvis", "chest": "chest", "neck": "neck", "head": "head"}
for _s in "LR":
    ROLES.update({f"clavicle.{_s}": f"clavicle.{_s}", f"upperarm.{_s}": f"upper_arm.{_s}", f"forearm.{_s}": f"forearm.{_s}", f"hand.{_s}": f"hand.{_s}",
                  f"thigh.{_s}": f"thigh.{_s}", f"shin.{_s}": f"shin.{_s}", f"foot.{_s}": f"foot.{_s}", f"toe.{_s}": f"toe.{_s}"})
ANKLE, HEEL, BALL, TIP = 0.08, 0.05, 0.14, 0.21  # ankle height; heel, ball and toe tip along the foot from the ankle


def skeleton():
    """names, parents, heads, tails (metres). Legs 0.90, height 1.75."""
    b = [("root", None, (0, 0, 0), (0, -0.2, 0)), ("pelvis", "root", (0, 0, 0.92), (0, 0, 1.02)), ("spine", "pelvis", (0, 0, 1.02), (0, 0.01, 1.18)),
         ("chest", "spine", (0, 0.01, 1.18), (0, 0.02, 1.44)), ("neck", "chest", (0, 0.02, 1.44), (0, 0.0, 1.53)), ("head", "neck", (0, 0.0, 1.53), (0, 0.0, 1.75))]
    for s, x in (("L", 1), ("R", -1)):
        b += [(f"clavicle.{s}", "chest", (0.03 * x, 0, 1.40), (0.17 * x, 0.02, 1.41)), (f"upper_arm.{s}", f"clavicle.{s}", (0.17 * x, 0.02, 1.41), (0.22 * x, 0.03, 1.13)),
              (f"forearm.{s}", f"upper_arm.{s}", (0.22 * x, 0.03, 1.13), (0.25 * x, -0.02, 0.88)), (f"hand.{s}", f"forearm.{s}", (0.25 * x, -0.02, 0.88), (0.26 * x, -0.05, 0.71)),
              (f"thigh.{s}", "pelvis", (0.09 * x, 0, 0.90), (0.09 * x, -0.012, 0.49)), (f"shin.{s}", f"thigh.{s}", (0.09 * x, -0.012, 0.49), (0.09 * x, 0, ANKLE)),
              (f"foot.{s}", f"shin.{s}", (0.09 * x, 0, ANKLE), (0.09 * x, -BALL, 0.02)), (f"toe.{s}", f"foot.{s}", (0.09 * x, -BALL, 0.02), (0.09 * x, -TIP, 0.02))]
    return b


def rest_pose():
    b = skeleton()
    ix = {x[0]: i for i, x in enumerate(b)}
    R = np.zeros((len(b), 4, 4))
    for i, (n, p, h, t) in enumerate(b):
        y = np.subtract(t, h)
        y = y / np.linalg.norm(y)
        hint = UP if abs(y[2]) < 0.7 else FWD
        z = hint - (hint @ y) * y
        z = z / np.linalg.norm(z)
        R[i, :3, :3] = np.stack([np.cross(y, z), y, z], 1)
        R[i, :3, 3], R[i, 3, 3] = h, 1
    return [x[0] for x in b], [ix[x[1]] if x[1] else -1 for x in b], R, np.array([np.linalg.norm(np.subtract(x[3], x[2])) for x in b])


def _still(T, loop):
    names, parent, rest, length = rest_pose()
    t = Track(names, parent, rest, np.repeat(rest[None], T, 0), FPS, ROLES, loop, length)
    t.world = np.eye(4)
    return t


def _turn(t, role, axis, deg):
    i = t.b(role)
    t.turn(t.subtree(i), t.M[:, i, :3, 3].copy(), rot(np.broadcast_to(axis, (t.T, 3)), np.broadcast_to(np.asarray(deg, float), (t.T,))))


def _bend(t, role, parent, deg):
    """Elbow: turns about the side axis of the upper arm as it is now, so the hinge stays a hinge."""
    i = t.b(parent)
    axis = (t.M[:, i, :3, :3] @ t.rest[i, :3, :3].T) @ -LEFT
    k = t.b(role)
    t.turn(t.subtree(k), t.M[:, k, :3, 3].copy(), rot(axis, np.broadcast_to(np.asarray(deg, float), (t.T,))))


def _periodic(row, p):
    """Smooth periodic curve through values given every 1/len of the cycle (Catmull-Rom)."""
    v = np.asarray(row, float)
    n = len(v)
    x = np.mod(p, 1) * n
    i = np.floor(x).astype(int)
    u = x - i
    a, b, c, d = (v[(i + k) % n] for k in (-1, 0, 1, 2))
    return b + 0.5 * u * (c - a + u * (2 * a - 5 * b + 4 * c - d + u * (3 * (b - c) + d - a)))


def _curve(x, y, q):
    """Cubic Hermite curve through points with finite-difference slopes."""
    x, y, q = np.asarray(x, float), np.asarray(y, float), np.asarray(q, float)
    m = np.gradient(y, x)
    i = np.clip(np.searchsorted(x, q, side="right") - 1, 0, len(x) - 2)
    h = x[i + 1] - x[i]
    u = np.clip((q - x[i]) / h, 0, 1)
    return (2 * u ** 3 - 3 * u ** 2 + 1) * y[i] + (u ** 3 - 2 * u ** 2 + u) * h * m[i] + (3 * u ** 2 - 2 * u ** 3) * y[i + 1] + (u ** 3 - u ** 2) * h * m[i + 1]


def _legs(t, ankle, pitch, toe):
    """Legs to ankle paths {side: (T,3)}, foot pitch (toe up +) and toe bend in degrees."""
    for s in "LR":
        _set_level(t, "foot." + s)
        t.reach("thigh." + s, "shin." + s, "foot." + s, ankle[s], bend=np.broadcast_to(FWD, (t.T, 3)))
        _set_level(t, "foot." + s)
        _turn(t, "foot." + s, -LEFT, pitch[s])
        _turn(t, "toe." + s, -LEFT, toe[s])


def _set_level(t, role):
    """Foot back to its rest orientation in the world."""
    i = t.b(role)
    t.turn(t.subtree(i), t.M[:, i, :3, 3].copy(), t.rest[i, :3, :3] @ t.M[:, i, :3, :3].transpose(0, 2, 1))


FOOT_PITCH = (23, 9, 2, 0, 0, 0, 0, 0, -3, -7, -13, -24, -45, -63, -62, -49, -30, -11, 7, 20)
PELVIS_Z = (-9, -15, -13, -5, 2, 10, 15, 14, 9, 0, -8, -15, -14, -7, 0, 7, 13, 13, 8, 0)
PELVIS_X = (-14, -7, 0, 8, 14, 18, 22, 24, 23, 20, 15, 8, 0, -8, -14, -19, -22, -23, -22, -19)  # towards the foot that strikes at 0
PELVIS_YAW = (6, 6, 5, 4, 4, 3, 1, -1, -3, -5, -6, -6, -5, -4, -5, -4, -2, 0, 2, 4)
PELVIS_TILT = (1, 2, 4, 5, 4, 3, 1, -1, -1, -1, -2, -3, -5, -6, -5, -3, -2, 0, 0, 1)
TOE_OFF, HEEL_OFF, UNDER = 0.62, 0.37, 0.25  # shares of the cycle; UNDER: the flat foot passes below the hip


def walk(cycle=32, speed=1.2):
    """In-place loop, cycle + 1 frames (the last one repeats the first). The ground moves back at `speed` m/s."""
    t = _still(cycle + 1, True)
    p = np.arange(cycle + 1) / cycle  # right heel strike at 0
    stride = speed * cycle / FPS
    t.move(list(range(1, len(t.names))), UP * (_periodic(PELVIS_Z, p) / 1000)[:, None] - LEFT * (_periodic(PELVIS_X, p) / 1000)[:, None])
    _turn(t, "pelvis", UP, _periodic(PELVIS_YAW, p))
    _turn(t, "pelvis", FWD, 0.6 * _periodic(PELVIS_TILT, p))
    _turn(t, "spine", FWD, -0.6 * _periodic(PELVIS_TILT, p))
    _turn(t, "spine", UP, -_periodic(PELVIS_YAW, p - 0.03))
    _turn(t, "chest", UP, -0.9 * _periodic(PELVIS_YAW, p - 0.08))
    _turn(t, "head", UP, 0.75 * _periodic(PELVIS_YAW, p - 0.08))
    ankle, pitch, toe = {}, {}, {}
    for s, shift in (("R", 0.0), ("L", 0.5)):
        q = np.mod(p + shift, 1)
        th = _periodic(FOOT_PITCH, q)
        th = np.where((q > 0.10) & (q < HEEL_OFF), 0, th)
        rolling = np.where((q >= HEEL_OFF) & (q <= TOE_OFF), -th, 0)
        after = np.where(q > TOE_OFF, -_periodic(FOOT_PITCH, np.full(len(q), TOE_OFF)) * (1 - smooth((q - TOE_OFF) / 0.12)), 0)
        toe[s] = rolling + after
        a = np.radians(th)
        ground = stride * (UNDER - q)  # where the flat foot's ankle would be on the moving ground
        c, sn = np.cos(a), np.sin(a)
        x, z = ground.copy(), np.full(len(q), ANKLE)
        k = q <= 0.10  # rolls over the heel
        x[k] = ground[k] - HEEL + c[k] * HEEL - sn[k] * ANKLE
        z[k] = sn[k] * HEEL + c[k] * ANKLE
        k = (q >= HEEL_OFF) & (q <= TOE_OFF)  # rolls over the ball
        x[k] = ground[k] + BALL - c[k] * BALL - sn[k] * ANKLE
        z[k] = -sn[k] * BALL + c[k] * ANKLE
        k = q > TOE_OFF  # swing: the ball flies, end speeds equal the ground's
        u = (q[k] - TOE_OFF) / (1 - TOE_OFF)
        x0 = stride * (UNDER - TOE_OFF) + BALL
        a1 = math.radians(FOOT_PITCH[0])
        x1 = stride * UNDER - HEEL + math.cos(a1) * (HEEL + BALL)
        v = -stride * (1 - TOE_OFF)
        bx = (2 * u ** 3 - 3 * u ** 2 + 1) * x0 + (u ** 3 - 2 * u ** 2 + u) * v + (3 * u ** 2 - 2 * u ** 3) * x1 + (u ** 3 - u ** 2) * v
        bz = _curve([0, 0.2, 0.45, 0.75, 1], [0, 0.045, 0.028, 0.05, math.sin(a1) * (HEEL + BALL)], u)
        bz = np.maximum(bz, sn[k] * (HEEL + BALL) + 0.008 * (1 - u))  # the heel stays above the floor
        bz = np.maximum(bz, 0.012 * smooth(u / 0.1) - np.sin(np.radians(th[k] + toe[s][k])) * (TIP - BALL))  # and so does the tip of the toe
        x[k] = bx - c[k] * BALL - sn[k] * ANKLE
        z[k] = bz - sn[k] * BALL + c[k] * ANKLE
        ankle[s] = FWD * x[:, None] + UP * z[:, None] + LEFT * (0.07 if s == "L" else -0.07)
        pitch[s] = th
    drop = max(float((np.linalg.norm(t.head("thigh." + s) - ankle[s], axis=1) - 0.9945 * t.leg_length()).max()) for s in "LR")
    t.move(list(range(1, len(t.names))), -UP * max(drop, 0) * 1.12)
    _legs(t, ankle, pitch, toe)
    for s, shift in (("R", 0.0), ("L", 0.5)):
        w = np.cos(2 * np.pi * (p + shift - 0.47))
        e = np.cos(2 * np.pi * (p + shift - 0.53))
        h = np.cos(2 * np.pi * (p + shift - 0.58))
        _turn(t, "upperarm." + s, -LEFT, -4 + 19 * w)
        _bend(t, "forearm." + s, "upperarm." + s, 14 + 11 * e)
        _turn(t, "hand." + s, -LEFT, 4 * h)
    t.speed = speed
    return t


def _stand(t, out=0.02, back=0.0):
    ankle = {s: np.repeat((t.rest_head("foot." + s) + LEFT * (out if s == "L" else -out) + FWD * (-back if s == "R" else back))[None], t.T, 0) for s in "LR"}
    flat = {s: np.zeros(t.T) for s in "LR"}
    return ankle, flat


def idle(cycle=108):
    t = _still(cycle + 1, True)
    p = 2 * np.pi * np.arange(cycle + 1) / cycle
    ankle, flat = _stand(t)
    t.move(list(range(1, len(t.names))), LEFT * (0.004 * np.sin(p))[:, None] + FWD * (0.006 * np.sin(p + 1))[:, None] - UP * (0.018 + 0.002 * np.sin(p + 0.6))[:, None])
    _turn(t, "spine", LEFT, 1.0 * np.sin(p + 0.4))
    _turn(t, "chest", LEFT, 1.6 * np.sin(p + 0.1))
    _turn(t, "head", LEFT, -1.4 * np.sin(p - 0.3))
    _turn(t, "head", UP, 2.5 * np.sin(p - 0.9))
    for s, k in (("L", 0.0), ("R", 0.55)):
        _turn(t, "upperarm." + s, LEFT, 1.6 * np.sin(p - 0.4 - k) - 2)
        _bend(t, "forearm." + s, "upperarm." + s, 12 + 2.2 * np.sin(p - 0.8 - k))
    _legs(t, ankle, flat, flat)
    return t


def jump(height=0.35, g=9.81):
    """Stand, crouch, take off, fly on a parabola, land, recover."""
    v0 = math.sqrt(2 * g * height)
    dt = 1 / FPS
    air = 2 * v0 / g
    low, off = -0.26, 0.045  # crouch depth and hip rise at take-off (on the toes)
    push = 2 * (off - low) / v0
    t0, t1 = 0.30, 0.30 + 0.45  # crouch from, to
    t2 = t1 + push
    t3 = t2 + air
    soft = 2 * 0.24 / v0
    t4 = t3 + soft
    end = t4 + 0.8
    T = int(round(end / dt)) + 1
    x = np.arange(T) * dt
    z = np.zeros(T)
    z = np.where(x > t0, low * smooth((x - t0) / (t1 - t0)), z)
    z = np.where(x > t1, low + 0.5 * v0 / push * (x - t1) ** 2, z)
    z = np.where(x > t2, off + v0 * (x - t2) - 0.5 * g * (x - t2) ** 2, z)
    z = np.where(x > t3, off - v0 * (x - t3) + 0.5 * v0 / soft * (x - t3) ** 2, z)
    z = np.where(x > t4, (off - 0.24) + (0.24 - off) * smooth((x - t4) / 0.7), z)
    t = _still(T, False)
    t.move(list(range(1, len(t.names))), UP * (z - 0.02)[:, None])
    bend = np.clip(-z / 0.26, 0, 1)
    bend = np.where((x > t2) & (x < t3), 0, bend)
    _turn(t, "pelvis", LEFT, 24 * bend)
    _turn(t, "chest", LEFT, 12 * bend)
    _turn(t, "head", LEFT, -26 * bend)
    lift = 0.05 * smooth((x - t2) / 0.12) * smooth((t3 - x) / 0.12)
    ankle, flat = _stand(t)
    on_toes = np.clip(z / off, 0, 1) * ((x >= t1) & (x < t4))
    heel = 34 * np.where((x > t2) & (x < t3), 1 - 0.4 * smooth((x - t2) / 0.15) * smooth((t3 - x) / 0.15), on_toes)
    rise = np.where((x > t2) & (x < t3), z - off, 0) + lift
    a = np.radians(heel)
    toe = {}
    for s in "LR":
        ankle[s] = ankle[s] + UP * (rise + np.sin(a) * BALL + (np.cos(a) - 1) * ANKLE)[:, None] + FWD * (BALL - np.cos(a) * BALL + np.sin(a) * ANKLE)[:, None]
        flat[s] = -heel
        toe[s] = np.where((x > t2 + 0.04) & (x < t3 - 0.04), 0.4, 1) * heel
    _legs(t, ankle, flat, toe)
    swing = -38 * smooth((x - t0) / (t1 - t0)) + 118 * smooth((x - t1 + 0.04) / (push + 0.12)) - 74 * smooth((x - t3 + 0.18) / 0.55)
    for s, k in (("L", 0), ("R", 1.5)):
        lag = lambda v, n: np.interp(np.arange(T) - n, np.arange(T), v)  # noqa: E731
        _turn(t, "upperarm." + s, -LEFT, lag(swing, k))
        _bend(t, "forearm." + s, "upperarm." + s, 12 + 26 * smooth((lag(x, 2 + k) - t1) / 0.2) * (1 - smooth((lag(x, 2 + k) - t3) / 0.4)))
    f = lambda v: int(math.floor(v / dt + 1e-6))  # noqa: E731
    t.air = [f(t2), f(t3) + 1]
    return t


def punch():
    """Guard, wind-up 9 frames, hit in 4, hold 4, settle 15; hips lead, then chest, upper arm, forearm."""
    T = 49
    t = _still(T, False)
    f = np.arange(T, dtype=float)

    def act(lag, windup, hit):
        u = f - lag
        w = windup * smooth((u - 4) / 9) * (1 - smooth((u - 12.5) / 4)) + hit * smooth((u - 12.5) / 4) * (1 - smooth((u - 21) / 17))
        return w + 0.02 * hit * np.sin((u - 17) / 4) * smooth((u - 16) / 3) * (1 - smooth((u - 24) / 8))
    sway = np.sin(2 * np.pi * f / 96)
    t.move(list(range(1, len(t.names))), -UP * (0.055 + 0.004 * sway)[:, None] + FWD * (0.05 * act(0, -0.6, 1))[:, None])
    _turn(t, "pelvis", UP, -14 + act(0, -10, 34))
    _turn(t, "chest", UP, -8 + act(1.2, -10, 30))
    _turn(t, "chest", LEFT, 5 + 2 * sway)
    _turn(t, "head", UP, 20 - act(1.2, -18, 58))
    A = act(2.2, -22, 62)
    _turn(t, "upperarm.R", -LEFT, 22 + A)
    _bend(t, "forearm.R", "upperarm.R", 98 - np.maximum(act(3.0, -12, 84), -14))
    _turn(t, "upperarm.L", -LEFT, 32 - act(1.8, -8, 24))
    _bend(t, "forearm.L", "upperarm.L", 100 - act(2.6, -6, 10) + 2 * sway)
    ankle, flat = _stand(t, 0.06, 0.13)
    _legs(t, ankle, flat, flat)
    return t


def clips():
    """{name: (track, contacts)}; contacts as in cases.json."""
    w, i, j, p = walk(), idle(), jump(), punch()
    n = w.T - 1
    return {"Walk": (w, {"R": [[3, 17]], "L": [[17 + 2, n]], "gait": 1}), "Idle": (i, {"L": [[0, i.T - 1]], "R": [[0, i.T - 1]]}),
            "Jump": (j, {"air": [j.air], "L": [[0, 20]], "R": [[0, 20]]}), "Punch": (p, {"L": [[0, p.T - 1]], "R": [[0, p.T - 1]]})}


# ---------------------------------------------------------------- Blender part
SIZE = {"pelvis": (0.15, 0.10), "spine": (0.13, 0.09), "chest": (0.16, 0.11), "neck": (0.055, 0.055), "head": (0.08, 0.10), "clavicle": (0.05, 0.05), "upper_arm": (0.045, 0.045),
        "forearm": (0.038, 0.038), "hand": (0.02, 0.042), "thigh": (0.075, 0.075), "shin": (0.05, 0.055), "foot": (0.045, 0.04), "toe": (0.045, 0.02)}


def _tube(verts, faces, weights, rings, sides=8):
    base = len(verts)
    for c, a, b, w in rings:  # centre, two half axes, weights
        for k in range(sides):
            u = 2 * math.pi * (k + 0.5) / sides
            verts.append(tuple(np.asarray(c) + math.cos(u) * np.asarray(a) + math.sin(u) * np.asarray(b)))
            weights.append(w)
    for r in range(len(rings) - 1):
        for k in range(sides):
            i, j = base + r * sides + k, base + r * sides + (k + 1) % sides
            faces.append((i, j, j + sides, i + sides))
    faces.append(tuple(base + k for k in reversed(range(sides))))
    faces.append(tuple(base + (len(rings) - 1) * sides + k for k in range(sides)))


def mesh_data():
    """One skinned body: tubes with blended weights at knees and elbows, feet as boxes that stand on z = 0."""
    V, F, W = [], [], []
    bones = {b[0]: b for b in skeleton()}
    for n, b in bones.items():
        kind = n.split(".")[0]
        if n == "root" or kind in ("shin", "forearm", "foot", "toe"):
            continue
        h, t = np.array(b[2], float), np.array(b[3], float)
        sx, sy = SIZE[kind]
        d = (t - h) / np.linalg.norm(t - h)
        a = np.cross(d, FWD if abs(d @ FWD) < 0.8 else UP)
        a /= np.linalg.norm(a)
        c = np.cross(a, d)
        if kind in ("thigh", "upper_arm"):  # one tube for the whole limb
            low = "shin" if kind == "thigh" else "forearm"
            m = n.replace(kind, low)
            e = np.array(bones[m][3], float)
            s2 = SIZE[low]
            rings = []
            for u in (0.02, 0.35, 0.7, 0.88, 0.96):
                w = 0.0 if u < 0.8 else 0.18 if u < 0.9 else 0.4
                rings.append((h + (t - h) * u, a * (sx + (s2[0] - sx) * u), c * (sy + (s2[1] - sy) * u), {n: 1 - w, m: w} if w else {n: 1.0}))
            for u in (0.04, 0.12, 0.3, 0.65, 0.97):
                w = 0.4 if u < 0.06 else 0.18 if u < 0.2 else 0.0
                rings.append((t + (e - t) * u, a * s2[0], c * s2[1], {m: 1 - w, n: w} if w else {m: 1.0}))
            _tube(V, F, W, rings)
        else:
            _tube(V, F, W, [(h + (t - h) * u, a * sx, c * sy, {n: 1.0}) for u in (0.03, 0.5, 0.97)])
    for s, x in (("L", 0.09), ("R", -0.09)):
        for n, y0, y1, top in ((f"foot.{s}", HEEL, -BALL, 0.075), (f"toe.{s}", -BALL, -TIP, 0.04)):
            i = len(V)
            for y, z1 in ((y0, top), (y1, 0.05 if "foot" in n else 0.02)):
                V.extend([(x - 0.04, y, 0), (x + 0.04, y, 0), (x + 0.04, y, z1), (x - 0.04, y, z1)])
                W.extend([{n: 1.0}] * 4)
            F.extend([(i, i + 1, i + 2, i + 3), (i + 7, i + 6, i + 5, i + 4), (i, i + 4, i + 5, i + 1), (i + 1, i + 5, i + 6, i + 2), (i + 2, i + 6, i + 7, i + 3), (i + 3, i + 7, i + 4, i)])
    return V, F, W


def build(name="PROC_RIG", rename=None):
    """Armature and skinned mesh in the current scene; rename: {bone: new name} to test the bone map. Returns (rig, body)."""
    import bpy
    rename = rename or {}
    names, parent, rest, length = rest_pose()
    arm = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    from mathutils import Matrix
    made = []
    for i, n in enumerate(names):
        eb = arm.edit_bones.new(rename.get(n, n))
        eb.head, eb.tail = (0, 0, 0), (0, length[i], 0)
        eb.matrix = Matrix(rest[i].tolist())
        eb.length = length[i]
        if parent[i] >= 0:
            eb.parent = made[parent[i]]
        eb.use_deform = n != "root"
        made.append(eb)
    bpy.ops.object.mode_set(mode="OBJECT")
    V, F, W = mesh_data()
    me = bpy.data.meshes.new(name + "_body")
    me.from_pydata([tuple(map(float, v)) for v in V], [], F)
    me.validate()
    body = bpy.data.objects.new(name + "_body", me)
    bpy.context.scene.collection.objects.link(body)
    body.parent = rig
    groups = {}
    for i, w in enumerate(W):
        for b, v in w.items():
            b = rename.get(b, b)
            if b not in groups:
                groups[b] = body.vertex_groups.new(name=b)
            groups[b].add([i], v, "REPLACE")
    m = body.modifiers.new("Armature", "ARMATURE")
    m.object = rig
    return rig, body


def renamed(track, rename):
    """The same track with other bone names."""
    t = track.copy()
    t.names = [rename.get(n, n) for n in t.names]
    t.ix = {n: i for i, n in enumerate(t.names)}
    t.roles = {k: rename.get(v, v) for k, v in t.roles.items()}
    return t
