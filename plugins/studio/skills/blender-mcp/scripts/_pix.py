"""_pix - pixels for pack scripts: 8/16-bit PNG in and out, colour maths, filters, drawing and labelled sheets.

numpy only, so it runs in Blender's Python (no PIL, scipy or cv2 there) and in any host Python with numpy.
Arrays are float, HxW or HxWxC, row 0 = TOP of the picture (Blender's own pixel buffer is bottom-up: load() flips it).
Colour: data maps (normal, roughness, masks) stay as stored; colour pictures are sRGB-coded unless you call lin().
"""
import os
import struct
import zlib

import numpy as np

# 5x7 bitmap font, ASCII 32..126, five column bytes per glyph, bit 0 = top row
_FONT = bytes.fromhex(
    "0000000000" "00005F0000" "0007000700" "147F147F14" "242A7F2A12" "2313086462" "3649562050" "0008070300" "001C224100" "0041221C00"
    "2A1C7F1C2A" "08083E0808" "0080703000" "0808080808" "0000606000" "2010080402" "3E5149453E" "00427F4000" "7249494946" "2141494D33"
    "1814127F10" "2745454539" "3C4A494931" "4121110907" "3649494936" "464949291E" "0000140000" "0040340000" "0008142241" "1414141414"
    "0041221408" "0201590906" "3E415D594E" "7C1211127C" "7F49494936" "3E41414122" "7F4141413E" "7F49494941" "7F09090901" "3E41415173"
    "7F0808087F" "00417F4100" "2040413F01" "7F08142241" "7F40404040" "7F021C027F" "7F0408107F" "3E4141413E" "7F09090906" "3E4151215E"
    "7F09192946" "2649494932" "03017F0103" "3F4040403F" "1F2040201F" "3F4038403F" "6314081463" "0304780403" "6159494D43" "007F414141"
    "0204081020" "004141417F" "0402010204" "4040404040" "0003070800" "2054547840" "7F28444438" "3844444428" "384444287F" "3854545418"
    "00087E0902" "18A4A49C78" "7F08040478" "00447D4000" "2040403D00" "7F10284400" "00417F4000" "7C04780478" "7C08040478" "3844444438"
    "FC18242418" "18242418FC" "7C08040408" "4854545424" "04043F4424" "3C4040207C" "1C2040201C" "3C4030403C" "4428102844" "4C9090907C"
    "4464544C44" "0008364100" "0000770000" "0041360800" "0201020402")
GLYPHS = ((np.frombuffer(_FONT, np.uint8).reshape(95, 5)[:, None, :] >> np.arange(8)[None, :, None]) & 1).astype(bool)  # 95 x 8 x 5


# ---------- PNG ----------
def save(path, a, bits=8, dither=False, seed=7, level=4):
    """Write float 0..1 (HxW, HxWx1/3/4) as PNG. bits 8 or 16; dither adds one LSB of triangular noise (8-bit normals)."""
    a = np.asarray(a, np.float64)
    a = a[..., None] if a.ndim == 2 else a
    h, w, c = a.shape
    top = (1 << bits) - 1
    v = np.clip(a, 0, 1) * top
    if dither:
        g = np.random.default_rng(seed)
        v = v + g.random(v.shape) - g.random(v.shape)
    v = np.clip(np.rint(v), 0, top).astype(">u2" if bits == 16 else np.uint8)
    raw = np.frombuffer(v.tobytes(), np.uint8).reshape(h, -1)
    bpp = c * bits // 8
    sub = raw.copy()
    sub[:, bpp:] = raw[:, bpp:] - raw[:, :-bpp]  # filter 1 (Sub): vectorises both ways
    body = np.concatenate([np.ones((h, 1), np.uint8), sub], 1).tobytes()

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, bits, {1: 0, 2: 4, 3: 2, 4: 6}[c], 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(body, level)) + chunk(b"IEND", b""))
    return path


def _own_png(path):
    """Decode a PNG whose rows use filters 0-2 only; None when it needs a full decoder."""
    with open(path, "rb") as f:
        b = f.read()
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    i, dat, head = 8, [], None
    while i < len(b):
        n, t = struct.unpack(">I4s", b[i:i + 8])
        d = b[i + 8:i + 8 + n]
        if t == b"IHDR":
            head = struct.unpack(">IIBBBBB", d)
        elif t == b"IDAT":
            dat.append(d)
        i += 12 + n
    w, h, bits, ct, _, _, inter = head
    c = {0: 1, 2: 3, 4: 2, 6: 4}.get(ct)
    if c is None or bits not in (8, 16) or inter:
        return None
    bpp = c * bits // 8
    r = np.frombuffer(zlib.decompress(b"".join(dat)), np.uint8).reshape(h, 1 + w * bpp)
    f, r = r[:, 0], r[:, 1:]
    if f.max() > 2:
        return None
    r = r.reshape(h, w, bpp).copy()
    s = f == 1
    r[s] = np.cumsum(r[s], axis=1, dtype=np.uint8)
    for y in np.where(f == 2)[0]:
        if y:
            r[y] += r[y - 1]
    if bits == 16:
        return r.reshape(h, -1).view(">u2").reshape(h, w, c).astype(np.float64) / 65535
    return r.astype(np.float64) / 255


def load(path):
    """Any picture as float 0..1 HxWxC (3 or 4 channels; grey is repeated), values as stored in the file, row 0 = top."""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    a = _own_png(path) if path.lower().endswith(".png") else None
    if a is None:
        a = _foreign(path)
    if a.shape[2] == 1:
        a = np.repeat(a, 3, 2)
    elif a.shape[2] == 2:
        a = np.concatenate([np.repeat(a[..., :1], 3, 2), a[..., 1:]], 2)
    return a


def _foreign(path):
    try:
        import bpy
    except ImportError:
        bpy = None
    if bpy:
        im = bpy.data.images.load(path, check_existing=False)
        try:
            im.colorspace_settings.name = "Non-Color"  # 16-bit PNGs are float images here but still arrive sRGB-decoded
            w, h = im.size
            n = im.channels
            p = np.empty(w * h * n, np.float32)
            im.pixels.foreach_get(p)
            return p.reshape(h, w, n)[::-1].astype(np.float64)
        finally:
            bpy.data.images.remove(im)
    try:
        import cv2
        a = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
        a = a[..., None] if a.ndim == 2 else a[..., [2, 1, 0] + ([3] if a.shape[2] == 4 else [])]
        return a.astype(np.float64) / {"uint8": 255, "uint16": 65535}.get(a.dtype.name, 1)
    except ImportError:
        from PIL import Image
        a = np.asarray(Image.open(path).convert("RGBA" if "A" in Image.open(path).getbands() else "RGB"))
        return a.astype(np.float64) / 255


# ---------- colour ----------
def lin(s):
    """sRGB code values 0..1 -> linear."""
    s = np.asarray(s, np.float64)
    return np.where(s <= 0.04045, s / 12.92, ((np.maximum(s, 0) + 0.055) / 1.055) ** 2.4)


def srgb(x):
    """Linear -> sRGB code values (no clipping above 1)."""
    x = np.maximum(np.asarray(x, np.float64), 0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def luma(x):
    """Rec.709 luminance of a linear picture."""
    return np.asarray(x)[..., :3] @ np.array([0.2126, 0.7152, 0.0722])


def lab(x):
    """Linear sRGB primaries -> CIE L*a*b* (D65)."""
    m = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    t = np.asarray(x, np.float64)[..., :3] @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(t > 216 / 24389, np.cbrt(t), (24389 / 27 * t + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def de2000(p, q):
    """CIEDE2000 difference of two L*a*b* arrays."""
    L1, a1, b1 = np.moveaxis(np.asarray(p, float), -1, 0)
    L2, a2, b2 = np.moveaxis(np.asarray(q, float), -1, 0)
    c7 = ((np.hypot(a1, b1) + np.hypot(a2, b2)) / 2) ** 7
    g = 0.5 * (1 - np.sqrt(c7 / (c7 + 25.0 ** 7)))
    a1, a2 = a1 * (1 + g), a2 * (1 + g)
    C1, C2 = np.hypot(a1, b1), np.hypot(a2, b2)
    h1, h2 = np.degrees(np.arctan2(b1, a1)) % 360, np.degrees(np.arctan2(b2, a2)) % 360
    z = C1 * C2 == 0
    dh = np.where(z, 0, (h2 - h1 + 180) % 360 - 180)
    dH = 2 * np.sqrt(C1 * C2) * np.sin(np.radians(dh / 2))
    Lm, Cm = (L1 + L2) / 2, (C1 + C2) / 2
    hm = np.where(z, h1 + h2, (h1 + ((h2 - h1 + 180) % 360 - 180) / 2) % 360)
    T = 1 - 0.17 * np.cos(np.radians(hm - 30)) + 0.24 * np.cos(np.radians(2 * hm)) + 0.32 * np.cos(np.radians(3 * hm + 6)) \
        - 0.20 * np.cos(np.radians(4 * hm - 63))
    Sl = 1 + 0.015 * (Lm - 50) ** 2 / np.sqrt(20 + (Lm - 50) ** 2)
    Sc, Sh = 1 + 0.045 * Cm, 1 + 0.015 * Cm * T
    Rt = -2 * np.sqrt(Cm ** 7 / (Cm ** 7 + 25.0 ** 7)) * np.sin(np.radians(60 * np.exp(-(((hm - 275) / 25) ** 2))))
    l, c, h = (L2 - L1) / Sl, (C2 - C1) / Sc, dH / Sh
    return np.sqrt(np.maximum(l * l + c * c + h * h + Rt * c * h, 0))


# ---------- filters ----------
def _pad(a, r, wrap):
    if wrap:
        return np.concatenate([a[-r:], a, a[:r]]) if r <= len(a) else a[np.arange(-r, len(a) + r) % len(a)]
    return a[np.clip(np.arange(-r, len(a) + r), 0, len(a) - 1)]


def _fast(n):
    """Smallest 2-3-5 number >= n: FFT lengths that run quickly."""
    while True:
        m = n
        for q in (2, 3, 5):
            while m % q == 0:
                m //= q
        if m == 1:
            return n
        n += 1


def gauss(a, sigma, wrap=False):
    """Separable Gaussian blur, sigma in pixels, any size at the same cost (FFT); wrap=True for tileable maps. Keeps float32 input."""
    a = np.asarray(a)
    a = a if a.dtype == np.float32 else a.astype(np.float64)
    if sigma <= 0:
        return a.copy()
    r = max(int(np.ceil(3 * sigma)), 1)
    x = np.arange(-r, r + 1)
    k = np.exp(-0.5 * (x / sigma) ** 2)
    k /= k.sum()
    for ax in (0, 1):
        b = _pad(np.moveaxis(a, ax, 0), r, wrap)
        n = _fast(len(b))
        g = np.zeros(n)
        g[x % n] = k
        g = np.fft.rfft(g).real.astype(a.dtype).reshape((-1,) + (1,) * (b.ndim - 1))
        a = np.moveaxis(np.fft.irfft(np.fft.rfft(b, n, axis=0) * g, n, axis=0)[r:len(b) - r], 0, ax).astype(a.dtype, copy=False)
    return a


def resize(a, h, w, wrap=False):
    """Box filter when shrinking, bilinear when growing."""
    a = np.asarray(a, np.float64)
    for ax, n in ((0, h), (1, w)):
        b = np.moveaxis(a, ax, 0)
        m = b.shape[0]
        if n == m:
            continue
        if n < m:
            c = np.concatenate([np.zeros((1,) + b.shape[1:]), np.cumsum(b, 0)])
            e = np.linspace(0, m, n + 1)
            i = np.minimum(e.astype(int), m - 1)
            f = (e - i).reshape((-1,) + (1,) * (b.ndim - 1))
            s = c[i] + b[i] * f
            b = (s[1:] - s[:-1]) * n / m
        else:
            e = (np.arange(n) + 0.5) * m / n - 0.5
            i = np.floor(e).astype(int)
            f = (e - i).reshape((-1,) + (1,) * (b.ndim - 1))
            j = (i % m, (i + 1) % m) if wrap else (np.clip(i, 0, m - 1), np.clip(i + 1, 0, m - 1))
            b = b[j[0]] * (1 - f) + b[j[1]] * f
        a = np.moveaxis(b, 0, ax)
    return a


def dilate(a, mask, px):
    """Grow the pixels under `mask` outwards by px (edge padding of a texture). Returns (array, grown mask)."""
    a = np.array(a, np.float64)
    flat = a.ndim == 2
    a = a[..., None] if flat else a
    m = np.array(mask, bool)
    for _ in range(int(px)):
        if m.all():
            break
        s, n = np.zeros_like(a), np.zeros(m.shape)
        v = a * m[..., None]
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            ys, yd = (slice(None, -dy or None), slice(dy, None)) if dy >= 0 else (slice(-dy, None), slice(None, dy))
            xs, xd = (slice(None, -dx or None), slice(dx, None)) if dx >= 0 else (slice(-dx, None), slice(None, dx))
            s[yd, xd] += v[ys, xs]
            n[yd, xd] += m[ys, xs]
        new = ~m & (n > 0)
        a[new] = s[new] / n[new][:, None]
        m |= new
    return (a[..., 0] if flat else a), m


# ---------- drawing ----------
def rgb(a):
    """HxW or HxWxC -> a writable HxWx3 copy."""
    a = np.asarray(a, np.float64)
    a = np.repeat(a[..., None], 3, 2) if a.ndim == 2 else a[..., :3]
    return np.repeat(a, 3, 2) if a.shape[2] == 1 else a.copy()


def text(a, x, y, s, color=(1, 1, 1), scale=2, back=None):
    """Draw ASCII text with its top left corner at (x, y); returns the width in pixels. Edits `a` in place."""
    idx = [min(max(ord(c), 32), 126) - 32 if ord(c) < 127 else 31 for c in str(s)]
    if not idx:
        return 0
    g = np.concatenate([np.concatenate([GLYPHS[i], np.zeros((8, 1), bool)], 1) for i in idx], 1)
    g = np.repeat(np.repeat(g, scale, 0), scale, 1)
    h, w, _ = a.shape
    y0, x0, y1, x1 = max(y, 0), max(x, 0), min(y + g.shape[0], h), min(x + g.shape[1], w)
    if y1 > y0 and x1 > x0:
        if back is not None:
            a[y0:y1, x0:x1] = back
        a[y0:y1, x0:x1][g[y0 - y:y1 - y, x0 - x:x1 - x]] = color
    return g.shape[1]


def line(a, p, q, color=(1, 1, 1), width=1):
    """Segment p -> q in pixel coordinates (x, y)."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    n = int(max(abs(q - p).max() * 2, 1)) + 1
    t = np.linspace(0, 1, n)[:, None]
    c = p + (q - p) * t
    r = (width - 1) / 2
    k = np.arange(-int(np.ceil(r)), int(np.ceil(r)) + 1) if width > 1 else np.zeros(1, int)
    for dy in k:
        for dx in k:
            if width > 2 and dx * dx + dy * dy > r * r + 0.5:
                continue
            x, y = np.rint(c[:, 0] + dx).astype(int), np.rint(c[:, 1] + dy).astype(int)
            ok = (x >= 0) & (y >= 0) & (x < a.shape[1]) & (y < a.shape[0])
            a[y[ok], x[ok]] = color
    return a


def poly(a, pts, color=(1, 1, 1), width=1, close=False, fill=None, alpha=1.0):
    """Polyline or (fill=colour) filled polygon by the even-odd rule."""
    pts = np.asarray(pts, float)
    if fill is not None and len(pts) > 2:
        x0, y0 = np.maximum(np.floor(pts.min(0)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(pts.max(0)).astype(int) + 1, (a.shape[1], a.shape[0]))
        if x1 > x0 and y1 > y0:
            X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            inside = np.zeros(X.shape, bool)
            for (ax, ay), (bx, by) in zip(pts, np.roll(pts, -1, 0)):
                if ay != by:
                    inside ^= ((ay > Y) != (by > Y)) & (X < (bx - ax) * (Y - ay) / (by - ay) + ax)
            v = a[y0:y1, x0:x1]
            v[inside] = v[inside] * (1 - alpha) + np.asarray(fill, float) * alpha
    if width:
        for i in range(len(pts) - (0 if close else 1)):
            line(a, pts[i], pts[(i + 1) % len(pts)], color, width)
    return a


def disc(a, c, r, color=(1, 1, 1)):
    x0, x1 = max(int(c[0] - r), 0), min(int(c[0] + r) + 2, a.shape[1])
    y0, y1 = max(int(c[1] - r), 0), min(int(c[1] + r) + 2, a.shape[0])
    if x1 > x0 and y1 > y0:
        X, Y = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
        a[y0:y1, x0:x1][(X - c[0]) ** 2 + (Y - c[1]) ** 2 <= r * r] = color
    return a


HEAT = np.array([[0.05, 0.05, 0.25], [0.1, 0.35, 0.8], [0.15, 0.75, 0.45], [0.95, 0.85, 0.2], [0.9, 0.15, 0.1]])


def heat(v, lo=0.0, hi=1.0):
    """Scalar array -> colour (blue low, red high)."""
    t = np.clip((np.asarray(v, float) - lo) / max(hi - lo, 1e-12), 0, 1) * (len(HEAT) - 1)
    i = np.minimum(t.astype(int), len(HEAT) - 2)
    f = (t - i)[..., None]
    return HEAT[i] * (1 - f) + HEAT[i + 1] * f


def plot(w, h, series, title="", ylim=None, xlab="", ylab="", bands=()):
    """Small line chart. series = [(name, x, y, colour)], bands = [(x, low, high, colour)] drawn behind."""
    a = np.full((h, w, 3), 0.11)
    x0, y0, x1, y1 = 56, 22, w - 10, h - 24
    xs = np.concatenate([np.asarray(s[1], float) for s in series] or [np.array([0, 1.0])])
    ys = np.concatenate([np.asarray(s[2], float) for s in series] + [np.concatenate([b[1], b[2]]) for b in bands] or [np.array([0, 1.0])])
    ys = ys[np.isfinite(ys)]
    lo, hi = ylim or ((float(ys.min()), float(ys.max())) if len(ys) else (0, 1))
    hi = hi if hi > lo else lo + 1
    lx, hx = float(xs.min()), float(xs.max()) if xs.max() > xs.min() else float(xs.min()) + 1

    def at(x, y):
        return np.stack([x0 + (np.asarray(x, float) - lx) / (hx - lx) * (x1 - x0),
                         y1 - (np.clip(np.asarray(y, float), lo, hi) - lo) / (hi - lo) * (y1 - y0)], -1)
    for b in bands:
        poly(a, np.concatenate([at(b[0], b[1]), at(b[0], b[2])[::-1]]), width=0, fill=b[3], alpha=0.35)
    for f in (0, 0.25, 0.5, 0.75, 1):
        y = y1 - f * (y1 - y0)
        line(a, (x0, y), (x1, y), (0.25, 0.25, 0.25))
        text(a, 2, int(y) - 4, f"{lo + f * (hi - lo):.3g}"[:8], (0.7, 0.7, 0.7), 1)
    for i, (name, x, y, col) in enumerate(series):
        p = at(x, y)
        ok = np.isfinite(np.asarray(y, float))
        for j in range(len(p) - 1):
            if ok[j] and ok[j + 1]:
                line(a, p[j], p[j + 1], col, 2)
        text(a, x0 + 6 + 110 * i, y0 + 2, name[:17], col, 1)
    text(a, x0, 4, title, (1, 1, 1), 2)
    text(a, x0, h - 12, f"{lx:g} .. {hx:g} {xlab}" + (f"   y: {ylab}" if ylab else ""), (0.7, 0.7, 0.7), 1)
    return a


def sheet(tiles, cols, labels=None, gap=6, back=0.16, scale=2):
    """Grid of pictures (any sizes, never resampled) with a label strip above each one."""
    tiles = [rgb(t) for t in tiles]
    lab = 8 * scale + 4 if labels else 0
    rows = [tiles[i:i + cols] for i in range(0, len(tiles), cols)]
    cw = [max(r[c].shape[1] for r in rows if c < len(r)) for c in range(min(cols, len(tiles)))]
    rh = [max(t.shape[0] for t in r) + lab for r in rows]
    a = np.full((sum(rh) + gap * (len(rows) + 1), sum(cw) + gap * (len(cw) + 1), 3), float(back))
    y = gap
    k = 0
    for r, h in zip(rows, rh):
        x = gap
        for t, w in zip(r, cw):
            if labels and k < len(labels):
                text(a, x, y + 1, str(labels[k])[: max(w // (6 * scale), 1)], (1, 0.9, 0.4), scale)
            a[y + lab:y + lab + t.shape[0], x:x + t.shape[1]] = t
            x += w + gap
            k += 1
        y += h + gap
    return a
