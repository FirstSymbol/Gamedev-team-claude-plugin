"""Tests + ground-truth validation for ref_intake.py and ref_measure.py (pure numpy; Blender only to dump hidden-mesh truth).

Run: python tests/blender/test_ref_measure.py            (also collected by pytest: test_all)
Truth comes from tests/art_bench/ref_truth.py run headless on out/refs/<case>.blend (cached in $REF_TRUTH_DIR, default $STUDIO_SCRATCH/ref_truth or the OS temp dir).
Skips (exit 0) when the art_bench inputs or Blender are missing. Prints the error table (mm and %) the report quotes.
"""
import json
import math
import os
import shutil
import subprocess
import sys
import time

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts"))
import ref_intake as ri  # noqa: E402
import ref_measure as rm  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testpaths as tp  # noqa: E402

INP = os.path.join(ROOT, "tests", "art_bench", "out", "inputs")
REFS = os.path.join(ROOT, "tests", "art_bench", "out", "refs")
WORK = os.environ.get("REF_TRUTH_DIR") or tp.scratch("ref_truth")
BLENDER = tp.blender_exe()
FAILS = []


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{info}]" if info else ""))
    if not ok:
        FAILS.append(name)


def truth(case):
    p = os.path.join(WORK, f"{case}_truth.json")
    if not os.path.exists(p):
        exe = BLENDER
        if not exe:
            return None
        os.makedirs(WORK, exist_ok=True)
        subprocess.run([exe, "-b", os.path.join(REFS, case + ".blend"), "--factory-startup", "-P", os.path.join(ROOT, "tests", "art_bench", "ref_truth.py"), "--", p, "10"],
                       check=True, capture_output=True, timeout=300)
    return json.load(open(p))


def run_case(case):
    d = json.load(open(os.path.join(INP, case, "dims.json")))
    h = d["size_xyz"][2]
    v = {k: os.path.join(INP, case, f"{k}_silhouette.png") for k in ("front", "side", "top")}
    s = {k: os.path.join(INP, case, f"{k}_shaded.png") for k in ("front", "side", "top")}
    out = os.path.join(WORK, case + "_m")
    t = time.perf_counter()
    pack = ri.build_pack(v, out, known={"height": h * 1000.0}, shaded=s)
    pack["_dir"] = out
    spec = rm.measure(pack)
    rm.write_outputs(spec, pack, out)
    return d, pack, spec, time.perf_counter() - t


def profile_rms(spec, tr, view):
    mine = {r["v_mm"]: r for r in spec["profiles"][view]}
    errs, wmax = [], 0
    for t in tr[view]:
        r = mine.get(t["v_mm"])
        if r is None:
            continue
        w_true = t["hi"] - t["lo"]
        wmax = max(wmax, w_true)
        errs.append(r["size_mm"] - w_true)
    e = np.array(errs)
    return float(np.sqrt((e ** 2).mean())), float(np.abs(e).max()), wmax, len(e)


def near(vals, x, tol):
    return any(abs(v - x) <= tol for v in vals)


def test_all():
    if not os.path.isdir(INP):
        print("SKIP art_bench inputs missing")
        return
    print("case     bbox err mm (W/D/H)       front prof RMS mm (%)  side prof RMS mm (%)   time s")
    for case in ("vase", "crate", "mushroom", "suzanne"):
        tr = truth(case)
        if tr is None:
            print("SKIP no Blender for truth")
            return
        d, pack, spec, dt = run_case(case)
        dm = pack["dims_mm"]
        tb = tr["bbox_mm"]
        eW, eD, eH = dm["width"] - tb[0], dm["depth"] - tb[1], dm["height"] - tb[2]
        pf, pf_max, wmaxf, nf = profile_rms(spec, tr, "front")
        ps, ps_max, wmaxs, ns = profile_rms(spec, tr, "side")
        print(f"{case:9s}{eW:+6.2f} {eD:+6.2f} {eH:+6.2f} ({100 * max(abs(eW) / tb[0], abs(eD) / tb[1], abs(eH) / tb[2]):.2f} %)   "
              f"{pf:5.2f} ({100 * pf / wmaxf:.2f} %) max {pf_max:.1f}     {ps:5.2f} ({100 * ps / wmaxs:.2f} %) max {ps_max:.1f}    {dt:.2f}")
        check(f"{case}: bbox within 1 %", max(abs(eW) / tb[0], abs(eD) / tb[1], abs(eH) / tb[2]) <= 0.01)
        check(f"{case}: front profile RMS <= 2 %", pf / wmaxf <= 0.02, f"{100 * pf / wmaxf:.2f} %")
        check(f"{case}: side profile RMS <= 2 %", ps / wmaxs <= 0.02, f"{100 * ps / wmaxs:.2f} %")
        check(f"{case}: <= 20 s", dt <= 20, f"{dt:.1f}")
        check(f"{case}: spec.md <= 60 lines", len(open(os.path.join(WORK, case + "_m", "spec.md"), encoding="utf-8").read().splitlines()) <= 60)
        check(f"{case}: build_inputs present", bool(spec["build_inputs"]["front_profile_z_width_centre"]))
        if case == "crate":
            crate_checks(spec, pack)
        if case == "suzanne":
            check("suzanne: front mirror IoU > 0.97", spec["symmetry"]["front"]["mirror_iou"] > 0.97, spec["symmetry"]["front"]["mirror_iou"])
        if case == "vase":
            check("vase: symmetric", spec["symmetry"]["front"]["mirror_iou"] > 0.995)
            nl = [x for x in spec["landmarks"]["front"] if x["kind"] == "narrowest"]
            check("vase: neck narrowest ~ z 270 (+-15)", bool(nl) and abs(nl[0]["v_mm"] - 270) <= 15, nl[0]["v_mm"] if nl else None)


def crate_checks(spec, pack):
    b = spec["bands"]["front"]
    check("crate: handle band found on front", len(b) >= 1, len(b))
    if b:
        x = b[0]
        # truth: handle z 162.5..237.5 (bars 15 high at z=0.2+-0.03 => 162.5..237.5), 20 mm out per side (posts at +-300 -> bar tip 320)
        check("crate: handle z range +-4 mm", abs(x["v0_mm"] - 162.5) <= 4 and abs(x["v1_mm"] - 237.5) <= 4, f"{x['v0_mm']}..{x['v1_mm']}")
        check("crate: handle protrusion 20 mm +-2", abs(x["per_side_mm"] - 20) <= 2, x["per_side_mm"])
    hz = [s["pos_mm"] for s in spec["seams"].get("front", {}).get("horizontal", [])]
    for z in (22.5, 127.5, 147.5, 252.5, 272.5):          # plank edges (planks at z 75/200/325, 105 high)
        check(f"crate: plank edge z={z} found (+-4 mm)", near(hz, z, 4.0), hz)
    vx = [abs(s["pos_mm"]) for s in spec["seams"].get("front", {}).get("vertical", [])]
    check("crate: post inner edge x=260 found (+-4)", near(vx, 260, 4.0), vx)
    check("crate: post outer edge x=300 found (+-5, bevel)", near(vx, 300, 5.0), vx)
    ed = spec["primitives"]["front"]["edges"]
    check("crate: straight horizontal edges found", any(abs(e["angle_deg"] - 0) < 2 or abs(e["angle_deg"] - 180) < 2 for e in ed), len(ed))
    ch = [c["size_mm"] for c in spec["primitives"]["side"]["corners"] if c["kind"] in ("chamfer", "fillet")]
    check("crate: bevel 3-4 mm seen at silhouette corners", any(2.0 <= c <= 5.0 for c in ch), ch[:6])


def test_synthetic_hole():
    """A plate with a known hole and rounded corners: circle and fillet recovered."""
    from PIL import Image
    n = 600
    ppm = 2.0            # px per mm
    yy, xx = np.mgrid[0:n, 0:n]
    m = (np.abs(xx - 300) <= 200) & (np.abs(yy - 300) <= 150)
    m &= ~(((xx - 330) ** 2 + (yy - 290) ** 2) <= 40 ** 2)          # hole r = 20 mm
    p = os.path.join(WORK, "syn_plate_front.png")
    os.makedirs(WORK, exist_ok=True)
    Image.fromarray(np.where(m, 0, 255).astype(np.uint8)).save(p)
    out = os.path.join(WORK, "syn_plate")
    pack = ri.build_pack({"front": p}, out, known={"width": 200.0})
    pack["_dir"] = out
    spec = rm.measure(pack, do_seams=False)
    cs = spec["primitives"]["front"]["circles"]
    check("synthetic: hole found", len(cs) == 1, len(cs))
    if cs:
        check("synthetic: hole radius 20 mm +-0.5", abs(cs[0]["radius_mm"] - 20) <= 0.5, cs[0]["radius_mm"])
        check("synthetic: hole centre (15, 80) +-0.5", abs(cs[0]["centre_mm"][0] - 15) <= 0.5 and abs(cs[0]["centre_mm"][1] - 80) <= 0.5, cs[0]["centre_mm"])
    e = spec["primitives"]["front"]["edges"]
    check("synthetic: 4 straight edges", len(e) >= 4, len(e))
    check("synthetic: plate 200 x 150", abs(spec["build_inputs"]["dims_mm"]["width"] - 200) < 1 and abs(spec["build_inputs"]["dims_mm"]["height"] - 150) < 1, spec["build_inputs"]["dims_mm"])


if __name__ == "__main__":
    test_all()
    test_synthetic_hole()
    print("FAILS:", FAILS if FAILS else "none")
    sys.exit(1 if FAILS else 0)
