"""Prepare a delivered rig for GUI evidence capture (blender -b): key the plugin's stress poses (QA_Stress action,
frames 1..50) on the rig and save a throw-away copy. Usage:
  blender -b --factory-startup --python make_capture_blend.py -- --blend rig.blend --out capture.blend [--rig RIG_Human]
The delivered file is never modified."""
import os
import sys

import bpy

a = sys.argv[sys.argv.index("--") + 1:]
g = lambda k, d=None: a[a.index(k) + 1] if k in a else d
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(g("--blend")))
rig = bpy.data.objects.get(g("--rig", "RIG_Human")) or next(o for o in bpy.data.objects if o.type == "ARMATURE")
scripts = g("--scripts")
sys.path.insert(0, scripts)
import stress_poses  # noqa: E402

print("STRESS", stress_poses.run(armature=rig.name))
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(g("--out")))
print("CAPTUREBLEND", rig.name)
