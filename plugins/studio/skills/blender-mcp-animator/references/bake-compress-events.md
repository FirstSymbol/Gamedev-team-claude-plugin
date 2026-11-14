# Clip delivery: physics/cloth bakes to bones, keyframe reduction, Unity compression, events
Read when: secondary motion comes from a simulation, a clip is ready for export and its size or
precision matters, or a clip carries gameplay/audio events.

## Physics and cloth → bones (game rule: Unity plays bones and blend shapes, not caches)
- Runtime cloth/hair (Unity Cloth, spring-bone systems) belongs to unity-developer/technical-artist;
  baked secondary motion belongs here. Ask which the spec wants before simulating.
- Blender caches (`.bphys`, point caches) and modifier simulations do not reach Unity through FBX.
  Bake the motion into bones:
  1. Build a low proxy (cloth strip, tail, cape) with a vertex group per future bone.
  2. Simulate (Cloth/Soft Body); set the cache range to the clip range plus 20-30 pre-roll frames
     so the sim has settled at the clip start; name the cache (Blender manual: always name caches
     when an object has several); bake (Object mode; Blender may freeze - run headless).
  3. Bone chain (`Cloth_01..N`) with Damped Track / Copy Location to proxy vertices (vertex-parented
     empties, or the bone's Copy Location targeting the proxy with a vertex group subtarget).
  4. Bake the chain to keys (visual keying) over the clip range, delete constraints, proxy and cache
     from the export set.
- Loops: a sim does not loop. Either cross-fade the last 8-12 frames into the first (blend the baked
  curves), or simulate 3 cycles and keep the middle one whose ends match best; print the seam delta.
- Rigid-body debris (one-shot destruction): bake to keyframes (Bake To Keyframes), one bone or
  object per piece, Generic clip; check piece count against the budget.

## Keyframe reduction in Blender (optional, before export)
- Default pipeline: bake every frame at export (`bake_anim_step=1.0`, `bake_anim_simplify_factor=0.0`,
  unity-export.md) and let Unity compress - one compression stage, easier to reason about.
- Reduce in Blender only for hand-cleaned clips that will be edited further: Graph Editor Clean
  Keyframes (removes keys matching neighbours within Threshold) or Decimate by Error Margin (keeps
  the curve within the max error) - check contact frames and loop seams after.
- Never reduce before the foot/hand checks pass; never decimate curves of IK-baked limbs before the
  bake (the solve changes).

## Unity animation compression (technical-artist sets it; state needs in the handoff)
- Anim. Compression: Off (not advised), Keyframe Reduction, Keyframe Reduction and Compression
  (legacy only), Optimal (Generic/Humanoid: Unity picks per curve between reduction and dense).
- Errors: Rotation Error in degrees; Position and Scale Error as percentages; a smaller value keeps
  more precision (Unity Manual). Defaults are commonly 0.5 (verify: manual and API state no default; read the project's importer).
- Known failure modes (Frechette 2017): errors are measured per curve in local space, so small
  errors stack down the chain - feet slide or float, hands leave grips; one threshold per curve type
  must satisfy the most sensitive bone. Fix by tightening error on that asset, not by Compression Off.
- No scale keys on bones that never scale: reduction collapses constant tracks but they still cost
  (scale curves are common waste - `studio:technical-artist`, asset-pipeline-budgets).
- Ask for a post-import check on: foot contact drift, hand-to-grip distance (weapons-fp.md), loop
  seams. Report the numbers next to the compression setting used.

## Events
- Author events as pose markers in each action (`act.pose_markers.new("OnFootL")`, frame set);
  names from the spec (gameplay: `OnHitStart`, `OnHitEnd`, `InputReturn`; audio: `OnFootL/R`,
  `OnWhoosh`; FX: `OnSpawnFX`). One naming style per project.
- FBX does not carry markers as Unity AnimationEvents: Blender's exporter (`export_fbx_bin.py`, main)
  has no marker code, and Unity's clip Events are authored on the importer. Write
  `<asset>.events.json`: clip, event, frame, normalized time = (frame - start) / (end - start),
  optional int/float/string parameter. unity-developer applies them in an import postprocessor
  (`ModelImporterClipAnimation.events`).
- Normalized time keeps events right when code time-scales clips; recompute if the clip range changes.
- Loops: an event on the first frame fires once per loop; never put one on both first and last frame.
- Footstep events from contact markers (locomotion.md); audio mapping is audio direction's.

## Checks before handoff
- Baked sim chains: no bone jumps > 30° between frames, seam delta < 1e-4 on loops.
- Clip curve count printed (bones × channels actually animated); no scale curves unless intended.
- events.json validates: every clip exists, frames inside the range, names in the spec list.

## Beginner mistakes
- Exporting a cloth modifier result and expecting motion in Unity → static mesh.
- Sim started on the clip's first frame → cape snaps from rest on frame 1.
- Compression Off to fix foot sliding → large clips; tighten the error instead.
- Events typed in Unity by hand → lost on the next reimport; generate them from events.json.

## Sources
- https://docs.blender.org/manual/en/latest/physics/baking.html (cache range, names, disk cache, Bake All Dynamics)
- https://docs.blender.org/manual/en/latest/editors/graph_editor/fcurves/editing.html (Clean Keyframes threshold, Decimate by Error Margin)
- https://docs.unity.com/en-us/engine/current/manual/assets-and-media/asset-types/models/importing/class-animation-clip (Anim. Compression modes, error definitions, Events)
- https://nfrechette.github.io/2017/01/30/anim_compression_unity5 (Frechette 2017: local-space error, sliding, thresholds)
- https://docs.unity3d.com/ScriptReference/ModelImporterClipAnimation-events.html
- https://projects.blender.org/blender/blender/src/branch/main/scripts/addons_core/io_scene_fbx/export_fbx_bin.py (no marker export; read 2026-11-15)
