"""LEVEL LAYOUT: one JSON file per level (rooms, doors, stairs, cover, spawns, goals, routes): start it, check it, draw it, compare it.

numpy only: host Python, or Blender's (blender -b -P layout.py -- check level.json). Every command < 3 s.
  python layout.py init  --out level.json [--name N]                                               a small correct level to edit
  python layout.py check level.json                  plan errors, worst first, exit 1 on a FAIL; then run level_metrics.py, it walks the level
  python layout.py draw  level.json --out plan.png [--metrics metrics.json]                        the plan a person approves
  python layout.py diff  old.json new.json                                                         what was added, removed, moved and by how much
  python: import layout; p = layout.load("level.json"); layout.check(p); p.findings -> [{severity, code, ids, floor, x, y, value, limit, source, msg, fix}]

FILE "level_layout/1": lengths in `units` (m cm mm ft in), x right, y up on the plan, z up, yaw in degrees counter-clockwise from +x.
Ids are unique over the file (paths and beats have their own names); `floor` may be left out when there is only one.
Room outlines run along the MIDDLE of the walls: neighbours share an edge and get one wall; clear width = outline - wall thickness.
 {"schema":"level_layout/1","name":"..","units":"m","mode":"sp|mp",
  "player":{"width":0.8,"height":1.8,"eye":1.65,"crouch_eye":1.0,"speed":4,"sprint":6,"jump":1.2,"step":0.3,"slope":45,"fov":90},  <- measure it
  "limits":{"sight_max":40,"cover_gap":9},           promises of this level; a broken promise is a FAIL, a broken default only a WARN
            also route_width, see_share_max (0-1); mode mp: team_gap_s, contact_s [from, to]
  "wall":{"thickness":0.2}, "floors":[{"id":"F0","z":0,"height":3}],
  "rooms":[{"id","floor","rect":[x0,y0,x1,y1]|"poly":[[x,y]..],"use":"start|corridor|combat|explore|calm|hub|reward|secret|puzzle|story|safe|shop|exit",
            "height","thickness","walls":true|false|[edge numbers],"ceiling":true,"open_to":["room without a wall between"]}],
  "walls":[{"id","floor","a":[x,y],"b":[x,y],"thickness","height"}],                  free-standing walls and screens
  "blocks":[{"id","floor","rect"|"poly"|"at"+"size":[sx,sy,sz]+"yaw","height"}],      buildings, pillars, rock: solid, not cover
  "doors":[{"id","floor","at":[x,y],"width","height","state":"open|closed|locked","key":"goal id","gap":true}],   `at` lies on a wall; gap = full height
  "windows":[{"id","floor","at","width","height","sill"}],
  "links":[{"id","kind":"stairs|ramp|ladder|lift|drop","from":["F0",x,y],"to":["F1",x,y],"width","one_way"}],      from/to = middle of the first and last step
  "cover":[{"id","floor","at","size":[sx,sy,sz],"yaw"}], "landmarks":[{same}], "props":[{same or "r"+"height","solid":true,"role":"dressing|fixture|interactable"}],
  "spawns":[{"id","floor","at","yaw","team":"player|enemy|a|b"}], "goals":[{"id","floor","at","kind":"exit|objective|reward|key|story|checkpoint"}],
  "nodes":[{"id","floor","at","kind":"decision|turn|view","sees":["landmark"]}],      places where the player chooses a way
  "paths":[{"id","kind":"critical|optional|flank","via":[ids or [floor,x,y]],"time_s"}], "clear":[{"id","floor","rect","why"}],
  "beats":[{"id","room","kind":"combat|calm|reward|puzzle|story|explore","intensity":0-10,"time_s"}],
  "lights":[{"id","floor","at","z","kind":"point|spot|area|sun","power","kelvin","yaw","pitch"}], "cameras":[{"id","floor","at","z","look":[x,y,z],"fov"}]}
"""
import argparse
import copy
import difflib
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "blender-mcp", "scripts"))
import _pix as px  # noqa: E402

SCHEMA = "level_layout/1"
UNITS = {"m": 1.0, "cm": 0.01, "mm": 0.001, "ft": 0.3048, "in": 0.0254}
PLAYER = dict(width=0.8, height=1.8, eye=1.65, crouch_eye=1.0, speed=4.0, sprint=6.0, jump=1.2, step=0.3, slope=45.0, fov=90.0)
FIELDS = {       # ! = required
    "floors": "id! z! height! name", "rooms": "id! floor! rect poly use height thickness walls ceiling open_to",
    "walls": "id! floor! a! b! thickness height", "blocks": "id! floor! rect poly at size r yaw z height solid see_through",
    "doors": "id! floor! at! width! height state key gap", "windows": "id! floor! at! width! height! sill!",
    "links": "id! kind! from! to! width! one_way", "cover": "id! floor! at! size r height yaw z solid see_through",
    "props": "id! floor! at! size r height yaw z solid see_through role room", "spawns": "id! floor! at! yaw team fov",
    "goals": "id! floor! at! kind! size yaw", "landmarks": "id! floor! at! size r height yaw z solid see_through", "nodes": "id! floor! at! kind yaw sees",
    "paths": "id! kind! via! time_s speed", "clear": "id! floor! rect poly at size yaw why", "beats": "id! room! kind! intensity time_s",
    "lights": "id! floor! at! z! kind! power! kelvin color radius size yaw pitch state", "cameras": "id! floor! at! z look yaw pitch fov kind state"}
LISTS = tuple(FIELDS)
TOP = ("schema", "name", "units", "mode", "player", "limits", "wall", "note", *LISTS)
LEN = {"z", "height", "width", "sill", "thickness", "r", "radius", "speed"}
ENUM = {"use": "start corridor combat explore calm hub reward secret puzzle story safe shop exit yard room", "state": "open closed locked",
        "links.kind": "stairs ramp ladder lift drop", "goals.kind": "exit objective reward key story checkpoint", "nodes.kind": "decision turn view",
        "paths.kind": "critical optional flank", "team": "player enemy a b", "role": "dressing fixture interactable hero"}
PROMISES = ("sight_max", "cover_gap", "route_width", "see_share_max", "team_gap_s", "contact_s")
PURPOSE = {"start", "exit", "reward", "secret", "puzzle", "story", "safe", "shop", "combat"}      # a room of these uses may be a dead end
EPS = 1e-3
# limits for a 1.8 m tall player; everything is scaled to that height first. (value, origin)
BOOK = "book.leveldesignbook.com/process/blockout/metrics"
LIMITS = {
    "door_spare": (0.30, "proposal from 1.10-1.40 m doors at 0.6-0.8 m capsules"), "head_spare": (0.20, "proposal"),
    "passage": (2.0, "two agents pass: " + BOOK), "ceiling_min": (2.2, "Arma Reforger, code 2.03-2.29 m"),
    "stair_warn": (38.0, "30-35 deg usual, " + BOOK), "stair_fail": (45.0, "steeper than any walkable limit, Source engine 45.6 deg"), "tread_min": (0.22, "code 0.28 m"),
    "ramp_warn": (30.0, "nothing between 30 and 45 deg, Uncharted 4, 80.lv"), "door_zone": (1.2, "world-building-unity.md"),
    "cover_low": ((0.90, 1.25), "Uncharted 4 low cover, 80.lv"), "cover_high": (1.75, "Uncharted 4 high cover, 80.lv"),
    "slab_min": (0.10, "proposal; 0.3 m usual")}


# ---------------------------------------------------------------------------------------------------- plane geometry
def area(p):
    return 0.5 * float(p[:, 0] @ np.roll(p[:, 1], -1) - p[:, 1] @ np.roll(p[:, 0], -1))


def cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def inside(P, poly):
    """Even-odd test for points (..., 2)."""
    x, y = P[..., 0], P[..., 1]
    r = np.zeros(x.shape, bool)
    for (ax, ay), (bx, by) in zip(poly, np.roll(poly, -1, 0)):
        if ay != by:
            r ^= ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / (by - ay) + ax)
    return r


def rim(P, poly, close=True):
    """Distance of points (..., 2) to an outline."""
    d = np.full(P.shape[:-1], np.inf)
    for a, b in zip(poly, np.roll(poly, -1, 0) if close else poly[1:]):
        u = b - a
        q = P - a
        t = np.clip((q @ u) / max(float(u @ u), 1e-18), 0, 1)
        d = np.minimum(d, np.hypot(q[..., 0] - t * u[0], q[..., 1] - t * u[1]))
    return d


def cut(p, n, c):
    """Part of a convex polygon with n.x <= c."""
    if not len(p):
        return p
    d = p @ np.asarray(n, float) - c
    out = []
    for i in range(len(p)):
        j = (i + 1) % len(p)
        if d[i] <= 0:
            out.append(p[i])
        if (d[i] < 0 < d[j]) or (d[j] < 0 < d[i]):
            out.append(p[i] + (p[j] - p[i]) * d[i] / (d[i] - d[j]))
    return np.array(out).reshape(-1, 2)


def tidy(p, eps=1e-6):
    """Without repeated and collinear points, counter-clockwise."""
    p = np.asarray(p, float).reshape(-1, 2)
    p = p if area(p) >= 0 else p[::-1]
    keep = True
    while keep and len(p) > 3:
        a, b = p - np.roll(p, 1, 0), np.roll(p, -1, 0) - p
        la, lb = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
        bad = (la < eps) | (np.abs(cross(a, b)) < eps * np.maximum(la + lb, eps))
        keep = bad.any()
        if keep:
            p = np.delete(p, int(np.argmax(bad)), 0)
    return p


def convex_parts(p):
    """A convex polygon stays whole, any other is split into triangles (ears)."""
    p = tidy(p)
    e = np.roll(p, -1, 0) - p
    if (cross(e, np.roll(e, -1, 0)) > -1e-9).all():
        return [p]
    out, idx = [], list(range(len(p)))
    while len(idx) > 3:
        for k in range(len(idx)):
            a, b, c = p[idx[k - 1]], p[idx[k]], p[idx[(k + 1) % len(idx)]]
            if cross(b - a, c - b) <= 1e-12:
                continue
            q = p[[i for i in idx if i not in (idx[k - 1], idx[k], idx[(k + 1) % len(idx)])]]
            if len(q) and ((cross(b - a, q - a) > -1e-12) & (cross(c - b, q - b) > -1e-12) & (cross(a - c, q - c) > -1e-12)).any():
                continue
            out.append(np.array([a, b, c]))
            idx.pop(k)
            break
        else:
            return out + [p[idx]]
    return out + [p[idx]]


def common_area(A, B):
    """Area shared by two polygons."""
    if (A.max(0) < B.min(0)).any() or (B.max(0) < A.min(0)).any():
        return 0.0
    s = 0.0
    for a in convex_parts(A):
        for b in convex_parts(B):
            q = a
            for i in range(len(b)):
                e = b[(i + 1) % len(b)] - b[i]
                q = cut(q, (e[1], -e[0]), float(e[1] * b[i][0] - e[0] * b[i][1]))
                if len(q) < 3:
                    break
            s += area(q) if len(q) > 2 else 0.0
    return s


def gap(A, B):
    """(distance, point on A, point on B) of two convex polygons; 0 when they touch."""
    best = (np.inf, None, None)
    for P, Q, swap in ((A, B, False), (B, A, True)):
        u = np.roll(Q, -1, 0) - Q
        t = np.clip(((P[:, None] - Q) * u).sum(-1) / np.maximum((u * u).sum(-1), 1e-18), 0, 1)
        c = Q + t[..., None] * u
        d = np.linalg.norm(P[:, None] - c, axis=-1)
        i, j = np.unravel_index(d.argmin(), d.shape)
        if d[i, j] < best[0]:
            best = (float(d[i, j]), c[i, j], P[i]) if swap else (float(d[i, j]), P[i], c[i, j])
    for Q in (A, B):
        e = np.roll(Q, -1, 0) - Q
        n = np.stack([e[:, 1], -e[:, 0]], -1)
        if ((A @ n.T).min(0) >= (B @ n.T).max(0) - 1e-12).any() or ((B @ n.T).min(0) >= (A @ n.T).max(0) - 1e-12).any():
            return best
    return 0.0, best[1], best[2]


def box(at, sx, sy, yaw=0.0):
    a = math.radians(yaw or 0)
    u, v = np.array([math.cos(a), math.sin(a)]) * sx / 2, np.array([-math.sin(a), math.cos(a)]) * sy / 2
    c = np.asarray(at, float)[:2]
    return np.array([c - u - v, c + u - v, c + u + v, c - u + v])


def disc(at, r, n=32):
    t = np.arange(n) * 2 * np.pi / n
    return np.asarray(at, float)[:2] + r * np.stack([np.cos(t), np.sin(t)], -1)


def strip(a, b, w):
    """Rectangle of width w along a -> b."""
    u = (b - a) / max(float(np.linalg.norm(b - a)), 1e-12)
    n = np.array([-u[1], u[0]]) * w / 2
    return np.array([a - n, b - n, b + n, a + n])


# ---------------------------------------------------------------------------------------------------- reading the file
class Plan:
    """A loaded level. Lengths are scaled so that the player is 1.8 m tall (one set of limits fits every scale); f() turns them back into file units."""

    def __init__(self):
        self.findings, self.rooms, self.walls, self.openings, self.links, self.items, self.solids, self.opened = [], [], [], [], [], [], [], []
        self.floors, self.pos, self.kind = {}, {}, {}

    def f(self, v, n=3):
        return None if v is None else round(float(v) / self.s, n)

    def m(self, v):
        """Length as text in metres."""
        return f"{float(v) / self.s * self.k:.2f} m"

    def say(self, sev, code, msg, ids=(), floor=None, at=None, value=None, limit=None, unit=None, source=None, fix=None):
        ids = [ids] if isinstance(ids, str) else [i for i in ids if i]
        if at is None and ids and ids[0] in self.pos:
            floor, at = floor or self.pos[ids[0]][0], self.pos[ids[0]][1]
        q = dict(severity=sev, code=code, ids=ids, floor=floor, x=self.f(at[0]) if at is not None else None, y=self.f(at[1]) if at is not None else None,
                 value=round(float(value), 3) if value is not None else None, limit=limit if limit is None or isinstance(limit, (list, tuple, str)) else round(float(limit), 3),
                 unit=unit, source=source, msg=msg, fix=fix)
        self.findings.append({k: v for k, v in q.items() if v not in (None, [], "")})

    def room_at(self, floor, p):
        """Smallest room of the floor that holds the point (a shed inside a yard wins over the yard)."""
        q = [r for r in self.rooms if r["floor"] == floor and inside(np.asarray(p, float)[:2], r["P"])]
        return min(q, key=lambda r: r["area"]) if q else None

    def room(self, id):  # noqa: A002
        return next((r for r in self.rooms if r["id"] == id), None)


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _pt(v, n=2):
    return isinstance(v, (list, tuple)) and len(v) >= n and all(_num(q) for q in v)


def _shape_ok(o, lst):
    if "rect" in o:
        return _pt(o["rect"], 4) and o["rect"][2] > o["rect"][0] and o["rect"][3] > o["rect"][1], "rect must be [x0, y0, x1, y1] with x1 > x0 and y1 > y0"
    if "poly" in o:
        return isinstance(o["poly"], list) and len(o["poly"]) > 2 and all(_pt(q) for q in o["poly"]), "poly must be 3 or more [x, y] points"
    if lst in ("rooms",):
        return False, "needs rect or poly"
    if "r" in o:
        return _num(o["r"]) and o["r"] > 0 and (lst != "blocks" or _pt(o.get("at"))), "r must be a positive number and needs `at`"
    n = 2 if lst in ("blocks", "clear") else 3
    return _pt(o.get("at")) and _pt(o.get("size"), n) and min(o["size"][:n]) > 0, f"needs at [x, y] and size with {n} positive numbers"


def load(src, real=False):
    """JSON path or dict -> Plan with walls, openings, solids and the room graph built. real=True keeps metres (for building geometry)."""
    if isinstance(src, dict):
        d = copy.deepcopy(src)
    else:
        with open(src, encoding="utf-8-sig") as h:
            try:
                d = json.load(h)
            except json.JSONDecodeError as e:
                raise ValueError(f"{src} is not valid JSON: {e.msg} at line {e.lineno}, column {e.colno}") from None
    if not isinstance(d, dict):
        raise ValueError("the level file must be one JSON object")
    p = Plan()
    p.d, p.name = d, str(d.get("name") or "level")
    if d.get("schema") != SCHEMA:
        p.say("FAIL", "SCHEMA", f"schema is {d.get('schema')!r}", fix=f'write "schema": "{SCHEMA}"')
    if d.get("units", "m") not in UNITS:
        raise ValueError(f"units {d.get('units')!r} unknown; use one of {', '.join(UNITS)}")
    p.units = d.get("units", "m")
    p.k = UNITS[p.units]
    for k in d:
        if k not in TOP:
            _unknown(p, k, TOP, "the file")
    for k in LISTS:
        if not isinstance(d.setdefault(k, []), list):
            raise ValueError(f"{k} must be a list")
    pl = {k: v / (p.k if k not in ("slope", "fov") else 1) for k, v in PLAYER.items()}
    given = d.get("player") or {}
    for k, v in given.items():
        if k not in PLAYER and k not in ("note", "gap", "crouch"):
            _unknown(p, k, PLAYER, "player")
        elif k in PLAYER and not (_num(v) and v > 0):
            raise ValueError(f"player.{k} must be a positive number")
    if "height" in given:
        pl["eye"], pl["crouch_eye"] = 0.917 * given["height"], 0.556 * given["height"]
    pl.update({k: v for k, v in given.items() if k in PLAYER})
    miss = [k for k in ("width", "height", "eye", "speed") if k not in given]
    if miss:
        p.say("WARN", "PLAYER_DEFAULT", f"player {', '.join(miss)} not given, defaults used", fix="measure the real controller: every width and time depends on it")
    if not pl["crouch_eye"] < pl["eye"] < pl["height"]:
        p.say("FAIL", "PLAYER", "player needs crouch_eye < eye < height", fix="correct the player block")
    tall = pl["height"] * p.k
    if not 1.0 <= tall <= 3.0:
        p.say("WARN", "UNITS", f"the player is {tall:g} m tall", value=tall, limit=[1.0, 3.0], unit="m", fix="check `units`; if the scale is intended ignore this, all limits follow the player height")
    p.s = p.k if real else 1.8 / pl["height"]
    p.u = tall / 1.8 if real else 1.0          # size of one "human metre" in internal units
    p.player = {k: v * p.s if k not in ("slope", "fov") else v for k, v in pl.items()}
    p.limits = {k: (v * p.s if _num(v) and k in ("sight_max", "cover_gap", "route_width") else v) for k, v in (d.get("limits") or {}).items()}
    for k in p.limits:
        if k not in PROMISES:
            _unknown(p, k, PROMISES, "limits")
    p.mode = d.get("mode", "sp")
    p.t = float((d.get("wall") or {}).get("thickness", 0.2 / p.k)) * p.s
    seen = {}
    p.o = {k: [] for k in LISTS}
    for lst in LISTS:
        for i, o in enumerate(d[lst]):
            q = _read(p, lst, i, o, seen)
            if q is not None:
                p.o[lst].append(q)
    for o in sorted(p.o["floors"], key=lambda o: o["z"]):
        p.floors[o["id"]] = o
    if not p.floors:
        raise ValueError("no usable floor: add \"floors\":[{\"id\":\"F0\",\"z\":0,\"height\":3}]")
    for lst in LISTS:
        if "floor!" in FIELDS[lst]:
            for o in p.o[lst][:]:
                if o["floor"] not in p.floors:
                    p.say("FAIL", "NO_FLOOR", f"{o['id']} is on floor {o['floor']!r}, the file has {', '.join(p.floors)}", o["id"], fix="correct the floor id")
                    p.o[lst].remove(o)
    _rooms(p)
    _walls(p)
    _openings(p)
    _links(p)
    _items(p)
    _solids(p)
    for lst in ("spawns", "goals", "nodes", "lights", "cameras"):
        for o in p.o[lst]:
            p.pos[o["id"]] = (o["floor"], o["at"][:2])
    return p


def _unknown(p, k, known, where):
    near = difflib.get_close_matches(k, [q.rstrip("!") for q in known], 1)
    p.say("WARN", "FIELD", f"unknown field {k!r} in {where} is ignored", fix=f"did you mean {near[0]!r}?" if near else "remove it, or put text into `note`")


def _read(p, lst, i, o, seen):
    """One list entry -> validated copy in internal lengths, None when it cannot be used."""
    where = f"{lst}[{i}]"
    if not isinstance(o, dict):
        p.say("FAIL", "SCHEMA", f"{where} is not an object")
        return None
    spec = FIELDS[lst].split()
    known = {f.rstrip("!") for f in spec} | {"note", "name"}
    o = dict(o)
    if "floor!" in spec and "floor" not in o and len(p.d["floors"]) == 1:
        o["floor"] = p.d["floors"][0].get("id")
    miss = [f[:-1] for f in spec if f.endswith("!") and f[:-1] not in o]
    name = str(o.get("id", where))
    if miss:
        p.say("FAIL", "SCHEMA", f"{where} ({name}) has no {', '.join(miss)}", fix="add " + ", ".join(miss))
        return None
    space = lst if lst in ("paths", "beats") else ""
    if (space, name) in seen:
        p.say("FAIL", "DUP_ID", f"id {name!r} is used in {seen[space, name]} and {where}", name, fix="give every thing its own id")
        return None
    seen[space, name] = where
    o["id"] = name
    for k in list(o):
        if k not in known:
            _unknown(p, k, known, name)
        elif k in LEN | {"yaw", "pitch", "fov", "time_s", "intensity", "power", "kelvin"} and not _num(o[k]):
            p.say("FAIL", "SCHEMA", f"{name}.{k} must be a number", name)
            return None
        elif k in ("width", "height", "thickness", "r") and o[k] <= 0:
            p.say("FAIL", "SCHEMA", f"{name}.{k} must be positive", name)
            return None
        en = ENUM.get(f"{lst}.{k}") or ENUM.get(k)
        if en and o[k] not in en.split():
            near = difflib.get_close_matches(str(o[k]), en.split(), 1)
            hard = k in ("kind", "state")
            p.say("FAIL" if hard else "WARN", "VALUE", f"{name}.{k} is {o[k]!r}, known: {en.replace(' ', ', ')}", name, fix=f"did you mean {near[0]!r}?" if near else None)
            if hard:
                return None
    for k in ("at", "a", "b", "look"):
        if k in o:
            if not _pt(o[k]):
                p.say("FAIL", "SCHEMA", f"{name}.{k} must be [x, y]", name)
                return None
            o[k] = np.array(o[k], float) * p.s
    if lst in ("rooms", "blocks", "cover", "props", "landmarks", "clear"):
        ok, why = _shape_ok(d := {**o, **({"at": list(o["at"])} if "at" in o else {})}, lst)
        if ok and lst in ("blocks", "cover", "props", "landmarks") and "height" not in d and ("size" not in d or len(d["size"]) < 3 or not _num(d["size"][2]) or d["size"][2] <= 0):
            ok, why = False, "has no height: add height, or a third number in size"
        if not ok:
            p.say("FAIL", "SCHEMA", f"{name}: {why}", name)
            return None
    for k in ("rect", "size"):
        if k in o:
            o[k] = [v * p.s for v in o[k]]
    if "poly" in o:
        o["poly"] = [[q[0] * p.s, q[1] * p.s] for q in o["poly"]]
    for k in ("from", "to"):
        if k in o:
            if not (isinstance(o[k], (list, tuple)) and len(o[k]) == 3 and _num(o[k][1]) and _num(o[k][2])):
                p.say("FAIL", "SCHEMA", f"{name}.{k} must be [floor, x, y]", name)
                return None
            o[k] = (str(o[k][0]), np.array(o[k][1:], float) * p.s)
    for k in LEN & set(o):
        o[k] = o[k] * p.s
    if lst == "beats" and _num(o.get("intensity")) and not 0 <= o["intensity"] <= 10:
        p.say("WARN", "VALUE", f"{name}.intensity {o['intensity']} is outside 0-10", name)
    if not space:
        p.kind[name] = lst
    return o


def shape(o):
    if "rect" in o:
        x0, y0, x1, y1 = o["rect"][:4]
        return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float)
    if "poly" in o:
        return tidy(o["poly"])
    return disc(o["at"], o["r"]) if "r" in o else box(o["at"], o["size"][0], o["size"][1], o.get("yaw"))


def _crossed(P):
    """Point where an outline crosses itself, or None."""
    n = len(P)
    for i in range(n):
        a, b = P[i], P[(i + 1) % n]
        for j in range(i + 2, n - (i == 0)):
            c, d = P[j], P[(j + 1) % n]
            if cross(b - a, c - a) * cross(b - a, d - a) < 0 and cross(d - c, a - c) * cross(d - c, b - c) < 0:
                return a + (b - a) * cross(d - c, c - a) / cross(d - c, b - a)
    return None


def _rooms(p):
    for o in p.o["rooms"]:
        P = shape(o)
        x = _crossed(P)
        fl = p.floors[o["floor"]]
        if x is not None or abs(area(P)) < 0.25 * p.u ** 2:
            p.say("FAIL", "ROOM_POLY", f"room {o['id']}: outline " + ("crosses itself" if x is not None else "has almost no area"), o["id"], o["floor"], P.mean(0) if x is None else x,
                  fix="list the corners in order around the room")
            continue
        r = dict(o, P=P, area=area(P), z=fl["z"], h=o.get("height") or fl["height"], t=o.get("thickness") or p.t, use=o.get("use", "room"), ceiling=o.get("ceiling", True) is not False,
                 walls=o.get("walls", True), open_to=o.get("open_to") or [])
        c = P.mean(0)
        r["mid"] = c if inside(c, P) else max((q.mean(0) for q in convex_parts(P)), key=lambda q: float(rim(q, P)))
        p.rooms.append(r)
        p.pos[r["id"]] = (r["floor"], r["mid"])
    ids = {r["id"] for r in p.rooms}
    for r in p.rooms:
        for q in r["open_to"]:
            if q not in ids:
                p.say("FAIL", "NO_REF", f"room {r['id']} is open_to {q!r}, which does not exist", r["id"], fix="correct the room id")


# ---------------------------------------------------------------------------------------------------- walls from room outlines
def _walls(p):
    """Room edges and free walls of a floor -> one wall per stretch between two rooms, mitred where walls meet."""
    e = EPS * p.u
    for fl in p.floors:
        seg = []
        for r in p.rooms:
            if r["floor"] == fl and r["walls"] is not False:
                for i in range(len(r["P"])):
                    if r["walls"] is True or i in r["walls"]:
                        seg.append((r["P"][i], r["P"][(i + 1) % len(r["P"])], r["t"], r["h"], None))
        for w in p.o["walls"]:
            if w["floor"] == fl:
                if np.linalg.norm(w["b"][:2] - w["a"][:2]) < 10 * e:
                    p.say("FAIL", "SCHEMA", f"wall {w['id']} has no length", w["id"], fl, w["a"])
                    continue
                seg.append((w["a"][:2], w["b"][:2], w.get("thickness") or p.t, w.get("height") or p.floors[fl]["height"], w["id"]))
        if not seg:
            continue
        ends = np.array([s[0] for s in seg] + [s[1] for s in seg])
        for i in range(len(ends)):                  # snap almost equal corners
            k = int(np.argmax(np.linalg.norm(ends[:i + 1] - ends[i], axis=1) < 2 * e))
            ends[i] = ends[k]
        n = len(seg)
        nodes, piece = [], {}

        def node(q):
            for i, w in enumerate(nodes):
                if abs(w[0] - q[0]) < 3 * e and abs(w[1] - q[1]) < 3 * e:
                    return i
            nodes.append(q)
            return len(nodes) - 1
        for i, s in enumerate(seg):
            a, b = ends[i], ends[n + i]
            L = float(np.linalg.norm(b - a))
            u = (b - a) / L
            q = ends - a
            t = q @ u
            at = [0.0, L, *t[(np.abs(cross(u, q)) < 2 * e) & (t > 3 * e) & (t < L - 3 * e)]]
            for j in range(n):                      # walls that cross in the middle
                if j != i:
                    c, v = ends[j], ends[n + j] - ends[j]
                    k = cross(u, v)
                    if abs(k) > 1e-9:
                        s0, s1 = cross(c - a, v) / k, cross(c - a, u) / k
                        if 3 * e < s0 < L - 3 * e and 0 < s1 < 1:
                            at.append(float(s0))
            at = sorted(at)
            at = [at[0]] + [y for x, y in zip(at, at[1:]) if y - x > 3 * e]
            for s0, s1 in zip(at, at[1:]):
                m0, m1 = node(a + u * s0), node(a + u * s1)
                if m0 == m1:
                    continue
                w = piece.setdefault((min(m0, m1), max(m0, m1)), dict(n=(m0, m1), t=0.0, h=0.0, free=None))
                w["t"], w["h"], w["free"] = max(w["t"], s[2]), max(w["h"], s[3]), w["free"] or s[4]
        order = {r["id"]: i for i, r in enumerate(p.rooms)}
        walls = []
        for w in piece.values():
            a, b = nodes[w["n"][0]], nodes[w["n"][1]]
            u = (b - a) / np.linalg.norm(b - a)
            nn = np.array([-u[1], u[0]])
            off = w["t"] / 2 + 0.03 * p.u
            side = [p.room_at(fl, (a + b) / 2 + nn * off), p.room_at(fl, (a + b) / 2 - nn * off)]
            pair = tuple(sorted({r["id"] for r in side if r}, key=order.get))
            if not w["free"] and len(pair) == 2 and any(y["id"] in x["open_to"] for x, y in (side, side[::-1])):
                p.opened.append(dict(rooms=pair, floor=fl, a=a, b=b))
                continue
            walls.append(dict(w, floor=fl, rooms=pair, side=[r["id"] if r else None for r in side], z=p.floors[fl]["z"]))
        walls = _join(walls, nodes)
        _mitre(p, walls, nodes)
        count = {}
        for w in sorted(walls, key=lambda w: (order.get(w["rooms"][0], 0) if w["rooms"] else -1, tuple(np.round((w["a"] + w["b"]) / 2, 3)))):
            base = w["free"] or ("W_" + "_".join(w["rooms"]) + ("_out" if len(w["rooms"]) < 2 else ""))
            count.setdefault(base, []).append(w)
        for base, ws in count.items():
            for i, w in enumerate(ws):
                w["id"] = base if len(ws) == 1 else f"{base}_{i + 1}"
                p.walls.append(w)
                p.pos.setdefault(w["id"], (fl, (w["a"] + w["b"]) / 2))


def _join(walls, nodes):
    """Merge collinear stretches of the same wall that meet with nothing else at the joint."""
    again = True
    while again:
        again = False
        use = {}
        for i, w in enumerate(walls):
            for m in w["n"]:
                use.setdefault(m, []).append(i)
        for m, ij in use.items():
            if len(ij) != 2 or ij[0] == ij[1]:
                continue
            v, w = walls[ij[0]], walls[ij[1]]
            o1, o2 = (x["n"][0] if x["n"][1] == m else x["n"][1] for x in (v, w))
            a, b = nodes[o1] - nodes[m], nodes[o2] - nodes[m]
            if set(v["rooms"]) == set(w["rooms"]) and v["t"] == w["t"] and v["h"] == w["h"] and v["free"] == w["free"] and o1 != o2 and a @ b < 0 \
                    and abs(cross(a, b)) < 1e-4 * np.linalg.norm(a) * np.linalg.norm(b):
                flip = v["n"][1] != m
                walls[ij[0]] = dict(v, n=(o1, o2) if not flip else (o2, o1))
                walls.pop(ij[1])
                again = True
                break
    return walls


def _mitre(p, walls, nodes):
    """Outline P of every wall: cut along the bisector where walls meet, so that solids touch and never overlap. lo..hi = the straight part for doors."""
    at = {}
    for w in walls:
        w["a"], w["b"] = nodes[w["n"][0]], nodes[w["n"][1]]
        w["L"] = float(np.linalg.norm(w["b"] - w["a"]))
        w["u"] = (w["b"] - w["a"]) / w["L"]
        w["nn"] = np.array([-w["u"][1], w["u"][0]])
        w["end"] = [[0.0, 0.0, 1], [0.0, 0.0, 1]]            # per end: left, right offset seen outwards, number of walls
        for k in (0, 1):
            d = w["u"] if k == 0 else -w["u"]
            at.setdefault(w["n"][k], []).append((math.atan2(d[1], d[0]), w, k))
    for m, inc in at.items():
        inc.sort(key=lambda q: q[0])
        if len(inc) < 2:
            continue
        for i, (f0, v, kv) in enumerate(inc):
            f1, w, kw = inc[(i + 1) % len(inc)]
            g = (f1 - f0) % (2 * math.pi)
            s, c = math.sin(g), math.cos(g)
            x = y = 0.0
            if abs(s) > 0.02:
                x, y = (w["t"] / 2 + v["t"] / 2 * c) / s, (v["t"] / 2 + w["t"] / 2 * c) / s
                x, y = (float(np.clip(q, -2 * max(v["t"], w["t"]), 0.5 * o["L"])) for q, o in ((x, v), (y, w)))
            if g < math.radians(20):
                p.say("WARN", "SHARP_CORNER", f"walls meet at {math.degrees(g):.0f} deg: a wedge nobody can enter or dress", (), v["floor"], nodes[m], math.degrees(g), 20, "deg", fix="open the angle or close it with a short wall")
            v["end"][kv][0], w["end"][kw][1] = x, y
            v["end"][kv][2] = w["end"][kw][2] = len(inc)
    for w in walls:
        (l0, r0, k0), (l1, r1, k1) = w["end"]
        h, L = w["t"] / 2, w["L"]
        q = [(r0, -h), (L - l1, -h)] + ([(L, 0.0)] if k1 > 2 else []) + [(L - r1, h), (l0, h)] + ([(0.0, 0.0)] if k0 > 2 else [])
        w["P"] = tidy(np.array([w["a"] + w["u"] * x + w["nn"] * y for x, y in q]))
        w["lo"], w["hi"], w["open"] = max(l0, r0, 0.0), L - max(l1, r1, 0.0), []


def _openings(p):
    """Bind doors and windows to walls."""
    e = EPS * p.u
    for lst in ("doors", "windows"):
        for o in p.o[lst]:
            at = o["at"][:2]
            p.pos[o["id"]] = (o["floor"], at)
            best = None
            for w in p.walls:
                if w["floor"] == o["floor"]:
                    s = float((at - w["a"]) @ w["u"])
                    off = float(np.linalg.norm(at - w["a"] - w["u"] * np.clip(s, 0, w["L"])))
                    out = max(w["lo"] - (s - o["width"] / 2), s + o["width"] / 2 - w["hi"], 0.0)
                    if best is None or (round(off, 4), out) < best[:2]:
                        best = (round(off, 4), out, w, s)
            word = lst[:-1]
            if best is None or best[0] > max(best[2]["t"] / 2, 0.3 * p.u) + e:
                near = "" if best is None else f"; nearest wall {best[2]['id']} is {p.m(best[0])} away"
                q = None if best is None else best[2]["a"] + best[2]["u"] * np.clip(best[3], best[2]["lo"] + o["width"] / 2, best[2]["hi"] - o["width"] / 2)
                p.say("FAIL", "DOOR_NO_WALL", f"{word} {o['id']} is not on a wall{near}", o["id"], value=None if best is None else p.f(best[0]), limit=0, unit=p.units,
                      fix="put `at` on the shared edge of two rooms" + ("" if q is None else f", e.g. [{p.f(q[0])}, {p.f(q[1])}]"))
                continue
            off, out, w, s = best
            if off > 5 * e:
                q = w["a"] + w["u"] * s
                p.say("WARN", "DOOR_OFF_WALL", f"{word} {o['id']} lies {p.m(off)} beside wall {w['id']}, moved onto it", o["id"], value=p.f(off), limit=0, unit=p.units, fix=f"set at to [{p.f(q[0])}, {p.f(q[1])}]")
            if out > 5 * e:
                room = w["hi"] - w["lo"]
                c = np.clip(s, w["lo"] + o["width"] / 2, max(w["hi"] - o["width"] / 2, w["lo"] + o["width"] / 2))
                q = w["a"] + w["u"] * c
                p.say("FAIL", "DOOR_OFF_END", f"{word} {o['id']} ({p.m(o['width'])}) sticks {p.m(out)} out of the straight part of wall {w['id']}", o["id"], value=p.f(out), limit=0, unit=p.units,
                      fix=f"move it to [{p.f(q[0])}, {p.f(q[1])}]" if room >= o["width"] else f"the wall has only {p.m(room)} between its corners: narrow the opening or lengthen the wall")
                if room < o["width"]:
                    continue
                s = float(c)
            z0 = 0.0 if lst == "doors" else o["sill"]
            z1 = w["h"] if o.get("gap") else z0 + (o.get("height") or 2.2 * p.u)
            if z1 > w["h"] + e:
                p.say("FAIL", "DOOR_TALL", f"{word} {o['id']} ends {p.m(z1)} above the floor, wall {w['id']} is {p.m(w['h'])} high", o["id"], value=p.f(z1), limit=p.f(w["h"]), unit=p.units, fix="lower the opening or raise the room height")
                z1 = w["h"]
            q = dict(id=o["id"], kind=word, floor=o["floor"], wall=w, s0=s - o["width"] / 2, s1=s + o["width"] / 2, z0=z0, z1=z1, w=o["width"], state=o.get("state", "open"), key=o.get("key"),
                     gap=bool(o.get("gap")), at=w["a"] + w["u"] * s, rooms=w["side"])
            for v in w["open"]:
                if min(q["s1"], v["s1"]) - max(q["s0"], v["s0"]) > e and min(q["z1"], v["z1"]) - max(q["z0"], v["z0"]) > e:
                    p.say("FAIL", "DOOR_OVERLAP", f"{word} {q['id']} and {v['kind']} {v['id']} overlap in wall {w['id']}", (q["id"], v["id"]), fix="move one of them along the wall")
            w["open"].append(q)
            p.openings.append(q)


def _links(p):
    for o in p.o["links"]:
        (f0, a), (f1, b) = o["from"], o["to"]
        if f0 not in p.floors or f1 not in p.floors:
            p.say("FAIL", "NO_FLOOR", f"link {o['id']} names a floor that does not exist", o["id"], fix="floors: " + ", ".join(p.floors))
            continue
        z0, z1 = p.floors[f0]["z"], p.floors[f1]["z"]
        flip = z0 > z1
        lo, hi = ((f1, b), (f0, a)) if flip else ((f0, a), (f1, b))
        q = dict(id=o["id"], kind=o["kind"], w=o["width"], a=(f0, a), b=(f1, b), lo=lo, hi=hi, H=abs(z1 - z0), run=float(np.linalg.norm(b - a)), one_way=bool(o.get("one_way", o["kind"] == "drop")))
        q["len"] = math.hypot(q["run"], q["H"])
        solid = q["kind"] in ("stairs", "ramp")
        p.pos[q["id"]] = (lo[0], (a + b) / 2)
        if q["H"] < 0.05 * p.u or (solid and q["run"] < 0.1 * p.u):
            p.say("FAIL", "SCHEMA", f"link {q['id']} must join two different floors" + (" over a distance" if solid else ""), q["id"], lo[0], lo[1])
            continue
        if solid:
            q["u"] = (hi[1] - lo[1]) / q["run"]
            q["P"] = strip(lo[1], hi[1], q["w"])
            q["n"] = max(int(math.ceil(q["H"] / (0.18 * p.u) - 1e-6)), 1) if q["kind"] == "stairs" else 12
            q["deg"] = math.degrees(math.atan2(q["H"], q["run"]))
        r = p.player["width"] / 2 + 0.05 * p.u        # where the player stands before the first and after the last step
        q["foot"] = (lo[0], lo[1] - q["u"] * r) if solid else lo
        q["head"] = (hi[0], hi[1] + q["u"] * r) if solid else hi
        p.links.append(q)


def _items(p):
    for lst in ("blocks", "cover", "props", "landmarks"):
        for o in p.o[lst]:
            P = shape(o)
            z = p.floors[o["floor"]]["z"] + (o.get("z") or 0)
            h = o.get("height") or o["size"][2]
            c = np.asarray(o["at"][:2], float) if "at" in o else P.mean(0)
            q = dict(id=o["id"], lst=lst, floor=o["floor"], P=P, parts=convex_parts(P), z=z, h=h, at=c, solid=o.get("solid", True) is not False, see=o.get("see_through") is not True,
                     role=o.get("role") or ("dressing" if lst == "props" else lst), r=o.get("r"), yaw=o.get("yaw") or 0, room=o.get("room"), size=o.get("size"))
            p.items.append(q)
            p.pos[q["id"]] = (q["floor"], c)


def _solids(p):
    """Everything that blocks: convex prisms {id, tag, floor, P, z0, z1, walk, see}."""
    def add(id, tag, floor, P, z0, z1, walk=True, see=True):  # noqa: A002
        if len(P) > 2 and z1 - z0 > 1e-6:
            p.solids.append(dict(id=id, tag=tag, floor=floor, P=P, z0=z0, z1=z1, walk=walk, see=see))
    for w in p.walls:
        for part, z0, z1 in wall_parts(w):
            add(w["id"], "wall", w["floor"], part, w["z"] + z0, w["z"] + z1)
        for o in w["open"]:
            if o["state"] != "open" and o["kind"] == "door":
                a = w["a"] + w["u"] * o["s0"]
                add(o["id"], "leaf", w["floor"], strip(a, a + w["u"] * o["w"], 0.05 * p.u), w["z"] + o["z0"], w["z"] + o["z1"], walk=False)
    for q in p.items:
        if q["solid"]:
            for part in q["parts"]:
                add(q["id"], q["lst"], q["floor"], part, q["z"], q["z"] + q["h"], see=q["see"])
    for q in p.links:
        if q["kind"] in ("stairs", "ramp"):
            z = p.floors[q["lo"][0]]["z"]
            for i in range(q["n"]):
                a, b = q["lo"][1] + q["u"] * q["run"] * i / q["n"], q["lo"][1] + q["u"] * q["run"] * (i + 1) / q["n"]
                add(q["id"], "step", q["lo"][0], strip(a, b, q["w"]), z, z + q["H"] * (i + 1) / q["n"], walk=False)
            add(q["id"], "stairs", q["lo"][0], q["P"], z, z + q["H"], see=False)


def wall_parts(w):
    """Wall -> [(convex outline, z0, z1)] around its doors and windows, z from the wall foot."""
    s = sorted({w["lo"], w["hi"], *(v for o in w["open"] for v in (o["s0"], o["s1"]))})
    out, c0 = [], float(w["a"] @ w["u"])
    if not w["open"]:
        return [(w["P"], 0.0, w["h"])]
    lo, hi = min(o["s0"] for o in w["open"]), max(o["s1"] for o in w["open"])
    ends = [-np.inf, *[v for v in s if lo <= v <= hi], np.inf]
    for a, b in zip(ends, ends[1:]):
        P = w["P"]
        P = P if a == -np.inf else cut(P, -w["u"], -(c0 + a))
        P = P if b == np.inf else cut(P, w["u"], c0 + b)
        if len(P) < 3 or area(P) < 1e-9:
            continue
        z = 0.0
        for z0, z1 in sorted((o["z0"], o["z1"]) for o in w["open"] if a != -np.inf and b != np.inf and o["s0"] < (a + b) / 2 < o["s1"]):
            if z0 > z + 1e-6:
                out.append((P, z, z0))
            z = max(z, z1)
        if z < w["h"] - 1e-6:
            out.append((P, z, w["h"]))
    return out


# ---------------------------------------------------------------------------------------------------- room graph
def edges(p, locked=False):
    """Connections of the room graph: [(room, room, id, one_way, key)]; doors of a wall to the outside and (locked=False) locked doors are left out."""
    out = []
    for o in p.openings:
        if o["kind"] == "door" and all(o["rooms"]) and (locked or o["state"] != "locked"):
            out.append((o["rooms"][0], o["rooms"][1], o["id"], False, o["key"] if o["state"] == "locked" else None))
    seen = set()
    for q in p.opened:
        if q["rooms"] not in seen:
            seen.add(q["rooms"])
            out.append((*q["rooms"], "open_" + "_".join(q["rooms"]), False, None))
    for r in p.rooms:                      # rooms without walls that touch another room without a wall between
        for q in p.rooms:
            if r["floor"] == q["floor"] and r["id"] < q["id"] and r["walls"] is False and q["walls"] is False and tuple(sorted((r["id"], q["id"]))) not in {tuple(sorted(s)) for s in seen}:
                if _touch(r["P"], q["P"], EPS * p.u) > p.player["width"]:
                    out.append((r["id"], q["id"], f"open_{r['id']}_{q['id']}", False, None))
    for q in p.links:
        a, b = (p.room_at(f, x) for f, x in ((q["a"][0], q["foot"][1] if q["a"][0] == q["lo"][0] else q["head"][1]), (q["b"][0], q["head"][1] if q["b"][0] == q["hi"][0] else q["foot"][1])))
        if a and b:
            out.append((a["id"], b["id"], q["id"], q["one_way"], None))
    return out


def _touch(A, B, e):
    """Length of the shared outline."""
    s = 0.0
    for a, b in zip(A, np.roll(A, -1, 0)):
        L = np.linalg.norm(b - a)
        u = (b - a) / L
        for c, d in zip(B, np.roll(B, -1, 0)):
            if abs(cross(u, c - a)) < 2 * e and abs(cross(u, d - a)) < 2 * e:
                x = sorted((float((c - a) @ u), float((d - a) @ u)))
                s += max(min(x[1], L) - max(x[0], 0), 0)
    return s


def graph(p):
    """{"rooms","links","loops","leaves":[rooms with one way in],"bridges":[connections whose loss splits the level]}"""
    ed = edges(p, locked=True)
    ids = [r["id"] for r in p.rooms]

    def comps(skip=None):
        lab = {i: i for i in ids}

        def root(i):
            while lab[i] != i:
                i = lab[i]
            return i
        for a, b, k, *_ in ed:
            if k != skip:
                lab[root(a)] = root(b)
        return len({root(i) for i in ids})
    c = comps()
    deg = {i: 0 for i in ids}
    for a, b, *_ in ed:
        deg[a] += 1
        deg[b] += 1
    return dict(rooms=len(ids), links=len(ed), loops=len(ed) - len(ids) + c, parts=c, leaves=[i for i in ids if deg[i] == 1], bridges=[q[2] for q in ed if comps(q[2]) > c])


def solve(p, start):
    """Rooms and keys reached from a room, and the states without a way to an exit: (rooms set, keys set, stuck [(room, keys)])."""
    ed = edges(p, locked=True)
    keys = {g["id"] for g in p.o["goals"] if g["kind"] == "key"}
    has, ends = {}, set()
    for g in p.o["goals"]:
        r = p.room_at(g["floor"], g["at"])
        if r and g["id"] in keys:
            has.setdefault(r["id"], set()).add(g["id"])
        elif r and g["kind"] in ("exit", "objective"):
            ends.add(r["id"])
    first = (start, frozenset(has.get(start, ())))
    seen, todo, back = {first}, [first], {}
    while todo and len(seen) < 20000:
        s = todo.pop()
        for a, b, _, one, key in ed:
            for x, y, ok in ((a, b, True), (b, a, not one)):
                if ok and x == s[0] and (key is None or key in s[1]):
                    t = (y, s[1] | has.get(y, set()))
                    back.setdefault(t, set()).add(s)
                    if t not in seen:
                        seen.add(t)
                        todo.append(t)
    good, todo = set(), [s for s in seen if s[0] in ends]
    while todo:
        s = todo.pop()
        if s not in good:
            good.add(s)
            todo += back.get(s, ())
    return {s[0] for s in seen}, set().union(*(s[1] for s in seen)), [s for s in seen if s not in good] if ends else []


# ---------------------------------------------------------------------------------------------------- checks
def check(p):
    """All findings that need no walking. Fills p.findings and p.did (what was checked, what could not be)."""
    p.did = {}
    _check_refs(p)
    _check_rooms(p)
    _check_doors(p)
    _check_links(p)
    _check_items(p)
    _check_graph(p)
    rank(p.findings)
    return p.findings


SEV = {"FAIL": 0, "WARN": 1, "INFO": 2}


def rank(f):
    f.sort(key=lambda q: (SEV[q["severity"]], q["code"], str(q.get("ids"))))
    return f


def _check_refs(p):
    for o in p.o["paths"]:
        bad = [v for v in o["via"] if not (isinstance(v, str) and v in p.pos or isinstance(v, (list, tuple)) and len(v) == 3 and v[0] in p.floors)] if isinstance(o["via"], list) else [o["via"]]
        if bad or len(o["via"]) < 2:
            p.say("FAIL", "NO_REF", f"path {o['id']}: " + (f"via {bad} does not exist" if bad else "needs two or more stops"), o["id"], fix="use ids of spawns, doors, nodes, links, goals, or [floor, x, y]")
            o["via"] = [v for v in o["via"] if v not in bad]
    for o in p.o["beats"]:
        if o["room"] not in {r["id"] for r in p.rooms}:
            p.say("FAIL", "NO_REF", f"beat {o['id']}: room {o['room']!r} does not exist", o["id"], fix="correct the room id")
    for o in p.o["nodes"]:
        for q in o.get("sees") or []:
            if q not in p.pos:
                p.say("FAIL", "NO_REF", f"node {o['id']} sees {q!r}, which does not exist", o["id"])
    sp = [o for o in p.o["spawns"] if o.get("team", "player") in ("player", "a", "b")]
    if not sp:
        p.say("WARN", "NO_SPAWN", "no player spawn: reachability cannot be checked", fix='add a spawn with "team":"player"')
    if not any(g["kind"] in ("exit", "objective") for g in p.o["goals"]):
        p.say("WARN", "NO_GOAL", "no exit and no objective: the level has no goal to check against", fix='add a goal with "kind":"exit"')


def _check_rooms(p):
    pl, u = p.player, p.u
    for i, a in enumerate(p.rooms):
        for b in p.rooms[i + 1:]:
            s = common_area(a["P"], b["P"])
            small = min(a["area"], b["area"])
            if s < 0.02 * u * u:
                continue
            if a["floor"] == b["floor"]:
                if s < 0.995 * small and s > 1e-3 * small:
                    p.say("FAIL", "ROOM_OVERLAP", f"rooms {a['id']} and {b['id']} overlap by {s / p.s ** 2 * p.k ** 2:.1f} m2", (a["id"], b["id"]), value=s / small * 100, limit=0, unit="%",
                          fix="give them one shared edge, or put one fully inside the other")
                continue
            lo, hi = (a, b) if a["z"] < b["z"] else (b, a)
            free = hi["z"] - lo["z"] - lo["h"]
            if s > 0.3 * u * u and free < LIMITS["slab_min"][0] * u - 1e-6:
                p.say("FAIL" if free < -1e-3 * u else "WARN", "FLOOR_CLASH", f"room {lo['id']} is {p.m(lo['h'])} high, but the floor of {hi['id']} lies {p.m(hi['z'] - lo['z'])} above it", (lo["id"], hi["id"]),
                      value=p.f(lo["h"]), limit=p.f(hi["z"] - lo["z"]), unit=p.units, source=LIMITS["slab_min"][1], fix=f"set height of {lo['id']} to {p.f(hi['z'] - lo['z'] - 0.3 * u)} or raise floor {hi['floor']}")
    for r in p.rooms:
        if r["ceiling"] and r["h"] < pl["height"] + LIMITS["head_spare"][0] * u:
            p.say("FAIL" if r["h"] < pl["height"] else "WARN", "CEILING_LOW", f"room {r['id']} is {p.m(r['h'])} high, the player {p.m(pl['height'])}", r["id"], value=p.f(r["h"]),
                  limit=p.f(pl["height"] + LIMITS["head_spare"][0] * u), unit=p.units, source=LIMITS["head_spare"][1], fix="raise the room or mark it as a crawl space with its own player height")
        elif r["ceiling"] and r["h"] < LIMITS["ceiling_min"][0] * u:
            p.say("WARN", "CEILING_LOW", f"room {r['id']} is only {p.m(r['h'])} high", r["id"], value=p.f(r["h"]), limit=p.f(LIMITS["ceiling_min"][0] * u), unit=p.units, source=LIMITS["ceiling_min"][1], fix="2.7-3.3 m is usual")
        w = narrow(r["P"]) - (r["t"] if r["walls"] is not False else 0)
        r["clear"] = w
        need = LIMITS["passage"][0] * pl["width"]
        if w < need - 1e-6:
            p.say("FAIL" if w < pl["width"] else "WARN", "ROOM_NARROW", f"room {r['id']} is {p.m(w)} wide between its walls", r["id"], value=p.f(w), limit=p.f(need), unit=p.units, source=LIMITS["passage"][1],
                  fix=f"widen it by {p.m(need - w)}")
    for i, a in enumerate(p.rooms):                # almost touching rooms: an authoring slip, not a gap somebody wanted
        for b in p.rooms[i + 1:]:
            if a["floor"] == b["floor"]:
                d = _near_edges(a["P"], b["P"], 2 * EPS * u, 0.9 * max(a["t"], b["t"]))
                if d:
                    p.say("WARN", "ROOM_GAP", f"edges of {a['id']} and {b['id']} run {p.m(d[0])} apart: two walls stand in each other", (a["id"], b["id"]), a["floor"], d[1], p.f(d[0]), 0, p.units, fix="use the same coordinates for the shared edge")
    p.did["rooms"] = len(p.rooms)


def narrow(P):
    """Smallest width of a polygon: over all convex parts of a simple room the caliper width, for others twice the largest inner distance."""
    if len(convex_parts(P)) == 1:
        e = np.roll(P, -1, 0) - P
        n = np.stack([-e[:, 1], e[:, 0]], -1) / np.linalg.norm(e, axis=1)[:, None]
        d = P @ n.T
        return float((d.max(0) - d.min(0)).min())
    g = np.stack(np.meshgrid(*(np.linspace(a, b, 60) for a, b in zip(P.min(0), P.max(0)))), -1)
    return 2 * float((rim(g, P) * inside(g, P)).max())


def _near_edges(A, B, lo, hi):
    for a, b in zip(A, np.roll(A, -1, 0)):
        L = np.linalg.norm(b - a)
        v = (b - a) / L
        for c, d in zip(B, np.roll(B, -1, 0)):
            x, y = cross(v, c - a), cross(v, d - a)
            if abs(x - y) < lo and lo < abs(x) < hi:
                s = sorted((float((c - a) @ v), float((d - a) @ v)))
                if min(s[1], L) - max(s[0], 0) > 5 * hi:
                    return abs(float(x)), a + v * (max(s[0], 0) + min(s[1], L)) / 2
    return None


def _check_doors(p):
    pl, u = p.player, p.u
    zone = LIMITS["door_zone"][0] * u
    block = [q for q in p.items if q["solid"] and q["h"] > pl["step"] and q["z"] - p.floors[q["floor"]]["z"] < pl["height"]]
    for o in p.openings:
        if o["kind"] != "door":
            continue
        need = pl["width"] + LIMITS["door_spare"][0] * u
        if o["w"] < need - 1e-6:
            hard = o["w"] < pl["width"] - 1e-6
            p.say("FAIL" if hard else "WARN", "DOOR_NARROW", f"door {o['id']} is {p.m(o['w'])} wide, the player {p.m(pl['width'])}" + (": nobody gets through" if hard else ": players will snag"), o["id"],
                  value=p.f(o["w"]), limit=p.f(pl["width"] if hard else need), unit=p.units, source="player.width" if hard else LIMITS["door_spare"][1], fix=f"make it at least {p.m(need)} wide")
        head = o["z1"]
        if head < pl["height"] + LIMITS["head_spare"][0] * u - 1e-6:
            p.say("FAIL" if head < pl["height"] else "WARN", "DOOR_LOW", f"door {o['id']} is {p.m(head)} high, the player {p.m(pl['height'])}", o["id"], value=p.f(head), limit=p.f(pl["height"] + LIMITS["head_spare"][0] * u),
                  unit=p.units, source=LIMITS["head_spare"][1], fix=f"make it {p.m(max(pl['height'] * 1.2, 2.2 * u))} high")
        w = o["wall"]
        a = w["a"] + w["u"] * o["s0"]
        for sgn, room in ((1, o["rooms"][0]), (-1, o["rooms"][1])):
            if not room:
                continue
            n = w["nn"] * sgn
            f0 = a + n * w["t"] / 2
            Z = np.array([f0, f0 + w["u"] * o["w"], f0 + w["u"] * o["w"] + n * zone, f0 + n * zone])
            cover, who, near = [], [], zone
            for q in block:
                if q["floor"] != o["floor"]:
                    continue
                for part in q["parts"]:
                    c = part
                    for i in range(4):
                        e = Z[(i + 1) % 4] - Z[i] if area(Z) > 0 else Z[i] - Z[(i + 1) % 4]
                        c = cut(c, (e[1], -e[0]), float(e[1] * Z[i][0] - e[0] * Z[i][1])) if len(c) else c
                    if len(c) > 2 and area(c) > 1e-4 * u * u:
                        s = (c - f0) @ w["u"]
                        dep = float(((c - f0) @ n).min())
                        near = min(near, dep)
                        who.append(q["id"])
                        if dep < pl["width"] + 0.1 * u:
                            cover.append((float(s.min()), float(s.max())))
            if not who:
                continue
            free, x = 0.0, 0.0
            for s0, s1 in sorted(cover) + [(o["w"], o["w"])]:
                free, x = max(free, s0 - x), max(x, s1)
            hard = free < min(pl["width"], o["w"]) - 1e-6 and o["w"] >= pl["width"]
            p.say("FAIL" if hard else "WARN", "DOOR_BLOCKED" if hard else "DOOR_ZONE", f"{', '.join(dict.fromkeys(who))} stand{'s' if len(set(who)) == 1 else ''} {p.m(max(near, 0))} in front of door {o['id']} (side {room})"
                  + (f", {p.m(free)} stay free" if hard else ""), [o["id"], *dict.fromkeys(who)], value=p.f(free if hard else near), limit=p.f(pl["width"] if hard else zone), unit=p.units,
                  source="player.width" if hard else LIMITS["door_zone"][1], fix=f"keep {p.m(zone)} in front of the door free")
    p.did["doors"] = sum(o["kind"] == "door" for o in p.openings)


def _check_links(p):
    pl, u = p.player, p.u
    walls = [s for s in p.solids if s["tag"] == "wall"]
    for q in p.links:
        st = q["kind"] in ("stairs", "ramp")
        if q["w"] < LIMITS["passage"][0] * pl["width"] * 0.625 - 1e-6 or q["w"] < pl["width"]:
            p.say("FAIL" if q["w"] < pl["width"] else "WARN", "DOOR_NARROW", f"{q['kind']} {q['id']} is {p.m(q['w'])} wide", q["id"], value=p.f(q["w"]), limit=p.f(1.25 * pl["width"]), unit=p.units, source="player.width", fix="1.25-1.85 m is usual")
        if st:
            lim = LIMITS["stair_fail"][0] if q["kind"] == "stairs" else min(pl["slope"], 45.0)
            soft = LIMITS["stair_warn" if q["kind"] == "stairs" else "ramp_warn"]
            tread = q["run"] / q["n"]
            hard = q["deg"] > lim or (q["kind"] == "stairs" and tread < 0.8 * LIMITS["tread_min"][0] * u)
            if hard or q["deg"] > soft[0]:
                want = q["H"] / math.tan(math.radians(33 if q["kind"] == "stairs" else 25))
                e = q["hi"][1] - q["u"] * want
                p.say("FAIL" if hard else "WARN", "STAIR_STEEP" if q["kind"] == "stairs" else "RAMP_STEEP", f"{q['kind']} {q['id']} climbs {p.m(q['H'])} over {p.m(q['run'])}: {q['deg']:.0f} deg", q["id"],
                      value=q["deg"], limit=lim if hard else soft[0], unit="deg", source=soft[1], fix=f"needs {p.m(want)} of length, e.g. lower end at [{p.f(e[0])}, {p.f(e[1])}], or a landing and a turn")
        for end, (fl, x) in (("lower", q["foot"]), ("upper", q["head"])):
            room = p.room_at(fl, x)
            hit = [s["id"] for s in p.solids if s["walk"] and s["id"] != q["id"] and s["z0"] < p.floors[fl]["z"] + pl["height"] and s["z1"] > p.floors[fl]["z"] + pl["step"] and _within(x, s["P"], pl["width"] / 2 - 0.02 * u)]
            if not room:
                p.say("FAIL", "STAIR_LAND", f"the {end} end of {q['id']} leads to no room on floor {fl}", q["id"], fl, x, fix="move the end so that a player can stand behind the last step inside a room")
            elif hit:
                wall = any(h in {w["id"] for w in p.walls} for h in hit)
                p.say("FAIL", "STAIR_LAND" if wall else "STAIR_BLOCKED", f"no room to stand at the {end} end of {q['id']}: {', '.join(sorted(set(hit)))} is in the way", [q["id"], *sorted(set(hit))], fl, x,
                      fix=f"keep {p.m(max(q['w'], 1.2 * u))} of floor free at both ends")
        if st:
            z0, z1 = p.floors[q["lo"][0]]["z"], p.floors[q["hi"][0]]["z"]
            cutw = sorted({s["id"] for s in walls if s["z0"] < z1 - 0.05 * u and s["z1"] > z0 + 0.05 * u and s["floor"] == q["lo"][0] and common_area(s["P"], q["P"]) > 0.01 * u * u})
            if cutw:
                p.say("FAIL", "STAIR_WALL", f"{q['id']} runs through {', '.join(cutw)}", [q["id"], *cutw], fix="move or shorten it, or open the wall there")
    p.did["links"] = len(p.links)


def _within(x, P, r):
    """Point inside a convex polygon or closer than r to it."""
    return bool(inside(np.asarray(x, float), P)) or float(rim(np.asarray(x, float), P)) < r


def _check_items(p):
    pl, u = p.player, p.u
    solid = [q for q in p.items if q["solid"]]
    walls = [s for s in p.solids if s["tag"] == "wall"]
    lo, hi = LIMITS["cover_low"][0], LIMITS["cover_high"][0]
    n = 0
    for q in p.items:
        fl = p.floors[q["floor"]]
        if q["lst"] == "cover":
            n += 1
            h = (q["z"] + q["h"] - fl["z"]) / u
            if not (lo[0] - 1e-6 <= h <= lo[1] + 1e-6 or h >= hi - 1e-6):
                near = min(lo[0], lo[1], hi, key=lambda v: abs(v - h))
                p.say("FAIL" if abs(near - h) > 0.05 else "WARN", "COVER_HEIGHT", f"cover {q['id']} is {p.m(q['h'])} high: " + ("too low to hide a crouched player" if h < lo[0] else "too high to shoot over, too low to stand behind"),
                      q["id"], value=p.f(q["h"]), limit=[p.f(lo[0] * u), p.f(lo[1] * u), p.f(hi * u)], unit=p.units, source=LIMITS["cover_low"][1], fix=f"make it {p.m(near * u)} high (low {lo[0]}-{lo[1]}, high from {hi})")
        room = p.room_at(q["floor"], q["at"])
        if q["lst"] in ("cover", "props") and not room:
            p.say("WARN", "OUT_OF_ROOM", f"{q['id']} stands outside every room of floor {q['floor']}", q["id"], fix="move it into a room or remove it")
        for c in p.o["clear"]:
            if c["floor"] == q["floor"] and q["lst"] != "landmarks" and q["z"] < fl["z"] + pl["height"] and common_area(q["P"], shape(c)) > 1e-4 * u * u:
                p.say("FAIL" if q["solid"] else "WARN", "IN_CLEAR_ZONE", f"{q['id']} stands in clear zone {c['id']}" + (f" ({c['why']})" if c.get("why") else ""), (q["id"], c["id"]), fix="move it out of the zone")
        if not q["solid"]:
            continue
        for s in walls:
            if s["floor"] == q["floor"] and s["z0"] < q["z"] + q["h"] - 0.02 * u and s["z1"] > q["z"] + 0.02 * u and q["lst"] in ("cover", "props"):
                a = sum(common_area(k, s["P"]) for k in q["parts"])
                if a > 0.25 * abs(area(q["P"])):
                    p.say("WARN", "ITEM_IN_WALL", f"{q['id']} stands in wall {s['id']}", (q["id"], s["id"]), value=100 * a / abs(area(q["P"])), limit=25, unit="%", fix="move it off the wall")
                    break
    for i, a in enumerate(solid):
        for b in solid[i + 1:]:
            if a["floor"] == b["floor"] and min(a["z"] + a["h"], b["z"] + b["h"]) - max(a["z"], b["z"]) > 0.02 * u and "blocks" not in (a["lst"], b["lst"]):
                s = common_area(a["P"], b["P"])
                if s > 0.1 * min(abs(area(a["P"])), abs(area(b["P"]))):
                    p.say("WARN", "ITEM_OVERLAP", f"{a['id']} and {b['id']} stand in each other", (a["id"], b["id"]), fix="move one of them")
    for lst in ("spawns", "goals", "nodes"):
        for o in p.o[lst]:
            z = p.floors[o["floor"]]["z"]
            if not p.room_at(o["floor"], o["at"]):
                p.say("FAIL", "OUT_OF_ROOM", f"{lst[:-1]} {o['id']} lies outside every room of floor {o['floor']}", o["id"], fix="move it into a room")
                continue
            if lst == "goals":
                continue
            hit = [s for s in p.solids if s["walk"] and s["floor"] == o["floor"] and s["z0"] < z + pl["height"] and s["z1"] > z + pl["step"] and _within(o["at"][:2], s["P"], pl["width"] / 2 - 0.02 * u)]
            if hit:
                p.say("FAIL", "SPAWN_STUCK" if lst == "spawns" else "NODE_STUCK", f"{lst[:-1]} {o['id']} stands in or against {hit[0]['id']}", (o["id"], hit[0]["id"]), value=p.f(min(float(rim(o["at"][:2], h["P"])) for h in hit)),
                      limit=p.f(pl["width"] / 2), unit=p.units, source="player.width", fix="move it at least one player width away")
    for o in p.o["cameras"]:
        z = p.floors[o["floor"]]["z"] + (o.get("z") if o.get("z") is not None else pl["eye"])
        hit = [s["id"] for s in p.solids if s["z0"] < z < s["z1"] and inside(o["at"][:2], s["P"])]
        if hit:
            p.say("FAIL", "CAMERA_INSIDE", f"camera {o['id']} is inside {hit[0]}", (o["id"], hit[0]), fix="move it into free space")
    p.did["cover"] = n
    p.did["items"] = len(p.items)


def _check_graph(p):
    deg = {r["id"]: 0 for r in p.rooms}
    for a, b, *_ in edges(p, locked=True):
        deg[a] += 1
        deg[b] += 1
    for r in p.rooms:
        if deg[r["id"]] == 0 and len(p.rooms) > 1:
            p.say("FAIL", "ROOM_NO_DOOR", f"room {r['id']} has no door, no stairs and no open side", r["id"], fix="add a door on a shared edge, or remove the room")
    goals = {g["id"]: g for g in p.o["goals"]}
    for o in p.openings:
        if o["state"] == "locked" and (o["key"] not in goals or goals[o["key"]]["kind"] != "key"):
            p.say("FAIL", "KEY_MISSING", f"door {o['id']} is locked " + (f"with key {o['key']!r}, which is no goal of kind key" if o["key"] else "and names no key"), o["id"], fix='add a goal with "kind":"key" and name it in the door, or unlock it')
    lead = {}
    for s in p.o["spawns"]:
        r = p.room_at(s["floor"], s["at"])
        if s.get("team", "player") in ("player", "a", "b") and r:
            lead.setdefault(r["id"], s["id"])
    p.did["reach"] = f"from {', '.join(lead.values())}" if lead else "not checked: no player spawn"
    for start, sid in lead.items():
        rooms, keys, stuck = solve(p, start)
        lost = [r["id"] for r in p.rooms if r["id"] not in rooms and deg[r["id"]]]
        if lost:
            by = [f"door {o['id']} stays locked" for o in p.openings if o["state"] == "locked" and set(lost) & set(o["rooms"]) and o["key"] not in keys]
            p.say("FAIL", "UNREACHABLE", f"room{'s' if len(lost) > 1 else ''} {', '.join(lost)} cannot be reached from {sid}" + (f": {by[0]}" if by else ""), lost, fix="open a way: door, stairs, or the key on the near side")
        for g in goals.values():
            r = p.room_at(g["floor"], g["at"])
            if g["kind"] == "key" and r and g["id"] not in keys:
                door = [o["id"] for o in p.openings if o["key"] == g["id"]]
                p.say("FAIL", "KEY_LOCKED", f"key {g['id']} lies in {r['id']}, behind " + (f"its own door {door[0]}" if door else "a way that never opens"), (g["id"], *door), fix="move the key to the near side of the door")
        if any(s[0] == start for s in stuck):
            p.say("FAIL", "NO_WAY_OUT", f"no exit and no objective can be reached from {sid}", sid, fix="follow the critical path room by room and open the missing connection")
            stuck = []
        for room in sorted({s[0] for s in stuck}):
            into = [q["id"] for q in p.links if q["one_way"] and (p.room_at(*q["b"]) or {}).get("id") == room]
            p.say("FAIL", "SOFT_LOCK", f"from room {room} no goal can be reached any more" + (f" after {into[0]}" if into else ""), (room, *into), fix="add a way back or a second exit")
        break_ = p.mode == "sp"
        if break_:
            break
    filled = {(p.room_at(o["floor"], o["at"]) or {}).get("id") for lst in ("goals", "spawns") for o in p.o[lst] if o.get("team") != "enemy"}
    filled |= {b["room"] for b in p.o["beats"]}
    g = p.graph = graph(p)
    g["dead_ends"] = [i for i in g["leaves"] if i not in filled and p.room(i)["use"] not in PURPOSE]
    for i in g["dead_ends"]:
        r = p.room(i)
        p.say("WARN", "DEAD_END", f"room {i} has one way in and nothing to find ({r['area'] / p.s ** 2 * p.k ** 2:.0f} m2)", i, fix="give it a reward, story or hiding place (goal, or room use), a second way out, or remove it")


# ---------------------------------------------------------------------------------------------------- the plan as a picture
INK, PAPER = np.array([0.10, 0.11, 0.13]), np.array([0.97, 0.97, 0.95])
USE = {"start": (0.80, 0.92, 0.80), "exit": (0.80, 0.92, 0.80), "combat": (0.97, 0.85, 0.80), "reward": (0.98, 0.93, 0.70), "secret": (0.98, 0.93, 0.70),
       "calm": (0.82, 0.89, 0.97), "safe": (0.82, 0.89, 0.97), "shop": (0.82, 0.89, 0.97), "puzzle": (0.90, 0.84, 0.96), "story": (0.90, 0.84, 0.96)}
COL = {"other room": (0.90, 0.90, 0.88), "wall": (0.20, 0.21, 0.24), "solid block": (0.42, 0.42, 0.45), "low cover": (0.95, 0.60, 0.15), "high cover": (0.62, 0.30, 0.08), "cover of unclear height": (0.90, 0.10, 0.60),
       "prop": (0.66, 0.66, 0.64), "landmark": (0.55, 0.20, 0.75), "window": (0.45, 0.75, 0.95), "closed door": (0.60, 0.42, 0.25), "locked door": (0.80, 0.10, 0.10), "stairs, arrow up": (0.55, 0.60, 0.68),
       "player, team a": (0.05, 0.55, 0.20), "enemy, team b": (0.85, 0.10, 0.10), "goal": (0.90, 0.68, 0.0), "decision point": (0.55, 0.20, 0.75), "critical path": (0.05, 0.35, 0.85), "other path": (0.10, 0.62, 0.70), "longest view": (0.95, 0.35, 0.35)}
SEVCOL = {"FAIL": (0.80, 0.05, 0.05), "WARN": (0.85, 0.45, 0.0), "INFO": (0.35, 0.40, 0.45)}


class Canvas:
    """One floor on the sheet: takes plan coordinates (internal lengths), keeps labels from covering each other."""

    def __init__(self, a, x, y, lo, hi, s):
        self.a, self.o, self.lo, self.hi, self.s, self.used = a, (x, y), lo, hi, s, []

    def at(self, P):
        P = np.asarray(P, float)
        return np.stack([self.o[0] + (P[..., 0] - self.lo[0]) * self.s, self.o[1] + (self.hi[1] - P[..., 1]) * self.s], -1)

    def fill(self, P, color, alpha=1.0):
        px.poly(self.a, self.at(P), width=0, fill=color, alpha=alpha)

    def line(self, P, color, width=1, dash=0, close=False):
        q = self.at(P)
        if close:
            q = np.concatenate([q, q[:1]])
        for a, b in zip(q, q[1:]):
            n = max(int(np.linalg.norm(b - a) / dash), 1) if dash else 1
            for i in range(0, n, 2):
                px.line(self.a, a + (b - a) * i / n, a + (b - a) * min(i + 1, n) / n, color, width)

    def dot(self, x, r, color):
        px.disc(self.a, self.at(x), r + 2, PAPER)
        px.disc(self.a, self.at(x), r, color)
        c = self.at(x)
        self.used.append((c[0] - r, c[1] - r, c[0] + r, c[1] + r))

    def free(self, r):
        return all(r[2] <= q[0] or r[0] >= q[2] or r[3] <= q[1] or r[1] >= q[3] for q in self.used)

    def label(self, x, s, color=INK, scale=2, off=0, must=False, above=False):
        """Text next to a point; tries places around it and leaves the text out when all are taken (`must` writes it anyway)."""
        w, h = 6 * scale * len(s), 8 * scale
        c = self.at(x)
        spots = [(0, 0), (0, -h - 2), (0, h + 2), (0, 2 * h + 4), (0, -2 * h - 4)] if not off else \
                [(w / 2 + off, 0), (-w / 2 - off, 0), (0, -h / 2 - off), (0, h / 2 + off), (w / 2 + off, -h), (w / 2 + off, h), (-w / 2 - off, h), (-w / 2 - off, -h)]
        if above:
            spots = spots[2:4] + spots[:2]
        for i, (dx, dy) in enumerate(spots):
            r = (c[0] + dx - w / 2 - 2, c[1] + dy - h / 2 - 1, c[0] + dx + w / 2 + 2, c[1] + dy + h / 2 + 1)
            if self.free(r) or (must and i == len(spots) - 1):
                px.text(self.a, int(r[0] + 2), int(r[1] + 1), s, color, scale)
                self.used.append(r)
                return True
        return False


def _wrap(s, n):
    out = [""]
    for w in s.split():
        if out[-1] and len(out[-1]) + len(w) + 1 > n:
            out.append("  " + w)
        else:
            out[-1] += (" " if out[-1].strip() else "") + w
    return out


def draw(p, M=None, analysis=None):
    """Plan of all floors as an sRGB picture. M = metrics of level_metrics.py (walked routes, longest view), analysis = function(canvas, floor) that paints the floor."""
    if not p.rooms:
        raise ValueError("nothing to draw: the file has no usable room")
    k = p.k / p.s                                # internal length -> metres
    P = np.concatenate([r["P"] for r in p.rooms] + [q["P"] for q in p.items])
    lo, hi = P.min(0) - 1.0, P.max(0) + 1.0
    W, H = hi - lo
    fl = list(p.floors)
    side = W * len(fl) <= 1.6 * H * len(fl) or len(fl) == 1
    cols, rows = (len(fl), 1) if side else (1, len(fl))
    s = float(min(1560 / (W * cols), 1150 / (H * rows), 64))
    w, h = int(W * s), int(H * s)
    marks = [q for q in p.findings if q["severity"] != "INFO"][:14]
    text = [(q["severity"], [f"{i + 1:>2} {t}" if not j else "   " + t for j, t in enumerate(_wrap(f"{q['severity']} {q['code']}: {q['msg']}" + (f" -> {q['fix']}" if q.get("fix") else ""), 150))]) for i, q in enumerate(marks)]
    note = 30 + 20 * sum(len(t) for _, t in text) if text else 0
    left = max(cols * (w + 20) + 20, 1200 if text else 700)
    top, tall = 74, rows * (h + 34)
    a = np.ones((max(top + tall + 56, 660) + note, left + 330, 3)) * PAPER
    n = {q: sum(f["severity"] == q for f in p.findings) for q in SEV}
    px.text(a, 20, 14, p.name, INK, 3)
    px.text(a, 20, 46, f"{W * k - 2 * k:.0f} x {H * k - 2 * k:.0f} m, {len(p.rooms)} rooms, {n['FAIL']} fail, {n['WARN']} warn" + (", colour = share of the floor seen from there" if analysis else ""), INK, 2)
    step = 1.0 / k if s / k > 9 else 5.0 / k
    drawn = set()
    for i, f in enumerate(fl):
        x0, y0 = 20 + (i % cols) * (w + 20), top + (i // cols) * (h + 34) + 22
        cv = Canvas(a, x0, y0, lo, hi, s)
        px.text(a, x0, y0 - 20, f"floor {f}, z {p.floors[f]['z'] * k:g} m", INK, 2)
        _floor(p, cv, f, M, analysis, step, k, drawn)
        for j, q in enumerate(marks):
            if q.get("floor") == f and "x" in q:
                x = np.array([q["x"], q["y"]]) * p.s
                c = cv.at(x)
                px.disc(a, c, 13, PAPER)
                px.disc(a, c, 11, SEVCOL[q["severity"]])
                px.text(a, int(c[0] - 6 * len(str(j + 1)) + 1), int(c[1] - 7), str(j + 1), (1, 1, 1), 2)
    # scale bar and legend
    L = next(v for v in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000) if v / k * s > 90 or v == 1000)
    y = top + tall + 26
    px.poly(a, [(20, y), (20 + L / k * s, y), (20 + L / k * s, y + 8), (20, y + 8)], width=0, fill=INK)
    px.text(a, int(28 + L / k * s), y - 3, f"{L} m, grid {step * k:g} m", INK, 2)
    x, y = left + 6, top
    if analysis:
        px.text(a, x, y, "seen share: low", INK, 2)
        a[y + 22:y + 36, x:x + 200] = px.heat(np.linspace(0, 1, 200))
        px.text(a, x + 210, y + 20, "high", INK, 2)
        y += 50
    names = [(u, USE.get(u, COL["other room"]), "box") for u in dict.fromkeys(r["use"] for r in p.rooms if r["use"] in USE)] if not analysis else []
    names += [("other room", COL["other room"], "box")] if not analysis and any(r["use"] not in USE for r in p.rooms) else []
    names += [(q, c, "line" if "path" in q or "view" in q else "dot" if q in ("player, team a", "enemy, team b", "goal", "decision point") else "box") for q, c in COL.items() if q in drawn]
    for q, c, how in names:
        if how == "box":
            px.poly(a, [(x, y), (x + 24, y), (x + 24, y + 14), (x, y + 14)], INK, 1, True, c)
        elif how == "line":
            px.line(a, (x, y + 7), (x + 24, y + 7), c, 4)
        else:
            px.disc(a, (x + 12, y + 7), 7, c)
        px.text(a, x + 34, y, q, INK, 2)
        y += 24
    y = a.shape[0] - note
    for sev, t in text:
        for q in t:
            px.text(a, 20, y, q, SEVCOL[sev], 2) if 12 * len(q) < a.shape[1] - 30 else px.text(a, 20, y + 4, q, SEVCOL[sev], 1)
            y += 20
    return np.clip(a, 0, 1)


def _floor(p, cv, f, M, analysis, step, k, drawn):
    """Everything on one floor, from the ground up."""
    s = cv.s
    for r in sorted((r for r in p.rooms if r["floor"] == f), key=lambda r: -r["area"]):
        cv.fill(r["P"], USE.get(r["use"], COL["other room"]) if not analysis else COL["other room"])
        cv.line(r["P"], (0.72, 0.72, 0.70), 1, 6, True)
    if analysis:
        analysis(cv, f)
    for ax in (0, 1):
        for v in np.arange(math.ceil(cv.lo[ax] / step) * step, cv.hi[ax], step):
            g = np.array([[v, cv.lo[1]], [v, cv.hi[1]]]) if ax == 0 else np.array([[cv.lo[0], v], [cv.hi[0], v]])
            (x0, y0), (x1, y1) = np.rint(cv.at(g)).astype(int)
            q = (slice(min(y0, y1), max(y0, y1) + 1), slice(min(x0, x1), max(x0, x1) + 1))
            cv.a[q] = cv.a[q] * 0.90
    for q in p.links:
        if f not in (q["lo"][0], q["hi"][0]):
            continue
        drawn.add("stairs, arrow up")
        if "P" in q:
            cv.fill(q["P"], COL["stairs, arrow up"])
            nn = np.array([-q["u"][1], q["u"][0]]) * q["w"] / 2
            for i in range(q["n"] + 1):
                c = q["lo"][1] + q["u"] * q["run"] * i / q["n"]
                cv.line([c - nn, c + nn], INK)
        a, b = (q["lo"][1], q["hi"][1])
        if q["run"] > 0.2:
            u = (b - a) / q["run"]
            v = np.array([-u[1], u[0]])
            cv.line([a, b], INK, 3)
            cv.line([b - 0.35 * u + 0.25 * v, b, b - 0.35 * u - 0.25 * v], INK, 3)
        else:
            cv.dot(a, 6, COL["stairs, arrow up"])
        cv.label((a + b) / 2, q["id"], off=q["w"] / 2 * s + 4)
    for q in p.items:
        if q["floor"] != f:
            continue
        kind = {"blocks": "solid block", "props": "prop", "landmarks": "landmark"}.get(q["lst"])
        if kind is None:
            top = q["z"] - p.floors[f]["z"] + q["h"]
            (a, b), c = LIMITS["cover_low"][0], LIMITS["cover_high"][0]
            kind = "low cover" if a - 0.02 <= top <= b + 0.02 else "high cover" if top >= c - 0.02 else "cover of unclear height"
        drawn.add(kind)
        cv.fill(q["P"], COL[kind], 1.0 if q["solid"] else 0.5)
        cv.line(q["P"], INK, 1, close=True)
    for w in p.walls:
        if w["floor"] == f:
            drawn.add("wall")
            for part, z0, z1 in wall_parts(w):
                if z0 < 1e-6:
                    cv.fill(part, COL["wall"])
    for o in p.openings:
        if o["floor"] != f:
            continue
        a, b = o["at"] - o["wall"]["u"] * o["w"] / 2, o["at"] + o["wall"]["u"] * o["w"] / 2
        kind = "window" if o["kind"] == "window" else {"closed": "closed door", "locked": "locked door"}.get(o["state"])
        if kind:
            drawn.add(kind)
            cv.fill(strip(a, b, o["wall"]["t"]), COL[kind])
    done = set()
    for q in (M or {}).get("paths", []):
        if q.get("pts"):
            done.add(q["id"])
            kind = "critical path" if q["kind"] == "critical" else "other path"
            drawn.add(kind)
            for u, v in zip(q["pts"], q["pts"][1:]):
                if u[0] == v[0] == f:
                    cv.line(np.array([u[1:], v[1:]]) * p.s, COL[kind], 4 if kind == "critical path" else 3)
    for o in p.o["paths"] if M is None else []:
        kind = "critical path" if o["kind"] == "critical" else "other path"
        q = [p.pos[v] if isinstance(v, str) else (v[0], np.array(v[1:], float) * p.s) for v in o["via"] if not isinstance(v, str) or v in p.pos]
        drawn.add(kind)
        for u, v in zip(q, q[1:]):
            if u[0] == v[0] == f:
                cv.line([u[1], v[1]], COL[kind], 3, 12)
    see = [q for q in ((M or {}).get("sight") or {}).get("longest", [])[:1] if q["floor"] == f]
    for q in see:
        drawn.add("longest view")
        ab = np.array([q["a"], q["b"]]) * p.s
        cv.line(ab, COL["longest view"], 2, 10)
    for o in p.o["spawns"]:
        if o["floor"] == f:
            kind = "enemy, team b" if o.get("team") in ("enemy", "b") else "player, team a"
            drawn.add(kind)
            t = math.radians(o.get("yaw") or 0)
            x = o["at"][:2]
            if o.get("yaw") is not None:
                cv.line([x, x + np.array([math.cos(t), math.sin(t)]) * 24 / s], COL[kind], 3)
            cv.dot(x, 7, COL[kind])
            cv.label(x, o["id"], COL[kind], off=11, must=True)
    for lst, kind in (("goals", "goal"), ("nodes", "decision point")):
        for o in p.o[lst]:
            if o["floor"] == f:
                drawn.add(kind)
                cv.dot(o["at"][:2], 7 if lst == "goals" else 5, COL[kind])
                cv.label(o["at"][:2], o["id"], np.array(COL[kind]) * 0.7, off=11, must=lst == "goals")
    for r in p.rooms:
        if r["floor"] == f:
            cv.label(r["mid"], r["id"], INK, 2, must=True)
            q = r["P"].max(0) - r["P"].min(0)
            cv.label(r["mid"], f"{q[0] * k:.1f} x {q[1] * k:.1f} m", (0.35, 0.36, 0.40), 1)
    for q in p.items:
        if q["floor"] == f and q["lst"] == "landmarks":
            cv.label(q["at"], q["id"], COL["landmark"], off=float(np.ptp(q["P"][:, 0])) / 2 * s + 4, must=True)
    for o in p.openings:
        if o["floor"] == f and o["kind"] == "door":
            cv.label(o["at"], f"{o['id']} {o['w'] * k:.2f}", INK, 1, off=o["wall"]["t"] / 2 * s + 5, above=abs(o["wall"]["u"][0]) > 0.7)
    for q in p.items:
        if q["floor"] == f and q["lst"] == "cover":
            half = float(np.ptp(q["P"][:, 0])) / 2 * s
            cv.label(q["at"], q["id"], INK, 1, off=0 if 3 * len(q["id"]) < half - 1 else half + 3)
    for q in see:
        a, b = np.array([q["a"], q["b"]]) * p.s
        cv.label(a * 0.65 + b * 0.35, f"{q['length'] * p.k:.1f} m", (0.75, 0.1, 0.1), off=6)


# ---------------------------------------------------------------------------------------------------- compare two versions, first level
def diff(old, new, quiet=False):
    """Added, removed and changed entries by id; moves in metres."""
    A, B = load(old), load(new)
    out = []
    for lst in LISTS:
        a, b = ({o["id"]: o for o in q.d[lst] if isinstance(o, dict) and "id" in o} for q in (A, B))
        out += [dict(list=lst, id=i, change="removed") for i in a if i not in b] + [dict(list=lst, id=i, change="added") for i in b if i not in a]
        for i in a:
            if i in b and a[i] != b[i]:
                q = dict(list=lst, id=i, change="changed", fields={k: [a[i].get(k), b[i].get(k)] for k in {**a[i], **b[i]} if a[i].get(k) != b[i].get(k)})
                if i in A.pos and i in B.pos and lst not in ("paths", "beats") and A.pos[i][0] == B.pos[i][0]:
                    d = float(np.linalg.norm(B.pos[i][1] / B.s * B.k - A.pos[i][1] / A.s * A.k))
                    if d > 1e-4:
                        q["moved_m"] = round(d, 3)
                out.append(q)
    for k in ("units", "mode", "player", "limits", "wall"):
        if A.d.get(k) != B.d.get(k):
            out.append(dict(list="file", id=k, change="changed", fields={k: [A.d.get(k), B.d.get(k)]}))
    if not quiet:
        print(f"{len(out)} changes")
        for q in out:
            print(f"  {q['change']:<8}{q['list']} {q['id']}" + (f", moved {q['moved_m']:g} m" if "moved_m" in q else "") + "".join(f", {k}: {json.dumps(v[0])} -> {json.dumps(v[1])}" for k, v in q.get("fields", {}).items()))
    return dict(ok=True, changes=out)


def starter():
    """A small level that passes every check: start, fight with cover, way round through a service corridor with a reward, exit."""
    return {
        "schema": SCHEMA, "name": "starter", "units": "m", "mode": "sp", "player": dict(PLAYER), "limits": {"sight_max": 24, "cover_gap": 7}, "wall": {"thickness": 0.2},
        "floors": [{"id": "F0", "z": 0, "height": 3.2}],
        "rooms": [{"id": "entry", "rect": [0, 0, 6, 6], "use": "start"}, {"id": "hall", "rect": [6, 0, 22, 12], "use": "combat"}, {"id": "service", "rect": [6, 12, 22, 15], "use": "corridor"},
                  {"id": "store", "rect": [22, 11, 27, 15], "use": "reward"}, {"id": "lift", "rect": [22, 0, 27, 6], "use": "exit"}],
        "blocks": [{"id": "pillar_w", "at": [10, 3.4], "size": [1, 2.4], "height": 3.2}, {"id": "pillar_e", "at": [18, 7.6], "size": [1, 2.4], "height": 3.2}],
        "doors": [{"id": "d_entry", "at": [6, 4.2], "width": 1.2, "height": 2.2}, {"id": "d_lift", "at": [22, 2], "width": 1.2, "height": 2.2}, {"id": "d_west", "at": [8.5, 12], "width": 1.2, "height": 2.2},
                  {"id": "d_east", "at": [17, 12], "width": 1.2, "height": 2.2}, {"id": "d_store", "at": [22, 13.2], "width": 1.2, "height": 2.2}],
        "cover": [{"id": "crate_1", "at": [10, 8], "size": [0.8, 2, 1.1]}, {"id": "crate_2", "at": [14.5, 3.5], "size": [0.8, 2, 1.1]}, {"id": "crate_3", "at": [18, 3], "size": [0.8, 1.6, 1.1]}],
        "landmarks": [{"id": "turbine", "at": [12, 7.6], "size": [2, 2, 2.8]}],
        "spawns": [{"id": "player_1", "at": [2, 1.5], "yaw": 45, "team": "player"}, {"id": "enemy_1", "at": [20, 5], "yaw": 180, "team": "enemy"}, {"id": "enemy_2", "at": [18.5, 10.2], "yaw": 180, "team": "enemy"}],
        "goals": [{"id": "way_out", "at": [25, 3], "kind": "exit"}, {"id": "ammo", "at": [25, 13], "kind": "reward"}],
        "nodes": [{"id": "choice", "at": [7.5, 6], "kind": "decision", "sees": ["turbine"]}],
        "paths": [{"id": "main", "kind": "critical", "via": ["player_1", "choice", "way_out"], "time_s": 7}, {"id": "round", "kind": "flank", "via": ["choice", "d_west", "service", "d_east", "way_out"]}],
        "beats": [{"id": "look", "room": "entry", "kind": "calm", "intensity": 1, "time_s": 10}, {"id": "fight", "room": "hall", "kind": "combat", "intensity": 7, "time_s": 60}, {"id": "rest", "room": "lift", "kind": "calm", "intensity": 1, "time_s": 10}]}


# ---------------------------------------------------------------------------------------------------- command line
def report(p, extra=None, lines=30):
    """Findings as short text, worst first."""
    n = {s: sum(q["severity"] == s for q in p.findings) for s in SEV}
    print(f"{p.name}: {'FAIL' if n['FAIL'] else 'WARN' if n['WARN'] else 'PASS'}  ({n['FAIL']} fail, {n['WARN']} warn, {n['INFO']} info), lengths in {p.units}" + (f"  {extra}" if extra else ""))
    for q in p.findings[:lines]:
        at = f" @ {q.get('floor', '')} ({q['x']:g}, {q['y']:g})" if "x" in q else ""
        lim = f" [limit {q['limit']} {q.get('unit', '')}, {q['source']}]" if "limit" in q and "source" in q else ""
        print(f"  {q['severity']:<5}{q['code']}: {q['msg']}{at}{lim}" + (f" -> {q['fix']}" if "fix" in q else ""))
    if len(p.findings) > lines:
        print(f"  ... {len(p.findings) - lines} more in the JSON")
    return n


def verdict(p):
    n = {s: sum(q["severity"] == s for q in p.findings) for s in SEV}
    return dict(ok=n["FAIL"] == 0, verdict="FAIL" if n["FAIL"] else "WARN" if n["WARN"] else "PASS", counts=n, units=p.units, findings=p.findings, checked=getattr(p, "did", {}))


def _plain(o):
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return np.round(o, 4).tolist()
    return str(o)


def emit(r):
    """The one machine-readable line of every pack script."""
    print("@@JSON@@" + json.dumps(r, separators=(",", ":"), default=_plain), flush=True)
    return r


def argv():
    """Arguments after `--` inside Blender, all of them in host Python."""
    a = sys.argv[1:]
    return a[a.index("--") + 1:] if "--" in a else ([] if "bpy" in sys.modules else a)


def run(cmd="check", level=None, new=None, out=None, name=None, metrics=None, quiet=False):
    """One entry for all commands; returns a dict with `ok`."""
    if cmd == "init":
        d = starter()
        d["name"] = name or d["name"]
        out = out or f"{d['name']}.json"
        save(d, out)
        p = load(d)
        check(p)
        return dict(verdict(p), file=os.path.abspath(out), next="edit the file, then: layout.py check, level_metrics.py, layout.py draw")
    if cmd == "check":
        p = load(level)
        check(p)
        if not quiet:
            report(p)
        return dict(verdict(p), graph=p.graph)
    if cmd == "draw":
        p = load(level)
        check(p)
        M = None
        if metrics:
            with open(metrics, encoding="utf-8") as h:
                M = json.load(h)
        out = px.save(out or os.path.splitext(level)[0] + "_plan.png", draw(p, M))
        return dict(ok=True, file=out, note="routes are straight lines between stops; pass --metrics from level_metrics.py for the walked routes" if M is None else "routes as walked by level_metrics.py")
    if cmd == "diff":
        return diff(level, new, quiet)
    raise ValueError(f"unknown command {cmd!r}")


def save(d, path):
    """JSON with one list entry per line: easy to read, to edit and to compare."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    rows = []
    for k, v in d.items():
        if isinstance(v, list) and v and isinstance(v[0], dict):
            rows.append(f' {json.dumps(k)}: [\n' + ",\n".join("  " + json.dumps(o, default=_plain) for o in v) + "\n ]")
        else:
            rows.append(f" {json.dumps(k)}: {json.dumps(v, default=_plain)}")
    with open(path, "w", encoding="utf-8", newline="\n") as h:
        h.write("{\n" + ",\n".join(rows) + "\n}\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("init", help="write a small correct level to edit")
    q.add_argument("--name")
    q.add_argument("--out", required=True)
    q = sub.add_parser("check", help="plan errors, worst first")
    q.add_argument("level")
    q = sub.add_parser("draw", help="plan as a picture")
    q.add_argument("level")
    q.add_argument("--out")
    q.add_argument("--metrics", help="metrics.json of level_metrics.py: walked routes, widths, sight lines")
    q = sub.add_parser("diff", help="what changed between two versions")
    q.add_argument("level")
    q.add_argument("new")
    a = ap.parse_args(argv())
    try:
        r = run(**vars(a))
    except Exception as e:  # one clear line instead of a traceback
        r = dict(ok=False, error=f"{type(e).__name__}: {e}")
        print("ERROR " + r["error"])
    emit(r)
    sys.exit(0 if r["ok"] else 1)


if __name__ == "__main__":
    main()
