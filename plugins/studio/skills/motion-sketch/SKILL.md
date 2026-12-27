---
name: motion-sketch
description: "Use when a movement, pose or grip is hard to describe or was sent back: offer the human a local page to drag simple shapes. Ask before opening it."
---

# Motion sketch: the human shows the motion, you read the numbers

## Mission
The human drags hands, a figure or plain blocks into a few poses; you get positions, angles and timing to animate from.

## When
"I cannot explain how it should move", a reload, stab, throw, fall, hit or climb to agree on; your motion needs their correction.

## Rules
- Offer it yourself when the signs show; ask yes/no before opening. No answer: keep working, do not open it.
  "Not now" → stop offering. Offering, readiness check: `studio:orchestrator` (human-tools).
- A common human move may already exist as a recording: look in `studio:motion-atlas` before you ask.
- All setup is yours, through `add`. The page has no settings and one sentence on top says what to show.
- Their sketch is intent: the animator finishes timing, arcs and contacts. Build only from `ready=yes`.
- `read` tells what they changed; keep what they did not change. A changed task gets a new `--id`.
- Never write into `saved/`, never stop a server you did not start. The work stays on this machine.
- The sentence, task names and `strings.json` are in the human's language.

## Commands
`S=${CLAUDE_PLUGIN_ROOT}/skills/motion-sketch/scripts/motion.py` · `D` = a data folder in the project (keep it for later).

| Step | Command |
|---|---|
| Once | `python $S init D` |
| First-person picture behind the hands | `python $S add --data D --background shot.jpg` |
| Prepare a task (newest opens first) | `python $S add --data D --id NAME --say "Show how ..." --example E` |
| Start from their earlier work or your own motion | same, with `--motion FILE` instead of `--example` |
| Open it (background task; stop it by its task id) | `python $S serve --data D --open` |
| Read | `python $S read --data D [--id NAME] [--sample out.json]` |

`--example`: `stab`, `throw`, `fall`, `bounce` (short motions); `arms-rifle`, `arms-pistol`, `arms-knife`,
`arms-empty`, `figure` (one pose, they make the rest). Also `--title`, `--move handR,weapon` (only these move),
`--view side|front|top|angle`, `--length SECONDS`, `--no-blocks`.
`D/strings.json` overrides any string of `scripts/page/strings.en.json`.

## Read the result
- Saved and printed: metres, seconds, degrees; x right, y up, z forward; Unity Euler (z, x, y). The first-person
  scene is in camera space (vertical FOV 55, 16:9). Elbow and knee entries are the points they bend towards.
- `att` says what holds what from that pose on: `weapon` R, L, RL or none; `mag` W, L, R or none.
- `--sample` writes 60 fps in Blender space (x right, y forward, z up; quaternion w,x,y,z) with solved
  shoulder/elbow/wrist and hip/knee/ankle points, so a script needs no curve maths.

## Saved file
`D/saved/<id>.json` = `{rev, doc}`; `doc`: `scene` (eye, body, free), `weapon`, `blocks`, `keys` and `start`
(`t`, `att`, `parts{p, r, s}`, `joints`), `note`, `ready`, `savedAt`. `--motion` takes such a file.

## Their own model and current animation
`add ... --model arm.glb --rig rig.json [--clip clip.json]` (both formats: header of `scripts/model.py`). Write a
converter in the project so one command turns a game clip into a task; always load the current clip when one exists.
- The clip is kept whole; the human's changes are a layer on it, so untouched spans stay exact and a change fades
  over `blend` seconds, but never past the next pose on the bar: editing one pose moves no other. The poses on the bar are a few moments of the clip; a see-through copy
  shows the original.
- GLB: plain export (translation/rotation/scale, embedded PNG/JPEG, no Draco, no morphs); keep textures small.
- `read` prints only what changed; `--sample` gives the composed 60 fps result.
- A thing a hand takes and lets go (a magazine): its own part with `lead: true` and `clip.hang` entries saying who holds
  it from which moment; pulling either one moves both.
- One pose with fingers (a grip): rig `"still": true`, `orbit`, and a `finger` part per finger (format in
  `scripts/model.py`; one part per joint, `spread` lets the knuckle go sideways). `read` reports extra curl and spread in degrees.
  With `view: eye` the pose opens from the eyes; «3D view» and the hand buttons show the finger dots.

## Not yet
Two-bone limbs (the joint before an end is one bone).
The page's store adapter also works with `claude.use("db")` when published as a private artifact (not tested).
