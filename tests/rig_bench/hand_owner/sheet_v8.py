"""Compose fist_v8.png: row 1 = owner drawing | fist 4 views; row 2 = v7 vs v8 thumb close-up (view A) | slider 0.5 A, C.
python sheet_v8.py SCRATCH_DIR OWNER_DRAWING.png OUT.png   (SCRATCH_DIR has v8/, cu7/, cu8/, half/ from fist_views.py / thumb_v8.py)"""
import os
import sys

from PIL import Image, ImageDraw

S, drawing, out = sys.argv[1:4]
H = 520


def load(p, crop=None):
    im = Image.open(p).convert("RGB")
    if crop:
        im = im.crop(crop)
    return im.resize((round(im.width * H / im.height), H))


def lab(im, t):
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 8 + 7 * len(t), 16), fill=(0, 0, 0))
    d.text((4, 3), t, fill=(255, 255, 255))
    return im


dr = Image.open(drawing).convert("RGB")
dr = dr.crop((0, 0, 373, 440)) if dr.width > 600 else dr
row1 = [lab(dr.resize((round(dr.width * H / dr.height), H)), "owner drawing")]
for n in ("A_palm", "B_palm_fwd30", "C_palm_fwd55", "D_fwd55_radial25"):
    row1.append(lab(load(os.path.join(S, "v8", n + ".png")), "v8 fist " + n[0]))
crop = (150, 220, 750, 920)
row2 = [lab(load(os.path.join(S, "cu7", "s0_A.png"), crop), "v7 thumb close-up"),
        lab(load(os.path.join(S, "cu8", "s0_A.png"), crop), "v8 thumb close-up"),
        lab(load(os.path.join(S, "half", "s0_A.png")), "v8 slider 0.5 A"),
        lab(load(os.path.join(S, "half", "s0_C.png")), "v8 slider 0.5 C")]
W = max(sum(i.width for i in r) for r in (row1, row2))
sheet = Image.new("RGB", (W, 2 * H), "white")
for y, row in ((0, row1), (H, row2)):
    x = 0
    for im in row:
        sheet.paste(im, (x, y)); x += im.width
sheet.save(out)
print("SHEET", sheet.size)
