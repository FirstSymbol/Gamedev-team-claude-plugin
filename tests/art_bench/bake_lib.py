"""Shared helpers for the `bake` art-bench case (normal-map bake onto a given low-poly). Runs INSIDE Blender.

Contains: the panel spec (single source of truth for refs, brief table and grader), builders for the hidden
reference high-poly and the given low-poly (with a deterministic, non-overlapping UV layout), a tiny PNG writer.
Deliberately separate from artbench_lib.py (which belongs to the 4 mesh-fidelity cases).
"""
import math
import os

import numpy as np
import bpy
import bmesh
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "out")

# All lengths in metres. Panel: X width, Y depth (front face at y=-0.05, faces -Y), Z up, origin at base centre.
SPEC = {
    "size": (1.0, 0.1, 1.0),
    "front_y": -0.05,
    "border_chamfer": 0.010,
    # `draft` = horizontal run of every tapered relief wall (sloped walls are visible in a normal map)
    "groove": {"z_centres": (0.78, 0.84), "width": 0.012, "depth": 0.005, "x_half_length": 0.40, "draft": 0.003},
    "bolt": {"centres_xz": ((-0.43, 0.07), (0.43, 0.07), (-0.43, 0.93), (0.43, 0.93)),
             "circumradius": 0.022, "height": 0.008, "draft": 0.003},
    "emblem": {"centre_xz": (0.0, 0.5), "circumradius": 0.15, "height": 0.006, "draft": 0.0025},
    "vent": {"rows_z": (0.14, 0.19, 0.24), "cols_x": tuple(round(-0.32 + 0.08 * i, 4) for i in range(9)),
             "slot_x": 0.05, "slot_z": 0.012, "depth": 0.005, "draft": 0.003},
    "low_chamfer": 0.004,
}


# ------------------------------------------------------------------ builders
def _hex_prism(bm, cx, cz, radius, height, draft, embed=0.004):
    """Tapered hexagonal prism along Y. `radius` = circumradius where it meets the panel face (y = front_y);
    the top (front_y - height) is smaller by the draft; the foot is embedded `embed` in the panel. Pointy along X."""
    fy = SPEC["front_y"]
    k = draft / math.cos(math.radians(30)) / height          # circumradius change per metre of height
    r_top, r_foot = radius - k * height, radius + k * embed
    y_from, y_to = fy + embed, fy - height
    m = Matrix.Translation((cx, (y_from + y_to) / 2, cz)) @ Matrix.Rotation(math.radians(90), 4, 'X')
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6, radius1=r_foot, radius2=r_top,
                          depth=abs(y_to - y_from), matrix=m)


def _cutter_box(bm, cx, cz, sx, sz, depth, draft):
    """Tapered slot cutter: sx x sz at the panel face, (sx-2*draft) x (sz-2*draft) at the floor `depth` deeper."""
    fy = SPEC["front_y"]
    res = bmesh.ops.create_cube(bm, size=1.0)
    y_out, y_floor = fy - 0.01, fy + depth
    for v in res["verts"]:
        yy = y_out if v.co.y < 0 else y_floor
        shrink = draft * (yy - fy) / depth                   # <0 outside the face (wider), `draft` at the floor
        hx, hz = sx / 2 - shrink, sz / 2 - shrink
        v.co = (cx + (hx if v.co.x > 0 else -hx), yy, cz + (hz if v.co.z > 0 else -hz))


def _link(bm, name):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def build_high(skip_emblem=False, skip_bolts=False, skip_grooves=False, skip_vents=False):
    """Hidden reference high-poly: chamfered body, grooves + vents (booleans), bolts + emblem (raised shells)."""
    S = SPEC
    fy = S["front_y"]
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=S["size"], verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0, 0, 0.5), verts=bm.verts)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=S["border_chamfer"], segments=1, affect='EDGES')
    body = _link(bm, "HighBody")
    bm.free()

    cb = bmesh.new()
    g, v = S["groove"], S["vent"]
    if not skip_grooves:
        for zc in g["z_centres"]:
            _cutter_box(cb, 0.0, zc, 2 * g["x_half_length"], g["width"], g["depth"], g["draft"])
    if not skip_vents:
        for zc in v["rows_z"]:
            for xc in v["cols_x"]:
                _cutter_box(cb, xc, zc, v["slot_x"], v["slot_z"], v["depth"], v["draft"])
    if len(cb.verts):
        cutter = _link(cb, "HighCutter")
        mod = body.modifiers.new("cut", 'BOOLEAN')
        mod.object = cutter
        mod.operation = 'DIFFERENCE'
        try:
            mod.solver = 'MANIFOLD'
        except (TypeError, AttributeError):
            mod.solver = 'EXACT'
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(body.evaluated_get(dg))
        bpy.data.objects.remove(cutter, do_unlink=True)
    else:
        me = body.data.copy()
    bpy.data.objects.remove(body, do_unlink=True)

    fin = bmesh.new()
    fin.from_mesh(me)
    bpy.data.meshes.remove(me)
    if not skip_bolts:
        b = S["bolt"]
        for (x, z) in b["centres_xz"]:
            _hex_prism(fin, x, z, b["circumradius"], b["height"], b["draft"])
    if not skip_emblem:
        e = S["emblem"]
        _hex_prism(fin, e["centre_xz"][0], e["centre_xz"][1], e["circumradius"], e["height"], e["draft"])
    bmesh.ops.recalc_face_normals(fin, faces=fin.faces)
    ob = _link(fin, "High")
    fin.free()
    return ob


def _uv_layout(faces):
    """Deterministic shelf packing: one island per polygon, no overlaps. Returns {face_index: (ox, oy, ux, uy, n_scale)}"""
    items = []
    for f in faces:
        n = f.normal.normalized()
        ua = Vector((1, 0, 0)) if abs(n.x) < 0.7 else Vector((0, 1, 0))
        ua = (ua - n * ua.dot(n)).normalized()
        va = n.cross(ua)  # counter-clockwise seen from outside: no mirrored islands
        area = f.calc_area()
        if area > 0.5:
            sc = 0.60 if n.y < -0.9 else 0.30        # front gets the texel density, back less
        elif area > 0.05:
            sc = 0.30
        else:
            sc = 0.60
        pts = [(((v.co - f.verts[0].co).dot(ua)) * sc, ((v.co - f.verts[0].co).dot(va)) * sc) for v in f.verts]
        minx, miny = min(p[0] for p in pts), min(p[1] for p in pts)
        pts = [(p[0] - minx, p[1] - miny) for p in pts]
        items.append((f.index, pts, max(p[0] for p in pts), max(p[1] for p in pts)))
    items.sort(key=lambda t: (-t[3], -t[2], t[0]))
    gap, x, y, rowh, out = 0.006, 0.006, 0.006, 0.0, {}
    for idx, pts, w, h in items:
        if x + w > 0.994:
            x, y, rowh = 0.006, y + rowh + gap, 0.0
        out[idx] = [(p[0] + x, p[1] + y) for p in pts]
        x += w + gap
        rowh = max(rowh, h)
    assert y + rowh < 0.995, "UV layout overflow"
    return out


def build_low():
    """Given low-poly: the panel box with a small chamfer, flat shaded, one UV island per face. Named `Low`."""
    S = SPEC
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=S["size"], verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0, 0, 0.5), verts=bm.verts)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=S["low_chamfer"], segments=1, affect='EDGES')
    bm.faces.ensure_lookup_table()
    layout = _uv_layout(list(bm.faces))
    uvl = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for lp, uv in zip(f.loops, layout[f.index]):
            lp[uvl].uv = uv
        f.smooth = False
    ob = _link(bm, "Low")
    bm.free()
    return ob


def tri_count(ob):
    me = ob.data
    me.calc_loop_triangles()
    return len(me.loop_triangles)


# ------------------------------------------------------------------ images
def save_png(rgb, path, bits8=True):
    """rgb: float (H,W,3) or (H,W) in 0..1, row 0 = TOP of the image. Written raw (Non-Color, no gamma)."""
    a = np.asarray(rgb, np.float32)
    if a.ndim == 2:
        a = np.repeat(a[..., None], 3, axis=2)
    H, W = a.shape[:2]
    img = bpy.data.images.new("tmp_png_bake", W, H, alpha=False)
    img.colorspace_settings.name = 'Non-Color'
    rgba = np.ones((H, W, 4), np.float32)
    rgba[..., :3] = np.clip(a[::-1], 0, 1)
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


def box_blur(a, r):
    """Separable box blur with edge replication (2D array)."""
    k = 2 * r + 1
    out = a.astype(np.float64)
    for ax in (0, 1):
        p = np.pad(out, [(r, r) if i == ax else (0, 0) for i in range(2)], mode="edge")
        c = np.cumsum(p, axis=ax, dtype=np.float64)
        c = np.concatenate([np.zeros_like(np.take(c, [0], axis=ax)), c], axis=ax)
        hi = np.take(c, range(k, c.shape[ax]), axis=ax)
        lo = np.take(c, range(0, c.shape[ax] - k), axis=ax)
        out = (hi - lo) / k
    return out
