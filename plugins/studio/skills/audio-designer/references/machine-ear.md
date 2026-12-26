# Machine ear: comparing with a real sound, names a sound is taken for, limits of both
Read when: judging a render without a human, reading the output of `audio_check.py --ref` or `audio_ear.py`, or deciding whether a sound
is ready to be shown. Metric definitions and defects → references/audio-qa.md; commands → references/sound-scripts.md.

## Three gates, in this order
| Gate | Tool | It can say | It cannot say |
|---|---|---|---|
| 1 Defects | `audio_check.py DIR` | click, hole, clipping, jump in a loop, wrong level: these fail a file | that the sound fits |
| 2 Nearness to ONE real or accepted sound | `audio_check.py DIR --ref REAL` | what differs, the most audible thing first | whether the reference was well chosen |
| 3 Name | `audio_ear.py DIR --ears EARS` | what it is taken for | good, bad, believable |
- After the three gates comes the human. No gate replaces that; "all gates passed" is reported with exactly these words.
- Several repairs that began with an odd first name passed on the next page (metal steps named "wood", leaves named "gravel", a splash named "drip").

## Gate 2: how the distance reads (83 listening verdicts on eight pages, 2026-12-26)
| Program version of a known object | `--ref` distance to the accepted recording | Verdict |
|---|---|---|
| wrench, switch, bottle, drop, creak, barrel (first tries) | 3.1-6.4 | none accepted (0 of 6) |
| creak, reworked | 3.1 | not accepted |
| barrel, drop, reworked until the list was empty | 0.0 | accepted (2 of 2) |
- Rule: show a program version of a known object only at a distance ≤ 1 (start value; between 0 and 3 nothing was tested). Above that use the recording.
- It works only for an imitation of its own reference. Two accepted recordings of the same kind stand 0-7 apart from each other (creaks 7.0, bottles
  3.6-5.5, barrels 0): a new recording far from the reference is not worse, it is another door.
- Reference = one clip or a folder of accepted takes that sound alike. A folder of unlike takes gives a middle that no sound has.
- Fitting numbers to a reference is allowed for cc0 and own recordings only, never for licensed ones.
- One pass of a search (100-200 tries of 1-2 takes, then a check on all takes) brought barrel and drop to 0.0; if the list does not get
  shorter in two rounds, the generator lacks something: take the recording.

## Gate 3: the ear
- Setup once: `audio_ear.py --setup EARS` fetches 180 MB from pinned pages and checks the hashes: LAION CLAP unfused (Apache-2.0), MS CLAP 2023
  (MS-PL), CED small (Apache-2.0). Runs on the CPU, about .5 s per take. Text vectors of the 50 names are in `assets/ear_board.json`.
- z = how far the wanted name stands above the other names (mean of two ears). ≥ 2 and among the first three = "recognised", 1-2 "unsure".
- Test on 491 real CC0 recordings of 41 kinds: right name first 68 %, in the first three 81 %; z ≥ 2 for 73 % of right and 1.5 % of wrong names.
- As a judge it is weak: "recognised" for 12 of 16 sounds a human accepted, and for 8 of 15 the human sent back. "Not recognised" never hit an accepted one.
- **Read the names it gives instead.** They matched what the listener heard where the sound was wrong:

| Sound that was refused | The listener heard | The ear had said |
|---|---|---|
| wrench, program version | glass | confirm chime, clinking glass; tag "Ding" |
| wrench, second try | coins | glass break, chain; tag "Coin (dropping)" |
| switch, program version | glass, something small in a jar | confirm chime, clinking glass; tag "Ding" |
| switch, second try | a clap before the click | punch, whoosh; tag "Slap, smack" |
| door creak, program version | stone on stone | scrape, stone |
| door creak, third try | refused without a reason | motor, drill |
- So: if the first name or tag is something the brief does not contain, repair that before the human hears it.

| Finds real ones in the first three | Kinds |
|---|---|
| ≥ 90 % | step on wood, knock, coin, door creak, close and slam, drip, splash, whoosh, explosion, engine, crowd, fire, stream, glass break, growl, hammer, drill, thunder, punch |
| 60-89 % | step on concrete and gravel, bell, metal hit, keys, dishes, rain, wind, bubbles, scrape, paper, switch, motor |
| < 60 %: the ear is no judge | chain, cloth, cup and glass clink, electric buzz, lock, steps on snow and leaves, stone |
| never tested | gunshot, body fall, drawer, insects, interface, retro game, magic, music |

## What the ear does not hear (90 real clips, damaged on purpose)
| Damage | Change of z (from 3.1) | | Damage | Change of z |
|---|---|---|---|---|
| first 50 ms cut off | -.08 | | hard clipping, +18 dB | -.31 |
| pitch and speed ±4 semitones | -.05 / -.10 | | low-pass 4 kHz | -.30 |
| 30 dB quieter | -.19 | | noise 6 dB under the sound | -.65 |
| a click every .25 s | -.20 | | reverb as loud as the sound | -.69 |
- These are the things players notice first: gate 1 and gate 2 have to find them.
- Crude imitations pass too: a third of bare sine or filtered-noise versions reached "recognised"; the tagger's words for bare signals ("Sine wave",
  "White noise", "Beep") lower the verdict to "unsure". For interface and retro sounds that flag means nothing.

## Rules against tuning to the ear
1. The ear never sits in a search, a seed choice or a "best of n": the best of 30 wrong sounds is "recognised" in every fourth case, the best of 300
   in 93 %.
2. At most five looks per recipe, each one written into the report. After that a human decides.
3. The words of the board are frozen. Another caption moves z by .2; a new board needs a new test on real recordings.
4. Two versions differ for the ear from .3 on, with eight takes each. Never compare two single takes.
5. Watch the measures beside it: centre moved by more than half an octave, 2-5 kHz +6 dB, length ×1.5 → the version drifted.
6. No CLAP score and no "aesthetics" model as a grade: against listeners such scores reach a correlation of .2-.5 for single clips.

## Takes and loops: numbers for gate 1
| Question | Good | Trouble |
|---|---|---|
| Are two takes different enough? | spectra 2-6 dB apart over 24 bands | < 1.5 dB or a match > .92 = machine gun |
| Are they still one object? | centre within a factor 1.6, loudness within 1.5 LU | > 7 dB apart, or > 4 LU |
| How many takes? | 6 takes at 2 steps per second come back after 3 s: add changes in the engine or build steps from 2-3 separate layers (4 × 4 × 4 = 64) | one sample twenty times was rated 0 of 100 by listeners |
| Loop of a noise bed | ≥ 20 s, crossfade ≥ 500 ms with equal power | hard cuts: a third jumps in level or colour; repeats are noticed up to 5-10 s, some up to 20 s |
| Is it heard over the music? | most sounds at the loudness of the music, clicks 6 LU above it or in a band the music leaves free | 12 LU under it: steps and clicks are gone |

## Pictures of a sound
- `--picture` (waveform and spectrogram) only when every layer is synth, own or cc0; the scripts refuse it otherwise.
- A picture shows a wrong length, a missing start, a filter edge, equal gaps. It does not show whether the sound is right: read it beside `--ref`, not alone.

## Sources
- Tests of this pack, 2026-12-26: 491 CC0 clips of FSD50K (https://zenodo.org/records/4060432) and 83 listening verdicts on eight pages
- https://arxiv.org/abs/2211.06687 (LAION CLAP), https://arxiv.org/abs/2309.05767 (MS CLAP 2023), https://arxiv.org/abs/2308.11957 (CED)
- https://huggingface.co/Xenova/clap-htsat-unfused, https://huggingface.co/codebucketsolutions/msclap-2023-onnx, https://huggingface.co/k2-fsa/sherpa-onnx-ced-small-audio-tagging-2024-04-19 (files)
- https://arxiv.org/abs/2506.23553 and https://arxiv.org/abs/2510.14570 (such scores against listeners)
- https://arxiv.org/abs/2406.00294 (a synth tuned on CLAP drifts away from what people hear)
- https://acris.aalto.fi/ws/portalfiles/portal/67780224/DAFx20in21_paper_22.pdf (repeated samples against real takes)
- Kaernbach 2004, doi 10.1027/1618-3169.51.4.240 (repeats in noise; abstract only)
