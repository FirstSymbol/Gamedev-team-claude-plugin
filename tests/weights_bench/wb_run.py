"""Run one weighting method over bench cases inside Blender and save the weights: DIR/<tag>/<case>.npz. Grade them with wb_table.py.

Methods: bind_mesh (bone heat, today's way), skin_weights (the new tool).
Usage: blender -b --factory-startup -P wb_run.py -- --cases DIR --out DIR --method NAME [--tag NAME] [--set dev|holdout|all]
       [--only CASE ...] [--resume] [--opt key=value ...]     options go to the tool, values are parsed as JSON when possible
Every case starts from its own .blend. A crash, an exception or ok:false is a failure and is stored as "no weights".
A method can kill Blender itself: start again with --resume, the case that was running is then stored as a failure and not repeated.
"""
import argparse
import json
import os
import sys
import time
import traceback

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts")))


def read_weights(ob):
    names = [g.name for g in ob.vertex_groups]
    W = np.zeros((len(ob.data.vertices), len(names)), np.float32)
    for v in ob.data.vertices:
        for g in v.groups:
            W[v.index, g.group] = g.weight
    return W, names


def run_method(method, opt):
    ob = bpy.data.objects["Body"]
    if method == "bind_mesh":
        import bind_mesh
        return bind_mesh.run(armature="Rig", meshes=["Body"], **opt), ob
    if method == "skin_weights":
        import skin_weights
        return skin_weights.run(armature="Rig", meshes=["Body"], **opt), ob
    raise SystemExit(f"unknown method {method}")


def store(path, W, names, secs, fail, facts):
    np.savez_compressed(path, W=W.astype(np.float32), names=np.array(names), secs=secs, fail=fail or "", facts=json.dumps(facts, default=str))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cases", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--method", required=True, choices=["bind_mesh", "skin_weights"])
    ap.add_argument("--tag", default=None, help="folder name under --out (default: the method)")
    ap.add_argument("--set", default="dev", choices=["all", "dev", "holdout"])
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--opt", nargs="*", default=[])
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    opt = {}
    for kv in a.opt:
        k, v = kv.split("=", 1)
        try:
            opt[k] = json.loads(v)
        except ValueError:
            opt[k] = v
    out = os.path.join(os.path.abspath(a.out), a.tag or a.method)
    os.makedirs(out, exist_ok=True)
    done, bad = 0, []
    for name in sorted(os.listdir(a.cases)):
        d = os.path.join(os.path.abspath(a.cases), name)
        if not os.path.isfile(os.path.join(d, "case.json")) or (a.only and name not in a.only):
            continue
        with open(os.path.join(d, "case.json"), encoding="utf-8") as f:
            info = json.load(f)
        if a.set != "all" and info["set"] != a.set and not a.only:
            continue
        path, mark = os.path.join(out, name + ".npz"), os.path.join(out, name + ".running")
        none = np.zeros((info["verts"], 1)), ["none"]
        if a.resume and os.path.isfile(mark):
            store(path, *none, 0.0, "Blender itself crashed", None)
            os.remove(mark)
            bad.append(name)
            print("DEAD", name, "Blender crashed on this case in the run before")
            continue
        if a.resume and os.path.isfile(path):
            continue
        with open(mark, "w") as f:
            f.write("running")
        bpy.ops.wm.open_mainfile(filepath=os.path.join(d, "case.blend"), load_ui=False, use_scripts=False)
        fail, facts = None, None
        t0 = time.time()
        try:
            facts, ob = run_method(a.method, opt)
            secs = time.time() - t0
            W, names = read_weights(ob)
            if not W.size:
                (W, names), fail = none, "no vertex groups written"
            if not facts.get("ok", True):
                fail = str(facts.get("error") or facts.get("warnings"))[:300]
        except Exception as e:
            traceback.print_exc()
            secs, fail = time.time() - t0, f"{type(e).__name__}: {e}"[:300]
            W, names = none
        store(path, W, names, secs, fail, facts)
        os.remove(mark)
        done += 1
        if fail:
            bad.append(name)
        print("DONE", name, f"{secs:.1f} s", ("FAILED " + fail) if fail else "", flush=True)
    if not done and not bad and not a.resume:
        raise SystemExit("no cases matched")
    print(f"{done} cases run, {len(bad)} failures {bad}")


main()
