# Audio direction: the audio bible, SFX lists, slot sound sets (audio-designer owns)
Read when: writing or changing the audio bible, a feature's SFX list, a slot/casino sound set, or asking
art-director for the mood/style sign-off. Loudness targets → references/mix-loudness-accessibility.md;
import presets → references/unity-mixer-spatial.md; music techniques → references/music-adaptive.md.

## Ownership
- audio-designer owns the audio bible, music direction, loudness targets and import presets; every
  change goes into the bible's changelog with a reason.
- art-director approves mood and style only (pillars, palette words, references), so picture and sound
  tell one story; LUFS, true peak, LRA, presets and voice budgets are not an art sign-off.
- "Sounds right" is the human's ear; numbers come from a meter or the build tool, never from memory.
- Middleware choice → tech-lead-architect ADR (inputs: references/middleware.md); licences, union and AI
  voice clauses → compliance-advisor.

## Audio bible (`.team/specs/audio/audio-bible.md`)
1. **Pillars**: 3 adjectives tied to game pillars (e.g. "Bright, tactile, celebratory").
2. **Palette**: instrumentation/genre for music; material vocabulary for SFX (wood, coin, glass, synth);
   what is forbidden (e.g. no realistic gunfire in a cozy game).
3. **Feedback language**: one UI sound family (one synth or foley family); rising contour = gain,
   falling = loss/cancel; loudness hierarchy of feedback.
4. **Music**: themes per area/mode, emotional arc, adaptive rules and parameters, loop lengths, stingers.
5. **Voice**: casting notes, tone, processing (radio, creature), VO vs barks vs walla.
6. **Mix**: anchor, pillars, bracket, bus tree, priority/ducking rules, loudness targets per platform.
7. **Tech**: formats, sample rates, voice limits, middleware, naming prefixes (`SFX_`, `MUS_`, `VO_`;
   the naming rule itself → `studio:art-director` (asset-specs-and-pipeline)).
8. **References**: tracks/games described with what to take (tempo, timbre, density), never copied.
- Sign-off: send sections 1, 2, 4 and 5 to art-director; record "mood approved by art-director <date>".
  Sections 6-7 need no art sign-off; target changes are announced to the team, not approved by art.

## SFX list per feature (columns of templates/sound-spec.md)
- One row per game/UI event that needs sound; event names match code/analytics hooks
  (`ui_button_tap`, `reel_stop_1`). Repeated sounds get variants (Quality bar: ≥ 6).
- Every UI state with visual feedback gets an audio decision: a sound or an explicit "silent".
- Sounds that carry gameplay information are flagged `gameplay-info`: they need a visual or caption
  equivalent (references/mix-loudness-accessibility.md, captions).

## Slot / casino sound set baseline
| Event | Direction |
|---|---|
| Spin start | short, punchy, same every time (habituation is fine) |
| Reel loop | low-intensity texture under a 1-2 s spin; ends with the stops |
| Reel stop 1..5 | short thud/click, slight pitch rise per reel |
| Anticipation (e.g. 2 scatters landed) | rising tension on remaining reels; only on genuine outcomes |
| Line win small | short chime proportional to value |
| Rollup | loop with pitch/intensity steps per tier; ends on value lock |
| Big/Mega/Epic win | tier stings + music swell; skippable together with the visuals |
| Bonus trigger / free spins | distinct motif reused across the feature |
| UI tap / error / insufficient funds | soft, non-punishing |
- UKGC RTS 14F: no celebratory audio for returns ≤ stake (real money); default to the same rule in
  social casino (`studio:domain-igaming`, responsible-gambling-and-aml).
- Sound is never the only win indicator: many mobile players play muted.
- Tier thresholds are data owned by economy-monetization-designer; win visuals → art-director.

## Sources
- https://www.gamedeveloper.com/audio/the-game-audio-mixing-revolution (Bridgett 2009: audio lead sets anchor, mix, targets)
- https://gameaudiolearning.com/knowledgebase/how-to-mix-and-qa-test-your-game (anchor, pillars, mix phases)
- https://audiokinetic.com/en/mastering-a-game-with-wwise-part1 (loudness targets in the mix plan)
- https://www.gamblingcommission.gov.uk/ (online slots game design rules, RTS 14F, in force 2021-10-31)
- https://gameaccessibilityguidelines.com/ensure-no-essential-information-is-conveyed-by-sounds-alone/ (no info by sound alone)
