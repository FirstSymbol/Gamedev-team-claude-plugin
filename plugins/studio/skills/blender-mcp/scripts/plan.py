"""BUILD PLAN: stage 4 of  reference -> measures -> PLAN -> build -> verify.  Think and cross-check BEFORE the first vertex.

Pure Python (no bpy, no numpy needed), every subcommand < 2 s.  Units mm, Z up, front = -Y, origin = centre of the base (x, y centred, z from 0).
  python plan.py init  --spec spec.json [--card ref_card.json] [--tri-budget 3000] [--style hard-surface|organic|stylized] --out plan.json
  python plan.py check plan.json [--spec spec.json] [--json]     -> ranked plan errors (exit 1 on errors), BEFORE building
  python plan.py md    plan.json [--out plan.md]                  -> <= 60 lines for the owner
  python: import plan; p = plan.init(spec, card=None); r = plan.check(p, spec=None) -> {"ok","errors":[..ranked..],"warnings":[..]}
verify.py then judges the build against the same file (one call per build round).

Schema "model_plan/2" = model_plan/1 (model_card.compare reads it unchanged) + planning fields:
  {"schema":"model_plan/2","name","units":"mm","bbox_mm":[x,y,z],"origin":"base_center","spec_ref":"spec.json",
   "style":"hard-surface|organic|stylized","tri_budget":3000,"symmetry":{"axes":["x","y"],"tol_mm":1},
   "animation":{"ready":true,"kind":"rigid-static|rigid-pivots|deform-loops","notes":"...","joints":[{"name","part","axis","min","max","pivot_mm":[..]}]},
   "thresholds":{"dim_tol_mm":1,"center_tol_mm":3,"iou_min":0.95,"shade_min":0.6,"contour_mm":1.5,"profile_tol_mm":4,"max_overlap_mm":5,
                 "qa_errors":0,"stall_rounds":2},
   "stacks":[{"axis":"z","parts":["plank"],"total_mm":355,"gap_mm":20,"tol_mm":1}],         # parts stacked along an axis: sum + gaps = total
   "open_questions":["..."],
   "parts":[{"id","role","what":"primitive|lathe|sweep|freeform-sculpt","prim":"box|cylinder|cone|sphere|capsule|torus|lathe|sweep|freeform|slab",
             "size_mm":[x,y,z]  | "r_mm","h_mm" | "rmax_mm","h_mm","profile_mm":[[r,z],..],
             "count":4,"centers_mm":[[x,y,z],..] | "center_mm", "tol_mm":2, "bevel_mm":3, "guess":false,
             "source":{"view":"front","spec_id":3,"dim":"x","value_mm":560},   # where the number comes from (view / spec item / brief / card)
             "method":"box + bevel 3 mm modifier","why":"one line","depends_on":["body"],
             "checks":[{"kind":"dims","tol_mm":2},{"kind":"center","tol_mm":3},{"kind":"count","n":4}]}]}
check validates: required fields (dims, source, method, checks), unit sanity, parts outside the bbox, penetration beyond max_overlap_mm between
unrelated parts (depends_on = attached, allowed), stacked sums vs totals, mirror pairs, plan silhouette vs the measured profile (spec_ref),
bbox vs spec, tri estimate vs budget, joints/animation notes, unresolved guesses.  Output = short list ranked by severity then size.
"""
import argparse
import json
import math
import os
import sys
import time

PRIMS = {"box", "slab", "freeform", "cylinder", "cone", "sphere", "capsule", "torus", "lathe", "sweep", "plane"}
WHATS = {"primitive", "lathe", "sweep", "freeform-sculpt"}
DEFAULT_TH = dict(dim_tol_mm=1.0, center_tol_mm=3.0, iou_min=0.95, shade_min=0.6, contour_mm=1.5, profile_tol_mm=4.0,
                  max_overlap_mm=5.0, qa_errors=0, stall_rounds=2)


def _f(x, n=2):
    return round(float(x), n)


# --------------------------------------------------------------------------- geometry helpers
def expand(p):
    """Instances of a part: [(id, part, center|None)]."""
    cs = p.get("centers_mm")
    if cs is None and p.get("center_mm") is not None:
        cs = [p["center_mm"]]
    n = max(int(p.get("count", 1)), len(cs) if cs else 1)
    return [(p["id"] + (f"_{k + 1}" if n > 1 else ""), p, (cs[k] if cs and k < len(cs) else None)) for k in range(n)]


def extent(p):
    """Full AABB size (x, y, z) of one instance, mm, or None when the dims are missing."""
    t = p.get("prim")
    try:
        if t in ("box", "slab", "freeform", "plane"):
            s = p["size_mm"]
            return [float(v) for v in s] if len(s) == 3 else None
        if t in ("cylinder", "capsule", "sweep"):
            return [2 * p["r_mm"], 2 * p["r_mm"], p["h_mm"]]
        if t == "cone":
            return [2 * max(p["r0_mm"], p["r1_mm"])] * 2 + [p["h_mm"]]
        if t == "sphere":
            return [2 * p["r_mm"]] * 3
        if t == "torus":
            d = 2 * (p["R_mm"] + p["r_mm"])
            return [d, d, 2 * p["r_mm"]]
        if t == "lathe":
            return [2 * p["rmax_mm"], 2 * p["rmax_mm"], p["h_mm"]]
    except (KeyError, TypeError):
        return None
    return None


def aabb(p, c):
    e = extent(p)
    if e is None:
        return None
    if c is None:
        if p.get("prim") == "lathe":
            c = [0, 0, e[2] / 2]
        else:
            return None
    return [[c[i] - e[i] / 2, c[i] + e[i] / 2] for i in range(3)]


def est_tris(p):
    n = max(int(p.get("count", 1)), len(p.get("centers_mm") or []) or 1)
    b = 12 + (32 if p.get("bevel_mm") else 0)
    t = p.get("prim")
    seg = int(p.get("segments", 32))
    per = {"box": b, "slab": b, "freeform": 400, "cylinder": seg * 4, "cone": seg * 3, "sphere": seg * seg, "capsule": seg * 12,
           "torus": seg * 16, "plane": 2}.get(t)
    if t == "lathe":
        per = seg * 2 * max(len(p.get("profile_mm") or []) - 1, 4)
    if t == "sweep":
        per = seg * 2 * 12
    return int((per or 100) * n)


def width_at(parts, z, axis):
    """Extent along axis (0=x, 1=y) of the plan silhouette at height z: (width, centre) or None.  Lathes use their profile."""
    lo, hi = 1e18, -1e18
    for pid, p, c in [i for q in parts for i in expand(q)]:
        e = extent(p)
        if e is None:
            continue
        cc = c if c is not None else ([0, 0, e[2] / 2] if p.get("prim") == "lathe" else None)
        if cc is None or not (cc[2] - e[2] / 2 - 1e-6 <= z <= cc[2] + e[2] / 2 + 1e-6):
            continue
        h = e[axis] / 2
        if p.get("prim") == "lathe" and p.get("profile_mm"):
            pr = sorted(p["profile_mm"], key=lambda s: s[1])
            zz = z - (cc[2] - e[2] / 2)
            h = 0.0
            for (r0, z0), (r1, z1) in zip(pr, pr[1:]):
                if z0 - 1e-6 <= zz <= z1 + 1e-6:
                    h = max(h, r0 + (r1 - r0) * ((zz - z0) / (z1 - z0) if z1 > z0 else 0))
        lo, hi = min(lo, cc[axis] - h), max(hi, cc[axis] + h)
    return (hi - lo, (hi + lo) / 2) if hi > lo else None


# --------------------------------------------------------------------------- init
def rdp(pts, eps):
    if len(pts) < 3:
        return pts
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    dx, dy = x1 - x0, y1 - y0
    n = math.hypot(dx, dy) or 1e-9
    d = [abs(dy * (x - x0) - dx * (y - y0)) / n for x, y in pts[1:-1]]
    k = max(range(len(d)), key=d.__getitem__)
    if d[k] <= eps:
        return [pts[0], pts[-1]]
    return rdp(pts[:k + 2], eps)[:-1] + rdp(pts[k + 1:], eps)


def _mode(vals, tol=2.0):
    best = max(vals, key=lambda v: sum(1 for w in vals if abs(w - v) <= tol))
    near = [w for w in vals if abs(w - best) <= tol]
    return sum(near) / len(near)


def _val(spec, what_sub, view=None):
    for v in spec.get("values", []):
        if what_sub in v["what"] and (view is None or v.get("view") == view):
            return v
    return None


def init(spec, card=None, tri_budget=3000, style=None, spec_path=None, name=None, pack_dir=None):
    bi = spec["build_inputs"]
    d = bi["dims_mm"]
    X, Y, Z = float(d["width"]), float(d["depth"]), float(d["height"])
    fp = [(z, w) for z, w, _c in bi["front_profile_z_width_centre"]]
    sp = [(z, w) for z, w, _c in bi.get("side_profile_z_depth_centre", [])]
    sid = lambda s, v: (_val(spec, s, v) or {}).get("id")
    parts, oq = [], []
    rnd = bool(sp) and abs(X - Y) < 0.03 * max(X, Y) and bi.get("symmetric_lr", True) and \
        sum(abs(a[1] - b[1]) for a, b in zip(fp, sp)) / max(len(fp), 1) < 0.03 * X
    chamfers = [c for c in bi.get("chamfers_fillets", []) if c["kind"] == "chamfer"]
    style = style or ("stylized" if rnd and not chamfers else "hard-surface" if chamfers or not rnd else "organic")
    if rnd:
        pts = [(w / 2, z) for z, w in fp]
        if len(pts) >= 3:  # profile samples start/stop half a step inside the object: extrapolate to z=0 and z=Z instead of clamping (clamping cost 2-3 mm at the base)
            (r0, z0), (r1, z1) = pts[0], pts[1]
            (r2, z2), (r3, z3) = pts[-2], pts[-1]
            pts = [(max(r0 + (r1 - r0) / (z1 - z0) * (0 - z0), 0.0), 0.0)] + pts + [(max(r3 + (r3 - r2) / (z3 - z2) * (Z - z3), 0.0), Z)]
        st = rdp(pts, max(0.6, 0.003 * Z))
        peak = max(pts)  # the widest sample must survive simplification, else the bbox (and chamfer) loses ~1 %
        if peak[0] > max(r for r, _z in st) + 0.2:
            st = sorted(st + [peak], key=lambda q: q[1])
        st = [[_f(r, 1), _f(z, 1)] for r, z in st]
        st[0][1], st[-1][1] = 0.0, _f(Z, 1)
        mr = max(r for r, _z in st)  # samples sit half a step inside the bbox: widest stations take the measured bbox radius, else the build is 2 mm narrow
        if 0 < X / 2 - mr <= 0.03 * X:
            for q in st:
                if q[0] >= mr - 0.05:
                    q[0] = _f(X / 2, 1)
        parts.append(dict(id="body", role="body", what="lathe", prim="lathe", h_mm=_f(Z, 1), rmax_mm=_f(X / 2, 1), profile_mm=st,
                          center_mm=[0, 0, _f(Z / 2, 1)], tol_mm=1, segments=48,
                          source=dict(view="front", spec_id=sid("width (bbox)", "front"), dim="rmax", value_mm=_f(X / 2, 1)),
                          method=f"lathe from front profile stations ({len(st)} pts, RDP eps {max(0.6, 0.003 * Z):.1f} mm, widest sample kept), 48 segments, smooth shading",
                          why="rotationally symmetric silhouette (front == side width at every height)", depends_on=[],
                          checks=[dict(kind="dims", tol_mm=2), dict(kind="center", tol_mm=3)]))
    else:
        W = _mode([w for _z, w in fp])
        D = _mode([w for _z, w in sp]) if sp else Y
        bands = bi.get("bands", [])
        parts.append(dict(id="body", role="body", what="primitive", prim="box", size_mm=[_f(W), _f(D), _f(Z)], center_mm=[0, 0, _f(Z / 2)], tol_mm=2,
                          bevel_mm=_f(chamfers[0]["size"], 1) if chamfers else 0,
                          source=dict(view="front", spec_id=None, dim="x", value_mm=_f(W), note="mode of front profile widths (bbox width includes protrusions)"),
                          method="box + bevel modifier" + (f" {chamfers[0]['size']:.0f} mm" if chamfers else ""),
                          why="most common silhouette width/depth over the height = the main mass", depends_on=[],
                          checks=[dict(kind="dims", tol_mm=2), dict(kind="center", tol_mm=3)]))
        for k, b in enumerate(b for b in bands if b.get("type") == "protrusion"):
            z0, z1 = b["z"]
            parts.append(dict(id=f"protrusion_{k + 1}", role="band", what="primitive", prim="box",
                              size_mm=[_f(b["per_side"]), _f(D * 0.4), _f(z1 - z0)], count=2, guess=True,
                              centers_mm=[[_f(-(W / 2 + b["per_side"] / 2)), 0, _f((z0 + z1) / 2)], [_f(W / 2 + b["per_side"] / 2), 0, _f((z0 + z1) / 2)]],
                              tol_mm=3, source=dict(view="front", spec_id=None, dim="x", value_mm=_f(b["per_side"])),
                              method="box (frame/handle), depth NOT measurable from front/side: confirm on the top / 3/4 view",
                              why=f"front silhouette widens by {b['per_side']:.0f} mm/side at z {z0:.0f}-{z1:.0f}", depends_on=["body"],
                              checks=[dict(kind="dims", tol_mm=3), dict(kind="count", n=2)]))
            oq.append(f"protrusion_{k + 1}: y-size is a guess ({_f(D * 0.4)} mm); read it from the top view / seams and set guess=false")
    if rnd and parts[0].get("prim") == "lathe":
        pd = pack_dir or (os.path.dirname(spec_path) if spec_path else None)
        mi = measure_inner(pd, {"parts": parts}) if pd else {"error": "no pack dir"}
        if "error" in mi:
            oq.append(f"inner shell not measured ({mi['error']}): if the object is hollow add parts[0].inner_mm.profile_mm from a section/top view")
        else:
            parts[0]["inner_mm"] = mi
            parts[0]["method"] += (f"; hollow: inner profile from the {mi['source']['view']} view (mouth r {mi['mouth_r_mm']}, depth {mi['depth_mm']} mm"
                                   + (f", wall {mi['wall_mm']} mm, floor z {mi['floor_z_mm']} mm, base underside {'flat' if mi['base_underside']['flat'] else 'recessed ' + str(mi['base_underside']['recess_mm']) + ' mm'}" if "wall_mm" in mi else "") + ")")
    sm = bi.get("seams_mm", {})
    for v, s in sm.items():
        if s.get("vertical") or s.get("horizontal"):
            oq.append(f"seams {v}: vertical x/y={s.get('vertical')} horizontal z={s.get('horizontal')} -> posts / panels / plank gaps? add parts or drop")
    if card:
        for cp in card.get("parts", []):
            pr = cp.get("prim") or {}
            t = pr.get("type", "box")
            q = dict(id=f"kb_{cp.get('name', cp['id'])}_{cp['id']}", role=cp.get("name", "part"), what="primitive", prim=t, tol_mm=2,
                     center_mm=[_f(v) for v in cp["obb"]["center_mm"]], source=dict(view="card", card_part=cp["id"]),
                     method="kitbash: copy card part, re-fit to the measured dims", why="reference/kitbash mesh part", depends_on=["body"],
                     checks=[dict(kind="dims", tol_mm=2), dict(kind="center", tol_mm=3)])
            for k in ("size_mm", "r_mm", "h_mm", "r0_mm", "r1_mm", "R_mm", "rmax_mm", "profile_mm"):
                if k in pr:
                    q[k] = pr[k]
            if "size_mm" not in q and t in ("box", "slab", "freeform"):
                q["size_mm"] = cp["obb"]["size_mm"]
            parts.append(q)
    sy = bi.get("symmetric_lr", True)
    return {"schema": "model_plan/2", "name": name or spec.get("name") or "model", "units": "mm", "bbox_mm": [_f(X), _f(Y), _f(Z)], "origin": "base_center",
            "spec_ref": spec_path, "style": style, "tri_budget": int(tri_budget), "symmetry": {"axes": (["x", "y"] if rnd else ["x"]) if sy else [], "tol_mm": 1.0},
            "animation": {"ready": True, "kind": "rigid-static",
                          "notes": "owner rule: animation-ready. Static prop: named rigid parts, origins/pivots at the base centre or at the joint of any moving part (add animation.joints), clean rest pose, applied transforms."
                          if not rnd else "single lathe body: pivot at base centre; if it must bend/squash add edge loops at the narrow neck."},
            "thresholds": dict(DEFAULT_TH), "stacks": [], "open_questions": oq, "parts": parts}


# --------------------------------------------------------------------------- inner shell (hollow lathe) from the top shaded view
def _outer_envelope(profile):
    """Segments of a lathe profile facing up-and-out (r shrinks with height), as seen from the top: [(r_low, r_high, normal tilt from vertical, deg)]."""
    segs = []
    pr = sorted(profile, key=lambda s: s[1])
    for (r0, z0), (r1, z1) in zip(pr, pr[1:]):
        if z1 - z0 < 1e-6 or r1 >= r0:
            continue
        segs.append((r0, r1, math.degrees(math.atan2(z1 - z0, r0 - r1))))
    return segs


def _rings(sh, mask, cx, cy, ppmm, rmax):
    """Flat-shaded rings of a top view: [dict(r_in, r_out, lo, hi, phase, amp)]; lo/hi = 2/98 percentiles of the brightness over azimuth."""
    import numpy as np
    H, W = sh.shape
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.hypot(xx - cx, yy - cy) / ppmm
    ph = np.arctan2(-(yy - cy), xx - cx)
    bins = np.arange(0, rmax + 0.5, 0.5)
    stat = []
    for a in bins:
        s = (r >= a) & (r < a + 0.5) & mask
        if s.sum() < 12:
            stat.append(None)
            continue
        v, p = sh[s], ph[s]
        A = np.c_[np.ones_like(p), np.cos(p), np.sin(p)]
        c = np.linalg.lstsq(A, v, rcond=None)[0]
        stat.append((float(np.percentile(v, 2)), float(np.percentile(v, 98)), float(np.degrees(np.arctan2(c[2], c[1]))), float(np.hypot(c[1], c[2]))))
    rings, cur = [], []
    for a, s in zip(bins, stat):
        if s is not None and (not cur or (abs(s[0] - cur[-1][1][0]) < 4 and abs(s[1] - cur[-1][1][1]) < 4)):
            cur.append((a, s))
            continue
        if len(cur) >= 3:
            rings.append(cur)
        cur = [(a, s)] if s is not None else []
    if len(cur) >= 3:
        rings.append(cur)
    out = []
    for g in rings:
        mid = g[len(g) // 2][1]
        out.append(dict(r_in=g[0][0], r_out=g[-1][0] + 0.5, lo=mid[0], hi=mid[1], phase=mid[2], amp=mid[3]))
    return out


def _shade_model(par, alpha):
    """Lambert + ambient, light fixed in azimuth: (min, max) brightness over azimuth of a surface tilted alpha deg from the vertical."""
    amb, a, b = par
    al = math.radians(alpha)
    return amb + max(0.0, a * math.cos(al) - b * math.sin(al)), amb + max(0.0, a * math.cos(al) + b * math.sin(al))


def measure_inner_section(pack_dir, plan, part_id="body"):
    """Inner shell of a hollow lathe from a SECTION drawing of the reference pack (section_mask.png: cut material = white, framed like
    `front`: bbox bottom = z 0, bbox centre column = axis; made by ref_intake from a human-supplied half-section view).  Never the hidden mesh.
    The cavity is the air region of the cut that cannot reach the outside inside the bbox rows; its per-row radius is the inner wall + floor.
    Returns inner_mm = {"profile_mm":[[0,zc],..,[r_mouth,Z]] (centre -> mouth, plan_build format), mouth_r_mm, wall_mm (median horizontal),
    wall_min_mm, floor_z_mm (cavity bottom above the base), depth_mm, outer_profile_mm (fine outer cut edge), base_underside{..}, source}
    or {"error": why}."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return {"error": "numpy/PIL missing"}
    mp, pj = os.path.join(pack_dir, "section_mask.png"), os.path.join(pack_dir, "ref_pack.json")
    if not (os.path.exists(mp) and os.path.exists(pj)):
        return {"error": f"no section_mask.png/ref_pack.json in {pack_dir}"}
    ppmm = float(_load(pj)["ppmm"])
    m = np.asarray(Image.open(mp).convert("L")) > 127
    ys, xs = np.nonzero(m)
    if len(ys) == 0:
        return {"error": "empty section mask"}
    y0, y1, x0, x1 = int(ys.min()), int(ys.max()), int(xs.min()), int(xs.max())
    cx = 0.5 * (x0 + x1 + 1)
    Hh = y1 - y0 + 1
    sub = m[y0:y1 + 1]
    air = ~sub
    lab = np.zeros(sub.shape, bool)           # flood fill (4-conn, rows inside the bbox only) from the axis column: the cavity
    ax = int(cx)
    seeds = [(r, ax) for r in range(Hh) if air[r, ax]]
    if not seeds:
        return {"error": "no air on the axis in the section: solid object, nothing to hollow"}
    stack = [seeds[-1]]                       # lowest air pixel on the axis (floor of the pit); the bbox rows keep the outside air out
    lab[stack[0]] = True
    W = sub.shape[1]
    while stack:
        r, c = stack.pop()
        for rr, cc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if 0 <= rr < Hh and 0 <= cc < W and air[rr, cc] and not lab[rr, cc]:
                lab[rr, cc] = True
                stack.append((rr, cc))
    rows = np.nonzero(lab.any(axis=1))[0]
    if len(rows) < 3:
        return {"error": "cavity too small in the section"}
    z_of = lambda r: (Hh - (r + 0.5)) / ppmm                  # row centre -> z above the base
    rin, rout, zs = [], [], []
    for r in range(int(rows.min()), int(rows.max()) + 1):
        c = np.nonzero(lab[r])[0]
        s = np.nonzero(sub[r])[0]
        if len(c) == 0 or len(s) == 0:
            continue
        ri = 0.5 * ((c.max() + 1 - cx) + (cx - c.min())) / ppmm        # half-width of the air run -> inner radius
        ro = 0.5 * ((s.max() + 1 - cx) + (cx - s.min())) / ppmm        # outer cut edge
        zs.append(z_of(r)); rin.append(ri); rout.append(ro)
    zc = min(zs)
    mouth_r = rin[int(np.argmax(zs))]
    pts = [[0.0, _f(zc, 1)]] + [[_f(r, 1), _f(z, 1)] for z, r in sorted(zip(zs, rin))]
    Z = _f(Hh / ppmm, 1)
    pts = rdp(pts, 0.6)
    if pts[-1][1] < Z - 0.5:
        pts.append([pts[-1][0], Z])
    pts[-1][1] = Z
    wall = [o - i for o, i in zip(rout, rin)]
    # outer cut edge, whole height, fine (the front silhouette stations are 10 mm apart): bottom row -> top row
    outer = []
    for r in range(Hh - 1, -1, -1):
        s = np.nonzero(sub[r])[0]
        if len(s):
            outer.append([_f(0.5 * ((s.max() + 1 - cx) + (cx - s.min())) / ppmm, 1), _f(z_of(r), 1)])
    outer = rdp(outer, 0.6)
    # base underside: lowest solid pixel per column, relative to the baseline
    zb = []
    for c in range(x0, x1 + 1):
        col = np.nonzero(sub[:, c])[0]
        if len(col):
            zb.append((abs(c + 0.5 - cx) / ppmm, (Hh - 1 - col.max()) / ppmm))
    foot = max((r_ for r_, z in zb if z < 1.0), default=0.0)      # outermost radius that touches the ground
    recess = float(max((z for r_, z in zb if r_ <= foot), default=0.0))   # underside inside the foot: how far it is lifted (a belly overhang beyond the foot is not the base)
    base = dict(flat=bool(recess < 1.0), recess_mm=_f(recess, 1), foot_r_mm=_f(foot, 1))
    out = dict(mouth_r_mm=_f(mouth_r, 1), wall_mm=_f(float(np.median(wall)), 1), wall_min_mm=_f(min(wall), 1), floor_z_mm=_f(zc, 1),
               depth_mm=_f(Z - zc, 1), profile_mm=pts, outer_profile_mm=outer, base_underside=base,
               source=dict(view="section", method="cavity flood fill of the section mask, per-row radius, RDP 0.6 mm", cavity_rows=int(len(rows))))
    return out


def measure_inner(pack_dir, plan, part_id="body"):
    """Inner shell of a hollow lathe: the SECTION view of the pack when present (exact), else the TOP shaded view (estimate)."""
    if pack_dir and os.path.exists(os.path.join(pack_dir, "section_mask.png")):
        r = measure_inner_section(pack_dir, plan, part_id)
        if "error" not in r:
            return r
    return _measure_inner_top(pack_dir, plan, part_id)


def _measure_inner_top(pack_dir, plan, part_id="body"):
    """Inner shell of a hollow lathe, from the TOP shaded view of the reference pack only (never the hidden mesh).
    Flat-shaded top views show constant-colour rings; the outer rings have known tilts (front profile) -> fit a Lambert+ambient light ->
    invert it for the inner wall / floor rings.  Returns inner_mm = {"profile_mm":[[0,zc],[r_floor,zf],[r_mouth,Z]], mouth_r_mm, floor_r_mm,
    wall_tilt_deg, floor_tilt_deg, depth_mm, source} or {"error": why} (closed top / not a lathe / no shaded top view)."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return {"error": "numpy/PIL missing"}
    part = next((p for p in plan["parts"] if p.get("id") == part_id and p.get("prim") == "lathe" and p.get("profile_mm")), None)
    sp, mp, pj = (os.path.join(pack_dir, n) for n in ("top_shaded.png", "top_mask.png", "ref_pack.json"))
    if part is None or not all(os.path.exists(x) for x in (sp, mp, pj)):
        return {"error": f"need lathe part '{part_id}' and top_shaded.png/top_mask.png/ref_pack.json in {pack_dir}"}
    ppmm = float(_load(pj)["ppmm"])
    sh = np.asarray(Image.open(sp).convert("L"), float)
    mask = np.asarray(Image.open(mp).convert("L"), float) > 127
    ys, xs = np.nonzero(mask)
    cx, cy = xs.mean(), ys.mean()
    rings = _rings(sh, mask, cx, cy, ppmm, part["rmax_mm"] + 1)
    flat = [g for g in rings if g["hi"] - g["lo"] < 8]
    if not flat:
        return {"error": "no flat lip ring in the top view: closed top or no shaded top view"}
    lip = max(flat, key=lambda g: g["r_out"] - g["r_in"])
    if lip["r_in"] < 3:
        return {"error": "top is closed (flat disc from the axis): nothing to hollow"}
    inner = [g for g in rings if g["r_out"] <= lip["r_in"] + 0.6]
    if not inner:
        return {"error": "flat lip found but no ring inside it"}
    env = _outer_envelope(part["profile_mm"])
    cal = [(0.0, lip["lo"], lip["hi"])]
    outer = [g for g in rings if g["r_in"] >= lip["r_out"] - 0.6]
    for g in outer:
        rm = 0.5 * (g["r_in"] + g["r_out"])
        seg = next((s for s in env if s[1] - 0.5 <= rm <= s[0] + 0.5), None)
        if seg:
            cal.append((seg[2], g["lo"], g["hi"]))
    if len(cal) < 3:
        return {"error": "fewer than 2 calibration rings on the outer surface"}
    ph_out = outer[0]["phase"]

    def loss(par):
        return sum(sum((m - o) ** 2 for m, o in zip(_shade_model(par, al), (lo, hi))) for al, lo, hi in cal)
    best = min(((loss((e, a, b)), (e, a, b)) for e in range(0, 140, 10) for a in range(0, 260, 20) for b in range(0, 260, 20)), key=lambda t: t[0])
    par, step = list(best[1]), 10.0
    for _ in range(80):
        moved = False
        for i in range(3):
            for d in (-step, step):
                q = list(par)
                q[i] += d
                if loss(q) < loss(par) - 1e-9:
                    par, moved = q, True
        if not moved:
            step /= 2
    rms = math.sqrt(loss(par) / (2 * len(cal)))

    def tilt(g):
        return min((sum((m - o) ** 2 for m, o in zip(_shade_model(par, al), (g["lo"], g["hi"]))), al) for al in [x * 0.25 for x in range(0, 358)])[1]

    def inward(g):  # inward-facing normals: azimuth phase = outer phase + 180
        return abs((g["phase"] - ph_out + 180) % 360 - 180) > 90
    inner = sorted(inner, key=lambda g: g["r_in"])
    wall = inner[-1]
    floor = inner[-2] if len(inner) > 1 else None
    aw = min(tilt(wall), 85.0)
    r_m, r_f, Z = _f(lip["r_in"], 1), _f(wall["r_in"], 1), float(part["h_mm"])
    hw = (r_m - r_f) * math.tan(math.radians(aw))
    pts = [[r_f, _f(Z - hw, 1)]]
    out = dict(mouth_r_mm=r_m, floor_r_mm=r_f, wall_tilt_deg=_f(aw, 1), fit_rms=_f(rms, 1))
    if floor and floor["r_out"] > 3:
        af = tilt(floor)
        zc = Z - hw + (-1.0 if inward(floor) else 1.0) * r_f * math.tan(math.radians(af))  # inward-facing floor = pit: centre lower
        pts.insert(0, [0.0, _f(zc, 1)])
        out["floor_tilt_deg"] = _f(af, 1)
    else:
        pts.insert(0, [0.0, pts[0][1]])
    out["depth_mm"] = _f(Z - min(q[1] for q in pts), 1)
    out["profile_mm"] = pts + [[r_m, _f(Z, 1)]]
    out["source"] = dict(view="top_shaded", method="flat-shade ring fit (Lambert+ambient calibrated on the outer rings of the front profile)", rings=len(rings), calibration_rings=len(cal) - 1)
    return out


# --------------------------------------------------------------------------- check
def check(plan, spec=None, spec_dir=None):
    t0 = time.time()
    E, W = [], []
    th = dict(DEFAULT_TH, **plan.get("thresholds", {}))
    err = lambda sev, mm, where, msg: E.append(dict(sev=sev, mm=_f(mm, 1), where=where, msg=msg))
    warn = lambda where, msg: W.append(dict(where=where, msg=msg))
    parts = plan.get("parts", [])
    if plan.get("units", "mm") != "mm":
        err(3, 1e6, "plan", f"units must be 'mm', got {plan.get('units')!r}")
    bb = plan.get("bbox_mm")
    if not (isinstance(bb, list) and len(bb) == 3 and all(isinstance(v, (int, float)) and v > 0 for v in bb)):
        err(3, 1e6, "plan.bbox_mm", "bbox_mm [x,y,z] > 0 missing")
        bb = None
    elif max(bb) < 5:
        err(3, 1e5, "plan.bbox_mm", f"bbox {bb} looks like metres/cm, not mm")
    elif max(bb) > 30000:
        err(2, max(bb), "plan.bbox_mm", f"bbox {bb} > 30 m: units?")
    if not parts:
        err(3, 1e6, "plan", "no parts")
    ids = [p.get("id") for p in parts]
    for i in {x for x in ids if ids.count(x) > 1}:
        err(3, 1e4, f"part {i}", "duplicate id")
    # per-part completeness
    for p in parts:
        pid = p.get("id", "?")
        e = extent(p)
        if p.get("prim") not in PRIMS:
            err(3, 1e4, f"part {pid}", f"prim {p.get('prim')!r} unknown")
        if e is None:
            err(3, 5e3, f"part {pid}", "dims missing/incomplete for prim " + str(p.get("prim")))
        elif min(e) <= 0:
            err(3, 5e3, f"part {pid}", f"non-positive dim {e}")
        elif min(e) < 0.5:
            err(2, 1e3, f"part {pid}", f"dim {min(e):g} mm < 0.5 mm: unit slip (m/cm)?")
        if not p.get("source") or not (p["source"].get("view") or p["source"].get("brief")):
            err(2, 900, f"part {pid}", "source (view + spec item id, or brief) missing")
        if not p.get("method"):
            err(2, 800, f"part {pid}", "method missing (e.g. 'box + bevel 3 mm modifier')")
        if not p.get("checks"):
            err(2, 700, f"part {pid}", "no acceptance checks")
        if not p.get("why"):
            warn(f"part {pid}", "why missing")
        if p.get("what") not in WHATS:
            warn(f"part {pid}", f"what {p.get('what')!r} not in {sorted(WHATS)}")
        if p.get("guess"):
            err(1, 100, f"part {pid}", "dims are a GUESS: confirm from a view/spec, then set guess=false")
        for d in p.get("depends_on", []):
            if d not in ids:
                err(2, 600, f"part {pid}", f"depends_on unknown part {d!r}")
        n = max(int(p.get("count", 1)), 1)
        if n > 1 and not p.get("centers_mm"):
            err(2, 500, f"part {pid}", f"count {n} needs centers_mm")
        if p.get("centers_mm") and int(p.get("count", len(p["centers_mm"]))) != len(p["centers_mm"]):
            err(2, 500, f"part {pid}", f"count {p.get('count')} != {len(p['centers_mm'])} centers")
        if e and bb and max(e) > 1.05 * max(bb) + 1:
            err(3, max(e) - max(bb), f"part {pid}", f"dim {max(e):g} mm exceeds the whole bbox {bb}")
    inst = [i for p in parts for i in expand(p)]
    if len(parts) > 1:
        for pid, p, c in inst:
            if c is None and p.get("prim") != "lathe" and extent(p) and p.get("role") != "reference":
                err(2, 450, f"part {pid}", "no placement (center_mm/centers_mm): cannot be checked or built")
    # bbox containment (origin = base centre)
    if bb:
        tol = max(1.0, th["dim_tol_mm"])
        box = [[-bb[0] / 2, bb[0] / 2], [-bb[1] / 2, bb[1] / 2], [0, bb[2]]]
        lo = [1e18] * 3
        hi = [-1e18] * 3
        for pid, p, c in inst:
            a = aabb(p, c)
            if not a:
                continue
            for k in range(3):
                lo[k], hi[k] = min(lo[k], a[k][0]), max(hi[k], a[k][1])
                over = max(box[k][0] - a[k][0], a[k][1] - box[k][1])
                if over > tol:
                    err(3, over, f"part {pid}", f"outside the bbox on {'xyz'[k]} by {over:.1f} mm")
        if hi[0] > -1e17:
            for k in range(3):
                if (hi[k] - lo[k]) < bb[k] - 2 * th["dim_tol_mm"] and bb[k] > 0:
                    err(2, bb[k] - (hi[k] - lo[k]), "plan", f"parts span only {hi[k] - lo[k]:.1f} mm on {'xyz'[k]}, bbox says {bb[k]:g}")
    # overlap of unrelated parts
    dep = {p["id"]: set(p.get("depends_on", [])) for p in parts if "id" in p}
    related = lambda a, b: a in dep.get(b, ()) or b in dep.get(a, ())
    boxes = [(pid, p, aabb(p, c)) for pid, p, c in inst]
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            (a, pa, A), (b, pb, B) = boxes[i], boxes[j]
            if not A or not B or pa is pb or related(pa["id"], pb["id"]) or pa.get("prim") == "lathe" or pb.get("prim") == "lathe":
                continue
            pen = min(min(A[k][1], B[k][1]) - max(A[k][0], B[k][0]) for k in range(3))
            if pen > th["max_overlap_mm"]:
                err(2, pen, f"{a} x {b}", f"overlap {pen:.1f} mm > {th['max_overlap_mm']:g} (not depends_on): shrink or declare depends_on")
    # stacks
    for s in plan.get("stacks", []):
        ax = "xyz".index(s.get("axis", "z"))
        iv = sorted({(round(a[ax][0], 2), round(a[ax][1], 2)) for pid, p, c in inst if p["id"] in s["parts"] for a in [aabb(p, c)] if a})
        if not iv:
            err(2, 500, "stack", f"stack {s['parts']}: no placed parts")
            continue
        sumlen = sum(b - a for a, b in iv)
        gaps = [iv[k + 1][0] - iv[k][1] for k in range(len(iv) - 1)]
        span = iv[-1][1] - iv[0][0]
        tol = s.get("tol_mm", 1.0)
        if abs(span - s["total_mm"]) > tol:
            err(3, abs(span - s["total_mm"]), f"stack {s['axis']}", f"stacked span {span:.1f} (sum {sumlen:.1f} + gaps {sum(gaps):.1f}) != total {s['total_mm']:g} mm")
        for g in gaps:
            if abs(g - s.get("gap_mm", 0)) > s.get("gap_tol_mm", 1.0):
                err(2, abs(g - s.get("gap_mm", 0)), f"stack {s['axis']}", f"gap {g:.1f} mm != expected {s.get('gap_mm', 0):g}")
                break
    # symmetry: every placed instance off a mirror plane needs a partner (same prim + dims) at the mirrored centre
    st = plan.get("symmetry", {}).get("tol_mm", 1.0)
    for a in ["xyz".index(q) for q in plan.get("symmetry", {}).get("axes", [])]:
        for pid, p, c in inst:
            if c is None or abs(c[a]) <= st:
                continue
            e = extent(p)
            m = [(-c[k] if k == a else c[k]) for k in range(3)]
            tl = max(st, p.get("tol_mm", 0))
            ok = any(i2 != pid and c2 is not None and q.get("prim") == p.get("prim") and extent(q) and e
                     and all(abs(x - y) <= tl for x, y in zip(extent(q), e)) and all(abs(x - y) <= tl for x, y in zip(c2, m))
                     for i2, q, c2 in inst)
            if not ok:
                err(2, abs(c[a]), f"part {pid}", f"no mirror partner across {'xyz'[a]}=0 (centre {[_f(v, 1) for v in c]}, symmetry {plan['symmetry']['axes']})")
    # animation
    an = plan.get("animation") or {}
    if not an.get("ready", False) or not an.get("notes"):
        err(2, 400, "plan.animation", "animation-ready notes missing (owner rule: pivots/loops, rest pose, named parts)")
    for j in an.get("joints", []):
        if j.get("part") not in ids:
            err(2, 300, f"joint {j.get('name')}", f"joint part {j.get('part')!r} not in parts")
    # budget
    tb = plan.get("tri_budget")
    tris = sum(est_tris(p) for p in parts)
    if not tb:
        err(2, 300, "plan.tri_budget", "tri_budget missing")
    elif tris > tb:
        err(2, tris - tb, "plan.tri_budget", f"estimated {tris} tris > budget {tb}")
    # spec contradictions
    if spec is None and plan.get("spec_ref"):
        pth = plan["spec_ref"] if os.path.isabs(plan["spec_ref"]) or not spec_dir else os.path.join(spec_dir, plan["spec_ref"])
        if os.path.isfile(pth):
            with open(pth, encoding="utf-8") as f:
                spec = json.load(f)
    if spec:
        bi = spec["build_inputs"]
        d = bi["dims_mm"]
        sb = [d["width"], d["depth"], d["height"]]
        if bb:
            for k in range(3):
                if abs(sb[k] - bb[k]) > max(th["dim_tol_mm"], 0.01 * sb[k]):
                    err(3, abs(sb[k] - bb[k]), "plan.bbox_mm", f"bbox {'xyz'[k]} {bb[k]:g} contradicts the measured {sb[k]:g} mm")
        vals = {v["id"]: v for v in spec.get("values", [])}
        for p in parts:
            s = p.get("source") or {}
            if s.get("spec_id") in vals and s.get("dim") and extent(p):
                sv = vals[s["spec_id"]]["value"]
                pv = {"x": extent(p)[0], "y": extent(p)[1], "z": extent(p)[2], "rmax": 2 * p["rmax_mm"] if p.get("rmax_mm") else None, "r": 2 * p["r_mm"] if p.get("r_mm") else None, "h": p.get("h_mm")}.get(s["dim"])  # rmax/r compare as DIAMETER
                if pv is not None and abs(pv - sv) > max(p.get("tol_mm", 2), th["dim_tol_mm"]):
                    err(3, abs(pv - sv), f"part {p['id']}", f"{s['dim']} {pv:g} contradicts spec item #{s['spec_id']} = {sv:g} mm")
        worst = []
        for key, axis, label in (("front_profile_z_width_centre", 0, "front"), ("side_profile_z_depth_centre", 1, "side")):
            for z, w, _c in bi.get(key, []):
                if z < 8 or z > (bb[2] if bb else 1e9) - 8:
                    continue
                pw = width_at(parts, z, axis)
                if pw and abs(pw[0] - w) > th["profile_tol_mm"]:
                    worst.append((abs(pw[0] - w), label, z, pw[0], w))
        if worst:
            worst.sort(reverse=True)
            dz, lab, z, a, b = worst[0]
            err(3, dz, "plan silhouette", f"{lab} width at z={z:g}: plan {a:.1f} vs measured {b:.1f} mm ({len(worst)} heights off > {th['profile_tol_mm']:g} mm)")
    E.sort(key=lambda e: (-e["sev"], -e["mm"]))
    return {"ok": not any(e["sev"] >= 2 for e in E), "errors": E, "warnings": W, "est_tris": tris, "parts": len(parts), "seconds": _f(time.time() - t0, 3)}


def fmt_check(r, top=15):
    L = [f"plan check: {'OK' if r['ok'] else 'FAIL'}  parts={r['parts']} est_tris={r['est_tris']}  {len(r['errors'])} issues, {len(r['warnings'])} warnings  ({r['seconds']}s)"]
    for k, e in enumerate(r["errors"][:top], 1):
        L.append(f"{k}. [{['', 'note', 'ERR', 'BLOCK'][e['sev']]}] {e['where']}: {e['msg']}")
    for w in r["warnings"][:5]:
        L.append(f"   warn {w['where']}: {w['msg']}")
    return "\n".join(L)


# --------------------------------------------------------------------------- md
def md(plan):
    th = dict(DEFAULT_TH, **plan.get("thresholds", {}))
    bb = plan["bbox_mm"]
    L = [f"# Build plan: {plan['name']}  ({plan['schema']})",
         f"Size {bb[0]:g} x {bb[1]:g} x {bb[2]:g} mm (X x Y x Z, origin base centre, Z up, front -Y) | style {plan.get('style')} | budget {plan.get('tri_budget')} tris | symmetry {plan.get('symmetry', {}).get('axes')}",
         f"Animation-ready: {plan.get('animation', {}).get('kind')} - {plan.get('animation', {}).get('notes', '')[:150]}"]
    for j in plan.get("animation", {}).get("joints", []):
        L.append(f"  joint {j.get('name')}: part {j.get('part')} axis {j.get('axis')} {j.get('min')}..{j.get('max')} deg")
    L.append(f"Accept: dims within {th['dim_tol_mm']:g} mm, centres {th['center_tol_mm']:g} mm, IoU >= {th['iou_min']}, shade >= {th['shade_min']}, contours <= {th['contour_mm']:g} mm, QA errors {th['qa_errors']}, tris <= budget")
    L.append("## Parts (build order = list order; depends_on in brackets)")
    for p in plan["parts"]:
        e = extent(p)
        n = max(int(p.get("count", 1)), len(p.get("centers_mm") or []) or 1)
        dims = "x".join(f"{v:g}" for v in e) if e else "?"
        s = p.get("source") or {}
        src = f"{s.get('view', s.get('brief', '?'))}" + (f"#{s['spec_id']}" if s.get("spec_id") else "")
        L.append(f"- {p['id']}{' x%d' % n if n > 1 else ''}: {p.get('prim')} {dims} mm +-{p.get('tol_mm', th['dim_tol_mm']):g}"
                 f"{' [' + ','.join(p['depends_on']) + ']' if p.get('depends_on') else ''}{'  GUESS' if p.get('guess') else ''}")
        L.append(f"    how: {p.get('method', '?')} | why: {p.get('why', '?')} | from: {src}")
        if p.get("profile_mm"):
            L.append("    profile (r,z): " + " ".join(f"({a:g},{b:g})" for a, b in p["profile_mm"][:14]))
    for s in plan.get("stacks", []):
        L.append(f"Stack {s['axis']}: {s['parts']} total {s['total_mm']:g} mm, gaps {s.get('gap_mm', 0):g}")
    if plan.get("open_questions"):
        L.append("## Open questions (decide before building)")
        L += [f"- {q}" for q in plan["open_questions"][:8]]
    return "\n".join(L[:60])


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser(description="build plan: init / check / md")
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("init")
    a.add_argument("--spec", required=True)
    a.add_argument("--card")
    a.add_argument("--tri-budget", type=int, default=3000)
    a.add_argument("--style")
    a.add_argument("--name")
    a.add_argument("--pack", help="ref pack dir with top_shaded.png (default: the spec's folder); lathe parts get inner_mm from it")
    a.add_argument("--out", required=True)
    c = sp.add_parser("check")
    c.add_argument("plan")
    c.add_argument("--spec")
    c.add_argument("--json", action="store_true")
    i = sp.add_parser("inner", help="measure the inner shell of the lathe part from the top shaded view and write it into the plan")
    i.add_argument("plan")
    i.add_argument("--pack", required=True)
    m = sp.add_parser("md")
    m.add_argument("plan")
    m.add_argument("--out")
    n = ap.parse_args(argv)
    if n.cmd == "init":
        p = init(_load(n.spec), _load(n.card) if n.card else None, n.tri_budget, n.style, os.path.abspath(n.spec), n.name, n.pack)
        os.makedirs(os.path.dirname(os.path.abspath(n.out)), exist_ok=True)
        with open(n.out, "w", encoding="utf-8") as f:
            json.dump(p, f, indent=1)
        print(f"plan draft -> {n.out}: {len(p['parts'])} parts, {len(p['open_questions'])} open questions; edit, then `plan.py check`")
        return 0
    p = _load(n.plan)
    if n.cmd == "inner":
        mi = measure_inner(n.pack, p)
        print(json.dumps(mi))
        if "error" in mi:
            return 1
        next(q for q in p["parts"] if q.get("prim") == "lathe")["inner_mm"] = mi
        with open(n.plan, "w", encoding="utf-8") as f:
            json.dump(p, f, indent=1)
        return 0
    if n.cmd == "check":
        r = check(p, _load(n.spec) if n.spec else None, os.path.dirname(os.path.abspath(n.plan)))
        print(json.dumps(r) if n.json else fmt_check(r))
        return 0 if r["ok"] else 1
    t = md(p)
    if n.out:
        with open(n.out, "w", encoding="utf-8") as f:
            f.write(t + "\n")
    print(t)
    return 0


if __name__ == "__main__":
    sys.exit(main())
