# Dialogue craft, barks, subtitle and VO constraints

## Process: stub → draft → table read → in-engine → lock
- Stub every conversation before drafting (stubbing practice: Patel, GDC 2021). Stub fields:
  purpose for play, speakers, what the player must leave knowing, choices + flags set/read,
  3-7 beat bullets, estimated line count, VO/cinematic flag, level/quest link.
- Stub too vague → design cannot build the scene; too detailed → it becomes a draft and is
  rewritten twice. Review stubs with game-designer / level-designer, then draft.
- Draft in the dialogue tool with line IDs from day one (no word processor scripts).
- Table read aloud (or TTS placeholder) → cut 20-30% (heuristic) → in-engine pass with
  timing → polish → lock before VO (see dialogue-tools-unity.md for IDs and lint).

## Line-level rules
- Concision first: every line does at least one job - character, information, choice setup,
  or tone. Cut throat-clearing openers and repeated information (Slabinski 2013).
- Character over plot: even minor NPCs want something; voice sheet per character
  (vocabulary, sentence length, what they notice, how they address the player).
  Test: hide the speaker names - can a reader still tell who talks?
- Lore stays optional; players skip forced exposition. Critical information appears in two
  channels (line + objective/journal/UI), because many players miss or forget lines.
- No faux-archaic pastiche; period or fantasy flavour from a few word choices and delivery.
- Raise questions the player wants answered (curiosity hooks) instead of answering early.
- Choice options state intent clearly; if the option is a paraphrase, the spoken line must
  not surprise the player - use intent tags (`[Lie]`, `[Threaten]`) or show the full line.
- Interruptions: mark lines that may be cut off by gameplay; never put required info there.

## Barks (systemic lines)
- Rule-based selection (Ruskin, Valve, GDC 2012): each line carries a concept (e.g.
  `OnReload`) and criteria over world facts; the query picks the line whose criteria match
  most specifically; write "memory" facts (said X, seen Y) to stop repeats. Writers author
  criteria as data, not code. Yarn Spinner 3 saliency gives similar selection in-tool.
- Barks are UI: they announce state (spotted, reloading, low health, objective). Pair each
  gameplay-critical bark with a visual/caption cue (deaf and sound-off players).
- Variety budget per concept by frequency: frequent concepts need several variants plus
  cooldowns (heuristic: 3-5+ variants for per-minute concepts; confirm in playtest by
  counting repeats per session). Priority: critical info > reactions > ambient chatter.
- Keep barks short (one breath) so they don't overlap and fit one subtitle line.
- Bark spec fields: see story-structures.md (Barks & systemic dialogue).

## Subtitle-aware writing
| Constraint | Value | Source |
|---|---|---|
| Characters per line | ≤ 42 (TV/streaming); ~38 recommended for games | Netflix TTSG; Hamilton 2015 |
| Lines per subtitle | 2 (3 only in exceptional cases) | Netflix; Hamilton |
| Reading speed | ≤ 20 chars/s adults, ≤ 17 chars/s children | Netflix TTSG |
| Display time | ~1 s for one word; ~2-2.5 s per full line; more for young children | Hamilton (citing BBC) |
| Gap between subtitles | ~0.25 s so the change is visible | Hamilton |
- A spoken line of N characters needs ≥ N/17-20 seconds on screen; if VO is faster, split
  the line or edit the subtitle minimally (keep meaning, never add information).
- Split at natural pauses: break after punctuation or before conjunctions/prepositions;
  never between article and noun, first and last name, or verb and its auxiliary/negation.
- Speaker name when the speaker is not obvious; captions in brackets for important sounds.
- Write source lines that fit ≤ 2 subtitle lines; split longer speeches into separate IDs.
- Subtitle display/settings (size, background, presets) → ux-ui-designer (accessibility).

## VO script (writer deliverable; IGDA LocSIG v22)
- Columns: file name (= line ID), speaker, line, context/direction, emotion, recording
  constraint (wild / time-synced / lip-synced), max duration for timed lines, scene order.
- Order the script chronologically by scene so actors (often voicing several characters)
  understand context; translate stage directions too.
- Time-synced = must match scripted action; lip-synced = lips visible (cutscenes). Synced
  lines can take up to 4x longer to record per language - keep them few and say how much
  length leeway each line has.
- Deliver source audio and reference video for synced lines to loc/recording teams.
- Casting package per character: description, image, source-language voice sample.
- Lock per scene before recording; changes after lock go through a pickup list by line ID.

## Beginner mistakes → fix
| Mistake | Fix |
|---|---|
| Writing scenes before structure and stubs are agreed | stub, review, then draft |
| Lore dump in the first hour | optional codex, item text, environmental story |
| Every character sounds like the writer | voice sheet + hide-the-names test |
| Required info in one skippable line | second channel (objective, journal, UI) |
| Choice text promises one tone, line delivers another | intent tags or full-line options |
| One variant per frequent bark | variants + cooldowns + memory facts |
| VO lines too long for reading speed | split to ≤ 2 subtitle lines each |
| Puns/idioms in functional text | plain text; puns only in flavour with loc note |
| Scripts in a word processor without IDs | author in the dialogue tool with IDs |
| Unbounded branching (time cave) | branch-and-bottleneck or storylets (story-structures.md) |

## Sources
- Patel, "Breaking Design Bottlenecks with Dialogue", GDC 2021 https://www.gdcvault.com/play/1027410/Breaking-Design-Bottlenecks-with-Dialogue
- Slabinski, "8 key principles of writing effective game dialogue", Game Developer 2013 https://www.gamedeveloper.com/game-platforms/8-key-principles-of-writing-effective-game-dialogue
- Ruskin, "AI-driven Dynamic Dialog through Fuzzy Pattern Matching", GDC 2012 (slides) https://cdn.fastly.steamstatic.com/apps/valve/2012/GDC2012_Ruskin_Elan_DynamicDialog.pdf
- Hamilton, "How to do subtitles well", Game Developer 2015 https://www.gamedeveloper.com/audio/how-to-do-subtitles-well-basics-and-good-practices
- Netflix, English (USA) Timed Text Style Guide https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide
- IGDA LocSIG, Best Practices for Game Localization v22 (2021) https://igda.org/resources-archive/best-practices-for-game-localization/
- Yarn Spinner, Storylets and saliency https://docs.yarnspinner.dev/write-yarn-scripts/advanced-scripting/storylets-and-saliency-a-primer
