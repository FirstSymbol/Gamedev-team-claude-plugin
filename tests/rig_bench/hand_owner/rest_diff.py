"""Max vertex difference of the evaluated mesh at rest between two rig files (re-roll must not move the skin)."""
import sys

import bpy

a = sys.argv[sys.argv.index("--") + 1:]


def ev(path):
    bpy.ops.wm.open_mainfile(filepath=path)
    mo = next(o for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers) and len(o.data.vertices) > 5000)
    dg = bpy.context.evaluated_depsgraph_get()
    e = mo.evaluated_get(dg)
    m = e.to_mesh()
    co = [mo.matrix_world @ v.co for v in m.vertices]
    e.to_mesh_clear()
    return co


c1, c2 = ev(a[0]), ev(a[1])
print("REST_DIFF_MM", round(max((p - q).length for p, q in zip(c1, c2)) * 1000, 4))
