"""Flip the thumb.02/.03 hinge limits: flexion INTO the palm is +Z on the left thumb and -Z on the right (measured on the
mesh: the curl slider that closes the thumb uses +Z on L), the v3/v4 limits allowed the opposite (backward bend)."""
import math
import sys

import bpy

a = sys.argv[sys.argv.index("--") + 1:]
src, out = a[0], a[1]
bpy.ops.wm.open_mainfile(filepath=src)
rig = bpy.data.objects["RIG_Human"]
R = math.radians
# anatomical ranges: thumb MCP flex ~60, IP ~80, hyperextension ~10
for s, sg in (("L", 1), ("R", -1)):
    for b, hi in (("thumb.02", 60), ("thumb.03", 80)):
        lo, up = sorted((sg * -10, sg * hi))
        pb = rig.pose.bones[f"{b}.{s}"]
        c = next(c for c in pb.constraints if c.type == "LIMIT_ROTATION")
        c.min_z, c.max_z = R(lo), R(up)
        print("LIMIT", pb.name, (lo, up))
t = bpy.data.texts.get("README_owner")
if t:
    txt = t.as_string().replace(
        "thumb.02, thumb.03 - шарниры большого пальца, только сгиб R Z Z (у большого пальца ось сгиба - Z).",
        "thumb.02, thumb.03 - шарниры большого пальца, только сгиб R Z Z (у большого пальца ось сгиба - Z),\n"
        "   в ладонь до 60 (thumb.02) и 80 (thumb.03) градусов (левая рука +Z, правая -Z), назад не больше 10.")
    t.clear(); t.write(txt)
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
print("SAVED", out)
