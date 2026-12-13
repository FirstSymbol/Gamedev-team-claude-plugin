"""Reference intake: register a set of reference views, align them to one frame, calibrate px -> mm, write a pack + sheet.

Why: modelling from refs fails on silent mismatches (side 3 % taller than front, a perspective photo treated as ortho, no scale).
This tool checks the set BEFORE any geometry is built and writes one calibrated pack that ref_measure.py / the modeller consume.
Pure numpy + PIL (no bpy). Axis convention = ref_compare.py: front (camera -Y): right=+X, up=+Z; side (camera +X): right=+Y, up=+Z;
back (camera +Y): right=-X, up=+Z; top: right=+X, up=+Y. Any other view name (threequarter, photo, ...) is a FREE view:
mask/bbox/projection guess only, scaled to the common height, never used for measuring in mm.

Per view: mask (alpha, else border-median background diff), bbox, ground line (bbox bottom + contact width), ortho-vs-perspective guess
(straight vertical/horizontal silhouette edge pairs that converge; weak evidence, the cross-view check below is stronger).
Cross-view: height front/side/back, width front/back/top, depth side/top: px difference and %, "side is 3.2 % taller than front";
chained-mm depth check (side depth from the height scale vs top depth from the width scale); front/back mirror IoU; symmetry axis per view.
Scale from ONE known dimension: --known-dim height=1.70 (m; suffix mm/m/cm ok; width=, depth= too), or --segment view:x0,y0,x1,y1=0.3
(pixels of that view), or --px-per-m N (all views share it; trusted camera). Default: every view gets its own mm/px so the shared
dimension agrees (the chain height -> width -> depth); --same-scale trusts ONE mm/px for all views and only reports the mismatch.
Output (--out dir): ref_pack.json (views, ppmm, dims_mm, consistency, symmetry, timings, build_inputs), <view>.png normalised (shared
px/mm, bbox bottom on one baseline, bbox centre on one column), <view>_mask.png, [<view>_shaded.png], sheet.png (views on one baseline,
mm grid, rulers; 0 mm = baseline / centre column).
Usage:
  python ref_intake.py --views front=f.png side=s.png top=t.png [back=b.png photo=p.jpg] [--shaded front=fs.png ...] \
      --known-dim height=1.70 --out pack_dir [--same-scale] [--pad 40]
  python: import ref_intake; pack = ref_intake.build_pack({"front": "f.png"}, "out", known={"height": 1700.0})
"""
import argparse
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

H_VIEWS = {"front": ("x", +1), "back": ("x", -1), "side": ("y", +1), "left": ("y", -1), "right": ("y", +1), "top": ("x", +1), "bottom": ("x", +1)}
V_AXIS = {"front": "z", "back": "z", "side": "z", "left": "z", "right": "z", "top": "y", "bottom": "y"}
UNITS = {"mm": 1.0, "cm": 10.0, "m": 1000.0}
WORDS = {"height": ("taller", "shorter"), "width": ("wider", "narrower"), "depth": ("deeper", "shallower")}
AXNAME = {"x": "width", "y": "depth", "z": "height"}


def vkind(name):
    return name if name in H_VIEWS else "free"


# ---------------------------------------------------------------- image + mask
def load_image(path):
    im = Image.open(path)
    alpha = None
    if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
        im = im.convert("RGBA")
        alpha = np.asarray(im)[..., 3]
    rgb = np.asarray(im.convert("RGB"))
    return rgb, alpha


def background(rgb):
    b = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]).astype(np.float32)
    return np.median(b, axis=0)


def make_mask(rgb, alpha=None, thr=0.08):
    if alpha is not None and alpha.min() < 250:
        return alpha > 127
    d = np.abs(rgb.astype(np.float32) - background(rgb)).max(axis=2) / 255.0
    return d > thr


def bbox_of(mask):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1       # x0,y0,x1,y1 (exclusive)


def _edge_pairs(a, b, L, tol):
    """a,b: boundary positions per index (nan = none). Relative width change per window where both edges are straight."""
    out = []
    n = len(a)
    step = max(2, L // 4)
    t = np.arange(L, dtype=np.float64)
    for i in range(0, n - L + 1, step):
        sa, sb = a[i:i + L], b[i:i + L]
        if np.isnan(sa).any() or np.isnan(sb).any():
            continue
        ca, cb = np.polyfit(t, sa, 1), np.polyfit(t, sb, 1)
        if np.abs(np.polyval(ca, t) - sa).max() > tol or np.abs(np.polyval(cb, t) - sb).max() > tol:
            continue
        w = float(np.mean(sb - sa))
        if w > 4:
            out.append((cb[0] - ca[0]) * L / w)
    return out


def convergence(mask, bb):
    x0, y0, x1, y1 = bb
    m = mask[y0:y1, x0:x1]
    res = {}
    for key, mm in (("vertical", m), ("horizontal", m.T)):
        n = mm.shape[0]
        any_ = mm.any(axis=1)
        first = np.where(any_, mm.argmax(axis=1), np.nan).astype(np.float64)
        last = np.where(any_, mm.shape[1] - 1 - mm[:, ::-1].argmax(axis=1), np.nan).astype(np.float64)
        L = max(16, n // 4)
        pairs = _edge_pairs(first, last, L, tol=1.2) if n >= L else []
        res[key] = {"straight_pairs": len(pairs), "max_convergence_pct": round(100 * max([abs(p) for p in pairs], default=0.0), 2)}
    return res


def projection_guess(conv):
    pairs = sum(c["straight_pairs"] for c in conv.values())
    c = max(v["max_convergence_pct"] for v in conv.values())
    if pairs == 0:
        return {"verdict": "unknown", "confidence": 0.3, "why": "no straight edge pair in the silhouette (organic outline); rely on the cross-view check"}
    if c >= 3.0:
        return {"verdict": "perspective?", "confidence": 0.5, "why": f"straight edges converge {c:.1f} % over a quarter of the view (or the object tapers)"}
    return {"verdict": "orthographic", "confidence": 0.8 if c < 1.0 else 0.6, "why": f"{pairs} straight edge pair(s), convergence {c:.2f} %"}


def analyze_view(path, thr=0.08):
    rgb, alpha = load_image(path)
    mask = make_mask(rgb, alpha, thr)
    bb = bbox_of(mask)
    if bb is None:
        raise ValueError(f"no foreground in {path}")
    x0, y0, x1, y1 = bb
    low = mask[max(y0, y1 - max(2, (y1 - y0) // 50)):y1]
    conv = convergence(mask, bb)
    return {"rgb": rgb, "mask": mask, "bbox": bb, "size": [rgb.shape[1], rgb.shape[0]], "ground_row": y1,
            "ground_contact_px": int(low.any(axis=0).sum()), "convergence": conv, "projection": projection_guess(conv),
            "fill_pct": round(100.0 * mask[y0:y1, x0:x1].mean(), 1)}


def sym_axis(mask, bb, search=0.12):
    """Best vertical mirror axis (edge coordinate, half-pixel steps) near the bbox centre by IoU with the flipped mask."""
    x0, y0, x1, y1 = bb
    m = mask[y0:y1]
    w = x1 - x0
    W = m.shape[1]
    # all mirror axes at once: intersection(c2) = sum over rows of the row autoconvolution (FFT); |flipped| from column-sum prefix sums
    n = 1 << (2 * W - 1).bit_length()
    F = np.fft.rfft(m.astype(np.float32), n, axis=1)
    inter = np.fft.irfft((F * F).sum(axis=0), n)[:2 * W]
    col = np.concatenate(([0.0], np.cumsum(m.sum(axis=0, dtype=np.float64))))
    area = float(col[-1])
    c0 = x0 + x1
    best = (0.5 * c0, -1.0)
    cs = np.arange(int(c0 - search * w * 2), int(c0 + search * w * 2) + 1)
    cs = cs[(cs >= 1) & (cs <= 2 * W - 1)]
    if len(cs) == 0:
        return best
    fl = col[np.minimum(W - 1, cs - 1) + 1] - col[np.maximum(0, cs - W)]
    it = np.rint(inter[cs - 1])
    u = area + fl - it
    iou = np.where(u > 0, it / np.maximum(u, 1), 0.0)
    k = int(np.argmax(iou))
    return (cs[k] / 2.0, float(iou[k]))


# ---------------------------------------------------------------- calibration
def parse_dim(s):
    s = str(s).strip().lower()
    for u in ("mm", "cm", "m"):
        if s.endswith(u):
            return float(s[:-len(u)]) * UNITS[u]
    return float(s) * 1000.0                      # bare number = metres


def parse_known(items):
    out = {}
    for it in items or []:
        k, v = it.split("=", 1)
        out[k.strip()] = parse_dim(v)
    return out


def _extent(name, bb):
    x0, y0, x1, y1 = bb
    if name not in H_VIEWS:
        return {"z": y1 - y0}
    return {H_VIEWS[name][0]: x1 - x0, V_AXIS[name]: y1 - y0}


def calibrate(info, known, segment=None, same_scale=False, px_per_m=None):
    """-> (mm_per_px per view, dims_mm {x,y,z}, notes, px extents)."""
    ext = {n: _extent(n, v["bbox"]) for n, v in info.items()}
    s, dims, notes = {}, {}, []
    if px_per_m:
        for n in info:
            s[n] = 1000.0 / px_per_m
        for n in info:
            if n in H_VIEWS:
                for a, px in ext[n].items():
                    dims.setdefault(a, px * s[n])
        return s, dims, ["scale given as px/m for every view (trusted camera)"], ext
    for k, v in known.items():
        dims[{"height": "z", "width": "x", "depth": "y"}[k]] = v
    if segment:
        vn, (x0, y0, x1, y1), mm = segment
        s[vn] = mm / max(1e-9, math.hypot(x1 - x0, y1 - y0))
        notes.append(f"scale from segment in {vn}: {s[vn]:.4f} mm/px")
        for a, px in ext[vn].items():
            dims.setdefault(a, px * s[vn])
    if not dims:
        raise ValueError("no scale: give --known-dim height=1.70 (or width=/depth=), --segment or --px-per-m")
    order = [n for n in ("front", "back", "side", "left", "right", "top", "bottom") if n in info]
    for _ in range(3):
        for n in order:
            if n in s:
                continue
            for a in ("z", "x", "y"):
                if a in ext[n] and a in dims:
                    s[n] = dims[a] / ext[n][a]
                    break
            if n in s:
                for a, px in ext[n].items():
                    dims.setdefault(a, px * s[n])
    for n in info:
        if n not in s:
            if "z" in dims:
                s[n] = dims["z"] / ext[n]["z"]
                notes.append(f"{n}: free view scaled to the common height (assumed full height)")
            else:
                s[n] = float(np.median(list(s.values()))) if s else 1.0
    if same_scale:
        ref = s[order[0]] if order else float(np.median(list(s.values())))
        notes.append(f"--same-scale: one {ref:.4f} mm/px for all views (trusted); per-view mismatches stay in consistency[]")
        s = {n: ref for n in info}
    return s, dims, notes, ext


def consistency(info, ext, s):
    rows = []
    same_size = len({tuple(v["size"]) for v in info.values()}) == 1
    for ax, order in (("z", ["front", "side", "back", "left", "right"]), ("x", ["front", "back", "top"]), ("y", ["side", "top", "left", "right"])):
        have = [n for n in order if n in info and ax in ext[n]]
        if len(have) < 2:
            continue
        r = have[0]
        for o in have[1:]:
            pr, po = ext[r][ax], ext[o][ax]
            d = po - pr
            more, less = WORDS[AXNAME[ax]]
            pct = 100.0 * d / pr
            txt = f"{o} is {abs(pct):.1f} % {more if d > 0 else less} than {r}" if abs(pct) >= 0.05 else f"{o} matches {r}"
            rows.append({"axis": AXNAME[ax], "ref": r, "other": o, "px_ref": int(pr), "px_other": int(po), "diff_px": int(d), "diff_pct": round(pct, 2),
                         "diff_mm_after_calibration": round(po * s[o] - pr * s[r], 2), "raw_px_comparable": same_size,
                         "text": txt + ("" if same_size else " (raw px, image sizes differ)")})
    return rows


# ---------------------------------------------------------------- normalise + sheet
def _font(sz):
    for f in ("arial.ttf", "DejaVuSans.ttf", "segoeui.ttf"):
        try:
            return ImageFont.truetype(f, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def _resize(arr, f, rgb=True):
    h, w = arr.shape[:2]
    nw, nh = max(1, int(round(w * f))), max(1, int(round(h * f)))
    return Image.fromarray(arr).resize((nw, nh), Image.LANCZOS if rgb else Image.BILINEAR)


def normalise(v, f, canvas, pad, shaded=None):
    cw, ch = canvas
    bgc = tuple(int(c) for c in background(v["rgb"]))
    img = _resize(v["rgb"], f)
    mk = np.asarray(_resize((v["mask"] * 255).astype(np.uint8), f, False)) > 127
    nb0 = bbox_of(mk)
    ox = int(round(cw / 2 - 0.5 * (nb0[0] + nb0[2])))
    oy = int(round((ch - pad) - nb0[3]))
    out = {}
    for tag, im in (("", img),) + ((("_shaded", _resize(shaded, f)),) if shaded is not None else ()):
        cv = Image.new("RGB", (cw, ch), bgc)
        cv.paste(im, (ox, oy))
        out[tag] = cv
    m = Image.new("L", (cw, ch), 0)
    m.paste(Image.fromarray((mk * 255).astype(np.uint8)), (ox, oy))
    out["mask"] = m
    nb = bbox_of(np.asarray(m) > 127)
    return out, {"offset": [ox, oy], "bbox_norm": list(nb), "baseline_row": nb[3], "center_col": 0.5 * (nb[0] + nb[2])}


def grid_step(extent_mm):
    for st in (5, 10, 20, 25, 50, 100, 200, 250, 500):
        if extent_mm / st <= 14:
            return st
    return 1000


def draw_tile(tile, meta, ppmm, label):
    d = ImageDraw.Draw(tile, "RGBA")
    cw, ch = tile.size
    f1, f2 = _font(13), _font(20)
    base, cx = meta["baseline_row"], meta["center_col"]
    st = grid_step(max(cw, ch) / ppmm)
    px = st * ppmm
    for i in range(-int(cx // px) - 1, int((cw - cx) // px) + 2):
        x = cx + i * px
        if 0 <= x < cw:
            d.line([(x, 0), (x, ch)], fill=(40, 90, 200, 110 if i % 5 == 0 else 45), width=1)
            if i % 5 == 0 or px > 45:
                d.text((x + 2, ch - 16), f"{i * st}", fill=(30, 60, 160, 255), font=f1)
    for j in range(0, int(base // px) + 1):
        y = base - j * px
        d.line([(0, y), (cw, y)], fill=(40, 90, 200, 110 if j % 5 == 0 else 45), width=1)
        if j % 5 == 0 or px > 45:
            d.text((2, y - 15), f"{j * st}", fill=(30, 60, 160, 255), font=f1)
    d.line([(0, base), (cw, base)], fill=(220, 40, 40, 255), width=2)
    d.line([(cx, 0), (cx, ch)], fill=(40, 160, 60, 160), width=1)
    x0, y0, x1, y1 = meta["bbox_norm"]
    d.rectangle([x0, y0, x1 - 1, y1 - 1], outline=(255, 140, 0, 255), width=1)
    d.text((6, 4), label + f"   grid {st} mm", fill=(0, 0, 0, 255), font=f2)
    return tile


def sheet(tiles, path, max_w=2400):
    w = sum(t.size[0] for t in tiles) + 4 * (len(tiles) - 1)
    h = max(t.size[1] for t in tiles)
    sh = Image.new("RGB", (w, h), (255, 255, 255))
    x = 0
    for t in tiles:
        sh.paste(t, (x, 0))
        x += t.size[0] + 4
    if w > max_w:
        sh = sh.resize((max_w, int(h * max_w / w)), Image.LANCZOS)
    sh.save(path)
    return list(sh.size)


# ---------------------------------------------------------------- main API
def build_pack(views, out_dir, known=None, shaded=None, segment=None, same_scale=False, px_per_m=None, pad=40, thr=0.08, make_sheet=True):
    t0 = time.perf_counter()
    os.makedirs(out_dir, exist_ok=True)
    info = {n: analyze_view(p, thr) for n, p in views.items()}
    for n in info:
        if vkind(n) == "free":      # a free view is never orthographic by contract: no guess, use cam_match.py
            info[n]["projection"] = {"verdict": "n/a (free view)", "confidence": 0.0, "why": "free view (threequarter/photo): perspective unknown, never measured in mm; recover the camera with cam_match.py"}
    sh_img = {n: load_image(p)[0] for n, p in (shaded or {}).items() if n in info}
    t_an = time.perf_counter()
    s, dims, notes, ext = calibrate(info, known or {}, segment, same_scale, px_per_m)
    ppmm = float(np.median([1.0 / s[n] for n in info]))
    fac = {n: ppmm * s[n] for n in info}
    ex = [((v["bbox"][2] - v["bbox"][0]) * fac[n], (v["bbox"][3] - v["bbox"][1]) * fac[n]) for n, v in info.items()]
    cw = int(math.ceil(max(e[0] for e in ex))) + 2 * pad
    ch = int(math.ceil(max(e[1] for e in ex))) + 2 * pad
    pack = {"version": 1, "units": "mm", "ppmm": round(ppmm, 5), "canvas": [cw, ch], "pad": pad, "known": known or {}, "dims_mm": {}, "notes": notes, "views": {}}
    tiles, order = [], list(info)
    for n in order:
        v = info[n]
        outs, meta = normalise(v, fac[n], (cw, ch), pad, sh_img.get(n))
        outs[""].save(os.path.join(out_dir, f"{n}.png"))
        outs["mask"].save(os.path.join(out_dir, f"{n}_mask.png"))
        if "_shaded" in outs:
            outs["_shaded"].save(os.path.join(out_dir, f"{n}_shaded.png"))
        k = vkind(n)
        ah = av = None
        if k != "free":
            ah = ("-" if H_VIEWS[n][1] < 0 else "+") + H_VIEWS[n][0]
            av = "+" + V_AXIS[n]
        sc, si = sym_axis(v["mask"], v["bbox"])
        pack["views"][n] = {"src": views[n], "kind": k, "image": f"{n}.png", "mask": f"{n}_mask.png", "shaded": f"{n}_shaded.png" if "_shaded" in outs else None,
                            "src_size": v["size"], "mm_per_px_src": round(s[n], 5), "scale_factor": round(fac[n], 5), "bbox_src": list(v["bbox"]),
                            "axis_h": ah, "axis_v": av, "ground_row_src": v["ground_row"], "ground_contact_px": v["ground_contact_px"],
                            "projection": v["projection"], "convergence": v["convergence"], "fill_pct": v["fill_pct"],
                            "symmetry": {"axis_offset_mm": round((sc - 0.5 * (v["bbox"][0] + v["bbox"][2])) * s[n], 2), "mirror_iou": round(si, 4)},
                            "scaled_to": "known dimension" if k != "free" else "common height (free view, not for mm)", **meta}
        if make_sheet:
            tiles.append(draw_tile(outs[""].copy(), meta, ppmm, f"{n}  {s[n]:.3f} mm/px  {v['projection']['verdict']}"))
    pack["dims_mm"] = {AXNAME[a]: round(float(d), 2) for a, d in sorted(dims.items())}
    pack["consistency"] = consistency(info, ext, s)
    chk = []
    if "side" in info and "top" in info:
        d_side, d_top = ext["side"]["y"] * s["side"], ext["top"]["y"] * s["top"]
        chk.append({"what": "depth: side (height scale) vs top (width scale)", "side_mm": round(d_side, 1), "top_mm": round(d_top, 1), "diff_pct": round(100 * (d_top - d_side) / d_side, 2)})
    if "front" in info and "back" in info:
        a = np.asarray(Image.open(os.path.join(out_dir, "front_mask.png"))) > 127
        b = np.asarray(Image.open(os.path.join(out_dir, "back_mask.png"))) > 127
        bf = b[:, ::-1]
        iou = float((a & bf).sum() / max(1, (a | bf).sum()))
        chk.append({"what": "front vs back mirror (bbox-centred)", "mirror_iou": round(iou, 4), "asym_pct": round(100 * (1 - iou), 2)})
    pack["cross_checks"] = chk
    pack["projection_guess"] = {n: info[n]["projection"]["verdict"] for n in info}
    worst = max([abs(r["diff_pct"]) for r in pack["consistency"]] + [abs(c.get("diff_pct", 0)) for c in chk] + [0])
    pack["consistency_worst_pct"] = round(worst, 2)
    pack["scale_trust"] = "good" if worst < 1.5 else ("check" if worst < 4 else "poor")
    if make_sheet and tiles:
        pack["sheet"] = {"path": "sheet.png", "size": sheet(tiles, os.path.join(out_dir, "sheet.png"))}
    pack["build_inputs"] = {"height_mm": pack["dims_mm"].get("height"), "width_mm": pack["dims_mm"].get("width"), "depth_mm": pack["dims_mm"].get("depth"),
                            "px_per_mm": pack["ppmm"], "frame": "per view: bbox bottom = z 0 (top view: front edge), bbox centre column = 0",
                            "scale_trust": pack["scale_trust"], "worst_cross_view_mismatch_pct": pack["consistency_worst_pct"],
                            "usable_for_mm": [n for n in order if vkind(n) != "free"], "free_views": [n for n in order if vkind(n) == "free"]}
    pack["timings_s"] = {"analyse": round(t_an - t0, 2), "total": round(time.perf_counter() - t0, 2)}
    with open(os.path.join(out_dir, "ref_pack.json"), "w", encoding="utf-8") as f:
        json.dump(pack, f, indent=1)
    return pack


def load_pack(path):
    p = path if path.lower().endswith(".json") else os.path.join(path, "ref_pack.json")
    with open(p, encoding="utf-8") as f:
        pack = json.load(f)
    pack["_dir"] = os.path.dirname(os.path.abspath(p))
    return pack


def kv_list(items):
    return dict(it.split("=", 1) for it in (items or []))


def parse_segment(s):
    if not s:
        return None
    lhs, mm = s.split("=", 1)
    vn, pts = lhs.split(":", 1)
    return vn, tuple(float(x) for x in pts.split(",")), parse_dim(mm)


def add_pack_args(ap):
    ap.add_argument("--views", nargs="+", help="name=path ... (front side back top threequarter photo)")
    ap.add_argument("--shaded", nargs="*", help="name=path ... same framing as the view")
    ap.add_argument("--known-dim", nargs="*", help="height=1.70 | width=640mm | depth=0.4")
    ap.add_argument("--segment", help="view:x0,y0,x1,y1=0.3  (pixels in that view)")
    ap.add_argument("--px-per-m", type=float)
    ap.add_argument("--same-scale", action="store_true")
    ap.add_argument("--pad", type=int, default=40)
    ap.add_argument("--thr", type=float, default=0.08)
    ap.add_argument("--out", required=True)


def pack_from_args(a):
    return build_pack(kv_list(a.views), a.out, parse_known(a.known_dim), kv_list(a.shaded), parse_segment(a.segment), a.same_scale, a.px_per_m, a.pad, a.thr)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    add_pack_args(ap)
    a = ap.parse_args(argv)
    pack = pack_from_args(a)
    print(json.dumps({k: pack[k] for k in ("dims_mm", "ppmm", "scale_trust", "consistency", "cross_checks", "projection_guess", "build_inputs", "timings_s")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
