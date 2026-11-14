# Checker method: silhouette and motion tests, defect catalogue, worked spec example
Read when: writing spec §10 acceptance checks, checking a model/rig/clips against a spec
(`.team/reports/art/<asset>/creature-check-<iter>.md`), or needing a model spec to imitate.

## Evidence rules
- Judge only renders, captures, rig reports and measured numbers; never the maker's own claims.
- Each check: ID, expected value with unit and tolerance, measured value, PASS/FAIL, evidence path.
- Restate the species cue and focal point at the top of every check (silhouette drift guard).
- Defects numbered D1..Dn with severity: blocker (breaks play/budget/content rule), major (visible at
  read distance or in a clip), minor (close-up only). Iteration N+1 re-tests every open defect first.

## Spec gate (run before freeze; full form of the SKILL.md Quality bar)
- Every number has a unit; part heights sum to the total height; metrics match the brief.
- 3-6 real references cited with what is taken; one real analogue per invented part and behaviour.
- Locomotion explained by support points or a stated rule (floats, rooted); ROM covers every clip pose.
- Silhouette distinct from players at the read distance; threat and weak point read in black fill
  and greyscale, not by hue alone. Detail in one focal zone, calm rest areas, none on an unapproved blockout.
- Skeleton within budget; deform/control split explicit; Generic/Humanoid decided with a reason.
- Each attack telegraph ≥ the game-designer reaction window (default ≥ 0.4 s melee, game-constraints.md).
- Each state has move/attack/exit; every clip has a behaviour ID or "ambient".
- Diagrams ASCII/mermaid; references with URLs or paths; no open `verify` in a frozen spec.
- Makers return a deviation list with every delivery; a silent change is a defect (S-DRIFT or the matching code).

## Pixel math (use before writing any size, gap or glow rule)
- Pixels per metre at distance d: ppm = H_px / (2 · d · tan(vFOV / 2)).
- 1080p, vFOV 60°: 15 m → ~62 px/m; 30 m → ~31 px/m; 50 m → ~19 px/m. Gap ≥ 6 px at 15 m = ≥ 0.10 m;
  at 30 m = ≥ 0.19 m. Recompute for the project's FOV and resolution (horizontal FOV → convert first).
- Modeling resolution: every feature width ≥ 1.5 voxels (SDF/remesh voxel size) or ≥ 2 edge loops;
  thinner features vanish or break in remesh/LOD.
- Recessed glow: an emissive inset of opening w and depth t is visible only up to atan(w / t) off-axis;
  for ±60° visibility t ≤ 0.58 · w. Glow on convex surfaces reads from all sides.
- See-through voids: any hole meant to read as mass must be closed or backed; holes meant as
  negative space must be ≥ 6 px at the read distance.

## Silhouette tests (artist checks A*)
| Test | How | Pass (starting values; brief overrides) |
|---|---|---|
| Black fill, 4 sides + 3/4 | solid black render at read distance, game FOV, 1080p | species cue and front readable in all 5 |
| Value (after black fill) | greyscale capture, same views and distance | focal point and threat cue separate by value, not hue |
| Player confusion | IoU with scaled player silhouette | ≤ 0.55-0.6 |
| Role/class read | line-up with roster creatures of other roles | each named correctly by a reviewer blind |
| Protrusions | measure outline breaks | ≥ 15 % of height for the key cue |
| Gaps / negative space | pixel math above | ≥ 6 px at read distance |
| LOD/fog | same test at the last LOD distance and in fog | big shape + glow still read |
| Accidental readings | black fill + glow-only pass, all sides | no face, phallic, IP look-alike |
| Darkness (horror) | darkest planned background | silhouette reads by rim/backlight, not glow only |

## Motion tests (animator checks B*)
| Test | Measure | Pass (starting values) |
|---|---|---|
| Foot slide | contact foot world drift during stance | ≤ 0.05 m per contact at game speed |
| Stride vs speed | stride = speed × cycle time | ± 5 % of spec |
| Loop seam | first vs last frame transform delta | < 1e-4 |
| ROM | max joint angle per clip | within ROM table; no flips |
| Interpenetration | limb vs body in extreme poses | ≤ 0.02 m, none on silhouette |
| Telegraph / hit frames | frame of first active hit volume | exact frame, ± 0 |
| Root motion distance | displacement over clip | ± 5 % of moveset |
| Turn rate | yaw per second in turn clips | matches game-designer value ± 10 % |
| Events | frame of each event | as table ± 1 frame |
| Idle signature | visible at read distance | motion readable (amplitude ≥ 6 px) |
| Ragdoll | joint angles in 10 random drops | never beyond ROM limits |
| Unity import | clips, bounds, avatar/root node, bone count | expected list, no import warnings |

## Defect catalogue (what reviews keep finding)
| Code | Defect | Detect | Usual fix |
|---|---|---|---|
| S-DRIFT | species cue lost, generic hunched humanoid | compare to frozen §2 diagram | restore cue first |
| S-FACE | paired glows/holes read as a face | glow-only black pass | break symmetry, move glow |
| S-THIN | feature below modeling resolution or < 6 px | pixel math | thicken or remove |
| S-GLOW | recessed glow lost at view angle | off-axis render ±60° | shallower recess, convex glow |
| S-PLAYER | outline close to the player's | IoU test | change contour features |
| A-MASS | thin legs under huge mass, COG off support | side view + COG mark | column legs, shift mass |
| A-ROM | joint passes through body or flips | ROM sweep | limit rotation, add twist bone |
| M-SLIDE | feet slide at game speed | foot drift | re-time stride or add speed param |
| M-TELL | telegraph shorter than spec or overlapping another tell | frame table | lengthen, change direction |
| M-SEAM | loop pops | seam delta | match first/last keys |
| G-CAPS | creature does not fit door class / agent | agent radius vs kit | squeeze rule or size class |
| G-STATE | state without move/attack/exit behaviour | spec §7 vs GDD | ask game-designer before freeze |
| B-OVER | bones/tris/materials over budget | rig report | strip bones, LOD subset |
| S-VALUE | reads only in colour; value groups flat | greyscale capture next to black fill | push focal value contrast |
| S-NOISE | detail spread evenly, no rest areas, competes with the cue | squint/blur capture at read distance | calm zones, detail into the focal zone |
| A-LIMB | limb build contradicts speed or mass (heavy lower legs on a sprinter) | side view vs anatomy-locomotion limb table | lighten distal limb or slow the role |
| G-TURN | cannot turn in the tightest corridor/door class, clips walls | in-engine proxy turn test | shorter body, pivot turn clip, size class |
| P-EARLY | surface detail on an unapproved silhouette or proportions | iteration log vs §2 approval | back to blockout; detail after approval |

## Worked example (generic, condensed): "Ridge Stalker", elite ambusher, 30 fps
1. Intent: elite ambusher in mid-size arenas; pounces from cover; read distance 15 m. Refs: cheetah
   (digitigrade spring), hyena (sloped back), monitor lizard (tail counterweight).
2. Structure: digitigrade quadruped, sloped back, dorsal ridge (key cue), long tail.
3. Metrics: length 2.6 m, shoulder 1.3 m (0.72x player 1.8 m), hip height L 1.1 m; ridge +0.4 m
   (31 % of height ≥ 15 %); COG over the forelegs' rear third.
4. Skeleton (Generic): Root, Pelvis, Spine1-3, Neck1-2, Head, Jaw, 4 legs × 4 (upper, lower, foot,
   toe), Tail1-6 (spline IK), Phys_Ear_L/R = 33 deform (PC ≤ 40 OK; mobile cut tail to 4, no Phys = 29).
5. Deformation: shoulder and hip bend zones 5 loops; ridge plates rigid; shape keys `Breath`, `Snarl`.
6. Locomotion: walk-run speed √(0.5·9.81·1.1) ≈ 2.3 m/s. Patrol walk 1.5 m/s, cycle 1.2 s = 36 f,
   stride 1.8 m. Chase 6 m/s (Fr ≈ 3.3 → bound/gallop), cycle 0.5 s = 15 f (verify on capture).
7. Moveset (excerpt):
   `| Pounce | B-ATK-01 | one-shot | 1.77 s / 53 f | yes 4.5 m | 1-18 (600 ms) | 19-23 | Recov 24-53 | Hit_Jaw sphere r 0.3 m | evt: growl@2, land@23 |`
   Telegraph: crouch drops the ridge 0.3 m + ridge glow; weak point `Hurt_DorsalSac` exposed in recovery.
8. Constraints: NavMesh agent r 0.6 m, h 1.4 m; door class 1.2 m is too tight (0.6 - margin) →
   open question to level-designer (bigger class or squeeze clip). Max 4 on screen.
9. Checks: A1 black fill 5 views ridge readable at 15 m; A2 ridge gap to back ≥ 0.10 m; B1 foot
   slide ≤ 0.05 m at 1.5 m/s; B2 Pounce first active frame = 19; B3 33 deform bones, ≤ 4 influences.
10. Open: door class (level-designer), chase speed and pounce damage (game-designer). Not frozen until
    both are answered (no open `verify` in a frozen spec).

## Sources
- https://en.wikipedia.org/wiki/Field_of_view_in_video_games (FOV conventions; pixel math is plain trigonometry)
- https://book.leveldesignbook.com/process/combat/enemy (silhouette identification at ~10+ m)
- https://www.gamedeveloper.com/design/opinion-boss-design---tips-from-a-combat-designer (clear, non-overlapping reads)
- https://docs.unity.com/en-us/engine/current/manual/animation-section/animation-mecanim/avatar-creationand-setup/root-motion (loop pose, root motion)
- https://en.wikipedia.org/wiki/Froude_number (walk-run speed in the example)
- https://wiki.teamfortress.com/wiki/Artstyle (silhouette first, then value and colour)
- https://80.lv/articles/tidal-terrors-designing-the-monsters-of-dredge/ (proxy tests: turning, scale)
