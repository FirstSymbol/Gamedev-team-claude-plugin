# Sound systems: footsteps, weapons, impacts, ambience, UI sets
Read when: specifying a whole sound system (data contract + asset sets), not a single sound. Audible
ranges and cue meaning → game-designer; detection/raycast code and runtime tables → unity-developer.
Variation and voice limits → references/runtime-variation-voices.md. Layers in ms, Hz and dB per class →
references/sfx-recipes.md; which source a layer may use → source ladder in references/sound-design.md.

## Coverage audit (before estimating)
- Asset lists written by non-audio devs typically miss 100-400 % of the events needed for reasonable
  polish (A Sound Effect tips, 2018) - derive the list yourself from these baselines, then reconcile.
| Source of events | Baseline |
|---|---|
| Animations | one sound (or explicit "silent") per animation with contact, effort or movement |
| Environments | one bed + several spot ambiences/emitters per zone |
| Surfaces | footsteps per gait + bodyfall/landing per surface and actor class |
| Physics props | impact by size class + scrape/roll loop |
| UI screens | every interactive element state (UI sound sets below) |
| VFX / abilities | start, loop, end/impact per effect; ask artists to flag new visual assets |
- First three rows from the source; the last three are proposals. Mark each row with its origin (anim
  name, zone, physics material) so new content shows up as a gap.

## Footsteps / surface system
- Data contract for unity-developer: trigger = foot-plant animation events (named in the creature or
  Asset spec), never timers; parameters `surface`, `gait` (walk, run, sprint, crouch, jump, land),
  `actor class` (boots, bare, heavy creature), optional `wetness`, `speed`.
- Surface source: physics material / terrain layer → surface ID table owned by audio-designer; a
  `default` surface always exists; an unmapped surface logs a warning (silent step = bug).
- Layers per step: impact (heel/toe) + surface texture (gravel crunch, water splash) + foley (cloth,
  gear rattle) as a separate event per actor class, so gear changes do not multiply step sets.
- Sets: ≥ 6 variants per surface × gait for the player; landing = its own heavier set; NPCs may share.
- Starter surfaces (pick per game): concrete, tile, metal solid, metal grate/hollow, wood, dirt/gravel,
  grass, mud, shallow water, snow/sand, carpet.
- Multiplayer legibility: enemy steps read position before realism; separate assets for an enemy one
  floor above/below or on a roof (Apex Legends interview); own steps quieter than others (proposal; levels
  per the audio bible); a distinct step set per character/class lets players hear who is coming
  (Overwatch, GDC 2016).
- Common bug: steps keep the old surface after a material change - test transitions, not only surfaces.
- Cadence from the walk cycle the player sees (view bob period, clip contact phases), never a guessed
  interval; each take has one dominant hit (second hit ≤ -12 dB or within 40 ms) (G-327). At walking pace the toe,
  100-150 ms after the heel, may reach -9 dB (5 ms RMS; measured on accepted takes); in a run keep to -12.

## Weapon audio
| Layer | Content | Plays for | Notes |
|---|---|---|---|
| Mechanics | trigger, hammer, bolt, magazine | close only | events from the Asset spec (OnMagOut...) |
| Transient / crack | the sharp first moment | close, mid | trim so it starts at sample 0 |
| Body | the weight, from real recordings | close, mid | ≥ 6 variants |
| Low end | sub thump | own weapon only, 2D | do not stack on many shooters |
| Distance sets | close / mid / far / very far (≥ 4) | by distance parameter | far = own design (less transient, more boom, slap), not close turned down |
| Tail | interior small/large, exterior open/urban/forest/canyon | shooter environment | keep core dry; tail by environment or reverb send |
| Shells / casings | brass on surface | close | surface-dependent set |
| Handling | reload, switch, dry fire, low ammo, overheat | owner (+ close others) | separate events |
- Distance bands (proposal, genre-dependent): close 0-15 m, mid 15-60 m, far 60-200 m, very far
  200 m+; crossfade by a distance parameter, then rolloff.
- Reference scale: Apex Legends used ≥ 4 distance layers per weapon, 16+ modelled environments (6
  interior, 10+ exterior) and aim-dependent EQ (a gun aimed at you sounds more threatening).
- Automatic fire: per-shot one-shots with round-robin (Unity Audio Random Container Automatic → Pulse
  keeps a steady interval) or loop + release tail for very high rates; choose with unity-developer and
  measure voices.
- Own weapon: spatial blend 0.8-1 near-field layers; others fully 3D (references/unity-mixer-spatial.md).
- Gunshot body from layered real recordings (close crack + real low boom + gated room tail); synthesis
  only as a sub/thump layer - noise or sine bodies read as drum/soft (G-323).
- Several shots in one generated file come out limited flat: build and level single shots.
- Rank candidates against the human-accepted reference by time shape first (5/20 ms envelope, >300 Hz
  plateau, dropouts, -20/-30/-40 dB decay times), band shares second (G-323).

## Impacts: material matrix
| Projectile / object ↓ × surface → | concrete | metal | wood | dirt | water | glass | flesh |
|---|---|---|---|---|---|---|---|
| bullet | set | set | set | set | set | set | set |
| melee (blunt / sharp) | set | set | set | set | - | set | set |
| physics prop (wood / metal / plastic) by size S/M/L | set | set | set | set | set | - | - |
- Layers: transient + debris/scatter + resonance/ring (metal, glass); size class picks the set,
  impulse picks level and whether debris plays.
- Physics props: minimum-impulse threshold and per-object cooldown (start 50-100 ms, proposal) against
  contact jitter spam; rolling/scrape = loop driven by speed.
- Near-miss flyby / crack near the listener is its own event with a radius from game-designer.
- Empty cell = explicit fallback set; list fallbacks in the spec.

## Ambience
- Bed: stereo (or ambisonic) 2D loop per zone, ≥ 20 s (listeners notice repeated noise up to a 20 s cycle; doi
  10.1027/1618-3169.51.4.240, abstract); Dead Space used 2-3 min loops plus a randomised
  "ambi-patch" of small panning sounds so long explorations do not repeat (2009).
- Scattered one-shots: random position within a radius around the listener, interval 20-60 s with
  randomisation (FMOD Scatterer; Unity Audio Random Container Automatic → Offset + Time randomisation).
- Point emitters: mono 3D loops (machines, water, wind gaps) from environment-designer emitter intents.
- Indoor bed: character from hum, machines and room tone; broadband noise low and steady. Noise whose level
  swells by more than ~3 dB over seconds reads as wind blowing through the room (start value).
- Zone transitions: crossfade 1-3 s at portals; reverb zone change in sync; weather/time-of-day as
  parameters on the bed, not new beds.
- No melodies or standout events in beds: a drip, creak or knock inside the loop is recognised when it comes
  back; play it as a scattered one-shot. Low level so cues win the mix.
- Runtime-assembled levels (modules placed by seed): key bed, reverb class and occlusion on per-module
  tags and volumes known at plan time; per-scene baked data does not exist there (G-332).

## UI sound sets
| Event | Length | Rule |
|---|---|---|
| Navigate / hover | < 80 ms | quietest UI sound; rate-limit when scrolling lists |
| Confirm / select | < 250 ms | one family; rising contour = gain (audio bible feedback language) |
| Back / cancel | < 200 ms | falling contour |
| Error / denied | < 300 ms | rhythm differs (double pulse), never punishing |
| Panel open / close, tab | < 300 ms | pair open/close as a set |
| Reward / purchase / level-up | 0.5-2 s | tiered; skippable with visuals |
| Notification | < 500 ms | distinct from gameplay warnings |
| Slider tick, text typewriter | < 50 ms | rate-limit, alternate 3+ variants |
- UI is 2D on the UI bus, plays while the game is paused (pause exemption = unity-developer), and is
  excluded from gameplay snapshots (Downed, Stress).

## Sources
- https://www.asoundeffect.com/apex-legends-sound/ (distance layers, 16+ environments, floor-aware footsteps)
- https://www.gamedeveloper.com/audio/weapon-sound-design-for-sci-fi-shooters (weapon events, near/far sets, 2014)
- https://violetrecording.com/how-to-design-sound-effects-for-games/ (layers, trimming, mono positional)
- https://gameinformer.com/b/features/archive/2009/12/11/feature-noises-in-the-dark-exploring-the-sounds-of-dead-space.aspx (ambience loops + ambi-patch)
- https://docs.unity.com/en-us/engine/6000.3/manual/audio/random-container/ui (Pulse/Offset triggers, 6.3 LTS)
- https://asoundeffect.com/game-audio-tips (asset lists miss 100-400 %, coverage baselines, 2018)
- https://pcgamesn.com/overwatch/overwatch-devs-on-creating-a-game-you-can-play-by-sound-and-announcing-dolby-atmos-support (unique footsteps per hero)
- Pack lessons G-323, G-327, G-332 (`lessons/audio-designer.md`)
