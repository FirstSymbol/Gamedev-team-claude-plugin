"""One command from a .blend to PASS or FAIL: does the asset look the same in Unity URP as in Blender?

Runs parity_scene.py in Blender, LookParity.cs in a scratch Unity project (made here, never your own project) and parity_compare.py.
  python run_parity.py --unity <Unity.exe> --work <folder> --test 1                          known-answer asset, all experiments
  python run_parity.py --unity <Unity.exe> --work <folder> --blend a.blend --objects SM_Crate --maps textures [--fbx SM_Crate.fbx]
The first run of a scratch project is slow (URP import); --project reuses one. --unity and --blender also take a whole command line
in quotes (queue or wrapper program). Exit code 0 = PASS, 1 = FAIL, 2 = could not be checked.
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "..", "blender-mcp", "scripts")))

SETTINGS = """%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!129 &1
PlayerSettings:
  serializedVersion: 28
  companyName: LookParity
  productName: LookParity
  m_ActiveColorSpace: 1
"""


def program(cmd):
    """A path, or a command line in quotes -> list."""
    return [cmd] if os.path.isfile(cmd) else shlex.split(cmd.replace("\\", "/"))


def urp_version(unity):
    base = os.path.dirname(unity[-1])
    for d in ("Data/Resources/PackageManager", "../Resources/PackageManager", "Data/PackageManager"):
        p = os.path.join(base, d, "BuiltInPackages", "com.unity.render-pipelines.universal", "package.json")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f)["version"]
    raise FileNotFoundError(f"no built-in URP package beside {unity[-1]}: Unity 6 or newer is needed")


def make_project(d, unity):
    """Smallest URP project in linear colour space. An existing one is kept (its Library makes the next run fast)."""
    mine = os.path.join(d, "Assets", "Editor", "LookParity")
    if os.path.isdir(os.path.join(d, "Assets")) and not os.path.isdir(mine):
        raise RuntimeError(f"{d} is a Unity project that this script did not make: its packages would be overwritten. Give a new folder")
    os.makedirs(os.path.join(d, "Packages"), exist_ok=True)
    os.makedirs(os.path.join(d, "ProjectSettings"), exist_ok=True)
    deps = {"com.unity.render-pipelines.universal": urp_version(unity)}
    deps.update({f"com.unity.modules.{m}": "1.0.0" for m in ("animation", "imageconversion", "jsonserialize", "physics")})
    with open(os.path.join(d, "Packages", "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"dependencies": deps}, f, indent=2)
    ver = re.search(r"\d+\.\d+\.\d+[abfp]\d+", unity[-1].replace("\\", "/"))
    for name, text in (("ProjectVersion.txt", f"m_EditorVersion: {ver.group(0)}\n" if ver else ""), ("ProjectSettings.asset", SETTINGS)):
        p = os.path.join(d, "ProjectSettings", name)
        if text and not os.path.exists(p):  # without a version Unity adds its default packages, a slow import
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
    os.makedirs(mine, exist_ok=True)
    for f in ("LookParity.cs", "ArtImport.cs", "LookParityView.shader", os.path.join("..", "texture_contract.json")):
        shutil.copy2(os.path.join(HERE, f), os.path.join(mine, os.path.basename(f)))


def call(cmd, log, timeout):
    with open(log, "w", encoding="utf-8", errors="replace") as f:
        try:
            code = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            code = f"timeout after {timeout} s"
    with open(log, encoding="utf-8", errors="replace") as f:
        return code, f.read()


def unity_reason(log):
    """The lines of a Unity log that say why nothing was made."""
    pat = r"error CS\d+|Shader error|No valid Unity Editor license|another Unity instance|Aborting batchmode|Exception:|is not a valid|Could not"
    hits = [x.strip()[:240] for x in log.splitlines() if re.search(pat, x)]
    return "; ".join(dict.fromkeys(hits[:4])) or "see the log"


def run(work, unity, blender="", test=None, cases=None, blend="", objects=None, maps="", fbx="", name="", res=1024, size=(960, 540),
        project="", timeout=1500, skip_blender=False, **_):
    work = os.path.abspath(work)
    os.makedirs(work, exist_ok=True)
    unity = program(unity)
    if not skip_blender:
        if not blender:
            import run_in_blender
            blender = run_in_blender.find_blender()
        if not blender:
            raise FileNotFoundError("Blender not found: pass --blender")
        a = ["--out", work, "--res", str(res), "--size", *map(str, size)]
        for k, v in (("--test", test), ("--maps", maps and os.path.abspath(maps)), ("--fbx", fbx and os.path.abspath(fbx)), ("--name", name)):
            a += [k, str(v)] if v not in (None, "") else []
        for k, v in (("--cases", cases), ("--objects", objects)):
            a += [k, *v] if v else []
        src = [os.path.abspath(blend)] if blend else ["--factory-startup"]
        code, log = call([*program(blender), "-b", *src, "--python-exit-code", "1", "-P", os.path.join(HERE, "parity_scene.py"), "--", *a],
                         os.path.join(work, "blender.log"), timeout)
        line = [x for x in log.splitlines() if x.startswith("@@JSON@@")]
        if code != 0 or not line or not json.loads(line[-1][8:]).get("ok"):
            raise RuntimeError(f"Blender step failed ({code}): {line[-1][8:] if line else 'see blender.log'}")
    project = os.path.abspath(project or os.path.join(work, "project"))
    make_project(project, unity)
    out = os.path.join(work, "unity.json")
    if os.path.exists(out):
        os.remove(out)
    code, log = call([*unity, "-batchmode", "-quit", "-projectPath", project, "-executeMethod", "LookParity.Run", "-parityJob",
                      os.path.join(work, "parity.json"), "-logFile", "-"], os.path.join(work, "unity.log"), timeout)
    if not os.path.exists(out):
        raise RuntimeError(f"Unity step failed ({code}): {unity_reason(log)}")
    import parity_compare
    return parity_compare.run(work)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--work", required=True, help="empty folder for everything this makes")
    p.add_argument("--unity", required=True, help="Unity editor program (6000.x with URP)")
    p.add_argument("--blender", default="", help="Blender program (default: found automatically)")
    p.add_argument("--test", type=int, help="seed of the known-answer asset")
    p.add_argument("--cases", nargs="*", help="only these cases of parity_cases.json")
    p.add_argument("--blend", default="", help="file with the low mesh")
    p.add_argument("--objects", nargs="*", help="low mesh objects")
    p.add_argument("--maps", default="", help="folder with T_<Name>_BaseColor, _Normal, _MaskMap")
    p.add_argument("--fbx", default="", help="exported FBX to check (default: a fresh export with the contract preset)")
    p.add_argument("--name", default="", help="<Name> in T_<Name>_<Map>")
    p.add_argument("--res", type=int, default=1024, help="texture size of the known-answer asset")
    p.add_argument("--size", nargs=2, type=int, default=(960, 540), help="picture size")
    p.add_argument("--project", default="", help="scratch project made by an earlier run (default <work>/project); other projects are refused")
    p.add_argument("--timeout", type=int, default=1500, help="seconds for each program")
    p.add_argument("--skip-blender", action="store_true", help="use the pictures of the last run")
    try:
        rep = run(**vars(p.parse_args()))
    except (OSError, RuntimeError, ValueError) as e:
        rep = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    print("@@JSON@@" + json.dumps(rep, separators=(",", ":")))
    sys.exit(2 if "error" in rep else 0 if rep["ok"] else 1)
