"""Tests for cam_match.py: synthetic perspective renders with a KNOWN camera (box + cylinder), recover it, reprojection < 1.5 px.

Run: python tests/blender/test_cam_match.py   (pure numpy; the Blender-camera round trip runs headless Blender when found, else skips)
"""
import math
import os
import re
import shutil
import subprocess
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts"))
import cam_match as cm  # noqa: E402

BLENDER = os.environ.get("BLENDER_EXE", "D:/General/Launchers/steamapps/common/Blender/blender.exe")
WORK = os.environ.get("REF_TRUTH_DIR", "D:/claude-temp/tools2/ref")
FAILS = []
W, H, F = 1600, 1200, 1800.0
PP = (W / 2, H / 2)
rng = np.random.default_rng(7)


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{info}]" if info else ""))
    if not ok:
        FAILS.append(name)


def cam():
    return cm.look_at((3.0, -4.0, 2.5), (0, 0, 0.5))


def box_corners():
    return np.array([[x, y, z] for x in (-1, 1) for y in (-0.5, 0.5) for z in (0, 1)], float)


def cyl_points(n=12):
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return np.array([[0.4 * math.cos(t), 0.4 * math.sin(t), z] for z in (0, 1.2) for t in a])


def test_pnp_box_cylinder():
    R, t = cam()
    C_true = -R.T @ t
    for name, X in (("box 8 corners", box_corners()), ("cylinder 24 pts", cyl_points())):
        uv = cm.project(X, R, t, F, PP) + rng.normal(0, 0.3, (len(X), 2))
        r = cm.solve_pnp(X, uv, (W, H))
        C = np.array(r["camera_position"])
        check(f"pnp {name}: reproj rms < 1.5 px", r["reproj"]["rms_px"] < 1.5, f"rms {r['reproj']['rms_px']} max {r['reproj']['max_px']}")
        check(f"pnp {name}: f within 3 %", abs(r["f_px"] - F) / F < 0.03, f"f {r['f_px']} vs {F}")
        check(f"pnp {name}: camera position within 3 % of distance", np.linalg.norm(C - C_true) / np.linalg.norm(C_true) < 0.03, f"{np.linalg.norm(C - C_true):.3f} m, {r['time_s']} s")
    # noise-free: exact
    X = box_corners()
    r = cm.solve_pnp(X, cm.project(X, R, t, F, PP), (W, H))
    check("pnp noise-free: reproj < 0.01 px", r["reproj"]["max_px"] < 0.01, r["reproj"]["max_px"])


def test_pnp_planar_known_f():
    R, t = cam()
    X = np.array([[-1, -0.5, 0], [1, -0.5, 0], [1, 0.5, 0], [-1, 0.5, 0]], float)
    uv = cm.project(X, R, t, F, PP) + rng.normal(0, 0.3, (4, 2))
    r = cm.solve_pnp(X, uv, (W, H), f=F)
    C = np.array(r["camera_position"])
    check("pnp 4 coplanar pts + f: reproj < 1.5 px", r["reproj"]["rms_px"] < 1.5, r["reproj"]["rms_px"])
    check("pnp 4 coplanar pts + f: position within 3 %", np.linalg.norm(C - (-R.T @ t)) / np.linalg.norm(C) < 0.03, np.linalg.norm(C - (-R.T @ t)))
    try:
        cm.solve_pnp(X, uv, (W, H))
        check("pnp 4 coplanar without f is refused", False)
    except ValueError:
        check("pnp 4 coplanar without f is refused", True)


def test_vp_box():
    R, t = cam()
    X = box_corners()
    P = cm.project(X, R, t, F, PP)
    idx = {tuple(x): i for i, x in enumerate(X.tolist())}
    segs = {"x": [], "y": [], "z": []}
    for a in X.tolist():
        for ax, k in (("x", 0), ("y", 1), ("z", 2)):
            b = list(a)
            if a[k] < 0 or (k == 2 and a[k] < 0.5):
                b[k] = -a[k] if k < 2 else 1.0
                if b[k] != a[k]:
                    ia, ib = idx[tuple(a)], idx[tuple(b)]
                    s = np.r_[P[ia], P[ib]] + rng.normal(0, 0.3, 4)
                    segs[ax].append(s.tolist())
    r = cm.solve_vp(segs, (W, H), points=[{"xyz": X[i].tolist(), "uv": (P[i] + rng.normal(0, 0.3, 2)).tolist()} for i in (0, 7)])
    check("vp box: 3 axes found", all(len(v) >= 2 for v in segs.values()), {k: len(v) for k, v in segs.items()})
    check("vp box: f within 6 %", abs(r["f_px"] - F) / F < 0.06, f"f {r['f_px']} vs {F}, pp {r['principal_point']}")
    Rr = np.array(r["R_w2c"])
    ang = math.degrees(math.acos(max(-1, min(1, (np.trace(Rr @ R.T) - 1) / 2))))
    check("vp box: rotation within 1.5 deg", ang < 1.5, f"{ang:.2f} deg")
    check("vp box: placed by 2 points, reproj < 3 px", r["reproj"]["rms_px"] < 3.0, r["reproj"])
    # two axes only, principal point fixed to centre
    r2 = cm.solve_vp({"x": segs["x"], "z": segs["z"]}, (W, H), pp=PP)
    check("vp 2 axes: f within 8 %", abs(r2["f_px"] - F) / F < 0.08, f"f {r2['f_px']}")


def test_blender_roundtrip():
    exe = BLENDER if os.path.exists(BLENDER) else shutil.which("blender")
    if not exe:
        print("SKIP blender round trip (no Blender)")
        return
    os.makedirs(WORK, exist_ok=True)
    for tag in ("", "shifted"):
        args = [exe, "-b", "--factory-startup", "-P", os.path.join(ROOT, "tests", "blender", "cam_match_bpy_check.py"), "--", os.path.join(WORK, "cam_check.blend")]
        if tag:
            args.append(tag)
        p = subprocess.run(args, capture_output=True, text=True)
        m = re.search(r"CAMCHECK max_px=([\d.]+) rms_px=([\d.]+)", p.stdout)
        check(f"blender camera {tag or 'centred'}: Blender projection matches pixels < 1.5 px", bool(m) and float(m.group(1)) < 1.5, m.group(0) if m else p.stdout[-300:] + p.stderr[-300:])


if __name__ == "__main__":
    test_pnp_box_cylinder()
    test_pnp_planar_known_f()
    test_vp_box()
    test_blender_roundtrip()
    print("FAILS:", FAILS if FAILS else "none")
    sys.exit(1 if FAILS else 0)
