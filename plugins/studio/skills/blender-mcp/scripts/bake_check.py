"""Grade a baked normal map from the player's eye: low + map against the high from 14 sides, faults named by part and cause.

Works for a map from any baker. No rendering: rays hit the low (map decoded in MikkTSpace) and the high, the angle between
the two normals is the error. Every pixel above 10 degrees is sorted into
  parallax   the map is a faithful projection, the shape is too deep for a map -> give the low that geometry
  blur       the detail is narrower than about two texels -> more texels on that part, or a wider detail
  fault      the map is wrong there -> bake again: inverted, ghost of a neighbour, missing detail, seam, shifted
Whole-map checks: green channel, sRGB save, inverted texels, padding, hard edges without a UV seam, steps across UV seams,
high details that never reached the map (however small a share of the picture they are).
ok is the gate; "faults" is the work list, worst first; look at the sheet (high | low + map | error) before you accept.
Usage: blender -b f.blend -P bake_check.py -- --low A_low B_low --high A_high B_high --normal T_Crate_Normal.png --out DIR
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as bx  # noqa: E402
import _pix as px  # noqa: E402
import bake_set as B  # noqa: E402
from _rays import Caster, frame  # noqa: E402

VIEWS = [(0, -1, 0), (0, 1, 0), (1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (-1, -1, .7), (1, -1, .7), (1, 1, .7), (-1, 1, .7),
         (-1, -1, -.7), (1, -1, -.7), (1, 1, -.7), (-1, 1, -.7)]
SHOW = (6, 7, 8, 10)          # views drawn on the sheet
NOT_BAKE = ("parallax", "blur")
BAD = 10.0                    # degrees; smaller differences are not visible on a rough surface
LIMIT = {"fault_pct": 0.5, "part_fault_pct": 2.0, "inverted_pct": 0.2, "seam_step_deg": 8.0, "green_share": 0.65}
DO = {
    "inverted": "rays started inside another part or met back faces: use bake_set.py (reach per part, front faces only) or bake each part alone",
    "ghost": "this area shows another part's surface: pair every low with its own high (bake_set.py --pairs) and shorten the reach",
    "missing": "the high has detail here but the map is flat: add that high object to the bake or raise the reach",
    "seam": "the map breaks at a UV border: more padding, a UV seam on every hard edge, one tangent basis (MikkTSpace) at both ends",
    "skewed": "details lean near a hard edge: turn on the ray direction fix (bake_set.py default) or add support edges to the low",
    "wrong_mesh": "most of this part disagrees with the map: the low's normals, UVs or triangles are not the ones it was baked for; bake again "
                  "on the mesh you ship",
    "shifted": "the detail sits in the wrong place or comes from another mesh: bake on the final triangulated low, turn on the ray direction fix"}


def angle(a, b):
    return np.degrees(np.arccos(np.clip(B.dot(a, b), -1, 1)))


def sample(tex, uv):
    h, w, _ = tex.shape
    x, y = uv[:, 0] * w - 0.5, (1 - uv[:, 1]) * h - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]

    def g(i, j):
        return tex[np.clip(j, 0, h - 1), np.clip(i, 0, w - 1)]
    return (g(x0, y0) * (1 - fx) + g(x0 + 1, y0) * fx) * (1 - fy) + (g(x0, y0 + 1) * (1 - fx) + g(x0 + 1, y0 + 1) * fx) * fy


def padding(tex, V, most):
    """How many pixels around the islands continue the island's own colour (judged where the border is not flat blue)."""
    tg, sr = B.grow(V, most)
    w = V.shape[1]
    ring = np.maximum(abs(tg // w - sr // w), abs(tg % w - sr % w))
    t = tex.reshape(-1, tex.shape[2])
    used = abs(t[sr, :2] - 0.5).max(1) > 0.15
    diff = abs(t[tg] - t[sr]).max(1)
    src = np.where(V.ravel(), np.arange(V.size), -1)
    src[tg] = sr
    for d in (-w - 1, -w, -w + 1, -1, 1, w - 1, w, w + 1):               # half way between two islands either colour is fine
        j = src[np.clip(tg + d, 0, V.size - 1)]
        diff = np.where(j >= 0, np.minimum(diff, abs(t[tg] - t[j]).max(1)), diff)
    out = 0
    for r in range(1, most + 1):
        m = used & (ring == r)
        if m.sum() >= 50:
            if np.mean(diff[m] > 0.25) > 0.25:
                return out
            out = r
    return out


def shade(n, view):
    """Two soft lights fixed to the camera: shows shape without a renderer."""
    f, r, u = view
    k1, k2 = B.unit(-f + 0.8 * u - 0.6 * r), B.unit(-0.3 * f - 0.2 * u + r)
    v = 0.12 + 0.75 * np.maximum(n @ k1, 0) + 0.25 * np.maximum(n @ k2, 0) + 0.5 * np.maximum(n @ k1, 0) ** 40
    return np.clip(v, 0, 1)[:, None] * np.array([1.0, 0.97, 0.92])


def run(low=None, high=None, normal=None, out=None, name=None, view_res=320, views=None, flip_green=False, hard_deg=40.0, **_):
    bx.object_mode()
    lows = bx.objects(low)
    highs = bx.objects(high)
    if not normal or not os.path.isfile(normal):
        raise ValueError(f"no such normal map: {normal}")
    tex = px.load(normal)[..., :3]
    if flip_green:
        tex = tex * np.array([1, -1, 1]) + np.array([0, 1, 0])
    res = tex.shape[0]
    dsl, dsh = [B.read(o, uvs=True) for o in lows], [B.read(o) for o in highs]
    L, H = B.merge(dsl, ("nor", "tan", "sgn", "uv")), B.merge(dsh)
    allc = np.concatenate([L["co"], H["co"]])
    ctr, diag = (allc.min(0) + allc.max(0)) / 2, float(np.linalg.norm(allc.max(0) - allc.min(0)))
    for M in (L, H):
        M["co"] = (M["co"] - ctr) / diag
        q = M["co"][M["tv"]]
        M["fn"] = B.unit(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]))
    L["vid"] = B.weld(L["co"], 1e-6)
    L["part"], names = B.low_parts(L, dsl)
    H["shell"] = B.shells(H["tv"], B.weld(H["co"], 1e-6))
    cage, softn, _he, uvbad = B.low_topology(L, hard_deg)
    uvt = L["uv"][L["tl"]]
    si, st, sb, _o = B.raster(uvt, res)
    q, k = L["co"][L["tv"]], uvt
    texel = float(np.sqrt(np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1).sum()
                          / max(abs((k[:, 1, 0] - k[:, 0, 0]) * (k[:, 2, 1] - k[:, 0, 1]) - (k[:, 2, 0] - k[:, 0, 0]) * (k[:, 1, 1] - k[:, 0, 1])).sum(), 1e-12))) / res
    V = np.zeros(res * res, bool)
    V[si] = True
    T = tex.reshape(-1, 3)[V] * 2 - 1
    N3, T3, S3, C3 = L["nor"][L["tl"]], L["tan"][L["tl"]], L["sgn"][L["tl"][:, 0]], L["co"][L["tv"]]
    HN, HC = H["nor"][H["tl"]], H["co"][H["tv"]]
    length = np.linalg.norm(T, axis=1)
    flat = np.median(T[:, :2], 0)
    texel_faults = []

    def tf(fault, share, do, **k):
        texel_faults.append({"fault": fault, "share_pct": bx.r(float(share), 3), "do": do, **k})
    if min(flat) > 0.3 and max(flat) < 0.62:
        tf("srgb_saved", 100.0, "a flat surface reads 0.73 instead of 0.50: the file went through sRGB; save as Non-Color data")
    inverted = 100 * float(np.mean(T[:, 2] < -0.02))
    if inverted > LIMIT["inverted_pct"]:
        tf("inverted_texels", inverted, DO["inverted"])
    off = 100 * float(np.mean(abs(length - 1) > 0.1))
    if off > 2 and not any(f["fault"] == "srgb_saved" for f in texel_faults):
        tf("not_unit_length", off, "normals were blurred, resized or painted without renormalising")
    need = max(res // 256, 2)
    pad = padding(tex, V.reshape(res, res), 4 * need)
    if pad < need and not V.all():
        tf("padding", 0, f"only {pad} px around the islands (need {need}, better {2 * need}): smaller mips will show seams", padding_px=pad)
    if uvbad["hard_edges_without_uv_split"]:
        w = uvbad["where"][0] * diag + ctr
        tf("hard_edge_without_uv_seam", 0, "cut the UVs on these edges or make them smooth, then bake again",
           edges=uvbad["hard_edges_without_uv_split"], where=[bx.r(float(v), 3) for v in w])

    def world(t, b, uv, g=1.0):
        n, tn = B.unit(B.mix(N3, t, b)), B.mix(T3, t, b)
        c = sample(tex, uv) * 2 - 1
        return B.unit(c[:, :1] * tn + g * c[:, 1:2] * (S3[t][:, None] * B.cross(n, tn)) + c[:, 2:3] * n), n, c

    R, tiles = int(view_res), []
    P_, E_, G_, K_, NM, NL, TB, ZT, NT = [], [], [], [], [], [], [], [], []
    with Caster(L["co"], L["tv"]) as lc, Caster(H["co"], H["tv"]) as hc:
        for vi, d in enumerate(views or VIEWS):
            f = -np.array(d, float) / np.linalg.norm(d)
            up = np.array((0, 0, 1.0)) if abs(f[2]) < 0.95 else np.array((0, 1.0, 0))
            r = np.cross(f, up)
            r /= np.linalg.norm(r)
            u = np.cross(r, f)
            s = (np.arange(R) + 0.5) / R - 0.5
            X, Y = np.meshgrid(s, -s)
            O = -f + X.ravel()[:, None] * r + Y.ravel()[:, None] * u
            zl, tl = lc.cast(O, f, 3.0)
            zh, th = hc.cast(O, f, 3.0)
            hitl, hith = tl >= 0, th >= 0
            ok = np.where(hitl & hith)[0]
            ok = ok[abs(zl[ok] - zh[ok]) < 0.03]
            t = tl[ok]
            P = O[ok] + f * zl[ok][:, None]
            b = B.flat_bary(P, C3[t])
            uv = B.mix(L["uv"][L["tl"]], t, b)
            nm, nl, c = world(t, b, uv)
            Q = O[ok] + f * zh[ok][:, None]
            nh = B.unit(B.mix(HN, th[ok], B.flat_bary(Q, HC[th[ok]])))
            e = angle(nm, nh)
            P_.append(P); E_.append(e); K_.append(t); NM.append(nm); NL.append(nl); TB.append(b); ZT.append(c[:, 2]); NT.append(nh)
            G_.append(angle(world(t, b, uv, -1.0)[0], nh))
            if out and vi in SHOW:
                bg = np.full((R * R, 3), 0.10)
                a1, a2, a3 = bg.copy(), bg.copy(), bg.copy()
                hh = np.where(hith)[0]
                a1[hh] = shade(B.unit(B.mix(HN, th[hh], B.flat_bary(O[hh] + f * zh[hh][:, None], HC[th[hh]]))), (f, r, u))
                ll = np.where(hitl)[0]
                pl = O[ll] + f * zl[ll][:, None]
                bl = B.flat_bary(pl, C3[tl[ll]])
                a2[ll] = shade(world(tl[ll], bl, B.mix(L["uv"][L["tl"]], tl[ll], bl))[0], (f, r, u))
                a3[ll] = 0.28
                a3[ok] = px.heat(np.clip(e / 45, 0, 1))
                tiles.append([np.array(a).reshape(R, R, 3) for a in (a1, a2, a3)])
        P, e, g, t, nm, nl, b, zt, nt = (np.concatenate(a) for a in (P_, E_, G_, K_, NM, NL, TB, ZT, NT))
        part = L["part"][t]
        tilt = abs(e - g) > 5                                            # only slopes along V can tell; flat texels would drown them
        green = float((g[tilt] < e[tilt]).mean()) if tilt.sum() > 40 else 0.0
        if green > LIMIT["green_share"]:
            tf("green_flipped", 100.0, f"with G inverted the slopes fit better at {100 * green:.0f} % of the places that can tell "
               f"({e[tilt].mean():.1f} -> {g[tilt].mean():.1f} deg): this is a DirectX (Y-) map; "
               "Unity and Blender want OpenGL (Y+)")

        # which of the wrong pixels could a better bake fix?
        bad = np.where(e > BAD)[0]
        cause, own, h_own = np.full(len(bad), "parallax", object), {}, H["shell"]
        if len(bad):
            pb, tb, nb, bb = P[bad], t[bad], nm[bad], b[bad]
            lean, straight = B.unit(B.mix(cage, tb, bb)), B.unit(B.mix(softn, tb, bb))
            reach = 0.04

            def look(p_, D):
                """Normal of the outermost high surface met from outside along -D; zeros = nothing there."""
                d, f = hc.front(p_ + D * reach, -D, 2 * reach, facing=-1)
                n, h = np.zeros((len(p_), 3)), f >= 0
                n[h] = B.unit(B.mix(HN, f[h], B.flat_bary(p_[h] + D[h] * (reach - d[h])[:, None], HC[f[h]])))
                return n, f

            def match(D):
                """Angle between the map and the projection along D: exact, and allowing for the texel's footprint."""
                n0, f = look(pb, D)
                U, W = frame(D)
                exact = np.where(f >= 0, angle(n0, nb), 180.0)
                mean, soft = n0.copy(), exact.copy()
                todo = np.where(exact > BAD)[0]
                for a in range(8):
                    r_ = texel * (0.6 if a % 2 else 1.1)
                    n_, _f = look(pb[todo] + (U[todo] * np.cos(a * np.pi / 4) + W[todo] * np.sin(a * np.pi / 4)) * r_, D[todo])
                    mean[todo] += n_
                    soft[todo] = np.minimum(soft[todo], angle(n_, nb[todo]))
                return exact, np.minimum(soft, angle(B.unit(mean), nb)), n0, f
            e2, s2, n2, f2 = match(straight)
            e3 = angle(look(pb, L["fn"][tb])[0], nb)
            leans = angle(lean, straight) > 8
            e1, s1 = np.full(len(bad), 180.0), np.full(len(bad), 180.0)
            for q in (1.0, 0.66, 0.33):
                x1 = match(B.unit(lean * q + straight * (1 - q)))
                e1, s1 = np.minimum(e1, x1[0]), np.minimum(s1, x1[1])
            _d, fn_ = hc.nearest(pb)
            gone = f2 < 0                                                # no surface along the ray: a hole, compare with the closest point
            e2[gone] = np.minimum(e2[gone], angle(B.unit(B.mix(HN, fn_[gone], B.flat_bary(pb[gone], HC[fn_[gone]]))), nb[gone]))
            ok2 = np.minimum(e2, e3) < BAD
            cause[~ok2 & (s2 < BAD)] = "blur"
            only_lean = ~ok2 & (s2 >= BAD) & (np.minimum(e1, s1) < BAD)
            c = np.where(only_lean & leans)[0]
            if len(c):                                                   # would straight rays have been better there, seen from all sides?
                uv = B.mix(L["uv"][L["tl"]], t, b)
                cell = np.clip((uv[:, 0] * res / 4).astype(int), 0, res) * (res + 1) + np.clip((uv[:, 1] * res / 4).astype(int), 0, res)
                hot = np.unique(cell[bad[c]])
                m = np.where(np.isin(cell, hot))[0]
                alt, fa = look(P[m], B.unit(B.mix(softn, t[m], b[m])))
                m, alt = m[fa >= 0], angle(alt[fa >= 0], nt[m[fa >= 0]])
                k = np.searchsorted(hot, cell[m])
                gain = (np.bincount(k, e[m], len(hot)) - np.bincount(k, alt, len(hot))) / np.maximum(np.bincount(k, minlength=len(hot)), 1)
                cause[c[gain[np.searchsorted(hot, cell[bad[c]])] > 5]] = "skewed"
            wrong = ~ok2 & (s2 >= BAD) & ~only_lean
            cause[wrong] = "shifted"
            flat_there = (angle(nb, nl[bad]) < 3) & np.where(f2 >= 0, angle(n2, nl[bad]) > 12, False)
            cause[flat_there & ~ok2] = "missing"
            rest = np.where(wrong & (cause == "shifted"))[0]
            sh_own = h_own[fn_[rest]]
            for sgn in (1, -1):                                          # does the map show a surface of some other part further away?
                pos = pb[rest] + straight[rest] * 1e-4 * sgn
                for _k in range(4 if len(rest) else 0):
                    dd, ff = hc.cast(pos, straight[rest] * sgn, 0.3)
                    h = ff >= 0
                    x = pos + straight[rest] * sgn * np.where(h, dd, 0)[:, None]
                    nn = np.zeros((len(rest), 3))
                    nn[h] = B.unit(B.mix(HN, ff[h], B.flat_bary(x[h], HC[ff[h]])))
                    like = np.minimum(angle(nn, nb[rest]), angle(-nn, nb[rest])) < 6
                    for i in np.where(h & like & (h_own[np.maximum(ff, 0)] != sh_own))[0]:
                        own.setdefault(int(rest[i]), dsh[int(H["obj"][ff[i]])]["name"])
                    pos = np.where(h[:, None], x + straight[rest] * sgn * 1e-4, pos)
                    if not h.any():
                        break
            cause[np.array(sorted(own), int)] = "ghost"
            cause[(zt[bad] < 0) & ~ok2] = "inverted"

        never = forgotten(L, H, hc, softn, HN, HC, st, sb, res, world)

        # steps across UV seams, beyond what the high itself does there
        seams, step_p95, worst = seam_steps(L, lambda tt, bb: world(tt, bb, B.mix(L["uv"][L["tl"]], tt, bb))[0], hc, HN, HC, cage, res)
    if step_p95 is not None and step_p95 > LIMIT["seam_step_deg"]:
        tf("seam_step", 0, DO["seam"], step_p95_deg=bx.r(step_p95, 1), where=[bx.r(float(v), 3) for v in worst * diag + ctr])

    n = len(e)
    faults = []
    for p in range(len(names)):                                          # nearly everything wrong = another mesh, not a bad ray
        m = (part[bad] == p) & np.isin(cause, ("shifted", "missing", "ghost"))
        if m.sum() > max(0.25 * (part == p).sum(), 50):
            cause[m] = "wrong_mesh"
    for c in ("inverted", "ghost", "missing", "skewed", "shifted", "wrong_mesh"):
        for p in range(len(names)):
            m = np.where((cause == c) & (part[bad] == p))[0]
            share = 100 * len(m) / max(int((part == p).sum()), 1)
            if len(m) < 12 or share < 0.05:
                continue
            i = bad[m]
            k = i[np.argmin(np.linalg.norm(P[i] - np.median(P[i], 0), axis=1))]
            uv = B.mix(L["uv"][L["tl"]], t[[k]], b[[k]])[0]
            q = {"fault": c, "part": names[p], "share_of_part_pct": bx.r(share, 2), "mean_deg": bx.r(float(e[i].mean()), 1),
                 "where": [bx.r(float(v), 3) for v in P[k] * diag + ctr], "texel": [int(uv[0] * res), int((1 - uv[1]) * res)], "do": DO[c]}
            if c == "ghost":
                src = [own[int(j)] for j in m if int(j) in own]
                q["shows"] = max(set(src), key=src.count) if src else None
            faults.append(q)
    faults.sort(key=lambda q: -q["share_of_part_pct"])
    for o, on, k, w in never:
        tf("forgotten_detail", 0, "this high detail never reached the map: add the object to the bake, pair it with its low, or raise the reach",
           high=dsh[o]["name"], on=names[on], pieces=k, where=[bx.r(float(v), 3) for v in w * diag + ctr])
    parts = []
    for p, nme in enumerate(names):
        m = part == p
        if not m.any():
            continue
        cb = cause[part[bad] == p]
        parts.append({"part": nme, "mean_deg": bx.r(float(e[m].mean()), 2), "p95_deg": bx.r(float(np.percentile(e[m], 95)), 1),
                      "fault_pct": bx.r(float(100 * (~np.isin(cb, NOT_BAKE)).sum() / m.sum()), 2),
                      "parallax_pct": bx.r(float(100 * (cb == "parallax").sum() / m.sum()), 2),
                      "blur_pct": bx.r(float(100 * (cb == "blur").sum() / m.sum()), 2), "pixels": int(m.sum())})
    fault_pct = 100 * float((~np.isin(cause, NOT_BAKE)).sum()) / n
    ok = fault_pct <= LIMIT["fault_pct"] and not texel_faults and all(q["fault_pct"] <= LIMIT["part_fault_pct"] or q["pixels"] < 400 for q in parts)
    advice = [f"{q['part']}: {q['parallax_pct']} % of its pixels stay wrong although the map is right: the shape is deeper than a map can show; "
              "add that geometry to the low" for q in parts if q["parallax_pct"] > 6]
    advice += [f"{q['part']}: detail on {q['blur_pct']} % of its pixels is narrower than about two texels ({texel * diag * 1000:.2f} mm each): "
               "more texel density there, or make the detail wider" for q in parts if q["blur_pct"] > 3]
    sheet = None
    if out:
        name = name or lows[0].name
        sheet = px.save(os.path.join(out, f"{name}_bake_check.png"), px.sheet([x for row in tiles for x in row], 3, ["high", "low + map", "error, red = 45 deg"] * len(tiles)))
    return {"ok": bool(ok), "mean_deg": bx.r(float(e.mean()), 2), "part_balanced_deg": bx.r(float(np.mean([q["mean_deg"] for q in parts])), 2),
            "p50_deg": bx.r(float(np.median(e)), 2), "p95_deg": bx.r(float(np.percentile(e, 95)), 2),
            "fault_pct": bx.r(fault_pct, 3), "parallax_pct": bx.r(100 * float((cause == "parallax").sum()) / n, 2),
            "blur_pct": bx.r(100 * float((cause == "blur").sum()) / n, 2), "inverted_texels_pct": bx.r(inverted, 3),
            "padding_px": pad, "seams": seams, "seam_step_p95_deg": bx.r(step_p95, 1) if step_p95 is not None else None, "map_px": res,
            "limits": LIMIT, "texel_faults": texel_faults, "faults": faults[:12], "parts": parts, "advice": advice, "sheet": sheet}


def forgotten(L, H, hc, softn, HN, HC, st, sb, res, world, reach=0.04, most=400_000):
    """High objects with loose pieces that no low part shows in its map: [(object, low part under it, pieces, place)].

    Judged from the texels: a ray along the smooth normal finds the piece above a texel, the map must not be flat there.
    """
    k = slice(None, None, max(len(st) // most, 1))
    t, b = st[k], sb[k]
    p, D = B.mix(L["co"][L["tv"]], t, b), B.unit(B.mix(softn, t, b))
    d, f = hc.front(p + D * reach, -D, 2 * reach, facing=-1)
    h = f >= 0
    t, b, p, D, d, f = (a[h] for a in (t, b, p, D, d, f))
    x = p + D * (reach - d)[:, None]
    nh = B.unit(B.mix(HN, f, B.flat_bary(x, HC[f])))
    nm, nl, _c = world(t, b, B.mix(L["uv"][L["tl"]], t, b))
    shows = angle(nh, nl) > BAD                                          # the piece has something to tell here
    flat = shows & (angle(nm, nl) < 0.35 * angle(nh, nl))
    key = H["shell"][f] * (int(L["part"].max()) + 1) + L["part"][t]
    u, inv = np.unique(key[shows], return_inverse=True)
    tot, bad = np.bincount(inv, minlength=len(u)), np.bincount(inv, flat[shows], len(u))
    sh, pt = u // (int(L["part"].max()) + 1), u % (int(L["part"].max()) + 1)
    out = {}
    for s in np.unique(sh):
        m = np.where((sh == s) & (tot >= 10))[0]
        if len(m) and (bad[m] / tot[m]).min() > 0.6:                     # flat on every low part that looks at it
            j = m[np.argmax(tot[m])]
            i = np.where(shows & (key == u[j]))[0]
            out.setdefault((int(H["obj"][f[i[0]]]), int(pt[j])), []).append(x[i].mean(0))
    return [(o, on, len(w), w[0]) for (o, on), w in out.items()]


def seam_steps(L, world, hc, HN, HC, cage, res):
    """Angle between the decoded normals on both sides of each UV seam, minus the turn the high makes between the same two points."""
    vid = L["vid"][L["tv"]]
    T = len(vid)
    e = np.stack([vid, np.roll(vid, -1, 1)], -1).reshape(-1, 2)
    key = np.sort(e, 1)
    code = key[:, 0] * (int(L["vid"].max()) + 1) + key[:, 1]
    _, inv, cnt = np.unique(code, return_inverse=True, return_counts=True)
    order = np.argsort(inv, kind="stable")
    first = np.concatenate([[0], np.cumsum(cnt)[:-1]])
    two = np.where(cnt == 2)[0]
    a, b = order[first[two]], order[first[two] + 1]
    uv = L["uv"][L["tl"]]
    n = np.arange(3 * T)

    def ends(c):
        t, k = c // 3, c % 3
        return uv[t, k], uv[t, (k + 1) % 3]
    a0, a1 = ends(n[a])
    b0, b1 = ends(n[b])
    flip = e[a, 0] != e[b, 0]
    b0, b1 = np.where(flip[:, None], b1, b0), np.where(flip[:, None], b0, b1)
    cut = (abs(a0 - b0).max(1) > 1e-5) | (abs(a1 - b1).max(1) > 1e-5)
    a, b, flip = a[cut], b[cut], flip[cut]
    if not len(a):
        return 0, None, None
    C3 = L["co"][L["tv"]]
    nrm, pts = [], []
    s = np.array([0.2, 0.5, 0.8])
    for c, fl in ((a, np.zeros(len(a), bool)), (b, flip)):
        t, k = c // 3, c % 3
        q = np.where(fl[:, None], 1 - s, s)                                # the same point seen from both triangles
        area = abs(np.cross(np.append(uv[t, 1] - uv[t, 0], np.zeros((len(t), 1)), 1), np.append(uv[t, 2] - uv[t, 0], np.zeros((len(t), 1)), 1))[:, 2])
        el = np.linalg.norm(uv[t, (k + 1) % 3] - uv[t, k], axis=1)
        inside = np.clip(1.0 / res / np.maximum(area / np.maximum(el, 1e-9), 1e-9), 0, 0.33)   # one texel into the face
        bb = np.zeros((len(t), len(s), 3))
        i = np.arange(len(t))
        bb[i, :, k] = (1 - q) * (1 - inside)[:, None]
        bb[i, :, (k + 1) % 3] = q * (1 - inside)[:, None]
        bb[i, :, (k + 2) % 3] = inside[:, None]
        bb, tt = bb.reshape(-1, 3), np.repeat(t, len(s))
        nrm.append(world(tt, bb))
        p = B.mix(C3, tt, bb)
        pts.append(p)
        D = B.unit(B.mix(cage, tt, bb))
        d, f = hc.front(p + D * 0.03, -D, 0.06, facing=-1)
        x = p + D * (0.03 - np.where(f >= 0, d, 0))[:, None]
        hn = B.unit(B.mix(HN, np.maximum(f, 0), B.flat_bary(x, HC[np.maximum(f, 0)])))
        nrm.append(np.where((f >= 0)[:, None], hn, np.nan))
    step = angle(nrm[0], nrm[2])
    real = angle(nrm[1], nrm[3])
    x = np.nan_to_num(step - real, nan=0.0)
    ln = np.repeat(np.linalg.norm(C3[a // 3, a % 3] - C3[a // 3, (a % 3 + 1) % 3], axis=1), len(s))
    o = np.argsort(x)
    c = np.cumsum(ln[o]) / ln.sum()
    return int(len(a)), float(max(x[o][min(np.searchsorted(c, 0.95), len(o) - 1)], 0)), pts[0][o[-1]]


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--low", nargs="+", required=True)
    p.add_argument("--high", nargs="+", required=True)
    p.add_argument("--normal", required=True, help="tangent-space normal map (OpenGL, Y+)")
    p.add_argument("--out", default=None, help="folder for the comparison sheet")
    p.add_argument("--name", default=None)
    p.add_argument("--view-res", dest="view_res", type=int, default=320)
    p.add_argument("--flip-green", dest="flip_green", action="store_true", help="the map is DirectX (Y-)")
    bx.cli(run, p)
