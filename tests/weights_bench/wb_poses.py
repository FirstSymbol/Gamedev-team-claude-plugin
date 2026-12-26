"""Test poses of the weights bench: which bones turn, about which axis, how far, and where the grader has to look.

Every pose is a set of rigid world matrices (rest -> posed) for all bones, so the grader needs no armature and no rig logic.
Angles are flexion from the straight limb (the rest pre-bend is subtracted), so T-pose and A-pose characters get the same exam.
"""
import numpy as np

import wb_lib as L

FINGERS = ("index", "middle", "ring", "pinky")


def parents(C):
    """Anatomical parent index per bone (-1 = root): the roles win over the file hierarchy (IK-style rigs hang feet on the root)."""
    names = [b["name"] for b in C["bones"]]
    ix = {n: i for i, n in enumerate(names)}
    par = [ix.get(b["parent"], -1) if b["parent"] else -1 for b in C["bones"]]
    r = C["roles"]
    if "hips" not in r:
        return np.array(par)
    chain = r["hips"] + r["spine"]
    links = [chain + r["neck"] + r["head"]]
    for s in r["sides"]:
        links.append([chain[-1]] + s["clavicle"] + s["arm"] + s["forearm"] + s["hand"])
        links.append([r["hips"][0]] + s["thigh"] + s["shin"] + s["foot"] + s.get("toe", []))
        for k, f in enumerate(FINGERS + ("thumb",)):
            if f in s:
                up = s["palm"][min(k, len(s["palm"]) - 1)] if "palm" in s and f != "thumb" else s["hand"][-1 if f != "thumb" else 0]
                links.append([up] + s[f])
        for p in s.get("palm", []):
            links.append([s["hand"][-1], p])
    for ch in links:
        for a, b in zip(ch[:-1], ch[1:]):
            if par[ix[b]] != ix[a]:
                par[ix[b]] = ix[a]
    par[ix[chain[0]]] = -1
    return np.array(par)


def subtree(par, b):
    out, todo = [], [b]
    kids = {}
    for i, p in enumerate(par):
        kids.setdefault(int(p), []).append(i)
    while todo:
        k = todo.pop()
        out.append(k)
        todo += kids.get(k, [])
    return sorted(out)


class Rig:
    def __init__(self, C, par):
        import wb_cases as wc
        self.C, self.par = C, par
        self.head, self.tail = wc.heads(C), wc.tails(C)
        self.ix = {b["name"]: i for i, b in enumerate(C["bones"])}
        P = C.get("true_polys", C["polys"])
        T = np.array([(p[0], p[k], p[k + 1]) for p in P for k in range(1, len(p) - 1)])
        self.H = wc.height(C)
        first = L.weld_ids(C["V"], 2e-6 * self.H)
        rep = np.zeros(first.max() + 1, int)
        rep[first[::-1]] = np.arange(len(first))[::-1]
        T = rep[first[T]]
        self.T = T[(C["isl"][T[:, 0]] == 0) & (T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
        self.poses, self.D = [], []

    def h(self, n):
        return self.head[self.ix[n]]

    def t(self, n):
        return self.tail[self.ix[n]]

    def joint(self, c, a, limb, kind="bend", r=None):
        """Where to look: plane through c with normal a, on the faces that belong to `limb` bones."""
        limb = [self.ix[n] for n in limb]
        if r is None:
            sh = self.C["W"][:, limb].sum(1)
            T = self.T[(sh[self.T] > 0.35).all(1)]
            g = L.ring(self.C["V"], T, np.asarray(c), L.unit(a), np.asarray(c)) if len(T) else None
            r = np.sqrt(L.loop_area(L.ring_pts(self.C["V"], g)) / np.pi) if g else 0.02 * self.H
        return dict(c=np.asarray(c, float).tolist(), a=L.unit(a).tolist(), r=float(r), limb=limb, kind=kind)

    def add(self, name, group, rots, joints):
        """rots = {bone name: [(axis, degrees), ...]}"""
        R = {self.ix[b]: [L.rot(ax, d) for ax, d in v] for b, v in rots.items()}
        D = L.fk(self.head, self.par, R)
        moved = np.nonzero(np.abs(D - np.eye(4)).max((1, 2)) > 1e-9)[0].tolist()
        self.poses.append(dict(name=name, group=group, moved=moved, joints=joints,
                               first=[self.ix[b] for b in rots]))
        self.D.append(D)


def build(C, par):
    g = Rig(C, par)
    if "hips" in C["roles"]:
        humanoid(g)
    elif "chain" in C["roles"]:
        chain(g)
    else:
        creature(g)
    return g.poses, np.array(g.D)


def humanoid(g):
    C, r = g.C, g.C["roles"]
    front, up = L.unit(C["front"]), L.unit(C["up"])
    lat = np.cross(front, up)
    trunk = r["hips"] + r["spine"]
    hip0 = g.h(r["hips"][0])
    both = {}
    for k, s in enumerate(r["sides"]):
        S = "LR"[k]
        arm, fore, hand, cl = s["arm"], s["forearm"], s["hand"], s["clavicle"][0]
        out = lat * np.sign((g.h(arm[0]) - hip0) @ lat)
        d0, d1 = L.unit(g.t(arm[-1]) - g.h(arm[0])), L.unit(g.t(fore[-1]) - g.h(fore[0]))
        ax, pre = L.rot_between(d0, d1)
        if pre < 10 or np.cross(ax, d1) @ front < 0:
            ax = L.unit(np.cross(d1, front))
            pre = pre if np.cross(d0, d1) @ ax > 0 else -pre
        J = g.joint(g.h(fore[0]), d0 + d1, arm + fore)
        for a in (90, 130):
            g.add(f"elbow_{a}.{S}", "elbow", {fore[0]: [(ax, a - pre)]}, [J])
        both[f"elbow{S}"] = {fore[0]: [(ax, 90 - pre)]}
        # shoulder: the clavicle takes a quarter of the raise
        mid = L.unit(d0 + 0.6 * out)
        Js = g.joint(g.h(arm[0]) + d0 * 0.0, mid, [cl] + arm + r["spine"][-1:], "hub", r=g.joint(g.h(arm[0]) + d0 * 0.45 * np.linalg.norm(g.t(arm[-1]) - g.h(arm[0])), d0, arm)["r"])
        for nm, goal, share in (("up", 0.64 * out + 0.77 * up, 0.25), ("fwd", 0.96 * front + 0.28 * out, 0.12),
                                ("down", -0.97 * up + 0.24 * out, 0.0), ("back", 0.55 * out - 0.45 * up - 0.7 * front, 0.0)):
            axs, a = L.rot_between(d0, goal)
            if a < 8:
                continue
            g.add(f"shoulder_{nm}.{S}", "shoulder", {cl: [(axs, a * share)], arm[0]: [(axs, a * (1 - share))]}, [Js])
        g.add(f"clavicle.{S}", "clavicle", {cl: [(np.cross(out, up), 22)]}, [Js])
        # hand
        base = [g.h(s[f][0]) for f in FINGERS if f in s]
        dh = L.unit((np.mean(base, 0) if base else g.t(hand[-1])) - g.h(hand[0]))
        across = L.unit(g.h(s["index"][0]) - g.h(s["pinky"][0])) if "pinky" in s else L.unit(np.cross(dh, np.cross(front, dh)))
        Jw = g.joint(g.h(hand[0]), d1 + dh, fore + hand + s.get("palm", []))
        for a in (60, -60):
            g.add(f"wrist_{a:+d}.{S}", "wrist", {hand[0]: [(across, a)]}, [Jw])
        n = len(fore)
        L1 = np.linalg.norm(g.t(fore[-1]) - g.h(fore[0]))
        tw = [g.joint(g.h(fore[0]) + d1 * L1 * t, d1, arm + fore + hand, "twist") for t in (0.45, 0.65, 0.85, 0.95)]
        for a in (80, -80):
            rr = {fore[i]: [(d1, a / n)] for i in range(1, n)}
            rr[hand[0]] = [(d1, a / n)]
            g.add(f"roll_{a:+d}.{S}", "roll", rr, tw)
        pn = L.unit(np.cross(across, dh))
        pn = pn * (1 if pn @ (-up - 0.5 * out) > 0 else -1)      # palm side: down for a T-pose, toward the body for hanging arms
        rr, js = {}, []
        for f in FINGERS:
            if f in s:
                for i, b in enumerate(s[f]):
                    df = L.unit(g.t(b) - g.h(b))
                    prev = L.unit(g.h(b) - g.h(s[f][i - 1])) if i else dh
                    rr[b] = [(np.cross(df, pn), (80, 90, 60)[i])]
                    js.append(g.joint(g.h(b), prev + df, s[f] + (s.get("palm", []) + hand)))
        if "thumb" in s:
            b = s["thumb"][min(1, len(s["thumb"]) - 1)]
            goal = (np.mean(base, 0) if base else g.t(hand[-1])) - g.t(s["thumb"][-1])
            rr[b] = [(np.cross(g.t(b) - g.h(b), goal), 40)]
        g.add(f"fist.{S}", "fingers", rr, js)
        # leg
        th, sh, ft = s["thigh"], s["shin"], s["foot"][0]
        d0, d1 = L.unit(g.t(th[-1]) - g.h(th[0])), L.unit(g.t(sh[-1]) - g.h(sh[0]))
        ax, pre = L.rot_between(d0, d1)
        if pre < 10 or np.cross(ax, d1) @ front > 0:
            ax = L.unit(np.cross(d1, -front))
            pre = pre if np.cross(d0, d1) @ ax > 0 else -pre
        J = g.joint(g.h(sh[0]), d0 + d1, th + sh)
        for a in (90, 130):
            g.add(f"knee_{a}.{S}", "knee", {sh[0]: [(ax, a - pre)]}, [J])
        both[f"knee{S}"] = {sh[0]: [(ax, 110 - pre)]}
        rt = g.joint(g.h(th[0]) + d0 * 0.4 * np.linalg.norm(g.t(th[-1]) - g.h(th[0])), d0, th)["r"]
        Jh = g.joint(g.h(th[0]), L.unit(d0 + 0.5 * out), r["hips"] + r["spine"][:1] + th, "hub", r=rt)
        for nm, goal in (("flex", 0.98 * front + 0.17 * up), ("side", -0.7 * up + 0.7 * out), ("back", -0.9 * up - 0.42 * front)):
            axs, a = L.rot_between(d0, goal)
            g.add(f"hip_{nm}.{S}", "hip", {th[0]: [(axs, a)]}, [Jh])
            both[f"hip_{nm}{S}"] = {th[0]: [(axs, a)]}
        g.add(f"hip_roll.{S}", "hip", {th[0]: [(d0, 35)]}, [Jh])
        axl = np.cross(front, up)
        dk = L.unit((g.t(ft) - g.h(ft)))
        Ja = g.joint(g.h(ft), d1 + 0.5 * dk, sh + [ft])
        for a in (20, -45):
            g.add(f"ankle_{a:+d}.{S}", "ankle", {ft: [(axl, a)]}, [Ja])
        if "toe" in s:
            g.add(f"toe.{S}", "ankle", {s["toe"][0]: [(axl, 35)]}, [g.joint(g.h(s["toe"][0]), dk, [ft, s["toe"][0]])])
    axl = np.cross(front, up)
    sp = r["spine"]
    js = [g.joint(g.h(b), up, trunk, "hub") for b in sp]
    split = lambda names, ax, a: {b: [(ax, a / len(names))] for b in names}
    g.add("spine_fwd", "spine", split(sp, axl, -40), js)
    g.add("spine_back", "spine", split(sp, axl, 25), js)
    g.add("spine_side", "spine", split(sp, front, 30), js)
    g.add("spine_twist", "spine", split(sp, up, 40), js)
    nk = r["neck"] + r["head"]
    rn = [g.joint(g.h(b), up, trunk[-1:] + nk) for b in nk]
    g.add("head_turn", "neck", split(nk, up, 65), rn)
    g.add("head_nod", "neck", split(nk, axl, -40), rn)
    g.add("head_back", "neck", split(nk, axl, 35), rn)
    if all(f"hip_flex{S}" in both for S in "LR"):
        rr = {}
        for S in "LR":
            rr.update(both[f"hip_flex{S}"])
            rr.update(both[f"knee{S}"])
        g.add("squat", "combo", rr, [p["joints"][0] for p in g.poses if p["name"].startswith(("hip_flex", "knee_90"))])


def chain(g):
    names = g.C["roles"]["chain"]
    for i, b in enumerate(names[1:], 1):
        d0, d1 = L.unit(g.h(b) - g.h(names[i - 1])), L.unit(g.t(b) - g.h(b))
        J = g.joint(g.h(b), d0 + d1, names[max(i - 2, 0):i + 2])
        s = np.cross(d1, [0, 1, 0])
        g.add(f"bend_{i:02d}", "bend", {b: [((0, 1, 0), 45)]}, [J])
        g.add(f"side_{i:02d}", "bend", {b: [(s, 45)]}, [J])
    g.add("curl", "curl", {b: [((0, 1, 0), 18)] for b in names[1:]}, [])
    b = names[len(names) // 3]
    d1 = L.unit(g.t(b) - g.h(b))
    g.add("twist", "twist", {b: [(d1, 45)]}, [g.joint(g.h(b), d1, names[len(names) // 3 - 2:len(names) // 3 + 2], "twist")])


def creature(g):
    names = [b["name"] for b in g.C["bones"]]
    par = g.par
    for i, b in enumerate(names):
        p = par[i]
        if p < 0:
            continue
        d1 = L.unit(g.tail[i] - g.head[i])
        d0 = L.unit(g.tail[p] - g.head[p])
        limb = b.split(".")[0] == names[p].split(".")[0]
        r = g.C["bones"][i]["rad"]
        J = g.joint(g.head[i], d0 + d1 if d0 @ d1 > -0.9 else d1, [names[p], b], "bend" if limb else "hub", r=r)
        grp = {"spine": "spine", "neck": "neck", "head": "neck", "tail": "tail"}.get(b.split(".")[0], "leg" if limb else "hip")
        a = {"spine": 20, "neck": 30, "tail": 30, "leg": 50, "hip": 40}[grp]
        g.add(f"{b}_x+", grp, {b: [((1, 0, 0), a)]}, [J])
        g.add(f"{b}_x-", grp, {b: [((1, 0, 0), -a)]}, [J])
        if grp != "leg":
            g.add(f"{b}_z", grp, {b: [((0, 0, 1) if grp != "hip" else (0, 1, 0), a * 0.8)]}, [J])
