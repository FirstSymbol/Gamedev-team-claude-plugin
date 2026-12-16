"""model_card tests. Run: blender -b --factory-startup -P tests/blender/test_model_card.py  (exit 0 = pass).
Synthetic parts always run; the art_bench hidden refs (crate/vase/mushroom/suzanne) and the CC0 body run when the files exist."""
import json
import math
import os
import sys
import tempfile
import time

import bmesh
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts"))
import model_card as mc  # noqa: E402

FAILS = []
OUT = os.path.join(tempfile.gettempdir(), "model_card_test")
REFS = os.path.join(ROOT, "tests", "art_bench", "out", "refs")
BODY = os.environ.get("STUDIO_HUMAN_TEMPLATE", "")        # optional base-body .blend; absent -> body cases are skipped
HT_DIR = os.environ.get("STUDIO_HUMAN_TEMPLATE_DIR", "")  # optional folder with male/ and references/ base meshes


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def link(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def box_bm(bm, size, c):
    r = bmesh.ops.create_cube(bm, size=1.0)
    for v in r["verts"]:
        v.co.x = v.co.x * size[0] + c[0]
        v.co.y = v.co.y * size[1] + c[1]
        v.co.z = v.co.z * size[2] + c[2]


def prims(card):
    return [p["prim"]["type"] if isinstance(p["prim"], dict) else p["prim"] for p in card["parts"]]


def run(ob_name, sub, **kw):
    t = time.time()
    r = mc.run(objects=[ob_name], out=os.path.join(OUT, sub), **kw)
    return r, time.time() - t


def cleanup():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)


def main():
    os.makedirs(OUT, exist_ok=True)
    # ---- synthetic: 2 boxes (loose shells) with known mm sizes
    bm = bmesh.new()
    box_bm(bm, (0.40, 0.20, 0.10), (0, 0, 0.05))
    box_bm(bm, (0.04, 0.04, 0.30), (0.30, 0, 0.15))
    ob = link("T_Boxes", bm)
    r, dt = run("T_Boxes", "boxes")
    c = r["card"]
    check(len(c["parts"]) == 2, f"two loose boxes -> 2 parts (got {len(c['parts'])})")
    check(all(p == "box" for p in prims(c)), f"both parts box ({prims(c)})")
    big = max(c["parts"], key=lambda p: p["volume_cm3"])
    got = sorted(big["prim"]["size_mm"], reverse=True)
    check(all(abs(a - b) <= 2.0 for a, b in zip(got, [400, 200, 100])), f"box size 400x200x100 mm within 2 mm ({got})")
    check(all(os.path.exists(v) for v in r["paths"].values()), "json + md + sheet written")
    md = open(r["paths"]["md"], encoding="utf-8").read().splitlines()
    check(len(md) <= 60, f"card.md <= 60 lines ({len(md)})")
    check("total" in r["timings_s"], "timings in output")
    # ---- compare to a plan with a deliberately wrong post height + a missing part
    plan = {"schema": "model_plan/1", "name": "T", "parts": [
        {"id": "base", "prim": "box", "size_mm": [400, 200, 100]},
        {"id": "post", "prim": "box", "size_mm": [40, 40, 330]},
        {"id": "knob", "prim": "sphere", "r_mm": 30}]}
    t = time.time()
    cmp = mc.compare(plan, c)
    check(time.time() - t < 5, "compare < 5 s")
    check(len(cmp["fixes"]) <= 10 and len(cmp["fixes"]) >= 1, f"fix list 1..10 ({len(cmp['fixes'])})")
    check(any("30" in f for f in cmp["fixes"]), f"post height diff 30 mm reported ({cmp['fixes'][:3]})")
    check(len(cmp["missing"]) == 1, f"sphere reported missing ({len(cmp['missing'])})")
    same = mc.compare(c, c)
    check(not same["missing"] and not same["extra"], "card vs itself: no missing/extra")
    cleanup()

    # ---- synthetic lathe (vase-like): spin a profile
    bm = bmesh.new()
    prof = [(0.0, 0.0), (0.06, 0.0), (0.08, 0.05), (0.05, 0.15), (0.04, 0.20), (0.06, 0.25), (0.0, 0.25)]
    vs = [bm.verts.new((x, 0, z)) for x, z in prof]
    es = [bm.edges.new((vs[i], vs[i + 1])) for i in range(len(vs) - 1)]
    bmesh.ops.spin(bm, geom=vs + es, angle=2 * math.pi, steps=48, axis=(0, 0, 1), cent=(0, 0, 0))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    link("T_Lathe", bm)
    r, dt = run("T_Lathe", "lathe")
    pr = r["card"]["parts"][0]["prim"]
    t0 = pr["type"] if isinstance(pr, dict) else pr
    check(t0 in ("lathe", "cone", "cylinder"), f"revolved profile is a round primitive ({t0})")
    cleanup()

    # ---- art_bench refs
    def ref(nm):
        p = os.path.join(REFS, nm + ".blend")
        if not os.path.exists(p):
            print("SKIP ref", nm)
            return False
        bpy.ops.wm.open_mainfile(filepath=p)
        return True

    if ref("crate"):
        r, dt = run("Reference", "crate")
        c = r["card"]
        check(dt < 15, f"crate card < 15 s ({dt:.1f})")
        check(sum(1 for p in prims(c) if p == "box") >= 20, f"crate parts are boxes ({len(c['parts'])} parts)")
        dims = [sorted(p["prim"]["size_mm"], reverse=True) for p in c["parts"] if isinstance(p["prim"], dict) and "size_mm" in p["prim"]]
        want = [(520, 105, 20), (320, 105, 20), (400, 40, 40), (560, 360, 360)]
        for w in want:
            hit = any(all(abs(a - b) / b <= 0.02 for a, b in zip(d, w)) for d in dims)
            check(hit, f"crate part {w} recovered within 2 %")
        check("Symmetry: X, Y, Z" in open(r["paths"]["md"], encoding="utf-8").read(), "crate symmetric in X, Y, Z")
    if ref("vase"):
        r, dt = run("Reference", "vase")
        p = r["card"]["parts"][0]
        check(p["prim"]["type"] == "lathe", f"vase is a lathe ({p['prim']['type']})")
        h = p["bbox_mm"]["size"][2]
        check(p["prim"]["rms_mm"] <= 0.01 * h, f"vase lathe RMS {p['prim']['rms_mm']} mm <= 1 % of height {h}")
    if ref("mushroom"):
        r, dt = run("Reference", "mushroom")
        check(len(r["card"]["parts"]) >= 2, f"mushroom has cap + stem ({len(r['card']['parts'])})")
        check("lathe" in prims(r["card"]), f"mushroom cap is a lathe ({prims(r['card'])})")
        sw = [p["prim"] for p in r["card"]["parts"] if isinstance(p["prim"], dict) and p["prim"]["type"] == "sweep"]
        check(len(sw) >= 1, "mushroom stem is a sweep (centreline + radius profile)")
        if sw:
            check(30 <= sw[0]["lean_mm"] <= 50, f"mushroom stem lean ~40 mm (got {sw[0]['lean_mm']}, chord bend {sw[0]['bend_mm']})")
            check(len(sw[0]["centreline_mm"]) >= 4 and len(sw[0]["radius_profile_mm"]) == len(sw[0]["centreline_mm"]), "sweep reports centreline + radius profile")
    if ref("suzanne"):
        r, dt = run("Reference", "suzanne")
        c = r["card"]
        check(dt < 20, f"suzanne card < 20 s ({dt:.1f})")
        check("freeform" in prims(c), "suzanne has freeform parts")
        check("lathe" not in prims(c), "suzanne is not a lathe")
        check(len(c["parts"]) >= 3, f"suzanne split into parts ({len(c['parts'])})")
        check(len(c["parts"]) <= 10, f"suzanne <= 10 parts ({len(c['parts'])})")
        check(any(p_["name"] == "muzzle" for p_ in c["parts"]), "suzanne muzzle found")
        nm = [p["name"] for p in c["parts"]]
        check("ear_L" in nm and "ear_R" in nm, f"suzanne ears found as ear_L / ear_R ({nm})")
        e = {p["name"]: p for p in c["parts"] if p["name"] in ("ear_L", "ear_R")}
        if len(e) == 2:
            check(e["ear_L"]["centroid_mm"][0] > 0 > e["ear_R"]["centroid_mm"][0], "ear_L is +X, ear_R is -X")
        check(dt < 6, f"suzanne card <= 6 s ({dt:.1f})")
    if BODY and os.path.exists(BODY):
        bpy.ops.wm.open_mainfile(filepath=BODY)
        r, dt = run("Body_High", "body")
        check(dt < 60, f"body card < 60 s ({dt:.1f})")
        check(len(r["card"]["parts"]) >= 6, f"body segmented into >= 6 parts ({len(r['card']['parts'])})")
        check(dt <= 30, f"body card <= 30 s ({dt:.1f})")
        c = r["card"]
        byname = {p["name"]: p for p in c["parts"]}
        need = ["head", "neck", "chest", "abdomen", "pelvis"] + [f"{s}_{x}" for s in
                ("upper_arm", "forearm", "hand", "thigh", "shin", "foot") for x in "LR"]
        check(all(n in byname for n in need), f"body has all {len(need)} named segments (missing {[n for n in need if n not in byname]})")
        ln = lambda n: byname[n]["sections"]["length_mm"]
        for s in ("upper_arm", "forearm", "hand", "thigh", "shin", "foot"):
            if f"{s}_L" in byname and f"{s}_R" in byname:
                a, b = ln(f"{s}_L"), ln(f"{s}_R")
                check(abs(a - b) / max(a, b) <= 0.03, f"{s} L/R lengths within 3 % ({a} vs {b})")
        pr = c.get("proportions") or {}
        H = pr.get("height_mm", 1)
        # anthropometric sanity (creature-designer/references/humanoid-characters.md: ~7-8 heads, arm span ~ height, legs ~ half)
        check(6.5 <= pr.get("head_heights", 0) <= 8.5, f"head heights {pr.get('head_heights')} in 6.5..8.5")
        check(0.85 <= pr.get("arm_span_over_height", 0) <= 1.1, f"arm span / H {pr.get('arm_span_over_height')} in 0.85..1.1")
        check(0.38 <= pr.get("leg_len_over_height", 0) <= 0.55, f"leg / H {pr.get('leg_len_over_height')} in 0.38..0.55")
        for k, lo_, hi_ in (("upper_arm_mm", .12, .22), ("forearm_mm", .1, .19), ("thigh_mm", .17, .28), ("shin_mm", .17, .28)):
            check(lo_ <= pr.get(k, 0) / H <= hi_, f"{k} / H {pr.get(k, 0) / H:.3f} in {lo_}..{hi_}")
        check(any(p["prim"]["type"] == "sweep" for p in c["parts"] if isinstance(p["prim"], dict)), "limbs reported as bend-aware sweeps")
    else:
        print("SKIP body (set STUDIO_HUMAN_TEMPLATE)")

    HT = HT_DIR.rstrip("/\\") + "/"
    cases = [("male T-pose", HT + "male/male_high.blend", "Body_High", "male"),
             ("A-pose", HT + "references/rig-study/human-base-meshes/human-base-meshes-bundle-v1.4.1/human_base_meshes_bundle.blend",
              "GEO-body_female_realistic", "apose")]
    for label, path, obn, sub in cases:
        if not HT_DIR or not os.path.exists(path):
            print("SKIP", label)
            continue
        bpy.ops.wm.open_mainfile(filepath=path)
        r, dt = run(obn, sub)
        c = r["card"]
        check(len(c["parts"]) == 18, f"{label}: 18 parts ({len(c['parts'])})")
        check(dt <= 30, f"{label}: card <= 30 s ({dt:.1f})")
        byname = {p["name"]: p for p in c["parts"]}
        worst = 0.0
        for s in ("upper_arm", "forearm", "hand", "thigh", "shin", "foot"):
            if f"{s}_L" in byname and f"{s}_R" in byname:
                a, b = (byname[f"{s}_{x}"]["sections"]["length_mm"] for x in "LR")
                worst = max(worst, abs(a - b) / max(a, b))
        check(worst <= 0.05, f"{label}: max L/R length diff {worst * 100:.1f} % <= 5 %")
        pr = c.get("proportions") or {}
        check(6.5 <= pr.get("head_heights", 0) <= 8.5, f"{label}: head heights {pr.get('head_heights')}")
        check(0.85 <= pr.get("arm_span_over_height", 0) <= 1.1, f"{label}: arm span / H {pr.get('arm_span_over_height')}")
        check(0.38 <= pr.get("leg_len_over_height", 0) <= 0.55, f"{label}: leg / H {pr.get('leg_len_over_height')}")

    print("FAILS:", len(FAILS))
    for f in FAILS:
        print("  -", f)
    sys.exit(1 if FAILS else 0)


main()
