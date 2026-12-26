# Skinning: weights, cleanup, limits, quality gates, what needs the human
Read when: binding a mesh, editing/cleaning weights, or checking a rig before export.

## Bind
- Which tool: damaged, multi-shell, scaled or close-limbed mesh → `skin_weights.py`; clean closed or low-poly mesh → bind with
  both it and `bind_mesh.py`, keep the better by `skin_check.py` (`studio:blender-mcp` skin-weights.md).
- `bind_mesh.py -- --armature RIG --meshes Body Head [--method auto|proxy|envelope|empty]
  [--limit 4] [--clean 0.01]` (`studio:blender-mcp` scripts). `auto` = bone heat; when heat leaves
  vertices unweighted it falls back to `proxy` (voxel-remeshed manifold proxy gets heat weights,
  transferred back) - use `proxy` directly for non-manifold, AI or kitbashed meshes. Then cleans,
  limits to 4, normalizes. Fused/generated organic shells still need the geodesic-fade pass below.
- Automatic weights (bone heat): mesh and rig selected, rig active →
  `bpy.ops.object.parent_set(type="ARMATURE_AUTO")` under `temp_override(active_object=rig,
  selected_objects=[mesh, rig], selected_editable_objects=[mesh, rig])` - some ops read the editable
  list (Blender T93188) (verify: no official example for this op; test once per Blender version).
  Fails with "Bone Heat Weighting: failed to find solution for one or more bones" on non-manifold,
  overlapping or multi-island meshes, or tiny scale. Fix: merge by distance, bind a voxel-remeshed
  proxy, then transfer weights (Data Transfer: Vertex Data → Vertex Groups, nearest face interpolated, apply).
- On a Rigify rig `ARMATURE_AUTO` also makes vertex groups for NON-deform bones (rig bench: 36 groups, ~28 % of
  the weight mass); limit-4 and normalize do not remove them. Delete every group whose bone is not
  `use_deform` (DEF-*) FIRST, then normalize, then limit to 4.
- Source assets with dangling shape-key data make `open_mainfile` raise although the file loads: wrap it in
  try/except and check `bpy.data.objects` afterwards.
- Scripted weights (deterministic, preferred for simple rigs): weight by distance along the bone
  segment / falloff, `vg.add([idx], w, "REPLACE")`. Good for caps, flaps, tendril chains, rigid parts.
- Fused or generated meshes (one shell over several "parts"): find rigid parts as up/down-facing face
  islands, weight them by geodesic fade from those cores. Plain heat weights leaked (own-bone share
  65-85 %) and tore at niches (edge stretch 5-10x vs 3-5x with geodesic fade).
- Overlapping influences: use max-attachment blending, not sum-normalized overlap; carry a tilt across
  the chain (e.g. stalk + cap bones) instead of yawing a part carried by a stalk.
- Envelope weights (`ARMATURE_ENVELOPE`) only as a quick start for mechanical parts.

## Clean (order matters; Object mode on the mesh)
Not needed after `skin_weights.py`. Limit Total keeps the 4 largest weights and can leave visible steps.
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

## Weight rules per region (what riggers check)
- Measured on pro rigs (Blender Studio Rain CC-BY, MPFB2 Rigify CC0 output; tests/rig_bench/study/hand-study.md):
  influences per vertex average 2.0-2.7 (5+ only at shoulder/hip/face); blend band (10->90 % of the distal bone)
  shoulder 7-10 cm (~5 loops, 3-way clavicle/upper spine/upper arm + a shoulder helper 17-56 %), elbow ~6 cm (twist
  hand-off 49/51 at the joint or an elbow helper), wrist 2.4-4 cm, knuckles 1.6-1.9 cm (2-3 loops), hip 12-24 cm with
  pelvis helpers. Limbs: 2 twist deform bones per segment, hand-off over ~25 % of the limb. Helpers: Rain 26
  corrective bones + 74 shape-key drivers; MPFB 10 helper bones + a 2nd Armature modifier with Preserve Volume.
- Joint falloff: 50/50 at the joint line, half width of the band 0.8-1.0 of the limb radius (1.0-1.25 with a
  helper bone), at least 3 loops inside it, 5 for a hero. A hard 1/0 cut creases; a wider band gives rubbery limbs.
- Elbows/knees: keep the outer side on the upper bone longer (volume); sharp bends get a helper bone
  or a corrective shape (facial-shapekeys.md §Correctives).
- Shoulders: blend clavicle + upper arm + upper spine; test arms raised above the head.
- Hips: thigh/pelvis blend tight in front (crease), soft at the back (glutes).
- Head 100 % head bone above the jawline, smooth neck blend. Rigid props (helmet, armour plates,
  buckles) 100 % to one bone - no stretching.
- Mirror: weight one side, then `object.vertex_group_mirror(all_groups=True, flip_group_names=True,
  use_topology=False)` (needs `.L/.R` names and an X-symmetric mesh).
- Modifier order: shape-key-like deforms → Armature → Corrective Smooth (reduces collapse; preview only,
  it does not export) → Subdivision.
- Parenting with "Keep Transform" on a mesh with unapplied scale → double transform; apply scale first.

- Expert weighting (CGDive, Demeter, Dikko via scenario-labs): automatic weights fail SILENTLY
  (`parent_set` returns FINISHED while bone heat failed): always count unweighted verts and empty
  deform groups. Heat weights leak across crotch and armpits: strip `.L` groups from the right half
  (and vice versa). Limit each seam to 2-3 bones; firm beats mushy (slight intersection is better
  than rubbery transitions); rigid parts (eyes, teeth, plates) assigned at 1.0, never painted or
  auto-weighted. Clean near-zero weights before blurring (0.001-0.01). Judge weights in motion.
- Proxy route voxel size: H/180, then H/90, H/45 (H = character height) until heat succeeds.
- Deformation flags per pose (relative to rest): joint-band volume collapse < 0.85 or bulge > 1.25,
  cross-side leak > 0.001 H, edge strain outside 0.5-1.6. Numbers passed while renders showed broken
  arms during upstream testing: always open the pose renders.
- Fix order: placement/roll → back to the metarig and regenerate; weights → targeted edits
  (strip opposite side, assign rigid, masked smooth, clean); volume at deep bends → corrective shape
  keys; re-run the pose gate after every fix and re-check earlier poses.
- 5.2.1: weight operators (`vertex_group_smooth`, `_clean`) need Weight Paint mode headless: do
  clean/normalize/limit on data instead; Weight Paint auto-normalize and mirror default ON in 5.3.

## Clothing and attached meshes
- Copy weights from the body, never paint garments from scratch: Data Transfer (nearest face
  interpolated, all groups by name), apply, limit 4, normalize, drop < 0.001. Every layer (shirt,
  vest, jacket) copies from the BODY, not from the layer below - layers then move together.
- Smoother weights or extra bones only on loose parts (skirt, coat tails).
- Hide covered body faces per outfit (mask modifier in Blender; delete faces on the export copy),
  keeping one skin ring under cuffs and collars.
- Poke-through gate in every stress pose: `garment.py -- --check Shirt --body Body` (rays along body
  normals on the evaluated pose; reports `poke_verts`, `poke_max_m`; target 0). Fix order: ease
  offset → smooth the body there → weights → hide faces. Garment authoring itself is blender-mcp-artist's.

## Check (print, then look)
- Scripted gates first: `rig_check.py -- --armature RIG --meshes Body --profile unity` (skin section)
  and, before FBX, `qa_check.py` (weights checks); then the pose gate below.
- `get_scene_info(query="<ASSET>", fields=["weights"])`: vertices no deform bone moves; deform bones
  without a group. Both 0 (or listed as intended).
- Script: per-vertex count of groups with weight > 0 → histogram (max <= 4); weight sum 1 ± 1e-3;
  vertex count per bone.
- Humanoids: `stress_poses.py -- --armature RIG` adds action `QA_Stress` (works on Rigify FK
  controls, game/Mixamo/UE names): f1 rest, f10 arms raised, f20 elbows 130° + arms forward, f30 hip
  flex + knee 120° (L), f40 crouch, f50 spine twist + head turn → `look(mode="frames",
  frames=[1,10,20,30,40,50])`; `--clear` removes it before export. Creatures: spec ROM poses below.
- Pose gate: rotate each deform bone to its spec ROM limit; per key pose compute edge-length ratio vs
  rest: limit p99 2.5 (`skin_check.py`), hand-made weights measure 1.30-1.54 over the bench poses, goal for a hero <= 1.2; never
  worse than the previous weights (one production rig went from 4.9x max to p99 1.20 / max 1.69 after the
  fixes above). Do not gate the single max edge at armpit/groin/knuckles: pro rigs measure max 2.6 (Rain) to
  4.5 (MPFB) at shoulder raise and 3.98 on Rain's fist while p99 stays <= 1.16; report max, judge by eye. Then `look` close-up in material view: no spikes, collapse, candy-wrapper twist (add a
  twist bone or loops), no neighbour-part pull.
- Hands: check every finger at 0/30/60/90°, in a fist and in the item hold: joint thickness >= 85 % of the
  straight finger and a round knuckle. Below → more loops, helper bone or corrective key, not smoother weights.
- Heat weights with one jaw bone: no jaw or eyelid verdict until lip weights are split by geodesic
  distance from the upper/lower lip rims and the jaw is masked off the upper face (or add lid and lip
  bones) (G-444). Bind welded genital geometry rigidly to the pelvis with a soft base falloff before
  judging the groin: heat weights split it across both thighs and fake a topology fault (G-445).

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
- https://github.com/EL4CTEO/blender-skills (MIT; blender-character-rigging, blender-clothing, bind_mesh.py, stress_poses.py, garment.py; 2026-11)
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-rigging: silent heat failure, leak strip, proxy voxel steps, deformation flags)
