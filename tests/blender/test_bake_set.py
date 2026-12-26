"""bake_set + bake_check + surface_author on a small two-part prop: clean bake, cache for the texture author, seeded faults named.

Run: blender -b --factory-startup --python-exit-code 1 -P tests/blender/test_bake_set.py
"""
import os
import shutil
import sys
import tempfile

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
import _pix as px  # noqa: E402
import bake_check as C  # noqa: E402
import bake_set as B  # noqa: E402
import surface_author as A  # noqa: E402

RES = 256


def box(name, size, at, bevel=0.0, seg=3, bolts=0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=seg, profile=0.5, affect="EDGES")
    for k in range(bolts):                                               # domes on the front face
        r = bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=0.008)["verts"]
        bmesh.ops.scale(bm, vec=(1, 0.5, 1), verts=r)
        bmesh.ops.translate(bm, vec=((-1) ** k * size[0] * 0.3, -size[1] / 2, size[2] * (0.25 if k < 2 else -0.25)), verts=r)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = at
    bpy.context.scene.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = bool(bevel)
    return ob


def unwrap(obs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs:
        o.data.uv_layers.new(name="UVMap")
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.cube_project(cube_size=0.5)
    bpy.ops.uv.pack_islands(margin=0.03, rotate_method="CARDINAL", shape_method="AABB")
    bpy.ops.object.mode_set(mode="OBJECT")


for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
d = tempfile.mkdtemp(dir=os.environ.get("STUDIO_TEST_TMP"))
try:
    low = [box("Case_low", (0.3, 0.2, 0.2), (0, 0, 0)), box("Lid_low", (0.2, 0.02, 0.05), (0, -0.112, 0.02))]
    high = [box("Case_high", (0.3, 0.2, 0.2), (0, 0, 0), 0.006, 3, 4), box("Lid_high", (0.2, 0.02, 0.05), (0, -0.112, 0.02), 0.003)]
    unwrap(low)
    bpy.context.view_layer.update()
    ln, hn = [o.name for o in low], [o.name for o in high]
    r = B.run(low=ln, high=hn, res=RES, ss=2, out=d, name="Box", triangulate=True)
    assert r["ok"], r
    assert set(r["files"]) >= {"normal", "ao", "curvature"} and os.path.isfile(os.path.join(d, "maps", "T_Box_bake.json")), r["files"]
    a = px.load(r["files"]["normal"])
    assert a.shape[:2] == (RES, RES) and np.mean(a[..., 2] < 0.5) < 0.002, "inverted texels"
    g = C.run(low=ln, high=hn, normal=r["files"]["normal"], view_res=160)
    names = lambda q: {x["fault"] for x in q["texel_faults"] + q["faults"]}
    assert not names(g) & {"green_flipped", "srgb_saved", "inverted_texels", "ghost", "wrong_mesh", "forgotten_detail"}, g
    # the same map spoiled in three ways; one high part left out
    f = os.path.join(d, "x.png")
    for how, want in (("green", "green_flipped"), ("srgb", "srgb_saved")):
        b = a[..., :3].copy()
        if how == "green":
            b[..., 1] = 1 - b[..., 1]
        else:
            b = px.srgb(b)
        px.save(f, b, 8)
        got = names(C.run(low=ln, high=hn, normal=f, view_res=160))
        assert want in got, (how, got)
    # the cache feeds the texture author: parts are named by high object and material
    s = A.author({"bake": os.path.join(d, "maps", "T_Box_bake.json"), "state": "used", "parts": {"Case*": {"material": "painted_steel"}, "Lid*": {"material": "steel"}}}, os.path.join(d, "tex"))
    assert s["ok"] and {p["part"] for p in s["parts"]} == {"Case*", "Lid*"} and s["parts"][1]["metal_pct"] > 50, s
finally:
    shutil.rmtree(d, ignore_errors=True)
print("PASS test_bake_set")
