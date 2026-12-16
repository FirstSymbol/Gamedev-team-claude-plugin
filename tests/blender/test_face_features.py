"""Test for face_features.py. Run: blender -b --factory-startup -P tests/blender/test_face_features.py (exit 0 = pass).
Needs tests/art_bench/out/{inputs,refs}/suzanne (the hidden reference .blend is used ONLY here, to measure; the tool never reads it).

(a) measure() on the bench front/side shaded refs vs true feature centres taken from the hidden reference mesh
(b) calibration on a plain sphere: socket depth / rim height / mask / symmetry / determinism / dry-run
(c) pipeline: blob head (UV sphere + muzzle + ears, voxel remesh) + eyeball spheres -> silhouette_fit -> features from MEASURED centres;
    ref_compare --shaded front + 3/4 score, eye-region concavity, Chamfer to the hidden reference, manifold, symmetry, determinism.
Writes a before/after front + 3/4 PNG (DEMO)."""
import json
import math
import os
import sys
import tempfile
import time
import traceback

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts"))
import face_features as ff  # noqa: E402
import ref_compare as rc  # noqa: E402
import silhouette_fit as sf  # noqa: E402
sys.path.insert(0, HERE)
import _testpaths as tp  # noqa: E402

INP = os.path.join(ROOT, "tests", "art_bench", "out", "inputs", "suzanne")
REF = os.path.join(ROOT, "tests", "art_bench", "out", "refs", "suzanne.blend")
if not (os.path.isdir(INP) and os.path.isfile(REF)):
    tp.skip("art_bench inputs missing: build them with tests/art_bench/make_refs.py first")
DEMO = os.environ.get("FACE_FEATURES_DEMO") or os.path.join(tp.scratch("face_features"), "face_features_demo.png")
TMP = tempfile.mkdtemp(prefix="facefeat_")
FAILS = []
TQ = "-0.75,1.0,-0.7"
AXES = f"front=-Y,side=+X,top=+Z,threequarter={TQ}"
VOXEL = 0.0022  # sculpt density (brush radius >= ~3 edge lengths)
FIT_VOXEL = 0.0045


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


def surf_bvh(ob):
    me = ob.data
    me.calc_loop_triangles()
    tri = [tuple(t.vertices) for t in me.loop_triangles]
    return BVHTree.FromPolygons([tuple(v) for v in verts(ob)], tri, epsilon=0.0)


def chamfer(A_ob, B_ob, n=6000):
    """Symmetric mean point-to-surface distance: A's vertices -> B surface and n deterministic surface samples of B -> A surface."""
    def sample(ob, k):
        P = verts(ob)
        me = ob.data
        me.calc_loop_triangles()
        T = np.array([t.vertices[:] for t in me.loop_triangles])
        a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        rng = np.random.RandomState(1)
        idx = rng.choice(len(T), k, p=area / area.sum())
        u, v = rng.rand(k, 1), rng.rand(k, 1)
        flip = (u + v) > 1
        u, v = np.where(flip, 1 - u, u), np.where(flip, 1 - v, v)
        return a[idx] + u * (b[idx] - a[idx]) + v * (c[idx] - a[idx])

    def one(pts, ob):
        bv = surf_bvh(ob)
        return float(np.mean([bv.find_nearest(Vector(p))[3] for p in pts]))
    return 0.5 * (one(sample(A_ob, n), B_ob) + one(sample(B_ob, n), A_ob))


def non_manifold(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    n = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    return n


def mirror_gap(ob):
    """Max/p99 distance of the X-mirrored vertices to the surface (a remeshed mesh has no mirror vertices; the surface must match)."""
    P = verts(ob)
    bv = surf_bvh(ob)
    d = np.array([bv.find_nearest(Vector(p * np.array([-1, 1, 1])))[3] for p in P[::3]])
    return float(np.percentile(d, 99.5))


def new_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def ellipsoid(bm, centre, radii, segs=40, rings=24):
    m = Matrix.Translation(Vector(centre)) @ Matrix.Diagonal(Vector((*radii, 1.0)))
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0, matrix=m)


def voxel_remesh(ob, size):
    ob.data.remesh_voxel_size = size
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.voxel_remesh()
    bpy.context.view_layer.update()


def true_features(Pref):
    """True eye/nose centres: eyeball dome / nose ball centres read off the reference mesh renders (front_shaded.png pixel (293, 317) /
    (383, 432) -> metres via dims.json framing), cross-checked against the hidden mesh: a vertex exists within 6 mm of each."""
    eye, nose = np.array([0.0377, -0.08, 0.1233]), np.array([0.0, -0.08, 0.0756])
    for p in (eye, nose):
        assert np.linalg.norm(Pref[:, [0, 2]] - p[[0, 2]], axis=1).min() < 0.006
    return {"eye": eye, "nose": nose}


def img_fit(px, size):
    return rc._fit(px, (size, size)) if px.shape[0] != size else px


def montage(rows, path):
    out = []
    for row in rows[::-1]:  # image rows are bottom-up: the last list entry goes first (top)
        h = max(a.shape[0] for a in row)
        out.append(np.concatenate([np.pad(a, ((0, h - a.shape[0]), (0, 0), (0, 0)), constant_values=1.0) for a in row], axis=1))
    w = max(o.shape[1] for o in out)
    out = [np.pad(o, ((0, 0), (0, w - o.shape[1]), (0, 0)), constant_values=1.0) for o in out]
    rc.save_rgba(path, np.concatenate(out, axis=0))


def grey(mask, shade, size=300):
    img = np.ones(mask.shape + (4,), np.float32)
    img[mask, :3] = np.clip(shade[mask], 0, 1)[:, None]
    return img


def ref_img(name, size=300):
    px = rc.load_rgba(os.path.join(INP, name))
    m, _ = rc.ref_mask(px)
    ys, xs = np.flatnonzero(m.any(axis=1)), np.flatnonzero(m.any(axis=0))
    crop = px[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1].copy()
    crop[..., 3] = 1.0
    s = size / max(crop.shape[:2])
    nh, nw = int(crop.shape[0] * s), int(crop.shape[1] * s)
    yi = np.minimum((np.arange(nh) / s).astype(int), crop.shape[0] - 1)
    xi = np.minimum((np.arange(nw) / s).astype(int), crop.shape[1] - 1)
    return crop[np.ix_(yi, xi)]


def render(objs, side):
    m, sh, _d, _i = rc.shaded_render(objs, side, res=300)
    img = grey(m, sh)
    return img[::-1] if False else img  # same row order as the refs (rows bottom-up in both: save_rgba keeps them)


# ---------------------------------------------------------------- (a) measure
def test_measure(Pref):
    t = time.time()
    m = ff.measure(front=os.path.join(INP, "front_shaded.png"), side=os.path.join(INP, "side_shaded.png"),
                   framing=os.path.join(INP, "dims.json"))
    print("measure", round(time.time() - t, 1), "s", json.dumps(m))
    tf = true_features(Pref)
    e = np.array(m["eyes"]["center"])
    de = float(np.hypot(e[0] - tf["eye"][0], e[2] - tf["eye"][2]))
    dn = float(np.hypot(m["nose"]["center"][0] - tf["nose"][0], m["nose"]["center"][2] - tf["nose"][2]))
    dm = abs(m["mouth"]["center"][2] - 0.0164)  # mouth slot centre read off the front ref (no mesh apex for a slot)
    print(f"measured-vs-true centre error (x,z): eye {de * 1000:.1f} mm, nose {dn * 1000:.1f} mm, mouth z {dm * 1000:.1f} mm; "
          f"true eye {np.round(tf['eye'], 4).tolist()} nose {np.round(tf['nose'], 4).tolist()}")
    check(e[0] > 0, "eye centre reported on the +X side")
    check(de < 0.006, f"eye centre error {de * 1000:.1f} mm < 6 mm (eye radius ~17 mm)")
    check(dn < 0.005, f"nose centre error {dn * 1000:.1f} mm < 5 mm")
    check(dm < 0.006, f"mouth height error {dm * 1000:.1f} mm < 6 mm")
    check(0.006 < m["eyes"]["radius"] < 0.03, f"eye radius plausible ({m['eyes']['radius']} m)")
    m2 = ff.measure(front=os.path.join(INP, "front_shaded.png"), side=os.path.join(INP, "side_shaded.png"),
                    framing=os.path.join(INP, "dims.json"))
    check(m2 == m, "measure is deterministic")
    return m, tf, (de, dn, dm)


# ---------------------------------------------------------------- (b) calibration on a sphere
def make_sphere():
    bm = bmesh.new()
    ellipsoid(bm, (0, 0, 0), (0.08, 0.08, 0.08), 64, 40)
    ob = new_obj("Ball", bm)
    voxel_remesh(ob, VOXEL)
    return ob


def test_sphere():
    ob = make_sphere()
    P0 = verts(ob)
    c = [0.03, -0.0745, 0.03]  # on the sphere surface (radius 0.08 -> centre direction)
    c = list(np.array(c) / np.linalg.norm(c) * 0.08)
    R = 0.012
    spec = [{"type": "eye_socket_rim", "center": c, "radius": R}]
    plan = ff.run(objects=["Ball"], features=spec, symmetry="X", dry_run=True)
    check(plan["strokes"] == 3 and len(plan["plan"]) == 1, f"dry run plans 3 strokes (socket, rim, smooth), got {plan['strokes']}")
    check(np.array_equal(verts(ob), P0), "dry run does not touch the mesh")
    r = ff.run(objects=["Ball"], features=spec, symmetry="X")
    P1 = verts(ob)
    rad = lambda P: np.linalg.norm(P, axis=1)  # noqa: E731
    dr = rad(P1) - rad(P0)
    cc = np.array(c)
    d = np.linalg.norm(P0 - cc, axis=1)
    depth, rim_h = 0.3 * R, 0.25 * R
    sock = dr[d < 0.5 * R]
    rim = dr[(d > 1.5 * R) & (d < 2.1 * R)]
    print(f"sphere calib: socket mean dr {sock.mean() * 1000:.2f} mm (want ~{-depth * 1000:.2f}), rim max dr {rim.max() * 1000:.2f} mm "
          f"(want ~{rim_h * 1000:.2f}), strokes {r['strokes']}")
    check(-1.8 * depth < sock.mean() < -0.4 * depth, f"socket depth in 0.4..1.8 x requested ({sock.mean() * 1000:.2f} vs {-depth * 1000:.2f} mm)")
    check(0.5 * rim_h < rim.max() < 2.2 * rim_h, f"rim height in 0.5..2.2 x requested ({rim.max() * 1000:.2f} vs {rim_h * 1000:.2f} mm)")
    check(non_manifold(ob) == 0, "sphere stays manifold after features")
    gap = mirror_gap(ob)
    check(gap < 0.0006, f"symmetry X: mirrored surface gap {gap * 1000:.2f} mm < 0.6 mm")
    far = d > 3.2 * R
    check(float(np.abs(dr[(np.linalg.norm(P0 - np.array([-c[0], c[1], c[2]]), axis=1) > 3.2 * R) & far]).max()) < 0.0004,
          "far field (beyond 3.2R from both eyes) moved < 0.4 mm")
    # determinism
    A = verts(ob)
    set_verts(ob, P0)
    ff.run(objects=["Ball"], features=spec, symmetry="X")
    check(np.array_equal(A, verts(ob)), "deterministic: identical vertices on re-run")
    # mask: merged eyeball dome protected while the socket is carved
    set_verts(ob, P0)
    inner = d < 0.9 * R
    ff.run(objects=["Ball"], features=[dict(spec[0], mask=True)], symmetry="X")
    mv = np.linalg.norm(verts(ob) - P0, axis=1)
    print(f"mask: inside-dome max move {mv[inner].max() * 1000:.3f} mm (unmasked run: {np.abs(dr[inner]).max() * 1000:.3f} mm)")
    check(mv[inner].max() < 1e-9 + 0.25 * np.abs(dr[inner]).max(), "mask:true protects the eyeball dome (moves < 25 % of the unmasked run)")
    check(mv[(d > 1.5 * R) & (d < 2.1 * R)].max() > 0.3 * rim_h, "mask does not stop the rim from rising")
    # other feature types plan + run without error and stay manifold
    set_verts(ob, P0)
    allspec = [
        {"type": "brow", "from": [0.01, -0.078, 0.03], "to": [0.04, -0.066, 0.032]},
        {"type": "nose_ball", "center": [0.0, -0.08, -0.02], "radius": 0.01},
        {"type": "nostrils", "center": [0.0, -0.08, -0.02], "radius": 0.01},
        {"type": "mouth_line", "from": [-0.02, -0.077, -0.045], "to": [0.02, -0.077, -0.045], "corner_lift": 0.004},
        {"type": "ear_cup", "center": [0.08, 0.0, 0.0], "radius": 0.02, "normal": [1, 0, 0]},
    ]
    ra = ff.run(objects=["Ball"], features=allspec, symmetry="X")
    check(non_manifold(ob) == 0 and ra["strokes"] >= 9, f"all six feature types run ({ra['strokes']} strokes), manifold")
    check(float(np.abs(verts(ob) - P0).max()) < 0.01, "no feature moves a vertex more than 10 mm (no spikes)")
    bpy.data.objects.remove(ob)


# ---------------------------------------------------------------- (c) head pipeline
def build_head():
    bm = bmesh.new()
    ellipsoid(bm, (0, 0.0, 0.115), (0.082, 0.075, 0.076), 48, 32)  # cranium
    ellipsoid(bm, (0, -0.045, 0.036), (0.040, 0.035, 0.037), 36, 24)  # muzzle
    for s in (-1, 1):
        ellipsoid(bm, (s * 0.108, 0.03, 0.125), (0.028, 0.008, 0.032), 32, 20)  # ears (flat discs, no cup yet)
    head = new_obj("Head", bm)
    voxel_remesh(head, FIT_VOXEL)  # coarse for the fit (silhouette_fit time grows with vertices); re-meshed finer for sculpting
    bpy.context.view_layer.objects.active = head
    bpy.ops.object.shade_smooth()
    return head


def add_eyes(head, meas):
    """Eyeballs: separate spheres at the MEASURED centre, seated on the FITTED head surface (raycast along +Y), protruding ~0.6 R."""
    ex, _ey, ez = meas["eyes"]["center"]
    R = meas["eyes"]["radius"]
    bv = surf_bvh(head)
    ebm = bmesh.new()
    for s in (-1, 1):
        hit = bv.ray_cast(Vector((s * ex, -1.0, ez)), Vector((0, 1, 0)))
        ys = hit[0].y if hit[0] is not None else -0.07
        ellipsoid(ebm, (s * ex, ys + 0.4 * R, ez), (R, R, R), 32, 20)
    eyes = new_obj("Eyes", ebm)
    bpy.context.view_layer.objects.active = eyes
    bpy.ops.object.shade_smooth()
    return eyes


def shade_metrics(objs, tag):
    kw = dict(objects=[o.name for o in objs], views={"front": os.path.join(INP, "front_silhouette.png")},
              shaded={"front": os.path.join(INP, "front_shaded.png"), "threequarter": os.path.join(INP, "threequarter_shaded.png")},
              axes=AXES)
    r = rc.run(out_dir=os.path.join(TMP, tag), **kw)
    return r["views"]


def eye_zone_relief(P0, P1, c, R):
    """Displacement (along -Y, the face normal here) of head vertices by distance rho from the eye axis: socket mean, rim max."""
    rho = np.hypot(P0[:, 0] - c[0], P0[:, 2] - c[2])
    front = P0[:, 1] < c[1] + 0.02
    dy = -(P1[:, 1] - P0[:, 1])  # forward = positive
    soc = dy[front & (rho > 0.7 * R) & (rho < 1.1 * R)]
    rim = dy[front & (rho > 1.5 * R) & (rho < 2.1 * R)]
    return float(soc.mean()) if soc.size else 0.0, float(rim.max()) if rim.size else 0.0


def test_pipeline(meas, Pref, ref_ob):
    head = build_head()
    views = {v: os.path.join(INP, f"{v}_silhouette.png") for v in ("front", "side", "top")}
    t = time.time()
    r = sf.run(objects=["Head"], views=views, axes="front=-Y,side=+X,top=+Z", framing=os.path.join(INP, "dims.json"),
               out_dir=os.path.join(TMP, "fit"), iterations=14)
    print("fit", round(time.time() - t, 1), "s iou", r["before"] if "before" in r else "", r.get("after", ""), "verts", len(head.data.vertices))
    voxel_remesh(head, VOXEL)  # fitted proportions -> sculpt density
    bpy.context.view_layer.objects.active = head
    bpy.ops.object.shade_smooth()
    print("head verts for sculpting", len(head.data.vertices), flush=True)
    eyes = add_eyes(head, meas)
    objs = [head, eyes]
    ref_h = bpy.data.objects["RefHead"]
    s0 = shade_metrics(objs, "s0")
    ch0 = chamfer(head, ref_h)  # head only vs reference (eyeballs excluded: they are separate masses)
    join_before = verts(head)

    feats = ff.specs_from_measure(meas)
    t = time.time()
    rf = ff.run(objects=["Head"], features=feats, symmetry="X")
    print("features", round(time.time() - t, 1), "s", rf["strokes"], "strokes")
    P_after = verts(head)
    s1 = shade_metrics(objs, "s1")
    ch1 = chamfer(head, ref_h)
    fs = lambda s, k: s[k]["shade_score"]  # noqa: E731
    cm = lambda s, k: s[k]["concavity_missing_pct"]  # noqa: E731
    print("shade front", fs(s0, "front"), "->", fs(s1, "front"), " 3/4", fs(s0, "threequarter"), "->", fs(s1, "threequarter"))
    print("concavity_missing front", cm(s0, "front"), "->", cm(s1, "front"), " 3/4", cm(s0, "threequarter"), "->", cm(s1, "threequarter"))
    print(f"chamfer head vs reference {ch0 * 1000:.3f} -> {ch1 * 1000:.3f} mm")
    # front shade is the pixel-sensitive one (eye ring edges 2-3 mm off the ref cost correlation): hold it flat, require the gain elsewhere
    check(fs(s1, "front") >= fs(s0, "front") - 0.02, f"front shade_score not worse (-0.02 slack): {fs(s0, 'front')} -> {fs(s1, 'front')}")
    mean0, mean1 = (fs(s0, "front") + fs(s0, "threequarter")) / 2, (fs(s1, "front") + fs(s1, "threequarter")) / 2
    check(mean1 > mean0 + 0.01, f"mean (front, 3/4) shade_score improves {mean0:.4f} -> {mean1:.4f}")
    check(fs(s1, "threequarter") > fs(s0, "threequarter"), f"3/4 shade_score improves {fs(s0, 'threequarter')} -> {fs(s1, 'threequarter')}")
    check(cm(s1, "front") < cm(s0, "front"), f"front concavity_missing_pct drops {cm(s0, 'front')} -> {cm(s1, 'front')}")
    check(ch1 <= ch0 * 1.02 + 1e-5, f"Chamfer to the hidden reference does not worsen ({ch0 * 1000:.3f} -> {ch1 * 1000:.3f} mm)")
    # eye-region concavity in geometry: socket pushed in, rim raised, relative to the eye radius
    R = meas["eyes"]["radius"]
    ex, ey, ez = meas["eyes"]["center"]
    soc, rim = eye_zone_relief(join_before, P_after, (ex, ey, ez), R)
    print(f"eye zone: socket mean move {soc * 1000:.2f} mm, rim max {rim * 1000:.2f} mm (R {R * 1000:.1f} mm)")
    check(soc < 0.0 and rim > 0.08 * R, "eye zone gets a socket (inward) and a raised rim (outward)")
    check(rim - soc > 0.25 * R, f"socket-to-rim relief {1000 * (rim - soc):.2f} mm > 0.25 R")
    nm = non_manifold(head)
    check(nm == 0, f"head stays manifold ({nm} non-manifold edges)")
    g0, g1 = mirror_gap_of(join_before, head), mirror_gap(head)
    check(g1 <= g0 + 0.0006, f"X symmetry kept: mirrored surface gap {g0 * 1000:.2f} -> {g1 * 1000:.2f} mm")
    check(float(np.abs(P_after - join_before).max()) < 0.012, "no vertex moved more than 12 mm")
    # determinism: reset, run again
    set_verts(head, join_before)
    ff.run(objects=["Head"], features=feats, symmetry="X")
    check(np.array_equal(P_after, verts(head)), "deterministic: identical vertices on re-run")
    # demo
    set_verts(head, join_before)
    b_f, b_q = render(objs, "-Y"), render(objs, TQ)
    set_verts(head, P_after)
    a_f, a_q = render(objs, "-Y"), render(objs, TQ)
    montage([[b_f, a_f, ref_img("front_shaded.png")], [b_q, a_q, ref_img("threequarter_shaded.png")]], DEMO)
    check(os.path.exists(DEMO), f"demo written ({DEMO})")
    return (fs(s0, "front"), fs(s1, "front"), fs(s0, "threequarter"), fs(s1, "threequarter"), ch0, ch1)


def mirror_gap_of(P, ob):
    cur = verts(ob)
    set_verts(ob, P)
    g = mirror_gap(ob)
    set_verts(ob, cur)
    return g


def main():
    sys.stdout.reconfigure(line_buffering=True)
    bpy.ops.wm.open_mainfile(filepath=REF)
    ref_ob = bpy.data.objects["Reference"]
    Pref = verts(ref_ob)
    ref_h = ref_ob.copy()
    ref_h.data = ref_ob.data.copy()
    ref_h.name = "RefHead"
    bpy.context.collection.objects.link(ref_h)
    ref_h.hide_render = True
    ref_ob.hide_set(True)
    ref_ob.hide_viewport = True
    ref_h.hide_set(True)
    ref_h.hide_viewport = True
    for o in list(bpy.data.objects):  # only the model objects may be seen by ref_compare (bx.objects takes names)
        pass
    meas, tf, errs = test_measure(Pref)
    test_sphere()
    res = test_pipeline(meas, Pref, ref_ob)
    print("SUMMARY measured-vs-true (mm): eye %.1f nose %.1f mouth-z %.1f; shade front %s->%s 3/4 %s->%s; chamfer %.3f->%.3f mm" %
          (errs[0] * 1000, errs[1] * 1000, errs[2] * 1000, res[0], res[1], res[2], res[3], res[4] * 1000, res[5] * 1000))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        FAILS.append("exception")
    print("FAILED: %d" % len(FAILS) if FAILS else "ALL PASSED")
    sys.exit(1 if FAILS else 0)
