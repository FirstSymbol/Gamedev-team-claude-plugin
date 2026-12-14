"""Build the blind judge pack for a creative bench run.

usage: python blind.py <run_dir> [--seed N]
Reads <run_dir>/<case>__<model>.md, writes <run_dir>/blind.md (answers grouped by case, shuffled,
labelled A1, A2, ...) and <run_dir>/key.json (label -> {case, model}). Never show key.json to a judge.
"""
import argparse
import json
import random
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    run = Path(a.run_dir)
    answers = {}
    for f in sorted(run.glob("*__*.md")):
        case, model = f.stem.split("__", 1)
        answers.setdefault(case, []).append((model, f.read_text(encoding="utf-8").strip()))
    if not answers:
        raise SystemExit(f"no <case>__<model>.md files in {run}")
    rng = random.Random(a.seed)
    key, out = {}, ["# Blind pack", ""]
    for ci, case in enumerate(sorted(answers)):
        items = answers[case][:]
        rng.shuffle(items)
        out += [f"# Case `{case}`", ""]
        for i, (model, text) in enumerate(items, 1):
            label = f"{chr(65 + ci)}{i}"
            key[label] = {"case": case, "model": model}
            out += [f"## Answer {label}", "", text, "", "---", ""]
    (run / "blind.md").write_text("\n".join(out), encoding="utf-8")
    (run / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(f"blind.md: {len(key)} answers in {len(answers)} cases -> {run}")


if __name__ == "__main__":
    main()
