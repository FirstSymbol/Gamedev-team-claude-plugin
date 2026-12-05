"""rig_capture.py - GUI evidence capture for rigs: viewport screenshot (rig overlay + N-panel) and motion GIF.

Runs in its OWN Blender GUI process (never the owner's running Blender). Two entry modes, one file:

  Launcher (system Python, no bpy) - starts Blender, waits, assembles the GIF with Pillow:
    python rig_capture.py --blender "D:/.../blender.exe" --sample rigify --out DIR [--frames 16]
    python rig_capture.py --blender BLENDER --blend rig.blend --armature RIG_Body [--action A_Walk] --out DIR
    python rig_capture.py --assemble DIR/frames --gif DIR/rig.gif [--fps 10] [--width 800]   (GIF only)

  Inside Blender (what the launcher runs; can be run by hand):
    blender --factory-startup --window-geometry 0 0 1600 900 [file.blend] --python rig_capture.py -- <args>

Args: --out DIR (png/gif/frames land here; default <tmp>/rig_capture), --frames N (default 16),
  --size WxH (window, default 1600x900), --method window|area|opengl (default window), --maximize
  (viewport fills the window; N-panel stays), --front/--three-quarter (view, default three-quarter),
  --keep-open (do not quit), --shot NAME (screenshot basename, default rig_shot), --gif PATH.
  --sample rigify: enables Rigify, adds basic_human metarig, generates, poses IK controls per frame.
  --blend/--armature/--action: open a file, select the armature, play the action over the frame range.

Facts measured on Blender 5.2.5, Windows 11 (2026-12-02):
  - `--window-geometry` fixes the window; default layout then gives ~60 % to the 3D viewport. The
    window size is printed (@@CAPTURE@@ window WxH) and 1600x900 PNGs are ~150-300 KB.
  - `screen.screenshot` (method window) = whole window: viewport + overlays + custom shapes + N-panel +
    outliner + properties. This is the evidence default. `screenshot_area` (method area) = viewport only.
  - `render.opengl(view_context=True)` (method opengl) = viewport render at SCENE resolution (1920x1080):
    bones, custom shapes, bone colours and grid DO appear (overlays are kept), but no UI panels. Use it
    for clean hero frames; `window` for evidence that must show the rig panel / bone collections.
  - Measured: 12 frames at 1600x900 + GIF (800 px wide, 128 colours) ~ 15 s total, GIF ~0.6 MB.
  - Splash popup covers the shot on a factory start: the launcher writes a throw-away user config
    (BLENDER_USER_CONFIG=<out>/_cfg, show_splash off); the owner's preferences are never touched.
  - A mesh is not needed for the overlay; for skinned characters pass --blend with the rigged file.
  - Everything runs from bpy.app.timers (the window is not ready at --python time); a generator yields
    the delay before the next step. The process quits itself with wm.quit_blender (exit code 0).
  - View: front or three-quarter, perspective, distance = 2.2 x rig height, rig shown in front (x-ray
    bones), overlay bones ON, custom shapes ON (pose mode), N-panel open on the Item tab (Rigify
    rig UI / properties live there), Properties editor on the Armature data tab (bone collections).
"""
import os
import sys
import math
import time

try:
    import bpy  # noqa
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False

BODY = "@@CAPTURE@@"


def _args(argv):
    import argparse
    p = argparse.ArgumentParser(prog="rig_capture.py")
    p.add_argument("--blender")
    p.add_argument("--sample", choices=["rigify"])
    p.add_argument("--blend")
    p.add_argument("--armature")
    p.add_argument("--action")
    p.add_argument("--out", default=os.path.join(os.environ.get("TEMP", "/tmp"), "rig_capture"))
    p.add_argument("--frames", type=int, default=16)
    p.add_argument("--size", default="1600x900")
    p.add_argument("--method", choices=["window", "area", "opengl"], default="window")
    p.add_argument("--maximize", action="store_true")
    p.add_argument("--front", action="store_true")
    p.add_argument("--focus", help="close-up: comma-separated bone names to frame (e.g. head,jaw_master or hand.L)")
    p.add_argument("--focus-size", type=float, default=0.35, help="close-up view height in metres")
    p.add_argument("--visible", action="store_true", help="open the capture window on screen (default: off-screen, no focus)")
    p.add_argument("--yaw", type=float, help="view yaw in degrees around Z (0 = front; default -35, --front = 0)")
    p.add_argument("--keep-open", action="store_true")
    p.add_argument("--shot", default="rig_shot")
    p.add_argument("--gif")
    p.add_argument("--fps", type=int, default=10)
    p.add_argument("--width", type=int, default=800)
    p.add_argument("--assemble")
    return p.parse_args(argv)


# ---------------------------------------------------------------- GIF (system Python, Pillow)
def assemble_gif(frames_dir, gif_path, fps=10, width=800):
    from PIL import Image
    names = sorted(n for n in os.listdir(frames_dir) if n.lower().endswith(".png"))
    if not names:
        raise SystemExit("no png frames in " + frames_dir)
    ims = []
    for n in names:
        im = Image.open(os.path.join(frames_dir, n)).convert("RGB")
        h = round(im.height * width / im.width)
        ims.append(im.resize((width, h), Image.LANCZOS).quantize(colors=128, method=Image.Quantize.MEDIANCUT))
    ims[0].save(gif_path, save_all=True, append_images=ims[1:], duration=int(1000 / fps), loop=0, optimize=True)
    print(BODY, "gif", gif_path, len(ims), "frames", round(os.path.getsize(gif_path) / 1024), "KB")


def launch(a):
    import subprocess
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    w, h = a.size.lower().split("x")
    # isolated config dir (owner's prefs untouched); splash off, else the splash popup covers the shot
    cfg = os.path.join(out, "_cfg")
    os.makedirs(cfg, exist_ok=True)
    env = dict(os.environ, BLENDER_USER_CONFIG=cfg)
    subprocess.run([a.blender, "-b", "--factory-startup", "--python-expr",
                    "import bpy; bpy.context.preferences.view.show_splash=False; bpy.ops.wm.save_userpref()"],
                   env=env, timeout=120, stdout=subprocess.DEVNULL)
    # --enable-autoexec: Rigify's rig UI is a registered text block; without it the panel stays empty and an
    # "automatic execution disabled" popup covers the viewport. Only for this separate capture process.
    # The window must not cover the owner's apps: by default it opens OFF-SCREEN (left of the primary monitor) and
    # without taking focus (SW_SHOWNOACTIVATE); screenshots read Blender's own framebuffer, not the desktop.
    # --visible restores the old on-screen placement (debugging).
    x0 = "0" if a.visible else str(-(int(w) + 400))
    cmd = [a.blender, "--enable-autoexec", "--window-geometry", x0, "0", w, h]
    if a.blend:
        cmd.append(os.path.abspath(a.blend))
    cmd += ["--python", os.path.abspath(__file__), "--"] + [x for x in sys.argv[1:] if x != "--blender" and x != a.blender]
    print("launching", " ".join(cmd))
    kw = {}
    if os.name == "nt" and not a.visible:
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 4          # SW_SHOWNOACTIVATE: shown, but focus stays with the owner's window
        kw["startupinfo"] = si
    r = subprocess.run(cmd, timeout=600, env=env, **kw)
    print("blender exit", r.returncode)
    fr = os.path.join(out, "frames")
    if os.path.isdir(fr) and os.listdir(fr):
        assemble_gif(fr, a.gif or os.path.join(out, "rig.gif"), a.fps, a.width)


# ---------------------------------------------------------------- inside Blender
def _win():
    return bpy.context.window_manager.windows[0]


def _area(kind):
    for ar in _win().screen.areas:
        if ar.type == kind:
            return ar
    return None


def _region(area, kind="WINDOW"):
    for rg in area.regions:
        if rg.type == kind:
            return rg
    return None


def _override(**kw):
    w = _win()
    return bpy.context.temp_override(window=w, screen=w.screen, **kw)


def _snap(path, method):
    path = os.path.abspath(path)
    if method == "area":
        ar = _area("VIEW_3D")
        with _override(area=ar, region=_region(ar)):
            bpy.ops.screen.screenshot_area(filepath=path)
    elif method == "opengl":
        ar = _area("VIEW_3D")
        sc = bpy.context.scene
        sc.render.filepath = path
        sc.render.image_settings.file_format = "PNG"
        with _override(area=ar, region=_region(ar)):
            bpy.ops.render.opengl(write_still=True, view_context=True)
    else:
        with _override():
            bpy.ops.screen.screenshot(filepath=path, check_existing=False)
    print(BODY, "shot", path, os.path.exists(path) and os.path.getsize(path))


def _setup_view(rig, a):
    from mathutils import Vector, Euler
    pts = [rig.matrix_world @ Vector(c) for c in rig.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    centre, height = (lo + hi) / 2, max(hi.z - lo.z, 0.5)
    if a.focus:                          # close-up on bones (face, hand): full-body shots make them unreadable
        heads = [rig.matrix_world @ rig.data.bones[n].head_local for n in a.focus.split(",") if n in rig.data.bones]
        if heads:
            centre = sum(heads, Vector()) / len(heads)
            height = a.focus_size
        else:
            print(BODY, "focus bones not found:", a.focus)
    ar = _area("VIEW_3D")
    if a.maximize:
        with _override(area=ar, region=_region(ar)):
            bpy.ops.screen.screen_full_area(use_hide_panels=False)
        ar = _area("VIEW_3D")
    sp = ar.spaces.active
    sp.show_region_ui = True            # N-panel
    sp.overlay.show_overlays = True
    sp.overlay.show_bones = True
    sp.show_gizmo = False
    sp.shading.type = "SOLID"
    sp.shading.color_type = "SINGLE"    # plain grey skin: asset materials/checkers hide deformation problems
    rv = sp.region_3d
    rv.view_perspective = "PERSP"
    rv.view_location = centre
    rv.view_distance = height * 1.35
    yaw = math.radians(a.yaw) if a.yaw is not None else (0.0 if a.front else math.radians(-35))
    rv.view_rotation = Euler((math.radians(80), 0, yaw)).to_quaternion()
    rig.show_in_front = True
    # active bone -> Transform + rig properties show in the N-panel; Rigify names first, then any control
    # with a custom shape (hand-built rigs)
    names = ["hand_ik.L", "torso"] + [pb.name for pb in rig.pose.bones if pb.custom_shape]
    for nm in names:
        if nm in rig.data.bones:
            rig.data.bones.active = rig.data.bones[nm]
            rig.pose.bones[nm].select = True     # 5.x: selection lives on the pose bone
            break
    rig.data.display_type = "OCTAHEDRAL"
    pr = _area("PROPERTIES")
    if pr:
        pr.spaces.active.context = "DATA"
    print(BODY, "window", _win().width, "x", _win().height, "viewport", ar.width, "x", ar.height, "height_m", round(height, 2))
    return ar


def _sample_rigify():
    import addon_utils
    if "rigify" not in bpy.context.preferences.addons:
        addon_utils.enable("rigify", default_set=True, persistent=False)
    for ob in list(bpy.context.scene.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    bpy.ops.object.armature_basic_human_metarig_add()
    meta = bpy.context.active_object
    bpy.ops.object.select_all(action="DESELECT")
    meta.select_set(True)
    bpy.context.view_layer.objects.active = meta
    bpy.ops.pose.rigify_generate()
    rig = meta.data.rigify_target_rig
    meta.hide_set(True)
    return rig


def _pose_fn(rig):
    from mathutils import Matrix
    pb = rig.pose.bones
    names = [n for n in ("torso", "hand_ik.L", "hand_ik.R", "foot_ik.L", "foot_ik.R", "head") if n in pb]
    rest = {n: pb[n].matrix.copy() for n in names}
    print(BODY, "posed controls", names, "total_bones", len(pb))

    def pose(t):
        s = 0.5 - 0.5 * math.cos(2 * math.pi * t)
        sw = math.sin(2 * math.pi * t)
        moves = {"hand_ik.L": (0.0, -0.15 * s, 0.45 * s), "hand_ik.R": (0.0, 0.1 * s, 0.1 * s),
                 "foot_ik.R": (0.0, -0.1 * s, 0.25 * max(0.0, sw)), "foot_ik.L": (0.0, 0.0, 0.0),
                 "torso": (0.0, 0.0, -0.08 * s), "head": (0.0, 0.0, 0.0)}
        for n in names:  # parent-first order of the tuple above is good enough for IK controls
            dx, dy, dz = moves[n]
            m = Matrix.Translation((dx, dy, dz)) @ rest[n]
            if n == "torso":
                m = Matrix.Translation((dx, dy, dz)) @ Matrix.Rotation(math.radians(18) * sw, 4, "Z") @ rest[n]
            pb[n].matrix = m
            bpy.context.view_layer.update()
        if "hand_ik.L" in pb and t in (0.0, 0.5):
            print(BODY, "t", t, "hand_ik.L z", round(pb["hand_ik.L"].matrix.translation.z, 3))
    return pose


def run(a):
    out = os.path.abspath(a.out)
    fdir = os.path.join(out, "frames")
    os.makedirs(fdir, exist_ok=True)
    for f in os.listdir(fdir):
        if f.endswith(".png"):
            os.remove(os.path.join(fdir, f))

    def steps():
        yield 1.5                                   # let the window finish drawing
        if a.sample == "rigify":
            rig = _sample_rigify()
            yield 0.5
        else:
            rig = bpy.data.objects.get(a.armature) if a.armature else next(o for o in bpy.data.objects if o.type == "ARMATURE")
        bpy.ops.object.select_all(action="DESELECT")
        rig.hide_set(False)
        rig.select_set(True)
        bpy.context.view_layer.objects.active = rig
        if bpy.context.object.mode != "POSE":
            bpy.ops.object.mode_set(mode="POSE")
        _setup_view(rig, a)
        pose = _pose_fn(rig) if a.sample == "rigify" else None
        if a.action:
            rig.animation_data_create().action = bpy.data.actions[a.action]
        yield 1.0
        if pose:
            pose(0.0)
        yield 0.8
        _snap(os.path.join(out, a.shot + ".png"), a.method)
        sc = bpy.context.scene
        f0, f1 = (sc.frame_start, sc.frame_end)
        if a.action:
            f0, f1 = (int(x) for x in bpy.data.actions[a.action].frame_range)
        for i in range(a.frames):
            t = i / a.frames
            if pose:
                pose(t)
            else:
                sc.frame_set(round(f0 + (f1 - f0) * t))
            yield 0.45
            _snap(os.path.join(fdir, "f%03d.png" % i), a.method)
        print(BODY, "done frames", a.frames)
        if not a.keep_open:
            bpy.ops.wm.quit_blender()

    gen = steps()

    def tick():
        try:
            return next(gen)
        except StopIteration:
            return None
        except Exception:
            import traceback
            traceback.print_exc()
            if not a.keep_open:
                bpy.ops.wm.quit_blender()
            return None

    bpy.app.timers.register(tick, first_interval=1.0)


if __name__ == "__main__":
    if IN_BLENDER:
        run(_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
    else:
        A = _args(sys.argv[1:])
        if A.assemble:
            assemble_gif(A.assemble, A.gif or os.path.join(A.assemble, "..", "rig.gif"), A.fps, A.width)
        else:
            launch(A)
