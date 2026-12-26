"""Check finished sound files: defects, loudness, equal takes, loops, layers, and how far a clip lies from real recordings of the same thing.

  python audio_check.py FILE_or_DIR [more ...] [--like knock_wood] [--kind sfx|loop|music] [--ceiling -1]
  python audio_check.py NEW_DIR --ref REAL.wav|ACCEPTED_DIR      what a listener would call different, the first thing first
  python audio_check.py SOUND_or_DIR --over MUSIC.wav           is the sound heard over the music, both files at their level in the game; and the gain that would do it
  python audio_check.py --likes                                 kinds of real recordings that were measured
  python audio_check.py --learn DIR --out real_ranges.json      measure folders of CC0 recordings again (one folder per kind)

A folder with the manifest.json of sfx_make.py or music_make.py is checked with its classes, loops, takes and every stem alone; a single file beside such a
manifest gets its class, metric, loop and bar lines from it. Only numbers come out, never samples.
"fail" = a defect to repair before a human listens. "warn" = look at the reason, it can be wanted. No finding means "no defect found", never "it sounds good".
Exit code: 0 no fail, 2 at least one fail, 1 error.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aud as A  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 48000
RANGES = os.path.join(HERE, "..", "assets", "real_ranges.json")
WORDS = {"rise_ms": ("starts more slowly", "starts faster"), "len_ms": ("rings longer", "is shorter"), "flat20": ("starts more like pure noise", "starts too clean: the noise of the blow is missing"),
         "purity": ("one tone dominates", "has no tone that stands out"), "centre": ("is brighter", "is duller"), "darken": ("gets duller faster while it dies", "keeps its colour while it dies"),
         "partials": ("has more partials", "has too few partials: a beep"), "pitch": ("has a clearer pitch", "has less pitch"), "bend": ("stops faster at the end than it began: a gate or a linear fade", "has a long thin tail"),
         "regular": ("repeats like a held note", "is too irregular: noise where the real one has a tone or steady slips"), "glide": ("its pitch travels further", "its pitch stands still"), "bands_apart": ("its bands die at very different speeds", "all bands end together"), "spread": ("is more jumpy", "is steadier: like plain noise"), "bumps": ("has more second hits", "is one clean hit, real ones chatter"),
         "low": ("has more below 150 Hz", "has less below 150 Hz"), "high": ("has more above 4 kHz", "has less above 4 kHz"), "air": ("has more above 10 kHz", "has less above 10 kHz")}


# ---------------------------------------------------------------- measuring
def power(x, sr=SR):
    """Frequencies and mean power of the whole clip."""
    m = A.two(x)
    n = A.smooth_size(max(len(m), 4096))
    return np.fft.rfftfreq(n, 1 / sr), (np.abs(np.fft.rfft(m, n, axis=0)) ** 2).mean(1)


def cuts(x, sr=SR, most=12):
    """Start and stop of every single event of a recording, the loudest first: from the attack to the next attack or to the end of the tail."""
    m = np.abs(A.two(x)).max(1)
    h = int(.005 * sr)
    n = len(m) // h
    if n < 6:
        return [(0, len(x))]
    e = A.db(np.sqrt((m[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-7)
    floor = max(np.percentile(e, 10), e.max() - 60)
    hot = []
    for i in range(1, n - 1):
        before = e[max(0, i - 8):i].min()
        if e[i] > before + 12 and e[i] > max(floor + 12, e.max() - 30) and e[i] >= e[max(0, i - 2):i + 1].max() and (not hot or i - hot[-1] > 24):
            hot.append(i)
    if not hot:
        return [(int(np.argmax(e > e.max() - 40)) * h, len(x))]
    r = []
    for a, b in zip(hot, hot[1:] + [n]):
        s = e[a:b]
        pk = int(np.argmax(s[:60]))
        quiet = np.flatnonzero(s[pk:] < max(s[pk] - 55, floor + 3))
        stop = a + pk + (int(quiet[0]) if len(quiet) else b - a - pk)
        r.append((s.max(), max(0, (a - 1) * h), stop * h))
    r.sort(key=lambda q: -q[0])
    r = [(a, b) for _, a, b in r[:most] if b - a > .02 * sr]
    return r or [(0, len(x))]


def events(x, sr=SR, most=12):
    """The single events themselves, the loudest first."""
    return [x[a:b] for a, b in cuts(x, sr, most)]


def hits(x, sr=SR, most=24):
    """Every single hit with the number it has in events(), and what keeps it from being used as it is."""
    m = np.abs(A.two(x)).max(1)
    h = int(.01 * sr)
    e = A.db(np.sqrt((m[:max(1, len(m) // h) * h].reshape(-1, h) ** 2).mean(1)) + 1e-7) if len(m) >= h else np.array([-60.0])
    floor, top, r = max(float(np.percentile(e, 8)), -110.0), m.max(), []
    for k, (a, b) in enumerate(cuts(x, sr, most)):
        z, bad = m[a:b], []
        over = float(A.db(z.max() + 1e-9) - floor)
        if over < 35:
            bad.append("noise close under it")
        hot = z >= .9999 * top
        if top > .98 and (hot[:-2] & hot[1:-1] & hot[2:]).any():
            bad.append("clipped")
        w = max(1, int(.02 * sr))
        if len(z) > 3 * w and np.sqrt((z[-w:] ** 2).mean()) > .08 * np.sqrt(np.convolve(z ** 2, np.ones(w) / w, "valid").max()):
            bad.append("the next sound cuts its tail")
        r.append({"hit": k + 1, "at": round(a / sr, 2), "s": round((b - a) / sr, 2), "db": round(float(A.db(z.max() + 1e-9)), 1), "over_noise": round(over), **({"fault": ", ".join(bad)} if bad else {})})
    return r


def features(x, sr=SR):
    """What tells one kind of sound from another, as plain numbers."""
    m = A.two(x).mean(1)
    pk = np.abs(m).max() + 1e-12
    on = max(0, int(np.argmax(np.abs(m) > .05 * pk)) - int(.0005 * sr))
    z = m[on:] / pk
    if len(z) < .012 * sr:
        z = np.pad(z, (0, int(.012 * sr)))
    h = int(.005 * sr)
    n = len(z) // h
    e = A.db(np.sqrt((z[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-6)
    p = int(np.argmax(e))
    end = p + int(np.flatnonzero(e[p:] > e[p] - 40)[-1]) + 1
    w = max(1, int(.001 * sr))
    fine = np.sqrt(np.convolve(z[:(p + 2) * h] ** 2, np.ones(w) / w, "same"))
    f = np.fft.rfftfreq(4096, 1 / sr)
    P = np.abs(np.fft.rfft(z[:int(.020 * sr)] * np.hanning(len(z[:int(.020 * sr)])), 4096)) ** 2
    v, g = [], []
    for a, b in zip(np.geomspace(1000, 10000, 5), np.geomspace(1000, 10000, 5)[1:]):
        q = P[(f >= a) & (f < b)] + 1e-20
        v.append(np.exp(np.log(q).mean()) / q.mean())
        g.append(q.sum())
    r = {"rise_ms": round(float(np.argmax(fine > .9 * fine.max())) / sr * 1000, 1), "len_ms": round((end - max(0, p - 1)) * 5.0, 0), "flat20": round(float(np.average(v, weights=g)), 3)}
    S = z[:max(end * h, 2048)]
    F = np.abs(np.fft.rfft(S * np.hanning(len(S)) if len(S) < 2048 else S)) ** 2
    fr = np.fft.rfftfreq(len(S), 1 / sr)
    ok = (fr > 40) & (fr < 18000)
    F, fr, tot = F[ok], fr[ok], F[ok].sum() + 1e-20
    k = np.floor(np.log2(fr / 40) * 12).astype(int)
    share = np.bincount(k, F) / tot
    r["purity"] = round(float(share.max()), 3)
    r["centre"] = round(float((np.log2(fr) * F).sum() / tot), 2)                             # octaves: 10 = 1 kHz
    for name, a, b in (("low", 0, 150), ("high", 4000, 18000), ("air", 10000, 18000)):
        r[name] = round(float(10 * np.log10(F[(fr >= a) & (fr < b)].sum() / tot + 1e-7)), 1)

    def middle(a, b):
        q = z[a:b]
        if len(q) < 256:
            return None
        s = np.abs(np.fft.rfft(q * np.hanning(len(q)), max(4096, len(q)))) ** 2
        c = np.fft.rfftfreq(max(4096, len(q)), 1 / sr)
        u = (c > 60) & (c < 18000)
        return float((np.log2(c[u]) * s[u]).sum() / (s[u].sum() + 1e-20))
    a, b = middle(0, int(.03 * sr)), middle(int(.06 * sr), min(len(z), int(.25 * sr)))
    r["darken"] = round(a - b, 2) if a and b else None
    q = z[int(.02 * sr):int(.22 * sr)]
    if len(q) > .04 * sr:
        s = A.db(np.abs(np.fft.rfft(q * np.hanning(len(q)), 32768)) + 1e-9)
        c = np.fft.rfftfreq(32768, 1 / sr)
        i = np.flatnonzero((s[1:-1] > s[:-2]) & (s[1:-1] >= s[2:]) & (s[1:-1] > s.max() - 30) & (c[1:-1] > 60)) + 1
        r["partials"] = int(len(np.unique(np.round(np.log2(c[i]) * 24)))) if len(i) else 0
        u = np.fft.irfft(np.abs(np.fft.rfft(q, 2 * len(q))) ** 2)[:len(q)]
        u = u / (u[0] + 1e-20) / np.maximum(1 - np.arange(len(q)) / len(q), .2)
        lo, hi = int(sr / 1200), min(int(sr / 55), len(q) - 1)
        first = int(np.argmax(u[lo:hi] < .3)) if (u[lo:hi] < .3).any() else 0
        r["pitch"] = round(float(np.clip(u[lo + first:hi].max(), 0, 1)), 2)
    c = np.cumsum((z ** 2)[::-1])[::-1]
    L = 10 * np.log10(c / c[0] + 1e-12)
    i5, i20, i35 = (int(np.argmax(L < -d)) for d in (5, 20, 35))
    if i35 > i20 > i5 and i35 - i5 > .01 * sr:
        r["bend"] = round(float((15 / (i35 - i20)) / (15 / (i20 - i5))), 2)
    T = []
    for lo in (250, 500, 1000, 2000, 4000, 8000):
        y = A.eq(z, [["hp", lo], ["lp", lo * 2]])
        if (y ** 2).sum() < 1e-3 * (z ** 2).sum():
            continue
        c = np.cumsum((y ** 2)[::-1])[::-1]
        L = 10 * np.log10(c / (c[0] + 1e-20) + 1e-12)
        T.append(max(1, int(np.argmax(L < -25)) - int(np.argmax(L < -5))) / sr)
    r["bands_apart"] = round(max(T) / min(T), 1) if len(T) > 2 else None
    s = e[p:end]
    r["bumps"] = round(sum(1 for i in range(2, len(s) - 1) if s[i] >= s[i + 1] and s[i] > s[max(0, i - 6):i].min() + 3) / max(len(s) * .05, .5), 1)
    u, g = regular(z[:max(end * h, 2048)], sr)
    r["regular"], r["glide"] = round(u, 2), round(g, 1)
    s = e[max(0, p - 2):end]
    r["spread"] = round(float(np.percentile(np.diff(s, prepend=s[0]), 95) - np.percentile(np.diff(s, prepend=s[0]), 5)), 1)
    return {k: v for k, v in r.items() if v is not None}


def regular(z, sr=SR):
    """How regularly the wave repeats (0 noise, 1 a held note) and how far its pitch travels in semitones: creaks, squeals, motors, growls, bells."""
    n, h = int(.046 * sr), int(.023 * sr)
    if len(z) < n + h:
        z = np.pad(z, (0, n + h - len(z)))
    w, lo, hi = np.hanning(n), int(sr / 900), int(sr / 55)
    g = np.stack([z[i:i + n] * w for i in range(0, len(z) - n, h)][:400])
    q = np.fft.irfft(np.abs(np.fft.rfft(g, 2 * n, axis=1)) ** 2, axis=1)[:, :hi + 1]
    c = np.fft.irfft(np.abs(np.fft.rfft(w, 2 * n)) ** 2)[:hi + 1]
    q = q / (q[:, :1] + 1e-12) / (c / c[0])
    dip = np.argmax(q < .35, 1)                                                            # skip the first hump: it only says "not white"
    for i, d in enumerate(dip):
        q[i, :max(lo, d if (q[i] < .35).any() else hi)] = 0
    k, r = q.argmax(1), q.max(1)
    e = (g ** 2).sum(1)
    u = e > e.max() * .003
    r, k = r[u], k[u]
    s = 12 * np.log2(sr / np.maximum(k[r > .45], 1)) if (r > .45).any() else np.zeros(1)
    return float(np.clip(np.percentile(r, 70), 0, 1)), float(np.percentile(s, 90) - np.percentile(s, 10))


def texture(x, sr=SR):
    """For beds and loops: how alive the noise is, slow change, repeats."""
    m = A.two(x).mean(1)
    h = int(.005 * sr)
    e = A.db(np.sqrt((m[:len(m) // h * h].reshape(-1, h) ** 2).mean(1)) + 1e-7)
    b = A.db(np.sqrt((m[:len(m) // (h * 100) * h * 100].reshape(-1, h * 100) ** 2).mean(1)) + 1e-7) if len(m) > h * 300 else np.zeros(1)
    f, P = power(x, sr)
    tot = P[(f > 40) & (f < 18000)].sum() + 1e-20
    r = {"grain": round(float(np.percentile(e, 95) - np.percentile(e, 5)), 1), "kurt": round(float(np.clip((m ** 4).mean() / ((m ** 2).mean() ** 2 + 1e-20), 0, 500)), 1), "slow": round(float(b.max() - b.min()), 1),
         "centre": round(float((np.log2(np.maximum(f, 1)) * P)[(f > 40) & (f < 18000)].sum() / tot), 2), "low": round(float(10 * np.log10(P[(f > 20) & (f < 150)].sum() / tot + 1e-7)), 1), "high": round(float(10 * np.log10(P[(f >= 4000) & (f < 18000)].sum() / tot + 1e-7)), 1)}
    if len(m) > 4 * sr:                                                                      # the same event heard again: envelope pattern in bands
        g = A.mel(x, sr, n=20).T
        g = g - g.mean(1, keepdims=True)
        q = np.fft.rfft(g, 2 * g.shape[1], 1)
        c = np.fft.irfft((np.abs(q) ** 2).sum(0))[:g.shape[1]]
        c = c / (c[0] + 1e-20) / np.maximum(1 - np.arange(len(c)) / len(c), .3)
        a = int(1.0 / .010)
        r["repeat"] = round(float(c[a:int(len(c) * .6)].max()), 2) if len(c) * .6 > a + 5 else 0.0
    return r


OCT = (63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)


def portrait(x, sr=SR):
    """The measures that explained the owner's verdicts: level per octave (dB of the whole), noise or tones in the tail, length, second hits, held note."""
    f, P = power(x, sr)
    e = np.array([P[(f >= c / 2 ** .5) & (f < c * 2 ** .5)].sum() for c in OCT])
    q = {k: v for k, v in features(x, sr).items() if k in ("len_ms", "centre", "flat20", "purity", "regular", "bumps", "spread", "rise_ms")}
    m = A.two(x).mean(1)
    on = max(0, int(np.argmax(np.abs(m) > .05 * np.abs(m).max())))
    z, n = m[on + int(.05 * sr):on + int(.25 * sr)], 2048
    if len(z) >= n and (z ** 2).mean() > 1e-6 * (m ** 2).max():
        S = np.mean([np.abs(np.fft.rfft(z[i:i + n] * np.hanning(n))) ** 2 for i in range(0, len(z) - n + 1, n // 2)], 0)
        c = np.fft.rfftfreq(n, 1 / sr)
        v = [(S[(c >= lo) & (c < hi)] + 1e-20) for lo, hi in ((200, 500), (500, 1200), (1200, 3000), (3000, 7000))]
        q["tail_noise"] = round(float(np.average([np.exp(np.log(u).mean()) / u.mean() for u in v], weights=[u.sum() for u in v])), 2)
    q["octaves"] = np.round(10 * np.log10(e / (e.sum() + 1e-20) + 1e-6), 1).tolist()
    return q


def middle_of(files):
    p = [portrait(*(lambda r: (r[0], r[1]))(A.read(f))) for f in files]
    q = {k: float(np.median([v[k] for v in p if k in v])) for k in p[0] if k != "octaves"}
    q["octaves"] = np.median([v["octaves"] for v in p], 0).tolist()
    return q


def against_ref(new, ref):
    """New sound against one real recording of the same thing, in the words a listener would use. Sorted: the first is what the ear meets first."""
    out = []
    for c, a, b in zip(OCT, new["octaves"], ref["octaves"]):
        d = a - b
        if abs(d) > 5 and max(a, b) > -24:                                                 # bands that nobody hears do not count
            out.append((abs(d) / 5 * (1 + max(a, b) / 40), f"{abs(d):.0f} dB too {'much' if d > 0 else 'little'} around {c} Hz"))
    r = math.log2((new["len_ms"] + 20) / (ref["len_ms"] + 20))
    if abs(r) > .45:
        out.append((abs(r) / .45, f"{'too long' if r > 0 else 'too short'}: {new['len_ms']:.0f} ms against {ref['len_ms']:.0f}"))
    for k, tol, more, less in (("regular", .15, "rings or hums like a held note, machine-like", "no steady tone or slips where the real one has them"), ("tail_noise", .12, "the tail is plain noise", "the tail is pure tones: glassy, ringing"),
                               ("flat20", .15, "starts with a puff of noise", "starts too clean: the crack of the blow is missing"), ("purity", .15, "one tone sticks out", "the main tone is too weak")):
        if k in new and k in ref and abs(new[k] - ref[k]) > tol:
            out.append((abs(new[k] - ref[k]) / tol, f"{more if new[k] > ref[k] else less} ({k} {new[k]:.2f} against {ref[k]:.2f})"))
    r = math.log2((new["bumps"] + .7) / (ref["bumps"] + .7))
    if abs(r) > .8:
        out.append((abs(r) / .8, f"{'too many' if r > 0 else 'too few'} second hits ({new['bumps']:.1f} against {ref['bumps']:.1f} per 100 ms)" ))
    if abs(new["spread"] - ref["spread"]) > 3:
        out.append((abs(new["spread"] - ref["spread"]) / 3, "level jumps more than the real one" if new["spread"] > ref["spread"] else "steady like a hiss, the real one is uneven"))
    d = new["centre"] - ref["centre"]
    if abs(d) > .6:
        out.append((abs(d) / .6, f"{abs(d):.1f} octaves too {'bright' if d > 0 else 'dull'}"))
    return sorted(out, reverse=True)


# ---------------------------------------------------------------- checks
def technical(x, sr, bits, kind, ceiling, loop, part=False):
    """Defects of one file and its loudness. part = a layer of a mix: broken samples only; its level, width and balance belong to the mix."""
    f = []
    say = lambda level, code, what, fix: f.append({"level": level, "code": code, "what": what, "fix": fix})
    n, m = len(x), A.two(x)
    if not np.isfinite(m).all():
        say("fail", "nan", "not a number in the samples", "find the filter that ran away")
        return f, {}
    pk = np.abs(m).max()
    if pk < 1e-4:
        say("fail", "silent", "the file is silent", "render again")
        return f, {}
    lv = {"tp": -99.0} if part else A.loudness(m, sr)
    if sr != SR:
        say("warn", "rate", f"{sr} Hz, the project works in 48000", "resample once, at the end")
    if bits and bits < 24 and kind != "delivery":
        say("warn", "bits", f"{bits} bit master", "keep masters in 24 bit")
    if lv["tp"] > ceiling + .06:
        say("fail", "peak", f"true peak {lv['tp']:.2f} dBTP over {ceiling}", "limit with aud.limit, never by hand")
    y = np.abs(m[:, 0] if m.shape[1] == 1 else m).reshape(n, -1)
    top = y >= y.max(0) * .99995
    flat = int(max((np.convolve(top[:, c].astype(int), np.ones(4, int), "valid") == 4).sum() for c in range(top.shape[1]))) if n > 8 else 0
    if flat > 2:
        say("fail", "clipped", f"{flat} places with a flat top", "take a cleaner source or lower the level before the last stage")
    dc = float(np.abs(m.mean(0)).max())
    if dc > .003:
        say("fail", "dc", f"constant offset {dc:.4f}", "high-pass at 20-30 Hz after saturation")
    f_, P = power(m, sr)
    tot = P[f_ > 1].sum() + 1e-20
    sub = 10 * np.log10(P[(f_ > 1) & (f_ < 20)].sum() / tot + 1e-9)
    if sub > -15:
        say("fail" if sub > -8 else "warn", "rumble", f"{sub:.0f} dB of the energy lies under 20 Hz: it only eats headroom", "high-pass at 25-35 Hz")
    if m.shape[1] == 2:
        mid, side = float((m.mean(1) ** 2).mean()), float((((m[:, 0] - m[:, 1]) / 2) ** 2).mean())
        lr = 10 * np.log10((m[:, 0] ** 2).mean() / ((m[:, 1] ** 2).mean() + 1e-20) + 1e-20)
        if side > .5 * mid:
            say("fail" if side > mid else "warn", "phase", f"side sound {10 * np.log10(side / (mid + 1e-20)):.0f} dB against the middle: it vanishes on one speaker", "narrow it, keep everything under 150 Hz in the middle")
        if side < 1e-7 * mid:
            say("warn", "fake_stereo", "both channels are equal", "save as mono")
        if abs(lr) > 1.5 and kind != "sfx":
            say("warn", "lopsided", f"left against right {lr:+.1f} dB", "balance the pans")
    if not loop:
        e = np.abs(m).max(1)
        on = int(np.argmax(e > pk * .01))
        tail = n - 1 - int(np.argmax(e[::-1] > pk * 10 ** (-60 / 20)))
        if on > .012 * sr:
            say("warn" if on < .05 * sr or kind == "music" else "fail", "late", f"{on / sr * 1000:.0f} ms of silence before the sound", "trim: the player hears it as lag")
        if n - tail > .25 * sr and kind != "music":
            say("warn", "dead_air", f"{(n - tail) / sr:.1f} s of silence at the end", "trim, it holds a voice for nothing")
        last = A.db(np.sqrt((m[-int(.004 * sr):] ** 2).mean()) / (pk + 1e-12) + 1e-9)
        if last > -45:
            say("fail" if last > -30 else "warn", "cut_tail", f"ends at {last:.0f} dB: the tail is cut", "let it decay or fade the last 10-20 %")
    # a lost buffer: the samples stand still in the middle of sound
    still = np.flatnonzero(np.diff(np.r_[0, (np.abs(np.diff(m, axis=0)).max(1) < 1e-9).astype(int), 0]))
    for i, j in zip(still[::2], still[1::2]):
        if j - i >= 40 and i > 200 and n - j > 200 and min(np.abs(m[i - 200:i]).max(), np.abs(m[j + 1:j + 200]).max()) > .003 * pk:
            say("fail", "dropout", f"{(j - i) / sr * 1000:.0f} ms of frozen samples at {i / sr:.2f} s", "render again or take another source")
            break
    if part:
        return [q for q in f if q["code"] in ("clipped", "dc", "dropout")], {}
    # a jump that no real sound makes: one sample far off its neighbours while the neighbourhood is calm
    d = np.abs(np.diff(m, 2, axis=0)).max(1)
    w = 64
    q = d[:len(d) // w * w].reshape(-1, w)
    if len(q) > 6:
        big, usual = q.max(1), np.median(q, 1) + 1e-7
        calm = np.array([np.median(usual[max(0, i - 6):i + 7]) for i in range(len(usual))]) if len(usual) < 13 else np.concatenate([[np.median(usual[:i + 7]) for i in range(6)],
                        np.median(np.lib.stride_tricks.sliding_window_view(usual, 13), 1), [np.median(usual[i - 6:]) for i in range(len(usual) - 6, len(usual))]])
        odd = np.flatnonzero((big > 60 * calm) & (big > .02 * pk) & (usual < 5 * calm))
        odd = [int(i) for i in odd if i > 3 and i + 1 < len(usual) and usual[min(i + 2, len(usual) - 1)] < 6 * calm[i] and (d[i * w - w:i * w + 2 * w] > 12 * calm[i]).sum() <= 4]      # a crackle rings on, a cut does not
        if len(odd) and kind != "sfx":
            say("warn", "clicks", f"{len(odd)} single jumps, first at {odd[0] * w / sr:.2f} s", "listen there; a cut without a fade or a lost buffer")
    if n > .4 * sr:
        hi = lambda a, b: 10 * np.log10(P[(f_ >= a) & (f_ < b)].mean() + 1e-20)
        if hi(19000, 20500) - hi(12000, 15000) < -45 and hi(12000, 15000) - hi(1000, 3000) > -45:
            say("warn", "was_lossy", "nothing above the usual MP3 edge", "take the uncompressed source")
    ph = A.loudness(A.eq(m.mean(1), [["hp4", 200]], sr), sr)
    full = A.loudness(m.mean(1), sr)
    lost = full["M"] - ph["M"]
    if lost > 8:
        say("warn", "phone", f"a phone speaker loses {lost:.0f} LU of it", "add harmonics at 200-800 Hz to the low part")
    dual = 3.01 if m.shape[1] == 1 else 0                                                    # a mono file plays from both speakers
    return f, {"I": round(lv["I"] + dual, 2), "M": round(lv["M"] + dual, 2), "tp": lv["tp"], "s": round(n / sr, 3)}


def seam(x, sr=SR, bars=0):
    """The loop point against other places of the same file: the inner bar lines of music (a new chord changes the colour there anyway); without bars 60 even places and the 60 sharpest starts.
    colour: change of the spectrum over the point, 1 = as much as at the worst other place. step: raw sample step against the usual one. jump_db: how far the wave leaves its own
    course at that sample (lost samples, a filter that started cold), over the worst other place. gap_db: how deep the level sinks for a moment, 3 ms RMS against
    both sides; gap_over: the same over the worst other place."""
    m = A.two(x)
    n, ms = len(m), sr // 1000
    fine = next((k for k in (1, 2, 4, 8) if bars * k >= 12), 16)                              # few bars: half bars and beats too
    h = np.r_[0, np.cumsum((np.concatenate([m, m[:3 * ms]]) ** 2).mean(1))]
    e = np.maximum(h[3 * ms:][:n:ms] - h[:n:ms], 0) / (3 * ms)
    if bars:
        at = np.round(n * np.arange(1, bars * fine) / (bars * fine))
    else:
        s = np.r_[0, np.cumsum(e)]
        i = np.arange(100, len(e) - 100)
        up = (s[i + 20] - s[i] + 1e-9) / (s[i] - s[i - 20] + 1e-9)
        at = np.r_[np.linspace(.1 * sr, n - .1 * sr, 60), [(i[q[np.argmax(up[q])]]) * ms for q in np.array_split(np.arange(len(i)), 60)]]
    at = np.r_[0, at].astype(int)
    w = int(.020 * sr)
    win, k = np.hanning(w)[:, None], np.floor(np.log2(np.maximum(np.arange(w // 2 + 1), 1)) * 3).astype(int)

    def col(i):
        s = np.abs(np.fft.rfft(m[np.arange(i, i + w) % n] * win, axis=0)).mean(1) ** 2
        return 10 * np.log10(np.bincount(k, s) + 1e-9)
    c = np.array([np.abs(col(i - w) - col(i)).mean() for i in at])
    d = np.abs(np.diff(np.concatenate([m[-1:], m]), axis=0)).max(1)
    z, H, p, jump = m.mean(1), min(2048, n // 4), 48, []
    for i in at:                                                                              # linear prediction from the neighbourhood: a natural wave follows it, a cut does not
        q = z[np.arange(i - H, i + H) % n]
        u = np.fft.irfft(np.abs(np.fft.rfft(q, 8192)) ** 2)[:p + 1]
        u[0] = u[0] * (1 + 1e-9) + 1e-12
        g = np.linalg.solve(u[np.abs(np.subtract.outer(np.arange(p), np.arange(p)))], u[1:])
        jump.append(float(A.db(np.abs(q[H - 2:H + 4] - [g @ q[j - p:j][::-1] for j in range(H - 2, H + 4)]).max())))
    low = 1e-3 * math.sqrt((m ** 2).mean()) + 1e-6                                            # 60 dB under the loop nobody hears a hole
    lv = lambda a, b: math.sqrt(e[np.arange(a, b) % len(e)].mean())
    gap = np.array([[A.db((min(lv(i - 2 * v - 14, i - v - 3), lv(i + v + 1, i + 2 * v + 12)) + low) / (math.sqrt(e[np.arange(i - v - 2, i + v) % len(e)].min()) + low)) for v in (6, 20, 45)] for i in at // ms])
    over = gap[0] - gap[1:].max(0)                                                            # three widths of hole: a short one, one of a frame, a missing tail
    v = int(np.argmax(np.where(gap[0] > 6, over, -99)))
    return {"colour": round(float(c[0] / (c[1:].max() + 1e-9)), 2), "step": round(float(d[0] / (np.percentile(d, 99.5) + 1e-9)), 2), "jump_db": round(jump[0] - max(*jump[1:], -66), 1),      # under -66 dBFS a click is not heard
            "gap_db": round(float(gap[0, v]), 1), "gap_over": round(float(over[v]), 1)}


def seam_faults(q, file, bars=0):
    """Findings from the numbers of seam(). The limits: no intact bar line of 15 mixes and stems fails, 2 of 100 warn (references/audio-qa.md)."""
    f, than = [], "bar line" if bars else "place"
    why = [t for bad, t in ((q["step"] > 3, f"step {q['step']:.1f} times the usual"), (q["jump_db"] > 4, f"the wave breaks off {q['jump_db']:.0f} dB harder than at any other {than}"),
                            (q["colour"] > 1.25, f"colour changes {q['colour']:.1f} times as much as at the worst other {than}")) if bad]
    if why:
        f.append({"level": "fail" if q["step"] > 8 or q["jump_db"] > 10 or q["colour"] > 2 else "warn", "code": "seam", "what": "the loop point jumps: " + ", ".join(why), "fix": "render the loop in a circle; cross-fade only beds without bars", "file": file})
    if q["gap_over"] > 3:
        f.append({"level": "fail" if q["gap_over"] > 6 and q["gap_db"] > 9 else "warn", "code": "gap", "what": f"a hole at the loop point: the level sinks by {q['gap_db']:.0f} dB, {q['gap_over']:.0f} dB more than at any other {than}", "fix": "no fades at the ends of a loop, no silence in the file: fold the tail into the start", "file": file})
    return f


def alike(a, b, sr=SR):
    """Highest match of two takes (1 = the same recording at another level)."""
    n = 1 << int(math.ceil(math.log2(len(a) + len(b))))
    u, v = np.fft.rfft(A.two(a).mean(1), n), np.fft.rfft(A.two(b).mean(1), n)
    c = np.fft.irfft(u * np.conj(v), n)
    return float(np.abs(c).max() / (math.sqrt((A.two(a).mean(1) ** 2).sum() * (A.two(b).mean(1) ** 2).sum()) + 1e-12))


def barks(f):
    """Bark band 0-23 of each frequency."""
    return np.clip(13 * np.arctan(.00076 * f) + 3.5 * np.arctan((f / 7500) ** 2), 0, 23).astype(int)


BARK_HZ = np.array([50, 150, 250, 350, 450, 570, 700, 840, 1000, 1170, 1370, 1600, 1850, 2150, 2500, 2900, 3400, 4000, 4800, 5800, 7000, 8500, 10500, 13500])      # their centres


def apart(a, b):
    """How different two takes are: mean difference of their spectra in dB over the Bark bands that carry sound. Real takes 2-6."""
    s = []
    for x, sr in (a, b):
        f, P = power(x, sr)
        z = np.bincount(barks(f), P, 24)
        s.append(10 * np.log10(z / (z.sum() + 1e-20) + 1e-12))
    u = np.maximum(*s) > -40
    return float(np.abs(s[0] - s[1])[u].mean())


def twin(a, b):
    """Match of the fine spectra (48 lines per octave, 100 Hz-13 kHz) of two takes, whichever is up to 2 semitones higher: near 1 = one recording filtered or repitched, real takes .1-.6."""
    s = []
    for x, sr in (a, b):
        f, P = power(x, sr)
        k = np.floor(np.log2(np.maximum(f, 1) / 100) * 48).astype(int)
        ok = (k >= 0) & (k < 336)
        z = np.bincount(k[ok], P[ok], 336) / np.maximum(np.bincount(k[ok], minlength=336), 1)
        z = np.interp(np.arange(336), np.flatnonzero(z > 0), 10 * np.log10(z[z > 0])) if (z > 0).any() else z
        z = np.maximum(z, z.max() - 60)
        s.append(z - np.convolve(np.pad(z, 24, mode="edge"), np.ones(49) / 49, "valid"))
    return max(float(np.corrcoef(s[0][8:-8], s[1][8 + d:328 + d])[0, 1]) for d in range(-8, 9))


def frames(x, sr, n=2048, hop=512):
    """Power per frame in 24 Bark bands (both speakers averaged) and how tonal each band is (0 noise, 1 tone)."""
    m, b = A.two(x), barks(np.fft.rfftfreq(n, 1 / sr))
    m = np.pad(m, ((n // 2, n), (0, 0)))
    P = 1e-20
    for c in range(m.shape[1]):
        P = P + np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(m[:, c], n)[::hop] * np.hanning(n), axis=1)) ** 2 / m.shape[1]
    one = np.eye(24)[b]
    k = one.sum(0)
    Z = P @ one
    return Z, np.clip(10 * ((np.log10(P) @ one) / k - np.log10(Z / k)) / -60, 0, 1)


def music_mask(music, sr=SR, hop=512):
    """Per frame and Bark band the power that a sound must have to be heard over this music."""
    Z, tone = frames(music, sr)
    z = np.subtract.outer(np.arange(24), np.arange(24)).T + .474                              # row = band of the music, column = band where it covers
    spread = 10 ** ((15.81 + 7.5 * z - 17.5 * np.sqrt(1 + z * z)) / 10)
    th = (Z * 10 ** (-(tone * (14.5 + np.arange(1, 25)) + (1 - tone) * 5.5) / 10)) @ spread
    k = 10 ** (-hop / sr / .05)                                                               # after a loud moment: 10 dB per 50 ms
    for i in range(1, len(th)):
        th[i] = np.maximum(th[i], th[i - 1] * k)
    f = BARK_HZ / 1000                                                                        # hearing limit in quiet (Terhardt) with -24 LUFS at 79 dB SPL and 10 dB for the room; never under -75 dBFS
    quiet = np.maximum(3.64 * f ** -.8 - 6.5 * np.exp(-.6 * (f - 3.3) ** 2) + .001 * f ** 4 - 93, -75)
    return np.maximum(th, 10 ** (quiet / 10) * (np.hanning(2048) ** 2).sum() * 1024)


def heard(x, th, sr=SR, limit=.8):
    """Share of the sound's time (its loud part, 20 dB down) in which at least one band of it stands clear of the music, over 40 places of the music; and the gain that reaches the limit."""
    T = frames(x, sr)[0]
    e = T.sum(1)
    T = T[:int(np.flatnonzero(e > .01 * e.max())[-1]) + 1]
    e = T.sum(1)
    use = np.flatnonzero(e > .01 * e.max())
    T = np.where(T[use] > .004 * T[use].max(1, keepdims=True), T[use], 1e-30)                 # a band 24 dB under the strongest does not carry the sound
    need = np.array([10 * np.log10(th[(s + use) % len(th)] / T) for s in np.linspace(0, len(th), 40, endpoint=False).astype(int)])
    clear = need.min(2)                                                                       # places x frames: dB missing in the best band, below 0 = heard
    share = (clear < 0).mean(1)
    return {"share": round(float((clear < 0).mean()), 2), "gain_db": round(max(0.0, float(np.percentile(clear, 100 * limit)) + .05), 1), "worst_place": [round(float(share.min()), 2), round(int(np.argmin(share)) / 40 * len(th) * 512 / sr, 1)],
            "best_band_hz": int(round(float(BARK_HZ[np.argmin(np.median(need, (0, 1)))]), -1))}


def against_real(q, like, ranges):
    """Features outside of what 94 of 100 real recordings show."""
    r, out = ranges[like]["ranges"], []
    for k, v in q.items():
        if k not in r or v is None or k not in WORDS:
            continue
        lo, mid, hi = r[k]
        if v > hi or v < lo:
            far = (v - hi) / (hi - mid + 1e-6) if v > hi else (lo - v) / (mid - lo + 1e-6)
            out.append((float(far), k, f"{WORDS[k][0 if v > hi else 1]} ({k} {v:g}, real {lo:g}-{hi:g})"))
    return sorted(out, reverse=True)


# ---------------------------------------------------------------- work
REPEATS = ("footstep", "impact", "weapon", "foley", "mechanism", "whoosh", "creature", "pickup")      # classes that return in play: six takes. Not ui, reward, explosion, stinger, beds


def look(name, files, like="", kind="", loop=False, stems=(), ceiling=-1.0, cls="", gens=(), entry=None, over=None):
    """One sound: all its takes and layers. entry = its row in the manifest (metric, bars), over = (name, rate, mask) of the music it has to be heard over."""
    entry = entry or {}
    bars = int(entry.get("bars", 0))
    ranges = json.load(open(RANGES, encoding="utf-8")) if os.path.exists(RANGES) else {}
    if like and like not in ranges:
        raise ValueError(f"'{like}' was not measured. Known: {', '.join(sorted(ranges))}")
    rows, found, clips, seams = [], [], [], {}
    for p in files:
        x, sr, info = A.read(p)
        bits = info.get("bits") if isinstance(info, dict) else info
        k = kind or ("music" if stems else "loop" if loop else "sfx")
        f, m = technical(x, sr, bits, k, ceiling, loop or bool(stems))
        f = [q for q in f if not (q["code"] == "late" and cls in ("whoosh", "creature", "magic", "explosion", "mechanism") and q["level"] == "warn") and not (q["code"] == "was_lossy" and "sample" in gens)]
        rows.append(m)
        clips.append((x, sr))
        found += [{**q, "file": os.path.basename(p)} for q in f]
        if m and (loop or stems) and len(x) > sr:
            seams[os.path.basename(p)] = seam(x, sr, bars)
            found += seam_faults(seams[os.path.basename(p)], os.path.basename(p), bars)
            t = texture(x, sr)
            if not stems and t.get("repeat", 0) > max(.5, ranges.get(like, {}).get("ranges", {}).get("repeat", [0, 0, 0])[2]):
                found.append({"level": "warn", "code": "repeat", "what": f"an event comes back inside the loop (match {t['repeat']:.2f})", "fix": "take single events out of the loop and let the engine play them at random", "file": os.path.basename(p)})
            if not stems and t["grain"] < 1.8 and set(gens) & {"grains", "water", "noise"} and cls == "ambience":
                found.append({"level": "warn", "code": "plain_noise", "what": f"steady as a hiss (level spread {t['grain']} dB, rain 4-7, fire 8-20)", "fix": "add single drops, crackles or gusts", "file": os.path.basename(p)})
    good = [r for r in rows if r]
    res = {"name": name, "files": len(files)}
    if good:
        metric = "I" if loop or stems else A.metric_of(entry, good[0]["s"])
        res |= {"s": [min(r["s"] for r in good), max(r["s"] for r in good)], "lufs": [min(r[metric] for r in good), max(r[metric] for r in good)], "metric": metric, "tp": max(r["tp"] for r in good)}
    if len(clips) > 1:
        same = [(i + 1, j + 1, alike(clips[i][0], clips[j][0])) for i in range(len(clips)) for j in range(i + 1, min(len(clips), i + 4))]
        same = [q for q in same if q[2] > .92]
        pairs = [(i, j, apart(clips[i], clips[j])) for i in range(len(clips)) for j in range(i + 1, len(clips))]
        res["apart_db"] = [round(float(f([q[2] for q in pairs])), 1) for f in (min, np.median, max)]
        far = max((float(np.median([d for i, j, d in pairs if k in (i, j)])), k + 1) for k in range(len(clips)))
        level = max(r["M"] for r in good) - min(r["M"] for r in good) if good else 0
        if same:
            found.append({"level": "warn", "code": "same_take", "what": f"takes {same[0][0]} and {same[0][1]} are the same sound (match {same[0][2]:.2f})", "fix": "new hit point, force and noise per take, not only pitch"})
        elif res["apart_db"][1] < 1.5 and np.median([twin(clips[i], clips[j]) for i, j, _ in pairs]) > .7:
            found.append({"level": "warn", "code": "machine_gun", "what": f"the takes are one sound with another pitch or filter ({res['apart_db'][1]:.1f} dB apart, real takes 2-6)", "fix": "other recordings, another hit point, or 2-3 layers mixed anew per take"})
        if far[0] > 11 or level > 4:
            found.append({"level": "warn", "code": "two_objects", "what": f"take {far[1]} is {far[0]:.0f} dB from the others in its spectrum (real takes 2-6)" if far[0] > 11 else f"takes differ by {level:.1f} LU: that is another force, not another take", "fix": "listen whether it is still the same thing; if not, make it a sound of its own"})
        elif level > 1.5:
            found.append({"level": "warn", "code": "uneven", "what": f"takes differ by {level:.1f} LU (limit 1.5)", "fix": "level the takes; loud and soft versions are separate sounds"})
    if entry and len(clips) < 6 and cls in REPEATS:
        found.append({"level": "warn", "code": "few_takes", "what": f"{len(clips)} {'take' if len(clips) == 1 else 'takes'} of a {cls} sound: it returns in play", "fix": "6 or more, or 2-3 layers that the engine mixes anew each time"})
    if over and clips and not stems:
        q = min((heard(A.resample(x, sr, over[1]) if sr != over[1] else x, over[2], over[1]) for x, sr in clips), key=lambda v: v["share"])
        res["over"] = {"music": over[0], **q}
        if q["share"] < .8:
            space = ceiling - max((m["tp"] for m in good), default=0)
            found.append({"level": "warn", "code": "masked", "what": f"stands clear of the music for {q['share']:.0%} of its time (80 % wanted)", "fix": f"{q['gain_db']:+.1f} dB reaches it" + (f", but the file has only {max(0, space):.1f} dB of room: duck the music" if q["gain_db"] > space else "") + f"; or raise it around {q['best_band_hz']} Hz, where the music leaves the most room"})
    if stems and clips:
        t = np.zeros_like(clips[0][0])
        for p in stems:
            y, sr, info = A.read(p)
            base = os.path.basename(p)
            found += [{**q, "file": base} for q in technical(y, sr, info.get("bits"), "music", ceiling, True, True)[0]]
            if len(y) > sr and np.abs(y).max() > 1e-4 and np.isfinite(y).all():
                seams[base] = seam(y, sr, bars)
                found += [q for q in seam_faults(seams[base], base, bars) if q["code"] != "gap"]  # one layer may rest at the end; a hole counts in the whole mix
            if len(y) != len(t):
                found.append({"level": "fail", "code": "stem_length", "what": f"{os.path.basename(p)} has another length", "fix": "all stems need the same number of samples"})
                break
            t = t + y
        else:
            d = A.db(np.abs(t - clips[0][0]).max() + 1e-12)
            res["null_db"] = round(float(d), 1)
            if d > (-110 if len(clips[0][0]) else 0):
                found.append({"level": "fail" if d > -75 else "warn", "code": "stem_sum", "what": f"the layers do not add up to the mix ({d:.0f} dBFS)", "fix": "one shared gain curve for all layers"})
    if like and clips:
        x = clips[0][0]
        if ranges[like].get("texture"):
            q = texture(x, clips[0][1])
        else:
            many = [features(c, s) for c, s in clips]
            q = {k: float(np.median([m[k] for m in many if k in m])) for k in many[0]}
        far = against_real(q, like, ranges)
        res["like"] = like
        res["inside"] = f"{sum(k in ranges[like]['ranges'] for k in q) - len(far)} of {sum(k in ranges[like]['ranges'] for k in q)} measures inside the range of real recordings"
        for v, k, what in far[:5] if len(far) > 2 or far and far[0][0] > 1 else []:              # one or two measures just outside happen to every real clip
            found.append({"level": "warn", "code": "unlike_real", "what": what, "fix": "", "far": round(v, 1)})
    if seams:
        res["seam"] = seams
    res["findings"] = found
    return res


def learn(folder, out):
    """Ranges (3rd, 50th, 97th percentile) of every measure for each folder of recordings."""
    r = {}
    for k in sorted(os.listdir(folder)):
        d = os.path.join(folder, k)
        if not os.path.isdir(d):
            continue
        rows, files, bed = [], 0, bool({"rain", "wind", "engine", "fire", "stream", "crowd", "buzz", "room"} & set(k.split("_")))      # stream_water, electric_buzz
        for f in sorted(os.listdir(d)):
            if not f.endswith(".wav"):
                continue
            x, sr, _ = A.read(os.path.join(d, f))
            x = A.resample(x, sr, SR) if sr != SR else x
            files += 1
            if bed:
                rows += [texture(x[i:i + 5 * SR]) for i in range(0, max(1, len(x) - 5 * SR), 5 * SR)][:6]
            else:
                rows += [features(z) for z in events(x)[:5]]
        q = {}
        for m in (rows[0] if rows else {}):
            v = [z[m] for z in rows if m in z]
            if len(v) >= 8:
                q[m] = [round(float(np.percentile(v, p)), 3) for p in (3, 50, 97)]
        r[k] = {"files": files, "events": len(rows), "texture": bed, "ranges": q}
    with open(out, "w", encoding="utf-8") as g:
        json.dump(r, g, indent=0)
    return {"ok": True, "out": out, "kinds": {k: [v["files"], v["events"]] for k, v in r.items()}}


def compare(paths, ref):
    """Files or folders of a new sound against files or a folder of accepted or real recordings of the same thing."""
    pick = lambda p: sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith((".wav", ".flac", ".ogg", ".mp3"))) if os.path.isdir(p) else [p]
    new, old = middle_of([f for p in paths for f in pick(p)]), middle_of(pick(ref))
    d = against_ref(new, old)
    return {"ok": not d, "distance": round(math.sqrt(sum(v * v for v, _ in d)), 1), "different": [w for _, w in d], "new": new, "ref": old, "note": "no difference found means: go on to the human's ear, not: finished"}


def main(paths=(), like="", kind="", ceiling=None, likes=False, learn_from="", out="", ref="", over=""):
    if likes:
        d = json.load(open(RANGES, encoding="utf-8"))
        return {"ok": True, "likes": {k: f"{v['events']} events from {v['files']} recordings" for k, v in d.items()}}
    if learn_from:
        return learn(learn_from, out or RANGES)
    if not paths:
        raise ValueError("name files or folders to check")
    if ref:
        return compare(paths, ref)
    if over:
        x, sr, _ = A.read(over)
        over = (os.path.basename(over), sr, music_mask(x, sr))
    res = []
    for p in paths:
        mf = os.path.join(p, "manifest.json")
        if os.path.isdir(p) and os.path.exists(mf):
            for n, m in json.load(open(mf, encoding="utf-8")).items():
                fs = [os.path.join(p, t["file"]) for t in m["takes"]]
                gone = [f for f in fs if not os.path.exists(f)]
                if gone:
                    res.append({"name": n, "findings": [{"level": "fail", "code": "missing", "what": f"{len(gone)} files of the manifest are not there", "fix": "render again"}]})
                    continue
                music = m.get("class") == "music" or bool(m.get("stems"))
                st = [os.path.join(p, s["file"]) for s in m.get("stems", [])]
                res.append(look(n, fs, like or m.get("like", ""), kind, bool(m.get("loop")), st, ceiling if ceiling is not None else -1.5 if music else -1.0, m.get("class", ""), m.get("gens", ()), m, over))
        else:
            fs = sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith((".wav", ".flac", ".ogg", ".mp3"))) if os.path.isdir(p) else [p]
            for f in fs:
                m = (A.manifest_of(f) or ("", {}))[1]
                music = m.get("class") == "music"
                row = look(os.path.basename(f), [f], like or m.get("like", ""), kind or ("music" if music else ""), kind in ("loop", "music") or not kind and bool(m.get("loop")), (), ceiling if ceiling is not None else -1.5 if music else -1.0, m.get("class", ""), m.get("gens", ()), {**m, "stems": []}, over)
                row["findings"] = [q for q in row["findings"] if q["code"] != "few_takes"]      # one take was asked about, not the family
                res.append(row)
    bad = sum(q["level"] == "fail" for r in res for q in r["findings"])
    return {"ok": not bad, "checked": len(res), "fails": bad, "warnings": sum(q["level"] == "warn" for r in res for q in r["findings"]), "sounds": res, "not_checked": "beauty, fit to the picture, mood: only the human's ear decides"}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--like", default="")
    ap.add_argument("--kind", default="", choices=["", "sfx", "loop", "music"])
    ap.add_argument("--ceiling", type=float, default=None)
    ap.add_argument("--ref", default="", help="a real recording of the same thing, or a folder of takes the human accepted")
    ap.add_argument("--over", default="", help="music at its level in the game: is the sound heard over it")
    ap.add_argument("--likes", action="store_true")
    ap.add_argument("--learn", dest="learn_from", default="")
    ap.add_argument("--out", default="")
    A.cli(main, ap)
