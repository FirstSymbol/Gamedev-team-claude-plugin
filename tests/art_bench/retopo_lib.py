"""Shared helpers for the `retopo` case (runs INSIDE Blender). New file: does not touch artbench_lib/grade.

Contents: SPEC, deterministic value noise, the monkey-based head builder (used by make_refs_retopo and by the
selftest only - the agent never gets the primitive), hidden feature zones.
"""
import json
import math
import os

import numpy as np
import bpy
import bmesh
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "out")
REF_JSON = os.path.join(OUT_DIR, "refs", "retopo_ref.json")       # HIDDEN: zones, offset, primitive signature
SCULPT_BLEND = os.path.join(OUT_DIR, "inputs", "retopo", "sculpt.blend")

SPEC = {
    "monkey_size": 0.2,
    "sub_levels": 2,
    "voxel": 0.0012,          # 1.2 mm gives ~200k tris on this head (4 mm would give only ~30k)
    "budget_faces": 3000,
    "primitive_sig": {"verts": 507, "faces": 500},
    "seed": 1337,
}


# ---------------------------------------------------------------- deterministic noise (no bpy.ops, no RNG state)
def _hash3(ix, iy, iz, seed):
    h = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 +
         iz.astype(np.int64) * 2147483647 + seed * 1274126177) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = h ^ (h >> 16)
    return (h & 0xFFFF).astype(np.float64) / 65535.0 * 2.0 - 1.0


def value_noise(p, freq, seed):
    """Smooth 3D value noise in [-1, 1]; p (n,3) metres, freq = 1/metres per lattice cell."""
    q = p * freq
    i0 = np.floor(q)
    f = q - i0
    f = f * f * (3 - 2 * f)
    out = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                out = out + w * _hash3(i0[:, 0] + dx, i0[:, 1] + dy, i0[:, 2] + dz, seed)
    return out


# ---------------------------------------------------------------- head builders
def monkey_object(levels=0, offset=None, name="Monkey"):
    """Blender's monkey (size 0.2), `levels` Catmull-Clark levels applied, moved by `offset` (defaults to the
    bottom-centre-of-bbox offset of the level-2 smooth monkey). Returns (object, offset)."""
    bpy.ops.mesh.primitive_monkey_add(size=SPEC["monkey_size"])
    ob = bpy.context.active_object
    ob.name = name
    if offset is None:
        ob2 = ob.copy()
        ob2.data = ob.data.copy()
        bpy.context.collection.objects.link(ob2)
        m = ob2.modifiers.new("s", 'SUBSURF')
        m.levels = SPEC["sub_levels"]
        dg = bpy.context.evaluated_depsgraph_get()
        me = ob2.evaluated_get(dg).to_mesh()
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        lo, hi = co.min(0), co.max(0)
        offset = [float(-(lo[0] + hi[0]) / 2), float(-(lo[1] + hi[1]) / 2), float(-lo[2])]
        ob2.evaluated_get(dg).to_mesh_clear()
        bpy.data.objects.remove(ob2, do_unlink=True)
    if levels:
        m = ob.modifiers.new("sub", 'SUBSURF')
        m.levels = m.render_levels = levels
        with bpy.context.temp_override(object=ob, active_object=ob):
            bpy.ops.object.modifier_apply(modifier=m.name)
    ob.data.transform(Matrix.Translation(Vector(offset)))
    ob.location = (0, 0, 0)
    bpy.context.view_layer.update()
    return ob, offset


def monkey_zones(offset):
    """Feature zones from KNOWN regions of the reference monkey (eye fans, mouth/lip loops). Coordinates in the
    sculpt frame. Eye: centre + ring band; mouth: centre + elliptical semi-axes + band (in normalised radius)."""
    ob, _ = monkey_object(0, offset, name="_z")
    co = np.array([v.co[:] for v in ob.data.vertices])
    bpy.data.objects.remove(ob, do_unlink=True)
    cy = co[:, 1].mean()
    fr = co[co[:, 1] < cy]
    out = {}
    for side, sx in (("L", 1.0), ("R", -1.0)):          # L = +X (image right in the front view)
        g = np.array([sx * 0.034, 0.1227])
        c = fr[np.argmin(np.hypot(fr[:, 0] - g[0], fr[:, 2] - g[1]))]    # centre vertex of the eye's fan
        out["eye_" + side] = {"centre": [float(c[0]), float(c[1]), float(c[2])],
                              "band_r": [0.006, 0.045], "pole_annulus_r": [0.009, 0.030]}
    out["mouth"] = {"centre": [0.0, -0.032, 0.0167], "axes": [0.0115, 0.006],
                    "band_rho": [0.4, 2.6], "pole_annulus_rho": [0.6, 2.0]}
    out["face_centre_z"] = 0.07
    return out
