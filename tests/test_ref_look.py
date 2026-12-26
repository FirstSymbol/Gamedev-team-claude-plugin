"""Tests of ref_look.py on pictures whose answers are known, drawn here with numpy. Host Python (numpy, and cv2 or Pillow for JPEG).

  python tests/test_ref_look.py        exits non-zero when a check fails; scratch files go to STUDIO_TEST_TMP or the OS temp folder
"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "plugins", "studio", "skills", "blender-mcp", "scripts")
sys.path.insert(0, SCRIPTS)
import _pix as px  # noqa: E402
import ref_look as rl  # noqa: E402

TMP = tempfile.mkdtemp(prefix="ref_look_", dir=os.environ.get("STUDIO_TEST_TMP") or None)
FAILED = []


def check(name, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + name + (f"   {got}" if got != "" else ""), flush=True)
    if not ok:
        FAILED.append(name)


def refuses(name, word, **kw):
    try:
        rl.run(**kw)
        check(name, False, "no error")
    except ValueError as e:
        check(name, word in str(e), str(e)[:90])


def save(name, linear, noise=.004, seed=1):
    code = np.clip(px.srgb(linear), 0, 1) + np.random.default_rng(seed).normal(0, noise, linear.shape)
    return px.save(os.path.join(TMP, name), np.clip(code, 0, 1))


# ------------------------------------------------ a camera, a box on the ground, one light: drawn by ray casting, independent of the tool
W, H = 640, 480
EYE, F = np.array([.35, -1.1, .62]), 900.0
fw = np.array([0, 0, .06]) - EYE
fw /= np.linalg.norm(fw)
rt = np.cross(fw, [0, 0, 1.0])
rt /= np.linalg.norm(rt)
R = np.stack([rt, np.cross(fw, rt), fw])
CAM = dict(f_px=F, principal_point=[W / 2, H / 2], R_w2c=R.tolist(), t=(-R @ EYE).tolist(), image_size=[W, H])
LO, HI = np.array([-.09, -.06, 0.0]), np.array([.09, .06, .17])
AZ, EL = 40.0, 38.0                                                  # to the light, relative to the camera


def to_light():
    f = fw * [1, 1, 0] / np.hypot(*fw[:2])
    r = np.array([f[1], -f[0], 0])
    a, e = math.radians(AZ), math.radians(EL)
    return math.cos(e) * (math.cos(a) * -f + math.sin(a) * r) + np.array([0, 0, math.sin(e)])


def hit_box(o, d):
    with np.errstate(divide="ignore", invalid="ignore"):
        a, b = (LO - o) / d, (HI - o) / d
    n, x = np.minimum(a, b), np.maximum(a, b)
    t0, t1 = n.max(-1), x.min(-1)
    return np.where((t1 > t0) & (t1 > 1e-6), np.maximum(t0, 0), np.inf), n.argmax(-1)


def pixel(X):
    c = R @ np.asarray(X, float) - R @ EYE
    return c[:2] / c[2] * F + [W / 2, H / 2]


def draw(soft_deg=0.0, n=1):
    """The scene in linear light: a disc light of soft_deg across (n points) plus an even sky that the box blocks (48 directions)."""
    y, x = np.mgrid[0:H, 0:W] + .5
    d = np.stack([(x - W / 2) / F, (y - H / 2) / F, np.ones((H, W))], -1) @ R
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    tb, ax = hit_box(EYE, d)
    tg = np.where(d[..., 2] < 0, -EYE[2] / np.minimum(d[..., 2], -1e-9), np.inf)
    box = tb < tg
    P = EYE + np.minimum(tb, tg)[..., None] * d
    N = np.where(box[..., None], -np.sign(np.take_along_axis(d, ax[..., None], -1)) * np.eye(3)[ax], [0, 0, 1.0])
    L0, out = to_light(), 0
    u = np.cross(L0, [0, 0, 1.0])
    u /= np.linalg.norm(u)
    v = np.cross(L0, u)
    for i in range(n):
        q, p = math.tan(math.radians(soft_deg / 2)) * math.sqrt((i + .5) / n), i * 2.39996
        L = L0 + q * (math.cos(p) * u + math.sin(p) * v)
        L /= np.linalg.norm(L)
        lit = ~np.isfinite(hit_box(P + N * 1e-5, np.broadcast_to(L, P.shape))[0])
        out = out + np.maximum(N @ L, 0) * lit
    sky, k = 0, np.arange(48) + .5
    for z, p in zip(k / 48, k * 2.39996):
        D = np.array([math.sqrt(1 - z * z) * math.cos(p), math.sqrt(1 - z * z) * math.sin(p), z])
        c = np.maximum(N @ D, 0)
        sky = sky + c * ~np.isfinite(hit_box(P + N * 1e-5, np.broadcast_to(D, P.shape))[0]) / 24
    return (np.where(box, .35, .5) * (.75 * out / n + .18 * sky + .02))[..., None] * [1.0, .95, .88]


def test_view():
    rng = np.random.default_rng(3)
    a = rng.random((900, 1400, 3)) * .5 + .2
    pic = save("view.png", px.lin(a), 0)
    r = rl.run("view", pic, out=os.path.join(TMP, "v"), region=["A=100,200,700,650", "B=900,100,1000,180"])
    crop = px.load(r["files"]["A"])[..., :3]
    m = 72
    check("view: a big region keeps its pixels", np.abs(crop[100:400, 100:500] - a[200 - m + 100:200 - m + 400, 100 - m + 100:100 - m + 500]).max() < .01)
    check("view: a small region is enlarged x3", r["crops"]["B"]["scale"] == 3, r["crops"]["B"])
    check("view: overview, value picture and sheet exist", all(os.path.isfile(f) for f in [r["files"]["overview"], r["files"]["values"], *r["sheets"]]))
    check("view: value picture has at most 5 greys", len(np.unique(px.load(r["files"]["values"]).round(2))) <= 5)
    refuses("view: a region outside the picture is refused", "outside", mode="view", picture=pic, out=TMP, region=["A=2000,10,2100,90"])


def test_measure():
    light = np.array([1.25, 1.0, .62]) * .7                          # warm light, unknown exposure
    red, grey = np.array([.42, .05, .035]), np.array([.25, .25, .25])
    alb = np.ones((500, 900, 3)) * .4
    alb[50:450, 300:800] = red
    alb[300:450, 300:800] = grey                                     # 37.5 % of the region
    alb[50:250, 40:240] = .18
    pic = save("palette.png", alb * light)
    q = rl.run("measure", pic, region=["A=300,50,800,450"], neutral="60,70,220,230=0.18")["regions"]["A"]
    fam = q["palette"]["families"]
    e = float(px.de2000(px.lab(np.array(fam[0]["linear"])), px.lab(red)))
    check("palette: colour under tinted light, dE00 below 1.5", e < 1.5, round(e, 2))
    check("palette: two families with the right share", len(fam) == 2 and abs(fam[1]["share"] - .375) < .02, [f["share"] for f in fam])
    check("palette: without a neutral it says the cast is still in", rl.run("measure", pic, region=["A=300,50,800,450"])["regions"]["A"]["palette"]["sure"] == "low")
    true = math.log2(((grey * light) @ rl.LUM) / ((red * light) @ rl.LUM))
    check("values: range in stops", abs(q["values"]["stops"] - true) < .12, (q["values"]["stops"], round(true, 2)))
    check("repeat: none on a plain colour patch", rl.run("measure", pic, region=["A=320,70,780,280"])["regions"]["A"]["repeat"]["sure"] == "none")
    hot = alb.copy()
    hot[50:250, 40:240] = 3
    refuses("neutral: a clipped card is refused", "clipped", mode="measure", picture=save("hot.png", hot), region=["A=300,50,800,450"], neutral="60,70,220,230=0.18")

    y, x = np.mgrid[0:420, 0:560]
    shade = (.5 + .35 * x / 560)[..., None]
    for name, per, ang in (("ribs", 17.0, 25), ("fine ribs", 8.0, 80)):
        u = x * math.cos(math.radians(ang)) + y * math.sin(math.radians(ang))
        p = save("ribs.png", (.25 + .06 * np.cos(2 * math.pi * u / per))[..., None] * shade * np.ones(3))
        r = rl.run("measure", p, region=["A=10,10,550,410"], mm_per_px=["0.5"])["regions"]["A"]["repeat"]
        check(f"repeat: {name} within 5 %", abs(r.get("mm", 0) / (per * .5) - 1) < .05, r.get("mm"))
    wide = save("wide.png", (.25 + .06 * np.cos(2 * math.pi * x / 150))[..., None] * np.ones(3))
    check("repeat: too few repeats are not reported", rl.run("measure", wide, region=["A=10,10,400,410"])["regions"]["A"]["repeat"]["sure"] == "none")
    noise = px.gauss(np.random.default_rng(5).normal(0, 1, (420, 560)), 2)
    blot = save("noise.png", (.25 + .05 * noise / noise.std())[..., None].clip(.02) * np.ones(3))
    check("repeat: irregular blotches are not a repeat", rl.run("measure", blot, region=["A=10,10,550,410"])["regions"]["A"]["repeat"]["sure"] == "none")


def test_marks_and_light():
    cam = os.path.join(TMP, "cam.json")
    with open(cam, "w") as f:
        json.dump(CAM, f)
    hard, soft = save("hard.png", draw()), save("soft.png", draw(9.0, 64))
    s = lambda *P: ",".join(f"{v:.1f}" for p in P for v in np.round(pixel(p)))  # noqa: E731  marks are whole pixels, as read by eye
    c = [LO[0], LO[1], 0]
    r = rl.run("marks", hard, camera=cam, mark=[f"up={s(c, [*c[:2], HI[2]])}:up", f"wide={s(c, [HI[0], LO[1], 0])}:ground", f"slanted={s(c, [HI[0], LO[1], HI[2]])}:up"])["marks"]
    check("marks: height and width through the camera within 2 %", abs(r[0]["mm"] / 170 - 1) < .02 and abs(r[1]["mm"] / 180 - 1) < .02, (r[0]["mm"], r[1]["mm"]))
    check("marks: a slanted segment is not passed as a height", r[2]["sure"] == "low")
    r = rl.run("marks", hard, mark=["a=10,10,110,10", "b=10,20,10,70"], length="10,10,110,10=200")["marks"]
    check("marks: ratio and known length", r[1]["ratio"] == .5 and r[1]["mm"] == 100 and r[1]["sure"] != "good", r[1])

    L = to_light()
    marks, S = [], []
    for x, y in ((HI[0], HI[1]), (LO[0], HI[1])):
        P = np.array([x, y, HI[2]])
        S.append(P - L * P[2] / L[2])
        marks.append(s(P) + ";" + s([x, y, 0]) + ";" + s(S[-1]))
    P = np.array([LO[0] + .03, HI[1], HI[2]])                        # a point of the edge that casts the far shadow border
    E = P - L * P[2] / L[2]
    line = f"{s(E - [0, .06, 0])},{s(E + [0, .06, 0])}"
    r = rl.run("light", soft, camera=cam, shadow=marks, penumbra=line)["light"]
    check("light: shadow marks within 2 degrees", abs(r["azimuth_deg"] - AZ) < 2 and abs(r["elevation_deg"] - EL) < 2 and r["sure"] == "good", (r["azimuth_deg"], r["elevation_deg"]))
    a = r["softness"].get("degrees", 0)
    check("light: 9 degree light from its penumbra within 30 %", abs(a / 9 - 1) < .3, a)
    r = rl.run("light", hard, camera=cam, shadow=marks[:1], penumbra=line)["light"]["softness"]
    check("light: a point light gives only a small upper limit", r.get("degrees_at_most", 99) < 3, r)
    bad = marks[0].split(";")
    check("light: a wrong foot lowers the certainty", rl.run("light", hard, camera=cam, shadow=[";".join([bad[0], s([HI[0] + .05, HI[1], 0]), bad[2]])])["light"]["sure"] == "low")

    obj = os.path.join(TMP, "block.obj")
    with open(obj, "w") as f:
        f.write("o ground\nv -3 -3 0\nv 3 -3 0\nv 3 3 0\nv -3 3 0\nf 1 2 3 4\no block\n")
        for z in (LO[2], HI[2]):
            for x, y in ((LO[0], LO[1]), (HI[0], LO[1]), (HI[0], HI[1]), (LO[0], HI[1])):
                f.write(f"v {x} {y} {z}\n")
        f.write("f 5 8 7 6\nf 9 10 11 12\nf 5 6 10 9\nf 6 7 11 10\nf 7 8 12 11\nf 8 5 9 12\n")
    r = rl.run("light", hard, camera=cam, blockout=obj)["light"]
    check("light: blockout fit is within 15 / 25 degrees or says low", r["sure"] == "low" or (abs(r["azimuth_deg"] - AZ) < 15 and abs(r["elevation_deg"] - EL) < 25), (r["azimuth_deg"], r["elevation_deg"], r["misfit"], r["sure"]))

    # ribs of 20 mm drawn on the tilted ground: true size only through the blockout
    y, x = np.mgrid[0:H, 0:W] + .5
    d = np.stack([(x - W / 2) / F, (y - H / 2) / F, np.ones((H, W))], -1) @ R
    G = EYE - d * (EYE[2] / d[..., 2])[..., None]
    p = save("ground.png", (.3 + .08 * np.cos(2 * math.pi * G[..., 1] / .02))[..., None] * np.ones(3))
    r = rl.run("measure", p, region=["A=330,330,620,470"], camera=cam, blockout=obj)["regions"]["A"]["repeat"]
    check("repeat: 20 mm ribs on a tilted plane within 6 %", abs(r.get("mm", 0) / 20 - 1) < .06 and r["sure"] == "good", r)
    small = dict(CAM, image_size=[1280, 960])
    with open(cam, "w") as f:
        json.dump(small, f)
    refuses("camera: solved for another picture size is refused", "solved for", mode="marks", picture=hard, camera=cam, mark=["a=1,1,50,50"])


def test_cli():
    exe = [sys.executable, os.path.join(SCRIPTS, "ref_look.py")]
    r = subprocess.run(exe + ["marks", os.path.join(TMP, "hard.png"), "--mark", "a=10,10,110,10"], capture_output=True, text=True)
    out = [ln for ln in r.stdout.splitlines() if ln.startswith("@@JSON@@")]
    check("cli: one JSON line, exit 0", r.returncode == 0 and len(out) == 1 and json.loads(out[0][8:])["ok"])
    r = subprocess.run(exe + ["marks", os.path.join(TMP, "missing.png"), "--mark", "a=10,10,110,10"], capture_output=True, text=True)
    check("cli: an error is reported and exits 1", r.returncode == 1 and '"ok":false' in r.stdout)


if __name__ == "__main__":
    try:
        for t in (test_view, test_measure, test_marks_and_light, test_cli):
            t()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"{len(FAILED)} failed" if FAILED else "all passed")
    sys.exit(bool(FAILED))
