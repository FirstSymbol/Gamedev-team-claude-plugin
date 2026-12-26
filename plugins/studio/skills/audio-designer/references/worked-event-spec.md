# Worked example: event spec for a generic powered security door
Read when: writing the first `events-<feature>.md` of a project or reviewing one; copy the pattern,
not the numbers. Targets are the class defaults of `sfx_make.py`; the audio bible sets the real ones. Skeleton:
templates/sound-spec.md. Rung = source ladder in references/sound-design.md.

## Inputs (as the spec header would list them)
- Gameplay: door states Locked / Opening / Open / Closing / Blocked / Broken; enemies hear it within
  20 m (game-designer, audible range = mechanic). Asset spec clip events: `OnUnlock`, `OnMoveStart`,
  `OnMoveEnd`, `OnSlam`. Environment zone: metal corridor (reverb zone "corridor").

## 1. Event table
Metric: M = LUFS-M max (one-shots), I = LUFS-I (loops, ambience, music, VO); mono files read as dual mono.

| ID | Trigger | Purpose | 2D/3D | Bus | Prio | Var | Loop | Metric, target | Rung, approach | Max inst. | Cooldown |
|---|---|---|---|---|---|---|---|---|---|---|---|
| door_unlock | OnUnlock | confirm | 3D | SFX-World | 128 | 6 | no | M -22 | 1 relay + bolt, recorded | 4 | - |
| door_denied | use while Locked | feedback | 2D | UI | 0 | 3, rare | no | M -24 | 3 buzz + 2 print `light_toggle`, dry | 1 | 0.5 s |
| door_move | OnMoveStart → OnMoveEnd | orient | 3D | SFX-World | 128 | 2 loops | yes | I -26 | 1 motor + rail scrape, speed-driven | 4 | - |
| door_stop | OnMoveEnd | confirm | 3D | SFX-World | 128 | 6 | no | M -22 | 1 metal clunk + tail | 4 | - |
| door_slam | OnSlam (forced close) | warn | 3D | SFX-World | 64 | 6 | no | M -18 | 1 slam + 2 print `metal_door`, debris after | 2 | 1 s |
| door_blocked | Blocked state | feedback | 3D | SFX-World | 128 | 3, rare | no | M -22 | 1 motor strain + stutter | 2 | 2 s |
| door_broken_spark | Broken (random 4-12 s) | mood | 3D | SFX-World | 160 | 6 | no | M -28 | 1 sparks, scattered | 2 | - |
- Priority = category value of the voice table (references/unity-mixer-spatial.md); `door_slam` is raised to 64
  because enemies react to it. Fewer than 6 variants only with the word "rare".

## 2. States and parameters
- `door_speed` 0-1 → motor loop pitch ±3 % and low-pass 4 → 12 kHz; `door_power` (On/Failing) →
  failing adds stutter layer and -3 dB; Broken → move loop never starts, sparks scatter instead.
- Snapshot interaction: none; Downed snapshot low-passes the SFX-World bus as usual (Web build: volume only).

## 3. Spatial
| ID | Min/Max (m) | Rolloff | Occlusion | Reverb send |
|---|---|---|---|---|
| door_move, door_stop | 1 / 25 | Logarithmic | yes (low-pass ~1.2 kHz, -6 dB) | corridor |
| door_slam | 2 / 40 | Custom: audible to 20 m at gameplay level | yes, -6 dB max (cue must survive) | corridor |
| door_unlock, door_blocked, door_broken_spark | 1 / 15 | Logarithmic | yes | corridor |

## 4. Budget (worst moment: 4 doors moving + 1 slam in a firefight)
- Voices: 4 move loops, each stop takes the voice of its ended loop, + 1 slam = 5 of the 6 World voices. One is
  left for steps and impacts → 2 move loops when a fight is on, the farthest doors go virtual.
- Memory: one-shots ADPCM Decompress On Load ≈ 0.4 MB total; move loops Compressed In Memory
  Vorbis ≈ 0.3 MB (estimates; measure after import).

## 5. Accessibility and checks
- Captions: `door_slam` → "[door slams]" with direction; `door_denied` → visual lock icon already on
  screen, no caption; `door_blocked` → "[door jammed]".
- Checks (definitions: references/audio-qa.md): loudness per row ±1 LU, take spread ≤ 1.5 LU, seam of the move
  loops, `door_slam` distinct from the gunfire tail after the 1.2 kHz low-pass, crack of the slam at 0 ms.
- Listen for: motor start not clicky, stop lands on the visual, slam sounds like metal and not like glass.
- Placeholders: none here. A row would be one if a layer came from rung 4 or had no licence text.

## 6. Open questions
| ID | Question | Owner | State |
|---|---|---|---|
| Q1 | Do enemies react to `door_move` or only to `door_slam`? | game-designer | open |
| Q2 | Is the slam cue allowed through occlusion at full level? | game-designer + audio-designer | open |

## Sources
- https://docs.unity.com/en-us/engine/current/manual/audio/reference/class-audio-clip (load types; ADPCM for frequent short sounds)
- https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-104-subtitles-captions (captions only for sounds not shown visually)
- https://www.asoundeffect.com/apex-legends-sound/ (cues designed to read position and threat)
