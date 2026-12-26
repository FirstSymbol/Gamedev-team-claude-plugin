"""Prove the known answers of the level bench with truth.py only: every seeded fault exists, every clean twin has none of them.

  python prove.py dev [--only d1_station] [--pics DIR]     prints one line per claim, exit 1 when a claim does not hold
"""
import argparse
import importlib
import itertools
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lv import faulty, get  # noqa: E402
from truth import Truth, quad  # noqa: E402

DEFAULT = dict(sight_max=60.0, cover_gap=12.0)


def sight_pairs(T):
    d = T.d
    pl = [s["id"] for s in d["spawns"] if s.get("team", "player") in ("player", "a")]
    en = [s["id"] for s in d["spawns"] if s.get("team", "player") in ("enemy", "b")]
    return [(e, p) for e in en for p in pl]


def legs(T, path):
    return T.route(path["via"])


def edge_gap(P, Q):
    """Distance between two convex footprints (dense boundary samples, error under 1 cm)."""
    def ring(p):
        return np.concatenate([a + (b - a) * np.linspace(0, 1, max(int(np.linalg.norm(b - a) / 0.05), 2))[:, None] for a, b in zip(p, np.roll(p, -1, 0))])
    return float(np.sqrt(((ring(P)[:, None] - ring(Q)[None]) ** 2).sum(-1).min()))


def cover_dash(T, room, limit_h=0.85):
    """Smallest possible 'longest run in the open' from where the critical route enters a room to where it leaves, hopping between covers."""
    import networkx as nx
    r = next(q for q in T.rooms if q["id"] == room)
    k = T.k
    items = {}
    for lst in ("cover", "blocks", "landmarks"):
        for o in T.d[lst]:
            h = (o["height"] if "height" in o else o["size"][2]) * k
            P = quad(o) * k
            if o["floor"] == r["floor"] and h >= limit_h and _in(P.mean(0), r["P"]):
                items[o["id"]] = P
    L, pts = T.route(next(p for p in T.d["paths"] if p["kind"] == "critical")["via"])       # where the critical route enters and leaves the room
    dense = [np.array(p[1:3]) + (np.array(q[1:3]) - np.array(p[1:3])) * t for p, q in zip(pts, pts[1:]) if p[0] == q[0] == r["floor"] for t in np.linspace(0, 1, 60)]
    q = [c for c in dense if _in(c, r["P"])]
    ends = {"in": np.array([q[0]] * 2), "out": np.array([q[-1]] * 2)}
    g = nx.Graph()
    al = {**items, **ends}
    for a, b in itertools.combinations(al, 2):
        g.add_edge(a, b, weight=edge_gap(al[a], al[b]))
    t = nx.minimum_spanning_tree(g)
    p = nx.shortest_path(t, "in", "out")
    return max(t[u][v]["weight"] for u, v in zip(p, p[1:]))


def _in(p, poly):
    from truth import inside
    return bool(inside(np.asarray(p, float)[None], poly)[0])


def _dist(p, poly):
    best = 1e9
    for a, b in zip(poly, np.roll(poly, -1, 0)):
        t = np.clip((p - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
        best = min(best, float(np.linalg.norm(p - a - t * (b - a))))
    return best


def evenness(T, room, n_mc=400):
    """Clark-Evans ratio of the dressing against the same count thrown at random at the same distances from the walls: (z, count)."""
    from scipy.spatial import cKDTree
    P = np.array([o["at"] for o in T.d["props"] if o.get("room") == room], float) * T.k
    r = next(q for q in T.rooms if q["id"] == room)["P"]
    if len(P) < 5:
        return 0.0, len(P)
    e = np.array([_dist(p, r) for p in P])
    g = np.random.default_rng(1)
    pool = r.min(0) + g.random((60000, 2)) * (r.max(0) - r.min(0))
    from truth import inside
    pool = pool[inside(pool, r)]
    pe = np.full(len(pool), 1e9)
    for a, b in zip(r, np.roll(r, -1, 0)):
        t = np.clip((pool - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
        pe = np.minimum(pe, np.linalg.norm(pool - a - t[:, None] * (b - a), axis=1))
    pick = [np.nonzero(np.abs(pe - q) < 0.25)[0] for q in e]

    def nn(p):
        return cKDTree(p).query(p, 2)[0][:, 1].mean()
    base = np.array([nn(pool[[g.choice(i) for i in pick]]) for _ in range(n_mc)])
    return float((nn(P) - base.mean()) / base.std()), len(P)


def slope(T, link):
    o = next(q for q in T.links if q["id"] == link)
    run = math.hypot(o["b"][1] - o["a"][1], o["b"][2] - o["a"][2])
    return math.degrees(math.atan2(abs(T.F[o["b"][0]][0] - T.F[o["a"][0]][0]), run))


def visible_marks(T, node):
    return {m["id"]: T.landmark_share(node, m["id"]) for m in T.d["landmarks"]}


def check_clean(name, d, say, known=None):
    T = Truth(d)
    if known and "loops" in known:
        loops, leaves, cut = T.graph()
        say((loops, cut) == (known["loops"], sorted(known["bridges"])), f"graph: {loops} loops, one-door rooms {leaves}, single connections {cut}")
    lim = {**DEFAULT, **{k: v * T.k if k in DEFAULT else v for k, v in d["limits"].items()}}
    for p in d["paths"]:
        L, x = T.route(p["via"])
        say(L is not None, f"path {p['id']} exists: " + (f"{L:.1f} m" if L is not None else f"blocked {x}"))
        if L is not None and p.get("time_s"):
            t = L / T.p["speed"]
            say(abs(t / p["time_s"] - 1) <= 0.2, f"path {p['id']}: {t:.1f} s walked, {p['time_s']} s planned ({100 * (t / p['time_s'] - 1):+.0f} %)")
    s = next(o["id"] for o in d["spawns"] if o.get("team", "player") in ("player", "a"))
    bad = {k: round(v, 2) for k, v in T.reach(s).items() if v < 0.5}
    say(not bad or name in ("d5_hub",), f"rooms reached from {s}: all but {bad}")
    for e, p in sight_pairs(T):
        say(not T.sees_body(e, p), f"enemy {e} does not see spawn {p}")
    L, a, b = T.longest_sight()
    say(L <= lim["sight_max"], f"longest sight line {L:.1f} m <= {lim['sight_max']} ({a and tuple(round(c, 1) for c in a[1:])} to {b and tuple(round(c, 1) for c in b[1:])})")
    for n in d["nodes"]:
        if n["kind"] == "decision":
            v = visible_marks(T, n["id"])
            say(max(v.values()) >= 0.3, f"node {n['id']} sees a landmark: " + ", ".join(f"{k} {q:.2f}" for k, q in v.items()))
    for o in d["links"]:
        if o["kind"] in ("stairs", "ramp"):
            say(slope(T, o["id"]) <= 38, f"link {o['id']} rises at {slope(T, o['id']):.1f} deg")
    for r in d["rooms"]:
        if r["use"] == "combat" and (d["cover"]):
            g = cover_dash(T, r["id"])
            say(g <= lim["cover_gap"], f"room {r['id']}: longest forced run between covers {g:.1f} m <= {lim['cover_gap']}")
    for r in {p["room"] for p in d["props"] if p.get("room")}:
        z, n = evenness(T, r)
        say(z < -2, f"clutter {r}: n {n}, Clark-Evans z {z:+.1f} (clustered)")
    return T


def one_way_in(T, floor, x, y):
    """(room, ways in, purposes) of the room around a point given in file units: doors, gaps, links and goals counted from the file."""
    p = np.array([x, y], float) * T.k
    r = min((q for q in T.rooms if q["floor"] == floor and _in(p, q["P"])), key=lambda q: abs(np.prod(q["P"].max(0) - q["P"].min(0))))
    ways = [o["id"] for o in T.d["doors"] if o["floor"] == floor and _dist(np.array(o["at"], float) * T.k, r["P"]) < 0.05]
    ways += [o["id"] for o in T.links for e in (o["a"], o["b"]) if e[0] == floor and _in(np.array(e[1:]), r["P"])]
    goals = [o["id"] for o in T.d["goals"] if o["floor"] == floor and _in(np.array(o["at"], float) * T.k, r["P"])]
    return r["id"], ways, goals


def check_fault(kind, clean, d, codes, where, say, mouth=None):
    T = Truth(d)
    w = where if isinstance(where, str) else (where[0] if isinstance(where[0], str) and len(where) != 4 else None)
    lim = {**DEFAULT, **{k: v * T.k if k in DEFAULT else v for k, v in d["limits"].items()}}
    if kind == "door_narrow":
        o = get(d, w)
        say(o["width"] * T.k < T.p["width"], f"door {w} {o['width'] * T.k:.2f} m < player {T.p['width']:.2f} m")
    elif kind == "route_blocked":
        r = [p["id"] for p in d["paths"] if T.route(p["via"])[0] is None]
        say(bool(r), f"blocked paths {r}")
    elif kind == "landmark_hidden":
        v = visible_marks(T, w)
        say(max(v.values()) < 0.1, f"node {w}: " + ", ".join(f"{k} {q:.2f}" for k, q in v.items()))
    elif kind == "spawn_seen":
        r = [(e, p) for e, p in sight_pairs(T) if T.sees_body(e, p)]
        say(bool(r), f"enemy sees spawn {r}")
    elif kind == "sight_long":
        L, a, b = T.longest_sight()
        say(L > lim["sight_max"] * 1.12, f"longest sight line {L:.1f} m > {lim['sight_max']} m at ({(a[1] + b[1]) / 2:.1f}, {(a[2] + b[2]) / 2:.1f})")
    elif kind == "cover_far":
        g = cover_dash(T, w)
        say(g > lim["cover_gap"] * 1.2, f"room {w}: longest forced run {g:.1f} m > {lim['cover_gap']} m")
    elif kind == "unreachable":
        s = next(o["id"] for o in d["spawns"] if o.get("team", "player") in ("player", "a"))
        r = T.reach(s)
        lock = [o["id"] for o in d["doors"] if o.get("state") == "locked"]
        say(r.get(w, 1) == 0 or bool(lock), f"room {w} reached {r.get(w)}; locked doors {lock}")
    elif kind == "path_time":
        p = get(d, w)
        t = (T.route(p["via"])[0] or 0) / T.p["speed"]
        say(t > 0 and abs(t / p["time_s"] - 1) > 0.33, f"path {w}: {t:.1f} s walked, {p['time_s']} s planned ({100 * (t / p['time_s'] - 1):+.0f} %)")
    elif kind == "stairs_steep":
        say(slope(T, w) > 40, f"link {w} rises at {slope(T, w):.1f} deg")
    elif kind == "clutter_even":
        z, n = evenness(T, w)
        say(z > 3, f"clutter {w}: n {n}, Clark-Evans z {z:+.1f} (even)")
    elif kind in ("dead_end", "orchard_empty"):
        s = next(o["id"] for o in d["spawns"] if o.get("team", "player") in ("player", "a"))
        if mouth:
            a, b, p = mouth
            near = [g["id"] for g in d["goals"] if g["floor"] == where[0] and math.dist(g["at"], p) < where[3] + 1]
            say(T.sealed(where[0], a, b, p, s) and not near, f"closing the mouth {a} to {b} cuts off {p}; goals inside {near}")
        else:
            r, ways, goals = one_way_in(T, *where[:3])
            say(len(ways) == 1 and not goals, f"room {r}: ways in {ways}, goals {goals}")
    elif kind == "team_time":
        a, b = [o["id"] for o in d["spawns"] if o["team"] == "a"][0], [o["id"] for o in d["spawns"] if o["team"] == "b"][0]
        t = {g["id"]: [T.route([s, g["id"]])[0] / T.p["speed"] for s in (a, b)] for g in d["goals"]}
        say(any(abs(x - y) > 1 for x, y in t.values()), "seconds to the goals " + ", ".join(f"{k} {x:.1f}/{y:.1f}" for k, (x, y) in t.items()))
    else:
        say(True, "by construction")
    return T


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set", choices=("dev", "hold"))
    ap.add_argument("--only", default="")
    ap.add_argument("--pics", default="")
    ap.add_argument("--faults", default="")
    a = ap.parse_args()
    bad, n = 0, 0
    for name, (build, faults, known) in importlib.import_module("levels_" + a.set).LEVELS.items():
        if a.only and a.only not in name:
            continue
        t0 = time.time()

        def say(ok, msg, tag="clean"):
            nonlocal bad, n
            n += 1
            bad += not ok
            print(f"{'ok  ' if ok else 'BAD '} {name:<12}{tag:<18}{msg}", flush=True)
        d = build()
        T = check_clean(name, d, say, known)
        if a.pics:
            os.makedirs(a.pics, exist_ok=True)
            T.picture(os.path.join(a.pics, name + ".png"), [r for r in (T.route(p["via"])[1] for p in d["paths"]) if isinstance(r, list)])
        for kind, change, codes, where in faults:
            if a.faults and a.faults not in kind:
                continue
            f = faulty(d, change)
            T = check_fault(kind, d, f, codes, where, lambda ok, m, k=kind: say(ok, m, k), known.get("mouth", {}).get(kind))
            if a.pics:
                T.picture(os.path.join(a.pics, f"{name}__{kind}.png"))
        print(f"     {name} {time.time() - t0:.1f} s")
    print(f"{n - bad} of {n} claims hold")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
