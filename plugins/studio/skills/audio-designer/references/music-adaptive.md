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

## Choosing the technique
- Vertical layering = fade stems by a parameter; horizontal re-sequencing = switch segments at bar/beat
  points; stingers = short one-shots synced to the beat; transitions = bridge segments or tails, no hard cuts.
- Parameters (`intensity` 0-1, `state` menu/explore/combat/bonus, `streak`) and the values that trigger
  each change are written in the audio bible §4 (references/audio-direction.md).
- Loop points on bar lines, delivered with tails; menu loops 1.5-3 min to delay fatigue (heuristic);
  slots: base-game loop short and unobtrusive, bonus music distinct.
| Need | Use | Why |
|---|---|---|
| Fast intensity changes inside one state | vertical layering | adding layers to one cue is less jarring than switching cues |
| Different places / modes / story beats | horizontal re-sequencing | new material; switch on bar/phrase points or via a bridge |
| One-off events over the music | stingers | short phrase, key-compatible with the current harmony |
| Long sessions in one place | looping + randomised phrase order/start points | delays fatigue |
| Both state and intensity | horizontal sections, each with its own stems | common combined design |

## Horizontal re-sequencing details (Phillips, Game Developer 2021)
- Write music as segments (a few to many bars) with exit markers on beats, bar starts or hand-picked
  musical points; the engine may switch only at markers.
- Decide per state: overt transitions (audible section changes that signal progress, e.g. verse →
  chorus) or hidden ones (boss phases escalating without a seam); record the choice in the plan.
- Variety: more, shorter segments in randomised order keep exploration unpredictable (Spyder used 30+
  segments per level); include silence segments in stealth/puzzle play so players can think.

## Transition matrix (one row per from → to pair that can happen)
| From | To | Sync point | Transition | Fade |
|---|---|---|---|---|
| Explore | Combat | next beat | stinger or 1-2 bar build, then combat section | old out 1 bar |
| Combat | Explore | next bar | exit tail / "victory" stinger, then silence | stems out 2-4 bars |
| Combat | Boss | next bar | bridge segment | crossfade 1 bar |
| Any | Death / wipe | immediate | death stinger (2-3 variants), music to silence | 0.5 s |
| Any | Pause menu | immediate | duck -10 dB or low-pass (snapshot) | 0.3 s |
- Every reachable pair needs a row; unlisted pairs get the default (next bar, 1 bar crossfade).
- Re-entry rules: combat flickering on/off within seconds → hold combat for a minimum time (e.g.
  8-15 s, proposal) before exiting, so music does not ping-pong.
- Stingers: ≥ 2-3 variants for frequent ones (death, objective); written to work over any chord of the
  current section or one stinger per key; cooldown per stinger type.

## Middleware mapping (when the ADR picks one; see references/middleware.md)
- FMOD: one music event per mode; intensity = parameter driving stem volumes; sections on the
  timeline with destination markers and transition regions quantised to beat/bar; stingers via
  separate events or instruments quantised to the music tempo (verify: FMOD 2.03 glossary has no
  stinger entry; check the manual's transition/quantization chapters).
- Wwise: Music Switch Container per state with transition rules (sync to next bar/beat/exit cue,
  transition segment), Music Playlist Container for section order, stems as tracks with RTPC volume,
  stingers per trigger (Wwise-201 topics: music segment as stinger, trigger, transition segments;
  rules evaluated bottom-up over a default rule - Audiokinetic Q&A).
- Unity Audio: everything below is code; keep the same tables so a later switch reuses them.

## Scheduling (needs from unity-developer)
- All stems start on the same `AudioSettings.dspTime` via `AudioSource.PlayScheduled`, scheduled
  ~100-200 ms ahead; per-stem volumes follow intensity (vertical layering stays sample-aligned).
- Bar-quantised stingers/section changes: schedule at the next bar boundary computed from the start
  dspTime; `SetScheduledEndTime` for gapless swaps. A custom scheduler is architecture → ADR via
  tech-lead-architect.
- Stems are seamless loops of whole bars (tails wrapped into the loop start).
- Streaming load type for stems; each playing stem counts as one voice in the budget.
- Virtualised or culled stems restart out of sync: stems never virtualise (references/runtime-variation-voices.md).

## Checks
- Per stem and full mix: loudness per targets, loop seam below the tool threshold, identical length in samples.
- Intensity sweep render (offline 0 → 1 → 0) for the human's listening review, with metrics per segment.
- Music never masks threat motifs or radio: at full intensity the occluded motif stays distinct.

## Sources
- https://docs.unity.com/en-us/engine/6000.3/script-reference/unityengine/audiosource/playscheduled (6000.3 page checked 2026-11-15; change the version segment for other editors)
- https://www.audiokinetic.com/qa/4995/avoid-music-switch-transition-passing-through-certain-screens (transition rule order)
- https://docs.unity3d.com/ScriptReference/AudioSettings-dspTime.html
- https://www.sbgames.org/proceedings2021/ComputacaoFull/218081.pdf (adaptive audio manager: vertical layering + horizontal resequencing)
- https://gamedeveloper.com/audio/horizontal-resequencing-and-dynamic-transitions-for-game-music-composers (Phillips 2021: segments, markers, overt vs hidden)
- https://online.berklee.edu/takenote/?p=14985 (horizontal re-sequencing, vertical remixing, stingers, key-compatible stingers)
- https://d1s9dnlmdewoh1.cloudfront.net/2.02/studio/troubleshooting.html (culled voices restart, music desync)
