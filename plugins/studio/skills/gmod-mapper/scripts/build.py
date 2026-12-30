"""python tools/build.py <map> [--final] [--nocopy]   maps/<map>.vmf -> bsp -> garrysmod/maps
python tools/build.py --find <text>          search game materials and models"""
import re, shutil, subprocess, sys, time
from config import BIN, GAME, GMOD, ROOT

INDEX = ROOT / "tools" / "content_index.txt"
BAD = re.compile(r"leaked|error|warning|material not found|can't find|could not|missing|not supported|staticprop|doesn't touch|touches >", re.I)

def index():
    if not INDEX.exists():
        vpks = [*GMOD.glob("sourceengine/*_dir.vpk"), *GAME.glob("*_dir.vpk")]
        ps = [subprocess.Popen([BIN / "vpk.exe", "l", v], stdout=subprocess.PIPE, text=True, errors="ignore") for v in vpks]
        found = {l.strip().lower() for p in ps for l in p.communicate()[0].splitlines()}
        INDEX.write_text("\n".join(sorted(f for f in found if f.endswith((".vmt", ".mdl")))), encoding="utf-8")
    return set(INDEX.read_text(encoding="utf-8").splitlines())

def check(vmf):
    text, idx = vmf.read_text(encoding="utf-8"), index()
    miss = [m for m in {x.lower().replace("\\", "/") for x in re.findall(r'"material" "(\d*[^"\d][^"]*)"', text)}
            if f"materials/{m}.vmt" not in idx and not (GAME / f"materials/{m}.vmt").exists()]
    miss = [m for m in miss if f"materials/{m}.vmt" not in {c for c, _ in content(vmf.stem)}]
    miss += [m for m in {x.lower() for x in re.findall(r'"model" "([^*"]+\.mdl)"', text)}
             if m not in idx and not (GAME / m).exists() and m not in {c for c, _ in content(vmf.stem)}]
    import vpk
    for f in [vmf, *(ROOT / "maps/instances").glob("*.vmf")]:
        for e in re.findall(r'"classname" "prop_static"[^{}]*', f.read_text(encoding="utf-8")):
            m = re.search(r'"model" "(.+?)"', e)[1].lower()
            if m not in miss and not vpk.static(m): miss.append(f"{m} cannot be a prop_static, use prop_dynamic")
    if '"material" ""' in text: miss.append("a face with an empty material name")
    if "info_player_start" not in text: miss.append("no info_player_start")
    return miss

def content(name):
    """Own files of the map: content/<map>/materials/... -> [(path in game, file)]"""
    d = ROOT / "content" / name
    return [(f.relative_to(d).as_posix(), f) for f in d.rglob("*") if f.is_file()] if d.exists() else []

def main():
    if sys.argv[1] == "--find":
        hit = sorted((f for f in index() if sys.argv[2].lower() in f), key=lambda f: (f.startswith("materials/models/"), f))
        print("\n".join(hit[:60]) + (f"\n... and {len(hit)-60} more: narrow the text" if len(hit) > 60 else "")); return
    name, final = sys.argv[1], "--final" in sys.argv
    src = ROOT / "maps" / f"{name}.vmf"
    if miss := check(src): sys.exit("Pre-build check: " + ", ".join(miss))
    out = ROOT / "out"; out.mkdir(exist_ok=True)
    base = out / name; shutil.copy(src, base.with_suffix(".vmf"))
    if (ROOT / "maps/instances").exists(): shutil.copytree(ROOT / "maps/instances", out / "instances", dirs_exist_ok=True)
    own = [(rel, f) for rel, f in content(name)]
    for rel, f in own:  # compilers need own files in the game folder during the build; afterwards they travel inside the bsp
        if f"/{name}/" not in f"/{rel}": sys.exit(f"Keep own files in a folder named after the map: {rel}")
        (GAME / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy(f, GAME / rel)
    try: compile_(name, base, final)
    finally:
        for rel, _ in own:
            (GAME / rel).unlink(missing_ok=True)
        for rel, _ in own:
            try: (GAME / rel).parent.rmdir()
            except OSError: pass
    if own:
        lst = out / f"{name}.pack.txt"; lst.write_text("".join(f"{r}\n{f}\n" for r, f in own), encoding="utf-8")
        tmp = out / f"{name}.packed.bsp"
        r = subprocess.run([BIN / "bspzip.exe", "-game", GAME, "-addlist", base.with_suffix(".bsp"), lst, tmp], cwd=BIN,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="ignore")
        if r.returncode or not tmp.exists(): sys.exit("bspzip: " + r.stdout[-800:])
        tmp.replace(base.with_suffix(".bsp")); print(f"own files packed: {len(own)}")
    if "--nocopy" in sys.argv: print("Done (not copied to the game):", base.with_suffix(".bsp")); return
    shutil.copy(base.with_suffix(".bsp"), GAME / "maps" / f"{name}.bsp")
    print("Done:", GAME / "maps" / f"{name}.bsp")

def compile_(name, base, final):
    out = base.parent
    for ext in (".bsp", ".prt", ".lin"): base.with_suffix(ext).unlink(missing_ok=True)
    for exe, args in (("vbsp", ["-blocksize", "8192"]),  # large leaves: without this vvis may never finish under open sky
                       ("vvis", [] if final else ["-fast"]),
                      ("vrad", ["-both", "-final"] if final else ["-hdr", "-fast", "-bounce", "6"])):
        t = time.time()
        for _ in range(3):  # vrad sometimes crashes on exit with 0xC0000005
            r = subprocess.run([BIN / f"{exe}.exe", *args, "-threads", "4", "-game", GAME, base], cwd=BIN,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="ignore")
            if r.returncode != 0xC0000005: break
            print(f"{exe}: random crash 0xC0000005, retrying")
        (out / f"{name}.{exe}.log").write_text(r.stdout, encoding="utf-8")
        print(f"{exe}: code {r.returncode}, {time.time()-t:.1f} s", flush=True)
        for l in dict.fromkeys(l.strip() for l in r.stdout.splitlines() if BAD.search(l)): print("   ", l)
        if r.returncode or "leaked" in r.stdout.lower(): sys.exit(f"STOP at {exe}, log: out/{name}.{exe}.log")

if __name__ == "__main__": main()
