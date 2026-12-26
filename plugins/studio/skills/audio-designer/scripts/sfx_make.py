"""Make game sound effects from a recipe: layers of physical models, noise, grains, tones and recordings, then room, master and variants.

  python sfx_make.py recipes.json --only SFX_Impact_Crate[,NAME2] --out DIR [--clips CLIP_DIR] [--takes 6] [--picture]
  python sfx_make.py recipes.json --list            names in the file
  python sfx_make.py --help-gen modal               what a generator understands

Only the named sounds are built. Same recipe, seed and version = the same bytes. Each sound gets NAME_01.wav ... (48 kHz, 24 bit) and a line in
DIR/manifest.json (recipe, hashes, sources, loudness, state). A sound whose state is "approved" is not written over without --replace NAME.
Exit code: 0 written, 1 error in the recipe, 2 written but a sound misses its target (the reason is in "notes").
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aud as A  # noqa: E402
import audio_check as C  # noqa: E402
import sfx_learn as L  # noqa: E402

VERSION = 2
PRINTS = {}
CLIPS = {"dir": ""}
SR = A.SR
AIR = 343.0

# density, stiffness (Pa), Poisson, inner loss
MAT = {
    "steel": (7850, 2.0e11, .29, .0007), "iron": (7200, 1.1e11, .26, .006), "aluminium": (2700, 7.0e10, .33, .0012), "brass": (8500, 1.0e11, .34, .0009),
    "copper": (8960, 1.2e11, .34, .002), "lead": (11340, 1.6e10, .44, .02), "gold": (19300, 7.8e10, .42, .002), "glass": (2500, 7.0e10, .22, .0014),
    "ceramic": (2400, 6.5e10, .20, .0022), "stone": (2700, 5.0e10, .20, .004), "concrete": (2400, 3.0e10, .20, .010), "ice": (917, 9.0e9, .33, .010),
    "hardwood": (720, 1.2e10, .35, .019), "softwood": (480, 9.0e9, .35, .020), "plywood": (680, 6.0e9, .30, .028), "bone": (1900, 1.8e10, .30, .030),
    "plastic": (1050, 2.3e9, .37, .065), "card": (700, 2.0e9, .30, .100), "leather": (900, 2.0e8, .40, .15), "rubber": (1100, 2.0e7, .48, .25),
}
# the noise of the blow itself: dB against the ringing at the first moment, then its colour at 5 and 10 kHz (measured on real objects, sfx-recipes.md)
CRACK = {"steel": (3, -10, -24), "iron": (4, -10, -24), "aluminium": (3, -10, -24), "brass": (3, -10, -24), "copper": (3, -10, -24), "lead": (6, -14, -30), "gold": (3, -10, -24), "glass": (4, -15, -30),
         "ceramic": (3, -10, -28), "stone": (6, -14, -27), "concrete": (8, -14, -28), "ice": (5, -12, -26), "hardwood": (8, -13, -32), "softwood": (9, -14, -34), "plywood": (8, -13, -32), "bone": (6, -12, -28),
         "plastic": (5, -8, -25), "card": (10, -4, -22), "leather": (10, -12, -30), "rubber": (8, -14, -34)}
# contact time in ms of the thing that strikes
TIP = {"needle": .05, "metal": .12, "stone": .25, "hard": .3, "plastic": .5, "wood": .7, "leather": 1.6, "rubber": 2.5, "soft": 4.0, "flesh": 7.0, "felt": 5.0}
# class -> metric, target LUFS, longest useful length s, high-pass Hz, channels, takes
CLASS = {
    "ui": ("M", -24, 0.5, 120, 1, 1), "impact": ("M", -18, 2.5, 35, 1, 6), "footstep": ("M", -27, 0.6, 50, 1, 8), "foley": ("M", -28, 1.5, 70, 1, 6), "weapon": ("M", -14, 3.0, 30, 1, 6),
    "explosion": ("M", -11, 6.0, 22, 2, 4), "whoosh": ("M", -22, 1.2, 60, 1, 6), "creature": ("M", -18, 3.0, 45, 1, 6), "magic": ("M", -19, 4.0, 40, 2, 3), "mechanism": ("M", -22, 4.0, 45, 1, 4),
    "pickup": ("M", -21, 1.5, 120, 1, 3), "reward": ("M", -17, 6.0, 60, 2, 1), "ambience": ("I", -32, 600, 30, 2, 1), "loop": ("I", -26, 60, 35, 1, 1), "stinger": ("M", -16, 10, 30, 2, 2),
}


def pick(rng, v, spread=0.0):
    """A number, or [lo, hi] drawn evenly on a log scale; spread adds a share of chance."""
    if isinstance(v, (list, tuple)):
        lo, hi = float(v[0]), float(v[1])
        v = math.exp(rng.uniform(math.log(lo), math.log(hi))) if lo > 0 and hi > 0 else rng.uniform(lo, hi)
    return float(v) * (1 + spread * rng.uniform(-1, 1))


# ---------------------------------------------------------------- physical objects
def object_modes(o, rng, top=18000, most=140):
    """Frequencies, strength for one strike, and ring times of a real object given by material and size in metres."""
    rho, E, nu, loss = MAT[o["material"]]
    s = [float(v) for v in (o["size"] if isinstance(o["size"], (list, tuple)) else [o["size"]])]
    t = float(o.get("wall", 0.003))
    shape = o.get("shape", "plate")
    at = o.get("at_point", [0.31, 0.38])
    at = [float(np.clip(v + rng.uniform(-.09, .09), .04, .96)) for v in at]              # nobody strikes the same spot twice
    c = math.sqrt(E / rho)
    D = E * t ** 3 / (12 * (1 - nu ** 2))
    f, w, air = [], [], []

    def plate(a, b, k=1.0):
        base = math.pi / 2 * math.sqrt(D / (rho * t))
        M, N = int(a * math.sqrt(top / base)) + 1, int(b * math.sqrt(top / base)) + 1
        m, n = np.meshgrid(np.arange(1, min(M, 90) + 1), np.arange(1, min(N, 90) + 1))
        q = base * ((m / a) ** 2 + (n / b) ** 2)
        g = k * np.sin(m * math.pi * at[0]) * np.sin(n * math.pi * at[1])
        ok = q < top
        f.append(q[ok])
        w.append(g[ok])

    if shape in ("plate", "panel", "sheet"):
        plate(s[0], s[1] if len(s) > 1 else s[0])
    elif shape == "box":
        a, b, h = (s + s[-1:] * 2)[:3]
        plate(a, b)
        plate(a, h, .7)
        plate(b, h, .5)
        air = [(AIR / 2 * math.sqrt((i / a) ** 2 + (j / b) ** 2 + (k / h) ** 2), 1 / (1 + i + j + k)) for i in range(4) for j in range(4) for k in range(3) if i + j + k]
    elif shape == "bar":
        L = s[0]
        i = np.array([4.730, 7.853, 10.996, 14.137, 17.279, 20.420, 23.562, 26.704])
        f.append(i ** 2 / (2 * math.pi * L ** 2) * c * t / math.sqrt(12))
        w.append(np.cos(i * at[0]) + .4)
    elif shape in ("pipe", "tube"):
        L, R = s[0], s[1] / 2
        i = np.array([4.730, 7.853, 10.996, 14.137, 17.279, 20.420, 23.562, 26.704])
        f.append(i ** 2 / (2 * math.pi * L ** 2) * c * math.sqrt(R ** 2 + (R - t) ** 2) / 2)
        w.append(np.cos(i * at[0]) + .4)
        k0 = c * t / (R ** 2 * math.sqrt(12 * (1 - nu ** 2))) / (2 * math.pi)
        n = np.arange(2, max(4, min(60, int(math.sqrt(top / k0)) + 1)))
        ring = n * (n ** 2 - 1) / np.sqrt(n ** 2 + 1) * k0
        for j in range(6):                                                                 # each ring mode with its long waves
            f.append(np.sqrt(ring ** 2 + (j * c / (2 * L) * R * math.pi / L) ** 2))
            w.append(.6 * math.cos(j * math.pi * at[0]) * np.cos(n * at[1] * 6.28) / n ** .5)
        air = [(AIR * k / (2 * L), .5 / k) for k in range(1, 9)]
    elif shape in ("cup", "bottle", "bell", "barrel"):
        R, h = s[0] / 2, s[1] if len(s) > 1 else s[0]
        k0 = c * t / (R ** 2 * math.sqrt(12 * (1 - nu ** 2))) / (2 * math.pi)
        n = np.arange(2, max(5, min(80, int(math.sqrt(top / k0)) + 1)))                     # a thin wide shell has very many
        ring = n * (n ** 2 - 1) / np.sqrt(n ** 2 + 1) * k0
        for j in range(5):
            q = ring * math.sqrt(1 + (j * R / h) ** 2 * 1.5)
            for d in (-.0016, .0016):                                                      # nothing is perfectly round: pairs that beat
                f.append(q * (1 + d))
                w.append(np.cos(j * math.pi * at[1]) * np.cos(n * at[0] * 6.28 + d * 900) / (n - 1) ** .35)
        if shape == "bottle":
            air = [(AIR / (2 * math.pi) * math.sqrt(.00035 / (math.pi * R ** 2 * h * .8 * .09)), 1.0)]
        elif shape == "barrel":
            air = [(AIR * k / (2 * h), .8 / k) for k in range(1, 5)] + [(1.84 * AIR / (2 * math.pi * R), .6)]
    elif shape in ("disc", "coin", "lid"):
        lam = np.array([5.253, 9.084, 12.23, 20.52, 21.6, 33.1, 35.25, 38.55, 46.8, 52.9, 60.7, 69.7, 84.6, 90.8])
        f.append(lam / (2 * math.pi * (s[0] / 2) ** 2) * math.sqrt(D / (rho * t)))
        w.append(np.cos(np.arange(len(lam)) * 1.7 * at[0]) * .8 + .3)
    elif shape == "block":
        a, b, h = (s + s[-1:] * 2)[:3]
        f.append(np.array([c * .9 / (2 * v) * k for v in (a, b, h) for k in (1, 2, 3)]))
        w.append(np.array([1 / k for v in (a, b, h) for k in (1, 2, 3)]))
        loss *= 2.5
    else:
        raise ValueError(f"unknown shape {shape}: plate, box, bar, pipe, cup, bottle, bell, barrel, disc, coin, lid, block")
    f, w = np.concatenate(f), np.concatenate(w)
    ok = (f > 18) & (f < top)
    f, w = f[ok], w[ok]
    if len(f) > most:                                                                      # all low ones, a fair draw of the rest
        i = np.argsort(f)
        rest = np.sort(rng.choice(i[most // 2:], most - most // 2, replace=False))
        w = w * 1.0
        w[rest] *= math.sqrt((len(f) - most // 2) / (most - most // 2))
        i = np.concatenate([i[:most // 2], rest])
        f, w = f[i], w[i]
    area = rho * t                                                                          # kg per square metre
    fc = AIR ** 2 / (2 * math.pi) * math.sqrt(area / D) if shape != "block" else 100
    rad = np.minimum(1, (f / fc) ** 2) + .02
    held = float(o.get("held", .5))                                                        # 0 hangs free, .5 stands or lies, 1 clamped or in the hand
    eta = loss + 415 * rad / (2 * math.pi * f * area) + held ** 2 * 1.5 * 2.2 / f * 10
    ring = 2.2 / (f * eta)
    w = w * np.sqrt(rad)
    if len(air):
        fa = np.array([v[0] for v in air])
        ok = fa < 4000
        f = np.concatenate([f, fa[ok]])
        w = np.concatenate([w, np.array([v[1] for v in air])[ok] * float(o.get("hollow", .5)) * np.abs(w).max()])
        ring = np.concatenate([ring, np.full(ok.sum(), .065)])
    return f, w, ring


def crack(m, T, name, rng):
    """The broadband part of a blow: noise in five bands that dies in 30-70 ms, dull when the contact is soft. Power 1 at the first moment."""
    lv, d5, d10 = CRACK[name]
    m = min(m, int(.09 * SR))
    y, t, tot = np.zeros(m), np.arange(m) / SR, 0
    for lo, hi, dB, ring in ((60, 450, -7, .070), (450, 1800, 0, .066), (1800, 4000, d5 * .35, .055), (4000, 7500, d5, .042), (7500, 15000, d10, .032)):
        g = A.undb(dB) / math.sqrt(1 + (math.sqrt(lo * hi) * T / .59) ** 4)
        y += A.noise(m, rng, 0, lo, hi) * g * np.exp(-6.9 * t / ring)
        tot += g * g
    return y * min(1, 1 / math.sqrt(tot)), lv


def print_of(o):
    """The measured object a layer names with "like"."""
    b = os.path.expandvars(o.get("book", L.BOOK))
    if b not in PRINTS:
        PRINTS[b] = json.load(open(b, encoding="utf-8")) if os.path.exists(b) else {}
    if o["like"] not in PRINTS[b]:
        raise ValueError(f"no print '{o['like']}': {', '.join(sorted(PRINTS[b]))}. Take one with sfx_learn.py")
    return PRINTS[b][o["like"]]


def gen_modal(n, o, rng, wrap):
    """Struck object. Best: like NAME = a print of a real one (sfx_learn.py --list) with size (1 = as recorded, 1.3 = larger and lower), damp (ring x), tones and grit (parts x), vary 0-1.
    Else by theory: material, shape (plate box bar pipe cup bottle bell barrel disc coin lid block), size [m], wall m, tip (needle metal stone hard plastic
    wood leather rubber soft felt flesh, or ms), at_point [0-1, 0-1], held 0-1 (.5 stands on something, 0 hangs, 1 in the hand), hollow 0-1, force 0-1 (weaker is duller),
    bounce {drop m, e 0-1, most, slap s = the other end comes down so much later}, grit 0-2 (noise of the blow, 1 = as real), chatter 0-1 (tiny second contacts)."""
    p = print_of(o) if o.get("like") else None
    f, w, ring = object_modes(o, rng) if not p else (None,) * 3
    tau = o.get("tip", "hard")
    tau = (TIP[tau] if isinstance(tau, str) else float(tau)) / 1000
    hits = [(0.0, float(o.get("force", 1.0)))]
    if o.get("bounce"):
        b = o["bounce"]
        v, e, t = math.sqrt(2 * 9.81 * float(b.get("drop", .3))), float(b.get("e", .45)), 0.0
        for k in range(int(b.get("most", 9))):
            v *= e * rng.uniform(.75, 1.1)
            t += 2 * v / 9.81
            g = v / math.sqrt(2 * 9.81 * float(b.get("drop", .3)))
            if g < .012:
                break
            hits.append((t, g))
        if b.get("slap"):                                                                  # long things land on one end, then the other
            for t, g in list(hits)[:5]:
                d = float(b["slap"]) * rng.uniform(.7, 1.3) * max(g, .15) ** .5
                hits += [(t + d, g * rng.uniform(.6, 1.0)), (t + d * rng.uniform(1.7, 2.3), g * rng.uniform(.15, .4))]
    ch = float(o.get("chatter", 0 if p else .4 if tau < .0012 else .15))
    for t, g in list(hits):                                                                # one clean contact is what gives a synthetic blow away
        for _ in range(rng.integers(2, 5) if ch else 0):
            hits.append((t + rng.uniform(.0018, .015), g * ch * A.undb(rng.uniform(-12, -2))))
    hits.sort()
    y, first = np.zeros(n), max(range(len(hits)), key=lambda k: hits[k][1])
    for k, (t, g) in enumerate(hits):
        if p:
            i = int(t * SR)
            if i >= n and not wrap:
                break
            m = min(n if wrap else n - i, int((max(p["ms"] or [100]) / 1000 * float(o.get("damp", 1)) * 1.2 + .9) * SR))
            A.lay(y, i, L.play(p, m, rng, float(np.ravel(o.get("size", 1))[0]), float(o.get("vary", .7)), float(o.get("damp", 1)), g, float(o.get("grit", 1)), float(o.get("tones", 1))), wrap)
            continue
        T = tau * max(g, .02) ** -.2 * rng.uniform(.85, 1.15)                              # a weaker blow touches longer
        F = 1 / np.sqrt(1 + (f * T / .59) ** 4)
        a = w * F * g * A.undb(rng.normal(0, 2.2 if k == first else 3.2, len(w)))
        i = int(t * SR)
        if i >= n and not wrap:
            break
        m = n if wrap else n - i
        r = A.modes(m, f, a, ring, phase=rng.uniform(-math.pi, math.pi, len(f)) if len(f) > 6 else rng.uniform(-.4, .4, len(f)), bend=float(o.get("bend", 0)) * g)
        k_ = min(m, max(2, int(T * SR)))
        r[:k_] *= .5 - .5 * np.cos(math.pi * np.arange(k_) / k_)
        grit = float(o.get("grit", 1.0))
        if grit:
            z, lv = crack(m, T, o["material"], rng)
            z[:k_] *= .5 - .5 * np.cos(math.pi * np.arange(k_) / k_)
            r[:len(z)] += z * grit * (A.undb(lv) * math.sqrt((a ** 2).sum() / 2) if len(a) else g)      # a pebble rings above hearing: only its knock is left
        A.lay(y, i, r, wrap)
    return y


def gen_noise(n, o, rng, wrap):
    """Coloured noise. slope dB/octave (0 white, -3 pink, -6 brown), band [lo, hi] Hz, env [[s, 0-1], ...], sweep [[s, Hz], ...] with q, flutter {hz [lo, hi], db}, wide true = stereo."""
    ch = 2 if o.get("wide") else 1
    lo, hi = o.get("band", [20, 20000])
    x = A.two(A.noise(n, rng, float(o.get("slope", -3)), pick(rng, lo), pick(rng, hi), ch=ch))
    if o.get("sweep"):
        f0, q = A.curve([[a, math.log(b * rng.uniform(.94, 1.06))] for a, b in o["sweep"]], n), float(o.get("q", 1.2))
        x = A.moving(x, lambda t, f: 1 / np.sqrt(1 + (q * (np.maximum(f, 1) / np.exp(np.interp(t, np.arange(n) / SR, f0)) - np.exp(np.interp(t, np.arange(n) / SR, f0)) / np.maximum(f, 1))) ** 2))
    if o.get("flutter"):
        k = o["flutter"]
        a, b = k.get("hz", [.3, 4])
        m = A.noise(n, rng, -1.5, a, b)
        x = x * A.undb(np.clip(m, -2.5, 2.5) * float(k.get("db", 4)))[:, None]
    if o.get("env"):
        x = x * A.curve(o["env"], n, power=float(o.get("bend", 1.6)))[:, None]
    elif o.get("decay"):
        x = x * A.pulse(n, float(o.get("attack", .001)), pick(rng, o["decay"], .12), hold=float(o.get("hold", 0)))[:, None]
    return x[:, 0] if ch == 1 else x


def gen_grains(n, o, rng, wrap):
    """Cloud of small events: gravel, debris, sparks, rain, fire, shards, coins. rate per second (number or [[s, rate], ...]), hz [lo, hi], ms [lo, hi], grain_db [lo, hi],
    kind noise | ping | object (then an "object" like modal) | clip (then "id": hits of free recordings as in sample, "speed" [.93, 1.08] = pitch of each piece: a pour of coins, falling stones),
    tilt -1..1 (more low or high ones), first true = one grain at 0, wide 0-1."""
    dur = n / SR
    r = o.get("rate", 40)
    if isinstance(r, list):
        g = A.curve(r, max(2, int(dur * 200)), 200)
    else:
        g = np.full(max(2, int(dur * 200)), float(r))
    c = np.concatenate([[0], np.cumsum(g / 200)])
    k = rng.poisson(c[-1])
    at = np.interp(np.sort(rng.uniform(0, c[-1], k)), c, np.arange(len(c)) / 200)
    if o.get("first"):
        at = np.concatenate([[0.0], at])
    (f1, f2), (m1, m2), (d1, d2) = o.get("hz", [800, 6000]), o.get("ms", [2, 14]), o.get("grain_db", [-26, 0])
    y = np.zeros((n, 2 if o.get("wide") else 1))
    pool = []
    if o.get("kind") == "object":
        q = o["object"]
        for i in range(12):
            z = dict(q)
            z["size"] = [v * pick(rng, q.get("vary_size", [.8, 1.25] if q.get("like") else [.6, 1.5])) for v in np.ravel(q.get("size", 1)).tolist()]
            pool.append(gen_modal(int(SR * float(q.get("length", .25))), z, rng, False))
    if o.get("kind") == "clip":
        a, b = o.get("speed", [.93, 1.08])
        for x, sr, noise in clip_hits(np.ravel(o["id"]).tolist()):
            x = quiet_room(A.two(x), noise, sr) if noise else A.two(x)
            x = A.eq(x.mean(1) if x.shape[1] == 2 else x[:, 0], [["hp4", 60]], sr)
            pool += [A.fade(A.resample(x, round(sr * q), SR), .001, min(.05, len(x) / sr * .3)) for q in (a, math.sqrt(a * b), b)]
    pool = [p / (np.abs(p).max() + 1e-9) for p in pool]
    tilt, last = float(o.get("tilt", 0)), -1
    for t in at:
        u = rng.uniform() ** (2.0 ** -tilt)
        f = f1 * (f2 / f1) ** u
        lv = A.undb(d1 + (d2 - d1) * rng.beta(1.2, 3.0))                                    # many quiet ones, few loud
        ln = math.exp(rng.uniform(math.log(m1), math.log(m2))) / 1000
        if pool:
            j = int(rng.integers(len(pool)))
            last = j = (j + 1) % len(pool) if j == last else j                                 # never the same piece twice in a row
            z = pool[j]
        else:
            m = max(24, int(SR * ln * 1.3))
            e = np.exp(-6.9 * np.arange(m) / (ln * SR)) * np.minimum(1, np.arange(m) / (SR * .00025 + 1))
            z = np.sin(2 * math.pi * f / SR * np.arange(m) + rng.uniform(0, 6.28)) * e
            if o.get("kind", "noise") == "noise":
                z = z * .5 + np.convolve(rng.standard_normal(m), np.hanning(max(3, int(SR / f / 2))), "same") * e * .5 / math.sqrt(max(3, int(SR / f / 2)) * .375)
        i = int(t * SR)
        p = rng.uniform(-1, 1) * float(o.get("wide") or 0)
        gl = [math.sqrt(.5 - p / 2) * 1.414, math.sqrt(.5 + p / 2) * 1.414] if y.shape[1] == 2 else [1.0]
        for ch, q in enumerate(gl):
            A.lay(y[:, ch], i, z * lv * q, wrap)
    return y[:, 0] if y.shape[1] == 1 else y


WAVES = {"sine": lambda k: (k == 1) * 1.0, "triangle": lambda k: (k % 2) / k ** 2.0, "square": lambda k: (k % 2) / k, "saw": lambda k: 1 / k, "soft": lambda k: 1 / k ** 1.7, "organ": lambda k: np.isin(k, [1, 2, 3, 4, 6, 8]) / k ** .7,
         "glass": lambda k: np.isin(k, [1, 4, 10]) / k ** .9, "hollow": lambda k: (k % 2) / k ** 1.4}


def gen_tone(n, o, rng, wrap):
    """Pitched sound. note or hz, wave (sine triangle square saw soft organ hollow), glide [[s, semitones], ...], env [a, d, sustain 0-1, r] s or points, fm {ratio, index, decay},
    vib {hz, cents}, partials [[ratio, dB, decay s], ...], detune cents, voices."""
    f = A.hz(o["note"]) if "note" in o else pick(rng, o.get("hz", 440))
    t = np.arange(n) / SR
    st = A.curve(o["glide"], n) if o.get("glide") else np.zeros(n)
    if o.get("vib"):
        v = o["vib"]
        st = st + float(v.get("cents", 15)) / 100 * np.sin(2 * math.pi * float(v.get("hz", 5.5)) * t) * np.clip((t - float(v.get("after", .15))) / .2, 0, 1)
    y = np.zeros(n)
    voices, det = int(o.get("voices", 1)), float(o.get("detune", 0))
    for v in range(voices):
        cents = det * ((v / (voices - 1) * 2 - 1) if voices > 1 else 0)
        fr = f * 2 ** ((st + cents / 100) / 12)
        if wrap:
            fr = fr * round(fr.mean() * n / SR) / (fr.mean() * n / SR)                       # whole periods in the loop
        ph = 2 * math.pi * (np.cumsum(fr) - fr[0]) / SR + (rng.uniform(0, 6.28) if voices > 1 else 0)
        if o.get("partials"):
            for ratio, d, ring in o["partials"]:
                if fr.max() * ratio < 20000:
                    y += A.undb(d) * np.sin(ph * ratio) * np.exp(-6.9 * t / ring)
        elif o.get("fm"):
            q = o["fm"]
            y += np.sin(ph + float(q.get("index", 2)) * np.exp(-6.9 * t / float(q.get("decay", .3))) * np.sin(ph * float(q.get("ratio", 2))))
        else:
            for k in range(1, 200):
                a = float(WAVES[o.get("wave", "sine")](np.array(k)))
                if k * fr.min() > 18000:
                    break
                if a > 1e-4:
                    y += a * np.sin(ph * k) * (np.clip((19000 - fr * k) / 1000, 0, 1) if fr.max() * k > 18000 else 1)
    e = o.get("env", [.004, .12, .0, .05])
    if isinstance(e[0], (list, tuple)):
        return y * A.curve(e, n, power=float(o.get("bend", 1.8)))
    a, d, s, r = [float(v) for v in e]
    if wrap and s:
        return y
    end = float(o.get("hold", n / SR - r))
    up = np.clip(t / max(a, 1 / SR), 0, 1)
    body = s + (1 - s) * np.exp(-5 * np.maximum(t - a, 0) / max(d, 1e-3))
    return y * (.5 - .5 * np.cos(math.pi * up)) * body * np.exp(-6.9 * np.maximum(t - end, 0) / max(r, 1e-3))


def gen_drop(n, o, rng, wrap):
    """Punch or sub: a sine that falls. from Hz, to Hz, fall s, decay s, drive dB."""
    t = np.arange(n) / SR
    a, b = pick(rng, o.get("from", 160), .05), pick(rng, o.get("to", 48), .04)
    f = b + (a - b) * np.exp(-5 * t / float(o.get("fall", .06)))
    y = np.sin(2 * math.pi * np.cumsum(f) / SR) * A.pulse(n, float(o.get("attack", .002)), pick(rng, o.get("decay", .35), .08))
    return A.drive(y, float(o["drive"]), "tube") if o.get("drive") else y


def gen_friction(n, o, rng, wrap):
    """Stick and slip: creak, squeak, groan, scrape. rate slips per second (number or [[s, rate], ...]): 15-60 single cracks, 80-250 groan, 300-700 the singing creak of a door
    or hinge, 800-1500 squeal; it must never stand still. rough 0-1 or points (0.02-0.1 = a clear tone, 0.6 = stone on stone; a real creak jumps between both), env points, body = an object like modal, sing [Hz, ...] = resonances of the hinge with bright 0-1,
    warp 0-.4 = every take runs through the points at its own speed and pitch."""
    r, rough, env, d = o.get("rate", 40), o.get("rough", .15), o.get("env"), n / SR
    if o.get("warp") and o.get("_take"):                                                   # the hand moves differently every time: same path, other speed and pitch
        w, a = float(o["warp"]), np.linspace(0, d, max(4, int(d / .18)))
        b = np.r_[0, np.cumsum(np.exp(rng.normal(0, w, len(a) - 1)))]
        b *= d / b[-1]
        bent = np.convolve(np.pad(rng.normal(0, w * .7, len(a)), 1, "edge"), [.25, .5, .25], "valid")
        move = lambda q, k=0: [[float(np.interp(t, a, b)), v * math.exp(k * float(np.interp(t, a, bent)))] for t, v in q] if isinstance(q, list) else q
        r, rough, env = move(r, 1), move(rough), move(env)
    rc = A.curve(rough, n) if isinstance(rough, list) else np.full(n, float(rough))
    rough = float(rc.mean())
    g = np.exp(A.curve([[t, math.log(v)] for t, v in r], n)) if isinstance(r, list) else np.full(n, float(r))
    k = np.arange(0, d + .06, .05)
    g = g * np.exp(np.interp(np.arange(n) / SR, k, np.convolve(rng.normal(0, .02 + .11 * rough, len(k)), [.25, .5, .25], "same")))
    if wrap:
        g = g * round(g.sum() / SR) / (g.sum() / SR)
    ph = np.cumsum(g) / SR
    k = np.arange(1, int(ph[-1] + 1e-6) + 1)
    rk = rc[np.clip(np.interp(k, ph, np.arange(n)), 0, n - 1).astype(int)]
    at = np.clip(np.interp(k + rng.normal(0, 1, len(k)) * (.006 + .24 * rk), ph, np.arange(n)), 0, n - 2)
    amp = A.undb(rng.normal(0, 1, len(k)) * (.6 + 5 * rk))
    amp[::2] *= 1 - .35 * np.minimum(1, rk[::2] * 3)                                       # every second slip weaker: the hoarse undertone
    amp *= np.sqrt(40 / np.maximum(g[at.astype(int)], 8)) ** .5
    x, i, q = np.zeros(n), at.astype(int), at - at.astype(int)
    np.add.at(x, i, amp * (1 - q))
    np.add.at(x, i + 1, amp * q)
    e = np.exp(-6.9 * np.arange(int(.003 * SR)) / (.0013 * SR))
    x = A.convolve(x, e - e.mean(), loop=wrap, full=False) + A.noise(n, rng, -2, 400, 9000) * (.004 + rc * .03) * np.abs(x).max() * np.sqrt(g / g.mean())
    b = dict(o.get("body", {"material": "hardwood", "shape": "plate", "size": [.9, .4], "wall": .03}))
    if b.get("like"):
        h = L.play(print_of(b), int(.35 * SR), rng, float(np.ravel(b.get("size", 1))[0]), 0, float(b.get("damp", 1)))
    else:
        f, w, ring = object_modes(b, rng)
        tau = TIP.get(b.get("tip", "metal"), .2) / 1000
        h = A.modes(int(min(.6, ring.max() * 1.2) * SR), f, w / np.sqrt(1 + (f * tau / .59) ** 4), np.minimum(ring, .25))
    y = A.convolve(x, h, loop=wrap, full=False)
    if o.get("sing"):
        t = np.arange(int(.05 * SR)) / SR
        z = A.convolve(x, sum(np.sin(2 * math.pi * v * rng.uniform(.96, 1.04) * t) * np.exp(-6.9 * t * v / (2.2 * 14)) for v in o["sing"]), loop=wrap, full=False)
        x = A.eq(x, [["hp", 1800]], loop=wrap)
        y = y / (np.abs(y).max() + 1e-9) * .5 + z / (np.abs(z).max() + 1e-9) + x / (np.abs(x).max() + 1e-9) * float(o.get("bright", .35))
    if env:
        y = y * A.curve(env, n)
    return y


def gen_whoosh(n, o, rng, wrap):
    """Something that cuts the air. speed m/s at the fastest, width m (stick .02, sword .006, arm .09, board .3), peak s, rise s, fall s, tone 0-1 (whistle), pass true = goes by from left to right."""
    t = np.arange(n) / SR
    pk = float(o.get("peak", .18)) * rng.uniform(.93, 1.07)
    up, dn = float(o.get("rise", .11)), float(o.get("fall", .16))
    v = np.where(t < pk, np.exp(-((t - pk) / up) ** 2), np.exp(-((t - pk) / dn) ** 2)) * float(o.get("speed", 22)) * rng.uniform(.92, 1.08) + .05
    f0 = np.clip(.2 * v / float(o.get("width", .03)), 60, 9000)
    x = A.noise(n, rng, -1, 40, 16000)
    q = .8 + 9 * float(o.get("tone", .1))
    x = A.moving(x, lambda s, f: 1 / np.sqrt(1 + (q * (np.maximum(f, 1) / np.interp(s, t, f0) - np.interp(s, t, f0) / np.maximum(f, 1))) ** 2), size=512)
    y = x * (v / v.max()) ** 2.6
    return A.pan(y, np.clip((t - pk) / (up + dn) * 1.6, -1, 1) * .8) if o.get("pass") else y


def gen_water(n, o, rng, wrap):
    """Bubbles in water: drip, pour, splash, boil. rate bubbles per second (number or points), radius_mm [lo, hi] (1-10), rise 0-.3, first true."""
    r = o.get("rate", 1)
    g = A.curve(r, max(2, int(n / SR * 200)), 200) if isinstance(r, list) else np.full(max(2, int(n / SR * 200)), float(r))
    c = np.concatenate([[0], np.cumsum(g / 200)])
    at = np.interp(np.sort(rng.uniform(0, c[-1], rng.poisson(c[-1]))), c, np.arange(len(c)) / 200)
    if o.get("first") or not len(at):
        at = np.concatenate([[.004], at])
    lo, hi = o.get("radius_mm", [1.5, 7])
    y = np.zeros(n)
    for t in at:
        R = lo * (hi / lo) ** (rng.uniform() ** 1.6) / 1000
        f, d = 3.26 / R, .13 / R + .0072 * R ** -1.5
        m = min(int(SR * 7 / d) + 8, n)
        s = np.arange(m) / SR
        z = np.sin(2 * math.pi * f * (s + float(o.get("rise", .1)) * d * s ** 2 / 2)) * np.exp(-d * s) * (R * 1000 / hi) ** 1.2 * rng.uniform(.3, 1) * np.minimum(1, s / .0006)
        A.lay(y, int(t * SR), z, wrap)
    return y


def gen_blast(n, o, rng, wrap):
    """Explosion or discharge: pressure wave, roar that darkens, slap echoes. size 0.1 (firecracker) - 10 (building), dist m, roar s, echoes."""
    size, dist = float(o.get("size", 1)), float(o.get("dist", 10))
    t = np.arange(n) / SR
    tp = .0025 * size ** .45 * (1 + dist / 60)
    wave = (1 - t / tp) * np.exp(-1.1 * t / tp) * (t < tp * 6)
    top, roar = 11000 / (1 + dist / 25), float(o.get("roar", .9 * size ** .35))
    x = A.noise(n, rng, -2.5, 22, 16000)
    fall = np.log(top) + (np.log(110) - np.log(top)) * (1 - np.exp(-3.2 * t / roar))
    x = A.moving(x, lambda s, f: 1 / np.sqrt(1 + (f / np.exp(np.interp(s, t, fall))) ** 4))
    lump = A.undb(np.clip(A.noise(n, rng, -1, 3, 22), -2.2, 2.2) * 2.4)
    y = wave * 1.1 + x * A.pulse(n, .003 * size ** .4, roar * 1.6) * lump * .55
    for k in range(int(o.get("echoes", 3))):
        d = int(SR * rng.uniform(.06, .16) * (k + 1) * size ** .2)
        if d < n:
            y[d:] += A.eq(y[:n - d], [("lp", 2600 / (k + 1))]) * .32 * .6 ** k
    return y


def gen_hum(n, o, rng, wrap):
    """Mains, transformer, motor: a harmonic row. hz, harmonics [dB, ...], drift cents, buzz 0-1, rotor {hz, depth 0-1}."""
    f, t = float(o.get("hz", 50)), np.arange(n) / SR
    if wrap:
        f = round(f * n / SR) * SR / n
    dr = np.cumsum(A.noise(n, rng, -6, .1, 1.5)) / SR * float(o.get("drift", 6)) / 100 * .7 if o.get("drift", 6) and not wrap else 0
    y = np.zeros(n)
    for k, d in enumerate(o.get("harmonics", [-8, 0, -14, -5, -20, -9, -26, -15, -30, -20, -34, -26])):
        y += A.undb(d) * np.sin(2 * math.pi * f * (k + 1) * (t + dr) + rng.uniform(0, 6.28))
    if o.get("buzz"):
        s = np.abs(np.sin(math.pi * f * 2 * t)) ** 12
        y += A.eq(A.noise(n, rng, 0, 900, 9000) * s, [("hp", 700)], loop=wrap) * float(o["buzz"]) * 1.4
    if o.get("rotor"):
        q = o["rotor"]
        r = float(q.get("hz", 7))
        r = round(r * n / SR) * SR / n if wrap else r
        y *= 1 - float(q.get("depth", .3)) * (.5 + .5 * np.sin(2 * math.pi * r * t))
    return y


def gen_voice(n, o, rng, wrap):
    """Throat of a creature: a rough glottis through a vocal tract. hz (or [[s, Hz], ...]), size 0.5 (small) - 3 (huge), rough 0-1, breath 0-1, vowel a e i o u or points [[s, vowel], ...], env points. Placeholder quality."""
    t = np.arange(n) / SR
    f = A.curve(o["hz"], n) if isinstance(o.get("hz"), list) else np.full(n, float(o.get("hz", 90)))
    rough = float(o.get("rough", .5))
    f = f * np.exp(np.clip(A.noise(n, rng, -4, 2, 30), -2, 2) * .05 * (1 + 2 * rough))
    ph = np.cumsum(f) / SR
    src = (1 - 2 * np.abs((ph % 1) * 1.6 - .5)).clip(0) ** 2 + rough * .7 * (1 - 2 * np.abs((ph / 2 % 1) * 1.4 - .5)).clip(0) ** 2 + rough * .4 * (1 - 2 * np.abs((ph / 3 % 1) - .5)).clip(0) ** 3
    src = np.diff(src, prepend=0) * 60 + A.noise(n, rng, -2, 150, 9000) * float(o.get("breath", .25)) * (.4 + .6 * np.sin(math.pi * ph) ** 2) * .5
    V = {"a": (730, 1090, 2440), "e": (530, 1840, 2480), "i": (270, 2290, 3010), "o": (570, 840, 2410), "u": (300, 870, 2240)}
    v = o.get("vowel", "o")
    pts = v if isinstance(v, list) else [[0, v]]
    F = np.stack([A.curve([[q, math.log(V[w][k] / float(o.get("size", 1.4)))] for q, w in pts], n) for k in range(3)])
    y = A.moving(src, lambda s, fr: sum(g / np.sqrt(1 + (q * (np.maximum(fr, 1) / np.exp(np.interp(s, t, F[k])) - np.exp(np.interp(s, t, F[k])) / np.maximum(fr, 1))) ** 2) for k, g, q in ((0, 1, 4), (1, .6, 6), (2, .3, 7))) + .03, size=2048)
    return y * (A.curve(o["env"], n) if o.get("env") else A.pulse(n, .05, n / SR))


def clip_hits(ids):
    """[(sound, rate, room noise)] for "405112" (all good hits), "405112:3" (one hit), "405112@1.2-1.9" (a passage in seconds) or "405112@0" (the whole clip), from the folder given by --clips."""
    r, need = [], []
    for q in ids:
        m = re.fullmatch(r"(\w+?)(?::(\d+)|@([\d.]+)(?:-([\d.]+))?)?", str(q))
        if not m:
            raise ValueError(f"id '{q}': write 405112, 405112:3 or 405112@1.2-1.9")
        k, e, t0, t1 = m.groups()
        p = os.path.join(CLIPS["dir"], k + ".wav")
        if not CLIPS["dir"] or not os.path.exists(p):
            need.append(k)
            continue
        if p not in CLIPS:
            x, sr, _ = A.read(p)
            z = np.abs(A.two(x)).max(1)
            w = int(.01 * sr)
            CLIPS[p] = (x, sr, C.cuts(x, sr, 24), C.hits(x, sr), max(float(np.percentile(np.sqrt((z[:max(1, len(z) // w) * w].reshape(-1, w) ** 2).mean(1)), 8)), 1e-6))
        x, sr, at, h, noise = CLIPS[p]
        if t0 is not None:
            r.append((x[int(float(t0) * sr):int(float(t1) * sr) if t1 else len(x)], sr, noise))
            continue
        top = max(v["db"] for v in h)
        want = [int(e)] if e else [v["hit"] for v in h if "fault" not in v and v["db"] > top - 14] or [1]
        if max(want) > len(at):
            raise ValueError(f"clip {k} has {len(at)} hits, not {max(want)}: sound_fetch.py hits --to DIR {k}")
        r += [(x[at[i - 1][0]:at[i - 1][1]], sr, noise) for i in want]
    if need:
        raise ValueError(f"clips are missing in {CLIPS['dir'] or 'any folder'}: sound_fetch.py clips --to DIR {' '.join(dict.fromkeys(need))}, then --clips DIR")
    return r


def quiet_room(x, noise, sr):
    """The room noise goes down with the sound instead of standing behind it."""
    w = int(.02 * sr)
    e = np.sqrt(np.convolve((A.two(x) ** 2).max(1), np.ones(w) / w, "same"))
    g = np.clip((A.db(e + 1e-9) - A.db(noise) - 2) / 10, 0, 1)
    return (A.two(x) * np.convolve(np.pad(g, w, "edge"), np.hanning(w) / np.hanning(w).sum(), "same")[w:-w][:, None]).reshape(x.shape)


def gen_sample(n, o, rng, wrap):
    """A recording: the first choice for every real object. id = free clips fetched by sound_fetch.py: "405112:3" is the third hit of a clip, "405112" all its good hits, "405112@1.2-1.9" a passage, "405112@0" the whole clip, or a list; every take plays the next one.
    Things made of several blows (a lock, a door, a dropped bunch of keys) need the passage, not one hit.
    Or file (or a list) with source (id in the source register), licence (own cc0 licensed ai) and events true or [1, 4, 5]. Both: start s, end s, rate (speed and pitch), reverse, fade [in, out] s.
    Without start the silence before the sound is cut; the tail is faded where it sinks into the room noise."""
    k, noise = int(o.get("_take", 0)), 0
    if o.get("id"):
        ev = clip_hits(np.ravel(o["id"]).tolist())
        x, sr, noise = ev[k % len(ev)]
    else:
        files = o["file"] if isinstance(o["file"], (list, tuple)) else [o["file"]]
        ev = []
        for q in files if o.get("events") else [files[k % len(files)]]:
            x, sr, _ = A.read(os.path.expandvars(q))
            e = C.events(x, sr, 24) if o.get("events") else [x]
            ev += [(z, sr) for z in (e if o.get("events") in (True, None) else [e[i - 1] for i in o["events"]])]
        x, sr = ev[k % len(ev)]
    if not o.get("events"):
        x = x[int(float(o.get("start", 0)) * sr):int(float(o["end"]) * sr) if o.get("end") else len(x)]
        if "start" not in o:                                                              # recordings begin with room noise: go to where it starts
            e = np.sqrt(np.convolve((A.two(x) ** 2).max(1), np.ones(200) / 200, "same"))
            x = x[max(0, int(np.argmax(e > e.max() * .03)) - int(.004 * sr)):]
    if noise and not wrap:
        x = quiet_room(x, noise, sr)
    x = A.eq(x, [["hp4", 30]], sr)                                                         # wind, handling and offset below hearing
    r = pick(rng, o.get("rate", 1.0)) if k or not isinstance(o.get("rate"), (list, tuple)) else math.sqrt(o["rate"][0] * o["rate"][1])
    x = A.resample(x, round(sr * r), SR) if sr != SR or abs(r - 1) > 1e-4 else x
    if o.get("reverse"):
        x = x[::-1]
    x = A.two(A.fade(x, *(o.get("fade") or [.001, min(.08, len(x) / SR * .2)])))
    if wrap and len(x) < n:
        raise ValueError(f"the recording is {len(x) / SR:.1f} s: a loop of {n / SR:.1f} s needs a longer one")
    if wrap:                                                                               # a bed: the end is folded over the beginning
        f = min(int(float(o.get("cross", 2.0)) * SR), len(x) - n)
        if f > 32:
            u = np.sin(np.linspace(0, math.pi / 2, f))[:, None]
            x = np.concatenate([x[:f] * u + x[n:n + f] * u[::-1], x[f:n]])
    y = np.zeros((n, x.shape[1]))
    y[:min(n, len(x))] = x[:n]
    return y[:, 0] if y.shape[1] == 1 else y


GEN = {k[4:]: v for k, v in list(globals().items()) if k.startswith("gen_")}


# ---------------------------------------------------------------- effects
def effects(x, chain, rng, loop):
    for op in chain:
        k, v = op[0], op[1:]
        if k in ("hp", "lp", "bp", "hp4", "lp4", "peak", "low", "high", "notch"):
            x = A.eq(x, [[k, *v]], loop=loop)
        elif k == "drive":
            x = A.drive(x, v[0], *(v[1:] or ["soft"]))
        elif k == "comp":
            x = A.compress(x, *v)
        elif k == "shape":
            x = A.shape(x, *v)
        elif k == "room":                                          # size m, rt60 s, dB of the room against the dry sound, damping 0-1
            o = v[0]
            h = A.room(o.get("size", [6, 5, 3]), float(o.get("rt60", .5)), seed=int(o.get("seed", 3)), damp=float(o.get("damp", .5)), ch=2 if o.get("wide") else 1, predelay=float(o.get("predelay", 0)))
            h[int(float(o.get("predelay", 0)) * SR)] -= 1                 # keep only the room
            w = A.two(A.convolve(x, h[:, 0] if h.shape[1] == 1 else h, loop=loop))
            d = A.two(x)
            g = A.undb(float(o.get("db", -14))) * math.sqrt((d ** 2).sum() / max((w ** 2).sum() / w.shape[1] * d.shape[1], 1e-12))
            if not loop:
                d = np.pad(d, ((0, len(w) - len(d)), (0, 0)))
            x = d + w * g
            x = x[:, 0] if x.shape[1] == 1 else x
        elif k == "body":                                          # small box, horn or shell the sound comes out of
            f, w, ring = object_modes(v[0], rng)
            h = A.modes(int(.12 * SR), f, w, np.minimum(ring, .08))
            h[0] += np.abs(h).max() * 2
            x = A.convolve(x, h / np.abs(h).sum() * 8, loop=loop, full=False)
        elif k == "radio":
            x = A.eq(A.drive(A.eq(x, [["hp", 380], ["lp4", 3100]], loop=loop), 9, "tube"), [["hp", 350], ["lp4", 3400], ["peak", 1500, 1, 4]], loop=loop)
        elif k == "wide":
            x = A.wide(x, v[0], loop=loop)
        elif k == "gain":
            x = x * A.undb(v[0])
        elif k == "reverse":
            x = x[::-1]
        else:
            raise ValueError(f"unknown effect {k}")
    return x


def render(rec, take, notes):
    """One take, before loudness."""
    loop = bool(rec.get("loop"))
    cls = CLASS[rec["class"]]
    n = round(float(rec.get("length", 1.0)) * SR)
    vary = {"pitch": .012, "db": 1.0, "ms": 4.0, **rec.get("vary", {})}
    if take == 0:
        vary = {k: 0 for k in vary}
    stereo = int(rec.get("channels", cls[4])) == 2
    out = np.zeros((n, 2 if stereo else 1))
    who = np.random.default_rng([int(rec.get("seed", 1)), take, 999])
    pitch = 1 + vary["pitch"] * who.uniform(-1, 1)
    for i, la in enumerate(rec["layers"]):
        o = {**la, "_take": take}
        rng = np.random.default_rng([int(rec.get("seed", 1)), take, i])
        if o.get("chance") and rng.uniform() > float(o["chance"]) and take:
            continue
        if o["gen"] not in GEN:
            raise ValueError(f"unknown generator {o['gen']}: {', '.join(sorted(GEN))}")
        at = 0 if loop else max(0, float(o.get("at", 0)) + vary["ms"] / 1000 * rng.uniform(-1, 1) * (float(o.get("at", 0)) > 0))
        a = int(at * SR)
        m = n if loop else min(n - a, round(float(o["length"]) * SR)) if o.get("length") else n - a
        if m < 32:
            raise ValueError(f"layer {i} starts after the end")
        x = GEN[o["gen"]](m, o, rng, loop)
        if abs(pitch - 1) > 1e-4 and o["gen"] not in ("noise", "hum") and not loop:
            y = A.resample(x, SR, round(SR / pitch))
            x = np.zeros_like(x)
            x[:min(m, len(y))] = y[:m]
        x = effects(x, o.get("fx", []), rng, loop)
        pk = np.abs(x).max()
        if pk < 1e-9:
            notes.append(f"layer {i} ({o['gen']}) is silent")
            continue
        if loop and o["gen"] == "sample":
            pk = 4 * float(np.sqrt((A.two(x) ** 2).mean()))                               # recorded beds are balanced by loudness, not by their loudest crackle
        x = A.two(x) / pk * A.undb(float(o.get("db", 0)) + vary["db"] * rng.uniform(-1, 1))
        if stereo and x.shape[1] == 1:
            x = A.pan(x, float(o.get("pan", 0)))
        elif not stereo and x.shape[1] == 2:
            x = x.mean(1, keepdims=True)
        if len(x) + a > len(out) and not loop:
            out = np.pad(out, ((0, len(x) + a - len(out)), (0, 0)))
        if loop and o.get("at"):
            x = np.roll(x, int(float(o["at"]) * SR), 0)
        out[a:a + len(x)] += x
    rng = np.random.default_rng([int(rec.get("seed", 1)), take, 500])
    out = A.two(effects(out if out.shape[1] == 2 else out[:, 0], rec.get("bus", []), rng, loop))
    return A.eq(out, [["hp", float(rec.get("low_cut", cls[3]))]], loop=loop)


def finish(x, rec, notes):
    """Trim, fade, loudness, ceiling."""
    loop, cls = bool(rec.get("loop")), CLASS[rec["class"]]
    target, metric = float(rec.get("lufs", cls[1])), rec.get("metric", cls[0])
    if not loop:
        e = np.sqrt(np.convolve((x ** 2).max(1), np.ones(240) / 240, "same"))
        on = np.flatnonzero(e > e.max() * 10 ** (-(float(rec.get("floor", 58))) / 20))
        first = np.flatnonzero(np.abs(x).max(1) > np.abs(x).max() * .003)[0]
        x = x[max(0, first - 24):min(len(x), on[-1] + 240)]
        x = A.fade(x, .0004, min(.03, len(x) / SR * .15))
    if len(x) / SR > cls[2] * 1.1:
        notes.append(f"{len(x) / SR:.1f} s is long for the class ({cls[2]} s)")
    ceiling = float(rec.get("ceiling", -1))
    dual = 3.01 if x.shape[1] == 1 else 0                                                      # a mono file plays from both speakers
    lv = A.loudness(x)
    g = target - (lv[metric] + dual)
    over = lv["tp"] + g - ceiling
    if over > float(rec.get("limit", 1.0)):
        y = A.drive(x * A.undb(g), min(9, over * 1.2), "soft") if rec.get("saturate", True) else x * A.undb(g)
        lv2 = A.loudness(y)
        y = y * A.undb(target - (lv2[metric] + dual))
        over2 = A.true_peak(y) - ceiling
        if over2 > float(rec.get("limit", 1.0)):
            y = y * A.undb(float(rec.get("limit", 1.0)) - over2)
            notes.append(f"peaks do not allow {target:.0f} LUFS: {A.loudness(y)[metric] + dual:.1f} reached. Longer body, softer transient or a lower target")
        x = y
    else:
        x = x * A.undb(g)
    before = A.true_peak(x)
    x = A.limit(x, ceiling, loop=loop)
    lv = A.loudness(x)
    return x, {"lufs": round(lv[metric] + dual, 2), "metric": metric, "tp": lv["tp"], "limited_db": round(max(0, before - ceiling), 2), "s": round(len(x) / SR, 3)}


def sha(b):
    return hashlib.sha256(b).hexdigest()[:16]


def make(recipes=None, only="", out="", takes=0, picture=False, replace="", list=False, help_gen="", clips=""):
    CLIPS["dir"] = clips or os.environ.get("SOUND_CLIPS", "")
    if help_gen:
        return {"ok": True, "generator": help_gen, "help": re.sub(r"\s+", " ", GEN[help_gen].__doc__)}
    book = json.load(open(recipes, encoding="utf-8"))
    book = book if isinstance(book, type([])) else book.get("sounds", [book])
    names = [r["name"] for r in book]
    if list:
        return {"ok": True, "sounds": names}
    want = [n for n in only.split(",") if n]
    if not want and len(book) > 1 or not out:
        raise ValueError("name the sounds with --only and the folder with --out; the file holds: " + ", ".join(names))
    miss = [n for n in want if n not in names]
    if miss:
        raise ValueError(f"not in the file: {miss}")
    mf = os.path.join(out, "manifest.json")
    man = json.load(open(mf, encoding="utf-8")) if os.path.exists(mf) else {}
    res, bad = [], False
    for rec in book:
        if want and rec["name"] not in want:
            continue
        name = rec["name"]
        if man.get(name, {}).get("state") == "approved" and name not in replace.split(","):
            raise ValueError(f"{name} is approved by the human: --replace {name} only on their word")
        k = int(takes or rec.get("takes", CLASS[rec["class"]][5]))
        notes, clips, rows = [], [], []
        kinds = {("cc0" if la.get("id") else la.get("licence", "unknown")) if la["gen"] == "sample" or la.get("kind") == "clip" else "synth" for la in rec["layers"]}
        for t in range(k):
            x, m = finish(render(rec, t, notes), rec, notes)
            f = os.path.join(out, f"{name}_{t + 1:02d}.wav" if k > 1 else f"{name}.wav")
            A.write(f, x, loop=(0, len(x)) if rec.get("loop") else None)
            clips.append(x)
            rows.append({"file": os.path.basename(f), "hash": sha(open(f, "rb").read()), **m})
        lv = [r["lufs"] for r in rows]
        if max(lv) - min(lv) > 1.5:
            notes.append(f"takes differ by {max(lv) - min(lv):.1f} LU")
        if k > 1 and k < 6 and rec["class"] in ("footstep", "impact", "weapon", "foley"):
            notes.append("fewer than 6 takes for a sound that repeats")
        if kinds & {"ai", "unknown"}:
            notes.append("PLACEHOLDER - NOT FOR RELEASE: a layer has no cleared licence")
        notes = [*dict.fromkeys(notes)]
        man[name] = {"class": rec["class"], "state": "candidate", "engine": VERSION, "recipe": sha(json.dumps(rec, sort_keys=True).encode()), "seed": rec.get("seed", 1), "loop": bool(rec.get("loop")), "like": rec.get("like", ""), "sources": sorted({str(la.get("source", la.get("file", "?"))) for la in rec["layers"] if la["gen"] == "sample" and not la.get("id")} | {"freesound:" + re.split("[:@]", str(i))[0] for la in rec["layers"] if la.get("id") for i in np.ravel(la["id"]).tolist()} | {print_of(la)["source"] + " (numbers only)" for la in rec["layers"] if la.get("like") and la["gen"] == "modal"}), "origin": sorted(kinds), "gens": sorted({la["gen"] for la in rec["layers"]}), "takes": rows}
        row = {"name": name, "class": rec["class"], "takes": k, "s": [min(r["s"] for r in rows), max(r["s"] for r in rows)], "lufs": [min(lv), max(lv)], "metric": rows[0]["metric"], "tp": max(r["tp"] for r in rows), "limited_db": max(r["limited_db"] for r in rows), "notes": notes}
        if picture:
            if kinds <= {"synth", "own", "cc0"}:
                row["picture"] = A.picture(os.path.join(out, name + ".png"), clips[:4])
            else:
                row["picture"] = "refused: a layer is licensed or not cleared"
        bad |= any("reached" in q or "differ" in q or "silent" in q for q in notes)
        res.append(row)
        os.makedirs(out, exist_ok=True)
        json.dump(man, open(mf, "w", encoding="utf-8"), indent=1)
    return {"ok": not bad, "out": out, "sounds": res}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("recipes", nargs="?")
    p.add_argument("--only", default="")
    p.add_argument("--out", default="")
    p.add_argument("--takes", type=int, default=0)
    p.add_argument("--picture", action="store_true")
    p.add_argument("--replace", default="")
    p.add_argument("--clips", default="", help="folder of the free recordings that the layers name by id")
    p.add_argument("--list", action="store_true")
    p.add_argument("--help-gen", default="", choices=["", *sorted(GEN)])
    A.cli(make, p)
