# Animation by script: actions (5.x slotted API), keys, F-curves, NLA, loops, root motion, shape keys
Read when: creating/editing clips, loops, NLA layout, root-motion decisions, shape-key animation.

## Blender 5.x action model
Since 4.4 actions are "slotted": Action → layers → strips → channelbags (one per slot) → F-curves. The
legacy `Action.fcurves`, `Action.groups` and `Action.id_root` were removed in 5.0 (Blender 5.0 Python
API change log). Safest paths:
- Key through the datablock: `pb.keyframe_insert("rotation_quaternion", frame=f)` - Blender creates
  the action/slot/channelbag on the animated ID.
- Read/edit curves: `from bpy_extras import anim_utils; cb = anim_utils.action_get_channelbag_for_slot(act,
  ob.animation_data.action_slot)` (or `action_ensure_channelbag_for_slot`), then `cb.fcurves`.
- Bake constraints/drivers to keys: `anim_utils.bake_action(...)` / `bake_action_objects(...)`
  (read the installed signature first: `inspect.signature`).
```python
import bpy, math
rig = bpy.data.objects["<ASSET>_Rig"]; rig.animation_data_create()
act = bpy.data.actions.get("A_<ASSET>_Idle") or bpy.data.actions.new("A_<ASSET>_Idle")
act.use_fake_user = True                       # survives without users; one action per clip
rig.animation_data.action = act                # slot auto-assigned (check rig.animation_data.action_slot)
pb = rig.pose.bones["Cap_1"]; pb.rotation_mode = "QUATERNION"
for f, deg in ((1, 0), (51, 2), (101, 0)):     # 100-frame loop at 30 fps = 3.33 s (0.3 Hz sway)
    pb.rotation_quaternion = (math.cos(math.radians(deg)/2), math.sin(math.radians(deg)/2), 0, 0)
    pb.keyframe_insert("rotation_quaternion", frame=f)
act.use_frame_range = True; act.frame_range = (1, 100)   # last key duplicates first; range excludes it
print(act.name, tuple(act.frame_range))
```

## Rules
- One action per clip, `A_<Asset>_<Clip>`; 30 fps unless the spec says; set scene fps and action
  ranges explicitly.
- Quaternion rotation for deform bones (no gimbal flips); Euler only for single-axis controls.
- Loops: first == last pose; range excludes the duplicate last frame; Cycles modifiers help authoring
  but bake away - verify the seam numerically (max delta < 1e-4).
- One-shots (Attack, Hit, Death): start from the Idle pose; mark events as pose markers
  (`act.pose_markers.new("hit")`) and list frames in the clip table for unity-developer.
- Interpolation: Bezier for organic motion; Constant for snaps (2-frame holds).
- Key only animated channels; `bake_anim_simplify_factor` at export trims the rest.
- Animate bones, never the mesh object's transforms: object keys are lost or misapplied in Unity;
  keep mesh and rig objects at their applied rest transforms.

## NLA
Use NLA to preview combinations (Idle + breath shape key) and for export layout. Exporter options:
`bake_anim_use_all_actions=True` exports every action compatible with the object as its own clip;
`bake_anim_use_nla_strips=True` exports each non-muted strip. Use exactly one per export to avoid
duplicates; default: all-actions with fake-user actions named per clip.

## Root motion vs in-place
- Default: in-place clips; movement by NavMeshAgent/code on the authority (simpler multiplayer sync).
- Root motion only when the spec says (e.g. a lunge whose distance must match the animation): animate
  the `Root` bone (not the object), keep the body relative to Root; Unity Generic root node = `Root`.
- Floating/sliding creatures: no foot contacts; clip stays in place, slide speed from game-designer.

## Shape keys
- Deformation keys on the mesh: `ob.shape_key_add(name=..., from_mix=False)`; animate
  `key_blocks["Breath"].value` on the Key datablock (its own action, e.g. `A_<ASSET>_Breath_Shape`).
- FBX exports shape keys as blend shapes; Unity "Import BlendShapes" on. A Basis-only key still makes
  a SkinnedMeshRenderer in Unity: remove empty keys on static meshes.
- Shape keys evaluate before the Armature modifier: author them in rest pose.

## Sources
- https://docs.blender.org/api/current/bpy.types.Action.html
- https://developer.blender.org/docs/release_notes/4.4/animation_rigging/ (slotted actions)
- https://docs.blender.org/api/5.0/change_log.html (Action.fcurves/groups/id_root removed 4.5 → 5.0)
- https://docs.blender.org/manual/en/latest/animation/actions.html
- https://docs.blender.org/manual/en/latest/editors/nla/index.html
- https://docs.unity3d.com/Manual/RootMotion.html
- Installed `bpy_extras/anim_utils.py` in Blender 5.2 (`action_get_channelbag_for_slot`, `bake_action`; verify per version)
