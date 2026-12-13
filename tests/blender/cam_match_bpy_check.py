"""Blender-side check for cam_match.py: recovered camera -> .blend camera -> project known 3D points with Blender -> compare to the input pixels.
Run: blender -b --factory-startup -P tests/blender/cam_match_bpy_check.py -- out.blend [shifted]
Prints "CAMCHECK max_px=<v> rms_px=<v>". Driven by test_cam_match.py.
"""
import math
import os
import sys

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view

ROOT = os.path.abspath(os.path.join(os.path.dirname(bpy.data.filepath or __file__), ".")) if False else None
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
import cam_match as cm  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:]
out = args[0]
shifted = len(args) > 1
W, H, F = 1600, 1200, 1800.0
pp = (W / 2 + (60 if shifted else 0), H / 2 + (-40 if shifted else 0))
R, t = cm.look_at((3.0, -4.0, 2.5), (0, 0, 0.5))
X = np.array([[x, y, z] for x in (-1, 1) for y in (-0.5, 0.5) for z in (0, 1)], float)
uv = cm.project(X, R, t, F, pp)
res = cm.solve_pnp(X, uv, (W, H), pp=pp)
cm.write_blend(res, out, [{"xyz": x.tolist()} for x in X])
bpy.ops.wm.open_mainfile(filepath=out)
sc = bpy.context.scene
cam = sc.camera
errs = []
for x, p in zip(X, uv):
    co = world_to_camera_view(sc, cam, __import__("mathutils").Vector(x.tolist()))
    errs.append(math.hypot(co.x * W - p[0], (1 - co.y) * H - p[1]))
print("CAMCHECK max_px=%.3f rms_px=%.3f f_px=%.1f lens=%.3f" % (max(errs), math.sqrt(sum(e * e for e in errs) / len(errs)), res["f_px"], cam.data.lens))
