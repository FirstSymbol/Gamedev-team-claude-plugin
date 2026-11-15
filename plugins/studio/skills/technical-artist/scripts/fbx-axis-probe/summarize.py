"""Summarize probe_result.json from ProbeTool.Measure: facing, handedness, size, node rotations/scales.

Usage: python -I summarize.py <UnityProject>/probe_result.json
Expected for a correct preset: face=+Z, left=-X, size [0.7, 1.8, 0.5], every node scale 1, rootMove +Z.
"""
import json
import sys

r = json.load(open(sys.argv[1], encoding="utf-8"))
print("Unity", r["unity"])
for name, f in r["files"].items():
    nodes = {n["n"]: n for n in f["nodes"]}
    nose = nodes.get("MRK_Nose") or nodes.get("Nose")
    left = nodes.get("MRK_Left") or nodes.get("LeftHand")
    size = [round(b - a, 3) for a, b in zip(f["bmin"], f["bmax"])]
    nz, lx = nose["wpos"][2], left["wpos"][0]
    face = "+Z" if nz > 0.05 else "-Z" if nz < -0.05 else "?"
    side = "-X" if lx < -0.05 else "+X" if lx > 0.05 else "?"
    # facing +Z with left at -X (or -Z with left at +X) is a rotation; the other pairs are a mirror
    mirror = (face, side) in (("+Z", "+X"), ("-Z", "-X"))
    scales = sorted({max(abs(s) for s in n["lscale"]) for n in f["nodes"] if n["depth"] > 0})
    ok = face == "+Z" and not mirror and scales == [1] and abs(size[1] - 1.8) < 0.01
    line = (f"{'PASS' if ok else 'FAIL'} {name:22} bake={str(f['bakeAxis']):5} face={face} left={side}"
            f"{' MIRRORED' if mirror else ''} size={size} nodeScales={scales}")
    if "rootEnd" in f:
        d = [round(b - a, 3) for a, b in zip(f["rootStart"], f["rootEnd"])]
        line += f" rootMove={d}"
    print(line)
    for n in f["nodes"]:
        if 0 < n["depth"] <= 2:
            print(f"    d{n['depth']} {n['n']:12} lrot={n['lrot']} lscale={n['lscale']}")
