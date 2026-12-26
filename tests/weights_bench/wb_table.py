"""Grade saved weight tables and print the bench tables: one method in detail, or several side by side. No Blender needed.

Usage: python wb_table.py --cases DIR --res DIR --tags bind_mesh skin_weights [--set dev|holdout|all] [--only CASE ...] [--detail] [--groups] [--md FILE]
The tag "truth" is the authors' own weights and needs no saved file. Means are taken over the cases that every shown method finished
(a mesh without weights does not stretch, so failures would look good); failures are counted apart.
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wb_grade  # noqa: E402

COLS = ["l1", "bleed", "rms_mm", "stretch_p99", "stretch_p999", "squash_p1", "vol_loss", "bulge", "ring_area", "leak_max", "leak_share", "lag_mm",
        "unweighted", "control", "over4", "empty", "rigid_bad", "part_mm", "seam", "asym", "secs"]
CODE = os.path.getmtime(wb_grade.__file__)


def fmt(k, v):
    if isinstance(v, str):
        return v
    if v != v:
        return "-"
    if k in ("empty", "rigid_bad"):
        return f"{v:.1f}".rstrip("0").rstrip(".")
    if k in ("leak_max", "lag_mm", "rms_mm", "part_mm", "secs"):
        return f"{v:.1f}"
    if k in ("leak_share", "unweighted", "control", "over4", "bleed"):
        return f"{100 * v:.2f}%"
    return f"{v:.3f}"


def graded(cases, res, tag, name):
    """Grade one result, cached next to it (the cache dies when the weights, the case or the grader change)."""
    d = os.path.join(cases, name)
    src = os.path.join(d, "case.npz") if tag == "truth" else os.path.join(res, tag, name + ".npz")
    if not os.path.isfile(src):
        return None
    cache = os.path.join(res, tag, name + ".grade.json")
    if os.path.isfile(cache) and os.path.getmtime(cache) > max(os.path.getmtime(src), os.path.getmtime(os.path.join(d, "case.npz")), CODE):
        with open(cache, encoding="utf-8") as f:
            return json.load(f)
    if tag == "truth":
        z, info = wb_grade.load_case(d)
        g = wb_grade.grade(d, z["W"], [k for k in info["bones"]]) if not info.get("bone_map") else None
        if g is None:
            return None
        g.update(secs=0.0, failure="", facts=None)
    else:
        q = np.load(src)
        g = wb_grade.grade(d, q["W"], [str(x) for x in q["names"]])
        g.update(secs=float(q["secs"]), failure=str(q["fail"]), facts=json.loads(str(q["facts"])))
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    with open(cache, "w", encoding="utf-8") as f:
        json.dump(g, f, indent=1)
    return g


def show(rows, head):
    w = [max(len(str(r[i])) for r in [head] + rows) for i in range(len(head))]
    out = ["| " + " | ".join(str(c).ljust(w[i]) for i, c in enumerate(r)) + " |" for r in [head] + rows]
    out.insert(1, "|" + "|".join("-" * (x + 2) for x in w) + "|")
    print("\n".join(out) + "\n")
    return "\n".join(out) + "\n\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cases", required=True)
    ap.add_argument("--res", required=True)
    ap.add_argument("--tags", nargs="+", required=True)
    ap.add_argument("--set", default="dev", choices=["all", "dev", "holdout"])
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--detail", action="store_true", help="one row per case and method")
    ap.add_argument("--groups", action="store_true", help="per joint group: stretch, volume, ring, leak")
    ap.add_argument("--md", default=None)
    a = ap.parse_args()
    G = {}
    for name in sorted(os.listdir(a.cases)):
        p = os.path.join(a.cases, name, "case.json")
        if not os.path.isfile(p) or (a.only and name not in a.only):
            continue
        with open(p, encoding="utf-8") as f:
            st = json.load(f)["set"]
        if a.set not in ("all", st) and not a.only:
            continue
        G[name] = {t: graded(a.cases, a.res, t, name) for t in a.tags}
    md = ""
    line = lambda g: dict(wb_grade.line(g), secs=g["secs"])
    if a.detail or len(a.tags) == 1:
        rows = [[n, t + (" FAILED" if g["failure"] else "")] + [fmt(k, line(g)[k]) for k in COLS] for n, q in G.items() for t, g in q.items() if g]
        md += show(rows, ["case", "method"] + COLS)
    both = [n for n, q in G.items() if all(g and not g["failure"] for t, g in q.items() if t != "truth")]
    rows = []
    for t in a.tags:
        v = [line(G[n][t]) for n in both if G[n][t]]
        fail = [n for n, q in G.items() if q[t] and q[t]["failure"]]
        if v:
            rows.append([t, str(len(v)), str(len(fail))] + [fmt(k, float(np.nanmean([r[k] for r in v])) if any(r[k] == r[k] for r in v) else float("nan")) for k in COLS])
        for n in fail:
            print("FAILED", t, n, G[n][t]["failure"])
    md += show(rows, ["mean", "cases", "failed"] + COLS)
    if a.groups:
        keys = ["rms_mm", "stretch_p99", "stretch_p999", "squash_p1", "vol_loss", "bulge", "ring_area", "leak_mm", "lag_mm"]
        gs = sorted({k for n in both for g in G[n].values() if g for k in g["groups"]})
        rows = []
        for k in gs:
            for t in a.tags:
                v = [G[n][t]["groups"][k] for n in both if G[n][t] and k in G[n][t]["groups"]]
                if v:
                    rows.append([k, t] + [f"{np.mean([r[m] for r in v]):.3f}" if m[-2:] != "mm" else f"{np.mean([r[m] for r in v]):.1f}" for m in keys])
        md += show(rows, ["joint", "method"] + keys)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(md)


if __name__ == "__main__":
    main()
