"""Rig bench grader (blender -b). Grades a delivered rig.blend (+ game_skeleton.fbx) with documented weights.

Usage: blender -b --factory-startup --python-exit-code 1 --python grade_rig.py -- \
           --blend out/rig.blend [--fbx out/game_skeleton.fbx] --out score.json [--height 1.8265] [--rig RIG_Human]

score.json = {"total", "weights", "scores": {group: 0..1}, "components": {raw numbers + sub-scores}, "warnings": [...]}
total = sum(weight * score) over the six groups, 0 when there is no armature in the blend.

Groups and weights
  structure  0.15  armature named RIG_Human, DEF bones cover 22 anatomical roles (spine/neck/head, clavicles, arms,
                   hands, >=3 finger chains per hand, legs, feet, toes), Unity Humanoid 15 required bones, rig transform applied
  ux         0.25  rig-ux.md: visible controls have custom shapes (0.25) and a non-DEFAULT colour palette (0.20), DEF/MCH/ORG
                   hidden (0.15), enough named bone collections (0.10), rig UI panel script in the file (0.15), IK/FK property
                   on the four limbs (0.10), enough visible controls exist (0.05)
  zero_rest  0.10  every control at identity as saved (loc/rot/scale <= 1e-5) 0.5; evaluated mesh in pose position equals
                   REST position (max delta <= 1e-4 m full marks, 1e-2 m zero) 0.5
  skin       0.15  armature modifier present; no unweighted verts (0.4); <= 4 influences (0.2); normalised (0.2);
                   no weight on non-deform bones (0.2)
  deform     0.25  eight test poses driven through the CONTROLS (FK elbow 120, knee 130, shoulder raise 90, hand roll 90,
                   IK hand and IK foot moves, spine twist 40, head turn 70):
                   tracking 0.20 (mesh follows the DEF bone it should: median error near mid-bone, <= 1 cm full, >= 6 cm zero),
                   stretch 0.20 (edge-length ratio p99 <= 1.35 and max <= 2.0), volume 0.10 (elbow/knee local hull volume vs
                   rigid ideal >= 0.80), candy-wrapper 0.12 (min ring-area ratio along the forearm at hand roll 90, >= 0.75),
                   self-intersection 0.08 (vertices inside the own mesh, above rest baseline), IK/FK snap 0.15 (both directions,
                   arm+leg, <= 1 mm full, >= 21 mm zero), control access 0.15 (poses achievable through controls; DEF-bone
                   fallbacks count 0). stretch/volume/candy/self-intersection are multiplied by a tracking gate
                   clip(tracking / 0.5, 0, 1) so a mesh that does not move cannot score well.
  export     0.10  FBX exists 0.2; no control/helper bones 0.3; bone count 15..(DEF count + 2) 0.15; Humanoid 15 slots
                   mapped by name 0.2; skeleton height matches the character and armature scale 1 0.15
"""
import json
import math
import os
import re
import sys
import traceback

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rigbench_lib as L  # noqa: E402

WEIGHTS = {"structure": 0.15, "ux": 0.25, "zero_rest": 0.10, "skin": 0.15, "deform": 0.25, "export": 0.10}
H15 = [("hips", None), ("spine", None), ("head", None)] + [(s, sd) for sd in "LR" for s in ("thigh", "shin", "foot", "upper_arm", "forearm", "hand")]
ROLES22 = [("hips", None), ("spine", None), ("neck", None), ("head", None)] + \
    [(s, sd) for sd in "LR" for s in ("clavicle", "upper_arm", "forearm", "hand", "thigh", "shin", "foot", "toe")]
CTRL_ROLES = {
    "upper_arm_fk": r"^(upperarmfk|fkupperarm|armfk|fkarm)$", "forearm_fk": r"^(forearmfk|fkforearm|lowerarmfk|fklowerarm)$",
    "hand_fk": r"^(handfk|fkhand)$", "thigh_fk": r"^(thighfk|fkthigh|upperlegfk|fkupperleg)$",
    "shin_fk": r"^(shinfk|fkshin|calffk|fkcalf|lowerlegfk|fklowerleg)$", "foot_fk": r"^(footfk|fkfoot)$",
    "hand_ik": r"^(handik|ikhand|handikctrl)$", "foot_ik": r"^(footik|ikfoot|footikctrl)$",
    "chest": r"^(chest|spinefk\d*|upperchest)$", "torso": r"^(torso|body|cog|master)$", "head": r"^head$",
    "pole_arm": r"^(upperarmiktarget|armpole|ikarmpole|elbowpole|poleelbow|poleikarm|ikpolearm)$",
    "pole_leg": r"^(thighiktarget|legpole|ikpoleleg|kneepole|poleknee|poleikleg|ikleg?pole)$",
}
EXPECT_COLLECTIONS = 9


def clip(x, a=0.0, b=1.0):
    return max(a, min(b, float(x)))


def ramp(v, full, zero):
    """1 at v<=full, 0 at v>=zero (lower is better)."""
    if v <= full:
        return 1.0
    if v >= zero:
        return 0.0
    return 1.0 - (v - full) / (zero - full)


# ================================================================ structure
def deform_slots(names):
    found, fingers, spine_n = {}, {}, 0
    for n in names:
        slot, side = L.slot_of(n)
        if slot:
            found.setdefault((slot, side), n)
            if slot == "spine":
                spine_n += 1
        fc = L.finger_chain(n)
        if fc:
            fingers.setdefault(fc[0], set()).add(fc[1])
    return found, fingers, spine_n


def grade_structure(rig, comp, warn):
    deform = [b.name for b in rig.data.bones if L.kind(b) == "DEF"]
    found, fingers, spine_n = deform_slots(deform)
    roles = [r for r in ROLES22 if r in found]
    missing = [f"{s}.{sd}" if sd else s for s, sd in ROLES22 if (s, sd) not in found]
    fl = {sd: len(fingers.get(sd, ())) for sd in "LR"}
    h15 = [r for r in H15 if r in found]
    mw = rig.matrix_world
    applied = (mw.translation.length < 1e-4 and all(abs(a - 1) < 1e-4 for a in mw.to_scale()) and
               mw.to_quaternion().angle < 1e-4)
    comp["structure"] = {"deform_bones": len(deform), "roles_found": len(roles), "roles_total": len(ROLES22),
                         "roles_missing": missing, "finger_chains": fl, "humanoid15_blend": len(h15),
                         "spine_bones": spine_n, "rig_name": rig.name, "transform_applied": applied}
    if not applied:
        warn.append("rig object transform not applied (loc/rot/scale), grader assumes identity")
    s_roles = len(roles) / len(ROLES22)
    s_fing = clip(min(fl["L"], fl["R"]) / 3.0)
    s_h15 = len(h15) / 15.0
    s_name = 1.0 if rig.name == "RIG_Human" else 0.0
    s_spine = clip(spine_n / 2.0)
    return 0.40 * s_roles + 0.20 * s_fing + 0.20 * s_h15 + 0.10 * s_name + 0.05 * s_spine + 0.05 * (1.0 if applied else 0.0)


# ================================================================ ux
def bone_visible(rig, b):
    if b.hide:
        return False
    cols = list(b.collections)
    if not cols:
        return True
    return any(getattr(c, "is_visible_effectively", c.is_visible) for c in cols)


def grade_ux(rig, comp, warn):
    ctrl, other = [], []
    for pb in rig.pose.bones:
        (ctrl if L.kind(pb.bone) == "CTRL" else other).append(pb)
    vis = [pb for pb in ctrl if bone_visible(rig, pb.bone)]
    n_shape = sum(1 for pb in vis if pb.custom_shape is not None)
    n_col = sum(1 for pb in vis if pb.color.palette != "DEFAULT" or pb.bone.color.palette != "DEFAULT")
    other_hidden = [pb for pb in other if not bone_visible(rig, pb.bone)]
    cols = [c for c in rig.data.collections_all if not re.match(r"^(Bones|Bone Collection)(\.\d+)?$", c.name)]
    assigned = sum(1 for b in rig.data.bones if len(b.collections) > 0)
    has_ui = any(("rig_ui" in t.name.lower()) or t.name.lower().endswith("_ui.py") or ("bpy.types.Panel" in t.as_string() and "bpy.utils.register" in t.as_string())
                 for t in bpy.data.texts)
    ikfk = [pb for pb in rig.pose.bones if any(re.search(r"ik.?fk", k, re.I) for k in pb.keys())]
    n_vis = len(vis)
    s = {"widgets": n_shape / n_vis if n_vis else 0.0,
         "colour": n_col / n_vis if n_vis else 0.0,
         "hidden_helpers": len(other_hidden) / len(other) if other else 0.0,
         "collections": 0.7 * clip(len(cols) / EXPECT_COLLECTIONS) + 0.3 * (assigned / max(1, len(rig.data.bones))),
         "ui_script": 1.0 if has_ui else 0.0,
         "ikfk_props": clip(len(ikfk) / 4.0),
         "controls_present": clip(n_vis / 12.0)}
    comp["ux"] = {"ctrl_total": len(ctrl), "ctrl_visible": n_vis, "visible_with_widget": n_shape,
                  "visible_with_colour": n_col, "helpers_total": len(other), "helpers_hidden": len(other_hidden),
                  "named_collections": len(cols), "bones_in_collection": assigned, "ui_script": has_ui,
                  "ikfk_bones": len(ikfk), "sub": {k: round(v, 3) for k, v in s.items()}}
    w = {"widgets": 0.25, "colour": 0.20, "hidden_helpers": 0.15, "collections": 0.10, "ui_script": 0.15,
         "ikfk_props": 0.10, "controls_present": 0.05}
    return sum(w[k] * s[k] for k in w)


# ================================================================ pose engine
class Posing:
    def __init__(self, rig):
        self.rig = rig
        self.props0 = {(pb.name, k): pb[k] for pb in rig.pose.bones for k in pb.keys()
                       if isinstance(pb[k], (int, float)) and not k.startswith("_")}
        self.ikfk = [(pb, k) for pb in rig.pose.bones for k in pb.keys() if re.search(r"ik.?fk", k, re.I)]

    def reset(self):
        for pb in self.rig.pose.bones:
            pb.matrix_basis = Matrix()
        for (n, k), v in self.props0.items():
            self.rig.pose.bones[n][k] = v
        L.update()

    def mode(self, which):          # Rigify convention (rig-ux.md): IK_FK 0 = IK, 1 = FK
        for pb, k in self.ikfk:
            pb[k] = 1.0 if which == "FK" else 0.0
        L.update()

    def ctrl(self, role, side):
        rx = re.compile(CTRL_ROLES[role])
        for pb in self.rig.pose.bones:
            if L.kind(pb.bone) != "CTRL":
                continue
            base, sd, nums = L.norm(pb.name)
            if rx.match(base) and (side is None or sd == side) and not nums:
                return pb
        return None

    def deform_bone(self, slot, side):
        c = [pb for pb in self.rig.pose.bones if L.kind(pb.bone) == "DEF" and L.slot_of(pb.name) == (slot, side)]
        c.sort(key=lambda p: (len(L.norm(p.name)[2]), p.name))
        return c[0] if c else None

    def deform_bones(self, slot, side):
        return [pb for pb in self.rig.pose.bones if L.kind(pb.bone) == "DEF" and L.slot_of(pb.name) == (slot, side)]

    def rotate(self, pb, axis, deg, pivot=None):
        L.update()
        head = pivot if pivot is not None else pb.head.copy()
        R = Matrix.Rotation(math.radians(deg), 4, Vector(axis).normalized())
        pb.matrix = Matrix.Translation(head) @ R @ Matrix.Translation(-head) @ pb.matrix
        L.update()

    def translate(self, pb, d):
        L.update()
        pb.matrix = Matrix.Translation(Vector(d)) @ pb.matrix
        L.update()


def seg_assign(rig, V):
    """Nearest DEF segment per vertex in armature space: (bone names, idx (N,), t (N,), d (N,))."""
    bones = [b for b in rig.data.bones if L.kind(b) == "DEF" and (b.tail_local - b.head_local).length > 1e-4]
    H = np.array([b.head_local[:] for b in bones])
    T = np.array([b.tail_local[:] for b in bones])
    D = T - H
    ll = (D * D).sum(1)
    best_d = np.full(len(V), 1e9)
    best_i = np.zeros(len(V), dtype=int)
    best_t = np.zeros(len(V))
    for i in range(len(bones)):
        t = np.clip(((V - H[i]) @ D[i]) / ll[i], 0, 1)
        d = np.linalg.norm(V - (H[i] + t[:, None] * D[i]), axis=1)
        m = d < best_d
        best_d[m], best_i[m], best_t[m] = d[m], i, t[m]
    return [b.name for b in bones], best_i, best_t, best_d


def bone_T(rig, name):
    pb = rig.pose.bones[name]
    return np.array(pb.matrix @ pb.bone.matrix_local.inverted())


def apply4(M, P):
    return P @ M[:3, :3].T + M[:3, 3]


def rot_angle_deg(M):
    return math.degrees(Matrix(M).to_quaternion().angle)


def vertex_normals(co, tris):
    n = np.zeros_like(co)
    fn = np.cross(co[tris[:, 1]] - co[tris[:, 0]], co[tris[:, 2]] - co[tris[:, 0]])
    for k in range(3):
        np.add.at(n, tris[:, k], fn)
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.maximum(ln, 1e-12)


def inside_fraction(co, tris, polys):
    try:
        bvh = BVHTree.FromPolygons(co.tolist(), polys)
    except Exception:
        return 0.0
    nrm = vertex_normals(co, tris)
    cnt = 0
    for p, n in zip(co, nrm):
        o = Vector(p + n * 1e-3)
        d = Vector(n)
        loc, hn, idx, dist = bvh.ray_cast(o, d)
        if loc is not None and hn.dot(d) > 0:
            cnt += 1
    return cnt / len(co)


_SNAP_RX = re.compile(r"operator\('(pose\.rigify_(?:generic_snap|limb_ik2fk|leg_roll_ik2fk)_[0-9a-z]+)', text='(FK->IK|IK->FK) \((hand|foot)\.L\)'")


def rigify_snap_ops(rig):
    """Rigify's own snap buttons. The rig's generated `*_ui.py` text block registers operators
    `pose.rigify_generic_snap_<rig_id>` (FK->IK) and `pose.rigify_limb_ik2fk_<rig_id>` (IK->FK) and its panel calls them
    with per-limb properties (bone chains as JSON strings). We run the text block (it ends with register()), then parse
    the panel code for the exact idname + properties of the LEFT arm and leg buttons.
    Returns {limb: {"fk2ik": (idname, props), "ik2fk": (idname, props)}} or None (hand-built rig: caller falls back
    to the matrix-copy method)."""
    import ast
    txt = next((t for t in bpy.data.texts if "rigify_limb_ik2fk_" in t.as_string() and "bl_idname" in t.as_string()), None)
    if txt is None:
        return None
    src = txt.as_string()
    try:
        exec(compile(src, txt.name, "exec"), {"__name__": "rig_ui_exec"})
    except Exception:
        pass        # already registered by Blender's own auto-exec of the text module: the operators exist anyway
    ops, lines = {}, src.splitlines()
    for i, ln in enumerate(lines):
        m = _SNAP_RX.search(ln)
        if not m:
            continue
        props, j = {}, i + 1
        while j < len(lines):
            mm = re.match(r"\s*props\.(\w+) = (.+)$", lines[j])
            if not mm:
                break
            try:
                props[mm.group(1)] = ast.literal_eval(mm.group(2))
            except Exception:
                pass
            j += 1
        ops.setdefault("arm" if m.group(3) == "hand" else "leg", {})["fk2ik" if m.group(2).startswith("FK") else "ik2fk"] = \
            (m.group(1).split("pose.", 1)[1], props)
    return ops or None


def call_rigify_op(rig, op):
    idname, props = op
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    if bpy.context.object.mode != "POSE":
        bpy.ops.object.mode_set(mode="POSE")
    r = getattr(bpy.ops.pose, idname)(**props)
    L.update()
    return r


def grade_deform(rig, mesh, comp, warn):
    P = Posing(rig)
    P.reset()
    rig.data.pose_position = "POSE"
    if rig.animation_data:
        rig.animation_data.action = None
    iw = np.array(rig.matrix_world.inverted())
    P.reset()
    co0, E, Tr, polys = L.eval_arrays(mesh)
    V0 = apply4(iw, co0)
    names, near, tpar, dist = seg_assign(rig, V0)
    elen0 = np.linalg.norm(co0[E[:, 0]] - co0[E[:, 1]], axis=1)
    ok_e = elen0 > 1e-6
    inside0 = inside_fraction(co0, Tr, polys)

    def tracked_error(slot_sides, co, Ts):
        errs = []
        for slot, side in slot_sides:
            for pb in P.deform_bones(slot, side):
                if pb.name not in names or pb.name not in Ts:
                    continue
                bi = names.index(pb.name)
                m = (near == bi) & (tpar > 0.3) & (tpar < 0.7) & (dist < 0.07)
                if m.sum() == 0:
                    continue
                exp = apply4(Ts[pb.name], V0[m])
                act = apply4(iw, co[m])
                errs.append(np.linalg.norm(exp - act, axis=1))
        return float(np.median(np.concatenate(errs))) if errs else None

    def max_rot(slot_sides):
        a = 0.0
        for slot, side in slot_sides:
            for pb in P.deform_bones(slot, side):
                a = max(a, rot_angle_deg(Matrix((pb.matrix @ pb.bone.matrix_local.inverted()))))
        return a

    def bend_dir(pb, tgt):
        d = (pb.tail - pb.head).normalized()
        return d.cross(Vector(tgt)).normalized()

    res = {}

    def run_pose(name, fn):
        P.reset()
        info = {"achieved": False, "used_fallback": False}
        try:
            info.update(fn() or {})
        except Exception as e:
            info["error"] = f"{type(e).__name__}: {e}"
            res[name] = info
            return
        L.update()
        co, _, _, _ = L.eval_arrays(mesh)
        info["_co"] = co
        info["_T"] = {pb.name: bone_T(rig, pb.name) for sl, sd in info.get("tracked", []) for pb in P.deform_bones(sl, sd)}
        res[name] = info

    def fk_pose(role, side, slot, tgt_dir, deg, tracked):
        def f():
            P.mode("FK")
            pb = P.ctrl(role, side)
            fb = False
            if pb is None:
                pb, fb = P.deform_bone(slot, side), True
            if pb is None:
                return {"error": f"no control {role}.{side}"}
            P.rotate(pb, bend_dir(pb, tgt_dir), deg)
            ang = max_rot(tracked)
            return {"used_fallback": fb, "commanded_deg": deg, "def_rot_deg": round(ang, 1),
                    "achieved": (not fb) and ang >= 0.5 * deg, "tracked": tracked}
        return f

    def roll_pose():
        P.mode("FK")
        pb = P.ctrl("hand_fk", "L")
        fa = P.ctrl("forearm_fk", "L")
        fb = pb is None or fa is None
        if fb:
            return {"error": "no hand_fk/forearm_fk", "used_fallback": True}
        axis = (fa.tail - fa.head).normalized()
        P.rotate(pb, axis, 90, pivot=pb.head.copy())
        return {"commanded_deg": 90, "achieved": True, "tracked": []}

    def ik_pose(role, slot, d):
        def f():
            P.mode("IK")
            pb = P.ctrl(role, "L")
            tracked = [("forearm", "L")] if slot == "hand" else [("shin", "L")]
            if pb is None:
                return {"error": f"no control {role}.L", "used_fallback": True}
            before = P.deform_bone(slot, "L").head.copy()
            P.translate(pb, d)
            after = P.deform_bone(slot, "L").head.copy()
            moved = (after - before).length
            return {"commanded_m": round(Vector(d).length, 3), "moved_m": round(moved, 3),
                    "achieved": moved >= 0.6 * Vector(d).length, "tracked": tracked}
        return f

    def axis_pose(role, fallback_slot, axis, deg, tracked, min_frac=0.5):
        def f():
            P.mode("FK")
            pb = P.ctrl(role, None) or (P.ctrl("torso", None) if role == "chest" else None)
            fb = False
            if pb is None:
                pb, fb = P.deform_bone(fallback_slot, None), True
            if pb is None:
                return {"error": f"no control {role}", "used_fallback": True}
            P.rotate(pb, axis, deg)
            ang = max_rot(tracked)
            return {"used_fallback": fb, "commanded_deg": deg, "def_rot_deg": round(ang, 1),
                    "achieved": (not fb) and ang >= min_frac * deg, "tracked": tracked}
        return f

    run_pose("elbow", fk_pose("forearm_fk", "L", "forearm", (0, -1, 0), 120, [("forearm", "L")]))
    run_pose("knee", fk_pose("shin_fk", "L", "shin", (0, 1, 0), 130, [("shin", "L")]))
    run_pose("shoulder", fk_pose("upper_arm_fk", "L", "upper_arm", (0, 0, 1), 90, [("upper_arm", "L")]))
    run_pose("roll", roll_pose)
    run_pose("ik_hand", ik_pose("hand_ik", "hand", (0, -0.2, 0.2)))
    run_pose("ik_foot", ik_pose("foot_ik", "foot", (0, -0.2, 0.2)))
    run_pose("spine_twist", axis_pose("chest", "spine", (0, 0, 1), 40, [("spine", None)], 0.4))
    run_pose("head_turn", axis_pose("head", "head", (0, 0, 1), 70, [("head", None)], 0.6))

    def sc_stretch(r):
        p99 = float(np.percentile(r, 99))
        mx = float(r.max())
        return 0.6 * ramp(p99, 1.35, 2.35) + 0.4 * ramp(mx, 2.0, 6.0), p99, mx

    pose_rows, track_s, stretch_s, inside_s, acc = {}, [], [], [], []
    for name, info in res.items():
        row = {k: v for k, v in info.items() if not k.startswith("_")}
        acc.append(1.0 if info.get("achieved") else 0.0)
        co = info.get("_co")
        if co is not None:
            el = np.linalg.norm(co[E[:, 0]] - co[E[:, 1]], axis=1)
            r = el[ok_e] / elen0[ok_e]
            r = np.maximum(r, 1.0 / np.maximum(r, 1e-6))
            s, p99, mx = sc_stretch(r)
            row.update({"edge_p99": round(p99, 3), "edge_max": round(mx, 3)})
            if info.get("tracked"):
                te = tracked_error(info["tracked"], co, info.get("_T", {}))
                row["track_err_m"] = None if te is None else round(te, 4)
                if te is not None:
                    track_s.append(ramp(te, 0.01, 0.06))
            if info.get("achieved"):
                stretch_s.append(s)
                row["stretch_score"] = round(s, 3)
            else:
                stretch_s.append(0.0)
            if name in ("elbow", "knee", "shoulder", "ik_hand", "ik_foot"):
                ins = inside_fraction(co, Tr, polys)
                row["inside_frac"] = round(ins, 4)
                inside_s.append(ramp(max(0.0, ins - inside0), 0.0, 0.03) if info.get("achieved") else 0.0)
        pose_rows[name] = row
    tracking = float(np.mean(track_s)) if track_s else 0.0
    gate = clip(tracking / 0.5)

    # ---- volume: local hull at elbow / knee vs rigid ideal
    vol_s = []
    for name, slot in (("elbow", "forearm"), ("knee", "shin")):
        info = res.get(name, {})
        if info.get("_co") is None or not info.get("achieved"):
            vol_s.append(0.0)
            continue
        jb = P.deform_bone(slot, "L")
        jt = np.array(jb.bone.head_local[:])
        m = np.linalg.norm(V0 - jt, axis=1) <= 0.10
        if m.sum() < 8:
            vol_s.append(0.0)
            continue
        P.reset()
        # ideal: rigid transform of each vertex by its nearest DEF bone, in the posed state of that pose
        P.mode("FK")
        run_again = fk_pose("forearm_fk", "L", "forearm", (0, -1, 0), 120, [("forearm", "L")]) if name == "elbow" else \
            fk_pose("shin_fk", "L", "shin", (0, 1, 0), 130, [("shin", "L")])
        run_again()
        ideal = np.empty((int(m.sum()), 3))
        for j, vi in enumerate(np.nonzero(m)[0]):
            ideal[j] = apply4(bone_T(rig, names[near[vi]]), V0[vi:vi + 1])[0]
        actual = apply4(iw, info["_co"][m])
        vi_ = L.hull_volume(ideal)
        va = L.hull_volume(actual)
        ratio = va / vi_ if vi_ > 1e-9 else 0.0
        pose_rows[name]["hull_vol_ratio"] = round(ratio, 3)
        vol_s.append(clip((ratio - 0.55) / 0.25) * (1.0 if ratio <= 1.25 else clip(1 - (ratio - 1.25) / 0.5)))
    P.reset()

    # ---- candy wrapper: forearm ring area at hand roll 90
    candy, ring_rows = 0.0, []
    info = res.get("roll", {})
    fa, wr = P.deform_bone("forearm", "L"), P.deform_bone("hand", "L")
    if info.get("_co") is not None and fa is not None and wr is not None:
        e, w = np.array(fa.bone.head_local[:]), np.array(wr.bone.head_local[:])
        ax = (w - e) / np.linalg.norm(w - e)
        u = np.cross(ax, [0, 1, 0]) if abs(ax[1]) < 0.9 else np.cross(ax, [1, 0, 0])
        u /= np.linalg.norm(u)
        v = np.cross(ax, u)
        t_all = (V0 - e) @ ax / np.linalg.norm(w - e)
        rad = np.linalg.norm((V0 - e) - np.outer((V0 - e) @ ax, ax), axis=1)
        actual = apply4(iw, info["_co"])
        ratios = []
        for tc in (0.5, 0.65, 0.8, 0.9):
            m = (abs(t_all - tc) < 0.08) & (rad < 0.11)
            if m.sum() < 6:
                continue
            a0 = L.poly_area(L.hull2d(np.stack([(V0[m] - e) @ u, (V0[m] - e) @ v], 1)))
            a1 = L.poly_area(L.hull2d(np.stack([(actual[m] - e) @ u, (actual[m] - e) @ v], 1)))
            if a0 > 1e-9:
                ratios.append(a1 / a0)
                ring_rows.append({"t": tc, "ratio": round(a1 / a0, 3)})
        if ratios:
            candy = clip((min(ratios) - 0.25) / 0.5)
            pose_rows["roll"]["min_ring_ratio"] = round(min(ratios), 3)
            pose_rows["roll"]["rings"] = ring_rows

    # ---- IK/FK snap (copy world matrices parent-first, generic: no rig-specific operators)
    # Rigify rigs: call Rigify's OWN snap operators (parsed from the rig's *_ui.py); hand-built rigs: matrix-copy fallback.
    snap_err, snap_rows = None, []
    P.reset()
    try:
        rigify_ops = rigify_snap_ops(rig)
    except Exception:
        rigify_ops = None
    if P.ikfk:
        errs = []
        chains = {"arm": (("upper_arm", "forearm", "hand"), ("upper_arm_fk", "forearm_fk", "hand_fk"), "hand_ik", "pole_arm",
                          (0, -0.2, 0.15)),
                  "leg": (("thigh", "shin", "foot"), ("thigh_fk", "shin_fk", "foot_fk"), "foot_ik", "pole_leg", (0, -0.2, 0.15))}
        for limb, (slots, fks, ikrole, polerole, d) in chains.items():
            try:
                dbs = [P.deform_bone(s, "L") for s in slots]
                fkp = [P.ctrl(r, "L") for r in fks]
                ikp = P.ctrl(ikrole, "L")
                if None in dbs or None in fkp or ikp is None:
                    errs += [0.05, 0.05]
                    snap_rows.append({"limb": limb, "error": "controls missing"})
                    continue
                lops = (rigify_ops or {}).get(limb, {})
                if "fk2ik" in lops and "ik2fk" in lops:
                    # (1) IK pose -> press "FK->IK" -> switch to FK: the DEF chain must not move
                    P.reset()
                    P.mode("IK")
                    P.translate(ikp, d)
                    pts = [pb.head.copy() for pb in dbs]
                    call_rigify_op(rig, lops["fk2ik"])
                    P.mode("FK")
                    e1 = max((pb.head - p).length for pb, p in zip(dbs, pts))
                    # (2) FK pose -> press "IK->FK" -> switch to IK
                    P.reset()
                    P.mode("FK")
                    ax_ = {"arm": ((0, 0, 1), (0, -1, 0), 40, 70), "leg": ((0, -1, 0), (0, 1, 0), 35, 60)}[limb]
                    P.rotate(fkp[0], bend_dir(fkp[0], ax_[0]), ax_[2])
                    P.rotate(fkp[1], bend_dir(fkp[1], ax_[1]), ax_[3])
                    pts = [pb.head.copy() for pb in dbs]
                    call_rigify_op(rig, lops["ik2fk"])
                    P.mode("IK")
                    e2 = max((pb.head - p).length for pb, p in zip(dbs, pts))
                    errs += [e1, e2]
                    snap_rows.append({"limb": limb, "method": "rigify_operators", "ops": [lops["fk2ik"][0], lops["ik2fk"][0]],
                                      "ik_to_fk_err_m": round(e1, 5), "fk_to_ik_err_m": round(e2, 5)})
                    if bpy.context.object and bpy.context.object.mode == "POSE":
                        bpy.ops.object.mode_set(mode="OBJECT")
                    continue
                # fallback (hand-built rig, no Rigify UI operators): copy matrices parent-first
                # IK -> FK
                P.reset()
                P.mode("IK")
                P.translate(ikp, d)
                pts = [pb.head.copy() for pb in dbs]
                mats = [pb.matrix.copy() for pb in dbs]
                P.mode("FK")
                for pbf, m in zip(fkp, mats):
                    pbf.matrix = m
                    L.update()
                e1 = max((pb.head - p).length for pb, p in zip(dbs, pts))
                # FK -> IK
                P.reset()
                P.mode("FK")
                axes = {"arm": ((0, 0, 1), (0, -1, 0), 40, 70), "leg": ((0, -1, 0), (0, 1, 0), 35, 60)}[limb]
                P.rotate(fkp[0], bend_dir(fkp[0], axes[0]), axes[2])
                P.rotate(fkp[1], bend_dir(fkp[1], axes[1]), axes[3])
                pts = [pb.head.copy() for pb in dbs]
                hm = dbs[2].matrix.copy()
                sh, el, wr_ = pts
                n = el - (sh + wr_) / 2
                n = n.normalized() if n.length > 1e-4 else Vector((0, 1, 0))
                P.mode("IK")
                ikp.matrix = hm
                L.update()
                pole = P.ctrl(polerole, "L")
                if pole is not None:
                    pm = pole.matrix.copy()
                    pm.translation = el + n * 0.35
                    pole.matrix = pm
                    L.update()
                e2 = max((pb.head - p).length for pb, p in zip(dbs, pts))
                errs += [e1, e2]
                snap_rows.append({"limb": limb, "method": "matrix_fallback", "ik_to_fk_err_m": round(e1, 5), "fk_to_ik_err_m": round(e2, 5),
                                  "pole_control": bool(pole)})
            except Exception as ex:
                errs += [0.05, 0.05]
                snap_rows.append({"limb": limb, "error": f"{type(ex).__name__}: {ex}"})
        snap_err = float(np.mean(errs)) if errs else None
    P.reset()
    snap_s = ramp(snap_err, 0.001, 0.021) if snap_err is not None else 0.0

    n_ok = sum(acc)
    access = n_ok / len(acc) if acc else 0.0
    stretch = float(np.mean(stretch_s)) if stretch_s else 0.0
    vol = float(np.mean(vol_s)) if vol_s else 0.0
    inside = float(np.mean(inside_s)) if inside_s else 0.0
    comp["deform"] = {"tracking": round(tracking, 3), "gate": round(gate, 3), "stretch": round(stretch, 3),
                      "volume": round(vol, 3), "candy": round(candy, 3), "self_intersection": round(inside, 3),
                      "snap": round(snap_s, 3), "snap_err_m": None if snap_err is None else round(snap_err, 5),
                      "snap_rows": snap_rows, "access": round(access, 3), "inside_rest_frac": round(inside0, 4),
                      "poses": pose_rows}
    if not P.ikfk:
        warn.append("no IK/FK switch property found (IK_FK / ik_fk custom prop on a bone): snap = 0")
    return gate * (0.20 * stretch + 0.10 * vol + 0.12 * candy + 0.08 * inside) + 0.20 * tracking + 0.15 * snap_s + 0.15 * access


# ================================================================ zero rest / skin
def grade_zero_rest(rig, mesh, comp, warn):
    ctrl = [pb for pb in rig.pose.bones if L.kind(pb.bone) == "CTRL"]
    bad = []
    for pb in ctrl:
        q = pb.rotation_quaternion
        rot_dev = (abs(q.w - 1) + abs(q.x) + abs(q.y) + abs(q.z)) if pb.rotation_mode == "QUATERNION" else \
            sum(abs(a) for a in pb.rotation_euler) if pb.rotation_mode != "AXIS_ANGLE" else 0.0
        dev = max(max(abs(a) for a in pb.location), rot_dev, max(abs(a - 1) for a in pb.scale))
        if dev > 1e-5:
            bad.append((pb.name, round(dev, 5)))
    s_ctrl = 1.0 - len(bad) / len(ctrl) if ctrl else 0.0
    mesh_delta = None
    s_mesh = 0.0
    if mesh is not None and ctrl:
        P = Posing(rig)
        if rig.animation_data:
            rig.animation_data.action = None
        P.reset()
        rig.data.pose_position = "REST"
        L.update()
        a, _, _, _ = L.eval_arrays(mesh)
        rig.data.pose_position = "POSE"
        L.update()
        b, _, _, _ = L.eval_arrays(mesh)
        mesh_delta = float(np.abs(a - b).max())
        s_mesh = ramp(mesh_delta, 1e-4, 1e-2)
    comp["zero_rest"] = {"controls": len(ctrl), "off_identity": len(bad), "examples": bad[:8],
                         "mesh_rest_vs_pose_max_delta_m": None if mesh_delta is None else round(mesh_delta, 6)}
    return 0.5 * s_ctrl + 0.5 * s_mesh


def grade_skin(rig, comp, warn):
    ms = L.skinned_meshes(rig)
    if not ms:
        comp["skin"] = {"error": "no mesh with an Armature modifier targeting the rig"}
        return 0.0, None
    bones = {b.name: b for b in rig.data.bones}
    n = unw = gt4 = nonnorm = 0
    mass = mass_nd = 0.0
    for ob in ms:
        names = {g.index: g.name for g in ob.vertex_groups}
        for v in ob.data.vertices:
            n += 1
            ws = [(names.get(g.group), g.weight) for g in v.groups if names.get(g.group) in bones and g.weight > 1e-6]
            tot = sum(w for _, w in ws)
            if tot < 1e-6:
                unw += 1
                continue
            if len(ws) > 4:
                gt4 += 1
            if abs(tot - 1.0) > 1e-3:
                nonnorm += 1
            mass += tot
            mass_nd += sum(w for nm, w in ws if not bones[nm].use_deform)
    s = {"coverage": clip(1 - 20 * unw / n), "influences": clip(1 - 5 * gt4 / n), "normalised": clip(1 - 5 * nonnorm / n),
         "deform_only": clip(1 - 10 * (mass_nd / mass if mass else 1.0))}
    nd = sorted({g.name for o in ms for g in o.vertex_groups if g.name in bones and not bones[g.name].use_deform})
    comp["skin"] = {"meshes": [o.name for o in ms], "verts": n, "non_deform_groups": nd[:6], "non_deform_group_count": len(nd), "unweighted": unw, "gt4_influences": gt4,
                    "non_normalised": nonnorm, "weight_on_non_deform_frac": round(mass_nd / mass, 4) if mass else None,
                    "sub": {k: round(v, 3) for k, v in s.items()}}
    return 0.4 * s["coverage"] + 0.2 * s["influences"] + 0.2 * s["normalised"] + 0.2 * s["deform_only"], ms[0]


# ================================================================ export
BAD_NAME = re.compile(r"(^|[-_.])(org|mch|vis|wgt|ctrl|ctl|ik|fk|pole|target|tweak|ikfk)($|[-_.])", re.I)


def grade_export(fbx, deform_names, height, comp, warn):
    info = {"exists": bool(fbx and os.path.exists(fbx))}
    comp["export"] = info
    if not info["exists"]:
        return 0.0
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        bpy.ops.import_scene.fbx(filepath=fbx)
    except Exception as e:
        info["error"] = f"import failed: {e}"
        return 0.2
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if not arms:
        info["error"] = "no armature in the FBX"
        return 0.2
    arm = max(arms, key=lambda o: len(o.data.bones))
    names = [b.name for b in arm.data.bones]
    dset = {L.norm(n)[0] + str(L.norm(n)[1]) for n in deform_names}
    bad = [n for n in names if BAD_NAME.search(n) and (L.norm(n)[0] + str(L.norm(n)[1])) not in dset]
    found, _, _ = deform_slots(names)
    h15 = [r for r in H15 if r in found]
    zs = [(arm.matrix_world @ b.head_local).z for b in arm.data.bones]    # heads only: the importer invents leaf-bone tails
    h = max(zs) - min(zs)
    sc = arm.matrix_world.to_scale()
    scale1 = all(abs(a - 1) < 1e-3 for a in sc)
    n_def = len(deform_names) or 1
    cnt = len(names)
    s_cnt = clip(cnt / 15.0) if cnt < 15 else (1.0 if cnt <= n_def + 2 else clip(n_def / cnt))
    s_h = 1.0 if 0.7 * height <= h <= 1.1 * height else 0.0
    info.update({"bones": cnt, "blend_deform_bones": len(deform_names), "non_deform_names": bad[:10],
                 "humanoid15_fbx": len(h15), "humanoid_missing": [f"{s}.{sd}" if sd else s for s, sd in H15 if (s, sd) not in found],
                 "skeleton_height_m": round(h, 3), "armature_scale": [round(x, 4) for x in sc],
                 "has_mesh": any(o.type == "MESH" for o in bpy.data.objects)})
    return 0.2 + 0.3 * clip(1 - 3 * len(bad) / max(cnt, 1)) + 0.15 * s_cnt + 0.2 * len(h15) / 15.0 + \
        0.15 * (0.6 * s_h + 0.4 * (1.0 if scale1 else 0.0))


# ================================================================ main
def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    g = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    blend, fbx, out = g("--blend"), g("--fbx"), g("--out", "score.json")
    height, rig_name = float(g("--height", "1.8265")), g("--rig", "RIG_Human")
    result = {"total": 0.0, "weights": WEIGHTS, "scores": {}, "components": {}, "warnings": []}
    comp, warn = result["components"], result["warnings"]

    def finish():
        result["total"] = round(sum(WEIGHTS[k] * result["scores"].get(k, 0.0) for k in WEIGHTS), 4)
        result["scores"] = {k: round(v, 4) for k, v in result["scores"].items()}
        with open(out, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        print("RIGSCORE", json.dumps({"total": result["total"], "scores": result["scores"]}))

    # export first (needs a clean scene; the rig file is opened afterwards)
    deform_names = []
    if blend and os.path.exists(blend):
        try:
            bpy.context.preferences.filepaths.use_scripts_auto_execute = True
            bpy.ops.wm.open_mainfile(filepath=blend)
        except Exception as e:
            result["error"] = f"cannot open blend: {e}"
            finish()
            return
    else:
        result["error"] = "no rig.blend"
        finish()
        return
    rig = L.find_rig(rig_name)
    if rig is None:
        result["error"] = "no armature in rig.blend"
        finish()
        return
    deform_names = [b.name for b in rig.data.bones if L.kind(b) == "DEF"]
    steps = [("structure", lambda: grade_structure(rig, comp, warn)), ("ux", lambda: grade_ux(rig, comp, warn))]
    for k, fn in steps:
        try:
            result["scores"][k] = fn()
        except Exception:
            comp[k] = {"error": traceback.format_exc()[-600:]}
            result["scores"][k] = 0.0
    mesh = None
    try:
        result["scores"]["skin"], mesh = grade_skin(rig, comp, warn)
    except Exception:
        comp["skin"] = {"error": traceback.format_exc()[-600:]}
        result["scores"]["skin"] = 0.0
    if mesh is None:
        mesh = L.any_mesh(rig)
    for k, fn in (("zero_rest", lambda: grade_zero_rest(rig, mesh, comp, warn)),
                  ("deform", lambda: grade_deform(rig, mesh, comp, warn) if (mesh is not None and L.skinned_meshes(rig)) else 0.0)):
        try:
            result["scores"][k] = fn()
        except Exception:
            comp[k] = {"error": traceback.format_exc()[-800:]}
            result["scores"][k] = 0.0
    try:
        result["scores"]["export"] = grade_export(fbx, deform_names, height, comp, warn)
    except Exception:
        comp["export"] = {"error": traceback.format_exc()[-600:]}
        result["scores"]["export"] = 0.0
    finish()


if __name__ == "__main__":      # grade_rig_c.py imports this module for the shared parts
    main()
