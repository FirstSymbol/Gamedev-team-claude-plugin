# Humanoid characters: player characters, gear, first-person arms
Read when: speccing a player character body, proportion system, gear/cosmetic slots, FP arms, or a
humanoid enemy sharing the rig. General rig decisions: `references/unity-rig-plan.md`.

## Take from art direction and game code first
- Player height, gear set (helmet, mask, vest, backpack), class differentiation rules, accent colours,
  hues reserved for gameplay signals (never on player gear).
- Game metrics: capsule radius/height, crouch height, camera eye height (Grep the camera/controller
  setup; never assume).
- Class readability (starting rule): classes differ by gear silhouette (≥ 2 contour features in black
  fill) plus an accent ≥ 8 % of silhouette area at the read distance. Players never out-glow enemies.

## Proportions (adult, stature H; Drillis-Contini fractions as reproduced by Winter)
| Segment | Fraction of H | m at H = 1.8 |
|---|---|---|
| Eye height | 0.936 | 1.68 |
| Shoulder height | 0.818 | 1.47 |
| Shoulder width | 0.259 | 0.47 |
| Upper arm / forearm / hand | 0.186 / 0.146 / 0.108 | 0.33 / 0.26 / 0.19 |
| Hip width | 0.191 | 0.34 |
| Thigh / shank (knee-ankle) | 0.245 / 0.246 | 0.44 / 0.44 |
| Foot length | 0.152 | 0.27 |
- Gear adds volume: vest +0.05-0.08 m per side of torso depth, backpack 0.15-0.25 m behind, helmet
  +0.03-0.05 m. Keep the capsule honest: gear inside it in top view, backpack ≤ 0.1 m over.

## Proportion systems (heads tall; head = chin to crown; pick one per project)
| System | Heads | Fits | Consequences |
|---|---|---|---|
| Realistic | ~7.5 | realistic shooters, sims | table above applies |
| Idealized | 8 | heroic realism | longer legs, same rig |
| Heroic | 8.5 | action heroes, bosses | bigger chest, longer legs |
| Stylized | ~4-6 (no standard; the style guide sets it) | cartoon, mobile | head/hands carry the read at small size |
| Chibi / super-deformed | 2-3 (head 1/3-1/2 of height) | mobile, icons | short limbs: library clips clip into the head/body |
- Realistic rules of thumb: legs 3.5-4 heads, arms ~3 heads, hand length = face length.
- Below ~6 heads, realistic mocap retargeted to Humanoid makes hands hit the head and body: budget
  custom clips or adjusted muscle limits (verify: on a test retarget).
- Eye height, capsule and FP camera follow the chosen system; never mix systems between the player
  body and its FP arms.

## Customization and gear slots
| Slot | Typical items | Attach | Envelope (max offset from body) |
|---|---|---|---|
| Head / Face | helmet, hat, hair, mask | rigid on Head | +0.05 m; never above the class crest |
| Torso outer | vest, coat, armour | skinned to body skeleton | +0.08 m per side |
| Shoulders | pauldrons | rigid on UpperArm/Shoulder | +0.06 m |
| Back | backpack, cape, quiver | rigid on UpperChest (cape: cloth/Phys_) | 0.25 m behind |
| Hands / Legs / Feet | gloves, trousers, boots | skinned | +0.02-0.03 m |
| Hip | holsters, pouches | rigid on Hips | +0.08 m |
- Envelopes are starting values; the worst-case combination (largest item in every slot) must pass
  the capsule, black-fill class test and FP sleeve check.
- Gameplay identity (class, team) lives in ≥ 2 slots cosmetics cannot override; cosmetics stay inside
  the class envelope.
- Skinned gear shares the body skeleton and is merged into one SkinnedMeshRenderer at runtime
  (unity-developer); body regions under gear are hidden by a region mask to stop poke-through.
- Per slot list: attach bone, hide-mask regions, tri and texture budget, which slots conflict.

## Rig decision (third person)
- Humanoid avatar when retargeting a locomotion library: 15 required bones (Hips, Spine, Head, L/R
  UpperArm, LowerArm, Hand, UpperLeg, LowerLeg, Foot), T-pose bind; optional Chest, UpperChest, Neck,
  Shoulders, Toes, fingers (3 per finger). Licence-check every clip pack.
- Twist via Humanoid muscle settings or extra twist bones (extra bones are not retargeted; keep them
  leaf bones and enable them in the clip's Transform mask; verify: in the installed Unity version -
  the manual says Transform masks cover extra bones, forum reports disagree).
- Gear rigid on bones (helmet → Head, plates/backpack → UpperChest); skin only straps and flaps;
  ≤ 4 influences; fingers simplified (index separate, 3 grouped) if budget is tight.
- Budget proposal (technical-artist signs): LOD0 ≤ 20k tris, LOD1 ≤ 45 %, LOD2 ≤ 20 %, ≤ 2 materials,
  ≤ 70 bones.
- A humanoid enemy reuses the player skeleton only if its readability tests still pass; otherwise Generic.

## First-person arms vs full body
| Option | Pros | Cons |
|---|---|---|
| Separate FP arms + third-person body for others (hybrid) | tight aim, weapon framing, own FOV, cheap; others see the full body | two rigs/clip sets; own shadow needs the body as shadow-only |
| True full-body FP (camera in the head) | own legs/shadow, one clip set | head-bob and aim control hard, clipping, weapon framing breaks with FOV |
- Default for multiplayer FPS: hybrid. FP arms = Generic rig (no legs), arms to mid upper arm with
  sleeves/gloves, root at the camera; shoulders ~0.2 m below and ~0.18 m lateral of the eye (tune by
  capture); own third-person body renders shadow-only. Arm bone names match the third-person chain.
- FP arms budget proposal: ≤ 8k tris, 1 material, texel matched to the held items.
- Hand poses come from the hardsurface Asset spec grip sockets; weapons and gadgets themselves →
  hardsurface-designer; FP rig and clips → blender-mcp-animator.

## Acceptance checks (add to the character spec)
- Heights sum to H ± 0.01 m; eye height matches the game camera ± 0.03 m; class black-fill test
  (≥ 2 contour features), accent ≥ 8 %.
- Humanoid avatar maps all required bones in Unity without errors; T-pose bind; library clips play
  without foot sliding > 0.05 m on the test walk.
- FP arms: hip and ADS captures with the main weapon show no gaps at the sleeve cut; wrists stay beyond
  near clip + 0.01 m.

## Sources
- Winter D.A., Biomechanics and Motor Control of Human Movement, 4th ed., Wiley 2009, ch. 4 Anthropometry; segment lengths after Drillis & Contini (1966)
- https://en.wikipedia.org/wiki/Chibi_(style) (super-deformed: head 1/3 to 1/2 of height)
- https://docs.unity3d.com/Manual/AnimationMaskOnImportedClips.html (Transform mask on individual bones)
- https://en.wikipedia.org/wiki/Body_proportions (7.5 / 8 / 8.5 heads; legs, arms, hands in heads)
- https://docs.unity.com/en-us/engine/current/manual/assets-and-media/asset-types/models/creating-dccassets/modeling-optimized-characters (one SkinnedMeshRenderer per character)
- https://docs.unity3d.com/Manual/AvatarCreationandSetup.html (Humanoid avatar)
- https://docs.unity3d.com/Manual/ConfiguringtheAvatar.html (required bones, T-pose)
- https://forums.unrealengine.com/t/arms-vs-bodies-which-is-better-for-multiplayer-shooters/72956 (practitioner trade-offs)
- https://www.gamedev.net/forums/topic/699862-floating-arms-or-full-body-awareness (practitioner trade-offs)
