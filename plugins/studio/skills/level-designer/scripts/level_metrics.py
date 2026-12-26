"""LEVEL METRICS: walks, looks at and measures a level file of layout.py: routes, widths, times, sight lines, landmarks, cover, spawns, pacing, clutter.

  python level_metrics.py level.json [--out DIR] [--only routes,clutter] [--no-pictures]        host Python or Blender's, numpy only, 2-8 s per level
  -> text, worst finding first (the checks of layout.py included), exit 1 on a FAIL; DIR/metrics.json, DIR/plan.png (to approve), DIR/analysis.png (what each spot sees)
  python: import level_metrics; r = level_metrics.run(level="level.json")  -> {"ok","verdict","findings":[..],"paths":[..],"sight":{..},"cover":{..},"pacing":[..],..}
How it measures (all lengths scaled to a 1.8 m player first):
  walking   exact distance from every 0.1 m cell to the nearest obstacle; 16-way shortest path, then the string is pulled tight against the real outlines (+-1 %)
  width     largest free disc that holds the point; the narrow spot is then measured between the two outlines that make it
  seeing    3D line against every solid, floor and ceiling; longest lines are searched on a raster and refined on the real outlines
  clutter   mean distance to the nearest neighbour against the same number of props thrown at random at the same distances from the walls
Parts for --only: routes, sight, spawns, landmarks, cover, pockets, pacing, clutter. A part that has nothing to work on says so in "not_checked".
"""
import argparse
import json
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout as lay  # noqa: E402
from layout import cross, gap, inside, px, rim  # noqa: E402

PARTS = ("routes", "sight", "spawns", "landmarks", "cover", "pockets", "pacing", "clutter")
# (value, origin); lengths for a 1.8 m player
LIMITS = {
    "time_soft": (0.20, "level-review.md, +-20 %"), "time_hard": (0.30, "proposal"), "sight_default": (60.0, "CS2 maps: 90 % of the longest rays per point end at 41-78 m, measured"),
    "over": (1.10, "a promise of the level file may be missed by 10 %"), "seen_share": (0.15, "proposal: 15 % of the landmark in view"), "pull_s": (30.0, "wayfinding-guidance.md, a visible pull every 30 s"),
    "cover_low": (0.85, "0.90 m low cover, Uncharted 4, 80.lv"), "dash_s": (2.0, "1.5-2.5 s in the open, proposal"), "team_s": (0.5, "proposal"), "pocket": (4.0, "a pocket deeper than 4 m and 1.2 x its mouth, proposal"),
    "calm_s": (45.0, "20 s in combat games, 45 s in exploration, proposal"), "clutter_z": (2.5, "measured: none of 300 random layouts exceeds it")}
R = 3.0             # distances are followed up to 3 m


# ---------------------------------------------------------------------------------------------------- raster
class Grid:
    """All floors on one raster. clear[f] = distance to the nearest thing that stops the player, eye[f] = distance to the nearest thing that stops the view."""

    def __init__(self, p, most=1_500_000):
        P = np.concatenate([r["P"] for r in p.rooms])
        size = P.max(0) - P.min(0) + 1.0
        self.fl = list(p.floors)
        self.c = max(p.player["width"] / 8, math.sqrt(size[0] * size[1] * len(self.fl) / most))
        self.coarse = self.c > p.player["width"] / 3
        self.lo = P.min(0) - 0.5
        self.w, self.h = (np.ceil(size / self.c).astype(int) + 1).tolist()
        self.n = self.w * self.h
        self.p = p
        self.X = self.lo[0] + (np.arange(self.w) + 0.5) * self.c
        self.Y = self.lo[1] + (np.arange(self.h) + 0.5) * self.c
        self.room, self.clear, self.eye, self.wall, self.block, self.see = {}, {}, {}, {}, {}, {}
        for f in self.fl:
            z = p.floors[f]["z"]
            rm = np.full((self.h, self.w), -1, np.int32)
            for i in sorted(range(len(p.rooms)), key=lambda i: -p.rooms[i]["area"]):
                if p.rooms[i]["floor"] == f:
                    s, g = self.window(p.rooms[i]["P"], 0)
                    rm[s][inside(g, p.rooms[i]["P"])] = i
            self.room[f] = rm
            pl = p.player
            stop = [(s["id"], s["P"], s["tag"]) for s in p.solids if s["walk"] and s["z0"] < z + pl["height"] - 1e-6 and s["z1"] > z + pl["step"] + 1e-6]
            stop += [(q["id"], q["P"], "hole") for q in p.links if "P" in q and q["hi"][0] == f]
            stop += [("edge", e, "edge") for e in ledges(p, f)]
            self.block[f] = stop
            self.wall[f] = self.field([q for _, q, t in stop if t in ("wall", "hole", "stairs", "edge")])
            self.clear[f] = np.minimum(self.wall[f], self.field([q for _, q, t in stop if t not in ("wall", "hole", "stairs", "edge")]))
            self.see[f] = [s["P"] for s in p.solids if s["see"] and s["z0"] < z + pl["eye"] < s["z1"]] + shell(p, f)
            self.eye[f] = self.field(self.see[f])
            for k in (self.wall, self.clear):
                k[f][rm < 0] = 0
        self.r = p.player["width"] / 2
        self.edge = {}                     # outlines as flat arrays for exact segment tests
        for f in self.fl:
            q = [b[1] for b in self.block[f]]
            self.edge[f] = (np.concatenate([a for a in q]), np.concatenate([np.roll(a, -1, 0) for a in q])) if q else (np.zeros((0, 2)), np.zeros((0, 2)))

    def window(self, P, pad):
        i0 = np.clip(np.floor((P.min(0) - pad - self.lo) / self.c).astype(int) - 1, 0, (self.w, self.h))
        i1 = np.clip(np.ceil((P.max(0) + pad - self.lo) / self.c).astype(int) + 1, 0, (self.w, self.h))
        return (slice(i0[1], i1[1]), slice(i0[0], i1[0])), np.stack(np.meshgrid(self.X[i0[0]:i1[0]], self.Y[i0[1]:i1[1]]), -1)

    def field(self, polys):
        """Exact distance to convex outlines (0 inside), followed up to R."""
        d = np.full((self.h, self.w), R, np.float32)
        for P in polys:
            s, g = self.window(P, R)
            if not g.size:
                continue
            q = rim(g, P)
            if len(P) > 2:
                e = np.roll(P, -1, 0) - P
                q[np.logical_and.reduce([cross(e[i], g - P[i]) >= 0 for i in range(len(P))])] = 0
            np.minimum(d[s], q, out=d[s])
        return d

    def cell(self, xy):
        return int(np.clip((xy[1] - self.lo[1]) / self.c, 0, self.h - 1)), int(np.clip((xy[0] - self.lo[0]) / self.c, 0, self.w - 1))

    def at(self, i):
        """Flat index (or array) -> x, y."""
        i = np.asarray(i) % self.n
        return np.stack([self.X[i % self.w], self.Y[i // self.w]], -1)

    def snap(self, f, xy, thr, far):
        """Flat index of the nearest cell with clearance >= thr, None when farther than `far`."""
        y, x = self.cell(xy)
        k = int(far / self.c) + 2
        s = (slice(max(y - k, 0), y + k + 1), slice(max(x - k, 0), x + k + 1))
        yy, xx = np.nonzero(self.clear[f][s] >= thr)
        if not len(yy):
            return None
        d = np.hypot(self.Y[s[0]][yy] - xy[1], self.X[s[1]][xx] - xy[0])
        i = int(d.argmin())
        return None if d[i] > far else self.fl.index(f) * self.n + (yy[i] + s[0].start) * self.w + xx[i] + s[1].start

    def seg_clear(self, f, a, b):
        """Exact distance between the segment a-b and everything that stops the player on this floor."""
        A, B = self.edge[f]
        if not len(A):
            return np.inf
        lo, hi = np.minimum(a, b) - R, np.maximum(a, b) + R
        near = (np.minimum(A, B) < hi).all(1) & (np.maximum(A, B) > lo).all(1)
        A, B = A[near], B[near]
        if not len(A):
            return np.inf
        u, v = B - A, b - a
        d = np.inf
        for q in (a, b):
            t = np.clip(((q - A) * u).sum(1) / np.maximum((u * u).sum(1), 1e-18), 0, 1)
            d = min(d, float(np.hypot(*(q - A - t[:, None] * u).T).min()))
        t = np.clip((A - a) @ v / max(float(v @ v), 1e-18), 0, 1)
        d = min(d, float(np.hypot(*(A - a - t[:, None] * v).T).min()))
        s0, s1, s2, s3 = cross(v, A - a), cross(v, B - a), cross(u, a - A), cross(u, b - A)
        return 0.0 if ((s0 * s1 < 0) & (s2 * s3 < 0)).any() else d


def ledges(p, f):
    """Stretches of outline without a wall where the floor just ends."""
    out = []
    for r in p.rooms:
        if r["floor"] != f or r["walls"] is True:
            continue
        for i, (a, b) in enumerate(zip(r["P"], np.roll(r["P"], -1, 0))):
            if r["walls"] is not False and i in r["walls"]:
                continue
            L = float(np.linalg.norm(b - a))
            u = (b - a) / L
            n = np.array([u[1], -u[0]]) * 0.05
            k = max(int(L / 0.25), 1)
            for j in range(k):
                c = a + u * L * (j + 0.5) / k
                if p.room_at(f, c + n) is None:
                    out.append(np.array([a + u * L * j / k, a + u * L * (j + 1) / k]))
    return out


def shell(p, f):
    """Where the level ends: outer windows and rims without a wall, as thin outlines. A view is measured inside the level only."""
    out = [lay.strip(o["at"] - o["wall"]["u"] * o["w"] / 2, o["at"] + o["wall"]["u"] * o["w"] / 2, 0.02) for o in p.openings if o["floor"] == f and None in o["rooms"]]
    return out + [lay.strip(e[0], e[1], 0.02) for e in ledges(p, f)]


def label(m):
    """4-connected regions of a mask: (labels from 1, count). Runs per row joined by union-find."""
    h, w = m.shape
    d = np.diff(np.pad(m.astype(np.int8), ((0, 0), (1, 1))), axis=1)
    row, s = np.nonzero(d == 1)
    e = np.nonzero(d == -1)[1]
    n = len(row)
    if not n:
        return np.zeros((h, w), np.int32), 0
    W = w + 2
    lo = np.searchsorted(row * W + e, (row + 1) * W + s, side="right")
    hi = np.searchsorted(row * W + s, (row + 1) * W + e, side="left")
    c = np.maximum(hi - lo, 0)
    i = np.repeat(np.arange(n), c)
    j = np.arange(c.sum()) - np.repeat(np.cumsum(c) - c, c) + np.repeat(lo, c)
    lab = np.arange(n)
    while True:
        k = np.minimum(lab[i], lab[j])
        new = lab.copy()
        np.minimum.at(new, lab[i], k)
        np.minimum.at(new, lab[j], k)
        while True:
            q = new[new]
            if (q == new).all():
                break
            new = q
        if (new == lab).all():
            break
        lab = new
    u, lab = np.unique(lab, return_inverse=True)
    out = np.zeros(h * w + 1, np.int32)
    a = row * w
    np.add.at(out, a + s, lab + 1)
    np.add.at(out, a + e, -(lab + 1))
    return np.cumsum(out[:-1]).reshape(h, w).astype(np.int32), len(u)


STEPS = [(dx, dy) for dx in range(-2, 3) for dy in range(-2, 3) if abs(dx) + abs(dy) in (1, 3) or abs(dx) == abs(dy) == 1]


class Walk:
    """Shortest ways on the raster for one clearance; links and doors are extra edges."""

    def __init__(self, g, thr=None, wall=False, shut=()):
        self.g, self.thr = g, g.r if thr is None else thr
        p, n, w = g.p, g.n, g.w
        self.free = np.zeros(n * len(g.fl) + 2 * w + 2, bool)
        for k, f in enumerate(g.fl):
            m = (g.wall if wall else g.clear)[f] >= self.thr
            m[[0, 1, -2, -1]] = False
            m[:, [0, 1, -2, -1]] = False
            for o in p.openings:
                if o["id"] in shut and o["floor"] == f:
                    s, q = g.window(lay.strip(o["at"] - o["wall"]["u"] * o["w"] / 2, o["at"] + o["wall"]["u"] * o["w"] / 2, o["wall"]["t"]), 0)
                    m[s] &= ~(np.abs((q - o["at"]) @ o["wall"]["nn"]) < o["wall"]["t"] / 2 + g.c)
            self.free[k * n:(k + 1) * n] = m.ravel()
        self.off = np.array([dy * w + dx for dx, dy in STEPS])
        self.cost = np.array([math.hypot(dx, dy) for dx, dy in STEPS])
        half = []                      # a step may not jump over a blocked cell
        for dx, dy in STEPS:
            if abs(dx) + abs(dy) == 1:
                half.append((0, 0))
            elif abs(dx) == abs(dy):
                half.append((dx, dy * w))
            else:
                half.append((dx // 2 + dy // 2 * w if abs(dx) == 2 and abs(dy) == 2 else (int(dx / 2) + int(dy / 2) * w), (dx - int(dx / 2)) + (dy - int(dy / 2)) * w))
        self.half = np.array(half)
        self.diag = np.array([abs(dx) == abs(dy) for dx, dy in STEPS])
        self.jump = {}
        for q in p.links:
            a, b = g.snap(*q["foot"], self.thr, 2.5 * g.c), g.snap(*q["head"], self.thr, 2.5 * g.c)
            if a is None or b is None:
                continue
            L = (q["len"] + (2 * (g.r + 0.05) if "P" in q else 0)) / g.c
            up = q["a"][0] == q["lo"][0]
            if up or not q["one_way"]:
                self.jump.setdefault(a, []).append((b, L, q["id"]))
            if not up or not q["one_way"]:
                self.jump.setdefault(b, []).append((a, L, q["id"]))
        for o in p.openings:                      # the middle of a door is passable even when it falls between two cells
            if o["kind"] == "door" and o["id"] not in shut and o["w"] >= 2 * self.thr - 1e-6:
                d = o["wall"]["nn"] * (o["wall"]["t"] / 2 + self.thr + g.c)
                if g.seg_clear(o["floor"], o["at"] - d, o["at"] + d) >= self.thr - 1e-3 or wall:
                    a, b = g.snap(o["floor"], o["at"] - d, self.thr, 2 * g.c), g.snap(o["floor"], o["at"] + d, self.thr, 2 * g.c)
                    if a is not None and b is not None:
                        L = float(np.linalg.norm(g.at(a) - g.at(b))) / g.c
                        self.jump.setdefault(a, []).append((b, L, o["id"]))
                        self.jump.setdefault(b, []).append((a, L, o["id"]))

    def spread(self, start, goal=None, most=np.inf):
        """Distance (in cells) from a cell to all cells; stops at `goal`. Buckets as wide as the shortest step, so every bucket is final when it is opened."""
        N = len(self.free)
        dist, par, done = np.full(N, np.inf, np.float32), np.full(N, -1, np.int64), np.zeros(N, bool)
        isj = np.zeros(N, bool)
        isj[list(self.jump)] = True
        dist[start] = 0
        todo, b = {0: [np.array([start])]}, 0
        while todo:
            while b not in todo:
                b += 1
            if b > most:
                break
            c = np.concatenate(todo.pop(b))
            c = np.unique(c[~done[c] & (dist[c] < b + 1)])
            if not len(c):
                continue
            done[c] = True
            if goal is not None and done[goal]:
                break
            t = c[:, None] + self.off
            h = self.free[c[:, None, None] + self.half]
            ok = self.free[t] & ~done[t] & np.where(self.diag, h.any(-1), h.all(-1))
            i, j = np.nonzero(ok)
            t, nd, q = t[i, j], (dist[c][:, None] + self.cost.astype(np.float32))[i, j], c[i]
            for k in c[isj[c]]:
                for to, L, _ in self.jump[k]:
                    t, nd, q = np.append(t, to), np.append(nd, dist[k] + L), np.append(q, k)
            better = nd < dist[t] - 1e-4
            t, nd, q = t[better], nd[better], q[better]
            if not len(t):
                continue
            o = np.argsort(-nd, kind="stable")           # the last write wins: the shortest one
            t, nd, q = t[o], nd[o], q[o]
            dist[t], par[t] = nd, q
            t = np.unique(t)
            k = dist[t].astype(np.int64)
            for v in np.unique(k):
                todo.setdefault(int(v), []).append(t[k == v])
        return dist, par

    def chain(self, par, start, goal):
        out = [goal]
        while out[-1] != start:
            out.append(int(par[out[-1]]))
        return out[::-1]

    def way(self, a, b):
        """Shortest way between two cells: (length, [(floor, x, y)..]) with the string pulled, None when there is none."""
        g = self.g
        d, par = self.spread(a, b)
        if not np.isfinite(d[b]):
            return None
        ch = self.chain(par, a, b)
        runs, total, last = [[ch[0]]], 0.0, None
        for u, v in zip(ch, ch[1:]):
            j = next((q for q in self.jump.get(u, ()) if q[0] == v), None)
            if j and u // g.n != v // g.n:
                total += j[1] * g.c
                runs.append([v])
            else:
                runs[-1].append(v)
        pts = []
        for run in runs:
            f = g.fl[run[0] // g.n]
            q = self.pull(f, g.at(run))
            total += float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum())
            pts += [(f, *map(float, x)) for x in q]
        return total, pts

    def pull(self, f, q):
        """Straighten a chain of cells against the real outlines, from both ends in turn, until it stops getting shorter."""
        start = q[0]
        q = self._pull(f, q)
        L = float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum())
        for _ in range(6):
            if len(q) < 3:
                break
            n = np.maximum((np.linalg.norm(np.diff(q, axis=0), axis=1) / (1.5 * self.g.c)).astype(int), 1)
            d = np.concatenate([a + (b - a) * np.arange(k)[:, None] / k for a, b, k in zip(q, q[1:], n)] + [q[-1:]])
            r = self._pull(f, d[::-1])
            M = float(np.linalg.norm(np.diff(r, axis=0), axis=1).sum())
            if M > L - 1e-4:
                break
            q, L = r, M
        return q if np.array_equal(q[0], start) else q[::-1]

    def _pull(self, f, q):
        g, out, i = self.g, [q[0]], 0
        thr = self.thr - 0.02
        while i < len(q) - 1:
            lo, k = i + 1, 1
            while lo + k < len(q) and g.seg_clear(f, q[i], q[lo + k]) >= thr:
                lo, k = lo + k, 2 * k
            while k:
                if lo + k < len(q) and g.seg_clear(f, q[i], q[lo + k]) >= thr:
                    lo += k
                else:
                    k //= 2
            out.append(q[lo])
            i = lo
        return np.array(out)


# ---------------------------------------------------------------------------------------------------- seeing
class Sight:
    """3D sight lines against walls, items, stairs, floors and ceilings."""

    def __init__(self, p):
        self.p = p
        self.s = [s for s in p.solids if s["see"]]
        self.group = []
        for k in sorted({len(s["P"]) for s in self.s}):
            idx = [i for i, s in enumerate(self.s) if len(s["P"]) == k]
            V = np.array([self.s[i]["P"] for i in idx])                      # solids x corners x 2
            e = np.roll(V, -1, 1) - V
            n = np.stack([-e[..., 1], e[..., 0]], -1)                        # inward
            self.group.append((np.array(idx), n, (n * V).sum(-1), np.array([[self.s[i]["z0"], self.s[i]["z1"]] for i in idx])))
        self.plane = []
        for r in p.rooms:
            hole = [q["P"] for q in p.links if "P" in q]
            up = [q["P"] for q in p.links if "P" in q and q["hi"][0] == r["floor"]]
            dn = [q["P"] for q in p.links if "P" in q and q["lo"][0] == r["floor"]]
            self.plane.append((f"floor of {r['id']}", r["z"], r["P"], up))
            if r["ceiling"]:
                self.plane.append((f"ceiling of {r['id']}", r["z"] + r["h"], r["P"], dn))
            del hole

    def first(self, A, B, skip=()):
        """Name of the first thing between A[i] and B[i] (n x 3), '' = free view."""
        A, B = np.asarray(A, float).reshape(-1, 3), np.asarray(B, float).reshape(-1, 3)
        D = B - A
        best, who = np.full(len(A), np.inf), np.full(len(A), -1)
        for idx, n, c, z in self.group:
            keep = np.array([self.s[i]["id"] not in skip for i in idx])
            if not keep.any():
                continue
            idx, n, c, z = idx[keep], n[keep], c[keep], z[keep]
            for k in range(0, len(A), 4000):
                a, d = A[k:k + 4000], D[k:k + 4000]
                f = np.einsum("sek,pk->pse", n, a[:, :2]) - c               # >= 0 on the inner side
                g = np.einsum("sek,pk->pse", n, d[:, :2])
                f = np.concatenate([f, a[:, None, 2:] - z[None, :, :1], z[None, :, 1:] - a[:, None, 2:]], -1)
                g = np.concatenate([g, np.repeat(d[:, None, 2:], len(z), 1), -np.repeat(d[:, None, 2:], len(z), 1)], -1)
                with np.errstate(divide="ignore", invalid="ignore"):
                    t = -f / g
                t0 = np.where(g > 1e-12, t, -np.inf).max(-1)
                t1 = np.where(g < -1e-12, t, np.inf).min(-1)
                hit = (t1 - t0 > 1e-7) & (t1 > 1e-7) & (t0 < 1 - 1e-7) & ~((np.abs(g) <= 1e-12) & (f <= 1e-9)).any(-1)
                t0 = np.where(hit, np.maximum(t0, 0), np.inf)
                j = t0.argmin(1)
                q = t0[np.arange(len(a)), j]
                win = q < best[k:k + 4000]
                best[k:k + 4000][win], who[k:k + 4000][win] = q[win], idx[j[win]]
        name = np.array([self.s[i]["id"] if i >= 0 else "" for i in who], object)
        for nm, z, P, holes in self.plane:
            with np.errstate(divide="ignore", invalid="ignore"):
                t = np.where(np.abs(D[:, 2]) > 1e-9, (z - A[:, 2]) / D[:, 2], np.inf)
            i = np.nonzero((t > 1e-7) & (t < 1 - 1e-7) & (t < best))[0]
            if len(i):
                q = A[i, :2] + D[i, :2] * t[i, None]
                ok = inside(q, P)
                for h in holes:
                    ok &= ~inside(q, h)
                best[i[ok]], name[i[ok]] = t[i[ok]], nm
        return name

    def eye(self, floor, xy, h=None):
        return np.array([xy[0], xy[1], self.p.floors[floor]["z"] + (self.p.player["eye"] if h is None else h)])


def rays(g, f, P, ang):
    """Free length at eye height from points P in directions ang (sphere tracing on the exact distance field)."""
    e, c = g.eye[f].ravel(), g.c
    n, m = len(P), len(ang)
    d = np.stack([np.cos(ang), np.sin(ang)], -1)
    out = np.zeros(n * m)
    i = np.arange(n * m)
    pos = np.zeros(n * m)
    X, Y, dx, dy = np.repeat(P[:, 0], m), np.repeat(P[:, 1], m), np.tile(d[:, 0], n), np.tile(d[:, 1], n)
    while len(i):
        x = ((X[i] + dx[i] * pos - g.lo[0]) / c).astype(np.int64)
        y = ((Y[i] + dy[i] * pos - g.lo[1]) / c).astype(np.int64)
        ok = (x >= 0) & (y >= 0) & (x < g.w) & (y < g.h)
        s = np.zeros(len(i))
        s[ok] = e[y[ok] * g.w + x[ok]]
        out[i] = pos
        go = s > 0.5 * c
        i, pos = i[go], pos[go] + np.maximum(s[go] - 0.72 * c, 0.4 * c)
    return out.reshape(n, m)


def chords(P, d, polys, far):
    """Exact free stretch around each point along each direction: (back, forward), polys = groups (normals, offsets) of convex outlines."""
    lo, hi = np.full(len(P), -far), np.full(len(P), far)
    for n, c in polys:
        f = np.einsum("sek,pk->pse", n, P) - c
        g = np.einsum("sek,pk->pse", n, d)
        with np.errstate(divide="ignore", invalid="ignore"):
            t = -f / g
        t0 = np.where(g > 1e-12, t, -np.inf).max(-1)
        t1 = np.where(g < -1e-12, t, np.inf).min(-1)
        hit = (t1 - t0 > 1e-6) & ~((np.abs(g) <= 1e-12) & (f <= 0)).any(-1)
        hi = np.minimum(hi, np.where(hit & (t1 > 0), np.maximum(t0, 0), np.inf).min(1, initial=np.inf))
        lo = np.maximum(lo, np.where(hit & (t0 < 0), np.minimum(t1, 0), -np.inf).max(1, initial=-np.inf))
    return lo, hi


# ---------------------------------------------------------------------------------------------------- the parts
class Job:
    def __init__(self, p):
        self.p, self.g, self.see = p, Grid(p), Sight(p)
        self.did, self.skip, self.M = {}, {}, {}
        self.walk = Walk(self.g)
        self.paths = {}

    def stops(self, o):
        """via -> [(name, floor, xy)]; stairs and drops become their two ends in walking order."""
        out = []
        for v in o["via"]:
            if not isinstance(v, str):
                out.append((f"({v[1]:g}, {v[2]:g})", v[0], np.array(v[1:], float) * self.p.s))
                continue
            q = next((q for q in self.p.links if q["id"] == v), None)
            if q is None:
                out.append((v, *self.p.pos[v]))
                continue
            e = [q["foot"], q["head"]] if q["a"][0] == q["lo"][0] else [q["head"], q["foot"]]
            if not q["one_way"] and out and out[-1][1] == e[1][0]:
                e = e[::-1]
            out += [(v, *e[0]), (v, *e[1])]
        return out


def part_routes(J):
    p, g, W = J.p, J.g, J.walk
    out = []
    if g.coarse:
        p.say("WARN", "GRID_COARSE", f"the level is so large that one cell is {p.m(g.c)}: widths under {p.m(3 * g.c)} are not reliable", fix="split the level into several files")
    locked = [o["id"] for o in p.openings if o["state"] == "locked" and not o["key"]]
    if locked:
        W = J.walk = Walk(g, shut=locked)
    for o in p.o["paths"]:
        st = J.stops(o)
        if len(st) < 2:
            continue
        L, pts, bad = 0.0, [], None
        for (na, fa, a), (nb, fb, b) in zip(st, st[1:]):
            if na == nb and fa != fb:                      # the link itself
                q = next(q for q in p.links if q["id"] == na)
                L += q["len"] + (2 * (g.r + 0.05) if "P" in q else 0)
                pts += [(fa, *map(float, a)), (fb, *map(float, b))]
                continue
            i, j = g.snap(fa, a, g.r, 1.5 * p.player["width"]), g.snap(fb, b, g.r, 1.5 * p.player["width"])
            r = W.way(i, j) if i is not None and j is not None else None
            if r is None:
                bad = blocked(J, o, (na, fa, a), (nb, fb, b))
                if bad == "tight":
                    r = Walk(g, max(g.r - 0.75 * g.c, 0.3 * g.c), shut=locked).way(g.snap(fa, a, g.r - 0.75 * g.c, 1.5 * p.player["width"]), g.snap(fb, b, g.r - 0.75 * g.c, 1.5 * p.player["width"]))
                    bad = None
                    if r is None:
                        bad = "tight"
                        p.say("FAIL", "ROUTE_BLOCKED", f"path {o['id']}: the way from {na} to {nb} is too tight for the player", (o["id"], na, nb), fa, a, limit=p.f(p.player["width"]), unit=p.units, source="player.width", fix="widen the narrow door or gap between them")
                if r is None:
                    break
            q = [(fa, *map(float, a))] + r[1] + [(fb, *map(float, b))]
            pts += q
            L += r[0] + sum(math.dist(q[k][1:], q[k + 1][1:]) for k in (0, -2) if math.dist(q[k][1:], q[k + 1][1:]) > 0.75 * g.c)
        speed = (o.get("speed") or p.player["speed"])
        rec = dict(id=o["id"], kind=o["kind"], blocked=bad is not None)
        if bad is None:
            t = L / speed
            rec.update(length=p.f(L, 2), time_s=round(t, 2), planned_s=o.get("time_s"), pts=[[f, p.f(x), p.f(y)] for f, x, y in _thin(pts)])
            J.paths[o["id"]] = (o, pts, L, speed)
            want = o.get("time_s")
            if want:
                k = t / want - 1
                if abs(k) > LIMITS["time_soft"][0]:
                    p.say("FAIL" if abs(k) > LIMITS["time_hard"][0] else "WARN", "PATH_TIME", f"path {o['id']} takes {t:.1f} s ({p.m(L)} at {p.m(speed)}/s), planned {want:g} s: {100 * k:+.0f} %", o["id"], st[len(st) // 2][1], st[len(st) // 2][2],
                          100 * k, 20, "%", LIMITS["time_soft"][1], f"plan {t:.0f} s, or {'shorten' if k > 0 else 'lengthen'} the route by {p.m(abs(L - want * speed))}")
            rec["width"] = widths(J, o, pts)
        out.append(rec)
    J.M["paths"] = out
    J.did["routes"] = f"{len(out)} paths"
    if not out:
        J.skip["routes"] = "no paths in the file: add at least one path of kind critical"
    _reach(J)


def _thin(pts):
    out = []
    for q in pts:
        if not out or q[0] != out[-1][0] or math.dist(q[1:], out[-1][1:]) > 0.05:
            out.append(q)
    return out


def _reach(J):
    """Floor area that props and blocks cut off from the player, room by room (doors are judged by layout.py)."""
    p, g = J.p, J.g
    s = next((o for o in p.o["spawns"] if o.get("team", "player") in ("player", "a")), None)
    i = s is not None and g.snap(s["floor"], s["at"], g.r, 1.5 * p.player["width"])
    if not i:
        J.skip["reach"] = "no player spawn on free floor"
        return
    d, _ = J.walk.spread(i)
    J.reach = d
    lost = []
    for k, f in enumerate(g.fl):
        ok = np.isfinite(d[k * g.n:(k + 1) * g.n]).reshape(g.h, g.w)
        free = J.walk.free[k * g.n:(k + 1) * g.n].reshape(g.h, g.w)
        for q, r in enumerate(p.rooms):
            if r["floor"] == f:
                m = (g.room[f] == q) & free
                a = float((m & ~ok).sum()) * g.c ** 2
                r["reached"] = float((m & ok).sum() / max(m.sum(), 1))
                if a > 2.0 and r["reached"] > 0.02:
                    yy, xx = np.nonzero(m & ~ok)
                    lost.append((a, r, f, np.array([np.median(g.X[xx]), np.median(g.Y[yy])])))
    known = {i for q in p.findings if q["code"] in ("UNREACHABLE", "ROOM_NO_DOOR") for i in q["ids"]}
    for r in p.rooms:
        if r["reached"] == 0 and r["id"] not in known and not any(o["state"] == "locked" for o in p.openings):
            p.say("FAIL", "UNREACHABLE", f"room {r['id']} is closed off by furniture or by a passage narrower than the player", r["id"], fix="clear the way in: first solve the ROUTE, DOOR and STAIR findings, they name the place")
    for a, r, f, x in sorted(lost, key=lambda q: -q[0])[:5]:
        p.say("WARN", "CUT_OFF", f"{a / p.s ** 2 * p.k ** 2:.0f} m2 of room {r['id']} cannot be reached", r["id"], f, x, fix="open a gap, or fill the pocket so that nobody expects to get there")


def blocked(J, o, A, B):
    """Say why there is no way from stop A to stop B. Returns 'tight' when the player still fits through by a hair."""
    p, g = J.p, J.g
    (na, fa, a), (nb, fb, b) = A, B
    far = 1.5 * p.player["width"]
    ids = [o["id"], na, nb]
    for thr in (g.r - 0.75 * g.c, 0.7 * g.r, 0.45 * g.r, 0.15 * g.r):              # squeeze a thinner player through
        i, j = g.snap(fa, a, thr, far), g.snap(fb, b, thr, far)
        if i is None or j is None:
            continue
        W = Walk(g, thr, shut=[q["id"] for q in p.openings if q["state"] == "locked" and not q["key"]])
        r = W.way(i, j)
        if r is None:
            continue
        w, f, x, who = narrowest(J, r[1])
        if w >= p.player["width"] - 1e-3:
            return "tight"
        p.say("FAIL", "ROUTE_BLOCKED", f"path {o['id']}: between {na} and {nb} only {p.m(w)} stay free" + (f" between {who[0]} and {who[1]}" if who else "") + f", the player is {p.m(p.player['width'])} wide", ids + list(who or ()), f, x,
              p.f(w), p.f(p.player["width"]), p.units, "player.width", f"open it to {p.m(lay.LIMITS['passage'][0] * p.player['width'])}")
        return "blocked"
    i, j = (_wall_snap(g, f, x, far) for f, x in ((fa, a), (fb, b)))
    if i is not None and j is not None:
        W = Walk(g, wall=True)
        r = W.way(i, j)
        if r is not None:                                   # only things on the floor close the way
            for f, *x in _dense(r[1], g.c):
                hit = [q for q, P, t in g.block[f] if t not in ("wall", "hole", "stairs", "edge") and lay._within(np.array(x), P, 1e-6)]
                if hit:
                    p.say("FAIL", "ROUTE_BLOCKED", f"path {o['id']}: {hit[0]} closes the way from {na} to {nb}", ids + hit[:1], f, x, 0, p.f(p.player["width"]), p.units, "player.width", f"move {hit[0]}, or leave {p.m(2 * p.player['width'])} beside it")
                    return "blocked"
    ra, rb = p.room_at(fa, a), p.room_at(fb, b)
    p.say("FAIL", "ROUTE_BLOCKED", f"path {o['id']}: no way from {na} to {nb}" + (f" (room {ra['id']} to {rb['id']})" if ra and rb else ""), ids, fb, b, fix="add a door, stairs or an open side between them, or correct the stops of the path")
    return "blocked"


def _wall_snap(g, f, x, far):
    keep = g.clear
    g.clear = g.wall
    i = g.snap(f, x, g.r, far)
    g.clear = keep
    return i


def _dense(pts, step):
    out = []
    for q, r in zip(pts, pts[1:]):
        if q[0] == r[0]:
            n = max(int(math.dist(q[1:], r[1:]) / step), 1)
            out += [(q[0], q[1] + (r[1] - q[1]) * k / n, q[2] + (r[2] - q[2]) * k / n) for k in range(n)]
    return out + [pts[-1]]


def local_width(g, f, P):
    """Diameter of the largest free disc that holds each point, with its middle."""
    k = int(R / g.c)
    w, at = np.zeros(len(P)), np.zeros((len(P), 2))
    for i, q in enumerate(P):
        y, x = g.cell(q)
        s = (slice(max(y - k, 0), y + k + 1), slice(max(x - k, 0), x + k + 1))
        c = g.clear[f][s]
        ok = np.hypot(g.X[s[1]] - q[0], (g.Y[s[0]] - q[1])[:, None]) <= c + 0.5 * g.c
        v = np.where(ok, c, 0)
        j = np.unravel_index(v.argmax(), v.shape)
        w[i], at[i] = 2 * v[j], (g.X[s[1]][j[1]], g.Y[s[0]][j[0]])
    return w, at


def between(g, f, x):
    """The two outlines that make the narrow spot at x: (exact width, point, [id, id])."""
    q = []
    for name, P, tag in g.block[f]:
        if len(P) > 2:
            d, a, _ = gap(P, np.asarray(x, float)[None] + np.array([[0, 0], [1e-6, 0], [0, 1e-6]]))
        else:
            t = np.clip((x - P[0]) @ (P[1] - P[0]) / max(float((P[1] - P[0]) @ (P[1] - P[0])), 1e-12), 0, 1)
            a = P[0] + t * (P[1] - P[0])
            d = float(np.linalg.norm(x - a))
        if d < R:
            q.append((d, name, P, a))
    q.sort(key=lambda s: s[0])
    for i, (d0, n0, P0, a0) in enumerate(q[:4]):
        for d1, n1, P1, a1 in q[i + 1:]:
            u, v = a0 - x, a1 - x
            if u @ v < -0.5 * np.linalg.norm(u) * np.linalg.norm(v):
                w, s, t = gap(P0, P1) if min(len(P0), len(P1)) > 2 else (d0 + d1, a0, a1)
                return w, (s + t) / 2, [n0, n1]
    return None


def narrowest(J, pts):
    """Tightest place of a walked line: (width, floor, point, two names)."""
    g = J.g
    q = _dense(pts, 2 * g.c)
    c = np.array([g.clear[f][g.cell(x)] for f, *x in q])
    best = None
    for i in np.argsort(c)[:12]:
        f, *x = q[int(i)]
        w, at = local_width(g, f, np.array([x]))
        b = between(g, f, at[0])
        r = (b[0], f, b[1], b[2]) if b else (float(w[0]), f, np.array(x), None)
        if best is None or r[0] < best[0]:
            best = r
    return best


def widths(J, o, pts):
    """Clear width along a route away from its doors; the last bit into a stop that lies on a thing (a goal on a table) does not count."""
    p, g = J.p, J.g
    q = _dense(pts, 0.25)
    away = [k for k, (f, *x) in enumerate(q) if all(d["floor"] != f or np.linalg.norm(d["at"] - x) > d["w"] / 2 + d["wall"]["t"] / 2 + 0.3 for d in p.openings if d["kind"] == "door")
            and g.clear[f][g.cell(x)] > 0 and all(np.linalg.norm(e[1] - x) > l["w"] / 2 + 0.3 for l in p.links for e in (l["foot"], l["head"]) if e[0] == f)]
    if not away:
        return None
    w = np.zeros(len(away))
    at = np.zeros((len(away), 2))
    for f in g.fl:
        k = [i for i, a in enumerate(away) if q[a][0] == f]
        if k:
            w[k], at[k] = local_width(g, f, np.array([q[away[i]][1:] for i in k]))
    need = p.limits.get("route_width") or lay.LIMITS["passage"][0] * p.player["width"]
    i = int(w.argmin())
    f = q[away[i]][0]
    r = dict(min=p.f(w[i], 2), median=p.f(np.median(w), 2), capped=p.f(2 * R), floor=f, x=p.f(at[i][0]), y=p.f(at[i][1]))
    if w[i] < need:
        b = between(g, f, at[i])
        v = b[0] if b else w[i]
        if b:
            r["min"], r["between"] = p.f(v, 2), b[2]
        if v < need - 1e-3:
            p.say("FAIL" if "route_width" in p.limits and v < need / LIMITS["over"][0] else "WARN", "ROUTE_NARROW", f"path {o['id']} squeezes through {p.m(v)}" + (f" between {b[2][0]} and {b[2][1]}" if b else ""), [o["id"], *(b[2] if b else ())], f, b[1] if b else at[i],
                  p.f(v), p.f(need), p.units, "limits.route_width" if "route_width" in p.limits else lay.LIMITS["passage"][1], f"widen by {p.m(need - v)}")
    return r


def part_sight(J):
    p, g = J.p, J.g
    lim = p.limits.get("sight_max")
    hard, lim = lim is not None, lim or LIMITS["sight_default"][0]
    found, share, heat = [], [], {}
    dirs = 180
    ang = np.arange(2 * dirs) * math.pi / dirs
    for f in g.fl:
        m = (g.room[f] >= 0) & (g.eye[f] > 0.6 * g.c)
        A = float((g.room[f] >= 0).sum()) * g.c ** 2
        if A < 1:
            continue
        k = max(int(round(math.sqrt(A / 1300) / g.c)), 3)
        s = np.zeros_like(m)
        s[k // 2::k, k // 2::k] = True
        yy, xx = np.nonzero(s & m)
        if not len(yy):
            continue
        P = np.stack([g.X[xx], g.Y[yy]], -1)
        r = rays(g, f, P, ang)
        v = np.minimum((r ** 2).sum(1) * math.pi / dirs / 2 / A, 1.0)
        share += [(float(q), f, x) for q, x in zip(v, P)]
        heat[f] = (P, v, k * g.c)
        L = r[:, :dirs] + r[:, dirs:]
        best = np.argsort(-L.max(1))[:400]
        cand = [(P[i], ang[int(L[i].argmax())]) for i in best[:60]]
        polys, e = [], g.see[f]
        for n in sorted({len(q) for q in e}):
            V = np.array([q for q in e if len(q) == n])
            d = np.roll(V, -1, 1) - V
            nn = np.stack([-d[..., 1], d[..., 0]], -1)
            polys.append((nn, (nn * V).sum(-1)))
        far = float(np.hypot(g.w, g.h)) * g.c
        found += [(q[0], f, q[1], q[2]) for q in _refine(cand, polys, far)]
    found.sort(key=lambda q: -q[0])
    lines = []
    for L, f, a, b in found:
        if any(f == q[1] and min(np.linalg.norm(a - q[2]) + np.linalg.norm(b - q[3]), np.linalg.norm(a - q[3]) + np.linalg.norm(b - q[2])) < 0.25 * L for q in lines):
            continue
        lines.append((L, f, a, b))
        if len(lines) == 3:
            break
    out = []
    for i, (L, f, a, b) in enumerate(lines):
        u = (b - a) / L
        door = [o["id"] for o in p.openings if o["floor"] == f and abs(cross(u, o["at"] - a)) < o["w"] / 2 * abs(cross(u, o["wall"]["u"])) + 1e-6 and 0 < (o["at"] - a) @ u < L]
        ra, rb = p.room_at(f, a + u * 0.1), p.room_at(f, b - u * 0.1)
        out.append(dict(floor=f, length=p.f(L, 2), a=[p.f(v) for v in a], b=[p.f(v) for v in b], through=door, rooms=[r["id"] for r in (ra, rb) if r]))
        if L > lim * (1 + 1e-3) and i == 0:
            c = (a + b) / 2
            p.say("FAIL" if hard and L > lim * LIMITS["over"][0] else "WARN", "SIGHT_LONG", f"you can look {p.m(L)} from ({p.f(a[0], 1):g}, {p.f(a[1], 1):g}) to ({p.f(b[0], 1):g}, {p.f(b[1], 1):g})" + (f" through {', '.join(door)}" if door else ""),
                  list(dict.fromkeys([*door, *out[-1]["rooms"]])), f, c, p.f(L), p.f(lim), p.units, "limits.sight_max" if hard else LIMITS["sight_default"][1],
                  f"put something taller than {p.m(p.player['eye'])} on the line, e.g. at ({p.f(c[0], 1):g}, {p.f(c[1], 1):g})" + (", or offset one of the doors" if len(door) > 1 else ""))
    s = np.array([q[0] for q in share] or [0.0])
    i = int(s.argmax())
    J.M["sight"] = dict(longest=out, limit=p.f(lim) if hard else None, share_median=round(float(np.median(s)), 3), share_max=round(float(s.max()), 3), best_view=[share[i][1], p.f(share[i][2][0]), p.f(share[i][2][1])] if share else None)
    top = p.limits.get("see_share_max")
    if top and s.max() > top:
        p.say("FAIL" if s.max() > top * LIMITS["over"][0] else "WARN", "SEES_ALL", f"one spot sees {100 * s.max():.0f} % of its floor", (), share[i][1], share[i][2], 100 * s.max(), 100 * top, "%", "limits.see_share_max", "break the view, no spot should cover every way in")
    J.heat = heat
    J.did["sight"] = f"{len(s)} spots x {2 * dirs} directions"


def _refine(cand, polys, far):
    """Slide and turn candidate lines until they cannot get longer: [(length, a, b)]."""
    if not cand:
        return []
    P, t = np.array([c[0] for c in cand]), np.array([c[1] for c in cand])

    def length(P, t):
        d = np.stack([np.cos(t), np.sin(t)], -1)
        lo, hi = chords(P, d, polys, far)
        return hi - lo, P + d * lo[:, None], P + d * hi[:, None]
    L, A, B = length(P, t)
    so, sa = np.full(len(P), 0.2), np.full(len(P), math.radians(0.6))
    for _ in range(26):
        up = np.zeros(len(P), bool)
        for ko, ka in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            C = (A + B) / 2                                  # turn about the middle, shift sideways
            n = np.stack([-np.sin(t), np.cos(t)], -1)
            Q, u = C + n * (so * ko)[:, None], t + sa * ka
            free = np.ones(len(Q), bool)
            for nn, c in polys:                              # the new middle must be in the open
                free &= ~((np.einsum("sek,pk->pse", nn, Q) - c) > 0).all(-1).any(1)
            K, A2, B2 = length(Q, u)
            w = free & (K > L + 1e-4)
            L, A, B, t, up = np.where(w, K, L), np.where(w[:, None], A2, A), np.where(w[:, None], B2, B), np.where(w, u, t), up | w
        so, sa = np.where(up, so, so / 2), np.where(up, sa, sa / 2)
        if so.max() < 1e-3:
            break
    return sorted(zip(L.tolist(), A, B), key=lambda q: -q[0])


def _teams(p):
    a = [o for o in p.o["spawns"] if o.get("team", "player") in ("player", "a")]
    b = [o for o in p.o["spawns"] if o.get("team", "player") in ("enemy", "b")]
    return a, b


def part_spawns(J):
    p, S, pl = J.p, J.see, J.p.player
    A, B = _teams(p)
    if not A or not B:
        J.skip["spawns"] = "needs a player (or team a) and an enemy (or team b) spawn"
        return
    rec = []
    body = (pl["eye"], 0.6 * pl["height"], 0.25 * pl["height"])
    for s in A:
        for e in B:
            eye = S.eye(e["floor"], e["at"])
            T = np.array([S.eye(s["floor"], s["at"], h) for h in body])
            hit = S.first(np.repeat(eye[None], 3, 0), T)
            seen = [h == "" for h in hit]
            d = float(np.linalg.norm(e["at"][:2] - s["at"][:2]))
            look = e.get("yaw")
            to = math.degrees(math.atan2(s["at"][1] - e["at"][1], s["at"][0] - e["at"][0]))
            faces = look is None or abs((to - look + 180) % 360 - 180) <= (e.get("fov") or pl["fov"]) / 2
            step = 0
            if not any(seen):
                q = np.array([s["at"][:2] + pl["width"] * 1.5 * np.array([math.cos(t), math.sin(t)]) for t in np.arange(16) * math.pi / 8])
                q = np.array([x for x in q if J.g.clear[s["floor"]][J.g.cell(x)] >= J.g.r] or np.zeros((0, 2)))
                if len(q):
                    step = int((S.first(np.repeat(eye[None], len(q), 0), np.array([S.eye(s["floor"], x) for x in q])) == "").sum())
            rec.append(dict(spawn=s["id"], enemy=e["id"], seen=bool(any(seen)), one_step=step, distance=p.f(d, 1), blocked_by=str(hit[0])))
            if any(seen):
                p.say("FAIL", "SPAWN_SEEN", f"{e['id']} sees spawn {s['id']} from {p.m(d)}" + ("" if faces else " (it looks away at the start)"), (s["id"], e["id"]), s["floor"], s["at"], p.f(d), "no line of sight", p.units, "spawn exposure 0 in the first 3 s, proposal",
                      f"put a wall or a block taller than {p.m(pl['height'])} between them, or move {e['id']}")
            elif step:
                p.say("WARN" if step > 8 else "INFO", "SPAWN_ONE_STEP", f"one step out of {s['id']} and {e['id']} has a line", (s["id"], e["id"]), s["floor"], s["at"], fix="widen the screen in front of the spawn")
    for s in A + ([o for o in B if o.get("team") == "b"]):
        if s.get("yaw") is not None:
            t = math.radians(s["yaw"])
            v = float(rays(J.g, s["floor"], np.array([s["at"][:2]]), np.array([t]))[0, 0])
            if v < 1.5:
                p.say("WARN", "SPAWN_FACING", f"spawn {s['id']} looks at a wall {p.m(v)} away", s["id"], value=p.f(v), limit=p.f(1.5), unit=p.units, source="world-building-unity.md, the first view shows the way", fix="turn yaw towards the first door or landmark")
    J.M["spawns"] = rec
    J.did["spawns"] = f"{len(rec)} pairs"
    if p.mode == "mp":
        _team_times(J, A, B)
        _contact(J, A, B)


def _team_times(J, A, B):
    p, g = J.p, J.g
    goals = [o for o in p.o["goals"] if o["kind"] == "objective"]
    if not goals:
        return
    best = []
    for team in (A, B):
        t = np.full(len(goals), np.inf)
        for s in team:
            i = g.snap(s["floor"], s["at"], g.r, 1.5 * p.player["width"])
            if i is None:
                continue
            d, _ = J.walk.spread(i)
            for k, o in enumerate(goals):
                j = g.snap(o["floor"], o["at"], g.r, 1.5 * p.player["width"])
                if j is not None:
                    t[k] = min(t[k], float(d[j]) * g.c / p.player["speed"])
        best.append(t)
    lim = p.d["limits"].get("team_gap_s") if p.d.get("limits") else None
    J.M["team_times"] = {o["id"]: [round(float(a), 1), round(float(b), 1)] for o, a, b in zip(goals, *best)}
    for o, a, b in zip(goals, *best):
        if np.isfinite(a) and np.isfinite(b) and abs(a - b) > (lim or LIMITS["team_s"][0]):
            p.say("FAIL" if lim else "WARN", "TEAM_TIME", f"objective {o['id']}: team a arrives after {a:.1f} s, team b after {b:.1f} s", o["id"], value=abs(a - b), limit=lim or LIMITS["team_s"][0], unit="s", source="limits.team_gap_s" if lim else LIMITS["team_s"][1],
                  fix=f"move the goal or a spawn by about {p.m(abs(a - b) * p.player['speed'] / 2)}, or state the planned gap in limits.team_gap_s")


def _contact(J, A, B):
    """Earliest moment both teams can stand at the same spot, both running straight there."""
    p, g, best = J.p, J.g, []
    for team in (A, B):
        i = [g.snap(s["floor"], s["at"], g.r, 1.5 * p.player["width"]) for s in team]
        d = [J.walk.spread(k)[0] for k in i if k is not None]
        if not d:
            return
        best.append(np.min(d, 0))
    late = np.maximum(*best)
    k = int(late.argmin())
    if not np.isfinite(late[k]):
        return
    t, f, x = float(late[k]) * g.c / p.player["speed"], g.fl[k // g.n], g.at(k)
    J.M["contact"] = dict(time_s=round(t, 1), floor=f, x=p.f(x[0], 1), y=p.f(x[1], 1))
    lim = p.limits.get("contact_s")
    if lim and not lim[0] <= t <= lim[1]:
        p.say("FAIL", "CONTACT_TIME", f"the teams can meet after {t:.1f} s, planned {lim[0]:g}-{lim[1]:g} s", [s["id"] for s in A[:1] + B[:1]], f, x, t, list(lim), "s", "limits.contact_s",
              f"move the spawns {'apart' if t < lim[0] else 'closer'} by about {p.m(2 * p.player['speed'] * (lim[0] - t if t < lim[0] else t - lim[1]))} of walking in total")


def _mark_points(p, S, o, eye):
    q = next(i for i in p.items if i["id"] == o["id"])
    u = q["at"] - eye[:2]
    u = u / max(float(np.linalg.norm(u)), 1e-9)
    n = np.array([-u[1], u[0]])
    w = (q["P"] - q["at"]) @ n
    return np.array([[*(q["at"] + n * (w.min() + (w.max() - w.min()) * s)), q["z"] + q["h"] * t] for t in (0.1, 0.3, 0.5, 0.75, 0.98) for s in (0.1, 0.5, 0.9)])


def landmark_view(J, floor, xy):
    """{landmark: (share in view, what hides it most, apparent height in degrees)} from one standing point."""
    p, S = J.p, J.see
    eye = S.eye(floor, xy)
    out = {}
    for o in p.o["landmarks"]:
        T = _mark_points(p, S, o, eye)
        hit = S.first(np.repeat(eye[None], len(T), 0), T, skip=(o["id"],))
        ok = hit == ""
        names, n = np.unique(hit[~ok].astype(str), return_counts=True) if (~ok).any() else ([], [])
        d = float(np.linalg.norm(T[7][:2] - eye[:2]))
        out[o["id"]] = (float(ok.mean()), str(names[int(np.argmax(n))]) if len(names) else None, math.degrees(math.atan2(T[-1][2] - T[0][2], max(d, 0.1))) * float(ok.any()))
    return out


def part_landmarks(J):
    p = J.p
    nodes = [o for o in p.o["nodes"] if o.get("kind", "decision") == "decision" or o.get("sees")]
    if not p.o["landmarks"]:
        J.skip["landmarks"] = "no landmarks in the file"
        if nodes:
            p.say("WARN", "LANDMARK_NONE", f"{len(nodes)} decision points and no landmark to steer by", [n["id"] for n in nodes][:4], fix="add one shape per area that is seen from the decision points")
        return
    lim, rec = LIMITS["seen_share"][0], []
    for o in nodes:
        v = landmark_view(J, o["floor"], o["at"][:2])
        rec.append(dict(node=o["id"], seen={k: round(q[0], 2) for k, q in v.items()}, degrees={k: round(q[2], 1) for k, q in v.items() if q[0] > 0}))
        want = [q for q in o.get("sees") or [] if q in v]
        bad = [q for q in want if v[q][0] < lim]
        if not want and max(q[0] for q in v.values()) < lim:
            bad = [min(v, key=lambda k: float(np.linalg.norm(p.pos[k][1] - o["at"][:2])) + (1e3 if p.pos[k][0] != o["floor"] else 0))]
        for q in bad:
            p.say("FAIL", "LANDMARK_HIDDEN", f"from {o['id']} " + (f"landmark {q} is not in view" if want else f"no landmark is in view, the nearest is {q}") + (f": {v[q][1]} hides it" if v[q][1] else ""), (o["id"], q), o["floor"], o["at"],
                  100 * v[q][0], 100 * lim, "%", LIMITS["seen_share"][1], f"raise {q}, move it, or open {v[q][1]}")
    J.M["landmarks"] = dict(nodes=rec)
    J.did["landmarks"] = f"{len(nodes)} points x {len(p.o['landmarks'])} landmarks"
    for o, pts, L, speed in J.paths.values():
        if o["kind"] != "critical":
            continue
        q = _dense(pts, max(speed * 0.5, 1.0))
        seen = [max(k[0] for k in landmark_view(J, f, np.array(x)).values()) >= lim for f, *x in q]
        run = worst = end = 0
        for i, s in enumerate(seen):
            run = 0 if s else run + 1
            if run > worst:
                worst, end = run, i
        t = worst * L / max(len(q), 1) / speed
        J.M["landmarks"].setdefault("paths", {})[o["id"]] = dict(share=round(float(np.mean(seen)), 2), longest_blind_s=round(t, 1))
        if t > LIMITS["pull_s"][0]:
            f, *x = q[max(end - worst // 2, 0)]
            p.say("WARN", "NO_PULL", f"path {o['id']} runs {t:.0f} s without any landmark in view", o["id"], f, x, t, LIMITS["pull_s"][0], "s", LIMITS["pull_s"][1], "add a landmark, a lit door or a vista there")


def part_cover(J):
    p, S, pl = J.p, J.see, J.p.player
    combat = [r for r in p.rooms if r["use"] == "combat"]
    if not combat:
        J.skip["cover"] = 'no room with "use":"combat"'
        return
    lim = p.limits.get("cover_gap")
    hard, lim = lim is not None, lim or LIMITS["dash_s"][0] * pl["sprint"]
    crit = [q[1] for q in J.paths.values() if q[0]["kind"] == "critical"]
    enemies = [o for o in p.o["spawns"] if o.get("team") == "enemy"]
    free = {w["id"] for w in p.o["walls"]}
    out = []
    for r in combat:
        it = [(q["id"], q["P"], q) for q in p.items if q["solid"] and q["lst"] != "props" and q["floor"] == r["floor"] and q["h"] + q["z"] - r["z"] >= LIMITS["cover_low"][0] and inside(q["at"], r["P"])]
        it += [(w["id"], w["P"], None) for w in p.walls if w["free"] in free and w["floor"] == r["floor"] and inside((w["a"] + w["b"]) / 2, r["P"])]
        rec = dict(room=r["id"], pieces=len(it), area_share=round(sum(abs(lay.area(q[1])) for q in it) / r["area"], 3))
        out.append(rec)
        ends = None
        for pts in crit:
            q = [np.array(x) for f, *x in _dense(pts, 0.2) if f == r["floor"] and inside(np.array(x), r["P"])]
            if len(q) > 1 and np.linalg.norm(q[0] - q[-1]) > 2:
                ends = [q[0], q[-1]]
                break
        if ends is None:
            d = [o["at"] for o in p.openings if o["kind"] == "door" and r["id"] in o["rooms"]]
            ends = list(max(((a, b) for i, a in enumerate(d) for b in d[i + 1:]), key=lambda q: np.linalg.norm(q[0] - q[1]), default=()))
        if len(ends or ()) < 2:
            J.skip["cover " + r["id"]] = "no way through the room to measure along"
            continue
        N = [("way in", _dot(ends[0]), None), ("way out", _dot(ends[1]), None)] + it
        tree, inn, best = [], {0}, {j: (gap(N[0][1], N[j][1]), 0) for j in range(1, len(N))}
        while len(inn) < len(N):                                  # smallest longest hop = spanning tree
            j = min((k for k in best), key=lambda k: best[k][0][0])
            tree.append((best[j][1], j, best[j][0]))
            inn.add(j)
            del best[j]
            for k in best:
                q = gap(N[j][1], N[k][1]) if best[k][0][0] > 0 else None
                if q and q[0] < best[k][0][0]:
                    best[k] = (q, j)
        up = {j: (i, q) for i, j, q in tree}
        hop, j = [], 1
        while j:
            hop.append((up[j][1][0], up[j][1][1], up[j][1][2], N[up[j][0]][0], N[j][0]))
            j = up[j][0]
        w = max(hop, key=lambda q: q[0])
        rec.update(longest_run=p.f(w[0], 2), between=[w[3], w[4]], run_s=round(w[0] / pl["sprint"], 1))
        if w[0] > lim * (1 + 1e-3):
            c = (w[1] + w[2]) / 2
            names = [n for n in (w[3], w[4]) if n not in ("way in", "way out")]
            p.say("FAIL" if hard and w[0] > lim * LIMITS["over"][0] else "WARN", "COVER_FAR", f"room {r['id']}: crossing it takes a run of {p.m(w[0])} in the open, between {w[3]} and {w[4]} ({w[0] / pl['sprint']:.1f} s at a sprint)", [r["id"], *names], r["floor"], c,
                  p.f(w[0]), p.f(lim), p.units, "limits.cover_gap" if hard else LIMITS["dash_s"][1], f"add cover near ({p.f(c[0], 1):g}, {p.f(c[1], 1):g})")
        if rec["area_share"] > 0.25:
            p.say("WARN", "COVER_CROWDED", f"room {r['id']}: cover fills {100 * rec['area_share']:.0f} % of the floor", r["id"], value=100 * rec["area_share"], limit=25, unit="%", source="proposal", fix="remove a third of the pieces, leave open ground between groups")
        rec["shields"] = {}
        foe = [e for e in enemies if e["floor"] == r["floor"]]
        for name, P, q in it:                                    # from whom does it hide a player who stands or crouches right behind it?
            if q is None or q["lst"] != "cover" or not foe:
                continue
            low = q["h"] < lay.LIMITS["cover_high"][0]
            h = pl["crouch_eye"] if low else pl["eye"]
            c = P.mean(0)
            ring = np.array([x for x in _ring(P, J.g.r + 0.05) if J.g.clear[r["floor"]][J.g.cell(x)] >= J.g.r - 0.05] or np.zeros((0, 2)))
            hid = []
            for e in foe:
                if len(ring):
                    away = ring[((ring - c) @ (c - e["at"][:2])) > 0]
                    if len(away):
                        k = S.first(np.repeat(S.eye(e["floor"], e["at"])[None], len(away), 0), np.array([S.eye(r["floor"], x, h) for x in away]))
                        if (k == name).any():
                            hid.append(e["id"])
            rec["shields"][name] = hid
        idle = [k for k, v in rec["shields"].items() if not v]
        if idle:
            p.say("INFO", "COVER_IDLE", f"{', '.join(idle)} hide{'s' if len(idle) == 1 else ''} nobody from {', '.join(e['id'] for e in foe)}", idle, fix="turn it across the line to the enemy, or keep it as dressing")
    J.M["cover"] = out
    J.did["cover"] = f"{len(combat)} combat rooms"


def _dot(x, r=0.005):
    return np.asarray(x, float) + np.array([[-r, -r], [r, -r], [0, r]])


def _ring(P, d, step=0.5):
    """Points around a convex outline at distance d."""
    out = []
    for a, b in zip(P, np.roll(P, -1, 0)):
        L = float(np.linalg.norm(b - a))
        u = (b - a) / max(L, 1e-9)
        n = np.array([u[1], -u[0]])
        for k in range(max(int(L / step), 1)):
            out.append(a + u * L * (k + 0.5) / max(int(L / step), 1) + n * d)
    return out


def part_pockets(J):
    """Blind alleys inside rooms and yards: narrow parts with a single mouth and nothing inside."""
    p, g = J.p, J.g
    k = 2
    c = g.c * k
    things = [(o["floor"], o["at"][:2]) for lst in ("goals", "spawns", "nodes") for o in p.o[lst]]
    ways = [(o["floor"], o["at"]) for o in p.openings if o["kind"] == "door"] + [(f, x) for q in p.links for f, x in (q["foot"], q["head"])]
    group = {r["id"]: r["id"] for r in p.rooms}
    for q in p.opened:                                           # rooms open to each other are one space
        a, b = (group[i] for i in q["rooms"])
        group = {i: a if v == b else v for i, v in group.items()}
    pads = [q[0]["id"] for q in J.paths.values()]
    n = 0
    hits = []
    for sp in sorted(set(group.values())):
        idx = [i for i, r in enumerate(p.rooms) if group[r["id"]] == sp]
        f = p.rooms[idx[0]]["floor"]
        space = np.isin(g.room[f], idx)[::k, ::k]
        clear = g.clear[f][::k, ::k]
        area = float(space.sum()) * c * c
        if area < 60:
            continue
        n += 1
        for T in (1.0, 1.5, 2.0, 2.9):
            core = space & (clear >= T)
            if core.sum() * c * c < 10:
                continue
            wide = _grow(core, int(round((T + 0.15) / c)))
            lab, m = label(space & (clear > 0.02) & ~wide)
            if not m:
                continue
            size = np.bincount(lab.ravel(), minlength=m + 1)
            for i in np.nonzero(size * c * c > T * 2)[0]:
                if i == 0:
                    continue
                q = lab == i
                yy, xx = np.nonzero(q)
                s = (slice(max(yy.min() - 2, 0), yy.max() + 3), slice(max(xx.min() - 2, 0), xx.max() + 3))
                q = q[s]
                touch = _grow(q, 1) & wide[s]
                tl, mouths = label(_grow(touch, 1))
                if mouths != 1:
                    continue
                Q = np.stack([g.X[::k][s[1]][np.nonzero(q)[1]], g.Y[::k][s[0]][np.nonzero(q)[0]]], -1)
                M = np.stack([g.X[::k][s[1]][np.nonzero(touch)[1]], g.Y[::k][s[0]][np.nonzero(touch)[0]]], -1)
                mouth = float(np.linalg.norm(M.max(0) - M.min(0))) + c
                d = np.sqrt(((Q[:: max(len(Q) // 400, 1), None] - M[None, :: max(len(M) // 60, 1)]) ** 2).sum(-1)).min(1)
                deep = float(d.max())
                if deep < LIMITS["pocket"][0] or deep < 1.2 * min(mouth, 2 * T):
                    continue
                full = _grow(q, int(0.8 / c) + 1)

                def held(x, s=s, full=full):
                    y0, x0 = g.cell(x)
                    y0, x0 = y0 // k - s[0].start, x0 // k - s[1].start
                    return 0 <= y0 < full.shape[0] and 0 <= x0 < full.shape[1] and full[y0, x0]
                if any(t[0] == f and held(t[1]) for t in things + ways):
                    continue
                tip = Q[:: max(len(Q) // 400, 1)][int(d.argmax())]
                hits.append((deep, f, tip, Q.mean(0), mouth, p.rooms[idx[0]]["id"] if len(idx) == 1 else (p.room_at(f, tip) or p.rooms[idx[0]])["id"]))
    kept = []
    for h in sorted(hits, key=lambda q: -q[0]):
        if all(h[1] != q[1] or np.linalg.norm(h[2] - q[2]) > 4 for q in kept):
            kept.append(h)
    for deep, f, tip, mid, mouth, room in kept:
        p.say("WARN", "DEAD_END", f"blind alley in {room}: {p.m(deep)} deep, mouth {p.m(mouth)}, nothing inside", room, f, mid, p.f(deep), p.f(max(LIMITS["pocket"][0], 1.2 * mouth)), p.units, LIMITS["pocket"][1], "put a reward, a hiding place or a way out there, or close it")
    J.M["pockets"] = [dict(floor=q[1], depth=p.f(q[0], 1), x=p.f(q[3][0]), y=p.f(q[3][1])) for q in kept]
    J.did["pockets"] = f"{n} spaces over 60 m2"
    del pads


def _grow(m, r):
    """Dilate a mask by a disc of r cells (row shifts of widened rows)."""
    if r < 1:
        return m
    h, w = m.shape
    out = m.copy()
    c = np.cumsum(np.pad(m, ((0, 0), (1, 0))).astype(np.int32), 1)
    for dy in range(-r, r + 1):
        k = int(math.sqrt(r * r + r * 0.5 - dy * dy)) if r * r + r * 0.5 >= dy * dy else 0
        a, b = np.maximum(np.arange(w) - k, 0), np.minimum(np.arange(w) + k + 1, w)
        s = c[:, b] - c[:, a] > 0
        if dy >= 0:
            out[dy:] |= s[:h - dy]
        else:
            out[:dy] |= s[-dy:]
    return out


def part_pacing(J):
    """Beats along the critical path: when each room is entered, how long the walk between beats is, runs of the same kind."""
    p = J.p
    crit = next((q for q in J.paths.values() if q[0]["kind"] == "critical"), None)
    if crit is None or not p.o["beats"]:
        J.skip["pacing"] = "needs a walked critical path and beats"
        return
    o, pts, L, speed = crit
    q, rows, t, last = _dense(pts, 0.25), [], 0.0, None
    for i, (f, *x) in enumerate(q):
        r = p.room_at(f, x)
        if r and r["id"] != last:
            rows.append(dict(room=r["id"], use=r["use"], enter_s=round(t, 1), walk_s=0.0))
            last = r["id"]
        if i:
            dt = (math.dist(x, q[i - 1][1:]) if q[i - 1][0] == f else 0) / speed
            t += dt
            if rows:
                rows[-1]["walk_s"] = round(rows[-1]["walk_s"] + dt, 2)
    beats, seen, calm, kinds = {}, set(), 0.0, []
    for b in p.o["beats"]:
        beats.setdefault(b["room"], []).append(b)
    clock = 0.0
    for r in rows:
        r["enter_s"] = round(clock, 1)
        clock += r["walk_s"]
        b = beats.get(r["room"], []) if r["room"] not in seen else []
        seen.add(r["room"])
        calm = 0.0 if b else calm + r["walk_s"]
        if calm > LIMITS["calm_s"][0]:
            p.say("WARN", "PACE_EMPTY", f"{calm:.0f} s of walking up to {r['room']} without a beat", r["room"], value=calm, limit=LIMITS["calm_s"][0], unit="s", source=LIMITS["calm_s"][1], fix="add a view, a choice, a reward or a threat")
            calm = 0.0
        r["beats"] = [dict(id=k["id"], kind=k["kind"], intensity=k.get("intensity"), time_s=k.get("time_s")) for k in b]
        for k in b:
            clock += k.get("time_s") or 0
            kinds.append((k["kind"], r["room"]))
    for i in range(2, len(kinds)):
        if kinds[i][0] == kinds[i - 1][0] == kinds[i - 2][0] and (i == 2 or kinds[i - 3][0] != kinds[i][0]):
            p.say("WARN", "PACE_SAME", f"three {kinds[i][0]} beats in a row, up to {kinds[i][1]}", kinds[i][1], value=3, limit=2, source="pacing-and-encounters.md", fix="change one of them or put a rest between")
    J.M["pacing"] = rows
    J.did["pacing"] = f"{len(rows)} rooms, {len(kinds)} beats, {clock:.0f} s in total"
    lost = [b["room"] for b in p.o["beats"] if b["room"] not in seen]
    if lost:
        J.M["beats_off_path"] = lost


def clutter_class(P, poly, seed=1, sims=200):
    """How props are spread: (class, z of the nearest-neighbour distance, variance-to-mean ratio, mean ratio of random layouts).
    Baseline: the same number of props thrown at random at the same distances from the walls, so furniture along walls is not called clustered."""
    n = len(P)
    lo, hi = poly.min(0), poly.max(0)
    A = lay.area(poly)
    s = math.sqrt(A / 8000)
    g = np.stack(np.meshgrid(np.arange(lo[0] + s / 2, hi[0], s), np.arange(lo[1] + s / 2, hi[1], s)), -1).reshape(-1, 2)
    g = g[inside(g, poly)]
    dg, dp = rim(g, poly), rim(P, poly)
    order = np.argsort(dg)
    dg, g = dg[order], g[order]
    band = max(0.12 * math.sqrt(A / math.pi), 0.2)
    a, b = np.searchsorted(dg, dp - band), np.searchsorted(dg, dp + band)
    a, b = np.minimum(a, len(g) - 30), np.maximum(b, np.minimum(a + 30, len(g)))
    rng = np.random.default_rng(seed)
    tile = math.sqrt(3 * A / n)
    k = np.maximum(np.ceil((hi - lo) / tile).astype(int), 1)
    ground = np.bincount((np.minimum((g - lo) // tile, k - 1).astype(int) @ np.array([1, k[0]])), minlength=k.prod()) / len(g) * k.prod()

    def stat(Q):
        d = np.sqrt(((Q[:, None] - Q[None]) ** 2).sum(-1))
        d[np.arange(n), np.arange(n)] = np.inf
        c = np.bincount(np.minimum((Q - lo) // tile, k - 1).astype(int) @ np.array([1, k[0]]), minlength=k.prod())
        c = (c / np.maximum(ground, 1e-9))[ground > 0.4]
        return d.min(1).mean(), c.var() / max(c.mean(), 1e-9)
    base = np.array([stat(g[(a + rng.random(n) * (b - a)).astype(int)] + (rng.random((n, 2)) - 0.5) * s) for _ in range(sims)])
    m, v = stat(P)
    z = (m - base[:, 0].mean()) / max(base[:, 0].std(), 1e-9)
    lim = LIMITS["clutter_z"][0]
    return "even" if z > lim else "clustered" if z < -lim else "random", float(z), float(v), float(base[:, 1].mean())


def part_clutter(J):
    p = J.p
    rec, few = {}, 0
    for r in p.rooms:
        Q = np.array([q["at"] for q in p.items if q["lst"] == "props" and q["role"] == "dressing" and q["floor"] == r["floor"] and (p.room_at(r["floor"], q["at"]) or {}).get("id") == r["id"]]).reshape(-1, 2)
        if len(Q) < 8:
            few += len(Q) > 0
            continue
        kind, z, v, v0 = clutter_class(Q, r["P"])
        rec[r["id"]] = {"n": len(Q), "class": kind, "z": round(z, 1), "vmr": round(v, 2), "vmr_random": round(v0, 2)}
        if kind == "even":
            p.say("WARN", "CLUTTER_EVEN", f"room {r['id']}: {len(Q)} props are spread evenly like a pattern (z {z:+.1f}, random is within +-{LIMITS['clutter_z'][0]})", r["id"], value=z, limit=LIMITS["clutter_z"][0], source=LIMITS["clutter_z"][1],
                  fix="gather them into groups of 3-7 at walls, work places and corners, leave open floor between")
        elif kind == "random":
            p.say("INFO", "CLUTTER_RANDOM", f"room {r['id']}: {len(Q)} props lie like thrown at random (z {z:+.1f})", r["id"], value=z, limit=-LIMITS["clutter_z"][0], fix="group them by use, so that they tell what happened here")
    J.M["clutter"] = rec
    J.did["clutter"] = f"{len(rec)} rooms with 8 or more dressing props"
    if not rec:
        J.skip["clutter"] = "no room has 8 dressing props" + (f" ({few} rooms have fewer)" if few else "")


# ---------------------------------------------------------------------------------------------------- run
def run(level, out=None, only=None, pictures=True, quiet=False):
    """Check, walk and measure one level. Returns everything; files go to `out` when given."""
    t0 = time.time()
    p = lay.load(level)
    only = [q.strip() for q in only.split(",")] if isinstance(only, str) else only
    bad = [q for q in only or () if q not in PARTS]
    if bad:
        raise ValueError(f"unknown part {bad[0]!r}; parts: {', '.join(PARTS)}")
    lay.check(p)
    if not p.rooms:
        raise ValueError("no usable room in the file: " + "; ".join(q["msg"] for q in p.findings[:3]))
    J = Job(p) if only != ["clutter"] else None
    spent = {"load": round(time.time() - t0, 2)}
    if J is None:
        J = Job.__new__(Job)
        J.p, J.M, J.did, J.skip, J.paths = p, {}, {}, {}, {}
    for name in PARTS:
        if only and name not in only and not (name == "routes" and set(only) & {"cover", "pacing", "landmarks"}):
            continue
        t = time.time()
        globals()["part_" + name](J)
        spent[name] = round(time.time() - t, 2)
    if p.mode == "mp" or any(g["kind"] == "exit" for g in p.o["goals"]):
        _one_route(p)
    lay.rank(p.findings)
    r = lay.verdict(p)
    r["checked"] = {**r["checked"], **J.did}
    r["not_checked"] = J.skip
    r.update(name=p.name, graph=p.graph, rooms=[dict(id=q["id"], use=q["use"], floor=q["floor"], area=round(q["area"] / p.s ** 2, 2), clear_width=p.f(q["clear"], 2), height=p.f(q["h"], 2), reached=round(q.get("reached", 1.0), 3)) for q in p.rooms], **J.M)
    if out:
        os.makedirs(out, exist_ok=True)
        r["files"] = {"metrics": os.path.abspath(os.path.join(out, "metrics.json"))}
        if pictures and hasattr(J, "g"):
            t = time.time()
            r["files"]["plan"] = px.save(os.path.join(out, "plan.png"), lay.draw(p, r))
            r["files"]["analysis"] = px.save(os.path.join(out, "analysis.png"), analysis(J, r))
            spent["pictures"] = round(time.time() - t, 2)
    spent["total"] = round(time.time() - t0, 2)
    r["seconds"] = spent
    if out:
        with open(r["files"]["metrics"], "w", encoding="utf-8", newline="\n") as h:
            json.dump(r, h, indent=1, default=lay._plain)
    if not quiet:
        lay.report(p, f"{spent['total']} s")
        for q in r.get("paths", []):
            if not q["blocked"]:
                print(f"  path {q['id']}: {q['length']:g} {p.units}, {q['time_s']:g} s" + (f" (planned {q['planned_s']:g})" if q["planned_s"] else "") + (f", narrowest {q['width']['min']:g} away from doors" if q["width"] else ""))
        if "contact" in r:
            print(f"  first contact of the teams after {r['contact']['time_s']:g} s at {r['contact']['floor']} ({r['contact']['x']:g}, {r['contact']['y']:g})")
        for k, (ta, tb) in r.get("team_times", {}).items():
            print(f"  objective {k}: team a {ta:g} s, team b {tb:g} s")
        if r.get("sight", {}).get("longest"):
            print("  longest views: " + ", ".join(f"{q['length']:g} on {q['floor']}" for q in r["sight"]["longest"]) + f" {p.units}; one spot sees {100 * r['sight']['share_max']:.0f} % of its floor at most, {100 * r['sight']['share_median']:.0f} % usually")
        print(f"  rooms {p.graph['rooms']}, connections {p.graph['links']}, loops {p.graph['loops']}, single connections: {', '.join(p.graph['bridges']) or 'none'}")
        for k, v in J.skip.items():
            print(f"  NOT CHECKED {k}: {v}")
    return r


def _one_route(p):
    """Single connections between start and goal."""
    a = [p.room_at(o["floor"], o["at"]) for o in p.o["spawns"] if o.get("team", "player") in ("player", "a")]
    b = [p.room_at(o["floor"], o["at"]) for o in p.o["spawns"] if o.get("team") == "b"] if p.mode == "mp" else [p.room_at(o["floor"], o["at"]) for o in p.o["goals"] if o["kind"] == "exit"]
    if not a or not b or a[0] is None or b[0] is None or a[0]["id"] == b[0]["id"]:
        return
    ed = lay.edges(p, locked=True)

    def linked(skip):
        seen, todo = {a[0]["id"]}, [a[0]["id"]]
        while todo:
            x = todo.pop()
            for u, v, k, *_ in ed:
                if k != skip and x in (u, v):
                    y = v if x == u else u
                    if y not in seen:
                        seen.add(y)
                        todo.append(y)
        return b[0]["id"] in seen
    if not linked(None):
        return
    single = [q[2] for q in ed if not linked(q[2])]
    p.graph["single_way"] = single
    if single and p.mode == "mp":
        p.say("WARN", "ONE_ROUTE", f"every fight goes through {', '.join(single[:4])}: there is no second way", single[:4], fix="add a flank: shipped arenas have 2-4 separate ways between the teams")


def analysis(J, r):
    """Second sheet: how much of the floor each spot sees, all findings as numbered markers."""
    p = J.p

    def paint(cv, f):
        if f in getattr(J, "heat", {}):
            P, v, k = J.heat[f]
            top = max(float(v.max()), 1e-9)
            for x, c in zip(P, px.heat(v, 0, top)):
                cv.fill(lay.box(x, k, k), 0.25 * c + 0.75 * np.ones(3) * 0.35 + 0.35 * c)
    return lay.draw(p, r, analysis=paint)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("level")
    ap.add_argument("--out", help="folder for metrics.json, plan.png, analysis.png")
    ap.add_argument("--only", help="comma list of parts: " + ", ".join(PARTS))
    ap.add_argument("--no-pictures", dest="pictures", action="store_false")
    a = ap.parse_args(lay.argv())
    try:
        r = run(**vars(a))
    except Exception as e:  # one clear line instead of a traceback
        r = dict(ok=False, error=f"{type(e).__name__}: {e}")
        print("ERROR " + r["error"])
        lay.emit(r)
        sys.exit(1)
    lay.emit({k: v for k, v in r.items() if k in ("ok", "verdict", "counts", "units", "files", "seconds", "checked", "not_checked")} | {"findings": [[q["severity"], q["code"], q.get("ids", [])] for q in r["findings"][:40]]})
    sys.exit(0 if r["ok"] else 1)


if __name__ == "__main__":
    main()
