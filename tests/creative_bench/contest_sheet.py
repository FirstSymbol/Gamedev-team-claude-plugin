"""Blind contact sheet for a design contest the owner judges.

usage: python contest_sheet.py <round_dir> [--seed N] [--cell 512]
Takes <round_dir>/c*.png (one image per entrant setting), shuffles them, labels them 1..N on a grid
(no setting names), writes <round_dir>/sheet.png and <round_dir>/key.json (number -> entrant file).
Reveal the key only after the owner has ranked.
"""
import argparse
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("round_dir")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--cell", type=int, default=512, help="cell height in px")
    ap.add_argument("--views", nargs="*", default=None,
                    help="3D round: one sub-folder per entrant, these files side by side (e.g. beauty_front.png)")
    a = ap.parse_args()
    rd = Path(a.round_dir)
    if a.views:
        files = sorted(d for d in rd.iterdir() if d.is_dir() and all((d / v).exists() for v in a.views))
    else:
        files = sorted(rd.glob("c*.png"))
    if not files:
        raise SystemExit(f"no entrants in {rd}")
    random.Random(a.seed).shuffle(files)
    h = a.cell
    imgs = []
    for f in files:
        parts = [Image.open(f / v).convert("RGB") for v in a.views] if a.views else [Image.open(f).convert("RGB")]
        parts = [p.resize((round(p.width * h / p.height), h), Image.LANCZOS) for p in parts]
        im = Image.new("RGB", (sum(p.width for p in parts) + 4 * (len(parts) - 1), h), (24, 24, 24))
        x = 0
        for p in parts:
            im.paste(p, (x, 0))
            x += p.width + 4
        imgs.append(im)
    w = max(i.width for i in imgs)
    cols = min(len(imgs), 3 if len(imgs) <= 6 else 4)
    rows = math.ceil(len(imgs) / cols)
    pad, top = 12, 56
    sheet = Image.new("RGB", (cols * (w + pad) + pad, rows * (h + top + pad) + pad), (24, 24, 24))
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arialbd.ttf", 40)
    except OSError:
        font = ImageFont.load_default()
    key = {}
    for n, (f, im) in enumerate(zip(files, imgs), 1):
        r, c = divmod(n - 1, cols)
        x, y = pad + c * (w + pad), pad + r * (h + top + pad)
        d.text((x + 6, y + 6), str(n), fill=(255, 210, 60), font=font)
        sheet.paste(im, (x + (w - im.width) // 2, y + top))
        key[str(n)] = f.name
    sheet.save(rd / "sheet.png")
    (rd / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(f"sheet.png: {len(files)} entries, {sheet.width}x{sheet.height} -> {rd}")


if __name__ == "__main__":
    main()
