"""Finger hinge axes vs the mesh: angle between each finger control's local X (its bend axis) and the phalanx major
cross-section axis (side-to-side width = hinge). blender -b -P finger_axes.py -- IN.blend"""
import math
import sys

import bpy
import numpy as np
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=a[0])
rig = bpy.data.objects["RIG_Human"]
arm, Rw = rig.data, rig.matrix_world
mo = next(o for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers) and len(o.data.vertices) > 5000)
gn = {vg.index: vg.name for vg in mo.vertex_groups}
dom = [gn.get(max(v.groups, key=lambda g: g.weight).group) if v.groups else None for v in mo.data.vertices]
CO = np.array([tuple(mo.matrix_world @ v.co) for v in mo.data.vertices])
for s in "LR":
    for f in ("index", "middle", "ring", "pinky"):
        row = []
        for j in (1, 2, 3):
            b = arm.bones[f"DEF-f_{f}.0{j}.{s}"]
            h, t = Rw @ b.head_local, Rw @ b.tail_local
            y = np.array((t - h).normalized())
            pts = CO[[i for i, d in enumerate(dom) if d == b.name]] - np.array(h)
            al = pts @ y
            k = (al > 0.2 * b.length) & (al < 0.85 * b.length)
            if k.sum() < 10:
                row.append("n/a"); continue
            perp = pts[k] - np.outer(al[k], y)
            w, v = np.linalg.eigh(np.cov(perp.T))
            major = Vector(v[:, 2]).normalized()
            cx = (Rw.to_3x3() @ arm.bones[f"f_{f}.0{j}.{s}"].matrix_local.to_3x3().col[0]).normalized()
            ang = math.degrees(math.acos(min(1.0, abs(cx.dot(major)))))
            row.append(f"{ang:4.1f} (w/t {math.sqrt(w[2]/max(w[1],1e-12)):.2f})")
        print(f"FAXIS {f}.{s}: MCP {row[0]} | PIP {row[1]} | DIP {row[2]}")
