"""Procedural sculpt brushes: deterministic numpy vertex deformation along stroke paths (no Sculpt Mode, no bpy.ops).

Brushes: draw clay crease inflate pinch smooth flatten grab. Works on the object's mesh data (vertex
positions), so give it enough vertices: voxel remesh / subdivide / apply Multires first. Detail made
here can move to a retopo with `multires_reshape`. Dabs: resampled along the path every
spacing*radius, projected to the surface (BVH), vertices gathered by KDTree within radius, falloff
weights, area normal/plane from the neighbours, deltas applied in numpy, normals recomputed per stroke.
Stroke spec (dict, JSON list in --strokes file):
  brush      draw|clay|crease|inflate|pinch|smooth|flatten|grab
  points     [[x,y,z],...] world metres   OR   curve: "CurveObjectName" (its evaluated polyline)
  radius     metres (world)        strength 0..1 (negative = subtract for draw/clay/inflate/crease)
  falloff    smooth|sphere|sharp|linear (default smooth)     spacing  fraction of radius (default 0.25)
  normal_mode area|vertex (default area)    pinch  0..1 for crease (default 0.5)
  grab_vector [dx,dy,dz] world metres for grab (moves the verts under the first point, uses points[0])
Options: symmetry X|Y|Z (mirror across the object's LOCAL plane; centre the origin first),
  mask_group = vertex group; only vertices IN the group (weight scales effect) are deformed.
Usage:
  blender -b f.blend -P sculpt_brush.py -- --objects Head --strokes strokes.json [--symmetry X] [--save out.blend]
  MCP: import sculpt_brush; print(sculpt_brush.run(objects=["Head"], strokes=[{"brush":"draw","points":[[0,0,1]],"radius":0.2,"strength":0.5}]))
"""
import json
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

BRUSHES = ("draw", "clay", "crease", "inflate", "pinch", "smooth", "flatten", "grab")
MAX_DABS = 20000
_AXIS = {"X": 0, "Y": 1, "Z": 2}


def _falloff(t, kind):
    t = np.clip(t, 0.0, 1.0)
    if kind == "smooth":
        return 1.0 - (3 * t * t - 2 * t * t * t)
    if kind == "sphere":
        return np.sqrt(np.maximum(0.0, 1.0 - t * t))
    if kind == "sharp":
        return (1.0 - t) ** 2
    if kind == "linear":
        return 1.0 - t
    raise ValueError(f"unknown falloff {kind}")


def _non_manifold(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    n = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    return n


def _poly_topology(me):
    """(loop->vertex, loop->polygon, poly loop counts); polygons, not triangles, keep mirror symmetry."""
    lv = np.empty(len(me.loops), dtype=np.int64)
    me.loops.foreach_get("vertex_index", lv)
    cnt = np.empty(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("loop_total", cnt)
    return lv, np.repeat(np.arange(len(cnt)), cnt)


def _vertex_normals(co, poly):
    """Area-weighted vertex normals from polygon Newell normals (numpy, deterministic, mirror-symmetric)."""
    lv, lp = poly
    nxt = np.roll(np.arange(len(lv)), -1)
    # next loop of the same polygon: last loop of each polygon wraps to its first loop
    first = np.zeros(len(lp), dtype=bool)
    first[1:] = lp[1:] != lp[:-1]
    first[0] = True
    starts = np.flatnonzero(first)
    ends = np.append(starts[1:], len(lv))
    nxt = np.arange(1, len(lv) + 1)
    nxt[ends - 1] = starts
    a, b = co[lv], co[lv[nxt]]
    cr = np.stack([(a[:, 1] - b[:, 1]) * (a[:, 2] + b[:, 2]),
                   (a[:, 2] - b[:, 2]) * (a[:, 0] + b[:, 0]),
                   (a[:, 0] - b[:, 0]) * (a[:, 1] + b[:, 1])], axis=1)
    fn = np.zeros((len(starts), 3))
    np.add.at(fn, lp, cr)  # Newell normal, magnitude = 2 * area
    vn = np.zeros_like(co)
    np.add.at(vn, lv, fn[lp])
    ln = np.sqrt((vn ** 2).sum(axis=1))
    ln[ln < 1e-20] = 1.0
    return vn / ln[:, None]


def _csr(me, n):
    ed = np.empty(len(me.edges) * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", ed)
    ed = ed.reshape(-1, 2)
    a = np.concatenate([ed[:, 0], ed[:, 1]])
    b = np.concatenate([ed[:, 1], ed[:, 0]])
    order = np.lexsort((b, a))
    a, b = a[order], b[order]
    deg = np.bincount(a, minlength=n)
    indptr = np.concatenate([[0], np.cumsum(deg)])
    return indptr, b, deg


def _neighbour_mean(co, idx, indptr, nbrs, deg):
    d = deg[idx]
    ok = d > 0
    idx, d = idx[ok], d[ok]
    ends = np.cumsum(d)
    begins = ends - d
    offs = np.repeat(indptr[idx] - begins, d) + np.arange(ends[-1] if len(ends) else 0)
    sums = np.add.reduceat(co[nbrs[offs]], begins, axis=0) if len(idx) else np.zeros((0, 3))
    return idx, sums / d[:, None]


def _path(stroke, mw_inv, mscale):
    """Local-space dab centres along the stroke."""
    if stroke.get("curve"):
        cob = bpy.data.objects[stroke["curve"]]
        dg = bpy.context.evaluated_depsgraph_get()
        ev = cob.evaluated_get(dg)
        m = ev.to_mesh()
        try:
            world = [cob.matrix_world @ v.co for v in m.vertices]
        finally:
            ev.to_mesh_clear()
    else:
        world = [Vector(p) for p in stroke["points"]]
    if not world:
        raise ValueError("stroke has no points")
    pts = np.array([tuple(mw_inv @ p) for p in world], dtype=np.float64)
    step = max(1e-6, float(stroke.get("spacing", 0.25)) * float(stroke["radius"]) / mscale)
    if len(pts) == 1 or stroke["brush"] == "grab":
        return pts[:1]
    seg = np.sqrt((np.diff(pts, axis=0) ** 2).sum(axis=1))
    cum = np.concatenate([[0], np.cumsum(seg)])
    total = cum[-1]
    n = int(total / step) + 1
    if n > MAX_DABS:
        raise ValueError(f"stroke needs {n} dabs (> {MAX_DABS}); raise spacing/radius or shorten it")
    s = np.arange(n) * step
    if total - s[-1] > 1e-9:
        s = np.append(s, total)
    out = np.stack([np.interp(s, cum, pts[:, k]) for k in range(3)], axis=1)
    return out


def _dab(co, vn, ctx, st, center, grab_vec, project=True):
    """Return (idx, delta, surface_centre) for one dab at local `center` on the pre-dab state.
    project=False uses `center` as-is (mirrored dabs reuse the mirrored projection: exact symmetry)."""
    r = ctx["radius"]
    brush = st["brush"]
    empty = (np.zeros(0, dtype=np.int64), np.zeros((0, 3)))
    if project:
        _loc, _nrm, _fi, dist = ctx["bvh"].find_nearest(Vector(center))
        if _loc is None:
            return (*empty, None)
        c = np.array(_loc, dtype=np.float64)
    else:
        c = np.asarray(center, dtype=np.float64)
        _nrm = (0.0, 0.0, 1.0)
    hits = ctx["kd"].find_range(Vector(c), r)
    if not hits:
        return (*empty, c)
    hits.sort(key=lambda h: h[1])
    idx = np.array([h[1] for h in hits], dtype=np.int64)
    d = np.array([h[2] for h in hits], dtype=np.float64)
    w = _falloff(d / r, ctx["falloff"]) * ctx["mask"][idx]
    wsum = w.sum()
    if wsum <= 1e-12:
        return (*empty, c)
    p = co[idx]
    if ctx["normal_mode"] == "vertex":
        nrm = vn[idx]
    else:
        an = (vn[idx] * w[:, None]).sum(axis=0)
        ln = float(np.sqrt(an[0] * an[0] + an[1] * an[1] + an[2] * an[2]))  # no BLAS: alignment-stable
        an = an / ln if ln > 1e-12 else np.array(_nrm, dtype=np.float64)
        nrm = np.broadcast_to(an, p.shape)
    pc = (p * w[:, None]).sum(axis=0) / wsum  # area plane centre
    strength = ctx["strength"]
    sp = ctx["spacing"]
    amt = strength * r * sp  # signed displacement scale per dab (strength 1, straight stroke: ~0.8*radius deep)
    pos = abs(strength)
    delta = np.zeros_like(p)
    if brush == "draw":
        delta = nrm * (w * amt)[:, None]
    elif brush == "inflate":
        delta = vn[idx] * (w * amt)[:, None]
    elif brush == "clay":
        h = ((p - pc) * nrm).sum(axis=1)
        off = amt * 0.5
        delta = -nrm * (np.clip(w * 0.5, 0, 1) * (h - off))[:, None]
    elif brush in ("crease", "pinch"):
        tang = c - p
        tang = tang - nrm * (tang * nrm).sum(axis=1)[:, None]
        k = ctx["pinch"] if brush == "crease" else 1.0
        delta = tang * np.clip(w * pos * sp * 2.0 * k, 0, 1)[:, None]
        if brush == "crease":
            delta = delta - nrm * (w * amt)[:, None]
    elif brush == "flatten":
        h = ((p - pc) * nrm).sum(axis=1)
        delta = -nrm * (np.clip(w * pos * 0.5, 0, 1) * h)[:, None]
    elif brush == "smooth":
        ii, mean = _neighbour_mean(co, idx, ctx["indptr"], ctx["nbrs"], ctx["deg"])
        sel = np.isin(idx, ii)
        delta = np.zeros_like(p)
        delta[sel] = (mean - p[sel]) * np.clip(w[sel] * pos * 0.5, 0, 1)[:, None]
    elif brush == "grab":
        delta = np.broadcast_to(grab_vec, p.shape) * w[:, None]
    return idx, delta, c


def _brush_obj(ob, strokes, symmetry, mask_group):
    me = ob.data
    n = len(me.vertices)
    if n == 0:
        raise ValueError(f"{ob.name}: empty mesh")
    mw = ob.matrix_world
    mw_inv = mw.inverted()
    mscale = float(np.mean(np.abs(mw.to_scale())))
    rot_inv = mw_inv.to_3x3()
    co = np.empty(n * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    mask = np.ones(n)
    if mask_group:
        vg = ob.vertex_groups.get(mask_group)
        if vg is None:
            raise KeyError(f"{ob.name}: vertex group '{mask_group}' not found")
        mask = np.zeros(n)
        for v in me.vertices:
            for g in v.groups:
                if g.group == vg.index:
                    mask[v.index] = g.weight
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", tri)
    tri = tri.reshape(-1, 3)
    indptr, nbrs, deg = _csr(me, n)
    poly = _poly_topology(me)
    nm_before = _non_manifold(me)
    sym = _AXIS[symmetry.upper()] if symmetry else None
    report = []
    for si, st in enumerate(strokes):
        brush = st.get("brush")
        if brush not in BRUSHES:
            raise ValueError(f"stroke {si}: unknown brush {brush!r} (use {BRUSHES})")
        if "radius" not in st:
            raise ValueError(f"stroke {si}: radius required")
        radius = float(st["radius"]) / mscale
        ctx = {
            "radius": radius, "falloff": st.get("falloff", "smooth"), "strength": float(st.get("strength", 0.5)),
            "spacing": float(st.get("spacing", 0.25)), "normal_mode": st.get("normal_mode", "area"),
            "pinch": float(st.get("pinch", 0.5)), "mask": mask, "indptr": indptr, "nbrs": nbrs, "deg": deg,
        }
        _falloff(np.array([0.5]), ctx["falloff"])  # validate
        me.vertices.foreach_set("co", co.ravel())
        me.update()
        vn = _vertex_normals(co, poly)  # own numpy pass: Blender's threaded normals are not bit-stable
        ctx["bvh"] = BVHTree.FromPolygons([tuple(v) for v in co], [tuple(t) for t in tri], epsilon=0.0)
        kd = KDTree(n)
        for i in range(n):
            kd.insert(Vector(co[i]), i)
        kd.balance()
        ctx["kd"] = kd
        gv = np.zeros(3)
        if brush == "grab":
            gv = np.array(rot_inv @ Vector(st.get("grab_vector", [0, 0, 0])), dtype=np.float64)
        centres = _path(st, mw_inv, mscale)
        start = co.copy()
        touched = np.zeros(n, dtype=bool)
        for c in centres:
            acc = np.zeros_like(co)  # both mirrored dabs read the same pre-dab state
            idx, delta, cs = _dab(co, vn, ctx, st, c, gv)
            if len(idx):
                np.add.at(acc, idx, delta)
                touched[idx] = True
            if sym is not None and cs is not None and abs(cs[sym]) > 1e-9:
                c2, g2 = cs.copy(), gv.copy()
                c2[sym], g2[sym] = -c2[sym], -g2[sym]
                idx, delta, _ = _dab(co, vn, ctx, st, c2, g2, project=False)
                if len(idx):
                    np.add.at(acc, idx, delta)
                    touched[idx] = True
            co = co + acc
        disp = np.sqrt(((co - start) ** 2).sum(axis=1))[touched] * mscale
        me.vertices.foreach_set("co", co.ravel())
        me.update()
        report.append({
            "stroke": si, "brush": brush, "dabs": int(len(centres) * (2 if sym is not None else 1)),
            "verts_touched": int(touched.sum()),
            "max_disp": float(disp.max()) if disp.size else 0.0,
            "mean_disp": float(disp.mean()) if disp.size else 0.0,
        })
    if not np.all(np.isfinite(co)):
        raise ArithmeticError(f"{ob.name}: non-finite vertex positions after sculpt")
    me.update()
    return {"strokes": report, "non_manifold_before": nm_before, "non_manifold_after": _non_manifold(me)}


def run(objects=None, strokes=None, symmetry=None, mask_group=None, seed=0, save=None, **_):
    """seed is accepted for API stability; the algorithm has no randomness (same input -> same output)."""
    if isinstance(strokes, str):
        with open(bpy.path.abspath(strokes), encoding="utf-8") as f:
            strokes = json.load(f)
    if isinstance(strokes, dict):
        strokes = strokes.get("strokes", [])
    if not strokes:
        raise ValueError("no strokes given")
    if symmetry and symmetry.upper() not in _AXIS:
        raise ValueError("symmetry must be X, Y or Z")
    bx.object_mode()
    out = {}
    for ob in bx.objects(objects):
        out[ob.name] = _brush_obj(ob, strokes, symmetry, mask_group)
    bpy.context.view_layer.update()
    return {"ok": True, "objects": out}


if __name__ == "__main__":
    p = bx.add_common(bx.parser(__doc__))
    p.add_argument("--strokes", required=True, help="JSON file: list of stroke dicts")
    p.add_argument("--symmetry", default=None, choices=["X", "Y", "Z"])
    p.add_argument("--mask-group", dest="mask_group", default=None)
    p.add_argument("--seed", type=int, default=0)
    bx.cli(run, p)
