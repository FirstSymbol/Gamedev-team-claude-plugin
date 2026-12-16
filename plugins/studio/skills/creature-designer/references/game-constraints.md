# Game constraints a creature spec must satisfy
Read when: sizing collisions/navigation, defining attacks and weak points, budgets, LOD, network limits.

## Collision and hit detection
- Movement collider: one capsule (or the NavMeshAgent cylinder), radius and height in metres; the
  visual may overhang (caps, sleeves) but the capsule decides doors and corridors.
- Hitboxes: few primitives on bones (capsules/spheres/boxes), named per zone: `Body`, `WeakPoint`,
  `Limb_*`. Weak point = explicit zone with its own multiplier (game-designer) and a visual cue.
- Static creatures: convex collision hulls in the FBX (`UCX_` prefix convention) within the category budget.

## Navigation (Unity AI Navigation 2.x)
- Agent type per size class: radius, height, step height, max slope. One bake per agent type: fit
  creatures to shared size classes with level-designer, avoid a new type per creature.
- Door fit: a creature that must path through the smallest door class needs radius ≤ (clear width / 2
  minus margin) and height ≤ clear height, or a squeeze animation/rule. Read door sizes from the level kit.
- Sessile creatures do not path; floaters still use a ground agent with a visual hover offset.

## Attacks and telegraphs
- Each attack = anticipation (telegraph) → active (hit frames) → recovery. Telegraph exceeds human
  reaction (~0.25 s) plus the player's response action: default ≥ 0.4 s melee, longer for heavy hits.
- Telegraph visible at the attack's range: big shape change + glow/sound cue, distinct per attack.
- Per attack: range (m), telegraph / active / recovery frames at the project frame rate (e.g. 30 fps),
  cue (pose/glow/VFX/audio), root-motion distance, interrupted by (light, damage, stagger).
- Timing ranges by role, hit reactions, hitbox/hurtbox layout, boss phases:
  `references/combat-readability.md`.
- Tie every attack and state to a behaviour ID in the game-designer spec; define each state's
  movement, attacks and exit before freezing.

## Budgets (technical-artist signs `.team/specs/art/tech-art-budget.md`)
- Tris per LOD from the brief; typical ratios LOD1 ≤ 45 %, LOD2 ≤ 20 % of LOD0 (starting proposal).
- Bones (starting proposal, Generic PC/console): boss ≤ 64 deform, elite ≤ 48, grunt ≤ 40, minion ≤ 20
  or none (shader motion); Humanoid and mobile columns in references/unity-rig-plan.md; ≤ 4 influences.
- Count on screen: many minions (20+) → no skeleton or ≤ 20 bones, 1 material, LODs.
- Materials ≤ 3 per creature; textures sized by screen coverage (e.g. 1024² hero body, 512² minions).
- Mobile tiers, root motion, ragdoll, face and LOD bone subsets: `references/unity-rig-plan.md`.

## LOD and distance
- Switch distances from screen-height percentage; silhouette and glow must survive the last LOD;
  tiny parts (beads, threads) may vanish only if readability tests still pass.

## In-engine proxy before freeze (DREDGE, 80.lv 2023; Level Design Book)
- Ask unity-developer or level-designer for a proxy: merged spheres/capsules at real size with the
  planned capsule and agent, in a test arena with the smallest door class and tightest corridor.
- Check: size feel next to the player, turning in the tightest corridor without clipping walls
  (defect G-TURN), fit in the planned conditions (shallow water, darkness, fog), read distance.
- Expect change: DREDGE reports very few monsters survived their first iteration once played; budget
  one proxy round before freezing the spec, not after modeling.

## Multiplayer (host- or server-authoritative AI)
- Prefer in-place clips + server-driven movement; root motion only for short committed moves (lunges).
- Gameplay-relevant animation events (hit frame) also exist as data (normalised time) for the authority.
- States readable from a replicated state ID (Idle/Advance/Attack/Weakened/Dying) without exact pose sync.
- See `studio:domain-multiplayer` for authority and latency trade-offs.

## Sources
- https://docs.unity3d.com/Packages/com.unity.ai.navigation@2.0/manual/NavigationWindow.html (agent radius, height, step, slope)
- https://docs.unity3d.com/Manual/FBXImporter-Rig.html (Generic/Humanoid, skin weights)
- https://www.gamedeveloper.com/design/enemy-attacks-and-telegraphing
- https://www.gamedeveloper.com/game-platforms/designing-for-difficulty-readability-in-arpgs
- https://80.lv/articles/tidal-terrors-designing-the-monsters-of-dredge/ (in-game blockouts, 2023)
- https://book.leveldesignbook.com/process/combat/enemy (test arena, prototype, playtest)
