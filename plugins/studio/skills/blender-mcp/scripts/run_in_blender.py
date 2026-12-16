#!/usr/bin/env python3
"""Run a skill script in headless Blender and print only its JSON result.

Host-side (system Python 3.9+, no bpy). Finds Blender automatically:
$BLENDER_EXE > PATH > standard install dirs > Steam libraries (newest version wins).
Blender runs at below-normal priority and is killed (whole process tree) after --timeout seconds.

Usage:
  python run_in_blender.py [--blend FILE] [--user-prefs] [--timeout S] SCRIPT.py [-- script args]
  python run_in_blender.py --expr "import bpy; print(bpy.app.version_string)"
  python run_in_blender.py --which          # print the Blender path it would use
Exit code: 0 ok, 1 script error, 2 Blender not found, 3 timeout ({"ok":false,"timeout":true}).
Other host scripts import find_blender() / scratch_dir() from here (one lookup, no machine paths in scripts).
"""
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile

MARK = "@@JSON@@"
DEFAULT_TIMEOUT = 300


def _ver(path):
    m = re.search(r"(\d+)\.(\d+)", path)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def _steam_libraries():
    """Steam library roots from the registry + libraryfolders.vdf (Windows); [] elsewhere or on any error."""
    roots = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            roots.append(winreg.QueryValueEx(k, "SteamPath")[0])
    except (ImportError, OSError):
        pass
    roots.append(r"C:\Program Files (x86)\Steam")
    libs = []
    for r in roots:
        vdf = os.path.join(r, "steamapps", "libraryfolders.vdf")
        libs.append(r)
        try:
            with open(vdf, encoding="utf-8", errors="replace") as f:
                libs += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        except OSError:
            pass
    return list(dict.fromkeys(libs))


def find_blender():
    env = os.environ.get("BLENDER_EXE")
    if env and os.path.isfile(env):
        return env
    hit = shutil.which("blender")
    if hit:
        return hit
    pats = {
        "win32": [r"C:\Program Files\Blender Foundation\Blender *\blender.exe",
                  os.path.expandvars(r"%LOCALAPPDATA%\Programs\Blender Foundation\Blender *\blender.exe")]
                 + [os.path.join(lib, "steamapps", "common", "Blender", "blender.exe") for lib in _steam_libraries()],
        "darwin": ["/Applications/Blender*.app/Contents/MacOS/Blender",
                   os.path.expanduser("~/Applications/Blender*.app/Contents/MacOS/Blender")],
    }.get(sys.platform, ["/usr/bin/blender", "/opt/blender*/blender", "/snap/bin/blender",
                         os.path.expanduser("~/blender*/blender"),
                         os.path.expanduser("~/.steam/steam/steamapps/common/Blender/blender")])
    found = [p for pat in pats for p in glob.glob(pat) if os.path.isfile(p)]
    return max(found, key=_ver) if found else None


def scratch_dir(name):
    """Scratch folder for caches/renders: $STUDIO_SCRATCH, else the OS temp dir; created on demand."""
    d = os.path.join(os.environ.get("STUDIO_SCRATCH") or tempfile.gettempdir(), name)
    os.makedirs(d, exist_ok=True)
    return d


def run_blender(cmd, timeout=DEFAULT_TIMEOUT):
    """Run a Blender command line at low priority; kill the whole tree on timeout. Returns (returncode|None, stdout, stderr)."""
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = subprocess.BELOW_NORMAL_PRIORITY_CLASS
    else:
        kw["start_new_session"] = True
        kw["preexec_fn"] = lambda: os.nice(10)
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                         errors="replace", **kw)
    try:
        out, err = p.communicate(timeout=timeout)
        return p.returncode, out, err
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            os.killpg(p.pid, signal.SIGKILL)
        out, err = p.communicate()
        return None, out, err


def main():
    a = sys.argv[1:]
    rest = []
    if "--" in a:
        i = a.index("--")
        a, rest = a[:i], a[i + 1:]
    exe = find_blender()
    if not exe:
        print(json.dumps({"ok": False, "error": "Blender not found; set BLENDER_EXE"}))
        return 2
    if "--which" in a:
        print(exe)
        return 0
    timeout = float(a[a.index("--timeout") + 1]) if "--timeout" in a else DEFAULT_TIMEOUT
    cmd = [exe, "-b"]
    if "--blend" in a:
        cmd.append(a[a.index("--blend") + 1])
    if "--user-prefs" not in a:
        cmd.append("--factory-startup")
    cmd += ["--python-exit-code", "1"]
    if "--expr" in a:
        cmd += ["--python-expr", a[a.index("--expr") + 1]]
    else:
        scripts = [x for x in a if x.endswith(".py")]
        if not scripts:
            print(__doc__)
            return 1
        cmd += ["-P", scripts[0]]
    cmd += ["--"] + rest
    rc, stdout, stderr = run_blender(cmd, timeout)
    if rc is None:
        tail = (stderr or stdout or "").strip().splitlines()[-10:]
        print(json.dumps({"ok": False, "timeout": True, "timeout_s": timeout, "log_tail": tail}))
        return 3
    out = [ln[len(MARK):] for ln in stdout.splitlines() if ln.startswith(MARK)]
    if out:
        print("\n".join(out))
    elif "--expr" in a:
        # free-form expression: show stdout minus Blender banner noise
        noise = ("Blender ", "Read prefs", "Read blend", "Blender quit", "Color management")
        print("\n".join(ln for ln in stdout.splitlines() if ln and not ln.startswith(noise)))
    if rc != 0 and not out:
        tail = (stderr or stdout).strip().splitlines()[-15:]
        print(json.dumps({"ok": False, "returncode": rc, "log_tail": tail}))
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
