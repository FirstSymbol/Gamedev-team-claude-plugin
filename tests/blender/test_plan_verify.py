"""plan.py + verify.py + plan_build.py tests. Run: blender -b --factory-startup -P tests/blender/test_plan_verify.py  (exit 0 = pass).
Pure parts always run; the crate integration (build -> verify bad -> verify good) runs when the scratch plan/pack exist."""
import copy
import json
import os
import subprocess
import sys
import tempfile

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SD = os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts")
sys.path.insert(0, SD)
import plan as pl  # noqa: E402
import verify as vf  # noqa: E402

FAILS = []
OUT = os.path.join(tempfile.gettempdir(), "plan_verify_test")
PLAN = os.environ.get("PLAN_VERIFY_PLAN", "")  # optional crate plan.json; absent -> integration part skipped
PACK = os.path.join(os.environ["REF_TRUTH_DIR"], "crate_pack") if os.environ.get("REF_TRUTH_DIR") else ""


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def synth():
    return {"schema": "model_plan/2", "name": "t", "units": "mm", "bbox_mm": [100, 100, 100], "origin": "bottom-centre",
            "tri_budget": 500, "thresholds": {}, "parts": [
                {"id": "body", "role": "body", "what": "primitive", "prim": "box", "size_mm": [100, 100, 80], "count": 1,
                 "centers_mm": [[0, 0, 40]], "source": {"view": "front", "dim": "x", "value_mm": 100}, "method": "box",
                 "why": "test", "checks": [{"kind": "dims", "tol_mm": 2}]}]}


def wheres(r):
    return " | ".join(e["where"] + " " + e["msg"] for e in r["errors"])


def test_plan_check():
    r = pl.check(synth())
    check(not any("bbox" in e["where"] or "units" in e["msg"] for e in r["errors"]), "clean synthetic plan has no bbox/units errors")
    p = synth(); p["units"] = "m"
    check(not pl.check(p)["ok"], "units != mm is blocked")
    p = synth(); p["bbox_mm"] = [0.1, 0.1, 0.1]
    check(not pl.check(p)["ok"], "bbox in metres is blocked")
    p = synth(); p["parts"][0]["centers_mm"] = [[0, 0, 400]]
    r = pl.check(p)
    check(not r["ok"] and "bbox" in wheres(r).lower(), "part outside bbox is caught")
    p = synth(); p["parts"][0].pop("source")
    check(any("source" in e["msg"].lower() for e in pl.check(p)["errors"]), "missing source is reported")
    p = synth(); p["parts"][0].pop("method")
    check(any("method" in e["msg"].lower() for e in pl.check(p)["errors"]), "missing method is reported")
    if os.path.exists(PLAN):
        good = json.load(open(PLAN))
        check(pl.check(good)["ok"], "crate plan checks OK")
        bad = copy.deepcopy(good)
        for q in bad["parts"]:
            if q.get("centers_mm"):
                q["centers_mm"][0][2] += 500
                break
        check(not pl.check(bad)["ok"], "crate plan with a part shifted out of bbox fails")
        check(pl.md(good).count("\n") > 5, "plan.md renders")


def test_pure_verify():
    pm = {"fails": 5, "impact_sum": 100.0, "max_dim_err_mm": 30, "mean_iou": 0.9}
    cm = {"fails": 0, "impact_sum": 0.0, "max_dim_err_mm": 0, "mean_iou": 0.99}
    d = vf.delta_of(pm, cm)
    check(d["max_dim_err_mm"]["trend"] == "better" and d["mean_iou"]["trend"] == "better", "delta marks improvement as better")
    check(vf.delta_of(cm, pm)["max_dim_err_mm"]["trend"] == "worse", "delta marks regression as worse")
    check(vf.progress_of(pm, cm) and not vf.progress_of(cm, pm), "progress_of: fewer fails = progress")
    st = {"round": 1, "stall": 0, "metrics": dict(pm)}
    rnd, stall, _h, _d, prog = vf.next_state(st, dict(pm), {})
    check(rnd == 2 and stall == 1 and not prog, "unchanged metrics -> stall 1")
    st2 = {"round": 2, "stall": 1, "metrics": dict(pm)}
    check(vf.next_state(st2, dict(pm), {})[1] == 2, "second stalled round -> stall 2 (rethink)")
    check(vf.next_state(st2, dict(pm), {}, reset=True)[0] == 1, "--reset restarts at round 1")


def test_section_inner():
    """A synthetic half-section drawing (cup: outer r 40, h 100, wall 5, floor 10, ppmm 4) -> inner_mm depth 90 +-3 mm."""
    import shutil
    py = shutil.which("python") or shutil.which("python3")
    if not py:
        print("SKIP section test (no system python with numpy+PIL: Blender's own python has no PIL)")
        return
    d = os.path.join(tempfile.gettempdir(), "plan_section_test")
    os.makedirs(d, exist_ok=True)
    ppmm, R, H, wall, floor = 4.0, 40.0, 100.0, 5.0, 10.0
    code = f"""
import json, sys
import numpy as np
from PIL import Image
sys.path.insert(0, {SD!r})
import plan as pl
d, ppmm, pad, R, H, wall, floor = {d!r}, {ppmm}, 20, {R}, {H}, {wall}, {floor}
W, Hp = int(2 * R * ppmm) + 2 * pad, int(H * ppmm) + 2 * pad
yy, xx = np.mgrid[0:Hp, 0:W]
x = (xx + 0.5 - W / 2) / ppmm
z = (Hp - pad - (yy + 0.5)) / ppmm
inside = (np.abs(x) <= R) & (z >= 0) & (z <= H)
cavity = (np.abs(x) < R - wall) & (z > floor)
Image.fromarray(((inside & ~cavity) * 255).astype(np.uint8)).save(d + '/section_mask.png')
json.dump({{'ppmm': ppmm}}, open(d + '/ref_pack.json', 'w'))
plan = {{'parts': [{{'id': 'body', 'prim': 'lathe', 'h_mm': H, 'rmax_mm': R, 'profile_mm': [[R, 0], [R, H]]}}]}}
print('@@MI@@' + json.dumps(pl.measure_inner(d, plan)))
"""
    o = subprocess.run([py, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    line = [x for x in o.stdout.splitlines() if x.startswith("@@MI@@")]
    mi = json.loads(line[-1][6:]) if line else {"error": (o.stderr or "no output")[-200:]}
    check("error" not in mi and abs(mi.get("depth_mm", 0) - 90.0) <= 3.0, f"section view gives inner_mm depth 90 +-3 mm ({mi.get('depth_mm', mi.get('error'))})")
    check("error" not in mi and abs(mi.get("wall_mm", 0) - wall) <= 1.0 and abs(mi.get("floor_z_mm", 0) - floor) <= 1.5 and mi["base_underside"]["flat"],
          f"section view gives wall {wall} +-1, floor z {floor} +-1.5, flat base ({mi.get('wall_mm')}, {mi.get('floor_z_mm')})")


def run_blender(args):
    cmd = [bpy.app.binary_path, "-b", "--factory-startup"] + args
    return subprocess.run(cmd, capture_output=True, text=True, timeout=300)


def verify_json(blend, out, plan, reset=False):
    cmd = [bpy.app.binary_path, "-b", blend, "-P", os.path.join(SD, "verify.py"), "--", "--plan", plan, "--pack", PACK, "--out", out] + (["--reset"] if reset else [])
    o = subprocess.run(cmd, capture_output=True, text=True, timeout=300).stdout
    line = [x for x in o.splitlines() if x.startswith("@@JSON@@")]
    return json.loads(line[-1][8:]) if line else {}


def test_integration():
    if not (os.path.exists(PLAN) and os.path.isdir(PACK)):
        print("SKIP integration (no scratch crate plan/pack)")
        return
    os.makedirs(OUT, exist_ok=True)
    bad, good, out = os.path.join(OUT, "bad.blend"), os.path.join(OUT, "good.blend"), os.path.join(OUT, "loop")
    run_blender(["-P", os.path.join(SD, "plan_build.py"), "--", "--plan", PLAN, "--out", good])
    run_blender(["-P", os.path.join(SD, "plan_build.py"), "--", "--plan", PLAN, "--out", bad, "--drop", "handle_bar", "--tweak", "post:z=-30"])
    check(os.path.exists(good) and os.path.exists(bad), "plan_build wrote good and bad candidates")
    r1 = verify_json(bad, out, PLAN, reset=True)
    check(r1.get("status") == "FAIL" and r1.get("round") == 1, f"bad build FAILs at round 1 ({r1.get('status')}, {r1.get('round')})")
    md = open(r1["report"], encoding="utf-8").read() if r1.get("report") else ""
    check(len(md.splitlines()) <= 60, f"report.md <= 60 lines ({len(md.splitlines())})")
    fix = md.split("## Fix list")[-1].lower() if md else ""
    first = [x for x in fix.splitlines() if x.strip().startswith("1.")]
    check(bool(first) and ("handle" in first[0] or "post" in first[0]), "top fix names the dropped handle or the short post")
    check("handle" in fix and "post" in fix, "both injected errors are in the fix list")
    r2 = verify_json(good, out, PLAN)
    check(r2.get("status") == "PASS" and r2.get("round") == 2, f"good build PASSes at round 2 ({r2.get('status')}, {r2.get('round')})")
    md2 = open(r2["report"], encoding="utf-8").read() if r2.get("report") else ""
    check("Delta vs round 1" in md2 and "better" in md2, "round 2 report carries delta vs round 1")
    check((r1.get("timings_s", {}).get("total", 99) < 30) and (r2.get("timings_s", {}).get("total", 99) < 30), "verify total < 30 s")


def main():
    test_plan_check()
    test_pure_verify()
    test_section_inner()
    test_integration()
    print("FAILS:", len(FAILS))
    for f in FAILS:
        print("  -", f)
    sys.exit(1 if FAILS else 0)


main()
