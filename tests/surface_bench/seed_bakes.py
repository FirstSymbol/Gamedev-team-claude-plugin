"""Exam for bake_check.py: one good bake, then the same bake spoiled in ways that happen in real projects.

Every case says which fault names must appear (any of a set) and the good bake must stay clean. A naive baker (one reach for the
whole asset, first hit counts, hard normals as ray directions) stands in for a careless Selected to Active bake.
Usage: blender -b --factory-startup -P seed_bakes.py -- --prop trap|organic|crate|scan --out DIR [--res 1024] [--cases a b c]
"""
import json
import os
import sys
import time

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts")]
import _pix as px  # noqa: E402
import bake_check as C  # noqa: E402
import bake_set as B  # noqa: E402
import holdout_props as Q  # noqa: E402
import prop_lib as P  # noqa: E402
from _rays import Caster  # noqa: E402

FLAT = np.array([0.5, 0.5, 1.0])


def naive(lows, highs, res, ext, path, cage=False, first_hit=True):
    """Selected to Active with one extrusion and no cage: ray from P + N*ext along -N, whatever it meets first."""
    L = B.merge([B.read(o, uvs=True) for o in lows], ("nor", "tan", "sgn", "uv"))
    H = B.merge([B.read(o) for o in highs])
    q = L["co"][L["tv"]]
    L["fn"] = B.unit(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]))
    L["vid"], L["part"] = B.weld(L["co"], 1e-6), L["obj"]
    N3, T3, S3 = L["nor"][L["tl"]], L["tan"][L["tl"]], L["sgn"][L["tl"][:, 0]]
    G = B.low_topology(L, 40.0)[0] if cage else N3
    i, t, b, _o = B.raster(L["uv"][L["tl"]], res)
    pos, D = B.mix(q, t, b), B.unit(B.mix(G, t, b))
    with Caster(H["co"], H["tv"]) as hc:
        o = pos + D * ext
        d, f = hc.cast(o, -D, 2 * ext) if first_hit else hc.front(o, -D, 2 * ext, facing=-1)
    hit = f >= 0
    nl, tn = B.mix(N3, t, b), B.mix(T3, t, b)
    wn = B.unit(nl)
    x = o[hit] - D[hit] * d[hit][:, None]
    wn[hit] = B.unit(B.mix(H["nor"][H["tl"]], f[hit], B.flat_bary(x, H["co"][H["tv"][f[hit]]])))
    bt = S3[t][:, None] * B.cross(nl, tn)
    c0 = B.cross(bt, nl)
    m = B.unit(np.stack([B.dot(wn, c0), B.dot(wn, B.cross(nl, tn)), B.dot(wn, B.cross(tn, bt))], 1) / B.dot(tn, c0)[:, None])
    a, V = np.tile(FLAT, (res * res, 1)), np.zeros(res * res, bool)
    a[i], V[i] = m * 0.5 + 0.5, True
    tg, sr = B.grow(V.reshape(res, res), max(res // 128, 2))
    a[tg] = a[sr]
    return px.save(path, a.reshape(res, res, 3), 8, True)


def spoil(good, V, how, path):
    a = px.load(good)[..., :3].astype(float)
    if how == "green":
        a[..., 1] = 1 - a[..., 1]
    elif how == "srgb":
        a = px.srgb(a)
    elif how == "padding":
        tg, _ = B.grow(V, 1)
        k = V.ravel().copy()
        k[tg] = True
        a.reshape(-1, 3)[~k] = FLAT
    elif how == "uv_shift":
        a = np.roll(a, a.shape[0] // 40, 1)
    return px.save(path, a, 8)


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--prop", default="trap")
    p.add_argument("--out", required=True)
    p.add_argument("--res", type=int, default=1024)
    p.add_argument("--cases", nargs="*", default=None)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
    P.clear()
    if a.prop == "trap":
        lows = [P.join_low(P.build(high=False))]
        highs = P.build(high=True)
    else:
        lows, highs = Q.PROPS[a.prop]()
    bpy.context.view_layer.update()
    out, res, ln, hn = os.path.join(a.out, a.prop), a.res, [o.name for o in lows], [o.name for o in highs]
    diag = max(max(o.dimensions) for o in lows)
    good = B.run(low=ln, high=hn, res=res, out=out, name="good", maps=("normal",))
    L = B.merge([B.read(o, uvs=True) for o in lows], ("nor", "tan", "sgn", "uv"))
    V = np.zeros(res * res, bool)
    V[B.raster(L["uv"][L["tl"]], res)[0]] = True
    V = V.reshape(res, res)
    f = lambda n: os.path.join(out, f"T_{n}.png")
    detail = [h for h in hn if "detail" in h.lower() or "bolts" in h.lower()] or hn[-1:]
    cases = {"good": (lambda: good["files"]["normal"], None),
             "green_flipped": (lambda: spoil(good["files"]["normal"], V, "green", f("green")), {"green_flipped"}),
             "srgb_saved": (lambda: spoil(good["files"]["normal"], V, "srgb", f("srgb")), {"srgb_saved"}),
             "padding_1px": (lambda: spoil(good["files"]["normal"], V, "padding", f("pad")), {"padding"}),
             "uv_shift": (lambda: spoil(good["files"]["normal"], V, "uv_shift", f("shift")), {"wrong_mesh", "shifted", "seam_step"}),
             "long_reach": (lambda: naive(lows, highs, res, 0.10 * diag, f("long")), {"ghost", "inverted", "inverted_texels"}),
             "short_reach": (lambda: naive(lows, highs, res, 0.0005 * diag, f("short")), {"missing", "seam_step", "shifted"}),
             "no_cage": (lambda: naive(lows, highs, res, 0.02 * diag, f("nocage")), {"seam_step", "missing", "inverted_texels", "shifted", "ghost"})}
    if len(hn) > 1:
        cases["part_forgotten"] = (lambda: B.run(low=ln, high=[h for h in hn if h not in detail], res=res, out=out, name="forgot", maps=("normal",))["files"]["normal"],
                                   {"missing", "wrong_mesh", "forgotten_detail"})
    cases["normals_changed"] = (lambda: good["files"]["normal"], {"wrong_mesh", "shifted", "hard_edge_without_uv_seam"})
    rows = []
    for k, (make, want) in cases.items():
        if a.cases and k not in a.cases:
            continue
        t = time.time()
        png = make()
        if k == "normals_changed":                                       # the engine recalculated the normals of the shipped mesh
            for o in lows:
                for poly in o.data.polygons:
                    poly.use_smooth = False
                o.data.update()
            if lows[0].data.polygons[0].use_smooth:
                raise RuntimeError("could not change the shading")
        r = C.run(low=ln, high=hn, normal=png, out=out if k in ("good", "long_reach", "no_cage") else None, name=k)
        got = {q["fault"] for q in r["faults"] if q["share_of_part_pct"] > 0.5} | {q["fault"] for q in r["texel_faults"]}
        passed = r["ok"] if want is None else (not r["ok"] and bool(got & want))
        rows.append({"case": k, "pass": bool(passed), "ok": r["ok"], "expected": sorted(want or []), "found": sorted(got), "mean": r["part_balanced_deg"],
                     "fault_pct": r["fault_pct"], "parallax": r["parallax_pct"], "blur": r["blur_pct"], "seam": r["seam_step_p95_deg"], "pad": r["padding_px"], "s": round(time.time() - t, 1)})
        print("CASE", json.dumps(rows[-1]), flush=True)
    print("SEEDS", a.prop, f"{sum(q['pass'] for q in rows)}/{len(rows)}", "missed:", [q["case"] for q in rows if not q["pass"]])
    json.dump(rows, open(os.path.join(out, "seeds.json"), "w"), indent=1)
    if not all(q["pass"] for q in rows):
        sys.exit(3)


main()
