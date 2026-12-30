"""Own textures: PIL image -> VTF 7.2 (DXT1, all mips; normal maps DXT5) + VMT in content/<map>/materials/<map>/."""
import io, struct
from PIL import Image, ImageDraw, ImageFont
from config import ROOT

def save(mapname, name, img, shader="LightmappedGeneric", extra="", normal=False):
    w, h = img.size
    if w & (w-1) or h & (h-1): raise ValueError("texture sides must be powers of two")
    mips, im = [], img.convert("RGB")
    while True:
        f = io.BytesIO(); W, H = max(4, im.width), max(4, im.height)
        (im if im.size == (W, H) else im.resize((W, H))).save(f, "DDS", pixel_format="DXT5" if normal else "DXT1"); mips.append(f.getvalue()[128:])
        if im.size == (1, 1): break
        im = im.resize((max(1, im.width//2), max(1, im.height//2)), Image.LANCZOS)
    head = struct.pack("<4sIIIHHIHH4x3f4xfIBIBBH", b"VTF\0", 7, 2, 80, w, h, 0x80 if normal else 0, 1, 0, .5, .5, .5, 1.0, 15 if normal else 13, len(mips), 0xFFFFFFFF, 0, 0, 1)
    d = ROOT / "content" / mapname / "materials" / mapname; d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.vtf").write_bytes(head.ljust(80, b"\0") + b"".join(reversed(mips)))
    (d / f"{name}.vmt").write_text(f'"{shader}"\n{{\n"$basetexture" "{mapname}/{name}"\n{extra}\n}}\n')
    return f"{mapname}/{name}"

def sign(mapname, name, text, size=(512, 128), bg=(28, 60, 110), fg=(255, 255, 255)):
    im = Image.new("RGB", size, bg); d = ImageDraw.Draw(im)
    d.rectangle((4, 4, size[0]-5, size[1]-5), outline=fg, width=4)
    s = size[1]
    while s > 8:
        f = ImageFont.truetype("arialbd.ttf", s); b = d.textbbox((0, 0), text, font=f)
        if b[2]-b[0] < size[0]-40 and b[3]-b[1] < size[1]-36: break
        s -= 2
    d.text(((size[0]-b[0]-b[2])/2, (size[1]-b[1]-b[3])/2), text, font=f, fill=fg)
    return save(mapname, name, im)
