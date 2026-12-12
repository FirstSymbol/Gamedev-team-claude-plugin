#!/usr/bin/env python3
"""Owner taste log: the owner's verdicts, verbatim, as numeric thresholds for defect_doctor.py. Pure Python (no bpy).

File: <root>/.team/taste/owner_taste.jsonl  (one JSON object per line; UTF-8; append-only, human-readable).
Entry: {id, date, asset, verdict (VERBATIM owner words), decision accepted|rejected, tags[], metrics{name: number}, source, note}
Commands (python taste_log.py <cmd> [--root DIR]):
  add --verdict "..." --decision accepted|rejected --asset A --tags seam,groin [--metric depth_max_mm=1.8 ...] [--date YYYY-MM-DD] [--source tg] [--note ".."]
  list [--tag T] [--json]
  thresholds [--json]      per tag/metric: ok_max (largest accepted value), bad_min (smallest rejected value) and `threshold`
                           (midpoint when ok_max < bad_min; ok_max when only accepted; 0.9*bad_min when only rejected; null + "conflict" if they overlap).
                           All metrics are "bigger = worse" (depth, height, peakedness, mm of deviation).
  seed-handoff [--handoff .team/HANDOFF.md]   append the owner quotes found in HANDOFF.md (extracted from the file itself, so the Russian is byte-exact).
defect_doctor.py reads the thresholds and replaces the onset ('lo') of the matching rule term, so the owner's own verdicts tune what is reported.
"""
import argparse
import json
import os
import re
import sys

REL = os.path.join(".team", "taste", "owner_taste.jsonl")


def log_path(root):
    return os.path.join(root or os.getcwd(), REL)


def load(root=None, path=None):
    p = path or log_path(root)
    out = []
    if not os.path.exists(p):
        return out
    with open(p, encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    pass
    return out


def add(root=None, verdict="", decision="rejected", asset="", tags=(), metrics=None, date=None, source="owner", note="", path=None):
    if decision not in ("accepted", "rejected"):
        raise ValueError("decision must be accepted|rejected")
    if not verdict.strip():
        raise ValueError("verdict (verbatim owner words) is required")
    p = path or log_path(root)
    cur = load(path=p)
    for e in cur:                                  # idempotent: same words + asset = same entry
        if e["verdict"] == verdict and e.get("asset") == asset:
            return e, False
    import datetime
    e = dict(id="T-%03d" % (len(cur) + 1), date=date or datetime.date.today().isoformat(), asset=asset, verdict=verdict, decision=decision,
             tags=sorted({t.strip() for t in tags if t.strip()}), metrics={k: float(v) for k, v in (metrics or {}).items()}, source=source, note=note)
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")
    return e, True


def thresholds_from(entries):
    """{tag: {metric: {ok_max, bad_min, threshold, n_ok, n_bad, conflict}}} from entries that carry metrics."""
    acc = {}
    for e in entries:
        for t in e.get("tags", []):
            for m, v in (e.get("metrics") or {}).items():
                a = acc.setdefault(t, {}).setdefault(m, dict(ok=[], bad=[]))
                a["ok" if e["decision"] == "accepted" else "bad"].append(float(v))
    out = {}
    for t, ms in acc.items():
        for m, a in ms.items():
            ok_max = max(a["ok"]) if a["ok"] else None
            bad_min = min(a["bad"]) if a["bad"] else None
            r = dict(ok_max=ok_max, bad_min=bad_min, n_ok=len(a["ok"]), n_bad=len(a["bad"]), threshold=None, conflict=False)
            if ok_max is not None and bad_min is not None:
                if ok_max < bad_min:
                    r["threshold"] = round((ok_max + bad_min) / 2, 4)
                else:
                    r["conflict"] = True
            elif ok_max is not None:
                r["threshold"] = ok_max
            elif bad_min is not None:
                r["threshold"] = round(0.9 * bad_min, 4)
            out.setdefault(t, {})[m] = r
    return out


# (anchor regex with ONE group = the verbatim quote, asset, decision, tags, note). Anchors are ASCII context around the quote in HANDOFF.md.
SEEDS = [
    (r'OWNER \(TG\): "([^"]+)" -> genital patch', "male_template", "rejected", ["seam", "groin", "welded_patch"], "groin seam visible by default (male)"),
    (r'Owner TG: "([^"]+)"\. FEMALE FIX v2 PARTIAL', "female_template", "rejected", ["breast", "breast_cone", "artifact", "scar"], "breast bigger, no artifacts/scars"),
    (r'OWNER ACCEPTED breasts \("([^"]+)"\)', "female_template", "accepted", ["breast", "breast_cone", "sag"], "v5 breast shape accepted"),
    (r'Round 2 DONE \(owner TG: "([^"]+)"\)', "suzanne", "rejected", ["brow_ridge", "extra_geometry", "face"], "extra geometry between the brows (steep-plateau ridge)"),
    (r'Owner complained wire renders looked like a "([^"]+)" ->', "suzanne", "rejected", ["wireframe", "review_render", "fishing_net"], "wire render looked like a fishing net (as recorded in HANDOFF, wording may be the lead's)"),
    (r'OWNER ACCEPTED \(TG 2026-12-05 "([^"]+)"\): FINAL Suzanne', "suzanne", "accepted", ["suzanne", "final"], "final Suzanne accepted"),
]
GROOVE_RE = r"DEFECT = (anatomy carved as thin incised grooves[^;]*?)\) ->"


def seed_handoff(root=None, handoff=None):
    hp = handoff or os.path.join(root or os.getcwd(), ".team", "HANDOFF.md")
    with open(hp, encoding="utf-8") as f:
        txt = f.read()
    res = []
    for rx, asset, dec, tags, note in SEEDS:
        m = re.search(rx, txt)
        if m:
            res.append(add(root, verdict=m.group(1), decision=dec, asset=asset, tags=tags, date="2026-12-05", source="HANDOFF.md owner quote (TG)", note=note))
    m = re.search(GROOVE_RE, txt)
    if m:  # the lead's wording of the owner's checkpoint verdict, not a direct quote
        res.append(add(root, verdict=m.group(1) + ")", decision="rejected", asset="male_template", tags=["groove", "incised", "anatomy"], date="2026-12-05",
                       source="HANDOFF.md lead note of owner checkpoint verdict (not verbatim)", note="anatomy as thin incised grooves = defect; wants soft volumes"))
    return res


def _fmt(e):
    return "%s %s %-8s %-16s [%s] %s%s" % (e["id"], e["date"], e["decision"], e.get("asset", ""), ",".join(e["tags"]), e["verdict"],
                                           ("  " + json.dumps(e["metrics"])) if e["metrics"] else "")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["add", "list", "thresholds", "seed-handoff"])
    ap.add_argument("--root", default=None)
    ap.add_argument("--verdict")
    ap.add_argument("--decision", default=None)
    ap.add_argument("--asset", default="")
    ap.add_argument("--tags", default="")
    ap.add_argument("--tag", default=None)
    ap.add_argument("--metric", action="append", default=[], help="name=value (repeatable)")
    ap.add_argument("--date", default=None)
    ap.add_argument("--source", default="owner")
    ap.add_argument("--note", default="")
    ap.add_argument("--handoff", default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "add":
        if not a.decision:
            ap.error("--decision accepted|rejected required")
        mets = dict(kv.split("=", 1) for kv in a.metric)
        e, new = add(a.root, a.verdict or "", a.decision, a.asset, a.tags.split(","), mets, a.date, a.source, a.note)
        print(("added " if new else "exists ") + _fmt(e))
    elif a.cmd == "list":
        es = [e for e in load(a.root) if not a.tag or a.tag in e["tags"]]
        print(json.dumps(es, ensure_ascii=False, indent=1) if a.json else "\n".join(_fmt(e) for e in es) or "(empty)")
    elif a.cmd == "thresholds":
        th = thresholds_from(load(a.root))
        if a.json:
            print(json.dumps(th, indent=1))
        else:
            for t, ms in sorted(th.items()):
                for m, r in ms.items():
                    print("%-14s %-18s ok<=%s bad>=%s -> threshold %s%s" % (t, m, r["ok_max"], r["bad_min"], r["threshold"], "  CONFLICT" if r["conflict"] else ""))
            if not th:
                print("(no entries with metrics yet: add --metric name=value to verdicts)")
    else:
        for e, new in seed_handoff(a.root, a.handoff):
            print(("added  " if new else "exists ") + _fmt(e))
    return 0


if __name__ == "__main__":
    sys.exit(main())
