import glob
import os
import sys

from PIL import Image

ref, d, out = sys.argv[1], sys.argv[2], sys.argv[3]
ims = [Image.open(ref).convert("RGB")] + [Image.open(p).convert("RGB") for p in sorted(glob.glob(os.path.join(d, "*.png")))]
h = 520
ims = [im.resize((round(im.width * h / im.height), h)) for im in ims]
s = Image.new("RGB", (sum(im.width for im in ims), h), "white")
x = 0
for im in ims:
    s.paste(im, (x, 0)); x += im.width
s.save(out)
