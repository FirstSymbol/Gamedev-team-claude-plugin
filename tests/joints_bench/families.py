"""Joint bench: extra DEV bodies from open parametric models and glTF samples -> the same .npz/.json truth as bodies.py (host Python, numpy only).

Usage: python families.py --data DIR (made by fetch.py) --out DIR [--only NAME ...] [--weights mpfb_m.npz]
None of these bodies is in the hold-out set of bodies.py, so a tool may be tuned on them.
"""
import argparse
import json
import os
import struct

import numpy as np

SIDES = ("L", "R")
FINGERS = ("thumb", "index", "middle", "ring", "pinky")

# ------------------------------------------------------------------------------- MakeHuman: base mesh + macro targets, truth = joint cubes
MH_BODIES = {
    "mh_f": dict(sex="female", age="young", muscle="average", weight="average", style="realistic female"),
    "mh_f_heavy": dict(sex="female", age="young", muscle="average", weight="max", style="heavy female"),
    "mh_f_slim": dict(sex="female", age="young", muscle="min", weight="min", style="slim female"),
    "mh_m_heavy": dict(sex="male", age="young", muscle="max", weight="max", style="heavy muscular male"),
    "mh_m_slim": dict(sex="male", age="young", muscle="min", weight="min", height="max", style="tall slim male"),
    "mh_old": dict(sex="female", age="old", muscle="min", weight="average", height="min", style="short old female"),
    "mh_child": dict(sex="male", age="child", muscle="average", weight="average", style="child"),
    "mh_skirt": dict(sex="female", age="young", muscle="average", weight="average", extra=("helper-skirt", "helper-hair"), style="realistic female with a skirt and long hair"),
}
_MH_J = {"hip": "upper-leg", "knee": "knee", "ankle": "ankle", "ball": "foot-1", "toe": "foot-2", "clavicle": "clavicle", "shoulder": "shoulder",
         "elbow": "elbow", "wrist": "hand"}


def mh_targets(b):
    """Macro targets of one body: [(relative path, weight)]."""
    k = f"{b['sex']}-{b['age']}"
    m = f"{b['muscle']}muscle-{b['weight']}weight"
    t = [(f"macrodetails/{r}-{k}.target", 1 / 3) for r in ("african", "asian", "caucasian")]
    t.append((f"macrodetails/universal-{k}-{m}.target", 1.0))
    if b.get("height"):
        t.append((f"macrodetails/height/{k}-{m}-{b['height']}height.target", 1.0))
    return t


def read_obj(path):
    V, G, g = [], {}, None
    with open(path) as f:
        for ln in f:
            if ln.startswith("v "):
                V.append(ln.split()[1:4])
            elif ln.startswith("g "):
                g = ln[2:].strip()
            elif ln.startswith("f "):
                G.setdefault(g, []).append([int(x.split("/")[0]) - 1 for x in ln[2:].split()])
    return np.array(V, float), G


def tris(polys):
    return np.array([(p[0], p[i], p[i + 1]) for p in polys for i in range(1, len(p) - 1)], np.int64)


def build_mh(name, b, data, weights):
    V, G = read_obj(os.path.join(data, "mh", "base.obj"))
    for rel, w in mh_targets(b):
        for ln in open(os.path.join(data, "mh", "targets", rel)):
            if ln[0] != "#" and ln.strip():
                i, x, y, z = ln.split()
                V[int(i)] += w * np.array([float(x), float(y), float(z)])
    V = np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1) * 0.1                 # decimetres, Y up, facing +Z -> metres, Z up, facing -Y
    J = {g[6:]: V[np.unique(p)].mean(0) for g, p in G.items() if g.startswith("joint-")}
    out = {f"{a}.{s}": J[f"{s.lower()}-{k}"] for a, k in _MH_J.items() for s in SIDES}
    out.update({"pelvis": J["pelvis"], "neck": J["neck"], "head": J["head"], "crown": J["head-2"]})
    for i, f in enumerate(FINGERS):
        for s in SIDES:
            for k in (1, 2, 3, 4):
                out[f"{f}{k}.{s}" if k < 4 else f"{f}_tip.{s}"] = J[f"{s.lower()}-finger-{i + 1}-{k}"]
    parts = ["body"] + list(b.get("extra", ()))
    Fs, Os, used, n = [], [], [], 0
    for oi, g in enumerate(parts):
        f = tris(G[g])
        u, inv = np.unique(f, return_inverse=True)
        Fs.append(inv.reshape(-1, 3) + n)
        Os.append(np.full(len(u), oi))
        used.append(u)
        n += len(u)
    W, segs = None, None
    if weights:                                                         # same topology as the rigged male: its weights fit every shape
        z = np.load(weights)
        segs = json.load(open(weights[:-4] + ".json"))["segments"]
        nb = len(used[0])
        W = np.zeros((n, len(segs)))
        W[:nb] = z["W"][:nb]
        for g, u, off in zip(parts[1:], used[1:], np.cumsum([len(u) for u in used])[:-1]):
            d = ((V[u][:, None] - V[used[0][::7]][None]) ** 2).sum(-1).argmin(1)
            W[off:off + len(u)] = z["W"][:nb][::7][d]
    return dict(V=V[np.concatenate(used)], F=np.concatenate(Fs), W=W, segs=segs, ob=np.concatenate(Os), objects=parts, J=out, up=(0, 0, 1), front=(0, -1, 0),
                licence="CC0 (MakeHuman base mesh and targets)", style=b["style"])


# ------------------------------------------------------------------------------- MHR: identity shapes and bone scales, truth = its skeleton
MHR_BODIES = {"mhr_0": dict(seed=None, style="statistical mean body"), "mhr_1": dict(seed=1, style="random realistic body"),
              "mhr_2": dict(seed=2, style="random realistic body"), "mhr_3": dict(seed=3, style="random realistic body")}
_MHR_SCALES = ("scale_spine_length", "scale_neck_length", "scale_shoulder_width", "scale_uparms", "scale_lowarms", "scale_hip_width", "scale_hip_height",
               "scale_uplegs", "scale_lowlegs", "scale_foot_length")


def _qmul(a, b):
    x1, y1, z1, w1 = np.moveaxis(a, -1, 0)
    x2, y2, z2, w2 = np.moveaxis(b, -1, 0)
    return np.stack([w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
                     w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2], -1)


def _qrot(q, v):
    q = q / np.linalg.norm(q, axis=-1, keepdims=True)
    a, s = q[..., :3], q[..., 3:]
    c = np.cross(a, v)
    return v + 2 * (s * c + np.cross(a, c))


def _smul(a, b):
    """Compose (translation, quaternion, scale) states."""
    qa, qb = a[..., 3:7] / np.linalg.norm(a[..., 3:7], axis=-1, keepdims=True), b[..., 3:7] / np.linalg.norm(b[..., 3:7], axis=-1, keepdims=True)
    return np.concatenate([a[..., :3] + a[..., 7:] * _qrot(qa, b[..., :3]), _qmul(qa, qb), a[..., 7:] * b[..., 7:]], -1)


def build_mhr(name, b, data):
    z = np.load(os.path.join(data, "mhr", "mhr_lod2.npz"))
    par, names = z["joint_parents"], [str(x) for x in z["joint_names"]]
    pn = [str(x) for x in z["parameter_names"]]
    p = np.zeros(len(pn))
    V = z["base_shape"].astype(float)
    if b["seed"] is not None:
        rng = np.random.default_rng(b["seed"])
        V = V + np.tensordot(np.clip(rng.normal(0, 1, 20), -1.8, 1.8), z["shape_vectors"][:20].astype(float), 1)
        lim = {int(i): (lo, hi) for i, lo, hi in zip(z["limit_parameter_index"], z["limit_min"], z["limit_max"])}
        for s in _MHR_SCALES:
            i = pn.index(s)
            lo, hi = lim.get(i, (-0.15, 0.15))
            p[i] = np.clip(rng.normal(0, 0.35), -0.8, 0.8) * min(abs(lo), abs(hi), 0.3)
    jp = (z["parameter_transform"].astype(float) @ p).reshape(-1, 7)
    r, pt, y = jp[:, 3] / 2, jp[:, 4] / 2, jp[:, 5] / 2
    q = np.stack([np.sin(r) * np.cos(pt) * np.cos(y) - np.cos(r) * np.sin(pt) * np.sin(y), np.cos(r) * np.sin(pt) * np.cos(y) + np.sin(r) * np.cos(pt) * np.sin(y),
                  np.cos(r) * np.cos(pt) * np.sin(y) - np.sin(r) * np.sin(pt) * np.cos(y), np.cos(r) * np.cos(pt) * np.cos(y) + np.sin(r) * np.sin(pt) * np.sin(y)], -1)
    st = np.concatenate([jp[:, :3] + z["joint_offsets"], _qmul(z["joint_prerotations"].astype(float), q), 2.0 ** jp[:, 6:]], -1)
    for i in range(len(par)):                                           # parents come first in the file
        if par[i] >= 0:
            st[i] = _smul(st[par[i]], st[i])
    T = _smul(st, z["inverse_bind_pose"].astype(float))
    si, sw = z["skin_indices"], z["skin_weights"].astype(float)
    P = np.zeros_like(V)
    for k in range(si.shape[1]):
        t = T[si[:, k]]
        P += sw[:, k:k + 1] * (t[:, :3] + t[:, 7:] * _qrot(t[:, 3:7], V))

    def cv(x):
        return np.stack([x[..., 0], -x[..., 2], x[..., 1]], -1) * 0.01  # centimetres, Y up, facing +Z -> metres, Z up, facing -Y
    X = {n: cv(st[i, :3]) for i, n in enumerate(names)}
    J, seg = {}, {}
    M = {"hip": "upleg", "knee": "lowleg", "ankle": "foot", "ball": "ball", "clavicle": "clavicle", "shoulder": "uparm", "elbow": "lowarm", "wrist": "wrist"}
    for s in SIDES:
        for a, k in M.items():
            J[f"{a}.{s}"] = X[f"{s.lower()}_{k}"]
            seg[f"{s.lower()}_{k}"] = f"{a}.{s}"
        for f in FINGERS:
            for k in (1, 2, 3):
                J[f"{f}{k}.{s}"] = X[f"{s.lower()}_{f}{k}"]
                seg[f"{s.lower()}_{f}{k}"] = f"{f}{k}.{s}"
            J[f"{f}_tip.{s}"] = X[f"{s.lower()}_{f}_null"]
    J.update(pelvis=X["root"], neck=X["c_neck"], head=X["c_head"], crown=X["c_head_null"])
    seg.update(root="pelvis", c_neck="neck", c_head="head")
    segs = sorted(set(seg.values()))

    def owner(i):
        while i >= 0 and names[i] not in seg:
            i = par[i]
        return segs.index(seg[names[i]]) if i >= 0 else segs.index("pelvis")
    own = np.array([owner(i) for i in range(len(names))])
    W = np.zeros((len(V), len(segs)))
    for k in range(si.shape[1]):
        np.add.at(W, (np.arange(len(V)), own[si[:, k]]), sw[:, k])
    return dict(V=cv(P), F=z["faces"].astype(np.int64), W=W, segs=segs, ob=np.zeros(len(V), np.int64), objects=["body"], J=J, up=(0, 0, 1), front=(0, -1, 0),
                licence="Apache-2.0 (MHR v1.2.2, Meta)", style=b["style"])


# ------------------------------------------------------------------------------- glTF figures
_KAY = {"hip": "upperleg.*", "knee": "lowerleg.*", "ankle": "foot.*", "ball": "toes.*", "shoulder": "upperarm.*", "elbow": "lowerarm.*", "wrist": "wrist.*",
        "pelvis": "hips", "neck": "head"}


def _ces(neck, arm, leg):
    d = {"pelvis": "torso_joint_1" if neck == "neck" else "Skeleton_torso_joint_1", "neck": f"{neck}_joint_1", "head": f"{neck}_joint_2"}
    for s in SIDES:
        for a, k in zip(("shoulder", "elbow", "wrist"), arm[s]):
            d[f"{a}.{s}"] = k
        for a, k in zip(("hip", "knee", "ankle", "ball"), leg[s]):
            d[f"{a}.{s}"] = k
    return d


GLTF_BODIES = {
    **{f"kay_{n.lower()}": dict(file=f"kaykit/{n}.glb", map=_KAY, extra=ex, lic="CC0 (KayKit Adventurers, Kay Lousberg)", style=f"chibi {n.lower()}, {tx}")
       for n, ex, tx in (("Knight", ("Knight_Cape",), "armour and cape"), ("Barbarian", ("Barbarian_Cape", "Barbarian_Hat"), "cape and hat"),
                         ("Mage", ("Mage_Hat",), "robe and tall hat"), ("Rogue", (), "tunic"))},
    "cesium": dict(file="cesium/CesiumMan.glb", lic="CC-BY 4.0 (Cesium)", style="low poly man in a suit, walking pose",
                   map=_ces("Skeleton_neck", {"L": ("Skeleton_arm_joint_L__4_", "Skeleton_arm_joint_L__3_", "Skeleton_arm_joint_L__2_"),
                                              "R": ("Skeleton_arm_joint_R", "Skeleton_arm_joint_R__2_", "Skeleton_arm_joint_R__3_")},
                            {s: [f"leg_joint_{s}_{k}" for k in (1, 2, 3, 5)] for s in SIDES})),
    "rigfig": dict(file="cesium/RiggedFigure.glb", lic="CC-BY 4.0 (Cesium)", style="block figure of 370 vertices",
                   map=_ces("neck", {s: [f"arm_joint_{s}_{k}" for k in (1, 2, 3)] for s in SIDES}, {s: [f"leg_joint_{s}_{k}" for k in (1, 2, 3, 5)] for s in SIDES})),
}
FOX = dict(file="fox/Fox.glb", lic="mesh CC0 (PixelMannen), rig CC-BY 4.0 (tomkranis)", style="low poly fox, standing",
           map={"pelvis": "b_Hip_01", "neck": "b_Neck_04", "head": "b_Head_05", "tail1": "b_Tail01_012", "tail2": "b_Tail02_013", "tail3": "b_Tail03_014",
                "fore_upper.L": "b_LeftUpperArm_09", "fore_lower.L": "b_LeftForeArm_010", "fore_foot.L": "b_LeftHand_011",
                "fore_upper.R": "b_RightUpperArm_06", "fore_lower.R": "b_RightForeArm_07", "fore_foot.R": "b_RightHand_08",
                "hind_upper.L": "b_LeftLeg01_015", "hind_lower.L": "b_LeftLeg02_016", "hind_hock.L": "b_LeftFoot01_017", "hind_foot.L": "b_LeftFoot02_018",
                "hind_upper.R": "b_RightLeg01_019", "hind_lower.R": "b_RightLeg02_020", "hind_hock.R": "b_RightFoot01_021", "hind_foot.R": "b_RightFoot02_022"})
_CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class Glb:
    def __init__(self, path):
        b = open(path, "rb").read()
        n = struct.unpack("<I", b[12:16])[0]
        self.j, self.b = json.loads(b[20:20 + n]), b[20 + n + 8:]
        self.nodes = self.j["nodes"]
        self.par = {c: i for i, x in enumerate(self.nodes) for c in x.get("children", [])}
        self.idx = {x.get("name"): i for i, x in enumerate(self.nodes)}

    def acc(self, i):
        a = self.j["accessors"][i]
        v = self.j["bufferViews"][a["bufferView"]]
        dt, nc = np.dtype(_CT[a["componentType"]]), _NC[a["type"]]
        o, st = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride") or dt.itemsize * nc
        r = np.frombuffer(self.b, np.uint8, (a["count"] - 1) * st + dt.itemsize * nc, o)
        r = np.lib.stride_tricks.as_strided(r, (a["count"], dt.itemsize * nc), (st, 1)).copy().view(dt).reshape(a["count"], nc)
        return r / float(np.iinfo(dt).max) if a.get("normalized") else r

    @staticmethod
    def rot(q):
        x, y, z, w = np.asarray(q, float) / np.linalg.norm(q)
        return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])

    def world(self, i):
        x = self.nodes[i]
        M = np.eye(4)
        if "matrix" in x:
            M = np.array(x["matrix"], float).reshape(4, 4).T
        else:
            M[:3, :3] = self.rot(x.get("rotation", (0, 0, 0, 1))) * np.array(x.get("scale", (1, 1, 1)), float)
            M[:3, 3] = x.get("translation", (0, 0, 0))
        return self.world(self.par[i]) @ M if i in self.par else M


def build_gltf(name, b, data):
    g = Glb(os.path.join(data, b["file"]))
    sk = g.j["skins"][0]
    ibm = g.acc(sk["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)
    W0 = [g.world(i) for i in sk["joints"]]
    # Pose of the file: bind pose (inverse of the bind matrices), taken through the node of the skeleton root
    B = [np.linalg.inv(m) for m in ibm]
    fix = np.eye(4)
    fix[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]                    # Y up -> Z up; glTF faces +Z -> -Y
    root = W0[0] @ np.linalg.inv(B[0])                                  # bind space -> scene
    pos = {n: fix @ root @ B[k] for k, n in enumerate(g.nodes[i].get("name") for i in sk["joints"])}
    mp = {}
    for k, v in b["map"].items():
        if "*" in v:
            for s in SIDES:
                mp[f"{k}.{s}"] = v.replace("*", s.lower())
        else:
            mp[k] = v
    J = {k: pos[v][:3, 3] for k, v in mp.items()}
    axes = {k: (pos[v][:3, :3] / np.linalg.norm(pos[v][:3, :3], axis=0)).T.tolist() for k, v in mp.items()}
    rev = {v: k for k, v in mp.items()}
    segs = sorted(mp)
    jn = [g.nodes[i].get("name") for i in sk["joints"]]

    def owner(i):
        while g.nodes[i].get("name") not in rev and i in g.par:
            i = g.par[i]
        return segs.index(rev.get(g.nodes[i].get("name"), "pelvis"))
    own = np.array([owner(i) for i in sk["joints"]])
    Vs, Fs, Ws, Os, objs, off = [], [], [], [], [], 0
    for i, x in enumerate(g.nodes):
        if "mesh" not in x or ("skin" not in x and x.get("name") not in b.get("extra", ())):
            continue
        for pr in g.j["meshes"][x["mesh"]]["primitives"]:
            P = g.acc(pr["attributes"]["POSITION"]).astype(float)
            f = g.acc(pr["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in pr else np.arange(len(P)).reshape(-1, 3)
            W = np.zeros((len(P), len(segs)))
            if "skin" in x:
                ji, jw = g.acc(pr["attributes"]["JOINTS_0"]).astype(int), g.acc(pr["attributes"]["WEIGHTS_0"]).astype(float)
                for k in range(4):
                    np.add.at(W, (np.arange(len(P)), own[ji[:, k]]), jw[:, k])
                M = fix @ root
            else:                                                       # rigid part on a bone: bone bind pose x local offset
                p = g.par[i]
                M = pos[g.nodes[p]["name"]] @ np.linalg.inv(g.world(p)) @ g.world(i)
                W[:, owner(i)] = 1
            P = P @ M[:3, :3].T + M[:3, 3]
            u, inv = np.unique(np.round(P / np.ptp(P, 0).max(), 6), axis=0, return_inverse=True)       # weld the uv and normal splits
            inv = inv.ravel()
            first = np.unique(inv, return_index=True)[1]
            f = inv[f]
            f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
            Vs.append(P[first])
            Ws.append(W[first] / np.maximum(W[first].sum(1, keepdims=True), 1e-9))
            Fs.append(f + off)
            Os.append(np.full(len(u), len(objs)))
            off += len(u)
        objs.append(x.get("name"))
    # hinge truth: principal rotation axis of the local rotation curves
    hinge = {}
    for h in ("knee", "elbow"):
        for s in SIDES:
            k = f"{h}.{s}"
            if k not in mp:
                continue
            i, acc = g.idx[mp[k]], []
            R0 = np.linalg.inv(pos[g.nodes[g.par[i]]["name"]][:3, :3]) @ pos[mp[k]][:3, :3] if g.nodes[g.par[i]].get("name") in pos else None
            if R0 is None:
                continue
            R0 = R0 / np.linalg.norm(R0, axis=0)
            for an in g.j.get("animations", []):
                for ch in an["channels"]:
                    if ch["target"].get("node") == i and ch["target"]["path"] == "rotation":
                        q = g.acc(an["samplers"][ch["sampler"]]["output"])
                        for qq in q[:: max(1, len(q) // 6)][-6:]:
                            R = R0.T @ Glb.rot(qq)
                            a = np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1)))
                            if 20 <= a <= 175:
                                v = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
                                acc.append(v / np.linalg.norm(v) * a)
            if len(acc) >= 5:
                v = np.array(acc)
                w, E = np.linalg.eigh(v.T @ v)
                ax = pos[mp[k]][:3, :3] @ E[:, 2] * np.sign((v @ E[:, 2]).sum())
                hinge[k] = dict(anim_axis=(ax / np.linalg.norm(ax)).tolist(), anim_share=round(float(w[2] / w.sum()), 3), anim_n=len(v), anim_max=round(float(np.linalg.norm(v, axis=1).max()), 1))
    V = np.concatenate(Vs)
    d = J["ball.L"] - J["ankle.L"] if "ball.L" in J else J["head"] - J["pelvis"]
    d = np.array([d[0], d[1], 0.0])
    a = np.argmax(np.abs(d))
    front = np.zeros(3)
    front[a] = np.sign(d[a])
    return dict(V=V, F=np.concatenate(Fs), W=np.concatenate(Ws), segs=segs, ob=np.concatenate(Os), objects=objs, J=J, axes=axes, hinge=hinge, up=(0, 0, 1),
                front=front, licence=b["lic"], style=b["style"])


# ------------------------------------------------------------------------------- common output
def bend(a, b, c):
    u, v = np.asarray(b, float) - a, np.asarray(c, float) - b
    u, v = u / np.linalg.norm(u), v / np.linalg.norm(v)
    n = np.cross(u, v)
    s = np.linalg.norm(n)
    return float(np.degrees(np.arctan2(s, u @ v))), (n / s if s > 1e-9 else np.zeros(3))


def save(name, d, out):
    J, up, front = d["J"], np.array(d["up"], float), np.array(d["front"], float)
    hinge = {k: dict(v) for k, v in d.get("hinge", {}).items()}
    for h, (a, c) in {"knee": ("hip", "ankle"), "elbow": ("shoulder", "wrist")}.items():
        for s in SIDES:
            if all(f"{k}.{s}" in J for k in (a, h, c)):
                deg, n = bend(J[f"{a}.{s}"], J[f"{h}.{s}"], J[f"{c}.{s}"])
                hinge.setdefault(f"{h}.{s}", {}).update(rest_deg=round(deg, 2), rest_axis=n.tolist())
    for f in FINGERS:
        for s in SIDES:
            if f"{f}_tip.{s}" in J:
                for k, (a, m, c) in {"2": ("1", "2", "3"), "3": ("2", "3", "_tip")}.items():
                    deg, n = bend(J[f"{f}{a}.{s}"], J[f"{f}{m}.{s}"], J[f"{f}{c}.{s}"])
                    hinge[f"{f}{k}.{s}"] = dict(rest_deg=round(deg, 2), rest_axis=n.tolist())
    H = float(np.ptp(d["V"] @ up))
    W = d["W"] if d["W"] is not None else np.zeros((len(d["V"]), 1))
    np.savez_compressed(os.path.join(out, name + ".npz"), V=d["V"], F=d["F"], W=W, ob=d["ob"])
    json.dump(dict(name=name, H=H, up=up.tolist(), front=front.tolist(), left=np.cross(up, front).tolist(), style=d["style"], licence=d["licence"], objects=d["objects"],
                   segments=d["segs"], joints={k: np.asarray(v).tolist() for k, v in J.items()}, bone_axes=d.get("axes", {}), hinge=hinge, skip=d.get("skip", {}),
                   verts=len(d["V"]), tris=len(d["F"])), open(os.path.join(out, name + ".json"), "w"), indent=1)
    kn, el = hinge.get("knee.L", {}), hinge.get("elbow.L", {})
    print(f"BODY {name:14s} H {H:.3f} verts {len(d['V'])} tris {len(d['F'])} joints {len(J)} front {front.astype(int).tolist()} bend knee {kn.get('rest_deg')} elbow {el.get('rest_deg')}",
          "anim share", kn.get("anim_share"), el.get("anim_share"))


ALL = {**{k: "mh" for k in MH_BODIES}, **{k: "mhr" for k in MHR_BODIES}, **{k: "gltf" for k in GLTF_BODIES}, "fox": "fox"}


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--only", nargs="*")
    p.add_argument("--weights", help="mpfb_m.npz of bodies.py: skin weights for the MakeHuman topology (needed for pose and proportion variants)")
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for n, k in ALL.items():
        if a.only and n not in a.only:
            continue
        need = {"mh": "mh/base.obj", "mhr": "mhr/mhr_lod2.npz", "fox": "fox/Fox.glb"}.get(k) or GLTF_BODIES[n]["file"]
        if not os.path.isfile(os.path.join(a.data, need)):
            print("SKIP", n, "not fetched:", need)
            continue
        d = build_mh(n, MH_BODIES[n], a.data, a.weights) if k == "mh" else build_mhr(n, MHR_BODIES[n], a.data) if k == "mhr" else \
            build_gltf(n, FOX if k == "fox" else GLTF_BODIES[n], a.data)
        save(n, d, a.out)


if __name__ == "__main__":
    main()
