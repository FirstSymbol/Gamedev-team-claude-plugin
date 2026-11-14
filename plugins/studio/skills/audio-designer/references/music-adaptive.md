# Adaptive music plan
Read when: writing `music-plan.md`, a music recipe, or the scheduling needs for unity-developer.

## Take from direction first
- Where music plays at all (e.g. only in combat; silence/ambience elsewhere), number of vertical layers
  (typically 4-6 stems on one bar grid), entry (stinger or build ≤ 2 bars), exit (drop to silence),
  timbres, harmonic rules, loudness of the full mix and stingers (stems normalised as a set, not one by one).

## Plan contents
| Field | Content |
|---|---|
| Intensity parameter | 0-1 from gameplay (e.g. boss HP phase, players downed, objective progress, enemy count) - formula agreed with game-designer |
| Stem map | stem → intensity range where it fades in/out, fade time (beats), bus `Music` |
| Grid | bpm, bars per loop (integer), key/mode, loop length = whole bars |
| Transitions | vertical: volume crossfades any time; horizontal (section change, stingers) only on bar/beat boundaries |
| Stingers | fight start, phase change, objective event, victory (to silence), wipe |
| Ducking | music ducks under speech (e.g. -4 dB) and player shots (e.g. -3 dB, 250 ms) |
| Exit | fade to silence over N bars, then ambience returns |

## Scheduling (needs from unity-developer)
- All stems start on the same `AudioSettings.dspTime` via `AudioSource.PlayScheduled`, scheduled
  ~100-200 ms ahead; per-stem volumes follow intensity (vertical layering stays sample-aligned).
- Bar-quantised stingers/section changes: schedule at the next bar boundary computed from the start
  dspTime; `SetScheduledEndTime` for gapless swaps. A custom scheduler is architecture → ADR via
  tech-lead-architect.
- Stems are seamless loops of whole bars (tails wrapped into the loop start).
- Streaming load type for stems; each playing stem counts as one voice in the budget.
- With FMOD/Wwise the same plan maps to a music event with a parameter and transition markers; the
  integration stays with unity-developer.

## Checks
- Per stem and full mix: loudness per targets, loop seam below the tool threshold, identical length in samples.
- Intensity sweep render (offline 0 → 1 → 0) for the human's listening review, with metrics per segment.
- Music never masks threat motifs or radio: at full intensity the occluded motif stays distinct.

## Sources
- https://docs.unity.com/en-us/engine/6000.3/script-reference/unityengine/audiosource/playscheduled (verify page for your version)
- https://docs.unity3d.com/ScriptReference/AudioSettings-dspTime.html
- https://www.sbgames.org/proceedings2021/ComputacaoFull/218081.pdf (adaptive audio manager: vertical layering + horizontal resequencing)
