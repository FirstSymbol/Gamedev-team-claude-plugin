"""Fist sink check on a hand rig file: all curl sliders = 1 (both hands); share of middle + distal phalanx verts (index..pinky)
lying > 3 mm under the palm-side surface (palm-weighted faces, nearest point within 3 cm, signed by the surface normal),
minus the same at rest. Also finger-vs-finger: verts of one finger inside another finger's closed volume is skipped;
reports max depth under the palm. blender -b -P sink_v.py -- FILE.blend"""
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=a[0])
rig = bpy.data.objects["RIG_Human"]
P = rig.pose.bones
me_ob = next(o for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers) and len(o.data.vertices) > 5000)
me = me_ob.data
gn = {vg.index: vg.name for vg in me_ob.vertex_groups}


def dominant(v):
    best = max(v.groups, key=lambda g: g.weight, default=None)
    return gn.get(best.group) if best else None


dom = [dominant(v) for v in me.vertices]


def coords():
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = me_ob.evaluated_get(dg)
    m = ev.to_mesh()
    co = [me_ob.matrix_world @ v.co for v in m.vertices]
    ev.to_mesh_clear()
    return co


def setall(val):
    for s in "LR":
        for f in ("index", "middle", "ring", "pinky", "thumb"):
            h = P[f"curl_{f}.{s}"]
            h.location.y = next(c for c in h.constraints if c.type == "LIMIT_LOCATION").max_y * val


polys = [list(p.vertices) for p in me.polygons]
for s in "LR":
    palm_v = {i for i, d in enumerate(dom) if d and (d.startswith("DEF-palm") and d.endswith("." + s))}
    palm_t = [p for p in polys if all(i in palm_v for i in p)]
    fing = [i for i, d in enumerate(dom) if d and d.endswith("." + s) and any(d.startswith(f"DEF-f_{f}.0{j}") for f in ("index", "middle", "ring", "pinky") for j in (2, 3))]
    res = {}
    for val in (0.0, 1.0):
        setall(val)
        co = coords()
        bvh = BVHTree.FromPolygons([tuple(c) for c in co], palm_t)
        under, depth = 0, 0.0
        for i in fing:
            loc, nrm, _, dd = bvh.find_nearest(co[i])
            if loc is None or dd > 0.03:
                continue
            sd = (co[i] - loc).dot(nrm)
            if sd < -0.003:
                under += 1
                depth = max(depth, -sd)
        res[val] = (under / max(1, len(fing)), depth)
    setall(0)
    print(f"SINK {s}: palm faces {len(palm_t)}, finger verts {len(fing)}, rest {res[0.0][0]:.3f}, fist {res[1.0][0]:.3f} "
          f"(max depth {res[1.0][1]*1000:.1f} mm) -> above rest {max(0, res[1.0][0]-res[0.0][0]):.3f}")
