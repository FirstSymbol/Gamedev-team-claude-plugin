"""Sample an action on a rig and grade it with metrics.py (runs in Blender; does not import the tool under test).

The joint map and the facing of every rig come from rigs.json (written by hand), the ground and the leg length from the rest pose, the soles from the
deformed mesh. Library use: load(rig, assets) -> armature, tracks(arm, spec, action, ...) -> dict for metrics.py.
CLI: blender -b --factory-startup -P grade_clip.py -- --rig oga_person --action Walk --kind walk [--assets DIR ...] [--speed 1.3] [--blend other.blend]
"""
import argparse
import json
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import metrics as M  # noqa: E402

SIDES = ("L", "R")


def specs():
    with open(os.path.join(HERE, "rigs.json"), encoding="utf-8") as f:
        return json.load(f)


def asset_dirs(given=None):
    """--assets, else $STUDIO_RIG_ASSETS (several folders split by the path separator), else tests/rig_bench/assets of this checkout."""
    env = os.environ.get("STUDIO_RIG_ASSETS")
    return list(given or (env.split(os.pathsep) if env else [])) or [os.path.normpath(os.path.join(HERE, "..", "rig_bench", "assets"))]


def find(spec, dirs):
    return next((p for p in (os.path.join(d, spec["file"]) for d in dirs) if os.path.isfile(p)), None)


def load(spec, dirs):
    """Open the rig file; None when the asset is not there."""
    p = find(spec, dirs)
    if not p:
        return None
    try:
        bpy.ops.wm.open_mainfile(filepath=p)
    except RuntimeError as e:  # one file carries a broken shape key pointer and still loads
        print("note:", str(e).strip().splitlines()[0][:120])
    arm = bpy.data.objects.get(spec["armature"])
    if arm is None:
        raise RuntimeError(f"{spec['armature']} is not in {os.path.basename(p)}")
    return arm


def meshes(arm):
    return [o for o in bpy.context.scene.objects if o.type == "MESH" and any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)]


def clear_pose(arm):
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()


def soles(arm, spec):
    """[(object, vertex indices)] per side: the lowest layer of the vertices that follow the foot and toe bones, chosen in the rest pose."""
    W = np.array(arm.matrix_world)
    out = []
    for s in SIDES:
        names = {spec["bones"][k] for k in (f"foot.{s}", f"toe.{s}") if k in spec["bones"]}
        ankle = (W @ np.r_[np.array(arm.data.bones[spec["bones"][f"ankle.{s}"] if f"ankle.{s}" in spec["bones"] else spec["bones"][f"foot.{s}"]].head_local), 1])[2]
        part = []
        for ob in meshes(arm):
            g = {x.index for x in ob.vertex_groups if x.name in names}
            if not g:
                continue
            ix = [v.index for v in ob.data.vertices if sum(q.weight for q in v.groups if q.group in g) > 0.5 * max(sum(q.weight for q in v.groups), 1e-9)]
            if ix:
                co = np.array([ob.matrix_world @ ob.data.vertices[i].co for i in ix])
                part.append((ob, np.array(ix), co))
        if not part:
            return None
        lo = min(p[2][:, 2].min() for p in part)
        out.append([(ob, ix[co[:, 2] < lo + 0.35 * abs(ankle - lo)]) for ob, ix, co in part])
    return out


def rest(arm, spec):
    """Leg length, ground height and canonical axes from the rest pose (world space)."""
    W = np.array(arm.matrix_world)
    h = lambda n: (W @ np.r_[np.array(arm.data.bones[n].head_local), 1])[:3]  # noqa: E731
    t = lambda n: (W @ np.r_[np.array(arm.data.bones[n].tail_local), 1])[:3]  # noqa: E731
    b = spec["bones"]
    fr = np.array(spec["front"], float)
    A = np.stack([np.cross([0, 0, 1.0], fr), -fr, [0, 0, 1.0]], 0)
    l_ = [np.linalg.norm(h(b[f"shank.{s}"]) - h(b[f"thigh.{s}"])) + np.linalg.norm(h(b[f"foot.{s}"]) - h(b[f"shank.{s}"])) for s in SIDES]
    sl = soles(arm, spec)
    if sl:
        g = min(float(np.array([ob.matrix_world @ ob.data.vertices[int(i)].co for i in ix])[:, 2].min()) for side in sl for ob, ix in side if len(ix))
    else:
        g = min(h(b[f"foot.{s}"])[2] for s in SIDES)
    leg = float(np.mean(l_)) + float(np.mean([h(b[f"foot.{s}"])[2] for s in SIDES])) - g
    mid = (h(b["thigh.L"]) + h(b["thigh.R"])) / 2
    head = []
    for s in SIDES:
        a, e = h(b[f"foot.{s}"]), h(b[f"toe.{s}"]) if f"toe.{s}" in b else t(b[f"foot.{s}"])
        v = A @ (e - a)
        v[2] = 0
        head.append(v / np.linalg.norm(v))
    return {"leg": leg, "ground": g, "A": A, "mid": mid, "soles": sl, "heading": head}


def tracks(arm, spec, action=None, frames=None, speed=None, loop=True, leg_m=None, ground=None, travel=False, deform=True):
    """Everything metrics.py needs. frames = (first, last) with the last one repeating the first in a loop; speed in m/s of an in-place clip."""
    sc = bpy.context.scene
    act = bpy.data.actions[action] if isinstance(action, str) else action
    if act is not None:
        ad = arm.animation_data or arm.animation_data_create()
        for tr in ad.nla_tracks:
            tr.mute = True
        clear_pose(arm)
        ad.action = act
        if act.slots:
            ad.action_slot = next((s for s in act.slots if s.target_id_type == "OBJECT"), act.slots[0])
    a, b = frames or tuple(act.frame_range)
    n = max(int(round(b - a)), 2) + 1
    F = np.linspace(a, b, n)
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    R = rest(arm, spec)
    arm.data.pose_position = "POSE"
    if ground is not None:
        R["ground"] = ground
    A, L = R["A"], R["leg"]
    B = spec["bones"]
    names = {k: v for k, v in B.items() if v in arm.pose.bones}
    rest_w = {k: (np.array(arm.matrix_world) @ np.array(arm.data.bones[v].matrix_local))[:3, :3] for k, v in names.items()}
    rest_w = {k: m / np.linalg.norm(m, axis=0) for k, m in rest_w.items()}
    P = {k: np.zeros((n, 3)) for k in names}
    Q = {k: np.zeros((n, 3, 3)) for k in names}
    loc = {k: np.zeros((n, 4)) for k in names}
    S = [[], []]
    org = np.array([R["mid"][0], R["mid"][1], R["ground"]])
    for i, f in enumerate(F):
        sc.frame_set(int(np.floor(f)), subframe=float(f - np.floor(f)))
        dg = bpy.context.evaluated_depsgraph_get()
        ev = arm.evaluated_get(dg)
        W = np.array(ev.matrix_world)
        for k, bn in names.items():
            pb = ev.pose.bones[bn]
            m = W @ np.array(pb.matrix)
            P[k][i] = A @ (m[:3, 3] - org) / L
            r = m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0)
            Q[k][i] = A @ r @ rest_w[k].T @ A.T
            p = pb.parent
            rel = (p.matrix.inverted() @ pb.matrix) if p else pb.matrix
            loc[k][i] = rel.to_quaternion()[:]
        if R["soles"] and deform:
            for j, side in enumerate(R["soles"]):
                pts = []
                for ob, ix in side:
                    if not len(ix):
                        continue
                    eo = ob.evaluated_get(dg)
                    me = eo.to_mesh()
                    if len(me.vertices) != len(ob.data.vertices):
                        raise RuntimeError(f"{ob.name}: modifiers change the vertex count, sole vertices cannot be followed")
                    co = np.zeros(len(me.vertices) * 3, np.float32)
                    me.vertices.foreach_get("co", co)
                    eo.to_mesh_clear()
                    mw = np.array(eo.matrix_world)
                    pts.append(co.reshape(-1, 3)[ix] @ mw[:3, :3].T + mw[:3, 3])
                S[j].append((np.concatenate(pts) - org) @ A.T / L)
    for k, q in loc.items():
        sg = np.cumprod(np.r_[1, np.where((q[1:] * q[:-1]).sum(1) < 0, -1, 1)])
        loc[k] = q * sg[:, None]
    c = {"fps": sc.render.fps / sc.render.fps_base, "n": n, "loop": loop, "leg_m": leg_m or (L if 0.3 < L < 3 else 0.9), "leg_world": L, "rot": loc, "loc": {}, "frames": F}
    for k in ("hip:thigh", "knee:shank", "ankle:foot", "shoulder:uarm", "elbow:farm", "wrist:hand"):
        a_, b_ = k.split(":")
        c[a_] = np.array([P[f"{b_}.{s}"] for s in SIDES]) if f"{b_}.L" in P else None
    c["foot"] = np.array([np.einsum("nij,j->ni", Q[f"foot.{s}"], R["heading"][j]) for j, s in enumerate(SIDES)])
    c["sole"] = [np.array(x) for x in S] if S[0] else [P[f"foot.{s}"][:, None] - [0, 0, P[f"foot.{s}"][:, 2].min()] for s in SIDES]
    for k in ("pelvis", "chest", "head"):
        c[k] = Q.get(k)
    v = c["leg_m"] / 1.0
    c["belt"] = None if speed is None and not travel else (0.0 if travel else speed / v)
    if travel:
        h = (c["hip"][0] + c["hip"][1]) / 2
        c["travel"] = float(-(h[-1, 1] - h[0, 1]) / ((n - 1) / c["fps"]))
    return c


def show(name, r):
    print("@@GRADE@@" + json.dumps({"clip": name, **r}, separators=(",", ":"), default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)), flush=True)
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rig", required=True)
    ap.add_argument("--action", nargs="+", required=True)
    ap.add_argument("--kind", default="walk", choices=("walk", "run", "idle", "jump", "attack"))
    ap.add_argument("--assets", nargs="*")
    ap.add_argument("--speed", type=float)
    ap.add_argument("--norm")
    ap.add_argument("--travel", action="store_true")
    ap.add_argument("--blend", help="grade a saved file that holds this rig instead of the asset")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    spec = specs()[a.rig]
    if a.blend:
        bpy.ops.wm.open_mainfile(filepath=a.blend)
        arm = bpy.data.objects[spec["armature"]]
    else:
        arm = load(spec, asset_dirs(a.assets))
    if arm is None:
        print("SKIP asset not found:", spec["file"])
        return
    for act in a.action:
        c = tracks(arm, spec, act, speed=a.speed, loop=a.kind in ("walk", "run", "idle"), travel=a.travel)
        show(f"{a.rig}/{act}", {"walk": lambda: M.gait(c, "walk", a.norm), "run": lambda: M.gait(c, "run", a.norm), "idle": lambda: M.idle(c), "jump": lambda: M.jump(c),
                                "attack": lambda: M.attack(c, 1)}[a.kind]())


if __name__ == "__main__":
    main()
