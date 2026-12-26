# Sound scripts: which one, in what order, commands, files, refusals
Read when: making, changing or checking any sound or music with the pack scripts. What to put into a recipe →
references/sfx-recipes.md; which source → source ladder in references/sound-design.md; scores → references/music-composition.md,
music-rendering.md; what a finding means → references/audio-qa.md; machine ear → references/machine-ear.md.

Needs Python 3.10+ with numpy; ffmpeg only packs music on the listening page; `audio_ear.py` also needs onnxruntime.
Every script prints one line that starts with `@@JSON@@` and explains its fields with `--help`. Exit code: 0 fine, 1 the call or
the recipe is wrong, 2 written or checked, but something needs an answer. An answer is a changed recipe or one written reason.

## The order of work for a sound (do not skip a step)
| # | Step | Command or file | Go on when |
|---|---|---|---|
| 1 | Name the event: what touches what, how big, where, how often, what it tells the player | templates/sound-spec.md | one sentence a stranger could act out |
| 2 | Look for a real recording of that very thing | `sound_fetch.py find --to CLIPS "door creak"`, then `clips --to CLIPS ID ID` | title AND label name the object; none → next rung of the ladder |
| 3 | Look at the single blows of each clip | `sound_fetch.py hits --to CLIPS ID` | ≥ 3 good hits, or a passage that holds the whole event |
| 4 | Write the recipe, start from the nearest one in assets/sfx_book.json | references/sfx-recipes.md | - |
| 5 | Render | `sfx_make.py book.json --only NAME --clips CLIPS --out OUT` | exit code 0 |
| 6 | Defects | `audio_check.py OUT` | no `fail`, every `warn` answered |
| 7 | A program version of a real thing: compare with ONE real recording of it, or with the takes the human accepted | `audio_check.py OUT_ONE_SOUND --ref REAL.wav` | distance ≤ 1 (0.0 passed 2 of 2, ≥ 3.1 passed 0 of 7) |
| 8 | Machine ear, if it is installed | `audio_ear.py OUT --ears EARS` | the first names and tags hold nothing the brief does not (machine-ear.md) |
| 9 | Page for the human, ≤ 12 sounds, open it for them | `listen_page.py OUT --out page.html --title T --brief brief.json` | verdicts are back, good takes marked by number |
| 10 | Verdicts word for word into `.team/specs/audio/verdicts.md`; "good" → `"state": "approved"` in OUT/manifest.json | sound-design.md, verdict log | - |
- Step 7 comes closest to a listener: it named the complaint each time before the human did ("too much bass" = +14 dB at 125-500 Hz), while the
  same refused sounds had 11-17 of 17 measures inside the ranges of `--like` in step 6. Those ranges find defects, they prove nothing.
- Step 9 without a reason in the answer ("not that"): do not guess one repair. Put 3-4 clearly different versions on the next page
  (one recording alone, another recording, a layered one, a built one) and let the human pick.

| `--ref` says | Change in the recipe |
|---|---|
| n dB too much at 63-500 Hz on a small thing | drop the `drop` layer, `["hp4", f]` below the lowest real tone, smaller `size` |
| starts too clean, `flat20` low | `grit` up, `held` up, a `noise` layer with `decay` .006-.03 |
| rings longer; holds a steady tone | `damp` down to .3-.6, `tones` down, more `vary`; a `room` tail counts too |
| shorter than the real one | second event (bounce, rattle, debris), not a longer ring |
| too many / too few second hits | `bounce.most`, `bounce.drop`; `chatter` 0 |
| too dull / too bright | weaker or stronger `force`, softer or harder `tip`, `["high", 4500, dB]` |
- Two rounds of numbers without a shorter list → go one rung up the ladder: take the recording.

## Recipe file
```json
{"sounds": [
 {"name": "SFX_Wrench_Drop", "class": "impact", "like": "hit_metal", "say": "steel tool falls on concrete", "seed": 7, "length": 1.2, "takes": 6,
  "layers": [{"gen": "sample", "id": ["386215@0", "386214@0", "386218@0"], "rate": [0.95, 1.03]}],
  "bus": [["room", {"size": [7, 5, 3], "rt60": 0.5, "db": -17}]]},
 {"name": "SFX_Whoosh_Pipe", "class": "whoosh", "like": "whoosh", "say": "a steel pipe is swung", "seed": 8, "length": 0.7,
  "layers": [{"gen": "whoosh", "speed": 24, "width": 0.032, "peak": 0.2, "rise": 0.1, "fall": 0.13, "tone": 0.15},
             {"gen": "whoosh", "speed": 14, "width": 0.09, "peak": 0.21, "rise": 0.12, "fall": 0.15, "tone": 0.02, "db": -8}]}]}
```
- Sound: `name`, `class` (sets target loudness, low cut, channels, takes), `length` s, `seed`, `layers`, `bus`; optional `like`, `takes`, `lufs`,
  `loop`, `channels`, `low_cut`, `vary` {pitch, db, ms}, `ceiling`, `floor`, `say`.
- Layer: `gen` + its fields, `db` (peak against the main layer; beds: loudness), `at` s, `length` s, `pan`, `fx`, `chance`.
- `fx` and `bus`: `["hp"|"lp"|"hp4"|"lp4", Hz]`, `["peak", Hz, Q, dB]`, `["low"|"high", Hz, dB]`, `["drive", dB]`, `["comp", ...]`, `["shape", ...]`,
  `["room", {size, rt60, db, damp, wide, predelay}]`, `["body", object]`, `["radio"]`, `["wide", x]`, `["reverse"]`. Fields of a generator:
  `sfx_make.py --help-gen modal|sample|noise|grains|tone|drop|friction|whoosh|water|blast|hum|voice`. Many small real pieces (coins, stones, scrap,
  shards) = `{"gen": "grains", "kind": "clip", "id": ["400112:1", ...], "rate": [[s, per second], ...], "grain_db": [-14, 0]}`.
- Ids: `"405112"` = every good hit of the clip, one per take; `"405112:3"` = the third; `"405112@1.2-1.9"` = a passage; `"405112@0"` = the whole clip.

| Class | Target | Takes | | Class | Target | Takes |
|---|---|---|---|---|---|---|
| ui | -24 M | 1 | | creature | -18 M | 6 |
| footstep | -27 M | 8 | | magic | -19 M | 3 |
| foley | -28 M | 6 | | mechanism | -22 M | 4 |
| impact | -18 M | 6 | | pickup / reward | -21 / -17 M | 3 / 1 |
| weapon | -14 M | 6 | | ambience / loop | -32 / -26 I | 1 |
| explosion | -11 M | 4 | | whoosh / stinger | -22 / -16 M | 6 / 2 |
- M = loudest 400 ms, I = whole file, both LUFS as dual mono. The audio bible of the project wins over this table: write `lufs`.

## Music
| Step | Command |
|---|---|
| Read the score, render nothing | `music_make.py score.json --out OUT --check` |
| Draft with synthesis | `music_make.py score.json --out OUT` |
| Fetch the real instruments the score needs | `sound_fetch.py bank --to BANK --score score.json` |
| Finish with recordings (default for a release) | `music_make.py score.json --out OUT --bank BANK` |
| Check loop, stems, loudness | `audio_check.py OUT`; sustained stems alone with `--kind loop` |
| Two versions on one page | `listen_page.py OUT_A OUT_B --out page.html`: versions of equal length switch at the same bar |

## Prints: endless takes of one real object
1. `sfx_learn.py REC.wav --events --licence cc0` lists the blows; take a clean single one, not a pile.
2. `sfx_learn.py REC.wav --name crate_small --licence cc0 --source freesound:ID --event 2 --book PROJECT/prints.json`. Exit code 2 = the print does
   not match its recording: other event, more `--modes`, or keep the recording.
3. `{"gen": "modal", "like": "crate_small", "size": 1.1, "damp": 0.8, "grit": 1.2}`.
- A print is a layer or a stand-in. As the finished sound of a known object it needs step 7: only versions with nothing left to correct passed by ear.

## Folders and safety
| Folder | Holds | In the game repository |
|---|---|---|
| CLIPS, BANK | fetched recordings, SOURCES.csv | no (up to some GB); fetch again from the recipe: `clips --to CLIPS --recipes book.json` |
| recipes and scores | your JSON, prints.json of the project | yes |
| OUT | WAV + manifest.json with recipe hash, seed, sources, state | the approved files |
- Only the named sounds are built. A sound with `"state": "approved"` is not written over: `--replace NAME` only on the human's word (G-321).
- Same recipe, seed and engine version give the same bytes. The manifest names the engine: another version → listen again.
- Pictures (`--picture`) exist only when every layer is synth, own or cc0; the script refuses them for licensed layers.
- `sfx_learn.py` takes only cc0 and own. `sound_fetch.py` fetches only CC0 sources with a checked hash. A layer without a known licence
  makes the file `PLACEHOLDER - NOT FOR RELEASE` (G-320).
- Never open a recording as text, array or hex: every script returns numbers about it and nothing else.

## When something fails
| Message | Meaning, next step |
|---|---|
| `... are not in CLIPS` | run the fetch command the message gives |
| peaks do not allow n LUFS | the sound is too short or too spiky for its class: longer body, `["drive", 6]`, or a lower `lufs`; never a harder limiter |
| takes differ by n LU | one source is much louder in 400 ms: split it into its own sound or leave it out |
| layer n is silent | the filter removed it, or its tones lie above hearing |
| `dropout`, `clicks`, `cut_tail` | a damaged source or a cut inside the sound: other hit, `fade`, or a longer passage |
| `lopsided` on a bed | bring the two recordings to one loudness with `db`, or swap `pan` |

## Sources
- The scripts of this pack (`scripts/`, `--help`) and the checks run on them on 2026-12-26: 59 recipes, 46 prints, 491 real clips, 83 listening verdicts
- https://zenodo.org/records/4060432 (FSD50K: licence per clip, label and title)
- https://tech.ebu.ch/publications/r128 (loudness windows)
- Pack lessons G-320, G-321, G-329 (`lessons/audio-designer.md`)
