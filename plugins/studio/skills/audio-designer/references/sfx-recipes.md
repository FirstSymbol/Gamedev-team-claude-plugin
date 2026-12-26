# SFX recipes by kind: source, layers, variants, what gives a sound away
Read when: writing or repairing a recipe for `sfx_make.py`. Order of work, commands, recipe format → references/sound-scripts.md;
which source is allowed → source ladder in references/sound-design.md; systems (surfaces, weapons, events) → references/audio-systems.md.
Ready recipes with the free clips they use: `assets/sfx_book.json` (59 sounds, each heard and accepted by a human; start from the nearest one).

## Rules for every kind
1. A thing the player knows from life starts with a recording of that very thing. In blind listening on six objects (barrel, wrench, switch,
   bottle, door creak, drop) recordings passed 6 of 6, program versions 0 of 6; two of them passed later, once `--ref` found nothing left to
   correct (references/machine-ear.md, gate 2). From the program alone passed: step on concrete, whoosh, room bed, interface notes, a spell.
2. One good recording beats a pile: three coin pours on top of each other and a slowed explosion with program layers were refused, the single
   recordings at their own speed passed at once. Add a layer only for a job the recording does not do. Then: title AND label of the clip name the object. "rain" also finds trains, "chain" chainsaws, "lock" clocks; a window pane is not a bottle:
   the one wrong take of the accepted bottle was a window. Judge every take, not the set.
3. One event of several blows (door, lock, dropped tool or keys, a cup set down) needs the whole passage `ID@from-to`. A single hit cut out of it
   sounds like another object.
4. Layers have one job each: contact (0-20 ms, noise), body (10-400 ms, the object), second event (rattle, bounce, debris), weight (20-120 Hz),
   room. Two layers with the same job are one too many. Layers of one blow start within 1 ms; two-part events stand ≥ 20 ms apart.
5. Small things have no bass: nothing below 200 Hz on switches, keys, coins, cups, drops. A `drop` layer there is heard as a clap or thud.
6. What a take may change: hit point (gain of each tone), force together with contact time (±15-20 % and ±1.5-3 dB), noise, small gaps. The tones
   of one object move ≤ 1 %, the whole file ≤ ±3 % (`rate` [.97, 1.03]). More = another object.
7. Harder blow = shorter contact = brighter, not only louder (`force`, `tip`).
8. A held or standing object rings 20-400 ms; only hung or thrown metal and glass ring for seconds. Highs die first in rooms.
9. The scene decides the room: one `room` setting per place for all its sounds, size and `rt60` of that place, 14-24 dB under the dry sound; 3D
   one-shots for the engine stay nearly dry (≤ -20 dB).
10. One second event 6-20 dB down makes a blow believable; a ring that lasts longer does not.

## How the real thing measures (median of CC0 recordings, 35 kinds, `audio_check.py --likes`)
| Kind | Length ms | flat20 | Centre Hz | | Kind | Length ms | flat20 | Centre Hz |
|---|---|---|---|---|---|---|---|---|
| step concrete / wood | 110 / 160 | .53 / .50 | 240 / 240 | | coin / keys | 165 / 115 | .33 / .33 | 7400 / 10700 |
| step gravel / snow / leaves | 130 / 95 / 130 | .55 / .53 / .53 | 960 / 890 / 1530 | | chain | 205 | .31 | 4400 |
| knock on wood | 160 | .44 | 200 | | cup, glass / dishes | 195 / 200 | .22 / .37 | 2900 / 1300 |
| hammer / metal hit | 240 / 250 | .41 / .41 | 1800 / 2700 | | glass break | 230 | .43 | 4700 |
| door closed / slammed | 195 / 275 | .51 / .51 | 320 / 340 | | stone | 130 | .51 | 2900 |
| door creak | 185 per event | .44 | 630 | | drip / splash | 120 / 160 | .30 / .46 | 1200 / 1800 |
| switch | 105 | .43 | 2800 | | paper / cloth | 140 / 100 | .56 / .51 | 3200 / 350 |
| punch | 155 | .53 | 140 | | whoosh | 155 | .50 | 390 |
| explosion / thunder | 205 / 155 | .51 / .45 | 230 / 150 | | growl | 160 | .38 | 350 |
- Length = time to -20 dB of one event. `flat20` = how much of the first 20 ms is noise (0 a tone, .6 white noise). Centre = middle of the energy.
- The ranges around these medians are wide: use them to find a mistake (a switch with its centre at 300 Hz), not to prove that it is right.

## Steps, cloth, paper
| Kind | Recording to look for | Built, or as an extra layer | Variants | Gives it away |
|---|---|---|---|---|
| Hard floor | "footstep concrete", dry, one shoe | accepted build: two `modal` blocks of rubber (tip leather, held .95, grit 0, chatter 0), second at 115 ms -8 dB; `drop` 120→62 Hz -4; `grains` 1.8-9 kHz, 120 ms, -13, again at 110 ms -15 | 8; heel-toe gap ±20 % | a floor that rings; heel and toe equally loud = two steps |
| Hollow wood | "footstep wood floor boots" | body 90-140 Hz, 160 ms, -4; creak (`friction` 20-80/s) in at most 1 of 4 | 8 | rings > 250 ms above 1 kHz = marimba; nothing at 90-200 Hz = tile |
| Gravel, leaves, snow | "footsteps gravel walking", take ≥ 6 passages | `grains`: gravel around 6.5 kHz, leaves 2-6 kHz, snow .3-3.5 kHz; weight 60-90 Hz -12 | 8; all grain times new | an even swell without single grains; a dead stop: let 3-6 grains fall 50-150 ms later |
| Metal floor, grate | "footstep metal" (many sound like wood) | under the step: a hit on a barrel at `rate` .7, low-pass 2.2 kHz, -12, and loose rattle -11 | 6 | ring longer than the gap to the next step |
| Cloth, leather | "cloth movement", "leather jacket" | `noise` whose band follows the speed 1.2→3.5 kHz, 150-500 ms; stays 12 dB under the step | 6 | an even hiss with a symmetric swell |
| Paper, cards | "page turn", "card deal" | `grains` .2 ms rise, 3-10 ms, power-law levels, 50-400/s, tied to the hand | 3-6 | grains of equal loudness |

## Blows on wood, metal, glass, stone
| Kind | Recording to look for | Built, or as an extra layer | Variants | Gives it away |
|---|---|---|---|---|
| Knock, crate, plank | "knock wood door", "wood hit" | print `wood_door_knock`, `wood_hit`; box air 90-220 Hz -6; rattle at 5-60 ms -15…-25 | 6; knocks 160-240 ms apart, ±2 dB | one clean tone; every tone ending together |
| Thin metal: can, tray, locker | "metal pan hit", "locker" | prints `frying_pan`, `pot`, `locker`; 3-8 tiny contacts inside 15 ms, 2-4 rattles up to 120 ms | 6 | a clean bell; seconds of ring on a loaded object |
| Heavy metal: barrel, gate, beam | "oil barrel hit", "metal door slam" | prints `oil_barrel`, `steel_drum_low`, `metal_door`; two takes on top of each other -2 dB; damp .6-.9, second contact at 15-140 ms -10…-16 | 6 | a long pure ring = tempered steel or glass; bass louder than the metal = drum |
| Dropped tool, chain | "wrench drop concrete", "chain drop": whole passages | - (builds were heard as coins falling on coins) | 4-6 passages | equal gaps; more than 3 clear second hits on a heavy tool |
| Clink of glass, cup | "glasses toast", "cup set down" | prints `glass_ding`, `mug`, `china_bowl`; partner object 7-30 % higher | 4-6 | both vessels at one pitch |
| Glass, bottle, crockery breaks | the object in the title: "bottle break concrete", "window smash" | crack = full-band noise burst 0 ms, 30-60 ms, the loudest moment, ≥ 6 dB over any shard; shards = `grains` kind object, 10-250 ms, 2-12 kHz, power-law levels; dust 9 kHz -16 | ≥ 4 | shards without a crack = "nothing broke"; a plain hiss as the crack = "white noise" |
| Stone, rubble | "stone drop", "rocks falling" | print `thud_dull`; chunks `grains` kind object stone, sizes by power law, 80-900 ms; grit 6.5 kHz -14 | 6 | ringing stone (real ones end after 60-150 ms) |
| Falling box, plastic prop | "plastic box drop", "cardboard box" | `bounce` {drop, e .3-.6, most 5}; every bounce new hit point and duller | 6 | equal gaps; one sample repeated softer |
| Scrape, drag, roll | "metal scrape", "furniture drag" | `friction` rough .5-.8 through the body; speed drives rate, level and brightness together | 3, or loop + start + stop | speed that only changes loudness |

## Doors, locks, switches, creaks
| Kind | Recording to look for | Built, or as an extra layer | Variants | Gives it away |
|---|---|---|---|---|
| Door opens, closes, slams | "door close wood", "metal door slam": the passage from latch to frame | room of the place; slam: second recording an octave down -8 | 3-4 | one blow only: a door is latch + frame + rattle |
| Lock, bolt, drawer | "key lock turn", "drawer open" | - | 3-4 | clicks in a grid |
| Switch, button | "light switch" | two clicks 40-90 ms apart, `modal` plastic plate 2-6 cm, held .9, nothing under 200 Hz | 6 | a clap at the start; bass; a glassy tail |
| Creak of a door, board, rope | "door creak", 1-4 s, squeaky not groaning | `friction` rate moving all the time, `rough` .1-.3, `sing` 2-4 resonances 1.3-6 kHz, `hp4` 250-500 Hz, small `room` | 4; the speed curve is the take | a constant rate = finger on a balloon or a machine; bass and rough .6 = stone dragged on stone |

## Water, fire, weather, beds
| Kind | Recording to look for | Built, or as an extra layer | Variants | Gives it away |
|---|---|---|---|---|
| Drop | "water drop", single, deep | `water` first true, radius 3-7 mm (430-1100 Hz), rise .03-.1, 2nd bubble -10…-14; room of the place at -8…-10, that is where the depth comes from; `hp4` 150 Hz | 6; radius ±15 % | a bass clap at the start; a blip of constant pitch |
| Splash | "water splash" | crown noise .8-8 kHz 250 ms; 40-150 bubbles; fall-back drops at 200-900 ms -14 | 6 | no drops that fall back |
| Stream, pour, rain | 20-60 s without voices, cars, birds; two recordings, one per side | `water` 300-1000/s; rain far layer + near drops 4-20/s | loops | filtered white noise; a near drop that returns with the loop |
| Fire | "campfire", "fireplace" | `grains` 1-10/s in clusters over 30-40 dB | loop | an even hiss as the base |
| Wind | "wind howling", 30-60 s | `noise` band 40-900 wide, `flutter` .05-.35 Hz 4 dB | loop | one regular swell; indoors any swell > 3 dB is heard as wind in the room |
| Room bed | "room tone", "factory hum" | accepted build: `hum` 100 Hz + steady air (`flutter` .8 dB) + a drop every 4-5 s + a metal tick every 8 s at -10 dB, 28 s, room 1.2 s | loop | a knock that is recognised when it comes back: louder events belong to the engine, at random times |
- Beds: 20-60 s, levels by loudness (`db` = RMS in a loop), left and right from different recordings or seeds, difference ≤ 1.5 dB, no melody and no
  recognisable event inside. `audio_check.py` answers with `lopsided`, `repeat`, `plain_noise`, `seam`.

## Air, power, blast, body
| Kind | Recording to look for | Built, or as an extra layer | Variants | Gives it away |
|---|---|---|---|---|
| Whoosh | rarely needed | accepted build: `whoosh` speed 24, width .032, peak .2 s, tone .15 + a second one speed 14, width .09, -8 dB. Sword: width .0055, speed 30; arm .09; board .3 | 6; speed ±10 % moves pitch and level together | a fixed filter that fades; the peak at the start; longer than the animation |
| Sparks, short circuit | "welding sparks", "electric arc": one whole passage of 1-2 s | the passage from 300 Hz up (`hp4`): recordings carry the mains hum at 100 or 120 Hz; igniter clicks -5 | 4 | a `hum` layer: heard as a fault in the background; zaps cut to 25-60 ms with silence between: heard as a digital glitch; zaps in a grid |
| Motor, servo | "servo motor", "drill" | `hum` with `rotor`; speed up 80-200 ms, down 150-400; end stop | per travel | speed that jumps |
| Engine | "engine idle", one recording per speed | firing rate = rpm × cylinders / 120 (4-stroke) | loops, one per ×1.25 rpm | one loop pitched by more than ±25 % |
| Explosion | "explosion" with its own echo or debris, 3-5 s, at its own speed: passes alone | heavy one from four recordings: grenade as crack 0 ms; body +8 ms -1 (`rate` .88-.96); thunder under 900 Hz from .12 s -9; falling stones, `grains` kind clip, .35-3.6 s, -13; wide room 1.5 s. Other debris (metal, glass) replaces the stones and starts at 30 ms | 2-6 | slowed to .65 with `blast` and `drop` under it; the blast dies first and the debris falls alone afterwards |
| Gunshot | body from real recordings only (G-323), human picks | `drop` 75→45 Hz, 110 ms, -4; mechanism clicks at 25-120 ms -14…-20; tail outside or inside | ≥ 6 | a body made of noise; a sub longer than the gap between shots |
| Punch | "boxing punch", "punch" without a swing: loudest within 25 ms | two different punches on top of each other, the second -7 dB | 6 | a swing before the blow; strong 2-4 kHz = slap. Into a body: first 20 ms are noise (`flat20` ≥ .55) and 63 Hz stands within 5 dB of the loudest octave; `flat20` .5 and 63 Hz 7-8 dB lower = a bare fist on wood (start values, 3 takes each) |
| Body fall | "body fall" | armour or cloth as a layer | 6 | a kick drum |

## Creatures, magic, interface, reward
| Kind | Recording to look for | Built, or as an extra layer | Variants | Gives it away |
|---|---|---|---|---|
| Growl, roar, breath | own voice, dog, big cat; slowed to .55-.76, two on top of each other | `voice` only as a chest layer -8 | 4-6 contours | one steady pitch; a plain slowed vowel |
| Insects, birds | "cricket", "bird call", with the place in the title | - | 3-5 individuals, gaps 2-15 s from the engine | all at one pitch and dry |
| Magic, spell of light | "chime tree", "sparkle"; layers of real things: air, glass, fire, bowl | air rushes in .3 s → chord of 3 notes of the key opens slowly (attack 90-160 ms, `wave` soft, 4 voices, detune 9-11) → sparks 3-9.5 kHz, 14-45 ms, thinning out; soft `drop` -8; wide room 2 s. Or: `whoosh` + recorded chime tree + two low notes -11 | 2-4 | a fast attack on bell partials (1/2.78/5.18): heard as a "ding"; all layers ending together |
| Tap | a knock on plastic or wood, `rate` 1.7, low cut 700 Hz (`hp4`) | `noise` 1.5-5 kHz 8 ms -10 | 3 | a sine with a hard edge; bass |
| Confirm, back, error | - | `tone` partials 1/2/3/4 at 0/-10/-16/-24 dB, higher ones shorter; confirm = a fifth up, back = the pair reversed, error = two low notes a semitone down (E3 D#3); a tap under every note | 1 | square waves; > 500 ms; 2-5 kHz loud |
| Coin, win | one pour of 3-4 s: "coins spill on table", "coins poured out of a jar", "coins in a bowl": passes alone | payout: `grains` kind clip of 13 single coins, 5→17 per second, the last second thinning out, tin hits -8 under them. Pickup for arcade games: real coin from 700 Hz up + one soft note (E6) -6; or two square notes B5 75 ms, E6 .4 s; or E6 G#6 B6 every 60 ms with sparks -15 | 3 | several pours on top of each other; one sample retriggered; dull coins: the recording ends at 6-10 kHz (compare the 16 kHz band, take another recording) |
| Slot | reel stop = low knock 110-180 Hz + latch 2-4 kHz, each reel one step higher; count-up ticks in the key of the music | wins by tier, +2 dB each | 3-4 | celebrating a return ≤ stake: forbidden for real-money games in Great Britain (RTS 14F) |
- Interface notes and rewards take their notes from the key of the music that plays (references/music-composition.md).

## A complaint and what stood behind it (measured against the version that passed)
| It is heard as | Measured | Repair that passed or shortened the list |
|---|---|---|
| glass, a pill in a jar (switch, wrench, barrel) | few pure tones, long ring, `flat20` < .3 | recording; or noise of the blow up, ring ×.3-.6 |
| coins falling on coins (wrench) | twice as many second hits, 488 ms against 185 | the recorded passage |
| a clap at the start, too much bass (switch, drop) | +14…+22 dB at 125-500 Hz | remove the `drop` layer, `hp4` |
| white noise (break) | crack and tail without bumps or tones | recording of the break; crack from a real one |
| tempered steel, too ringing (barrel) | rings 662 ms against 408, holds a tone | damp the ring, more rattle, two hits on top of each other: passed at distance 0.0 |
| a machine, a finger on a balloon (creak) | slips too regular (.86 against .70), 18 dB missing at 8 kHz | the recording; two rounds of `friction` did not pass |
| wind in the room (bed) | level swings by more than 3 dB | steady air, lower; no drips in the loop |
| flat, no depth (drop) | no room, no second bubble | room of the place, recording slowed to .72-.8 |
| no reason given | - | next page: 3-4 clearly different versions, let the human pick (explosion, coins, spell: 9 of 10 versions passed) |

## Finishing chain (order)
1. Layer: high-pass everything that is not body or weight at 100-150 Hz; one owner for 180-300 Hz.
2. Sum → `["drive", 0-6]` on hits, 6-12 on explosions and engines, 0-3 on interface → room → low cut of the class → loudness → ceiling -1 dBTP.
3. Two low layers can cancel each other: compare 30-150 Hz with one of them muted; shift by 5 ms or change the `seed`.
4. Phones play nothing below ~200 Hz: weight needs a copy with `["drive", 12]` and `["hp", 150]` at -10 dB.
5. Fade at the end 10-20 % of the length, never inside a ring that is still loud.

## Sources
- Own measurements 2026-12-26 on 970 CC0 clips of FSD50K (https://zenodo.org/records/4060432) and 83 listening verdicts on eight pages
- https://www.biorxiv.org/content/10.64898/2026.01.28.702236v1.full (impacts = tones + noise bands, ring times by support)
- https://www.microsoft.com/en-us/research/wp-content/uploads/2016/10/5.pdf (Crackdown 2: varying hits of one object)
- https://github.com/threedworld-mit/tdw (measured tones of objects)
- https://en.wikibooks.org/wiki/Designing_Sound_in_SuperCollider (creak, fire, hum, motor models)
- https://patents.google.com/patent/US7894305B2/en (heel and toe 100-150 ms)
- https://research.cs.cornell.edu/Sound/fire/FireSound2011.pdf and https://joshreiss.github.io/documents/2024/Zong2024Machine.pdf (fire, explosions)
- https://violetrecording.com/how-to-make-impact-sounds/ (layers of an impact, interface notes)
- https://www.gamblingcommission.gov.uk/manual/remote-gambling-and-software-technical-standards/rts-14-responsible-product-design (RTS 14F)
- Pack lessons G-321, G-323, G-327 (`lessons/audio-designer.md`)
