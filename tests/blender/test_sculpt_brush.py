"""Headless tests for blender-mcp/scripts/sculpt_brush.py.

Run: blender -b --factory-startup -P tests/blender/test_sculpt_brush.py
Exit code 0 = all pass, 1 = failure.
"""
import os
import sys
import traceback

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts")))
import sculpt_brush as sb  # noqa: E402


def make_sphere(name="S", noise=0.0):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1.0)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if noise:
        rng = np.random.default_rng(1)
        co = get_co(ob)
        co = co * (1 + rng.normal(0, noise, (len(co), 1)))
        set_co(ob, co)
    return ob


def get_co(ob):
    a = np.empty(len(ob.data.vertices) * 3)
    ob.data.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def set_co(ob, co):
    ob.data.vertices.foreach_set("co", co.ravel())
    ob.data.update()


def stroke(brush, pt, **kw):
    d = {"brush": brush, "points": [list(pt)], "radius": 0.4, "strength": 0.8}
    d.update(kw)
    return d


def sculpt(ob, strokes, **kw):
    return sb.run(objects=[ob.name], strokes=strokes, **kw)


def volume(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    v = bm.calc_volume(signed=True)
    bm.free()
    return v


FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)
    else:
        print("ok  :", msg)


def test_draw():
    ob = make_sphere()
    a = get_co(ob)
    sculpt(ob, [stroke("draw", (0, -1, 0))])
    b = get_co(ob)
    r0, r1 = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    i = int(np.argmin(np.linalg.norm(a - np.array([0, -1, 0]), axis=1)))
    check(r1[i] > r0[i] + 1e-3, "draw raises along normal at centre")
    check(abs(r1[np.linalg.norm(a - [0, -1, 0], axis=1) > 0.5] - r0[np.linalg.norm(a - [0, -1, 0], axis=1) > 0.5]).max() < 1e-9,
          "draw leaves verts outside radius untouched")
    ob2 = make_sphere("S2")
    sculpt(ob2, [stroke("draw", (0, -1, 0), strength=-0.8)])
    check(np.linalg.norm(get_co(ob2)[i]) < r0[i] - 1e-3, "draw negative strength digs in")


def test_inflate():
    ob = make_sphere()
    v0 = volume(ob)
    sculpt(ob, [stroke("inflate", (0, -1, 0), radius=0.6)])
    check(volume(ob) > v0 + 1e-3, "inflate grows volume")


def test_smooth():
    ob = make_sphere(noise=0.03)
    co = get_co(ob)
    near = np.linalg.norm(co - [0, -1, 0], axis=1) < 0.3

    def var(c):
        return np.var(np.linalg.norm(c[near], axis=1))
    v0 = var(co)
    sculpt(ob, [stroke("smooth", (0, -1, 0), radius=0.5, strength=1.0)])
    check(var(get_co(ob)) < v0 * 0.7, "smooth reduces radial variance")


def test_flatten():
    ob = make_sphere()
    a = get_co(ob)
    c = np.array([0, -1.0, 0])
    near = np.linalg.norm(a - c, axis=1) < 0.3
    n = np.array([0, -1.0, 0])

    def spread(co):
        return np.std((co[near] - co[near].mean(axis=0)) @ n)
    s0 = spread(a)
    sculpt(ob, [stroke("flatten", c, radius=0.5, strength=1.0)])
    check(spread(get_co(ob)) < s0 * 0.7, "flatten reduces distance to plane")


def test_crease():
    ob = make_sphere()
    a = get_co(ob)
    c = np.array([0, -1.0, 0])
    sel = (np.linalg.norm(a - c, axis=1) < 0.35) & (np.linalg.norm(a - c, axis=1) > 0.05)
    d0 = np.linalg.norm(a[sel] - c, axis=1).mean()
    sculpt(ob, [stroke("crease", c, radius=0.4, strength=1.0, pinch=1.0)])
    b = get_co(ob)
    check(np.linalg.norm(b[sel] - c, axis=1).mean() < d0 - 1e-3, "crease pulls verts toward the line (narrows)")
    i = int(np.argmin(np.linalg.norm(a - c, axis=1)))
    check(np.linalg.norm(b[i]) < np.linalg.norm(a[i]) - 1e-3, "crease cuts into surface")


def test_grab():
    ob = make_sphere()
    a = get_co(ob)
    c = np.array([0, -1.0, 0])
    i = int(np.argmin(np.linalg.norm(a - c, axis=1)))
    vec = np.array([0.0, -0.2, 0.05])
    sculpt(ob, [stroke("grab", c, radius=0.5, strength=1.0, grab_vector=list(vec))])
    d = get_co(ob)[i] - a[i]
    check(np.linalg.norm(d - vec) < 0.01, f"grab moves centre vertex by ~vector (err {np.linalg.norm(d - vec):.4f})")


def test_symmetry():
    ob = make_sphere()
    a = get_co(ob)
    sculpt(ob, [stroke("draw", (0.55, -0.7, 0.3), radius=0.35), stroke("smooth", (0.3, -0.9, 0.0), radius=0.3)],
           symmetry="X")
    b = get_co(ob)
    kd = KDTree(len(a))
    for i, p in enumerate(a):
        kd.insert(Vector(p), i)
    kd.balance()
    err = 0.0
    for i, p in enumerate(a):
        _, j, _ = kd.find(Vector((-p[0], p[1], p[2])))
        err = max(err, abs(b[j][0] + b[i][0]), abs(b[j][1] - b[i][1]), abs(b[j][2] - b[i][2]))
    check(err < 1e-5, f"symmetry X mirror max error {err:.2e} < 1e-5")
    check(np.abs(b - a).max() > 1e-3, "symmetry strokes actually moved verts")


def test_mask():
    ob = make_sphere()
    a = get_co(ob)
    vg = ob.vertex_groups.new(name="M")
    vg.add([int(i) for i in np.where(a[:, 0] > 0)[0]], 1.0, "REPLACE")
    sculpt(ob, [stroke("draw", (0, -1, 0), radius=0.6, strength=1.0), stroke("inflate", (0, -1, 0), radius=0.6)],
           mask_group="M")
    b = get_co(ob)
    left = a[:, 0] <= 0
    check(np.abs(b[left] - a[left]).max() == 0.0, "masked-out verts unmoved")
    check(np.abs(b[~left] - a[~left]).max() > 1e-3, "in-mask verts moved")


def test_determinism_and_integrity():
    res = []
    for k in range(2):
        ob = make_sphere(f"D{k}", noise=0.02)
        strokes = [stroke("draw", (0, -1, 0)), stroke("crease", (0.4, -0.9, 0.2), strength=0.6),
                   stroke("clay", (-0.3, -0.9, 0.3)), stroke("pinch", (0.1, -1, 0.1)),
                   {"brush": "smooth", "points": [[-0.5, -0.8, 0], [0.5, -0.8, 0.3]], "radius": 0.3, "strength": 0.7}]
        out = sculpt(ob, strokes, symmetry="X")
        res.append((get_co(ob), out))
    check(np.array_equal(res[0][0], res[1][0]), "two runs give identical vertex positions")
    co, out = res[0]
    check(bool(np.all(np.isfinite(co))), "no NaN/inf")
    o = out["objects"]["D0"]
    check(o["non_manifold_before"] == o["non_manifold_after"], "non-manifold count unchanged")
    check(all(s["dabs"] > 0 and s["verts_touched"] > 0 for s in o["strokes"]), "stats report dabs and touched verts")


def main():
    for t in (test_draw, test_inflate, test_smooth, test_flatten, test_crease, test_grab, test_symmetry,
              test_mask, test_determinism_and_integrity):
        try:
            t()
        except Exception:
            traceback.print_exc()
            FAILS.append(f"{t.__name__} raised")
    print("RESULT:", "FAIL" if FAILS else "PASS", FAILS)
    sys.stdout.flush()
    sys.exit(1 if FAILS else 0)


main()
