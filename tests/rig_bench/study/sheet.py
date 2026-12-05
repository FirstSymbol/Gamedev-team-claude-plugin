import sys, os
from PIL import Image, ImageDraw
rdir, out_fists, out_sh = sys.argv[1:4]
rigs = [("rain", "Rain (CloudRig, CC-BY)"), ("mpfb_male", "MPFB2 male (Rigify)"), ("mpfb_female", "MPFB2 female (Rigify)")]
def sheet(cols, path, size=360):
    W = size * len(cols)
    img = Image.new("RGB", (W, (size + 22) * len(rigs)), (30, 30, 30))
    d = ImageDraw.Draw(img)
    for r, (k, label) in enumerate(rigs):
        for c, (suffix, title) in enumerate(cols):
            p = os.path.join(rdir, "%s_%s.png" % (k, suffix))
            y = r * (size + 22)
            if os.path.exists(p):
                im = Image.open(p).convert("RGB").resize((size, size))
                img.paste(im, (c * size, y + 22))
            d.text((c * size + 4, y + 5), "%s | %s" % (label, title), fill=(255, 255, 255))
    img.save(path)
sheet([("rest_palm", "rest palm side"), ("fist_palm", "fist palm side"), ("fist_side", "fist thumb side"), ("fist_back", "fist back of hand")], out_fists)
sheet([("rest_front", "rest front"), ("shoulderup90_front", "arm raised 90")], out_sh)
print("ok")
