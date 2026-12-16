"""_live_guard - keep pack scripts from replacing, re-pointing or wiping the human's open .blend.

The same bpy calls are harmless headless (blender -b, run_in_blender.py) and destructive in the live Blender that MCP
`execute_blender_code` drives:
  wm.open_mainfile / read_factory_settings / read_homefile  -> replace the human's session (unsaved work is lost);
  wm.save_as_mainfile without copy=True                      -> re-points the session (their next Ctrl+S writes our file);
  removing every object in bpy.data                          -> deletes their scene.
Pack scripts route those calls through this module. It imports bpy lazily, so host Python (and tests) can import it.

  require_background("what")      raise LiveBlenderRefused unless bpy.app.background (or no bpy at all)
  open_blend(path)                headless-only wm.open_mainfile
  reset_empty()                   headless-only read_factory_settings(use_empty=True)
  save_copy(path)                 save_as_mainfile(copy=True): writes a copy, the session keeps its own path
  write_objects(path, objects)    write ONLY these objects (+ their data) into a new .blend, one scene; live-safe
"""
import os


class LiveBlenderRefused(RuntimeError):
    """A headless-only action was called inside the human's live Blender."""


def _bpy():
    try:
        import bpy
    except ImportError:
        return None
    return bpy


def is_background():
    """True headless (blender -b) or outside Blender; False inside the human's live Blender."""
    bpy = _bpy()
    return True if bpy is None else bool(bpy.app.background)


def require_background(action):
    if not is_background():
        raise LiveBlenderRefused(
            f"{action} is headless-only: in the live Blender it would replace or re-point the human's open .blend. "
            "Run the script with run_in_blender.py (blender -b) instead.")


def open_blend(path, **kw):
    """wm.open_mainfile, headless only. Returns the absolute path."""
    require_background(f"opening {os.path.basename(str(path))}")
    path = os.path.abspath(path)
    _bpy().ops.wm.open_mainfile(filepath=path, **kw)
    return path


def reset_empty():
    """read_factory_settings(use_empty=True), headless only."""
    require_background("resetting to an empty factory scene")
    _bpy().ops.wm.read_factory_settings(use_empty=True)


def save_copy(path):
    """Save the current session to path as a COPY: the open file keeps its own path. Safe live and headless."""
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    _bpy().ops.wm.save_as_mainfile(filepath=path, copy=True)
    return path


def write_objects(path, objects, scene_name="EXPORT"):
    """Write only `objects` (with their meshes/materials) to a new .blend holding one scene. The open session, its path and
    its scenes are untouched (bpy.data.libraries.write). The caller still owns the objects in the current file."""
    bpy = _bpy()
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sc = bpy.data.scenes.new(scene_name)
    try:
        for ob in objects:
            sc.collection.objects.link(ob)
        bpy.data.libraries.write(path, {sc}, fake_user=True)
    finally:
        bpy.data.scenes.remove(sc)
    return path
