"""Find and download CC0 scans, HDRIs and models from Poly Haven with their real size in mm, ready for surface_author.py.

Search first, look at the thumbnail sheet, then get the one that fits by eye and by size: the scan must be larger than the longest
face, or it repeats. Each texture folder gets scan.json (size_mm, files, licence, source): point a part's "scan": {"dir": ...} at it.
Usage: python cc0_fetch.py --search painted metal worn [--type textures|hdris|models] [--limit 12] [--sheet found.png]
       python cc0_fetch.py --get green_metal_rust rust_coarse_01 --out scans [--res 1k|2k|4k] [--type textures]
Resolution: pixels per mm of the scan (res / size_mm) should be at least those of your texture (texel_mm in the bake json).
Assets are CC0 1.0 (free for commercial games, no credit needed). The API is free too and asks tools to say: Powered by Poly Haven.
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import sys
import urllib.request

API, HOSTS = "https://api.polyhaven.com", ("https://api.polyhaven.com/", "https://dl.polyhaven.org/", "https://cdn.polyhaven.com/")
UA = {"User-Agent": "studio-asset-fetch/1.0"}
MAPS = (("color", "Diffuse", "diff"), ("normal", "nor_gl", "nor_gl"), ("arm", "arm", "arm"), ("rough", "Rough", "rough"), ("height", "Displacement", "disp"))


def get(url, cap=200):
    if not url.startswith(HOSTS):
        raise IOError(f"unexpected address: {url}")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        data = r.read(cap * 1_000_000 + 1)
    if len(data) > cap * 1_000_000:
        raise IOError(f"over {cap} MB: {url}")
    return data


def inside(base, rel):
    """Path below base; refuses names that would leave the folder."""
    p = os.path.normpath(os.path.join(base, rel))
    if not os.path.abspath(p).startswith(os.path.abspath(base) + os.sep):
        raise IOError(f"unsafe file name: {rel}")
    return p


def save(job):
    url, md5, path = job
    if os.path.isfile(path) and hashlib.md5(open(path, "rb").read()).hexdigest() == md5:
        return 0
    data = get(url)
    if md5 and hashlib.md5(data).hexdigest() != md5:
        raise IOError(f"checksum mismatch: {url}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


def search(words, kind="textures", limit=12, sheet=None):
    """Rank by how many words appear in the name, tags and categories, then by downloads."""
    lib = json.loads(get(f"{API}/assets?t={kind}"))
    words = [w.lower() for w in words]
    rows = []
    for k, d in lib.items():
        name, tags = (d.get("name") or k).lower(), [t.lower() for t in (d.get("tags") or []) + (d.get("categories") or [])]
        hit = sum(2 * (w in name.split() or w in k.split("_")) + (w in " ".join(tags)) for w in words)
        full = all(w in name or any(w in t for t in tags) for w in words)
        if hit:
            size = d.get("dimensions")
            rows.append((full, hit, d.get("download_count", 0), {"id": k, "size_mm": round(size[0]) if size else None, "tags": tags[:8], "max_res": max(d.get("max_resolution") or [0])}))
    rows.sort(key=lambda r: r[:3], reverse=True)
    out = {"ok": bool(rows), "found": [r[3] for r in rows[:limit]], "matches": len(rows), "credit": "Powered by Poly Haven"}
    if not rows:
        out["error"] = "nothing found: use one or two plain words (metal, rust, plaster, planks)"
    if sheet and rows:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import _pix as px
        tmp = sheet + ".thumbs"
        os.makedirs(tmp, exist_ok=True)
        ids = [r["id"] for r in out["found"]]
        with cf.ThreadPoolExecutor(8) as ex:
            list(ex.map(lambda i: save((f"https://cdn.polyhaven.com/asset_img/thumbs/{i}.png?width=256&height=256", None, inside(tmp, i + ".png"))), ids))
        tiles = [px.resize(px.rgb(px.load(os.path.join(tmp, i + ".png"))), 256, 256) for i in ids]
        for i in ids:
            os.remove(os.path.join(tmp, i + ".png"))
        os.rmdir(tmp)
        out["sheet"] = px.save(sheet, px.sheet(tiles, 4, [f"{r['id']} {r['size_mm'] or ''}" for r in out["found"]]), 8)
    return out


def fetch(ids, out, res="2k", kind="textures", max_mb=400):
    jobs, done = [], []
    for i in ids:
        if not re.fullmatch(r"[a-zA-Z0-9_\-]+", i):
            raise ValueError(f"not an asset id: {i}")
    with cf.ThreadPoolExecutor(8) as ex:
        files = list(ex.map(lambda i: json.loads(get(f"{API}/files/{i}")), ids))
        infos = list(ex.map(lambda i: json.loads(get(f"{API}/info/{i}")), ids))
    for i, d, info in zip(ids, files, infos):
        base = os.path.join(out, i)
        rec = {"name": i, "license": "CC0 1.0", "source": f"https://polyhaven.com/a/{i}"}
        if kind == "hdris":
            v = d["hdri"][res]
            v = v.get("hdr") or v["exr"]
            f = f"{i}_{res}{os.path.splitext(v['url'])[1]}"
            jobs.append((v["url"], v["md5"], inside(out, f), v["size"]))
            done.append({**rec, "file": os.path.join(out, f)})
            continue
        if kind == "models":
            g = d["gltf"][res]["gltf"]
            jobs.append((g["url"], g["md5"], inside(base, f"{i}.gltf"), g["size"]))
            jobs += [(v["url"], v["md5"], inside(base, rel), v["size"]) for rel, v in g["include"].items()]
            done.append({**rec, "file": os.path.join(base, f"{i}.gltf")})
            continue
        size = info.get("dimensions")
        rec["size_mm"] = round(size[0], 1) if size else None
        for key, name, suf in MAPS:
            v = (d.get(name) or {}).get(res, {})
            v = v.get("jpg") or v.get("png")
            if not v or (key == "rough" and "arm" in rec):
                continue
            f = f"{i}_{suf}_{res}{os.path.splitext(v['url'])[1]}"
            jobs.append((v["url"], v["md5"], inside(base, f), v["size"]))
            rec[key] = f
        if "arm" in rec:
            rec["rough"] = rec["arm"] + "::g"                            # packed: R AO, G roughness, B metal
        if not rec["size_mm"]:
            rec["note"] = "no size in the library: measure something of known size in the picture and fill size_mm"
        os.makedirs(base, exist_ok=True)
        with open(os.path.join(base, "scan.json"), "w", encoding="utf-8") as fh:
            json.dump(rec, fh, indent=1)
        done.append({**rec, "dir": base})
    total = sum(j[3] for j in jobs) / 1e6
    if total > max_mb:
        raise ValueError(f"{total:.0f} MB asked, limit {max_mb}: take fewer assets, a lower --res or raise --max-mb")
    with cf.ThreadPoolExecutor(6) as ex:
        new = sum(ex.map(lambda j: save(j[:3]), jobs))
    return {"ok": True, "assets": done, "files": len(jobs), "mb": round(total, 1), "new_mb": round(new / 1e6, 1), "credit": "Powered by Poly Haven"}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--search", nargs="+")
    p.add_argument("--get", nargs="+")
    p.add_argument("--type", default="textures", choices=("textures", "hdris", "models"))
    p.add_argument("--out")
    p.add_argument("--res", default="2k")
    p.add_argument("--limit", type=int, default=12)
    p.add_argument("--sheet")
    p.add_argument("--max-mb", type=float, default=400)
    a = p.parse_args()
    try:
        if a.search:
            r = search(a.search, a.type, a.limit, a.sheet)
        elif a.get and a.out:
            r = fetch(a.get, a.out, a.res, a.type, a.max_mb)
        else:
            raise ValueError("give --search WORDS or --get IDS --out DIR")
    except (ValueError, KeyError, OSError) as e:
        r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    print("@@JSON@@" + json.dumps(r, separators=(",", ":")))
    sys.exit(0 if r["ok"] else 1)
