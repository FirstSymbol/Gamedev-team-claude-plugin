# Music rendering: from a checked score to finished files
Read when: a score passes its check and must become mix, layers, loop, tail or stinger; a render or the checker returned
a warning; music goes to Unity. Notes, chords, form, codes of `--check` → references/music-composition.md; states and
transitions → references/music-adaptive.md; all commands → references/sound-scripts.md.

Numbers are published or measured on renders of these scripts; (start value) = a proposal, tune it. **Reference theme** =
a calm piece (76 BPM, 7 tracks): a human accepted its synthetic draft and preferred the version with recorded instruments;
values below belong to the recorded version. Numbers find defects. Whether music is liked, fits or tires is the human's
decision by ear: report "no defect found" and what was measured, never "good".

## Order of work
Run in the scripts folder of this role. OUT and BANK = absolute folders outside the plugin and the game repository.
```
python music_make.py score.json --check
python music_make.py draft.json --out OUT/draft
python sound_fetch.py bank --to BANK --score score.json
python music_make.py score.json --out OUT/final --bank BANK --picture
python audio_check.py OUT/final
python listen_page.py OUT/draft OUT/final --out OUT/listen.html --title "Theme, round 1" --brief brief.json
```
| Step | What to know |
|---|---|
| check | reads the notes only. An unknown `fx` name or a missing sample stops the render later; a `play` key that names no section leaves the track silent without a warning (0 in `tracks`) |
| draft | synthesis: judge form, balance and warnings, never the colour; 14 instruments are played by another synth (`draft` warning) |
| bank | fetches only the notes of this score (3 instruments: 39 MB). Repeat it after each change of notes, octave or instrument, or the render stops with `sample missing` |
| finish | recordings, for every release. Synthesis stays only for styles that are synthetic by nature (chip, synthwave) and where no recording exists: `"real": false` on that track |
| page | brief.json: `{"MUS_X": {"name": "shown name", "want": "what it should be"}}`. Versions of equal length switch at the same bar |
- draft.json = the same score with its own `name` (`MUS_X_Draft`). The page keeps level and text per name: with equal names
  the draft got the gain of the final and would have clipped at +2 dBTP.
- Exit code 0 written, 1 score wrong or sample missing, 2 written with warnings. A render takes 1.1-1.7 × the length of the
  music: tune `lu`, `room` and `fx` on a copy whose `form` has one section.
- The tool writes over files of the same name, approved ones too (G-321): a new OUT folder for every round.
- Same score, seed, bank and script version → the same bytes. A new `seed` → same notes, other timing and accents.
- Score format: `python music_make.py --help`. Not named there: score `ceiling`, `room`, `swing_step`, `loop`; track
  `low_cut`, `gate`, `spread` (pan by pitch, .25).

## What the render does
| # | Stage | Field (default) |
|---|---|---|
| 1 | notes go into a ring of `samples` length: what rings past the end sounds at the start | `gate` (.97 of the written length) |
| 2 | low cut, 12 dB/octave | `low_cut` Hz (28 bass instruments and drums, 45 low_strings, all others .7 of the lowest note they play, 30-110) |
| 3 | effects in the written order, lists as in sound-scripts.md | `fx` (none) |
| 4 | sides held below a share of the middle | `side` (role table) |
| 5 | one hall for all tracks; its send is cut below 220 Hz and above 7.5 kHz | track `room` dB (-14); score `"room": {"size": [16, 11, 7], "rt60": 1.6, "damp": 0.55}` |
| 6 | loudness of the track against the mix, measured only while it plays | `lu` (role table) |
| 7 | bus compressor 2:1, 30 / 220 ms, threshold 2 LU over the mix: 1.2 dB on average, 3.3 at most | - |
| 8 | target loudness, limiter (3 ms look-ahead, 120 ms release) | score `lufs` (-20), `ceiling` (-1: always write -1.5) |
| 9 | the same gain curve on every stem: stems add up to the mix (residue -132 dBFS) | `layer` (track name) |
- Files: `NAME.wav` = the loop (48 kHz, 24 bit, loop points), `NAME_<layer>.wav` = stems of equal length (from two layers
  on), `NAME_Tail.wav`, manifest.json. `--picture`: mix on top, then the first five tracks, waveform over spectrogram.
- The 110 Hz cut takes 1.8 dB from C3, 4.1 from G2, 6.2 from E2, 9.5 from C2. Piano left hand, harp, cellos, timpani, tuba,
  organ below C3: `low_cut` = 0.6 × lowest note in Hz (costs that note .5 dB); C2 = 65 Hz, E2 = 82, G2 = 98.
- No compressor per track: the written accents are the dynamics. Repair in the score, never in the WAV.

## Recorded instruments (VSCO 2 CE and VCSL, CC0)
Stay inside the range (C4 = 60). `--check` knows the synth ranges: it accepts strings and short_strings up to C7, glock up to
C8, and the tool bends the last sample up by 10-12 semitones without a warning. Elsewhere a note lies ≤ 3 semitones from
its sample (lowest bass notes ≤ 6), except as noted. Layers = recorded loudness steps; s = shortest sample in seconds.

| Instrument | Range | Layers, s | Weak point → what to do |
|---|---|---|---|
| piano, felt_piano | A0-C8 | 3-5 | one upright for both, felt = darker filter; own samples C1-G7 |
| strings | C1-D6 | 2, 6.4 | changes section at G2, G3, G4: cross inside a phrase, not on a long note. Notes < .3 s lose 2-3 dB → short_strings |
| low_strings / cellos | C1-E4 / C2-F5 | 2-3, 6.4 | low_strings = basses up to E2, cellos from F2 |
| short_strings, pizz | C1-D6 | 2, two takes | fast repeats show the two takes → accents, other pattern every 2 bars |
| tremolo / violin (solo) | C1-D6 / G3-C7 | 1-2, 6.1 / 2, 11.3 | not measured here |
| upright (plucked) | C1-C4 | 1-2, two takes | own samples from E1, loud step only up to C2; single notes up to 20 cents off |
| flute | C4-C7 | 1-2, 4.8 | `!` and `?` change the level, hardly the colour |
| clarinet | D3-F#6 | 3, 4.6 | the most even one: ±1 cent, .8 LU between keys |
| oboe / bassoon | A#3-F6 / A#1-D#5 | 2, 6.5 / 1-2, 6.0 | - |
| horn | A1-F5 | 1-4, 4.0 | **no samples between C4 and D5**: E4-A#4 are bent by 4-7 semitones → long exposed notes at D#4 or lower, else strings double them |
| trumpet / trombone | E3-C6 / A#1-F4 | 2, 4.3 / 2-3, 4.2 | - |
| brass, short_brass | F1-C6 | 1-3, 3.2 | tuba to D#2, trombone to A3, trumpet above: keep a line inside one of them |
| harp | E1-F7 | 1 | accents change only the level |
| marimba, xylophone / glock / tubular_bells | F2-C7, G3-C7 / G4-C7 / C4-G5 | 1 | soft notes stay hard → lower `lu`, `["lp", 5000]` |
| timpani, timpani_roll | C2-C4 | 2-3 | timpani play 40 cents flat to 59 sharp, C2-D2 and A#3-C4 bent by 4-6 semitones (as of 2026-12) → one or two notes per section, never doubled with the bass, `low_cut` 30 |
| vibes, kalimba, hand_chimes, e_piano, organ | F3-F6, E2-C7, G3-C7, C1-C8, C2-C7 | not measured | after the fetch `python sampler.py --measure BANK NAME`: start, loudness, tuning |
- Synthesis only: guitar, pluck, music_box, celesta, bell_fm, pick_bass, sub, saw_bass, tri_bass, lead, square_lead, warm_pad,
  dark_pad, choir, and of the drums kick, brush and taiko (no free recording in either library).
- Recorded drums, 2-3 layers with 2-4 takes each, the next take on every hit: `sampler.py --list`, among them snare, rim, hat, crash, bigdrum, frame, shaker,
  softkick. `sound_fetch.py bank --score` brings the ones the score uses; the result of `music_make.py` lists `recorded` and `still_synth`.
- The tool corrects level and pitch of each key and late speech (raw 5-140 ms), and slurs touching notes. A note longer than
  its sample goes on from the sample's middle: keep solo notes shorter than s.

## Level, room, width per role
| Role | `lu` default | Reference theme: `lu`, `room` | `side` | Pan beyond this adds nothing |
|---|---|---|---|---|
| lead | -4 | -4, -10 | .03 | ±.22 (3 dB between the speakers) |
| counter | -10 | -10, -10 | .08 | ±.35 |
| harmony / arp | -8 / -9 | -6, -13 (piano) | .12 | ±.42 |
| pad | -13 | -13, -9 | .30 | ±.64 |
| bass | -9 | -9, -22 | .01 | ±.13 |
| drums | -9 | -14, -14 | .10 | ±.39 |
| colour | -17 | - | .25 | ±.59 |
- Published mixes, LU against the mix: lead -3 to -4 and ≥ 3 over every other part, main harmony -8, all drums -6.5 to -8.5,
  bass -8.5 to -9.5. Without a lead: harmony -4.4, drums -4.5, bass -5.6. Trust ±2 LU.
- Read it back as `stems` minus `lufs`. Only differences between stems count: the mix is scaled at the end, so all shift together
  (-2 to +4 LU on 27 stems). Two equal parts in one stem add 3. Reference theme: tune -2.8, bed -4.5, bass -8.4, drums -13.0.
- Drums `lu`: -13 to -15 in calm acoustic music, -8 in drive and combat (start values).
- Wet against dry of one part = `room` + 2 LU (drums `room` - 4, bass `room` - 8). Whole mix: all defaults -13, reference theme -8.7.
  Pop mixes: half of the listeners said "too much" above -13.9 - 5.3 × log10(early decay in s), so -14.5 for the default hall (1.3 s).
- So -9 is the wet limit (start value), for slow and thin music only; busy or fast: every `room` 4-6 dB lower. Too dry is
  forgiven, too wet is not. No kick and no bass in the hall.
- `rt60` ≤ 180 / BPM seconds (start value): 1.5 at 120 BPM, 1.3 at 140. Small room: `{"size": [8, 6, 4], "rt60": 0.7}`.
- Width: `ffmpeg -i NAME.wav -af "pan=1c|c0=.5*c0-.5*c1,volumedetect" -f null -` gives the sides (`mean_volume`), with `+` the
  middle. Sides minus middle: -13 to -8 dB (professional mixes; reference theme -10.1), at most -6 (start value, phones).
- Too narrow → raise `side` of one pad or harmony, never of lead or bass. Two parts of like brightness: opposite sides.
- Accompaniment under a tune: `"fx": [["hp", 180], ["peak", 420, 0.8, -3]]` (reference theme, strings). Steps of 3 dB, narrow
  cuts, wide boosts.
- The human's words → band: boomy 60-250 Hz, muddy 175-400, boxy 250-900, nasal 500-1200, harsh 2-10 k; thin = lacks 40-250,
  dull = lacks 5-16 k, distant = lacks 4-6 k.

## Loudness and ceilings
- `"ceiling": -1.5` in every score: the default -1 ends at -1.05 dBTP and fails `audio_check.py` (limit for music -1.5).
- `"lufs"`: -20 calm, -18 combat (start values), one value per kind of piece. Quieter in the game = the mixer, not the file.
- Free headroom = `ceiling` minus `tp`. Loudness beyond it goes into the limiter: ≤ 3 dB for music, ≤ 2 dB with layers. Over
  3 dB the tool warns (`limited`) and misses the target (-11 asked, -11.5 got).
- The limiter sees only the full mix, but a sum without one layer can peak higher. Test piece, ceiling -1.5:

| `lufs` | -20 | -16 | -14 | -12 |
|---|---|---|---|---|
| mix, dBTP | -7.5 | -3.5 | -1.55, limiter idle | -1.55, limiter 2 dB |
| loudest sum of some layers | -6.9 | -2.9 | **-0.9** | **+0.4** |
- With layers keep `tp` of the mix ≤ -2.5 (start value). Encoding adds peaks: Vorbis q5 +.4 to +.8 dB, ADPCM +.9, dense noise
  at low bitrates up to +1.9 → `ceiling` -2 for loud, dense pieces.

## Timing, accents, drums
- `feel` = spread of the onsets. SD at 1 (default): drums 4 ms, bass 5, lead and harmony 6, pad 10; it grows in proportion, 2.5 at
  most. Human drummers: 15-16 ms. Above 0 the lead plays 10 ms early, a pad 60 ms.
- 0 for chip and sequencer music (default of square_lead, tri_bass, pluck), 1.5-2 for loose folk or jazz (start value). Kick,
  bass and ostinato get the same `feel`.
- `"swing"` moves the off-beat eighth to 54 % of the beat at .08, 58 % at .16, 67 % at .33.
- Accents come by themselves: beat 1 +1.5 dB, half bar +.8, eighths -1.5, finer -2.5; an arch over 4 bars (-1, +2 at 65 %,
  -2.5) for lead, counter, arp, harmony; lead +1 dB per 4 semitones up. `!` (+3) and `?` (-5) only for exceptions.
- **Drums get no accents**: write them. `X` = 3 dB over `x`, `o` = 6-8 under it. A hat or shaker in plain `x` = a machine.

| Drums: main Hz, seconds to -40 dB | Use |
|---|---|
| bigdrum 43, 1.2; taiko 73, .8; lowtom 95, .45; frame 99, .45; tom 138, .35 | slow pulse, battle; one of them at a time beside the bass |
| kick 118, .3; softkick 91, .2 | drive; calm |
| snare and brush 200 + noise, .13-.18; clap 1 k, .13; rim 480, .05 | backbeat; brush and rim for calm |
| hat 10 k, .03; openhat 10 k, .24; shaker 10 k, .06; tamb 6 k, .1; ride 5 k, .9; crash 5 k, 1.5 | top; crash where a section starts |

## Spectrum check
1. `python audio_check.py OUT/final/NAME.wav --ref OTHER.wav` (any second mix, e.g. the draft) → `new.octaves` = 63, 125, 250,
   500, 1k, 2k, 4k, 8k, 16k. Subtract the 1k value. Ignore `different` and exit code 2: those words are made for single hits.
2. Row = drum stem LUFS - mix LUFS - 1 (several drum stems: add their energies). No drums: first row.
3. Distance = (yours - row) / SD. Over 1.5 look, over 2.5 change (start values): first the octave of a part, then `lu` of the
   track that owns the band (`--picture` shows it), then an `fx` peak of ±3 dB.

| Percussion dB | 63 | 125 | 250 | 500 | 1k | 2k | 4k | 8k |
|---|---|---|---|---|---|---|---|---|
| -23 or none | -11.7 | -1.1 | 3.5 | 3.3 | 0 | -4.6 | -12.1 | -20.1 |
| -19.5 | -8.6 | 1.0 | 3.9 | 3.0 | 0 | -3.7 | -9.4 | -15.2 |
| -17 | -4.8 | 1.7 | 2.8 | 2.0 | 0 | -2.5 | -7.1 | -12.4 |
| -14.5 | -1.7 | 2.2 | 2.0 | 1.3 | 0 | -1.6 | -5.5 | -10.1 |
| -12 | 0.5 | 3.1 | 2.2 | 1.3 | 0 | -1.3 | -4.6 | -8.6 |
| -10 or more | 2.2 | 3.4 | 2.3 | 1.4 | 0 | -1.3 | -4.5 | -8.0 |
| SD between songs | 9.0 | 4.5 | 3.0 | 2.8 | 3.1 | 4.2 | 5.1 | 6.2 |
- Mean of 12,345 popular songs: only a hint for orchestral, ambient and game music. Reference theme, row -14.5: all bands
  within -1.2 to +.4 SD.

## Result numbers and warnings
| Result | Wanted | Otherwise |
|---|---|---|
| `seam_db` | ≤ 0: intact loops read -3 to -35, stems with a 1 ms cut +6 to +24 | render again, never cut the WAV. Drums hide a cut in the mix: `audio_check.py FOLDER` reads every stem too |
| `range_lu` | 2-3 in the reference theme and in a combat loop | over 6 (start value): quiet sections drown under the game → raise their parts |
| `still_synth`, `draft` | empty in the finish | not fetched: bank step, then `--bank`; or write the reason |
| `masking` | none | two tracks share > 45 % of their bands; recordings overlap more than the draft. Octave of one part, then `["peak", Hz, 0.8, -4]` on the accompaniment, then `pan` |
| `limited` | none | limiter over 3 dB: `lufs` down, or `lu` of the drums down |
| `numbers`, codes about notes (`range`, `mud`, `stops` ...) | - | table in references/music-composition.md |
- Checker finding `seam` on a loop of music_make.py, `fail` too: with `seam_db` ≤ 0 and step < 1 repair nothing. It is the new
  chord on beat 1; bar lines inside intact music read up to 5.2. `repeat` on a stem = a motif. Write one line and go on.

## Layers, first start, exit, stinger
- `layer` names the stem, `"on": [a, b]` = silent below intensity a, full from b (first track of the layer counts). Which part
  in which layer, order and values → references/music-composition.md (Layers).
- Reference theme, stems added one by one: -24.5, -23.3, -20.2, -20.0 LUFS. Rise steadily, first to last ≤ 8-10 LU (start value).
- Bar k (from 0) begins at sample k × `samples` / `bars`.
- **First start**: tails are folded in and players enter early, so a loop begins inside the sound: step from silence -18 to
  -29 dBFS = a click. Play a run-up from the loop's own end, 100 ms before the loop (joins as quietly as the loop itself):
  `ffmpeg -sseof -0.1 -i NAME.wav -af "afade=t=in:d=0.08" -c:a pcm_s24le NAME_Pre.wav`
- **Exit at the loop end**: `NAME_Tail.wav` (4 s, silent after about 1.5) is a second performance; started hard it steps -20 to
  -30 dBFS. Fade it in over 10 ms and let the engine fade the loop out over its last 10 ms: step -38 to -43.
  `ffmpeg -i NAME_Tail.wav -af "afade=t=in:d=0.01" -c:a pcm_s24le NAME_Out.wav`
- **Exit elsewhere**: fade over 1-2 bars or under a stinger, or render a score whose `form` ends there.
- **Stinger**: the tool has no one-shot mode and folds early or late sound to the other end of the file. Score: `"loop": false`,
  one `layer` for all tracks, `form` = silent bar (a section no track plays), music, ≥ 2 silent bars (≥ 4 s, harp ≥ 8 s).
- Check the file alone, not its folder: `audio_check.py STG_X.wav` names the silence in front (`late`, here 1871 ms). Cut
  10 ms less than that and fade the end:
  `ffmpeg -ss 1.861 -i STG_X.wav -t 4.6 -af "afade=t=out:st=3.1:d=1.5" -c:a pcm_s24le STG_X_cut.wav`
- Beat 1 now lies at silent bar minus cut (2000 - 1861 = 139 ms): the engine starts the file that much early. The distance is
  21 ms with mallets, 130-140 ms with a string pad: never cut at a fixed place. Ignore seam findings and the tail.

## Delivery to Unity
Import presets, Web rules, voices → references/unity-mixer-spatial.md; scheduling → references/music-adaptive.md.
- Hand over WAV masters, manifest.json and a row per piece: `name | bpm | meter | bars | samples | layers with on | Pre, Out,
  beat 1 of stingers | LUFS, dBTP`. All stems: same length, same start.
- Never send a loop through ffmpeg: it drops the loop points, also with `-c copy`.
- Vorbis keeps the exact number of samples. ffmpeg's ADPCM pads 48-426 and is 2.5 × as large as Vorbis q5: not for music. No
  MP3 or raw AAC loops: players that ignore the length tag shift them by 1,105 or 1,024 samples.
- The Unity manual does not promise sample-exact loops for Vorbis: record three passes in the target build and check the joins
  (verify per platform). Encoded stems no longer cancel against the mix (q5 -22 dB, q9 -31): test the sum on WAV only.
- Web turns clips into AAC and may change the first 1,024 samples. Loop file with run-up, loop start behind it, beat 1 at
  100 ms; it also cures the first start elsewhere, if the build honours the loop start (verify):
```python
# python lead_in.py SCRIPTS_DIR NAME.wav NAME_bed.wav ...  -> NAME_In.wav ...
import sys, numpy as np
sys.path.insert(0, sys.argv[1])
import aud as A
for f in sys.argv[2:]:
    x = A.read(f)[0]
    A.write(f[:-4] + "_In.wav", np.concatenate([A.fade(x[-4800:], .08), x]), loop=(4800, 4800 + len(x)))
```

## Licences and source register
| Instruments | In the mix | Samples in the game | Condition, class |
|---|---|---|---|
| VSCO 2 CE, VCSL (the tool's banks); by hand Virtuosity Drums, Karoryfer, FreePats CC0 banks | yes | yes | CC0, no credit; `cc0` |
| MuseScore_General, FluidR3 | yes | yes | MIT: full notice in the game's third-party notices; `licensed` |
| Salamander Grand (CC BY 3.0), jRhodes3d (CC BY 4.0) | credit | credit | not on iOS, Xbox, PlayStation (store protection); `licensed` |
| Philharmonia samples | yes | **never** | commercial music allowed, passing on samples not; `licensed` |
| **Forbidden**: Sonatina, Virtual Playing Orchestra | no | no | hold Sampling+ samples: no use in advertising, makers partly unknown |
| **Forbidden**: every NC, share-alike or GPL set (jRhodes3c, Rickenbacker 4001); avoid GeneralUser GS | no | no | no commercial use or forced sharing; its author is not sure where all samples come from |
- Copy the used rows of BANK/SOURCES.csv into the source register (columns → references/libraries-recording.md), add `used by`.
  The strictest layer decides for the whole render. manifest.json names what played (`sources`, `origin`).
- A score written by an AI assistant is AI help by our reading of the Steam and itch.io rules: declare it (as of 2026-12;
  verify: compliance-advisor).

## Optional: local music generator (only when the human asks)
- It returns one finished stereo take: no layers, no exact tempo, loop points only by measurement. The pack has no script for it.
- Every take is `PLACEHOLDER - NOT FOR RELEASE` until compliance-advisor has cleared model and use (G-320) and a person has
  listened and edited. Until then the report says "not heard by a person".
- Can be cleared: `stabilityai/stable-audio-3-medium`, only while the whole company group earns ≤ USD 1M a year, after **the
  owner** (never the agent) registered at stability.ai/community-license; or `google/magenta-realtime-2` (CC BY 4.0 credit line).
- Placeholder only: ACE-Step 1.5, ACE Music v1 Flash, DiffRhythm 2, HeartMuLa, Suno downloads. Forbidden: non-commercial models,
  free plans, Udio, ElevenLabs in real-money games, generation while the game runs, calling a take human-made.
- Never in a prompt: names of artists, songs, labels, games. Never as input: libraries, client material, game audio, own renders.
- Gate: whole seconds, ≤ .1 % clipped samples, peak over -26 dBFS, head trimmed, mono loss, tempo and key measured.
- Log: model, commit, file hashes, licence copy + date, prompt, seed, untouched file + sha256, edits, listener, revenue check.

## Sources
- http://www.brechtdeman.com/publications/pdf/PhD-thesis.pdf (balance, width, words to bands)
- http://www.brechtdeman.com/publications/pdf/jaes-DREAMS-hires.pdf (reverb amount that listeners accept)
- https://joshreiss.github.io/documents/2014/Pestana%20Reiss%20-%20AES53.pdf (mixing rules tested on listeners)
- https://www.diva-portal.org/smash/get/diva2:1108529/FULLTEXT02 (spectrum of 12,345 songs by share of percussion)
- https://github.com/sgossner/VSCO-2-CE and https://github.com/sgossner/VCSL (CC0 instruments)
- https://docs.unity3d.com/6000.4/Documentation/Manual/AudioFiles-compression.html (Vorbis, ADPCM, load types)
- https://docs.unity3d.com/6000.4/Documentation/Manual/webgl-audio.html (Web: AAC, 1,024 samples)
- https://huggingface.co/stabilityai/stable-audio-3-optimized and https://stability.ai/community-license (generator licence)
