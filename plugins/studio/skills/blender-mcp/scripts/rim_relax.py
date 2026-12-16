"""rim_relax.py - find sharp rims/steps on a High where the INPUT shading shows a smooth surface, relax them (pre-fit step).

Why: shade_refine cannot remove a step that already exists in the base High (it only nudges depth to match shading, and a steep
wall carries a huge slope that --slope_max drops from the fit). Such steps are modelling debris: the input is smooth there.
Detector (any head, no constants about the model): cast the High's depth along the view, slope s = |grad D| (m/m) per pixel;
the input's luma gradient g = |grad L| (per pixel, max over a small window). Rim pixel = s > slope_hi AND g < luma_lo AND not at the
silhouette. Vertices that project onto the dilated mask (and lie on the visible surface) get a weight (blurred mask); Taubin
smoothing (lambda|mu, volume-keeping) runs only through that weight, then the High is X-symmetrized (optional).
Features the input really has (brow ridge, sockets) have luma gradient and are left alone.

Usage (headless):
  blender -b --factory-startup --python rim_relax.py -- --blend high.blend --obj High --ref front_shaded.png --dims dims.json \
      --out relaxed.blend [--slope_hi 2.5] [--luma_lo 0.03] [--dilate 4] [--iters 40] [--png mask.png] [--sym 1]
MCP/headless: import rim_relax; rim_relax.run(obj="High", ref=..., dims=...)
"""
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(__file__))
import shade_refine as sr  # noqa: E402


def _maxfilt(a, n):
    for _ in range(int(n)):
        p = np.pad(a, 1, mode="edge")
        a = np.maximum.reduce([p[1:-1, 1:-1], p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]])
    return a


def _minfilt(a, n):
    return ~_maxfilt(~a, n)


def _keep_big(m, keep_frac):
    """Keep only 8-connected components of m with >= keep_frac * (largest component) pixels: a real seam is one long connected line,
    cheek/ear/mouth detections are small blobs."""
    if keep_frac <= 0 or not m.any():
        return m
    lab = np.zeros(m.shape, np.int32)
    sizes = []
    H, W = m.shape
    for y0, x0 in zip(*np.where(m)):
        if lab[y0, x0]:
            continue
        sizes.append(0)
        n = len(sizes)
        lab[y0, x0] = n
        st = [(y0, x0)]
        while st:
            y, x = st.pop()
            sizes[-1] += 1
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < H and 0 <= xx < W and m[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = n
                        st.append((yy, xx))
    keep = [i + 1 for i, sz in enumerate(sizes) if sz >= keep_frac * max(sizes)]
    return np.isin(lab, keep)


def find_rims(ob, ref, dims, view="front", res=384, slope_hi=2.5, luma_lo=0.03, dilate=4, win=2, return_maps=False, keep_frac=0.5):
    dd = json.load(open(dims))
    ov = dd["orthographic_views"]
    extent, center = ov["extent_m"], dd["bbox_center"]
    d, r, u = sr._basis({"front": (0, 1, 0), "side": (-1, 0, 0)}[view], (0, 0, 1))
    deps = bpy.context.evaluated_depsgraph_get()
    me = ob.evaluated_get(deps).to_mesh()
    mw = np.array(ob.matrix_world)
    nv = len(me.vertices)
    co = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get("co", co)
    V = co.reshape(nv, 3).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tri)
    bvh = BVHTree.FromPolygons(V.tolist(), tri.reshape(-1, 3).tolist())
    D, mask = sr._cast(bvh, center, d, r, u, extent, res)
    h = extent / res
    Lraw, _ = sr._load_luma(ref)
    k = Lraw.shape[1] // res
    T = sr._down(Lraw, k) / 0.957
    Du, Dv = sr._grads(np.where(mask, D, 0.0), h)
    s = np.sqrt(Du * Du + Dv * Dv)
    Tu, Tv = sr._grads(T, 1.0)
    g = np.sqrt(Tu * Tu + Tv * Tv)
    for _ in range(win):                 # input smooth in a window, not only at the pixel
        g = sr._maxfilt(g, 1) if hasattr(sr, "_maxfilt") else _maxfilt(g, 1)
    inner = _minfilt(mask, 4)            # away from the silhouette
    rim = (s > slope_hi) & (g < luma_lo) & inner
    rim = _keep_big(rim, keep_frac)
    rim_d = _maxfilt(rim, dilate)
    w_img = sr._blur(rim_d.astype(np.float64), max(2, dilate))
    # vertex weights: project, take the pixel weight where the vertex lies on the visible surface (|depth diff| < 3 h)
    rel = V - np.array(center)
    ui = ((rel @ r) / extent + 0.5) * res
    vi = (0.5 - (rel @ u) / extent) * res
    ii, jj = np.clip(ui.astype(int), 0, res - 1), np.clip(vi.astype(int), 0, res - 1)
    tv = rel @ d
    # the wall of a step is hidden from the view: accept vertices from the near surface down to the deepest neighbour surface
    # (a step of 33 mm projects its whole wall onto the rim pixels); the far side of the head stays out (it is deeper still)
    Dmax = _maxfilt(np.where(mask, D, -1e9), dilate)
    Dmin = -_maxfilt(np.where(mask, -D, -1e9), 1)       # pixel quantisation: the plate-edge vertex can sit one pixel in front of the pixel's hit
    vis = mask[jj, ii] & (tv >= Dmin[jj, ii] - 3 * h) & (tv <= Dmax[jj, ii] + 3 * h)
    w = np.where(vis, w_img[jj, ii], 0.0)
    ev = ob.evaluated_get(deps)
    ev.to_mesh_clear()
    near = mask[jj, ii] & (tv <= D[jj, ii] + 2 * h)      # on the surface the camera sees (not the hidden sheets / wall)
    out = {"aux": {"u": rel @ r, "v": rel @ u, "t": tv, "near": near, "d": d},"rim_px": int(rim.sum()), "rim_frac_of_mask": round(float(rim.sum() / max(mask.sum(), 1)), 4), "verts_weighted": int((w > 0.05).sum())}
    if return_maps:
        out["maps"] = {"depth": D, "mask": mask, "slope": s, "luma_grad": g, "rim": rim, "w_img": w_img, "T": T}
    return w, out


def taubin(ob, w, iters=40, lam=0.6, mu=-0.64):  # mu=0: plain Laplacian (a step is low-frequency; Taubin passes it)
    """Weighted Taubin smoothing of the vertex positions (world-agnostic: local coords)."""
    me = ob.data
    nv = len(me.vertices)
    ed = np.empty(len(me.edges) * 2, np.int32)
    me.edges.foreach_get("vertices", ed)
    a, b = ed[0::2], ed[1::2]
    deg = np.bincount(np.concatenate([a, b]), minlength=nv).astype(np.float64)
    deg[deg == 0] = 1
    co = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get("co", co)
    P = co.reshape(nv, 3).astype(np.float64)
    P0 = P.copy()
    for it in range(int(iters)):
        f = lam if (it % 2 == 0 or mu == 0) else mu
        S = np.zeros_like(P)
        np.add.at(S, a, P[b])
        np.add.at(S, b, P[a])
        P = P + (f * w)[:, None] * (S / deg[:, None] - P)
    me.vertices.foreach_set("co", P.astype(np.float32).ravel())
    me.update()
    return float(np.abs(P - P0).max()), float(np.abs(P - P0)[w > 0.05].mean()) if (w > 0.05).any() else 0.0


def ramp(ob, w, aux, sigma=0.005, max_move=0.040):
    """Replace a step by a ramp: every window vertex (visible surface, step wall, hidden sheets under the wall) gets the Gaussian-weighted
    mean depth (along the view) of the VISIBLE vertices around it in the image plane; the move is scaled by the band weight w.
    A plain Laplacian cannot do this: the wall of a step is already 'smooth' for it (its neighbours are on the wall)."""
    from mathutils.kdtree import KDTree
    idx = np.where(w > 0.02)[0]
    part = idx[aux["near"][idx]]
    kd = KDTree(len(part))
    for k, i in enumerate(part):
        kd.insert((aux["u"][i], aux["v"][i], 0.0), k)
    kd.balance()
    tp = aux["t"][part]
    new_t = np.empty(len(idx))
    for n, i in enumerate(idx):
        sw, st = 0.0, 0.0
        for _, k, dist in kd.find_range((aux["u"][i], aux["v"][i], 0.0), 2.5 * sigma):
            g = np.exp(-0.5 * (dist / sigma) ** 2)
            sw += g
            st += g * tp[k]
        new_t[n] = st / sw if sw > 0 else aux["t"][i]
    dt = np.zeros(len(w))
    dt[idx] = np.clip(w[idx] * (new_t - aux["t"][idx]), -max_move, max_move)
    mw = np.array(ob.matrix_world)
    inv3 = np.linalg.inv(mw[:3, :3])
    me = ob.data
    nv = len(me.vertices)
    co = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get("co", co)
    P = co.reshape(nv, 3).astype(np.float64)
    P = P + dt[:, None] * (inv3 @ aux["d"])[None, :]
    me.vertices.foreach_set("co", P.astype(np.float32).ravel())
    me.update()
    return float(np.abs(dt).max()), int((np.abs(dt) > 1e-4).sum())


def run(obj="High", ref=None, dims=None, view="front", slope_hi=2.5, luma_lo=0.03, dilate=12, iters=0, sym=True, png=None, lam=0.5, mu=0.0, sigma_mm=6.0, keep_frac=0.5, max_move_mm=40.0, **_):
    ob = bpy.data.objects[obj] if isinstance(obj, str) else obj
    w, rep = find_rims(ob, ref, dims, view, slope_hi=slope_hi, luma_lo=luma_lo, dilate=dilate, return_maps=bool(png), keep_frac=keep_frac)
    maps = rep.pop("maps", None)
    aux = rep.pop("aux")
    if png and maps is not None:
        rgb = np.stack([np.clip(maps["T"], 0, 1)] * 3, -1)
        band = (maps["w_img"] > 0.05) & ~maps["rim"]
        rgb[band] = rgb[band] * 0.6 + np.array([0, 0.4, 0])
        rgb[maps["rim"]] = [1, 0, 0]
        n = rgb.shape[0]
        rgba = np.concatenate([rgb, np.ones((n, n, 1))], -1)[::-1]
        im = bpy.data.images.new("rr_mask", n, n, alpha=False)
        im.pixels.foreach_set(rgba.astype(np.float32).ravel())
        im.filepath_raw = png
        im.file_format = "PNG"
        im.save()
        bpy.data.images.remove(im)
    mx, nmoved = ramp(ob, w, aux, sigma_mm / 1000.0, max_move_mm / 1000.0)
    rep.update({"max_move_mm": round(mx * 1000, 2), "verts_moved": nmoved})
    if iters:                                # optional light Laplacian polish of the band afterwards
        taubin(ob, w, iters, lam, mu)
    if sym:
        sr.symmetrize(ob)
        rep["asym"] = sr.asymmetry(ob)
    return rep


def main():
    a = sys.argv[sys.argv.index("--") + 1:]
    kw = {a[i][2:]: a[i + 1] for i in range(0, len(a), 2)}
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _live_guard as lg
    lg.open_blend(kw["blend"])  # headless only
    rep = run(obj=kw.get("obj", "High"), ref=kw["ref"], dims=kw["dims"], slope_hi=float(kw.get("slope_hi", 2.5)), luma_lo=float(kw.get("luma_lo", 0.03)),
              dilate=int(kw.get("dilate", 12)), iters=int(kw.get("iters", 0)), sigma_mm=float(kw.get("sigma_mm", 6.0)), lam=float(kw.get("lam", 0.5)), mu=float(kw.get("mu", 0.0)), sym=kw.get("sym", "1") == "1", png=kw.get("png"),
              keep_frac=float(kw.get("keep_frac", 0.5)), max_move_mm=float(kw.get("max_move_mm", 40.0)))
    print("RIM_RELAX", json.dumps(rep))
    if "out" in kw:
        lg.save_copy(kw["out"])


if __name__ == "__main__":
    main()
