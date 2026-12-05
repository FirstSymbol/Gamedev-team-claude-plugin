"""Stylised face features as sculpt_brush strokes + a measurer for feature centres/radii from ortho reference views.

Turns a small feature spec (eye socket + raised rim, brow, nose ball, nostrils, mouth line, ear cup) into deterministic
sculpt_brush strokes sized from the feature's own measured centre/radius, then runs them. Use after the proportions are right
(silhouette_fit) when eyes are flat discs, the brow is a bar and the nose/ears have no inner form. Recipes: references/face-sculpt-recipes.md.
Spec JSON: list of dicts, world metres, ONE side only (x > 0) when you run with symmetry X (the mirrored dabs do the other side):
  {"type":"eye_socket_rim","center":[x,y,z],"radius":R}       R = eyeball radius; optional socket_depth (0.3R), rim_height (0.25R),
                                                              rim_radius (1.8R, ring of the lip), mask:true (protect an eyeball merged into the mesh)
  {"type":"brow","from":[..],"to":[..]}                       inner end -> outer end above the eye; optional radius, height (m), crease (m)
  {"type":"nose_ball","center":[..],"radius":R}               optional height (0.45R)
  {"type":"nostrils","center":[..],"radius":R}                R = nose ball radius; optional spread (0.45R), drop (0.4R), depth (0.15R)
  {"type":"mouth_line","from":[..],"to":[..]}                 whole line across the face (centre part is kept once); optional corner_lift (m), depth (m)
  {"type":"ear_cup","center":[..],"radius":R,"normal":[..]}   normal = direction the cup faces (out of the ear); optional depth (0.25R), rim_height (0.12R)
Common keys: "center"/"from"/"to" may be any point near the surface (dabs are projected), "normal" optional (else the surface normal).
Strokes are applied in a fixed order: sockets, rims, brow, nose, nostrils, mouth, ear cups, then a light smooth pass on each lip.
measure(): from front/side ORTHO shaded refs + framing dims.json estimate eye (x,z,radius), nose, mouth centres, y from the side
silhouette: dark local concavities of the symmetrised front view give the eye ring (annulus correlation), the nose is the bump of the side
silhouette's front profile below the eyes, the mouth the darkest midline blob below the nose. Needs a shaded ref lit like the bench's
(key light upper-left, AO-like recesses); ref_compare's own rig does that. Same input -> same result.
Usage:
  blender -b head.blend -P face_features.py -- --measure front_shaded.png side_shaded.png --framing dims.json
  blender -b head.blend -P face_features.py -- --objects Head --features specs.json --symmetry X [--save out.blend]
  blender -b head.blend -P face_features.py -- --objects Head --auto front_shaded.png side_shaded.png --framing dims.json --symmetry X
  MCP: import face_features as ff; m = ff.run(measure=["f.png","s.png"], framing="dims.json"); ff.run(objects=["Head"], features=ff.specs_from_measure(m), symmetry="X")
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402
import ref_compare as rc  # noqa: E402
import sculpt_brush as sb  # noqa: E402

TYPES = ("eye_socket_rim", "brow", "nose_ball", "nostrils", "mouth_line", "ear_cup")
ORDER = {"socket": 0, "rim": 1, "brow": 2, "nose": 3, "nostril": 4, "mouth": 5, "ear": 6, "smooth": 7}
# draw/crease displacement of one pass of a ring stroke is about K * strength * brush_radius (calibrated in tests/blender/test_face_features.py)
K_DRAW = 1.0
UP = np.array([0.0, 0.0, 1.0])


# ---------------------------------------------------------------- measuring
def _framing(framing):
    d = framing
    if isinstance(framing, str):
        with open(bpy.path.abspath(framing), encoding="utf-8") as f:
            d = json.load(f)
    ov = d.get("orthographic_views", {})
    ext = float(ov.get("extent_m", d.get("extent_m", 0)) or 0)
    if ext <= 0:
        raise ValueError("framing needs extent_m (dims.json of the art_bench inputs)")
    return ext, np.array(d.get("bbox_center", d.get("center", [0, 0, 0])), dtype=np.float64)


def _lum(px):
    return px[..., :3].mean(axis=2).astype(np.float64)


def _dark(L, mask, size):
    """Concavity strength 0..1: how much darker than the local mean (masked box mean), inside the eroded mask."""
    Rn = max(6, round(0.1 * size))
    mean = rc._mmean(np.where(mask, L, 0.0), mask, Rn)
    d = np.clip((mean - L) / (mean + 0.05) - 0.08, 0.0, None)
    return np.where(rc._ero(mask, max(2, round(0.012 * size))), d, 0.0)


def _gfilter(a, w, fn):
    """Separable grey min/max filter over a (2*w+1) square (edge padded)."""
    out = a
    for ax in (0, 1):
        p = np.pad(out, [(w, w) if k == ax else (0, 0) for k in (0, 1)], mode="edge")
        n = out.shape[ax]
        sl = [np.take(p, np.arange(i, i + n), axis=ax) for i in range(2 * w + 1)]
        out = fn(np.stack(sl), axis=0)
    return out


def _thin(C, w):
    """Keep dark features narrower than ~2w px (sockets' crescents, slots); drop wide shadow blobs (grey top-hat of the darkness map)."""
    op = _gfilter(_gfilter(C, w, np.min), w, np.max)
    return np.clip(C - op, 0.0, None)


def _ring_search(C, allowed, radii):
    """Lower half-annulus correlation: mean concavity on the lower arc of the ring minus 0.7 x inside the disc.
    With a fixed key light only one side of a socket is dark; the lower arc is dark for either light side after symmetrising."""
    F = np.fft.rfft2(C)
    best = (-1e9, None, None)
    H, W = C.shape
    dyy = np.where(np.arange(H) < H / 2, np.arange(H), np.arange(H) - H)[:, None].astype(np.float64)  # +v = up (rows bottom-up)
    dxx = np.where(np.arange(W) < W / 2, np.arange(W), np.arange(W) - W)[None, :].astype(np.float64)
    for r in radii:
        d = np.hypot(dyy, dxx)
        # kernel centred at the origin gives the score AT the ring centre: sample arc points below the centre (dyy < -0.3 d)
        bw = max(2.0, 0.004 * max(H, W))  # constant band width so scores of different radii are comparable
        arc = ((d >= r - bw) & (d <= r + bw) & (dyy < -0.45 * d)).astype(np.float64)
        dsk = (d <= 0.6 * r).astype(np.float64)
        ring = np.fft.rfft2(np.roll(np.roll(arc / max(arc.sum(), 1), 0, 0), 0, 1))
        disc = np.fft.rfft2(dsk / max(dsk.sum(), 1))
        # correlation (not convolution): conj of the kernel spectrum
        s = np.fft.irfft2(F * np.conj(ring), s=C.shape) - DISC_W * np.fft.irfft2(F * np.conj(disc), s=C.shape)
        s = np.where(allowed, s, -1e9)
        i = int(np.argmax(s))
        v = float(s.flat[i])
        if v > best[0]:
            best = (v, np.unravel_index(i, s.shape), r)
    return best


DISC_W = 0.3  # weight of the "inside the ring must be lit" penalty


def _opening(f, w):
    """1D morphological opening (min then max over a window of w samples): removes bumps narrower than w."""
    p = w // 2
    a = np.pad(f, p, mode="edge")
    mn = np.array([a[i:i + w].min() for i in range(len(f) + 0)])
    b = np.pad(mn, p, mode="edge")
    return np.array([b[i:i + w].max() for i in range(len(f))])


def measure(front=None, side=None, framing=None, extent=None, center=None, eye_radius_frac=(0.04, 0.075), eye_scale=1.5, **_):
    """Estimate feature centres/radii (world metres) from ortho shaded refs. Returns {"eyes","nose","mouth","brow_z", "debug"}."""
    if isinstance(front, (list, tuple)):
        front, side = front[0], front[1]
    ext, c0 = _framing(framing) if framing else (float(extent), np.array(center if center is not None else [0, 0, 0], dtype=np.float64))
    fpx, spx = rc.load_rgba(front), rc.load_rgba(side)
    H, W = fpx.shape[:2]
    ppm = W / ext
    fm, _ = rc.ref_mask(fpx)
    sm, _ = rc.ref_mask(spx)
    size = max(H, W)
    # row v is bottom-up: z = cz + (v + 0.5 - H/2)/ppm ; front: x = cx + (u + 0.5 - W/2)/ppm ; side: y = cy + (u + 0.5 - W/2)/ppm
    zv = lambda v: c0[2] + (v + 0.5 - H / 2) / ppm  # noqa: E731
    xu = lambda u: c0[0] + (u + 0.5 - W / 2) / ppm  # noqa: E731
    yu = lambda u: c0[1] + (u + 0.5 - W / 2) / ppm  # noqa: E731
    cols = np.flatnonzero(fm.any(axis=0))
    rows = np.flatnonzero(fm.any(axis=1))
    mid = 0.5 * (cols[0] + cols[-1]) + 0.5  # symmetry axis (u) from the silhouette extent: includes both ears
    top, bot = rows[-1], rows[0]
    Ld = _lum(fpx)
    C = _dark(Ld, fm, size)
    flip = np.roll(C[:, ::-1], int(round(2 * mid - W)), axis=1)  # mirror about u = mid
    Cs = _thin(0.5 * (C + flip), max(4, round(0.012 * size)))
    uu = np.arange(W)[None, :] + 0.5
    vv = np.arange(H)[:, None] + 0.5
    span = cols[-1] - cols[0]
    hh = top - bot
    allowed = (mid - uu > 0.05 * span) & (mid - uu < 0.27 * span) & (vv < top - 0.12 * hh) & (vv > bot + 0.40 * hh)
    allowed = allowed & fm
    lo_r, hi_r = eye_radius_frac  # eye ring radius as a fraction of the full silhouette width (prior; widen it for unusual styles)
    radii = np.arange(max(6, lo_r * span), hi_r * span, max(1.0, 0.004 * size))
    score, ij, r_px = _ring_search(Cs, allowed, radii)
    if ij is None:
        raise ValueError("no eye ring found in the front view")
    ev, eu = int(ij[0]), int(ij[1])
    eye_x = abs(xu(mid - 0.5) - xu(eu))  # +X side, metres from the axis
    eye_z = zv(ev)
    eye_r = r_px / ppm
    # side silhouette: front profile (face looks to -Y = image left). f(v) = columns from the left edge; bump = f - opening(f)
    sc = np.flatnonzero(sm.any(axis=0))
    prof = np.full(H, np.nan)
    for v in range(H):
        nz = np.flatnonzero(sm[v])
        if nz.size:
            prof[v] = nz[0]
    ok = ~np.isnan(prof)
    f = np.where(ok, prof, np.nanmax(prof))
    f = -f  # larger = more forward (towards -Y)
    w = max(5, int(round(0.09 * size)) | 1)
    bump = np.where(ok, f - _opening(f, w), 0.0)
    ez_v = int(round((eye_z - c0[2]) * ppm + H / 2 - 0.5))
    lo = int(ez_v - 0.34 * hh)
    hi = int(ez_v - 0.35 * eye_r * ppm)  # at least 0.35 eye radii below the eye centre
    seg = bump[max(lo, 0):max(hi, 1)]
    nv = int(max(lo, 0) + int(np.argmax(seg))) if seg.size else int(ez_v - 0.2 * hh)
    nose_z = zv(nv)
    nb = float(bump[nv])
    half = np.flatnonzero(bump[max(lo, 0):max(hi, 1)] >= 0.5 * nb)
    nose_r = max(1.5 * 0.5 * (half.max() - half.min() + 1) / ppm, 0.004) if half.size else 0.7 * eye_r  # bump half-width -> ball radius
    # mouth: darkest compact midline blob below the nose (front concavity)
    band = np.abs(uu - mid) < 0.06 * span
    below = (vv < nv - 1.2 * nose_r * ppm)
    inner = rc._ero(fm, max(3, round(0.04 * size)))  # keep the dark chin underside / muzzle edge out of the search
    prof_m = np.where(band & below & inner, C, 0.0).sum(axis=1)
    mv = int(np.argmax(prof_m)) if prof_m.max() > 0 else int(bot + 0.08 * hh)
    row = np.where(band * 0 + (np.abs(vv - (mv + 0.5)) < 0.01 * size) & fm, C, 0.0).sum(axis=0)
    cu = np.flatnonzero(row > 0.5 * row.max()) if row.max() > 0 else np.array([int(mid)])
    m_half = max(0.5 * (cu.max() - cu.min() + 1) / ppm, 0.006)
    mouth_z = zv(mv)

    def y_at(z):
        v = int(round((z - c0[2]) * ppm + H / 2 - 0.5))
        v = int(np.clip(v, 0, H - 1))
        return float(yu(-f[v] if ok[v] else sc[0]))

    out = {
        "eyes": {"center": [round(float(eye_x), 5), round(y_at(eye_z), 5), round(float(eye_z), 5)], "ring_radius": round(float(eye_r), 5),
                 "radius": round(float(eye_scale * eye_r), 5), "score": round(float(score), 4)},
        "nose": {"center": [0.0, round(y_at(nose_z), 5), round(float(nose_z), 5)], "radius": round(float(nose_r), 5)},
        "mouth": {"center": [0.0, round(y_at(mouth_z), 5), round(float(mouth_z), 5)], "half_width": round(float(m_half), 5)},
        "debug": {"mid_u": round(mid, 2), "ppm": round(ppm, 3)},
    }
    return out


_measure = measure  # run() has a `measure=` argument that shadows the function


def specs_from_measure(m):
    """Default stylised spec list (one side, x > 0) from measure() output."""
    e, n, mo = m["eyes"], m["nose"], m["mouth"]
    ex, ey, ez = e["center"]
    R = e["radius"]
    return [
        {"type": "eye_socket_rim", "center": e["center"], "radius": R},
        {"type": "brow", "from": [0.25 * ex, ey, ez + 1.9 * R], "to": [1.75 * ex, ey, ez + 1.5 * R]},
        {"type": "nose_ball", "center": n["center"], "radius": n["radius"]},
        {"type": "nostrils", "center": n["center"], "radius": n["radius"]},
        {"type": "mouth_line", "from": [-mo["half_width"], mo["center"][1], mo["center"][2]],
         "to": [mo["half_width"], mo["center"][1], mo["center"][2]]},
    ]


# ---------------------------------------------------------------- strokes
def _unit(v):
    v = np.asarray(v, dtype=np.float64)
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else v


def _frame(n):
    """Tangent frame (t1 = screen-right-ish, t2 = screen-up-ish) for surface normal n."""
    n = _unit(n)
    up = UP if abs(float(n @ UP)) < 0.9 else np.array([1.0, 0.0, 0.0])
    t1 = _unit(np.cross(up, n))
    t2 = _unit(np.cross(n, t1))
    return t1, t2


def _ring(c, t1, t2, rad, n=14, closed=True, a0=0.0):
    pts = [c + rad * (math.cos(a0 + 2 * math.pi * i / n) * t1 + math.sin(a0 + 2 * math.pi * i / n) * t2) for i in range(n)]
    if closed:
        pts.append(pts[0])
    return [list(map(float, p)) for p in pts]


def _L(p):
    return [float(x) for x in p]


class _Surf:
    """Nearest-surface lookup over the target objects (world space) for default normals."""

    def __init__(self, objs):
        dg = bpy.context.evaluated_depsgraph_get()
        verts, polys, base = [], [], 0
        for ob in objs:
            ev = ob.evaluated_get(dg)
            me = ev.to_mesh()
            try:
                me.calc_loop_triangles()
                mw = ob.matrix_world
                verts += [tuple(mw @ v.co) for v in me.vertices]
                polys += [tuple(base + i for i in t.vertices) for t in me.loop_triangles]
            finally:
                ev.to_mesh_clear()
            base = len(verts)
        self.bvh = BVHTree.FromPolygons(verts, polys, epsilon=0.0)

    def nearest(self, p):
        loc, nrm, _i, _d = self.bvh.find_nearest(Vector(p))
        return np.array(loc), np.array(nrm)


def _sp(spec, key, default):
    v = spec.get(key)
    return default if v is None else float(v)


def strokes_for(spec, surf):
    """[(phase, stroke dict, mask_group or None)] for one spec dict."""
    t = spec.get("type")
    if t not in TYPES:
        raise ValueError(f"unknown feature type {t!r} (use {TYPES})")
    out = []
    mask = "ff_eye_mask" if spec.get("mask") else None
    if t in ("eye_socket_rim", "nose_ball", "nostrils", "ear_cup"):
        c = np.asarray(spec["center"], dtype=np.float64)
        R = float(spec["radius"])
        sc, sn = surf.nearest(c)
        n = _unit(spec["normal"]) if spec.get("normal") is not None else sn
        t1, t2 = _frame(n)
        c = sc if spec.get("snap", True) else c
    if t == "eye_socket_rim":
        depth = _sp(spec, "socket_depth", 0.3 * R)
        rim_h = _sp(spec, "rim_height", 0.25 * R)
        rr = _sp(spec, "rim_radius", 1.8 * R)
        br = 1.25 * R  # socket brush
        # socket: a bowl = draw(-) ring of dabs (r = 0.5R) with a wide soft brush, centred on the eye; a mask protects a merged eyeball
        out.append((ORDER["socket"], {"brush": "draw", "points": _ring(c, t1, t2, 0.5 * R, 10), "radius": br,
                                      "strength": -depth / (K_DRAW * br * 1.6), "falloff": "smooth"}, mask))
        # rim: draw(+) ring on the lip radius, narrow brush (<= 0.5 x gap to the next ring), then smooth it
        rb = _sp(spec, "rim_brush", 0.38 * R)
        out.append((ORDER["rim"], {"brush": "draw", "points": _ring(c, t1, t2, rr, 20), "radius": rb,
                                   "strength": rim_h / (K_DRAW * rb), "falloff": "smooth"}, None))
        out.append((ORDER["smooth"], {"brush": "smooth", "points": _ring(c, t1, t2, rr, 20), "radius": 0.7 * R,
                                      "strength": 0.3, "falloff": "smooth"}, None))
    elif t == "brow":
        a, b = np.asarray(spec["from"], dtype=np.float64), np.asarray(spec["to"], dtype=np.float64)
        r = _sp(spec, "radius", 0.6 * float(np.linalg.norm(b - a)) / 3.0)
        h = _sp(spec, "height", 0.45 * r)
        cr = _sp(spec, "crease", 0.3 * r)
        mid_p = 0.5 * (a + b)
        _, sn = surf.nearest(mid_p)
        _, t2 = _frame(sn)
        pts = [_L(a + (b - a) * s) for s in np.linspace(0.0, 1.0, 7)]
        low = [_L(np.asarray(p) - t2 * 0.75 * r) for p in pts]
        out.append((ORDER["brow"], {"brush": "draw", "points": pts, "radius": r, "strength": h / (K_DRAW * r), "falloff": "smooth"}, None))
        out.append((ORDER["brow"], {"brush": "crease", "points": low, "radius": 0.6 * r, "strength": cr / (K_DRAW * 0.6 * r),
                                    "pinch": 0.6, "falloff": "smooth"}, None))
    elif t == "nose_ball":
        h = _sp(spec, "height", 0.45 * R)
        br = 0.9 * R
        out.append((ORDER["nose"], {"brush": "draw", "points": _ring(c, t1, t2, 0.25 * R, 8), "radius": br,
                                    "strength": h / (K_DRAW * br * 1.6), "falloff": "smooth"}, None))
        out.append((ORDER["smooth"], {"brush": "smooth", "points": [_L(c)], "radius": 1.3 * R, "strength": 0.2}, None))
    elif t == "nostrils":
        sp = _sp(spec, "spread", 0.45 * R)
        dr = _sp(spec, "drop", 0.4 * R)
        dp = _sp(spec, "depth", 0.15 * R)
        for sgn in ((1.0,) if spec.get("one_side", True) else (1.0, -1.0)):
            p = c + sgn * sp * t1 - dr * t2
            out.append((ORDER["nostril"], {"brush": "crease", "points": [_L(p)] + [_L(p + 0.1 * R * t2)], "radius": 0.28 * R,
                                           "strength": dp / (K_DRAW * 0.28 * R), "pinch": 0.4, "falloff": "smooth", "spacing": 0.2}, None))
    elif t == "mouth_line":
        a, b = np.asarray(spec["from"], dtype=np.float64), np.asarray(spec["to"], dtype=np.float64)
        if a[0] < b[0]:
            a, b = b, a  # a at the +x end
        half = abs(float(a[0] - b[0])) / 2.0 if spec.get("symmetric", True) else None
        lift = _sp(spec, "corner_lift", 0.0)
        L = float(np.linalg.norm(a - b))
        r = _sp(spec, "radius", max(0.16 * L, 0.004))
        dp = _sp(spec, "depth", 0.5 * r)
        m = 0.5 * (a + b)
        pts = []
        for s in np.linspace(0.0, 1.0, 9):  # centre -> +x corner (x >= centre: the mirror does the other half)
            p = m + (a - m) * s
            p = p + lift * s * s * UP
            pts.append(_L(p))
        out.append((ORDER["mouth"], {"brush": "crease", "points": pts, "radius": r, "strength": dp / (K_DRAW * r),
                                     "pinch": 0.5, "falloff": "smooth"}, None))
        out.append((ORDER["mouth"], {"brush": "pinch", "points": pts, "radius": 0.8 * r, "strength": 0.25, "falloff": "smooth"}, None))
    elif t == "ear_cup":
        dp = _sp(spec, "depth", 0.25 * R)
        rim_h = _sp(spec, "rim_height", 0.12 * R)
        br = 0.8 * R
        out.append((ORDER["ear"], {"brush": "draw", "points": _ring(c, t1, t2, 0.3 * R, 8), "radius": br,
                                   "strength": -dp / (K_DRAW * br * 1.6), "falloff": "smooth"}, None))
        rb = 0.2 * R
        out.append((ORDER["ear"], {"brush": "draw", "points": _ring(c, t1, t2, 0.88 * R, 22), "radius": rb,
                                   "strength": rim_h / (K_DRAW * rb), "falloff": "smooth"}, None))
        out.append((ORDER["smooth"], {"brush": "smooth", "points": _ring(c, t1, t2, 0.88 * R, 22), "radius": 0.45 * R,
                                      "strength": 0.3}, None))
    for _ph, st, _mk in out:
        st["strength"] = float(max(-1.0, min(1.0, st["strength"])))  # a stroke deeper than 1.0 means the feature is too big for the brush
    return out


def make_mask(ob, group, spheres, margin=0.35):
    """Vertex group `group`: weight 0 inside each sphere (centre,radius world), ramping to 1 at radius*(1+margin). Protects merged eyeballs."""
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    P = np.asarray([tuple(ob.matrix_world @ Vector(p)) for p in co.reshape(-1, 3)])
    w = np.ones(n)
    for c, r in spheres:
        d = np.linalg.norm(P - np.asarray(c), axis=1)
        t = np.clip((d - r) / max(r * margin, 1e-9), 0, 1)
        w = np.minimum(w, t * t * (3 - 2 * t))
    if group in ob.vertex_groups:
        ob.vertex_groups.remove(ob.vertex_groups[group])
    vg = ob.vertex_groups.new(name=group)
    for i in range(n):
        vg.add([i], float(w[i]), "REPLACE")
    return int((w < 1).sum())


def build(objects, features, symmetry="X"):
    """Strokes grouped by mask: list of (mask_group, [strokes]) in application order."""
    objs = bx.objects(objects)
    surf = _Surf(objs)
    items = []
    for si, spec in enumerate(features):
        for ph, st, mk in strokes_for(spec, surf):
            items.append((ph, si, len(items), st, mk))
    items.sort(key=lambda x: (x[0], x[1], x[2]))
    groups = []
    for _ph, _si, _k, st, mk in items:
        if groups and groups[-1][0] == mk:
            groups[-1][1].append(st)
        else:
            groups.append((mk, [st]))
    return groups


def run(objects=None, features=None, symmetry="X", measure=None, auto=None, framing=None, extent=None, center=None,
        dry_run=False, save=None, seed=0, **_):
    """Measure feature centres (measure=[front.png, side.png] + framing) and/or sculpt the features onto `objects`."""
    out = {"ok": True}
    m = None
    pair = measure or auto
    if pair:
        if isinstance(center, str):
            center = [float(v) for v in center.split(",")]
        m = _measure(front=pair[0], side=pair[1], framing=framing, extent=extent, center=center)
        out["measured"] = m
    if auto and features is None:
        features = specs_from_measure(m)
    if features is None:
        return out
    if isinstance(features, str):
        with open(bpy.path.abspath(features), encoding="utf-8") as f:
            features = json.load(f)
    if isinstance(features, dict):
        features = features.get("features", [])
    sym = None if (symmetry is None or str(symmetry).lower() in ("", "none", "off")) else str(symmetry).upper()
    bx.object_mode()
    objs = bx.objects(objects)
    for spec in features:
        if spec.get("mask"):
            sph = []
            for ob in objs:
                R = float(spec["radius"])
                c = list(spec["center"])
                sph.append((c, 0.95 * R))
                if sym:
                    c2 = list(c)
                    c2["XYZ".index(sym)] *= -1
                    sph.append((c2, 0.95 * R))
                make_mask(ob, "ff_eye_mask", sph)
    groups = build(objects, features, sym)
    out["strokes"] = sum(len(g[1]) for g in groups)
    if dry_run:
        out["plan"] = [{"mask": g[0], "strokes": g[1]} for g in groups]
        return out
    reports = []
    for mk, sts in groups:
        reports.append(sb.run(objects=objects, strokes=sts, symmetry=sym, mask_group=mk))
    out["reports"] = [r["objects"] for r in reports]
    return out


if __name__ == "__main__":
    p = bx.add_common(bx.parser(__doc__))
    p.add_argument("--features", default=None, help="JSON file: list of feature spec dicts")
    p.add_argument("--measure", nargs=2, default=None, metavar=("FRONT", "SIDE"), help="front + side ORTHO shaded refs: print feature centres")
    p.add_argument("--auto", nargs=2, default=None, metavar=("FRONT", "SIDE"), help="measure then apply the default stylised specs")
    p.add_argument("--framing", default=None, help="dims.json (extent_m + bbox_center)")
    p.add_argument("--extent", type=float, default=None)
    p.add_argument("--center", default=None)
    p.add_argument("--symmetry", default="X")
    p.add_argument("--dry-run", dest="dry_run", action="store_true")
    bx.cli(run, p)
