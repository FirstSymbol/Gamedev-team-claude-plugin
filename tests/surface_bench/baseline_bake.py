"""Bake the surface-bench prop with the pack's bake_maps.py the way the docs tell an agent to, and grade every variant.

  default   bake_maps defaults (extrusion = 2 % of the diagonal, ray = 2 x extrusion)
  measured  the text rule: extrusion = p99 outward gap (low vertex -> high) x 1.1, floor 1.5 mm
  set       bake_set.py, no parameters except names, resolution and folder
  noskew    bake_set.py without the ray direction fix near hard edges
Usage: blender -b --factory-startup -P baseline_bake.py -- --out DIR [--res 1024] [--variants default measured]
"""
import json
import os
import sys
import time

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts")]
import bake_maps  # noqa: E402
import bake_set  # noqa: E402
import parity  # noqa: E402
import prop_lib as P  # noqa: E402

a = sys.argv[sys.argv.index("--") + 1:]
OUT = os.path.abspath(a[a.index("--out") + 1])
RES = int(a[a.index("--res") + 1]) if "--res" in a else 1024
i = a.index("--variants") + 1 if "--variants" in a else None
VAR = [x for x in a[i:] if not x.startswith("--")] if i else ["default", "measured"]
os.makedirs(OUT, exist_ok=True)


def scene():
    P.clear()
    low = P.join_low(P.build(high=False))
    return low, P.build(high=True)


def vertex_gap(low, highs):
    H = parity.merge([parity.mesh_arrays(o) for o in highs])
    bvh = BVHTree.FromPolygons(H["co"].tolist(), H["tv"].tolist())
    me = low.data
    out, inn = [], []
    for v, n in zip(me.vertices, me.vertex_normals):
        h = bvh.ray_cast(v.co, n.vector, 0.05)
        out.append(h[3] if h[3] is not None else 0.0)
        h = bvh.ray_cast(v.co, -n.vector, 0.05)
        inn.append(h[3] if h[3] is not None else 0.0)
    return float(np.percentile(out, 99)), float(np.percentile(inn, 99))


res = {}
for var in VAR:
    low, highs = scene()
    t0 = time.time()
    ext = None
    if var == "measured":
        o, n = vertex_gap(low, highs)
        ext = max(o * 1.1, 0.0015)
    if var in ("set", "noskew"):
        r = bake_set.run(low=[low.name], high=[h.name for h in highs], res=RES, out=OUT, name=f"base_{var}", skew_fix=var == "set")
        os.replace(r["files"]["normal"], os.path.join(OUT, f"T_base_{var}_N.png"))
        print("SET", json.dumps({k: v for k, v in r.items() if k != "files"}, default=str))
        r = {"extrusion": 0, "device": "CPU rays"}
    else:
        r = bake_maps.run(low=low.name, high=[h.name for h in highs], maps=["normal"], res=RES, samples=16, margin_px=8,
                          extrusion=ext, out=OUT, name=f"base_{var}")
    t1 = time.time()
    g = parity.grade(low, os.path.join(OUT, f"T_base_{var}_N.png"), highs, parts=P.PARTS, heat=os.path.join(OUT, f"heat_{var}.png"))
    g.update(extrusion_mm=round(r["extrusion"] * 1000, 2), device=r["device"], bake_s=round(t1 - t0, 1), grade_s=round(time.time() - t1, 1),
             low_tris=len(low.data.polygons), high_tris=sum(len(h.data.polygons) for h in highs))
    res[var] = g
    print("VARIANT", var, json.dumps({k: v for k, v in g.items() if k != "per_view"}))
json.dump(res, open(os.path.join(OUT, "baseline_bake.json"), "w"), indent=1)
