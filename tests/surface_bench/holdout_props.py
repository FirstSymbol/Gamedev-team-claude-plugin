"""Props the bake tools were not tuned on. Each builder returns (low objects, high objects).

  organic   carved head-like blob: subdivided Suzanne with relief, low = collapse to about 700 triangles, all smooth
  crate     separate named pairs, un-applied scale and rotation, one mirrored (negative scale) copy, floating bolts
  scan      CC0 fire extinguisher (Poly Haven) as the high, low = collapse to about 1,500 triangles
"""
import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

ASSETS = os.environ["SURFACE_ASSETS"]                                     # folder with the downloaded CC0 props


def link(me, name):
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def shade(ob, deg):
    lim = math.radians(deg)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0.0) > lim)
        e.seam = not e.smooth
    bm.to_mesh(ob.data)
    bm.free()


def finish_low(ob, deg, margin=0.02):
    """Triangles, hard edges with seams, packed UVs: what a careful artist would hand over."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    shade(ob, deg)
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=margin, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    # smart project cuts by angle: every hard edge must also be an UV border -> cut the rest
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    uv = bm.loops.layers.uv.active
    bad = [e for e in bm.edges if not e.smooth and len(e.link_loops) == 2
           and (e.link_loops[0][uv].uv - e.link_loops[1].link_loop_next[uv].uv).length < 1e-6
           and (e.link_loops[0].link_loop_next[uv].uv - e.link_loops[1][uv].uv).length < 1e-6]
    for e in bad:
        e.smooth = True
    bm.to_mesh(ob.data)
    bm.free()


def evaluated(ob, name):
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    return link(me, name)


def organic():
    bpy.ops.mesh.primitive_monkey_add(size=0.3)
    ob = bpy.context.active_object
    ob.modifiers.new("s", "SUBSURF").levels = 4
    hi = evaluated(ob, "Head_high")
    bpy.data.objects.remove(ob)
    src = [(v.co.copy(), v.normal.copy()) for v in hi.data.vertices]     # reading a normal after writing a vertex recomputes the whole mesh
    out = []
    for co, n in src:
        p = co * 60
        out.extend(co + n * (0.0011 * noise.noise(p) + 0.0007 * noise.noise(p * 3.1) + 0.0016 * max(noise.noise(co * 25) - 0.25, 0)))
    hi.data.vertices.foreach_set("co", out)
    hi.data.update()
    for f in hi.data.polygons:
        f.use_smooth = True
    bpy.context.view_layer.objects.active = hi
    d = hi.modifiers.new("d", "DECIMATE")
    d.ratio = 700 / (2 * len(hi.data.polygons))
    lo = evaluated(hi, "Head_low")
    hi.modifiers.remove(d)
    finish_low(lo, 180)
    return [lo], [hi]


def _box(sx, sy, sz, bevel=0.0, seg=1):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((sx, sy, sz, 1)))
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=seg, profile=0.5, affect="EDGES")
    me = bpy.data.meshes.new("b")
    bm.to_mesh(me)
    bm.free()
    return me


def crate():
    lows, highs = [], []
    # body: unit box scaled by the object, not applied
    lo, hi = link(_box(1, 1, 1), "Crate_low"), link(_box(0.8, 0.5, 0.4, 0.014, 4), "Crate_high")
    lo.scale = (0.8, 0.5, 0.4)
    for o in (lo, hi):
        o.matrix_world = Matrix.Translation((1.2, -0.7, 0.4)) @ Matrix.Rotation(0.5, 4, "Z") @ Matrix.Diagonal(o.scale).to_4x4()
    # lid slightly larger, lies on the body with 2 mm gap
    ll, lh = link(_box(0.83, 0.53, 0.05, 0.006, 1), "Lid_low"), link(_box(0.83, 0.53, 0.05, 0.012, 5), "Lid_high")
    for o in (ll, lh):
        o.matrix_world = Matrix.Translation((1.2, -0.7, 0.4)) @ Matrix.Rotation(0.5, 4, "Z") @ Matrix.Translation((0, 0, 0.227))
    # bolts: floating heads on the lid, one object
    bm = bmesh.new()
    for x in (-0.36, -0.12, 0.12, 0.36):
        for y in (-0.22, 0.22):
            bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=0.016, matrix=Matrix.Translation((x, y, 0.026)) @ Matrix.Diagonal((1, 1, 0.45, 1)))
    me = bpy.data.meshes.new("bolts")
    bm.to_mesh(me)
    bm.free()
    bo = link(me, "Lid_high_bolts")
    bo.matrix_world = lh.matrix_world
    # two hinges: the second is a mirrored copy of the first (negative scale), own UV space on the low
    hl, hh = [], []
    for k, sx in enumerate((1, -1)):
        a, b = link(_box(0.10, 0.02, 0.12, 0.004, 1), f"Hinge{k}_low"), link(_box(0.10, 0.02, 0.12, 0.008, 4), f"Hinge{k}_high")
        for o in (a, b):
            o.matrix_world = lh.matrix_world @ Matrix.Translation((0.25 * sx, -0.2655, -0.09)) @ Matrix.Diagonal((sx, 1, 1, 1))
        hl.append(a)
        hh.append(b)
    lows, highs = [lo, ll] + hl, [hi, lh, bo] + hh
    for o in highs:
        shade(o, 40)
    for o in lows:
        finish_low(o, 40)
    # one atlas: pack the islands of all lows together
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    for o in lows:
        o.select_set(True)
    bpy.context.view_layer.objects.active = lows[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(margin=0.01, rotate_method="CARDINAL", shape_method="AABB")
    bpy.ops.object.mode_set(mode="OBJECT")
    return lows, highs


def scan():
    f = os.path.join(ASSETS, "models", "korean_fire_extinguisher_01")
    g = next(os.path.join(r, n) for r, _d, fs in os.walk(f) for n in fs if n.endswith(".gltf"))
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=g)
    new = [o for o in bpy.data.objects if o not in before]
    mesh = [o for o in new if o.type == "MESH"]
    highs = []
    for i, o in enumerate(mesh):
        me = o.data.copy()
        me.transform(o.matrix_world)
        me.materials.clear()
        h = link(me, f"Ext{i}_high")
        bm = bmesh.new()
        bm.from_mesh(h.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bm.to_mesh(h.data)
        bm.free()
        shade(h, 40)
        s = h.modifiers.new("s", "SUBSURF")
        s.levels = 1
        highs.append(h)
    for o in new:
        bpy.data.objects.remove(o)
    lows = []
    total = sum(len(h.data.polygons) for h in highs)
    for i, h in enumerate(highs):
        d = h.modifiers.new("d", "DECIMATE")
        h.modifiers["s"].show_viewport = False
        d.ratio = min(1.0, 1500 / (2 * total))
        lo = evaluated(h, f"Ext{i}_low")
        h.modifiers.remove(d)
        h.modifiers["s"].show_viewport = True
        finish_low(lo, 50, 0.01)
        lows.append(lo)
    if len(lows) > 1:
        bpy.ops.object.select_all(action="DESELECT")
        for o in lows:
            o.select_set(True)
        bpy.context.view_layer.objects.active = lows[0]
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.pack_islands(margin=0.01, rotate_method="CARDINAL", shape_method="AABB")
        bpy.ops.object.mode_set(mode="OBJECT")
    return lows, highs


PROPS = {"organic": organic, "crate": crate, "scan": scan}
