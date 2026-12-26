"""Bake every clip of the bench assets into plain pose tracks and save a constraint-free copy of each rig.

Runs in Blender. For each asset of cases.json that is present it writes to --out:
  <asset>.blend          the rig without constraints, drivers and actions, with its skinned and bone-parented meshes
  <asset>__<clip>.npz    armature-space matrices per frame (constraints and IK included), rest pose, parents, fps, roles
Usage:
  blender -b --factory-startup --python-exit-code 1 -P prep_assets.py -- --assets DIR [DIR ...] --out DIR [--only qhuman oga]
"""
import argparse
import json
import os
import sys
import time

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def find(roots, rel):
    for r in roots:
        p = os.path.join(r, rel)
        if os.path.isfile(p):
            return p
    return None


def wipe():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_action(rig, act):
    ad = rig.animation_data_create()
    ad.use_nla = False
    ad.action = act
    if ad.action_slot is None:
        ad.action_slot = next(iter(ad.action_suitable_slots), None)


def bake(rig, frames):
    """Armature-space pose matrices of all bones at `frames` (floats)."""
    sc = bpy.context.scene
    n = len(rig.pose.bones)
    out = np.zeros((len(frames), n, 16), np.float32)
    for k, f in enumerate(frames):
        i = int(np.floor(f + 1e-6))
        sc.frame_set(i, subframe=float(min(max(f - i, 0.0), 0.99999)))
        re = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        buf = np.zeros(n * 16, np.float32)
        re.pose.bones.foreach_get("matrix", buf)
        out[k] = buf.reshape(n, 16)
    return out.reshape(len(frames), n, 4, 4).transpose(0, 1, 3, 2)  # Blender stores columns first


def key_step(act):
    """Spacing of dense keys in frames (0.8 for 30 fps keys in a 24 fps file), else 1."""
    best = None
    for la in act.layers:
        for st in la.strips:
            for cb in st.channelbags:
                for fc in cb.fcurves:
                    if best is None or len(fc.keyframe_points) > len(best.keyframe_points):
                        best = fc
    if best is None or len(best.keyframe_points) < 4:
        return 1.0
    x = np.array([k.co[0] for k in best.keyframe_points])
    d = float(np.median(np.diff(x)))
    return d if 0.05 < d < 1.3 else 1.0


def save_track(path, rig, M, fps, spec, clip, info):
    bones = list(rig.data.bones)
    ix = {b.name: i for i, b in enumerate(bones)}
    np.savez_compressed(path, M=M.astype(np.float32), rest=np.array([np.array(b.matrix_local) for b in bones], np.float64),
                        parent=np.array([ix[b.parent.name] if b.parent else -1 for b in bones]), names=np.array([b.name for b in bones]),
                        lengths=np.array([b.length for b in bones]), fps=fps, world=np.array(rig.matrix_world),
                        meta=json.dumps(dict(asset=spec["name"], clip=clip, roles=spec["roles"], **info)))


def strip_rig(rig):
    for pb in rig.pose.bones:
        for c in list(pb.constraints):
            pb.constraints.remove(c)
        pb.rotation_mode = "QUATERNION"
        pb.matrix_basis.identity()
        pb.custom_shape = None
    rig.animation_data_clear()
    rig.data.animation_data_clear()
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    rig.hide_set(False)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for eb in rig.data.edit_bones:
        eb.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    for b in rig.data.bones:
        b.use_inherit_rotation, b.inherit_scale, b.use_local_location = True, "FULL", True


def reset_pose(rig):
    for pb in rig.pose.bones:
        pb.matrix_basis.identity()


def prep(spec, roots, out):
    t0 = time.time()
    done = []
    files = spec["files"] if "files" in spec else {None: spec["file"]}
    rig = None
    for clip_name, rel in files.items():
        path = find(roots, rel)
        if not path:
            return dict(asset=spec["name"], skipped=f"missing {rel}")
        wipe()
        ext = os.path.splitext(path)[1].lower()
        if ext == ".blend":
            bpy.ops.wm.open_mainfile(filepath=path)
        elif ext in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=path)
        elif ext == ".bvh":
            bpy.ops.import_anim.bvh(filepath=path, axis_forward="-Z", axis_up="Y", update_scene_fps=True, update_scene_duration=True)
        else:
            raise ValueError(path)
        sc = bpy.context.scene
        rig = bpy.data.objects.get(spec.get("rig") or "") or next(o for o in bpy.data.objects if o.type == "ARMATURE")
        for o in bpy.data.objects:  # meshes only slow the pose down
            if o.type == "MESH":
                o.hide_viewport = True
        fps = sc.render.fps / sc.render.fps_base
        wanted = {clip_name: None} if clip_name else spec["clips"]
        for name in wanted:
            act = rig.animation_data.action if clip_name else bpy.data.actions[name]
            f0, f1 = act.frame_range
            if f1 - f0 < 2:
                continue
            step = key_step(act)
            if clip_name:  # mocap: resample to the wanted rate and trim
                a, b = spec["trim"].get(clip_name, [0, None])
                step = fps / spec["fps"]
                f0, f1 = f0 + a * fps, min(f1, f0 + b * fps) if b else f1
            else:
                set_action(rig, act)
            reset_pose(rig)
            n = max(int(round((f1 - f0) / step)), 1)
            step = (f1 - f0) / n
            M = bake(rig, f0 + np.arange(n + 1) * step)
            info = dict(range=[float(f0), float(f1)], step=float(step), src_fps=float(fps), kind=spec["clips"][name])
            save_track(os.path.join(out, f"{spec['name']}__{name}.npz"), rig, M, fps / step, spec, name, info)
            done.append(name)
        if clip_name is None:
            break
    strip_rig(rig)
    keep = [rig] + [o for o in bpy.data.objects if o.type == "MESH" and (o.parent == rig or any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers))]
    for o in list(bpy.data.objects):
        if o not in keep:
            bpy.data.objects.remove(o)
        elif o.type == "MESH":
            o.hide_viewport = False
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    rig.name = "BENCH_" + spec["name"]
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, spec["name"] + ".blend"), copy=True, compress=True)
    return dict(asset=spec["name"], clips=len(done), seconds=round(time.time() - t0, 1))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--assets", nargs="+", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--only", nargs="*")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
    with open(os.path.join(HERE, "cases.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    os.makedirs(a.out, exist_ok=True)
    for name, spec in cfg["assets"].items():
        if a.only and name not in a.only:
            continue
        print("PREP", json.dumps(prep(dict(spec, name=name), a.assets, a.out)), flush=True)
