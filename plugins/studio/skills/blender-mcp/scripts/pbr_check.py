"""Check a PBR texture set against measured material values: colour range, metal logic, roughness life, channels, baked light, seams.

Finds what makes a good model look like plastic or break in the engine: grey "half metal", flat or copied roughness, colours no real
material has, rust marked as metal, swapped channels, a normal map saved as sRGB or DirectX, light and shadow painted into the colour.
FAIL stops the asset, WARN is a question to answer by eye. Every finding says which map, where, and what to change.
With --bake (the json of bake_set.py) each part is judged on its own and the baked-light and normal checks use the real surface.
Usage: python pbr_check.py --set textures/T_Crate [--bake maps/T_Crate_bake.json]
       python pbr_check.py --basecolor a.jpg --arm b.jpg --normal c.png --tileable [--size-mm 2000] [--allow dark bright flat_rough]
Suffixes read by --set: BaseColor/Albedo/Diffuse, Normal, MaskMap (R metal, G AO, A smoothness), ARM/ORM (R AO, G rough, B metal),
Roughness, Smoothness, Metallic, AO. Host Python or Blender.
"""
import argparse
import glob
import json
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _pix as px  # noqa: E402

NAMES = {"basecolor": r"base_?colou?r|albedo|diff(use)?|col(ou?r)?", "normal": r"nor(mal)?(_?(gl|dx|opengl|directx))?|nrm", "maskmap": r"mask_?map|mask",
         "arm": r"arm|orm|occlusionroughnessmetallic", "rough": r"rough(ness)?|r", "smooth": r"smooth(ness)?|gloss", "metal": r"metal(l?ic|ness)?|m",
         "ao": r"ao|ambientocclusion|occlusion"}
# value, what it means, where it comes from (166 CC0 textures measured + URP material validator ranges)
LIMIT = {"dielectric_p99": 0.871, "dielectric_p1": 0.013, "dielectric_median": (0.010, 0.80), "dark_warn": 0.020, "clipped_pct": 1.0, "metal_channel": 0.30, "metal_lum": 0.40, "metal_grey_pct": 3.0,
         "rough_std_fail": 0.004, "rough_std_warn": 0.03, "rough_floor": 0.088, "rough_copy": 0.95, "tone_std": 0.035, "seam": 1.5, "seam_warn": 1.25, "drift_stop": 0.30,
         "unit": 0.06, "light_stop": 0.9, "ao_slope": 0.75}


def find_set(prefix):
    out = {}
    for f in sorted(glob.glob(glob.escape(prefix) + "*")):
        s, e = os.path.splitext(os.path.basename(f)[len(os.path.basename(prefix)):])
        if e.lower() not in (".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".exr"):
            continue
        s = re.sub(r"[_\-]?(1|2|4|8)k$", "", s.strip("_-. ").lower())
        for k, p in NAMES.items():
            if re.fullmatch(p, s):
                out.setdefault(k, f)
    return out


def load_maps(files):
    """-> dict of float maps: color (sRGB), lin, rough, metal, ao, normal (-1..1) and the notes about how they were read."""
    m, raw = {}, {k: px.load(f) if isinstance(f, str) else f for k, f in files.items() if f is not None}
    if "basecolor" in raw:
        m["color"] = raw["basecolor"][..., :3]
        m["lin"] = px.lin(m["color"])
    if "maskmap" in raw:
        a = raw["maskmap"]
        m["metal"], m["ao"] = a[..., 0], a[..., 1]
        m["rough"] = 1 - a[..., 3] if a.shape[2] > 3 else None
    if "arm" in raw:
        a = raw["arm"]
        m["ao"], m["rough"], m["metal"] = a[..., 0], a[..., 1], a[..., 2]
    for k in ("rough", "metal", "ao"):
        if k in raw:
            m[k] = raw[k][..., 0]
    if "smooth" in raw:
        m["rough"] = 1 - raw["smooth"][..., 0]
    if "normal" in raw:
        m["normal"] = raw["normal"][..., :3] * 2 - 1
    return {k: v for k, v in m.items() if v is not None}, raw


def seam(a):
    """Step across the border of a tile against the strongest steps inside it, JPEG block borders against block borders; 1 = as good as inside."""
    a, out = a if a.ndim == 3 else a[..., None], []
    for ax in (0, 1):
        d = np.abs(np.diff(a, axis=ax)).mean(-1)
        d = d if ax == 0 else d.T
        w = float(np.abs(np.take(a, 0, ax) - np.take(a, -1, ax)).mean())
        k = np.arange(7, len(d) - 1, 8)
        near = np.maximum(d[k - 1], d[k + 1]).mean(1)                    # a jump where the picture is calm on both sides
        out.append(max(w / max(float(d[k].mean(1).max()), 1e-5), w / max(float(np.maximum(d[0], d[-1]).mean()), 1e-5) / max(float((d[k].mean(1) / np.maximum(near, 1e-6)).max()), 1e-5)))
    return max(out)


def joint_on_border(a):
    """A tile or brick whose joint lies exactly on the border: both border strips differ from the inside in the same way."""
    g = a.mean(-1) if a.ndim == 3 else a
    for ax in (0, 1):
        r = g.mean(1 - ax)
        k = max(len(r) // 100, 2)
        mid, dev = np.median(r), 1.4826 * np.median(np.abs(r - np.median(r))) + 1e-4
        x, y = (r[:k].mean() - mid) / dev, (r[-k:].mean() - mid) / dev
        if x * y > 0 and min(abs(x), abs(y)) > 4:
            return True
    return False


def run(files, bake=None, tileable=False, size_mm=None, allow=(), sheet=None):
    m, raw = load_maps(files)
    if not m:
        raise ValueError("no maps found: check the prefix and the suffixes")
    found, allow = [], set(allow)

    def add(level, fault, map_, value, limit, do, **k):
        if fault not in allow:
            found.append({"level": level, "fault": fault, "map": map_, "value": value, "limit": limit, "do": do, **k})
    shapes = {k: v.shape[:2] for k, v in raw.items()}
    for k, (h, w) in shapes.items():
        if (h & (h - 1)) or (w & (w - 1)):
            add("FAIL", "size", k, f"{w}x{h}", "power of two", "resize: engines cannot build mips or compress other sizes well")
    res = max(max(s) for s in shapes.values())
    m = {k: v if max(v.shape[:2]) == res else px.resize(v, res, res) for k, v in m.items()}

    # ---------- where to look: whole tile, or covered texels part by part ----------
    parts, S = [("all", np.arange(res * res))], None
    if bake:
        from _surf import Surf
        S = Surf(bake)
        if S.res != res:
            raise ValueError(f"the bake is {S.res} px, the maps {res} px")
        key = S.mat * 1000 + S.part
        names = S.meta["materials"]
        parts = [(names[k // 1000].strip("|") if k >= 0 else S.meta["parts"][k % 1000], S.i[key == k]) for k in np.unique(key) if (key == k).sum() > 200]
    flat = {k: v.reshape(res * res, -1) for k, v in m.items()}
    metal = flat["metal"][:, 0] if "metal" in flat else np.zeros(res * res)
    stats = []
    every = np.concatenate([i for _n, i in parts])

    # ---------- channels ----------
    if "maskmap" in raw:
        a = raw["maskmap"]
        if a.shape[2] < 4:
            add("FAIL", "no_smoothness", "maskmap", "3 channels", "alpha = smoothness", "save RGBA: R metallic, G AO, B detail or wear, A smoothness = 1 - roughness")

        elif a[..., 3].std() < 0.002 and a[..., 3].mean() > 0.98:
            r, b = a[..., 0], a[..., 2]
            if r.mean() > 0.5 and float(np.mean((b < 0.06) | (b > 0.94))) > 0.9:
                add("FAIL", "orm_in_maskmap", "maskmap", f"alpha is 1 everywhere, R is {r.mean():.2f} on average", "R metallic, G AO, B free, A smoothness",
                    "this is ARM/ORM packing (R AO, G roughness, B metal); Unity reads R as metal and alpha as smoothness: repack")
            else:
                add("FAIL", "no_smoothness", "maskmap", "alpha is 1 everywhere", "alpha = smoothness", "a mirror all over: write 1 - roughness into the alpha")
    if "metal" in flat:
        grey = 100 * float(np.mean((metal[every] > 0.1) & (metal[every] < 0.9)))
        if grey > LIMIT["metal_grey_pct"]:
            add("FAIL", "half_metal", "metallic", round(grey, 1), f"under {LIMIT['metal_grey_pct']} % between 0.1 and 0.9",
                "metal is yes or no: paint, rust, dirt and oxide are 0, bare metal is 1; put the transition into colour and roughness")

    # ---------- colour, roughness per part ----------
    for name, i in parts:
        st = {"part": name, "texels": int(len(i))}
        mt = metal[i] > 0.5
        st["metal_pct"] = round(100 * float(mt.mean()), 1)
        if "lin" in flat:
            c = flat["lin"][i]
            L = px.luma(c)
            if (~mt).sum() > 200:
                d = L[~mt]
                p1, p50, p99 = (float(v) for v in np.percentile(d, (1, 50, 99)))
                st["dielectric_lum_p1_p50_p99"] = [round(v, 3) for v in (p1, p50, p99)]
                if p99 > LIMIT["dielectric_p99"]:
                    add("FAIL", "too_bright", "basecolor", round(p99, 3), f"p99 up to {LIMIT['dielectric_p99']} (sRGB 240)", "nothing but fresh snow reflects that much: lower it, light belongs in the lights", part=name)
                lo, hi = LIMIT["dielectric_median"]
                clip = 100 * float(np.mean(c[~mt].max(1) > 0.985))
                if clip > LIMIT["clipped_pct"] and p99 <= LIMIT["dielectric_p99"]:
                    add("FAIL", "too_bright", "basecolor", f"{clip:.1f} % clipped", f"a channel at its maximum on up to {LIMIT['clipped_pct']} %", "the colour is overexposed: lower it, or take the photo again darker", part=name)
                if p50 < LIMIT["dark_warn"]:
                    add("FAIL" if p50 < lo else "WARN", "too_dark", "basecolor", round(p50, 4), f"median from {LIMIT['dark_warn']} (coal .02, black rubber .023), never under {lo}",
                        "raise it to the measured value of the material (surface_author.py --list); black hides all form", part=name)
                elif p1 < LIMIT["dielectric_p1"]:
                    add("WARN", "black_spots", "basecolor", round(p1, 4), f"p1 from {LIMIT['dielectric_p1']}", "darkest texels are blacker than soot: shadow painted into the colour?", part=name)
                if p50 > hi:
                    add("FAIL", "too_bright", "basecolor", round(p50, 3), f"median up to {hi}", "whiter than white paint: lower it", part=name)
            if mt.sum() > 200:
                k = c[mt]
                low = float(np.percentile(k.min(1), 10))
                lum = float(np.median(L[mt]))
                st["metal_lum"] = round(lum, 3)
                hue_red = np.mean((k[:, 0] > 1.7 * k[:, 2]) & (L[mt] < 0.22))
                if hue_red > 0.05:
                    add("FAIL", "rust_as_metal", "metallic", f"{100 * hue_red:.0f} % of the metal", "rust and patina are metallic 0", "set metallic 0 under rust, dirt and oxide", part=name)
                elif lum < LIMIT["metal_lum"] and low < LIMIT["metal_channel"]:
                    add("FAIL", "dark_metal", "basecolor", round(lum, 3), f"median from {LIMIT['metal_lum']}", "metal colour is its reflectance: iron .53, steel .56, aluminium .91; for a dark look raise roughness or "
                        "use metallic 0 (paint, blueing, oxide)", part=name)
            t = float(np.log2(np.maximum(L, 1e-3)).std())
            st["tone_std_stops"] = round(t, 3)
            if t < LIMIT["tone_std"] and len(i) > 4000:
                add("WARN", "flat_colour", "basecolor", round(t, 3), f"from {LIMIT['tone_std']} stops", "real surfaces vary by .05-.2 stops even when clean: add band noise or a scan at true size", part=name)
        if "rough" in flat:
            r = flat["rough"][i, 0]
            s = float(r.std())
            st["rough_mean_std"] = [round(float(r.mean()), 3), round(s, 3)]
            if s < LIMIT["rough_std_fail"] and len(i) > 4000:
                add("FAIL", "flat_rough", "roughness", round(s, 4), "std from .03, good .04-.10", "one constant roughness is the main sign of CG: vary it with wear, grease, dust", part=name)
            elif s < LIMIT["rough_std_warn"] and len(i) > 4000:
                add("WARN", "quiet_rough", "roughness", round(s, 3), f"std from {LIMIT['rough_std_warn']}", "little life in the highlight: more variation unless the surface is new", part=name)
            if float(np.mean(r < LIMIT["rough_floor"])) > 0.02:
                add("WARN", "below_floor", "roughness", round(float(np.percentile(r, 1)), 3), f"from {LIMIT['rough_floor']}", "URP clamps lights there: highlights stop getting sharper", part=name)
            if "lin" in flat and (~mt).sum() > 4000:
                a, b = np.log2(np.maximum(L[~mt], 1e-3)), r[~mt]
                if a.std() > 1e-3 and b.std() > 1e-3:
                    k = float(np.corrcoef(a, b)[0, 1])
                    st["rough_tone_corr"] = round(k, 3)
                    if abs(k) > LIMIT["rough_copy"]:
                        add("WARN", "rough_is_a_copy", "roughness", round(k, 3), f"|corr| up to {LIMIT['rough_copy']}", "roughness repeats the colour: they have different causes (stains darken without changing gloss, "
                            "wear changes gloss without colour)", part=name)
        stats.append(st)

    # ---------- normal map ----------
    if "normal" in flat:
        v = flat["normal"][every]
        med = (np.median(v[:, :2], 0) + 1) / 2
        ln = np.sqrt((v ** 2).sum(1))
        if med.min() > 0.62:
            add("FAIL", "srgb_normal", "normal", [round(float(x), 2) for x in med], "flat = 0.50 0.50", "the map went through sRGB: save it as Non-Color data")
        else:
            off = 100 * float(np.mean(abs(ln - 1) > LIMIT["unit"]))
            if off > 5:
                add("FAIL", "normal_length", "normal", f"{off:.1f} % off", f"|length - 1| under {LIMIT['unit']}", "normalise after painting, blending or resizing (8-bit height mixed in?)")
        if float(np.mean(v[:, 2] < 0.02)) > 0.004:
            add("FAIL", "normal_inverted", "normal", f"{100 * float(np.mean(v[:, 2] < 0.02)):.2f} %", "z above 0", "bake again: rays met back faces")
        if S is not None:
            flipped(S, m["normal"], add)

    # ---------- light painted into the colour ----------
    if S is not None and "lin" in flat:
        baked_light(S, flat["lin"][S.i], metal[S.i] > 0.5, add)
    if tileable:
        joint = any(joint_on_border(m[k]) for k in ("color", "ao", "rough") if k in m)
        for k in ("color", "rough", "normal"):
            if k in m:
                q = seam(m[k])
                if q > LIMIT["seam_warn"]:
                    add("FAIL" if q > LIMIT["seam"] and not joint else "WARN", "seam", k, round(q, 2), f"up to {LIMIT['seam_warn']}", "the tile does not close: look at it shifted by half; heal the border or generate a periodic one")
        if "lin" in m:
            L = np.log2(np.maximum(px.luma(m["lin"]), 1e-3))
            sg = res * 0.12 if not size_mm else res * min(300 / size_mm / 2, 0.2)
            d = float(px.gauss(L, sg, wrap=True).std())
            if d > LIMIT["drift_stop"]:
                add("WARN", "uneven_light", "basecolor", round(d, 2), f"up to {LIMIT['drift_stop']} stop", "large light and dark areas repeat visibly: divide by a wide blur, keep the detail")
    fail = [f for f in found if f["level"] == "FAIL"]
    out = {"ok": not fail, "fails": len(fail), "warnings": len(found) - len(fail), "faults": sorted(found, key=lambda f: f["level"]), "parts": stats, "maps": {k: v for k, v in files.items() if isinstance(v, str)}, "size_px": res}
    if sheet:
        out["sheet"] = draw(m, metal.reshape(res, res), found, sheet)
    return out


def flipped(S, nrm, add):
    """Does the map tilt the same way as the baked surface? Compares with the bake of the same mesh."""
    from _surf import cross, dot, unit
    v = nrm.reshape(-1, 3)[S.i]
    b = S.sg[:, None] * cross(S.N0, S.T0)
    c0 = cross(b, S.N0)
    det = np.where(abs(dot(S.T0, c0)) < 1e-9, 1e-9, dot(S.T0, c0))
    want = unit(np.stack([dot(S.N, c0), dot(S.N, cross(S.N0, S.T0)), dot(S.N, cross(S.T0, b))], 1) / det[:, None])
    k = np.sqrt((want[:, :2] ** 2).sum(1)) > 0.15
    if k.sum() < 500:
        return
    for a, name in ((0, "red"), (1, "green")):
        u, w = v[k, a], want[k, a]
        c = float((u * w).sum() / max(np.sqrt((u * u).sum() * (w * w).sum()), 1e-9))
        if c < -0.5:
            add("FAIL", f"{name}_flipped", "normal", round(c, 2), "tilts with the baked surface", "invert the green channel: Unity and Blender read OpenGL (Y+)" if a else "the red channel is inverted")
        elif c < 0.5 and a == 1:
            add("FAIL", "other_normal", "normal", round(c, 2), "from 0.5", "this normal map does not belong to this bake (other mesh, other UVs) or its detail drowns the form")


def baked_light(S, c, metal, add):
    """Fit log luminance of each material to its AO and to the direction it faces; painted light follows both far more than dirt does."""
    from _surf import F
    y = np.log2(np.maximum(px.luma(c), 1e-3))
    for k in np.unique(S.mat):
        i = np.where((S.mat == k) & ~metal)[0]
        if len(i) < 5000:
            continue
        i = i[::max(len(i) // 60_000, 1)]
        name = S.meta["materials"][k].strip("|") if k >= 0 else "all"
        ao, n, v = np.clip(S.ao[i], 0.03, 1), S.N[i], y[i]
        x = np.log2(ao)
        if x.std() > 0.25:
            A = np.stack([np.ones(len(i), F), x], 1)
            (_b, slope), *_ = np.linalg.lstsq(A, v, rcond=None)
            r2 = 1 - float(((v - A @ np.array([_b, slope])) ** 2).sum() / max(((v - v.mean()) ** 2).sum(), 1e-9))
            if slope > LIMIT["ao_slope"] and r2 > 0.4:
                add("FAIL", "baked_ao", "basecolor", f"darkens {slope:.2f} stop per stop of AO", f"up to {LIMIT['ao_slope']}", "take the AO out of the colour and put it into the MaskMap G channel; keep only dirt in the cavities", part=name)
        spread = np.ptp(n, 0).min()
        if spread > 1.2:                                                 # faces look several ways: a light would show as cosine
            A = np.concatenate([np.ones((len(i), 1), F), n], 1)
            q, *_ = np.linalg.lstsq(A, v, rcond=None)
            r2 = 1 - float(((v - A @ q) ** 2).sum() / max(((v - v.mean()) ** 2).sum(), 1e-9))
            swing = 2 * float(np.linalg.norm(q[1:]))
            side = float(np.linalg.norm(q[1:3]) / max(np.linalg.norm(q[1:]), 1e-9))
            if swing > LIMIT["light_stop"] and r2 > 0.5 and (side > 0.35 or q[3] < 0):
                d = q[1:] / np.linalg.norm(q[1:])
                add("FAIL", "baked_light", "basecolor", f"{swing:.1f} stops brighter towards {np.round(d, 2).tolist()}", f"up to {LIMIT['light_stop']} stop", "a light is painted into the colour: remove it (divide by the shading), "
                    "the engine lights the asset again", part=name)


def draw(m, metal, found, path):
    """Contact sheet: colour, values outside the range in red, roughness, metal, normal."""
    k = max(max(metal.shape) // 512, 1)
    t, lab = [], []
    if "color" in m:
        c = m["color"][::k, ::k]
        L = px.luma(m["lin"])[::k, ::k]
        mt = metal[::k, ::k] > 0.5
        bad = np.where(mt, L < LIMIT["metal_lum"] * 0.6, (L > LIMIT["dielectric_p99"]) | (L < LIMIT["dielectric_p1"]))
        t += [c, np.where(bad[..., None], np.array([1.0, 0.1, 0.1]), np.repeat(px.srgb(L)[..., None], 3, 2) * 0.6)]
        lab += ["base colour", "red = outside the range of its class"]
    for q, n in (("rough", "roughness"), ("metal", "metallic"), ("ao", "AO")):
        if q in m:
            t.append(np.repeat(np.clip(m[q][::k, ::k], 0, 1)[..., None], 3, 2))
            lab.append(n)
    if "normal" in m:
        t.append(m["normal"][::k, ::k] * 0.5 + 0.5)
        lab.append("normal")
    return px.save(path, px.sheet(t, 3, lab), 8)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", dest="prefix", help="path up to the map suffix, e.g. textures/T_Crate")
    for k_ in NAMES:
        ap.add_argument("--" + k_, default=None)
    ap.add_argument("--bake", default=None, help="json of bake_set.py: judge part by part")
    ap.add_argument("--tileable", action="store_true")
    ap.add_argument("--size-mm", type=float, default=None)
    ap.add_argument("--allow", nargs="*", default=[], help="fault names that are meant for this material")
    ap.add_argument("--sheet", default=None, help="write a contact sheet here")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else None)
    try:
        fs = find_set(a.prefix) if a.prefix else {}
        fs.update({k: getattr(a, k) for k in NAMES if getattr(a, k)})
        r = run(fs, a.bake, a.tileable, a.size_mm, a.allow, a.sheet)
    except (ValueError, OSError) as e:
        r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    print("@@JSON@@" + json.dumps(r, separators=(",", ":"), default=float))
    sys.exit(0 if r["ok"] else 1)
