"""Compare the Unity pictures of a parity job with the Blender ones: normals in degrees, albedo, smoothness, metal, AO, light.

python parity_compare.py <work>          host Python or Blender's Python, numpy only
Reads <work>/parity.json, unity.json, blender/, unity/. Writes report.json and sheet.png. A FAIL names the cause it measured and
the setting to change. "light" is split: formula = URP's own equation against the URP frame (hidden exposure or tone mapping shows
here), asset = the part caused by the export and import, total = against the Cycles frame, with the model difference (not judged).
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "..", "blender-mcp", "scripts")))
import _pix as px  # noqa: E402

LIMIT = dict(coverage=.97, normal=1.0, albedo=.02, smoothness=.02, metallic=.02, ao=.02, formula=.01, light=.03)
MIN_PX = 150  # smaller regions are too noisy to judge
FIX = {
    "nothing_shown": "the model is out of the picture: check scale and axes of the export",
    "scale": "export with the preset of texture_contract.json (FBX_SCALE_ALL, apply unit scale) and import with Scale Factor 1, Convert Units on",
    "axes": "export with the preset of texture_contract.json (-Z forward, Y up, Apply Transform) and keep Bake Axis Conversion off",
    "position": "the shape differs: other mesh version, modifiers not applied, mesh compression on, or scale not applied",
    "vertex_normals": "Model importer: Normals = Import. If it is, the FBX holds other normals: export the mesh the map was baked on",
    "mirror_sign": "tangents lost the mirror sign: Tangents = Calculate MikkTSpace, mirrored islands need split UV borders",
    "tangents": "Tangents = Calculate MikkTSpace, and triangulate the mesh before the bake so that both programs share the triangles",
    "normal_map_off": "the shader does not use the normal map: fill _BumpMap and enable the keyword _NORMALMAP (ArtImport.Build does both)",
    "green_flipped": "green channel is inverted: bake OpenGL (Y up), Flip Green Channel off",
    "red_flipped": "red channel is inverted: a map from another program or a mirrored UV",
    "normal_srgb": "the normal map is read as sRGB: Texture Type = Normal map",
    "bump_scale": "normal strength is not 1: set _BumpScale to 1",
    "normal_map_differs": "the map itself arrives changed: check Max Size, compression (BC5/BC7), 16-bit source, and that it is the right file",
    "albedo_linear": "BaseColor is read as linear: sRGB (Color Texture) on",
    "albedo_double": "BaseColor is decoded twice: save it as sRGB PNG, not as already linear",
    "albedo_tint": "the colour is multiplied: set _BaseColor to white and import the FBX without vertex colour or material tint",
    "smoothness_halved": "the slider multiplies the map: set _Smoothness to 1",
    "smoothness_inverted": "the alpha holds roughness: store 1 - roughness",
    "smoothness_constant": "smoothness is not read from the map: MaskMap in _MetallicGlossMap, keyword _METALLICSPECGLOSSMAP, alpha in the file",
    "mask_srgb": "the mask is read as sRGB: sRGB (Color Texture) off",
    "ao_off": "AO is not used: put the MaskMap into _OcclusionMap too, keyword _OCCLUSIONMAP, _OcclusionStrength 1",
    "channel_order": "channels are packed in another order: R metallic, G AO, B detail, A smoothness",
    "value_differs": "the values arrive changed: check compression, Max Size and that it is the right file",
    "light_formula": "the frame is not plain URP Lit: tone mapping, exposure, fog, shadows or another shader is on",
    "light_asset": "follows from the material faults above; if there are none, look at the difference picture"}


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def angle(a, b):
    # atan2 form: exact for small angles, arccos of a dot product is not
    a, b = unit(a), unit(b)
    return np.degrees(2 * np.arctan2(np.linalg.norm(a - b, axis=-1), np.linalg.norm(a + b, axis=-1)))


def inner(reg, n=2):
    """Pixels whose neighbours within n belong to the same region: texture filtering across an edge is not judged."""
    ok = np.isfinite(reg)
    for dy in range(-n, n + 1):
        for dx in range(-n, n + 1):
            ok &= np.roll(reg, (dy, dx), (0, 1)) == reg
    ok[:n], ok[-n:], ok[:, :n], ok[:, -n:] = False, False, False, False
    return ok


# ---------- URP Lit, BRDF.hlsl and GlobalIllumination.hlsl of URP 17 ----------
def urp(alb, msk, n, v, li, p):
    """Radiance of URP Lit for the values of both programs; p = positions, needed by point and spot lights."""
    met, ao, smo = (msk[..., i:i + 1] for i in range(3))
    a = np.maximum((1 - smo) ** 2, .0078125)
    diff, spec = alb * .96 * (1 - met), .04 * (1 - met) + alb * met
    out = 0
    if li["intensity"] > 0:
        l, fall = -unit(np.array(li["dir"], float)), 1
        if li.get("type", "sun") != "sun":
            l = np.array(li["pos"], float) - p
            q = (l * l).sum(-1, keepdims=True)
            l, fall = unit(l), np.clip(1 - (q / li["range"] ** 2) ** 2, 0, 1) ** 2 / q
        h = unit(l + v)
        nh, lh, nl = (np.clip((x * y).sum(-1, keepdims=True), 0, 1) for x, y in ((n, h), (l, h), (n, l)))
        d = nh * nh * (a * a - 1) + 1.00001
        out = (diff + spec * a * a / (d * d * np.maximum(.1, lh * lh) * (a * 4 + 2))) * li["intensity"] * fall * nl
    if li["ambient"] > 0:
        f = (1 - np.clip((n * v).sum(-1, keepdims=True), 0, 1)) ** 4
        out = out + li["ambient"] * ao * (diff + (spec * (1 - f) + np.clip(smo + .04 + .96 * met, 0, 1) * f) / (a * a + 1))
    return out


# ---------- causes ----------
def best(tests, limit):
    """Name of the hypothesis that explains the data: smallest residual, if below the limit."""
    k = min(tests, key=tests.get)
    return k if tests[k] < limit else None


def why_normal(u, b, err):
    """Split a normal error into vertex normal, mirror sign, tangent and map value; u, b = dicts of (n,3) arrays in Blender axes."""
    if "vnr" not in u or "tan" not in u:
        return "normal_map_differs"
    ev, et = angle(u["vnr"], b["vnr"]).mean(), angle(u["tan"], b["tan"]).mean()
    if ev > max(.3, .3 * err):
        return "vertex_normals"
    if (np.sign(u["sgn"][:, 0]) != np.sign(b["sgn"][:, 0])).mean() > .5:
        return "mirror_sign"

    def local(d):
        t = unit(d["tan"] - d["vnr"] * (d["tan"] * d["vnr"]).sum(1, keepdims=True))
        return np.stack([(d["nrm"] * t).sum(1), (d["nrm"] * np.cross(d["vnr"], t) * d["sgn"][:, :1]).sum(1), (d["nrm"] * d["vnr"]).sum(1)], 1)
    p, q = local(u), local(b)

    def near(x):
        return float(angle(p, x).mean())
    xy = q[:, :2]
    s = px.lin(np.clip(q * .5 + .5, 0, 1)) * 2 - 1  # engines rebuild Z from X and Y (BC5, DXT5nm) or read all three (mobile)
    k = float((p[:, :2] * xy).sum() / max((xy * xy).sum(), 1e-9))
    hyp = {"green_flipped": near(q * [1, -1, 1]), "red_flipped": near(q * [-1, 1, 1]),
           "normal_srgb": min(near(s), near(np.c_[s[:, :2], np.sqrt(np.clip(1 - (s[:, :2] ** 2).sum(1), 0, 1))]))}
    if angle(q, np.array([0, 0, 1.0])).mean() > .3:
        hyp["normal_map_off"] = near(np.array([[0, 0, 1.0]]))
        if abs(k - 1) > .05:
            hyp["bump_scale"] = near(np.c_[k * xy, q[:, 2]])
    hit = best(hyp, max(.35 * near(q), .05))
    if hit and near(q) > .5 * err:
        return hit
    return "tangents" if et > max(.3, .3 * err) else "normal_map_differs"


def why_albedo(u, b):
    k = float((u * b).sum() / max((b * b).sum(), 1e-9))
    e = np.abs(u - b).mean()
    return best({"albedo_linear": np.abs(u - px.srgb(b)).mean(), "albedo_double": np.abs(u - px.lin(b)).mean(),
                 "albedo_tint": np.abs(u - b * k).mean()}, .35 * e) or "value_differs"


def why_mask(q, u, b):
    """q = column (0 metallic, 1 AO, 2 smoothness)."""
    x, y = u[:, q], b[:, q]
    e = np.abs(x - y).mean()
    if q == 2:
        h = {"smoothness_inverted": np.abs(x - 1 + y).mean(), "smoothness_halved": np.abs(x - y * (x @ y) / max(y @ y, 1e-9)).mean()}
        if y.std() > .02:
            h["smoothness_constant"] = x.std() * .5
    else:
        h = {"mask_srgb": np.abs(x - px.lin(y)).mean()}
        if q == 1:
            h["ao_off"] = np.abs(x - 1).mean()
        others = {i: np.abs(x - (b[:, i] if i < 3 else 1 - b[:, 2])).mean() for i in range(4) if i != q}
        h["channel_order"] = min(others.values())
    return best(h, .35 * e) or "value_differs"


# ---------- one case ----------
class Bag:
    """Values per region, added camera by camera."""

    def __init__(self):
        self.d = {}

    def add(self, ids, v):
        for i in np.unique(ids):
            self.d.setdefault(int(i), []).append(v[ids == i])

    def stat(self, names):
        a = {k: np.concatenate(v) for k, v in self.d.items()}
        if not a:
            return None
        v = np.concatenate(list(a.values()))
        big = {k: float(x.mean()) for k, x in a.items() if len(x) >= MIN_PX} or {k: float(x.mean()) for k, x in a.items()}
        w = max(big, key=big.get)
        return dict(mean=round(float(v.mean()), 4), p95=round(float(np.percentile(v, 95)), 4), max=round(float(v.max()), 4), px=len(v),
                    worst=[names.get(w, str(w)), round(big[w], 4)], worst_id=w)


def judge(work, job, case, uni):
    A, size = np.array(job["axis"], float).reshape(3, 3), job["size"]
    names, L = {r["id"]: r["name"] for r in job["regions"]}, {li["name"]: li for li in job["lights"]}
    ref, out = os.path.join(work, "blender", case["ref"]), os.path.join(work, "unity", case["name"])
    rep = dict(name=case["name"], fails=[])

    def fail(code, value=None, limit=None, where=""):
        rep["fails"].append(dict(code=code, value=value, limit=limit, region=where, fix=FIX[code]))
    if uni.get("error"):
        rep["error"] = uni["error"]
        if "sees nothing" not in uni["error"]:
            return rep, None
    dims, got = np.array(job["dims"], float), np.array(uni["boundsMax"]) - np.array(uni["boundsMin"]) if uni.get("boundsMax") else None
    if got is not None:
        k = float(np.linalg.norm(got) / np.linalg.norm(dims))
        rep["scale"] = round(k, 4)
        if abs(k - 1) > .002:
            fail("scale", round(k, 4), 1)
        elif np.abs(got - np.abs(A) @ dims).max() > .01 * size:
            fail("axes", got.round(4).tolist(), (np.abs(A) @ dims).round(4).tolist())
    if uni.get("error"):
        if not rep["fails"]:
            fail("nothing_shown")
        return rep, None

    def load(d, cam, v, turn=False):
        f = os.path.join(d, f"{cam}.{v}.npy")
        a = np.load(f).astype(float) if os.path.isfile(f) else None
        return a if a is None or not turn else a @ A  # rows of A are the Unity axes, so v_unity @ A = v_blender
    bags, keep, seen, total = {}, [], 0, 0
    for c in job["cameras"]:
        cam = c["name"]
        reg = load(ref, cam, "reg")[..., 0]
        pb, pu = load(ref, cam, "pos"), load(out, cam, "pos", True)
        ok = inner(reg)
        total += ok.sum()
        near = ok & (np.linalg.norm(np.nan_to_num(pu, nan=1e9) - pb, axis=2) < .0015 * size)
        seen += near.sum()
        if not near.any():
            continue
        ids = reg[near].astype(int)
        B, U = {}, {}
        for v in ("nrm", "nrc", "vnr", "tan", "sgn", "alb", "msk"):
            b, u = load(ref, cam, v), load(out, cam, v, v in ("nrm", "vnr", "tan"))
            if b is not None:
                B[v] = b[near]
            if u is not None:
                U[v] = u[near]
        P = pb[near]
        view = unit(np.array(c["pos"]) - P) if not c["ortho"] else np.tile(-unit(np.array(c["fwd"], float)), (len(P), 1))
        if "nrm" in U:
            bags.setdefault("normal", Bag()).add(ids, angle(U["nrm"], B["nrm"]))
        if "nrc" in B:
            bags.setdefault("cycles_node", Bag()).add(ids, angle(B["nrc"], B["nrm"]))
        if "alb" in U and "alb" in B:
            bags.setdefault("albedo", Bag()).add(ids, np.abs(px.srgb(np.clip(U["alb"], 0, None)) - px.srgb(np.clip(B["alb"], 0, None))).max(1))
            bags.setdefault("de2000", Bag()).add(ids, px.de2000(px.lab(U["alb"]), px.lab(B["alb"])))
        if "msk" in U and "msk" in B:
            for i, q in enumerate(("metallic", "ao", "smoothness")):
                bags.setdefault(q, Bag()).add(ids, np.abs(U["msk"][:, i] - B["msk"][:, i]))
        lit = {}
        for name, li in L.items():
            fu, fb = load(out, cam, "lit_" + name), load(ref, cam, "lit_" + name)
            if fu is None or not {"alb", "msk", "nrm"} <= set(U):
                continue
            su = urp(U["alb"], U["msk"], unit(U["nrm"]), view, li, P)
            sb = urp(B["alb"], B["msk"], unit(B["nrm"]), view, li, P) if {"alb", "msk"} <= set(B) else None
            lit[name] = dict(unity=fu[near], formula=su, asset=sb, blender=None if fb is None else fb[near])
        keep.append(dict(cam=cam, ids=ids, B=B, U=U, lit=lit, near=near))
    rep["coverage"] = round(float(seen / max(total, 1)), 4)
    if rep["coverage"] < LIMIT["coverage"] and not rep["fails"]:
        fail("position", rep["coverage"], LIMIT["coverage"])
    if not keep:
        return rep, None
    for q, b in bags.items():
        rep[q] = b.stat(names)

    def pool(side, v, rid=None):
        a = [k[side][v] if rid is None else k[side][v][k["ids"] == rid] for k in keep if v in k[side]]
        return np.concatenate(a) if a else None
    for q in ("normal", "albedo", "metallic", "ao", "smoothness"):
        s = rep.get(q)
        if not s or max(s["mean"], s["worst"][1]) <= LIMIT[q]:
            continue
        rid = s["worst_id"]  # the cause is read where it is worst: one mirrored island drowns in the sum
        if q == "normal":
            u, b = ({v: pool(x, v, rid) for v in ("nrm", "vnr", "tan", "sgn") if pool(x, v, rid) is not None} for x in "UB")
            code = why_normal(u, b, s["worst"][1])
        elif q == "albedo":
            code = why_albedo(pool("U", "alb"), pool("B", "alb"))
        else:
            code = why_mask(("metallic", "ao", "smoothness").index(q), pool("U", "msk"), pool("B", "msk"))
        if code not in [f["code"] for f in rep["fails"]] or code == "value_differs":
            fail(code, s["worst"][1], LIMIT[q], f"{q}: {s['worst'][0]}")
    rep["light"] = {}
    for name in L:
        acc = {}
        for k in keep:
            d = k["lit"].get(name)
            if not d:
                continue
            for i in np.unique(k["ids"]):
                m = k["ids"] == i
                a = acc.setdefault(int(i), np.zeros(6))
                u = d["unity"][m]
                a += [m.sum(), u.sum(), np.abs(d["formula"][m] - u).sum(), np.abs(d["asset"][m] - u).sum() if d["asset"] is not None else 0,
                      d["blender"][m].sum() if d["blender"] is not None else 0, np.abs(d["blender"][m] - u).sum() if d["blender"] is not None else 0]
        if not acc:
            continue
        t = sum(acc.values())
        bright = {i: a for i, a in acc.items() if a[0] >= MIN_PX and a[1] / a[0] / 3 > .01}
        w = max(bright, key=lambda i: bright[i][3] / bright[i][1]) if bright else None
        rep["light"][name] = dict(formula=round(t[2] / t[1], 4), asset=round(t[3] / t[1], 4), total=round(t[5] / max(t[4], 1e-9), 4),
                                  unity_to_blender=round(t[1] / max(t[4], 1e-9), 4), worst=[names[w], round(bright[w][3] / bright[w][1], 4)] if w else None,
                                  by_region={names[i]: round(a[1] / max(a[4], 1e-9), 3) for i, a in bright.items()})
        if t[2] / t[1] > LIMIT["formula"]:
            fail("light_formula", round(t[2] / t[1], 4), LIMIT["formula"], name)
        if t[3] / t[1] > LIMIT["light"]:
            fail("light_asset", round(t[3] / t[1], 4), LIMIT["light"], name)
    if not rep["light"]:
        del rep["light"]
    return rep, keep


def highlights(job, keep):
    """Half width at half height of the highlight on the rollers of the known-answer asset, degrees between normal and half vector."""
    names, li = {r["id"]: r["name"] for r in job["regions"]}, next((x for x in job["lights"] if x["name"] == "top"), None)
    c = next((x for x in job["cameras"] if x["ortho"]), None)
    k = next((x for x in keep if c and x["cam"] == c["name"]), None)
    if not k or not li or "top" not in k["lit"]:
        return None
    l, v = -unit(np.array(li["dir"], float)), -unit(np.array(c["fwd"], float))
    th = angle(k["B"]["nrm"], unit(l + v)[None])
    nl = np.clip((unit(k["B"]["nrm"]) * l).sum(1), 1e-3, 1)
    out = {}
    for i, n in names.items():
        m = (k["ids"] == i) & (nl > .15)
        if not n.startswith("roll") or n.endswith("cap") or m.sum() < MIN_PX:
            continue
        w = []
        for side in ("unity", "blender"):
            y = px.luma(np.clip(k["lit"]["top"][side][m], 0, None)) / nl[m]
            edges = np.arange(0, 62, 1.0)
            idx = np.digitize(th[m], edges)
            t = np.array([edges[j - 1] + .5 for j in np.unique(idx)])
            p = np.array([np.median(y[idx == j]) for j in np.unique(idx)])
            p = p - p[t > 50].mean() if (t > 50).any() else p
            below = np.nonzero(p < p[0] / 2)[0]
            j = below[0] if len(below) else 0
            w.append(float(t[j - 1] + (p[j - 1] - p[0] / 2) / (p[j - 1] - p[j]) * (t[j] - t[j - 1])) if j else None)
        out[n] = dict(unity=w[0] and round(w[0], 1), blender=w[1] and round(w[1], 1))
    return out


def picture(work, job, case, path):
    """Rows = cameras: Blender lit, Unity lit, difference x4, normal error."""
    A = np.array(job["axis"], float).reshape(3, 3)
    ref, out = os.path.join(work, "blender", case["ref"]), os.path.join(work, "unity", case["name"])
    tiles, labels, light = [], [], job["lights"][0]["name"]
    for c in job["cameras"]:
        f = {(s, v): os.path.join(d, f"{c['name']}.{v}.npy") for s, d in (("b", ref), ("u", out)) for v in ("nrm", "lit_" + light)}
        if not all(map(os.path.isfile, f.values())):
            continue
        g = {k: np.load(p).astype(float) for k, p in f.items()}
        lb, lu = (np.nan_to_num(g[s, "lit_" + light], nan=.05) for s in "bu")
        err = np.nan_to_num(angle(g["u", "nrm"] @ A, g["b", "nrm"]), nan=0)
        for name, im in (("Blender Cycles", px.srgb(np.clip(lb, 0, 1))), ("Unity URP", px.srgb(np.clip(lu, 0, 1))),
                         ("light difference x4", np.clip(np.abs(px.srgb(np.clip(lb, 0, 1)) - px.srgb(np.clip(lu, 0, 1))) * 4, 0, 1)),
                         ("normal error 0..5 deg", px.heat(err, 0, 5))):
            h = int(480 * im.shape[0] / im.shape[1])
            tiles.append(px.resize(im, h, 480))
            labels.append(f"{c['name']}: {name}")
    if tiles:
        px.save(path, px.sheet(tiles, 4, labels, scale=2))
        return path


def run(work, **_):
    work = os.path.abspath(work)
    with open(os.path.join(work, "parity.json"), encoding="utf-8") as f:
        job = json.load(f)
    with open(os.path.join(work, "unity.json"), encoding="utf-8") as f:
        uni = json.load(f)
    found = {c["name"]: c for c in uni["cases"]}
    if "setup" in found:
        raise RuntimeError("Unity: " + found["setup"]["error"])
    rows, sheet = [], None
    for case in job["cases"]:
        u = found.get(case["name"])
        if u is None:
            raise RuntimeError(f"Unity did not reach case {case['name']}: see unity.log")
        rep, keep = judge(work, job, case, u)
        rep.update(ok=not rep["fails"] and "error" not in rep, verts=u.get("vertices"), tris=u.get("triangles"),
                   textures=[f"{t['file']} {t['format']} {t['width']}x{t['height']}{' linear' if t['linear'] else ' sRGB'}" for t in u.get("textures", [])],
                   importer=[f"{x['asset'].split('/')[-1]}: {x['property']} is {x['found']}, expected {x['expected']}" for x in u.get("findings", [])])
        if case.get("expect"):  # known-answer job: the verdict is whether the check gave the right answer
            want = set(case["expect"].split()) - {"pass"}
            rep["expected"] = want <= {f["code"] for f in rep["fails"]} and (bool(want) or rep["ok"])
        if keep and "light" in rep and sheet is None:
            sheet = picture(work, job, case, os.path.join(work, "sheet.png"))
            rep["highlight_deg"] = highlights(job, keep)
        rows.append(rep)
    test = job.get("asset", {}).get("kind") == "test"  # there a case without "expect" is a measurement: it only has to give a result
    ok = all(r["expected"] if "expected" in r else r["ok"] or test and ("error" not in r or bool(r["fails"])) for r in rows)
    out = dict(ok=ok, unity=uni["unity"], urp=uni["urp"], blender=job["blender"], limits=LIMIT, sheet=sheet, cases=rows)
    with open(os.path.join(work, "report.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, default=float)
    return dict(ok=ok, report=os.path.join(work, "report.json"), sheet=sheet, cases=[
        dict(name=r["name"], ok=r["ok"], **({"error": r["error"]} if "error" in r else {}), **({"as_expected": r["expected"]} if "expected" in r else {}),
             **{q: [r[q]["mean"], r[q]["max"]] for q in ("normal", "albedo", "smoothness") if r.get(q)},
             fails=[f"{f['code']} ({f['region']} {f['value']}, limit {f['limit']}): {f['fix']}" for f in r["fails"]]) for r in rows])


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[-1].startswith("-"):
        sys.exit(__doc__)
    try:
        res = run(sys.argv[-1])
    except (OSError, RuntimeError, KeyError) as e:
        res = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    print("@@JSON@@" + json.dumps(res, separators=(",", ":"), default=float))
    sys.exit(2 if "error" in res else 0 if res["ok"] else 1)
