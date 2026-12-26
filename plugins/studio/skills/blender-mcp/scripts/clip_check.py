"""Measure an animation clip on the evaluated rig: contacts, foot slide, floor, hinges, jumps, spacing, balance, gait, loop, scale.

Every check ends as PASS, WARN, FAIL or N/A with the value, the limit, the worst frame, the bone and advice in words.
Lengths are divided by the leg length, so object scale, rotation and position do not matter.
Usage:
  blender -b rig.blend -P clip_check.py -- --rig GAME_RIG --action A_Hero_Walk [--kind loop|shot] [--out report.json]
  blender -b --factory-startup -P clip_check.py -- --file hero_walk.fbx --all          (the file that ships, after re-import)
  MCP: import clip_check; print(clip_check.run(rig="GAME_RIG", action="A_Hero_Walk"))
Bone roles are found by name (Rigify, Mixamo, UE, Unity, Quaternius, Biped, VRM, BVH). --show-map prints them; --map roles.json
({"thigh.L": "bone", ...}) replaces or adds roles. Contacts come from pose markers named like LFootDown / LFootUp, else from motion.
"""
import json
import math
import os
import re
import sys

import numpy as np

try:
    import bpy
except ImportError:  # the measuring half is plain numpy and also runs outside Blender
    bpy = None

HUMAN_LEG = 0.9  # metres, hip joint to sole of an adult; size used when the scene size is not a person's
G = 9.81


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


# ---------------------------------------------------------------------------------------------- bone roles
NAMES = {  # role -> name cores, best first
    "thigh": ("thigh", "upleg", "upperleg", "legupper", "uleg", "femur", "hip"),
    "shin": ("shin", "calf", "lowerleg", "lowleg", "loleg", "leglower", "tibia", "knee", "leg"),
    "foot": ("ankle", "foot", "feet", "paw", "hoof"),
    "toe": ("toe", "toes", "toebase", "ball", "foot"),
    "upperarm": ("upperarm", "uparm", "armupper", "humerus", "shldr", "arm", "shoulder"),
    "forearm": ("forearm", "lowerarm", "lowarm", "loarm", "armlower", "elbow", "ulna"),
    "hand": ("hand", "wrist", "palm", "fist"),
    "clavicle": ("clavicle", "collar", "collarbone", "scapula", "shoulder")}
CENTRE = {"head": ("head", "skull"), "neck": ("neck",)}
SKIP = {"ik", "fk", "pole", "target", "twist", "roll", "tweak", "ctrl", "control", "end", "nub", "effector", "helper", "socket", "weapon", "prop",
        "corrective", "mch", "vis", "gizmo", "offset", "parent", "master", "heel", "attach", "slot", "thumb", "index", "middle", "ring", "pinky",
        "finger", "fingers", "tail", "ear", "eye", "jaw", "hair", "site", "aim", "gun", "item", "camera", "mid", "handslot", "metacarpal"}
FILL = {"bone", "joint", "jnt", "bind", "bend", "stretch", "x", "c", "m", "def", "org"}
SIDES = {"l": "L", "left": "L", "lft": "L", "lt": "L", "r": "R", "right": "R", "rgt": "R", "rt": "R"}


def _name(name):
    """Bone name -> (core, side, front, hind); core '' when the bone is a helper."""
    n = re.sub(r"^.*[:|]", "", name)
    n = re.sub(r"(?i)^(valvebiped\.)?(def|org|cc_base|j_bip|j_sec|bip0*\d*|bn|jnt|bone|sk|b)(?=[-_. ])[-_. ]+", "", n)
    if re.match(r"(?i)^(mch|vis|ctrl|ik|fk)[-_.]", n):
        return "", None, False, False
    for a in (r"([a-z])([A-Z])", r"([A-Z])([A-Z][a-z])", r"([A-Za-z])(\d)", r"(\d)([A-Za-z])"):
        n = re.sub(a, r"\1 \2", n)
    tok, side = [], None
    for t in re.split(r"[^A-Za-z0-9]+", n.lower()):
        for w in ("left", "right"):  # 'leftarm' in one word
            if t.startswith(w) and len(t) > len(w):
                side, t = SIDES[w], t[len(w):]
        if t in SIDES:
            side = SIDES[t]
        elif t and not t.isdigit():
            tok.append(t)
    if any(t in SKIP for t in tok):
        return "", side, False, False
    front = "front" in tok or any(a == "fore" and b != "arm" for a, b in zip(tok, tok[1:] + [""]))
    hind = any(t in ("hind", "rear", "back") for t in tok) and len(tok) > 1
    core = "".join(t for t in tok if t not in FILL and not (front and t in ("front", "fore")) and not (hind and t in ("hind", "rear", "back")))
    return core, side, front, hind


def _up_chain(bones, name):
    out = []
    while name is not None:
        out.append(name)
        name = bones[name]["parent"]
    return out


def _lca(bones, a, b):
    ca = _up_chain(bones, a)[1:]
    cb = set(_up_chain(bones, b)[1:])
    return next((x for x in ca if x in cb), None)


def find_roles(blist, given=None):
    """[{name, parent, head, tail, deform}] -> (roles {role: bone}, plan, notes). Names first, then the hierarchy decides the trunk."""
    bones = {b["name"]: b for b in blist}
    depth = {n: len(_up_chain(bones, n)) for n in bones}
    parsed = {n: _name(n) for n in bones}
    roles, notes = {}, []

    def pick(cores, side, front, taken=()):
        for c in cores:
            hit = [n for n, (core, s, fr, hi) in parsed.items() if core == c and s == side and fr == front and n not in taken]
            if hit:
                return sorted(hit, key=lambda n: (not bones[n]["deform"], depth[n], len(n)))[0]
        return None
    for front in (False, True):
        for side in ("L", "R"):
            taken, p = set(), "front_" if front else ""
            for role in ("thigh", "shin", "foot", "toe") + (() if front else ("clavicle", "upperarm", "forearm", "hand")):
                cores = NAMES[role]
                if role == "clavicle" and not any(pick((c,), side, False) for c in NAMES["upperarm"][:-1]):
                    cores = cores[:-1]  # 'shoulder' is the upper arm in rigs that have no other name for it
                n = pick(cores, side, front, taken)
                if n:
                    roles[f"{p}{role}.{side}"] = n
                    taken.add(n)
    for role, cores in CENTRE.items():
        n = pick(cores, None, False)
        if n:
            roles[role] = n
    for k, v in (given or {}).items():
        if v is None:
            roles.pop(k, None)
        elif v not in bones:
            raise ValueError(f"--map: bone '{v}' for role '{k}' is not in the rig")
        else:
            roles[k] = v
    # a limb must hang together: every lower bone starts near the end of the upper one, else the name was a false friend
    for front in ("", "front_"):
        for s in ("L", "R"):
            for chain in (("thigh", "shin", "foot"), ("upperarm", "forearm", "hand")):
                names = [roles.get(f"{front}{r}.{s}") for r in chain]
                if front and chain[0] == "upperarm" or None in names:
                    continue
                span = np.linalg.norm(np.subtract(bones[names[0]]["head"], bones[names[2]]["head"]))
                gap = min(np.linalg.norm(np.subtract(bones[names[0]]["tail"], bones[names[1]]["head"])),
                          np.linalg.norm(np.subtract(bones[names[1]]["tail"], bones[names[2]]["head"])))
                if gap > 0.5 * max(span, 1e-9):
                    notes.append(f"{names[0]} > {names[1]} > {names[2]} do not touch in the rest pose; check the bone map")
    plan = "quadruped" if any(k.startswith("front_") for k in roles) else "biped"
    if plan == "biped" and all(f"{r}.{s}" in roles for r in ("hand", "upperarm", "thigh", "foot") for s in "LR"):
        z = {r: bones[roles[f"{r}.L"]]["head"][2] for r in ("hand", "upperarm", "thigh", "foot")}
        leg = z["thigh"] - z["foot"]
        if leg > 0 and z["hand"] - z["foot"] < 0.25 * leg and z["upperarm"] < z["thigh"] + 0.6 * leg:  # hands stand on the floor
            plan = "quadruped"
            for s in "LR":
                for a, b in (("upperarm", "front_thigh"), ("forearm", "front_shin"), ("hand", "front_foot")):
                    if f"{a}.{s}" in roles:
                        roles[f"{b}.{s}"] = roles.pop(f"{a}.{s}")
            notes.append("hands stand on the floor in the rest pose: treated as a quadruped")
    if "thigh.L" in roles and "thigh.R" in roles and "pelvis" not in roles:
        n = _lca(bones, roles["thigh.L"], roles["thigh.R"])
        if n:
            roles["pelvis"] = n
    a, b = (("clavicle", "clavicle") if "clavicle.L" in roles and "clavicle.R" in roles else ("upperarm", "upperarm"))
    if f"{a}.L" in roles and f"{b}.R" in roles and "chest" not in roles:
        n = _lca(bones, roles[f"{a}.L"], roles[f"{b}.R"])
        if n:
            roles["chest"] = n
    if "head" not in roles and "chest" in roles:  # Rigify calls it spine.006: the highest centre bone above the chest
        c = [n for n in bones if parsed[n][1] is None and parsed[n][0] and roles["chest"] in _up_chain(bones, n)[1:]]
        if c:
            roles["head"] = max(c, key=lambda n: max(bones[n]["tail"][2], bones[n]["head"][2]))
    if "pelvis" in roles and "root" not in roles:
        top = _up_chain(bones, roles["pelvis"])[-1]
        if top != roles["pelvis"]:
            roles["root"] = top
    return roles, plan, notes


# ---------------------------------------------------------------------------------------------- sampling (needs bpy)
def _curves(act, slot):
    from bpy_extras import anim_utils
    cb = anim_utils.action_get_channelbag_for_slot(act, slot) if slot else None
    return list(cb.fcurves) if cb else []


def _slot(rig, act):
    """The slot of the action that animates most bones of this rig."""
    s = [x for x in act.slots if x.target_id_type in ("OBJECT", "UNSPECIFIED")]
    if not s:
        raise ValueError(f"action '{act.name}' has no slot for an object: only keys on pose bones make a clip")
    names = {b.name for b in rig.pose.bones}

    def hits(x):
        return sum(1 for f in _curves(act, x) if (re.match(r'pose\.bones\["(.+?)"\]', f.data_path) or [0, ""])[1] in names)
    return max([x for x in s if x.name_display == rig.name] + s, key=hits)


class _Player:
    """Plays an action on the rig in a private scene; the open scene, its frame, the pose and the rig's own animation data come back unchanged."""

    def __init__(self, rig, act, extra=()):
        self.rig, self.act, self.extra = rig, act, list(extra)

    def __enter__(self):
        rig, sc = self.rig, bpy.context.scene
        self.ob = bpy.context.view_layer.objects.active
        self.mode = self.ob.mode if self.ob else "OBJECT"
        if self.mode == "EDIT":  # edit bones hide the pose
            bpy.ops.object.mode_set(mode="OBJECT")
        ad = rig.animation_data_create()
        if ad.use_tweak_mode:
            raise ValueError(f"the NLA of '{rig.name}' is in tweak mode: leave it (Tab in the NLA editor) and run again")
        self.ad = ad
        self.keep = (ad.action, ad.action_slot, ad.use_nla, ad.action_influence, ad.action_blend_type, ad.action_extrapolation)
        self.pose = [(pb, pb.matrix_basis.copy()) for pb in rig.pose.bones]
        self.rest, self.hidden = rig.data.pose_position, rig.hide_viewport
        self.scene = bpy.data.scenes.new("clip_check_tmp")
        try:
            rig.hide_viewport = False
            rig.data.pose_position = "POSE"
            ad.use_nla = False
            ad.action = self.act
            ad.action_slot = _slot(rig, self.act)
            ad.action_influence, ad.action_blend_type = 1.0, "REPLACE"
            for pb in rig.pose.bones:
                pb.matrix_basis.identity()  # bones without keys stand in the rest pose
            for o in [rig] + self.extra:
                self.scene.collection.objects.link(o)
            self.scene.render.fps, self.scene.render.fps_base = sc.render.fps, sc.render.fps_base
        except Exception:
            self.__exit__()
            raise
        return self

    def go(self, f):
        i = int(math.floor(f + 1e-6))
        self.scene.frame_set(i, subframe=float(min(max(f - i, 0.0), 0.99999)))
        return self.scene.view_layers[0].depsgraph

    def __exit__(self, *_):
        rig, ad, k = self.rig, self.ad, self.keep
        ad.action = k[0]
        if k[0] is not None and k[1] is not None:
            ad.action_slot = k[1]
        ad.use_nla, ad.action_influence, ad.action_blend_type, ad.action_extrapolation = k[2:]
        rig.data.pose_position, rig.hide_viewport = self.rest, self.hidden
        for pb, m in self.pose:
            pb.matrix_basis = m
        bpy.data.scenes.remove(self.scene)
        if self.mode == "EDIT" and self.ob:
            bpy.context.view_layer.objects.active = self.ob
            bpy.ops.object.mode_set(mode="EDIT")


def _key_grid(curves, f0, f1, step):
    """Sample frames f0..f1: one per frame, or the spacing of dense keys (30 fps keys in a 24 fps file sit 0.8 frames apart). The last sample is the last key."""
    if step is None:
        step = 1.0
        dense = [np.array([k.co[0] for k in c.keyframe_points]) for c in curves if len(c.keyframe_points) >= 4]
        if dense:
            d = float(np.median(np.diff(max(dense, key=len))))
            if 0.05 < d < 1.3:
                step = d
    n = max(int(round((f1 - f0) / step)), 1)
    return f0 + np.arange(n + 1) * (f1 - f0) / n, (f1 - f0) / n


def _polar(m):
    """Closest rotation (or mirror) to a 3x3 matrix."""
    u, _, v = np.linalg.svd(m)
    return u @ v


def _keys(curves, bones):
    """Rotation keys per bone channel: {(bone, property): {index: (frames, values)}}."""
    out = {}
    for c in curves:
        m = re.match(r'pose\.bones\["(.+?)"\]\.(rotation_\w+)$', c.data_path)
        if m and m[1] in bones and len(c.keyframe_points):
            co = np.empty(len(c.keyframe_points) * 2)
            c.keyframe_points.foreach_get("co", co)
            out.setdefault((m[1], m[2]), {})[c.array_index] = (co[0::2], co[1::2])
    return out


def _sole_points(rig, foot_sets, up):
    """Vertices of the feet from skinned and bone-parented meshes in the rest pose: {foot: [(bone, xyz, height)]} and the lowest height of the skin."""
    owner = {b: f for f, s in foot_sets.items() for b in s}
    pts, low = {f: [] for f in foot_sets}, None
    for o in bpy.data.objects:
        if o.type != "MESH" or not len(o.data.vertices):
            continue
        skinned = any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers)
        rigid = o.parent == rig and o.parent_type == "BONE" and o.parent_bone in rig.data.bones
        if not (skinned or rigid):
            continue
        V = np.empty(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", V)
        M = np.array(o.matrix_world)
        if rigid:  # where the object is when its bone rests
            b = rig.data.bones[o.parent_bone]
            tip = np.eye(4)
            tip[1, 3] = b.length
            M = np.array(rig.matrix_world) @ np.array(b.matrix_local) @ tip @ np.array(o.matrix_parent_inverse) @ np.array(o.matrix_basis)
        V = V.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
        z = V @ up
        if rigid:
            f = owner.get(o.parent_bone)
            if f:
                pts[f] += [(o.parent_bone, v, h) for v, h in zip(V, z)]
            continue
        low = z.min() if low is None else min(low, z.min())
        gn = {g.index: g.name for g in o.vertex_groups}
        for i in np.where(z < z.min() + 0.2 * np.ptp(z))[0]:
            w = {}
            for g in o.data.vertices[int(i)].groups:
                if gn.get(g.group) in owner and g.weight > 0:
                    w[gn[g.group]] = g.weight
            if w and sum(w.values()) > 0.5:
                b = max(w, key=w.get)
                pts[owner[b]].append((b, V[i], z[i]))
    return pts, low


def _outline(P, h, a, b, tol):
    """A few points that describe a sole: the extremes in eight directions among the vertices close to the lowest one."""
    k = np.where(h < h.min() + tol)[0]
    t = np.arange(8) * math.pi / 4
    d = np.cos(t)[:, None] * a + np.sin(t)[:, None] * b
    return sorted({int(k[(P[k] @ v).argmax()]) for v in d} | {int(h.argmin())})


def sample(rig, act, roles, plan, frames=None, step=None, floor=None, fps=None, cache=None):
    """Play the action and return plain arrays in the character frame: x right, y forward, z up, leg length 1, floor at 0.
    Facing is the mean facing of the hips during the clip, because many clips are turned against the rest pose."""
    cache = {} if cache is None else cache
    bones = list(rig.data.bones)
    names = [b.name for b in bones]
    ix = {n: i for i, n in enumerate(names)}
    B = {k: ix[v] for k, v in roles.items()}
    legs = [p + s for p in (("", "front_") if plan == "quadruped" else ("",)) for s in "LR"]
    leg = lambda r, f: f"front_{r}.{f[-1]}" if f.startswith("front_") else f"{r}.{f}"  # noqa: E731
    W0 = np.array(rig.matrix_world)
    rest = np.array([np.array(b.matrix_local) for b in bones])
    length = np.array([b.length for b in bones])
    head = rest[:, :3, 3] @ W0[:3, :3].T + W0[:3, 3]
    tail = (rest[:, :3, 3] + rest[:, :3, 1] * length[:, None]) @ W0[:3, :3].T + W0[:3, 3]
    H = lambda r: head[B[r]]  # noqa: E731
    notes = []
    # up is the world axis nearest to feet -> hips
    d = np.mean([H(leg("thigh", f)) - H(leg("foot", f)) for f in legs], 0)
    k = int(np.abs(d).argmax())
    up = np.eye(3)[k] * np.sign(d[k])
    if up[2] < 0.5:
        notes.append(f"the rig does not stand along world Z (its up is {'-' if up[k] < 0 else ''}{'XYZ'[k]}): fix the object rotation; measured along its own up axis")
    right0 = H("thigh.R") - H("thigh.L")
    right0 = _unit(right0 - (right0 @ up) * up)
    if plan == "quadruped":
        toes = np.mean([H("front_thigh.L"), H("front_thigh.R")], 0) - np.mean([H("thigh.L"), H("thigh.R")], 0)
    else:
        toes = np.sum([(head[B["toe." + f]] if "toe." + f in B else tail[B["foot." + f]]) - H("foot." + f) for f in legs], 0)
    flip = 1.0  # up x right points forward for a normal character
    if toes @ np.cross(up, right0) < -1e-9:
        flip = -1.0
        notes.append("left and right are swapped against the facing direction (negative scale, mirrored rig or .L/.R names on the wrong side)")
    fwd0 = flip * np.cross(up, right0)
    seg = float(np.mean([np.linalg.norm(H("thigh." + s) - H("shin." + s)) + np.linalg.norm(H("shin." + s) - H("foot." + s)) for s in "LR"]))
    ankle = float(np.mean([H("foot." + s) @ up for s in "LR"]))
    kids = {i: [j for j, b in enumerate(bones) if b.parent and ix[b.parent.name] == i] for i in range(len(names))}

    def below(i):
        return [i] + [x for c in kids[i] for x in below(c)]
    if "sole" not in cache:
        sets = {f: {names[i] for r in ("foot", "toe") if leg(r, f) in B for i in below(B[leg(r, f)])} for f in legs}
        cache["sole"] = _sole_points(rig, sets, up)
    pts, low = cache["sole"]
    L = seg + max(min(ankle - low, 0.2 * seg), 0.0) if low is not None else 1.09 * seg
    sole, from_mesh = {}, all(len(pts[f]) >= 4 for f in legs)
    for f in legs:
        F, T = B[leg("foot", f)], B.get(leg("toe", f))
        if len(pts[f]) >= 4:
            P0, h = np.array([p[1] for p in pts[f]]), np.array([p[2] for p in pts[f]])
            sole[f] = [(ix[pts[f][i][0]], P0[i]) for i in _outline(P0, h, fwd0, right0, 0.03 * L)]
        else:  # no mesh: heel, ball and toe tip dropped to the rest floor
            a, b = head[F], head[T] if T is not None else tail[F]
            z = low if low is not None else min(a @ up, b @ up) - (0.02 * L if T is not None else 0)
            drop = lambda p: p + (z - p @ up) * up  # noqa: E731, B023
            sole[f] = [(F, drop(a - 0.25 * (b - a))), (F, drop(b))] + ([(T, drop(tail[T]))] if T is not None else [])
    if not from_mesh:
        notes.append("no foot mesh found: sole points are guessed from the bones, floor numbers are good to about 2 % of the leg")
    rest_sole = min(float(p @ up) for f in legs for _, p in sole[f])
    own = float(W0[:3, 3] @ up)
    near, how = (0.0, "world zero") if abs(rest_sole) <= abs(rest_sole - own) else (own, "object origin")
    if floor is not None:
        base, how = float(floor), "given"
    elif abs(rest_sole - near) < 0.02 * L:
        base = near
    elif abs(rest_sole - near) < 0.15 * L:
        base, how = rest_sole, "sole in the rest pose"
    else:
        base, how = (0.0, "world zero") if abs(up[2]) > 0.5 else (own, "object origin")
        notes.append(f"the rest pose does not stand on a floor (sole {(rest_sole - base) / L:+.2f} leg lengths away): floor taken at {how}, give --floor if that is wrong")
    fps = fps or bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
    n = len(names)
    with _Player(rig, act) as pl:
        cur = _curves(act, pl.ad.action_slot)
        if not any((re.match(r'pose\.bones\["(.+?)"\]', c.data_path) or [0, ""])[1] in ix for c in cur):
            raise ValueError(f"action '{act.name}' has no keys for the bones of '{rig.name}'")
        times = [k.co[0] for c in cur if len(c.keyframe_points) for k in (c.keyframe_points[0], c.keyframe_points[-1])]
        full = (float(min(times)), float(max(times)))
        rng = tuple(float(x) for x in frames) if frames else tuple(act.frame_range) if act.use_frame_range else full
        t, st = _key_grid(cur, rng[0], rng[1], step)
        M, Wt, buf = np.empty((len(t), n, 4, 4)), np.empty((len(t), 4, 4)), np.empty(n * 16, np.float32)
        for i, f in enumerate(t):
            ev = rig.evaluated_get(pl.go(f))
            ev.pose.bones.foreach_get("matrix", buf)
            M[i] = buf.reshape(n, 4, 4).transpose(0, 2, 1)  # stored columns first
            Wt[i] = np.array(ev.matrix_world)
        keys = _keys(cur, ix)
    if act.use_frame_range and rng[1] < full[1] - 0.01 and not frames:
        notes.append(f"the action's manual range ends at {rng[1]:g} but its last key is {full[1]:g}: exporters that use the range drop the rest")
    X = Wt[:, None] @ M  # world
    r = X[:, B["thigh.R"], :3, 3] - X[:, B["thigh.L"], :3, 3]
    r = _unit(r - (r @ up)[:, None] * up)
    m = r.mean(0) if np.linalg.norm(r.mean(0)) > 0.5 else r[0]  # turning round in the clip: facing of the first frame
    right = _unit(m - (m @ up) * up) if np.linalg.norm(m) > 1e-6 else right0
    A = np.stack([right, flip * np.cross(up, right), up])  # world -> character
    mid = X[:, B["pelvis"], :3, 3].mean(0) if "pelvis" in B else X[..., :3, 3].mean((0, 1))
    zero = np.array([mid @ A[0], mid @ A[1], base])
    to = lambda p: (p @ A.T - zero) / L  # noqa: E731
    P = to(X[..., :3, 3])
    size = np.linalg.norm(M[..., :3, :3], axis=2)
    R = np.empty((len(t), n, 3, 3))
    Q0 = A @ _polar(W0[:3, :3])
    for i in range(len(t)):
        Q = Q0 if np.allclose(Wt[i], W0) else A @ _polar(Wt[i][:3, :3])
        R[i] = Q @ (M[i, :, :3, :3] / np.maximum(size[i][:, None, :], 1e-12) @ rest[:, :3, :3].transpose(0, 2, 1)) @ Q0.T  # turn from rest, in character axes
    par = np.array([ix[b.parent.name] if b.parent else -1 for b in bones])
    loc = np.empty_like(M)
    for i in range(n):
        rel = rest[i] if par[i] < 0 else np.linalg.inv(rest[par[i]]) @ rest[i]
        loc[:, i] = np.linalg.inv(np.broadcast_to(rel, (len(t), 4, 4)) if par[i] < 0 else M[:, par[i]] @ rel) @ M[:, i]
    ls = np.linalg.norm(loc[..., :3, :3], axis=2)
    S = dict(action=act.name, rig=rig.name, fps=float(fps) / st, step=float(st), frames=t, full=full, range=rng, cyclic=bool(act.use_cyclic), plan=plan, legs=legs, names=names, parent=par,
             roles=dict(roles), B=B, P=P, E=to(X[..., :3, 3] + X[..., :3, 1] * length[None, :, None]), R=R, turn=loc[..., :3, :3] / np.maximum(ls[..., None, :], 1e-12),
             move=loc[..., :3, 3] * (np.cbrt(abs(np.linalg.det(W0[:3, :3]))) / L), scale=ls, rest_P=to(head), rest_E=to(tail), rest_right=A @ right0, rest_fwd=A @ fwd0,
             turned=float(np.degrees(np.arccos(np.clip(right @ right0, -1, 1)))), deform=np.array([b.use_deform for b in bones]), leg_scene=L, unit=float(bpy.context.scene.unit_settings.scale_length or 1),
             axes=A, zero=zero, floor_from=how, sole_from_mesh=from_mesh, keys=keys, markers=[(m.name, float(m.frame)) for m in act.pose_markers], notes=notes)
    S["sole"] = {f: np.stack([np.einsum("tij,j->ti", R[:, b], to(p) - S["rest_P"][b]) + P[:, b] for b, p in sole[f]], 1) for f in legs}
    S["sole_rest"] = {f: np.array([to(p) for _, p in sole[f]]) for f in legs}
    return S


# ---------------------------------------------------------------------------------------------- limits
# id: (warn, fail, unit). Lengths are millimetres on a body with a 900 mm leg; the report shows them at the size of the character.
LIMITS = {
    "foot_slide": (21, 45, "mm per stance"), "floor_penetration": (10, 22, "mm"), "floating": (12, 25, "mm"), "foot_gap": (9, 25, "mm"),
    "hinge_backward": (4, 12, "deg"), "hinge_off_axis": (22, 33, "deg"), "joint_pop": (5, 8, "deg"), "rotation_jump": (25, 55, "deg in one frame"),
    "spike": (4.5, 9, "deg"), "stuck": (1, 2, "frames"), "key_flip": (1, 1e9, "keys"), "linear_spacing": (0.45, 1e9, "share of straight motion in the worst third of the body"),
    "balance": (18, 55, "mm outside the feet"), "fall_time": (1.6, 2.5, "x real gravity"), "hip_path": (1, 1e9, "signs"), "arm_leg_phase": (50, 110, "deg off"),
    "step_timing": (8, 14, "% of the cycle"), "twinning": (0.75, 1e9, "share"), "overlap": (1, 1e9, "chains in lockstep"), "timing": (1, 1e9, "signs"),
    "loop_key": (1, 1.0, "keys missing"), "loop_pop": (1.0, 4.0, "deg"), "loop_speed": (4, 10, "deg per frame"), "root_drift": (9, 27, "mm per cycle"),
    "scale_keys": (0.5, 4, "%"), "gait_speed": (1, 1e9, "signs"), "foot_roll": (1, 1e9, "feet")}
GAIT_WORDS = re.compile(r"(?i)(walk|run|jog|sprint|trot|canter|gallop|strafe|sneak|march|locomotion|stride)")
CYCLE_WORDS = re.compile(r"(?i)(idle|loop|cycle|cyclic)")
LOOP_WORDS = re.compile(r"(?i)(walk|run|idle|jog|sprint|trot|canter|gallop|cycle|loop|strafe|sneak|crawl|swim|fly|hover|climb|breath|stand|locomotion|stride)")
SHOT_WORDS = re.compile(r"(?i)(attack|punch|kick|slash|slice|chop|stab|jump|land|hit|hurt|pain|death|die|dying|dead|dodge|roll|throw|shoot|fire|reload|pick|take|equip|draw|open|"
                        r"block|parry|cast|cheer|wave|taunt|start|stop|get_?up|stand_?up|sit_?down|stand_?to|to_?stand|fall|knock|turn|interact|use|react|receive|recieve)")
AIR_WORDS = re.compile(r"(?i)(jump|leap|hop|fall|fly|swim|hang|climb|ladder|sit|lie|lying|ride|float|roll|flip|death|die|dying|dead|dodge|crawl|knock|get_?up|sleep|vault)")
LIMBS = (("thigh", "shin", "foot"), ("front_thigh", "front_shin", "front_foot"), ("upperarm", "forearm", "hand"))


class Report:
    def __init__(self, S, mm):
        self.S, self.mm, self.items, self.info = S, mm, [], {}

    def frame(self, i):
        return None if i is None else round(float(np.interp(i, np.arange(len(self.S["frames"])), self.S["frames"])), 2)

    def add(self, key, value, i=None, bone=None, advice="", span=None, status=None, limits=None, **more):
        """value in the unit of LIMITS (lengths: leg = 900). i: sample index of the worst frame."""
        warn, fail, unit = limits or LIMITS[key]
        value = float(value)
        status = status or ("FAIL" if value >= fail else "WARN" if value >= warn else "PASS")
        k = self.mm / 900 if unit.startswith("mm") else 1.0
        d = dict(id=key, status=status, value=round(value * k, 3 if abs(value * k) < 10 else 1), unit=unit, warn=round(warn * k, 2), fail=round(fail * k, 2) if fail < 1e8 else None)
        if i is not None:
            d["frame"] = self.frame(i)
        if span is not None:
            d["frames"] = [self.frame(span[0]), self.frame(span[1])]
        if bone:
            d["bone"] = bone
        if status != "PASS" and advice:
            d["advice"] = advice
        d.update({a: b for a, b in more.items() if b is not None})
        self.items.append(d)

    def worst(self, key, found, advice="", limits=None, **more):
        """found: [(value, sample, bone)]. Reports the worst one and lists other places above the warning limit."""
        found = sorted(found, key=lambda x: -x[0])
        v, i, bone = found[0] if found else (0.0, None, None)
        warn = (limits or LIMITS[key])[0]
        k = self.mm / 900 if (limits or LIMITS[key])[2].startswith("mm") else 1.0
        also = [[self.frame(j), b, round(float(x) * k, 1)] for x, j, b in found[1:9] if x >= warn]
        self.add(key, v, i if v > 0 else None, bone if v > 0 else None, advice, limits=limits, also=also or None, **more)

    def na(self, key, why):
        self.items.append(dict(id=key, status="N/A", why=why))


# ---------------------------------------------------------------------------------------------- small maths
def _rotvec(R):
    """Rotation matrices -> rotation vectors in degrees (0..180)."""
    R = np.asarray(R, float)
    c = np.clip((np.trace(R, axis1=-2, axis2=-1) - 1) / 2, -1, 1)
    v = np.stack([R[..., 2, 1] - R[..., 1, 2], R[..., 0, 2] - R[..., 2, 0], R[..., 1, 0] - R[..., 0, 1]], -1)
    s = np.linalg.norm(v, axis=-1) / 2
    a = np.arctan2(s, c)
    out = v / np.maximum(2 * s, 1e-12)[..., None] * a[..., None]
    near = c < -0.9999  # half a turn: the axis comes from the diagonal
    if near.any():
        d = np.sqrt(np.maximum((np.diagonal(R[near], axis1=-2, axis2=-1) + 1) / 2, 0))
        out[near] = _unit(d) * a[near][..., None]
    return np.degrees(out)


def _rel(R, i, j):
    """Turn from sample i to sample j, every bone: rotation vectors in degrees, in the bone's own axes."""
    return _rotvec(np.swapaxes(R[i], -1, -2) @ R[j])


def _runs(mask, least=1):
    """[(first, last)] of the True runs."""
    m = np.concatenate([[False], np.asarray(mask, bool), [False]]).astype(int)
    d = np.diff(m)
    return [(int(a), int(b) - 1) for a, b in zip(np.where(d == 1)[0], np.where(d == -1)[0]) if b - a >= least]


def _norm(v):
    return np.linalg.norm(v, axis=-1)


def _hull(P):
    """Convex hull of 2D points, counter-clockwise."""
    P = sorted(set(map(tuple, np.round(P, 6))))
    if len(P) < 3:
        return np.array(P)

    def half(Q):
        h = []
        for q in Q:
            while len(h) > 1 and (h[-1][0] - h[-2][0]) * (q[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(q)
        return h[:-1]
    return np.array(half(P) + half(P[::-1]))


def _outside(p, H):
    """Distance of a 2D point to a convex polygon, 0 inside."""
    if len(H) == 0:
        return 0.0
    a, b = H, np.roll(H, -1, 0)
    e = b - a
    t = np.clip(((p - a) * e).sum(1) / np.maximum((e ** 2).sum(1), 1e-18), 0, 1)
    if len(H) > 2 and (e[:, 0] * (p - a)[:, 1] - e[:, 1] * (p - a)[:, 0] >= -1e-12).all():
        return 0.0
    return float(_norm(p - (a + e * t[:, None])).min())


def _peaks(v, i0=0, gap=2, least=0.0):
    """Local maxima of a (T, B) table as [(value, sample, column)], best first; neighbours within `gap` samples of a better one are dropped."""
    out = []
    v = v.copy()
    while len(out) < 12:
        t, b = np.unravel_index(v.argmax(), v.shape)
        if v[t, b] <= least:
            break
        out.append((float(v[t, b]), int(t) + i0, int(b)))
        v[max(t - gap, 0):t + gap + 1] = 0
    return out


def _spikes(w, widths=(1, 2, 3)):
    """How far each sample leaves its curve and comes back within one to three samples. w: steps (T-1, B, D). Returns (T, B).
    The motion before and after is taken off. A bend in the same direction as the natural turn of the curve (an impact, a quick reversal)
    counts only for what goes beyond that turn; a bend against it cannot be natural and counts in full."""
    T, nb = len(w) + 1, w.shape[1]
    out = np.zeros((T, nb))
    for k in widths:
        if T < k + 5:
            break
        t = np.arange(1, T - k)
        i, o = w[t - 1], w[t + k - 1]  # way in, way out
        lo, hi = t - 2, t + k
        b, a = w[np.clip(lo, 0, T - 2)], w[np.clip(hi, 0, T - 2)]
        b, a = np.where((lo >= 0)[:, None, None], b, a), np.where((hi < T - 1)[:, None, None], a, b)
        m = (a + b) / 2
        size = _norm(i - o)
        d = (i - o) / np.maximum(size, 1e-9)[..., None]
        h = np.minimum(((i - m) * d).sum(-1), ((m - o) * d).sum(-1))
        for j in range(k - 1):  # the plateau must move like the surroundings
            h = np.minimum(h, size / 2 - _norm(w[t + j] - m))
        turn = ((b - a) * d).sum(-1)
        h = np.maximum(h - np.maximum(turn, 0) / 2 + np.maximum(-turn, 0) / 6 - _norm(b - a - turn[..., None] * d) / 3, 0)
        for j in range(k):
            out[t + j] = np.maximum(out[t + j], h)
    return out


# ---------------------------------------------------------------------------------------------- clip facts
class Clip:
    """Derived arrays that several checks share."""

    def __init__(self, S, kind="auto", leg_m=None):
        self.S, self.T, self.dt = S, len(S["frames"]), 1.0 / S["fps"]
        real = S["leg_scene"] * S["unit"]
        person = 0.35 <= real <= 1.6
        self.leg_m = float(leg_m) if leg_m else real if person else HUMAN_LEG
        self.size_note = None if leg_m or person else (f"the leg measures {real:.3g} m in the scene, not a person's size: gravity and speed are judged for a "
                                                       f"{HUMAN_LEG} m leg (--leg-m to change)")
        self.B, self.names, self.legs = S["B"], S["names"], S["legs"]
        R = S["turn"]
        self.w = _rotvec(np.swapaxes(R[:-1], -1, -2) @ R[1:])  # (T-1, B, 3) degrees per sample
        used = S["deform"].copy() if S["deform"].any() else np.ones(len(self.names), bool)
        for i in self.B.values():
            used[i] = True
        self.used = used
        self.act = np.maximum(_norm(self.w)[:, used].max(1), 100 * _norm(np.diff(S["P"], axis=0))[:, used].max(1))  # degrees or % of the leg per sample
        self.closed, self.root_motion, self.gait = False, False, None
        self._kind(kind)

    def _kind(self, kind):
        name = self.S["action"]
        frozen = _runs(self.act < 0.02, 2)
        self.tail = frozen[-1][0] if frozen and frozen[-1][1] == len(self.act) - 1 and frozen[-1][0] > 3 else None  # sample after which nothing moves
        gap = float((_norm(_rel(self.S["turn"], 0, -1)) * self.used).max())
        self.range_deg = float(_norm(_rotvec(np.swapaxes(self.S["turn"][:1], -1, -2) @ self.S["turn"]))[:, self.used].max())
        self.why = "given"
        if kind not in ("loop", "shot"):
            step = float(np.median(np.sort(self.act)[len(self.act) // 2:]))
            if self.S["cyclic"]:
                kind, self.why = "loop", "cyclic flag"
            elif CYCLE_WORDS.search(name) or LOOP_WORDS.search(name) and not SHOT_WORDS.search(name):
                kind, self.why = "loop", "clip name"
            elif SHOT_WORDS.search(name):
                kind, self.why = "shot", "clip name"
            else:
                kind, self.why = ("loop", "ends where it starts") if gap < max(2.0, 1.5 * step) and self.range_deg > 3 else ("shot", "ends in another pose")
        self.kind, self.loop = kind, kind == "loop"

    def leg(self, r, f):
        return f"front_{r}.{f[-1]}" if f.startswith("front_") else f"{r}.{f}"

    def bone(self, role):
        return self.names[self.B[role]] if role in self.B else role


# ---------------------------------------------------------------------------------------------- contacts
def _belt(sole, low, dt):
    """Ground speed (2,) of an in-place gait in leg lengths per second: the speed the planted feet share. Zero when the feet do not cycle."""
    V, back = [], []
    for f, p in sole.items():
        k = (p[1:, :, 2] + p[:-1, :, 2]).argmin(1)
        v = (p[1:] - p[:-1])[np.arange(len(k)), k, :2] / dt
        V.append(v[low[f][1:] & low[f][:-1]])
        back.append(v)
    X = np.concatenate(V)
    if len(X) < 4:
        return np.zeros(2)
    c = np.median(X, 0)
    for _ in range(8):
        k = _norm(X - c) < max(0.45, 0.6 * _norm(c))
        if k.sum() < 3:
            return np.zeros(2)
        n = np.median(X[k], 0)
        if _norm(n - c) < 1e-6:
            break
        c = n
    s = float(_norm(c))
    if s < 0.17:
        return np.zeros(2)
    u = c / s  # an in-place gait brings every foot back; a character that only drifts does not
    ret = [np.maximum(-(v @ u), 0).sum() > 0.4 * np.maximum(v @ u, 0).sum() for v in back]
    return c if sum(ret) >= 2 else np.zeros(2)


def contacts(C, marks=None, gate0=0.45):
    """Support phases of every foot. A loop with a closed seam is unrolled to two cycles, so that a stance across the seam stays whole.
    Returns dict(belt, speed, level, height, slip, mask, phases {foot: [(first, last)]}, n = samples per cycle or None, sole)."""
    S, dt = C.S, C.dt
    end = C.T if C.tail is None or not C.loop else C.tail + 1
    sole, n = {f: S["sole"][f][:end] for f in C.legs}, None
    if C.loop and end > 6 and C.closed:
        n = end - 1
        jump = S["P"][end - 1, C.B["pelvis"]] - S["P"][0, C.B["pelvis"]] if C.root_motion else np.zeros(3)
        sole = {f: np.concatenate([p[:-1], p + jump * [1, 1, 0]]) for f, p in sole.items()}
    T = len(next(iter(sole.values())))
    h = {f: sole[f][..., 2].min(1) for f in C.legs}
    level = min(float(np.percentile(h[f], 5)) for f in C.legs)
    r = max(int(round(0.3 / dt)), 1)  # each foot has its own support level at each moment: captured floors tilt, a foot may hover
    own = {f: np.minimum(np.maximum(np.min([np.concatenate([np.full(max(-k, 0), np.inf), h[f][max(k, 0):T + min(k, 0)], np.full(max(k, 0), np.inf)]) for k in range(-r, r + 1)], 0), level),
                         level + 0.075) for f in C.legs}
    low = {f: h[f] < own[f] + 0.035 for f in C.legs}
    belt = np.zeros(2) if C.root_motion else _belt(sole, low, dt)
    sp = float(_norm(belt))
    gate = max(gate0, 0.6 * sp)
    slip, phases = {}, {}
    for f in C.legs:
        p = sole[f]
        z = p[..., 2]
        near = z < np.minimum(h[f] + 0.012, own[f] + 0.06)[:, None]
        both = near[1:] & near[:-1]
        d = p[1:, :, :2] - p[:-1, :, :2] - belt * dt
        q = _norm(d) + np.where(both, 0, 1e6)
        k = q.argmin(1)
        slip[f] = np.where((q.min(1) < 1e5)[:, None], d[np.arange(T - 1), k], d[np.arange(T - 1), z[1:].argmin(1)])
        m = np.zeros(T, bool)
        if marks and f in marks:
            for a, b in marks[f]:
                for o in ([0, n] if n else [0]):
                    m[max(a + o, 0):min(b + o, T - 1) + 1] = True
            phases[f] = _runs(m, 2)
            continue
        s = _norm(slip[f]) / dt
        v = np.minimum(np.concatenate([[np.inf], s]), np.concatenate([s, [np.inf]]))
        on = False
        for t in range(T):
            on = (h[f][t] < own[f][t] + 0.045 and v[t] < 1.5 * gate) if on else (h[f][t] < own[f][t] + 0.03 and v[t] < gate)
            m[t] = on
        for a, b in _runs(~m):  # one lost frame inside a stance is noise
            if a == b and 0 < a < T - 1 and h[f][a] < own[f][a] + 0.045:
                m[a] = True
        phases[f] = _runs(m, 2)
    if sp > 0 and not marks:  # in-place gait, but this foot never moves with the ground of the other one: take its lowest stretch, the slide shows there
        for f in C.legs:
            if not phases[f]:
                back = (slip[f] / dt + belt) @ (belt / sp)
                low_ = h[f] < own[f] + 0.02
                r = [(a, b) for a, b in _runs(low_ & np.concatenate([[False], back > 0.25 * sp]) & np.concatenate([back > 0.25 * sp, [False]]), 3)]
                if r:
                    k = max(b - a for a, b in r)
                    phases[f] = [x for x in r if x[1] - x[0] >= 0.7 * k]
    mask = {f: np.zeros(T, bool) for f in C.legs}
    for f in C.legs:
        for a, b in phases[f]:
            mask[f][a:b + 1] = True
    return dict(belt=belt, speed=sp, level=level, height=h, slip=slip, mask=mask, phases=phases, gate=gate, n=n, T=T, sole=sole)


def _drift(s):
    """Largest distance between any two places of a path given by its steps (n, 2): (distance, i, j)."""
    c = np.concatenate([np.zeros((1, 2)), np.cumsum(s, 0)])
    d = _norm(c[:, None] - c[None])
    i, j = np.unravel_index(d.argmax(), d.shape)
    return float(d.max()), int(min(i, j)), int(max(i, j))


# ---------------------------------------------------------------------------------------------- feet
def check_feet(C, rep, K):
    S, dt = C.S, C.dt
    wrap = (lambda i: i % K["n"]) if K["n"] else (lambda i: i)
    air_ok = AIR_WORDS.search(S["action"]) is not None
    # slide: only the settled part of each support phase counts, not the frames in which the foot lands or rolls off
    found, fast, spans = [], 0.0, {}
    for f in C.legs:
        for a, b in K["phases"][f]:
            if K["n"] and a >= K["n"]:
                continue
            m = K["height"][f][a:b + 1]
            ok = m < np.percentile(m, 20) + 0.011
            st = K["slip"][f][a:b]
            if b - a >= 4:
                ok[0] = ok[-1] = False
                q = _norm(st)
                quick = max(2 * float(np.median(q)), 0.06 * dt)
                n = int(min(max(2, round(0.17 * (b - a))), max(round(0.12 / dt), 1)))
                for e in (range(1, n + 1), range(b - a - 1, b - a - 1 - n, -1)):  # landing and push-off: faster than the rest of the phase
                    for i in e:
                        if q[i - 1 if i <= n else i] <= quick:
                            break
                        ok[i] = False
            for r0, r1 in _runs(ok[1:] & ok[:-1], 2):
                d, i, j = _drift(st[r0:r1 + 1])
                fast = max(fast, float(_norm(st[r0:r1 + 1]).max()))
                k = wrap(a + r0 + i + (int(_norm(st[r0 + i:r0 + j]).argmax()) if j > i else 0))
                found.append((d * 900, k, C.bone(C.leg("foot", f))))
                spans[found[-1]] = (wrap(a + r0 + i), wrap(a + r0 + j))
    warn, fail, unit = LIMITS["foot_slide"]
    if not found:
        rep.na("foot_slide", "no foot stays on the floor long enough" if any(K["phases"].values()) else "no support phase found; give --floor or contact markers if there is one")
    else:
        rep.worst("foot_slide", found, span=spans[max(found)], per_frame=round(fast * rep.mm, 1), limits=(warn, 1e9 if air_ok else fail, unit),
                  advice="lock the foot to one place while it stands: IK target keyed at the first and last support frame; in an in-place cycle the ground speed must be the same on every support frame")
    # floor. Planted feet decide, a swinging toe that dips a little is the milder case
    blind = not S["sole_from_mesh"] and S["floor_from"] != "given"  # no foot mesh: only differences between support phases can be judged
    lo = {f: S["sole"][f][..., 2].min(1) for f in C.legs}
    stand = [(float(np.percentile(K["height"][f][a:b + 1], 20)), wrap(a + (b - a) // 2), C.bone(C.leg("foot", f))) for f in C.legs for a, b in K["phases"][f] if not K["n"] or a < K["n"]]
    ref = min((x[0] for x in stand), default=0.0) if blind else 0.0
    if blind:
        rep.na("floor_penetration", f"no foot mesh: the sole is guessed, so only height differences between support phases count (lowest support {ref * rep.mm:+.0f} mm from the floor); give --floor to judge it")
    else:
        found = [(-900 * h, i, b) for h, i, b in stand] + [(900 * (-float(lo[f].min()) - 0.012), int(lo[f].argmin()), C.bone(C.leg("foot", f))) for f in C.legs]
        rep.worst("floor_penetration", [x for x in found if x[0] > 0], deepest_mm=round(max(-min(float(v.min()) for v in lo.values()), 0) * rep.mm, 1), floor=S["floor_from"],
                  advice="lift the hips or the IK foot target; check that the floor is right (--floor)")
    warn, fail, unit = LIMITS["floating"]
    if not stand and air_ok:
        rep.na("floating", "the clip never stands on its feet")
    elif not stand:
        gap = min(float(v.min()) for v in lo.values())
        if blind or gap < warn / 900:
            rep.na("floating", "no support phase found")
        else:
            rep.add("floating", gap * 900, None, None, advice="the feet never reach the floor: lower the character or give --floor")
    else:
        room = 18 if blind else 0
        rep.worst("floating", [(900 * (h - ref), i, b) for h, i, b in stand if h > ref], limits=(warn + room, 1e9 if air_ok else fail + 1.5 * room, unit),
                  advice="the foot stands in the air: lower the hips or the IK target until the sole touches the floor")
    # gap between shin and foot, over-reach
    found, reach = [], (0.0, None, 0)
    P, R = S["P"], S["R"]
    for up_, mid, end in LIMBS:
        for s in "LR":
            r = [f"{x}.{s}" for x in (up_, mid, end)]
            if not all(x in C.B for x in r):
                continue
            a, b, c = (C.B[x] for x in r)
            for p, q in ((a, b), (b, c)):
                g = _norm(P[:, q] - P[:, p] - np.einsum("tij,j->ti", R[:, p], S["rest_P"][q] - S["rest_P"][p]))
                found += [(900 * v, i, C.names[q]) for v, i, _ in _peaks(g[:, None], gap=6)[:3]]
            if end != "hand":
                x = _norm(P[:, c] - P[:, a]) / (_norm(S["rest_P"][b] - S["rest_P"][a]) + _norm(S["rest_P"][c] - S["rest_P"][b]))
                if x.max() > reach[0]:
                    reach = (float(x.max()), C.names[c], int(x.argmax()))
    rep.worst("foot_gap", found, leg_stretch=round(reach[0], 4), stretched_at=rep.frame(reach[2]),
            advice="a limb bone has left the end of its parent: IK target out of reach or stray location keys; lower the hips or bring the target closer (hip to ankle below 0.99 of the leg)")


# ---------------------------------------------------------------------------------------------- hinges
def hinges(C):
    """Knees and elbows: bend, direction of the bend against the joint's own axis, and against the way pelvis and foot point."""
    S, out = C.S, []
    P, R, r0 = S["P"], S["R"], S["rest_P"]
    for up_, mid, end in LIMBS:
        for s in "LR":
            r = [f"{x}.{s}" for x in (up_, mid, end)]
            if not all(x in C.B for x in r):
                continue
            a, b, c = (C.B[x] for x in r)
            u0, v0 = _unit(r0[b] - r0[a]), _unit(r0[c] - r0[b])
            h0, arm = np.cross(u0, v0), end == "hand"
            rest_bend = float(np.degrees(np.arctan2(_norm(h0), u0 @ v0)))
            if rest_bend < (12 if arm else 5):  # straight in the rest pose: knees fold back, elbows fold forward
                h0 = np.cross(u0, S["rest_fwd"] if arm else -S["rest_fwd"])
            h0 = _unit(h0)
            u, v = _unit(P[:, b] - P[:, a]), _unit(P[:, c] - P[:, b])
            h = np.einsum("tij,j->ti", R[:, a], h0)
            h = _unit(h - (h * u).sum(1, keepdims=True) * u)
            x = np.cross(u, v)
            along, side = (x * h).sum(1), (x * np.cross(u, h)).sum(1)
            line = _unit(P[:, c] - P[:, a])
            k = _unit(P[:, b] - P[:, a] - ((P[:, b] - P[:, a]) * line).sum(1, keepdims=True) * line)  # the way the joint points now
            l0 = _unit(r0[c] - r0[a])
            k0 = r0[b] - r0[a] - ((r0[b] - r0[a]) @ l0) * l0 if rest_bend >= 5 else S["rest_fwd"] * (-1 if arm else 1)  # and in the rest pose
            out.append(dict(role=r, bones=(a, b, c), flex=np.degrees(np.arctan2(_norm(x), (u * v).sum(1))), az=np.degrees(np.arctan2(side, along)), along=along, side=side,
                            arm=arm, rest_bend=rest_bend, k=k, k0=_unit(k0), line=line))
    return out


def check_hinges(C, rep, H):
    if not H:
        for k in ("hinge_backward", "hinge_off_axis", "joint_pop"):
            rep.na(k, "no complete arm or leg in the bone map")
        return
    R = C.S["R"]
    back, off, pop = [], [], []
    for h in H:
        fx, az, name = h["flex"], h["az"], C.names[h["bones"][1]]
        w = np.sin(np.radians(fx))
        m = np.array([h["along"].sum(), h["side"].sum()])
        own = math.degrees(math.atan2(m[1], m[0])) if _norm(m) > 1e-6 else 0.0
        clear = _norm(m) > 0.5 * w.sum()  # the clip has one main bending direction
        dev = np.abs((az - own + 180) % 360 - 180)
        wrong = [np.abs(az) > 125] if not h["arm"] or abs(own) < 60 else []
        if clear:
            wrong.append(dev > 115)
        if not h["arm"]:  # pole flip: the knee looks away from both the foot and the pelvis
            seen = []
            for b in (C.B.get("pelvis"), h["bones"][2]):
                if b is not None:
                    g = np.einsum("tij,j->ti", R[:, b], h["k0"])
                    g = g - (g * h["line"]).sum(1, keepdims=True) * h["line"]
                    seen.append((_norm(g) > 0.3) & ((_unit(g) * h["k"]).sum(1) < math.cos(math.radians(115))))
            if len(seen) == 2:
                wrong.append(seen[0] & seen[1] & (fx > 8))
        for x in wrong:
            back += [(v, i, name) for v, i, _ in _peaks(np.where(x & (fx > 3), fx, 0)[:, None], gap=8)[:3]]
        # sideways: angle of the lower segment out of the plane in which this joint bends most of the time
        if clear and (not h["arm"] or np.median(fx) > 8):
            o = np.where(dev < 115, np.degrees(np.arcsin(np.clip(np.abs(w * np.sin(np.radians(az - own))), 0, 1))), 0)
            off += [(v, i, name) for v, i, _ in _peaks(o[:, None], gap=8)[:3]]
        # pop: the joint angle leaves its curve for one or two frames
        sg = np.where(dev > 115, -fx, fx) if clear else fx
        pop += [(v, i, name) for v, i, _ in _peaks(_spikes(np.diff(sg)[:, None, None], (1, 2)))[:4]]
    seen, uniq = set(), []
    for v, i, n in sorted(back, key=lambda x: -x[0]):
        if not any(n == m and abs(i - j) < 9 for j, m in seen):
            seen.add((i, n))
            uniq.append((v, i, n))
    rep.worst("hinge_backward", uniq,
            advice="the joint bends the wrong way: turn the pole target to the front of the knee (behind the elbow) or give the rest pose a small bend in the natural direction")
    rep.worst("hinge_off_axis", off, advice="the lower limb leaves its bending plane sideways: key a hinge on one axis only and turn the upper limb instead")
    rep.worst("joint_pop", pop, advice="the joint snaps for one or two frames, usually IK at full stretch: lower the hips by 1-2 % of the leg or use soft IK")


# ---------------------------------------------------------------------------------------------- curves
def check_curves(C, rep):
    S, w, T, names = C.S, C.w, C.T, C.names
    n = _norm(w) * C.used
    # one-frame jumps of a rotation that stay (flips)
    pad = np.concatenate([np.zeros((1, n.shape[1])), n, np.zeros((1, n.shape[1]))])
    near = np.maximum(pad[:-2], pad[2:])
    jump = np.where(n > 1.8 * near, n - near, 0)
    tips = np.ones(len(names))  # toes and fingers bend and straighten within two frames in real motion
    for r, i in C.B.items():
        if r.split(".")[0].endswith("toe") or r.startswith("hand"):
            for j in range(len(names)):
                k = j
                while k >= 0 and k != i:
                    k = S["parent"][k]
                if k == i and (j != i or not r.startswith("hand")):
                    tips[j] = 0.4
    found = _peaks(jump * np.where(jump > 100, 1, tips))
    rep.worst("rotation_jump", [(v, i + 1, names[b]) for v, i, b in found], turn=round(float(n[found[0][1], found[0][2]]), 1) if found else None,
              advice="the bone turns over between two frames: run the Euler filter, make neighbouring quaternion keys point the same way, or fix the gimbal lock with another rotation order")
    # spikes: one to three frames off the curve and back
    s = _spikes(w) * C.used * tips
    p = _spikes(np.diff(S["move"], axis=0) * 900) * C.used / 5.0  # 5 mm of a location key count like one degree
    q = np.maximum(s, p)
    own = np.median(q, 0)
    found = _peaks(np.maximum(q - 3 * own, 0))  # a clip with its own fine jitter gets room for it
    rep.worst("spike", [(v, i, names[b]) for v, i, b in found], own_median=round(float(own[found[0][2]]), 2) if found else None,
              advice="one key is off its curve: delete that key (Graph Editor), then look for a second one on a neighbouring bone")
    # frozen frames inside a movement, dead tail of a loop
    act, best, runs = C.act, (0, None, ""), []
    for a, b in _runs(act < 0.02):
        if a == 0 or b == len(act) - 1:
            continue
        k = b - a + 1
        if min(act[a - 1], act[b + 1]) > max(1.5, 0.35 * float(np.median(act))):
            runs.append([rep.frame(a), None, k])
            if k > best[0]:
                best = (k, (a, b + 1), "dead hold" if k > max(4, int(round(0.15 / C.dt))) else "repeated frames")
    if C.tail is not None and C.loop and len(act) - C.tail >= max(3, 0.06 * len(act)) and act[:C.tail].max() > 0.3 and C.tail > 5:
        rep.add("stuck", len(act) - C.tail, C.tail, span=(C.tail, C.T - 1), sign="dead tail", also=runs or None,
                advice=f"the cycle stands still from frame {rep.frame(C.tail)} to its end: a stray last key; set the action range to {rep.frame(0)}..{rep.frame(C.tail)}")
    elif act.max() < 0.02:
        rep.add("stuck", len(act), 0, span=(0, C.T - 1), sign="no movement", status="WARN", advice="nothing moves in this clip")
    else:
        rep.add("stuck", best[0], best[1][0] if best[1] else None, span=best[1], sign=best[2] or None, also=[r for r in runs if best[1] and r[0] != rep.frame(best[1][0])] or None, status="WARN" if best[2] == "dead hold" else None,
                advice="everything stops at once for several frames: let the pose drift by 1-3 % or stagger the stops" if best[2] == "dead hold" else
                "the same pose is repeated in the middle of a movement: delete the repeated keys (stepped interpolation, dropped frames of a capture)")
    # straight lines between poses: constant speed between keys, corners on the keys
    if T < 12:
        rep.na("linear_spacing", "clip too short")
    else:
        a = _norm(np.diff(w, axis=0))  # (T-2, B)
        travel = n.sum(0)
        span = _norm(_rotvec(np.swapaxes(S["turn"][:1], -1, -2) @ S["turn"])).max(0)
        big = C.used & (travel > 15) & (span > 6)
        left, right = np.concatenate([np.zeros((1, a.shape[1])), a[:-1]]), np.concatenate([a[1:], np.zeros((1, a.shape[1]))])
        corner = (np.maximum(left, right) < 0.25 * a) & (a > 0.04 * a.max(0)) & (np.maximum(n[1:], n[:-1]) > 0.15 * n.max(0))
        share = np.where(big, (a * corner).sum(0) / np.maximum(a.sum(0), 1e-9), 0)
        wt = travel * big
        o = np.argsort(-share)
        o = o[:int(np.searchsorted(np.cumsum(wt[o]), 0.34 * wt.sum())) + 1]  # the third of the movement that is most mechanical
        bad = [names[j] for j in np.argsort(-share * wt)[:4] if share[j] > LIMITS["linear_spacing"][0]]
        rep.add("linear_spacing", (share[o] * wt[o]).sum() / max(wt[o].sum(), 1e-9), None, bad[0] if bad else None, bones=bad[1:] or None,
                advice="parts move at constant speed between keys and turn corners on them: Bezier keys with ease, breakdowns off the half-way point")
    # keys
    flips, worst, gap = 0, None, 0.0
    for (b, prop), ch in S["keys"].items():
        if prop == "rotation_quaternion" and len(ch) == 4 and len({len(c[0]) for c in ch.values()}) == 1:
            q, t = np.stack([ch[i][1] for i in range(4)], 1), ch[0][0]
            k = np.where((q[1:] * q[:-1]).sum(1) < 0)[0]
        elif prop == "rotation_euler":
            k, t = np.zeros(0, int), None
            for c in ch.values():
                j = np.where(np.abs(np.diff(c[1])) > math.pi)[0]
                if len(j) > len(k):
                    k, t = j, c[0]
        else:
            continue
        if len(k):
            flips += len(k)
            gap = max(gap, float(np.diff(t)[k].max()))
            worst = worst or (b, float(t[k[0]]))
    if flips:
        rep.add("key_flip", flips, None, worst[0], at_key=worst[1], key_gap=round(gap, 2), limits=(1, 1 if gap > 1.5 else 1e9, "keys"),
                advice="neighbouring rotation keys sit on opposite signs (quaternion) or half a turn apart (Euler): the bone spins between them at any other frame rate; run the discontinuity (Euler) filter")
    else:
        rep.add("key_flip", 0)
    s = np.abs(S["scale"] - 1).max(2) * C.used
    t, b = np.unravel_index(s.argmax(), s.shape)
    rep.add("scale_keys", 100 * s[t, b], t, names[b], animated=bool(np.ptp(S["scale"][:, b], axis=0).max() > 1e-3),
            advice="bone scale keys: delete the scale channels unless squash and stretch is wanted; many engine rigs drop them, and children inherit them")


# ---------------------------------------------------------------------------------------------- loop
def check_loop(C, rep):
    """Closing key, seam pose, seam speed, travel per cycle. Must run before contacts(): sets C.closed and C.root_motion."""
    S, w, used, names = C.S, C.w, C.used, C.names
    pel = C.B.get("pelvis", 0)
    travel = S["P"][-1, pel] - S["P"][0, pel]
    flat, lift = float(_norm(travel[:2])), abs(float(travel[2]))
    C.root_motion = flat > 0.3
    if not C.loop or C.T < 6:
        for k in ("loop_key", "loop_pop", "loop_speed", "root_drift"):
            rep.na(k, f"not a loop ({C.why}); --kind loop to check the seam" if not C.loop else "clip too short")
        return
    turn = _rel(S["turn"], -1, 0)  # what is still missing at the end
    g = _norm(turn) * used
    seam, b = float(g.max()), int(g.argmax())
    last, first = w[-1], w[0]
    # does the missing piece look like the next step of the movement? then the closing key was dropped
    m = (last + first) / 2
    big = used & (g > 0.25 * seam)
    fit = float((turn[big] * m[big]).sum() / max(math.sqrt((turn[big] ** 2).sum() * (m[big] ** 2).sum()), 1e-12)) if big.any() else 0.0
    size = float(_norm(turn[big]).sum() / max(_norm(m[big]).sum(), 1e-12)) if big.any() else 0.0
    pace = (_norm(last) + _norm(first)) / 2
    mov = used & (pace > max(0.15, 0.1 * float(pace[used].max())))
    lack = np.percentile(g[mov] / pace[mov], (25, 50, 75)) if mov.sum() > 2 else np.zeros(3)  # frames of movement that each moving bone lacks: 0 in a closed loop, also with a pop
    key = seam > 0.4 and 0.35 < size < 4.5 and 0.3 < lack[1] < 4 and (fit > 0.6 or lack[0] > 0.6 and lack[2] < 3)
    typical = float(np.median(np.sort(g[used])[-max(int(used.sum()) // 2, 1):]))
    if C.why == "clip name" and not key and size > 4.5 and seam > 25 and typical > 8:  # a take that is named like a cycle
        C.kind, C.loop, C.why = "shot", False, f"named like a loop, but its ends are {seam:.0f} deg apart"
        rep.na("loop_key", C.why)
        rep.add("loop_pop", seam, C.T - 1, names[b], status="WARN", advice="named like a loop, but the last pose is far from the first: cut it to whole cycles if it must repeat, else ignore this line")
        for x in ("loop_speed", "root_drift"):
            rep.na(x, C.why)
        return
    if key:
        k = max(int(round(math.sqrt(size * lack[1]))), 1)
        rep.add("loop_key", k, C.T - 1, names[b], limits=(1, 1 if seam > 2.0 else 9, "keys missing"), step_deg=round(seam, 2),
                advice=f"the last key is not the first pose again, about {k} frame(s) are missing at the end: key the first pose on frame {round(float(S['frames'][-1]) + k * S['step'], 2):g} and export the action "
                       "with that key; only the scene's playback range stops one frame earlier")
        for x in ("loop_pop", "loop_speed"):
            rep.na(x, "the step at the seam is a missing closing key, see loop_key")
    else:
        rep.add("loop_key", 0, None, None, seam_deg=round(seam, 3))
        val = max(seam, lift * 900 / 5.0)  # 5 mm of height count like one degree
        rep.add("loop_pop", val, C.T - 1, names[b] if seam >= lift * 180 else names[pel], seam_deg=round(seam, 2), height_mm=round(lift * rep.mm, 1),
                advice="the pose jumps from the last to the first key: copy the first pose to the last frame of every channel (root travel excepted) and smooth the frames before it")
        C.closed = val < LIMITS["loop_pop"][1]
        acc = _norm(np.diff(w, axis=0))
        kink = (_norm(first - last) - np.percentile(acc, 95, axis=0)) * used
        i = int(kink.argmax())
        rep.add("loop_speed", max(float(kink[i]), 0) if C.closed else 0, 0, names[i], speed_in=round(float(_norm(last[i])), 2), speed_out=round(float(_norm(first[i])), 2),
                advice="the pose closes but the speed changes at the seam: make the F-curves cyclic and match the tangents of the first and last key")
    if C.root_motion:
        way = math.degrees(math.atan2(travel[0], travel[1]))
        rep.add("root_drift", min(abs((way - a + 180) % 360 - 180) for a in (0, 90, 180, -90)), None, names[pel], limits=(8, 20, "deg off the line of travel"), travel_m=round(flat * C.leg_m, 3),
                direction_deg=round(way, 1), advice="the root travels askew to the facing direction, so the repeated cycle walks a slanted line: correct the root path or the facing")
    else:
        rep.add("root_drift", flat * 900, C.T - 1, names[pel],
                advice="an in-place cycle must end where it started: remove the slope of the root and hip location curves (every repeat walks further away, then snaps back)")


# ---------------------------------------------------------------------------------------------- gait
def _harmonic(x):
    """Size, phase in degrees and purity of the first harmonic of one cycle."""
    c = np.fft.rfft(x - x.mean())
    return 2 * abs(c[1]) / len(x), math.degrees(np.angle(c[1])), float(abs(c[1]) ** 2 / max((np.abs(c[1:]) ** 2).sum(), 1e-18))


def _landing(h, n):
    """Moment (samples, fractional) at which a foot comes down, from its height over one cycle of n samples; None when it hardly lifts."""
    h = h[:n]
    lo, up = np.percentile(h, (5, 98))
    if up - lo < 0.012:
        return None
    cut = lo + 0.25 * (up - lo)
    r = _runs(np.concatenate([h, h]) < cut, 2)
    r = [x for x in r if 0 < x[0] < n + 1 and x[1] - x[0] < n]
    if not r:
        return None
    a = max(r, key=lambda x: x[1] - x[0])[0]
    y0, y1 = h[(a - 1) % n], h[a % n]
    return (a - (cut - y1) / max(y0 - y1, 1e-9)) % n


def check_gait(C, rep, K):
    """Speed, cadence, step timing, hip path, arm swing. Fills C.gait."""
    S, dt, P = C.S, C.dt, C.S["P"]
    pel = C.B["pelvis"]
    go = P[-1, pel, :2] - P[0, pel, :2]
    speed = K["speed"] if K["speed"] > 0 else float(_norm(go)) / ((C.T - 1) * dt) if _norm(go) > 0.5 else 0.0
    strikes = {f: [a for a, b in K["phases"][f] if a > 0 and (K["n"] is None or a <= K["n"])] for f in C.legs}
    why, cyc = None, None
    if speed < 0.2 or not (C.loop or GAIT_WORDS.search(S["action"])):
        why = "no walking or running found"
    elif K["n"]:  # cycles per loop from the swing of the two thighs against each other
        d = [P[:K["n"], C.B["shin." + x]] - P[:K["n"], C.B["thigh." + x]] for x in "LR"]
        q = np.unwrap(np.arctan2(d[0][:, 1], -d[0][:, 2])) - np.unwrap(np.arctan2(d[1][:, 1], -d[1][:, 2]))
        f = np.abs(np.fft.rfft(q - q.mean()))[1:7]
        if np.degrees(np.ptp(q)) < 8:
            why = "the legs do not swing"
        else:
            cyc = K["n"] / (int(f.argmax()) + 1)
    elif not strikes["L"] or not strikes["R"]:
        why = "no clear footfalls of both feet"
    else:
        gaps = [b - a for f in "LR" for a, b in zip(strikes[f], strikes[f][1:])]
        cyc = float(np.median(gaps)) if gaps else 2.0 * abs(strikes["L"][0] - strikes["R"][0])
        why = "less than one step in the clip" if cyc < 6 else None
    if why:
        for k in ("gait_speed", "step_timing", "hip_path", "arm_leg_phase", "foot_roll"):
            rep.na(k, why)
        return
    whole = [b - a + 1 for f in "LR" for a, b in K["phases"][f] if a > 0 and b < K["T"] - 1]
    duty = float(np.median(whole)) / cyc if whole else None
    v, per = speed * C.leg_m, cyc * dt
    froude, stride = v * v / (G * C.leg_m), v * per
    way = -K["belt"] if K["speed"] > 0 else go
    heading = math.degrees(math.atan2(way[0], way[1]))  # 0 = forward, 90 = to the right
    x = S["action"].lower()
    name = "walk" if "walk" in x or "sneak" in x else "run" if re.search(r"run|sprint|jog|gallop|canter", x) else "walk" if (duty or 0.6) > 0.5 else "run"
    C.gait = dict(name=name, cycle=cyc, v=v)
    rep.info.update(gait=name, speed_mps=round(v, 2), stride_m=round(stride, 2), stride_per_leg=round(stride / C.leg_m, 2), cadence_spm=round(120 / per), duty=round(duty, 2) if duty else None,
                    froude=round(froude, 2), heading_deg=round(heading), cycle_frames=round(cyc, 1), root_motion=K["speed"] == 0)
    signs = []
    if S["plan"] == "biped" and abs(heading) < 45:  # step length people take at this speed, sizes compared at equal Froude number
        vn = v / math.sqrt(C.leg_m / 0.89)
        want = (0.575 * vn ** 0.49 if name == "walk" else 0.43 * vn ** 0.83) * C.leg_m / 0.89
        r = stride / 2 / want
        rep.info["step_vs_people"] = round(r, 2)
        if not 0.62 < r < 1.6:
            signs.append(f"step {stride / 2:.2f} m, people take {want:.2f} m at this speed: {'long and slow' if r > 1 else 'short and hurried'}")
    if name == "walk" and froude > 0.6:
        signs.append(f"a walk at Froude {froude:.2f}: people run above 0.5")
    if name == "run" and froude < 0.25:
        signs.append(f"running steps at Froude {froude:.2f}: slower than a walk")
    rep.add("gait_speed", len(signs), signs=signs or None, advice="change the cycle length or the stride, then move the character at info.speed_mps")
    if S["plan"] != "biped" and name != "walk":
        rep.na("step_timing", "gallop and canter are uneven by nature")
    else:
        worst, seen = (0.0, None, None, None), 0
        for a, b in [("L", "R")] + ([("front_L", "front_R")] if "front_L" in C.legs else []):
            if K["n"] and abs(cyc - K["n"]) < 0.5:  # one cycle: landings from the height curves, finer than whole frames
                x, y = (_landing(K["height"][f], K["n"]) for f in (a, b))
                pairs, slack = ([] if x is None or y is None else [(x, (y - x) % cyc)]), 25
            else:
                ys = [y + o for y in strikes[b] for o in (-cyc, 0, cyc)]
                pairs = [(x, min(y - x for y in ys if y > x)) for x in strikes[a] if any(y > x for y in ys)]
                pairs, slack = [(x, d) for x, d in pairs if d <= cyc], 50  # half a frame of rounding is no fault
            for x, d in pairs:
                seen += 1
                e = abs(d / cyc - 0.5) * 100 - slack / cyc
                if e > worst[0]:
                    worst = (e, b, int(x + d), round(100 * d / cyc))
        if not seen:
            rep.na("step_timing", "no clear footfalls of both feet")
        else:
            rep.add("step_timing", worst[0], worst[2] % K["n"] if K["n"] and worst[2] is not None else worst[2], C.bone(C.leg("foot", worst[1])) if worst[1] else None, split=f"{worst[3]}:{100 - worst[3]}" if worst[1] else None,
                    advice="left and right steps do not take the same time, it reads as a limp: move the contact of one side to half of the cycle")
    n = int(round(cyc))
    if C.T <= n:
        rep.na("hip_path", "less than one cycle")
        rep.na("arm_leg_phase", "less than one cycle")
    else:
        z = P[:n + 1, pel, 2]
        z = (z - np.linspace(0, z[-1] - z[0], n + 1))[:-1]
        amp, f, signs = float(np.ptp(z)), np.abs(np.fft.rfft(z - z.mean())), []
        if S["plan"] == "biped":
            if amp < 0.006:
                signs.append(f"hips glide: only {amp * rep.mm:.0f} mm up and down")
            if amp > (0.13 if name == "walk" else 0.2):
                signs.append(f"hips bounce {amp * rep.mm:.0f} mm")
            if len(f) > 2 and f[2] < f[1] and amp > 0.01:
                signs.append("hips rise once per cycle, not once per step")
        rep.info["hip_bob_mm"] = round(amp * rep.mm, 1)
        rep.add("hip_path", len(signs), int(z.argmax()), C.names[pel], bob_mm=round(amp * rep.mm, 1), signs=signs or None,
                advice="the hips go up and down twice per cycle: lowest with both feet down in a walk, lowest at mid-stance in a run")
        if not all(f"{r}.{s}" in C.B for r in ("upperarm", "forearm", "thigh", "shin") for s in "LR"):
            rep.na("arm_leg_phase", "no arms in the bone map")
        elif abs(heading) > 60:
            rep.na("arm_leg_phase", "only judged when the character moves forward")
        else:
            worst, amps = (0.0, None), []
            for s in "LR":
                ang = []
                for r, e in (("upperarm", "forearm"), ("thigh", "shin")):
                    d = P[:n, C.B[f"{e}.{s}"]] - P[:n, C.B[f"{r}.{s}"]]
                    ang.append(np.degrees(np.unwrap(np.arctan2(d[:, 1], -d[:, 2]))))
                (a1, p1, c1), (_, p2, _) = _harmonic(ang[0]), _harmonic(ang[1])
                amps.append(round(2 * a1))
                if a1 > 2.5 and c1 > 0.5:
                    e = abs((p1 - p2) % 360 - 180)
                    if e > worst[0]:
                        worst = (e, s)
            rep.add("arm_leg_phase", worst[0], None, C.bone(f"upperarm.{worst[1]}") if worst[1] else None, swing_deg=amps, sign="arms hardly swing" if max(amps) <= 5 else None,
                    advice="an arm swings against the leg of its own side: shift the arm keys by half a cycle")
    bad = []
    if name == "walk" and S["plan"] == "biped" and abs(heading) < 45 and strikes["L"] and strikes["R"]:
        for f in "LR":
            y = S["sole_rest"][f] @ S["rest_fwd"]
            z = K["sole"][f][strikes[f][0], :, 2]
            if z[int(y.argmin())] - z[int(y.argmax())] > 0.02:
                bad.append(f)
        rep.add("foot_roll", len(bad), strikes[bad[0]][0] % K["n"] if bad and K["n"] else strikes[bad[0]][0] if bad else None, C.bone(f"foot.{bad[0]}") if bad else None,
                advice="a walking foot lands on the heel and leaves the floor with the toe; toe first reads as sneaking")
    else:
        rep.na("foot_roll", "only judged for a forward walk with clear footfalls")


# ---------------------------------------------------------------------------------------------- body
def com(C):
    """Centre of mass (T, 3) from segment masses (de Leva 1996, mean of both sexes, rounded); None without a full body."""
    P, B, E = C.S["P"], C.B, C.S["E"]
    if not all(r in B for r in ["pelvis"] + [f"{r}.{s}" for r in ("thigh", "shin", "foot", "upperarm", "forearm") for s in "LR"]):
        return None
    neck = P[:, B["neck"]] if "neck" in B else (P[:, B["upperarm.L"]] + P[:, B["upperarm.R"]]) / 2
    hips = (P[:, B["thigh.L"]] + P[:, B["thigh.R"]]) / 2
    top = P[:, B["head"]] + 0.12 * _unit(P[:, B["head"]] - hips) if "head" in B else neck
    parts = [(0.497, hips * 0.52 + neck * 0.48), (0.081, top)]
    for s in "LR":
        at = lambda r: P[:, B[f"{r}.{s}"]]  # noqa: E731, B023
        hand = at("hand") if f"hand.{s}" in B else E[:, B[f"forearm.{s}"]]
        parts += [(0.027, (at("upperarm") + at("forearm")) / 2), (0.022, 0.35 * at("forearm") + 0.65 * hand), (0.142, 0.58 * at("thigh") + 0.42 * at("shin")),
                  (0.043, 0.56 * at("shin") + 0.44 * at("foot")), (0.014, C.S["sole"][s].mean(1))]
    return sum(x * p for x, p in parts) / sum(x for x, _ in parts)


def check_body(C, rep, K):
    S, dt = C.S, C.dt
    X = com(C)
    if S["plan"] != "biped" or X is None:
        rep.na("balance", "judged for bipeds with arms and legs only")
    elif K["speed"] > 0 or (C.gait and C.gait["v"] > 0.3) or AIR_WORDS.search(S["action"]):
        rep.na("balance", "judged only for clips that stand")
    else:
        v = np.gradient(X[:, :2], dt, axis=0)
        w0 = math.sqrt(G / C.leg_m / max(float(np.median(X[:, 2])), 0.3))
        slow, out = _norm(v) < 0.5, np.zeros(C.T)
        for t in range(min(C.T, K["T"])):
            pts = [K["sole"][f][t, :, :2] for f in "LR" if K["mask"][f][t]]
            pts += [S["P"][t, C.B[f"shin.{s}"], :2][None] for s in "LR" if S["P"][t, C.B[f"shin.{s}"], 2] < 0.15]  # kneeling: the knee carries too
            if pts and slow[t]:  # where the body would come to rest: place plus speed
                out[t] = _outside(X[t, :2] + v[t] / w0, _hull(np.concatenate(pts)))
        k = max(int(round(0.25 / dt)), 3)
        if C.T < k or not slow.any():
            rep.na("balance", "no slow phase")
        else:
            hold = np.array([out[i:i + k].min() for i in range(C.T - k + 1)])
            i = int(hold.argmax())
            rep.add("balance", hold[i] * 900, i + k // 2, C.bone("pelvis"), advice="the centre of mass stays outside the feet: move the hips back over the standing foot or let the body take a step")
    # airborne
    low = np.min([S["sole"][f][..., 2].min(1) for f in C.legs], 0)
    z = (X if X is not None else S["P"][:, C.B["pelvis"]])[:, 2]
    best = None
    for a, b in _runs(low > max(K["level"], 0) + 0.03) if C.gait is None else []:
        a, b = max(a - 1, 0), min(b + 1, C.T - 1)
        if (b - a) * dt < 0.2 or b - a < 5 or a == 0 or b == C.T - 1 or best is not None and b - a <= best[1] - best[0]:
            continue
        x, y = np.arange(a + 1, b) * dt, z[a + 1:b]
        q = np.polyfit(x - x.mean(), y, 2)
        best = (a, b, -2 * q[0] * C.leg_m, float(y.max() - (z[a] + z[b]) / 2), float(np.std(y - np.polyval(q, x - x.mean())) / max(np.ptp(y), 1e-9)))
    if best is None:
        rep.na("fall_time", "never airborne for 0.2 s" if C.gait is None else "not judged for a gait: hip_path covers it")
    else:
        a, b, g, rise, res = best
        need = 2 * math.sqrt(max(2 * rise * C.leg_m, 0) / G)
        more = dict(span=(a, b), air_s=round((b - a) * dt, 2), rise_m=round(rise * C.leg_m, 2), real_air_s=round(need, 2), gravity=round(g, 1), off_parabola=round(res, 3))
        if rise < 0.05 or g <= 0.5:
            rep.add("fall_time", 9.9, (a + b) // 2, C.bone("pelvis"), status="WARN", advice="the feet leave the floor but the body does not rise and fall: right only when the engine moves the character up and down", **more)
        else:
            r = g / G
            rep.add("fall_time", max(r, 1 / r), a + int(z[a:b + 1].argmax()), C.bone("pelvis"), ratio=round(r, 2), **more,
                    advice=f"{'floats' if r < 1 else 'falls too fast'}: {rise * C.leg_m:.2f} m of rise needs {need:.2f} s in the air = {need / dt:.0f} frames, the clip takes {b - a}")
    _twins(C, rep)
    _timing(C, rep)


def _twins(C, rep):
    """Both arms doing the same at the same time, seen from the chest."""
    S, B = C.S, C.B
    if not all(f"{r}.{s}" in B for r in ("upperarm", "forearm") for s in "LR") or "chest" not in B:
        rep.na("twinning", "no arms in the bone map")
        return
    M = np.eye(3) - 2 * np.outer(S["rest_right"], S["rest_right"])
    Cr = np.swapaxes(S["R"][:, B["chest"]], 1, 2)
    pose, span, q = [], 0.0, np.zeros(3)
    for r in ("upperarm", "forearm"):
        L, R = Cr @ S["R"][:, B[r + ".L"]], M @ (Cr @ S["R"][:, B[r + ".R"]]) @ M
        pose.append(_norm(_rotvec(np.swapaxes(L, 1, 2) @ R)).mean())
        x, y = _rotvec(np.swapaxes(L[:1], 1, 2) @ L), _rotvec(np.swapaxes(R[:1], 1, 2) @ R)
        span = max(span, _norm(x).max(), _norm(y).max())
        x, y = x - x.mean(0), y - y.mean(0)
        q += ((x * y).sum(), (x ** 2).sum(), (y ** 2).sum())
    if span < 15:
        rep.na("twinning", "the arms hardly move")
        return
    val = float(2 * q[0] / max(q[1] + q[2], 1e-12)) * (1.0 if np.mean(pose) < 35 else 0.7)
    if AIR_WORDS.search(S["action"]) and val >= LIMITS["twinning"][0]:
        rep.na("twinning", "both arms together are natural in this kind of move")
        return
    rep.add("twinning", max(val, 0), None, C.bone("upperarm.L"), pose_difference_deg=round(float(np.mean(pose)), 1),
            advice="both arms do the same thing at the same time: offset one side by 2-4 frames and give it another pose")


def _timing(C, rep):
    """One-shot clips: starts from rest, wind-up, settle; and do the parts of the arm chain follow each other."""
    S, B, dt = C.S, C.B, C.dt
    P = S["P"]
    ends = [r for r in ("hand.L", "hand.R", "head", "foot.L", "foot.R") if r in B]
    v = {r: _norm(np.diff(P[:, B[r]], axis=0)) / dt for r in ends}
    r = max(v, key=lambda x: v[x].max())
    s = v[r]
    pk, top = int(s.argmax()), float(s.max())
    if C.loop or C.gait or top < 1.0 or C.T < 8:
        for k in ("timing", "overlap"):
            rep.na(k, "judged for one-shot actions" if C.loop or C.gait else "no fast action")
        return
    a = b = pk
    while a > 0 and s[a - 1] > 0.25 * top:
        a -= 1
    while b < len(s) - 1 and s[b + 1] > 0.25 * top:
        b += 1
    allv = np.max(list(v.values()), 0)
    end, start = float(allv[-1]) / top, float(allv[0]) / top
    rel = P[:, B[r]] - P[:, B["pelvis"]]
    u = _unit(rel[b + 1] - rel[a])
    signs = []
    if end > 0.3:
        signs.append(f"the clip ends at {100 * end:.0f} % of its top speed: no settle")
    if start > 0.35 and pk > 2:
        signs.append(f"starts at {100 * start:.0f} % of its top speed")
    rep.add("timing", len(signs), C.T - 1 if end > 0.3 else 0, C.names[B[r]], signs=signs or None, frames_of=dict(before=a, action=b - a + 1, settle=C.T - 2 - b),
            windup_mm=round(float(max(((rel[0] - rel[:a + 1]) @ u).max(), 0)) * rep.mm), top_speed_mps=round(top * C.leg_m, 1),
            advice="a one-shot starts from rest or from a blend pose, winds up against the action and needs 6-15 frames to settle")
    if not r.startswith("hand"):
        rep.na("overlap", "the action is not led by an arm")
        return
    lo, hi = max(a - 4, 0), min(b + 5, len(s))
    at = {}
    for x in ("pelvis", "chest", "upperarm" + r[-2:], "forearm" + r[-2:], r):
        if x in B:
            y = _norm(_rotvec(np.swapaxes(S["R"][lo:hi, B[x]], 1, 2) @ S["R"][lo + 1:hi + 1, B[x]]))
            if y.max() > 3 and len(y) > 4:
                i, o = int(y.argmax()), 0.0
                if 0 < i < len(y) - 1:
                    o = float(np.clip(0.5 * (y[i - 1] - y[i + 1]) / min(y[i - 1] - 2 * y[i] + y[i + 1], -1e-9), -0.5, 0.5))
                at[x] = lo + i + o
    if len(at) < 3:
        rep.na("overlap", "fewer than three parts take part")
        return
    wide = max(at.values()) - min(at.values())
    rep.add("overlap", 1 if wide < 0.6 else 0, int(round(min(at.values()))), C.names[B[r]], peak_frames={x: rep.frame(y) for x, y in at.items()}, spread_frames=round(wide, 1),
            advice="hips, chest, arm and hand reach top speed on the same frame: let each part follow its parent by 1-2 frames")


# ---------------------------------------------------------------------------------------------- all together
def marker_contacts(S, legs):
    """{foot: [(first, last)]} from pose markers such as LFootDown / LFootUp or front_L_down / front_L_up. None when there are none."""
    ev = []
    for n, t in S["markers"]:
        x = re.sub(r"([a-z])([A-Z])", r"\1 \2", re.sub(r"^([LR])(Foot|Heel|Toe)", r"\1 \2", n)).lower()
        side = "L" if re.search(r"(^|[^a-z])(l|left)([^a-z]|$)", x) else "R" if re.search(r"(^|[^a-z])(r|right)([^a-z]|$)", x) else None
        if side and re.search(r"(foot|step|down|up|plant|contact|heel|toe|strike|lift)", x):
            ev.append((float(t), ("front_" if "front" in x else "") + side, bool(re.search(r"(up|lift|off)\W*$", x))))
    out = {}
    for f in legs:
        e = sorted((t, u) for t, s, u in ev if s == f)
        if len({u for _, u in e}) < 2:
            continue  # footstep events alone say when, not how long
        run, r = (S["frames"][0] if e[0][1] else None), []
        for t, u in e + [(S["frames"][-1], True)]:
            if u and run is not None:
                r.append((run, t))
            run = None if u else t if run is None else run
        out[f] = [tuple(int(np.abs(S["frames"] - t).argmin()) for t in x) for x in r]
    return out or None


def analyse(S, kind="auto", leg_m=None, planted=None):
    """All checks on the arrays of sample(). planted: {foot: [[first, last frame], ...]} replaces the detected support phases. Returns (report, Clip, contacts)."""
    if len(S["frames"]) < 4:
        raise ValueError(f"action '{S['action']}' has only {len(S['frames'])} frames in {S['range'][0]:g}..{S['range'][1]:g}: nothing to measure")
    C = Clip(S, kind, leg_m)
    rep = Report(S, C.leg_m * 1000)
    check_loop(C, rep)
    marks, src = marker_contacts(S, C.legs) if S["markers"] else None, "motion"
    if marks:
        src = "markers"
    if planted:
        bad = [f for f in planted if f not in C.legs]
        if bad:
            raise ValueError(f"contacts for unknown feet {bad}; feet of this rig: {C.legs}")
        marks, src = {f: [tuple(int(np.abs(S["frames"] - float(t)).argmin()) for t in x) for x in v] for f, v in planted.items()}, "given"
    K = contacts(C, marks)
    check_feet(C, rep, K)
    check_hinges(C, rep, hinges(C))
    check_curves(C, rep)
    check_gait(C, rep, K)
    check_body(C, rep, K)
    order = list(LIMITS)
    rep.items.sort(key=lambda d: order.index(d["id"]))
    n = K["n"]
    phases = {f: [[rep.frame(a % n if n else a), rep.frame(b % n if n else b)] for a, b in K["phases"][f] if not n or a < n] for f in C.legs}
    fails, warns = ([d["id"] for d in rep.items if d["status"] == s] for s in ("FAIL", "WARN"))
    notes = list(S["notes"]) + ([C.size_note] if C.size_note else [])
    if S["turned"] > 20:
        notes.append(f"the clip faces {S['turned']:.0f} deg away from the rest pose: the character turns by that angle in the engine unless its root rotation is baked into the pose")
    return dict(action=S["action"], rig=S["rig"], verdict="FAIL" if fails else "WARN" if warns else "PASS", kind=C.kind, kind_from=C.why, plan=S["plan"],
                frames=[round(float(S["frames"][0]), 3), round(float(S["frames"][-1]), 3)], samples=C.T, fps=round(S["fps"], 3), seconds=round((C.T - 1) * C.dt, 3), leg_m=round(C.leg_m, 3),
                fails=fails, warns=warns, checks=rep.items, info=rep.info, contacts=dict(source=src, phases=phases), notes=notes), C, K


# ---------------------------------------------------------------------------------------------- entry
FEET_HELP = '{"thigh.L": "bone", "shin.L": "bone", "foot.L": "bone", "thigh.R": "bone", "shin.R": "bone", "foot.R": "bone"}'


def _json(v, what):
    if not isinstance(v, str):
        return v
    try:
        if os.path.isfile(v):
            with open(v, encoding="utf-8") as f:
                return json.load(f)
        return json.loads(v)
    except (OSError, ValueError) as e:
        raise ValueError(f"--{what}: give a JSON file or JSON text ({e})") from None


def _import(path):
    import _live_guard
    _live_guard.require_background("importing a clip file")
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".blend":
        _live_guard.open_blend(path)
        return
    _live_guard.reset_empty()
    if ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".bvh":
        bpy.ops.import_anim.bvh(filepath=path, axis_forward="-Z", axis_up="Y", update_scene_fps=True)
    else:
        raise ValueError(f"cannot read {ext}: use .blend, .fbx, .glb, .gltf or .bvh")


def _find_rig(name):
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if name:
        o = bpy.data.objects.get(name)
        if o is None or o.type != "ARMATURE":
            raise ValueError(f"no armature object '{name}'; armatures here: {[a.name for a in arms]}")
        return o
    if len(arms) != 1:
        raise ValueError(f"give --rig; armatures here: {[a.name for a in arms]}")
    return arms[0]


def _find_actions(rig, action, all_):
    bones = {b.name for b in rig.data.bones}

    def fits(a):
        return any(re.match(r'pose\.bones\["(.+?)"\]', f.data_path) and re.match(r'pose\.bones\["(.+?)"\]', f.data_path)[1] in bones for s in a.slots for f in _curves(a, s))
    if all_:
        out = [a for a in bpy.data.actions if fits(a)]
        if not out:
            raise ValueError(f"no action animates the bones of '{rig.name}'")
        return out
    if action:
        a = bpy.data.actions.get(action)
        if a is None:
            raise ValueError(f"no action '{action}'; actions for this rig: {[x.name for x in bpy.data.actions if fits(x)][:40]}")
        return [a]
    ad = rig.animation_data
    if ad is None or ad.action is None:
        raise ValueError(f"'{rig.name}' has no active action: give --action NAME or --all; actions for this rig: {[x.name for x in bpy.data.actions if fits(x)][:40]}")
    return [ad.action]


def _roles(ob, map=None):
    W = ob.matrix_world
    if abs(W.determinant()) < 1e-18:
        raise ValueError(f"'{ob.name}' has zero scale")
    blist = [dict(name=b.name, parent=b.parent.name if b.parent else None, head=tuple(W @ b.head_local), tail=tuple(W @ b.tail_local), deform=b.use_deform) for b in ob.data.bones]
    roles, plan, notes = find_roles(blist, _json(map, "map"))
    lost = [f"{r}.{s}" for r in ("thigh", "shin", "foot") for s in "LR" if f"{r}.{s}" not in roles]
    return roles, plan, notes, lost, [b["name"] for b in blist]


def measure(ob, act, map=None, kind="auto", frames=None, subframes=1, floor=None, fps=None, leg_m=None, contacts=None, cache=None):
    """Sample and judge one action: (arrays, report, Clip, contacts, bone roles). Also used by clip_sheet.py."""
    roles, plan, notes, lost, names = _roles(ob, map)
    if lost:
        raise ValueError(f"cannot find the bones for {lost} in '{ob.name}' by name: give --map with {FEET_HELP} (arms: upperarm, forearm, hand; quadruped front legs: front_thigh, front_shin, "
                         f"front_foot; also pelvis, chest, head). Bones: {names[:60]}")
    given = _json(contacts, "contacts")
    S = sample(ob, act, roles, plan, frames, 1.0 / int(subframes) if int(subframes) > 1 else None, floor, fps, cache)
    S["notes"] = notes + S["notes"]
    planted = given.get(act.name, None if any(isinstance(v, dict) for v in given.values()) else given) if given else None
    return (S, *analyse(S, kind, leg_m, planted), roles)


def run(rig=None, action=None, all=False, file=None, map=None, show_map=False, kind="auto", frames=None, subframes=1, floor=None, fps=None, leg_m=None, contacts=None,
        full=False, out=None, **_):
    if file:
        _import(file)
    ob = _find_rig(rig)
    if show_map:
        roles, plan, notes, lost, names = _roles(ob, map)
        return dict(ok=not lost, rig=ob.name, plan=plan, map=roles, missing=lost, unused=[n for n in names if n not in roles.values()][:80], notes=notes)
    acts = _find_actions(ob, action, all)
    clips, cache, skipped, roles = [], {}, [], {}
    for a in acts:
        try:
            _S, r, _C, _K, roles = measure(ob, a, map, kind, frames, subframes, floor, fps, leg_m, contacts, cache)
        except ValueError as e:
            if len(acts) == 1 or "nothing to measure" not in str(e):
                raise
            skipped.append(f"{a.name}: a pose, not a clip")
            continue
        clips.append(r)
    if not clips:
        raise ValueError(f"nothing to measure: {skipped}")
    res = dict(ok=not any(c["fails"] for c in clips), rig=ob.name, plan=clips[0]["plan"], map=roles, clips=clips)
    if skipped:
        res["skipped"] = skipped
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)
    if full:
        return res
    short = []
    for c in clips:
        d = {k: v for k, v in c.items() if k not in ("checks", "contacts", "rig", "plan", "fails", "warns")}
        d["findings"] = [x for x in c["checks"] if x["status"] in ("FAIL", "WARN")]
        d["passed"] = [x["id"] for x in c["checks"] if x["status"] == "PASS"]
        d["not_checked"] = {x["id"]: x["why"] for x in c["checks"] if x["status"] == "N/A"}
        short.append(d)
    return dict(res, clips=short, **({"report": os.path.abspath(out)} if out else {}))


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _bpyx as bx
    p = bx.parser(__doc__)
    p.add_argument("--rig", help="armature object (default: the only one)")
    p.add_argument("--action", help="action name (default: the active one)")
    p.add_argument("--all", action="store_true", help="every action that animates this rig")
    p.add_argument("--file", help="read a .fbx .glb .bvh .blend first (headless only)")
    p.add_argument("--map", help="JSON file or text {role: bone} to replace or add bone roles")
    p.add_argument("--show-map", action="store_true", help="only print the bone roles found")
    p.add_argument("--kind", default="auto", choices=["auto", "loop", "shot"])
    p.add_argument("--frames", type=float, nargs=2, help="first and last frame (default: the action's own range)")
    p.add_argument("--subframes", type=int, default=1, help="samples per frame")
    p.add_argument("--floor", type=float, help="height of the floor in scene units")
    p.add_argument("--fps", type=float, help="playback rate (default: scene)")
    p.add_argument("--leg-m", type=float, help="real leg length in metres when the scene is not in metres")
    p.add_argument("--contacts", help="JSON file or text {foot: [[first, last frame], ...]} for L, R, front_L, front_R")
    p.add_argument("--full", action="store_true", help="print passed checks and contacts too")
    p.add_argument("--out", help="write the full report as JSON")
    bx.cli(run, p)
