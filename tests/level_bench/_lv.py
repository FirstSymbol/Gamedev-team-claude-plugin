"""Constructors of the level bench: rooms, doors, clutter, seeded faults. Knows the file format, never imports the tools under test.

A level is a plain dict in the format level_layout/1. A fault is (kind, change, codes, where): `change` edits a copy of the clean level,
`codes` are the finding codes that count as a hit, `where` is an id or (floor, x, y, radius).
"""
import copy
import math

import numpy as np

LISTS = ("floors", "rooms", "walls", "blocks", "doors", "windows", "links", "cover", "props", "spawns", "goals", "landmarks", "nodes",
         "paths", "clear", "beats", "lights", "cameras")


class Level:
    def __init__(self, name, player=None, limits=None, mode="sp", wall=0.2, units="m"):
        p = dict(width=0.8, height=1.8, eye=1.6, crouch_eye=1.0, speed=4.0, sprint=6.0, jump=1.2, step=0.3, slope=45, fov=90)
        p.update(player or {})
        self.d = {"schema": "level_layout/1", "name": name, "units": units, "mode": mode, "player": p, "limits": dict(limits or {}),
                  "wall": {"thickness": wall}, **{k: [] for k in LISTS}}
        self.f = "F0"

    def add(self, lst, id, **k):  # noqa: A002
        self.d[lst].append({"id": id, "floor": k.pop("floor", self.f), **{a: b for a, b in k.items() if b is not None}})
        return self

    def floor(self, id, z, height):  # noqa: A002
        self.d["floors"].append({"id": id, "z": z, "height": height})
        self.f = id
        return self

    def room(self, id, x0, y0, x1, y1, use="room", **k):  # noqa: A002
        return self.add("rooms", id, rect=[x0, y0, x1, y1], use=use, **k)

    def poly(self, id, pts, use="room", **k):  # noqa: A002
        return self.add("rooms", id, poly=[list(p) for p in pts], use=use, **k)

    def door(self, id, x, y, w, h=2.2, **k):  # noqa: A002
        return self.add("doors", id, at=[x, y], width=w, height=h, **k)

    def win(self, id, x, y, w, h=1.2, sill=0.9, **k):  # noqa: A002
        return self.add("windows", id, at=[x, y], width=w, height=h, sill=sill, **k)

    def wall(self, id, a, b, **k):  # noqa: A002
        return self.add("walls", id, a=list(a), b=list(b), **k)

    def box(self, lst, id, x, y, sx, sy, sz, yaw=None, **k):  # noqa: A002
        return self.add(lst, id, at=[x, y], size=[sx, sy, sz], yaw=yaw, **k)

    def spawn(self, id, x, y, yaw=0, team="player", **k):  # noqa: A002
        return self.add("spawns", id, at=[x, y], yaw=yaw, team=team, **k)

    def goal(self, id, x, y, kind, **k):  # noqa: A002
        return self.add("goals", id, at=[x, y], kind=kind, **k)

    def node(self, id, x, y, kind="decision", **k):  # noqa: A002
        return self.add("nodes", id, at=[x, y], kind=kind, **k)

    def link(self, id, kind, a, b, width, **k):  # noqa: A002
        self.d["links"].append({"id": id, "kind": kind, "from": list(a), "to": list(b), "width": width, **k})
        return self

    def path(self, id, kind, via, time_s=None, **k):  # noqa: A002
        self.d["paths"].append({"id": id, "kind": kind, "via": list(via), **({"time_s": time_s} if time_s else {}), **k})
        return self

    def clear(self, id, x0, y0, x1, y1, why="", **k):  # noqa: A002
        return self.add("clear", id, rect=[x0, y0, x1, y1], why=why, **k)

    def beat(self, id, room, kind, intensity, time_s):  # noqa: A002
        self.d["beats"].append({"id": id, "room": room, "kind": kind, "intensity": intensity, "time_s": time_s})
        return self

    def cam(self, id, x, y, look, z=1.6, fov=75, **k):  # noqa: A002
        return self.add("cameras", id, at=[x, y], z=z, look=list(look), fov=fov, **k)

    def light(self, id, x, y, z, power, kelvin=4500, kind="point", **k):  # noqa: A002
        return self.add("lights", id, at=[x, y], z=z, kind=kind, power=power, kelvin=kelvin, **k)


# ------------------------------------------------------------------ clutter with a known class
def _inside(p, poly):
    x, y = p[..., 0], p[..., 1]
    r = np.zeros(x.shape, bool)
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        if ay != by:
            r ^= ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / (by - ay) + ax)
    return r


def _edge(p, poly):
    d = np.full(p.shape[:-1], 1e9)
    for a, b in zip(poly, poly[1:] + poly[:1]):
        a, b = np.array(a, float), np.array(b, float)
        t = np.clip(((p - a) @ (b - a)) / max((b - a) @ (b - a), 1e-12), 0, 1)
        d = np.minimum(d, np.linalg.norm(p - a - t[..., None] * (b - a), axis=-1))
    return d


def points(poly, n, kind, seed, keep_out=(), margin=0.35, gap=0.42, spread=0.42):
    """n points in a polygon: 'cluster' (groups of 3-7 hugging walls), 'even' (jittered hexagonal grid) or 'random'."""
    g = np.random.default_rng(seed)
    poly = [list(map(float, q)) for q in poly]
    lo, hi = np.min(poly, 0), np.max(poly, 0)

    def free(p):
        ok = _inside(p, poly) & (_edge(p, poly) >= margin)
        for (x, y, r) in keep_out:
            ok &= np.hypot(p[..., 0] - x, p[..., 1] - y) >= r
        return ok
    if kind == "even":
        s = math.sqrt((hi - lo).prod() / n) * 1.25
        while s > 0.05:
            rows = []
            for j, y in enumerate(np.arange(lo[1], hi[1] + s, s * 0.866)):
                xs = np.arange(lo[0] + (s / 2 if j % 2 else 0), hi[0] + s, s)
                rows.append(np.stack([xs, np.full(len(xs), y)], -1))
            p = np.concatenate(rows) + g.normal(0, 0.06 * s, (sum(map(len, rows)), 2))
            p = p[free(p)]
            if len(p) >= n:
                return p[np.sort(g.choice(len(p), n, replace=False))] if len(p) > 1.15 * n else p[:n]
            s *= 0.97
        raise ValueError("no room for even clutter")
    out, tries, centre, left, sep = [], 0, None, 0, 2.0
    while len(out) < n:
        tries += 1
        if tries > 200000:
            raise ValueError(f"no room for {kind} clutter: {len(out)} of {n}")
        if kind == "random":
            p = lo + g.random(2) * (hi - lo)
        else:
            if left <= 0:
                c = lo + g.random((400, 2)) * (hi - lo)
                c = c[free(c)]
                c = c[_edge(c, poly) < margin + 0.8]
                if len(out):
                    c = c[np.min(np.linalg.norm(c[:, None] - np.array(out)[None], axis=-1), 1) > sep] if len(c) else c
                if not len(c):
                    sep = max(sep * 0.97, 0.5)
                    continue
                centre, left = c[0], int(g.integers(3, 8))
            p = centre + g.normal(0, spread, 2)
        if free(p[None])[0] and (not out or np.min(np.linalg.norm(np.array(out) - p, axis=-1)) > gap):
            out.append(p)
            left -= 1
    return np.array(out)


def clutter(d, room, n, kind, seed, keep_out=(), prefix="k", size=(0.15, 0.34), **kw):
    """Replace the dressing of `room` by n small boxes (no collision) with a known distribution class."""
    r = next(q for q in d["rooms"] if q["id"] == room)
    x = r.get("rect")
    poly = [[x[0], x[1]], [x[2], x[1]], [x[2], x[3]], [x[0], x[3]]] if x else r["poly"]
    d["props"] = [p for p in d["props"] if p.get("room") != room]
    g = np.random.default_rng(seed + 99)
    for i, (px, py) in enumerate(points(poly, n, kind, seed, keep_out, **kw)):
        s = g.uniform(*size, 3)
        d["props"].append({"id": f"{prefix}_{room}_{i}", "floor": r["floor"], "room": room, "at": [round(float(px), 3), round(float(py), 3)],
                           "size": [round(float(v), 3) for v in s], "yaw": round(float(g.uniform(0, 360)), 1), "solid": False, "role": "dressing"})
    return d


# ------------------------------------------------------------------ editing
def get(d, id):  # noqa: A002
    for k in LISTS:
        for o in d[k]:
            if o["id"] == id:
                return o
    raise KeyError(id)


def put(d, id, **k):  # noqa: A002
    get(d, id).update(k)


def drop(d, *ids):
    for i in ids:
        get(d, i)
    for k in LISTS:
        d[k] = [o for o in d[k] if o["id"] not in ids]
    for p in d["paths"]:
        p["via"] = [v for v in p["via"] if v not in ids]


def new(d, lst, **k):
    d[lst].append({"floor": d["floors"][0]["id"], **k} if lst not in ("paths", "beats", "links") else k)


def faulty(clean, change):
    d = copy.deepcopy(clean)
    change(d)
    return d


# ------------------------------------------------------------------ moving a finished level (hold-out: rotation, offset, units)
def transform(d, deg=0.0, dx=0.0, dy=0.0, scale=1.0, units=None):
    """Rotate about the origin, scale, then shift. Positions become polygons; yaw follows. `scale` with `units` keeps the real size."""
    d = copy.deepcopy(d)
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))

    def P(p):
        return [round((c * p[0] - s * p[1]) * scale + dx, 6), round((s * p[0] + c * p[1]) * scale + dy, 6), *[round(v * scale, 6) for v in p[2:]]]

    def S(o, *keys):
        for k in keys:
            if isinstance(o.get(k), (int, float)) and not isinstance(o.get(k), bool):
                o[k] = round(o[k] * scale, 6)
    for lst in LISTS:
        for o in d[lst]:
            for k in ("at", "a", "b", "look"):
                if k in o:
                    o[k] = P(o[k])
            if "rect" in o:
                x0, y0, x1, y1 = o.pop("rect")
                o["poly"] = [P(p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            elif "poly" in o:
                o["poly"] = [P(p) for p in o["poly"]]
            for k in ("from", "to"):
                if k in o:
                    o[k] = [o[k][0], *P(o[k][1:])]
            if "size" in o:
                o["size"] = [round(v * scale, 6) for v in o["size"]]
            if lst in ("cover", "props", "blocks", "landmarks", "spawns", "goals") and deg:
                o["yaw"] = round((o.get("yaw") or 0) + deg, 6)
            S(o, "width", "height", "sill", "z", "thickness", "r", "riser")
    d["wall"]["thickness"] = round(d["wall"]["thickness"] * scale, 6)
    for k in ("width", "height", "eye", "crouch_eye", "speed", "sprint", "jump", "step"):
        d["player"][k] = round(d["player"][k] * scale, 6)
    for k, v in d["limits"].items():
        if k in ("sight_max", "cover_gap", "route_width"):
            d["limits"][k] = round(v * scale, 6)
    if units:
        d["units"] = units
    return d
