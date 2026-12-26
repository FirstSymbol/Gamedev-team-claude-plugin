# music-brief-<cue> | owner: audio-designer | status: draft | <YYYY-MM-DD>
Inputs: cue request <path §>, audio bible <§ music>, states and intensity <music-plan.md §>, verdicts.md <earlier versions>
One file per cue: `.team/specs/audio/music-brief-<cue>.md`. How to choose each number → references/music-composition.md.

## 1. Situation (words of the game, not of music)
| Field | Fill in |
|---|---|
| Place or event, what the player does | <...> |
| Feeling in two words; must not feel like | <...>; not <...> |
| Stay in seconds: shortest / usual / longest | <..> / <..> / <..> |
| Comes from → goes to; change on beat, bar or 4 bars | <...> → <...>, <...> |
| Sounds that must stay audible, their notes or bands | <...> |
| References described by tempo, players, density; never copied | <...> |
| Forbidden: instruments, clichés, quoted tunes | <...> |

## 2. Decisions
| Field | Value | Source or reason |
|---|---|---|
| `key`, `bpm`, `meter`, `swing` | <...> | feeling table, genre sheet |
| Bars; seconds = bars × 240 ÷ BPM; passes = usual stay ÷ seconds | <...> | > 2 passes: add a version without tune |
| Onsets per second; tune centre; highest note | <...> | <...> |
| Players, recorded ones first; colour kept back for the climax | <...> | <...> |
| `lufs`, loop or one-shot, variants | <...> | audio bible §<...> |

## 3. Form (one line per section, chords in tool syntax)
- A, bars 1-8, density .7: `<chord | chord | ...>`; tune: idea; new here: <player, rhythm>; gone: <...>
- B, bars 9-16, density <..>: `<...>`; tune: <other player, height>; new here: <...>; gone: <...>
- Idea, 2 bars: `<note:beats ... | ...>`; its feature: <leap / dotted figure / repeated note>
- Highest note in bar <n>. Seam: last chord <V, IV or bVII> → first chord; last tune note → first: <≤ 7 st>

## 4. Layers
| Layer | `on` [start, full] | Tracks | Why this subset is complete alone |
|---|---|---|---|
| bed | [0, 0] | <...> | bass note, movement in every bar |

## 5. Checks before the human listens
- [ ] `music_make.py score.json --check`: no codes, or a reason per code; the same for a copy per layer step
- [ ] Read bar by bar for "Faults no code finds". Numbers: theme <..>, steps <..>, contrast <..>, last_bar <..>
- [ ] Rendered with recordings (`still_synth` empty or wanted); `audio_check.py`: no fail (`seam` → references/music-rendering.md)
- [ ] Listening page: ≥ 2 passes of the loop, every layer step, one question per thing to judge
Verdict of the human, word for word, with date and page: <...> (copy it to verdicts.md)
