"""Learn how a real thing sounds from a recording you may use, and keep it as a small table of numbers: a print.

  python sfx_learn.py REC.wav --name oil_drum --licence cc0 --source freesound:340496 [--event 1] [--book prints.json] [--modes 48]
  python sfx_learn.py REC.wav --events                 numbers of the single events in the recording, to pick one (nothing is fitted: no --licence)
  python sfx_learn.py --list [--book prints.json]

A print holds up to 48 ringing frequencies (Hz, dB, ring time ms) and the noise of the blow in 16 bands at 8 moments. sfx_make.py plays it with
{"gen": "modal", "like": "oil_drum", "size": 1.0, "force": .8, ...}: endless takes of the real object, with other force, size, damping, bounces.
A print is made only from recordings of licence cc0 or own: fitting to licensed sounds is not allowed (build-tool rules). Exit code 2: the print does not match the recording.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aud as A  # noqa: E402
import audio_check as C  # noqa: E402

SR = A.SR
BOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "prints.json")
EDGES = [60, 130, 220, 340, 500, 720, 1000, 1400, 1950, 2700, 3700, 5000, 6700, 8900, 11600, 14500, 18500]
AT = [0.0, .003, .008, .020, .045, .100, .220, .480]                                       # moments of the noise envelope, s


def band_levels(r, sr=SR):
    """Level in dB of each band around each moment (power per band, windows grow with time)."""
    n = A.smooth_size(len(r) + 4096)
    R, f = np.fft.rfft(r, n), np.fft.rfftfreq(n, 1 / sr)
    out = np.full((len(EDGES) - 1, len(AT)), -99.0)
    for i, (lo, hi) in enumerate(zip(EDGES, EDGES[1:])):
        y = np.fft.irfft(R * ((f >= lo) & (f < hi)), n)[:len(r)]
        c = np.concatenate([[0], np.cumsum(y ** 2)])
        for j, t in enumerate(AT):
            w = max(.0025, .35 * t)
            a, b = int(max(0, t - w / 2 if j else 0) * sr), int((t + w / 2 if j else w) * sr)
            if b < len(c):
                out[i, j] = 10 * math.log10((c[b] - c[a]) / (b - a) + 1e-12)
    return out


def modes_of(z, most, sr=SR):
    """Ringing partials: candidates from two spectra, ring time from the envelope of each, strengths by least squares."""
    n = len(z)
    cand = {}
    for span in (.09, .35, 1.2):
        m = min(n, int(span * sr))
        if m < .03 * sr:
            continue
        a = int(.003 * sr)
        s = z[a:a + m] * np.hanning(2 * len(z[a:a + m]))[len(z[a:a + m]):]
        N = 1 << 17
        P = A.db(np.abs(np.fft.rfft(s, N)) + 1e-9)
        f = np.fft.rfftfreq(N, 1 / sr)
        k = np.flatnonzero((P[1:-1] > P[:-2]) & (P[1:-1] >= P[2:]) & (P[1:-1] > P.max() - 52) & (f[1:-1] > 45) & (f[1:-1] < 17500)) + 1
        for i in k:
            w = max(40.0, f[i] * .06)
            lo, hi = np.searchsorted(f, f[i] - w), np.searchsorted(f, f[i] + w)
            up = P[i] - np.median(P[lo:hi:4])
            if up > 7:
                key = round(math.log2(f[i]) * 170)                                          # within .4 %
                near = next((q for q in (key - 1, key, key + 1) if q in cand), key)
                if up > cand.get(near, (0,))[0]:
                    cand[near] = (up, f[i], P[i])
    c = sorted(cand.values(), key=lambda q: -(q[2] + .5 * q[0]))[:most * 3]
    fs = np.sort([q[1] for q in c])
    t = np.arange(n) / sr
    keep = []
    for f0 in fs:
        gap = np.abs(fs - f0)
        B = float(np.clip(np.min(gap[gap > 1]) * .45 if (gap > 1).any() else 60, 14, 70))
        w = int(sr / B)
        step = max(1, w // 12)
        ker = np.hanning(w)
        ker /= ker.sum()
        d = z * np.exp(-2j * math.pi * f0 * t)
        N = A.smooth_size(n + w)
        e = np.fft.ifft(np.fft.fft(d, N) * np.fft.fft(ker, N))[w // 2:w // 2 + n]
        L, at = A.db(np.abs(e[::step]) + 1e-9), np.arange(len(e[::step])) * step / sr
        a = int(np.searchsorted(at, .55 / B))
        if a + 4 >= len(L):
            continue
        a += int(np.argmax(L[a:a + max(2, int(.02 * sr / step))]))
        floor = np.median(L[-max(4, len(L) // 8):])
        stop = np.flatnonzero(L[a:] < max(L[a] - 24, floor + 5))
        b = a + (int(stop[0]) if len(stop) else len(L) - a)
        if b - a < 4:
            continue
        q = np.polyfit(at[a:b], L[a:b], 1)
        rough = np.std(L[a:b] - np.polyval(q, at[a:b]))
        T = -60 / q[0] if q[0] < -1 else 9
        if not .010 < T < 9 or rough > 4.5:
            continue
        ph = np.unwrap(np.angle(e[::step][a:b]))
        f1 = f0 + np.polyfit(at[a:b], ph, 1)[0] / (2 * math.pi)
        if abs(f1 - f0) < B:
            keep.append((f1, T))
    if not keep:
        return np.zeros(0), np.zeros(0), np.zeros(0), z * 0
    keep = np.array(keep)
    m = min(n, int(.5 * sr))
    y, tt = z[:m], t[:m]

    def solve(k):
        M = np.concatenate([np.exp(-6.91 * tt[:, None] / k[:, 1]) * fn(2 * math.pi * tt[:, None] * k[:, 0]) for fn in (np.cos, np.sin)], 1)
        G = M.T @ M
        G[np.diag_indices(len(G))] += 1e-3 * np.diag(G).mean()
        c = np.linalg.solve(G, M.T @ y)
        return M, c, np.hypot(c[:len(k)], c[len(k):])
    M, c, a = solve(keep)
    if len(keep) > most:                                                                     # the ones that carry the most sound
        i = np.sort(np.argsort(-(a ** 2 * keep[:, 1]))[:most])
        keep = keep[i]
        M, c, a = solve(keep)
    whole = (np.exp(-6.91 * t[:, None] / keep[:, 1]) * (c[:len(keep)] * np.cos(2 * math.pi * t[:, None] * keep[:, 0]) + c[len(keep):] * np.sin(2 * math.pi * t[:, None] * keep[:, 0]))).sum(1)
    return keep[:, 0], a, keep[:, 1], whole


def learn(x, most=48):
    m = A.two(x).mean(1)
    pk = np.abs(m).max()
    on = max(0, int(np.argmax(np.abs(m) > .04 * pk)) - 12)
    z = m[on:on + int(2.6 * SR)] / pk
    f, a, T, y = modes_of(z, most)
    ok = a > 1e-4
    f, a, T = f[ok], a[ok], T[ok]
    r = z - y
    r = r if (r ** 2).sum() < (z ** 2).sum() else z
    return {"hz": [round(float(v), 1) for v in f], "db": [round(float(v), 1) for v in A.db(a)], "ms": [round(float(v) * 1000) for v in T], "noise": [[int(round(v)) for v in row] for row in band_levels(r)], "s": round(len(z) / SR, 2)}


def play(p, n, rng, size=1.0, vary=0.0, damp=1.0, force=1.0, noise=1.0, tones=1.0):
    """Sound of a print. vary 0-1 = another point of the object is struck."""
    y = np.zeros(n)
    k = .2 / 1000 * (max(force, .03) ** -.25 - 1)                                             # a weaker blow touches longer and is duller
    dull = lambda f: 1 / np.sqrt(1 + (f * k / .30) ** 2)
    if p["hz"] and tones:
        f, a, T = np.array(p["hz"]) / size, A.undb(np.array(p["db"])), np.array(p["ms"]) / 1000 * damp
        if vary:
            q = vary / ((1 / .9 - 2) * (1 - vary) + 1)
            a = a * (1 + (rng.uniform(0, 1, len(a)) - 1) * q) / math.sqrt(1 - q + q * q / 3) * A.undb(rng.normal(0, 1.5 * vary, len(a)))
            f = f * (1 + rng.normal(0, .0015 * vary, len(f)))
            T = T * np.exp(rng.normal(0, .12 * vary, len(T)))
        ok = f < 19000
        y += A.modes(n, f[ok], (a * dull(f) * tones)[ok], T[ok], phase=rng.uniform(-math.pi, math.pi, int(ok.sum())))
    if noise:
        m = min(n, int((AT[-1] + .35) * SR))
        t = np.arange(m) / SR
        for (lo, hi), row in zip(zip(EDGES, EDGES[1:]), p["noise"]):
            d = np.array(row, float)
            if d.max() < -75 or lo / size > 19000:
                continue
            q = np.minimum(d + (rng.normal(0, 1.2 * vary) if vary else 0), 6)
            at = [0, *AT[1:]]
            L = np.interp(t / damp ** .5, [*at, at[-1] + .35], [*q, q[-1] - 45])
            y[:m] += A.noise(m, rng, 0, lo / size, min(hi / size, 20000)) * A.undb(L) * float(dull(np.array(math.sqrt(lo * hi) / size))) * noise
    return y * force


def main(rec="", name="", licence="", source="", event=1, book=BOOK, modes=48, events=False, list=False):
    d = json.load(open(book, encoding="utf-8")) if os.path.exists(book) else {}
    if list:
        return {"ok": True, "prints": {k: f"{len(v['hz'])} tones, {v['s']} s, {v['source']}" for k, v in sorted(d.items())}}
    if not rec:
        raise ValueError("name a recording, or --list")
    if not events and licence not in ("cc0", "own"):
        raise ValueError("--licence cc0 or own: nothing may be fitted to licensed or unclear recordings")
    x, sr, _ = A.read(rec)
    x = A.resample(x, sr, SR) if sr != SR else x
    ev = C.events(x)
    if events:
        return {"ok": True, "events": [{"event": i + 1, **C.features(z)} for i, z in enumerate(ev)]}
    if not name or not source:
        raise ValueError("--name and --source are needed: the register must show where the numbers come from")
    if not 1 <= event <= len(ev):
        raise ValueError(f"--event {event}: the recording has the events 1-{len(ev)}, see --events")
    p = learn(ev[event - 1], modes)
    real, made = C.features(ev[event - 1]), [C.features(play(p, int(max(.3, p["s"]) * SR), np.random.default_rng(i))) for i in range(3)]
    diff = {k: [real[k], round(float(np.median([m[k] for m in made if k in m])), 3)] for k in ("centre", "flat20", "len_ms", "purity", "high", "low", "partials", "pitch") if k in real}
    d[name] = {"source": source, "licence": licence, "event": event, **p}
    os.makedirs(os.path.dirname(os.path.abspath(book)), exist_ok=True)
    with open(book, "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(json.dumps(k) + ": " + json.dumps(v, separators=(",", ":")) for k, v in sorted(d.items())) + "\n}\n")
    ok = abs(diff["centre"][0] - diff["centre"][1]) < .6
    return {"ok": ok, "name": name, "tones": len(p["hz"]), "real_and_print": diff}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rec", nargs="?", default="")
    ap.add_argument("--name", default="")
    ap.add_argument("--licence", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--event", type=int, default=1)
    ap.add_argument("--book", default=BOOK)
    ap.add_argument("--modes", type=int, default=48)
    ap.add_argument("--events", action="store_true")
    ap.add_argument("--list", action="store_true")
    A.cli(main, ap)
