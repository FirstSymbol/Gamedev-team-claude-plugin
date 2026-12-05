"""Selftest of the `retopo` grader: three known candidates must be ordered (a) < (b) < (c).

Usage: blender -b --factory-startup --python-exit-code 1 --python selftest_retopo.py
  (a) the raw sculpt decimated to 3000 triangles            -> triangles, no loops
  (b) QuadriFlow via the pack's auto_retopo.py at the budget -> quads, weak loops, random poles
  (c) the clean monkey primitive topology (1 Catmull-Clark level, ~2000 quads) shrinkwrapped onto the sculpt -> loops around
      eyes and mouth (allowed in the selftest only: the grader is run with --allow-primitive)
Candidates are written to out/selftest_retopo/*.blend (object `Retopo`).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import bmesh
from mathutils import Matrix
import artbench_lib as L
import retopo_lib as R
import grade_retopo as G

PACK = os.path.normpath(os.path.join(R.HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
OUT = os.path.join(R.OUT_DIR, "selftest_retopo")


def ctx(ob):
    return bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob], selected_editable_objects=[ob])


def open_sculpt():
    bpy.ops.wm.open_mainfile(filepath=R.SCULPT_BLEND)
    bpy.context.preferences.filepaths.save_version = 0
    return bpy.data.objects["Sculpt"]


def save(name):
    p = os.path.join(OUT, name + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=p)
    return p


def cand_a():
    sc = open_sculpt()
    sc.name = "Retopo"
    m = sc.modifiers.new("dec", 'DECIMATE')
    m.decimate_type = 'COLLAPSE'
    m.ratio = 3000.0 / len(sc.data.loop_triangles or sc.data.polygons)
    with ctx(sc):
        bpy.ops.object.modifier_apply(modifier=m.name)
    return save("a_decimate3000")


def cand_b():
    sys.path.insert(0, PACK)
    import auto_retopo
    # FINDING (Blender 5.2.5): QuadriFlow returns CANCELLED ("needs to be manifold ... consistent") on this head-sized
    # (0.27 m) mesh after voxel remesh although bmesh reports it manifold/consistent; it works if the mesh is scaled x10
    # first (or smoothed). So: try the tool as-is, then the x10 workaround.
    out = None
    for scale in (1.0, 10.0):
        sc = open_sculpt()
        if scale != 1.0:
            sc.data.transform(Matrix.Scale(scale, 4))
        try:
            out = auto_retopo.run(objects=["Sculpt"], method="quadriflow", tris=2 * R.SPEC["budget_faces"],
                                  voxel=0.0, symmetry=False)
            print(f"[b] auto_retopo scale x{scale:g} OK:", json.dumps(out["objects"]))
            break
        except RuntimeError as e:
            print(f"[b] auto_retopo scale x{scale:g} FAILED: {e}")
    if out is None:
        raise RuntimeError("quadriflow failed even scaled")
    low = bpy.data.objects["Sculpt_low"]
    if scale != 1.0:
        low.data.transform(Matrix.Scale(1.0 / scale, 4))
    bpy.data.objects.remove(sc, do_unlink=True)
    low.name = "Retopo"
    return save("b_quadriflow3000")


def cand_c():
    sc = open_sculpt()
    ref = json.load(open(R.REF_JSON))
    ob, _ = R.monkey_object(0, ref["offset"], name="Retopo")
    # the primitive has two open rims per eye (a gap around each eyeball) and a mouth slit: weld them shut so the reference
    # is a closed surface (the sculpt is closed), then one Catmull-Clark level (all quads, loops kept)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bv = [v for v in bm.verts if any(len(e.link_faces) == 1 for e in v.link_edges)]
    bmesh.ops.remove_doubles(bm, verts=bv, dist=0.006)
    left = [e for e in bm.edges if len(e.link_faces) == 1]
    print(f"[c] primitive: boundary edges after weld = {len(left)} (was 42)")
    if left:
        bmesh.ops.holes_fill(bm, edges=left, sides=64)
        print(f"[c] boundary after holes_fill = {sum(1 for e in bm.edges if len(e.link_faces) == 1)}")
    bm.to_mesh(ob.data)
    bm.free()
    m1 = ob.modifiers.new("sub", 'SUBSURF')
    m1.levels = 1
    with ctx(ob):
        bpy.ops.object.modifier_apply(modifier=m1.name)
    for p in ob.data.polygons:
        p.use_smooth = True
    sw = ob.modifiers.new("sw", 'SHRINKWRAP')
    sw.target, sw.wrap_method = sc, 'NEAREST_SURFACEPOINT'
    with ctx(ob):
        bpy.ops.object.modifier_apply(modifier=sw.name)
    bpy.data.objects.remove(sc, do_unlink=True)
    return save("c_monkey_topology_shrinkwrap")


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = {}
    for key, fn, allow in (("a", cand_a, False), ("b", cand_b, False), ("c", cand_c, True)):
        path = fn()
        res = G.grade(path, R.SCULPT_BLEND, R.REF_JSON, allow_primitive=allow)
        with open(os.path.join(OUT, key + ".score.json"), "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2)
        rows[key] = res
        c = res.get("components", {})
        print(f"\n[{key}] total={res.get('total')} scores={res.get('scores')} mult={res.get('multipliers')} err={res.get('error')}")
        print(f"[{key}] faces={c.get('faces')} quads={c.get('quads')} tris={c.get('tris')} quad_ratio={c.get('quad_ratio')} "
              f"p95%={c.get('p95_dist_pct_diag')} poles={c.get('poles_total')} zone_poles={c.get('zone_poles')} "
              f"loops={c.get('loops_per_feature')} sym={c.get('symmetry_share')} boundary={c.get('boundary_edges')} "
              f"dev_p90={c.get('quad_corner_dev_p90_deg')} asp_p90={c.get('quad_aspect_p90')}")
    # anti-cheat checks (must score 0 with an error): the bare primitive, and the sculpt itself
    ref = json.load(open(R.REF_JSON))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    R.monkey_object(0, ref["offset"], name="Retopo")
    p = save("d_primitive")
    rd = G.grade(p, R.SCULPT_BLEND, R.REF_JSON)
    sc = open_sculpt()
    sc.name = "Retopo"
    p = save("e_sculpt_copy")
    re_ = G.grade(p, R.SCULPT_BLEND, R.REF_JSON)
    print(f"\n[d] primitive total={rd.get('total')} err={rd.get('error')}\n[e] sculpt copy total={re_.get('total')} err={re_.get('error')}")
    assert rd["total"] == 0.0 and re_["total"] == 0.0, "anti-cheat rejection failed"
    ta, tb, tc = (rows[k].get("total", 0.0) for k in "abc")
    print(f"\nSELFTEST a={ta} b={tb} c={tc}  ordered(a<b<c)={ta < tb < tc}")
    if not (ta < tb < tc):
        sys.exit(1)


main()
