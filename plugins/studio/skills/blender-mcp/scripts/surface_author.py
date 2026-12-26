"""Author a finished PBR set on a baked asset: coats, chips, rust, grime, streaks, dust, touch and decals, each with a cause and a size in mm.

Reads the cache of bake_set.py and a short JSON spec, writes T_<Name>_BaseColor / _Normal / _MaskMap (R metal, G AO, B wear,
A smoothness) and _Height. Every layer drives colour, roughness, metal and relief from ONE mask. Patterns live in object space
(no seams, true scale); features thinner than two texels turn into roughness instead of noise. Host Python or Blender, CPU only.
Spec (only "bake" and "parts" are required; unknown keys are refused):
  {"bake": "maps/T_Crate_bake.json", "state": "used", "seed": 3, "outdoor": true,
   "parts": {"Body*": {"material": "painted_steel", "color": "#5d6a52", "sheen": "satin", "scan": {"dir": "scans/blue_metal_plate", "amount": 0.6}},
             "Handle*": {"material": "rubber"}, "*": {"material": "steel"}},
   "amounts": {"chips": 1.2, "dust": 0.1}, "touch": [{"at": [0, 0.03, 0.2], "radius_mm": 70}],
   "decals": [{"png": "label.png", "at": [0, -0.12, 0.05], "normal": [0, -1, 0], "width_mm": 80, "kind": "paint"}]}
Names match "<high object>|<material>" or the low part. Presets and states: materials.json (--list prints them).
Usage: python surface_author.py --spec crate.json --out textures [--name Crate] [--explain]
"""
import argparse
import fnmatch
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _pix as px  # noqa: E402
from _surf import F, Scan, Surf, dot, scratch_tile, step, tile, unit  # noqa: E402

LIB = json.load(open(os.path.join(HERE, "materials.json"), encoding="utf-8"))
SPEC = {"bake", "name", "state", "seed", "outdoor", "parts", "amounts", "touch", "decals", "up"}
PART = {"material", "color", "rough", "sheen", "metal", "scan", "state", "amounts", "coat", "relief", "bands_gain", "edge_tone", "brushed", "grain_axis",
        "rust_scan", "emissive", "rusts", "dulls", "dust_gain"}
RUST = np.array([[0.045, 0.017, 0.009], [0.16, 0.055, 0.018], [0.33, 0.125, 0.035]], F)      # dark scale, brown, fresh orange (linear)
SOOT, DUST = np.array([0.030, 0.026, 0.021], F), np.array([0.29, 0.255, 0.205], F)


def colour(c):
    """'#rrggbb' (sRGB) or [r, g, b] linear -> linear array."""
    if isinstance(c, str):
        h = c.lstrip("#")
        if len(h) != 6:
            raise ValueError(f"colour '{c}': write #rrggbb (sRGB) or three linear numbers")
        return px.lin(np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])).astype(F)
    c = np.array(c, F)
    if c.shape != (3,):
        raise ValueError(f"colour {c}: write #rrggbb (sRGB) or three linear numbers")
    return c


def mix(a, b, m):
    m = m[:, None] if a.ndim == 2 and np.ndim(m) == 1 else m
    return a * (1 - m) + b * m


def load_spec(spec):
    base = os.getcwd()
    if isinstance(spec, str):
        base = os.path.dirname(os.path.abspath(spec))
        spec = json.load(open(spec, encoding="utf-8"))
    bad = set(spec) - SPEC
    if bad:
        raise ValueError(f"unknown spec keys {sorted(bad)}; known: {sorted(SPEC)}")
    for k, p in spec.get("parts", {}).items():
        bad = set(p) - PART
        if bad:
            raise ValueError(f"part '{k}': unknown keys {sorted(bad)}; known: {sorted(PART)}")
    return spec, base


def scan_files(s, base):
    """A folder made by cc0_fetch.py (scan.json inside) or explicit files."""
    s = dict(s)
    if "dir" in s:
        d = os.path.join(base, s.pop("dir"))
        info = json.load(open(os.path.join(d, "scan.json"), encoding="utf-8"))
        for k, v in info.items():
            s.setdefault(k, os.path.join(d, v) if k in ("color", "rough", "normal", "metal") and v else v)
    for k in ("color", "rough", "normal", "metal"):
        if s.get(k):
            s[k] = os.path.join(base, s[k])
    if not s.get("size_mm"):
        raise ValueError("scan without size_mm: the real width of the photographed area is what makes it look right")
    return s


class Part:
    """One material region: its rows on the surface and its resolved recipe."""

    def __init__(self, name, rows, want, spec):
        m = dict(LIB["materials"][want["material"]]) if want.get("material") in LIB["materials"] else None
        if m is None:
            raise ValueError(f"part '{name}': material '{want.get('material')}' is not in materials.json: {sorted(LIB['materials'])}")
        m.update({k: v for k, v in want.items() if k not in ("material", "sheen", "amounts", "state")})
        if "sheen" in want:
            if want["sheen"] not in LIB["sheen"]:
                raise ValueError(f"sheen '{want['sheen']}': {sorted(LIB['sheen'])}")
            m["rough"] = LIB["sheen"][want["sheen"]]
        st = want.get("state", spec.get("state", "used"))
        if st not in LIB["states"]:
            raise ValueError(f"state '{st}': {sorted(LIB['states'])}")
        self.name, self.rows, self.m, self.kind = name, rows, m, want["material"]
        self.a = {**LIB["states"][st], **spec.get("amounts", {}), **want.get("amounts", {})}
        self.color = colour(m["color"])

    def coated(self):
        return bool(self.m.get("coat"))


def regions(S, spec):
    """Every texel gets exactly one part recipe: first matching pattern wins, longer patterns first."""
    names, parts = S.meta["materials"], S.meta["parts"]
    pats = sorted(spec["parts"], key=lambda p: (p == "*", -len(p.replace("*", ""))))
    out, used = {}, set()
    combos, inv = np.unique(np.stack([S.mat, S.part], 1), axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    who = np.full(len(combos), -1)
    for i, (m, p) in enumerate(combos):
        label = [names[m] if m >= 0 else "", names[m].split("|")[0] if m >= 0 else "", parts[p]]
        for j, pat in enumerate(pats):
            if any(fnmatch.fnmatchcase(n.lower(), pat.lower()) for n in label if n):
                who[i] = j
                used.add(pat)
                break
    if (who < 0).any():
        miss = sorted({f"{names[m] if m >= 0 else '-'} / {parts[p]}" for (m, p), w in zip(combos, who) if w < 0})
        raise ValueError(f"no recipe for {miss[:6]}: add the name or a '*' entry to parts")
    for j, pat in enumerate(pats):
        rows = np.where(who[inv] == j)[0]
        if len(rows):
            out[pat] = Part(pat, rows, spec["parts"][pat], spec)
    return out, [p for p in pats if p not in used]


def cover(field, share, soft=0.05):
    """Mask that covers exactly `share` (0..1) of the rows, highest field first, with a soft one-texel border."""
    if share <= 0:
        return np.zeros(len(field), F), np.inf
    t = float(np.quantile(field[::max(len(field) // 400_000, 1)], 1 - min(share, 0.999)))
    s = soft * max(float(field.std()), 1e-6)
    return np.clip((field - t) / s + 0.5, 0, 1).astype(F), t


def author(spec, out=None, name=None, explain=False, height=False):
    t0 = time.time()
    spec, base = load_spec(spec)
    S = Surf(os.path.join(base, spec["bake"]))
    name = name or spec.get("name") or S.meta["name"]
    seed, mm = int(spec.get("seed", 1)), S.mm
    regs, unused = regions(S, spec)
    if explain:
        return {"parts": {k: {"texels": int(len(p.rows)), "recipe": p.m, "amounts": p.a} for k, p in regs.items()}, "unused": unused, "texel_mm": round(mm, 3)}
    warns = [f"part pattern '{p}' matched nothing; names: {S.meta['materials'][:12]} + {S.meta['parts'][:12]}" for p in unused]
    n = S.n
    up = np.asarray(spec.get("up", (0, 0, 1)), F)
    notes, scans = {}, {}

    # ---------- shared causes ----------
    size = float(np.linalg.norm(S.P.max(0) - S.P.min(0)))
    curv = np.clip(S.cur * np.clip(0.012 * size, 0.4, 20), -3, 3)        # 1 = an edge as round as such an object usually has
    edge = step(0.08, 0.65, S.blur(np.maximum(curv, 0), 0.8 * mm))
    reach = 0.12 + 0.88 * step(0.45, 0.93, S.ao)                         # hands and other things rub what stands free: slats in a vent keep their paint
    edge = np.maximum(edge, 0.75 * S.blur(edge, max(2.2, 0.004 * size))) * step(0.15, 0.6, S.ao) * reach
    proud = S.hgt - S.blur(S.hgt, 12)                                    # raised details rub first
    edge = np.clip(edge + 0.5 * step(0.4, 2.0, proud) * step(0.3, 0.8, S.ao) * reach, 0, 1)
    nook = step(0.05, 0.6, S.blur(np.maximum(-curv, 0), max(1.2, 1.2 * mm)))          # concave rims round screws, ribs, inner corners
    cavity = np.clip(0.75 * nook + 0.6 * step(0.03, 0.35, 1 - S.cav) + 0.45 * step(0.3, 0.95, 1 - S.ao), 0, 1)
    upness = dot(S.N, up[None])
    touch = np.zeros(n, F)
    for k in spec.get("touch", []):
        c = (np.asarray(k["at"], float) - S.meta["centre_m"]) * 1000
        d = np.sqrt(((S.P - c) ** 2).sum(1))
        touch = np.maximum(touch, step(1.0, 0.35, d / float(k.get("radius_mm", 60))) * float(k.get("amount", 1.0)))
    w1, _ = S.bands([(40, 12, 0.7), (12, 4, 0.5)], seed + 11)            # one break-up shared by touch, polish and grime edges

    col, rgh, met = np.zeros((n, 3), F), np.zeros(n, F), np.zeros(n, F)
    hgt, tilt, lost, wear = np.zeros(n, F), np.zeros((n, 3), F), np.zeros(n, F), np.zeros(n, F)
    keep = {k: np.zeros(n, F) for k in ("chips", "rust", "dust", "grime", "scratches", "streaks", "smudges", "fade", "polish", "rusts", "dust_gain", "edge_tone")}
    grain_dir = principal(S)

    def bare(p, m, rows, sd):
        """Clean material without wear on some texels -> colour, roughness, metal, relief in mm, slope too fine to draw."""
        gain, b, fine_ = float(m.get("bands_gain", 1.0)) * p.a["tone"], LIB["bands"][m["bands"]], np.zeros(len(rows), F)
        v, _ = S.fields({"tone": [(h, l, k * gain) for h, l, k in b["tone"]], "rough": [(h, l, k * max(gain, 0.6)) for h, l, k in b["rough"]]}, sd, None, rows)
        tone, ruf = v["tone"], v["rough"]
        if m.get("brushed") or m.get("grain"):
            axis = grain_dir if m.get("grain_axis") is None else np.eye(3, dtype=F)["xyz".index(m["grain_axis"])]
            v, left = S.fields({"v": [(4, 1.2, 0.05), (1.2, 0.4, 0.05)]}, sd + 2, (axis, float(m.get("brushed") or m.get("grain"))), rows)
            ruf, tone = ruf + 0.6 * v["v"], tone + v["v"]
            fine_ = np.hypot(fine_, 2.4 * left["v"])
        batch = np.random.default_rng(sd + 3).normal(0, 0.05, int(S.part.max()) + 1).astype(F)[S.part[rows]] * gain      # parts come from different batches
        h_, rel = np.zeros(len(rows), F), [tuple(k) for k in m.get("relief", ())]     # [long mm, short mm, RMS slope]
        if rel:
            v, left = S.fields({str(i): [(h, l, 1.0)] for i, (h, l, _k) in enumerate(rel)}, sd + 40, None, rows)
            for i, (h, l, k) in enumerate(rel):
                h_ += v[str(i)] * k * np.sqrt(h * max(l, 2.2 * mm)) / (2 * np.pi)
                fine_ = np.hypot(fine_, k * left[str(i)])
                if left[str(i)] > 0.5:
                    notes[f"{p.kind} relief"] = [h, l]
        return colour(m["color"]) * (2.0 ** (tone + batch))[:, None], float(m["rough"]) + ruf, float(m.get("metal", 0)), h_, fine_

    for q, (pat, p) in enumerate(regs.items()):
        rows, sd = p.rows, seed * 1000 + 97 * q
        col[rows], rgh[rows], met[rows], hgt[rows], lost[rows] = bare(p, p.m, rows, sd)
        for k in ("chips", "rust", "dust", "grime", "scratches", "streaks", "smudges", "fade", "polish"):
            keep[k][rows] = float(p.a[k])
        for k, d in (("rusts", 0.0), ("dust_gain", 1.0), ("edge_tone", 0.0)):
            keep[k][rows] = float(p.m.get(k, d))
        s = p.m.get("scan")
        if s:
            key = json.dumps(s, sort_keys=True)
            sc = scans.get(key) or scans.setdefault(key, Scan(scan_files(s, base), mm))
            if sc.soft > 1.8:
                warns.append(f"scan {sc.name}: {sc.soft:.1f} texels per scan pixel, it will look soft; fetch a larger version")
            g = np.eye(3, dtype=F)["xyz".index(p.m["grain_axis"])] if p.m.get("grain_axis") else None
            v, a = sc.sample(S, seed=sd, grain=g, rows=rows), float(s.get("amount", 0.7))
            if "tone" in v:
                col[rows] *= (2.0 ** (a * np.clip(v["tone"], -2.5, 2.0)))[:, None] * v["tint"] ** (0.5 * a)
            if "rough" in v:
                rgh[rows] += a * (v["rough"] - sc.rough_mean)
            if "grad" in v:
                tilt[rows] += a * float(s.get("relief", 1.0)) * v["grad"]

    # ---------- decals sit in the paint: wear cuts through them ----------
    for d in spec.get("decals", []):
        decal(S, d, base, col, rgh, met, hgt, warns)
    clean = col.copy()

    # ---------- chips: edges and raised parts first, exact coverage ----------
    coat = np.zeros(n, bool)
    for p in regs.values():
        coat[p.rows] = p.coated()
    chips, rim, th = np.zeros(n, F), np.zeros(n, F), np.zeros(n, F)
    for q, p in enumerate(regs.values()):
        r, share = p.rows, p.a["chips"] / 100
        if not p.coated() or share <= 0:
            continue
        fine = max(1.6, 4 * mm)                                          # a chip smaller than about two texels reads as noise
        v, _ = S.fields({"a": [(10 * fine, 4 * fine, 0.55), (4 * fine, fine, 0.6)], "big": [(400, 80, 1.0)]}, seed + 21, None, r)
        field = 2.3 * edge[r] + v["a"] + 0.3 * v["big"] + 0.8 * touch[r] * edge[r] + (1 - edge[r]) * (1.1 * step(1.1, 2.3, v["big"]) - 1.0) - 2 * (S.ao[r] < 0.25)
        c, _t = cover(field, share)
        coat_ = p.m["coat"]
        if coat_.get("primer") is not None:                              # primer shows as a rim round the chip
            w, _t = cover(field, min(share * 1.45 + 0.0004, 0.95))
            m = np.clip(w - c, 0, 1)
            col[r] = mix(col[r], colour(coat_["primer"]), m)
            rgh[r] = mix(rgh[r], float(coat_.get("primer_rough", 0.6)), m)
            rim[r] = m
        k = np.where(c > 0)[0]
        uc, ur, um, _h, _l = bare(p, LIB["materials"][coat_["under"]], r[k], seed * 1000 + 97 * q + 50)
        col[r[k]], rgh[r[k]] = mix(col[r[k]], uc, c[k]), mix(rgh[r[k]], ur, c[k])
        met[r[k]] = np.where(c[k] > 0.5, um, met[r[k]])
        chips[r], th[r] = c, float(coat_["thickness_mm"])
    hgt -= th * np.maximum(chips, 0.6 * rim)
    wear = np.maximum(wear, chips)

    # ---------- scratches: a thin tile, mostly a roughness event ----------
    if keep["scratches"].max() > 0:
        size = 180.0
        sc = tile(scratch_tile(1024, size, 260, (6, 70), 0.22, 1.0, 0, seed + 5), size)
        deep = tile(scratch_tile(1024, size * 1.7, 40, (15, 110), 0.5, 1.0, 0, seed + 6), size * 1.7)
        s1, s2 = sc.sample(S, seed=seed + 7)["mask"], deep.sample(S, seed=seed + 8)["mask"]
        where = np.clip(0.35 + 0.65 * step(0.5, 0.95, S.ao) + 0.5 * edge + touch * 0.3, 0, 1.4) * step(-1.2, 0.8, w1 + 0.4 * keep["scratches"])
        s1, s2 = s1 * where * keep["scratches"], s2 * where * keep["scratches"]
        dry = (1 - met) * (1 - chips)
        rgh += (0.16 * s1 + 0.12 * s2) * (1 - 0.5 * met)
        col *= (1 + (0.35 * s1 + 0.5 * s2) * dry * step(0.6, 0.05, px.luma(col)))[:, None]
        hgt -= 0.012 * s2
        wear = np.maximum(wear, s2 * 0.5)

    # ---------- edges of solid plastics, rubber, wood, stone lighten and round off ----------
    e = edge * keep["edge_tone"] * np.clip(0.75 + 0.5 * w1, 0, 1.3) * np.clip(keep["scratches"] * 1.4, 0, 1)
    col = mix(col, np.minimum(col * 2.6 + 0.012, 0.8), np.clip(e, 0, 0.85))
    rgh -= 0.10 * e * (rgh > 0.45)

    # ---------- bare metal dulls into oxide away from rubbed places ----------
    for p in regs.values():
        d = float(p.m.get("dulls", LIB["materials"][p.m["coat"]["under"]].get("dulls", 0) if p.coated() else 0))
        if d <= 0:
            continue
        r = p.rows
        ox = colour(p.m.get("oxide", [0.075, 0.062, 0.052]))
        r = r[met[r] > 0.5]
        if not len(r):
            continue
        v, _ = S.bands([(120, 30, 0.6), (30, 8, 0.6), (8, 2.5, 0.35)], seed + 31, None, r)
        amount = d * np.clip(p.a["grime"] * 0.9 + p.a["rust"] * 0.05, 0, 1)
        m = step(0.1, 1.7, amount * 1.3 + 0.30 * v + 0.5 * cavity[r] - 0.5 * edge[r] - 0.6 * touch[r])
        thin, thick = m * 0.75, step(0.85, 1.1, m * (0.62 + 0.55 * cavity[r]))      # a thin film keeps the metal and dims it; scale hides it
        col[r] = mix(col[r] * (1 - 0.42 * thin)[:, None] * (1 - (0.10 * thin)[:, None] * np.array([0, 0.5, 1], F)), ox, thick)
        rgh[r] = mix(mix(rgh[r], np.maximum(rgh[r], 0.55), thin), 0.65, thick)
        met[r] *= 1 - (thick > 0.5)

    # ---------- rust grows from chips, joints and lower edges ----------
    rust = np.zeros(n, F)
    can = keep["rusts"] * keep["rust"]
    if can.max() > 0:
        near = S.blur(chips, 3.0) * 1.6 + S.blur(chips, 0.9)
        v, _ = S.bands([(60, 18, 0.45), (18, 5, 0.45), (5, 1.6, 0.3)], seed + 41)
        wet = step(0.2, -0.7, upness) * 0.35 + cavity * 0.5
        f = near * 1.3 + wet + v * 0.8 + (keep["rusts"] > 0) * (~coat) * 0.3
        for p in regs.values():
            c = p.a["rust"] * float(p.m.get("rusts", 0)) / 100
            if c > 0:
                rust[p.rows], _t = cover(f[p.rows], min(c, 0.95), 0.16)
        t, _ = S.bands([(30, 8, 0.5), (8, 2, 0.5), (2, 0.8, 0.3)], seed + 42)
        k = np.clip(0.9 + 0.55 * t - 0.5 * step(0.75, 1.0, rust), 0, 2)[:, None]
        rc = np.where(k < 1, RUST[0] * (1 - k) + RUST[1] * k, RUST[1] * (2 - k) + RUST[2] * (k - 1))
        rs = next((p.m["rust_scan"] for p in regs.values() if p.m.get("rust_scan")), None)
        if rs:                                                           # real rust colour and relief from a scan
            sc = Scan(scan_files(rs, base), mm)
            v = sc.sample(S, seed=seed + 43)
            if "tone" in v:
                rc = rc * (2.0 ** np.clip(v["tone"], -2, 2))[:, None] * v["tint"]
            if "grad" in v:
                tilt += v["grad"] * rust[:, None]
        col = mix(col, rc.astype(F), rust)
        rgh = mix(rgh, np.clip(0.84 + 0.05 * t, 0.7, 0.96), rust)
        met *= 1 - (rust > 0.35)
        hgt += rust * (0.05 + 0.05 * np.clip(t, -1, 1.5))
        stain = np.clip(S.blur(rust, 4.0) * 1.3 - rust, 0, 1) * 0.55     # bleeds into the paint around it
        col = mix(col, col * np.array([0.72, 0.47, 0.30], F) + RUST[1] * 0.12, stain)
        rgh += 0.08 * stain
    # ---------- streaks run down from rust, joints and ledges ----------
    if keep["streaks"].max() > 0:
        gate = S.noise(26, 6, seed + 51)
        src = np.clip(S.blur(rust, 1.5) * 1.5 + 0.45 * cavity * step(0.2, 0.9, 1 - S.cav), 0, 1) * (step(0.1, 1.2, gate) if gate is not None else 0.4)
        s = S.streaks(src, 90 + 160 * float(keep["streaks"].max()), seed=seed) * keep["streaks"]
        s *= np.clip(0.8 + 0.5 * w1, 0.2, 1.4)
        rusty = np.clip(can * 4, 0, 1)[:, None]
        ink = SOOT * (1 - rusty) + (RUST[1] * 0.55) * rusty
        s = np.clip(s * 0.9, 0, 0.75)
        col = mix(col, 0.35 * col + 0.65 * ink.astype(F), s)
        rgh = mix(rgh, 0.72, s * 0.7)
        met *= 1 - (s > 0.45)
    # ---------- sun and rain fade upward faces ----------
    if spec.get("outdoor") and keep["fade"].max() > 0:
        f = keep["fade"] * step(0.15, 0.95, S.sky) * np.clip(0.8 + 0.3 * w1, 0, 1.2) * (1 - met) * (1 - rust)
        g = px.luma(col)[:, None]
        col = mix(col, np.minimum((0.65 * col + 0.35 * g) * 1.28 + 0.008, 0.85), np.clip(f, 0, 1))
        rgh += 0.10 * f
    # ---------- grime where hands and rain do not reach ----------
    v, _ = S.bands([(90, 25, 0.5), (25, 7, 0.5), (7, 2, 0.3)], seed + 61)
    ground = step(0.30, 0.0, dot(S.P, up[None]) / max(float(np.ptp(S.P @ up)), 1e-6) - float((S.P @ up).min()) / max(float(np.ptp(S.P @ up)), 1e-6)
                  + 0.05 * v) * (1.0 if spec.get("outdoor") else 0.35)   # splashes and scuffs near the floor
    k = np.sqrt(keep["grime"])
    g = step(0.30, 1.05, 1.0 * cavity + 0.24 * v + 0.30 * k + 0.35 * ground - 0.55 * edge - 0.5 * touch) * k
    film = np.clip(0.12 * k * (1 + 0.8 * v), 0, 0.3)                      # thin uneven film on everything
    g = np.clip(g + film * (1 - 0.7 * edge), 0, 0.92)
    col = mix(col, 0.25 * col * np.array([0.8, 0.72, 0.62], F) + 0.75 * SOOT, g * 0.85)
    rgh = mix(rgh, np.maximum(rgh, 0.74), g)
    met *= 1 - (g > 0.55)
    hgt += 0.03 * g
    # ---------- hands: skin oil smooths and darkens, removes dust ----------
    t = np.clip(touch * (0.75 + 0.45 * w1), 0, 1) * keep["polish"]
    e = edge * keep["polish"] * 0.35 * (1 - rust)
    rgh -= (0.16 * t + 0.07 * e) * (rgh > 0.2)
    col *= (1 - 0.14 * t * (1 - met))[:, None]
    # ---------- smudges: only visible on smooth surfaces ----------
    sm = S.noise(45, 14, seed + 71)
    if sm is not None:
        sm2 = S.noise(14, 4, seed + 72)
        k = step(0.55, 1.7, sm + 0.35 * (sm2 if sm2 is not None else 0) + 0.8 * touch) * keep["smudges"] * step(0.45, 0.2, rgh)
        rgh += 0.10 * k
    # ---------- dust settles last ----------
    dv, _ = S.bands([(300, 80, 0.4), (80, 20, 0.35), (20, 5, 0.2)], seed + 81)
    d = keep["dust"] * keep["dust_gain"]
    m = step(0.35, 1.0, S.sky) * step(0.25, 0.9, upness) * np.clip(1 + 0.6 * dv, 0.1, 1.8) + 0.35 * cavity * step(-0.2, 0.5, upness) + 0.10
    m = np.clip(m * d * (1 - 0.75 * edge) * (1 - 0.95 * t), 0, 0.9)
    col = mix(col, DUST * (1 + 0.1 * dv[:, None]), m * 0.8)
    rgh = mix(rgh, np.maximum(rgh, 0.88), np.clip(m * 1.2, 0, 1))
    met *= 1 - (m > 0.6)
    hgt += 0.01 * m

    # ---------- finish ----------
    if lost.max() > 0:                                                   # relief that is too fine to draw widens the highlight instead
        rgh = (np.maximum(rgh, 0.02) ** 4 + lost ** 2 * 0.5) ** 0.25
    rgh = np.clip(rgh, 0.09, 1.0)
    met = np.clip(met, 0, 1)
    bright = met > 0.5
    col = np.where(bright[:, None], np.clip(col, 0.30, 1.0), np.clip(col, 0.012, 0.86)).astype(F)
    nrm = S.tangent_normal(S.grad(hgt) + tilt)
    emi = np.zeros((n, 3), F)
    for p in regs.values():
        if p.m.get("emissive"):
            emi[p.rows] = colour(p.m["emissive"])
    files = {}
    if out:
        os.makedirs(out, exist_ok=True)
        pad = Pad(S)
        f = lambda m_: os.path.join(out, f"T_{name}_{m_}.png")
        files["BaseColor"] = px.save(f("BaseColor"), pad(px.srgb(col)), 8, True)
        a = pad(nrm * 0.5 + 0.5) * 2 - 1
        files["Normal"] = px.save(f("Normal"), a / np.maximum(np.linalg.norm(a, axis=-1), 1e-6)[..., None] * 0.5 + 0.5, 8, True)
        files["MaskMap"] = px.save(f("MaskMap"), pad(np.stack([met, S.ao, wear, 1 - rgh], 1)), 8)
        if height:
            files["Height"] = px.save(f("Height"), pad(np.clip(0.5 + (S.hgt + hgt) / (2 * max(float(np.abs(S.hgt + hgt).max()), 1e-6)), 0, 1)[:, None]), 16)
        if emi.any():
            files["Emissive"] = px.save(f("Emissive"), pad(px.srgb(emi)), 8)
    rep = []
    for k, p in regs.items():
        r = p.rows
        d_ = ~bright[r]
        L = px.luma(col[r])
        rep.append({"part": k, "material": p.kind, "texels": int(len(r)), "lum": rnd(L[d_].mean() if d_.any() else 0), "lum_clean": rnd(px.luma(clean[r]).mean()),
                    "rough": rnd(rgh[r].mean()), "rough_std": rnd(rgh[r].std()), "metal_pct": rnd(100 * bright[r].mean(), 1), "chips_pct": rnd(100 * chips[r].mean(), 2),
                    "rust_pct": rnd(100 * rust[r].mean(), 2)})
        if p.m.get("needs_scan") and not p.m.get("scan"):
            warns.append(f"{k}: {p.kind} without a scan stays generic: fetch one (cc0_fetch.py) and add \"scan\"")
    return {"ok": True, "files": files, "name": name, "res": S.res, "texel_mm": rnd(mm, 3), "parts": rep, "too_fine_mm": notes, "warnings": warns, "seconds": rnd(time.time() - t0, 1)}


def rnd(v, k=3):
    return round(float(v), k)


def principal(S):
    """Longest axis of the asset: default direction of brushing and wood grain."""
    e = S.P.max(0) - S.P.min(0)
    return np.eye(3, dtype=F)[int(np.argmax(e))]


class Pad:
    """Texel rows -> full sheet with padding round the islands and a smooth fill behind them."""

    def __init__(self, S):
        self.S = S
        self.valid = np.zeros(S.res * S.res, bool)
        self.valid[S.i] = True
        self.tg, self.sr = grow(self.valid.reshape(S.res, S.res), int(S.meta.get("margin_px", S.res // 128)))
        self.known = self.valid.copy()
        self.known[self.tg] = True

    def __call__(self, v):
        S = self.S
        a = np.zeros((S.res * S.res, v.shape[1]), F)
        a[S.i] = v
        a[self.tg] = a[self.sr]
        return fill(a.reshape(S.res, S.res, -1), self.known.reshape(S.res, S.res))


def grow(valid, r):
    """Nearest covered texel for every texel within r pixels of an island: (targets, sources)."""
    h, w = valid.shape
    src = np.where(valid.ravel(), np.arange(h * w), -1)
    front, tg = np.where(valid.ravel())[0], []
    for _ in range(r):
        y, x = front // w, front % w
        c, s = [], []
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            ok = (y + dy >= 0) & (y + dy < h) & (x + dx >= 0) & (x + dx < w)
            j = front[ok] + dy * w + dx
            m = src[j] < 0
            c.append(j[m])
            s.append(src[front[ok][m]])
        c, s = np.concatenate(c), np.concatenate(s)
        c, k = np.unique(c, return_index=True)
        if not len(c):
            break
        src[c] = s[k]
        tg.append(c)
        front = c
    t = np.concatenate(tg) if tg else np.empty(0, np.int64)
    return t, src[t]


def fill(a, known):
    lv = [(a * known[..., None], known.astype(F))]
    while min(lv[-1][0].shape[:2]) > 1:
        v, k = lv[-1]
        h, w = v.shape[0] // 2, v.shape[1] // 2
        s = v[:2 * h, :2 * w].reshape(h, 2, w, 2, -1).sum((1, 3))
        c = k[:2 * h, :2 * w].reshape(h, 2, w, 2).sum((1, 3))
        lv.append((s / np.maximum(c, 1)[..., None], (c > 0).astype(F)))
    o = lv[-1][0]
    for v, k in lv[-2::-1]:
        u = np.repeat(np.repeat(o, 2, 0), 2, 1)
        if u.shape[:2] != v.shape[:2]:
            u = np.pad(u, ((0, v.shape[0] - u.shape[0]), (0, v.shape[1] - u.shape[1]), (0, 0)), mode="edge")
        o = np.where(k[..., None] > 0, v, u)
    return o


DECAL = {"png", "at", "normal", "up", "width_mm", "kind", "color", "rough", "depth_mm", "opacity"}


def decal(S, d, base, col, rgh, met, hgt, warns):
    """Project a picture (its alpha is the shape) onto the surface around `at`. kind: paint | sticker | engrave."""
    bad = set(d) - DECAL
    if bad:
        raise ValueError(f"decal: unknown keys {sorted(bad)}; known: {sorted(DECAL)}")
    pic = px.load(os.path.join(base, d["png"])).astype(F)
    if pic.shape[2] == 3:                                                # no alpha: dark ink on white paper
        pic = np.concatenate([pic, 1 - px.luma(px.lin(pic))[..., None]], 2).astype(F)
    c = ((np.asarray(d["at"], float) - S.meta["centre_m"]) * 1000).astype(F)
    n = unit(np.asarray(d["normal"], F)[None])[0]
    v = np.asarray(d.get("up", (0, 0, 1) if abs(n[2]) < 0.9 else (0, 1, 0)), F)
    v = unit((v - n * (v @ n))[None])[0]
    u = np.cross(v, n)
    w = float(d["width_mm"])
    h = w * pic.shape[0] / pic.shape[1]
    q = S.P - c
    x, y, z = q @ u / w + 0.5, 0.5 - q @ v / h, q @ n
    m = np.where((x > 0) & (x < 1) & (y > 0) & (y < 1) & (abs(z) < float(d.get("depth_mm", 15))) & (S.N @ n > 0.3))[0]
    if not len(m):
        warns.append(f"decal {d['png']}: nothing under it at {d['at']}: check position, normal and depth_mm")
        return
    t = max(int(round(w / S.mm)), 4)
    if t < pic.shape[1]:
        k = pic.copy()
        k[..., :3] *= k[..., 3:]
        k = px.resize(k, max(int(round(t * pic.shape[0] / pic.shape[1])), 2), t)
        k[..., :3] /= np.maximum(k[..., 3:], 1e-4)
        pic = k.astype(F)
    H, W = pic.shape[:2]
    a, b = np.clip(x[m] * W - 0.5, 0, W - 1.001), np.clip(y[m] * H - 0.5, 0, H - 1.001)
    i, j = a.astype(int), b.astype(int)
    fa, fb = (a - i)[:, None], (b - j)[:, None]
    i1, j1 = np.minimum(i + 1, W - 1), np.minimum(j + 1, H - 1)
    s = (pic[j, i] * (1 - fa) + pic[j, i1] * fa) * (1 - fb) + (pic[j1, i] * (1 - fa) + pic[j1, i1] * fa) * fb
    al = s[:, 3] * float(d.get("opacity", 0.95))
    kind = d.get("kind", "paint")
    if kind == "engrave":
        hgt[m] -= al * 0.3
        rgh[m] += 0.1 * al
        col[m] *= (1 - 0.35 * al)[:, None]
        return
    ink = colour(d["color"]) if d.get("color") else px.lin(np.clip(s[:, :3], 0, 1))
    col[m] = mix(col[m], np.broadcast_to(ink, (len(m), 3)).astype(F), al)
    met[m] *= 1 - (al > 0.5)
    rgh[m] = mix(rgh[m], float(d.get("rough", 0.45 if kind == "paint" else 0.35)), al)
    hgt[m] += (0.02 if kind == "paint" else 0.1) * al


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--spec")
    ap.add_argument("--out", default=None)
    ap.add_argument("--name", default=None)
    ap.add_argument("--explain", action="store_true", help="print the resolved recipe per part and stop")
    ap.add_argument("--height", action="store_true", help="also write T_<Name>_Height")
    ap.add_argument("--list", action="store_true", help="print materials and states")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    a = ap.parse_args(argv)
    try:
        if a.list:
            r = {"materials": {k: {"color": v["color"], "rough": v["rough"]} for k, v in LIB["materials"].items()}, "states": LIB["states"], "sheen": LIB["sheen"], "scans": LIB["scans"]}
        elif not a.spec or not (a.out or a.explain):
            raise ValueError("give --spec and --out (or --list)")
        else:
            r = author(a.spec, a.out, a.name, a.explain, a.height)
    except (ValueError, KeyError, OSError) as e:
        r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    print("@@JSON@@" + json.dumps(r, separators=(",", ":")))
    sys.exit(0 if r.get("ok", True) else 1)
