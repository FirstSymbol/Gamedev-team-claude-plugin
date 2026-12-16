# Wayfinding, guidance and affordance language
Read when: players get lost or miss content in tests, planning guidance for a new level or a
non-linear space, defining the game's affordance language, or checking level accessibility. Landmarks, sightlines and gate types:
references/layout-and-flow.md. Visual treatment of landmarks and light: environment-designer.

## Model
- Wayfinding = orientation (where am I) + navigation (how do I get there). Give players tools to
  build their own route; do not trick them (LDB "Wayfinding").
- Mental map elements (Lynch): paths, edges, districts, nodes, landmarks. Without visible landmarks
  players fall back to dead reckoning (direction × speed × time) - keep turns few and readable.
- Players look where they move, rarely look up, and react to contrast in colour, shape, light and
  motion (LDB, from Half-Life 2; Valve playtests via GMTK 2023).

## Aid ladder (LDB estimates of players who notice; non-scientific, use for ordering)
| Tier | Aids (≈ % noticing) | Use |
|---|---|---|
| Subtle 1-20% | allegory 1, architectural pattern 4, NPC/wildlife to follow 7, unusual detail 10, sound 15, typology 20 | flavour; never the only carrier of critical info |
| Coarse 35-60% | composition/sightline 35, light/colour 40, in-world signs 40, genre tropes 45, env. storytelling 50, ground composition 55, repetition 60 | main tools for critical path and optional areas |
| Situational 70-93% | scripted event 70, breadcrumb resources 80, cutscene 90, dynamic HUD 92, active threat 93 | push without forcing; effect varies with health, ammo, pacing |
| Direct 95-98% | deep barrier 95, always-on HUD 97, hard wall 98 | last resort, breaks authenticity |
- Process: start subtle → layer coarse aids on the critical path → add stronger tiers only where
  playtests show players lost (references/playtesting-iteration.md). Every object is an aid.
- Critical information needs ≥ 2 carriers from coarse tier or above (heuristic, from the ladder).
- Signs: informational, directional (at junctions), identification (on arrival), regulatory
  ("no entry"). In-world signs read as dressing - pair with light or framing.

## Blockmesh guidance techniques (Shaver, GDC 2018)
| Technique | How | Typical use |
|---|---|---|
| Landmark | large, visible from far and from several angles; grows as you approach | global goal |
| Opening | cave mouth, door, arch draws players in; gate/valve closes behind | next milestone |
| Leading lines | roads, pipes, cables, edges toward the goal | support only; weak alone |
| Pinching | angled walls funnel to one spot | reveals: new area, boss, new enemy |
| Framing | geometry blocks surroundings to spotlight a target | threat or goal reveal |
| Light hierarchy | main route lit brighter than side exits (Yang) | critical vs optional |
- LDB caution: leading lines drawn on screenshots are self-fulfilling; players usually look
  elsewhere. Verify every aid in walking playtests, not stills.
- Passage width signals hierarchy: wide = primary route, narrow = secondary; conflicting cues
  (garage-style big door that reads locked) push players the wrong way (LDB "Circulation").

## Affordance language (game-wide, agreed with art-director)
- Each mechanic gets one consistent shape + colour code (e.g. climbable ledge = flat horizontal
  edge with painted lip). Every object clearly permits or denies the action - no middle ground
  (Schatz via 80.lv 2017; Shaver 2018).
- Buffer zones between thresholds: climbable vs not differ clearly in height/angle; remove stray
  horizontal lines near climb edges.
- Hide false affordances (looks climbable/passable but is not) with foliage, debris or shape change.
- Greybox colours carry the same codes from day one (references/blockout-unity.md).
- Affordance types: cultural (ladder, padlock), inferred (from rules), defined (learned code),
  explicit (prompt, glow). Explicit/defined break immersion - use as fallback.

## Guidance in non-linear spaces
- Hitman Paris tests: open start overwhelmed new players; fix was a tutorial plus an optional
  linear guidance layer on top of the sandbox, not a smaller level (Andersen, GDC EU 2016).
- Tell the goal, not the method (Taylor 2013); offer optional risk-reward routes signposted off the
  main path (Burnout Paradise shortcuts marked consistently; Taylor part 2).
- Illusion of openness: near-linear critical path + optional rooms + secret shortcuts (Stout 2012).
- Open world: a visible pull every ≤ 30 s of travel (Ghost of Tsushima weenies, 2021).

## Accessibility in layout (XAG 103, 108, 109, 116, 117; Game Accessibility Guidelines)
- Critical cues never by colour alone: pair each affordance/hazard colour with a shape, pattern
  or icon plus a sound (XAG 103 additional cues; GAG basic). Greybox legend uses patterns too.
- Interactables and hazards stand out by luminance contrast and silhouette, not hue (XAG 109).
- Traversal and timing: size jumps and timing windows comfortably inside the max metrics, never
  at the limit; leave hooks for assists (game speed, longer windows, skip after N fails) -
  rules with game-designer (XAG 108 difficulty, 116 time limits; GAG "precise timing").
- Navigation assist hook: an optional on-demand pointer or path to the next critical-path node,
  fed by the level doc's node list (GAG: objective reminder, orientation aids).
- Camera comfort: no forced camera rolls, long shakes or rapid swings in tight corridors; keep
  the default FOV readable and allow FOV/shake options; no flashing set pieces (XAG 117, 118).
- Puzzle levels: no solution that depends on telling colours apart; hint/skip path for stuck players.
- Test once per milestone with a colour-blindness filter and once with assists on.

## Common mistakes
- Over-signposting (paint, breadcrumbs, markers everywhere) - space feels like a theme park.
- Critical info on subtle aids only; cutscene-only cues (skipped).
- Inconsistent affordances (climbable here, same shape not climbable there) break trust.
- Designing one route only - route-finding needs real choice (LDB).
- Judging guidance from editor stills or flying camera.

## Sources
- https://book.leveldesignbook.com/process/blockout/wayfinding (aid ladder, signs, mistakes)
- https://book.leveldesignbook.com/process/blockout/massing/composition (sightlines, leading-line caveat)
- https://book.leveldesignbook.com/process/layout/flow/circulation (passage hierarchy)
- https://80.lv/articles/blockmesh-tips-from-david-shaver/ (Shaver, GDC 2018 summary)
- https://80.lv/articles/defining-environment-language-for-video-games/ (Schatz affordances, 2017)
- https://gdcvault.com/play/1023849/Level-Design-in-HITMAN-Guiding (Hitman guidance, 2016)
- https://gamedeveloper.com/design/a-taxonomy-of-weenies-the-landmarks-that-define-i-ghost-of-tsushima-i- (2021)
- https://www.gamedeveloper.com/design/ten-principles-of-good-level-design-part-1- (Taylor 2013; part 2: same URL ending part-2-)
- https://docs.xbox.com/build/game-principles/accessibility/xbox-accessibility-guidelines (XAG v3.2 list, checked 2026-12)
- https://gameaccessibilityguidelines.com/full-list/ (colour, timing, FOV, objective reminders)
