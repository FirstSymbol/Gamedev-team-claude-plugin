"""Build norms.json, the bands the grader compares clips with (host Python, numpy + scipy; data readers and licences in gait_data.py).

walk: WBDS, 24 young adults overground at slow / normal / fast speed. run: RBDS, EVEN subjects only (the tool was fitted on the odd ones).
gait_clip.py takes its walking curves from another laboratory (Lencioni et al. 2019), so the walking bands share nothing with the tool.
Only means and standard deviations are stored. `path` holds cadence, step and pelvis travel of 12 treadmill subjects at 8 walking and 3 running speeds.

Usage: python make_norms.py --wbds DIR --rbds DIR [--out norms.json]
  DIR of wbds: ang/ knt/ mkr/ WBDSinfo.csv; DIR of rbds: *processed.txt, *runT??markers.txt
"""
import argparse
import csv
import glob
import json
import os
import re

import numpy as np
from scipy.signal import butter, filtfilt, find_peaks

from gait_data import G, fill, rbds, table, wbds

K = np.arange(0, 101, 2)
LEG_RUN = 0.90  # m, typical leg of the running set (its marker files carry no leg length)


def band(a):
    return {"mean": [round(float(x), 2) for x in np.mean(a, 0)[K]], "sd": [round(float(x), 2) for x in np.std(a, 0, ddof=1)[K]]}


def two(x, n=4):
    return [round(float(np.mean(x)), n), round(float(np.std(x)), n)]


def pelvis_path(f, v, leg, run, fs=150.0):
    """[vhat, cycle time, step, vertical p-p, lateral p-p] of one treadmill file, in units of leg length and sqrt(leg/g)."""
    head, d = table(f, "\t")
    m = {c: d[:, i] for i, c in enumerate(head) if i < d.shape[1]}
    b, a = butter(2, 10 / (fs / 2))
    g = lambda k: filtfilt(b, a, fill(m[k]))  # noqa: E731
    p = {ax: np.mean([g(q + ax) for q in ("R.ASIS", "L.ASIS", "R.PSIS", "L.PSIS")], 0) for ax in "XYZ"}
    h = g(("R.Heel.Bottom" if run else "R.Heel") + "X") - p["X"]
    pk = find_peaks(h, distance=int(fs * (0.45 if run else 0.7)), prominence=100)[0]
    if len(pk) < 5:
        return None
    T, c = np.median(np.diff(pk)) / fs, []
    for i, j in zip(pk[:-1], pk[1:]):
        if abs((j - i) / fs - T) <= 0.15 * T:
            t, r, w = np.linspace(i, j, 101), np.arange(len(h)), np.linspace(0, 1, 101)
            y, z = np.interp(t, r, p["Y"]), np.interp(t, r, p["Z"])
            c.append((np.ptp(y), np.ptp(z - (z[-1] - z[0]) * w)))
    c = np.median(c, 0) / 1000 / leg
    return [v / np.sqrt(G * leg), T * np.sqrt(G / leg), v * T / 2 / leg, c[0], c[1]]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wbds", required=True)
    ap.add_argument("--rbds", required=True)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "norms.json"))
    a = ap.parse_args()
    out = {"about": "mean and SD between people, % of cycle from foot strike; degrees; source and licence in make_norms.py", "phase": [int(k) for k in K],
           "walk": {}, "run": {}, "path": {}}
    for sp, (ch, vh, st) in wbds(a.wbds).items():
        out["walk"][{"S": "slow", "C": "normal", "F": "fast"}[sp]] = {
            "vhat": round(float(vh.mean()), 4), "subjects": len(vh), "stance": two(st), **{n: band(x) for n, x in ch.items() if n != "hip"}}
    for sp, (ch, st, cyc) in rbds(a.rbds, 0).items():
        v = int(sp) / 10
        out["run"][f"{v}"] = {"vhat": round(v / np.sqrt(G * LEG_RUN), 4), "subjects": len(ch["knee"]), "stance": two(st),
                              "cycle": two(cyc * np.sqrt(G / LEG_RUN)), "vertical": two(np.ptp(ch["up"], 1) / LEG_RUN),
                              **{n: band(ch[n]) for n in ("thigh", "knee", "ankle", "foot", "tilt", "list", "rot")}}
    info = {r["FileName"]: r for r in csv.DictReader(open(os.path.join(a.wbds, "WBDSinfo.csv"), encoding="utf-8-sig"))}
    for gait, files in (("walk", sorted(glob.glob(os.path.join(a.wbds, "mkr", "*walkT0?mkr.txt")))), ("run", sorted(glob.glob(os.path.join(a.rbds, "*runT?5markers.txt"))))):
        rows = {}
        for f in files:
            b = os.path.basename(f)
            if gait == "walk":
                k, v, leg = re.search(r"T0(\d)", b).group(1), float(info[b]["GaitSpeed(m/s)"]), float(info[b]["LegLength"])
            else:
                k = re.search(r"T(\d5)", b).group(1)
                v, leg = int(k) / 10, LEG_RUN
            try:
                p = pelvis_path(f, v, leg, gait == "run")
            except (KeyError, ValueError):  # a few files lack a marker
                p = None
            if p:
                rows.setdefault(k, []).append(p)
        out["path"][gait] = [{"vhat": round(float(np.mean([q[0] for q in x])), 4), "n": len(x), **{n: two([q[j] for q in x]) for j, n in
                             ((1, "cycle"), (2, "step"), (3, "vertical"), (4, "lateral"))}} for k, x in sorted(rows.items())]
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(out, separators=(",", ":")) + "\n")
    for g in ("walk", "run"):
        for n, x in out[g].items():
            print(g, n, "vhat", x["vhat"], "n", x["subjects"], "stance", x["stance"], "sd thigh knee ankle", [round(float(np.mean(x[c]["sd"])), 1) for c in ("thigh", "knee", "ankle")])
        for x in out["path"][g]:
            print("  path", x)


if __name__ == "__main__":
    main()
