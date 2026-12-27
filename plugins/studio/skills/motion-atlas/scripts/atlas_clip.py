"""Put a recorded movement onto your character: a clip of the motion atlas, any BVH file or an animated armature -> an action with planted feet.

Segments are matched by direction, so a T-pose recording fits an A-pose rig, other rolls, names and proportions. The hips follow the recording in
leg lengths; a foot that carries weight is held on the ground, knees bend where the recorded ones do. Body only: fingers get a relaxed curl, hands
that touch things must be fitted afterwards. Needs a humanoid with one bone per limb segment (a Rigify control rig is refused).

blender -b hero.blend -P atlas_clip.py -- --armature Rig --clip 02_01 --loop --save hero_walk.blend
blender -b hero.blend -P atlas_clip.py -- --armature Rig --clip M1_A08 --first 40 --last 198 --name GetDown --save hero_down.blend
"""
import json
import math
import os
import re
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent.parent / "blender-mcp" / "scripts")]
import _bpyx as X  # noqa: E402
import _clip_rig as C  # noqa: E402
import atlas  # noqa: E402
import gait_clip as W  # noqa: E402
from _gait import limb, mv, smooth, two_bone  # noqa: E402

ZUP = np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]])  # BVH (y up) -> Blender (z up)
FLIP = np.diag([-1.0, 1.0, 1.0])
REACH = 0.997  # of the straight leg: a planted leg never locks out completely
MOST = 6000  # frames read at once


# ---------------------------------------------------------------------------------------------- recordings
def parse_bvh(text):
    """(names, parents, offsets, ends {joint: offset}, rotations [n, j, 3, 3], heads [n, j, 3], frames per second), z up."""
    top, _, tail = text.partition("MOTION")
    names, parent, offset, ends, chan, stack = [], [], [], {}, [], []
    end = False
    for line in top.splitlines():
        w = line.split()
        if not w:
            continue
        if w[0] in ("ROOT", "JOINT"):
            parent.append(stack[-1] if stack else -1)
            names.append(" ".join(w[1:]))
            offset.append(np.zeros(3))
            new = len(names) - 1
        elif w[0] == "End":
            end = True
        elif w[0] == "{":
            stack.append(None if end else new)
        elif w[0] == "}":
            if stack.pop() is None:
                end = False
        elif w[0] == "OFFSET":
            v = np.array([float(x) for x in w[1:4]])
            if end:
                ends[stack[-2]] = v
            else:
                offset[stack[-1]] = v
        elif w[0] == "CHANNELS":
            chan += [(stack[-1], c.lower()) for c in w[2:]]
    row = tail.strip().splitlines()
    hz = 1.0 / float(row[1].split(":")[1])
    D = [r.split() for r in row[2:] if r.strip()]
    D = np.array(D, float) if len({len(r) for r in D}) == 1 else np.zeros((0, 0))
    if D.ndim != 2 or D.shape[1] != len(chan) or not np.isfinite(D).all():
        raise ValueError("this BVH file is damaged: the number of values does not fit its channels")
    n = len(D)
    R = np.tile(np.eye(3), (n, len(names), 1, 1))
    root = np.zeros((n, 3))
    for c, (j, k) in enumerate(chan):
        a = "xyz".index(k[0])
        if k.endswith("position"):
            if parent[j] < 0:
                root[:, a] = D[:, c]
            continue
        t = np.radians(D[:, c])
        u, v = (a + 1) % 3, (a + 2) % 3
        M = np.tile(np.eye(3), (n, 1, 1))
        M[:, u, u] = M[:, v, v] = np.cos(t)
        M[:, v, u], M[:, u, v] = np.sin(t), -np.sin(t)
        R[:, j] = R[:, j] @ M
    P = np.zeros((n, len(names), 3))
    for j, p in enumerate(parent):
        if p < 0:
            P[:, j] = root + offset[j]
        else:
            P[:, j] = P[:, p] + mv(R[:, p], offset[j])
            R[:, j] = R[:, p] @ R[:, j]
    return names, parent, [ZUP @ o for o in offset], {j: ZUP @ v for j, v in ends.items()}, ZUP @ R @ ZUP.T, P @ ZUP.T, hz


def bvh_armature(names, parent, offset, ends):
    """A temporary armature with the rest pose of the recording."""
    data = bpy.data.armatures.new("ATLAS_source")
    arm = bpy.data.objects.new("ATLAS_source", data)
    bpy.context.scene.collection.objects.link(arm)
    X.object_mode()
    X.select_only([arm], arm)
    bpy.ops.object.mode_set(mode="EDIT")
    at = []
    for j, p in enumerate(parent):
        at.append(offset[j] * 0 if p < 0 else at[p] + offset[j])
    size = max(np.ptp(np.array(at), axis=0).max(), 1e-6)
    eb = []
    for j, nm in enumerate(names):
        kids = [at[k] for k, p in enumerate(parent) if p == j]
        tip = at[j] + ends[j] if j in ends else (np.mean(kids, 0) if kids else at[j])
        if np.linalg.norm(tip - at[j]) < 1e-3 * size:
            tip = at[j] + [0, 0, 0.02 * size]
        b = data.edit_bones.new(nm)
        b.head, b.tail = at[j].tolist(), tip.tolist()
        eb.append(b)
        if parent[j] >= 0:
            b.parent = eb[parent[j]]
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm


def load(clip=None, bvh=None, source=None, first=None, last=None, roles=None):
    """The recorded body: (rest geometry, {bone: change from rest [n, 3, 3]}, {bone: head [n, 3]}, frames per second, facts, objects to remove)."""
    if sum(x is not None for x in (clip, bvh, source)) != 1:
        raise ValueError("give one of --clip ID, --bvh FILE, --source ARMATURE")
    if source:
        arm = bpy.data.objects.get(source)
        act = arm.animation_data.action if arm and arm.animation_data else None
        if arm is None or arm.type != "ARMATURE" or act is None:
            raise ValueError(f"--source '{source}' is not an armature with an action")
        a, b = (int(math.floor(act.frame_range[0])) if first is None else first, int(math.ceil(act.frame_range[1])) if last is None else last)
        if not 1 < b - a < MOST:
            raise ValueError(f"--first {a} --last {b}: give 2 to {MOST} frames")
        rig = C.Rig(arm, roles)
        need = {n for v in rig.roles.values() for n in (v if isinstance(v, list) else [v])}
        M = C.read_pose(arm, range(a, b + 1), need)
        Q = {n: np.array([m / np.linalg.norm(m, axis=0) for m in M[n][:, :3, :3]]) @ (rig.rest[n][:3, :3] / np.linalg.norm(rig.rest[n][:3, :3], axis=0)).T for n in need}
        sc = bpy.context.scene.render
        return rig, Q, {n: M[n][:, :3, 3] for n in need}, sc.fps / sc.fps_base, {"source": source, "first": a, "last": b}, None
    if clip:
        root = atlas.library()
        text, meta = atlas.bvh(root, clip, first, last)
        facts = {"clip": meta["id"], "title": meta.get("title") or meta.get("ru"), "licence": meta["library"], "first": meta["first"], "last": meta["last"], "floor": meta.get("floor", 0.0) * meta.get("leg_source", 0.0)}
        table = json.loads((HERE / "accad_neutral.json").read_text(encoding="utf8"))  # measured by tests/tools/accad_neutral.py
        facts["neutral"] = {k: np.array(Quaternion(q).to_matrix()) for k, q in table.get(meta.get("person"), {}).items()} or None
    else:
        text = Path(bpy.path.abspath(bvh)).read_text(encoding="utf8", errors="replace")
        facts = {"bvh": os.path.basename(bvh)}
    names, parent, offset, ends, R, P, hz = parse_bvh(text)
    if bvh:
        a, b = first or 0, len(R) - 1 if last is None else last
        if not 0 <= a < b < len(R):
            raise ValueError(f"the file has frames 0 to {len(R) - 1}")
        R, P = R[a:b + 1], P[a:b + 1]
        facts.update(first=a, last=b)
    if len(R) > MOST:
        raise ValueError(f"{len(R)} frames at once: choose a part with --first and --last (at most {MOST})")
    arm = bvh_armature(names, parent, offset, ends)
    rig = C.Rig(arm, roles)
    return rig, {n: R[:, j] for j, n in enumerate(names)}, {n: P[:, j] for j, n in enumerate(names)}, hz, facts, arm


# ---------------------------------------------------------------------------------------------- small maths
def to_q(M):
    return C.quats(M)


def to_m(q):
    q = q / np.linalg.norm(q, axis=-1, keepdims=True)
    w, x, y, z = np.moveaxis(q, -1, 0)
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], -1),
                     np.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], -1),
                     np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1)], -2)


def yaw(a):
    c, s, o = np.cos(a), np.sin(a), np.zeros_like(a)
    return np.stack([np.stack([c, -s, o], -1), np.stack([s, c, o], -1), np.stack([o, o, o + 1], -1)], -2)


def facing(Q):
    """Heading of a body rotation: 0 looks along the character's forward (-y)."""
    f = Q[..., :, 1]  # back axis
    return np.arctan2(-f[..., 0], f[..., 1])


def blur(x, s):
    """Gaussian smoothing along the first axis, ends held."""
    if s <= 0:
        return x
    r = max(1, int(math.ceil(3 * s)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / s) ** 2)
    k /= k.sum()
    p = np.concatenate([np.repeat(x[:1], r, 0), x, np.repeat(x[-1:], r, 0)])
    return np.apply_along_axis(lambda c: np.convolve(c, k, "valid"), 0, p)


class Take:
    """The recorded body as segment rotations and leg-length positions in the character's own axes, on its own clock."""

    def __init__(self, rig, change, heads, hz, mirror=False, floor=None, neutral=None):
        r, A = rig.roles, rig.A
        self.hz, self.rig, self.floor = hz, rig, floor
        body = lambda n: A.T @ change[n] @ A  # noqa: E731
        N = dict(rig.F, **(neutral or {}))  # rotation from a person standing upright to the zero pose of the recording
        up = lambda n, k: body(n) @ N[k] if k in N else body(n)  # noqa: E731
        self.seg = {k: up(r[k], k) for k in ("pelvis", "head") if k in r}
        self.spine = [up(n, f"spine.{i}") for i, n in enumerate(r.get("spine", []))]
        self.neck = [up(n, f"neck.{i}") for i, n in enumerate(r.get("neck", []))]
        for s in C.SIDES:
            if f"clav.{s}" in r:
                self.seg[f"clav.{s}"] = up(r[f"clav.{s}"], f"clav.{s}")
            for p in ("thigh", "shank", "foot", "toe", "uarm", "farm", "hand"):
                k = f"{p}.{s}"
                if k in r and k in N:
                    self.seg[k] = up(r[k], k)
        to = lambda n: rig.b(heads[n]) - ([0, 0, (floor - rig.O @ A[:, 2]) / rig.L] if floor is not None else 0)  # noqa: E731
        hip = [to(r[f"thigh.{s}"]) for s in C.SIDES]
        self.mid = (hip[0] + hip[1]) / 2
        self.ankle = [to(r[f"foot.{s}"]) for s in C.SIDES]
        if mirror:
            other = {"L": "R", "R": "L"}
            self.seg = {(k[:-1] + other[k[-1]] if k[-2:] in (".L", ".R") else k): FLIP @ v @ FLIP for k, v in self.seg.items()}
            self.spine, self.neck = [FLIP @ v @ FLIP for v in self.spine], [FLIP @ v @ FLIP for v in self.neck]
            self.mid, self.ankle = self.mid @ FLIP, [a @ FLIP for a in self.ankle[::-1]]
        self.n = len(self.mid)

    def turn(self, a):
        """Turn the whole recording about the vertical through its start."""
        R = yaw(np.asarray(a, float))
        o = self.mid[0] * [1, 1, 0]
        self.seg = {k: R @ v for k, v in self.seg.items()}
        self.spine, self.neck = [R @ v for v in self.spine], [R @ v for v in self.neck]
        self.mid = (self.mid - o) @ R.T
        self.ankle = [(x - o) @ R.T for x in self.ankle]

    def at(self, t):
        """The recording at fractional frames t."""
        t = np.clip(t, 0, self.n - 1)
        i = np.minimum(t.astype(int), self.n - 2)
        f = (t - i)[:, None]
        rot = lambda M: to_m(_near(M, i, f))  # noqa: E731
        lin = lambda v: v[i] * (1 - f) + v[i + 1] * f  # noqa: E731
        return {"seg": {k: rot(v) for k, v in self.seg.items()}, "spine": [rot(v) for v in self.spine], "neck": [rot(v) for v in self.neck], "mid": lin(self.mid),
                "ankle": [lin(a) for a in self.ankle]}


def _near(M, i, f):
    q = to_q(M)
    return q[i] * (1 - f) + q[i + 1] * f


def upright(rig, change, heads, f):
    """Neutral trunk from a frame in which the recorded person stands straight, for skeletons with a bent zero pose."""
    r, A = rig.roles, rig.A
    v = rig.b(heads[r["thigh.L"]][f]) - rig.b(heads[r["thigh.R"]][f])
    Y = yaw(np.array([math.atan2(v[1], v[0])]))[0]
    names = {k: r[k] for k in ("pelvis", "head", "clav.L", "clav.R") if k in r}
    names.update({f"{k}.{i}": n for k in ("spine", "neck") for i, n in enumerate(r.get(k, []))})
    return {k: (A.T @ change[n][f] @ A).T @ Y for k, n in names.items()}


def find_loop(T, cycles, lo=0.35, hi=4.0):
    """(start, end) of the stretch that closes best: same pose and same velocity, heading and travel left out. Frames of the recording."""
    step = max(1, int(round(T.hz / 60)))
    fr = np.arange(0, T.n, step)
    p = T.at(fr.astype(float))
    back = yaw(-facing(p["seg"]["pelvis"]))
    feat = [np.einsum("nij,nj->ni", back, a - p["mid"]) * 1.5 for a in p["ankle"]]
    feat += [(back @ p["seg"][k])[:, :, 2] * w for k, w in (("thigh.L", 1), ("thigh.R", 1), ("shank.L", 0.7), ("shank.R", 0.7), ("uarm.L", 0.5), ("uarm.R", 0.5), ("farm.L", 0.3), ("farm.R", 0.3))
             if k in p["seg"]]
    F = np.concatenate(feat + [p["mid"][:, 2:] * 1.5], 1)
    dt = step / T.hz
    F = np.concatenate([F, np.gradient(F, axis=0) / dt * 0.12], 1)
    a, b = int(round(lo * cycles / dt)), int(round(hi * cycles / dt))
    if len(fr) < a + 2:
        raise ValueError(f"the part is {T.n / T.hz:.2f} s long: too short to find a loop in it")
    D = np.sqrt(np.maximum((F ** 2).sum(1)[:, None] + (F ** 2).sum(1)[None] - 2 * F @ F.T, 0))
    i, j = np.indices(D.shape)
    D[(j - i < a) | (j - i > b)] = np.inf
    spread = np.median(np.linalg.norm(F - F.mean(0), axis=1))
    S1, S2 = np.vstack([np.zeros(F.shape[1]), np.cumsum(F, 0)]), np.r_[0, np.cumsum((F ** 2).sum(1))]
    m = np.maximum(j - i, 1)
    inside = np.sqrt(np.maximum((S2[j] - S2[i]) / m - ((S1[1:][j - 1] - S1[i]) ** 2).sum(-1) / m ** 2, 0)) if len(fr) <= 1200 else None
    if inside is None:
        inside = np.array([np.sqrt(np.maximum((S2 - S2[x]) / np.maximum(np.arange(len(S2)) - x, 1)
                                              - ((S1 - S1[x]) ** 2).sum(1) / np.maximum(np.arange(len(S2)) - x, 1) ** 2, 0))[:len(fr)] for x in range(len(fr))])
    D[inside < 0.6 * spread] = np.inf  # standing still closes best and shows nothing: the poses must move apart, then meet again
    best = D.min()
    if not np.isfinite(best):
        raise ValueError("no loop in this part: choose another with --first and --last")
    good = np.argwhere(D <= max(best * 1.15, best + 0.02 * spread))
    k = good[np.lexsort((D[good[:, 0], good[:, 1]], good[:, 1] - good[:, 0]))][0]
    return float(fr[k[0]]), float(fr[k[1]]), float(D[k[0], k[1]] / max(spread, 1e-9))


def close(p):
    """Remove heading drift and the last difference between the ends, evenly over the cycle. Returns the travel per cycle."""
    n = len(p["mid"]) - 1
    w = np.arange(n + 1) / n
    turn = facing(p["seg"]["pelvis"])
    d = (turn[-1] - turn[0] + math.pi) % (2 * math.pi) - math.pi
    R = yaw(-d * w)
    rel = [np.einsum("nij,nj->ni", R, a - p["mid"]) for a in p["ankle"]]
    step = np.einsum("nij,nj->ni", R[:-1], np.diff(p["mid"], axis=0))
    mid = np.concatenate([p["mid"][:1], p["mid"][0] + np.cumsum(step, 0)])
    go = (mid[-1] - mid[0]) * [1, 1, 0]
    ramp = (w - 0.5)[:, None]
    mid[:, 2:] -= ramp * (mid[-1, 2] - mid[0, 2])
    ang = facing(R @ p["seg"]["pelvis"]).mean()  # look straight ahead on average
    if np.linalg.norm(go) > 0.15:  # and travel along a clean direction when it is close to one
        way = math.atan2(go[0], -go[1]) - ang
        near = round(way / (math.pi / 4)) * math.pi / 4
        ang += way - near if abs(way - near) < math.radians(15) else 0
    S = yaw(-ang)

    def fix(M):
        q = to_q(R @ M)
        a, b = Quaternion(q[0]), Quaternion(q[-1])
        e = b @ a.inverted()
        if e.w < 0:
            e.negate()
        ax, an = e.to_axis_angle()
        return S @ np.array([np.array((Quaternion(ax, -an * (x - 0.5)) @ Quaternion(v)).to_matrix()) for x, v in zip(w, q)])
    p["seg"] = {k: fix(v) for k, v in p["seg"].items()}
    p["spine"], p["neck"] = [fix(v) for v in p["spine"]], [fix(v) for v in p["neck"]]
    rel = [(x - ramp * (x[-1] - x[0])) @ S.T for x in rel]
    p["mid"] = (mid - mid[0] * [1, 1, 0]) @ S.T
    p["ankle"] = [p["mid"] + x for x in rel]
    return go @ S.T


# ---------------------------------------------------------------------------------------------- feet
def runs(m):
    e = np.flatnonzero(np.diff(np.r_[False, m, False].astype(int)))
    return list(zip(e[::2], e[1::2]))


def turn_to(a, b):
    """Shortest rotation that brings direction a to b."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    ax = np.cross(a, b)
    n = np.linalg.norm(ax)
    return np.array(Matrix.Rotation(math.atan2(n, a @ b), 3, (ax / n).tolist())) if n > 1e-9 else np.eye(3)


def feet_of(rig):
    """Per side, in the frame of the level foot, from the ankle: outermost points of the rigid part and of the toes, the toe joint, ankle height."""
    out = []
    g = np.arange(-2, 3) / 2.0
    D = np.array([(x, y, z) for x in g for y in g for z in g if max(abs(x), abs(y), abs(z)) == 1.0])
    for i, s in enumerate(C.SIDES):
        F, a = rig.F[f"foot.{s}"], rig.J["ankle"][i]
        P, T = rig._foot_points(s)
        geo, h, toe = rig.geo, rig.geo["ankle_h"], rig.roles.get(f"toe.{s}")
        if rig.from_mesh and len(P) > 8:
            q = (rig.b(P) - a) @ F
            pick = lambda m: m[np.unique((m @ D.T).argmax(0))] if len(m) else m  # noqa: E731
            hard, soft = (pick(q[~T]), pick(q[T])) if toe and T.any() and (~T).any() else (pick(q), q[:0])
        else:
            half = geo["foot_w"] / 2
            side = lambda m: np.concatenate([np.c_[np.full(len(m), x), -m[:, 0], m[:, 1] - h] for x in (-half, half)])  # noqa: E731
            hard, soft = (side(geo["heel_part"]), side(geo["toe"])) if geo.get("toe") is not None else (side(geo["sole"]), np.zeros((0, 3)))
        h = -float(min(hard[:, 2].min(), soft[:, 2].min() if len(soft) else 0))
        ball = (rig.b(rig.head(toe)) - a) @ F if len(soft) else None
        out.append({"hard": hard, "soft": soft, "ball": ball, "under": float(ball[2] - soft[:, 2].min()) if len(soft) else 0.0, "h": h})
    return out


def touch(Q, ank, v, rate, speed):
    """One foot: (lowest point [n], contact [n], slide of the touching part per frame [n - 1, 2])."""
    q = ank[:, None] + np.einsum("nij,kj->nki", Q, v["hard"])
    if v["ball"] is not None:  # with the heel up the toes lie flat under their joint
        q = np.concatenate([q, (ank + mv(Q, v["ball"]) - [0, 0, v["under"]])[:, None]], 1)
    z = q[:, :, 2]
    low, zz = z.min(1), (z[1:] + z[:-1]) / 2
    w = np.exp(-(zz - zz.min(1, keepdims=True)) / 0.004)
    w /= w.sum(1, keepdims=True)
    d = np.einsum("nk,nkj->nj", w, np.diff(q[:, :, :2], axis=0))
    sp = np.linalg.norm(d, axis=1) * rate
    sp = np.r_[sp[:1], np.minimum(sp[1:], sp[:-1]), sp[-1:]]
    lim = np.maximum(0.40, 0.30 * speed)
    core, wide = (low < 0.045) & (sp < lim), (low < 0.07) & (sp < 1.8 * lim)
    n, c = len(low), np.zeros(len(low), bool)
    for a, b in runs(wide):
        if core[a:b].any():
            c[a:b] = True
    for a, b in runs(~c):
        if a > 0 and b < n and b - a <= max(1, round(0.05 * rate)) and low[a:b].max() < 0.07:
            c[a:b] = True
    for a, b in runs(c):
        if b - a < max(2, round(0.07 * rate)) and a > 0 and b < n:
            c[a:b] = False
    return low, c, d


def between_runs(o, c):
    """Corrections known while the foot stands, eased from one step to the next in the air."""
    rr = runs(c)
    if rr:
        o[:rr[0][0]], o[rr[-1][1]:] = o[rr[0][0]], o[rr[-1][1] - 1]
        for (_, a), (b, _) in zip(rr[:-1], rr[1:]):
            u = smooth((np.arange(a, b) - (a - 1)) / (b - a + 1)).reshape(-1, *[1] * (o.ndim - 1))
            o[a:b] = o[a - 1] * (1 - u) + o[b] * u
    return o


def still(h, c, most=math.radians(14)):
    """Turn per frame that keeps one heading during each step. A step that turns further is a pivot and stays."""
    h, o = np.unwrap(h), np.zeros(len(h))
    for a, b in runs(c):
        x = h[a:b]
        if np.ptp(x) < most:
            o[a:b] = np.median(x) - x
    return between_runs(o, c)


def plant(p, shape, rate, lock=True, known=False):
    """Hold the feet: (contact [2, n], ankles [2][n, 3], ground runs [2][[first, last, height]]). p travels with the body; its foot rotations are
    levelled: a recorded foot that stands on its edge or toes in every step is a skeleton that was not level at rest."""
    n = len(p["mid"])
    ank = [a + [0, 0, shape[i]["h"] - p["ankle_h"]] for i, a in enumerate(p["ankle"])]
    speed = blur(np.linalg.norm(np.gradient(p["mid"][:, :2], axis=0), axis=1) * rate, 0.05 * rate)
    keys = [f"foot.{s}" for s in C.SIDES]
    for step in range(3):
        got = [touch(p["seg"][k], ank[i], shape[i], rate, speed) for i, k in enumerate(keys)]
        floor = np.percentile(np.minimum(got[0][0], got[1][0]), 8)
        floor = min(max(floor, -0.05), 0.02) if known else floor  # someone may lie or hang through the whole part
        ank = [a - [0, 0, floor] for a in ank]
        p["mid"] = p["mid"] - [0, 0, floor]
        got = [touch(p["seg"][k], ank[i], shape[i], rate, speed) for i, k in enumerate(keys)]
        for _, c, _ in got:
            c &= p["mid"][:, 2] > 0.28  # lying: the feet carry nothing
        if step == 2 or not lock:
            break
        for i, k in enumerate(keys):
            flat = np.array([j for a, b in runs(got[i][1]) for j in range(a + int(0.25 * (b - a)), a + max(int(0.6 * (b - a)), int(0.25 * (b - a)) + 1))], int)
            z = p["ankle"][i][flat, 2]
            flat = flat[z < min(z.min(initial=9) + 0.02, p["ankle_h"] + 0.045)] if known else flat  # not the ones on tiptoe
            if not len(flat):
                continue
            up = np.median(p["seg"][k][flat][:, 2, :], 0)  # the ground's normal as the foot sees it in the middle of its steps
            if not step and math.degrees(math.acos(min(1.0, up[2] / np.linalg.norm(up)))) < 35:
                fix = turn_to(np.array([0, 0, 1.0]), up)
                for q in (k, "toe" + k[4:]):
                    if q in p["seg"]:
                        p["seg"][q] = p["seg"][q] @ fix
            w = blur(got[i][1].astype(float)[:, None], 0.03 * rate)[:, 0]
            side = p["seg"][k][:, :, 0]
            tilt = np.arctan2(side[:, 2], np.linalg.norm(side[:, :2], axis=1))  # the sole's edge: level while it stands
            back = p["seg"][k][:, :, 1]
            tilt = np.where(np.abs(tilt) < math.radians(50), tilt, 0)
            R = np.array([np.array(Matrix.Rotation(x, 3, u.tolist())) for x, u in zip(tilt * w, back)])
            R = yaw(still(facing(R @ p["seg"][k]), got[i][1])) @ R
            for q in (k, "toe" + k[4:]):
                if q in p["seg"]:
                    p["seg"][q] = R @ p["seg"][q]
    contact, out, where = np.array([g[1] for g in got]), [], [[], []]
    for i, (low, c, d) in enumerate(got):
        o = np.zeros((n, 3))
        for a, b in runs(c):
            g = float(np.median(low[a:b]))
            g = 0.0 if abs(g) < 0.06 else g  # a step or another level keeps its own height
            where[i].append([int(a), int(b - 1), round(g, 3)])
            off = np.r_[np.zeros((1, 2)), -np.cumsum(d[a:b - 1], 0)] if lock else np.zeros((b - a, 2))
            o[a:b, :2] = off - (off[0] + off[-1]) / 2
            o[a:b, 2] = g - low[a:b]
        o = between_runs(o, c)
        o[~c, 2] = np.maximum(o[~c, 2], 0.002 - low[~c])
        out.append(ank[i] + o)
    return contact, out, where


def legs(p, ankle, contact, geo, rate, give=True):
    """Two-bone legs to the held ankles. The hips give way a little where a planted leg would not reach. (segments, hip drop [n], worst miss)."""
    l1, l2, J = geo["l1"], geo["l2"], p["J"]
    drop = np.zeros(len(p["mid"]))
    root = [p["mid"] + mv(p["seg"]["pelvis"], J["hip"][i] - J["mid"]) for i in range(2)]
    for i in range(2):
        full = REACH * (l1[i] + l2[i])
        v = root[i] - ankle[i]
        flat = np.minimum(np.linalg.norm(v[:, :2], axis=1), full * 0.98)
        need = np.where(contact[i], v[:, 2] - np.sqrt(full ** 2 - flat ** 2), 0)
        drop = np.maximum(drop, need)
    k = max(1, round(0.06 * rate))
    pad = np.pad(np.maximum(drop, 0), k, mode="edge")
    drop = blur(np.max([pad[j:j + len(drop)] for j in range(2 * k + 1)], 0)[:, None], 0.04 * rate)[:, 0]
    drop = np.minimum(drop, 0.08) if give else drop * 0
    out, miss = {}, 0.0
    for i, s in enumerate(C.SIDES):
        hinge = p["seg"][f"thigh.{s}"][:, :, 0] + p["seg"][f"shank.{s}"][:, :, 0]
        fwd = np.cross(-p["seg"][f"thigh.{s}"][:, :, 2] - p["seg"][f"shank.{s}"][:, :, 2], hinge)
        up, lo, hi, far = two_bone(root[i] - drop[:, None] * [0, 0, 1], ankle[i], fwd, l1[i], l2[i], stretch=REACH)
        out[f"thigh.{s}"], out[f"shank.{s}"] = limb(up, hi), limb(lo, hi)
        miss = max(miss, float(np.max(np.where(contact[i], far - REACH, 0), initial=0)))
    return out, drop, miss


def toes(p, ankle, shape, where, rate):
    """Toe rotations that lie on the ground instead of going through it."""
    out = {}
    for i, s in enumerate(C.SIDES):
        v = shape[i]
        if v["ball"] is None:
            continue
        Q = p["seg"][f"foot.{s}"]
        T, t = p["seg"].get(f"toe.{s}", Q).copy(), v["soft"] - v["ball"]
        B = ankle[i] + mv(Q, v["ball"])
        g = np.zeros(len(B))
        for a, b, z in where[i]:
            g[a:b + 1] = z
        on = np.zeros(len(B))
        for a, b, _ in where[i]:  # standing: flat on the ground, turned like the foot; not when the foot itself stands upright on its tip
            on[a:b + 1] = smooth((Q[a:b + 1, 2, 2] - 0.15) / 0.35)
        if on.any():
            back = Q[:, :, 1] * [1, 1, 0]
            back /= np.maximum(np.linalg.norm(back, axis=1, keepdims=True), 1e-9)
            up = np.tile([0, 0, 1.0], (len(B), 1))
            level, on = np.stack([np.cross(back, up), back, up], -1), np.maximum(on, blur(on[:, None], 0.03 * rate)[:, 0])
            q0, q1 = to_q(T), to_q(level)
            q1 = q1 * np.where((q0 * q1).sum(1) < 0, -1.0, 1.0)[:, None]
            T = to_m(q0 * (1 - on[:, None]) + q1 * on[:, None])
        ax = Q[:, :, 0]
        for _ in range(8):
            q = np.einsum("nij,kj->nki", T, t)
            k = q[:, :, 2].argmin(1)
            lowest = q[np.arange(len(q)), k]
            deep = g - (B[:, 2] + lowest[:, 2])
            arm = np.linalg.norm(np.cross(ax, lowest), axis=1)  # how far a turn about the foot's cross axis can lift that point
            front = -(lowest * Q[:, :, 1]).sum(1)
            a = np.where((deep > 1e-4) & (front > 0.2 * v["under"]), np.arcsin(np.clip(deep / np.maximum(arm, 1e-6), 0, 0.7)), 0)
            if not a.any():
                break
            T = np.array([np.array(Matrix.Rotation(-x, 3, u.tolist())) if x else np.eye(3) for x, u in zip(a, ax)]) @ T
        out[f"toe.{s}"] = T
        deep = g - (B[:, 2] + np.einsum("nij,kj->nki", T, t)[:, :, 2].min(1))
        ankle[i][:, 2] += np.maximum(deep, 0)
    return out


def outline(rig):
    """Outermost skin points of every bone except the feet: {bone: points [n, 4] at rest}."""
    g = (-1, 0, 1)
    D = np.array([(x, y, z) for x in g for y in g for z in g if x or y or z], float)
    skip = set()
    for s in C.SIDES:
        n = rig.roles[f"foot.{s}"]
        skip |= {n} | {b.name for b in rig.B[n].children_recursive}
    inv, pts = rig.arm.matrix_world.inverted(), {}
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH" or not len(ob.data.vertices):
            continue
        rows = {}
        if ob.parent == rig.arm and ob.parent_type == "BONE":
            M = rig.arm.data.bones[ob.parent_bone].matrix_local @ rig.arm.pose.bones[ob.parent_bone].matrix.inverted() @ inv @ ob.matrix_world
            rows[ob.parent_bone] = [v.co[:] for v in ob.data.vertices]
        elif any(m.type == "ARMATURE" and m.object == rig.arm for m in ob.modifiers):
            M, name = inv @ ob.matrix_world, {g.index: g.name for g in ob.vertex_groups if g.name in rig.B}
            for v in ob.data.vertices:
                w = [(g.weight, g.group) for g in v.groups if g.group in name]
                if w:
                    rows.setdefault(name[max(w)[1]], []).append(v.co[:])
        for n, co in rows.items():
            if n not in skip:
                q = np.c_[np.array(co), np.ones(len(co))] @ np.array(M).T
                pts.setdefault(n, []).append(q[np.unique((q[:, :3] @ D.T).argmax(0))])
    return {n: np.concatenate(q) for n, q in pts.items()}


def lows(rig, pts, M):
    """Lowest skin point per frame of the trunk and thighs, and of either hand (leg lengths)."""
    n = len(next(iter(M.values())))
    hand = [{b.name for b in rig.B[rig.roles[f"hand.{s}"]].children_recursive} | {rig.roles[f"hand.{s}"]} if f"hand.{s}" in rig.roles else set() for s in C.SIDES]
    arm = {b.name for s in C.SIDES if f"uarm.{s}" in rig.roles for b in rig.B[rig.roles[f"uarm.{s}"]].children_recursive} | {rig.roles.get(f"uarm.{s}") for s in C.SIDES}
    out = np.full((3, n), np.inf)
    for b, q in pts.items():
        z = rig.b(((q @ np.linalg.inv(rig.rest[b]).T) @ M[b].transpose(0, 2, 1))[:, :, :3])[:, :, 2].min(1)
        for i, own in enumerate((b not in arm, b in hand[0], b in hand[1])):
            if own:
                out[i] = np.minimum(out[i], z)
    return out


def rise(deep, rate, wrap):
    """A smooth lift that is never less than what is needed."""
    k = max(1, round(0.05 * rate))
    pad = np.pad(deep, k, mode="wrap" if wrap else "edge")
    return blur(np.max([pad[j:j + len(deep)] for j in range(2 * k + 1)], 0)[:, None], 0.03 * rate)[:, 0]


def arms_up(rig, p, M, i, s, up):
    """Bend the arm so that the hand comes up by `up` per frame."""
    P = [rig.b(M[rig.roles[f"{k}.{s}"]][:, :3, 3]) for k in ("uarm", "farm", "hand")]
    l1, l2 = (float(np.median(np.linalg.norm(b - a, axis=1))) for a, b in zip(P[:-1], P[1:]))
    out = P[1] - (P[0] + P[2]) / 2 + 1e-6 * p["seg"]["pelvis"][:, :, 1]
    a, b, *_ = two_bone(P[0], P[2] + up[:, None] * [0, 0, 1], out, l1, l2, stretch=REACH)
    for k, d in (("uarm", a), ("farm", b)):
        Q = p["seg"].get(f"{k}.{s}")
        if Q is not None:
            old = -Q[:, :, 2]
            new = d / np.linalg.norm(d, axis=1, keepdims=True)
            p["seg"][f"{k}.{s}"] = np.array([turn_to(x, y) if t > 0 else np.eye(3) for x, y, t in zip(old, new, up)]) @ Q


# ---------------------------------------------------------------------------------------------- one clip
def spread(chain, base, n):
    """Rotations for n bones from a recorded chain of another length; base is the segment below the chain."""
    rows = [base] + chain
    out = []
    for i in range(n):
        x = (i + 1) / n * (len(rows) - 1)
        k = min(int(x), len(rows) - 2) if len(rows) > 1 else 0
        out.append(rows[0] if len(rows) == 1 else W.between(rows[k], rows[k + 1], x - k) if 1e-6 < x - k < 1 - 1e-6 else rows[k + (x - k > 0.5)])
    return out


def write(rig, w, p, ankle, where, travel, curl):
    r, J, F, s_ = rig.roles, rig.J, rig.F, p["seg"]
    pel = s_["pelvis"]
    w.seg(r["pelvis"], pel)
    w.place(r["pelvis"], p["mid"] + mv(pel, J["pelvis"] - J["mid"]) + travel)
    spine, neck = r.get("spine", []), r.get("neck", [])
    for b, Q in zip(spine, spread(p["spine"], pel, len(spine))):
        w.seg(b, Q)
    top = p["spine"][-1] if p["spine"] else pel
    head = s_.get("head", top)
    for b, Q in zip(neck, spread(p["neck"][:] or [W.between(top, head, 0.5)], top, len(neck))):
        w.seg(b, Q)
    if "head" in r:
        w.seg(r["head"], head)
    rel = {}
    for i, s in enumerate(C.SIDES):
        if f"clav.{s}" in r:
            w.seg(r[f"clav.{s}"], s_.get(f"clav.{s}", top))
        parts = ["uarm", "farm", "hand"] + (["foot", "toe"] if s in rig.ik else ["thigh", "shank", "foot", "toe"])
        for q in parts:
            k = f"{q}.{s}"
            if k in r and k in F:
                Q = s_.get(k)
                if Q is None:  # the recording has no such segment: follow the one above
                    Q = s_.get(f"farm.{s}" if q == "hand" else f"foot.{s}" if q == "toe" else "")
                if Q is not None:
                    w.seg(r[k], Q, F[k])
                    rel[r[k]] = Q @ F[k].T
        if s in rig.ik:
            foot, pole = rig.ik[s]
            w.place(foot, ankle[i] + travel)
            if pole:
                hip = p["mid"] + mv(pel, J["hip"][i] - J["mid"])
                knee = hip - s_[f"thigh.{s}"][:, :, 2] * rig.geo["l1"][i]
                out = np.cross(-s_[f"thigh.{s}"][:, :, 2], s_[f"thigh.{s}"][:, :, 0])
                w.place(pole, knee + out * np.linalg.norm(rig.b(rig.head(pole)) - J["knee"][i]) + travel)
    for name, axis, share in sorted(rig.fingers(), key=lambda f: len(rig.B[f[0]].parent_recursive)):
        up = next((q.name for q in rig.B[name].parent_recursive if q.name in rel), None)
        if up:
            rel[name] = rel[up] @ np.array(Matrix.Rotation(math.radians(curl) * share, 3, axis.tolist()))
            w.seg(name, rel[name])


def run(armature=None, clip=None, bvh=None, source=None, first=None, last=None, loop=False, cycles=1, travel=None, name=None, fps=None, rate=1.0, mirror=False, feet="lock",
        face="start", curl=15.0, roles=None, source_roles=None, leg_m=None, stand=None, keep_source=False, save=None):
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE" and o.name != source]
    if armature:
        arm = bpy.data.objects.get(armature)
        if arm is None or arm.type != "ARMATURE":
            raise ValueError(f"no armature '{armature}'; the scene has {[o.name for o in arms]}")
    elif len(arms) == 1:
        arm = arms[0]
    else:
        raise ValueError(f"pass --armature, the scene has {[o.name for o in arms]}")
    read = lambda v: json.loads(Path(v).read_text(encoding="utf8")) if isinstance(v, str) else v  # noqa: E731
    X.object_mode()
    bpy.context.view_layer.update()
    rig = W.Rig(arm, read(roles), leg_m=leg_m)
    r = rig.roles
    if rig.rigify:
        raise ValueError("Rigify control rig: not supported, run on the plain deform skeleton (the exported one)")
    for s, (foot, _) in rig.ik.items():
        if foot != r[f"foot.{s}"]:
            raise ValueError(f"the leg IK target '{foot}' is not the foot bone '{r[f'foot.{s}']}': mute the leg IK or name the target as foot.{s} in --roles")
    travel = travel or ("belt" if loop else "keep")
    if travel == "root" and r.get("root") in (None, r["pelvis"]):
        raise ValueError("--travel root needs a root bone above the hips: add one, or use keep or belt")
    sc = bpy.context.scene
    if fps:
        sc.render.fps, sc.render.fps_base = int(fps), 1.0
    out_fps = sc.render.fps / sc.render.fps_base
    src, change, heads, hz, facts, temp = load(clip, bvh, source, first, last, read(source_roles))
    try:
        if stand is not None and not 0 <= stand - facts["first"] <= facts["last"] - facts["first"]:
            raise ValueError(f"--stand {stand} is outside frames {facts['first']} to {facts['last']}")
        neutral = facts.pop("neutral", None) if stand is None else upright(src, change, heads, stand - facts["first"])
        facts.pop("neutral", None)
        T = Take(src, change, heads, hz, mirror, facts.pop("floor", None), neutral)
        notes = [f"recording: {n}" for n in src.notes if "heel and sole" not in n and "leg measures" not in n] + rig.notes
        miss = [k for k in ("uarm.L", "farm.L", "head") if k in r and k not in T.seg]
        if miss:
            notes.append(f"the recording has no {', '.join(miss)}: those bones follow the segment above")
        gap = None
        if loop:
            a, b, gap = find_loop(T, max(1, int(cycles)))
        else:
            a, b = 0.0, T.n - 1.0
        n = max(int(round((b - a) / hz / rate * out_fps)), 2)
        if not loop:
            b = min(b, a + n / out_fps * rate * hz)
        t = a + (b - a) * np.arange(n + 1) / n if loop else np.minimum(a + np.arange(n + 1) / out_fps * rate * hz, T.n - 1)
        if not loop and face == "start":
            T.turn(-facing(T.at(np.array([a]))["seg"]["pelvis"])[0])
        p = T.at(t)
        go = np.zeros(3)
        if loop:
            go = close(p)
        else:
            o = p["mid"][0] * [1, 1, 0]
            p["mid"], p["ankle"] = p["mid"] - o, [x - o for x in p["ankle"]]
        p["ankle_h"], p["J"] = src.geo["ankle_h"], rig.J
        if loop:  # three copies in a row, the middle one is used: a cycle has no first and last step
            q = {"seg": {k: np.concatenate([v[:-1]] * 3 + [v[-1:]]) for k, v in p["seg"].items()}, "ankle_h": p["ankle_h"], "J": p["J"]}
            far = lambda v: np.concatenate([v[:-1] + go * k for k in range(3)] + [v[-1:] + go * 2])  # noqa: E731
            q["mid"], q["ankle"] = far(p["mid"]), [far(x) for x in p["ankle"]]
        else:
            q = p
        shape = feet_of(rig)
        contact, ankle, where = plant(q, shape, out_fps, feet == "lock", T.floor is not None)
        q["seg"].update(toes(q, ankle, shape, where, out_fps))
        leg, drop, short = legs(q, ankle, contact, rig.geo, out_fps)
        q["seg"].update(leg)
        q["mid"] = q["mid"] - drop[:, None] * [0, 0, 1]
        if loop:
            m = slice(n, 2 * n + 1)
            p["seg"] = {k: v[m] for k, v in q["seg"].items()}
            for v in p["seg"].values():
                v[-1] = v[0]
            p["mid"] = q["mid"][m] - go
            p["mid"][-1] = p["mid"][0] + go
            ankle, contact, drop = [x[m] - go for x in ankle], contact[:, m], drop[m]
            where = [[[x - n, y - n, g] for x, y, g in w if y >= n and x <= 2 * n] for w in where]
        move = np.zeros((n + 1, 3))
        if travel == "belt":
            go = go if loop else (p["mid"][-1] - p["mid"][0]) * [1, 1, 0]
            move = -go * (np.arange(n + 1) / n)[:, None]
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix()
        name = name or re.sub(r"\W+", "_", f"{facts.get('clip') or facts.get('bvh') or facts.get('source')}" + ("_loop" if loop else ""))
        lift, skin = np.zeros(n + 1), outline(rig)
        for step in range(3):  # a body that lies, kneels or rolls is thicker or thinner than the recorded one: keep it on the floor
            w = C.Writer(rig)
            write(rig, w, p, ankle, where, move, curl)
            if travel == "root":
                path = blur(p["mid"] * [1, 1, 0], 0.15 * out_fps) if not loop else go * (np.arange(n + 1) / n)[:, None]
                w.place(r["root"], rig.b(rig.head(r["root"])) + path - path[0])
            act, slot, cb = C.channelbag(arm, name)
            C.key_bones(arm, cb, w.bake(n + 1, bool(rig.ik)), 1)
            C.assign(arm, act, slot)
            if not skin or step == 2 or feet != "lock":
                break
            M = C.read_pose(arm, np.arange(n + 1) + 1, set(skin) | {r[f"{k}.{s}"] for k in ("uarm", "farm", "hand") for s in C.SIDES if f"{k}.{s}" in r})
            deep = np.maximum(0.002 - lows(rig, skin, M), 0)
            if deep.max() < 0.006:
                break
            more = rise(deep[0], out_fps, loop) if deep[0].max() > 0.006 else np.zeros(n + 1)
            lift += more
            p["mid"] = p["mid"] + more[:, None] * [0, 0, 1]
            leg, _, far = legs(p, ankle, contact, rig.geo, out_fps, give=False)
            p["seg"].update(leg)
            short = max(short, far)
            for i, s in enumerate(C.SIDES):
                if deep[1 + i].max() > 0.006 and all(f"{k}.{s}" in r for k in ("uarm", "farm", "hand")):
                    arms_up(rig, p, M, i, s, np.maximum(rise(deep[1 + i], out_fps, loop) - more, 0))
        act.use_frame_range, act.frame_start, act.frame_end, act.use_cyclic = True, 1, n + 1, bool(loop) and travel != "root"
        for i, s in enumerate(C.SIDES):
            for x, y, _ in where[i]:
                if 0 < x <= n:
                    act.pose_markers.new(f"{s}FootDown").frame = 1 + x
                if 0 <= y < n:
                    act.pose_markers.new(f"{s}FootUp").frame = 1 + y
        flat = all(g == 0 for w_ in where for _, _, g in w_)
        got = None
        if contact.any() and flat and feet == "lock":
            back = move[1] - move[0] if travel == "belt" else np.zeros(3)
            got = measure(rig, contact, np.arange(n + 1) + 1, back)
    finally:
        if temp is not None and not keep_source:
            data = temp.data
            bpy.data.objects.remove(temp, do_unlink=True)
            bpy.data.armatures.remove(data)
        X.select_only([arm], arm)
    bad = []
    if got:
        lim = dict(W.LIMIT, slide_mm=1.5)
        bad = [f"{k} {got[j]:.2f} > {lim[k]}" for k, j in (("slide_mm", "slide_mm_p95"), ("sink_mm", "sink_mm"), ("float_mm", "float_mm")) if got[j] > lim[k]]
        if loop and got["loop_gap_deg"] > W.LIMIT["loop_deg"] and travel != "root":
            bad.append(f"loop gap {got['loop_gap_deg']:.2f} deg")
    elif not contact.any():
        notes.append("no foot is ever planted in this part")
    elif not flat:
        notes.append("the feet stand on different heights (steps): contact heights are in 'contacts', feet not measured")
    else:
        notes.append("feet not measured: no mesh is skinned to them" if feet == "lock" else "feet left as recorded")
    if gap is not None and gap > 0.35:
        notes.append(f"weak loop: the ends differ by {gap:.2f} of the clip's own range, spread over the cycle; try another part or clip")
    if short > 0.004:
        notes.append(f"a planted leg is {short * 900:.0f} mm too short at worst (for a 0.9 m leg): the stride is long for this rig")
    if facts.get("licence", "").startswith("ACCAD"):
        notes.append("ACCAD recording: CC BY 3.0, name 'ACCAD, The Ohio State University' in the credits")
    k = rig.world  # metres per leg length
    return {"ok": not bad, "problems": bad, "action": act.name, "armature": arm.name, "from": facts, "frames": [1, n + 1], "fps": out_fps, "seconds": round(n / out_fps, 3),
            "loop": ({"recording_frames": [round(a + facts["first"], 1), round(b + facts["first"], 1)], "end_difference": round(gap, 3)} if loop else None), "travel": travel,
            "ground_speed": round(float(np.linalg.norm(go)) * k / (n / out_fps), 3) if travel == "belt" or loop else None,
            "ground_direction_deg": round(math.degrees(math.atan2(go[0], -go[1])), 1) if np.linalg.norm(go) > 0.05 else None,
            "hip_drop_mm": round(float(drop.max()) * k * 1000, 1), "body_lift_mm": round(float(lift.max()) * k * 1000, 1), "contacts": {s: [[1 + x, 1 + y] + ([round(g * k, 3)] if g else []) for x, y, g in where[i]] for i, s in enumerate(C.SIDES)},
            "feet": {k_: round(v, 3) for k_, v in got.items()} if got else None, "notes": notes}


def measure(rig, contact, frames, belt):
    """Read the written clip back: slide of the stillest point of the touching patch per frame, sink, float (mm for a 0.9 m leg), loop gap."""
    r = rig.roles
    skins = [W.foot_skin(rig, s) for s in C.SIDES]
    if any(P is None for P, _ in skins):
        return None
    M = C.read_pose(rig.arm, frames, {b for k in r for b in (r[k] if isinstance(r[k], list) else [r[k]])} | {b for _, w in skins for b in w})
    slide, sink, high = [0.0], 0.0, 0.0
    ang = np.arange(96) * math.pi / 48
    U = np.c_[np.cos(ang), np.sin(ang)]
    for i, (P, w) in enumerate(skins):
        q = sum(x[None, :, None] * (P @ np.linalg.inv(rig.rest[b]).T @ M[b].transpose(0, 2, 1))[:, :, :3] for b, x in w.items())
        q = rig.b(q) * 900.0
        low, on = q[:, :, 2].min(1), contact[i]
        sink = min(sink, float(low.min()))
        high = max(high, float(low[on].max(initial=0)))
        for f in np.flatnonzero(on[:-1] & on[1:]):
            down = np.maximum(q[f, :, 2], q[f + 1, :, 2]) < W.TOUCH
            if down.any():
                d = q[f + 1, down, :2] - q[f, down, :2] - belt[:2] * 900.0
                slide.append(max(0.0, float((d @ U.T).min(0).max())))  # distance from zero to the patch's displacements: 0 when it turns in place
    gap = 0.0
    for m in M.values():
        a, b = (Matrix(m[k][:3, :3]).to_quaternion() for k in (0, -1))
        d = math.degrees(a.rotation_difference(b).angle)
        gap = max(gap, min(d, 360 - d))
    return {"slide_mm_p95": float(np.percentile(slide, 95)), "slide_mm_max": max(slide), "sink_mm": -sink, "float_mm": high, "loop_gap_deg": gap}


if __name__ == "__main__":
    ap = X.parser(__doc__)
    ap.add_argument("--armature", help="your character's armature (default: the only one)")
    ap.add_argument("--clip", help="recording of the motion atlas: atlas.py find <words> --kind clip")
    ap.add_argument("--bvh", help="any BVH file")
    ap.add_argument("--source", help="an animated armature in this scene (imported mocap)")
    ap.add_argument("--first", type=int, help="first frame of the recording (atlas and BVH count from 0)")
    ap.add_argument("--last", type=int, help="last frame of the recording")
    ap.add_argument("--loop", action="store_true", help="cut the stretch that closes best and close its seam")
    ap.add_argument("--cycles", type=int, default=1, help="with --loop: at least so many times 0.35 s long")
    ap.add_argument("--travel", choices=("keep", "belt", "root"), help="keep: the hips travel (default); belt: in place, constant speed taken out (default with --loop); root: travel on the root bone")
    ap.add_argument("--name", help="action name")
    ap.add_argument("--fps", type=int, help="set the scene frame rate (default: keep it)")
    ap.add_argument("--rate", type=float, default=1.0, help="play the recording so many times faster")
    ap.add_argument("--mirror", action="store_true", help="swap left and right")
    ap.add_argument("--feet", choices=("lock", "free"), default="lock", help="lock: planted feet stand still (default); free: as recorded")
    ap.add_argument("--face", choices=("start", "keep"), default="start", help="start: the clip begins facing forward (default); keep: as recorded")
    ap.add_argument("--curl", type=float, default=15.0, help="relaxed bend of every finger joint, degrees")
    ap.add_argument("--roles", help="JSON file {\"thigh.L\": \"bone\", ...} for bones of your rig the name search misses")
    ap.add_argument("--source-roles", help="the same for the recording")
    ap.add_argument("--leg-m", type=float, help="hip height in metres (default: measured)")
    ap.add_argument("--stand", type=int, help="a frame in which the recorded person stands straight: for foreign BVH files whose zero pose is bent or twisted")
    ap.add_argument("--keep-source", action="store_true", help="leave the recording's armature in the scene")
    ap.add_argument("--save", help="save .blend to this path after the run")
    X.cli(run, ap)
