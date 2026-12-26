"""Deterministic test prop for the surface bench: a field unit made of parts that break naive bakes.

Traps on purpose (all sizes in metres):
  Body    box with a 30 mm deep front recess, rounded edges, grooves and screws only on the high
  Knob    16-gon in the recess, 10-20 mm from its walls; knurled 64-gon on the high
  Handle  8-gon tube bridging the top plate at 14-36 mm (a long cage reaches the plate)
  Bracket 3 mm plate, 8 mm off the side wall (rays from one side can hit the other side or the wall)
  Pipe    12-gon low versus 48-gon high with collars (skew and wavy lines), sunk into the body
build(high) -> list of objects `<Part>_low|_high`; join_low(objs) -> one game mesh with an INT face attribute `part`.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

PARTS = ("Body", "Knob", "Handle", "Bracket", "Pipe")
BX, BY, BZ = 0.40, 0.24, 0.30           # body size
RX, RZ, RD = 0.18, 0.12, 0.030          # recess: width, height, depth (front face, -Y)
RCX, RCZ = -0.06, 0.05                  # recess centre on the front face


def clear():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)


def _obj(bm, name, sharp_deg=40.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    lim = math.radians(sharp_deg)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0.0) > lim)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _cyl(bm, p0, p1, r0, r1, seg, caps=True):
    a, b = Vector(p0), Vector(p1)
    ax = (b - a).normalized()
    u = ax.orthogonal().normalized()
    v = ax.cross(u)
    rings = []
    for p, r in ((a, r0), (b, r1)):
        rings.append([bm.verts.new(p + r * (math.cos(2 * math.pi * i / seg) * u + math.sin(2 * math.pi * i / seg) * v))
                      for i in range(seg)])
    for i in range(seg):
        bm.faces.new((rings[0][i], rings[0][(i + 1) % seg], rings[1][(i + 1) % seg], rings[1][i]))
    if caps:
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[1])
    return rings


def _sweep(bm, path, r, seg):
    """Tube along a planar path (list of points, plane normal = X-Z plane, i.e. constant Y)."""
    n = Vector((0, 1, 0))
    rings = []
    for i, p in enumerate(path):
        p = Vector(p)
        t = (Vector(path[min(i + 1, len(path) - 1)]) - Vector(path[max(i - 1, 0)])).normalized()
        b = t.cross(n).normalized()
        rings.append([bm.verts.new(p + r * (math.cos(2 * math.pi * k / seg) * b + math.sin(2 * math.pi * k / seg) * n))
                      for k in range(seg)])
    for a, c in zip(rings, rings[1:]):
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], c[(k + 1) % seg], c[k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])


def _body_bm():
    """Box with a real recess on the front (-Y): 5 outer faces, a front frame of 4 quads, 4 recess walls, a floor."""
    bm = bmesh.new()
    x, y, z = BX / 2, BY / 2, BZ / 2
    o = [bm.verts.new(c) for c in ((-x, -y, -z), (x, -y, -z), (x, -y, z), (-x, -y, z),
                                   (-x, y, -z), (x, y, -z), (x, y, z), (-x, y, z))]
    rx, rz = RX / 2, RZ / 2
    rim = [bm.verts.new((RCX + sx * rx, -y, RCZ + sz * rz)) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    flo = [bm.verts.new((v.co.x, -y + RD, v.co.z)) for v in rim]
    bm.faces.new((o[1], o[5], o[6], o[2]))
    bm.faces.new((o[5], o[4], o[7], o[6]))
    bm.faces.new((o[4], o[0], o[3], o[7]))
    bm.faces.new((o[3], o[2], o[6], o[7]))
    bm.faces.new((o[0], o[4], o[5], o[1]))
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new((o[i], o[j], rim[j], rim[i]))
        bm.faces.new((rim[i], rim[j], flo[j], flo[i]))
    bm.faces.new(flo)
    return bm


def _noise(P, seed, freq):
    """Smooth deterministic noise in [-1, 1]: sum of a few random plane waves (cheap, seamless in 3D)."""
    rng = np.random.default_rng(seed)
    k = rng.normal(size=(12, 3))
    k = k / np.linalg.norm(k, axis=1)[:, None] * freq * rng.uniform(0.6, 1.4, (12, 1))
    ph = rng.uniform(0, 2 * np.pi, 12)
    return np.sin(P @ k.T * 2 * np.pi + ph).mean(axis=1) * 2.0


def _displace(ob, amp, freq, seed):
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32)
    no = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", co)
    me.vertex_normals.foreach_get("vector", no)
    co, no = co.reshape(n, 3), no.reshape(n, 3)
    co = co + no * (amp * _noise(co, seed, freq))[:, None]
    me.vertices.foreach_set("co", co.ravel().astype(np.float32))
    me.update()


def _screw(bm, c, axis, r=0.007, h=0.003):
    c, axis = Vector(c), Vector(axis).normalized()
    _cyl(bm, c - axis * 0.002, c + axis * h, r, r * 0.8, 24)


def build(high=False):
    out = []
    tag = "high" if high else "low"
    y0, zt = -BY / 2, BZ / 2
    # --- Body
    bm = _body_bm()
    if high:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.005, offset_type="OFFSET", segments=4, profile=0.5,
                        affect="EDGES", clamp_overlap=True)
        bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if e.calc_length() > 0.02], cuts=11, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    ob = _obj(bm, f"Body_{tag}", 40.0 if not high else 180.0)
    if high:
        _displace(ob, 0.0004, 14.0, 3)
        bm = bmesh.new()
        for sx in (-1, 1):
            for sz in (-1, 1):
                _screw(bm, (sx * (BX / 2 - 0.022), y0, sz * (BZ / 2 - 0.022)), (0, -1, 0))
        for i in range(5):                                   # raised cooling ribs, tapered so a normal map sees them
            z = -0.105 + i * 0.016
            a = [bm.verts.new((RCX + s * 0.085, y0 + d, z + t)) for s, d, t in
                 ((-1, 0.001, -0.005), (1, 0.001, -0.005), (1, -0.003, -0.002), (-1, -0.003, -0.002),
                  (-1, 0.001, 0.005), (1, 0.001, 0.005), (1, -0.003, 0.002), (-1, -0.003, 0.002))]
            for q in ((0, 1, 2, 3), (3, 2, 6, 7), (7, 6, 5, 4), (0, 3, 7, 4), (1, 5, 6, 2)):
                bm.faces.new([a[k] for k in q])
        extra = _obj(bm, "BodyDetail_high", 30.0)
        out.append(extra)
    out.append(ob)
    # --- Knob in the recess
    bm = bmesh.new()
    c = Vector((RCX + 0.035, y0 + RD, RCZ))
    if not high:
        _cyl(bm, c + Vector((0, 0.002, 0)), c + Vector((0, -0.024, 0)), 0.030, 0.026, 16)
    else:
        seg = 96
        prof = ((0.002, 0.030), (-0.003, 0.030), (-0.0045, 0.0288), (-0.020, 0.0272), (-0.0232, 0.0250), (-0.024, 0.0225))
        rings = []
        for dy, r in prof:
            knurl = 0.0011 if -0.021 < dy < -0.004 else 0.0
            rings.append([bm.verts.new(c + Vector(((r + knurl * math.cos(24 * 2 * math.pi * i / seg)) * math.cos(2 * math.pi * i / seg), dy,
                                                   (r + knurl * math.cos(24 * 2 * math.pi * i / seg)) * math.sin(2 * math.pi * i / seg))))
                          for i in range(seg)])
        for a, b in zip(rings, rings[1:]):
            for i in range(seg):
                bm.faces.new((a[i], a[(i + 1) % seg], b[(i + 1) % seg], b[i]))
        bm.faces.new(rings[-1])
        bm.faces.new(rings[0][::-1])
    out.append(_obj(bm, f"Knob_{tag}", 40.0 if not high else 60.0))
    # --- Handle: tube bridging the top
    n = 7 if not high else 41
    path = []
    for i in range(n):
        a = math.pi * i / (n - 1)
        path.append((-0.10 * math.cos(a), 0.03, zt - 0.004 + 0.045 * math.sin(a) ** 0.6 if 0 < i < n - 1 else zt - 0.004))
    bm = bmesh.new()
    _sweep(bm, path, 0.009, 8 if not high else 32)
    out.append(_obj(bm, f"Handle_{tag}", 50.0 if not high else 180.0))
    # --- Bracket: thin plate off the +X wall
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, verts=bm.verts, matrix=Matrix.Translation((BX / 2 + 0.0095, 0.02, -0.03)) @
                        Matrix.Diagonal((0.003, 0.13, 0.16, 1.0)))
    if high:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.0011, offset_type="OFFSET", segments=3, profile=0.5, affect="EDGES")
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    ob = _obj(bm, f"Bracket_{tag}", 40.0 if not high else 180.0)
    out.append(ob)
    if high:
        bm = bmesh.new()
        for dy, dz in ((-0.045, 0.06), (0.045, 0.06), (-0.045, -0.06), (0.045, -0.06)):
            _screw(bm, (BX / 2 + 0.011, 0.02 + dy, -0.03 + dz), (1, 0, 0), 0.006, 0.0025)
        out.append(_obj(bm, "BracketDetail_high", 30.0))
    # --- Pipe on the -X side, sunk into the body at both ends
    bm = bmesh.new()
    px = -BX / 2 - 0.022
    seg = 12 if not high else 48
    _cyl(bm, (px, 0.0, -0.12), (px, 0.0, 0.12), 0.016, 0.016, seg)
    out.append(_obj(bm, f"Pipe_{tag}", 40.0 if not high else 60.0))
    if high:
        bm = bmesh.new()
        for z in (-0.07, 0.0, 0.07):
            rings = []
            for dz, r in ((-0.006, 0.0158), (-0.004, 0.0178), (0.004, 0.0178), (0.006, 0.0158)):
                rings.append([bm.verts.new((px + r * math.cos(2 * math.pi * i / 48), r * math.sin(2 * math.pi * i / 48), z + dz))
                              for i in range(48)])
            for a, b in zip(rings, rings[1:]):
                for i in range(48):
                    bm.faces.new((a[i], a[(i + 1) % 48], b[(i + 1) % 48], b[i]))
        out.append(_obj(bm, "PipeDetail_high", 60.0))
    return out


def part_of(name):
    return next(p for p in PARTS if name.startswith(p))


def join_low(objs, name="SM_Unit"):
    """One mesh, UVs from smart project, UV island borders marked sharp + seam, INT face attribute `part`."""
    for ob in objs:
        at = ob.data.attributes.new("part", "INT", "FACE")
        at.data.foreach_set("value", np.full(len(ob.data.polygons), PARTS.index(part_of(ob.name)), np.int32))
    bpy.context.view_layer.update()
    for o in [o for o in bpy.context.view_layer.objects if o]:
        o.select_set(False)
    for ob in objs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = name
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(50), island_margin=0.006, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.seams_from_islands(mark_seams=True, mark_sharp=False)
    bpy.ops.mesh.quads_convert_to_tris(quad_method="BEAUTY", ngon_method="BEAUTY")
    bpy.ops.object.mode_set(mode="OBJECT")
    return ob
