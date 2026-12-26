"""Joint bench, Blender side: today's way without joint_place on many truth bodies in one Blender start; writes DIR/<body>.json for grade.py.

rigify_build.py --add human|basic_human --fit MESH, on a mesh that is already upright, facing -Y, feet at 0. joint_place is measured by measure.py.
Usage: blender -b --factory-startup -P cases.py -- --truth DIR --results DIR --names a b ... [--metarig human]
"""
import argparse
import json
import os
import sys
import time
import traceback

import bpy
import numpy as np
from mathutils import Matrix

SCR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts")
sys.path.insert(0, os.path.abspath(SCR))
FINGERS = {"thumb": "thumb.0{k}.{s}", "index": "f_index.0{k}.{s}", "middle": "f_middle.0{k}.{s}", "ring": "f_ring.0{k}.{s}", "pinky": "f_pinky.0{k}.{s}"}
LIMB = {"hip": "thigh", "knee": "shin", "ankle": "foot", "ball": "toe", "clavicle": "shoulder", "shoulder": "upper_arm", "elbow": "forearm", "wrist": "hand"}


def wipe():
    bpy.data.batch_remove(list(bpy.data.objects))
    for c in (bpy.data.meshes, bpy.data.armatures, bpy.data.collections):
        bpy.data.batch_remove([d for d in c if not d.users or c is bpy.data.collections])


def mesh_object(name, V, F):
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.tolist(), [], F.tolist())
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def baseline(truth, name, metarig):
    import rigify_build
    m = json.load(open(os.path.join(truth, name + ".json")))
    z = np.load(os.path.join(truth, name + ".npz"))
    R = np.stack([m["left"], -np.array(m["front"]), m["up"]])           # world -> left +X, front -Y, up +Z
    V = z["V"] @ R.T
    c = np.array([(V[:, 0].min() + V[:, 0].max()) / 2, (V[:, 1].min() + V[:, 1].max()) / 2, V[:, 2].min()])
    k = 1.75 / np.ptp(V[:, 2])                                           # a sane size: the add-on works in metres
    ob = mesh_object("Body", (V - c) * k, z["F"])
    t = time.time()
    r = rigify_build.run(add=metarig, fit=ob.name)
    sec = time.time() - t
    meta = bpy.data.objects[r["metarig"]]
    M = np.array(meta.matrix_world)
    B = meta.data.bones

    def pt(b, end="head_local"):
        return (((M @ np.append(np.array(getattr(B[b], end)), 1))[:3] / k + c) @ R).tolist()
    J = {f"{j}.{s}": pt(f"{b}.{s}") for j, b in LIMB.items() for s in "LR"}
    J.update({f"toe.{s}": pt(f"toe.{s}", "tail_local") for s in "LR"})
    J.update(pelvis=pt("spine"), neck=pt("spine.004"), head=pt("spine.006"))
    if metarig == "human":
        J.update({f"{f}{i}.{s}": pt(p.format(k=i, s=s)) for f, p in FINGERS.items() for i in (1, 2, 3) for s in "LR"})
    H = {f"{h}.{s}": (R.T @ (M[:3, :3] @ np.array(B[f"{b}.{s}"].matrix_local)[:3, 0])).tolist() for h, b in (("knee", "shin"), ("elbow", "forearm")) for s in "LR"}
    return dict(joints=J, hinges=H, seconds=round(sec, 2))


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--truth", required=True)
    p.add_argument("--results", required=True)
    p.add_argument("--names", nargs="+", required=True)
    p.add_argument("--metarig", default="human")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
    os.makedirs(a.results, exist_ok=True)
    for n in a.names:
        if not os.path.isfile(os.path.join(a.truth, n + ".npz")):
            print("SKIP", n, "no truth")
            continue
        wipe()
        try:
            r = baseline(a.truth, n, a.metarig)
        except Exception as e:
            traceback.print_exc()
            r = dict(joints={}, error=f"{type(e).__name__}: {e}"[:300])
        json.dump(r, open(os.path.join(a.results, n + ".json"), "w"), default=lambda o: np.asarray(o).tolist())
        print("CASE", n, r.get("seconds"), r.get("error", "ok"), flush=True)


if __name__ == "__main__":
    main()
