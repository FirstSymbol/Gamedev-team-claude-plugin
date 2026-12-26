"""Render the Blender side of a Blender-to-Unity look check and write the job that LookParity.cs and parity_compare.py read.

Known-answer asset (--test SEED): one low mesh whose true normals and material values come from formulas, with maps, FBX files and
every case of parity_cases.json. Own asset: --objects SM_X --maps <folder with T_X_BaseColor, T_X_Normal, T_X_MaskMap>;
add --fbx FILE to check a file that was exported before, else the preset of texture_contract.json exports it.
Writes <out>/parity.json, <out>/src/<case>/ (FBX, maps, art_manifest.json) and <out>/blender/<case>/<camera>.<view>.npy
(float32 HxWx3, row 0 = top, NaN = background): pos, nrm (world normal with the map, MikkTSpace), nrc (the same from the Normal Map
node of Cycles, known-answer asset only), vnr (without map), tan, sgn, alb (linear), msk (metallic, AO, smoothness), reg (region id), lit_<light>.
Usage:
  blender -b --factory-startup -P parity_scene.py -- --out W --test 1 [--cases base green_flip ...]
  blender -b asset.blend -P parity_scene.py -- --out W --objects SM_Crate --maps //textures [--fbx SM_Crate.fbx]
"""
import json
import math
import os
import re
import shutil
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "..", "blender-mcp", "scripts")))
import _bpyx as bx  # noqa: E402
import _pix as px  # noqa: E402

CONTRACT = os.path.normpath(os.path.join(HERE, "..", "texture_contract.json"))
AXIS = [-1, 0, 0, 0, 0, 1, 0, -1, 0]  # rows of the Blender -> Unity map of the pack preset: (x, y, z) -> (-x, z, -y)
DATA_VIEWS = ("pos", "nrm", "nrc", "vnr", "tan", "sgn", "alb", "msk", "reg")


def contract():
    with open(CONTRACT, encoding="utf-8") as f:
        return json.load(f)


def fbx_preset(c, rig=False):
    p = dict(c["fbx_static"])
    if rig:
        p.update(c["fbx_rig"])
    p["object_types"] = set(p["object_types"])
    return p


# ---------- known-answer asset ----------
def spec(seed):
    """Numbers of the test asset. Frames are Rz(yaw) Rx(pitch) plus a position; lengths in metres."""
    g = np.random.default_rng(seed)

    def u(a, b, n=None):
        v = g.uniform(a, b, n)
        return round(float(v), 5) if n is None else [round(float(x), 5) for x in v]
    waves = [[u(.0012, .002), *(round(k * math.cos(a), 3) for k, a in [(u(70, 110), u(0, 3.1))]),
              *(round(k * math.sin(a), 3) for k, a in [(u(70, 110), u(0, 3.1))]), u(0, 6.2)] for _ in range(3)]
    domes = [[u(-.09, .09), u(-.09, .09), u(.014, .024), u(.006, .011)] for _ in range(4)]
    r9 = [round(.1 * (i + 1), 1) for i in range(9)]
    grey = [.02, .04, .09, .18, .36, .7]
    patches = [[v, v, v, 0, 1, .5] for v in grey]
    patches += [[*c, 0, 1, .6] for c in ([.4, .03, .02], [.04, .3, .05], [.02, .05, .4], [.6, .45, .03], [.05, .4, .45], [.45, .1, .35])]
    patches += [[*c, 1, 1, .35] for c in ([1, .77, .33], [.95, .64, .54], [.56, .57, .58], [.91, .92, .92], [.55, .55, .55], [.44, .4, .36])]
    patches += [[.5, .5, .5, 0, a, .7] for a in (.1, .25, .4, .55, .7, .85)]
    if seed != 1:
        g.shuffle(r9)
        patches = [patches[i] for i in g.permutation(24)]
    return dict(
        seed=seed,
        plate=dict(at=[-.43, 0, .2], yaw=u(-12, -6), pitch=u(-6, 6), half=[.14, .02, .14], waves=waves, domes=domes,
                   mat=[.2, .3, .45, 0, .45]),
        block=dict(at=[-.1, 0, .2], yaw=u(28, 40), pitch=u(-32, -22), half=.105, width=u(.024, .034), mat=[.5, .06, .04, 0, .35]),
        vase=dict(at=[.2, .02, .06], yaw=u(0, 90), pitch=0, r=.095, h=.28, wave=[u(.2, .3), u(.9, 1.3), u(0, 6.2)], twist=.35,
                  seg=[12, 6] if seed == 1 else [10, 5], flute=[u(.0012, .0018), 9 + int(g.integers(0, 4)), u(1.5, 2.5)],
                  mat=[.6, .55, .45, 0, .25]),
        shell=dict(at=[.47, .03, .06], yaw=u(-14, 14), pitch=u(-4, 4), half=.12, h=.28, depth=u(.05, .07), sag=u(.3, .5),
                   ribs=[u(.0025, .0035), u(60, 80), u(40, 55), u(0, 6.2)], seg=[3, 5], mat=[.56, .57, .58, 1, .4]),
        rollers=[dict(name="rollD", at=[-.3, 0, -.08], r=.05, band=.06, seg=24, rough=r9, mat=[.05, .05, .05, 0]),
                 dict(name="rollM", at=[-.3, 0, -.21], r=.05, band=.06, seg=24, rough=r9, mat=[.9, .6, .3, 1])],
        chart=dict(at=[.3, 0, -.15], cell=.048, cols=6, rows=4, patches=patches))


def _rot(s):
    return np.array(Matrix.Rotation(math.radians(s.get("yaw", 0)), 3, "Z") @ Matrix.Rotation(math.radians(s.get("pitch", 0)), 3, "X"))


class Soup:
    """Polygons with island UVs in metres; one entry per region."""

    def __init__(self):
        self.v, self.f, self.uv, self.isl, self.smooth, self.reg, self.size, self.names, self.fr = [], [], [], [], [], [], [], {}, {}

    def region(self, name, frame):
        i = len(self.names) + 1
        self.names[i], self.fr[i] = name, frame
        return i

    def island(self, w, h):
        self.size.append([w, h])
        return len(self.size) - 1

    def add(self, frame, verts, faces, uvs, isl, smooth, reg):
        R, t = frame
        o = len(self.v)
        self.v += list(np.asarray(verts, float) @ R.T + t)
        self.f += [[o + i for i in f] for f in faces]
        self.uv += [np.asarray(u, float) for u in uvs]
        n = len(faces)
        self.isl += list(isl) if hasattr(isl, "__len__") else [isl] * n
        self.smooth += [smooth] * n
        self.reg += list(reg) if hasattr(reg, "__len__") else [reg] * n


def _flat_uv(pts, n, turn):
    """Planar UV of a polygon with outward normal n, turned by an angle; starts at 0."""
    a = np.array([0, 0, 1.0]) if abs(n[2]) < .9 else np.array([1.0, 0, 0])
    e = np.cross(a, n)
    e /= np.linalg.norm(e)
    f = np.cross(n, e)
    c, s = math.cos(turn), math.sin(turn)
    q = np.stack([pts @ (c * e + s * f), pts @ (c * f - s * e)], 1)
    q -= q.min(0)
    return q, q.max(0)


def soup(sp):
    s = Soup()

    def flat(frame, polys, reg, smooth=False):
        for i, p in enumerate(polys):
            p = np.asarray(p, float)
            n = np.cross(p[1] - p[0], p[2] - p[0])
            q, d = _flat_uv(p, n / np.linalg.norm(n), .4 * i if smooth else 0)
            s.add(frame, p, [list(range(len(p)))], [q], s.island(*d), smooth, reg)
    # plate: hard-edged box, relief on the front only
    d = sp["plate"]
    fr = (_rot(d), np.array(d["at"]))
    a, b, c = d["half"]
    front = [(-a, -b, -c), (a, -b, -c), (a, -b, c), (-a, -b, c)]
    s.add(fr, front, [[0, 1, 2, 3]], [[(x + a, z + c) for x, _, z in front]], s.island(2 * a, 2 * c), False, s.region("plate", fr))
    flat(fr, [[(a, -b, -c), (a, b, -c), (a, b, c), (a, -b, c)], [(-a, b, -c), (-a, -b, -c), (-a, -b, c), (-a, b, c)],
              [(-a, -b, c), (a, -b, c), (a, b, c), (-a, b, c)], [(-a, b, -c), (a, b, -c), (a, -b, -c), (-a, -b, -c)],
              [(a, b, -c), (-a, b, -c), (-a, b, c), (a, b, c)]], s.region("plate_side", fr))
    # block: 45 degree chamfers, every edge smooth, every polygon its own island
    d = sp["block"]
    fr = (_rot(d), np.array(d["at"]))
    h, b = d["half"], d["half"] - d["width"]
    polys = []
    for ax in range(3):
        o, q = (ax + 1) % 3, (ax + 2) % 3
        for sg in (1, -1):
            def pt(i, j):
                v = [0, 0, 0]
                v[ax], v[o], v[q] = sg * h, i * b, j * b
                return v
            p = [pt(-1, -1), pt(1, -1), pt(1, 1), pt(-1, 1)]
            polys.append(p if sg > 0 else p[::-1])
        for so in (1, -1):
            for sq in (1, -1):  # chamfer between the o and q faces, along ax
                def e(i, on_o):
                    v = [0, 0, 0]
                    v[ax] = i * b
                    v[o], v[q] = (so * h, sq * b) if on_o else (so * b, sq * h)
                    return v
                p = [e(-1, True), e(1, True), e(1, False), e(-1, False)]
                polys.append(p if so * sq < 0 else p[::-1])
    for sx in (1, -1):
        for sy in (1, -1):
            for sz in (1, -1):
                p = [(sx * h, sy * b, sz * b), (sx * b, sy * h, sz * b), (sx * b, sy * b, sz * h)]
                polys.append(p if sx * sy * sz > 0 else p[::-1])
    k = len(s.v)
    flat(fr, polys, s.region("block", fr), True)
    s.weld = [(k, len(s.v))]
    # vase: rows turned against each other, so the quads are not planar
    d = sp["vase"]
    fr = (_rot(d), np.array(d["at"]))
    n, m = d["seg"]
    verts, uv = [], []
    for j in range(m + 1):
        z = d["h"] * j / m
        r = vase_radius(d, z)
        for i in range(n + 1):
            t = (i + (d["twist"] if j % 2 else 0)) / n
            uv.append((t * 2 * math.pi * d["r"], z))
            verts.append((r * math.cos(2 * math.pi * t), r * math.sin(2 * math.pi * t), z))
    w = n + 1
    faces = [[j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i] for j in range(m) for i in range(n)]
    k = len(s.v)
    s.add(fr, verts, faces, [[uv[i] for i in f] for f in faces], s.island(max(x for x, _ in uv), d["h"]), True, s.region("vase", fr))
    s.weld.append((k, len(s.v)))
    flat(fr, [verts[m * w:m * w + n]], s.region("vase_cap", fr))
    # shell: both halves share one island, the left one mirrored
    d = sp["shell"]
    fr = (_rot(d), np.array(d["at"]))
    n, m = d["seg"]
    xs, zs = np.linspace(-d["half"], d["half"], 2 * n + 1), np.linspace(0, d["h"], m + 1)
    verts = [(x, shell_base(d, x, z), z) for z in zs for x in xs]
    w = 2 * n + 1
    faces = [[j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i] for j in range(m) for i in range(2 * n)]
    left, right = s.region("shell_mirrored", fr), s.region("shell", fr)
    reg = [left if i < n else right for _ in range(m) for i in range(2 * n)]
    s.add(fr, verts, faces, [[(abs(verts[i][0]), verts[i][2]) for i in f] for f in faces], s.island(d["half"], d["h"]), True, reg)
    # rollers: one roughness per band, smooth, hard-edged n-gon caps
    for d in sp["rollers"]:
        fr = (np.eye(3), np.array(d["at"]))
        n, b, r = d["seg"], len(d["rough"]), d["r"]
        ang = [2 * math.pi * i / n + math.pi / 2 for i in range(n + 1)]  # seam on the back
        verts = [((k - b / 2) * d["band"], r * math.cos(t), r * math.sin(t)) for k in range(b + 1) for t in ang]
        w = n + 1
        faces, uvs, reg = [], [], []
        ids = [s.region(f"{d['name']}_{int(round(q * 10))}", fr) for q in d["rough"]]
        for k in range(b):
            for i in range(n):
                faces.append([k * w + i, k * w + i + 1, (k + 1) * w + i + 1, (k + 1) * w + i])
                uvs.append([(x * d["band"], 2 * math.pi * r * (1 - y / n)) for x, y in ((k, i), (k, i + 1), (k + 1, i + 1), (k + 1, i))])
                reg.append(ids[k])
        o = len(s.v)
        s.add(fr, verts, faces, uvs, s.island(b * d["band"], 2 * math.pi * r), True, reg)
        s.weld.append((o, len(s.v)))
        cap = [[(sg * b / 2 * d["band"], r * math.cos(t), r * math.sin(t)) for t in (ang[:-1] if sg > 0 else ang[-2::-1])] for sg in (1, -1)]
        flat(fr, cap, s.region(d["name"] + "_cap", fr))
    # chart: known colours, metals and AO steps on a flat board
    d = sp["chart"]
    fr = (np.eye(3), np.array(d["at"]))
    c, nx, nz = d["cell"], d["cols"], d["rows"]
    grid = [((i - nx / 2) * c, 0, (nz / 2 - j) * c) for j in range(nz + 1) for i in range(nx + 1)]
    faces = [[(j + 1) * (nx + 1) + i, (j + 1) * (nx + 1) + i + 1, j * (nx + 1) + i + 1, j * (nx + 1) + i] for j in range(nz) for i in range(nx)]
    ids = [s.region(f"chart_{i}", fr) for i in range(nx * nz)]
    s.add(fr, grid, faces, [[(grid[i][0] + nx * c / 2, grid[i][2] + nz * c / 2) for i in f] for f in faces], s.island(nx * c, nz * c), False, ids)
    return s


def vase_radius(d, z):
    a, f, p = d["wave"]
    return d["r"] * (1 + a * np.sin(2 * math.pi * f * z / d["h"] + p))


def shell_base(d, x, z):
    return -d["depth"] * np.cos(math.pi * x / (2 * d["half"])) * (1 - d["sag"] * (z / d["h"] - .4) ** 2)


def true_normal(sp, name, p):
    """Outward normal of the real (high) surface at points p (n,3) in the part's own frame."""
    x, y, z = p.T
    if name == "plate":
        gx, gz = np.zeros(len(p)), np.zeros(len(p))
        for a, kx, kz, ph in sp["plate"]["waves"]:
            c = a * np.cos(kx * x + kz * z + ph)
            gx, gz = gx + kx * c, gz + kz * c
        for cx, cz, s, h in sp["plate"]["domes"]:
            e = h * np.exp(-((x - cx) ** 2 + (z - cz) ** 2) / (2 * s * s)) / (s * s)
            gx, gz = gx - (x - cx) * e, gz - (z - cz) * e
        n = np.stack([-gx, -np.ones(len(p)), -gz], 1)
    elif name == "block":
        b = sp["block"]["half"] - sp["block"]["width"]
        n = p - np.clip(p, -b, b)
    elif name == "vase":
        d = sp["vase"]
        a, k, m = d["flute"]
        t = np.arctan2(y, x)
        w = 2 * math.pi * d["wave"][1] / d["h"]
        r = vase_radius(d, z) + a * np.cos(k * t) * np.sin(m * math.pi * z / d["h"])
        rz = d["r"] * d["wave"][0] * w * np.cos(w * z + d["wave"][2]) + a * np.cos(k * t) * np.cos(m * math.pi * z / d["h"]) * m * math.pi / d["h"]
        rt = -a * k * np.sin(k * t) * np.sin(m * math.pi * z / d["h"])
        er, et = np.stack([np.cos(t), np.sin(t)], 1), np.stack([-np.sin(t), np.cos(t)], 1)
        n = np.concatenate([er - (rt / r)[:, None] * et, -rz[:, None]], 1)
    elif name.startswith("shell"):
        d = sp["shell"]
        a, ku, kv, ph = d["ribs"]
        u, q = np.abs(x), math.pi / (2 * d["half"])
        bend = 1 - d["sag"] * (z / d["h"] - .4) ** 2
        fx = d["depth"] * q * np.sin(q * x) * bend + a * ku * np.sin(ku * u) * np.sin(kv * z + ph) * np.sign(x)
        fz = d["depth"] * np.cos(q * x) * 2 * d["sag"] * (z / d["h"] - .4) / d["h"] - a * np.cos(ku * u) * kv * np.cos(kv * z + ph)
        n = np.stack([fx, -np.ones(len(p)), fz], 1)
    elif name.startswith("roll") and not name.endswith("cap"):
        n = np.stack([np.zeros(len(p)), y, z], 1)
    else:
        return None  # flat part: its own face normal
    return n / np.linalg.norm(n, axis=1)[:, None]


def true_material(sp, name, p):
    """(albedo rgb linear, metallic, AO, roughness) arrays for points p."""
    one = np.ones(len(p))
    if name.startswith("chart_"):
        v = sp["chart"]["patches"][int(name[6:])]
        return np.outer(one, v[:3]), one * v[3], one * v[4], one * v[5]
    if name.startswith("roll"):
        d = next(r for r in sp["rollers"] if name.startswith(r["name"]))
        r = .5 if name.endswith("cap") else int(name.split("_")[1]) / 10
        return np.outer(one, d["mat"][:3]), one * d["mat"][3], one, one * r
    m = sp[name.split("_")[0]]["mat"]
    ao = .75 + .25 * np.cos(60 * p[:, 0]) if name == "plate" else one
    return np.outer(one, m[:3]), one * m[3], ao, one * m[4]


def pack(size, res, pad):
    """Shelf packing: the largest px/m at which every island fits. Returns (px_per_m, lower left corners in px)."""
    order = sorted(range(len(size)), key=lambda i: -size[i][1])

    def place(k):
        x, y, row, at = 0, 0, 0, [None] * len(size)
        for i in order:
            w, h = (int(math.ceil(q * k)) + 2 * pad for q in size[i])
            if x + w > res:
                x, y, row = 0, y + row, 0
            if x + w > res or y + h > res:
                return None
            at[i] = (x + pad, y + pad)
            x, row = x + w, max(row, h)
        return at
    lo, hi = 1.0, 1e5
    for _ in range(40):
        k = math.sqrt(lo * hi)
        lo, hi = (k, hi) if place(k) else (lo, k)
    return lo, place(lo)


def build_mesh(sp, res, pad=6):
    """Low mesh with quads and n-gons, UV map and a face attribute 'region'. Returns (object, soup)."""
    s = soup(sp)
    k, at = pack(s.size, res, pad)
    # weld the smooth parts by position so their normals average
    remap = np.arange(len(s.v))
    co = np.array(s.v)
    for a, b in s.weld:
        _, first, inv = np.unique(np.round(co[a:b], 6), axis=0, return_index=True, return_inverse=True)
        remap[a:b] = a + first[inv.ravel()]
    used, new = np.unique(remap, return_inverse=True)
    me = bpy.data.meshes.new("SM_LP")
    me.from_pydata([tuple(v) for v in co[used]], [], [[int(new[i]) for i in f] for f in s.f])
    lay = me.uv_layers.new(name="UVMap")
    lay.data.foreach_set("uv", (np.concatenate([(u * k + at[i]) / res for u, i in zip(s.uv, s.isl)])).astype(np.float32).ravel())
    me.polygons.foreach_set("use_smooth", s.smooth)
    me.attributes.new("region", "INT", "FACE").data.foreach_set("value", s.reg)
    ob = bpy.data.objects.new("SM_LP", me)
    s.px_per_m = k
    return ob, s


def _get(col, attr, k=1, dt=np.float32):
    a = np.empty(len(col) * k, dt)
    col.foreach_get(attr, a)
    return a.reshape(-1, k) if k > 1 else a


def tri_copy(me):
    """(mesh, polygon of each triangle): the very triangles Cycles renders and bakes with, corner normals kept. N-gons get tangents too."""
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    tri, poly = _get(me.loop_triangles, "loops", 3, np.int32).ravel(), _get(me.loop_triangles, "polygon_index", 1, np.int32)
    lay = next((u for u in me.uv_layers if u.active_render), None)
    if not n or lay is None:
        raise ValueError(f"{me.name}: no faces or no UV map")
    out = bpy.data.meshes.new("LP_tri")
    out.vertices.add(len(me.vertices))
    out.vertices.foreach_set("co", _get(me.vertices, "co", 3).ravel())
    out.loops.add(3 * n)
    out.loops.foreach_set("vertex_index", _get(me.loops, "vertex_index", 1, np.int32)[tri])
    out.polygons.add(n)
    out.polygons.foreach_set("loop_start", np.arange(0, 3 * n, 3, dtype=np.int32))
    out.polygons.foreach_set("material_index", _get(me.polygons, "material_index", 1, np.int32)[poly])
    out.update(calc_edges=True)
    out.uv_layers.new(name="UVMap", do_init=False).data.foreach_set("uv", _get(lay.data, "uv", 2)[tri].ravel())
    out.attributes.new("custom_normal", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", _get(me.corner_normals, "vector", 3)[tri].ravel())
    out.update()
    return out, poly


def loop_arrays(me):
    """Corner data of a triangle mesh, 3 per face: position, uv, normal, MikkTSpace tangent and sign."""
    me.calc_tangents(uvmap=me.uv_layers[0].name)
    d = dict(co=_get(me.vertices, "co", 3)[_get(me.loops, "vertex_index", 1, np.int32)], uv=_get(me.uv_layers[0].data, "uv", 2),
             nor=_get(me.corner_normals, "vector", 3), tan=_get(me.loops, "tangent", 3), sgn=_get(me.loops, "bitangent_sign"))
    me.free_tangents()
    return {k: v.reshape(-1, 3, *v.shape[1:]) for k, v in d.items()}


def paint(me, sp, s, res):
    """Maps of the test asset for this very triangulation: normal 0..1 (float), base colour (linear), mask RGBA, coverage."""
    tris, poly = tri_copy(me)
    d = loop_arrays(tris)
    bpy.data.meshes.remove(tris)
    reg = _get(me.attributes["region"].data, "value", 1, np.int32)[poly]
    uvs = d["uv"].astype(float) * res
    uvs[..., 1] = res - uvs[..., 1]
    best = np.full((res, res), -2.5)
    nrm, base, mask = np.zeros((res, res, 3)), np.zeros((res, res, 3)), np.zeros((res, res, 4))
    for t, uv in enumerate(uvs):
        a, b, c = uv
        area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(area) < 1e-9:
            continue
        x0, y0 = np.maximum(np.floor(uv.min(0) - 2).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(uv.max(0) + 2).astype(int) + 1, res)
        X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
        w1 = ((X - a[0]) * (c[1] - a[1]) - (Y - a[1]) * (c[0] - a[0])) / area
        w2 = ((b[0] - a[0]) * (Y - a[1]) - (b[1] - a[1]) * (X - a[0])) / area
        w = np.stack([1 - w1 - w2, w1, w2], -1)
        alt = abs(area) / np.array([np.linalg.norm(c - b), np.linalg.norm(a - c), np.linalg.norm(b - a)])
        dist = (w * alt).min(-1)  # px inside the triangle; negative = outside, used as padding
        ok = dist > best[y0:y1, x0:x1]
        if not ok.any():
            continue
        yy, xx = np.nonzero(ok)
        w = w[ok]
        yy, xx = yy + y0, xx + x0
        P, N, T = (w @ d[k][t].astype(float) for k in ("co", "nor", "tan"))
        r = int(reg[t])
        R, o = s.fr[r]
        local = (P - o) @ R
        n = true_normal(sp, s.names[r], local)
        if n is None:
            f = np.cross(*(np.diff(d["co"][t].astype(float), axis=0)))
            n = np.repeat(f[None] / np.linalg.norm(f), len(P), 0)
        else:
            n = n @ R.T
        M = np.stack([T, d["sgn"][t][0] * np.cross(N, T), N], -1)
        v = np.linalg.solve(M, n[..., None])[..., 0]
        nrm[yy, xx] = v / np.linalg.norm(v, axis=1)[:, None]
        col, met, ao, rough = true_material(sp, s.names[r], local)
        base[yy, xx] = col
        mask[yy, xx] = np.stack([met, ao, np.zeros(len(P)), 1 - rough], 1)
        best[y0:y1, x0:x1][ok] = dist[ok]
    inside = best > -2.5
    if (nrm[best > 0][:, 2] < .05).any():
        raise RuntimeError("test asset: a true normal points below the low surface; change the spec")
    n = px.dilate(nrm, inside, 12)[0]
    n[np.linalg.norm(n, axis=2) < 1e-6] = (0, 0, 1)
    return dict(Normal=n / np.linalg.norm(n, axis=2, keepdims=True) * .5 + .5, BaseColor=px.dilate(base, inside, 12)[0],
                MaskMap=px.dilate(mask, inside, 12)[0], inside=best > 0)


# ---------- capture ----------
def tex_node(nt, path, data):
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(path, check_existing=False)
    n.image.colorspace_settings.name = "Non-Color" if data else "sRGB"
    n.image.alpha_mode = "CHANNEL_PACKED"  # smoothness lives in alpha: never let it multiply the other channels
    n.interpolation = "Linear"
    return n


class Look:
    """Preview material built from the delivered maps, able to show each channel as a number."""

    def __init__(self, name, maps):
        self.mat = bpy.data.materials.new("LP_" + name)
        nt = self.mat.node_tree
        nt.nodes.clear()
        new, link = nt.nodes.new, nt.links.new
        self.nt, self.out, self.em = nt, new("ShaderNodeOutputMaterial"), new("ShaderNodeEmission")
        self.bsdf = b = new("ShaderNodeBsdfPrincipled")
        geo, sep = new("ShaderNodeNewGeometry"), new("ShaderNodeSeparateColor")

        def value(v, kind="ShaderNodeValue"):
            n = new(kind)
            n.outputs[0].default_value = v
            return n.outputs[0]
        self.images = []

        def tex(key, data):
            n = tex_node(nt, maps[key], data)
            self.images.append(n.image)
            return n
        alb = tex("BaseColor", False).outputs["Color"] if "BaseColor" in maps else value((1, 1, 1, 1), "ShaderNodeRGB")
        if "MaskMap" in maps:
            m = tex("MaskMap", True)
            link(m.outputs["Color"], sep.inputs[0])
            met, ao, smo = sep.outputs[0], sep.outputs[1], m.outputs["Alpha"]
        else:
            met, ao, smo = value(0.0), value(1.0), value(.5)
        com = new("ShaderNodeCombineColor")
        for i, k in enumerate((met, ao, smo)):
            link(k, com.inputs[i])

        def attr(n, out="Fac"):
            a = new("ShaderNodeAttribute")
            a.attribute_name = n
            return a.outputs[out]

        def world(v, kind):
            t = new("ShaderNodeVectorTransform")
            t.vector_type, t.convert_from, t.convert_to = kind, "OBJECT", "WORLD"
            link(v, t.inputs[0])
            return t.outputs[0]

        def vec(op, *a):
            n = new("ShaderNodeVectorMath")
            n.operation = op
            for s, v in zip([n.inputs[0], n.inputs[3]] if op == "SCALE" else n.inputs, a):
                if hasattr(v, "node"):
                    link(v, s)
                else:
                    s.default_value = v
            return n.outputs[0]
        nor = cyc = geo.outputs["Normal"]
        tan, sgn = attr("lp_tan", "Vector"), attr("lp_sgn")
        if "Normal" in maps:
            c, nm, xyz = tex("Normal", True).outputs["Color"], new("ShaderNodeNormalMap"), new("ShaderNodeSeparateXYZ")
            link(c, nm.inputs["Color"])
            cyc = nm.outputs["Normal"]
            # MikkTSpace: normal and tangent interpolated and NOT normalised, as the baker writes and engines read. The Normal Map
            # node of Cycles 5.3 normalises the normal first, so it is off by 1-2 degrees where the low normals bend strongly.
            link(vec("MULTIPLY_ADD", c, (2, 2, 2), (-1, -1, -1)), xyz.inputs[0])
            n, sy = attr("lp_nor", "Vector"), new("ShaderNodeMath")
            sy.operation = "MULTIPLY"
            link(sgn, sy.inputs[0])
            link(xyz.outputs[1], sy.inputs[1])
            v = vec("ADD", vec("SCALE", tan, xyz.outputs[0]), vec("SCALE", vec("CROSS_PRODUCT", n, tan), sy.outputs[0]))
            nor = vec("NORMALIZE", world(vec("ADD", v, vec("SCALE", n, xyz.outputs[2])), "NORMAL"))
        self.src = dict(pos=geo.outputs["Position"], nrm=nor, nrc=cyc, vnr=geo.outputs["Normal"], alb=alb, msk=com.outputs[0],
                        tan=world(tan, "VECTOR"), sgn=sgn, reg=attr("lp_reg"))
        inv = new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        link(smo, inv.inputs[1])
        for k, v in (("Base Color", alb), ("Metallic", met), ("Roughness", inv.outputs[0])):
            link(v, b.inputs[k])
        if "Normal" in maps:
            link(nor, b.inputs["Normal"])
        if "Emissive" in maps:
            link(tex("Emissive", False).outputs["Color"], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = 1.0
        self.mix = new("ShaderNodeMixShader")  # engines multiply indirect light by the AO map: same here
        link(ao, self.mix.inputs[0])
        link(b.outputs[0], self.mix.inputs[2])
        s = self.scale = new("ShaderNodeVectorMath")  # (v - a) * b keeps values positive for the film
        s.operation = "MULTIPLY_ADD"
        link(s.outputs[0], self.em.inputs["Color"])

    def show(self, view, mul=1.0, add=0.0):
        self.nt.links.new(self.src[view], self.scale.inputs[0])
        self.scale.inputs[1].default_value, self.scale.inputs[2].default_value = [mul] * 3, [add] * 3
        self.nt.links.new(self.em.outputs[0], self.out.inputs["Surface"])

    def lit(self, ambient, dist):
        self.bsdf.distribution = dist
        self.nt.links.new((self.mix if ambient else self.bsdf).outputs[0], self.out.inputs["Surface"])


class Stage:
    """A scene of its own, so the open file keeps its settings. Objects are temporary copies."""

    def __init__(self, obs, looks, regions, w, h, tmp):
        self.w, self.h, self.tmp = w, h, tmp
        sc = self.sc = bpy.data.scenes.new("LP_Stage")
        sc.render.engine = "CYCLES"
        sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100
        sc.render.film_transparent, sc.render.use_compositing, sc.render.use_sequencer = True, False, False
        c = sc.cycles
        c.device, c.use_adaptive_sampling, c.use_denoising = "CPU", False, False
        c.pixel_filter_type, c.filter_width, c.max_bounces = "GAUSSIAN", .01, 1
        c.sample_clamp_direct = c.sample_clamp_indirect = 0
        im = sc.render.image_settings
        if hasattr(im, "media_type"):
            im.media_type = "IMAGE"
        im.file_format, im.color_mode, im.color_depth = "OPEN_EXR", "RGBA", "32"
        sc.view_settings.view_transform = "Standard"
        self.world = sc.world = bpy.data.worlds.new("LP_World")
        self.bg = next(n for n in self.world.node_tree.nodes if n.type == "BACKGROUND")
        self.sun = bpy.data.objects.new("LP_Sun", bpy.data.lights.new("LP_Sun", "SUN"))
        self.cam = sc.camera = bpy.data.objects.new("LP_Cam", bpy.data.cameras.new("LP_Cam"))
        sc.collection.objects.link(self.sun)
        sc.collection.objects.link(self.cam)
        self.looks, self.obs = looks, []
        for ob, reg in zip(obs, regions):
            src = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
            me, poly = tri_copy(src)
            ids = reg(src)[poly].astype(np.float32)
            slots = [m.name if m else "" for m in src.materials] or [""]
            bpy.data.meshes.remove(src)
            o = bpy.data.objects.new("LP_" + ob.name, me)
            o.matrix_world = ob.matrix_world.copy()
            sc.collection.objects.link(o)
            for k in ("diffuse", "glossy", "transmission", "volume_scatter", "shadow"):
                setattr(o, "visible_" + k, False)  # no self shadow, no bounce: the material alone is compared
            for sl in slots:
                me.materials.append(looks[sl if sl in looks else next(iter(looks))].mat)
            d = loop_arrays(me)
            me.attributes.new("lp_tan", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", d["tan"].ravel())
            me.attributes.new("lp_nor", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", d["nor"].ravel())
            me.attributes.new("lp_sgn", "FLOAT", "CORNER").data.foreach_set("value", d["sgn"].ravel())
            me.attributes.new("lp_reg", "FLOAT", "FACE").data.foreach_set("value", ids)
            self.obs.append(o)
        bpy.context.view_layer.update()

    def aim(self, cam):
        f, up = Vector(cam["fwd"]).normalized(), Vector(cam["up"])
        r = f.cross(up).normalized()
        self.cam.matrix_world = Matrix.Translation(cam["pos"]) @ Matrix([r, r.cross(f), -f]).transposed().to_4x4()
        d = self.cam.data
        d.sensor_fit, d.clip_start, d.clip_end = "VERTICAL", cam["near"], cam["far"]
        if cam["ortho"] > 0:
            d.type, d.ortho_scale = "ORTHO", cam["ortho"] * 2
        else:
            d.type, d.angle_y = "PERSP", math.radians(cam["fov"])

    def light(self, li):
        """Unity shades albedo * I * cos (/ d^2), Blender albedo / pi * E * cos; a lamp of P watts sends P / (4 pi) per steradian."""
        kind = li.get("type", "sun")
        d = self.sun.data
        d.type = kind.upper()
        d = self.sun.data  # another class after the type change
        if kind == "sun":
            d.angle, d.energy = 0, li["intensity"] * math.pi
        else:
            d.shadow_soft_size, d.energy = 0, li["intensity"] * 4 * math.pi ** 2
            if kind == "spot":
                d.spot_size, d.spot_blend = math.radians(li["angle"]), 0
        f = Vector(li["dir"]).normalized()
        self.sun.matrix_world = Matrix.Translation(li.get("pos", (0, 0, 0))) @ (-f).to_track_quat("Z", "Y").to_matrix().to_4x4()
        self.sun.hide_render = li["intensity"] <= 0
        a = li["ambient"]
        self.bg.inputs["Color"].default_value, self.bg.inputs["Strength"].default_value = (1, 1, 1, 1), a

    def shoot(self, samples):
        self.sc.cycles.samples = samples
        p = os.path.join(self.tmp, "shot.exr")
        self.sc.render.filepath = p
        bpy.ops.render.render(scene=self.sc.name, write_still=True)
        im = bpy.data.images.load(p, check_existing=False)
        try:
            im.colorspace_settings.name = "Non-Color"
            a = np.empty(self.w * self.h * 4, np.float32)
            im.pixels.foreach_get(a)
        finally:
            bpy.data.images.remove(im)
            os.remove(p)
        a = a.reshape(self.h, self.w, 4)[::-1]
        return np.where(a[..., 3:] > .5, a[..., :3], np.nan).astype(np.float32)

    def view(self, name, size, mid):
        m, k = (.25 / size, .5) if name == "pos" else (.25, .5) if name in ("nrm", "nrc", "vnr", "tan", "sgn") else (1, 0)
        for lo in self.looks.values():
            if name == "pos":
                lo.show(name, m, 0)
                lo.scale.inputs[2].default_value = [k - m * c for c in mid]
            else:
                lo.show(name, m, k)
        a = (self.shoot(1) - k) / m
        return a + np.array(mid, np.float32) if name == "pos" else a

    def close(self):
        for o in self.obs:
            me = o.data
            bpy.data.objects.remove(o)
            bpy.data.meshes.remove(me)
        for o, col in ((self.sun, bpy.data.lights), (self.cam, bpy.data.cameras)):
            d = o.data
            bpy.data.objects.remove(o)
            col.remove(d)
        bpy.data.scenes.remove(self.sc)
        bpy.data.worlds.remove(self.world)
        for lo in self.looks.values():
            bpy.data.materials.remove(lo.mat)
            for im in lo.images:
                bpy.data.images.remove(im)


def cameras(lo, hi, test):
    """Fixed cameras from the bounds. Test: two perspective views and one orthographic; own asset: four around it."""
    mid, size = (lo + hi) / 2, float(np.linalg.norm(hi - lo))

    def cam(name, yaw, pitch, fov=30.0, ortho=0.0, fill=1.0):
        y, p = math.radians(yaw), math.radians(pitch)
        f = np.array([math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), -math.sin(p)])
        dist = size * (3 if ortho else .5 * fill / math.sin(math.radians(fov / 2)))
        return dict(name=name, pos=(mid - f * dist).tolist(), fwd=f.tolist(), up=[0.0, 0.0, 1.0], fov=fov, ortho=float(ortho),
                    near=float(max(dist - size, size * .05)), far=float(dist + size))
    if test:
        return [cam("front", 0, 4, fill=.62), cam("side", 28, 18, fill=.62), cam("flat", 0, 0, ortho=(hi - lo)[2] * .54)]
    return [cam("front", 30, 15), cam("right", 120, 15), cam("back", 210, 15), cam("left", 300, 15)]


LIGHTS = [dict(name="key", dir=[.55, .7, -.6], intensity=2.0, ambient=0.0), dict(name="top", dir=[0.0, .8, -.6], intensity=2.0, ambient=0.0),
          dict(name="amb", dir=[0.0, 0.0, -1.0], intensity=0.0, ambient=.5)]


def lamps(mid, size):
    """A point and a spot light in front of the asset: they prove the conversion of light units."""
    at = [mid[0] - .1 * size, mid[1] - 1.2 * size, mid[2] + .3 * size]
    aim = (np.array(mid) - at).tolist()
    return [dict(name="point", type="point", dir=aim, pos=at, intensity=3 * size ** 2, ambient=0.0, range=100 * size),
            dict(name="spot", type="spot", dir=aim, pos=at, intensity=3 * size ** 2, ambient=0.0, range=100 * size, angle=120.0)]


def capture(obs, looks, regions, cams, lights, views, size, mid, w, h, out, samples=16):
    """Render the views of every camera into out/<camera>.<view>.npy."""
    os.makedirs(out, exist_ok=True)
    st = Stage(obs, looks, regions, w, h, out)
    try:
        for c in cams:
            st.aim(c)
            for v in views:
                np.save(os.path.join(out, f"{c['name']}.{v}.npy"), st.view(v, size, mid))
            for li in lights:
                st.light(li)
                for dist, tail in (("MULTI_GGX", ""), ("GGX", "_ss"))[:1 if li["ambient"] > 0 else 2]:
                    for lo in looks.values():
                        lo.lit(li["ambient"] > 0, dist)
                    np.save(os.path.join(out, f"{c['name']}.lit_{li['name']}{tail}.npy"), st.shoot(samples if li["ambient"] > 0 else 1))
    finally:
        st.close()


# ---------- cases of the known-answer asset ----------
def save_maps(maps, folder, name, edits=(), only=None):
    """Write contract maps (or just the ones in `only`); edits are 'Map:op' faults or source formats. Returns [(map, file)] of all."""
    os.makedirs(folder, exist_ok=True)
    ops = {}
    for e in edits:
        k, op = e.split(":")
        ops.setdefault(k, []).append(op)
    files = []
    for key in ("BaseColor", "Normal", "MaskMap"):
        a, o = np.array(maps[key]), ops.get(key, [])
        bits, dither = (16, False) if key == "Normal" else (8, False)
        if key == "BaseColor":
            a = px.srgb(a)
        for q in o:
            if q == "flip_green":
                a[..., 1] = 1 - a[..., 1]
            elif q in ("8", "8d", "16"):
                bits, dither = int(q.rstrip("d")), q.endswith("d")
            elif q == "rough_alpha":
                a[..., 3] = 1 - a[..., 3]
            elif q == "orm":  # glTF layout of bake_maps.py --pack-orm: R AO, G roughness, B metallic, alpha 1
                a = np.stack([a[..., 1], 1 - a[..., 3], a[..., 0], np.ones(a.shape[:2])], -1)
            else:
                raise ValueError(f"unknown map edit {key}:{q}")
        f = f"T_{name}_{key}.png"
        if only is None or key in only:
            px.save(os.path.join(folder, f), a, bits, dither)
        files.append((key, f))
    return files


def export_fbx(obs, path, kw):
    """Export exactly these objects; selection and active object are put back."""
    vl = bpy.context.view_layer
    keep, act = [o for o in vl.objects if o.select_get()], vl.objects.active
    try:
        bx.select_only(obs)
        if bpy.ops.export_scene.fbx(filepath=path, **kw) != {"FINISHED"} or not os.path.isfile(path):
            raise RuntimeError(f"FBX export failed: {path}")
    finally:
        bx.select_only(keep, act)


def triangulate(ob):
    """Copy with the triangulation frozen before the bake (modifier, shortest diagonal), custom normals kept."""
    c = ob.copy()
    c.data = ob.data.copy()
    bpy.context.scene.collection.objects.link(c)
    m = c.modifiers.new("tri", "TRIANGULATE")
    m.quad_method = "SHORTEST_DIAGONAL"
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(c.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    old = c.data
    c.modifiers.clear()
    c.data = me
    bpy.data.meshes.remove(old)
    return c


def weighted(ob):
    """Copy of the object with face-weighted custom normals."""
    c = ob.copy()
    c.data = ob.data.copy()
    bpy.context.scene.collection.objects.link(c)
    m = c.modifiers.new("wn", "WEIGHTED_NORMAL")
    m.keep_sharp = True
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(c.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    old = c.data
    c.modifiers.clear()
    c.data = me
    bpy.data.meshes.remove(old)
    return c


def _over(items):
    out = []
    for e in items:
        left, v = e.split("=", 1)
        t, k = left.split(".", 1)
        out.append(dict(target=t, key=k, value=v))
    return out


def manifest(folder, asset, fbx, slot, files, over):
    m = dict(schema=1, asset=asset, model=fbx, rig=False,
             materials=[dict(name=slot, textures=[dict(map=k, file=f) for k, f in files])], overrides=over)
    with open(os.path.join(folder, "art_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, indent=1)


def run_test(out, seed, res, cases, w, h, case_file=""):
    sp = spec(seed)
    with open(case_file or os.path.join(HERE, "parity_cases.json"), encoding="utf-8") as f:
        table = json.load(f)["cases"]
    if cases:
        bad = set(cases) - {c["name"] for c in table}
        if bad:
            raise ValueError(f"unknown cases {sorted(bad)}; see parity_cases.json")
        table = [c for c in table if c["name"] in cases or c["name"] == "base"]
    quad, s = build_mesh(sp, res)
    bpy.context.scene.collection.objects.link(quad)
    quad.data.materials.append(bpy.data.materials.new("M_LP"))
    low, made = {"quad": quad}, {}

    def mesh(k):
        if k not in low:
            low[k] = {"tri": lambda: triangulate(quad), "wn_quad": lambda: weighted(quad), "wn_tri": lambda: triangulate(mesh("wn_quad"))}[k]()
        return low[k]

    def region(me):
        return _get(me.attributes["region"].data, "value", 1, np.int32)
    co = np.array([v.co for v in quad.data.vertices])
    lo, hi = co.min(0), co.max(0)
    size, mid = float(np.linalg.norm(hi - lo)), ((lo + hi) / 2).tolist()
    cams, lights = cameras(lo, hi, True), LIGHTS + lamps(mid, size)
    preset = fbx_preset(contract())
    jobs = []
    try:
        for c in table:
            kind = c.get("mesh", "tri")
            ob = mesh(kind)
            if kind not in made:
                made[kind] = paint(ob.data, sp, s, res)
                looks = {"": Look("ref", {k: os.path.join(out, "blender", kind, f) for k, f in
                                          save_maps(made[kind], os.path.join(out, "blender", kind), "LP")})}
                full = kind == "tri"
                capture([ob], looks, [region], cams, lights if full else [], DATA_VIEWS if full else ("pos", "nrm", "vnr", "tan", "sgn", "reg"),
                        size, mid, w, h, os.path.join(out, "blender", kind))
            d = os.path.join(out, "src", c["name"])
            own = {"BaseColor", "Normal", "MaskMap"} if "slots" in c else {e.split(":")[0] for e in c.get("maps", [])} | {e.split(".")[0] for e in c.get("over", [])} | ({"Normal"} if kind != "tri" else set())
            files = [(k, f if c["name"] == "base" or k in own else "../base/" + f)
                     for k, f in save_maps(made[kind], d, "LP", c.get("maps", []), None if c["name"] == "base" else own)]
            ob.name = ob.data.name = "SM_LP"
            export_fbx([ob], os.path.join(d, "SM_LP.fbx"), fbx_preset({"fbx_static": {**preset, **c.get("fbx", {})}}))
            ob.name = ob.data.name = "LP_" + kind
            job = {}
            if "slots" in c:  # a material wired by hand, importer as Unity creates it: no manifest, so ArtImport stays out
                for k, f in files:
                    os.replace(os.path.join(d, f), os.path.join(d, c["rename"][k]))
                job = dict(slots=[dict(property=p, file=c["rename"][k]) for p, k in c["slots"].items()],
                           floats=[dict(key=k, value=str(v)) for k, v in c.get("floats", {}).items()])
            else:
                manifest(d, "LP", "SM_LP.fbx", "M_LP", files, _over(c.get("over", [])))
            jobs.append(dict(job, name=c["name"], group=c["group"], src=d, ref=kind, views=c["views"], mips=c.get("mips", False),
                             expect=c.get("expect", ""), note=c.get("note", "")))
    finally:
        for o in low.values():
            me = o.data
            bpy.data.objects.remove(o)
            bpy.data.meshes.remove(me)
    names = [dict(id=i, name=n) for i, n in s.names.items()]
    return dict(kind="test", spec=sp, frames={str(i): [[list(map(float, r)) for r in R], list(map(float, t))] for i, (R, t) in s.fr.items()},
                px_per_m=round(s.px_per_m, 1)), jobs, cams, names, size, mid, (hi - lo).tolist(), lights


# ---------- own asset ----------
def find_maps(folder, stems):
    """First stem with T_<stem>_<Map> files wins."""
    have = {os.path.splitext(f)[0]: f for f in os.listdir(folder)}
    for st in stems:
        hit = {m["map"]: os.path.join(folder, have[f"T_{st}_{m['map']}"]) for m in contract()["maps"] if f"T_{st}_{m['map']}" in have}
        if hit:
            return hit
    raise FileNotFoundError(f"no contract textures in {folder}: expected T_<name>_BaseColor/_Normal/_MaskMap with <name> one of {stems}")


def run_own(out, objects, maps, fbx, name, w, h):
    obs = bx.objects(objects)
    for o in obs:
        if o.data.uv_layers and not o.data.uv_layers[0].active_render:
            raise ValueError(f"{o.name}: the maps use another UV map than the first one, but Unity reads the first ({o.data.uv_layers[0].name}): reorder or delete")
    name = name or re.sub(r"^SM_", "", obs[0].name)
    slots = {sl.material.name if sl.material else "" for o in obs for sl in o.material_slots} or {""}
    stems = [name] + [re.sub(r"^SM_", "", o.name) for o in obs]
    sets = {sl: find_maps(bpy.path.abspath(maps), ([re.sub(r"^M_", "", sl)] if sl else []) + stems) for sl in slots}
    co = np.concatenate([np.array([o.matrix_world @ v.co for v in o.data.vertices]) for o in obs])
    lo, hi = co.min(0), co.max(0)
    size, mid = float(np.linalg.norm(hi - lo)), ((lo + hi) / 2).tolist()
    cams = cameras(lo, hi, False)
    names, regions = [], []
    for o in obs:  # region = object x material slot
        base = len(names)
        n = max(len(o.material_slots), 1)
        names += [dict(id=base + i + 1, name=o.name + (":" + o.material_slots[i].name if n > 1 else "")) for i in range(n)]

        def reg(me, base=base):
            return _get(me.polygons, "material_index", 1, np.int32) + base + 1
        regions.append(reg)
    d = os.path.join(out, "src", "asset")
    os.makedirs(d, exist_ok=True)
    looks = {sl: Look(sl or name, m) for sl, m in sets.items()}
    capture(obs, looks, regions, cams, LIGHTS, [v for v in DATA_VIEWS if v != "nrc"], size, mid, w, h, os.path.join(out, "blender", "asset"))
    if fbx:
        shutil.copy2(bpy.path.abspath(fbx), os.path.join(d, f"SM_{name}.fbx"))
    else:
        export_fbx(obs, os.path.join(d, f"SM_{name}.fbx"), fbx_preset(contract()))
    mats = []
    for sl, m in sets.items():
        for f in m.values():
            shutil.copy2(f, d)
        mats.append(dict(name=sl, textures=[dict(map=k, file=os.path.basename(f)) for k, f in m.items()]))
    with open(os.path.join(d, "art_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(dict(schema=1, asset=name, model=f"SM_{name}.fbx", rig=False, materials=mats, overrides=[]), f, indent=1)
    job = dict(name="asset", group="asset", src=d, ref="asset", mips=False, expect="", note="",
               views=["pos", "nrm", "vnr", "tan", "sgn", "alb", "msk"] + ["lit_" + li["name"] for li in LIGHTS])
    return dict(kind="asset", name=name), [job], cams, names, size, mid, (hi - lo).tolist(), LIGHTS


def run(out="", test=None, cases=None, case_file="", objects=None, maps="", fbx="", name="", res=1024, size=(960, 540), **_):
    if not out:
        raise ValueError("--out is required")
    out = os.path.abspath(bpy.path.abspath(out))
    os.makedirs(out, exist_ok=True)
    bx.object_mode()
    w, h = size
    if test is not None:
        meta, jobs, cams, names, big, mid, dims, lights = run_test(out, int(test), res, cases, w, h, case_file)
    else:
        if not maps:
            raise ValueError("--maps <texture folder> is required for an own asset (or use --test 1)")
        meta, jobs, cams, names, big, mid, dims, lights = run_own(out, objects, maps, fbx, name, w, h)
    job = dict(schema=1, blender=bpy.app.version_string, width=w, height=h, axis=AXIS, size=big, mid=mid, dims=dims, cameras=cams, lights=lights,
               regions=names, cases=jobs, asset=meta)
    with open(os.path.join(out, "parity.json"), "w", encoding="utf-8") as f:
        json.dump(job, f, indent=1)
    return {"ok": True, "job": os.path.join(out, "parity.json"), "cases": [j["name"] for j in jobs], "regions": len(names),
            "size_m": round(big, 4)}


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--out", required=True, help="work folder")
    p.add_argument("--test", type=int, default=None, help="seed of the known-answer asset")
    p.add_argument("--cases", nargs="*", default=None, help="names from parity_cases.json (default all)")
    p.add_argument("--case-file", default="", help="another list of experiments")
    p.add_argument("--objects", nargs="*", default=None, help="own low mesh objects")
    p.add_argument("--maps", default="", help="folder with the contract textures of the own asset")
    p.add_argument("--fbx", default="", help="already exported FBX to check instead of a fresh export")
    p.add_argument("--name", default="", help="asset name in T_<name>_<Map>")
    p.add_argument("--res", type=int, default=1024, help="test asset texture size")
    p.add_argument("--size", nargs=2, type=int, default=(960, 540), help="picture size")
    bx.cli(run, p)
