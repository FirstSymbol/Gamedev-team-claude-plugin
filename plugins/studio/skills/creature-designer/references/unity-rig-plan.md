# Rig plan for Unity: what the spec decides before the animator starts
Read when: writing spec §4 (skeleton) and §9 (export) - rig type, bone budget, root motion, foot IK,
ragdoll/physics bones, face, LOD - or handing the skeleton to blender-mcp-animator.
The spec says WHAT; armature building, weights, constraints and FBX settings are craft of
`studio:blender-mcp-animator` (rigging, skinning, ik-constraints, unity-export); never restate them.

## Humanoid vs Generic
| Choose | When | Costs / limits |
|---|---|---|
| Humanoid | biped close to human topology; retargeting a clip library; Foot IK, mirror, muscle masks needed | 15 required bones, T-pose bind; extra bones not retargeted; Foot IK and Mirror are Humanoid-only state options |
| Generic | everything else: quadrupeds, insects, serpents, floaters, props, FP arms | no retargeting; set the Root node for root motion; cost grows with bone count (15 extra bones on a 30-bone rig = +50 % solve ops in Generic) |
- Humanoid details for player bodies: `references/humanoid-characters.md`.
- A creature that "almost" fits Humanoid (digitigrade legs, extra arms) → Generic; forcing the avatar
  breaks retargeting and foot contact.

## Bone budgets per platform (starting proposals; technical-artist signs tech-art-budget.md)
Deform bones per tier; higher tiers never get fewer bones than lower ones. Humanoid columns include
fingers: the full Humanoid map is 22 body + 30 finger bones = 52 (derived from the avatar bone list).
| Tier | Generic PC/console | Generic mobile/Switch | Humanoid PC/console | Humanoid mobile/Switch |
|---|---|---|---|---|
| Boss / hero | ≤ 64 | ≤ 40 | ≤ 70 (full fingers + twist/face extras) | ≤ 40 (grouped fingers, few twists) |
| Elite | ≤ 48 | ≤ 32 | ≤ 60 (full fingers + twist) | ≤ 34 (grouped fingers) |
| Grunt / common enemy | ≤ 40 | ≤ 24 | ≤ 52 (full fingers, no twist) | ≤ 30 (grouped fingers, no twist) |
| Minion / swarm (20+ on screen) | ≤ 20 or none | ≤ 12 or none (vertex animation) | ≤ 22 (no fingers) | ≤ 18 (no fingers, no toes) or Generic |
| FP arms (Generic) | ≤ 40 (fingers kept) | ≤ 30 | - | - |
- Grouped fingers: index separate, other three grouped, thumb kept (≈ 4-6 bones per hand instead of 15).
- Unity guidance (legacy 5.5 manual): typical desktop rigs 15-60 bones, not far above 30 on desktop,
  below 30 on mobile. The current manual drops these numbers; it says 15 extra bones on a 30-bone rig
  cost ~50 % more Generic solve work. Technical-artist confirms the numbers for the target device.
- Influences: linear blend skinning, ≤ 4 per vertex; `QualitySettings.skinWeights` (1/2/4/Unlimited)
  can drop low tiers to 2; per renderer `SkinnedMeshRenderer.quality`.
- One SkinnedMeshRenderer per character (two roughly double render time); 2-3 materials max.
- Count control/IK bones separately: they are not exported (deform-only), but list them so the
  animator's rig matches the plan.

## Root motion vs in-place
| Clip kind | Choose | Unity import (Bake Into Pose) |
|---|---|---|
| Locomotion driven by NavMesh/AI or netcode | in-place, code moves the agent | XZ + Y + rotation baked |
| Idle / ambient | in-place | XZ baked to stop drift |
| Committed moves (lunge, leap, charge, knockback, getup) | root motion, distance in metres in the moveset | Y baked unless it jumps; rotation baked unless it turns |
| Jumps, climbs, vaults | root motion incl. Y | Y not baked; "Based upon: Feet" avoids floating in blends |
| Turn-in-place | root rotation | rotation not baked |
- Generic rigs: name the root bone (`Root` at ground under COG); Unity uses the Root node as the
  root transform. Humanoid: root = projection of the body (mass centre) on the ground plane.
- Multiplayer: in-place + server movement; root-motion distances also as data for the authority
  (`references/game-constraints.md`).

## Foot IK and ground adaptation
- Humanoid: per-state Foot IK option ("respect Foot IK"); fixes retarget foot error, not speed
  mismatch: match clip stride to game speed first (`references/body-plans-gaits.md`).
- Generic and many legs: runtime IK via the Animation Rigging package (Two Bone IK, Chain IK,
  Multi-Aim, Damped Transform constraints, names per package 1.3 docs; Grep the installed version in
  `Packages/manifest.json`); procedural foot
  placement for spiders/centipedes is unity-developer work.
- Spec states per leg: IK yes/no, max step height (m), max slope (°), foot pivot bone, toe bone.

## Ragdoll and physics bones
- Ragdoll Wizard: Auto-Fill works from a Humanoid avatar; otherwise assign limbs manually (pelvis,
  hips/knees/feet, arms/elbows, middle spine, head). It adds Rigidbody + Character Joint + collider.
- Character Joint limits come from the ROM table: low/high twist (°) and symmetric swing 1/2 (°).
  Write them per ragdoll bone so ragdoll poses never exceed the anatomy.
- Non-humanoid ragdoll: one body per major rigid segment, ~8-15 bodies (starting value); serpents use
  a chain with tight swing limits; amorphous creatures dissolve/shader-die instead of ragdoll.
- Physics/secondary bones (antennae, tails, flaps, hair): prefix `Phys_`, never keyed in clips,
  driven by spring/Damped Transform or cloth; counted in the deform budget.

## Face: blend shapes vs bones
| Need | Use | Notes |
|---|---|---|
| Creature snarl, blink, gill flare, breathing | 2-8 blend shapes + jaw bone | shapes exported with the FBX; names = spec §5 |
| Hero face with lipsync or face capture | blend shapes (ARKit set: 52 BlendShapeLocation names, e.g. jawOpen, eyeBlinkLeft) | memory per shape × vertices |
| Many on screen, retarget-friendly | bones (jaw, brows, lids, lips 4-8) | cheap, coarse; no corrective shapes |
| No face (horror absence, mask) | none | shader motion for glow/pulse |
- Shapes on a separate head mesh only if the budget allows a second renderer; otherwise on the body.

## LOD and runtime cost
- LOD meshes stay skinned to the same skeleton; lower LODs weight only to a subset (drop fingers,
  twist, Phys_ bones) so skinning work falls with vertex count. Unity has no built-in bone LOD, and
  Unity 6 Mesh LOD on a Skinned Mesh Renderer still deforms LOD0 (manual), so use LODGroup meshes
  for skinned LODs (verify: whether the Animator skips unused bones - no official statement found).
- `Optimize Game Objects` (Rig tab) strips transform-only objects and flattens the hierarchy; list
  bones that must stay exposed (sockets, VFX, hit volumes) as "Extra Transforms to Expose".
- `Animator.cullingMode`: CullUpdateTransforms (no retarget/IK/transform writes when invisible) for
  most enemies; CullCompletely for ambient crowds; AlwaysAnimate only when off-screen state matters.
- Swarms beyond the skinned budget → vertex animation textures (technical-artist).

## Handoff package to blender-mcp-animator (spec §4, §7, §9)
1. Rig type + reason; root bone, pivot, facing (Unity +Z), scale (1 unit = 1 m).
2. Bone table: name, parent, deform/control, ROM per axis, purpose; totals vs budget per platform.
   ROM = caps with fallback levers, not targets; joints at cloth/sleeve joins checked against the
   stretch budget first (a 40° spec angle tore a 4 cm join, 18° shipped) (G-242).
3. IK chains (target, pole), spline chains, Phys_ bones (not keyed), sockets/mount points.
4. Shape keys (name → purpose, range); face solution from the table above.
5. Clip list: frames @fps, loop/one-shot, root motion per clip and Bake Into Pose intent, events.
6. Ragdoll body list + joint limits; LOD bone subsets; exposed transforms.
7. Acceptance checks B1..Bn (`references/checker-method.md`).

## Sources
- https://docs.unity3d.com/550/Documentation/Manual/ModelingOptimizedCharacters.html (legacy: 15-60 bones desktop, < 30 mobile, 2-3 materials)
- https://docs.unity3d.com/Manual/ConfiguringtheAvatar.html (Humanoid bone map: 15 required, optional body and 3 bones per finger)
- https://developer.apple.com/documentation/arkit/arfaceanchor/blendshapelocation (52 names, counted 2026-11)
- https://docs.unity.com/en-us/engine/current/manual/analysis/graphics-performance-profiling/lod/mesh-lod/mesh-lod-introduction (skinned Mesh LOD deforms LOD0)
- https://docs.unity.com/en-us/engine/current/manual/assets-and-media/asset-types/models/creating-dccassets/modeling-optimized-characters (one SMR, 4 influences, +50 % solve)
- https://docs.unity.com/en-us/engine/current/manual/animation-section/animation-mecanim/avatar-creationand-setup/root-motion (Bake Into Pose, Feet, Generic Root node)
- https://docs.unity3d.com/2022.3/Documentation/Manual/class-State.html (Foot IK, Mirror: Humanoid only)
- https://docs.unity.com/en-us/engine/6000.3/manual/physics-section/physics-overview/ragdoll/wizard-ragdoll-wizard.md (Ragdoll Wizard)
- https://docs.unity.com/en-us/engine/6000.3/manual/physics-section/physics-overview/joints-section/class-character-joint.md (twist/swing limits)
- https://docs.unity.com/en-us/engine/current/script-reference/unityengine/skinweights (1/2/4/Unlimited)
- https://docs.unity3d.com/2022.3/Documentation/ScriptReference/ModelImporter-optimizeGameObjects.html (strip and flatten)
- https://docs.unity3d.com/2022.3/Documentation/ScriptReference/AnimatorCullingMode.html (culling modes)
- https://docs.unity3d.com/Packages/com.unity.animation.rigging@1.3/manual/ConstraintComponents.html (Animation Rigging constraints)
- Pack lesson G-242 (`lessons/creature-designer.md`)
