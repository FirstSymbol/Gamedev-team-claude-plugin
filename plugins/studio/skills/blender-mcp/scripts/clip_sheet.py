"""Picture sheet and true-speed GIF of an animation clip: poses from side, front and game camera, silhouettes, arcs, close-ups of the worst joints, graphs.

Runs clip_check first and shows what it found, so numbers and pictures belong together. Left limbs are blue, right limbs orange.
Rows of the sheet: side, front, game view, silhouettes (same frames; blue and orange bars = left and right foot on the floor), arcs (one dot per frame: dots
close together = slow), close-ups of the worst places (before, at, after), graphs (heights with contact bars, joint angles, speed).
Usage:
  blender -b rig.blend -P clip_sheet.py -- --rig GAME_RIG --action A_Hero_Walk --out sheets/walk.png
  blender -b --factory-startup -P clip_sheet.py -- --file hero_walk.fbx --all --out sheets/hero.png
  MCP: import clip_sheet; print(clip_sheet.run(rig="GAME_RIG", action="A_Hero_Walk", out="C:/tmp/walk.png"))
The GIF next to the sheet plays at the clip's real speed. In an in-place cycle the floor moves with the measured ground speed: a foot that
slides in the game slides on the squares here. --view YAW PITCH sets the game camera (0 = from the front, 90 = from the character's right,
180 = from behind), --camera NAME takes the direction of a scene camera.
"""
import math
import os
import struct
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _pix as px  # noqa: E402
import clip_check as cc  # noqa: E402

LEFT, RIGHT, MID = (0.20, 0.47, 0.86), (0.93, 0.50, 0.13), (0.70, 0.70, 0.72)
COL = {"L": (0.40, 0.65, 1.0), "R": (1.0, 0.62, 0.25), "head": (0.55, 0.9, 0.5), "hips": (0.95, 0.95, 0.95), "hand.L": (0.15, 0.85, 0.95), "hand.R": (1.0, 0.85, 0.2)}
BACK, RED, YELLOW, GREEN = 0.17, (1.0, 0.35, 0.3), (1.0, 0.85, 0.3), (0.45, 0.9, 0.5)
WIDE = 2560  # sheet width; the long edge stays below 2576


# ---------------------------------------------------------------------------------------------- views
def view(yaw, pitch):
    """Rows right, up, towards the viewer, in character axes (x right, y forward, z up). yaw 0 = seen from the front, 90 = from the character's right."""
    a, b = math.radians(yaw), math.radians(min(max(pitch, -89.0), 89.0))
    back = np.array([math.sin(a) * math.cos(b), math.cos(a) * math.cos(b), math.sin(b)])
    right = np.array([-back[1], back[0], 0.0]) / math.cos(b)
    return np.stack([right, np.cross(back, right), back])


VIEWS = {"side": view(90, 7), "front": view(0, 7)}


# ---------------------------------------------------------------------------------------------- the figure
class Figure:
    """Evaluated body as plain arrays in character space (leg length 1, floor at 0). Rigs without a mesh are drawn as sticks."""

    def __init__(self, S, rig, objs):
        self.S, self.rig, self.objs, self.topo = S, rig, objs, None
        names, par, B = S["names"], S["parent"], S["B"]
        side = np.zeros(len(names), int)
        for r, i in B.items():
            if r[-2:] in (".L", ".R"):
                side[i] = 1 if r.endswith("L") else 2
        for i in range(len(names)):  # helpers and fingers take the side of the next role bone above them
            k = i
            while k >= 0 and not side[k]:
                k = int(par[k])
            side[i] = side[k] if k >= 0 else 0
        self.side = {n: int(s) for n, s in zip(names, side)}
        self.palette = np.array([MID, LEFT, RIGHT])

    def _topology(self, dg):
        loops, starts, totals, smooth, colour, count, base = [], [], [], [], [], [], 0
        for o in self.objs:
            ev = o.evaluated_get(dg)
            me = ev.to_mesh()
            n, m, p = len(me.vertices), len(me.loops), len(me.polygons)
            a, b, c, d = np.empty(m, np.int32), np.empty(p, np.int32), np.empty(p, np.int32), np.empty(p, bool)
            me.loops.foreach_get("vertex_index", a)
            me.polygons.foreach_get("loop_start", b)
            me.polygons.foreach_get("loop_total", c)
            me.polygons.foreach_get("use_smooth", d)
            w = np.zeros((n, 3))
            if o.parent_type == "BONE" and o.parent == self.rig:
                w[:, self.side.get(o.parent_bone, 0)] = 1
            else:
                gs = [self.side.get(g.name) for g in o.vertex_groups]
                for v in me.vertices:
                    for g in v.groups:
                        if g.group < len(gs) and gs[g.group] is not None:
                            w[v.index, gs[g.group]] += g.weight
                w[w.sum(1) == 0, 0] = 1
            ev.to_mesh_clear()
            loops.append(a + base)
            starts.append(b + sum(len(x) for x in loops[:-1]))
            totals.append(c)
            smooth.append(d)
            colour.append((w / w.sum(1, keepdims=True)) @ self.palette)
            count.append(n)
            base += n
        self.topo = dict(loops=np.concatenate(loops), starts=np.concatenate(starts), totals=np.concatenate(totals), smooth=np.concatenate(smooth), colour=np.concatenate(colour), count=count)

    def points(self, dg, i):
        """Vertices at sample i (N, 3); builds or renews the topology."""
        if not self.objs:
            return self._sticks(i)
        out = []
        for o in self.objs:
            ev = o.evaluated_get(dg)
            me = ev.to_mesh()
            v = np.empty(len(me.vertices) * 3, np.float32)
            me.vertices.foreach_get("co", v)
            ev.to_mesh_clear()
            M = np.array(ev.matrix_world)
            out.append(v.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
        if self.topo is None or [len(v) for v in out] != self.topo["count"]:
            self._topology(dg)
        return (np.concatenate(out) @ self.S["axes"].T - self.S["zero"]) / self.S["leg_scene"]

    def _sticks(self, i):
        S = self.S
        use = [k for k in range(len(S["names"])) if S["deform"][k] or k in S["B"].values()]
        a, b = S["P"][i][use], S["E"][i][use]
        d = b - a
        n = np.linalg.norm(d, axis=1, keepdims=True)
        d = d / np.maximum(n, 1e-9)
        x = np.cross(d, np.where(np.abs(d[:, 2:]) < 0.8, [[0, 0, 1.0]], [[0, 1.0, 0]]))
        x /= np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)
        y = np.cross(d, x)
        r = np.clip(0.12 * n, 0.012, 0.05)
        c = a + 0.18 * (b - a)
        pts = np.stack([a, c + r * x, c + r * y, c - r * x, c - r * y, b], 1)
        if self.topo is None:
            f = np.array([(0, 2, 1), (0, 3, 2), (0, 4, 3), (0, 1, 4), (5, 1, 2), (5, 2, 3), (5, 3, 4), (5, 4, 1)])
            t = (f[None] + 6 * np.arange(len(use))[:, None, None]).reshape(-1)
            p = len(t) // 3
            self.topo = dict(loops=t.astype(np.int32), starts=np.arange(p, dtype=np.int32) * 3, totals=np.full(p, 3, np.int32), smooth=np.zeros(p, bool),
                             colour=np.repeat(self.palette[[self.side[S["names"][k]] for k in use]], 6, 0), count=[6 * len(use)])
        return pts.reshape(-1, 3)

    def mesh(self, co, black=False):
        t = self.topo
        me = bpy.data.meshes.new("clip_sheet_tmp")
        me.vertices.add(len(co))
        me.loops.add(len(t["loops"]))
        me.polygons.add(len(t["starts"]))
        me.vertices.foreach_set("co", np.asarray(co, np.float32).ravel())
        me.loops.foreach_set("vertex_index", t["loops"])
        me.polygons.foreach_set("loop_start", t["starts"])
        me.polygons.foreach_set("loop_total", t["totals"])
        me.polygons.foreach_set("use_smooth", t["smooth"])
        paint(me, np.zeros_like(t["colour"]) if black else t["colour"])
        me.update(calc_edges=True)
        return me


def paint(me, rgb):
    c = np.ones((len(rgb), 4), np.float32)
    c[:, :3] = rgb
    at = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    at.data.foreach_set("color", c.ravel())
    me.color_attributes.active_color = at
    me.color_attributes.render_color_index = me.color_attributes.active_color_index


def floor_mesh(half=(0.8, 1.1), cell=0.2, shift=(0.0, 0.0)):
    """Checker board on z = 0, squares moved by `shift` (character axes) under a fixed frame."""
    V, F, C = [], [], []

    def cuts(h, s):
        k = np.arange(math.floor((-h - s) / cell), math.ceil((h - s) / cell) + 1)
        e = np.clip(k * cell + s, -h, h)
        return [(int(k[i]), float(e[i]), float(e[i + 1])) for i in range(len(k) - 1) if e[i + 1] - e[i] > 1e-6]
    for i, x0, x1 in cuts(half[0], shift[0]):
        for j, y0, y1 in cuts(half[1], shift[1]):
            F.append(tuple(range(len(V), len(V) + 4)))
            V += [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)]
            C += [(0.36, 0.37, 0.39) if (i + j) % 2 else (0.27, 0.28, 0.30)] * 4
    me = bpy.data.meshes.new("clip_sheet_tmp")
    me.from_pydata(V, [], F)
    paint(me, np.array(C))
    return me


def floor_size(V, half):
    """Half sizes (x, y) of a floor that stays inside a tile of this half width, and how far below its middle it reaches."""
    if abs(V[1][2]) > 0.98:  # seen from the side or the front: a band as wide as the tile
        d = 0.45
        hx, hy = (d, half) if abs(V[0][0]) < 0.5 else (half, d)
    else:
        hx = hy = half / (abs(V[0][0]) + abs(V[0][1]))
    return (hx, hy), abs(V[1][0]) * hx + abs(V[1][1]) * hy


# ---------------------------------------------------------------------------------------------- the stage
class Stage:
    """Private scene with an orthographic camera that looks along -Z; figures are placed by their matrices. Nothing of the open file is touched."""

    def __init__(self, tmp):
        self.tmp, self.meshes, self.objs = tmp, [], []
        sc = self.sc = bpy.data.scenes.new("clip_sheet_tmp")
        r = sc.render
        r.engine, r.film_transparent, r.resolution_percentage = "BLENDER_WORKBENCH", True, 100
        r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = "PNG", "RGBA", "8"
        r.use_compositing = r.use_sequencer = False
        sc.view_settings.view_transform = "Standard"
        sh = sc.display.shading
        sh.light, sh.color_type, sh.show_cavity, sh.cavity_type = "STUDIO", "VERTEX", True, "WORLD"
        sh.show_specular_highlight = False
        sc.display.render_aa = "8"
        self.cam = bpy.data.cameras.new("clip_sheet_tmp")
        self.cam.type, self.cam.clip_start, self.cam.clip_end = "ORTHO", 0.1, 200
        self.co = bpy.data.objects.new("clip_sheet_tmp", self.cam)
        sc.collection.objects.link(self.co)
        sc.camera = self.co

    def __enter__(self):
        return self

    def add(self, me, V, centre, at=(0, 0, 0)):
        """Show a mesh seen in view V so that the character-space point `centre` lands on the sheet place `at`."""
        ob = bpy.data.objects.new("clip_sheet_tmp", me)
        self.sc.collection.objects.link(ob)
        self.objs.append(ob)
        self.place(ob, V, centre, at)
        return ob

    @staticmethod
    def place(ob, V, centre, at=(0, 0, 0)):
        M = np.eye(4)
        M[:3, :3] = V
        M[:3, 3] = np.asarray(at, float) - V @ np.asarray(centre, float)
        ob.matrix_world = Matrix(M.tolist())

    def keep(self, me):
        self.meshes.append(me)
        return me

    def clear(self):
        for o in self.objs:
            bpy.data.objects.remove(o)
        for m in self.meshes:
            bpy.data.meshes.remove(m)
        self.objs, self.meshes = [], []

    def shoot(self, x, y, w, h, pw, ph):
        """Render the rectangle with centre (x, y) and size w x h of the sheet plane into pw x ph pixels: RGBA, row 0 = top."""
        r = self.sc.render
        r.resolution_x, r.resolution_y = int(pw), int(ph)
        self.cam.sensor_fit = "HORIZONTAL"
        self.cam.ortho_scale = w
        self.co.location = (x, y, 50)
        r.filepath = self.tmp
        bpy.ops.render.render(write_still=True, scene=self.sc.name)
        return px.load(self.tmp)

    def __exit__(self, *_):
        self.clear()
        bpy.data.objects.remove(self.co)
        bpy.data.cameras.remove(self.cam)
        bpy.data.scenes.remove(self.sc)
        if os.path.exists(self.tmp):
            os.remove(self.tmp)


def over(im, back):
    """RGBA over a plain colour or picture."""
    a = im[..., 3:4]
    return im[..., :3] * a + np.asarray(back, float) * (1 - a) if im.shape[2] == 4 else im


# ---------------------------------------------------------------------------------------------- which frames
def key_poses(C, K, checks):
    """{sample: word} of the poses an animator looks at first."""
    S, out = C.S, {}
    n = K["n"] or C.T
    hip = S["P"][:n, C.B["pelvis"], 2]
    if C.gait:
        for f in C.legs[:2]:
            for a, _ in K["phases"][f]:
                if 0 < a < n:
                    out.setdefault(a, f"{f} lands")
    elif not C.loop:
        tip = [r for r in ("hand.L", "hand.R", "head", "foot.L", "foot.R") if r in C.B]
        v = {r: np.linalg.norm(np.diff(S["P"][:, C.B[r]], axis=0), axis=1) for r in tip}
        r = max(v, key=lambda x: v[x].max())
        if v[r].max() * S["fps"] > 1:
            pk = int(v[r].argmax())
            out[pk] = "fastest"
            rel = S["P"][:, C.B[r]] - S["P"][:, C.B["pelvis"]]
            if pk > 3:
                out.setdefault(int(np.linalg.norm(rel[:pk] - rel[min(pk + 2, C.T - 1)], axis=1).argmax()), "wind-up")
            q = min(pk + 2 + int(np.linalg.norm(rel[pk + 1:pk + 9] - rel[pk], axis=1).argmax()) if pk + 2 < C.T else pk, C.T - 1)
            out.setdefault(q, "reach")
    if np.ptp(hip) > 0.02:
        out.setdefault(int(hip.argmin()), "low")
        out.setdefault(int(hip.argmax()), "high")
    for d in checks:
        if d["status"] == "FAIL" and d.get("frame") is not None:
            out[int(np.abs(S["frames"] - d["frame"]).argmin())] = d["id"]
    return out


def pick_frames(C, K, checks, n):
    """n samples: evenly spaced, each moved to the nearest key pose when one is near. Returns [(sample, word)]."""
    last = (K["n"] or C.T) - 1
    n = min(n, last + 1)
    even = np.linspace(0, last, n)
    gap = last / max(n - 1, 1)
    words, got = key_poses(C, K, checks), {}
    fails = {d["id"] for d in checks if d["status"] == "FAIL"}
    for i, w in sorted(words.items(), key=lambda x: x[1] not in fails):
        k = int(np.abs(even - i).argmin())
        if k not in got and abs(even[k] - i) <= max(0.6 * gap, 1) and i <= last:
            got[k] = (i, w)
    out = {}
    for k in range(n):
        i, w = got.get(k, (int(round(even[k])), ""))
        out.setdefault(i, w)
    return sorted(out.items())


# ---------------------------------------------------------------------------------------------- GIF
def _palette(pix):
    """Median cut of (N, 3) uint8 pixels to at most 255 colours."""
    k, n = np.unique((pix >> 2).astype(np.int32) @ np.array([4096, 64, 1]), return_counts=True)
    c = np.stack([k >> 12, (k >> 6) & 63, k & 63], 1).astype(float) * 4 + 2
    boxes = [(c, n)]
    while len(boxes) < 255:
        i = max(range(len(boxes)), key=lambda j: np.ptp(boxes[j][0], 0).max() * math.sqrt(boxes[j][1].sum()) if len(boxes[j][0]) > 1 else -1)
        c, n = boxes[i]
        if len(c) < 2:
            break
        ax = int(np.ptp(c, 0).argmax())
        o = np.argsort(c[:, ax], kind="stable")
        c, n = c[o], n[o]
        m = min(max(int(np.searchsorted(np.cumsum(n), n.sum() / 2)), 0) + 1, len(c) - 1)
        boxes[i:i + 1] = [(c[:m], n[:m]), (c[m:], n[m:])]
    return np.array([np.average(c, axis=0, weights=n) for c, n in boxes])


def _lzw(data):
    """GIF image data (minimum code size 8) for a bytes object."""
    out, acc, bits = bytearray(), 256, 9
    table, size, nxt, limit = {}, 9, 258, 512
    cur = data[0]
    get = table.get
    for p in data[1:]:
        key = cur << 8 | p
        t = get(key)
        if t is not None:
            cur = t
            continue
        acc |= cur << bits
        bits += size
        if nxt < 4096:
            table[key] = nxt
            if nxt == limit:
                size += 1
                limit <<= 1
            nxt += 1
        else:
            acc |= 256 << bits
            bits += size
            table.clear()
            size, nxt, limit = 9, 258, 512
        cur = p
        if bits > 4000:
            k = bits >> 3
            out += (acc & ((1 << (k << 3)) - 1)).to_bytes(k, "little")
            acc >>= k << 3
            bits &= 7
    acc |= cur << bits
    bits += size
    if nxt == limit and size < 12:
        size += 1
    acc |= 257 << bits
    bits += size
    out += acc.to_bytes((bits + 7) >> 3, "little")
    return bytes([8]) + b"".join(bytes([len(out[i:i + 255])]) + bytes(out[i:i + 255]) for i in range(0, len(out), 255)) + b"\0"


def save_gif(path, frames, delays):
    """frames: uint8 HxWx3 of one size, delays in 1/100 s. Endless loop; only the changed rectangle of each frame is stored."""
    h, w, _ = frames[0].shape
    some = np.concatenate([f[::3, ::3].reshape(-1, 3) for f in frames[::max(len(frames) // 12, 1)]])
    pal = _palette(some)
    used = np.unique(np.concatenate([np.unique((f >> 2).reshape(-1, 3).astype(np.int32) @ np.array([4096, 64, 1])) for f in frames]))
    c = np.stack([used >> 12, (used >> 6) & 63, used & 63], 1) * 4.0 + 2
    lut = np.zeros(1 << 18, np.uint8)
    for i in range(0, len(c), 4096):
        lut[used[i:i + 4096]] = ((c[i:i + 4096, None] - pal[None]) ** 2).sum(2).argmin(1)
    table = np.zeros((256, 3), np.uint8)
    table[:len(pal)] = np.clip(np.rint(pal), 0, 255)
    b = [b"GIF89a" + struct.pack("<HHBBB", w, h, 0xF7, 0, 0) + table.tobytes(), b"\x21\xFF\x0BNETSCAPE2.0\x03\x01\x00\x00\x00"]
    old = None
    for f, d in zip(frames, delays):
        q = lut[(f >> 2).astype(np.int32) @ np.array([4096, 64, 1])]
        x0, y0, x1, y1, part = 0, 0, w, h, q
        if old is not None:
            dif = q != old
            if dif.any():
                ys, xs = np.where(dif.any(1))[0], np.where(dif.any(0))[0]
                y0, y1, x0, x1 = int(ys[0]), int(ys[-1]) + 1, int(xs[0]), int(xs[-1]) + 1
            else:
                y1 = x1 = 1
            part = np.where(dif, q, 255)[y0:y1, x0:x1]
        b.append(b"\x21\xF9\x04" + struct.pack("<BHB", 0x05 if old is not None else 0x04, int(d), 255) + b"\0")
        b.append(b"\x2C" + struct.pack("<HHHHB", x0, y0, x1 - x0, y1 - y0, 0) + _lzw(part.tobytes()))
        old = q
    b.append(b"\x3B")
    with open(path, "wb") as f:
        f.write(b"".join(b))
    return path


# ---------------------------------------------------------------------------------------------- parts of the sheet
def _bar(a, x, y, w, on, col):
    a[y:y + 6, x:x + w] = col if on else (0.25, 0.25, 0.26)


def _contact(K, f, i):
    m = K["mask"][f]
    return bool(m[i]) or bool(K["n"] and i + K["n"] < len(m) and m[i + K["n"]])


def _ring(a, c, r, col):
    t = np.linspace(0, 2 * math.pi, 25)[:-1]
    px.poly(a, np.stack([c[0] + r * np.cos(t), c[1] + r * np.sin(t)], 1), col, 2, close=True)


def poses(st, fig, S, K, C, co, picks, views):
    """Rows of figures: one picture for all tiles. Returns [HxWx3] per row."""
    lo, hi = {}, {}
    mid = {i: np.array([*S["P"][i, C.B["pelvis"], :2], 0.0]) for i, _ in picks}
    for v, V in views.items():
        q = np.concatenate([(co[i] - mid[i]) @ V.T for i, _ in picks])
        lo[v], hi[v] = np.minimum(q.min(0), (-0.25, -0.1, 0)), np.maximum(q.max(0), (0.25, 0.1, 0))
    half = max(max(-lo[v][0], hi[v][0]) for v in views) + 0.05
    land = {v: floor_size(V, half - 0.01) for v, V in views.items()}
    for v in views:
        lo[v][1] = min(lo[v][1], -land[v][1])
    w = 2 * half
    ppu = min(WIDE / (w * len(picks)), 420 / max(hi[v][1] - lo[v][1] + 0.12 for v in views))
    tw = int(WIDE // len(picks))
    w = tw / ppu
    rows, y, black = [], 0.0, {}
    ground = {v: st.keep(floor_mesh(land[v][0])) for v in views}
    meshes = {i: st.keep(fig.mesh(co[i])) for i, _ in picks}
    black = {i: st.keep(fig.mesh(co[i], black=True)) for i, _ in picks}
    names = list(views) + ["shape"]
    for r in names:
        v = "game" if r == "shape" else r
        V, k = views[v], 0.62 if r == "shape" else 1.0
        h = (hi[v][1] - lo[v][1] + 0.12) * k
        for c, (i, _) in enumerate(picks):
            at = ((c + 0.5) * w, y - h + (0.06 - lo[v][1]) * k, 0)
            if r == "shape":
                M = V * k
                ob = st.add(black[i], V, mid[i], at)
                X = np.eye(4)
                X[:3, :3], X[:3, 3] = M, np.asarray(at) - M @ mid[i]
                ob.matrix_world = Matrix(X.tolist())
            else:
                st.add(meshes[i], V, mid[i], at)
                st.add(ground[v], V, (0, 0, 0), at)
        rows.append((r, y, h))
        y -= h
    H = -y
    im = st.shoot(len(picks) * w / 2, y / 2, len(picks) * w, H, tw * len(picks), round(H * ppu))
    st.clear()
    out = []
    for r, y0, h in rows:
        a, b = round(-y0 * ppu), round((-y0 + h) * ppu)
        part = over(im[a:b], 0.82 if r == "shape" else BACK)
        for c, (i, word) in enumerate(picks):
            x = c * tw
            if c:
                part[:, x] = 0.30 if r != "shape" else 0.6
            if r != "shape":
                bad = word and "_" in word
                px.text(part, x + 6, 5, f"{rep_frame(S, i)}", (1, 1, 1), 2)
                if r == "side" and word:
                    px.text(part, x + 6 + 13 * len(rep_frame(S, i)), 9, word[:int((tw - 60) // 6)], RED if bad else YELLOW, 1)
                n = len(C.legs)
                for q, f in enumerate(C.legs):
                    on, xx = _contact(K, f, i), x + 6 + q * ((tw - 12) // n)
                    _bar(part, xx, part.shape[0] - 8, (tw - 12) // n - 4, on, COL[f[-1]])
                    if c == 0 and r == "side":
                        px.text(part, xx, part.shape[0] - 18, f.replace("front_", "f.") + " foot down", COL[f[-1]], 1)
        px.text(part, 6 if r == "shape" else max(tw - 6 * len(r) - 8, 6), part.shape[0] - 11 if r == "shape" else 20, {"shape": "silhouettes, game view"}.get(r, r),
                (0.2, 0.2, 0.2) if r == "shape" else (0.75, 0.75, 0.75), 1)
        out.append(part)
    return out


def rep_frame(S, i):
    return f"{float(S['frames'][i]):g}" if abs(S["frames"][i] - round(S["frames"][i])) < 1e-3 else f"{float(S['frames'][i]):.1f}"


def arcs(st, fig, S, K, C, co, name, V, pw, ph):
    """Paths of hands, feet, head and hips over ghosts of a few frames."""
    ends = [("hips", "pelvis", COL["hips"]), ("head", "head", COL["head"])] + [(r, r, COL[r]) for r in ("hand.L", "hand.R") if r in C.B]
    ends += [(f.replace("front_", "f."), C.leg("foot", f), tuple(np.array(COL[f[-1]]) * (0.75 if f.startswith("front") else 1))) for f in C.legs]
    ends = [(n, C.B[r], c) for n, r, c in ends if r in C.B]
    Q = {n: S["P"][:, b] @ V.T for n, b, _ in ends}
    ghosts = sorted(co)
    ghosts = [ghosts[k] for k in np.unique(np.linspace(0, len(ghosts) - 1, 5).round().astype(int))]
    pts = np.concatenate([q[:, :2] for q in Q.values()] + [(co[i] @ V.T)[:, :2] for i in ghosts])
    lo, hi = pts.min(0) - 0.06, pts.max(0) + 0.06
    ppu = min(pw / (hi[0] - lo[0]), (ph - 24) / (hi[1] - lo[1]))
    c = (lo + hi) / 2
    a = np.full((ph, pw, 3), 0.13)
    w, h = pw / ppu, (ph - 24) / ppu
    for i in ghosts:
        st.add(st.keep(fig.mesh(co[i])), V, (0, 0, 0))
        im = st.shoot(c[0], c[1], w, h, pw, ph - 24)
        st.clear()
        k = 0.30 if len(ghosts) > 1 else 0.5
        g = im[..., :3].mean(2, keepdims=True) * 0.6 + im[..., :3] * 0.4
        a[24:] = a[24:] * (1 - k * im[..., 3:4]) + g * k * im[..., 3:4]
    to = lambda q: np.stack([(q[:, 0] - c[0]) * ppu + pw / 2, 24 + (ph - 24) / 2 - (q[:, 1] - c[1]) * ppu], 1)  # noqa: E731
    y0 = to(np.array([[lo[0], 0.0, 0]]))[0, 1]
    px.line(a, (0, y0), (pw - 1, y0), (0.4, 0.4, 0.42), 1)
    big = 5 if C.T <= 90 else 10
    for n, _, col in ends:
        p = to(Q[n])
        for j in range(len(p) - 1):
            px.line(a, p[j], p[j + 1], col, 1)
        for j in range(0, len(p), 1 if C.T <= 130 else 2):
            px.disc(a, p[j], 3 if j % big == 0 else 1.6, col)
    x = 6
    px.text(a, x, 4, f"arcs, {name}", (1, 1, 1), 2)
    x += 12 * (6 + len(name)) + 16
    for n, _, col in ends:
        x += px.text(a, x, 8, n, col, 1) + 10
    px.text(a, x, 8, f"dot = 1 frame, big dot = {big}", (0.6, 0.6, 0.6), 1)
    return a


WIDER = {"foot_slide": 4, "floor_penetration": 4, "floating": 4, "foot_gap": 4, "hinge_backward": 4, "hinge_off_axis": 5, "scale_keys": 4, "balance": 6, "fall_time": 6}


def closeups(st, S, C, K, checks, posed, size, most):
    """Before, at and after the worst places, seen from the side where the movement shows best. For a sliding foot the picture is locked to the ground."""
    bad = sorted((d for d in checks if d["status"] in ("FAIL", "WARN") and d.get("frame") is not None and d.get("bone") in S["names"]), key=lambda d: d["status"] != "FAIL")
    out, seen = [], set()
    for d in bad:
        i = int(np.abs(S["frames"] - d["frame"]).argmin())
        b = S["names"].index(d["bone"])
        if (b, i // 3) in seen or len(out) >= most:
            continue
        seen.add((b, i // 3))
        k = WIDER.get(d["id"], 1)
        tri = [max(i - k, 0), i, min(i + k, C.T - 1)]
        name = next((r for r, x in C.B.items() if x == b), "")
        own = np.array([-0.94, 0.34, 0]) if name.endswith("L") else np.array([0.94, 0.34, 0])
        m = S["E"][tri, b] - S["P"][tri, b] + S["P"][tri, b]
        way = m[1] - (m[0] + m[2]) / 2
        if np.linalg.norm(way) > 0.01:  # look across the movement
            u = way / np.linalg.norm(way)
            side = own - (own @ u) * u
            own = side if np.linalg.norm(side) > 0.3 else np.array([0.2, 1, 0])
        yaw = math.degrees(math.atan2(own[0], own[1]))
        V = view(yaw, 7)
        wide = 0.62 if name.split(".")[0] in ("pelvis", "chest", "root", "balance") or d["id"] in ("balance", "fall_time") else 0.34
        c = (S["P"][i, b] + S["E"][i, b]) / 2 if wide < 0.5 else S["P"][i, b]
        tiles = []
        for j in tri:
            here, slip = c, np.append(K["belt"] * (j - i) / S["fps"], 0.0)
            if d["id"] == "foot_slide":
                here = c + slip
            elif d["id"] not in ("balance", "fall_time"):
                here = c + S["P"][j, C.B["pelvis"]] - S["P"][i, C.B["pelvis"]]
            st.add(st.keep(posed(j)), V, here)
            st.add(st.keep(floor_mesh((1.4, 1.4), 0.1, tuple(np.mod(slip[:2], 0.2)))), V, (0, 0, 0), -(V @ here))
            t = over(st.shoot(0, 0, 2 * wide, 2 * wide, size, size), 0.12)
            st.clear()
            p = (S["P"][j, b] - here) @ V.T / (2 * wide) * size
            _ring(t, (size / 2 + p[0], size / 2 - p[1]), 13, RED if d["status"] == "FAIL" else YELLOW)
            px.text(t, 4, size - 12, rep_frame(S, j), (1, 1, 1), 1)
            tiles.append(t)
        v = d["value"]
        head = f"{d['status']} {d['id']} {v:g} {d['unit'].split(' ')[0]}"
        a = px.sheet(tiles, 3, None, 2, 0.05)
        top = np.full((26, a.shape[1], 3), 0.05)
        px.text(top, 3, 2, head[:a.shape[1] // 6], RED if d["status"] == "FAIL" else YELLOW, 1)
        px.text(top, 3, 14, f"{d['bone']}  frame {d['frame']:g}"[:a.shape[1] // 6], (0.85, 0.85, 0.85), 1)
        out.append(np.concatenate([top, a]))
    return out


def graphs(S, K, C, H, checks, w, h):
    n = K["n"] + 1 if K["n"] else C.T
    f = S["frames"][:n]
    mm = C.leg_m * 1000
    hip = S["P"][:n, C.B["pelvis"], 2] * mm
    feet = {x: S["sole"][x][:n, :, 2].min(1) * mm for x in C.legs}
    top = max(float(v.max()) for v in feet.values())
    hip = hip - hip.mean() + max(top, 60) + 60  # the path matters, not the height
    W = w // 3
    s1 = [("hips (moved)", f, hip, COL["hips"])] + [(f"sole {x.replace('front_', 'f.')}", f, v, tuple(np.array(COL[x[-1]]) * (0.7 if x.startswith("front") else 1))) for x, v in feet.items()]
    s2 = [(h_["role"][1].split("_")[-1].replace("shin", "knee").replace("forearm", "elbow"), f, h_["flex"][:n], tuple(np.array(COL[h_["role"][1][-1]]) * (0.6 if h_["arm"] else 1))) for h_ in H][:6]
    pick = [(r, C.B[r]) for r in ("hand.L", "hand.R", "head", "pelvis") if r in C.B]
    s3 = [(r, f[:-1] + np.diff(f) / 2, np.linalg.norm(np.diff(S["P"][:n, b], axis=0), axis=1) * S["fps"] * C.leg_m, COL.get(r, COL["hips"])) for r, b in pick]
    out = []
    for title, ser, unit in (("height of soles and hips, bars = foot down", s1, "mm"), ("knee and elbow bend (180 - inner angle)", s2, "deg"), ("speed", s3, "m/s")):
        lo_, hi_ = min(float(x[2].min()) for x in ser), max(float(x[2].max()) for x in ser)
        a = px.plot(W - 6, h, ser, title, (lo_ - (0.14 * (hi_ - lo_) if unit == "mm" else 0), hi_), "frame", unit)  # room for the contact bars
        lx, hx = float(min(x[1].min() for x in ser)), float(max(x[1].max() for x in ser))
        at = lambda t: 56 + (t - lx) / max(hx - lx, 1e-9) * (W - 6 - 10 - 56)  # noqa: E731, B023
        for d in checks:
            if d["status"] == "FAIL" and d.get("frame") is not None and lx <= d["frame"] <= hx:
                px.line(a, (at(d["frame"]), 22), (at(d["frame"]), h - 24), (0.75, 0.2, 0.2), 1)
        if unit == "mm":
            for q, x in enumerate(C.legs):
                for i in range(n - 1):
                    if _contact(K, x, i) and _contact(K, x, i + 1):
                        y = h - 25 - 6 * (len(C.legs) - q)
                        a[y:y + 4, int(at(f[i])):int(at(f[i + 1])) + 1] = COL[x[-1]]
        out.append(np.concatenate([a, np.full((h, 6, 3), BACK)], 1))
    return np.concatenate(out, 1)


def header(r, S):
    a = np.full((58, WIDE, 3), 0.08)
    i = r["info"]
    t = f"{r['action']}   {r['kind']}   frames {r['frames'][0]:g}..{r['frames'][1]:g} at {S['fps'] * S['step']:g} fps = {r['seconds']:.2f} s   leg {r['leg_m']:.2f} m"
    if "speed_mps" in i:
        t += f"   {i['gait']} {i['speed_mps']} m/s, stride {i['stride_m']} m, {i['cadence_spm']} steps/min"
    px.text(a, 8, 6, t[:WIDE // 12], (1, 1, 1), 2)
    x = 8 + px.text(a, 8, 32, r["verdict"], {"FAIL": RED, "WARN": YELLOW, "PASS": GREEN}[r["verdict"]], 2) + 14
    for st, col in (("FAIL", RED), ("WARN", YELLOW)):
        for d in r["checks"]:
            if d["status"] == st and x < WIDE - 260:
                x += px.text(a, x, 36, f"{d['id']} {d['value']:g} {d['unit'].split(' ')[0]}", col, 1) + 14
    return a


# ---------------------------------------------------------------------------------------------- one clip
def one(rig, act, objs, S, r, C, K, out, cols, game, gif, seq, gif_frames, most):
    t0 = time.time()
    checks = r["checks"]
    H = cc.hinges(C)
    fig = Figure(S, rig, objs)
    views = dict(VIEWS, game=game)
    picks = pick_frames(C, K, checks, cols)
    files = {"sheet": out}
    with Stage(os.path.splitext(out)[0] + "__tmp.png") as st, cc._Player(rig, act, extra=objs) as pl:
        at = lambda i: fig.points(pl.go(float(S["frames"][i])), i)  # noqa: E731
        co = {i: at(i) for i, _ in picks}
        rows = poses(st, fig, S, K, C, co, picks, views)
        size = 190
        close = closeups(st, S, C, K, checks, lambda j: fig.mesh(at(j)), size, most)
        aw = 780
        left = WIDE - 2 * aw - 24
        high = 470
        pics = [arcs(st, fig, S, K, C, co, v, views[v], aw, high) for v in ("side", "front")]
        if close:
            ncol = max(left // (close[0].shape[1] + 8), 1)
            fit = ncol * max(high // (close[0].shape[0] + 8), 1)
            box = px.sheet(close[:fit], ncol, None, 8, BACK)
        else:
            box = np.full((high, left, 3), BACK)
            px.text(box, 20, 20, "no place to show: no check points to a frame", (0.6, 0.6, 0.6), 2)
        box = np.pad(box[:high, :left], ((0, max(high - box.shape[0], 0)), (0, max(left - box.shape[1], 0)), (0, 0)), constant_values=BACK)
        sep = np.full((high, 12, 3), BACK)
        body = [header(r, S)] + rows + [np.concatenate([pics[0], sep, pics[1], sep, box], 1), graphs(S, K, C, H, checks, WIDE, 300)]
        fill = [np.pad(b, ((0, 4), (0, WIDE - b.shape[1]), (0, 0)), constant_values=BACK) if b.shape[1] < WIDE else np.concatenate([b[:, :WIDE], np.full((4, WIDE, 3), BACK)]) for b in body]
        img = np.concatenate(fill)
        if img.shape[0] > 2576:  # tall characters: shrink the whole sheet
            k = 2560 / img.shape[0]
            img = px.resize(img, 2560, int(WIDE * k))
        px.save(out, img)
        t1 = time.time()
        if gif or seq:
            last = K["n"] or C.T  # a loop is shown without its closing key
            sk = max(math.ceil(S["fps"] / 50 - 1e-6), math.ceil(last / gif_frames), 1)
            idx = list(range(0, last, sk))
            q = [co[i] if i in co else at(i) for i in idx]
            home = np.array([*S["P"][:last, C.B["pelvis"], :2].mean(0), 0.0]) if not C.root_motion else None
            mids = [home if home is not None else np.array([*S["P"][i, C.B["pelvis"], :2], 0.0]) for i in idx]
            box_ = {v: np.concatenate([(p - m) @ V.T for p, m in zip(q, mids)]) for v, V in views.items()}
            wid = {v: 2 * max(float(np.abs(b[:, 0]).max()) + 0.04, 0.3) for v, b in box_.items()}
            land = {v: floor_size(V, wid[v] / 2 - 0.01) for v, V in views.items()}
            lo, hi = min(min(float(b[:, 1].min()) for b in box_.values()), -max(x[1] for x in land.values())) - 0.03, max(float(b[:, 1].max()) for b in box_.values()) + 0.05
            tot = sum(wid.values())
            ppu = min(960 / tot, 400 / (hi - lo))
            pw, ph = int(tot * ppu), int((hi - lo) * ppu)
            me = st.keep(fig.mesh(q[0]))
            obs, x = [], 0.0
            for v, V in views.items():
                obs.append((st.add(me, V, mids[0], (x + wid[v] / 2, 0, 0)), V, (x + wid[v] / 2, 0, 0)))
                x += wid[v]
            pics = []
            for i, p, m in zip(idx, q, mids):
                me.vertices.foreach_set("co", np.asarray(p, np.float32).ravel())
                me.update()
                move = K["belt"] * (i / S["fps"]) - (m[:2] if C.root_motion else 0)
                extra = []
                for (ob, V, a), v in zip(obs, views):
                    st.place(ob, V, m, a)
                    extra.append(st.add(floor_mesh(land[v][0], 0.2, tuple(np.mod(move, 0.4))), V, (0, 0, 0), a))
                im = over(st.shoot(tot / 2, (lo + hi) / 2, tot, hi - lo, pw, ph), BACK)
                for e in extra:
                    st.objs.remove(e)
                    fl = e.data
                    bpy.data.objects.remove(e)
                    bpy.data.meshes.remove(fl)
                px.text(im, 6, 6, rep_frame(S, i), (1, 1, 1), 2)
                pics.append(np.clip(np.rint(im * 255), 0, 255).astype(np.uint8))
            t = [round(100 * k * sk / S["fps"]) for k in range(len(idx) + 1)]
            delay = [b - a for a, b in zip(t, t[1:])]
            if not C.loop:
                delay[-1] += 50  # rest on the last pose before the replay
            if gif:
                files["gif"] = save_gif(os.path.splitext(out)[0] + ".gif", pics, delay)
            if seq:
                os.makedirs(seq, exist_ok=True)
                for i, p in zip(idx, pics):
                    px.save(os.path.join(seq, f"{act.name}_{int(i):04d}.png"), p / 255.0)
                files["sequence"] = os.path.abspath(seq)
    return dict(action=act.name, verdict=r["verdict"], fails=r["fails"], warns=r["warns"], files=files, size=[img.shape[1], img.shape[0]], frames=[rep_frame(S, i) for i, _ in picks],
                close_ups=len(close), gif_seconds=round(sum(delay) / 100, 2) if gif or seq else None, sheet_s=round(t1 - t0, 1), gif_s=round(time.time() - t1, 1))


def run(rig=None, action=None, all=False, file=None, out=None, map=None, kind="auto", frames=None, floor=None, fps=None, leg_m=None, contacts=None, cols=10, view_=None, camera=None, gif=True, seq=None,
        gif_frames=120, close=9, bones=False, **_):
    if not out:
        raise ValueError("give --out sheet.png")
    out = os.path.abspath(out)
    if os.path.splitext(out)[1].lower() != ".png":
        out += ".png"
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if file:
        cc._import(file)
    ob = cc._find_rig(rig)
    acts = cc._find_actions(ob, action, all)
    done, skipped, cache = [], [], {}
    for a in acts:
        try:
            S, r, C, K, _ = cc.measure(ob, a, map=map, kind=kind, frames=frames, floor=floor, fps=fps, leg_m=leg_m, contacts=contacts, cache=cache)
        except ValueError as e:
            if len(acts) == 1:
                raise
            skipped.append(f"{a.name}: {e}")
            continue
        objs = [] if bones else [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_render and o.display_type not in ("WIRE", "BOUNDS") and len(o.data.polygons)
                                 and (any(m.type == "ARMATURE" and m.object == ob for m in o.modifiers) or o.parent == ob) and any(o.name in s.objects for s in bpy.data.scenes)]
        if camera:
            c = bpy.data.objects.get(camera)
            if c is None or c.type != "CAMERA":
                raise ValueError(f"no camera '{camera}'; cameras: {[o.name for o in bpy.data.objects if o.type == 'CAMERA']}")
            b = S["axes"] @ np.array(c.matrix_world)[:3, 2]
            game = view(math.degrees(math.atan2(b[0], b[1])), math.degrees(math.asin(np.clip(b[2] / np.linalg.norm(b), -1, 1))))
        else:
            game = view(*(view_ or (40, 28)))
        name = out if len(acts) == 1 else f"{os.path.splitext(out)[0]}_{''.join(x if x.isalnum() or x in '-_' else '_' for x in a.name)}.png"
        done.append(one(ob, a, objs, S, r, C, K, name, min(max(int(cols), 4), 14), game, gif, os.path.join(seq, a.name) if seq and len(acts) > 1 else seq, gif_frames, int(close)))
    if not done:
        raise ValueError(f"nothing to show: {skipped}")
    return dict(ok=True, rig=ob.name, clips=done, **({"skipped": skipped} if skipped else {}), note="look at the sheet: the numbers find broken motion, only an eye finds dull motion")


if __name__ == "__main__":
    import _bpyx as bx
    p = bx.parser(__doc__)
    p.add_argument("--rig", help="armature object (default: the only one)")
    p.add_argument("--action", help="action name (default: the active one)")
    p.add_argument("--all", action="store_true", help="a sheet for every action of this rig")
    p.add_argument("--file", help="read a .fbx .glb .bvh .blend first (headless only)")
    p.add_argument("--out", required=True, help="sheet PNG; the GIF gets the same name")
    p.add_argument("--map", help="bone roles as in clip_check")
    p.add_argument("--kind", default="auto", choices=["auto", "loop", "shot"])
    p.add_argument("--frames", type=float, nargs=2)
    p.add_argument("--floor", type=float)
    p.add_argument("--fps", type=float)
    p.add_argument("--leg-m", type=float)
    p.add_argument("--contacts")
    p.add_argument("--cols", type=int, default=10, help="poses per row")
    p.add_argument("--view", dest="view_", type=float, nargs=2, metavar=("YAW", "PITCH"), help="game camera direction (default 40 28)")
    p.add_argument("--camera", help="take the game view direction from this camera")
    p.add_argument("--no-gif", dest="gif", action="store_false")
    p.add_argument("--seq", help="folder for a PNG sequence of the GIF frames")
    p.add_argument("--gif-frames", type=int, default=120, help="longer clips skip frames, the speed stays true")
    p.add_argument("--close", type=int, default=9, help="most close-ups")
    p.add_argument("--bones", action="store_true", help="draw sticks instead of the mesh")
    bx.cli(run, p)
