"""Download the CC0 bench assets from Poly Haven into a git-ignored folder (host Python, stdlib only).

Hidden references (scanned models), look-dev HDRIs and a small material library. Every file is checked against the md5 the
API reports; existing good files are kept. Licence of everything here: CC0 1.0 (https://polyhaven.com/license).
Usage: python fetch_assets.py --out DIR [--res-model 2k] [--res-tex 1k] [--only models hdris textures]
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import urllib.request

MODELS = ("utility_box_01", "korean_fire_extinguisher_01")
HDRIS = ("kloppenheim_02", "autoshop_01", "kloofendal_43d_clear", "studio_small_09")
TEXTURES = ("green_metal_rust", "blue_metal_plate", "painted_metal_shutter", "rusty_metal_02", "rust_coarse_01", "metal_plate",
            "rubber_tiles", "painted_concrete", "concrete_floor_painted")
UA = {"User-Agent": "art-bench/1.0"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def fetch(job):
    url, md5, path = job
    if os.path.isfile(path) and hashlib.md5(open(path, "rb").read()).hexdigest() == md5:
        return "kept", path
    data = get(url)
    if hashlib.md5(data).hexdigest() != md5:
        raise IOError(f"md5 mismatch: {url}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return "new", path


def jobs(a):
    kinds = a.only or ("models", "hdris", "textures")
    ids = [("models", i) for i in MODELS] + [("hdris", i) for i in HDRIS] + [("textures", i) for i in TEXTURES]
    ids = [x for x in ids if x[0] in kinds]
    with cf.ThreadPoolExecutor(8) as ex:
        infos = list(ex.map(lambda x: json.loads(get(f"https://api.polyhaven.com/files/{x[1]}")), ids))
    for (kind, i), d in zip(ids, infos):
        base = os.path.join(a.out, kind, i)
        if kind == "models":
            g = d["gltf"][a.res_model]["gltf"]
            yield g["url"], g["md5"], os.path.join(base, f"{i}.gltf")
            for rel, v in g["include"].items():
                yield v["url"], v["md5"], os.path.join(base, rel)
        elif kind == "hdris":
            v = d["hdri"]["1k"]["hdr"]
            yield v["url"], v["md5"], os.path.join(a.out, kind, f"{i}.hdr")
        else:
            for key, suf in (("Diffuse", "diff"), ("nor_gl", "nor_gl"), ("arm", "arm")):
                v = d[key][a.res_tex]["jpg"]
                yield v["url"], v["md5"], os.path.join(base, f"{i}_{suf}.jpg")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", required=True)
    p.add_argument("--res-model", default="2k")
    p.add_argument("--res-tex", default="1k")
    p.add_argument("--only", nargs="*")
    a = p.parse_args()
    with cf.ThreadPoolExecutor(8) as ex:
        done = list(ex.map(fetch, list(jobs(a))))
    size = sum(os.path.getsize(x[1]) for x in done)
    print(json.dumps({"files": len(done), "new": sum(x[0] == "new" for x in done), "mb": round(size / 1e6, 1), "out": a.out}))
