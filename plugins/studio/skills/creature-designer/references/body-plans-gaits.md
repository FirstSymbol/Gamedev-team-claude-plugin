# Body-plan archetypes and gait cycles with numbers
Read when: choosing a body plan beyond "generic biped", or writing locomotion clip lengths, footfall
order and frame counts for the moveset table.

## Body-plan archetypes (pick one; borrow cues from a real analogue)
| Archetype | Real analogues | Structure cues for the spec | Rig/clip cost |
|---|---|---|---|
| Plantigrade biped/quadruped | human, bear, badger | whole sole down, heel takes load; stable, heavy, slower | medium; foot roll heel→toe |
| Digitigrade | cat, dog, birds, raptors | on toes; the "backwards knee" is the ankle (long tarsals); springy, fast | medium-high; 3-segment leg + toe |
| Unguligrade | horse, deer, cattle | on digit tips/hooves; very long lower limb, thin distal leg, mass high | high; 4-beat gaits, stiff ankle |
| Hexapod (insect) | beetle, ant, mantis | 3 tagmata (head, thorax, abdomen); legs from the thorax; front pair may grasp | high clip count → procedural feet |
| Octopod (arachnid) | spider, harvestman | 2 tagmata (prosoma, opisthosoma); 7 leg segments; palps + chelicerae in front | high; 8 IK legs, procedural steps |
| Avian | ostrich, crow, raptor | digitigrade biped, body pitched, head stabilised (head bob), wings fold in 3 parts | medium; wing fold/flap set |
| Serpentine | snake, eel, worm | no limbs; propulsion by body wave or anchor-and-pull | medium; spline IK, in-place wave |
| Aquatic (fish-like) | eel, trout, tuna, ray | thrust from body/tail wave or from fins (see table below) | low-medium; wave chain |
| Amorphous / spectral | slime, ghost, swarm | no support points; stated rule (float, flow); core/anchor carries the read | low; shader + shape keys |
| Multi-limb (many legs) | centipede, millipede | repeated segments; legs move in metachronal waves front-back | per-leg clips impossible → procedural |
- Sprawling (lizard) vs erect (mammal/bird) posture changes width and sway: sprawling = wide footprint,
  lateral body bend in the walk, low belly; erect = legs under the body, narrow track.
- Extra limbs must have a job (grasp, brace, display, sensing); limbs with no job read as noise.
- Mixed plans (spider-human, avian-reptile) keep one locomotion logic: the support legs decide gait;
  other limbs are arms, not legs, unless they touch the ground in the cycle.

## Gait vocabulary
- Duty factor = fraction of the cycle a foot is on the ground. Walk > 0.5 (human ~0.6: 60 % stance,
  40 % swing, double support twice per cycle); run < 0.5 (flight phase, no foot down).
- Symmetrical gaits: left/right of a pair alternate (walk, trot, pace). Asymmetrical: pairs move
  together with suspension (canter, gallop, bound).
- Phase = when a foot lands as % of the cycle. Lateral-sequence walk (most mammals): LH 0, LF ~25,
  RH ~50, RF ~75 %. Trot: diagonal pairs at 0/50 %. Pace: same-side pairs at 0/50 %.
- Hexapods: slow = wave (metachronal) gait, one leg in swing at a time, waves hind→front; medium =
  tetrapod; fast = alternating tripod (L1+R2+L3 vs R1+L2+R3). Cockroach duty factor falls from ~0.7
  (slow) to ≤ 0.5 (top speed), where static stability is lost: fast insect runs read "skittering".
- Octopods: alternating tetrapod pattern (L1, R2, L3, R4 vs the other four) as a starting
  assumption (verify: species-specific spider gait data before a hero clip).
- Many-legged: neighbours offset by a constant phase; a wave travels along the body.

## Horse gaits as a quadruped baseline (Wikipedia, horse gait; m/s converted)
| Gait | Beats | Speed | Suspension |
|---|---|---|---|
| Walk | 4 | ~7 km/h (~1.9 m/s) | none; 2-3 feet always down |
| Trot | 2 (diagonal pairs) | ~13 km/h (~3.6 m/s) | brief, between diagonals |
| Canter | 3 | 16-27 km/h (4.4-7.5 m/s) | grows with speed |
| Gallop | 4 | 40-48 km/h (11-13 m/s) | all four feet off ground |

## Scaling speed and cycle time by size (dynamic similarity)
- Froude number Fr = v² / (g · L), L = hip height (leg length). Animals of different size at equal
  Fr move with similar gaits (Alexander & Jayes 1983). Walk-run transition at Fr ≈ 0.5; walking is
  impossible above Fr ≈ 1; asymmetric gaits (canter/gallop) preferred at Fr 2-3.
- Walk-run speed: v = √(0.5 · 9.81 · L). L 0.3 m → 1.2 m/s; L 0.9 m → 2.1 m/s; L 2.5 m → 3.5 m/s.
- Cycle time at equal Fr scales with √L: T ≈ T_human · √(L / 0.9). Human walk T ≈ 1.1 s
  (cadence ~110-118 steps/min at ~1.3-1.4 m/s in gait-lab tables; one cycle = 2 steps) → L 2.5 m
  creature ≈ 1.8 s; L 0.3 m ≈ 0.65 s.
- A game speed far above the creature's walk-run speed needs a run/gallop clip, not a faster walk;
  a walk played > ~1.3x speed reads as sliding or scurrying (starting value; tune on capture).
- Stride length = speed × cycle time; feed it to the foot-slide check (`references/checker-method.md`).

## Frames per cycle (cycle seconds × fps; round to an even count for mirrored halves)
| Gait (example) | Cycle s | @30 fps | @60 fps |
|---|---|---|---|
| Human-size walk (L 0.9 m, 1.4 m/s) | ~1.1 | 32-34 | 64-66 |
| Human-size run (~2.75 steps/s = 165/min at ~3 m/s, de Ruiter 2020) | ~0.72 | 22 | 44 |
| Large walker (L 2.5 m) walk | ~1.8 | 54 | 108 |
| Small critter (L 0.3 m) walk / skitter | 0.65 / 0.35 | 20 / 10-11 | 40 / 21 |
| Horse-like working trot (3.61 m/s, stride 2.73 m; Clayton 1994) | ~0.76 | 22-24 | 46 |
| Serpentine wave (one wavelength passes a point) | 0.8-1.5 | 24-45 | 48-90 |
| Floater idle sway / breathing ~0.3 Hz | ~3.3 | 100 | 200 |
- Author at the project frame rate; clips run time-based in Unity, so a 30 fps authored clip plays
  smoothly at 60 Hz, but hit/telegraph frames are stated in ms too (`references/combat-readability.md`).
- Under ~8 frames per step at 30 fps a cycle strobes; switch to a run with suspension or blur motion.

## Serpentine and aquatic modes
| Mode | What moves | Use for |
|---|---|---|
| Lateral undulation | wave head→tail, pushes on ground points | default snake/tendril |
| Concertina | bunch and extend, anchor points | narrow tunnels, pipes; slow, costly |
| Sidewinding | lifted loops, few contact points | loose sand; reads "alien" |
| Rectilinear | belly scales creep, body straight | big snakes stalking; nearly no wave |
| Anguilliform | whole body, near-constant amplitude | eels, worms, ribbon monsters |
| Subcarangiform / carangiform | rear half / rear third + tail | trout-like / jack-like fish |
| Thunniform | tail + peduncle only, rigid body | fast heavy swimmers, sharks |
| Rajiform / labriform | wing-like pectoral waves / fin rowing | rays, manta-likes; hovering fish |
- Wave amplitude grows toward the tail in water; on land the body follows the head's path.
- Rig: a spline-IK chain of 8-16 bones for the body (5-8 for short tendrils); bones in-place, root
  moves by code; tail-only swimmers need 3-5 tail bones and a near-rigid torso.

## Avian notes
- Flight types: flapping, gliding/soaring, bounding (flap-burst then folded glide), hovering.
- Downstroke = power; upstroke folds the wing inward. Small birds jump to take off; big birds need
  a run-up or a drop; heavy wings beat faster (hummingbird ~43 beats/s; large birds a few per s).
- Game read: wingbeat > ~12 Hz at 30 fps aliases; use a blur wing card or shader flicker instead.

## Amorphous and spectral
- Support rule stated in one line (floats 0.3 m above ground, drags a trail, clings to walls).
- Motion budget goes to shader and shape keys; 1-6 bones for the core and appendages
  (see `studio:blender-mcp-animator` (rigging) custom rig patterns).
- Give it a front and a motion signature anyway; a symmetric blob with no front is unreadable.

## Sources
- https://en.wikipedia.org/wiki/Gait (duty factor, symmetrical/asymmetrical, lateral sequence)
- https://en.wikipedia.org/wiki/Gait_(human) (60 % stance / 40 % swing, double support)
- https://en.wikipedia.org/wiki/Froude_number (Fr ≈ 0.5 walk-run, 1.0 walk limit, 2-3 asymmetric; Alexander 1989)
- Alexander R.McN., Jayes A.S. (1983) A dynamic similarity hypothesis for the gaits of quadrupedal
  mammals, J. Zool. 201:135-152, doi:10.1111/j.1469-7998.1983.tb04266.x (metadata checked on Crossref; full text paywalled)
- https://bmcresnotes.biomedcentral.com/articles/10.1186/s13104-019-4391-0/tables/2 (115 ± 6 steps/min at 1.4 m/s)
- https://research.vu.nl/en/publications/individual-optimal-step-frequency-during-outdoor-running/ (de Ruiter et al. 2020, EJSS 20(2): preferred 165 ± 8 steps/min at ~3.04 m/s)
- https://madbarn.com/research/comparison-of-the-stride-kinematics-of-the-collected-working-medium-and-extended-trot-in-horses (Clayton 1994: working trot 3.61 m/s, stride 2.73 m)
- https://en.wikipedia.org/wiki/Horse_gait (beats and speeds)
- https://en.wikipedia.org/wiki/Bird_flight (flight types, upstroke/downstroke, wingbeat rates)
- https://en.wikipedia.org/wiki/Digitigrade (digitigrade/plantigrade/unguligrade; bird "knee" = ankle)
- https://pmc.ncbi.nlm.nih.gov/articles/PMC5719566/ (Weihmann et al. 2017, cockroach tripod/metachronal gaits, duty 0.7 → ≤ 0.5)
- https://en.wikipedia.org/wiki/Fish_locomotion (BCF and MPF swimming modes)
- https://en.wikipedia.org/wiki/Undulatory_locomotion (snake modes)
