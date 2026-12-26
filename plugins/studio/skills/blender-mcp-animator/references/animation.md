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
- One action can animate several IDs (rig + camera) through different slots. No suitable slot after
  assigning → `act.slots.new(id_type="OBJECT", name=ob.name)` and set `animation_data.action_slot`.
- Create curves: `cb.fcurves.ensure(data_path, index=i, group_name=bone)`; NLA strips on a
  multi-slot action need `strip.action_slot` set.
- Setting `pb.matrix` then keying: call `scene.frame_set(f)` FIRST, or evaluation overwrites the pose.
- 5.3: convert existing keys with `pose_bone.convert_rotation_mode("QUATERNION", bake=False)` (also on
  objects) or `anim.rotation_mode_convert(mode=...)` (verify: 5.3 API).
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
act.use_frame_range = True; act.frame_range = (1, 101)   # with the closing key; only scene playback stops at 100
print(act.name, tuple(act.frame_range))
```

## Rules
- One action per clip, `A_<Asset>_<Clip>`; 30 fps unless the spec says; set scene fps and action
  ranges explicitly.
- Quaternion rotation for deform bones (no gimbal flips); Euler only for single-axis controls.
- Loops: first == last pose; the action range INCLUDES that closing key (the FBX exporter writes the action range),
  only the scene playback range stops one frame earlier; Cycles modifiers help authoring
  but do not export - bake them; verify the seam numerically (max delta < 1e-4).
- Loop gate script: `loop_check.py -- --object GAME_RIG --action A_<Asset>_Walk [--root-motion Root]
  [--tol-deg 0.5 --tol-m 0.001] [--fix]` compares evaluated poses (constraints/drivers included):
  pose pops (last != first, per bone, deg/m) and speed hitches across the seam. `--fix` keys first-frame
  values on the last frame (root travel kept). Its default tolerance is looser than our 1e-4 bar:
  pass tighter tolerances or keep our numeric check as the acceptance number.
- Do not key bone scale in game clips unless the spec needs it (mobile pipelines often drop it).
- Additive/overlay clips (aim offsets, breathing): export as normal clips; technical-artist marks
  them additive in Unity.
- Mocap cleanup: decimate keys (`graph.decimate`, ratio 0.3-0.5), F-curve `SMOOTH` modifier or
  `graph.butterworth_smooth`, foot sliding fixed with IK pins → bake (locomotion.md checks).
- One-shots (Attack, Hit, Death): start from the Idle pose; mark events as pose markers
  (`act.pose_markers.new("hit")`) and list frames in the clip table for unity-developer.
- Interpolation: Bezier for organic motion; Constant for snaps (2-frame holds).
- Key only animated channels; `bake_anim_simplify_factor` at export trims the rest.
- Animate bones, never the mesh object's transforms: object keys are lost or misapplied in Unity;
  keep mesh and rig objects at their applied rest transforms.

## Blocking → spline (Hjalti, Rik Schutte, Alex Nagy via scenario-labs; measured on 5.2.1)
- Stay stepped long (Constant, "Blocking+"): add hand-made breakdowns while stepped; spline late
  and short. Never convert the whole blocking to Bezier: key every main control on every key pose,
  copy each pose to the end of its hold ("pillars"), spline the body only; face and fingers stay
  stepped until their own pass. Naive conversion drifted 84 % of the next move across a hold;
  pillars held at exactly 0 (gate: hold drift < 1e-5).
- A contact inside continuous motion (jump landing, foot plant mid-run) is NOT a hold: pillaring it
  cut body speed at impact 0.101 → 0.007 m/frame (floaty). Interpolate it, VECTOR on the foot.
- Handles are timing: AUTO_CLAMPED keeps holds flat; AUTO overshoots between equal keys (only for a
  push or settle); VECTOR for hits, contacts, take-offs; heel curve eased during contact slid the
  foot 5.8 cm per step. `keyframe_points.insert` gives BEZIER AUTO_CLAMPED.
- Key poses on odd frames with even gaps (a true middle frame exists). Snap = hold, then change
  pose in 2-3 frames; aggressive change 4 frames instead of 8; hold 6 frames to read an idea;
  settle 1-2 frames (4 soft); reaction ~6 frames after the stimulus; eye dart 1-2, brows 3-10.
- Ease rule: each in-between covers 80 % of the remaining way (slow-in; mirror 20 % for slow-out).
  Micro-anticipation: push the last 1-2 frames before a hit or release to an extreme (game clips).
- After splining, re-inject energy: offset chain links 1-2 frames, head lag 2-3 frames in cycles,
  foot offset 1 frame; a head never turns on one axis only.
- Polish gates: foot slip < 1 mm on planted feet; lowest point never below the floor (sample
  sub-frames); no rotation flips; IK leg extension < 0.99 where the leg should stay bent (> 1.0 =
  IK stretch, 18 % longer leg measured in a jump draft); arcs checked in camera pixels; airborne COG
  fits one gravity (24 fps: 0.01703 m/frame²).
- Human walk at 30 fps: about 40 frames per cycle at 0.9 m/s, 32 at 1.3 m/s; contact 0 %, hips lowest 5-10 %, highest
  about 30 %, other foot lands 50 %. Start from `gait_clip.py` (`studio:blender-mcp` gait-data.md); root linear with
  REPEAT_OFFSET while authoring, then bake.

## NLA
Use NLA to preview combinations (Idle + breath shape key) and for export layout. Exporter options:
`bake_anim_use_all_actions=True` exports every action compatible with the object as its own clip;
`bake_anim_use_nla_strips=True` exports each non-muted strip. Use exactly one per export to avoid
duplicates; default: all-actions with fake-user actions named per clip.

## Bake control rig → export skeleton (`bake_action.py`, `studio:blender-mcp` scripts)
```
bake_action.py -- --list
bake_action.py -- --source RIG_Body --target GAME_RIG_Body [--actions Walk Run] [--root-motion xy|xyz --hips spine] [--step 1]
bake_action.py -- --target GAME_RIG_Body --follow       # unmute constraints: drive from the control rig again
bake_action.py -- --source X --target X                 # self-bake IK/constraints/drivers to keys
```
- Visual keying on evaluated poses (IK, constraints, drivers captured), one cleaned action per clip
  with a fake user, plus one muted NLA track per clip (`CLIP_<name>`); target constraints are muted
  afterwards so the exporter plays the baked keys.
- Output actions are named `<Target>|<Clip>`: rename to `A_<Asset>_<Clip>` before export, and make
  sure only game-rig actions are compatible with the exported armature (all-actions export would
  ship control-rig clips otherwise); assert the Unity clip count (unity-export.md §Verify).
- Pose library (bundled `pose_library`): poses as assets (`poselib.create_pose_asset`,
  `apply_pose_asset`, `blend_pose_asset`) for hand shapes, face poses and the T/A rest pose.

## Root motion vs in-place
- Default: in-place clips; movement by NavMeshAgent/code on the authority (simpler multiplayer sync).
- Root motion only when the spec says (e.g. a lunge whose distance must match the animation): animate
  the `Root` bone (not the object), keep the body relative to Root; Unity Generic root node = `Root`.
  Root carries ground travel (+ yaw); hips keep bob/sway. Authored on the hips (mocap, Rigify) →
  `bake_action.py --root-motion xy --hips <hips bone>` moves the hips' ground motion onto the root.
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
- https://github.com/EL4CTEO/blender-skills (MIT; blender-animation, bake_action.py, loop_check.py; 2026-11)
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-animation: blocking-to-spline pillars, handle rules, timing numbers, polish gates)
- Installed `bpy_extras/anim_utils.py` in Blender 5.2 (`action_get_channelbag_for_slot`, `bake_action`; verify per version)
