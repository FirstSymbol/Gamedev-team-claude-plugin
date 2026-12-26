# Gait data and gait_clip.py
Read when: you author a walk or a run on a two-legged humanoid, time an attack or an idle, or judge a walk that looks wrong.

## Which way
- Walk or run, straight ahead, human legs: run `gait_clip.py`, then edit the clip. Do not key it from memory.
- Digitigrade, four legs, strafe, turn, start, stop: the script does not cover them. Key them; use the tables where they apply.
- Attack, idle, jump: key them with the timing tables below.

## Commands
```
blender -b hero.blend -P gait_clip.py -- --show-roles
blender -b hero.blend -P gait_clip.py -- --armature Rig --gait walk --speed 1.3 --fps 30 --save hero_walk.blend
blender -b hero.blend -P gait_clip.py -- --armature Rig --gait run --speed 3.5 --root-motion --save hero_run.blend
```
- `--speed` is the ground speed of the game character. Speed range = 0.18-0.72 (walk) and 0.60-1.80 (run) x sqrt(9.81 x hip height):
  0.53-2.14 and 1.78-5.35 m/s for a 0.90 m hip height. Outside it the script stops and prints the range.
- `--leg-m 0.9` for a character that is not built in metres or that must move like an adult: timing comes from this hip height. Then
  the speed the engine needs is `ground_speed`, in units of the file, not `--speed`.
- `--roles roles.json` = `{"thigh.L": "bone", "shank.L": "bone"}` for bones the name search misses. Roles: root, pelvis, spine (list), neck
  (list), head, and clav, uarm, farm, hand, thigh, shank, foot, toe with `.L` or `.R`.
- Default is in place. `--root-motion` needs a root bone above the hips.
- The run clears the current pose, writes a new action (`--name`, default `Walk_1.3`) with a key on every frame, and sets it active. Last key =
  first key at N+1: export frames 1..N+1, or 1..N if the engine repeats the last frame. Markers `LFootDown`, `RFootDown` = foot strikes.

## Read the output
| field | good | cause -> fix |
|---|---|---|
| `ok`, `problems` | true, empty | false = do not ship the clip; the text names the limit that was passed |
| `feet.slide_mm_p95` | < 1.0 mm per frame, for a 0.9 m leg | constraints or a parent move the foot after the keys -> mute them, or fix the weights of the foot |
| `feet.sink_mm`, `feet.float_mm` | < 5, < 10 | soles tilted in the rest pose, or toe weights that spread over the foot -> flat feet in the rest pose, clean weights |
| `feet: null` | - | no mesh is skinned to the feet: nothing was measured -> bind the mesh first |
| `ground_speed` | same as the controller | set the controller or blend tree to this number, never tune it by eye |
| `notes` | read all | guesses the script made: sides, tilted soles, timing height |
Then look at it from the side and the front (`clip_sheet.py`). Numbers catch broken motion, not dull motion.

## Craft rules
1. The knee bends TWICE per walk cycle: about 14 deg at 15 % and 62 deg at 73 %. One bump is the commonest sign of a fake walk.
2. Angles alone never plant a foot. Finish with IK on locked contacts.
3. Speed, cadence and stride are one variable: change one, recompute the others. Viewers see a mismatch of about +2.8 % / -1.6 %.
4. Walk: hips lowest in double support (5-10 % and 55-60 %), highest in mid-stance (30 %). Run: lowest in mid-stance (20 %), highest in flight.
5. Faster walk = more vertical and less sideways hip travel. Do not copy one amplitude to all speeds.
6. Arms go with the opposite leg: upper arm fully forward at 45-50 % of the same-side leg cycle.
7. The head rises and falls with the hips but hardly tilts (pitch about 5 deg peak to peak).
8. Toe clearance in mid-swing is about 20 mm. A 10 cm lift reads as stepping over something.

## Joint angles, degrees, % of the cycle from foot strike (flexion and toes up are +)
Hip is relative to the pelvis, which leans forward about 10 deg: world thigh angle = hip - 10.
| walk 1.26 m/s | 0 | 10 | 20 | 30 | 40 | 50 | 60 | 70 | 80 | 90 |
|---|---|---|---|---|---|---|---|---|---|---|
| hip | 30 | 29 | 19 | 8 | -1 | -7 | -4 | 14 | 28 | 32 |
| knee | 0 | 14 | 12 | 6 | 4 | 8 | 30 | 60 | 54 | 19 |
| ankle | 1 | -2 | 5 | 9 | 12 | 12 | -6 | -7 | 5 | 4 |
| foot to ground | 23 | 2 | 0 | -1 | -3 | -12 | -47 | -63 | -30 | 7 |
| pelvis, this side up | 1 | 4 | 4 | 1 | -1 | -2 | -5 | -5 | -2 | 0 |
| pelvis, this side forward | 6 | 5 | 4 | 1 | -3 | -6 | -5 | -5 | -2 | 2 |

| run 3.5 m/s | 0 | 10 | 20 | 30 | 40 | 50 | 60 | 70 | 80 | 90 |
|---|---|---|---|---|---|---|---|---|---|---|
| hip | 38 | 36 | 24 | 2 | -6 | -1 | 13 | 39 | 52 | 49 |
| knee | 12 | 38 | 41 | 21 | 18 | 54 | 94 | 108 | 81 | 34 |
| ankle | 4 | 10 | 24 | 5 | -21 | -18 | -12 | -3 | 1 | 5 |

Spread between people (1 SD, walk): hip 6.5, knee 4.9, ankle 3.7, foot 3.8 deg. Within 2 SD is a neutral adult. Toe-off: walk 64 / 62 / 59 % at
0.86 / 1.26 / 1.60 m/s; run 37 / 34 / 31 % at 2.5 / 3.5 / 4.5 m/s.

## Cadence and hip travel (hip height about 0.89 m)
| m/s | steps/min | step m | hips up-down mm | hips side mm |
|---|---|---|---|---|
| walk 0.86 | 96 | 0.54 | 28 | 65 |
| walk 1.22 | 117 | 0.63 | 34 | 48 |
| walk 1.59 | 132 | 0.73 | 46 | 38 |
| run 2.5 | 163 | 0.92 | 98 | 12 |
| run 3.5 | 171 | 1.23 | 95 | 14 |
| run 4.5 | 181 | 1.50 | 86 | 20 |
Step width heel to heel: walk 140 mm, run 37-53 mm.

## Arms
Arm swing 50-53 deg peak to peak in a usual adult walk (wearable sensor, elbow included), 60-65 fast. Slow jog: elbow held at 103-114 deg, upper arm
20-25 deg peak to peak. Pelvis / chest yaw peak to peak: walk 8 / 8, jog 10 / 17 deg.

## Attack timing (frames at 60 fps, one fighting-game character) and idle
| move | start-up | active | recovery | hit stop |
|---|---|---|---|---|
| light | 4 | 3 | 7 | 9 |
| medium | 6 | 4 | 11 | 11 |
| heavy | 10 | 5 | 18 | 13 |
- Contact pose on the last start-up frame. Weight goes into recovery and hit stop, not into a longer wind-up. Keep hit stop in the engine.
- Enemy attack: wind-up at least 0.25 s of reaction time plus the start-up of the defender's action.
- Idle: feet still, sway from the ankles, fore-aft more than sideways (SD at the hips 7 and 2 mm). One breath 3-5 s; loop of two breaths or more.

## Limits
- Biped on a plain skeleton. Rigify control rigs are refused: use the exported deform skeleton. Leg IK works when its target is the foot bone.
- Bare feet or soles that are tilted in the rest pose usually end in `ok: false`: flatten them in the rest pose first, or key by hand.
- Neutral adult style only. Chest and arms of the run are set from literature ranges, not from measured curves.
- A foot without a toe bone tips as one piece: its ankle angles leave the measured range.
- Import settings and humanoid retarget can move the feet again: measure slide in the engine too.

## Sources
- Lencioni 2019, walking, CC0 (curves in the script): https://doi.org/10.1038/s41597-019-0323-z
- Fukuchi, Fukuchi, Duarte 2017, running, CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/; fitted as short series in the script): https://doi.org/10.7717/peerj.3298
- Walking tables: https://pmc.ncbi.nlm.nih.gov/articles/PMC5922232/ ; second source https://pmc.ncbi.nlm.nih.gov/articles/PMC10692332/
- Arm swing: https://pmc.ncbi.nlm.nih.gov/articles/PMC4549059/ ; upper body and idle: https://zenodo.org/records/8127870
- Foot slide seen by viewers: https://mprazak.info/assets/sca2011.pdf ; enemy wind-up: https://gdkeys.com/keys-to-combat-design-1-anatomy-of-an-attack/
- Attack frames: SuperCombo wiki, Street Fighter 6, Ryu
