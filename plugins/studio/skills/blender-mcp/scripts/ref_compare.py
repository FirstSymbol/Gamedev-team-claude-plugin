"""Compare the model with concept/reference views: silhouette IoU + shading structure + optional depth (overlay PNGs, JSON).

Run it on EVERY fix round against reference views, read the overlays, fix the largest red/blue region, repeat.
SILHOUETTE alone is NOT enough: a visual hull (intersected extruded front/side/top silhouettes) scores IoU ~0.98 while
holes, sockets, ridges and inner forms are missing. Give `--shaded` too: the verdict then flags "silhouette matches, form does not".
Reference mask: each PNG is thresholded against its background (border-pixel median; transparent PNGs use alpha),
so black-on-white silhouettes, shaded renders on flat grey and cut-out PNGs all work (for shaded refs prefer transparent or
a background that no surface shade can equal). Model mask: orthographic ray-cast (BVH over evaluated world-space meshes,
no rendering, deterministic) along the view axis.
Modes: shape (default; scale unknown): both masks tight-cropped to their bbox and resampled to one size -> shape
IoU + aspect error. scale (dims= real x,y,z metres, or scale_m_per_px=): true scale anchored at the base centre
(front/side/back: bottom-centre; top/bottom: centre) -> IoU + size error per axis.
Axes: camera side per view, "front=-Y,side=+X,top=+Z" (defaults also back +Y, left -X, right +X, bottom -Z). Image up is
world Z (Y for top/bottom), image right = forward x up; so front: right=+X, side(+X): right=+Y, top: right=+X, up=+Y.
ARBITRARY VIEW (3/4 reference): a 3-number value is the LOOK direction (camera -> model, up=+Z), e.g.
--axes "threequarter=-0.75,1.0,-0.7" = camera front-right-above looking toward -X,+Y,-Z. Such a view is always shape mode
(orthographic tight-crop of both; no scale/IoU-by-metres assumption, perspective of the ref is ignored).
Output per view: iou, missing_pct (ref not in model), extra_pct (model not in ref; both % of ref area), centroid_offset
(fraction of ref bbox; +dx model is right, +dy higher), worst_regions (bbox in ref-bbox coords, x right, y up, 0..1),
<view>_overlay.png (grey both, red missing in model, blue extra), compare_sheet.png (<=1600 px), compare.json.
SHADING (--shaded front=a.png ...; same pixel framing as the view's silhouette image, else it is stretched to it):
the model is ray-cast on a second canvas (--shade-res, default 256) and lit by a fixed rig: ambient 0.12 + headlight 0.38
(n.view) + key 0.5 from camera upper-left (--light x,y,z = WORLD direction towards the key light instead) and 8-ray
ambient occlusion (strength 0.9, radius 0.25 x model diagonal) so recesses go dark like in a real render. Absolute shade differs
between renderers, so only STRUCTURE inside the ref mask is compared: Pearson correlation of locally-normalised intensity and of
Sobel gradient magnitude (eroded mask, numpy only) -> shade_score 0..1. Concavities = pixels clearly darker than their
surroundings (ratio test): concavity_missing_pct (dark in ref, not in model: holes/sockets absent) and concavity_extra_pct
(dark in model only), both % of ref area, shade_regions (top 3, same format as worst_regions, kind concavity_missing/extra),
<view>_shade_overlay.png (orange = ref edges, blue = model edges, dark = both, red outline = missing concavity, magenta = extra).
DEPTH (--depth front=h.png; same framing as the silhouette; 0..1 = near..far, --depth-invert flips; --depth-range near,far metres):
depth_mae = mean abs depth error after removing the median offset; metres when --depth-range is given AND scale mode, else
relative (fraction of the depth range, both maps normalised to their 2..98 percentile). <view>_depth_overlay.png = white->red heat.
Top level adds mean_shade_score, verdict (one line), shade_flags (views with iou >= 0.95 but shade_score < --shade-threshold, default 0.6).
Usage:
  blender -b f.blend -P ref_compare.py -- --objects Candidate --views front=a.png side=b.png top=c.png --out out/cmp [--dims x,y,z | --scale 0.001]
      [--shaded front=fs.png ...] [--depth front=fd.png --depth-range 0.2,1.4] [--light -1,-1,2] [--axes "tq=-0.75,1,-0.7"]
  MCP: import ref_compare; print(ref_compare.run(objects=["Candidate"], views={"front": "a.png"}, shaded={"front": "fs.png"}, out_dir="out/cmp"))
"""
import json
import math
import os
import re
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

DEFAULT_AXES = "front=-Y,back=+Y,side=+X,right=+X,left=-X,top=+Z,bottom=-Z"
GRID = 64  # cells per side for region blobs
SHEET_MAX = 1600
_ITEM = re.compile(r"([A-Za-z_]\w*)\s*=\s*(.*?)(?=\s*[,;]\s*[A-Za-z_]\w*\s*=|\s*$)", re.S)


# ---------------------------------------------------------------- views / frames
def _parse_side(k, v):
    if isinstance(v, (list, tuple, np.ndarray)) and len(v) == 3 and not isinstance(v, str):
        vec = np.array([float(x) for x in v])
    else:
        s = str(v).strip().upper()
        if re.fullmatch(r"[+-]?[XYZ]", s):
            return (-1 if s.startswith("-") else 1, "XYZ".index(s.lstrip("+-")))
        try:
            vec = np.array([float(x) for x in s.replace(";", ",").replace(" ", "").split(",")])
        except ValueError:
            vec = np.zeros(0)
        if vec.size != 3:
            raise ValueError(f"bad axis {s!r} for view {k!r} (use +X -X +Y -Y +Z -Z or a look direction x,y,z)")
    n = float(np.linalg.norm(vec))
    if n < 1e-9:
        raise ValueError(f"view {k!r}: zero direction vector")
    f = vec / n
    a = int(np.argmax(np.abs(f)))
    if abs(f[a]) > 0.9999:  # axis-aligned look direction == camera on the opposite side
        return (-1 if f[a] > 0 else 1, a)
    return f


def parse_axes(spec):
    out = {}
    for src in (DEFAULT_AXES, spec):
        if not src:
            continue
        items = src.items() if isinstance(src, dict) else [(m.group(1), m.group(2)) for m in _ITEM.finditer(src)]
        for k, v in items:
            out[k.strip()] = _parse_side(k, v)
    return out


def frame(side):
    """(right, up, forward) unit vectors for a camera on `side` (sign, axis index) or looking along a 3-vector."""
    if isinstance(side, np.ndarray):
        f = side / np.linalg.norm(side)
        up = np.array([0.0, 0.0, 1.0]) if abs(f[2]) < 0.999 else np.array([0.0, 1.0, 0.0])
        r = np.cross(f, up)
        r /= np.linalg.norm(r)
        return r, np.cross(r, f), f
    sign, ax = side
    s = np.zeros(3)
    s[ax] = sign
    f = -s
    up = np.array([0.0, 1.0, 0.0]) if ax == 2 else np.array([0.0, 0.0, 1.0])
    return np.cross(f, up), up, f


def _side(side):
    if isinstance(side, str):
        return _parse_side("view", side)
    if isinstance(side, (list, np.ndarray)):
        return _parse_side("view", side)
    return side


# ---------------------------------------------------------------- small image ops (numpy only)
def _bsum(a, r):
    """Sum over the (2r+1)^2 window (zero padded)."""
    a = np.asarray(a, np.float64)
    H, W = a.shape
    c = np.pad(a, ((r + 1, r), (r + 1, r))).cumsum(0).cumsum(1)
    k = 2 * r + 1
    return c[k:k + H, k:k + W] - c[:H, k:k + W] - c[k:k + H, :W] + c[:H, :W]


def _mmean(a, m, r):
    mf = m.astype(np.float64)
    return _bsum(a * mf, r) / np.maximum(_bsum(mf, r), 1e-9)


def _dil(m, r):
    return _bsum(m, r) > 0.5


def _ero(m, r):
    p = np.pad(m, r + 1)
    return (_bsum(~p, r) < 0.5)[r + 1:-(r + 1), r + 1:-(r + 1)]


def _grad(a):
    p = np.pad(a, 1, mode="edge")
    gx = (p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[1:-1, :-2] + p[2:, :-2])
    gy = (p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:])
    return np.hypot(gx, gy)


def _ncc(a, b, m):
    x, y = a[m], b[m]
    if x.size < 16:
        return 0.0
    x, y = x - x.mean(), y - y.mean()
    dx, dy = float((x * x).sum()), float((y * y).sum())
    if dx < 1e-12 or dy < 1e-12:
        return 0.0
    return float((x * y).sum() / math.sqrt(dx * dy))


# ---------------------------------------------------------------- model
class Model:
    def __init__(self, objs):
        dg = bpy.context.evaluated_depsgraph_get()
        vs, ts, off = [], [], 0
        for ob in objs:
            eo = ob.evaluated_get(dg)
            me = eo.to_mesh()
            try:
                n = len(me.vertices)
                co = np.empty(n * 3)
                me.vertices.foreach_get("co", co)
                co = co.reshape(n, 3)
                m = np.array(eo.matrix_world)
                co = co @ m[:3, :3].T + m[:3, 3]
                me.calc_loop_triangles()
                k = len(me.loop_triangles)
                tr = np.empty(k * 3, dtype=np.int64)
                me.loop_triangles.foreach_get("vertices", tr)
            finally:
                eo.to_mesh_clear()
            vs.append(co)
            ts.append(tr.reshape(k, 3) + off)
            off += n
        if not vs:
            raise ValueError("no mesh objects to compare")
        self.V = np.concatenate(vs)
        self.T = np.concatenate(ts)
        self.diag = float(np.linalg.norm(self.V.max(0) - self.V.min(0)))
        self.bvh = BVHTree.FromPolygons([tuple(v) for v in self.V], [tuple(t) for t in self.T], epsilon=1e-6)
        a, b, c = (self.V[self.T[:, i]] for i in range(3))
        fn = np.cross(b - a, c - a)  # area weighted
        vn = np.zeros_like(self.V)
        for i in range(3):
            np.add.at(vn, self.T[:, i], fn)
        self.VN = vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)

    def extent(self, fr):
        R, U, _ = fr
        r, u = self.V @ R, self.V @ U
        return float(r.min()), float(r.max()), float(u.min()), float(u.max())

    def _grid(self, fr, rc, uc):
        R, U, F = fr
        rmin, rmax, umin, umax = self.extent(fr)
        inb = (rc >= rmin - 1e-9)[None, :] & ((uc >= umin - 1e-9) & (uc <= umax + 1e-9))[:, None] & (rc <= rmax + 1e-9)[None, :]
        jj, ii = np.nonzero(inb)
        base = -F * (self.diag * 2 + 1)
        return jj, ii, (rc[ii][:, None] * R + uc[jj][:, None] * U + base).tolist()

    def cast(self, fr, rc, uc):
        """Ortho ray-cast on the grid of right coords rc (W) x up coords uc (H) -> bool mask (H, W), row 0 = bottom."""
        mask = np.zeros((len(uc), len(rc)), dtype=bool)
        jj, ii, pts = self._grid(fr, rc, uc)
        d = tuple(fr[2].tolist())
        rc_ = self.bvh.ray_cast
        hit = np.fromiter((rc_(p, d)[0] is not None for p in pts), dtype=bool, count=len(pts))
        mask[jj, ii] = hit
        return mask

    def _normals(self, loc, idx, F):
        t = self.T[idx]
        a, b, c = self.V[t[:, 0]], self.V[t[:, 1]], self.V[t[:, 2]]
        fn = np.cross(b - a, c - a)
        fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
        fn *= np.where(fn @ F > 0, -1.0, 1.0)[:, None]  # face the camera
        v0, v1, v2 = b - a, c - a, loc - a
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
        den = d00 * d11 - d01 * d01
        den = np.where(np.abs(den) < 1e-20, 1e-20, den)
        w1, w2 = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
        w0 = 1 - w1 - w2
        ns = w0[:, None] * self.VN[t[:, 0]] + w1[:, None] * self.VN[t[:, 1]] + w2[:, None] * self.VN[t[:, 2]]
        ns /= np.maximum(np.linalg.norm(ns, axis=1, keepdims=True), 1e-12)
        ns *= np.where((ns * fn).sum(1) < 0, -1.0, 1.0)[:, None]
        return np.where(((ns * fn).sum(1) > 0.82)[:, None], ns, fn)  # smooth where the surface is smooth, flat at hard edges

    def _ao(self, loc, n, n_rays, dist):
        ref = np.where((np.abs(n[:, 2]) < 0.9)[:, None], np.array([0.0, 0.0, 1.0]), np.array([1.0, 0.0, 0.0]))
        t = np.cross(n, ref)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        bt = np.cross(n, t)
        phase = ((np.arange(len(loc)) * 0.618034) % 1.0) * 2 * math.pi
        org = (loc + n * 1e-4 * self.diag).tolist()
        occ = np.zeros(len(loc))
        rc_ = self.bvh.ray_cast
        for k in range(n_rays):
            u = (k + 0.5) / n_rays
            phi = phase + k * 2.399963
            r, z = math.sqrt(u), math.sqrt(1 - u)
            dirs = (r * np.cos(phi))[:, None] * t + (r * np.sin(phi))[:, None] * bt + z * n
            occ += np.fromiter((rc_(o, q, dist)[0] is not None for o, q in zip(org, dirs.tolist())), dtype=bool, count=len(org))
        return occ / n_rays

    def render(self, fr, rc, uc, light=None, ao=8, ao_dist=0.25):
        """Ray-cast + shading: dict(mask HxW, depth HxW (nan outside; distance along view), shade HxW 0..1)."""
        R, U, F = fr
        H, W = len(uc), len(rc)
        mask = np.zeros((H, W), bool)
        depth = np.full((H, W), np.nan)
        shade = np.zeros((H, W))
        jj, ii, pts = self._grid(fr, rc, uc)
        d = tuple(F.tolist())
        rcast = self.bvh.ray_cast
        out = [rcast(p, d) for p in pts]
        sel = np.array([k for k, o in enumerate(out) if o[0] is not None], dtype=np.int64)
        if sel.size == 0:
            return {"mask": mask, "depth": depth, "shade": shade}
        loc = np.array([tuple(out[k][0]) for k in sel])
        idx = np.array([out[k][2] for k in sel])
        dist = np.array([out[k][3] for k in sel])
        n = self._normals(loc, idx, F)
        v = -F
        if light is None:
            key = -0.6 * R + 0.7 * U + 0.6 * v
        else:
            key = np.array(light, float)
        key = key / np.linalg.norm(key)
        inten = 0.12 + 0.38 * np.clip(n @ v, 0, None) + 0.5 * np.clip(n @ key, 0, None)
        mask[jj[sel], ii[sel]] = True
        depth[jj[sel], ii[sel]] = dist
        shade[jj[sel], ii[sel]] = np.clip(inten, 0, 1)
        if ao:
            occ = np.zeros((H, W))
            occ[jj[sel], ii[sel]] = self._ao(loc, n, int(ao), ao_dist * self.diag)
            shade = shade * (1 - 0.9 * _mmean(occ, mask, 1))
        return {"mask": mask, "depth": depth, "shade": shade}


def _tight_grid(mod, fr, res):
    rmin, rmax, umin, umax = mod.extent(fr)
    w, h = rmax - rmin, umax - umin
    W, H = (res, max(1, round(res * h / w))) if w >= h else (max(1, round(res * w / h)), res)
    rc = rmin + (np.arange(W) + 0.5) / W * w
    uc = umin + (np.arange(H) + 0.5) / H * h
    return rc, uc, {"m_per_px": w / W, "size_m": [w, h]}


def silhouette(objs, side, res=512):
    """Tight-cropped silhouette of objs seen from `side` ("-Y" or a look-direction vector): (mask HxW bool bottom-up, info). Also used to make test refs."""
    mod = Model(objs)
    fr = frame(_side(side))
    rc, uc, info = _tight_grid(mod, fr, res)
    return mod.cast(fr, rc, uc), info


def shaded_render(objs, side, res=256, light=None, ao=8):
    """Tight-cropped shaded render with the same rig as the comparison: (mask, shade 0..1, depth m (nan outside), info). For test refs."""
    mod = Model(objs)
    fr = frame(_side(side))
    rc, uc, info = _tight_grid(mod, fr, res)
    r = mod.render(fr, rc, uc, light=light, ao=ao)
    return r["mask"], r["shade"], r["depth"], info


# ---------------------------------------------------------------- image io
def load_rgba(path):
    img = bpy.data.images.load(bpy.path.abspath(path), check_existing=False)
    try:
        try:
            img.colorspace_settings.name = "Non-Color"
        except TypeError:
            pass
        w, h = img.size
        if w == 0 or h == 0:
            raise ValueError(f"cannot read image {path}")
        px = np.empty(w * h * img.channels, dtype=np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(h, w, img.channels)
        if img.channels < 4:
            px = np.concatenate([px[..., :3], np.ones((h, w, 1), np.float32)], axis=2) if img.channels >= 3 else \
                np.repeat(px[..., :1], 4, axis=2)
        return px  # row 0 = bottom
    finally:
        bpy.data.images.remove(img)


def save_rgba(path, arr):
    h, w = arr.shape[:2]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    img = bpy.data.images.new("_refcmp_tmp", w, h, alpha=True)
    try:
        img.colorspace_settings.name = "Non-Color"
        img.pixels.foreach_set(np.ascontiguousarray(arr, dtype=np.float32).ravel())
        img.filepath_raw = os.path.abspath(path)
        img.file_format = "PNG"
        img.save()
    finally:
        bpy.data.images.remove(img)


def ref_mask(px, thr=0.1):
    """Foreground mask of a reference image + how it was found."""
    a = px[..., 3]
    if (a < 0.98).mean() > 0.01:
        return a > 0.5, "alpha"
    rgb = px[..., :3]
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    bg = np.median(border, axis=0)
    t = max(thr, 3.0 * float(border.std(axis=0).max()))
    return np.abs(rgb - bg).max(axis=2) > t, "border-bg"


def _fit(px, shape):
    """Nearest-neighbour resize of an (h, w, c) image to shape (h, w) when framing differs."""
    if px.shape[:2] == tuple(shape):
        return px
    ys = np.minimum((np.arange(shape[0]) * px.shape[0] / shape[0]).astype(int), px.shape[0] - 1)
    xs = np.minimum((np.arange(shape[1]) * px.shape[1] / shape[1]).astype(int), px.shape[1] - 1)
    return px[np.ix_(ys, xs)]


# ---------------------------------------------------------------- resampling / analysis
def box(mask, x0, x1, y0, y1, w, h, thresh=0.5):
    """Box-filter the region [x0,x1]x[y0,y1] (pixel coords, outside = empty) of `mask` into w x h; bool if thresh else mean."""
    H, W = mask.shape
    integ = np.zeros((H + 1, W + 1))
    integ[1:, 1:] = mask.astype(np.float64).cumsum(0).cumsum(1)
    xe, ye = np.linspace(x0, x1, w + 1), np.linspace(y0, y1, h + 1)
    xa, xb = np.floor(xe[:-1] + 1e-9).astype(int), np.ceil(xe[1:] - 1e-9).astype(int)
    ya, yb = np.floor(ye[:-1] + 1e-9).astype(int), np.ceil(ye[1:] - 1e-9).astype(int)
    xb, yb = np.maximum(xb, xa + 1), np.maximum(yb, ya + 1)
    area = (yb - ya)[:, None] * (xb - xa)[None, :]
    xac, xbc, yac, ybc = (np.clip(v, 0, n) for v, n in ((xa, W), (xb, W), (ya, H), (yb, H)))
    s = integ[np.ix_(ybc, xbc)] - integ[np.ix_(yac, xbc)] - integ[np.ix_(ybc, xac)] + integ[np.ix_(yac, xac)]
    m = s / area
    return m > thresh if thresh is not None else m


def _where(cx, cy):
    v = "upper" if cy > 2 / 3 else "lower" if cy < 1 / 3 else ""
    h = "right" if cx > 2 / 3 else "left" if cx < 1 / 3 else ""
    return "-".join(p for p in (v, h) if p) or "centre"


def regions(missing, extra, ref_area, to_norm, top=3, kinds=("missing", "extra")):
    """Largest missing/extra blobs (4-connected on a GRID x GRID cell map) as bboxes in normalized ref coords."""
    H, W = missing.shape
    found = []
    for kind, m in zip(kinds, (missing, extra)):
        frac = box(m, 0, W, 0, H, GRID, GRID, thresh=None)
        cell_px = (W / GRID) * (H / GRID)
        on = frac > 0.25
        seen = np.zeros_like(on)
        for j0, i0 in zip(*np.nonzero(on)):
            if seen[j0, i0]:
                continue
            stack, cells = [(j0, i0)], []
            seen[j0, i0] = True
            while stack:
                j, i = stack.pop()
                cells.append((j, i))
                for dj, di in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    a, b = j + dj, i + di
                    if 0 <= a < GRID and 0 <= b < GRID and on[a, b] and not seen[a, b]:
                        seen[a, b] = True
                        stack.append((a, b))
            cj, ci = np.array([c[0] for c in cells]), np.array([c[1] for c in cells])
            area = float(frac[cj, ci].sum() * cell_px)
            found.append((area, kind, ci.min() * W / GRID, (ci.max() + 1) * W / GRID, cj.min() * H / GRID, (cj.max() + 1) * H / GRID))
    found.sort(key=lambda f: -f[0])
    out = []
    for area, kind, x0, x1, y0, y1 in found[:top]:
        pct = 100.0 * area / max(ref_area, 1)
        if pct < 0.2:
            continue
        nx0, ny0 = to_norm(x0, y0)
        nx1, ny1 = to_norm(x1, y1)
        where = _where((nx0 + nx1) / 2, (ny0 + ny1) / 2)
        out.append({"kind": kind, "where": where, "bbox": [round(float(v), 2) for v in (nx0, nx1, ny0, ny1)],
                    "area_pct": round(pct, 1),
                    "text": f"{kind}: {where} x {nx0:.2f}-{nx1:.2f} y {ny0:.2f}-{ny1:.2f}"})
    return out


def overlay(ref, mod):
    img = np.ones(ref.shape + (4,), dtype=np.float32)
    img[ref & mod] = (0.55, 0.55, 0.55, 1)
    img[ref & ~mod] = (0.9, 0.15, 0.15, 1)
    img[mod & ~ref] = (0.2, 0.35, 0.95, 1)
    return img


def sheet(rows, path):
    """Contact sheet. `rows` = list of rows, each a list of RGBA images (a flat list of images = one row)."""
    if rows and not isinstance(rows[0], (list, tuple)):
        rows = [rows]
    strips = []
    for imgs in rows:
        if not imgs:
            continue
        hh = max(i.shape[0] for i in imgs)
        cols = []
        for im in imgs:
            ys = np.minimum((np.arange(hh) * im.shape[0] / hh).astype(int), im.shape[0] - 1)
            cols.append(im[ys])
            cols.append(np.full((hh, 4, 4), 0.3, dtype=np.float32))
        strips.append(np.concatenate(cols[:-1], axis=1))
    ww = max(s.shape[1] for s in strips)
    parts = []
    for s in strips:
        parts.append(np.concatenate([s, np.ones((s.shape[0], ww - s.shape[1], 4), np.float32)], axis=1) if s.shape[1] < ww else s)
        parts.append(np.full((4, ww, 4), 0.3, dtype=np.float32))
    out = np.concatenate(parts[:-1], axis=0)
    if out.shape[1] > SHEET_MAX:
        f = SHEET_MAX / out.shape[1]
        ys = np.minimum((np.arange(max(1, int(out.shape[0] * f))) / f).astype(int), out.shape[0] - 1)
        xs = np.minimum((np.arange(SHEET_MAX) / f).astype(int), out.shape[1] - 1)
        out = out[np.ix_(ys, xs)]
    save_rgba(path, out)


# ---------------------------------------------------------------- compare
def _floats(d, n, what):
    if d is None:
        return None
    if isinstance(d, str):
        d = [float(v) for v in d.replace(" ", "").split(",")]
    if len(d) != n:
        raise ValueError(f"{what} must be {n} numbers")
    return [float(v) for v in d]


def _dims(d):
    return _floats(d, 3, "dims (x,y,z metres)")


def _canvas(name, fr, ref, mod, mode, res, p_given, dims, axis_view):
    """Comparison canvas for one view: (cv, meta). cv: A (ref mask), W, H, rs (resample ref array), rcs/ucs (model ray grid), to_norm, cs, cm."""
    R, U, _ = fr
    ys, xs = np.nonzero(ref)
    if len(xs) == 0:
        raise ValueError(f"view {name}: reference mask is empty (threshold/background?)")
    xmin, xmax, ymin, ymax = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    rw, rh = xmax - xmin + 1, ymax - ymin + 1
    rmin, rmax, umin, umax = mod.extent(fr)
    mw, mh = rmax - rmin, umax - umin
    if mw <= 0 or mh <= 0:
        raise ValueError(f"view {name}: model has no extent")
    meta = {"mode": mode, "ref_bbox_px": [rw, rh]}
    if not axis_view and mode != "shape":
        mode = meta["mode"] = "shape"
        meta["note"] = "arbitrary view direction: shape mode only (no metric scale)"
    elif not axis_view:
        meta["note"] = "arbitrary view direction: orthographic tight-crop comparison"
    if mode == "shape":
        W, H = (res, max(1, round(res * rh / rw))) if rw >= rh else (max(1, round(res * rw / rh)), res)
        win = (xmin, xmax + 1, ymin, ymax + 1)
        rcs = rmin + (np.arange(W) + 0.5) / W * mw
        ucs = umin + (np.arange(H) + 0.5) / H * mh

        def to_norm(x, y):
            return x / W, y / H
        cs = (1.0 / W, 1.0 / H)  # canvas px -> bbox fraction
        am, ar = mw / mh, rw / rh
        meta["aspect_ref"], meta["aspect_model"] = round(ar, 4), round(am, 4)
        meta["aspect_error_pct"] = round(100 * (am / ar - 1), 2)
        cm = None
    else:
        axl = "XYZ"[int(np.argmax(np.abs(R)))], "XYZ"[int(np.argmax(np.abs(U)))]
        p = p_given
        if p is None:
            vi = int(np.argmax(np.abs(U)))
            p = dims[vi] / rh
        ax = (xmin + xmax + 1) / 2
        base = abs(U[2]) > 0.5
        ay = ymin if base else (ymin + ymax + 1) / 2
        ar_, au = (rmin + rmax) / 2, (umin if base else (umin + umax) / 2)
        xs_ = [xmin - ax, xmax + 1 - ax, (rmin - ar_) / p, (rmax - ar_) / p]
        ys_ = [ymin - ay, ymax + 1 - ay, (umin - au) / p, (umax - au) / p]
        X0, X1, Y0, Y1 = min(xs_), max(xs_), min(ys_), max(ys_)
        padx, pady = 0.05 * (X1 - X0), 0.05 * (Y1 - Y0)
        X0, X1, Y0, Y1 = X0 - padx, X1 + padx, Y0 - pady, Y1 + pady
        ex, ey = X1 - X0, Y1 - Y0
        q = max(ex, ey) / res
        W, H = max(1, math.ceil(ex / q)), max(1, math.ceil(ey / q))
        win = (ax + X0, ax + X1, ay + Y0, ay + Y1)
        rcs = ar_ + (X0 + (np.arange(W) + 0.5) * ex / W) * p
        ucs = au + (Y0 + (np.arange(H) + 0.5) * ey / H) * p

        def to_norm(x, y):
            return (ax + X0 + x * ex / W - xmin) / rw, (ay + Y0 + y * ey / H - ymin) / rh
        cs = (ex / W / rw, ey / H / rh)
        meta["m_per_px"] = round(p, 6)
        meta["size_error_pct"] = {axl[0].lower(): round(100 * (mw / (rw * p) - 1), 2),
                                  axl[1].lower(): round(100 * (mh / (rh * p) - 1), 2)}
        meta["size_ref_m"] = {axl[0].lower(): round(rw * p, 4), axl[1].lower(): round(rh * p, 4)}
        meta["size_model_m"] = {axl[0].lower(): round(mw, 4), axl[1].lower(): round(mh, 4)}
        cm = p

    def rs(arr, thresh=0.5):
        return box(arr, win[0], win[1], win[2], win[3], W, H, thresh)

    cv = {"W": W, "H": H, "rs": rs, "rcs": rcs, "ucs": ucs, "to_norm": to_norm, "cs": cs, "cm": cm,
          "rw": rw, "rh": rh, "A": rs(ref), "mode": mode}
    return cv, meta


def _compare_view(name, side, ref, how, mod, mode, res, p_given, dims):
    fr = frame(side)
    cv, res_d = _canvas(name, fr, ref, mod, mode, res, p_given, dims, isinstance(side, tuple))
    res_d["ref_mask"] = how
    A, cs, cm, rw, rh = cv["A"], cv["cs"], cv["cm"], cv["rw"], cv["rh"]
    B = mod.cast(fr, cv["rcs"], cv["ucs"])
    na, nb = int(A.sum()), int(B.sum())
    if nb == 0:
        raise ValueError(f"view {name}: model silhouette is empty in this view (wrong --axes?)")
    inter, union = int((A & B).sum()), int((A | B).sum())
    miss, extra = A & ~B, B & ~A
    ya_, xa_ = np.nonzero(A)
    yb_, xb_ = np.nonzero(B)
    dx = (xb_.mean() - xa_.mean()) * cs[0]
    dy = (yb_.mean() - ya_.mean()) * cs[1]
    res_d.update({
        "iou": round(inter / union, 4),
        "missing_pct": round(100 * int(miss.sum()) / max(na, 1), 2),
        "extra_pct": round(100 * int(extra.sum()) / max(na, 1), 2),
        "centroid_offset": {"dx": round(float(dx), 4), "dy": round(float(dy), 4)},
        "worst_regions": regions(miss, extra, na, cv["to_norm"]),
    })
    if cm:
        res_d["centroid_offset_m"] = {"dx": round(float(dx * rw * cm), 5), "dy": round(float(dy * rh * cm), 5)}
    return res_d, overlay(A, B)


def _resample_ref(cv, arr, ref):
    """Mask-normalised resample of a reference channel onto the canvas (background does not bleed in)."""
    num = cv["rs"](arr * ref, None)
    den = cv["rs"](ref.astype(np.float64), None)
    return np.where(den > 0.05, num / np.maximum(den, 1e-9), 0.0)


def _edges(L, own, size):
    f = np.where(own, L, L[own].mean() if own.any() else 0.0)
    g = _grad(_mmean(f, np.ones_like(own), 1))
    inner = _ero(own, max(2, round(0.015 * size)))
    ref_g = g[inner] if inner.any() else g[own]
    thr = 0.3 * (np.percentile(ref_g, 95) if ref_g.size else 1.0)
    return (g > max(thr, 1e-6)) & inner


def _shade_metrics(Lr, Lm, A, B):
    """Structure agreement inside the reference mask: (score, concavity_missing mask, concavity_extra mask)."""
    size = max(A.shape)
    M0 = A & B
    M = _ero(M0, max(2, round(0.015 * size)))
    if M.sum() < 64:
        M = M0
    full = np.ones_like(A)
    if M.sum() < 16:
        return 0.0, np.zeros_like(A), np.zeros_like(A)
    rb, Rn = max(1, round(0.006 * size)), max(6, round(0.06 * size))

    def prep(L):
        mu = float(L[M0].mean())
        fb = _mmean(np.where(M0, L, mu), full, rb)
        mean = _mmean(fb, M0, Rn)
        var = np.maximum(_mmean((fb - mean) ** 2, M0, Rn), 0.0)
        ln = (fb - mean) / (np.sqrt(var) +0.15 * float(fb[M0].std()) + 1e-6)
        return ln, _mmean(_grad(fb), full, 2)

    (nr, gr), (nm, gm) = prep(Lr), prep(Lm)
    score = float(np.clip(0.5 * (max(_ncc(nr, nm, M), 0.0) + max(_ncc(gr, gm, M), 0.0)), 0, 1))
    Rd, re, rd = max(8, round(0.1 * size)), max(2, round(0.015 * size)), max(2, round(0.02 * size))

    def dark(L, own):
        mean = _mmean(np.where(own, L, 0), own, Rd)
        return ((mean - L) / (mean + 0.05) > 0.35) & _ero(own, re)
    cr, cm_ = dark(Lr, A), dark(Lm, B)
    inner = _ero(M0, re)
    return score, cr & ~_dil(cm_, rd) & inner, cm_ & ~_dil(cr, rd) & inner


def _shade_overlay(Lr, Lm, A, B, cmiss, cextra):
    size = max(A.shape)
    img = np.ones(A.shape + (4,), np.float32)
    img[A | B] = (0.88, 0.88, 0.88, 1)
    er, em = _edges(Lr, A, size), _edges(Lm, B, size)
    img[er] = (0.95, 0.55, 0.05, 1)
    img[em] = (0.15, 0.4, 0.95, 1)
    img[er & em] = (0.1, 0.1, 0.1, 1)
    for m, col in ((cmiss, (0.9, 0.05, 0.05, 1)), (cextra, (0.8, 0.1, 0.8, 1))):
        img[m & ~_ero(m, 1)] = col  # outline = mask minus its erosion
    return img


def _shade_depth_view(name, side, ref, mod, mode, shade_res, p_given, dims, spx, dpx, light, depth_range, depth_invert):
    fr = frame(side)
    cv, meta = _canvas(name, fr, ref, mod, mode, shade_res, p_given, dims, isinstance(side, tuple))
    A = cv["A"]
    rend = mod.render(fr, cv["rcs"], cv["ucs"], light=light)
    B = rend["mask"]
    out, ovs = {}, {}
    na = max(int(A.sum()), 1)
    if spx is not None:
        Lr = _resample_ref(cv, spx[..., :3].mean(axis=2), ref)
        Lm = rend["shade"]
        score, cmiss, cextra = _shade_metrics(Lr, Lm, A, B)
        out.update({
            "shade_score": round(score, 4),
            "concavity_missing_pct": round(100 * int(cmiss.sum()) / na, 2),
            "concavity_extra_pct": round(100 * int(cextra.sum()) / na, 2),
            "shade_regions": regions(cmiss, cextra, na, cv["to_norm"], kinds=("concavity_missing", "concavity_extra")),
        })
        ovs["shade"] = _shade_overlay(Lr, Lm, A, B, cmiss, cextra)
    if dpx is not None:
        d = dpx[..., 0].astype(np.float64)
        d = 1.0 - d if depth_invert else d
        dr = _resample_ref(cv, d, ref)
        Dm = rend["depth"]
        M0 = A & B
        metres = depth_range is not None and cv["mode"] == "scale"
        if metres:
            rm = depth_range[0] + dr * (depth_range[1] - depth_range[0])
            md = Dm
            tmax = 0.1 * max(float(np.nanmax(Dm) - np.nanmin(Dm)), 1e-6)
        else:
            lo, hi = np.percentile(dr[A], [2, 98])
            rm = (dr - lo) / max(hi - lo, 1e-9)
            lo, hi = np.nanpercentile(Dm[B], [2, 98])
            md = (Dm - lo) / max(hi - lo, 1e-9)
            tmax = 0.25
        if M0.sum() < 16:
            out.update({"depth_mae": None, "depth_unit": "m" if metres else "relative"})
        else:
            diff = np.where(M0, rm - np.where(B, md, 0.0), 0.0)
            err = np.abs(diff - np.median(diff[M0]))
            out.update({"depth_mae": round(float(err[M0].mean()), 5), "depth_unit": "m" if metres else "relative"})
            if depth_range is not None and not metres:
                out["depth_note"] = "depth-range ignored: metres need scale mode (--dims/--scale); relative reported"
            t = np.clip(err / tmax, 0, 1) * M0
            heat = np.ones(A.shape + (4,), np.float32)
            heat[..., 1] = heat[..., 2] = (1 - t).astype(np.float32)
            heat[~(A | B)] = (1, 1, 1, 1)
            heat[(A ^ B)] = (0.2, 0.35, 0.95, 1)
            ovs["depth"] = heat
    return out, ovs


def _kv(x):
    if not x:
        return {}
    return dict(v.split("=", 1) for v in x) if isinstance(x, (list, tuple)) else dict(x)


def run(objects=None, views=None, out_dir=None, res=512, axes=None, mode=None, dims=None,
        scale_m_per_px=None, threshold=0.1, shaded=None, depth=None, depth_range=None, depth_invert=False,
        light=None, shade_res=256, shade_threshold=0.6, **_):
    views, shaded, depth = _kv(views), _kv(shaded), _kv(depth)
    names = list(dict.fromkeys(list(views) + list(shaded) + list(depth)))
    if not names:
        raise ValueError("views required, e.g. {'front': 'front.png', 'side': 'side.png'} (or shaded=/depth=)")
    if not out_dir:
        raise ValueError("out_dir required")
    dims = _dims(dims)
    depth_range = _floats(depth_range, 2, "depth_range (near,far metres)")
    light = _floats(light, 3, "light (x,y,z)")
    mode = mode or ("scale" if (dims or scale_m_per_px) else "shape")
    if mode not in ("shape", "scale"):
        raise ValueError("mode must be shape or scale")
    if mode == "scale" and not (dims or scale_m_per_px):
        raise ValueError("mode scale needs dims=[x,y,z] metres or scale_m_per_px")
    amap = parse_axes(axes)
    bx.object_mode()
    mod = Model(bx.objects(objects))
    out_dir = os.path.abspath(bpy.path.abspath(out_dir))
    os.makedirs(out_dir, exist_ok=True)
    p_given = float(scale_m_per_px) if scale_m_per_px else None
    result, ovs, ovs_shade, ovs_depth = {}, [], [], []
    for name in names:
        if name not in amap:
            raise ValueError(f"view {name!r} has no axis; pass axes='{name}=-Y'")
        base = views.get(name) or shaded.get(name) or depth.get(name)
        px = load_rgba(base)
        mask, how = ref_mask(px, threshold)
        r, ov = _compare_view(name, amap[name], mask, how, mod, mode, int(res), p_given, dims)
        p = os.path.join(out_dir, f"{name}_overlay.png")
        save_rgba(p, ov)
        r["overlay"] = p
        if name in shaded or name in depth:
            spx = dpx = None
            if name in shaded:
                spx = _fit(px if shaded[name] == base else load_rgba(shaded[name]), mask.shape)
            if name in depth:
                dpx = _fit(px if depth[name] == base else load_rgba(depth[name]), mask.shape)
            extra, o2 = _shade_depth_view(name, amap[name], mask, mod, mode, int(shade_res), p_given, dims, spx, dpx,
                                          light, depth_range, bool(depth_invert))
            r.update(extra)
            for key, lst in (("shade", ovs_shade), ("depth", ovs_depth)):
                if key in o2:
                    q = os.path.join(out_dir, f"{name}_{key}_overlay.png")
                    save_rgba(q, o2[key])
                    r[f"{key}_overlay"] = q
                    lst.append(o2[key])
        result[name] = r
        ovs.append(ov)
    sp = os.path.join(out_dir, "compare_sheet.png")
    sheet([ovs, ovs_shade, ovs_depth], sp)
    ious = [v["iou"] for v in result.values()]
    out = {"ok": True, "mode": mode, "views": result, "mean_iou": round(sum(ious) / len(ious), 4),
           "worst_view": min(result, key=lambda k: result[k]["iou"]), "sheet": sp,
           "json": os.path.join(out_dir, "compare.json")}
    scored = {k: v for k, v in result.items() if "shade_score" in v}
    if scored:
        out["mean_shade_score"] = round(sum(v["shade_score"] for v in scored.values()) / len(scored), 4)
        flags = [k for k, v in scored.items() if v["iou"] >= 0.95 and v["shade_score"] < shade_threshold]
        low = [k for k, v in scored.items() if k not in flags and v["shade_score"] < shade_threshold]
        out["shade_flags"] = flags
        if flags:
            out["verdict"] = "silhouette matches, form does not: " + "; ".join(
                f"{k} (iou {scored[k]['iou']}, shade {scored[k]['shade_score']}, concavity missing {scored[k]['concavity_missing_pct']}%)"
                for k in flags) + (f"; also low shade in {', '.join(low)}" if low else "")
        elif low:
            out["verdict"] = "form off in " + ", ".join(f"{k} (iou {scored[k]['iou']}, shade {scored[k]['shade_score']})" for k in low)
        else:
            out["verdict"] = f"ok: silhouette and shading agree (mean shade {out['mean_shade_score']})"
    else:
        out["verdict"] = "silhouette only (no --shaded): cannot detect missing holes, sockets, ridges or inner form"
    with open(out["json"], "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    return out


if __name__ == "__main__":
    p = bx.add_common(bx.parser(__doc__), save=False)
    p.add_argument("--views", nargs="+", default=None, help="name=path.png ... (silhouette references)")
    p.add_argument("--shaded", nargs="+", default=None, help="name=path.png ... grey shaded references (same framing as the view)")
    p.add_argument("--depth", nargs="+", default=None, help="name=path.png ... depth/height maps, 0..1 = near..far")
    p.add_argument("--depth-range", dest="depth_range", default=None, help="near,far metres for the depth maps (scale mode)")
    p.add_argument("--depth-invert", dest="depth_invert", action="store_true", help="depth maps are 1 = near")
    p.add_argument("--light", default=None, help="x,y,z world direction towards the key light (default: camera upper-left)")
    p.add_argument("--shade-res", dest="shade_res", type=int, default=256)
    p.add_argument("--shade-threshold", dest="shade_threshold", type=float, default=0.6)
    p.add_argument("--out", dest="out_dir", required=True)
    p.add_argument("--res", type=int, default=512)
    p.add_argument("--axes", default=None, help='camera side per view, e.g. "front=-Y,side=+X,top=+Z"; 3/4: "tq=-0.75,1,-0.7" (look direction)')
    p.add_argument("--mode", default=None, choices=["shape", "scale"])
    p.add_argument("--dims", default=None, help="real x,y,z metres (implies scale mode)")
    p.add_argument("--scale", dest="scale_m_per_px", type=float, default=None, help="metres per reference pixel")
    p.add_argument("--threshold", type=float, default=0.1)
    bx.cli(run, p)
