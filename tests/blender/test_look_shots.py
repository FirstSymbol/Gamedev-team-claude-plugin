"""Test for look_shots.py. Run: blender -b --factory-startup --python-exit-code 1 -P tests/blender/test_look_shots.py (exit 0 = pass).

A cube with a known texture set (red, metallic 0, AO 0.6, smoothness 0.75), a collision hull and a LOD1, as .blend, .fbx, .glb.
(a) each map picture shows the texture value (tolerance 0.02); BaseColor as sRGB, the rest as stored
(b) the grey ball has the same brightness for a 1 m and a 0.1 m cube: exposure does not depend on size
(c) the three lights give different pictures; clay is colourless, beauty is red
(d) macro: snapped to the surface, known width; .fbx and .glb load; hull and LOD1 are left out
(e) wrong input is refused; the source file is unchanged; the sheet holds every picture
"""
import hashlib
import os
import shutil
import sys
import tempfile
import traceback

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testpaths as tp  # noqa: E402
import _pix as px  # noqa: E402
import look_shots as ls  # noqa: E402

TMP = tempfile.mkdtemp(prefix="look_", dir=tp.scratch("look_shots"))
FAILS = []
FAST = dict(res=96, samples=8, seconds=5)
RED = (0.8, 0.2, 0.2)


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name + " " + str(info))
    if not ok:
        FAILS.append(name)


def cube(name, size):
    bpy.ops.mesh.primitive_cube_add(size=size, location=(0, 0, size / 2))
    bpy.context.object.name = name


def pic(res, i):
    return px.load(os.path.join(res["out"], res["shots"][i]["file"]))[..., :3]


def middle(a):
    return a[44:60, 34:46].mean((0, 1))       # on the front or the left face, inside the outline


def refused(name, **kw):
    try:
        ls.run(**{**dict(src=SRC["big"], out=TMP, **FAST), **kw})
        check(name, False, "accepted")
    except (ValueError, FileNotFoundError, KeyError) as e:
        check(name, True, e)


SRC = {}


def main():
    n = 64
    one = np.ones((n, n))
    px.save(os.path.join(TMP, "T_Cube_BaseColor.png"), np.stack([one * v for v in RED], -1))
    px.save(os.path.join(TMP, "T_Cube_Normal.png"), np.stack([one * 0.5, one * 0.5, one], -1))
    px.save(os.path.join(TMP, "T_Cube_MaskMap.png"), np.stack([one * 0, one * 0.6, one * 0, one * 0.75], -1))
    tex = os.path.join(TMP, "T_Cube")
    for key, size in (("big", 1.0), ("small", 0.1)):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        cube("SM_Cube", size)
        cube("SM_Cube_LOD1", size * 1.5)
        cube("UCX_SM_Cube", size * 1.5)
        SRC[key] = os.path.join(TMP, key + ".blend")
        bpy.ops.wm.save_as_mainfile(filepath=SRC[key])
        if key == "big":
            SRC["fbx"], SRC["glb"] = os.path.join(TMP, "c.fbx"), os.path.join(TMP, "c.glb")
            bpy.ops.export_scene.fbx(filepath=SRC["fbx"])
            bpy.ops.export_scene.gltf(filepath=SRC["glb"])
    sha = hashlib.sha256(open(SRC["big"], "rb").read()).hexdigest()

    # (a)
    r = ls.run(src=SRC["big"], out=TMP + "/maps", textures=tex, modes=["basecolor", "normal", "roughness", "metallic", "ao"], views=["front"], **FAST)
    for i, want in enumerate((RED, (0.5, 0.5, 1), (0.25,) * 3, (0,) * 3, (0.6,) * 3)):
        got = middle(pic(r, i))
        check("map " + r["shots"][i]["mode"], np.abs(got - want).max() < 0.02, np.round(got, 3))
    check("size and skipped", r["size_mm"] == [1000, 1000, 1000] and sorted(r["skipped"]) == ["SM_Cube_LOD1", "UCX_SM_Cube"], (r["size_mm"], r["skipped"]))
    check("no warnings", not r["warnings"], r["warnings"])

    # (b) (c)
    big = ls.run(src=SRC["big"], out=TMP + "/big", textures=tex, modes=["beauty", "clay"], views=["front"], **FAST)
    small = ls.run(src=SRC["small"], out=TMP + "/small", textures=tex, views=["front"], **FAST)
    a, b = ([s["grey_ball"] for s in q["shots"][:3]] for q in (big, small))
    check("exposure independent of size", max(abs(x - y) for x, y in zip(a, b)) < 0.04, (a, b))
    check("grey ball is readable", all(0.1 < x < 0.9 for x in a), a)
    p = [pic(big, i) for i in range(6)]
    d = [round(float(np.abs(p[i] - p[j]).mean()), 3) for i, j in ((0, 1), (0, 2), (1, 2))]
    check("lights differ", min(d) > 0.02, d)
    sat = [float(np.ptp(middle(q))) for q in p]
    check("beauty red, clay grey", min(sat[:3]) > 0.1 and max(sat[3:]) < 0.02, np.round(sat, 3))

    # (d)
    m = ls.run(src=SRC["fbx"], out=TMP + "/fbx", textures=tex, lights=["sun"], views=["macro"], macro=(0.1, -0.6, 0.5), macro_mm=50, **FAST)
    q = m["macro"]
    check("fbx macro on the surface", np.allclose(q["point"], (0.1, -0.5, 0.5), atol=1e-3) and np.allclose(q["normal"], (0, -1, 0), atol=1e-2), q)
    check("fbx macro shows the asset", np.ptp(middle(pic(m, 0))) > 0.1 and any("off the surface" in w for w in m["warnings"]), m["warnings"])
    g = ls.run(src=SRC["glb"], out=TMP + "/glb", modes=["roughness"], views=["front", "back"], **FAST)
    check("glb with its own material", g["size_mm"] == [1000, 1000, 1000] and len(g["shots"]) == 2, (g["size_mm"], g["warnings"]))

    # (e)
    refused("macro without a point", views=["macro"])
    refused("unknown light", lights=["moon"])
    refused("ao without textures", modes=["ao"])
    refused("missing textures", textures=os.path.join(TMP, "T_None"))
    refused("missing object", objects=["Nope"])
    check("source file unchanged", hashlib.sha256(open(SRC["big"], "rb").read()).hexdigest() == sha)
    h, w = px.load(os.path.join(big["out"], big["sheet"])).shape[:2]
    check("sheet holds six pictures", h > 6 * 96 and w >= 96, (h, w))


try:
    main()
except Exception:
    traceback.print_exc()
    FAILS.append("exception")
shutil.rmtree(TMP, ignore_errors=True)
print("RESULT: " + ("FAIL " + ", ".join(FAILS) if FAILS else "PASS"))
sys.exit(1 if FAILS else 0)
