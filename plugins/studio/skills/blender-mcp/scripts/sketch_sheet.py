#!/usr/bin/env python3
"""sketch_sheet: one-call DESIGN BLUEPRINT SHEET for a humanoid body (a sketch the owner judges before any model is built).

No image generators: the base body is segmented by body_seg.py (18 named parts) in headless Blender, then flat-colour
orthographic views are drawn with PIL (front / side / back, no lighting), plus seams, joint symbols and a legend.

Usage (host python 3.9+ with numpy + PIL; Blender found like run_in_blender.py: $BLENDER_EXE, PATH, install dirs):
  python sketch_sheet.py --blend BODY.blend [--object MESH] --spec SPEC.json --out SHEET.png [--check]
  python sketch_sheet.py --blend BODY.blend --spec SPEC.json --check          (checks only, no PNG)
  options: --size 2400x1600  --no-cache  --work DIR (default $STUDIO_SCRATCH/sketch_cache, else the OS temp dir)
Segmentation is cached per (blend mtime, object) in --work, so repeat calls take a few seconds.
Prints one JSON: {"ok","out","runtime_s","check":{...}}.  Exit 0 ok, 1 error / failed check.

spec.json
{
 "title": "Mech Maiden",                      # sheet title
 "idea": "one-line concept",
 "zones": {                                   # body_seg part name or glob; '.L' and '_L' both accepted; exact beats glob
    "forearm.*": {"material": "steel"},       #   parts: head neck chest abdomen pelvis + upper_arm forearm hand thigh shin foot (_L/_R)
    "chest": {"material": "ceramic"} },       #   unlisted parts -> "(base)" grey, counted in the legend
 "materials": {                               # name -> colour + function reason (why must be non-empty)
    "steel": {"rgb": "#8a97a6", "why": "load-bearing limbs",
              "accent": false,                #   optional: true = accent material (area warn > 10 %); names gold/brass/accent/kintsugi/glow count too
              "single_zone": false} },        #   optional: true = exempt from the upper+lower colour-rhythm rule (or write 'only' in why)
 "joints": [                                  # symbol at the joint centre (front, side, back views)
    {"name": "knee.L", "type": "ball|drum|hinge|slide", "dof": "1|2|3", "rom": "0..140",
     "visible_core": true,                    #   true = gold core dot (the mechanism is shown)
     "between": ["thigh.L","shin.L"],         #   optional override; default from the name, see below
     "pos": [0.10, -0.02, 0.55],              #   optional: symbol centre xyz in metres (body frame, z up from floor); default = part-boundary centre
     "pos_frac": [0.6, 0.5, 0.3],             #   optional alternative to pos: fractions of the body bbox
     "r_mm": 36,                              #   optional: draw the ball at its TRUE radius in mm (filled brass sphere + highlight; also sets accent area)
     "why": "reason"} ],
 "seams": [                                   # drawn at the boundary of two parts (all other part boundaries: faint line)
    {"between": ["thigh.L","shin.L"], "style": "gap|line|kintsugi", "why": "reason"} ],
 "signature": {"where": "chest", "what": "one line"},     # gold callout on the front view
 "smooth_anatomy": true                       # Taubin smoothing pass: nipples / groin detail do not show
}
Joint name -> part pair defaults: neck=(neck,chest) head=(head,neck) waist=(abdomen,pelvis) spine=(chest,abdomen) shoulder=(chest,upper_arm)
 elbow=(upper_arm,forearm) wrist=(forearm,hand) hip=(pelvis,thigh) knee=(thigh,shin) ankle=(shin,foot); side from the .L/.R suffix.

--check JSON keys: accent_area_pct (warn > 10), seams_on_joint (every seam pair has a joint at that boundary), colour_rhythm (each material
in upper AND lower body, >= 5 % each, unless exempt), whys (joint / seam / material non-empty), joint_locations, unknown_names, area_pct, overall.
Symbols: circle = ball, square = drum, bar = hinge, arrow bar = slide; label = name, type, DOF, ROM.
"""
import argparse
import fnmatch
import hashlib
import json
import math
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WORK_DEFAULT = None  # -> run_in_blender.scratch_dir("sketch_cache"): $STUDIO_SCRATCH or the OS temp dir
LIMB = ("upper_arm", "forearm", "hand", "thigh", "shin", "foot")
JOINT_PAIRS = {"neck": ("neck", "chest"), "head": ("head", "neck"), "waist": ("abdomen", "pelvis"), "spine": ("chest", "abdomen"),
               "shoulder": ("chest", "upper_arm"), "elbow": ("upper_arm", "forearm"), "wrist": ("forearm", "hand"),
               "hip": ("pelvis", "thigh"), "knee": ("thigh", "shin"), "ankle": ("shin", "foot")}
ACCENT_WORDS = ("gold", "brass", "accent", "kintsugi", "glow", "emissive", "core")
BASE_RGB = "#7d8a99"
BG = (11, 31, 54)
GRID = (20, 48, 80)
INK = (170, 218, 255)
DIM = (120, 160, 195)
GOLD = (236, 190, 70)
WHITE = (240, 248, 255)


def norm(n):
    return n.replace(".", "_")


# ----------------------------------------------------------------------------------------------- Blender side
def dump_mode(a):
    import bpy
    import numpy as np
    sys.path.insert(0, HERE)
    import body_seg
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    obj = bpy.data.objects[a.object] if a.object else max(meshes, key=lambda o: len(o.data.polygons))
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    me.calc_loop_triangles()
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", V)
    V = V.reshape(-1, 3)
    mw = np.array(obj.matrix_world)
    V = V @ mw[:3, :3].T + mw[:3, 3]
    T = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", T)
    T = T.reshape(-1, 3).astype(np.int64)
    res = None
    for div in (130, 100, 160, 200, 80, 110, 150):  # voxel resolution retry: low-poly bodies can fail the limb-length sanity at one div
        res = body_seg.humanoid_segments(V, T, np.arange(len(T)), V.min(0), V.max(0), div=div, debug=bool(os.environ.get("MC_DEBUG")))
        if res is not None:
            print("@@DIV@@", div)
            break
    if res is None:
        raise SystemExit("humanoid segmentation failed (needs a standing T/A-pose body, Z up)")
    lab, info, _extra = res
    names = [str(i["role"]) for i in info]
    np.savez(a.npz, V=V.astype(np.float32), T=T.astype(np.int32), lab=np.asarray(lab, np.int32), names=np.array(names))
    print("@@DUMP@@", obj.name, len(T), "tris", names)


# ----------------------------------------------------------------------------------------------- geometry
def load_geo(a):
    import numpy as np
    sys.path.insert(0, HERE)
    import run_in_blender as rib
    a.work = a.work or rib.scratch_dir("sketch_cache")
    os.makedirs(a.work, exist_ok=True)
    key = hashlib.md5((os.path.abspath(a.blend) + str(os.path.getmtime(a.blend)) + str(a.object)).encode()).hexdigest()[:12]
    npz = os.path.join(a.work, "seg_%s.npz" % key)
    cached = os.path.isfile(npz) and not a.no_cache
    if not cached:
        exe = rib.find_blender()
        if not exe:
            raise SystemExit("Blender not found: set BLENDER_EXE")
        cmd = [exe, "-b", a.blend, "--factory-startup", "-P", os.path.abspath(__file__), "--", "_dump", "--npz", npz]
        if a.object:
            cmd += ["--object", a.object]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if not os.path.isfile(npz):
            raise SystemExit("blender dump failed:\n" + (r.stdout + r.stderr)[-1500:])
    d = np.load(npz, allow_pickle=False)
    return d["V"].astype(np.float64), d["T"].astype(np.int64), d["lab"].astype(np.int64), [str(x) for x in d["names"]], cached


def smooth(V, T, iters=24, lam=0.5, mu=-0.53):
    """Taubin smoothing: removes small relief (nipples, groin) without shrinking the limbs."""
    import numpy as np
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    E = np.concatenate([E, E[:, ::-1]])
    cnt = np.bincount(E[:, 0], minlength=len(V)).astype(float)
    cnt[cnt == 0] = 1
    P = V.copy()
    for _ in range(iters):
        for f in (lam, mu):
            S = np.stack([np.bincount(E[:, 0], weights=P[E[:, 1], c], minlength=len(P)) for c in range(3)], 1)
            P = P + f * (S / cnt[:, None] - P)
    return P


def match_parts(pat, names):
    p = norm(pat)
    return [i for i, n in enumerate(names) if n == p or fnmatch.fnmatchcase(n, p)]


def accent_material(spec):
    mats = spec.get("materials", {})
    for m, d in mats.items():
        if d.get("accent"):
            return m
    for m in mats:
        if any(w in m.lower() for w in ACCENT_WORDS):
            return m
    return None


def analyse(spec, V, T, lab, names):
    """Zones -> material per part, areas, boundary edges, joint centres (no drawing)."""
    import numpy as np
    A = 0.5 * np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1)
    tot = float(A.sum())
    mats = spec.get("materials", {})
    part_mat = {i: None for i in range(len(names))}
    unknown = []
    zones = spec.get("zones", {})
    for exact_pass in (False, True):
        for pat, z in zones.items():
            if (not any(c in pat for c in "*?[")) != exact_pass:
                continue
            ids = match_parts(pat, names)
            if not ids:
                unknown.append("zone:" + pat)
            for i in ids:
                part_mat[i] = z.get("material")
    for pat, z in zones.items():
        if z.get("material") not in mats:
            unknown.append("material:%s (zone %s)" % (z.get("material"), pat))
    tri_mat = np.array([(part_mat[int(l)] if part_mat[int(l)] in mats else "(base)") for l in lab], dtype=object)
    zc = V[T].mean(1)[:, 2]
    upper = zc >= V[:, 2].min() + 0.52 * (V[:, 2].max() - V[:, 2].min())
    area_pct, up_abs, low_abs = {}, {}, {}  # all in % of total body area; up_pct/low_pct derived after the core correction
    for m in list(mats) + ["(base)"]:
        s = tri_mat == m
        area_pct[m] = 100.0 * float(A[s].sum()) / tot
        up_abs[m] = 100.0 * float(A[s & upper].sum()) / tot
        low_abs[m] = 100.0 * float(A[s & ~upper].sum()) / tot
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    tid = np.tile(np.arange(len(T)), 3)
    Es = np.sort(E, 1)
    order = np.lexsort((Es[:, 1], Es[:, 0]))
    Es, tid = Es[order], tid[order]
    i1 = np.nonzero((Es[1:] == Es[:-1]).all(1))[0]
    ea, ta, tb = Es[i1], tid[i1], tid[i1 + 1]
    diff = lab[ta] != lab[tb]
    bedges, bt1, bt2 = ea[diff], ta[diff], tb[diff]
    pair_edges = {}
    for k in range(len(bedges)):
        pair_edges.setdefault(tuple(sorted((int(lab[bt1[k]]), int(lab[bt2[k]])))), []).append(k)

    def joint_centre(pair):
        ks = pair_edges.get(tuple(sorted(pair)))
        if ks:
            return (0.5 * (V[bedges[ks, 0]] + V[bedges[ks, 1]])).mean(0)
        return 0.5 * (V[T[lab == pair[0]]].reshape(-1, 3).mean(0) + V[T[lab == pair[1]]].reshape(-1, 3).mean(0))

    joints = []
    for j in spec.get("joints", []):
        pair = None
        if j.get("between"):
            r = [match_parts(n, names) for n in j["between"]]
            if all(r):
                pair = (r[0][0], r[1][0])
        else:
            base, _, side = j["name"].partition(".")
            if base in JOINT_PAIRS:
                pn = [x + (("_" + side) if (side and x in LIMB) else "") for x in JOINT_PAIRS[base]]
                r = [match_parts(n, names) for n in pn]
                if all(r):
                    pair = (r[0][0], r[1][0])
        ctr = joint_centre(pair) if pair else None
        ks = pair_edges.get(tuple(sorted(pair))) if pair else None
        rad = float(np.linalg.norm(0.5 * (V[bedges[ks, 0]] + V[bedges[ks, 1]]) - ctr, axis=1).mean()) if ks else 0.05
        if j.get("pos") is not None:  # optional override of the symbol centre: [x, y, z] metres in the body's own frame (z up from the floor)
            ctr = np.asarray(j["pos"], float).reshape(3)
        elif j.get("pos_frac") is not None:  # or fractions [fx, fy, fz] of the body bounding box
            ctr = V.min(0) + np.asarray(j["pos_frac"], float).reshape(3) * (V.max(0) - V.min(0))
        if j.get("r_mm"):  # true sphere radius (mm): the accent area uses the same disc
            rad = float(j["r_mm"]) / 1000.0 / 0.8
        joints.append(dict(j=j, pair=pair, adjacent=bool(pair) and tuple(sorted(pair)) in pair_edges, centre=ctr, r=rad))
    seams = []
    for s in spec.get("seams", []):
        r = [match_parts(n, names) for n in s["between"]]
        seams.append(dict(s=s, pairs=[(x, y) for x in r[0] for y in r[1] if tuple(sorted((x, y))) in pair_edges]))
    # visible_core joints count as accent-material area: a disc of 0.8 x ring radius on the body surface
    acc_m = accent_material(spec)
    zmin, zmax = float(V[:, 2].min()), float(V[:, 2].max())
    core_pct = 0.0
    for jt in joints:
        if not (acc_m and jt["j"].get("visible_core") and jt["pair"]):
            continue
        a = 100.0 * math.pi * (0.8 * jt["r"]) ** 2 / tot
        for part in jt["pair"]:
            m = part_mat[part] if part_mat[part] in mats else "(base)"
            if m == acc_m or area_pct[m] <= 0:
                continue
            take = min(a / 2, area_pct[m])
            fr = take / area_pct[m]
            up_abs[m] -= up_abs[m] * fr
            low_abs[m] -= low_abs[m] * fr
            area_pct[m] -= take
            area_pct[acc_m] += take
            core_pct += take
            (up_abs if jt["centre"][2] >= zmin + 0.52 * (zmax - zmin) else low_abs)[acc_m] += take
    up_pct = {m: (100.0 * up_abs[m] / area_pct[m] if area_pct[m] > 0 else 0.0) for m in area_pct}
    low_pct = {m: (100.0 * low_abs[m] / area_pct[m] if area_pct[m] > 0 else 0.0) for m in area_pct}
    return dict(tot=tot, part_mat=part_mat, area_pct=area_pct, up_pct=up_pct, low_pct=low_pct, unknown=unknown, core_pct=core_pct, acc_m=acc_m,
                bedges=bedges, bt1=bt1, bt2=bt2, joints=joints, seams=seams)


def run_checks(spec, an):
    mats = spec.get("materials", {})
    out = {}
    acc = {m: round(an["area_pct"].get(m, 0.0), 2) for m, d in mats.items() if d.get("accent") or any(w in m.lower() for w in ACCENT_WORDS)}
    tot_acc = round(sum(acc.values()), 2)
    out["accent_area_pct"] = dict(by_material=acc, total=tot_acc, limit=10, status="warn" if tot_acc > 10 else "ok")
    bad = []
    for sm in an["seams"]:
        nm = "|".join(sm["s"]["between"])
        if not sm["pairs"]:
            bad.append("%s (parts unknown or not adjacent)" % nm)
        elif not any(jt["pair"] and tuple(sorted(jt["pair"])) == tuple(sorted(p)) for p in sm["pairs"] for jt in an["joints"]):
            bad.append("%s (no joint at this boundary)" % nm)
    out["seams_on_joint"] = dict(status="fail" if bad else "ok", bad=bad, seams=len(an["seams"]))
    rb = []
    for m, d in mats.items():
        if an["area_pct"].get(m, 0) <= 0:
            rb.append("%s unused" % m)
        elif not (d.get("single_zone") or "only" in str(d.get("why", "")).lower()) and (an["up_pct"][m] < 5 or an["low_pct"][m] < 5):
            rb.append("%s upper %.0f%% / lower %.0f%%" % (m, an["up_pct"][m], an["low_pct"][m]))
    out["colour_rhythm"] = dict(status="warn" if rb else "ok", issues=rb,
                                upper_lower_pct={m: [round(an["up_pct"][m]), round(an["low_pct"][m])] for m in mats})
    miss = ["%s:%s" % (k, it.get("name") or "|".join(it.get("between", []))) for k in ("joints", "seams") for it in spec.get(k, [])
            if not str(it.get("why", "")).strip()]
    miss += ["material:" + m for m, d in mats.items() if not str(d.get("why", "")).strip()]
    out["whys"] = dict(status="fail" if miss else "ok", missing=miss)
    nj = [jt["j"]["name"] for jt in an["joints"] if jt["centre"] is None or not jt["adjacent"]]
    out["joint_locations"] = dict(status="fail" if nj else "ok", unresolved_or_not_adjacent=nj)
    out["unknown_names"] = dict(status="warn" if an["unknown"] else "ok", items=an["unknown"])
    out["area_pct"] = {k: round(v, 2) for k, v in an["area_pct"].items() if v > 0}
    st = [v["status"] for v in out.values() if isinstance(v, dict) and "status" in v]
    out["overall"] = "fail" if "fail" in st else ("warn" if "warn" in st else "ok")
    return out


# ----------------------------------------------------------------------------------------------- drawing
def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def get_font(size, bold=False):
    from PIL import ImageFont
    for f in (["segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]) + ["DejaVuSans.ttf"]:
        for base in ("C:/Windows/Fonts/", ""):
            try:
                return ImageFont.truetype(base + f, size)
            except Exception:
                pass
    return ImageFont.load_default(size)


def wrap(text, font, width):
    lines, cur = [], ""
    for w in str(text).split():
        t = (cur + " " + w).strip()
        if font.getlength(t) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


def project(P, view):
    """-> sx (screen right), sy (up), depth. The face looks to -Y, character left = +X."""
    if view == "front":
        return P[:, 0], P[:, 2], -P[:, 1]
    if view == "side":
        return P[:, 1], P[:, 2], P[:, 0]
    return -P[:, 0], P[:, 2], P[:, 1]


def draw_body(Vs, T, lab, an, colours, scale, H0, W, Ht, view, ox, oy, minx, SS):
    import numpy as np
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    sx, sy, dp = project(Vs, view)
    px = (ox + (sx - minx) * scale) * SS
    py = (oy + (H0 - sy) * scale) * SS
    n = np.cross(Vs[T[:, 1]] - Vs[T[:, 0]], Vs[T[:, 2]] - Vs[T[:, 0]])
    facing = (n @ np.array({"front": (0, -1, 0), "side": (1, 0, 0), "back": (0, 1, 0)}[view], float)) > 0
    order = np.argsort(dp[T].mean(1))  # far first
    rank = np.empty(len(T), int)
    rank[order] = np.arange(len(T))
    img = Image.new("RGBA", (W * SS, Ht * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    be, b1, b2 = an["bedges"], an["bt1"], an["bt2"]
    seam_style = {tuple(sorted(p)): sm["s"].get("style", "line") for sm in an["seams"] for p in sm["pairs"]}
    per_tri = {}
    for k in range(len(be)):
        a, b = int(b1[k]), int(b2[k])
        c = a if rank[a] > rank[b] else b
        if not facing[c]:
            c = b if c == a else a
            if not facing[c]:
                continue
        per_tri.setdefault(c, []).append(k)
    rng = np.random.RandomState(7)
    idimg = Image.new("RGB", img.size, (0, 0, 0))  # triangle-id buffer: occlusion test for the crack overlay
    idd = ImageDraw.Draw(idimg)
    cracks = []
    for t in order:
        if not facing[t]:
            continue
        i0, i1, i2 = T[t]
        tri = [(px[i0], py[i0]), (px[i1], py[i1]), (px[i2], py[i2])]
        d.polygon(tri, fill=colours[int(lab[t])] + (255,))
        idd.polygon(tri, fill=((int(t) + 1) & 255, ((int(t) + 1) >> 8) & 255, ((int(t) + 1) >> 16) & 255))
        for k in per_tri.get(int(t), ()):
            st = seam_style.get(tuple(sorted((int(lab[b1[k]]), int(lab[b2[k]])))))
            a_, b_ = be[k]
            seg = [(px[a_], py[a_]), (px[b_], py[b_])]
            if st is None:
                d.line(seg, fill=(18, 36, 58, 255), width=SS)
            elif st == "gap":
                d.line(seg, fill=BG + (255,), width=8 * SS)
            elif st == "kintsugi":
                cracks.append((k, seg))
            else:
                d.line(seg, fill=(8, 18, 30, 255), width=int(2.6 * SS))
    al = img.split()[3]
    rim = ImageChops.subtract(al.filter(ImageFilter.MaxFilter(2 * SS + 1)), al)
    img.paste(Image.new("RGBA", img.size, INK + (255,)), (0, 0), rim)
    if cracks:  # thin gold crack: wandering main line + short branches fanning a few cm onto both shells, only where visible
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        cm = 0.01 * scale * SS
        for k, seg in cracks:
            (x0, y0), (x1, y1) = seg
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            ix, iy = int(mx), int(my)
            if not (0 <= ix < idimg.width and 0 <= iy < idimg.height):
                continue
            r_, g_, b_ = idimg.getpixel((ix, iy))
            if (r_ | g_ << 8 | b_ << 16) - 1 not in (int(b1[k]), int(b2[k])):
                continue
            L = max(math.hypot(x1 - x0, y1 - y0), 1e-6)
            ux, uy = (x1 - x0) / L, (y1 - y0) / L
            nx, ny = -uy, ux
            w1, w2 = rng.uniform(-0.7, 0.7) * cm, rng.uniform(-0.7, 0.7) * cm
            main = [(x0 + nx * w1, y0 + ny * w1), (mx + nx * (w1 + w2) / 2, my + ny * (w1 + w2) / 2), (x1 + nx * w2, y1 + ny * w2)]
            ld.line(main, fill=(60, 38, 8, 255), width=int(3.4 * SS))
            ld.line(main, fill=GOLD + (255,), width=int(2.0 * SS))
            if rng.rand() < 0.5:
                sgn = 1 if rng.rand() < 0.5 else -1
                ang, cx_, cy_ = rng.uniform(-0.5, 0.5), mx, my
                for s_ in range(int(rng.randint(2, 4))):
                    ln = rng.uniform(1.0, 1.8) * cm
                    dx = (nx * math.cos(ang) + ux * math.sin(ang)) * sgn
                    dy = (ny * math.cos(ang) + uy * math.sin(ang)) * sgn
                    ex, ey = cx_ + dx * ln, cy_ + dy * ln
                    ld.line([(cx_, cy_), (ex, ey)], fill=GOLD + (255,), width=max(SS, int((1.3 - 0.3 * s_) * SS)))
                    cx_, cy_, ang = ex, ey, ang + rng.uniform(-0.8, 0.8)
        clip = ImageChops.multiply(lay.split()[3], al)
        lay.putalpha(clip)
        img.alpha_composite(lay)
    return img


def _dash(d, pts, col, on=5, off=4):
    """Dashed closed polyline."""
    for (xa, ya), (xb, yb) in zip(pts, pts[1:] + pts[:1]):
        L = math.hypot(xb - xa, yb - ya)
        s = 0.0
        while s < L:
            e = min(s + on, L)
            d.line([(xa + (xb - xa) * s / L, ya + (yb - ya) * s / L), (xa + (xb - xa) * e / L, ya + (yb - ya) * e / L)], fill=col, width=1)
            s += on + off


def draw_symbol(d, x, y, typ, core, col, r=15, acc=GOLD):
    """core: filled accent-colour metal disc/square/bar with a thin dark outline; else small dashed outline, no fill."""
    dark = (24, 22, 20)
    if typ == "slide":
        shape = [(x - r * .45, y - r * 1.2), (x + r * .45, y - r * 1.2), (x + r * .45, y + r * 1.2), (x - r * .45, y + r * 1.2)]
    elif typ == "hinge":
        shape = [(x - r * 1.15, y - r * .38), (x + r * 1.15, y - r * .38), (x + r * 1.15, y + r * .38), (x - r * 1.15, y + r * .38)]
    elif typ == "drum":
        shape = [(x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r)]
    else:
        shape = None
    if core:
        if shape is None:
            d.ellipse([x - r, y - r, x + r, y + r], fill=acc, outline=dark, width=2)
            d.ellipse([x - r * .35, y - r * .35, x + r * .35, y + r * .35], outline=dark, width=1)
        else:
            d.polygon(shape, fill=acc, outline=dark, width=2)
            d.ellipse([x - r * .25, y - r * .25, x + r * .25, y + r * .25], outline=dark, width=1)
    else:
        r2 = r * .55
        if shape is None:
            pts = [(x + r2 * math.cos(a * math.pi / 12), y + r2 * math.sin(a * math.pi / 12)) for a in range(24)]
        else:
            pts = [(x + (px_ - x) * .55, y + (py_ - y) * .55) for px_, py_ in shape]
        _dash(d, pts, col)


def joint_text(j):
    rom = ("%s deg" % str(j.get("rom", "")).replace("..", "-")) if j.get("rom") else ""
    return "%s  %s %sDOF %s" % (j["name"], j.get("type", ""), j.get("dof", "?"), rom)


def render(spec, V, T, lab, names, an, out, size):
    import numpy as np
    from PIL import Image, ImageDraw
    Wc, Hc = size
    Vs = smooth(V, T) if spec.get("smooth_anatomy", True) else V
    lo, hi = Vs.min(0), Vs.max(0)
    Vz = Vs.copy()
    Vz[:, 2] -= lo[2]
    mats = spec.get("materials", {})
    colours = [hexrgb(mats[an["part_mat"][i]]["rgb"]) if an["part_mat"].get(i) in mats else hexrgb(BASE_RGB) for i in range(len(names))]
    img = Image.new("RGB", (Wc, Hc), BG)
    d = ImageDraw.Draw(img)
    for gx in range(0, Wc, 50):
        d.line([(gx, 0), (gx, Hc)], fill=GRID, width=1)
    for gy in range(0, Hc, 50):
        d.line([(0, gy), (Wc, gy)], fill=GRID, width=1)
    f_t, f_s, f_b = get_font(44, True), get_font(21, True), get_font(17)
    d.rectangle([20, 20, Wc - 20, 110], outline=INK, width=2, fill=BG)
    d.text((44, 30), str(spec.get("title", "Design sheet")), font=f_t, fill=WHITE)
    d.text((Wc - 40, 38), "DESIGN BLUEPRINT  |  front / side / back  |  orthographic, flat colour", font=f_b, fill=DIM, anchor="ra")
    d.text((Wc - 40, 64), "sketch for owner approval - not a model", font=f_b, fill=DIM, anchor="ra")
    LEG_X = 1700
    am = an.get("acc_m")
    ACC_RGB = hexrgb(mats[am]["rgb"]) if am in mats else hexrgb("#C9A24A")
    area_top, area_h = 125, Hc - 125 - 50
    H0 = hi[2] - lo[2]
    spans = {}
    for v in ("front", "side", "back"):
        sx = project(Vz, v)[0]
        spans[v] = (sx.min(), sx.max())
    mar = {"front": 150, "side": 25, "back": 25}
    gap = {"front": 150, "side": 25, "back": 0}
    wm = sum(s[1] - s[0] for s in spans.values())
    avail = LEG_X - 60 - sum(mar.values()) - sum(gap.values())
    scale = min((area_h - 30) / H0, avail / wm)
    SS = 2
    pos, x = {}, 30
    for v in ("front", "side", "back"):
        w = (spans[v][1] - spans[v][0]) * scale
        pos[v] = (x + mar[v], w)
        x += w + mar[v] + gap[v]
    oy = area_top + 30 + (area_h - 30 - H0 * scale) / 2
    for v in ("front", "side", "back"):
        ox, w = pos[v]
        lay = draw_body(Vz, T, lab, an, colours, scale, H0, Wc, Hc, v, ox, oy, spans[v][0], SS).resize((Wc, Hc), Image.LANCZOS)
        img.paste(lay, (0, 0), lay)
    d = ImageDraw.Draw(img)
    for v in ("front", "side", "back"):
        ox, w = pos[v]
        d.text((ox + w / 2, oy + H0 * scale + 22), v.upper(), font=f_s, fill=INK, anchor="mt")
        d.line([(ox - 10, oy + H0 * scale + 6), (ox + w + 10, oy + H0 * scale + 6)], fill=DIM, width=1)

    def to_scr(P, v):
        sx, sy, _ = project(np.asarray(P, float).reshape(1, 3) - np.array([0, 0, lo[2]]), v)
        return float(pos[v][0] + (sx[0] - spans[v][0]) * scale), float(oy + (H0 - sy[0]) * scale)

    rx = pos["front"][0] - 140
    d.line([(rx, oy), (rx, oy + H0 * scale)], fill=DIM, width=1)
    for yy in (oy, oy + H0 * scale):
        d.line([(rx - 6, yy), (rx + 6, yy)], fill=DIM, width=1)
    d.text((rx, oy - 10), "%.0f cm" % (H0 * 100), font=f_b, fill=DIM, anchor="mb")
    labels = []
    for jt in an["joints"]:
        if jt["centre"] is None:
            continue
        j = jt["j"]
        for v in ("front", "side", "back"):
            x_, y_ = to_scr(jt["centre"], v)
            lum = sum(img.getpixel((int(x_), int(y_)))[:3]) / 3
            rpx = max(9.0, min(80.0, 0.8 * jt["r"] * scale))
            if j.get("r_mm"):
                rpx = float(j["r_mm"]) / 1000.0 * scale  # true size, no clamp
            draw_symbol(d, x_, y_, j.get("type", "ball"), j.get("visible_core"), (25, 35, 55) if lum > 140 else (205, 232, 255), rpx, ACC_RGB)
            if j.get("r_mm") and j.get("type", "ball") == "ball" and j.get("visible_core"):  # sphere cue: light spot
                d.ellipse([x_ - rpx * .55, y_ - rpx * .6, x_ - rpx * .1, y_ - rpx * .2], fill=(255, 236, 170))
            if v == "front":
                labels.append((x_, y_, j))
    mid_x = to_scr(Vs.mean(0), "front")[0]
    fx0, fx1 = pos["front"][0], pos["front"][0] + pos["front"][1]
    for grp, side in (([l for l in labels if l[0] < mid_x - 5], -1), ([l for l in labels if l[0] >= mid_x - 5], 1)):
        last = -999
        for x_, y_, j in sorted(grp, key=lambda t: t[1]):
            ty = max(y_, last + 26)
            last = ty
            tx = fx0 - 10 if side < 0 else fx1 + 10
            d.line([(x_ + side * 17, y_), (tx, ty)], fill=DIM, width=1)
            short = "%s %s" % (j["name"], str(j.get("rom", "")).replace("..", "-"))
            d.text((tx + side * 3, ty), short, font=f_b, fill=INK, anchor="rm" if side < 0 else "lm")
    sg = spec.get("signature")
    if sg:
        ids = match_parts(sg.get("where", ""), names)
        if ids:
            P = V[T[np.isin(lab, ids)]].reshape(-1, 3).mean(0)
            x_, y_ = to_scr(P, "front")
            d.ellipse([x_ - 24, y_ - 24, x_ + 24, y_ + 24], outline=GOLD, width=3)
            d.text((x_, y_ + 2), "*", font=get_font(34, True), fill=GOLD, anchor="mm")
            d.text((pos["front"][0] - 140, area_top + 4), "* = SIGNATURE", font=f_b, fill=GOLD)
    legend(d, spec, an, Wc, Hc, LEG_X)
    img.save(out)


def legend(d, spec, an, Wc, Hc, X):
    mats = spec.get("materials", {})
    W = Wc - X - 34
    for fs in (22, 20, 18, 17, 16, 15, 14, 13):
        fn, fb, fh = get_font(fs), get_font(fs, True), get_font(fs + 3, True)
        y, lh, plan = 134, fs + 6, []
        plan.append(("head", y, "IDEA"))
        y += lh + 8
        for ln in wrap(spec.get("idea", ""), fn, W):
            plan.append(("t", X, y, ln, fn, INK))
            y += lh
        sg = spec.get("signature")
        if sg:
            for ln in wrap("* Signature (%s): %s" % (sg.get("where", ""), sg.get("what", "")), fn, W):
                plan.append(("t", X, y, ln, fn, GOLD))
                y += lh
        y += 10
        plan.append(("head", y, "PALETTE  (% of body surface area)"))
        y += lh + 8
        for m in list(mats) + (["(base)"] if an["area_pct"].get("(base)", 0) > 0.05 else []):
            col = hexrgb(mats[m]["rgb"]) if m in mats else hexrgb(BASE_RGB)
            plan.append(("sw", X, y, col, fs))
            plan.append(("t", X + fs + 14, y, "%s   %.1f %%" % (m, an["area_pct"].get(m, 0)), fb, WHITE))
            y += lh
            for ln in wrap(mats[m]["why"] if m in mats else "no zone assigned", fn, W - fs - 14):
                plan.append(("t", X + fs + 14, y, ln, fn, DIM))
                y += lh - 3
            y += 3
        y += 8
        plan.append(("head", y, "JOINTS  (type, DOF, ROM)"))
        y += lh + 8
        for jt in an["joints"]:
            j = jt["j"]
            plan.append(("sym", X + fs // 2 + 2, y + fs // 2 + 3, j.get("type", "ball"), j.get("visible_core"), max(5, fs // 2 - 3)))
            plan.append(("t", X + fs + 18, y, joint_text(j) + ("  [core shown]" if j.get("visible_core") else ""), fb, WHITE))
            y += lh
            for ln in wrap(j.get("why", ""), fn, W - fs - 18):
                plan.append(("t", X + fs + 18, y, ln, fn, DIM))
                y += lh - 3
            y += 3
        y += 8
        plan.append(("head", y, "SEAMS"))
        y += lh + 8
        for sm in an["seams"]:
            s = sm["s"]
            plan.append(("t", X, y, "%s  [%s]" % (" / ".join(s["between"]), s.get("style", "line")), fb, WHITE))
            y += lh
            for ln in wrap(s.get("why", ""), fn, W):
                plan.append(("t", X, y, ln, fn, DIM))
                y += lh - 3
            y += 3
        if y <= Hc - 45:
            break
    d.rectangle([X - 16, 126, Wc - 22, Hc - 26], outline=INK, width=1)
    for p in plan:
        if p[0] == "head":
            d.text((X, p[1]), p[2], font=fh, fill=INK)
            d.line([(X, p[1] + fs + 8), (X + W, p[1] + fs + 8)], fill=DIM, width=1)
        elif p[0] == "t":
            d.text((p[1], p[2]), p[3], font=p[4], fill=p[5])
        elif p[0] == "sw":
            d.rectangle([p[1], p[2] + 3, p[1] + p[4], p[2] + 3 + p[4]], fill=p[3], outline=INK)
        else:
            draw_symbol(d, p[1], p[2], p[3], p[4], INK, p[5])


# ----------------------------------------------------------------------------------------------- main
def main():
    t0 = time.time()
    ap = argparse.ArgumentParser(description="One-call design blueprint sheet")
    ap.add_argument("--blend", required=True)
    ap.add_argument("--object")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--size", default="2400x1600")
    ap.add_argument("--work", default=WORK_DEFAULT)
    ap.add_argument("--no-cache", action="store_true")
    a = ap.parse_args()
    with open(a.spec, encoding="utf-8") as f:
        spec = json.load(f)
    V, T, lab, names, cached = load_geo(a)
    an = analyse(spec, V, T, lab, names)
    chk = run_checks(spec, an)
    res = {"segments": len(names), "seg_cached": cached}
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        render(spec, V, T, lab, names, an, a.out, tuple(int(x) for x in a.size.lower().split("x")))
        res["out"] = a.out
    res["runtime_s"] = round(time.time() - t0, 1)
    res["check"] = chk if a.check else {"overall": chk["overall"]}
    res["ok"] = chk["overall"] != "fail"
    print(json.dumps(res, indent=1 if a.check else None))
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    if "_dump" in sys.argv:
        _ap = argparse.ArgumentParser()
        _ap.add_argument("cmd")
        _ap.add_argument("--npz")
        _ap.add_argument("--object")
        dump_mode(_ap.parse_args(sys.argv[sys.argv.index("--") + 1:]))
    else:
        main()
