# Worked example: event spec for a generic powered security door
Read when: writing the first `events-<feature>.md` of a project or reviewing one; copy the pattern,
not the numbers. Targets below are placeholders - the audio bible sets real ones. Skeleton:
templates/sound-spec.md.

## Inputs (as the spec header would list them)
- Gameplay: door states Locked / Opening / Open / Closing / Blocked / Broken; enemies hear it within
  20 m (game-designer, audible range = mechanic). Asset spec clip events: `OnUnlock`, `OnMoveStart`,
  `OnMoveEnd`, `OnSlam`. Environment zone: metal corridor (reverb zone "corridor").

## 1. Event table
| ID | Trigger | Purpose | 2D/3D | Bus | Prio | Var | Loop | LUFS target | Approach | Max inst. | Cooldown |
|---|---|---|---|---|---|---|---|---|---|---|---|
| door_unlock | OnUnlock | confirm | 3D | SFX-World | 96 | 4 | no | -22 | recorded relay + bolt, IR | 4 | - |
| door_denied | use while Locked | feedback | 2D | UI | 0 | 3 | no | -24 | synth buzz + relay (dry) | 1 | 0.5 s |
| door_move | OnMoveStart → OnMoveEnd | orient | 3D | SFX-World | 112 | 2 loops | yes | -24 | recorded motor + rail scrape, speed-driven | 6 | - |
| door_stop | OnMoveEnd | confirm | 3D | SFX-World | 96 | 6 | no | -20 | recorded metal clunk + tail | 6 | - |
| door_slam | OnSlam (forced close) | warn | 3D | SFX-World | 64 | 6 | no | -16 | layered impact, ring, debris | 3 | 1 s |
| door_blocked | Blocked state | feedback | 3D | SFX-World | 96 | 3 | no | -22 | motor strain + stutter | 2 | 2 s |
| door_broken_spark | Broken (random 4-12 s) | mood | 3D | SFX-World | 128 | 6 | no | -26 | recorded sparks, scatter | 2 | - |

## 2. States and parameters
- `door_speed` 0-1 → motor loop pitch ±3 % and low-pass 4 → 12 kHz; `door_power` (On/Failing) →
  failing adds stutter layer and -3 dB; Broken → move loop never starts, sparks scatter instead.
- Snapshot interaction: none; Downed snapshot low-passes the SFX-World bus as usual.

## 3. Spatial
| ID | Min/Max (m) | Rolloff | Occlusion | Reverb send |
|---|---|---|---|---|
| door_move, door_stop | 1 / 25 | Logarithmic | yes (low-pass ~1.2 kHz, -6 dB) | corridor |
| door_slam | 2 / 40 | Custom: audible to 20 m at gameplay level | yes, -6 dB max (cue must survive) | corridor |
| door_unlock, door_blocked, door_broken_spark | 1 / 15 | Logarithmic | yes | corridor |

## 4. Budget (worst moment: 4 doors moving + 1 slam in a firefight)
- Voices: 4 move loops + 4 stops + 1 slam (+ ring) = 10 peak for ≤ 1 s; steady 4 → fits the
  World category share of 10 (references/runtime-variation-voices.md census).
- Memory: one-shots ADPCM Decompress On Load ≈ 0.4 MB total; move loops Compressed In Memory
  Vorbis ≈ 0.3 MB (estimates; measure after import).

## 5. Accessibility and checks
- Captions: `door_slam` → "[door slams]" with direction; `door_denied` → visual lock icon already on
  screen, no caption; `door_blocked` → "[door jammed]".
- Checks: loudness per row ±1 LU; seam metric on move loops; slam distinct from gunfire tail in
  centroid within the class window; listen-for notes: motor start not clicky, stop lands on the visual.
- Placeholders: `door_denied` synth layer is PLACEHOLDER until the UI family brief exists.

## 6. Open questions
| ID | Question | Owner | State |
|---|---|---|---|
| Q1 | Do enemies react to `door_move` or only to `door_slam`? | game-designer | open |
| Q2 | Is the slam cue allowed through occlusion at full level? | game-designer + audio-designer | open |

## Sources
- https://docs.unity.com/en-us/engine/current/manual/audio/reference/class-audio-clip (load types; ADPCM for frequent short sounds)
- https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/104 (captions only for sounds not shown visually)
- https://www.asoundeffect.com/apex-legends-sound/ (cues designed to read position and threat)
