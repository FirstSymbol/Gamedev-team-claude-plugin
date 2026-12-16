# Voice-over pipeline: lines, takes, barks, localisation, lip-sync handoff
Read when: planning VO, bark rules, VO localisation, or lip-sync deliverables. Line text and loc
strings → narrative-designer; casting tone and voice mood → audio bible §5 (references/audio-direction.md,
mood approved by art-director); talent contracts and AI voice clauses (e.g. SAG-AFTRA interactive
agreement) → compliance-advisor; dialogue runtime and lip-sync integration → unity-developer.

## Script sheet and recording spec
- Script sheet: `LineID | Character | Context | Line | Direction | Max duration | Loc notes`;
  LineID = loc key = file stem (`VO_<Char>_<LineID>_<lang>.wav`).
- Recording: 48 kHz/24-bit, dry, consistent mic distance; deliver edited, breaths attenuated, true
  peak ≤ -1 dBTP, levelled per category (below).
- Localised VO: time-constrained lines (±10 % of source for lip-sync/cutscenes) vs wild lines; FIGS +
  JA/KO/ZH typical sets; subtitles always available. Never clone a voice without written consent.

## Line lifecycle (one tracker row per line × language)
`Written → Locked → Recorded → Selected → Edited → Implemented → Localised → Verified`
- Line ID is stable from the first draft; ID = loc key = file stem (script sheet above). Changed
  meaning → new ID; changed wording → revision++ and a re-record flag, never a silent overwrite.
- Extra tracker columns beyond the script sheet: Type (dialogue, bark, effort, system/announcer),
  Trigger/context, Priority, Revision, Status per language, Max duration, Subtitle category.
- Dialogue tools assign IDs for you (e.g. Yarn Spinner `#line:<id>` tags; a strings file cannot be
  generated until every line has one) - reuse those IDs, do not invent a second key.
- Take log per session: line ID, script revision, take number, source file, selected flag, notes,
  pickups needed. Script lock per milestone; pickups batched, not line by line.
- Planning heuristic (one practitioner, A Sound Effect tips 2018): an experienced actor covers about
  300 lines in a 4 h session; budget 3-4 h of editing/implementation per studio hour. Replace with the
  project's measured rate after the first session.

## Edit and delivery
- Trim so speech starts within a few ms of file start (leading silence feels like lag); keep natural
  tails; remove clicks, plosives, mouth noise; attenuate breaths consistently per character.
- Loudness: dialogue is the mix anchor; level per category (dialogue, barks, efforts, radio) to the
  targets (mix-loudness-accessibility.md); ≤ -1 dBTP; no limiting before import (Bridgett 2012).
- Same named processing presets for in-game and cutscene versions of a line (radio, helmet) so a voice
  does not change character between gameplay and cinematics (Prototype 2).
- Processing (radio, helmet, PA, creature) as named presets; offline when the line count is small,
  runtime when lines are many or the state varies (code → unity-developer).
- Efforts/vocalisations per character: pain, exertion, jump, land, death, breath states; 3-6 variants
  each, shuffled.
- Unity: per-language Addressables groups or Localization Asset Tables; VO load type per the import
  presets (unity-mixer-spatial.md); middleware: per-language banks (references/middleware.md).

## Barks system rules (spec for unity-developer; values are proposals)
| Field | Start value | Why |
|---|---|---|
| Priority classes | critical callout > combat > reaction > idle chatter | info first |
| Cooldown per speaker | 3-5 s | no chatter walls |
| Cooldown per bark type (global) | 10-30 s | avoids every NPC saying it |
| Anti-repeat | same line not within the last N plays of its pool | repetition fatigue |
| Concurrent barks | 1 per speaker, 2-3 global | intelligibility |
| Interruption | only a higher class interrupts; fade 50-100 ms | no cut syllables |
| Distance cull | beyond game-designer range → skip, not virtualise | stale lines later |
| Subtitle category | bark (separately toggleable per XAG 104) | accessibility |

## Localisation
- Line types: lip-synced (cinematics, strict timing), time-constrained (fits an in-game slot), wild
  (free length); source-language reference audio + context + max duration go to vendors.
- Missing localised line → fallback to source audio with localised subtitles; never silence.
- Re-recording a source line invalidates localised takes of that ID → status reset per language.
- Lines with gameplay info also exist as subtitle text (references/mix-loudness-accessibility.md).

## Lip-sync handoff
| Tool | Type | Notes |
|---|---|---|
| Rhubarb Lip Sync | offline CLI, open source | WAV/OGG in; 6 basic + 3 extended mouth shapes (A-F, G, H, X); PocketSphinx (English) or phonetic (language-independent) recogniser; TSV/XML/JSON out; best for 2D/stylised |
| uLipSync | Unity package, MIT | MFCC-based, Job System + Burst, per-character profile calibration, bake to AnimationClip / Timeline |
| SALSA LipSync Suite | Asset Store, commercial | no official Unity 6 statement found (2026-11-15); an Asset Store review reports null refs in Eyes/ManualEmote on Unity 6 - test those modules before buying |
| Oculus/Meta Lipsync | end-of-life | successor Meta Movement SDK (audio-based face tracking, 15 visemes, Quest) |
- Audio-designer delivers: final edited WAV per line and language + transcript text + timing; viseme
  or mouth-shape set agreed with creature-designer / blender-mcp-animator (face rig shapes).
- Bake offline for authored lines (deterministic, cheap); runtime analysis only for voice chat or
  generated speech.

## Placeholder and AI voice
- TTS scratch lines are PLACEHOLDER, tracked as such, replaced before content lock.
- Shipping AI-generated voice = AI content: Steam's content survey covers pre-generated and
  live-generated sound; voice cloning only with explicit written consent → compliance-advisor.

## Sources
- https://docs.yarnspinner.dev/yarn-spinner-for-unity/assets-and-localization (line IDs, localised line assets)
- https://inlingogames.com/blog/what-should-a-voiceover-script-contain/ (VO script fields: file name, line, intonation, timing)
- https://github.com/DanielSWolf/rhubarb-lip-sync (Rhubarb features)
- https://gamedeveloper.com/audio/notes-from-the-mix-i-prototype-2-i- (VO normalised, no pre-import limiting, shared radio presets)
- https://asoundeffect.com/game-audio-tips (VO session planning heuristic, 2018)
- https://github.com/hecomi/uLipSync (uLipSync features, MIT)
- https://assetstore.unity.com/packages/tools/animation/salsa-lipsync-suite-148442/reviews (SALSA Unity 6 user report)
- https://developers.meta.com/horizon/documentation/unreal/audio-ovrlipsync/ (Lipsync end-of-life, Movement SDK)
- https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/104 (bark/cinematic subtitle toggles)
- https://partner.steamgames.com/doc/gettingstarted/contentsurvey (AI content disclosure covers sound)
