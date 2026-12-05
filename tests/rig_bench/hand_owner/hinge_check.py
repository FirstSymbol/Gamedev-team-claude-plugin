"""For every hinge control, compare the direction its limit ALLOWS (+60 / -60 after the limit) with the direction the curl
slider bends that joint. OK = the big allowed bend goes the same way as the slider (into the palm)."""
import math
import sys

import bpy

a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=a[0])
rig = bpy.data.objects["RIG_Human"]
P = rig.pose.bones


def tip(name):
    bpy.context.view_layer.update()
    return (rig.matrix_world @ P[name].tail).copy()


bad = 0
for s in "LR":
    for f in ("index", "middle", "ring", "pinky", "thumb"):
        h = P[f"curl_{f}.{s}"]
        lim = next(c for c in h.constraints if c.type == "LIMIT_LOCATION")
        joints = ("02", "03") if f == "thumb" else ("01", "02", "03")
        for j in joints:
            ctrl = f"thumb.{j}.{s}" if f == "thumb" else f"f_{f}.{j}.{s}"
            deform = f"DEF-thumb.{j}.{s}" if f == "thumb" else f"DEF-f_{f}.{j}.{s}"
            ax = "z" if f == "thumb" else "x"
            t0 = tip(deform)
            h.location.y = lim.max_y * 0.5
            dslider = tip(deform) - t0
            h.location.y = 0
            res = {}
            for v in (60, -60):
                setattr(P[ctrl].rotation_euler, ax, math.radians(v))
                d = tip(deform) - t0
                res[v] = (d.length, d.normalized().dot(dslider.normalized()) if d.length > 1e-5 and dslider.length > 1e-5 else 0)
                setattr(P[ctrl].rotation_euler, ax, 0.0)
            big = max(res, key=lambda k: res[k][0])
            ok = res[big][1] > 0.5
            bad += not ok
            print(f"{'OK ' if ok else 'BAD'} {ctrl:16s} +60: {res[60][0]*1000:5.1f}mm cos {res[60][1]:+.2f} | -60: {res[-60][0]*1000:5.1f}mm cos {res[-60][1]:+.2f}")
print("HINGE_BAD", bad)
