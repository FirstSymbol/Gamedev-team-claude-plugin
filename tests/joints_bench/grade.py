"""Joint bench grader: joints and hinge axes of any tool against the hand-placed truth. Numpy only; imports none of the tools.

Truth: DIR/<body>.npz + .json (bodies.py, families.py, variants.py).
Result: {"joints": {name: [x, y, z] | {"p": [...]}}, "hinges": {"knee.L": [x, y, z], ...}, "seconds": s} in the world space of the truth.
Usage: python grade.py --truth DIR --results DIR [--names a b ...] [--json out.json] [--label TEXT]
"""
import argparse
import glob
import json
import os

import numpy as np

SIDES = ("L", "R")
MAIN = [f"{j}.{s}" for j in ("hip", "knee", "ankle", "shoulder", "elbow", "wrist") for s in SIDES] + ["neck", "head"]
SECOND = [f"{j}.{s}" for j in ("ball", "toe", "clavicle") for s in SIDES] + ["pelvis"]
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
HAND = [f"{f}{k}.{s}" for f in FINGERS for k in ("1", "2", "3") for s in SIDES]


def winding(V, F, P, block=4000000):
    """Generalised winding number of the surface around every point of P (1 inside, 0 outside); own copy, not the tool's."""
    out = np.zeros(len(P))
    n = max(1, block // max(len(F), 1))
    for i in range(0, len(P), n):
        q = P[i:i + n, None]
        a, b, c = V[F[:, 0]][None] - q, V[F[:, 1]][None] - q, V[F[:, 2]][None] - q
        la, lb, lc = (np.linalg.norm(x, axis=2) for x in (a, b, c))
        num = np.einsum("ijk,ijk->ij", a, np.cross(b, c))
        den = la * lb * lc + np.einsum("ijk,ijk->ij", a, b) * lc + np.einsum("ijk,ijk->ij", b, c) * la + np.einsum("ijk,ijk->ij", c, a) * lb
        out[i:i + n] = np.arctan2(num, den).sum(1) / (2 * np.pi)
    return out


def hinge_truth(h, lateral=None):
    """(axis, source) or (None, reason): given > clear bend at rest > one clear axis in the clips > slight bend at rest.
    lateral (knees only): a bend plane more than 30 deg off it is a knock-knee or a splayed leg, not the flexion plane, and proves nothing."""
    if h.get("given_axis"):
        return np.array(h["given_axis"]), "given"
    side = lateral is not None and abs(np.dot(h.get("rest_axis", lateral), lateral)) < np.cos(np.radians(30))
    if h.get("rest_deg", 0) >= 8 and not side:
        return np.array(h["rest_axis"]), "rest"
    if h.get("anim_share", 0) >= 0.9:
        return np.array(h["anim_axis"]), "clips"
    if h.get("rest_deg", 0) >= 5 and not side:
        return np.array(h["rest_axis"]), "rest"
    return None, "straight at rest and no clean clip"


def _p(v):
    return np.array(v["p"] if isinstance(v, dict) else v, float)


def grade(truth_npz, res):
    m = json.load(open(truth_npz[:-4] + ".json"))
    z = np.load(truth_npz)
    H, T, skip = m["H"], {k: np.array(v) for k, v in m["joints"].items()}, m.get("skip", {})
    R = {k: _p(v) for k, v in (res.get("joints") or {}).items() if v is not None}
    err = {}
    for k in MAIN + SECOND + HAND:
        if k in T and k.split(".")[0] not in skip:
            err[k] = float(np.linalg.norm(R[k] - T[k]) / H * 100) if k in R and np.isfinite(R[k]).all() else None
    hin = {}
    for k, h in m["hinge"].items():
        ax, src = hinge_truth(h, np.array(m["left"]) if k.startswith("knee") else None)
        if ax is None:
            continue
        g = (res.get("hinges") or {}).get(k)
        if g is None:
            hin[k] = None
            continue
        c = float(np.dot(ax, g) / np.linalg.norm(ax) / np.linalg.norm(g))
        hin[k] = dict(deg=round(float(np.degrees(np.arccos(min(1, abs(c))))), 2), sign_ok=bool(c > 0), src=src)
    names = [k for k in R if k in MAIN + HAND and np.isfinite(R[k]).all()]
    w = winding(z["V"], z["F"], np.array([R[k] for k in names])) if names else np.zeros(0)
    inside = {k: bool(x > 0.5) for k, x in zip(names, w)}
    # symmetry: mirror plane of the truth joints
    L = [k for k in T if k.endswith(".L") and k[:-1] + "R" in T]
    n = np.mean([T[k] - T[k[:-1] + "R"] for k in L], 0)
    n /= np.linalg.norm(n)
    o = np.mean([(T[k] + T[k[:-1] + "R"]) / 2 for k in L], 0)

    def sym(X):
        d = [np.linalg.norm(X[k] - 2 * ((X[k] - o) @ n) * n - X[k[:-1] + "R"]) for k in L if k in X and k[:-1] + "R" in X and k in MAIN]
        return round(float(max(d) / H * 100), 3) if d else None
    return dict(body=m["name"], H=H, err=err, hinge=hin, inside=inside, sym=sym(R), sym_truth=sym(T), seconds=res.get("seconds"), error=res.get("error"))


def pool(rows, names=MAIN):
    e, miss = [], 0
    for r in rows:
        for k in names:
            if k in r["err"]:
                if r["err"][k] is None:
                    miss += 1
                    e.append(np.inf)
                else:
                    e.append(r["err"][k])
    e = np.array(e)
    if not len(e):
        return dict(n=0, missing=0)
    f = np.sort(e)
    q = (lambda p: float(f[min(len(f) - 1, int(np.ceil(p * len(f))) - 1)]))
    return dict(n=len(e), missing=miss, median=round(q(.5), 2), p90=round(q(.9), 2), max=round(float(f[-1]), 2))


def summary(rows):
    h = [x for r in rows for k, x in r["hinge"].items() if k.split(".")[0] in ("knee", "elbow")]
    hf = [x for r in rows for k, x in r["hinge"].items() if k[:3] in ("thu", "ind", "mid", "rin", "pin")]
    ins = [v for r in rows for k, v in r["inside"].items() if k in MAIN]
    d = [90.0 if x is None else x["deg"] for x in h]
    df = [x["deg"] for x in hf if x]
    return dict(bodies=len(rows), main=pool(rows), second=pool(rows, SECOND), fingers=pool(rows, HAND),
                per_joint={j: pool(rows, [k for k in MAIN if k.split(".")[0] == j]) for j in ("hip", "knee", "ankle", "shoulder", "elbow", "wrist", "neck", "head")},
                hinge=dict(n=len(d), median=round(float(np.median(d)), 1), p90=round(float(np.quantile(d, .9)), 1), wrong_sign=sum(1 for x in h if x and not x["sign_ok"]),
                           missing=sum(x is None for x in h)) if d else None,
                hinge_fingers=dict(n=len(df), median=round(float(np.median(df)), 1), p90=round(float(np.quantile(df, .9)), 1)) if df else None,
                inside=round(100 * float(np.mean(ins)), 1) if ins else None, sym_max=max((r["sym"] for r in rows if r["sym"] is not None), default=None),
                seconds=round(float(np.median([r["seconds"] for r in rows if r["seconds"]])), 1) if any(r["seconds"] for r in rows) else None)


def table(rows):
    L = ["| body | main median %H | main p90 | worst joint | fingers median | knee hinge deg | elbow hinge deg | inside | sym %H | s |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        a, f = pool([r]), pool([r], HAND)
        if not a["n"]:
            L.append(f"| {r['body']} | - | | {r.get('error') or 'no joints'} |||||||")
            continue
        w = max((k for k in MAIN if k in r["err"]), key=lambda k: np.inf if r["err"][k] is None else r["err"][k])
        hh = {j: [x for k, x in r["hinge"].items() if k.startswith(j)] for j in ("knee", "elbow")}
        tx = {j: "-" if not v else "/".join("none" if x is None else f"{x['deg']:.0f}" + ("" if x["sign_ok"] else "!") for x in v) for j, v in hh.items()}
        ins = [v for k, v in r["inside"].items() if k in MAIN]
        L.append(f"| {r['body']} | {a['median']} | {a['p90']} | {w} {r['err'][w] if r['err'][w] is None else round(r['err'][w], 1)} | {f.get('median', '-')} | {tx['knee']} | {tx['elbow']} | "
                 f"{sum(ins)}/{len(ins)} | {r['sym']} | {'' if r['seconds'] is None else round(r['seconds'], 1)} |")
    return "\n".join(L)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--truth", required=True)
    p.add_argument("--results", required=True)
    p.add_argument("--names", nargs="*")
    p.add_argument("--json")
    p.add_argument("--label", default="")
    a = p.parse_args()
    rows = []
    for f in sorted(glob.glob(os.path.join(a.results, "*.json"))):
        n = os.path.basename(f)[:-5]
        t = os.path.join(a.truth, n + ".npz")
        if (a.names and n not in a.names) or not os.path.isfile(t):
            continue
        rows.append(grade(t, json.load(open(f))))
    s = summary(rows)
    print(f"## {a.label} ({len(rows)} bodies)\n" + table(rows))
    print("\npooled:", json.dumps(s))
    if a.json:
        json.dump(dict(label=a.label, summary=s, rows=rows), open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
