"""Generate the reference exam: product photos with a hidden key (material, metal, roughness, colour, detail size, wear, key light).

Two stages, so that the photo look can change without rendering again:
  1. Blender renders the scenes (linear pixels, hidden passes, blockout meshes) into a raw folder:
       blender -b --factory-startup --python-exit-code 1 -P make_exam.py -- render --assets DIR --raw DIR [--ids p01 p02 ..] [--cpu]
  2. Host Python (numpy, Pillow) develops the JPEGs, marks the regions and writes questions and key:
       python make_exam.py develop --raw DIR --out PICTURES [--key DIR]          (default key folder: <out>/../exam_key)
  0. Optional, more CC0 light maps: python make_exam.py fetch --assets DIR
Both stages derive everything from --seed and --set (exam = 8 dev + 16 hold-out pictures, practice = extra pictures of the dev objects).
Only the output of stage 2 `--out` may be shown to a test taker: this folder, the raw folder and the key folder hold the answers.
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
SEED = 1                                        # the shipped exam uses another seed, stored only in its key
OBJECTS = ("canister toolbox mug hammer flashlight bottle caster flange helmet radio kettle crate drum block padlock mortar lens handwheel "
           "bell paintcan stool planter dumbbell jerrycan pump").split()
# light maps per split: `fill` ones are clamped (no sun), `sun` ones light the scene alone
FILL = {"dev": ["autoshop_01", "studio_small_09", "brown_photostudio_02", "lebombo"],
        "holdout": ["empty_warehouse_01", "photo_studio_loft_hall", "small_empty_room_1", "industrial_sunset_02", "snowy_forest_path_01", "venice_sunset", "abandoned_workshop_02"]}
SUN = {"dev": ["kloofendal_43d_clear"], "holdout": ["wide_street_01", "kloppenheim_02"]}
FLAT = {"hammer": (32, 52), "dumbbell": (22, 42), "flashlight": (18, 40), "padlock": (8, 28)}       # camera elevation; others 10-34


def plan(seed=SEED, which="exam", n_dev=8, n_hold=16):
    """Fixed list of pictures. Light kinds, neutral cards and camera curves are balanced inside each split."""
    r = np.random.default_rng([seed, 1])
    names = [str(n) for n in r.permutation(OBJECTS)]
    sets = [("dev", names[:n_dev]), ("holdout", names[n_dev:n_dev + n_hold])]
    if which == "practice":
        r = np.random.default_rng([seed, 2])
        sets = [("practice", names[:n_dev] * 3)]
    out = []
    for split, objs in sets:
        n = len(objs)
        env = "holdout" if split == "holdout" else "dev"
        kinds = r.permutation((["softbox", "sun", "softbox", "hdri", "softbox", "sun", "softbox", "sun"] * 4)[:n])
        card = r.permutation(([1, 1, 0, 1, 0, 1, 1, 0] * 4)[:n])
        tone = r.permutation((["srgb", "camera", "srgb", "srgb", "camera"] * 6)[:n])
        for k, o in enumerate(objs):
            pool = SUN[env] if kinds[k] == "hdri" else FILL[env]
            out.append(dict(id=f"{'x' if split == 'practice' else 'p'}{len(out) + 1:02d}", split=split, object=o, light=str(kinds[k]), hdri=str(pool[int(r.integers(len(pool)))]),
                            card=bool(card[k]), tone=str(tone[k]), seed=int(r.integers(1 << 31))))
    return out


# ================================================================ stage 1: Blender
def find_asset(roots, *rel):
    for a in roots:
        p = os.path.join(a, *rel)
        if os.path.exists(p):
            return p
    raise FileNotFoundError(f"{os.path.join(*rel)} not found under {roots}; run `make_exam.py fetch` or point --assets to the folder")


def render_picture(job, assets, raw, samples, gpu):
    import bpy
    import exam_scene as X
    bpy.ops.wm.read_factory_settings(use_empty=True)
    dev = X.setup_cycles(samples, gpu)
    r = np.random.default_rng([job["seed"], 3])
    u = lambda a, b: float(r.uniform(a, b))
    parts = X.OBJECTS[job["object"]](u)
    obs, blocks = [], []
    for p in parts:
        ob = X.make_mesh("part", p.geo(True))
        ob.matrix_world = p.M
        obs.append(ob)
        V, F, _ = p.geo(False)
        blocks.append((np.array([(p.M @ X.Vector(v))[:] for v in V]), F))
    world = [np.array([(o.matrix_world @ v.co)[:] for v in o.data.vertices]) for o in obs]
    lo, hi = np.min([w.min(0) for w in world], 0), np.max([w.max(0) for w in world], 0)
    shift = np.array([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    for o in obs:
        o.location = o.location + X.Vector(shift)
    blocks = [(V + shift, F) for V, F in blocks]
    size = hi - lo
    diag = float(np.linalg.norm(size))
    half = size / 2
    corners = np.array([[x, y, z] for x in (-half[0], half[0]) for y in (-half[1], half[1]) for z in (0, size[2])])
    # ---- camera
    a, b = FLAT.get(job["object"], (10, 34))
    az, el, lens = math.radians(u(-48, 48)), math.radians(u(a, b)), u(42, 90)
    view = np.array([math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)])
    right = np.array([math.cos(az), math.sin(az), 0.0])
    toward = np.array([math.sin(az), -math.cos(az), 0.0])
    res = (1200, 1600) if size[2] > 1.35 * max(size[0], size[1]) else (1600, 1200)
    target = np.array([0, 0, size[2] * u(.44, .52)])
    card = None
    must = np.concatenate([V for V, _ in blocks])
    if job["card"]:                                               # grey card next to the object, leaning back or lying on the ground
        side = -1 if u(0, 1) < .5 else 1
        w, h = .24 * diag, .17 * diag
        flat = u(0, 1) < .3
        c = right * side * (np.abs(must @ right).max() + w * .60) + toward * u(.05, .30) * diag
        yaw, lean = u(-18, 18), 90.0 if flat else u(12, 28)
        n0 = math.cos(math.radians(yaw)) * toward + math.sin(math.radians(yaw)) * right
        rr = np.cross([0, 0, 1.0], n0)
        up = math.cos(math.radians(lean)) * np.array([0, 0, 1.0]) - math.sin(math.radians(lean)) * n0
        if flat:
            c = c + np.array([0, 0, .0015 * diag])
        q = np.array([c - rr * w / 2, c + rr * w / 2, c + rr * w / 2 + up * h, c - rr * w / 2 + up * h])
        card = dict(verts=q, albedo=float(r.choice([.18, .18, .50])), flat=flat)
        must = np.concatenate([must, q])
        target = target + right * side * w * .45
    dist = .8 * diag
    fx, fy = lens / 36.0 * max(res) / res[0] * 2, lens / 36.0 * max(res) / res[1] * 2      # projected half extents in units of the half frame
    fwd = -view
    up_v = np.cross(right, fwd)
    room = u(.80, .92)
    for _ in range(300):
        d = must - (target + view * dist)
        z = d @ fwd
        if z.min() > 0 and max(np.abs(d @ right / z).max() * fx, np.abs(d @ up_v / z).max() * fy) < room:
            break
        dist *= 1.015
    pos = target + view * dist
    cam = X.camera(tuple(pos), tuple(target), lens, u(-1.5, 1.5), res, fstop=u(11, 22) if diag > .15 else 22)
    # ---- materials
    info = []
    for j, (p, ob) in enumerate(zip(parts, obs)):
        kind = p.mats[int(r.integers(len(p.mats)))]
        s = X.material_spec(kind, r)
        s["along"] = p.along
        s["size_mm"] = float(1000 * np.linalg.norm(world[j].max(0) - world[j].min(0)))
        s["tile_m"] = 1.0 if diag > .6 else .6
        ppm = lens / 36.0 * max(res) / dist / 1000                                       # pixels per mm at the object
        s["pat"] = "none" if s.get("scan") else X.fit_pattern(kind, p.pats[int(r.integers(len(p.pats)))], u(0, 1))
        if s["pat"] != "none":
            a, b = X.PITCH[s["pat"]]
            a = max(a, 5.0 / ppm)                                                          # at least 5 px, else nobody can read it
            if a > b * 1.6:
                s["pat"] = "none"
            else:
                s["pitch"] = float(np.exp(u(math.log(a), math.log(max(b, a * 1.3)))))
                if s["pat"] == "ribs_u" and s["along"] == "v":                             # whole number of ribs round a lathe or tube
                    girth = 1000 * float(max(q[0] for q in np.array(p.geo(True)[2])))
                    s["pitch"] = girth / max(round(girth / s["pitch"]), 3) if girth < 4000 else s["pitch"]
        s["wear_mm"] = float(np.clip(s["size_mm"] * u(.06, .16), 3, 70))
        s["wear_t"] = u(.55, .68)
        ob.data.materials.append(X.build_material(f"m{j}", s, r, find_asset(assets, "textures") if s.get("scan") else None))
        ob.pass_index = j + 1
        info.append(dict(idx=j + 1, what=p.what, mark=p.mark, cls=s["cls"], pat=s["pat"], pitch=s.get("pitch"), scan=s.get("scan"), wear=s["wear"], spec_rough=s["rough"]))
    # ---- set: ground, optional back wall, card
    az_l, el_l = float(r.choice([-1, 1])) * u(18, 140), u(18, 66)
    sweep = job["light"] != "hdri" and abs(az_l) < 95 and u(0, 1) < .6
    gcol = np.array([(.55, .55, .54), (.30, .30, .30), (.70, .69, .66), (.33, .22, .13), (.12, .13, .14), (.42, .38, .30)][int(r.integers(6))]) * u(.85, 1.1)
    gm = X.plain_material("ground", gcol, u(.6, .95), u(.05, .35))
    e = 1.7 * diag if sweep else 9 * diag
    quad = lambda p0, p1, p2, p3: ([p0, p1, p2, p3], [(0, 1, 2, 3)], [(0, 0), (1, 0), (1, 1), (0, 1)])
    back = -toward
    corner = lambda s1, s2: right * s1 * 9 * diag + (back * s2 if s2 > 0 else back * -9 * diag)
    gv = [corner(-1, -1), corner(1, -1), corner(1, e), corner(-1, e)]
    if sweep:                                                     # paper roll: floor, quarter arc, wall
        rows = [corner(-1, -1), corner(1, -1)]
        F, UV, R0 = [], [], .8 * diag
        prof = [(e + R0 * math.sin(t), R0 * (1 - math.cos(t))) for t in np.linspace(0, math.pi / 2, 16)] + [(e + R0, 8 * diag)]
        for y, z in prof:
            rows += [corner(-1, 1) * 0 - right * 9 * diag + back * y + np.array([0, 0, z]), right * 9 * diag + back * y + np.array([0, 0, z])]
        F = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(prof))]
        UV = [(0, 0)] * (4 * len(F))
        g = X.make_mesh("ground", (rows, F, UV), sharp=60)
    else:
        g = X.make_mesh("ground", quad(*gv))
    g.data.materials.append(gm)
    if card:
        k = X.make_mesh("card", quad(*card["verts"]))
        cm = X.plain_material("card", (card["albedo"],) * 3, .95)
        next(n for n in cm.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Specular IOR Level"].default_value = .15
        k.data.materials.append(cm)
        k.pass_index = 200
    # ---- light: E = irradiance of the key on a surface that faces it
    path = find_asset(assets, "hdris", job["hdri"] + ".hdr")
    arr, mean, d0, dia0 = X.hdri_stats(path)
    ratio = float(np.exp(u(math.log(2.2), math.log(11))))
    E, soft, kelvin = 3.0, None, u(3400, 6800)
    if job["light"] == "hdri":
        L = X.direction(az_l, 0, pos, target)
        rot = math.atan2(d0[1], d0[0]) - math.atan2(L[1], L[0])   # the mapping node turns the lookup vector by +rot
        X.set_world(path, rot, 1.0)
        el_l, soft, ratio, kelvin = math.degrees(math.asin(d0[2])), dia0, None, None
    else:
        cl = 6 * mean
        fill = float(np.minimum(arr, cl).mean(axis=(0, 1)) @ np.array([.2126, .7152, .0722]))
        X.set_world(path, u(0, X.TAU), E / (ratio * math.pi * fill), clamp=cl)
        L = X.direction(az_l, el_l, pos, target)
        col = X.kelvin_rgb(kelvin)
        if job["light"] == "sun":
            soft = u(.5, 4.0)
            li = bpy.data.lights.new("key", "SUN")
            li.energy, li.angle = E, math.radians(soft)
        else:
            D = u(2.0, 3.6) * diag
            soft = float(np.exp(u(math.log(9), math.log(58))))
            li = bpy.data.lights.new("key", "AREA")
            li.shape, li.size, li.energy = "DISK", 2 * D * math.tan(math.radians(soft / 2)), E * math.pi * D * D
        li.color = tuple(float(c) for c in col / col.max())
        li.energy *= float(col.max())
        lo_ = bpy.data.objects.new("key", li)
        bpy.context.scene.collection.objects.link(lo_)
        lo_.visible_camera = False
        lo_.location = X.Vector(np.array([0, 0, size[2] / 2]) + L * (D if li.type == "AREA" else 3 * diag))
        lo_.rotation_euler = X.Vector(L).to_track_quat("Z", "Y").to_euler()
    # ---- render: picture with hidden passes, then two small ones with all roughness shifted (which regions can be read at all?)
    X.enable_passes()
    tmp = os.path.join(raw, job["id"] + ".exr")
    im = X.render_exr(tmp)
    sens = []
    sc = bpy.context.scene
    sc.render.resolution_percentage, sc.cycles.samples = 25, 48
    for dv in (-.15, .15):
        for mat in bpy.data.materials:
            for n in mat.node_tree.nodes:
                if n.type == "VALUE" and n.label == "probe":
                    n.outputs[0].default_value = dv
        sens.append(X.render_exr(tmp)["Combined"][..., :3].astype(np.float16))
    os.remove(tmp)
    np.savez_compressed(os.path.join(raw, job["id"] + ".npz"), rgb=im["Combined"][..., :3].astype(np.float16), col=im["k_col"][..., :3].astype(np.float16),
                        val=im["k_val"][..., :3].astype(np.float16), ex=im["k_ex"][..., 0].astype(np.float16), idx=np.rint(im["Object Index"][..., 0]).astype(np.uint8),
                        pos=im["Position"][::4, ::4].astype(np.float32), nrm=im["Normal"][::4, ::4].astype(np.float16), lo=sens[0], hi=sens[1])
    # ---- blockout: slightly wrong sizes and places, as a modeller would have it
    lines, base = ["# blockout: metres, Z up, ground at z = 0"], 1
    solve = []
    extra = [("ground", [v + 0 for v in (gv if not sweep else [corner(-1, -1), corner(1, -1), corner(1, e), corner(-1, e)])], [(0, 1, 2, 3)])]
    if card:
        extra.append(("card", list(card["verts"]), [(0, 1, 2, 3)]))
    for j, (V, F) in enumerate(blocks):
        solve.append(V)
        c = V.mean(0)
        V = c + (V - c) * (1 + r.normal(0, .008, 3)) + r.normal(0, .0015 * diag, 3)
        extra.append((f"part{j + 1}", V, F))
    for name, V, F in extra:
        lines.append(f"o {name}")
        lines += ["v " + " ".join(f"{c:.6f}" for c in v) for v in V]
        lines += ["f " + " ".join(str(i + base) for i in f) for f in F]
        base += len(V)
    with open(os.path.join(raw, job["id"] + ".obj"), "w", encoding="ascii") as f:
        f.write("\n".join(lines) + "\n")
    Rw, t, f_px = X.cv_camera(cam, res)
    pts = np.concatenate(solve)
    pick = np.concatenate([corners[r.permutation(8)[:4]], pts[r.permutation(len(pts))[:10]]])
    meta = dict(job, device=dev, size_mm=(size * 1000).tolist(), parts=info, res=res, R=Rw.tolist(), t=t.tolist(), f_px=f_px, solve_points=pick.tolist(),
                card=None if card is None else dict(albedo=card["albedo"], verts=card["verts"].tolist()), sweep=sweep, ground=gcol.tolist(),
                key=dict(azimuth_deg=az_l, elevation_deg=el_l, softness_deg=soft, key_to_fill=ratio, kelvin=kelvin, direction=L.tolist() if job["light"] != "hdri" else X.direction(az_l, el_l, pos, target).tolist()))
    with open(os.path.join(raw, job["id"] + ".json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    return meta


# ================================================================ stage 2: photo look, regions, questions, key
def lin2srgb(x):
    x = np.clip(x, 0, None)
    return np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055)


def blur(a, s):
    """Small separable Gaussian, edges repeated."""
    n = max(int(math.ceil(3 * s)), 1)
    k = np.exp(-.5 * (np.arange(-n, n + 1) / s) ** 2)
    k /= k.sum()
    for ax in (0, 1):
        p = np.pad(a, [(n, n) if i == ax else (0, 0) for i in range(a.ndim)], mode="edge")
        a = sum(w * np.take(p, range(i, i + a.shape[ax]), ax) for i, w in enumerate(k))
    return a


def develop(rgb, tone, r):
    """Linear radiance -> 8-bit photo: lens blur, vignette, metering, imperfect white balance, grain, optional camera curve."""
    h, w, _ = rgb.shape
    x = blur(np.nan_to_num(rgb.astype(np.float32)), r.uniform(.45, .75))
    Y, X = np.mgrid[0:h, 0:w]
    rr = ((X - w / 2) ** 2 + (Y - h / 2) ** 2) / ((w / 2) ** 2 + (h / 2) ** 2)
    x = x * (1 - r.uniform(.03, .20) * rr)[..., None]
    L = x @ np.array([.2126, .7152, .0722])
    ev = min(.21 / np.exp(np.log(L + 1e-4).mean()), 1.25 / np.percentile(L, 98.5)) * 2 ** r.uniform(-.45, .45)
    g = np.exp(r.normal(0, [.06, .02, .07]))                    # the camera guessed the light colour, more or less
    grey = (x.reshape(-1, 3).mean(0) / x.mean()) ** -.55          # and removed about half of the cast
    wb = g * grey / (g * grey)[1]
    x = x * ev * wb
    s = r.uniform(.0025, .0055)
    n = blur(r.normal(0, 1, x.shape).astype(np.float32), .5) / .55
    x = x + n * np.sqrt(np.clip(x, 0, None) * s * .06 + s * s * .3)
    if tone == "camera":                                          # highlight shoulder plus contrast curve, like an in-camera JPEG
        k = .72
        x = np.where(x > k, k + (1 - k) * (1 - np.exp(-(x - k) / (1 - k) * .8)), x)
        c = np.clip(lin2srgb(x), 0, 1)
        m = r.uniform(.25, .42)
        c = (1 - m) * c + m * (3 * c * c - 2 * c ** 3)
    else:
        c = np.clip(lin2srgb(x), 0, 1)
    return np.rint(c * 255).astype(np.uint8), dict(exposure=float(ev), wb=wb.tolist(), tone=tone)


def integral(m):
    return np.pad(np.cumsum(np.cumsum(m.astype(np.float64), 0), 1), ((1, 0), (1, 0)))


def erode(m, n):
    s = integral(~np.pad(m, n, constant_values=False))
    k = 2 * n + 1
    return (s[k:, k:] - s[:-k, k:] - s[k:, :-k] + s[:-k, :-k]) == 0


def place_box(m, sens, r, min_side=58):
    """Best box inside a part mask: big, and where the look reacts to roughness (as a person would crop it). None when the part is too thin."""
    M, S = integral(m), integral(np.where(m, sens, 0))
    h, w = m.shape
    best = None
    for side in (430, 340, 270, 215, 170, 135, 108, 86, 70, 58):
        for asp in (1.0, 1.6, .62, 2.6, .38):
            bw, bh = int(side * math.sqrt(asp)), int(side / math.sqrt(asp))
            if min(bw, bh) < min_side * .72 or bw >= w or bh >= h:
                continue
            st = max(min(bw, bh) // 8, 2)
            ys, xs = np.arange(0, h - bh, st), np.arange(0, w - bw, st)
            Y, X = np.meshgrid(ys, xs, indexing="ij")
            f = (M[Y + bh, X + bw] - M[Y, X + bw] - M[Y + bh, X] + M[Y, X]) / (bw * bh)
            q = (S[Y + bh, X + bw] - S[Y, X + bw] - S[Y + bh, X] + S[Y, X]) / (bw * bh)
            sc = np.where(f >= .985, (bw * bh) ** .33 * (.03 + np.minimum(q, .25)) * r.uniform(.9, 1.1, f.shape), -1)
            i = np.unravel_index(int(np.argmax(sc)), sc.shape)
            if sc[i] > 0 and (best is None or sc[i] > best[0]):
                best = (sc[i], (int(X[i]), int(Y[i]), int(X[i] + bw), int(Y[i] + bh)), float(q[i]))
    return best


def make_questions(raw, out, key_dir, which, seed, quality=(86, 94)):
    from PIL import Image
    sys.path.insert(0, SCRIPTS)
    import cam_match as cm
    os.makedirs(os.path.join(out, "geometry"), exist_ok=True)
    os.makedirs(key_dir, exist_ok=True)
    groups = {}
    for job in plan(seed, which):
        p = os.path.join(raw, job["id"])
        if not os.path.exists(p + ".json"):
            print("missing raw picture:", job["id"], "(render it first)")
            continue
        meta = json.load(open(p + ".json", encoding="utf-8"))
        z = np.load(p + ".npz")
        r = np.random.default_rng([job["seed"], 4])
        idx, val, col, ex = z["idx"], z["val"].astype(np.float32), z["col"].astype(np.float32), z["ex"].astype(np.float32)
        h, w = idx.shape
        jpg, photo = develop(z["rgb"], job["tone"], r)
        Image.fromarray(jpg).save(os.path.join(out, job["id"] + ".jpg"), quality=int(r.integers(*quality)), subsampling=2)      # no EXIF, no comment
        lum = lambda a: a.astype(np.float32) @ np.array([.2126, .7152, .0722], np.float32)
        a, b = lum(z["lo"]), lum(z["hi"])
        eps = .02 * np.median(a)
        sens = np.abs(np.log((a + eps) / (b + eps)))
        sens = np.kron(sens, np.ones((4, 4), np.float32))[:h, :w]
        R, t, f = np.array(meta["R"]), np.array(meta["t"]), meta["f_px"]
        found = []
        for part in meta["parts"]:
            m = idx == part["idx"]
            if not part["mark"] or m.sum() < 2500:
                continue
            got = place_box(erode(m, 3), sens, r)
            if got:
                found.append((got, part, m))
        found.sort(key=lambda q: -q[0][0])
        keep, seen = [], set()
        for q in found:                                            # different materials first
            tag = (q[1]["cls"], round(q[1]["spec_rough"], 1))
            if tag not in seen or len(found) <= 3:
                keep.append(q)
                seen.add(tag)
        keep = sorted(keep[:4], key=lambda q: q[1]["idx"])
        regs, kregs = [], {}
        for n, ((_, box, q), part, m) in enumerate(keep):
            x0, y0, x1, y1 = box
            sl = (slice(y0, y1), slice(x0, x1))
            inside = m[sl] & (ex[sl] < .5)
            worn = val[sl][..., 2] > .5
            main = inside & ~worn
            share = float((inside & worn).sum() / max(inside.sum(), 1))
            if share > .5:                                          # mostly worn: the main material is what covers most of the region
                main = inside & worn
            pos = z["pos"][y0 // 4:y1 // 4 + 1, x0 // 4:x1 // 4 + 1].reshape(-1, 3)
            depth = float(np.median((pos @ R.T + t)[:, 2]))
            mmpp = 1000 * depth / f
            c = np.median(col[sl][main], 0)
            metal = float(np.median(val[sl][main][:, 1]) > .5)
            pitch = part["pitch"]
            detail_ok = part["pat"] == "none" or pitch / mmpp >= 4
            has_wear = part["wear"] is not None or part["scan"] in ("rusty_metal_02", "painted_concrete")
            name = "ABCD"[n]
            regs.append(dict(id=name, part=part["what"], box=list(box), mm_per_px=round(mmpp, 4)))
            kregs[name] = dict(material_class=part["cls"] if share <= .5 else ("rust" if metal < .5 else "bare_metal"), metallic=int(metal), roughness=round(float(np.median(val[sl][main][:, 0])), 3),
                               base_color_linear=[round(float(v), 4) for v in c], base_color_srgb=[int(round(255 * float(v))) for v in lin2srgb(c)],
                               detail_mm=None if pitch is None else round(pitch, 2), detail_scored=bool(detail_ok and not part["scan"]), pattern=part["pat"], scan=part["scan"],
                               wear_share=round(share if share <= .5 else 1 - share, 3) if has_wear or not part["scan"] else None,
                               roughness_effect=round(q, 4), roughness_readable=bool(q >= .04))
        # the camera a modeller would solve: a few blockout points marked by hand, 0.8 px noise
        X3 = np.array(meta["solve_points"])
        uv = cm.project(X3, R, t, f, (w / 2, h / 2)) + r.normal(0, .8, (len(X3), 2))
        cam = cm.solve_pnp(X3, uv, (w, h))
        cam.pop("time_s", None)
        cam["reproj"].pop("per_point_px", None)
        json.dump(cam, open(os.path.join(out, "geometry", job["id"] + "_camera.json"), "w"), indent=1)
        shutil.copyfile(p + ".obj", os.path.join(out, "geometry", job["id"] + "_blockout.obj"))
        q = dict(id=job["id"], file=job["id"] + ".jpg", size=[w, h], object_size_mm=dict(zip(("x", "y", "z"), [round(v) for v in meta["size_mm"]])), regions=regs, neutral=None,
                 camera=f"geometry/{job['id']}_camera.json", blockout=f"geometry/{job['id']}_blockout.obj")
        if meta["card"]:
            got = place_box(erode(idx == 200, 4), np.full(idx.shape, .1, np.float32), r, 30)
            if got:
                q["neutral"] = dict(box=list(got[1]), albedo=meta["card"]["albedo"], blockout_part="card")
        k = meta["key"]
        kp = dict(object=job["object"], photo=photo, light=dict(azimuth_deg=round(k["azimuth_deg"], 1), elevation_deg=round(k["elevation_deg"], 1), softness_deg=round(k["softness_deg"], 1)),
                  light_kind=job["light"], key_to_fill=k["key_to_fill"], neutral=q["neutral"] is not None, hdri=job["hdri"], camera_error_deg=round(cam_error(cam, R), 3), regions=kregs)
        g = groups.setdefault(job["split"], ([], {}))
        g[0].append(q)
        g[1][job["id"]] = kp
        print(job["id"], job["split"], job["object"], len(regs), "regions", flush=True)
    for split, (qs, ks) in groups.items():
        doc = dict(ABOUT, set=split, pictures=qs)
        json.dump(doc, open(os.path.join(out, f"questions_{split}.json"), "w", encoding="utf-8"), indent=1)
        json.dump(dict(set=split, seed=seed, pictures=ks), open(os.path.join(key_dir, f"key_{split}.json"), "w", encoding="utf-8"), indent=1)
    shutil.copyfile(os.path.join(HERE, "ANSWERS.schema.json"), os.path.join(out, "ANSWERS.schema.json"))
    return {s: dict(pictures=len(q), regions=sum(len(p["regions"]) for p in q)) for s, (q, _) in groups.items()}


def cam_error(cam, R):
    c = (np.trace(np.array(cam["R_w2c"]) @ R.T) - 1) / 2
    return math.degrees(math.acos(max(-1, min(1, c))))


ABOUT = {
    "task": "Read the materials and the light from each photo. Answer for every region of every picture. Judge only what the picture shows; give your best estimate even when unsure and say how sure you are.",
    "coordinates": "Pixels of the full-size picture, origin top left, x right, y down. box = [x0, y0, x1, y1].",
    "given": {
        "regions[].part": "which part of the object the box lies on",
        "regions[].mm_per_px": "real size of one pixel on a surface that faces the camera at the distance of that region",
        "object_size_mm": "real size of the whole object along the world axes (z is up)",
        "neutral": "null, or a flat matte grey card in the picture: its box and its true albedo (linear reflectance, the same for red, green and blue)",
        "camera": "optional help: solved camera (cam_match.py format: f_px, R_w2c, t, principal_point)",
        "blockout": "optional help: rough mesh of the object, the ground and the card in the camera's world frame (metres, z up); part1, part2, ... are the object's parts"},
    "answer_per_region": {
        "material_class": "one of: bare_metal, painted_or_coated, plastic, rubber, wood, ceramic, stone_or_concrete, rust, leather_or_fabric. Name the material that covers most of the region.",
        "metallic": "1 if the visible surface of that main material is bare metal, else 0 (paint on metal is 0, rust is 0)",
        "metallic_confident": "true or false: would you build on this metallic answer without a second look?",
        "roughness": "0..1, the roughness slider of a Principled / PBR metal-rough material (GGX alpha = roughness squared). 0 mirror, 1 fully matte",
        "base_color_srgb": "[r, g, b] 0..255: the base colour (albedo, or reflection colour for a metal) of the main material as you would type it into a material under neutral white light. Not the pixel colour: undo light, exposure and colour cast",
        "detail_mm": "centre-to-centre distance in mm of the dominant repeating detail (ribs, knurls, weave, dimples, grain lines, boards, holes), measured on the surface itself. null if the surface has no such detail",
        "wear_share": "0..1: share of the region where the original surface is gone or covered (chips, bare metal showing through paint, rust spots)"},
    "answer_per_picture": {
        "azimuth_deg": "where the main (key) light comes from, seen from above, relative to the camera: 0 = from behind the camera, +90 = from the right side of the picture, -90 = from the left, 180 = from behind the object towards the camera",
        "elevation_deg": "height of the key light: 0 = horizontal, 90 = straight above",
        "softness_deg": "angular diameter of the key light seen from the object: 0.5 = sun, 10 = small softbox, 50 = big softbox"},
    "answer_format": "One JSON file that follows ANSWERS.schema.json, for example {\"answers\": {\"p01\": {\"light\": {\"azimuth_deg\": -40, \"elevation_deg\": 35, \"softness_deg\": 5}, \"regions\": {\"A\": {\"material_class\": \"plastic\", \"metallic\": 0, \"metallic_confident\": true, \"roughness\": 0.45, \"base_color_srgb\": [180, 40, 30], \"detail_mm\": null, \"wear_share\": 0.0}}}}}",
    "scoring": "Every reading is compared with the best constant guess for the whole set, so a missing answer counts as that constant guess.",
}


def fetch(assets):
    """Download the light maps this exam uses (Poly Haven, CC0 1.0, 1k) that are not there yet; every file is checked against the API's md5."""
    import urllib.request
    ua = {"User-Agent": "art-bench/1.0"}
    get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=ua), timeout=60).read()
    new = []
    for n in sorted({n for d in (FILL, SUN) for v in d.values() for n in v}):
        p = os.path.join(assets[0], "hdris", n + ".hdr")
        if any(os.path.exists(os.path.join(a, "hdris", n + ".hdr")) for a in assets):
            continue
        v = json.loads(get(f"https://api.polyhaven.com/files/{n}"))["hdri"]["1k"]["hdr"]
        b = get(v["url"])
        if hashlib.md5(b).hexdigest() != v["md5"]:
            raise IOError(f"md5 mismatch: {n}")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(b)
        new.append(n)
    return new


def main():
    av = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("stage", choices=("render", "develop", "fetch", "plan"))
    p.add_argument("--assets", nargs="+", default=[], help="folders with hdris/ and textures/ (surface_bench/fetch_assets.py, then `fetch`)")
    p.add_argument("--raw", help="folder for the raw renders (holds answers)")
    p.add_argument("--out", help="folder for the pictures and questions")
    p.add_argument("--key", help="folder for the key (default <out>/../exam_key)")
    p.add_argument("--set", choices=("exam", "practice"), default="exam")
    p.add_argument("--ids", nargs="*", help="only these pictures (render)")
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--samples", type=int, default=112)
    p.add_argument("--cpu", action="store_true")
    a = p.parse_args(av)
    if a.stage == "plan":
        for j in plan(a.seed, a.set):
            print(j)
    elif a.stage == "fetch":
        print(json.dumps({"new": fetch(a.assets)}))
    elif a.stage == "render":
        os.makedirs(a.raw, exist_ok=True)
        import time
        for j in plan(a.seed, a.set):
            if (a.ids and j["id"] not in a.ids) or (not a.ids and os.path.exists(os.path.join(a.raw, j["id"] + ".json"))):
                continue
            t0 = time.time()
            m = render_picture(j, a.assets, a.raw, a.samples, not a.cpu)
            print("RAW", j["id"], j["object"], j["light"], m["device"], f"{time.time() - t0:.0f} s", flush=True)
    else:
        key = a.key or os.path.join(os.path.dirname(os.path.abspath(a.out)), "exam_key")
        if os.path.abspath(key).startswith(os.path.abspath(a.out)):
            sys.exit("the key folder must not lie inside the picture folder")
        print(json.dumps(make_questions(a.raw, a.out, key, a.set, a.seed)))


if __name__ == "__main__":
    main()
