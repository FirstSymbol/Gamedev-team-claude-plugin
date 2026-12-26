"""Joint bench bodies: hand-rigged CC0 characters -> bare mesh .blend + truth (joint positions, hinge axes, segment weights).

Usage: blender -b --factory-startup -P bodies.py -- --out DIR [--only mpfb_m quat] [--assets ROOT ...]
Asset roots: --assets, else $STUDIO_RIG_ASSETS (os.pathsep list), else ../rig_bench/assets. A missing file skips that body.
Writes DIR/<body>.blend (meshes only, object transforms as delivered) and DIR/<body>.npz + <body>.json (truth).

Common joint names: hip knee ankle ball toe | clavicle shoulder elbow wrist (+ .L/.R) | pelvis neck head crown | <finger>1..3, <finger>_tip.
MAIN joints are graded against the targets; SECOND ones are reported only (rigs disagree on what those bones mean).
Hinge data per joint: 'rest' = normal of the bend plane of the hand-placed chain, 'anim' = principal rotation axis in the clips stored in the file
(>= 20 deg of bend) with its share of all rotation. grade.py picks: rest if bent >= 8 deg, else clips if share >= 0.9, else rest if >= 5 deg, else none.
"""
import json
import os
import sys

import numpy as np

SIDES = ("L", "R")
MAIN = [f"{j}.{s}" for j in ("hip", "knee", "ankle", "shoulder", "elbow", "wrist") for s in SIDES] + ["neck", "head"]
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
SECOND = [f"{j}.{s}" for j in ("ball", "toe", "clavicle") for s in SIDES] + ["pelvis", "crown"]
HAND = [f"{f}{k}.{s}" for f in FINGERS for k in ("1", "2", "3", "_tip") for s in SIDES]
DEV, HOLD = ("mpfb_m", "quat"), ("pist_f", "pist_m", "shingox", "oga", "warrior")
CHAIN = {"knee": ("hip", "knee", "ankle"), "elbow": ("shoulder", "elbow", "wrist")}


def _lr(d):
    """{joint: (bone, end)} with '*' for the side -> both sides."""
    out = {}
    for k, (b, e) in d.items():
        if "*" in b:
            for s in SIDES:
                out[f"{k}.{s}"] = (b.replace("*", s), e)
        else:
            out[k] = (b, e)
    return out


def _fingers(pat, names=FINGERS, last=3):
    d = {}
    for f in names:
        for k in (1, 2, 3):
            d[f"{f}{k}"] = (pat(f, k), "head")
        d[f"{f}_tip"] = (pat(f, last), "tail")
    return d


_RIGIFY_LIMBS = {"hip": ("thigh.*", "head"), "knee": ("shin.*", "head"), "ankle": ("foot.*", "head"), "ball": ("toe.*", "head"),
                 "toe": ("toe.*", "tail"), "clavicle": ("shoulder.*", "head"), "shoulder": ("upper_arm.*", "head"),
                 "elbow": ("forearm.*", "head"), "wrist": ("hand.*", "head")}
_RF = _fingers(lambda f, k: f"thumb.0{k}.*" if f == "thumb" else f"f_{f}.0{k}.*")
_PIST = _lr({**_RIGIFY_LIMBS, **_RF, "pelvis": ("hips", "head"), "neck": ("neck", "head"), "head": ("head", "head"), "crown": ("head", "tail")})
_OGA_F = {"thumb": "Thumb", "index": "Index", "middle": "Middle", "ring": "Ring", "pinky": "Pinky"}

# front: facing of the file as delivered; skip: joints whose bone is not that joint in this rig (reason in the comment)
BODIES = {
    "mpfb_m": dict(file="mpfb_male/mpfb_male_rigify.blend", rig="mpfb_male.metarig", skin="rig_male", meshes=["mpfb_male"], keep="body",
                   front=(0, -1, 0), licence="CC0 (MakeHuman output)", style="realistic male, A-pose",
                   half=_lr({"shoulder": ("elbow-helper.*", "elbow"), "hip": ("knee-helper.*", "knee")}),     # push-out helpers: half to each neighbour
                   map=_lr({**_RIGIFY_LIMBS, **_RF, "pelvis": ("spine", "head"), "neck": ("spine.005", "head"), "head": ("spine.006", "head"),
                            "crown": ("spine.006", "tail")})),
    "quat": dict(file="quaternius_animated_human/extracted/Animated Human by @Quaternius/Blend/Animated Human.blend", rig="Human Armature",
                 meshes=["Human_Mesh"], front=(1, 0, 0), licence="CC0 Quaternius", style="stylised low poly, clothed, T-pose, faces +X",
                 side=("Left", "Right"),
                 map=_lr({"hip": ("*UpLeg", "head"), "knee": ("*Leg", "head"), "ankle": ("*Foot", "head"), "ball": ("*ToeBase", "head"),
                          "toe": ("*ToeBase", "tail"), "clavicle": ("*Shoulder", "head"), "shoulder": ("*Arm", "head"),
                          "elbow": ("*ForeArm", "head"), "wrist": ("*Hand", "head"),
                          **{f"thumb{k}": (f"*HandThumb{k}", "head") for k in (1, 2, 3)}, "thumb_tip": ("*HandThumb3", "tail"),
                          "pelvis": ("Hips", "head"), "neck": ("Neck", "head"), "head": ("Head", "head"), "crown": ("Head", "tail")})),
    "pist_f": dict(file="pistachio_human_basemeshes/extracted/Human Basemeshes.blend", rig="basemesh_female_rig", meshes=["basemesh_female"],
                   front=(0, -1, 0), licence="CC0 pistachio", style="realistic female, A-pose", map=_PIST),
    "pist_m": dict(file="pistachio_human_basemeshes/extracted/Human Basemeshes.blend", rig="basemesh_male_rig", meshes=["basemesh_male"],
                   front=(0, -1, 0), licence="CC0 pistachio", style="realistic male, A-pose", map=_PIST),
    "shingox": dict(file="shingox_humanoid_basemesh/HumanoidBaseMesh_new.blend", rig="Shoulder.L", meshes=["Cube", "Eye.L", "Eye.R"],
                    front=(0, -1, 0), licence="CC0 Shingox", style="stylised, T-pose, mitten hands, 7.5 units tall, off origin",
                    map=_lr({"hip": ("Thigh.*", "head"), "knee": ("Shin.*", "head"), "ankle": ("Foot.*", "head"), "ball": ("Toe.*", "head"),
                             "toe": ("Toe.*", "tail"), "clavicle": ("Shoulder.*", "head"), "shoulder": ("UpperArm.*", "head"),
                             "elbow": ("ForeArm.*", "head"), "wrist": ("Wrist.*", "head"), "pelvis": ("Root", "head"),
                             "neck": ("Neck", "head"), "head": ("Head", "head"), "crown": ("Head", "tail")})),
    "oga": dict(file="oga_rigged_humanoid/extracted/person_animated.blend", rig="Armature", meshes=["Cube"], front=(0, -1, 0),
                licence="CC0 XCVG", style="low poly human, T-pose, fingers",
                map=_lr({"hip": ("UpperLeg.*", "head"), "knee": ("LowerLeg.*", "head"), "ankle": ("Foot.*", "head"), "ball": ("Toes.*", "head"),
                         "toe": ("Toes.*", "tail"), "clavicle": ("Shoulder.*", "head"), "shoulder": ("UpperArm.*", "head"),
                         "elbow": ("LowerArm.*", "head"), "wrist": ("Hand.*", "head"),
                         **_fingers(lambda f, k: f"{_OGA_F[f]}{'PID'[k - 1]}.*"),
                         "pelvis": ("Hips", "head"), "neck": ("Neck", "head"), "head": ("Head", "head"), "crown": ("Head", "tail")})),
    "warrior": dict(file="quaternius_rpg_characters/extracted/RPG Characters - Nov 2020/Blends/Warrior.blend", rig="CharacterArmature",
                    meshes=["Warrior_Body", "Face", "ShoulderPad.L", "ShoulderPad.R"], front=(0, -1, 0), licence="CC0 Quaternius",
                    style="chibi, armour, T-pose, separate head and shoulder pads",
                    map=_lr({"hip": ("UpperLeg.*", "head"), "knee": ("LowerLeg.*", "head"), "ankle": ("LowerLeg.*", "tail"),
                             "clavicle": ("Shoulder.*", "head"), "shoulder": ("UpperArm.*", "head"), "elbow": ("LowerArm.*", "head"),
                             "wrist": ("Fist.*", "head"), "pelvis": ("Body", "head"), "neck": ("Neck", "head"), "head": ("Head", "head"),
                             "crown": ("Head", "tail")}),
                    skip={"ankle": "the shin ends on the ground plane (z = 0.8 % H, IK foot at the sole): not an ankle"}),
}


def roots(extra=None):
    here = os.path.dirname(os.path.abspath(__file__))
    r = list(extra or []) + [p for p in os.environ.get("STUDIO_RIG_ASSETS", "").split(os.pathsep) if p]
    return r + [os.path.join(here, "..", "rig_bench", "assets")]


def find(rel, rts):
    return next((os.path.abspath(os.path.join(r, rel)) for r in rts if os.path.isfile(os.path.join(r, rel))), None)


def bend(a, b, c):
    """Bend angle in degrees at b and the unit normal of the plane a-b-c (u x v)."""
    u, v = np.asarray(b, float) - a, np.asarray(c, float) - b
    u, v = u / np.linalg.norm(u), v / np.linalg.norm(v)
    n = np.cross(u, v)
    s = np.linalg.norm(n)
    return float(np.degrees(np.arctan2(s, u @ v))), (n / s if s > 1e-9 else np.zeros(3))


# ------------------------------------------------------------------------------------------- Blender side
def _segment_of(name, rev, parent):
    """Bone -> common segment: the mapped joint at its head, else the one of the closest mapped ancestor."""
    b, seen = name, set()
    while b and b not in seen:
        for c in (b, b[:-4] if b[-4:-3] == "." and b[-3:].isdigit() else b):      # forearm.L.001 is a twist piece of forearm.L
            if c in rev:
                return rev[c]
        seen.add(b)
        b = parent.get(b)
    return "pelvis"


def build(name, spec, path, out):
    import bpy
    try:
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
    except RuntimeError as e:
        print("open warning:", str(e).splitlines()[0][:100])
    sc = bpy.context.scene
    rig = bpy.data.objects[spec["rig"]]
    skin = bpy.data.objects[spec.get("skin", spec["rig"])]
    side = spec.get("side", SIDES)
    mp = {}
    for j, (b, e) in spec["map"].items():
        s = j[-1] if j[-2:-1] == "." else None
        if s and spec.get("side"):
            b = side[SIDES.index(s)] + b[1:]
        mp[j] = (b, e)
    Mw = np.array(rig.matrix_world)
    J = {j: (Mw @ np.append(np.array(getattr(rig.data.bones[b], e + "_local")), 1))[:3] for j, (b, e) in mp.items()}
    axes = {}
    for j, (b, e) in mp.items():
        if e == "head":
            m = Mw[:3, :3] @ np.array(rig.data.bones[b].matrix_local)[:3, :3]
            axes[j] = (m / np.linalg.norm(m, axis=0)).T.tolist()      # rows: world directions of the bone's local X, Y, Z
    # hinge truth
    hinge = {}
    for h, (a, m, c) in CHAIN.items():
        for s in SIDES:
            if all(f"{k}.{s}" in J for k in (a, m, c)):
                deg, n = bend(J[f"{a}.{s}"], J[f"{m}.{s}"], J[f"{c}.{s}"])
                hinge[f"{h}.{s}"] = dict(rest_deg=round(deg, 2), rest_axis=n.tolist())
    for s in SIDES:
        for f in FINGERS:
            if f"{f}_tip.{s}" in J and f"{f}2.{s}" in J:
                for k, (a, m, c) in {"2": ("1", "2", "3"), "3": ("2", "3", "_tip")}.items():
                    deg, n = bend(J[f"{f}{a}.{s}"], J[f"{f}{m}.{s}"], J[f"{f}{c}.{s}"])
                    hinge[f"{f}{k}.{s}"] = dict(rest_deg=round(deg, 2), rest_axis=n.tolist())
    acts = [a for a in bpy.data.actions if a.frame_range[1] - a.frame_range[0] >= 1]
    if acts and rig.animation_data:
        pr = {f"{h}.{s}": mp[f"{h}.{s}"][0] for h in CHAIN for s in SIDES if f"{h}.{s}" in mp}
        acc = {k: [] for k in pr}
        rig.data.pose_position = "POSE"
        for act in acts:
            rig.animation_data.action = act
            if hasattr(act, "slots") and len(act.slots):
                try:
                    rig.animation_data.action_slot = act.slots[0]
                except Exception:
                    pass
            f0, f1 = act.frame_range
            for f in np.linspace(f0, f1, 7):
                sc.frame_set(int(f))
                for k, bn in pr.items():
                    pb = rig.pose.bones[bn]
                    pp = pb.parent
                    T = np.linalg.inv(np.array(pp.matrix) @ np.linalg.inv(np.array(pp.bone.matrix_local))) @ \
                        np.array(pb.matrix) @ np.linalg.inv(np.array(pb.bone.matrix_local))
                    U, _, Vt = np.linalg.svd(T[:3, :3])
                    R = U @ Vt
                    ang = np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1)))
                    if 20 <= ang <= 175:
                        ax = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
                        acc[k].append(ax / np.linalg.norm(ax) * ang)
        for k, v in acc.items():
            if len(v) >= 5:
                v = np.array(v)
                w, E = np.linalg.eigh(v.T @ v)
                ax = Mw[:3, :3] @ E[:, 2]
                sg = np.sign((v @ E[:, 2]).sum())
                hinge.setdefault(k, {}).update(anim_axis=(sg * ax / np.linalg.norm(ax)).tolist(), anim_share=round(float(w[2] / w.sum()), 3),
                                               anim_n=len(v), anim_max=round(float(np.linalg.norm(v, axis=1).max()), 1))
    if rig.animation_data:
        rig.animation_data_clear()
    for a in {rig, skin}:
        a.data.pose_position = "REST"
    bpy.context.view_layer.update()
    # meshes: evaluated without the armature, original object transform kept
    rev = {b: j for j, (b, e) in mp.items() if e == "head"}
    par = {b.name: b.parent.name if b.parent else None for b in skin.data.bones}
    for b in list(par):
        rev.setdefault(b, None)
    rev = {b: j for b, j in rev.items() if j}

    def clean(n):
        return n[4:] if n[:4] in ("DEF-", "ORG-") else n
    par = {**{clean(k): (clean(v) if v else None) for k, v in par.items() if not k.startswith("MCH-")},
           **{clean(b.name): clean(b.parent.name) if b.parent else None for b in rig.data.bones}}
    segs = sorted(set(rev.values()))
    half = {b: (q, f"{e}.{q[-1]}") for q, (b, e) in spec.get("half", {}).items()}
    Vs, Fs, Ws, Os, keepers = [], [], [], [], []
    off = 0
    for oi, mn in enumerate(spec["meshes"]):
        ob = bpy.data.objects[mn]
        if ob.name not in sc.collection.objects:
            sc.collection.objects.link(ob)      # a hidden or excluded object is not evaluated: its modifiers would be lost
        ob.hide_viewport = False
        ob.hide_set(False)
        for m in ob.modifiers:
            if m.type == "ARMATURE":
                m.show_viewport = m.show_render = False
            elif m.type == "SUBSURF":
                m.show_viewport = True
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        mw = np.array(ob.matrix_world)
        vg = {g.index: g.name for g in ob.vertex_groups}
        if spec.get("keep"):
            import bmesh
            gi = next(i for i, n in vg.items() if n == spec["keep"])
            bm = bmesh.new()
            bm.from_mesh(me)
            dl = bm.verts.layers.deform.active
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if v[dl].get(gi, 0) < 0.5], context="VERTS")
            bm.to_mesh(me)
            bm.free()
        n = len(me.vertices)
        co = np.empty(n * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        me.calc_loop_triangles()
        tr = np.empty(len(me.loop_triangles) * 3, np.int64)
        me.loop_triangles.foreach_get("vertices", tr)
        W = np.zeros((n, len(segs)))
        for v in me.vertices:
            for g in v.groups:
                b = clean(vg.get(g.group, ""))
                if b in half:
                    for q in half[b]:
                        W[v.index, segs.index(q)] += g.weight / 2
                elif b in par or b in rev:
                    W[v.index, segs.index(_segment_of(b, rev, par))] += g.weight
        if W.sum() == 0 and ob.parent_type == "BONE":
            W[:, segs.index(_segment_of(clean(ob.parent_bone), rev, par))] = 1
        s = W.sum(1, keepdims=True)
        W = np.divide(W, s, out=np.zeros_like(W), where=s > 1e-9)
        Vs.append(co)
        Fs.append(tr.reshape(-1, 3) + off)
        Ws.append(W)
        Os.append(np.full(n, oi))
        off += n
        nob = bpy.data.objects.new(f"{name}_{mn}".replace(" ", "_"), me)
        keepers.append((nob, mw))
    keep = {k.name for k, _ in keepers}
    bpy.data.batch_remove([o for o in bpy.data.objects if o.name not in keep])
    from mathutils import Matrix
    for nob, mw in keepers:
        sc.collection.objects.link(nob)
        nob.matrix_world = Matrix(mw.tolist())
        nob.vertex_groups.clear()
        if nob.data.shape_keys:
            nob.shape_key_clear()
    bpy.context.view_layer.update()
    V, F, W = np.concatenate(Vs), np.concatenate(Fs), np.concatenate(Ws)
    front = np.array(spec["front"], float)
    up = np.array([0, 0, 1.0])
    H = float(np.ptp(V @ up))
    for blk in (bpy.data.armatures, bpy.data.actions, bpy.data.images, bpy.data.texts):
        for d in list(blk):
            blk.remove(d)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, name + ".blend"), compress=True)
    np.savez_compressed(os.path.join(out, name + ".npz"), V=V, F=F, W=W, ob=np.concatenate(Os))
    meta = dict(name=name, H=H, up=up.tolist(), front=front.tolist(), left=np.cross(up, front).tolist(), style=spec["style"], licence=spec["licence"],
                objects=[k.name for k, _ in keepers], segments=segs, joints={k: v.tolist() for k, v in J.items()},
                bone_axes=axes, hinge=hinge, skip=spec.get("skip", {}), verts=len(V), tris=len(F))
    json.dump(meta, open(os.path.join(out, name + ".json"), "w"), indent=1)
    print("BODY", name, "H", round(H, 4), "verts", len(V), "tris", len(F), "joints", len(J), "unweighted", int((W.sum(1) < 0.5).sum()))
    for k, v in sorted(hinge.items()):
        if k.split(".")[0] in CHAIN:
            print("   ", k, "rest", v.get("rest_deg"), np.round(v.get("rest_axis", [0, 0, 0]), 2).tolist(), "anim", np.round(v.get("anim_axis", [0, 0, 0]), 2).tolist(),
                  v.get("anim_share"), v.get("anim_n"), v.get("anim_max"))


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

    def many(k):
        if k not in a:
            return []
        r = []
        for x in a[a.index(k) + 1:]:
            if x.startswith("--"):
                break
            r.append(x)
        return r
    out = os.path.abspath(many("--out")[0])
    os.makedirs(out, exist_ok=True)
    rts = roots(many("--assets"))
    for n, spec in BODIES.items():
        if many("--only") and n not in many("--only"):
            continue
        p = find(spec["file"], rts)
        if not p:
            print("SKIP", n, "asset not found:", spec["file"])
            continue
        build(n, spec, p, out)


if __name__ == "__main__":
    main()
