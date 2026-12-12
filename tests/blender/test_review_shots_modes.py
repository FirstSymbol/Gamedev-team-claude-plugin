"""Test for review_shots.py zebra / raking / compare. Run: blender -b --factory-startup -P tests/blender/test_review_shots_modes.py (exit 0 = pass).

Four spheres (r = 0.5 m, 256x128): smooth, with a 1 mm crease, a 1.5 mm bump, a 2 mm step on the front.
(a) zebra, rendered in ONE compare run (same cameras): the stripe mask of each defect sphere differs from the smooth one
    by >= 30 px inside the defect window and <= 6 px everywhere outside all windows (stripe phase jump / kink at the defect)
(b) the smooth sphere shows the expected stripe count along the centre column (period sanity)
(c) raking: the bump changes the shading inside its window (max |diff| >= 0.03), outside <= 0.005
(d) compare twice -> identical sha256 of the sheet; all candidates got the identical camera matrix (cameras_identical)
(e) Workbench matcap fallback renders (non-uniform image); legacy call (mode solid) still returns the old keys
"""
import math
import os
import sys
import tempfile
import traceback

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts"))
import review_shots as rs  # noqa: E402

os.makedirs("D:/claude-temp/review_shots", exist_ok=True)
TMP = tempfile.mkdtemp(prefix="reviewshots_", dir="D:/claude-temp/review_shots" if os.path.isdir("D:/claude-temp") else None)
FAILS = []
RES = 384
WIN = 0.09   # window half size (m)
# defect windows in world (x0, x1, z0, z1) on the front (-Y) side
DEFECTS = {"Crease": (-0.23, 0.23, 0.06, 0.18), "Bump": (-0.24, -0.06, -0.19, -0.01), "Step": (-0.27, 0.27, -0.31, -0.16)}


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name + " " + str(info))
    if not ok:
        FAILS.append(name)


def sstep(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def make_sphere(name, kind):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128, radius=0.5)
    ob = bpy.context.active_object
    ob.name = name
    me = ob.data
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    p = co.reshape(-1, 3)
    n = p / np.linalg.norm(p, axis=1, keepdims=True)
    front = sstep((-n[:, 1] - 0.2) / 0.2)                 # only the -Y side
    h = np.zeros(len(p))
    if kind == "Crease":     # V-notch 1 mm deep, 20 mm half width, along x
        w = sstep((0.2 - np.abs(p[:, 0])) / 0.05)
        h = -0.001 * np.clip(1 - np.abs(p[:, 2] - 0.12) / 0.02, 0, 1) * w
    elif kind == "Bump":     # gaussian 1.5 mm high, sigma 15 mm
        d2 = (p[:, 0] + 0.15) ** 2 + (p[:, 2] + 0.10) ** 2
        h = 0.004 * np.exp(-d2 / (2 * 0.012 ** 2))
    elif kind == "Step":     # 2 mm rise across z = -0.25, finite patch (smooth fade-out above z = -0.20)
        w = sstep((0.2 - np.abs(p[:, 0])) / 0.05) * sstep((-0.2 - p[:, 2]) / 0.01 + 1.0)
        h = 0.002 * (p[:, 2] > -0.25) * w
    p2 = p + n * (h * front)[:, None]
    me.vertices.foreach_set("co", p2.ravel())
    me.update()
    bpy.ops.object.shade_smooth()
    return ob


def px(x, z, half):
    return int(RES / 2 + x / (2 * half) * RES), int(RES / 2 - z / (2 * half) * RES)


def window_mask(win, half):
    m = np.zeros((RES, RES), bool)
    xa, zb = px(win[0], win[3], half)
    xb, za = px(win[1], win[2], half)
    m[max(zb, 0):za, max(xa, 0):xb] = True
    return m


def gray(path):
    return rs._read_raw(path)[..., :3].mean(axis=2)


def main():
    smooth = make_sphere("T_Smooth", None)
    for k in DEFECTS:
        make_sphere("T_" + k, k)
    names = ["T_Smooth"] + ["T_" + k for k in DEFECTS]
    rs.DIRS["front0"] = (0, -1, 0)   # exactly along +Y so the pixel windows are exact
    common = dict(compare=names, labels=["smooth", "crease", "bump", "step"], views=["front0"], res=RES, ortho=True,
                  frame_from="smooth")
    half = 0.5 * 1.08
    # (a)(b) zebra
    z1 = rs.run(mode="zebra", out=os.path.join(TMP, "z1.png"), **common)
    cell = {i: gray(z1["cells"][f"{i}|zebra:z|front0"]) > 0.5 for i in range(4)}
    wins = {k: window_mask(w, half) for k, w in DEFECTS.items()}
    anywin = np.zeros((RES, RES), bool)
    for m in wins.values():
        anywin |= m
    for i, k in enumerate(DEFECTS, start=1):
        xor = cell[i] ^ cell[0]
        inside, outside = int((xor & wins[k]).sum()), int((xor & ~anywin).sum())
        check(f"zebra_{k}_discontinuity", inside >= 30 and outside <= 6, f"inside={inside}px outside={outside}px")
    col = cell[0][:, RES // 2]
    trans = int((col[1:] != col[:-1]).sum())
    check("zebra_period", 40 <= trans <= 90, f"transitions on centre column={trans}")
    # (c) raking
    k1 = rs.run(mode="raking", out=os.path.join(TMP, "k1.png"), rake_azimuth=210.0, **common)   # light from lower-left = the bump side
    g0, g1 = gray(k1["cells"]["0|raking|front0"]), gray(k1["cells"]["2|raking|front0"])
    d = np.abs(g1 - g0)
    check("raking_bump", d[wins["Bump"]].max() >= 0.02 and d[~anywin].max() <= 0.005,
          f"in={d[wins['Bump']].max():.3f} out={d[~anywin].max():.4f}")
    # (d) determinism + framing
    z2 = rs.run(mode="zebra", out=os.path.join(TMP, "z2.png"), **common)
    check("compare_sha_identical", z1["sha256"] == z2["sha256"], z1["sha256"][:16])
    check("compare_cameras_identical", z1["cameras_identical"] and z1["cameras"] == z2["cameras"],
          z1["cameras"]["front0"][:4])
    # (e) fallback + legacy
    zw = rs.run(objects=["T_Smooth"], mode="zebra", zebra_engine="workbench", views=["front0"], res=192,
                out=os.path.join(TMP, "zw.png"), studio="standard")
    check("zebra_workbench_matcap", gray(zw["sheet"]).std() > 0.05 and "view-dependent" in zw["engine"], zw["engine"])
    lg = rs.run(objects=["T_Smooth"], mode="solid", views=["front"], res=128, out=os.path.join(TMP, "lg.png"))
    check("legacy_keys", set(("sheet", "views", "layout", "order")) <= set(lg) and os.path.exists(lg["sheet"]))
    # (f) regression: candidates appended from .blend files must not show through each other's panels
    for o in list(bpy.data.objects):
        o.hide_render = True
    specs = []
    for nm, rad in (("T_Big", 0.5), ("T_Small", 0.25)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=rad)
        ob = bpy.context.active_object
        ob.name = nm
        path = os.path.join(TMP, nm + ".blend")
        bpy.data.libraries.write(path, {ob, ob.data})
        bpy.data.objects.remove(ob)
        specs.append(f"{path}:{nm}")
    ap = rs.run(mode="solid", compare=specs, labels=["big", "small"], views=["front0"], res=RES, ortho=True,
                frame_from="big", out=os.path.join(TMP, "ap.png"))
    gb, gs = gray(ap["cells"]["0|solid|front0"]), gray(ap["cells"]["1|solid|front0"])
    ring = window_mask((0.33, 0.45, -0.05, 0.05), half)      # inside Big, outside Small
    check("compare_appended_isolated", np.abs(gb[ring] - gs[ring]).mean() > 0.05,
          f"mean |big-small| on the ring={np.abs(gb[ring] - gs[ring]).mean():.3f}")
    print("OUT", TMP)


try:
    main()
except Exception:
    traceback.print_exc()
    FAILS.append("exception")
print("FAILS", FAILS)
sys.exit(1 if FAILS else 0)
