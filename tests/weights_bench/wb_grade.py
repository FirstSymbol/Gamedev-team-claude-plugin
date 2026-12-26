"""Grade a weight table against a bench case: distance to the true weights, joints in motion, leaks, loose parts, hygiene.

numpy only and independent of every tool under test. Lengths are millimetres on a character scaled to 1.75 m, so cases compare.
Usage (host Python or Blender): python wb_grade.py CASE_DIR WEIGHTS.npz     npz: W (verts x groups), names (group names)
"""
import json
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wb_lib as L  # noqa: E402

POSE_KEYS = ("stretch_p99", "stretch_p999", "squash_p1", "vol_loss", "bulge", "ring_area", "leak_mm", "leak_share", "lag_mm", "rms_mm")
_CACHE = {}


def load_case(d):
    d = os.path.abspath(d)
    if d not in _CACHE:
        z = dict(np.load(os.path.join(d, "case.npz")))
        with open(os.path.join(d, "case.json"), encoding="utf-8") as f:
            _CACHE.clear()
            _CACHE[d] = (z, json.load(f))
    return _CACHE[d]


def table(info, W, names):
    """Method weights on the case bones -> (n x nb table, weight per vertex that sits on control or unknown bones)."""
    ix = {b: i for i, b in enumerate(info["bones"])}
    out, other = np.zeros((len(W), len(ix))), np.zeros(len(W))
    bm = info.get("bone_map")
    for k, n in enumerate(names):
        hits = bm.get(n) if bm else ([[n, 1.0]] if n in ix else None)
        if hits:
            for b, s in hits:
                out[:, ix[b]] += W[:, k] * s
        else:
            other += W[:, k]
    return out, other


def pose_verts(V, W, D):
    s = W.sum(1)
    X = L.lbs(V, W / np.maximum(s, 1e-9)[:, None], D)
    X[s < 1e-4] = V[s < 1e-4]       # a vertex without weight stays behind
    return X


def look(z, info):
    """Fixed places to look at (rings, volumes, zones, still verts), from the rest mesh and the true weights only."""
    if "_look" in z:
        return z["_look"]
    V, T, E, W, isl = z["V"], z["T"], z["E"], z["W"].astype(float), z["isl"]
    rep = np.full(z["weld"].max() + 1, -1)
    body = isl == 0
    order = np.nonzero(body)[0][::-1]
    rep[z["weld"][order]] = order
    Tw = rep[z["weld"][T[body[T].all(1)]]]
    Tw = Tw[(Tw[:, 0] != Tw[:, 1]) & (Tw[:, 1] != Tw[:, 2]) & (Tw[:, 0] != Tw[:, 2])]
    joints, poses = {}, []
    for p in info["poses"]:
        ks = []
        for j in p["joints"]:
            key = json.dumps([j["c"], j["a"], j["kind"], round(j["r"], 9)])
            if key not in joints:
                c, a, r = np.array(j["c"]), np.array(j["a"]), j["r"]
                share = W[:, j["limb"]].sum(1)
                near = body & (np.linalg.norm(V - c, axis=1) < 2.5 * r) & (share > 0.2)
                tl = Tw[(share[Tw] > 0.35).all(1)]
                t = Tw[near[Tw].all(1)]
                B = L.boundary(t) if len(t) else np.zeros((0, 2), int)
                g = L.ring(V, tl, c, a, c) if len(tl) else None
                joints[key] = dict(c=c, r=r, kind=j["kind"], zone=near, tri=t, B=B, lab=L.loop_ids(B),
                                   e=E[near[E].all(1)], ring=g, area=L.loop_area(L.ring_pts(V, g)) if g else 0,
                                   vol=L.closed_volume(V, t, B, L.loop_ids(B)) if len(t) > 3 else 0)
            ks.append(joints[key])
        far = body.copy()
        for q in ks:
            far &= np.linalg.norm(V - q["c"], axis=1) > 3.0 * q["r"]
        poses.append((ks, far))
    va = L.vert_area(V, T)
    z["_look"] = dict(poses=poses, va=va, body=body, len0=np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1))
    return z["_look"]


def pct(x, q, d=1.0):
    return float(np.percentile(x, q)) if len(x) else d


def grade(case_dir, W, names):
    z, info = load_case(case_dir)
    lk = look(z, info)
    V, E, D, isl = z["V"], z["E"], z["D"], z["isl"]
    Wt = z["W"].astype(float)
    mm = 1750.0 / info["H"]
    W = np.nan_to_num(np.asarray(W, float), nan=0.0)
    if len(W) != len(V):
        raise ValueError(f"weight table has {len(W)} rows, case has {len(V)} vertices")
    Wm, other = table(info, W, names)
    s = Wm.sum(1)
    n = len(V)
    out = dict(case=info["name"], set=info["set"], kind=info["kind"], truth=info["truth"], verts=n, bones=len(info["bones"]))
    out["hygiene"] = dict(
        unweighted=float((s < 1e-3).mean()), not_normal=float((np.abs(s + other - 1) > 2e-3).mean()), control=float(other.sum() / max((s + other).sum(), 1e-9)),
        infl_max=int((W > 1e-5).sum(1).max()) if W.size else 0, over4=float(((W > 1e-5).sum(1) > 4).mean()) if W.size else 0.0,
        empty=[b for i, b in enumerate(info["bones"]) if Wt[:, i].sum() > 0.5 and Wm[:, i].sum() < 1e-3])
    N = Wm / np.maximum(s, 1e-9)[:, None]
    va, body = lk["va"] + 1e-15, lk["body"]
    # distance to the true weights: twist and helper bones merged, area weighted
    grp, lab = {}, []
    for b in info["bones"]:
        lab.append(grp.setdefault(info["merge"].get(b, b), len(grp)))
    G = np.zeros((len(lab), len(grp)))
    G[np.arange(len(lab)), lab] = 1
    d = 0.5 * np.abs((N - Wt) @ G).sum(1)
    d[s < 1e-3] = 1.0
    raw = 0.5 * np.abs(N - Wt).sum(1)
    out["l1"] = float((d * va)[body].sum() / va[body].sum())
    out["l1_verts"], out["l1_raw"], out["l1_p95"] = float(d[body].mean()), float(raw[body].mean()), pct(d[body], 95, 0)
    # weight on bones more than two joints away from every bone the author used there
    par = z["parent"]
    nb = len(par)
    hop = np.full((nb, nb), 99)
    hop[np.arange(nb), np.arange(nb)] = 0
    for i, p in enumerate(par):
        if p >= 0:
            hop[i, p] = hop[p, i] = 1
    for k in range(nb):
        hop = np.minimum(hop, hop[:, k:k + 1] + hop[k:k + 1])
    own = Wt > 0.02
    dist = np.where(own.any(1)[:, None], np.min(np.where(own[:, None, :], hop[None], 99), 2) if n * nb * nb < 6e7 else
                    np.stack([np.where(own, hop[i][None], 99).min(1) for i in range(nb)], 1), 0)
    out["bleed"] = float(((N * (dist > 2)).sum(1) * va)[body].sum() / va[body].sum())
    # poses
    rows = []
    for (ks, far), P, Dp in zip(lk["poses"], info["poses"], D):
        Xt, Xm = pose_verts(V, Wt, Dp), pose_verts(V, N * (s > 1e-3)[:, None], Dp)
        move = np.linalg.norm(Xt - V, axis=1) * mm
        full = Wt[:, P["moved"]].sum(1) > 0.998
        still = far & (move < 0.5)
        row = dict(name=P["name"], group=P["group"])
        q = np.linalg.norm(Xm - V, axis=1)[still] * mm
        row["leak_mm"], row["leak_share"] = float(q.max()) if len(q) else 0.0, float((va[still] * (q > 3)).sum() / va[body].sum()) if len(q) else 0.0
        g = np.linalg.norm(Xm - Xt, axis=1) * mm
        row["lag_mm"] = pct(g[far & full & body], 99.5, 0.0)
        zone = np.zeros(n, bool)
        st, vol, bul, ar = [], [], [], []
        for k in ks:
            zone |= k["zone"]
            if len(k["e"]):
                e = k["e"]
                l0 = np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1)
                l1 = np.linalg.norm(Xm[e[:, 0]] - Xm[e[:, 1]], axis=1)
                st.append((l1 / np.maximum(l0, 1e-12))[l0 > 1e-7 * info["H"]])
            if k["vol"] > 0 and k["kind"] != "twist":
                r = L.closed_volume(Xm, k["tri"], k["B"], k["lab"]) / k["vol"]
                vol.append(max(1 - r, 0))
                bul.append(max(r - 1, 0))
            if k["ring"] and k["kind"] != "hub":
                ar.append(L.loop_area(L.ring_pts(Xm, k["ring"])) / max(k["area"], 1e-18))
        if not ks:
            zone = body & (move > 0.5)
            e = E[body[E].all(1)]
            l0 = np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1)
            st.append((np.linalg.norm(Xm[e[:, 0]] - Xm[e[:, 1]], axis=1) / np.maximum(l0, 1e-12))[l0 > 1e-7 * info["H"]])
        st = np.concatenate(st) if st else np.ones(1)
        row.update(stretch_p99=pct(st, 99), stretch_p999=pct(st, 99.9), squash_p1=pct(st, 1), vol_loss=max(vol) if vol else 0.0, bulge=max(bul) if bul else 0.0,
                   ring_area=min(ar) if ar else 1.0, rms_mm=float(np.sqrt((g[zone] ** 2 * va[zone]).sum() / va[zone].sum())) if zone.any() else 0.0)
        rows.append(row)
    out["poses"] = rows
    groups = {}
    for r in rows:
        groups.setdefault(r["group"], []).append(r)
    out["groups"] = {k: {m: float(np.mean([r[m] for r in v])) for m in POSE_KEYS} for k, v in groups.items()}
    main = [v for k, v in out["groups"].items() if k not in ("combo",)]
    out["mean"] = {m: float(np.mean([g[m] for g in main])) for m in POSE_KEYS}
    out["worst"] = {m: float((min if m in ("squash_p1", "ring_area") else max)(r[m] for r in rows)) for m in POSE_KEYS}
    # loose parts
    parts = []
    bix = {int(z["src"][i]): i for i in np.nonzero(body)[0][::-1]}
    for i, p in enumerate(info["parts"]):
        m = np.nonzero(isl == i + 1)[0]
        w = N[m].mean(0)
        top = info["bones"][int(w.argmax())]
        r = dict(name=p["name"], kind=p["kind"], bone=top, share=float(w.max()))
        if p["kind"] == "rigid":
            r["host_ok"] = top in p["hosts"]
            r["bend_mm"] = max(L.rigid_residual(V[m], pose_verts(V[m], N[m], Dp)) for Dp in D) * mm
        else:
            k = np.array([bix.get(int(q), -1) for q in z["src"][m]])
            a, b = m[k >= 0], k[k >= 0]
            gap = 0.0
            if len(a):
                g0 = np.linalg.norm(V[a] - V[b], axis=1)
                for Dp in D:
                    g1 = np.linalg.norm(pose_verts(V[a], N[a], Dp) - pose_verts(V[b], N[b], Dp), axis=1)
                    gap = max(gap, float(np.percentile(np.abs(g1 - g0), 99)) * mm)
            r["part_mm"] = gap
        parts.append(r)
    out["parts"] = parts
    # seams: vertices that share a place must share weights
    w = z["weld"]
    cnt = np.bincount(w)
    if (cnt > 1).any():
        lo, hi = np.full((len(cnt), nb), 9.0), np.full((len(cnt), nb), -9.0)
        np.minimum.at(lo, w, N)
        np.maximum.at(hi, w, N)
        out["seam_diff"] = float((hi - lo)[cnt > 1].max())
        lo, hi = np.full((len(cnt), 3), 1e18), np.full((len(cnt), 3), -1e18)
        tear = 0.0
        for Dp in D[:: max(len(D) // 12, 1)]:
            X = pose_verts(V, N, Dp)
            lo[:], hi[:] = 1e18, -1e18
            np.minimum.at(lo, w, X)
            np.maximum.at(hi, w, X)
            tear = max(tear, float(np.linalg.norm((hi - lo)[cnt > 1], axis=1).max()) * mm)
        out["seam_tear_mm"] = tear
    out["asym"] = asymmetry(z, info, N, body)
    return out


def swap_name(n, names):
    for a, b in ((r"\.L\b", ".R"), (r"^Left", "Right"), (r"_l$", "_r")):
        m = re.sub(a, b, n, count=1)
        if m != n:
            return m if m in names else None
    return None


def asymmetry(z, info, N, body):
    """Mean L1 between a vertex and its mirror twin (0 = perfectly mirrored); None when the mesh has no mirror twin set."""
    f = np.array(info["front"])
    lat = np.cross(f, [0, 0, 1.0])
    nm = info["bones"]
    pairs = [(i, nm.index(swap_name(n, nm))) for i, n in enumerate(nm) if swap_name(n, nm)]
    if len(pairs) < 3:
        return None
    pl = np.mean([(z["head"][i] + z["head"][j]) @ lat / 2 for i, j in pairs])
    ids = np.nonzero(body)[0]
    ids = ids[:: max(len(ids) // 1500, 1)]
    M = z["V"][ids] - 2 * np.outer(z["V"][ids] @ lat - pl, lat)
    j, d = L.nearest(M, z["V"][body])
    ok = d[:, 0] < 2e-3 * info["H"]
    if ok.mean() < 0.6:
        return None
    perm = np.arange(len(nm))
    for i, k in pairs:
        perm[i], perm[k] = k, i
    b = np.nonzero(body)[0][j[ok, 0]]
    return float(0.5 * np.abs(N[ids[ok]] - N[b][:, perm]).sum(1).mean())


def line(g):
    """One row of the report table."""
    m, h = g["mean"], g["hygiene"]
    rigid = [p for p in g["parts"] if p["kind"] == "rigid"]
    soft = [p for p in g["parts"] if p["kind"] != "rigid"]
    return dict(case=g["case"], l1=g["l1"], bleed=g["bleed"], rms_mm=m["rms_mm"], stretch_p99=m["stretch_p99"], stretch_p999=m["stretch_p999"], squash_p1=m["squash_p1"],
                vol_loss=m["vol_loss"], bulge=m["bulge"], ring_area=m["ring_area"], leak_max=g["worst"]["leak_mm"], leak_share=m["leak_share"], lag_mm=m["lag_mm"],
                unweighted=h["unweighted"], control=h["control"], over4=h["over4"], empty=len(h["empty"]), rigid_bad=sum(1 for p in rigid if not p["host_ok"] or p["bend_mm"] > 1),
                rigid_n=len(rigid), part_mm=max([p["part_mm"] for p in soft], default=0.0), seam=g.get("seam_diff", 0.0), asym=g["asym"] if g["asym"] is not None else float("nan"))


if __name__ == "__main__":
    q = np.load(sys.argv[2], allow_pickle=False)
    print(json.dumps(line(grade(sys.argv[1], q["W"], [str(x) for x in q["names"]])), indent=1))
