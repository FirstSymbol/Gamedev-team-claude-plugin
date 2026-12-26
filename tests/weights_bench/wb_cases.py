"""Build the weights-bench cases: characters with hand-made weights, damaged variants with known answers, generated creatures.

Every case is a folder with case.blend (mesh "Body" without weights + armature "Rig"), case.npz (rest mesh, skeleton, true weights,
pose matrices) and case.json (parts, poses, notes). The grader reads the npz / json only, so a tool cannot influence its own exam.
Sets: dev = tune on these; holdout = run once at the end; other authors and other damage seeds than dev.
Usage: blender -b --factory-startup -P wb_cases.py -- --out DIR [--assets DIR ...] [--only NAME ...] [--set dev|holdout|all]
       Assets: tests/rig_bench/assets plus every folder given (missing characters are skipped and reported).
"""
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wb_lib as L  # noqa: E402
import wb_poses  # noqa: E402

FINGERS = ("index", "middle", "ring", "pinky")
CHARS = {
    "mpfb": dict(set="dev", file="mpfb_male/mpfb_male_rigify.blend", mesh="mpfb_male", rig="rig_male", front=(0, -1, 0), sides=(".L", ".R"),
                 hips="spine", spine="spine.001 spine.002 spine.003 spine.004", neck="spine.005", head="spine.006",
                 clavicle="shoulder{s}", arm="upper_arm{s} upper_arm{s}.001", forearm="forearm{s} forearm{s}.001", hand="hand{s}",
                 palm="palm.01{s} palm.02{s} palm.03{s} palm.04{s}", thumb="thumb.01{s} thumb.02{s} thumb.03{s}",
                 thigh="thigh{s} thigh{s}.001", shin="shin{s} shin{s}.001", foot="foot{s}", toe="toe{s}",
                 merge={"pelvis.L": "spine", "pelvis.R": "spine"},      # fixed children of the hips, they never move alone
                 **{f: f"f_{f}.01{{s}} f_{f}.02{{s}} f_{f}.03{{s}}" for f in FINGERS}),
    "quat": dict(set="dev", file="quaternius_animated_human/extracted/Animated Human by @Quaternius/Blend/Animated Human.blend",
                 mesh="Human_Mesh", rig="Human Armature", front=(1, 0, 0), sides=("Left", "Right"),
                 hips="Hips", spine="Spine Spine1 Spine2", neck="Neck", head="Head", clavicle="{s}Shoulder", arm="{s}Arm",
                 forearm="{s}ForeArm", hand="{s}Hand", index="{s}HandIndex1 {s}HandIndex2 {s}HandIndex3",
                 thumb="{s}HandThumb1 {s}HandThumb2 {s}HandThumb3", thigh="{s}UpLeg", shin="{s}Leg", foot="{s}Foot", toe="{s}ToeBase",
                 merge={"HeadTop_End": "Head", "LeftHandThumb4": "LeftHandThumb3", "RightHandThumb4": "RightHandThumb3",
                        "LeftHandIndex4": "LeftHandIndex3", "RightHandIndex4": "RightHandIndex3", "LeftToe_End": "LeftToeBase",
                        "RightToe_End": "RightToeBase"}),
    "pist_f": dict(set="holdout", file="pistachio_human_basemeshes/extracted/Human Basemeshes.blend", mesh="basemesh_female",
                   rig="basemesh_female_rig", front=(0, -1, 0), sides=(".L", ".R"), hips="hips", spine="spine chest", neck="neck",
                   head="head", clavicle="shoulder{s}", arm="upper_arm{s}", forearm="forearm{s}", hand="hand{s}",
                   palm="palm.01{s} palm.02{s} palm.03{s} palm.04{s}", thumb="thumb.01{s} thumb.02{s} thumb.03{s}",
                   thigh="thigh{s}", shin="shin{s}", foot="foot{s}", toe="toe{s}",
                   **{f: f"f_{f}.01{{s}} f_{f}.02{{s}} f_{f}.03{{s}}" for f in FINGERS}),
    "oga": dict(set="holdout", file="oga_rigged_humanoid/extracted/person_animated.blend", mesh="Cube", rig="Armature",
                front=(0, -1, 0), sides=(".L", ".R"), hips="Hips", spine="LowerSpine Chest", neck="Neck", head="Head",
                clavicle="Shoulder{s}", arm="UpperArm{s}", forearm="LowerArm{s}", hand="Hand{s}",
                thumb="ThumbP{s} ThumbI{s} ThumbD{s}", thigh="UpperLeg{s}", shin="LowerLeg{s}", foot="Foot{s}", toe="Toes{s}",
                **{f: f"{f.title()}P{{s}} {f.title()}I{{s}} {f.title()}D{{s}}" for f in FINGERS},
                # the mesh has one mitten for four finger chains: which finger bone gets it is arbitrary
                merge={f"{f.title()}{p}.{s}": f"fingers.{s}" for f in FINGERS for p in "PID" for s in "LR"}),
    "warrior": dict(set="holdout", file="quaternius_rpg_characters/extracted/RPG Characters - Nov 2020/Blends/Warrior.blend",
                    mesh="Warrior_Body", rig="CharacterArmature", front=(0, -1, 0), sides=(".L", ".R"), hips="Body",
                    spine="Hips Abdomen Torso", neck="Neck", head="Head", clavicle="Shoulder{s}", arm="UpperArm{s}",
                    forearm="LowerArm{s}", hand="Fist{s}", index="Fist1{s} Fist2{s}", thumb="Thumb1{s} Thumb2{s}",
                    thigh="UpperLeg{s}", shin="LowerLeg{s}", foot="Foot{s}", merge={"Body": "Hips", "Root": "Hips", "Weapon.R": "Fist1.R"},
                    parts=["Face", "ShoulderPad.L", "ShoulderPad.R", "Warrior_Sword"]),
    "shingox": dict(set="holdout", file="shingox_humanoid_basemesh/HumanoidBaseMesh_new.blend", mesh="Cube", rig="Shoulder.L",
                    front=(0, -1, 0), sides=(".L", ".R"), hips="Root", spine="Spine.001 Ribs.001", neck="Neck", head="Head",
                    clavicle="Shoulder{s}", arm="UpperArm{s}", forearm="ForeArm{s}", hand="Wrist{s} Hand{s}",
                    index="Fingers{s}.001 Fingers{s}.002 Fingers{s}.003", thumb="Thumb{s}.001 Thumb{s}.002 Thumb{s}.003",
                    thigh="Thigh{s}", shin="Shin{s}", foot="Foot{s}", toe="Toe{s}",
                    merge={"WeaponMount.L": "Hand.L", "WeaponMount.R": "Hand.R", "Head_L": "Head", "Head_R": "Head",
                           "Head_L.001": "Head", "Head_R.001": "Head", "Eye.L": "Head", "Eye.R": "Head"}),
}
CHARS["pist_m"] = dict(CHARS["pist_f"], mesh="basemesh_male", rig="basemesh_male_rig")
JAW = ("DEF-jaw", "DEF-chin", "DEF-lip.B", "DEF-teeth.B", "DEF-tongue")
FACE = JAW + ("DEF-ear", "DEF-nose", "DEF-teeth", "DEF-eye", "DEF-lid", "DEF-lip", "DEF-brow", "DEF-cheek", "DEF-forehead", "DEF-temple")
MPFB_PARTS = {"helper-l-eye": ("eye.L", ["eye.L"]), "helper-r-eye": ("eye.R", ["eye.R"]), "helper-upper-teeth": ("teeth.T", ["spine.006"]),
              "helper-lower-teeth": ("teeth.B", ["jaw"]), "helper-tongue": ("tongue", ["jaw"])}


# ---------------------------------------------------------------- reading a character
def find(assets, rel):
    for a in assets:
        p = os.path.join(a, rel)
        if os.path.isfile(p):
            return p
    return None


def mpfb_map(n):
    """Rigify DEF bone -> [(game bone, share)]: half-angle helpers go 50/50 to the two bones they sit between, face bones to head / jaw."""
    s = n[-2:] if n[-2:] in (".L", ".R") else ""
    if n.startswith("DEF-elbow-helper"):
        return [(f"upper_arm{s}.001", 0.5), (f"forearm{s}", 0.5)]
    if n.startswith("DEF-knee-helper"):
        return [(f"thigh{s}.001", 0.5), (f"shin{s}", 0.5)]
    if n.startswith("DEF-shoulder-helper"):
        return [(f"shoulder{s}", 0.5), (f"upper_arm{s}", 0.5)]
    if n.startswith("DEF-pelvis-helper"):
        return [("spine", 0.5), (f"thigh{s}", 0.5)]
    if n in ("DEF-eye.L", "DEF-eye.R") or n.startswith("DEF-eye_iris"):
        return [("eye" + (".L" if ".L" in n else ".R"), 1.0)]
    if n.startswith(JAW):
        return [("jaw", 1.0)]
    if n.startswith(FACE):
        return [("spine.006", 1.0)]
    return [(n[4:], 1.0)]


def deform_parent(b, names):
    p = b.parent
    while p:
        if p.name in names:
            return p.name
        c = "DEF-" + p.name[4:] if p.name.startswith(("ORG-", "MCH-")) else None
        if c in names and c != b.name:
            return c
        p = p.parent
    return None


def read_mesh(ob):
    """Rest mesh with every modifier but the armature applied: local verts, loop starts, loop verts, {group: weights}."""
    for m in ob.modifiers:
        m.show_viewport = m.type != "ARMATURE"
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    ls, lv = np.empty(len(me.polygons), int), np.empty(len(me.loops), int)
    me.polygons.foreach_get("loop_start", ls)
    me.loops.foreach_get("vertex_index", lv)
    names = {g.index: g.name for g in ob.vertex_groups}
    W = {}
    for v in me.vertices:
        for g in v.groups:
            if g.weight > 0:
                W.setdefault(names.get(g.group), {})[v.index] = g.weight
    return co.reshape(-1, 3), np.split(lv, ls[1:]), W


def load(key, assets):
    """Character -> case dict C (world space, true weights on deform bones)."""
    spec = CHARS[key]
    path = find(assets, spec["file"])
    if not path:
        return None
    try:
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False)
    except RuntimeError:
        pass  # dangling shape-key data raises although the file is loaded
    ob, rig = bpy.data.objects[spec["mesh"]], bpy.data.objects[spec["rig"]]
    rig.animation_data_clear()
    rig.data.pose_position = "REST"
    co, polys, G = read_mesh(ob)
    Mo, Mr = np.array(ob.matrix_world), np.array(rig.matrix_world)
    V = co @ Mo[:3, :3].T + Mo[:3, 3]
    parts, isl = [], np.zeros(len(V), int)
    defs = [b for b in rig.data.bones if b.use_deform]
    names = {b.name for b in defs}
    if key == "mpfb":
        keep = np.zeros(len(V), bool)
        keep[[i for i, w in G["body"].items() if w > 0.5]] = True
        for g, (nm, host) in MPFB_PARTS.items():
            ids = [i for i, w in G[g].items() if w > 0.5]
            keep[ids] = True
            isl[ids] = len(parts) + 1
            parts.append(dict(name=nm, kind="rigid" if nm != "tongue" else "soft", hosts=host))
        bones = [b for b in defs if not b.name.startswith(FACE) and "helper" not in b.name]
        extra = [rig.data.bones[n] for n in ("DEF-jaw_master", "DEF-eye.L", "DEF-eye.R")]
        bl = [dict(name=b.name[4:], parent=(deform_parent(b, {x.name for x in bones}) or "DEF-")[4:] or None, m=np.array(b.matrix_local),
                   len=b.length) for b in bones]
        bl += [dict(name=n, parent="spine.006", m=np.array(b.matrix_local), len=b.length) for n, b in zip(("jaw", "eye.L", "eye.R"), extra)]
        idx = {b["name"]: i for i, b in enumerate(bl)}
        W = np.zeros((len(V), len(bl)))
        for g, d in G.items():
            if g in names:
                for t, share in mpfb_map(g):
                    for i, w in d.items():
                        W[i, idx[t]] += w * share
        new = np.cumsum(keep) - 1
        polys = [new[p] for p in polys if keep[p].all()]
        V, W, isl = V[keep], W[keep], isl[keep]
        for i, p in enumerate(parts):      # rigid parts: the answer is one bone, whatever the source weights say
            if p["kind"] == "rigid":
                W[isl == i + 1] = 0
                W[isl == i + 1, idx[p["hosts"][0]]] = 1
    else:
        bl = [dict(name=b.name, parent=deform_parent(b, names), m=np.array(b.matrix_local), len=b.length) for b in defs]
        idx = {b["name"]: i for i, b in enumerate(bl)}
        W = np.zeros((len(V), len(bl)))
        for g, d in G.items():
            if g in idx:
                W[list(d), idx[g]] = list(d.values())
        for nm in spec.get("parts", []):     # separate objects parented to a bone = hard parts with a known host
            po = bpy.data.objects[nm]
            c2, p2, _ = read_mesh(po)
            M2 = np.array(po.matrix_world)
            c2 = c2 @ M2[:3, :3].T + M2[:3, 3]
            polys = list(polys) + [p + len(V) for p in p2]
            w2 = np.zeros((len(c2), len(bl)))
            w2[:, idx[po.parent_bone]] = 1
            parts.append(dict(name=nm, kind="rigid", hosts=[po.parent_bone]))
            V, W, isl = np.concatenate([V, c2]), np.concatenate([W, w2]), np.concatenate([isl, np.full(len(c2), len(parts))])
    ok = W.sum(1) > 0.05
    if not ok.all():      # verts the author never weighted (loose leftovers) cannot be judged
        new = np.cumsum(ok) - 1
        polys = [new[p] for p in polys if ok[p].all()]
        V, W, isl = V[ok], W[ok], isl[ok]
    W /= W.sum(1, keepdims=True)
    C = dict(name=key, set=spec["set"], kind="character", V=V, polys=polys, W=W, bones=bl, isl=isl, parts=parts, src=np.arange(len(V)),
             Mo=Mo, Mr=Mr, truth="hand-made", front=np.array(spec["front"], float), up=np.array([0, 0, 1.0]), notes=[os.path.basename(path)])
    adopt(C, spec["hips"].split()[0])
    C["roles"] = roles(spec)
    C["merge"] = dict(spec.get("merge", {}))
    for s in C["roles"]["sides"]:        # twist segments count as one bone in the merged distance
        for k in ("arm", "forearm", "thigh", "shin"):
            for b in s.get(k, [])[1:]:
                C["merge"][b] = s[k][0]
    return C


def adopt(C, hips):
    """Bones attached by constraints lose their parent in the game skeleton: hang every spare root on the bone it sits at."""
    hd, tl = heads(C), tails(C)
    by = {b["name"]: b for b in C["bones"]}
    top = lambda n: n if by[n]["parent"] is None else top(by[n]["parent"])
    for i, b in enumerate(C["bones"]):
        if b["parent"] is None and top(hips) != b["name"]:
            ab = tl - hd
            t = np.clip(((hd[i] - hd) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-18), 0, 1)
            d = np.linalg.norm(hd[i] - hd - t[:, None] * ab, axis=1)
            d[[k for k, o in enumerate(C["bones"]) if top(o["name"]) == b["name"]]] = 1e9
            b["parent"] = C["bones"][int(d.argmin())]["name"]
            C["notes"].append(f"{b['name']} hung on {b['parent']}")


def roles(spec):
    f = lambda k, s: [x for x in spec.get(k, "").replace("{s}", s).split()]
    r = {k: f(k, "") for k in ("hips", "spine", "neck", "head")}
    r["sides"] = []
    for s in spec["sides"]:
        d = {k: f(k, s) for k in ("clavicle", "arm", "forearm", "hand", "palm", "thumb", "thigh", "shin", "foot", "toe") + FINGERS}
        r["sides"].append({k: v for k, v in d.items() if v})
    return r


# ---------------------------------------------------------------- damage with known answers
def heads(C):
    return np.array([(C["Mr"] @ np.append(b["m"][:3, 3], 1))[:3] for b in C["bones"]])


def tails(C):
    return np.array([(C["Mr"] @ np.append(b["m"][:3, 3] + b["m"][:3, 1] * b["len"], 1))[:3] for b in C["bones"]])


def height(C):
    return float(np.ptp(C["V"][C["isl"] == 0] @ C["up"]))


def variant(C, name, **kw):
    D = {k: (v.copy() if isinstance(v, np.ndarray) else list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for k, v in C.items()}
    D.update({"name": f"{C['name']}_{name}", "kind": "damaged", **kw})
    return D


def repose(C, D):
    """Make a posed state the new rest state (mesh by the true weights, bones rigidly)."""
    C["V"] = L.lbs(C["V"], C["W"], D)
    Mi = np.linalg.inv(C["Mr"])
    for b, d in zip(C["bones"], D):
        M = Mi @ d @ C["Mr"] @ b["m"]
        M[:3, :3] /= np.linalg.norm(M[:3, :3], axis=0)
        b.update(m=M)
    return C


def arms_close(C, gap, name):
    """Turn arms down and legs inward until `gap` (mm at 1.75 m) is left; negative = turned on until they touch / sink in a little."""
    C = variant(C, name)
    C["bones"] = [dict(b) for b in C["bones"]]
    H, up = height(C), C["up"]
    idx = {b["name"]: i for i, b in enumerate(C["bones"])}
    par = wb_poses.parents(C)
    head = heads(C)
    lat = np.cross(C["front"], up)
    want = max(gap, 0.5) / 1750 * H
    note = []
    tri = np.array([(p[0], p[k], p[k + 1]) for p in C["polys"] for k in range(1, len(p) - 1)])
    tri = tri[C["isl"][tri[:, 0]] == 0]
    for limb in ("arm", "thigh"):
        rots = {}
        for s in C["roles"]["sides"]:
            b = idx[s[limb][0]]
            kids = wb_poses.subtree(par, b)
            share = C["W"][:, kids].sum(1)
            mid = tails(C)[idx[s[{"arm": "forearm", "thigh": "shin"}[limb]][0]]]
            side = np.sign((mid - head[idx[C["roles"]["hips"][0]]]) @ lat)
            d0 = L.unit(mid - head[b])
            goal = -up if limb == "arm" else L.unit(-up - 0.35 * side * lat)
            ax, full = L.rot_between(d0, goal)
            V = C["V"]
            far = (V - head[b]) @ d0 > 0.35 * np.linalg.norm(mid - head[b]) * (1 if limb == "arm" else 0.6)
            ta = tri[((share > 0.95) & far)[tri].all(1)]
            A = np.concatenate([V[ta].mean(1), V[np.unique(ta)]] + [(V[ta[:, i]] + V[ta[:, (i + 1) % 3]]) / 2 for i in range(3)])
            A = A[:: max(len(A) // 1500, 1)]
            if limb == "thigh":        # both legs turn: measure against the mirror plane
                pl = head[idx[C["roles"]["hips"][0]]] @ lat
                dist = lambda a: float((((A - head[b]) @ L.rot(ax, a).T + head[b]) @ lat - pl).__mul__(side).min()) * 2
            else:                      # surface distance to the trunk and the legs
                to = tri[((share < 0.02) & (V @ up < head[b] @ up))[tri].all(1)]
                tree = BVHTree.FromPolygons(V.tolist(), to.tolist())
                dist = lambda a: min(tree.find_nearest(q)[3] for q in ((A - head[b]) @ L.rot(ax, a).T + head[b]).tolist())
            lo, hi = 0.0, None
            for a in np.arange(1.0, full * 1.35, 1.0):
                if dist(a) < want:
                    hi = a
                    break
                lo = a
            if hi is None:
                hi = lo = full
            for _ in range(8):
                m = (lo + hi) / 2
                lo, hi = (m, hi) if dist(m) >= want else (lo, m)
            ang = lo + (2.5 if gap < 0 else 0.0)
            rots[b] = [L.rot(ax, ang)]
            note.append(f"{s[limb][0]} {ang:.1f} deg, gap {dist(lo) / H * 1750:.1f} mm")
        repose(C, L.fk(heads(C), par, rots))
        head = heads(C)
    C["notes"] = C["notes"] + [f"limbs turned to a gap of {gap} mm"] + note
    return C


def patch(C, sel, lo, hi, name, kind, hosts=None, closed=True):
    """Add an island made from the body faces whose verts are all in `sel`: offset lo..hi (mm at 1.75 m) along the normals."""
    H = height(C) / 1750
    P = [p for p in C["polys"] if sel[p].all() and (C["isl"][p] == 0).all()]
    if not P:
        raise ValueError(f"patch {name}: no faces")
    use = np.unique(np.concatenate(P))
    new = np.full(len(C["V"]), -1)
    new[use] = np.arange(len(use))
    T = np.array([(p[0], p[k], p[k + 1]) for p in C["polys"] for k in range(1, len(p) - 1)])
    N = L.normals(C["V"], T)
    for _ in range(3):      # smooth the offset directions so a thick part does not fold in creases
        N = np.stack([np.bincount(T.ravel(), np.repeat(N[T].mean(1)[:, k], 3), minlength=len(N)) for k in range(3)], 1)
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-30)
    n0, k = len(C["V"]), len(use)
    out = C["V"][use] + N[use] * hi * H
    polys = [new[p] + n0 for p in P]
    V, src = [out], [C["src"][use]]
    if closed:
        V.append(C["V"][use] + N[use] * lo * H)
        src.append(C["src"][use])
        polys += [new[p][::-1] + n0 + k for p in P]
        tri = np.array([(p[0], p[q], p[q + 1]) for p in (new[p] for p in P) for q in range(1, len(p) - 1)])
        for i, j in L.boundary(tri):
            polys.append(np.array([j, i, i + k, j + k]) + n0)
    src = np.concatenate(src)
    W = C["W"][np.concatenate([use] * len(V))].copy()
    if kind == "rigid":
        m = C["W"][use].mean(0)
        top = np.argsort(-m)
        names = [b["name"] for b in C["bones"]]
        hosts = hosts or [names[i] for i in top if m[i] >= 0.25] or [names[top[0]]]
        W[:] = 0
        W[:, names.index(hosts[0])] = 1
    C["parts"].append(dict(name=name, kind=kind, hosts=hosts or []))
    C["isl"] = np.concatenate([C["isl"], np.full(len(src), len(C["parts"]))])
    C["V"], C["W"], C["src"] = np.concatenate([C["V"]] + V), np.concatenate([C["W"], W]), np.concatenate([C["src"], src])
    C["polys"] = list(C["polys"]) + polys
    return C


def box(C, centre, axes, size, name, hosts):
    """Hard box island (buckle, sword, chest plate block). axes 3x3 rows, size in mm at 1.75 m."""
    H = height(C) / 1750
    s = np.array([(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)]) * np.array(size) * H
    names = [b["name"] for b in C["bones"]]
    n0 = len(C["V"])
    q = np.array([(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    W = np.zeros((8, len(names)))
    W[:, names.index(hosts[0])] = 1
    C["parts"].append(dict(name=name, kind="rigid", hosts=hosts))
    C["isl"] = np.concatenate([C["isl"], np.full(8, len(C["parts"]))])
    C["V"], C["W"] = np.concatenate([C["V"], centre + s @ np.asarray(axes, float)]), np.concatenate([C["W"], W])
    C["src"] = np.concatenate([C["src"], np.full(8, -1)])
    C["polys"] = list(C["polys"]) + [x + n0 for x in q]
    return C


def armour(C, name="armour"):
    """Loose hard parts (pads, buckle, sword, eyes) and soft bands (belt, chest strap, cuff) on the body. Answers from the builder."""
    C = variant(C, name)
    C["parts"] = list(C["parts"])
    H, up, front = height(C), C["up"], C["front"]
    lat = np.cross(front, up)
    idx = {b["name"]: i for i, b in enumerate(C["bones"])}
    hd, tl, V0 = heads(C), tails(C), C["V"].copy()
    r, body = C["roles"], C["isl"] == 0
    s0, s1 = r["sides"][0], r["sides"][1]
    share = lambda names: np.pad(C["W"][:len(V0), [idx[n] for n in names]].sum(1), (0, len(C["V"]) - len(V0)))
    full = lambda m: np.pad(m, (0, len(C["V"]) - len(V0)))
    trunk = r["hips"] + r["spine"]
    hip = hd[idx[s0["thigh"][0]]] @ up
    waist = hip + 0.075 * H
    lx = (V0 - hd[idx[r["hips"][0]]]) @ lat
    core = share(trunk)[:len(V0)] > 0.5
    # belt: closed soft ring lying on the skin
    patch(C, full(body & (np.abs(V0 @ up - waist) < 0.022 * H) & core), 1.0, 7.0, "belt", "soft")
    # diagonal chest strap
    ch = hd[idx[r["spine"][-1]]] @ up
    dg = (V0 @ up - ch - 0.05 * H) - lx * 0.9
    patch(C, full(body & (np.abs(dg) < 0.028 * H) & core & (V0 @ up > waist + 0.03 * H)), 1.0, 6.0, "strap", "soft")
    # hard plates that follow the skin shape
    for s, sd in ((s0, "a"), (s1, "b")):
        J, d = hd[idx[s["arm"][0]]], L.unit(tl[idx[s["arm"][-1]]] - hd[idx[s["arm"][0]]])
        t = (V0 - J) @ d
        Lr = np.linalg.norm(tl[idx[s["arm"][-1]]] - J)
        out = (V0 - J - np.outer(t, d)) @ up > -0.002 * H
        patch(C, full(body & out & (t > 0.02 * Lr) & (t < 0.45 * Lr) & (share(s["arm"] + s["clavicle"])[:len(V0)] > 0.55)), 4.0, 11.0,
              f"shoulder_pad_{sd}", "rigid")
        J, d = hd[idx[s["shin"][0]]], L.unit(tl[idx[s["shin"][-1]]] - hd[idx[s["shin"][0]]])
        t = (V0 - J) @ d
        Lr = np.linalg.norm(tl[idx[s["shin"][-1]]] - J)
        patch(C, full(body & ((V0 - J) @ front > -0.002 * H) & (t > 0.18 * Lr) & (t < 0.7 * Lr) & (share(s["shin"])[:len(V0)] > 0.6)), 3.0, 10.0,
              f"greave_{sd}", "rigid")
    # buckle on the belt, sword in the hand
    m = body & (np.abs(V0 @ up - waist) < 0.02 * H) & core
    c = V0[m][np.argmax(V0[m] @ front - 0.6 * np.abs(lx[m]))]
    tr = C["W"][:len(V0)][m & (np.linalg.norm(V0 - c, axis=1) < 0.05 * H)].mean(0)
    names = [b["name"] for b in C["bones"]]
    hosts = [names[i] for i in np.argsort(-tr) if tr[i] >= 0.2]
    box(C, c + front * 0.007 * H, np.stack([lat, front, up]), (55, 14, 40), "buckle", hosts)
    hb = idx[s1["hand"][-1]]
    palm = [idx[f[0]] for k, f in s1.items() if k in FINGERS] or [hb]
    c = (hd[hb] + hd[palm].mean(0)) / 2
    d = L.unit(hd[palm].mean(0) - hd[hb]) if palm != [hb] else L.unit(tl[hb] - hd[hb])
    ax = L.unit(np.cross(d, up if abs(d @ up) < 0.8 else front))
    box(C, c + ax * 0.16 * H, np.stack([ax, d, np.cross(ax, d)]), (700, 45, 12), "sword",
        s1["hand"] + s1.get("palm", []) + [f[0] for k, f in s1.items() if k in FINGERS])
    C["notes"] = C["notes"] + ["hard: pads, greaves, buckle, sword; soft: belt, strap"]
    return C


def soup(C, name="soup"):
    """Every polygon gets its own vertices (exported triangle soup)."""
    C = variant(C, name)
    lv = np.concatenate(C["polys"])
    ln = np.cumsum([0] + [len(p) for p in C["polys"]])
    C["polys"] = [np.arange(a, b) for a, b in zip(ln[:-1], ln[1:])]
    for k in ("V", "W", "isl", "src"):
        C[k] = C[k][lv]
    C["notes"] = C["notes"] + ["unwelded"]
    return C


def hole(C, name="hole"):
    """Cut a hand-sized hole in the back of the trunk and one in a forearm (limb volume leaks out for flood fills)."""
    C = variant(C, name)
    idx = {b["name"]: i for i, b in enumerate(C["bones"])}
    H, hd, tl, V = height(C), heads(C), tails(C), C["V"]
    s = C["roles"]["sides"][0]
    J, E = hd[idx[s["forearm"][0]]], tl[idx[s["forearm"][-1]]]
    B = hd[idx[C["roles"]["spine"][-1]]]
    spots = []
    for c, view, rad in ((J * 0.5 + E * 0.5, C["up"], 0.022 * H), (B, -C["front"], 0.045 * H)):
        near = np.nonzero((C["isl"] == 0) & (np.linalg.norm(V - c, axis=1) < 0.16 * H))[0]
        side = V[near] - c
        k = near[np.argmax(side @ view - 2.0 * np.linalg.norm(side - np.outer(side @ view, view), axis=1))]
        spots.append((V[k], rad))
    keep, cut = [], 0
    for p in C["polys"]:
        m = V[p].mean(0)
        if C["isl"][p[0]] == 0 and any(np.linalg.norm(m - c) < r for c, r in spots):
            cut += 1
        else:
            keep.append(p)
    C["polys"] = keep
    use = np.zeros(len(V), bool)
    use[np.concatenate(keep)] = True
    new = np.cumsum(use) - 1
    C["polys"] = [new[p] for p in keep]
    for k in ("V", "W", "isl", "src"):
        C[k] = C[k][use]
    C["notes"] = C["notes"] + [f"{cut} faces removed in two holes"]
    return C


def shells(C, name="shells", jacket=True):
    """Overlapping shells: limbs and head cut off as open shells that reach into the trunk, plus a jacket over the skin."""
    C = variant(C, name)
    C["parts"] = list(C["parts"])
    idx = {b["name"]: i for i, b in enumerate(C["bones"])}
    par = wb_poses.parents(C)
    r = C["roles"]
    roots = [r["neck"][0]] + [s[k][0] for s in r["sides"] for k in ("arm", "thigh")]
    lab = np.zeros(len(C["V"]), int)
    for i, n in enumerate(roots):
        lab[C["W"][:, wb_poses.subtree(par, idx[n])].sum(1) > 0.5] = i + 1
    V, W, isl, src, polys, n0 = [], [], [], [], [], 0
    P = C["polys"]
    pl = np.array([np.bincount(lab[p]).argmax() for p in P])
    for i in range(len(roots) + 1):
        sel = np.isin(np.arange(len(P)), np.nonzero(pl == i)[0])
        ring = np.zeros(len(C["V"]), bool)
        ring[np.concatenate([P[k] for k in np.nonzero(sel)[0]])] = True
        if i:          # limb shells reach 2 rings into the trunk
            for _ in range(2):
                for k, p in enumerate(P):
                    if not sel[k] and ring[p].any():
                        sel[k] = True
                ring[np.concatenate([P[k] for k in np.nonzero(sel)[0]])] = True
        use = np.nonzero(ring)[0]
        new = np.full(len(C["V"]), -1)
        new[use] = np.arange(len(use)) + n0
        polys += [new[P[k]] for k in np.nonzero(sel)[0]]
        shrink = 0.0 if i == 0 else 0.004 * height(C)
        X = C["V"][use].copy()
        if i:           # the buried rim sits a little inside, like a kitbashed limb
            T = np.array([(p[0], p[q], p[q + 1]) for p in P for q in range(1, len(p) - 1)])
            X[lab[use] != i] -= (L.normals(C["V"], T)[use] * shrink)[lab[use] != i]
        V.append(X)
        W.append(C["W"][use])
        isl.append(C["isl"][use])
        src.append(C["src"][use])
        n0 += len(use)
    C["V"], C["W"], C["isl"], C["src"], C["polys"] = np.concatenate(V), np.concatenate(W), np.concatenate(isl), np.concatenate(src), polys
    if jacket:
        hd, tl = heads(C), tails(C)
        sh = np.zeros(len(C["V"]))
        for s in r["sides"]:
            sh += C["W"][:, [idx[n] for n in s["clavicle"] + s["arm"] + s["forearm"]]].sum(1)
        sh += C["W"][:, [idx[n] for n in r["spine"]]].sum(1)
        patch(C, (sh > 0.75) & (C["isl"] == 0), 6.0, 10.0, "jacket", "soft", closed=False)
    C["notes"] = C["notes"] + ["body cut into overlapping open shells" + (" + jacket" if jacket else "")]
    return C


def flipped(C, name="flip"):
    """One arm turned inside out (mirrored part with unfixed normals) and 5 % random faces flipped."""
    C = variant(C, name)
    idx = {b["name"]: i for i, b in enumerate(C["bones"])}
    par = wb_poses.parents(C)
    sh = C["W"][:, wb_poses.subtree(par, idx[C["roles"]["sides"][0]["arm"][0]])].sum(1)
    g = np.random.default_rng(3)
    C["true_polys"] = [np.array(p) for p in C["polys"]]
    C["polys"] = [p[::-1] if (sh[p].mean() > 0.6) != (g.random() < 0.05) else p for p in C["polys"]]
    C["notes"] = C["notes"] + ["left arm inside out, 5 % random flips"]
    return C


def transformed(C, name, Mo, Mr, world=1.0):
    """Same character behind ugly object transforms: Mo / Mr = mesh and armature matrices, world = scene scale."""
    C = variant(C, name)
    C["bones"] = [dict(b) for b in C["bones"]]
    S = np.diag([world, world, world, 1.0])
    C["V"] = C["V"] * world
    Mr = S @ Mr
    Mi = np.linalg.inv(Mr)
    for b in C["bones"]:
        M = Mi @ S @ C["Mr"] @ b["m"]
        k = np.linalg.norm(M[:3, 1])
        b["len"] = b["len"] * k
        M[:3, :3] /= np.linalg.norm(M[:3, :3], axis=0)
        b["m"] = M
    C["Mo"], C["Mr"] = S @ Mo, Mr
    C["notes"] = C["notes"] + [f"object transforms, world x{world}"]
    return C


# ---------------------------------------------------------------- generated creatures
def bone_mats(J, up=(0, 0, 1)):
    """Bone matrices (head at J[i], y toward J[i+1])."""
    out = []
    for a, b in zip(J[:-1], J[1:]):
        y = L.unit(b - a)
        x = L.unit(np.cross(y, up)) if abs(y @ np.array(up)) < 0.98 else L.unit(np.cross(y, (0, 1, 0)))
        M = np.eye(4)
        M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = x, y, np.cross(x, y), a
        out.append((M, float(np.linalg.norm(b - a))))
    return out


def tentacle(name, st, n=11, seg=20, rings=90, turn=1.0, gap=0.35):
    """Tapered tube bent into a hairpin: the two strands run side by side through air. Truth = smooth bands of one radius per joint."""
    s = np.linspace(0, 1, 400)
    ln = 2.4
    R0, R1 = 0.12, 0.035
    rad = lambda u: R0 + (R1 - R0) * u
    # heading turns by 180 deg in the middle, so the tip strand runs back along the base strand
    bend = np.clip((s - 0.42) / 0.16, 0, 1)
    phi = np.pi * turn * bend * bend * (3 - 2 * bend)
    d = np.stack([np.sin(phi), 0.12 * np.sin(3 * s), np.cos(phi)], 1)
    P = np.concatenate([[np.zeros(3)], np.cumsum((d[1:] + d[:-1]) / 2 * ln / 399, 0)])
    w = P[-1, 0] - P[0, 0]
    want = (rad(0.2) + rad(0.8)) * (1 + gap)
    P[:, 0] *= want / max(w, 1e-9)
    ds = np.append(0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1)))
    ln = ds[-1]
    at = lambda u: np.stack([np.interp(u * ln, ds, P[:, k]) for k in range(3)], -1)
    J = at(np.linspace(0.0, 0.97, n + 1))
    bones = [dict(name=f"tent.{i:02d}", parent=f"tent.{i - 1:02d}" if i else None, m=m, len=l_) for i, (m, l_) in enumerate(bone_mats(J))]
    u = np.linspace(0, 1, rings)
    c = at(u)
    t = np.gradient(c, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    nrm = np.array([0, 1.0, 0])
    V, uu = [], []
    for k in range(rings):
        nrm = L.unit(nrm - (nrm @ t[k]) * t[k])
        b = np.cross(t[k], nrm)
        a = np.arange(seg) * 2 * np.pi / seg
        V.append(c[k] + rad(u[k]) * (np.outer(np.cos(a), nrm) + np.outer(np.sin(a), b)))
        uu += [u[k]] * seg
    V = np.concatenate(V + [c[:1], c[-1:] + t[-1:] * rad(1) * 0.6])
    uu = np.array(uu + [0.0, 1.0])
    q = lambda k, i: k * seg + i % seg
    polys = [np.array([q(k, i), q(k, i + 1), q(k + 1, i + 1), q(k + 1, i)]) for k in range(rings - 1) for i in range(seg)]
    polys += [np.array([rings * seg, q(0, i + 1), q(0, i)]) for i in range(seg)] + [np.array([rings * seg + 1, q(rings - 1, i), q(rings - 1, i + 1)]) for i in range(seg)]
    cut = np.linspace(0.0, 0.97, n + 1)[1:-1]
    S = np.ones((len(V), n))
    for i, uc in enumerate(cut):
        h = 0.95 * rad(uc) / ln
        x = np.clip((uu - uc + h) / (2 * h), 0, 1)
        S[:, i + 1] = x * x * (3 - 2 * x)
    W = S.copy()
    W[:, :-1] -= S[:, 1:]
    W = np.maximum(W, 0)
    W /= W.sum(1, keepdims=True)
    I4 = np.eye(4)
    return dict(name=name, set=st, kind="synthetic", V=V, polys=polys, W=W, bones=bones, isl=np.zeros(len(V), int), parts=[], src=np.arange(len(V)),
                Mo=I4, Mr=I4, truth="analytic", front=np.array([0, -1.0, 0]), up=np.array([0, 0, 1.0]), roles=dict(chain=[b["name"] for b in bones]),
                merge={}, notes=[f"hairpin tube, {n} bones, air gap {gap} of the summed radii"])


def quadruped(name, st, leg=1.0, half=0.125, tail_gap=0.02, slim=1.0, cell=0.016):
    """Four-legged creature: capsules fused by a voxel remesh, narrow gaps between the legs. Truth = the capsule a vertex came from (labels, for leaks)."""
    z = lambda h: h * leg
    chains = {
        "spine": ([(0, 0.50, z(0.92)), (0, 0.28, z(0.95)), (0, 0.02, z(0.96)), (0, -0.24, z(0.95)), (0, -0.46, z(0.98))], [0.17, 0.165, 0.17, 0.18, 0.15], None),
        "neck": ([(0, -0.46, z(0.98)), (0, -0.62, z(1.14)), (0, -0.74, z(1.30))], [0.12, 0.095, 0.08], "spine.03"),
        "head": ([(0, -0.74, z(1.30)), (0, -1.02, z(1.22))], [0.095, 0.06], "neck.01"),
        "tail": ([(0, 0.52, z(0.98)), (0, 0.72 + tail_gap, z(0.94)), (0, 0.80 + tail_gap, z(0.74)), (0, 0.80 + tail_gap, z(0.54)), (0, 0.78 + tail_gap, z(0.36))],
                 [0.055, 0.045, 0.04, 0.035, 0.025], "spine.00"),
    }
    for s, x in (("L", 1), ("R", -1)):
        h = half * x
        chains[f"fore.{s}"] = ([(h * 0.95, -0.40, z(0.86)), (h, -0.48, z(0.66)), (h, -0.40, z(0.44)), (h, -0.42, z(0.17)), (h, -0.52, 0.045)],
                               [0.085 * slim, 0.07 * slim, 0.052 * slim, 0.042 * slim, 0.04 * slim], "spine.03")
        chains[f"hind.{s}"] = ([(h * 0.95, 0.42, z(0.84)), (h, 0.34, z(0.56)), (h, 0.58, z(0.32)), (h, 0.50, z(0.12)), (h, 0.40, 0.045)],
                               [0.10 * slim, 0.075 * slim, 0.045 * slim, 0.042 * slim, 0.04 * slim], "spine.00")
    seg, bones, me_v, me_f = 16, [], [], []
    caps = []
    for ch, (J, R, par) in chains.items():
        J = np.array(J, float)
        side = ch[-2:] if ch[-2:] in (".L", ".R") else ""
        base = ch[:-2] if side else ch
        for i, (m, ln) in enumerate(bone_mats(J)):
            nm = f"{base}.{i:02d}{side}"
            bones.append(dict(name=nm, parent=par if i == 0 else f"{base}.{i - 1:02d}{side}", m=m, len=ln, rad=max(R[i], R[i + 1])))
            caps.append((J[i], J[i + 1], R[i], R[i + 1]))
    for a, b, r0, r1 in caps:            # capsule as rings with round ends
        d = L.unit(b - a)
        x = L.unit(np.cross(d, (0.3, 0.9, 0.2)))
        y = np.cross(d, x)
        prof = [(-r0 * np.cos(q), r0 * np.sin(q)) for q in np.linspace(0.12, np.pi / 2, 6)] + \
               [(np.linalg.norm(b - a) + r1 * np.sin(q), r1 * np.cos(q)) for q in np.linspace(0, np.pi / 2 - 0.12, 6)]
        o = sum(len(v) for v in me_v)
        an = np.arange(seg) * 2 * np.pi / seg
        me_v.append(np.concatenate([a + d * t + r * (np.outer(np.cos(an), x) + np.outer(np.sin(an), y)) for t, r in prof]))
        k = len(prof)
        me_f += [[o + i * seg + j, o + i * seg + (j + 1) % seg, o + (i + 1) * seg + (j + 1) % seg, o + (i + 1) * seg + j] for i in range(k - 1) for j in range(seg)]
        me_f += [[o + j for j in range(seg)][::-1], [o + (k - 1) * seg + j for j in range(seg)]]
    me = bpy.data.meshes.new("tmp_caps")
    me.from_pydata(np.concatenate(me_v).tolist(), [], me_f)
    ob = bpy.data.objects.new("tmp_caps", me)
    bpy.context.scene.collection.objects.link(ob)
    md = ob.modifiers.new("r", "REMESH")
    md.mode, md.voxel_size = "VOXEL", cell
    sm = ob.modifiers.new("s", "SMOOTH")
    sm.factor, sm.iterations = 0.5, 6
    V, polys, _ = read_mesh(ob)
    bpy.data.objects.remove(ob)
    dist = np.stack([_cap_dist(V, *c) for c in caps], 1)
    lab = dist.argmin(1)
    W = np.zeros((len(V), len(bones)))
    W[np.arange(len(V)), lab] = 1
    I4 = np.eye(4)
    return dict(name=name, set=st, kind="synthetic", V=V, polys=list(polys), W=W, bones=bones, isl=np.zeros(len(V), int), parts=[], src=np.arange(len(V)),
                Mo=I4, Mr=I4, truth="labels", front=np.array([0, -1.0, 0]), up=np.array([0, 0, 1.0]), roles=dict(quadruped=True), merge={},
                notes=[f"capsule creature, {len(bones)} bones"])


def _cap_dist(V, a, b, r0, r1):
    ab = b - a
    t = np.clip((V - a) @ ab / (ab @ ab), 0, 1)
    return np.linalg.norm(V - a - t[:, None] * ab, axis=1) - (r0 + (r1 - r0) * t)


# ---------------------------------------------------------------- writing
def build_scene(C, path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    Mi = np.linalg.inv(C["Mo"])
    co = C["V"] @ Mi[:3, :3].T + Mi[:3, 3]
    me = bpy.data.meshes.new("Body")
    me.from_pydata(co.tolist(), [], [list(map(int, p)) for p in C["polys"]])
    ob = bpy.data.objects.new("Body", me)
    ad = bpy.data.armatures.new("Rig")
    rig = bpy.data.objects.new("Rig", ad)
    for o in (ob, rig):
        bpy.context.scene.collection.objects.link(o)
    ob.matrix_world = Matrix(C["Mo"].tolist())
    rig.matrix_world = Matrix(C["Mr"].tolist())
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for b in C["bones"]:
        e = ad.edit_bones.new(b["name"])
        e.head = (0, 0, 0)
        e.tail = (0, b["len"], 0)
        e.matrix = Matrix(b["m"].tolist())
        e.length = b["len"]
    for b in C["bones"]:
        if b["parent"]:
            ad.edit_bones[b["name"]].parent = ad.edit_bones[b["parent"]]
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    lost = [b["name"] for b in C["bones"] if b["name"] not in ad.bones]
    if lost or len(me.vertices) != len(C["V"]):
        raise RuntimeError(f"case scene lost bones {lost} or vertices")
    me.calc_loop_triangles()
    T = np.empty(len(me.loop_triangles) * 3, int)
    me.loop_triangles.foreach_get("vertices", T)
    E = np.empty(len(me.edges) * 2, int)
    me.edges.foreach_get("vertices", E)
    bpy.ops.wm.save_as_mainfile(filepath=path)
    return T.reshape(-1, 3), E.reshape(-1, 2)


def rigify_scene(C, path, assets):
    """The same body in the source file with the whole control rig (930 bones, constraints, drivers) instead of the game skeleton."""
    spec = CHARS["mpfb"]
    bpy.ops.wm.open_mainfile(filepath=find(assets, spec["file"]), load_ui=False, use_scripts=False)
    rig, old = bpy.data.objects[spec["rig"]], bpy.data.objects[spec["mesh"]]
    me = bpy.data.meshes.new("Body")
    Mi = np.linalg.inv(np.array(old.matrix_world))
    me.from_pydata((C["V"] @ Mi[:3, :3].T + Mi[:3, 3]).tolist(), [], [list(map(int, p)) for p in C["polys"]])
    ob = bpy.data.objects.new("Body", me)
    ob.matrix_world = old.matrix_world
    bpy.data.objects.remove(old)
    bpy.context.scene.collection.objects.link(ob)
    rig.name = "Rig"
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=path)
    return {b.name: mpfb_map(b.name) for b in rig.data.bones if b.use_deform}


def write(C, out):
    d = os.path.join(out, C["name"])
    os.makedirs(d, exist_ok=True)
    T, E = build_scene(C, os.path.join(d, "case.blend"))
    bone_map = rigify_scene(C, os.path.join(d, "case.blend"), C["assets"]) if C.get("assets") else None
    if "true_polys" in C:
        T = np.array([(p[0], p[k], p[k + 1]) for p in C["true_polys"] for k in range(1, len(p) - 1)])
    H = height(C)
    names = [b["name"] for b in C["bones"]]
    par = wb_poses.parents(C)
    if (par < 0).sum() != 1:
        raise RuntimeError(f"{C['name']}: the skeleton must have one root, found {[names[i] for i in np.nonzero(par < 0)[0]]}")
    poses, D = wb_poses.build(C, par)
    np.savez_compressed(os.path.join(d, "case.npz"), V=C["V"], T=T, E=E, W=C["W"].astype(np.float32), isl=C["isl"], src=C["src"], D=D,
                        head=heads(C), tail=tails(C), parent=par, weld=L.weld_ids(C["V"], 2e-6 * H))
    info = dict(name=C["name"], set=C["set"], kind=C["kind"], truth=C["truth"], H=H, bones=names, parts=C["parts"], merge=C["merge"], poses=poses,
                notes=C["notes"], verts=len(C["V"]), tris=len(T), front=C["front"].tolist(), bone_map=bone_map)
    with open(os.path.join(d, "case.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)
    print(f"CASE {C['set']:8s} {C['name']:22s} verts {len(C['V']):6d} bones {len(names):4d} poses {len(poses):3d} parts {len(C['parts'])} | {'; '.join(C['notes'])}", flush=True)


def euler(x, y, z):
    return L.rot((1, 0, 0), x) @ L.rot((0, 1, 0), y) @ L.rot((0, 0, 1), z)


def trs(loc, R, s):
    M = np.eye(4)
    M[:3, :3] = R @ np.diag(np.broadcast_to(np.asarray(s, float), 3))
    M[:3, 3] = loc
    return M


def plan():
    """name -> (set, function of the asset list). A character that is not on disk returns None."""
    P = {}

    def add(name, st, fn):
        P[name] = (st, fn)
    for k in ("mpfb", "quat", "pist_f", "pist_m", "oga", "warrior", "shingox"):
        add(k, CHARS[k]["set"], lambda a, k=k: load(k, a))
    on = lambda k, f: (lambda a: (lambda c: f(c) if c else None)(load(k, a)))
    add("mpfb_rigify", "dev", lambda a: (lambda c: variant(c, "rigify", assets=a, kind="character") if c else None)(load("mpfb", a)))
    add("mpfb_close", "dev", on("mpfb", lambda c: arms_close(c, 4.0, "close")))
    add("quat_touch", "dev", on("quat", lambda c: arms_close(c, -1.0, "touch")))
    add("mpfb_armour", "dev", on("mpfb", armour))
    add("quat_soup", "dev", on("quat", soup))
    add("mpfb_hole", "dev", on("mpfb", hole))
    add("mpfb_shells", "dev", on("mpfb", shells))
    add("quat_flip", "dev", on("quat", flipped))
    add("quat_xform", "dev", on("quat", lambda c: transformed(c, "xform", trs((3, -2, 5), euler(20, 40, 70), (-0.01, 0.01, 0.01)), trs((-4, 1, 0.5), euler(-30, 10, 200), 0.02), 0.01)))
    add("tent_dev", "dev", lambda a: tentacle("tent_dev", "dev"))
    add("quadruped_dev", "dev", lambda a: quadruped("quadruped_dev", "dev"))
    add("pist_m_close", "holdout", on("pist_m", lambda c: arms_close(c, 3.0, "close")))
    add("pist_f_touch", "holdout", on("pist_f", lambda c: arms_close(c, -1.0, "touch")))
    add("pist_f_armour", "holdout", on("pist_f", armour))
    add("pist_m_soup", "holdout", on("pist_m", soup))
    add("shingox_hole", "holdout", on("shingox", hole))
    add("pist_m_shells", "holdout", on("pist_m", shells))
    add("oga_flip", "holdout", on("oga", flipped))
    add("oga_xform", "holdout", on("oga", lambda c: transformed(c, "xform", trs((-50, 8, 3), euler(-70, 15, 130), (0.5, 0.5, -0.5)), trs((9, 9, 9), euler(5, -80, 33), 3.0), 100.0)))
    add("tent_hold", "holdout", lambda a: tentacle("tent_hold", "holdout", n=16, seg=14, rings=120, gap=0.12))
    add("quadruped_hold", "holdout", lambda a: quadruped("quadruped_hold", "holdout", leg=1.25, half=0.102, tail_gap=-0.01, slim=0.85, cell=0.014))
    return P


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--assets", nargs="*", default=[])
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--set", default="all", choices=["all", "dev", "holdout"])
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    assets = [os.path.normpath(os.path.join(HERE, "..", "rig_bench", "assets"))] + a.assets
    skipped = []
    for name, (st, fn) in plan().items():
        if (a.only and name not in a.only) or (a.set != "all" and st != a.set):
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        C = fn(assets)
        if C is None:
            skipped.append(name)
            continue
        C["set"] = st
        write(C, os.path.abspath(a.out))
    if skipped:
        print("SKIPPED (asset missing):", " ".join(skipped))
