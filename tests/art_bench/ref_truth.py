"""Ground truth for the reference-measure tools: dump true bbox and per-height extents from a hidden reference mesh.

Why: ref_measure.py is validated against numbers that do NOT come from the PNGs. Each art_bench case has out/refs/<case>.blend with the
hidden mesh (object "Reference"). This script ray-casts it (BVH, 1 mm grid) and writes JSON with front (x extent per z) and side (y extent
per z) rows, in mm, in the object frame, z measured from the bbox bottom.
Usage: blender -b tests/art_bench/out/refs/<case>.blend --factory-startup -P tests/art_bench/ref_truth.py -- out.json [step_mm]
"""
import json
import sys

import bpy
import mathutils
from mathutils.bvhtree import BVHTree


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    out = args[0]
    step = float(args[1]) if len(args) > 1 else 10.0
    ob = bpy.data.objects["Reference"]
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    me.transform(ob.matrix_world)
    bvh = BVHTree.FromPolygons([v.co[:] for v in me.vertices], [p.vertices[:] for p in me.polygons])
    vs = [v.co for v in me.vertices]
    lo = [min(v[i] for v in vs) for i in range(3)]
    hi = [max(v[i] for v in vs) for i in range(3)]
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    res = {"bbox_mm": [(hi[i] - lo[i]) * 1000 for i in range(3)], "front": [], "side": []}
    mm = 0.001
    nz = int((hi[2] - lo[2]) / mm / step)
    for iz in range(nz + 1):
        z = lo[2] + (iz * step + step / 2) * mm
        if z > hi[2]:
            break
        for key, axis_lo, axis_hi, c, ray_axis in (("front", lo[0], hi[0], cx, 1), ("side", lo[1], hi[1], cy, 0)):
            first = last = None
            n = int((axis_hi - axis_lo) / mm) + 1
            for i in range(n + 1):
                a = axis_lo + i * mm
                if ray_axis == 1:
                    o, d = mathutils.Vector((a, lo[1] - 0.05, z)), mathutils.Vector((0, 1, 0))
                else:
                    o, d = mathutils.Vector((lo[0] - 0.05, a, z)), mathutils.Vector((1, 0, 0))
                if bvh.ray_cast(o, d)[0] is not None:
                    if first is None:
                        first = a
                    last = a
            if first is not None:
                res[key].append({"v_mm": round((z - lo[2]) * 1000, 2), "lo": round((first - c) * 1000, 2), "hi": round((last - c) * 1000, 2)})
    json.dump(res, open(out, "w"), indent=1)
    print("TRUTH written", out, [round(x, 1) for x in res["bbox_mm"]])


main()
