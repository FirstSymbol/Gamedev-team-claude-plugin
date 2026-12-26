# Clip quality: measure an animation clip, then look at it
Read when: a clip is finished, baked, retargeted, imported or sent back as "looks wrong", and before any
handoff of an FBX that carries animation. Numbers find broken motion. Only the picture finds dull motion.
Do both, in this order. Scripts: `clip_check.py`, `clip_sheet.py` (biped or four legs, any scale).

## Commands
```
python <scripts>/run_in_blender.py --blend rig.blend <scripts>/clip_check.py -- --rig GAME_RIG --action A_Hero_Walk --out walk.json
python <scripts>/run_in_blender.py <scripts>/clip_check.py -- --file hero_walk.fbx --all --out hero.json
python <scripts>/run_in_blender.py <scripts>/clip_sheet.py -- --file hero_walk.fbx --all --out sheets/hero.png
```
1. Check the action in the .blend while you work.
2. Check the exported file again with `--file` (.fbx .glb .bvh .blend, headless only). The file is what ships.
3. Open the sheet PNG and look at it. The GIF beside it plays at the clip's true speed.

- `--show-map` prints the bone roles. Run it first on an unknown rig. Wrong or missing role: `--map roles.json`
  with `{"thigh.L": "bone", ...}` (thigh, shin, foot, toe, upperarm, forearm, hand per side; pelvis, chest, neck,
  head; `front_thigh`, `front_shin`, `front_foot` for four legs).
- `--kind loop|shot`: give it when the name does not say it. A wrong kind skips or invents the seam checks.
- `--contacts` `{"L": [[1, 17]], "R": [[18, 33]]}` or pose markers `LFootDown` / `LFootUp`: planted phases you
  authored. Give them whenever you know them; otherwise they are guessed from height and speed.
- `--floor Z` when the character does not stand on 0. `--leg-m 0.9` when the scene is not in metres.
- `--fps` when the scene rate is not the clip rate. `--view YAW PITCH` or `--camera NAME`: the game view of the sheet.

## Read the output
- Exit 0 and one `@@JSON@@` line. `ok` is false when a clip has a FAIL. A clip has `verdict`, `findings`
  (check, value, limit, frame, bone, `also` = other places, advice), `passed`, `not_checked` with the reason.
- FAIL: fix it, or show on the sheet that it is meant. WARN: look at that frame on the sheet, then decide.
- `not_checked` is not a pass. Say in the handoff what was not checked.
- `info` has the ground speed (`speed_mps`), stride and cadence. Write `speed_mps` in the clip table: the
  character must move at this speed in the engine.
- Lengths are judged on a 0.9 m leg and printed at the size of the character.

## Fault -> cause -> fix
| Check (WARN / FAIL) | Usual cause | Fix |
|---|---|---|
| `foot_slide` (21 / 45 mm per stance) | foot follows the hips; uneven ground speed | key the IK target on the first and last support frame; same ground speed on every support frame |
| `floor_penetration` (10 / 22 mm), `floating` (12 / 25 mm) | hips too low or high; wrong floor | move the hips, then the IK target; check `--floor` |
| `foot_gap` (9 / 25 mm) | IK target out of reach; stray location keys | lower the hips; keep hip to ankle under 0.99 of the leg |
| `hinge_backward` (4 / 12 deg) | pole target behind the knee | pole in front of the knee, behind the elbow; small bend in the rest pose |
| `hinge_off_axis` (22 / 33 deg) | shin or forearm turned sideways | key the hinge on one axis; turn the upper limb |
| `joint_pop` (5 / 8 deg) | IK at full stretch | lower the hips 1-2 % of the leg, or soft IK |
| `rotation_jump` (25 / 55 deg in a frame), `key_flip` | Euler wrap, opposite quaternion signs | discontinuity (Euler) filter; other rotation order |
| `spike` (4.5 / 9 deg) | one key off its curve | delete that key; look at the neighbour bones |
| `stuck` (1 / 2 frames) | repeated keys, stray last key, dead hold | delete the repeats; end the range earlier; let a hold drift 1-3 % |
| `linear_spacing` | linear keys | ease with Bezier keys; put breakdowns off the half-way point |
| `loop_key` | closing key missing | see the loop rule below |
| `loop_pop` (1 / 4 deg), `loop_speed` (4 / 10 deg per frame) | last pose or its speed differs from the first | copy the first pose to the last key; cyclic curves, equal end tangents |
| `root_drift` (9 / 27 mm per cycle) | slope left on root or hips | in-place clip: end where it starts |
| `scale_keys` (0.5 / 4 %) | scale channels baked in | delete them unless squash is wanted |
| `balance` (18 / 55 mm outside the feet) | hips do not answer the pose | move the hips over the standing foot, or add a step |
| `fall_time` (1.6 / 2.5 x gravity) | height and air frames chosen apart | air time = 2 * sqrt(2 * height / 9.81) |
| `gait_speed`, `step_timing` (8 / 14 % of the cycle) | wrong cycle length; a limp | change cycle or stride; put the second contact at half of the cycle |
| `hip_path`, `arm_leg_phase`, `foot_roll` | hips bob once per cycle; arm with its own leg; toe first | hips twice per cycle; shift the arm half a cycle; land on the heel |
| `twinning`, `overlap`, `timing` | both arms alike; parts peak together; no settle | offset one side 2-4 frames; each part 1-2 frames after its parent; 6-15 frames to settle |

Fix order: loop key and range, contacts, hips, limbs, spikes, then style. A foot fix moves the knee: check again.

## Loop rule
- Key the first pose again on the last frame. The ACTION range includes that key: a 32-frame cycle is keyed and
  exported 1..33. Only the scene's playback range stops at 32.
- The FBX exporter writes the action's manual range. A range of 1..32 loses the closing key and the seam jumps:
  `loop_key` FAIL on the re-imported file. This was tested both ways.

## Look at the sheet
1. Side row: is each pose clear? Silhouette row: can the action be read in black?
2. Arcs: smooth curves. Dots close together = slow, wide = fast. A corner = a pop. Even dots all along = lifeless.
3. Graphs: hips up and down twice per walk cycle; no lone peak in the joint angles.
4. Close-ups: is the ringed place a fault or wanted?
5. GIF: feet must stay on their squares. Does the body have weight, does anything move only because it must?

## Craft numbers
- Walk: hips lowest with both feet down (5-10 % of the cycle), highest at mid-stance (30 %). Run: the opposite.
- The knee bends twice per walk cycle: about 14 deg at 15 %, about 62 deg at 73 %. One bump reads as fake.
- Walk step = 0.575 * v^0.49 m, run step = 0.43 * v^0.83 m, cadence = 60 * v / step (v in m/s, adult).
- Hips move up and down 0.028 * v m in a walk: 34 mm at 1.2 m/s. Toe-off at 62 % of the cycle.
- Speed must fit the ground: people notice about +2.8 % or -1.6 % on a floor with a grid, and 21 mm of slide per step.
- Jump 0.3 m high = 0.50 s = 15 frames at 30 fps. Gravity looks right from 9.0 to 12.7 m/s2.
- Idle: one breath 3-5 s; hips sway a few mm; feet do not move.

## Limits
- Weak faults are often missed: a pass means "nothing broken that an eye would catch at once", not "good".
- A two-frame knee pop next to heel strike and unequal steps can pass. Look at the joint graph.
- Forward slide in an in-place walk: the ground speed comes from the feet themselves, so a slide of one foot can be
  reported as a smaller slide (WARN) of the other. Check both feet, or give `--contacts`.
- Without a foot mesh the sole is guessed: `floor_penetration` is not judged unless `--floor` is given.
- Kneeling counts as support, hands, seats and walls do not: `balance` can FAIL on a character that leans on something.
- Rolls, falls and deaths: foot checks see the lying body. Judge those lines on the sheet.
- Animals: `foot_gap` also fires when the hoof is a free IK bone that the leg does not reach and the skin hides it.
- Limits are for realistic motion. A stylised clip may break `fall_time`, `gait_speed`, `hip_path`: write down why.
- The skin is not measured: look for torn or crossing body parts on the sheet. Faces, fingers, cloth and props are
  not judged either.

## Sources
- https://pmc.ncbi.nlm.nih.gov/articles/PMC5922232/ (walking: angles, hip path, cadence)
- https://doi.org/10.6084/m9.figshare.4543435 (running)
- https://pmc.ncbi.nlm.nih.gov/articles/PMC10692332/ (second source for walking)
- https://mprazak.info/assets/sca2011.pdf (visible foot slide)
- https://publications.ri.cmu.edu/perceptual-metrics-for-character-animation-sensitivity-to-errors-in-ballistic-motion (visible gravity errors)
- https://arxiv.org/html/2407.02272v2 (how far metrics agree with people)
- https://www.ianxmason.com/100style/ (idle, arms, head)
