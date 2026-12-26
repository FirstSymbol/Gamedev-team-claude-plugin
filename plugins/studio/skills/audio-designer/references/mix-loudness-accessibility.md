# Final mix: loudness targets and sessions, dynamic range presets, audio accessibility
Read when: setting loudness targets, measuring a build's mix, specifying dynamic range presets, or
writing the caption and visual-indicator list. audio-designer owns the targets (references/audio-direction.md);
subtitle/caption UI, sizes and settings screens → `studio:ux-ui-designer` (accessibility); mastering
chain code → unity-developer.

## Loudness targets (audio-designer sets them in the audio bible §6)
| Target | Value | Source |
|---|---|---|
| Console/PC integrated (home) | -24 LUFS ±2 LU | ASWG-R001 and GANG IESD agree |
| Mobile/handheld integrated | -18 LUFS ±2 LU or -16 LUFS ±2 LU | the sources disagree: ASWG-R001 portable / IESD mobile; choose one in the bible, -17 fits both windows (start value) |
| True peak max | -1 dBTP | both |
| Loudness range (LRA) | no limit for home in either text; mobile 10-15 LU | IESD; measure it and write it down |
- These are targets of a play session of ≥ 30 min, not of one file. File targets per class come from the bible;
  their metric (LUFS-M max or LUFS-I) and the dual-mono convention → references/audio-qa.md.
- PC has no standard: use the home row unless the project decides otherwise (record it in the bible). Web: no norm
  found either, use the mobile row.
- Levels inside running games as a first guess (9 games, weak evidence): dialogue -21, effects -22, combat
  music -29 (-23 to -35), exploration music -34 (-30 to -40) LUFS. Set music back in the mixer, not in the file.
- Heard over music (masking model on 7 tracks; LUFS-M max of the sound minus momentary loudness of the music): steps need
  0 LU, at -6 only 30 % of their energy is audible; bells and lasers hold to -6, punches, confirm and error tones to -12;
  a click stays weak even at +6: give it a band the music leaves free.
- Mix order: dialogue (or the core-mechanic sound) is the anchor; music ducks under VO; SFX priority by
  gameplay importance (references/unity-mixer-spatial.md, ducking values).
- Phone speakers reproduce little low bass (roughly below ~300 Hz, device-dependent; verify): give key
  low sounds mid/high harmonics.

## Mix process across production (not only at the end)
| Phase | Do | Why / evidence |
|---|---|---|
| Pre-production | name one **anchor** (dialogue or the core-mechanic sound) and the **pillars** (frequent or high-information sounds); set the bracket: loudest event vs quietest baseline (Fable II: troll slam vs player footsteps) | every level is set relative to the anchor; the bracket is the game's dynamic range |
| Pre-production | plan radii as a family per category (one scale factor moves them all) | Fable II treated radius as at least as important as volume |
| Production | mix as you go; import each category at consistent levels; build a "beautiful corner" (one area, a few weapons, footsteps at ship quality) as the reference | final mix time is rarely granted; per-file fixes later cost more |
| Production | ask per scene "what does the player most need to hear now?"; mix beats coverage | players notice too loud more than missing |
| Polish | book a final mix block at project start: 2 days minimum, about 1 week ideal (Fable II); Prototype 2 and Scarface each took 3 weeks | ear fatigue; schedule breaks |
| Polish | monitor at one calibrated reference level (Prototype: 79 dB) and A/B against 1-2 shipped games in the genre | dev builds drift to "everything at max" |
| Post-release | mix post-mortem: what masked what, which presets players chose | feeds the next title's anchor and bracket |
- Mix states (snapshots): broad states override (cutscene, menu, Downed); small relative dips blend (-2 dB
  ambience under an explosion); scope only the properties a state needs (pause lowers music, leaves
  ambience); one snapshot per cutscene type; define what happens when two ducks overlap before shipping -
  stacked duck snapshots were a Prototype 2 bug class. FMOD semantics → references/middleware.md.
- Dialogue ducking in tiers by context (Prototype 2: subtle few dB / standard mission VO / extreme for dense
  action) instead of one fixed duck; even gibberish speech needs a duck or it reads unimportant (LittleBigPlanet).
- Loop fatigue: long non-essential loops fade down after a while (LittleBigPlanet: about 15 s after start,
  over about 30 s); beds get scatter variation instead of a louder loop.
- Panning conventions (Prototype 2): dialogue and HUD centre (positional NPC lines excepted), music L/R,
  ambience quad/surround.
- Context loudness map, not one number: Prototype 2 measured story cutscenes ≈ -23, action ≈ -19,
  intense action peaks ≈ -13 LU and shipped about -19 overall - write per-context ranges in the mix plan.

## Loudness session (per platform output)
1. Build, not editor; output mode as shipped (stereo speakers, headphones, 5.1 if supported);
   default settings and each dynamic range preset.
2. Capture ≥ 30 min of representative play: a cross-section of the whole title
   (explore, peak combat, menu, cutscene), never one isolated level (Sony guidance, 2012).
3. Measure per ITU-R BS.1770 / EBU R 128: LUFS-I, LRA, max short-term, max momentary, true peak; per
   segment and whole session; scalars only into `.team/reports/audio/loudness-<platform>-<iter>.md`.
   Capture the digital output (HDMI de-embedder or in-app capture); AV receivers may not pass 1:1 level.
4. Compare with the targets table above. EBU R 128's -23 LUFS is a broadcast target (v5.0, 2023: ±1.0 LU only
   where the exact value cannot be reached, ±0.2 LU for measurement error): use its method, not its target.
5. Cutscenes and menus within ±2 LU of gameplay integrated (proposal); no stinger above the momentary
   ceiling set for combat.
- Check fold-downs: mono sum (wide stereo beds can cancel), phone speaker (no low bass: key low sounds
  need mid harmonics), earbuds, TV speakers.

## Dynamic range presets (mastering snapshots on the master bus)
| Preset | For | Processing (start point) |
|---|---|---|
| Wide / Home theatre | calibrated speakers, quiet room | minimal master compression, full LFE |
| Standard / TV (default) | living-room TV | moderate compression, master ≤ -1 dBTP |
| Night / Low | low volume, shared rooms | heavy compression, low-frequency cut, lower ceiling, LFE muted |
| Headphones | headsets | as Standard; optional HRTF for 3D (spatializer ADR) |
- The stock Unity mixer has a Compressor but no limiter, and on Web only group volume works: there a preset is a
  set of volumes, or a second set of files (references/unity-mixer-spatial.md).
- Precedents: Wwise ships Night Mode mastering presets (heavy compression, reduced lows, LFE muted); Rocket
  League offers Night / default / Theater; Arc Raiders' Night Mode makes quiet footsteps louder, but also the
  quiet ambience that masks them (press reports, 2025): test both ways.
- Competitive games: compression changes footstep audibility → game-designer signs off fairness.
- Measure LRA per preset; each preset is a separate row in the loudness report.

## Captions and sound list (audio-designer owns the content; texts go through narrative-designer loc)
| Field | Rule |
|---|---|
| Event ID | from the event table; only sounds that carry information not already shown on screen |
| Caption text (loc key) | meaning over acoustics: "[generator failing]" not "[buzzing]"; mixed case; short |
| Speaker / source | speaker name on change; "(on radio)" for remote voices |
| Direction | `<` / `>` when the source is off-screen |
| Category | dialogue / bark / cinematic / ambient / important SFX - independently toggleable |
| Priority + merge | merge repeats ("[footsteps]" once, not per step); priority when slots are full |
| Music | "<music intensifies>" when music carries state; licensed songs: title and artist |
- XAG 104: subtitles on by default or settable before the first audio; ≤ 40 chars/line, ≤ 2 lines;
  speaker identification; captions for important sounds with spatial indication.

## Visual sound indicators (data the audio-designer supplies)
- Flag events `gameplay-info` → indicator feed: type icon, direction, distance band, priority, lifetime.
- Exclude own-player sounds; cap simultaneous indicators (start 4-6, proposal); threats > footsteps >
  gunfire > interactables (order from game-designer).
- Mute test: a first-time player plays muted; anything that blocks progress needs a visual
  (Game Accessibility Guidelines).

## Settings the mix must support (XAG 105)
- Separate volume (and mute) for: music, voice-over, active SFX (gameplay-critical), background /
  ambient SFX, narration, voice chat (+ UI and master); each maps to a bus or VCA in the mixer plan.
- Spatial audio option for important sounds; stereo → mono toggle (mono must keep every cue audible;
  direction then comes from visuals); pause for cinematics and audio events ≥ 3 s (live multiplayer
  exempt); lower or mute game audio when a screen reader speaks.
- Comfort: toggles for tinnitus/ringing effects and very loud jump-scare stingers (sound-design.md).

## Sources
- https://www.gameaudiopodcast.com/ASWG-R001.pdf (Sony ASWG-R001 v1.10, 2013: home -24 ±2, portable -18 ±2 LUFS, ≤ -1 dBTP, ≥ 30 min of play)
- https://www.audiogang.org/wp-content/uploads/2015/04/IESD-Mix-Ref-Levels-v03.02.pdf (GANG IESD, 2015: home -24 ±2, mobile -16 ±2 LUFS, mobile LRA 10-15 LU)
- https://www.itu.int/rec/R-REC-BS.1770 (loudness and true-peak measurement)
- https://his.diva-portal.org/smash/get/diva2:1790653/FULLTEXT01.pdf (levels of music, dialogue and effects in 9 games, thesis 2023)
- https://www.gamedeveloper.com/audio/the-game-audio-mixing-revolution (Bridgett 2009: Scarface, LBP, Fable II, Prototype mixes)
- https://gamedeveloper.com/audio/notes-from-the-mix-i-prototype-2-i- (Bridgett 2012: ducking tiers, context loudness, panning)
- https://gameaudiolearning.com/knowledgebase/how-to-mix-and-qa-test-your-game (anchor, pillars, mix phases)
- https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-104-subtitles-captions (XAG 104; as of 2026-12)
- https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-105-audio-accessibility (XAG 105: separate volumes, mono, spatial, pause; as of 2026-12)
- https://gameaccessibilityguidelines.com/ensure-no-essential-information-is-conveyed-by-sounds-alone/ (mute test)
