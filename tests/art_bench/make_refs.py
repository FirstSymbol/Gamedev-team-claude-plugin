"""Build hidden reference meshes and the agent INPUTS (views only, never the mesh).

Usage: blender -b --factory-startup --python make_refs.py -- [--cases vase crate]
Writes out/refs/<case>.blend (HIDDEN from the agent) and out/inputs/<case>/*.png + dims.json.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
import artbench_lib as L

IMG = 768


def render_section(g, center, extent, corners):
    """Half-section drawing (opt-in, --section): the object cut by the plane y = centre y, seen from -Y like `front`
    (image right = +X, up = +Z, same extent/framing). A pixel is solid when a +Y ray from the cut plane first exits material
    (hits a back face). Returns a bool mask, True = cut material (the black area of a technical section drawing)."""
    from mathutils import Vector
    d = Vector((0, 1, 0))
    right, up = Vector((1, 0, 0)), Vector((0, 0, 1))
    c = Vector(center)
    us = [(Vector(p) - c).dot(right) for p in corners]
    vs = [(Vector(p) - c).dot(up) for p in corners]
    i0, i1 = max(0, int((min(us) / extent + 0.5) * IMG) - 2), min(IMG, int((max(us) / extent + 0.5) * IMG) + 3)
    j0, j1 = max(0, int((0.5 - max(vs) / extent) * IMG) - 2), min(IMG, int((0.5 - min(vs) / extent) * IMG) + 3)
    mask = np.zeros((IMG, IMG), bool)
    for j in range(j0, j1):
        v = (0.5 - (j + 0.5) / IMG) * extent
        for i in range(i0, i1):
            u = ((i + 0.5) / IMG - 0.5) * extent
            loc, nor, _idx, _dist = g.bvh.ray_cast(c + right * u + up * v, d, extent * 4.0)
            if loc is not None and nor.dot(d) > 0:
                mask[j, i] = True
    return mask


def main():
    args = L.script_args()
    section = "--section" in args  # opt-in extra views (section + bottom); default outputs unchanged
    if "--cases" in args:
        names = []
        for a in args[args.index("--cases") + 1:]:
            if a.startswith("--"):
                break
            names.append(a)
    else:
        names = L.case_names()
    os.makedirs(os.path.join(L.OUT_DIR, "refs"), exist_ok=True)
    for name in names:
        ob = L.build_reference(name)
        g = L.extract([ob])
        print(f"[{name}] tris={g.tris} loose={g.loose} nonmanifold_edges={g.nonmanifold} "
              f"size={[round(float(x), 4) for x in g.size]}")
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(L.OUT_DIR, "refs", name + ".blend"))

        d_out = os.path.join(L.OUT_DIR, "inputs", name)
        os.makedirs(d_out, exist_ok=True)
        center = (g.bmin + g.bmax) / 2
        extent = float(g.size.max()) * 1.2
        corners = [(x, y, z) for x in (g.bmin[0], g.bmax[0]) for y in (g.bmin[1], g.bmax[1])
                   for z in (g.bmin[2], g.bmax[2])]
        views = {"front": ((0, 1, 0), (0, 0, 1), extent),
                 "side": ((-1, 0, 0), (0, 0, 1), extent),
                 "top": ((0, 0, -1), (0, 1, 0), extent),
                 "threequarter": ((-0.75, 1.0, -0.7), (0, 0, 1), float(np.linalg.norm(g.size)) * 1.1)}
        for vn, (d, up, ext) in views.items():
            mask, nrm, _ = L.cast_view(g.bvh, center, d, up, ext, IMG,
                                       corners=corners if vn != "threequarter" else None,
                                       normals=True)
            if vn != "threequarter":
                sil = np.where(mask[..., None], 0.0, 1.0) * np.ones((1, 1, 3), np.float32)
                L.save_png(sil.astype(np.float32), os.path.join(d_out, f"{vn}_silhouette.png"))
            L.save_png(L.shade(mask, nrm, d, up), os.path.join(d_out, f"{vn}_shaded.png"))
        if section:
            sm = render_section(g, center, extent, corners)
            L.save_png((np.where(sm[..., None], 0.0, 1.0) * np.ones((1, 1, 3), np.float32)).astype(np.float32),
                       os.path.join(d_out, "section_silhouette.png"))
            bd, bup = (0, 0, 1), (0, -1, 0)  # camera at -Z looking +Z (underside)
            mask, nrm, _ = L.cast_view(g.bvh, center, bd, bup, extent, IMG, corners=corners, normals=True)
            L.save_png(L.shade(mask, nrm, bd, bup), os.path.join(d_out, "bottom_shaded.png"))
            L.save_png((np.where(mask[..., None], 0.0, 1.0) * np.ones((1, 1, 3), np.float32)).astype(np.float32),
                       os.path.join(d_out, "bottom_silhouette.png"))
        dims = {
            "case": name, "units": "metres",
            "conventions": "Z up, front faces -Y, +X is the object's right when seen from the front",
            "bbox_min": [round(float(x), 4) for x in g.bmin],
            "bbox_max": [round(float(x), 4) for x in g.bmax],
            "size_xyz": [round(float(x), 4) for x in g.size],
            "bbox_center": [round(float(x), 4) for x in center],
            "image_px": IMG,
            "orthographic_views": {
                "extent_m": round(extent, 4),
                "note": "front/side/top images are orthographic, centred on bbox_center, square, "
                        "the full image width/height spans extent_m metres (pixels_per_metre = image_px/extent_m).",
                "pixels_per_metre": round(IMG / extent, 3),
                "front": "camera at -Y looking +Y; image right = +X; image up = +Z",
                "side": "camera at +X looking -X; image right = +Y; image up = +Z",
                "top": "camera at +Z looking -Z; image right = +X; image up = +Y",
                "threequarter": "perspective-free shaded view from front-right-above (camera at -Y, +X, +Z); not to scale",
            },
        }
        if section:
            dims["orthographic_views"]["section"] = ("half-section: object cut by the plane y = bbox_center y, seen from -Y like front "
                                                     "(image right = +X, up = +Z, same extent); black = cut material, white = air or beyond the cut")
            dims["orthographic_views"]["bottom"] = "camera at -Z looking +Z (underside); image up = -Y, image right = +X"
        with open(os.path.join(d_out, "dims.json"), "w", encoding="utf-8") as f:
            json.dump(dims, f, indent=2)
    print("make_refs done")


main()
