"""Headless tests for blender-mcp/scripts/polymodel.py: every op, determinism, 3 cookbook recipes, demo render.

Run: blender -b --factory-startup -P tests/blender/test_polymodel.py
Exit code 0 = all pass, 1 = failure. Env POLYMODEL_DEMO overrides the preview PNG path.
"""
import math
import os
import sys
import traceback

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts")))
import polymodel as pm  # noqa: E402

DEMO = os.environ.get("POLYMODEL_DEMO", "C:/Users/first/AppData/Local/Temp/claude/a1203fbd1c1adff6/"
                      "d37f3d9d-fa23-4200-8a7c-364c08438ec3/scratchpad/polymodel_demo.png")
TESTS = []


def test(f):
    TESTS.append(f)
    return f


def ok(cond, msg):
    if not cond:
        raise AssertionError(msg)


def close(a, b, tol=1e-4):
    return abs(a - b) <= tol


def good(bm, msg=""):
    r = pm.report(bm)
    ok(r["non_manifold"] == 0 and r["loose_verts"] == 0 and r["loose_edges"] == 0, f"not manifold {msg}: {r}")
    ok(r["volume"] > 0, f"normals inward {msg}: {r}")
    return r


def cube1():
    bm = pm.new_bm()
    pm.cube(bm, 1.0)
    pm._lookup(bm)
    return bm


def vertical_edge(bm):
    return next(e for e in bm.edges if close(e.verts[0].co.x, e.verts[1].co.x) and close(e.verts[0].co.y, e.verts[1].co.y))


def sig(bm):
    """Order-independent exact signature of a mesh (sorted rounded verts + face vert sets)."""
    vs = sorted(tuple(round(c, 5) for c in v.co) for v in bm.verts)
    fs = sorted(tuple(sorted(tuple(round(c, 5) for c in v.co) for v in f.verts)) for f in bm.faces)
    return vs, fs


# ------------------------------------------------------------------ selection
@test
def t_selection():
    bm = cube1()
    top = pm.sel_faces(bm, normal=(0, 0, 1))
    ok(len(top.faces) == 1 and len(top.edges) == 4 and len(top.verts) == 4, "sel_faces top")
    ok(len(pm.sel_faces(bm, where=lambda c: c.z > 0).faces) == 1, "where")
    ok(len(pm.sel_faces(bm, region=((-1, -1, -1), (1, 1, 0.1))).faces) == 5, "region")
    ok(len(pm.sel_edges_by_angle(bm, 80).edges) == 12, "edges by angle")
    ok(len(pm.sel_edges_by_angle(bm, 95).edges) == 0, "edges by angle upper")
    e = vertical_edge(bm)
    ok(len(pm.edge_loop(bm, e).edges) == 4 or len(pm.edge_loop(bm, e).edges) >= 1, "loop")
    pm.loop_cut(bm, e, cuts=1)
    pm._lookup(bm)
    e2 = next(x for x in bm.edges if close(x.verts[0].co.z, 0.0) and close(x.verts[1].co.z, 0.0))
    ok(len(pm.edge_loop(bm, e2).edges) == 4, "edge_loop around the belt")
    ring = pm.edge_ring(bm, vertical_edge(bm))
    ok(len(ring.edges) >= 4, f"edge_ring {len(ring.edges)}")
    bm2 = cube1()
    pm.delete(bm2, pm.sel_faces(bm2, normal=(0, 0, 1)), "FACES_ONLY")
    loops = pm.boundary_loops(bm2)
    ok(len(loops) == 1 and len(loops[0].edges) == 4, "boundary loop of open cube")
    side = pm.sel_faces(bm2, normal=(1, 0, 0))
    g = pm.grow(bm2, side)
    ok(len(g.faces) == 4, f"grow {len(g.faces)}")
    ok(len(pm.shrink(bm2, g).faces) <= len(g.faces), "shrink")
    ok(len(pm.sel_verts(bm2, region=((-1, -1, 0.1), (1, 1, 1))).verts) == 4, "sel_verts")
    ob = bpy.data.objects.new("G", bpy.data.meshes.new("G"))
    bm3 = cube1()
    bm3.to_mesh(ob.data)
    vg = ob.vertex_groups.new(name="g")
    vg.add([0, 1], 1.0, "REPLACE")
    bm4 = pm.obj_bm(ob)
    ok(len(pm.sel_group(bm4, ob, "g").verts) == 2, "sel_group")


# ------------------------------------------------------------------ face ops
@test
def t_extrude():
    bm = cube1()
    r = pm.extrude_faces(bm, pm.sel_faces(bm, normal=(0, 0, 1)).faces, offset=0.5)
    rep = good(bm, "extrude")
    ok(len(r.faces) == 1 and len(r.side) == 4 and rep["faces"] == 10, f"extrude counts {rep} {r.faces} {r.side}")
    ok(close(rep["volume"], 1.5), f"extrude volume {rep['volume']}")
    ok(close(r.faces[0].calc_center_median().z, 1.0), "cap moved")
    bm = cube1()
    r = pm.extrude_faces(bm, pm.sel_faces(bm, normal=(0, 0, 1)).faces, offset=-0.3)  # cut inwards
    ok(close(good(bm)["volume"], 0.7), "negative extrude")
    bm = cube1()
    r = pm.extrude_faces(bm, pm.sel_faces(bm, where=lambda c: abs(c.z) < 0.1).faces, offset=0.3, individual=True)
    good(bm, "individual")
    ok(len(r.faces) == 4, "individual caps")
    bm = cube1()
    pm.extrude_faces(bm, pm.sel_faces(bm, normal=(0, 0, 1)).faces, vector=(0.5, 0, 0.5), scale=0.5)
    good(bm, "vector+scale")
    bm = pm.new_bm()
    pm.grid(bm, 2, 2, 1.0)
    be = [e for e in bm.edges if e.is_boundary and e.verts[0].co.y < -0.9 and e.verts[1].co.y < -0.9]
    r = pm.extrude_edges(bm, be, vector=(0, -1, 0))
    ok(len(r.faces) == len(be), "extrude_edges walls")


@test
def t_inset():
    bm = cube1()
    r = pm.inset(bm, pm.sel_faces(bm, normal=(0, 0, 1)).faces, thickness=0.1, depth=0.05)
    rep = good(bm, "inset")
    ok(len(r.rim) == 4 and rep["faces"] == 10, f"inset counts {rep}")
    ok(close(r.faces[0].calc_center_median().z, 0.55), "inset depth raises")
    bm = cube1()
    r = pm.inset(bm, pm.sel_faces(bm).faces, thickness=0.08, individual=True)
    ok(good(bm)["faces"] == 6 * 5, "individual inset")


@test
def t_poke_solidify_tris():
    bm = cube1()
    r = pm.poke(bm, pm.sel_faces(bm, normal=(0, 0, 1)).faces, offset=0.1)
    ok(len(r.faces) == 4 and len(r.verts) == 1, "poke")
    good(bm, "poke")
    bm = pm.new_bm()
    pm.grid(bm, 3, 3, 1.0)
    r = pm.solidify(bm, list(bm.faces), 0.1)
    rep = pm.report(bm)
    ok(rep["non_manifold"] == 0 and abs(rep["volume"]) > 0.1, f"solidify {rep}")
    bm = cube1()
    pm.triangulate(bm)
    ok(pm.report(bm)["tris"] == 12, "triangulate")
    pm.to_quads(bm)
    ok(pm.report(bm)["quads"] == 6, "to_quads")
    good(bm)


# ------------------------------------------------------------------ edge / vertex ops
@test
def t_bevel():
    bm = cube1()
    r = pm.bevel_edges(bm, pm.sel_edges_by_angle(bm, 80).edges, width=0.1, segments=3)
    rep = good(bm, "bevel")
    ok(rep["faces"] >= 6 + 12 * 3 + 8 and rep["volume"] < 1.0 and len(r.faces) >= 36, f"bevel counts {rep}")
    bm = cube1()
    pm.bevel_verts(bm, list(bm.verts), width=0.1)
    ok(good(bm)["faces"] == 6 + 8, "bevel_verts")
    bm = cube1()
    pm.bevel_edges(bm, list(bm.edges), width=2.0, clamp=True)  # clamp keeps it sane
    ok(pm.report(bm)["non_manifold"] == 0, "bevel clamp")


@test
def t_loop_cut_slide():
    bm = cube1()
    r = pm.loop_cut(bm, vertical_edge(bm), cuts=1)
    rep = good(bm, "loop_cut")
    ok(rep["faces"] == 10 and len(r.edges) == 4, f"loop_cut {rep} {r}")
    bm = cube1()
    r = pm.loop_cut(bm, vertical_edge(bm), cuts=3)
    ok(good(bm)["faces"] == 6 + 4 * 3, "3 cuts")
    bm = cube1()
    pm.loop_cut(bm, vertical_edge(bm), cuts=1, slide=0.5)
    zs = sorted({round(v.co.z, 4) for v in bm.verts})
    ok(len(zs) == 3 and not close(zs[1], 0.0, 0.01), f"slide moved off centre {zs}")
    bm = cube1()
    r = pm.loop_cut(bm, vertical_edge(bm), cuts=1)
    pm.edge_slide(bm, r.edges, factor=0.5, toward=(0, 0, 1))
    ok(close(max(v.co.z for v in r.verts if v.is_valid), 0.25, 1e-3), f"edge_slide {[round(v.co.z, 3) for v in r.verts]}")
    good(bm)


@test
def t_knife_dissolve():
    bm = cube1()
    r = pm.knife_plane(bm, (0, 0, 0), (0, 0, 1))
    rep = good(bm, "knife")
    ok(rep["faces"] == 10 and len(r.cut) == 4, f"knife {rep} {len(r.cut)}")
    pm.dissolve_edges(bm, r.cut)
    ok(good(bm)["faces"] == 6, "dissolve_edges restores cube")
    bm = cube1()
    pm.subdivide(bm, cuts=1)
    ok(good(bm)["faces"] == 24, "subdivide")
    pm.dissolve_limited(bm, 5.0)
    ok(good(bm)["faces"] == 6, "dissolve_limited")
    bm = cube1()
    pm.subdivide(bm, cuts=1)
    v = next(v for v in bm.verts if close(v.co.x, 0) and close(v.co.y, 0) and close(v.co.z, 0.5))
    pm.dissolve_verts(bm, [v])
    ok(good(bm, "dissolve_verts")["faces"] == 21, "dissolve_verts merges the 4 faces around it")
    bm = cube1()
    pm.knife_plane(bm, (0, 0, 0), (0, 0, 1), clear="outer")
    ok(max(v.co.z for v in bm.verts) <= 1e-4 or min(v.co.z for v in bm.verts) >= -1e-4, "knife clear one side")


@test
def t_merge_array_mark_normals():
    bm = cube1()
    pm.cube(bm, 1.0)
    ok(pm.merge_by_distance(bm, dist=1e-4) == 8, "merge_by_distance overlapped cubes")
    bm = cube1()
    pm.array(bm, pm.sel_all(bm, "faces"), count=3, offset=(2, 0, 0))
    ok(len(bm.verts) == 24 and len(bm.faces) == 18, "array")
    bm = cube1()
    pm.recalc_normals(bm, outward=False)
    ok(pm.report(bm)["volume"] < 0, "reverse")
    pm.recalc_normals(bm)
    ok(pm.report(bm)["volume"] > 0, "recalc outward")
    bm = cube1()
    pm.mark(bm, bm.edges, sharp=True, seam=True, crease=1.0, bevel_weight=0.5)
    cl = bm.edges.layers.float.get("crease_edge")
    ok(all(e[cl] == 1.0 and not e.smooth and e.seam for e in bm.edges), "mark")
    pm.transform(bm, list(bm.verts), scale=2.0, move=(0, 0, 1))
    ok(close(max(v.co.z for v in bm.verts), 2.0), "transform")


@test
def t_spin_screw():
    bm = pm.new_bm()
    pts = [(0, 0, 0), (0.5, 0, 0), (0.5, 0, 1), (0, 0, 1)]
    vs = [bm.verts.new(p) for p in pts]
    es = [bm.edges.new((vs[i], vs[i + 1])) for i in range(3)]
    r = pm.spin(bm, es, axis=(0, 0, 1), angle_deg=360, steps=16)
    pm.recalc_normals(bm)
    rep = good(bm, "spin")
    ok(close(rep["volume"], math.pi * 0.25 * 1.0, 0.05), f"cylinder volume {rep['volume']}")
    bm = pm.new_bm()
    a = bm.verts.new((0.5, 0, 0))
    b = bm.verts.new((0.7, 0, 0))
    e = bm.edges.new((a, b))
    pm.screw(bm, [e], turns=2, height=1.0, steps=12)
    ok(max(v.co.z for v in bm.verts) > 0.99 and len(bm.faces) == 24, f"screw {len(bm.faces)}")


# ------------------------------------------------------------------ fills / bridge / symmetry
@test
def t_fills_bridge():
    bm = pm.new_bm()
    top = pm.cylinder(bm, 0.5, 1.0, 16)
    cap = pm.sel_faces(bm, normal=(0, 0, 1))
    pm.delete(bm, cap, "FACES_ONLY")
    loop = pm.boundary_loops(bm)[0]
    r = pm.grid_fill(bm, loop)
    ok(len(r.faces) > 4 and all(len(f.verts) == 4 for f in r.faces), f"grid_fill {len(r.faces)}")
    pm.recalc_normals(bm)
    good(bm, "grid_fill")
    bm = pm.new_bm()
    pm.cylinder(bm, 0.5, 1.0, 15)
    pm.delete(bm, pm.sel_faces(bm, normal=(0, 0, 1)), "FACES_ONLY")
    try:
        pm.grid_fill(bm, pm.boundary_loops(bm)[0])
        ok(False, "odd loop must raise")
    except ValueError:
        pass
    bm = cube1()
    pm.delete(bm, pm.sel_faces(bm, normal=(0, 0, 1)), "FACES_ONLY")
    ok(len(pm.fill_holes(bm, sides=4).faces) == 1, "fill_holes")
    good(bm)
    bm = pm.new_bm()
    pm.cylinder(bm, 0.5, 1.0, 12)
    pm.delete(bm, pm.sel_faces(bm, normal=(0, 0, 1)), "FACES_ONLY")
    r = pm.fill(bm, pm.boundary_loops(bm)[0])
    ok(len(r.faces) == 1 and len(r.faces[0].verts) == 12, "fill ngon")
    # bridge two stacked rings (circle -> circle) with cuts
    bm = pm.new_bm()
    a = pm.circle(bm, 0.5, 8, (0, 0, 0))
    b = pm.circle(bm, 0.5, 8, (0, 0, 1))
    r = pm.bridge(bm, a, b, cuts=2)
    ok(len(r.faces) == 8 * 3, f"bridge cuts {len(r.faces)}")
    ok(pm.report(bm)["boundary"] == 16, "bridge leaves two open rims")


@test
def t_split_symmetrize():
    bm = cube1()
    pm.split(bm, list(bm.edges)[:2])
    rep = pm.report(bm)
    ok(rep["boundary"] >= 4, f"split opens the seam {rep}")
    bm = pm.new_bm()
    pm.cube(bm, (2, 1, 1), center=(0.0, 0, 0))
    pm.knife_plane(bm, (0, 0, 0), (1, 0, 0), clear="inner")
    kept = [v.co.x for v in bm.verts]
    pm.symmetrize(bm, "X", positive=(max(kept) > 0.5))
    pm.recalc_normals(bm)
    rep = good(bm, "symmetrize")
    ok(close(rep["volume"], 2.0, 0.01) and close(max(v.co.x for v in bm.verts), 1.0)
       and close(min(v.co.x for v in bm.verts), -1.0), f"symmetrize {rep}")


# ------------------------------------------------------------------ recipes
def recipe_panel():
    bm = pm.new_bm()
    pm.cube(bm, (2.0, 1.0, 0.1))
    for x in (-0.6, -0.3, 0.0, 0.3, 0.6):          # cut strips on the face for vent slots
        pm.knife_plane(bm, (x, 0, 0), (1, 0, 0))
    pm._lookup(bm)
    top = pm.sel_faces(bm, normal=(0, 0, 1))
    vent = pm.sel_faces(bm, normal=(0, 0, 1), region=((-1.0, -0.5, 0.0), (1.0, 0.5, 1.0)),
                        where=lambda c: abs(c.x) < 0.75 and c.x > -0.75 and round(c.x / 0.3 + 0.5) % 2 == 0)
    slots = pm.inset(bm, vent.faces, thickness=0.03, individual=True)
    pm.extrude_faces(bm, slots.faces, offset=-0.04, individual=True)
    pm.bevel_edges(bm, pm.sel_edges_by_angle(bm, 60).edges, width=0.008, segments=2)
    for sx in (-0.9, 0.9):                           # bolts on the corners
        for sy in (-0.4, 0.4):
            b = pm.cylinder(bm, 0.05, 0.04, 8, center=(sx, sy, 0.06))
            pm.bevel_edges(bm, [e for e in bm.edges if e.is_valid and all(abs(v.co.x - sx) < 0.06 and abs(v.co.y - sy) < 0.06
                                                                          and v.co.z > 0.075 for v in e.verts)],
                           width=0.01, segments=2)
    pm.recalc_normals(bm)
    return bm


def recipe_mug():
    bm = pm.new_bm()
    pts = [(0, 0, 0), (0.4, 0, 0), (0.4, 0, 0.8), (0.36, 0, 0.8), (0.36, 0, 0.06), (0, 0, 0.06)]
    vs = [bm.verts.new(p) for p in pts]
    es = [bm.edges.new((vs[i], vs[i + 1])) for i in range(len(vs) - 1)]
    pm.spin(bm, es, axis=(0, 0, 1), steps=24)
    pm.recalc_normals(bm)
    for z in (0.25, 0.55):
        pm.knife_plane(bm, (0, 0, z), (0, 0, 1))
    pm._lookup(bm)
    stubs = []
    for z0, z1 in ((0.58, 0.78), (0.03, 0.22)):
        f = pm.sel_faces(bm, normal=(1, 0, 0), angle=25, region=((0.3, -0.1, z0), (0.5, 0.1, z1)))
        ex = pm.extrude_faces(bm, f.faces, offset=0.12)
        stubs.append(ex.faces)
    pm.delete(bm, [f for fs in stubs for f in fs], "FACES")   # FACES also drops the wire edge left between the two caps
    loops = pm.boundary_loops(bm)
    loops = [lp for lp in loops if len(lp.edges) == 6]
    top, bot = sorted(loops, key=lambda g: -pm._key(g.edges[0])[0])
    pm.bridge(bm, bot, top, cuts=4)
    mid = pm.sel_verts(bm, where=lambda c: c.x > 0.45 and 0.25 < c.z < 0.6)
    pm.transform(bm, mid.verts, move=(0.12, 0, 0), pivot=(0, 0, 0))
    pm.recalc_normals(bm)
    return bm


def recipe_chair():
    bm = pm.new_bm()
    pm.cube(bm, (0.5, 0.5, 0.06), center=(0, 0, 0.45))
    for t in (-0.15, 0.15):
        pm.knife_plane(bm, (t, 0, 0), (1, 0, 0))
        pm.knife_plane(bm, (0, t, 0), (0, 1, 0))
    pm._lookup(bm)
    legs = pm.sel_faces(bm, normal=(0, 0, -1), where=lambda c: abs(c.x) > 0.15 and abs(c.y) > 0.15)
    pm.extrude_faces(bm, legs.faces, offset=0.42, individual=True)
    back = pm.sel_faces(bm, normal=(0, 0, 1), where=lambda c: c.y > 0.15)
    pm.extrude_faces(bm, back.faces, offset=0.45)
    pm.dissolve_limited(bm, 1.0)
    pm.bevel_edges(bm, pm.sel_edges_by_angle(bm, 50).edges, width=0.008, segments=2)
    pm.recalc_normals(bm)
    return bm


RECIPES = {"panel": recipe_panel, "mug": recipe_mug, "chair": recipe_chair}


@test
def t_recipes_manifold_deterministic():
    for name, fn in RECIPES.items():
        a, b = fn(), fn()
        rep = good(a, name)
        ok(sig(a) == sig(b), f"{name} is not deterministic")
        ok(rep["faces"] > 40, f"{name} too simple {rep}")
        print(f"  recipe {name}: {rep}")


@test
def t_cli_steps():
    steps = [
        {"op": "cube", "size": 1.0},
        {"op": "extrude_faces", "on": {"faces": {"normal": [0, 0, 1]}}, "offset": 0.5, "as": "tower"},
        {"op": "inset", "on": "tower", "thickness": 0.1, "depth": -0.05},
        {"op": "bevel_edges", "on": {"edges": {"min_deg": 60}}, "width": 0.02, "segments": 2},
        {"op": "recalc_normals"},
        {"op": "report"},
    ]
    out = pm.run(steps=steps, new="StepsTest")
    rep = out["report"]
    ok(rep["non_manifold"] == 0 and rep["volume"] > 1.0, f"cli steps {rep}")
    out2 = pm.run(steps=steps, new="StepsTest2")
    ok(out["report"] == out2["report"], "cli deterministic")
    bm = pm.new_bm()
    pm.cube(bm)
    pm._lookup(bm)
    out3 = pm.run_steps(bm, [{"op": "loop_cut", "edge": vertical_edge(bm).index, "cuts": 2}])
    ok(out3["report"]["faces"] == 6 + 4 * 2, "loop_cut step")


# ------------------------------------------------------------------ demo render
def render_demo():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    colors = {"panel": (0.55, 0.62, 0.7, 1), "mug": (0.85, 0.35, 0.25, 1), "chair": (0.75, 0.6, 0.35, 1)}
    xs = {"panel": -2.7, "mug": 0.0, "chair": 2.2}
    for name, fn in RECIPES.items():
        me = bpy.data.meshes.new(name)
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        pm.bm_to_obj(fn(), ob)
        ob.location = (xs[name], 0, 0.5 if name == "panel" else 0)
        ob.color = colors[name]
        for p in me.polygons:
            p.use_smooth = False
    sc = bpy.context.scene
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 8.6
    cam.location = (0.6, -5.0, 5.0)
    cam.rotation_euler = (Vector((-0.6, 5.0, -4.4)).to_track_quat("-Z", "Y")).to_euler()
    sc.camera = cam
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_x, sc.render.resolution_y = 1200, 400
    sc.render.resolution_percentage = 100
    sh = sc.display.shading
    sh.light, sh.color_type, sh.show_cavity = "STUDIO", "OBJECT", True
    sc.display.render_aa = "8"
    sc.world = bpy.data.worlds.new("W")
    sc.world.color = (0.18, 0.2, 0.24)
    sc.render.filepath = DEMO
    os.makedirs(os.path.dirname(DEMO), exist_ok=True)
    bpy.ops.render.render(write_still=True)
    ok(os.path.exists(DEMO) and os.path.getsize(DEMO) > 2000, "demo png written")
    print("  demo:", DEMO)


def main():
    fails = 0
    for t in TESTS:
        try:
            t()
            print("PASS", t.__name__)
        except Exception:
            fails += 1
            print("FAIL", t.__name__)
            traceback.print_exc()
    try:
        render_demo()
    except Exception:
        fails += 1
        print("FAIL render_demo")
        traceback.print_exc()
    print(f"{len(TESTS) + 1 - fails}/{len(TESTS) + 1} passed")
    sys.exit(1 if fails else 0)


main()
