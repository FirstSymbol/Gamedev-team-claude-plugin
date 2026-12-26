"""_surf - texels of a baked asset as points on its surface: noise in millimetres, scan projection, streaks, height to normal.

Everything is computed in object space from the cache bake_set.py writes (T_<name>_bake.npz), so patterns run across UV seams and
keep their real size. numpy only: runs in Blender's Python and in any Python 3.10+ with numpy.
  S = Surf("maps/T_Crate_bake.json"); n = S.noise(30, 10, seed=3); g = S.grad(height_mm); m = S.streaks(source, 200)
"""
import concurrent.futures as cf
import json
import os
import sys
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _pix as px  # noqa: E402

F = np.float32
VOX = 96                 # edge of a noise volume in voxels
SHORT = 3.6              # shortest wavelength in voxels: trilinear sampling keeps it smooth
POOL = cf.ThreadPoolExecutor(4)


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def unit(a):
    return a / np.maximum(np.sqrt(dot(a, a)), 1e-12)[..., None]


def cross(a, b):
    o = np.empty(np.broadcast(a, b).shape, F)
    o[..., 0] = a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1]
    o[..., 1] = a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2]
    o[..., 2] = a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
    return o


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def chunks(fn, n, size=400_000):
    """fn(slice) -> array, run on four threads and joined."""
    s = [slice(a, min(a + size, n)) for a in range(0, n, size)]
    if not s:
        return np.empty(0, F)
    return np.concatenate(list(POOL.map(fn, s))) if len(s) > 1 else fn(s[0])


_VOL = {}


def volume(bands, seed=0):
    """Periodic random volume, one channel per entry of `bands` = [[(long, short, variance), ...], ...], wavelengths in voxels.

    Kept for the next caller with the same bands: every use reads it through its own rotation and offset, so nothing repeats.
    """
    key = tuple(tuple((round(h, 3), round(l, 3), round(float(v), 9)) for h, l, v in bb) for bb in bands)
    if key in _VOL:
        return _VOL[key]
    if "grid" not in _VOL:
        k, kz = np.fft.fftfreq(VOX).astype(F), np.fft.rfftfreq(VOX).astype(F)
        f = np.sqrt(k[:, None, None] ** 2 + k[None, :, None] ** 2 + kz[None, None] ** 2)
        w = np.where((kz == 0) | (kz == 0.5), 1, 2).astype(F)                 # how often each half-spectrum entry counts
        _VOL["grid"] = f, 1 / np.maximum(f, 1e-6) ** 3, (np.sinc(k)[:, None, None] * np.sinc(k)[None, :, None] * np.sinc(kz)[None, None]) ** 2, w
    f, slope, soft, twice = _VOL["grid"]                                       # soft: what trilinear sampling takes away
    rng, out = np.random.default_rng([seed, zlib.crc32(repr(key).encode())]), np.zeros((VOX ** 3, len(bands)), F)      # same bands, same volume, in any order
    for c, bb in enumerate(bands):
        shape, var = np.zeros(f.shape, F), sum(v for _h, _l, v in bb)
        for h, l, v in bb:
            e = np.where((f >= 1 / h) & (f <= 1 / l), slope, 0)                # even energy per octave on a cut through the volume
            shape += v * e / max(float(e.sum()), 1e-9)
        if var <= 0 or not shape.any():
            continue
        on = np.nonzero(shape)
        a = (rng.standard_normal(len(on[0]), F) + 1j * rng.standard_normal(len(on[0]), F)) * np.sqrt(shape[on])
        power = float((np.abs(a) ** 2 * np.broadcast_to(twice, f.shape)[on]).sum())      # Parseval: variance after sampling
        w = np.zeros(f.shape, np.complex64)
        w[on] = a / soft[on] * (np.sqrt(var / max(power, 1e-20)) * VOX ** 3)
        out[:, c] = np.fft.irfftn(w, (VOX,) * 3).ravel()
    if len(_VOL) > 16:
        _VOL.pop([k for k in _VOL if k != "grid"][0])
    _VOL[key] = out
    return out


def trilinear(V, q):
    """Values of the periodic volume (VOX^3, channels) at points q in voxels."""
    m = VOX

    def part(s):
        a = q[s]
        i = np.floor(a)
        f = a - i
        i = i.astype(np.int32) % m
        j = (i + 1) % m
        w = 1 - f
        out = 0
        for x, wx in ((i[:, 0] * (m * m), w[:, 0]), (j[:, 0] * (m * m), f[:, 0])):
            for y, wy in ((i[:, 1] * m, w[:, 1]), (j[:, 1] * m, f[:, 1])):
                xy, k = x + y, wx * wy
                out = out + V[xy + i[:, 2]] * (k * w[:, 2])[:, None] + V[xy + j[:, 2]] * (k * f[:, 2])[:, None]
        return out.astype(F)
    return chunks(part, len(q), 60_000)


def rotation(seed):
    q, r = np.linalg.qr(np.random.default_rng(seed + 31).standard_normal((3, 3)))
    return (q * np.sign(np.diag(r))).astype(F)


class Surf:
    """Flat arrays, one row per covered texel: P (mm, centred), N (baked world normal), ao, cav, sky, cur (1/mm), hgt (mm), part, mat, isl."""

    def __init__(self, meta):
        self.meta = json.load(open(meta, encoding="utf-8")) if isinstance(meta, str) else meta
        base = os.path.dirname(meta) if isinstance(meta, str) else ""
        z = np.load(os.path.join(base, self.meta["cache"]))
        self.res, self.mm = int(self.meta["res"]), float(self.meta["texel_mm"])
        self.i = z["texel"].astype(np.int64)
        self.n = len(self.i)
        self.P = z["pos"].astype(F)
        self.N, self.N0, self.T0 = unit(z["nor"].astype(F)), z["n0"].astype(F), z["t0"].astype(F)
        self.sg = z["sg"].astype(F)
        for k in ("ao", "cav", "sky", "cur", "hgt"):
            setattr(self, k, z[k].astype(F))
        self.part, self.mat, self.isl = z["part"].astype(np.int64), z["mat"].astype(np.int64), z["isl"].astype(np.int64)
        self.near_mask = {}
        self.at = np.full(self.res * self.res, -1, np.int64)             # sheet -> row
        self.at[self.i] = np.arange(self.n)
        self.y, self.x = self.i // self.res, self.i % self.res

    # ---------- sheet ----------
    def sheet(self, v, back=0.0):
        g = np.full((self.res * self.res,) + v.shape[1:], back, F)
        g[self.i] = v
        return g.reshape((self.res, self.res) + v.shape[1:])

    def near(self, dy, dx):
        """Row of the neighbour texel on the same UV island, or the texel itself."""
        y, x = self.y + dy, self.x + dx
        ok = (y >= 0) & (y < self.res) & (x >= 0) & (x < self.res)
        j = np.where(ok, self.at[np.where(ok, y * self.res + x, 0)], -1)
        return np.where((j >= 0) & (self.isl[j] == self.isl), j, np.arange(self.n))

    def blur(self, v, mm):
        """Average over about `mm` (Gaussian sigma). Small radii run in the sheet, large ones in space, so seams do not show."""
        v = np.asarray(v, F)
        s = mm / self.mm
        if s < 0.35:
            return v
        if s <= 10:
            k = round(s, 2)
            if k not in self.near_mask:
                self.near_mask[k] = np.maximum(px.gauss(self.sheet(np.ones(self.n, F)), s).reshape(-1)[self.i], 1e-4)
            return px.gauss(self.sheet(v), s).reshape(-1)[self.i] / self.near_mask[k]
        cell = mm
        q = (self.P - self.P.min(0)) / cell + 1
        d = np.ceil(q.max(0)).astype(int) + 3
        while np.prod(d, dtype=float) > 6e6:                              # very fine cells on a large asset
            cell *= 1.5
            q = (self.P - self.P.min(0)) / cell + 1
            d = np.ceil(q.max(0)).astype(int) + 3
        i = np.floor(q).astype(np.int64)
        f = q - i
        A, W = np.zeros(int(np.prod(d))), np.zeros(int(np.prod(d)))
        c = [(((i[:, 0] + a) * d[1] + i[:, 1] + b) * d[2] + i[:, 2] + e,
              abs(1 - a - f[:, 0]) * abs(1 - b - f[:, 1]) * abs(1 - e - f[:, 2])) for a in (0, 1) for b in (0, 1) for e in (0, 1)]
        for j, w in c:
            A += np.bincount(j, w * v, len(A))
            W += np.bincount(j, w, len(W))
        A, W = A.reshape(d), W.reshape(d)
        for ax in range(3):
            A = 0.25 * np.roll(A, 1, ax) + 0.5 * A + 0.25 * np.roll(A, -1, ax)
            W = 0.25 * np.roll(W, 1, ax) + 0.5 * W + 0.25 * np.roll(W, -1, ax)
        A = (A / np.maximum(W, 1e-9)).ravel()
        return sum(A[j] * w for j, w in c).astype(F)

    # ---------- noise ----------
    def fields(self, spec, seed=0, stretch=None, rows=None):
        """Several noises at once: {name: [(hi_mm, lo_mm, std), ...]} -> ({name: values}, {name: std that was too fine to draw}).

        Wavelengths under 2.2 texels are left out. stretch = (unit vector, factor): features `factor` times longer along that direction
        (brushing, wood grain, runs). rows limits the work to some texels.
        """
        P = self.P if rows is None else self.P[rows]
        names, fine = list(spec), 2.2 * self.mm
        lost = {k: float(np.sqrt(sum(s * s * (1 if h <= fine * 1.05 else max(np.log(fine / l), 0) / np.log(h / l)) for h, l, s in spec[k]))) for k in names}
        out = np.zeros((len(P), len(names)), F)
        use = [[(h, max(l, fine), s * s * np.log(h / max(l, fine)) / np.log(h / l)) for h, l, s in spec[k] if h > fine * 1.05] for k in names]
        if any(use) and len(P):
            if stretch is not None:
                a = np.asarray(stretch[0], F)
                P = P - (1 - 1 / stretch[1]) * (P @ a)[:, None] * a
            lo, top, ratio, lv = min(l for u in use for _h, l, _v in u), max(h for u in use for h, _l, _v in u), VOX / (3 * SHORT), 0
            while lo < top * 0.98:
                hi, k = min(lo * ratio, top), SHORT / lo                     # one volume covers about three octaves
                cut = [[(min(h, hi) * k, max(l, lo) * k, v * np.log(min(h, hi) / max(l, lo)) / np.log(h / l)) for h, l, v in u if min(h, hi) > max(l, lo) * 1.02] for u in use]
                if any(cut):
                    sd = seed * 31 + lv
                    q = P @ rotation(sd) * k + np.random.default_rng(sd + 5).uniform(0, VOX, 3).astype(F)
                    out += trilinear(volume(cut), q)
                lo, lv = hi, lv + 1
        return {k: out[:, i] for i, k in enumerate(names)}, lost

    def noise(self, hi, lo, seed=0, stretch=None, rows=None):
        """One noise of unit strength with wavelengths hi..lo in mm; None when even hi is under two texels."""
        v, _ = self.fields({"v": [(hi, lo, 1.0)]}, seed, stretch, rows)
        v = v["v"]
        s = float(v.std())
        return v / s if s > 1e-6 else None

    def bands(self, spec, seed=0, stretch=None, rows=None):
        v, lost = self.fields({"v": spec}, seed, stretch, rows)
        return v["v"], lost["v"]

    # ---------- height ----------
    def grad(self, h):
        """Gradient of a height field (mm) along the surface as a vector per texel; subtract it from the normal."""
        r, l, u, d = self.near(0, 1), self.near(0, -1), self.near(-1, 0), self.near(1, 0)
        a, b = self.P[r] - self.P[l], self.P[u] - self.P[d]
        al, be = h[r] - h[l], h[u] - h[d]
        bn, na = cross(b, self.N), cross(self.N, a)
        det = dot(a, bn)
        ok = abs(det) > 1e-9
        g = (al[:, None] * bn + be[:, None] * na) / np.where(ok, det, 1)[:, None]
        g[~ok] = 0
        s = np.sqrt(dot(g, g))
        return g * np.minimum(1, 1.5 / np.maximum(s, 1e-9))[:, None]

    def tangent_normal(self, g):
        """Baked normal tilted by the surface gradient g, in the low's MikkTSpace frame."""
        w = unit(self.N - g)
        b = self.sg[:, None] * cross(self.N0, self.T0)
        c0 = cross(b, self.N0)
        det = dot(self.T0, c0)
        m = np.stack([dot(w, c0), dot(w, cross(self.N0, self.T0)), dot(w, cross(self.T0, b))], 1) / np.where(abs(det) < 1e-9, 1e-9, det)[:, None]
        m = unit(m)
        m[:, 2] = np.maximum(m[:, 2], 0.02)
        return unit(m)

    # ---------- flow ----------
    def coarse(self, mm):
        """Every k-th texel (about `mm` apart): rows of the sample points and k."""
        k = max(int(round(mm / self.mm)), 1)
        return np.where((self.y % k == k // 2) & (self.x % k == k // 2))[0], k

    def streaks(self, source, length, step_mm=None, down=(0, 0, -1), wobble=0.25, seed=0):
        """Material carried from `source` (0..1) down along gravity, crossing seams, split into runs of uneven length; `length` = mean reach in mm."""
        step_mm = step_mm or max(2.0, 1.5 * self.mm, self.mm * np.sqrt(self.n / 60_000))
        c, k = self.coarse(step_mm)
        if len(c) < 10 or not (source > 0.02).any():
            return np.zeros(self.n, F)
        P, N, g = self.P[c], self.N[c], np.asarray(down, F)
        t = g - dot(N, g)[:, None] * N
        slope = np.sqrt(dot(t, t))
        t = t / np.maximum(slope, 1e-6)[:, None]
        h = max(step_mm, k * self.mm) * 1.2
        along = (tuple(g), 10)                                           # runs differ from one another across the flow, not along it
        nz, ln = self.noise(60, 15, seed + 900), self.noise(26, 5, seed + 901, along)
        Q = P - t * h + cross(N, t) * ((nz[c] if nz is not None else 0) * wobble * h)[:, None]
        j, w = nearest(Q, P, h * 1.1, N, N, most=4)
        go = (slope > 0.15) & (w.sum(1) > 0)
        far = length * np.clip(slope, 0.2, 1) * np.exp(0.7 * np.clip(ln[c] if ln is not None else 0, -2, 1.6))
        keep = np.where(go, np.exp(-h / far), 0).astype(F)
        src = self.blur(source, step_mm * 0.5)[c]
        s = src.copy()
        for _ in range(int(min(5 * length / h, 500))):
            new = np.maximum(s, (s[j] * w).sum(1) * keep)
            if np.abs(new - s).max() < 2e-3:
                break
            s = new
        s = np.clip(self.spread(c, np.maximum(s - src, 0), k), 0, 1)
        fine = self.noise(7, 1.8, seed + 902, along)
        return np.clip(s * (1 + 0.45 * fine) if fine is not None else s, 0, 1)

    def spread(self, c, v, k):
        """Values at the coarse rows c back to every texel (smooth, inside islands)."""
        if k == 1:
            return v
        g = np.zeros(self.res * self.res, F)
        w = np.zeros(self.res * self.res, F)
        g[self.i[c]], w[self.i[c]] = v, 1
        s = 0.62 * k
        return (px.gauss(g.reshape(self.res, self.res), s) / np.maximum(px.gauss(w.reshape(self.res, self.res), s), 1e-6)).reshape(-1)[self.i].astype(F)


def nearest(Q, P, cell, NQ=None, NP=None, per_cell=4, most=1):
    """Closest rows of P for each Q within about one cell (hash grid); opposite faces do not count.

    most=1 -> row or -1. most>1 -> (rows [n, most], weights [n, most] that sum to 1, or 0 when nothing is near).
    """
    lo = np.minimum(P.min(0), Q.min(0)) - 2 * cell
    dim = np.ceil((np.maximum(P.max(0), Q.max(0)) + 2 * cell - lo) / cell).astype(np.int64) + 1

    def code(a):
        return (a[:, 0] * dim[1] + a[:, 1]) * dim[2] + a[:, 2]
    kp = code(((P - lo) / cell).astype(np.int64))
    order = np.argsort(kp, kind="stable")
    ks = kp[order]
    iq = ((Q - lo) / cell).astype(np.int64)
    lim, n = (1.2 * cell) ** 2, np.arange(len(Q))
    best, out = np.full((len(Q), most), lim, F), np.full((len(Q), most), -1, np.int64)
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            for c in (-1, 0, 1):
                kq = code(iq + np.array([a, b, c]))
                s = np.searchsorted(ks, kq)
                for e in range(per_cell):
                    j = np.minimum(s + e, len(ks) - 1)
                    ok = ks[j] == kq
                    if not ok.any():
                        break
                    r = order[j]
                    d = P[r] - Q
                    d = dot(d, d)
                    if NQ is not None:
                        ok &= dot(NP[r], NQ) > -0.2
                    w = best.argmax(1) if most > 1 else 0
                    ok &= d < best[n, w]
                    best[n, w], out[n, w] = np.where(ok, d, best[n, w]), np.where(ok, r, out[n, w])
    if most == 1:
        return out[:, 0]
    w = np.where(out >= 0, np.maximum(1 - np.sqrt(best / lim), 0) ** 2, 0)
    return np.maximum(out, 0), (w / np.maximum(w.sum(1), 1e-9)[:, None]).astype(F)


# ---------- pictures on the surface ----------
class Scan:
    """A tileable texture set (colour, roughness, normal, optional height) with a known physical size, projected from three sides."""

    def __init__(self, spec, mm):
        self.size = float(spec["size_mm"])
        self.name = spec.get("name") or os.path.basename(os.path.dirname(spec.get("color") or spec.get("rough") or spec.get("normal") or "x/x"))
        self.maps, soft = {}, 1.0
        for k in ("color", "rough", "normal", "metal", "mask"):
            f = spec.get(k)
            if not f:
                continue
            path, _, ch = f.partition("::")                              # "arm.jpg::g" picks one channel
            a = px.load(path)[..., :3].astype(F)
            if k == "color":
                a = px.lin(a).astype(F)
            elif k != "normal":
                a = a[..., "rgb".index(ch) if ch else 0][..., None]
            h, w = a.shape[:2]
            soft = (self.size / w) / mm
            if soft < 0.6:                                               # finer than the target: average, do not skip pixels
                t = max(int(round(self.size / mm)), 8)
                a = px.resize(a, max(int(round(h * t / w)), 1), t, wrap=True).astype(F)
            self.maps[k] = a
        self.soft = soft
        if "normal" in self.maps:
            n = self.maps["normal"] * 2 - 1
            self.maps["slope"] = np.stack([-n[..., 0], -n[..., 1]], -1) / np.maximum(n[..., 2:3], 0.2)
            del self.maps["normal"]
        if "color" in self.maps:
            c = np.maximum(self.maps["color"], 1e-4)
            L = px.luma(c)
            s = c.shape[1] / 6
            flat = px.gauss(np.log2(L), s, wrap=True)                    # photo shading and slow drift out, pattern stays
            self.maps["tone"] = (np.log2(L) - flat)[..., None].astype(F)
            self.maps["tint"] = (c / L[..., None] / np.maximum((c / L[..., None]).mean((0, 1)), 1e-4)).astype(F)
            del self.maps["color"]
        for k in ("rough", "metal", "mask"):
            if k in self.maps:
                setattr(self, k + "_mean", float(self.maps[k].mean()))

    def sample(self, S, keys=None, seed=0, grain=None, sharp=8, shift=None, rows=None):
        """-> dict of flat arrays: tone (stops), tint (rgb ratio), rough, metal, mask, grad (vector for the normal)."""
        keys = [k for k in (keys or self.maps) if k in self.maps]
        P, N, part = (S.P, S.N, S.part) if rows is None else (S.P[rows], S.N[rows], S.part[rows])
        w = abs(N) ** sharp
        w /= w.sum(1)[:, None]
        w = np.where(w > 0.02, w, 0)
        w /= w.sum(1)[:, None]
        rng = np.random.default_rng(seed + 17)
        off = rng.uniform(0, 1, (int(S.part.max()) + 1, 3, 2)).astype(F) if shift is None else np.zeros((int(S.part.max()) + 1, 3, 2), F)
        out = {k: np.zeros((len(P), 3 if k in ("tint", "slope") else 1), F) for k in keys}
        axes = [((0, 1, 0), (0, 0, 1)), ((1, 0, 0), (0, 0, 1)), ((1, 0, 0), (0, 1, 0))]
        for a, (U, V) in enumerate(axes):
            m = np.where(w[:, a] > 0)[0]
            if not len(m):
                continue
            U, V = np.array(U, F), np.array(V, F)
            if grain is not None and abs(np.dot(U, grain)) > abs(np.dot(V, grain)):
                U, V = V, -U                                             # the scan's vertical runs along the grain direction
            Q, o, wm = P[m], off[part[m], a], w[m, a][:, None]
            for k in keys:
                t = self.maps[k]
                h, wd = t.shape[:2]
                x = (Q @ U / self.size + o[:, 0]) * wd - 0.5
                y = -(Q @ V / self.size + o[:, 1]) * wd - 0.5             # square pixels; the picture may be taller than wide
                v = bilinear(t, x, y)
                if k == "slope":
                    g = v[:, :1] * U + v[:, 1:2] * V                     # slope of the picture -> gradient in the projection plane
                    v = g - dot(g, N[m])[:, None] * N[m]
                out[k][m] += v * wm
        if "slope" in out:
            out["grad"] = out.pop("slope")
        return {k: (v[:, 0] if v.shape[1] == 1 else v) for k, v in out.items()}


def bilinear(t, x, y):
    h, w = t.shape[:2]
    f = t.reshape(h * w, -1)

    def part(s):
        a, b = np.floor(x[s]), np.floor(y[s])
        u, v = (x[s] - a)[:, None], (y[s] - b)[:, None]
        x0, y0 = a.astype(np.int64) % w, b.astype(np.int64) % h
        x1, y1 = (x0 + 1) % w, (y0 + 1) % h
        return ((f[y0 * w + x0] * (1 - u) + f[y0 * w + x1] * u) * (1 - v) + (f[y1 * w + x0] * (1 - u) + f[y1 * w + x1] * u) * v).astype(F)
    return chunks(part, len(x))


def scratch_tile(n, size_mm, count, length=(8, 60), width_mm=0.25, spread=1.0, angle=0.0, seed=0):
    """Tileable picture 0..1 of thin curved scratches. spread 1 = any direction, 0 = all along `angle` (radians)."""
    rng = np.random.default_rng(seed)
    a = np.zeros(n * n, F)
    k = n / size_mm
    ln = np.exp(rng.uniform(np.log(length[0]), np.log(length[1]), count)) * k
    th = angle + rng.normal(0, 1, count) * spread * 1.2
    p = rng.uniform(0, n, (count, 2))
    bend = rng.normal(0, 0.25, count)
    amp = rng.beta(1.4, 2.2, count) * 0.9 + 0.1
    w = max(width_mm * k, 0.45)
    gain = min(width_mm * k / 0.9, 1)                                    # thinner than a pixel: fainter, not wider
    for i in range(count):
        s = np.linspace(0, 1, max(int(ln[i] * 1.5), 4))
        t = th[i] + bend[i] * (s - 0.5)
        q = p[i] + np.cumsum(np.stack([np.cos(t), np.sin(t)], 1), 0) * (ln[i] / len(s))
        fade = amp[i] * np.minimum(1, 6 * np.minimum(s, 1 - s)) * (0.6 + 0.4 * np.sin(s * rng.uniform(5, 40) + i))
        r = int(np.ceil(2 * w))
        b = np.floor(q).astype(int)
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                e = ((b[:, 0] + dx - q[:, 0]) ** 2 + (b[:, 1] + dy - q[:, 1]) ** 2) / (2 * (0.6 * w) ** 2)
                np.maximum.at(a, ((b[:, 1] + dy) % n) * n + (b[:, 0] + dx) % n, (gain * fade * np.exp(-e)).astype(F))
    return a.reshape(n, n)


def tile(a, size_mm):
    """Wrap a generated picture as a Scan with one map called `mask`."""
    s = Scan.__new__(Scan)
    s.size, s.maps, s.soft, s.name = float(size_mm), {"mask": a[..., None].astype(F)}, 1.0, "tile"
    return s
