import math
import sys

import bpy

a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=a[0])
rig = bpy.data.objects["RIG_Human"]
P = rig.pose.bones
dg = bpy.context.evaluated_depsgraph_get()


def tip(s):
    bpy.context.view_layer.update()
    pb = P[f"DEF-thumb.03.{s}"]
    return rig.matrix_world @ pb.tail


for s in "LR":
    hd = lambda n: rig.matrix_world @ rig.data.bones[n].head_local
    along = (hd(f"ORG-f_middle.01.{s}") - hd(f"ORG-hand.{s}")).normalized()
    lat = (hd(f"ORG-f_index.01.{s}") - hd(f"ORG-f_pinky.01.{s}")).normalized()
    nrm = along.cross(lat).normalized()
    for b in ("thumb.02", "thumb.03"):
        pb = P[f"{b}.{s}"]
        lim = next(c for c in pb.constraints if c.type == "LIMIT_ROTATION")
        print("BONE", pb.name, "mode", pb.rotation_mode, "lock", tuple(pb.lock_rotation),
              "limz", round(math.degrees(lim.min_z)), round(math.degrees(lim.max_z)), "limx", round(math.degrees(lim.min_x)), round(math.degrees(lim.max_x)),
              "others", [c.type for c in pb.constraints])
        t0 = tip(s)
        for ax in "xz":
            for v in (60, -60):
                pb.rotation_euler = (0, 0, 0)
                setattr(pb.rotation_euler, ax, math.radians(v))
                t = tip(s)
                d = t - t0
                print(f"  {ax}{v:+d}: tip move {d.length*1000:5.1f} mm, along palm normal {d.dot(nrm)*1000:+5.1f}, along hand {d.dot(along)*1000:+5.1f}, lateral {d.dot(lat)*1000:+5.1f}")
        pb.rotation_euler = (0, 0, 0)
