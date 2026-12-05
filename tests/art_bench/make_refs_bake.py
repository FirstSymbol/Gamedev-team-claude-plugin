"""Build the hidden reference + agent inputs for the `bake` case.

Usage: blender -b --factory-startup --python make_refs_bake.py
Writes out/refs/bake_high.blend (object `High`, HIDDEN), out/inputs/bake/{low.blend, front_shaded.png,
front_heightmap.png, section_x0.png, section_x043.png, closeup_bolt.png, closeup_emblem.png, dims.json}.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import artbench_lib as L
import bake_lib as B

S = B.SPEC
FRONT_PX = 1024
CLOSE_PX = 768
HEIGHT_LEVELS_PER_MM = 12.0     # heightmap: 128 = panel face, +12 grey levels per mm towards the viewer


def tri_bvh(ob):
    g = L.extract([ob])
    return g, g.bvh


def shade_view(mask, nrm, dep, d, right, up2):
    n = nrm.astype(np.float64)
    flip = (n @ np.array(d)) > 0
    n[flip] *= -1
    Ldir = np.array((-d * 0.65 + up2 * 0.55 - right * 0.45).normalized())
    s = 0.22 + 0.78 * np.clip(n @ Ldir, 0, 1)
    m = mask.astype(np.float64)
    r = max(6, int(dep.shape[0] * 0.012))
    db = B.box_blur(dep * m, r) / np.maximum(B.box_blur(m, r), 1e-6)
    diff = dep - db                              # >0: farther than surroundings (recess)
    ao = 1.0 - np.clip(diff * 50.0, 0, 0.35) + np.clip(-diff * 25.0, 0, 0.12)
    v = np.clip(s * ao, 0, 1)
    img = np.empty(mask.shape + (3,), np.float32)
    img[...] = 0.90
    img[mask] = np.stack([v[mask] * 0.90, v[mask] * 0.95, v[mask]], axis=1)
    return img


def render_ortho(bvh, center, d, up, extent, N):
    mask, nrm, dep = L.cast_view(bvh, center, d, up, extent, N, normals=True)
    dv, right, up2 = L.view_basis(d, up)
    return mask, nrm, dep, shade_view(mask, nrm, dep, dv, right, up2)


def section_image(bvh, x, path):
    """Front-surface profile along Z at a given X. Horizontal axis = Y (8 px/mm), vertical = Z (1 px/mm)."""
    W, H = 1024, 1024
    y0, ppm_y = -0.064, 8000.0          # image column c -> y = y0 + c / ppm_y
    ppm_z = 1000.0                      # image row r (from top) -> z = (H - 1 - r) / ppm_z
    img = np.ones((H, W, 3), np.float32)
    cols = np.arange(W)
    face_col = int(round((S["front_y"] - y0) * ppm_y))
    back_col = int(round((0.05 - y0) * ppm_y))
    for r in range(H):
        z = (H - 1 - r + 0.5) / ppm_z
        loc, _, _, _ = bvh.ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)), 3.0)
        if loc is None:
            continue
        c0 = int(round((loc.y - y0) * ppm_y))
        img[r, c0:back_col] = (0.25, 0.27, 0.32)
        img[r, face_col] = (0.9, 0.2, 0.2)                    # red = the flat panel face plane (y = -0.05)
    img[:, face_col - 1:face_col + 1][img[:, face_col - 1:face_col + 1].sum(-1) > 2.9] = (0.9, 0.2, 0.2)
    for z_mm in range(0, 1001, 100):                           # tick every 100 mm on the left edge
        r = H - 1 - int(z_mm)
        if 0 <= r < H:
            img[r, 0:24] = (0.1, 0.1, 0.1)
    B.save_png(img, path)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0      # no .blend1 backups next to the agent's inputs
    os.makedirs(os.path.join(B.OUT_DIR, "refs"), exist_ok=True)
    d_out = os.path.join(B.OUT_DIR, "inputs", "bake")
    os.makedirs(d_out, exist_ok=True)

    high = B.build_high()
    g, bvh = tri_bvh(high)
    print(f"[bake] high tris={g.tris} loose={g.loose} nonmanifold_edges={g.nonmanifold} "
          f"size={[round(float(x), 4) for x in g.size]} bmin={[round(float(x), 4) for x in g.bmin]}")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(B.OUT_DIR, "refs", "bake_high.blend"))
    high_bbox = {"bbox_min": [round(float(x), 4) for x in g.bmin], "bbox_max": [round(float(x), 4) for x in g.bmax],
                 "tris": int(g.tris)}

    # --- front orthographic, 1000 px/m (extent 1.024 m over 1024 px)
    cen = (0.0, S["front_y"], 0.5)
    ext = 1.024
    mask, nrm, dep, img = render_ortho(bvh, cen, (0, 1, 0), (0, 0, 1), ext, FRONT_PX)
    B.save_png(img, os.path.join(d_out, "front_shaded.png"))
    D = ext * 8.0
    y_hit = cen[1] - D + dep
    h_mm = (S["front_y"] - y_hit) * 1000.0                    # +toward viewer (raised), -into the panel
    hm = np.where(mask, np.clip(128 + h_mm * HEIGHT_LEVELS_PER_MM, 1, 255) / 255.0, 0.0)
    B.save_png(hm.astype(np.float32), os.path.join(d_out, "front_heightmap.png"))

    section_image(bvh, 0.0, os.path.join(d_out, "section_x0.png"))
    section_image(bvh, S["bolt"]["centres_xz"][1][0], os.path.join(d_out, "section_x043.png"))

    # --- 3/4 closeups (orthographic oblique, camera front-right-above)
    dv = (-0.55, 0.75, -0.40)
    bx, bz = S["bolt"]["centres_xz"][3]
    ex, ez = S["emblem"]["centre_xz"]
    for name, c, e in (("closeup_bolt", (bx, S["front_y"], bz), 0.10),
                       ("closeup_emblem", (ex, S["front_y"], ez), 0.42)):
        _, _, _, im = render_ortho(bvh, c, dv, (0, 0, 1), e, CLOSE_PX)
        B.save_png(im, os.path.join(d_out, name + ".png"))

    # --- the given low-poly
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    low = B.build_low()
    ltris = B.tri_count(low)
    print(f"[bake] low tris={ltris}")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(d_out, "low.blend"))

    g_, v_, e_, gv = S["groove"], S["vent"], S["emblem"], S["bolt"]
    dims = {
        "case": "bake", "units": "metres",
        "conventions": "Z up, front faces -Y, +X is the object's right when seen from the front, origin at base centre",
        "panel_size_xyz_m": list(S["size"]), "front_face_plane_y_m": S["front_y"],
        "low": {"file": "low.blend", "object": "Low", "tris": ltris, "uv": "UVMap, one island per face, no overlaps",
                "shading": "flat", "front_texel_density": "0.60 UV/m (about 1.2 px/mm at 2048)"},
        "high_reference_bbox_hint": "the real high is slightly deeper than the low because the bolts/emblem are raised",
        "normal_map": {"size": 2048, "format": "PNG, 8 or 16 bit", "space": "tangent, MikkTSpace (Low's own tangents)",
                       "convention": "OpenGL (+Y green = up in UV space)"},
        "details_mm": {
            "border_chamfer": {"width_mm": 1000 * S["border_chamfer"], "note": "all 12 edges of the panel, one flat 45 deg bevel"},
            "grooves": {"count": 2, "recessed_mm": 1000 * g_["depth"], "width_mm": 1000 * g_["width"],
                        "z_centres_m": list(g_["z_centres"]), "x_span_m": [-g_["x_half_length"], g_["x_half_length"]],
                        "profile": "trapezoid: 12 mm wide at the face, floor 6 mm wide (walls tapered, 3 mm run over the 5 mm depth)"},
            "bolts": {"count": 4, "raised_mm": 1000 * gv["height"], "shape": "hexagonal prism, vertex pointing along X",
                      "circumradius_mm_at_panel_face": 1000 * gv["circumradius"],
                      "wall_taper_run_mm": 1000 * gv["draft"],
                      "centres_xz_m": [list(c) for c in gv["centres_xz"]]},
            "emblem": {"raised_mm": 1000 * e_["height"], "shape": "hexagonal prism, vertex pointing along X",
                       "circumradius_mm_at_panel_face": 1000 * e_["circumradius"],
                       "wall_taper_run_mm": 1000 * e_["draft"],
                       "centre_xz_m": list(e_["centre_xz"])},
            "vent_slots": {"rows": len(v_["rows_z"]), "cols": len(v_["cols_x"]), "recessed_mm": 1000 * v_["depth"],
                           "slot_size_mm_xz": [1000 * v_["slot_x"], 1000 * v_["slot_z"]],
                           "row_z_m": list(v_["rows_z"]), "col_x_m": list(v_["cols_x"]),
                           "profile": "trapezoid: 50x12 mm at the face, floor 44x6 mm (3 mm taper run)"},
            "back_and_sides": "flat apart from the border chamfer",
        },
        "images": {
            "front_shaded.png": f"{FRONT_PX}px square, orthographic, camera at -Y looking +Y, image right = +X, up = +Z, "
                                f"{FRONT_PX / ext:.1f} px/m, centred on x=0,z=0.5; lit shading with a depth cue",
            "front_heightmap.png": f"same framing; grey 128 = panel face, +{HEIGHT_LEVELS_PER_MM:g} levels per mm towards the viewer "
                                   f"(raised), -{HEIGHT_LEVELS_PER_MM:g} per mm into the panel; 0 = background",
            "section_x0.png": "front-surface profile at x = 0: 1024x1024, horizontal axis = Y (8000 px/m, left edge y=-0.064), "
                              "vertical axis = Z (1000 px/m, bottom row z=0); dark = solid, red line = face plane y=-0.05, "
                              "ticks every 100 mm",
            "section_x043.png": "same at x = 0.43 (through the right-hand bolts)",
            "closeup_bolt.png": f"{CLOSE_PX}px, oblique orthographic (view dir {list(dv)}), 0.10 m wide, top-right bolt",
            "closeup_emblem.png": f"{CLOSE_PX}px, oblique orthographic (view dir {list(dv)}), 0.42 m wide, centre emblem",
        },
    }
    with open(os.path.join(d_out, "dims.json"), "w", encoding="utf-8") as f:
        json.dump(dims, f, indent=2)
    with open(os.path.join(B.OUT_DIR, "refs", "bake_high.json"), "w", encoding="utf-8") as f:
        json.dump(high_bbox, f, indent=2)
    print("make_refs_bake done")


main()
