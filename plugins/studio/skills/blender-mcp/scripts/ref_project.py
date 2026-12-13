"""Projections between calibrated references and 3D: visual-hull blockout, ref lines -> 3D curves, model contours -> mm error vs the refs.

Why: IoU says "88 % overlap", not "the left shoulder is 6 mm too wide at z 300-340". One CLI call per job, decision-ready output, mm everywhere.
Builds on stage 1: ref_intake.py pack (calibrated, normalised views, shared px/mm), ref_measure (seams), cam_match.py (perspective camera JSON),
ref_compare.py conventions (view axes). Headless only: the CLI re-launches Blender itself (`BLENDER_EXE`, default the Steam install), never the live one.
Split of work: plain Python (PIL) prepares a bundle (masks, grey images, traced lines) and draws the PNGs; Blender's Python (numpy only, no PIL/scipy)
does ray-casts, fields, meshes, curves. Model frame (mm, same as ref_pack.json): x/y centred on the bbox centre, z (top view: y) from the bbox bottom.
Modes:
  hull      Visual-hull BLOCKOUT from 2-3 calibrated silhouettes (front/side/top): min of the extruded per-view signed-distance fields, surface nets at
            true scale (metres, closed quad mesh, light Taubin smooth) saved to hull.blend (object PRJ_hull) + per-view IoU of the hull against the refs
            (+ chamfer mm with --truth blend:Object). LIMIT: a hull is only the MAX ENVELOPE; concavities, holes, sockets and anything not visible in a
            silhouette are missing (see ref_compare.py docstring: a hull scores IoU ~0.98 while the form is still wrong). Corners round off by ~1 voxel.
  lines     Project reference line art / feature lines onto a 3D surface as Blender curves = modelling guides. --source seams (straight panel/plank
            lines of the shaded ref, ref_measure.seams), edges (gradient edges of the shaded ref, traced), png (--lines view=img.png, dark or alpha,
            in the SOURCE frame of that view). Ortho views: along the view axis. Perspective: --camera cam_result.json (cam_match.py) --image photo.png
            [--lines-img lines.png]: rays through the pixels from the recovered camera. Output lines.blend (curve object PRJ_lines_<view>, one POLY
            spline per run, split where the ray misses) + <view>_lines.png check (source red, re-projected 3D curve green) + result.json.
  contours  Model -> refs. Per view the model silhouette (ortho ray-cast) AND its visible feature edges (dihedral > --angle) vs the ref contours:
            signed distance in mm (+ = model outside the ref silhouette), both directions (model->ref and ref->model, so a missing handle shows),
            mean/p95/max, worst regions with location, ranked fix list ("view front, region x 120-180 mm z 300-340 mm: model 6.2 mm outside - pull in"),
            overlay PNG with a signed heat. Feature edges are matched to shaded-ref gradient edges (unsigned "edge off by").
            --anchor bbox (default: model bbox centre/bottom = ref frame) or --anchor world --origin x,y,z (mm, world position of the ref frame origin;
            use it when the model bbox differs from the ref: distorted copy, WIP with extra parts). Ortho views only.
  texproj   not implemented (optional in the brief): cam_match camera + Blender project-from-view.
Usage (one call; the pack is built on the fly from --views, or reused with --pack):
  python ref_project.py hull --views front=f.png side=s.png top=t.png --known-dim height=0.4 --out out [--res 128] [--truth ref.blend:Reference]
  python ref_project.py hull --pack pack_dir --out out
  python ref_project.py contours --pack pack_dir --blend model.blend --objects Reference --out out [--anchor world --origin 0,0,0] [--angle 35]
  python ref_project.py lines --pack pack_dir --blend hull.blend --objects PRJ_hull --out out [--source seams|edges|png] [--use front,side]
  python ref_project.py lines --pack pack_dir --blend box.blend --objects Box --camera cam_result.json --image photo.png [--lines-img lines.png] --out out
  inside Blender: import ref_project as rp; rp.hull(bundle_dir, out) / rp.contours(bundle_dir, objs, out) / rp.lines(bundle_dir, objs, out)
Every result carries timings_s; the CLI prints a summary and writes result.json (+ contours.md with the fix list).
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

BLENDER_DEFAULT = "D:/General/Launchers/steamapps/common/Blender/blender.exe"
SIDE = {"front": (-1, 1), "back": (1, 1), "side": (1, 0), "right": (1, 0), "left": (-1, 0), "top": (1, 2), "bottom": (-1, 2)}
HULL_NOTE = "visual hull = max envelope: concavities/holes/sockets are missing (ref_compare docstring); use contours / ref_compare --shaded to find them"
AXN = {"front": ("x", "z"), "back": ("x", "z"), "side": ("y", "z"), "left": ("y", "z"), "right": ("y", "z"), "top": ("x", "y"), "bottom": ("x", "y")}


def _has_bpy():
    try:
        import bpy  # noqa: F401
        return True
    except ImportError:
        return False


# ================================================================ numpy-only helpers (run in Blender and in plain Python)
def erode(m, n):
    out = m.copy()
    for _ in range(n):
        p = np.pad(out, 1, constant_values=False)
        out = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return out


def edt(mask, R):
    """Distance (px) from every True pixel to the nearest False pixel, capped at R+1; 0 on False. Banded separable exact transform."""
    cap = float(R + 1)
    g = np.where(mask, cap, 0.0).astype(np.float32)
    for x in range(1, g.shape[1]):
        np.minimum(g[:, x], g[:, x - 1] + 1, out=g[:, x])
    for x in range(g.shape[1] - 2, -1, -1):
        np.minimum(g[:, x], g[:, x + 1] + 1, out=g[:, x])
    g2 = g * g
    out = g2.copy()
    for k in range(1, R + 1):
        c = np.float32(k * k)
        np.minimum(out[k:], g2[:-k] + c, out=out[k:])
        np.minimum(out[:-k], g2[k:] + c, out=out[:-k])
    return np.minimum(np.sqrt(out), cap)


def sdf(mask, R):
    """Signed distance to the mask boundary in px, + inside, saturating at about +-R."""
    return np.where(mask, edt(mask, R) - 0.5, -(edt(~mask, R) - 0.5)).astype(np.float32)


def bilinear(S, x, y):
    """Sample S at edge-coordinates x (col), y (row) (pixel centre = i + 0.5), clamped."""
    H, W = S.shape
    fx = np.clip(np.asarray(x, float) - 0.5, 0, W - 1.000001)
    fy = np.clip(np.asarray(y, float) - 0.5, 0, H - 1.000001)
    ix, iy = fx.astype(int), fy.astype(int)
    ax, ay = fx - ix, fy - iy
    return S[iy, ix] * (1 - ax) * (1 - ay) + S[iy, ix + 1] * ax * (1 - ay) + S[iy + 1, ix] * (1 - ax) * ay + S[iy + 1, ix + 1] * ax * ay


def boundary_pts(m):
    """Pixel-edge midpoints between differing neighbours of a bool mask -> (x, y) in edge coordinates."""
    i, j = np.nonzero(m[:, :-1] != m[:, 1:])
    i2, j2 = np.nonzero(m[:-1] != m[1:])
    return np.concatenate([j + 1.0, j2 + 0.5]), np.concatenate([i + 0.5, i2 + 1.0])


def iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else 1.0


def rdp(pts, eps):
    pts = np.asarray(pts, float)
    if len(pts) < 3:
        return pts
    keep = np.zeros(len(pts), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        d = pts[b] - pts[a]
        L = math.hypot(*d)
        seg = pts[a + 1:b] - pts[a]
        dist = np.abs(seg[:, 0] * d[1] - seg[:, 1] * d[0]) / L if L > 0 else np.hypot(seg[:, 0], seg[:, 1])
        i = int(np.argmax(dist))
        if dist[i] > eps:
            keep[a + 1 + i] = True
            stack += [(a, a + 1 + i), (a + 1 + i, b)]
    return pts[keep]


def trace(edge, min_len=8, eps=1.0):
    """Trace a thin bool edge image into polylines ((n,2) x,y edge-coordinates) by greedy neighbour walks, RDP-simplified."""
    ys, xs = np.nonzero(edge)
    pts = set(zip(xs.tolist(), ys.tolist()))
    nb = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
    out = []

    def free(p):
        return [(p[0] + a, p[1] + b) for a, b in nb if (p[0] + a, p[1] + b) in pts]

    while pts:
        p = next((q for q in pts if len(free(q)) <= 1), None) or next(iter(pts))
        chain, dprev = [p], None
        pts.discard(p)
        while True:
            c = free(p)
            if not c:
                break
            if dprev is not None:
                c.sort(key=lambda q: -((q[0] - p[0]) * dprev[0] + (q[1] - p[1]) * dprev[1]))
            q = c[0]
            dprev = (q[0] - p[0], q[1] - p[1])
            pts.discard(q)
            chain.append(q)
            p = q
        if len(chain) >= min_len:
            out.append(rdp(np.array(chain, float) + 0.5, eps))
    return out


def thin(m, max_iter=40):
    """Zhang-Suen thinning of a bool stroke mask to its 1 px centre line (vectorised numpy)."""
    m = np.pad(m.astype(np.uint8), 1)
    for _ in range(max_iter):
        changed = False
        for step in (0, 1):
            P = [np.roll(np.roll(m, -dy, 0), -dx, 1) for dy, dx in ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))]   # P2..P9
            B = sum(P)
            A = sum(((P[i] == 0) & (P[(i + 1) % 8] == 1)).astype(np.uint8) for i in range(8))
            c1 = (P[0] * P[2] * P[4] == 0) & (P[2] * P[4] * P[6] == 0) if step == 0 else (P[0] * P[2] * P[6] == 0) & (P[0] * P[4] * P[6] == 0)
            rm = (m == 1) & (B >= 2) & (B <= 6) & (A == 1) & c1
            if rm.any():
                m[rm] = 0
                changed = True
        if not changed:
            break
    return m[1:-1, 1:-1].astype(bool)


def densify(poly, step):
    poly = np.asarray(poly, float)
    out = [poly[0]]
    for a, b in zip(poly[:-1], poly[1:]):
        n = max(1, int(math.ceil(math.hypot(*(b - a)) / step)))
        for k in range(1, n + 1):
            out.append(a + (b - a) * k / n)
    return np.array(out)


def grad_edges(gray, mask=None, rel=0.25, floor=6.0):
    """Non-max-suppressed gradient edge pixels of a grey image (inside `mask` if given)."""
    L = gray.astype(np.float32)
    gx = np.zeros_like(L)
    gy = np.zeros_like(L)
    gx[:, 1:-1] = L[:, 2:] - L[:, :-2]
    gy[1:-1] = L[2:] - L[:-2]
    g = np.hypot(gx, gy)
    if mask is not None:
        g = g * mask
    ref = g[mask] if mask is not None and mask.any() else g
    if ref.size == 0 or g.max() <= 0:
        return np.zeros(L.shape, bool)
    thr = max(rel * np.percentile(ref, 99.5), floor)
    mx = np.abs(gx) >= np.abs(gy)
    nms = np.zeros(L.shape, bool)
    nms[:, 1:-1] = np.where(mx[:, 1:-1], (g[:, 1:-1] >= g[:, :-2]) & (g[:, 1:-1] >= g[:, 2:]), False)
    nms[1:-1] |= np.where(~mx[1:-1], (g[1:-1] >= g[:-2]) & (g[1:-1] >= g[2:]), False)
    return nms & (g > thr)


# ---------------------------------------------------------------- bundle views in the model frame
class PV:
    """One calibrated ortho view (numpy only): pixel <-> mm in the model frame + the view axes."""

    def __init__(self, name, m, mask, gray, depth_mm):
        self.name, self.kind, self.ppmm = name, m["kind"], m["ppmm"]
        self.sgn, self.cx, self.base = m["sgn"], m["cx"], m["base"]
        self.bb = tuple(m["bb"])
        self.ah, self.av = "xyz".index(m["ah"]), "xyz".index(m["av"])
        self.voff = (depth_mm or 0) / 2.0 if self.kind in ("top", "bottom") else 0.0
        s = np.zeros(3)
        s[SIDE[self.kind][1]] = SIDE[self.kind][0]
        self.F = -s
        self.mask, self.gray, self.has_shaded = mask, gray, bool(m["has_shaded"])
        x0, y0, x1, y1 = self.bb
        H, W = mask.shape
        self.roi = (int(max(0, x0 - 8)), int(max(0, y0 - 8)), int(min(W, x1 + 8)), int(min(H, y1 + 8)))
        self.meta = m

    def pix_mm(self, cols, rows):
        return self.sgn * (np.asarray(cols, float) - self.cx) / self.ppmm, (self.base - np.asarray(rows, float)) / self.ppmm

    def to_px(self, u, v):
        return self.cx + self.sgn * np.asarray(u, float) * self.ppmm, self.base - np.asarray(v, float) * self.ppmm

    def plane_pts(self, h, v):
        P = np.zeros((len(h), 3))
        P[:, self.ah] = h
        P[:, self.av] = np.asarray(v) - self.voff
        return P

    def to_uv(self, P):
        return P[:, self.ah], P[:, self.av] + self.voff

    def roi_mask(self):
        x0, y0, x1, y1 = self.roi
        return self.mask[y0:y1, x0:x1]

    def roi_gray(self):
        x0, y0, x1, y1 = self.roi
        return self.gray[y0:y1, x0:x1]


def load_bundle(d):
    with open(os.path.join(d, "bundle.json"), encoding="utf-8") as f:
        b = json.load(f)
    z = np.load(os.path.join(d, "bundle.npz"))
    b["pv"] = {n: PV(n, m, z[n + "_mask"], z[n + "_gray"], b["dims_mm"][1]) for n, m in b["views"].items()}
    return b


def pick(b, names):
    names = names.split(",") if isinstance(names, str) else names
    return {n: v for n, v in b["pv"].items() if not names or n in names}


# ================================================================ Blender side (bpy + numpy)
def model_from(objs):
    import bpy
    import ref_compare as rc
    return rc.Model([bpy.data.objects[o] if isinstance(o, str) else o for o in objs])


def anchor_origin(model, anchor="bbox", origin_mm=None):
    if anchor == "world":
        return np.asarray(origin_mm if origin_mm is not None else (0, 0, 0), float) / 1000.0
    lo, hi = model.V.min(0), model.V.max(0)
    return np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])


def cast_pts(model, P_mm, O, F, want_loc=False):
    """Rays along F through model-frame points P_mm (mm), starting before the model: hit mask (+ hit points in world m)."""
    back = model.diag * 2 + 1
    org = (O + np.asarray(P_mm) * 0.001 - F * back).tolist()
    d = tuple(F.tolist())
    rcast = model.bvh.ray_cast
    hits = [rcast(p, d) for p in org]
    ok = np.fromiter((h[0] is not None for h in hits), bool, count=len(hits))
    if not want_loc:
        return ok, None
    loc = np.array([tuple(h[0]) if h[0] is not None else (np.nan,) * 3 for h in hits]).reshape(-1, 3)
    return ok, loc


def cast_mask(model, vc, O, stride=3):
    """Model silhouette on the ROI pixel grid of `vc`: coarse grid + full-resolution band around the boundary."""
    x0, y0, x1, y1 = vc.roi
    H, W = y1 - y0, x1 - x0
    sr, sc = np.arange(0, H, stride), np.arange(0, W, stride)
    R, C = np.meshgrid(sr, sc, indexing="ij")
    h, v = vc.pix_mm(C.ravel() + x0 + 0.5, R.ravel() + y0 + 0.5)
    coarse = cast_pts(model, vc.plane_pts(h, v), O, vc.F)[0].reshape(R.shape)
    p = np.pad(coarse, 1, mode="edge")
    diff = np.zeros_like(coarse)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            diff |= p[1 + dy:1 + dy + coarse.shape[0], 1 + dx:1 + dx + coarse.shape[1]] != coarse
    full = np.repeat(np.repeat(coarse, stride, 0), stride, 1)[:H, :W].copy()
    band = np.repeat(np.repeat(diff, stride, 0), stride, 1)[:H, :W]
    bi, bj = np.nonzero(band)
    if len(bi):
        h, v = vc.pix_mm(bj + x0 + 0.5, bi + y0 + 0.5)
        full[bi, bj] = cast_pts(model, vc.plane_pts(h, v), O, vc.F)[0]
    return full


# ---------------------------------------------------------------- HULL
def surface_nets(Fld, origin, pitch):
    """Naive surface nets on a signed field (>0 inside, outer border must be outside). Returns verts (n,3), quads (m,4)."""
    nx, ny, nz = Fld.shape
    ins = Fld > 0
    cs = (nx - 1, ny - 1, nz - 1)
    corners = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]

    def sl(o):
        return (slice(o[0], o[0] + cs[0]), slice(o[1], o[1] + cs[1]), slice(o[2], o[2] + cs[2]))

    s = sum(ins[sl(o)].astype(np.int8) for o in corners)
    active = (s > 0) & (s < 8)
    idx = -np.ones(cs, np.int64)
    idx[active] = np.arange(int(active.sum()))
    acc = np.zeros(cs + (3,), np.float32)
    cnt = np.zeros(cs, np.float32)
    for a in corners:
        for ax in range(3):
            if a[ax] == 1:
                continue
            b = list(a)
            b[ax] = 1
            fa, fb = Fld[sl(a)], Fld[sl(tuple(b))]
            ch = (fa > 0) != (fb > 0)
            t = np.where(ch, fa / np.where(ch, fa - fb, 1.0), 0.0).astype(np.float32)
            for k in range(3):
                acc[..., k] += (a[k] + (t if k == ax else 0.0)) * ch
            cnt += ch
    gi = np.stack(np.meshgrid(*[np.arange(c) for c in cs], indexing="ij"), -1)
    pos = (acc / np.maximum(cnt, 1)[..., None] + gi)[active]
    verts = origin + pos * pitch
    quads = []
    for ax in range(3):
        b, c = (ax + 1) % 3, (ax + 2) % 3
        lo = [slice(0, nx - 1), slice(0, ny - 1), slice(0, nz - 1)]
        hi = list(lo)
        hi[ax] = slice(1, (nx, ny, nz)[ax])
        fa, fb = ins[tuple(lo)], ins[tuple(hi)]
        ei = np.argwhere(fa != fb)
        ei = ei[(ei[:, b] >= 1) & (ei[:, b] <= cs[b] - 1) & (ei[:, c] >= 1) & (ei[:, c] <= cs[c] - 1)]
        if not len(ei):
            continue
        a_in = fa[tuple(ei.T)]
        cells = []
        for db, dc in ((-1, -1), (0, -1), (0, 0), (-1, 0)):
            q = ei.copy()
            q[:, b] += db
            q[:, c] += dc
            cells.append(idx[q[:, 0], q[:, 1], q[:, 2]])
        quad = np.stack(cells, 1)
        quad[~a_in] = quad[~a_in][:, ::-1]
        quads.append(quad)
    quads = np.concatenate(quads) if quads else np.zeros((0, 4), np.int64)
    return verts, quads[(quads >= 0).all(1)]


def taubin(verts, quads, iters=1, lam=0.5, mu=-0.53):
    """Light volume-preserving smooth (lambda|mu) on the quad graph."""
    e = np.concatenate([quads[:, [0, 1]], quads[:, [1, 2]], quads[:, [2, 3]], quads[:, [3, 0]]])
    e = np.concatenate([e, e[:, ::-1]])
    deg = np.bincount(e[:, 0], minlength=len(verts)).astype(float)[:, None]
    v = verts.copy()
    for _ in range(iters):
        for f in (lam, mu):
            s = np.zeros_like(v)
            np.add.at(s, e[:, 0], v[e[:, 1]])
            v = v + f * (s / np.maximum(deg, 1) - v)
    return v


def mesh_report(verts, quads):
    e = np.sort(np.concatenate([quads[:, [0, 1]], quads[:, [1, 2]], quads[:, [2, 3]], quads[:, [3, 0]]]), 1)
    _, c = np.unique(e[:, 0] * (len(verts) + 1) + e[:, 1], return_counts=True)
    return {"verts": int(len(verts)), "quads": int(len(quads)), "tris": int(len(quads) * 2), "open_edges": int((c == 1).sum()),
            "nonmanifold_edges": int((c > 2).sum()), "closed": bool((c == 2).all())}


def _vol(verts, quads):
    tot = 0.0
    a = verts[quads[:, 0]]
    for i, j in ((1, 2), (2, 3)):
        tot += float(np.einsum("ij,ij->i", a, np.cross(verts[quads[:, i]], verts[quads[:, j]])).sum()) / 6.0
    return tot


def hull_field(vcs, dims, pitch, work_max=512, R=24):
    """Min of the extruded per-view signed fields (mm, + inside) on the node grid; returns (field, node axes)."""
    W, D, Hh = dims
    pad = 2.5 * pitch
    ax = [np.arange(-W / 2 - pad, W / 2 + pad + 1e-6, pitch), np.arange(-D / 2 - pad, D / 2 + pad + 1e-6, pitch), np.arange(-pad, Hh + pad + 1e-6, pitch)]
    F = np.full([len(a) for a in ax], 1e9, np.float32)
    for n, vc in vcs.items():
        m = vc.roi_mask()
        blk = max(1, int(math.ceil(max(m.shape) / work_max)))
        if blk > 1:
            hh, ww = (m.shape[0] // blk) * blk, (m.shape[1] // blk) * blk
            m = m[:hh, :ww].reshape(hh // blk, blk, ww // blk, blk).mean((1, 3)) > 0.5
        S = sdf(np.pad(m, 2), R) * (blk / vc.ppmm)
        a, b = vc.ah, vc.av
        ga, gb = np.meshgrid(ax[a], ax[b], indexing="ij")
        px, py = vc.to_px(ga.ravel(), gb.ravel() + vc.voff)
        f2 = bilinear(S, (px - vc.roi[0]) / blk + 2, (py - vc.roi[1]) / blk + 2).reshape(ga.shape)
        shape = [1, 1, 1]
        shape[a], shape[b] = f2.shape
        F = np.minimum(F, f2.reshape(shape))
    F[0] = F[-1] = -1
    F[:, 0] = F[:, -1] = -1
    F[:, :, 0] = F[:, :, -1] = -1
    return F, ax


def chamfer(obj_a, obj_b, off_a=(0, 0, 0), off_b=(0, 0, 0), n=6000, seed=1):
    """Surface-sampled chamfer (mm) between two mesh objects in world metres (+ offsets): symmetric mean, p95, max."""
    import bpy
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()

    def tri(ob, off):
        eo = ob.evaluated_get(dg)
        me = eo.to_mesh()
        me.calc_loop_triangles()
        V = np.array([tuple(ob.matrix_world @ v.co) for v in me.vertices]) + np.asarray(off)
        T = np.array([t.vertices[:] for t in me.loop_triangles])
        eo.to_mesh_clear()
        return V, T

    (Va, Ta), (Vb, Tb) = tri(obj_a, off_a), tri(obj_b, off_b)
    rng = np.random.default_rng(seed)

    def samp(V, T):
        a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
        ar = np.linalg.norm(np.cross(b - a, c - a), axis=1)
        k = rng.choice(len(T), n, p=ar / ar.sum())
        r1, r2 = np.sqrt(rng.random(n)), rng.random(n)
        return (1 - r1)[:, None] * a[k] + (r1 * (1 - r2))[:, None] * b[k] + (r1 * r2)[:, None] * c[k]

    def dist(P, V, T):
        tree = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(t) for t in T])
        return np.array([tree.find_nearest(tuple(p))[3] for p in P]) * 1000.0

    dab, dba = dist(samp(Va, Ta), Vb, Tb), dist(samp(Vb, Tb), Va, Ta)
    both = np.concatenate([dab, dba])
    return {"a_to_b_mean_mm": round(float(dab.mean()), 2), "b_to_a_mean_mm": round(float(dba.mean()), 2), "sym_mean_mm": round(float(both.mean()), 2),
            "p95_mm": round(float(np.percentile(both, 95)), 2), "max_mm": round(float(both.max()), 2)}


def hull(bundle, out_dir, res=128, name="PRJ_hull", views=None, save=True, stride=2, smooth=1, truth=None):
    """Visual hull from the calibrated silhouettes of a bundle dir (needs bpy). Mesh object `name` stays in the scene; returns the result dict."""
    import bpy
    t0 = time.perf_counter()
    os.makedirs(out_dir, exist_ok=True)
    b = load_bundle(bundle) if isinstance(bundle, str) else bundle
    vcs = pick(b, views)
    if len(vcs) < 2:
        raise ValueError("a visual hull needs at least 2 orthographic views")
    dims = b["dims_mm"]
    if any(d is None for d in dims):
        raise ValueError(f"pack lacks width/depth/height: {dims}")
    pitch = max(dims) / res
    F, ax = hull_field(vcs, dims, pitch)
    t1 = time.perf_counter()
    verts, quads = surface_nets(F, np.array([a[0] for a in ax]), pitch)
    if _vol(verts, quads) < 0:
        quads = quads[:, ::-1]
    if smooth:
        verts = taubin(verts, quads, smooth)
    rep = mesh_report(verts, quads)
    t2 = time.perf_counter()
    for o in [o for o in bpy.data.objects if o.name == name]:
        bpy.data.objects.remove(o)
    me = bpy.data.meshes.new(name)
    me.from_pydata((verts * 0.001).tolist(), [], quads.tolist())
    me.update()
    me.validate()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    col = bpy.data.collections.get("PRJ") or bpy.data.collections.new("PRJ")
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)
    col.objects.link(ob)
    bpy.context.view_layer.update()
    model = model_from([ob])
    ious = {n: round(iou(cast_mask(model, vc, np.zeros(3), stride), vc.roi_mask()), 4) for n, vc in vcs.items()}
    t3 = time.perf_counter()
    res_d = {"mode": "hull", "object": name, "dims_mm": [round(float(d), 2) for d in dims], "views": list(vcs), "iou": ious, "iou_min": min(ious.values()),
             "voxel_pitch_mm": round(pitch, 3), "mesh": rep, "note": HULL_NOTE}
    if truth:
        tb, tn = truth.rsplit(":", 1)
        with bpy.data.libraries.load(tb, link=False) as (src, dst):
            dst.objects = [tn]
        tob = dst.objects[0]
        bpy.context.scene.collection.objects.link(tob)
        bpy.context.view_layer.update()
        T = np.array([tuple(tob.matrix_world @ v.co) for v in tob.data.vertices])
        off = -np.array([(T[:, 0].min() + T[:, 0].max()) / 2, (T[:, 1].min() + T[:, 1].max()) / 2, T[:, 2].min()])
        res_d["chamfer_vs_truth"] = chamfer(ob, tob, (0, 0, 0), off)
        bpy.data.objects.remove(tob)
    t4 = time.perf_counter()
    path = os.path.join(out_dir, "hull.blend")
    if save:
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    res_d["blend"] = path if save else None
    res_d["timings_s"] = {"field": round(t1 - t0, 2), "mesh": round(t2 - t1, 2), "iou": round(t3 - t2, 2), "chamfer": round(t4 - t3, 2), "total": round(time.perf_counter() - t0, 2)}
    return res_d


# ---------------------------------------------------------------- CONTOURS
def sharp_edges(model, angle_deg):
    V, T = model.V, model.T
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    n = np.cross(b - a, c - a)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-18)
    e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
    fid = np.tile(np.arange(len(T)), 3)
    key = e[:, 0].astype(np.int64) * len(V) + e[:, 1]
    o = np.argsort(key, kind="stable")
    ks, fs, es = key[o], fid[o], e[o]
    same = np.nonzero(ks[:-1] == ks[1:])[0]
    f1, f2 = fs[same], fs[same + 1]
    ang = np.degrees(np.arccos(np.clip((n[f1] * n[f2]).sum(1), -1, 1)))
    sel = ang > angle_deg
    return V[es[same[sel], 0]], V[es[same[sel], 1]], n[f1[sel]], n[f2[sel]]


def edge_samples(model, F, angle_deg, spacing_mm, O):
    """Points (model-frame mm) on sharp edges visible along F (one adjacent face front-facing, ray unobstructed)."""
    p0, p1, n1, n2 = sharp_edges(model, angle_deg)
    keep = ((n1 @ F) < 0.05) | ((n2 @ F) < 0.05)
    p0, p1 = p0[keep], p1[keep]
    if not len(p0):
        return np.zeros((0, 3))
    ns = np.maximum(1, np.ceil(np.linalg.norm(p1 - p0, axis=1) * 1000 / spacing_mm)).astype(int)
    rep = np.repeat(np.arange(len(p0)), ns)
    t = (np.concatenate([np.arange(k) for k in ns]) + 0.5) / ns[rep]
    P = p0[rep] + (p1[rep] - p0[rep]) * t[:, None]
    org = (P - F * 0.0004).tolist()
    d = tuple((-F).tolist())
    rcast = model.bvh.ray_cast
    vis = np.fromiter((rcast(p, d)[0] is None for p in org), bool, count=len(org))
    return (P[vis] - O) * 1000.0


def cluster(items, cell):
    key = {}
    for i, (u, v, sd, kd) in enumerate(items):
        key.setdefault((int(u // cell), int(v // cell), int(kd), 0 if kd == 1 else (1 if sd > 0 else -1)), []).append(i)
    seen, groups = set(), []
    for k0 in key:
        if k0 in seen:
            continue
        stack, comp = [k0], []
        seen.add(k0)
        while stack:
            k = stack.pop()
            comp.extend(key[k])
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    k2 = (k[0] + dx, k[1] + dy, k[2], k[3])
                    if k2 in key and k2 not in seen:
                        seen.add(k2)
                        stack.append(k2)
        groups.append(np.array(comp))
    return groups


def region_text(view, kind, r):
    ha, va = AXN[kind]
    loc = f"{ha} {r['u'][0]:.0f}-{r['u'][1]:.0f} mm {va} {r['v'][0]:.0f}-{r['v'][1]:.0f} mm"
    if r["kind"] == "edge":
        return f"view {view}, region {loc}: feature edge off by {abs(r['typ_mm']):.1f} mm (peak {abs(r['max_mm']):.1f}) from the ref edge - move it"
    if r["typ_mm"] > 0:
        return f"view {view}, region {loc}: model {abs(r['typ_mm']):.1f} mm outside (peak {abs(r['max_mm']):.1f}) - pull in"
    return f"view {view}, region {loc}: model {abs(r['typ_mm']):.1f} mm inside (peak {abs(r['max_mm']):.1f}) - push out"


def regions_of(items, vc, tol, top=5):
    sel = items[np.abs(items[:, 2]) >= tol] if len(items) else items
    out = []
    for g in cluster(sel, max(8.0, 8.0 / vc.ppmm)) if len(sel) else []:
        it = sel[g]
        if len(g) < 8 or max(np.ptp(it[:, 0]), np.ptp(it[:, 1])) < 4.0:   # 1-3 px specks from ray cracks / mask noise are not defects
            continue
        if min(np.ptp(it[:, 0]), np.ptp(it[:, 1])) < 4.5 and max(np.ptp(it[:, 0]), np.ptp(it[:, 1])) < 12.0:   # thin slivers (3x5 mm at a handle) are rasterisation of a sub-pixel feature, not a silhouette defect
            continue
        sd = it[:, 2]
        mx = float(sd[np.argmax(np.abs(sd))])
        typ = float(np.sign(np.median(sd)) * np.percentile(np.abs(sd), 75))   # robust headline: corners/steps inflate the max
        out.append({"typ_mm": round(typ, 1),"view": vc.name, "kind": "edge" if it[0, 3] == 1 else "silhouette", "u": [round(float(it[:, 0].min()), 1), round(float(it[:, 0].max()), 1)],
                    "v": [round(float(it[:, 1].min()), 1), round(float(it[:, 1].max()), 1)], "n_points": int(len(g)), "mean_mm": round(float(sd.mean()), 2),
                    "max_mm": round(mx, 2), "score": round(float(np.abs(sd).mean() * math.sqrt(len(g) / vc.ppmm)) * (0.5 if it[0, 3] == 1 else 1.0), 2)})
    out.sort(key=lambda r: -r["score"])
    for r in out:
        r["fix"] = region_text(vc.name, vc.kind, r)
    return out[:top]


def contours(bundle, objects, out_dir, anchor="bbox", origin_mm=None, angle=35.0, stride=3, tol_mm=2.0, cap_mm=40.0, views=None, model=None, spacing_mm=2.5):
    """Model -> refs per calibrated view: signed contour distance in mm, stats, worst regions, ranked fix list (needs bpy). PNG overlays are drawn by the CLI."""
    t0 = time.perf_counter()
    os.makedirs(out_dir, exist_ok=True)
    b = load_bundle(bundle) if isinstance(bundle, str) else bundle
    model = model or model_from(objects)
    O = anchor_origin(model, anchor, origin_mm)
    res = {"mode": "contours", "anchor": anchor, "origin_m": [round(float(x), 5) for x in O], "tol_mm": tol_mm, "views": {}, "timings_s": {}}
    allreg = []
    for n, vc in pick(b, views).items():
        tv = time.perf_counter()
        R = int(math.ceil(cap_mm * vc.ppmm))
        ref = vc.roi_mask()
        mod = cast_mask(model, vc, O, stride)
        t_cast = time.perf_counter()
        S_ref, S_mod = sdf(ref, R), sdf(mod, R)
        x0, y0 = vc.roi[0], vc.roi[1]
        mx, my = boundary_pts(mod)
        rx, ry = boundary_pts(ref)
        d_m = -bilinear(S_ref, mx, my) / vc.ppmm          # + = model contour outside the ref silhouette
        d_r = bilinear(S_mod, rx, ry) / vc.ppmm           # S_mod > 0 where the ref contour lies inside the model = model too big (+)
        h, v = vc.pix_mm(np.concatenate([mx, rx]) + x0, np.concatenate([my, ry]) + y0)
        sil = np.c_[h, v, np.concatenate([d_m, d_r]), np.zeros(len(h))]
        edges = None
        if vc.has_shaded:
            emap = grad_edges(vc.roi_gray(), erode(ref, 4))
            P = edge_samples(model, vc.F, angle, spacing_mm, O)
            if len(P):
                eh, ev = vc.to_uv(P)
                px_, py_ = vc.to_px(eh, ev)
                ix, iy = px_ - x0, py_ - y0
                ok = (ix > 1) & (iy > 1) & (ix < ref.shape[1] - 1) & (iy < ref.shape[0] - 1)
                ixc, iyc = np.clip(ix, 0, ref.shape[1] - 1), np.clip(iy, 0, ref.shape[0] - 1)
                ok &= bilinear(S_ref, ixc, iyc) > 4
                De = edt(~emap, R) if emap.any() else np.full(emap.shape, float(R + 1), np.float32)
                edges = np.c_[eh, ev, bilinear(De, ixc, iyc) / vc.ppmm, np.ones(len(eh))][ok]
        a = np.abs(sil[:, 2])
        st = {"mean_mm": round(float(a.mean()), 3), "p95_mm": round(float(np.percentile(a, 95)), 3), "max_mm": round(float(a.max()), 3),
              "bias_mm": round(float(sil[:, 2].mean()), 3), "points": int(len(sil)), "iou": round(iou(mod, ref), 4), "within_tol_pct": round(100.0 * float((a < tol_mm).mean()), 1)}
        regs = regions_of(sil, vc, tol_mm)
        if edges is not None and len(edges):
            matched = edges[edges[:, 2] < cap_mm * 0.6]
            st.update({"edge_points": int(len(edges)), "edge_matched_pct": round(100.0 * len(matched) / len(edges), 1),
                       "edge_mean_mm": round(float(matched[:, 2].mean()), 3) if len(matched) else None,
                       "edge_p95_mm": round(float(np.percentile(matched[:, 2], 95)), 3) if len(matched) else None})
            regs = sorted(regs + regions_of(matched, vc, max(tol_mm, 6.0)), key=lambda r: -r["score"])[:5]   # soft-shaded ref edges carry ~4.5 mm bias
        else:
            st["edge_points"] = 0
            st["edges_note"] = "no shaded ref: silhouette only" if not vc.has_shaded else "no visible feature edges"
        for i, r in enumerate(regs):
            r["rank_in_view"] = i + 1
        pts = os.path.join(out_dir, f"{n}_pts.npz")
        np.savez_compressed(pts, sil=sil, edges=edges if edges is not None else np.zeros((0, 4)))
        res["views"][n] = {"stats": st, "regions": regs, "pts": pts, "clip_mm": round(max(5.0, min(30.0, float(np.percentile(a, 99)))), 1)}
        allreg += regs
        res["timings_s"][n] = {"cast": round(t_cast - tv, 2), "total": round(time.perf_counter() - tv, 2)}
    allreg.sort(key=lambda r: -r["score"])
    res["fix_list"] = [f"{i + 1}. {r['fix']}" for i, r in enumerate(allreg[:10])]
    ms = [v["stats"]["mean_mm"] for v in res["views"].values()]
    res["mean_mm"] = round(float(np.mean(ms)), 3) if ms else None
    res["max_mm"] = round(max(v["stats"]["max_mm"] for v in res["views"].values()), 3) if ms else None
    res["timings_s"]["total"] = round(time.perf_counter() - t0, 2)
    return res


# ---------------------------------------------------------------- LINES
def make_curves(name, splines, color=(1, 0.2, 0.1, 1), bevel=0.0006):
    import bpy
    for o in [o for o in bpy.data.objects if o.name == name]:
        bpy.data.objects.remove(o)
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = bevel
    n = 0
    for pts in splines:
        if len(pts) < 2:
            continue
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for p, q in zip(sp.points, pts):
            p.co = (q[0], q[1], q[2], 1.0)
        n += 1
    ob = bpy.data.objects.new(name, cu)
    ob.color = color
    col = bpy.data.collections.get("PRJ") or bpy.data.collections.new("PRJ")
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)
    col.objects.link(ob)
    return ob, n


def split_hits(ok, loc):
    runs, cur = [], []
    for o, p in zip(ok, loc):
        if o:
            cur.append(p)
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return [r for r in runs if len(r) >= 2]


def lines(bundle, objects, out_dir, anchor="bbox", origin_mm=None, views=None, step_mm=4.0, model=None, camera=None):
    """Project the bundle's traced lines onto the mesh as curves (needs bpy). Ortho: per view along its axis. Perspective: rays from the cam_match camera."""
    import bpy
    t0 = time.perf_counter()
    os.makedirs(out_dir, exist_ok=True)
    b = load_bundle(bundle) if isinstance(bundle, str) else bundle
    model = model or model_from(objects)
    res = {"mode": "lines", "source": b.get("source"), "views": {}, "timings_s": {}}
    draw = {}
    if camera:
        cam = json.load(open(camera, encoding="utf-8")) if isinstance(camera, str) else camera
        R, t = np.array(cam["R_w2c"]), np.array(cam["t"]).reshape(3)
        f, pp = cam["f_px"], cam["principal_point"]
        C = -R.T @ t
        splines, nh, nt, back = [], 0, 0, []
        for poly in b["persp_polys"]:
            p = densify(np.array(poly), 6.0)
            dc = np.c_[(p[:, 0] - pp[0]) / f, (p[:, 1] - pp[1]) / f, np.ones(len(p))]
            dw = dc @ R
            dw /= np.linalg.norm(dw, axis=1, keepdims=True)
            ok = np.zeros(len(dw), bool)
            loc = np.full((len(dw), 3), np.nan)
            for i in range(len(dw)):
                # traced pixels sit up to ~1.5 px off a box edge: a miss or a grazing hit (|n.ray| small, depth explodes) is re-sampled on rings of 1 and 2 px
                for rad in (0.0, 0.7, 1.4, 2.1, 3.0):
                    for k in (range(1) if rad == 0 else range(8)):
                        du, dv = rad * math.cos(k * math.pi / 4), rad * math.sin(k * math.pi / 4)
                        d = np.array([(p[i, 0] + du - pp[0]) / f, (p[i, 1] + dv - pp[1]) / f, 1.0]) @ R
                        d /= np.linalg.norm(d)
                        h = model.bvh.ray_cast(tuple(C), tuple(d))
                        # grazing limit adapts to the depth error: 0.7 px of centre-line noise * (px footprint at that depth) / |n.ray| must stay <= 8 mm (cap 0.39, floor 0.15)
                        if h[0] is not None and abs(float(np.dot(h[1], d))) >= min(0.39, max(0.15, 0.7 * h[3] / (f * 0.008))):
                            ok[i], loc[i] = True, tuple(h[0])
                            break
                    if ok[i]:
                        break
            nt += len(ok)
            nh += int(ok.sum())
            for run in split_hits(ok, loc):
                splines.append(run)
                Xc = (np.array(run) @ R.T) + t
                back.append(np.c_[f * Xc[:, 0] / Xc[:, 2] + pp[0], f * Xc[:, 1] / Xc[:, 2] + pp[1]].tolist())
        ob, nc = make_curves("PRJ_lines_persp", splines)
        res["views"]["persp"] = {"lines": len(b["persp_polys"]), "curves": nc, "hit_pct": round(100.0 * nh / max(nt, 1), 1), "object": ob.name,
                                 "curve_points_m": [np.array(s)[:: max(1, len(s) // 12)].round(4).tolist() for s in splines[:40]]}
        draw["persp"] = {"src": b["persp_polys"], "back": back}
    else:
        O = anchor_origin(model, anchor, origin_mm)
        for n, vc in pick(b, views).items():
            tv = time.perf_counter()
            polys = b["lines"].get(n, [])
            splines, back, nh, nt, mm = [], [], 0, 0, []
            for ln in polys:
                pts = densify(np.array(ln["pts"]), max(1.0, step_mm * vc.ppmm))
                h, v = vc.pix_mm(pts[:, 0], pts[:, 1])
                ok, loc = cast_pts(model, vc.plane_pts(h, v), O, vc.F, want_loc=True)
                nt += len(ok)
                nh += int(ok.sum())
                for run in split_hits(ok, loc):
                    run = np.array(run) - vc.F * 0.0002
                    splines.append(run)
                    uv = vc.to_uv((run - O) * 1000.0)
                    back.append(np.stack(vc.to_px(*uv), 1).tolist())
                    mm.append(((run - O) * 1000.0)[:: max(1, len(run) // 4)].round(2).tolist())
            ob, nc = make_curves(f"PRJ_lines_{n}", splines)
            res["views"][n] = {"lines": len(polys), "curves": nc, "hit_pct": round(100.0 * nh / max(nt, 1), 1), "object": ob.name, "curve_points_mm": mm[:60]}
            draw[n] = {"src": [ln["pts"] for ln in polys], "back": back}
            res["timings_s"][n] = round(time.perf_counter() - tv, 2)
    path = os.path.join(out_dir, "lines.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    with open(os.path.join(out_dir, "lines_draw.json"), "w", encoding="utf-8") as f:
        json.dump(draw, f)
    res["blend"] = path
    res["timings_s"]["total"] = round(time.perf_counter() - t0, 2)
    return res


# ================================================================ plain-Python side: bundle + drawing + CLI
def _pil():
    from PIL import Image, ImageDraw, ImageFont
    return Image, ImageDraw, ImageFont


def _font(n=15):
    F = _pil()[2]
    try:
        return F.load_default(size=n)
    except Exception:
        return F.load_default()


def load_lines_png(path):
    Image = _pil()[0]
    im = Image.open(path)
    if im.mode in ("RGBA", "LA") and np.asarray(im.convert("RGBA"))[..., 3].min() < 250:
        return np.asarray(im.convert("RGBA"))[..., 3] > 127
    return np.asarray(im.convert("L")) < 128


def make_bundle(pack, out_dir, source="seams", lines_png=None, camera_image=None, lines_img=None, views=None):
    """Plain Python: pack -> bundle.json + bundle.npz for the Blender side (masks, grey images, traced lines)."""
    import ref_measure as rm
    Image = _pil()[0]
    os.makedirs(out_dir, exist_ok=True)
    arrs, meta, lines_d = {}, {}, {}
    for n, v in pack["views"].items():
        if v["kind"] == "free" or (views and n not in views):
            continue
        V = rm.View(pack, n)
        src = V.shaded if V.shaded is not None else V.img
        gray = np.asarray(src.convert("L"))
        arrs[n + "_mask"], arrs[n + "_gray"] = V.mask, gray
        meta[n] = {"kind": v["kind"], "ppmm": pack["ppmm"], "sgn": V.sgn, "cx": V.cx, "base": V.base, "bb": list(V.bb), "ah": V.ah, "av": V.av,
                   "has_shaded": V.shaded is not None, "image": os.path.join(pack["_dir"], v.get("shaded") or v["image"])}
        if source == "seams":
            ls = []
            for key, items in rm.seams(V).items():
                for it in items:
                    p = it["pos_px"]
                    if key == "horizontal":
                        line = V.mask[int(np.clip(round(p - 0.5), 0, V.mask.shape[0] - 1))]
                    else:
                        line = V.mask[:, int(np.clip(round(p - 0.5), 0, V.mask.shape[1] - 1))]
                    d = np.diff(np.concatenate(([0], line.astype(np.int8), [0])))
                    for a, b in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]):
                        if b - a >= 6:
                            pts = [[a + 0.5, p], [b - 0.5, p]] if key == "horizontal" else [[p, a + 0.5], [p, b - 0.5]]
                            ls.append({"pts": pts, "tag": f"{key}@{p:.1f}px"})
            lines_d[n] = ls
        elif source == "edges":
            e = grad_edges(gray, erode(V.mask, 4), rel=0.3) if V.shaded is not None else np.zeros_like(V.mask)
            lines_d[n] = [{"pts": p.tolist(), "tag": "edge"} for p in trace(e, 8, 1.0)]
        elif source == "png" and (lines_png or {}).get(n):
            e = load_lines_png(lines_png[n])
            sf, off = v.get("scale_factor", 1.0), v.get("offset", [0, 0])
            lines_d[n] = [{"pts": (p * sf + np.array(off, float)).tolist(), "tag": "png"} for p in trace(e, 6, 1.0)]
    bi = pack["build_inputs"]
    b = {"ppmm": pack["ppmm"], "dims_mm": [bi.get("width_mm"), bi.get("depth_mm"), bi.get("height_mm")], "views": meta, "lines": lines_d, "source": source}
    if camera_image:
        g = np.asarray(Image.open(camera_image).convert("L"))
        # a drawn stroke is a 2-6 px band: trace its centre line (thinned), not a walk over the band (that sat up to 1.5 px off the true edge)
        e = thin(load_lines_png(lines_img)) if lines_img else grad_edges(g, None, rel=0.3, floor=8.0)
        b["persp_polys"] = [p.tolist() for p in trace(e, 10, 1.0)]
        b["persp_image"] = camera_image
    np.savez_compressed(os.path.join(out_dir, "bundle.npz"), **arrs)
    with open(os.path.join(out_dir, "bundle.json"), "w", encoding="utf-8") as f:
        json.dump(b, f)
    return b


def heat(sd, clip):
    t = np.clip(np.asarray(sd) / clip, -1, 1)
    g, red, blue = np.array([205.0] * 3), np.array([225.0, 35, 35]), np.array([35.0, 85, 235])
    return np.where((t >= 0)[:, None], g + (red - g) * t[:, None], g + (blue - g) * (-t)[:, None]).astype(int)


def draw_overlay(vc, image_path, sil, edges, regs, st, path, clip):
    Image, ImageDraw, _ = _pil()
    x0, y0, x1, y1 = vc.roi
    base = Image.open(image_path).convert("RGB").crop((x0, y0, x1, y1))
    arr = (np.asarray(base).astype(np.float32) * 0.45 + 255 * 0.55).astype(np.uint8)
    k = max(1, min(4, int(1000 // max(base.size))))
    im = Image.fromarray(arr).resize((base.size[0] * k, base.size[1] * k), Image.NEAREST)
    d = ImageDraw.Draw(im)
    bx, by = boundary_pts(vc.roi_mask())
    for x, y in zip(bx, by):
        d.point((x * k, y * k), fill=(20, 20, 20))

    def px(u, v):
        X, Y = vc.to_px(u, v)
        return (X - x0) * k, (Y - y0) * k

    r = max(1, k // 2 + 1)
    for items, is_e in ((sil, False), (edges, True)):
        if items is None or not len(items):
            continue
        X, Y = px(items[:, 0], items[:, 1])
        if is_e:
            c = np.clip(np.abs(items[:, 2]) / clip, 0, 1)[:, None]
            cols = (np.array([40, 170, 70])[None] * (1 - c) + np.array([200, 40, 200])[None] * c).astype(int)
        else:
            cols = heat(items[:, 2], clip)
        for x, y, cl in zip(X, Y, cols):
            d.rectangle([x - r, y - r, x + r, y + r], fill=tuple(int(q) for q in cl))
    f = _font(15)
    for i, rg in enumerate(regs):
        ax_, ay_ = px([rg["u"][0] - 2, rg["u"][1] + 2], [rg["v"][0] - 2, rg["v"][1] + 2])
        d.rectangle([min(ax_), min(ay_), max(ax_), max(ay_)], outline=(0, 0, 0), width=2)
        d.text((min(ax_) + 3, min(ay_) + 1), str(i + 1), fill=(0, 0, 0), font=f)
    pad = 24 + 18 * (1 + min(5, len(regs)))
    out = Image.new("RGB", (max(im.size[0], 900), im.size[1] + pad), (255, 255, 255))
    out.paste(im, (0, 0))
    d = ImageDraw.Draw(out)
    yy = im.size[1] + 3
    d.text((4, yy), f"{vc.name}: mean {st['mean_mm']:.2f}  p95 {st['p95_mm']:.2f}  max {st['max_mm']:.2f} mm  (heat +-{clip:g} mm: red = model outside, blue = inside; green-magenta = edge offset)", fill=(0, 0, 0), font=f)
    for i, rg in enumerate(regs[:5]):
        yy += 18
        d.text((4, yy), f"{i + 1}. {rg['fix']}", fill=(160, 0, 0) if rg["max_mm"] > 0 else (0, 40, 160), font=f)
    out.save(path)


def draw_contours(res, bundle_dir, out_dir):
    b = load_bundle(bundle_dir)
    for n, v in res["views"].items():
        z = np.load(v["pts"])
        v["overlay"] = os.path.join(out_dir, f"{n}_contours.png")
        draw_overlay(b["pv"][n], b["views"][n]["image"], z["sil"], z["edges"], v["regions"], v["stats"], v["overlay"], v["clip_mm"])
    with open(os.path.join(out_dir, "contours.md"), "w", encoding="utf-8") as f:
        f.write("# Contour check (model vs refs), mm; + = model outside the ref\n")
        for n, vv in res["views"].items():
            s = vv["stats"]
            f.write(f"- {n}: mean {s['mean_mm']} p95 {s['p95_mm']} max {s['max_mm']} mm, IoU {s['iou']}, within {res['tol_mm']} mm {s['within_tol_pct']} %\n")
        f.write("\nRanked fixes:\n" + "\n".join(res["fix_list"] or ["none: model within tolerance in every view"]) + "\n")


def draw_lines(res, bundle_dir, out_dir):
    Image, ImageDraw, _ = _pil()
    b = load_bundle(bundle_dir)
    draw = json.load(open(os.path.join(out_dir, "lines_draw.json"), encoding="utf-8"))
    for n, v in res["views"].items():
        dr = draw[n]
        if n == "persp":
            im = Image.open(b["persp_image"]).convert("RGB")
            k, ox, oy = 1, 0, 0
        else:
            vc = b["pv"][n]
            x0, y0, x1, y1 = vc.roi
            base = Image.open(b["views"][n]["image"]).convert("RGB").crop((x0, y0, x1, y1))
            arr = (np.asarray(base).astype(np.float32) * 0.5 + 127).astype(np.uint8)
            k, ox, oy = max(1, min(3, int(900 // max(base.size)))), x0, y0
            im = Image.fromarray(arr).resize((base.size[0] * k, base.size[1] * k), Image.NEAREST)
        d = ImageDraw.Draw(im)
        for ln in dr["src"]:
            d.line([((x - ox) * k, (y - oy) * k) for x, y in ln], fill=(230, 40, 40), width=2)
        for run in dr["back"]:
            for x, y in run:
                d.ellipse([(x - ox) * k - 2, (y - oy) * k - 2, (x - ox) * k + 2, (y - oy) * k + 2], outline=(20, 150, 60))
        d.text((6, 4), f"{n}: {v['lines']} src lines (red), {v['curves']} curves (green = re-projected 3D), hit {v['hit_pct']} %", fill=(0, 0, 0), font=_font(15))
        v["check_png"] = os.path.join(out_dir, f"{n}_lines.png")
        im.save(v["check_png"])


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=["hull", "lines", "contours", "texproj"])
    ap.add_argument("--views", nargs="*", help="front=f.png side=s.png ... : builds the pack with ref_intake")
    ap.add_argument("--shaded", nargs="*")
    ap.add_argument("--known-dim", nargs="*")
    ap.add_argument("--pack", help="existing pack dir (ref_pack.json)")
    ap.add_argument("--use", help="comma list of pack views to use")
    ap.add_argument("--blend", help="model .blend (opened by the headless Blender, read only)")
    ap.add_argument("--objects", nargs="*")
    ap.add_argument("--out", required=True)
    ap.add_argument("--res", type=int, default=128)
    ap.add_argument("--smooth", type=int, default=1)
    ap.add_argument("--truth", help="ref.blend:Object for the hull chamfer")
    ap.add_argument("--anchor", default="bbox", choices=["bbox", "world"])
    ap.add_argument("--origin", help="x,y,z mm world position of the ref frame origin")
    ap.add_argument("--angle", type=float, default=35.0)
    ap.add_argument("--stride", type=int, default=3)
    ap.add_argument("--tol-mm", type=float, default=2.0)
    ap.add_argument("--source", default="seams", choices=["seams", "edges", "png"])
    ap.add_argument("--lines", nargs="*", help="view=lines.png (source png)")
    ap.add_argument("--step-mm", type=float, default=4.0)
    ap.add_argument("--camera")
    ap.add_argument("--image")
    ap.add_argument("--lines-img")
    ap.add_argument("--bundle", help=argparse.SUPPRESS)
    return ap


def run_inside(a):
    org = [float(x) for x in a.origin.split(",")] if a.origin else None
    if a.mode == "hull":
        return hull(a.bundle, a.out, res=a.res, views=a.use, smooth=a.smooth, truth=a.truth)
    if a.mode == "contours":
        return contours(a.bundle, a.objects or [], a.out, anchor=a.anchor, origin_mm=org, angle=a.angle, stride=a.stride, tol_mm=a.tol_mm, views=a.use)
    return lines(a.bundle, a.objects or [], a.out, anchor=a.anchor, origin_mm=org, views=a.use, step_mm=a.step_mm, camera=a.camera)


def summary(r):
    if r["mode"] == "hull":
        s = f"hull: IoU {r['iou']} (min {r['iou_min']}), mesh {r['mesh']['tris']} tris closed={r['mesh']['closed']}, pitch {r['voxel_pitch_mm']} mm, {r['blend']}"
        return s + (f"\n  chamfer vs truth: {r['chamfer_vs_truth']}" if r.get("chamfer_vs_truth") else "") + f"\n  note: {r['note']}"
    if r["mode"] == "contours":
        L = [f"contours: mean {r['mean_mm']} mm, max {r['max_mm']} mm"]
        for n, v in r["views"].items():
            s = v["stats"]
            L.append(f"  {n}: mean {s['mean_mm']} p95 {s['p95_mm']} max {s['max_mm']} IoU {s['iou']}  edges matched {s.get('edge_matched_pct')} %  {v['overlay']}")
        return "\n".join(L + ["fix list:"] + ["  " + x for x in (r["fix_list"] or ["none: within tolerance"])])
    L = [f"lines: {r['blend']}"]
    for n, v in r["views"].items():
        L.append(f"  {n}: {v['lines']} lines -> {v['curves']} curves, hit {v['hit_pct']} %, {v.get('check_png')}")
    return "\n".join(L)


def main(argv=None):
    ap = build_parser()
    if _has_bpy():
        a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
        print("RPJSON" + json.dumps(run_inside(a)))
        return 0
    a = ap.parse_args(argv)
    if a.mode == "texproj":
        raise SystemExit("texproj is not implemented (optional): use cam_match.py camera + Blender project-from-view")
    t0 = time.perf_counter()
    a.out = os.path.abspath(a.out)
    os.makedirs(a.out, exist_ok=True)
    import ref_intake as ri
    if a.views and not a.pack:
        ri.build_pack(ri.kv_list(a.views), os.path.join(a.out, "pack"), known=ri.parse_known(a.known_dim), shaded=ri.kv_list(a.shaded))
        pack = ri.load_pack(os.path.join(a.out, "pack"))
    elif a.pack:
        pack = ri.load_pack(a.pack)
    elif a.camera and a.image:
        pack = {"views": {}, "ppmm": 1.0, "build_inputs": {}, "_dir": "."}      # perspective only: no ortho pack needed
    else:
        raise SystemExit("give --views (build a pack) or --pack dir")
    bdir = os.path.join(a.out, "bundle")
    lp = ri.kv_list(a.lines) if a.lines else None
    make_bundle(pack, bdir, a.source, lp, a.image if a.camera else None, a.lines_img, a.use.split(",") if a.use else None)
    t1 = time.perf_counter()
    exe = os.environ.get("BLENDER_EXE") or (BLENDER_DEFAULT if os.path.exists(BLENDER_DEFAULT) else shutil.which("blender"))
    if not exe:
        raise SystemExit("Blender not found: set BLENDER_EXE")
    fw = ["--bundle", bdir, "--out", a.out, "--res", str(a.res), "--smooth", str(a.smooth), "--anchor", a.anchor, "--angle", str(a.angle), "--stride", str(a.stride),
          "--tol-mm", str(a.tol_mm), "--step-mm", str(a.step_mm)]
    a.out = os.path.abspath(a.out)
    fw[fw.index("--out") + 1] = a.out
    if a.truth:
        tb, tn = a.truth.rsplit(":", 1)
        a.truth = os.path.abspath(tb) + ":" + tn
    if a.camera:
        a.camera = os.path.abspath(a.camera)
    if a.blend:
        a.blend = os.path.abspath(a.blend)
    for flag, val in (("--origin", a.origin), ("--use", a.use), ("--truth", a.truth), ("--camera", a.camera)):
        if val:
            fw += [flag, val]
    if a.objects:
        fw += ["--objects"] + a.objects
    cmd = [exe, "-b"] + ([a.blend] if a.blend else []) + ["--factory-startup", "-P", os.path.abspath(__file__), "--", a.mode] + fw
    p = subprocess.run(cmd, capture_output=True, text=True)
    line = next((ln for ln in p.stdout.splitlines() if ln.startswith("RPJSON")), None)
    if p.returncode or not line:
        sys.stderr.write(p.stdout[-2500:] + p.stderr[-2500:])
        return 1
    r = json.loads(line[6:])
    t2 = time.perf_counter()
    if r["mode"] == "contours":
        draw_contours(r, bdir, a.out)
    elif r["mode"] == "lines":
        draw_lines(r, bdir, a.out)
    r["timings_s"]["prepare"] = round(t1 - t0, 2)
    r["timings_s"]["blender"] = round(t2 - t1, 2)
    r["timings_s"]["cli_total"] = round(time.perf_counter() - t0, 2)
    with open(os.path.join(a.out, "result.json"), "w", encoding="utf-8") as f:
        json.dump(r, f, indent=1)
    print(summary(r))
    print("timings_s:", json.dumps(r["timings_s"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
