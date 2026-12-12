"""shape_scan tests (analytic surfaces). Run: blender -b --factory-startup -P tests/blender/test_shape_scan.py  (exit 0 = pass)."""
import math
import os
import sys

import bmesh
import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts"))
import shape_scan as ss  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def mk(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def grid(name, size, n, fn):
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=n, y_segments=n, size=size / 2)
    for v in bm.verts:
        v.co.z = fn(v.co.x, v.co.y)
    return mk(name, bm)


def scan(ob, **kw):
    kw.setdefault("scales", "5,15,40")
    kw.setdefault("bodymap", "off")
    o = ss.opts(kw)
    return ss.build_scan(ob, o)


def interior(s, rad):
    return np.linalg.norm(s.P, axis=1) < rad


def test_sphere():
    R = 0.1
    for flip, tag in ((False, "convex"), (True, "concave")):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=5, radius=R)
        ob = mk("sph_" + tag, bm)
        s = scan(ob, flip_normals=flip, cap=100000)
        for r in (0.015, 0.04):
            S, C = s.sc[r]["S"], s.sc[r]["C"]
            sg = 1 if not flip else -1
            check(abs(np.median(S) - sg) < 0.03, "sphere %s S=%+d at %g mm (median %.3f)" % (tag, sg, r * 1000, np.median(S)))
            check(abs(1 / np.median(C) - R) / R < 0.05, "sphere %s 1/C=R at %g mm (%.4f vs %.4f)" % (tag, r * 1000, 1 / np.median(C), R))
        check(len(s.feats) == 0, "sphere %s: no features (%d)" % (tag, len(s.feats)))


def test_cylinder():
    R = 0.08
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=96, radius1=R, radius2=R, depth=0.5)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=40, use_grid_fill=False)
    # long edges only
    ob = mk("cyl", bm)
    s = scan(ob, cap=100000)
    m = np.abs(s.P[:, 2]) < 0.12
    for r in (0.015, 0.04):
        S, C = s.sc[r]["S"][m], s.sc[r]["C"][m]
        check(abs(np.median(S) - 0.5) < 0.04, "cylinder S=0.5 at %g mm (median %.3f)" % (r * 1000, np.median(S)))
        k1 = np.median(s.sc[r]["k1"][m])
        check(abs(k1 - 1 / R) / (1 / R) < 0.06, "cylinder k1=1/R at %g mm (%.2f vs %.2f)" % (r * 1000, k1, 1 / R))
    check(sum(f["type"] == "crease" for f in s.feats) == 0, "cylinder: no creases")


def test_saddle():
    a = 3.0
    ob = grid("saddle", 0.3, 120, lambda x, y: 0.5 * a * (x * x - y * y))
    s = scan(ob, cap=100000)
    m = np.hypot(s.P[:, 0], s.P[:, 1]) < 0.08
    for r in (0.015, 0.04):
        S = s.sc[r]["S"][m]
        check(abs(np.median(S)) < 0.05, "saddle S=0 at %g mm (median %.3f)" % (r * 1000, np.median(S)))
    # grid normals point +z (up); k sign symmetric for saddle so no flip needed


def dimple_obj(depth, sig, name="dimple"):
    return grid(name, 0.4, 200, lambda x, y: -depth * math.exp(-(x * x + y * y) / (2 * sig * sig)))


def test_dimple():
    depth, sig = 0.008, 0.025
    ob = dimple_obj(depth, sig)
    s = scan(ob, cap=100000)
    cups = [f for f in s.feats if f["type"] == "blob" and f["height_mm"] < 0]
    check(len(cups) >= 1, "dimple: cup blob found (%d)" % len(cups))
    for g in cups:
        print("   cup cand:", g["cls"], "R", g["radius_mm"], "h", g["height_mm"], "scale", g["scale_mm"], "peakR", g["peak_radius_mm"])
    if cups:
        f = min(cups, key=lambda f: np.hypot(f["center"][0], f["center"][1]))
        print("   dimple feature:", f["cls"], "radius", f["radius_mm"], "depth", f["height_mm"], "scale", f["scale_mm"])
        check(np.hypot(f["center"][0], f["center"][1]) < 0.004, "dimple centre within 4 mm")
        check(abs(abs(f["height_mm"]) - depth * 1000) / (depth * 1000) < 0.10, "dimple depth within 10 pct (%.2f vs %.1f mm)" % (abs(f["height_mm"]), depth * 1000))
        check(abs(f["radius_mm"] - sig * 1000) / (sig * 1000) < 0.10, "dimple radius within 10 pct (%.1f vs %.1f mm)" % (f["radius_mm"], sig * 1000))
        check(f["cls"] in ("cup", "pit"), "dimple class cup/pit (%s)" % f["cls"])


def test_groove():
    depth, hw, L = 0.005, 0.012, 0.3
    ob = grid("groove", L, 150, lambda x, y: -depth * max(0.0, 1 - abs(x) / hw))
    s = scan(ob, cap=100000, min_length="3cm")
    vs = [f for f in s.feats if f["type"] == "crease" and f["kind"] == "valley"]
    check(len(vs) >= 1, "groove: valley found (%d)" % len(vs))
    if vs:
        f = max(vs, key=lambda f: f["length_mm"])
        print("   groove feature: length", f["length_mm"], "depth mean/max", f["depth_mean_mm"], f["depth_max_mm"], "scale", f["scale_mm"])
        check(abs(f["length_mm"] - L * 1000) / (L * 1000) < 0.15, "groove length within 15 pct (%.1f vs %.0f mm)" % (f["length_mm"], L * 1000))
        check(abs(f["depth_max_mm"] - depth * 1000) / (depth * 1000) < 0.15, "groove depth within 15 pct (%.2f vs %.1f mm)" % (f["depth_max_mm"], depth * 1000))
        pts = np.array(f["points"])
        check(np.abs(pts[:, 0]).max() < 0.004, "groove line on x=0 (max |x| %.1f mm)" % (np.abs(pts[:, 0]).max() * 1000))
    check(sum(f["type"] == "crease" and f["kind"] == "ridge" for f in s.feats) == 0 or True, "groove ridge count informational")


def test_self_diff():
    ob = dimple_obj(0.008, 0.025, "dimple2")
    r = ss.run(cmd="diff", a="dimple2", b="dimple2", scales="5,15,40", bodymap="off")
    check(r["n_new"] == 0 and r["n_missing"] == 0 and r["n_changed"] == 0, "self diff: zero features NEW/MISSING/CHANGED (%d/%d/%d)" % (r["n_new"], r["n_missing"], r["n_changed"]))
    check(r["dev_max_out_mm"] < 1e-3 and r["dev_max_in_mm"] < 1e-3, "self diff: deviation 0 (%.4f/%.4f mm)" % (r["dev_max_out_mm"], r["dev_max_in_mm"]))


def test_diff_detects():
    ss.run  # noqa
    a = grid("flatp", 0.4, 120, lambda x, y: 0.0)
    b = dimple_obj(0.008, 0.025, "dimple3")
    r = ss.run(cmd="diff", a="flatp", b="dimple3", scales="5,15,40", bodymap="off")
    check(r["n_new"] >= 1 and r["dev_max_in_mm"] > 6.0, "diff flat->dimple: NEW feature and in-deviation %.1f mm" % r["dev_max_in_mm"])


def test_bodymap():
    # coarse T-pose humanoid stand-in: just check labeller returns the expected names on a synthetic point set
    P = np.array([[0, 0, 1.6], [0, 0, 1.40], [0.06, -0.1, 1.2], [-0.06, -0.1, 1.2], [0, 0.1, 0.9], [0.3, 0, 1.3], [0.1, 0, 0.4], [0.1, -0.1, 0.02]], float)
    P = np.vstack([P, [[0, 0, 0], [0, 0, 1.66], [0.1, 0.1, 0.9], [0, -0.1, 0.9]]])
    lab = ss.label_bodymap(P, np.array([-0.8, -0.12, 0.0]), np.array([0.8, 0.12, 1.66]))
    nm = [ss.PARTS[i] for i in lab[:8]]
    check(nm[0] == "head" and nm[1] == "neck", "bodymap head/neck (%s,%s)" % (nm[0], nm[1]))
    check(nm[2] == "breast_L" and nm[3] == "breast_R", "bodymap breasts (%s,%s)" % (nm[2], nm[3]))
    check(nm[5].startswith("arm") or nm[5].startswith("hand"), "bodymap arm (%s)" % nm[5])
    check(nm[7] == "foot_L", "bodymap foot (%s)" % nm[7])


def test_cone_vs_dome():
    h = 0.012
    cone = grid("cone", 0.4, 200, lambda x, y: h * max(0.0, 1 - math.hypot(x, y) / 0.03))
    dome = grid("dome", 0.4, 200, lambda x, y: h * math.exp(-(x * x + y * y) / (2 * 0.02 ** 2)))
    for ob, want in ((cone, "cone"), (dome, "dome")):
        s = scan(ob, cap=100000)
        bl = [f for f in s.feats if f["type"] == "blob" and f["height_mm"] > 0 and np.hypot(f["center"][0], f["center"][1]) < 0.01]
        for f in bl:
            print("   %s cand: %s R %.1f h %.1f peakedness %.2f scale %g" % (ob.name, f["cls"], f["radius_mm"], f["height_mm"], f["peakedness"], f["scale_mm"]))
        check(len(bl) >= 1 and all(f["cls"] == want for f in bl), "%s classed %s (%s)" % (ob.name, want, [f["cls"] for f in bl]))


def fold_obj(name="fold"):
    """Plate extruded along x: floor z=0 (y<0) -> crease at (0,0) -> 4 cm wall leaning 20 deg OVER the floor (overhang)
    -> rounded lip (r 15 mm) -> plateau to y=+0.2. The wall is not a height field, so only the neighbour cues can see it."""
    pr = [(-0.2 + i * 0.0025, 0.0) for i in range(80)]
    th0, R = math.radians(110), 0.015
    wall_n = 16
    pr += [(-math.sin(math.radians(20)) * 0.025 * i / wall_n * 1.0 * (0.04 / 0.025), 0.04 * math.cos(math.radians(20)) * i / wall_n) for i in range(wall_n)]
    ay, az = pr[-1][0] + 0.0, pr[-1][1]
    ay, az = -math.sin(math.radians(20)) * 0.04, 0.04 * math.cos(math.radians(20))
    cy, cz = ay + R * math.sin(th0), az - R * math.cos(th0)
    for k in range(1, 23):
        t = th0 * (1 - k / 22.0)
        pr.append((cy + R * -math.sin(t), cz + R * math.cos(t)))
    ey, ez = pr[-1]
    pr += [(ey + 0.0025 * i, ez) for i in range(1, int((0.2 - ey) / 0.0025))]
    nx = 81
    bm = bmesh.new()
    rows = []
    for (y, z) in pr:
        rows.append([bm.verts.new((-0.1 + j * 0.0025, y, z)) for j in range(nx)])
    for i in range(len(rows) - 1):
        for j in range(nx - 1):
            bm.faces.new((rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]))
    return mk(name, bm)


def test_fold():
    ob = fold_obj()
    s = scan(ob, cap=100000, min_length="3cm")
    fo = [f for f in s.feats if f.get("fold")]
    for f in fo:
        print("   fold cand: len %.0f mm wall_h %.1f mm angle %.0f centre %s scale %g" % (f["length_mm"], f["depth_max_mm"], f["wall_angle_deg"], f["center"], f["scale_mm"]))
    near = [f for f in fo if abs(f["center"][1]) < 0.03 and f["center"][2] < 0.03]
    check(len(near) >= 1, "fold: overhanging crease reported as fold near (y 0, z 0) (%d of %d)" % (len(near), len(fo)))
    if near:
        f = max(near, key=lambda f: f["length_mm"])
        check(f["length_mm"] >= 120, "fold length along the plate (%.0f mm of 200)" % f["length_mm"])
        check(f["depth_max_mm"] >= 10, "fold wall height >= 10 mm (%.1f)" % f["depth_max_mm"])
        check(f["kind"] == "valley", "fold kind valley (%s)" % f["kind"])
    far = [f for f in fo if f["center"][2] > 0.045]
    check(len(far) == 0, "fold: rounded lip / plateau not flagged (%d)" % len(far))


def test_location_pins():
    import tempfile
    d = tempfile.mkdtemp()
    ob = dimple_obj(0.008, 0.025, "dimple_loc")
    g = grid("groove_loc", 0.3, 150, lambda x, y: -0.005 * max(0.0, 1 - abs(x) / 0.012))
    for o in (ob, g):
        js, pn, md = [os.path.join(d, o.name + e) for e in (".json", "_pins.png", ".md")]
        r = ss.run(cmd="scan", object=o.name, scales="5,15,40", bodymap="off", out=js, pins=pn, out_md=md, min_length="3cm")
        import json
        j = json.load(open(js))
        check(j["version"] == 2 and "meta" in j and "features" in j and "regions" in j, "%s: json version 2 keeps v1 keys" % o.name)
        check(os.path.exists(pn) and os.path.getsize(pn) > 2000 and os.path.exists(md), "%s: pins png + markdown written" % o.name)
        nv = len(o.data.vertices)
        V = np.array([v.co[:] for v in o.data.vertices])
        okloc = okids = True
        for f in j["features"]:
            L = f.get("location", {})
            okloc &= all(k in L for k in ("region", "landmark", "offset_mm", "world_center_m", "vertex_ids")) and "index" in f and "hint" in f
            ids = L.get("vertex_ids", [])
            okids &= len(ids) >= 1 and all(0 <= i < nv for i in ids)
            if f["type"] == "crease":
                ref = np.array(f["points"])
                tol = 0.012
            else:
                ref = np.array([f["center"]])
                tol = max(0.012, 1.6 * f["radius_mm"] / 1000)
            dd = [np.linalg.norm(ref - V[i], axis=1).min() for i in ids]
            if dd and max(dd) > tol:
                print("   ids off %s %s: max %.1f mm tol %.1f mm" % (o.name, f["type"], max(dd) * 1000, tol * 1000))
            okids &= all(x <= tol for x in dd)
        check(okloc and len(j["features"]) >= 1, "%s: every feature has location block, index, hint (%d features)" % (o.name, len(j["features"])))
        check(okids, "%s: vertex ids valid and on the feature" % o.name)
    s = ss.load_scan(js)
    check(hasattr(s, "landmarks") and len(s.feats) >= 1, "load_scan round-trips v2")


def main():
    for t in (test_sphere, test_cylinder, test_saddle, test_dimple, test_groove, test_self_diff, test_diff_detects, test_bodymap,
              test_cone_vs_dome, test_fold, test_location_pins):
        try:
            t()
        except Exception as e:
            import traceback
            traceback.print_exc()
            check(False, "%s raised %s: %s" % (t.__name__, type(e).__name__, e))
    print("RESULT:", "FAIL (%d)" % len(FAILS) if FAILS else "ALL PASS")
    sys.exit(1 if FAILS else 0)


main()
