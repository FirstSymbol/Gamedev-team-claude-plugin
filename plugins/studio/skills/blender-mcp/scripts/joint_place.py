"""Propose the main joints of a bare humanoid mesh (hips to ankles, shoulders to wrists, neck, head), with hinge axes and a small pre-bend.

Needs an upright body in T-pose or A-pose, arms and legs apart, facing --front. Writes joints.json and, on request, a new armature
"<name>" whose shin and forearm bend about local X. No fingers, no spine chain: place those by hand. The mesh is not changed.
Usage:
  blender -b body.blend --python-exit-code 1 -P joint_place.py -- --meshes Body [--front=-Y] [--out joints.json] [--png xray.png]
      [--armature RIG_Body --save rigged.blend]
  MCP: import joint_place; print(joint_place.run(meshes=["Body"]))
Result: joints {name: world point}, hinges {name: world axis}, side_gap_mm (left against right before they were averaged),
doubt (joints to check first), height_mm.
"""
import json
import os
import sys

import numpy as np

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as bx  # noqa: E402
import _joints as jt  # noqa: E402
from joint_check import DIRS, mesh_arrays  # noqa: E402

PRE_BEND = 2.0      # degrees, for limbs that are straighter than this
CHAIN = [("thigh", "hip", "knee", None), ("shin", "knee", "ankle", "thigh"), ("foot", "ankle", "ball", "shin"), ("toe", "ball", "toe", "foot"),
         ("upper_arm", "shoulder", "elbow", None), ("forearm", "elbow", "wrist", "upper_arm"), ("hand", "wrist", None, "forearm")]


def pre_bend(J, front):
    """Move knees forward and elbows back until the limb has a clear bend plane."""
    front = np.array(front, float)
    for b, a, e, d in (("knee", "hip", "ankle", front), ("elbow", "shoulder", "wrist", -front)):
        for s in (".L", ".R"):
            A, P, E = J[a + s], J[b + s], J[e + s]
            deg, _, off = jt.bend_at(A, P, E)
            if deg < PRE_BEND or off @ d < 0:
                w = jt.unit(E - A)
                q = jt.unit(d - w * (d @ w))
                J[b + s] = P - off + q * np.linalg.norm(E - A) / 2 * np.tan(np.radians(PRE_BEND / 2))
    return J


def build(name, J, H, up, front, size):
    """New armature: root, torso, neck, head and the limbs, hinges on local X, right side rolled as the mirror of the left."""
    data = bpy.data.armatures.new(name)
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    active, chosen = bpy.context.view_layer.objects.active, list(bpy.context.selected_objects)
    bx.select_only([ob])
    bpy.ops.object.mode_set(mode="EDIT")
    up, front = np.array(up, float), np.array(front, float)
    eb = data.edit_bones

    def bone(n, a, b, parent, z=None):
        e = eb.new(n)
        e.head, e.tail = Vector(a), Vector(b)
        if z is not None:
            e.align_roll(Vector(z))
        if parent:
            e.parent = eb[parent]
            e.use_connect = bool((eb[parent].tail - e.head).length < 1e-5 * size)
        return e
    mid = (J["hip.L"] + J["hip.R"]) / 2
    bone("hips", mid, mid + (J["neck"] - mid) * 0.3, None, front)
    bone("chest", mid + (J["neck"] - mid) * 0.3, J["neck"], "hips", front)
    bone("neck", J["neck"], J["head"], "chest", front)
    bone("head", J["head"], J["head"] + up * 0.08 * size, "neck", front)
    for s in "LR":
        for n, a, b, parent in CHAIN:
            p = J[f"{a}.{s}"]
            q = J[f"{b}.{s}"] if b else p + jt.unit(p - J[f"elbow.{s}"]) * 0.06 * size
            y = jt.unit(q - p)
            hinge = H[f"knee.{s}"] if n in ("thigh", "shin", "foot", "toe") else H[f"elbow.{s}"]
            z = np.cross(jt.unit(hinge - y * (hinge @ y)), y)
            bone(f"{n}.{s}", p, q, f"{parent}.{s}" if parent else "hips" if n == "thigh" else "chest", z)
    bpy.ops.object.mode_set(mode="OBJECT")
    bx.select_only(chosen, active)
    return ob


def run(meshes=None, front="-Y", up="Z", out=None, png=None, armature=None, **_):
    bx.object_mode()
    obs = bx.objects(meshes)
    if not obs:
        raise ValueError("no mesh: pass --meshes")
    if armature and armature in bpy.data.objects:
        raise ValueError(f"an object named {armature} exists already: choose another name")
    V, F = mesh_arrays(obs, bpy.context.evaluated_depsgraph_get())
    u, f = DIRS[up.upper()], DIRS[front.upper()]
    J, H, info = jt.propose(V, F, u, f)
    J = pre_bend(J, f)
    for s in ".L", ".R":                                              # a clear bend plane decides, else the axis from the body shape stays
        for b, (a, e) in (("knee", ("hip", "ankle")), ("elbow", ("shoulder", "wrist"))):
            deg, n, _ = jt.bend_at(J[a + s], J[b + s], J[e + s])
            if deg > 8:
                H[b + s] = n
    unit_mm = 1000.0 * (bpy.context.scene.unit_settings.scale_length or 1.0)
    h = info["height"]
    gap = {j: round(g * h * unit_mm, 1) for j, g in info["side_gap"].items()}
    doubt = [f"{j}: left and right were found {gap[j]} mm apart" for j, g in info["side_gap"].items() if g > 0.02]
    if info["mirror"] < 0.6:
        doubt.append(f"only {info['mirror']:.0%} of the mesh is mirror-symmetric: remove props, check the pose")
    r = dict(ok=True, joints={k: [float(f"{q:.6g}") for q in p] for k, p in J.items()}, hinges={k: [round(float(q), 4) for q in p] for k, p in H.items()},
             side_gap_mm=gap, doubt=doubt, height_mm=round(h * unit_mm, 1), meshes=[o.name for o in obs])
    if armature:
        r["armature"] = build(armature, J, H, u, f, h).name
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf8") as fh:
            json.dump(r, fh, indent=1)
    if png:
        r["png"] = jt.picture(V, F, J, png, u, f, jt.BONES)
    return r


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--meshes", nargs="*", default=None, help="the bare body (default: selected, else visible meshes)")
    p.add_argument("--front", default="-Y", choices=list(DIRS), help="world direction the character faces (write --front=-Y)")
    p.add_argument("--up", default="Z", choices=list(DIRS))
    p.add_argument("--out", default=None, help="json file for the result")
    p.add_argument("--png", default=None, help="X-ray sheet with the proposed joints")
    p.add_argument("--armature", default=None, help="also build a new armature with this name")
    p.add_argument("--save", default=None, help="save the .blend here (headless copies only)")
    bx.cli(run, p)
