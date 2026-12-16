"""Live-Blender safety of the pack scripts, WITHOUT launching Blender (plain Python 3.9+, numpy; pytest optional).

Run: python tests/blender/test_live_guard.py   (exit 0 = pass)   or   python -m pytest tests/blender/test_live_guard.py -q
1. static: no pack script calls wm.open_mainfile / read_factory_settings / read_homefile / revert_mainfile directly
   (only through _live_guard), and every save_as_mainfile passes copy=True (allow-list: vendored _bpyx CLI, headless).
2. behaviour with a fake `bpy` whose app.background is False (= the human's live Blender): template_fit.load_mesh,
   cam_match.write_blend and plan_build.build(clear=True) refuse BEFORE any bpy.ops call; with background True they proceed.
"""
import ast
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
REPLACERS = {"open_mainfile", "read_factory_settings", "read_homefile", "revert_mainfile", "read_userpref"}
SAVE_NO_COPY_OK = {"_bpyx.py"}  # vendored cli(): runs only as `blender -b -P x.py -- --save`


def _calls(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            yield node, node.func.attr


def static_findings():
    bad = []
    for fn in sorted(os.listdir(SCRIPTS)):
        if not fn.endswith(".py") or fn == "_live_guard.py":
            continue
        tree = ast.parse(open(os.path.join(SCRIPTS, fn), encoding="utf-8").read())
        guarded = {f.name for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)
                   and any(a == "require_background" for _, a in _calls(f))}
        for f in [f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)] + [tree]:
            body = f.body if f is not tree else [s for s in tree.body if not isinstance(s, (ast.FunctionDef, ast.ClassDef))]
            for stmt in body:
                for call, attr in _calls(stmt):
                    where = f"{fn}:{call.lineno}"
                    if attr in REPLACERS and getattr(f, "name", None) not in guarded:
                        bad.append(f"{where} {attr} without _live_guard")
                    if attr == "save_as_mainfile" and fn not in SAVE_NO_COPY_OK:
                        copy = [k for k in call.keywords if k.arg == "copy"]
                        if not (copy and isinstance(copy[0].value, ast.Constant) and copy[0].value.value is True):
                            bad.append(f"{where} save_as_mainfile without copy=True")
    return sorted(set(bad))


class _Ops:
    def __init__(self, log):
        self.log = log

    def __getattr__(self, name):
        return lambda *a, **k: self.log.append(name)


def fake_bpy(background):
    log = []
    ops = types.SimpleNamespace(wm=_Ops(log), object=_Ops(log))
    data = types.SimpleNamespace(objects=[], meshes=[], materials=types.SimpleNamespace(get=lambda n: None))
    bpy = types.ModuleType("bpy")
    bpy.app = types.SimpleNamespace(background=background, version=(5, 2, 0))
    bpy.ops, bpy.data, bpy.context = ops, data, types.SimpleNamespace()
    return bpy, log


def _install(background):
    bpy, log = fake_bpy(background)
    sys.modules["bpy"] = bpy
    for name in ("bmesh", "mathutils"):
        sys.modules.setdefault(name, types.ModuleType(name))
    if SCRIPTS not in sys.path:
        sys.path.insert(0, SCRIPTS)
    return log


def _refused(fn):
    import _live_guard as lg
    try:
        fn()
    except lg.LiveBlenderRefused:
        return True
    return False


def test_static_no_unguarded_file_replacement():
    bad = static_findings()
    assert not bad, bad


def test_guard_refuses_live_and_allows_headless():
    log = _install(False)
    import _live_guard as lg
    assert not lg.is_background()
    assert _refused(lambda: lg.open_blend("x.blend")) and _refused(lg.reset_empty)
    assert log == [], log  # refused before any bpy.ops call
    log = _install(True)
    lg.open_blend("x.blend")
    lg.reset_empty()
    assert log == ["open_mainfile", "read_factory_settings"], log


def test_scripts_refuse_live():
    import importlib
    log = _install(False)
    import template_fit
    import cam_match
    importlib.reload(template_fit)
    assert _refused(lambda: template_fit.load_mesh("target.blend"))
    assert _refused(lambda: cam_match.write_blend({"blender": {}}, "cam.blend"))
    import plan_build
    importlib.reload(plan_build)
    assert _refused(lambda: plan_build.build({"parts": []}, clear=True))
    assert plan_build.build({"parts": []})["objects"] == []  # live default = clear False, nothing deleted
    assert log == [], log


def test_no_owner_default_paths():
    """shipped scripts carry no machine-specific absolute default paths (user names, launcher dirs)."""
    bad = []
    for fn in sorted(os.listdir(SCRIPTS)):
        if fn.endswith(".py"):
            txt = open(os.path.join(SCRIPTS, fn), encoding="utf-8").read()
            for pat in ("C:/Users/", "C:\\\\Users\\\\", "D:/General", "D:/claude-temp", "D:\\\\claude-temp"):
                if pat in txt:
                    bad.append(f"{fn}: {pat}")
    assert not bad, bad


if __name__ == "__main__":
    fails = []
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except AssertionError as e:
                print("FAIL", name, e)
                fails.append(name)
    print("RESULT: " + ("ALL PASS" if not fails else f"FAILED {fails}"))
    sys.exit(1 if fails else 0)
