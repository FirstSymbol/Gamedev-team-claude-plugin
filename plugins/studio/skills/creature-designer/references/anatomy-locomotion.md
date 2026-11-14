# Functional anatomy and locomotion for invented creatures
Read when: deciding body plan, support, joints, ranges of motion and how the creature moves.

## Function first (answer in the spec)
1. What does it do in play (ambush, guard, swarm, ranged, static spawner)? Form follows that job.
2. What holds it up? Support points on the ground, attachment to walls/ceiling, or an explicit
   anomalous rule (floats, hangs on threads). State the rule; players accept magic if it is consistent.
3. Where is the mass and the centre of gravity (COG)? COG sits over the support polygon in idle; for
   floaters, a visual anchor (core, hood) explains where the force acts.
4. What bends, what is rigid? List joints with axis and range; rigid plates/shells do not deform (cheap).
5. What moves it? Tissue logic: contractile cords, hydraulic swelling, growth, pulled threads.
6. What breaks or is vulnerable? Weak points follow anatomy (exposed core, joints, nodes).

## Scale and mass
- Square-cube: double the size → ~8x mass, ~4x bone/muscle cross-section. Large walkers need
  column-like legs under the body (elephant logic), short strides, slow turns; small ones can be
  spindly and fast.
- State scale against the player character (e.g. 1.8 m). From ~1.4x player height, avoid thin
  load-bearing limbs unless the creature does not bear weight (floats, is rooted).

## Joints and ranges of motion (start values, tune per clip)
| Joint type | Real analogue | Typical ROM | Rig hint |
|---|---|---|---|
| Hinge | knee, elbow, insect leg | 0-150° one axis | IK + pole, limit rotation |
| Ball | hip, shoulder | cone ~90-120°, twist ±45° | twist bone if > 60° twist |
| Saddle/condyloid | wrist, jaw base | 2 axes ±30-60° | two-axis limit |
| Segmented chain | tail, tentacle, root | 10-25° per segment, sum gives curl | spline IK, 5-8 bones |
| Plate/flap hinge | gill, wing case, chest flaps | 0-70° | single bone, constant-speed open |
| Soft mass | slime, fungal body, belly | volume-preserving squash ±5-10 % | shape keys/shader, not bones |

## Locomotion modes (one primary, at most one secondary)
| Mode | Reads as | Animation cost | Fits |
|---|---|---|---|
| Walk/run (2-4+ legs) | animal/human | high (foot contacts, IK, turns) | elites with legs |
| Crawl/drag (arms pull body) | wounded, wrong | medium: root slide + arm cycle | horror minions |
| Slither/undulate | snake, worm, roots | medium: spline-IK wave, in place | tendrils, root chains |
| Float/glide (no contacts) | ghost, anomaly | low: idle sway + lag | haunters, hollow figures |
| Sessile (rooted, reaches) | plant, fungus, turret | low: reach/retract chains | spawners, boss nests |
| Swarm (many small) | insects, spores | per unit cheap, shader motion | minions without skeleton |
| Wall/ceiling crawl | spider, gecko | high (surface alignment) | only with level-designer + nav support |
- Gait timing: stride period grows with leg length (bigger = slower cycle); duty factor ≥ 0.5 for a walk.
- Take speeds from game-designer (m/s); cycle length = stride length / speed.

## Cheap motion patterns
- Floating or sessile creatures stay cheap: most motion in shader (cloth lag, breathing, pulsing) and
  shape keys; bones only for parts that change pose (flaps, caps, roots).
- Floaters still need a ground NavMesh agent with a visual hover offset.
- Swarms and many-on-screen minions: no skeleton, vertex-shader motion, one material.

## Tissue logic for the modeler
Cords and tendons run along the direction of pull; masses bulge where they contract; plates overlap
toward the direction of travel; growth radiates from a source and thins outward; damaged areas show the
inside (void, armature, glow) unless the content rules allow anatomy.

## Sources
- https://www.creativebloq.com/art/digital-art/pro-artists-reveal-how-they-design-imaginary-creatures-that-feel-believable (function-first design)
- https://tdl-ir.tdl.org/handle/1969.1/151724 (comparative vertebrate anatomy for digital creatures; Texas A&M thesis)
- https://en.wikipedia.org/wiki/Square%E2%80%93cube_law
- https://en.wikipedia.org/wiki/Gait (duty factor; verify specifics)
