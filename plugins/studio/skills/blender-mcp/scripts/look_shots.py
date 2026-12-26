"""Render standard pictures of a finished asset with its textures, so that an agent can judge the material.

Every asset gets the same lights, floor, balls and exposure, so two pictures from two runs can be compared.
  lights   overcast (soft sky) | sun (12 degrees high, rakes the front at 15 degrees) | lamp (dark room, one small lamp whose highlight falls on the front)
  views    front and back (3/4) | macro (a patch of --macro-mm around --macro X Y Z, metres, Blender world)
  modes    beauty | clay (grey, only shape and normal map) | basecolor normal roughness metallic ao (one map, no light)
  scene    floor and grey ball 0.18, chrome ball; ball_mm in the JSON is the scale; the macro has no balls, its width is known
--textures DIR/T_Crate reads T_Crate_BaseColor, _Normal (+Y) and _MaskMap (R metallic, G AO, A smoothness) and puts them on
every slot; without it the materials of the file are used. Cycles on the CPU with denoiser. Nothing is saved to the source file.
Usage: blender -b --factory-startup -P look_shots.py -- --src SM_Crate.fbx --textures maps/T_Crate --out DIR
       [--views front back macro --macro 0.2 -0.3 0.5 --macro-mm 120] [--lights sun lamp] [--modes beauty clay roughness]
"""
import math
import os
import re
import sys
import time

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as bx  # noqa: E402
import _live_guard as lg  # noqa: E402
import _pix as px  # noqa: E402

LIGHTS = ("overcast", "sun", "lamp")
VIEWS = ("front", "back", "macro")
LIT = ("beauty", "clay")
MAPS = {"basecolor": "Base Color", "normal": "Normal", "roughness": "Roughness", "metallic": "Metallic", "ao": None}
MODES = LIT + tuple(MAPS)
SKIP = re.compile(r"(^(UCX|UBX|USP|UCP)_)|(_LOD[1-9]\d*$)", re.I)      # collision hulls and lower LODs
GREY = 0.18
LENS, SENSOR = 70.0, 36.0
AO_NODE = "look_shots_ao"


# ---------- input ----------
def load_source(src, objects):
    """Open or import the file -> (mesh objects, skipped names)."""
    src = os.path.abspath(src)
    if not os.path.isfile(src):
        raise FileNotFoundError(src)
    ext = os.path.splitext(src)[1].lower()
    if ext == ".blend":
        lg.open_blend(src)
    elif ext in (".fbx", ".glb", ".gltf"):
        lg.reset_empty()
        if ext == ".fbx":
            bpy.ops.wm.fbx_import(filepath=src)
        else:
            bpy.ops.import_scene.gltf(filepath=src)
    else:
        raise ValueError(f"unknown input {ext}: use .blend, .fbx, .glb or .gltf")
    if objects:
        return bx.objects(objects), []
    pool = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.data.polygons and o.visible_get() and not o.hide_render]
    obs = [o for o in pool if not SKIP.search(o.name)]
    if not obs:
        raise ValueError("no visible mesh in the file")
    return obs, [o.name for o in pool if o not in obs]


def texture(prefix, suffix, warnings):
    for ext in (".png", ".tga", ".tif", ".tiff", ".exr", ".jpg"):
        if os.path.isfile(prefix + suffix + ext):
            im = bpy.data.images.load(prefix + suffix + ext)
            im.colorspace_settings.name = "sRGB" if suffix == "_BaseColor" else "Non-Color"
            if suffix == "_MaskMap":
                im.alpha_mode = "CHANNEL_PACKED"
                if im.channels < 4:
                    warnings.append("the MaskMap has no alpha: smoothness reads as 1")
            return im
    warnings.append(f"{os.path.basename(prefix)}{suffix} not found")
    return None


def textured(prefix, warnings):
    """Principled material from the texture set."""
    m = bpy.data.materials.new("look_shots")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    bsdf, out = N("ShaderNodeBsdfPrincipled"), N("ShaderNodeOutputMaterial")
    L(bsdf.outputs[0], out.inputs["Surface"])
    node = {}
    for s in ("_BaseColor", "_Normal", "_MaskMap"):
        im = texture(prefix, s, warnings)
        if im:
            node[s] = N("ShaderNodeTexImage")
            node[s].image = im
    if not node:
        raise FileNotFoundError(f"no texture starts with {prefix}")
    if "_BaseColor" in node:
        L(node["_BaseColor"].outputs["Color"], bsdf.inputs["Base Color"])
    if "_Normal" in node:
        nm = N("ShaderNodeNormalMap")
        L(node["_Normal"].outputs["Color"], nm.inputs["Color"])
        L(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if "_MaskMap" in node:
        sep, inv = N("ShaderNodeSeparateColor"), N("ShaderNodeMath")
        sep.name = AO_NODE
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        L(node["_MaskMap"].outputs["Color"], sep.inputs[0])
        L(sep.outputs[0], bsdf.inputs["Metallic"])
        L(node["_MaskMap"].outputs["Alpha"], inv.inputs[1])
        L(inv.outputs[0], bsdf.inputs["Roughness"])
    return m


def variant(mat, mode):
    """Copy of a material for one mode; None when it has no Principled node."""
    m = mat.copy()
    nt = m.node_tree
    bsdf = bx.node(nt, "BSDF_PRINCIPLED") if nt else None
    if bsdf is None:
        return None
    if mode == "clay":
        for name, v in (("Base Color", (0.35, 0.35, 0.35, 1)), ("Metallic", 0.0), ("Roughness", 0.5)):
            s = bsdf.inputs[name]
            for ln in list(s.links):
                nt.links.remove(ln)
            s.default_value = v
        return m
    emi = nt.nodes.new("ShaderNodeEmission")
    colour = emi.inputs["Color"]
    if mode == "ao":
        nt.links.new(nt.nodes[AO_NODE].outputs[1], colour)
    else:
        sock = bsdf.inputs[MAPS[mode]]
        if mode == "normal" and sock.links:
            sock = sock.links[0].from_node.inputs.get("Color")
        if sock is not None and sock.links:
            nt.links.new(sock.links[0].from_socket, colour)
        elif mode == "normal":
            colour.default_value = (0.5, 0.5, 1, 1)
        else:
            v = sock.default_value
            colour.default_value = (v, v, v, 1) if isinstance(v, float) else tuple(v)
    for out in [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"]:
        nt.links.new(emi.outputs[0], out.inputs["Surface"])
    return m


# ---------- stage ----------
def plain(name, base, rough, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = bx.node(m.node_tree, "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (base, base, base, 1)
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metal
    return m


def round_size(v):
    """Largest of 1, 2, 5 x 10^n that is not above v."""
    e = 10.0 ** math.floor(math.log10(v))
    return max(k * e for k in (1, 2, 5) if k * e <= v * 1.0001)


def direction(az, el):
    """Unit vector: az 0 = front (-Y), positive toward +X; el above the horizon. Degrees."""
    a, b = math.radians(az), math.radians(el)
    return Vector((math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)))


class Stage:
    """Own scene with floor, balls, lights and camera, sized from the asset so that brightness does not depend on size."""

    def __init__(self, obs, res, samples, seconds):
        sc = self.sc = bpy.data.scenes.new("look_shots")
        for o in obs:
            sc.collection.objects.link(o)
            o.hide_render = False
        self.vl = sc.view_layers[0]
        self.vl.update()
        self.dg = self.vl.depsgraph
        self.obs = obs
        pts = [e.matrix_world @ Vector(c) for e in (o.evaluated_get(self.dg) for o in obs) for c in e.bound_box]
        self.lo, self.hi = (Vector([f(p[i] for p in pts) for i in range(3)]) for f in (min, max))
        self.centre, self.size = (self.lo + self.hi) / 2, self.hi - self.lo
        self.D = self.size.length
        if self.D < 1e-6:
            raise ValueError("the asset has no size")
        self.ball = round_size(self.D * 0.16)
        g = 50 * self.D
        me = bpy.data.meshes.new("Floor")
        x, y, z = self.centre.x, self.centre.y, self.lo.z - self.D * 1e-4
        me.from_pydata([(x - g, y - g, z), (x + g, y - g, z), (x + g, y + g, z), (x - g, y + g, z)], [], [(0, 1, 2, 3)])
        self.floor = self.add("Floor", me, plain("Floor", GREY, 0.9))
        self.grey, self.chrome = self.sphere("GreyBall", plain("GreyBall", GREY, 0.9)), self.sphere("ChromeBall", plain("ChromeBall", 0.55, 0.03, 1.0))
        self.sun = self.add("Sun", bpy.data.lights.new("Sun", "SUN"))
        self.sun.data.energy, self.sun.data.angle = 2 * math.pi, math.radians(1.5)
        self.lamp = self.add("Lamp", bpy.data.lights.new("Lamp", "AREA"))
        self.lamp_far = 1.6 * self.D
        self.lamp.data.shape, self.lamp.data.size = "DISK", 0.15 * self.D
        self.lamp.data.energy = 1.2 * math.pi ** 2 * self.lamp_far ** 2
        self.cam = self.add("Cam", bpy.data.cameras.new("Cam"))
        self.cam.data.lens, self.cam.data.sensor_width = LENS, SENSOR
        sc.camera = self.cam
        self.world()
        r, c = sc.render, sc.cycles
        r.engine = "CYCLES"
        r.resolution_x = r.resolution_y = res
        r.resolution_percentage, r.use_persistent_data = 100, True
        r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGB"
        c.device, c.max_bounces, c.sample_clamp_indirect, c.time_limit = "CPU", 5, 10, seconds
        c.denoiser, c.denoising_prefilter = "OPENIMAGEDENOISE", "FAST"
        self.samples = samples

    def add(self, name, data, mat=None):
        ob = bpy.data.objects.new(name, data)
        self.sc.collection.objects.link(ob)
        if mat:
            data.materials.append(mat)
        return ob

    def sphere(self, name, mat):
        n, m, r = 64, 32, self.ball / 2
        v = [(r * math.sin(math.pi * j / m) * math.cos(2 * math.pi * i / n), r * math.sin(math.pi * j / m) * math.sin(2 * math.pi * i / n),
              r * math.cos(math.pi * j / m)) for j in range(1, m) for i in range(n)] + [(0, 0, r), (0, 0, -r)]
        f = [(j * n + i, (j + 1) * n + i, (j + 1) * n + (i + 1) % n, j * n + (i + 1) % n) for j in range(m - 2) for i in range(n)]
        f += [(len(v) - 2, i, (i + 1) % n) for i in range(n)] + [(len(v) - 1, (m - 2) * n + (i + 1) % n, (m - 2) * n + i) for i in range(n)]
        me = bpy.data.meshes.new(name)
        me.from_pydata(v, [], f)
        me.shade_smooth()
        return self.add(name, me, mat)

    def world(self):
        w = self.sc.world = bpy.data.worlds.new("look_shots")
        w.use_nodes = True
        nt = w.node_tree
        nt.nodes.clear()
        N, L = nt.nodes.new, nt.links.new
        co, sep, up, k = N("ShaderNodeTexCoord"), N("ShaderNodeSeparateXYZ"), N("ShaderNodeMath"), N("ShaderNodeMath")
        self.sky, self.flat, self.wout = N("ShaderNodeBackground"), N("ShaderNodeBackground"), N("ShaderNodeOutputWorld")
        L(co.outputs["Generated"], sep.inputs[0])
        up.operation, k.operation = "MAXIMUM", "MULTIPLY_ADD"       # CIE overcast sky: L = Lz (1 + 2 sin el) / 3, floor receives 1
        up.inputs[1].default_value = 0.0
        L(sep.outputs["Z"], up.inputs[0])
        L(up.outputs[0], k.inputs[0])
        k.inputs[1].default_value, k.inputs[2].default_value = 9 / 7 * 2 / 3, 9 / 7 / 3
        L(k.outputs[0], self.sky.inputs["Color"])
        self.flat.inputs["Color"].default_value = (0.05, 0.08, 0.2, 1)
        self.wlink = L

    def view(self, name, macro, warnings):
        """Aim the camera, turn the light rig with it, place the balls."""
        turn = 180.0 if name == "back" else 0.0
        if name == "macro":
            point, normal, width = macro
            flat = math.hypot(normal.x, normal.y)
            turn = math.degrees(math.atan2(normal.x, -normal.y)) if flat > 0.2 else 0.0
            el = math.degrees(math.asin(max(-1, min(1, normal.z))))
            v = direction(turn - 25, max(5, min(65, el + 15)))
            far = width * LENS / SENSOR
            hit, where, _, _, ob, _ = self.sc.ray_cast(self.dg, point + normal * self.D * 1e-3, v, distance=far)
            if hit:
                warnings.append(f"macro: {ob.name} is between the camera and the point")
            self.cam.location = point + v * far
        self.turn = turn
        R = Matrix.Rotation(math.radians(turn), 3, "Z")
        r = self.ball / 2
        half = [abs(self.size.x) / 2, abs(self.size.y) / 2]
        for ob, a, b in ((self.chrome, 1.5, 1.6), (self.grey, 3.9, 2.9)):       # right of the asset, out of its shadow in the sun
            ob.location = Vector((self.centre.x, self.centre.y, self.lo.z + r)) + R @ Vector((half[0] + a * r, -half[1] - b * r, 0))
        s = direction(turn - 75, 12)
        self.sun.rotation_euler = s.to_track_quat("Z", "Y").to_euler()
        aim = macro[0] if name == "macro" else self.centre
        if name == "macro":
            p = 2 * normal.dot(v) * normal - v                                  # mirror direction: the highlight sits in the picture
        else:
            v, p = direction(turn - 35, 18), direction(turn + 35, -4)
        at = aim + p * self.lamp_far
        at.z = max(at.z, self.lo.z + 0.25 * self.D)
        self.lamp.location, self.lamp.rotation_euler = at, (at - aim).to_track_quat("Z", "Y").to_euler()
        if name == "macro" and self.sc.ray_cast(self.dg, aim + normal * self.D * 1e-3, (at - aim).normalized(), distance=(at - aim).length)[0]:
            warnings.append("macro: the lamp does not reach the point, judge the sun and overcast pictures")
        self.cam.rotation_euler = v.to_track_quat("Z", "Y").to_euler()
        self.balls = name != "macro"
        self.grey.visible_shadow = self.chrome.visible_shadow = False           # the balls must not shade the asset
        if self.balls:
            self.vl.update()
            pts = [Vector((x, y, z)) for x in (self.lo.x, self.hi.x) for y in (self.lo.y, self.hi.y) for z in (self.lo.z, self.hi.z)]
            pts += [o.location + Vector((x, y, z)) * r for o in (self.chrome, self.grey) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
            loc, _ = self.cam.camera_fit_coords(self.dg, [c for p in pts for c in p])
            self.cam.location = loc + v * self.D * 0.12
        far = (self.cam.location - self.centre).length
        self.cam.data.clip_start, self.cam.data.clip_end = min(far, (self.cam.location - aim).length) * 0.01, far + 80 * self.D
        self.vl.update()

    def shoot(self, mode, light, path):
        sc, lit = self.sc, mode in LIT
        self.floor.hide_render = not lit
        self.grey.hide_render = self.chrome.hide_render = not (lit and self.balls)
        self.sun.hide_render, self.lamp.hide_render = light != "sun", light != "lamp"
        self.wlink((self.sky if lit else self.flat).outputs[0], self.wout.inputs["Surface"])
        self.sky.inputs["Strength"].default_value = {"overcast": 1.0, "sun": 0.2, "lamp": 0.01}.get(light, 0.0)
        c, v = sc.cycles, sc.view_settings
        c.samples, c.use_denoising, c.use_adaptive_sampling = (self.samples, True, True) if lit else (16, False, False)
        v.view_transform = "Khronos PBR Neutral" if lit else "Standard" if mode == "basecolor" else "Raw"
        v.look, v.exposure, v.gamma = "None", 0.0, 1.0
        sc.render.filepath = path
        t = time.time()
        bpy.ops.render.render(write_still=True, scene=sc.name)
        return round(time.time() - t, 1)

    def grey_code(self, pic):
        """Mean picture value (0..1) in the middle of the grey ball."""
        u, w, _ = world_to_camera_view(self.sc, self.cam, self.grey.location)
        h = pic.shape[0]
        k = max(int(h * 0.006), 1)
        x, y = int(u * h), int((1 - w) * h)
        return round(float(pic[y - k:y + k + 1, x - k:x + k + 1, :3].mean()), 3)


def surface_point(stage, p):
    """Nearest point of the asset and its normal, world space."""
    best = None
    for o in stage.obs:
        e = o.evaluated_get(stage.dg)
        ok, co, no, _ = e.closest_point_on_mesh(e.matrix_world.inverted() @ p)
        if ok:
            q = e.matrix_world @ co
            if best is None or (q - p).length < best[0]:
                best = ((q - p).length, q, (e.matrix_world.to_3x3().inverted().transposed() @ no).normalized())
    if best is None:
        raise ValueError("macro: no surface found")
    return best


# ---------- run ----------
def run(src, out, textures=None, objects=None, modes=("beauty",), lights=LIGHTS, views=("front", "back"), macro=None, macro_mm=120.0,
        res=700, samples=64, seconds=25.0, **_):
    for got, legal, what in ((modes, MODES, "mode"), (lights, LIGHTS, "light"), (views, VIEWS, "view")):
        bad = [g for g in got if g not in legal]
        if bad or not got:
            raise ValueError(f"unknown {what} {bad}: use {' '.join(legal)}")
    if "macro" in views and macro is None:
        raise ValueError("view macro needs --macro X Y Z")
    if macro is not None and "macro" not in views:
        views = (*views, "macro")
    if "ao" in modes and not textures:
        raise ValueError("mode ao needs --textures: it is read from the MaskMap")
    lg.require_background("look_shots")
    prefix = os.path.abspath(textures) if textures else None
    out = os.path.abspath(out)
    os.makedirs(out, exist_ok=True)
    warnings = []
    obs, skipped = load_source(src, objects)
    st = Stage(obs, res, samples, seconds)
    result = {"ok": True, "size_mm": [round(v * 1000, 1) for v in st.size], "ball_mm": round(st.ball * 1000, 3), "skipped": skipped}
    point = None
    if "macro" in views:
        gap, q, n = surface_point(st, Vector(macro))
        if gap > 0.02 * st.D:
            warnings.append(f"macro: the point was {gap * 1000:.0f} mm off the surface, the nearest surface point is used")
        point = (q, n, macro_mm / 1000)
        result["macro"] = {"point": bx.r(q), "normal": bx.r(n, 3), "width_mm": macro_mm}
    own = textured(prefix, warnings) if prefix else None
    if "ao" in modes and AO_NODE not in own.node_tree.nodes:
        raise ValueError("mode ao needs a MaskMap")
    slots = []
    for o in obs:
        if not o.material_slots:
            o.data.materials.append(own or plain("look_shots_none", 0.5, 0.5))
            if not own:
                warnings.append(f"{o.name} has no material: shown as plain grey")
        if own and not o.data.uv_layers:
            warnings.append(f"{o.name} has no UV map: the textures cannot fit")
        slots += [(s, own or s.material or plain("look_shots_none", 0.5, 0.5)) for s in o.material_slots]
    stem = re.sub(r"[^\w-]+", "_", os.path.basename(prefix) if prefix else os.path.splitext(os.path.basename(src))[0])
    shots, tiles, labels = [], [], []
    thumb = min(res, 440)
    for mode in modes:
        made = {}
        for s, m in slots:
            if m.name not in made:
                made[m.name] = m if mode == "beauty" else variant(m, mode)
                if made[m.name] is None:
                    warnings.append(f"{mode}: material {m.name} has no Principled node and is shown as it is")
                    made[m.name] = m
            s.material = made[m.name]
        for light in (lights if mode in LIT else (None,)):
            for view in views:
                st.view(view, point, warnings)
                name = "_".join(x for x in (stem, mode, light, view) if x)
                path = os.path.join(out, name + ".png")
                shot = {"file": name + ".png", "mode": mode, "light": light, "view": view, "seconds": st.shoot(mode, light, path)}
                pic = px.load(path)[..., :3]
                if mode in LIT and st.balls:
                    shot["grey_ball"] = st.grey_code(pic)
                shots.append(shot)
                tiles.append(px.resize(pic, thumb, thumb) if thumb != res else pic)
                scale = f"{macro_mm:g} mm wide" if view == "macro" else f"ball {result['ball_mm']:g} mm" if mode in LIT else ""
                labels.append(" ".join(x for x in (mode, light, view, scale) if x))
    sheet = os.path.join(out, stem + "_sheet.png")
    px.save(sheet, px.sheet(tiles, len(views), labels, scale=2 if thumb >= 300 else 1))
    result.update(out=out, sheet=os.path.basename(sheet), shots=shots, warnings=list(dict.fromkeys(warnings)))
    return result


if __name__ == "__main__":
    ap = bx.parser(__doc__)
    ap.add_argument("--src", required=True, help=".blend, .fbx, .glb or .gltf")
    ap.add_argument("--out", required=True, help="folder for the pictures")
    ap.add_argument("--textures", help="path prefix, e.g. maps/T_Crate; default: the materials of the file")
    ap.add_argument("--objects", nargs="*", help="mesh names; default: all visible, without collision hulls and LOD1+")
    ap.add_argument("--modes", nargs="+", default=["beauty"], choices=MODES)
    ap.add_argument("--lights", nargs="+", default=list(LIGHTS), choices=LIGHTS, help="for beauty and clay")
    ap.add_argument("--views", nargs="+", default=["front", "back"], choices=VIEWS)
    ap.add_argument("--macro", nargs=3, type=float, metavar=("X", "Y", "Z"), help="point on the asset, metres, Blender world")
    ap.add_argument("--macro-mm", type=float, default=120.0, help="width of the macro picture")
    ap.add_argument("--res", type=int, default=700)
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--seconds", type=float, default=25.0, help="sampling time limit per picture")
    bx.cli(run, ap)
