"""Blender-side fixture maker for test_ref_project.py.
Run: blender -b [crate.blend] --factory-startup -P tests/blender/ref_project_bpy_helpers.py -- distort out.blend
     blender -b --factory-startup -P tests/blender/ref_project_bpy_helpers.py -- box out.blend
distort: on object "Reference" (art_bench crate, metres): right handle (x > 0.30) moved +10 mm in z, upper-left region (x < -0.10 and z > 0.25) scaled 1.05 in x
         (so the left wall of that region moves out by up to 15 mm at x = -0.30). Known truth for the contours test.
box:     object "Box", x +-1 m, y +-0.5 m, z 0..1 m (the cam_match synthetic camera case).
"""
import sys

import bpy
import numpy as np

mode, out = sys.argv[sys.argv.index("--") + 1:][:2]
if mode == "distort":
    ob = bpy.data.objects["Reference"]
    me = ob.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    V = co.reshape(-1, 3)
    M = np.array(ob.matrix_world)
    W = (M @ np.c_[V, np.ones(len(V))].T).T[:, :3]
    W[W[:, 0] > 0.30, 2] += 0.010
    f = (W[:, 0] < -0.10) & (W[:, 2] > 0.25)
    W[f, 0] *= 1.05
    V2 = (np.linalg.inv(M) @ np.c_[W, np.ones(len(W))].T).T[:, :3]
    me.vertices.foreach_set("co", V2.ravel())
    me.update()
elif mode == "box":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    verts = [(x, y, z) for x in (-1, 1) for y in (-0.5, 0.5) for z in (0, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me = bpy.data.meshes.new("Box")
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new("Box", me)
    bpy.context.scene.collection.objects.link(ob)
elif mode == "mesh":
    # mesh: object "Obj" from a JSON {"verts": [[x,y,z]...], "faces": [[i...]...]} (argv[-1]); the perspective cases of test_ref_project
    import json
    d = json.load(open(sys.argv[sys.argv.index("--") + 3], encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    me = bpy.data.meshes.new("Obj")
    me.from_pydata([tuple(v) for v in d["verts"]], [], [tuple(f) for f in d["faces"]])
    me.update()
    ob = bpy.data.objects.new("Obj", me)
    bpy.context.scene.collection.objects.link(ob)
bpy.ops.wm.save_as_mainfile(filepath=out)
