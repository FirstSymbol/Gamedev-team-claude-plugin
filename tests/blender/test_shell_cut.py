"""Headless test for shell_cut.py (exact iso split + clean rim + cap on the cut surface).
Run: "<blender>" -b --factory-startup -P tests/blender/test_shell_cut.py   (or run_in_blender.py with BLENDER_EXE)
Env: SHELL_CUT_NPZ = a dense body skin .npz (keys v, f) for the real-thigh test (c); unset or absent -> skipped
     SHELL_CUT_OUT = scratch dir (default $STUDIO_SCRATCH/shell_cut, else the OS temp dir)
"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts"))
import shell_cut as sc  # noqa: E402
sys.path.insert(0, HERE)
import _testpaths as tp  # noqa: E402

OUT = os.environ.get("SHELL_CUT_OUT") or tp.scratch("shell_cut")
NPZ = os.environ.get("SHELL_CUT_NPZ", "")
os.makedirs(OUT, exist_ok=True)
FAILS = []
TURN_MAX, DEV_MAX_MM, CAP_ERR, QMIN = 25.0, 0.25, 1e-4, 0.0005  # QMIN: no zero-area triangle; p05 >= 0.1 guards the bulk (zipper slivers stay rare)


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def uv_sphere(r=0.1, nu=96, nv=48):
    V = [(0, 0, r)]
    for j in range(1, nv):
        th = math.pi * j / nv
        for i in range(nu):
            ph = 2 * math.pi * i / nu
            V.append((r * math.sin(th) * math.cos(ph), r * math.sin(th) * math.sin(ph), r * math.cos(th)))
    V.append((0, 0, -r))
    F = []
    for i in range(nu):
        F.append((0, 1 + i, 1 + (i + 1) % nu))
    for j in range(nv - 2):
        for i in range(nu):
            a, b = 1 + j * nu + i, 1 + j * nu + (i + 1) % nu
            c, d = a + nu, b + nu
            F += [(a, c, b), (b, c, d)]
    last = len(V) - 1
    for i in range(nu):
        F.append((last, 1 + (nv - 2) * nu + (i + 1) % nu, 1 + (nv - 2) * nu + i))
    return np.array(V), np.array(F)


def tube(R=0.05, L=0.3, nth=96, nz=60, noise=0.0, seed=1):
    """Closed tube along z (end fans). noise>0: jittered rings + random diagonals (body-like irregular triangles)."""
    rng = np.random.default_rng(seed)
    V = []
    for j in range(nz + 1):
        for i in range(nth):
            th = 2 * math.pi * (i + noise * 0.3 * rng.uniform(-1, 1)) / nth
            z = -L / 2 + L * (j + noise * 0.3 * rng.uniform(-1, 1) * (0 < j < nz)) / nz
            r = R * (1 + noise * 0.01 * rng.uniform(-1, 1))
            V.append((r * math.cos(th), r * math.sin(th), z))
    V += [(0, 0, -L / 2), (0, 0, L / 2)]
    F = []
    for j in range(nz):
        for i in range(nth):
            a, b = j * nth + i, j * nth + (i + 1) % nth
            c, d = a + nth, b + nth
            F += [(a, b, d), (a, d, c)] if (noise == 0 or rng.random() < 0.5) else [(a, b, c), (b, d, c)]
    for i in range(nth):
        F.append((nth * (nz + 1), (i + 1) % nth, i))
        F.append((nth * (nz + 1) + 1, nz * nth + i, nz * nth + (i + 1) % nth))
    return np.array(V), np.array(F)


def judge(tag, res, parts_expected, comps_expected=None):
    val = res["validation"]
    check(val["n_parts"] == parts_expected, "%s parts == %d" % (tag, parts_expected))
    if comps_expected:
        check(val["n_components"] == comps_expected, "%s components == %d (got %d)" % (tag, comps_expected, val["n_components"]))
    for v in val["parts"]:
        t = "%s/%s" % (tag, v["name"])
        check(v["boundary_edges"] == 0 and v["nonmanifold_edges"] == 0, t + " manifold (0 boundary, 0 non-manifold)")
        check(v["flipped_edges"] == 0 and v["volume"] > 0, t + " consistent outward normals")
        check(v["cap_err_max"] < CAP_ERR, t + " cap error %.1e < 1e-4" % v["cap_err_max"])
        check(not v["cap_fail"], t + " cap built")
        check(v["tri_quality_min"] > QMIN, t + " min tri quality %.3f" % v["tri_quality_min"])
        check(v["tri_quality_p05"] > 0.1, t + " p05 tri quality %.3f" % v["tri_quality_p05"])
        for r in v["rims"]:
            check(r["max_turn_deg"] < TURN_MAX and r["max_dev_mm"] < DEV_MAX_MM and r["surface_err_max"] < 1e-5,
                  t + " rim L=%+.4f turn %.1f dev %.3fmm err %.1e cv %.2f" % (r["level"], r["max_turn_deg"], r["max_dev_mm"],
                                                                           r["surface_err_max"], r["spacing_cv"]))


def main():
    V, F = uv_sphere()
    for nm, s, np_ in (("sph/plane", sc.Plane([0, 0, 0.02], [0, 0, 1]), 2),
                       ("sph/cyl", sc.Cylinder([0, 0.0, 0.08], [1, 0, 0], 0.05), 2),
                       ("sph/sphere", sc.Sphere([0.1, 0, 0], 0.08), 2)):
        try:
            judge(nm, sc.shell_cut(V, F, s, spacing=0.003, verbose=False), np_)
        except Exception as e:  # noqa: BLE001
            check(False, "%s raised %r" % (nm, e))
    V, F = tube()
    for nm, s, np_, nc in (("tube/plane", sc.Plane([0, 0, 0.03], [0, 0.0, 1]), 2, 2),
                           ("tube/plane-tilt", sc.Plane([0, 0, 0.0], [0.2, 0.0, 1]), 2, 2),
                           ("tube/sphere", sc.Sphere([0, 0, 0], 0.07), 2, 3),
                           ("tube/cyl", sc.Cylinder([0, 0, 0], [1, 0, 0], 0.08), 2, 3)):
        try:
            judge(nm, sc.shell_cut(V, F, s, spacing=0.003, verbose=False), np_)
        except Exception as e:  # noqa: BLE001
            check(False, "%s raised %r" % (nm, e))
    # band on the plain tube: 3 parts
    judge("tube/band", sc.shell_cut(V, F, sc.Plane([0, 0, 0], [0, 0, 1]), band=(-0.01, 0.01), spacing=0.003, verbose=False), 3, 3)
    # clearance: mating rims offset by the clearance
    r = sc.shell_cut(V, F, sc.Plane([0, 0, 0], [0, 0, 1]), clearance=0.001, spacing=0.003, verbose=False)
    zs = [p["V"][p["cap_idx"], 2] for p in r["parts"]]
    check(abs(zs[0].mean() + 0.0005) < 1e-6 and abs(zs[1].mean() - 0.0005) < 1e-6, "clearance +-0.5 mm on the caps")
    # (b) noisy irregular tube
    Vn, Fn = tube(noise=1.0, seed=3, nth=90, nz=70)
    for nm, s in (("noisy/plane", sc.Plane([0, 0, 0.011], [0.05, 0, 1])), ("noisy/cyl", sc.Cylinder([0, 0, 0], [1, 0, 0.1], 0.08)),
                  ("noisy/sphere", sc.Sphere([0, 0, 0.02], 0.065))):
        try:
            judge(nm, sc.shell_cut(Vn, Fn, s, spacing=0.003, verbose=False), 2)
        except Exception as e:  # noqa: BLE001
            check(False, "%s raised %r" % (nm, e))
    # (c) real nv6 body, A2 knee cylinder
    if os.path.exists(NPZ):
        d = np.load(NPZ)
        Vb, Fb = d["v"].astype(float), d["f"].astype(np.int64)
        cyl = sc.Cylinder([0.105, -0.0554, 0.475], [1, 0, 0], 0.05925)
        res = sc.shell_cut(Vb, Fb, cyl, spacing=0.002, verbose=True)
        judge("thigh", res, 2)
    else:
        print("SKIP (c): SHELL_CUT_NPZ unset or missing")
    # (d) run(out=...) writes ONLY the parts to a new .blend; the session path is never re-pointed
    import bpy
    np.savez(os.path.join(OUT, "tube.npz"), v=V, f=F)
    before = bpy.data.filepath
    part_blend = os.path.join(OUT, "parts_only.blend")
    if os.path.exists(part_blend):
        os.remove(part_blend)
    sc.run(npz=os.path.join(OUT, "tube.npz"), surface="plane:0,0,0,0,0,1", out=part_blend, spacing=0.003, verbose=False)
    check(os.path.exists(part_blend) and bpy.data.filepath == before, "run(out=): parts .blend written, session path unchanged")
    with bpy.data.libraries.load(part_blend) as (src, _dst):
        names = list(src.objects)
    check(sorted(names) == ["SC_neg", "SC_pos"] or (len(names) == 2 and all(n.startswith("SC_") for n in names)),
          "run(out=): file holds just the 2 SC_ parts (%s)" % names)
    print("FAILS: %d" % len(FAILS))
    for f in FAILS:
        print("  -", f)
    sys.stdout.flush()
    if FAILS:
        sys.exit(1)


main()
