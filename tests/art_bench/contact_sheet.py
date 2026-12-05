#!/usr/bin/env python3
"""Contact sheet for one bench results dir: per case a row = reference 3/4 view + each run's preview
with its total score. Needs Pillow. Usage: python contact_sheet.py results/<ts> [--out sheet.png] [--title T]
"""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
CELL = 300
PAD = 8
LABEL = 34


def font(size):
    for name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def fit(path):
    im = Image.open(path).convert("RGB")
    im.thumbnail((CELL, CELL))
    canvas = Image.new("RGB", (CELL, CELL), (235, 235, 235))
    canvas.paste(im, ((CELL - im.width) // 2, (CELL - im.height) // 2))
    return canvas


def blank(text):
    c = Image.new("RGB", (CELL, CELL), (220, 220, 220))
    ImageDraw.Draw(c).text((12, CELL // 2 - 10), text, fill=(120, 0, 0), font=font(18))
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--out")
    ap.add_argument("--title", default="")
    a = ap.parse_args()
    rd = Path(a.results)
    runs = {}
    for f in sorted(rd.glob("*-*.json")):
        if f.name.endswith(".score.json"):
            continue
        r = json.loads(f.read_text(encoding="utf-8"))
        view = rd / f"{r['case']}-{r['run']}.view.png"  # render_views.py: same view as the reference
        prev = view if view.exists() else rd / f"{r['case']}-{r['run']}.preview.png"
        runs.setdefault(r["case"], []).append((r["run"], r.get("total", 0.0), prev))
    if not runs:
        raise SystemExit("no runs found")
    cols = 1 + max(len(v) for v in runs.values())
    head = 44 if a.title else 0
    W = cols * (CELL + PAD) + PAD
    H = head + len(runs) * (CELL + LABEL + PAD) + PAD
    sheet = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(sheet)
    if a.title:
        d.text((PAD, 10), a.title, fill="black", font=font(24))
    for i, case in enumerate(sorted(runs)):
        y = head + PAD + i * (CELL + LABEL + PAD)
        ref = HERE / "out" / "inputs" / case / "threequarter_shaded.png"
        if not ref.exists():
            ref = HERE / "out" / "inputs" / case / "front_shaded.png"
        sheet.paste(fit(ref) if ref.exists() else blank("no ref view"), (PAD, y + LABEL))
        d.text((PAD, y + 6), f"{case}: reference", fill="black", font=font(18))
        items = sorted(runs[case])
        for j, (run, total, prev) in enumerate(items):
            x = PAD + (j + 1) * (CELL + PAD)
            sheet.paste(fit(prev) if prev.exists() else blank("no preview"), (x, y + LABEL))
            col = (0, 130, 0) if total >= 0.8 else (190, 120, 0) if total >= 0.5 else (190, 0, 0)
            d.text((x, y + 6), f"run {run}: {total:.2f}", fill=col, font=font(18))
    out = Path(a.out) if a.out else rd / "contact_sheet.png"
    sheet.save(out)
    print(out)


if __name__ == "__main__":
    main()
