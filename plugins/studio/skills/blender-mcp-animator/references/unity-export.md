# Animated FBX for Unity 6: export overrides, Generic vs Humanoid, limits, clip naming
Read when: before exporting any rigged/animated asset or writing the Unity handoff.

## Start from the shared static preset, override for rigs (pass overrides; never edit the preset)
```python
preset = dict(FBX_PRESET)          # shared static preset (studio:blender-mcp, export-verify)
preset.update(object_types={"ARMATURE", "MESH", "EMPTY"}, use_armature_deform_only=True, add_leaf_bones=False,
              primary_bone_axis="Y", secondary_bone_axis="X", armature_nodetype="NULL",
              bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
              bake_anim_use_all_bones=True, bake_anim_force_startend_keying=True,
              bake_anim_step=1.0, bake_anim_simplify_factor=0.0,
              bake_space_transform=False)   # see warning; MUST be verified in Unity
```
- WARNING: the exporter's "Apply Transform" (`bake_space_transform`) is labelled experimental and
  "known to be broken with armatures/animations". For rigs, test both False (+ Unity Bake Axis
  Conversion) and True on a 3-bone test rig; adopt the one where Unity bounds, facing (+Z) and bone
  rotations match Blender. Record the result as a lesson and an ADR note.
- Keep `apply_unit_scale=True`, `apply_scale_options="FBX_SCALE_NONE"`, armature/mesh scale 1 → Unity scale 1.
- `use_armature_deform_only=True` writes deform bones plus non-deform parents of deform bones: no
  control bone may sit between deform bones, or it ships.
- Unity clip names come from FBX take names; the exporter names takes from object and action (commonly
  `<Armature>|<Action>`; verify on first import). Keep Blender actions `A_<Asset>_<Clip>`; renaming in
  the Unity clip list is technical-artist's.
- Split files are fine: model+rig FBX and animation-only FBX sharing the rig (Unity "Copy From Other
  Avatar", Generic too). Agree the split with technical-artist before export.

## Unity import facts (technical-artist applies them; state them in the handoff)
- Animation Type: Generic for non-humanoids (creatures, props, weapons); Humanoid only for two legs,
  two arms and a head with >= 15 required bones mapped; Humanoid needs a T-pose-able rest; Generic needs
  a Root node (`Root`).
- Skin Weights: Standard (4 Bones) default; Custom up to 32 per vertex costs performance.
- Strip Bones keeps only weighted bones. Optimize Game Objects stores the hierarchy in the Avatar:
  list attachment bones for "Extra Transforms to Expose" (weapon/FX sockets).
- Clips: Loop Time for cycles; Root Transform "Bake Into Pose" for in-place clips; root motion only if agreed.
- Bake Axis Conversion bakes the conversion into geometry AND animation data.
- Blend shapes import onto the SkinnedMeshRenderer; keep names stable.

## Handoff table (to technical-artist + unity-developer)
| FBX path | Type (Generic/Humanoid) | Root node | Deform bones | Max influences | Clips: name / frames / fps / loop / root motion / events | Blend shapes | Known issues |
Plus: facing measured in the test import, bounds, and the `bake_space_transform` choice.

## Verify (G-125)
Batch-import into a COPY of the Unity project in the project's Unity version (never the human's open
editor, G-001; done by technical-artist or their tool): assert clip count/names/lengths, bone count,
bounds of the node that holds the mesh, forward direction, no > 4 weights dropped (Unity warns),
first/last frame equality on loops.

## Sources
- https://docs.blender.org/api/current/bpy.ops.export_scene.html (FBX options incl. Apply Transform note; verify per version)
- https://docs.unity3d.com/Manual/FBXImporter-Rig.html (Animation Type, Root node, Skin Weights, Strip Bones, Optimize Game Objects)
- https://docs.unity3d.com/Manual/FBXImporter-Model.html (Bake Axis Conversion)
- https://docs.unity3d.com/Manual/class-AnimationClip.html (Loop Time, Bake Into Pose)
- https://docs.unity3d.com/Manual/ConfiguringtheAvatar.html (Humanoid required bones, T-pose)
- Pack lessons G-001, G-125
