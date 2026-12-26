"""_pix: PNG round trips, colour maths against published values, filters, dilation, drawing. Runs in Blender or host Python.

Run: python tests/blender/test_pix.py      or      blender -b --factory-startup --python-exit-code 1 -P tests/blender/test_pix.py
"""
import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
import _pix as px  # noqa: E402

rng = np.random.default_rng(1)
with tempfile.TemporaryDirectory(dir=os.environ.get("STUDIO_TEST_TMP")) as d:
    for bits, tol in ((8, 0.5 / 255), (16, 0.5 / 65535)):
        for c in (1, 3, 4):
            a = rng.random((37, 53, c))
            p = px.save(os.path.join(d, f"t{bits}{c}.png"), a, bits)
            b = px.load(p)
            assert abs(b[..., :c] - a).max() <= tol * 1.001, (bits, c, abs(b[..., :c] - a).max())
            f = px._foreign(p)  # a full decoder (Blender, cv2 or PIL) must agree with ours
            if bits == 8 or "bpy" in sys.modules:
                assert abs(f[..., :min(c, 3)] - b[..., :min(c, 3)]).max() < 1e-4, (bits, c, "foreign decoder")
    a = np.full((64, 64, 3), 0.3012)
    q = px.load(px.save(os.path.join(d, "dith.png"), a, 8, dither=True))
    assert abs(q.mean() - 0.3012) < 2e-4 and len(np.unique(q)) >= 3, "dither keeps the mean"
x = rng.random(1000)
assert abs(px.srgb(px.lin(x)) - x).max() < 1e-6
assert abs(px.lin(0.5) - 0.21404) < 1e-5
# Sharma, Wu, Dalal 2005 test pairs for CIEDE2000
T = [((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425), ((50, 0, 0), (50, -1, 2), 2.3669), ((50, 2.49, -0.001), (50, -2.49, 0.0009), 7.1792),
     ((50, 2.5, 0), (73, 25, -18), 27.1492), ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
     ((22.7233, 20.0904, -46.6940), (23.0331, 14.9730, -42.5619), 2.0373), ((2.0776, 0.0795, -1.1350), (0.9033, -0.0636, -0.5514), 0.9082)]
for p, q, e in T:
    v = float(px.de2000(np.array(p, float), np.array(q, float)))
    assert abs(v - e) < 1e-4, (p, q, v, e)
w = px.lab(np.ones(3))
assert abs(w - [100, 0, 0]).max() < 0.02, w
i = np.zeros((65, 65)); i[32, 32] = 1
g = px.gauss(i, 3)
assert abs(g.sum() - 1) < 1e-3 and abs(g[32, 32] - 1 / (2 * np.pi * 9)) < 3e-4
t = np.sin(np.arange(128) / 128 * 2 * np.pi)[None].repeat(128, 0)
assert abs(px.gauss(t, 20, wrap=True)[0] - t[0] * np.exp(-0.5 * (20 * 2 * np.pi / 128) ** 2)).max() < 0.02, "wrapped blur of a sine"
r = rng.random((60, 90, 3))
assert abs(px.resize(r, 20, 30).mean() - r.mean()) < 1e-9 and px.resize(r, 120, 45).shape == (120, 45, 3)
m = np.zeros((40, 40), bool); m[10:20, 10:20] = True
v = np.where(m, 0.7, 0.0)
o, m2 = px.dilate(v, m, 4)
assert m2.sum() == 18 * 18 and abs(o[m2] - 0.7).max() < 1e-12
c = np.zeros((40, 200, 3))
n = px.text(c, 2, 2, "Bake 12.5 deg", scale=2)
assert n == 13 * 12 and 300 < c[..., 0].sum() < 900
s = px.sheet([r, r[:30]], 2, ["a", "b"])
assert s.shape == (20 + 60 + 12, 90 * 2 + 18, 3)
assert px.plot(300, 160, [("a", [0, 1, 2], [0, 1, 0], (1, 0, 0))], "t").shape == (160, 300, 3)
print("PASS test_pix")
