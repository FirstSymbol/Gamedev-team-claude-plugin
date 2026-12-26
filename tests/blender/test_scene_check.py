"""scene_check.py on a small scene with known faults. Run: blender -b --factory-startup --python-exit-code 1 -P tests/blender/test_scene_check.py"""
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
import scene_check  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bad = []


def check(name, ok, info=""):
    print("PASS" if ok else "FAIL", name, info)
    if not ok:
        bad.append(name)


def mat(name, *kinds, color=(0.3, 0.2, 0.1, 1), image=None, transmission=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = color
    b.inputs["Transmission Weight"].default_value = transmission
    last = None
    for k in kinds:
        n = nt.nodes.new(k)
        if k == "ShaderNodeTexImage":
            n.image = image
        if last:
            x = nt.nodes.new("ShaderNodeMixRGB")
            nt.links.new(last.outputs[0], x.inputs[1])
            nt.links.new(n.outputs[0], x.inputs[2])
            n = x
        last = n
    if last:
        nt.links.new(last.outputs[0], b.inputs["Base Color"])
    return m


def image(name, spread):
    im = bpy.data.images.new(name, 256, 256)
    v = 0.4 + np.random.default_rng(1).normal(0, 1, (16, 16)).repeat(16, 0).repeat(16, 1) * spread
    im.pixels.foreach_set(np.dstack([v, v, v, np.ones_like(v)]).astype(np.float32).ravel())
    return im


def cube(name, x, z, m, size=0.4, bevel=0.02, y=0.0):
    bpy.ops.mesh.primitive_cube_add(size=size, location=(x, y, z))
    o = bpy.context.object
    o.name = name
    if bevel:
        b = o.modifiers.new("B", "BEVEL")
        b.width, b.segments = bevel, 2
    if m:
        o.data.materials.append(m)
    return o


def shelf(name, z, m):
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0.4, z))
    o = bpy.context.object
    o.name, o.scale = name, (4.2, 1.4, 1)
    o.data.materials.append(m)


busy, calm = image("busy", 0.15), image("calm", 0.004)
cube("Untouched", -1.5, 0, None)
cube("Default", -0.9, 0, mat("Def", color=(0.8, 0.8, 0.8, 1)))
cube("Flat", -0.3, 0, mat("Flat"))
cube("Bracket.001", 0.3, 0, mat("Noise", "ShaderNodeTexNoise"))
cube("Bracket.002", 0.9, 0, bpy.data.materials["Noise"])
cube("Scanned", 1.5, 0, mat("Scan", "ShaderNodeTexImage", image=busy))
cube("Worn", -1.5, 0.8, mat("Worn", "ShaderNodeTexNoise", "ShaderNodeBevel"))
small = cube("Patch", -0.9, 0.8, mat("Calm", "ShaderNodeTexImage", image=calm))
for lp in small.data.uv_layers.active.data:
    lp.uv = lp.uv * 0.15
cube("Knife", -0.3, 0.8, bpy.data.materials["Scan"], bevel=0)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.2, location=(0.3, 0, 0.8))
bpy.context.object.name = "Bottle"
bpy.context.object.data.materials.append(bpy.data.materials["Scan"])
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.2, location=(0.9, 0, 0.8))
bpy.context.object.name = "Green bottle"
bpy.context.object.data.materials.append(mat("Glass", transmission=1.0))
cube("Behind glass", 0.9, 0.7, bpy.data.materials["Flat"], size=0.2, y=0.6)
cube("Behind wall", 1.74, -0.125, bpy.data.materials["Flat"], size=0.15, y=0.8)
cube("Tiny", 1.5, 0.605, bpy.data.materials["Flat"], size=0.01, bevel=0)
shelf("Shelf 1", -0.2, bpy.data.materials["Scan"])
shelf("Shelf 2", 0.6, bpy.data.materials["Scan"])
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
sc.collection.objects.link(cam)
cam.location, cam.rotation_euler = (0, -5, 0.4), (np.pi / 2, 0, 0)
sc.camera = cam
sc.render.resolution_x, sc.render.resolution_y = 1000, 600
bpy.context.view_layer.update()
before = {o.name: len(o.data.vertices) for o in sc.objects if o.type == "MESH"}
r = scene_check.run()
why = {n: set(x["why"]) for x in r["fail"] + r["warn"] for n in x["names"]}
want = {"Untouched": "no_material", "Default": "no_material", "Flat": "flat_colour", "Bracket.001": "box", "Bracket.002": "box", "Patch": "bare_patch", "Knife": "hard_edge", "Bottle": "opaque_glass", "Behind glass": "flat_colour"}
for n, c in want.items():
    check(f"{n}: {c}", c in why.get(n, ()), why.get(n))
for n in ("Scanned", "Worn", "Green bottle", "Behind wall", "Tiny"):
    check(f"{n}: no finding", n not in why, why.get(n))
check("same things are one line", any(set(x["names"]) == {"Bracket.001", "Bracket.002"} for x in r["fail"]))
check("counts", r["verdict"] == "FAIL" and r["hidden"] == 1 and r["too_small"] == 1, (r["verdict"], r["hidden"], r["too_small"]))
check("every code has a fix", {c for x in r["fail"] + r["warn"] for c in x["why"]} == set(r["fix"]))
check("scene unchanged", before == {o.name: len(o.data.vertices) for o in sc.objects if o.type == "MESH"})

# second scene: things in the air, curves with corners, scans that end on a ruler line
for o in list(sc.objects):
    if o is not cam:
        bpy.data.objects.remove(o)
scan = bpy.data.materials["Scan"]
shelf("Ground", -0.2, scan)


def rough_scan(name, tilt):
    """Scan with relief: its normal map leans `tilt` degrees in random directions."""
    m = mat(name, "ShaderNodeTexImage", image=busy)
    a = np.random.default_rng(5).uniform(0, 2 * np.pi, (32, 32)).repeat(8, 0).repeat(8, 1)
    t = np.radians(tilt)
    im = bpy.data.images.new(name + "_n", 256, 256)
    im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set((np.dstack([np.sin(t) * np.cos(a), np.sin(t) * np.sin(a), np.full_like(a, np.cos(t)), np.ones_like(a)]) * 0.5 + 0.5).astype(np.float32).ravel())
    nt = m.node_tree
    n, nm = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeNormalMap")
    n.image = im
    nt.links.new(n.outputs[0], nm.inputs["Color"])
    nt.links.new(nm.outputs[0], next(q for q in nt.nodes if q.type == "BSDF_PRINCIPLED").inputs["Normal"])
    return m


def drum(name, x, segments, z=0.0):
    bpy.ops.mesh.primitive_cylinder_add(radius=0.2, depth=0.4, vertices=segments, location=(x, 0, z), rotation=(np.pi / 2, 0, 0))
    o = bpy.context.object
    o.name = name
    o.data.materials.append(scan)
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    o.data.set_sharp_from_angle(angle=np.radians(50))
    return o


def wall(name, x, m, h=0.7):
    bpy.ops.mesh.primitive_plane_add(size=1, location=(x, 0.3, -0.2 + h / 2), rotation=(np.pi / 2, 0, 0))
    o = bpy.context.object
    o.name, o.scale = name, (0.4, h, 1)
    o.data.materials.append(m)
    return o


plaster, floorish = rough_scan("Plaster", 25), rough_scan("Smooth concrete", 5)
cube("Floater", -1.6, 0.35, scan, size=0.2)
cube("On the ground", -1.6, -0.1, scan, size=0.2)
cube("On the box", -1.6, 0.05, scan, size=0.1)
drum("Drum 8", -1.1, 8)
drum("Drum 96", -0.6, 96)
drum("Hex nut", -0.1, 6).data.polygons.foreach_set("use_smooth", [False] * 8)
wall("Plaster sheet", 0.5, plaster)
wall("Concrete sheet", 1.0, floorish)
framed = wall("Plaster in a frame", 1.6, plaster)
for dx, dz, sx, sz in ((-0.2, 0.35, 0.03, 0.76), (0.2, 0.35, 0.03, 0.76), (0, 0.7, 0.43, 0.03)):
    f = cube(f"Frame{dx}{dz}", 1.6 + dx, -0.2 + dz, scan, size=1, bevel=0, y=0.29)
    f.scale = (sx, 0.05, sz)
sc.render.resolution_x, sc.render.resolution_y = 1600, 960
bpy.context.view_layer.update()
r = scene_check.run()
why = {n: set(x["why"]) for x in r["fail"] + r["warn"] for n in x["names"]}
for n, c in {"Floater": "floating", "Drum 8": "angular", "Plaster sheet": "scan_edge"}.items():
    check(f"{n}: {c}", c in why.get(n, ()), why.get(n))
for n, c in (("On the ground", "floating"), ("On the box", "floating"), ("Ground", "floating"), ("Drum 96", "angular"), ("Hex nut", "angular"), ("Concrete sheet", "scan_edge"), ("Plaster in a frame", "scan_edge")):
    check(f"{n}: not {c}", c not in why.get(n, ()), why.get(n))
check("new codes have a fix", {c for x in r["fail"] + r["warn"] for c in x["why"]} == set(r["fix"]))
busy.source = "FILE"                                                      # a picture whose file is gone
busy.filepath = "//gone.png"
busy.reload()
lost = scene_check.run()
check("a lost picture is reported", any("no_material" in x["why"] and "Drum 96" in x["names"] for x in lost["fail"]), [x["why"] for x in lost["fail"]][:3])

sc.camera = None
try:
    scene_check.run()
    check("no camera is refused", False)
except ValueError:
    check("no camera is refused", True)
print("RESULT:", "FAIL " + ", ".join(bad) if bad else "ALL PASS")
sys.exit(1 if bad else 0)
