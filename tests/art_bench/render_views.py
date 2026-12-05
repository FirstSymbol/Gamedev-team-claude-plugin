"""Render every candidate in a results dir with the SAME shaded 3/4 view and framing as the reference
input (ray-cast shading from artbench_lib), so models are compared like for like.
Usage: blender -b --factory-startup --python render_views.py -- <results dir>
Writes <case>-<run>.view.png next to each <case>-<run>.candidate.blend.
"""
import glob
import json
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artbench_lib as L  # noqa: E402

IMG = 768


def main():
    rd = os.path.abspath(L.script_args()[0])  # relative paths break after open_mainfile
    for cand in sorted(glob.glob(os.path.join(rd, "*.candidate.blend"))):
        base = os.path.basename(cand)[: -len(".candidate.blend")]
        case = base.rsplit("-", 1)[0]
        dims_p = os.path.join(L.OUT_DIR, "inputs", case, "dims.json")
        if not os.path.exists(dims_p):
            continue
        dims = json.load(open(dims_p, encoding="utf-8"))
        center = np.array(dims["bbox_center"], dtype=np.float64)
        size = np.array(dims["size_xyz"], dtype=np.float64)
        bpy.ops.wm.open_mainfile(filepath=cand)
        objs, _ = L.pick_candidate()
        if not objs:
            continue
        g = L.extract(objs)
        d, up = (-0.75, 1.0, -0.7), (0, 0, 1)
        mask, nrm, _ = L.cast_view(g.bvh, center, d, up, float(np.linalg.norm(size)) * 1.1, IMG, normals=True)
        out = os.path.join(rd, base + ".view.png")
        L.save_png(L.shade(mask, nrm, d, up), out)
        print("view", out)
        if "--all" in sys.argv:  # orthographic views framed exactly like the reference inputs
            ext = dims["orthographic_views"]["extent_m"]
            for vn, (d2, up2) in {"front": ((0, 1, 0), (0, 0, 1)), "side": ((-1, 0, 0), (0, 0, 1)),
                                  "top": ((0, 0, -1), (0, 1, 0))}.items():
                m2, n2, _ = L.cast_view(g.bvh, center, d2, up2, ext, IMG, normals=True)
                L.save_png(L.shade(m2, n2, d2, up2), os.path.join(rd, f"{base}.{vn}.png"))


main()
