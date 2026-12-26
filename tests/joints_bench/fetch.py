"""Download the open body families of the joint bench into a git-ignored folder (host Python, stdlib + numpy).

  mh      MakeHuman base mesh + macro targets  CC0 1.0 (LICENSE.ASSETS.md)      one topology, many bodies, joint cubes = truth
  mhr     MHR v1.2.2, LOD 2 (Meta)             Apache-2.0 (LICENSE.txt)         statistical body model with a professional skeleton
  kaykit  KayKit Adventurers 1.0 (Kay Lousberg) CC0 1.0 (LICENSE.txt)           chibi characters with capes, hats and armour
  cesium  CesiumMan, RiggedFigure (Cesium)     CC-BY 4.0 (LICENSE.md)           two plain low-poly figures
  fox     Fox (Khronos glTF samples)           mesh CC0 (PixelMannen), rig and clips CC-BY 4.0 (tomkranis), glTF CC-BY 4.0 (AsoboStudio, scurest)
Every source is pinned to one commit or release. Usage: python fetch.py --out DIR [--only mh mhr kaykit cesium fox]
"""
import argparse
import concurrent.futures as cf
import hashlib
import io
import os
import shutil
import urllib.request
import zipfile

import numpy as np

RAW = "https://raw.githubusercontent.com/"
MH = RAW + "makehumancommunity/makehuman/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/"
MHR = "https://github.com/facebookresearch/MHR/releases/download/v1.2.2/"
MHR_ZIPS = {"mhr-assets-v1-common.zip": "e8fa874ccdaa12a87ee830d5aac84581c68bde6dceb919836d75c39671c05724",
            "mhr-assets-v1-lod2.zip": "2a5558857474709532884a5915dafef7f3bbc5eb6931e6b7bd82c50ee1ececc9"}
KAY = RAW + "KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0/672074b73ba276876a19e8816ecdc5241817ab47/"
GLTF = RAW + "KhronosGroup/glTF-Sample-Assets/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/"
FILES = {"kaykit": [(KAY + "LICENSE.txt", "LICENSE.txt")] +
                   [(KAY + f"addons/kaykit_character_pack_adventures/Characters/gltf/{n}.glb", n + ".glb") for n in ("Barbarian", "Knight", "Mage", "Rogue")],
         "cesium": [(GLTF + f"{n}/glTF-Binary/{n}.glb", n + ".glb") for n in ("CesiumMan", "RiggedFigure")] + [(GLTF + "CesiumMan/LICENSE.md", "LICENSE.md")],
         "fox": [(GLTF + "Fox/glTF-Binary/Fox.glb", "Fox.glb"), (GLTF + "Fox/LICENSE.md", "LICENSE.md")]}
MHR_KEEP = ("base_shape", "shape_vectors", "faces", "skin_indices", "skin_weights", "parameter_transform", "scaling_parameters", "parameter_names",
            "joint_offsets", "joint_prerotations", "joint_parents", "joint_names", "inverse_bind_pose", "limit_min", "limit_max", "limit_parameter_index")
UA = {"User-Agent": "art-bench/1.0"}


def get(url, tries=3):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                return r.read()
        except OSError:
            if k == tries - 1:
                raise


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def fetch_list(jobs):
    jobs = [(u, p) for u, p in jobs if not os.path.isfile(p)]
    with cf.ThreadPoolExecutor(6) as ex:
        list(ex.map(lambda j: put(j[1], get(j[0])), jobs))
    return len(jobs)


def fetch_mh(out):
    from families import MH_BODIES, mh_targets
    rel = sorted({t for b in MH_BODIES.values() for t, _ in mh_targets(b)})
    jobs = [("makehuman/data/3dobjs/base.obj", "base.obj"), ("LICENSE.ASSETS.md", "LICENSE.ASSETS.md")] + [("makehuman/data/targets/" + t, "targets/" + t) for t in rel]
    return fetch_list([(MH + a, os.path.join(out, "mh", b)) for a, b in jobs])


def fetch_mhr(out):
    dst = os.path.join(out, "mhr", "mhr_lod2.npz")
    if os.path.isfile(dst):
        return 0
    keep = {}
    for name, sha in MHR_ZIPS.items():
        b = get(MHR + name)
        if hashlib.sha256(b).hexdigest() != sha:
            raise IOError(f"sha256 mismatch: {name}")
        z = zipfile.ZipFile(io.BytesIO(b))
        put(os.path.join(out, "mhr", "LICENSE.txt"), z.read("LICENSE.txt"))
        tmp = os.path.join(out, "mhr", "tmp.npz")
        with z.open(next(n for n in z.namelist() if n.endswith(".npz"))) as src, open(tmp, "wb") as f:
            shutil.copyfileobj(src, f, 1 << 20)
        with np.load(tmp, allow_pickle=False) as d:     # the pose correctives (most of the 400 MB) are not needed for rest shapes
            keep.update({k: d[k] for k in MHR_KEEP if k in d.files})
        os.remove(tmp)
    keep["shape_vectors"] = keep["shape_vectors"][:45].astype(np.float32)       # identity only, no face expressions
    np.savez_compressed(dst, **keep)
    return 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", required=True)
    p.add_argument("--only", nargs="*", default=["mh", "mhr", "kaykit", "cesium", "fox"])
    a = p.parse_args()
    out = os.path.abspath(a.out)
    for k in a.only:
        n = {"mh": fetch_mh, "mhr": fetch_mhr}[k](out) if k in ("mh", "mhr") else fetch_list([(u, os.path.join(out, k, f)) for u, f in FILES[k]])
        print(k, "new files", n)
