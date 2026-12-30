"""Hammer map (.vmf) writer. Source units: player 32x32x72, eyes 64, step <= 18."""
import math
from contextlib import contextmanager
from pathlib import Path
from config import ROOT

NODRAW, SKYBOX, TRIGGER, CLIP = ("TOOLS/TOOLSNODRAW", "TOOLS/TOOLSSKYBOX",
                                 "TOOLS/TOOLSTRIGGER", "TOOLS/TOOLSPLAYERCLIP")

def _sub(a, b): return tuple(x - y for x, y in zip(a, b))
def _cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def _dot(a, b): return sum(x*y for x, y in zip(a, b))
def _n(v): return f"{round(v, 4):g}" if abs(v) < 1e5 else str(v)

class Tex(str):
    """Material with settings: Tex(name, scale=, shift=(u,v), rot=degrees, fit=(texture width,height), lightmap=)."""
    def __new__(cls, name, scale=0.25, shift=(0, 0), rot=0, fit=None, lightmap=16, proj=None):
        s = super().__new__(cls, name)
        s.scale, s.shift, s.rot, s.fit, s.lightmap, s.proj = scale, shift, rot, fit, lightmap, proj
        return s

def _uv(m, n, f, scale):
    """Texture axes of a face, like Hammer 'align to face' for straight faces."""
    ax = max(range(3), key=lambda i: abs(n[i]))
    t = m if isinstance(m, Tex) else Tex(m, scale)
    if t.proj is not None: ax = t.proj
    u, v = [((0,1,0),(0,0,-1)), ((1,0,0),(0,0,-1)), ((1,0,0),(0,-1,0))][ax]
    if t.fit:  # text reads from outside: mirror u where the axis points left
        if (ax == 0 and n[0] < 0) or (ax == 1 and n[1] > 0): u = tuple(-c for c in u)
    if t.rot:
        c, s = math.cos(math.radians(t.rot)), math.sin(math.radians(t.rot))
        u, v = tuple(a*c+b*s for a, b in zip(u, v)), tuple(b*c-a*s for a, b in zip(u, v))
    su, sv = t.scale if isinstance(t.scale, tuple) else (t.scale, t.scale); du, dv = t.shift
    if t.fit:
        pu, pv = [_dot(p, u) for p in f], [_dot(p, v) for p in f]
        su, sv = (max(pu)-min(pu))/t.fit[0], (max(pv)-min(pv))/t.fit[1]
        du, dv = -min(pu)/su, -min(pv)/sv
    ax_ = lambda a, d, s: "[" + " ".join(_n(c) for c in a) + f" {_n(d)}] {s:g}"
    return ax_(u, du, su), ax_(v, dv, sv), t.lightmap

class Map:
    def __init__(self, sky="sky_day01_01"):
        self.sky, self.world, self.ents, self._id = sky, [], [], 1
        self.materials, self.models = set(), set()

    def _next(self):
        self._id += 1
        return self._id

    def convex(self, faces, mat, scale=0.25, disp=None):
        """faces: [(name, [points])]. mat: a string or {name: material, '*': the rest}."""
        pts = [p for _, f in faces for p in f]
        if any(abs(c) > 16384 for p in pts for c in p):
            raise ValueError("point outside the map limit +-16384")
        mid = tuple(sum(p[i] for p in pts) / len(pts) for i in range(3))
        self.last = {}  # face name -> id, for overlay and env_cubemap
        out = [f'solid\n{{\n"id" "{self._next()}"']
        for name, f in faces:
            a, b, c = f[:3]
            n = _cross(_sub(a, b), _sub(c, b))
            if _dot(n, n) == 0:
                raise ValueError(f"degenerate face {name}: {f}")
            if _dot(n, _sub(a, mid)) < 0:
                a, c, n = c, a, tuple(-x for x in n)
            m = mat if isinstance(mat, str) else mat.get(name, mat.get("*", NODRAW))
            self.materials.add(m.lower())
            ua, va, lm = _uv(m, n, f, scale)
            self.last[name] = self._next()
            plane = " ".join("(" + " ".join(map(_n, p)) + ")" for p in (a, b, c))
            out.append(f'side\n{{\n"id" "{self.last[name]}"\n"plane" "{plane}"\n"material" "{m.upper()}"\n'
                       f'"uaxis" "{ua}"\n"vaxis" "{va}"\n"rotation" "0"\n'
                       f'"lightmapscale" "{lm}"\n"smoothing_groups" "0"' + (disp or {}).get(name, "") + '\n}')
        return "\n".join(out + ["}"])

    def _box(self, lo, hi, mat, scale=0.25, disp=None):
        (x, y, z), (X, Y, Z) = lo, hi
        if not (x < X and y < Y and z < Z):
            raise ValueError(f"empty box {lo} {hi}")
        return self.convex([
            ("top", [(x,Y,Z),(X,Y,Z),(X,y,Z),(x,y,Z)]), ("bottom", [(x,y,z),(X,y,z),(X,Y,z),(x,Y,z)]),
            ("west", [(x,y,z),(x,Y,z),(x,Y,Z),(x,y,Z)]), ("east", [(X,y,z),(X,Y,z),(X,Y,Z),(X,y,Z)]),
            ("south", [(x,y,z),(X,y,z),(X,y,Z),(x,y,Z)]), ("north", [(x,Y,z),(X,Y,z),(X,Y,Z),(x,Y,Z)])], mat, scale, disp)

    def box(self, lo, hi, mat, scale=0.25):
        self.world.append(self._box(lo, hi, mat, scale))
        return self.last

    @contextmanager
    def detail(self, cls="func_detail", **kw):
        """with m.detail(): brushes inside become func_detail (or another entity cls)."""
        keep, self.world = self.world, []
        try: yield
        finally:
            solids, self.world = self.world, keep
            if solids: self.ent(cls, solids=solids, **kw)

    def column(self, x, y, z0, z1, r, mat, cap, n=12, base=12):
        """Round column: base, shaft, capital."""
        poly = lambda R, k: [(x+R*math.cos(2*math.pi*(i+.5)/k), y+R*math.sin(2*math.pi*(i+.5)/k)) for i in range(k)]
        self.box((x-r*1.4, y-r*1.4, z0), (x+r*1.4, y+r*1.4, z0+base), {"bottom": NODRAW, "*": cap})
        self.prism(poly(r, n), "z", z0+base, z1-2*base, {"lo": NODRAW, "hi": NODRAW, "*": mat})
        self.prism(poly(r*1.25, 8), "z", z1-2*base, z1-base, {"hi": NODRAW, "*": cap})
        self.box((x-r*1.45, y-r*1.45, z1-base), (x+r*1.45, y+r*1.45, z1), {"top": NODRAW, "*": cap})

    def arch(self, axis, a0, a1, p0, p1, spring, top, mat, soffit=None, n=8, rise=None):
        """Fill above a round arch: opening a0..a1 along axis x|y, thickness p0..p1, from spring to top."""
        c, r = (a0+a1)/2, (a1-a0)/2; k = (rise or r)/r
        P = [(c-r*math.cos(math.pi*i/n), spring+k*r*math.sin(math.pi*i/n)) for i in range(n+1)]
        if top <= spring + k*r: raise ValueError("arch top is below the vault")
        for (a, z), (b, w) in zip(P, P[1:]):
            self.prism([(a, z), (b, w), (b, top), (a, top)], "y" if axis == "x" else "x", p0, p1,
                       {"lo": mat, "hi": mat, "s0": soffit or mat, "*": NODRAW})

    def dome(self, x, y, z, r, rise, mat, n=16, rings=4, thick=16, rot=.5):
        """Dome seen from inside: rings of trapezoids. Seal it outside with plain brushes."""
        A = [2*math.pi*(i+rot)/n for i in range(n+1)]
        ring = [(r*math.cos(math.pi/2*k/rings), z+rise*math.sin(math.pi/2*k/rings)) for k in range(rings+1)]
        for k in range(rings):
            (r1, z1), (r2, z2) = ring[k], ring[k+1]
            for a, b in zip(A, A[1:]):
                q = lambda R, t, Z: (round(x+R*math.cos(t), 3), round(y+R*math.sin(t), 3), round(Z, 3))
                if r2 < 1:
                    I, O = [q(r1, a, z1), q(r1, b, z1), (x, y, z2)], [q(r1, a, z2+thick), q(r1, b, z2+thick), (x, y, z2+thick)]
                    s = [[I[0], I[1], O[1], O[0]], [I[1], I[2], O[2], O[1]], [I[2], I[0], O[0], O[2]]]
                else:
                    e = r1 + thick
                    I = [q(r1, a, z1), q(r1, b, z1), q(r2, b, z2), q(r2, a, z2)]; O = [q(e, a, z1), q(e, b, z1), q(e, b, z2), q(e, a, z2)]
                    s = [[I[i], I[(i+1) % 4], O[(i+1) % 4], O[i]] for i in range(4)]
                self.world.append(self.convex([("in", I), ("out", O)] + [(f"s{i}", f) for i, f in enumerate(s)], {"in": mat, "*": NODRAW}))

    def prop(self, model, at, yaw=0, solid=6, fade=0, **kw):
        """Model: prop_static if it can be one, else prop_dynamic. fade = vanish distance."""
        import vpk
        if "z" in kw: at = (at[0], at[1], kw.pop("z") - vpk.hull(model)[2])  # stand it on level z
        if fade: kw.update(fademindist=fade*.8, fademaxdist=fade)
        self.ent("prop_static" if vpk.static(model) else "prop_dynamic", at, model=model, angles=f"0 {yaw} 0", solid=solid, **kw)

    def wall(self, lo, hi, mat, holes=()):
        """Wall with openings. holes: (a0, z0, a1, z1), a = coordinate along the wall."""
        ax = 0 if hi[0]-lo[0] > hi[1]-lo[1] else 1
        cuts = sorted({lo[ax], hi[ax], *(h[0] for h in holes), *(h[2] for h in holes)})
        for a, b in zip(cuts, cuts[1:]):
            z = lo[2]
            for h in sorted((h for h in holes if h[0] <= a and h[2] >= b), key=lambda h: h[1]) + [(0, hi[2], 0, hi[2])]:
                if h[1] > z:
                    l, k = [*lo], [*hi]; l[ax], k[ax], l[2], k[2] = a, b, z, h[1]
                    self.box(tuple(l), tuple(k), mat)
                z = h[3]

    def terrain(self, lo, hi, z, tile, height, mat, alpha=None, power=3):
        """Displacement terrain. height(x,y) = absolute height, alpha(x,y) 0..255 = share of the second texture.
        Does NOT seal the map: put a plain brush below. Neighbour tiles match because height is shared."""
        n = 2**power + 1
        for x in range(lo[0], hi[0], tile):
            for y in range(lo[1], hi[1], tile):
                # rows go +Y, columns +X (vbsp reads from the corner min x, min y)
                P = [[(x + tile*c/(n-1), y + tile*r/(n-1)) for c in range(n)] for r in range(n)]
                rows = lambda k, f: f"{k}\n{{\n" + "\n".join(
                    f'"row{i}" "' + " ".join(f(*q) for q in r) + '"' for i, r in enumerate(P)) + "\n}\n"
                d = (f'\ndispinfo\n{{\n"power" "{power}"\n"startposition" "[{x} {y} {z}]"\n"flags" "0"\n'
                     '"elevation" "0"\n"subdiv" "0"\n' + rows("normals", lambda a, b: "0 0 1")
                     + rows("distances", lambda a, b: _n(height(a, b) - z)) + rows("offsets", lambda a, b: "0 0 0")
                     + rows("offset_normals", lambda a, b: "0 0 1")
                     + rows("alphas", lambda a, b: str(int(max(0, min(255, alpha(a, b) if alpha else 0)))))
                     + "triangle_tags\n{\n" + "\n".join(f'"row{i}" "' + " ".join(["9"]*(2*(n-1))) + '"' for i in range(n-1))
                     + '\n}\nallowed_verts\n{\n"10" "' + " ".join(["-1"]*10) + '"\n}\n}')
                self.world.append(self._box((x, y, z-16), (x+tile, y+tile, z), {"top": mat, "*": NODRAW}, disp={"top": d}))

    def overlay(self, center, normal, size, mat, sides, rot=0, order=0):
        """Decal on faces sides (ids from box()). size=(width, height)."""
        u, v = {2: ((1,0,0),(0,1,0)), 0: ((0,1,0),(0,0,1)), 1: ((1,0,0),(0,0,1))}[max(range(3), key=lambda i: abs(normal[i]))]
        if _dot(_cross(u, v), normal) < 0: u = tuple(-c for c in u)
        c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        u, v = tuple(a*c+b*s for a, b in zip(u, v)), tuple(b*c-a*s for a, b in zip(u, v))
        w, h = size[0]/2, size[1]/2; self.materials.add(mat.lower())
        f = lambda q: " ".join(map(_n, q))
        self.ent("info_overlay", center, material=mat, sides=" ".join(map(str, sides)), StartU=0, EndU=1, StartV=0, EndV=1,
                 BasisOrigin=f(center), BasisU=f(u), BasisV=f(v), BasisNormal=f(normal), RenderOrder=order, angles="0 0 0",
                 uv0=f"{-w} {-h} 0", uv1=f"{-w} {h} 0", uv2=f"{w} {h} 0", uv3=f"{w} {-h} 0")

    def rope(self, a, b, name, slack=60, mat="cable/cable"):
        kw = dict(Slack=slack, Type=0, Subdiv=2, Width=2, TextureScale=1, RopeMaterial=mat, MoveSpeed=64)
        self.ent("move_rope", a, targetname=name+"_a", NextKey=name+"_b", **kw)
        self.ent("keyframe_rope", b, targetname=name+"_b", **kw)

    def prism(self, profile, axis, lo, hi, mat, scale=0.25):
        """Convex profile extruded along axis x|y|z: ramps, roofs, columns."""
        put = {"x": lambda a, b, t: (t, a, b), "y": lambda a, b, t: (a, t, b), "z": lambda a, b, t: (a, b, t)}[axis]
        L, H = [put(a, b, lo) for a, b in profile], [put(a, b, hi) for a, b in profile]
        k = len(profile)
        faces = [("lo", L), ("hi", H)] + [(f"s{i}", [L[i], L[(i+1) % k], H[(i+1) % k], H[i]]) for i in range(k)]
        self.world.append(self.convex(faces, mat, scale))

    def room(self, lo, hi, wall, floor, ceil, t=16, doors=()):
        """Room by INNER size. doors: (side, centre along the wall, width, height)."""
        (x, y, z), (X, Y, Z) = lo, hi
        self.box((x-t, y-t, z-t), (X+t, Y+t, z), {"top": floor, "*": wall if ceil != SKYBOX else NODRAW})
        self.box((x-t, y-t, Z), (X+t, Y+t, Z+t), {"bottom": ceil, "*": ceil if ceil == SKYBOX else wall})
        for side in ("west", "east", "south", "north"):
            ew = side in ("west", "east")
            a, b = (y, Y) if ew else (x-t, X+t)
            p, q = {"west": (x-t, x), "east": (X, X+t), "south": (y-t, y), "north": (Y, Y+t)}[side]
            def seg(u, v, w, h):
                if u < v and w < h:
                    self.box((p, u, w) if ew else (u, p, w), (q, v, h) if ew else (v, q, h), wall)
            cur = a
            for _, c, wd, ht in sorted((d for d in doors if d[0] == side), key=lambda d: d[1]):
                seg(cur, c-wd/2, z, Z); seg(c-wd/2, c+wd/2, z+ht, Z); cur = c+wd/2
            seg(cur, b, z, Z)

    def stairs(self, start, direction, steps, width, mat, rise=8, run=12):
        """Stairs from the low corner start; direction: +x -x +y -y."""
        x, y, z = start
        s = 1 if direction[0] == "+" else -1
        for i in range(steps):
            a, b = sorted((s*i*run, s*(i+1)*run))
            lo, hi = ((x+a, y, z), (x+b, y+width, z+(i+1)*rise)) if direction[1] == "x" else \
                     ((x, y+a, z), (x+width, y+b, z+(i+1)*rise))
            self.box(lo, hi, mat)

    def ent(self, cls, origin=None, solids=(), outputs=(), **kv):
        """solids: [(lo, hi, material)]; outputs: [(event, target, input, parameter, delay)]."""
        if origin is not None: kv["origin"] = " ".join(map(_n, origin))
        if "model" in kv: self.models.add(kv["model"].lower())
        r = [f'entity\n{{\n"id" "{self._next()}"\n"classname" "{cls}"'] + [f'"{k}" "{v}"' for k, v in kv.items()]
        if outputs:
            r.append("connections\n{\n" + "\n".join(f'"{e}" "{t},{i},{p},{d},-1"' for e, t, i, p, d in outputs) + "\n}")
        r += [s if isinstance(s, str) else self._box(*s) for s in solids]
        self.ents.append("\n".join(r + ["}"]))

    def light(self, origin, rgb=(255, 240, 215), power=250):
        self.ent("light", origin, _light=f"{rgb[0]} {rgb[1]} {rgb[2]} {power}", _quadratic_attn=1)

    def sun(self, pitch=-50, yaw=45, sun="255 240 210 180", ambient="150 180 215 60"):
        self.ent("light_environment", (0, 0, 64), angles=f"0 {yaw} 0", pitch=pitch, _light=sun, _ambient=ambient,
                 _lightHDR="-1 -1 -1 1", _ambientHDR="-1 -1 -1 1", SunSpreadAngle=5)

    def save(self, name):
        p = ROOT / "maps" / f"{name}.vmf"; p.parent.mkdir(exist_ok=True)
        p.write_text('versioninfo\n{\n"editorversion" "400"\n"mapversion" "1"\n"formatversion" "100"\n}\n'
                     f'world\n{{\n"id" "1"\n"mapversion" "1"\n"classname" "worldspawn"\n"skyname" "{self.sky}"\n'
                     + "\n".join(self.world) + "\n}\n" + "\n".join(self.ents) + "\n", encoding="utf-8")
        return p
