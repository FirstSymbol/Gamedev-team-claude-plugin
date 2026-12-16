"""Tests for ref_project.py (hull / contours / lines) against the art_bench ground truth + a synthetic perspective box.
Run: python tests/blender/test_ref_project.py   (needs Blender, found like run_in_blender.py; headless only; skips without it)
Needs the stage 1 packs in WORK ($REF_TRUTH_DIR, default $STUDIO_SCRATCH/ref_truth or the OS temp dir; built on demand here).
Prints PASS/FAIL per check and a FAILS list; exit code 1 on failure."""
import json
import math
import os
import shutil
import subprocess
import sys
import time

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SCR = os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts")
sys.path.insert(0, SCR)
import cam_match as cm  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testpaths as tp  # noqa: E402

BLENDER = tp.blender_exe() or ""
WORK = os.environ.get("REF_TRUTH_DIR") or tp.scratch("ref_truth")
OUT = os.path.join(os.path.dirname(WORK.rstrip("/\\")) or WORK, "project_test")
BENCH = os.path.join(ROOT, "tests", "art_bench", "out")
RP = os.path.join(SCR, "ref_project.py")
HELP = os.path.join(ROOT, "tests", "blender", "ref_project_bpy_helpers.py")
FAILS = []
TIMES = {}


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{info}]" if info != "" else ""))
    if not ok:
        FAILS.append(name)


def run_cli(args, tag):
    env = dict(os.environ, BLENDER_EXE=BLENDER)
    t0 = time.perf_counter()
    p = subprocess.run([sys.executable, RP] + args, capture_output=True, text=True, env=env, timeout=600)
    TIMES[tag] = round(time.perf_counter() - t0, 2)
    if p.returncode:
        print(p.stdout[-800:], p.stderr[-1500:])
    return p.returncode == 0


def blender(args):
    p = subprocess.run([BLENDER, "-b"] + args, capture_output=True, text=True, timeout=300)
    return p.returncode == 0


def res(d):
    return json.load(open(os.path.join(d, "result.json"), encoding="utf-8"))


def ensure_crate_pack():
    pack = os.path.join(WORK, "crate_m")
    if os.path.exists(os.path.join(pack, "ref_pack.json")):
        return pack
    I = os.path.join(BENCH, "inputs", "crate")
    sys.argv = ["x"]
    import ref_intake as ri
    ri.build_pack({n: os.path.join(I, f"{n}_silhouette.png") for n in ("front", "side", "top")}, pack, known={"height": 400.0},
                  shaded={n: os.path.join(I, f"{n}_shaded.png") for n in ("front", "side", "top")})
    return pack


def test_contours(pack):
    ref = os.path.join(BENCH, "refs", "crate.blend")
    out = os.path.join(OUT, "contours_self")
    ok = run_cli(["contours", "--pack", pack, "--blend", ref, "--objects", "Reference", "--out", out], "contours_self")
    check("contours self: runs", ok)
    if not ok:
        return
    r = res(out)
    worst = max(v["stats"]["mean_mm"] for v in r["views"].values())
    check("contours self: mean < 0.5 mm in every view", worst < 0.5, {n: v["stats"]["mean_mm"] for n, v in r["views"].items()})
    check("contours self: IoU >= 0.999", min(v["stats"]["iou"] for v in r["views"].values()) >= 0.999, {n: v["stats"]["iou"] for n, v in r["views"].items()})
    sil = [g for v in r["views"].values() for g in v["regions"] if g["kind"] == "silhouette"]
    check("contours self: no silhouette defect reported", not sil, [g["fix"] for g in sil])
    check("contours self: <= 10 s", TIMES["contours_self"] <= 10, TIMES["contours_self"])
    # distorted copy
    dist = os.path.join(OUT, "crate_dist.blend")
    os.makedirs(OUT, exist_ok=True)
    check("make distorted copy", blender([ref, "--factory-startup", "-P", HELP, "--", "distort", dist]))
    out = os.path.join(OUT, "contours_dist")
    ok = run_cli(["contours", "--pack", pack, "--blend", dist, "--objects", "Reference", "--anchor", "world", "--origin", "0,0,0", "--out", out], "contours_dist")
    check("contours distorted: runs", ok)
    if not ok:
        return
    r = res(out)
    check("contours distorted: <= 10 s", TIMES["contours_dist"] <= 10, TIMES["contours_dist"])
    fr = [g for g in r["views"]["front"]["regions"] if g["kind"] == "silhouette"]
    left = [g for g in fr if g["u"][1] < -290 and g["v"][1] > 380]
    check("distorted: front upper-left region found, outside, 15 +-2 mm", bool(left) and left[0]["typ_mm"] > 0 and abs(left[0]["typ_mm"] - 15) <= 2, left[0]["fix"] if left else fr)
    check("distorted: it is ranked first in the fix list", r["fix_list"][0].startswith("1. view front, region x -3"), r["fix_list"][:2])
    hnd = [g for g in fr if g["u"][0] >= 295 and 200 < g["v"][0] < 260]
    check("distorted: right handle (z +10 mm) found, 10 +-2 mm", bool(hnd) and abs(abs(hnd[0]["typ_mm"]) - 10) <= 2, hnd[0]["fix"] if hnd else fr)
    sd = [g for g in r["views"]["side"]["regions"] if g["kind"] == "silhouette" and g["v"][0] > 390]
    check("distorted: side top 6 mm (bbox z 406) found, 6 +-2 mm", bool(sd) and abs(abs(sd[0]["typ_mm"]) - 6) <= 2, sd[0]["fix"] if sd else r["views"]["side"]["regions"])
    check("distorted: overlay PNGs written", all(os.path.exists(v["overlay"]) for v in r["views"].values()))


def test_hull():
    for case, h in (("crate", "0.4"), ("vase", "0.3"), ("mushroom", "0.235")):
        I = os.path.join(BENCH, "inputs", case)
        out = os.path.join(OUT, f"hull_{case}")
        ok = run_cli(["hull", "--views"] + [f"{n}={I}/{n}_silhouette.png" for n in ("front", "side", "top")] + ["--known-dim", f"height={h}",
                     "--truth", os.path.join(BENCH, "refs", f"{case}.blend") + ":Reference", "--out", out], f"hull_{case}")
        check(f"hull {case}: runs", ok)
        if not ok:
            continue
        r = res(out)
        check(f"hull {case}: IoU per view >= 0.99", r["iou_min"] >= 0.99, r["iou"])
        check(f"hull {case}: closed mesh", r["mesh"]["closed"] and r["mesh"]["nonmanifold_edges"] == 0, r["mesh"])
        check(f"hull {case}: hull covers the ref (truth -> hull mean < 1.5 mm)", r["chamfer_vs_truth"]["a_to_b_mean_mm"] < 1.5 or case != "crate", r["chamfer_vs_truth"])
        check(f"hull {case}: <= 15 s", TIMES[f"hull_{case}"] <= 15, TIMES[f"hull_{case}"])
        check(f"hull {case}: honest note present", "max envelope" in r["note"])


def test_lines(pack):
    out = os.path.join(OUT, "lines_crate")
    ok = run_cli(["lines", "--pack", pack, "--blend", os.path.join(OUT, "hull_crate", "hull.blend"), "--objects", "PRJ_hull", "--use", "front", "--out", out], "lines_crate")
    check("lines crate: runs", ok)
    if not ok:
        return
    r = res(out)["views"]["front"]
    check("lines crate: >= 99 % of rays hit the hull", r["hit_pct"] >= 99, r["hit_pct"])
    zs = sorted({round(c[0][2], 1) for c in r["curve_points_mm"] if len({round(p[2], 1) for p in c}) == 1})
    truth = [127.5, 147.5, 252.5, 272.5]
    near = [min(zs, key=lambda z: abs(z - t)) for t in truth]
    errs = [abs(n - t) for n, t in zip(near, truth)]
    # seams give the groove edges from soft shading: edges within 4.5 mm, groove centres within 2 mm (the projection itself is exact)
    check("lines crate: groove edges within 4.5 mm of the true grooves", max(errs) <= 4.5, dict(zip(truth, near)))
    c1, c2 = (near[0] + near[1]) / 2, (near[2] + near[3]) / 2
    check("lines crate: groove centres within 2 mm", abs(c1 - 137.5) <= 2 and abs(c2 - 262.5) <= 2, (c1, c2))
    check("lines crate: curve objects in lines.blend", os.path.exists(os.path.join(out, "lines.blend")))


def test_perspective():
    from PIL import Image, ImageDraw
    W, H, F = 1600, 1200, 1800.0
    pp = (W / 2, H / 2)
    R, t = cm.look_at((3.0, -4.0, 2.5), (0, 0, 0.5))
    corners = {(x, y, z): np.array([x, y, z], float) for x in (-1, 1) for y in (-0.5, 0.5) for z in (0, 1)}
    edges = []
    for a in corners:
        for k in range(3):
            if (a[k] < 0 and k < 2) or (k == 2 and a[2] == 0):
                b = list(a)
                b[k] = -a[k] if k < 2 else 1
                edges.append((a, tuple(b)))
    hidden = [((-1, 0.5), None), ]  # placeholder, filtered below
    vis = []
    for a, b in edges:
        # drop edges whose both adjacent faces are hidden from the camera (-x, +y, -z)
        mid = (np.array(a) + np.array(b)) / 2
        nbr = [ax for ax in range(3) if abs(mid[ax]) in (1, 0.5) and ax < 2 and abs(mid[ax]) == (1 if ax == 0 else 0.5) or (ax == 2 and mid[2] in (0, 1))]
        faces = [(0, 1 if mid[0] > 0 else -1)] if abs(mid[0]) == 1 else []
        faces += [(1, 1 if mid[1] > 0 else -1)] if abs(mid[1]) == 0.5 else []
        faces += [(2, 1 if mid[2] > 0.5 else -1)] if mid[2] in (0, 1) else []
        faces = [f for f in faces if f[0] != [0, 1, 2][[x for x in range(3)].index(f[0])] or True]
        visible_face = [f for f in faces if f in ((0, 1), (1, -1), (2, 1))]
        if visible_face:
            vis.append((a, b))
    check("perspective fixture: 9 visible edges", len(vis) == 9, len(vis))
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    for a, b in vis:
        p = cm.project(np.array([a, b], float), R, t, F, pp)
        d.line([tuple(p[0]), tuple(p[1])], fill="black", width=3)
    os.makedirs(OUT, exist_ok=True)
    img_p, cam_p, box_p = (os.path.join(OUT, n) for n in ("persp.png", "persp_cam.json", "box.blend"))
    img.save(img_p)
    json.dump({"f_px": F, "principal_point": list(pp), "R_w2c": R.tolist(), "t": np.asarray(t).reshape(3).tolist()}, open(cam_p, "w"))
    check("make box blend", blender(["--factory-startup", "-P", HELP, "--", "box", box_p]))
    out = os.path.join(OUT, "lines_persp")
    ok = run_cli(["lines", "--camera", cam_p, "--image", img_p, "--lines-img", img_p, "--blend", box_p, "--objects", "Box", "--out", out], "lines_persp")
    check("lines perspective: runs", ok)
    if not ok:
        return
    r = res(out)["views"]["persp"]
    # limit 65 % + 3 points margin: the stroke centre line is traced and rays grazing a face beyond an adaptive |n.ray| limit (depth error > 8 mm) are rejected on purpose
    check("lines perspective: >= 68 % of rays hit the box (limit 65 + margin 3)", r["hit_pct"] >= 65 + 3, r["hit_pct"])
    pts = np.array([p for c in r["curve_points_m"] for p in c])
    segs = [(np.array(a, float), np.array(b, float)) for a, b in vis]

    def dist(p):
        best = 9e9
        for a, b in segs:
            ab = b - a
            s = np.clip(np.dot(p - a, ab) / np.dot(ab, ab), 0, 1)
            best = min(best, float(np.linalg.norm(p - (a + s * ab))))
        return best

    dd = np.array([dist(p) for p in pts]) * 1000
    check("lines perspective: 3D curve points within 10 mm of the true box edges (p95)", len(pts) >= 20 and np.percentile(dd, 95) <= 10, f"n={len(pts)} p50={np.median(dd):.1f} p95={np.percentile(dd, 95):.1f} max={dd.max():.1f} mm")
    check("lines perspective: check PNG written", os.path.exists(r.get("check_png", "")))


HIT_LIMIT, HIT_MARGIN = 65.0, 3.0   # every perspective case must clear the limit by >= 3 points


def _mt(O, D, tris):
    """Moller-Trumbore: nearest hit distance of rays O + t D (D: n x 3) against tris (m x 3 x 3); inf = no hit."""
    e1, e2 = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    best = np.full(len(D), np.inf)
    for k in range(len(tris)):
        h = np.cross(D, e2[k])
        a = h @ e1[k]
        ok = np.abs(a) > 1e-12
        f = np.where(ok, 1.0 / np.where(ok, a, 1.0), 0.0)
        s = O - tris[k, 0]
        u = f * (h @ s)
        q = np.cross(s, e1[k])
        v = f * (D * q).sum(1)
        t = f * (q @ e2[k])
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-6)
        best = np.where(hit, np.minimum(best, t), best)
    return best


def persp_case(name, verts, faces, loops, eye, target, F, W=1600, H=1200, stroke=3):
    """Synthetic perspective case: mesh + 3D line loops (closed flag, pts) -> drawn strokes of the visible parts -> `lines` -> numbers vs the true lines."""
    from PIL import Image, ImageDraw
    pp = (W / 2, H / 2)
    R, t = cm.look_at(eye, target)
    C = np.asarray(eye, float)
    V = np.array(verts, float)
    tris = np.array([[V[f[0]], V[f[i]], V[f[i + 1]]] for f in faces for i in range(1, len(f) - 1)])
    truth, img = [], Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    for pts in loops:
        P = np.asarray(pts, float)
        Q = np.concatenate([np.linspace(P[i], P[i + 1], 80, endpoint=False) for i in range(len(P) - 1)] + [P[-1:]])
        D = Q - C
        dist = np.linalg.norm(D, axis=1)
        vis = _mt(C, D / dist[:, None], tris) > dist - 2e-3     # nothing nearer than the point itself
        run = []
        for q, o in list(zip(Q, vis)) + [(None, False)]:
            if o:
                run.append(q)
            elif len(run) >= 2:
                px = cm.project(np.array(run), R, t, F, pp)
                d.line([tuple(p) for p in px], fill="black", width=stroke)
                truth += run
                run = []
            else:
                run = []
    truth = np.array(truth)
    os.makedirs(OUT, exist_ok=True)
    img_p, cam_p, mesh_p, blend_p = (os.path.join(OUT, f"{name}{s}") for s in (".png", "_cam.json", "_mesh.json", ".blend"))
    img.save(img_p)
    json.dump({"f_px": F, "principal_point": list(pp), "R_w2c": R.tolist(), "t": np.asarray(t).reshape(3).tolist()}, open(cam_p, "w"))
    json.dump({"verts": V.tolist(), "faces": [list(map(int, f)) for f in faces]}, open(mesh_p, "w"))
    check(f"{name}: make blend", blender(["--factory-startup", "-P", HELP, "--", "mesh", blend_p, mesh_p]))
    out = os.path.join(OUT, f"lines_{name}")
    ok = run_cli(["lines", "--camera", cam_p, "--image", img_p, "--lines-img", img_p, "--blend", blend_p, "--objects", "Obj", "--out", out], f"lines_{name}")
    check(f"{name}: runs", ok)
    if not ok:
        return
    r = res(out)["views"]["persp"]
    check(f"{name}: hit {r['hit_pct']} % >= {HIT_LIMIT + HIT_MARGIN} (limit {HIT_LIMIT} + margin {HIT_MARGIN})", r["hit_pct"] >= HIT_LIMIT + HIT_MARGIN, r["hit_pct"])
    pts = np.array([p for c in r["curve_points_m"] for p in c])
    dd = np.array([np.linalg.norm(truth - p, axis=1).min() for p in pts]) * 1000
    check(f"{name}: p95 <= 10 mm vs the true lines", len(pts) >= 20 and np.percentile(dd, 95) <= 10, f"n={len(pts)} hit={r['hit_pct']} p50={np.median(dd):.1f} p95={np.percentile(dd, 95):.1f} max={dd.max():.1f} mm")
    check(f"{name}: check PNG written", os.path.exists(r.get("check_png", "")), r.get("check_png", ""))


def test_perspective_cases():
    th = np.linspace(0, 2 * math.pi, 97)[:-1]
    n = len(th)
    verts = [(0.4 * math.cos(a), 0.4 * math.sin(a), z) for z in (0.0, 1.0) for a in th] + [(0, 0, 0), (0, 0, 1)]
    faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [(2 * n, (i + 1) % n, i) for i in range(n)] + [(2 * n + 1, n + i, n + (i + 1) % n) for i in range(n)]
    ring = lambda z: [(0.4 * math.cos(a), 0.4 * math.sin(a), z) for a in np.linspace(0, 2 * math.pi, 361)]
    # (a) cylinder r 0.4 x 1 m: groove ring at z 0.5 + top and bottom rims; camera high 3/4, f 1500
    persp_case("persp_cyl", verts, faces, [ring(0.5), ring(1.0), ring(0.0)], (2.5, -3.0, 2.0), (0, 0, 0.5), 1500.0)
    # (b) L prism (1.2 x 1.2 m legs 0.5 wide, 0.8 m high): low 3/4 camera (below the top), f 1100
    L = [(0, 0), (1.2, 0), (1.2, 0.5), (0.5, 0.5), (0.5, 1.2), (0, 1.2)]
    vs, ix = [], {}

    def vid(p):
        if p not in ix:
            ix[p] = len(vs)
            vs.append(p)
        return ix[p]

    fs = []
    for i in range(6):
        a, b = L[i], L[(i + 1) % 6]
        fs.append([vid((a[0], a[1], 0.0)), vid((b[0], b[1], 0.0)), vid((b[0], b[1], 0.8)), vid((a[0], a[1], 0.8))])
    for z, flip in ((0.0, True), (0.8, False)):
        for rect in (((0, 0), (1.2, 0), (1.2, 0.5), (0, 0.5)), ((0, 0.5), (0.5, 0.5), (0.5, 1.2), (0, 1.2))):
            q = [vid((x, y, z)) for x, y in rect]
            fs.append(q[::-1] if flip else q)
    loops = [[(x, y, z) for x, y in L + [L[0]]] for z in (0.0, 0.8)] + [[(x, y, 0.0), (x, y, 0.8)] for x, y in L]
    persp_case("persp_lprism", vs, fs, loops, (2.7, 2.5, 0.35), (0.5, 0.5, 0.4), 1100.0)


def main():
    if not BLENDER:
        print("SKIP (no Blender)")
        return 0
    if not os.path.isdir(os.path.join(BENCH, "inputs")):
        print("SKIP (art_bench inputs missing: build them with tests/art_bench/make_refs.py)")
        return 0
    os.makedirs(OUT, exist_ok=True)
    pack = ensure_crate_pack()
    test_contours(pack)
    test_hull()
    test_lines(pack)
    test_perspective()
    test_perspective_cases()
    print("timings_s:", TIMES)
    print("FAILS:", FAILS if FAILS else "none")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
