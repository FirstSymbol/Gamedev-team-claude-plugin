"""Grade answers to the reference exam: every reading against the hidden key and against the best constant guess (numpy only).

  python grade.py --key KEY.json --answers A.json [B.json ..] [--out report.json] [--per-region] [--only-pictures p09 p10 ..]
  python grade.py --selftest

"Best constant" is the strongest possible lazy answer: the single value that minimises the error on this very key (it has seen the
key, so beating it is not free). A missing answer is scored as that constant. Gain = 1 - error / constant error; the interval is a
90 % bootstrap over pictures (regions of one picture are not independent). The grader shares no code with the tools under test.
"""
import argparse
import json
import math
import sys

import numpy as np

CLASSES = ("bare_metal", "painted_or_coated", "plastic", "rubber", "wood", "ceramic", "stone_or_concrete", "rust", "leather_or_fabric")
CAP = 2.0                                       # detail size: a missed detail or a ratio beyond x4 costs two octaves


# ---------------------------------------------------------------- colour (own code on purpose)
def srgb_to_lab(rgb255):
    c = np.asarray(rgb255, float) / 255
    c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    xyz = c @ np.array([[.4124564, .3575761, .1804375], [.2126729, .7151522, .0721750], [.0193339, .1191920, .9503041]]).T
    t = xyz / np.array([.95047, 1.0, 1.08883])
    f = np.where(t > (6 / 29) ** 3, np.cbrt(t), t / (3 * (6 / 29) ** 2) + 4 / 29)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def ciede2000(a, b):
    """Scalar CIEDE2000 after Sharma, Wu, Dalal 2005."""
    L1, a1, b1 = map(float, a)
    L2, a2, b2 = map(float, b)
    cb = (math.hypot(a1, b1) + math.hypot(a2, b2)) / 2
    g = .5 * (1 - math.sqrt(cb ** 7 / (cb ** 7 + 25 ** 7)))
    p1, p2 = (1 + g) * a1, (1 + g) * a2
    c1, c2 = math.hypot(p1, b1), math.hypot(p2, b2)
    h1 = math.degrees(math.atan2(b1, p1)) % 360 if c1 else 0.0
    h2 = math.degrees(math.atan2(b2, p2)) % 360 if c2 else 0.0
    dL, dC = L2 - L1, c2 - c1
    if c1 * c2 == 0:
        dh, hm = 0.0, h1 + h2
    else:
        dh = h2 - h1
        dh += 360 if dh < -180 else -360 if dh > 180 else 0
        hm = (h1 + h2) / 2 if abs(h1 - h2) <= 180 else (h1 + h2 + 360) / 2 if h1 + h2 < 360 else (h1 + h2 - 360) / 2
    dH = 2 * math.sqrt(c1 * c2) * math.sin(math.radians(dh / 2))
    Lm, Cm = (L1 + L2) / 2, (c1 + c2) / 2
    T = 1 - .17 * math.cos(math.radians(hm - 30)) + .24 * math.cos(math.radians(2 * hm)) + .32 * math.cos(math.radians(3 * hm + 6)) - .20 * math.cos(math.radians(4 * hm - 63))
    sl = 1 + .015 * (Lm - 50) ** 2 / math.sqrt(20 + (Lm - 50) ** 2)
    sc, sh = 1 + .045 * Cm, 1 + .015 * Cm * T
    rt = -2 * math.sqrt(Cm ** 7 / (Cm ** 7 + 25 ** 7)) * math.sin(math.radians(60 * math.exp(-((hm - 275) / 25) ** 2)))
    return math.sqrt(max((dL / sl) ** 2 + (dC / sc) ** 2 + (dH / sh) ** 2 + rt * dC / sc * dH / sh, 0))


# ---------------------------------------------------------------- light
def vec(az, el):
    a, e = math.radians(az), math.radians(el)
    return np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])


def angle(u, v):
    return math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(u, v))))))


def wrap(d):
    return abs((d + 180) % 360 - 180)


# ---------------------------------------------------------------- one metric = per item (picture, error or None if missing, constant error)
def best_scalar(vals, err):
    """Best constant for a list of key values: tries the values themselves and a grid between them."""
    v = np.asarray(vals, float)
    cand = np.unique(np.r_[v, np.linspace(v.min(), v.max(), 200)])
    cost = [np.mean([err(c, k) for k in v]) for c in cand]
    return float(cand[int(np.argmin(cost))])


def summarise(items, seed=0, share=False):
    """items: list of (picture, error or None, constant error). share=True: errors are 0/1 misses, report accuracies."""
    if not items:
        return None
    e = np.array([c if x is None else x for _, x, c in items], float)
    c = np.array([c for _, _, c in items], float)
    pics = np.array([p for p, _, _ in items])
    ids = np.unique(pics)
    r = np.random.default_rng(seed)
    gains = []
    for _ in range(2000):
        pick = np.concatenate([np.where(pics == p)[0] for p in r.choice(ids, len(ids))])
        if c[pick].mean() > 0:
            gains.append(1 - e[pick].mean() / c[pick].mean())
    out = dict(n=len(items), answered=sum(x is not None for _, x, _ in items))
    if share:
        out.update(accuracy=round(1 - e.mean(), 3), constant_accuracy=round(1 - c.mean(), 3))
    else:
        out.update(mean=round(e.mean(), 3), median=round(float(np.median(e)), 3), constant_mean=round(c.mean(), 3), constant_median=round(float(np.median(c)), 3))
    if c.mean() > 0:
        out.update(gain=round(1 - e.mean() / c.mean(), 3), gain_90=[round(float(np.quantile(gains, q)), 2) for q in (.05, .95)])
    return out


def num(x, lo=-1e9, hi=1e9):
    return float(min(max(x, lo), hi)) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def grade(key, ans, only=None):
    """key: the key file content; ans: {"answers": {...}}. Returns {metric: summary} and a per-region table."""
    A = ans.get("answers", ans)
    pics = {p: k for p, k in key["pictures"].items() if only is None or p in only}
    regs = [(p, n, k["regions"][n], ((A.get(p) or {}).get("regions") or {}).get(n) or {}, k) for p, k in pics.items() for n in sorted(k["regions"])]
    if not regs:
        raise SystemExit("no regions in the key")
    rows = [dict(picture=p, region=n, key_class=k["material_class"], readable=k["roughness_readable"], neutral=kp["neutral"]) for p, n, k, a, kp in regs]
    out = {}

    # roughness
    const = best_scalar([k["roughness"] for _, _, k, _, _ in regs], lambda c, v: abs(c - v))
    it = []
    for row, (p, n, k, a, _) in zip(rows, regs):
        x = num(a.get("roughness"), 0, 1)
        it.append((p, None if x is None else abs(x - k["roughness"]), abs(const - k["roughness"])))
        row.update(rough_key=k["roughness"], rough=x)
    out["roughness"] = dict(summarise(it), constant=round(const, 3))
    out["roughness_readable"] = summarise([i for i, (_, _, k, _, _) in zip(it, regs) if k["roughness_readable"]])
    out["roughness_unreadable"] = summarise([i for i, (_, _, k, _, _) in zip(it, regs) if not k["roughness_readable"]])

    # albedo
    labs = np.array([srgb_to_lab(k["base_color_srgb"]) for _, _, k, _, _ in regs])
    cand = [srgb_to_lab([r, g, b]) for r in range(20, 256, 26) for g in range(20, 256, 26) for b in range(20, 256, 26)] + list(labs)
    near = sorted(cand, key=lambda c: float(np.linalg.norm(labs - c, axis=1).mean()))[:60]
    cost = [np.mean([ciede2000(c, q) for q in labs]) for c in near]
    cbest = near[int(np.argmin(cost))]
    it = []
    for row, lab, (p, n, k, a, _) in zip(rows, labs, regs):
        v = a.get("base_color_srgb")
        ok = isinstance(v, (list, tuple)) and len(v) == 3 and all(num(c) is not None for c in v)
        e = ciede2000(srgb_to_lab([num(c, 0, 255) for c in v]), lab) if ok else None
        it.append((p, e, ciede2000(cbest, lab)))
        row.update(color_key=k["base_color_srgb"], color=v if ok else None, dE=None if e is None else round(e, 1))
    out["albedo_dE"] = summarise(it)
    out["albedo_dE_with_neutral"] = summarise([i for i, q in zip(it, regs) if q[4]["neutral"]])
    out["albedo_dE_without_neutral"] = summarise([i for i, q in zip(it, regs) if not q[4]["neutral"]])

    # metal and class
    ms = [k["metallic"] for _, _, k, _, _ in regs]
    maj = int(np.mean(ms) > .5)
    it, sure = [], []
    for row, (p, n, k, a, _) in zip(rows, regs):
        x = num(a.get("metallic"), 0, 1)
        x = None if x is None else int(x >= .5)
        e = None if x is None else float(x != k["metallic"])
        it.append((p, e, float(maj != k["metallic"])))
        if e is not None and a.get("metallic_confident") is True:
            sure.append((p, e, float(maj != k["metallic"])))
        row.update(metal_key=k["metallic"], metal=x, metal_sure=a.get("metallic_confident"))
    out["metallic"] = summarise(it, share=True)
    got = [(k["metallic"], num(a.get("metallic"), 0, 1)) for _, _, k, a, _ in regs]
    rec = [np.mean([(maj if x is None else x >= .5) == m for m, x in got if m == c]) for c in (0, 1) if any(m == c for m, _ in got)]
    out["metallic"]["balanced_accuracy"] = round(float(np.mean(rec)), 3)
    out["metallic_when_confident"] = summarise(sure, share=True) or dict(n=0)
    out["metallic_when_confident"]["claimed_share"] = round(len(sure) / len(regs), 3)
    cl = [k["material_class"] for _, _, k, _, _ in regs]
    mode = max(sorted(set(cl)), key=cl.count)
    it = []
    for row, (p, n, k, a, _) in zip(rows, regs):
        x = a.get("material_class")
        x = x if x in CLASSES else None
        it.append((p, None if x is None else float(x != k["material_class"]), float(mode != k["material_class"])))
        row.update(cls=x)
    out["material_class"] = summarise(it, share=True)

    # detail size: scored regions with a detail; false alarms on scored regions without one
    has = [q for q in regs if q[2]["detail_scored"] and q[2]["detail_mm"]]
    none = [q for q in regs if q[2]["detail_scored"] and not q[2]["detail_mm"]]
    oct_ = lambda x, k: min(abs(math.log2(x / k)), CAP)
    if has:
        const = 2 ** best_scalar([math.log2(q[2]["detail_mm"]) for q in has], lambda c, v: min(abs(c - v), CAP))
        it, good = [], 0
        for p, n, k, a, _ in has:
            x = num(a.get("detail_mm"), 1e-6)
            e = (CAP if "detail_mm" in a else None) if x is None else oct_(x, k["detail_mm"])
            good += e is not None and e <= math.log2(1.25)
            it.append((p, e, oct_(const, k["detail_mm"])))
        out["detail_log2_ratio"] = dict(summarise(it), constant=round(const, 2), within_25_percent=round(good / len(has), 3),
                                        constant_within_25_percent=round(np.mean([oct_(const, q[2]["detail_mm"]) <= math.log2(1.25) for q in has]), 3))
        out["detail_missed_share"] = round(np.mean([num(a.get("detail_mm")) is None for _, _, _, a, _ in has]), 3)
    if none:
        out["detail_false_alarm_share"] = round(np.mean([num(a.get("detail_mm")) is not None for _, _, _, a, _ in none]), 3)
    for row, (p, n, k, a, _) in zip(rows, regs):
        row.update(mm_key=k["detail_mm"] if k["detail_scored"] else "not scored", mm=a.get("detail_mm"), pattern=k["pattern"])

    # wear
    wr = [q for q in regs if q[2]["wear_share"] is not None]
    if wr:
        const = best_scalar([q[2]["wear_share"] for q in wr], lambda c, v: abs(c - v))
        it = [(p, None if num(a.get("wear_share")) is None else abs(num(a["wear_share"], 0, 1) - k["wear_share"]), abs(const - k["wear_share"])) for p, n, k, a, _ in wr]
        out["wear_share"] = dict(summarise(it), constant=round(const, 3))
        hit = [((num(a.get("wear_share")) or 0) >= .03, k["wear_share"] >= .03) for _, _, k, a, _ in wr]
        out["wear_found"] = dict(worn=sum(k for _, k in hit), found=sum(x and k for x, k in hit), clean=sum(not k for _, k in hit), false_alarms=sum(x and not k for x, k in hit))
    for row, (p, n, k, a, _) in zip(rows, regs):
        row.update(wear_key=k["wear_share"], wear=a.get("wear_share"))

    # light
    L = [(p, k["light"], ((A.get(p) or {}).get("light") or {}), k["light_kind"]) for p, k in pics.items()]
    grid = [(a, e) for a in range(-180, 180, 10) for e in range(0, 86, 5)]
    az_c = min(range(-180, 180, 5), key=lambda c: np.mean([wrap(c - k["azimuth_deg"]) for _, k, _, _ in L]))
    d_c = min(grid, key=lambda g: np.mean([angle(vec(*g), vec(k["azimuth_deg"], k["elevation_deg"])) for _, k, _, _ in L]))
    el_c = best_scalar([k["elevation_deg"] for _, k, _, _ in L], lambda c, v: abs(c - v))
    so_c = best_scalar([math.log2(k["softness_deg"]) for _, k, _, _ in L], lambda c, v: abs(c - v))
    az, el, di, so, lrows = [], [], [], [], []
    for p, k, a, kind in L:
        x, y, s = num(a.get("azimuth_deg")), num(a.get("elevation_deg"), -90, 90), num(a.get("softness_deg"), .05, 180)
        ka, ke, ks = k["azimuth_deg"], k["elevation_deg"], k["softness_deg"]
        az.append((p, None if x is None else wrap(x - ka), wrap(az_c - ka)))
        el.append((p, None if y is None else abs(y - ke), abs(el_c - ke)))
        di.append((p, None if x is None or y is None else angle(vec(x, y), vec(ka, ke)), angle(vec(*d_c), vec(ka, ke))))
        so.append((p, None if s is None else abs(math.log2(s / ks)), abs(so_c - math.log2(ks))))
        lrows.append(dict(picture=p, kind=kind, az_key=ka, az=x, el_key=ke, el=y, soft_key=ks, soft=s))
    out["light_azimuth"], out["light_elevation"], out["light_direction"], out["light_softness_log2"] = map(summarise, (az, el, di, so))
    return out, rows, lrows


HEAD = (("roughness", "roughness, mean abs error", "mean"), ("roughness_readable", "  where the picture shows it", "mean"), ("albedo_dE", "albedo, median dE2000", "median"),
        ("albedo_dE_with_neutral", "  with a grey card", "median"), ("albedo_dE_without_neutral", "  without", "median"), ("metallic", "metal yes/no, accuracy", "accuracy"),
        ("metallic_when_confident", "  where sure", "accuracy"), ("material_class", "material class, accuracy", "accuracy"), ("detail_log2_ratio", "detail size, octaves off (cap 2)", "mean"),
        ("wear_share", "wear share, mean abs error", "mean"), ("light_azimuth", "light azimuth, median deg", "median"), ("light_direction", "light direction, median deg", "median"),
        ("light_softness_log2", "light softness, octaves off", "median"))


def table(reports):
    """Markdown table: metric x answer file, with the constant guess first."""
    names = list(reports)
    out = ["| reading | n | best constant | " + " | ".join(names) + " |", "|---" * (3 + len(names)) + "|"]
    for k, label, f in HEAD:
        first = next((reports[n].get(k) for n in names if reports[n].get(k) and reports[n][k].get("n")), None)
        if not first:
            continue
        cells = []
        for n in names:
            m = reports[n].get(k) or {}
            v = m.get(f)
            g = m.get("gain")
            cells.append("-" if v is None else f"{v:g}" + (f" ({100 * g:+.0f} %)" if g is not None and f != "accuracy" else f" (n {m['n']})" if k == "metallic_when_confident" else ""))
        out.append(f"| {label} | {first['n']} | {first.get('constant_' + f, '-')} | " + " | ".join(cells) + " |")
    return "\n".join(out)


# ---------------------------------------------------------------- selftest: known answers and seeded faults
def selftest():
    pairs = [((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425), ((50, 0, 0), (50, -1, 2), 2.3669), ((50, 2.5, 0), (73, 25, -18), 27.1492),
             ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644), ((22.7233, 20.0904, -46.6940), (23.0331, 14.9730, -42.5619), 2.0373)]
    for a, b, e in pairs:
        assert abs(ciede2000(a, b) - e) < 1e-4, (a, b, ciede2000(a, b), e)
    r = np.random.default_rng(0)
    key = {"pictures": {}}
    for i in range(12):
        key["pictures"][f"p{i:02d}"] = dict(neutral=bool(i % 2), light_kind="sun", light=dict(azimuth_deg=float(r.uniform(-180, 180)), elevation_deg=float(r.uniform(10, 70)), softness_deg=float(r.uniform(1, 50))), regions={
            n: dict(material_class=CLASSES[int(r.integers(9))], metallic=int(r.integers(2)), roughness=float(r.uniform(.05, .95)), base_color_srgb=[int(v) for v in r.integers(20, 240, 3)],
                    detail_mm=float(r.uniform(2, 20)) if r.random() < .6 else None, detail_scored=True, pattern="x", wear_share=float(max(r.uniform(-.2, .3), 0)), roughness_readable=bool(r.integers(2))) for n in "ABC"})
    copy = lambda: {"answers": {p: dict(light=dict(k["light"]), regions={n: {f: v for f, v in q.items()} | {"metallic_confident": True} for n, q in k["regions"].items()}) for p, k in key["pictures"].items()}}
    m, _, _ = grade(key, copy())
    assert m["roughness"]["mean"] == 0 and m["albedo_dE"]["mean"] < 1e-6 and m["metallic"]["accuracy"] == 1 and m["light_direction"]["mean"] < 1e-4 and m["detail_false_alarm_share"] == 0, m
    m, _, _ = grade(key, {"answers": {}})
    assert abs(m["roughness"]["gain"]) < 1e-9 and m["roughness"]["answered"] == 0 and abs(m["albedo_dE"]["gain"]) < 1e-9 and abs(m["light_azimuth"]["gain"]) < 1e-9, m

    def fault(edit):
        a = copy()
        for p in a["answers"].values():
            edit(p)
        return grade(key, a)[0]

    def reg(f):
        return lambda p: [f(q) for q in p["regions"].values()]
    assert abs(fault(reg(lambda q: q.update(roughness=q["roughness"] + .1 if q["roughness"] < .5 else q["roughness"] - .1)))["roughness"]["mean"] - .1) < 1e-3
    assert fault(reg(lambda q: q.update(base_color_srgb=q["base_color_srgb"][::-1])))["albedo_dE"]["median"] > 8
    assert fault(reg(lambda q: q.update(metallic=1 - q["metallic"])))["metallic"]["accuracy"] == 0
    d = fault(reg(lambda q: q.update(detail_mm=q["detail_mm"] and q["detail_mm"] * 2)))
    assert abs(d["detail_log2_ratio"]["mean"] - 1) < 1e-3 and d["detail_log2_ratio"]["within_25_percent"] == 0
    d = fault(reg(lambda q: q.update(detail_mm=None if q["detail_mm"] else 5.0)))
    assert d["detail_log2_ratio"]["mean"] == CAP and d["detail_false_alarm_share"] == 1 and d["detail_missed_share"] == 1
    assert abs(fault(lambda p: p["light"].update(azimuth_deg=p["light"]["azimuth_deg"] + 350))["light_azimuth"]["mean"] - 10) < 1e-3
    assert fault(lambda p: p["light"].update(azimuth_deg=-p["light"]["azimuth_deg"]))["light_azimuth"]["median"] > 25
    d = fault(reg(lambda q: q.update(roughness="shiny", base_color_srgb=[1, 2], metallic=None, material_class="glass")))
    assert d["roughness"]["answered"] == d["albedo_dE"]["answered"] == d["metallic"]["answered"] == d["material_class"]["answered"] == 0
    print("PASS grade selftest")


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--key")
    p.add_argument("--answers", nargs="*", default=[], help="answer files; name=path sets the column name")
    p.add_argument("--only-pictures", nargs="*")
    p.add_argument("--out", help="write the full report as JSON")
    p.add_argument("--per-region", action="store_true")
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.selftest:
        return selftest()
    if not a.key or not a.answers:
        p.error("give --key and --answers (or --selftest)")
    key = json.load(open(a.key, encoding="utf-8"))
    full, reps = {}, {}
    for s in a.answers:
        name, path = s.split("=", 1) if "=" in s else (s.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0], s)
        m, rows, lrows = grade(key, json.load(open(path, encoding="utf-8")), a.only_pictures)
        reps[name], full[name] = m, dict(metrics=m, regions=rows, lights=lrows)
        if a.per_region:
            for r in rows:
                print(name, " ".join(f"{k}={v}" for k, v in r.items()))
            for r in lrows:
                print(name, "light", " ".join(f"{k}={v}" for k, v in r.items()))
    print(table(reps))
    if a.out:
        json.dump(full, open(a.out, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    sys.exit(main())
