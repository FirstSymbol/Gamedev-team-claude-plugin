"""Joint bench variants: scaled, turned, re-posed and re-proportioned copies of a truth body (host Python, numpy only).

  x0.01, x100   world scale, and moved off the origin
  yaw90, lie90  turned 90 degrees about the vertical (faces +X) / lying on the back
  pose          A-pose arms raised to a straight T-pose, T-pose arms lowered 45 degrees (linear blend skinning with the rig's own weights)
  prop1, prop2  10 % random noise (sd, clipped at 20 %) on the length and girth of every segment, head and hand size, same on both sides
Usage: python variants.py --truth DIR [--names a b] [--kinds ...]      writes DIR/<body>@<kind>.npz + .json
"""
import argparse
import json
import os

import numpy as np

KINDS = ("x0.01", "x100", "yaw90", "lie90", "pose", "prop1", "prop2")
CHILD = {"hip": "knee", "knee": "ankle", "ankle": "ball", "shoulder": "elbow", "elbow": "wrist"}
ARM = ("shoulder", "elbow", "wrist", "thumb", "index", "middle", "ring", "pinky")


def rot(axis, deg):
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    t, K = np.radians(deg), np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K


def between(u, v):
    u, v = u / np.linalg.norm(u), v / np.linalg.norm(v)
    n = np.cross(u, v)
    return rot(n, np.degrees(np.arctan2(np.linalg.norm(n), u @ v))) if np.linalg.norm(n) > 1e-9 else np.eye(3)


def rigid(V, m, M, t):
    """Similarity x -> M x + t of mesh and truth (M = scale x rotation)."""
    R = M / np.cbrt(np.linalg.det(M))
    m = json.loads(json.dumps(m))
    m["joints"] = {k: (M @ np.array(v) + t).tolist() for k, v in m["joints"].items()}
    for k in ("up", "front", "left"):
        m[k] = (R @ np.array(m[k])).tolist()
    for h in m["hinge"].values():
        for k in ("rest_axis", "anim_axis", "given_axis"):
            if k in h:
                h[k] = (R @ np.array(h[k])).tolist()
    m["bone_axes"] = {k: (np.array(v) @ R.T).tolist() for k, v in m["bone_axes"].items()}
    m["H"] = m["H"] * float(np.cbrt(np.linalg.det(M)))
    return V @ M.T + t, m


def lbs(V, W, segs, T):
    out = np.zeros_like(V)
    w0 = np.clip(1 - W.sum(1, keepdims=True), 0, 1)
    out += w0 * V
    for i, s in enumerate(segs):
        A, t = T.get(s, (np.eye(3), np.zeros(3)))
        out += W[:, i:i + 1] * (V @ A.T + t)
    return out


def finish(V, m, J, H0):
    m = json.loads(json.dumps(m))
    m["joints"] = {k: np.asarray(v).tolist() for k, v in J.items()}
    m["H"] = float(np.ptp(V @ np.array(m["up"])))
    return V, m


def pose(V, W, m):
    J = {k: np.array(v) for k, v in m["joints"].items()}
    up, left, segs = np.array(m["up"]), np.array(m["left"]), m["segments"]
    T, J2, hin = {}, dict(J), json.loads(json.dumps(m["hinge"]))
    down = np.degrees(np.arcsin(np.clip(-(J["wrist.L"] - J["shoulder.L"]) @ up / np.linalg.norm(J["wrist.L"] - J["shoulder.L"]), -1, 1)))
    for s, sg in (("L", 1), ("R", -1)):
        sh, el, wr = (J[f"{k}.{s}"] for k in ("shoulder", "elbow", "wrist"))
        if down > 20:                                   # A-pose -> straight T-pose: upper arm, then forearm, onto the side axis
            A = between(el - sh, sg * left)
            B = between(A @ (wr - el), sg * left) @ A
        else:                                           # T-pose -> arms 45 degrees down
            A = B = rot(np.cross(up, sg * left), 45)    # turns the side axis toward -up
            if ((A @ (sg * left)) @ up) > 0:
                A = B = A.T
        t1 = sh - A @ sh
        el2 = A @ el + t1
        t2 = el2 - B @ el
        for q in segs:
            if q.endswith("." + s) and q.split(".")[0].rstrip("123").replace("_tip", "") in ARM:
                T[q] = (A, t1) if q.startswith("shoulder") else (B, t2)
        for k in J:
            if k.endswith("." + s) and k.split(".")[0].rstrip("123").replace("_tip", "") in ARM[1:]:
                J2[k] = el2 if k.startswith("elbow") else B @ J[k] + t2
        for k, h in hin.items():
            if k.endswith("." + s) and k.split(".")[0].rstrip("123") in ARM:
                ax = h.get("rest_axis") if h.get("rest_deg", 0) >= 5 else h.get("anim_axis")
                R = A if k.startswith("elbow") else B
                if ax is not None:
                    h.clear()
                    h.update(rest_deg=0.0, given_axis=(R @ np.array(ax)).tolist(), rest_axis=(R @ np.array(ax)).tolist())
    m = {**m, "hinge": hin}
    return finish(lbs(V, W, segs, T), m, J2, m["H"])


def prop(V, W, m, seed):
    rng = np.random.default_rng(seed)
    J = {k: np.array(v) for k, v in m["joints"].items()}
    up, left, segs = np.array(m["up"]), np.array(m["left"]), m["segments"]
    f = {k: 1 + float(np.clip(rng.normal(0, 0.1), -0.2, 0.2)) for k in
         [f"{a}{b}" for a in ("hip", "knee", "shoulder", "elbow", "torso", "neck") for b in ("_len", "_girth")] + ["foot", "hand", "head", "width"]}
    T, J2 = {}, {}

    def put(seg, S, new_head):
        T[seg] = (S, new_head - S @ J[seg])

    def at(seg, p):
        S, t = T[seg]
        return S @ p + t

    def stretch(d, ln, g):
        d = d / np.linalg.norm(d)
        return g * np.eye(3) + (ln - g) * np.outer(d, d)
    lat = np.outer(left, left)
    Sp = f["torso_girth"] * np.eye(3) + (f["torso_len"] - f["torso_girth"]) * np.outer(up, up) + (f["width"] - f["torso_girth"]) * lat
    put("pelvis", Sp, J["pelvis"])
    J2["pelvis"] = J["pelvis"]
    for s in "LR":
        if f"clavicle.{s}" in J:
            J2[f"clavicle.{s}"] = at("pelvis", J[f"clavicle.{s}"])
            if f"clavicle.{s}" in segs:
                put(f"clavicle.{s}", Sp, J2[f"clavicle.{s}"])
        for a in ("hip", "shoulder"):
            p = at("pelvis", J[f"{a}.{s}"])
            k = a
            while k:
                q = f"{k}.{s}"
                J2[q] = p
                c = CHILD.get(k)
                S = f["foot"] * np.eye(3) if k in ("ankle", "ball") else f["hand"] * np.eye(3) if k == "wrist" else \
                    stretch(J[f"{c}.{s}"] - J[q], f[k + "_len"], f[k + "_girth"])
                put(q, S, p)
                if k == "wrist":
                    for fk in [x for x in J if x.endswith("." + s) and x.split(".")[0].rstrip("123").replace("_tip", "") in ARM[3:]]:
                        J2[fk] = at(q, J[fk])
                        T[fk] = T[q]
                if k == "ankle":
                    for x in (f"ball.{s}", f"toe.{s}"):
                        if x in J:
                            J2[x] = at(q, J[x])
                            T[x] = T[q]
                    c = None
                k, p = c, (at(q, J[f"{c}.{s}"]) if c else None)
    J2["neck"] = at("pelvis", J["neck"])
    if "head" in J and "head" in segs:
        put("neck", stretch(J["head"] - J["neck"], f["neck_len"], f["neck_girth"]), J2["neck"])
        J2["head"] = at("neck", J["head"])
        put("head", f["head"] * np.eye(3), J2["head"])
        J2["crown"] = at("head", J["crown"]) if "crown" in J else None
    else:
        put("neck", f["head"] * np.eye(3), J2["neck"])
    J2 = {k: v for k, v in J2.items() if v is not None}
    V2, m2 = finish(lbs(V, W, segs, T), m, J2, m["H"])
    hin = m2["hinge"]
    for h, (a, c) in {"knee": ("hip", "ankle"), "elbow": ("shoulder", "wrist")}.items():
        for s in "LR":
            u, v = J2[f"{h}.{s}"] - J2[f"{a}.{s}"], J2[f"{c}.{s}"] - J2[f"{h}.{s}"]
            n = np.cross(u, v)
            hin.setdefault(f"{h}.{s}", {}).update(rest_deg=round(float(np.degrees(np.arctan2(np.linalg.norm(n), u @ v))), 2), rest_axis=(n / max(np.linalg.norm(n), 1e-12)).tolist())
    m2["factors"] = {k: round(v, 3) for k, v in f.items()}
    return V2, m2


def make(truth, name, kind):
    z = np.load(os.path.join(truth, name + ".npz"))
    m = json.load(open(os.path.join(truth, name + ".json")))
    V, W = z["V"], z["W"]
    H, up, left = m["H"], np.array(m["up"]), np.array(m["left"])
    if kind[0] == "x":
        s = float(kind[1:])
        V, m = rigid(V, m, np.eye(3) * s, np.array([2.3, -1.7, 0.6]) * H * s)
    elif kind == "yaw90":
        V, m = rigid(V, m, rot(up, 90), np.zeros(3))
    elif kind == "lie90":
        V, m = rigid(V, m, rot(left, -90), np.zeros(3))
    elif W.shape[1] < 2:
        return False
    elif kind == "pose":
        V, m = pose(V, W, m)
    else:
        V, m = prop(V, W, m, int(kind[4:]) * 101 + sum(map(ord, name)))
    m["name"] = f"{name}@{kind}"
    np.savez_compressed(os.path.join(truth, m["name"] + ".npz"), V=V, F=z["F"], W=W, ob=z["ob"])
    json.dump(m, open(os.path.join(truth, m["name"] + ".json"), "w"), indent=1)
    return True


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--truth", required=True)
    p.add_argument("--names", nargs="+", required=True)
    p.add_argument("--kinds", nargs="+", default=KINDS)
    a = p.parse_args()
    for n in a.names:
        if not os.path.isfile(os.path.join(a.truth, n + ".npz")):
            print("SKIP", n, "no truth")
            continue
        print(n, [k for k in a.kinds if make(a.truth, n, k)])
