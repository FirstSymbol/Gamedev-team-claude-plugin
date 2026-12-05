"""Rig bench grader for case C `realistic_human` (blender -b): everything grade_rig.py grades (imported, not copied) plus
fingers, twist, eyes, jaw and corrective shape keys.

Usage: blender -b --factory-startup --python-exit-code 1 --python grade_rig_c.py -- \
           --blend out/rig.blend [--fbx out/game_skeleton.fbx] --out score.json [--height 1.8283] [--rig RIG_Human]

total = sum(weight * group score). Weights (sum 1.0):
  structure 0.08  shared structure score 0.5 + five finger chains x 3 DEF segments per hand 0.3 + DEF jaw/eye bones 0.2
  ux 0.10, zero_rest 0.06, skin 0.10, deform 0.14, export 0.08   (shared groups of grade_rig.py; export = 0.7 shared +
                  0.3 Humanoid OPTIONAL bones Jaw, LeftEye, RightEye found by name in the FBX)
  twist 0.04      forearm DEF segments >= 3 (both arms) 0.45, upper arm >= 2 0.15, candy-wrapper ratio at roll 90 (deform) 0.40
  fist 0.10       STRICT fist test, left hand. The grader curls the finger controls (one per phalanx; Rigify master scale excluded)
                  to ABSOLUTE joint flexion MCP 85 / PIP 85 / DIP 50 deg (pad touches the palm; PIP 100 / DIP 70 sank the last
                  two phalanges through the palm - owner review 2026-12-02) (control rotation = target - rest flexion:
                  the relaxed A-pose hand is already ~30 deg flexed at the MCP, flexion is metacarpal vs phalanx), sign found by
                  fingertip travel; the THUMB pose is searched, not prescribed (thumb_curl): up to 4 rotations (CMC swing + flexion
                  about any local axis of thumb.01, then 02, 03), first by cheap bone-only forward kinematics against the curled
                  finger bones (random restarts), then the 6 best candidates are ranked on the deformed MESH.
                  Sub-scores: (0) no_sink_into_palm 0.10 share of middle + distal phalanx verts > 3 mm below the posed
                  palm surface, above rest (<= 2 % full, >= 15 % zero); (a) tip_to_palm 0.10 index..pinky tip bone to the palm-side surface (hand/palm-weighted verts
                  facing the palm normal; <= 1.5 cm full, >= 4 cm zero; 0 if the tip is on the back of the hand), (b) plane 0.10
                  lateral deviation of the tip from the plane (knuckle, rest finger axis, palm normal): <= 1 cm full, >= 3 cm
                  zero, (c) order_sep 0.20 = tip order along index->pinky (gap >= 0.6 of the knuckle gap) 0.15 + neighbour
                  phalanx axes >= 1 cm apart 0.15 + no new finger-to-finger mesh penetration 0.2 + cross-finger weight bleed
                  (verts with > 0.15 weight on another finger's bones; <= 3 % full, >= 20 % zero) 0.5, (d) thumb 0.20, measured on
                  the DEFORMED MESH (thumb_metrics / thumb_score): tip verts (nearest DEF segment at rest = thumb.03) lie on the
                  outer (palm-normal) side of the curled index + middle middle phalanges, median distance <= 1.5 cm (0.25, zero at
                  3 cm); the whole thumb is gathered into the fist, p90 distance of ALL thumb verts to the other hand verts
                  <= 2 cm (0.20, zero at 4 cm); IP flexion 20-60 deg +-10 (0.10); CMC opposition, thumb metacarpal swung >= 30 deg
                  vs rest toward the palm (0.15); web shards, share of faces around the thumb web (within 3 cm of the line thumb
                  MCP -> index knuckle) with area < 0.2 or > 5x rest or a flipped normal vs rest, <= 1 % full, >= 8 % zero
                  (0.15); stretched thumb-region edges (> 2.5x rest) <= 2 % full, >= 10 % zero (0.15). Gate -> 0: tip blob > 1 cm
                  past the lowest PIP joint along the hand axis, tip on the back side (< -5 mm), tip > 3 cm from the phalanges or
                  thumb p90 > 5 cm from the hand. (e) joint_ranges 0.10 absolute MCP 70-100 /
                  PIP 70-95 / DIP 35-65 (+-10 slack, 0 at 40 deg off), track 0.10 mesh follows finger DEF bones (median <= 4 mm),
                  knuckle_volume 0.10 hull vs rigid ideal (0.65 full, 0.40 zero)
  eyes 0.12       per separate eye object: attached to a bone (parent_type BONE on an eye bone; skinning does not count) 0.30,
                  an eye control rotates it ~20 deg (>= 17 full, <= 5 zero) 0.30, eye centre drift <= 0.5 mm 0.25 (needs
                  the rotation), eyeball does not poke into the lid proxy (head verts closer than 0.9 R) 0.15
  jaw 0.08        a jaw control rotated 20 deg: chin drops (>= 10 mm full, <= 4 zero) 0.55, skull above the eyes stays (<= 1 mm
                  full, >= 8 zero) 0.25, reachable through a control (not a DEF-bone fallback) 0.20
  correctives 0.10  shape keys for shoulder-raise and elbow-bend, both sides: exists with a delta >= 1 mm 0.3, driver targets a bone
                  of the right limb slot 0.3, the key value rises >= 0.2 when the pose is applied through the FK control 0.4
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
import grade_rig as G  # noqa: E402
import rigbench_lib as L  # noqa: E402

WEIGHTS = {"structure": 0.08, "ux": 0.10, "zero_rest": 0.06, "skin": 0.10, "deform": 0.14, "export": 0.08,
           "twist": 0.04, "fist": 0.10, "eyes": 0.12, "jaw": 0.08, "correctives": 0.10}
FINGERS = ("index", "middle", "ring", "pinky", "thumb")
# per-joint fist angles, degrees, one control per phalanx: index..pinky MCP 85 / PIP 85 / DIP 50 (see below). Thumb: 01 swings
# towards the palm (opposition), 02 / 03 flex; its local axis is rig dependent and is found by search (thumb_curl)
# 2026-12-02 owner review of the pro-rig fists: PIP 100 / DIP 65-70 over-bends the last two phalanges THROUGH the palm (meshes
# have no collision; flesh would stop them). Fist = the pad touches the palm, nothing passes through: PIP 85 / DIP 50.
CURL = {"thumb": (40, 40, 45), "default": (85, 85, 50)}
JOINT_RANGE = ((70, 100), (70, 95), (35, 65))           # MCP, PIP, DIP bend of a fist, degrees (index..pinky)
clip, ramp = G.clip, G.ramp


def up(v, zero, full):
    """0 at v <= zero, 1 at v >= full (higher is better)."""
    return clip((v - zero) / (full - zero))


def fkey(k):
    return "pinky" if k in ("pinkie", "little") else k


def head_landmarks(mesh):
    """Same landmarks as make_input.add_face, recomputed from the delivered mesh (top of the mesh)."""
    co, _, _, _ = L.eval_arrays(mesh)
    top = float(co[:, 2].max())
    if abs(top - 1.8283) < 0.01:                # old pistachio input (make_input.py --source pistachio)
        return top, top - 0.118, top - 0.2546      # top, eye z, chin z
    # MPFB input (and any other mesh): eye z = the separate eyeball objects (at rest), chin = lowest median-plane vertex of the
    # face front (y within 4 cm of the face-front line at eye height; same rule as make_input.mpfb_eyes)
    eyes = [bpy.data.objects.get("Eye." + s) for s in "LR"]
    ez = float(np.mean([o.matrix_world.translation.z for o in eyes])) if all(eyes) else top - 0.118
    fy = float(co[(abs(co[:, 0]) < 0.03) & (abs(co[:, 2] - ez) < 0.02)][:, 1].min())
    head = co[(co[:, 2] > top - 0.30) & (abs(co[:, 0]) < 0.03) & (co[:, 1] < fy + 0.04)]
    return top, ez, float(head[:, 2].min())


# ================================================================ structure
def grade_structure_c(rig, comp, warn):
    base = G.grade_structure(rig, comp, warn)
    defs = [b.name for b in rig.data.bones if L.kind(b) == "DEF"]
    cnt = {}
    for n in defs:
        fc = L.finger_chain(n)
        if fc:
            cnt[(fc[0], fkey(fc[1]))] = cnt.get((fc[0], fkey(fc[1])), 0) + 1
    segs = [min(1.0, cnt.get((sd, f), 0) / 3.0) for sd in "LR" for f in FINGERS]
    jaw = any(L.norm(n)[0].startswith("jaw") for n in defs)
    eyes = [any(L.norm(n)[0] == "eye" and L.norm(n)[1] == sd for n in defs) for sd in "LR"]
    face = (int(jaw) + sum(eyes)) / 3.0
    comp["structure"].update({"finger_segments": {f"{sd}.{f}": cnt.get((sd, f), 0) for sd in "LR" for f in FINGERS},
                              "def_jaw": jaw, "def_eyes": eyes})
    return 0.5 * base + 0.3 * float(np.mean(segs)) + 0.2 * face


# ================================================================ helpers on the posed mesh
def rest_data(rig, mesh, P):
    P.reset()
    co0, E, Tr, polys = L.eval_arrays(mesh)
    iw = np.array(rig.matrix_world.inverted())
    V0 = G.apply4(iw, co0)
    return co0, Tr, polys, iw, V0


def inside_idx(co, tris, polys, idx):
    try:
        bvh = BVHTree.FromPolygons(co.tolist(), polys)
    except Exception:
        return 0
    nrm = G.vertex_normals(co, tris)
    c = 0
    for i in idx:
        d = Vector(nrm[i])
        loc, hn, _, _ = bvh.ray_cast(Vector(co[i] + nrm[i] * 1e-3), d)
        if loc is not None and hn.dot(d) > 0:
            c += 1
    return c


# ================================================================ fist
def finger_controls(rig, side):
    out = {}
    for pb in rig.pose.bones:
        if L.kind(pb.bone) != "CTRL":
            continue
        fc = L.finger_chain(pb.name)
        if not fc or fc[0] != side:
            continue
        nums = L.norm(pb.name)[2]
        if not nums or len(nums) > 1 or len(nums[0]) > 2 or "master" in pb.name.lower():
            continue        # skips Rigify's f_index.01_master.L (whole-finger curl by scale) and the .001 extras
        out.setdefault(fkey(fc[1]), []).append((int(nums[0]), pb))
    return {k: [pb for _, pb in sorted(v, key=lambda t: t[0])] for k, v in out.items()}


def finger_defs(rig, side):
    out = {}
    for pb in rig.pose.bones:
        fc = L.finger_chain(pb.name)
        if L.kind(pb.bone) == "DEF" and fc and fc[0] == side:
            nums = L.norm(pb.name)[2]
            out.setdefault(fkey(fc[1]), []).append((int(nums[0]) if nums else 0, pb))
    return {k: [pb for _, pb in sorted(v, key=lambda t: t[0])] for k, v in out.items()}


def palm_normal(rig, hand, defs):
    """Palm normal = (mean finger axis, knuckle -> tip at rest) x (index -> pinky knuckle), oriented towards the
    body midline (hanging A-pose hand, palm faces the thigh). Tip-to-wrist distance cannot tell a curl from a
    backward hyperextension (both shorten it); the palm side can."""
    mw = rig.matrix_world
    h = mw @ hand.head
    mcp = {k: mw @ v[0].head for k, v in defs.items()}
    if not all(k in mcp for k in ("index", "middle", "pinky")):
        return Vector((-1.0 if h.x > 0 else 1.0, 0.0, 0.0))
    # the finger axes (knuckle -> tip, rest) give the palm plane even when the wrist is bent: the A-pose hand axis is ~45 deg off
    # the hanging fingers, so wrist -> knuckle would tilt the normal by the same angle
    ax = sum(((mw @ v[-1].tail - mw @ v[0].head).normalized() for k, v in defs.items() if k in mcp and k != "thumb"), Vector())
    n = ax.normalized().cross(mcp["pinky"] - mcp["index"]).normalized()
    return n if n.x * -h.x > 0 else -n


def apply_fist(rig, sides, P):
    """Pose the given hands ("L", "LR") into the grader's fist (used by make_capture_c.py: the evidence shows what is graded)."""
    plan = []
    for sd in sides:
        sign = fist_sign(rig, sd, P)[0]
        ctrls, defs = finger_controls(rig, sd), finger_defs(rig, sd)
        am = finger_amounts(rig, P, sd)
        plan.append((ctrls, sign, thumb_curl(rig, P, ctrls, defs, sign, am), am))
    P.reset()
    for ctrls, sign, axes, am in plan:
        curl_fingers(P, ctrls, sign, axes, reset=False, amounts=am)


def abs_flex(rig, defs, k, hand):
    """Absolute flexion of the three joints of a finger (degrees, 0 = straight): MCP = metacarpal direction vs proximal
    phalanx, PIP / DIP = consecutive phalanges. Metacarpal = the DEF palm bone that ends at the knuckle (fallback: wrist ->
    knuckle). Rest hands are not straight (the relaxed A-pose hand already has the fingers ~45 deg flexed at the MCP)."""
    mw = rig.matrix_world
    d = [(mw @ b.tail - mw @ b.head).normalized() for b in defs[k][:3]]
    knuckle = mw @ defs[k][0].head
    best = None
    for pb in rig.pose.bones:
        if L.kind(pb.bone) == "DEF" and re.search(r"palm|metacarp", pb.name, re.I) and L.norm(pb.name)[1] == L.norm(defs[k][0].name)[1]:
            dd = (mw @ pb.tail - knuckle).length
            if dd < 0.03 and (best is None or dd < best[0]):
                best = (dd, (mw @ pb.tail - mw @ pb.head).normalized())
    meta = best[1] if best else (knuckle - mw @ hand.head).normalized()
    return [math.degrees(meta.angle(d[0], 0.0)), math.degrees(d[0].angle(d[1], 0.0)), math.degrees(d[1].angle(d[2], 0.0))]


def finger_amounts(rig, P, side):
    """Control rotation per joint that reaches the ABSOLUTE fist angles of CURL (target - rest flexion), index..pinky."""
    P.reset()
    defs = finger_defs(rig, side)
    hand = P.deform_bone("hand", side)
    out = {}
    for k, v in defs.items():
        if k != "thumb" and len(v) >= 3:
            out[k] = [max(0.0, t - r) for t, r in zip(CURL["default"], abs_flex(rig, defs, k, hand))]
    return out


def curl_fingers(P, ctrls, sign, thumb_ax=None, reset=True, amounts=None):
    """Curl index..pinky about the control's local X (sign from fist_sign) by `amounts` (finger_amounts; default CURL as plain
    rotations). Thumb: thumb_ax = [(axis 0..2, sign)] per joint (from thumb_curl); None = same local X as the fingers (only
    used while the sign / axes are being determined)."""
    if reset:
        P.reset()
    for k, seq in ctrls.items():
        if k == "thumb" and thumb_ax:
            curl_fingers_thumb_only(P, seq, thumb_ax)
            continue
        for i, (pb, dg) in enumerate(zip(seq, (amounts or {}).get(k) or CURL.get(k, CURL["default"]))):
            L.update()
            v = [0.0, 0.0, 0.0]
            v[0] = 1.0
            P.rotate(pb, pb.matrix.to_3x3() @ Vector(v), sign * dg)
    L.update()


def thumb_curl(rig, P, ctrls, defs, sign, amounts=None, mesh=None, ctx=None):
    """Thumb joints have no common local axis in Rigify (the CMC / opposition axis is rolled differently from the finger
    hinge). Greedy search per joint over local axis x sign x {30, 60, 90} deg: keep the one that brings the thumb tip closest to the middle
    phalanx of the curled middle finger (where a fist holds the thumb). -> [(axis, sign)] per thumb control."""
    if "thumb" not in ctrls or "middle" not in defs or len(defs["middle"]) < 2 or "index" not in defs or len(defs["thumb"]) < 3:
        return None
    ctx = ctx or thumb_context(rig, mesh or L.skinned_meshes(rig)[0], P, defs, fist_sign(rig, "L", P)[1])
    others = {k: v for k, v in ctrls.items() if k != "thumb"}
    nt = len(ctrls["thumb"])
    # slots, in order: 01 swing (CMC), 01 flexion (CMC), 02 (MCP), 03 (IP). A slot = (control, local axis, sign, degrees); 0 deg = unused
    ci = [0, 0, min(1, nt - 1), min(2, nt - 1)]
    degs = [(0, 25, 45, 65, 85), (0, 25, 45, 65, 85), (0, 20, 40, 60), (0, 20, 40, 55)]
    degs = [tuple(range(0, 91, 15))] * 2 + [tuple(range(0, 76, 15))] * 2
    # stage 1: cheap numpy forward kinematics of the thumb chain against the curled finger bones (random-restart coordinate descent)
    curl_fingers(P, others, sign, amounts=amounts)
    px = thumb_proxy(rig, ctrls, defs, ctx)
    rng = np.random.default_rng(0)
    found = {}
    for _ in range(40):
        cur = [(ci[i], int(rng.integers(3)), int(rng.choice((1, -1))), int(rng.choice(degs[i]))) for i in range(4)]
        best = px(cur)
        for _ in range(3):
            for i in range(4):
                for ax in range(3):
                    for sg in (1, -1):
                        for dg in degs[i]:
                            c = (ci[i], ax, sg, dg)
                            t = px(cur[:i] + [c] + cur[i + 1:])
                            if t < best - 1e-6:
                                best, cur = t, cur[:i] + [c] + cur[i + 1:]
        found[tuple(cur)] = best
    top = sorted(found.items(), key=lambda kv: kv[1])[:6]

    def cost(slots):
        curl_fingers(P, others, sign, amounts=amounts)
        curl_fingers_thumb_only(P, ctrls["thumb"], [s for s in slots if s[3]])
        tm = thumb_metrics(rig, mesh_of(ctx), ctx, web=True)
        return tm["cost"] + 0.3 * tm["web_bad_frac"]          # crumpled web faces rank candidates too
    # stage 2: the proxy only knows bones; the DEFORMED mesh decides between its best candidates
    best_s = min(top, key=lambda kv: cost(list(kv[0])))[0]
    return [s for s in best_s if s[3]]


def thumb_proxy(rig, ctrls, defs, ctx):
    """Bone-only cost of a thumb pose (fast): thumb chain by forward kinematics (rotations about the CURRENT local axis of a control,
    pivot = its head, applied to it and everything below) against the curled index..pinky DEF bones as capsules. Wants: tip bone near
    the index / middle middle phalanx, joints > 1.7 cm from every finger bone (no penetration) and < 3.5 cm (gathered), tip on the
    palm-normal side, not past the lowest PIP, IP 20-60, MCP <= 70, CMC swing >= 30 deg."""
    mw = rig.matrix_world
    seq = ctrls["thumb"]
    F0 = [np.array((mw.to_3x3() @ pb.matrix.to_3x3())) for pb in seq]
    H0 = [np.array((mw @ pb.head)[:]) for pb in seq] + [np.array((mw @ seq[-1].tail)[:])]
    segs = [(np.array((mw @ b.head)[:]), np.array((mw @ b.tail)[:])) for k in ("index", "middle", "ring", "pinky") if k in defs for b in defs[k][:3]]
    A, B = np.array([s[0] for s in segs]), np.array([s[1] for s in segs])
    AB = B - A
    ll = np.maximum((AB * AB).sum(1), 1e-12)
    mids = [i for i, (k, j) in enumerate((k, j) for k in ("index", "middle", "ring", "pinky") if k in defs for j in range(3)) if j == 1 and k in ("index", "middle")]
    n, ax_h, pipl = np.array(ctx["n_palm"][:]), ctx["axis"], max(float(A[i] @ ctx["axis"]) for i in mids)
    midc = (A[mids] + B[mids]).mean(0) / 2

    def dseg(p):
        t = np.clip(((p[:, None, :] - A[None]) * AB[None]).sum(2) / ll[None], 0, 1)
        return np.linalg.norm(p[:, None, :] - (A[None] + t[..., None] * AB[None]), axis=2)       # points x segments

    def rot(axis, deg):
        a = axis / np.linalg.norm(axis)
        th = math.radians(deg)
        K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
        return np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K

    def cost(slots):
        H, F = [h.copy() for h in H0], [f.copy() for f in F0]
        for ci, ax, sg, dg in slots:
            if not dg:
                continue
            R = rot(F[ci][:, ax], sg * dg)
            p = H[ci].copy()
            for j in range(ci, len(H)):
                H[j] = p + R @ (H[j] - p)
            for j in range(ci, len(F)):
                F[j] = R @ F[j]
        H = np.array(H)
        d = [(H[i + 1] - H[i]) for i in range(3)]
        un = lambda v: v / max(np.linalg.norm(v), 1e-9)
        ang = lambda u, v: math.degrees(math.acos(float(np.clip(un(u) @ un(v), -1, 1))))
        d0 = np.array(ctx["dir0"][:])
        cmc, ip, mcp = ang(d[0], d0), ang(d[1], d[2]), ang(d[0], d[1])
        samp = np.array([H[0], H[1], H[2], H[3], (H[0] + H[1]) / 2, (H[1] + H[2]) / 2, (H[2] + H[3]) / 2])
        D = dseg(samp)
        dm = D.min(1)
        tip_d = D[3, mids].min()
        c = tip_d + 2.0 * np.maximum(0.0, 0.017 - dm[1:]).sum() + 0.5 * np.maximum(0.0, dm[1:] - 0.035).sum() \
            + 0.5 * max(0.0, float((H[3] - midc) @ n) * -1 + 0.005) + 2.0 * max(0.0, float(H[3] @ ax_h) - pipl)
        c += 0.001 * (max(0, 20 - ip) + max(0, ip - 60) + max(0, mcp - 70) + max(0, 30 - cmc) + max(0, cmc - 75)) + (0.01 if float((un(d[0]) - d0) @ n) <= 0 else 0.0)
        return float(c)
    return cost


def thumb_score(tm):
    """0..1 from thumb_metrics (fist pose). Gate: a thumb hanging past the fist (tip blob > 1 cm below the lowest PIP joint along
    the hand axis), on the wrong side of the phalanges (outer < -5 mm) or > 3 cm from the index / middle middle phalanges scores 0.
    Else (weights in the module docstring): contact 0.25, whole thumb gathered (p90 to hand) 0.20, IP flexion 0.10, CMC opposition 0.15,
    web shard faces 0.15, stretched edges 0.15. Also 0 when the thumb p90 is > 5 cm from the hand."""
    if tm["below_m"] > 0.01 or tm["outer_m"] < -0.005 or tm["contact_m"] > 0.03:
        return 0.0
    ip = tm["ip_deg"]
    s_ip = 1.0 if 10 <= ip <= 70 else clip(1 - (10 - ip) / 20.0 if ip < 10 else 1 - (ip - 70) / 20.0)
    s_cmc = up(tm["cmc_deg"], 15, 30) if tm["cmc_toward"] else 0.0
    if tm["away_p90_m"] > 0.05:
        return 0.0
    return 0.25 * ramp(tm["contact_m"], 0.015, 0.03) + 0.20 * ramp(tm["away_p90_m"], 0.02, 0.04) + 0.10 * s_ip + 0.15 * s_cmc \
        + 0.15 * ramp(tm.get("web_bad_frac", 1.0), 0.01, 0.08) + 0.15 * ramp(tm["stretch_frac"], 0.02, 0.10)


def mesh_of(ctx):
    return ctx["mesh"]


def thumb_context(rig, mesh, P, defs, n_palm):
    """Rest-pose data for the thumb test (everything from the MESH and the DEF bones, no weights are read): vertex sets by nearest
    DEF segment at rest (thumb tip segment, index / middle middle phalanges), the web faces (within 3 cm of the line thumb MCP ->
    index knuckle) with their rest area / normal, the rest thumb metacarpal direction."""
    P.reset()
    mw = rig.matrix_world
    co0, E0, tris0, polys = L.eval_arrays(mesh)
    V0 = G.apply4(np.array(rig.matrix_world.inverted()), co0)
    names, near, tpar, dist = G.seg_assign(rig, V0)
    nm = lambda b: names.index(b.name) if b.name in names else -1
    tipseg, iseg, mseg = nm(defs["thumb"][2]), nm(defs["index"][1]), nm(defs["middle"][1])
    tip = np.nonzero((near == tipseg) & (dist < 0.03))[0]
    mid = np.nonzero(((near == iseg) | (near == mseg)) & (dist < 0.03) & (tpar > 0.1))[0]
    a, b = mw @ defs["thumb"][0].tail, mw @ defs["index"][0].head
    ab = b - a
    t = np.clip(((co0 - np.array(a[:])) @ np.array(ab[:])) / max(ab.length_squared, 1e-9), 0, 1)
    dseg = np.linalg.norm(co0 - (np.array(a[:]) + t[:, None] * np.array(ab[:])), axis=1)
    web_v = dseg < 0.03
    web_f = [i for i, p in enumerate(polys) if any(web_v[j] for j in p)]
    axis = sum(((mw @ defs[k][2].tail - mw @ defs[k][0].head).normalized() for k in ("index", "middle", "ring", "pinky") if k in defs and len(defs[k]) >= 3), Vector())
    ctx = {"axis": np.array(axis.normalized()[:]), "n_palm": n_palm, "mesh": mesh, "tip": tip, "mid": mid, "polys": polys, "web_f": web_f, "co0": co0,
           "dir0": (mw @ defs["thumb"][0].tail - mw @ defs["thumb"][0].head).normalized(),
           "defs": defs, "mw": mw}
    ctx["area0"], ctx["nrm0"] = face_area_normals(co0, [polys[i] for i in web_f])
    # thumb region = web + verts nearest to a thumb segment; its edges must not stretch (a thin strand between hand and tip)
    tsegs = [nm(b) for b in defs["thumb"][:3]]
    reg = web_v | (np.isin(near, tsegs) & (dist < 0.03))
    ctx["thumbv"] = np.nonzero(np.isin(near, tsegs) & (dist < 0.03))[0]
    hseg = [i for i, n in enumerate(names) if L.norm(n)[1] == "L" and ((L.finger_chain(n) and fkey(L.finger_chain(n)[1]) != "thumb") or re.search(r"palm|hand", n, re.I))]
    ctx["handv"] = np.nonzero(np.isin(near, hseg) & (dist < 0.03))[0]
    ctx["edges"] = E0[reg[E0[:, 0]] & reg[E0[:, 1]]]
    ctx["len0"] = np.linalg.norm(co0[ctx["edges"][:, 0]] - co0[ctx["edges"][:, 1]], axis=1)
    return ctx


def face_area_normals(co, polys):
    """Area and unit normal per polygon (fan triangulation, Newell sum)."""
    ar, nr = np.zeros(len(polys)), np.zeros((len(polys), 3))
    for k, p in enumerate(polys):
        v = co[list(p)]
        s = np.zeros(3)
        for i in range(1, len(p) - 1):
            s += np.cross(v[i] - v[0], v[i + 1] - v[0])
        ln = float(np.linalg.norm(s))
        ar[k] = 0.5 * ln
        nr[k] = s / ln if ln > 1e-14 else 0.0
    return ar, nr


def thumb_metrics(rig, mesh, ctx, web=False):
    """Thumb in the current (fist) pose, measured on the DEFORMED mesh. Returns contact_m (median, over thumb tip verts,
    of the distance to the nearest index / middle middle-phalanx vertex), outer (tip side of the curled phalanges along the palm
    normal, m), below_m (how far the tip blob hangs past the lowest PIP joint along the hand axis, m), ip_deg, cmc_deg (angle of the
    thumb metacarpal vs rest), cmc_toward (metacarpal swung toward the palm normal) and cost for the axis search."""
    mw, defs = ctx["mw"], ctx["defs"]
    co, _, _, _ = L.eval_arrays(mesh)
    tp, mp = co[ctx["tip"]], co[ctx["mid"]]
    if len(tp) == 0 or len(mp) == 0:
        return {"cost": 1.0, "contact_m": 1.0, "outer_m": -1.0, "below_m": 1.0, "ip_deg": 0.0, "mcp_deg": 0.0, "stretch_frac": 1.0, "cmc_deg": 0.0, "cmc_toward": False, "web_bad_frac": 1.0}
    dm = np.sqrt(((tp[:, None, :] - mp[None, :, :]) ** 2).sum(2)).min(1)
    contact = float(np.percentile(dm, 50))          # median: a few stray verts touching must not pass a thumb that sticks out
    near_tip = tp[dm <= max(contact, 0.012) + 0.005]
    c, cm = near_tip.mean(0), mp.mean(0)
    ax = ctx["axis"]                  # hand axis at rest (mean knuckle -> tip of the four fingers; points down in the hanging A-pose)
    pip_low = max(float(np.array((mw @ defs[k][1].head)[:]) @ ax) for k in ("index", "middle") if k in defs)
    tip_proj = float(tp.mean(0) @ ax)
    d = [(mw @ b.tail - mw @ b.head).normalized() for b in defs["thumb"][:3]]
    ip = math.degrees(d[1].angle(d[2], 0.0))
    mcp = math.degrees(d[0].angle(d[1], 0.0))
    cmc = math.degrees(d[0].angle(ctx["dir0"], 0.0))
    npl = ctx["n_palm"]
    toward = bool((d[0] - ctx["dir0"]).dot(npl) > 0)
    outer = float((c - cm) @ np.array(npl[:]))
    below = tip_proj - pip_low
    # whole thumb gathered into the fist: 90th percentile over ALL thumb verts of the distance to the nearest non-thumb hand vertex
    th, hd = co[ctx["thumbv"]], co[ctx["handv"]]
    away = float(np.percentile(np.sqrt(((th[:, None, :] - hd[None, :, :]) ** 2).sum(2)).min(1), 90)) if len(th) and len(hd) else 1.0
    e = ctx["edges"]
    ln = np.linalg.norm(co[e[:, 0]] - co[e[:, 1]], axis=1)
    stretch = float(np.mean(ln > 2.5 * np.maximum(ctx["len0"], 1e-4)))
    cost = contact + 0.5 * away + 0.5 * stretch + 0.001 * (max(0.0, mcp - 70) + max(0.0, cmc - 75)) + 2.0 * max(0.0, below) + 0.001 * (max(0.0, 20 - ip) + max(0.0, ip - 60) + max(0.0, 30 - cmc)) \
        + (0.0 if toward else 0.01) + (0.02 if outer < 0 else 0.0)
    out = {"cost": cost, "contact_m": contact, "outer_m": outer, "below_m": below, "ip_deg": ip, "mcp_deg": mcp, "cmc_deg": cmc, "cmc_toward": toward, "stretch_frac": stretch, "away_p90_m": away}
    if web:
        idx = ctx["web_f"]
        ar, nr = face_area_normals(co, [ctx["polys"][i] for i in idx])
        ratio = ar / np.maximum(ctx["area0"], 1e-9)
        flipped = (nr * ctx["nrm0"]).sum(1) < 0
        bad = (ratio < 0.2) | (ratio > 5.0) | flipped
        out.update({"web_faces": len(idx), "web_bad": int(bad.sum()), "web_bad_frac": float(bad.mean()) if len(idx) else 0.0,
                    "web_flipped": int(flipped.sum()), "web_tiny": int((ratio < 0.2).sum())})
    return out


def curl_fingers_thumb_only(P, seq, axes):
    """axes = [(control index 0..2, local axis 0..2, sign, degrees)]: rotations applied in order, each about the control's CURRENT
    local axis (the CMC joint takes two, flexion + swing, a saddle joint)."""
    for ci, ax, sg, dg in axes:
        pb = seq[ci]
        L.update()
        v = [0.0, 0.0, 0.0]
        v[ax] = 1.0
        P.rotate(pb, pb.matrix.to_3x3() @ Vector(v), sg * dg)
    L.update()


def seg_dist(p, a, b):
    """Distance from point p to segment a-b (Vectors)."""
    ab = b - a
    t = 0.0 if ab.length_squared < 1e-12 else max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return float((p - (a + ab * t)).length)


def seg_seg_dist(a0, a1, b0, b1, steps=8):
    """Approximate minimum distance between two segments (sampled)."""
    pa = [a0.lerp(a1, i / steps) for i in range(steps + 1)]
    return min(seg_dist(p, b0, b1) for p in pa)


def palm_moves(rig, defs, tips0, n):
    """Per finger (thumb excluded): where the curled fingertip sits relative to its own knuckle along the palm normal,
    metres (> 0 = palm side = a fist; < 0 = bent over the back of the hand). Rest fingers already hang off the hand
    axis, so displacement from the rest tip mixes in the axial retraction and cannot be used."""
    mw = rig.matrix_world
    return {k: float((mw @ v[-1].tail - mw @ v[0].head).dot(n)) for k, v in defs.items() if k != "thumb"}


def fist_sign(rig, side, P=None):
    """+1 / -1: the control rotation sign that curls the fingers INTO the palm (by fingertip travel to the palm side)."""
    P = P or G.Posing(rig)
    ctrls, defs = finger_controls(rig, side), finger_defs(rig, side)
    hand = P.deform_bone("hand", side)
    P.reset()
    L.update()
    n = palm_normal(rig, hand, defs)
    tips0 = {k: rig.matrix_world @ v[-1].tail for k, v in defs.items()}
    tot = {}
    for s in (1, -1):
        curl_fingers(P, ctrls, s)
        tot[s] = sum(palm_moves(rig, defs, tips0, n).values())
    P.reset()
    return (1 if tot[1] >= tot[-1] else -1), n, tips0


def grade_fist(rig, mesh, comp, warn):
    P = G.Posing(rig)
    co0, Tr, polys, iw, V0 = rest_data(rig, mesh, P)
    ctrls, defs = finger_controls(rig, "L"), finger_defs(rig, "L")
    hand = P.deform_bone("hand", "L")
    info = {"controls": {k: [p.name for p in v] for k, v in ctrls.items()}, "def_chains": {k: len(v) for k, v in defs.items()}}
    comp["fist"] = info
    if hand is None or not defs:
        info["error"] = "no hand / finger DEF bones"
        return 0.0
    if not ctrls:
        info["error"] = "no finger controls: DEF-bone fallback is not accepted"
        return 0.0
    mw = rig.matrix_world
    four = [k for k in ("index", "middle", "ring", "pinky") if k in defs and len(defs[k]) >= 3]
    if len(four) < 3:
        info["error"] = "need >= 3 fingers with 3 DEF segments"
        return 0.0
    P.reset()
    sign, n_palm, tips0 = fist_sign(rig, "L", P)
    info["curl_sign"] = sign
    # rest geometry (world): knuckle, finger axis (knuckle -> tip), phalanx directions
    P.reset()
    K0 = {k: mw @ defs[k][0].head for k in four}
    axis0 = {k: (mw @ defs[k][-1].tail - K0[k]).normalized() for k in four}
    dirs0 = {k: [(mw @ b.tail - mw @ b.head).normalized() for b in defs[k][:3]] for k in four}
    mcp_mid = {k: K0[k] for k in four}
    u_ax = (mcp_mid[four[-1]] - mcp_mid[four[0]]).normalized()          # index -> pinky
    gap0 = [(mcp_mid[four[i + 1]] - mcp_mid[four[i]]).dot(u_ax) for i in range(len(four) - 1)]
    # palm surface: hand / palm DEF-weighted verts on the palm side (rest normal faces the palm normal)
    co_r, _, tris_r, _ = L.eval_arrays(mesh)
    nrm_r = G.vertex_normals(co_r, tris_r)
    gn = {g.index: g.name for g in mesh.vertex_groups}
    pw = np.zeros(len(mesh.data.vertices))
    for v in mesh.data.vertices:
        for g in v.groups:
            nm = gn.get(g.group, "")
            if re.match(r"^def[-_.]", nm, re.I) and re.search(r"hand|palm", nm, re.I) and L.norm(nm)[1] == "L":
                pw[v.index] += g.weight
    # palm surface = verts of the palm side (normal faces the palm normal) mainly weighted to the hand / palm DEF bones and
    # nearest to one of them (geometry check, so a weight-less palm does not count as "no surface")
    inv = np.array(rig.matrix_world.inverted())
    pn, pnear, _, _ = G.seg_assign(rig, G.apply4(inv, co_r))
    nearp = np.array([bool(re.search(r"hand|palm", pn[i], re.I)) and L.norm(pn[i])[1] == "L" for i in pnear])
    palm_idx = np.nonzero((pw > 0.05) & nearp & (nrm_r @ np.array(n_palm[:]) > 0.0))[0]
    pset = set(palm_idx.tolist())
    palm_tris = [t for t in tris_r.tolist() if t[0] in pset and t[1] in pset and t[2] in pset]
    info["palm_verts"] = int(len(palm_idx))
    info["palm_tris"] = len(palm_tris)
    amounts = finger_amounts(rig, P, "L")
    flex0 = {k: [round(x, 1) for x in abs_flex(rig, defs, k, hand)] for k in four}
    tctx = thumb_context(rig, mesh, P, defs, n_palm) if "thumb" in defs and len(defs["thumb"]) >= 3 and "index" in defs and "middle" in defs else None
    curl_axes = thumb_curl(rig, P, ctrls, defs, sign, amounts, mesh=mesh, ctx=tctx)
    info["thumb_axes"] = curl_axes
    info["rest_flexion_deg"] = flex0
    info["control_deg"] = {k: [round(x, 1) for x in v] for k, v in amounts.items()}
    curl_fingers(P, ctrls, sign, curl_axes, amounts=amounts)
    co, _, _, _ = L.eval_arrays(mesh)
    toward = palm_moves(rig, defs, tips0, n_palm)
    # (a) tip -> palm surface distance (tip bone tail to the nearest palm-side vertex) and (b) plane deviation
    tips = {k: mw @ defs[k][-1].tail for k in four}
    d_palm, dev, side_palm = {}, {}, {}
    pbvh = BVHTree.FromPolygons(co[:, :].tolist(), palm_tris) if palm_tris else None
    for k in four:
        loc, nn, _, dd = pbvh.find_nearest(tips[k]) if pbvh else (None, None, None, 1.0)
        d_palm[k] = float(dd) if loc is not None else 1.0
        side_palm[k] = round(float((tips[k] - loc).dot(n_palm)), 4) if loc is not None else None   # > 0 outside the palm, < 0 inside the hand
        lat = axis0[k].cross(n_palm).normalized()
        dev[k] = abs(float((tips[k] - mw @ defs[k][0].head).dot(lat)))
    # a finger bent backwards (tip to the back of the hand) is not a fist whatever its distance
    s_palm = [ramp(d_palm[k], 0.015, 0.04) if toward.get(k, 0.0) > 0.0 else 0.0 for k in four]
    s_plane = [ramp(dev[k], 0.01, 0.03) for k in four]
    # (c) order / separation: tip gaps along index -> pinky vs knuckle gaps; phalanx axes of neighbours keep >= 1 cm
    tg = [(tips[four[i + 1]] - tips[four[i]]).dot(u_ax) for i in range(len(four) - 1)]
    s_order = [up(tg[i] / max(gap0[i], 1e-4), 0.2, 0.6) for i in range(len(tg))]
    sep = []
    for i in range(len(four) - 1):
        a, b = defs[four[i]], defs[four[i + 1]]
        sep.append(min(seg_seg_dist(mw @ p.head, mw @ p.tail, mw @ q.head, mw @ q.tail) for p in a[:3] for q in b[:3]))
    s_sep = [up(d, 0.004, 0.010) for d in sep]
    # (d) thumb across / beside the curled index-middle: tip within 3 cm of the middle finger's middle phalanx
    d_thumb = None
    s_thumb = 0.0
    tm = None
    if tctx is not None and curl_axes:
        mid = defs["middle"][1]
        d_thumb = seg_dist(mw @ defs["thumb"][-1].tail, mw @ mid.head, mw @ mid.tail)
        tm = thumb_metrics(rig, mesh, tctx, web=True)
        s_thumb = thumb_score(tm)
    # (e) absolute joint flexion (metacarpal / phalanx directions, 0 = straight) vs anatomical ranges, +-10 deg slack, 0 at 40 deg off
    jb = {}
    s_joint = []
    for k in four:
        ang = abs_flex(rig, defs, k, hand)
        jb[k] = [round(x, 1) for x in ang]
        for x, (lo, hi) in zip(ang, JOINT_RANGE):
            s_joint.append(1.0 if lo - 10 <= x <= hi + 10 else clip(1 - (lo - 10 - x) / 30.0 if x < lo - 10 else 1 - (x - hi - 10) / 30.0))
    s_bend = s_joint
    # mesh follows the finger DEF bones
    names, near, tpar, dist = G.seg_assign(rig, V0)
    Ts = {n: G.bone_T(rig, n) for n in names}
    act = G.apply4(iw, co)
    errs = []
    fnames = [pb.name for v in defs.values() for pb in v]
    for n in fnames:
        if n not in names:
            continue
        m = (near == names.index(n)) & (tpar > 0.25) & (tpar < 0.75) & (dist < 0.025)
        if m.sum():
            errs.append(np.linalg.norm(G.apply4(Ts[n], V0[m]) - act[m], axis=1))
    track = float(np.median(np.concatenate(errs))) if errs else 0.05
    s_track = ramp(track, 0.004, 0.015)
    # (f) fingers must not pass THROUGH the palm: vertices of the middle + distal phalanges (index..pinky) lying more than
    # 3 mm below the posed palm-side surface (signed along the palm normal, nearest palm vertex within 3 cm), above the rest
    # baseline. The owner rejected fists whose last two phalanges sank into the palm.
    distal_names = {pb.name for k in four for pb in defs[k][1:]}
    dv = np.array([i for i in range(len(V0)) if names[near[i]] in distal_names and dist[i] < 0.025], dtype=int)

    def sunk_frac(cc):
        if not palm_tris or not len(dv):
            return 0.0
        bvh = BVHTree.FromPolygons(cc.tolist(), palm_tris)
        n_in = 0
        for i in dv:
            loc, _, _, dd = bvh.find_nearest(Vector(cc[i]))
            if loc is not None and dd < 0.03 and (Vector(cc[i]) - loc).dot(n_palm) < -0.003:
                n_in += 1
        return n_in / len(dv)
    sunk_fist = sunk_frac(co)
    # finger-to-finger interpenetration proxy: a finger vertex lying inside the mesh whose enclosing surface belongs to
    # ANOTHER finger (finger-to-palm contact in a fist is fine), above the rest baseline
    hand_names = set(fnames) | {hand.name}
    owner = {pb.name: k for k, v in defs.items() for pb in v}
    lab = np.array([owner.get(names[i], "") if dist[i] < 0.05 else "" for i in near])
    idx = np.nonzero(lab != "")[0]
    nv = np.array([len(p) for p in polys])
    poly_lab = [max(set(lab[list(p)]), key=list(lab[list(p)]).count) for p in polys]

    def cross_inside(cc):
        bvh = BVHTree.FromPolygons(cc.tolist(), polys)
        nrm = G.vertex_normals(cc, Tr)
        n = 0
        for i in idx:
            d = Vector(nrm[i])
            loc, hn, pi, _ = bvh.ray_cast(Vector(cc[i] + nrm[i] * 1e-3), d)
            if loc is not None and hn.dot(d) > 0 and poly_lab[pi] not in ("", lab[i]):
                n += 1
        return n
    # cross-finger weight bleed: vertices whose nearest finger bone is finger A but carry > 0.15 weight on other fingers' bones
    fing = list(FINGERS)
    W = np.zeros((len(mesh.data.vertices), len(fing)))
    for v in mesh.data.vertices:
        for g in v.groups:
            fc = L.finger_chain(gn.get(g.group, ""))
            if fc and fc[0] == "L" and fkey(fc[1]) in fing:
                W[v.index, fing.index(fkey(fc[1]))] += g.weight
    own = np.array([fing.index(lab[i]) if lab[i] in fing else 0 for i in range(len(lab))])
    other = W[:, :4].sum(1) - W[np.arange(len(W)), np.minimum(own, 3)] * (own < 4)      # thumb web is a legitimate shared area
    four_idx = np.array([i for i in idx if lab[i] in fing[:4]], dtype=int)
    bleed = float(np.mean(other[four_idx] > 0.15)) if len(four_idx) else 0.0
    s_bleed = ramp(bleed, 0.03, 0.20)
    ins_f = cross_inside(co)
    P.reset()
    co_r, _, _, _ = L.eval_arrays(mesh)
    ins_r = cross_inside(co_r)
    sunk = max(0.0, sunk_fist - sunk_frac(co_r))
    s_sunk = ramp(sunk, 0.02, 0.15)
    pen = max(0, ins_f - ins_r) / max(1, len(idx))
    s_pen = ramp(pen, 0.02, 0.15)       # fingers start touching; auto weights leave a few % finger-to-finger overlap
    # knuckle volume: hull of the verts around the four MCP joints vs the rigid ideal
    mcp = [np.array(v[0].bone.head_local[:]) for k, v in defs.items() if k != "thumb"]
    km = np.min([np.linalg.norm(V0 - j, axis=1) for j in mcp], axis=0) <= 0.03
    s_vol, ratio = 0.0, None
    if km.sum() >= 8:
        ideal = np.stack([G.apply4(Ts[names[near[i]]], V0[i:i + 1])[0] for i in np.nonzero(km)[0]])
        va, vi = L.hull_volume(act[km]), L.hull_volume(ideal)
        ratio = va / vi if vi > 1e-9 else 0.0
        s_vol = clip((ratio - 0.40) / 0.25) * (1.0 if ratio <= 1.25 else clip(1 - (ratio - 1.25) / 0.5))      # a tight fist compresses the knuckle hull
    m = lambda x: float(np.mean(x)) if len(x) else 0.0
    s_palm_m, s_plane_m, s_joint_m = m(s_palm), m(s_plane), m(s_bend)
    s_sepr = 0.15 * m(s_order) + 0.15 * m(s_sep) + 0.2 * s_pen + 0.5 * s_bleed
    sub = {"no_sink_into_palm": round(s_sunk, 3), "tip_to_palm": round(s_palm_m, 3), "plane": round(s_plane_m, 3), "order_sep": round(s_sepr, 3), "cross_finger_weight": round(s_bleed, 3), "thumb": round(s_thumb, 3),
           "joint_ranges": round(s_joint_m, 3), "track": round(s_track, 3), "knuckle_volume": round(s_vol, 3)}
    info.update({"curl_sign": sign, "tip_to_palm_m": {k: round(v, 4) for k, v in d_palm.items()},
                 "tip_signed_to_palm_m": side_palm, "tip_palmside_of_knuckle_m": {k: round(v, 4) for k, v in toward.items()},
                 "plane_dev_m": {k: round(v, 4) for k, v in dev.items()}, "tip_gap_ratio": [round(tg[i] / max(gap0[i], 1e-4), 2) for i in range(len(tg))],
                 "neighbour_axis_dist_m": [round(d, 4) for d in sep], "thumb_tip_to_middle_phalanx_m": None if d_thumb is None else round(d_thumb, 4),
                 "thumb_mesh": None if tm is None else {k: (round(v, 4) if isinstance(v, float) else v) for k, v in tm.items()},
                 "joint_bend_deg": jb, "track_err_m": round(track, 4), "hand_verts": int(len(idx)), "new_inside_frac": round(pen, 4), "cross_finger_weight_frac": round(bleed, 4),
                 "knuckle_hull_ratio": None if ratio is None else round(ratio, 3), "sunk_into_palm_frac": round(sunk, 4), "sub": sub})
    P.reset()
    return 0.10 * s_sunk + 0.10 * s_palm_m + 0.10 * s_plane_m + 0.20 * s_sepr + 0.20 * s_thumb + 0.10 * s_joint_m \
        + 0.10 * s_track + 0.10 * s_vol


# ================================================================ eyes
def kabsch_angle(a, b):
    a0, b0 = a - a.mean(0), b - b.mean(0)
    u, _, vt = np.linalg.svd(b0.T @ a0)
    d = np.sign(np.linalg.det(u @ vt))
    R = u @ np.diag([1, 1, d]) @ vt
    return math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(R) - 1) / 2))))


def find_eyes(rig):
    out = {}
    for o in bpy.data.objects:
        if o.type == "MESH" and re.search(r"eye", o.name, re.I) and not re.search(r"lash|brow|lid", o.name, re.I) and len(o.data.vertices) < 3000:
            sd = L.norm(o.name)[1]
            if sd in ("L", "R"):
                out.setdefault(sd, o)
    return out


def attach_kind(rig, ob):
    if ob.parent == rig and ob.parent_type == "BONE" and ob.parent_bone in rig.data.bones:
        return "bone", ob.parent_bone
    if any(m.type == "ARMATURE" and m.object == rig for m in ob.modifiers):
        return "skinned", None
    if any(getattr(c, "target", None) == rig for c in ob.constraints):
        return "constraint", next(c.subtarget for c in ob.constraints if getattr(c, "target", None) == rig)
    return "none", None


def grade_eyes(rig, mesh, comp, warn):
    P = G.Posing(rig)
    P.reset()
    eyes = find_eyes(rig)
    info = {"eyes_found": sorted(eyes)}
    comp["eyes"] = info
    if len(eyes) < 2:
        info["error"] = "need two separate eye objects (names with Eye + .L/.R)"
        return 0.0
    top, ez, chin = head_landmarks(mesh)
    scores = []
    for sd, ob in sorted(eyes.items()):
        row = {}
        kind, bone = attach_kind(rig, ob)
        row["attach"] = kind
        row["attach_bone"] = bone
        s_att = {"bone": 1.0 if bone and re.search(r"eye", bone, re.I) else 0.5, "constraint": 0.6 if bone and re.search(r"eye", bone or "", re.I) else 0.3}.get(kind, 0.0)
        P.reset()
        L.update()
        e0, _, _, _ = L.eval_arrays(ob)
        c0 = (e0.min(0) + e0.max(0)) / 2
        radius = float((e0.max(0) - e0.min(0)).max() / 2)
        body0, _, _, _ = L.eval_arrays(mesh)
        lid0 = int((np.linalg.norm(body0 - c0, axis=1) < 0.9 * radius).sum())
        cands = [pb for pb in rig.pose.bones if L.kind(pb.bone) == "CTRL" and re.match(r"^(eyes?|eyetarget\w*|lookat\w*|eyeaim\w*|eyectrl\w*)$", L.norm(pb.name)[0])
                 and L.norm(pb.name)[1] in (sd, None)]
        if bone and rig.pose.bones[bone].bone and L.kind(rig.pose.bones[bone].bone) == "CTRL":
            cands.append(rig.pose.bones[bone])
        best = (0.0, None, None, 0.0, 0)           # angle, candidate, mode, drift, lid
        for pb in cands:
            for mode, sg in (("loc", 1), ("loc", -1), ("rot", 1), ("rot", -1)):
                P.reset()
                L.update()
                if mode == "loc":
                    dist = max(0.05, (pb.head - Vector(c0)).length)
                    P.translate(pb, (sg * dist * math.tan(math.radians(20)), 0, 0))
                else:
                    P.rotate(pb, (0, 0, 1), sg * 20)
                L.update()
                e1, _, _, _ = L.eval_arrays(ob)
                ang = kabsch_angle(e0, e1) if len(e1) == len(e0) else 0.0
                if abs(ang - 20) < abs(best[0] - 20) or best[1] is None:
                    c1 = (e1.min(0) + e1.max(0)) / 2
                    body1, _, _, _ = L.eval_arrays(mesh)
                    lid1 = int((np.linalg.norm(body1 - c1, axis=1) < 0.9 * radius).sum())
                    best = (ang, pb.name, mode + str(sg), float(np.linalg.norm(c1 - c0)), lid1)
        P.reset()
        ang, cname, cmode, drift, lid1 = best
        s_rot = up(ang, 5, 17)
        s_drift = (ramp(drift, 0.0005, 0.003) if ang >= 10 else 0.0)
        s_lid = ramp(max(0, lid1 - lid0), 0.0, 4.0) if ang >= 10 else 0.0
        row.update({"control": cname, "mode": cmode, "rotation_deg": round(ang, 1), "drift_mm": round(drift * 1000, 3),
                    "lid_verts_inside_rest/posed": [lid0, lid1], "radius_mm": round(radius * 1000, 1)})
        row["sub"] = {"attach": s_att, "rotation": round(s_rot, 3), "drift": round(s_drift, 3), "lids": round(s_lid, 3)}
        info[sd] = row
        scores.append(0.30 * s_att + 0.30 * s_rot + 0.25 * s_drift + 0.15 * s_lid)
    return float(np.mean(scores))


# ================================================================ jaw
def grade_jaw(rig, mesh, comp, warn):
    P = G.Posing(rig)
    co0, Tr, polys, iw, V0 = rest_data(rig, mesh, P)
    top, ez, chin = head_landmarks(mesh)
    fy = float(co0[(abs(co0[:, 0]) < 0.04) & (abs(co0[:, 2] - ez) < 0.02)][:, 1].min())
    chin_m = (abs(co0[:, 0]) < 0.05) & (co0[:, 2] > chin - 0.015) & (co0[:, 2] < chin + 0.03) & (co0[:, 1] < fy + 0.045)
    skull_m = (co0[:, 2] > ez + 0.03) & (abs(co0[:, 0]) < 0.12) & (co0[:, 2] < top)
    cands = [pb for pb in rig.pose.bones if L.kind(pb.bone) == "CTRL" and re.match(r"^jaw(master)?$", L.norm(pb.name)[0])]
    fallback = False
    if not cands:
        cands = [pb for pb in rig.pose.bones if L.kind(pb.bone) == "DEF" and L.norm(pb.name)[0] == "jaw" and L.norm(pb.name)[1] is None]
        fallback = True
    info = {"candidates": [c.name for c in cands], "chin_verts": int(chin_m.sum()), "fallback_to_def": fallback}
    comp["jaw"] = info
    if not cands or chin_m.sum() < 5:
        info["error"] = "no jaw bone" if not cands else "no chin vertices found"
        return 0.0
    best = (-1.0, None, 0.0)
    for pb in cands:
        for sg in (1, -1):
            P.reset()
            L.update()
            P.rotate(pb, pb.matrix.to_3x3() @ Vector((1, 0, 0)), sg * 20)
            co, _, _, _ = L.eval_arrays(mesh)
            drop = float(np.median(co0[chin_m, 2] - co[chin_m, 2]))
            if drop > best[0]:
                best = (drop, pb.name, float(np.median(np.linalg.norm(co[skull_m] - co0[skull_m], axis=1))))
    P.reset()
    drop, name, skull = best
    s_chin, s_skull = up(drop, 0.004, 0.010), ramp(skull, 0.001, 0.008)
    info.update({"control": name, "chin_drop_mm": round(drop * 1000, 1), "skull_move_mm": round(skull * 1000, 2),
                 "sub": {"chin": round(s_chin, 3), "skull_static": round(s_skull, 3), "control": 0.0 if fallback else 1.0}})
    return 0.55 * s_chin + 0.25 * s_skull + 0.20 * (0.0 if fallback else 1.0)


# ================================================================ correctives
SLOT_FOR = {"shoulder": ("upper_arm", "clavicle"), "elbow": ("forearm",), "knee": ("shin",)}


def key_class(name):
    n = name.lower()
    if re.search(r"shoulder|upper_?arm|clavicle|arm_?raise", n):
        return "shoulder"
    if re.search(r"elbow|fore_?arm|lower_?arm", n):
        return "elbow"
    if re.search(r"knee|shin|calf", n):
        return "knee"
    return None


def grade_correctives(rig, mesh, comp, warn):
    P = G.Posing(rig)
    P.reset()
    sk = mesh.data.shape_keys
    info = {"keys": [k.name for k in sk.key_blocks] if sk else []}
    comp["correctives"] = info
    if sk is None or len(sk.key_blocks) < 2:
        info["error"] = "no shape keys"
        return 0.0
    drivers = {}
    if sk.animation_data:
        for fc in sk.animation_data.drivers:
            m = re.match(r'key_blocks\["(.+)"\]\.value', fc.data_path)
            if m:
                drivers[m.group(1)] = sorted({t.bone_target for v in fc.driver.variables for t in v.targets if t.id == rig and t.bone_target})
    basis = np.array([v.co[:] for v in sk.key_blocks[0].data])
    def side_of(n):
        m = re.search(r"(?:^|[._\- ])(L|R|left|right)(?![A-Za-z])", n, re.I)
        return m.group(1)[0].upper() if m else ""
    rows, scores = {}, []
    pose_vals = {}

    def values():
        L.update()
        dg = bpy.context.evaluated_depsgraph_get()
        eo = mesh.evaluated_get(dg)
        ks = eo.data.shape_keys
        return {k.name: k.value for k in ks.key_blocks} if ks else {}

    rest = values()
    for cls, ctrl_role, slot, deg, tgt in (("shoulder", "upper_arm_fk", "upper_arm", 90, (0, 0, 1)), ("elbow", "forearm_fk", "forearm", 120, (0, -1, 0))):
        for sd in "LR":
            P.reset()
            P.mode("FK")
            pb = P.ctrl(ctrl_role, sd)
            key = next((k for k in sk.key_blocks[1:] if key_class(k.name) == cls and side_of(k.name) == sd), None)
            row = {"key": key.name if key else None}
            rows[f"{cls}.{sd}"] = row
            if key is None:
                scores.append(0.0)
                continue
            delta = float(np.abs(np.array([v.co[:] for v in key.data]) - basis).max())
            bones = drivers.get(key.name, [])
            right = any(L.slot_of(b)[0] in SLOT_FOR[cls] and L.slot_of(b)[1] in (sd, None) for b in bones)
            moved = 0.0
            if pb is not None:
                d = (pb.tail - pb.head).normalized().cross(Vector(tgt)).normalized()
                P.rotate(pb, d, deg)
                moved = values().get(key.name, 0.0) - rest.get(key.name, 0.0)
            row.update({"delta_mm": round(delta * 1000, 2), "driven_by": bones, "right_bone": right, "value_rest": round(rest.get(key.name, 0.0), 3),
                        "value_posed": round(rest.get(key.name, 0.0) + moved, 3)})
            scores.append(0.3 * (delta >= 0.001) + 0.3 * right + 0.4 * up(moved, 0.0, 0.2))
    P.reset()
    info["rows"] = rows
    info["knee_keys"] = [k.name for k in sk.key_blocks[1:] if key_class(k.name) == "knee"]
    return float(np.mean(scores)) if scores else 0.0


# ================================================================ twist
def grade_twist(rig, comp, warn):
    def n(slot, sd):
        return len([b for b in rig.data.bones if L.kind(b) == "DEF" and L.slot_of(b.name) == (slot, sd)])
    fa, ua = min(n("forearm", "L"), n("forearm", "R")), min(n("upper_arm", "L"), n("upper_arm", "R"))
    candy = comp.get("deform", {}).get("candy", 0.0) if isinstance(comp.get("deform"), dict) else 0.0
    comp["twist"] = {"forearm_segments_min": fa, "upper_arm_segments_min": ua, "candy": candy}
    return 0.45 * clip(fa / 3.0) + 0.15 * clip(ua / 2.0) + 0.40 * (candy if fa >= 2 else 0.0)


# ================================================================ main
def fbx_optional(comp):
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if not arms:
        return 0.0
    names = [b.name for b in max(arms, key=lambda o: len(o.data.bones)).data.bones]
    jaw = any(L.norm(n)[0].startswith("jaw") for n in names)
    eyes = [any(L.norm(n)[0] == "eye" and L.norm(n)[1] == sd for n in names) for sd in "LR"]
    comp["export"]["optional_humanoid"] = {"Jaw": jaw, "LeftEye": eyes[0], "RightEye": eyes[1]}
    return (int(jaw) + sum(eyes)) / 3.0


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    g = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    blend, fbx, out = g("--blend"), g("--fbx"), g("--out", "score.json")
    height, rig_name = float(g("--height", "1.7291")), g("--rig", "RIG_Human")
    result = {"total": 0.0, "weights": WEIGHTS, "scores": {}, "components": {}, "warnings": []}
    comp, warn = result["components"], result["warnings"]

    def finish():
        result["total"] = round(sum(WEIGHTS[k] * result["scores"].get(k, 0.0) for k in WEIGHTS), 4)
        result["scores"] = {k: round(v, 4) for k, v in result["scores"].items()}
        with open(out, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        print("RIGSCORE", json.dumps({"total": result["total"], "scores": result["scores"]}))

    if not (blend and os.path.exists(blend)):
        result["error"] = "no rig.blend"
        return finish()
    try:
        bpy.context.preferences.filepaths.use_scripts_auto_execute = True
        bpy.ops.wm.open_mainfile(filepath=blend)
    except Exception as e:
        result["error"] = f"cannot open blend: {e}"
        return finish()
    rig = L.find_rig(rig_name)
    if rig is None:
        result["error"] = "no armature in rig.blend"
        return finish()
    deform_names = [b.name for b in rig.data.bones if L.kind(b) == "DEF"]

    def step(k, fn):
        try:
            result["scores"][k] = fn()
        except Exception:
            comp[k] = {"error": traceback.format_exc()[-800:]}
            result["scores"][k] = 0.0

    step("structure", lambda: grade_structure_c(rig, comp, warn))
    step("ux", lambda: G.grade_ux(rig, comp, warn))
    mesh = None
    try:
        result["scores"]["skin"], mesh = G.grade_skin(rig, comp, warn)
    except Exception:
        comp["skin"] = {"error": traceback.format_exc()[-600:]}
        result["scores"]["skin"] = 0.0
    if mesh is None:
        mesh = L.any_mesh(rig)
    have = mesh is not None and bool(L.skinned_meshes(rig))
    step("zero_rest", lambda: G.grade_zero_rest(rig, mesh, comp, warn))
    step("deform", lambda: G.grade_deform(rig, mesh, comp, warn) if have else 0.0)
    step("twist", lambda: grade_twist(rig, comp, warn))
    step("fist", lambda: grade_fist(rig, mesh, comp, warn) if have else 0.0)
    step("eyes", lambda: grade_eyes(rig, mesh, comp, warn) if have else 0.0)
    step("jaw", lambda: grade_jaw(rig, mesh, comp, warn) if have else 0.0)
    step("correctives", lambda: grade_correctives(rig, mesh, comp, warn) if have else 0.0)
    try:
        base = G.grade_export(fbx, deform_names, height, comp, warn)
        opt = fbx_optional(comp) if comp["export"].get("exists") else 0.0
        result["scores"]["export"] = 0.7 * base + 0.3 * opt
    except Exception:
        comp["export"] = {"error": traceback.format_exc()[-600:]}
        result["scores"]["export"] = 0.0
    finish()


if __name__ == "__main__":
    main()
