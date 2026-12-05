"""Render a multi-angle review contact sheet (headless-safe Workbench) for visual QA.

Modes: solid (studio light + cavity), random (color per object/part -> spot detached
parts), wire (black wireframe over solid -> topology), material (texture/material colors).
Usage:
  blender -b f.blend -P review_shots.py -- [--objects A B] [--out //review.png]
      [--views front right back left top three_quarter] [--mode solid|random|wire|material] [--res 512]
  MCP: prefer the `look` tool; this script is for agents without live viewport access.
Returns {"sheet": path, "views": [paths]} - open the PNG with your image reader.
"""
import math
import os
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

DIRS = {"front": (0, -1, 0.15), "back": (0, 1, 0.15), "right": (1, 0, 0.15), "left": (-1, 0, 0.15),
        "top": (0, -0.001, 1), "bottom": (0, 0.001, -1), "three_quarter": (1, -1, 0.6)}


def _bounds(obs):
    bpy.context.view_layer.update()  # bound_box is stale on freshly built objects
    pts = [o.matrix_world @ Vector(c) for o in obs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return (lo + hi) / 2, max((hi - lo).length / 2, 1e-3)


def _load_px(p):
    im = bpy.data.images.load(p, check_existing=False)
    a = np.empty(im.size[0] * im.size[1] * 4, dtype=np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a


def _wire_overlay(sc, obs, wires, shaded_path, strength=0.85):
    """Render a FLAT mask (white mesh, black edge strips) and darken the shaded image by it,
    so edges come out as thin flat dark lines with correct occlusion, like the viewport overlay."""
    sh, r = sc.display.shading, sc.render
    keep = (sh.light, sh.show_cavity, sh.show_object_outline, r.filepath)
    cols = {o: tuple(o.color) for o in obs}
    mask = os.path.splitext(shaded_path)[0] + "_mask.png"
    try:
        sh.light, sh.show_cavity, sh.show_object_outline = "FLAT", False, False
        for o in obs:
            o.color = (1, 1, 1, 1)
        for w in wires:
            w.hide_render = False
        r.filepath = mask
        bpy.ops.render.render(write_still=True)
    finally:
        sh.light, sh.show_cavity, sh.show_object_outline, r.filepath = keep
        for o, c in cols.items():
            o.color = c
        for w in wires:
            w.hide_render = True
    a, m = _load_px(shaded_path), _load_px(mask)
    a, m = a.reshape(-1, 4), m.reshape(-1, 4)
    luma = m[:, :3].mean(axis=1, keepdims=True)
    on_mesh = np.abs(a[:, :3] - a[0, :3]).sum(axis=1, keepdims=True) > 1e-3  # background stays clean
    a[:, :3] *= 1.0 - strength * (1.0 - luma) * on_mesh
    im = bpy.data.images.load(shaded_path, check_existing=False)
    im.pixels.foreach_set(a.ravel())
    im.filepath_raw, im.file_format = shaded_path, "PNG"
    im.save()
    bpy.data.images.remove(im)
    os.remove(mask)


def run(objects=None, out="", views=None, mode="solid", res=512, **_):
    bx.object_mode()
    obs = bx.objects(objects, types=("MESH", "CURVE", "FONT", "SURFACE", "CURVES", "VOLUME"))
    if not obs:
        raise ValueError("nothing to render")
    views = views or ["front", "right", "top", "three_quarter"]
    sc = bpy.context.scene
    out = bpy.path.abspath(out) if out else os.path.join(
        os.path.dirname(bpy.data.filepath) or tempfile.gettempdir(), "review_sheet.png")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)

    # snapshot settings we touch, restore after
    r, sh = sc.render, sc.display.shading
    saved = dict(engine=r.engine, rx=r.resolution_x, ry=r.resolution_y, pct=r.resolution_percentage,
                 fp=r.filepath, cam=sc.camera, light=sh.light, color=sh.color_type,
                 cavity=sh.show_cavity, outline=sh.show_object_outline, transp=r.film_transparent)
    hidden = {o: o.hide_render for o in sc.objects}
    temp = []
    try:
        for o in sc.objects:
            o.hide_render = o not in obs
        r.engine = "BLENDER_WORKBENCH"
        r.resolution_x = r.resolution_y = res
        r.resolution_percentage = 100
        r.film_transparent = False
        r.image_settings.media_type = "IMAGE"
        r.image_settings.file_format = "PNG"
        sh.light = "STUDIO"
        sh.show_cavity = mode in ("solid", "wire")
        sh.show_object_outline = True
        sh.color_type = {"random": "RANDOM", "material": "MATERIAL", "wire": "OBJECT"}.get(mode, "SINGLE")
        wires = []
        if mode == "wire":
            # Wire = 2 passes: shaded render + FLAT mask (white mesh, black edge strips), multiplied.
            # Never show the Wireframe-modifier strips themselves under studio light: lit, offset tubes
            # read as a rope "fishing net", not polygons (owner feedback 2026-12-05).
            wire_t = _bounds(obs)[1] * 0.002
            for o in obs:
                if o.type != "MESH":
                    continue
                w = o.copy()
                w.data = o.data
                m = w.modifiers.new("QA_Wire", "WIREFRAME")
                m.thickness, m.offset, m.use_even_offset = wire_t, 0.0, True
                w.color = (0, 0, 0, 1)
                w.hide_render = True
                sc.collection.objects.link(w)
                temp.append(w)
                wires.append(w)
                o.color = (0.8, 0.8, 0.8, 1)

        cam_data = bpy.data.cameras.new("QA_Cam")
        cam_data.lens = 50
        cam = bpy.data.objects.new("QA_Cam", cam_data)
        sc.collection.objects.link(cam)
        temp.append(cam)
        sc.camera = cam
        center, radius = _bounds(obs)
        fov = 2 * math.atan(cam_data.sensor_width / (2 * cam_data.lens))
        dist = radius / math.sin(fov / 2) * 1.05
        cam_data.clip_end = dist * 4
        cam_data.clip_start = dist / 1000
        paths = []
        for v in views:
            d = Vector(DIRS[v] if isinstance(v, str) else v).normalized()
            cam.location = center + d * dist
            cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
            p = os.path.splitext(out)[0] + f"_{v}.png"
            r.filepath = p
            bpy.ops.render.render(write_still=True)
            if wires:
                _wire_overlay(sc, obs, wires, p)
            paths.append(p)

        # tile into a contact sheet
        imgs = []
        for p in paths:
            im = bpy.data.images.load(p, check_existing=False)
            a = np.empty(res * res * 4, dtype=np.float32)
            im.pixels.foreach_get(a)
            imgs.append(a.reshape(res, res, 4))
            bpy.data.images.remove(im)
        n = len(imgs)
        cols = n if n <= 3 else 2 if n == 4 else 3  # 1-3 views in one row: no empty cells
        rows = math.ceil(n / cols)
        sheet = np.empty((rows * res, cols * res, 4), dtype=np.float32)
        sheet[:] = imgs[0][0, 0]  # unused cells take the render background, not white
        for i, a in enumerate(imgs):
            rr, cc = rows - 1 - i // cols, i % cols  # pixel rows are bottom-up
            sheet[rr * res:(rr + 1) * res, cc * res:(cc + 1) * res] = a
        im = bpy.data.images.new("QA_Sheet", cols * res, rows * res, alpha=True)
        im.pixels.foreach_set(sheet.ravel())
        im.filepath_raw = out
        im.file_format = "PNG"
        im.save()
        bpy.data.images.remove(im)
    finally:
        for o in temp:
            data = o.data if o.type == "CAMERA" else None
            bpy.data.objects.remove(o)
            if data:
                bpy.data.cameras.remove(data)
        for o, h in hidden.items():
            o.hide_render = h
        r.engine, r.resolution_x, r.resolution_y = saved["engine"], saved["rx"], saved["ry"]
        r.resolution_percentage, r.filepath, sc.camera = saved["pct"], saved["fp"], saved["cam"]
        r.film_transparent = saved["transp"]
        sh.light, sh.color_type, sh.show_cavity = saved["light"], saved["color"], saved["cavity"]
        sh.show_object_outline = saved["outline"]
    return {"ok": True, "sheet": out, "views": paths, "layout": f"{cols}x{rows}", "order": views}


if __name__ == "__main__":
    p = bx.add_common(bx.parser(__doc__), save=False)
    p.add_argument("--out", default="")
    p.add_argument("--views", nargs="*", default=None, choices=list(DIRS))
    p.add_argument("--mode", default="solid", choices=["solid", "random", "wire", "material"])
    p.add_argument("--res", type=int, default=512)
    bx.cli(run, p)
