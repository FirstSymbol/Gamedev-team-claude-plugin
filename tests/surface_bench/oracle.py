"""Lower bound for a bake: the normal map that fits the grader's own views best (least squares per texel).

No projection bake can beat it on parity.py, so (score - oracle) is what a better baker could still win; the rest is
low/high parallax and needs more triangles. Returns the path of the map.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts")]
import _pix as px  # noqa: E402
import parity as G  # noqa: E402
from _rays import Caster  # noqa: E402


def bake(low, highs, base_png, out_png, res=1024, view_res=700, depth_tol=0.012):
    L = G.mesh_arrays(low, uvs=True)
    H = G.merge([G.mesh_arrays(o) for o in highs])
    base = px.load(base_png)[::-1]                       # bottom-up like parity's own loader
    s, w = np.zeros((res * res, 3)), np.zeros(res * res)
    allc = np.concatenate([L["co"], H["co"]])
    ctr, rad = (allc.min(0) + allc.max(0)) / 2, np.linalg.norm(allc.max(0) - allc.min(0)) / 2
    with Caster(L["co"], L["tv"]) as cl, Caster(H["co"], H["tv"]) as ch:
        for d in G.VIEWS:
            f = -np.array(d, float) / np.linalg.norm(d)
            up = np.array((0, 0, 1.0)) if abs(f[2]) < 0.95 else np.array((0, 1.0, 0))
            r = np.cross(f, up); r /= np.linalg.norm(r)
            u = np.cross(r, f)
            g = (np.arange(view_res) + 0.5) / view_res * 2 - 1
            X, Y = np.meshgrid(g * rad, g * rad)
            O = ctr - f * rad * 1.5 + X.ravel()[:, None] * r + Y.ravel()[:, None] * u
            zl, tl = cl.cast(O, f, rad * 4)
            zh, th = ch.cast(O, f, rad * 4)
            ok = np.where((tl >= 0) & (th >= 0) & (np.abs(np.where(tl >= 0, zl, 0) - np.where(th >= 0, zh, 0)) < depth_tol))[0]
            P = O[ok] + f * zl[ok][:, None]
            b = cl.bary(P, tl[ok])
            n, t, uv = G.unit(G.interp(L, "nor", tl[ok], b)), G.interp(L, "tan", tl[ok], b), G.interp(L, "uv", tl[ok], b)
            bt = L["sgn"][L["tl"][tl[ok]][:, 0]][:, None] * np.cross(n, t)
            nh = G.unit(G.interp(H, "nor", th[ok], ch.bary(O[ok] + f * zh[ok][:, None], th[ok])))
            det = (t * np.cross(bt, n)).sum(1)
            c = G.unit(np.stack([(nh * np.cross(bt, n)).sum(1), (nh * np.cross(n, t)).sum(1), (nh * np.cross(t, bt)).sum(1)], 1) / det[:, None])
            i = np.clip((uv[:, 1] * res).astype(int), 0, res - 1) * res + np.clip((uv[:, 0] * res).astype(int), 0, res - 1)
            for k in range(3):
                s[:, k] += np.bincount(i, c[:, k], res * res)
            w += np.bincount(i, minlength=res * res)
    m = w > 0
    a = base.reshape(-1, base.shape[2])[:, :3].copy()
    a[m] = G.unit(s[m] / w[m][:, None]) * 0.5 + 0.5
    return px.save(out_png, a.reshape(res, res, 3)[::-1], 16), float(m.mean())
