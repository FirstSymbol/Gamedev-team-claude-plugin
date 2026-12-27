# From a recording to a clip on your character (`atlas_clip.py`)

Runs in Blender on a scene with your rig: a humanoid with one bone per limb segment (Mixamo, UE, Unity Humanoid, VRM, own names). Leg IK that targets
the foot bones is fine. A Rigify control rig is refused: run on the plain deform skeleton. Works on a copy or with `--save`; the source file is untouched.

## Commands
```
blender -b hero.blend -P atlas_clip.py -- --armature Rig --clip M2_G04 --name A_SpinKick --save out/spin.blend
blender -b hero.blend -P atlas_clip.py -- --armature Rig --clip 02_01 --loop --name A_Walk --save out/walk.blend
blender -b hero.blend -P atlas_clip.py -- --armature Rig --bvh own_mocap.bvh --first 30 --last 210 --stand 5 --save out/own.blend
blender -b hero.blend -P atlas_clip.py -- --armature Rig --source ImportedMocap --save out/fbx.blend
```
In a live scene: `sys.path` + `import atlas_clip; atlas_clip.run(armature="Rig", clip="02_01", loop=True)`. The scene's frame rate is kept (`--fps` sets it).

| Option | Meaning |
|---|---|
| `--first --last` | part of the recording, its own frames from 0. Cut from the wind-up to the settled pose, not only the fast part |
| `--loop`, `--cycles N` | finds the stretch that closes best, takes out the seam evenly, plants the feet across the seam |
| `--travel keep\|belt\|root` | hips travel (default) · in place, the constant speed removed (default with `--loop`, `ground_speed` in the report) · travel on the root bone |
| `--rate 1.2` | plays the recording faster. Above about 1.3 re-block the wind-up instead |
| `--mirror`, `--face keep` | swap sides · keep the recorded heading (default: starts facing forward, -Y in Blender) |
| `--feet free` | no locking: skating, crawling on the belly, swimming |
| `--curl 15` | relaxed finger bend; hands are not solved |
| `--stand F` | a frame where the person stands straight: for a foreign BVH whose zero pose is bent (hunched or twisted trunk in the result) |
| `--roles`, `--source-roles` | JSON `{"thigh.L": "bone"}` when the name search misses |

## What it does
1. Every segment is matched by its direction from an upright person, so T-pose or A-pose, bone rolls and names do not matter. Recordings of `M1_`, `M2_`
   have a twisted zero pose; their neutral pose is measured from their own movement (`accad_neutral.json`).
2. The hips follow the recording in leg lengths, heights from the recording's own floor.
3. Contacts: a foot is planted while its lowest part is near the floor and slow. The planted heel, sole or ball stays still, one heading per step unless
   the foot really pivots, the sole level, the toes flat under a raised heel; the correction fades in the air. Knees bend where the recorded ones do.
   The hips sink a little (`hip_drop_mm`) when a leg would not reach.
4. A body that lies, kneels or rolls is lifted out of the floor (`body_lift_mm`); hands that would go under it bend up.
5. The written clip is read back: `feet` = slide of the stillest point of the touching patch per frame, sink, float (mm for a 0.9 m leg).

## Read the report
- `ok: false` + `problems`: fix or choose another part. `notes` name missing bones, weak loops, a stride too long for the rig, credits.
- `contacts`: planted frames per side, with a height when the foot stands on a step. Markers `LFootDown` ... are on the action.
- `loop.end_difference` above about 0.35: the person never repeated the pose; another part, `--cycles 2`, or a crossfade by hand.
- `ground_speed` (m/s) belongs into the locomotion blend; the game must move the capsule with it.
- `clip_check.py` afterwards counts pivots and small repositioning steps of combat recordings as `foot_slide`: open the close-up in the sheet, a turning
  ball is right, a drifting one is not. A kick or roll is a `shot`: pass `--kind shot`.

## After the transfer
1. Look at the sheet and the silhouettes from the game camera. Raw capture is even and small: push the wind-up and the end pose, cut dead time, hold the
   key pose 2 to 4 frames, let the hit frame be the clearest one.
2. Edit on a layer: hips first, then chest, arms, head. Keep the planted frames; re-check the feet after moving the hips.
3. Hands: prop or weapon pose first, then arms by IK to it, then fingers (`hands-props.md`). Recorded wrists were empty.
4. Join two recordings where the same foot is planted and the hips move the same way; blend 0.15 to 0.3 s; never blend a planted foot into a flying one.
5. A character of other mass: slow the recovery, not the hit; lower the hips; wider base. Short legs: shorten the stride or raise the cadence.

## Limits (measured on 18 recordings, two box figures, 30 fps)
- Clean on 16: walk, jog, run, side steps, turn, stairs, crawl, kicks, two spinning kicks, a form, a combination, sword swings, cartwheel, a low turn.
- Weak: going down to the belly (`M1_A08`) and getting up from the floor (`111_06`): feet slip 3 to 4 mm per frame while the weight changes between
  feet and hands. The report says so (`ok: false`). Fix those moments by hand.
- One person at a time; partners of a two-person recording need a shared start that this tool does not keep (`--face keep` helps with the heading only).
- Long steps on short legs, high heels, digitigrade legs: check the knee and the hip drop. Not a creature retarget.
- No fingers, no face, no props, no soft parts.

## Sources
- Own tests on 27 Dec 2026 (Blender 5.3.1) with recordings of the CMU database and ACCAD; hinge axes of the ACCAD people agree within 0.3 deg over 113 to 1007 frames.
- Contact reading: `doc gait 1` to `4`; loop cutting: `doc pace`; transfer to other proportions: `doc avatar`.
