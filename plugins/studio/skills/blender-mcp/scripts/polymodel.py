"""Box/poly-modelling toolkit: edit-mode tools (extrude, inset, bevel, bridge, loop cut, knife, spin, ...) as deterministic bmesh calls.

Library first, CLI second. Every op takes a bmesh `bm` plus geometry, edits it in place and returns a `Geo`
(.faces .edges .verts, plus .side/.rim/.cut where meaningful) sorted by position, so steps chain the way a
modeller works: select -> op -> the result is the next selection. bmesh.ops only; no bpy.ops, no mode switch.
Coordinates are the mesh's LOCAL space. Technique recipes: references/editmode-cookbook.md.

API (bm first):  new_bm() obj_bm(ob) bm_to_obj(bm, ob) report(bm)
  select   sel_faces(normal, angle, where, region, material) sel_edges_by_angle(min_deg, max_deg) sel_verts(where, region)
           sel_group(ob, name) edge_loop(edge) edge_ring(edge) boundary_loops(faces) grow(faces) shrink(faces) sel_all(kind)
  build    cube cylinder circle grid  |  transform(verts, move, scale, rotate, pivot) array(geom, count, offset)
  ops      extrude_faces extrude_edges inset bevel_edges bevel_verts bridge loop_cut knife_plane spin screw
           merge_by_distance dissolve_edges dissolve_verts dissolve_limited grid_fill fill_holes fill subdivide
           poke split symmetrize solidify edge_slide delete triangulate to_quads mark recalc_normals
CLI: blender -b f.blend -P polymodel.py -- --objects Name --steps steps.json [--new Name] [--save out.blend]
  steps = JSON list: {"op": "extrude_faces", "on": SELECTOR, "as": "name", ...kwargs}. SELECTOR: a saved name, "last",
  "all", or {"faces": {sel_faces kwargs}} | {"edges": {"min_deg": 30}} | {"loop": {"edge": i}} | {"ring": {"edge": i}} |
  {"boundary": "name"} | {"grow": "name"} | {"shrink": "name"}. A step "report" prints report(bm).
MCP: import polymodel as pm; bm = pm.obj_bm(ob); top = pm.sel_faces(bm, normal=(0,0,1)); r = pm.extrude_faces(bm, top.faces, offset=0.2); pm.bm_to_obj(bm, ob)
"""
import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

EPS = 1e-6


# ---------------------------------------------------------------- result type + ordering
class Geo(dict):
    """Result of an op: faces/edges/verts lists (position-sorted, valid only); extras as keys."""

    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k)

    def __init__(self, faces=(), edges=(), verts=(), **extra):
        super().__init__(faces=list(faces), edges=list(edges), verts=list(verts), **extra)

    def alive(self):
        for k, v in list(self.items()):
            if isinstance(v, list):
                self[k] = [x for x in v if x.is_valid]
        return self

    def __repr__(self):
        return "Geo(" + ", ".join(f"{k}={len(v)}" for k, v in self.items() if isinstance(v, list)) + ")"


def _c(x):
    if isinstance(x, bmesh.types.BMVert):
        return x.co.copy()
    if isinstance(x, bmesh.types.BMEdge):
        return (x.verts[0].co + x.verts[1].co) * 0.5
    return x.calc_center_median()


def _key(x):
    c = _c(x)
    return (round(c.z, 4), round(c.y, 4), round(c.x, 4), x.index)


def _sorted(items):
    return sorted((i for i in items if i.is_valid), key=_key)


def _split(geom):
    """Sort a mixed bmesh geom list into a Geo."""
    return Geo(_sorted(g for g in geom if isinstance(g, bmesh.types.BMFace)),
               _sorted(g for g in geom if isinstance(g, bmesh.types.BMEdge)),
               _sorted(g for g in geom if isinstance(g, bmesh.types.BMVert)))


def _geo_from_faces(faces):
    faces = _sorted(faces)
    edges = {e for f in faces for e in f.edges}
    verts = {v for f in faces for v in f.verts}
    return Geo(faces, _sorted(edges), _sorted(verts))


def _geo_from_edges(edges):
    edges = _sorted(edges)
    return Geo([], edges, _sorted({v for e in edges for v in e.verts}))


def _lookup(bm):
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()


def _p(v):
    return (round(v.co.x, 5), round(v.co.y, 5), round(v.co.z, 5))


def _sig(x):
    return frozenset(_p(v) for v in x.verts)


def _stamp(bm):
    """Snapshot by position (python element wrappers and tags are not reliable across bmesh ops that rebuild geometry)."""
    return ({_p(v) for v in bm.verts}, {_sig(e) for e in bm.edges}, {_sig(f) for f in bm.faces})


def _fresh(bm, snap):
    """Geo of elements whose position signature is not in the snapshot (i.e. created by the op)."""
    return Geo(_sorted(f for f in bm.faces if _sig(f) not in snap[2]), _sorted(e for e in bm.edges if _sig(e) not in snap[1]),
               _sorted(v for v in bm.verts if _p(v) not in snap[0]))


def _as_faces(g):
    return list(g.faces) if isinstance(g, Geo) else list(g)


def _as_edges(g):
    if isinstance(g, Geo):
        if g.edges:
            return list(g.edges)
        return list({e for f in g.faces for e in f.edges})
    return list(g)


def _as_verts(g):
    if isinstance(g, Geo):
        if g.verts:
            return list(g.verts)
        return list({v for e in g.edges for v in e.verts} | {v for f in g.faces for v in f.verts})
    return list(g)


def _all_geom(g):
    out = []
    if isinstance(g, Geo):
        return list(g.faces) + list(g.edges) + list(g.verts)
    return list(g)


# ---------------------------------------------------------------- bmesh <-> object, report
def new_bm():
    return bmesh.new()


def obj_bm(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    _lookup(bm)
    return bm


def bm_to_obj(bm, ob, free=True):
    bm.normal_update()
    bm.to_mesh(ob.data)
    ob.data.update()
    if free:
        bm.free()


def report(bm):
    """Mesh health: counts, tris/quads/ngons, non-manifold edges, loose verts/edges, signed volume (>0 = outward)."""
    tris = sum(1 for f in bm.faces if len(f.verts) == 3)
    quads = sum(1 for f in bm.faces if len(f.verts) == 4)
    vol = 0.0
    for f in bm.faces:
        vs = [v.co for v in f.verts]
        for i in range(1, len(vs) - 1):
            vol += vs[0].dot(vs[i].cross(vs[i + 1])) / 6.0
    return {
        "verts": len(bm.verts), "edges": len(bm.edges), "faces": len(bm.faces),
        "tris": tris, "quads": quads, "ngons": len(bm.faces) - tris - quads,
        "non_manifold": sum(1 for e in bm.edges if not e.is_manifold),
        "boundary": sum(1 for e in bm.edges if e.is_boundary),
        "loose_verts": sum(1 for v in bm.verts if not v.link_edges),
        "loose_edges": sum(1 for e in bm.edges if not e.link_faces),
        "volume": round(vol, 6),
    }


# ---------------------------------------------------------------- selection
def sel_all(bm, kind="faces"):
    return _geo_from_faces(bm.faces) if kind == "faces" else (
        _geo_from_edges(bm.edges) if kind == "edges" else Geo([], [], _sorted(bm.verts)))


def _in_region(p, region):
    lo, hi = region
    return all(lo[i] - EPS <= p[i] <= hi[i] + EPS for i in range(3))


def sel_faces(bm, normal=None, angle=10.0, where=None, region=None, material=None, min_area=None):
    """Faces whose normal is within `angle` deg of `normal`, centre inside bbox `region` ((lo),(hi)), material index,
    area >= min_area and where(face_center)->bool. All given filters must pass. Returns Geo (faces + their edges/verts)."""
    n = Vector(normal).normalized() if normal is not None else None
    cos_t = math.cos(math.radians(angle))
    out = []
    for f in bm.faces:
        if n is not None and f.normal.dot(n) < cos_t:
            continue
        c = f.calc_center_median()
        if region is not None and not _in_region(c, region):
            continue
        if where is not None and not where(c):
            continue
        if material is not None and f.material_index != material:
            continue
        if min_area is not None and f.calc_area() < min_area:
            continue
        out.append(f)
    return _geo_from_faces(out)


def sel_edges_by_angle(bm, min_deg=30.0, max_deg=180.0, region=None):
    """Edges whose dihedral angle (between face normals) is in [min_deg, max_deg]; boundary edges count as 180."""
    out = []
    for e in bm.edges:
        if len(e.link_faces) == 2:
            a = math.degrees(e.calc_face_angle(0.0))
        else:
            a = 180.0
        if min_deg <= a <= max_deg and (region is None or _in_region(_c(e), region)):
            out.append(e)
    return _geo_from_edges(out)


def sel_verts(bm, where=None, region=None):
    out = [v for v in bm.verts if (region is None or _in_region(v.co, region)) and (where is None or where(v.co))]
    return Geo([], [], _sorted(out))


def sel_group(bm, ob, name, min_weight=0.5):
    """Vertices of vertex group `name` with weight >= min_weight (needs `ob` for the group index)."""
    idx = ob.vertex_groups[name].index
    dl = bm.verts.layers.deform.verify()
    return Geo([], [], _sorted(v for v in bm.verts if v[dl].get(idx, 0.0) >= min_weight))


def _next_loop_edge(e, v):
    links = v.link_edges
    if e.is_boundary:
        b = [x for x in links if x is not e and x.is_boundary]
        return b[0] if len(b) == 1 else None
    if len(links) != 4:
        return None
    fe = set(e.link_faces)
    cand = [x for x in links if x is not e and not (set(x.link_faces) & fe)]
    return cand[0] if len(cand) == 1 else None


def edge_loop(bm, edge):
    """Edge loop through `edge` (continues through 4-valence verts; boundary loops follow the boundary). Ordered Geo."""
    seq = [edge]
    seen = {edge}
    for start_v in edge.verts:
        cur, v = edge, start_v
        part = []
        while True:
            nxt = _next_loop_edge(cur, v)
            if nxt is None or nxt in seen:
                break
            part.append(nxt)
            seen.add(nxt)
            v = nxt.other_vert(v)
            cur = nxt
        seq = (part[::-1] + seq) if start_v is edge.verts[0] else (seq + part)
    g = _geo_from_edges(seq)
    g["ordered"] = seq
    return g


def _ring_walk(e, f):
    out, cur, face = [], e, f
    while face is not None and len(face.verts) == 4:
        opp = next((x for x in face.edges if not (set(x.verts) & set(cur.verts))), None)
        if opp is None or opp is e or opp in out:
            break
        out.append(opp)
        nf = [x for x in opp.link_faces if x is not face]
        face = nf[0] if len(opp.link_faces) == 2 and nf else None
        cur = opp
    return out


def edge_ring(bm, edge):
    """Edge ring (parallel edges across quads) through `edge`; Geo with .ordered."""
    fs = list(edge.link_faces)
    a = _ring_walk(edge, fs[0]) if fs else []
    b = _ring_walk(edge, fs[1]) if len(fs) > 1 else []
    seen = set(a)
    cut = next((i for i, x in enumerate(b) if x in seen), len(b))  # closed ring: second walk retraces the first
    b = b[:cut]
    seq = b[::-1] + [edge] + a
    g = _geo_from_edges(seq)
    g["ordered"] = seq
    return g


def _orient_ring(seq):
    """[(edge, a, b)] with a on the same side for every edge of an ordered ring."""
    out = []
    for i, e in enumerate(seq):
        if i == 0:
            out.append((e, e.verts[0], e.verts[1]))
            continue
        pe, pa, _ = out[-1]
        a = e.verts[0]
        for f in set(pe.link_faces) & set(e.link_faces):
            for x in f.edges:
                if pa in x.verts and (e.verts[0] in x.verts or e.verts[1] in x.verts) and x is not pe and x is not e:
                    a = e.verts[0] if e.verts[0] in x.verts else e.verts[1]
        out.append((e, a, e.other_vert(a)))
    return out


def boundary_loops(bm, faces=None):
    """Boundary edge loops of a face region (or, with faces=None, the mesh's open boundary): list of Geo, position-sorted."""
    if faces is None:  # whole-mesh open boundary (after deleting faces / bridging stubs)
        bnd = [e for e in bm.edges if e.is_boundary]
    else:
        fs = set(_as_faces(faces))
        bnd = [e for e in {e for f in fs for e in f.edges} if sum(1 for f in e.link_faces if f in fs) == 1]
    left, loops = set(bnd), []
    while left:
        seed = min(left, key=_key)
        comp, stack = set(), [seed]
        while stack:
            e = stack.pop()
            if e in comp:
                continue
            comp.add(e)
            for v in e.verts:
                stack += [x for x in v.link_edges if x in left and x not in comp]
        left -= comp
        loops.append(_geo_from_edges(comp))
    return sorted(loops, key=lambda g: _key(g.edges[0]))


def grow(bm, faces):
    """Faces plus every face sharing a vertex with them."""
    fs = set(_as_faces(faces))
    for f in list(fs):
        for v in f.verts:
            fs.update(v.link_faces)
    return _geo_from_faces(fs)


def shrink(bm, faces):
    """Drop faces that touch a face outside the region (inverse of grow)."""
    fs = set(_as_faces(faces))
    keep = [f for f in fs if all(x in fs for v in f.verts for x in v.link_faces)]
    return _geo_from_faces(keep)


# ---------------------------------------------------------------- primitives / transforms
def cube(bm, size=1.0, center=(0, 0, 0)):
    """Cube of edge `size` (a scalar or (x,y,z))."""
    s = Vector(size if hasattr(size, "__len__") else (size,) * 3)
    r = bmesh.ops.create_cube(bm, size=1.0)
    verts = r["verts"]
    for v in verts:
        v.co = Vector((v.co.x * s.x, v.co.y * s.y, v.co.z * s.z)) + Vector(center)
    _lookup(bm)
    return _geo_from_faces({f for v in verts for f in v.link_faces})


def cylinder(bm, radius=0.5, depth=1.0, segments=16, center=(0, 0, 0), cap_tris=False, taper=1.0):
    """Z-axis cylinder/cone frustum (taper = top radius / radius), n-gon caps unless cap_tris."""
    r = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=cap_tris, segments=segments, radius1=radius,
                              radius2=radius * taper, depth=depth)
    for v in r["verts"]:
        v.co += Vector(center)
    _lookup(bm)
    return _geo_from_faces({f for v in r["verts"] for f in v.link_faces})


def circle(bm, radius=0.5, segments=16, center=(0, 0, 0), fill=False):
    r = bmesh.ops.create_circle(bm, cap_ends=fill, segments=segments, radius=radius)
    for v in r["verts"]:
        v.co += Vector(center)
    _lookup(bm)
    return _geo_from_edges({e for v in r["verts"] for e in v.link_edges})


def grid(bm, x=4, y=4, size=1.0):
    r = bmesh.ops.create_grid(bm, x_segments=x, y_segments=y, size=size)
    _lookup(bm)
    return _geo_from_faces({f for v in r["verts"] for f in v.link_faces})


def transform(bm, geom, move=(0, 0, 0), scale=(1, 1, 1), rotate_deg=(0, 0, 0), pivot=None):
    """Scale, rotate (XYZ euler, degrees), then move vertices of `geom` about `pivot` (default: their centre)."""
    verts = _as_verts(geom)
    if not verts:
        return Geo()
    p = Vector(pivot) if pivot is not None else sum((v.co for v in verts), Vector()) / len(verts)
    sc = Vector(scale if hasattr(scale, "__len__") else (scale,) * 3)
    rot = Matrix.Identity(3)
    if any(rotate_deg):
        from mathutils import Euler
        rot = Euler([math.radians(a) for a in rotate_deg], "XYZ").to_matrix()
    for v in verts:
        d = v.co - p
        d = Vector((d.x * sc.x, d.y * sc.y, d.z * sc.z))
        v.co = p + rot @ d + Vector(move)
    bm.normal_update()
    return _as_geo(geom, verts)


def _as_geo(geom, verts):
    if isinstance(geom, Geo):
        return geom
    return Geo([], [], _sorted(verts))


def array(bm, geom, count=3, offset=(1, 0, 0), merge_dist=None):
    """Duplicate `geom` (count-1) extra times, each shifted by offset*i (like an Array modifier). Returns all copies."""
    src = _all_geom(geom)
    copies = Geo()
    for i in range(1, count):
        d = bmesh.ops.duplicate(bm, geom=src)["geom"]
        vs = [g for g in d if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, verts=vs, vec=Vector(offset) * i)
        g = _split(d)
        for k in ("faces", "edges", "verts"):
            copies[k] += g[k]
    if merge_dist:
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=merge_dist)
    _lookup(bm)
    return copies.alive()


# ---------------------------------------------------------------- face ops
def _avg_normal(faces):
    n = Vector()
    for f in faces:
        n += f.normal * f.calc_area()
    return n.normalized() if n.length > EPS else Vector((0, 0, 1))


def extrude_faces(bm, faces, offset=0.0, vector=None, individual=False, scale=1.0):
    """Extrude faces along their (averaged, or per-face when individual) normal by `offset`, or by world-local `vector`.
    Negative offset = cut inwards. Returns Geo: faces = new caps, .side = wall faces, edges/verts of the caps."""
    faces = _as_faces(faces)
    if individual:
        caps = bmesh.ops.extrude_discrete_faces(bm, faces=faces)["faces"]
        for f in caps:
            vec = Vector(vector) if vector is not None else f.normal * offset
            bmesh.ops.translate(bm, verts=list(f.verts), vec=vec)
            if scale != 1.0:
                c = f.calc_center_median()
                for v in f.verts:
                    v.co = c + (v.co - c) * scale
        bm.normal_update()
        g = _geo_from_faces(caps)
        g["side"] = []
        return g.alive()
    old_verts = set(bm.verts)
    vec = Vector(vector) if vector is not None else _avg_normal(faces) * offset
    snap = _stamp(bm)
    ret = bmesh.ops.extrude_face_region(bm, geom=faces)["geom"]
    bmesh.ops.delete(bm, geom=[f for f in faces if f.is_valid], context="FACES")  # extrude keeps the originals
    nverts = [g for g in ret if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=nverts, vec=vec)
    if scale != 1.0 and nverts:
        c = sum((v.co for v in nverts), Vector()) / len(nverts)
        for v in nverts:
            v.co = c + (v.co - c) * scale
    nset = set(nverts)
    nf = _fresh(bm, snap).faces
    caps = [f for f in nf if all(_p(v) not in snap[0] for v in f.verts)]
    side = [f for f in nf if any(_p(v) in snap[0] for v in f.verts)]
    bm.normal_update()
    g = _geo_from_faces(caps)
    g["side"] = _sorted(side)
    return g


def extrude_edges(bm, edges, vector=(0, 0, 1)):
    """Extrude edges (or a boundary loop) by `vector`, making a wall of quads. Returns Geo of new edges/verts + faces."""
    edges = _as_edges(edges)
    ret = bmesh.ops.extrude_edge_only(bm, edges=edges)["geom"]
    nv = [g for g in ret if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=nv, vec=Vector(vector))
    bm.normal_update()
    return _split(ret)


def inset(bm, faces, thickness=0.05, depth=0.0, individual=False, even=True, outset=False, boundary=True):
    """Inset faces. Returns Geo: faces = the inner (original) faces, .rim = new border quads. depth>0 raises, <0 sinks."""
    faces = _as_faces(faces)
    if individual:
        rim = bmesh.ops.inset_individual(bm, faces=faces, thickness=thickness, depth=depth,
                                         use_even_offset=even, use_relative_offset=False)["faces"]
    else:
        rim = bmesh.ops.inset_region(bm, faces=faces, thickness=thickness, depth=depth, use_even_offset=even,
                                     use_boundary=boundary, use_outset=outset, use_edge_rail=False)["faces"]
    bm.normal_update()
    g = _geo_from_faces([f for f in faces if f.is_valid])
    g["rim"] = _sorted(rim)
    return g


def poke(bm, faces, offset=0.0, relative=False, center="MEAN"):
    """Poke faces: add a centre vertex and triangle fan. Returns Geo(new tris, verts=the new centre verts)."""
    ret = bmesh.ops.poke(bm, faces=_as_faces(faces), offset=offset, use_relative_offset=relative, center_mode=center)
    g = _geo_from_faces(ret["faces"])
    g["verts"] = _sorted(ret["verts"])
    return g


def solidify(bm, faces, thickness=0.05):
    """Give an open face region thickness (shell). Returns Geo of the new geometry. Closed meshes: use inset/extrude."""
    ret = bmesh.ops.solidify(bm, geom=_as_faces(faces), thickness=thickness)["geom"]
    bm.normal_update()
    return _split(ret)


def triangulate(bm, faces=None, quad="BEAUTY", ngon="BEAUTY"):
    """Triangulate faces (default all) - do it LAST. Returns Geo of the resulting tris."""
    fs = _as_faces(faces) if faces is not None else list(bm.faces)
    r = bmesh.ops.triangulate(bm, faces=fs, quad_method=quad, ngon_method=ngon)
    return _geo_from_faces(r["faces"])


def to_quads(bm, faces=None, angle=40.0):
    """Join tri pairs into quads (angle limits in deg)."""
    fs = _as_faces(faces) if faces is not None else list(bm.faces)
    a = math.radians(angle)
    r = bmesh.ops.join_triangles(bm, faces=fs, angle_face_threshold=a, angle_shape_threshold=a)
    return _geo_from_faces(r["faces"])


# ---------------------------------------------------------------- edge / vertex ops
def bevel_edges(bm, edges, width=0.02, segments=2, profile=0.5, clamp=True, miter=None):
    """Bevel edges (width = offset distance, profile 0.5 = round, ~0.7 convex-ish, 1.0 flat-ish shoulder).
    Returns Geo: faces = bevel faces, edges/verts of the bevel."""
    ret = bmesh.ops.bevel(bm, geom=_as_edges(edges), offset=width, offset_type="OFFSET", segments=segments,
                          profile=profile, affect="EDGES", clamp_overlap=clamp)
    bm.normal_update()
    return Geo(_sorted(ret["faces"]), _sorted(ret["edges"]), _sorted(ret["verts"]))


def bevel_verts(bm, verts, width=0.02, segments=1, profile=0.5, clamp=True):
    """Bevel vertices (chamfer corners / round off points; on a cylinder cap it makes bolt heads)."""
    ret = bmesh.ops.bevel(bm, geom=_as_verts(verts), offset=width, offset_type="OFFSET", segments=segments,
                          profile=profile, affect="VERTICES", clamp_overlap=clamp)
    bm.normal_update()
    return Geo(_sorted(ret["faces"]), _sorted(ret["edges"]), _sorted(ret["verts"]))


def bridge(bm, loop_a, loop_b, cuts=0, twist=0, cyclic=True, merge=False):
    """Bridge two edge loops with quads. cuts = extra rings between. twist rotates the pairing (fix twisted strips).
    Both loops need the same vertex count (or the longer one fans). Returns Geo(faces, edges) of the new strip."""
    ea, eb = _as_edges(loop_a), _as_edges(loop_b)
    va = {v for e in ea for v in e.verts}
    vb = {v for e in eb for v in e.verts}
    snap = _stamp(bm)
    ret = bmesh.ops.bridge_loops(bm, edges=ea + eb, use_pairs=False, use_cyclic=cyclic, use_merge=merge,
                                 merge_factor=0.5, twist_offset=twist)
    faces = ret["faces"]
    if cuts > 0:
        rungs = [e for f in faces for e in f.edges
                 if (e.verts[0] in va and e.verts[1] in vb) or (e.verts[0] in vb and e.verts[1] in va)]
        bmesh.ops.subdivide_edges(bm, edges=list(set(rungs)), cuts=cuts, use_grid_fill=True)
    _lookup(bm)
    bm.normal_update()
    return _geo_from_faces(_fresh(bm, snap).faces)


def loop_cut(bm, ring_edge, cuts=1, slide=0.0):
    """Loop cut across the edge ring through `ring_edge`. slide in -1..1 shifts a single cut toward either end
    (consistent side along the ring). Returns Geo(edges = the new loop edges, verts)."""
    ring = edge_ring(bm, ring_edge)["ordered"]
    orient = [(a.co.copy(), b.co.copy()) for _, a, b in _orient_ring(ring)] if (slide and cuts == 1) else []
    snap = _stamp(bm)
    ret = bmesh.ops.subdivide_edges(bm, edges=ring, cuts=cuts, use_grid_fill=True)
    new_v = _fresh(bm, snap).verts
    if orient:
        t = 0.5 + 0.5 * max(-0.99, min(0.99, slide))
        for nv in new_v:
            for a, b in orient:
                seg = b - a
                p = (nv.co - a).dot(seg) / max(seg.length_squared, EPS)
                if 0 < p < 1 and ((a + seg * p) - nv.co).length < 1e-5:
                    nv.co = a + seg * t
                    break
    bm.normal_update()
    inner = [g for g in ret["geom_inner"] if isinstance(g, bmesh.types.BMEdge)]
    nv_set = set(new_v)
    loop_edges = [e for e in inner if all(v in nv_set for v in e.verts)]
    g = _geo_from_edges(loop_edges or inner)
    g["verts"] = _sorted(nv_set)
    return g


def edge_slide(bm, edges, factor=0.3, toward=(0, 0, 1)):
    """Slide a (loop of) edge(s) sideways along their neighbouring edges, `factor` of that edge's length, toward the
    side that points most along `toward` (local space). Approximates Blender's Edge Slide for loops."""
    edges = _as_edges(edges)
    sel = set(edges)
    t = Vector(toward).normalized()
    moves = {}
    for v in {v for e in edges for v in e.verts}:
        best, bd = None, -2.0
        for x in v.link_edges:
            if x in sel:
                continue
            d = (x.other_vert(v).co - v.co)
            dd = d.normalized().dot(t) if d.length > EPS else -2.0
            if dd > bd:
                best, bd = x, dd
        if best is not None:
            moves[v] = (best.other_vert(v).co - v.co) * max(0.0, min(1.0, factor))
    for v, m in moves.items():
        v.co += m
    bm.normal_update()
    return _geo_from_edges(edges)


def knife_plane(bm, plane_co, plane_no, geom=None, clear=None, dist=1e-5):
    """Cut the mesh with a plane (Bisect). clear = 'inner'|'outer'|None removes one side. Returns Geo: .cut = cut edges/verts
    (use boundary/edge selection of .edges for a following grid_fill or bridge)."""
    src = _all_geom(geom) if geom is not None else list(bm.verts) + list(bm.edges) + list(bm.faces)
    ret = bmesh.ops.bisect_plane(bm, geom=src, dist=dist, plane_co=Vector(plane_co), plane_no=Vector(plane_no),
                                 clear_inner=(clear == "inner"), clear_outer=(clear == "outer"))
    bm.normal_update()
    cut = [g for g in ret["geom_cut"]]
    g = _split(cut)
    g["cut"] = g.edges
    return g


def spin(bm, geom, axis=(0, 0, 1), angle_deg=360.0, steps=16, center=(0, 0, 0), merge=True, merge_dist=1e-5, flip=False):
    """Lathe: revolve edges/verts/faces around an axis through `center`. 360 deg closes the ring and merges the seam.
    Profile in the XZ plane + axis Z gives vases, mugs, bottles, tyres. Returns Geo of the swept faces."""
    src = _all_geom(geom) if isinstance(geom, Geo) else list(geom)
    full = abs(angle_deg) >= 360.0 - 1e-6
    n = steps
    snap = _stamp(bm)
    bmesh.ops.spin(bm, geom=src, cent=Vector(center), axis=Vector(axis), dvec=Vector(),
                   angle=math.radians(angle_deg), steps=n, use_merge=False, use_normal_flip=flip, use_duplicate=False)
    if merge and full:
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=merge_dist)
        junk = [e for e in bm.edges if not e.link_faces]   # axis-collapsed leftovers
        if junk:
            bmesh.ops.delete(bm, geom=junk, context="EDGES")
    _lookup(bm)
    bm.normal_update()
    return _fresh(bm, snap)


def screw(bm, geom, axis=(0, 0, 1), turns=1.0, height=1.0, steps=16, center=(0, 0, 0)):
    """Helix (threads, springs, spiral stairs): spin `turns` revolutions while rising `height` along the axis."""
    src = _all_geom(geom) if isinstance(geom, Geo) else list(geom)
    n = max(1, int(round(steps * turns)))
    dvec = Vector(axis).normalized() * (height / n)
    snap = _stamp(bm)
    bmesh.ops.spin(bm, geom=src, cent=Vector(center), axis=Vector(axis), dvec=dvec,
                   angle=math.radians(360.0 * turns), steps=n, use_merge=False, use_normal_flip=False, use_duplicate=False)
    _lookup(bm)
    bm.normal_update()
    return _fresh(bm, snap)


def merge_by_distance(bm, verts=None, dist=1e-4):
    """Weld vertices closer than `dist`. Returns the number of vertices removed."""
    n0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=_as_verts(verts) if verts is not None else list(bm.verts), dist=dist)
    _lookup(bm)
    return n0 - len(bm.verts)


def dissolve_edges(bm, edges, verts=True, face_split=False):
    """Remove edges, merging the faces beside them; verts=True also removes the 2-valence verts left behind."""
    bmesh.ops.dissolve_edges(bm, edges=_as_edges(edges), use_verts=verts, use_face_split=face_split)
    _lookup(bm)
    return Geo()


def dissolve_verts(bm, verts, face_split=False, tear=False):
    bmesh.ops.dissolve_verts(bm, verts=_as_verts(verts), use_face_split=face_split, use_boundary_tear=tear)
    _lookup(bm)
    return Geo()


def dissolve_limited(bm, angle_deg=5.0, geom=None, boundaries=False):
    """Limited Dissolve: remove coplanar edges/verts below the angle (cleans bevel/boolean leftovers, makes n-gons)."""
    verts = _as_verts(geom) if geom is not None else list(bm.verts)
    edges = _as_edges(geom) if geom is not None else list(bm.edges)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(angle_deg), use_dissolve_boundaries=boundaries,
                             verts=verts, edges=edges)
    _lookup(bm)
    return Geo()


def grid_fill(bm, loop, span=None, offset=0):
    """Fill a closed edge loop with a quad grid. The loop needs an EVEN vertex count (else use fill_holes/fill).
    NOTE rebuilds `bm` through a temp mesh: every element you held before the call becomes invalid, re-select afterwards."""
    edges = _as_edges(loop)
    nverts = len({v for e in edges for v in e.verts})
    if nverts % 2:
        raise ValueError(f"grid_fill needs an even loop vertex count, got {nverts}")
    # bmesh.ops.grid_fill returns nothing in headless 5.2 (verified), so use the operator on a temp mesh.
    for x in list(bm.verts) + list(bm.edges) + list(bm.faces):
        x.select_set(False)
    for e in edges:
        e.select_set(True)
    me = bpy.data.meshes.new("_pm_tmp")
    bm.to_mesh(me)
    ob = bpy.data.objects.new("_pm_tmp", me)
    bpy.context.scene.collection.objects.link(ob)
    vl = bpy.context.view_layer
    prev = vl.objects.active
    try:
        vl.objects.active = ob
        ob.select_set(True)
        with bpy.context.temp_override(active_object=ob, object=ob, selected_objects=[ob], edit_object=ob):
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_mode(type="EDGE")
            kw = {"offset": offset, "use_interp_simple": True}
            if span:
                kw["span"] = span
            bpy.ops.mesh.fill_grid(**kw)
            bpy.ops.object.mode_set(mode="OBJECT")
        bm.clear()
        bm.from_mesh(me)
    finally:
        vl.objects.active = prev
        bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(me)
    _lookup(bm)
    bm.normal_update()
    new = [f for f in bm.faces if f.select]
    if not new:
        raise RuntimeError("grid_fill produced no faces (loop not closed or not quad-fillable)")
    return _geo_from_faces(new)


def fill_holes(bm, edges=None, sides=8):
    """Fill boundary holes with up to `sides` edges (triangles/n-gon per bmesh holes_fill). Default: every boundary edge."""
    es = _as_edges(edges) if edges is not None else [e for e in bm.edges if e.is_boundary]
    faces = bmesh.ops.holes_fill(bm, edges=es, sides=sides)["faces"]
    bm.normal_update()
    return _geo_from_faces(faces)


def fill(bm, edges, ngon=True):
    """Fill a closed edge loop with ONE n-gon (ngon=True) or a triangle fan/beauty triangulation."""
    es = _as_edges(edges)
    if ngon:
        faces = bmesh.ops.edgeloop_fill(bm, edges=es)["faces"]
    else:
        faces = bmesh.ops.triangle_fill(bm, edges=es, use_beauty=True)["geom"]
        faces = [f for f in faces if isinstance(f, bmesh.types.BMFace)]
    bm.normal_update()
    return _geo_from_faces(faces)


def subdivide(bm, edges=None, cuts=1, smooth=0.0):
    """Subdivide edges (default all; faces with cut edges get grid-filled quads). smooth>0 rounds like Blender's Smooth."""
    es = _as_edges(edges) if edges is not None else list(bm.edges)
    ret = bmesh.ops.subdivide_edges(bm, edges=es, cuts=cuts, smooth=smooth, use_grid_fill=True)
    bm.normal_update()
    return _split(ret["geom"])


def split(bm, edges):
    """Split (tear) edges so the faces on either side no longer share them. Returns Geo(edges)."""
    ret = bmesh.ops.split_edges(bm, edges=_as_edges(edges))
    _lookup(bm)
    return _geo_from_edges(ret["edges"])


def symmetrize(bm, axis="X", positive=True):
    """Mirror one half onto the other (Symmetrize). Keeps the half on the + side of `axis` when positive else the - side.
    The mesh must be cut along the axis plane already (knife_plane) for a clean seam."""
    direction = ("-" if not positive else "") + axis.upper()
    bmesh.ops.symmetrize(bm, input=list(bm.verts) + list(bm.edges) + list(bm.faces), direction=direction, dist=1e-5)
    _lookup(bm)
    return Geo()


def delete(bm, geom, context="FACES"):
    """Delete geometry: context FACES (faces + loose edges/verts), FACES_ONLY, EDGES, VERTS."""
    g = _all_geom(geom)
    kind = {"FACES": bmesh.types.BMFace, "FACES_ONLY": bmesh.types.BMFace, "EDGES": bmesh.types.BMEdge,
            "VERTS": bmesh.types.BMVert}[context]
    bmesh.ops.delete(bm, geom=[x for x in g if isinstance(x, kind)] if context != "FACES" else
                     [x for x in g if isinstance(x, bmesh.types.BMFace)], context=context)
    _lookup(bm)
    return Geo()


def mark(bm, edges, sharp=None, seam=None, crease=None, bevel_weight=None):
    """Mark edges: sharp (smooth=False), UV seam, crease 0..1, bevel weight 0..1 (attributes crease_edge/bevel_weight_edge)."""
    cl = (bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")) if crease is not None else None
    bl = (bm.edges.layers.float.get("bevel_weight_edge") or bm.edges.layers.float.new("bevel_weight_edge")) \
        if bevel_weight is not None else None
    _lookup(bm)  # adding a layer reallocates; resolve the edges only afterwards
    es = _as_edges(edges)
    for e in es:
        if sharp is not None:
            e.smooth = not sharp
        if seam is not None:
            e.seam = bool(seam)
        if cl is not None:
            e[cl] = float(crease)
        if bl is not None:
            e[bl] = float(bevel_weight)
    return _geo_from_edges(es)


def recalc_normals(bm, faces=None, outward=True):
    """Make face normals consistent (outward for closed meshes). Always call after mirroring/spinning/bridging."""
    bmesh.ops.recalc_face_normals(bm, faces=_as_faces(faces) if faces is not None else list(bm.faces))
    if not outward:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    bm.normal_update()
    return Geo()


# ---------------------------------------------------------------- JSON step runner
_OPS = {n: globals()[n] for n in (
    "extrude_faces extrude_edges inset bevel_edges bevel_verts bridge loop_cut knife_plane spin screw merge_by_distance "
    "dissolve_edges dissolve_verts dissolve_limited grid_fill fill_holes fill subdivide poke split symmetrize solidify "
    "edge_slide delete triangulate to_quads mark recalc_normals transform array cube cylinder circle grid").split()}


def _kind_of(geo, kind):
    if kind == "faces":
        return geo.faces
    if kind == "edges":
        return _as_edges(geo)
    return _as_verts(geo)


def _select(bm, spec, state, ob, kind):
    """Resolve a step's `on` into a Geo (or the kind list when kind given)."""
    if spec in ("last", None):
        spec = state.get("last")
        if spec is None:
            raise ValueError("no previous result for 'last'")
        return spec.alive()
    if isinstance(spec, str):
        if spec == "all":
            return sel_all(bm, kind if kind in ("faces", "edges", "verts") else "faces")
        return state[spec].alive()
    if isinstance(spec, dict):
        (k, a), = spec.items()
        _lookup(bm)
        if k == "faces":
            return sel_faces(bm, **a)
        if k == "edges":
            return sel_edges_by_angle(bm, **a)
        if k == "verts":
            return sel_verts(bm, **a)
        if k == "group":
            return sel_group(bm, ob, **a)
        if k == "loop":
            return edge_loop(bm, bm.edges[a["edge"]])
        if k == "ring":
            return edge_ring(bm, bm.edges[a["edge"]])
        if k == "boundary":
            loops = boundary_loops(bm, _select(bm, a, state, ob, "faces"))
            return loops[0] if len(loops) == 1 else _union(loops)
        if k == "grow":
            return grow(bm, _select(bm, a, state, ob, "faces"))
        if k == "shrink":
            return shrink(bm, _select(bm, a, state, ob, "faces"))
    raise ValueError(f"bad selector {spec!r}")


def _union(geos):
    g = Geo()
    for x in geos:
        for k in ("faces", "edges", "verts"):
            g[k] += x[k]
    return g


def run_steps(bm, steps, ob=None):
    """Execute a step list on `bm`. Returns {'log': [...], 'report': report(bm)}."""
    import inspect
    state, log = {}, []
    for i, st in enumerate(steps):
        st = dict(st)
        op = st.pop("op")
        if op == "report":
            log.append({"step": i, "op": op, **report(bm)})
            continue
        fn = _OPS.get(op)
        if fn is None:
            raise ValueError(f"unknown op {op!r}; have {sorted(_OPS)}")
        on, name = st.pop("on", None), st.pop("as", None)
        params = list(inspect.signature(fn).parameters)[1:]
        _lookup(bm)
        args = []
        if op == "bridge":
            args = [_select(bm, st.pop("a"), state, ob, "edges"), _select(bm, st.pop("b"), state, ob, "edges")]
        elif op == "loop_cut":
            args = [bm.edges[st.pop("edge")]]
        elif params and params[0] in ("faces", "edges", "verts", "loop", "geom"):
            optional = op in ("subdivide", "fill_holes", "triangulate", "to_quads", "merge_by_distance")
            if on is not None or not optional:
                geo = _select(bm, on if on is not None else "last", state, ob, params[0])
                args.append(geo if params[0] in ("geom", "loop") else _kind_of(geo, params[0]))
        for k, v in st.items():
            if isinstance(v, list) and k in ("offset", "vector", "plane_co", "plane_no", "axis", "center", "move", "scale",
                                              "rotate_deg", "pivot", "toward", "size"):
                st[k] = tuple(v)
        if "region" in st and st["region"]:
            st["region"] = tuple(tuple(r) for r in st["region"])
        res = fn(bm, *args, **st)
        _lookup(bm)
        if isinstance(res, Geo):
            state["last"] = res
            if name:
                state[name] = res
        log.append({"step": i, "op": op, "result": repr(res) if isinstance(res, Geo) else res})
    return {"log": log, "report": report(bm)}


def run(objects=None, steps=None, new=None, save=None):
    """Run a JSON step list (list, JSON text or file path) on the first object (or a new empty mesh object `new`)."""
    if isinstance(steps, str):
        steps = json.loads(open(steps, encoding="utf-8").read()) if os.path.exists(steps) else json.loads(steps)
    if not steps:
        raise ValueError("no steps")
    if new:
        me = bpy.data.meshes.new(new)
        ob = bpy.data.objects.new(new, me)
        bpy.context.scene.collection.objects.link(ob)
    else:
        obs = bx.objects(objects)
        if not obs:
            raise ValueError("no mesh object; pass --objects or --new")
        ob = obs[0]
    bm = obj_bm(ob)
    out = run_steps(bm, steps, ob)
    bm_to_obj(bm, ob)
    out["object"] = ob.name
    out["ok"] = True
    return out


def main():
    p = bx.parser(__doc__)
    p.add_argument("--objects", nargs="*", default=None)
    p.add_argument("--steps", required=True, help="JSON file or JSON text: list of steps")
    p.add_argument("--new", default=None, help="create a new mesh object with this name instead of editing one")
    p.add_argument("--save", default=None)
    bx.cli(run, p)


if __name__ == "__main__":
    main()
