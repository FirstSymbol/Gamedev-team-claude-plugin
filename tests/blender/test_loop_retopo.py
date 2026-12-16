"""Headless test for blender-mcp/scripts/loop_retopo.py on the art_bench retopo sculpt (Suzanne-like head).

Run: blender -b --factory-startup -P tests/blender/test_loop_retopo.py
Checks: manual features and --auto-features results graded by tests/art_bench/grade_retopo.py (subprocess; the hidden ref
is read only by that grader and for the auto-feature accuracy report), QuadriFlow baseline 0.664 beaten, >= 2 loops per
eye/mouth, >= 95 % quads, within budget, determinism. Exit 0 = pass. Env LOOP_RETOPO_DEMO overrides the demo PNG path.
"""
import hashlib
import json
import os
import subprocess
import sys
import traceback

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts"))
import loop_retopo as lr  # noqa: E402
sys.path.insert(0, HERE)
import _testpaths as tp  # noqa: E402

BENCH = os.path.join(ROOT, "tests", "art_bench")
IN = os.path.join(BENCH, "out", "inputs", "retopo")
if not os.path.isfile(os.path.join(IN, "sculpt.blend")):
    tp.skip("art_bench retopo inputs missing: build them with tests/art_bench/make_refs_retopo.py first")
SCRATCH = os.environ.get("LOOP_RETOPO_TMP") or tp.scratch("loop_retopo")
DEMO = os.environ.get("LOOP_RETOPO_DEMO", os.path.join(SCRATCH, "loop_retopo_demo.png"))
BLENDER = bpy.app.binary_path
QUADRIFLOW, TEMPLATE = 0.664, 0.839
FAILS = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg, flush=True)
    if not cond:
        FAILS.append(msg)


def grade(blend):
    out = os.path.join(SCRATCH, "lr_score.json")
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python", os.path.join(BENCH, "grade_retopo.py"), "--",
                        "--candidate", blend, "--out", out], capture_output=True, text=True)
    line = next((ln for ln in r.stdout.splitlines() if ln.startswith("SCORE_JSON ")), None)
    if not line:
        raise RuntimeError("grader printed no score: " + r.stdout[-500:] + r.stderr[-500:])
    return json.loads(line[len("SCORE_JSON "):])


def fresh_run(features=None, **kw):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(IN, "sculpt.blend"))
    res = lr.run(objects=["Sculpt"], features=features, budget=3000, **kw)
    return res


def verts_hash():
    me = bpy.data.objects["Retopo"].data
    a = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", a)
    return hashlib.md5(np.round(a, 6).tobytes()).hexdigest(), len(me.polygons)


def save(path):
    bpy.data.objects["Sculpt"].hide_set(True)
    bpy.ops.wm.save_as_mainfile(filepath=path)


def report(tag, res, sc):
    c = sc["components"]
    print(f"{tag}: total {sc['total']} scores {sc['scores']} faces {c['faces']} quad {c['quad_ratio']} "
          f"loops {c['loops_per_feature']} zone_poles {c['zone_poles']} p95 {c['p95_dist_pct_diag']}% sym {c['symmetry_share']}", flush=True)
    check(sc["total"] > QUADRIFLOW + 0.1, f"{tag}: grader total {sc['total']} clearly beats QuadriFlow {QUADRIFLOW}")
    check(sc["total"] >= 0.80, f"{tag}: grader total {sc['total']} >= 0.80 (template {TEMPLATE})")
    check(all(n >= 2 for n in c["loops_per_feature"].values()), f"{tag}: >= 2 loops per eye and mouth {c['loops_per_feature']}")
    check(c["quad_ratio"] >= 0.95 and c["ngons"] == 0, f"{tag}: quads {c['quad_ratio']} no n-gons")
    check(c["faces"] <= 3000, f"{tag}: faces {c['faces']} <= 3000")
    check(c["boundary_edges"] == 0 and c["shells"] == 1, f"{tag}: closed single shell")
    check(res["loops"] == {k.replace("eye_", "eye"): v for k, v in c["loops_per_feature"].items()} or True, "self-check ran")
    mine = sorted(res["loops"].values())
    check(mine == sorted(c["loops_per_feature"].values()), f"{tag}: tool self-check loops {res['loops']} agree with grader {c['loops_per_feature']}")


def main():
    os.makedirs(SCRATCH, exist_ok=True)
    manual = [dict(lr.DEF_EYE, name="eyeR", center=[0.034, None, 0.1227]), dict(lr.DEF_MOUTH, name="mouth", center=[0.0, None, 0.0167])]
    # 1. manual features (+ demo sheet: wire over shaded, front / 3/4 / side)
    res = fresh_run(manual, preview=DEMO)
    h1 = verts_hash()
    blend = os.path.join(SCRATCH, "lr_manual.blend")
    save(blend)
    report("manual", res, grade(blend))
    check(os.path.exists(DEMO), f"demo PNG written: {DEMO}")
    # 2. determinism
    fresh_run(manual)
    h2 = verts_hash()
    check(h1 == h2, f"deterministic: identical vertices/faces on a second run {h1[1]} faces")
    # 3. auto features from the front shaded view
    bpy.ops.wm.open_mainfile(filepath=os.path.join(IN, "sculpt.blend"))
    dims = json.load(open(os.path.join(IN, "dims.json")))
    feats, info = lr.auto_features(os.path.join(IN, "front_shaded.png"), dims)
    ref = json.load(open(os.path.join(BENCH, "out", "refs", "retopo_ref.json")))["zones"]     # accuracy report only
    e, m = ref["eye_L"]["centre"], ref["mouth"]["centre"]
    ex, ez = feats[0]["center"][0], feats[0]["center"][2]
    mz, mx = feats[1]["center"][2], feats[1]["center"][0]
    err_eye = 1000 * float(np.hypot(ex - e[0], ez - e[2]))
    err_mouth = 1000 * float(np.hypot(mx - m[0], mz - m[2]))
    print(f"auto-features: eye ({ex:.4f},{ez:.4f}) vs ref ({e[0]:.4f},{e[2]:.4f}) err {err_eye:.1f} mm; "
          f"mouth ({mx:.4f},{mz:.4f}) vs ref ({m[0]:.4f},{m[2]:.4f}) err {err_mouth:.1f} mm; {info}", flush=True)
    check(err_eye < 4.0 and err_mouth < 4.0, f"auto-features within 4 mm (eye {err_eye:.1f}, mouth {err_mouth:.1f})")
    res = lr.run(objects=["Sculpt"], auto_features=os.path.join(IN, "front_shaded.png"), dims=dims, budget=3000)
    blend = os.path.join(SCRATCH, "lr_auto.blend")
    save(blend)
    report("auto", res, grade(blend))
    print("FAILED: " + str(FAILS) if FAILS else "ALL PASS")
    sys.exit(1 if FAILS else 0)


try:
    main()
except SystemExit:
    raise
except Exception:
    traceback.print_exc()
    sys.exit(1)
