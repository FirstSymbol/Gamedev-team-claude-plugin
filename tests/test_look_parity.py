"""look-parity, host side: the texture contract is sound, the comparer passes a clean job and names every seeded fault, the runner fails loudly.

The pictures are made here by formulas (own copy of the URP Lit equation), nothing comes from the tool. No Blender, no Unity needed.
With STUDIO_UNITY_EXE set (path or quoted command) the whole chain runs once on the known-answer asset (minutes).
Run: python -m pytest tests/test_look_parity.py  (or python tests/test_look_parity.py)
"""
import json
import os
import re
import shutil
import sys
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "plugins", "studio", "skills", "technical-artist", "scripts", "look-parity")
CONTRACT = os.path.join(TOOL, "..", "texture_contract.json")
sys.path.insert(0, TOOL)
import parity_compare as pc  # noqa: E402
import run_parity as rp  # noqa: E402

A = np.array([[-1, 0, 0], [0, 0, 1], [0, -1, 0]], float)  # Blender (x, y, z) -> Unity (-x, z, -y)
W, H = 240, 120
CELLS = ["plain", "mirrored", "bent", "metal", "dark", "rough"]
LIGHTS = [dict(name="key", dir=[.5, .8, -.6], intensity=2.0, ambient=0.0), dict(name="amb", dir=[0, 0, -1], intensity=0.0, ambient=.5)]


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def srgb(x):
    return np.where(x <= .0031308, 12.92 * x, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)


def lin(x):
    return np.where(x <= .04045, x / 12.92, ((np.maximum(x, 0) + .055) / 1.055) ** 2.4)


def lit(alb, met, ao, smo, n, li):
    """URP Lit written down from BRDF.hlsl, one directional light or a uniform surround, camera along +Y."""
    v, l = np.array([0, -1.0, 0]), -unit(np.array(li["dir"], float))
    rough = np.maximum((1 - smo) * (1 - smo), .0078125)
    f0 = .04 + (alb - .04) * met[..., None]
    kd = alb * (.96 - .96 * met[..., None])
    h = unit(l + v)
    nh, nl, nv, lh = np.maximum(n @ h, 0), np.maximum(n @ l, 0), np.maximum(n @ v, 0), max(l @ h, 0)
    q = nh ** 2 * (rough ** 2 - 1) + 1.00001
    s = rough ** 2 / (q ** 2 * max(.1, lh ** 2) * (4 * rough + 2))
    direct = (kd + f0 * s[..., None]) * (li["intensity"] * nl)[..., None]
    fr = ((1 - nv) ** 4)[..., None]
    edge = np.minimum(smo + .04 + .96 * met, 1)[..., None]
    around = kd + (f0 + (edge - f0) * fr) / (rough ** 2 + 1)[..., None]
    return direct + around * (li["ambient"] * ao)[..., None]


def scene():
    """Six cells side by side: per pixel low normal, tangent, sign, map value, material. All in Blender axes."""
    x, z = (np.arange(W) + .5) / W * 2 - 1, .5 - (np.arange(H) + .5) / H
    X, Z = np.meshgrid(x, z)
    cell = np.minimum(((X + 1) * 3).astype(int), 5)
    u = (X + 1) * 3 - cell - .5
    bend = np.where(cell == 2, u * 1.2, u * .3)
    N = np.stack([np.sin(bend), -np.cos(bend), 0 * X], -1)
    T = np.stack([np.cos(bend), np.sin(bend), 0 * X], -1)
    sgn = np.where(cell == 1, -1.0, 1.0)
    T = np.where((cell == 1)[..., None], -T, T)
    m = unit(np.stack([.35 * np.sin(9 * X + 4 * Z), .3 * np.cos(7 * Z - 5 * X) + .08, np.ones_like(X)], -1))
    alb = np.array([[.5, .3, .1], [.2, .4, .3], [.6, .6, .6], [.9, .7, .4], [.05, .05, .06], [.3, .2, .5]])[cell]
    met, ao = np.where(cell == 3, 1.0, 0.0), .6 + .4 * np.cos(5 * X)
    smo = np.array([.6, .5, .7, .65, .8, .15])[cell] + .1 * np.sin(6 * Z)
    return dict(pos=np.stack([X, 0 * X, Z], -1), N=N, T=T, sgn=sgn, m=m, alb=alb, met=met, ao=ao, smo=smo, reg=cell + 1.0)


def normal(s):
    B = s["sgn"][..., None] * np.cross(s["N"], s["T"])
    return unit(s["m"][..., :1] * s["T"] + s["m"][..., 1:2] * B + s["m"][..., 2:] * s["N"])


def views(s, turn):
    n = normal(s)
    three = np.repeat(s["sgn"][..., None], 3, -1)
    d = dict(pos=s["pos"], nrm=n, vnr=s["N"], tan=s["T"], sgn=three, alb=s["alb"], msk=np.stack([s["met"], s["ao"], s["smo"]], -1))
    d.update({"lit_" + li["name"]: lit(s["alb"], s["met"], s["ao"], s["smo"], n, li) * s.get("gain", 1) for li in LIGHTS})
    if turn:
        d.update({k: d[k] @ A.T for k in ("pos", "nrm", "vnr", "tan")})
    return d


def write(folder, d):
    os.makedirs(folder, exist_ok=True)
    for k, v in d.items():
        np.save(os.path.join(folder, f"flat.{k}.npy"), v.astype(np.float32))


def job(work, faults):
    """A finished parity job on disk; faults = {case: function that spoils a copy of the scene, may return uni fields}."""
    s = scene()
    b = views(s, False)
    b["reg"] = np.repeat(s["reg"][..., None], 3, -1)
    write(os.path.join(work, "blender", "tri"), b)
    lo, hi = s["pos"].reshape(-1, 3).min(0), s["pos"].reshape(-1, 3).max(0)
    size, uni = float(np.linalg.norm(hi - lo)), []
    for name, f in faults.items():
        c = {k: np.array(v) for k, v in s.items()}
        extra = f(c) or {}
        write(os.path.join(work, "unity", name), views(c, True))
        ext = np.abs(A) @ (hi - lo)
        uni.append({**dict(name=name, error="", vertices=9, triangles=9, boundsMin=(-ext / 2).tolist(), boundsMax=(ext / 2).tolist(), textures=[], findings=[]), **extra})
    cam = dict(name="flat", pos=[0, -5, 0], fwd=[0, 1, 0], up=[0, 0, 1], fov=30, ortho=.5, near=1, far=9)
    with open(os.path.join(work, "parity.json"), "w") as f:
        json.dump(dict(blender="0", width=W, height=H, axis=A.ravel().tolist(), size=size, mid=[0, 0, 0], dims=(hi - lo).tolist(), cameras=[cam], lights=LIGHTS,
                       regions=[dict(id=i + 1, name=n) for i, n in enumerate(CELLS)], cases=[dict(name=n, ref="tri") for n in faults], asset={}), f)
    with open(os.path.join(work, "unity.json"), "w") as f:
        json.dump(dict(ok=True, unity="0", urp="0", cases=uni), f)
    with open(os.path.join(work, "report.json"), "w") as f:
        f.write("stale")


def mirror_lost(s):
    s["sgn"] = np.ones_like(s["sgn"])


def turn_tangent(s):
    a = .12
    s["T"] = s["T"] * np.cos(a) + np.cross(s["N"], s["T"]) * np.sin(a)


def extent(s):
    return np.abs(A) @ np.ptp(s["pos"].reshape(-1, 3), axis=0)


def unseen(ext):
    return dict(boundsMin=(-ext / 2).tolist(), boundsMax=(ext / 2).tolist(), error="InvalidOperationException: the camera sees nothing")


def rebuilt(xy):
    return np.concatenate([xy, np.sqrt(np.maximum(1 - (xy ** 2).sum(-1, keepdims=True), 0))], -1)


def put(key, f):
    def g(s):
        s[key] = f(s)
    return g


FAULTS = {
    "clean": (lambda s: None, None),
    "small_noise": (put("m", lambda s: unit(s["m"] + np.random.default_rng(0).normal(0, .003, s["m"].shape))), None),
    "green": (put("m", lambda s: s["m"] * [1, -1, 1]), "green_flipped"),
    "red": (put("m", lambda s: s["m"] * [-1, 1, 1]), "red_flipped"),
    "map_off": (put("m", lambda s: np.broadcast_to([0, 0, 1.0], s["m"].shape)), "normal_map_off"),
    "normal_srgb": (put("m", lambda s: rebuilt(2 * lin(s["m"][..., :2] * .5 + .5) - 1)), "normal_srgb"),
    "normal_srgb_xyz": (put("m", lambda s: unit(2 * lin(s["m"] * .5 + .5) - 1)), "normal_srgb"),
    "half_strength": (put("m", lambda s: unit(s["m"] * [.5, .5, 1])), "bump_scale"),
    "other_map": (put("m", lambda s: unit(np.roll(s["m"], 25, 1))), "normal_map_differs"),
    "mirror": (mirror_lost, "mirror_sign"),
    "tangent": (turn_tangent, "tangents"),
    "recalculated": (put("N", lambda s: unit(s["N"] + [0, 0, .15])), "vertex_normals"),
    "albedo_linear": (put("alb", lambda s: srgb(s["alb"])), "albedo_linear"),
    "albedo_twice": (put("alb", lambda s: lin(s["alb"])), "albedo_double"),
    "tint": (put("alb", lambda s: s["alb"] * .8), "albedo_tint"),
    "slider": (put("smo", lambda s: s["smo"] * .5), "smoothness_halved"),
    "roughness": (put("smo", lambda s: 1 - s["smo"]), "smoothness_inverted"),
    "no_alpha": (put("smo", lambda s: np.ones_like(s["smo"])), "smoothness_constant"),
    "mask_srgb": (put("ao", lambda s: lin(s["ao"])), "mask_srgb"),
    "no_ao": (put("ao", lambda s: np.ones_like(s["ao"])), "ao_off"),
    "orm": (put("met", lambda s: s["ao"]), "channel_order"),
    "exposure": (lambda s: s.update(gain=np.array(1.2)), "light_formula"),
    "scale_100": (lambda s: unseen(extent(s) * 100), "scale"),
    "turned": (lambda s: unseen(extent(s)[[0, 2, 1]]), "axes"),
    "other_shape": (put("pos", lambda s: s["pos"] + np.array([0, .05, 0]) * (s["reg"] > 4)[..., None]), "position"),
}


def test_faults_are_named():
    d = tempfile.mkdtemp(dir=os.environ.get("STUDIO_TEST_TMP"))
    try:
        job(d, {k: v[0] for k, v in FAULTS.items()})
        res = pc.run(d)
        with open(res["report"]) as f:
            rep = {c["name"]: c for c in json.load(f)["cases"]}
        for name, (_, want) in FAULTS.items():
            got = [x["code"] for x in rep[name]["fails"]]
            assert (not got) if want is None else want in got, f"{name}: expected {want}, got {got}"
            assert want is None or got[0] == want or want == "light_formula", f"{name}: {want} is not the first cause: {got}"
            assert all(x["fix"] for x in rep[name]["fails"])
        assert not res["ok"] and rep["clean"]["ok"] and rep["clean"]["normal"]["max"] < .05 and rep["clean"]["light"]["key"]["formula"] < .001
        assert os.path.getsize(res["sheet"]) > 5000
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_missing_results_are_errors():
    d = tempfile.mkdtemp(dir=os.environ.get("STUDIO_TEST_TMP"))
    try:
        job(d, {"clean": FAULTS["clean"][0]})
        with open(os.path.join(d, "unity.json")) as f:
            u = json.load(f)
        for spoil, word in ((lambda: u.update(cases=[]), "did not reach"), (lambda: u.update(cases=[dict(name="setup", error="no graphics device")]), "graphics")):
            spoil()
            with open(os.path.join(d, "unity.json"), "w") as f:
                json.dump(u, f)
            try:
                pc.run(d)
                raise AssertionError("no error for " + word)
            except RuntimeError as e:
                assert word in str(e), e
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_known_answer_verdict():
    d = tempfile.mkdtemp(dir=os.environ.get("STUDIO_TEST_TMP"))
    try:
        job(d, {k: FAULTS[k][0] for k in ("clean", "green", "tint")})
        with open(os.path.join(d, "parity.json")) as f:
            j = json.load(f)
        j["asset"] = dict(kind="test")
        for green, want in (("green_flipped", True), ("pass", False), ("mirror_sign", False)):  # tint: a measurement without a known answer
            for c, e in zip(j["cases"], ("pass", green, "")):
                c["expect"] = e
            with open(os.path.join(d, "parity.json"), "w") as f:
                json.dump(j, f)
            assert pc.run(d)["ok"] == want, green
    finally:
        shutil.rmtree(d, ignore_errors=True)


def fake_editor(d, script):
    """A folder that looks like a Unity editor, and a command that plays the program."""
    exe = os.path.join(d, "6000.7.1f1", "Editor", "Unity.exe")
    p = os.path.join(os.path.dirname(exe), "Data", "Resources", "PackageManager", "BuiltInPackages", "com.unity.render-pipelines.universal")
    os.makedirs(p)
    with open(os.path.join(p, "package.json"), "w") as f:
        json.dump({"version": "17.7.0"}, f)
    with open(exe, "w") as f:
        f.write(script)
    return f'"{sys.executable}" "{exe}"'


def test_runner_makes_project_and_reports_why():
    d = tempfile.mkdtemp(dir=os.environ.get("STUDIO_TEST_TMP"))
    try:
        cmd = fake_editor(d, "print('Assets/x.cs(1,1): error CS0103: The name y does not exist')\n")
        try:
            rp.run(os.path.join(d, "w"), cmd, skip_blender=True)
            raise AssertionError("a Unity run without a result passed")
        except RuntimeError as e:
            assert "CS0103" in str(e), e
        p = os.path.join(d, "w", "project")
        with open(os.path.join(p, "Packages", "manifest.json")) as f:
            assert json.load(f)["dependencies"]["com.unity.render-pipelines.universal"] == "17.7.0"
        assert "6000.7.1f1" in open(os.path.join(p, "ProjectSettings", "ProjectVersion.txt")).read()
        assert "m_ActiveColorSpace: 1" in open(os.path.join(p, "ProjectSettings", "ProjectSettings.asset")).read()
        assert {"LookParity.cs", "ArtImport.cs", "LookParityView.shader", "texture_contract.json"} <= set(os.listdir(os.path.join(p, "Assets", "Editor", "LookParity")))
        os.makedirs(os.path.join(d, "game", "Assets"))
        try:
            rp.run(os.path.join(d, "w"), cmd, skip_blender=True, project=os.path.join(d, "game"))
            raise AssertionError("a project of somebody else was accepted")
        except RuntimeError as e:
            assert "did not make" in str(e) and os.listdir(os.path.join(d, "game")) == ["Assets"], e
        try:
            rp.run(os.path.join(d, "w"), os.path.join(d, "none", "Unity.exe"), skip_blender=True)
            raise AssertionError("a missing editor passed")
        except (OSError, RuntimeError) as e:
            assert "URP" in str(e) or "none" in str(e)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_contract():
    with open(CONTRACT, encoding="utf-8") as f:
        c = json.load(f)
    maps = [m["map"] for m in c["maps"]]
    assert maps == ["BaseColor", "Normal", "MaskMap", "Emissive", "Height"]
    rx = re.compile(c["texture_regex"])
    for m in maps:
        for stem in ("Crate", "Crate_Lid", "Crate01"):
            hit = rx.match(f"T_{stem}_{m}.png")
            assert hit and hit.group(2) == m  # ArtImport.cs reads the map name from group 2
    for bad in ("T_Crate_N.png", "Crate_BaseColor.png", "T_Crate_ORM.png", "T_Crate_basecolor.png", "T__BaseColor.png"):
        assert not rx.match(bad), bad

    def walk(x, path=""):  # Unity's JsonUtility reads typed objects and lists of one type, no null
        assert x is not None, path
        if isinstance(x, list):
            assert len({type(v) for v in x}) <= 1, path
        for k, v in (x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ()):
            walk(v, f"{path}/{k}")
    walk(c)
    u = c["urp_lit"]
    assert {s["map"] for s in u["slots"]} <= set(maps) and [s["property"] for s in u["slots"] if s["map"] == "MaskMap"] == ["_MetallicGlossMap", "_OcclusionMap"]
    for r in u["importer"] + u["material"]:
        assert isinstance(r["value"], str) and r["key"] and r["effect"] and re.match(r"(texture|model|rig|material|with )?", r["target"])
        assert r["target"] in ("texture", "model", "rig", "material") or r["target"].replace("with ", "") in maps, r
    keys = [(r["target"], r["key"]) for r in u["importer"] + u["material"]]
    assert len(keys) == len(set(keys))
    for p in ("fbx_static", "fbx_rig"):
        assert not {k for k in c[p]} - FBX_KEYS, {k for k in c[p]} - FBX_KEYS


FBX_KEYS = set("""use_selection use_visible use_active_collection collection global_scale apply_unit_scale apply_scale_options use_space_transform
bake_space_transform object_types use_mesh_modifiers use_mesh_modifiers_render mesh_smooth_type colors_type prioritize_active_color use_subsurf
use_mesh_edges use_tspace use_triangles use_custom_props add_leaf_bones primary_bone_axis secondary_bone_axis use_armature_deform_only
armature_nodetype bake_anim bake_anim_use_all_bones bake_anim_use_nla_strips bake_anim_use_all_actions bake_anim_force_startend_keying
bake_anim_step bake_anim_simplify_factor path_mode embed_textures batch_mode use_batch_own_dir axis_forward axis_up""".split())


def test_whole_chain():
    exe = os.environ.get("STUDIO_UNITY_EXE")
    if not exe:
        import pytest
        pytest.skip("STUDIO_UNITY_EXE not set")
    d = tempfile.mkdtemp(dir=os.environ.get("STUDIO_TEST_TMP"))
    try:
        res = rp.run(d, exe, os.environ.get("STUDIO_BLENDER_CMD", ""), test=1, cases=["base"], project=os.environ.get("STUDIO_UNITY_PROJECT", ""))
        assert res["ok"], res
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and (name != "test_whole_chain" or os.environ.get("STUDIO_UNITY_EXE")):
            fn()
            print("ok", name)
    print("PASS test_look_parity")
