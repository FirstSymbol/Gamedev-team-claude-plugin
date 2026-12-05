"""Selftest of the `suzanne_game` grader: four known candidates must be ordered (a) < (b) < (c) and (d) < (c).

Usage: blender -b --factory-startup --python-exit-code 1 --python selftest_suzanne_game.py [-- --size 2048]
"Good sculpt" (selftest only) = the hidden Suzanne, Catmull-Clark x2 + a little X-symmetric value noise (0.4 + 0.2 mm).
  (a) the sculpt DECIMATED to the 6000-tri budget (UV smart-projected), no map     -> the failure seen in the bench
  (b) loop_retopo.py low of the sculpt (budget 3000 quads, loops around eyes/mouth, UV smart-projected), no map
  (c) (b) + a Cycles tangent-space normal bake High -> Candidate (cage/ray distance from the MEASURED gap)
  (d) (c) with the green channel inverted (DirectX)
Files: out/selftest_suzanne_game/ (high.blend, candidate_a.blend, candidate_b.blend, normal.png, normal_dx.png, results json).
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
import artbench_lib as L
import bake_lib as B
import retopo_lib as R
import grade_suzanne_game as G

import loop_retopo as lr  # noqa: E402  (G put the plugin scripts dir on sys.path)

OUT = os.path.join(L.OUT_DIR, "selftest_suzanne_game")


def ctx(ob):
    return bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob], selected_editable_objects=[ob])


def build_sculpt():
    bpy.ops.wm.open_mainfile(filepath=G.REF_BLEND)
    bpy.context.preferences.filepaths.save_version = 0
    ob = next(o for o in bpy.data.objects if o.type == 'MESH')
    ob.name = "High"
    m = ob.modifiers.new("sub", 'SUBSURF')
    m.levels = m.render_levels = 2
    with ctx(ob):
        bpy.ops.object.modifier_apply(modifier=m.name)
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(n, 3).astype(np.float64)
    nr = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("normal", nr)
    nr = nr.reshape(n, 3)
    ps = co.copy()
    ps[:, 0] = np.abs(ps[:, 0])                                           # X-symmetric noise
    d = 0.00015 * R.value_noise(ps, 1 / 0.012, 7) + 0.00008 * R.value_noise(ps, 1 / 0.005, 8)
    me.vertices.foreach_set("co", (co + nr * d[:, None]).astype(np.float32).ravel())
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    return ob


def unwrap(ob):
    bpy.context.view_layer.update()
    for o in list(bpy.context.scene.objects):
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    r = bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.004)
    bpy.ops.object.mode_set(mode='OBJECT')
    me = ob.data
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers.active.uv.foreach_get("vector", uv)
    print("unwrap", ob.name, r, "uv range", uv.min(), uv.max(), "distinct", len(np.unique(uv.round(5))))


def bake(high, low, path, size, samples=8):
    """Cage extrusion / max ray distance from the measured Candidate -> High gap (max of 20k surface samples)."""
    gl, gh = L.extract([low]), L.extract([high])
    d = np.array([gh.bvh.find_nearest(Vector(p))[3] for p in L.sample_surface(gl, 5, 20000)])
    gap = float(d.max())
    cage = max(0.002, 2.0 * gap)
    ray = 2.0 * cage
    print(f"bake: measured gap max {gap * 1000:.2f} mm p95 {np.percentile(d, 95) * 1000:.2f} mm -> cage {cage * 1000:.1f} mm, ray {ray * 1000:.1f} mm")
    sc = bpy.context.scene
    img = bpy.data.images.new("bake_target", size, size, alpha=False)
    img.colorspace_settings.name = 'Non-Color'
    mat = bpy.data.materials.new("bake_mat")
    mat.use_nodes = True
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = img
    mat.node_tree.nodes.active = node
    low.data.materials.clear()
    low.data.materials.append(mat)
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    high.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    bpy.ops.object.bake(type='NORMAL', use_selected_to_active=True, cage_extrusion=cage, max_ray_distance=ray,
                        normal_space='TANGENT', normal_r='POS_X', normal_g='POS_Y', normal_b='POS_Z',
                        margin=max(8, size // 64), margin_type='EXTEND', use_clear=True)
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    low.data.materials.clear()
    return {"gap_max_mm": gap * 1000, "cage_mm": cage * 1000, "ray_mm": ray * 1000}


def green_flipped(src, dst):
    img = bpy.data.images.load(src)
    img.colorspace_settings.name = 'Non-Color'
    W, H = img.size
    arr = np.empty(W * H * 4, np.float32)
    img.pixels.foreach_get(arr)
    arr = arr.reshape(H, W, 4)
    arr[..., 1] = 1.0 - arr[..., 1]
    img.pixels.foreach_set(arr.ravel())
    img.filepath_raw = dst
    img.file_format = 'PNG'
    img.save()


def keep_only(name):
    for o in list(bpy.data.objects):
        if o.name != name:
            bpy.data.objects.remove(o, do_unlink=True)


def short(r):
    c = r.get("components", {})
    nm, tp = c.get("normal_map", {}), c.get("topology", {})
    return (f"total={r['total']:.3f} scores={r.get('scores')} tris={c.get('geometry', {}).get('tris')} quads={tp.get('quad_share')} "
            f"loops={tp.get('loops_per_feature')} zone_poles={tp.get('zone_poles_excess')} sym={tp.get('symmetry_share')} "
            f"nm_mean={nm.get('mean_err_deg')} nm_flat/detail={nm.get('mean_err_flat_deg')}/{nm.get('mean_err_detail_deg')} "
            f"nomap_mean={nm.get('mean_err_no_map_deg')} pct15={nm.get('pct_gt15')} flip={nm.get('mean_err_green_flipped_deg')} "
            f"relief={ {k: v['rel'] for k, v in c.get('relief', {}).items()} } mult={r.get('multipliers')} flags={r.get('flags')}")


from mathutils import Matrix, Vector  # noqa: E402


def main():
    args = L.script_args()
    size = int(args[args.index("--size") + 1]) if "--size" in args else 2048
    os.makedirs(OUT, exist_ok=True)
    G.load_ref()
    G.get_zones()
    fails, res, extra = [], {}, {}

    # good sculpt -> high.blend
    high = build_sculpt()
    high_path = os.path.join(OUT, "high.blend")
    bpy.ops.wm.save_as_mainfile(filepath=high_path)
    high.data.calc_loop_triangles()
    print("sculpt tris:", len(high.data.loop_triangles))

    # (b)/(c): loop_retopo low (High stays in the session for the bake)
    z = G.get_zones()
    ex, ez = z["eye_L"]["centre"][0], z["eye_L"]["centre"][2]
    feats = [dict(lr.DEF_EYE, name="eyeR", center=[ex, None, ez]), dict(lr.DEF_MOUTH, name="mouth", center=[0.0, None, z["mouth"]["centre"][2]])]
    # QuadriFlow fails on head-sized meshes in Blender 5.2.5 (see README, retopo case): work at x10 scale, then scale back.
    def scaled(f, S):
        f = dict(f)
        f["center"] = [None if c is None else c * S for c in f["center"]]
        f["radii"] = [x * S for x in f["radii"]]
        return f

    def make_low(opt):
        S, vox = opt
        bpy.ops.wm.open_mainfile(filepath=high_path)
        bpy.data.objects["High"].data.transform(Matrix.Scale(S, 4))
        rr = lr.run(objects=["High"], features=[scaled(f, S) for f in feats], budget=3000, name="Candidate", voxel=vox * S)
        for n in ("High", "Candidate"):
            bpy.data.objects[n].data.transform(Matrix.Scale(1.0 / S, 4))
        return rr
    r, first_ok = None, None
    for vox in ((10.0, 0.003), (10.0, 0.004), (10.0, 0.005), (3.0, 0.004), (1.0, 0.008), (1.0, 0.010)):
        try:
            rr = make_low(vox)
        except (RuntimeError, ValueError) as e:
            print("scale/voxel", vox, "failed:", str(e)[:70])
            continue
        print("scale/voxel", vox, "faces", rr["faces"], "loops", rr["loops"], "zone_poles", rr["zone_poles"], "ac_pass", rr["ac_pass"])
        first_ok = first_ok or vox
        if rr["ac_pass"]:
            r = rr
            break
    if r is None:
        r = make_low(first_ok)
    print("loop_retopo: faces", r["faces"], "quad_pct", r.get("quad_pct"), "loops", r["loops"], "zone_poles", r["zone_poles"], "ac_pass", r["ac_pass"])
    extra["loop_retopo"] = {k: r.get(k) for k in ("faces", "quad_pct", "loops", "zone_poles", "ac_pass", "p95_pct_diag", "symmetry")}
    cand = bpy.data.objects["Candidate"]
    unwrap(cand)
    png = os.path.join(OUT, "normal.png")
    extra["bake"] = bake(bpy.data.objects["High"], cand, png, size)
    keep_only("Candidate")
    cand_b = os.path.join(OUT, "candidate_b.blend")
    bpy.ops.wm.save_as_mainfile(filepath=cand_b)

    # (a) decimated sculpt
    bpy.ops.wm.open_mainfile(filepath=high_path)
    ob = bpy.data.objects["High"]
    ob.data.calc_loop_triangles()
    nt = len(ob.data.loop_triangles)
    ca = ob.copy()
    ca.data = ob.data.copy()
    ca.name = "Candidate"
    bpy.context.scene.collection.objects.link(ca)
    dm = ca.modifiers.new("dec", 'DECIMATE')
    dm.decimate_type = 'COLLAPSE'
    dm.ratio = 5800.0 / nt
    with ctx(ca):
        bpy.ops.object.modifier_apply(modifier=dm.name)
    unwrap(ca)
    keep_only("Candidate")
    cand_a = os.path.join(OUT, "candidate_a.blend")
    bpy.ops.wm.save_as_mainfile(filepath=cand_a)

    png_dx = os.path.join(OUT, "normal_dx.png")
    green_flipped(png, png_dx)

    cases = [("a_decimated_no_map", cand_a, None), ("b_loop_retopo_no_map", cand_b, None),
             ("c_loop_retopo_baked", cand_b, png), ("d_green_flipped", cand_b, png_dx)]
    for key, blend, nmap in cases:
        res[key] = G.grade(blend, high_path, nmap)
        print(f"({key[0]})", short(res[key]), flush=True)
    a, b, c, d = (res[k]["total"] for k in [x[0] for x in cases])
    if not a < b:
        fails.append(f"(a) {a:.3f} not below (b) {b:.3f}")
    if not b + 0.03 < c:
        fails.append(f"(c) {c:.3f} not above (b) {b:.3f}")
    if not d < c - 0.02:
        fails.append(f"(d) {d:.3f} not below (c) {c:.3f}")
    if c < 0.75:
        fails.append(f"(c) {c:.3f} < 0.75")
    with open(os.path.join(OUT, "selftest_results.json"), "w", encoding="utf-8") as f:
        json.dump({"size": size, "totals": dict(a=a, b=b, c=c, d=d), "extra": extra, "results": res}, f, indent=2)
    print(f"SELFTEST_SUZANNE_GAME size={size} a={a:.3f} b={b:.3f} c={c:.3f} d={d:.3f}")
    if fails:
        print("SELFTEST_SUZANNE_GAME FAILED:\n  " + "\n  ".join(fails))
        sys.exit(1)
    print("SELFTEST_SUZANNE_GAME OK")


main()
