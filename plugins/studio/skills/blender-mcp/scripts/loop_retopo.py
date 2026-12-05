"""Loop retopo: clean quad topology over a dense sculpt with concentric edge loops around eyes/mouth, X symmetry, budgeted.

Practitioner method, scripted: (1) half of the sculpt (X>=0) -> QuadriFlow quad base (the cap on the mirror plane is
cut away, so the seam is exact), mirror + weld; (2) per feature a disc of base faces is carved out and replaced by
`rings` concentric ellipse loops (same vertex count as the hole, bridged = pure quads, poles stay OUTSIDE the zone)
and a grid-filled centre; (3) shrinkwrap (nearest surface) + tangent Laplacian relax with the feature rings locked;
(4) X-pair symmetrise, normals out, self-check, preview. Faces <= budget (the QuadriFlow target is re-fitted).
Features look along -Y (front view): eyes, mouth, nostrils. Not for ears/back-of-head loops.
Usage:
  blender -b sculpt.blend -P loop_retopo.py -- --objects Sculpt --budget 3000 --features feats.json
      [--auto-features front_shaded.png --dims dims.json] [--relax 14] [--voxel 0.006] [--name Retopo]
      [--preview out.png] [--save out.blend]
  MCP: import loop_retopo as lr; lr.run(objects=["Sculpt"], features=[{...}], budget=3000)
features (JSON list): {"name":"eyeL","center":[x,(y),z],"radii":[rx,rz],"rings":4,"inner":0.3,"zone":true,"mirror":"X"}
  center y optional (ray-cast along +Y). radii = OUTER radius (m) of the carved disc; the loops sit at radius
  radii*(1 .. inner), `rings` loops + a grid-filled centre. mirror "X" adds the -X twin. zone=true: self-check counts
  loops/poles for it. Measuring a feature from the ORTHO FRONT view (front_shaded.png, dims.json orthographic_views):
  x = (u - W/2)/ppm, z = z_bbox_center + (H/2 - v)/ppm (u,v = pixel col,row from the top, ppm = pixels_per_metre);
  radii = lid/lip outline radius in px / ppm * ~1.7 (the disc must hold the whole deforming zone). --auto-features
  finds eye/mouth centres from the darkest concavities of that image (accuracy ~1-2 mm; check the result).
Returns: faces, quad_pct, loops{feature:n}, zone_poles{feature:n}, p95_pct_diag, symmetry, preview.
"""
import json
import math
import os
import sys
from collections import defaultdict

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402
import polymodel as pm  # noqa: E402

DEF_EYE = {"radii": [0.0325, 0.0325], "rings": 4, "inner": 0.2, "zone": True, "mirror": "X"}
DEF_MOUTH = {"radii": [0.0245, 0.0125], "rings": 4, "inner": 0.24, "zone": True}


def _ctx(ob):
    return bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob], selected_editable_objects=[ob])


# ---------------------------------------------------------------- sculpt BVH + front ray
class Surf:
    def __init__(self, ob):
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.transform(ob.matrix_world)
        bm.verts.ensure_lookup_table()
        self.V = np.array([v.co[:] for v in bm.verts], np.float64)
        tris = bm.calc_loop_triangles()
        self.T = np.array([[l.vert.index for l in t] for t in tris], np.int64)
        self.bvh = BVHTree.FromBMesh(bm)
        bm.free()
        self.lo, self.hi = self.V.min(0), self.V.max(0)
        self.diag = float(np.linalg.norm(self.hi - self.lo))

    def ray_y(self, x, z):
        """First surface point seen from the front (-Y) looking +Y at (x, z); None if the ray misses."""
        h = self.bvh.ray_cast(Vector((x, self.lo[1] - 0.05, z)), Vector((0, 1, 0)))
        return h[0] if h[0] is not None else None

    def near(self, p):
        h = self.bvh.find_nearest(p)
        return h[0] if h[0] is not None else p


# ---------------------------------------------------------------- QuadriFlow half base
def _half_base(surf_ob, target, voxel):
    """Quad mesh (bmesh, world space) of the X>=0 half: bisect, cap, voxel, QuadriFlow, cap faces removed, seam on x=0."""
    from mathutils import Vector as V
    bm = bmesh.new()
    bm.from_mesh(surf_ob.data)
    bm.transform(surf_ob.matrix_world)
    bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces), dist=1e-6, plane_co=V((0, 0, 0)),
                           plane_no=V((1, 0, 0)), clear_inner=True)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-7)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bnd = [e for e in bm.edges if e.is_boundary]
    r = bmesh.ops.holes_fill(bm, edges=bnd, sides=len(bnd) + 2)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new("_lr_half")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("_lr_half", me)
    bpy.context.scene.collection.objects.link(ob)
    try:
        me.remesh_voxel_size = voxel
        with _ctx(ob):
            bpy.ops.object.voxel_remesh()
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.triangulate(bm, faces=list(bm.faces))
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(me)
        bm.free()
        with _ctx(ob):
            res = bpy.ops.object.quadriflow_remesh(mode="FACES", target_faces=int(target), seed=0, use_mesh_symmetry=False,
                                                   use_preserve_sharp=True)
        if res != {"FINISHED"}:
            # 5.2.x QuadriFlow rejects small heads (~0.3 m) at fine voxels as non-manifold; it runs at x3 scale
            # (x10 breaks the feature carve downstream, so scale back before anything else touches the mesh).
            from mathutils import Matrix
            me.transform(Matrix.Scale(3.0, 4))
            with _ctx(ob):
                res = bpy.ops.object.quadriflow_remesh(mode="FACES", target_faces=int(target), seed=0,
                                                       use_mesh_symmetry=False, use_preserve_sharp=True)
            me.transform(Matrix.Scale(1.0 / 3.0, 4))
        if res != {"FINISHED"}:
            raise RuntimeError("quadriflow failed on the voxel half at x1 and x3 (try another --voxel, e.g. 0.005-0.008)")
        bm = bmesh.new()
        bm.from_mesh(me)
    finally:
        bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(me)
    bm.normal_update()
    cap = [f for f in bm.faces if abs(f.normal.x) > 0.9 and all(abs(v.co.x) < 0.35 * voxel for v in f.verts)]
    bmesh.ops.delete(bm, geom=cap, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.verts.ensure_lookup_table()
    for _ in range(6):                                  # seam hygiene: corner quads -> tris, strip quads out
        corner = [v for v in bm.verts if len(v.link_edges) == 2 and all(e.is_boundary for e in v.link_edges)]
        if corner:
            bmesh.ops.dissolve_verts(bm, verts=corner)
        strip = [f for f in bm.faces if sum(1 for e in f.edges if e.is_boundary) >= 2]
        pinch = [v for v in bm.verts if sum(1 for e in v.link_edges if e.is_boundary) > 2]
        strip += [f for v in pinch for f in v.link_faces if any(e.is_boundary for e in f.edges)]
        if strip:
            bmesh.ops.delete(bm, geom=list(set(strip)), context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        if not corner and not strip:
            break
    bm.verts.ensure_lookup_table()
    seam = [v for v in bm.verts if any(e.is_boundary for e in v.link_edges)]
    for v in seam:
        v.co.x = 0.0
    sset = set(seam)
    for v in bm.verts:
        if v not in sset and v.co.x < 0.0008:
            v.co.x = 0.0008
    return bm, len(cap)


def _mirror_weld(bm):
    dup = bmesh.ops.duplicate(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces))["geom"]
    for g in dup:
        if isinstance(g, bmesh.types.BMVert):
            g.co.x = -g.co.x
    bmesh.ops.reverse_faces(bm, faces=[g for g in dup if isinstance(g, bmesh.types.BMFace)])
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()


# ---------------------------------------------------------------- carve + ring patch
def _components(faces):
    """Edge-connected components of a face set (list of sets), deterministic by face index."""
    left, comps = set(faces), []
    for f in sorted(faces, key=lambda f: f.index):
        if f not in left:
            continue
        comp, st = {f}, [f]
        left.discard(f)
        while st:
            g = st.pop()
            for e in g.edges:
                for h in e.link_faces:
                    if h in left:
                        left.discard(h)
                        comp.add(h)
                        st.append(h)
        comps.append(comp)
    return comps


def _region_loop(bm, region):
    """Ordered vertex list of the single simple boundary loop of `region` (set of faces), or None."""
    edges = [e for f in region for e in f.edges if sum(1 for h in e.link_faces if h in region) == 1]
    adj = defaultdict(list)
    for e in edges:
        for v in e.verts:
            adj[v].append(e)
    if not edges or any(len(a) != 2 for a in adj.values()):
        return None
    start = min(adj, key=lambda v: v.index)
    loop, prev, cur = [start], None, start
    while True:
        nxt = next(e for e in adj[cur] if e is not prev)
        prev, cur = nxt, nxt.other_vert(cur)
        if cur is start:
            break
        loop.append(cur)
        if len(loop) > len(edges):
            return None
    return loop if len(loop) == len(edges) else None


def _grow_fix(bm, region, seed, shrink=False):
    """Make `region` a topological disc: absorb enclosed islands, repair pinched boundary vertices (by adding the faces
    around them, or with shrink=True by dropping them and keeping the seed's component)."""
    for _ in range(40):
        rest = _components(set(bm.faces) - region)
        if len(rest) > 1:
            rest.sort(key=len)
            for c in rest[:-1]:
                region |= c
            continue
        cnt = defaultdict(int)
        for f in region:
            for e in f.edges:
                if sum(1 for h in e.link_faces if h in region) == 1:
                    for v in e.verts:
                        cnt[v] += 1
        bad = [v for v, n in cnt.items() if n != 2]
        if not bad:
            return region
        for v in bad:
            if shrink:
                region.difference_update(v.link_faces)
            else:
                region.update(v.link_faces)
        if shrink:
            region = next((c for c in _components(region) if seed in c), set())
            if not region:
                return region
    return region


def _carve_patch(bm, surf, feat, lk, fid):
    """Replace the base faces around feat['center'] by concentric ellipse rings. Returns info dict."""
    for s in (bm.verts, bm.edges, bm.faces):
        s.index_update()
    cx, cy, cz = feat["center"]
    rx, rz = feat["radii"]
    rings, s_in = int(feat.get("rings", 4)), float(feat.get("inner", 0.3))
    core = feat.get("core")                              # optional guide curve [[x,z],...]: patch = band of half-width radii[0] around it
    C = np.array(core, float) if core else None

    def cnear(p, q):
        """(distance, nearest core point x, z) of (p, q) to the guide polyline."""
        best = (1e9, 0.0, 0.0)
        for a, b in zip(C[:-1], C[1:]):
            ab = b - a
            t = min(1.0, max(0.0, float((p - a[0]) * ab[0] + (q - a[1]) * ab[1]) / max(float(ab @ ab), 1e-12)))
            c = a + t * ab
            d = math.hypot(p - c[0], q - c[1])
            if d < best[0]:
                best = (d, float(c[0]), float(c[1]))
        return best

    if core:
        ny = lambda p, q: cnear(p, q)[0] / rx
    else:
        ny = lambda p, q: math.hypot((p - cx) / rx, (q - cz) / rz)
    front_only = bool(feat.get("front_only"))

    def on_front(f):
        c = f.calc_center_median()
        h = surf.ray_y(c.x, c.z)
        if front_only and f.normal.y > 0.1:
            return False
        if any(v[lk] or any(e.other_vert(v)[lk] for e in v.link_edges) for v in f.verts):   # keep 1 face clear of earlier rings
            return False
        return h is not None and abs(c.y - h.y) < 0.012

    fc = [(f, f.calc_center_median()) for f in bm.faces]
    front = [(f, ny(c.x, c.z)) for f, c in fc if ny(c.x, c.z) <= 1.0 and on_front(f)]
    if not front:
        raise ValueError(f"feature {feat['name']}: no base faces inside the disc (centre/radii off the surface?)")
    best, diag = None, []
    for shrink, thr in [(s, t) for t in (0.93, 0.88, 0.97, 0.84, 1.0, 0.8, 0.76, 0.72, 0.68, 0.64, 0.6) for s in (False, True)]:
        cand = [f for f, r in front if r <= thr]       # grid_fill wants a loop length divisible by 4: try cut radii
        if not cand:
            continue
        cs = set(cand)
        seed = min((fr for fr in front if fr[0] in cs), key=lambda fr: (fr[1], fr[0].index))[0]
        region = next((c for c in _components(cand) if seed in c), None)
        region = _grow_fix(bm, set(region), seed, shrink)
        loop = _region_loop(bm, region) if region else None
        diag.append((thr, shrink, len(cand), len(region or ()), None if loop is None else len(loop)))
        if loop is None or len(loop) < 8:
            continue
        if best is None:
            best = (region, loop)
        if len(loop) % 4 == 0:
            best = (region, loop)
            break
    if best is None:
        raise ValueError(f"feature {feat['name']}: carved region is not a clean disc (try other radii); tried (thr,shrink,cand,region,loop)={diag}")
    region, loop = best
    n = len(loop)
    # winding in the (x,z) plane and start at the vertex closest to the top (angle 90 deg)
    pts = np.array([[v.co.x, v.co.z] for v in loop])
    area = 0.5 * float(np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1]))
    if area < 0:
        loop = loop[::-1]
    ang = [math.atan2((v.co.z - cz) / rz, (v.co.x - cx) / rx) for v in loop]
    k0 = min(range(n), key=lambda i: (abs(math.remainder(ang[i] - math.pi / 2, 2 * math.pi)), i))
    loop = loop[k0:] + loop[:k0]
    th0 = ang[k0]
    if core:                                             # guide-curve patch: keep the loop order, smooth + snap it to the offset curve
        P = np.array([[v.co.x, v.co.z] for v in loop])
        for _ in range(6):
            P = 0.25 * np.roll(P, 1, 0) + 0.5 * P + 0.25 * np.roll(P, -1, 0)
        U, y0 = [], [v.co.y for v in loop]
        for p in P:
            d, qx, qz = cnear(p[0], p[1])
            u = np.array([p[0] - qx, p[1] - qz])
            u = u / max(np.linalg.norm(u), 1e-9)
            U.append((qx, qz, u[0], u[1]))
    bmesh.ops.delete(bm, geom=list(region), context="FACES")
    ringv = [loop]
    # ring radii: geometric, radial step ~ tangential step (square quads, no fan): s' = s * (1 - 2*pi/n); the open
    # centre (grid_filled later) starts at s_in >= 0.4. `rings` is only a cap-free minimum for tiny loops.
    s_in = max(s_in, float(feat.get("min_inner", 0.4)))
    ratio = min(0.93, max(0.6, 1.0 - 2 * math.pi / n))
    ratio = min(ratio, s_in ** (1.0 / int(feat.get("max_rings", 8))))     # at most max_rings rings (no 12-ring stacks on wide mouths)
    svals = [1.0]
    while svals[-1] * ratio > s_in * 0.97 and len(svals) < 12:
        svals.append(svals[-1] * ratio)
    if len(svals) < 2:
        svals = [1.0, s_in]
    rings = len(svals) - 1
    for i in range(rings + 1):
        s = svals[i]
        row = []
        for k in range(n):
            if core:
                qx, qz, ux, uz = U[k]
                x, z = qx + s * rx * ux, qz + s * rx * uz
                h = surf.ray_y(x, z)
                p = h if h is not None else Vector((x, y0[k], z))
            else:
                t = th0 + 2 * math.pi * k / n
                x, z = cx + s * rx * math.cos(t), cz + s * rz * math.sin(t)
                h = surf.ray_y(x, z)
                p = h if h is not None else Vector((x, cy, z))
            if i == 0:
                loop[k].co = p
                row.append(loop[k])
            else:
                row.append(bm.verts.new(p))
        if i:
            ringv.append(row)
    for row in ringv:
        for v in row:
            v[lk] = fid
    for i in range(len(ringv) - 1):
        a, b = ringv[i], ringv[i + 1]
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    for s in (bm.verts, bm.edges, bm.faces):
        s.index_update()
        s.ensure_lookup_table()
    return {"verts_per_ring": n, "removed": len(region), "added": rings * n}


def _fill_centres(bm, lk):
    """grid_fill every remaining open loop (the innermost ring of each feature). Keeps the lock layer."""
    for _ in range(32):
        loops = pm.boundary_loops(bm)
        if not loops:
            return
        try:
            pm.grid_fill(bm, loops[0])
        except (RuntimeError, ValueError):               # loop length not fillable as a grid: tri fill + join to quads
            bm.verts.ensure_lookup_table()
            loops = pm.boundary_loops(bm)
            new = bmesh.ops.triangle_fill(bm, edges=list(loops[0].edges), use_beauty=True)["geom"]
            fs = [g for g in new if isinstance(g, bmesh.types.BMFace)]
            a = math.radians(70)
            bmesh.ops.join_triangles(bm, faces=fs, angle_face_threshold=a, angle_shape_threshold=a)
    raise RuntimeError("grid_fill did not converge")


# ---------------------------------------------------------------- relax / project / symmetry
def _relax(bm, surf, iters, lk, feats=None):
    """Tangential relax + snap to the sculpt. Inside a feature with front=True the snap is the FRONT ray (keeps eyeball
    bulges and ear cups; nearest-point snapping drops interior verts onto the socket floor = dimple)."""
    fz = [f for f in (feats or []) if f.get("front_relax") and not f.get("core")]

    def snap(p):
        for f in fz:
            # only the open centre of the patch (front_r of the radii): further out lids/rims overhang and a front ray folds the mesh
            if math.hypot((p.x - f["center"][0]) / f["radii"][0], (p.z - f["center"][2]) / f["radii"][1]) <= f.get("front_r", 0.45):
                h = surf.ray_y(p.x, p.z)
                if h is not None:
                    return h
        return surf.near(p)

    for _ in range(iters):
        bm.normal_update()
        mv = {}
        for v in bm.verts:
            if v[lk] or not v.link_edges:
                continue
            avg = sum((e.other_vert(v).co for e in v.link_edges), Vector()) / len(v.link_edges)
            d = avg - v.co
            d -= v.normal * d.dot(v.normal)
            mv[v] = v.co + d * 0.6
        for v, p in mv.items():
            v.co = snap(p)
            if abs(v.co.x) < 1e-5:
                v.co.x = 0.0
    for v in bm.verts:
        if not v[lk]:
            v.co = snap(v.co)
        if abs(v.co.x) < 5e-4:
            v.co.x = 0.0


def _symmetrize(bm):
    """Average mutual X-mirror vertex pairs so the mesh is vertex-for-vertex symmetric."""
    bm.verts.ensure_lookup_table()
    kd = KDTree(len(bm.verts))
    for v in bm.verts:
        kd.insert(v.co, v.index)
    kd.balance()
    med = float(np.median([e.calc_length() for e in bm.edges]))
    done = set()
    for v in bm.verts:
        if v.index in done:
            continue
        m = Vector((-v.co.x, v.co.y, v.co.z))
        j = kd.find(m)[1]
        w = bm.verts[j]
        if kd.find(Vector((-w.co.x, w.co.y, w.co.z)))[1] != v.index or (w.co - m).length > 0.9 * med:
            continue
        if w is v:
            v.co.x = 0.0
        else:
            p = Vector(((v.co.x - w.co.x) / 2, (v.co.y + w.co.y) / 2, (v.co.z + w.co.z) / 2))
            v.co = p
            w.co = Vector((-p.x, p.y, p.z))
        done.update((v.index, j))


# ---------------------------------------------------------------- self-check (same definitions as tests/art_bench/grade_retopo.py)
def edge_loops(bm):
    """Closed edge loops by Blender's rule (continue straight through valence-4 verts between quads)."""
    bm.verts.index_update()
    bm.edges.index_update()
    opp = {}
    for v in bm.verts:
        if len(v.link_edges) != 4 or len(v.link_faces) != 4:
            continue
        if any(len(f.verts) != 4 for f in v.link_faces) or any(len(e.link_faces) != 2 for e in v.link_edges):
            continue
        for e in v.link_edges:
            adj = {e2.index for f in e.link_faces for e2 in f.edges if e2 != e and v in e2.verts}
            rest = [x for x in v.link_edges if x != e and x.index not in adj]
            if len(rest) == 1:
                opp[(v.index, e.index)] = rest[0]
    seen, loops = set(), []
    for e0 in bm.edges:
        if e0.index in seen:
            continue
        seen.add(e0.index)
        a, b = e0.verts
        ring, chain, e, v, closed = [a.index], [e0.index], e0, b, False
        for _ in range(len(bm.edges) + 2):
            if v.index == a.index:
                closed = True
                break
            ring.append(v.index)
            nxt = opp.get((v.index, e.index))
            if nxt is None:
                break
            v = nxt.other_vert(v)
            e = nxt
            chain.append(e.index)
        if closed and len(ring) >= 3 and len(set(ring)) == len(ring):
            loops.append(ring)
            seen.update(chain)
    return loops


def loops_around(V, loops, centre_xz, scale_xz, band, y_front):
    """Loops winding once around centre (x,z scaled by scale_xz), inside the radius band, on the front; distinct radii."""
    found = []
    for ring in loops:
        P = V[ring]
        if (P[:, 1] > y_front).any():
            continue
        q = np.stack([(P[:, 0] - centre_xz[0]) / scale_xz[0], (P[:, 2] - centre_xz[1]) / scale_xz[1]], 1)
        r = np.hypot(q[:, 0], q[:, 1])
        if r.min() < band[0] or r.max() > band[1]:
            continue
        ang = np.unwrap(np.arctan2(q[:, 1], q[:, 0]))
        d = np.angle(np.exp(1j * (ang[0] - ang[-1])))
        wind = (ang[-1] - ang[0] + d) / (2 * math.pi)
        if abs(abs(round(wind)) - 1) > 0 or abs(wind - round(wind)) > 0.25:
            continue
        el = np.linalg.norm(P - np.roll(P, 1, 0), axis=1)
        found.append({"rmean": float(r.mean()), "edge": float(np.median(el))})
    found.sort(key=lambda x: x["rmean"])
    out = []
    for f in found:
        if out and abs(f["rmean"] - out[-1]["rmean"]) * min(scale_xz) < 0.5 * f["edge"]:
            continue
        out.append(f)
    return out


def _is_interior(v):
    return len(v.link_edges) > 0 and all(len(e.link_faces) == 2 for e in v.link_edges)


def _sample(V, T, n, seed):
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(T), size=n, p=area / area.sum())
    u, w = rng.random(n), rng.random(n)
    f = u + w > 1
    u[f], w[f] = 1 - u[f], 1 - w[f]
    return a[idx] + (b[idx] - a[idx]) * u[:, None] + (c[idx] - a[idx]) * w[:, None]


def self_check(bm, surf, feats, n_samples=6000):
    """Numbers matching the benchmark grader's definitions: quads, loops/feature, zone poles, p95 distance, symmetry."""
    bm.verts.ensure_lookup_table()
    bm.edges.index_update()
    bm.faces.ensure_lookup_table()
    V = np.array([v.co[:] for v in bm.verts])
    nf = len(bm.faces)
    nq = sum(1 for f in bm.faces if len(f.verts) == 4)
    loops = edge_loops(bm)
    y_front = float(surf.lo[1] + 0.5 * (surf.hi[1] - surf.lo[1]))
    val = np.array([len(v.link_edges) for v in bm.verts])
    inter = np.array([_is_interior(v) for v in bm.verts])
    pole = inter & (val != 4)
    out = {"faces": nf, "verts": len(V), "quad_pct": round(100 * nq / nf, 2), "tris": sum(1 for f in bm.faces if len(f.verts) == 3),
           "ngons": nf - nq - sum(1 for f in bm.faces if len(f.verts) == 3),
           "open_edges": sum(1 for e in bm.edges if len(e.link_faces) != 2),
           "poles": int(pole.sum()), "pole_pct": round(100 * float(pole.sum()) / max(int(inter.sum()), 1), 2),
           "loops": {}, "zone_poles": {}}
    for f in feats:
        if not f.get("zone", True):
            continue
        cx, cz = f["center"][0], f["center"][2]
        rx, rz = f["radii"]
        ls = loops_around(V, loops, (cx, cz), (rx, rz), (0.15, 1.45), y_front)
        out["loops"][f["name"]] = len(ls)
        rr = np.hypot((V[:, 0] - cx) / rx, (V[:, 2] - cz) / rz)
        out["zone_poles"][f["name"]] = int((pole & (rr >= 0.3) & (rr <= 0.97) & (V[:, 1] < y_front)).sum())
    # two-sided p95 distance
    tris = bm.calc_loop_triangles()
    T = np.array([[l.vert.index for l in t] for t in tris], np.int64)
    bvh = BVHTree.FromPolygons(V.tolist(), T.tolist())
    p1 = _sample(V, T, n_samples, 1)
    p2 = _sample(surf.V, surf.T, n_samples, 2)
    d1 = np.array([surf.bvh.find_nearest(Vector(p))[3] for p in p1])
    d2 = np.array([bvh.find_nearest(Vector(p))[3] for p in p2])
    out["p95_pct_diag"] = round(100 * float(np.percentile(np.concatenate([d1, d2]), 95)) / surf.diag, 3)
    kd = KDTree(len(V))
    for i, p in enumerate(V):
        kd.insert(Vector(p), i)
    kd.balance()
    med = float(np.median([e.calc_length() for e in bm.edges]))
    out["symmetry"] = round(sum(kd.find(Vector((-p[0], p[1], p[2])))[2] <= 0.35 * med for p in V) / len(V), 4)
    return out


# ---------------------------------------------------------------- auto features from the front shaded image
def _blur(a, r):
    k = np.ones(2 * r + 1) / (2 * r + 1)
    a = np.apply_along_axis(lambda m: np.convolve(np.pad(m, r, mode="edge"), k, mode="valid"), 0, a)
    return np.apply_along_axis(lambda m: np.convolve(np.pad(m, r, mode="edge"), k, mode="valid"), 1, a)


def auto_features(image, dims):
    """Eye + mouth centres (x, z) from the darkest concavities of the ORTHO FRONT shaded view. `dims` = dims.json dict
    (needs bbox_center, size_xyz, orthographic_views.pixels_per_metre). Returns a features list (eye with mirror X, mouth)."""
    im = bpy.data.images.load(bpy.path.abspath(image), check_existing=False)
    try:
        w, h = im.size
        px = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(px)
    finally:
        bpy.data.images.remove(im)
    L = px.reshape(h, w, 4)[:, :, :3].mean(2)[::-1]                    # row 0 = top
    ppm = float(dims["orthographic_views"]["pixels_per_metre"])
    zc = float(dims["bbox_center"][2])
    zmax = float(dims["bbox_max"][2])
    U, Vv = np.meshgrid(np.arange(w), np.arange(h))
    X = (U + 0.5 - w / 2) / ppm
    Z = zc + (h / 2 - Vv - 0.5) / ppm
    bg = L[0, 0]
    obj = np.abs(L - bg) > 0.02
    D = np.clip(_blur(L, int(0.012 * ppm)) - L, 0, None) * obj                     # darker than the 12 mm neighbourhood
    gy, gx = np.gradient(_blur(L, 1))
    G = np.hypot(gx, gy) * obj
    sc = float(dims["size_xyz"][0]) / 0.2656
    feats = []
    # eyes: dark ring (11-24 mm) around a brighter disc (<8 mm), search the upper face on +X, then average with -X
    def ring_score(cx, cz):
        pad = int(0.026 * sc * ppm)
        u0, v0 = int(w / 2 + cx * ppm), int(h / 2 - (cz - zc) * ppm)
        sl = (slice(max(v0 - pad, 0), v0 + pad), slice(max(u0 - pad, 0), u0 + pad))
        r = np.hypot(X[sl] - cx, Z[sl] - cz)
        ann = (r > 0.015 * sc) & (r < 0.021 * sc)           # the lid outline ring: strongest closed edge around the eye
        return float(G[sl][ann].mean()) if ann.any() else -1.0
    best = {}
    for side in (1, -1):
        cand = []
        for cx in np.arange(0.02, 0.055, 0.001) * sc:
            for cz in np.arange(0.06, 0.16, 0.001) * sc:
                if cz + 0.03 * sc > zmax:
                    continue
                cand.append((ring_score(side * cx, cz), side * cx, cz))
        best[side] = max(cand)
    ex = (abs(best[1][1]) + abs(best[-1][1])) / 2
    ez = (best[1][2] + best[-1][2]) / 2
    feats.append(dict(DEF_EYE, name="eyeR", center=[round(ex, 4), None, round(ez, 4)]))
    # mouth: weighted centroid of the dark pixels on the chin column, below the nose
    win = (np.abs(X) < 0.02 * sc) & (Z > 0.006 * sc) & (Z < 0.036 * sc)
    dm = np.where(win, D, 0.0)
    m = dm > 0.5 * dm.max()
    wgt = dm[m]
    mx, mz = float((X[m] * wgt).sum() / wgt.sum()), float((Z[m] * wgt).sum() / wgt.sum())
    feats.append(dict(DEF_MOUTH, name="mouth", center=[0.0, None, round(mz, 4)]))
    return feats, {"eye_scores": [round(float(best[1][0]), 4), round(float(best[-1][0]), 4)], "eyeR_x": round(float(ex), 4),
                   "eyeL_vs_R_dx_mm": round(float(1000 * (best[1][1] + best[-1][1])), 1), "mouth_x_found": round(mx, 4)}


# ---------------------------------------------------------------- driver
def _expand(feats, surf):
    out = []
    for i, f in enumerate(feats):
        f = dict(f)
        f.setdefault("name", f"feat{i}")
        c = list(f["center"]) + [None] * (3 - len(f["center"]))
        if c[1] is None:
            h = surf.ray_y(c[0], c[2])
            if h is None:
                raise ValueError(f"feature {f['name']}: ray along +Y misses the sculpt at x={c[0]}, z={c[2]}")
            c[1] = h.y
        f["center"] = [float(c[0]), float(c[1]), float(c[2])]
        f["radii"] = [float(f["radii"][0]), float(f["radii"][-1])]
        out.append(f)
        if f.get("mirror") == "X" and abs(c[0]) > 1e-4:
            g = dict(f)
            g["center"] = [-f["center"][0], f["center"][1], f["center"][2]]
            g["name"] = f["name"][:-1] + "L" if f["name"].endswith("R") else f["name"] + "_mirror"
            g.pop("mirror")
            out.append(g)
    return out


def _build(src, surf, feats, target, voxel):
    half, ncap = _half_base(src, target, voxel)
    _mirror_weld(half)
    bm = half
    lk = bm.verts.layers.int.new("lr_lock")
    for v in bm.verts:
        v.co = surf.near(v.co)
        if abs(v.co.x) < 5e-4:
            v.co.x = 0.0
    info = {}
    for fid, f in enumerate(feats, 1):
        info[f["name"]] = _carve_patch(bm, surf, f, lk, fid)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    _fill_centres(bm, lk)
    lk = bm.verts.layers.int.get("lr_lock")
    for f in feats:                                      # front=True: seed the grid-filled centre ON the dome (eyeball) by a front ray;
        if f.get("front") and not f.get("core"):         # nearest-point snapping of a flat fill lands on the socket floor (dimple)
            for v in bm.verts:
                if not v[lk] and math.hypot((v.co.x - f["center"][0]) / f["radii"][0], (v.co.z - f["center"][2]) / f["radii"][1]) <= f.get("front_r", 0.45):
                    h = surf.ray_y(v.co.x, v.co.z)
                    if h is not None:
                        v.co = h
    return bm, lk, info


def run(objects=None, features=None, auto_features=None, dims=None, budget=3000, relax=14, voxel=0.006, name="Retopo",
        preview=None, save=None, seed_target=None, **_):
    bx.object_mode()
    src = bx.objects(objects)[0]
    surf = Surf(src)
    auto = None
    if isinstance(features, str):
        features = json.loads(open(features, encoding="utf-8").read()) if os.path.exists(features) else json.loads(features)
    if auto_features:
        d = json.loads(open(dims, encoding="utf-8").read()) if isinstance(dims, str) else dims
        if not d:
            raise ValueError("--auto-features needs --dims dims.json")
        features, auto = auto_features_fn(auto_features, d)
    if not features:
        raise ValueError("no features: pass --features JSON or --auto-features image --dims dims.json")
    feats = _expand(features, surf)
    target = seed_target or int(budget * 0.55)
    best, pts, aim = None, [], budget * 0.965
    for attempt in range(7):                            # re-fit the QuadriFlow target until faces land in 93-100 % of budget
        bm, lk, info = _build(src, surf, feats, target, voxel)
        n = len(bm.faces)
        pts.append((n, target))
        if n <= budget and (best is None or n > best[3]):
            if best:
                best[0].free()
            best = (bm, lk, info, n, target)
        else:
            bm.free()
        if best and best[3] >= budget * 0.93:
            break
        lo = max((p for p in pts if p[0] <= budget), default=None)
        hi = min((p for p in pts if p[0] > budget), default=None)
        if lo and hi and hi[0] > lo[0]:
            nt = lo[1] + (aim - lo[0]) * (hi[1] - lo[1]) / (hi[0] - lo[0])
        else:
            nt = target * aim / n
        target = max(60, int(round(nt)))
        if any(abs(target - t) < 2 for _, t in pts):
            target += 3
    if best is None:
        raise RuntimeError(f"could not fit the budget {budget}")
    bm, lk, info, n, target = best
    _relax(bm, surf, relax, lk, feats)
    _symmetrize(bm)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    chk = self_check(bm, surf, feats)
    old = bpy.data.objects.get(name)
    if old:
        bpy.data.meshes.remove(old.data) if old.data.users == 1 else None
        if old.name in bpy.data.objects:
            bpy.data.objects.remove(old)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    (src.users_collection[0] if src.users_collection else bpy.context.scene.collection).objects.link(ob)
    res = {"ok": True, "object": name, "budget": budget, "qf_target": target, "features": feats, "patches": info, **chk}
    # Acceptance verdict, so a caller cannot miss a failed feature: >= 2 loops per feature, 0 poles in zones.
    fails = [f"{k}: {v} loop(s) < 2 -> raise its radii (~1.7x the lid/lip outline) or rings"
             for k, v in chk.get("loops", {}).items() if v < 2]
    fails += [f"{k}: {v} pole(s) in the deformation zone -> enlarge the disc so poles fall outside"
              for k, v in chk.get("zone_poles", {}).items() if v]
    res["ac_pass"] = not fails
    res["ac_fails"] = fails
    if fails:
        res["next"] = ("re-run with fixed features (or --auto-features front_shaded.png --dims dims.json); "
                       "do not hand off a failed verdict")
    if auto:
        res["auto"] = auto
    if preview:
        import review_shots as rs
        pv = rs.run(objects=[name], out=preview, views=["front", "three_quarter", "right"], mode="wire", res=720)
        res["preview"] = pv["sheet"]
    return res


auto_features_fn = auto_features


def main():
    p = bx.add_common(bx.parser(__doc__))
    p.add_argument("--features", default=None, help="JSON list or file")
    p.add_argument("--auto-features", dest="auto_features", default=None, help="front shaded ortho PNG (needs --dims)")
    p.add_argument("--dims", default=None, help="dims.json of the case")
    p.add_argument("--budget", type=int, default=3000)
    p.add_argument("--relax", type=int, default=14)
    p.add_argument("--voxel", type=float, default=0.006)
    p.add_argument("--name", default="Retopo")
    p.add_argument("--preview", default=None, help="contact-sheet PNG path (wire over shaded: front, 3/4, side)")
    bx.cli(run, p)


if __name__ == "__main__":
    main()
