"""Shape card: a numeric format to READ, COMPARE and SET body shapes (bust, glutes, waist...) instead of judging them by eye.

Card v1 = JSON written by `extract` (Blender), compared by `compare` (plain Python 3 + numpy + Pillow), edited by `scale-target`
(plain Python), imposed on a mesh by `fit` (Blender). Frame: metres, up +Z, front -Y, left +X, stature H = mesh z extent, z is measured
from the mesh minimum, body symmetric about x=0. Every curve is stored raw (m) AND normalised by H: {"raw": [...], "norm": [...]}
(a plain list in a hand-written card is read as normalised). Missing values are null.
Layout (grid z/H = 0.40 .. 0.85 step 0.005, `torso.z`):
  frame      units, up, front, left, H, zmin, grid
  torso      the torso component only (the loop that crosses the midline; legs below the crotch = loops with |centroid x| < 0.12H;
             arms in T/A pose clipped by a shoulder cap, see Limits): front_profile y_min(z) / back_profile y_max(z) at x = 0
             (line crossing of the slice polyline), side_silhouette_front / _back = min / max y over the whole torso,
             front_halfwidth w(z) = (xmax - xmin) / 2, aux.{front,back}_{y,x}_{L,R} = extreme y (and its x) on each side (|x| > 0.02H)
  sagittal   bust_x {L,R}, glute_x (mean |x| of both glute apexes), bust_L / bust_R / glute -> {front, back} edge y(z) at that x
  sections   every 0.01H: z, z_H, r / r_H (polar r(theta) every 5 deg about the area centroid; theta = 0 at +X, 90 = front),
             area, width, depth, centroid {x, y, x_H, y_H}
  landmarks  bust_apex {L,R}, underbust_fold {L,R}, sternum_plane_y, waist, hip, glute_apex {L,R}, gluteal_fold, sacrum_plane_y (z and z_H)
  metrics    bust_projection (apex vs sternum plane), glute_projection, waist_hip_width_ratio, bust_upper_pole / _lower_pole / _pole_ratio,
             bust_apex_z_H, glute_apex_z_H, bust_apex_radius / glute_apex_radius (sphere fit within 2 cm; small = pyramid),
             glute_lower_third_peak, bust_rim_concavity / bust_lateral_concavity / glute_rim_concavity (1/m: crease where the bump meets the
             wall; high = stuck-on), underbust_fold_strength; every length also as <name>_H. Bust metrics = mean of L and R.
  A projection is measured to the plane of the midline at the apex z. Upper pole = z where the bust sagittal front edge comes within 10 %
  of its apex projection from the midline profile, minus apex z; lower pole = apex z minus fold z (fold = max concavity d2f/dz2 of the
  forward edge below the apex). Positive numbers.
Commands:
  blender -b f.blend -P shape_card.py -- extract --object Body --out card.json [--no-radius]
  python shape_card.py compare a.json b.json --out report.md --png overlay.png
  python shape_card.py scale-target card.json --out target.json [--bust-projection 0.11] [--glute-projection 0.09] [--xz-exponent 0.5] [--dtheta 40]
  blender -b f.blend -P shape_card.py -- fit --object Body [--bust-projection P] [--glute-projection P] [--bust-k K] [--glute-k K]
        [--regions bust,glutes] [--lift 0.0] [--taper 0.35] [--smooth-apex [r_m]] [--save-card c.json]
  blender -b f.blend -P shape_card.py -- smooth-apex --object Body [--centre apex|scan] [--radius-mult 1.8] [--method fair2d|fair] [--save-card c.json]
  blender -b f.blend -P shape_card.py -- fit-radial --object Body --target target.json [--regions bust,glutes] [--strength 1.0] [--rounds 3] [--save-card c.json]
  (projections are / H; in Blender the result is one JSON line after the marker @@JSON@@; exit code 1 when ok is false)
  (run_in_blender.py works too: python run_in_blender.py --blend f.blend shape_card.py -- extract ...)
v1.1 changes: sacrum_plane_y = most posterior midline point at lumbar z/H 0.62-0.66 (atlas definition; v1.0 read the cleft at the apex z and
  gave a ~3x too small glute projection). `fit` = HEIGHT FIELD over a smooth WALL: outward height Yo(x,z) on a grid per region and side; the
  wall = biharmonic inpainting of Yo from the data around the region box (follows fold, chest wall, midline); bump B = Yo - wall; new bump =
  k*B sampled on a footprint scaled by k**(1/3) about the apex (optional lift); delta = T*(k*B_scaled - B) with a C1 taper T that is exactly 0
  on the box edge and on the sternum/cleft strip |x| < 1.5 cm, so the wall, the midline and everything outside the box never move and the
  base's normalised profile shape is kept. Displacement is along y (the wall normal of a near-flat torso wall), only on the sheet that
  faces out. `fit-radial` is the old v1.0 radial fit.
v1.4 changes: the apex patch is faired as a HEIGHT FIELD in the patch frame (only h along the frame normal is solved, planar u,v cotangent
  weights; reproduces paraboloids, no dome dip), Jacobi-preconditioned CG, underbust lower taper back to the v1.2 width, curvature-free
  gate metrics (c_* keys in apex_gate). No blend band ships (tested, CG does not converge); the rim ridge stays an open limit (see report).
v1.3 changes: --smooth-apex r removes nipple + areola by fairing ON THE MESH (no grid): the vertices within r of the apex axis (patch frame =
  best-fit plane of the ring 1.0-1.4 r) are solved from the bi-Laplacian K M^-1 K X = 0 (3D cotangent weights) with the 2 outer vertex rings
  fixed (C1). Gates measured on the real mesh
  (ray cast on a 1 mm grid, fit report apex_gate_before/after): high-pass RMS inside 0.7 r, rim-ridge height, bump. The displacement of the
  smooth part is relaxed along the mesh graph (kills the 4 mm grid staircase); the underbust fold taper is softened (see fit).
Old v1.0 text: `fit-radial` morphs by a smooth RADIAL displacement (in the horizontal section plane, about the section centroid) interpolated bicubically between
sections and angles, weighted by a window with zero slope at its rim; it never scales along one axis; it prints before/after RMS.
`scale-target` scales the bump of each region (bust L/R, glutes) over the chest/pelvis wall: depth by k (hits the asked projection),
width and height by k**xz_exponent (default 0.5 keeps the apex radius; 1.0 = uniform scale), about the apex, with a compact smooth support.
Limits: torso only (no arms/legs/head), T/A pose, symmetric about x=0; target curves rebuilt from 5-degree sections (a pointed apex is
softened to ~5 degrees); arm clipping is a heuristic (jump of the half-width), see `torso.aux.arm_clipped`.

WHAT WORKS: extract (card), compare (md + png), scale-target (card -> card with asked projections), fit (height-field bump scaling over a
  smooth wall, gates in the report; `--smooth-apex` = fair2d fairing of nipple + areola), smooth-apex (the same fairing as a prepass),
  fit-radial (legacy). Trust the gates (apex_gate_before/after, rim concavity, max move).
TRIED AND FAILED on the owner's model (removed in v1.7; do not retry; code is in git history of v1.6):
  - bust-param (analytic parametric bust replacing the relief, bust_presets.json + gate): did not give an acceptable bust on the owner's model.
  - smooth-apex --method cage (Decimate -> Subsurf -> Smooth proxy + Shrinkwrap with a C2 falloff): did not give a clean apex there either.
  - `fair2d` apex patch inside `fit` / `smooth-apex` (KEPT): bi-Laplacian height-field fairing of the nipple+areola patch. It removes the
    nipple/areola bump but on a POINTED apex it leaves a residual pip / crease (rim ridge ~1 mm, apex_gate_after.rim_ridge_mm).
    Fix the anatomy in the generator (MANNEQUIN flag, Human Template/female/gen), not by post-hoc fairing of the mesh.
"""
import json
import math
import os
import sys

import numpy as np

MARK = "@@JSON@@"
Z0, Z1, DZ = 0.40, 0.85, 0.005
ZG = np.round(np.arange(Z0, Z1 + 1e-9, DZ), 6)          # z/H grid, 91 levels
NA = 72
SAC_WIN = (0.62, 0.66)                                    # z/H window of the lumbar back: sacrum plane = most posterior midline y there (card v1.1)
TH =np.arange(NA) * 5.0                                  # degrees, 0 = +X, 90 = front (-Y)
CURVES = ("front_profile", "back_profile", "side_silhouette_front", "side_silhouette_back", "front_halfwidth")


# ----------------------------------------------------------------------------- small numeric helpers
def ss(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * t * (t * (t * 6 - 15) + 10)           # smootherstep: zero 1st and 2nd derivative at both ends


def cr(p0, p1, p2, p3, t):
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)


def interp2(g, fi, fj):
    """Catmull-Rom bicubic sample of g[nz, nt] (periodic in j, clamped in i) at fractional indices."""
    nz, nt = g.shape
    fi = np.clip(fi, 0, nz - 1)
    i0 = np.floor(fi).astype(int)
    ti = fi - i0
    j0 = np.floor(fj).astype(int)
    tj = fj - j0
    rows = []
    for di in (-1, 0, 1, 2):
        ii = np.clip(i0 + di, 0, nz - 1)
        rows.append(cr(*[g[ii, (j0 + dj) % nt] for dj in (-1, 0, 1, 2)], tj))
    return cr(*rows, ti)


def fillnan(a):
    a = np.array(a, float)
    m = np.isfinite(a)
    if m.all() or not m.any():
        return a
    x = np.arange(len(a))
    a[~m] = np.interp(x[~m], x[m], a[m])
    return a


def smooth(a, w=2):
    a = fillnan(a)
    p = np.pad(a, w, mode="edge")
    k = np.ones(2 * w + 1) / (2 * w + 1)
    return np.convolve(p, k, mode="valid")


def d2(a, h):
    a = np.asarray(a, float)
    out = np.zeros_like(a)
    out[1:-1] = (a[2:] - 2 * a[1:-1] + a[:-2]) / (h * h)
    return out


def cv(raw, H):
    raw = np.asarray(raw, float)
    return {"raw": [None if not np.isfinite(x) else round(float(x), 6) for x in raw],
            "norm": [None if not np.isfinite(x) else round(float(x) / H, 6) for x in raw]}


def arr(c, H=None, key="norm"):
    """curve -> float array; accepts {"raw","norm"} or a plain list (= normalised)."""
    if isinstance(c, dict):
        c = c.get(key, c.get("norm", c.get("raw")))
    return np.array([np.nan if x is None else x for x in c], float)


def scal(c, key="norm"):
    if isinstance(c, dict):
        return float(c[key]) if c.get(key) is not None else float("nan")
    return float(c)


def sc(v, H):
    return {"raw": round(float(v), 6), "norm": round(float(v) / H, 6)}


# ----------------------------------------------------------------------------- slicing (numpy, no bpy)
def slice_loops(V, F, z):
    """Closed polylines (n,2) where the plane z cuts the triangle mesh (V (n,3), F (m,3))."""
    d = V[F, 2] - z
    s = d >= 0
    cnt = s.sum(1)
    sel = np.nonzero((cnt == 1) | (cnt == 2))[0]
    if not len(sel):
        return []
    Fs, ss_, c = F[sel], s[sel], cnt[sel]
    lone = np.where(c == 1, np.argmax(ss_, 1), np.argmin(ss_, 1))
    r = np.arange(len(sel))
    ia, o1, o2 = Fs[r, lone], Fs[r, (lone + 1) % 3], Fs[r, (lone + 2) % 3]

    def pt(a, b):
        da, db = V[a, 2] - z, V[b, 2] - z
        t = da / (da - db)
        return V[a, :2] + t[:, None] * (V[b, :2] - V[a, :2])

    P = np.vstack([pt(ia, o1), pt(ia, o2)])
    N = np.int64(len(V))
    k = np.concatenate([np.minimum(ia, o1) * N + np.maximum(ia, o1), np.minimum(ia, o2) * N + np.maximum(ia, o2)])
    uk, first, inv = np.unique(k, return_index=True, return_inverse=True)
    pts = P[first]
    a, b = inv[:len(sel)], inv[len(sel):]
    adj = {}
    for i, j in zip(a.tolist(), b.tolist()):
        adj.setdefault(i, []).append(j)
        adj.setdefault(j, []).append(i)
    used, loops = set(), []
    for st in adj:
        if st in used:
            continue
        loop, cur, prev = [st], st, -1
        used.add(st)
        while True:
            nxt = None
            for n in adj[cur]:
                if n != prev and n not in used:
                    nxt = n
                    break
            if nxt is None:
                break
            used.add(nxt)
            loop.append(nxt)
            prev, cur = cur, nxt
        if len(loop) >= 4:
            loops.append(pts[loop])
    return loops


def area_cent(p):
    x, y = p[:, 0], p[:, 1]
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    cr_ = x * y2 - x2 * y
    A = cr_.sum() / 2
    if abs(A) < 1e-12:
        return 0.0, (float(x.mean()), float(y.mean()))
    return A, (float(((x + x2) * cr_).sum() / (6 * A)), float(((y + y2) * cr_).sum() / (6 * A)))


def stats(loops):
    A, cx, cy = 0.0, 0.0, 0.0
    for p in loops:
        a, c = area_cent(p)
        a = abs(a)
        A += a
        cx += a * c[0]
        cy += a * c[1]
    if A <= 0:
        return 0.0, (float("nan"), float("nan"))
    return A, (cx / A, cy / A)


def clip_x(p, cap):
    """Sutherland-Hodgman clip of polygon p to |x| <= cap."""
    for sgn in (1.0, -1.0):
        q = []
        n = len(p)
        for i in range(n):
            a, b = p[i], p[(i + 1) % n]
            da, db = cap - sgn * a[0], cap - sgn * b[0]
            if da >= 0:
                q.append(a)
            if (da >= 0) != (db >= 0):
                t = da / (da - db)
                q.append(a + t * (b - a))
        if len(q) < 3:
            return np.zeros((0, 2))
        p = np.array(q)
    return p


def pick_torso(loops, H):
    if not loops:
        return []
    amax = max(abs(area_cent(p)[0]) for p in loops)
    # a crossing loop must be a real torso section: crotch slivers (tiny loops on the midline) are ignored
    cross = [p for p in loops if p[:, 0].min() < 0 < p[:, 0].max() and abs(area_cent(p)[0]) > 0.2 * amax]
    if cross:
        return [max(cross, key=lambda p: abs(area_cent(p)[0]))]
    out = []
    for p in loops:
        a, c = area_cent(p)
        if abs(a) > 1e-4 and abs(c[0]) < 0.12 * H:
            out.append(p)
    return out


def clip_arms(levels, H):
    """T/A pose: where the half-width jumps (arm joins the slice) clip |x| to a cap interpolated across the jump. Returns flags."""
    # only levels whose loop crosses the midline (leg levels below the crotch are separate loops and must not seed the reference width)
    ext = np.array([max([np.abs(p[:, 0]).max() for p in L]) if L and any(p[:, 0].min() < 0 < p[:, 0].max() for p in L) else np.nan for L in levels])
    flag = np.zeros(len(levels), bool)
    ref = None
    run_start = None
    for i, e in enumerate(ext):
        if not np.isfinite(e):
            continue
        if ref is None:
            ref = e
        if e > 1.3 * ref + 0.012 * H:
            if run_start is None:
                run_start = i
            flag[i] = True
        else:
            ref = e
            run_start = None
    if flag.any():
        idx = np.arange(len(levels))
        good = np.nonzero(~flag & np.isfinite(ext))[0]
        cap = np.interp(idx, good, ext[good])
        for i in np.nonzero(flag)[0]:
            levels[i] = [q for q in (clip_x(p, cap[i]) for p in levels[i]) if len(q) >= 3]
    return flag


def crossings_x(loops, xc):
    ys = []
    for p in loops:
        q = np.roll(p, -1, axis=0)
        m = (p[:, 0] - xc <= 0) != (q[:, 0] - xc <= 0)
        if m.any():
            a, b = p[m], q[m]
            t = (xc - a[:, 0]) / (b[:, 0] - a[:, 0])
            ys.append(a[:, 1] + t * (b[:, 1] - a[:, 1]))
    return np.concatenate(ys) if ys else np.zeros(0)


def polar(loops, c):
    """Farthest ray hit r(theta) of all loops from c; theta 0 = +X, 90 = front (-Y). NaN where no hit."""
    if not loops or not np.isfinite(c[0]):
        return np.full(NA, np.nan)
    p = np.vstack(loops)
    q = np.vstack([np.roll(l, -1, axis=0) for l in loops])
    th = np.radians(TH)
    d = np.stack([np.cos(th), -np.sin(th)], 1)           # (NA,2)
    e = q - p
    pc = p - np.asarray(c)[None, :]
    cross_de = d[:, 0:1] * e[None, :, 1] - d[:, 1:2] * e[None, :, 0]
    cross_pe = pc[None, :, 0] * e[None, :, 1] - pc[None, :, 1] * e[None, :, 0]
    cross_pd = pc[None, :, 0] * d[:, 1:2] - pc[None, :, 1] * d[:, 0:1]
    with np.errstate(divide="ignore", invalid="ignore"):
        t = cross_pe / cross_de
        s = cross_pd / cross_de
    ok = (s >= 0) & (s <= 1) & (t > 0) & np.isfinite(t)
    t = np.where(ok, t, -1.0)
    r = t.max(1)
    r[r < 0] = np.nan
    return r


def poly_from_r(r, c):
    th = np.radians(TH)
    ok = np.isfinite(r)
    return np.stack([c[0] + r[ok] * np.cos(th[ok]), c[1] - r[ok] * np.sin(th[ok])], 1)


# ----------------------------------------------------------------------------- card from outline levels (shared by extract and scale-target)
def build_card(levels, H, zmin, name="", radius_fn=None, source="", meta=None, arm_flag=None):
    n = len(ZG)
    fp, bp, sf, sb, hw = (np.full(n, np.nan) for _ in range(5))
    aux = {k: np.full(n, np.nan) for k in ("front_y_L", "front_x_L", "front_y_R", "front_x_R", "back_y_L", "back_x_L", "back_y_R", "back_x_R")}
    for i, L in enumerate(levels):
        if not L:
            continue
        pts = np.vstack(L)
        c = crossings_x(L, 0.0)
        if len(c):
            fp[i], bp[i] = c.min(), c.max()
        sf[i], sb[i] = pts[:, 1].min(), pts[:, 1].max()
        hw[i] = 0.5 * (pts[:, 0].max() - pts[:, 0].min())
        for side, m in (("L", pts[:, 0] > 0.02 * H), ("R", pts[:, 0] < -0.02 * H)):
            if m.any():
                q = pts[m]
                a, b = q[np.argmin(q[:, 1])], q[np.argmax(q[:, 1])]
                aux["front_y_" + side][i], aux["front_x_" + side][i] = a[1], a[0]
                aux["back_y_" + side][i], aux["back_x_" + side][i] = b[1], b[0]
    z = ZG * H
    zmask = lambda lo, hi: (ZG >= lo - 1e-9) & (ZG <= hi + 1e-9)
    lm = {}
    # ---- bust apex per side, glute apex per side
    for side in "LR":
        fy = np.where(zmask(0.68, 0.80), aux["front_y_" + side], np.inf)
        if np.isfinite(fy).any():
            i = int(np.argmin(fy))
            lm.setdefault("bust_apex", {})[side] = i
        by = np.where(zmask(0.45, 0.56), aux["back_y_" + side], -np.inf)
        if np.isfinite(by).any():
            lm.setdefault("glute_apex", {})[side] = int(np.argmax(by))
    bx = {s: float(aux["front_x_" + s][lm["bust_apex"][s]]) for s in "LR" if s in lm.get("bust_apex", {})}
    gxs = [abs(float(aux["back_x_" + s][lm["glute_apex"][s]])) for s in "LR" if s in lm.get("glute_apex", {})]
    gx = float(np.mean(gxs)) if gxs else float("nan")
    # ---- sagittal edges
    sag = {}
    for s in "LR":
        if s in bx:
            fr, bk = np.full(n, np.nan), np.full(n, np.nan)
            for i, L in enumerate(levels):
                c = crossings_x(L, bx[s]) if L else []
                if len(c):
                    fr[i], bk[i] = c.min(), c.max()
            sag["bust_" + s] = (fr, bk)
    if np.isfinite(gx):
        fr, bk = np.full(n, np.nan), np.full(n, np.nan)
        for i, L in enumerate(levels):
            if not L:
                continue
            a, b = crossings_x(L, gx), crossings_x(L, -gx)
            if len(a) and len(b):
                fr[i], bk[i] = 0.5 * (a.min() + b.min()), 0.5 * (a.max() + b.max())
        sag["glute"] = (fr, bk)
    h = DZ * H
    # ---- bust: fold, upper/lower pole, rim concavity (per side, then averaged)
    bust = {}
    for s in "LR":
        if "bust_" + s not in sag or s not in lm.get("bust_apex", {}):
            continue
        ia = lm["bust_apex"][s]
        f = smooth(-sag["bust_" + s][0], 2)
        f2 = d2(f, h)
        lo, hi = max(1, ia - int(0.16 / DZ)), max(2, ia - int(0.015 / DZ))
        fi = lo + int(np.argmax(f2[lo:hi])) if hi > lo else max(ia - 4, 0)
        d = smooth(fp - sag["bust_" + s][0], 1)
        P = d[ia]
        up = np.nonzero(d[ia:] < 0.1 * P)[0]
        il = ia + (int(up[0]) if len(up) else len(d) - 1 - ia)
        rim = f2[ia:min(il + 6, n - 1)].max() if il > ia else float("nan")
        bust[s] = dict(ia=ia, fold=fi, leave=il, proj=float(fp[ia] - sag["bust_" + s][0][ia]) if np.isfinite(P) else float("nan"),
                       fold_strength=float(f2[fi]), rim=float(rim), leave_clipped=not len(up))
        # v1.2 medial side: horizontal sections through the apex and through mid-upper-pole; groove scan over the upper chest
        sg = 1.0 if s == "L" else -1.0
        xc_ = abs(bx[s])
        med = []
        for iz in (ia, (ia + il) // 2):
            xs_, hh_ = medial_profile(levels[iz], sg, xc_)
            med.append(medial_stats(xs_, hh_, xc_))
        gr = []
        for iz in range(ia, min(il + 6, n - 1) + 1):
            xs_, hh_ = medial_profile(levels[iz], sg, xc_)
            gr.append(medial_stats(xs_, hh_, xc_)["groove_mm"])
        bust[s].update(slope=max(m["slope_deg"] for m in med), slope_apex=med[0]["slope_deg"], slope_mid=med[1]["slope_deg"],
                       mcurv=max(m["curv"] for m in med), groove=float(np.nanmax(gr)) if len(gr) else float("nan"))
    # ---- glutes
    glute = {}
    if "glute" in sag and lm.get("glute_apex"):
        ia = int(round(np.mean(list(lm["glute_apex"].values()))))
        g = smooth(sag["glute"][1], 2)
        g2 = d2(g, h)
        lo, hi = max(1, ia - int(0.14 / DZ)), max(2, ia - int(0.015 / DZ))
        fi = lo + int(np.argmax(g2[lo:hi])) if hi > lo else max(ia - 4, 0)
        # v1.1: sacrum plane = back tangent of the midline profile at lumbar z/H SAC_WIN (atlas definition), NOT the midline at the
        # apex z (that point lies inside the gluteal cleft and made the projection ~3x too small)
        sm_ = zmask(*SAC_WIN) & np.isfinite(bp)
        isac = int(np.argmax(np.where(sm_, bp, -np.inf))) if sm_.any() else ia   # back tangent plane = most posterior midline point in the window
        sac = float(bp[isac])
        d = smooth(sag["glute"][1] - sac, 1)
        P = d[ia]
        up = np.nonzero(d[ia:] < 0.1 * P)[0]
        it = ia + (int(up[0]) if len(up) else len(d) - 1 - ia)
        rim = g2[ia:min(it + 6, n - 1)].max() if it > ia else float("nan")
        glute = dict(ia=ia, fold=fi, top=it, proj=float(sag["glute"][1][ia] - sac), rim=float(rim), isac=isac, sac=sac)
    # ---- landmarks dict
    def pt(i, xk, yk):
        return {"x": sc(aux[xk][i], H), "y": sc(aux[yk][i], H), "z": sc(z[i], H), "z_H": round(float(ZG[i]), 5)}

    L_ = {}
    if bust:
        L_["bust_apex"] = {s: pt(b["ia"], "front_x_" + s, "front_y_" + s) for s, b in bust.items()}
        L_["underbust_fold"] = {s: {"z": sc(z[b["fold"]], H), "z_H": round(float(ZG[b["fold"]]), 5), "strength_per_m": round(b["fold_strength"], 3)} for s, b in bust.items()}
        ia = int(round(np.mean([b["ia"] for b in bust.values()])))
        L_["sternum_plane_y"] = sc(fp[ia], H)
    if glute:
        L_["glute_apex"] = {s: pt(lm["glute_apex"][s], "back_x_" + s, "back_y_" + s) for s in lm["glute_apex"]}
        L_["gluteal_fold"] = {"z": sc(z[glute["fold"]], H), "z_H": round(float(ZG[glute["fold"]]), 5)}
        L_["sacrum_plane_y"] = sc(glute["sac"], H)
        L_["sacrum_plane_z_H"] = round(float(ZG[glute["isac"]]), 5)
    wm = zmask(0.58, 0.66) & np.isfinite(hw)
    hm = zmask(0.47, 0.55) & np.isfinite(hw)
    if wm.any() and hm.any():
        iw = int(np.argmin(np.where(wm, hw, np.inf)))
        ih = int(np.argmax(np.where(hm, hw, -np.inf)))
        L_["waist"] = {"z": sc(z[iw], H), "z_H": round(float(ZG[iw]), 5), "width": sc(2 * hw[iw], H)}
        L_["hip"] = {"z": sc(z[ih], H), "z_H": round(float(ZG[ih]), 5), "width": sc(2 * hw[ih], H)}
    # ---- metrics
    M = {}

    def put(k, v, norm=True):
        if v is not None and np.isfinite(v):
            M[k] = round(float(v), 6)
            if norm:
                M[k + "_H"] = round(float(v) / H, 6)

    if bust:
        mean = lambda key: float(np.mean([b[key] for b in bust.values()]))
        put("bust_projection", mean("proj"))
        lowp = np.mean([(ZG[b["ia"]] - ZG[b["fold"]]) * H for b in bust.values()])
        upp = np.mean([(ZG[b["leave"]] - ZG[b["ia"]]) * H for b in bust.values()])
        put("bust_lower_pole", lowp)
        put("bust_upper_pole", upp)
        put("bust_pole_ratio", upp / lowp if lowp > 0 else float("nan"), False)
        put("bust_apex_z_H", np.mean([ZG[b["ia"]] for b in bust.values()]), False)
        put("underbust_fold_strength", mean("fold_strength"), False)
        put("bust_rim_concavity", mean("rim"), False)
        put("bust_medial_slope_max", mean("slope"), False)                 # deg; horizontal sections at the apex and mid-upper-pole, midline -> apex
        put("bust_medial_slope_apex", mean("slope_apex"), False)
        put("bust_medial_slope_pole", mean("slope_mid"), False)
        put("bust_medial_curvature_max", mean("mcurv"), False)             # 1/m, same sections, 1 cm from midline to 2 cm short of the apex
        put("bust_upper_groove_mm", mean("groove"), False)                 # deepest vertical-groove dip (mm) on levels apex .. upper pole + 3 cm
        M["bust_upper_leaves_wall_in_grid"] = bool(not any(b["leave_clipped"] for b in bust.values()))
        # lateral concavity of the apex-level outline: outline curvature on the outer flank of the bust
        lat = []
        for s, b in bust.items():
            lat.append(lateral_concavity(levels[b["ia"]], bx[s] * (1 if s == "L" else 1), s, H))
        put("bust_lateral_concavity", float(np.nanmean(lat)) if len(lat) else float("nan"), False)
    if glute:
        put("glute_projection", glute["proj"])
        put("glute_apex_z_H", ZG[glute["ia"]], False)
        lowp, upp = (ZG[glute["ia"]] - ZG[glute["fold"]]) * H, (ZG[glute["top"]] - ZG[glute["ia"]]) * H
        put("glute_lower_pole", lowp)
        put("glute_upper_pole", upp)
        put("glute_rim_concavity", glute["rim"], False)
        M["glute_lower_third_peak"] = bool(lowp / max(lowp + upp, 1e-9) < 1 / 3)
    if "waist" in L_ and "hip" in L_:
        put("waist_hip_width_ratio", L_["waist"]["width"]["raw"] / L_["hip"]["width"]["raw"], False)
    if radius_fn is not None:
        for nm, key in (("bust", "bust_apex"), ("glute", "glute_apex")):
            if key in L_:
                rs = [radius_fn(np.array([L_[key][s]["x"]["raw"], L_[key][s]["y"]["raw"], L_[key][s]["z"]["raw"] + zmin])) for s in L_[key]]
                put(nm + "_apex_radius", float(np.nanmean(rs)))
    # ---- sections every 0.01H
    secs = []
    for i in range(0, n, 2):
        L = levels[i]
        if not L:
            continue
        A, c = stats(L)
        pts = np.vstack(L)
        r = polar(L, c)
        secs.append({"z_H": round(float(ZG[i]), 5), "z": round(float(z[i]), 6), "r": [None if not np.isfinite(x) else round(float(x), 6) for x in r],
                     "r_H": [None if not np.isfinite(x) else round(float(x) / H, 6) for x in r],
                     "area": round(A, 8), "area_H2": round(A / H / H, 8), "width": round(float(np.ptp(pts[:, 0])), 6), "width_H": round(float(np.ptp(pts[:, 0])) / H, 6),
                     "depth": round(float(np.ptp(pts[:, 1])), 6), "depth_H": round(float(np.ptp(pts[:, 1])) / H, 6),
                     "centroid": {"x": round(c[0], 6), "y": round(c[1], 6), "x_H": round(c[0] / H, 6), "y_H": round(c[1] / H, 6)}})
    card = {
        "version": "shape_card_v1.4", "name": name, "source": source,
        "frame": {"units": "m", "up": "+Z", "front": "-Y", "left": "+X", "H": round(H, 6), "zmin": round(zmin, 6), "symmetric_x": True,
                  "grid": {"z_H_start": Z0, "z_H_stop": Z1, "z_H_step": DZ}},
        "torso": {"z": cv(z, H), "front_profile": cv(fp, H), "back_profile": cv(bp, H), "side_silhouette_front": cv(sf, H),
                  "side_silhouette_back": cv(sb, H), "front_halfwidth": cv(hw, H), "aux": {k: cv(v, H) for k, v in aux.items()}},
        "sagittal": {"bust_x": {s: sc(bx[s], H) for s in bx}, "glute_x": sc(gx, H) if np.isfinite(gx) else None,
                     **{k: {"front": cv(v[0], H), "back": cv(v[1], H)} for k, v in sag.items()}},
        "sections": {"theta_deg": TH.tolist(), "items": secs},
        "landmarks": L_, "metrics": M,
    }
    if arm_flag is not None:
        card["torso"]["aux"]["arm_clipped"] = [bool(x) for x in arm_flag]
    if meta:
        card["meta"] = meta
    return card


def medial_profile(L, sg, xc, step=0.003):
    """Outward height h(x) = -y of the front outline of one horizontal section, x = 0 (midline) .. xc + 1 cm on side sg (+1 L / -1 R). -> xs, h."""
    xs = np.arange(0.0, xc + 0.01 + 1e-9, step)
    hh = np.full(len(xs), np.nan)
    if L:
        for i, x in enumerate(xs):
            c = crossings_x(L, sg * x)
            if len(c):
                hh[i] = -c.min()
    return xs, fillnan(hh)


def medial_stats(xs, hh, xc, step=0.003):
    """slope_deg = max slope angle, curv = max |curvature| (1/m) of the smoothed profile over x in [1 cm, xc - 2 cm] (the nipple / areola is excluded);
    groove_mm = deepest dip below the running maximum between x = 2 cm and the highest point of the profile (0 = rises monotonically)."""
    if not np.isfinite(hh).any() or len(xs) < 8:
        return dict(slope_deg=float("nan"), curv=float("nan"), groove_mm=float("nan"))
    g_ = smooth(hh, 2)
    g1 = np.gradient(g_, step)
    g2 = np.gradient(g1, step)
    kap = np.abs(g2) / (1.0 + g1 * g1) ** 1.5
    sel = (xs >= 0.01) & (xs <= xc - 0.02)
    if not sel.any():
        sel = xs >= 0.01
    i0 = int(np.searchsorted(xs, 0.02))
    xm = i0 + int(np.argmax(g_[i0:]))
    seg = g_[i0:xm + 1]
    return dict(slope_deg=float(np.degrees(np.arctan(np.nanmax(np.abs(g1[sel]))))), curv=float(np.nanmax(kap[sel])),
                groove_mm=float(1000.0 * np.max(np.maximum.accumulate(seg) - seg)) if len(seg) else 0.0)


def lateral_concavity(L, bxs, side, H):
    """Max concave curvature (1/m) on the outer flank of the apex-level outline (front half, beyond the bust x). Smoothed over ~2.4 cm."""
    if not L:
        return float("nan")
    p = max(L, key=lambda q: abs(area_cent(q)[0]))
    A, c = area_cent(p)
    if A < 0:
        p = p[::-1]
    seg = np.linalg.norm(np.diff(np.vstack([p, p[:1]]), axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    tot = s[-1]
    m = max(int(tot / 0.004), 40)
    u = np.linspace(0, tot, m, endpoint=False)
    q = np.stack([np.interp(u, s, np.append(p[:, 0], p[0, 0])), np.interp(u, s, np.append(p[:, 1], p[0, 1]))], 1)
    w = 3

    def sm(a):
        return np.convolve(np.pad(a, w, mode="wrap"), np.ones(2 * w + 1) / (2 * w + 1), mode="valid")

    x, y = sm(q[:, 0]), sm(q[:, 1])
    ds = tot / m
    dx, dy = np.gradient(x, ds), np.gradient(y, ds)
    ddx, ddy = np.gradient(dx, ds), np.gradient(dy, ds)
    kap = (dx * ddy - dy * ddx) / np.maximum((dx * dx + dy * dy) ** 1.5, 1e-9)   # CCW polygon: convex = positive
    sg = 1.0 if side == "L" else -1.0
    sel = (sg * x > abs(bxs) + 0.0) & (y < c[1])
    return float(np.max(-kap[sel])) if sel.any() else float("nan")


# ----------------------------------------------------------------------------- Blender side: mesh, extract, fit
def mesh_arrays(ob):
    import bpy
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    n = len(me.vertices)
    V = np.empty(n * 3, np.float64)
    me.vertices.foreach_get("co", V)
    V = V.reshape(-1, 3)
    me.calc_loop_triangles()
    T = np.empty(len(me.loop_triangles) * 3, np.int64)
    me.loop_triangles.foreach_get("vertices", T)
    M = np.array(ob.matrix_world)
    V = V @ M[:3, :3].T + M[:3, 3]
    ev.to_mesh_clear()
    return V, T.reshape(-1, 3)


def make_levels(V, F, H, zmin, zs=None):
    zs = ZG if zs is None else zs
    out = [pick_torso(slice_loops(V, F, zmin + zh * H), H) for zh in zs]
    flag = clip_arms(out, H)        # also on the fit's coarser grid: the target card is arm-clipped, so the sections must be too
    return out, flag


def sphere_radius_fn(V, F, rad=0.02, nsamp=6000, seed=1):
    area_cache = {}

    def fn(p):
        near = np.linalg.norm(V[F].mean(1) - p, axis=1) < 0.05
        if not near.any():
            return float("nan")
        T = V[F[near]]
        a = 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(T), size=nsamp, p=a / a.sum())
        u, v = rng.random(nsamp), rng.random(nsamp)
        f = u + v > 1
        u[f], v[f] = 1 - u[f], 1 - v[f]
        S = T[idx, 0] + u[:, None] * (T[idx, 1] - T[idx, 0]) + v[:, None] * (T[idx, 2] - T[idx, 0])
        S = S[np.linalg.norm(S - p, axis=1) < rad]
        if len(S) < 12:
            return float("nan")
        A = np.hstack([2 * S, np.ones((len(S), 1))])
        sol, *_ = np.linalg.lstsq(A, (S * S).sum(1), rcond=None)
        c, dd = sol[:3], sol[3]
        r2 = dd + c @ c
        return float(math.sqrt(r2)) if r2 > 0 else float("nan")
    return fn


def extract_card(V, F, name="", radius=True, source=""):
    H = float(V[:, 2].max() - V[:, 2].min())
    zmin = float(V[:, 2].min())
    levels, flag = make_levels(V, F, H, zmin)
    return build_card(levels, H, zmin, name, sphere_radius_fn(V, F) if radius else None, source, arm_flag=flag)


def extract(object=None, out=None, radius=True, **_):
    import bpy
    ob = bpy.data.objects[object]
    V, F = mesh_arrays(ob)
    card = extract_card(V, F, name=object, radius=radius, source=bpy.data.filepath or "")
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(card, f)
    return {"ok": True, "out": out, "H": card["frame"]["H"], "metrics": card["metrics"], "landmarks_z_H": {
        k: (v if "z_H" in v else {s: x.get("z_H") for s, x in v.items() if isinstance(x, dict)}) for k, v in card["landmarks"].items()
        if isinstance(v, dict) and k not in ("sternum_plane_y", "sacrum_plane_y")}}


def sections_grid(card):
    """-> z_H (nz,), R_H (nz,NA), C_H (nz,2) from a card's sections (NaN filled by neighbours)."""
    it = card["sections"]["items"]
    zh = np.array([s["z_H"] for s in it])
    R = np.array([[np.nan if x is None else x for x in s["r_H"]] for s in it])
    C = np.array([[s["centroid"]["x_H"], s["centroid"]["y_H"]] for s in it])
    for i in range(len(R)):
        R[i] = fillnan(R[i])
    return zh, R, C


def target_r_about(card_t, Hc, zmin_c, zh_c, C_c):
    """Target outlines (sections of card_t, scaled to the current H) re-sampled as r(theta) about the CURRENT centroids C_c (m, per section level zh_c)."""
    zh_t, R_t, C_t = sections_grid(card_t)
    out = np.full((len(zh_c), NA), np.nan)
    for i, zh in enumerate(zh_c):
        j = int(np.argmin(np.abs(zh_t - zh)))
        if abs(zh_t[j] - zh) > 0.006:
            continue
        poly = poly_from_r(R_t[j] * Hc, C_t[j] * Hc)
        out[i] = polar([poly], C_c[i])
    return out


def regions_from(spec):
    return [s.strip() for s in spec.split(",") if s.strip()]


def fit_radial(object=None, target=None, regions="bust,glutes", strength=1.0, rounds=3, taper=0.025, save_card=None, **_):
    """LEGACY (v1.0 `fit`): radial section morph to a target card. Can leave ledges/creases at the window edge; prefer `fit` (height field)."""
    import bpy
    ob = bpy.data.objects[object]
    me = ob.data
    with open(target, "r", encoding="utf-8") as f:
        tgt = json.load(f)
    V, F = mesh_arrays(ob)
    M = np.array(ob.matrix_world)
    H = float(V[:, 2].max() - V[:, 2].min())
    zmin = float(V[:, 2].min())
    regs = regions_from(regions)
    zs = ZG[::2]
    cur0 = extract_card(V, F, radius=False)
    tl = tgt["landmarks"]
    cl = cur0["landmarks"]
    # --- region definitions: per (name, side): sign of x, front(+1)/back(-1), z range (H), x range found from the delta
    defs = []
    for rg in regs:
        if rg == "bust" and "bust_apex" in tl and "bust_apex" in cl:
            for s in "LR":
                if s in tl["bust_apex"] and s in cl["bust_apex"]:
                    lo = min(cl["underbust_fold"][s]["z_H"], tl["underbust_fold"][s]["z_H"]) - 0.03
                    hi = max(cl["bust_apex"][s]["z_H"], tl["bust_apex"][s]["z_H"]) + 0.12
                    defs.append(dict(name="bust_" + s, sgn=1 if s == "L" else -1, face=1, zlo=lo, zhi=hi, x0=-0.01))
        if rg in ("glutes", "glute") and "glute_apex" in tl and "glute_apex" in cl:
            for s in "LR":
                if s in tl["glute_apex"] and s in cl["glute_apex"]:
                    lo = min(cl["gluteal_fold"]["z_H"], tl["gluteal_fold"]["z_H"]) - 0.03
                    hi = max(cl["glute_apex"][s]["z_H"], tl["glute_apex"][s]["z_H"]) + 0.08
                    defs.append(dict(name="glute_" + s, sgn=1 if s == "L" else -1, face=-1, zlo=lo, zhi=hi, x0=-0.01))
    if not defs:
        return {"ok": False, "error": "no region found in both cards (regions=%s)" % regions}

    def section_state(Vx):
        lv, _fl = make_levels(Vx, F, H, zmin, zs)
        cs = np.array([stats(L)[1] if L else (np.nan, np.nan) for L in lv])
        R = np.array([polar(L, c) for L, c in zip(lv, cs)])
        return lv, cs, R

    lv, Cc, Rc = section_state(V)
    Rt = target_r_about(tgt, H, zmin, zs, Cc)
    delta = Rt - Rc
    px = Cc[:, 0:1] + Rc * np.cos(np.radians(TH))[None, :]       # current section point x for each cell
    zcell = np.repeat(zs[:, None], NA, 1)
    sinth = np.sin(np.radians(TH))[None, :] * np.ones((len(zs), 1))
    # windows: bounding box of significant delta per region
    for d in defs:
        cell = (d["sgn"] * px > d["x0"] * H) & (d["face"] * sinth > 0.05) & (zcell >= d["zlo"]) & (zcell <= d["zhi"]) & np.isfinite(delta)
        if not cell.any():
            d["box"] = None
            continue
        a = np.abs(np.where(cell, delta, 0))
        sig = cell & (a > 0.1 * a.max())
        xs = d["sgn"] * px[sig]
        zz = zcell[sig]
        d["box"] = (xs.min() / H, xs.max() / H, zz.min(), zz.max())
    defs = [d for d in defs if d["box"]]
    if not defs:
        return {"ok": True, "note": "target equals current in the regions (no significant delta)", "moved": 0}

    def weights(Vx, cs_i):
        z_h = (Vx[:, 2] - zmin) / H
        cx = np.interp(z_h, zs, Cc[:, 0])
        cy = np.interp(z_h, zs, Cc[:, 1])
        v = -(Vx[:, 1] - cy)
        W = np.zeros(len(Vx))
        hwid = np.interp(z_h, ZG, np.nan_to_num(arr(cur0["torso"]["front_halfwidth"]), nan=1.0)) * H
        for d in defs:
            x0, x1, z0, z1 = d["box"]
            xs = d["sgn"] * Vx[:, 0] / H
            t = taper
            wx = ss((xs - (x0 - t)) / t) * ss(((x1 + t) - xs) / t)
            wz = ss((z_h - (z0 - t)) / t) * ss(((z1 + t) - z_h) / t)
            rr = np.hypot(Vx[:, 0] - cx, v) + 1e-9
            wf = ss((d["face"] * v / rr - 0.02) / 0.06)       # angular face weight (flank included), not depth-from-centroid
            wa = ss((hwid + 0.004 * H - np.abs(Vx[:, 0])) / (0.004 * H))
            W = np.maximum(W, wx * wz * wf * wa)
        return W, z_h, cx, cy

    W, z_h, cx, cy = weights(V, None)
    act = (W > 1e-4) & (z_h >= zs[0]) & (z_h <= zs[-1])

    def region_rms(Rcur):
        res = {}
        for d in defs:
            x0, x1, z0, z1 = d["box"]
            m = (d["sgn"] * (Cc[:, 0:1] + Rcur * np.cos(np.radians(TH))[None, :]) / H > x0) & (d["sgn"] * (Cc[:, 0:1] + Rcur * np.cos(np.radians(TH))[None, :]) / H < x1)
            m &= (zcell >= z0) & (zcell <= z1) & (d["face"] * sinth > 0.05) & np.isfinite(Rt - Rcur)
            res[d["name"]] = float(np.sqrt(np.mean((Rt - Rcur)[m] ** 2)) * 1000) if m.any() else float("nan")
        return res

    def sag_rms(card_now):
        out = {}
        for key, edge in (("bust_L", "front"), ("bust_R", "front"), ("glute", "back")):
            if key in card_now["sagittal"] and key in tgt["sagittal"]:
                a = arr(card_now["sagittal"][key][edge])
                b = arr(tgt["sagittal"][key][edge])
                d = np.array([x for x in defs if x["name"].startswith(key.split("_")[0] + "_")])
                if not len(d):
                    continue
                z0 = min(x["box"][2] for x in d)
                z1 = max(x["box"][3] for x in d)
                m = np.isfinite(a) & np.isfinite(b) & (ZG >= z0) & (ZG <= z1)
                out[key + "_" + edge] = float(np.sqrt(np.mean((a[m] - b[m]) ** 2)) * H * 1000) if m.any() else float("nan")
        return out

    before_sec = region_rms(Rc)
    before_sag = sag_rms(cur0)
    Vn = V.copy()
    log = []
    for rd in range(int(rounds)):
        if rd > 0:
            lv, Cc, Rc = section_state(Vn)
            Rt = target_r_about(tgt, H, zmin, zs, Cc)
            delta = Rt - Rc
        D = np.nan_to_num(delta)
        zi = (z_h[act] - zs[0]) / (zs[1] - zs[0])
        th = (np.degrees(np.arctan2(-(Vn[act, 1] - np.interp(z_h[act], zs, Cc[:, 1])), Vn[act, 0] - np.interp(z_h[act], zs, Cc[:, 0]))) % 360.0) / 5.0
        dv = interp2(D, zi, th)
        ang = np.radians(th * 5.0)
        step = float(strength) * W[act] * dv
        Vn[np.nonzero(act)[0], 0] += step * np.cos(ang)
        Vn[np.nonzero(act)[0], 1] += step * (-np.sin(ang))
        z_h = (Vn[:, 2] - zmin) / H
        lv2, Cn, Rn = section_state(Vn)
        log.append({"round": rd + 1, "max_move_mm": round(float(np.abs(step).max() * 1000), 2), "sec_rms_mm": {k: round(v, 3) for k, v in region_rms(Rn).items()}})
        Cc_save = Cc
        Cc, Rc = Cn, Rn
        Rt = target_r_about(tgt, H, zmin, zs, Cc)
        delta = Rt - Rc
    after_sec = region_rms(Rc)
    if os.environ.get("SC_DEBUG"):
        E = (Rt - Rc) * 1000
        d0 = defs[0]
        x0, x1, z0, z1 = d0["box"]
        pxn = d0["sgn"] * (Cc[:, 0:1] + Rc * np.cos(np.radians(TH))[None, :]) / H
        mm = (pxn > x0) & (pxn < x1) & (zcell >= z0) & (zcell <= z1) & (d0["face"] * sinth > 0.05) & np.isfinite(E)
        print("DBG", d0["name"], "cells", int(mm.sum()))
        for k in range(0, NA, 4):
            c = mm[:, k]
            if c.any():
                print("DBG th", k * 5, "n", int(c.sum()), "rms", round(float(np.sqrt(np.mean(E[c, k] ** 2))), 2), "mean", round(float(E[c, k].mean()), 2))
        for i in range(0, len(zs), 2):
            c = mm[i]
            if c.any():
                print("DBG z", round(float(zs[i]), 3), "rms", round(float(np.sqrt(np.mean(E[i][c] ** 2))), 2))
    # write back (object space)
    Mi = np.linalg.inv(M)
    Vo = Vn @ Mi[:3, :3].T + Mi[:3, 3]
    me.vertices.foreach_set("co", Vo.ravel())
    me.update()
    cur1 = extract_card(Vn, F, radius=False)
    after_sag = sag_rms(cur1)
    if save_card:
        with open(save_card, "w", encoding="utf-8") as f:
            json.dump(cur1, f)
    moved = np.linalg.norm(Vn - V, axis=1)
    pct = {k: round(100 * (1 - after_sec[k] / before_sec[k]), 1) for k in before_sec if before_sec[k] and np.isfinite(before_sec[k])}
    return {"ok": True, "regions": [d["name"] for d in defs], "boxes_H": {d["name"]: [round(x, 4) for x in d["box"]] for d in defs},
            "sections_rms_mm": {"before": {k: round(v, 3) for k, v in before_sec.items()}, "after": {k: round(v, 3) for k, v in after_sec.items()}, "reduction_pct": pct},
            "sagittal_rms_mm": {"before": {k: round(v, 3) for k, v in before_sag.items()}, "after": {k: round(v, 3) for k, v in after_sag.items()}},
            "rounds": log, "moved_vertices": int((moved > 1e-6).sum()), "max_move_mm": round(float(moved.max() * 1000), 2),
            "metrics_after": {k: v for k, v in cur1["metrics"].items() if not k.endswith("_H")}}


# ----------------------------------------------------------------------------- plain Python: scale-target
def _interp_lin(zg, A, z):
    """A[nz,...] sampled at z (scalar array) linearly."""
    out = np.empty((len(z),) + A.shape[1:])
    for k, zz in enumerate(z):
        f = np.clip((zz - zg[0]) / (zg[1] - zg[0]), 0, len(zg) - 1)
        i = min(int(np.floor(f)), len(zg) - 2)
        t = f - i
        out[k] = A[i] * (1 - t) + A[i + 1] * t
    return out


def scale_bump(zh, R, C, z0, th0, zlo, zhi, dth, kd, ke):
    """Return R_new: bump = (r - wall) * Wz * Wtheta scaled by kd in depth and ke in z and theta about (z0, th0)."""
    nz = len(zh)
    tz = 0.02
    Wz = ss((zh - zlo) / tz) * ss((zhi - zh) / tz)
    dtheta = ((TH - th0 + 180) % 360) - 180
    # the bump must not cross the midline (the two sides would add up there and fill the cleft: the projection
    # is measured against the midline, so it would fall instead of rise): keep the widened support inside it
    dmid = min(abs(((th0 - 90 + 180) % 360) - 180), abs(((th0 - 270 + 180) % 360) - 180))
    dth = min(dth, max(dmid, 5.0) / max(ke, 1.0))
    Wt = ss((1 - np.abs(dtheta) / dth) / 0.4)
    lo = _interp_lin(zh, R, np.array([zlo]))[0]
    hi = _interp_lin(zh, R, np.array([zhi]))[0]
    t = np.clip((zh - zlo) / (zhi - zlo), 0, 1)[:, None]
    wall = lo[None, :] + (hi - lo)[None, :] * t
    b = (R - wall) * Wz[:, None] * Wt[None, :]
    zsrc = z0 + (zh - z0) / ke
    thsrc = th0 + dtheta / ke
    fi = (zsrc - zh[0]) / (zh[1] - zh[0])
    fj = (thsrc % 360.0) / 5.0
    bn = kd * interp2(b, fi[:, None] * np.ones((1, NA)), np.ones((nz, 1)) * fj[None, :])
    return R + (bn - b), b


def levels_from_sections(card, H):
    zh, R, C = sections_grid(card)
    out = []
    for zg in ZG:
        r = _interp_lin(zh, R, np.array([zg]))[0] * H
        c = _interp_lin(zh, C, np.array([zg]))[0] * H
        out.append([poly_from_r(r, c)] if np.isfinite(r).any() else [])
    return out


def card_from_sections(card, R_new, name, meta):
    H = card["frame"]["H"]
    tmp = json.loads(json.dumps(card))
    for i, s in enumerate(tmp["sections"]["items"]):
        s["r_H"] = [float(x) for x in R_new[i]]
    levels = levels_from_sections(tmp, H)
    return build_card(levels, H, card["frame"]["zmin"], name, None, card.get("source", ""), meta=meta)


def scale_target(card=None, out=None, bust_projection=None, glute_projection=None, xz_exponent=0.5, dtheta=40.0, **_):
    with open(card, "r", encoding="utf-8") as f:
        base = json.load(f)
    H = base["frame"]["H"]
    zh, R0, C = sections_grid(base)
    M0 = base["metrics"]
    L = base["landmarks"]
    todo = []
    if bust_projection is not None and "bust_apex" in L:
        todo.append(("bust", float(bust_projection), M0["bust_projection"], "bust_projection", L["bust_apex"], "bust"))
    if glute_projection is not None and "glute_apex" in L:
        todo.append(("glute", float(glute_projection), M0["glute_projection"], "glute_projection", L["glute_apex"], "glute"))
    R = R0.copy()
    info = []
    wins = []
    for kind, want, cur, mkey, aps, pre in todo:
        lowp = M0[pre + "_lower_pole_H"]
        upp = M0[pre + "_upper_pole_H"]
        z0 = float(np.mean([a["z_H"] for a in aps.values()]))
        zlo, zhi = z0 - max(lowp, 0.02) * 1.3, z0 + max(upp, 0.02) * 1.3
        sides = []
        for s, ap in aps.items():
            cxy = _interp_lin(zh, C, np.array([ap["z_H"]]))[0]
            sides.append((s, math.degrees(math.atan2(-(ap["y"]["norm"] - cxy[1]), ap["x"]["norm"] - cxy[0])) % 360))

        def build_R(kd):
            ke = max(kd, 1e-3) ** float(xz_exponent)
            Rn = R.copy()
            for s, th0 in sides:                      # both sides from the same start, so the pair stays symmetric
                Rs, _b = scale_bump(zh, R, C, z0, th0, zlo, zhi, dtheta, kd, ke)
                Rn += Rs - R
            return Rn, ke

        def proj(kd):
            Rn, ke = build_R(kd)
            return card_from_sections(base, Rn, "tmp", None)["metrics"].get(mkey, cur), Rn, ke

        k0, k1 = want / cur, 1.0
        g0, Rn, ke = proj(k0)
        g1 = cur
        for _it in range(10):                         # secant on kd
            if abs(g0 - want) < 2e-4:
                break
            if abs(g0 - g1) < 1e-9:
                break
            k2 = k0 + (want - g0) * (k0 - k1) / (g0 - g1)
            k1, g1 = k0, g0
            k0 = max(k2, 0.05)
            g0, Rn, ke = proj(k0)
        kd = k0
        R = Rn
        wins.append((zlo - 0.04 * ke, zhi + 0.04 * ke))
        info.append({"region": kind, "depth_scale": round(kd, 4), "xz_scale": round(ke, 4), "achieved_projection": round(g0, 5),
                     "theta0_deg": {s: round(t, 1) for s, t in sides}, "z_window_H": [round(zlo, 4), round(zhi, 4)]})
    meta = {"derived_from": os.path.basename(card), "scale_target": {"bust_projection": bust_projection, "glute_projection": glute_projection,
                                                                   "xz_exponent": xz_exponent, "regions": info},
            "apex_radius_estimated": True}
    tgt = card_from_sections(base, R, base.get("name", "") + "_target", meta)
    # outside the scaled windows keep the base curves exactly (the section rebuild is only used inside)
    if wins:
        zlo_all = min(w[0] for w in wins)
        zhi_all = max(w[1] for w in wins)
        outside = (ZG < zlo_all) | (ZG > zhi_all)
        for k in CURVES:
            a, b = arr(base["torso"][k]), arr(tgt["torso"][k])
            tgt["torso"][k] = cv(np.where(outside, a, b) * H, H)
    for kind, nm in (("bust", "bust_apex_radius"), ("glute", "glute_apex_radius")):
        v = M0.get(nm)
        r = [x for x in info if x["region"].startswith(kind)]
        if v and r:
            fac = np.mean([x["xz_scale"] ** 2 / x["depth_scale"] for x in r])
            tgt["metrics"][nm] = round(v * fac, 6)
            tgt["metrics"][nm + "_H"] = round(v * fac / H, 6)
        else:
            tgt["metrics"].pop(nm, None)
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(tgt, f)
    return {"ok": True, "out": out, "regions": info, "base_metrics": {k: M0.get(k) for k in ("bust_projection", "glute_projection", "bust_apex_radius", "glute_apex_radius")},
            "target_metrics": {k: tgt["metrics"].get(k) for k in ("bust_projection", "glute_projection", "bust_apex_radius", "glute_apex_radius", "bust_upper_pole", "bust_lower_pole")}}


# ----------------------------------------------------------------------------- plain Python: compare
CMP_CURVES = [("front_profile", ("torso", "front_profile")), ("back_profile", ("torso", "back_profile")),
              ("side_silhouette_front", ("torso", "side_silhouette_front")), ("side_silhouette_back", ("torso", "side_silhouette_back")),
              ("front_halfwidth", ("torso", "front_halfwidth")), ("bust_L front", ("sagittal", "bust_L", "front")), ("bust_L back", ("sagittal", "bust_L", "back")),
              ("bust_R front", ("sagittal", "bust_R", "front")), ("glute front", ("sagittal", "glute", "front")), ("glute back", ("sagittal", "glute", "back"))]


def _get(card, path):
    o = card
    for p in path:
        if not isinstance(o, dict) or p not in o:
            return None
        o = o[p]
    return o


def compare_cards(a, b):
    Ha = a["frame"]["H"]
    zg = ZG
    rows = []
    for nm, path in CMP_CURVES:
        ca, cb = _get(a, path), _get(b, path)
        if ca is None or cb is None:
            continue
        x, y = arr(ca), arr(cb)
        m = np.isfinite(x) & np.isfinite(y)
        if not m.any():
            continue
        d = (y - x)[m]
        i = int(np.argmax(np.abs(d)))
        rows.append({"curve": nm, "rms_mm": float(np.sqrt(np.mean(d ** 2)) * Ha * 1000), "rms_pctH": float(np.sqrt(np.mean(d ** 2)) * 100),
                     "max_mm": float(abs(d[i]) * Ha * 1000), "max_pctH": float(abs(d[i]) * 100), "max_z_H": float(zg[m][i]), "signed_at_max_mm": float(d[i] * Ha * 1000)})
    za, Ra, Ca = sections_grid(a)
    zb, Rb, Cb = sections_grid(b)
    n = min(len(za), len(zb))
    if n:
        d = (Rb[:n] - Ra[:n])
        for nm, lo, hi in (("sections r(theta) all", 0.40, 0.85), ("sections bust band 0.62-0.78", 0.62, 0.78), ("sections glute band 0.42-0.58", 0.42, 0.58)):
            m = (za[:n] >= lo - 1e-9) & (za[:n] <= hi + 1e-9)
            dd = d[m]
            if dd.size:
                ij = np.unravel_index(np.nanargmax(np.abs(dd)), dd.shape)
                rows.append({"curve": nm, "rms_mm": float(np.sqrt(np.nanmean(dd ** 2)) * Ha * 1000), "rms_pctH": float(np.sqrt(np.nanmean(dd ** 2)) * 100),
                             "max_mm": float(abs(dd[ij]) * Ha * 1000), "max_pctH": float(abs(dd[ij]) * 100), "max_z_H": float(za[:n][m][ij[0]]),
                             "signed_at_max_mm": float(dd[ij] * Ha * 1000), "note": "theta %d" % int(TH[ij[1]])})
    ma, mb = a.get("metrics", {}), b.get("metrics", {})
    mets = []
    for k in sorted(set(ma) | set(mb)):
        if k.endswith("_H") and k[:-2] in ma:
            continue
        va, vb = ma.get(k), mb.get(k)
        if isinstance(va, bool) or isinstance(vb, bool):
            mets.append((k, va, vb, None, None))
        elif va is not None and vb is not None:
            mets.append((k, va, vb, vb - va, (100 * (vb - va) / va) if va else None))
        else:
            mets.append((k, va, vb, None, None))
    return rows, mets


def compare_md(a, b, rows, mets, na, nb):
    out = ["# Shape card compare: A = %s  vs  B = %s" % (na, nb), "",
           "H(A) = %.4f m, H(B) = %.4f m. Deviation = B - A, in mm (of A's H) and %%H. z in z/H." % (a["frame"]["H"], b["frame"]["H"]), "",
           "| curve | RMS mm | RMS %H | max mm | max %H | z/H at max | signed at max mm |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append("| %s | %.2f | %.3f | %.2f | %.3f | %.3f%s | %+.2f |" % (r["curve"], r["rms_mm"], r["rms_pctH"], r["max_mm"], r["max_pctH"], r["max_z_H"],
                                                                         (" (" + r["note"] + ")") if r.get("note") else "", r["signed_at_max_mm"]))
    out += ["", "| metric | A | B | B - A | % |", "|---|---|---|---|---|"]
    f = lambda v: "-" if v is None else (str(v) if isinstance(v, bool) else "%.4f" % v)
    for k, va, vb, dv, pc in mets:
        out.append("| %s | %s | %s | %s | %s |" % (k, f(va), f(vb), "-" if dv is None else "%+.4f" % dv, "-" if pc is None else "%+.1f" % pc))
    return "\n".join(out) + "\n"


def _panel(dr, box, series, title, xlab, ylim, font):
    x0, y0, x1, y1 = box
    dr.rectangle(box, outline=(120, 120, 120), fill=(252, 252, 252))
    xs = np.concatenate([s[0][np.isfinite(s[0])] for s in series if np.isfinite(s[0]).any()])
    xlo, xhi = float(xs.min()), float(xs.max())
    pad = 0.06 * max(xhi - xlo, 1e-6)
    xlo, xhi = xlo - pad, xhi + pad
    zlo, zhi = ylim
    px = lambda v: x0 + 30 + (v - xlo) / (xhi - xlo) * (x1 - x0 - 45)
    pz = lambda z: y1 - 24 - (z - zlo) / (zhi - zlo) * (y1 - y0 - 50)
    for t in np.linspace(zlo, zhi, 6):
        dr.line([(x0 + 30, pz(t)), (x1 - 15, pz(t))], fill=(225, 225, 225))
        dr.text((x0 + 2, pz(t) - 5), "%.2f" % t, fill=(90, 90, 90), font=font)
    for t in np.linspace(xlo, xhi, 5):
        dr.line([(px(t), y0 + 22), (px(t), y1 - 24)], fill=(235, 235, 235))
        dr.text((px(t) - 14, y1 - 18), "%.3f" % t, fill=(90, 90, 90), font=font)
    for xv, zv, col, wd in series:
        pts = [(px(x), pz(z)) for x, z in zip(xv, zv) if np.isfinite(x)]
        if len(pts) > 1:
            dr.line(pts, fill=col, width=wd)
    dr.text((x0 + 36, y0 + 4), title, fill=(0, 0, 0), font=font)
    dr.text((x0 + 36, y0 + 13), xlab, fill=(90, 90, 90), font=font)


def compare_png(a, b, path, na="A", nb="B"):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.load_default()
    W, Hh = 4 * 470, 640
    im = Image.new("RGB", (W, Hh + 24), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    dr.text((8, 4), "A (blue) = %s    B (red) = %s    z/H vertical, y/H horizontal (front = left, -Y)" % (na, nb), fill=(0, 0, 0), font=font)
    CA, CB = (30, 90, 220), (220, 40, 40)

    def ser(pth):
        out = []
        for card, col in ((a, CA), (b, CB)):
            c = _get(card, pth)
            if c is None:
                continue
            out.append((arr(c), ZG, col, 2))
        return out

    def crop(series, lo, hi):
        o = []
        for x, z, col, wd in series:
            m = (z >= lo) & (z <= hi)
            o.append((x[m], z[m], col, wd))
        return o

    pan = []
    s1 = []
    for pth in (("torso", "front_profile"), ("torso", "back_profile")):
        s1 += ser(pth)
    for pth in (("torso", "side_silhouette_front"), ("torso", "side_silhouette_back")):
        for x, z, col, wd in ser(pth):
            s1.append((x, z, tuple(int(0.5 * c + 127) for c in col), 1))
    pan.append((crop(s1, 0.40, 0.85), "side profile (thick = midline, thin = side silhouette)", "y/H", (0.40, 0.85)))
    pan.append((crop(ser(("torso", "front_halfwidth")), 0.40, 0.85), "front half-width", "x/H", (0.40, 0.85)))
    s3 = ser(("sagittal", "bust_L", "front")) + ser(("sagittal", "bust_L", "back"))
    pan.append((crop(s3, 0.58, 0.85), "bust sagittal (x = bust_x L)", "y/H", (0.58, 0.85)))
    s4 = ser(("sagittal", "glute", "back")) + ser(("sagittal", "glute", "front"))
    pan.append((crop(s4, 0.40, 0.65), "glute sagittal (x = glute_x)", "y/H", (0.40, 0.65)))
    for i, (s, t, xl, yl) in enumerate(pan):
        if s and any(np.isfinite(q[0]).any() for q in s):
            _panel(dr, (i * 470 + 4, 24, i * 470 + 466, Hh), s, t, xl, yl, font)
    im.save(path)
    return path


def compare(a=None, b=None, out=None, png=None, **_):
    A = json.load(open(a, "r", encoding="utf-8"))
    B = json.load(open(b, "r", encoding="utf-8"))
    rows, mets = compare_cards(A, B)
    na, nb = os.path.basename(a), os.path.basename(b)
    md = compare_md(A, B, rows, mets, na, nb)
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(md)
    if png:
        compare_png(A, B, png, na, nb)
    return {"ok": True, "report": out, "png": png, "rows": rows, "metrics": [(k, va, vb) for k, va, vb, _d, _p in mets],
            "max_rms_mm": max([r["rms_mm"] for r in rows] or [0.0])}


# ----------------------------------------------------------------------------- CLI
# ----------------------------------------------------------------------------- v1.1 fit: height field over a smooth wall
# Outward height Yo(x, z): front sheet Yo = -y, back sheet Yo = +y (bigger = further out). For a region box Omega the WALL W is the
# biharmonic (thin-plate) inpainting of Yo from the data outside Omega, so it follows the fold, chest wall and midline and carries no
# bump. The BUMP is B = Yo - W inside Omega (0 outside). New surface: Yo' = Yo + T * (k * B(c + (p - c - lift) / s) - B), s = k**(1/3),
# T = C1 (smootherstep) taper, exactly 0 on the box edge (fold, sternum strip |x| < 1.5 cm, armpit/hip, cleft). Wall and midline never move.
MID_STRIP = 0.015      # m: glutes only (cleft); the bust no longer pins a strip (v1.2)
MEDIAL_FRAC = 0.75
DV_RELAX_PASSES = int(os.environ.get("SC_DV_PASSES", "12"))      # graph relaxation of dV (v1.3: 12)
LOW_TAPER_MULT = float(os.environ.get("SC_LOW_TAPER", "1.0"))    # underbust lower taper width multiple (v1.2: 1.0)
APEX_METHOD = os.environ.get("SC_APEX_METHOD", "fair2d")       # fair2d = height-field fairing in the patch frame (v1.4 default) | fair = 3D X-fairing (v1.3)
APEX_RINGS = int(os.environ.get("SC_APEX_RINGS", "3"))          # v1.5: fixed outer vertex rings of the apex fairing (v1.4: 2)
AREOLA_R = 0.015        # m, areola radius of the female_high base (shape_scan cone blob r 14-16 mm); smooth-apex radius = --radius-mult x this
APEX_R_FRAC = 0.35     # apex patch radius / equivalent breast base radius (0.42 was tried: the patch then reaches the steep flank and leaves a wall there)     # bust medial taper width as a fraction of the apex |x|


def _bilin(G, x0, z0, h, X, Z, fill=0.0):
    """Bilinear sample of G[iz, ix] (origin x0, z0, step h) at X, Z; `fill` outside the grid."""
    fx, fz = (np.asarray(X, float) - x0) / h, (np.asarray(Z, float) - z0) / h
    ok = (fx >= 0) & (fz >= 0) & (fx <= G.shape[1] - 1) & (fz <= G.shape[0] - 1)
    i0 = np.clip(np.floor(fx).astype(int), 0, G.shape[1] - 2)
    j0 = np.clip(np.floor(fz).astype(int), 0, G.shape[0] - 2)
    tx, tz = np.clip(fx - i0, 0, 1), np.clip(fz - j0, 0, 1)
    v = (G[j0, i0] * (1 - tx) * (1 - tz) + G[j0, i0 + 1] * tx * (1 - tz) + G[j0 + 1, i0] * (1 - tx) * tz + G[j0 + 1, i0 + 1] * tx * tz)
    return np.where(ok, v, fill)


def _fill_nan_grid(G, iters=60):
    G = np.array(G, float)
    bad = ~np.isfinite(G)
    if not bad.any():
        return G
    if bad.all():
        return np.zeros_like(G)
    G[bad] = np.nanmean(G)
    for _ in range(iters):
        P = np.pad(G, 1, mode="edge")
        avg = 0.25 * (P[:-2, 1:-1] + P[2:, 1:-1] + P[1:-1, :-2] + P[1:-1, 2:])
        G[bad] = avg[bad]
    return G


def biharmonic_fill(Y, unk):
    """Wall: solve (laplacian^2) W = 0 on the nodes `unk` (bool grid, every unknown >= 2 cells from the array edge); the other nodes of Y are data."""
    Y = np.array(Y, float)
    ids = np.argwhere(unk)
    idx = -np.ones(Y.shape, int)
    idx[unk] = np.arange(len(ids))
    n = len(ids)
    A = np.zeros((n, n))
    b = np.zeros(n)
    st = [(0, 0, 20.0), (0, 1, -8.0), (0, -1, -8.0), (1, 0, -8.0), (-1, 0, -8.0), (1, 1, 2.0), (1, -1, 2.0), (-1, 1, 2.0), (-1, -1, 2.0),
          (0, 2, 1.0), (0, -2, 1.0), (2, 0, 1.0), (-2, 0, 1.0)]
    for r, (j, i) in enumerate(ids):
        for dj, di, w in st:
            q = idx[j + dj, i + di]
            if q >= 0:
                A[r, q] += w
            else:
                b[r] -= w * Y[j + dj, i + di]
    W = Y.copy()
    W[unk] = np.linalg.solve(A, b)
    return W


def laplace_fill(Y, unk):
    """Membrane wall: solve laplacian W = 0 on `unk` with the other nodes of Y as data (values only, no boundary slope)."""
    Y = np.array(Y, float)
    ids = np.argwhere(unk)
    idx = -np.ones(Y.shape, int)
    idx[unk] = np.arange(len(ids))
    n = len(ids)
    A = np.zeros((n, n))
    b = np.zeros(n)
    for r, (j, i) in enumerate(ids):
        A[r, r] = 4.0
        for dj, di in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            q = idx[j + dj, i + di]
            if q >= 0:
                A[r, q] -= 1.0
            else:
                b[r] += Y[j + dj, i + di]
    W = Y.copy()
    W[unk] = np.linalg.solve(A, b)
    return W


def _smooth_grid(G, n=2):
    for _ in range(n):
        P = np.pad(G, 1, mode="edge")
        G = (P[:-2, 1:-1] + 2 * P[1:-1, 1:-1] + P[2:, 1:-1]) / 4.0
        P = np.pad(G, 1, mode="edge")
        G = (P[1:-1, :-2] + 2 * P[1:-1, 1:-1] + P[1:-1, 2:]) / 4.0
    return G


def max_curvature(Yo, h, mask, n_smooth=2):
    """Largest |principal curvature| (1/m) of the smoothed height field over `mask`: the crease measure (lower = no sharp edge)."""
    G = _smooth_grid(np.array(Yo, float), n_smooth)
    gz, gx = np.gradient(G, h)
    gxz, gxx = np.gradient(gx, h)
    gzz = np.gradient(gz, h, axis=0)
    w = (1.0 + gx * gx + gz * gz) ** 1.5
    # |eigenvalue|max of the Hessian = |mean| + radius (Hessian scaled by the surface metric, small-slope form)
    m = (0.5 * np.abs(gxx + gzz) + np.sqrt(0.25 * (gxx - gzz) ** 2 + gxz ** 2)) / w
    return float(np.nanmax(np.where(mask, m, np.nan)))


def _taper(xa, za, box, taper, wm=None, wz_up=None):
    """C1 taper (smootherstep: zero 1st and 2nd derivative at the edge), 0 on the box edge, 1 deeper than the taper width. xa = |x| grid (nx,), za (nz,).
    Medial edge width `wm` (default 2 cm; the bust passes ~0.75 x apex x so the taper runs to the midline); upper edge width `wz_up` (default = lower)."""
    xlo, xhi, zlo, zhi = box           # xhi: per-row array (nz,) (lateral edge follows the torso cap) or a scalar
    xhi = np.broadcast_to(np.asarray(xhi, float), za.shape)
    wm = min(0.02 if wm is None else wm, 0.5 * float((xhi - xlo).min()))
    wl = np.maximum(taper * (xhi - xlo), 0.01)
    wz = max(taper * (zhi - zlo), 0.01)
    wzu = wz if wz_up is None else max(wz, wz_up)
    tx = ss((xa[None, :] - xlo) / wm) * ss((xhi[:, None] - xa[None, :]) / wl[:, None])
    # v1.3: with an upper width given (bust) the LOWER (underbust fold) taper is 1.6x wider: softer fold, the fold line (zero of T) stays at zlo
    wzl = wz if wz_up is None else min(LOW_TAPER_MULT * wz, 0.5 * (zhi - zlo))
    tz = ss((za - zlo) / wzl) * ss((zhi - za) / wzu)
    return tz[:, None] * tx


def _cast_grid(bvh, xs, zs, front):
    from mathutils import Vector
    G = np.full((len(zs), len(xs)), np.nan)
    d = Vector((0, 1, 0)) if front else Vector((0, -1, 0))
    y0 = -3.0 if front else 3.0
    for j, z in enumerate(zs):
        for i, x in enumerate(xs):
            hit = bvh.ray_cast(Vector((float(x), y0, float(z))), d, 6.0)
            if hit[0] is not None:
                G[j, i] = -hit[0].y if front else hit[0].y
    return G


def _build_bvh(V, F):
    from mathutils.bvhtree import BVHTree
    return BVHTree.FromPolygons([tuple(map(float, v)) for v in V], [tuple(int(i) for i in f) for f in F])


def _region_boxes(card, H, zmin, capf, regions):
    """Natural boxes (xlo, xhi, zlo, zhi) in metres per (region, side) from the card: fold -> upper pole, midline strip -> armpit/hip."""
    lm, me = card["landmarks"], card["metrics"]
    out = {}
    if "bust" in regions and "bust_apex" in lm:
        for s, a in lm["bust_apex"].items():
            xc, za = abs(scal(a["x"], "raw")), zmin + a["z_H"] * H
            zf =zmin + lm["underbust_fold"][s]["z_H"] * H
            # headroom above the natural upper pole: the footprint grows with k**(1/3) and the rim must leave the wall gently
            zlo, zhi = zf - 0.012, min(za + 1.7 * me.get("bust_upper_pole", 0.08) + 0.015, zmin + 0.80 * H)
            xhi = xc + 1.5 * xc                           # generous: the per-row cap below trims it at the armpit / waist
            # v1.2: the box runs to the midline (no pinned strip); the medial C1 taper is wide (set in fit) so both fields meet in a soft valley
            out[("bust", s)] = dict(box=(0.0, xhi, zlo, zhi), xc=xc, za=za, sgn=1.0 if s == "L" else -1.0, front=True, capk=0.95, wm_frac=MEDIAL_FRAC, wz_up=0.08)
    if "glutes" in regions and "glute_apex" in lm:
        gf = zmin + lm["gluteal_fold"]["z_H"] * H
        for s, a in lm["glute_apex"].items():
            xc, za = abs(scal(a["x"], "raw")), zmin + a["z_H"] * H
            zlo, zhi = gf - 0.01, min(za + me.get("glute_upper_pole", 0.12) + 0.01, zmin + 0.625 * H)
            xhi = 0.30                                     # clipped per row by 0.97 * torso cap (hip / outer thigh)
            out[("glutes", s)] = dict(box=(MID_STRIP, xhi, zlo, zhi), xc=xc, za=za, sgn=1.0 if s == "L" else -1.0, front=False, capk=0.97)
    return out


def _cap_fn(levels, H, zmin):
    ext = np.array([max([np.abs(p[:, 0]).max() for p in L]) if L else np.nan for L in levels])
    ext = fillnan(ext)
    zs = zmin + ZG * H
    return lambda z: np.interp(z, zs, ext)


def _quad_patch(Y, xa, za, centre, r):
    """(v1.2, superseded in v1.3 by `fair_patch` on the mesh; kept only for the grid report) apex REPLACEMENT: quadric least squares fitted to the ring r..1.6 r just outside the patch (on a lightly smoothed Y), then
    -> (P, w): P = the fitted quadric over the whole grid, w = 1 inside 0.65 r falling C1 (smootherstep) to 0 at r. New surface = Y + w (P - Y):
    inside 0.65 r nothing of the old nipple / areola is left; between 0.65 r and r it blends into the unchanged surface."""
    X, Z = np.meshgrid(xa, za)
    dx, dz = X - centre[0], Z - centre[1]
    D = np.hypot(dx, dz)
    Ys = _smooth_grid(np.array(Y, float), 2)
    ring = (D >= r) & (D <= 1.3 * r) & np.isfinite(Ys)
    if ring.sum() < 12:
        return Y, np.zeros_like(Y), None
    Bm = np.stack([np.ones(ring.sum()), dx[ring], dz[ring], dx[ring] ** 2, dx[ring] * dz[ring], dz[ring] ** 2], 1)
    c, *_ = np.linalg.lstsq(Bm, Ys[ring], rcond=None)
    P = c[0] + c[1] * dx + c[2] * dz + c[3] * dx ** 2 + c[4] * dx * dz + c[5] * dz ** 2
    # boundary match: the quadric misses the real surface at the patch rim by a few mm (the breast is no quadric); the residual Ys - P is
    # carried inside by a biharmonic fill (C1 with the data outside), so the replacement meets the old surface without a lip. Inside it is
    # quadric + a smooth low-order correction; nothing of the nipple / areola detail survives (the fill never sees the nodes inside).
    unk = D < r + 1.5 * (xa[1] - xa[0])
    unk[:3, :] = unk[-3:, :] = False
    unk[:, :3] = unk[:, -3:] = False
    if unk.sum() > 4:
        E = _fill_nan_grid(np.where(np.isfinite(Ys), Ys - P, np.nan))
        E = biharmonic_fill(E, unk)
        P = _smooth_grid(np.where(unk, P + E, P), 3)
    w = ss((r - D) / (0.35 * r))
    return P, w, float(np.sqrt(np.mean((Bm @ c - Ys[ring]) ** 2)))


def curvature_field(Yo, h, n_smooth=2):
    """Largest |principal curvature| (1/m) of the smoothed height field at every node (the field behind `max_curvature`)."""
    G = _smooth_grid(np.array(Yo, float), n_smooth)
    gz, gx = np.gradient(G, h)
    gxz, gxx = np.gradient(gx, h)
    gzz = np.gradient(gz, h, axis=0)
    w = (1.0 + gx * gx + gz * gz) ** 1.5
    return (0.5 * np.abs(gxx + gzz) + np.sqrt(0.25 * (gxx - gzz) ** 2 + gxz ** 2)) / w


def apex_patch_metrics(Y, xa, za, h, centre, r, mask_breast):
    """Gate numbers inside the apex patch of a height grid: max curvature / mean curvature of the breast (<= 1.5), and the biggest local
    bump (height above its own 15 mm low-pass, mm; ~ a feature of radius < 15 mm)."""
    X, Z = np.meshgrid(xa, za)
    D = np.hypot(X - centre[0], Z - centre[1])
    inp = D <= r
    cf = curvature_field(Y, h)
    mean_c = float(np.nanmean(np.where(mask_breast & ~inp, cf, np.nan)))
    low = _smooth_grid(np.array(Y, float), 8)
    bump = np.where(D <= 0.7 * r, Y - low, np.nan)
    return {"patch_r_mm": 1000.0 * r, "patch_centre_xz": [round(float(centre[0]), 4), round(float(centre[1]), 4)], "patch_curv_max": float(np.nanmax(np.where(inp, cf, np.nan))), "breast_curv_mean": mean_c,
            "patch_curv_ratio": float(np.nanmax(np.where(inp, cf, np.nan)) / mean_c) if mean_c > 0 else float("nan"),
            "patch_bump_mm": float(1000.0 * np.nanmax(np.abs(bump)))}


def _cot_stiffness(P3, T, n):
    """Cotangent stiffness of the 3D triangulation: edge list (i, j, w) and lumped vertex areas. Weights are clamped >= 0 (obtuse triangles) so
    the system stays an M-matrix."""
    a, b, c = P3[T[:, 0]], P3[T[:, 1]], P3[T[:, 2]]

    def cot(u, v):
        cr_ = np.linalg.norm(np.cross(u, v), axis=1)
        return (u * v).sum(1) / np.maximum(cr_, 1e-18)
    # cotangent at vertex 0 weights edge (1,2), at 1 -> edge (2,0), at 2 -> edge (0,1)
    c0, c1, c2 = cot(b - a, c - a), cot(c - b, a - b), cot(a - c, b - c)
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    I = np.concatenate([T[:, 1], T[:, 2], T[:, 0]])
    J = np.concatenate([T[:, 2], T[:, 0], T[:, 1]])
    W = 0.5 * np.concatenate([c0, c1, c2])
    lo, hi = np.minimum(I, J), np.maximum(I, J)
    key = lo * n + hi
    uk, inv = np.unique(key, return_inverse=True)
    # clamp: >= 0 (obtuse triangles) and <= 4 (sliver triangles of the nipple wall: the cotangent explodes and ruins the conditioning)
    w = np.clip(np.bincount(inv, W, minlength=len(uk)), 1e-6, 4.0)
    ei, ej = uk // n, uk % n
    M = np.bincount(T.ravel(), np.repeat(area / 3.0, 3), minlength=n)
    return ei, ej, w, M


def fair_patch(P, F, cand, Dp, r, rings=2, tol=1e-9, maxit=30000, lam=None, frame=None):
    """v1.3 apex fairing ON THE MESH (no grid, no height field). P (n,3): vertex positions in metres; F triangles; cand bool (n,): vertices of the
    sheet near the apex; Dp (n,): distance of each vertex from the patch axis (m); r = patch radius. Interior = candidates with Dp < r; the
    `rings` vertex rings just outside (graph hops) are FIXED = Dirichlet position + slope (C1). Solves the bi-Laplacian (K M^-1 K) X = 0 on the
    interior (X = all three coordinates; cotangent weights of the 3D mesh) by conjugate gradient (numpy only) from the harmonic solution; a
    nipple's overhang needs no projection this way. -> (idx of interior vertices, new positions m (k,3), info)."""
    n = len(P)
    off0 = P[cand].mean(0) * 1000.0
    X3 = P * 1000.0 - off0                                                    # mm, centred
    if frame is not None:       # v1.4 height-field fairing: coordinates (u, v, h) in the patch frame; stiffness from the PLANAR (u, v) triangulation; only h is solved
        rel = (P - frame["c"]) * 1000.0
        X3 = np.stack([rel @ frame["u"], rel @ frame["v"], rel @ frame["n"]], 1)
        off0 = np.zeros(3)
    nc = 1 if frame is not None else 3
    inner = cand & (Dp < r)
    Fc = F[cand[F].all(1)]
    cur = inner.copy()
    ring_of = np.zeros(n, int)
    e = np.concatenate([Fc[:, [0, 1]], Fc[:, [1, 2]], Fc[:, [2, 0]]])
    e = np.concatenate([e, e[:, ::-1]])
    for k in range(1, rings + 1):
        nb = np.zeros(n, bool)
        nb[e[cur[e[:, 0]], 1]] = True
        new = nb & ~cur
        ring_of[new] = k
        cur = cur | new
    sel = cur
    ids = np.nonzero(sel)[0]
    loc = -np.ones(n, int)
    loc[ids] = np.arange(len(ids))
    Ts = loc[Fc[sel[Fc].all(1)]]
    m = len(ids)
    Xs = X3[ids].copy()
    if frame is not None:
        Xs[:, 2] = 0.0
    ei, ej, w, M = _cot_stiffness(Xs, Ts, m)
    M = np.maximum(M, 0.3 * np.median(M[M > 0]))        # lumped areas of sliver vertices floored: keeps the system well conditioned
    isint = inner[ids]
    ui = np.nonzero(isint)[0]
    hb = X3[ids][:, 2:3].copy() if frame is not None else X3[ids].copy()

    def K(v):                                            # v (m,nc)
        d = w[:, None] * (v[ei] - v[ej])
        return np.stack([np.bincount(ei, d[:, a], minlength=m) - np.bincount(ej, d[:, a], minlength=m) for a in range(v.shape[1])], 1)

    lamM = (np.zeros(m) if lam is None else lam[ids]) * M          # blend band: soft pull to the original (0 inside the patch)

    def A(vu):
        v = np.zeros((m, nc))
        v[ui] = vu
        return K(K(v) / M[:, None])[ui] + lamM[ui, None] * vu

    def Kuu(vu):
        v = np.zeros((m, nc))
        v[ui] = vu
        return K(v)[ui]

    # Jacobi preconditioner: diag(K M^-1 K)_i = K_ii^2 / M_i + sum_j w_ij^2 / M_j (+ lamM)
    kd = np.bincount(ei, w, minlength=m) + np.bincount(ej, w, minlength=m)
    dA = kd ** 2 / M + np.bincount(ei, w ** 2 / M[ej], minlength=m) + np.bincount(ej, w ** 2 / M[ei], minlength=m) + lamM
    dA = np.maximum(dA, 1e-30)[ui, None]

    def cg(op, b, x0, tol_, nmax, dg=None):              # column-wise (Jacobi-preconditioned) conjugate gradient
        pc = (lambda x: x) if dg is None else (lambda x: x / dg)
        xs = x0.copy()
        rr = b - op(xs)
        zz = pc(rr)
        pp = zz.copy()
        bn = np.maximum(np.linalg.norm(b, axis=0), 1e-30)
        it = 0
        for it in range(1, nmax + 1):
            Ap = op(pp)
            rd = (rr * zz).sum(0)
            al = rd / np.maximum((pp * Ap).sum(0), 1e-30)
            xs = xs + al * pp
            rn = rr - al * Ap
            if (np.linalg.norm(rn, axis=0) < tol_ * bn).all():
                break
            zn = pc(rn)
            pp = zn + ((rn * zn).sum(0) / np.maximum(rd, 1e-30)) * pp
            rr, zz = rn, zn
        return xs, it

    vb = hb.copy()
    vb[ui] = 0.0
    b = -K(K(vb) / M[:, None])[ui] + lamM[ui, None] * hb[ui]
    xh, _ = cg(Kuu, -K(vb)[ui], np.zeros((len(ui), nc)), 1e-10, 4000)       # harmonic start: removes the long-wavelength error cheaply
    if len(ui) <= 3000:                               # direct solve (dense, BLAS): exact, no CG stagnation on sliver triangles
        Kd = np.zeros((m, m))
        np.add.at(Kd, (ei, ei), w)
        np.add.at(Kd, (ej, ej), w)
        np.add.at(Kd, (ei, ej), -w)
        np.add.at(Kd, (ej, ei), -w)
        Ku = Kd[ui]
        Ad = Ku @ (Kd[:, ui] / M[:, None])
        Ad[np.arange(len(ui)), np.arange(len(ui))] += lamM[ui]
        del Kd
        xs = np.linalg.solve(0.5 * (Ad + Ad.T), b)
        it = 0
    else:
        xs, it = cg(A, b, xh, tol, maxit, dA)
    resid = float((np.linalg.norm(b - A(xs), axis=0) / np.maximum(np.linalg.norm(b, axis=0), 1e-30)).max())
    dmax = float(np.linalg.norm(xs - hb[ui], axis=1).max())
    if frame is not None:           # back to world: (u, v) kept, h solved
        Xw = frame["c"] + (X3[ids][ui, 0:1] * frame["u"] + X3[ids][ui, 1:2] * frame["v"] + xs * frame["n"]) / 1000.0
    else:
        Xw = (xs + off0) / 1000.0
    return ids[ui], Xw, dict(n_int=int(len(ui)), n_fixed=int(m - len(ui)), iters=it, rel_residual=resid,
                             edge_mm=float(np.sqrt(np.median(M) * 2.3)), max_dz_mm=dmax)


def _vnormals(V, F):
    """Area-weighted vertex normals."""
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    vn = np.stack([np.bincount(F.ravel(), np.repeat(fn[:, a], 3), minlength=len(V)) for a in range(3)], 1)
    return vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-18)


def _reach(F, n, seed, allowed):
    """Vertices connected to `seed` through edges whose both ends are `allowed` (edge-flood, vectorised)."""
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    e = np.concatenate([e, e[:, ::-1]])
    e = e[allowed[e[:, 0]] & allowed[e[:, 1]]]
    reach = np.zeros(n, bool)
    reach[seed] = True
    while True:
        new = np.zeros(n, bool)
        new[e[reach[e[:, 0]], 1]] = True
        new &= ~reach
        if not new.any():
            return reach
        reach |= new


def apex_frame(V, F, bvh, sgn, front, centre, r):
    """Patch frame (world): c = surface point under the nipple, n = the surface normal of the ring 1.0 r..1.4 r around it (best-fit plane,
    a ptotic nipple points down / out, not straight forward), u, v = tangent axes. The patch is faired as a height field over THIS plane, so
    the steep flank never sits at a grazing angle."""
    so = -1.0 if front else 1.0
    n0 = np.array([0.0, so, 0.0])
    hit = _cast_grid(bvh, [sgn * centre[0]], [centre[1]], front)[0, 0]
    c3 = np.array([sgn * centre[0], so * hit, centre[1]])
    d = np.linalg.norm(V - c3, axis=1)
    seed = int(np.argmin(d))
    reach = _reach(F, len(V), seed, d < 1.6 * r)
    vn = _vnormals(V, F)
    ring = reach & (d >= 1.0 * r) & (d <= 1.4 * r) & (vn @ n0 > 0.5)
    Q = V[ring] - V[ring].mean(0)
    w, ev = np.linalg.eigh(Q.T @ Q)
    n = ev[:, 0] * (1.0 if ev[:, 0] @ n0 > 0 else -1.0)
    u = np.cross(n, [0.0, 0.0, 1.0])
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    return dict(c=c3, u=u, v=v, n=n, n_ring=int(ring.sum()), tilt_deg=float(np.degrees(np.arccos(np.clip(n @ n0, -1, 1)))))


def _gauss1(a, sig, axis):
    """Gaussian low-pass along `axis` (sigma in samples), reflect padding."""
    rad = int(3 * sig) + 1
    k = np.exp(-0.5 * (np.arange(-rad, rad + 1) / sig) ** 2)
    k /= k.sum()
    pad = [(0, 0)] * a.ndim
    pad[axis] = (rad, rad)
    ap = np.pad(a, pad, mode="reflect")
    return np.apply_along_axis(lambda v: np.convolve(v, k, mode="valid"), axis, ap)


def _cast_frame(bvh, fr, us, vs):
    """Height along the frame normal (m) of the first surface hit by rays shot down -n from 0.15 m above the plane; NaN = miss."""
    c, u, v, n = fr["c"], fr["u"], fr["v"], fr["n"]
    out = np.full((len(vs), len(us)), np.nan)
    for j, b in enumerate(vs):
        for i, a in enumerate(us):
            o = c + a * u + b * v + 0.15 * n
            loc, _nn, _idx, _d = bvh.ray_cast(tuple(o), tuple(-n))
            if loc is not None:
                out[j, i] = (np.array(loc) - c) @ n
    return out


def apex_gate(bvh, fr, r, step=0.001):
    """v1.3 gates on the REAL mesh, mm: height along the patch normal cast on a fine grid (default 1 mm) around the apex; residual = surface minus
    its 15 mm low-pass (Gaussian sigma 7.5 mm). Returns hp_rms_in (inside 0.7 r), hp_rms_off (annulus 1.15 r..1.7 r = the breast without the
    areola), bump_mm (max |residual| inside 0.7 r), off_max_mm, rim_ridge_mm (per azimuth sector: radial profile minus its own 15 mm low-pass,
    max |.| within 4 mm of the patch edge; worst sector)."""
    half = 1.7 * r + 0.03
    xs = np.arange(-half, half + 1e-9, step)
    zs = xs.copy()
    centre = (0.0, 0.0)
    G0 = _cast_frame(bvh, fr, xs, zs) * 1000.0
    sig = 7.5e-3 / step
    # valid = a hit on the breast sheet that is not the steep flank / silhouette (|slope| < 0.8): the low-pass is a normalised convolution over
    # valid nodes only, so the flank cannot leak into the residual
    gz, gx = np.gradient(np.where(np.isfinite(G0), G0, 0.0), step * 1000.0)
    val = np.isfinite(G0) & (np.hypot(gx, gz) < 0.8)
    Gv = np.where(val, G0, 0.0)
    wv = val.astype(float)
    den = _gauss1(_gauss1(wv, sig, 0), sig, 1)
    LP = _gauss1(_gauss1(Gv, sig, 0), sig, 1) / np.maximum(den, 1e-9)
    ok = val & (den > 0.5)
    HP = np.where(ok, G0 - LP, np.nan)
    # v1.4 curvature-free residual: a Gaussian low-pass of a DOME lies sigma^2*kappa/2 below it (~1 mm on a bust), so a perfectly smooth breast
    # scored bump 2 mm in v1.3. (I - LP)^2 G = G - 2 LP + LP(LP) removes that bias (error O(sigma^4)) and keeps nipple-scale relief.
    LPv = np.where(val, LP, 0.0)
    LP2 = _gauss1(_gauss1(LPv, sig, 0), sig, 1) / np.maximum(den, 1e-9)
    HPc = np.where(ok, G0 - 2.0 * LP + LP2, np.nan)
    X, Z = np.meshgrid(xs, zs)
    D = np.hypot(X - centre[0], Z - centre[1])
    ins, off = (D <= 0.7 * r) & ok, (D >= 1.15 * r) & (D <= 1.7 * r) & ok
    # rim ridge: per azimuth sector, radial profile minus its 15 mm low-pass; max |.| within 4 mm of the patch edge (sectors fully on the sheet)
    nb = int(1.6 * r / step)
    ang = np.arctan2(Z - centre[1], X - centre[0])
    ns = 24
    si = np.minimum(((ang + math.pi) / (2 * math.pi) * ns).astype(int), ns - 1)
    bi = np.minimum((D / step).astype(int), nb)
    rho = np.arange(nb) * step
    rim, nsec, rimc = 0.0, 0, 0.0
    for s in range(ns):
        m = (si == s) & val
        cnt = np.bincount(bi[m], minlength=nb + 1)[:nb].astype(float)
        sm = np.bincount(bi[m], G0[m], minlength=nb + 1)[:nb]
        band = np.abs(rho - r) <= 0.015
        span = (rho > 0.15 * r) & (rho <= 1.5 * r)
        if (cnt[band] < 0.5).any() or (cnt[span] > 0.5).mean() < 0.85:     # sector must cover the rim and most of the profile
            continue
        pf = sm / np.maximum(cnt, 1.0)
        wgt = (cnt > 0.5).astype(float)
        lp = _gauss1(pf * wgt, sig, 0) / np.maximum(_gauss1(wgt, sig, 0), 1e-9)
        rim = max(rim, float(np.abs((pf - lp)[np.abs(rho - r) <= 0.004]).max()))
        lp2 = _gauss1(lp * wgt, sig, 0) / np.maximum(_gauss1(wgt, sig, 0), 1e-9)
        rimc = max(rimc, float(np.abs((pf - 2.0 * lp + lp2)[np.abs(rho - r) <= 0.004]).max()))
        nsec += 1
    nan = float("nan")
    return dict(hp_rms_in_mm=float(np.sqrt(np.nanmean(HP[ins] ** 2))), hp_rms_off_mm=float(np.sqrt(np.nanmean(HP[off] ** 2))),
                bump_mm=float(np.nanmax(np.abs(HP[ins]))), off_max_mm=float(np.nanmax(np.abs(HP[off]))), rim_ridge_mm=rim if nsec else nan, rim_sectors=nsec,
                # curvature-free versions (v1.4): the acceptance numbers
                c_hp_rms_in_mm=float(np.sqrt(np.nanmean(HPc[ins] ** 2))), c_hp_rms_off_mm=float(np.sqrt(np.nanmean(HPc[off] ** 2))),
                c_bump_mm=float(np.nanmax(np.abs(HPc[ins]))), c_off_max_mm=float(np.nanmax(np.abs(HPc[off]))), c_rim_ridge_mm=rimc if nsec else nan)


def _edit_field(Yo, W, box, xa, za, h, k, lift, taper, smooth_apex, apex_hint, wm=None, wz_up=None, info=None):
    """-> new outward height grid. Bump = Yo - W inside the box; delta = T * (k * B(scaled footprint) - B); then (smooth_apex) the apex patch is
    REPLACED by a fitted quadric. `info` (dict) receives the patch pieces: Ypre (before the patch), P, wp (= T * w), centre, r, Rb."""
    xlo, xhi, zlo, zhi = box
    X, Z = np.meshgrid(xa, za)
    xh = np.broadcast_to(np.asarray(xhi, float), za.shape)[:, None]
    inside = (X >= xlo - 1e-9) & (X <= xh + 1e-9) & (Z >= zlo - 1e-9) & (Z <= zhi + 1e-9)
    B = np.where(inside, Yo - W, 0.0)
    T = _taper(xa, za, box, taper, wm, wz_up)
    if abs(k - 1.0) > 1e-12 or any(lift):
        Bs = _smooth_grid(B, 2)
        j, i = np.unravel_index(np.argmax(np.where(inside, Bs, -np.inf)), Bs.shape)
        c = (xa[i], za[j]) if apex_hint is None else apex_hint
        s = k ** (1.0 / 3.0)
        # pinned footprint map: scaled about the apex in the middle, identity (and lift 0) at the box edge (T = 0 there), so the steep
        # fold / flank rim is sampled where it is and no shelf or lip appears
        ux = X + T * (c[0] + (X - c[0] - lift[0]) / s - X)
        uz = Z + T * (c[1] + (Z - c[1] - lift[1]) / s - Z)
        Bk = k * _bilin(B, xa[0], za[0], h, ux, uz)
        delta = T * (Bk - B)
    else:
        delta = np.zeros_like(Yo)
    Yn = Yo + delta
    if smooth_apex:
        Bn = np.where(inside, Yn - W, 0.0)
        big = Bn > 0.1 * Bn.max()
        Rb = math.sqrt(big.sum() * h * h / math.pi)                    # equivalent base radius of the breast footprint
        r = float(smooth_apex) if smooth_apex > 0 else APEX_R_FRAC * Rb
        # patch centre = the NIPPLE: the strongest local bump (height above its own 15 mm low-pass) inside the breast core -- on a ptotic
        # breast it sits well below the point of maximum projection
        hp = _smooth_grid(Yn, 1) - _smooth_grid(Yn, 8)
        core = inside & (Bn > 0.4 * Bn.max()) & (T > 0.5)
        j, i = np.unravel_index(np.argmax(np.where(core, hp, -np.inf)), Yn.shape)
        c = (xa[i], za[j])
        P, wv, _rms = _quad_patch(Yn, xa, za, c, r)
        Ypre = Yn
        wpg = wv * ss(T / 0.25)         # the nipple of a ptotic breast sits where the box taper T is only ~0.5: patch weight must not inherit it
        Yn = Yn + wpg * (P - Yn)
        if info is not None:
            info.update(Ypre=Ypre, P=P, wp=wpg, centre=c, r=r, Rb=Rb, breast=big)
    return Yn


def _projection(Yn, xa, za, kind, ref, win):
    """Grid projection metric (outward height at the apex row minus the reference plane). bust: ref = midline Yo(z) array; glutes: ref = scalar sacrum plane."""
    rows = (za >= win[0]) & (za <= win[1])
    if not rows.any():
        return float("nan")
    m = np.where(rows[:, None], Yn, -np.inf).max(1)
    j = int(np.argmax(m))
    return float(m[j] - (ref[j] if kind == "bust" else ref))


def fit(object=None, bust_projection=None, glute_projection=None, bust_k=None, glute_k=None, regions="bust,glutes", lift=0.0,
        taper=0.35, smooth_apex=0.0, h=0.004, save_card=None, wall="membrane", **_):
    """v1.1 fit: height field over a smooth wall. Targets are projections / H (solved per region and side) or direct bump scales k (height x k,
    footprint x k**(1/3) about the apex). Wall, midline strip and the box edge never move. Returns k, grid projections before/after,
    max curvature in the box before/after (measured on the real mesh by a second ray cast)."""
    import bpy
    ob = bpy.data.objects[object]
    me = ob.data
    V, F = mesh_arrays(ob)
    H = float(V[:, 2].max() - V[:, 2].min())
    zmin = float(V[:, 2].min())
    levels, _flag = make_levels(V, F, H, zmin)
    card = build_card(levels, H, zmin, object, None)
    capf = _cap_fn(levels, H, zmin)
    regs = regions_from(regions)
    boxes = _region_boxes(card, H, zmin, capf, regs)
    bvh = _build_bvh(V, F)
    M = np.array(ob.matrix_world)
    M3 = M[:3, :3]
    Minv = np.linalg.inv(M3)
    tgt = {"bust": bust_projection, "glutes": glute_projection}
    kreq = {"bust": bust_k, "glutes": glute_k}
    out = {"ok": True, "regions": {}, "H": H}
    dV = np.zeros((len(V), 3))
    lift_v = (0.0, float(lift)) if not isinstance(lift, (tuple, list)) else tuple(lift)
    # midline references
    zmid = np.arange(zmin + 0.40 * H, zmin + 0.80 * H + 1e-9, h)
    mid_front = _fill_nan_grid(_cast_grid(bvh, [0.0], zmid, True))[:, 0]
    zsac = np.arange(zmin + SAC_WIN[0] * H, zmin + SAC_WIN[1] * H + 1e-9, h)
    sac = float(np.nanmax(_cast_grid(bvh, [0.0], zsac, False)))
    for (reg, side), R in boxes.items():
        xlo, xhi, zlo, zhi = R["box"]
        nxo, nzo = int(round((xhi - xlo) / h)), int(round((zhi - zlo) / h))
        xhi, zhi = xlo + nxo * h, zlo + nzo * h
        pad = 3
        xa = xlo + (np.arange(nxo + 2 * pad + 1) - pad) * h
        za = zlo + (np.arange(nzo + 2 * pad + 1) - pad) * h
        xrow = np.clip(np.minimum(xhi, R["capk"] * capf(za)), xlo + 0.03, None)      # lateral edge follows the torso cap per row
        box = (xlo, xrow, zlo, zhi)
        R["xrow_fn"] = (za.copy(), xrow.copy())
        Yo = _fill_nan_grid(_cast_grid(bvh, R["sgn"] * xa, za, R["front"]))
        # arms / out-of-torso hits beyond the cap would distort the wall: the box edge is inside 0.92 * cap by construction
        Xg, Zg = np.meshgrid(xa, za)
        xr = xrow[:, None]
        unk = (Xg > xlo + 1e-9) & (Xg < xr - 1e-9) & (Zg > zlo + 1e-9) & (Zg < zhi - 1e-9)
        W = biharmonic_fill(Yo, unk) if wall == "biharmonic" else laplace_fill(Yo, unk)
        apex_c = (R["xc"], R["za"])
        win = (zmin + (0.68 if reg == "bust" else 0.45) * H, zmin + (0.80 if reg == "bust" else 0.56) * H)
        kind = "bust" if reg == "bust" else "glute"
        ref = np.interp(za, zmid, mid_front) if reg == "bust" else sac
        p0 = _projection(Yo, xa, za, kind, ref, win)
        lf = lift_v if reg == "bust" else (0.0, 0.0)

        wm_ = R["wm_frac"] * R["xc"] if "wm_frac" in R else None
        sa_ = smooth_apex if reg == "bust" else 0.0           # nipple / areola patch: bust only

        def edit(k, info=None):
            return _edit_field(Yo, W, box, xa, za, h, k, lf, taper, sa_, apex_c, wm_, R.get("wz_up"), info)

        k = kreq[reg]
        if k is None and tgt[reg] is not None:
            goal = float(tgt[reg]) * H
            lo, hi = 0.05, 6.0
            for _ in range(40):
                mid = 0.5 * (lo + hi)
                if _projection(edit(mid), xa, za, kind, ref, win) < goal:
                    lo = mid
                else:
                    hi = mid
            k = 0.5 * (lo + hi)
        k = 1.0 if k is None else float(k)
        pinfo = {}
        Yn = edit(k, pinfo)
        Dl = (pinfo["Ypre"] if pinfo else Yn) - Yo                # smooth part; the patch replacement is applied per vertex below
        inbox = (Xg >= xlo) & (Xg <= xr) & (Zg >= zlo) & (Zg <= zhi)
        mc0 = max_curvature(Yo, h, inbox)
        # vertices on this sheet inside the box
        so = -1.0 if R["front"] else 1.0
        x = V[:, 0] * R["sgn"]
        sel = (x >= xlo) & (x <= np.interp(V[:, 2], za, xrow)) & (V[:, 2] >= zlo) & (V[:, 2] <= zhi)
        ii = np.nonzero(sel)[0]
        if len(ii):
            yo_v = _bilin(Yo, xa[0], za[0], h, x[ii], V[ii, 2], fill=np.nan)
            w_v = _bilin(W, xa[0], za[0], h, x[ii], V[ii, 2], fill=np.nan)
            yv = -V[ii, 1] if R["front"] else V[ii, 1]
            # the whole bump volume moves with the sheet (incl. the under-breast overhang that a ray from the front never sees):
            # vertices between the wall and the sheet; skin behind the wall (inner / far side) stays
            onsheet = np.isfinite(yo_v) & np.isfinite(w_v) & (yv >= w_v - 0.004) & (yv <= yo_v + 0.012)
            ii = ii[onsheet]
            d = _bilin(Dl, xa[0], za[0], h, x[ii], V[ii, 2])
            dV[ii, 1] += so * d       # Yo = -y on the front sheet (dy = -d), +y on the back (dy = +d)
            # the 4 mm grid shows as stair streaks on the steep flank: relax the displacement along the mesh graph (12 passes ~ 5 mm radius)
            e_ = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
            e_ = np.concatenate([e_, e_[:, ::-1]])
            e_ = e_[sel[e_[:, 0]] & sel[e_[:, 1]]]
            deg_ = np.maximum(np.bincount(e_[:, 0], minlength=len(V)), 1)
            for _ in range(DV_RELAX_PASSES):
                acc_ = np.bincount(e_[:, 0], dV[e_[:, 1], 1], minlength=len(V))
                dV[ii, 1] = 0.5 * dV[ii, 1] + 0.5 * (acc_ / deg_)[ii]
        if pinfo:
            # v1.3 apex: fair the patch ON THE MESH, in the patch's own frame (bi-Laplacian on the vertex graph, two fixed outer rings = C1).
            # Candidates = the surface connected to the nipple within 1.6 r (no grid, no box edge, no layer ambiguity)
            rp = pinfo["r"]
            fr = apex_frame(V, F, bvh, R["sgn"], R["front"], pinfo["centre"], rp)
            d3 = V + dV - fr["c"]
            dist3 = np.linalg.norm(d3, axis=1)
            reach = _reach(F, len(V), int(np.argmin(dist3)), dist3 < 1.6 * rp)
            vnc = _vnormals(V + dV, F)
            Pq = np.stack([d3 @ fr["u"], d3 @ fr["n"], d3 @ fr["v"]], 1)
            Dp = np.hypot(Pq[:, 0], Pq[:, 2])
            cand = reach & ((vnc @ fr["n"] > 0.2) | (Dp < 0.6 * rp))
            # blend band rp..1.5 rp: the fairing is pulled back to the original with a smoothly growing stiffness -> curvature is continuous
            # across the patch edge (no ridge); inside 0.9 rp it is the pure bi-Laplacian
            # TESTED and rejected (v1.3 bench): interior 1.25-1.5 r with this band -> CG does not converge (bump 11 mm, max_dz 24-52 mm); a dense
            # direct solve of 7000 unknowns did not finish in 13 min in Blender's numpy. So: pure bi-Laplacian on Dp < r (C1 at the edge); the rim
            # ridge (~1.3 mm in this bench) is the open limit, see fit report apex_gate_after.rim_ridge_mm.
            iid, Xnew, finfo = fair_patch(V + dV, F, cand, Dp, rp, rings=APEX_RINGS, tol=1e-7, maxit=12000, frame=fr if APEX_METHOD == "fair2d" else None)
            dV[iid] += Xnew - (V + dV)[iid]
            # TESTED and rejected (v1.4 bench): outward diffusion of the fairing displacement over 0.6-1.6 r (cage-style C2 falloff): rim ridge
            # 0.93 -> 0.93, concavity 4.91 -> 5.24 (worse); the ridge is not the edge slope jump.
            finfo.update(tilt_deg=fr["tilt_deg"], n_ring=fr["n_ring"])
            R["fair_info"] = finfo
            R["frame"] = fr
        if pinfo:
            R["pinfo"] = dict(centre=pinfo["centre"], r=pinfo["r"], breast=pinfo["breast"], Rb=pinfo["Rb"])
            R["patch_before"] = apex_patch_metrics(Yo, xa, za, h, pinfo["centre"], pinfo["r"], pinfo["breast"])
            R["patch_grid_after"] = apex_patch_metrics(Yn, xa, za, h, pinfo["centre"], pinfo["r"], pinfo["breast"])
            R["gate_before"] = apex_gate(bvh, R["frame"], pinfo["r"])
        out["regions"]["%s_%s" % (reg, side)] = dict(k=k, box=[round(float(xlo), 4), round(float(xrow.max()), 4), round(float(zlo), 4), round(float(zhi), 4)], proj_before_H=p0 / H, proj_grid_after_H=_projection(Yn, xa, za, kind, ref, win) / H,
                                                      curv_before=mc0, curv_after_grid=max_curvature(Yn, h, inbox), moved=int(len(ii)), sac=sac if reg == "glutes" else None)
    # write the mesh (world dy -> local)
    Vn = V + dV
    loc = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", loc)
    loc = loc.reshape(-1, 3)
    if len(loc) == len(V):                                  # no modifiers: vertex order = evaluated order
        loc = loc + dV @ Minv.T
        me.vertices.foreach_set("co", loc.reshape(-1))
        me.update()
    else:
        return {"ok": False, "error": "object has modifiers that change the vertex count; apply them on a copy first"}
    # verify on the real mesh
    V2, F2 = mesh_arrays(ob)
    bvh2 = _build_bvh(V2, F2)
    for (reg, side), R in boxes.items():
        xlo, xhi, zlo, zhi = R["box"]
        nxo, nzo = int(round((xhi - xlo) / h)), int(round((zhi - zlo) / h))
        xa = xlo + (np.arange(nxo + 7) - 3) * h
        za = zlo + (np.arange(nzo + 7) - 3) * h
        Xg, Zg = np.meshgrid(xa, za)
        zr, xr_ = R["xrow_fn"]
        inbox = (Xg >= xlo) & (Xg <= np.interp(za, zr, xr_)[:, None]) & (Zg >= zlo) & (Zg <= zlo + nzo * h)
        Y2 = _fill_nan_grid(_cast_grid(bvh2, R["sgn"] * xa, za, R["front"]))
        rr = out["regions"]["%s_%s" % (reg, side)]
        rr["curv_after_mesh"] = max_curvature(Y2, h, inbox)
        if "pinfo" in R:
            pi = R["pinfo"]
            # same grid as the edit (breast mask was built on it): re-cast on that grid
            rr["apex_gate_before"] = R["gate_before"]
            rr["apex_gate_after"] = apex_gate(bvh2, R["frame"], pi["r"])
            rr["apex_fair"] = R.get("fair_info")
            rr["apex_patch"] = dict(c=[float(x) for x in R["frame"]["c"]], r=float(pi["r"]), n=[float(x) for x in R["frame"]["n"]])
            rr["apex_patch_before"] = R["patch_before"]
            rr["apex_patch_after_mesh"] = apex_patch_metrics(Y2, xa, za, h, pi["centre"], pi["r"], pi["breast"])
    out["max_move_m"] = float(np.abs(dV).max())
    if save_card:
        c2 = extract_card(V2, F2, name=object)
        os.makedirs(os.path.dirname(os.path.abspath(save_card)), exist_ok=True)
        with open(save_card, "w", encoding="utf-8") as fh:
            json.dump(c2, fh)
        out["metrics"] = c2["metrics"]
    return out


def smooth_apex(object=None, radius_mult=1.8, centre="apex", method="fair2d", save_card=None, **_):
    """v1.5: remove nipple + areola from the bust of the UNSCALED body: fit(k=1) with only the apex fairing (centre = strongest local bump =
    the nipple, 4 mm from the shape_scan blob centre on female_high; radius = radius_mult x AREOLA_R; SC_APEX_RINGS fixed rings).
    Run it BEFORE the bust fit, then fit(...) with smooth_apex=0 scales a clean breast. LIMIT: leaves a residual pip/crease on a POINTED apex
    (see the module docstring); fix the anatomy in the generator instead."""
    global APEX_METHOD
    if method not in ("fair2d", "fair"):
        return {"ok": False, "error": "method %r not implemented (fair2d | fair)" % method}
    APEX_METHOD = method
    return fit(object=object, regions="bust", smooth_apex=float(radius_mult) * AREOLA_R, save_card=save_card)


def _parser():
    import argparse
    p = argparse.ArgumentParser(description="shape card: read, compare, set body shapes numerically")
    sp = p.add_subparsers(dest="cmd", required=True)
    e = sp.add_parser("extract", help="Blender: mesh -> card.json")
    e.add_argument("--object", required=True)
    e.add_argument("--out", required=True)
    e.add_argument("--no-radius", dest="radius", action="store_false")
    c = sp.add_parser("compare", help="plain Python: two cards -> report.md + overlay.png")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--out", default=None)
    c.add_argument("--png", default=None)
    g = sp.add_parser("fit", help="Blender (v1.1): scale the bust/glute bump as a height field over a smooth wall (projection or k)")
    g.add_argument("--object", required=True)
    g.add_argument("--bust-projection", dest="bust_projection", type=float, default=None, help="target bust projection / H")
    g.add_argument("--glute-projection", dest="glute_projection", type=float, default=None, help="target glute projection / H")
    g.add_argument("--bust-k", dest="bust_k", type=float, default=None, help="bump height scale (alternative to --bust-projection)")
    g.add_argument("--glute-k", dest="glute_k", type=float, default=None)
    g.add_argument("--regions", default="bust,glutes")
    g.add_argument("--lift", type=float, default=0.0, help="m, move the bust bump up (+) / down")
    g.add_argument("--taper", type=float, default=0.35, help="taper width as a fraction of the box (medial edge: 2 cm)")
    g.add_argument("--smooth-apex", dest="smooth_apex", type=float, nargs="?", const=-1.0, default=0.0,
                   help="v1.3: REPLACE the bust apex patch (nipple + areola) by a bi-Laplacian (C1) fairing ON THE MESH (2 fixed outer rings, no grid); no value = radius 0.35 x breast base radius, or give metres")
    g.add_argument("--save-card", dest="save_card", default=None)
    q = sp.add_parser("smooth-apex", help="Blender (v1.5): remove nipple + areola of the UNSCALED bust (prepass; then run fit without --smooth-apex)")
    q.add_argument("--object", required=True)
    q.add_argument("--centre", choices=("scan", "apex"), default="apex", help="patch centre: strongest local bump (= nipple; within 4 mm of the scan blob)")
    q.add_argument("--radius-mult", dest="radius_mult", type=float, default=1.8, help="patch radius = this x areola radius (15 mm)")
    q.add_argument("--method", choices=("fair2d", "fair"), default="fair2d")
    q.add_argument("--save-card", dest="save_card", default=None)
    f = sp.add_parser("fit-radial", help="Blender (legacy v1.0): radial section morph to a target card")
    f.add_argument("--object", required=True)
    f.add_argument("--target", required=True)
    f.add_argument("--regions", default="bust,glutes")
    f.add_argument("--strength", type=float, default=1.0)
    f.add_argument("--rounds", type=int, default=3)
    f.add_argument("--save-card", dest="save_card", default=None)
    s = sp.add_parser("scale-target", help="plain Python: scale the bust/glute bump of a card to the given projections")
    s.add_argument("card")
    s.add_argument("--bust-projection", dest="bust_projection", type=float, default=None)
    s.add_argument("--glute-projection", dest="glute_projection", type=float, default=None)
    s.add_argument("--xz-exponent", dest="xz_exponent", type=float, default=0.5)
    s.add_argument("--dtheta", type=float, default=40.0)
    s.add_argument("--out", required=True)
    return p


def run(cmd=None, **kw):
    if cmd == "extract":
        return extract(**kw)
    if cmd == "fit":
        return fit(**kw)
    if cmd in ("fit-radial", "fit_radial"):
        return fit_radial(**kw)
    if cmd in ("smooth-apex", "smooth_apex"):
        return smooth_apex(**kw)
    if cmd == "compare":
        return compare(**kw)
    if cmd in ("scale-target", "scale_target"):
        return scale_target(**kw)
    return {"ok": False, "error": "unknown cmd %r" % cmd}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    args = vars(_parser().parse_args(argv))
    in_blender = False
    try:
        import bpy  # noqa: F401
        in_blender = True
    except ImportError:
        pass
    try:
        res = run(**args)
    except Exception as e:
        import traceback
        res = {"ok": False, "error": "%s: %s" % (type(e).__name__, e), "tb": traceback.format_exc().splitlines()[-4:]}
    txt = json.dumps(res, separators=(",", ":"), default=lambda o: bool(o) if isinstance(o, np.bool_) else (float(o) if isinstance(o, np.floating) else str(o)))
    print((MARK + txt) if in_blender else txt, flush=True)
    if not res.get("ok", True):
        sys.exit(1)


if __name__ == "__main__":
    main()
