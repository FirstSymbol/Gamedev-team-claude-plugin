# events-<feature> | owner: audio-designer | status: draft | <YYYY-MM-DD>
Inputs: gameplay spec <path §>, asset/creature spec <path> (clip events), audio bible <§>, NFR <§>

## 1. Event table
| ID | Event (trigger) | Purpose | 2D/3D | Bus | Prio | Variants | Loop | Metric, target | Rung, approach | Max inst. | Cooldown | Recipe or source, class |
Metric: M = LUFS-M max (one-shots), I = LUFS-I (loops, ambience, music, VO); mono files read as dual mono.
Variants: ≥ 6 when the sound repeats; fewer (count per kind: sfx-recipes.md) only with the word "rare" or "UI". Rung 1-4 = source ladder (sound-design.md).
## 2. States and parameters
Intensity/state inputs (object Intact/Broken/Restored, stress level, distance) → what changes (layer, filter, level).
## 3. Spatial
Per event: min/max distance (m), rolloff, occlusion yes/no, reverb zone send.
## 4. Budget
Voices at the worst moment (full squad, max enemies, music) vs the voice table and the NFR; memory by load type.
## 5. Checks
Metrics to pass (audio-qa.md), listening notes for the human (what to listen for), placeholders flagged.
## 6. Open questions
| ID | Question | Owner | State |

## Example rows (approach patterns; targets are examples - the audio bible sets real ones)
| Event | Rung, approach | Metric, target | Notes |
|---|---|---|---|
| Own shot, close × 6 | 1 recorded body and crack + 3 sub thump + 1 mechanics + room | M -14 | body never synthetic; far shot is its own event (M -22) |
| Reload, 3 events × 6 | 1 recorded clicks and slides + room; 2 for extra takes | M -22 | synced to Asset spec events (OnMagOut/OnMagIn/OnBolt) |
| Footsteps per surface × 8 | 1 recorded boots + surface; 3 on hard floors | M -27 | shuffle, no repeats; take spread ≤ 1.5 LU |
| Object breaks × 6 | 1 recorded crack at 0 ms, pieces after it | M -18 | crack ≥ 6 dB over every later piece |
| Creature vocal × 6 | 1 recorded creature + breath + wet organic, pitch shift | M -18 | classes distinct by timbre and rate |
| Threat motif (variants) | 3 drone with beating, sub, crackle; 8-20 s loop | I -26 | distinct after occlusion low-pass |
| Radio click / push-to-talk / carrier | 1 recorded switch; 3 gated band noise 300-3400 Hz | M -24, carrier I -32 | intelligibility first |
| UI confirm/error/danger | 3, or a short recording, dry, < 250 ms | M -24 | differ by rhythm/timbre |
| Distant threat bed | 1 room tone + 3 sub beat; rare metal hits as own events | I -32 | 30-60 s stereo loop, streaming (Web: in memory) |

Pattern: gameplay meaning → event row → layers → recipe/source → check → spatial row → budget at the
worst moment → listening page (aim at 5 sounds, at most 12) with metrics and sources → verdict log.
