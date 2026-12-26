# Audio checks: metric definitions, checker passes, common defects, bug reports
Read when: checking a render or a build, before a review pack or milestone, triaging an audio bug, or when a
file of this role names a metric (seam, spread, `flat20`, distinctness): the definitions are here.
Test plans, regression suites and release gates → qa-engineer / qa-lead; fixes in code → unity-developer.
Claims are measured metrics; "sounds right" stays the human's call by ear. A clean report says "no defect
found", never "it sounds good". Commands → references/sound-scripts.md; tags and similarity → references/machine-ear.md.

## Metric definitions (one meaning for the whole role)
| Metric | Definition | Limit |
|---|---|---|
| Loudness, one-shot sound | LUFS-M max = loudest 400 ms window; shorter clips are zero-padded to 400 ms | class target ±1 LU |
| Loudness, loop, ambience, music, VO | LUFS-I, gated at -70 LUFS and at -10 LU relative | class target ±1 LU |
| Mono file | read as dual mono: one-channel reading + 3.01 LU | say "dual mono" in the report |
| True peak | oversampled peak, dBTP | ≤ -1; music before lossy coding ≤ -1.5 (start value) |
| Limiter share | true peak in front of the limiter minus the ceiling | one-shots ≤ 1 dB (G-328); music ≤ 3 dB, with layers ≤ 2 dB |
| Take spread | highest minus lowest LUFS-M max of one family (G-463) | ≤ 1.5 LU (the checker warns above 2) |
| Same take | highest cross-correlation of two takes, 1 = copy at another level | ≤ .92 |
| Seam, gap | the loop point against other places of the same file (music: its inner bar lines, `bars` in the manifest): colour, raw step, break of the wave (`jump_db`), sinking level (`gap_db`, `gap_over`) | warn: colour > 1.25, step > 3, jump > 4 dB, gap > 3 dB deeper than elsewhere; fail: > 2, > 8, > 10 dB, gap > 9 dB and > 6 dB deeper |
| Stem sum | peak of (sum of all stems minus the mix) | 24-bit ≤ -110 dBFS, fail > -75: often one stem clipped at a loud target → lower `lufs` |
| `flat20` | flatness of the spectrum 1-10 kHz in the first 20 ms: one tone ~0, white noise ~.6 | by class (sound-design.md) |
| Distinctness | two events after a 1.2 kHz low-pass (`ffmpeg -af lowpass=f=1200` on your renders) | ≥ 2 of: centre ≥ .5 octave apart; length or event rate ×1.5; `regular` ≥ .3 apart (start value) |

- One-shot longer than 3 s: `sfx_make.py` and its manifest use M, `audio_check.py` prints I (one 5 s blast: -11.0 M,
  -15.6 I). Judge it against the target only in the metric the manifest names.
- The meter sums over 400 ms, the ear over about 100 (ITU-R BS.2103): at equal LUFS-M a clip under 200 ms sounds
  2-6 dB louder than a long one. Match clips of like length; a short one beside a long one starts 3 dB lower (start value).
- Never report LUFS-I for a clip below 400 ms (meters return -70 or -inf). Never pad a clip and read LUFS-I:
  the error is up to 2 dB at 400 ms. Cross-check of a mono file: `ffmpeg -i F -af ebur128=dualmono=true -f null -`.
- `flat20`, `centre`, `regular` of your own render: `sfx_learn.py F --events --licence own`; against many real
  recordings of the same thing: `audio_check.py F --like KIND` (`--likes` lists the kinds); against one recording or a
  folder the human accepted: `audio_check.py F --ref REAL_or_DIR`, which names the largest difference first.
- `--like` finds defects, it is no proof of likeness: a wrong kind gives warnings, never a fail, and a cup set on a
  table passed 17 of 17 ranges of `hit_metal`. Likeness = `--ref` (what each line means: references/sound-scripts.md).
- Seam of music: a new chord on beat 1 changes the colour anyway, so the loop point is judged against the inner bar lines. Of 15 intact mixes and
  stems no bar line fails, 2 of 100 warn. The folder check reads every stem too; a stem may rest at the end, a `gap` counts in the mix only.
- A fade at the end of a loop is found as `gap` (test: last .5 s faded → 30 dB, fail). Never fade the ends of a loop.

## Ceiling of short clips (why a click cannot be loud)
- Highest LUFS-M max without limiting, d < 0.4 s, dual mono, ceiling -1 dBTP; crest = true peak minus RMS:
  `M_max = -1 - crest_dB + 10*log10(d/0.4) + K_dB + 2.32`; K = -2.9 dB at 60 Hz, -1.1 at 100, 0 at 500,
  +0.7 at 1 kHz, +3.1 at 2 kHz, +4 from 4 kHz.

| Clip at -1 dBTP | Highest LUFS-M (dual mono) |
|---|---|
| 40 ms decaying noise / 1 kHz tone | -22.1 / -20.7 |
| 150 ms decaying tone | -15.2 |
| 300 ms decaying noise | -16.9 |

- Target above that value → longer body, soft saturation, or a lower class target; never more limiting
  (40 ms clicks once needed 3.9-6.8 dB of it, G-328). `sfx_make.py` writes "peaks do not allow" in this case.

## Measurement rules (pack lessons)
- One-shot band shares/centroid: STFT power summed over frames, never one whole-clip window (G-325);
  automatic weapons: burst at the real fire rate, valley before the next shot, vs the accepted ref (G-326).
- DSP extras (crackle, noise): gate on the live state inside the sample loop; follow any biased
  waveshaper with a ~20 Hz DC blocker and test the windowed mean; re-run level tests after gain changes (G-330, G-331).
- Listening A/B previews are level-matched to the same LU and include an "only quieter" control;
  otherwise the louder variant wins (one chain measured +1.3 LU louder at equal gain) (G-329).
- After a change of decay or tail compare every take's LUFS-M max, not only LUFS-I: takes passed LUFS-I and
  were 3 dB hot in the 400 ms reading (G-463).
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
| Click/pop/hole at loop point | tail, filter or compressor state not carried over the loop point; cut inside a note | seam value per stem; render the loop in a circle, tail folded into the start; crossfade (≥ 500 ms, equal power) only for beds without a bar grid (it shortens the bar) |
| Click on stop | hard stop without fade | 10-50 ms fade-out (proposal) |
| Sound late | leading silence; large clip with Preload off; Decompress On Load spike | trim to transient at 0; load type per class. Against a picture people notice 45 ms early or 125 ms late (BT.1359) |
| Machine-gun repetition | too few variants; Random instead of Shuffle | ≥ 6 variants, avoid-repeat |
| Phasing/flanging | identical loops in phase; same-seed noise across instances | random start offset; per-instance seeds |
| No panning on a 3D source | stereo asset, spatial blend 0 | mono import for 3D; 3D table check |
| Doppler warble | networked position jitter | Doppler 0 for networked sources |
| Level jumps menu/game/cutscene | no loudness matching | ±2 LU session check |
| Music out of sync after a lull | stem culled and restarted | Highest priority / never virtualise stems |
| Master distortion | summed peaks; bus gain > 0 dB; the stock Unity mixer has no limiter | headroom in the files, voice caps, ducking; limiter plugin = unity-developer decision (unity-mixer-spatial.md) |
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
- https://tech.ebu.ch/publications/r128 (EBU R 128 v5.0, 2023: windows, gates)
- https://www.itu.int/dms_pubrec/itu-r/rec/bt/R-REC-BT.1359-1-199811-I!!PDF-E.pdf (sound against picture: when people notice it)
- Pack lessons G-325, G-326, G-328, G-329, G-330, G-331, G-463 (`lessons/audio-designer.md`)
