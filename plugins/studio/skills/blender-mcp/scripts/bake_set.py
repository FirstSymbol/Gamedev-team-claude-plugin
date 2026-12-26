"""Bake a whole asset into one texture set: each low part against its own high, measured rays, front faces only, 16-bit masters.

Why not object.bake with one extrusion: neighbours leave ghosts, rays start inside other parts and return inverted normals,
details lean near hard edges. Here every texel gets its own ray:
  pairs    <part>_low <-> <part>_high* by name; otherwise each loose high shell goes to the low part it lies on
  reach    measured from the high to the low (never a guess), cut to half the free space in front of the texel
  facing   only surfaces that face the texel count; flipped highs are detected
  skew     rays follow the averaged normal inside the rounded edge and turn to the face normal beyond it
  maps     normal (8-bit dithered + 16-bit master), ao, cavity, sky, bent, curvature, height, position, wnormal, id
  cache    maps/T_<name>_bake.npz + .json: per-texel data for surface_author.py (working files, do not ship)
CPU only, no render engine, no change to the scene. Read the returned "parts" and "warnings"; then run bake_check.py.
Usage: blender -b f.blend -P bake_set.py -- --low A_low B_low --high A_high B_high --res 2048 --out DIR --name Crate
       a joined low is split by its face attribute "part" or by loose shells; --pairs A_low=A_high,A_bolts;B_low=B_high
"""
import json
import os
import re
import sys
import time

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as bx  # noqa: E402
import _pix as px  # noqa: E402
from _rays import Caster, bary, frame, hemisphere  # noqa: E402

MAPS = ("normal", "ao", "cavity", "sky", "bent", "curvature", "height", "position", "wnormal", "id")
BATCH = 1_500_000
EDGES = 10          # hard edges looked at per low triangle
LOW, HIGH = re.compile(r"[._-]?(low|lp|lo)$", re.I), re.compile(r"[._-]?(high|hp|hi)([._-].*)?$", re.I)


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def unit(a):
    return a / np.maximum(np.sqrt(dot(a, a)), 1e-30)[..., None]


def cross(a, b):
    o = np.empty(np.broadcast(a, b).shape, np.result_type(a, b))
    o[..., 0] = a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1]
    o[..., 1] = a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2]
    o[..., 2] = a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
    return o


def mix(M, t, b):
    """Per-corner vectors M (T,3,3) interpolated at barycentric b in triangle t."""
    return np.einsum("ij,ijk->ik", b, M[t])


def flat_bary(P, C):
    """Barycentric coordinates of P in triangles C (n,3,3), clamped to the triangle."""
    b = np.clip(bary(P, C[:, 0], C[:, 1], C[:, 2]), 0, 1)
    return b / b.sum(1)[:, None]


def labels(n, a, b):
    """Connected components of a graph with n nodes and edges a-b."""
    lab = np.arange(n)
    while len(a):
        m = np.minimum(lab[a], lab[b])
        new = lab.copy()
        np.minimum.at(new, a, m)
        np.minimum.at(new, b, m)
        np.minimum.at(new, lab[a], m)
        np.minimum.at(new, lab[b], m)
        new = new[new]
        if (new == lab).all():
            break
        lab = new
    return np.unique(lab, return_inverse=True)[1]


def read(ob, uvs=False):
    """Evaluated mesh of an object as world-space arrays, with its transform applied like an exporter does."""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    try:
        me.transform(ob.matrix_world)
        if ob.matrix_world.determinant() < 0:
            me.flip_normals()
        me.calc_loop_triangles()
        nv, nl, nt, nf = len(me.vertices), len(me.loops), len(me.loop_triangles), len(me.polygons)
        if not nt:
            raise ValueError(f"{ob.name} has no faces")
        if uvs:
            if not me.uv_layers.active:
                raise ValueError(f"{ob.name} has no UV map: unwrap it first")
            me.calc_tangents(uvmap=me.uv_layers.active.name)

        def get(coll, attr, n, k, t=np.float32):
            a = np.empty(n * k, t)
            coll.foreach_get(attr, a)
            return a.reshape(n, k) if k > 1 else a
        d = {"name": ob.name, "co": get(me.vertices, "co", nv, 3).astype(float), "tv": get(me.loop_triangles, "vertices", nt, 3, np.int32),
             "tl": get(me.loop_triangles, "loops", nt, 3, np.int32), "poly": get(me.loop_triangles, "polygon_index", nt, 1, np.int32),
             "nor": unit(get(me.corner_normals, "vector", nl, 3).astype(float)), "ngons": int((get(me.polygons, "loop_total", nf, 1, np.int32) > 3).sum())}
        mi = np.zeros(nf, np.int32)
        me.polygons.foreach_get("material_index", mi)
        d["mat"] = mi[d["poly"]]
        d["mats"] = [m.name if m else "" for m in me.materials] or [""]
        if uvs:
            d["tan"] = get(me.loops, "tangent", nl, 3).astype(float)
            d["sgn"] = get(me.loops, "bitangent_sign", nl, 1).astype(float)
            uv = np.empty(nl * 2, np.float32)
            me.uv_layers.active.uv.foreach_get("vector", uv)
            d["uv"] = uv.reshape(nl, 2).astype(float)
            at = me.attributes.get("part")
            if at and at.domain == "FACE" and at.data_type == "INT":
                d["part"] = get(at.data, "value", nf, 1, np.int32)[d["poly"]]
        return d
    finally:
        bpy.data.meshes.remove(me)


def merge(ds, keys=("nor",)):
    out = {k: [] for k in ("co", "tv", "tl", "obj", "mat") + tuple(keys)}
    vo = lo = 0
    for i, d in enumerate(ds):
        out["co"].append(d["co"])
        out["tv"].append(d["tv"] + vo)
        out["tl"].append(d["tl"] + lo)
        out["obj"].append(np.full(len(d["tv"]), i))
        out["mat"].append(d["mat"])
        for k in keys:
            out[k].append(d[k])
        vo += len(d["co"])
        lo += len(d["nor"])
    return {k: np.concatenate(v) for k, v in out.items()}


def weld(co, tol):
    return np.unique(np.round((co - co.min(0)) / tol).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1)


def shells(tv, vid):
    t = vid[tv]
    lab = labels(int(vid.max()) + 1, np.concatenate([t[:, 0], t[:, 1]]), np.concatenate([t[:, 1], t[:, 2]]))
    return np.unique(lab[t[:, 0]], return_inverse=True)[1]


# ---------- low side ----------
def low_parts(L, ds):
    """Split the low triangles into parts: by object, by the face attribute 'part', or by loose shells."""
    if len(ds) > 1:
        return L["obj"].copy(), [d["name"] for d in ds]
    if "part" in ds[0]:
        ids, p = np.unique(ds[0]["part"], return_inverse=True)
        return p, [f"part{i}" for i in ids]
    s = shells(L["tv"], L["vid"])
    return s, ([ds[0]["name"]] if s.max() == 0 else [f"shell{i}" for i in range(int(s.max()) + 1)])


def low_topology(L, hard_deg):
    """Edges, hard edges, cage directions (averaged over everything) and soft directions (averaged inside a soft patch)."""
    T = len(L["tv"])
    vid = L["vid"][L["tv"]]
    fn = L["fn"]
    e = np.stack([vid, np.roll(vid, -1, 1)], -1).reshape(-1, 2)          # 3T directed edges, corner i -> i+1
    c0 = np.arange(3 * T)
    c1 = np.stack([np.arange(T) * 3 + (k + 1) % 3 for k in range(3)], 1).reshape(-1)
    key = np.sort(e, 1)
    ok = key[:, 0] != key[:, 1]
    _, inv, cnt = np.unique(key[:, 0] * (int(L["vid"].max()) + 1) + key[:, 1], return_inverse=True, return_counts=True)
    order = np.argsort(inv, kind="stable")
    first = np.concatenate([[0], np.cumsum(cnt)[:-1]])
    two = cnt == 2
    a, b = order[first[two]], order[first[two] + 1]
    ang = np.degrees(np.arccos(np.clip((fn[a // 3] * fn[b // 3]).sum(1), -1, 1)))
    soft = (ang < hard_deg) & (L["part"][a // 3] == L["part"][b // 3]) & ok[a]
    A, B = a[soft], b[soft]
    flip = e[A, 0] != e[B, 0]                                            # match the corner that sits on the same vertex
    ca = np.concatenate([c0[A], c1[A]])
    cb = np.concatenate([np.where(flip, c1[B], c0[B]), np.where(flip, c0[B], c1[B])])
    corner = labels(3 * T, ca, cb)
    patch = L["patch"] = labels(T, A // 3, B // 3)
    P = L["co"][L["tv"]]
    u, v = unit(np.roll(P, -1, 1) - P), unit(np.roll(P, 1, 1) - P)
    wa = np.arccos(np.clip((u * v).sum(-1), -1, 1)).reshape(-1, 1) * np.repeat(fn, 3, 0)

    def avg(group, n):
        s = np.stack([np.bincount(group, wa[:, k], n) for k in range(3)], 1)[group]
        bad = np.linalg.norm(s, axis=1) < 1e-6
        s[bad] = np.repeat(fn, 3, 0)[bad]
        return unit(s)
    pv = vid.reshape(-1).astype(np.int64) * (int(L["part"].max()) + 1) + np.repeat(L["part"], 3)
    pv = np.unique(pv, return_inverse=True)[1]
    cage, softn = avg(pv, int(pv.max()) + 1), avg(corner, int(corner.max()) + 1)
    # a cage direction must not leave its own face backwards (thin sheets, knife edges)
    back = (cage * np.repeat(fn, 3, 0)).sum(1) < 0.1
    cage[back] = softn[back]
    H = np.concatenate([a[~soft], b[~soft], np.concatenate([order[first[cnt != 2][i]:first[cnt != 2][i] + n] for i, n in enumerate(cnt[cnt != 2])])
                        if (cnt != 2).any() else np.empty(0, np.int64)]).astype(np.int64)
    H = H[ok[H]]
    he = {"tri": H // 3, "A": P.reshape(-1, 3)[c0[H]], "B": P.reshape(-1, 3)[c1[H]], "patch": patch[H // 3]}
    dih = np.full(3 * T, 90.0)
    dih[a], dih[b] = ang, ang
    he["dihedral"] = dih[H]
    # hard shading edge whose two sides share the same UVs = a line in the bake
    n = L["nor"][L["tl"]].reshape(-1, 3)
    uv = L["uv"][L["tl"]].reshape(-1, 2)
    a_, b_ = a, b
    fl = e[a_, 0] != e[b_, 0]
    b0, b1 = np.where(fl, c1[b_], c0[b_]), np.where(fl, c0[b_], c1[b_])
    split_n = np.minimum((n[c0[a_]] * n[b0]).sum(1), (n[c1[a_]] * n[b1]).sum(1)) < np.cos(np.radians(12))
    same_uv = (abs(uv[c0[a_]] - uv[b0]).max(1) < 1e-5) & (abs(uv[c1[a_]] - uv[b1]).max(1) < 1e-5)
    bad = split_n & same_uv
    ln = np.linalg.norm(P.reshape(-1, 3)[c0[a_]] - P.reshape(-1, 3)[c1[a_]], axis=1)
    return cage.reshape(T, 3, 3), softn.reshape(T, 3, 3), he, {"hard_edges_without_uv_split": int(bad.sum()), "length": float(ln[bad].sum()),
                                                              "where": P.reshape(-1, 3)[c0[a_[bad]]][:3]}


def raster(uvt, S, want=None):
    """Texel centres covered by each UV triangle: flat index (row 0 = top), triangle, barycentric. Overlaps are counted.
    want: coarse bool picture; only samples inside its True cells are kept."""
    idx, tri, bb, over = [], [], [], 0
    taken = np.zeros(S * S, bool)
    Q = uvt * S - 0.5
    lo = np.maximum(np.ceil(Q.min(1) - 1e-6), 0).astype(int)
    hi = np.minimum(np.floor(Q.max(1) + 1e-6), S - 1).astype(int)
    k = S // want.shape[0] if want is not None else 1
    det = (Q[:, 1, 0] - Q[:, 0, 0]) * (Q[:, 2, 1] - Q[:, 0, 1]) - (Q[:, 2, 0] - Q[:, 0, 0]) * (Q[:, 1, 1] - Q[:, 0, 1])
    ok = np.where((hi >= lo).all(1) & (abs(det) > 1e-12))[0]
    for t in ok:
        x, y = np.arange(lo[t, 0], hi[t, 0] + 1), np.arange(lo[t, 1], hi[t, 1] + 1)
        a, b, c = Q[t]
        px_, py = x[None, :] - a[0], y[:, None] - a[1]
        v = (px_ * (c[1] - a[1]) - (c[0] - a[0]) * py) / det[t]
        w = ((b[0] - a[0]) * py - px_ * (b[1] - a[1])) / det[t]
        m = (v >= -1e-7) & (w >= -1e-7) & (v + w <= 1 + 1e-7)
        if want is not None:
            m &= want[((S - 1 - y) // k)[:, None], (x // k)[None, :]]
        if not m.any():
            continue
        yy, xx = np.nonzero(m)
        i = (S - 1 - y[yy]) * S + x[xx]
        f = ~taken[i]
        inner = (v[m] > 1e-4) & (w[m] > 1e-4) & (v[m] + w[m] < 1 - 1e-4)
        over += int((~f & inner).sum())
        taken[i] = True
        idx.append(i[f])
        tri.append(np.full(int(f.sum()), t, np.int32))
        vm, wm = v[m][f], w[m][f]
        bb.append(np.stack([1 - vm - wm, vm, wm], 1).astype(np.float32))
    if not idx:
        if want is not None:
            return np.empty(0, int), np.empty(0, np.int32), np.empty((0, 3), np.float32), 0
        raise ValueError("no UV triangle covers a texel centre inside 0-1: check the UV map")
    return np.concatenate(idx), np.concatenate(tri), np.concatenate(bb), over


# ---------- pairing ----------
def pair(L, names, dsl, H, dsh, spec, low_cast, diag, warn):
    """allowed[part, high shell] and how it was decided."""
    n_parts, n_sh = len(names), int(H["shell"].max()) + 1
    allowed = np.zeros((n_parts, n_sh), bool)
    how = {}
    sh_obj = np.zeros(n_sh, int)
    sh_obj[H["shell"]] = H["obj"]
    hn = [d["name"] for d in dsh]
    done = np.zeros(n_sh, bool)
    if spec:
        for p, hs in spec.items():
            if p not in names:
                raise ValueError(f"--pairs: no low part '{p}'; parts are {names}")
            for h in hs:
                if h not in hn:
                    raise ValueError(f"--pairs: '{h}' is not among the high objects {hn}")
                allowed[names.index(p), sh_obj == hn.index(h)] = True
            how[p] = "given"
        done = np.isin(sh_obj, [hn.index(h) for hs in spec.values() for h in hs])
    else:
        stem = {LOW.sub("", n).lower(): i for i, n in enumerate(names) if LOW.search(n)}
        for j, h in enumerate(hn):
            s = HIGH.sub("", h).lower()
            hit = [k for k in stem if s == k or s.startswith(k + "_") or s.startswith(k + ".")]
            if hit and HIGH.search(h):
                k = max(hit, key=len)
                allowed[stem[k], sh_obj == j] = True
                done |= sh_obj == j
                how[names[stem[k]]] = "name"
    # everything else by geometry: which low part does the shell lie on?
    rng = np.random.default_rng(3)
    P = H["co"][H["tv"]]
    area = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1) + 1e-30
    order = np.argsort(H["shell"], kind="stable")
    start = np.searchsorted(H["shell"][order], np.arange(n_sh + 1))
    pick, own = [], []
    for s in range(n_sh):
        t = order[start[s]:start[s + 1]]
        k = min(max(24, len(t) // 20), 400)
        pick.append(rng.choice(t, k, p=area[t] / area[t].sum()))
        own.append(np.full(k, s))
    pick, own = np.concatenate(pick), np.concatenate(own)
    b = rng.dirichlet((1, 1, 1), len(pick))
    Q = (P[pick] * b[..., None]).sum(1)
    dist, f = low_cast.nearest(Q)
    prt = L["part"][f]
    face = (H["fn"][pick] * L["fn"][f]).sum(1)
    far, flipped = [], []
    for s in range(n_sh):
        m = own == s
        if np.median(dist[m]) > 0.05 * diag:
            far.append(hn[sh_obj[s]])
        near = m & (dist < 0.05 * diag)
        if near.sum() >= 8 and np.mean(face[near] < -0.3) > 0.7 and np.mean(face[near]) < -0.4:
            flipped.append(s)
        if done[s]:
            continue
        c = np.bincount(prt[m], minlength=n_parts) / m.sum()
        good = c >= max(0.25, 0.34 * c.max())
        allowed[good, s] = True
        for p in np.where(good)[0]:
            how.setdefault(names[p], "position")
    if far:
        warn(f"high {sorted(set(far))[:4]} lies far from every low part: forgotten, not aligned, or it needs its own low")
    return allowed, how, np.array(flipped, int)


# ---------- texture space ----------
def grow(valid, px_):
    """Nearest-source index for padding: returns (targets, sources) as flat indices."""
    h, w = valid.shape
    src = np.where(valid.ravel(), np.arange(h * w), -1)
    front = np.where(valid.ravel())[0]
    tg = []
    for _ in range(int(px_)):
        y, x = front // w, front % w
        c, s = [], []
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            ok = (y + dy >= 0) & (y + dy < h) & (x + dx >= 0) & (x + dx < w)
            j = front[ok] + dy * w + dx
            m = src[j] < 0
            c.append(j[m])
            s.append(src[front[ok][m]])
        c, s = np.concatenate(c), np.concatenate(s)
        c, first = np.unique(c, return_index=True)
        if not len(c):
            break
        src[c] = s[first]
        tg.append(c)
        front = c
    t = np.concatenate(tg) if tg else np.empty(0, int)
    return t, src[t]


def fill(a, known):
    """Pull-push: fill unknown texels with a smooth continuation so that no mip level picks up background."""
    a = a * known[..., None]
    lv = [(a, known.astype(float))]
    while min(lv[-1][0].shape[:2]) > 1:
        v, k = lv[-1]
        h, w = v.shape[0] // 2, v.shape[1] // 2
        s = v[:2 * h, :2 * w].reshape(h, 2, w, 2, -1).sum((1, 3))
        n = k[:2 * h, :2 * w].reshape(h, 2, w, 2).sum((1, 3))
        lv.append((s / np.maximum(n, 1)[..., None], (n > 0).astype(float)))
    out = lv[-1][0]
    for v, k in lv[-2::-1]:
        up = np.repeat(np.repeat(out, 2, 0), 2, 1)
        if up.shape[:2] != v.shape[:2]:
            up = np.pad(up, ((0, v.shape[0] - up.shape[0]), (0, v.shape[1] - up.shape[1]), (0, 0)), mode="edge")
        out = np.where(k[..., None] > 0, v, up)
    return out


def curvature(pos, nor, isl, texel):
    """Signed mean curvature in 1/metre from neighbouring texels of the same island: convex > 0."""
    h, w, _ = pos.shape
    out = np.zeros((h, w))
    for rho in (1, 2, 4):
        s, n = np.zeros((h, w)), np.zeros((h, w))
        for dy, dx in ((0, rho), (rho, 0), (rho, rho), (rho, -rho)):
            ya, yb = slice(0, h - dy), slice(dy, h)
            xa, xb = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
            dp, dn = pos[yb, xb] - pos[ya, xa], nor[yb, xb] - nor[ya, xa]
            q = (dp * dp).sum(-1)
            ok = (isl[ya, xa] >= 0) & (isl[ya, xa] == isl[yb, xb]) & (q > 0) & (q < (4 * rho * texel) ** 2)
            k = np.where(ok, (dp * dn).sum(-1) / np.maximum(q, 1e-30), 0)
            s[ya, xa] += k
            n[ya, xa] += ok
            s[yb, xb] += k
            n[yb, xb] += ok
        c = s / np.maximum(n, 1)
        out = np.where(abs(c) > abs(out), c, out)
    return out


def run(low=None, high=None, pairs=None, res=2048, ss=3, maps=("normal", "ao", "cavity", "sky", "curvature", "height", "position", "wnormal", "id"),
        out="//textures", name=None, margin=None, cache=True, hard_deg=40.0, skew_fix=True, max_ext=None, ao_rays=24, ao_dist=0.2, ao_res=None,
        ao_ignore=None, triangulate=False, allow_ngons=False, seed=0, **_):
    t0 = time.time()
    bx.object_mode()
    maps = tuple(maps)
    bad = [m for m in maps if m not in MAPS]
    if bad:
        raise ValueError(f"unknown maps {bad}; choose from {MAPS}")
    warns = []
    warn = warns.append
    allm = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    lows = bx.objects(low) if low else [o for o in allm if LOW.search(o.name)]
    highs = bx.objects(high) if high else [o for o in allm if HIGH.search(o.name) and o not in lows]
    if not lows or not highs:
        raise ValueError("need low and high meshes: pass --low and --high, or name them <part>_low and <part>_high")
    if set(lows) & set(highs):
        raise ValueError("the same object is listed as low and high")
    if triangulate:
        import bmesh
        for o in lows:
            if any(len(p.vertices) > 3 for p in o.data.polygons):
                bm = bmesh.new()
                bm.from_mesh(o.data)
                bmesh.ops.triangulate(bm, faces=bm.faces, quad_method="BEAUTY", ngon_method="BEAUTY")
                bm.to_mesh(o.data)
                bm.free()
    dsl, dsh = [read(o, uvs=True) for o in lows], [read(o) for o in highs]
    ng = {d["name"]: d["ngons"] for d in dsl if d["ngons"]}
    if ng and not allow_ngons:
        raise ValueError(f"low has faces with more than 3 corners {ng}: the engine may split them differently and break the shading. "
                         "Triangulate and ship that mesh (--triangulate does it in place)")
    L, H = merge(dsl, ("nor", "tan", "sgn", "uv")), merge(dsh)
    allc = np.concatenate([L["co"], H["co"]])
    ctr, diag = (allc.min(0) + allc.max(0)) / 2, float(np.linalg.norm(allc.max(0) - allc.min(0)))
    for M in (L, H):                                                    # work around the origin at unit size
        M["co"] = (M["co"] - ctr) / diag
        q = M["co"][M["tv"]]
        n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
        M["area"] = np.linalg.norm(n, axis=1) / 2
        M["fn"] = n / np.maximum(np.linalg.norm(n, axis=1), 1e-30)[:, None]
    L["vid"] = weld(L["co"], 1e-6)
    L["part"], names = low_parts(L, dsl)
    H["shell"] = shells(H["tv"], weld(H["co"], 1e-6))
    if H["shell"].max() > 20000:
        warn(f"the high has {H['shell'].max() + 1} loose shells (triangle soup?): merging by distance would help")
    cage, softn, he, uvbad = low_topology(L, hard_deg)
    if uvbad["hard_edges_without_uv_split"]:
        p = [bx.r(float(v), 3) for v in uvbad["where"][0] * diag + ctr]
        warn(f"{uvbad['hard_edges_without_uv_split']} hard edges have no UV seam (first near {p}): each one bakes a visible line; "
             "add seams there and unwrap again, or make them smooth")
    uvt = L["uv"][L["tl"]]
    si, st, sb, over = raster(uvt, res)
    if over > 0.002 * len(si):
        warn(f"UV overlap on {100 * over / len(si):.1f} % of the texels: only one face wins there (fine for mirrored copies, wrong otherwise)")
    uva = abs((uvt[:, 1, 0] - uvt[:, 0, 0]) * (uvt[:, 2, 1] - uvt[:, 0, 1]) - (uvt[:, 2, 0] - uvt[:, 0, 0]) * (uvt[:, 1, 1] - uvt[:, 0, 1])) / 2
    texel = float(np.sqrt(L["area"].sum() / max(uva.sum(), 1e-12))) / res   # mean texel size in unit space

    with Caster(L["co"], L["tv"]) as lc, Caster(H["co"], H["tv"]) as hc:
        spec = None
        if pairs:
            spec = {k.strip(): [x.strip() for x in v.split(",") if x.strip()] for k, v in (p.split("=") for p in pairs.split(";") if p.strip())} \
                if isinstance(pairs, str) else dict(pairs)
        allowed, how, flipped = pair(L, names, dsl, H, dsh, spec, lc, diag=1.0, warn=warn)
        if len(flipped):
            m = np.isin(H["shell"], flipped)
            warn(f"normals of {int(len(flipped))} high shells pointed inwards ({sorted({dsh[i]['name'] for i in np.unique(H['obj'][m])})[:4]}): used flipped")
            H["fn"][m] *= -1
            hc.n[m] *= -1
            H["nor"][np.unique(H["tl"][m])] *= -1
        empty = [i for i in range(len(names)) if not allowed[i].any()]
        if empty:
            warn(f"no high for {[names[i] for i in empty][:6]}: these texels stay flat")

        # reach per part, measured from the high's own points down to the low part they belong to
        hp = np.concatenate([H["co"][H["tv"]].mean(1), H["co"][H["tv"]].reshape(-1, 3)])
        hs = np.concatenate([H["shell"], np.repeat(H["shell"], 3)])
        if len(hp) > 400_000:
            pick = np.random.default_rng(1).choice(len(hp), 400_000, replace=False)
            hp, hs = hp[pick], hs[pick]
        ext, depth, gap = np.zeros(len(names)), np.zeros(len(names)), {}   # unit space
        for p in range(len(names)):
            tp = np.where(L["part"] == p)[0]
            q = hp[allowed[p][hs]]
            if not len(q):
                continue
            with Caster(L["co"], L["tv"][tp]) as pc:
                d, f = pc.nearest(q)
                a = L["co"][L["tv"][tp][f]]
                b = np.clip(bary(q, a[:, 0], a[:, 1], a[:, 2]), 0, 1)
                b /= b.sum(1)[:, None]
                side = np.sign(((q - (a * b[..., None]).sum(1)) * L["fn"][tp][f]).sum(1))
            up, dn = d[side > 0], d[side <= 0]
            ext[p], depth[p] = (up.max() if len(up) else 0) * 1.02 + 0.5 * texel, (dn.max() if len(dn) else 0) * 1.02 + 0.5 * texel
            gap[p] = float(np.median(d))
            if len(up) > 50 and up.max() > 6 * np.percentile(up, 95) and up.max() > 0.03:
                warn(f"{names[p]}: something stands {up.max() * diag * 1000:.0f} mm above the low (95 % lies within {np.percentile(up, 95) * diag * 1000:.0f} mm): "
                     "model it in the low, cut it from the high, or limit it with --max-ext")
        if max_ext is not None:
            ext = np.minimum(ext, max_ext / diag)

        # width of the zone near each hard edge where rays must keep the averaged direction = reach of the rounded edge
        T = len(L["tv"])
        C3 = L["co"][L["tv"]]
        tri_c = C3.mean(1)
        tri_r = np.linalg.norm(C3 - tri_c[:, None], axis=-1).max(1)
        cand = np.full((T, EDGES), -1, np.int64)
        if len(he["tri"]) and skew_fix:
            k = np.array([0.15, 0.5, 0.85])
            q = (he["A"][:, None] * (1 - k)[None, :, None] + he["B"][:, None] * k[None, :, None]).reshape(-1, 3)
            g, _f = hc.nearest(q)
            g = np.median(g.reshape(-1, 3), 1)
            half = np.radians(np.clip(180 - he["dihedral"], 20, 170)) / 2
            he["w"] = np.clip(1.25 * g / np.maximum(np.tan(half) * (1 / np.sin(half) - 1), 0.05), 2.0 * texel, 0.15)
            by = {}
            for i, p in enumerate(he["patch"]):
                by.setdefault(int(p), []).append(i)
            for p, tris in patch_tris(L, he["patch"]).items():
                ed = np.array(by[p], int)
                A, E, W = he["A"][ed], he["B"][ed] - he["A"][ed], he["w"][ed]
                for a in range(0, len(tris), 512):
                    t = tris[a:a + 512]
                    v = tri_c[t][:, None] - A[None]
                    q = np.clip(dot(v, E[None]) / np.maximum(dot(E, E), 1e-30)[None], 0, 1)
                    r = (np.linalg.norm(v - q[..., None] * E[None], axis=-1) - tri_r[t][:, None]) / W[None]
                    o = np.argsort(r, 1)[:, :EDGES]
                    cand[t[:, None], np.arange(o.shape[1])[None]] = np.where(np.take_along_axis(r, o, 1) < 1, ed[o], -1)
        elif not skew_fix:
            softn = cage
        # distance to an edge inside a flat triangle is linear in the barycentric coordinates: store the three corner values
        kmax = int((cand >= 0).sum(1).max()) if len(cand) else 0
        has_e = cand[:, :kmax] >= 0
        if kmax:
            A, E, W = he["A"][cand[:, :kmax]], he["B"][cand[:, :kmax]] - he["A"][cand[:, :kmax]], he["w"][cand[:, :kmax]]
            el = np.linalg.norm(E, axis=-1)
            side = unit(cross(np.broadcast_to(L["fn"][:, None], E.shape), E))
            rel = C3[:, None] - A[:, :, None]                               # T, k, corner, 3
            across = (np.einsum("tkci,tki->tkc", rel, side) / W[..., None]).astype(np.float32)
            along = (np.einsum("tkci,tki->tkc", rel, E) / np.maximum(el ** 2, 1e-30)[..., None]).astype(np.float32)
            stretch = (el / W).astype(np.float32)
            across[~has_e] = 9.0

        f32 = np.float32
        N3, T3, S3 = L["nor"][L["tl"]].astype(f32), L["tan"][L["tl"]].astype(f32), L["sgn"][L["tl"][:, 0]].astype(f32)
        C3, G3, F3, FN = C3.astype(f32), cage.astype(f32), softn.astype(f32), L["fn"].astype(f32)
        HC, HN, HF, sh = H["co"][H["tv"]].astype(f32), H["nor"][H["tl"]].astype(f32), H["fn"].astype(f32), H["shell"]
        nn = len(names)
        fed = allowed.any(1)
        stat = np.zeros((nn, 7))                                         # samples, hits, closest point, miss, shortened, buried, steep
        eps = 1e-5

        def shoot(t, b):
            """One ray per sample. Returns tangent normal, world normal, hit point, height, high triangle, weight."""
            P, part = mix(C3, t, b), L["part"][t]
            u = np.ones(len(t), f32)
            for j in range(kmax):
                s_ = dot(b, along[t, j])
                s_ = np.maximum(np.maximum(-s_, s_ - 1), 0) * stretch[t, j]
                u = np.minimum(u, np.sqrt(dot(b, across[t, j]) ** 2 + s_ * s_))
            u = (u * u * (3 - 2 * u))[:, None]
            D = unit(mix(G3, t, b) * (1 - u) + mix(F3, t, b) * u)
            e = ext[part].astype(f32)
            free, ff = lc.cast(P + D * eps, D, np.maximum(2 * e, eps))
            facing = np.where(ff >= 0, dot(FN[ff], D), 0)
            lim = (ff >= 0) & (facing < 0)
            e = np.where(lim, np.minimum(e, 0.5 * free), e).astype(f32)
            f, dist = np.full(len(t), -1, np.int64), np.zeros(len(t), f32)
            q = np.where(fed[part])[0]
            pq = part[q]
            dd, f[q] = hc.front(P[q] + D[q] * e[q][:, None], -D[q], e[q] + depth[pq] + eps, facing=-1,
                                skip=lambda r, tr: ~allowed[pq[r], sh[tr]], rounds=10)
            dist[q] = np.where(np.isfinite(dd), dd, 0)
            X = P + D * (e - dist)[:, None]
            stat[:, 0] += np.bincount(part, minlength=nn)
            stat[:, 1] += np.bincount(part[f >= 0], minlength=nn)
            mi = np.where((f < 0) & fed[part])[0]
            if len(mi):                                                  # a gap in the high: take the closest facing point
                d, g = hc.nearest(P[mi])
                good = allowed[part[mi], sh[g]] & (dot(HF[g], D[mi]) > 0.05) & (d < 2 * (ext + depth)[part[mi]] + 2 * texel)
                k = mi[good]
                f[k] = g[good]
                X[k] = np.einsum("ij,ijk->ik", flat_bary(P[k], HC[f[k]]), HC[f[k]])
                stat[:, 2] += np.bincount(part[k], minlength=nn)
                stat[:, 3] += np.bincount(part[mi[~good]], minlength=nn)
            stat[:, 4] += np.bincount(part[lim], minlength=nn)
            stat[:, 5] += np.bincount(part[(ff >= 0) & (facing > 0)], minlength=nn)
            nl, tn = mix(N3, t, b), mix(T3, t, b)
            hit = f >= 0
            wn = unit(nl)
            fh = f[hit]
            wn[hit] = unit(np.einsum("ij,ijk->ik", flat_bary(X[hit], HC[fh]).astype(f32), HN[fh]))
            bt = S3[t][:, None] * cross(nl, tn)
            c0 = cross(bt, nl)
            det = dot(tn, c0)
            m = unit(np.stack([dot(wn, c0), dot(wn, cross(nl, tn)), dot(wn, cross(tn, bt))], 1) / np.where(abs(det) < 1e-9, 1e-9, det)[:, None])
            stat[:, 6] += np.bincount(part[m[:, 2] < 0.05], minlength=nn)
            return m, wn, X, np.where(hit, dot(X - P, D), 0), f, np.where(hit | ~fed[part], 1.0, 1e-3)

        acc = {k: np.zeros((res * res, n)) for k, n in (("n", 3), ("wn", 3), ("p", 3), ("h", 1), ("w", 1))}
        hid, lowtri, lowb = np.full(res * res, -1, np.int64), np.full(res * res, -1, np.int64), np.zeros((res * res, 3), f32)

        def collect(tx, t, b):
            for a in range(0, len(tx), BATCH):
                i, tt = tx[a:a + BATCH], t[a:a + BATCH]
                m, wn, X, h, f, w = shoot(tt, b[a:a + BATCH])
                acc["w"][:, 0] += np.bincount(i, w, res * res)
                for k, v in (("n", m), ("wn", wn), ("p", X), ("h", h[:, None])):
                    for ch in range(v.shape[1]):
                        acc[k][:, ch] += np.bincount(i, w * v[:, ch], res * res)
                hid[i[f >= 0]] = f[f >= 0]
                new = lowtri[i] < 0                                      # the first pass sits at the texel centre: it wins
                lowtri[i[new]], lowb[i[new]] = tt[new], b[a:a + BATCH][new]
        collect(si, st, sb)
        n_samples = len(si)
        if ss > 1:                                                       # supersample only where the normal or the surface changes
            seen = (acc["w"][:, 0] > 0).reshape(res, res)
            wv = unit(acc["wn"]).reshape(res, res, 3).astype(f32)
            busy = np.zeros((res, res), bool)
            for ax in (0, 1):
                a_, b_ = [slice(None)] * 2, [slice(None)] * 2
                a_[ax], b_[ax] = slice(None, -1), slice(1, None)
                a_, b_ = tuple(a_), tuple(b_)
                d = (seen[a_] != seen[b_]) | (seen[a_] & seen[b_] & (dot(wv[a_], wv[b_]) < 0.9994))
                busy[a_] |= d
                busy[b_] |= d
            fi, ft, fb, _o = raster(uvt, res * ss, busy)
            tx = (fi // (res * ss)) // ss * res + (fi % (res * ss)) // ss
            clear = np.unique(tx)
            for v in acc.values():
                v[clear] = 0
            collect(tx, ft, fb)
            n_samples += len(tx)
        valid = acc["w"][:, 0] > 0
        for k in ("n", "wn", "p", "h"):
            acc[k][valid] /= acc["w"][valid]
        nmap, wmap = unit(acc["n"]), unit(acc["wn"])
        inv = valid & (nmap[:, 2] < 0.02)                                # BC5 rebuilds z as positive: keep it representable
        nmap[inv, 2] = 0.02
        nmap = unit(nmap)
        vis = {}
        if {"ao", "cavity", "sky", "bent"} & set(maps):
            vis = visibility(hc, H, dsh, acc["p"], wmap, valid, res, min(ao_res or max(res // 2, 256), res), int(ao_rays), ao_dist, ao_ignore, texel, seed)
    t_ray = time.time()

    # ---------- maps ----------
    name = bpy.path.clean_name(name or LOW.sub("", lows[0].name) or lows[0].name)
    out = bpy.path.abspath(out)
    if out.startswith("//"):
        raise ValueError("--out is relative to an unsaved file: pass an absolute folder")
    margin = max(int(res / 128), 2) if margin is None else margin
    V = valid.reshape(res, res)
    tg, sr = grow(V, margin)
    known = V.copy()
    known.ravel()[tg] = True

    def finish(a, far=True):
        a = np.array(a, float).reshape(res, res, -1)
        fl = a.reshape(res * res, -1)
        fl[tg] = fl[sr]
        return fill(a, known) if far else a
    files, facts = {}, {}

    def put(key, a, bits=8, dither=False, sub="maps", suffix=""):
        files[key] = px.save(os.path.join(out, sub, f"T_{name}_{suffix or key}.png"), a, bits, dither, level=1 if bits == 16 else 4)
    if "normal" in maps:
        a = unit(finish(nmap)) * 0.5 + 0.5
        put("normal", a, 8, True, "", "Normal")
        put("normal16", a, 16, suffix="Normal16")
    if "ao" in maps:
        put("ao", finish(vis["ao"]), 8, sub="", suffix="AO")
    for k in ("cavity", "sky"):
        if k in maps:
            put(k, finish(vis[k]), 8, suffix=k.capitalize())
    if "bent" in maps:
        put("bent", unit(finish(vis["bent"])) * 0.5 + 0.5, 16, suffix="BentWorld")
    if cache or "curvature" in maps:
        isl = np.full(res * res, -1, np.int64)
        isl[valid] = islands(L)[lowtri[valid]]
        cur = curvature(acc["p"].reshape(res, res, 3), wmap.reshape(res, res, 3), isl.reshape(res, res), texel).ravel()
    if "curvature" in maps:
        r0 = 0.006
        put("curvature", finish(0.5 + 0.5 * np.tanh(cur * r0)), 16, suffix="Curvature")
        facts["curvature"] = {"radius_mm": bx.r(r0 * diag * 1000, 3), "decode": "k[1/mm] = atanh(2*v-1)/radius_mm, convex > 0"}
    if "height" in maps:
        hr = float(np.abs(acc["h"][valid]).max()) or 1e-6
        put("height", finish(0.5 + 0.5 * acc["h"] / hr), 16, suffix="Height")
        facts["height"] = {"range_mm": bx.r(hr * diag * 1000, 4), "decode": "mm above the low = (2*v-1)*range_mm"}
    if "position" in maps:
        lo, hi = acc["p"][valid].min(0), acc["p"][valid].max(0)
        side = float((hi - lo).max())
        put("position", finish((acc["p"] - lo) / side), 16, suffix="Position")
        facts["position"] = {"origin_m": [bx.r(float(v), 6) for v in lo * diag + ctr], "size_m": bx.r(side * diag, 6), "decode": "world m = origin + v*size"}
    if "wnormal" in maps:
        put("wnormal", unit(finish(wmap)) * 0.5 + 0.5, 16, suffix="WorldNormal")
    key = H["obj"].astype(np.int64) * 1000 + H["mat"]
    ids, ix = np.unique(key, return_inverse=True)
    label = [f"{dsh[k // 1000]['name']}|{dsh[k // 1000]['mats'][k % 1000] if k % 1000 < len(dsh[k // 1000]['mats']) else ''}" for k in ids.tolist()]
    if "id" in maps:
        pal = palette(len(ids))
        a = np.zeros((res * res, 3))
        m = hid >= 0
        a[m] = pal[ix[hid[m]]]
        put("id", finish(a, far=False), 8, suffix="ID")
        facts["id"] = {n: [int(round(c * 255)) for c in pal[i]] for i, n in enumerate(label)}

    # ---------- report ----------
    mm = diag * 1000
    if cache:                                                            # everything surface_author.py needs, one row per covered texel
        i = np.where(valid)[0]
        t, b = lowtri[i], lowb[i]
        f = os.path.join(out, "maps", f"T_{name}_bake.npz")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        one = np.ones(len(i), f32)
        np.savez(f, texel=i.astype(np.int32), pos=(acc["p"][i] * mm).astype(f32), nor=wmap[i].astype(np.float16), n0=mix(N3, t, b).astype(np.float16),
                 t0=mix(T3, t, b).astype(np.float16), sg=S3[t].astype(np.int8), ao=(vis["ao"][i] if vis else one).astype(np.float16),
                 cav=(vis["cavity"][i] if vis else one).astype(np.float16), sky=(vis["sky"][i] if vis else one).astype(np.float16),
                 cur=(cur[i] / mm).astype(f32), hgt=(acc["h"][i, 0] * mm).astype(f32), part=L["part"][t].astype(np.int16),
                 mat=owner(np.where(hid[i] >= 0, ix[np.maximum(hid[i], 0)], -1), isl[i], L["part"][t]).astype(np.int16), isl=isl[i].astype(np.int32))
        files["cache"] = f
    parts = []
    for p, n in enumerate(names):
        c = [float(v) for v in stat[p]]
        if not c[0]:
            warn(f"{n} covers no texel: its UVs lie outside 0-1 or are collapsed")
            continue
        on = sorted({dsh[o]["name"] for o in np.unique(H["obj"][allowed[p][H["shell"]]])}) if allowed[p].any() else []
        parts.append({"part": n, "high": on[:6], "paired_by": how.get(n, "none"), "reach_out_mm": bx.r(float(ext[p] * mm), 2), "reach_in_mm": bx.r(float(depth[p] * mm), 2),
                      "typical_gap_mm": bx.r(gap.get(p, 0) * mm, 2), "samples": int(c[0]), "miss_pct": bx.r(100 * c[3] / c[0], 3),
                      "closest_point_pct": bx.r(100 * c[2] / c[0], 2), "ray_shortened_pct": bx.r(100 * c[4] / c[0], 2),
                      "buried_pct": bx.r(100 * c[5] / c[0], 1), "over_90deg_pct": bx.r(100 * c[6] / c[0], 3)})
    tot = [float(v) for v in stat.sum(0)]
    for q in parts:
        if q["miss_pct"] > 0.5 and q["high"]:
            warn(f"{q['part']}: {q['miss_pct']} % of the texels met no surface of {q['high'][:2]}: hole in the high, or low and high are not aligned")
        if q["over_90deg_pct"] > 0.5:
            warn(f"{q['part']}: {q['over_90deg_pct']} % of the texels need a normal more than 87 degrees off the low's shading: "
                 "split the smoothing there (hard edge + UV seam) or add a support edge")
        if q["buried_pct"] > 25:
            warn(f"{q['part']}: {q['buried_pct']} % of its texels lie inside another part: delete hidden faces and give the space back to the UVs")
    ok = tot[3] <= 0.005 * tot[0] and not any(q["miss_pct"] > 2 for q in parts)
    result = {"ok": bool(ok), "files": files, "res": res, "px_per_m": bx.r(1 / (texel * diag), 1), "texel_mm": bx.r(texel * mm, 3), "margin_px": margin,
            "low_tris": len(L["tv"]), "high_tris": len(H["tv"]), "uv_coverage": bx.r(float(V.mean()), 3), "parts": parts,
            "miss_pct": bx.r(100 * tot[3] / tot[0], 3), "clamped_texels_pct": bx.r(100 * float(inv.sum()) / max(int(valid.sum()), 1), 3),
            "hard_edges_without_uv_split": uvbad["hard_edges_without_uv_split"], "decode": facts, "warnings": warns,
            "seconds": {"rays": bx.r(t_ray - t0, 1), "total": bx.r(time.time() - t0, 1)}}
    if cache:
        meta = {"cache": os.path.basename(files["cache"]), "name": name, "centre_m": [float(v) for v in ctr], "parts": names, "materials": label,
                **{k: v for k, v in result.items() if k != "parts"}, "part_report": parts}
        files["manifest"] = os.path.join(out, "maps", f"T_{name}_bake.json")
        with open(files["manifest"], "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=1, default=str)
    return result


def owner(mat, *groups):
    """Texels whose ray found nothing take the material most common on their UV island, then on their part."""
    mat = mat.copy()
    for g in groups:
        miss = np.where(mat < 0)[0]
        if not len(miss):
            break
        n, k = int(mat.max()) + 1, int(g.max()) + 1
        c = np.bincount(g[mat >= 0] * n + mat[mat >= 0], minlength=n * k).reshape(k, n)
        mat[miss] = np.where(c.sum(1)[g[miss]] > 0, c.argmax(1)[g[miss]], -1)
    return mat


def patch_tris(L, want):
    """patch id -> its triangles, for the patches in `want`."""
    want = np.unique(want)
    order = np.argsort(L["patch"], kind="stable")
    q = L["patch"][order]
    return {int(p): order[a:b] for p, a, b in zip(want, np.searchsorted(q, want), np.searchsorted(q, want, side="right"))}


def islands(L):
    """UV island of each low triangle (triangles that share an edge with the same UVs)."""
    q = np.unique(np.round(np.concatenate([L["uv"][L["tl"]].reshape(-1, 2), np.repeat(L["vid"][L["tv"]].reshape(-1), 1)[:, None]], 1), 6), axis=0, return_inverse=True)[1].reshape(-1, 3)
    lab = labels(int(q.max()) + 1, np.concatenate([q[:, 0], q[:, 1]]), np.concatenate([q[:, 1], q[:, 2]]))
    return lab[q[:, 0]]


def palette(n):
    i = np.arange(max(n, 1))
    h, s, v = (i * 0.61803399) % 1, 0.55 + 0.4 * ((i // 7) % 2), 0.95 - 0.3 * ((i // 3) % 3) / 2
    k = (h[:, None] * 6 + np.array([5, 3, 1])[None]) % 6
    return np.round((v[:, None] - v[:, None] * s[:, None] * np.clip(np.minimum(k, 4 - k), 0, 1)) * 255) / 255


def visibility(hc, H, dsh, pos, nor, valid, res, ares, K, dist, ignore, texel, seed):
    """AO (long range), cavity (short range), sky (light from above) and bent normal from one set of rays per coarse texel."""
    f32 = np.float32
    k = max(res // ares, 1)
    n = res // k
    yy, xx = np.meshgrid(np.arange(n) * k + k // 2, np.arange(n) * k + k // 2, indexing="ij")
    j = (yy * res + xx).ravel()
    keep = np.where(valid[j])[0]
    P, N = pos[j[keep]].astype(f32), nor[j[keep]].astype(f32)
    U, W = (v.astype(f32) for v in frame(N))
    base = hemisphere(K * 16, seed).reshape(K, 16, 3).astype(f32)        # 16 interleaved sets, one per cell of a 4 x 4 tile
    ky, kx = keep // n, keep % n
    cell = np.random.default_rng(5).permutation(16)[(ky % 4) * 4 + kx % 4]
    skip = None
    if ignore:
        skip = np.isin(H["obj"], [i for i, d in enumerate(dsh) if d["name"] in set(ignore)])
        skip = skip if skip.any() else None
    short = max(0.02, 4 * texel * k)
    o = P + N * max(2e-5, 0.15 * texel)
    V, skyw = np.zeros((len(P), 6), f32), np.zeros(len(P), f32)          # ao, cavity, sky, bent xyz
    for r in range(K):
        d = base[r, cell]
        d = U * d[:, :1] + W * d[:, 1:2] + N * d[:, 2:]
        t, f = hc.cast(o, d, dist)
        if skip is not None:
            h = np.where(f >= 0)[0]
            h = h[skip[f[h]]]
            for _ in range(6):
                if not len(h):
                    break
                t2, f2 = hc.cast(o[h] + d[h] * (t[h] + 1e-5)[:, None], d[h], dist)
                t[h], f[h] = t[h] + 1e-5 + t2, f2
                h = h[(f2 >= 0) & skip[np.maximum(f2, 0)]]
        t = np.minimum(t, dist).astype(f32)
        seen = (t / f32(dist)) ** 2                                      # near blockers count fully, far ones fade out
        up = np.maximum(d[:, 2], 0)
        V[:, 0] += seen
        V[:, 1] += np.minimum(t / f32(short), 1)
        V[:, 2] += up * seen
        skyw += up
        V[:, 3:] += d * seen[:, None]
    V[:, :2] /= K
    V[:, 2] = V[:, 2] / np.maximum(skyw, 1e-6) * np.clip(N[:, 2] * 0.5 + 0.5, 0, 1)
    V[:, 3:] /= K
    G = np.full((n + 4, n + 4), -1, np.int64)                            # padded grid of coarse samples
    G[ky + 2, kx + 2] = np.arange(len(keep))
    S, w = np.zeros_like(V), np.zeros(len(V), f32)
    for dy in range(-2, 2):                                              # average the interleave tile over the same surface
        for dx in range(-2, 2):
            q = G[ky + 2 + dy, kx + 2 + dx]
            e = P - P[q]
            g = (q >= 0) & (dot(N, N[q]) > 0.9) & (dot(e, e) < (8 * texel * k) ** 2)
            S += np.where(g[:, None], V[q], 0)
            w += g
    V = S / np.maximum(w, 1)[:, None]
    fi = np.where(valid)[0]
    fy, fx = fi // res, fi % res
    cy, cx = (fy - k // 2) / k, (fx - k // 2) / k
    y0, x0 = np.floor(cy).astype(int), np.floor(cx).astype(int)
    ty, tx = (cy - y0).astype(f32), (cx - x0).astype(f32)
    Nf = nor[fi].astype(f32)
    A, w = np.zeros((len(fi), 6), f32), np.zeros(len(fi), f32)

    def gather(m, reach, soft):
        for dy in range(*reach):
            for dx in range(*reach):
                q = G[np.clip(y0[m] + dy + 2, 0, n + 3), np.clip(x0[m] + dx + 2, 0, n + 3)]
                g = np.maximum(soft - abs(ty[m] - dy), 0) * np.maximum(soft - abs(tx[m] - dx), 0) * np.maximum(dot(Nf[m], N[q]), 0) ** 8
                g = np.where(q >= 0, g, 0).astype(f32)
                A[m] += V[q] * g[:, None]
                w[m] += g
    for a in range(0, len(fi), BATCH):
        gather(slice(a, a + BATCH), (0, 2), 1.0)                         # bilinear where the four neighbours share the surface
    m = np.where(w < 0.3)[0]
    A[m], w[m] = 0, 0
    gather(m, (-1, 3), 2.5)
    lost = w <= 1e-6
    A /= np.maximum(w, 1e-6)[:, None]
    A[lost, :3], A[lost, 3:] = 1.0, Nf[lost]
    full = np.zeros((res * res, 6), f32)
    full[fi] = A
    return {"ao": full[:, 0], "cavity": full[:, 1], "sky": full[:, 2], "bent": unit(full[:, 3:])}


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--low", nargs="+", default=None, help="low objects (default: names ending in _low)")
    p.add_argument("--high", nargs="+", default=None, help="high objects (default: names ending in _high*)")
    p.add_argument("--pairs", default=None, help="explicit pairing: A_low=A_high,A_bolts;B_low=B_high")
    p.add_argument("--res", type=int, default=2048)
    p.add_argument("--ss", type=int, default=3, help="supersampling per axis where the normal changes (1 = draft)")
    p.add_argument("--maps", nargs="+", default=["normal", "ao", "cavity", "sky", "curvature", "height", "position", "wnormal", "id"], choices=MAPS)
    p.add_argument("--out", required=True)
    p.add_argument("--name", default=None)
    p.add_argument("--margin", type=int, default=None, help="padding in px (default res/128)")
    p.add_argument("--hard-deg", dest="hard_deg", type=float, default=40.0, help="edges sharper than this count as corners for the ray direction")
    p.add_argument("--no-skew-fix", dest="skew_fix", action="store_false")
    p.add_argument("--max-ext", dest="max_ext", type=float, default=None, help="cap the outward reach, metres")
    p.add_argument("--ao-rays", dest="ao_rays", type=int, default=24)
    p.add_argument("--ao-dist", dest="ao_dist", type=float, default=0.2, help="AO range as a fraction of the asset diagonal")
    p.add_argument("--ao-res", dest="ao_res", type=int, default=None)
    p.add_argument("--ao-ignore", dest="ao_ignore", nargs="*", default=None, help="high objects that cast no AO (floaters, moving parts)")
    p.add_argument("--triangulate", action="store_true", help="triangulate the low in place first (then ship that mesh)")
    p.add_argument("--no-cache", dest="cache", action="store_false", help="skip the npz + json that surface_author.py reads")
    p.add_argument("--allow-ngons", dest="allow_ngons", action="store_true")
    p.add_argument("--save", default=None)
    bx.cli(run, p)
