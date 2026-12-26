# Runtime variation and voice management
Read when: setting variant counts and randomisation, instance caps, priorities, virtual-voice rules,
or a worst-moment voice census. Runtime code and profiler runs → unity-developer
(`studio:unity-performance` for measurement method).

## Variation toolkit
| Technique | Starting values | Notes |
|---|---|---|
| Variant files | ≥ 6 for repeated sounds (quality bar); rare ones fewer, count per kind → references/sfx-recipes.md | budget memory per variant set |
| Selection | shuffle or avoid-repeat-last N (N ≈ variants / 2, proposal) | pure Random allows immediate repeats - the most noticeable |
| Pitch jitter | up to ±5 % (≈ ±85 cents) for steps, cloth, debris; ≤ ±3 % for things with a tone (metal, glass, latches) | a `rate` spread inside the takes counts towards it; Unity Audio Random Container pitch is in cents |
| Volume jitter | ±1-1.5 dB | apply in dB, not linear |
| Layer recombination | randomise transient × body × tail independently | 6 × 6 × 4 = 144 combinations from 16 files |
| Start offset (loops) | random start per instance | avoids phasing when two identical loops play |
| Timing jitter | scattered one-shots: interval ± 30-50 % (proposal) | ARC Automatic → Offset, Time randomisation |
| Parameter-driven | speed/impulse → level, filter, layer choice | more natural than random alone |
- One sample repeated was rated 0 of 100 for realism, one sample through random filters 40-60, real takes 100 (21
  listeners): add takes before you add jitter. Six takes at 2 steps/s: each returns every 3 s → recombine layers.
- No pitch jitter on dialogue, music stingers or tuned UI motifs; strong pitch modulation can read as
  movement and mislead positional cues.
- Granular / procedural at runtime (engines, wind, rain, fire, crowds): synthesis or a plugin is code and CPU
  → unity-developer ADR. Whether a synthesised sound may ship → source ladder (references/sound-design.md).
  Model references: Farnell's patches (references/learning-sources.md): study the physics, do not ship them.
- Randomise in small amounts at several levels (bus/category, container, event, instance) rather than
  one large jitter on one level (A Sound Effect tips, 2018); for middleware loops, start at a random
  seek position (Wwise: Play + Seek action with a 0-100 % random percent).

## Unity Audio Random Container (fields checked on the 6.3 LTS manual, 2026-12; ARC since 2023.2)
- Project version and version-gated changes → `studio:stack-unity` (version baseline).
- Volume 0-1 (additive with the AudioSource) + Volume Randomization min/max; Pitch (cents) + Pitch
  Randomization; per-clip volume and enable toggles.
- Playback Mode: Sequential (no triggers/offset), Shuffle (no repeat until the pool is used), Random
  (repeats possible); Avoid Repeating Last = items before a repeat.
- Trigger: Manual (each `AudioSource.Play` advances) or Automatic → Pulse (fixed interval, e.g. auto
  rifle) or Offset (gap after the previous clip); Time + randomisation; Loop: Infinite / Clips / Cycles
  with Count + randomisation.

## Voice management
- Real vs virtual: Unity plays the loudest voices up to Max Real Voices each frame; Max Virtual Voices
  must exceed what the game requests or Unity logs warnings; Virtualize Effect turns off effects and
  spatializers on culled sources. Defaults 32 real / 512 virtual; read `AudioManager.asset` for the project.
- Priority: AudioSource 0 = highest, 256 lowest, default 128. Priority, voice split and caps per category →
  voice table in references/unity-mixer-spatial.md (Budgets), the only place for these numbers.
- FMOD: Max instances + stealing (oldest, quietest, virtualize, furthest, none); Highest priority is
  never stolen and never culled when inaudible - culled voices may restart from the beginning, so music
  stems get Highest.
- Wwise: playback limit per object/bus; virtual voice behaviour (continue, kill, send to virtual, kill
  if finite else virtual) and return behaviour (play from beginning / elapsed time / resume); "kill if finite
  else virtual" is the recommended default (verify: return-behaviour names; Wwise docs block fetch).
| Sound kind | When culled / virtual | On return |
|---|---|---|
| One-shot < 2 s | kill | - |
| Ambience / hum loop | virtual, keep time | from elapsed time (keeps phase) |
| Music stem | never (Highest) | - |
| Threat motif | never within the audible range | - |
| Dialogue | never; queue or skip with subtitle | - |

## Worst-moment voice census (per scenario)
1. Pick scenarios: max players + max enemies + combat; boss phase; busiest zone ambience; menu over game.
2. Count voices per category: weapons (shooters × layers), impacts, footsteps, creatures, threats,
   ambience (bed + emitters + scatter), music stems, VO + voice chat, UI.
3. Apply caps (per event and per category) and distance culling; compare with real voices and the
   NFR DSP ms; over budget → cut layers on distant sources before cutting events.
4. Record the table in the spec (template §4); request measurement in a build, never trust editor play.
- Profiling: Unity Profiler Audio module (playing sources, voices, DSP CPU, Streaming CPU); FMOD
  Profiler over Live Update; Wwise Profiler (voices, virtual voices, streams).

## Sources
- https://docs.unity.com/en-us/engine/6000.3/manual/audio/random-container/ui (ARC properties, 6.3 LTS)
- https://docs.unity.com/en-us/engine/current/manual/unity-editor/editor-settings-reference/comp-manager-group/class-audio-manager (real/virtual voices, Virtualize Effect)
- https://docs.unity.com/en-us/engine/current/manual/audio/reference/class-audio-clip (DSP and Streaming CPU monitoring)
- https://d1s9dnlmdewoh1.cloudfront.net/2.02/studio/troubleshooting.html (stealing, Highest priority, culled voices restart)
- https://acris.aalto.fi/ws/portalfiles/portal/67780224/DAFx20in21_paper_22.pdf (repeated sample against real takes, listening test 2021)
- https://violetrecording.com/how-to-design-sound-effects-for-games/ (3-5 variants, small pitch/volume jitter)
- https://sfxengine.com/blog/common-game-audio-mistakes (3-5 variants, ±2 semitones, ±1.5 dB rule of thumb)
- https://uhiyama-lab.com/en/notes/ue/sound-cue-vs-sound-wave-best-practices/ (pitch 0.92-1.08, ±8 %)
- https://asoundeffect.com/game-audio-tips (multi-level randomisation, Wwise random seek on loops, 2018)
