"""Sanity test of the grader. Usage:
blender -b --factory-startup --python-exit-code 1 --python selftest.py -- [--cases vase ...]
Fails (exit 1) unless ref-vs-ref >= 0.98 and bbox-cube / bbox-ellipsoid < 0.6 for every case.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
import artbench_lib as L


def proxy(kind, ref):
    bm = bmesh.new()
    if kind == "cube":
        bmesh.ops.create_cube(bm, size=1.0)
    else:
        bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=0.5)
    ob = L.obj_from_bm(bm, "Proxy_" + kind)
    ob.scale = tuple(float(x) for x in ref.size)
    ob.location = tuple(float(x) for x in ref.center)
    bpy.context.view_layer.update()
    g = L.extract([ob])
    bpy.data.objects.remove(ob, do_unlink=True)
    return g


def main():
    args = L.script_args()
    names = args[args.index("--cases") + 1:] if "--cases" in args else L.case_names()
    failed = False
    print(f"{'case':10s} {'ref-vs-ref':>10s} {'bbox-cube':>10s} {'ellipsoid':>10s}")
    for name in names:
        case = L.load_case(name)
        case["name"] = name
        ob = L.build_reference(name)
        ref = L.prepare_ref(L.extract([ob]))
        s_self = L.grade_geo(ref, ref, case)["total"]
        s_cube = L.grade_geo(ref, proxy("cube", ref), case)["total"]
        s_sph = L.grade_geo(ref, proxy("sphere", ref), case)["total"]
        ok = s_self >= 0.98 and s_cube < 0.6 and s_sph < 0.6
        failed |= not ok
        print(f"{name:10s} {s_self:10.3f} {s_cube:10.3f} {s_sph:10.3f}  {'OK' if ok else 'FAIL'}")
    print("SELFTEST " + ("FAILED" if failed else "PASSED"))
    sys.exit(1 if failed else 0)


main()
