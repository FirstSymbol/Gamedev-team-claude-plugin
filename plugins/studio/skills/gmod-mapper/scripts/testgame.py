"""A light copy of the game made of links, to test another gamemode (DarkRP) without touching the human's game.
python tools/testgame.py create <folder> [--gamemode <gamemode folder, its name = gamemode name>]
python tools/testgame.py remove <folder>      unlinks the shared folders FIRST, then deletes the copy
Use it: set HAMMER_GMOD=<folder> for tools/build.py and tools/shot.py. The folder must be on the game's drive."""
import os, shutil, subprocess, sys
from pathlib import Path
MARK = "mapkit_testgame.txt"

def is_link(p): return bool(os.lstat(p).st_file_attributes & 0x400)
def junction(dst, src):
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(dst), str(src)], capture_output=True)
    if r.returncode: sys.exit(f"cannot link {dst}")

def create(t, mode):
    from config import GAME, GMOD
    if t.exists() and any(t.iterdir()): sys.exit(f"{t} is not empty")
    if t.drive.lower() != GMOD.drive.lower(): sys.exit(f"put the copy on drive {GMOD.drive}: hard links do not cross drives")
    g = t / "garrysmod"; g.mkdir(parents=True); (t / MARK).write_text(str(GMOD))
    for d in ("bin", "sourceengine", "platform"): junction(t / d, GMOD / d)
    for f in ("gmod.exe", "steam_appid.txt"):
        if (GMOD / f).exists(): shutil.copy(GMOD / f, t)
    (t / "steam_appid.txt").write_text("4000")
    for d in ("lua", "html", "resource", "particles", "scenes", "fallbacks", "backgrounds"):
        if (GAME / d).is_dir(): junction(g / d, GAME / d)
    for f in GAME.iterdir():
        if f.suffix == ".vpk": os.link(f, g / f.name)
        elif f.name in ("gameinfo.txt", "steam.inf", "garrysmod.ver", "lights.rad", "detail.vbsp"): shutil.copy(f, g)
    for d in ("cfg", "settings"): shutil.copytree(GAME / d, g / d)
    for d in ("addons", "maps", "materials", "models", "data", "cache", "gamemodes", "screenshots"): (g / d).mkdir()
    for d in ("base", "sandbox"): junction(g / "gamemodes" / d, GAME / "gamemodes" / d)
    if mode: shutil.copytree(mode, g / "gamemodes" / mode.name, ignore=shutil.ignore_patterns(".git"))
    print(f"ready: HAMMER_GMOD={t}")

def remove(t):
    if not (t / MARK).exists(): sys.exit(f"{t} was not made by this tool")
    n = 0
    for base, dirs, _ in os.walk(t):
        for d in list(dirs):
            p = Path(base) / d
            if is_link(p): os.rmdir(p); dirs.remove(d); n += 1   # removes the link, never its target
    for base, dirs, _ in os.walk(t):
        if any(is_link(Path(base) / d) for d in dirs): sys.exit("links are left, nothing deleted")
    shutil.rmtree(t); print(f"removed, links unlinked: {n}")

if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ("create", "remove"): sys.exit(__doc__)
    t = Path(a[1]).resolve()
    if a[0] == "remove": remove(t)
    else:
        m = Path(a[a.index("--gamemode")+1]).resolve() if "--gamemode" in a else None
        if m and not (m / f"{m.name}.txt").exists(): sys.exit(f"{m}: the folder must be named like the gamemode and hold {m.name}.txt")
        create(t, m)
