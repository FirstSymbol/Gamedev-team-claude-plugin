"""Executes EVERY ```python block of references/modifier-cookbook.md headless and checks the result.

Run: blender -b --factory-startup -P tests/blender/test_modifier_recipes.py
Exit code 0 = all pass, 1 = failure. Catches API drift (renamed props/enums) on Blender upgrades.
Block header: `# recipe: <id> | input: <kind>`; the snippet gets `bpy.context.active_object` = input mesh.
"""
import math
import os
import re
import sys
import traceback

import bmesh
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp"))
COOKBOOK = os.path.join(SK, "references", "modifier-cookbook.md")
sys.path.insert(0, os.path.join(SK, "scripts"))


# ---------------------------------------------------------------- inputs
def _obj(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    return ob


def _cube(sx=1.0, sy=1.0, sz=1.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    return bm


def make_input(kind):
    if kind == "profile":
        bm = bmesh.new()
        pts = [(0, 0, 0), (0.6, 0, 0.1), (0.8, 0, 0.5), (0.4, 0, 0.9), (0, 0, 1.0)]
        vs = [bm.verts.new(p) for p in pts]
        for a, b in zip(vs, vs[1:]):
            bm.edges.new((a, b))
        return _obj("Src", bm)
    if kind == "halfbox":
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.translate(bm, vec=(0.5, 0, 0), verts=bm.verts)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().x < 0.01], context='FACES_ONLY')
        return _obj("Src", bm)
    if kind == "sheet":
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=8, y_segments=8, size=1.0)
        return _obj("Src", bm)
    if kind == "link":
        bm = _cube(0.5, 0.15, 0.15)
        bmesh.ops.translate(bm, vec=(0.5, 0, 0), verts=bm.verts)   # origin at the start, length along +X
        return _obj("Src", bm)
    if kind == "cube":
        return _obj("Src", _cube())
    if kind == "ico":
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
        return _obj("Src", bm)
    if kind == "tallbox":
        bm = _cube(0.25, 0.25, 1.0)
        bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=7, use_grid_fill=True)
        return _obj("Src", bm)
    if kind == "dupcube":
        bm = _cube()
        bmesh.ops.duplicate(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces))
        return _obj("Src", bm)
    raise ValueError(kind)


# ---------------------------------------------------------------- evaluation
def evaluate(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bm = bmesh.new()
    bm.from_mesh(me)
    ev = {
        "nv": len(bm.verts), "ne": len(bm.edges), "nf": len(bm.faces),
        "open_edges": sum(1 for e in bm.edges if len(e.link_faces) != 2),
        "tris": sum(1 for f in bm.faces if len(f.verts) == 3),
        "co": [v.co.copy() for v in bm.verts],
    }
    xs, ys, zs = ([c[i] for c in ev["co"]] for i in range(3))
    ev["bb"] = ((min(xs), max(xs)), (min(ys), max(ys)), (min(zs), max(zs)))
    ev["rad"] = [c.length for c in ev["co"]]
    bm.free()
    bpy.data.meshes.remove(me)
    return ev


def baseline(ob):
    return evaluate_without_mods(ob)


def evaluate_without_mods(ob):
    mods = [(m, m.show_viewport) for m in ob.modifiers]
    for m, _ in mods:
        m.show_viewport = False
    ev = evaluate(ob)
    for m, v in mods:
        m.show_viewport = v
    return ev


def ext(ev, axis):
    lo, hi = ev["bb"][axis]
    return hi - lo


# ---------------------------------------------------------------- per-recipe asserts: f(ev, base, ns) -> None (assert)
def A(c, msg):
    if not c:
        raise AssertionError(msg)


CHECKS = {
    "lathe": lambda e, b, ns: (A(e["nf"] >= 5 * 24 - 24, f"faces {e['nf']}"), A(e["open_edges"] == 0, f"open edges {e['open_edges']}"),
                              A(abs(ext(e, 2) - 1.0) < 1e-3, "height"), A(ext(e, 0) > 1.5, "radius")),
    "organic": lambda e, b, ns: (A(e["nv"] > 300, f"verts {e['nv']}"), A(e["open_edges"] == 0, f"open edges {e['open_edges']}"),
                                 A(e["bb"][0][0] < -0.3 and e["bb"][0][1] > 0.3, "not mirrored")),
    "shell": lambda e, b, ns: (A(e["nv"] == 2 * b["nv"], f"verts {e['nv']} vs {b['nv']}"), A(e["open_edges"] == 0, "not closed"),
                               A(abs(ext(e, 2) - 0.03) < 1e-4, f"thickness {ext(e, 2)}")),
    "chain": lambda e, b, ns: (A(e["nv"] > 4 * b["nv"], f"verts {e['nv']}"), A(ext(e, 1) > 0.3, "curve did not bend the chain"),
                               A(e["bb"][0][1] > 4.5, f"chain too short {e['bb'][0]}")),
    "fence": lambda e, b, ns: (A(e["nv"] >= 3 * b["nv"] - 8, f"verts {e['nv']}"), A(abs(ext(e, 0) - 4.0) < 0.01, f"length {ext(e, 0)}")),
    "hardsurface": lambda e, b, ns: (A(e["nv"] > 60, f"verts {e['nv']}"), A(e["open_edges"] == 0, f"open edges {e['open_edges']}")),
    "rock": lambda e, b, ns: (A(e["nv"] > 100, f"verts {e['nv']}"), A(max(e["rad"]) - min(e["rad"]) > 0.15, "no breakup"),
                              A(e["open_edges"] == 0, "not closed")),
    "retopo": lambda e, b, ns: A(max(abs((ns["ob"].matrix_world @ c).length - 1.0) for c in e["co"]) < 0.01, "not on the target surface"),
    "retopo_project": lambda e, b, ns: (A(max(c.z for c in e["co"]) < 1.01, f"not projected: max z {max(c.z for c in e['co'])}"),
                                        A(e["nv"] == b["nv"], "topology changed")),
    "multires": lambda e, b, ns: A(e["nf"] == 6 * 4 ** 3, f"faces {e['nf']}"),
    "multires_reshape": lambda e, b, ns: A(e["nf"] == 6 * 4 ** 2 and e["bb"][2][1] > 0.95, f"reshape failed: faces {e['nf']} z {e['bb'][2]}"),
    "bend": lambda e, b, ns: A(ext(e, 2) < ext(b, 2) - 0.05 or ext(e, 0) > ext(b, 0) + 0.05 or ext(e, 1) > ext(b, 1) + 0.05, f"unchanged {e['bb']}"),
    "lattice": lambda e, b, ns: A(e["bb"][0][1] > b["bb"][0][1] + 0.08, f"no warp {e['bb']}"),
    "scatter": lambda e, b, ns: A(e["nv"] > b["nv"] + 20 * 10, f"verts {e['nv']} vs {b['nv']}"),
    "weld": lambda e, b, ns: A(b["nv"] == 16 and e["nv"] == 8, f"verts {b['nv']} -> {e['nv']}"),
    "planar": lambda e, b, ns: A(e["nv"] < b["nv"] and e["nv"] >= 8, f"verts {b['nv']} -> {e['nv']}"),
    "collapse": lambda e, b, ns: A(0.2 * b["nf"] < e["nf"] < 0.4 * b["nf"], f"faces {b['nf']} -> {e['nf']}"),
    "triangulate": lambda e, b, ns: A(e["tris"] == e["nf"] == 12, f"tris {e['tris']} faces {e['nf']}"),
    "apply": lambda e, b, ns: A(e["nv"] > 8 and len(ns["ob"].modifiers) == 0, f"verts {e['nv']}, mods {len(ns['ob'].modifiers)}"),
}


# ---------------------------------------------------------------- cookbook parsing
def blocks():
    text = open(COOKBOOK, encoding="utf-8").read()
    out = []
    for m in re.finditer(r"```python\n(.*?)```", text, re.S):
        code = m.group(1)
        h = re.match(r"# recipe: (\w+) \| input: (\w+)", code)
        out.append((h.group(1), h.group(2), code) if h else (None, None, code))
    return out, text


def run_block(rid, kind, code):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    src = make_input(kind)
    base = evaluate(src)
    ns = {"__name__": "recipe_" + rid}
    exec(compile(code, f"<recipe {rid}>", "exec"), ns)
    ob = ns["ob"] if "ob" in ns else src
    if rid == "fence":
        pass
    ev = evaluate(ob)
    A(ev["nv"] > 0, "empty mesh")
    # baseline = same object without modifiers (the 'apply' recipe replaces the mesh itself)
    base2 = evaluate_without_mods(ob) if ob.modifiers else base
    ns["ob"] = ob
    CHECKS[rid](ev, base if rid != "apply" else base2, ns)
    return ev


def test_api_index():
    import api_index
    d = api_index.run(filter="modifiers")["data"]["modifiers"]
    A(len(d) >= 60, f"modifier types {len(d)}")
    A({"steps", "angle", "axis", "use_merge_vertices"} <= set(d["SCREW"]["props"]), "SCREW props missing")
    g = api_index.run(filter="gn")["gn_nodes"]
    A(g >= 200, f"gn nodes {g}")
    o = api_index.run(filter="ops")
    A(o["ops"]["mesh"] > 100 and o["ops"]["sculpt"] > 10, str(o["ops"]))


def main():
    bl, text = blocks()
    results, failed = [], 0
    ids = [b[0] for b in bl if b[0]]
    for rid, kind, code in bl:
        if rid is None:
            results.append(("FAIL", "?", "python block without '# recipe: id | input: kind' header"))
            failed += 1
            continue
        try:
            A(rid in CHECKS, "no check registered for recipe " + rid)
            ev = run_block(rid, kind, code)
            results.append(("PASS", rid, f"verts={ev['nv']} faces={ev['nf']} open_edges={ev['open_edges']}"))
        except Exception as e:
            failed += 1
            results.append(("FAIL", rid, f"{type(e).__name__}: {e}"))
            traceback.print_exc()
    for rid in CHECKS:
        if rid not in ids:
            failed += 1
            results.append(("FAIL", rid, "check has no cookbook snippet"))
    try:
        test_api_index()
        results.append(("PASS", "api_index", "ok"))
    except Exception as e:
        failed += 1
        results.append(("FAIL", "api_index", f"{type(e).__name__}: {e}"))
        traceback.print_exc()
    n = len(text.splitlines())
    if n > 300:
        failed += 1
        results.append(("FAIL", "cookbook-lines", f"{n} > 300"))
    if not text.rstrip().splitlines()[-1].startswith("- ") or "\n## Sources" not in text:
        failed += 1
        results.append(("FAIL", "cookbook-sources", "must end with ## Sources"))
    for r in results:
        print("%-5s %-18s %s" % r)
    print("RESULT:", "FAIL" if failed else "PASS", f"({len(results) - failed}/{len(results)})")
    sys.stdout.flush()
    sys.exit(1 if failed else 0)


main()
