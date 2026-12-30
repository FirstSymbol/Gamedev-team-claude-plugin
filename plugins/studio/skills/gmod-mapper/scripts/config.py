"""Paths of the map kit. Order: environment, mapkit.json in the project root, Steam libraries.
python tools/config.py   print what was found.  mapkit.json: {"gmod": "...", "blender": "...", "tmp": "..."}"""
import json, os, re, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
_f = ROOT / "mapkit.json"
CFG = json.loads(_f.read_text(encoding="utf-8")) if _f.exists() else {}
for _s in (sys.stdout, sys.stderr): _s.reconfigure(encoding="utf-8")

def _steam():
    """All Steam library folders (steamapps/common)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k: base = Path(winreg.QueryValueEx(k, "SteamPath")[0])
    except (ImportError, OSError): return []
    v = base / "steamapps/libraryfolders.vdf"
    libs = [base, *(Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"(.+?)"', v.read_text(encoding="utf-8", errors="ignore")))] if v.exists() else [base]
    return list(dict.fromkeys(l / "steamapps/common" for l in libs))

def _find(env, key, rel):
    for p in (os.environ.get(env), CFG.get(key)):
        if p: return Path(p)
    return next((l / rel for l in _steam() if (l / rel).exists()), None)

GMOD = _find("HAMMER_GMOD", "gmod", "GarrysMod")
if not GMOD or not (GMOD / "garrysmod").is_dir():
    sys.exit(f"Garry's Mod not found ({GMOD}). Put its folder into {_f} as \"gmod\" or into HAMMER_GMOD.")
GAME = GMOD / "garrysmod"
BIN = GMOD / "bin" / "win64"  # compilers, studiomdl and Hammer++: Steam branch x86-64
if not (BIN / "vbsp.exe").exists(): sys.exit(f"No map compilers in {BIN}: switch the game to the Steam beta branch x86-64.")
TMP = Path(os.environ.get("MAPKIT_TMP") or CFG.get("tmp") or ROOT / "out" / "tmp")

def blender():
    p = _find("MAPKIT_BLENDER", "blender", "Blender/blender.exe") or shutil.which("blender") or \
        next(iter(sorted(Path(os.environ.get("ProgramFiles", "/")).glob("Blender Foundation/*/blender.exe"), reverse=True)), None)
    if not p or not Path(p).exists(): sys.exit(f"Blender not found ({p}). Put blender.exe into {_f} as \"blender\".")
    return str(p)

if __name__ == "__main__":
    print("project ", ROOT); print("game    ", GMOD); print("temp    ", TMP)
    print("Hammer++", "yes" if (BIN / "hammerplusplus.exe").exists() else "NOT INSTALLED")
    print("darkrp  ", "yes" if (GAME / "gamemodes/darkrp").is_dir() else "not installed in this game copy"); print("blender ", blender())
