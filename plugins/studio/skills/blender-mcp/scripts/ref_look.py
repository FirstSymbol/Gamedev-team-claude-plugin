"""Read a reference picture before modelling: crops at full resolution, palette, values, size of repeating detail, key light, sizes from marked points.

Four modes, numpy only, the same file runs in Blender and in host Python; every reading carries `sure` (good, fair, low, none) and `why`:
  view     overview with a pixel grid, a 5-step value picture, and every region cut out at its own resolution (small ones enlarged x2 or x3)
  measure  per region: value range in stops, colour families in linear light with their share, repeating detail in mm
  light    direction and softness of the key light, from marked shadows or from a rough blockout; both need a solved camera (cam_match.py)
  marks    lengths of marked segments: ratios from the picture alone, mm with a known length or with a camera

Regions:  --region A=x0,y0,x1,y1   --polygon A=x,y;x,y;x,y   --mask A=file.png   or  --regions file.json
          {"regions":[{"id":"A","part":"lid","box":[..],"mm_per_px":0.3}],"neutral":{"box":[..],"albedo":0.18}}
Pixels count from the top left corner of the full-size picture. Scale: --mm-per-px 0.3 (or A=0.3), or --length x0,y0,x1,y1=120 (mm).
Neutral: --neutral x0,y0,x1,y1=0.18, a matte grey surface of known linear albedo (18 % card 0.18, white paper about 0.80).
Camera: --camera cam.json (output of cam_match.py; world in metres, Z up). Blockout: --blockout rough.obj (same world; --y-up for an OBJ exported
with Blender's default axes). Inside Blender both also take the word scene.
Shadow mark: --shadow tip;foot;shadow = a point of the object, the ground point straight below it, and the shadow of the tip on the ground, each x,y.
Penumbra: --penumbra x0,y0,x1,y1 = a line across the edge of the first marked shadow, close to its marked shadow point.
Segment mark: --mark name=x0,y0,x1,y1  with a camera add :ground (both ends on the ground) or :up (first end on the ground, second straight above it).
Examples (host Python; in Blender put the same flags after --):
  python ref_look.py view photo.jpg --region A=100,80,400,300 --out look
  python ref_look.py measure photo.jpg --region A=100,80,400,300 --neutral 20,700,220,840=0.18 --mm-per-px 0.3 --out look
  python ref_look.py light photo.jpg --camera cam.json --shadow "410,220;412,610;655,640" --penumbra 640,600,670,680 --out look
  python ref_look.py marks photo.jpg --mark height=300,80,300,900 --mark lid=210,90,390,90 --length 300,80,300,900=240 --out look
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _pix as px  # noqa: E402

LUM = np.array([0.2126, 0.7152, 0.0722])
CLIP, BLACK = 0.98, 0.02                  # code values that carry no colour any more
FIT_GOOD = 0.25                           # misfit of the blockout light fit up to which its direction can be used


def _cli(run, p):
    """The pack's CLI contract; a small copy of it for host Python, where _bpyx cannot load."""
    try:
        import _bpyx
        return _bpyx.cli(run, p)
    except ImportError:
        a = p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else None)
        try:
            res, code = run(**vars(a)), 0
        except Exception as e:
            res, code = {"ok": False, "error": f"{type(e).__name__}: {e}"}, 1
        print("@@JSON@@" + json.dumps(res, separators=(",", ":"), default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)), flush=True)
        sys.exit(code)


# ================================================================ blockout: meshes, camera, rasteriser, shadows
def read_obj(path, y_up=False):
    """[(name, vertices, faces)] of an OBJ; vertices are shared between the objects."""
    V, objs = [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            t = ln.split()
            if not t:
                continue
            if t[0] == "v":
                V.append([float(c) for c in t[1:4]])
            elif t[0] in ("o", "g"):
                objs.append((" ".join(t[1:]) or "mesh", []))
            elif t[0] == "f":
                if not objs:
                    objs.append(("mesh", []))
                i = [int(c.split("/")[0]) for c in t[1:]]
                objs[-1][1].append([k - 1 if k > 0 else len(V) + k for k in i])
    V = np.array(V, float)
    if y_up and len(V):
        V = np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1)
    return [(n, V, F) for n, F in objs if F]


def scene_blockout(names=None):
    """The same list from the open Blender scene: evaluated world-space meshes of visible (or named) objects."""
    import bpy
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for o in bpy.context.scene.objects:
        if o.type not in ("MESH", "CURVE", "SURFACE", "FONT", "META") or (o.name not in names if names else not o.visible_get()):
            continue
        e = o.evaluated_get(dg)
        me = e.to_mesh()
        if me and len(me.polygons):
            M = np.array(o.matrix_world)
            co = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", co)
            out.append((o.name, co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3], [list(p.vertices) for p in me.polygons]))
        e.to_mesh_clear()
    return out


def scene_camera(name=None, size=None):
    """cam_match-style dict of a Blender camera (default: the scene camera) for a picture of `size` pixels."""
    import bpy
    ob = bpy.data.objects[name] if name else bpy.context.scene.camera
    if ob is None or ob.type != "CAMERA" or ob.data.type != "PERSP":
        raise ValueError("need a perspective camera in the scene")
    w, h = size
    c = ob.data
    fit = c.sensor_fit if c.sensor_fit != "AUTO" else ("HORIZONTAL" if w >= h else "VERTICAL")
    f = c.lens / c.sensor_width * w if fit == "HORIZONTAL" else c.lens / (c.sensor_width if c.sensor_fit == "AUTO" else c.sensor_height) * h
    big = w if fit == "HORIZONTAL" else h
    M = np.array(ob.matrix_world.normalized())
    R = np.diag([1.0, -1.0, -1.0]) @ M[:3, :3].T
    return dict(f_px=f, principal_point=[w / 2 - c.shift_x * big, h / 2 + c.shift_y * big], R_w2c=R.tolist(), t=(-R @ M[:3, 3]).tolist(), image_size=[w, h])


def _ears(P):
    """Triangles of a simple polygon (concave allowed) by ear clipping."""
    n = len(P)
    nrm = sum(np.cross(P[i] - P[0], P[(i + 1) % n] - P[0]) for i in range(n))
    ax = int(np.argmax(np.abs(nrm)))
    q, s = np.delete(P, ax, 1), (1 if nrm[ax] > 0 else -1) * (-1 if ax == 1 else 1)

    def area(a, b, c):
        return s * ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
    idx, out = list(range(n)), []
    while len(idx) > 3:
        for k in range(len(idx)):
            a, b, c = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            if area(q[a], q[b], q[c]) > 0 and not any(min(area(q[a], q[b], q[m]), area(q[b], q[c], q[m]), area(q[c], q[a], q[m])) >= 0 for m in idx if m not in (a, b, c)):
                out.append((a, b, c))
                idx.pop(k)
                break
        else:
            break                                                    # degenerate rest: fan it
    return out + [(idx[0], idx[k], idx[k + 1]) for k in range(1, len(idx) - 1)]


def triangulate(V, F, crease=40.0):
    """Triangles (m,3) and corner normals (m,3,3), smooth where neighbouring faces differ by less than `crease` degrees."""
    fn, tri, tf = np.zeros((len(F), 3)), [], []
    for i, f in enumerate(F):
        P = V[f]
        for k in range(1, len(f) - 1):
            fn[i] += np.cross(P[k] - P[0], P[k + 1] - P[0])
        for t in (_ears(P) if len(f) > 4 else [(0, k, k + 1) for k in range(1, len(f) - 1)]):
            tri.append([f[j] for j in t])
            tf.append(i)
    u = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-30)
    near = {}
    for i, f in enumerate(F):
        for v in f:
            near.setdefault(v, []).append(i)
    c, N, seen = math.cos(math.radians(crease)), np.zeros((len(tri), 3, 3)), {}
    for t, (vs, f) in enumerate(zip(tri, tf)):
        for k, v in enumerate(vs):
            if (v, f) not in seen:
                g = near[v]
                w = fn[g][u[g] @ u[f] > c].sum(0)
                seen[v, f] = w / max(np.linalg.norm(w), 1e-30)
            N[t, k] = seen[v, f]
    return np.array(tri), N


class Geometry:
    """Blockout seen through the solved camera: per-pixel part, position, normal, and shadows of it."""

    def __init__(self, objs, cam):
        if not objs:
            raise ValueError("the blockout has no faces")
        self.R, self.t = np.array(cam["R_w2c"], float), np.array(cam["t"], float).ravel()
        self.f, self.pp, self.size = float(cam["f_px"]), cam["principal_point"], cam["image_size"]
        self.eye = -self.R.T @ self.t
        self.names, T, N, I = [o[0] for o in objs], [], [], []
        for i, (_, V, F) in enumerate(objs):
            tr, no = triangulate(V, F)
            T.append(V[tr])
            N.append(no)
            I.append(np.full(len(tr), i))
        self.T, self.N, self.I = np.concatenate(T), np.concatenate(N), np.concatenate(I)
        self.ground = self._ground()

    def _ground(self):
        """Index of the floor: named ground/floor/table, or a flat horizontal part below everything and wider than the rest. -1 = none."""
        for i, n in enumerate(self.names):
            if any(w in n.lower() for w in ("ground", "floor", "table")):
                return i
        lo = [self.T[self.I == i].reshape(-1, 3).min(0) for i in range(len(self.names))]
        hi = [self.T[self.I == i].reshape(-1, 3).max(0) for i in range(len(self.names))]
        for i in range(len(self.names)):
            size, rest = hi[i] - lo[i], [j for j in range(len(self.names)) if j != i]
            if rest and size[2] < .05 * size[:2].min() and all(hi[i][2] <= lo[j][2] + .05 * (hi[j] - lo[j]).max() and size[:2].min() > (hi[j] - lo[j])[:2].max() for j in rest):
                return i
        return -1

    def raster(self, step=1, window=None):
        """Part id (-1 = nothing), position, normal towards the camera and view vector for every `step`-th pixel of a window (x0, y0, x1, y1)."""
        wx, wy, x1, y1 = window or (0, 0, self.size[0], self.size[1])
        w, h = max(int((x1 - wx) // step), 1), max(int((y1 - wy) // step), 1)
        cam = self.T @ self.R.T + self.t
        near = 1e-3 * float(np.median(np.abs(cam[..., 2]))) + 1e-12
        zb, idb, nb = np.zeros((h, w)), np.full((h, w), -1), np.zeros((h, w, 3))
        for tri, no, i in zip(cam, self.N, self.I):
            front = tri[:, 2] > near
            if not front.any():
                continue
            polys = [(tri, no)]
            if not front.all():                                       # clip against the near plane
                P, M = [], []
                for a in range(3):
                    b = (a + 1) % 3
                    if front[a]:
                        P.append(tri[a])
                        M.append(no[a])
                    if front[a] != front[b]:
                        s = (near - tri[a, 2]) / (tri[b, 2] - tri[a, 2])
                        P.append(tri[a] + s * (tri[b] - tri[a]))
                        M.append(no[a] + s * (no[b] - no[a]))
                polys = [(np.array([P[0], P[k], P[k + 1]]), np.array([M[0], M[k], M[k + 1]])) for k in range(1, len(P) - 1)]
            for p, m in polys:
                x = (self.f * p[:, 0] / p[:, 2] + self.pp[0] - wx) / step - .5
                y = (self.f * p[:, 1] / p[:, 2] + self.pp[1] - wy) / step - .5
                a0, a1 = max(math.ceil(x.min()), 0), min(math.floor(x.max()), w - 1)
                b0, b1 = max(math.ceil(y.min()), 0), min(math.floor(y.max()), h - 1)
                d = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
                if a1 < a0 or b1 < b0 or abs(d) < 1e-12:
                    continue
                X, Y = np.meshgrid(np.arange(a0, a1 + 1), np.arange(b0, b1 + 1))
                l1 = ((X - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (Y - y[0])) / d
                l2 = ((x[1] - x[0]) * (Y - y[0]) - (X - x[0]) * (y[1] - y[0])) / d
                l0 = 1 - l1 - l2
                iz = l0 / p[0, 2] + l1 / p[1, 2] + l2 / p[2, 2]
                sl = (slice(b0, b1 + 1), slice(a0, a1 + 1))
                ok = (l0 >= -1e-9) & (l1 >= -1e-9) & (l2 >= -1e-9) & (iz > zb[sl])
                if ok.any():
                    zb[sl][ok], idb[sl][ok] = iz[ok], i
                    nb[sl][ok] = (l0[ok, None] * m[0] / p[0, 2] + l1[ok, None] * m[1] / p[1, 2] + l2[ok, None] * m[2] / p[2, 2]) / iz[ok, None]
        ys, xs = np.mgrid[0:h, 0:w]
        ray = np.stack([((xs + .5) * step + wx - self.pp[0]) / self.f, ((ys + .5) * step + wy - self.pp[1]) / self.f, np.ones((h, w))], -1)
        P = (ray / np.where(zb > 0, zb, np.nan)[..., None] - self.t) @ self.R
        V = -(ray @ self.R)
        V /= np.linalg.norm(V, axis=-1, keepdims=True)
        N = nb / np.maximum(np.linalg.norm(nb, axis=-1, keepdims=True), 1e-12)
        N[(N * V).sum(-1) < 0] *= -1
        return idb, P, N, V

    def points(self, n, seed=0):
        """Random points on every surface but the ground, evenly by area: the things that cast shadows."""
        T = self.T[self.I != self.ground] if self.ground >= 0 and len(self.names) > 1 else self.T
        a = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
        r = np.random.default_rng(seed)
        k = r.choice(len(T), n, p=a / a.sum())
        u, v = r.random(n), r.random(n)
        f = u + v > 1
        u[f], v[f] = 1 - u[f], 1 - v[f]
        return T[k, 0] + u[:, None] * (T[k, 1] - T[k, 0]) + v[:, None] * (T[k, 2] - T[k, 0])


def _axes(d):
    a = np.array([0, 0, 1.0]) if abs(d[2]) < .9 else np.array([1.0, 0, 0])
    u = np.cross(a, d)
    u /= np.linalg.norm(u)
    return u, np.cross(d, u)


def shadow(Q, X, src, c, rad, cells=64, bias=2.5):
    """Share of the light from the point `src` that reaches receivers X past the occluder points Q (centre c, radius rad): 0..1, soft by one cell."""
    ax = c - src
    dist = np.linalg.norm(ax)
    ax = ax / dist
    B = np.stack([*_axes(ax), ax], 1).astype(np.float32)
    q, x = (Q - src).astype(np.float32) @ B, (X - src).astype(np.float32) @ B
    t = rad * 1.05 / dist
    h, n = 2 * t / cells, cells + 4
    qz = np.maximum(q[:, 2], 1e-3 * dist)
    iu, iv = (np.clip((q[:, k] / qz + t) / h + 2, 0, n - 1).astype(int) for k in (0, 1))
    z = np.full(n * n, np.float32(1e30))
    o = np.argsort(-qz)
    z[(iv * n + iu)[o]] = qz[o]                                      # repeated cells keep the last value written: the nearest
    z = z.reshape(n, n)
    xz = np.maximum(x[:, 2], 1e-3 * dist)
    fu, fv = (x[:, 0] / xz + t) / h + 1.5, (x[:, 1] / xz + t) / h + 1.5
    i0, j0 = np.floor(fu).astype(int), np.floor(fv).astype(int)
    ok = (i0 >= 0) & (j0 >= 0) & (i0 < n - 1) & (j0 < n - 1) & (x[:, 2] > 0)
    lit = np.ones(len(X), np.float32)
    i, k, wu, wv, lim = i0[ok], j0[ok], (fu - i0)[ok], (fv - j0)[ok], xz[ok] - bias * h * dist
    lit[ok] = (z[k, i] > lim) * (1 - wu) * (1 - wv) + (z[k, i + 1] > lim) * wu * (1 - wv) + (z[k + 1, i] > lim) * (1 - wu) * wv + (z[k + 1, i + 1] > lim) * wu * wv
    return lit


# ================================================================ light: one key plus a smooth fill
def _sphere(n):
    i = np.arange(n) + .5
    z, p = 1 - 2 * i / n, math.pi * (1 + 5 ** .5) * i
    r = np.sqrt(1 - z * z)
    return np.stack([r * np.cos(p), r * np.sin(p), z], 1)


def sh2(D):
    """Second-order spherical harmonics (not normalised): enough for any light that reaches a matte surface."""
    x, y, z = np.moveaxis(np.asarray(D, float), -1, 0)
    return np.stack([np.ones_like(x), x, y, z, x * y, y * z, x * z, x * x - y * y, 3 * z * z - 1], -1)


def _boxmean(a, k):
    h, w = a.shape[0] // k, a.shape[1] // k
    return a[:h * k, :w * k].reshape(h, k, w, k, -1).mean((1, 3))


def lobe(N, V, L, alpha):
    """GGX highlight of a facing-irradiance-1 light: D / (4 N.V), without Fresnel."""
    H = V + L
    H = H / np.maximum(np.linalg.norm(H, axis=-1, keepdims=True), 1e-9)
    c = np.clip((N * H).sum(-1), 0, 1)
    a2 = alpha * alpha
    return a2 / (math.pi * (c * c * (a2 - 1) + 1) ** 2) / (4 * np.maximum((N * V).sum(-1), .12)) * ((N * L).sum(-1) > 0)


class LightFit:
    """Least-squares light from region pixels: I = albedo(part) * (key(direction, size, distance) with cast shadows + smooth fill) + highlight(part).

    The key is found by trying directions all over the sky; the fill is second-order spherical harmonics seen past the object, plus light from below.
    Pixels that no matte surface explains (texture, reflections) lose their weight.
    """
    ROBUST = .22

    def __init__(self, img, geo, n_rec=2800, n_dir=900, long=240, seed=0):
        self.geo = geo
        self.step = k = max(int(round(max(img.shape[:2]) / long)), 1)
        I, clip = _boxmean(img, k), _boxmean((img.max(2) > px.lin(CLIP)).astype(float)[..., None], k)[..., 0] > .02
        part, P, N, V = geo.raster(k)
        h, w = min(I.shape[0], part.shape[0]), min(I.shape[1], part.shape[1])
        I, clip, part, P, N, V = (a[:h, :w] for a in (I, clip, part, P, N, V))
        edge = np.zeros((h, w), bool)                                # a blockout is never exact at its borders
        for d in (1, 2):
            for dy, dx in ((0, d), (d, 0), (0, -d), (-d, 0), (d, d), (-d, -d), (d, -d), (-d, d)):
                edge |= np.roll(part, (dy, dx), (0, 1)) != part
        ok = (part >= 0) & ~edge
        if (ok & (part != geo.ground)).sum() < 60:
            raise ValueError("the blockout does not project into the picture (or is tiny there): check axes (--y-up), units and that the camera was solved in the same frame")
        self.Q = geo.points(9000)
        self.c = (self.Q.min(0) + self.Q.max(0)) / 2
        self.rad = float(np.linalg.norm(self.Q - self.c, axis=1).max())
        r, ids, pick = np.random.default_rng(seed), np.unique(part[ok]), []
        g = geo.ground
        for i in ids:
            y, x = np.nonzero(ok & (part == i))
            m = int(n_rec * (.5 if i == g else .5 / max(len(ids) - (g in ids), 1)))
            if len(y) > m:
                q = np.ones(len(y))
                if i == g:                                           # three quarters of the ground points close to the object: its shadow is there
                    near = np.linalg.norm((P[y, x] - self.c)[:, :2], axis=1) < 2.5 * self.rad
                    if near.any() and not near.all():
                        q = np.where(near, 3 / near.sum(), 1 / (~near).sum())
                j = r.choice(len(y), min(m, len(y)), replace=False, p=q / q.sum())
                y, x = y[j], x[j]
            pick.append(np.stack([y, x], 1))
        self.yx = np.concatenate(pick)
        y, x = self.yx.T
        self.I, self.P, self.N, self.V, self.clip = I[y, x], P[y, x], N[y, x], V[y, x], clip[y, x]
        self.ids, self.g = np.unique(part[y, x], return_inverse=True)
        self.ng = len(self.ids)
        self.D = _sphere(n_dir)
        self.up = self.D[:, 2] > -.02 if g >= 0 else np.ones(n_dir, bool)
        far = 400 * self.rad
        S = np.stack([shadow(self.Q, self.P, self.c + d * far, self.c, self.rad) for d in self.D], 1)
        self.T = (np.maximum(self.N @ self.D.T, 0) * S / math.pi).astype(np.float32)
        self.F = self.fill_columns(self.T)
        L = self.I @ LUM
        self.med = np.maximum([np.median(L[self.g == j]) for j in range(self.ng)], 1e-6)
        self.y = L / self.med[self.g]
        n = np.bincount(self.g, minlength=self.ng)
        share = np.where(self.ids == g, .5, .5 / max(self.ng - (g in self.ids), 1))
        w = np.where(self.clip, 0, 1.0) * (share / n)[self.g]
        self.bw = w / w.sum()
        self.matte = self.ids == g

    def fill_columns(self, T):
        """Transport of the smooth fill: 9 harmonics over the open sky, plus one column for everything below the horizon."""
        dw = 4 * math.pi / len(self.D)
        B = sh2(self.D)
        cols = [T[:, self.up] @ B[self.up, k] * dw for k in range(9)]
        if (~self.up).any():
            cols.append(T[:, ~self.up].sum(1) * dw)
        return np.stack(cols, 1).astype(float)

    def key(self, d, soft, dist, P=None, N=None, n=None):
        """Irradiance / pi from a round light of `soft` degrees across at `dist` object radii (1 at the object's centre when facing it)."""
        P, N = (self.P, self.N) if P is None else (P, N)
        n = n or (6 if soft < 5 else 12)
        d = d / np.linalg.norm(d)
        u, v = _axes(d)
        k = np.arange(n) + .5
        rr, ph, R = math.tan(math.radians(min(soft, 150) / 2)) * np.sqrt(k / n), k * 2.39996323, dist * self.rad
        out = np.zeros(len(P))
        for a, b in zip(rr * np.cos(ph), rr * np.sin(ph)):
            S = self.c + (d + a * u + b * v) * R
            L = S - P
            q = np.linalg.norm(L, axis=1)
            out += np.maximum((N * L).sum(1) / q, 0) * (R / q) ** 2 * shadow(self.Q, P, S, self.c, self.rad)
        return out / n / math.pi

    def cost(self, K, S=None, iters=8):
        """Solve light strengths, part albedos and highlight strengths for one key; robust misfit 0..1."""
        X0 = np.concatenate([K.reshape(len(K), -1), self.F], 1)
        m, g, ng, y0 = X0.shape[1] - self.F.shape[1], self.g, self.ng, self.y
        sc = np.sqrt((self.bw[:, None] * X0 * X0).sum(0)) + 1e-12
        X0 = X0 / sc
        rg = np.full(X0.shape[1], 2e-3)
        rg[0], rg[1:m], rg[m] = 0, 2e-2, 1e-4
        S = np.zeros(len(y0)) if S is None else S
        a, s, w = np.ones(ng), np.zeros(ng), self.bw
        for _ in range(iters):
            X, y = X0 * a[g][:, None], y0 - s[g] * S
            Xw = X * w[:, None]
            A, b = Xw.T @ X + np.diag(rg), Xw.T @ y
            c = np.linalg.solve(A, b)
            if c[0] < 0:
                c = np.r_[np.zeros(m), np.linalg.solve(A[m:, m:], b[m:])]
            e = X0 @ c
            ee, eS, SS, ey, Sy = (np.bincount(g, w * q, ng) for q in (e * e, e * S, S * S, e * y0, S * y0))
            SS = SS + 1e-9
            det = ee * SS - eS * eS
            a = np.where(det > 1e-12, (SS * ey - eS * Sy) / np.maximum(det, 1e-12), 0)
            s = np.where(det > 1e-12, (ee * Sy - eS * ey) / np.maximum(det, 1e-12), 0)
            bad = (s <= 0) | (a <= 0)
            a = np.clip(np.where(bad, ey / np.maximum(ee, 1e-12), a), .03, 30)
            s = np.where(bad, 0, s)
            k = np.exp(np.log(a).mean())
            a = a / k
            r2 = ((y0 - e * a[g] - s[g] * S) / self.ROBUST) ** 2
            w = self.bw / (1 + r2)
        return float((self.bw * r2 / (1 + r2)).sum()) + (.05 if c[0] <= 0 else 0), dict(c=c / sc, a=a, s=s, e=e)    # no key at all is no answer

    def spots(self, d, dist, alpha):
        """Highlight column for a key at direction d (parts only: the ground stays matte)."""
        L = self.c + d / np.linalg.norm(d) * dist * self.rad - self.P
        L /= np.linalg.norm(L, axis=1, keepdims=True)
        v = lobe(self.N, self.V, L, alpha) * ~self.matte[self.g]
        return v * shadow(self.Q, self.P, self.c + d / np.linalg.norm(d) * dist * self.rad, self.c, self.rad)

    def seeds(self):
        """Light directions suggested by highlights: mirror directions of the brightest pixels of each curved part."""
        out, L = [], self.I @ LUM
        for j in range(self.ng):
            m = np.nonzero((self.g == j) & (L > 1.8 * self.med[j]))[0]
            if self.matte[j] or len(m) < 4 or len(m) > .25 * (self.g == j).sum():
                continue
            m = m[np.argsort(-L[m])[:60]]
            d = 2 * (self.N[m] * self.V[m]).sum(1, keepdims=True) * self.N[m] - self.V[m]
            n = (d @ d.T > math.cos(math.radians(14))).sum(1)
            k = int(np.argmax(n))
            q = d[d @ d[k] > math.cos(math.radians(14))].mean(0)
            q /= np.linalg.norm(q)
            if n[k] >= 4 and (self.geo.ground < 0 or q[2] > .05):
                out.append(q)
        return out

    def solve(self, starts=3):
        """Full search. Returns the light in world space and keeps the misfit map for the error estimate."""
        sel = self.up & (self.D[:, 2] < .995)
        Dk = self.D[sel]
        W = np.exp((Dk @ Dk.T - 1) / (2 * math.radians(5) ** 2))
        K = (self.T[:, sel] @ (W / W.sum(1, keepdims=True)).T.astype(np.float32)).astype(float)
        q = np.clip((self.P - self.c) / self.rad, -4, 4)
        lb = np.stack([lobe(self.N, self.V, np.broadcast_to(d, self.N.shape), .22) for d in Dk], 1) * ~self.matte[self.g][:, None] * (K > 0)
        self.score = np.array([self.cost(np.stack([K[:, j], K[:, j] * q[:, 0], K[:, j] * q[:, 1]], 1), lb[:, j])[0] for j in range(len(Dk))])
        self.Dk = Dk
        cand = []
        for d in [Dk[j] for j in np.argsort(self.score)[:120]]:
            if all(d @ c < math.cos(math.radians(16)) for c in cand):
                cand.append(d)
            if len(cand) == starts:
                break
        cand += [d for d in self.seeds() if all(d @ c < math.cos(math.radians(7)) for c in cand)][:2]
        cand = sorted(((self.total(d, 9.0, 8.0, .22)[0], d) for d in cand), key=lambda r: r[0])
        self.res = []
        for c, d in cand[:3]:                                        # skip a start that lies next to an optimum already found
            if not any(d @ (r[1] / np.linalg.norm(r[1])) > math.cos(math.radians(12)) for r in self.res):
                self.res.append(self.refine(d))
        self.res.sort(key=lambda r: r[0])
        return self.res[0]

    def total(self, d, soft, dist, alpha, iters=12):
        c, r = self.cost(self.key(d, soft, dist), self.spots(d, dist, alpha), iters)
        el = math.degrees(math.asin(np.clip(d[2] / np.linalg.norm(d), -1, 1)))
        return c + (.04 * max(0, (10 - el) / 10) if self.geo.ground >= 0 else 0) + .004 * max(0, 3 / dist - .5), r    # weak habit: keys are rarely at the horizon or in your face

    def key_share(self):
        """Share of the light on the best lit pixels that comes from the key: near 0 the direction means nothing."""
        _, d, soft, dist, al = self.res[0]
        q = self.total(d, soft, dist, al)[1]
        K = self.key(d, soft, dist) * q["c"][0]
        m = K >= np.percentile(K, 75)
        return float(np.median(K[m] / np.maximum(q["e"][m], 1e-9)))

    def refine(self, d):
        """Pattern search over direction, size, distance and highlight width; a move that helped is tried again first."""
        soft, dist, al, step, last = 9.0, 8.0, .22, 9.0, None
        c = self.total(d, soft, dist, al)[0]
        while step > .9:
            u, v = _axes(d)
            f = 1.7 if step > 4 else 1.35 if step > 2 else 1.18
            moves = [(1, 0, 1, 1, 1), (-1, 0, 1, 1, 1), (0, 1, 1, 1, 1), (0, -1, 1, 1, 1), (0, 0, 1, f, 1), (0, 0, 1, 1 / f, 1), (0, 0, f, 1, 1), (0, 0, 1 / f, 1, 1), (0, 0, 1, 1, f), (0, 0, 1, 1, 1 / f)]
            better = False
            for m in ([last] if last else []) + [m for m in moves if m != last]:
                dd = d + math.tan(math.radians(step)) * (m[0] * u + m[1] * v)
                dd, ss, rr, aa = dd / np.linalg.norm(dd), soft * m[2], dist * m[3], al * m[4]
                if not (.6 < ss < 90 and 1.8 < rr < 60 and .03 < aa < .8 and (self.geo.ground < 0 or dd[2] > .03)):
                    continue
                e = self.total(dd, ss, rr, aa)[0]
                if e < c - 1e-5:
                    c, d, soft, dist, al, last, better = e, dd, ss, rr, aa, m, True
                    if m[0] or m[1]:
                        break                                        # the axes turned with the direction
            if not better:
                step /= 2
                last = None
        return c, d, soft, dist, al



def camera_angles(d, cam):
    """World direction -> (azimuth, elevation) relative to the camera: azimuth 0 = from behind the camera, + = from the right of the picture."""
    R = np.array(cam["R_w2c"], float)
    f = R[2] * [1, 1, 0]
    if np.linalg.norm(f) < 1e-3:                                     # camera looks straight down: use the picture's up direction
        f = -R[1] * [1, 1, 0]
    f = f / np.linalg.norm(f)
    r = np.array([f[1], -f[0], 0])
    return math.degrees(math.atan2(d @ r, -(d @ f))), math.degrees(math.asin(np.clip(d[2], -1, 1)))


# ================================================================ regions
def _nums(s):
    return [float(v) for v in str(s).replace(" ", "").split(",")]


def _named(items):
    """["A=1,2,3"] -> {"A": "1,2,3"}; one bare value applies to every region (key None)."""
    out = {}
    for s in items or ():
        k, _, v = str(s).rpartition("=")
        out[k or None] = v
    return out


def _box(b, size, what):
    x0, y0, x1, y1 = (int(round(v)) for v in b)
    x0, x1, y0, y1 = max(min(x0, x1), 0), min(max(x0, x1), size[0]), max(min(y0, y1), 0), min(max(y0, y1), size[1])
    if x1 - x0 < 6 or y1 - y0 < 6:
        raise ValueError(f"{what}: the box {list(b)} is smaller than 6 px or outside the {size[0]}x{size[1]} picture")
    return [x0, y0, x1, y1]


def read_regions(size, regions=None, region=None, polygon=None, mask=None, neutral=None, mm_per_px=None, length=None):
    """Regions with box, inside mask and scale, plus the neutral {box, albedo} or None."""
    doc = regions or {}
    if isinstance(doc, str):
        with open(doc, encoding="utf-8") as f:
            doc = json.load(f)
    if isinstance(doc, list):
        doc = {"regions": doc}
    items = [dict(r) for r in doc.get("regions", [])]
    items += [dict(id=k or "A", box=_nums(v)) for k, v in _named(region).items()]
    items += [dict(id=k or "A", polygon=[_nums(p) for p in v.split(";") if p]) for k, v in _named(polygon).items()]
    items += [dict(id=k or "A", mask=v) for k, v in _named(mask).items()]
    if len({r.get("id") for r in items}) < len(items):
        raise ValueError("region ids must differ")
    scale = {k: float(v) for k, v in _named(mm_per_px).items()}
    if length:
        a, _, mm = str(length).partition("=")
        x0, y0, x1, y1 = _nums(a)
        scale.setdefault(None, float(mm) / math.hypot(x1 - x0, y1 - y0))
    out = []
    for r in items:
        if r.get("mask"):
            m = px.load(r["mask"])
            m = (m[..., 3] if m.shape[2] == 4 and m[..., 3].min() < .5 else m[..., :3].mean(2)) > .5
            if m.shape != (size[1], size[0]) or not m.any():
                raise ValueError(f"region {r['id']}: the mask must be a picture of {size[0]}x{size[1]} px with a white area")
            y, x = np.nonzero(m)
            b = _box((x.min(), y.min(), x.max() + 1, y.max() + 1), size, f"region {r['id']}")
            inside = m[b[1]:b[3], b[0]:b[2]]
        elif r.get("polygon"):
            q = np.array(r["polygon"], float)
            b = _box((*q.min(0), *q.max(0)), size, f"region {r['id']}")
            inside = px.poly(np.zeros((b[3] - b[1], b[2] - b[0], 1)), q - b[:2], width=0, fill=(1,))[..., 0] > .5
        else:
            b = _box(r["box"], size, f"region {r.get('id')}")
            inside = np.ones((b[3] - b[1], b[2] - b[0]), bool)
        if inside.sum() < 100:
            raise ValueError(f"region {r['id']}: fewer than 100 pixels")
        s = scale.get(r["id"], r.get("mm_per_px") or scale.get(None))
        out.append(dict(id=str(r["id"]), part=r.get("part", ""), box=b, inside=inside, mm_per_px=float(s) if s else None))
    n = neutral or doc.get("neutral")
    if isinstance(n, str):
        a, _, v = n.partition("=")
        n = dict(box=_nums(a), albedo=float(v or .18))
    if n:
        n = dict(n, box=_box(n["box"], size, "neutral"), albedo=float(n["albedo"]))
        if not .01 <= n["albedo"] <= .95:
            raise ValueError("neutral albedo is a linear reflectance between 0.01 and 0.95 (18 % grey card = 0.18)")
    return out, n


def load_linear(path):
    """(code values, linear) of a picture, 3 channels."""
    a = px.load(path)[..., :3]
    return a, px.lin(a)


# ================================================================ view
def lanczos(a, k, lobes=3):
    """Integer enlargement with a Lanczos window: keeps edges, adds no detail."""
    for ax in (0, 1):
        b = np.moveaxis(np.asarray(a, float), ax, 0)
        n = b.shape[0]
        x = (np.arange(n * k) + .5) / k - .5
        i0 = np.floor(x).astype(int)
        W = np.stack([np.sinc(x - i0 - j) * np.sinc((x - i0 - j) / lobes) for j in range(1 - lobes, lobes + 1)])
        W /= W.sum(0)
        s = 0
        for j, w in zip(range(1 - lobes, lobes + 1), W):
            s = s + b[np.clip(i0 + j, 0, n - 1)] * w.reshape((-1,) + (1,) * (b.ndim - 1))
        a = np.moveaxis(s, 0, ax)
    return np.clip(a, 0, 1)


def _nice(v):
    e = 10 ** math.floor(math.log10(v))
    return next(m * e for m in (1, 2, 5, 10) if m * e >= v)


def overview(img, regs, neutral=None, long=1960):
    """Whole picture, at most `long` px, with a pixel grid (labels = coordinates in the full-size picture) and the region boxes."""
    h, w = img.shape[:2]
    k = max(max(h, w) / long, 1.0)
    a = px.resize(img, int(h / k), int(w / k)) if k > 1 else img.copy()
    step = _nice(max(w, h) / 12)
    for v in np.arange(step, w, step):
        c = a[:, int(v / k)]
        c[:] = c * .72 + (c.mean() < .5) * .28
    for v in np.arange(step, h, step):
        c = a[int(v / k)]
        c[:] = c * .72 + (c.mean() < .5) * .28
    for v in np.arange(step, w, step):
        px.text(a, int(v / k) + 2, 2, f"x{v:.0f}", (1, 1, 1), 2, (0, 0, 0))
    for v in np.arange(step, h, step):
        px.text(a, 2, int(v / k) + 2, f"y{v:.0f}", (1, 1, 1), 2, (0, 0, 0))
    for r in regs + ([dict(id="N", box=neutral["box"])] if neutral else []):
        x0, y0, x1, y1 = (v / k for v in r["box"])
        col = (.2, 1, 1) if r["id"] == "N" else (1, .9, .1)
        px.poly(a, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (0, 0, 0), 4, True)
        px.poly(a, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], col, 2, True)
        px.text(a, int(x0) + 3, max(int(y0) - 20, 0), r["id"], col, 2, (0, 0, 0))
    return a


def crop_view(img, r, least=400, most=1200, margin=.12):
    """One region with a little of its surroundings: native resolution, or enlarged x2/x3 when it is small. Returns (picture, enlargement)."""
    x0, y0, x1, y1 = r["box"]
    m = int(margin * max(x1 - x0, y1 - y0))
    X0, Y0, X1, Y1 = max(x0 - m, 0), max(y0 - m, 0), min(x1 + m, img.shape[1]), min(y1 + m, img.shape[0])
    c = img[Y0:Y1, X0:X1]
    k = next((k for k in (1, 2, 3) if max(c.shape[:2]) * k >= least), 3)
    a = lanczos(c, k) if k > 1 else c.copy()
    f = 1.0
    if max(a.shape[:2]) > most:
        f = most / max(a.shape[:2])
        a = px.resize(a, int(a.shape[0] * f), int(a.shape[1] * f))
    s = k * f
    q = [((x0 - X0) * s, (y0 - Y0) * s), ((x1 - X0) * s, (y0 - Y0) * s), ((x1 - X0) * s, (y1 - Y0) * s), ((x0 - X0) * s, (y1 - Y0) * s)]
    L = max(min(x1 - x0, y1 - y0) * s * .12, 6)
    for i, (cx, cy) in enumerate(q):                                 # corner marks only: they do not hide the surface
        dx, dy = (1 if i in (0, 3) else -1), (1 if i < 2 else -1)
        for col, wd in (((0, 0, 0), 3), ((1, .9, .1), 1)):
            px.line(a, (cx, cy), (cx + dx * L, cy), col, wd)
            px.line(a, (cx, cy), (cx, cy + dy * L), col, wd)
    if r.get("mm_per_px"):
        mm = _nice(a.shape[1] * .25 / s * r["mm_per_px"])
        n = mm / r["mm_per_px"] * s
        if n < a.shape[1] - 16:
            y = a.shape[0] - 10
            px.line(a, (8, y), (8 + n, y), (0, 0, 0), 7)
            px.line(a, (8, y), (8 + n, y), (1, 1, 1), 3)
            px.text(a, 8, y - 22, f"{mm:g} mm", (1, 1, 1), 2, (0, 0, 0))
    return a, k if f == 1 else round(s, 2)


def flatten(L, sigma):
    """Local contrast picture: slow shading removed, the rest scaled to a common strength. Mean 0, spread about 1."""
    d = L - px.gauss(L, sigma)
    return d / np.maximum(np.sqrt(px.gauss(d * d, sigma)), .004)


def make_views(img, regs, neutral, out, long=2576):
    """overview.png, <id>.png per region (send these one by one: stitching lowers a vision model's accuracy) and sheets of everything."""
    os.makedirs(out, exist_ok=True)
    files = {"overview": px.save(os.path.join(out, "overview.png"), overview(img, regs, neutral))}
    tiles, labels, info = [], [], {}
    for r in regs:
        a, k = crop_view(img, r)
        files[r["id"]] = px.save(os.path.join(out, f"region_{r['id']}.png"), a)
        note = "native pixels" if k == 1 else (f"enlarged x{k}" if k > 1 else f"shrunk x{k}")
        info[r["id"]] = dict(size=[a.shape[1], a.shape[0]], scale=k)
        x0, y0, x1, y1 = r["box"]
        L = px.luma(img[y0:y1, x0:x1])
        z = np.clip(flatten(L, max(min(L.shape) / 8, 3)) * .16 + .5, 0, 1) * np.where(r["inside"], 1, .4)
        z = lanczos(z, int(k)) if k in (2, 3) else (px.resize(z, max(int(z.shape[0] * k), 1), max(int(z.shape[1] * k), 1)) if k < 1 else z)
        tiles += [a, z]
        labels += [f"{r['id']} {r['part']} ({note})", f"{r['id']} relief and texture only"]
    sheets = []
    page = []

    def flush():
        if page:
            W, Hh = max(p[1] + p[0].shape[1] for p in page) + 6, max(p[2] + p[0].shape[0] for p in page) + 6
            a = np.full((Hh, W, 3), .16)
            for t, tx, ty, lb in page:
                px.text(a, tx, ty - 19, lb[: max(t.shape[1] // 12, 3)], (1, .9, .4), 2)
                a[ty:ty + t.shape[0], tx:tx + t.shape[1]] = px.rgb(t)
            sheets.append(px.save(os.path.join(out, f"sheet_{len(sheets) + 1}.png"), a))
            page.clear()
    x, y, H = 6, 26, 0
    for t, lb in zip(tiles, labels):
        h, w = t.shape[:2]
        if x + w + 6 > long:
            x, y, H = 6, y + H + 26, 0
        if y + h + 6 > long:
            flush()
            x, y, H = 6, 26, 0
        page.append((t, x, y, lb))
        x, H = x + w + 6, max(H, h)
    flush()
    return dict(files=files, sheets=sheets, crops=info)


# ================================================================ measure
def kmeans(X, k, seed=0, iters=25):
    r = np.random.default_rng(seed)
    C = X[[r.integers(len(X))]]
    for _ in range(k - 1):
        d = ((X[:, None] - C[None]) ** 2).sum(-1).min(1)
        C = np.concatenate([C, X[[r.choice(len(X), p=d / d.sum())]]]) if d.sum() > 1e-9 else C
    for _ in range(iters):
        l = ((X[:, None] - C[None]) ** 2).sum(-1).argmin(1)
        C = np.array([X[l == j].mean(0) if (l == j).any() else C[j] for j in range(len(C))])
    return C


WL = np.array([.7, 1, 1])                   # lightness counts less than colour: some shading always stays in


def clusters(A, ok, merge=11.0, least=.012):
    """Colour families of an albedo picture (linear, HxWx3): label map (-1 = not judged) and a list, biggest first."""
    Lb = px.lab(np.clip(px.gauss(A, .8), 0, 1.5)) * WL
    X = Lb[ok]
    r = np.random.default_rng(0)
    C = kmeans(X[r.choice(len(X), min(4000, len(X)), replace=False)], 6)
    while True:
        lab = np.full(ok.shape, -1)
        lab[ok] = ((X[:, None] - C[None]) ** 2).sum(-1).argmin(1)
        n = np.bincount(lab[ok], minlength=len(C)) / max(ok.sum(), 1)
        if len(C) == 1:
            break
        C, n = C[np.argsort(-n)], np.sort(n)[::-1]
        d = np.linalg.norm(C[:, None] - C[None], axis=-1) + np.eye(len(C)) * 1e9
        i, j = np.unravel_index(int(np.argmin(d)), d.shape)
        if d[i, j] < merge:
            i, j = min(i, j), max(i, j)
            C[i] = (C[i] * n[i] + C[j] * n[j]) / max(n[i] + n[j], 1e-9)
            C = np.delete(C, j, 0)
        elif n[-1] < least:
            C = C[:-1]
        else:
            break
    o = np.argsort(-np.bincount(lab[ok], minlength=len(C)))
    back = np.argsort(o)
    lab[ok] = back[lab[ok]]
    return lab, Lb


def surface_metric(geo, box, step):
    """Per grid cell of a box: 2x2 matrix that turns a picture frequency (1/px) into a surface frequency (1/world unit), and which cells are valid."""
    part, P, N, V = geo.raster(step, box)
    y, x = np.mgrid[0:part.shape[0], 0:part.shape[1]]
    ray = np.stack([((x + .5) * step + box[0] - geo.pp[0]) / geo.f, ((y + .5) * step + box[1] - geo.pp[1]) / geo.f, np.ones(part.shape)], -1)
    P, N = (np.where((part >= 0)[..., None], a, d) for a, d in ((P, geo.eye + 1), (N, -geo.R[2])))
    n = N @ geo.R.T                                                   # camera space
    X = P @ geo.R.T + geo.t
    dn = (n * ray).sum(-1)
    J = []
    for a in (0, 1):                                                  # d(position)/d(pixel) on the tangent plane
        e = np.zeros(3)
        e[a] = 1 / geo.f
        J.append(X[..., 2:3] * (e - ray * (n[..., a] / geo.f / dn)[..., None]))
    J = np.stack(J, -1)
    G = np.einsum("...ki,...kj->...ij", J, J)
    ok = (part >= 0) & np.isfinite(G).all((-1, -2)) & (np.abs(dn) > .12 * np.linalg.norm(ray, axis=-1))
    G[~ok] = np.eye(2)
    return np.linalg.inv(G), ok, part


def detail(L, inside, mm_per_px=None, metric=None, step=None):
    """Strongest repeating detail of a lightness crop (0..1): every window votes for the period it shows, measured along the surface when a metric is given.

    None, or the period (mm, or px without a scale), its size in px, the share of the pattern energy in it, its contrast in L* and how often it repeats.
    """
    h, w = L.shape
    size = next((s for s in (256, 192, 128, 96, 64, 48) if s <= min(h, w)), None)
    if size is None:
        size = int(min(h, w)) // 2 * 2
    if size < 24:
        return None
    s8 = max(min(h, w) / 8, 4)
    m = px.gauss(inside.astype(float), s8)
    D = np.where(inside, L, 0)
    D = (L - px.gauss(D, s8) / np.maximum(m, 1e-6)) * inside
    D = D / np.maximum(np.sqrt(px.gauss(D * D, s8) / np.maximum(m, 1e-6)), .004)
    n = 2 * size
    f = np.fft.fftfreq(n)
    KX, KY = np.meshgrid(f, f)
    K = np.hypot(KX, KY)
    band = (K > 2.2 / size) & (K < .42) & ((KY > 0) | ((KY == 0) & (KX > 0)))
    win = np.hanning(size)[:, None] * np.hanning(size)
    grid = np.linspace(math.log(.5), math.log(4000), 400)            # log period, px or mm
    votes, nw = np.zeros(len(grid)), 0
    st = max(size // 2, 1)
    for y in range(0, h - size + 1, st):
        for x in range(0, w - size + 1, st):
            sl = (slice(y, y + size), slice(x, x + size))
            if inside[sl].mean() < .8:
                continue
            if metric is not None:
                G, ok, _ = metric
                g = (slice(int(y // step), int((y + size) // step) + 1), slice(int(x // step), int((x + size) // step) + 1))
                if ok[g].mean() < .7:
                    continue
                g = np.median(G[g][ok[g]], 0)
            P = np.abs(np.fft.fft2(D[sl] * win, (n, n))) ** 2
            t = P[band] * K[band]
            t = t / t.sum()
            if metric is not None:
                ks = np.sqrt(np.maximum(g[0, 0] * KX[band] ** 2 + 2 * g[0, 1] * KX[band] * KY[band] + g[1, 1] * KY[band] ** 2, 1e-30)) / 1000    # 1/mm (world unit = metre)
            else:
                ks = K[band] / (mm_per_px or 1.0)
            votes += np.histogram(-np.log(ks), len(grid), (grid[0], grid[-1]), weights=t)[0]
            nw += 1
    if nw == 0:
        return None
    votes = np.convolve(votes / nw, np.hanning(9) / np.hanning(9).sum(), "same")
    per = np.exp(grid)
    unit = mm_per_px or 1.0
    v = np.where(per / unit > 4.2, votes, 0)                         # below 4 px a period is mostly noise and JPEG blocks
    if v.max() <= 0:
        return None
    j = int(np.argmax(v))
    twice = np.where(np.abs(np.log(per / (2 * per[j]))) < .12, v, 0)
    if twice.max() > .35 * v[j]:                                     # the strongest peak is an overtone
        j = int(np.argmax(twice))
    q = float(per[j] / unit)
    b = 100 * (px.gauss(L, q * .18) - px.gauss(L, q * .75))
    e = max(int(q * .75), 2)
    b = b[e:-e, e:-e] if min(b.shape) > 2 * e + 8 else b
    return dict(period=float(per[j]), px=q, share=float(votes[np.abs(np.log(per / per[j])) < .16].sum()), contrast=float(b.std()), repeats=float(min(h, w) / q))


# ================================================================ marks: lengths and shadows through a solved camera
class Pinhole:
    """The solved camera as rays. World: metres, Z up."""

    def __init__(self, cam, size):
        if list(cam["image_size"]) != list(size):
            raise ValueError(f"the camera was solved for {cam['image_size']} px, the picture has {list(size)}: solve it on this file")
        self.R, self.t = np.array(cam["R_w2c"], float), np.array(cam["t"], float).ravel()
        self.f, self.pp, self.eye = float(cam["f_px"]), np.array(cam["principal_point"], float), -self.R.T @ self.t

    def ray(self, uv):
        d = np.append((np.asarray(uv, float) - self.pp) / self.f, 1) @ self.R
        return d / np.linalg.norm(d)

    def pixel(self, X):
        c = self.R @ X + self.t
        return c[:2] / c[2] * self.f + self.pp

    def on_ground(self, uv, z=0.0):
        d = self.ray(uv)
        s = (z - self.eye[2]) / d[2] if abs(d[2]) > 1e-6 else -1
        if s <= 0:
            raise ValueError(f"pixel {[round(float(v)) for v in uv]} does not see the ground: it lies above the horizon")
        return self.eye + s * d

    def above(self, foot, uv):
        """The point on the vertical through `foot` that is seen nearest to pixel uv, and how many pixels it misses."""
        d, w = self.ray(uv), self.eye - foot
        k = 1 - d[2] ** 2
        if k < 1e-4:
            raise ValueError("the camera looks straight down: heights cannot be read")
        X = foot + [0, 0, (w[2] - d[2] * (d @ w)) / k]
        return X, float(np.linalg.norm(self.pixel(X) - uv))


def _jitter(fn, pts, err, n=200):
    """Values of fn for the marked points moved at random by about `err` pixels: how far a careless mark moves the answer."""
    r, out = np.random.default_rng(0), []
    for _ in range(n):
        try:
            out.append(fn([np.asarray(p, float) + r.normal(0, err, 2) for p in pts]))
        except ValueError:
            pass
    if len(out) < n / 2:
        raise ValueError("the marks lie too close to the horizon")
    return np.array(out)


def light_from_shadows(ph, marks, z=0.0, err=2.0):
    """Unit vector to the light from (tip, foot, shadow) marks, its spread in degrees, the misses of the marks in px, and the first tip and shadow."""
    def one(q):
        F, S = ph.on_ground(q[1], z), ph.on_ground(q[2], z)
        P, miss = ph.above(F, q[0])
        if P[2] <= z:
            raise ValueError("a tip lies below its foot: order the points tip;foot;shadow")
        return P, S, miss
    D, spread, miss, first = [], [], [], None
    for q in marks:
        P, S, m = one(q)
        d = (P - S) / np.linalg.norm(P - S)
        J = _jitter(lambda a: (lambda P, S, _: (P - S) / np.linalg.norm(P - S))(*one(a)), q, err)
        spread.append(float(np.percentile(np.degrees(np.arccos(np.clip(J @ d, -1, 1))), 90)))
        D.append(d)
        miss.append(m)
        first = first or (P, S)
    d = np.mean(D, 0)
    d /= np.linalg.norm(d)
    apart = max(float(np.degrees(np.arccos(np.clip(q @ d, -1, 1)))) for q in D)
    return d, max(max(spread), apart), miss, first


def penumbra(img, ph, seg, d, P, S, z=0.0):
    """Angular diameter of the light in degrees from the soft edge of a shadow on the ground, plus the width of that edge in px."""
    a, b = np.array(seg[:2], float), np.array(seg[2:], float)
    n = int(np.linalg.norm(b - a))
    if n < 12:
        raise ValueError("the penumbra line must be at least 12 px long and start and end in even tone")
    u = (b - a) / n
    t = np.arange(n + 1)
    L = px.luma(img)
    rows = []
    for k in range(-4, 5):
        q = a + t[:, None] * u + k * np.array([-u[1], u[0]])
        x0, y0 = np.clip(np.floor(q[:, 0]).astype(int), 0, L.shape[1] - 2), np.clip(np.floor(q[:, 1]).astype(int), 0, L.shape[0] - 2)
        fx, fy = np.clip(q[:, 0] - x0, 0, 1), np.clip(q[:, 1] - y0, 0, 1)
        rows.append((L[y0, x0] * (1 - fx) + L[y0, x0 + 1] * fx) * (1 - fy) + (L[y0 + 1, x0] * (1 - fx) + L[y0 + 1, x0 + 1] * fx) * fy)
    m = max(n // 7, 3)
    mid = []
    for v in rows:                                                   # an oblique line meets the edge at another place in every row: align before averaging
        w = px.gauss(np.repeat(v[None], 3, 0), 1.5)[1]
        half = (np.median(v[:m]) + np.median(v[-m:])) / 2
        c = np.nonzero((w[:-1] - half) * (w[1:] - half) <= 0)[0]
        i = c[np.argmin(np.abs(c - n / 2))] if len(c) else 0
        mid.append(i + (half - w[i]) / ((w[i + 1] - w[i]) or 1) if len(c) else n / 2)
    y = np.mean([np.interp(t + q - np.median(mid), t, v) for q, v in zip(mid, rows)], 0)
    lo, hi = np.median(y[:m]), np.median(y[-m:])
    if max(lo, hi) < 1.25 * min(lo, hi):
        raise ValueError("the penumbra line does not cross a shadow edge: its two ends are equally bright")
    v = (y - lo) / (hi - lo)
    i0 = int(np.nonzero(v < .1)[0].max())                            # last sample still on the first side
    i1 = i0 + int(np.argmax(v[i0:] > .9))
    e0 = i0 + (.1 - v[i0]) / max(v[i0 + 1] - v[i0], 1e-9)
    e1 = i1 - (v[i1] - .9) / max(v[i1] - v[i1 - 1], 1e-9)
    A, B = ph.on_ground(a + e0 * u, z), ph.on_ground(a + e1 * u, z)
    g = np.array([d[0], d[1]]) / max(np.hypot(d[0], d[1]), 1e-9)     # the light spot on the ground is stretched along the light
    w = (B - A)[:2]
    along, across = abs(w @ g), abs(w[0] * g[1] - w[1] * g[0])
    width = np.hypot(across, along * d[2])
    return float(np.degrees(2 * np.arctan(width / .687 / 2 / np.linalg.norm(P - S)))), float(e1 - e0)    # 10-90 % of a disc's edge = 0.687 diameters


def read_marks(items, length=None, ph=None, z=0.0, err=1.5):
    """Lengths of named segments: ratio to the first one, and mm where the picture allows it."""
    known = None
    if length:
        a, _, mm = str(length).partition("=")
        q = _nums(a)
        known = float(mm) / math.hypot(q[2] - q[0], q[3] - q[1])
    out, base = [], None
    for name, v in _named(items).items():
        v, _, kind = v.partition(":")
        q = _nums(v)
        if len(q) != 4 or kind not in ("", "ground", "up"):
            raise ValueError(f"mark {name}: write name=x0,y0,x1,y1 with an optional :ground or :up")
        n = math.hypot(q[2] - q[0], q[3] - q[1])
        if n < 4:
            raise ValueError(f"mark {name}: shorter than 4 px")
        base = base or n
        r = dict(name=name, px=round(n, 1), ratio=round(n / base, 3))
        if ph and kind:
            def size(p):
                F = ph.on_ground(p[0], z)
                return np.linalg.norm((ph.on_ground(p[1], z) if kind == "ground" else ph.above(F, p[1])[0]) - F) * 1000
            pts = [q[:2], q[2:]]
            J = _jitter(size, pts, err)
            mm, pm = float(size(pts)), float(np.percentile(np.abs(J - np.median(J)), 90))
            r.update(mm=round(mm, 2), plus_minus_mm=round(pm, 2), sure="good" if pm < .03 * mm else "fair" if pm < .1 * mm else "low", why=f"through the camera, marks right to {err:g} px")
            if kind == "up" and ph.above(ph.on_ground(q[:2], z), np.array(q[2:]))[1] > 6:
                r.update(sure="low", why="the second end is not straight above the first")
        else:
            pm = 2 * err / n
            if known:
                r.update(mm=round(n * known, 2), plus_minus_mm=round(n * known * pm, 2))
            r.update(sure="fair" if pm < .05 else "low", why="true only against segments at the same distance that also lie across the view; depth and tilt make a segment look short")
        out.append(r)
    if not out:
        raise ValueError("mode marks needs at least one --mark name=x0,y0,x1,y1")
    return out


# ================================================================ modes
def values(Y, code):
    """Value structure of a set of pixels: linear luminance at 5, 50, 95 %, the range in stops, lost pixels."""
    q = np.percentile(Y, (5, 50, 95))
    lost, dark = 100 * float((code.max(-1) > CLIP).mean()), 100 * float((code.max(-1) < BLACK).mean())
    return dict(dark=round(q[0], 4), mid=round(q[1], 4), light=round(q[2], 4), stops=round(math.log2(max(q[2], 1e-4) / max(q[0], 1e-4)), 2),
                clipped_pct=round(lost, 1), black_pct=round(dark, 1))


def value_steps(img, steps=5, long=1000):
    """The picture as `steps` flat greys, small detail removed: the big value shapes."""
    k = max(max(img.shape[:2]) / long, 1)
    a = px.resize(img, int(img.shape[0] / k), int(img.shape[1] / k)) if k > 1 else img
    L = px.gauss(px.lab(a)[..., 0], max(a.shape[:2]) / 250)
    lo, hi = np.percentile(L, (1, 99))
    return np.repeat((np.clip(np.floor((L - lo) / max(hi - lo, 1e-6) * steps), 0, steps - 1) / (steps - 1))[..., None], 3, 2)


def _repeat(d, on_surface, scaled):
    if d is None:
        return dict(sure="none", why="the region is too small (needs 24 px on its short side)")
    if d["share"] < .36 or d["contrast"] < 1.2 or d["px"] < 5.5:
        return dict(sure="none", why="no clear repeat; detail finer than 6 px cannot be read, use a closer picture")
    if d["repeats"] < 5:
        return dict(sure="none", why=f"something about {d['px']:.0f} px wide repeats only {d['repeats']:.1f} times: mark a region with 5 or more repeats, or count by eye")
    q = dict(px=round(d["px"], 1), repeats=round(d["repeats"], 1))
    if on_surface or scaled:
        q["mm"] = round(d["period"], 2)
    q.update(dict(sure="good", why="measured along the surface of the blockout") if on_surface else
             dict(sure="fair", why="measured in the picture: a tilted or curved surface makes it read too short, so this is a lower limit; --camera and --blockout remove that"))
    return q


def measure(code, img, regs, neutral, geo):
    gain = None
    if neutral:
        x0, y0, x1, y1 = neutral["box"]
        n, c = img[y0:y1, x0:x1].reshape(-1, 3), code[y0:y1, x0:x1]
        if (c.max(2) > CLIP).mean() > .02 or (c.max(2) < BLACK).mean() > .02:
            raise ValueError("the neutral surface is clipped or black in the picture")
        gain = neutral["albedo"] / np.median(n, 0)
    out = {}
    for r in regs:
        x0, y0, x1, y1 = r["box"]
        c, a, m = code[y0:y1, x0:x1], img[y0:y1, x0:x1], r["inside"]
        ok = m & (c.max(2) < CLIP) & (c.max(2) > BLACK)
        q = dict(part=r["part"], values=values(px.luma(a[m]), c[m]))
        if ok.sum() < .3 * m.sum():
            q["palette"] = dict(sure="none", why="most of the region is clipped or black")
        else:
            A = a * gain if neutral else a
            lab, _ = clusters(A, ok)
            fam = []
            for j in range(lab.max() + 1):
                p = A[lab == j]
                if len(p):
                    v = np.median(p, 0)
                    fam.append(dict(share=round(len(p) / ok.sum(), 2), linear=[round(float(t), 4) for t in v], srgb="#%02x%02x%02x" % tuple(int(round(255 * min(t, 1))) for t in px.srgb(v))))
            q["palette"] = dict(families=fam, cast="removed" if neutral else "still in", sure="fair" if neutral else "low",
                                why="hue and saturation relative to the neutral; brightness is true only where the region faces the light like the neutral" if neutral
                                else "no neutral: light tint and exposure are still in the colour")
        met, step, mpp = None, None, r["mm_per_px"]
        if geo:
            step = max(min(x1 - x0, y1 - y0) // 16, 2)
            met = surface_metric(geo, r["box"], step)
            met = met if met[1].mean() > .7 else None
            if met:
                mpp = 1000 * float(np.median(np.linalg.det(met[0][met[1]]) ** -.25))
        q["repeat"] = _repeat(detail(px.lab(a)[..., 0] / 100, m, mpp, met, step), met is not None, mpp)
        out[r["id"]] = q
    return out


def light(img, cam, geo, ph, shadow_marks, edge, z):
    if shadow_marks:
        marks = [[_nums(p) for p in s.split(";")] for s in shadow_marks]
        if any(len(q) != 3 or any(len(p) != 2 for p in q) for q in marks):
            raise ValueError('write --shadow "tipx,tipy;footx,footy;shadowx,shadowy"')
        d, spread, miss, (P, S) = light_from_shadows(ph, marks, z)
        out = dict(method="shadow marks", plus_minus_deg=round(spread, 1), marks_miss_px=[round(v, 1) for v in miss], sure="good" if spread < 4 and max(miss) < 6 else "fair" if spread < 10 and max(miss) < 15 else "low")
        out["why"] = "a tip is not straight above its foot: mark again" if max(miss) >= 6 else "spread of the marks moved by 2 px and between the pairs"
        soft = dict(sure="none", why="add --penumbra across the edge of the first shadow")
        if edge:
            a, w = penumbra(img, ph, _nums(edge), d, P, S, z)
            soft = dict(degrees=round(a, 1), edge_px=round(w, 1), sure="fair", why="width of the shadow edge") if w > 4 else \
                dict(degrees_at_most=round(a, 1), edge_px=round(w, 1), sure="fair", why="the edge is as sharp as the picture: only an upper limit")
    else:
        fit = LightFit(img, geo)
        c, d = fit.solve()[:2]
        d = d / np.linalg.norm(d)
        far = [float(np.degrees(np.arccos(np.clip(r[1] @ d / np.linalg.norm(r[1]), -1, 1)))) for r in fit.res if r[0] < c * 1.03 + .01]
        key = fit.key_share() > .15
        good = c < FIT_GOOD and max(far) < 20 and key
        out = dict(method="blockout fit", misfit=round(c, 3), sure="fair" if good else "low")
        out["why"] = "trust the azimuth to about 15 degrees and the elevation to about 25; shadow marks are far better" if good else \
            ("another direction fits as well" if c < FIT_GOOD and key else "no single light found" if c < FIT_GOOD else "the blockout does not explain the picture well") + ": confirm with shadow marks"
        soft = dict(sure="none", why="shading does not show it: mark a shadow and its --penumbra")
    az, el = camera_angles(d, cam)
    out.update(azimuth_deg=round(az, 1), elevation_deg=round(el, 1), to_light_world=[round(float(v), 4) for v in d], softness=soft)
    out["words"] = f"from the {'right' if az > 0 else 'left'}, " + ("front" if abs(az) < 60 else "side" if abs(az) < 120 else "back") + f", {el:.0f} degrees high"
    return out


def run(mode, picture, out=None, regions=None, region=None, polygon=None, mask=None, neutral=None, mm_per_px=None, length=None,
        camera=None, blockout=None, y_up=False, ground=0.0, shadow=None, penumbra=None, mark=None):
    code, img = load_linear(picture)
    size = [img.shape[1], img.shape[0]]
    res = dict(ok=True, mode=mode, picture=os.path.basename(picture), size=size)
    cam = geo = ph = None
    if camera:
        cam = scene_camera(size=size) if camera == "scene" else json.load(open(camera, encoding="utf-8"))
        ph = Pinhole(cam, size)
    if blockout:
        if not cam:
            raise ValueError("--blockout needs --camera")
        geo = Geometry(scene_blockout() if blockout == "scene" else read_obj(blockout, y_up), cam)
    if mode in ("view", "measure"):
        regs, neu = read_regions(size, regions, region, polygon, mask, neutral, mm_per_px, length)
        if mode == "view":
            if not out:
                raise ValueError("view writes pictures: give --out DIR")
            res.update(make_views(code, regs, neu, out))
            res["files"]["values"] = px.save(os.path.join(out, "values.png"), value_steps(img))
        else:
            if not regs:
                raise ValueError("measure needs at least one region")
            res.update(whole=values(px.luma(img), code), regions=measure(code, img, regs, neu, geo))
    elif mode == "light":
        if not cam or not (shadow or geo):
            raise ValueError("light needs --camera and either --shadow marks or --blockout")
        res["light"] = light(img, cam, geo, ph, shadow, penumbra, ground)
    else:
        res["marks"] = read_marks(mark, length, ph, ground)
    if out:
        os.makedirs(out, exist_ok=True)
        res["json"] = os.path.join(out, mode + ".json")
        with open(res["json"], "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)
    return res


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=("view", "measure", "light", "marks"))
    p.add_argument("picture")
    p.add_argument("--out", help="folder for pictures and <mode>.json")
    p.add_argument("--regions", help="JSON file with regions and the neutral")
    p.add_argument("--region", action="append", help="A=x0,y0,x1,y1 (repeatable)")
    p.add_argument("--polygon", action="append", help="A=x,y;x,y;x,y (repeatable)")
    p.add_argument("--mask", action="append", help="A=file.png, white = region (repeatable)")
    p.add_argument("--neutral", help="x0,y0,x1,y1=albedo")
    p.add_argument("--mm-per-px", action="append", help="0.3 or A=0.3 (repeatable)")
    p.add_argument("--length", help="x0,y0,x1,y1=mm, a segment of known length")
    p.add_argument("--camera", help="cam_match.py result, or scene")
    p.add_argument("--blockout", help="OBJ in the world of the camera, or scene")
    p.add_argument("--y-up", action="store_true", help="the OBJ has Y up")
    p.add_argument("--ground", type=float, default=0.0, help="height of the ground in metres (default 0)")
    p.add_argument("--shadow", action="append", help="tip;foot;shadow, each x,y (repeatable)")
    p.add_argument("--penumbra", help="x0,y0,x1,y1 across the edge of the first shadow")
    p.add_argument("--mark", action="append", help="name=x0,y0,x1,y1[:ground|:up] (repeatable)")
    _cli(run, p)
