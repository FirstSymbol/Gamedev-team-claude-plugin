"""_rays - millions of rays and nearest-surface queries per second from Python, through a throwaway Geometry Nodes tree.

BVHTree.ray_cast costs 3-10 microseconds per ray in a Python loop and uses one core. The Raycast node runs in C++ on all
threads; here it gets a cloud of vertices as ray origins. No GPU, no render engine, same answer every time.

  with Caster(co, tri) as c:              # co (V,3) world positions, tri (F,3) vertex indices
      t, f = c.cast(O, D, length)         # distance (inf = miss) and triangle index (-1 = miss)
      t, f = c.front(O, D, length)        # first triangle whose normal points along +D or against it (see facing)
      d, f = c.nearest(P)                 # distance to the surface and triangle index
"""
import numpy as np

import bpy

CHUNK = 2_000_000


def tri_normals(co, tri):
    n = np.cross(co[tri[:, 1]] - co[tri[:, 0]], co[tri[:, 2]] - co[tri[:, 0]])
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-30)[:, None]


def bary(P, A, B, C):
    """Barycentric coordinates of P (projected into the plane of ABC)."""
    v0, v1, v2 = B - A, C - A, P - A
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-30)
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    return np.stack([1 - v - w, v, w], 1)


def _tree(kind, target):
    ng = bpy.data.node_groups.new("_rays_" + kind, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    info = N.new("GeometryNodeObjectInfo")
    info.inputs["Object"].default_value = target

    def attr(name, dt):
        n = N.new("GeometryNodeInputNamedAttribute")
        n.data_type = dt
        n.inputs["Name"].default_value = name
        return next(o for o in n.outputs if o.enabled and o.name == "Attribute")

    def sock(node, name, side="inputs"):
        return next(s for s in getattr(node, side) if s.name == name and s.enabled)
    if kind == "ray":
        q = N.new("GeometryNodeRaycast")
        q.data_type = "FLOAT"
        L.new(sock(info, "Geometry", "outputs"), sock(q, "Target Geometry"))
        L.new(attr("tid", "FLOAT"), sock(q, "Attribute"))
        try:
            sock(q, "Interpolation").default_value = "Nearest"
        except (StopIteration, TypeError):
            q.mapping = "NEAREST"
        L.new(attr("dir", "FLOAT_VECTOR"), sock(q, "Ray Direction"))
        L.new(attr("len", "FLOAT"), sock(q, "Ray Length"))
        hit, dist, tid = sock(q, "Is Hit", "outputs"), sock(q, "Hit Distance", "outputs"), sock(q, "Attribute", "outputs")
        sw = N.new("GeometryNodeSwitch")
        sw.input_type = "FLOAT"
        L.new(hit, sock(sw, "Switch"))
        sock(sw, "False").default_value = -1.0
        L.new(tid, sock(sw, "True"))
        outs = [("t", dist), ("f", sock(sw, "Output", "outputs"))]
    else:
        q = N.new("GeometryNodeProximity")
        q.target_element = "FACES"
        L.new(sock(info, "Geometry", "outputs"), q.inputs[0])
        s = N.new("GeometryNodeSampleNearestSurface")
        s.data_type = "FLOAT"
        L.new(sock(info, "Geometry", "outputs"), s.inputs[0])
        L.new(attr("tid", "FLOAT"), sock(s, "Value"))
        outs = [("t", sock(q, "Distance", "outputs")), ("f", sock(s, "Value", "outputs"))]
    geo = gi.outputs["Geometry"]
    for name, src in outs:
        st = N.new("GeometryNodeStoreNamedAttribute")
        st.data_type, st.domain = "FLOAT", "POINT"
        sock(st, "Name").default_value = name
        L.new(geo, sock(st, "Geometry"))
        L.new(src, sock(st, "Value"))
        geo = sock(st, "Geometry", "outputs")
    L.new(geo, go.inputs[0])
    return ng


class Caster:
    """Ray and distance queries against one triangle soup. Coordinates are centred and scaled inside, so any world size works."""

    def __init__(self, co, tri):
        self.tri = np.asarray(tri, np.int32).reshape(-1, 3)
        co = np.asarray(co, np.float64).reshape(-1, 3)
        if not len(self.tri):
            raise ValueError("Caster: no triangles")
        lo, hi = co.min(0), co.max(0)
        self.c, self.s = (lo + hi) / 2, 1.0 / max(float(np.linalg.norm(hi - lo)), 1e-12)
        self.co = co
        self.n = tri_normals(co, self.tri)
        me = bpy.data.meshes.new("_rays_target")
        me.vertices.add(len(co))
        me.vertices.foreach_set("co", ((co - self.c) * self.s).astype(np.float32).ravel())
        me.loops.add(self.tri.size)
        me.loops.foreach_set("vertex_index", self.tri.ravel())
        me.polygons.add(len(self.tri))
        me.polygons.foreach_set("loop_start", np.arange(0, self.tri.size, 3, dtype=np.int32))
        me.update(calc_edges=True)
        a = me.attributes.new("tid", "FLOAT", "FACE")  # exact up to 16.7 M triangles
        a.data.foreach_set("value", np.arange(len(self.tri), dtype=np.float32))
        self.ob = bpy.data.objects.new("_rays_target", me)
        bpy.context.scene.collection.objects.link(self.ob)
        self.ob.hide_render = True
        self.trees = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def close(self):
        if self.ob is None:
            return
        me = self.ob.data
        bpy.data.objects.remove(self.ob)
        bpy.data.meshes.remove(me)
        for ng in self.trees.values():
            bpy.data.node_groups.remove(ng)
        self.ob, self.trees = None, {}

    def _run(self, kind, O, D=None, length=None):
        if kind not in self.trees:
            self.trees[kind] = _tree(kind, self.ob)
        ng = self.trees[kind]
        n = len(O)
        t, f = np.empty(n, np.float32), np.empty(n, np.float32)
        for a in range(0, n, CHUNK):
            b = min(a + CHUNK, n)
            me = bpy.data.meshes.new("_rays_points")
            me.vertices.add(b - a)
            me.vertices.foreach_set("co", ((O[a:b] - self.c) * self.s).astype(np.float32).ravel())
            if D is not None:
                me.attributes.new("dir", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", D[a:b].astype(np.float32).ravel())
                me.attributes.new("len", "FLOAT", "POINT").data.foreach_set("value", np.minimum(length[a:b] * self.s, 10.0).astype(np.float32))
            ob = bpy.data.objects.new("_rays_points", me)
            bpy.context.scene.collection.objects.link(ob)
            try:
                md = ob.modifiers.new("q", "NODES")
                md.node_group = ng
                dg = bpy.context.evaluated_depsgraph_get()
                dg.update()
                ev = ob.evaluated_get(dg).data
                if "t" not in ev.attributes:
                    raise RuntimeError("Geometry Nodes ray query returned nothing (modifier disabled or node API changed)")
                ev.attributes["t"].data.foreach_get("value", t[a:b])
                ev.attributes["f"].data.foreach_get("value", f[a:b])
            finally:
                bpy.data.objects.remove(ob)
                bpy.data.meshes.remove(me)
        return t.astype(np.float64) / self.s, np.rint(f).astype(np.int64)

    def cast(self, O, D, length=np.inf):
        """First hit along unit directions D. Returns (distance, triangle); a miss is (inf, -1)."""
        O, D = np.asarray(O, np.float64), np.asarray(D, np.float64)
        D = np.broadcast_to(D, O.shape)
        L = np.broadcast_to(np.asarray(length, np.float64), (len(O),))
        if not len(O):
            return np.empty(0), np.empty(0, np.int64)
        t, f = self._run("ray", O, D, L)
        t[f < 0] = np.inf
        return t, f

    def front(self, O, D, length=np.inf, facing=-1, skip=None, rounds=6):
        """First hit whose triangle normal has sign `facing` against D (-1: the ray meets the front side).

        skip: optional function(ray indices, triangle indices) -> bool array, True = pass through this triangle.
        """
        O, D = np.asarray(O, np.float64), np.broadcast_to(np.asarray(D, np.float64), np.shape(O))
        L = np.array(np.broadcast_to(np.asarray(length, np.float64), (len(O),)))
        T, F = np.full(len(O), np.inf), np.full(len(O), -1, np.int64)
        eps = 2e-6 / self.s
        idx, base = np.arange(len(O)), np.zeros(len(O))
        for _ in range(rounds):
            if not len(idx):
                break
            t, f = self.cast(O[idx] + D[idx] * base[idx][:, None], D[idx], L[idx] - base[idx])
            h = f >= 0
            i, t, f = idx[h], t[h], f[h]
            ok = np.sign((self.n[f] * D[i]).sum(1)) == facing
            if skip is not None:
                ok &= ~np.asarray(skip(i, f), bool)
            T[i[ok]], F[i[ok]] = base[i[ok]] + t[ok], f[ok]
            base[i[~ok]] += t[~ok] + eps
            idx = i[~ok]
            idx = idx[base[idx] < L[idx]]
        return T, F

    def nearest(self, P):
        """Distance to the surface and the nearest triangle."""
        P = np.asarray(P, np.float64)
        if not len(P):
            return np.empty(0), np.empty(0, np.int64)
        return self._run("near", P)

    def bary(self, P, f):
        a = self.co[self.tri[f]]
        return bary(P, a[:, 0], a[:, 1], a[:, 2])


def hemisphere(n, seed=0):
    """n cosine-distributed directions around +Z (stratified, Fibonacci spiral on the disc)."""
    i = np.arange(n) + 0.5
    r, a = np.sqrt(i / n), i * np.pi * (1 + 5 ** 0.5) + seed
    return np.stack([r * np.cos(a), r * np.sin(a), np.sqrt(np.maximum(1 - i / n, 0))], 1)


def frame(n):
    """Two unit vectors orthogonal to each unit normal (Duff et al. 2017)."""
    s = np.where(n[:, 2] >= 0, 1.0, -1.0)
    a = -1.0 / (s + n[:, 2])
    b = n[:, 0] * n[:, 1] * a
    return (np.stack([1 + s * n[:, 0] ** 2 * a, s * b, -s * n[:, 0]], 1), np.stack([b, s + n[:, 1] ** 2 * a, -n[:, 1]], 1))
