"""Render a multi-angle review contact sheet (headless-safe Workbench) for visual QA.

Modes: solid (studio light + cavity), random (color per object/part -> spot detached
parts), wire (black wireframe over solid -> topology), material (texture/material colors).
Usage:
  blender -b f.blend -P review_shots.py -- [--objects A B] [--out //review.png]
      [--views front right back left top three_quarter] [--mode solid|random|wire|material] [--res 512]
  MCP: prefer the `look` tool; this script is for agents without live viewport access.
Returns {"sheet": path, "views": [paths]} - open the PNG with your image reader.

Review modes (v2, EEVEE, fixed studio; any of these, `--compare` or `--studio` selects the studio pipeline):
  zebra   reflection-line stripes (industrial-design surface review). Each pixel shows the stripe of the
          REFLECTED view ray (parallel angular stripes about --zebra-axis x|y|z, period --zebra-width degrees,
          default 10), computed analytically in an emission material override - exact, no probe blur.
          --zebra-cross adds a second pass with the axis rotated 90 degrees (z -> x, x/y -> z).
          Stripes are fixed in WORLD space, so the same object looks the same from any candidate camera.
          READOUT: smooth continuous stripes = G2 (curvature continuous); a kink (stripe bends, stays joined)
          = G1 break (crease or ridge); a jump (stripe cut and shifted/offset) = G0 break (gap or step);
          wobbly, bunched or fanning stripes = lumps / curvature noise. Judge on the shade-smooth mesh.
          Fallback when EEVEE cannot render (or --zebra-engine workbench): Workbench with a generated zebra
          matcap. A matcap is VIEW-DEPENDENT (stripes follow the camera, not the world): compare only
          within one view, never across views.
  raking  one low grazing key sun, 10 degrees off the image plane (from azimuth --rake-azimuth, deg in the
          image plane, 0 = from the right, 90 = from the top) + a weak fill, matte grey. Shows shallow bumps,
          grooves, rims and creases as light/shadow pairs; rotate the azimuth to reveal ridges parallel to it.
Comparison (--compare A.blend:Obj B.blend:Obj C ... | in-file names, 'A+B' = group; --labels L1 L2 ...):
  every candidate is rendered alone with the SAME cameras (computed once from the union bounds, or from
  --frame-from <label|index>, or from --region x0,x1,y0,y1,z0,z1 world box, which also crops depth), lights,
  exposure and resolution. Sheet: rows = candidates, columns = views (x modes); sha256 of the PNG is returned
  and printed (deterministic: same inputs -> same hash). Per-render camera matrices are returned
  ("cameras", "cameras_identical"). Source .blend files are only read, never saved.
Studio preset --studio standard (STUDIOS dict below): 3-point area-light rig (key/fill/rim placed in the
  camera frame, power = irradiance * (3.14 * distance^2), i.e. scaled by the bounds so exposure never depends
  on model size), neutral grey 0.22 background, 85 mm lens, margin 1.08, 32 TAA samples; --ortho switches to
  an orthographic camera. Limits: wire mode is legacy-only; parented candidates loaded from another file
  lose their parent; the compare pipeline hides every other scene object.
"""
import hashlib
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


def _run_legacy(objects=None, out="", views=None, mode="solid", res=512, **_):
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


# ---------------------------------------------------------------- studio pipeline (zebra / raking / compare)
# One preset = one data dict, so every review uses the same camera + light + exposure.
# lights: (name, azimuth deg [0 = behind the camera, + = camera right], elevation deg, irradiance W/m2, size x radius)
STUDIOS = {"standard": {
    "lens": 85.0, "ortho": False, "margin": 1.08, "bg": 0.22, "albedo": 0.6, "samples": 32, "light_dist": 4.0,
    "lights": [("key", -40.0, 35.0, 3.0, 1.2), ("fill", 55.0, 10.0, 0.9, 2.0), ("rim", 160.0, 30.0, 2.0, 1.0)],
}}
RAKE = {"grazing_deg": 10.0, "key": 3.0, "fill": 0.25, "albedo": 0.5}   # sun strengths (W/m2)
CROSS_AXIS = {"x": "z", "y": "z", "z": "x"}
_FONT = {  # 5x7 bitmap, 7 rows of 5 bits, hex
    "A": "0E1111 1F1111 11", "B": "1E1111 1E1111 1E", "C": "0E1110 101011 0E", "D": "1E1111 111111 1E",
    "E": "1F1010 1E1010 1F", "F": "1F1010 1E1010 10", "G": "0E1110 171111 0F", "H": "111111 1F1111 11",
    "I": "0E0404 040404 0E", "J": "070202 020212 0C", "K": "111214 181412 11", "L": "101010 101010 1F",
    "M": "111B15 151111 11", "N": "111119 151311 11", "O": "0E1111 11111 10E", "P": "1E1111 1E1010 10",
    "Q": "0E1111 111512 0D", "R": "1E1111 1E1412 11", "S": "0F1010 0E0101 1E", "T": "1F0404 040404 04",
    "U": "111111 111111 0E", "V": "111111 11110A 04", "W": "111111 151515 0A", "X": "11110A 040A11 11",
    "Y": "11110A 040404 04", "Z": "1F0102 040810 1F", "0": "0E1113 151911 0E", "1": "040C04 040404 0E",
    "2": "0E1101 020408 1F", "3": "1F0204 020111 0E", "4": "02060A 121F02 02", "5": "1F101E 010111 0E",
    "6": "060810 1E1111 0E", "7": "1F0102 040808 08", "8": "0E1111 0E1111 0E", "9": "0E1111 0F0102 0C",
    "-": "000000 1F0000 00", "_": "000000 000000 1F", ".": "000000 00000C 0C", ":": "000C0C 000C0C 00",
    "/": "010102 040810 10", "+": "000404 1F0404 00", " ": "000000 000000 00", "?": "0E1101 020400 04",
}
_FONT["O"] = "0E1111 111111 0E"


def _glyph(ch):
    s = _FONT.get(ch.upper(), _FONT["?"]).replace(" ", "")
    return [int(s[i:i + 2], 16) for i in range(0, 14, 2)]


def _stamp(img, text, x, y, scale=2):
    """White 5x7 text on a black band into a top-down (h, w, 4) array."""
    w, h = (len(text) * 6 + 1) * scale, 9 * scale
    img[y:y + h, x:x + w, :3] = 0.0
    img[y:y + h, x:x + w, 3] = 1.0
    for i, ch in enumerate(text):
        for r, row in enumerate(_glyph(ch)):
            for b in range(5):
                if row >> (4 - b) & 1:
                    yy, xx = y + (r + 1) * scale, x + (i * 6 + b + 1) * scale
                    img[yy:yy + scale, xx:xx + scale, :3] = 1.0


def _corners_of(obs):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in obs:
        eo = o.evaluated_get(dg)
        mw = eo.matrix_world
        pts += [tuple(mw @ Vector(c)) for c in eo.bound_box]
    return np.array(pts, dtype=float)


def _box(lo, hi):
    return np.array([(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], dtype=float)


def _frame(corners, d, st, ortho, crop):
    """Camera pose that fits `corners` (8 box corners) for view direction d (camera sits at +d from the centre)."""
    c = (corners.min(0) + corners.max(0)) / 2
    q = (-d).to_track_quat("-Z", "Y")
    right, up = q @ Vector((1, 0, 0)), q @ Vector((0, 1, 0))
    rel = corners - c
    half = max(np.abs(rel @ np.array(right)).max(), np.abs(rel @ np.array(up)).max(), 1e-6) * st["margin"]
    zs = rel @ np.array(d)
    zmax, zmin = float(zs.max()), float(zs.min())
    dist = (zmax - zmin) + 2 * half if ortho else half / (18.0 / st["lens"]) + zmax
    if crop:   # region: depth-crop to the box
        c0, c1 = max(dist - zmax - 1e-4, 1e-4), dist - zmin + 1e-4
    else:
        c0, c1 = max((dist - zmax) * 0.5, dist * 1e-3), (dist - zmin) * 1.5
    return dict(c=Vector(c), d=d, q=q, right=right, up=up, half=half, dist=dist, clip=(c0, c1))


def _ensure_nodes(idb):
    """Materials/worlds always have node trees from Blender 5.0 (use_nodes deprecated); set it only on older builds."""
    if getattr(idb, "node_tree", None) is None and hasattr(idb, "use_nodes"):
        idb.use_nodes = True
    return idb


def _diffuse_mat(name, albedo):
    m = _ensure_nodes(bpy.data.materials.new(name))
    nt = m.node_tree
    nt.nodes.clear()
    bsdf, out = nt.nodes.new("ShaderNodeBsdfDiffuse"), nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf.inputs["Color"].default_value = (albedo, albedo, albedo, 1.0)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return m


def _zebra_mat(axis, period_deg):
    """Emission = stripe of the reflected view ray: fract(asin(R.axis) / period) > 0.5 (R in world space)."""
    m = _ensure_nodes(bpy.data.materials.new("QA_Zebra_" + axis))
    nt = m.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    geo, neg, refl = N("ShaderNodeNewGeometry"), N("ShaderNodeVectorMath"), N("ShaderNodeVectorMath")
    neg.operation, refl.operation = "SCALE", "REFLECT"
    neg.inputs[3].default_value = -1.0
    sep, safe, asin, mul, fr, gt = (N("ShaderNodeSeparateXYZ"), N("ShaderNodeMath"), N("ShaderNodeMath"),
                                    N("ShaderNodeMath"), N("ShaderNodeMath"), N("ShaderNodeMath"))
    safe.operation, asin.operation, mul.operation, fr.operation, gt.operation = (
        "MULTIPLY", "ARCSINE", "MULTIPLY", "FRACT", "GREATER_THAN")
    safe.inputs[1].default_value = 0.9999
    mul.inputs[1].default_value = 1.0 / math.radians(period_deg)
    gt.inputs[1].default_value = 0.5
    emi, out = N("ShaderNodeEmission"), N("ShaderNodeOutputMaterial")
    L = nt.links.new
    L(geo.outputs["Incoming"], neg.inputs[0])
    L(neg.outputs[0], refl.inputs[0])
    L(geo.outputs["Normal"], refl.inputs[1])
    L(refl.outputs[0], sep.inputs[0])
    L(sep.outputs["XYZ".index(axis.upper())], safe.inputs[0])
    L(safe.outputs[0], asin.inputs[0])
    L(asin.outputs[0], mul.inputs[0])
    L(mul.outputs[0], fr.inputs[0])
    L(fr.outputs[0], gt.inputs[0])
    L(gt.outputs[0], emi.inputs["Color"])
    L(emi.outputs[0], out.inputs["Surface"])
    return m


def _zebra_matcap(path, axis, period_deg, n=256):
    """View-dependent fallback: stripes of the reflected ray in VIEW space (x right, y up, z to viewer)."""
    y, x = np.mgrid[0:n, 0:n]
    u, v = (x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1
    rr = u * u + v * v
    nz = np.sqrt(np.clip(1 - rr, 0, 1))
    comp = {"x": 2 * nz * u, "y": 2 * nz * v, "z": -1 + 2 * nz * nz}[axis]
    s = ((np.degrees(np.arcsin(np.clip(comp, -1, 1))) / period_deg) % 1.0 > 0.5).astype(np.float32)
    s = np.where(rr < 1, s, 0.5)
    px = np.stack([s, s, s, np.ones_like(s)], axis=-1).astype(np.float32)
    im = bpy.data.images.new("QA_Matcap", n, n, alpha=True)
    im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(px.ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)


def _read_raw(p):
    im = bpy.data.images.load(p, check_existing=False)
    try:
        im.colorspace_settings.name = "Non-Color"
    except TypeError:
        pass
    w, h = im.size
    a = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(h, w, 4)[::-1].copy()   # top-down


def _write_raw(p, top_down):
    h, w = top_down.shape[:2]
    im = bpy.data.images.new("QA_Sheet", w, h, alpha=True)
    try:
        im.colorspace_settings.name = "Non-Color"
    except TypeError:
        pass
    im.pixels.foreach_set(np.ascontiguousarray(top_down[::-1]).ravel())
    im.filepath_raw, im.file_format = p, "PNG"
    im.save()
    bpy.data.images.remove(im)


def _load_candidate(spec, sc, temp):
    """'A.blend:Obj' (read-only append), 'Obj' or 'Obj1+Obj2' (already in the file) -> list of objects."""
    if ":" in spec and spec.rsplit(":", 1)[0].lower().endswith(".blend"):
        path, name = spec.rsplit(":", 1)
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            names = name.split("+")
            missing = [n for n in names if n not in src.objects]
            if missing:
                raise KeyError(f"{path}: objects not found {missing}")
            dst.objects = names
        obs = list(dst.objects)
        for o in obs:
            sc.collection.objects.link(o)
            temp.append(o)
        return obs
    return [bpy.data.objects[n] for n in spec.split("+")] if all(n in bpy.data.objects for n in spec.split("+")) \
        else (_ for _ in ()).throw(KeyError(f"object(s) not found: {spec}"))


def _run_studio(objects, out, views, modes, res, compare, labels, frame_from, region, studio, zwidth, zaxis,
                zcross, zengine, rake_az, ortho):
    bx.object_mode()
    st = STUDIOS[studio or "standard"]
    sc = bpy.context.scene
    r, sh = sc.render, sc.display.shading
    views = views or ["front", "right", "top", "three_quarter"]
    out = bpy.path.abspath(out) if out else os.path.join(
        os.path.dirname(bpy.data.filepath) or tempfile.gettempdir(), "review_sheet.png")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    base = os.path.splitext(out)[0]
    saved, temp, temp_data = [], [], []

    def S(obj, attr, val):
        saved.append((obj, attr, getattr(obj, attr)))
        setattr(obj, attr, val)

    passes = []
    for m in modes:
        if m == "zebra":
            passes.append((f"zebra:{zaxis}", "zebra", zaxis))
            if zcross:
                passes.append((f"zebra:{CROSS_AXIS[zaxis]}", "zebra", CROSS_AXIS[zaxis]))
        elif m in ("raking", "solid", "random", "material"):
            passes.append((m, m, None))
        else:
            raise ValueError(f"mode {m!r} is not supported in the studio/compare pipeline (wire: single legacy run)")
    cands = []
    try:
        if compare:
            for i, spec in enumerate(compare):
                lab = labels[i] if labels and i < len(labels) else spec.rsplit(":", 1)[-1]
                cands.append((lab, _load_candidate(spec, sc, temp)))
        else:
            obs = bx.objects(objects, types=("MESH", "CURVE", "FONT", "SURFACE", "CURVES", "VOLUME"))
            if not obs:
                raise ValueError("nothing to render")
            cands.append((labels[0] if labels else "", obs))
        for o in sc.objects:
            S(o, "hide_render", o not in {x for _, g in cands for x in g})
        for _, g in cands:
            for o in g:
                o.hide_render = False
        # ---- cameras: computed ONCE
        if region:
            rg = [float(v) for v in (region.split(",") if isinstance(region, str) else region)]
            corners = _box((rg[0], rg[2], rg[4]), (rg[1], rg[3], rg[5]))
        elif frame_from not in (None, ""):
            idx = int(frame_from) if str(frame_from).isdigit() else [c[0] for c in cands].index(frame_from)
            corners = _corners_of(cands[idx][1])
        else:
            corners = _corners_of([o for _, g in cands for o in g])
        use_ortho = bool(ortho or st["ortho"])
        frames = {}
        for v in views:
            d = Vector(DIRS[v] if isinstance(v, str) else v).normalized()
            frames[v] = _frame(corners, d, st, use_ortho, bool(region))
        radius = max(f["half"] for f in frames.values())
        # ---- scene state
        S(r, "engine", "BLENDER_EEVEE")
        S(r, "resolution_x", res)
        S(r, "resolution_y", res)
        S(r, "resolution_percentage", 100)
        S(r, "film_transparent", False)
        S(r, "filepath", r.filepath)
        r.image_settings.media_type = "IMAGE"
        r.image_settings.file_format = "PNG"
        for attr, val in (("view_transform", "Standard"), ("look", "None"), ("exposure", 0.0), ("gamma", 1.0)):
            try:
                S(sc.view_settings, attr, val)
            except (TypeError, ValueError):
                pass
        try:
            S(sc.eevee, "taa_render_samples", st["samples"])
        except AttributeError:
            pass
        S(sc, "camera", sc.camera)
        S(sc, "world", sc.world)
        S(bpy.context.view_layer, "material_override", None)
        world = _ensure_nodes(bpy.data.worlds.new("QA_World"))
        bgn = bx.node(world.node_tree, "BACKGROUND")
        bgn.inputs["Color"].default_value = (st["bg"], st["bg"], st["bg"], 1.0)
        bgn.inputs["Strength"].default_value = 1.0
        temp_data.append(("worlds", world))
        sc.world = world
        cam_data = bpy.data.cameras.new("QA_Cam")
        cam_data.sensor_width, cam_data.lens = 36.0, st["lens"]
        cam_data.sensor_fit = "AUTO"
        if use_ortho:
            cam_data.type = "ORTHO"
        cam = bpy.data.objects.new("QA_Cam", cam_data)
        sc.collection.objects.link(cam)
        temp.append(cam)
        temp_data.append(("cameras", cam_data))
        sc.camera = cam
        # lights (studio rig for solid, rake rig for raking); placed per view in the camera frame
        ldist = st["light_dist"] * radius

        def mk_light(name, kind, energy, size=None):
            ld = bpy.data.lights.new(name, kind)
            ld.energy = energy
            if kind == "AREA":
                ld.shape, ld.size = "SQUARE", size
            ob = bpy.data.objects.new(name, ld)
            sc.collection.objects.link(ob)
            ob.hide_render = True
            temp.append(ob)
            temp_data.append(("lights", ld))
            return ob
        rig = [(mk_light("QA_" + n, "AREA", e * math.pi * ldist ** 2, s * radius), az, el)
               for n, az, el, e, s in st["lights"]]
        rake = [mk_light("QA_rake_key", "SUN", RAKE["key"]), mk_light("QA_rake_fill", "SUN", RAKE["fill"])]
        mats = {}
        cells, rec = {}, []
        for pname, kind, par in passes:
            fname = pname.replace(":", "_")
            wb = kind in ("random", "material")
            matcap = False
            if kind == "zebra":
                mats[pname] = _zebra_mat(par, zwidth)
                matcap = zengine == "workbench"
            elif kind == "raking":
                mats[pname] = _diffuse_mat("QA_Rake", RAKE["albedo"])
            elif kind == "solid":
                mats[pname] = _diffuse_mat("QA_Solid", st["albedo"])
            if kind in mats or pname in mats:
                temp_data.append(("materials", mats[pname]))
            if wb or matcap:
                r.engine = "BLENDER_WORKBENCH"
                for attr, val in (("light", "STUDIO"), ("show_cavity", False), ("show_object_outline", False)):
                    S(sh, attr, val)
                if matcap:
                    mp = os.path.join(os.path.dirname(out), f"QA_zebra_matcap_{par}.png")
                    _zebra_matcap(mp, par, zwidth)
                    sl = bpy.context.preferences.studio_lights.load(mp, "MATCAP")
                    S(sh, "light", "MATCAP")
                    S(sh, "studio_light", sl.name)
                else:
                    S(sh, "color_type", "RANDOM" if kind == "random" else "MATERIAL")
                bpy.context.view_layer.material_override = None
            else:
                r.engine = "BLENDER_EEVEE"
                bpy.context.view_layer.material_override = mats[pname]
            cand_all = {x for _, g in cands for x in g}
            for ci, (lab, grp) in enumerate(cands):
                for o in sc.objects:  # appended candidates are in temp too: hide every other candidate
                    if o in cand_all or o not in temp:
                        o.hide_render = o not in grp
                for v in views:
                    f = frames[v]
                    cam.location = f["c"] + f["d"] * f["dist"]
                    cam.rotation_euler = f["q"].to_euler()
                    cam_data.clip_start, cam_data.clip_end = f["clip"]
                    if use_ortho:
                        cam_data.ortho_scale = 2 * f["half"]
                    for o in temp:
                        if o.type == "LIGHT":
                            o.hide_render = True
                    if kind == "solid":
                        for ob, az, el in rig:
                            a, e = math.radians(az), math.radians(el)
                            dv = f["d"] * (math.cos(e) * math.cos(a)) + f["right"] * (math.cos(e) * math.sin(a)) \
                                + f["up"] * math.sin(e)
                            ob.location = f["c"] + dv * ldist
                            ob.rotation_euler = (-dv).to_track_quat("-Z", "Y").to_euler()
                            ob.hide_render = False
                    elif kind == "raking":
                        g, a = math.radians(RAKE["grazing_deg"]), math.radians(rake_az)
                        dv = (f["right"] * math.cos(a) + f["up"] * math.sin(a)) * math.cos(g) + f["d"] * math.sin(g)
                        rake[0].rotation_euler = dv.to_track_quat("Z", "Y").to_euler()
                        rake[1].rotation_euler = f["d"].to_track_quat("Z", "Y").to_euler()
                        rake[0].hide_render = rake[1].hide_render = False
                    bpy.context.view_layer.update()
                    p = f"{base}_{ci}_{v}_{fname}.png"
                    r.filepath = p
                    bpy.ops.render.render(write_still=True)
                    cells[(ci, pname, v)] = p
                    rec.append((ci, pname, v, [round(x, 6) for row in cam.matrix_world for x in row]))
        # ---- sheet: rows = candidates, columns = (mode, view)
        colkeys = [(pn, v) for pn, _, _ in passes for v in views]
        sheet = np.empty((len(cands) * res, len(colkeys) * res, 4), dtype=np.float32)
        sheet[:] = (st["bg"], st["bg"], st["bg"], 1.0)
        for ci in range(len(cands)):
            for cj, (pn, v) in enumerate(colkeys):
                a = _read_raw(cells[(ci, pn, v)])
                sheet[ci * res:(ci + 1) * res, cj * res:(cj + 1) * res] = a
                tag = f"{cands[ci][0]} {v} {pn}".strip()
                _stamp(sheet, tag[:max(res // 12 - 1, 4)], cj * res + 2, ci * res + 2)
        _write_raw(out, sheet)
        engine_used = "workbench-matcap(view-dependent)" if zengine == "workbench" and "zebra" in modes else "eevee"
    finally:
        for o, attr, val in reversed(saved):
            try:
                setattr(o, attr, val)
            except (ReferenceError, TypeError, AttributeError):
                pass
        for o in temp:
            try:
                bpy.data.objects.remove(o)
            except ReferenceError:
                pass
        for coll, d in temp_data:
            try:
                getattr(bpy.data, coll).remove(d)
            except (ReferenceError, KeyError, RuntimeError):
                pass
    sha = hashlib.sha256(open(out, "rb").read()).hexdigest()
    cams = {}
    for ci, pn, v, mat in rec:
        cams.setdefault(v, []).append(mat)
    identical = all(all(m == ms[0] for m in ms) for ms in cams.values())
    return {"ok": True, "sheet": out, "sha256": sha, "engine": engine_used, "layout": f"{len(colkeys)}x{len(cands)}",
            "rows": [c[0] for c in cands], "columns": [f"{v}/{pn}" for pn, v in colkeys],
            "cells": {f"{ci}|{pn}|{v}": p for (ci, pn, v), p in cells.items()},
            "cameras": {v: ms[0] for v, ms in cams.items()}, "cameras_identical": identical,
            "framing": {"region": region, "frame_from": frame_from, "ortho": use_ortho, "studio": studio or "standard"}}


def run(objects=None, out="", views=None, mode="solid", res=512, compare=None, labels=None, frame_from=None,
        region=None, studio=None, zebra_width=10.0, zebra_axis="z", zebra_cross=False, zebra_engine="auto",
        rake_azimuth=30.0, ortho=False, **_):
    modes = [mode] if isinstance(mode, str) else list(mode)
    if not compare and not studio and len(modes) == 1 and modes[0] in ("solid", "random", "wire", "material"):
        return _run_legacy(objects=objects, out=out, views=views, mode=modes[0], res=res)
    return _run_studio(objects, out, views, modes, res, compare, labels, frame_from, region, studio,
                       zebra_width, zebra_axis, zebra_cross, zebra_engine, rake_azimuth, ortho)


if __name__ == "__main__":
    p = bx.add_common(bx.parser(__doc__), save=False)
    p.add_argument("--out", default="")
    p.add_argument("--views", nargs="*", default=None, choices=list(DIRS))
    p.add_argument("--mode", nargs="+", default=["solid"],
                   choices=["solid", "random", "wire", "material", "zebra", "raking"])
    p.add_argument("--res", type=int, default=512)
    p.add_argument("--compare", nargs="+", default=None, help="A.blend:Obj B.blend:Obj ... or in-file names")
    p.add_argument("--labels", nargs="*", default=None)
    p.add_argument("--frame-from", dest="frame_from", default=None, help="label or index of the framing candidate")
    p.add_argument("--region", default=None, help="x0,x1,y0,y1,z0,z1 world box (crop + framing)")
    p.add_argument("--studio", default=None, choices=list(STUDIOS))
    p.add_argument("--ortho", action="store_true")
    p.add_argument("--zebra-width", dest="zebra_width", type=float, default=10.0, help="stripe period, degrees")
    p.add_argument("--zebra-axis", dest="zebra_axis", default="z", choices=["x", "y", "z"])
    p.add_argument("--zebra-cross", dest="zebra_cross", action="store_true", help="add a pass rotated 90 degrees")
    p.add_argument("--zebra-engine", dest="zebra_engine", default="auto", choices=["auto", "eevee", "workbench"])
    p.add_argument("--rake-azimuth", dest="rake_azimuth", type=float, default=30.0)
    bx.cli(run, p)
