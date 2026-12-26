"""Find the unfinished things in a finished scene: no real surface, a plain box, a curve with corners, a scan that ends on a ruler line,
a thing that touches nothing. Changes nothing.

The big scanned surfaces draw the eye of the maker; the small things next to them give the scene away. This lists every mesh the camera
sees with what is unfinished about it. Run it BEFORE anybody is asked to look at the picture, at the size the picture will be seen.
Usage:
  blender -b room.blend -P scene_check.py -- [--camera Cam] [--min-px 12] [--picture render.png --marks marked.png]
  MCP: import scene_check; print(scene_check.run())
FAIL no_material, opaque_glass (named glass, bottle, bulb ... and lets no light through), flat_colour (colour and gloss are plain numbers),
box (a plain box with neither scan, baked map nor edge wear), floating (it and what hangs on it touch nothing that stands),
scan_edge (a scan of broken plaster, brick or rock ends or turns on a straight knife edge: it reads as wallpaper),
angular (a smooth-shaded curve with so few segments that its outline shows corners). WARN noise_only (procedural noise that follows neither edges nor corners),
bare_patch (a small part sits on an even piece of a large scan: one flat colour), hard_edge (knife edge, no bevel).
Hidden things and things under --min-px on screen are counted, not judged. A PASS says nothing about shape, scale or taste.
"""
import math
import os
import re
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as bx  # noqa: E402
import _pix as px  # noqa: E402

GLASS = re.compile(r"(glass|bottle|bulb|jar|lens|vial|flask|pane)s?[\W\d_]*$", re.I)
NOISE = {"TEX_NOISE", "TEX_VORONOI", "TEX_WAVE", "TEX_MAGIC", "TEX_GRADIENT", "TEX_BRICK", "TEX_CHECKER", "TEX_WHITE_NOISE", "TEX_GABOR"}
CLEAR = {"BSDF_GLASS", "BSDF_TRANSPARENT", "BSDF_REFRACTION", "BSDF_TRANSLUCENT"}
BY_SHAPE = {"BEVEL", "AMBIENT_OCCLUSION", "VERTEX_COLOR", "ATTRIBUTE"}
FIX = {
    "no_material": "give it a material: what is it made of? (a picture whose file is gone counts as none)",
    "opaque_glass": "model the wall thickness, transmission 1, IOR 1.5, dust on top faces",
    "flat_colour": "scan or baked maps; at least different gloss on clean, worn and dirty places",
    "box": "build the parts it needs to work (plate, strap, screws, lid, flaps, seam), then a surface with a cause",
    "floating": "stand it on something, hang it on something, or add the part that holds it",
    "scan_edge": "one skin round the corner: same place of the scan on both sides, radius 10-20 mm, broken by the scan's own height map",
    "angular": "more segments: a full circle needs about 3.5 x the square root of its radius in pixels",
    "noise_only": "add layers that follow the shape: worn edges, dirt in corners, dust on top, stains from below",
    "bare_patch": "small parts need their own wear: edge and corner masks, or a closer scan",
    "hard_edge": "bevel 0.5-3 mm with 2 segments",
}
RANK = list(FIX)
FAIL = set(RANK[:7])
EVEN = 0.025                                                              # spread of the picture value (0-1) under which a part reads as one colour
ROUGH = 14.0                                                              # degrees the steepest tenth of a scan's normal map leans: broken plaster 19, rust 9, wood 3
SAG = 0.4                                                                 # pixels between the drawn outline and the curve it stands for
RUN, OFF = 0.25, 0.004                                                    # metres of edge that may not stay within 4 mm of a straight line


def feed(sock):
    """Every node that feeds a socket, groups included."""
    seen, todo = {}, [k.from_node for k in sock.links]
    while todo:
        n = todo.pop()
        if n.as_pointer() in seen:
            continue
        seen[n.as_pointer()] = n
        if n.type == "GROUP" and n.node_tree:
            todo += list(n.node_tree.nodes)
        todo += [k.from_node for i in n.inputs for k in i.links]
    return list(seen.values())


def surface(mat):
    """What carries the look of a material: image > shape masks > noise > flat numbers > none."""
    r = {"kind": "none", "clear": False, "skip": False, "scale": None, "shape": False, "image": None, "normal": None}
    out = mat and mat.node_tree and next((n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
    if not out:
        return r
    if not out.inputs["Surface"].links:
        r["skip"] = bool(out.inputs["Volume"].links)
        return r
    nodes = feed(out.inputs["Surface"])
    kinds = {n.type for n in nodes}
    p = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)

    def val(name, default):
        s = p.inputs.get(name) if p else None
        return default if s is None else s.default_value if not s.links else None      # None = driven by a texture
    tr, al = val("Transmission Weight", 0.0), val("Alpha", 1.0)
    r["clear"] = bool(kinds & CLEAR) or tr is None or tr > 0.3 or al is None or al < 0.9
    r["skip"] = "EMISSION" in kinds and p is None
    r["shape"] = bool(kinds & BY_SHAPE) or any(n.type == "NEW_GEOMETRY" and n.outputs["Pointiness"].is_linked for n in nodes)
    images = [n for n in nodes if n.type == "TEX_IMAGE" and n.image]
    for n in nodes:
        if n.type == "NORMAL_MAP" and n.space == "TANGENT":
            r["normal"] = next(((q.image, n.inputs["Strength"].default_value) for q in feed(n.inputs["Color"]) if q.type == "TEX_IMAGE" and q.image), r["normal"])
    if images:
        base = [n for n in feed(p.inputs["Base Color"]) if n.type == "TEX_IMAGE" and n.image] if p else images
        r["kind"] = "none" if any(not n.image.size[0] for n in base) else "image"      # no file behind the picture: it renders pink
        r["image"] = base[0].image if base else None
        src = base[0].inputs["Vector"].links[0].from_node if base and base[0].inputs["Vector"].links else None
        r["scale"] = max(src.inputs["Scale"].default_value[:2]) if src and src.type == "MAPPING" and not src.inputs["Scale"].links else 1.0
    elif r["shape"]:
        r["kind"] = "shape"
    elif kinds & NOISE:
        r["kind"] = "noise"
    else:
        col = val("Base Color", None)
        r["kind"] = "none" if col is not None and max(abs(c - 0.8) for c in col[:3]) < 0.005 and abs((val("Roughness", 0) or 0) - 0.5) < 0.005 else "flat"
    return r


def is_box(bm, co):
    """True for a (bevelled) box: its volume fills the box around it and most of its area faces three directions."""
    if len(bm.faces) < 5:
        return False
    n = np.array([f.normal[:] for f in bm.faces])
    a = np.array([f.calc_area() for f in bm.faces])
    ax = [n[a.argmax()]]
    side = np.abs(n @ ax[0]) < 0.1
    if not side.any():
        return False
    ax.append(n[np.where(side, a, 0).argmax()])
    ax.append(np.cross(*ax))
    size = [np.ptp(co @ v) for v in ax]
    full = float(np.prod(size))
    share = a[(np.abs(n @ np.array(ax).T) > 0.99).any(1)].sum() / max(a.sum(), 1e-12)
    return min(size) > 0.0015 and share > 0.7 and abs(bm.calc_volume(signed=True)) / full > 0.92


def small_copy(img, cache, size=512):
    """The picture averaged down to about 512 px, once per picture."""
    if img.name not in cache:
        w, h = img.size
        if not w * h:                                                      # the file behind the picture is gone
            cache[img.name] = np.zeros((1, 1, 3), np.float32)
            return cache[img.name]
        a = np.empty(w * h * img.channels, np.float32)
        img.pixels.foreach_get(a)
        k = max(1, min(w, h) // size)
        a = a.reshape(h, w, img.channels)[: h // k * k, : w // k * k, :3]
        cache[img.name] = a.reshape(h // k, k, w // k, k, -1).mean((1, 3))
    return cache[img.name]


def is_rough(q, cache):
    """True for a scan with real relief (broken plaster, bare brick, rock): such a surface cannot have a ruler-straight edge."""
    if not q["normal"] or not q["normal"][0].size[0]:
        return False
    img, strength = q["normal"]
    n = small_copy(img, cache) * 2 - 1
    if n.shape[2] < 3:
        return False
    return float(np.degrees(np.arctan(np.percentile(np.hypot(n[..., 0], n[..., 1]) / np.maximum(n[..., 2], 0.05), 90) * strength))) > ROUGH


def straight_px(bm, s, front, eye, open_end, rough):
    """Longest run in pixels of a straight, unrounded edge on faces with a rough scan. open_end(P, n, out) tells a free border from a joint."""
    links = {}
    for e in bm.edges:
        a, b = e.verts
        if not (front[a.index] and front[b.index]) or not any(f.material_index in rough and (eye - f.calc_center_median()).dot(f.normal) > 0 for f in e.link_faces):
            continue
        if len(e.link_faces) == 2:
            if e.calc_face_angle(0) < math.radians(50) or not e.is_convex:
                continue
        elif len(e.link_faces) == 1:
            f = e.link_faces[0]
            out = (b.co - a.co).cross(f.normal).normalized()
            out = out if out.dot(e.verts[0].co - f.calc_center_median()) > 0 else -out
            if not all(open_end(a.co.lerp(b.co, t), f.normal, out) for t in (0.2, 0.5, 0.8)):
                continue
        else:
            continue
        links.setdefault(a, []).append(e)
        links.setdefault(b, []).append(e)
    used, best = set(), 0.0
    for e0 in {e for v in links.values() for e in v}:
        if e0 in used:
            continue
        used.add(e0)
        chain = list(e0.verts)
        for _ in range(2):                                                # grow at the end, turn round, grow again
            while True:
                d = (chain[-1].co - chain[-2].co).normalized()
                nxt = [(d.dot((e.other_vert(chain[-1]).co - chain[-1].co).normalized()), e.index, e) for e in links[chain[-1]] if e not in used]
                if not nxt or max(nxt)[0] < 0.77:
                    break
                used.add(max(nxt)[2])
                chain.append(max(nxt)[2].other_vert(chain[-1]))
            chain.reverse()
        c, z = np.array([v.co[:] for v in chain]), np.array([s[v.index] for v in chain])
        t = np.r_[0, np.linalg.norm(np.diff(c, axis=0), axis=1).cumsum()]
        g = np.arange(0, t[-1], 0.01)
        c, z = np.stack([np.interp(g, t, c[:, i]) for i in range(3)], 1), np.stack([np.interp(g, t, z[:, i]) for i in range(2)], 1)
        w = int(RUN / 0.01)
        for i in range(0, len(g) - w, 5):
            p, d = c[i:i + w + 1], c[i + w] - c[i]
            if np.linalg.norm(np.cross(p - p[0], d / max(np.linalg.norm(d), 1e-9)), axis=1).max() < OFF:
                best = max(best, float(np.hypot(*(z[i + w] - z[i]))))
    return best


def corners(bm, s, front, eye, look):
    """The outline points of smooth-shaded curves that lie SAG pixels or more off the curve: [(pixels, vertex)], largest first."""
    towards = [(eye - f.calc_center_median()).dot(f.normal) > 0 for f in bm.faces]
    lines, bad = {}, []
    for e in bm.edges:
        fs = e.link_faces
        if not (front[e.verts[0].index] and front[e.verts[1].index]) or not fs or not any(towards[f.index] for f in fs):
            continue
        if len(fs) == 1 or not all(towards[f.index] for f in fs) or e.calc_face_angle(0) > math.radians(35):
            for v in e.verts:
                lines.setdefault(v, []).append(e)
    for v, es in lines.items():
        if len(es) != 2:
            continue
        d1, d2 = s[v.index] - s[es[0].other_vert(v).index], s[es[1].other_vert(v).index] - s[v.index]
        l1, l2 = np.hypot(*d1), np.hypot(*d2)
        if min(l1, l2) < 3:
            continue
        turn = abs(math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1 @ d2))
        if not 0.08 < turn < 1.2 or min(l1, l2) * turn / 8 < SAG:
            continue
        if any(e not in es and e.smooth and len(e.link_faces) == 2 and all(f.smooth for f in e.link_faces) and 0.05 < e.calc_face_angle(0) < 1.2 for e in v.link_edges):
            bad.append((float(min(l1, l2) * turn / 8), v))
    bad.sort(key=lambda x: -x[0])
    return [x for x in bad[:12] if look(x[1].co)]


def islands(parts, eye, per_px):
    """Names of the things that, together with all they touch, reach nothing big: parts = {name: (tree, points, low, high)}."""
    names = list(parts)
    lo, hi = np.array([parts[n][2] for n in names]), np.array([parts[n][3] for n in names])
    root = {n: n for n in names}

    def top(n):
        while root[n] != n:
            root[n] = root[root[n]]
            n = root[n]
        return n
    for i, n in enumerate(names):
        tol = max(0.0015, per_px * float(np.linalg.norm((lo[i] + hi[i]) / 2 - np.array(eye))))
        for j in np.flatnonzero(((lo[i] - tol <= hi) & (hi[i] + tol >= lo)).all(1)):
            m = names[j]
            if j == i or top(n) == top(m):
                continue
            ti, pi, tj, pj = *parts[n][:2], *parts[m][:2]

            def near(tree, pts, a, b):
                q = pts[((pts >= a - tol) & (pts <= b + tol)).all(1)]
                return any(tree.find_nearest(Vector(p), tol)[0] is not None for p in q[:: max(1, len(q) // 400)])
            if near(tj, pi, lo[j], hi[j]) or near(ti, pj, lo[i], hi[i]) or ti.overlap(tj):
                root[top(n)] = top(m)
    size = np.linalg.norm(hi - lo, axis=1)
    held = {top(n) for n, z in zip(names, size) if z >= 0.4 * np.linalg.norm(hi.max(0) - lo.min(0)) or z == size.max()}
    return {n for n in names if top(n) not in held}


def even(bm, q, rng, cache):
    """True when a small part shows one flat colour of its image. Sampled where its faces lie on the picture; mapping scale only, no rotation or offset."""
    uv, img = bm.loops.layers.uv.active, q["image"]
    if not uv or img is None:
        return False
    polys = [np.array([lp[uv].uv[:] for lp in f.loops]) * q["scale"] for f in bm.faces]
    area = np.array([abs(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])) / 2 for p in polys])
    if not 0 < area.sum() < 0.0625:                                       # more than 1/16 of the picture: enough to see something
        return False
    a = small_copy(img, cache).mean(2)
    at = [rng.dirichlet(np.ones(len(polys[i]))) @ polys[i] for i in rng.choice(len(polys), 300, p=area / area.sum())]
    at = (np.array(at) % 1 * [a.shape[1], a.shape[0]]).astype(int) % [a.shape[1], a.shape[0]]
    return float(a[at[:, 1], at[:, 0]].std()) < EVEN


def seen(sc, dg, eye, pts, name, through):
    """Share of the points on an object that the camera really sees; clear and foggy things are looked through."""
    hit = 0
    for p in pts:
        d = Vector(p) - eye
        far, o = d.length, eye.copy()
        d.normalize()
        for _ in range(8):
            ok, loc, _n, _i, ob, _m = sc.ray_cast(dg, o, d, distance=far + 0.002)
            if not ok:
                break
            if ob.name == name:
                hit += (loc - Vector(p)).length < max(0.02, far * 0.01)
                break
            if ob.name not in through:
                break
            o = loc + d * 1e-4
            far = (Vector(p) - o).length
    return hit / max(len(pts), 1)


def run(camera=None, min_px=12, picture=None, marks=None):
    sc = bpy.context.scene
    cam = bpy.data.objects.get(camera) if camera else sc.camera
    if cam is None or cam.type != "CAMERA":
        raise ValueError(f"no camera {camera or ''}: set one or name it with --camera")
    k = sc.render.resolution_percentage / 100
    W, H = round(sc.render.resolution_x * k), round(sc.render.resolution_y * k)
    dg = bpy.context.evaluated_depsgraph_get()
    eye = cam.matrix_world.translation.copy()
    proj = np.array(cam.calc_matrix_camera(dg, x=W, y=H)) @ np.array(cam.matrix_world.normalized().inverted())
    mats = {m.name: surface(m) for m in bpy.data.materials}
    objs = [o for o in sc.objects if o.type == "MESH" and not o.hide_render and o.visible_get()]
    through = {o.name for o in objs if o.data.materials and all(m and (mats[m.name]["clear"] or mats[m.name]["skip"]) for m in o.data.materials)}
    rng = np.random.default_rng(3)
    rows, cache, small, hidden, judged = {}, {}, 0, 0, 0
    rough = {n for n, q in mats.items() if is_rough(q, cache)}
    per_px = 1 / (proj[1] @ np.r_[np.array(cam.matrix_world.normalized().col[1][:3]), 0] * H / 2)      # metres per pixel one metre away
    parts, todo = {}, []

    def open_end(p, n, out):
        """A free border: nothing goes on in the same plane and no wall stands up there."""
        for o, d, r in ((p + n * 0.02 + out * 0.012, -n, 0.03), (p + n * 0.01 - out * 0.004, out, 0.03)):
            ok, _l, nn, _i, ob, _m = sc.ray_cast(dg, o, d, distance=r)
            if ok and ob.name not in fog and (d != -n or nn.dot(n) > 0.8):
                return False
        return True
    fog = {o.name for o in objs if o.data.materials and all(m and mats[m.name]["skip"] for m in o.data.materials)}
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        if not me.polygons:
            ev.to_mesh_clear()
            continue
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.transform(o.matrix_world)
        bm.normal_update()
        co = np.array([v.co[:] for v in bm.verts])
        clip = np.c_[co, np.ones(len(co))] @ proj.T
        front = clip[:, 3] > 1e-6
        s = (clip[:, :2] / np.where(front, clip[:, 3], 1)[:, None] * [0.5, -0.5] + 0.5) * [W, H]
        box = np.r_[np.clip(s[front].min(0), 0, [W, H]), np.clip(s[front].max(0), 0, [W, H])] if front.any() else np.zeros(4)
        w, h = box[2:] - box[:2]
        if o.name not in fog:
            parts[o.name] = (BVHTree.FromBMesh(bm), np.r_[co, [f.calc_center_median()[:] for f in bm.faces]], co.min(0), co.max(0))
        used = {f.material_index for f in bm.faces}
        slots = [m for i, m in enumerate(o.data.materials) if i in used] or [None]
        surf = [mats[m.name] if m else surface(None) for m in slots]
        if min(w, h) <= 0 or all(q["skip"] for q in surf):
            pass
        elif max(w, h) < min_px:
            small += 1
        else:
            c = np.array([f.calc_center_median()[:] for f in bm.faces])
            nrm = np.array([f.normal[:] for f in bm.faces])
            see = np.flatnonzero(((np.array(eye) - c) * nrm).sum(1) > 0)
            see = rng.choice(see, min(30, len(see)), replace=False) if len(see) else np.arange(min(8, len(c)))
            if not seen(sc, dg, eye, c[see], o.name, through - {o.name}):
                hidden += 1
            else:
                judged += 1
                codes, boxy, area = set(), is_box(bm, co), {}
                for f in bm.faces:
                    if (eye - f.calc_center_median()).dot(f.normal) > 0:
                        area[f.material_index] = area.get(f.material_index, 0) + f.calc_area()
                main = [m for i, m in enumerate(o.data.materials) if area.get(i, 0) >= 0.15 * sum(area.values())] or slots
                if any(q["kind"] == "none" and not q["skip"] for q in surf):
                    codes.add("no_material")
                for q in [mats[m.name] if m else surface(None) for m in main]:             # sawn ends, rims and the like do not decide for the whole thing
                    if q["skip"]:
                        continue
                    codes |= {"flat": {"flat_colour"}, "noise": {"noise_only"}}.get(q["kind"], set())
                    if boxy and q["kind"] in ("none", "flat", "noise") and not q["clear"]:
                        codes.add("box")
                    if q["clear"]:
                        codes -= {"flat_colour", "noise_only"}
                    if q["kind"] == "image" and not q["shape"] and even(bm, q, rng, cache):
                        codes |= {"bare_patch"} | ({"box"} if boxy else set())
                if GLASS.search(o.name) and not any(q["clear"] for q in surf):
                    codes.add("opaque_glass")
                rocky = {i for i, m in enumerate(o.data.materials) if m and m.name in rough}

                def look(p):
                    return seen(sc, dg, eye, [p + (eye - p).normalized() * 0.002], o.name, through - {o.name}) > 0 or not sc.ray_cast(dg, eye, (p - eye).normalized(), distance=(p - eye).length * 0.995)[0]
                if rocky and straight_px(bm, s, front, eye, open_end, rocky) >= 60:
                    codes.add("scan_edge")
                if not rocky and len(corners(bm, s, front, eye, look)) >= 3:
                    codes.add("angular")
                for e in bm.edges:
                    if len(e.link_faces) == 2 and front[e.verts[0].index] and front[e.verts[1].index] and e.calc_face_angle(0) > math.radians(75) and np.hypot(*(s[e.verts[0].index] - s[e.verts[1].index])) > 60:
                        codes.add("hard_edge")
                        break
                todo.append((o.name, codes, slots[0].name if slots[0] else None, box, max(w, h)))
        bm.free()
        ev.to_mesh_clear()
    alone = islands(parts, eye, per_px)
    for name, codes, m, box, z in todo:
        codes |= {"floating"} if name in alone else set()
        if codes:
            codes = tuple(sorted(codes, key=RANK.index))
            rows.setdefault((codes, re.sub(r"[\d.\-_]+", "", name), m), []).append((name, box, z))
    out = [{"names": [n for n, _, _ in v], "px": round(max(z for _, _, z in v)), "material": m, "why": list(c), "at": [[int(x) for x in b] for _, b, _ in v]} for (c, _, m), v in rows.items()]
    out.sort(key=lambda r: (RANK.index(r["why"][0]), -r["px"]))
    fails, warns = [r for r in out if FAIL & set(r["why"])], [r for r in out if not FAIL & set(r["why"])]
    if picture:
        a = px.load(picture)[..., :3].copy()
        z = a.shape[1] / W
        for rs, col in ((warns, (1.0, 0.8, 0.1)), (fails, (1.0, 0.15, 0.1))):
            for r in rs:
                for x0, y0, x1, y1 in r["at"]:
                    b = [v * z for v in (x0 - 3, y0 - 3, x1 + 3, y1 + 3)]
                    px.poly(a, [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])], col, 2, close=True)
                if col[1] < 0.5:
                    px.text(a, int(r["at"][0][0] * z), max(0, int(r["at"][0][1] * z) - 22), str(fails.index(r) + 1), (1, 1, 1), 2, back=col)
        px.save(marks or os.path.splitext(picture)[0] + "_marked.png", a)
    for r in out:
        del r["at"]
    codes = {c for r in out for c in r["why"]}
    return {"verdict": "FAIL" if fails else "WARN" if warns else "PASS", "judged": judged, "too_small": small, "hidden": hidden, "fail_things": sum(len(r["names"]) for r in fails),
            "warn_things": sum(len(r["names"]) for r in warns), "fail": fails, "warn": warns, "fix": {c: FIX[c] for c in RANK if c in codes}}


if __name__ == "__main__":
    ap = bx.parser(__doc__)
    ap.add_argument("--camera", help="camera object; default: the camera of the scene")
    ap.add_argument("--min-px", type=int, default=12, help="ignore things smaller than this on screen (longer side)")
    ap.add_argument("--picture", help="a render from the same camera, to draw the findings on")
    ap.add_argument("--marks", help="where to save the marked picture")
    bx.cli(run, ap)
