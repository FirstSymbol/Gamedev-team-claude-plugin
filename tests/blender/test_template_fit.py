"""Synthetic test of template_fit.py. Run: blender -b --factory-startup -P tests/blender/test_template_fit.py ; exit 0 = pass."""
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
sys.path.insert(0, SCRIPTS)
import template_fit as tf  # noqa: E402

FAILS = []


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name, info)
    if not ok:
        FAILS.append(name)


def loft(ts, centre, ra, rb, axis, nring=96, closed_ends=False):
    """tube along z (axis=2) or x (axis=0): elliptical sections (ra along the first free axis, rb along the second)."""
    th = np.linspace(0, 2 * np.pi, nring, endpoint=False)
    V = []
    for t, c, a, b in zip(ts, centre, ra, rb):
        for q in th:
            u, w = a * np.cos(q), -b * np.sin(q)  # w < 0 = front (-Y) at q = 90 deg
            if axis == 2:
                V.append((c[0] + u, c[1] + w, t))
            else:
                V.append((t, c[1] + w, c[2] + u))
    V = np.array(V)
    nz = len(ts)
    F = []
    for i in range(nz - 1):
        for j in range(nring):
            a0, a1 = i * nring + j, i * nring + (j + 1) % nring
            b0, b1 = (i + 1) * nring + j, (i + 1) * nring + (j + 1) % nring
            F += [(a0, a1, b1), (a0, b1, b0)]
    return V, np.array(F)


def join(parts):
    Vs, Fs, o = [], [], 0
    for V, F in parts:
        Vs.append(V)
        Fs.append(F + o)
        o += len(V)
    return np.vstack(Vs), np.vstack(Fs)


def body():
    """crude standing T-pose humanoid, H = 1.66 m, front -Y; windings made outward by orient_outward in the script."""
    z = np.arange(0.78, 1.445, 0.005)
    ztab = [0.78, 0.95, 1.15, 1.40, 1.445]
    a = np.interp(z, ztab, [0.17, 0.13, 0.16, 0.17, 0.12])
    b = np.interp(z, ztab, [0.10, 0.09, 0.11, 0.09, 0.07])
    parts = [loft(z, [(0, 0)] * len(z), a, b, 2)]
    zh = np.arange(1.445, 1.66, 0.005)
    rh = np.clip(0.095 * np.sqrt(np.clip(1 - ((zh - 1.56) / 0.1) ** 2, 0, 1)), 0.05, None)
    rh[-1] = 0.01
    parts.append(loft(zh, [(0, 0)] * len(zh), rh, rh, 2))
    zl = np.arange(0.0, 0.78, 0.005)
    rl = np.interp(zl, [0, 0.4, 0.78], [0.045, 0.06, 0.085])
    for sx in (-0.09, 0.09):
        parts.append(loft(zl, [(sx, 0)] * len(zl), rl, rl, 2))
    for sg in (-1, 1):
        xs = np.arange(0.17, 0.8, 0.005)
        ra = np.interp(xs, [0.17, 0.8], [0.05, 0.03])
        V, F = loft(xs, [(0, 0, 1.36)] * len(xs), ra, ra, 0)
        V = V.copy()
        V[:, 0] *= sg
        parts.append((V, F))
    return join(parts)


def normals_out(V, F):
    return tf.vnormals(V, F)


def bump(V, F, centre, h, sigma):
    V, F, _ = tf.orient_outward(V, F)
    N = tf.vnormals(V, F)
    g = np.exp(-((V - np.array(centre)) ** 2).sum(1) / (2 * sigma ** 2))
    return V + N * (h * g)[:, None], F


def row(res, name):
    return [r for r in res["rows"] if r["region"] == name]


t0 = time.time()
V, F = body()
H = V[:, 2].max() - V[:, 2].min()
print("synthetic body: %d verts, H %.3f" % (len(V), H))

# 1. identity ----------------------------------------------------------------
r = tf.run(template_arrays=(V, F), target_arrays=(V.copy(), F.copy()), n_points=15000, nonrigid=True)
g = r["global_"]
check("identity: p95 |d| < 0.5 mm", g["p95_mm"] is not None and g["p95_mm"] < 0.5, g)
check("identity: max |d| < 2 mm", g["max_abs_mm"] < 2.0, g["max_abs_mm"])
check("identity: coverage > 95 %", g["coverage_pct"] > 95, g["coverage_pct"])
hr = [p for p in r["proportions"] if p["name"] == "height_m"][0]
check("identity: height ratio 1", abs(hr["ratio"] - 1) < 1e-3, hr["ratio"])

# 2. uniform scale 1.1 -------------------------------------------------------
V2 = V * 1.1
r2 = tf.run(template_arrays=(V, F), target_arrays=(V2, F.copy()), n_points=15000, nonrigid=True)
hr2 = [p for p in r2["proportions"] if p["name"] == "height_m"][0]
check("scale 1.1: shows in proportions (height ratio 1.10)", abs(hr2["ratio"] - 1.1) < 0.005, hr2["ratio"])
rn = [p["ratio"] for p in r2["proportions"] if p["kind"] == "ratio_norm" and not np.isnan(p["ratio"])]
check("scale 1.1: normalised ratios stay ~1 (max dev < 3 %)", max(abs(np.array(rn) - 1)) < 0.03, max(abs(np.array(rn) - 1)))
g2 = r2["global_"]
check("scale 1.1: p95 |d| < 1 mm (not a shape defect)", g2["p95_mm"] < 1.0, g2)
check("scale 1.1: max |d| < 4 mm", g2["max_abs_mm"] < 4.0, g2["max_abs_mm"])

# 3. local bump 20 mm on the left chest --------------------------------------
q = np.array((0.07, -0.10, 1.22))
c = tuple(V[np.argmin(((V - q) ** 2).sum(1))])  # a surface point on the front of the left chest
Vb, Fb = bump(V, F, c, 0.02, 0.025)
r3 = tf.run(template_arrays=(V, F), target_arrays=(Vb, Fb), n_points=40000, nonrigid=True)
rows = r3["regions"]
top = rows[0]
print("top regions:", [(x["region"], x["mean_mm"], x["max_mm"]) for x in rows[:4]])
check("bump: largest deviation is in breast_L", top["region"] == "breast_L", top["region"])
check("bump: sign out (+) and height 20 mm +-3", top["max_mm"] is not None and 17.0 <= top["max_mm"] <= 23.0, top["max_mm"])
others = [x for x in rows if x["region"] != "breast_L" and x["max_mm"] is not None]
check("bump: other regions below 50 % of it (the tail spills over a label border)", all(abs(x["max_mm"]) < 10.0 for x in others), max(abs(x["max_mm"]) for x in others))
hs = r3["hotspots"][0]
check("bump: hotspot 1 = breast_L within 3 cm of the centre", hs["region"] == "breast_L" and np.linalg.norm(np.array(hs["xyz_m"]) - np.array(c)) < 0.03, hs)
# a bump leaks into the depth row of its own level and into the total depth (documented limit); every other row stays put
hr3 = [p for p in r3["proportions"] if p["kind"] == "ratio_norm" and not np.isnan(p["ratio"]) and p["name"] not in ("depth_0.74", "depth_total_H")]
check("bump: other proportion rows unchanged (max dev < 3 %)", max(abs(np.array([p["ratio"] for p in hr3]) - 1)) < 0.03,
      max(abs(np.array([p["ratio"] for p in hr3]) - 1)))

# 4. outputs -----------------------------------------------------------------
sys.path.insert(0, HERE)
import _testpaths as tp  # noqa: E402
out = os.path.join(tp.scratch("template_fit"), "test_out")
r4 = tf.run(template_arrays=(V, F), target_arrays=(Vb, Fb), n_points=20000, nonrigid=False, out=out)
check("outputs: png json md exist", all(os.path.getsize(r4["files"][k]) > 500 for k in ("png", "json", "md")), r4["files"])
print("total %.1f s" % (time.time() - t0))
print("RESULT: " + ("ALL PASS" if not FAILS else "FAILED %s" % FAILS))
sys.exit(0 if not FAILS else 1)
