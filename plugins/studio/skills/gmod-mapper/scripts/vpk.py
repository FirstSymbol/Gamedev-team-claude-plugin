"""Read game files from VPKs. static(model): can the model be a prop_static."""
import struct, sys
from functools import lru_cache
from config import GAME, GMOD, ROOT

@lru_cache
def table():
    out = {}
    for d in [*GAME.glob("*_dir.vpk"), *GMOD.glob("sourceengine/*_dir.vpk")]:
        b = d.read_bytes(); ver, size = struct.unpack_from("<II", b, 4); i = base = 28 if ver == 2 else 12
        def s():
            nonlocal i
            j = b.index(0, i); r = b[i:j].decode("latin1"); i = j+1; return r
        while ext := s():
            while path := s():
                while name := s():
                    _, pre, arc, off, ln, _ = struct.unpack_from("<IHHIIH", b, i); i += 18
                    key = (f"{path}/" if path != " " else "") + f"{name}.{ext}"
                    out.setdefault(key.lower(), (d, b[i:i+pre], arc, off + (base+size if arc == 0x7fff else 0), ln)); i += pre
    return out

def read(name, limit=None):
    if name.lower() not in table():  # own model or texture from content/<map>/
        with open(next((ROOT / "content").glob("*/" + name.lower())), "rb") as h: return h.read(limit or -1)
    d, pre, arc, off, ln = table()[name.lower()]
    f = d if arc == 0x7fff else d.with_name(d.name.replace("_dir.vpk", f"_{arc:03d}.vpk"))
    with open(f, "rb") as h:
        h.seek(off); return pre + h.read(min(ln, limit or ln))

def hull(model):
    """(minx, miny, minz, maxx, maxy, maxz) of the model"""
    return struct.unpack_from("<6f", read(model.lower(), 160), 104)

@lru_cache(None)
def static(model):
    """OK for prop_static: $staticprop flag and no prop_data without allowstatic (else vbsp drops the model)."""
    b = read(model).lower()
    return bool(struct.unpack_from("<i", b, 152)[0] & 16) and not (b"prop_data" in b and b"allowstatic" not in b)

if __name__ == "__main__":  # python tools/vpk.py <text> : models, marked static or dynamic
    for k in sorted(k for k in table() if k.endswith(".mdl") and sys.argv[1] in k)[:80]:
        print("static " if static(k) else "dynamic", k)
