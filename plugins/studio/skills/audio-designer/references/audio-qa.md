# Audio checks: checker passes, common defects, bug reports
Read when: acting as checker for audio (after a build, before a review pack or milestone), triaging
an audio bug, or reviewing a junior's spec for process mistakes. Test plans, regression suites and release gates → qa-engineer / qa-lead; fixes in code →
unity-developer. Claims are measured metrics; "sounds right" stays the human's call by ear.

## Measurement rules (pack lessons)
- One-shot band shares/centroid: STFT power summed over frames, never one whole-clip window (G-325);
  automatic weapons: burst at the real fire rate, valley before the next shot, vs the accepted ref (G-326).
- DSP extras (crackle, noise): gate on the live state inside the sample loop; follow any biased
  waveshaper with a ~20 Hz DC blocker and test the windowed mean; re-run level tests after gain changes (G-330, G-331).
- Listening A/B previews are level-matched to the same LU and include an "only quieter" control;
  otherwise the louder variant wins (one chain measured +1.3 LU louder at equal gain) (G-329).
- Repetition: play a 10-minute session per repeated event before sign-off; fatigue = more variants or
  scatter, not a louder loop.

## Checker passes
| Pass | What to check | Evidence |
|---|---|---|
| 1 Asset (offline) | format, sample rate, channels (mono for 3D), length; LUFS/true peak per class; leading silence; clipping, DC; loop seams; naming; licence row present | tool check report, scalars only |
| 2 Coverage (build) | every event in the table fires in context; correct bus, 2D/3D, priority, caps | event coverage list: ID → seen / missing |
| 3 Mix | worst-moment scenarios; ducking; legibility order; threat motifs audible | loudness session (mix-loudness-accessibility.md) |
| 4 Lifecycle | pause/unpause; focus loss/alt-tab; suspend/resume (mobile); scene load/unload; death/respawn; save/load restores music and ambience | per-step pass/fail |
| 5 Device | headphones plug/unplug; HDMI/Bluetooth switch; output mode change; device silent mode (mobile) | per device row |
| 6 Settings | every slider maps to its bus and persists; mono; dynamic range presets; subtitles/captions categories | settings matrix |
| 7 Localisation | each line × language present; fallbacks; subtitle text matches audio revision | tracker diff |
| 8 Budget | real/virtual voices, DSP CPU, Streaming CPU, memory by load type at the worst moment | profiler capture from a build |

## Common defects
| Defect | Typical cause | Catch / fix |
|---|---|---|
| Missing sound | event not hooked; animation event missing; surface unmapped; bank not loaded; stolen by voice limit | coverage pass; profiler voice count; fallback surface |
| Stuck loop | no stop on destroy/death/scene unload | kill-the-emitter tests; mute → unmute shows no residue |
| Click/pop at loop point | seam not at zero crossing, no crossfade | seam metric; short crossfade |
| Click on stop | hard stop without fade | 10-50 ms fade-out (proposal) |
| Sound late | leading silence; large clip with Preload off; Decompress On Load spike | trim to transient at 0; load type per class |
| Machine-gun repetition | too few variants; Random instead of Shuffle | ≥ 6 variants, avoid-repeat |
| Phasing/flanging | identical loops in phase; same-seed noise across instances | random start offset; per-instance seeds |
| No panning on a 3D source | stereo asset, spatial blend 0 | mono import for 3D; 3D table check |
| Doppler warble | networked position jitter | Doppler 0 for networked sources |
| Level jumps menu/game/cutscene | no loudness matching | ±2 LU session check |
| Music out of sync after a lull | stem culled and restarted | Highest priority / never virtualise stems |
| Master distortion | summed peaks; no limiter; bus gain > 0 dB | master limiter -1 dBTP; momentary ceiling |
| Silent UI while paused / SFX audible in pause | listener pause rules | pause matrix in the mixer plan |
| Memory spike on load | Decompress On Load on long clips (Vorbis ≈ 10× memory) | import presets per folder |
| Subtitle ≠ audio | line revised, not re-recorded | revision column + re-record flag |
| Dull / lo-fi after a build or port | bulk compression or downsample preset applied to all audio | presets per category; audio sign-off before any bulk conversion; A/B source vs build |
| Impact fires 10+ times on one drop | physics contact jitter | minimum impulse + per-object cooldown (audio-systems.md) |
| Steps keep the old surface | surface lookup cached or missing on transition | walk every surface boundary in the coverage pass |
| Mix collapses when two ducks overlap | stacked duck snapshots / sends | defined multi-duck rule (max total duck) in the mixer plan |
| Ear fatigue in long sessions | long loops at constant level; no silence windows | loop fade-down rule; scatter variation; release windows |
| Threat lost in the crowd | ranking by loudness/distance, not threat to the listener | importance ranking + path distance (sound-design.md) |

## Beginner mistakes (process; check in every review pack)
| Mistake | Instead |
|---|---|
| Accepting a dev-written asset list as complete | derive from animations, zones, surfaces (audio-systems.md coverage audit) |
| Mixing only at the end, or per file in solo | mix as you go against the anchor; zoomed-out playtests in context |
| Raising levels to make a sound "read" | lower the competitors (priority, ducking, culling); too loud is noticed more than missing |
| No priority/culling plan for busy moments | voice census at the worst moment before content scales |
| Distant sources at full presence | attenuation with filtering per category; distance sets for key sounds |
| Inconsistent import levels inside a category | normalise per category to the class target before import |
| Vague bug reports | location (level, area, character, animation), reliable repro, likely cause, status |
| Polishing everything a little | one "beautiful corner" at ship quality as the reference first |

## Audio bug report fields (adds to the qa-engineer template)
`Event ID | build + platform | output device and mode | scenario + repro steps | expected vs actual |
frequency | profiler voices/streams at the moment | capture from inside the app only (video with audio)`
- Situational bugs: record game state (position, enemy count, snapshot active) with the capture.
- Likely-cause hints for "sound missing": wrong physics/material tag, untagged animation event, clip or
  bank not found, voice stolen - check the debug/profiler view before filing (Game Audio Learning).
- Severity hint: missing gameplay-info cue or stuck loud loop = major; cosmetic variance = minor.

## Sources
- https://docs.unity.com/en-us/engine/current/manual/audio/reference/class-audio-clip (load types, Vorbis memory, profiler DSP/Streaming)
- https://d1s9dnlmdewoh1.cloudfront.net/2.02/studio/troubleshooting.html (stolen and culled voices)
- https://www.wayline.io/blog/common-audio-bugs-game-dev (missing triggers, inconsistent levels, repetition, priority)
- https://violetrecording.com/how-to-design-sound-effects-for-games/ (trim transient to start, zero-crossing loops)
- https://gameaccessibilityguidelines.com/ensure-no-essential-information-is-conveyed-by-sounds-alone/ (mute test)
- https://gameaudiolearning.com/knowledgebase/how-to-mix-and-qa-test-your-game (QA steps, bug fields, footstep/physics/loop bugs)
- https://www.gamedeveloper.com/blogs/audio-implementation-practices-to-ease-development-stress (bulk conversion quality loss, 2023)
- https://asoundeffect.com/game-audio-tips (too loud vs missing, beautiful corner, 2018)
- Pack lessons G-325, G-326, G-329, G-330, G-331 (`lessons/audio-designer.md`)
