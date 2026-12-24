# First-person weapon and arms rigs, FP clips, camera sync, events for Unity
Read when: rigging a weapon/gadget from a hard-surface spec, FP arms, or authoring
fire/reload/raise/ADS/inspect clips.

## Rig layout (one authoring armature per weapon, Generic)
```
FP_Root (at camera eye, no weights)
|- Camera            (deform flag on, no weights: exports camera motion)
|- Arm chain L/R     UpperArm -> LowerArm -> Hand -> fingers (same names as the third-person arm chain)
\- Weapon_Root       (origin = the spec's right-hand grip socket, e.g. SOCK_GripR)
   \- Part_<Name>    one bone per moving part (Part_Mag, Part_Bolt, Part_Trigger, ...), rigid weight 1.0
CTRL_Hand_IK_L/R, CTRL_Pole_L/R, CTRL_Weapon    (use_deform=False)
```
- Hands IK to targets that follow `Weapon_Root` via Child Of (influence keyed); on reload the left
  target switches to `Part_Mag` and back (key influence on whole frames; bake before export).
- Parts: pivots and axes exactly as the spec table; limit constraints = spec ranges.
- Camera bone: small motion only (starting point: reload sway <= 1°, <= 1 cm; fire kick separate);
  unity-developer applies it additively to the real camera and it obeys the camera-shake setting.

## Export choice
- One weapon: one Generic FBX with arms + weapon bones and all clips - simplest sync.
- 3+ weapons: arms FBX + weapon FBX exported from the same armature with identical clip names/frames;
  Unity plays both in sync (unity-developer decides); arms clips must not depend on weapon-only bones.
- Export per unity-export.md (deform bones only, baked actions, no leaf bones); `Camera`,
  `Weapon_Root`, `Part_*` carry the deform flag so they survive - confirm after the Unity import.

## Clips (30 fps unless the spec says; durations from game-designer stats)
| Clip | Loop | Notes |
|---|---|---|
| `A_<Wpn>_Idle` | yes | breathing <= 2 mm; first = last pose (delta < 1e-4) |
| `A_<Wpn>_Fire` | no | frames = 1 / fire rate (e.g. 8 shots/s → 0.125 s ≈ 4 frames); bolt <= 3 frames; event OnShot at f0 |
| `A_<Wpn>_Reload` | no | frames = reload time × fps (1.8 s → 54); OnMagOut, OnMagIn, OnReady at spec frames |
| `A_<Wpn>_Raise` / `_Lower` | no | length from the equip-time stat |
| `A_<Wpn>_ADS_In` / `_Out` | no | end pose puts the sight socket on the camera axis (spec ADS frame) |
| `A_<Wpn>_Sprint`, `_Inspect` | loop / no | only if the spec lists them |
- Code time-scales clips when stats are tuned (e.g. reload 0.8-3 s): also report events as normalized times.

## Events for Unity
- Mark events as pose markers in each action; Blender's FBX export does not turn them into Unity
  AnimationEvents (exporter has no marker code; bake-compress-events.md). Write `<asset>.events.json` (clip, frame, normalized time,
  name) next to the rig report; unity-developer applies them via `ModelImporterClipAnimation.events`
  in an import postprocessor.
- Event names come from the spec (e.g. `OnShot`, `OnMagOut`, `OnMagIn`, `OnBolt`, `OnReady`); audio
  direction maps sounds to them.

## Third-person sync (others see the TP body)
- TP body holds the world model on the right hand; left hand via Animation Rigging Two Bone IK to the
  left grip socket (Multi-Parent for holster vs hand) - Unity side, unity-developer. Provide TP
  upper-body clips with the same names.

## Checks before handoff
- Grip: collect first-person shooter references BEFORE posing and compare from the player's eye. Forearm comes
  from the lower corner, back of the hand and knuckles visible, fist closed and firm, hand large in frame,
  crosshair free. Contact numbers only guard; the picture decides. Show it textured before engine import.
- Held part slides in a film: measure the hand-to-part offset in the clip data first; `Camera.Render` captures can
  draw skinned hands one frame late (`forceMatrixRecalculationPerRender` for the capture).
- Pose differs in game: diff every bone against an offline-posed copy before changing the clip; a later stage
  (joint limits, IK) may rewrite it.
- Hand-to-grip distance (Hand bone tail vs grip sockets) <= 2 mm on Idle/Fire/ADS frames; mag in hand
  during the swap <= 2 mm from the palm.
- No vertex closer to `Camera` than near clip + 0.01 m on any frame (print min distance).
- ADS end frame: sight socket projected within 1 px of screen centre at 1920×1080 and the spec FOV.
- Clip frames, loop flags, events and durations match the spec; part ranges never exceeded.
- On-screen gate (G-405): on every key the held item and contact point project inside the camera
  frustum; hand/item screen cells, item side-on angle, strike travel in px and a clear contact ray
  are asserted numerically; a pose auto-search includes every screen gate in its cost (else it fixes
  collisions and breaks readability). Depth/overlap/reach pass for off-screen actions.
- After an optimizer rewrites curves compare per-key angular steps old vs new per bone (G-393).

## Sources
- https://xandev133.github.io/2024/10/19/rigging-fps-arms.html (camera as exported bone, combined arms+gun rig)
- https://xandev133.github.io/2024/01/10/rigging-a-gun-in-blender.html (gun part bones)
- https://kinemation.gitbook.io/fps-animation-pack-unity/tutorials/retargeting-animations (weapon bones must match)
- https://blog.unity.com/games/advanced-animation-rigging-character-and-props-interaction (weapon bone, IK targets, Multi-Parent)
- https://docs.unity3d.com/Packages/com.unity.animation.rigging@1.3/manual/constraints/TwoBoneIKConstraint.html (Unity 6.0 ships 1.3.1; registry has 1.4.x; read the project's manifest)
- https://docs.unity3d.com/ScriptReference/ModelImporterClipAnimation-events.html
