"""Floor plan: rooms as rectangles -> sealed walls, floors and ceilings with few brushes.
Cell 16 units. Everything inside the outline that is not a room or an opening is solid wall. Hidden faces are nodraw."""
from vmf import NODRAW, SKYBOX, Tex
G = 16

class Room:
    def __init__(self, name, rects, wall, floor, ceil, h, void=False, top=False):
        self.name, self.rects, self.wall, self.floor, self.ceil, self.h, self.void, self.top = name, rects, wall, floor, ceil, h, void, top

class Level:
    """z0..z1: the whole storey with its slab; floor: floor level. outside(side, x, y) -> material of an outer face.
    roof: material of the tops of solid parts and ceilings (seen from above). jamb: door reveals."""
    def __init__(self, m, x0, y0, x1, y1, z0, floor, z1, outside, jamb, roof=NODRAW):
        self.roof = roof
        self.m, self.o, self.n = m, (x0, y0), ((x1-x0)//G, (y1-y0)//G)
        self.z0, self.zf, self.z1, self.outside, self.jamb = z0, floor, z1, outside, jamb
        self.g = [[None]*self.n[1] for _ in range(self.n[0])]; self.rooms, self.doors = {}, []
    def _paint(self, r, v):
        x0, y0, x1, y1 = r
        if any(c % G for c in r) or x0 >= x1 or y0 >= y1: raise ValueError(f"{v}: {r} is off the grid {G}")
        for i in range((x0-self.o[0])//G, (x1-self.o[0])//G):
            for j in range((y0-self.o[1])//G, (y1-self.o[1])//G):
                if not (0 <= i < self.n[0] and 0 <= j < self.n[1]): raise ValueError(f"{v} {r}: is outside the storey")
                if self.g[i][j] is not None: raise ValueError(f"{v} {r}: overlaps {self.g[i][j]}")
                self.g[i][j] = v
    def cut(self, x0, y0, x1, y1): self._paint((x0, y0, x1, y1), "OUT")
    def room(self, name, rects, wall, floor, ceil, h, void=False, top=False):
        """void: no floor (open to the storey below); top: no ceiling (open to the storey above)."""
        rects = [rects] if isinstance(rects[0], int) else rects
        for r in rects: self._paint(r, name)
        self.rooms[name] = Room(name, rects, wall, floor, ceil, h, void, top)
    def door(self, x0, y0, x1, y1, h, sill=0):
        self._paint((x0, y0, x1, y1), f"#{len(self.doors)}"); self.doors.append(((x0, y0, x1, y1), h, sill))
    def at(self, i, j):
        return self.g[i][j] if 0 <= i < self.n[0] and 0 <= j < self.n[1] else "OUT"
    def _mat(self, v, side, i, j):
        if v is None: return None
        if v == "OUT": return self.outside(side, self.o[0]+(i+.5)*G, self.o[1]+(j+.5)*G)
        return self.jamb if v[0] == "#" else self.rooms[v].wall
    def build(self):
        m, (ox, oy), (nx, ny) = self.m, self.o, self.n
        D = {"west": (-1, 0), "east": (1, 0), "south": (0, -1), "north": (0, 1)}
        lab = {}
        for i in range(nx):
            for j in range(ny):
                if self.g[i][j] is None: lab[i, j] = {s: self._mat(self.at(i+a, j+b), s, i, j) for s, (a, b) in D.items()}
        def ok(cells, faces, side):
            s = {lab[c][side] for c in cells} - {None}
            if faces[side]: s.add(faces[side])
            if len(s) > 1: return False
            faces[side] = next(iter(s), None); return True
        def grow(i, j, first):
            a, b = i, j; F = {s: lab[i, j][s] for s in D}
            def ex():
                nonlocal a, F
                c = [(a+1, k) for k in range(j, b+1)]
                if not all(q in free for q in c): return False
                f = dict(F); f["east"] = None
                if ok(c, f, "east") and ok([c[0]], f, "south") and ok([c[-1]], f, "north"): a += 1; F = f; return True
            def ey():
                nonlocal b, F
                c = [(k, b+1) for k in range(i, a+1)]
                if not all(q in free for q in c): return False
                f = dict(F); f["north"] = None
                if ok(c, f, "north") and ok([c[0]], f, "west") and ok([c[-1]], f, "east"): b += 1; F = f; return True
            for e in ((ex, ey) if first else (ey, ex)):
                while e(): pass
            return (a-i+1)*(b-j+1), a, b, F
        free, n = set(lab), 0
        for i in range(nx):
            for j in range(ny):
                if (i, j) not in free: continue
                _, a, b, F = max((grow(i, j, 1), grow(i, j, 0)), key=lambda t: t[0])
                for p in range(i, a+1):
                    for q in range(j, b+1): free.discard((p, q))
                m.box((ox+i*G, oy+j*G, self.z0), (ox+(a+1)*G, oy+(b+1)*G, self.z1), {**{s: F[s] or NODRAW for s in F}, "top": self.roof, "*": NODRAW}); n += 1
        for r in self.rooms.values():
            for x0, y0, x1, y1 in r.rects:
                if not r.void: m.box((x0, y0, self.z0), (x1, y1, self.zf), {"top": r.floor, "*": NODRAW})
                if not r.top and self.zf+r.h < self.z1: m.box((x0, y0, self.zf+r.h), (x1, y1, self.z1), {"bottom": r.ceil, "top": self.roof, "*": r.wall})
        for (x0, y0, x1, y1), h, sill in self.doors:
            i, j = (x0-ox)//G, (y0-oy)//G; I, J = (x1-ox)//G-1, (y1-oy)//G-1
            f = {"west": self._mat(self.at(i-1, j), "west", i, j), "east": self._mat(self.at(I+1, j), "east", I, j),
                 "south": self._mat(self.at(i, j-1), "south", i, j), "north": self._mat(self.at(i, J+1), "north", i, J)}
            f = {k: v or NODRAW for k, v in f.items()}
            m.box((x0, y0, self.z0), (x1, y1, self.zf+sill), {**f, "top": self.jamb, "*": NODRAW})
            m.box((x0, y0, self.zf+h), (x1, y1, self.z1), {**f, "bottom": self.jamb, "top": self.roof, "*": NODRAW})
        return n

    def reach(self, start):
        """Rooms that cannot be reached from start on this storey (doors count as open)."""
        r = self.rooms[start].rects[0]; q = [((r[0]-self.o[0])//G, (r[1]-self.o[1])//G)]; seen = set(q); names = set()
        while q:
            i, j = q.pop(); names.add(self.at(i, j))
            for c in ((i+1, j), (i-1, j), (i, j+1), (i, j-1)):
                if c not in seen and self.at(*c) not in (None, "OUT"): seen.add(c); q.append(c)
        return sorted(set(self.rooms) - names)
