"""Independent answers for the level bench (host Python: numpy + scipy + PIL). Shares no code with the tools under test and works differently:
it rasters the level at 5-10 cm, takes scipy distance transforms, scipy Dijkstra with a pulled string, and samples sight lines every 2 cm.

  T = Truth(level)            T.route(ids) -> (metres 3D, points) or (None, blocked leg)      T.sees(p3, q3) -> bool
  T.longest_sight() -> (m, a, b)     T.reach(from_id) -> {room: share of free floor reached}     T.picture(path)
"""
import math
import platform

import numpy as np


def _no_wmi(*_):
    raise OSError("skipped")


platform._wmi_query = _no_wmi        # scipy's import asks Windows for its version through WMI, which can hang for minutes; the fallback is instant
from scipy import ndimage, sparse  # noqa: E402
from scipy.sparse.csgraph import dijkstra  # noqa: E402

UNIT = {"m": 1.0, "cm": 0.01, "mm": 0.001, "ft": 0.3048}


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def quad(o):
    """Footprint of an item as a list of points."""
    if "rect" in o:
        x0, y0, x1, y1 = o["rect"]
        return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float)
    if "poly" in o:
        return np.array(o["poly"], float)
    if "r" in o:
        t = np.linspace(0, 2 * np.pi, 25)[:-1]
        return np.array(o["at"], float) + o["r"] * np.stack([np.cos(t), np.sin(t)], -1)
    a = math.radians(o.get("yaw") or 0)
    u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    c, (sx, sy) = np.array(o["at"], float), np.array(o["size"][:2], float) / 2
    return np.array([c - u * sx - v * sy, c + u * sx - v * sy, c + u * sx + v * sy, c - u * sx + v * sy])


def inside(P, poly):
    """Even-odd test, P = (..., 2)."""
    x, y = P[..., 0], P[..., 1]
    r = np.zeros(x.shape, bool)
    for (ax, ay), (bx, by) in zip(poly, np.roll(poly, -1, 0)):
        if ay != by:
            r ^= ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / (by - ay) + ax)
    return r


class Truth:
    def __init__(self, d, res=None):
        k = UNIT[d.get("units", "m")]
        self.d, self.k = d, k
        p = {a: (b * k if a not in ("slope", "fov") else b) for a, b in d["player"].items()}
        self.p = p
        self.F = {f["id"]: (f["z"] * k, f["height"] * k) for f in d["floors"]}
        self.rooms = [dict(o, P=quad(o) * k) for o in d["rooms"]]
        self.pos = {}
        for lst in ("spawns", "goals", "landmarks", "nodes", "doors", "cover", "props", "blocks"):
            for o in d[lst]:
                if "at" in o:
                    self.pos[o["id"]] = (o["floor"], *(np.array(o["at"], float) * k))
        self.links = []
        for o in d["links"]:
            a, b = o["from"], o["to"]
            self.links.append(dict(o, a=(a[0], a[1] * k, a[2] * k), b=(b[0], b[1] * k, b[2] * k), w=o["width"] * k))
        self.solids = []      # (id, tag, floor, polygon, z0, z1)
        self._walls()
        for lst in ("blocks", "cover", "props", "landmarks"):
            for o in d[lst]:
                if o.get("solid", True) is False:
                    continue
                z = self.F[o["floor"]][0] + (o.get("z") or 0) * k
                h = (o["height"] if "height" in o else o["size"][2]) * k
                self.solids.append((o["id"], lst, o["floor"], quad(o) * k, z, z + h))
        for o in self.links:
            if o["kind"] in ("stairs", "ramp"):
                a, b = np.array(o["a"][1:]), np.array(o["b"][1:])
                za, zb = self.F[o["a"][0]][0], self.F[o["b"][0]][0]
                u = (b - a) / np.linalg.norm(b - a)
                n = np.array([-u[1], u[0]]) * o["w"] / 2
                m = 12
                for i in range(m):
                    q0, q1 = a + (b - a) * i / m, a + (b - a) * (i + 1) / m
                    self.solids.append((o["id"], "links", o["a"][0], np.array([q0 - n, q1 - n, q1 + n, q0 + n]), za, za + (zb - za) * (i + 1) / m))
        ext = np.concatenate([r["P"] for r in self.rooms])
        self.lo, self.hi = ext.min(0) - 0.6, ext.max(0) + 0.6
        self.res = res or (0.05 if (self.hi - self.lo).prod() < 700 else 0.1)
        self._raster()

    # ---- walls: every room edge on its own (shared edges twice, harmless), cut by the openings that lie on it
    def _walls(self):
        d, k = self.d, self.k
        t0 = d["wall"]["thickness"] * k
        segs = []
        for r in self.rooms:
            if r.get("walls", True) is False:
                continue
            P = r["P"]
            z, h = self.F[r["floor"]]
            for a, b in zip(P, np.roll(P, -1, 0)):
                cut = []
                for q in self.rooms:        # shared stretch with an `open_to` neighbour carries no wall
                    if q is r or q["floor"] != r["floor"] or not (q["id"] in r.get("open_to", []) or r["id"] in q.get("open_to", [])):
                        continue
                    L = np.linalg.norm(b - a)
                    u = (b - a) / L
                    for c, e in zip(q["P"], np.roll(q["P"], -1, 0)):
                        if max(abs(cross(u, c - a)), abs(cross(u, e - a))) < 1e-3:
                            s = sorted((float((c - a) @ u), float((e - a) @ u)))
                            if min(s[1], L) - max(s[0], 0) > 1e-3:
                                cut.append((max(s[0], 0) + t0 / 2, min(s[1], L) - t0 / 2))
                segs.append((r["floor"], a, b, (r.get("thickness") or 0) * k or t0, (r.get("height") or 0) * k or h, "W_" + r["id"], cut))
        for w in d["walls"]:
            segs.append((w["floor"], np.array(w["a"], float) * k, np.array(w["b"], float) * k, (w.get("thickness") or 0) * k or t0,
                         (w.get("height") or 0) * k or self.F[w["floor"]][1], w["id"], []))
        for fl, a, b, t, h, wid, cut in segs:
            z = self.F[fl][0]
            L = float(np.linalg.norm(b - a))
            u = (b - a) / L
            n = np.array([-u[1], u[0]])
            hole = [(s0, s1, 0.0, h) for s0, s1 in cut]
            for lst in ("doors", "windows"):
                for o in d[lst]:
                    q = np.array(o["at"], float) * k - a
                    if o["floor"] == fl and abs(q @ n) <= t / 2 + 0.01 and -0.01 <= q @ u <= L + 0.01:
                        w2, s0 = o["width"] * k / 2, (o.get("sill") or 0) * k
                        top = h if o.get("gap") else s0 + o["height"] * k
                        hole.append((q @ u - w2, q @ u + w2, s0, top))
                        if o.get("state") in ("closed", "locked"):
                            self._bar(o["id"], "leaf", fl, a, u, n, 0.16, q @ u - w2, q @ u + w2, z + s0, z + top)
            s = -t / 2 if wid.startswith("W_") else 0.0
            end = L + t / 2 if wid.startswith("W_") else L
            for s0, s1, z0, z1 in sorted(hole):
                if s0 > s:
                    self._bar(wid, "wall", fl, a, u, n, t, s, s0, z, z + h)
                if z0 > 0:
                    self._bar(wid, "wall", fl, a, u, n, t, s0, s1, z, z + z0)
                if z1 < h:
                    self._bar(wid, "wall", fl, a, u, n, t, s0, s1, z + z1, z + h)
                s = max(s, s1)
            if end > s:
                self._bar(wid, "wall", fl, a, u, n, t, s, end, z, z + h)

    def _bar(self, wid, tag, fl, a, u, n, t, s0, s1, z0, z1):
        self.solids.append((wid, tag, fl, np.array([a + u * s0 - n * t / 2, a + u * s1 - n * t / 2, a + u * s1 + n * t / 2, a + u * s0 + n * t / 2]), z0, z1))

    # ---- raster
    def _grid(self):
        x = np.arange(self.lo[0] + self.res / 2, self.hi[0], self.res)
        y = np.arange(self.lo[1] + self.res / 2, self.hi[1], self.res)
        return np.stack(np.meshgrid(x, y), -1)

    def _paint(self, m, poly, val):
        i0 = np.maximum(((poly.min(0) - self.lo) / self.res).astype(int) - 1, 0)
        i1 = ((poly.max(0) - self.lo) / self.res).astype(int) + 2
        s = (slice(i0[1], i1[1]), slice(i0[0], i1[0]))
        G = self.G[s]
        if G.size:
            m[s][inside(G, poly)] = val

    def _raster(self):
        self.G = self._grid()
        self.free, self.wide, self.eye, self.room = {}, {}, {}, {}
        p = self.p
        for f, (z, h) in self.F.items():
            ground = np.zeros(self.G.shape[:2], bool)
            rm = np.full(self.G.shape[:2], -1)
            order = sorted(range(len(self.rooms)), key=lambda i: -abs(np.sum(self.rooms[i]["P"][:, 0] * np.roll(self.rooms[i]["P"][:, 1], -1)
                                                                          - self.rooms[i]["P"][:, 1] * np.roll(self.rooms[i]["P"][:, 0], -1))))
            for i in order:
                if self.rooms[i]["floor"] == f:
                    self._paint(ground, self.rooms[i]["P"], True)
                    self._paint(rm, self.rooms[i]["P"], i)
            walk, eye = ground.copy(), ground.copy()
            for wid, tag, fl, poly, z0, z1 in self.solids:
                if tag != "leaf" and z1 > z + p["step"] + 1e-6 and z0 < z + p["height"] - 1e-6:
                    self._paint(walk, poly, False)
                if z0 < z + p["eye"] < z1:
                    self._paint(eye, poly, False)
            for o in self.links:           # the stairwell is a hole in the upper floor
                if o["kind"] in ("stairs", "ramp") and o["b"][0] == f:
                    a, b = np.array(o["a"][1:]), np.array(o["b"][1:])
                    u = (b - a) / np.linalg.norm(b - a)
                    n = np.array([-u[1], u[0]]) * o["w"] / 2
                    self._paint(walk, np.array([a - n, b - n, b + n, a + n]), False)
            self.room[f] = rm
            self.wide[f] = ndimage.distance_transform_edt(np.pad(walk, 1))[1:-1, 1:-1] * self.res - self.res / 2
            self.free[f] = self.wide[f] >= p["width"] / 2 - self.res * 0.5
            self.eye[f] = eye

    def cell(self, fl, x, y, tol=1.5):
        """Nearest standable cell; a point on top of furniture snaps up to tol x player width away, link ends hardly at all."""
        i = int((x - self.lo[0]) / self.res), int((y - self.lo[1]) / self.res)
        f = self.free[fl]
        if f[i[1], i[0]]:
            return i[1], i[0]
        yy, xx = np.nonzero(f)
        k = np.argmin((yy - i[1]) ** 2 + (xx - i[0]) ** 2)
        return (yy[k], xx[k]) if math.hypot(yy[k] - i[1], xx[k] - i[0]) * self.res < tol * self.p["width"] else (i[1], i[0])

    def _graph(self, locked=()):
        if getattr(self, "_g", None) and self._g[0] == tuple(locked):
            return self._g[1]
        names = list(self.F)
        n = self.G.shape[0] * self.G.shape[1]
        I, J, W = [], [], []
        for fi, f in enumerate(names):
            m = self.free[f].copy()
            for o in self.d["doors"]:
                if o["id"] in locked and o["floor"] == f:
                    m &= np.hypot(self.G[..., 0] - o["at"][0] * self.k, self.G[..., 1] - o["at"][1] * self.k) > o["width"] * self.k / 2
            idx = np.arange(n).reshape(m.shape)
            for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1), (1, 2), (2, 1), (2, -1), (1, -2)):
                a = (slice(0, m.shape[0] - dy), slice(max(-dx, 0), m.shape[1] - max(dx, 0)))
                b = (slice(dy, None), slice(max(dx, 0), m.shape[1] - max(-dx, 0)))
                ok = m[a] & m[b]
                if abs(dx) + dy == 3:
                    sx = int(math.copysign(1, dx))
                    c = (slice(dy // 2, m.shape[0] - (dy - dy // 2)), slice(max(-dx, 0) + (sx * (abs(dx) // 2)), None))
                    c = (c[0], slice(c[1].start, c[1].start + ok.shape[1]))
                    e = (slice(dy - dy // 2, None), slice(max(-dx, 0) + sx * (abs(dx) - abs(dx) // 2), None))
                    e = (slice(e[0].start, e[0].start + ok.shape[0]), slice(e[1].start, e[1].start + ok.shape[1]))
                    ok = ok & m[c] & m[e]
                I.append(idx[a][ok] + fi * n)
                J.append(idx[b][ok] + fi * n)
                W.append(np.full(ok.sum(), math.hypot(dx, dy) * self.res))
        I2, J2, W2 = [np.concatenate(I + J)], [np.concatenate(J + I)], [np.concatenate(W + W)]
        r = self.p["width"] / 2
        self.jump = {}
        for o in self.links:
            a, b = np.array(o["a"][1:]), np.array(o["b"][1:])
            za, zb = self.F[o["a"][0]][0], self.F[o["b"][0]][0]
            u = (b - a) / max(np.linalg.norm(b - a), 1e-9)
            off = r + self.res if o["kind"] in ("stairs", "ramp") else 0
            ca, cb = self.cell(o["a"][0], *(a - u * off), 0.3), self.cell(o["b"][0], *(b + u * off), 0.3)
            ia = ca[0] * self.G.shape[1] + ca[1] + names.index(o["a"][0]) * n
            ib = cb[0] * self.G.shape[1] + cb[1] + names.index(o["b"][0]) * n
            w = math.sqrt(((b - a) ** 2).sum() + (zb - za) ** 2) + 2 * off
            I2.append([ia]), J2.append([ib]), W2.append([w])
            self.jump[(ia, ib)] = (o["id"], w)
            if not (o.get("one_way") or o["kind"] == "drop"):
                I2.append([ib]), J2.append([ia]), W2.append([w])
                self.jump[(ib, ia)] = (o["id"], w)
        g = sparse.coo_matrix((np.concatenate(W2), (np.concatenate(I2), np.concatenate(J2))), shape=(n * len(names),) * 2).tocsr()
        self._g = (tuple(locked), g)
        return g

    def index(self, who):
        fl, x, y = self.pos[who] if isinstance(who, str) else who
        c = self.cell(fl, x, y)
        return c[0] * self.G.shape[1] + c[1] + list(self.F).index(fl) * self.G.shape[0] * self.G.shape[1]

    def reach(self, start):
        g = self._graph()
        r = dijkstra(g, indices=self.index(start))
        n = self.G.shape[0] * self.G.shape[1]
        out = {}
        for fi, f in enumerate(self.F):
            ok = np.isfinite(r[fi * n:(fi + 1) * n]).reshape(self.G.shape[:2])
            for i, q in enumerate(self.rooms):
                if q["floor"] == f:
                    m = (self.room[f] == i) & self.free[f]
                    out[q["id"]] = float((ok & m).sum() / m.sum()) if m.any() else 0.0
        return out

    def graph(self):
        """Room graph with networkx: (loops, rooms with one way in, connections whose loss splits the level)."""
        import networkx as nx
        g = nx.MultiGraph()
        g.add_nodes_from(r["id"] for r in self.rooms)

        def rim(p, P):
            return min(float(np.linalg.norm(p - a - np.clip((p - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1) * (b - a))) for a, b in zip(P, np.roll(P, -1, 0)))

        def holder(fl, p, skip=()):
            q = [r for r in self.rooms if r["floor"] == fl and r["id"] not in skip and inside(np.asarray(p, float)[None], r["P"])[0]]
            return min(q, key=lambda r: abs(sum(cross(a, b) for a, b in zip(r["P"], np.roll(r["P"], -1, 0)))))["id"] if q else None
        for o in self.d["doors"]:
            p = np.array(o["at"], float) * self.k
            on = [r["id"] for r in self.rooms if r["floor"] == o["floor"] and rim(p, r["P"]) < 0.05]
            on += [holder(o["floor"], p, on)] if len(on) == 1 else []
            if len(on) == 2 and on[1]:
                g.add_edge(*on, key=o["id"])
        for o in self.links:
            a, b = holder(o["a"][0], o["a"][1:]), holder(o["b"][0], o["b"][1:])
            if a and b:
                g.add_edge(a, b, key=o["id"])
        for r in self.rooms:
            for q in r.get("open_to", []):
                if not g.has_edge(r["id"], q, key="open"):
                    g.add_edge(r["id"], q, key="open")
        loops = g.number_of_edges() - g.number_of_nodes() + nx.number_connected_components(g)
        cut = []
        for a, b, k in list(g.edges(keys=True)):
            g.remove_edge(a, b, key=k)
            if not nx.has_path(g, a, b):
                cut.append(k)
            g.add_edge(a, b, key=k)
        return loops, sorted(n for n in g if g.degree(n) == 1), sorted(cut)

    def sealed(self, floor, a, b, p, start):
        """True when a 0.4 m barrier along a-b cuts point p off from `start`: p lies in a pocket with this single mouth."""
        a, b = np.array(a, float), np.array(b, float)
        n = np.array([-(b - a)[1], (b - a)[0]]) / np.linalg.norm(b - a) * 0.2
        keep = self.free[floor].copy()
        before = np.isfinite(dijkstra(self._graph(), indices=self.index(start))[self.index((floor, *p))])
        self._paint(self.free[floor], np.array([a - n, b - n, b + n, a + n]), False)
        self._g = None
        after = np.isfinite(dijkstra(self._graph(), indices=self.index(start))[self.index((floor, *p))])
        self.free[floor], self._g = keep, None
        return bool(before and not after)

    def leg(self, a, b):
        """Shortest walk a -> b: (length, points) with a string pulled over the raster; None when there is no way."""
        g = self._graph()
        ia, ib = self.index(a), self.index(b)
        dist, prev = dijkstra(g, indices=ia, return_predecessors=True)
        if not np.isfinite(dist[ib]):
            return None
        chain = [ib]
        while chain[-1] != ia:
            chain.append(prev[chain[-1]])
        chain = chain[::-1]
        n, W = self.G.shape[0] * self.G.shape[1], self.G.shape[1]
        names = list(self.F)
        total, pts, run = 0.0, [], [chain[0]]
        for u, v in list(zip(chain, chain[1:])) + [(chain[-1], None)]:
            if v is None or (u, v) in self.jump:
                f = names[run[0] // n]
                q = self._pull(f, np.array([[(c % n) // W, (c % n) % W] for c in run]))
                total += float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum()) * self.res if len(q) > 1 else 0.0
                pts += [(f, *(self.lo + (r[::-1] + 0.5) * self.res)) for r in q]
                if v is not None:
                    total += self.jump[(u, v)][1]
                run = [v]
            else:
                run.append(v)
        return total, pts

    def _pull(self, f, q):
        m, out, i = self.free[f], [q[0]], 0

        def clear(a, b):
            k = int(np.abs(b - a).max() * 3) + 1
            s = np.rint(a + (b - a) * np.linspace(0, 1, k + 1)[:, None]).astype(int)
            return m[s[:, 0], s[:, 1]].all()
        while i < len(q) - 1:
            lo, step = i + 1, 1            # gallop, then bisect: the farthest straight step (monotone enough on a shortest path)
            while lo + step < len(q) and clear(q[i].astype(float), q[lo + step].astype(float)):
                lo, step = lo + step, step * 2
            while step:
                if lo + step < len(q) and clear(q[i].astype(float), q[lo + step].astype(float)):
                    lo += step
                else:
                    step //= 2
            j = lo
            out.append(q[j])
            i = j
        return np.array(out, float)

    def stops(self, ids):
        """Expand links in a list of stops into their two ends, in walking order."""
        out = []
        for i in ids:
            o = next((q for q in self.links if q["id"] == i), None) if isinstance(i, str) else None
            if o is None:
                out.append(self.pos[i] if isinstance(i, str) else (i[0], i[1] * self.k, i[2] * self.k))
                continue
            a, b = np.array(o["a"][1:]), np.array(o["b"][1:])
            u = (b - a) / max(np.linalg.norm(b - a), 1e-9) * ((self.p["width"] / 2 + self.res) if o["kind"] in ("stairs", "ramp") else 0)
            e = [(o["a"][0], *(a - u)), (o["b"][0], *(b + u))]
            out += e if not out or out[-1][0] == e[0][0] else e[::-1]
        return out

    def route(self, ids):
        L, P = 0.0, []
        ids = self.stops(ids)
        for a, b in zip(ids, ids[1:]):
            r = self.leg(a, b)
            if r is None:
                return None, (a, b)
            L += r[0]
            P += r[1]
        return L, P

    # ---- sight
    def eye_of(self, who, h=None):
        fl, x, y = self.pos[who] if isinstance(who, str) else who
        return np.array([x, y, self.F[fl][0] + (self.p["eye"] if h is None else h)])

    def sees(self, a, b):
        """No solid, floor or ceiling between two 3D points (sampled every 2 cm)."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        n = int(np.linalg.norm(b - a) / 0.02) + 2
        S = a + (b - a) * np.linspace(0, 1, n)[1:-1, None]
        for wid, tag, fl, poly, z0, z1 in self.solids:
            m = (S[:, 2] > z0) & (S[:, 2] < z1)
            if m.any() and inside(S[m, :2], poly).any():
                return False
        for r in self.rooms:
            z, h = self.F[r["floor"]]
            h = (r.get("height") or 0) * self.k or h
            for lvl, is_floor in ((z, True), (z + h, False)):
                if not is_floor and r.get("ceiling", True) is False:
                    continue
                x = np.nonzero((S[:-1, 2] > lvl) != (S[1:, 2] > lvl))[0]
                for i in x:
                    if inside(S[i:i + 1, :2], r["P"])[0] and not self._well(S[i, :2], lvl):
                        return False
        return True

    def _well(self, p, lvl):
        for o in self.links:
            if o["kind"] in ("stairs", "ramp") and abs(self.F[o["b"][0]][0] - lvl) < 0.6:
                a, b = np.array(o["a"][1:]), np.array(o["b"][1:])
                u = (b - a) / np.linalg.norm(b - a)
                n = np.array([-u[1], u[0]]) * o["w"] / 2
                if inside(p[None], np.array([a - n, b - n, b + n, a + n]))[0]:
                    return True
        return False

    def sees_body(self, enemy, who):
        e = self.eye_of(enemy)
        return any(self.sees(e, self.eye_of(who, h)) for h in (self.p["eye"], 0.6 * self.p["height"], 0.25 * self.p["height"]))

    def landmark_share(self, who, mark):
        """Share of 5 x 3 points on the landmark (heights 10..98 %, width -40..40 %) seen from the eye at `who`."""
        o = next(q for q in self.d["landmarks"] if q["id"] == mark)
        e = self.eye_of(who)
        c = np.array(o["at"], float) * self.k
        z = self.F[o["floor"]][0] + (o.get("z") or 0) * self.k
        w = min(o["size"][:2]) * self.k
        u = c - e[:2]
        u /= max(np.linalg.norm(u), 1e-9)
        n = np.array([-u[1], u[0]])
        keep, self.solids = self.solids, [s for s in self.solids if s[0] != mark]
        k = [self.sees(e, np.array([*(c + n * s * w), z + o["size"][2] * self.k * t])) for t in (0.1, 0.3, 0.5, 0.75, 0.98) for s in (-0.4, 0, 0.4)]
        self.solids = keep
        return sum(k) / len(k)

    def longest_sight(self, n=700, dirs=720, seed=0):
        """Longest free line at eye height between two points of one floor."""
        best = (0.0, None, None)
        g = np.random.default_rng(seed)
        for f in self.F:
            yy, xx = np.nonzero(self.eye[f] & (self.wide[f] > 0.15))
            if not len(yy):
                continue
            s = g.choice(len(yy), min(n, len(yy)), replace=False)
            P = np.stack([xx[s], yy[s]], -1) + 0.5
            t = np.arange(dirs) * 2 * np.pi / dirs
            D = np.stack([np.cos(t), np.sin(t)], -1)
            h, w = self.eye[f].shape
            skip = ndimage.distance_transform_edt(np.pad(self.eye[f], 1))[1:-1, 1:-1]      # free radius in cells
            alive = np.ones((len(P), dirs), bool)
            R = np.zeros((len(P), dirs))
            a, b = np.nonzero(alive)
            pos = np.zeros(len(a))
            while len(a):
                q = (P[a] + D[b] * pos[:, None]).astype(int)
                ok = (q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] < w) & (q[:, 1] < h)
                e = np.zeros(len(a))
                e[ok] = skip[q[ok, 1], q[ok, 0]]
                ok = e > 0
                a, b, pos, e = a[ok], b[ok], pos[ok], e[ok]
                R[a, b] = pos
                pos = pos + np.maximum(e - 1.5, 0.5)
            both = R + np.roll(R, dirs // 2, 1)     # both ways through the sample point
            i, j = np.unravel_index(both.argmax(), both.shape)
            L = both[i, j] * self.res
            if L > best[0]:
                A = self.lo + (P[i] + D[j] * R[i, j]) * self.res
                B = self.lo + (P[i] - D[j] * R[i, (j + dirs // 2) % dirs]) * self.res
                best = (float(L), (f, *map(float, A)), (f, *map(float, B)))
        return best

    # ---- a plain picture to check the authoring by eye
    def picture(self, path, extra=()):
        from PIL import Image, ImageDraw
        tiles = []
        for f in self.F:
            im = np.full((*self.G.shape[:2], 3), 40, np.uint8)
            im[self.room[f] >= 0] = (225, 225, 220)
            for i in range(len(self.rooms)):
                im[self.room[f] == i] = np.array([205 + 11 * (i * 7 % 5), 205 + 11 * (i * 3 % 5), 205 + 11 * (i * 5 % 5)])
            for wid, tag, fl, poly, z0, z1 in self.solids:
                if fl == f and z0 < self.F[f][0] + 1.0:
                    m = np.zeros(im.shape[:2], bool)
                    self._paint(m, poly, True)
                    im[m] = {"wall": (30, 30, 30), "blocks": (90, 90, 100), "cover": (220, 130, 40), "props": (150, 140, 110), "landmarks": (150, 40, 160),
                             "links": (230, 210, 60), "leaf": (60, 90, 220)}[tag]
            img = Image.fromarray(im[::-1])
            s = max(1, int(1100 / max(img.size)))
            img = img.resize((img.size[0] * s, img.size[1] * s), 0)
            dr = ImageDraw.Draw(img)

            def at(x, y):
                return ((x - self.lo[0]) / self.res * s, img.size[1] - (y - self.lo[1]) / self.res * s)
            for q in extra:
                pts = [at(*c[1:3]) for c in q if c[0] == f]
                if len(pts) > 1:
                    dr.line(pts, fill=(20, 120, 230), width=3)
            for lst, col in (("props", (120, 100, 60)), ("doors", (0, 60, 200)), ("spawns", (200, 0, 0)), ("goals", (0, 140, 0)), ("nodes", (0, 0, 0)), ("landmarks", (120, 0, 130)), ("cover", (120, 60, 0)), ("blocks", (255, 255, 255))):
                for o in self.d[lst]:
                    if o["floor"] == f and "at" in o:
                        x, y = at(o["at"][0] * self.k, o["at"][1] * self.k)
                        dr.ellipse((x - 3, y - 3, x + 3, y + 3), fill=col)
                        if o.get("role") != "dressing":
                            dr.text((x + 4, y - 5), o["id"], fill=col)
            for i, r in enumerate(self.rooms):
                if r["floor"] == f:
                    x, y = at(*r["P"].mean(0))
                    dr.text((x, y + 8), r["id"], fill=(120, 120, 120))
            tiles.append(img)
        W, H = max(t.size[0] for t in tiles), sum(t.size[1] + 8 for t in tiles)
        out = Image.new("RGB", (W, H), (255, 255, 255))
        y = 0
        for t in tiles:
            out.paste(t, (0, y))
            y += t.size[1] + 8
        out.save(path)
