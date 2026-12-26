"""Scene library of the reference exam (Blender only): parametric objects, materials with known values, lights, camera.

Everything is built in metres, Z up, standing on z = 0. Each object is a list of parts; a part knows how to build itself twice:
high (rounded, dense, what the picture shows) and blockout (few faces, square edges, what a modeller would have after a camera solve).
UVs are metric: 1 UV unit = 1 m on the surface, so a pattern with a pitch of 4 mm really is 4 mm.
Hidden truth goes out through AOVs: k_col (base colour), k_val (roughness, metallic, wear) and k_ex (holes and gaps to ignore).
"""
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

TAU = 2 * math.pi
CLASSES = ("bare_metal", "painted_or_coated", "plastic", "rubber", "wood", "ceramic", "stone_or_concrete", "rust", "leather_or_fabric")


# ---------------------------------------------------------------- shapes: (verts, faces, uv per face corner)
def _fillet(P, rad, n):
    """Round the inner corners of an (r, z) polyline with arcs of radius <= rad."""
    P = [np.asarray(p, float) for p in P]
    out = [P[0]]
    for a, b, c in zip(P, P[1:], P[2:]):
        u, v = a - b, c - b
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        ang = math.acos(np.clip(u @ v / max(lu * lv, 1e-12), -1, 1))
        if ang > math.radians(165):
            out.append(b)
            continue
        t = min(rad / math.tan(ang / 2), 0.45 * lu, 0.45 * lv)
        p, q = b + u / lu * t, b + v / lv * t
        for k in range(n + 1):                                   # quadratic arc is close enough to a circle here
            s = k / n
            out.append((1 - s) ** 2 * p + 2 * s * (1 - s) * b + s * s * q)
    return np.array(out + [P[-1]])


def lathe(prof, seg=128, fil=0.0, rref=None, sx=1.0, sy=1.0):
    P = _fillet(prof, fil, 5) if fil else np.asarray(prof, float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    rr = rref or P[:, 0].max()
    V, rows = [], []
    for r, z in P:
        if r < 1e-7:
            rows.append([len(V)] * seg)
            V.append((0, 0, z))
        else:
            rows.append(list(range(len(V), len(V) + seg)))
            V += [(sx * r * math.cos(TAU * k / seg), sy * r * math.sin(TAU * k / seg), z) for k in range(seg)]
    F, UV = [], []
    for i in range(len(P) - 1):
        for k in range(seg):
            j = (k + 1) % seg
            q = [rows[i][k], rows[i][j], rows[i + 1][j], rows[i + 1][k]]
            t = [(k, i), (k + 1, i), (k + 1, i + 1), (k, i + 1)]
            keep = [n for n in range(4) if q[n] != q[n - 1]]
            if len(keep) > 2:
                F.append([q[n] for n in keep])
                UV += [(t[n][0] / seg * TAU * rr, s[t[n][1]]) for n in keep]
    return np.array(V), F, UV


def box(sx, sy, sz, bev=0.0, seg=4, taper=1.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        k = taper if v.co.z > 0 else 1.0
        v.co = (v.co.x * sx * k, v.co.y * sy * k, (v.co.z + 0.5) * sz)
    if bev:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bev, offset_type="OFFSET", segments=seg, profile=0.5, affect="EDGES", clamp_overlap=True)
    bm.normal_update()
    bm.verts.index_update()
    V = np.array([v.co[:] for v in bm.verts])
    F, UV = [], []
    for f in bm.faces:
        a = max(range(3), key=lambda i: abs(f.normal[i]))
        u, w = ((1, 2), (0, 2), (0, 1))[a]
        F.append([v.index for v in f.verts])
        UV += [(v.co[u], v.co[w]) for v in f.verts]
    bm.free()
    return V, F, UV


def tube(path, r, seg=32, closed=False, flat=1.0):
    """Round bar along a polyline; r may be a list (tapered). flat < 1 squashes the section."""
    P = [Vector(p) for p in path]
    n = len(P)
    R = [r] * n if np.isscalar(r) else list(r)
    T = [((P[(i + 1) % n] if closed or i < n - 1 else P[i]) - (P[i - 1] if closed or i else P[i])).normalized() for i in range(n)]
    u = T[0].orthogonal().normalized()
    V, L, s = [], [0.0], 0.0
    for i in range(n):
        if i:
            u = (u - T[i] * u.dot(T[i])).normalized()
            s += (P[i] - P[i - 1]).length
            L.append(s)
        w = T[i].cross(u)
        V += [P[i] + R[i] * (math.cos(TAU * k / seg) * u + flat * math.sin(TAU * k / seg) * w) for k in range(seg)]
    F, UV = [], []
    rr = max(R)
    for i in range(n if closed else n - 1):
        i2 = (i + 1) % n
        l2 = L[i2] if i2 else s + (P[0] - P[-1]).length
        for k in range(seg):
            j = (k + 1) % seg
            F.append([i * seg + k, i * seg + j, i2 * seg + j, i2 * seg + k])
            UV += [(k / seg * TAU * rr, L[i]), ((k + 1) / seg * TAU * rr, L[i]), ((k + 1) / seg * TAU * rr, l2), (k / seg * TAU * rr, l2)]
    if not closed:
        for ring, rev in ((range(seg), True), (range((n - 1) * seg, n * seg), False)):
            q = list(ring)[::-1] if rev else list(ring)
            F.append(q)
            UV += [(V[i][0], V[i][1]) for i in q]
    return np.array([v[:] for v in V]), F, UV


def arc(a, b, c, n):
    """n + 1 points on a smooth curve a -> c through b (Catmull style, planar or not)."""
    a, b, c = (np.asarray(p, float) for p in (a, b, c))
    m = 2 * b - (a + c) / 2
    t = np.linspace(0, 1, n + 1)[:, None]
    return ((1 - t) ** 2 * a + 2 * t * (1 - t) * m + t * t * c).tolist()


def ring(R, n, z=0.0, axis="z"):
    a = np.linspace(0, TAU, n, endpoint=False)
    p = np.stack([R * np.cos(a), R * np.sin(a), np.full(n, z)], 1)
    return (p if axis == "z" else p[:, [2, 0, 1]] if axis == "x" else p[:, [0, 2, 1]]).tolist()


def make_mesh(name, geo, sharp=40.0, flat=False):
    V, F, UV = geo
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in V], [], F)
    if UV is not None:
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.asarray(UV, np.float32).ravel())
    if not flat:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        me.set_sharp_from_angle(angle=math.radians(sharp))
    me.validate()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


# ---------------------------------------------------------------- objects
class P:
    """One part: `geo(hi)` returns a shape; `mats` and `pats` are the plausible material and pattern families."""

    def __init__(self, what, geo, mats, pats="none", loc=(0, 0, 0), rot=(0, 0, 0), along="v", mark=True):
        self.what, self.geo, self.mats, self.pats = what, geo, mats.split(), pats.split()
        self.M = Matrix.Translation(loc) @ Euler([math.radians(a) for a in rot]).to_matrix().to_4x4()
        self.along, self.mark = along, mark


def S(hi, a, b):
    return a if hi else b


def canister(q):
    R, H = q(.055, .075), q(.23, .30)
    pr = [(0, 0), (R * .8, 0), (R, .015), (R, H * .72), (R * .34, H * .9), (R * .34, H), (0, H)]
    return [P("body", lambda h: lathe(pr, S(h, 160, 24), S(h, .012, 0), R), "paint paint steel", "none pebble dimples"),
            P("neck ring", lambda h: lathe([(R * .3, 0), (R * .5, 0), (R * .5, .014), (R * .3, .014)], S(h, 96, 24), S(h, .002, 0)), "brass steel plastic", loc=(0, 0, H * .88)),
            P("top knob", lambda h: lathe([(0, 0), (R * .2, 0), (R * .2, .02), (R * .46, .024), (R * .46, .05), (0, .052)], S(h, 128, 24), S(h, .003, 0), R * .46), "plastic brass steel", "ribs_u none", loc=(0, 0, H * .97)),
            P("foot ring", lambda h: lathe([(R * .8, 0), (R * 1.06, 0), (R * 1.06, .026), (R * .9, .026)], S(h, 128, 24), S(h, .004, 0), R * 1.06), "rubber plastic", "none ribs_v")]


def toolbox(q):
    X, Y, Z = q(.32, .40), q(.16, .20), q(.12, .16)
    return [P("body", lambda h: box(X, Y, Z, S(h, .006, 0), taper=1.03), "paint plastic", "none pebble dimples"),
            P("lid", lambda h: box(X * 1.05, Y * 1.07, Z * .36, S(h, .010, 0), taper=.95), "paint plastic", "none pebble", loc=(0, 0, Z * 1.0)),
            P("handle", lambda h: tube(arc((-X * .3, 0, Z * 1.34), (0, 0, Z * 1.34 + .075), (X * .3, 0, Z * 1.34), S(h, 40, 8)), .0105, S(h, 32, 8)), "steel rubber plastic", "none ribs_v"),
            P("left latch", lambda h: box(.034, .010, .062, S(h, .003, 0)), "steel chrome", loc=(-X * .28, -Y * .55, Z * .72)),
            P("right latch", lambda h: box(.034, .010, .062, S(h, .003, 0)), "steel chrome", loc=(X * .28, -Y * .55, Z * .72), mark=False)]


def mug(q):
    R, H = q(.040, .048), q(.085, .11)
    pr = [(0, .006), (R * .8, 0), (R * .96, .008), (R, H * .5), (R, H), (R - .005, H), (R - .006, .012), (0, .010)]
    return [P("cup", lambda h: lathe(pr, S(h, 160, 24), S(h, .003, 0), R), "ceramic ceramic enamel", loc=(0, 0, .013)),
            P("handle", lambda h: tube(arc((R * .97, 0, H * .84), (R * 1.75, 0, H * .52), (R * .95, 0, H * .22), S(h, 40, 8)), .0062, S(h, 24, 8), flat=1.4), "ceramic plastic", loc=(0, 0, .013), rot=(0, 0, -35)),
            P("saucer", lambda h: lathe([(0, 0), (R * 1.7, 0), (R * 2.1, .013), (R * 2.05, .016), (R * 1.0, .011), (0, .011)], S(h, 160, 32), S(h, .003, 0), R * 1.8), "wood stone ceramic", "grain none")]


def hammer(q):
    L = q(.27, .33)
    a = (90, 0, 0)
    return [P("head", lambda h: box(.032, .036, .115, S(h, .004, 0)), "steel paint", loc=(-.0575, 0, .020), rot=(0, 90, 0)),
            P("striking face", lambda h: lathe([(0, 0), (.021, 0), (.022, .004), (.022, .022), (.014, .030), (0, .030)], S(h, 96, 24), S(h, .002, 0)), "steel chrome", loc=(.052, 0, .020), rot=(0, 90, 0)),
            P("shaft", lambda h: lathe([(0, 0), (.0125, 0), (.0140, L * .5), (.0120, L * .78), (0, L * .78)], S(h, 64, 16), 0, .013, 1.0, .82), "wood paint plastic", "grain none", loc=(0, .01, .020), rot=a),
            P("grip", lambda h: lathe([(0, 0), (.0165, 0), (.0170, L * .15), (.0155, L * .38), (0, L * .38)], S(h, 96, 16), S(h, .003, 0), .0165, 1.0, .88), "rubber leather", "ribs_v pebble", loc=(0, -L * .66, .020), rot=a)]


def flashlight(q):
    r, L = q(.015, .019), q(.10, .13)
    a = (0, 90, 0)
    z = r * 1.75
    return [P("front head", lambda h: lathe([(0, 0), (r * 1.15, 0), (r * 1.7, L * .16), (r * 1.7, L * .36), (r * 1.5, L * .37), (r * 1.4, L * .3), (0, L * .3)], S(h, 160, 24), S(h, .002, 0), r * 1.7), "paint aluminium steel", loc=(L * .5, 0, z), rot=a),
            P("barrel", lambda h: lathe([(0, 0), (r, 0), (r, L), (0, L)], S(h, 128, 24), S(h, .001, 0), r), "aluminium steel paint plastic", "knurl ribs_v knurl", loc=(-L * .5, 0, z), rot=a),
            P("tail cap", lambda h: lathe([(0, 0), (r * .9, 0), (r * 1.16, .004), (r * 1.16, L * .2), (0, L * .2)], S(h, 128, 24), S(h, .002, 0), r * 1.16), "rubber plastic", "ribs_u none", loc=(-L * .68, 0, z), rot=a),
            P("support block", lambda h: box(L * 1.2, r * 4.2, z - r * 1.72 + .0001 + .001, 0), "wood", mark=False)]


def bottle(q):
    R, H = q(.034, .042), q(.18, .24)
    pr = [(0, 0), (R * .92, 0), (R, .006), (R, H * .66), (R * .42, H * .86), (R * .42, H), (0, H)]
    return [P("body", lambda h: lathe(pr, S(h, 160, 24), S(h, .010, 0), R), "plastic aluminium ceramic paint", "none pebble"),
            P("cap", lambda h: lathe([(0, 0), (R * .55, 0), (R * .55, .024), (R * .5, .028), (0, .028)], S(h, 128, 24), S(h, .002, 0), R * .55), "plastic steel", "ribs_u", loc=(0, 0, H * .93)),
            P("sleeve", lambda h: lathe([(R * .98, 0), (R * 1.05, 0), (R * 1.05, H * .30), (R * .98, H * .30)], S(h, 160, 24), S(h, .001, 0), R * 1.05), "leather fabric rubber", "pebble weave ribs_v", loc=(0, 0, H * .17))]


def caster(q):
    R, W = q(.045, .06), q(.028, .036)
    a = (90, 0, 0)
    tyre = [(R * .62, -W / 2), (R * .92, -W / 2), (R, -W * .22), (R, W * .22), (R * .92, W / 2), (R * .62, W / 2)]
    hub = [(0, -W * .62), (R * .2, -W * .62), (R * .24, -W * .4), (R * .63, -W * .36), (R * .63, W * .36), (R * .24, W * .4), (0, W * .62)]
    T = R * 2 + .012
    return [P("outer ring", lambda h: lathe(tyre, S(h, 192, 32), S(h, .005, 0), R), "rubber plastic", "ribs_u none", loc=(0, 0, R), rot=a),
            P("hub", lambda h: lathe(hub, S(h, 128, 24), S(h, .002, 0), R * .5), "steel plastic paint", loc=(0, 0, R), rot=a),
            P("top plate", lambda h: box(R * 1.9, R * 1.5, .005, S(h, .0012, 0)), "steel paint", loc=(0, 0, T + .002)),
            P("fork side", lambda h: box(R * .62, .004, R * 1.15, S(h, .0012, 0), taper=1.0), "steel paint", loc=(0, -W * .72, R * .95), mark=True),
            P("fork back", lambda h: box(R * .62, .004, R * 1.15, S(h, .0012, 0)), "steel", loc=(0, W * .72, R * .95), mark=False),
            P("fork top", lambda h: box(R * .62, W * 1.6, .004, 0), "steel", loc=(0, 0, T - .002), mark=False)]


def flange(q):
    R, H = q(.050, .065), q(.15, .20)
    out = [P("pipe", lambda h: lathe([(R * .82, 0), (R, 0), (R, H), (R * .82, H), (R * .82, H * .4)], S(h, 160, 24), S(h, .002, 0), R), "paint steel plastic", "none pebble", loc=(0, 0, .012)),
           P("flange", lambda h: lathe([(0, 0), (R * 1.85, 0), (R * 1.85, .018), (R * 1.0, .020), (0, .020)], S(h, 192, 32), S(h, .002, 0), R * 1.85), "steel paint", "none dimples"),
           P("collar", lambda h: lathe([(R, 0), (R * 1.16, 0), (R * 1.16, .036), (R, .036)], S(h, 160, 24), S(h, .003, 0), R * 1.16), "brass rubber steel", "knurl ribs_u", loc=(0, 0, H * .62))]
    for k in range(6):
        t = TAU * (k + .5) / 6
        out.append(P("bolt", lambda h: lathe([(0, 0), (.0095, 0), (.0095, .010), (.0085, .0115), (0, .0115)], 6, 0), "steel brass", loc=(R * 1.45 * math.cos(t), R * 1.45 * math.sin(t), .019), rot=(0, 0, 60 * k + 11), mark=False))
    return out


def helmet(q):
    R = q(.105, .12)
    dome = [(R * math.cos(t), .02 + R * 1.02 * math.sin(t)) for t in np.linspace(0, math.pi / 2, 24)]
    low = [(R * math.cos(t), .02 + R * 1.02 * math.sin(t)) for t in np.linspace(0, math.pi / 2, 7)]
    dome[-1] = low[-1] = (0, .02 + R * 1.02)
    return [P("shell", lambda h: lathe(S(h, dome, low), S(h, 192, 28), 0, R, 1.0, 1.22), "paint plastic", "none pebble"),
            P("rim", lambda h: tube([(x, y * 1.22, .018) for x, y, _ in ring(R * 1.02, S(h, 128, 28))], .0085, S(h, 24, 8), True), "rubber plastic steel", "none ribs_v"),
            P("crest strip", lambda h: tube([(0, 1.22 * R * 1.01 * math.cos(t), .022 + R * 1.03 * math.sin(t)) for t in np.linspace(.12, math.pi - .12, S(h, 64, 14))], .014, S(h, 24, 8), flat=.28), "leather fabric plastic", "pebble weave ribs_v"),
            P("side disc", lambda h: lathe([(0, 0), (.021, 0), (.021, .006), (.017, .010), (0, .010)], S(h, 96, 20), S(h, .001, 0)), "steel brass plastic", loc=(R * .90, -.018, .062), rot=(0, 68, 0))]


def radio(q):
    X, Y, Z = q(.22, .28), q(.075, .095), q(.14, .17)
    y = -Y / 2
    return [P("case", lambda h: box(X, Y, Z, S(h, .012, 0), 5), "plastic wood paint", "none grain pebble", along="u"),
            P("front panel", lambda h: box(X * .56, .006, Z * .70, S(h, .002, 0)), "fabric plastic aluminium", "weave perforated ribs_v", loc=(-X * .16, y - .001, Z * .15)),
            P("big knob", lambda h: lathe([(0, 0), (.020, 0), (.020, .013), (.018, .016), (0, .016)], S(h, 128, 24), S(h, .0012, 0), .020), "aluminium plastic brass", "ribs_u none", loc=(X * .31, y, Z * .66), rot=(90, 0, 0)),
            P("small knob", lambda h: lathe([(0, 0), (.012, 0), (.012, .012), (.0105, .014), (0, .014)], S(h, 96, 24), S(h, .001, 0), .012), "aluminium plastic", loc=(X * .31, y, Z * .30), rot=(90, 0, 0), mark=False),
            P("carry handle", lambda h: tube(arc((-X * .34, 0, Z * .98), (0, 0, Z + .034), (X * .34, 0, Z * .98), S(h, 40, 8)), .0065, S(h, 24, 8), flat=1.8), "leather chrome plastic", "pebble none")]


def kettle(q):
    R, H = q(.075, .09), q(.11, .14)
    pr = [(0, 0), (R * .9, 0), (R, .015), (R * .98, H * .45), (R * .62, H * .95), (R * .55, H), (0, H)]
    top = H + .012
    return [P("body", lambda h: lathe(pr, S(h, 192, 28), S(h, .014, 0), R), "steel enamel copper chrome", "none dimples"),
            P("lid", lambda h: lathe([(0, 0), (R * .57, 0), (R * .56, .007), (R * .2, .017), (0, .018)], S(h, 128, 24), S(h, .002, 0), R * .5), "steel enamel copper", loc=(0, 0, H)),
            P("lid knob", lambda h: lathe([(0, 0), (.007, 0), (.007, .008), (.015, .014), (.016, .022), (.010, .029), (0, .030)], S(h, 96, 24), S(h, .003, 0)), "wood plastic", loc=(0, 0, top)),
            P("handle", lambda h: tube(arc((-R * .72, 0, H * .78), (0, 0, H + .092), (R * .72, 0, H * .78), S(h, 48, 10)), .0085, S(h, 24, 8), flat=1.3), "wood plastic rubber", "grain ribs_v", along="u", rot=(0, 0, 8)),
            P("spout", lambda h: tube(arc((R * .8, 0, H * .30), (R * 1.35, 0, H * .52), (R * 1.75, 0, H * .92), S(h, 24, 6)), np.linspace(.021, .010, S(h, 25, 7)).tolist(), S(h, 48, 10)), "steel enamel", rot=(0, 0, 8))]


def crate(q):
    X, Y, Z = q(.36, .46), q(.24, .30), q(.20, .26)
    out = [P("side boards", lambda h: box(X, Y, Z, S(h, .004, 0)), "wood", "planks"),
           P("lid", lambda h: box(X * 1.05, Y * 1.06, .020, S(h, .004, 0)), "wood paint", "planks grain", loc=(0, 0, Z)),
           P("band", lambda h: box(.036, Y * 1.022, Z * .995, S(h, .001, 0)), "steel brass paint", loc=(-X * .30, 0, 0)),
           P("band 2", lambda h: box(.036, Y * 1.022, Z * .995, S(h, .001, 0)), "steel", loc=(X * .30, 0, 0), mark=False),
           P("grip", lambda h: tube(arc((-.055, -Y * .5, Z * .66), (0, -Y * .5 - .055, Z * .40), (.055, -Y * .5, Z * .66), S(h, 32, 8)), .0095, S(h, 32, 8)), "fabric rubber leather", "ribs_v")]
    return out


def drum(q):
    R, H = q(.27, .30), q(.80, .90)
    pr = [(0, 0), (R, 0)]
    for z in (.33, .66):
        pr += [(R, H * z - .022), (R + .012, H * z), (R, H * z + .022)]
    pr += [(R, H), (R - .014, H), (R - .014, H - .020), (0, H - .020)]
    return [P("wall", lambda h: lathe(pr, S(h, 192, 32), S(h, .006, 0), R), "scan_drum paint", "none"),
            P("top ring", lambda h: lathe([(R * .96, 0), (R * 1.03, 0), (R * 1.03, .034), (R * .96, .034)], S(h, 192, 32), S(h, .006, 0), R), "steel paint", loc=(0, 0, H - .016)),
            P("plug", lambda h: lathe([(0, 0), (.036, 0), (.036, .016), (.030, .020), (0, .020)], S(h, 96, 20), S(h, .002, 0)), "steel plastic brass", loc=(R * .5, -R * .42, H - .020)),
            P("pallet", lambda h: box(R * 2.5, R * 2.5, .07, S(h, .004, 0)), "wood concrete", "planks none", loc=(0, 0, -.07))]


def block(q):
    X, Y, Z = q(.30, .38), q(.18, .22), q(.15, .19)
    return [P("block", lambda h: box(X, Y, Z, S(h, .008, 0), 3), "concrete stone", "none pebble"),
            P("plate", lambda h: box(X * .50, .010, Z * .62, S(h, .002, 0)), "steel paint", "none dimples", loc=(-X * .10, -Y * .5 - .004, Z * .18)),
            P("ring", lambda h: tube(ring(.034, S(h, 96, 20), axis="y"), .0075, S(h, 32, 8), True), "steel paint chrome", loc=(X * .22, 0, Z + .040)),
            P("foot strip", lambda h: box(X * 1.03, Y * 1.05, .022, S(h, .003, 0)), "rubber wood", "ribs_u grain", loc=(0, 0, -.022))]


def padlock(q):
    X, Y, Z = q(.050, .062), q(.022, .028), q(.045, .055)
    r = X * .072
    pts = [(-X * .30, 0, Z * .9), (-X * .30, 0, Z + X * .30)] + [(-X * .30 * math.cos(t), 0, Z + X * .30 + X * .30 * math.sin(t)) for t in np.linspace(.15, math.pi - .15, 24)] + [(X * .30, 0, Z + X * .30), (X * .30, 0, Z * .9)]
    return [P("body", lambda h: box(X, Y, Z, S(h, .0050, 0), 5), "brass steel paint", "none"),
            P("shackle", lambda h: tube(pts, r * 1.35, S(h, 48, 10)), "chrome steel"),
            P("bumper", lambda h: box(X * 1.06, Y * 1.16, Z * .30, S(h, .0045, 0), 5), "rubber plastic", "none ribs_u", loc=(0, 0, -.0015)),
            P("key plate", lambda h: lathe([(0, 0), (.0078, 0), (.0078, .0014), (0, .0018)], S(h, 64, 20), S(h, .0004, 0)), "steel brass", loc=(0, -Y / 2 + .0002, Z * .62), rot=(90, 0, 0), mark=False)]


def mortar(q):
    R, H = q(.060, .072), q(.085, .10)
    pr = [(0, 0), (R * .62, 0), (R * .64, .012), (R * .58, .020), (R, H * .82), (R, H), (R * .82, H), (R * .70, H * .5), (0, H * .22)]
    return [P("bowl", lambda h: lathe(pr, S(h, 192, 28), S(h, .005, 0), R), "stone ceramic wood concrete", "none grain", loc=(0, 0, .008)),
            P("pestle", lambda h: lathe([(0, 0), (.017, .005), (.018, .022), (.0095, .055), (.0110, .115), (.0125, .135), (0, .140)], S(h, 96, 20), S(h, .006, 0), .014), "stone wood ceramic", "none grain", loc=(R * .05, 0, H * .32), rot=(0, 40, 25)),
            P("mat", lambda h: lathe([(0, 0), (R * 1.75, 0), (R * 1.75, .008), (0, .008)], S(h, 192, 32), S(h, .002, 0), R * 1.4), "leather fabric rubber", "pebble weave dimples")]


def lens(q):
    R, H = q(.033, .040), q(.10, .13)
    return [P("lower barrel", lambda h: lathe([(0, 0), (R * .86, 0), (R * .86, H * .28), (R, H * .33), (R, H * .40), (0, H * .40)], S(h, 160, 28), S(h, .0012, 0), R), "paint aluminium", "none", loc=(0, 0, .008)),
            P("ribbed ring", lambda h: lathe([(R * .9, 0), (R * 1.05, 0), (R * 1.05, H * .30), (R * .9, H * .30)], S(h, 192, 28), S(h, .001, 0), R * 1.05), "rubber", "ribs_u", loc=(0, 0, .008 + H * .40)),
            P("upper barrel", lambda h: lathe([(0, 0), (R, 0), (R * 1.12, H * .10), (R * 1.12, H * .30), (R * 1.02, H * .30), (R * .9, H * .2), (0, H * .2)], S(h, 160, 28), S(h, .0012, 0), R), "paint aluminium plastic", loc=(0, 0, .008 + H * .70)),
            P("mount", lambda h: lathe([(0, 0), (R * .80, 0), (R * .80, .008), (0, .008)], S(h, 160, 28), S(h, .001, 0)), "chrome steel brass", mark=False)]


def handwheel(q):
    R = q(.075, .095)
    z = q(.10, .13)
    out = [P("rim", lambda h: tube(ring(R, S(h, 160, 32), z), .0105, S(h, 40, 8), True), "paint steel", "none pebble"),
           P("hub", lambda h: lathe([(0, 0), (.021, 0), (.021, .030), (.013, .036), (0, .036)], S(h, 96, 20), S(h, .002, 0)), "steel brass", loc=(0, 0, z - .016)),
           P("stem", lambda h: lathe([(0, 0), (.017, 0), (.017, z - .02), (0, z - .02)], S(h, 128, 20), S(h, .001, 0), .017), "steel brass", "ribs_v knurl"),
           P("base block", lambda h: box(R * 1.15, R * 1.15, .036, S(h, .005, 0)), "paint concrete steel", "none dimples")]
    for k in range(4):
        out.append(P("spoke", lambda h: tube([(.015, 0, z), (R, 0, z)], .0062, S(h, 24, 6)), "paint", rot=(0, 0, 90 * k + 20), mark=False))
    return out


def bell(q):
    R, H = q(.052, .064), q(.055, .07)
    pr = [(R, 0), (R * .97, .004), (R * .86, H * .32), (R * .74, H * .68), (R * .45, H * .95), (0, H)]
    return [P("dome", lambda h: lathe(pr, S(h, 192, 32), S(h, .006, 0), R), "brass steel copper chrome", loc=(0, 0, .030)),
            P("base", lambda h: lathe([(0, 0), (R * 1.35, 0), (R * 1.35, .018), (R * 1.15, .026), (0, .026)], S(h, 192, 32), S(h, .003, 0), R * 1.35), "wood paint plastic stone", "grain none"),
            P("button", lambda h: lathe([(0, 0), (.0055, 0), (.0055, .012), (.0125, .015), (.0125, .021), (.006, .026), (0, .0265)], S(h, 96, 20), S(h, .002, 0)), "plastic steel wood", loc=(0, 0, .028 + H))]


def paintcan(q):
    R, H = q(.075, .09), q(.17, .20)
    return [P("wall", lambda h: lathe([(0, 0), (R, 0), (R, H), (0, H)], S(h, 192, 28), S(h, .002, 0), R), "steel paint scan_can", "none ribs_v"),
            P("lid", lambda h: lathe([(0, 0), (R * .86, 0), (R * .84, .004), (R * .70, .004), (R * .68, -.003), (0, -.003)][::1], S(h, 192, 28), S(h, .0015, 0), R * .8), "steel plastic", loc=(0, 0, H + .003)),
            P("upper bead", lambda h: tube(ring(R * .97, S(h, 160, 28), H), .0052, S(h, 24, 8), True), "steel chrome"),
            P("wire handle", lambda h: tube([(-R * 1.02, -.004, H * .80)] + [(-R * 1.05 * math.cos(t), -.01 - R * .62 * math.sin(t), H * .80 - R * .85 * math.sin(t)) for t in np.linspace(.1, math.pi - .1, S(h, 40, 10))] + [(R * 1.02, -.004, H * .80)], .0024, S(h, 16, 6)), "steel", mark=False),
            P("grip sleeve", lambda h: tube([(-.032, -.01 - R * .62, H * .80 - R * .85), (.032, -.01 - R * .62, H * .80 - R * .85)], .0085, S(h, 32, 8)), "wood plastic", "none")]


def stool(q):
    R, H = q(.15, .18), q(.34, .42)
    pr = [(0, 0), (R * .92, 0), (R, .018), (R, .048), (R * .90, .066), (0, .076)]
    out = [P("seat", lambda h: lathe(pr, S(h, 192, 32), S(h, .018, 0), R), "leather fabric", "pebble weave", loc=(0, 0, H)),
           P("under plate", lambda h: lathe([(0, 0), (R * .86, 0), (R * .86, .016), (0, .016)], S(h, 160, 32), S(h, .002, 0)), "wood steel paint", loc=(0, 0, H - .016)),
           P("foot ring", lambda h: tube(ring(R * 1.03, S(h, 160, 32), H * .34), .0085, S(h, 32, 8), True), "steel chrome paint")]
    for k in range(4):
        t = TAU * (k + .35) / 4
        a, b = (R * .72 * math.cos(t), R * .72 * math.sin(t), H - .010), (R * 1.16 * math.cos(t), R * 1.16 * math.sin(t), .012)
        out.append(P("leg", lambda h, a=a, b=b: tube([a, b], .0125, S(h, 40, 8)), "paint steel wood", mark=k == 3))
        out.append(P("foot", lambda h, b=b: lathe([(0, 0), (.018, 0), (.016, .030), (0, .030)], S(h, 48, 12), S(h, .003, 0)), "rubber", loc=(b[0], b[1], 0), mark=False))
    return out


def planter(q):
    R, H = q(.085, .105), q(.15, .19)
    pr = [(0, 0), (R * .70, 0), (R * .96, H * .78), (R * 1.08, H * .78), (R * 1.10, H), (R * .98, H), (R * .92, H * .84), (0, H * .84)]
    return [P("pot", lambda h: lathe(pr, S(h, 192, 32), S(h, .005, 0), R), "terracotta concrete ceramic paint", "none pebble ribs_v", loc=(0, 0, .010)),
            P("saucer", lambda h: lathe([(0, .004), (R * .90, 0), (R * 1.12, .026), (R * 1.06, .026), (R * .88, .008), (0, .010)], S(h, 192, 32), S(h, .003, 0), R), "terracotta plastic steel"),
            P("tag", lambda h: box(.034, .004, .075, S(h, .0012, 0)), "wood aluminium plastic", "grain none", loc=(R * .30, -R * .30, H * .92), rot=(6, 4, 14))]


def dumbbell(q):
    R, L = q(.045, .055), q(.24, .28)
    a = (0, 90, 0)
    z = R * math.cos(math.pi / 6)
    head = lambda h: lathe([(0, 0), (R * .86, 0), (R, .008), (R, .056), (R * .86, .064), (0, .064)], 6, 0)
    return [P("left head", head, "rubber paint steel", "none pebble", loc=(-L / 2, 0, z), rot=(30, 90, 0)),
            P("right head", head, "rubber paint steel", "none pebble", loc=(L / 2 - .064, 0, z), rot=(30, 90, 0)),
            P("bar", lambda h: lathe([(0, 0), (.0135, 0), (.0150, L * .25), (.0135, L * .5), (0, L * .5)], S(h, 128, 24), S(h, .001, 0), .0145), "chrome steel", "knurl", loc=(-L * .25, 0, z), rot=a),
            P("collar", lambda h: lathe([(0, 0), (.021, 0), (.021, .010), (0, .010)], S(h, 96, 20), S(h, .001, 0)), "chrome steel plastic", loc=(-L / 2 + .063, 0, z), rot=a)]


def jerrycan(q):
    X, Y, Z = q(.24, .30), q(.12, .15), q(.30, .36)
    return [P("body", lambda h: box(X, Y, Z, S(h, .020, 0), 6), "paint plastic scan_can", "none pebble dimples"),
            P("side pad", lambda h: box(X * .58, .010, Z * .50, S(h, .004, 0)), "paint plastic rubber", "ribs_v none", loc=(0, -Y / 2 - .003, Z * .20)),
            P("cap", lambda h: lathe([(0, 0), (.026, 0), (.026, .022), (.022, .026), (0, .026)], S(h, 128, 24), S(h, .002, 0), .026), "plastic steel brass", "ribs_u", loc=(X * .30, 0, Z - .002)),
            P("handle", lambda h: tube([(-X * .36, 0, Z * .97), (-X * .34, 0, Z + .034), (X * .08, 0, Z + .034), (X * .10, 0, Z * .97)], .0105, S(h, 32, 8)), "paint steel plastic")]


def pump(q):
    R, H = q(.045, .055), q(.12, .15)
    a = (0, 90, 0)
    z = R + .016
    return [P("motor", lambda h: lathe([(0, 0), (R * .92, 0), (R, .006), (R, H), (0, H)], S(h, 160, 28), S(h, .003, 0), R), "paint aluminium", "ribs_u none", loc=(-H * .9, 0, z), rot=a),
            P("front cover", lambda h: lathe([(0, 0), (R * 1.22, 0), (R * 1.22, .030), (R * .9, .046), (0, .048)], S(h, 160, 28), S(h, .004, 0), R * 1.2), "steel paint aluminium", "none dimples", loc=(H * .1, 0, z), rot=a),
            P("outlet", lambda h: lathe([(0, 0), (.017, 0), (.017, .034), (.023, .036), (.023, .048), (.014, .048), (.014, .02), (0, .02)], S(h, 96, 20), S(h, .001, 0)), "brass steel plastic", loc=(H * .1 + .016, 0, z + R * 1.1)),
            P("base plate", lambda h: box(H * 1.9, R * 2.3, .016, S(h, .002, 0)), "steel paint wood rubber", "none dimples", loc=(-H * .22, 0, 0))]


OBJECTS = dict(canister=canister, toolbox=toolbox, mug=mug, hammer=hammer, flashlight=flashlight, bottle=bottle, caster=caster, flange=flange,
               helmet=helmet, radio=radio, kettle=kettle, crate=crate, drum=drum, block=block, padlock=padlock, mortar=mortar, lens=lens,
               handwheel=handwheel, bell=bell, paintcan=paintcan, stool=stool, planter=planter, dumbbell=dumbbell, jerrycan=jerrycan, pump=pump)


# ---------------------------------------------------------------- material values
PAINTS = [(.42, .022, .020), (.020, .085, .30), (.030, .150, .062), (.64, .36, .022), (.60, .155, .014), (.70, .70, .67), (.40, .41, .40),
          (.062, .064, .068), (.024, .024, .026), (.100, .112, .046), (.50, .42, .27), (.030, .20, .22), (.17, .022, .038), (.12, .20, .34)]
LEATHERS = [(.13, .045, .016), (.035, .018, .012), (.24, .115, .045), (.020, .019, .019), (.11, .020, .018)]
FABRICS = [(.16, .15, .09), (.04, .06, .12), (.36, .31, .22), (.05, .05, .052), (.30, .05, .04), (.09, .12, .07)]
WOODS = [(.42, .24, .115), (.22, .098, .042), (.52, .34, .19), (.095, .045, .022), (.33, .20, .10)]
STONES = [(.46, .45, .42), (.16, .16, .165), (.055, .057, .060), (.33, .24, .18)]


def material_spec(kind, r):
    """Draw one material of a family: class, linear base colour, roughness, metallic, wear and micro variation."""
    u = r.uniform
    pick = lambda L: np.clip(np.array(L[r.integers(len(L))]) * u(.85, 1.18) * r.uniform(.94, 1.06, 3), .012, .85)
    s = dict(cls="", col=None, rough=.5, metal=0, wear=None, rvar=u(.01, .045), tvar=u(.05, .22), slope=u(.12, .28))
    if kind in ("paint", "enamel"):
        s.update(cls="painted_or_coated", col=pick(PAINTS), rough=u(.10, .22) if kind == "enamel" else float(r.choice([u(.12, .28), u(.30, .50), u(.52, .78)])))
        s["wear"] = [None, "chip_steel", "chip_rust", "chip_steel"][r.integers(4)] if kind == "paint" else None
    elif kind in ("steel", "aluminium", "brass", "copper", "chrome"):
        c, lo, hi = dict(steel=((.56, .55, .53), .18, .60), aluminium=((.90, .905, .91), .25, .62), brass=((.88, .72, .40), .12, .50),
                         copper=((.93, .62, .50), .12, .45), chrome=((.55, .555, .55), .04, .16))[kind]
        s.update(cls="bare_metal", col=np.array(c) * u(.92, 1.0), rough=u(lo, hi), metal=1, tvar=u(.02, .08))
        s["wear"] = "rust_spots" if kind == "steel" and u(0, 1) < .45 else None
    elif kind == "plastic":
        s.update(cls="plastic", col=pick(PAINTS), rough=u(.18, .70), tvar=u(.0, .06))
    elif kind == "rubber":
        s.update(cls="rubber", col=np.full(3, u(.016, .050)) * r.uniform(.95, 1.05, 3), rough=u(.58, .92), tvar=u(.05, .2))
    elif kind == "wood":
        s.update(cls="wood", col=pick(WOODS), rough=float(r.choice([u(.20, .38), u(.52, .80)])), tvar=u(.1, .25), slope=u(.03, .07))
    elif kind == "ceramic":
        s.update(cls="ceramic", col=pick(PAINTS[5:7] + PAINTS[8:12]), rough=u(.07, .24), tvar=u(.0, .06))
    elif kind == "terracotta":
        s.update(cls="ceramic", col=np.array((.38, .150, .078)) * u(.8, 1.15), rough=u(.78, .95), tvar=u(.1, .25))
    elif kind == "concrete":
        s.update(cls="stone_or_concrete", col=np.array((.27, .26, .235)) * u(.7, 1.45), rough=u(.80, .95), tvar=u(.2, .4))
    elif kind == "stone":
        s.update(cls="stone_or_concrete", col=pick(STONES), rough=float(r.choice([u(.12, .32), u(.55, .85)])), tvar=u(.2, .45))
    elif kind == "leather":
        s.update(cls="leather_or_fabric", col=pick(LEATHERS), rough=u(.36, .66), tvar=u(.1, .3))
    elif kind == "fabric":
        s.update(cls="leather_or_fabric", col=pick(FABRICS), rough=u(.82, .98), tvar=u(.05, .2), slope=u(.35, .6))
    elif kind.startswith("scan_"):
        s.update(cls="painted_or_coated", scan=("rusty_metal_02", "painted_concrete", "green_metal_rust", "blue_metal_plate", "rust_coarse_01")[r.integers(5)])
        if s["scan"] == "rust_coarse_01":
            s["cls"] = "rust"
    else:
        raise KeyError(kind)
    return s


# which pattern belongs to which material family; anything else falls back to the family's own pattern or to none
FITS = dict(grain="wood", planks="wood", weave="fabric", pebble="leather plastic paint rubber concrete terracotta steel", dimples="paint steel copper aluminium rubber",
            ribs_u="*", ribs_v="*", knurl="steel aluminium brass chrome paint", perforated="steel aluminium plastic", none="*")
OWN = dict(wood="grain", fabric="weave", leather="pebble")


def fit_pattern(kind, pat, u):
    """Keep `pat` when it is plausible on this material; cloth, leather and most wood always show their own structure."""
    if kind in OWN and not (pat in ("planks", "ribs_v") and pat in FITS and (kind in FITS[pat] or kind == "fabric")):
        return OWN[kind] if u < .8 else "none"
    return pat if FITS[pat] == "*" or kind in FITS[pat].split() else "none"


# mm: smallest and largest pitch that is plausible per pattern
PITCH = dict(ribs_u=(2.5, 14), ribs_v=(3, 16), knurl=(1.2, 3.5), weave=(1.5, 5), dimples=(4, 12), pebble=(1.6, 5), grain=(4, 11), planks=(55, 110), perforated=(4, 10))


class G:
    """Tiny node-graph helper: numbers or sockets go in, a socket comes out."""

    def __init__(self, mat):
        self.t = mat.node_tree
        self.t.nodes.clear()

    def n(self, kind, ins=(), **props):
        nd = self.t.nodes.new("ShaderNode" + kind)
        for k, v in props.items():
            setattr(nd, k, v)
        for k, v in dict(ins).items():
            self.put(nd.inputs[k], v)
        return nd

    def put(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.t.links.new(v, sock)
        elif v is not None:
            sock.default_value = v

    def m(self, op, a, b=0.0, c=0.0, clamp=False):
        nd = self.n("Math", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)[:len(nd.inputs)]):
            self.put(nd.inputs[i], v)
        return nd.outputs[0]

    def mix(self, f, a, b):
        nd = self.n("Mix", data_type="RGBA")
        for i, v in ((0, f), (6, a), (7, b)):
            self.put(nd.inputs[i], (*map(float, v), 1.0) if isinstance(v, (tuple, list, np.ndarray)) else v)
        return nd.outputs[2]

    def lerp(self, f, a, b):
        return self.m("ADD", a, self.m("MULTIPLY", f, self.m("SUBTRACT", b, a)))

    def step(self, x, lo, hi):
        nd = self.n("MapRange", {0: x, 1: lo, 2: hi, 3: 0.0, 4: 1.0}, interpolation_type="SMOOTHSTEP")
        return nd.outputs[0]

    def noise(self, vec, mm, detail=3.0, rough=.5):
        return self.n("TexNoise", {"Vector": vec, "Scale": 1000.0 / mm, "Detail": detail, "Roughness": rough}).outputs[0]


def _pattern(g, kind, p, u, v, obj):
    """Height 0..1 of a pattern with pitch p (mm) at metric coordinates u, v (mm). Returns (height, hole mask or None, tint)."""
    m = g.m
    sin = lambda x, per: m("SINE", m("MULTIPLY", x, TAU / per))
    if kind in ("ribs_u", "ribs_v"):
        h = m("ADD", .5, m("MULTIPLY", .5, sin(u if kind == "ribs_u" else v, p)))
        return m("POWER", h, .7), None, h
    if kind == "knurl":
        a, b = m("DIVIDE", m("ADD", u, v), math.sqrt(2)), m("DIVIDE", m("SUBTRACT", u, v), math.sqrt(2))
        h = m("MULTIPLY", m("ABSOLUTE", sin(a, 2 * p)), m("ABSOLUTE", sin(b, 2 * p)))
        return h, None, h
    if kind == "weave":
        h = m("POWER", m("ABSOLUTE", m("MULTIPLY", sin(u, 2 * p), sin(v, 2 * p))), .6)
        return h, None, h
    vec = g.n("CombineXYZ", {0: u, 1: v}).outputs[0]
    if kind in ("dimples", "pebble"):
        nd = g.n("TexVoronoi", {"Vector": vec, "Scale": 1.0 / p, "Randomness": .35 if kind == "dimples" else .6}, voronoi_dimensions="2D", feature="F1")
        d = g.step(nd.outputs["Distance"], .08, .62)
        h = d if kind == "dimples" else m("SUBTRACT", 1.0, d)
        return h, None, h
    if kind == "grain":
        w = g.n("TexNoise", {"Vector": g.n("VectorMath", {0: vec, 1: (.012, .10, 0)}, operation="MULTIPLY").outputs[0], "Scale": 1.0 / p * 8, "Detail": 2.0}).outputs[0]
        h = m("ADD", .5, m("MULTIPLY", .5, sin(m("ADD", v, m("MULTIPLY", w, p * 1.6)), p)))
        return h, None, h
    if kind == "planks":
        f = m("FRACT", m("DIVIDE", v, p))
        gap = m("SUBTRACT", 1.0, g.step(m("MULTIPLY", m("MINIMUM", f, m("SUBTRACT", 1.0, f)), p), .6, 2.2))
        tint = g.n("TexWhiteNoise", {"W": m("FLOOR", m("DIVIDE", v, p))}, noise_dimensions="1D").outputs[0]
        fib = g.n("TexNoise", {"Vector": g.n("VectorMath", {0: vec, 1: (.02, .6, 0)}, operation="MULTIPLY").outputs[0], "Scale": 1.0, "Detail": 4.0}).outputs[0]
        return m("SUBTRACT", 1.0, gap), gap, m("ADD", m("MULTIPLY", tint, .6), m("MULTIPLY", fib, .6))
    if kind == "perforated":
        fu, fv = (m("SUBTRACT", m("FRACT", m("DIVIDE", x, p)), .5) for x in (u, v))
        d = m("SQRT", m("ADD", m("MULTIPLY", fu, fu), m("MULTIPLY", fv, fv)))
        hole = m("SUBTRACT", 1.0, g.step(d, .26, .30))
        return m("SUBTRACT", 1.0, hole), hole, None
    raise KeyError(kind)


def build_material(name, s, r, tex_dir=None):
    """Principled material with bump, variation, wear and the hidden AOVs. `s` comes from material_spec (plus pat, pitch, along, size_m)."""
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    g = G(mat)
    m = g.m
    uv = g.n("UVMap", uv_map="UVMap").outputs[0]
    sep = g.n("SeparateXYZ", {0: uv})
    u, v = m("MULTIPLY", sep.outputs[0], 1000.0), m("MULTIPLY", sep.outputs[1], 1000.0)
    if s.get("along") == "u":
        u, v = v, u
    obj = g.n("VectorMath", {0: g.n("TexCoord").outputs["Object"], 1: tuple(r.uniform(-3, 3, 3))}, operation="ADD").outputs[0]
    size = s["size_mm"]
    hole = None
    height = m("MULTIPLY", g.noise(obj, max(size * .35, 8), 1.0), size * .35 * .012)          # slow waviness, slope about 0.01
    if s.get("scan"):
        t = s["scan"]
        tile = s["tile_m"]
        k = g.n("VectorMath", {0: uv, 1: (1 / tile, 1 / tile, 1)}, operation="MULTIPLY").outputs[0]

        def img(suffix, data):
            im = bpy.data.images.load(os.path.join(tex_dir, t, f"{t}_{suffix}.jpg"), check_existing=True)
            im.colorspace_settings.name = "Non-Color" if data else "sRGB"
            return g.n("TexImage", {0: k}, image=im).outputs[0]
        col = img("diff", False)
        arm = g.n("SeparateColor", {0: img("arm", True)})
        rough, metal = arm.outputs[1], 0.0
        c = g.n("SeparateColor", {0: col})
        if t == "rusty_metal_02":
            wear = m("GREATER_THAN", m("DIVIDE", m("SUBTRACT", c.outputs[0], c.outputs[2]), m("ADD", c.outputs[0], .001)), .62)
        elif t == "painted_concrete":
            wear = m("LESS_THAN", c.outputs[1], m("MULTIPLY", c.outputs[0], 1.35))
        else:
            wear = 0.0
        nrm = g.n("NormalMap", {1: img("nor_gl", True)}, uv_map="UVMap").outputs[0]
    else:
        cloud = g.noise(obj, max(size * .18, 5), 4.0, .6)
        col = g.n("Mix", {0: 1.0, 6: (*map(float, s["col"]), 1.0)}, data_type="RGBA", blend_type="MULTIPLY")
        k = m("ADD", 1 - s["tvar"] * .5, m("MULTIPLY", cloud, s["tvar"]))
        smear = g.noise(obj, max(size * .10, 4), 3.0)
        rough = m("ADD", s["rough"], m("MULTIPLY", m("SUBTRACT", smear, .5), s["rvar"] * 5))
        metal, wear, nrm = float(s["metal"]), 0.0, None
        if s["pat"] != "none":
            p = s["pitch"]
            h, hole, tint = _pattern(g, s["pat"], p, u, v, obj)
            amp = {"planks": .9, "perforated": .6, "grain": .012 * p}.get(s["pat"], s["slope"] * p * math.sqrt(2) / math.pi)      # mm
            height = m("ADD", height, m("MULTIPLY", h, amp))
            if tint is not None:
                d = {"grain": .45, "planks": .45, "weave": .30}.get(s["pat"], .10)
                k = m("MULTIPLY", k, m("ADD", 1 - d, m("MULTIPLY", tint, d)) if s["pat"] != "grain" else m("ADD", 1 - d / 2, m("MULTIPLY", tint, d)))
        kk = g.n("CombineColor", {0: k, 1: k, 2: k}).outputs[0]
        g.put(col.inputs[7], kk)
        col = col.outputs[2]
        if s["wear"]:
            bev = g.n("Bevel", {0: size * .018 / 1000}, samples=6).outputs[0]
            edge = m("SUBTRACT", 1.0, g.n("VectorMath", {0: bev, 1: g.n("NewGeometry").outputs["Normal"]}, operation="DOT_PRODUCT").outputs["Value"])
            f = m("ADD", g.noise(obj, s["wear_mm"], 5.0, .55), m("MULTIPLY", edge, .9))
            wear = g.step(f, s["wear_t"], s["wear_t"] + .012)
            c2, r2, m2, dh = dict(chip_steel=((.50, .49, .47), .38, 1.0, -.15), chip_rust=((.20, .070, .024), .86, 0.0, -.10), rust_spots=((.19, .066, .022), .88, 0.0, .06))[s["wear"]]
            var = g.noise(obj, s["wear_mm"] * .4, 3.0)
            col = g.mix(wear, col, g.mix(var, [x * .6 for x in c2], [x * 1.4 for x in c2]))
            rough = g.lerp(wear, rough, m("ADD", r2 - .06, m("MULTIPLY", var, .12)))
            metal = g.lerp(wear, metal, m2)
            height = m("ADD", height, m("MULTIPLY", wear, dh))
        if hole is not None:
            dark = .02 if s["pat"] == "perforated" else .25
            col = g.mix(hole, col, g.mix(0.0, [x * dark for x in s["col"]], (0, 0, 0)))
            rough = g.lerp(hole, rough, .95)
            metal = g.lerp(hole, metal, 0.0)
    probe = g.n("Value")
    probe.label = "probe"                                     # shifts all roughness for the sensitivity pass
    probe.outputs[0].default_value = 0.0
    rough = m("MINIMUM", m("MAXIMUM", m("ADD", rough, probe.outputs[0]), .03), 1.0)
    bump = g.n("Bump", {"Strength": 1.0, "Distance": .001, "Height": height, "Normal": nrm})
    b = g.n("BsdfPrincipled", {"Base Color": col, "Roughness": rough, "Metallic": metal, "Normal": bump.outputs[0]})
    g.put(g.n("OutputMaterial").inputs[0], b.outputs[0])
    g.put(g.n("OutputAOV", aov_name="k_col").inputs[0], col)
    g.put(g.n("OutputAOV", aov_name="k_val").inputs[0], g.n("CombineColor", {0: rough, 1: metal, 2: wear}).outputs[0])
    g.put(g.n("OutputAOV", aov_name="k_ex").inputs[1], hole if hole is not None else 0.0)
    return mat


def plain_material(name, col, rough, noise=.0):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    g = G(mat)
    c = (*map(float, col), 1.0)
    if noise:
        k = g.m("ADD", 1 - noise / 2, g.m("MULTIPLY", g.noise(g.n("TexCoord").outputs["Object"], 60, 5.0, .6), noise))
        nd = g.n("Mix", {0: 1.0, 6: c, 7: g.n("CombineColor", {0: k, 1: k, 2: k}).outputs[0]}, data_type="RGBA", blend_type="MULTIPLY")
        c = nd.outputs[2]
    b = g.n("BsdfPrincipled", {"Base Color": c, "Roughness": rough})
    g.put(g.n("OutputMaterial").inputs[0], b.outputs[0])
    return mat


# ---------------------------------------------------------------- light, world, camera
def kelvin_rgb(T):
    """Linear Rec.709 colour of a black body (CIE daylight-free Planck fit), luminance 1."""
    x = (-.2661239e9 / T ** 3 - .2343589e6 / T ** 2 + .8776956e3 / T + .179910) if T < 4000 else (-3.0258469e9 / T ** 3 + 2.1070379e6 / T ** 2 + .2226347e3 / T + .240390)
    y = (-.9549476 * x ** 3 - 1.37418593 * x ** 2 + 2.09137015 * x - .16748867) if T < 4000 else (3.0817580 * x ** 3 - 5.87338670 * x ** 2 + 3.75112997 * x - .37001483)
    XYZ = np.array([x / y, 1.0, (1 - x - y) / y])
    rgb = np.array([[3.2404542, -1.5371385, -.4985314], [-.9692660, 1.8760108, .0415560], [.0556434, -.2040259, 1.0572252]]) @ XYZ
    return np.clip(rgb, .01, None)


def direction(az_deg, el_deg, cam_pos, target):
    """World unit vector towards a light given camera-relative azimuth (0 behind the camera, + right of the picture) and elevation."""
    b = np.array([cam_pos[0] - target[0], cam_pos[1] - target[1], 0.0])
    b /= np.linalg.norm(b)
    right = np.array([-b[1], b[0], 0.0])                       # picture right for a camera that looks along -b
    a, e = math.radians(az_deg), math.radians(el_deg)
    return math.cos(e) * (math.cos(a) * b + math.sin(a) * right) + np.array([0, 0, math.sin(e)])


def set_world(path, rot, strength, clamp=None):
    """HDRI world turned by `rot` radians about Z; `clamp` limits its radiance (kills the sun when only the fill is wanted)."""
    w = bpy.data.worlds.new("W")
    if w.node_tree is None:
        w.use_nodes = True
    g = G(w)
    vec = g.n("Mapping", {"Vector": g.n("TexCoord").outputs["Generated"], "Rotation": (0, 0, rot)}).outputs[0]
    im = bpy.data.images.load(path, check_existing=True)
    col = g.n("TexEnvironment", {0: vec}, image=im).outputs[0]
    if clamp:
        col = g.n("VectorMath", {0: col, 1: (clamp,) * 3}, operation="MINIMUM").outputs[0]
    bg = g.n("Background", {0: col, 1: strength})
    out = g.t.nodes.new("ShaderNodeOutputWorld")
    g.put(out.inputs[0], bg.outputs[0])
    bpy.context.scene.world = w
    return im


def hdri_stats(path):
    """Mean radiance and the brightest compact source of an equirect map: (array, mean luminance, unit direction before rotation, angular diameter)."""
    im = bpy.data.images.load(path, check_existing=True)
    w, h = im.size
    a = np.empty(w * h * im.channels, np.float32)
    im.pixels.foreach_get(a)
    a = a.reshape(h, w, im.channels)[..., :3].astype(float)              # row 0 = bottom
    Y = a @ np.array([.2126, .7152, .0722])
    el = ((np.arange(h) + .5) / h - .5) * math.pi
    om = np.cos(el)[:, None] * (math.pi / h) * (TAU / w)
    i, j = divmod(int(np.argmax(Y)), w)
    phi = TAU * (np.arange(w) + .5) / w
    d = np.stack([-np.cos(phi)[None] * np.cos(el)[:, None], np.sin(phi)[None] * np.cos(el)[:, None], np.repeat(np.sin(el)[:, None], w, 1)], -1)
    near = (d @ d[i, j] > math.cos(math.radians(12))) & (Y > .15 * Y.max())
    E = (Y * om)[near]
    c = (d[near] * E[:, None]).sum(0)
    return a, float((Y * om).sum() / (4 * math.pi)), c / np.linalg.norm(c), 2 * math.degrees(math.sqrt((om * near).sum() / math.pi))


def camera(pos, target, lens, roll=0.0, res=(1600, 1200), fstop=None):
    sc = bpy.context.scene
    cam = bpy.data.cameras.new("Cam")
    cam.lens, cam.sensor_width, cam.sensor_fit = lens, 36.0, "HORIZONTAL" if res[0] >= res[1] else "VERTICAL"
    if cam.sensor_fit == "VERTICAL":
        cam.sensor_height = 36.0
    ob = bpy.data.objects.new("Cam", cam)
    sc.collection.objects.link(ob)
    q = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y")
    ob.matrix_world = Matrix.Translation(pos) @ q.to_matrix().to_4x4() @ Matrix.Rotation(math.radians(roll), 4, "Z")
    cam.clip_start, cam.clip_end = 1e-3, 1e3
    if fstop:
        cam.dof.use_dof, cam.dof.focus_distance, cam.dof.aperture_fstop = True, (Vector(target) - Vector(pos)).length, fstop
    sc.camera = ob
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = *res, 100
    return ob


def cv_camera(ob, res):
    """(R world->camera cv, t, focal px) of a Blender camera."""
    M = np.array(ob.matrix_world)
    R = np.diag([1.0, -1.0, -1.0]) @ M[:3, :3].T
    return R, -R @ M[:3, 3], ob.data.lens / 36.0 * max(res)


def setup_cycles(samples, gpu=True):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    c = sc.cycles
    c.samples, c.use_adaptive_sampling, c.use_denoising = samples, True, True
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.caustics_reflective = 6, 4, 4, False
    c.sample_clamp_indirect = 20.0
    if gpu:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for t in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                pr.compute_device_type = t
                pr.get_devices()
            except TypeError:
                continue
            for d in pr.devices:
                d.use = d.type == t
            if any(d.use for d in pr.devices):
                c.device = "GPU"
                return t
    c.device = "CPU"
    return "CPU"


def enable_passes():
    vl = bpy.context.view_layer
    vl.use_pass_object_index = vl.use_pass_normal = vl.use_pass_position = True
    for n, t in (("k_col", "COLOR"), ("k_val", "COLOR"), ("k_ex", "VALUE")):
        a = vl.aovs.add()
        a.name, a.type = n, t


def render_exr(path):
    """Render the scene camera to a multilayer EXR and return {pass name: HxWxC float array, row 0 = top}."""
    import OpenImageIO as oiio                                  # ships with Blender
    sc = bpy.context.scene
    im = sc.render.image_settings
    if hasattr(im, "media_type"):
        im.media_type = "MULTI_LAYER_IMAGE"
    im.file_format, im.color_depth, im.exr_codec = "OPEN_EXR_MULTILAYER", "32", "ZIP"
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    f = oiio.ImageInput.open(path)
    if f is None:
        raise IOError(oiio.geterror())
    out, part = {}, 0
    while f.seek_subimage(part, 0):                             # Blender 5 writes one EXR part per pass, older versions one part for all
        sp = f.spec()
        a = f.read_image(part, 0, 0, sp.nchannels, "float").reshape(sp.height, sp.width, sp.nchannels)
        for i, n in enumerate(sp.channelnames):
            key, ch = n.rsplit(".", 1)
            out.setdefault(key.split(".", 1)[-1], {})[ch] = a[..., i]
        part += 1
    f.close()
    order = "RGBAXYZUVW"
    return {k: np.stack([c[x] for x in sorted(c, key=order.index)], -1) for k, c in out.items()}
