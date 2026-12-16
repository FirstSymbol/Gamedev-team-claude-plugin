# events-<feature> | owner: audio-designer | status: draft | <YYYY-MM-DD>
Inputs: gameplay spec <path §>, asset/creature spec <path> (clip events), audio bible <§>, NFR <§>

## 1. Event table
| ID | Event (trigger) | Purpose | 2D/3D | Bus | Prio | Variants | Loop | LUFS target | Approach | Max inst. | Cooldown | Recipe/source |
## 2. States and parameters
Intensity/state inputs (object Intact/Broken/Restored, stress level, distance) → what changes (layer, filter, level).
## 3. Spatial
Per event: min/max distance (m), rolloff, occlusion yes/no, reverb zone send.
## 4. Budget
Voices at the worst moment (full squad, max enemies, music) vs the NFR real-voice budget; memory by load type.
## 5. Checks
Tool check items, listening notes for the human (what to listen for), placeholders flagged.
## 6. Open questions
| ID | Question | Owner | State |

## Example rows (approach patterns; targets are examples - the audio bible sets real ones)
| Event | Approach | Example target | Notes |
|---|---|---|---|
| Own shot, close × 6 | recorded crack + small-room shot + pitched boom + synth thump + mag event; EQ, transient, saturation, real IR | -16 LUFS | far shot separate (e.g. -22); class-specific metric window |
| Reload × 3 | recorded mechanical events + room IR | -20 | synced to Asset spec events (OnMagOut/OnMagIn/OnBolt) |
| Footsteps per surface × 6 | recorded boots + surface + thud + IR | -26 | round-robin, no repeats |
| Creature vocal × 3 | recorded creature + breath + wet organic, pitch shift, IR | -20 | classes distinct by timbre and rate |
| Threat motif (variants) | synthesis: drone with beating, sub, modal bars, crackle, generated IR, 8-20 s loop | -26 | distinct after occlusion low-pass |
| Radio click / push-to-talk / carrier | synthesis: modal click, gated band noise, 300-3400 Hz | -22 (carrier -32) | intelligibility first |
| UI confirm/error/danger | synthesis: relay/thud, dry, < 250 ms | -24 | differ by rhythm/timbre |
| Distant threat bed | recorded room tone + stretched air + sub beat + rare metal | -28 | 30-60 s stereo loop, streaming |

Pattern: gameplay meaning → event row → layers → recipe/source → check → spatial row → budget at the
worst moment → review pack of ≤ 5 sounds with metrics and sources.
