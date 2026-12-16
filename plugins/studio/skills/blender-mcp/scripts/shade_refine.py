"""shade_refine.py - carve face relief from a SHADED reference by shape-from-shading (works for any head).

Why: brushes (face_features.py) put features where a helper guesses; a shaded ortho/perspective-free ref already encodes the
surface normal of every pixel (Lambert + known-ish key light). This tool renders the High's depth along the view, then
optimises a per-pixel depth correction so that the shading of the corrected surface matches the reference pixel by pixel
(Adam on delta-depth, analytic gradient, smoothness + low-frequency anchor so proportions from the silhouette fit stay),
and moves the High's vertices by the correction. Relief that the sculpt missed (socket lips, brow ridge, nostrils, mouth
line, ear rims) appears where the ref has it, at the ref's own position and size.

Needs: a High that already has the right proportions (silhouette_fit) and is dense enough (vertex spacing <= ~2 mm for a 3 mm
feature; subdivide first otherwise: `subdivide=1`). Front view = framing of dims.json `orthographic_views` (square image,
centred on bbox_center, extent_m across). Other views: pass `direction`, `up`, `extent`, `center` explicitly.

Light: estimated by regression `shade = a + n.l` on the High's own normals (no need to know the ref's light); pass
`light=(x,y,z)` (world, towards the light) to override. Lambert only: the ref must be a diffuse shaded render (not AO-baked).

Usage (headless):
  blender -b --factory-startup --python shade_refine.py -- --blend high.blend --obj High --ref front_shaded.png \
      --dims dims.json [--iters 400] [--lam 0.02] [--subdivide 0] [--out refined.blend] [--report r.json] \
      [--views front,threequarter,front] [--tblur N] [--hf_max M] [--sym 1] [--slope_max S]
Flags: --views comma list (ref path may contain {view}); --tblur N low-passes the target N times (low-poly refs: facets -> cracks);
  --hf_max M caps the fine (crease) part of the relief in metres; --sym 1 X-symmetrizes moves and the result (world x=0);
  --slope_max S excludes (and dilates 2 px) pixels where the High's own depth slope |grad D| > S from the fit (default 0 = off): steep
  walls / the rim where the face plate turns away carry no usable shading; fitting them makes seams, nicks and diagonal wedge ridges
  (bench Suzanne: forehead rim and glabella); --relief_max, --anchor, --res as in run().
Live / import: run(obj="High", ref="front_shaded.png", dims="dims.json", ...) -> dict (before/after shading RMSE + correlation).
Multi views: call run() once per view (front first, then others with explicit framing); each call moves vertices a little.
"""
import json
import math
import os
import sys

import numpy as np

try:
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
except ImportError:  # pragma: no cover
    bpy = None


def _basis(direction, up):
    d = np.array(direction, float)
    d /= np.linalg.norm(d)
    r = np.cross(d, up)
    r /= np.linalg.norm(r)
    u = np.cross(r, d)
    return d, r, u


def _load_luma(path):
    img = bpy.data.images.load(path, check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    W, H = img.size
    a = np.array(img.pixels[:], np.float32).reshape(H, W, img.channels)
    bpy.data.images.remove(img)
    return a[::-1, :, :3].mean(2), a[::-1, :, 3] if a.shape[2] == 4 else np.ones((H, W), np.float32)


def _down(a, k):
    H, W = a.shape
    return a.reshape(H // k, k, W // k, k).mean((1, 3))


def _blur(a, n=1):
    for _ in range(n):
        p = np.pad(a, 1, mode="edge")
        a = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] + 4 * a) / 8.0
    return a


def _grads(D, h):
    Du = (np.roll(D, -1, 1) - np.roll(D, 1, 1)) / (2 * h)
    Dv = (np.roll(D, 1, 0) - np.roll(D, -1, 0)) / (2 * h)       # rows count downwards: v up = row - 1
    return Du, Dv


def _shade(D, h, lr, lu, ld, a, b):
    Du, Dv = _grads(D, h)
    q = Du * lr + Dv * lu - ld
    m = np.sqrt(Du * Du + Dv * Dv + 1.0)
    return a + b * np.clip(q / m, 0, None), Du, Dv, q, m


def _cast(bvh, center, d, r, u, extent, N):
    """Depth map t (distance along d from the plane through `center`, +inf-free) and hit face index, mask."""
    D0 = extent * 6.0
    o = Vector(center) - Vector(d) * D0
    dv = Vector(d)
    rr, uu = Vector(r), Vector(u)
    t = np.zeros((N, N), np.float64)
    mask = np.zeros((N, N), bool)
    ray = bvh.ray_cast
    for j in range(N):
        v = (0.5 - (j + 0.5) / N) * extent
        for i in range(N):
            p, _, k, dist = ray(o + rr * (((i + 0.5) / N - 0.5) * extent) + uu * v, dv, D0 * 2.0)
            if p is not None:
                mask[j, i] = True
                t[j, i] = dist - D0
    return t, mask


def asymmetry(obj="High"):
    """Mean / p95 / max |distance| (m) of each vertex's X-mirror (world x -> -x about x=0) to the surface vertices (nearest vertex)."""
    from mathutils.kdtree import KDTree
    ob = bpy.data.objects[obj] if isinstance(obj, str) else obj
    mw = ob.matrix_world
    P = np.array([tuple(mw @ v.co) for v in ob.data.vertices])
    kd = KDTree(len(P))
    for i, p in enumerate(P):
        kd.insert(p, i)
    kd.balance()
    dd = np.array([kd.find((-p[0], p[1], p[2]))[2] for p in P])
    return {"mean_mm": round(float(dd.mean()) * 1000, 3), "p95_mm": round(float(np.percentile(dd, 95)) * 1000, 3), "max_mm": round(float(dd.max()) * 1000, 3)}


def symmetrize(obj="High", strength=1.0):
    """Make the mesh X-symmetric (world x=0) by pulling each vertex to the mean of itself and the nearest vertex to its mirror.
    bpy.ops.mesh.symmetrize needs mirrored topology; a voxel/sculpted High has none, so this is the point-cloud form of it."""
    from mathutils.kdtree import KDTree
    ob = bpy.data.objects[obj] if isinstance(obj, str) else obj
    mw = np.array(ob.matrix_world)
    nv = len(ob.data.vertices)
    co = np.empty(nv * 3, np.float32)
    ob.data.vertices.foreach_get("co", co)
    P = co.reshape(nv, 3).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]
    kd = KDTree(nv)
    for i, p in enumerate(P):
        kd.insert(p, i)
    kd.balance()
    j = np.array([kd.find((-p[0], p[1], p[2]))[1] for p in P])
    Q = P[j] * np.array([-1.0, 1.0, 1.0])
    Pn = P + strength * 0.5 * (Q - P)
    inv = np.linalg.inv(mw)
    ob.data.vertices.foreach_set("co", (Pn @ inv[:3, :3].T + inv[:3, 3]).astype(np.float32).ravel())
    ob.data.update()


def run(obj="High", ref=None, dims=None, view="front", direction=None, up=(0, 0, 1), extent=None, center=None,
        res=384, iters=400, lam=3.0, anchor=0.1, light=None, subdivide=0, relief_max=0.012, taper=0.35, tblur=0, hf_max=0.0, sym=False, slope_max=0.0, **_):
    """Refine `obj` (mesh object name or object) so its shading along `view` matches `ref`. Returns a report dict."""
    ob = bpy.data.objects[obj] if isinstance(obj, str) else obj
    dd = json.load(open(dims)) if dims else {}
    ov = dd.get("orthographic_views", {})
    if direction is None:
        direction = {"front": (0, 1, 0), "side": (-1, 0, 0), "top": (0, 0, -1),
                     "threequarter": (-0.75, 1.0, -0.7)}.get(view, (0, 1, 0))     # 3/4: camera at +X -Y +Z, as in dims.json
        if view == "top":
            up = (0, 1, 0)
    fit_extent, fit_iou = extent is None and view not in ("front", "side", "top"), None
    if extent is None:
        extent = ov.get("extent_m", float(np.linalg.norm(ob.dimensions)) * 1.1) if not fit_extent else float(np.linalg.norm(ob.dimensions)) * 1.1
    if center is None:
        center = dd.get("bbox_center")
        if center is None:
            bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
            center = [(min(p[k] for p in bb) + max(p[k] for p in bb)) / 2 for k in range(3)]
    d, r, u = _basis(direction, up)
    if subdivide:
        for _ in range(int(subdivide)):
            md = ob.modifiers.new("sr_sub", "SUBSURF")
            md.levels = md.render_levels = 1
            md.subdivision_type = "SIMPLE"
            bpy.context.view_layer.objects.active = ob
            bpy.ops.object.modifier_apply(modifier=md.name)
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    mw = np.array(ob.matrix_world)
    nv = len(me.vertices)
    co = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get("co", co)
    V = co.reshape(nv, 3).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tri)
    tri = tri.reshape(-1, 3)
    ev.to_mesh_clear()
    bvh = BVHTree.FromPolygons(V.tolist(), tri.tolist())

    N = int(res)
    Lraw, alpha = _load_luma(ref)
    k = Lraw.shape[1] // N
    T = _down(Lraw, k) / 0.957 if k >= 1 else Lraw          # art_bench shading writes rgb = s*(.92,.95,1): luma = .957 s
    T = np.clip(T, 0, 1)
    if tblur:        # low-poly refs: shading steps at facet edges get sculpted as cracks; low-pass the target (not across the background)
        Ta = _down(alpha, k) if k >= 1 else alpha
        for _ in range(int(tblur)):
            T = np.where(Ta > 0.5, _blur(T, 1), T)
    if fit_extent:                                           # unknown framing (3/4 view): pick the extent whose silhouette matches the ref's
        n2 = 96
        rm = _down(Lraw, Lraw.shape[1] // n2)
        refm = np.abs(rm - float(Lraw[0, 0])) > 0.004                  # background = the corner colour
        best_e, best_i = extent, -1.0
        for e in extent * np.linspace(0.8, 1.25, 19):
            m2 = _cast(bvh, center, d, r, u, e, n2)[1]
            iou = float((m2 & refm).sum() / max((m2 | refm).sum(), 1))
            if iou > best_i:
                best_e, best_i = float(e), iou
        extent = best_e
        fit_iou = round(best_i, 4)
    h = extent / N
    t0, mask = _cast(bvh, center, d, r, u, extent, N)
    # fill outside the mask with the nearest valid depth (keeps gradients finite)
    tf = t0.copy()
    fill = np.where(mask, t0, 0.0)
    wgt = mask.astype(float)
    for _ in range(24):
        fs, ws = _blur(fill * 1.0, 1) * 1.0, _blur(wgt, 1)
        fill = np.where(mask, t0, fs / np.maximum(ws, 1e-9) * (ws > 0))
        wgt = np.where(mask, 1.0, (ws > 0).astype(float))
    tf = np.where(mask, t0, fill)
    ref_bg = np.abs(_down(Lraw, k) - float(Lraw[0, 0])) < 0.004     # flat background colour of the renders
    M = mask & ~ref_bg
    Me = M.copy()
    for _ in range(3):                                          # silhouette ring stays fixed
        Me = Me & np.roll(Me, 1, 0) & np.roll(Me, -1, 0) & np.roll(Me, 1, 1) & np.roll(Me, -1, 1)

    if slope_max > 0:        # steep walls / grazing rims of the High: no usable shading there, keep the fit off them
        Gu, Gv = _grads(_blur(tf, 1), h)
        st = np.sqrt(Gu * Gu + Gv * Gv) > slope_max
        for _ in range(2):
            st = st | np.roll(st, 1, 0) | np.roll(st, -1, 0) | np.roll(st, 1, 1) | np.roll(st, -1, 1)
        Me = Me & ~st

    # light: shade = a + n.l (l = vector, b = |l|), on the High's own smoothed normals
    lr0, lu0, ld0 = (None,) * 3
    if light is not None:
        Lw = np.array(light, float) / np.linalg.norm(light)
        a, b = 0.18, 0.82
    else:
        Ds = _blur(tf, 2)
        Du, Dv = _grads(Ds, h)
        Nn = np.stack([Du, Dv, -np.ones_like(Du)], -1) / np.sqrt(Du * Du + Dv * Dv + 1)[..., None]   # (r,u,d) frame
        sel = Me & (T > 0.2) & (T < 0.95)
        A = np.concatenate([Nn[sel], np.ones((sel.sum(), 1))], 1)
        sol = np.linalg.lstsq(A, T[sel], rcond=None)[0]
        # linear fit ignores the clamp max(n.l, 0): refine the direction by maximising corr(clip(n.l), shade) on a direction grid
        rng = np.random.default_rng(0)
        sub = rng.choice(sel.sum(), min(6000, int(sel.sum())), replace=False)
        Ns, Ts = Nn[sel][sub], T[sel][sub]
        cand = np.concatenate([(sol[:3] / np.linalg.norm(sol[:3]))[None], rng.normal(size=(3000, 3))])
        cand = cand / np.linalg.norm(cand, axis=1, keepdims=True)
        cand = cand[cand[:, 2] < 0]                                     # light on the camera side (-d)
        cs = [np.corrcoef(np.clip(Ns @ c, 0, None), Ts)[0, 1] if np.clip(Ns @ c, 0, None).std() > 1e-9 else -1 for c in cand]
        best = cand[int(np.nanargmax(cs))]
        for sc in (0.15, 0.05, 0.02):
            tr = best + rng.normal(size=(300, 3)) * sc
            tr /= np.linalg.norm(tr, axis=1, keepdims=True)
            cs2 = [np.corrcoef(np.clip(Ns @ c, 0, None), Ts)[0, 1] if np.clip(Ns @ c, 0, None).std() > 1e-9 else -1 for c in tr]
            if max(cs2) > max(cs):
                best, cs = tr[int(np.nanargmax(cs2))], cs2
        lr0, lu0, ld0 = best
        ab = np.linalg.lstsq(np.stack([np.ones(len(Ts)), np.clip(Ns @ best, 0, None)], 1), Ts, rcond=None)[0]
        a, b = float(ab[0]), float(ab[1])
        Lw = lr0 * r + lu0 * u + ld0 * d
    lr, lu, ld = float(Lw @ r), float(Lw @ u), float(Lw @ d)

    D0m = tf.copy()
    Dm = tf.copy()
    S0 = _shade(Dm, h, lr, lu, ld, a, b)[0]
    rm0 = float(np.sqrt(((S0 - T)[Me] ** 2).mean()))
    c0 = float(np.corrcoef(S0[Me], T[Me])[0, 1])
    delta = np.zeros_like(Dm)
    mom = np.zeros_like(Dm)
    vel = np.zeros_like(Dm)
    lr_ = 0.00003 * extent / 0.3
    for it in range(int(iters)):
        D = D0m + delta
        S, Du, Dv, q, m = _shade(D, h, lr, lu, ld, a, b)
        g = 2 * (S - T) * Me * (q > 0)
        gu = g * b * (lr / m - q * Du / m ** 3)
        gv = g * b * (lu / m - q * Dv / m ** 3)
        gD = (np.roll(gu, 1, 1) - np.roll(gu, -1, 1)) / (2 * h) + (np.roll(gv, -1, 0) - np.roll(gv, 1, 0)) / (2 * h)
        # regularisers: smooth delta (laplacian) + anchor of its low frequency (proportions stay)
        lap = (np.roll(delta, 1, 0) + np.roll(delta, -1, 0) + np.roll(delta, 1, 1) + np.roll(delta, -1, 1) - 4 * delta)
        gD = gD - lam * lap / h + anchor * lam * _blur(delta, 6) / h
        gD *= Me
        mom = 0.9 * mom + 0.1 * gD
        vel = 0.999 * vel + 0.001 * gD * gD
        mh, vh = mom / (1 - 0.9 ** (it + 1)), vel / (1 - 0.999 ** (it + 1))
        delta -= lr_ * mh / (np.sqrt(vh) + 1e-12)
        if hf_max > 0:   # cap the fine (crease) part of the relief, keep the low-frequency form
            ls = _blur(delta, 3)
            delta = ls + np.clip(delta - ls, -hf_max, hf_max)
        np.clip(delta, -relief_max, relief_max, out=delta)
        delta *= Me
    S1 = _shade(D0m + delta, h, lr, lu, ld, a, b)[0]
    rm1 = float(np.sqrt(((S1 - T)[Me] ** 2).mean()))
    c1 = float(np.corrcoef(S1[Me], T[Me])[0, 1])

    # apply to vertices: delta along the view direction, sampled bilinearly at the vertex pixel, tapered where the surface turns away
    rel = V - np.array(center)
    pu, pv = rel @ r, rel @ u
    fx = np.clip((pu / extent + 0.5) * N - 0.5, 0, N - 1.001)
    fy = np.clip((0.5 - pv / extent) * N - 0.5, 0, N - 1.001)
    x0, y0 = fx.astype(int), fy.astype(int)
    wx, wy = fx - x0, fy - y0
    dl = (delta[y0, x0] * (1 - wx) * (1 - wy) + delta[y0, x0 + 1] * wx * (1 - wy)
          + delta[y0 + 1, x0] * (1 - wx) * wy + delta[y0 + 1, x0 + 1] * wx * wy)
    vis = Me[y0, x0] & (np.abs((rel @ d) - (D0m[y0, x0])) < 4 * h + 0.002)     # only the visible (front) shell
    fa = np.zeros(nv)
    # weight by how frontal the vertex normal is (computed from the depth map slope at the vertex)
    Du0, Dv0 = _grads(D0m, h)
    slope = np.sqrt(Du0[y0, x0] ** 2 + Dv0[y0, x0] ** 2)
    fa = np.where(vis, np.clip(1.0 - slope / (1.0 / max(taper, 1e-3) * 1.0 + 1e-9) * 0.5, 0, 1), 0)
    mv = (dl * fa)[:, None] * d[None, :]
    if sym:      # X-symmetric relief: average each vertex's move with its mirror partner's mirrored move (works for any view)
        from mathutils.kdtree import KDTree
        kd = KDTree(nv)
        for i, p in enumerate(V):
            kd.insert(p, i)
        kd.balance()
        jm = np.array([kd.find((-p[0], p[1], p[2]))[1] for p in V])
        mv = 0.5 * (mv + mv[jm] * np.array([-1.0, 1.0, 1.0]))
    Vn = V + mv
    inv = np.linalg.inv(mw)
    loc = (Vn @ inv[:3, :3].T + inv[:3, 3]).astype(np.float32)
    ob.data.vertices.foreach_set("co", loc.ravel())
    ob.data.update()
    return {"view": view, "res": N, "extent_m": round(extent, 5), "frame_fit_iou": fit_iou, "light_fit": None if lr0 is None else [round(lr0, 3), round(lu0, 3), round(ld0, 3)],
            "light_ambient_gain": [round(a, 3), round(b, 3)], "rmse_before": round(rm0, 4), "rmse_after": round(rm1, 4),
            "corr_before": round(c0, 4), "corr_after": round(c1, 4), "delta_p99_mm": round(float(np.percentile(np.abs(delta[Me]), 99)) * 1000, 2),
            "verts_moved": int((np.abs(dl * fa) > 1e-5).sum()), "verts": nv}


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    kv = {}
    i = 0
    while i < len(a):
        kv[a[i].lstrip("-")] = a[i + 1]
        i += 2
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _live_guard as lg
    lg.open_blend(kv["blend"])  # headless only
    kw = {"obj": kv.get("obj", "High"), "dims": kv.get("dims")}
    for key, cast in (("iters", int), ("lam", float), ("subdivide", int), ("res", int), ("anchor", float), ("relief_max", float), ("tblur", int), ("hf_max", float), ("slope_max", float)):
        if key in kv:
            kw[key] = cast(kv[key])
    sym = kv.get("sym", "0") in ("1", "true", "True")
    kw["sym"] = sym
    print("ASYM_BEFORE " + json.dumps(asymmetry(kw["obj"])))
    rep = []
    for vw in kv.get("views", kv.get("view", "front")).split(","):      # e.g. front,threequarter,front ; --ref ".../{view}_shaded.png"
        rep.append(run(view=vw, ref=kv["ref"].replace("{view}", vw), **kw))
        print("SHADE_REFINE " + json.dumps(rep[-1]))
    if sym:
        symmetrize(kw["obj"])
    print("ASYM_AFTER " + json.dumps(asymmetry(kw["obj"])))
    if kv.get("report"):
        json.dump(rep, open(kv["report"], "w"), indent=1)
    if kv.get("out"):
        lg.save_copy(kv["out"])


if __name__ == "__main__":
    main()
