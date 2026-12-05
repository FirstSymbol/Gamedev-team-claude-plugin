import os
from PIL import Image, ImageDraw
# Capture/output dir: $HAND_SCR, else ./out next to this script (same as anim3.py).
S = os.environ.get("HAND_SCR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
idx = [0, 3, 6, 13, 16, 19]
lab = ["slider 0", "slider 0.5", "slider 1", "index PIP 90", "middle spread 15", "thumb slider 1"]
W, H = 500, 281
sheet = Image.new("RGB", (W * 3, H * 4), "white")
for r, y in enumerate(("0", "-90")):
    for c, i in enumerate(idx):
        im = Image.open(f"{S}/cap_y{y}/frames/f{i:03d}.png").convert("RGB").resize((W, H), Image.LANCZOS)
        d = ImageDraw.Draw(im); d.text((6, 4), lab[c] + (" front" if r == 0 else " side"), fill=(255, 255, 0))
        sheet.paste(im, ((c % 3) * W, (r * 2 + c // 3) * H))
sheet.save(S + "/hand_v3_sheet.png")
fr = []
for i in range(24):
    a = Image.open(f"{S}/cap_y0/frames/f{i:03d}.png").convert("RGB").resize((400, 225))
    b = Image.open(f"{S}/cap_y-90/frames/f{i:03d}.png").convert("RGB").resize((400, 225))
    f = Image.new("RGB", (800, 225)); f.paste(a, (0, 0)); f.paste(b, (400, 0)); fr.append(f.quantize(128))
fr[0].save(S + "/hand_v3.gif", save_all=True, append_images=fr[1:], duration=150, loop=0)
print("ok")
