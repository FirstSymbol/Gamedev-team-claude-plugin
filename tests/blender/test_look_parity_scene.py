"""look-parity, Blender side: the known-answer asset shows its true normals and material values, also turned, scaled and off-origin.

The truth is worked out here from the numbers in parity.json (numeric derivatives of the surfaces), without parity_scene.py, so
`grade` can judge the pictures of either program. Run: python tests/blender/test_look_parity_scene.py (or pytest); needs Blender.
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _testpaths import REPO, blender_exe  # noqa: E402

TOOL = os.path.join(REPO, "plugins", "studio", "skills", "technical-artist", "scripts", "look-parity")
E = 1e-6


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def height(sp, x, z):
    """Relief of the plate, metres outwards."""
    h = sum(a * np.sin(kx * x + kz * z + ph) for a, kx, kz, ph in sp["waves"])
    return h + sum(h0 * np.exp(-((x - cx) ** 2 + (z - cz) ** 2) / (2 * s * s)) for cx, cz, s, h0 in sp["domes"])


def surface(name, sp):
    """(function of two parameters -> points, parameters of a point, side the normal must point to)."""
    if name == "plate":
        d = sp["plate"]
        return lambda u, v: np.stack([u, -d["half"][1] - height(d, u, v), v], -1), lambda p: (p[:, 0], p[:, 2]), lambda p: np.array([0, -1.0, 0])
    if name == "vase":
        d = sp["vase"]
        w, (a, k, m) = d["wave"], d["flute"]

        def s(t, z):
            r = d["r"] * (1 + w[0] * np.sin(2 * np.pi * w[1] * z / d["h"] + w[2])) + a * np.cos(k * t) * np.sin(m * np.pi * z / d["h"])
            return np.stack([r * np.cos(t), r * np.sin(t), z], -1)
        return s, lambda p: (np.arctan2(p[:, 1], p[:, 0]), p[:, 2]), lambda p: p * [1, 1, 0]
    d = sp["shell"]
    a, ku, kv, ph = d["ribs"]

    def s(x, z):
        y = -d["depth"] * np.cos(np.pi * x / 2 / d["half"]) * (1 - d["sag"] * (z / d["h"] - .4) ** 2) - a * np.cos(ku * np.abs(x)) * np.sin(kv * z + ph)
        return np.stack([x, y, z], -1)
    return s, lambda p: (p[:, 0], p[:, 2]), lambda p: np.array([0, -1.0, 0])


def true_normal(name, sp, p):
    """Outward normal at points p in the frame of the part."""
    if name == "block":  # distance to a rounded box
        b = sp["block"]["half"] - sp["block"]["width"]

        def f(q):
            return np.linalg.norm(q - np.clip(q, -b, b), axis=1)
        return unit(np.stack([f(p + E * e) - f(p - E * e) for e in np.eye(3)], 1))
    if name.startswith("roll"):
        return unit(p * [1, 0, 0]) if name.endswith("cap") else unit(p * [0, 1, 1])
    if name.startswith("chart") or name == "vase_cap":
        return np.tile([0, -1.0, 0] if name != "vase_cap" else [0, 0, 1.0], (len(p), 1))
    if name == "plate_side":
        q = p / sp["plate"]["half"]
        k = np.abs(q).argmax(1)
        return np.eye(3)[k] * np.sign(q[np.arange(len(q)), k])[:, None]
    s, uv, out = surface(name.replace("_mirrored", ""), sp)
    u, v = uv(p)
    n = unit(np.cross(s(u + E, v) - s(u - E, v), s(u, v + E) - s(u, v - E)))
    return n * np.sign((n * out(p)).sum(1))[:, None]


def true_values(name, sp, p):
    """(albedo, [metallic, AO, smoothness]) at points p."""
    n = len(p)
    if name.startswith("chart"):
        v = sp["chart"]["patches"][int(name.split("_")[1])]
        return np.tile(v[:3], (n, 1)), np.tile([v[3], v[4], 1 - v[5]], (n, 1))
    if name.startswith("roll"):
        d = [r for r in sp["rollers"] if name.startswith(r["name"])][0]
        r = .5 if name.endswith("cap") else int(name.split("_")[1]) / 10
        return np.tile(d["mat"][:3], (n, 1)), np.tile([d["mat"][3], 1, 1 - r], (n, 1))
    m = sp[name.split("_")[0]]["mat"]
    ao = .75 + .25 * np.cos(60 * p[:, 0]) if name == "plate" else np.ones(n)
    return np.tile(m[:3], (n, 1)), np.stack([np.full(n, float(m[3])), ao, np.full(n, 1 - m[4])], 1)


def inner(reg, px=3):
    """Pixels whose neighbours within px belong to the same region: no texture filtering across an edge."""
    ok = np.isfinite(reg)
    for dy in (-px, 0, px):
        for dx in (-px, 0, px):
            ok &= np.roll(reg, (dy, dx), (0, 1)) == reg
    ok[:px], ok[-px:], ok[:, :px], ok[:, -px:] = False, False, False, False
    return ok


def grade(work, views, ref, axis=None, cams=None, matrix=None, truth=None):
    """Worst and mean error of the pictures in `views` against the truth, per region. ref = Blender folder with the region ids,
    axis = Blender -> other program (rows), matrix = 4x4 the asset was moved with, truth = parity.json of the known-answer asset."""
    with open(os.path.join(work, "parity.json"), encoding="utf-8") as f:
        job = json.load(f)
    if truth:
        with open(truth, encoding="utf-8") as f:
            job = {**json.load(f), "cameras": job["cameras"]}
    sp, frames, names = job["asset"]["spec"], job["asset"]["frames"], {r["id"]: r["name"] for r in job["regions"]}
    A = np.eye(3) if axis is None else np.array(axis, float).reshape(3, 3)
    M = np.eye(4) if matrix is None else np.array(matrix, float)
    acc = {}
    for cam in cams or [c["name"] for c in job["cameras"]]:
        def get(v, d=views, cam=cam):
            f = os.path.join(d, f"{cam}.{v}.npy")
            return np.load(f).astype(float) if os.path.exists(f) else None
        reg = get("reg", ref)[..., 0]
        ok = inner(reg)
        pos, nrm, alb, msk = get("pos"), get("nrm"), get("alb"), get("msk")
        for i in np.unique(reg[ok]).astype(int):
            sel = ok & (reg == i) & np.isfinite(pos[..., 0])
            if not sel.any():
                continue
            R, t = (np.array(x) for x in frames[str(i)])
            world = pos[sel] @ A  # back to Blender axes
            p = ((world - M[:3, 3]) @ np.linalg.inv(M[:3, :3]).T - t) @ R
            e = {}
            if nrm is not None:
                n = unit(true_normal(names[i], sp, p) @ R.T @ np.linalg.inv(M[:3, :3]))
                e["normal"] = np.degrees(np.arccos(np.clip((unit(nrm[sel] @ A) * n).sum(1), -1, 1)))
            c, m = true_values(names[i], sp, p)
            if alb is not None:
                e["albedo"] = np.abs(alb[sel] - c).max(1)
            if msk is not None:
                for k, q in enumerate(("metallic", "ao", "smoothness")):
                    e[q] = np.abs(msk[sel][:, k] - m[:, k])
            nrc = get("nrc")
            if nrc is not None:
                e["cycles_node"] = np.degrees(np.arccos(np.clip((unit(nrc[sel] @ A) * n).sum(1), -1, 1)))
            for q, v in e.items():
                acc.setdefault(q, {}).setdefault(names[i], []).append(v)
    out = {}
    for q, d in acc.items():
        a = {k: np.concatenate(v) for k, v in d.items()}
        every = np.concatenate(list(a.values()))
        out[q] = dict(mean=float(every.mean()), p95=float(np.percentile(every, 95)), max=float(every.max()), n=len(every),
                      worst=max(((float(v.mean()), k) for k, v in a.items())), regions={k: float(v.mean()) for k, v in a.items()})
    return out


def blender(script, *args, timeout=600):  # includes the wait of a queue in front of Blender
    cmd = shlex.split(os.environ.get("STUDIO_BLENDER_CMD", "")) or [blender_exe()]  # the variable puts a queue or wrapper in front
    p = subprocess.run([*cmd, "-b", "--factory-startup", "--python-exit-code", "1", "-P", script, "--", *map(str, args)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    line = [x for x in p.stdout.splitlines() if x.startswith("@@JSON@@")]
    return p.returncode, json.loads(line[-1][8:]) if line else {}, p.stdout[-2000:] + p.stderr[-1000:]


def test_known_answer_asset():
    if not blender_exe():
        import pytest
        pytest.skip("Blender not found")
    d = tempfile.mkdtemp(dir=os.environ.get("STUDIO_TEST_TMP"))
    try:
        code, rep, log = blender(os.path.join(TOOL, "parity_scene.py"), "--out", d, "--test", 5, "--cases", "base", "--size", 640, 360)
        assert code == 0 and rep.get("ok"), log
        v = os.path.join(d, "blender", "tri")
        g = grade(d, v, v)
        assert g["normal"]["mean"] < .15 and g["normal"]["worst"][0] < .5, g["normal"]
        assert g["albedo"]["max"] < .01 and g["metallic"]["max"] < .005 and g["ao"]["max"] < .01 and g["smoothness"]["max"] < .005, g
        assert len(g["normal"]["regions"]) >= 48, "parts of the asset are not in the picture"
        assert os.path.getsize(os.path.join(d, "src", "base", "SM_LP.fbx")) > 1e4
    finally:
        shutil.rmtree(d, ignore_errors=True)


MOVED = {"small_far": [[.0087, -.005, 0, 40], [.005, .0087, 0, -25], [0, 0, .01, 3], [0, 0, 0, 1]],  # x0.01, turned 30 degrees
         "large": [[100, 0, 0, 0], [0, 0, -100, 0], [0, 100, 0, 0], [0, 0, 0, 1]],  # x100, lying on its back
         "stretched": [[1.3, 0, 0, 1], [0, .8, 0, 2], [0, 0, 1, 3], [0, 0, 0, 1]],
         "mirrored": [[-1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]}
HELPER = """
import json, os, sys
import bpy
from mathutils import Matrix
out, tool, moved = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, tool)
import parity_scene as ps
sp = ps.spec(5)
quad, s = ps.build_mesh(sp, 1024)
col = bpy.context.scene.collection
col.objects.link(quad)
ob = ps.triangulate(quad)
bpy.data.objects.remove(quad)
ob.name = "SM_LP"
maps = os.path.join(out, "maps")
ps.save_maps(ps.paint(ob.data, sp, s, 1024), maps, "LP")
reg = [v.value for v in ob.data.attributes["region"].data]
for i in s.names:  # one material slot per part, so every part is judged on its own
    ob.data.materials.append(bpy.data.materials.new("M_LP_%02d" % i))
ob.data.polygons.foreach_set("material_index", [r - 1 for r in reg])
loose = bpy.data.meshes.new("loose"); loose.from_pydata([(0, 0, 0), (1, 0, 0)], [(0, 1)], [])
other = bpy.data.objects.new("other", loose); col.objects.link(other)
bpy.context.scene.frame_set(7)
def state():
    d = bpy.data
    return ([len(getattr(d, k)) for k in ("objects", "meshes", "materials", "images", "scenes", "worlds", "cameras", "lights", "node_groups")],
            bpy.context.scene.name, bpy.context.scene.render.engine, bpy.context.scene.frame_current, [o.name for o in bpy.context.selected_objects],
            bpy.context.view_layer.objects.active and bpy.context.view_layer.objects.active.name)
other.select_set(True); bpy.context.view_layer.objects.active = other
rep = {}
for name, m in json.loads(moved).items():
    ob.matrix_world = Matrix(m)
    bpy.context.view_layer.update()
    before = state()
    r = ps.run(out=os.path.join(out, name), objects=["SM_LP"], maps=maps, name="LP", size=(640, 360))
    rep[name] = dict(ok=r["ok"], restored=before == state(), before=str(before), after=str(state()))
bpy.data.objects.remove(ob)
k = ps.run(out=os.path.join(out, "known"), test=5, cases=["base"], size=(64, 36))
print("@@JSON@@" + json.dumps(dict(ok=k["ok"], rep=rep)))
"""


def test_own_asset_moved():
    if not blender_exe():
        import pytest
        pytest.skip("Blender not found")
    d = tempfile.mkdtemp(dir=os.environ.get("STUDIO_TEST_TMP"))
    try:
        helper, known = os.path.join(d, "helper.py"), os.path.join(d, "known")
        with open(helper, "w") as f:
            f.write(HELPER)
        code, rep, log = blender(helper, d, TOOL, json.dumps(MOVED))
        assert code == 0 and rep.get("ok"), log
        for name, m in MOVED.items():
            r = rep["rep"][name]
            assert r["ok"] and r["restored"], (name, r)
            v = os.path.join(d, name, "blender", "asset")
            g = grade(os.path.join(d, name), v, v, matrix=m, truth=os.path.join(known, "parity.json"))
            assert g["normal"]["mean"] < .3 and g["normal"]["worst"][0] < 1, (name, g["normal"])
            assert g["albedo"]["max"] < .01 and g["smoothness"]["max"] < .005, (name, g)
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    if not blender_exe():
        print("SKIP Blender not found")
        print("RESULT: SKIPPED")
        sys.exit(0)
    test_known_answer_asset()
    test_own_asset_moved()
    print("PASS test_look_parity_scene")
