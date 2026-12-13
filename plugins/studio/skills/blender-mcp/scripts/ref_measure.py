"""Measure a calibrated reference pack (ref_intake.py) in millimetres, with a confidence per value. One call does intake + measure.

Why: the modeller needs numbers, not impressions: overall dims, where the width peaks/narrows, where steps/handles/holes/chamfers sit,
which proportions an stylised design uses, whether the ref is symmetric. Everything is read from silhouette masks (and shaded views for
seams), measured on the shared px/mm of the pack, reported in the object frame: x/y centred on the bbox centre, z (or y in the top view) from
the baseline (bbox bottom). Pure numpy + PIL.
What it finds (per view; front/back/side/top as given):
  dims            bbox width/height/depth (mm), conf from the pixel size and the cross-view mismatch of the pack
  profile         slice per height step: outer width, centre offset (front/back/top), depth + centre (side)
  landmarks       widest / narrowest overall and per third of the height, notches (local minima), bulges, extremes, STEPS: width jumps and
                  protrusion bands (handles, shoulders, flanges: z range, height, protrusion per side)
  primitives      straight edges (length, angle, ends), holes and wheels (circle centre + radius from bg islands and arcs),
                  silhouette corners: sharp / chamfer (leg) / fillet (radius) estimates
  seams           panel lines / plank gaps / posts from the SHADED view (row and column gradient peaks), positions in mm
  ratios          width:height, depth:height, widest-z fraction, and for --regions head=0.8:1.0 torso=0.45:0.8 (fractions or mm) the height
                  share, "heads in total", width ratio to the first region
  symmetry        mirror IoU and axis offset per view, left/right width asymmetry per height
Output (--out dir): spec.json (values[] with id/what/value/unit/view/confidence/mark, profiles, landmarks, primitives, seams, ratios, symmetry,
build_inputs, timings_s), spec.md (<= 60 lines, sorted by importance), <view>_annot.png (numbered marks that match the ids in spec.md).
Usage (one call, no manual steps):
  python ref_measure.py --views front=f.png side=s.png top=t.png [--shaded front=fs.png ...] --known-dim height=1.70 --out out_dir
      [--regions head=0.8:1.0 ...] [--step 10] [--no-seams]
  python ref_measure.py --pack out_dir/ref_pack.json --out out_dir        (re-measure an existing pack)
  python: import ref_measure; spec = ref_measure.measure(ref_intake.load_pack("pack_dir"), step_mm=10)
"""
import argparse
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ref_intake as ri  # noqa: E402


# ---------------------------------------------------------------- labelling (numpy runs + union-find, no scipy)
def label(mask, conn=8):
    """Connected components. Returns (labels int32 image, n)."""
    h, w = mask.shape
    runs, rows = [], []
    m8 = mask.astype(np.int8)
    for y in range(h):
        d = np.diff(np.concatenate(([0], m8[y], [0])))
        st, en = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
        rows.append((len(runs), len(runs) + len(st)))
        runs.extend((y, int(a), int(b)) for a, b in zip(st, en))      # [a, b)
    par = list(range(len(runs)))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a

    ext = 1 if conn == 8 else 0
    for y in range(1, h):
        a0, a1 = rows[y - 1]
        b0, b1 = rows[y]
        i, j = a0, b0
        while i < a1 and j < b1:
            _, xa, ea = runs[i]
            _, xb, eb = runs[j]
            if xa < eb + ext and xb < ea + ext:
                ra, rb = find(i), find(j)
                if ra != rb:
                    par[rb] = ra
            if ea < eb:
                i += 1
            else:
                j += 1
    lab = np.zeros((h, w), np.int32)
    ids = {}
    for k, (y, a, b) in enumerate(runs):
        r = find(k)
        lab[y, a:b] = ids.setdefault(r, len(ids) + 1)
    return lab, len(ids)


def erode(m, r=1):
    o = m.copy()
    for _ in range(r):
        p = np.pad(o, 1, constant_values=False)
        o = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return o


def fit_circle(pts):
    x, y = pts[:, 0], pts[:, 1]
    A = np.c_[x, y, np.ones(len(x))]
    b = -(x * x + y * y)
    sol = np.linalg.lstsq(A, b, rcond=None)[0]
    cx, cy = -sol[0] / 2, -sol[1] / 2
    r2 = cx * cx + cy * cy - sol[2]
    if r2 <= 0:
        return None
    r = math.sqrt(r2)
    res = np.abs(np.hypot(x - cx, y - cy) - r)
    ang = np.sort(np.arctan2(y - cy, x - cx))
    gaps = np.diff(np.concatenate([ang, [ang[0] + 2 * math.pi]]))
    return {"c": (cx, cy), "r": r, "rms": float(np.sqrt((res ** 2).mean())), "span_deg": float(360 - math.degrees(gaps.max()))}


# ---------------------------------------------------------------- hough straight edges (pixel space)
def hough_lines(pts, minlen, tol=0.9, max_lines=40, ang_step=0.5):
    pts = pts.astype(np.float64)
    th = np.deg2rad(np.arange(0, 180, ang_step))
    c, s = np.cos(th), np.sin(th)
    A = len(th)
    off = int(np.hypot(pts[:, 0].max(), pts[:, 1].max())) + 2
    R = 2 * off + 1
    free = np.ones(len(pts), bool)       # not consumed by an accepted line
    vote = np.ones(len(pts), bool)       # allowed to vote
    out = []
    for _ in range(max_lines):
        idx = np.nonzero(free & vote)[0]
        if len(idx) < minlen:
            break
        stride = max(1, len(idx) // 5000)
        P = pts[idx[::stride]]
        rho = np.round(P[:, 0, None] * c + P[:, 1, None] * s).astype(np.int64) + off
        acc = np.bincount((np.arange(A)[None, :] * R + rho).ravel(), minlength=A * R).reshape(A, R)
        acc = acc + np.roll(acc, 1, 1) + np.roll(acc, -1, 1)
        k = int(acc.argmax())
        a, r = divmod(k, R)
        if acc[a, r] * stride < minlen:
            break
        n = np.array([c[a], s[a]])
        Q = pts[idx]
        near = idx[np.abs(Q @ n - (r - off)) <= 1.6]
        for _ in range(2):                       # PCA refine
            Z = pts[near]
            m = Z.mean(0)
            u, sv, vt = np.linalg.svd(Z - m, full_matrices=False)
            d = vt[0]
            nn = np.array([-d[1], d[0]])
            dist = (pts[idx] - m) @ nn
            near = idx[np.abs(dist) <= tol]
            if len(near) < 3:
                break
        if len(near) < 3:
            vote[idx[np.abs(Q @ n - (r - off)) <= 1.6]] = False
            continue
        t = (pts[near] - m) @ d
        order = np.argsort(t)
        ts, ids = t[order], near[order]
        cut = np.nonzero(np.diff(ts) > 3.0)[0] + 1
        best = None
        for seg in np.split(np.arange(len(ts)), cut):
            ln = ts[seg[-1]] - ts[seg[0]]
            if best is None or ln > best[0]:
                best = (ln, seg)
        ln, seg = best
        sel = ids[seg]
        rms = float(np.sqrt((((pts[sel] - m) @ nn) ** 2).mean()))
        if ln >= minlen and rms <= tol:
            e0, e1 = m + ts[seg[0]] * d, m + ts[seg[-1]] * d
            out.append({"p0": e0, "p1": e1, "len_px": float(ln), "rms_px": rms, "n": int(len(sel)), "dir": d, "m": m})
            free[sel] = False
        else:
            vote[near] = False
    return out, free


# ---------------------------------------------------------------- frame helpers
class View:
    def __init__(self, pack, name):
        v = pack["views"][name]
        d = pack["_dir"]
        self.name, self.meta, self.ppmm = name, v, pack["ppmm"]
        self.mask = np.asarray(Image.open(os.path.join(d, v["mask"]))) > 127
        self.img = Image.open(os.path.join(d, v["image"])).convert("RGB")
        self.shaded = Image.open(os.path.join(d, v["shaded"])).convert("RGB") if v.get("shaded") else None
        self.sgn = -1.0 if v["axis_h"] and v["axis_h"].startswith("-") else 1.0
        self.cx, self.base = v["center_col"], v["baseline_row"]
        x0, y0, x1, y1 = v["bbox_norm"]
        self.bb = (x0, y0, x1, y1)
        self.ah = (v["axis_h"] or "+x")[1]
        self.av = (v["axis_v"] or "+z")[1]
        self.hmax = (y1 - y0) / self.ppmm
        self.wmax = (x1 - x0) / self.ppmm
        self.verdict = v["projection"]["verdict"]

    def to_mm(self, col, row):
        return self.sgn * (col - self.cx) / self.ppmm, (self.base - row) / self.ppmm

    def to_px(self, u, v):
        return self.cx + self.sgn * u * self.ppmm, self.base - v * self.ppmm


def conf_dim(val_mm, ppmm, pack, view, extra=0.0):
    base = 1.0 - min(1.0, (1.2 / ppmm) / max(val_mm, 1e-6))
    pen = pack.get("consistency_worst_pct", 0) / 100.0 * 3 + (0.15 if view.verdict == "perspective?" else 0.0) + extra
    return round(float(min(0.99, max(0.05, base - pen))), 2)


# ---------------------------------------------------------------- profile + landmarks
def row_stats(mask, bb):
    x0, y0, x1, y1 = bb
    w = np.zeros(mask.shape[0])
    lo = np.full(mask.shape[0], np.nan)
    hi = np.full(mask.shape[0], np.nan)
    sub = mask[:, x0:x1]
    any_ = sub.any(axis=1)
    first = sub.argmax(axis=1)
    last = sub.shape[1] - 1 - sub[:, ::-1].argmax(axis=1)
    lo[any_] = first[any_] + x0
    hi[any_] = last[any_] + x0 + 1
    w[any_] = hi[any_] - lo[any_]
    return w, lo, hi


def profile(view, step_mm):
    w, lo, hi = row_stats(view.mask, view.bb)
    rows = []
    n = int(view.hmax // step_mm)
    for i in range(n + 1):
        v = min(i * step_mm + step_mm / 2.0, view.hmax - 0.5 / view.ppmm)
        r = int(round(view.base - v * view.ppmm - 0.5))
        if not (0 <= r < len(w)) or w[r] == 0:
            continue
        ul, ur = view.to_mm(lo[r], r + .5)[0], view.to_mm(hi[r], r + .5)[0]
        a, b = min(ul, ur), max(ul, ur)
        rows.append({"v_mm": round(v, 1), "size_mm": round(float(w[r] / view.ppmm), 1), "centre_mm": round(0.5 * (a + b), 1), "left_mm": round(a, 1), "right_mm": round(b, 1)})
    return rows, w


def prominence(w, i, kind, win):
    n = len(w)
    if kind == "max":
        l = r = w[i]
        for j in range(i - 1, -1, -1):
            if w[j] > w[i]:
                break
            l = min(l, w[j])
        else:
            pass
        lm = min(w[max(0, j):i + 1]) if True else l
        for k in range(i + 1, n):
            if w[k] > w[i]:
                break
        rm = min(w[i:min(n, k + 1)])
        return w[i] - max(lm, rm)
    for j in range(i - 1, -1, -1):
        if w[j] < w[i]:
            break
    lm = max(w[max(0, j):i + 1])
    for k in range(i + 1, n):
        if w[k] < w[i]:
            break
    rm = max(w[i:min(n, k + 1)])
    return min(lm, rm) - w[i]


def landmarks(view, w_px, pack):
    """w_px: outer width per image row. Everything in mm (v from baseline)."""
    y0, y1 = view.bb[1], view.bb[3]
    rows = np.arange(y0, y1)
    w = np.convolve(w_px[y0:y1], np.ones(5) / 5.0, mode="same") / view.ppmm
    w[:2], w[-2:] = w_px[y0:y0 + 2] / view.ppmm, w_px[y1 - 2:y1] / view.ppmm
    vmm = (view.base - (rows + 0.5)) / view.ppmm
    wmax = w.max()
    out = []

    def add(kind, i, extra=None):
        d = {"kind": kind, "v_mm": round(float(vmm[i]), 1), "size_mm": round(float(w[i]), 1), "row": int(rows[i])}
        d.update(extra or {})
        out.append(d)

    third = len(w) // 3
    names = ["upper", "mid", "lower"]          # rows run top to bottom
    add("widest", int(w.argmax()))
    e = max(2, len(w) // 30)
    core = np.where(w > 0.05 * wmax, w, 1e9)
    core[:e] = 1e9
    core[-e:] = 1e9
    add("narrowest", int(core.argmin()))
    for k in range(3):
        seg = slice(k * third, (k + 1) * third if k < 2 else len(w))
        wi = np.arange(len(w))[seg]
        add(f"widest_{names[k]}", int(wi[w[seg].argmax()]))
        cs = core[seg]
        if cs.min() < 1e9:
            add(f"narrowest_{names[k]}", int(wi[cs.argmin()]))
    k = max(3, len(w) // 40)
    for i in range(k, len(w) - k):
        win = w[i - k:i + k + 1]
        if w[i] == win.max() and w[i] > win.min() + 1e-9 and w[i] > w[i - k] and w[i] > w[i + k]:
            pr = prominence(w, i, "max", k)
            if pr >= 0.04 * wmax:
                add("bulge", i, {"prominence_mm": round(float(pr), 1)})
        if w[i] == win.min() and w[i] < win.max() - 1e-9 and w[i] < w[i - k] and w[i] < w[i + k]:
            pr = prominence(w, i, "min", k)
            if pr >= 0.04 * wmax:
                add("notch", i, {"prominence_mm": round(float(pr), 1)})
    ded = []
    for d in sorted(out, key=lambda x: -x.get("prominence_mm", 1e9)):
        if d["kind"] in ("bulge", "notch") and any(e["kind"] == d["kind"] and abs(e["row"] - d["row"]) <= 3 * k for e in ded):
            continue
        ded.append(d)
    out[:] = ded
    # steps (raw widths, jump within 2 rows)
    raw = w_px[y0:y1] / view.ppmm
    d = raw[2:] - raw[:-2]
    thr = 0.03 * wmax
    ev = np.nonzero(np.abs(d) >= thr)[0]
    groups = []
    for e in ev:
        if groups and e - groups[-1][-1] <= 3 and np.sign(d[e]) == np.sign(d[groups[-1][-1]]):
            groups[-1].append(e)
        else:
            groups.append([e])
    steps = []
    for g in groups:
        a, b = g[0], g[-1] + 2
        steps.append({"row": int(rows[min(len(rows) - 1, (a + b) // 2)]), "delta_mm": float(raw[min(b, len(raw) - 1)] - raw[a])})
    bands = []
    for i, s in enumerate(steps):                       # pair bottom-up: width increases then decreases back = protrusion band
        for t in steps[i + 1:]:
            if s["delta_mm"] * t["delta_mm"] < 0 and abs(abs(s["delta_mm"]) - abs(t["delta_mm"])) <= 0.35 * abs(s["delta_mm"]):
                lo_r, hi_r = sorted((s["row"], t["row"]))
                bands.append((lo_r, hi_r, abs(s["delta_mm"])))
                break
    used = set()
    pb = []
    for lo_r, hi_r, dm in bands:
        if (lo_r, hi_r) in used:
            continue
        used.add((lo_r, hi_r))
        z_hi, z_lo = (view.base - lo_r) / view.ppmm, (view.base - hi_r) / view.ppmm
        sign = "protrusion" if raw[min(len(raw) - 1, (lo_r + hi_r) // 2 - y0)] > raw[max(0, min(len(raw) - 1, lo_r - y0 - 6))] else "recess"
        mid = raw[max(0, lo_r - y0 + 3):max(1, hi_r - y0 - 2)]
        out_w = np.concatenate([raw[max(0, lo_r - y0 - 10):max(0, lo_r - y0 - 3)], raw[min(len(raw), hi_r - y0 + 4):min(len(raw), hi_r - y0 + 11)]])
        if len(mid) and len(out_w):
            dm = abs(float(np.median(mid)) - float(np.median(out_w)))
        pb.append({"kind": "band", "type": sign, "v0_mm": round(z_lo, 1), "v1_mm": round(z_hi, 1), "length_mm": round(z_hi - z_lo, 1), "per_side_mm": round(dm / 2, 1), "rows": [lo_r, hi_r]})
    return out, pb, steps


def asymmetry(view, w_lo_hi):
    w, lo, hi = w_lo_hi
    y0, y1 = view.bb[1], view.bb[3]
    cx = view.cx
    L = cx - lo[y0:y1]
    R = hi[y0:y1] - cx
    ok = ~np.isnan(L)
    if not ok.any():
        return {}
    d = np.abs(L[ok] - R[ok]) / view.ppmm
    return {"max_lr_diff_mm": round(float(d.max()), 1), "mean_lr_diff_mm": round(float(d.mean()), 2)}


# ---------------------------------------------------------------- primitives
def primitives(view, pack, want=True):
    m = view.mask
    bnd = m & ~erode(m, 1)
    ys, xs = np.nonzero(bnd)
    pts = np.c_[xs + 0.5, ys + 0.5]
    diag = math.hypot(view.bb[2] - view.bb[0], view.bb[3] - view.bb[1])
    minlen = max(14.0, 0.05 * diag)
    res = {"edges": [], "circles": [], "corners": [], "organic_hint": False}
    if len(pts) < 20:
        return res
    lines, free = hough_lines(pts, minlen)
    cover = 1.0 - free.mean()
    res["organic_hint"] = bool(cover < 0.25)
    L = []
    for ln in lines:
        (u0, v0), (u1, v1) = view.to_mm(*ln["p0"]), view.to_mm(*ln["p1"])
        ang = math.degrees(math.atan2(v1 - v0, u1 - u0)) % 180.0
        L.append({"p0px": ln["p0"], "p1px": ln["p1"], "dirpx": ln["dir"]})
        c = round(max(0.1, min(0.99, 1 - ln["rms_px"] / 1.2)) * min(1.0, ln["len_px"] / 30.0), 2)
        res["edges"].append({"length_mm": round(math.hypot(u1 - u0, v1 - v0), 1), "angle_deg": round(ang, 1), "p0_mm": [round(u0, 1), round(v0, 1)], "p1_mm": [round(u1, 1), round(v1, 1)],
                             "rms_px": round(ln["rms_px"], 2), "confidence": c, "px": [ln["p0"].tolist(), ln["p1"].tolist()]})
    res["edges"].sort(key=lambda e: -e["length_mm"])
    # holes: background islands not touching the image border
    bg = ~m
    lab, n = label(bg, conn=4)
    if n > 1:
        border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])).tolist())
        areas = np.bincount(lab.ravel(), minlength=n + 1)
        for k in range(1, n + 1):
            if k in border or areas[k] < 12:
                continue
            comp = lab == k
            edge = comp & ~erode(comp, 1)
            ey, ex = np.nonzero(edge)
            cf = fit_circle(np.c_[ex + 0.5, ey + 0.5])
            if cf and cf["rms"] <= max(0.9, 0.04 * cf["r"]) and abs(areas[k] / (math.pi * cf["r"] ** 2) - 1) < 0.15:
                u, v = view.to_mm(*cf["c"])
                r_true = cf["r"] + 0.5      # edge pixels of the background island sit half a pixel inside the hole
                res["circles"].append({"kind": "hole", "centre_mm": [round(float(u), 1), round(float(v), 1)], "radius_mm": round(r_true / view.ppmm, 2), "rms_px": round(cf["rms"], 2),
                                       "confidence": round(max(0.1, min(0.95, 1 - cf["rms"] / max(1.0, 0.06 * cf["r"]))), 2), "px": [list(cf["c"]), r_true]})
    # arcs from the boundary pixels no line consumed
    rest = pts[free]
    if len(rest) > 15:
        img = np.zeros(m.shape, bool)
        img[(rest[:, 1] - 0.5).astype(int), (rest[:, 0] - 0.5).astype(int)] = True
        lab2, n2 = label(img, conn=8)
        for k in range(1, n2 + 1):
            ky, kx = np.nonzero(lab2 == k)
            if len(kx) < 14:
                continue
            P = np.c_[kx + 0.5, ky + 0.5]
            cf = fit_circle(P)
            if cf and cf["rms"] <= max(0.7, 0.012 * cf["r"]) and cf["span_deg"] >= 45 and 3 <= cf["r"] <= diag:
                touches = sum(1 for ln in L if min(np.hypot(*(P - ln["p0px"]).T).min(), np.hypot(*(P - ln["p1px"]).T).min()) < 3.0)
                if cf["span_deg"] <= 120 and touches >= 2:
                    continue                                    # a corner fillet, handled below
                if any(math.hypot(cf["c"][0] - h["px"][0][0], cf["c"][1] - h["px"][0][1]) < 3 and abs(cf["r"] - h["px"][1]) < 3 for h in res["circles"]):
                    continue                                    # the rim of a hole already reported
                u, v = view.to_mm(*cf["c"])
                u, v = float(u), float(v)
                res["circles"].append({"kind": "arc" if cf["span_deg"] < 300 else "disc", "centre_mm": [round(u, 1), round(v, 1)], "radius_mm": round(cf["r"] / view.ppmm, 2),
                                       "span_deg": round(cf["span_deg"]), "rms_px": round(cf["rms"], 2), "confidence": round(max(0.1, min(0.9, 1 - cf["rms"] / 1.0)) * min(1, cf["span_deg"] / 150), 2),
                                       "px": [list(cf["c"]), cf["r"]]})
    # corners between adjacent edges: sharp / chamfer / fillet
    tmax = max(12.0, 0.04 * diag)
    seen = set()
    for i in range(len(L)):
        for j in range(i + 1, len(L)):
            a, b = L[i], L[j]
            da, db = a["dirpx"], b["dirpx"]
            cr = da[0] * db[1] - da[1] * db[0]
            if abs(cr) < 0.3:
                continue
            A = np.array([da, -db]).T
            try:
                ts = np.linalg.solve(A, b["p0px"] - a["p0px"])
            except np.linalg.LinAlgError:
                continue
            P = a["p0px"] + ts[0] * da
            ea = min((a["p0px"], a["p1px"]), key=lambda e: np.hypot(*(e - P)))
            eb = min((b["p0px"], b["p1px"]), key=lambda e: np.hypot(*(e - P)))
            ta, tb = float(np.hypot(*(ea - P))), float(np.hypot(*(eb - P)))
            if max(ta, tb) > tmax:
                continue
            if np.hypot(*(pts - P).T).min() > max(ta, tb) + 2.5:
                continue
            key = (round(P[0] / 4), round(P[1] / 4))
            if key in seen:
                continue
            seen.add(key)
            u, v = view.to_mm(*P)
            phi = math.acos(max(-1, min(1, abs(float(np.dot(da, db))))))   # turn angle between the lines (0..90 deg)
            turn = math.pi - math.acos(float(np.dot(da, db))) if np.dot(da, db) > 0 else math.acos(float(np.dot(da, db)))
            rec = {"at_mm": [round(u, 1), round(v, 1)], "angle_between_deg": round(math.degrees(phi), 1), "px": list(map(float, P)), "ends_px": [ea.tolist(), eb.tolist()]}
            if max(ta, tb) <= 1.3:
                rec.update(kind="sharp", size_mm=0.0, confidence=0.7)
            else:
                chord = float(np.hypot(*(ea - eb)))
                sel = pts[(np.hypot(*(pts - P).T) <= 1.6 * max(ta, tb)) & (np.hypot(*(pts - P).T) > 0)]
                cd = np.abs((sel[:, 0] - ea[0]) * (eb[1] - ea[1]) - (sel[:, 1] - ea[1]) * (eb[0] - ea[0])) / max(chord, 1e-6)
                between = sel[(np.hypot(*(sel - ea).T) < chord) & (np.hypot(*(sel - eb).T) < chord)]
                cdb = np.abs((between[:, 0] - ea[0]) * (eb[1] - ea[1]) - (between[:, 1] - ea[1]) * (eb[0] - ea[0])) / max(chord, 1e-6) if len(between) else np.array([0.0])
                sag = float(cdb.max())
                leg = 0.5 * (ta + tb) / view.ppmm
                if sag <= 0.1 * chord + 0.6:
                    rec.update(kind="chamfer", size_mm=round(leg, 2), hypotenuse_mm=round(chord / view.ppmm, 2), confidence=round(0.75 if min(ta, tb) > 2 else 0.4, 2))
                else:
                    # tangent length t = r*tan(turn/2); turn angle = angle between the directions
                    turn_ang = math.acos(max(-1, min(1, abs(float(np.dot(da, db))))))
                    # directions of the two edges differ by `turn_ang` (0..90 deg) or its supplement; the corner turn is whichever the arc spans
                    tt = math.tan(math.radians(45.0)) if turn_ang < 1e-3 else None
                    r_mm = leg / math.tan(max(0.2, (math.pi / 2 if abs(math.cos(turn_ang)) < 0.2 else math.pi - turn_ang if np.dot(da, db) < 0 else turn_ang)) / 2) if True else None
                    rec.update(kind="fillet", size_mm=round(r_mm, 2), leg_mm=round(leg, 2), confidence=round(0.6, 2))
            res["corners"].append(rec)
    return res


# ---------------------------------------------------------------- seams from shaded views
def seams(view, min_gap_mm=6.0):
    if view.shaded is None:
        return {}
    L = np.asarray(view.shaded).astype(np.float32).mean(axis=2)
    em = erode(view.mask, 4)
    gy = np.zeros_like(L)
    gx = np.zeros_like(L)
    gy[1:-1] = np.abs(L[2:] - L[:-2])
    gx[:, 1:-1] = np.abs(L[:, 2:] - L[:, :-2])
    out = {}
    x0, y0, x1, y1 = view.bb
    for key, g, ax in (("horizontal", gy, 1), ("vertical", gx, 0)):
        gg = np.where(em, g, 0.0)
        cnt = em.sum(axis=ax).astype(np.float32)
        prof = gg.sum(axis=ax) / np.maximum(cnt, 1)
        prof[cnt < 0.3 * cnt.max()] = 0
        if ax == 1:
            prof[:y0 + 4], prof[y1 - 4:] = 0, 0
        else:
            prof[:x0 + 4], prof[x1 - 4:] = 0, 0
        nz = prof[prof > 0]
        if len(nz) < 5:
            continue
        thr = max(0.3 * np.percentile(nz, 99.5), 3 * np.median(nz))
        pk = [i for i in range(2, len(prof) - 2) if prof[i] >= thr and prof[i] == prof[i - 2:i + 3].max()]
        groups = []
        for i in pk:
            if groups and i - groups[-1][-1] <= min_gap_mm * view.ppmm:
                groups[-1].append(i)
            else:
                groups.append([i])
        items = []
        for g in groups:
            wts = prof[g]
            pos = float(np.dot(g, wts) / wts.sum()) + 0.5
            items.append({"pos_px": pos, "strength": round(float(wts.max()), 1)})
        out[key] = items
    return out


# ---------------------------------------------------------------- build the spec
def _mm_pos(view, key, pos_px):
    if key == "horizontal":
        return round((view.base - pos_px) / view.ppmm, 1)
    return round(view.sgn * (pos_px - view.cx) / view.ppmm, 1)


def parse_regions(items):
    out = {}
    for it in items or []:
        k, v = it.split("=", 1)
        a, b = v.split(":")
        out[k] = (float(a), float(b))
    return out


def measure(pack, step_mm=None, regions=None, do_seams=True, do_prims=True):
    t0 = time.perf_counter()
    ppmm = pack["ppmm"]
    names = [n for n, v in pack["views"].items() if v["kind"] != "free"]
    views = {n: View(pack, n) for n in names}
    dims = pack["dims_mm"]
    H = dims.get("height") or max(v.hmax for v in views.values())
    step = step_mm or (5.0 if H <= 150 else 10.0 if H <= 600 else 25.0)
    spec = {"units": "mm", "frame": "x/y centred on the bbox centre, z (top view: y) from the baseline", "ppmm": ppmm, "step_mm": step, "profiles": {}, "landmarks": {}, "bands": {},
            "primitives": {}, "seams": {}, "ratios": {}, "symmetry": {}, "values": [], "notes": list(pack.get("notes", []))}
    vals = []

    def add(imp, what, value, view, conf, mark=None, unit="mm", extra=None):
        d = {"imp": imp, "what": what, "value": value, "unit": unit, "view": view, "confidence": conf, "mark": mark}
        d.update(extra or {})
        vals.append(d)

    tm = {}
    for n, v in views.items():
        t1 = time.perf_counter()
        prof, w_px = profile(v, step)
        stats = row_stats(v.mask, v.bb)
        spec["profiles"][n] = prof
        lm, bands, steps = landmarks(v, w_px, pack)
        if n == "top":                      # plan-view landmarks of round things are noise; keep extremes only
            lm = [d for d in lm if d["kind"] in ("widest", "narrowest")]
            bands = []
        spec["landmarks"][n] = lm
        spec["bands"][n] = bands
        spec["symmetry"][n] = {**pack["views"][n]["symmetry"], **(asymmetry(v, stats) if v.ah == "x" or n == "top" else {})}
        x0, y0, x1, y1 = v.bb
        hn, vn = {"x": "width", "y": "depth"}[v.ah], {"z": "height", "y": "depth"}[v.av]
        add(100, f"{hn} (bbox)", round(v.wmax, 1), n, conf_dim(v.wmax, ppmm, pack, v), {"type": "hspan", "y": y0 - 8, "x0": x0, "x1": x1})
        add(100, f"{vn} (bbox)", round(v.hmax, 1), n, conf_dim(v.hmax, ppmm, pack, v), {"type": "vspan", "x": x1 + 8, "y0": y0, "y1": y1})
        for d in lm:
            if d["kind"] in ("widest", "narrowest"):
                pass
            sig = d["size_mm"] / max(v.wmax, 1e-6)
            imp = {"widest": 78, "narrowest": 76, "notch": 72, "bulge": 68}.get(d["kind"], 50)
            if d["kind"].startswith(("widest_", "narrowest_")):
                # per-region extremes only when they differ from the global one
                g = "widest" if d["kind"].startswith("widest") else "narrowest"
                gl = next(x for x in lm if x["kind"] == g)
                if abs(gl["v_mm"] - d["v_mm"]) < 2 * step:
                    continue
                imp = 55
            r = d["row"]
            lo, hi = stats[1][r], stats[2][r]
            add(imp, f"{d['kind']} {hn if v.ah == 'x' else 'depth'} @ {vn[0]}={d['v_mm']:.0f}", d["size_mm"], n, conf_dim(d["size_mm"], ppmm, pack, v, 0.1 if "prominence_mm" in d else 0),
                {"type": "hspan", "y": r + 0.5, "x0": float(lo), "x1": float(hi)}, extra={"v_mm": d["v_mm"], "lm": d["kind"]})
        for b in bands:
            r0, r1 = b["rows"]
            yy = 0.5 * (r0 + r1)
            add(80, f"{b['type']} band z {b['v0_mm']:.0f}..{b['v1_mm']:.0f}: {b['per_side_mm']:.1f} mm per side", b["length_mm"], n, conf_dim(b["length_mm"], ppmm, pack, v, 0.05),
                {"type": "vspan", "x": float(stats[2][int(yy)]) + 6, "y0": r0, "y1": r1}, extra={"band": b})
        t_prof = time.perf_counter()
        if do_prims:
            pr = primitives(v, pack)
            spec["primitives"][n] = {k: ([{kk: vv for kk, vv in e.items() if kk != "px"} for e in pr[k]] if isinstance(pr[k], list) else pr[k]) for k in pr}
            diag = math.hypot(v.wmax, v.hmax)
            lim = 6 if pr["organic_hint"] else 14
            for e in pr["edges"][:lim]:
                add(40 + 25 * min(1, e["length_mm"] / diag), f"edge len, angle {e['angle_deg']:.0f} deg", e["length_mm"], n, e["confidence"],
                    {"type": "line", "p": e["px"][0] + e["px"][1]}, extra={"angle_deg": e["angle_deg"]})
            for c in pr["circles"]:
                add(62, f"{c['kind']} radius, centre {tuple(c['centre_mm'])}", c["radius_mm"], n, c["confidence"], {"type": "circle", "c": c["px"][0], "r": c["px"][1]}, extra={"centre_mm": c["centre_mm"]})
            cs = sorted((c for c in pr["corners"] if c["kind"] != "sharp" and c["confidence"] >= 0.5), key=lambda c: -c["size_mm"])
            for c in cs[:4]:
                add(52, f"corner {c['kind']} ({'leg' if c['kind'] == 'chamfer' else 'radius'}) at ({c['at_mm'][0]:.0f}, {c['at_mm'][1]:.0f})", c["size_mm"], n, c["confidence"], {"type": "point", "p": c["px"]})
        tm[n] = {"profile": round(t_prof - t1, 2), "primitives": round(time.perf_counter() - t_prof, 2)}
        if do_seams and v.shaded is not None:
            sm = seams(v)
            spec["seams"][n] = {k: [{"pos_mm": _mm_pos(v, k, i["pos_px"]), "strength": i["strength"]} for i in items] for k, items in sm.items()}
            for k, items in sm.items():
                for i in items:
                    pos = _mm_pos(v, k, i["pos_px"])
                    lbl = f"seam {'z' if (k == 'horizontal' and v.av == 'z') else ('y' if k == 'horizontal' else v.ah)}"
                    add(30, f"{lbl} = {pos}", pos, n, 0.6, {"type": "hline" if k == "horizontal" else "vline", "pos": i["pos_px"]}, extra={"seam": k})
    # ratios
    f = views.get("front") or next(iter(views.values()))
    W, Hh = dims.get("width", f.wmax), dims.get("height", f.hmax)
    rt = spec["ratios"]
    rt["width_to_height"] = round(W / Hh, 3)
    if "depth" in dims:
        rt["depth_to_height"] = round(dims["depth"] / Hh, 3)
        rt["depth_to_width"] = round(dims["depth"] / W, 3)
    wl = next((d for d in spec["landmarks"].get("front", []) if d["kind"] == "widest"), None)
    if wl:
        rt["widest_at_height_frac"] = round(wl["v_mm"] / Hh, 3)
    if regions:
        base_w = None
        prof = {r["v_mm"]: r["size_mm"] for r in spec["profiles"].get(f.name, [])}
        for k, (a, b) in regions.items():
            z0, z1 = (a * Hh, b * Hh) if max(a, b) <= 1.0 else (a, b)
            ws = [w for z, w in prof.items() if z0 <= z <= z1]
            ent = {"z0_mm": round(z0, 1), "z1_mm": round(z1, 1), "height_mm": round(z1 - z0, 1), "frac_of_total": round((z1 - z0) / Hh, 3), "heads_in_total": round(Hh / max(z1 - z0, 1e-6), 2),
                   "max_width_mm": round(max(ws), 1) if ws else None}
            if base_w is None and ws:
                base_w = max(ws)
            if ws and base_w:
                ent["width_ratio_to_first"] = round(max(ws) / base_w, 3)
            rt[k] = ent
            add(58, f"region {k}: {z1 - z0:.0f} mm = {100 * (z1 - z0) / Hh:.0f} % of height ({Hh / (z1 - z0):.1f} per total)", round(z1 - z0, 1), f.name, 0.8,
                {"type": "vspan", "x": f.bb[0] - 10, "y0": f.base - z1 * ppmm, "y1": f.base - z0 * ppmm})
    # symmetry value
    for n, s in spec["symmetry"].items():
        add(85 if n in ("front", "back", "top") else 60, f"mirror symmetry L/R (IoU {s['mirror_iou']:.3f}, axis offset {s['axis_offset_mm']} mm" + (f", max L-R diff {s['max_lr_diff_mm']} mm" if "max_lr_diff_mm" in s else "") + ")",
            round(100 * s["mirror_iou"], 1), n, 0.9, None, unit="%")
    vals.sort(key=lambda d: -d["imp"])
    for i, d in enumerate(vals, 1):
        d["id"] = i
    spec["values"] = vals
    spec["pack_checks"] = {"consistency": [c["text"] for c in pack.get("consistency", [])], "cross_checks": pack.get("cross_checks", []), "scale_trust": pack.get("scale_trust"),
                           "projection": pack.get("projection_guess")}
    spec["build_inputs"] = build_inputs(pack, spec)
    spec["timings_s"] = {"measure_total": round(time.perf_counter() - t0, 2), **{f"view_{n}": t for n, t in tm.items()}}
    return spec


def build_inputs(pack, spec):
    f = "front" if "front" in spec["profiles"] else next(iter(spec["profiles"]))
    prof = spec["profiles"][f]
    k = max(1, len(prof) // 16)
    bi = {"dims_mm": pack["dims_mm"], "symmetric_lr": bool(spec["symmetry"].get(f, {}).get("mirror_iou", 0) > 0.985),
          "front_profile_z_width_centre": [[r["v_mm"], r["size_mm"], r["centre_mm"]] for r in prof[::k]],
          "key_landmarks": [{"kind": d["kind"], "z": d["v_mm"], "width": d["size_mm"]} for d in spec["landmarks"].get(f, []) if d["kind"] in ("widest", "narrowest", "notch", "bulge")][:8],
          "bands": [{"z": [b["v0_mm"], b["v1_mm"]], "per_side": b["per_side_mm"], "type": b["type"]} for b in spec["bands"].get(f, [])],
          "side_profile_z_depth_centre": [[r["v_mm"], r["size_mm"], r["centre_mm"]] for r in spec["profiles"].get("side", [])[::k]],
          "holes_and_wheels": [{"view": n, "centre": c["centre_mm"], "r": c["radius_mm"]} for n, p in spec["primitives"].items() for c in p.get("circles", [])][:10],
          "chamfers_fillets": [{"view": n, "kind": c["kind"], "size": c["size_mm"]} for n, p in spec["primitives"].items() for c in p.get("corners", []) if c["kind"] != "sharp"][:8],
          "seams_mm": {n: {k2: [i["pos_mm"] for i in v] for k2, v in s.items()} for n, s in spec["seams"].items()},
          "ratios": spec["ratios"], "scale_trust": pack.get("scale_trust"), "warnings": [c["text"] for c in pack.get("consistency", []) if abs(c["diff_pct"]) >= 1.0]}
    return bi


# ---------------------------------------------------------------- outputs
def table_rows(spec, limit=44):
    rows = []
    for d in spec["values"]:
        if len(rows) >= limit:
            break
        v = d["value"]
        rows.append(d)
    return rows


def write_md(spec, pack, path, limit=44):
    L = []
    bi = spec["build_inputs"]
    d = pack["dims_mm"]
    L.append(f"# Reference spec (mm). height {d.get('height')} x width {d.get('width')} x depth {d.get('depth')}; scale trust: {pack.get('scale_trust')} "
             f"(worst cross-view mismatch {pack.get('consistency_worst_pct')} %)")
    warn = bi["warnings"] + [c["what"] + f" diff {c.get('diff_pct', c.get('asym_pct'))} %" for c in pack.get("cross_checks", []) if abs(c.get("diff_pct", c.get("asym_pct", 0))) >= 1.0]
    L.append("Warnings: " + ("; ".join(warn) if warn else "none") + f". Projection: {pack.get('projection_guess')}")
    L.append("")
    L.append("| # | what | value | view | conf |")
    L.append("|---|---|---|---|---|")
    shown = []
    for r in table_rows(spec, limit):
        u = r["unit"]
        L.append(f"| {r['id']} | {r['what']} | {r['value']} {u} | {r['view']} | {r['confidence']:.2f} |")
        shown.append(r["id"])
    spec["_shown"] = shown
    L.append("")
    fp = bi["front_profile_z_width_centre"]
    if fp:
        L.append("Front profile z:width " + " ".join(f"{z:.0f}:{w:.0f}" for z, w, c in fp[:14]))
    sp = bi["side_profile_z_depth_centre"]
    if sp:
        L.append("Side profile z:depth " + " ".join(f"{z:.0f}:{w:.0f}" for z, w, c in sp[:14]))
    if bi["seams_mm"]:
        L.append("Seams mm: " + "; ".join(f"{n} {k[0]}: " + ",".join(f"{p:.0f}" for p in v[:12]) for n, s in bi["seams_mm"].items() for k, v in s.items()))
    L.append(f"Ratios: {json.dumps(spec['ratios'])[:240]}")
    L.append(f"Frame: {spec['frame']}. Timings {spec['timings_s']['measure_total']} s. Full data: spec.json (confidence = pixel size + cross-view mismatch).")
    L = L[:60]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    return L


def annotate(spec, pack, out_dir):
    paths = {}
    shown = set(spec.get("_shown", []))
    pal = [(220, 30, 30), (30, 120, 220), (20, 160, 60), (230, 130, 0), (150, 40, 190), (0, 150, 160)]
    for n in spec["profiles"]:
        v = View(pack, n)
        im = (v.shaded or v.img).copy().convert("RGBA")
        ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        bx = v.bb
        d.rectangle([bx[0], bx[1], bx[2] - 1, bx[3] - 1], outline=(255, 140, 0, 150))
        font = ri._font(14)
        for it in spec["values"]:
            if it["view"] != n or it["id"] not in shown or not it.get("mark"):
                continue
            m, col = it["mark"], pal[it["id"] % len(pal)] + (230,)
            if m["type"] == "hspan":
                y = m["y"]
                d.line([(m["x0"], y), (m["x1"], y)], fill=col, width=1)
                d.line([(m["x0"], y - 4), (m["x0"], y + 4)], fill=col)
                d.line([(m["x1"], y - 4), (m["x1"], y + 4)], fill=col)
                tx, ty = (m["x0"] + m["x1"]) / 2, y
            elif m["type"] == "vspan":
                x = m["x"]
                d.line([(x, m["y0"]), (x, m["y1"])], fill=col, width=1)
                d.line([(x - 4, m["y0"]), (x + 4, m["y0"])], fill=col)
                d.line([(x - 4, m["y1"]), (x + 4, m["y1"])], fill=col)
                tx, ty = x, (m["y0"] + m["y1"]) / 2
            elif m["type"] == "line":
                x0, y0, x1, y1 = m["p"]
                d.line([(x0, y0), (x1, y1)], fill=col, width=2)
                tx, ty = (x0 + x1) / 2, (y0 + y1) / 2
            elif m["type"] == "circle":
                cx, cy = m["c"]
                r = m["r"]
                d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=2)
                d.ellipse([cx - 2, cy - 2, cx + 2, cy + 2], fill=col)
                tx, ty = cx, cy
            elif m["type"] == "point":
                tx, ty = m["p"]
                d.ellipse([tx - 4, ty - 4, tx + 4, ty + 4], outline=col, width=2)
            elif m["type"] == "hline":
                d.line([(bx[0], m["pos"]), (bx[2], m["pos"])], fill=col, width=1)
                tx, ty = bx[0] + 14, m["pos"]
            else:
                d.line([(m["pos"], bx[1]), (m["pos"], bx[3])], fill=col, width=1)
                tx, ty = m["pos"], bx[1] + 14
            s = str(it["id"])
            tw = d.textlength(s, font=font)
            d.rectangle([tx - 1, ty - 8, tx + tw + 2, ty + 8], fill=(255, 255, 255, 215))
            d.text((tx + 1, ty - 8), s, fill=col, font=font)
        im = Image.alpha_composite(im, ov).convert("RGB")
        pad = 20
        x0, y0, x1, y1 = bx
        im = im.crop((max(0, x0 - 60), max(0, y0 - 30), min(im.size[0], x1 + 60), min(im.size[1], y1 + 30)))
        p = os.path.join(out_dir, f"{n}_annot.png")
        im.save(p)
        paths[n] = p
    return paths


def write_outputs(spec, pack, out_dir):
    write_md(spec, pack, os.path.join(out_dir, "spec.md"))
    spec["annotated"] = annotate(spec, pack, out_dir)
    j = {k: v for k, v in spec.items() if not k.startswith("_")}
    for it in j["values"]:
        it.pop("imp", None)
    with open(os.path.join(out_dir, "spec.json"), "w", encoding="utf-8") as f:
        json.dump(j, f, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    return j


def run(pack_or_dir, out_dir=None, **kw):
    pack = ri.load_pack(pack_or_dir) if isinstance(pack_or_dir, str) else pack_or_dir
    spec = measure(pack, **kw)
    return write_outputs(spec, pack, out_dir or pack["_dir"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ri.add_pack_args(ap)
    ap.add_argument("--pack", help="existing ref_pack.json / dir (skips intake)")
    ap.add_argument("--regions", nargs="*", help="head=0.8:1.0 (fractions of height, or mm)")
    ap.add_argument("--step", type=float)
    ap.add_argument("--no-seams", action="store_true")
    ap.add_argument("--no-prims", action="store_true")
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    if a.pack:
        pack = ri.load_pack(a.pack)
    else:
        if not a.views:
            ap.error("--views or --pack required")
        pack = ri.pack_from_args(a)
        pack["_dir"] = os.path.abspath(a.out)
    os.makedirs(a.out, exist_ok=True)
    spec = measure(pack, a.step, parse_regions(a.regions), not a.no_seams, not a.no_prims)
    spec["timings_s"]["intake"] = pack.get("timings_s", {}).get("total")
    spec["timings_s"]["total_all"] = round(time.perf_counter() - t0, 2)
    j = write_outputs(spec, pack, a.out)
    print(json.dumps({"build_inputs": j["build_inputs"], "timings_s": j["timings_s"], "n_values": len(j["values"]), "spec_md": os.path.join(a.out, "spec.md")}, indent=1, default=str)[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
