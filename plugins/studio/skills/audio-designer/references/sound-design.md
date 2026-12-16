# Sound design: SFX, ambience, threats, UI, radio, horror tension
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
- Weapons, footsteps, impacts, ambience systems and UI sets → references/audio-systems.md.
- Creatures/minions: classes distinct in timbre and event rate; organic source (processed recording) or
  formant model + breath; no sine glides as the main layer.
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
- Code-synthesised oscillator/noise sounds read cartoonish as finals: use hybrid recorded layers and
  label pure synth stand-ins PLACEHOLDER until the audio bible names real references for them.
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
