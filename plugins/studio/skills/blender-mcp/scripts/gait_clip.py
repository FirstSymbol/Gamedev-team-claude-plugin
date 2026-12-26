"""Write a looping human walk or run at a given speed onto a humanoid armature: measured joint curves, feet planted by two-bone IK.

The curves come from published motion capture (_gait_data.py), scaled by the leg length of this rig. The clip is one action with a key on
every frame; the last key repeats the first. After writing, the evaluated rig is read back and the feet are measured.

blender -b hero.blend -P gait_clip.py -- --armature Rig --gait walk --speed 1.3 --save hero_walk.blend
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as X  # noqa: E402
import _clip_rig as C  # noqa: E402
from _gait import G, HumanGait, mv  # noqa: E402

RANGE = {"walk": (0.18, 0.72), "run": (0.60, 1.80)}  # speed / sqrt(g * leg length) the curves hold for
FINGER_CURL = {"walk": 18.0, "run": 35.0}  # degrees per finger joint
TOUCH = 6.0  # mm above the ground that still count as touching
LIMIT = {"slide_mm": 1.0, "sink_mm": 5.0, "float_mm": 10.0, "loop_deg": 0.1}  # slide per frame, sink, height of a planted foot; for a 0.9 m leg


class Rig(C.Rig):
    """The rig with left and right settled by where the thighs sit, whatever the bones are called."""

    def _axes(self):
        r = self.roles
        up0 = self.head(r["pelvis"]) - np.mean([self.head(r[f"foot.{s}"]) for s in C.SIDES], 0)
        ax = np.abs(up0) < np.abs(up0).max()  # the two level axes
        d = [((self.head(r[f"toe.{s}"]) if f"toe.{s}" in r else self.tail(r[f"foot.{s}"])) - self.head(r[f"foot.{s}"])) * ax for s in C.SIDES]
        if min(np.linalg.norm(v) for v in d) < 0.02 * np.abs(up0).max():
            raise ValueError("the foot bones do not point forward, so the facing is unknown: name the toe bones as toe.L and toe.R in --roles")
        named = {k: v for k, v in r.items() if k.endswith((".L", ".R"))}
        super()._axes()
        self.notes = [n for n in self.notes if not n.startswith("bones named L")]
        if (self.head(r["thigh.L"]) - self.head(r["thigh.R"])) @ self.A[:, 0] < 0:
            for k in list(r):
                if k.endswith(".L"):
                    q = k[:-1] + "R"
                    r[k], r[q] = r.get(q), r[k]
            self.ik = {{"L": "R", "R": "L"}[s]: v for s, v in self.ik.items()}
        if r["thigh.L"] != named["thigh.L"]:
            self.notes.append("bones named L sit on the character's right side: sides are taken from the geometry")

    def _legs(self, ground, leg_m):
        super()._legs(ground, leg_m)
        if not any(self.pitch0) or not self.from_mesh:
            return
        high, balls = [], []  # a sole that is not level at rest is turned flat about the ankle: ankle height and toe joint follow
        for i, s in enumerate(C.SIDES):
            a, toe = self.J["ankle"][i], self.role(f"toe.{s}")
            tip = self.b(self.head(toe)) if toe else self.b(self.tail(self.roles[f"foot.{s}"]))
            h = (tip - a)[:2] / np.linalg.norm((tip - a)[:2])
            c, d = math.cos(math.radians(-self.pitch0[i])), math.sin(math.radians(-self.pitch0[i]))
            flat = [np.stack([(q[:, :2] - a[:2]) @ h, q[:, 2] - a[2]], 1) @ [[c, d], [-d, c]] for q in (self.b(self._foot_points(s)[0]), tip[None])]
            high.append(-flat[0][:, 1].min())
            balls.append(flat[1][0] + [0.0, high[-1]])
        self.geo["ankle_h"] = float(np.mean(high))
        if self.has_toe:
            self.geo["ball"] = np.mean(balls, 0)


def between(A, B, f):
    """Rotations [n, 3, 3] at share f of the way from A to B."""
    return np.array([np.array(Matrix(a).to_quaternion().slerp(Matrix(b).to_quaternion(), f).to_matrix()) for a, b in zip(A, B)])


def fill(rig, w, pose, travel, gait):
    """Hand every segment of the sampled gait to the bone that plays it."""
    r, J = rig.roles, rig.J
    pel, chest, head = pose["pelvis"], pose["chest"], pose["head"]
    w.seg(r["pelvis"], pel)
    w.place(r["pelvis"], pose["pelvis_pos"] + travel + mv(pel, J["pelvis"] - J["mid"]))
    spine = r.get("spine", [])
    for i, b in enumerate(spine):
        w.seg(b, between(pel, chest, (i + 1) / len(spine)))
    top = chest if spine else pel
    necks = r.get("neck", [])
    for i, b in enumerate(necks):
        w.seg(b, between(top, head, (i + 1) / (len(necks) + 1)))
    if "head" in r:
        w.seg(r["head"], head)
    rel = {}
    for i, s in enumerate(C.SIDES):
        if f"clav.{s}" in r:
            w.seg(r[f"clav.{s}"], top @ pose["clav"][i])
        parts = ["uarm", "farm", "hand"] if f"uarm.{s}" in rig.F else []
        parts += ["foot", "toe"] if s in rig.ik else ["thigh", "shank", "foot", "toe"]
        for p in parts:
            k = f"{p}.{s}"
            if k in r:
                w.seg(r[k], pose[p][i], rig.F[k])
                rel[r[k]] = pose[p][i] @ rig.F[k].T
        if s in rig.ik:
            foot, pole = rig.ik[s]
            w.place(foot, pose["ankle"][i] + travel)
            if pole:
                hip = pose["pelvis_pos"] + mv(pel, J["hip"][i] - J["mid"])
                knee = hip - pose["thigh"][i][:, :, 2] * rig.geo["l1"][i]
                out = np.cross([0.0, 0.0, -1.0], pose["thigh"][i][:, :, 0])
                w.place(pole, knee + out * np.linalg.norm(rig.b(rig.head(pole)) - J["knee"][i]) + travel)
    curl = math.radians(FINGER_CURL[gait])
    for name, axis, share in sorted(rig.fingers(), key=lambda f: len(rig.B[f[0]].parent_recursive)):
        up = next((p.name for p in rig.B[name].parent_recursive if p.name in rel), None)
        if up:
            rel[name] = rel[up] @ np.array(Matrix.Rotation(curl * share, 3, axis.tolist()))
            w.seg(name, rel[name])


def foot_skin(rig, s):
    """Foot vertices of one side: (rest points [n, 4] in armature space, {bone: weights [n]}); (None, {}) when nothing is skinned to the foot."""
    own = {b for k in (f"foot.{s}", f"toe.{s}") if k in rig.roles for b in [rig.roles[k]] + [c.name for c in rig.B[rig.roles[k]].children_recursive]}
    pts, rows = [], []
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH" or not any(m.type == "ARMATURE" and m.object == rig.arm for m in ob.modifiers):
            continue
        name = {g.index: g.name for g in ob.vertex_groups if g.name in rig.B and rig.B[g.name].use_deform}
        M = rig.arm.matrix_world.inverted() @ ob.matrix_world
        for v in ob.data.vertices:
            w = {name[g.group]: g.weight for g in v.groups if g.group in name and g.weight > 0}
            if w and sum(x for b, x in w.items() if b in own) > 0.5 * sum(w.values()):
                pts.append([*(M @ v.co), 1.0])
                rows.append(w)
    W = {b: np.array([w.get(b, 0.0) / sum(w.values()) for w in rows]) for b in {b for w in rows for b in w}}
    return (np.array(pts), W) if pts else (None, W)


def measure(rig, pose, frames, belt):
    """Read the evaluated rig: slide of the stillest touching point while planted, sink, float, loop gap. mm are for a 0.9 m leg."""
    r = rig.roles
    skins = [foot_skin(rig, s) for s in C.SIDES]
    if any(P is None for P, _ in skins):
        return None
    names = {b for k in r for b in (r[k] if isinstance(r[k], list) else [r[k]])} | {b for _, W in skins for b in W}
    M = C.read_pose(rig.arm, frames, names)
    slide, sink, high = [], 0.0, 0.0
    for i, (P, W) in enumerate(skins):
        Q = sum(w[None, :, None] * (P @ np.linalg.inv(rig.rest[b]).T @ M[b].transpose(0, 2, 1))[:, :, :3] for b, w in W.items())
        Q = rig.b(Q) * 900.0
        on = pose["contact"][i]
        low = Q[:, :, 2].min(1)
        sink = min(sink, float(low.min()))
        high = max(high, float(low[on].max()))
        for f in np.flatnonzero(on[:-1] & on[1:]):
            down = np.maximum(Q[f, :, 2], Q[f + 1, :, 2]) < TOUCH
            if down.any():  # a rolling foot is planted as long as one touching point stands still
                d = Q[f + 1, down, :2] - Q[f, down, :2] - [0.0, belt * 900.0]
                slide.append(float(np.hypot(d[:, 0], d[:, 1]).min()))
    if not slide:
        raise RuntimeError("the written feet never stay on the ground: check --show-roles and the rest pose of the feet")
    gap = 0.0
    for m in M.values():
        a, b = (Matrix(m[k][:3, :3]).to_quaternion() for k in (0, -1))
        d = math.degrees(a.rotation_difference(b).angle)
        gap = max(gap, min(d, 360 - d))
    return {"slide_mm_p95": float(np.percentile(slide, 95)), "slide_mm_max": max(slide), "sink_mm": -sink, "float_mm": high, "loop_gap_deg": gap}


def run(armature=None, gait="walk", speed=None, name=None, fps=None, root_motion=False, leg_m=None, roles=None, show_roles=False, save=None):
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    if armature:
        arm = bpy.data.objects.get(armature)
        if arm is None or arm.type != "ARMATURE":
            raise ValueError(f"no armature '{armature}'; the scene has {[o.name for o in arms]}")
    elif len(arms) == 1:
        arm = arms[0]
    else:
        raise ValueError(f"pass --armature, the scene has {[o.name for o in arms]}")
    if isinstance(roles, str):
        with open(roles, encoding="utf-8") as f:
            roles = json.load(f)
    if show_roles:
        found, rigify = C.find_roles(arm, roles)
        return {"ok": True, "armature": arm.name, "rigify": rigify, "roles": found}
    if speed is None:
        raise ValueError("pass --speed in m/s")
    X.object_mode()
    bpy.context.view_layer.update()  # matrix_world may be stale after a scripted move
    rig = Rig(arm, roles, leg_m=leg_m)
    r = rig.roles
    if rig.rigify:
        raise ValueError("Rigify control rig: not supported, run on a plain deform skeleton (the exported one) instead")
    for s, (foot, _) in rig.ik.items():
        if foot != r[f"foot.{s}"]:
            raise ValueError(f"the leg IK target '{foot}' is not the foot bone '{r[f'foot.{s}']}': mute the leg IK or name the target as foot.{s} in --roles")
    if root_motion and r.get("root") in (None, r["pelvis"]):
        raise ValueError("root motion needs a root bone above the hips: add one or write the clip in place")

    sc = bpy.context.scene
    if fps:
        sc.render.fps, sc.render.fps_base = int(fps), 1.0
    rate = sc.render.fps / sc.render.fps_base
    sec = math.sqrt(rig.leg_m / G)
    vhat = speed / (rig.leg_m / sec)
    lo, hi = RANGE[gait]
    if not lo <= vhat <= hi:
        a, b = (v * rig.leg_m / sec for v in (lo, hi))
        raise ValueError(f"{gait} at {speed} m/s is outside the data for a {rig.leg_m:.2f} m leg: use {a:.2f} to {b:.2f} m/s or the other gait")
    n = max(2 * round(HumanGait(rig.geo, gait, vhat).cycle * sec * rate / 2), 8)  # whole frames, both strikes on a frame
    g = HumanGait(rig.geo, gait, vhat, cycle=n / rate / sec)
    p = np.arange(n + 1) / n
    pose = g.sample(p)
    pose["contact"] = np.stack([g.leg_phase(np.arange(n + 1) % n / n, s) <= g.beta[s] + 1e-9 for s in (0, 1)])
    travel = np.zeros((n + 1, 3))
    if root_motion:
        travel[:, 1] = -g.stride * p

    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix()
    w = C.Writer(rig)
    fill(rig, w, pose, travel, gait)
    if root_motion:
        w.place(r["root"], rig.b(rig.head(r["root"])) + travel)
    name = name or f"{gait.capitalize()}_{speed:g}"
    act, slot, cb = C.channelbag(arm, name)
    C.key_bones(arm, cb, w.bake(n + 1, False), 1)
    C.assign(arm, act, slot)
    act.use_frame_range, act.frame_start, act.frame_end, act.use_cyclic = True, 1, n + 1, not root_motion
    for i, s in enumerate(C.SIDES):
        k = int(round(g.strike[i] * n))
        act.pose_markers.new(f"{s}FootDown").frame = 1 + k
    m = measure(rig, pose, np.arange(n + 1) + 1, 0.0 if root_motion else g.stride / n)
    th, sh = (np.array([np.degrees(np.arctan2(q[:, 1, 2], q[:, 2, 2])) for q in pose[k]]) for k in ("thigh", "shank"))
    knee = sh - th
    z = pose["pelvis_pos"][:, 2]
    bad = [f"{k} {m[j]:.2f} > {LIMIT[k]}" for k, j in (("slide_mm", "slide_mm_p95"), ("sink_mm", "sink_mm"), ("float_mm", "float_mm"), ("loop_deg", "loop_gap_deg")) if m and m[j] > LIMIT[k]]
    if m is None:
        rig.notes.append("no mesh is skinned to the feet: slide and sink were not measured")
    return {"ok": not bad, "problems": bad, "action": act.name, "armature": arm.name, "gait": gait, "frames": [1, n + 1], "fps": rate, "speed_mps": speed, "ground_speed": round(speed * rig.world / rig.leg_m, 4),
            "leg_m": round(rig.leg_m, 4), "cycle_s": round(n / rate, 4), "cadence_spm": round(120 * rate / n, 1), "stride_m": round(speed * n / rate, 4),
            "stance_share": round(float(g.beta[0]), 3), "hip_travel_mm": round(float(np.ptp(z)) * rig.leg_m * 1000, 1), "root_motion": root_motion,
            "knee_deg": [round(float(knee.min()), 1), round(float(knee.max()), 1)],
            "feet": {k: round(v, 3) for k, v in m.items()} if m else None, "notes": rig.notes}


if __name__ == "__main__":
    ap = X.parser(__doc__)
    ap.add_argument("--armature", help="armature object (default: the only one)")
    ap.add_argument("--gait", choices=("walk", "run"), default="walk")
    ap.add_argument("--speed", type=float, help="ground speed in m/s")
    ap.add_argument("--name", help="action name (default: Walk_<speed> or Run_<speed>)")
    ap.add_argument("--fps", type=int, help="set the scene frame rate (default: keep it)")
    ap.add_argument("--root-motion", action="store_true", help="move the root bone forward instead of writing the clip in place")
    ap.add_argument("--leg-m", type=float, help="hip height in metres that sets the timing (default: measured)")
    ap.add_argument("--roles", help="JSON file {\"thigh.L\": \"bone name\", ...} for bones the name search misses")
    ap.add_argument("--show-roles", action="store_true", help="print the bones that were found and stop")
    ap.add_argument("--save", help="save .blend to this path after the run")
    X.cli(run, ap)
