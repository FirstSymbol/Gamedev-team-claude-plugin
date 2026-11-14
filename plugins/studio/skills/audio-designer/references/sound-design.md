# Sound design: SFX, ambience, threats, UI, radio, horror tension
Read when: designing any sound or the tension plan. The art-director's audio bible is binding; this
file turns it into design steps.

## Purpose first
Each sound has one main job: warn (threat, direction), confirm (hit, reload done), orient (motif through
walls), mood (bed, events) or social (radio, proximity voice). Warning and orienting sounds win the mix.

## Category recipes (structure, not taste)
- Weapon: transient ≤ 3 ms + body 60-250 Hz + mid "crack" + mechanics as separate events (mag, bolt) +
  room tail from a real impulse response; close/far × inside/outside = 4 sets; ≥ 6 variants. Far shot =
  its own asset, not the close one turned down. Mechanics events come from the Asset spec clip events.
- Footsteps/impacts: surface × gait × ≥ 6 variants; round-robin, no consecutive repeat.
- Creatures/minions: classes distinct in timbre and event rate; organic source (processed recording) or
  formant model + breath; no sine glides as the main layer.
- Threat motif: one timbre identity per threat type, 8-20 s seamless 3D loop, readable in mono and after
  occlusion low-pass 1.0-1.5 kHz; direction cue audible within the game-designer's audible range.
- State objects (generators, devices): hum with beating + crackle; approach raises brightness/modulation,
  not only level; break = 100-200 ms hard silence + discharge + tail; restore = audible return.
- Ambience: layer 1 room tone loop 30-60 s (no audible seam), layer 2 random events every 20-60 s,
  layer 3 proximity sources; no melodies; families match environment-designer emitter intents.
- UI: tactile, < 250 ms, low and dry; danger/confirm/error differ by rhythm and timbre, not only pitch.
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
  groups hear different tension (Dead Space "fear emitters" idea; verify primary source).
- Multiplayer legibility: cap simultaneous instances per event, prioritise threats near the listener,
  duck beds on speech.
- Accessibility: tinnitus effects and flicker-synced sounds toggleable; never make a threat audible-only.

## Process lessons
- Code-synthesised oscillator/noise sounds read cartoonish as finals: use hybrid recorded layers and
  label pure synth stand-ins PLACEHOLDER until an art-director brief with real references exists.
- Choose sample takes by loudness/RMS; peak-normalising a random onset turns handling noise into a
  full-scale layer.
- Define analysis windows per sound class for spectral metrics; a small late HF event dominates a
  whole-clip centroid.
- Seed noise per instance; identical-seed noise summed across N streams adds coherently.

## Sources
- https://gamedeveloper.com/audio/video-building-fear-in-i-alien-isolation-i- (GDC 2015 "Building Fear in Alien: Isolation")
- https://pcgamer.com/the-audio-of-alien-isolation (sculpted tension, AI-driven sound)
- https://www.vice.com/en/article/kill-screen-episode-5-the-immersive-sound-design-of-idead-space-3i/ (Dead Space audio)
- https://mcvuk.com/development-news/how-alien-isolation-is-using-audio-to-manipulate-player-emotions
