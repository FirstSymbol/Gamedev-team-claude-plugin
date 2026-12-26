"""Shared sound functions: files, filters, loudness, envelopes, rooms, dynamics, pictures. numpy only, so it runs in any Python 3.10+.

Signals are float arrays (samples, channels) or (samples,), full scale 1.0, 48 kHz unless told otherwise. Filters work in the frequency
domain: with loop=True they wrap round, so a loop stays seamless through every effect. Import it; it has no command line.
"""
import json
import math
import os
import struct
import subprocess
import sys
import zlib

import numpy as np

try:
    from scipy.signal import resample_poly, sosfilt                         # ten times faster; everything works without them
except ImportError:
    sosfilt = resample_poly = None

SR = 48000
CLIPPED = []                                                                # files that write() had to cut at full scale; cli() reports them
for _s in (sys.stdout, sys.stderr):                                         # a Windows console or pipe has its own code page: one arrow or accent would end the script
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8")


# ---------------------------------------------------------------- small things
def db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-12))


def undb(d):
    return 10 ** (np.asarray(d, float) / 20)


def two(x):
    """As (samples, channels)."""
    x = np.asarray(x, float)
    return x[:, None] if x.ndim == 1 else x


def like(y, x):
    return y[:, 0] if np.ndim(x) == 1 else y


def hz(note):
    """MIDI number or name (A4, C#3, Eb5) -> frequency."""
    return 440.0 * 2 ** ((midi(note) - 69) / 12)


def midi(note):
    if isinstance(note, (int, float, np.integer, np.floating)):
        return float(note)
    k = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[note[0].upper()]
    rest = note[1:]
    while rest and rest[0] in "#b":
        k += 1 if rest[0] == "#" else -1
        rest = rest[1:]
    return 12.0 * (int(rest) + 1) + k


def out(obj):
    """Result line that other tools read."""
    print("@@JSON@@" + json.dumps(obj, ensure_ascii=False, default=lambda v: v.tolist() if hasattr(v, "tolist") else str(v)))


def cli(fn, parser):
    """Run fn(**args); an error, a wrong option too, becomes a short JSON line and exit code 1."""
    def wrong(text):
        raise ValueError(text)
    parser.error = wrong
    try:
        r = fn(**vars(parser.parse_args()))
    except Exception as e:
        t, at = e.__traceback__, ""
        while t and not isinstance(e, (ValueError, OSError)):                # not a wrong call: the place helps to repair the script or the recipe
            t, at = t.tb_next, f" ({os.path.basename(t.tb_frame.f_code.co_filename)} line {t.tb_lineno})"
        out({"ok": False, "error": f"{type(e).__name__}: {e}{at}"})
        sys.exit(1)
    if CLIPPED and isinstance(r, dict):
        r |= {"ok": False, "clipped": CLIPPED, "clipped_fix": "these files were cut at full scale: lower the level or the target loudness and render again"}
    out(r)
    sys.exit(0 if r.get("ok", True) else 2)


# ---------------------------------------------------------------- files
def read(path, sr=None, mono=False):
    """WAV directly, everything else through ffmpeg -> (samples x channels, rate, info)."""
    info = {"format": os.path.splitext(path)[1][1:].lower(), "bits": None, "loops": []}
    with open(path, "rb") as f:
        head = f.read(12)
        data = f.read() if head[:4] == b"RIFF" and head[8:] == b"WAVE" else None
    x = None
    if data is not None:
        i, fmt = 0, None
        while i + 8 <= len(data):
            tag, size = data[i:i + 4], struct.unpack("<I", data[i + 4:i + 8])[0]
            body = data[i + 8:i + 8 + size]
            if tag == b"fmt ":
                fmt = list(struct.unpack("<HHIIHH", body[:16]))
                if fmt[0] == 0xFFFE and size >= 26:
                    fmt[0] = struct.unpack("<H", body[24:26])[0]
            elif tag == b"data" and fmt:
                kind, ch, rate, _, _, bits = fmt
                if kind == 3:
                    x = np.frombuffer(body[:len(body) // (bits // 8) * (bits // 8)], "<f4" if bits == 32 else "<f8").astype(float)
                elif kind == 1 and bits == 24:
                    b = np.frombuffer(body[:len(body) // 3 * 3], np.uint8).reshape(-1, 3).astype(np.int32)
                    x = ((b[:, 0] << 8 | b[:, 1] << 16 | b[:, 2] << 24) >> 8) / 2 ** 23
                elif kind == 1:
                    x = np.frombuffer(body[:len(body) // (bits // 8) * (bits // 8)], {8: "u1", 16: "<i2", 32: "<i4"}[bits]).astype(float)
                    x = (x - 128) / 128 if bits == 8 else x / 2 ** (bits - 1)
                if x is not None:
                    x, info["bits"] = x[:len(x) // ch * ch].reshape(-1, ch), bits
            elif tag == b"smpl" and size >= 36:
                for k in range(struct.unpack("<I", body[28:32])[0]):
                    a, b = struct.unpack("<II", body[36 + 24 * k + 8:36 + 24 * k + 16])
                    info["loops"].append([a, b + 1])
            i += 8 + size + size % 2
    if x is None:
        p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate,channels", "-of", "csv=p=0", path], capture_output=True, encoding="utf-8", errors="replace")
        if p.returncode:
            raise ValueError(f"cannot read {os.path.basename(path)}: {p.stderr.strip()[:200]}")
        rate, ch = [int(v) for v in p.stdout.strip().split(",")[:2]]
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-acodec", "pcm_f32le", "-"], capture_output=True).stdout
        x = np.frombuffer(raw, "<f4").astype(float).reshape(-1, ch)
    if mono and x.shape[1] > 1:
        x = x.mean(1, keepdims=True)
    if sr and sr != rate:
        x, rate = resample(x, rate, sr), sr
    return x, rate, info


def manifest_of(path):
    """What the manifest.json beside a sound file says about it: (name, entry, the file is a layer), or None. Tells class, metric, loop and bars of a single file."""
    f = os.path.join(os.path.dirname(os.path.abspath(path)), "manifest.json")
    if os.path.exists(f):
        for n, m in json.load(open(f, encoding="utf-8")).items():
            for part in ("takes", "stems"):
                if isinstance(m, dict) and any(q.get("file") == os.path.basename(path) for q in m.get(part, [])):
                    return n, m, part == "stems"
    return None


def metric_of(m, s):
    """I or M for a manifest entry (may be empty) and a length in seconds: what the maker measured, else I for loops, beds and music, else M up to 3 s."""
    named = next((t["metric"] for t in m.get("takes", []) if t.get("metric") in ("I", "M")), "")
    return named or ("I" if m.get("loop") or m.get("stems") or m.get("class") in ("music", "ambience", "loop") else "M" if m.get("class") else "I" if s > 3 else "M")


def write(path, x, sr=SR, bits=24, loop=None):
    """PCM 16 (dithered) or 24 bit, or 32 bit float. loop = (first, end) samples is written as a sampler loop. Values over full scale are cut and noted in CLIPPED."""
    x = two(x)
    if bits == 32:
        body, kind = x.astype("<f4").tobytes(), 3
    else:
        full, kind = 2 ** (bits - 1), 1
        y = x * full
        if bits == 16:
            y = y + np.random.default_rng(0).triangular(-1, 0, 1, y.shape) * (np.abs(y) > 0).any(1, keepdims=True)
        cut = int((np.abs(x) > 1 + 1 / full).any(1).sum())
        if cut:
            CLIPPED.append({"file": os.path.basename(path), "samples": cut, "over_db": round(float(db(np.abs(x).max())), 2)})
        y = np.clip(np.round(y), -full, full - 1).astype(np.int32)
        body = y.astype("<i2").tobytes() if bits == 16 else np.stack([y & 255, y >> 8 & 255, y >> 16 & 255], -1).astype(np.uint8).tobytes()
    ch = x.shape[1]
    parts = [b"fmt " + struct.pack("<IHHIIHH", 16, kind, ch, sr, sr * ch * bits // 8, ch * bits // 8, bits), b"data" + struct.pack("<I", len(body)) + body + b"\0" * (len(body) % 2)]
    if loop:
        parts.append(b"smpl" + struct.pack("<I9I6I", 60, 0, 0, round(1e9 / sr), 60, 0, 0, 0, 1, 0, 0, 0, int(loop[0]), int(loop[1]) - 1, 0, 0))
    data = b"WAVE" + b"".join(parts)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", len(data)) + data)
    return path


def smooth_size(n):
    """Next length >= n made of 2, 3 and 5: the FFT is fast there."""
    n, best = max(int(n), 1), None
    p5 = 1
    while p5 < 2 * n:
        p3 = p5
        while p3 < 2 * n:
            v = p3 * 2 ** max(0, math.ceil(math.log2(n / p3)))
            best = v if best is None or v < best else best
            p3 *= 3
        p5 *= 5
    return best


def resample(x, a, b):
    """Band-limited change of sample rate."""
    if a == b:
        return x
    y, g = two(x), math.gcd(int(a), int(b))
    p, q = b // g, a // g
    k = smooth_size(math.ceil((len(y) + 2048) / q))
    f = np.fft.rfft(y, k * q, axis=0)
    m = k * p
    g_ = np.zeros((m // 2 + 1, y.shape[1]), complex)
    c = min(len(f), len(g_))
    g_[:c] = f[:c]
    return like(np.fft.irfft(g_, m, axis=0)[:round(len(y) * b / a)] * p / q, x)


def repitch(x, num, den):
    """Play faster or slower: num/den samples of the source per sample of the result (2/1 is an octave up)."""
    if num == den:
        return x
    return like(resample_poly(two(x), den, num, axis=0, window=("kaiser", 8.0)), x) if resample_poly else resample(x, num, den)


# ---------------------------------------------------------------- filters
def biquad(kind, f0, q=0.7071, gain=0.0, sr=SR):
    """Audio EQ cookbook: lp, hp, bp, notch, peak, low (shelf), high (shelf) -> (b, a)."""
    w = 2 * math.pi * min(f0, 0.49 * sr) / sr
    c, s, A = math.cos(w), math.sin(w), 10 ** (gain / 40)
    al = s / (2 * q)
    r = 2 * math.sqrt(A) * al
    return {
        "lp": ([(1 - c) / 2, 1 - c, (1 - c) / 2], [1 + al, -2 * c, 1 - al]),
        "hp": ([(1 + c) / 2, -1 - c, (1 + c) / 2], [1 + al, -2 * c, 1 - al]),
        "bp": ([al, 0, -al], [1 + al, -2 * c, 1 - al]),
        "notch": ([1, -2 * c, 1], [1 + al, -2 * c, 1 - al]),
        "peak": ([1 + al * A, -2 * c, 1 - al * A], [1 + al / A, -2 * c, 1 - al / A]),
        "low": ([A * (A + 1 - (A - 1) * c + r), 2 * A * (A - 1 - (A + 1) * c), A * (A + 1 - (A - 1) * c - r)], [A + 1 + (A - 1) * c + r, -2 * (A - 1 + (A + 1) * c), A + 1 + (A - 1) * c - r]),
        "high": ([A * (A + 1 + (A - 1) * c + r), -2 * A * (A - 1 + (A + 1) * c), A * (A + 1 + (A - 1) * c - r)], [A + 1 - (A - 1) * c + r, 2 * (A - 1 - (A + 1) * c), A + 1 - (A - 1) * c - r]),
    }[kind]


def freqz(b, a, f, sr=SR):
    z = np.exp(-2j * math.pi * np.asarray(f) / sr)
    return (b[0] + z * (b[1] + z * b[2])) / (a[0] + z * (a[1] + z * a[2]))


def before(y, k):
    """The loop's own end put in front of its start, so a causal filter arrives there warmed up."""
    return np.concatenate([np.take(y, np.arange(-k, 0), axis=0, mode="wrap"), y])


def sections(bands, sr=SR):
    r = []
    for k, *v in bands:
        v = [float(q) for q in v]
        if k in ("low", "high") and len(v) == 2:                       # a shelf with two numbers: Hz and dB
            v = [v[0], 0.7071, v[1]]
        if k not in ("lp4", "hp4") and len(v) > 1 and v[1] <= 0:
            raise ValueError(f"filter {k}: the second number is Q, above 0 (dB comes third)")
        if k in ("lp4", "hp4"):
            r += [biquad(k[:2], v[0], q, sr=sr) for q in (0.5412, 1.3066)]
        else:
            r.append(biquad(k, v[0], v[1] if len(v) > 1 else 0.7071, v[2] if len(v) > 2 else 0.0, sr))
    return r


def eq(x, bands, sr=SR, loop=False, tail=0.0):
    """bands: [kind, hz, q, gain_db] (q and gain optional; shelves low/high also [kind, hz, gain_db]); 'lp4'/'hp4' = 24 dB per octave. tail = seconds added for ringing."""
    y, rows = two(x), sections(bands, sr)
    pre = sr // 2 if loop else 0
    y = before(y, pre) if loop else y
    n = len(y) + round(tail * sr) * (not loop)
    if not rows:
        return x
    if sosfilt:
        q = np.array([[*b, *a] for b, a in rows])
        y = sosfilt(q / q[:, 3:4], np.pad(y, ((0, n - len(y)), (0, 0))), axis=0)
    else:
        m = smooth_size(n + sr // 2)
        f, H = np.fft.rfftfreq(m, 1 / sr), 1.0
        for b, a in rows:
            H = H * freqz(b, a, f, sr)
        y = np.fft.irfft(np.fft.rfft(y, m, axis=0) * H[:, None], m, axis=0)
    return like(y[pre:n], x)


def moving(x, gain, sr=SR, size=1024):
    """Filter that changes in time: gain(t, f) -> linear gain, for t (frames, 1) and f (1, bins)."""
    y, hop = two(x), size // 4
    pad = np.pad(y, ((size, size), (0, 0)))
    n = (len(pad) - size) // hop + 1
    w = np.sin(math.pi * (np.arange(size) + 0.5) / size)
    t = (np.arange(n) * hop + size / 2 - size) / sr
    G = gain(t[:, None], np.fft.rfftfreq(size, 1 / sr)[None])
    res = np.zeros_like(pad)
    for c in range(y.shape[1]):
        fr = np.lib.stride_tricks.sliding_window_view(pad[:, c], size)[::hop][:n] * w
        fr = np.fft.irfft(np.fft.rfft(fr, axis=1) * G, size, axis=1) * w / 2
        for k in range(4):                                                 # every fourth frame does not overlap
            part = fr[k::4]
            res[k * hop:k * hop + part.size, c] += part.ravel()
    return like(res[size:size + len(y)], x)


def convolve(x, ir, loop=False, full=True):
    """Sound through a room or a body. loop=True: the tail wraps into the start."""
    y, h = two(x), two(ir)
    k, ch, n0 = len(h) - 1 if loop else 0, max(y.shape[1], h.shape[1]), len(y)
    y = before(y, k) if loop else y
    n = len(y) + len(h) - 1
    m = smooth_size(n)
    r = np.fft.irfft(np.fft.rfft(y, m, axis=0) * np.fft.rfft(h, m, axis=0), m, axis=0)
    r = r[k:k + n0] if loop else r[:n if full else n0]
    return r if ch > 1 else like(r, x)


# ---------------------------------------------------------------- sources
def white(n, rng, ch=1):
    x = rng.standard_normal((n, ch))
    return x[:, 0] if ch == 1 else x


def noise(n, rng, slope=0.0, lo=20.0, hi=None, sr=SR, ch=1):
    """Noise with a slope in dB per octave (0 white, -3 pink, -6 brown) between lo and hi, 12 dB per octave outside; wraps round without a seam, rms 1."""
    over_ = min(n, sr // 2)
    m = n if smooth_size(n) == n else smooth_size(n + over_)                  # a prime length would take minutes
    f = np.fft.rfftfreq(m, 1 / sr)
    g = np.maximum(f, 1e-3) ** (slope / 6.0206) / np.sqrt(1 + (lo / np.maximum(f, 1e-3)) ** (4 + 2 * max(0, -slope) / 3)) / np.sqrt(1 + (f / (hi or sr)) ** 4)
    y = np.fft.irfft(np.fft.rfft(white(m, rng, max(ch, 1)).reshape(m, -1), axis=0) * g[:, None], m, axis=0)
    x = y[:n]
    if m > n:
        u = (np.arange(over_) + 0.5) / over_ * math.pi / 2
        x[:over_] = x[:over_] * np.sin(u)[:, None] + y[n:n + over_] * np.cos(u)[:, None]
    x = x / (np.sqrt((x ** 2).mean(0)) + 1e-12)
    return x[:, 0] if ch == 1 else x


def curve(points, n, sr=SR, power=1.0):
    """Line through [(second, value)]; power > 1 makes each piece start slow (falls: end slow)."""
    p = np.array(points, float)
    t = np.arange(n) / sr
    k = np.clip(np.searchsorted(p[:, 0], t, "right") - 1, 0, len(p) - 2) if len(p) > 1 else np.zeros(n, int)
    if len(p) == 1:
        return np.full(n, p[0, 1])
    a, b = p[k], p[k + 1]
    u = np.clip((t - a[:, 0]) / np.maximum(b[:, 0] - a[:, 0], 1e-9), 0, 1)
    u = np.where(b[:, 1] >= a[:, 1], u ** power, 1 - (1 - u) ** power)
    return a[:, 1] + (b[:, 1] - a[:, 1]) * u


def pulse(n, attack, decay, sr=SR, hold=0.0):
    """Rise in `attack` s, hold, then fall by 60 dB in `decay` s."""
    t = np.arange(n) / sr
    up = 0.5 - 0.5 * np.cos(math.pi * np.clip(t / max(attack, 1 / sr), 0, 1))
    return up * np.exp(-6.9078 * np.maximum(t - attack - hold, 0) / max(decay, 1e-4))


def modes(n, f, a, t60, sr=SR, phase=None, bend=0.0, bend_t=0.03):
    """Sum of ringing modes: frequencies, linear amplitudes, seconds to -60 dB. bend: the pitch starts that share higher and settles."""
    f, a, t60 = [np.broadcast_to(np.asarray(v, float), np.shape(f)).ravel() for v in (f, a, t60)]
    keep = (f > 15) & (f < 0.46 * sr) & (np.abs(a) > 1e-7)
    ph = np.zeros(len(f)) if phase is None else np.asarray(phase, float)
    f, a, t60, ph = f[keep], a[keep], np.maximum(t60[keep], 1e-4), ph[keep]
    if not len(f):
        return np.zeros(n)
    w = 2j * math.pi * f / sr - 6.9078 / (t60 * sr)                          # each mode as one complex step per sample
    B = 256                                                                  # coarse steps x fine steps = one matrix product
    K = -(-n // B)
    c0 = a * np.exp(1j * (ph + (2 * math.pi * f * bend * bend_t if bend else 0)))
    y = ((c0[None] * np.exp(np.outer(np.arange(K) * B, w))) @ np.exp(np.outer(w, np.arange(B)))).imag.ravel()[:n]
    if bend:                                                                 # the start, where the pitch still moves
        m = min(n, int(7 * bend_t * sr))
        t = np.arange(m) / sr
        warp = t + bend * bend_t * (1 - np.exp(-t / bend_t))
        y[:m] = sum(a[i] * np.exp(-6.9078 * t / t60[i]) * np.sin(2 * math.pi * f[i] * warp + ph[i]) for i in range(len(f)))
    return y


def lay(y, i, z, wrap=False):
    """Add z to y from sample i on; wrap = run over the end into the start."""
    n = len(y)
    if wrap:
        i %= n
        while len(z):
            k = min(len(z), n - i)
            y[i:i + k] += z[:k]
            z, i = z[k:], 0
    elif i < n:
        y[i:i + len(z)] += z[:n - i]
    return y


def room(size=(5, 4, 2.8), rt60=0.5, sr=SR, seed=1, damp=0.5, source=None, ear=None, ch=2, predelay=0.0):
    """Impulse response of a box-shaped room: true early reflections (image sources), then a decaying diffuse tail. Direct sound = 1 at sample 0."""
    L = np.array(size, float)
    rng = np.random.default_rng(seed)
    s = np.array(source if source is not None else L * [0.37, 0.61, 0.42])
    e = np.array(ear if ear is not None else L * [0.66, 0.33, 0.57])
    n = int(sr * (rt60 * 1.15 + 0.05))
    h = np.zeros((n, ch))
    V, S = L.prod(), 2 * (L[0] * L[1] + L[0] * L[2] + L[1] * L[2])
    r = math.sqrt(max(0.02, 1 - min(0.98, 0.161 * V / (S * max(rt60, 0.05)))))      # reflection factor that gives this decay
    d0 = np.linalg.norm(s - e)
    k = np.arange(-3, 4)
    for ix in k:
        for iy in k:
            for iz in k:
                for px in range(8):
                    p = np.array([px & 1, px >> 1 & 1, px >> 2 & 1])
                    m = np.array([ix, iy, iz])
                    order = np.abs(2 * m - p).sum()
                    if order == 0 or order > 5:
                        continue
                    q = 2 * m * L + (1 - 2 * p) * s - e
                    d = np.linalg.norm(q)
                    at = (d - d0) / 343.0 * sr
                    if at < n - 1 and at < 0.09 * sr:
                        g = r ** order * d0 / d
                        pan = 0.5 + 0.35 * q[0] / d
                        i, fr = int(at), at % 1
                        w = np.array([math.sqrt(1 - pan), math.sqrt(pan)]) * 1.4142 if ch == 2 else np.ones(1)
                        h[i] += g * (1 - fr) * w
                        h[i + 1] += g * fr * w
    t = np.arange(n) / sr
    f = np.fft.rfftfreq(n, 1 / sr)
    late = np.zeros((n, ch))
    for lo, hi, k_ in ((0, 250, 1.1), (250, 1000, 1.0), (1000, 4000, 1 - 0.30 * damp), (4000, 24000, 1 - 0.62 * damp)):       # air and soft things eat the top first
        z = np.fft.irfft(np.fft.rfft(white(n, rng, 2)[:, :ch] if ch == 2 else white(n, rng)[:, None], axis=0) * ((f >= lo) & (f < hi))[:, None], n, axis=0)
        late += z * np.exp(-6.9078 * t / (rt60 * k_))[:, None]
    mix_t = min(0.05, 0.0025 * math.sqrt(V) + 0.008)                        # the reflections grow dense about here
    late *= (1 / (1 + np.exp(-(t - mix_t) / 0.004)))[:, None]
    density = 4 * math.pi * 343.0 * d0 ** 2 / V                             # energy per second of the diffuse field against the direct sound
    e_ = (late ** 2).sum(0).mean()
    late *= math.sqrt(density * rt60 / 13.8 * math.exp(-13.8 * mix_t / rt60) / max(e_, 1e-12))
    h = eq(h, [("lp", 14000 - 8000 * damp, 0.6)], sr) + late
    h[0] += 1.0
    return np.concatenate([np.zeros((int(predelay * sr), ch)), h]) if predelay else h


# ---------------------------------------------------------------- dynamics
def over(x, k=4):
    """x at k times the rate, band-limited."""
    y = two(x)
    m = smooth_size(len(y) + 64)
    f = np.fft.rfft(y, m, axis=0)
    return np.fft.irfft(np.concatenate([f, np.zeros((m * k // 2 + 1 - len(f), y.shape[1]))]), m * k, axis=0)[:len(y) * k] * k


def drive(x, gain_db, kind="soft", mix=1.0, loop=None):
    """Saturation at 4x rate: soft (tanh), tube (uneven), hard (clip), fold. The level before and after stays about the same.
    The uneven curve pushes the wave to one side, so tube ends with a 12 Hz high-pass (G-331). loop: None = a sound that runs through both its ends is a loop."""
    y, g = over(x), undb(gain_db)
    f = {"soft": lambda v: np.tanh(v), "tube": lambda v: np.tanh(v + 0.25) - math.tanh(0.25), "hard": lambda v: np.clip(v, -1, 1), "fold": lambda v: np.sin(v)}[kind]
    z = f(y * g)
    z = np.fft.irfft(np.fft.rfft(z, smooth_size(len(z)), axis=0)[:smooth_size(len(z)) // 8 + 1], smooth_size(len(z)) // 4, axis=0)[:len(two(x))] / 4
    if kind == "tube":
        e, k = (two(x) ** 2).mean(1), SR // 100
        z = eq(z, [("hp", 12)], loop=min(e[:k].mean(), e[-k:].mean()) > .01 * e.mean() if loop is None else loop)
    z *= np.sqrt((two(x) ** 2).mean() / max((z ** 2).mean(), 1e-15))
    return like(mix * z + (1 - mix) * two(x), x)


BETWEEN = [np.sinc(np.arange(-24, 24) + 1 - q / 8) * np.kaiser(48, 7.5) for q in range(1, 8)]


def peaks(x, floor=None):
    """Per sample the highest level reached between it and the next one (8 points per sample), over all channels.
    Stretches that stay 6 dB under `floor` (default: under the loudest sample) cannot matter and keep their sample value."""
    y, k = two(x), 4096
    top = np.abs(y).max(1)
    m = -(-len(y) // k)
    q = np.pad(top, (0, m * k - len(y))).reshape(m, k).max(1)
    hot = np.flatnonzero(q >= (q.max() if floor is None else floor) * 0.5)
    for run in np.split(hot, np.flatnonzero(np.diff(hot) > 1) + 1) if len(hot) else []:
        i, j = run[0] * k, min(len(y), (run[-1] + 1) * k)
        z = np.zeros((j - i + 47, y.shape[1]))
        a, b = max(0, i - 23), min(len(y), j + 24)
        z[a - (i - 23):b - (i - 23)] = y[a:b]
        for c in range(y.shape[1]):
            for h in BETWEEN:
                top[i:j] = np.maximum(top[i:j], np.abs(np.convolve(z[:, c], h, "valid")))
    return top


def follow(level, attack, release, step):
    """Attack and release smoothing of a level curve in dB, one value per `step` seconds."""
    a, r = math.exp(-step / max(attack, 1e-5)), math.exp(-step / max(release, 1e-5))
    y, v = np.empty(len(level)), float(level[0])
    for i, q in enumerate(level):
        k = a if q > v else r
        v = q + (v - q) * k
        y[i] = v
    return y


def compress(x, threshold=-18, ratio=3.0, attack=0.010, release=0.120, knee=6.0, makeup=0.0, key=None, sr=SR):
    """Feed-forward compressor on the level of all channels together; key = another signal that drives it (ducking, sidechain)."""
    y, k = two(x), two(x if key is None else key)
    h = max(1, round(0.0005 * sr))
    m = -(-len(y) // h)
    p = np.pad(k[:len(y)] ** 2, ((0, m * h - min(len(k), len(y))), (0, 0))).reshape(m, h, -1).max(1).max(1)
    lv = 10 * np.log10(p + 1e-12)
    ov = lv - threshold
    red = np.where(ov <= -knee / 2, 0, np.where(ov >= knee / 2, ov, (ov + knee / 2) ** 2 / (2 * max(knee, 1e-6)))) * (1 - 1 / ratio)
    g = -follow(red, attack, release, h / sr) + makeup
    g = np.interp(np.arange(len(y)), np.arange(m) * h + h / 2, g)
    return like(y * undb(g)[:, None], x)


def shape(x, attack_db=0.0, sustain_db=0.0, sr=SR):
    """Transient shaper: the start of each hit and what follows it, separately."""
    y = two(x)
    h = max(1, round(0.0005 * sr))
    m = -(-len(y) // h)
    lv = 10 * np.log10(np.pad((y ** 2).max(1), (0, m * h - len(y))).reshape(m, h).max(1) + 1e-9)
    fast, slow = follow(lv, 0.0005, 0.030, h / sr), follow(lv, 0.020, 0.030, h / sr)
    late = follow(lv, 0.0005, 0.400, h / sr)
    g = attack_db * np.clip((fast - slow) / 12, 0, 1) + sustain_db * np.clip((late - lv) / 12, 0, 1)
    return like(y * undb(np.interp(np.arange(len(y)), np.arange(m) * h + h / 2, g))[:, None], x)


def sliding_min(v, k):
    """Smallest value within k samples to each side."""
    w, r = 2 * k + 1, np.pad(v, k, constant_values=np.inf)
    n = 1
    while n * 2 <= w:
        r = np.minimum(r[:-n], r[n:])
        n *= 2
    return np.minimum(r[:len(v)], r[w - n:w - n + len(v)])


def limit_curve(x, ceiling=-1.0, look=0.0015, release=0.060, sr=SR, loop=False):
    """Gain over time that keeps the true peak under the ceiling, or None when nothing has to be done."""
    y = two(x)
    n, k0 = len(y), 0
    if loop:
        k0 = min(sr // 4, n)
        y = np.concatenate([y[-k0:], y, y[:k0]])
    c = undb(ceiling - 0.05)
    pk = peaks(y, c)
    if pk.max() <= c:
        return None
    need = np.minimum(1, c / np.maximum(pk, 1e-9))
    k = max(1, int(look * sr))
    g = sliding_min(need, k)
    h = max(1, sr // 4000)                                                 # release: the gain comes back slowly
    m = -(-len(g) // h)
    gb = follow(-db(np.pad(g, (0, m * h - len(g)), mode="edge").reshape(m, h).min(1)), 1e-5, release, h / sr)
    g = np.minimum(g, undb(-np.repeat(gb, h)[:len(g)]))
    w = np.hanning(2 * k + 1)
    g = np.minimum(np.convolve(np.pad(g, k, mode="edge"), w / w.sum(), "valid"), 1)
    return g[k0:k0 + n]


def limit(x, ceiling=-1.0, look=0.0015, release=0.060, sr=SR, loop=False):
    """True-peak limiter with look-ahead: nothing between the samples passes the ceiling."""
    g = limit_curve(x, ceiling, look, release, sr, loop)
    return x if g is None else like(two(x) * g[:, None], x)


def fade(x, a=0.0, b=0.0, sr=SR):
    """Cosine fade in and out, seconds."""
    y = two(x).copy()
    for s, rev in ((a, False), (b, True)):
        k = min(len(y), round(s * sr))
        if k:
            w = (0.5 - 0.5 * np.cos(math.pi * (np.arange(k) + 0.5) / k))[:, None]
            if rev:
                y[-k:] *= w[::-1]
            else:
                y[:k] *= w
    return like(y, x)


def seam(x, cross):
    """Make a loop: the last `cross` samples are laid over the first ones with equal power; the result is that much shorter."""
    y = two(x)
    u = (np.arange(cross) + 0.5) / cross * math.pi / 2
    r = y[:-cross].copy()
    r[:cross] = y[:cross] * np.sin(u)[:, None] + y[-cross:] * np.cos(u)[:, None]
    return like(r, x)


def pan(x, p):
    """Mono to stereo with constant power, p from -1 (left) to 1 (right)."""
    a = (np.clip(p, -1, 1) + 1) * math.pi / 4
    y = two(x)[:, 0]
    return np.stack([y * np.cos(a), y * np.sin(a)], 1) * math.sqrt(2)


def wide(x, w, low=150.0, sr=SR, loop=False):
    """Stereo width: 0 mono, 1 as it is, 1.5 wider; everything below `low` Hz stays in the middle."""
    y = two(x)
    if y.shape[1] < 2:
        return x
    m, s = y.mean(1), (y[:, 0] - y[:, 1]) / 2 * w
    s = eq(s, [("hp", low, 0.7071)], sr, loop)
    return np.stack([m + s, m - s], 1)


# ---------------------------------------------------------------- measures
K1 = ([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585])       # ITU-R BS.1770, 48 kHz
K2 = ([1.0, -2.0, 1.0], [1, -1.99004745483398, 0.99007225036621])


def kweight(x, sr=SR):
    y = two(x)
    if sosfilt and sr == 48000:
        return sosfilt(np.array([[*K1[0], *K1[1]], [*K2[0], *K2[1]]]), y, axis=0)
    m = smooth_size(len(y) + sr // 2)
    f = np.minimum(np.fft.rfftfreq(m, 1 / sr), 23990)
    H = freqz(*K1, f, 48000) * freqz(*K2, f, 48000)
    return np.fft.irfft(np.fft.rfft(y, m, axis=0) * H[:, None], m, axis=0)[:len(y)]


def loudness(x, sr=SR):
    """BS.1770 / EBU R 128: integrated, loudest 400 ms, loudest 3 s, range, true peak. A clip shorter than a window counts as if silence followed."""
    y = two(x)
    e = (kweight(y, sr) ** 2).sum(1)
    hop = round(0.1 * sr)
    c = np.concatenate([[0], np.cumsum(np.concatenate([e, np.zeros(max(0, 4 * hop - len(e)) + 1)]))])

    def blocks(k):
        s = np.arange(0, max(1, len(c) - 1 - k * hop), hop)
        return (c[np.minimum(s + k * hop, len(c) - 1)] - c[s]) / (k * hop)

    def lufs(p):
        return -0.691 + 10 * math.log10(max(p, 1e-12))
    m = blocks(4)
    fine = np.arange(0, max(1, len(c) - 1 - 4 * hop), hop // 10)               # maximum with 10 ms steps
    mm = ((c[fine + 4 * hop] - c[fine]) / (4 * hop)).max()
    ab = m[m > 10 ** ((-70 + 0.691) / 10)]
    it = lufs(ab[ab > ab.mean() * 0.1].mean()) if len(ab) else -120.0
    st = blocks(30)
    sg = st[st > 10 ** ((-70 + 0.691) / 10)]
    sg = 10 * np.log10(sg[sg > sg.mean() * 0.01]) if len(sg) else np.zeros(1)
    return {"I": round(it, 2), "M": round(lufs(mm), 2), "S": round(lufs(st.max()), 2), "LRA": round(float(np.percentile(sg, 95) - np.percentile(sg, 10)), 1), "peak": round(float(db(np.abs(y).max())), 2), "tp": round(true_peak(y), 2)}


def true_peak(x):
    return float(db(peaks(x).max()))


BANDS = [25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000]


def bands(x, sr=SR, octave=3):
    """Energy per third octave (or octave=1) in dB, against the total."""
    y = two(x)
    m = smooth_size(max(len(y), sr // 4))
    p = (np.abs(np.fft.rfft(y, m, axis=0)) ** 2).sum(1)
    f = np.fft.rfftfreq(m, 1 / sr)
    c = np.array(BANDS if octave == 3 else [31.5, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000])
    k = 2 ** (1 / (2 * octave))
    cp = np.concatenate([[0], np.cumsum(p)])
    e = np.array([cp[np.searchsorted(f, v * k)] - cp[np.searchsorted(f, v / k)] for v in c])
    return c, 10 * np.log10(e / max(p.sum(), 1e-20) + 1e-12)


def spectrum(x, sr=SR):
    """Centre, spread, 85 % point (Hz), flatness 0-1 of the whole clip."""
    y = two(x).mean(1)
    m = smooth_size(max(len(y), 4096))
    p, f = np.abs(np.fft.rfft(y, m)) ** 2, np.fft.rfftfreq(m, 1 / sr)
    k = (f > 30) & (f < 16000)
    p, f = p[k] + 1e-20, f[k]
    c = float((p * f).sum() / p.sum())
    b = np.array([q.mean() for q in np.array_split(p, 256)])
    return {"centre": round(c), "spread": round(float(np.sqrt((p * (f - c) ** 2).sum() / p.sum()))), "roll85": round(float(f[np.searchsorted(np.cumsum(p), 0.85 * p.sum())])), "flat": round(float(np.exp(np.log(b).mean()) / b.mean()), 4)}


def mel(x, sr=SR, n=64, lo=50, hi=14000, win=0.025, hop=0.010, size=None):
    """Log mel spectrogram (frames, n) in dB, for pictures and for comparing sounds."""
    y = two(x).mean(1)
    w, h = round(win * sr), max(1, round(hop * sr))
    size = size or 2 ** math.ceil(math.log2(w))
    y = np.pad(y, (w // 2, w))
    fr = np.lib.stride_tricks.sliding_window_view(y, w)[::h] * np.hanning(w)
    p = np.abs(np.fft.rfft(fr, size, axis=1)) ** 2
    f = np.fft.rfftfreq(size, 1 / sr)
    e = 700 * (10 ** (np.linspace(2595 * math.log10(1 + lo / 700), 2595 * math.log10(1 + hi / 700), n + 2) / 2595) - 1)
    B = np.maximum(0, np.minimum((f[:, None] - e[:-2]) / (e[1:-1] - e[:-2]), (e[2:] - f[:, None]) / (e[2:] - e[1:-1])))
    return 10 * np.log10(p @ (B / np.maximum(B.sum(0), 1e-9)) + 1e-10)


# ---------------------------------------------------------------- pictures
def png(path, a):
    """Save an (h, w, 3) picture with values 0-1."""
    b = (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
    raw = b"".join(b"\0" + r.tobytes() for r in b)

    def part(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", b.shape[1], b.shape[0], 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(raw, 6)) + part(b"IEND", b""))
    return path


HOT = np.array([[0, 0, 0.02], [0.18, 0.04, 0.36], [0.55, 0.12, 0.42], [0.90, 0.35, 0.22], [0.99, 0.73, 0.25], [1, 1, 0.85]])


def picture(path, clips, sr=SR, w=900, h=220):
    """Wave and spectrogram of each clip, one row per clip, all on the same time and level scale. Only for sounds you made or that are CC0."""
    clips = [two(c) for c in clips]
    n = max(len(c) for c in clips)
    rows = []
    for c in clips:
        y = np.pad(c.mean(1), (0, n - len(c)))
        a = np.full((60, w, 3), 0.10)
        ed = np.linspace(0, n, w + 1).astype(int)
        for i in range(w):
            q = y[ed[i]:max(ed[i + 1], ed[i] + 1)]
            a[int(np.clip(29.5 - 29 * q.max(), 0, 59)):int(np.clip(29.5 - 29 * q.min(), 0, 59)) + 1, i] = (0.45, 0.78, 0.95)
        m = mel(np.pad(c, ((0, n - len(c)), (0, 0))), sr, 96, hop=max(0.002, n / sr / w))
        v = np.clip((m - m.max() + 80) / 80, 0, 1).T[::-1]
        v = v[np.linspace(0, len(v) - 1, h - 64).astype(int)][:, np.linspace(0, v.shape[1] - 1, w).astype(int)]
        k = v * (len(HOT) - 1)
        i = np.minimum(k.astype(int), len(HOT) - 2)
        rows += [a, HOT[i] + (HOT[i + 1] - HOT[i]) * (k - i)[..., None], np.full((4, w, 3), 0.35)]
    return png(path, np.concatenate(rows))
