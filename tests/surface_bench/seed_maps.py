"""Exam for pbr_check.py: clean CC0 sets must pass, seeded faults must be named. Host Python, numpy only.

  python seed_maps.py --textures DIR [--bake T_x_bake.json --set out/T_x] [--part 0/2]
Every folder below DIR holds scan.json from cc0_fetch.py. The seeds are made here from the clean arrays, so the key is known.
"""
import argparse
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
import _pix as px  # noqa: E402
import pbr_check as C  # noqa: E402

F = np.float32


def half(a):
    a = a[:a.shape[0] // 2 * 2, :a.shape[1] // 2 * 2]                    # a few published scans are 1026 px wide
    return a.reshape(a.shape[0] // 2, 2, a.shape[1] // 2, 2, -1).mean((1, 3)).astype(F)


def read(d):
    j = json.load(open(os.path.join(d, "scan.json"), encoding="utf-8"))

    def one(k):
        f = (j.get(k) or "").split("::")[0]
        a = px.load(os.path.join(d, f))[..., :3] if f else None
        while a is not None and max(a.shape[:2]) > 520:
            a = half(a)
            if k == "normal":                                            # averaging shortens normals
                n = a * 2 - 1
                a = n / np.maximum(np.linalg.norm(n, axis=-1), 1e-6)[..., None] * 0.5 + 0.5
        return a
    return {"basecolor": one("color"), "arm": one("arm" if "arm" in j else "rough"), "normal": one("normal")}, j


def seeds(m):
    c, a, n = m["basecolor"], m["arm"], m["normal"]
    lin = px.lin(c).astype(F)
    L = px.luma(lin)

    def col(x):
        return px.srgb(np.clip(x, 0, 1)).astype(F)

    def arm(r=None, k=None):
        b = a.copy()
        if r is not None:
            b[..., 1] = r
        if k is not None:
            b[..., 2] = k
        return b
    yield "too_dark", {**m, "basecolor": col(lin * 0.008 / max(np.median(L), 1e-4))}
    yield "too_bright", {**m, "basecolor": col(lin * 0.99 / max(np.percentile(L, 97), 1e-4))}
    yield "half_metal", {**m, "arm": arm(k=0.5)}
    yield "flat_rough", {**m, "arm": arm(r=0.5)}
    yield "rough_is_a_copy", {**m, "arm": arm(r=1 - 0.6 * np.log2(np.maximum(L, 1e-3) / 1e-3) / 10)}
    yield "srgb_normal", {**m, "normal": px.srgb(n).astype(F)}
    k = n * 2 - 1
    yield "normal_length", {**m, "normal": np.clip((k * 0.72) * 0.5 + 0.5, 0, 1)}
    yield "orm_in_maskmap", {"basecolor": c, "normal": n, "maskmap": np.concatenate([a, np.ones(a.shape[:2] + (1,), F)], 2)}
    yield "no_smoothness", {"basecolor": c, "normal": n, "maskmap": np.stack([a[..., 2], a[..., 0], a[..., 2] * 0], 2)}
    q = 300
    yield "seam", {k_: v[64:64 + q, 90:90 + q][:256, :256] for k_, v in m.items()}
    if np.median(lin[..., 0] / np.maximum(lin[..., 2], 1e-4)) > 2.2 and np.median(L) < 0.2:
        yield "rust_as_metal", {**m, "arm": arm(k=1.0)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--textures")
    p.add_argument("--bake")
    p.add_argument("--set")
    p.add_argument("--part", default="0/1")
    a = p.parse_args()
    i, k = (int(v) for v in a.part.split("/"))
    t0, hit, clean, false = time.time(), {}, 0, []
    for d in (sorted(os.listdir(a.textures))[i::k] if a.textures else []):
        d = os.path.join(a.textures, d)
        if not os.path.isfile(os.path.join(d, "scan.json")):
            continue
        m, j = read(d)
        if any(v is None for v in m.values()):
            print("SKIP", d)
            continue
        r = C.run(m, tileable=True, size_mm=j["size_mm"])
        clean += 1
        bad = {f["fault"]: f["value"] for f in r["faults"] if f["level"] == "FAIL"}
        if bad:
            false.append((os.path.basename(d), bad))
        print("CLEAN", os.path.basename(d), "FAIL" if bad else "ok", bad, "warn", {f["fault"]: f["value"] for f in r["faults"] if f["level"] == "WARN"})
        for name, x in seeds(m):
            if name in bad:
                continue                                                 # already wrong in the original
            f = {q["fault"] for q in C.run(x, tileable=True, size_mm=j["size_mm"])["faults"]}
            same = {name, "no_smoothness"} if name == "orm_in_maskmap" else {name}      # both say: repack, the alpha holds no smoothness
            hit.setdefault(name, []).append((bool(same & f), os.path.basename(d)))
    if a.bake:
        from _surf import Surf
        S = Surf(a.bake)
        fs = C.find_set(a.set)
        m = {k_: px.load(v).astype(F) for k_, v in fs.items()}
        r = C.run(m, bake=a.bake)
        print("CLEAN", a.set, r["ok"], [(f["fault"], f.get("part"), f["value"]) for f in r["faults"]])
        clean += 1
        false += [(a.set, r["faults"])] if not r["ok"] else []
        lin = px.lin(m["basecolor"][..., :3])
        ao, nx = S.sheet(S.ao, 1.0)[..., None], S.sheet(S.N)

        def col(x):
            return {**m, "basecolor": px.srgb(np.clip(x, 0, 1)).astype(F)}
        l1, l2 = np.array([0.5, -0.6, 0.62]), np.array([-0.8, -0.3, 0.2])
        g = m["normal"].copy()
        g[..., 1] = 1 - g[..., 1]
        for name, x in (("baked_ao", col(lin * np.clip(ao, 0.05, 1))), ("baked_light", col(lin * (0.25 + 1.0 * np.clip(nx @ l1, 0, 1))[..., None])),
                        ("baked_light", col(lin * (0.3 + 0.9 * np.clip(nx @ l2, 0, 1))[..., None])), ("green_flipped", {**m, "normal": g}),
                        ("other_normal", {**m, "normal": np.roll(m["normal"], 200, 0)})):
            f = {q["fault"] for q in C.run(x, bake=a.bake)["faults"]}
            hit.setdefault(name, []).append((name in f, a.set))
    for n, v in hit.items():
        print("SEED", n, f"{sum(h for h, _ in v)}/{len(v)}", "missed:", [d for h, d in v if not h][:8])
    print("MAPS", json.dumps({"clean": clean, "false_alarms": len(false), "seeds": sum(len(v) for v in hit.values()), "found": sum(h for v in hit.values() for h, _ in v), "s": round(time.time() - t0, 1)}))


if __name__ == "__main__":
    main()
