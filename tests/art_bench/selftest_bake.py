"""Sanity test of the bake grader. Usage:
blender -b --factory-startup --python-exit-code 1 --python selftest_bake.py -- [--size 1024]
Fails (exit 1) unless
 (a) Blender's own Cycles bake of the reference high onto Low scores >= 0.85,
 (b) a flat map (128,128,255) scores < 0.5,
 (c) a map baked from a high WITHOUT the emblem scores lower than (a) and clearly above (b)'s level,
 (d) the same map as (a) with the green channel inverted (DirectX) scores < 0.6.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
import artbench_lib as L
import bake_lib as B
import grade_bake as G

OUT = os.path.join(B.OUT_DIR, "selftest_bake")
REF = os.path.join(B.OUT_DIR, "refs", "bake_high.blend")
LOW = os.path.join(B.OUT_DIR, "inputs", "bake", "low.blend")


def bake(high_path, out_png, size, samples=8):
    """Cycles normal bake of object `High` (file high_path) onto `Low` (LOW): tangent space, OpenGL, extend margin."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    objs = {}
    for path, name in ((high_path, "High"), (LOW, "Low")):
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = [name]
        ob = dst.objects[0]
        sc.collection.objects.link(ob)
        objs[name] = ob
    low, high = objs["Low"], objs["High"]
    img = bpy.data.images.new("bake_target", size, size, alpha=False, float_buffer=False)
    img.colorspace_settings.name = 'Non-Color'
    mat = bpy.data.materials.new("bake_mat")
    mat.use_nodes = True
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = img
    mat.node_tree.nodes.active = node
    node.select = True
    low.data.materials.append(mat)
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    high.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    # gap measured from the spec: tallest raised detail 8 mm, deepest recess 5 mm -> cage 15 mm, ray distance 40 mm
    bpy.ops.object.bake(type='NORMAL', use_selected_to_active=True, cage_extrusion=0.015, max_ray_distance=0.04,
                        normal_space='TANGENT', normal_r='POS_X', normal_g='POS_Y', normal_b='POS_Z',
                        margin=max(8, size // 64), margin_type='EXTEND', use_clear=True)
    img.filepath_raw = out_png
    img.file_format = 'PNG'
    img.save()


def flat_png(path, size):
    a = np.ones((size, size, 3), np.float32)
    a[..., 0] = a[..., 1] = 128 / 255.0
    B.save_png(a, path)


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


def grade(png, high, case):
    return G.grade_bake(png, LOW, REF, high, case)


def short(r):
    c = r.get("components", {})
    return (f"total={r['total']:.3f} mean={c.get('mean_err_deg', float('nan')):.2f} p90={c.get('p90_err_deg', float('nan')):.1f} "
            f">15={c.get('pct_gt15', float('nan')):.3f} flat={c.get('mean_err_flat_deg')} detail={c.get('mean_err_detail_deg')} "
            f"seam_exc={c.get('seam_excess_deg', float('nan')):.2f} pad={c.get('padding_valid_frac', float('nan')):.2f} "
            f"valid={r.get('multipliers', {}).get('validity')} high={r.get('multipliers', {}).get('high')}")


def main():
    args = L.script_args()
    size = int(args[args.index("--size") + 1]) if "--size" in args else 1024
    case = L.load_case("bake")
    os.makedirs(OUT, exist_ok=True)
    if not (os.path.isfile(REF) and os.path.isfile(LOW)):
        subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                        os.path.join(B.HERE, "make_refs_bake.py")], check=True)
    res = {}
    fails = []

    # (a) reference high baked by Cycles
    p_a = os.path.join(OUT, "normal_ref.png")
    bake(REF, p_a, size)
    res["a_ref_bake"] = grade(p_a, REF, case)
    print("(a)", short(res["a_ref_bake"]))

    # (b) flat map
    p_b = os.path.join(OUT, "normal_flat.png")
    flat_png(p_b, size)
    res["b_flat"] = grade(p_b, REF, case)
    print("(b)", short(res["b_flat"]))

    # (c) high without the emblem
    bpy.ops.wm.read_factory_settings(use_empty=True)
    B.build_high(skip_emblem=True)
    h_c = os.path.join(OUT, "high_noemblem.blend")
    bpy.ops.wm.save_as_mainfile(filepath=h_c)
    p_c = os.path.join(OUT, "normal_noemblem.png")
    bake(h_c, p_c, size)
    res["c_no_emblem"] = grade(p_c, h_c, case)
    print("(c)", short(res["c_no_emblem"]))

    # (d) DirectX green
    p_d = os.path.join(OUT, "normal_directx.png")
    green_flipped(p_a, p_d)
    res["d_directx"] = grade(p_d, REF, case)
    print("(d)", short(res["d_directx"]))

    a, b, c, d = (res[k]["total"] for k in ("a_ref_bake", "b_flat", "c_no_emblem", "d_directx"))
    if a < 0.85:
        fails.append(f"(a) reference bake {a:.3f} < 0.85")
    if b >= 0.5:
        fails.append(f"(b) flat map {b:.3f} >= 0.5")
    if not (b + 0.05 < c < a - 0.03):
        fails.append(f"(c) no-emblem {c:.3f} not between flat {b:.3f} and reference {a:.3f}")
    if d >= 0.6:
        fails.append(f"(d) directx {d:.3f} >= 0.6")
    with open(os.path.join(OUT, "selftest_results.json"), "w", encoding="utf-8") as f:
        json.dump({"size": size, "totals": dict(a=a, b=b, c=c, d=d), "results": res}, f, indent=2)
    print(f"SELFTEST_BAKE size={size} a={a:.3f} b={b:.3f} c={c:.3f} d={d:.3f}")
    if fails:
        print("SELFTEST_BAKE FAILED:\n  " + "\n  ".join(fails))
        sys.exit(1)
    print("SELFTEST_BAKE OK")


main()
