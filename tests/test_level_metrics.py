"""layout.py and level_metrics.py: a corridor with answers known by hand, the starter level with one fault at a time, units, pictures,
command line, and the example of layout-checks.md. Host Python, numpy only.

Run: python tests/test_level_metrics.py        (the large bench with independent answers: tests/level_bench/grade.py)
"""
import copy
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "plugins", "studio", "skills", "level-designer")
sys.path.insert(0, os.path.join(SKILL, "scripts"))
import layout as L  # noqa: E402
import level_metrics as M  # noqa: E402

BAD = []


def ok(cond, what):
    print(("ok    " if cond else "FAIL  ") + what, flush=True)
    if not cond:
        BAD.append(what)


def near(a, b, tol, what):
    ok(a is not None and abs(a - b) <= tol, f"{what}: {a} (known {b:.3f} +-{tol:g})")


def corridor(k=1.0):
    """20 x 2 m between wall middles, wall 0.2: clear 19.8 x 1.8. k = length of a metre in file units."""
    v = lambda *a: [q * k for q in a]  # noqa: E731
    return {"schema": "level_layout/1", "name": "corridor", "units": {1.0: "m", 100.0: "cm"}[k], "mode": "mp",
            "player": dict(width=0.8 * k, height=1.8 * k, eye=1.6 * k, crouch_eye=k, speed=4 * k, sprint=6 * k, step=0.3 * k), "wall": {"thickness": 0.2 * k},
            "floors": [{"id": "F0", "z": 0, "height": 3 * k}], "rooms": [{"id": "c", "rect": v(0, 0, 20, 2), "use": "corridor"}],
            "spawns": [{"id": "a1", "at": v(1, 1), "team": "a"}, {"id": "b1", "at": v(19, 1), "team": "b"}], "goals": [{"id": "flag", "at": v(7, 1), "kind": "objective"}],
            "paths": [{"id": "way", "kind": "critical", "via": ["a1", "b1"], "time_s": 4.5}], "limits": {"team_gap_s": 5, "contact_s": [2, 3]}}


def pick(d, lst, id):  # noqa: A002
    return next(o for o in d[lst] if o["id"] == id)


FAULTS = [      # code, part of level_metrics.py that finds it (empty: layout.py), change of the starter level
    ("DOOR_NARROW", "", lambda d: pick(d, "doors", "d_lift").update(width=0.6)),
    ("DOOR_NO_WALL", "", lambda d: pick(d, "doors", "d_lift").update(at=[20, 2])),
    ("ROOM_NO_DOOR", "", lambda d: d["doors"].remove(pick(d, "doors", "d_store"))),
    ("KEY_MISSING", "", lambda d: pick(d, "doors", "d_store").update(state="locked")),
    ("COVER_HEIGHT", "", lambda d: pick(d, "cover", "crate_1").update(size=[0.8, 2, 1.5])),
    ("DEAD_END", "", lambda d: (d["goals"].remove(pick(d, "goals", "ammo")), pick(d, "rooms", "store").update(use="corridor"))),
    ("ROUTE_BLOCKED", "routes", lambda d: d["blocks"].append({"id": "rubble", "at": [21.2, 2], "size": [1.2, 3], "height": 2})),
    ("ROUTE_NARROW", "routes", lambda d: d["blocks"].append({"id": "shelf", "at": [15.5, 13.1], "size": [1, 1.7], "height": 2})),
    ("PATH_TIME", "routes", lambda d: pick(d, "paths", "main").update(time_s=4)),
    ("SIGHT_LONG", "sight", lambda d: d["landmarks"][0].update(at=[14, 9])),
    ("SPAWN_SEEN", "spawns", lambda d: pick(d, "spawns", "enemy_1").update(at=[8, 5.5])),
    ("LANDMARK_HIDDEN", "landmarks", lambda d: d["blocks"].append({"id": "screen", "at": [9.2, 7], "size": [0.3, 4], "height": 3.2})),
    ("COVER_FAR", "cover", lambda d: (d["cover"].clear(), d["blocks"].clear(), d["landmarks"].clear(), d["nodes"].clear(), pick(d, "paths", "main").update(via=["player_1", "way_out"]))),
]


def main():
    root = os.environ.get("STUDIO_TEST_TMP") or tempfile.gettempdir()
    os.makedirs(root, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="level_metrics_", dir=root)
    try:
        for k in (1.0, 100.0):
            r = M.run(corridor(k), only="routes,sight,spawns", pictures=False, quiet=True)
            u = r["units"]
            p = r["paths"][0]
            ok([q["code"] for q in r["findings"]] == ["SPAWN_SEEN"], f"corridor in {u}: only the open view between the spawns is found: {[q['msg'] for q in r['findings']]}")
            near(p["length"] / k, 18.0, 0.1, f"{u} path length")
            near(p["time_s"], 4.5, 0.03, f"{u} walking time")
            near(p["width"]["min"] / k, 1.8, 0.101, f"{u} clear width, one cell of the raster")
            near(r["sight"]["longest"][0]["length"] / k, math.hypot(19.8, 1.8), 0.05, f"{u} longest view")
            near(r["contact"]["time_s"], 2.25, 0.1, f"{u} first contact of two teams")
            near(r["team_times"]["flag"][0], 1.5, 0.1, f"{u} team a at the flag")
            near(r["team_times"]["flag"][1], 3.0, 0.1, f"{u} team b at the flag")
        d = corridor()
        d["limits"]["contact_s"] = [5, 12]
        ok("CONTACT_TIME" in [q["code"] for q in M.run(d, only="spawns", pictures=False, quiet=True)["findings"]], "contact earlier than planned is found")

        base = L.starter()
        d = copy.deepcopy(base)
        pick(d, "doors", "d_store")["width"] = 0.6
        d["paths"] = [{"id": "store", "kind": "optional", "via": ["d_store", "ammo"]}]
        ok("ROUTE_BLOCKED" in [q["code"] for q in M.run(d, only="routes", pictures=False, quiet=True)["findings"]], "a route that starts in a door narrower than the player is blocked")
        r = M.run(base, out=os.path.join(tmp, "s"), quiet=True)
        ok(r["verdict"] == "PASS" and not r["findings"], f"starter level is clean: {[q['msg'] for q in r['findings']]}")
        ok(r["graph"]["loops"] == 1 and sorted(r["graph"]["bridges"]) == ["d_entry", "d_lift", "d_store"], "starter: one loop, three single connections")
        for f in ("plan", "analysis"):
            a = L.px.load(r["files"][f])
            ok(a.shape[1] <= 2000 and a.std() > 0.05, f"{f}.png {a.shape[1]} x {a.shape[0]}")
        wall, floor = (0.20, 0.21, 0.24), (0.97, 0.85, 0.80)
        a = L.px.load(r["files"]["plan"])[..., :3]
        ok(all((abs(a - c).max(-1) < 0.02).sum() > 2000 for c in (wall, floor)), "plan shows walls and the combat floor")
        for code, part, change in FAULTS:
            d = copy.deepcopy(base)
            change(d)
            if part:
                f = M.run(d, only=part, pictures=False, quiet=True)["findings"]
            else:
                f = L.check(L.load(d))
            f = [q for q in f if q["code"] == code]
            ok(bool(f) and all(q.get("fix") for q in f) and f[0]["severity"] != "INFO", f"fault {code}: " + (f[0]["msg"] if f else "not found"))

        text = open(os.path.join(SKILL, "references", "layout-checks.md"), encoding="utf-8").read()
        d = json.loads(re.search(r"```json\n(.*?)```", text, re.S).group(1))
        r = M.run(d, pictures=False, quiet=True)
        ok(r["verdict"] == "PASS", f"example of layout-checks.md passes: {[q['msg'] for q in r['findings']]}")
        known = "".join(open(os.path.join(SKILL, "scripts", f), encoding="utf-8").read() for f in ("layout.py", "level_metrics.py"))
        codes = set(re.findall(r"`([A-Z]+(?:_[A-Z]+)+)`", text))
        ok(codes and all(f'"{c}"' in known for c in codes), f"the {len(codes)} finding codes named there exist: {[c for c in codes if f'{chr(34)}{c}{chr(34)}' not in known]}")

        def cli(*a):
            q = subprocess.run([sys.executable, os.path.join(SKILL, "scripts", "layout.py"), *a], capture_output=True, text=True)
            j = [json.loads(s[8:]) for s in q.stdout.splitlines() if s.startswith("@@JSON@@")]
            return q.returncode, j
        a, b = os.path.join(tmp, "a.json"), os.path.join(tmp, "b.json")
        c, j = cli("init", "--out", a, "--name", "t")
        ok(c == 0 and len(j) == 1 and j[0]["verdict"] == "PASS", "init writes a clean level")
        d = json.load(open(a, encoding="utf-8"))
        pick(d, "doors", "d_lift")["at"] = [22, 9]
        L.save(d, b)
        c, j = cli("check", b)
        ok(c == 1 and len(j) == 1 and not j[0]["ok"], "check exits 1 on a FAIL")
        c, j = cli("diff", a, b)
        ok(c == 0 and [(q["id"], q["moved_m"]) for q in j[0]["changes"]] == [("d_lift", 7.0)], f"diff names the moved door: {j[0].get('changes')}")
        c, j = cli("draw", b, "--out", os.path.join(tmp, "b.png"))
        ok(c == 0 and os.path.getsize(j[0]["file"]) > 5000, "draw writes a picture of a level with faults")
        open(b, "w").write("{ not json")
        c, j = cli("check", b)
        ok(c == 1 and len(j) == 1 and "line 1" in j[0]["error"], "a broken file gives one clear error")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{'FAILED: ' + '; '.join(BAD) if BAD else 'all checks passed'}")
    return 1 if BAD else 0


if __name__ == "__main__":
    sys.exit(main())
