"""Test for silhouette_fit.py. Run: blender -b --factory-startup -P tests/blender/test_silhouette_fit.py (exit 0 = pass).
Needs tests/art_bench/out/{inputs,refs}/suzanne (the hidden reference .blend is used ONLY here, to measure; the tool never reads it)."""
import json
import os
import sys
import tempfile
import time
import traceback

import bpy
import numpy as np
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts"))
import ref_compare as rc  # noqa: E402
import silhouette_fit as sf  # noqa: E402
sys.path.insert(0, HERE)
import _testpaths as tp  # noqa: E402

INP = os.path.join(ROOT, "tests", "art_bench", "out", "inputs", "suzanne")
REF = os.path.join(ROOT, "tests", "art_bench", "out", "refs", "suzanne.blend")
if not (os.path.isdir(INP) and os.path.isfile(REF)):
    tp.skip("art_bench inputs missing: build them with tests/art_bench/make_refs.py first")
DEMO = os.environ.get("SILFIT_DEMO") or os.path.join(tp.scratch("silhouette_fit"), "silfit_demo.png")
TMP = tempfile.mkdtemp(prefix="silfit_")
FAILS = []
AXES = "front=-Y,side=+X,top=+Z"
SS = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))  # noqa: E731


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def verts(ob):
    n = len(ob.data.vertices)
    co = np.empty(n * 3)
    ob.data.vertices.foreach_get("co", co)
    return co.reshape(n, 3)


def set_verts(ob, co):
    ob.data.vertices.foreach_set("co", np.ascontiguousarray(co, dtype=np.float64).ravel())
    ob.data.update()
    bpy.context.view_layer.update()


def edges(ob):
    e = np.empty(len(ob.data.edges) * 2, dtype=np.int64)
    ob.data.edges.foreach_get("vertices", e)
    return e.reshape(-1, 2)


def laplacian(P, E):
    s, c = np.zeros_like(P), np.zeros(len(P))
    np.add.at(s, E[:, 0], P[E[:, 1]])
    np.add.at(s, E[:, 1], P[E[:, 0]])
    np.add.at(c, E[:, 0], 1)
    np.add.at(c, E[:, 1], 1)
    return P - s / np.maximum(c, 1)[:, None]


def chamfer(A, B):
    def one(X, Y):
        kd = KDTree(len(Y))
        for i, p in enumerate(Y):
            kd.insert(tuple(p), i)
        kd.balance()
        return float(np.mean([kd.find(tuple(p))[2] for p in X]))
    return 0.5 * (one(A, B) + one(B, A))


def distort(P):
    P = P.copy()
    # head width 1.1 (smooth in z: widest mid-head)
    P[:, 0] *= 1.0 + 0.1 * np.sin(np.pi * np.clip(P[:, 2] / 0.191, 0, 1))
    # muzzle: lower front, y scaled 0.6 about y=0
    w = SS(-0.015, -0.045, P[:, 1]) * SS(0.11, 0.07, P[:, 2])
    P[:, 1] *= 1.0 - 0.4 * w
    # ears: scale 0.8 about each ear centre in x,z (smooth radial weight)
    for s in (-1.0, 1.0):
        c = np.array([s * 0.112, 0.0, 0.117])
        d = np.hypot(P[:, 0] - c[0], P[:, 2] - c[2])
        we = SS(0.065, 0.04, d) * SS(0.0, 0.03, P[:, 1])
        P[:, 0] = c[0] + (P[:, 0] - c[0]) * (1 - 0.2 * we)
        P[:, 2] = c[2] + (P[:, 2] - c[2]) * (1 - 0.2 * we)
    return P


def grey(mask, shade):
    img = np.ones(mask.shape + (4,), np.float32)
    img[mask, :3] = np.clip(shade[mask], 0, 1)[:, None]
    return img


def test_suzanne():
    bpy.ops.wm.open_mainfile(filepath=REF)
    ref_ob = bpy.data.objects["Reference"]
    Pref = verts(ref_ob)
    E = edges(ref_ob)
    tq = [-0.75, 1.0, -0.7]
    ref_shade = rc.shaded_render([ref_ob], tq, res=300)
    head = ref_ob.copy()
    head.data = ref_ob.data.copy()
    head.name = "Head"
    bpy.context.collection.objects.link(head)
    ref_ob.hide_set(True)
    ref_ob.hide_viewport = True
    Pd = distort(Pref)
    set_verts(head, Pd)
    dims = json.load(open(os.path.join(INP, "dims.json")))
    views = {v: os.path.join(INP, f"{v}_silhouette.png") for v in ("front", "side", "top")}
    shaded = {"front": os.path.join(INP, "front_shaded.png")}
    kw = dict(objects=["Head"], views=views, axes=AXES, framing=os.path.join(INP, "dims.json"))

    m0 = sf.measure(res=384, **kw)
    ch0 = chamfer(Pd, Pref)
    d0 = np.linalg.norm(Pd - Pref, axis=1).mean()
    lap_ref = laplacian(Pref, E)
    lap_d = laplacian(Pd, E)
    cmp_kw = dict(objects=["Head"], views={"front": views["front"]}, shaded=shaded, axes=AXES)
    sh0 = rc.run(out_dir=os.path.join(TMP, "sh0"), **cmp_kw)["views"]["front"]["shade_score"]
    shade_before = rc.shaded_render([head], tq, res=300)
    print("distorted: iou", m0["iou"], "chamfer", round(ch0, 5), "vertex err", round(d0, 5), "shade", sh0)
    check(m0["mean_iou"] < 0.97, f"distortion is visible in silhouettes (mean iou {m0['mean_iou']})")

    t = time.time()
    r = sf.run(out_dir=os.path.join(TMP, "fit"), **kw)
    print("fit time", round(time.time() - t, 1), "s")
    for e in r["log"]:
        print("  it", e["iter"], e["mean_iou"], e["iou"], e.get("max_move_m"), e.get("mean_move_m"))
    Pf = verts(head)
    m1 = sf.measure(res=384, **kw)  # independent resolution
    ch1 = chamfer(Pf, Pref)
    d1 = np.linalg.norm(Pf - Pref, axis=1).mean()
    print("fitted: iou", m1["iou"], "chamfer", round(ch1, 5), "vertex err", round(d1, 5))
    for v in views:
        check(m1["iou"][v] >= 0.97, f"{v}: iou {m0['iou'][v]} -> {m1['iou'][v]} >= 0.97")
    check(ch1 < 0.65 * ch0, f"chamfer to undistorted reference {ch0:.5f} -> {ch1:.5f} (< 0.65x)")
    check(d1 < 0.8 * d0, f"per-vertex error {d0:.5f} -> {d1:.5f} (< 0.8x; silhouettes cannot fix depth-only error)")
    check(len(Pf) == len(Pd), "vertex count unchanged")
    check(os.path.exists(r["sheet"]), "before/after sheet written")
    mirror = Pf * np.array([-1, 1, 1])
    kd = KDTree(len(Pf))
    for i, p in enumerate(Pf):
        kd.insert(tuple(p), i)
    kd.balance()
    asym = max(kd.find(tuple(p))[2] for p in mirror)
    check(asym < 0.002,f"X symmetry kept (max mirror gap {asym:.5f} m)")

    # interior detail: Laplacian coordinates (local surface detail) vs the undistorted reference
    lap_f = laplacian(Pf, E)
    cos = lambda a, b: float(np.mean(np.sum(a * b, 1) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-12)))  # noqa: E731
    mag = float(np.linalg.norm(lap_f, axis=1).mean() / np.linalg.norm(lap_ref, axis=1).mean())
    mag0 = float(np.linalg.norm(lap_d, axis=1).mean() / np.linalg.norm(lap_ref, axis=1).mean())
    c0, c1 = cos(lap_d, lap_ref), cos(lap_f, lap_ref)
    # shaded structure over all three bench shaded views (front shade is pixel-sensitive: eyes must line up to a few px)
    shd = {v: os.path.join(INP, f"{v}_shaded.png") for v in ("front", "side", "top")}
    shk = dict(objects=["Head"], views=views, shaded=shd, axes=AXES)
    set_verts(head, Pd)
    s0 = rc.run(out_dir=os.path.join(TMP, "s0"), **shk)
    set_verts(head, Pf)
    s1 = rc.run(out_dir=os.path.join(TMP, "s1"), **shk)
    cm = lambda s: float(np.mean([v["concavity_missing_pct"] for v in s["views"].values()]))  # noqa: E731
    print("detail: lap cos", round(c0, 3), "->", round(c1, 3), "lap mag ratio", round(mag0, 3), "->", round(mag, 3),
          "mean shade", s0["mean_shade_score"], "->", s1["mean_shade_score"], "concavity_missing %", round(cm(s0), 2), "->", round(cm(s1), 2))
    check(0.75 <= mag <= 1.3, f"surface detail magnitude kept (Laplacian ratio {mag:.3f})")
    check(c1 >= 0.8, f"surface detail direction kept (Laplacian cos {c0:.3f} -> {c1:.3f} vs undistorted)")
    check(s1["mean_shade_score"] >= s0["mean_shade_score"] - 0.1, f"shaded structure not collapsed (mean shade {s0['mean_shade_score']} -> {s1['mean_shade_score']})")
    check(cm(s1) <= cm(s0) + 1.0, f"sockets/holes not filled in (concavity_missing {cm(s0):.2f}% -> {cm(s1):.2f}%)")
    # eye-socket / brow relief (depth spread of the region along the view axis) and regional error vs the undistorted reference
    regs = {"eye": (Pref[:, 0] > 0.025) & (Pref[:, 0] < 0.075) & (Pref[:, 2] > 0.09) & (Pref[:, 2] < 0.135) & (Pref[:, 1] < -0.04),
            "brow": (np.abs(Pref[:, 0]) < 0.09) & (Pref[:, 2] > 0.125) & (Pref[:, 2] < 0.16) & (Pref[:, 1] < -0.04)}
    for k, m in regs.items():
        rr = float(Pf[m, 1].std() / Pref[m, 1].std())
        e0, e1 = float(np.linalg.norm(Pd[m] - Pref[m], axis=1).mean()), float(np.linalg.norm(Pf[m] - Pref[m], axis=1).mean())
        print(f"  {k}: relief ratio {rr:.3f}, region error {e0:.4f} -> {e1:.4f} m")
        check(0.8 <= rr <= 1.25, f"{k} relief (depth spread) kept: ratio {rr:.3f}")
        check(e1 <= e0 * 1.25 + 0.0005, f"{k} region not pushed away from the reference ({e0:.4f} -> {e1:.4f} m)")
    set_verts(head, Pf)

    # protect group: protected vertices do not move
    set_verts(head, Pd)
    vg = head.vertex_groups.new(name="Keep")
    keep = [i for i in range(len(Pd)) if Pd[i, 2] > 0.14]
    vg.add(keep, 1.0, "REPLACE")
    sf.run(protect_group="Keep", iterations=4, **kw)
    mv = np.linalg.norm(verts(head)[keep] - Pd[keep], axis=1).max()
    check(mv < 1e-6, f"protect-group vertices stay put (max move {mv:.2e})")
    head.vertex_groups.remove(vg)

    # determinism + max-move cap
    set_verts(head, Pd)
    sf.run(iterations=6, **kw)
    A = verts(head)
    set_verts(head, Pd)
    sf.run(iterations=6, **kw)
    check(np.array_equal(A, verts(head)), "deterministic: identical result on a re-run")
    set_verts(head, Pd)
    r3 = sf.run(iterations=6, max_move=0.004, **kw)
    check(np.linalg.norm(verts(head) - Pd, axis=1).max() <= 0.004 + 1e-6, "--max-move cap respected")

    # demo sheet: before / after / reference
    set_verts(head, Pf)
    fit_after = rc.shaded_render([head], tq, res=300)
    rows = []
    for tag in ("before", "after"):
        row = [rc.load_rgba(os.path.join(TMP, "fit", f"{v}_{tag}.png")) for v in views]
        sh = shade_before if tag == "before" else fit_after
        row.append(grey(sh[0], sh[1]))
        rows.append(row)
    rows.append([np.ones((8, 8, 4), np.float32)] * 3 + [grey(ref_shade[0], ref_shade[1])])
    os.makedirs(os.path.dirname(DEMO), exist_ok=True)
    rc.sheet(rows[::-1], DEMO)  # top: before, middle: after, bottom: hidden reference (3/4 shade only)
    check(os.path.exists(DEMO), "demo png written")
    return r


def make_framed_ref(objs, axis, path, extent, px=400):
    fr = rc.frame(rc._side(axis))
    rcs = ((np.arange(px) + 0.5) / px - 0.5) * extent
    ucs = rcs.copy()
    m = rc.Model(objs).cast(fr, rcs, ucs)
    img = np.ones((px, px, 4), np.float32)
    img[m] = (0, 0, 0, 1)
    rc.save_rgba(path, img)


def blob(name, scale, bump):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=0.1)
    ob = bpy.context.active_object
    ob.name = name
    P = verts(ob)
    # features: a snout bump toward -Y and two horn bumps on top (smooth, symmetric in X)
    for c, a, s in (((0, -0.1, -0.01), bump, 0.04), ((0.05, 0, 0.09), bump * 0.8, 0.03), ((-0.05, 0, 0.09), bump * 0.8, 0.03)):
        d = np.linalg.norm(P - np.array(c), axis=1)
        n = P / np.linalg.norm(P, axis=1, keepdims=True)
        P = P + n * (a * np.exp(-(d / s) ** 2))[:, None]
    set_verts(ob, P * np.array(scale))
    return ob


def test_blob():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    tgt = blob("Target", (1.2, 0.85, 1.35), 0.03)
    ext = 0.5
    refs = {}
    for v, ax in (("front", "-Y"), ("side", "+X"), ("top", "+Z")):
        refs[v] = os.path.join(TMP, f"blob_{v}.png")
        make_framed_ref([tgt], ax, refs[v], ext)
    bpy.data.objects.remove(tgt)
    start = blob("Blob", (1.0, 1.0, 1.0), 0.03)
    kw = dict(objects=["Blob"], views=refs, axes=AXES, extent=ext, center="0,0,0")
    m0 = sf.measure(res=256, **kw)
    r = sf.run(iterations=14, out_dir=os.path.join(TMP, "blob"), **kw)
    m1 = sf.measure(res=256, **kw)
    print("blob: iou", m0["iou"], "->", m1["iou"])
    check(m1["mean_iou"] > m0["mean_iou"] + 0.03, f"blob mean iou {m0['mean_iou']} -> {m1['mean_iou']}")
    check(all(m1["iou"][v] >= 0.95 for v in refs), f"blob per-view iou >= 0.95 {m1['iou']}")
    P1 = verts(start)
    check(len(P1) == 48 * 23 + 2, "blob vertex count unchanged")
    set_verts(start, blob_start_positions())
    A = None
    sf.run(iterations=6, **kw)
    A = verts(start)
    set_verts(start, blob_start_positions())
    sf.run(iterations=6, **kw)
    check(np.array_equal(A, verts(start)), "blob deterministic")
    # shape mode (no framing) still runs and does not make things worse
    set_verts(start, blob_start_positions())
    r2 = sf.run(objects=["Blob"], views=refs, axes=AXES, iterations=6)
    check(r2["ok"] and r2["mean_after"] >= r2["mean_before"], f"shape mode runs ({r2['mean_before']} -> {r2['mean_after']})")


_BLOB0 = []


def blob_start_positions():
    if not _BLOB0:
        tmp = blob("tmpblob", (1, 1, 1), 0.03)
        _BLOB0.append(verts(tmp))
        bpy.data.objects.remove(tmp)
    return _BLOB0[0]


def main():
    for fn in (test_suzanne, test_blob):
        try:
            fn()
        except Exception:
            traceback.print_exc()
            FAILS.append(f"{fn.__name__} raised")
    print("FAILS:", FAILS)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
