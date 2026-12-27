# Rigify and custom rigs → Unity Humanoid or Generic; retargeting clips
Read when: a humanoid character uses Rigify, a rig must map to a Unity Humanoid Avatar, or clips
from another skeleton (mocap, store packs, Mixamo) must play on this rig.
The Humanoid/Generic decision belongs to the spec (`studio:creature-designer`, unity-rig-plan);
Unity import settings to technical-artist. This file covers the Blender side.

## Rigify → game skeleton
- A generated Rigify rig holds ORG, MCH, DEF and control bones (hundreds). Export only a deform
  skeleton; never the control rig (rigging.md).
- Check the DEF hierarchy by script before anything else: every DEF bone's parent must be another
  DEF bone or `Root`. Generated DEF bones can hang off ORG/MCH bones or be disconnected (verify: varies
  by Rigify version and meta-rig; the hierarchy script is the guard); `use_armature_deform_only` then ships those non-deform parents too.
- Route A (scripted, default): build `<Asset>_GameRig` - copy DEF bones (head/tail/roll), rename to
  the spec names, re-parent into a clean chain, Copy Transforms from each Rigify DEF bone, bake
  every action to the game rig (anim_utils bake, visual keying), remove constraints, export it.
  Tooling: `rigify_build.py --rig RIG --game-skeleton` builds it, `bake_action.py` bakes the clips
  (rigging.md §Rigify pipeline, animation.md §Bake); still run the DEF-hierarchy check and
  `rig_check.py --profile unity` (prints the Humanoid mapping and gaps) on the result.
- Route B (tools, human installs): UnityRig (MIT, Blender 4.0+; converts Rigify to Unity Humanoid
  naming and hierarchy) or CGDive Game Rig Tools (pay what you want; deform-rig extraction + Action
  Bakery; downloads listed up to Blender 4.1 - verify for 5.x). Run the checks below on their output.
- Twist segments (Rigify splits upper arm/forearm/thigh/shin): Humanoid maps one bone per segment;
  unmapped twist bones are not driven by Humanoid clips. Either drop them for Humanoid and rely on the
  Avatar twist settings, or keep them and ask unity-developer for runtime twist correction.

## Humanoid requirements (Unity Manual)
- 15 required bones: Hips, Spine, Head, and per side UpperLeg, LowerLeg, Foot, UpperArm, LowerArm,
  Hand. Optional: Chest, UpperChest, Neck, Shoulders, Toes, Eyes, Jaw, fingers.
- Avatar configuration needs the model in a T-stance; author the rest pose in T-pose, or confirm
  technical-artist will pose it in the Avatar tool (A-pose rests need that step).
- Humanoid retargets rotations; bone translation survives only where Translate DoF is enabled
  (Chest, UpperChest, Neck, UpperLegs, Shoulders), at an extra retarget cost. Translation-based
  squash, stretchy limbs, prop/weapon bones → Generic, or extra transforms outside the Humanoid set.
- Muscle ranges clamp poses (e.g. head nod/tilt default -40..40°); key extreme poses and compare
  after import.
- Humanoid root motion comes from the body centre of mass/orientation, not from the `Root` bone.
- Unity bakes IK into FK at import and still evaluates leftover IK nodes: keep IK/FK helpers out of
  the exported hierarchy (Unity Manual, modeling optimized characters).

## Generic
- Plays exact bone curves (rotation, translation, scale); no cross-skeleton retarget. Same skeleton
  across files: "Copy From Other Avatar". Needs a Root node. Default for creatures, props, FP arms.

## Retargeting paths
| Source → target | Path |
|---|---|
| Humanoid clips → Humanoid character | Unity Humanoid retarget (both models Humanoid with configured Avatars, same Animator Controller) |
| Any → Generic or non-humanoid target | Blender constraint retarget, bake, export |
| Same skeleton, other file | Generic + Copy From Other Avatar |
Recording or mocap → humanoid rig (default): `atlas_clip.py` (`studio:motion-atlas`, clip-from-recording): T-pose onto A-pose, other proportions, planted feet,
loops. It writes the body only.
Same rest pose, non-humanoid, or extra bones: `retarget.py` (`studio:blender-mcp` scripts)
```
retarget.py -- --source Mocap --target GAME_RIG --show-map          # check first: unmapped_key_parts must be []
retarget.py -- --source Mocap --target GAME_RIG [--map auto|map.json] [--frames 1 120] [--in-place] --name Walk
```
- Constraint-free: each mapped target bone gets the source bone's world-space rotation change from
  rest applied to its own rest orientation, so roll, bone axes, Y-up/0.01-scale FBX objects and
  proportions do not matter; hips translation scaled by the hips-height ratio. Keys go into a new
  slotted action `TARGET|Name` (quaternion, linear, fake user) - rename to `A_<Asset>_<Clip>`.
- Auto map knows Mixamo (`mixamorig:LeftUpLeg`), Rigify `DEF-`/`ORG-`, UE/Unity-style, BVH names and
  spine chains of different length; fingers, props, custom names → JSON `{target_bone: source_bone}`.
- Author's measurement: Mixamo-style rig (Y-up, 0.01 scale, rolled) → Rigify-named rig with 15 %
  longer legs, 17 bones, < 0.1° error (verify on your rig with the overlay check below).
- Rest poses must match (T vs A matters most): pose the target rest like the source first frame.
- Imports: BVH `bpy.ops.import_anim.bvh(filepath=..., global_scale=0.01 if cm else 1,
  rotate_mode="NATIVE", update_scene_fps=True)`; Mixamo FBX `import_scene.fbx(...,
  automatic_bone_orientation=True)`. Set `scene.render.fps` before importing mocap.
- Then clean (animation.md §Rules mocap), root motion (`bake_action.py --root-motion`), loop check.
Manual constraint retarget recipe (fallback when the scripted map cannot express the rig):
1. Match rest poses (both T or both A); scale the source to the target's height.
2. Map table source bone → target bone (print unmapped bones on both sides).
3. Where rest orientations differ, add `MCH_` helper bones parented to the source bones with the
   target's rest orientation; Copy Rotation (world space) from helpers to target bones.
4. Hips: Copy Location scaled by target/source leg length (else feet slide); feet/hands optionally
   IK to the source contacts.
5. Bake to the target deform bones, remove constraints, run the foot checks (locomotion.md).

## Store clips and Mixamo
- Mixamo: free with an Adobe ID (no Creative Cloud plan; Enterprise/Federated IDs excluded);
  royalty-free for personal, commercial and non-profit games (Adobe Mixamo FAQ); no resale or
  redistribution of the raw files, no bulk download, no ML training (Adobe community answers); store packs:
  licence per seller. Both pass the licence gate (`studio:blender-mcp` tools) and stay PLACEHOLDER
  until art-director accepts them (G-105).
- Imported FBX clips arrive at arbitrary scale and axis: fix on the source rig, never on the target.

## Checks before handoff
- Script: required Humanoid bones present by name/map, parent chain clean, no bone scale != 1 in rest,
  rest pose = bind pose, deform count within budget.
- Overlay three key poses (contact, extreme, idle) Blender vs the Unity import (technical-artist
  capture); joint angle error < 2° on mapped bones (starting point).
- Avatar mapping all green; muscle test at extremes shows no candy-wrapper twist.

## Beginner mistakes
- Exporting the Rigify control rig → hundreds of bones, broken Avatar mapping.
- Keying bone translation on a Humanoid (stretch, prop offsets) → silently dropped.
- Rest pose with bent knees/elbows far from T → Avatar auto-map fails or poses offset.
- Retargeting without leg-length scaling → feet slide on every cycle.
- Keeping IK helper bones in the exported hierarchy → wasted evaluation in Unity.

## Sources
- https://docs.unity.com/en-us/engine/current/manual/animation-section/animation-mecanim/avatar-creationand-setup/retargeting (Humanoid retarget, T-stance)
- https://docs.unity.com/en-us/engine/current/manual/animation-section/animation-mecanim/avatar-creationand-setup/muscle-definitions (Translate DoF bones, muscle ranges)
- https://docs.unity3d.com/Manual/ConfiguringtheAvatar.html (required bones)
- https://docs.unity3d.com/Manual/ModelingOptimizedCharacters.html (IK baked to FK, bone cost)
- https://github.com/nixkuroi/UnityRig (MIT, Rigify → Unity Humanoid)
- https://cgdive.itch.io/game-rig-tools (Game Rig Tools, pay what you want)
- https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html (Mixamo cost, Adobe ID, royalty-free use)
- https://community.adobe.com/t5/mixamo-discussions/mixamo-faq-licensing-royalties-ownership-eula-and-tos/td-p/13234775 (restrictions)
- https://docs.blender.org/manual/en/latest/addons/rigging/rigify/basics.html (meta-rig, Generate; verify path in 5.x)
- https://github.com/EL4CTEO/blender-skills (MIT; blender-animation retargeting, retarget.py, rigify_build.py; 2026-11)
