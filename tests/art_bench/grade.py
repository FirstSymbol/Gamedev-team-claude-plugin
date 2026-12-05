"""Grade a candidate .blend against the hidden reference.

Usage: blender -b --factory-startup --python grade.py -- --case vase --candidate path.blend
           [--ref out/refs/vase.blend] [--out score.json]
Candidate = object named `Candidate`, else all mesh objects joined. Prints and writes score.json.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import artbench_lib as L


def arg(args, key, default=None):
    return args[args.index(key) + 1] if key in args else default


def main():
    args = L.script_args()
    name = arg(args, "--case")
    cand_path = arg(args, "--candidate")
    ref_path = arg(args, "--ref", os.path.join(L.OUT_DIR, "refs", name + ".blend"))
    out = arg(args, "--out", os.path.join(os.path.dirname(cand_path), "score.json"))
    case = L.load_case(name)
    case["name"] = name

    bpy.ops.wm.open_mainfile(filepath=ref_path)
    ref = L.prepare_ref(L.extract(L.mesh_objects()))
    try:
        bpy.ops.wm.open_mainfile(filepath=cand_path)
        objs, how = L.pick_candidate()
        if not objs:
            result = {"case": name, "total": 0.0, "error": "no mesh objects in candidate"}
        else:
            cand = L.extract(objs)
            result = L.grade_geo(ref, cand, case)
            result["candidate_selection"] = how
    except Exception as e:  # unreadable/corrupt candidate scores 0, never crashes the bench
        result = {"case": name, "total": 0.0, "error": f"{type(e).__name__}: {e}"}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print("SCORE_JSON " + json.dumps(result))


main()
