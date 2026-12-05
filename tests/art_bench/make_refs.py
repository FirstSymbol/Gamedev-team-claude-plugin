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


def main():
    args = L.script_args()
    names = args[args.index("--cases") + 1:] if "--cases" in args else L.case_names()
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
        with open(os.path.join(d_out, "dims.json"), "w", encoding="utf-8") as f:
            json.dump(dims, f, indent=2)
    print("make_refs done")


main()
