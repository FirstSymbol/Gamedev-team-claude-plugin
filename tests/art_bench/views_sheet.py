#!/usr/bin/env python3
"""Reference vs one run, all four views side by side (after `render_views.py -- <dir> --all`).
Usage: python views_sheet.py results/<ts> <case>-<run> [--out sheet.png]
"""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
C = 360


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("run")
    ap.add_argument("--out")
    a = ap.parse_args()
    rd, case = Path(a.results), a.run.rsplit("-", 1)[0]
    inp = HERE / "out" / "inputs" / case
    rows = [("reference", [inp / f"{v}_shaded.png" for v in ("front", "side", "top", "threequarter")]),
            (a.run, [rd / f"{a.run}.{v}.png" for v in ("front", "side", "top", "view")])]
    try:
        f = ImageFont.truetype("arial.ttf", 22)
    except OSError:
        f = ImageFont.load_default()
    sheet = Image.new("RGB", (4 * (C + 10) + 10, 2 * (C + 40) + 10), "white")
    d = ImageDraw.Draw(sheet)
    for r, (name, files) in enumerate(rows):
        y = r * (C + 40) + 5
        d.text((10, y), f"{name}:  front / side / top / 3-4", fill="black", font=f)
        for i, p in enumerate(files):
            if p.exists():
                im = Image.open(p).convert("RGB")
                im.thumbnail((C, C))
                sheet.paste(im, (10 + i * (C + 10), y + 34))
    out = Path(a.out) if a.out else rd / f"{a.run}.views_sheet.png"
    sheet.save(out)
    print(out)


if __name__ == "__main__":
    main()
