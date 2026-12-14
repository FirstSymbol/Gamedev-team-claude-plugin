"""Score a creative bench run from the judges' JSON files.

usage: python score.py <run_dir> [--compare <other_run_dir>]
Reads key.json and judge_*.json (rubric.md format), writes and prints scores.md: total /25 per
answer (mean over judges), per model, per case, per criterion, judge agreement, best per case.
"""
import argparse
import json
import re
from pathlib import Path
from statistics import mean

CRIT = ["originality", "divergence", "specificity", "coherence", "appeal"]


def load_json(p):
    t = p.read_text(encoding="utf-8")
    m = re.search(r"\{.*\}", t, re.S)
    return json.loads(m.group(0))


def table(run):
    key = json.loads((run / "key.json").read_text(encoding="utf-8"))
    judges = {p.stem[6:]: load_json(p)["scores"] for p in sorted(run.glob("judge_*.json"))}
    if not judges:
        raise SystemExit(f"no judge_*.json in {run}")
    rows = []
    for label, k in key.items():
        per = {c: mean(j[label][c] for j in judges.values() if label in j) for c in CRIT}
        tot = {jn: sum(j[label][c] for c in CRIT) for jn, j in judges.items() if label in j}
        rows.append({**k, "label": label, **per, "total": sum(per.values()), "by_judge": tot})
    return rows, list(judges)


def agg(rows, field):
    out = {}
    for r in rows:
        out.setdefault(r[field], []).append(r)
    return {k: (mean(x["total"] for x in v), {c: mean(x[c] for x in v) for c in CRIT}) for k, v in out.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--compare")
    a = ap.parse_args()
    run = Path(a.run_dir)
    rows, judges = table(run)
    L = [f"# Creative bench scores: {run.name}", f"judges: {', '.join(judges)}", "",
         "| case | model | total/25 | " + " | ".join(CRIT) + " | per judge |",
         "|---|---|---|" + "---|" * len(CRIT) + "---|"]
    for r in sorted(rows, key=lambda r: (r["case"], -r["total"])):
        L.append(f"| {r['case']} | {r['model']} | {r['total']:.1f} | "
                 + " | ".join(f"{r[c]:.1f}" for c in CRIT) + " | "
                 + ", ".join(f"{j}:{v}" for j, v in r["by_judge"].items()) + " |")
    L += ["", "| model | mean total/25 | " + " | ".join(CRIT) + " |", "|---|---|" + "---|" * len(CRIT)]
    for m, (t, cs) in sorted(agg(rows, "model").items(), key=lambda x: -x[1][0]):
        L.append(f"| {m} | {t:.1f} | " + " | ".join(f"{cs[c]:.2f}" for c in CRIT) + " |")
    if len(judges) > 1:
        diffs = [abs(list(r["by_judge"].values())[0] - list(r["by_judge"].values())[1]) for r in rows
                 if len(r["by_judge"]) > 1]
        L += ["", f"judge disagreement: mean |diff| {mean(diffs):.1f} / 25, max {max(diffs)}"]
    if a.compare:
        old, _ = table(Path(a.compare))
        om, nm = agg(old, "model"), agg(rows, "model")
        L += ["", f"## Compare with {Path(a.compare).name}", "| model | before | after | delta |",
              "|---|---|---|---|"]
        for m in sorted(set(om) & set(nm)):
            L.append(f"| {m} | {om[m][0]:.1f} | {nm[m][0]:.1f} | {nm[m][0] - om[m][0]:+.1f} |")
    text = "\n".join(L) + "\n"
    (run / "scores.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
