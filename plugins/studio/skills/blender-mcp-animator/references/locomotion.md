# Locomotion sets: cycles, blend-friendly timing, starts/stops/turns, foot sync, root motion
Read when: authoring idle/walk/run/strafe/turn/start/stop clips, a blend tree reports foot sliding
or foot crossing, or the root-motion vs in-place choice is open.
Gait physics (stride, cadence, duty factor, Froude speeds, quadruped footfall order) is designed in
`studio:creature-designer` (body-plans-gaits); this file turns that plan into clips.

## Clip set by tier (take the tier from the spec's clip table)
| Tier | Clips | Unity use |
|---|---|---|
| Minimal | Idle, Walk_F, Run_F (in place) | 1D blend by speed; turning by code rotation |
| Standard | + Walk/Run_B, _L, _R (+ diagonals if the 2D blend shows crossing), Start_F, Stop_F_LFoot/_RFoot, TurnInPlace_L90/_R90/_180 | 2D blend tree (direction × speed), turn clips by angle |
| Full | + pivot/plant turns (Run_Turn180), starts by angle (0/90/180 L/R), Sprint, Crouch set, slope/stair variants | needs root motion or motion warping; agree with unity-developer |
Naming: `A_<Asset>_<Gait>_<Dir>` (e.g. `A_Grunt_Run_F`); every clip lists speed m/s in the table.

## Cycle rules (blend-space friendly)
- One cycle = 2 steps (L contact → R contact → L contact); first frame == last pose, the action range
  includes the closing key (animation.md).
- Same phase in every cycle of one blend: e.g. left-foot contact at normalized time 0.0, right at
  0.5. Unity blend trees sync normalized time, so mismatched phases cross feet mid-blend.
- Same step count per cycle across the blend (all 2-step). Different cycle lengths are fine; Unity
  time-normalises them, but the phase marks must line up.
- Speed per clip: `speed = stride_length / cycle_time` (stride = distance covered in one full
  cycle). Measure stride from the clip (planted foot displacement relative to the body) and print it;
  feed that number to unity-developer/game-designer, not a guess.
- Mark contacts as pose markers (`LFootDown`, `RFootDown`) - they drive footstep events and sync.
- Strafes: hips and feet face the move direction differently per clip; keep the torso facing the
  aim direction consistent across clips so 2D blends do not wobble.
- Backward clips: not reversed forward clips (weight shifts reverse wrong); author them.

## Starts, stops, turns
- Start: from the Idle pose, push off on a defined foot, end on the cycle's phase 0 pose (so the
  cycle can take over at its time 0).
- Stop: two variants by which foot is planted when the stop triggers (LFoot/RFoot); end exactly on
  the Idle pose; settle 6-12 frames (starting point; heavier = longer).
- Turn in place: 90/180 by angle; feet step (no pivot on the spot unless the design is mechanical);
  total root yaw exactly 90.0°/180.0° (print it); end in Idle.
- These clips need root motion (or in-place + code that replays the same displacement curve).

## Root motion vs in-place (decide per clip set with unity-developer; default in place)
| | In place (code-driven displacement) | Root motion (data-driven) |
|---|---|---|
| Control | precise, responsive (arcade feel) | heavier, can feel sluggish |
| Look | foot sliding when speed ≠ clip speed | grounded, little sliding |
| Networking | simple: authority moves a capsule | displacement must be reproduced/synced |
| Clips | cycles; turns/starts by code | starts, stops, turns, attacks with travel |
Holden (2021) lists ways to reconcile: adjust the character toward the simulation with a damper
(rotation slower), clamp the deviation, edit clip playback speed to match, foot locking as a last
resort. Feed whichever is chosen in the clip table.
- Root motion in the clip: animate the `Root` bone on the ground plane (XY in Blender), body relative
  to it; Unity Generic root node `Root`; Humanoid derives it from the body (references/humanoid-retarget.md).
- In-place cycle extracted from a travelling one: subtract the root's linear motion, keep vertical
  bob in the hips; print residual root drift per cycle (< 1 mm).

## Foot checks (script; run per clip before export)
- Contact drift: during frames between `FootDown` and lift-off, the foot bone's world position
  (root-motion clip) or position + clip speed × t (in-place clip) changes < 2 mm/frame.
- Foot through ground: lowest foot point >= -5 mm on contact frames (ground at z = 0).
- Knee pop: knee angle curve has no spike > 10° frame-to-frame near full extension.
- Cycle seam: max bone delta first vs last < 1e-4; root speed at the seam continuous.
- Print a table: clip, frames, speed m/s, stride m, contact frames L/R, max drift mm.

## Unity import facts to state in the handoff (technical-artist applies)
- Loop Time + Loop Pose for cycles; trim so first/last frames match (Unity manual).
- Root Transform Rotation / Position Y / Position XZ: "Bake Into Pose" per component; Based Upon
  Original/Root Node (Generic) or Body Orientation/Center of Mass/Feet (Humanoid).
- Mirror (Humanoid only) can create L/R variants; Generic needs authored mirrors.
- Runtime foot IK and terrain adaptation are unity-developer's (Animation Rigging); deliver clean
  flat-ground clips.

## Beginner mistakes
- Walk and run with different contact phases → feet cross in the blend.
- Clip speed not measured → sliding at every speed the code uses.
- Stops that end off the Idle pose → pop on the transition.
- Turn-in-place yaw 87° instead of 90° → characters drift off their facing over time.
- Root motion on the armature object instead of the `Root` bone → lost in Unity.

## Sources
- https://theorangeduck.com/page/code-vs-data-driven-displacement (Holden, 2021: displacement trade-offs, adjustment, clamping)
- https://www.gdcvault.com/play/1023280/Motion-Matching-and-The-Road (Clavet, GDC 2016, free: starts/stops/turns from long takes)
- https://www.gdcvault.com/play/1015614/Animation-Driven-Locomotion-for-Smoother (Anguelov et al., GDC 2012, free: locomotion limits shape paths)
- https://runevision.com/tech/locomotion/ (Johansen 2009: cycle analysis of speed, footfall timing; thesis PDF)
- https://docs.unity3d.com/Manual/class-AnimationClip.html (Loop Pose, Root Transform Bake Into Pose, Based Upon, Mirror)
- https://docs.unity3d.com/Manual/RootMotion.html
