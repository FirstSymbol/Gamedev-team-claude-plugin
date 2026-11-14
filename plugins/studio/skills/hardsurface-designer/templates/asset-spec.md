# <asset-id> <AssetName> - Asset spec | owner: hardsurface-designer | status: draft | <YYYY-MM-DD>
Inputs: brief <path>, stats <path §>, style guide <§>, character spec <path> (hands, mounts), refs <paths/URLs>
Drop sections that do not apply (static props skip §4 and §6; world props keep §7).

## 1. Intent and references
Verbs in play; stats table copied with source (value, unit, range, config field).
Read at: screen size / distance. References (3-6): mechanism class, what to take, what to avoid.
Forbidden readings: real brand/model, toy, off-style sci-fi, gameplay-reserved hues on the body.
## 2. Mechanics (operating cycle)
| Step | Trigger (input/state) | Part motion (part, axis, travel mm/deg, time s) | Hands | Cue (light/sound event) |
## 3. Metrics (m; mm for parts)
Overall L×H×W; bore axis height; sight line above bore; grip angle; centre of mass; part table; sum check.
## 4. Viewmodel (held items)
World FOV range | viewmodel FOV | hip offset (camera space x,y,z m) | coverage % | ADS: aiming point,
eye relief m, ADS FOV | ADS degrees (receiver top below aim point, rear parts half-width) |
aspect checks 4:3 / 21:9 (NDC, per-aspect offset) | near clip | seen / never-seen map | world model notes.
## 5. Sockets (+Z forward/out, +Y up, asset space, origin = <GripR | base centre>)
| Name | Parent (object/bone) | Pos mm | Forward | Use |
Attachments: | Slot | Allowed attachments | Override sockets | Conflicts | ADS offset per optic |
## 6. Moving parts and clips
| Part | Object | Bone | Pivot mm | Axis | Range | Rigid/skinned |
| Clip | Loop | s / frames @<fps> | Events (frame: name, normalised t) | Source stat |
## 7. Interaction (world props)
Volume (m), approach side, prompt anchor, hand IK target, hold time (stat), states and their cues.
## 8. Materials, texel, budgets
Slots; material groups within style-guide ranges; texel target + on-screen calc; texture sizes;
tris LOD0/LOD1 (viewmodel / world); collider count; LOD switch.
| Metric | Budget | Value | Source / deviation owner |
## 9. Acceptance checks
Artist A1..An (numeric, how measured). Animator N1..Nn. Look (art-director) L1..Ln.
## 10. Open questions and deviations
| ID | Question / deviation | Owner | State |

## Conventions (state in every spec)
- 1 DCC unit = 1 m, transforms applied. State the FBX axis mapping (e.g. Blender +Y forward → Unity +Z)
  and re-check it on the first import of a new asset class.
- Origins: held items at the main-hand grip socket (palm centre); world props at base centre on the
  floor; wall props at the wall contact centre.
- Names per the project's asset-naming rules; parts `<Asset>_<Part>`; events `On<Verb>` (OnShot,
  OnMagOut, OnMagIn, OnBolt). Durations in s and frames.

## Checker list
1. Dimensions and sockets measured from metrics/validator output, not from the maker's text.
2. Hip and ADS captures at the spec FOVs at 1920×1080 with a crosshair overlay; aiming offset in px.
3. Clip table vs spec: frames, loop flags, events; extreme frames checked for near clip and hand contact.
4. Budgets vs the table; every deviation has a signer. Verdict PASS/FAIL with numbered defects.
5. Held items: idle pose frozen first; FP clip set baseline present; moving parts baked apart.
