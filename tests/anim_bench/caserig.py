"""caserig.py - Blender side of the bench: open a prepared rig, read its pose tracks, write a track as an action. Does not use the tool."""
import glob
import json
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tracks import Track  # noqa: E402


def open_rig(asset, folder):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(folder, asset + ".blend"))
    return next(o for o in bpy.data.objects if o.type == "ARMATURE")


def clips(asset, folder):
    return sorted(os.path.basename(p)[len(asset) + 2:-4] for p in glob.glob(os.path.join(folder, asset + "__*.npz")))


def load_track(asset, clip, folder):
    z = np.load(os.path.join(folder, f"{asset}__{clip}.npz"), allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    W = z["world"]
    s = np.cbrt(abs(np.linalg.det(W[:3, :3])))
    t = Track([str(n) for n in z["names"]], z["parent"], z["rest"], z["M"].astype(float), float(z["fps"]), meta["roles"],
              meta["kind"]["kind"] == "loop", z["lengths"], np.linalg.inv(W[:3, :3] / s) @ np.array([0, 0, 1.0]))
    t.meta, t.world = meta, W
    return t


def write_action(rig, track, name, first=1, every=1):
    """Keys on every frame (LINEAR), one slot for the rig. Returns the action; it is also assigned."""
    from bpy_extras import anim_utils
    loc, q, sc = track.basis()
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    ad = rig.animation_data_create()
    ad.action = act
    slot = ad.action_slot or act.slots.new(id_type="OBJECT", name=rig.name)
    ad.action_slot = slot
    cb = anim_utils.action_ensure_channelbag_for_slot(act, slot)
    lin = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
    f = np.arange(track.T)[::every] + float(first)
    size = max(float(np.abs(track.rest[:, :3, 3]).max()), 1e-9)

    def put(bone, prop, i, v):
        c = cb.fcurves.ensure(f'pose.bones["{bone}"].{prop}', index=i, group_name=bone)
        c.keyframe_points.add(len(f))
        co = np.empty(len(f) * 2)
        co[0::2], co[1::2] = f, v[::every]
        c.keyframe_points.foreach_set("co", co)
        c.keyframe_points.foreach_set("interpolation", [lin] * len(f))
        c.update()
    for b, n in enumerate(track.names):
        rig.pose.bones[n].rotation_mode = "QUATERNION"
        for i in range(4):
            put(n, "rotation_quaternion", i, q[:, b, i])
        if track.parent[b] < 0 or np.abs(loc[:, b]).max() > 1e-5 * size:
            for i in range(3):
                put(n, "location", i, loc[:, b, i])
        if np.abs(sc[:, b] - 1).max() > 1e-6:
            for i in range(3):
                put(n, "scale", i, sc[:, b, i])
    return act
