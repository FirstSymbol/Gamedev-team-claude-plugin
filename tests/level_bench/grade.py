"""Grade level_metrics.py on the level bench. Calls the tool as a program and reads its metrics.json; never imports it.

  python grade.py dev [--only d1_station] [--faults door] [--truth] [--out DIR]
  python grade.py hold          the frozen set: its hash is checked first, run it once per release of the tool

A fault counts as found when the faulty level has a WARN or FAIL that the clean twin does not have, with one of the expected codes, at the expected
place (an id of the fault or a point within the given radius). A clean twin must have no FAIL; its WARNs are listed and counted.
--truth also compares path lengths, the longest view and the graph with truth.py (scipy + networkx on a 5 cm raster, written before the tool).
"""
import argparse
import hashlib
import importlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _lv import faulty  # noqa: E402

SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "level-designer", "scripts"))


def call(d, tmp, *extra):
    """Run the tool on a level dict -> (metrics dict, wall seconds)."""
    src, out = os.path.join(tmp, "level.json"), os.path.join(tmp, "out")
    shutil.rmtree(out, ignore_errors=True)
    with open(src, "w", encoding="utf-8") as h:
        json.dump(d, h)
    t = time.time()
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "level_metrics.py"), src, "--out", out, "--no-pictures", *extra], capture_output=True, text=True, timeout=300)
    t = time.time() - t
    f = os.path.join(out, "metrics.json")
    if not os.path.exists(f):
        return {"error": (r.stdout + r.stderr)[-600:], "findings": []}, t
    with open(f, encoding="utf-8") as h:
        return json.load(h), t


def key(q):
    return q["code"], tuple(sorted(q.get("ids", [])))


def placed(q, where):
    if isinstance(where, str):
        return where in q.get("ids", [])
    if len(where) == 4 and not all(isinstance(w, str) for w in where):
        return q.get("floor") == where[0] and "x" in q and math.dist((q["x"], q["y"]), where[1:3]) <= where[3]
    return any(w in q.get("ids", []) for w in where)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set", choices=("dev", "hold"))
    ap.add_argument("--only", default="")
    ap.add_argument("--faults", default="")
    ap.add_argument("--truth", action="store_true")
    ap.add_argument("--out", default="", help="folder for the result table (JSON)")
    a = ap.parse_args()
    if a.set == "hold":
        h = hashlib.sha256(open(os.path.join(HERE, "levels_hold.py"), "rb").read()).hexdigest()
        want = json.load(open(os.path.join(HERE, "frozen.json")))["levels_hold.py"]
        if h != want:
            sys.exit(f"levels_hold.py was changed after it was frozen ({h[:12]} instead of {want[:12]})")
    root = os.environ.get("STUDIO_TEST_TMP") or tempfile.gettempdir()
    os.makedirs(root, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="level_grade_", dir=root)
    rows, clean, times, errors = [], {}, [], []
    try:
        for name, (build, faults, known) in importlib.import_module("levels_" + a.set).LEVELS.items():
            if a.only and a.only not in name:
                continue
            d = build()
            base, t = call(d, tmp)
            times.append(t)
            bad = {s: [q for q in base["findings"] if q["severity"] == s] for s in ("FAIL", "WARN")}
            clean[name] = {s: [q["code"] for q in v] for s, v in bad.items()}
            print(f"{name:<12}clean      {t:4.1f} s  " + (f"{len(bad['FAIL'])} FAIL {len(bad['WARN'])} WARN" if "error" not in base else "CRASH " + base["error"]), flush=True)
            for q in bad["FAIL"] + bad["WARN"]:
                print(f"             {q['severity']} {q['code']}: {q['msg']}")
            if a.truth and "error" not in base:
                errors.append(compare(name, d, base, known))
            old = {key(q) for q in base["findings"] if q["severity"] != "INFO"}
            for kind, change, codes, where in faults:
                if a.faults and a.faults not in kind:
                    continue
                r, t = call(faulty(d, change), tmp)
                times.append(t)
                new = [q for q in r["findings"] if q["severity"] != "INFO" and key(q) not in old]
                hit = next((q for q in new if q["code"] in codes and placed(q, where)), None)
                near = [q for q in r["findings"] if q["code"] in codes]
                rows.append(dict(level=name, fault=kind, hit=bool(hit), severity=hit and hit["severity"], code=hit and hit["code"], verdict=r.get("verdict"), seconds=round(t, 1), other=sorted({q["code"] for q in new if q is not hit})))
                print(f"  {'found ' if hit else 'MISSED'} {kind:<16}{t:4.1f} s  " + (f"{hit['severity']} {hit['code']}: {hit['msg'][:150]}" if hit else r.get("error") or "expected " + "/".join(codes) + f" at {where}; got " + "; ".join(f"{q['severity']} {q['code']} {q.get('ids')}" for q in (near or new)[:5])), flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    n, k = len(rows), sum(r["hit"] for r in rows)
    ff, ww = sum(len(v["FAIL"]) for v in clean.values()), sum(len(v["WARN"]) for v in clean.values())
    print(f"\n{a.set}: {k} of {n} seeded faults found ({100 * k / max(n, 1):.0f} %), {sum(r['severity'] == 'FAIL' for r in rows)} of them as FAIL; {len(clean)} clean twins: {ff} false FAIL, {ww} WARN; "
          f"slowest run {max(times):.1f} s, median {sorted(times)[len(times) // 2]:.1f} s")
    by = {}
    for r in rows:
        by.setdefault(r["fault"], []).append(r["hit"])
    print("  " + ", ".join(f"{q} {sum(v)}/{len(v)}" for q, v in sorted(by.items())))
    if errors:
        print("  against truth.py: " + ", ".join(f"{q} {max(e[q] for e in errors if q in e):.2f}" for q in ("path error %", "view error %")) + f", graphs equal {sum(e['graph'] for e in errors if 'graph' in e)} of {sum('graph' in e for e in errors)}")
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, f"grade_{a.set}.json"), "w", encoding="utf-8") as h:
            json.dump(dict(set=a.set, found=k, seeded=n, false_fail=ff, clean=clean, slowest_s=round(max(times), 1), rows=rows, truth=errors), h, indent=1)
    return 0 if k >= 0.9 * n and not ff else 1


def compare(name, d, r, known):
    from truth import Truth
    T = Truth(d)
    out = {"level": name}
    e = []
    for q in r["paths"]:
        L, _ = T.route(next(p for p in d["paths"] if p["id"] == q["id"])["via"])
        e.append(100 * abs(q["length"] * T.k / L - 1) if L and "length" in q else 100.0)
    if e:
        out["path error %"] = round(max(e), 2)
    if r.get("sight", {}).get("longest"):
        L = T.longest_sight()[0]
        out["view error %"] = round(100 * abs(r["sight"]["longest"][0]["length"] * T.k / L - 1), 2)
        out["view"] = [round(r["sight"]["longest"][0]["length"] * T.k, 2), round(L, 2)]
    g = T.graph()
    out["graph"] = int((g[0], sorted(g[2])) == (r["graph"]["loops"], sorted(r["graph"]["bridges"])))
    print("             against truth.py: " + json.dumps(out))
    return out


if __name__ == "__main__":
    sys.exit(main())
