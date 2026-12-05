"""Reference solution + degraded variants for the rig bench (blender -b). NOT visible to the agent under test.

Usage: blender -b --factory-startup --python reference_rig.py -- --mode good|noux|badweights|none \
           --input out/inputs/rigify_human/human.blend --out DIR
Writes DIR/rig.blend (+ DIR/game_skeleton.fbx unless mode none).
  good        Rigify human metarig fitted to the mesh by 6 landmarks, generated, mesh skinned with automatic weights
              (deform bones only), limited to 4 influences and normalised, renamed RIG_Human.
  noux        good, then widgets removed, colours reset to DEFAULT, DEF/MCH/ORG collections visible (UX killers).
  badweights  good, then every vertex weighted 1.0 to ONE bone (deformation killer).
  none        the bare mesh, no rig (grader must give 0).
"""
import json
import os
import re
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rigbench_lib as L  # noqa: E402


def _args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    g = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    return g("--mode", "good"), os.path.abspath(g("--input", os.path.join(HERE, "out", "inputs", "rigify_human", "human.blend"))), \
        os.path.abspath(g("--out", os.path.join(HERE, "out", "reference")))


def _tfm_subtree(root_eb, M):
    """Transform a bone and all its descendants rigidly+uniformly. Connected children would be moved twice
    (once with the parent's tail, once themselves), so disconnect during the transform."""
    bones = [root_eb] + list(root_eb.children_recursive)
    flags = [b.use_connect for b in bones]
    for b in bones:
        b.use_connect = False
    for b in bones:
        b.transform(M, scale=True, roll=True)
    for b, f in zip(bones, flags):
        b.use_connect = f


def fit_fingers(meta, co):
    """Case C: fit every finger chain to the MESH finger (the arm fit only lands the hand's outermost vertex, so the metarig
    fingers came out ~5 cm shorter than the hanging mesh fingers and the fingertip vertices dangled beyond the last bone:
    a curl then could not close, the tips stuck out and the weights bled). Per finger and 3 iterations: take the mesh
    vertices near the finger axis beyond its middle, aim the chain (rotate + scale about the knuckle) at their far end,
    pulled back by half a pad radius."""
    eb = meta.data.edit_bones
    for side, sx in (("L", 1.0), ("R", -1.0)):
        for f in ("f_index", "f_middle", "f_ring", "f_pinky", "thumb"):
            root, last = eb.get(f"{f}.01.{side}"), eb.get(f"{f}.03.{side}")
            if root is None or last is None:
                continue
            H = root.head.copy()
            for _ in range(3):
                a = last.tail - H
                l0 = a.length
                a.normalize()
                rel = co - np.array(H[:])
                t = rel @ np.array(a[:])
                perp = np.linalg.norm(rel - t[:, None] * np.array(a[:]), axis=1)
                m = (perp < 0.011) & (t > 0.5 * l0) & (t < 1.9 * l0) & (co[:, 0] * sx > 0.3)
                if m.sum() < 5:
                    break
                sel = m & (t > t[m].max() - 0.012)
                c = Vector(co[sel].mean(0).tolist())
                d = c - H
                tgt = d.normalized() * (d.length - 0.006)
                R = a.rotation_difference(tgt.normalized()).to_matrix().to_4x4()
                _tfm_subtree(root, Matrix.Translation(H) @ R @ Matrix.Scale(tgt.length / l0, 4) @ Matrix.Translation(-H))


def fit_metarig(meta, mesh, fingers=False):
    """Scale the metarig to the mesh height, then rotate+scale each arm and leg subtree so the fingertip /
    ankle land on the mesh landmarks (the mesh is an A-pose with wider legs than the metarig). fingers=True (case C):
    afterwards fit each finger chain to the mesh finger."""
    me = mesh.data
    co = np.array([v.co[:] for v in me.vertices])
    H = co[:, 2].max()
    meta.location = (0, 0, 0)
    mh = meta.dimensions.z
    s = H / mh
    bpy.context.view_layer.objects.active = meta
    bpy.ops.object.mode_set(mode="EDIT")
    eb = meta.data.edit_bones
    roots = [b for b in eb if b.parent is None]
    for r in roots:
        _tfm_subtree(r, Matrix.Scale(s, 4))
    # torso depth: centre the spine on the torso slab
    slab = co[(co[:, 2] > 1.1) & (co[:, 2] < 1.45) & (abs(co[:, 0]) < 0.12)]
    dy = (slab[:, 1].min() + slab[:, 1].max()) / 2 - eb["spine.001"].head.y
    for r in roots:
        _tfm_subtree(r, Matrix.Translation((0, dy, 0)))
    for side, sx in (("L", 1.0), ("R", -1.0)):
        half = co[co[:, 0] * sx > 0]
        tip = half[np.argmax(half[:, 0] * sx)]
        ua = eb["upper_arm." + side]
        p = ua.head.copy()
        sub = [ua] + list(ua.children_recursive)
        cur = max((b.tail for b in sub), key=lambda v: v.x * sx).copy()
        vc, vt = Vector((cur.x - p.x, 0, cur.z - p.z)), Vector((tip[0] - p.x, 0, tip[2] - p.z))
        R = vc.rotation_difference(vt).to_matrix().to_4x4()
        sc = vt.length / max(vc.length, 1e-6)
        M = Matrix.Translation(p) @ R @ Matrix.Scale(sc, 4) @ Matrix.Translation(-p)
        _tfm_subtree(ua, M)
        arm_v = co[(co[:, 0] * sx > 0.30) & (co[:, 2] > 0.95) & (co[:, 2] < 1.40)]     # arm only (A-pose)
        pts = [b.head for b in sub[:3]] + [b.tail for b in sub[:3]]
        dyy = arm_v[:, 1].mean() - sum(q.y for q in pts) / len(pts)
        _tfm_subtree(ua, Matrix.Translation((0, dyy, 0)))
        foot = co[(co[:, 2] > 0.03) & (co[:, 2] < 0.14) & (co[:, 0] * sx > 0.05)]
        th = eb["thigh." + side]
        p = th.head.copy()
        fh = eb["foot." + side].head.copy()
        tgt = Vector((foot[:, 0].mean(), fh.y, fh.z))
        vc, vt = Vector((fh.x - p.x, 0, fh.z - p.z)), Vector((tgt.x - p.x, 0, tgt.z - p.z))
        R = vc.rotation_difference(vt).to_matrix().to_4x4()
        sc = vt.length / max(vc.length, 1e-6)
        M = Matrix.Translation(p) @ R @ Matrix.Scale(sc, 4) @ Matrix.Translation(-p)
        _tfm_subtree(th, M)
        leg_v = co[(co[:, 0] * sx > 0.04) & (co[:, 2] > 0.25) & (co[:, 2] < 0.85)]
        lsub = [th] + list(th.children_recursive)
        pts = [b.head for b in lsub[:2]] + [b.tail for b in lsub[:2]]
        dyy = leg_v[:, 1].mean() - sum(q.y for q in pts) / len(pts)
        _tfm_subtree(th, Matrix.Translation((0, dyy, 0)))
    if fingers:
        fit_fingers(meta, co)
    bpy.ops.object.mode_set(mode="OBJECT")


def build_good(inp):
    import addon_utils
    bpy.ops.wm.open_mainfile(filepath=inp)
    mesh = bpy.data.objects["Human_Mesh"]
    addon_utils.enable("rigify", default_set=True, persistent=False)
    bpy.ops.object.armature_human_metarig_add()
    meta = bpy.context.active_object
    fit_metarig(meta, mesh)
    bpy.ops.object.select_all(action="DESELECT")
    meta.select_set(True)
    bpy.context.view_layer.objects.active = meta
    meta.data.rigify_rig_basename = "RIG_Human"
    bpy.ops.pose.rigify_generate()
    rig = meta.data.rigify_target_rig
    rig.name = "RIG_Human"
    rig.data.name = "RIG_Human"
    meta.hide_set(True)
    bpy.ops.object.select_all(action="DESELECT")
    mesh.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    bpy.context.view_layer.objects.active = mesh
    for g in list(mesh.vertex_groups):      # heat weighting also made groups for non-deform controls: drop them
        b = rig.data.bones.get(g.name)
        if b is not None and not b.use_deform:
            mesh.vertex_groups.remove(g)
    bpy.ops.object.vertex_group_limit_total(group_select_mode="BONE_DEFORM", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="BONE_DEFORM", lock_active=False)
    return rig, mesh


# ---------------------------------------------------------------- case C (realistic_human): face, fingers, correctives
def fit_from_joints(meta, J):
    """MPFB input only. The MakeHuman skin comes with real joint positions (the helper joint cubes, saved by make_input.py
    as the HIDDEN reference_joints.json; character left = +X, the right side is mirrored). Place clavicle, arm, hand, palm,
    4 fingers and the thumb bones exactly on them, then set the rolls like the pro rigs (hand-study.md):
      arm / forearm / hand: local X = the elbow bend-plane normal (elbow hinges about X), sign kept from the metarig;
      fingers: local Z = palmar normal (curl about X, across the palm);
      thumb: local Z = across-palm axis tilted 30 deg distal (Rain Z=(-.84,.50,.22), MPFB (-.73,.57,.38) in the palm frame
      +X toward the index, +Y wrist->middle knuckle, +Z palmar), local X ~ dorsal: the thumb folds ACROSS the palm by an
      adduction sweep about local X (fist = thumb.02 40-55 deg about X + 5-20 deg flex about Z)."""
    bpy.context.view_layer.objects.active = meta
    bpy.ops.object.mode_set(mode="EDIT")
    eb = meta.data.edit_bones
    FN = {"index": 2, "middle": 3, "ring": 4, "pinky": 5, "thumb": 1}
    for sd, sx in (("L", 1.0), ("R", -1.0)):
        def j(k):
            p = J[k.replace("-l-", "-l-")]
            return Vector((sx * p[0], p[1], p[2]))
        fj = lambda f, i: j(f"joint-l-finger-{FN[f]}-{i}")
        W = j("joint-l-hand")
        mid_mcp = fj("middle", 1)
        yp = (mid_mcp - W).normalized()
        xp = fj("index", 1) - fj("pinky", 1)
        xp = (xp - yp * xp.dot(yp)).normalized()         # across the palm, toward the index side
        zp = xp.cross(yp).normalized()
        bend = Vector()
        for f in ("index", "middle", "ring", "pinky"):   # palmar side = the side the relaxed fingers curve toward
            bend += (fj(f, 4) - fj(f, 3)).normalized() - (fj(f, 2) - fj(f, 1)).normalized()
        if bend.dot(zp) < 0:
            zp = -zp
        # (name, head, tail)
        chains = [("shoulder", j("joint-l-clavicle"), j("joint-l-shoulder")), ("upper_arm", j("joint-l-shoulder"), j("joint-l-elbow")),
                  ("forearm", j("joint-l-elbow"), W), ("hand", W, W.lerp(mid_mcp, 0.4))]
        for n, f in enumerate(("index", "middle", "ring", "pinky"), 1):
            spread = 0.5 * (fj(f, 1) - mid_mcp).dot(xp)
            chains.append((f"palm.0{n}", W + xp * spread, fj(f, 1)))
        for f in ("index", "middle", "ring", "pinky", "thumb"):
            pts = [fj(f, i) for i in (1, 2, 3, 4)]
            end = pts[3] - (pts[3] - pts[2]).normalized() * 0.004     # last bone ends just inside the pad
            nm = "thumb" if f == "thumb" else "f_" + f
            for i in range(3):
                chains.append((f"{nm}.0{i + 1}", pts[i], pts[i + 1] if i < 2 else end))
        subtree = [eb[f"shoulder.{sd}"]] + list(eb[f"shoulder.{sd}"].children_recursive)
        flags = {b.name: b.use_connect for b in subtree}
        x0 = {b.name: b.x_axis.copy() for b in subtree}
        for b in subtree:
            b.use_connect = False
        for name, h, t in chains:
            b = eb[f"{name}.{sd}"]
            b.head, b.tail = h, t
        # rolls
        arm_n = (j("joint-l-elbow") - j("joint-l-shoulder")).cross(W - j("joint-l-elbow")).normalized()
        for name, h, t in chains:
            b = eb[f"{name}.{sd}"]
            d = (t - h).normalized()
            if name in ("upper_arm", "forearm", "hand", "shoulder"):
                n = arm_n if arm_n.dot(x0[b.name]) >= 0 else -arm_n
                n = (n - d * n.dot(d)).normalized()
                b.align_roll(n.cross(d))             # local X = n  ->  Z = X x Y = n x d
            elif name.startswith("thumb"):
                zt = (-0.78 * xp + 0.55 * yp + 0.30 * zp).normalized()
                zt = (zt - d * zt.dot(d)).normalized()
                b.align_roll(zt)
            else:
                b.align_roll(zp)
        for b in subtree:
            if flags[b.name]:
                b.use_connect = True
    bpy.ops.object.mode_set(mode="OBJECT")


def fit_face(meta, info):
    """Move/scale the metarig face subtree so that eye.L / eye.R heads land on the eyeball centres of the mesh."""
    bpy.context.view_layer.objects.active = meta
    bpy.ops.object.mode_set(mode="EDIT")
    eb = meta.data.edit_bones
    eL, eR = eb["eye.L"].head.copy(), eb["eye.R"].head.copy()
    tL, tR = Vector(info["face"]["eye_l"]), Vector(info["face"]["eye_r"])
    s = abs(tL.x - tR.x) / max(abs(eL.x - eR.x), 1e-6)
    mid_m, mid_t = (eL + eR) / 2, (tL + tR) / 2
    _tfm_subtree(eb["face"], Matrix.Translation(mid_t) @ Matrix.Scale(s, 4) @ Matrix.Translation(-mid_m))
    # the metarig jaw hinge sits only ~3.5 cm behind the eye plane; this head is deeper: move the hinge back to the ears
    # (whole face subtree, one affine map: Rigify's STRETCH_TO/constraints stay consistent with the rest pose)
    ye = mid_t.y
    ys = 1.0 if info.get("source", "").startswith("MPFB") else 1.8     # MPFB head depth is anatomical: no stretch needed
    if ys != 1.0:
        _tfm_subtree(eb["face"], Matrix.Translation((0, ye, 0)) @ Matrix.Scale(ys, 4, Vector((0, 1, 0))) @ Matrix.Translation((0, -ye, 0)))
    bpy.ops.object.mode_set(mode="OBJECT")


def add_def_eyes(rig):
    """This Rigify version generates NO deform eye bone (only ORG/MCH-eye + the `eye.L` aim control). Add
    DEF-eye.L/R under the head deform bone, same head/tail/roll as ORG-eye.X, Copy Transforms from ORG-eye.X: the
    deformation/game skeleton gets real eye bones and the eye follows the Rigify eye controls."""
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    eb = rig.data.edit_bones
    head = next(b for b in eb if b.name.startswith("DEF-spine.00") and b.use_deform and L.slot_of(b.name)[0] == "head")
    for sd in "LR":
        o = eb["ORG-eye." + sd]
        n = eb.new("DEF-eye." + sd)
        n.head, n.tail, n.roll = o.head.copy(), o.tail.copy(), o.roll
        n.parent = head
        n.use_deform = True
    bpy.ops.object.mode_set(mode="OBJECT")
    col = next((c for c in rig.data.collections_all if c.name.upper().startswith("DEF")), None)
    for sd in "LR":
        pb = rig.pose.bones["DEF-eye." + sd]
        c = pb.constraints.new("COPY_TRANSFORMS")
        c.target, c.subtarget = rig, "ORG-eye." + sd
        if col:
            col.assign(rig.data.bones["DEF-eye." + sd])
    L.update()


def attach_eye(rig, eye, bone):
    """Parent an eye object to a bone (parent_type BONE keeps the world transform at rest)."""
    pb = rig.pose.bones[bone]
    eye.parent = rig
    eye.parent_type = "BONE"
    eye.parent_bone = bone
    eye.matrix_parent_inverse = (rig.matrix_world @ pb.matrix @ Matrix.Translation((0, pb.bone.length, 0))).inverted()


def skin_eye(rig, eye, bone):
    """Degraded variant: skin the eye to the eye bone (vertex group + Armature modifier) instead of parenting."""
    eye.vertex_groups.new(name=bone).add(list(range(len(eye.data.vertices))), 1.0, "REPLACE")
    m = eye.modifiers.new("Armature", "ARMATURE")
    m.object = rig
    eye.parent = rig


def drive_by_bone(key, rig, bone, full_rad):
    """key.value = min(1, |local rotation of DEF bone| / full_rad): three TRANSFORMS variables (euler X/Y/Z, local space),
    axis-agnostic so it works for any bone roll."""
    fc = key.driver_add("value")
    d = fc.driver
    d.type = "SCRIPTED"
    for ax in "xyz":
        v = d.variables.new()
        v.name = ax
        v.type = "TRANSFORMS"
        t = v.targets[0]
        t.id = rig
        t.bone_target = bone
        t.transform_type = "ROT_" + ax.upper()
        t.transform_space = "LOCAL_SPACE"
    d.expression = f"min(1.0, sqrt(x*x + y*y + z*z) / {full_rad})"


def add_correctives(rig, mesh):
    """Shoulder-raise, elbow-bend and knee-bend corrective shape keys (both sides) driven by the DEF bone rotation.
    The delta is a normal-direction bulge with smooth falloff around the joint: enough for 'present and driven'."""
    import numpy as np
    me = mesh.data
    if me.shape_keys is None:
        mesh.shape_key_add(name="Basis")
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    nr = np.empty(n * 3)
    me.vertex_normals.foreach_get("vector", nr)
    nr = nr.reshape(-1, 3)
    print("CORRECTIVE normals nonzero", int((np.abs(nr).sum(1) > 0.5).sum()), "of", n)
    specs = []
    for sd in "LR":
        specs += [(f"corr_shoulder_raise.{sd}", f"DEF-upper_arm.{sd}", 0.16, 0.010, 1.4),
                  (f"corr_elbow_bend.{sd}", f"DEF-forearm.{sd}", 0.11, 0.008, 1.6),
                  (f"corr_knee_bend.{sd}", f"DEF-shin.{sd}", 0.13, 0.008, 1.7)]
    for name, bone, rad, amp, full in specs:
        c = np.array(rig.data.bones[bone].head_local[:])
        r = np.linalg.norm(co - c, axis=1)
        w = np.clip(1 - r / rad, 0, 1)
        k = mesh.shape_key_add(name=name, from_mix=False)
        k.data.foreach_set("co", (co + nr * (amp * w)[:, None]).ravel())
        k.value = 0.0
        drive_by_bone(k, rig, bone, full)


def clean_finger_weights(rig, mesh):
    """Finger weights from automatic weighting bleed into the neighbouring fingers (heat weights from a closed hand).
    Per vertex that carries any finger weight: find the nearest finger DEF segment (same hand), keep only the weights of
    that finger's own bones (+ non-finger bones such as hand / palm), drop other fingers' bones, then normalise.
    A vertex left without any weight goes 100% to its nearest finger bone."""
    mw = np.array(mesh.matrix_world)
    iw = np.array(rig.matrix_world.inverted())
    names = {g.index: g.name for g in mesh.vertex_groups}
    # the thumb is left to the automatic weights: its web with the index is a legitimate shared area (hard cuts tear it)
    fb = [b for b in rig.data.bones if b.use_deform and L.finger_chain(b.name) and L.finger_chain(b.name)[1] != "thumb"]
    H = np.array([b.head_local[:] for b in fb])
    T = np.array([b.tail_local[:] for b in fb])
    D = T - H
    ll = np.maximum((D * D).sum(1), 1e-12)
    info = [(L.finger_chain(b.name)[0], L.finger_chain(b.name)[1]) for b in fb]
    changed = 0
    for v in mesh.data.vertices:
        fg = [(g.group, g.weight) for g in v.groups if L.finger_chain(names.get(g.group, "")) and L.finger_chain(names[g.group])[1] != "thumb"
              and rig.data.bones.get(names[g.group]) and rig.data.bones[names[g.group]].use_deform]
        if not fg:
            continue
        p = iw[:3, :3] @ (mw[:3, :3] @ np.array(v.co[:]) + mw[:3, 3]) + iw[:3, 3]
        t = np.clip(((p - H) * D).sum(1) / ll, 0, 1)
        d = np.linalg.norm(H + D * t[:, None] - p, axis=1)
        side, finger = info[int(np.argmin(d))]
        keep = {gi for gi, _ in fg if L.finger_chain(names[gi]) == (side, finger) or (side == L.finger_chain(names[gi])[0] and L.finger_chain(names[gi])[1] in ("pinkie", "little") and finger == "pinky")}
        for gi, w in fg:
            if gi not in keep:
                # move the foreign-finger weight to the SAME phalanx of the vertex's own finger (no unweighted holes, no tearing)
                num = L.norm(names[gi])[2]
                tgt = next((b.name for b, x in zip(fb, info) if x == (side, finger) and L.norm(b.name)[2] == num), None)
                mesh.vertex_groups[gi].remove([v.index])
                if tgt:
                    mesh.vertex_groups[tgt].add([v.index], w, "ADD")
                changed += 1
        if not keep:
            own = [i for i, x in enumerate(info) if x == (side, finger)]
            j = own[int(np.argmin(d[own]))]
            mesh.vertex_groups[fb[j].name].add([v.index], 1.0, "REPLACE")
    bpy.context.view_layer.objects.active = mesh
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="BONE_DEFORM", lock_active=False)
    print("CLEAN finger weights removed", changed)


def smooth_thumb_web(rig, mesh, rings=2, iters=3, factor=0.5):
    """Soft blend at the thumb web: the thumb keeps the automatic weights (no hard cut), but the transition band is smoothed.
    Band = vertices whose total weight on the thumb DEF bones is between 0.05 and 0.95 (the boundary thumb | palm / index) plus
    `rings` edge rings around it; there every vertex's full weight vector is averaged with its neighbours (`iters` times,
    `factor`), then normalised. Removes the crumpled shards a hard or noisy boundary leaves when the thumb opposes."""
    me = mesh.data
    names = {g.index: g.name for g in mesh.vertex_groups}
    n = len(me.vertices)
    thumb_g = {i for i, nm in names.items() if L.finger_chain(nm) and L.finger_chain(nm)[1] == "thumb" and rig.data.bones.get(nm) and rig.data.bones[nm].use_deform}
    tw = np.zeros(n)
    for v in me.vertices:
        tw[v.index] = sum(g.weight for g in v.groups if g.group in thumb_g)
    band = (tw > 0.05) & (tw < 0.95)
    nb = [[] for _ in range(n)]
    for e in me.edges:
        a, b = e.vertices
        nb[a].append(b)
        nb[b].append(a)
    region = band.copy()
    for _ in range(rings):
        grow = region.copy()
        for i in np.nonzero(region)[0]:
            grow[nb[i]] = True
        region = grow
    gids = sorted(names)
    gcol = {g: k for k, g in enumerate(gids)}
    W = np.zeros((n, len(gids)))
    for v in me.vertices:
        for g in v.groups:
            W[v.index, gcol[g.group]] = g.weight
    idx = np.nonzero(region)[0]
    for _ in range(iters):
        new = W.copy()
        for i in idx:
            if nb[i]:
                new[i] = (1 - factor) * W[i] + factor * W[nb[i]].mean(0)
        W = new
    for i in idx:
        w = W[i] / max(W[i].sum(), 1e-9)
        for g, k in gcol.items():
            if w[k] > 1e-3:
                mesh.vertex_groups[g].add([int(i)], float(w[k]), "REPLACE")
            else:
                try:
                    mesh.vertex_groups[g].remove([int(i)])
                except RuntimeError:
                    pass
    bpy.context.view_layer.objects.active = mesh
    bpy.ops.object.vertex_group_limit_total(group_select_mode="BONE_DEFORM", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="BONE_DEFORM", lock_active=False)
    print("SMOOTH thumb web: band", int(band.sum()), "region", len(idx))


def smear_fingers(mesh):
    """Degraded variant c_badfist: every finger vertex also follows the NEIGHBOUR finger (index<->middle<->ring<->pinky):
    cross-finger weight bleed, fingers drag each other and merge in a fist."""
    pairs = {"index": "middle", "middle": "ring", "ring": "pinky", "pinky": "ring"}
    vg = mesh.vertex_groups
    for sd in "LR":
        for f, g in pairs.items():
            for n in "123":
                a, b = vg.get(f"DEF-f_{f}.0{n}.{sd}"), vg.get(f"DEF-f_{g}.0{n}.{sd}")
                if a is None or b is None:
                    continue
                for v in mesh.data.vertices:
                    for ge in v.groups:
                        if ge.group == a.index and ge.weight > 0.01:
                            b.add([v.index], ge.weight, "ADD")
                            break
    bpy.context.view_layer.objects.active = mesh
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="BONE_DEFORM", lock_active=False)


def build_c(inp, metarig="human", eyes="parent", correctives=True, clean=True, smear=False):
    """Case C reference. metarig human|basic_human; eyes parent|skin; correctives True|False; clean = per-finger weight
    cleanup (c_badfist: skip it and smear fingers into their neighbours)."""
    import addon_utils
    bpy.ops.wm.open_mainfile(filepath=inp)
    mesh = bpy.data.objects["Human_Mesh"]
    eye_obs = {sd: bpy.data.objects["Eye." + sd] for sd in "LR"}
    info = json.load(open(os.path.join(os.path.dirname(inp), "dims.json"), encoding="utf-8"))
    addon_utils.enable("rigify", default_set=True, persistent=False)
    if metarig == "human":
        bpy.ops.object.armature_human_metarig_add()
    else:
        bpy.ops.object.armature_basic_human_metarig_add()
    meta = bpy.context.active_object
    jf = os.path.join(os.path.dirname(inp), "reference_joints.json")
    J = json.load(open(jf, encoding="utf-8")) if (os.path.exists(jf) and metarig == "human") else None
    fit_metarig(meta, mesh, fingers=(metarig == "human" and J is None))
    if J:
        fit_from_joints(meta, J)
    if metarig == "human":
        fit_face(meta, info)
        for sd in "LR":      # forearm / upper-arm twist: 3 segments
            meta.pose.bones["upper_arm." + sd].rigify_parameters.segments = 3
    bpy.ops.object.select_all(action="DESELECT")
    meta.select_set(True)
    bpy.context.view_layer.objects.active = meta
    meta.data.rigify_rig_basename = "RIG_Human"
    bpy.ops.pose.rigify_generate()
    rig = meta.data.rigify_target_rig
    rig.name = "RIG_Human"
    rig.data.name = "RIG_Human"
    meta.hide_set(True)
    bpy.ops.object.select_all(action="DESELECT")
    mesh.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    bpy.context.view_layer.objects.active = mesh
    for g in list(mesh.vertex_groups):
        b = rig.data.bones.get(g.name)
        if b is not None and not b.use_deform:
            mesh.vertex_groups.remove(g)
    bpy.ops.object.vertex_group_limit_total(group_select_mode="BONE_DEFORM", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="BONE_DEFORM", lock_active=False)
    if metarig == "human" and clean:
        clean_finger_weights(rig, mesh)
        smooth_thumb_web(rig, mesh)
    if smear:
        smear_fingers(mesh)
    if metarig == "human":
        add_def_eyes(rig)
        for sd, eo in eye_obs.items():
            bone = "DEF-eye." + sd
            (attach_eye if eyes == "parent" else skin_eye)(rig, eo, bone)
    if correctives and metarig == "human":
        add_correctives(rig, mesh)
    return rig, mesh


def make_noux(rig):
    for pb in rig.pose.bones:
        pb.custom_shape = None
        pb.color.palette = "DEFAULT"
        pb.bone.color.palette = "DEFAULT"
    for c in rig.data.collections_all:
        c.is_visible = True


def make_badweights(mesh, bone="DEF-spine.003"):
    vg = mesh.vertex_groups
    for g in list(vg):
        if g.name != bone:
            vg.remove(g)
    tgt = vg[bone]
    tgt.add(list(range(len(mesh.data.vertices))), 1.0, "REPLACE")


def export_game_skeleton(rig, mesh, fbx, extra=()):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = rig.data.edit_bones
    deform = {b.name for b in eb if b.use_deform}
    for b in list(eb):
        if b.name in deform:
            p = b.parent
            while p and p.name not in deform:
                p = p.parent
            if p != b.parent:
                b.use_connect = False
                b.parent = p
            b.bbone_segments = 1
    for b in list(eb):
        if b.name not in deform:
            eb.remove(b)
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in rig.pose.bones:
        for c in list(pb.constraints):
            pb.constraints.remove(c)
    rig.animation_data_clear()
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    mesh.select_set(True)
    for o in extra:
        o.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, object_types={"ARMATURE", "MESH"},
                             add_leaf_bones=False, bake_anim=False, use_armature_deform_only=True,
                             apply_unit_scale=True, mesh_smooth_type="FACE")


def main():
    mode, inp, out = _args()
    os.makedirs(out, exist_ok=True)
    if mode == "none":
        bpy.ops.wm.open_mainfile(filepath=inp)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "rig.blend"))
        print("REFERENCE none saved")
        return
    if mode.startswith("c_"):
        kw = {"c_good": {}, "c_nocorr": {"correctives": False}, "c_eyeskin": {"eyes": "skin"},
              "c_basic": {"metarig": "basic_human"}, "c_badfist": {"clean": False, "smear": True}}[mode]
        rig, mesh = build_c(inp, **kw)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "rig.blend"))
        print("REFERENCE", mode, "bones", len(rig.data.bones), "groups", len(mesh.vertex_groups),
              "shape_keys", len(mesh.data.shape_keys.key_blocks) if mesh.data.shape_keys else 0)
        export_game_skeleton(rig, mesh, os.path.join(out, "game_skeleton.fbx"),
                             extra=[o for o in bpy.data.objects if o.name in ("Eye.L", "Eye.R")])
        print("REFERENCE fbx written")
        return
    rig, mesh = build_good(inp)
    if mode == "noux":
        make_noux(rig)
    elif mode == "badweights":
        make_badweights(mesh)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "rig.blend"))
    print("REFERENCE", mode, "bones", len(rig.data.bones), "groups", len(mesh.vertex_groups))
    export_game_skeleton(rig, mesh, os.path.join(out, "game_skeleton.fbx"))
    print("REFERENCE fbx written")


main()
