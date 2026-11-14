# Skinning: weights, cleanup, limits, quality gates, what needs the human
Read when: binding a mesh, editing/cleaning weights, or checking a rig before export.

## Bind
- Automatic weights (bone heat): mesh and rig selected, rig active →
  `bpy.ops.object.parent_set(type="ARMATURE_AUTO")` under `temp_override(active_object=rig,
  selected_objects=[mesh, rig], selected_editable_objects=[mesh, rig])` - some ops read the editable
  list (Blender T93188) (verify: no official example for this op; test once per Blender version).
  Fails with "Bone Heat Weighting: failed to find solution for one or more bones" on non-manifold,
  overlapping or multi-island meshes, or tiny scale. Fix: merge by distance, bind a voxel-remeshed
  proxy, then transfer weights (Data Transfer: Vertex Data → Vertex Groups, nearest face interpolated, apply).
- Scripted weights (deterministic, preferred for simple rigs): weight by distance along the bone
  segment / falloff, `vg.add([idx], w, "REPLACE")`. Good for caps, flaps, tendril chains, rigid parts.
- Fused or generated meshes (one shell over several "parts"): find rigid parts as up/down-facing face
  islands, weight them by geodesic fade from those cores. Plain heat weights leaked (own-bone share
  65-85 %) and tore at niches (edge stretch 5-10x vs 3-5x with geodesic fade).
- Overlapping influences: use max-attachment blending, not sum-normalized overlap; carry a tilt across
  the chain (e.g. stalk + cap bones) instead of yawing a part carried by a stalk.
- Envelope weights (`ARMATURE_ENVELOPE`) only as a quick start for mechanical parts.

## Clean (order matters; Object mode on the mesh)
```python
ops = bpy.ops.object
with bpy.context.temp_override(active_object=me_ob, object=me_ob, selected_objects=[me_ob]):
    ops.vertex_group_clean(group_select_mode="ALL", limit=0.01)         # drop tiny weights
    ops.vertex_group_limit_total(group_select_mode="BONE_DEFORM", limit=4)
    ops.vertex_group_normalize_all(group_select_mode="BONE_DEFORM", lock_active=False)
```
- Read op properties first (`bpy.ops.object.vertex_group_limit_total.get_rna_type().properties.keys()`).
- `normalize_all` errors "No vertex groups to operate on" if the Armature modifier is hidden in the
  viewport (Blender issue #110946): keep the modifier visible during cleanup.
- Remove empty and non-bone groups from export meshes (`use_armature_deform_only` drops control bones,
  not stray vertex groups).

## Check (print, then look)
- `get_scene_info(query="<ASSET>", fields=["weights"])`: vertices no deform bone moves; deform bones
  without a group. Both 0 (or listed as intended).
- Script: per-vertex count of groups with weight > 0 → histogram (max <= 4); weight sum 1 ± 1e-3;
  vertex count per bone.
- Pose gate: rotate each deform bone to its spec ROM limit; per key pose compute edge-length ratio vs
  rest: p99 <= 1.35, max <= 2 (one production rig went from 4.9x max to p99 1.20 / max 1.69 after the
  fixes above). Then `look` close-up in material view: no spikes, collapse, candy-wrapper twist (add a
  twist bone or loops), no neighbour-part pull.

## What MCP scripts can and cannot do
| Scriptable | Needs the human by hand (or accept scripted approximations) |
|---|---|
| bind, transfer, clean, limit, normalize, mirror groups (`vertex_group_mirror`) | brush weight painting (Draw/Blur/Smear) and judging flow by eye |
| gradient/geodesic falloff weights, smoothing (`vertex_group_smooth`) | fine corrective shapes on complex organic folds |
| corrective shape keys from math (driven by bone angle) | final polish on hero characters where feel matters |
Ask through the orchestrator with exact steps (object, bone, region, target pose) and a `look` of the problem.

## Unity side (for the handoff)
Unity Rig tab Skin Weights: Standard (4 Bones) default and recommended; Custom allows up to 32 at a
performance cost. Author <= 4 so Unity drops nothing. Strip Bones keeps only weighted bones.

## Sources
- https://docs.blender.org/manual/en/latest/animation/armatures/skinning/parenting.html (automatic weights)
- https://docs.blender.org/manual/en/latest/scene_layout/object/editing/cleanup.html (Limit Total, Normalize All, Clean)
- https://projects.blender.org/blender/blender/issues/110946 (normalize with hidden modifier)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/edit/data_transfer.html
- https://docs.unity3d.com/Manual/FBXImporter-Rig.html (Skin Weights, Strip Bones)
- Harvested project lessons (2026-11): geodesic fade on fused meshes, edge-length gate
