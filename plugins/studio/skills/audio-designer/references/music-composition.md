# Composing game music: from the brief to a score that passes the check
Read when: inventing or changing a tune, chords, a loop form, layers, a jingle or a stinger for `music_make.py`.
Score fields, instruments, mix, rendering → references/music-rendering.md; transitions, scheduling →
references/music-adaptive.md. C4 = MIDI 60, st = semitone, 4/4 unless said. (start value) = a proposal: correct it
with the first tunes the human accepts. "People" = 427 loops of ≥ 16 bars from piano versions of game music, measured.

## Order of work
1. Fill templates/music-brief.md: situation, feeling, stay in seconds, intensity steps, sounds that must stay audible.
2. Feeling table → mode, tempo, density, height of the tune. Genre sheet → chords, grids, players.
3. Length: seconds = bars × 240 ÷ BPM. Take 16, 24, 32 or 48 bars and plan the sections (Phrases and loops).
4. Write in this order: idea of 2 bars → chords of all sections → tune to the end → bass → answer → accompaniment →
   drums → layers. Combat and tension: ostinato and drums first, tune last.
5. Run `python music_make.py score.json --check` after every part; it renders nothing. Exit 2 = codes: repair them.
   Exit 1 = a wrong field, effect, drum, section name or rhythm: the message names the place.
6. Run it with `--print` and read the bars against "Faults no code finds"; check every layer step (Layers).
7. Render the synthetic draft, then recorded instruments; the human's ear decides. No code = no counted fault, not "good".
- Syntax: `music_make.py --help` names every field of score, track and part.
- Rhythm strings: 1, 2, 3, 4, 6 or 8 signs per beat (4/4: 4, 8, 12, 16, 24, 32; 3/4: 3, 6, 9, 12, 18, 24) or one sign for several
  whole beats; `.` = nothing new, `-` holds the note before it: `{"bass": "x--.x---"}`. A bass note without `-` lasts to the next one.
- Quick start: copy assets/scores/calm_exploration.json, combat_loop.json or stealth_light.json. Keep form, grids and layers; write a new
  idea, new chords, another key. Never ship the tune of a ready score.

## From feeling to notes (start values, set from listening tests and measured game loops)
| Feeling, place | `key` mode | BPM | Onsets/s | Tune centre | Chords | Note lengths | Recorded players |
|---|---|---|---|---|---|---|---|
| Playful, casual, shop | major, mixolydian | 100-130 | 3.5-6 | C5-C6 | I-V-vi-IV, Imaj9-IVmaj9 | short, `"gate": 0.6` | clarinet, pizz, marimba, xylophone, glock |
| Calm, tender | major, lydian | 70-100 | 2-3.5 | F4-F5 | Iadd9-V/3-vi7-IVmaj9 | full | flute, oboe, harp, felt_piano, strings |
| Sad, nostalgic | minor, or major with iv | 65-90 | 2-2.8 | C4-C5 | vi-IV-I-V, I-iv, i-bVII-bVI-V | full | cellos, oboe, clarinet, piano |
| Heroic, victory | major + borrowed bVI, bVII | 100-140 | 4-6 | G4-G5 | I-bVII-IV-I, bVI-bVII-I | `"gate": 0.85` | trumpet, brass, strings, horn up to D#4 |
| Adventure, open land | lydian, mixolydian | 90-128 | 3.5-5.5 | G4-G5 | I-II over a pedal, I-bVII | full | strings, flute, harp, horn up to D#4 |
| Battle, anger | minor, phrygian | 130-190 | 5-8 | E4-E5 | i-bVII-bVI-bVII, i-bVI-iv-V | long tune, short ostinato | trumpet, trombone, short_strings, short_brass, low_strings |
| Fear, threat | phrygian, chromatic; no clear third | 50-110 | .5-3 | under D3 or over C6 | pedal + bII or tritone | very long and very short | low_strings, tremolo, timpani_roll, tubular_bells |
| Mystery, stealth | dorian, lydian | 77-112 | 2-4 | C4-C5 | i-IV, i-bII over a pedal | short, 40 % rests | pizz, low clarinet, bassoon, harp |
- Decide in the order of measured weight: mode .29, tempo and density .14, height .08, loudness .04, articulation .02,
  timbre .01. For fear and calm the mode hardly counts (.08, .05): use tempo, height and silence there.
- Tension follows loudness and tune height three times more than chords.
- 3/4 suits sad and calm pieces (23 and 16 % of them, 12 % of all): `"meter": 3`, 6 or 12 signs a bar; beat 1 is its only strong beat.
- Onsets/s = different onset times per second, a chord counts once. An arpeggio in eighths gives BPM ÷ 30, in
  sixteenths BPM ÷ 15. `onsets_per_beat` counts every chord note and drum hit: do not compare the two.

## The idea and its development
- One idea = 1-2 bars, 3-8 notes, 2-3 note values, range ≤ 9 st, starts and ends on 1, 3 or 5 of the chord, then a rest
  of ≥ half a beat. It has one feature that survives every change: a leap of 5-9 st, a dotted figure, a repeated note.
- Rhythm first, pitches second. One-bar cells in beats: lyrical `1 1.5 .5 1`; pickup and long note `.5 .5 2 1`; heroic,
  battle (3+3+2) `1.5 1.5 1`; march `.75 .25 1 .75 .25 1`; running `.5 .5 .5 .5 1 1`; ending `1.5 .5 1 r:1`.
- State the whole idea in the first 4 bars, without riser or intro; bring it back in the last quarter of the loop.
```
1-2 idea      C5:1 F5:1.5 E5:.5 D5:1 | D5:1.5 C5:.5 A4:1? r:1               leap of a fourth, then steps down
3-4 sequence  D5:1 G5:1.5 F5:.5 E5:1 | F5:1.5 E5:.5 C5:1? r:1               one step higher, the end follows the chord
5-6 widened   C5:1 A5:1.5! G5:.5 F5:1 | F5:1.5 D5:.5 C5:1? r:1              the leap grows to a sixth: highest note
7   fragment  Bb4:.5 D5:.5 G5:1 Ab5:.5 F5:.5 D5:1                           half the idea, faster, two chords in the bar
8   open end  C5:1 D5:.5 E5:.5 G5:1? r:1                                    on V, 7 st from the first note
```
- One idea serves several situations: keep its up/down moves, change mode, height, note lengths and tempo.
```
sad      72 BPM, F minor, cellos          C4:1 F4:2 Eb4:1 | Db4:1.5 C4:.5 Ab3:1? r:1
heroic   120 BPM, F major, trumpet        C4:.75! C4:.25 F4:2 Eb4:.5 D4:.5 | D4:1.5 C4:.5 A3:1 r:1
battle   150 BPM, F minor, trombone       C4:1.5! F4:1.5! Eb4:1 | Db4:2.5! C4:.5 r:1
stealth  96 BPM, F dorian, pizz           C4:.5? r:.5 F4:.5? r:1 Eb4:.5? D4:.5? r:.5 | r:2 C4:.5? Ab3:.5? r:1
win      132 BPM, F major, glock          C6:.25 F6:.25 E6:.25 F6:.25 A6:1! r:2
```
- Changes that keep the idea recognisable (`theme` counts them: ≥ 75 % of the onsets and of the up/down moves shared):
  repeat, sequence by 1-4 scale steps, new last 1-2 notes, one wider interval, other octave, other player, other chords.
- Changes that make new material: first half only, double or half values, shift by a beat, upside down. Use them in
  a B section and in the 2 bars before a cadence.
- Budget (start value): 40-60 % of the 2-bar pieces related but not equal, 10-45 % of the bars exact repeats.
- B section: begin with the tail of the idea and change ≥ 2 of height (≥ 5 st), density (≥ 25 %), player, chords per
  bar, groove, mode.

## Numbers of people and the code that finds a machine
| Code | Fires when | People: p10 / median / p90 | Repair |
|---|---|---|---|
| `no_theme` | `theme` < .30 | .33 / .76 / -; random notes 0, chords + random walk .12 | bring the idea back in bars 3, 5, 9, 17 |
| `no_motif` | `theme` < .50 and > 70 % of the bars have their own rhythm | different rhythms ÷ bars .12 / .33 / .62 | keep the rhythm, change the pitches |
| `one_rhythm` | every bar has the same rhythm | as above | change the last bar of each phrase |
| `copy` | `repeats` > .62 | 11-45 % of bars (middle half, all parts) | new end, other octave, one note more |
| `copy_block` | the same 4 bars 3 times running | 1 % of the loops | change a part in the third |
| `machine` | 8 equal drum bars running | 20 % of real drum bars copy an earlier one | change 1-3 hits every 2nd bar; fills in bars 4, 8 |
| `flat` | ≥ 16 bars, `contrast` < 1.05, same players | 1.04 / 1.28 / 2.17 | a part enters or leaves every 8 bars; aim at ≥ 1.3 |
| `no_peak` | top note > 4 times in 8 bars, > 10 in 32 | hit 1 / 2 / 10 times, first at .04 / .44 / .85 of the loop | one place, 50-85 % into the loop |
| `wandering` | > 24 moves, none ≥ 5 st | 4 % have no move ≥ 8 st | put the leap of the idea back |
| `jumps` | > 40 % of the moves ≥ 8 st | .02 / .08 / .27 (moves ≤ 2 st: .30 / .57 / .77) | steps; keep leaps for the high points |
| `leap` | leaps > 7 st that go on in the same direction | after ≥ 5 st .56 / .76 / .94 turn back | turn back by step |
| `no_breath` | tune sounds > 93 % of the loop | a rest or a note ≥ 2 beats every 2 / 4.5 / 16 beats | rest of 1 beat every 2-4 bars |
| `breath` | no rest for longer than one breath | seconds: trombone, brass 6; horn, trumpet 7; flute, bassoon, choir 8; clarinet 9; oboe 10 | `r:.5` at the phrase end |
| `clash` | note ≥ .9 beat on beat 1 or the half bar (3/4: beat 1 only), not in the chord, no step into a chord note | 67 % of downbeat notes are chord notes | other note, or name the chord with it (add9, maj7, 6) |
| `outside` | > 8 % of the notes neither in key nor in chord | - | mode wrong, or the borrowed chord is not named |
| `stops` | last bar < 60 % of the mean density | 94-102 %, last onset .5 beat before the end | keep bass, arpeggio or drums going; aim at .9-1.1 |
| `closed` | last chord = first chord, ≥ 2 bars long | - | end on V, IV or bVII |
| `mud` | > 2 pairs closer than 5 st under E3 in one part | - | octaves and fifths there, chords from A3 |
| `range` | note outside an instrument that exists only as synth | - | other octave or instrument |
| `bent` | note outside the recordings, or > 3 st from the nearest one inside (horn E4-A#4); names note, bar, semitones | - | other octave or instrument, or `"real": false` |
| `narrow` | a chord loses notes because `range` is too small for it | - | `range` of an octave or more, or fewer `voices` |
| `silent`, `never` | a track plays nothing in this form; an `"A@3"` part whose 3rd item is not A | - | `play` keys, `form` |
- Theme codes need ≥ 8 bars, `flat` ≥ 16. Also normal for people: 2.4 / 5.1 / 8.7 notes a bar, 8 / 13 / 22 st inside 4 bars.
- Of these human loops 20 % fail a similar test: a wanted exception is allowed, write the reason beside the score.

## Faults no code finds
- Method: `--print` gives per bar the chord and what every part plays, automatic parts included. Read each part downwards:
  a part that never changes is a fault, so is a jump without a reason. Compare the bass and the tune on the strong beats.
- `maj7` and `m9` voicings put two notes a semitone apart: write exposed pads as notes (`B3+E4+G4:4`).
- A long tune note a semitone above a held chord note in any octave (C5 over B3) rubs: take that note out of the pad.
- Tune and bass, or tune and answer, moving together in octaves or fifths from chord to chord: change one of them.
  An octave doubling through a whole phrase is fine.
- Accompaniment in the tune's octave with long notes; two tunes at once; last tune note > 7 st from the first.

## Phrases and loops
| Phrase | Bars | Chords |
|---|---|---|
| Sentence | 2 idea + 2 idea varied + 2 fragments + 2 cadence | home, home or V, twice as fast, V |
| Period | 4 (idea, open end) + 4 (idea, closed end) | V in bar 4, I in bar 8 |
| Statement, restatement, departure, conclusion | 4 + 4 + 4 + 4 | departure leaves home and has shorter pieces |

| Loop | Plan (density against the densest section, start values) | Highest note |
|---|---|---|
| 16 | A .75, A' 1.0 (last 2 bars .85) | bars 11-13 |
| 24 | A .75, B 1.0 open end, A' .85 | bars 13-16 |
| 24, both ready scores | A .7, B .6-.75, A' 1.0, last 2 bars .7 | bars 20-21 |
| 32 | A .7, A' .85, B 1.0, A'' .8 | bars 20-23 |
| 48 | A .65, A' .8, B .9, C .5 without tune, A'' 1.0, D .75 | bars 35-38 |
- Letters = 8 bars; write them as two sections of 4, and one part for one repeat only as `"A@3"` (3rd item of `form`).
- The last 2 bars stay within ±20 % of the density of the first 2: a loop that grows to its end drops at the seam.
- People: most loops have 16, 32 or 24 bars, median 62 s. Passes = stay ÷ loop seconds. Start values: ≤ 2 one loop;
  2-4 a second version without tune; > 4 shuffled sections, or 2-3 passes and then 30-90 s of ambience.
- For a long stay the full tune plays in ≤ 60 % of the bars (start value).

## Chords (written for C and A minor; move them to your key)
- Names the tool knows: `C Cm C5 C6 Cm6 C7 Cmaj7 Cm7 Cmmaj7 C9 Cmaj9 Cm9 Cadd9 Cmadd9 C69 C11 Cm11 C13 Cmaj7#11 Csus2 Csus4`,
  `C7sus4 C9sus4 Cdim Cdim7 Cm7b5 Caug C7b9 C7#9 C7#5`, each with `/bass`; chords in one bar share it, `.` holds the last.
- Bright: `C | G | Am | F`, `C | Am | F | G`, `Cmaj9 | Fmaj9`. Calm: `Cadd9 | G/B | Am7 | Fmaj9`.
- Heroic: `C | Bb | F | C`; arrival, not a loop: `Ab | Bb | C`. Open land: `C | D/C`, `C | Bb`. Wonder: `Am | D`, `C | Ab`, `C | Fm`.
- Loss: `Am | F | C | G`, `C | Em`, `Am | G | F | E`. Battle: `Am | G | F | G`, `Am | F | Dm | E`. Stealth: `Am7 | D7`, `Am | Bb/A`.
- Evil: `Am | Fm`. Outer space: `C | F#`. Dread: no chords; one low pedal and single notes a semitone or tritone above it.
- Rate: people play .9 / 1.3 / 1.7 chords a bar. Start values: 1 a bar in A, 2 a bar or 1 in 2 bars in B, twice as fast
  in the 2 bars before a cadence, 1 in 2-4 bars in ambience. Not the same rate in all sections.
- One chord from outside the key per 8 bars (start value): iv, bVI, bVII, `E7` before `Am`, `Bdim7` before `C`. The tune
  plays its foreign note (Ab over `Fm`) or avoids the natural one.
- Colour: maj9, m9, m7 were liked best as single chords (menus, calm); plain triads for heroic; 7b9, m7b5, dim7 only
  in the bar before a return.
- Loop seam, last chord of people's loops: major I 38 %, V 23, IV 10; minor i 40, V 19, IV 7, bVII 5. Default: `G7sus4 G7`
  in the last bar, home chord in bar 1. With I at the end bass and drums must go on. Full V-I ends stand inside the loop.
- No ritardando and no long last chord; the last tune note may be a pickup of 1-2 beats that belongs to bar 1.

## Parts (start values unless marked "people")
- Slots, one leading part each: sub E1-E2, bass C2-E3, low middle C3-C4 nearly empty, chords A3-C5, tune G4-C6,
  sparkle over C6 in ≤ 1 of 4 bars.
- Comfortable heights: flute G4-G6, oboe D4-C6, clarinet E3-D6, bassoon C2-G4, trumpet Bb3-G5, trombone G2-F4, horn
  F2-D#4 (no samples between C4 and D5). Weak spots of the recordings → references/music-rendering.md.
- Same for violin G3-A6, cellos C2-C5, upright E1-G3, harp C2-G6, vibes A3-D6, marimba C3-C6, timpani F2-A3.
- Lowest place for the lower note: seconds E3, thirds C3, fourth A2, sixth and seventh F2, fifth C#2; under C2 one note.
- Bass: 2-4 notes a bar when calm, 4-6 normal, 6-8 in battle; root on beat 1 of a new chord (people: root 60 %, fifth 15,
  third 13); a note 1-2 st beside the next root on the last eighth before it, every 2nd-4th bar.
- Bass sign `5` = the fifth the chord has, beside the bass note: A over `D/F#`, F over `Bm7b5`, G# over `Caug`. `8` = octave.
- In groove styles the bass shares ≥ 60 % of the kick's hits. `{"bass": ...}` jumps an octave between Eb and E: write
  lines that cross this border as notes.
- Answer (`"role": "counter"`): long notes where the tune moves, moves where it rests, 5-12 st under it, mostly thirds,
  sixths, tenths.
- Chords: upper voices move ≤ 3 st, common notes stay. ≤ 3 different rhythms at a time in the whole score.
- Arpeggio, ostinato: write `order` 2 bars long (16 numbers at `step` .5) with another end in bar 2, a new one per section.
- Drums: backbeat on 2 and 4 only where the genre has one. Bar 4 of 8: fill of 1-2 beats; bar 8: 2-4 beats, high to low,
  louder to its end; crash and kick on the next bar line. Before a quiet section leave a gap instead of a fill.
- Between fills change 1-3 hits a bar (ghost `o`, pickup kick), keep beat 1 and backbeat. Ghosts a bar: funk 2-4, hip-hop
  0-2, casual none; none directly before the backbeat. Never two low drums (bigdrum, taiko, frame, toms) on one beat.
- `swing` 0 straight, .08 loose, .16-.24 clear, .33 triplet; sixteenth swing adds `"swing_step": 0.25`. One value for all.

## Who plays when (start values)
- Something small changes every 4 bars, a part, register, groove or chord rate every 8; one new element at a time.
- Only the bed plays through. Every other part pauses, thins out or hands over for ≥ 4 bars in 24. Parts sounding:
  start 1-3, A 3-4, B 4-6, climax 6-8, there mostly doublings.
- Before a big entry take bass and kick away for 1-2 beats. Keep one colour back for the climax.

| Bars of 32 | Bass | Drums | Accompaniment | Tune | New in this block |
|---|---|---|---|---|---|
| 1-4 | long roots | light | held chords | idea, one thin player | the idea alone |
| 5-8 | full pattern | + backbeat, fill in 8 | same | idea varied, open end | rhythm |
| 9-16 | full | full, short fill 12, long fill 16 | + arpeggio or ostinato | idea, from 13 with an octave doubling | answer in 10, 14 |
| 17-24 | other rhythm | half as many hits | thinner, other chord rate | B: other player, 5-7 st higher, top note in 22 | colour kept back |
| 25-32 | long, full from 29 | sparse, full from 29 | held, all from 29 | idea low or solo, then its tail into bar 1 | V in 32 |

- Doublings that blend: violins and cellos in octaves, flute an octave over clarinet or violins, horn up to D#4 with cellos,
  glock on accents 1-2 octaves up. Loud: 1 trumpet = 1 trombone = 2 horns = 4 woodwinds.

## Layers: every subset has to work
- `"layer"` names the stem, `"on": [a, b]` = silent under intensity a, full from b, `[0, 0]` = always. Give all tracks of
  a layer the same `on`: the manifest takes it from the first.
- Order (start value): bed [0, 0], pulse [.2, .35], tune [.4, .55], rhythm [.7, .85]; combat: drive, drums, brass, tune, peak.
- The bed is a small complete piece: lowest note = bass of the chord, movement in every bar, sound to the last half beat.
- No layer needs another for its root, its beat 1 or its phrase end; no layer doubles the tune of another; the tune and its
  answer share a layer; a layer rests ≤ 4 bars running, or its intensity step is not heard there.
- A step brings a new player or register, not only level. Measured in the ready scores: +.1 to +3.7 LU a step, 5.2-5.5 LU
  from first to last; 2.3 → 3.1 onsets/s (calm), 4.8 → 6.8 (combat).
- Test: for every start value in `on` make a copy of the score without the tracks that start higher and run `--check` on it.
  Every copy must be free of codes.
- Exits every 4 bars: end each section on a chord that may lead into every other one (V, IV, bVII).
- Stinger over a loop: notes with no chord note a semitone away. Over `C | G | Am | F` only D, G, A; if < 3 remain, make
  one stinger per chord group.

## Genre sheets (start values, set around measured loops of the same kind; every pattern was read by the tool)
The grids are single raw bars: repeated unchanged they give `machine` and `flat`. Vary them as in Parts and Who plays when.

**Calm exploration**: 70-100 BPM, 24-48 bars, 2-3.5 onsets/s. Ready score: assets/scores/calm_exploration.json
- `Gadd9 | D/F# | Em7 | Cmaj9`, `Am7 | G/B | Cadd9 | D7sus4 D`; `Cm6` in the bar after the highest note. Bass `{"bass": "x....x.."}`.
- `{"frame": "x.........o.....", "shaker": "o...o...o...o.o."}`, no backbeat; 3-4 tune notes a bar; 1-3 min silence between plays.

**Tension bed**: 50-75 BPM, .5-2 onsets/s, 1-3 parts, 90-180 s, silence 20-40 %, no tune, no triads, D3-D5 empty.
- low_strings `D2:4 | -:4`; tremolo `r:2 C#6+D6:2? | r:4`; heartbeat `{"bigdrum": "x.x.............|................"}` at 55 BPM.
- Danger adds notes a semitone or tritone from the pedal, not loudness. The last bar must sound (`stops`).

**Stealth** (ready score: assets/scores/stealth_light.json, nine tracks, a pizz or bass note on nearly every eighth: heard as an idle game; for tension keep the rests, two or three parts at a time): 80-112 BPM, 16-32 bars, dorian, 2-4 onsets/s, 2-3 parts, ≥ 40 % rests, notes of .25-.5 beat.
- `Dm7 | G7`, `Dm | Eb/D`; pizz, low clarinet, bassoon. Seen by a guard = tremolo and a hat in eighths, same key.
- `{"softkick": "x.........x.....", "rim": "............x...", "hat": "..o...o...o...o."}`, `{"bass": "x.....8.....x...", "length": 0.5}`

**Combat**: 130-175 BPM, 24-64 bars, 5-7 onsets/s, minor or phrygian. Ready score: assets/scores/combat_loop.json (heard as a turn-based battle; for action: drums and ostinato up, shorter phrases, no long tune)
- `Am | Am | F | G`, `Dm | Am/C | Bm7b5 | E7`. Low pulse never stops; tune (trumpet, brass) in notes ≥ 1 beat; exits every 4 bars.
- short_strings `{"chords": "arp", "order": [0, 0, 2, 0, 0, 3, 2, 1, 0, 0, 2, 0, 1, 0, 2, 3], "step": 0.5, "ring": 0.8, "range": ["A2", "C4"]}`;
  climax with accents 3+3+2: `[0, 2, 1, 0, 3, 1, 0, 2]`; low_strings `{"bass": "X..x..x."}`
- `{"taiko": "X..o..x..o..x.o.", "kick": "x..x..x...x..x..", "snare": "....X.......X..."}`; thin section `{"taiko": "x.......o......."}`

**Boss**: 140-190 BPM, 24-48 bars, 75 % minor, 6-8 onsets/s; an idea of 3-5 notes that is heard in every phase.
- `Cm | Cm | Db/C | Cm`, `Ab | Bb | Fm | G7b9`; adds trombone, tubular_bells, organ, bigdrum. `{"bass": "x.xxx.xxx.xxx.xx"}`
- `{"kick": "x..x..x.x..x..x.", "snare": "....x.......x..."}`; half-time breakdown `{"kick": "x.....x...x.....", "snare": "........X......."}`
- Phase 2: everything +1 to +3 st, or a new groove at the same BPM. Same bar length in all phases.

**Menu, title**: 80-128 BPM, 72 % major, 3-5 onsets/s; 40-48 bars at 96-104 BPM last 92-120 s.
- `Cmaj9 | Am7 | Fmaj9 | G7sus4`, `Am7 | Em7 | Fmaj7 | G7sus4 G`; lead colour of the game + pad, 2-5 parts.
- Idea complete in bars 1-4, from beat 1; one 8-bar section without tune; drums none or `{"softkick": "x.......x.......", "shaker": "o.x.o.x.o.x.o.x."}`

**Shop**: 100-126 BPM, 16-32 bars, `swing` .12-.24, 3.5-5.5 onsets/s. The example score below is its first 8 bars.
- `Fmaj9 | Dm7 | Gm9 | C7sus4 C7`; pizz or marimba `{"chords": "pulse", "rhythm": "..x...x.", "voices": 3, "range": ["B3", "D5"]}`
- Bossa, 120-140, no swing: `{"kick": "x..xx..xx..xx..x", "rim": "x..x..x...x..x.."}`, `{"bass": "x.....5.5.....x."}`

**Puzzle**: calm 70-100 or arcade 113-153 BPM, 40-72 bars, 65-130 s, 3.5-4.8 onsets/s, level range ≤ 6 dB.
- `Ebmaj9 | Cm7 | Abmaj9 | Bb7sus4`; marimba, pizz, felt_piano, glock (kalimba, vibes) in cells of 2-4 notes with
  rests, no singable tune, no crash.
- `{"softkick": "x.......x.......", "rim": "....x.......x...", "shaker": "x.o.x.o.x.o.x.o."}`. Time runs out: second render, BPM +10 to +20 %.

**Slot base game**: 90-120 BPM, major, 16-32 bars, 2-4 thin parts, even level, nothing that sounds like a win.
- `C | Am | F | G7sus4`; `{"softkick": "x.......x.......", "shaker": "x.o.x.o.x.o.x.o."}`. Reel stops play 1, 3, 5 of the key: keep C5-G5 free.
- Anticipation = own loop of 1 bar: `G7sus4` with `{"chords": "arp", "order": [0, 1, 2, 3, 4, 5, 6, 7], "step": 0.5, "range": ["G3", "G4"]}`
  climbs two octaves; per reel one scale step higher; only a win resolves it to `C`.

**Slot bonus**: 120-140 BPM, 8-16 bars, 5-7 parts, 6 onsets/s, key of the base game or +1, +2 st, its idea an octave up.
- `D | A/C# | Bm | G`, `D | G | Em7 | A7sus4 A`; short_brass `{"chords": "pulse", "rhythm": "X..X..X.", "voices": 3, "range": ["A3", "A4"]}`
- `{"kick": "x...x...x...x...", "clap": "....x.......x...", "openhat": "..x...x...x...x."}`, `{"bass": "..x...x...x...x."}`

**Win jingles** in the key of the loop, here C. Nothing celebratory at a return ≤ stake (references/audio-direction.md).
- Small, 1-2 s, glock: `C6:.25 E6:.25 G6:.25 C7:1.25! r:2` at 132 BPM.
- Medium, 3-5 s, trumpet, glock an octave up: `A4:.5! A4:.25 C5:.25 A4:1 B4:.5! B4:.25 D5:.25 B4:1 | C5:3! r:1` over `F G | C`, 120 BPM.
- Big, 8-15 s: loop `C | F | G | C` on the bonus grid + separate end hit. Huge, 15-30 s: second half +2 st: `D | G | A | D`.
- No win: silence, or `E4:.5? C4:.5? G3:1? r:2`, harp or marimba.

**Victory and defeat stingers**: 4-10 s, 2-3 variants of each.
- Victory, major, ends on I with its tail, 120 BPM: `C5:.75! C5:.25 Eb5:1 D5:.75! D5:.25 F5:1 | G5:3! r:1` over `Ab Bb | C`; trumpet, brass, bigdrum.
- Defeat, minor, falling, 72 BPM: `Eb4:1.5 D4:.5 C4:1.5 r:.5 | D4:1.5 C4:.5 Ab3:1.5 r:.5 | G3:3? r:1` over `Ab | Fm6 | Cm`; cellos or clarinet, low_strings.
- One-shots: `"loop": false` (silences `stops`, `closed`). Write only the music: no rest in front, no empty bars behind, the
  ring-out is added by itself. An upbeat is a bar of its own (`r:3 G4:.5 A4:.5`). Offset, files → references/music-rendering.md (Stinger).

## Example: 8 bars, five parts, no codes in the check and in the render with recordings
```json
{"name": "MUS_Shop_Example", "bpm": 104, "meter": 4, "key": "F major", "seed": 3, "swing": 0.14, "lufs": -20,
 "form": ["A", "B"],
 "sections": {
  "A": {"bars": 4, "chords": "Fmaj9 | Dm7 | Gm9 | C7sus4 C7"},
  "B": {"bars": 4, "chords": "F/A | Bbmaj9 | Gm7 Bdim7 | C7sus4 C7"}},
 "tracks": [
  {"name": "bass", "inst": "upright", "layer": "bed", "on": [0, 0], "play": {
   "A": "F1:2 C2:2 | D2:2 F2:2 | G1:2 D2:2 | C2:2 C2:1 G1:1",
   "B": "A1:2 C2:2 | Bb1:2 F2:2 | G1:2 B1:2 | C2:2 C2:1 E1:1"}},
  {"name": "pluck", "inst": "pizz", "role": "harmony", "pan": -0.2, "layer": "bed", "on": [0, 0], "play": {
   "A": {"chords": "pulse", "rhythm": "..x...x.|..x...x.|..x...x.|..x.x.x.", "voices": 3, "range": ["B3", "D5"]},
   "B": {"chords": "pulse", "rhythm": "..x...x.|..x...x.|..x.x.x.|..x...x.", "voices": 3, "range": ["B3", "D5"]}}},
  {"name": "tune", "inst": "clarinet", "role": "lead", "layer": "tune", "on": [0.3, 0.45], "play": {
   "A": "C5:1 F5:1.5 E5:.5 D5:1 | D5:1.5 C5:.5 A4:1? r:1 | D5:1 G5:1.5 F5:.5 E5:1 | F5:1.5 E5:.5 C5:1? r:1",
   "B": "C5:1 A5:1.5! G5:.5 F5:1 | F5:1.5 D5:.5 C5:1? r:1 | Bb4:.5 D5:.5 G5:1 Ab5:.5 F5:.5 D5:1 | C5:1 D5:.5 E5:.5 G5:1? r:1"}},
  {"name": "answer", "inst": "cellos", "role": "counter", "pan": 0.2, "layer": "tune", "on": [0.3, 0.45], "play": {
   "A": "A3:3 r:1 | r:2.5 F3:.5 A3:.5 C4:.5 | Bb3:3 r:1 | r:2.5 G3:.5 Bb3:.5 C4:.5",
   "B": "C4:3 r:1 | r:2.5 D4:.5 C4:.5 A3:.5 | Bb3:2 Ab3:2 | G3:2 r:.5 Bb3:.5 A3:.5 G3:.5"}},
  {"name": "drums", "inst": "drums", "lu": -13, "layer": "rhythm", "on": [0.6, 0.75], "play": {
   "A": {"softkick": "x.......x.......",
         "rim": "....x.......x...|....x.......x...|....x.......x...|....x.......x.oo",
         "shaker": "x.o.x.o.x.o.x.o."},
   "B": {"softkick": "x.......x.....o.",
         "rim": "....x.......x...|....x.......x...|....x.......x...|....x.......x.xx",
         "shaker": "x.o.x.o.x.o.x.o.|x.o.x.o.x.o.x.o.|x.o.x.o.x.o.x.o.|x.o.x.o.x......."}}}
 ]}
```

## Sources
- https://github.com/lucasnfe/vgmidi (transcribed game music, measured for all "people" numbers)
- https://magenta.tensorflow.org/datasets/groove (13.6 h of drummers: fills, ghosts, copied bars)
- https://www.frontiersin.org/articles/10.3389/fpsyg.2013.00487 (weight of mode, tempo, register, loudness)
- https://viva.pressbooks.pub/openmusictheory/ (phrases, progressions, voice leading, drumbeats)
- https://www.gutenberg.org/files/33900/33900-h/33900-h.htm (Rimsky-Korsakov: balance and doublings)
- https://www.sweetwater.com/insync/low-interval-limit/ (low interval limits)
- https://orchestralibrary.com/reftables/rang.html (instrument ranges)
- https://www.gamedeveloper.com/audio/rethinking-the-audio-loop-in-games (repetition, loop seams)
- https://www.20k.org/episodes/slotmachines (slot sound: rising unresolved notes)
