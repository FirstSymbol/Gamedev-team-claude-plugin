# Game animation principles: responsiveness, weight, readable poses at gameplay distance
Read when: blocking or polishing any gameplay clip (attacks, hits, jumps, idles, interactions), or
when a clip is called floaty, sluggish, unreadable or stiff.

## The game twist on the 12 principles (Cooper, Game Anim, excerpt 2019)
| Principle | Game rule |
|---|---|
| Anticipation | the central trade-off: too little windup = weightless hit, too long = unresponsive. Player moves: minimal windup; enemy telegraphs: longer so the player can read and dodge; bigger attack = longer windup (risk/reward) |
| Follow-through, overlap | parts arrive at different times; follow-through must never hold control - mark the frame where input returns, let the tail play only if no input comes |
| Slow in / slow out | instant full speed reads weightless; weapons: fast in, slow out, weight in the recovery |
| Timing | speed = distance / time: a punch posed over 2 frames reads faster than over 5; runs lean and push off, never full speed on frame 1 |
| Exaggeration | "plus" poses beyond real life so they read from gameplay cameras; keep the level consistent project-wide |
| Squash and stretch | engines rarely scale bones; fake it with limb extension on take-off/landing; confirm scale curves are wanted before keying scale |
| Arcs | limbs on arcs; deliberate breaks (head snap on impact) add force; perfect arcs read floaty |
| Secondary action | breathing, cloth, faces via additive/partial layers, never muddying the primary read |
| Staging, appeal | gameplay has no fixed camera: clear silhouettes, simple poses, distinct per character |
| Solid drawing | volume, centre of mass and balance read from every angle |

## Attack and action structure (gameplay frames, 30 fps)
- Split every one-shot into phases in the clip table: anticipation (windup) → contact/active →
  recovery; mark `OnHitStart`/`OnHitEnd`, `CanCancel`/`InputReturn` as pose markers (events.json).
- Durations come from game-designer stats; animation fits the frames, not the reverse. If a pose
  cannot read inside the given frames, report it with a frame strip instead of stretching the clip.
- Contact poses: hold 1-3 frames of the strongest pose at impact (hit-stop is code, not animation;
  confirm with unity-developer).
- Hits/reactions: direction-specific (front/back/left/right) only if the spec lists them; one
  strong lean away from the hit within 2-4 frames reads better than a long wobble (starting point).
- Idles: low amplitude (breath as chest/spine rotation of ~1-2°, no scale keys; starting point),
  2-4 s loops, no pose that looks like an action start (players read it as a telegraph).

## Readability at gameplay distance
- Key poses pass a black-silhouette test at the spec's gameplay distance and camera height: limbs
  separated from the torso on the action's main beat, line of action clear.
- Read test by script: render the key frames in black fill (`look` frames or headless PNG) at the
  distance; compare the anticipation and contact silhouettes - they must differ visibly.
- Telegraphs: colour/VFX tells are technical-artist/game-designer; the pose alone should still read.
- First person: camera-relative readability (weapon top and right side in view), no motion that
  fills the screen centre during aim (`studio:hardsurface-designer`, fps-viewmodel; references/weapons-fp.md).

## Weight and contact
- Heavier = longer anticipation, slower acceleration, bigger settle; light = quick in, small settle.
- Landing: compress (hips down) 2-4 frames after contact, then recover; no knee pop (check the
  knee angle curve for a spike).
- Feet planted during contact frames: foot bone world position change < 2 mm per frame (script check;
  references/locomotion.md).
- Centre of mass over the support base in holds; off-balance only on purpose (stumble, lunge).

## Blocking workflow for game clips
1. Poses first (pose-to-pose; Cooper notes games favour it because clips get revised or cut): start,
   anticipation, contact, recovery, end = Idle pose.
2. Stepped/Constant interpolation review with the frame strip; fix silhouettes.
3. Splines (Bezier), then arcs and overlap; offset child bones 1-3 frames for follow-through.
4. Numbers: loop seam delta, contact foot drift, event frames, clip length vs spec.

## Beginner mistakes
- Long anticipation on player actions → "laggy controls" reports; shorten windup, move weight to recovery.
- Everything moving and stopping on the same frame → robotic; offset parts.
- Even spacing between keys (linear feel) → no weight; add ease and holds.
- Poses designed in the side view only → unreadable from the gameplay camera.
- Recovery that locks input to its end → feels sluggish; give an input-return frame.
- Polishing before the timing is approved by game-designer → rework.

## Sources
- https://www.gamedeveloper.com/production/the-12-principles-of-animation-in-video-games (Jonathan Cooper, Game Anim excerpt, 2019)
- https://gdcvault.com/play/1020049/Animation-Bootcamp-An-Indie-Approach (David Rosen, GDC 2014, free: few keys + procedural blending)
- https://gdcvault.com/play/1021790/Animation-Bootcamp-Refining-A-Mechanic (Mike Bithell, GDC 2015, free: character from mechanics)
- https://gdcvault.com/play/1025038/Animation-Bootcamp-Animation-Isn-t (GDC 2018, free: animators + tech)
- https://studio.blender.org/training/character-animation/ (Blender Animation Workflow chapter, free lessons)
