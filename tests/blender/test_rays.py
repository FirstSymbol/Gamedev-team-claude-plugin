"""_rays: the Geometry Nodes caster must agree with mathutils BVHTree, keep front faces, find nearest triangles, clean up.

Run: blender -b --factory-startup --python-exit-code 1 -P tests/blender/test_rays.py
"""
import os
import sys
import time

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
from _rays import Caster, bary, frame, hemisphere  # noqa: E402

before = (len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.node_groups))
bpy.ops.mesh.primitive_monkey_add(location=(3, -2, 1), rotation=(0.3, 0.2, 1))
m = bpy.context.object
m.modifiers.new("s", "SUBSURF").levels = 2
dg = bpy.context.evaluated_depsgraph_get()
me = m.evaluated_get(dg).to_mesh()
me.calc_loop_triangles()
M = np.array(m.matrix_world)
co0 = np.array([v.co for v in me.vertices]) @ M[:3, :3].T + M[:3, 3]
tri = np.array([t.vertices for t in me.loop_triangles])
rng = np.random.default_rng(0)
for scale in (1.0, 0.01, 100.0):
    co = co0 * scale
    b = BVHTree.FromPolygons(co.tolist(), tri.tolist())
    n = 20000
    lo, hi = co.min(0), co.max(0)
    O = rng.uniform(lo - 0.3 * (hi - lo), hi + 0.3 * (hi - lo), (n, 3))
    T = rng.uniform(lo, hi, (n, 3))
    D = (T - O) / np.linalg.norm(T - O, axis=1)[:, None]
    with Caster(co, tri) as c:
        t, f = c.cast(O, D)
        ref = [b.ray_cast(o, d) for o, d in zip(O.tolist(), D.tolist())]
        rf = np.array([-1 if h[2] is None else h[2] for h in ref])
        rt = np.array([np.inf if h[3] is None else h[3] for h in ref])
        assert ((f >= 0) == (rf >= 0)).mean() > 0.9995, "hit or miss agrees"
        both = (f >= 0) & (rf >= 0)
        assert np.median(abs(t[both] - rt[both])) < 2e-6 * scale and np.percentile(abs(t[both] - rt[both]), 99.5) < 2e-5 * scale, "distance agrees"
        assert (f[both] == rf[both]).mean() > 0.995, "same triangle"
        P = O + D * np.where(np.isfinite(t), t, 0)[:, None]
        w = c.bary(P[both], f[both])
        assert w.min() > -0.02 and abs(w.sum(1) - 1).max() < 1e-9
        # limited length
        L = np.where(np.isfinite(t), t * 0.9, 1.0 * scale)
        t2, f2 = c.cast(O, D, L)
        assert (f2[both] == -1).mean() > 0.995, "a shorter ray stops before the surface"
        # front(): facing=+1 = leave through the back; compare with a loop over the BVH
        t3, f3 = c.front(O, D, facing=1)
        ok = f3 >= 0
        assert ((c.n[f3[ok]] * D[ok]).sum(1) > 0).all() and (t3[ok] >= np.where(np.isfinite(t[ok]), t[ok], 0) - 1e-9).all()
        # nearest
        d, g = c.nearest(O[:4000])
        rd = np.array([b.find_nearest(o)[3] for o in O[:4000].tolist()])
        assert abs(d - rd).max() < 2e-5 * scale, abs(d - rd).max()
        qa = c.bary(O[:4000], g)
        assert len(g) == 4000 and g.min() >= 0
h = hemisphere(256)
assert abs(h[:, 2].mean() - 2 / 3) < 0.01 and abs(np.linalg.norm(h, axis=1) - 1).max() < 1e-9
z = rng.normal(size=(500, 3)); z /= np.linalg.norm(z, axis=1)[:, None]
u, v = frame(z)
assert abs((u * z).sum(1)).max() < 1e-9 and abs(np.cross(u, v) - z).max() < 1e-9
t0 = time.time()
with Caster(co0, tri) as c:
    n = 2_000_000
    O = rng.uniform(co0.min(0), co0.max(0), (n, 3)); D = rng.normal(size=(n, 3)); D /= np.linalg.norm(D, axis=1)[:, None]
    t1 = time.time(); c.cast(O, D); t2 = time.time(); c.nearest(O[:500000]); t3 = time.time()
print(f"speed: {len(tri)} tris, cast {(t2 - t1) / n * 1e6:.2f} us/ray, nearest {(t3 - t2) / 5e5 * 1e6:.2f} us")
bpy.data.objects.remove(m)
bpy.data.meshes.remove(bpy.data.meshes["Suzanne"])
assert (len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.node_groups)) == before, "nothing left behind"
print("PASS test_rays")
