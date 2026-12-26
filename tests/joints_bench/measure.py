"""Joint bench, host Python: joint proposal error, findings on sound rigs and seeded faults, on the truth files of bodies.py / families.py.

Usage: python measure.py place|sound|faults --truth DIR NAME [NAME ...]        (NAME = file name without .npz; names without a file are skipped)
place = distance to the hand-placed joint in % of height; sound = findings on the untouched rig; faults = share of seeded faults that a new finding names.
"""
import argparse
import collections
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
import _joints as jt  # noqa: E402

MAIN = ("hip", "knee", "ankle", "shoulder", "elbow", "wrist")


def load(d, n):
    z, m = np.load(os.path.join(d, n + ".npz")), json.load(open(os.path.join(d, n + ".json"), encoding="utf8"))
    J = {k: np.array(p) for k, p in m["joints"].items() if k.split(".")[0] not in m["skip"]}
    blender_axes = n[:3] not in ("ces", "rig")                      # glTF joint frames are not Blender bone axes
    X = {k: np.array(a) for k, a in m["bone_axes"].items() if k in J and blender_axes}
    return z["V"], z["F"], J, X, m, "realistic" if n[:2] in ("mh", "mp", "pi") else "stylised"


def place(d, n):
    V, F, J, _, m, _ = load(d, n)
    P, _, _ = jt.propose(V, F, m["up"], m["front"])
    e = {k: float(np.linalg.norm(P[k] - J[k]) / m["H"] * 100) for k in P if k in J and k.split(".")[0] not in ("ball", "toe")}
    print(n, {k: round(v, 1) for k, v in e.items() if not k.endswith(".R")})
    return list(e.values())


def sound(d, n):
    V, F, J, X, m, st = load(d, n)
    r = jt.judge(V, F, J, X, None, m["up"], m["front"], st)
    print(n, dict(collections.Counter(f["level"] for f in r["findings"])), r["not_checked"])
    for f in r["findings"]:
        if f["level"] == "error":
            print("   ", f["check"], f["joint"], f["value"], f["limit"])


def turn(axis, deg):
    a, (x, y, z) = np.radians(deg), axis / np.linalg.norm(axis)
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def faults(d, n):
    V, F, J, X, m, st = load(d, n)
    up, fr, H = np.array(m["up"], float), np.array(m["front"], float), m["H"]
    lf, rng = np.cross(up, fr), np.random.default_rng(len(V))
    mirror = np.eye(3) - 2 * np.outer(lf, lf)
    fixed = jt.propose(V, F, up, fr)
    keep, jt.propose = jt.propose, lambda *a: fixed                 # the body does not change between the faults
    judge = lambda J, X: jt.judge(V, F, J, X, None, up, fr, st)["findings"]
    base = {(f["check"], f["joint"]) for f in judge(J, X)}
    out = []

    def seed(kind, j, dJ, dX):
        b = j.split(".")[0]
        new = [f for f in judge({**J, **dJ}, {**X, **dX}) if (f["check"], f["joint"]) not in base and f["level"] != "advice" and f["joint"].split(".")[0] == b]
        out.append((kind, n, b, bool(new)))
    for b in MAIN:
        le, ri = b + ".L", b + ".R"
        if le not in J:
            continue
        v = rng.normal(size=3)
        v *= 0.04 * H / np.linalg.norm(v)
        seed("moved 4 %, one side", le, {le: J[le] + v}, {})
        seed("moved 4 %, both sides", le, {le: J[le] + v, ri: J[ri] + mirror @ v}, {})
        seed("sides swapped", le, {le: J[ri], ri: J[le]}, {le: X[ri], ri: X[le]} if le in X else {})
        seed("outside", le, {le: J[le] + (lf if b == "ankle" else fr) * 0.12 * H}, {})
        if le in X:
            one = {le: X[le] @ turn(X[le][1], 40).T}
            seed("roll 40 deg, one side", le, {}, one)
            if b in ("knee", "elbow"):
                seed("roll 40 deg, both sides", le, {}, {**one, ri: X[ri] @ turn(X[ri][1], -40).T})
    for b, a, e, back in (("knee", "hip", "ankle", -fr), ("elbow", "shoulder", "wrist", fr)):
        if all(q + ".L" in J for q in (a, b, e)):
            dJ = {}
            for s in (".L", ".R"):
                A, E, P = J[a + s], J[e + s], J[b + s]
                w = (E - A) / np.linalg.norm(E - A)
                dJ[b + s] = A + w * ((P - A) @ w) + back * 0.012 * np.linalg.norm(E - A)
            seed("bend reversed", b + ".L", dJ, {})
    jt.propose = keep
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("what", choices=["place", "sound", "faults"])
    p.add_argument("names", nargs="+")
    p.add_argument("--truth", required=True)
    a = p.parse_args()
    R = []
    for n in a.names:
        if not os.path.isfile(os.path.join(a.truth, n + ".npz")):
            print("SKIP", n, "no truth file")
            continue
        R += globals()[a.what](a.truth, n) or []
    if a.what == "place" and R:
        print(f"{len(R)} joints: median {np.median(R):.2f} p90 {np.quantile(R, 0.9):.2f} max {max(R):.2f} % of height")
    if a.what == "faults" and R:
        for k in dict.fromkeys(q[0] for q in R):
            s = [q for q in R if q[0] == k]
            print(f"{k:24s} {sum(q[3] for q in s)}/{len(s)}  missed: {[q[1:3] for q in s if not q[3]]}")
        print("all", sum(q[3] for q in R), "/", len(R))


if __name__ == "__main__":
    main()
