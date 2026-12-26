"""Player's-eye bake grader: how different are low + normal map and the real high, pixel by pixel, from N views?

Orthographic rays from `views` directions hit the low (decoded with the map in MikkTSpace) and the high (its own smooth
normals). Only pixels where both are hit within `depth_tol` count; the angle between the two normals is the error.
No rendering, no randomness. grade(low_ob, normal_png, high_obs) -> dict with mean / p50 / p90 / p99 degrees, share > 15 deg,
per part and per view numbers, silhouette IoU and texel facts (inverted, flat).
Usage: blender -b f.blend -P parity.py -- --low SM_X --high A_high B_high --normal T_X_N.png [--out score.json] [--heat heat.png]
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

RES = 180
VIEWS = [(0, -1, 0.0), (0, 1, 0.0), (1, 0, 0.0), (-1, 0, 0.0), (0, 0, 1), (-0.7, -0.7, 0.5), (0.7, -0.7, 0.5), (0.7, 0.7, 0.5),
         (-0.7, 0.7, 0.5), (0, -0.8, 0.6), (0.9, -0.3, -0.3), (-0.9, -0.3, -0.3)]


def mesh_arrays(ob, uvs=False):
    dg = bpy.context.evaluated_depsgraph_get()
    oe = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(oe, preserve_all_data_layers=True, depsgraph=dg)
    me.calc_loop_triangles()
    if uvs:
        me.calc_tangents(uvmap=me.uv_layers.active.name)
    nv, nl, nt = len(me.vertices), len(me.loops), len(me.loop_triangles)
    M = np.array(ob.matrix_world)
    R = M[:3, :3]
    N_ = np.linalg.inv(R).T

    def get(coll, attr, n, k, dt=np.float32):
        a = np.empty(n * k, dt)
        coll.foreach_get(attr, a)
        return a.reshape(n, k) if k > 1 else a
    d = {"co": get(me.vertices, "co", nv, 3).astype(float) @ R.T + M[:3, 3],
         "tv": get(me.loop_triangles, "vertices", nt, 3, np.int32), "tl": get(me.loop_triangles, "loops", nt, 3, np.int32),
         "tp": get(me.loop_triangles, "polygon_index", nt, 1, np.int32)}
    nor = get(me.corner_normals, "vector", nl, 3).astype(float) @ N_.T
    d["nor"] = nor / np.maximum(np.linalg.norm(nor, axis=1), 1e-12)[:, None]
    if uvs:
        d["tan"] = get(me.loops, "tangent", nl, 3).astype(float) @ R.T
        d["sgn"] = get(me.loops, "bitangent_sign", nl, 1).astype(float)
        uv = np.empty(nl * 2, np.float32)
        me.uv_layers.active.uv.foreach_get("vector", uv)
        d["uv"] = uv.reshape(nl, 2).astype(float)
        at = me.attributes.get("part")
        d["part"] = get(at.data, "value", len(me.polygons), 1, np.int32) if at else np.zeros(len(me.polygons), np.int32)
    bpy.data.meshes.remove(me)
    return d


def merge(ds):
    out, vo, lo = {"co": [], "tv": [], "tl": [], "nor": []}, 0, 0
    for d in ds:
        out["co"].append(d["co"]); out["nor"].append(d["nor"])
        out["tv"].append(d["tv"] + vo); out["tl"].append(d["tl"] + lo)
        vo += len(d["co"]); lo += len(d["nor"])
    return {k: np.concatenate(v) for k, v in out.items()}


def bary(P, A, B, C):
    v0, v1, v2 = B - A, C - A, P - A
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-30)
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    return np.stack([1 - v - w, v, w], 1)


def interp(d, key, tri, b):
    return (d[key][d["tl"][tri]] * b[..., None]).sum(1)


def unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=1), 1e-12)[:, None]


def load_map(path):
    img = bpy.data.images.load(os.path.abspath(path), check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    return a.reshape(h, w, 4)[..., :3].astype(float)


def sample(tex, uv):
    h, w, _ = tex.shape
    x, y = uv[:, 0] * w - 0.5, uv[:, 1] * h - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    g = lambda i, j: tex[np.clip(j, 0, h - 1), np.clip(i, 0, w - 1)]
    return (g(x0, y0) * (1 - fx) + g(x0 + 1, y0) * fx) * (1 - fy) + (g(x0, y0 + 1) * (1 - fx) + g(x0 + 1, y0 + 1) * fx) * fy


def cast(bvh, O, D, far):
    tri = np.full(len(O), -1, np.int64)
    t = np.full(len(O), np.inf)
    rc = bvh.ray_cast
    for i, o in enumerate(O.tolist()):
        h = rc(o, D, far)
        if h[2] is not None:
            tri[i], t[i] = h[2], h[3]
    return tri, t


def grade(low, normal_png, highs, res=RES, views=VIEWS, depth_tol=0.012, parts=None, heat=None):
    L = mesh_arrays(low, uvs=True)
    H = merge([mesh_arrays(o) for o in highs])
    bl = BVHTree.FromPolygons(L["co"].tolist(), L["tv"].tolist())
    bh = BVHTree.FromPolygons(H["co"].tolist(), H["tv"].tolist())
    tex = load_map(normal_png)
    allc = np.concatenate([L["co"], H["co"]])
    ctr, rad = (allc.min(0) + allc.max(0)) / 2, np.linalg.norm(allc.max(0) - allc.min(0)) / 2
    errs, prt, per_view, tiles, iou = [], [], [], [], []
    for d in views:
        f = -np.array(d, float) / np.linalg.norm(d)
        up = np.array((0, 0, 1.0)) if abs(f[2]) < 0.95 else np.array((0, 1.0, 0))
        r = np.cross(f, up); r /= np.linalg.norm(r)
        u = np.cross(r, f)
        s = (np.arange(res) + 0.5) / res * 2 - 1
        X, Y = np.meshgrid(s * rad, s * rad)
        O = ctr - f * rad * 1.5 + X.ravel()[:, None] * r + Y.ravel()[:, None] * u
        tl, zl = cast(bl, O, f.tolist(), rad * 4)
        th, zh = cast(bh, O, f.tolist(), rad * 4)
        ml, mh = tl >= 0, th >= 0
        iou.append(float((ml & mh).sum() / max((ml | mh).sum(), 1)))
        ok = np.where(ml & mh & (np.abs(np.where(ml, zl, 0) - np.where(mh, zh, 0)) < depth_tol))[0]
        P = O[ok] + f * zl[ok][:, None]
        tv = L["tv"][tl[ok]]
        b = bary(P, L["co"][tv[:, 0]], L["co"][tv[:, 1]], L["co"][tv[:, 2]])
        n, t, uv = unit(interp(L, "nor", tl[ok], b)), interp(L, "tan", tl[ok], b), interp(L, "uv", tl[ok], b)
        sg = L["sgn"][L["tl"][tl[ok]][:, 0]][:, None]
        c = sample(tex, uv) * 2 - 1
        nl = unit(c[:, :1] * t + c[:, 1:2] * (sg * np.cross(n, t)) + c[:, 2:3] * n)
        Q = O[ok] + f * zh[ok][:, None]
        hv = H["tv"][th[ok]]
        nh = unit(interp(H, "nor", th[ok], bary(Q, H["co"][hv[:, 0]], H["co"][hv[:, 1]], H["co"][hv[:, 2]])))
        e = np.degrees(np.arccos(np.clip((nl * nh).sum(1), -1, 1)))
        errs.append(e); prt.append(L["part"][L["tp"][tl[ok]]])
        per_view.append({"dir": list(d), "mean": round(float(e.mean()), 2), "gt15": round(float((e > 15).mean()), 4)})
        if heat:
            im = np.zeros((res * res, 3)); im[ml] = 0.25
            v = np.clip(e / 45, 0, 1)
            im[ok] = np.stack([v, 0.55 * (1 - v), 0.15 + 0 * v], 1)
            tiles.append(im.reshape(res, res, 3))
    e, p = np.concatenate(errs), np.concatenate(prt)
    q = lambda x: round(float(np.percentile(e, x)), 2)
    z = tex[..., 2]
    flat = np.abs(tex - np.array([0.502, 0.502, 1.0])).max(-1) < 0.006
    out = {"pixels": int(len(e)), "mean_deg": round(float(e.mean()), 3), "p50": q(50), "p90": q(90), "p99": q(99),
           "share_gt15": round(float((e > 15).mean()), 4), "share_gt45": round(float((e > 45).mean()), 4),
           "silhouette_iou": round(float(np.mean(iou)), 4), "inverted_texels": round(float((z < 0.5).mean()), 5),
           "flat_texels": round(float(flat.mean()), 4), "per_view": per_view,
           "per_part": {str(parts[k] if parts else k): {"mean": round(float(e[p == k].mean()), 2), "gt15": round(float((e[p == k] > 15).mean()), 4),
                                                       "n": int((p == k).sum())} for k in np.unique(p)}}
    if heat:
        cols = 4
        rows = [np.concatenate(tiles[i:i + cols] + [np.zeros_like(tiles[0])] * (cols - len(tiles[i:i + cols])), 1)
                for i in range(0, len(tiles), cols)]
        im = np.concatenate(rows[::-1], 0)
        h, w, _ = im.shape
        g = bpy.data.images.new("heat", w, h)
        g.pixels.foreach_set(np.concatenate([im, np.ones((h, w, 1))], -1).astype(np.float32).ravel())
        g.filepath_raw, g.file_format = os.path.abspath(heat), "PNG"
        g.save()
    return out


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:]

    def opt(k, many=False):
        if k not in a:
            return None
        i = a.index(k) + 1
        j = i
        while j < len(a) and not a[j].startswith("--"):
            j += 1
        return a[i:j] if many else a[i]
    r = grade(bpy.data.objects[opt("--low")], opt("--normal"), [bpy.data.objects[n] for n in opt("--high", True)], heat=opt("--heat"))
    if opt("--out"):
        json.dump(r, open(opt("--out"), "w"), indent=1)
    print("@@JSON@@" + json.dumps(r))
