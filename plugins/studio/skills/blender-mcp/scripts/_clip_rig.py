"""_clip_rig - the bpy side of gait_clip.py: find a body in an armature, turn segment rotations into keys, read the result back.

Everything is done in armature space with the character's own axes, so object rotation, scale (also negative) and position do not matter.
Body space: x = character's left, y = back, z = up, origin on the ground under the hips, unit = leg length (thigh + shank + ankle height).
"""
import math
import re

import bpy
import numpy as np
from bpy_extras import anim_utils
from mathutils import Matrix, Quaternion, Vector

from _gait import hull_low, limb, rz, unit

SIDES = ("L", "R")
PART = {  # normalized core name -> role
    "hips": "pelvis", "pelvis": "pelvis", "neck": "neck", "head": "head",
    "shoulder": "clav", "clavicle": "clav", "collar": "clav", "collarbone": "clav",
    "upperarm": "uarm", "arm": "uarm", "uparm": "uarm", "bicep": "uarm", "forearm": "farm", "lowerarm": "farm", "elbow": "farm",
    "hand": "hand", "wrist": "hand", "palm": "hand",
    "thigh": "thigh", "upleg": "thigh", "upperleg": "thigh", "hip": "thigh", "shin": "shank", "leg": "shank", "calf": "shank", "lowerleg": "shank", "knee": "shank",
    "foot": "foot", "ankle": "foot", "toe": "toe", "toebase": "toe", "toes": "toe", "ball": "toe",
}
RIGIFY = {"pelvis": "torso", "neck": "neck", "head": "head", "clav": "shoulder.{s}", "uarm": "upper_arm_fk.{s}", "farm": "forearm_fk.{s}", "hand": "hand_fk.{s}",
          "thigh": "thigh_fk.{s}", "shank": "shin_fk.{s}", "foot": "foot_fk.{s}", "toe": "toe_fk.{s}"}
RIGIFY_PROBE = {"uarm": "ORG-upper_arm.{s}", "farm": "ORG-forearm.{s}", "hand": "ORG-hand.{s}", "thigh": "ORG-thigh.{s}", "shank": "ORG-shin.{s}", "foot": "ORG-foot.{s}",
                "toe": "ORG-toe.{s}"}
FINGER = re.compile(r"(thumb|index|middle|ring|pinky|pinkie|little|finger|f_)")
SKIP = re.compile(r"(^|[^a-z])(ik|pole|poletarget|twist|roll|ctrl|mch|vis|tweak|target|end|nub|helper|socket|weapon)([^a-z]|$)")


def split(name):
    """'mixamorig:LeftUpLeg' -> ('upleg', 'L'); 'DEF-upper_arm.L.001' -> ('upperarm', 'L')."""
    n = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower()
    n = re.sub(r"^(mixamorig\d*:|def[-_]|org[-_]|cc_base_|bip0*1[ _]?|b_|bn_|bone_|jnt_|j_)", "", n)
    side = ""
    for pat, s in ((r"(^left_?|_?left$|^l[_.\- ]|[_.\- ]l$|\.l\.|_l_|_left_)", "L"), (r"(^right_?|_?right$|^r[_.\- ]|[_.\- ]r$|\.r\.|_r_|_right_)", "R")):
        if re.search(pat, n):
            side = s
            n = re.sub(pat, "_", n, count=1)
            break
    core = re.sub(r"[^a-z0-9]", "", n)
    return re.sub(r"(?<=[a-z])0*(\d*)$", r"\1", core), side


def find_roles(arm, given=None):
    """{role: bone name or list}. Roles: root, pelvis, spine [..], neck [..], head and clav/uarm/farm/hand/thigh/shank/foot/toe + '.L'/'.R'."""
    B = arm.data.bones
    roles = {}
    rigify = "thigh_fk.L" in B and "torso" in B
    if rigify:
        for r, n in RIGIFY.items():
            for s in SIDES if "{s}" in n else ("",):
                name = n.format(s=s)
                if r == "toe" and name not in B:
                    name = f"toe.{s}"
                if name in B:
                    roles[r + ("." + s if s else "")] = name
        roles["spine"] = [b.name for b in B if re.match(r"spine_fk(\.\d+)?$", b.name)]
        roles["neck"] = [roles["neck"]] if "neck" in roles else []
        roles["root"] = "root" if "root" in B else None
    else:
        for skip in (True, False):  # helper bones only when nothing better carries the name
            for b in B:
                low = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", b.name).lower()
                if skip and SKIP.search(low):
                    continue
                core, side = split(b.name)
                if FINGER.search(core):
                    continue
                part = PART.get(core) or PART.get(re.sub(r"\d+$", "", core))
                if not part or (part in ("pelvis", "neck", "head")) != (side == ""):
                    continue
                key = part + ("." + side if side else "")
                if part == "neck":
                    if skip:
                        roles.setdefault("neck", []).append(b.name)
                elif key not in roles:
                    roles[key] = b.name
        roles.setdefault("neck", [])
    given = dict(given or {})
    for k, v in given.items():
        for n in v if isinstance(v, list) else [v]:
            if n and n not in B:
                raise ValueError(f"role map: bone '{n}' for '{k}' is not in '{arm.name}'")
        roles[k] = v
    for s in SIDES:  # the shank is the bone between thigh and foot when the names are unusual
        t, f = roles.get(f"thigh.{s}"), roles.get(f"foot.{s}")
        if t and f and f"shank.{s}" not in roles:
            ch = [b.name for b in B[f].parent_recursive]
            if t in ch and ch.index(t) >= 1:
                roles[f"shank.{s}"] = ch[ch.index(t) - 1]
    if not rigify:
        th = [B[roles[f"thigh.{s}"]] for s in SIDES if roles.get(f"thigh.{s}")]
        head = B[roles["head"]] if roles.get("head") else (B[roles["neck"][-1]] if roles["neck"] else None)
        if len(th) == 2 and "pelvis" not in given:  # the bone that carries both legs and the spine
            up = [b.name for b in th[0].parent_recursive]
            common = [b.name for b in th[1].parent_recursive if b.name in up]
            if head:
                common = [n for n in common if n == head.name or n in [b.name for b in head.parent_recursive]] or common
            if common:
                roles["pelvis"] = common[0]
        if roles.get("pelvis") and head and "spine" not in given:
            ch = [b.name for b in head.parent_recursive]
            if roles["pelvis"] in ch:
                ch = ch[:ch.index(roles["pelvis"])][::-1]
                arms = [B[roles[f"{p}.{s}"]] for s in SIDES for p in ("clav", "uarm") if roles.get(f"{p}.{s}")]
                last = max((i for i, n in enumerate(ch) if arms and all(n in [q.name for q in a.parent_recursive] for a in arms)), default=len(ch) - 1 - len(roles["neck"]))
                roles["spine"], roles["neck"] = ch[:last + 1], ch[last + 1:]
        roles.setdefault("spine", [])
        if roles.get("pelvis") and "root" not in given:
            p = B[roles["pelvis"]].parent_recursive
            roles["root"] = p[-1].name if p else None
    return {k: v for k, v in roles.items() if v}, rigify


def leg_controls(arm, roles):
    """IK legs: {side: (foot control, pole control or None)} for shins solved by an IK constraint whose target is a bone of the rig."""
    out = {}
    for s in SIDES:
        for r in ("shank", "foot"):
            n = roles.get(f"{r}.{s}")
            for c in arm.pose.bones[n].constraints if n else ():
                if c.type == "IK" and not c.mute and c.influence > 0 and c.target == arm and c.subtarget:
                    out[s] = (c.subtarget, c.pole_subtarget if c.pole_target == arm and c.pole_subtarget else None)
    return out


class Rig:
    """Rest geometry of one character plus everything needed to write a clip on it."""

    def __init__(self, arm, role_map=None, ground=None, leg_m=None, need_legs=True):
        self.arm, self.notes = arm, []
        self.B = B = arm.data.bones
        given = dict(role_map or {})
        self.roles, self.rigify = find_roles(arm, given)
        if need_legs:
            miss = [f"{p}.{s}" for s in SIDES for p in ("thigh", "shank", "foot") if f"{p}.{s}" not in self.roles] + ([] if "pelvis" in self.roles else ["pelvis"])
            if miss:
                raise ValueError(f"no bone found for {', '.join(miss)} in '{arm.name}': pass --roles roles.json with {{\"{miss[0]}\": \"bone name\", ...}} "
                                 "(--show-roles prints what was found)")
        self.ik = {} if self.rigify else leg_controls(arm, self.roles)
        self.rest = {b.name: np.array(b.matrix_local) for b in B}
        self._axes()
        self._legs(ground, leg_m) if need_legs else None

    # ---- axes and size
    def head(self, n):
        return self.rest[n][:3, 3]

    def tail(self, n):
        b = self.B[n]
        return np.array(b.tail_local)

    def role(self, r):
        return self.roles.get(r)

    def _axes(self):
        r = self.roles
        W = np.array(self.arm.matrix_world)[:3, :3]
        sc = np.linalg.norm(W, axis=0)
        if sc.min() <= 1e-9:
            raise ValueError(f"'{self.arm.name}' has a zero scale axis")
        if sc.max() / sc.min() > 1.02:
            raise ValueError(f"'{self.arm.name}' has a non-uniform scale {np.round(sc, 3).tolist()}: feet cannot stay planted, apply the scale first (Ctrl+A > Scale)")
        self.scale = float(sc.mean())
        self.mirrored = np.linalg.det(W) < 0
        feet = np.mean([self.head(r[f"foot.{s}"]) for s in SIDES], 0) if "foot.L" in r else self.head(r["pelvis"])
        top = self.head(r["head"]) if "head" in r else (self.head(r["spine"][-1]) if r.get("spine") else self.head(r["pelvis"]))
        v = top - feet
        k = int(np.argmax(np.abs(v)))
        up = np.zeros(3)
        up[k] = np.sign(v[k])
        wu = W @ up
        if wu[2] / np.linalg.norm(wu) < 0.94:
            self.notes.append("the object is tilted: the clip is built upright in the rig's own axes")
        th = [self.head(r[f"thigh.{s}"]) for s in SIDES] if "thigh.L" in r else None
        fwd = np.zeros(3)
        for s in SIDES:
            f, t = r.get(f"foot.{s}"), r.get(f"toe.{s}")
            if f:
                e = self.head(t) if t else self.tail(f)
                q = e - self.head(f)
                q = q - up * (q @ up)
                if np.linalg.norm(q) > 1e-9:
                    fwd += q / np.linalg.norm(q)
        if th is not None:
            side = th[0] - th[1]
            side = side - up * (side @ up)
            across = np.cross(up, side)  # up x left = back
            if np.linalg.norm(fwd) < 0.3:
                fwd = -across
            sg = np.sign(-across @ fwd) or 1.0
            if sg < 0:  # .L sits on the character's right side
                self.notes.append("bones named L are on the character's right side: sides are taken from the geometry")
                for k_ in [k_ for k_ in r if k_.endswith(".L")]:
                    a, b = k_, k_[:-1] + "R"
                    r[a], r[b] = r.get(b), r[a]
                self.ik = {"L": self.ik.get("R"), "R": self.ik.get("L")} if self.ik else {}
                self.ik = {k_: v_ for k_, v_ in self.ik.items() if v_}
            fwd = -across * sg
        fwd = fwd - up * (fwd @ up)
        fwd = fwd / np.linalg.norm(fwd)
        self.A = np.stack([np.cross(up, fwd), -fwd, up], 1)  # columns left, back, up in armature space

    def b(self, v):
        """Armature space point -> body space."""
        return (np.asarray(v, float) - self.O) @ self.A / self.L

    def _legs(self, ground, leg_m):
        r = self.roles
        hip = np.array([self.head(r[f"thigh.{s}"]) for s in SIDES])
        knee = np.array([self.head(r[f"shank.{s}"]) for s in SIDES])
        ank = np.array([self.head(self.foot_joint(s)) for s in SIDES])
        l1, l2 = np.linalg.norm(knee - hip, axis=1), np.linalg.norm(ank - knee, axis=1)
        if min(l1.min(), l2.min()) < 1e-6 * max(l1.max(), l2.max()):
            raise ValueError("a leg bone has no length")
        if abs(l1.sum() / l2.sum() - 1) > 1.5:
            self.notes.append("thigh and shank lengths differ by more than 2.5 times: check the role map")
        up = self.A[:, 2]
        pts = [self._foot_points(s) for s in SIDES]
        self.from_mesh = all(len(p) > 8 for p, _ in pts)
        if not self.from_mesh:
            n = [len(p) for p, _ in pts]
            if max(n) > 8:  # one half modelled, the other one mirrored by a modifier
                i = int(np.argmax(n))
                P, T = pts[i]
                m = hip.mean(0)
                x = self.A[:, 0]
                pts[1 - i] = (P - 2 * ((P - m) @ x)[:, None] * x, T)
                self.from_mesh = True
        if self.from_mesh:
            lows = [float((p @ up).min()) for p, _ in pts]
        else:
            ends = [self.tail(r[f"toe.{s}"]) if f"toe.{s}" in r else self.tail(r[f"foot.{s}"]) for s in SIDES]
            lows = [float(min(e @ up, a @ up - 0.02 * (l1 + l2).mean())) for e, a in zip(ends, ank)]
            self.notes.append("no mesh is skinned to the feet: heel and sole are guessed from the bones")
        g = min(lows) if ground is None else float(ground)
        ah = float(np.mean(ank @ up)) - g
        self.L = float(np.mean(l1 + l2) + ah)
        m = hip.mean(0)
        self.O = m + up * (g - m @ up)
        self.world = self.L * self.scale
        self.leg_m = leg_m or (self.world if 0.30 <= self.world <= 3.0 else 0.90)
        if not leg_m and self.leg_m != self.world:
            self.notes.append(f"the leg measures {self.world:.4g} m in the world: timing is taken for a 0.9 m leg (--leg-m overrides)")
        J = {"hip": self.b(hip), "knee": self.b(knee), "ankle": self.b(ank)}
        geo = {"hip": J["hip"], "l1": l1 / self.L, "l2": l2 / self.L, "ankle_h": ah / self.L, "hip_z": 1.0}
        self.yaw0, self.pitch0, soles, toes, heels, balls, wid = [], [], [], [], [], [], []
        for i, s in enumerate(SIDES):
            a = J["ankle"][i]
            toe = r.get(f"toe.{s}")
            tip = self.b(self.head(toe)) if toe else self.b(self.tail(r[f"foot.{s}"]))
            h = (tip - a)[:2]
            if np.linalg.norm(h) < 0.02:
                h = np.array([0.0, -1.0])
            h = h / np.linalg.norm(h)
            self.yaw0.append(math.atan2(h[0] * (1 if i == 0 else -1), -h[1]))  # toe-out of the rest pose
            if self.from_mesh:
                P, T = pts[i]
                q = self.b(P)
                f = (q[:, :2] - a[:2]) @ h
                c = (q[:, :2] - a[:2]) @ np.array([-h[1], h[0]])
                z = q[:, 2]
                low = z < z.min() + 0.45 * max(ah / self.L, 0.03)
                wid.append(np.ptp(c[low]) if low.any() else 0.08)
            else:
                ln = max(np.linalg.norm((tip - a)[:2]), 0.05)
                end = self.b(self.tail(toe)) if toe else tip + np.r_[h * ln * 0.2, 0]
                fe = float((end - a)[:2] @ h)
                f, z, T = np.array([-0.35 * ln, 0.0, ln, fe]), np.zeros(4), np.array([False, False, False, True])
                low = z < 1
                wid.append(0.45 * ln)
            hull = hull_low(np.c_[f, z])
            e = np.diff(hull, axis=0)
            j = int(np.argmax(np.linalg.norm(e, axis=1)))
            pit = math.degrees(math.atan2(e[j][1], e[j][0])) if len(e) else 0.0
            self.pitch0.append(pit if 3.0 < abs(pit) < 60 else 0.0)
            if self.pitch0[-1]:
                t = math.radians(-pit)
                dz = z - a[2]
                f, z = f * math.cos(t) - dz * math.sin(t), f * math.sin(t) + dz * math.cos(t)
                z = z - z.min()
                hull = hull_low(np.c_[f, z])
            soles.append(hull)
            if toe:
                b = np.array([float((tip - a)[:2] @ h), max(float(tip[2]), 0.004)])
                T = T & (f > b[0] - 0.01) if self.from_mesh else T
                if T.sum() >= (3 if self.from_mesh else 1):
                    toes.append(hull_low(np.r_[np.c_[f, z][T], [[b[0], 0.0]]]))
                    heels.append(np.c_[f, z][~T] if (~T).any() else hull)
                    balls.append(b)
        if any(self.pitch0):
            self.notes.append(f"the soles are not level in the rest pose ({', '.join(f'{p:.0f}' for p in self.pitch0)} deg): the clip levels them")
        geo["sole"] = soles[0] if len(soles[0]) >= len(soles[1]) else soles[1]
        has = len(toes) == 2
        if has and max(np.ptp(t[:, 0]) for t in toes) < 0.02:
            has = False
        geo["toe"] = toes[0] if has else None
        geo["ball"] = np.mean(balls, 0) if has else None
        geo["heel_part"] = hull_low(heels[0]) if has else None
        geo["foot_w"] = float(np.mean(wid))
        geo["min_width"] = min(1.08 * geo["foot_w"], 0.32)
        if not has:  # one rigid foot: tip over the toe end, so give it the pitch that lifts the ankle as much as a bending foot would
            f1 = geo["sole"][:, 0].max()
            geo["pitch_scale"] = float(np.clip(0.62 * 0.19 / max(f1, 0.05), 0.35, 0.75))
        self.has_toe = has
        self.geo = geo
        self._upper(J)

    def foot_joint(self, s):
        """Bone whose head is the ankle: the foot bone, also when it is an IK control placed at the ankle."""
        return self.roles[f"foot.{s}"]

    def _foot_points(self, s):
        """(armature-space vertices of the foot, mask of those that belong to the toe bone)."""
        r = self.roles
        names = {f"foot.{s}": set(), f"toe.{s}": set()}
        for k in names:
            n = r.get(k)
            if not n:
                continue
            if self.rigify:
                names[k] = {f"DEF-{k}"}
                continue
            names[k] = {n} | {c.name for c in self.B[n].children_recursive}
        names[f"foot.{s}"] -= names[f"toe.{s}"]
        P, T = [], []
        inv = np.linalg.inv(np.array(self.arm.matrix_world))
        for ob in bpy.context.scene.objects:
            if ob.type != "MESH":
                continue
            if ob.parent == self.arm and ob.parent_type == "BONE":
                for k in names:
                    if ob.parent_bone in names[k] and len(ob.data.vertices):
                        co = np.zeros(len(ob.data.vertices) * 3)
                        ob.data.vertices.foreach_get("co", co)
                        pb = self.arm.pose.bones[ob.parent_bone]
                        rel = np.array(pb.matrix.inverted() @ self.arm.matrix_world.inverted() @ ob.matrix_world)
                        M = self.rest[ob.parent_bone] @ rel
                        P.append((np.c_[co.reshape(-1, 3), np.ones(len(co) // 3)] @ M.T)[:, :3])
                        T.append(np.full(len(co) // 3, k.startswith("toe")))
                continue
            if not any(m.type == "ARMATURE" and m.object == self.arm for m in ob.modifiers) and not (ob.parent == self.arm and ob.parent_type == "ARMATURE"):
                continue
            idx = {g.index: ("toe" if g.name in names[f"toe.{s}"] else "foot") for g in ob.vertex_groups if g.name in names[f"toe.{s}"] | names[f"foot.{s}"]}
            if not idx:
                continue
            co, tt = [], []
            for v in ob.data.vertices:
                w = {"toe": 0.0, "foot": 0.0}
                tot = 0.0
                for g in v.groups:
                    tot += g.weight
                    if g.group in idx:
                        w[idx[g.group]] += g.weight
                if tot > 0 and (w["toe"] + w["foot"]) > 0.5 * tot:
                    co.append(v.co[:])
                    tt.append(w["toe"] > w["foot"])
            if co:
                M = inv @ np.array(ob.matrix_world)
                P.append((np.c_[np.array(co), np.ones(len(co))] @ M.T)[:, :3])
                T.append(np.array(tt))
        return (np.concatenate(P), np.concatenate(T)) if P else (np.zeros((0, 3)), np.zeros(0, bool))

    # ---- rest frames of the segments (rotation from the neutral upright posture to the rest pose, body space)
    def _upper(self, J):
        r = self.roles
        X, F = np.array([1.0, 0, 0]), np.array([0.0, -1.0, 0])
        self.F = {}
        for i, s in enumerate(SIDES):
            sg = 1 if i == 0 else -1
            a, k, h = J["ankle"][i], J["knee"][i], J["hip"][i]
            d1, d2 = unit(k - h), unit(a - k)
            half = rz(np.array(sg * 0.5 * self.yaw0[i]))
            hinge = half @ X
            bend = np.cross(d1, d2)
            if np.degrees(np.arcsin(np.clip(np.linalg.norm(bend), 0, 1))) > 6 and unit(bend) @ hinge > 0.8:
                hinge = unit(bend)
            elif np.degrees(np.arcsin(np.clip(np.linalg.norm(bend), 0, 1))) > 12:
                self.notes.append(f"the {s} knee bends sideways or backwards in the rest pose")
            self.F[f"thigh.{s}"], self.F[f"shank.{s}"] = limb(d1, hinge), limb(d2, hinge)
            c, p = rz(np.array(sg * self.yaw0[i])), math.radians(self.pitch0[i])
            from _gait import rx
            self.F[f"foot.{s}"] = self.F[f"toe.{s}"] = c @ rx(np.array(-p))
            if f"uarm.{s}" not in r or f"farm.{s}" not in r:
                continue
            sh, el = self.b(self.head(r[f"uarm.{s}"])), self.b(self.head(r[f"farm.{s}"]))
            ha = r.get(f"hand.{s}")
            wr = self.b(self.head(ha)) if ha else self.b(self.tail(r[f"farm.{s}"]))
            u1, u2 = unit(el - sh), unit(wr - el)
            fw = F if abs(u1 @ F) < 0.8 else np.array([0, 0, 1.0])
            hin = unit(np.cross(fw - (fw @ u1) * u1, u1))  # forward x down = left
            b = np.cross(u1, unit(u2 - 1e-9))
            ang = np.degrees(np.arcsin(np.clip(np.linalg.norm(b), 0, 1)))
            if ang > 6 and -unit(b) @ hin > 0.6:
                hin = -unit(b)
            self.F[f"uarm.{s}"], self.F[f"farm.{s}"] = limb(u1, hin), limb(u2, hin)
            hd = self.F[f"farm.{s}"]
            pn = self._palm(s)
            if pn is not None:
                tip = self.b(self.tail(ha)) if ha else wr + u2 * 0.1
                dh = unit(tip - wr)
                if dh @ u2 < 0.5:
                    dh = u2
                h2 = -sg * pn
                h2 = h2 - (h2 @ dh) * dh
                if np.linalg.norm(h2) > 0.5:
                    hd = limb(dh, h2)
            self.F[f"hand.{s}"] = hd
            J.setdefault("shoulder", np.zeros((2, 3)))[i] = sh
            J.setdefault("elbow", np.zeros((2, 3)))[i] = el
            J.setdefault("wrist", np.zeros((2, 3)))[i] = wr
        for k in ("pelvis", "head"):
            if k in r:
                J[k] = self.b(self.head(r[k]))
        J["mid"] = J["hip"].mean(0)
        self.J = J

    def _palm(self, s):
        """Outward normal of the palm in the rest pose from the knuckles, or None."""
        ha = self.roles.get(f"hand.{s}")
        if not ha:
            return None
        kn = {}
        src = [b for b in self.B if re.match(r"(DEF-)", b.name)] if self.rigify else self.B[ha].children_recursive
        for b in src:
            core, side = split(b.name)
            if self.rigify and side != s:
                continue
            m = re.search(r"(index|middle|ring|pinky|pinkie|little)", core)
            if m and m.group(1) not in kn:
                kn[m.group(1)] = self.b(self.head(b.name))
        a, z = kn.get("index"), kn.get("pinky", kn.get("pinkie", kn.get("little", kn.get("ring"))))
        if a is None or z is None:
            return None
        w = self.b(self.head(ha))
        d, sp = (a + z) / 2 - w, z - a
        n = np.cross(sp, d) * (1 if s == "L" else -1)
        return unit(n) if np.linalg.norm(n) > 1e-7 else None

    def fingers(self):
        """[(bone, curl axis in body space, share)] of every finger joint, curl closes the hand."""
        out = []
        for i, s in enumerate(SIDES):
            ha = self.roles.get(f"hand.{s}")
            n = self._palm(s)
            if not ha or n is None:
                continue
            pool = [b for b in self.B if b.name.startswith(("f_", "thumb")) and split(b.name)[1] == s and not re.search(r"(master|ik|tweak)", b.name)] if self.rigify \
                else list(self.B[ha].children_recursive)
            for b in pool:
                core = split(b.name)[0]
                if not re.search(r"(index|middle|ring|pinky|pinkie|little|thumb|finger)", core) or "metacarpal" in core or "palm" in core:
                    continue
                d = unit(self.b(np.array(b.tail_local)) - self.b(self.head(b.name)))
                ax = np.cross(d, n)
                if np.linalg.norm(ax) > 0.2:
                    thumb = "thumb" in core
                    out.append((b.name, unit(ax), 0.35 if thumb else 1.0))
        return out


# ------------------------------------------------------------------ writing
def channelbag(arm, name, assign=True):
    """A fresh action with one object slot for `arm` (an old action of that name made by this tool is replaced)."""
    old = bpy.data.actions.get(name)
    if old is not None and old.get("clip_gen"):
        old.name = name + ".old"
        if old.users - (1 if old.use_fake_user else 0) <= (1 if arm.animation_data and arm.animation_data.action == old else 0):
            if arm.animation_data and arm.animation_data.action == old:
                arm.animation_data.action = None
            bpy.data.actions.remove(old)
    act = bpy.data.actions.new(name)
    act["clip_gen"] = 1
    act.use_fake_user = True
    slot = act.slots.new(id_type="OBJECT", name=arm.name)
    return act, slot, anim_utils.action_ensure_channelbag_for_slot(act, slot)


def assign(arm, act, slot):
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = act
    ad.action_slot = slot


def write_curve(cb, path, index, group, t, v, interp, handles=None):
    fc = cb.fcurves.ensure(path, index=index, group_name=group)
    fc.keyframe_points.clear()
    fc.keyframe_points.add(len(t))
    co = np.stack([t, v], 1).astype(np.float32).ravel()
    fc.keyframe_points.foreach_set("co", co)
    fc.keyframe_points.foreach_set("interpolation", [interp] * len(t))
    if handles is not None:
        free = {e.identifier: e.value for e in bpy.types.Keyframe.bl_rna.properties["handle_left_type"].enum_items}["FREE"]
        fc.keyframe_points.foreach_set("handle_left_type", [free] * len(t))
        fc.keyframe_points.foreach_set("handle_right_type", [free] * len(t))
        fc.keyframe_points.foreach_set("handle_left", handles[0].astype(np.float32).ravel())
        fc.keyframe_points.foreach_set("handle_right", handles[1].astype(np.float32).ravel())
    fc.update()
    return fc


INTERP = {e.identifier: e.value for e in bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items}


def quats(M):
    """[n, 3, 3] -> [n, 4] (w, x, y, z) without sign jumps."""
    q = np.array([Matrix(m).to_quaternion()[:] for m in M])
    s = np.cumprod(np.r_[1, np.where((q[1:] * q[:-1]).sum(1) < 0, -1, 1)])
    return q * s[:, None]


def reduce_keys(t, y, err, tol):
    """Fewest keys (greedy) so that a cubic Hermite through them, with the slopes of the dense data, stays within tol. err(a, b) -> per-row error."""
    n = len(t)
    d = np.gradient(y, t, axis=0)
    keep = [0, n - 1]

    def rebuild(k):
        out = np.empty_like(y)
        for a, b in zip(k[:-1], k[1:]):
            h = t[b] - t[a]
            u = ((t[a:b + 1] - t[a]) / h)[:, None]
            out[a:b + 1] = (2 * u ** 3 - 3 * u ** 2 + 1) * y[a] + (u ** 3 - 2 * u ** 2 + u) * h * d[a] + (3 * u ** 2 - 2 * u ** 3) * y[b] + (u ** 3 - u ** 2) * h * d[b]
        return out
    e = err(rebuild(keep), y)
    while e.max() > tol and len(keep) < n:
        new = []
        for a, b in zip(keep[:-1], keep[1:]):
            seg = e[a:b + 1]
            if b - a > 1 and seg.max() > tol:
                new.append(a + 1 + int(np.argmax(seg[1:-1])))
        keep = sorted(set(keep) | set(new))
        e = err(rebuild(keep), y)
    k = np.array(keep)
    return k, d[k], float(e.max())


class Writer:
    """Collects armature-space targets per bone and writes them as keys."""

    def __init__(self, rig):
        self.rig, self.arm = rig, rig.arm
        self.rot, self.loc = {}, {}  # bone -> [n, 3, 3] / [n, 3] armature space

    def seg(self, bone, Q, F=None):
        """Bone follows a segment: Q [n, 3, 3] body-space rotation from neutral, F its rest frame."""
        A = self.rig.A
        rel = Q if F is None else Q @ F.T
        self.rot[bone] = A @ rel @ A.T @ self.rig.rest[bone][:3, :3]

    def place(self, bone, P):
        """Bone head goes to body-space points P [n, 3]."""
        self.loc[bone] = P * self.rig.L @ self.rig.A.T + self.rig.O

    def bake(self, n, evaluate, frame0=1, reset=True):
        """Pose-bone channels {bone: (loc [n,3] or None, rot [n,3,3])}, either by pure maths or on the evaluated rig."""
        return self._live(n, frame0) if evaluate else self._maths(n)

    def _order(self):
        need = set(self.rot) | set(self.loc)
        full = set(need)
        for b in need:
            full |= {p.name for p in self.rig.B[b].parent_recursive}
        return sorted((self.rig.B[b] for b in full), key=lambda b: len(b.parent_recursive))

    def _maths(self, n):
        order, out, pose = self._order(), {}, {}
        for b in order:
            m = b.matrix_local
            tgt = b.name in self.rot or b.name in self.loc
            res = []
            L, R = np.zeros((n, 3)), np.zeros((n, 3, 3))
            for i in range(n):
                kw = {"parent_matrix": pose[b.parent.name][i], "parent_matrix_local": b.parent.matrix_local} if b.parent else {}
                M0 = b.convert_local_to_pose(Matrix.Identity(4), m, **kw)
                if not tgt:
                    res.append(M0)
                    continue
                M = Matrix(self.rot[b.name][i]).to_4x4() if b.name in self.rot else M0.to_3x3().normalized().to_4x4()
                M.translation = Vector(self.loc[b.name][i]) if b.name in self.loc else M0.translation
                loc = b.convert_local_to_pose(M, m, invert=True, **kw)
                l_, q, _ = loc.decompose()
                L[i], R[i] = l_, q.to_matrix()
                basis = Matrix.LocRotScale(l_ if b.name in self.loc else Vector(), q, None)
                res.append(b.convert_local_to_pose(basis, m, **kw))
            pose[b.name] = res
            if tgt:
                out[b.name] = (L if b.name in self.loc else None, R)
        self.pose = {k: np.array([np.array(m) for m in v]) for k, v in pose.items() if k in self.rot or k in self.loc}
        return out

    def _live(self, n, frame0):
        """Control rigs: set the controls level by level on the evaluated rig and read their local transforms."""
        arm, vl = self.arm, bpy.context.view_layer
        levels = {}
        for b in set(self.rot) | set(self.loc):
            levels.setdefault(len(self.rig.B[b].parent_recursive), []).append(b)
        out = {b: (np.zeros((n, 3)) if b in self.loc else None, np.zeros((n, 3, 3))) for b in set(self.rot) | set(self.loc)}
        for i in range(n):
            for lv in sorted(levels):
                for b in levels[lv]:
                    pb = arm.pose.bones[b]
                    M = Matrix(self.rot[b][i]).to_4x4() if b in self.rot else pb.matrix.to_3x3().normalized().to_4x4()
                    M.translation = Vector(self.loc[b][i]) if b in self.loc else pb.matrix.translation
                    pb.matrix = M
                    if b not in self.loc:
                        pb.location = (0, 0, 0)
                    pb.scale = (1, 1, 1)
                vl.update()
            for b, (l_, r_) in out.items():
                m = arm.pose.bones[b].matrix_basis
                if l_ is not None:
                    l_[i] = m.translation
                r_[i] = m.to_3x3().normalized()
        return out


def key_bones(arm, cb, chans, frame0, mode="every", err_deg=0.1, err_len=0.0005):
    """Write {bone: (loc, rot)} as curves in each bone's own rotation mode. Returns (keys, dense keys, worst rotation error deg, worst location error)."""
    keys = dense = 0
    worst = [0.0, 0.0]
    for name, (loc, rot) in chans.items():
        pb = arm.pose.bones[name]
        base = pb.path_from_id()
        n = len(rot)
        t = np.arange(n, dtype=float) + frame0
        q = quats(rot)
        if pb.rotation_mode == "AXIS_ANGLE":
            pb.rotation_mode = "QUATERNION"
        if pb.rotation_mode == "QUATERNION":
            path, y = "rotation_quaternion", q
            err = lambda a, b: 2 * np.degrees(np.arccos(np.clip(np.abs((a * b).sum(1)) / np.linalg.norm(a, axis=1), -1, 1)))  # noqa: E731
        else:
            e, prev = [], None
            for v in q:
                eu = Quaternion(v).to_euler(pb.rotation_mode, prev) if prev is not None else Quaternion(v).to_euler(pb.rotation_mode)
                e.append(eu[:])
                prev = eu
            path, y = "rotation_euler", np.array(e)
            err = lambda a, b: np.degrees(np.abs(a - b).max(1)) * 1.5  # noqa: E731
        sets = [(path, y, err, err_deg, 0)]
        if loc is not None:
            sets.append(("location", loc, lambda a, b: np.linalg.norm(a - b, axis=1), err_len, 1))
        for path, y, err, tol, w in sets:
            dense += y.size
            if mode == "reduced" and n > 3:
                k, sl, e = reduce_keys(t, y, err, tol)
                worst[w] = max(worst[w], e)
                h = np.diff(t[k])
                hl, hr = np.r_[h[0], h] / 3, np.r_[h, h[-1]] / 3
                for c in range(y.shape[1]):
                    H = (np.stack([t[k] - hl, y[k, c] - sl[:, c] * hl], 1), np.stack([t[k] + hr, y[k, c] + sl[:, c] * hr], 1))
                    write_curve(cb, f"{base}.{path}", c, name, t[k], y[k, c], INTERP["BEZIER"], H)
                keys += len(k) * y.shape[1]
            else:
                for c in range(y.shape[1]):
                    write_curve(cb, f"{base}.{path}", c, name, t, y[:, c], INTERP["LINEAR"])
                keys += y.size
    return keys, dense, worst[0], worst[1]


def read_pose(arm, frames, names, quiet=True):
    """{bone: [n, 4, 4]} of the evaluated rig, armature space. Meshes are kept out of the evaluation to save time."""
    sc = bpy.context.scene
    keep, f0 = [], sc.frame_current
    for ob in sc.objects if quiet else ():
        for m in ob.modifiers:
            if m.show_viewport and ob.type == "MESH":
                keep.append(m)
                m.show_viewport = False
    out = {n: np.zeros((len(frames), 4, 4)) for n in names}
    try:
        for i, f in enumerate(frames):
            sc.frame_set(int(math.floor(f)), subframe=float(f - math.floor(f)))
            ev = arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
            for n in names:
                out[n][i] = np.array(ev.pose.bones[n].matrix)
    finally:
        for m in keep:
            m.show_viewport = True
        sc.frame_set(f0)
    return out
