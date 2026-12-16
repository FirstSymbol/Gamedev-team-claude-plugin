"""Minimal plan-driven builder: model_plan/2 -> Blender mesh objects (box / slab / cylinder / lathe), one object per part instance.

Why: the loop plan -> build -> verify needs a build step that is *exactly* the plan, so every verify finding is a plan/measure error or a
real modelling gap, not builder noise.  Boxes get a chamfer (plan bevel_mm), lathes are spun from profile_mm (r, z) stations with n segments.
Other prims (cone, sphere, sweep, freeform) are not built: they are listed in the result "skipped" - build those by hand / polymodel.py.
Units: plan mm -> Blender metres; origin = base centre; objects named after the expanded plan id (post_1 ...); a lathe body is named 'Candidate'
when it is the only part (art_bench grade.py convention).
Usage (headless):
  blender -b --factory-startup -P plan_build.py -- --plan plan.json --out model.blend [--drop handle_bar] [--tweak post:z=-30] [--segments 48]
  --drop PART        leave out every instance of the part (injected 'missing part' error for tests / demos)
  --tweak PART:AXIS=mm  change a box size on x|y|z (box: that edge, keeps the base z when AXIS is z: injected 'too short' error)
  python (inside Blender): import plan_build; plan_build.build(plan_dict, drop=[..], tweak={"post": ("z", -30)})
  live Blender: build(..., clear=False) only adds objects (clear=True and the CLI are refused there by _live_guard).
"""
import argparse
import json
import math
import os
import sys

import bpy
import bmesh

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import plan as planlib  # noqa: E402
import _live_guard as lg  # noqa: E402

MM = 0.001


def _obj(name, bm, loc):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = tuple(v * MM for v in loc)
    mat = bpy.data.materials.get("PLAN_mat") or bpy.data.materials.new("PLAN_mat")
    ob.data.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = False
    return ob


def box(name, size, loc, bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=[s * MM for s in size], verts=bm.verts)
    if bevel and bevel * MM < 0.45 * min(size) * MM:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel * MM, segments=1, affect="EDGES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _obj(name, bm, loc)


def lathe(name, profile, loc, h, segs=48, smooth=True):
    """profile = [(r_mm, z_mm)] bottom -> top, z from 0 (base); object origin at loc (z = h/2 for a centred bbox), mesh local z from -h/2."""
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        zz = (z - h / 2) * MM
        if r < 1e-6:
            rings.append(bm.verts.new((0, 0, zz)))
        else:
            rings.append([bm.verts.new((r * MM * math.cos(2 * math.pi * k / segs), r * MM * math.sin(2 * math.pi * k / segs), zz)) for k in range(segs)])
    # closed caps: bottom / top fan when the end radius > 0
    def ring(i):
        return rings[i] if isinstance(rings[i], list) else None
    for i in range(len(rings) - 1):
        a, b = rings[i], rings[i + 1]
        for k in range(segs):
            k2 = (k + 1) % segs
            if isinstance(a, list) and isinstance(b, list):
                bm.faces.new((a[k], a[k2], b[k2], b[k]))
            elif isinstance(a, list):
                bm.faces.new((a[k], a[k2], b))
            elif isinstance(b, list):
                bm.faces.new((a, b[k2], b[k]))
    for idx, flip in ((0, True), (len(rings) - 1, False)):
        r = rings[idx]
        if isinstance(r, list):
            c = bm.verts.new((0, 0, r[0].co.z))
            for k in range(segs):
                k2 = (k + 1) % segs
                bm.faces.new((c, r[k2], r[k]) if flip else (c, r[k], r[k2]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = _obj(name, bm, loc)
    if smooth:
        for p in ob.data.polygons:
            p.use_smooth = True
    return ob


def shell_profile(profile, wall, floor_z):
    """Hollow (open-top) lathe: outer stations bottom->top, lip inward by `wall`, inner wall = outer offset by `wall` down to floor_z, then the floor centre."""
    top = profile[-1]
    out = [tuple(p) for p in profile]
    out.append((max(top[0] - wall, 0.5), top[1]))
    inner = [(max(r - wall, 0.5), z) for r, z in profile if z > floor_z and z < top[1]]
    out += sorted(inner, key=lambda q: -q[1])
    z0 = max(floor_z, 0.0)
    # radius of the inner wall at the floor: interpolate outer profile at z0
    r0 = next((profile[i][0] + (profile[i + 1][0] - profile[i][0]) * (z0 - profile[i][1]) / max(profile[i + 1][1] - profile[i][1], 1e-9)
               for i in range(len(profile) - 1) if profile[i][1] <= z0 <= profile[i + 1][1]), profile[0][0])
    out.append((max(r0 - wall, 0.5), z0))
    out.append((0.0, z0))
    return out


def build(plan, drop=(), tweak=None, segments=None, clear=None):
    """Build every supported part instance; returns {"objects":[names], "skipped":[ids], "tris":int}.
    clear (default: True headless, False live) removes EVERY object first, so it is refused in the live Blender."""
    if clear is None:
        clear = lg.is_background()
    if clear:
        lg.require_background("plan_build.build(clear=True) (deletes every object)")
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    tweak = tweak or {}
    made, skipped = [], []
    parts = [p for p in plan["parts"] if p["id"] not in drop]
    for pid, p, c in [i for q in parts for i in planlib.expand(q)]:
        t = p.get("prim")
        e = planlib.extent(p)
        if t in ("box", "slab"):
            size = list(p["size_mm"])
            loc = list(c if c is not None else [0, 0, size[2] / 2])
            if p["id"] in tweak:
                ax, d = tweak[p["id"]]
                k = "xyz".index(ax)
                size[k] += d
                if ax == "z":
                    loc[2] -= d / 2  # keep the base, shorten the top
            made.append(box(pid, size, loc, p.get("bevel_mm", 0.0)).name)
        elif t == "lathe" and p.get("profile_mm"):
            h = p["h_mm"]
            loc = list(c if c is not None else [0, 0, h / 2])
            name = "Candidate" if len(parts) == 1 else pid
            prof = p["profile_mm"]
            im = p.get("inner_mm")
            if im and im.get("outer_profile_mm"):  # section view: the fine outer cut edge replaces the 10 mm front stations
                prof = [tuple(q) for q in im["outer_profile_mm"]]
            if im and im.get("profile_mm"):  # measured inner profile [[r, z]..] centre/floor -> mouth: outer stations, then the mouth ring, wall and floor down to the axis
                prof = [tuple(q) for q in prof] + [tuple(q) for q in reversed(im["profile_mm"])]
            elif im:  # {"wall_mm": t, "floor_z_mm": z}: constant-wall open-top shell
                prof = shell_profile(prof, im["wall_mm"], im["floor_z_mm"])
            made.append(lathe(name, prof, loc, h, segments or p.get("segments", 48)).name)
        elif t == "cylinder":
            h, r = p["h_mm"], p["r_mm"]
            made.append(lathe(pid, [(0, 0), (r, 0), (r, h), (0, h)], list(c or [0, 0, h / 2]), h, segments or 32, smooth=False).name)
        else:
            skipped.append(pid)
    tris = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")  # polygons (quads count 1): rough
    return {"objects": made, "skipped": skipped, "polys": tris}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--drop", action="append", default=[])
    ap.add_argument("--tweak", action="append", default=[])
    ap.add_argument("--segments", type=int)
    n = ap.parse_args(argv)
    lg.require_background("plan_build.py CLI (clears the scene and saves it)")
    with open(n.plan, encoding="utf-8") as f:
        plan = json.load(f)
    tw = {}
    for t in n.tweak:
        pid, rest = t.split(":", 1)
        ax, d = rest.split("=", 1)
        tw[pid] = (ax, float(d))
    r = build(plan, n.drop, tw, n.segments)
    lg.save_copy(n.out)
    print("@@JSON@@" + json.dumps(r))


if __name__ == "__main__":
    main()
