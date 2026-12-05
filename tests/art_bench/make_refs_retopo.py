"""Build the `retopo` case: a dense, messy "sculpt" of a stylised head + agent inputs + HIDDEN zone data.

Usage: blender -b --factory-startup --python make_refs_retopo.py
Writes out/inputs/retopo/{sculpt.blend (object `Sculpt`), front_shaded.png, face_closeup.png, side_shaded.png,
threequarter_shaded.png, dims.json} and out/refs/retopo_ref.json (HIDDEN: zones, primitive signature, offset).

Pipeline (generator only; the agent never receives the primitive): monkey -> Catmull-Clark x2 -> voxel remesh
(SPEC['voxel']) -> deterministic symmetric noise + "sculpt" dabs (brow, cheeks, lips, forehead wrinkles) along the vertex normal ->
tangential jitter so no lattice is left -> triangulate. Result: ~100-250k irregular triangles.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import artbench_lib as L
import retopo_lib as R

IMG = 768
CLOSE_PX = 1024


def dab_field(co, zones):
    """Smooth 'clay' displacement (metres, along the normal) from Gaussian dabs around the features."""
    d = np.zeros(len(co))
    ax = np.abs(co[:, 0])                                   # symmetric in X
    p = np.stack([ax, co[:, 1], co[:, 2]], 1)
    ec = zones["eye_L"]["centre"]
    # brow ridge: raised band above the eyes, creases (negative) between brows and at the lids
    d += 0.0012 * np.exp(-(((ax - ec[0]) / 0.030) ** 2 + ((co[:, 2] - (ec[2] + 0.030)) / 0.007) ** 2 + ((co[:, 1] - ec[1] + 0.02) / 0.05) ** 2))
    d -= 0.0010 * np.exp(-(((ax - ec[0]) / 0.020) ** 2 + ((co[:, 2] - (ec[2] - 0.030)) / 0.006) ** 2 + ((co[:, 1] - ec[1] + 0.02) / 0.05) ** 2))
    # forehead wrinkles (3 horizontal creases)
    for k in range(3):
        zc = ec[2] + 0.05 + 0.011 * k
        d -= 0.0009 * np.exp(-(((co[:, 2] - zc) / 0.0025) ** 2 + (ax / 0.05) ** 2)) * (co[:, 1] < ec[1] - 0.005)
    # cheek puffs
    d += 0.0014 * np.exp(-(((ax - 0.045) / 0.022) ** 2 + ((co[:, 2] - (ec[2] - 0.045)) / 0.020) ** 2))
    # nasolabial folds (diagonal creases) and lip pad
    mz = zones["mouth"]["centre"][2]
    d -= 0.0010 * np.exp(-(((ax - 0.03 - 0.4 * (co[:, 2] - mz)) / 0.003) ** 2 + ((co[:, 2] - (mz + 0.005)) / 0.020) ** 2))
    d += 0.0010 * np.exp(-((ax / 0.025) ** 2 + ((co[:, 2] - mz) / 0.006) ** 2))
    # fine skin noise (3 octaves) - the 'messy sculpt' part
    for f, a, s in ((70.0, 0.00035, 1), (150.0, 0.00022, 2), (320.0, 0.00012, 3)):
        d += a * R.value_noise(p, f, R.SPEC["seed"] + s)
    return d


def build_sculpt(zones, offset):
    ob, _ = R.monkey_object(R.SPEC["sub_levels"], offset, name="Sculpt")
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.data.remesh_voxel_size = R.SPEC["voxel"]
    ob.data.remesh_voxel_adaptivity = 0.0
    with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob], selected_editable_objects=[ob]):
        bpy.ops.object.voxel_remesh()
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3).astype(np.float64)
    nr = np.empty(n * 3, np.float32)
    me.vertex_normals.foreach_get("vector", nr)
    nr = nr.reshape(-1, 3).astype(np.float64)
    co = co + nr * dab_field(co, zones)[:, None]
    rng = np.random.default_rng(R.SPEC["seed"])                        # tangential jitter breaks the lattice
    j = rng.normal(size=co.shape)
    j -= (j * nr).sum(1, keepdims=True) * nr
    co = co + j * (0.18 * R.SPEC["voxel"])
    me.vertices.foreach_set("co", co.astype(np.float32).ravel())
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method='BEAUTY', ngon_method='BEAUTY')
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.update()
    return ob


def feature_hint_png(g, zones, path):
    pass


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    os.makedirs(os.path.join(R.OUT_DIR, "refs"), exist_ok=True)
    d_out = os.path.join(R.OUT_DIR, "inputs", "retopo")
    os.makedirs(d_out, exist_ok=True)

    _, offset = R.monkey_object(0, None, name="_tmp")
    bpy.data.objects.remove(bpy.data.objects["_tmp"], do_unlink=True)
    zones = R.monkey_zones(offset)
    ob = build_sculpt(zones, offset)
    g = L.extract([ob])
    print(f"[retopo] sculpt verts={len(ob.data.vertices)} tris={g.tris} loose={g.loose} nonmanifold={g.nonmanifold} "
          f"size={[round(float(x), 4) for x in g.size]} bmin={[round(float(x), 4) for x in g.bmin]}")
    for k, v in zones.items():
        print("[retopo] zone", k, v)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(d_out, "sculpt.blend"))

    # --- views (same conventions as the other cases)
    center = (g.bmin + g.bmax) / 2
    extent = float(g.size.max()) * 1.2
    corners = [(x, y, z) for x in (g.bmin[0], g.bmax[0]) for y in (g.bmin[1], g.bmax[1])
               for z in (g.bmin[2], g.bmax[2])]
    views = {"front": ((0, 1, 0), (0, 0, 1), extent, center, IMG, corners),
             "side": ((-1, 0, 0), (0, 0, 1), extent, center, IMG, corners),
             "threequarter": ((-0.75, 1.0, -0.4), (0, 0, 1), float(np.linalg.norm(g.size)) * 1.1, center, IMG, None)}
    fc = np.array([0.0, center[1], zones["face_centre_z"]])
    views["face_closeup"] = ((0, 1, 0), (0, 0, 1), 0.15, fc, CLOSE_PX, None)
    for vn, (d, up, ext, cen, N, cor) in views.items():
        mask, nrm, _ = L.cast_view(g.bvh, cen, d, up, ext, N, corners=cor, normals=True)
        L.save_png(L.shade(mask, nrm, d, up), os.path.join(d_out, f"{vn}_shaded.png"))
    dims = {
        "case": "retopo", "units": "metres",
        "conventions": "Z up, front faces -Y, +X is the object's right when seen from the front, origin at the bottom-centre of the bbox",
        "sculpt": {"file": "sculpt.blend", "object": "Sculpt", "triangles": int(g.tris),
                   "note": "dense irregular triangles (voxel-remesh + noise); not usable as a game mesh"},
        "bbox_min": [round(float(x), 4) for x in g.bmin], "bbox_max": [round(float(x), 4) for x in g.bmax],
        "size_xyz": [round(float(x), 4) for x in g.size], "bbox_center": [round(float(x), 4) for x in center],
        "bbox_diagonal_m": round(float(np.linalg.norm(g.size)), 4),
        "target": {"object": "Retopo", "max_faces": R.SPEC["budget_faces"], "min_quad_share": 0.95,
                   "p95_distance_limit_m": round(0.005 * float(np.linalg.norm(g.size)), 5)},
        "image_px": IMG,
        "orthographic_views": {
            "extent_m": round(extent, 4), "pixels_per_metre": round(IMG / extent, 3),
            "front": "camera at -Y looking +Y; image right = +X; image up = +Z; centred on bbox_center",
            "side": "camera at +X looking -X; image right = +Y; image up = +Z",
            "threequarter": "perspective-free shaded view from front-right-above (camera at -Y, +X, +Z); not to scale",
            "face_closeup": f"front orthographic, {CLOSE_PX} px square, 0.15 m wide, centred at x=0, z={zones['face_centre_z']:.4f} (eyes, nose, mouth)",
        },
    }
    with open(os.path.join(d_out, "dims.json"), "w", encoding="utf-8") as f:
        json.dump(dims, f, indent=2)
    ref = {"offset": offset, "zones": zones, "primitive_sig": R.SPEC["primitive_sig"], "sculpt_tris": int(g.tris),
           "sculpt_verts": len(ob.data.vertices), "bbox_diag": float(np.linalg.norm(g.size)),
           "bbox_min": [float(x) for x in g.bmin], "bbox_max": [float(x) for x in g.bmax]}
    with open(R.REF_JSON, "w", encoding="utf-8") as f:
        json.dump(ref, f, indent=2)
    print("make_refs_retopo done")


main()
