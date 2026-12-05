#!/usr/bin/env python3
"""Sanity test of the rig grader (system Python, drives Blender headless). Usage:
    python selftest_rig.py [--blender PATH] [--keep]
Builds four variants with reference_rig.py and grades each with grade_rig.py:
  (a) none        bare mesh, no armature                      -> total 0
  (b) good        Rigify human fitted + auto weights          -> high (>= 0.85)
  (c) noux        b with widgets removed, colours DEFAULT, DEF/MCH/ORG collections visible
                                                              -> ux collapses, total drops clearly
  (d) badweights  b with every vertex 1.0 on one bone         -> deform collapses (gate), skin still fine
Exit 1 unless the ordering a < d < b and a < c < b holds with the margins below. Prints the numbers."""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def blender_exe(cli):
    cand = cli or os.environ.get("BLENDER_EXE") or shutil.which("blender")
    if not cand:
        sys.exit("Blender not found: pass --blender or set BLENDER_EXE")
    return cand


def run(blender, script, args, timeout=900):
    return subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(HERE / script), "--", *args],
                          capture_output=True, text=True, timeout=timeout, cwd=HERE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blender")
    ap.add_argument("--keep", action="store_true", help="keep out/selftest/")
    a = ap.parse_args()
    b = blender_exe(a.blender)
    inp = HERE / "out" / "inputs" / "rigify_human" / "human.blend"
    inp_c = HERE / "out" / "inputs" / "realistic_human" / "human.blend"
    for path, case in ((inp, "rigify_human"), (inp_c, "realistic_human")):
        if not path.exists():
            r = run(b, "make_input.py", ["--case", case])
            if r.returncode != 0:
                sys.exit("make_input failed:\n" + (r.stdout + r.stderr)[-2000:])
    root = HERE / "out" / "selftest"
    shutil.rmtree(root, ignore_errors=True)
    res = {}
    for key, mode in (("a", "none"), ("b", "good"), ("c", "noux"), ("d", "badweights")):
        d = root / key
        r = run(b, "reference_rig.py", ["--mode", mode, "--input", str(inp), "--out", str(d)])
        if r.returncode != 0:
            sys.exit(f"reference_rig {mode} failed:\n" + (r.stdout + r.stderr)[-2000:])
        sc = d / "score.json"
        gargs = ["--blend", str(d / "rig.blend"), "--out", str(sc)]
        if (d / "game_skeleton.fbx").exists():
            gargs += ["--fbx", str(d / "game_skeleton.fbx")]
        r = run(b, "grade_rig.py", gargs)
        if not sc.exists():
            sys.exit(f"grade_rig {mode} crashed:\n" + (r.stdout + r.stderr)[-2000:])
        res[key] = json.loads(sc.read_text(encoding="utf-8"))
    print(f"{'variant':12s} {'total':>6s}  " + " ".join(f"{k:>9s}" for k in res['b']['scores']))
    for key, label in (("a", "a none"), ("b", "b good"), ("c", "c noux"), ("d", "d badweights")):
        s = res[key]["scores"]
        print(f"{label:12s} {res[key]['total']:6.3f}  " + " ".join(f"{s.get(k, 0):9.3f}" for k in res['b']['scores']))
    t = {k: v["total"] for k, v in res.items()}
    s = {k: v["scores"] for k, v in res.items()}
    # ---- case C (realistic_human): reference + degraded variants, graded by grade_rig_c.py
    resc = {}
    for key, mode in (("c1", "c_good"), ("c2", "c_nocorr"), ("c3", "c_eyeskin"), ("c4", "c_basic"), ("c5", "c_badfist")):
        d = root / key
        r = run(b, "reference_rig.py", ["--mode", mode, "--input", str(inp_c), "--out", str(d)])
        if r.returncode != 0:
            sys.exit(f"reference_rig {mode} failed:\n" + (r.stdout + r.stderr)[-2000:])
        sc = d / "score.json"
        r = run(b, "grade_rig_c.py", ["--blend", str(d / "rig.blend"), "--fbx", str(d / "game_skeleton.fbx"), "--out", str(sc)])
        if not sc.exists():
            sys.exit(f"grade_rig_c {mode} crashed:\n" + (r.stdout + r.stderr)[-2000:])
        resc[key] = json.loads(sc.read_text(encoding="utf-8"))
    cols = list(resc["c1"]["scores"])
    print(f"\n{'case C':12s} {'total':>6s}  " + " ".join(f"{k[:9]:>9s}" for k in cols))
    for key, label in (("c1", "c1 good"), ("c2", "c2 no corr."), ("c3", "c3 eye skin"), ("c4", "c4 basic"), ("c5", "c5 bad fist")):
        sr = resc[key]["scores"]
        print(f"{label:12s} {resc[key]['total']:6.3f}  " + " ".join(f"{sr.get(k, 0):9.3f}" for k in cols))
    tc = {k: v["total"] for k, v in resc.items()}
    sc_ = {k: v["scores"] for k, v in resc.items()}
    rows = {r["limb"]: r for r in res["b"]["components"]["deform"]["snap_rows"]}
    snap_ok = res["b"]["components"]["deform"]["snap_err_m"] is not None and res["b"]["components"]["deform"]["snap_err_m"] <= 0.001 and \
        all(r.get("method") == "rigify_operators" for r in rows.values())
    # input assertions: the stripped inputs are bare meshes (no vertex groups / armature modifiers / parents / shape keys)
    chk = []
    for path, case in ((inp, "rigify_human"), (inp_c, "realistic_human")):
        r = run(b, "check_input.py", ["--blend", str(path), "--case", case])
        chk.append((f"input {case} is a bare mesh", r.returncode == 0 and "INPUTCHECK" in r.stdout))
    checks = chk + [
        ("b: snap uses Rigify operators and error <= 1 mm", snap_ok),
        ("c1: case C reference total >= 0.85", tc["c1"] >= 0.85),
        # MPFB input (2026-12-03): reference fist 0.929 (believable thumb), so the bar is back to 0.85
        ("c1: fist >= 0.85, eyes/jaw/correctives >= 0.7", sc_["c1"]["fist"] >= 0.85 and all(sc_["c1"][k] >= 0.7 for k in ("eyes", "jaw", "correctives"))),
        ("c5: cross-finger weight bleed -> fist drops >= 0.15 and < 0.8, total drops", sc_["c5"]["fist"] <= sc_["c1"]["fist"] - 0.15 and sc_["c5"]["fist"] < 0.8 and tc["c5"] < tc["c1"]),
        ("c5: other groups untouched (eyes/jaw/correctives within 0.05)", all(abs(sc_["c5"][k] - sc_["c1"][k]) < 0.05 for k in ("eyes", "jaw", "correctives"))),
        ("c2: no correctives -> correctives score <= 0.1 and total drops >= 0.07", sc_["c2"]["correctives"] <= 0.1 and tc["c2"] <= tc["c1"] - 0.07),
        ("c3: eyes skinned not parented -> eyes drop >= 0.25 and total drops >= 0.03", sc_["c3"]["eyes"] <= sc_["c1"]["eyes"] - 0.25 and tc["c3"] <= tc["c1"] - 0.03),
        ("c4: basic_human metarig -> total drops >= 0.25", tc["c4"] <= tc["c1"] - 0.25),
        ("c4: fist, eyes, jaw, correctives collapse (<= 0.3)", all(sc_["c4"][k] <= 0.3 for k in ("fist", "eyes", "jaw", "correctives"))),
        ("order c4 < c3 < c1 and c2 < c1", tc["c4"] < tc["c3"] < tc["c1"] and tc["c2"] < tc["c1"]),
        ("a: no rig scores 0", t["a"] == 0.0),
        ("b: good rig total >= 0.85", t["b"] >= 0.85),
        ("c: ux drops by >= 0.5", s["c"]["ux"] <= s["b"]["ux"] - 0.5),
        ("c: total drops by >= 0.10", t["c"] <= t["b"] - 0.10),
        ("c: deform/skin untouched (within 0.05)", abs(s["c"]["deform"] - s["b"]["deform"]) < 0.05 and abs(s["c"]["skin"] - s["b"]["skin"]) < 0.05),
        ("d: deform drops by >= 0.4", s["d"]["deform"] <= s["b"]["deform"] - 0.4),
        ("d: total drops by >= 0.10", t["d"] <= t["b"] - 0.10),
        ("order a < c < b and a < d < b", t["a"] < t["c"] < t["b"] and t["a"] < t["d"] < t["b"]),
    ]
    bad = False
    for name, ok in checks:
        print(("OK   " if ok else "FAIL ") + name)
        bad |= not ok
    print("RIG SELFTEST " + ("FAILED" if bad else "PASSED"))
    if not a.keep:
        shutil.rmtree(root, ignore_errors=True)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
