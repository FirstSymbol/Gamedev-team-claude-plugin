"""python tools/sheet.py <map> : all frames shots/<map>_N.jpg on one sheet shots/<map>.sheet.jpg"""
import sys
from PIL import Image
from config import ROOT
n = sys.argv[1]; fs = sorted((ROOT/"shots").glob(f"{n}_*.jpg"), key=lambda f: int(f.stem.rsplit("_", 1)[1]))
s = Image.new("RGB", (1920, 540*((len(fs)+1)//2)))
for i, f in enumerate(fs): s.paste(Image.open(f).resize((960, 540)), (i % 2*960, i//2*540))
s.save(ROOT/"shots"/f"{n}.sheet.jpg", quality=85); print(len(fs))
