"""Grade the results of run_cases.py: found faults, false alarms on clean clips, location, time. Does not import the tool.

A seeded fault counts as found when an accepted check names a place that fits the known answer (frame, body side) with FAIL (hard faults)
or with WARN or FAIL (style faults and every mild case), and when the clean clip has no such line at that place. 'seen' also counts a WARN for
hard faults. Cases whose clean clip already fails the accepted check at that place cannot be judged; they are counted apart. The old way
(loop_check) gets the same comparison: its answer must be worse than on the clean clip.
Usage: python grade_clips.py RESULTS_DIR [--judged judged.json] [--json out.json] [--misses]
judged.json: {"asset/clip": {"check": "clip" | "tool", ...}}: who is at fault when a clean clip fails, decided by eye.
"""
import argparse
import collections
import glob
import json
import os

ORDER = {"N/A": 0, "PASS": 0, "WARN": 1, "FAIL": 2}


def role_of(bone, roles):
    return next((r for r, b in roles.items() if b == bone), "")


def fits(truth, frame, bone, roles):
    """(frame ok, side ok). Faults without a place are ok everywhere."""
    f = truth.get("frames")
    n = truth.get("period")
    fr = f is None or frame is None or any(f[0] - 3 <= frame + o <= f[1] + 3 for o in ((0, n, -n) if n else (0,)))
    parts = truth.get("parts")
    if not parts or not bone:
        return fr, True
    r = role_of(bone, roles)
    if not r:
        return fr, True  # a bone without a role: the frame decides
    front, side = r.startswith("front_"), r[-2:] if r[-2:] in (".L", ".R") else ""
    ok = False
    for p in parts:
        pf, ps = p.startswith("front_"), "." + p[-1] if p[-1] in "LR" and (len(p) == 1 or p[-2] in "._") else ""
        ok |= (front == pf and (not ps or ps == side)) if p[-1] in "LR" else True
    return fr, ok


def places(ch, key):
    """[(frame, bone, value, rank)] of one check."""
    return [(f, b, v, ORDER[st]) for f, b, v, st in ch.get(key, ["N/A", []])[1]]


def look(t, ch, ref, roles, need):
    """(found, blocked): is there a line of the wanted rank at the seeded place that the clean clip does not have?"""
    hit = blocked = False
    for k in t["checks"]:
        old = [p for p in places(ref, k) if p[3] >= need]
        for f, b, v, rank in places(ch, k):
            if rank < need or not all(fits(t, f, b, roles)):
                continue
            same = [p for p in old if (f is None or p[0] is None or abs(p[0] - f) <= 3) and (p[1] == b or f is None)]
            if not same or v is not None and all(v > 2 * p[2] for p in same):
                hit = True
            else:
                blocked = True
    return hit, blocked and not hit


def grade(folder, judged=None):
    judged = judged or {}
    out = dict(clean=[], faults=[], ms=[], base_ms=[])
    for path in sorted(glob.glob(os.path.join(folder, "results_*.json"))):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        clean = {c["clip"]: c for c in d["cases"] if c["fault"] is None}
        for c in d["cases"]:
            if "tool" not in c:
                c["tool"] = dict(verdict="N/A", checks={})
            if "ms" in c:
                out["ms"].append((c["ms"], c["frames"]))
            out["base_ms"].append(c["base_ms"])
            ch = c["tool"].get("checks", {})
            if c["fault"] is None:
                out["clean"].append(dict(id=c["id"], error=c["tool"].get("error"), fails=[k for k, v in ch.items() if v[0] == "FAIL"], warns=[k for k, v in ch.items() if v[0] == "WARN"],
                                         kind_ok=c["tool"].get("kind") == c["kind"], base_loops=c["base"].get("loops"), kind=c["kind"], checks=ch))
                continue
            t, ref = c["truth"], clean[c["clip"]]
            rc = ref["tool"].get("checks", {})
            hit, blocked = look(t, ch, rc, d["roles"], 2 if t["cls"] == "hard" and c["level"] == "visible" else 1)
            seen, _ = look(t, ch, rc, d["roles"], 1)
            others = sorted(k for k, v in ch.items() if v[0] == "FAIL" and rc.get(k, ["N/A"])[0] != "FAIL" and k not in t["checks"])
            b, b0 = c["base"], ref["base"]
            base = "error" not in b and (b["loops"] < b0.get("loops", False) or (b["loops"] == b0.get("loops") and c["kind"] == "loop" and (b["pops"] > b0["pops"] or b["hitches"] > b0["hitches"])))
            out["faults"].append(dict(id=c["id"], fault=c["fault"], cls=t["cls"], level=c["level"], hit=hit, seen=seen or hit, blocked=blocked, base=bool(base), others=others,
                                      got={k: ch.get(k) for k in t["checks"]}, ref={k: rc.get(k) for k in t["checks"]}, truth={k: t.get(k) for k in ("frames", "parts", "measured")}, error=c["tool"].get("error")))
    for c in out["clean"]:
        j = judged.get(c["id"], {})
        c["false_fails"] = [k for k in c["fails"] if j.get(k, "tool") != "clip"] + (["crash"] if c["error"] else [])
    return out


def table(out):
    lines = ["| fault | class | visible found | visible seen (WARN counts) | mild found | old way (visible) |", "|---|---|---|---|---|---|"]
    by = collections.OrderedDict()
    for f in out["faults"]:
        by.setdefault(f["fault"], []).append(f)
    tot = collections.Counter()
    for k, v in by.items():
        row = [k, v[0]["cls"]]
        for lv in ("visible", "mild"):
            s = [x for x in v if x["level"] == lv and not x["blocked"]]
            h = sum(x["hit"] for x in s)
            row.append(f"{h}/{len(s)}")
            if lv == "visible":
                row.append(f"{sum(x['seen'] for x in s)}/{len(s)}")
                tot["seen"] += sum(x["seen"] for x in s)
            tot[lv, "hit", v[0]["cls"]] += h
            tot[lv, "n", v[0]["cls"]] += len(s)
        s = [x for x in v if x["level"] == "visible"]
        tot["base"] += sum(x["base"] for x in s)
        tot["base_n"] += len(s)
        lines.append("| " + " | ".join(row + [f"{sum(x['base'] for x in s)}/{len(s)}"]) + " |")
    s = {}
    for lv in ("visible", "mild"):
        for c in ("hard", "style"):
            s[f"{lv}_{c}"] = [tot[lv, "hit", c], tot[lv, "n", c]]
        s[lv] = [s[f"{lv}_hard"][0] + s[f"{lv}_style"][0], s[f"{lv}_hard"][1] + s[f"{lv}_style"][1]]
    s["visible_seen"] = [tot["seen"], s["visible"][1]]
    s["old_way_visible"] = [tot["base"], tot["base_n"]]
    s["blocked"] = sum(f["blocked"] for f in out["faults"] if f["level"] == "visible")
    s["clean_clips"] = len(out["clean"])
    s["clean_with_fail"] = sum(bool(c["fails"] or c["error"]) for c in out["clean"])
    s["clean_false_fail"] = sum(bool(c["false_fails"]) for c in out["clean"])
    s["kind_right"] = [sum(c["kind_ok"] for c in out["clean"]), len(out["clean"])]
    if out["ms"]:
        ms = sorted(m for m, _ in out["ms"])
        s["ms_median"], s["ms_max"] = ms[len(ms) // 2], ms[-1]
        s["ms_per_frame"] = round(sum(m for m, _ in out["ms"]) / sum(f for _, f in out["ms"]), 2)
    return "\n".join(lines), s


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("folder")
    p.add_argument("--judged")
    p.add_argument("--json")
    p.add_argument("--misses", action="store_true", help="list missed faults and failing clean clips")
    a = p.parse_args()
    judged = {}
    if a.judged:
        with open(a.judged, encoding="utf-8") as f:
            judged = json.load(f)
    o = grade(a.folder, judged)
    text, s = table(o)
    print(text)
    print()
    for k, v in s.items():
        print(f"{k:20s} {v[0]}/{v[1]} = {100 * v[0] / max(v[1], 1):.0f} %" if isinstance(v, list) else f"{k:20s} {v}")
    if a.misses:
        print("\nMISSED OR BLOCKED (visible)")
        for f in o["faults"]:
            if f["level"] == "visible" and not f["hit"]:
                print(" ", f["id"], "BLOCKED" if f["blocked"] else "", f["error"] or "", "got", f["got"], "clean", f["ref"], "truth", f["truth"])
        print("\nCLEAN CLIPS WITH FAIL")
        for c in o["clean"]:
            if c["fails"] or c["error"]:
                print(" ", c["id"], c["error"] or "", c["fails"], "false:", c["false_fails"])
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(dict(summary=s, detail=o), f, indent=1)
