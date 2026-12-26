# Sound design: source ladder, SFX, ambience, threats, UI, radio, horror tension
Read when: designing any sound or the tension plan. The audio bible (references/audio-direction.md) is
binding; this file turns it into design steps.

## Purpose first
Each sound has one main job: warn (threat, direction), confirm (hit, reload done), orient (motif through
walls), mood (bed, events) or social (radio, proximity voice). Warning and orienting sounds win the mix.
- Systems serve gameplay: name the core mechanic first, then the audio system it depends on (occlusion
  for stealth, responsive impacts for physics, variation for ambience) and build that before polish
  (Kastbauer via A Sound Effect, 2014).
- Complexity only where it pays: a 2D platformer does not need five randomised foley layers (A Sound
  Effect tips, 2018).

## Source ladder (what may become the final sound)
Take the highest rung that can give the sound. Any lower rung may be added on top as a layer.

| Rung | Source | Use for | Condition |
|---|---|---|---|
| 1 | recording: own, CC0 (`sound_fetch.py`), or single files of a licensed library that a human picked and downloaded; cut, cleaned, layered | every real thing a player knows: gunshot body (always, G-323), breaks, hits, switches, doors, drops, steps, cloth, creature voices | register row per source; a licensed layer makes the render licensed (libraries-recording.md) |
| 2 | print of a recording: layer `{"gen": "modal", "like": NAME}` in `sfx_make.py`, names from `sfx_learn.py --list` | struck and dropped objects: any number of takes, sizes, forces of one real object; layer under a recording | prints only from CC0 or own recordings; alone it is a stand-in for a known object until the human accepts it |
| 3 | physical theory and noise models (`whoosh`, `noise`, `water`, `hum`, `tone`, `grains`, `blast`) | whooshes, wind, hum, water, steps on hard floor, UI, magic, radio, devices; sub and sweetener layers | brief that names real references (G-105), no `fail` in the checker, the human's verdict by ear |
| 4 | output of a generative audio model | stand-in only | `PLACEHOLDER - NOT FOR RELEASE` until compliance-advisor clears tool and plan (G-320) |

- Start from the nearest recipe in `assets/sfx_book.json`, first those with `accepted` (a human heard and took them).
- Search for the recording before you write a new recipe; which kinds passed by ear without one →
  references/sfx-recipes.md, rule 1.
- Struck object by theory (`material`, `shape`, `size`) only when neither a recording nor a print exists.
  What goes wrong: a few pure tones with little noise read as glass or as a beep, whatever the material.
- Notice it by measuring: `flat20` (noise share of the first 20 ms, audio-qa.md). Medians of real recordings:
  steps, doors, stone, paper .50-.56; metal hits, knocks, switches, breaking glass .41-.44; coins, keys, chains,
  dishes .31-.37; water drops .30; cups and glasses .22 (all 35 kinds: references/sfx-recipes.md). Bare tones < .1.
- `flat20` below .3 on anything but glass, dishes, coins, keys, chains and drops: add noise of the blow (`grit`,
  `chatter`), shorten the ring (`damp` down, `held` up) or go one rung up (start value).
- Break, snap, burst: the loud broadband crack stands at 0 ms and is the loudest moment, ≥ 6 dB over every
  later shard or debris event (start value). Shards without a crack read as "nothing broke".
- Music: recorded instruments (CC0 banks, music-rendering.md) for the finish; synthesis for the draft, for
  styles that are synthetic by nature, and where no recording exists.

## Verdict log (`.team/specs/audio/verdicts.md`)
| Date | Page | Sound, take | Verdict | The human's words, word for word | Recipe hash | Next change |
|---|---|---|---|---|---|---|
- Copy the words from the listening page as they are; no summary, no translation in that column.
- Before you touch a sound, read its rows: keep what was accepted, change only what the words name, never
  offer a rejected approach again. A verdict covers the takes that were played, not later ones.
- "Good" → set `"state": "approved"` in its manifest and never render over it: new versions go to another folder
  until the human replaces the old one (G-321). No script sets this state, you do; `sfx_make.py` obeys it,
  `music_make.py` does not and writes over an approved piece.

## Competitive legibility ("play by sound", Overwatch GDC 2016)
- Pillars: clean mix, pinpoint location, every sound carries gameplay information, descriptive VO.
- Rank sources by threat to the listener, not by loudness: an enemy aiming at or engaging you outranks a
  closer one looking away; only the top-ranked sources get full mix presence, the rest drop back.
- Use path distance (how far the enemy must travel to reach you), not straight-line distance - an enemy
  on the floor above with no quick route is not an immediate threat.
- Occlusion as information: muffled = safe for now, clearing up = threat approaching.
- Identity per actor class: each character/class gets its own footstep set so players learn who is
  coming; friend vs foe differ in at least one cue (proposal; spec it with game-designer).

## Category recipes (structure, not taste)
- Weapons, footsteps, impacts, ambience systems and UI sets → references/audio-systems.md; layers with ms,
  Hz and dB per class → references/sfx-recipes.md.
- Creatures/minions: classes distinct in timbre and event rate; organic source (processed recording of a voice or
  an animal), formant model and breath only as layers under it; no sine glides as the main layer.
- Threat motif: one timbre identity per threat type, 8-20 s seamless 3D loop, readable in mono and after
  occlusion low-pass 1.0-1.5 kHz; direction cue audible within the game-designer's audible range.
- State objects (generators, devices): hum with beating + crackle; approach raises brightness/modulation,
  not only level; break = 100-200 ms hard silence + discharge + tail; restore = audible return.
- Radio: push-to-talk on/off clicks (2-3 variants), squelch tail 80-150 ms, quiet carrier loop,
  dropouts for stress states; speech intelligibility first.

## Horror tension (when the game is horror)
- Uncertainty beats volume: directional cues with no visible source (motif through walls, distant
  knocks) build dread; the payoff is rarer than the cue.
- Silence is a tool: plan windows where beds drop to near room tone before reveals; keep a low room tone
  so silence does not feel like a bug.
- Stingers are rationed: first sighting, major state breaks, true surprises; cooldown (starting ≥ 60 s
  per player); never on routine spawns. Humour, if any, lives in voices, not SFX.
- "Wrong" physics for the uncanny (tone drifting against the room, echo without a source, breath in
  metal) works only if everything else is realistic.
- Tie tension layers to space (radius around a threat) rather than scripted timers, so split co-op
  groups hear different tension. Dead Space (2008): every enemy carries an invisible "fear emitter"
  broadcasting how much fear the player hears, up to 4 music layers rising with proximity; Dead Space 3
  gives every object a fear value 0-1 that drives music, breathing and discordant notes.
- Contrast over constant intensity: put the quietest space (only breath and suit foley) next to the
  loudest; dread lives in the gaps.
- Subliminal layers: blend animal and human sources in creatures (e.g. an infant coo inside a monster
  vocal) - listeners sense more than they name.
- Tension plan table per zone: intensity state (calm, unease, threat near, chase, release) → bed
  level, motif layers, music stems, allowed stingers, silence window length, exit condition.
- Release matters: after a chase drop to room tone for 10-30 s (proposal) before the next build, or
  fear flattens into noise.
- Multiplayer legibility: cap simultaneous instances per event, rank threats per the competitive
  legibility section above, duck beds on speech.
- Accessibility: tinnitus effects and flicker-synced sounds toggleable; never make a threat audible-only.

## Process lessons
- Bare oscillator and noise sounds read cartoonish as finals (G-105): use the ladder above; a rung 3 sound
  stays PLACEHOLDER until its three conditions are met.
- Choose sample takes by loudness/RMS; peak-normalising a random onset turns handling noise into a
  full-scale layer.
- Define analysis windows per sound class for spectral metrics; a small late HF event dominates a
  whole-clip centroid.
- Seed noise per instance; identical-seed noise summed across N streams adds coherently.

## Sources
- https://gamedeveloper.com/audio/video-building-fear-in-i-alien-isolation-i- (GDC 2015 "Building Fear in Alien: Isolation")
- https://pcgamer.com/the-audio-of-alien-isolation (sculpted tension, AI-driven sound)
- https://www.vice.com/en/article/kill-screen-episode-5-the-immersive-sound-design-of-idead-space-3i/ (Dead Space audio)
- https://gameinformer.com/b/features/archive/2009/12/11/feature-noises-in-the-dark-exploring-the-sounds-of-dead-space.aspx (fear emitters, 4 layers, contrast, subliminal layers)
- https://www.killscreen.com/dead-space-3s-fear-system-most-horrifying-audio-youll-ever-not-see/ (fear value 0-1)
- https://mcvuk.com/development-news/how-alien-isolation-is-using-audio-to-manipulate-player-emotions
- https://pcgamesn.com/overwatch/overwatch-devs-on-creating-a-game-you-can-play-by-sound-and-announcing-dolby-atmos-support (Overwatch importance, path distance)
- https://www.asoundeffect.com/game-audio-4-golden-rules-for-technical-sound-design/ (systems serve gameplay, 2014)
- https://www.biorxiv.org/content/10.64898/2026.01.28.702236v1.full (hits = tones + noise bands; the first 20 ms are flat noise)
- Pack lessons G-105 (`lessons/common.md`), G-320, G-323 (`lessons/audio-designer.md`)
