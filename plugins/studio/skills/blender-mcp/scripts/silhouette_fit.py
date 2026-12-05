"""Silhouette fit: nudge an EXISTING mesh so its PROPORTIONS match orthographic reference silhouettes, keeping interior detail.

A sculptor's "grab/move pass guided by the refs", headless and deterministic (numpy; no remesh, no new geometry, vertex count and
topology never change). Use it when features are right but proportions are off (muzzle too short, ears wrong extent, head too narrow)
and silhouette IoU stalls; hand-tuning SDF parameters per round is slower.
Per iteration, per view: ray-cast the model silhouette (ref_compare.Model), build exact signed distance fields (SDF) of the ref mask and
the model mask in the image plane, pick the model's RIM vertices for that view (projected within --band px of the model silhouette edge
and normal roughly perpendicular to the view), and move each toward the nearest ref boundary in the image plane (outward where the ref
is bigger = missing, inward where the model is extra). The in-plane vectors of all views are spread to nearby vertices by a smooth
compact kernel (normalised weighted average, per world axis, fading to 0 away from the rim) so interior features ride along instead of
being flattened; the radius is ADAPTIVE: per vertex it is min(--radius x diag, thin x local thickness) (thickness = inward ray hit,
min-filtered over the mesh rings), a pair uses the smaller radius, so thin parts (ears, fins, horns) are only dragged by their own rim.
The radius shrinks every iteration (--radius-decay: coarse to fine). The displacement FIELD (not positions) is Laplacian-smoothed over
mesh edges (--smooth), scaled by (1 - protect weight), mirrored (--symmetry), applied x --step, and the total move from the start is
capped by --max-move. Stops when mean IoU stops improving (step halves on a regression; the best state is restored).
Framing (where the ref image sits in the world) - one of:
  --framing dims.json   {"orthographic_views": {"extent_m": ..}, "bbox_center": [x,y,z]} or flat {"extent_m":..,"bbox_center":..}: each ref image is
                        square-centred on bbox_center, full image width = extent_m (the art_bench inputs). Needs absolute positions: best mode.
  --extent M [--center x,y,z]   same, given directly (center default 0,0,0)
  --dims x,y,z | --scale m_per_px   ref_compare scale mode (ref bbox anchored at base-centre, canvas fixed from the START model)
  (none)   ref_compare shape mode: ref bbox tight-fit to the model bbox (proportions only change in aspect; weakest)
Views/axes syntax is ref_compare's: --views front=f.png side=s.png top=t.png, --axes "front=-Y,side=+X,top=+Z" (defaults like ref_compare).
Objects must have no modifiers that change the vertex count (apply/disable them): the fit edits the BASE mesh vertices.
Result: per-iteration IoU per view + mean, applied max/mean move (m), before/after IoU, total move, before/after overlays + sheet in --out.
Limits: silhouettes only (no depth: a feature hidden inside every outline is not moved), rim vertices must exist where the ref needs
mass (a missing ear tip is pulled by the nearest rim; a whole absent part is not created), 2D EDT per view at --res px (default 256).
Usage:
  blender -b head.blend -P silhouette_fit.py -- --objects Head --views front=f.png side=s.png top=t.png --framing dims.json
      [--iterations 20 --step 0.6 --smooth 12--symmetry X --protect-group Eyes --max-move 0.04 --out out/fit --save fitted.blend]
  MCP: import silhouette_fit as sf; print(sf.run(objects=["Head"], views={"front": "f.png"}, framing="dims.json", out_dir="out/fit"))
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402
import ref_compare as rc  # noqa: E402


# ---------------------------------------------------------------- image helpers
def _pass(f):
    """min_k f[k,i] + (j-k)^2 along axis 0 (exact 1D squared-distance transform, chunked broadcast)."""
    H, W = f.shape
    k = np.arange(H, dtype=np.float64)
    out = np.empty_like(f)
    c = max(1, 3_000_000 // max(H * W, 1))
    for j0 in range(0, H, c):
        j = np.arange(j0, min(H, j0 + c), dtype=np.float64)
        out[j0:j0 + len(j)] = (f[None, :, :] + ((j[:, None] - k[None, :]) ** 2)[:, :, None]).min(axis=1)
    return out


def edt(feature):
    """Exact euclidean distance (px) from every pixel to the nearest True pixel of `feature`."""
    if not feature.any():
        return np.full(feature.shape, 1e4)
    f = np.where(feature, 0.0, 1e9)
    return np.sqrt(_pass(_pass(f).T).T)


def sdf(mask):
    """Signed distance (px), positive outside the mask, negative inside; zero crossing on the boundary."""
    return edt(mask) - edt(~mask)


def _blur3(a):
    p = np.pad(a, 1, mode="edge")
    H, W = a.shape
    return sum(p[dj:dj + H, di:di + W] for dj in range(3) for di in range(3)) / 9.0


def _bilin(img, fx, fy):
    H, W = img.shape
    x = np.clip(fx, 0, W - 1.000001)
    y = np.clip(fy, 0, H - 1.000001)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    tx, ty = x - x0, y - y0
    return (img[y0, x0] * (1 - tx) * (1 - ty) + img[y0, x0 + 1] * tx * (1 - ty)
            + img[y0 + 1, x0] * (1 - tx) * ty + img[y0 + 1, x0 + 1] * tx * ty)


# ---------------------------------------------------------------- framing / views
def _load_framing(framing, extent, center):
    fr = {}
    if framing:
        d = framing
        if isinstance(framing, str):
            with open(bpy.path.abspath(framing), "r", encoding="utf-8") as f:
                d = json.load(f)
        ov = d.get("orthographic_views", {})
        fr["extent_m"] = float(ov.get("extent_m", d.get("extent_m", 0.0)) or 0.0)
        c = d.get("bbox_center", d.get("center"))
        if c is not None:
            fr["center"] = [float(v) for v in c]
    if extent:
        fr["extent_m"] = float(extent)
    if center is not None:
        fr["center"] = rc._floats(center, 3, "center")
    if fr.get("extent_m", 0) > 0:
        fr.setdefault("center", [0.0, 0.0, 0.0])
        return fr
    return None


def _setup_views(views, amap, mod, framing, mode, dims, p_given, res, threshold):
    out = []
    for name, path in views.items():
        if name not in amap:
            raise ValueError(f"view {name!r} has no axis; pass axes='{name}=-Y'")
        side = amap[name]
        fr = rc.frame(side)
        px = rc.load_rgba(path)
        mask, how = rc.ref_mask(px, threshold)
        if not mask.any():
            raise ValueError(f"view {name}: reference mask is empty")
        H0, W0 = mask.shape
        if framing:
            ext = framing["extent_m"]
            c = np.array(framing["center"], float)
            W, H = int(res), max(1, round(res * H0 / W0))
            rcs = c @ fr[0] + ((np.arange(W) + 0.5) / W - 0.5) * ext
            ucs = c @ fr[1] + ((np.arange(H) + 0.5) / H - 0.5) * ext * H0 / W0
            A = rc.box(mask, 0, W0, 0, H0, W, H, 0.5)
            fmode = "framing"
        else:
            cv, meta = rc._canvas(name, fr, mask, mod, mode, int(res), p_given, dims, isinstance(side, tuple))
            rcs, ucs, A, W, H = cv["rcs"], cv["ucs"], cv["A"], cv["W"], cv["H"]
            fmode = meta["mode"]
        if W < 4 or H < 4:
            raise ValueError(f"view {name}: canvas too small")
        sd = _blur3(sdf(A))
        gy, gx = np.gradient(sd)
        out.append({"name": name, "fr": fr, "A": A, "rcs": rcs, "ucs": ucs, "W": W, "H": H,
                    "dr": float(rcs[1] - rcs[0]), "du": float(ucs[1] - ucs[0]), "sd": sd, "gx": gx, "gy": gy,
                    "mode": fmode, "ref_mask": how})
    return out


def _iou(v, mod):
    B = mod.cast(v["fr"], v["rcs"], v["ucs"])
    A = v["A"]
    u = int((A | B).sum())
    return (int((A & B).sum()) / u if u else 0.0), B


# ---------------------------------------------------------------- mesh state
class Rig:
    """World-space vertex array of the objects' BASE meshes + edges, with write-back."""

    def __init__(self, objs, protect_group=None):
        self.objs = objs
        P, edges, prot, self.slices, off = [], [], [], [], 0
        self.mats = []
        for ob in objs:
            me = ob.data
            n = len(me.vertices)
            co = np.empty(n * 3)
            me.vertices.foreach_get("co", co)
            m = np.array(ob.matrix_world)
            P.append(co.reshape(n, 3) @ m[:3, :3].T + m[:3, 3])
            e = np.empty(len(me.edges) * 2, dtype=np.int64)
            me.edges.foreach_get("vertices", e)
            edges.append(e.reshape(-1, 2) + off)
            w = np.zeros(n)
            vg = ob.vertex_groups.get(protect_group) if protect_group else None
            if protect_group and vg is None:
                raise ValueError(f"{ob.name}: vertex group {protect_group!r} not found")
            if vg is not None:
                for i, v in enumerate(me.vertices):
                    for g in v.groups:
                        if g.group == vg.index:
                            w[i] = g.weight
            prot.append(w)
            self.slices.append((off, off + n))
            self.mats.append((m[:3, :3], m[:3, 3]))
            off += n
        self.P0 = np.concatenate(P)
        self.P = self.P0.copy()
        E = np.concatenate(edges) if edges else np.zeros((0, 2), np.int64)
        self.ea, self.eb = E[:, 0], E[:, 1]
        self.deg = np.maximum(np.bincount(np.concatenate([self.ea, self.eb]), minlength=len(self.P)), 1).astype(float)
        self.protect = np.concatenate(prot)
        self.diag = float(np.linalg.norm(self.P0.max(0) - self.P0.min(0)))

    def write(self, P):
        self.P = P.copy()
        for ob, (a, b), (m3, t) in zip(self.objs, self.slices, self.mats):
            loc = (P[a:b] - t) @ np.linalg.inv(m3).T
            ob.data.vertices.foreach_set("co", np.ascontiguousarray(loc, dtype=np.float64).ravel())
            ob.data.update()
        bpy.context.view_layer.update()

    def lap_mean(self, D):
        s = np.zeros_like(D)
        np.add.at(s, self.ea, D[self.eb])
        np.add.at(s, self.eb, D[self.ea])
        return s / self.deg[:, None]

    def ring_min(self, t, rings):
        for _ in range(rings):
            t2 = t.copy()
            np.minimum.at(t2, self.ea, t[self.eb])
            np.minimum.at(t2, self.eb, t[self.ea])
            t = t2
        return t


def _mirror_pairs(P, axis, centre, tol):
    kd = KDTree(len(P))
    for i, p in enumerate(P):
        kd.insert(tuple(p), i)
    kd.balance()
    q = P.copy()
    q[:, axis] = 2 * centre - q[:, axis]
    part = np.full(len(P), -1, dtype=np.int64)
    for i, p in enumerate(q):
        _, j, d = kd.find(tuple(p))
        if d <= tol:
            part[i] = j
    return part


def _symmetrize(D, part, axis):
    ok = part >= 0
    M = D[np.where(ok, part, 0)].copy()
    M[:, axis] *= -1.0
    return np.where(ok[:, None], 0.5 * (D + M), D)


# ---------------------------------------------------------------- one iteration
def _thickness(mod, P, N, diag):
    """Inward ray hit distance per vertex (thickness of the part); diag where no hit."""
    eps = 1e-4 * diag
    t = np.full(len(P), diag)
    rcast = mod.bvh.ray_cast
    for i in range(len(P)):
        d = (-N[i]).tolist()
        loc, _, _, dist = rcast((P[i] + N[i] * eps).tolist(), d)
        if loc is not None:
            t[i] = dist
    return t


def _displacement(rig, mod, vstate, rad_max, p):
    """Raw (unsmoothed) world displacement field for the current mesh + anchor count."""
    P, N = mod.V, mod.VN
    t = rig.ring_min(_thickness(mod, P, N, rig.diag), p["rings"])
    rad = np.clip(p["thin"] * t, p["r_min"] * rig.diag, rad_max)
    num = np.zeros_like(P)
    den = np.zeros_like(P)
    n_anchor = 0
    for v in vstate:
        R, U, F = v["fr"]
        fx = (P @ R - v["rcs"][0]) / v["dr"]
        fy = (P @ U - v["ucs"][0]) / v["du"]
        inb = (fx >= 0) & (fx <= v["W"] - 1) & (fy >= 0) & (fy <= v["H"] - 1)
        facing = np.abs(N @ F)
        sdm = _bilin(v["sdm"], fx, fy)
        rim = inb & (sdm > -p["band"]) & (facing < p["facing"])
        a = np.nonzero(rim)[0]
        if a.size == 0:
            continue
        sdr = _bilin(v["sd"], fx[a], fy[a])
        gx, gy = _bilin(v["gx"], fx[a], fy[a]), _bilin(v["gy"], fx[a], fy[a])
        gn = np.maximum(np.hypot(gx, gy), 1e-6)
        dpx_x, dpx_y = -sdr * gx / gn, -sdr * gy / gn  # fallback: toward the NEAREST ref boundary, pixels
        # preferred: along the vertex's own in-plane outward normal (nearest boundary is ambiguous inside thin parts: the
        # front edge of a muzzle must go to the ref's FRONT edge, not to the closer rear edge)
        nx, ny = (N[a] @ R) / v["dr"], (N[a] @ U) / v["du"]
        nn = np.hypot(nx, ny)
        okn = nn > 1e-3
        nx, ny = nx / np.maximum(nn, 1e-9), ny / np.maximum(nn, 1e-9)
        ts = np.arange(0.0, 0.4 * max(v["W"], v["H"]), 0.5)
        sg = np.where(sdr < 0, 1.0, -1.0)  # inside the ref: grow outward; outside: shrink inward
        vals = _bilin(v["sd"], (fx[a][:, None] + sg[:, None] * nx[:, None] * ts[None, :]).ravel(),
                      (fy[a][:, None] + sg[:, None] * ny[:, None] * ts[None, :]).ravel()).reshape(len(a), len(ts))
        hit = np.where(sg[:, None] > 0, vals >= 0, vals <= 0)
        has = hit.any(1) & okn
        i1 = np.argmax(hit, axis=1)
        i0 = np.maximum(i1 - 1, 0)
        r = np.arange(len(a))
        v0, v1 = vals[r, i0], vals[r, i1]
        fr_ = np.where(np.abs(v0 - v1) > 1e-9, v0 / (v0 - v1 + 1e-12), 0.0)
        tt = np.where(i1 > 0, ts[i0] + np.clip(fr_, 0, 1) * 0.5, 0.0)
        dpx_x = np.where(has, sg * nx * tt, dpx_x)
        dpx_y = np.where(has, sg * ny * tt, dpx_y)
        dm = np.hypot(dpx_x, dpx_y)  # dead band: pixel quantisation is not signal (chasing it roughens the surface)
        sc = np.maximum(dm - p["dead"], 0.0) / np.maximum(dm, 1e-9)
        dpx_x, dpx_y = dpx_x * sc, dpx_y * sc
        da = (dpx_x * v["dr"])[:, None] * R + (dpx_y * v["du"])[:, None] * U
        wa = np.clip(1.0 - facing[a] / p["facing"], 0.05, 1.0)
        n_anchor += a.size
        comp = (R * R + U * U)  # share of the in-plane subspace per world axis
        PA, ra = P[a], rad[a]
        for s in range(0, len(P), 1024):
            Q = P[s:s + 1024]
            d = np.linalg.norm(Q[:, None, :] - PA[None, :, :], axis=2)
            rr = np.minimum(rad[s:s + 1024, None], ra[None, :])
            k = np.clip(1.0 - (d / rr) ** 2, 0.0, None) ** 2 * wa[None, :]
            num[s:s + 1024] += k @ da
            den[s:s + 1024] += k.sum(1)[:, None] * comp[None, :]
    return num / (den + p["eps"]), n_anchor


# ---------------------------------------------------------------- public API
def _prep(objects, views, axes, framing, extent, center, dims, scale_m_per_px, res, threshold, protect_group=None):
    views = {k: os.path.abspath(bpy.path.abspath(v)) for k, v in rc._kv(views).items()}
    if isinstance(framing, str):
        framing = os.path.abspath(bpy.path.abspath(framing))
    if not views:
        raise ValueError("views required, e.g. {'front': 'front.png', 'side': 'side.png'}")
    bx.object_mode()
    objs = bx.objects(objects)
    rig = Rig(objs, protect_group)
    mod = rc.Model(objs)
    if len(mod.V) != len(rig.P):
        raise ValueError("evaluated mesh differs from the base mesh (modifiers change the vertex count): apply or disable them first")
    fr = _load_framing(framing, extent, center)
    dims = rc._dims(dims)
    mode = "scale" if (dims or scale_m_per_px) else "shape"
    vs = _setup_views(views, rc.parse_axes(axes), mod, fr, mode, dims,
                      float(scale_m_per_px) if scale_m_per_px else None, int(res), threshold)
    return rig, vs


def measure(objects=None, views=None, axes=None, framing=None, extent=None, center=None, dims=None,
            scale_m_per_px=None, res=256, threshold=0.1, **_):
    """IoU per view (same framing as run) + mean; changes nothing."""
    rig, vs = _prep(objects, views, axes, framing, extent, center, dims, scale_m_per_px, res, threshold)
    mod = rc.Model(rig.objs)
    ious = {v["name"]: round(_iou(v, mod)[0], 4) for v in vs}
    return {"ok": True, "iou": ious, "mean_iou": round(sum(ious.values()) / len(ious), 4)}


def run(objects=None, views=None, out_dir=None, axes=None, framing=None, extent=None, center=None, dims=None,
        scale_m_per_px=None, res=256, threshold=0.1, iterations=20, step=0.6, smooth=12, protect_group=None,
        symmetry="X", symmetry_center=0.0, max_move=None, radius=0.25, radius_decay=0.88, thin=2.5, rings=2,
        band=2.0, facing=0.7, deadband=0.0, patience=2, tol=5e-4, **_):
    """Fit `objects` to the silhouette `views` {name: png}. Returns a dict (ok, before/after IoU, per-iteration log, overlays)."""
    rig, vs = _prep(objects, views, axes, framing, extent, center, dims, scale_m_per_px, res, threshold, protect_group)
    diag = rig.diag
    cap = float(max_move) if max_move else 0.2 * diag
    sym = None if (symmetry is None or str(symmetry).lower() in ("", "none", "off")) else "XYZ".index(str(symmetry).upper())
    part = _mirror_pairs(rig.P0, sym, float(symmetry_center), 0.02 * diag) if sym is not None else None
    p = {"rings": int(rings), "thin": float(thin), "r_min": 0.03, "band": float(band), "facing": float(facing), "eps": 0.3,
         "dead": float(deadband)}
    rmax0 = float(radius) * diag
    step = float(step)
    log, best, prev, no_gain = [], None, None, 0
    before = after = None
    ovl = {}
    for it in range(int(iterations) + 1):
        mod = rc.Model(rig.objs)
        ious, Bs = {}, {}
        for v in vs:
            ious[v["name"]], Bs[v["name"]] = _iou(v, mod)
        mean = sum(ious.values()) / len(ious)
        if it == 0:
            before = {k: round(x, 4) for k, x in ious.items()}
            ovl["before"] = {v["name"]: rc.overlay(v["A"], Bs[v["name"]]) for v in vs}
        if best is None or mean > best[0] + tol:
            best, no_gain = (mean, rig.P.copy(), it), 0
        else:
            no_gain += 1
        if prev is not None and mean < prev - 1e-9:
            step *= 0.5
        prev = mean
        entry = {"iter": it, "mean_iou": round(mean, 4), "iou": {k: round(x, 4) for k, x in ious.items()}, "step": round(step, 3)}
        log.append(entry)
        if it == int(iterations) or no_gain >= int(patience):
            break
        for v in vs:
            v["sdm"] = _blur3(sdf(Bs[v["name"]]))
        rad_max = max(rmax0 * (float(radius_decay) ** it), 0.35 * rmax0)
        D, n_anchor = _displacement(rig, mod, vs, rad_max, p)
        for _s in range(int(smooth)):  # low-pass the displacement FIELD (never the positions: details stay)
            D = D + 0.5 * (rig.lap_mean(D) - D)
        D = D * (1.0 - rig.protect)[:, None]
        if part is not None:
            D = _symmetrize(D, part, sym)
        newP = rig.P + step * D
        tot = newP - rig.P0
        L = np.linalg.norm(tot, axis=1)
        newP = rig.P0 + tot * np.minimum(1.0, cap / np.maximum(L, 1e-12))[:, None]
        mv = np.linalg.norm(newP - rig.P, axis=1)
        entry.update({"anchors": n_anchor, "radius_m": round(rad_max, 4), "max_move_m": round(float(mv.max()), 5),
                      "mean_move_m": round(float(mv.mean()), 6)})
        rig.write(newP)
    if best is not None and not np.array_equal(best[1], rig.P):
        rig.write(best[1])
    mod = rc.Model(rig.objs)
    after_raw = {}
    for v in vs:
        after_raw[v["name"]], B = _iou(v, mod)
        ovl.setdefault("after", {})[v["name"]] = rc.overlay(v["A"], B)
    after = {k: round(x, 4) for k, x in after_raw.items()}
    tot = np.linalg.norm(rig.P - rig.P0, axis=1)
    out = {"ok": True, "before": before, "after": after,
           "mean_before": round(sum(before.values()) / len(before), 4), "mean_after": round(sum(after.values()) / len(after), 4),
           "best_iter": best[2], "iterations_run": len(log) - 1, "total_move_m": {"max": round(float(tot.max()), 5), "mean": round(float(tot.mean()), 6),
                                                                              "cap": round(cap, 5)},
           "framing": vs[0]["mode"], "log": log}
    if out_dir:
        d = os.path.abspath(bpy.path.abspath(out_dir))
        os.makedirs(d, exist_ok=True)
        rows = []
        for tag in ("before", "after"):
            rows.append([ovl[tag][v["name"]] for v in vs])
            for v in vs:
                rc.save_rgba(os.path.join(d, f"{v['name']}_{tag}.png"), ovl[tag][v["name"]])
        out["sheet"] = os.path.join(d, "fit_sheet.png")
        rc.sheet(rows[::-1], out["sheet"])  # top row before, below it after (grey match, red missing, blue extra); sheet() stacks bottom-up
        out["overlays_dir"] = d
        with open(os.path.join(d, "fit.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1)
    return out


if __name__ == "__main__":
    p = bx.add_common(bx.parser(__doc__))
    p.add_argument("--views", nargs="+", default=None, help="name=path.png ... silhouette references")
    p.add_argument("--axes", default=None, help='camera side per view, e.g. "front=-Y,side=+X,top=+Z"')
    p.add_argument("--framing", default=None, help="dims.json with extent_m + bbox_center (ref images centred there)")
    p.add_argument("--extent", type=float, default=None, help="metres spanned by the full ref image width")
    p.add_argument("--center", default=None, help="x,y,z world point at the image centre (with --extent)")
    p.add_argument("--dims", default=None, help="real x,y,z metres (ref_compare scale mode)")
    p.add_argument("--scale", dest="scale_m_per_px", type=float, default=None, help="metres per reference pixel")
    p.add_argument("--res", type=int, default=256, help="working canvas px (longest side)")
    p.add_argument("--threshold", type=float, default=0.1)
    p.add_argument("--iterations", type=int, default=20)
    p.add_argument("--step", type=float, default=0.6, help="fraction of the field applied per iteration")
    p.add_argument("--smooth", type=int, default=12, help="Laplacian passes over the displacement field")
    p.add_argument("--protect-group", dest="protect_group", default=None, help="vertex group that is not moved (weight = protection)")
    p.add_argument("--symmetry", default="X", help="X|Y|Z|none: mirror the field across the world plane (default X)")
    p.add_argument("--symmetry-center", dest="symmetry_center", type=float, default=0.0)
    p.add_argument("--max-move", dest="max_move", type=float, default=None, help="max total vertex travel in metres (default 0.2 x diagonal)")
    p.add_argument("--radius", type=float, default=0.25, help="max kernel radius as fraction of the model diagonal")
    p.add_argument("--radius-decay", dest="radius_decay", type=float, default=0.88, help="radius multiplier per iteration (coarse to fine)")
    p.add_argument("--thin", type=float, default=2.5, help="radius = thin x local thickness for thin parts")
    p.add_argument("--band", type=float, default=2.0, help="rim band in px around the model silhouette edge")
    p.add_argument("--deadband", type=float, default=0.0, help="ignore silhouette errors below this many px (pixel noise)")
    p.add_argument("--out", dest="out_dir", default=None, help="write before/after overlays + sheet + fit.json here")
    bx.cli(run, p)
