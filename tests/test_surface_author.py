"""surface_author, pbr_check, _surf on a baked cylinder made here: true-scale noise, no seams, right channels, layers with a cause,
and the gate names what is broken. Host Python, numpy only.

Run: python tests/test_surface_author.py
"""
import json
import os
import shutil
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
import _pix as px  # noqa: E402
import pbr_check as C  # noqa: E402
import surface_author as A  # noqa: E402
from _surf import Surf  # noqa: E402

RES, R, H = 256, 40.0, 180.0                                             # px, mm, mm


def cylinder(d):
    """Cache of a cylinder: two islands, so one UV seam runs down the front and one down the back; a groove as the only cavity."""
    y, x = np.mgrid[0:RES, 0:RES]
    left = x < RES // 2
    m = 4
    ok = ((x % (RES // 2)) >= m) & ((x % (RES // 2)) < RES // 2 - m) & (y >= m) & (y < RES - m)
    u = ((x % (RES // 2)) - m) / (RES // 2 - 2 * m - 1)
    a = np.pi * u + np.where(left, 0, np.pi)
    z = (0.5 - (y - m) / (RES - 2 * m - 1)) * H
    i = np.where(ok.ravel())[0]
    a, z, left = a.ravel()[i], z.ravel()[i], left.ravel()[i]
    n = np.stack([np.cos(a), np.sin(a), 0 * a], 1)
    t = np.stack([-np.sin(a), np.cos(a), 0 * a], 1)
    groove = np.exp(-(z / 5) ** 2)
    rim = np.clip((abs(z) - H / 2 + 6) / 6, 0, 1)
    f = np.float32
    np.savez(os.path.join(d, "c.npz"), texel=i.astype(np.int32), pos=(n * R + np.stack([0 * z, 0 * z, z], 1)).astype(f), nor=n.astype(np.float16), n0=n.astype(np.float16),
             t0=t.astype(np.float16), sg=np.ones(len(i), np.int8), ao=(1 - 0.7 * groove).astype(np.float16), cav=(1 - 0.8 * groove).astype(np.float16),
             sky=np.full(len(i), 0.5, np.float16), cur=(0.6 * rim - 0.5 * groove).astype(f), hgt=(-1.5 * groove).astype(f),
             part=(z > 0).astype(np.int16), mat=(z > 0).astype(np.int16), isl=np.where(left, 0, 1).astype(np.int32))
    json.dump({"cache": "c.npz", "name": "Cyl", "centre_m": [0, 0, 0], "parts": ["Lower", "Upper"], "materials": ["Lower_high|Paint", "Upper_high|Metal"], "res": RES,
               "texel_mm": float(np.pi * R / (RES // 2 - 2 * m - 1)), "margin_px": 4}, open(os.path.join(d, "c.json"), "w"))
    return os.path.join(d, "c.json")


d = tempfile.mkdtemp(dir=os.environ.get("STUDIO_TEST_TMP"))
try:
    S = Surf(cylinder(d))
    # noise: unit strength, and the step across the UV seam is no larger than between neighbours inside an island
    v = S.noise(60, 15, seed=2)
    assert abs(v.std() - 1) < 1e-3
    ang = np.arctan2(S.P[:, 1], S.P[:, 0]) % (2 * np.pi)
    row = lambda k: v[np.argsort(abs((ang - k + np.pi) % (2 * np.pi) - np.pi) * 1e4 + abs(S.P[:, 2]) * 0)[:200]]
    a0 = np.where(abs(ang - np.pi) < 0.03)[0]
    p, q = a0[S.isl[a0] == 0], a0[S.isl[a0] == 1]
    pair = [q[np.argmin(abs(S.P[q, 2] - S.P[k, 2]))] for k in p[::7]]
    inside = np.abs(v - v[S.near(0, 2)]).mean()
    assert np.abs(v[p[::7]] - v[pair]).mean() < 3 * inside, "noise breaks at the UV seam"
    # gradient of a known height field: h = 0.1 z -> 0.1 along z
    g = S.grad(0.1 * S.P[:, 2])
    k = abs(S.P[:, 2]) < 70
    assert abs(np.median(g[k, 2]) - 0.1) < 2e-3 and abs(np.median(g[k, 0])) < 2e-3
    nm = S.tangent_normal(np.zeros_like(S.P))
    assert abs(nm - [0, 0, 1]).max() < 2e-3, "a flat relief must give a flat map"
    # a label, a scan and rust relief: made here, so the answer is known
    lab = np.zeros((40, 80, 4))
    lab[..., 0], lab[..., 3] = 1, 1
    px.save(os.path.join(d, "label.png"), lab, 8)
    rng = np.random.default_rng(3)
    t = px.gauss(rng.normal(0, 1, (128, 128)), 3, wrap=True)
    t = np.clip(0.4 + 0.12 * t / t.std(), 0.02, 0.98)
    px.save(os.path.join(d, "scan_c.png"), np.repeat(t[..., None], 3, 2), 8)
    px.save(os.path.join(d, "scan_r.png"), np.repeat(t[..., None], 3, 2), 8)
    spec = {"bake": "c.json", "state": "worn", "seed": 4, "parts": {"Lower*": {"material": "painted_steel", "color": "#884422", "sheen": "satin",
            "scan": {"color": "scan_c.png", "rough": "scan_r.png", "size_mm": 120, "amount": 0.5}}, "*": {"material": "steel", "emissive": "#ff8800"}},
            "decals": [{"png": "label.png", "at": [0, -R / 1000, -0.045], "normal": [0, -1, 0], "width_mm": 40}], "touch": [{"at": [R / 1000, 0, 0.05], "radius_mm": 30}]}
    f = os.path.join(d, "spec.json")
    json.dump(spec, open(f, "w"))
    r = A.author(f, os.path.join(d, "out"), height=True)
    assert r["ok"] and set(r["files"]) == {"BaseColor", "Normal", "MaskMap", "Height", "Emissive"}, r
    assert not [w for w in r["warnings"] if "decal" in w or "nothing" in w], r["warnings"]
    low, up = r["parts"][0], r["parts"][1]
    assert 0.8 < low["chips_pct"] < 2.6, low                             # state worn asks for 1.6 %
    assert low["metal_pct"] < 6 and up["metal_pct"] > 55, (low, up)
    c, mk = px.load(r["files"]["BaseColor"]), px.load(r["files"]["MaskMap"])
    assert c.shape == (RES, RES, 3) and mk.shape == (RES, RES, 4)
    q = c.reshape(-1, 3)[S.i]
    lbl = (abs(S.P[:, 0]) < 15) & (S.P[:, 1] < 0) & (abs(S.P[:, 2] + 45) < 7)
    assert np.median(q[lbl, 0]) > 0.75 and np.median(q[lbl, 1]) < 0.35, "the label is not where it was put"
    metal = mk.reshape(-1, 4)[S.i, 0]
    assert np.mean((metal > 0.1) & (metal < 0.9)) < 0.01, "metal must be yes or no"
    r2 = A.author(f, os.path.join(d, "out2"))
    assert open(r["files"]["BaseColor"], "rb").read() == open(r2["files"]["BaseColor"], "rb").read(), "same spec, same pixels"
    new = A.author({**json.load(open(f)), "bake": os.path.join(d, "c.json"), "state": "new", "decals": [], "parts": {"*": {"material": "painted_steel"}}}, os.path.join(d, "new"))
    assert new["parts"][0]["chips_pct"] < 0.2 and new["parts"][0]["rust_pct"] == 0
    # the gate: the authored set passes, spoiled copies are named
    ok = C.run(C.find_set(os.path.join(d, "out", "T_Cyl")), bake=os.path.join(d, "c.json"))
    assert ok["ok"], ok["faults"]
    fs = {k: px.load(v_) for k, v_ in C.find_set(os.path.join(d, "out", "T_Cyl")).items()}
    bad = lambda **k: {x["fault"] for x in C.run({**fs, **k}, bake=os.path.join(d, "c.json"))["faults"] if x["level"] == "FAIL"}
    orm = np.stack([mk[..., 1], 1 - mk[..., 3], mk[..., 0], np.ones((RES, RES))], 2)
    flip = fs["normal"].copy()
    flip[..., 1] = 1 - flip[..., 1]
    assert {"orm_in_maskmap", "no_smoothness"} & bad(maskmap=orm)
    assert "too_dark" in bad(basecolor=px.srgb(px.lin(c) * 0.02))
    assert "half_metal" in bad(maskmap=np.concatenate([np.full((RES, RES, 1), 0.5), mk[..., 1:]], 2))
    assert "srgb_normal" in bad(normal=px.srgb(fs["normal"]))
    assert "green_flipped" in bad(normal=flip) or abs(px.load(r["files"]["Normal"])[..., 1] - 0.5).max() < 0.1
    for wrong in ({"parts": {"Lower*": {"material": "steel"}}}, {"parts": {"*": {"material": "adamantium"}}}, {"parts": {"*": {"material": "steel", "rouhgness": 1}}}, {"parts": {"*": {"material": "steel"}}, "stat": "new"}):
        try:
            A.author({"bake": os.path.join(d, "c.json"), **wrong}, os.path.join(d, "x"))
        except ValueError:
            continue
        raise AssertionError(f"accepted a wrong spec: {wrong}")
finally:
    shutil.rmtree(d, ignore_errors=True)
print("PASS test_surface_author")
