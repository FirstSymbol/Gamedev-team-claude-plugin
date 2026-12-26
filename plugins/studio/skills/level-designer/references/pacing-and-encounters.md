# Pacing & encounter design

## Pacing tools
- **Intensity graph**: x = critical-path time (or level %), y = intensity 0–10. Plot planned
  beats; compare with playtest (deaths, heart-rate proxies: retries, damage taken, speed).
  Target shape: rising waves with valleys; biggest peak near the end; valley after each peak.
- **Beat chart** (per level or chapter):

| # | Beat | Type (combat/traverse/puzzle/story/reward/rest) | Intensity | Mechanic (intro/develop/test/twist) | Duration | Narrative note |
|---|---|---|---|---|---|---|
| 1 | Courtyard ambush | combat | 6 | test: dash-cancel | 2 min | first sight of tower (landmark) |

- **Variety rule**: avoid > 2 consecutive beats of the same type at the same intensity
  (heuristic); alternate challenge with breathers, exploration, reward.
- **Rest/safe spaces**: after peaks; save points, shops, story, vistas of the next goal.
- **Intensity ≠ difficulty**: rate suspense/stakes, judged from playtests, not enemy count (LDB).
- Start slow and quiet (mood, warm-up); players go numb after ~10+ min of sustained high intensity
  (LDB); avoid a maximum-intensity final boss - endings readable, tells simple. Uncharted 2's last
  chapters stay below the earlier max peak (Costiuc 2019).
- Rhythm vocabulary (LDB): pulse (regular beat), accent (key beat), rest, motif (repeat), variation,
  syncopation (off-beat surprise: false exit, second boss). Adjacent scenes: different obstacle types;
  no puzzles inside peak sections (Costiuc 2019).
- Two charts (Costiuc): high-level = intensity 1-5 per chapter; low-level = table of segments by
  mechanic per chapter, to spot repeated obstacle types.

## Planning method: intensity plan (Lopez 2008, condensed)
1. Brainstorm 2-3× more locations than needed; per level list 5-6 key action events + 5-7 generic
   mechanic events; a location with < 3 events is weak.
2. Cut 10-20% for schedule risk; rank locations by appeal vs build cost.
3. Rate events 1-10 by group vote; order ascending; ≥ 3 action events per location.
4. Bookend every key action event with lulls (trough → peak → trough); insert plot events.
5. Time metrics: level lengths equal or increasing; peak intervals equal or shrinking; 30 s gridlines.
6. Trend check: intensity rises level to level (strict: each key event > previous; relaxed: per
   level only; level-to-level jumps > 20% questionable). Flag flat or falling spots and revise.
7. Build: convert time to distance; fillers never exceed the next key event's intensity.
8. Re-rate blind after build; review every 4-6 weeks; cut 30-50% of unbuilt content if not all levels
   have a first implementation by two-thirds of production.
- Alternative (LDB "pile of beats"): prototype many isolated fights/puzzles, playtest each, keep the
  best, then arrange them on the graph.
- Plans go stale: the playtested level wins over the document; update the graph from tests.

## Introduce → develop → twist → conclude (kishōtenketsu-style)
- Nintendo's 3D Mario levels: introduce a gimmick safely, develop it with added risk,
  twist it (combine with another idea or invert it), conclude with a final test — then drop
  it (cf. Hayashida interview; GMTK analysis). Each mechanic gets a short, complete arc.
- Teach in a safe space (no fail or cheap fail) → test with stakes → combine with known
  mechanics → master test. Never introduce a mechanic inside a hard encounter.
- LDB variant teach → test → twist: teach, test recognition with prompting, twist with less
  prompting to test recall; space the twist away from the test, not right after it.
- Players do not learn while stressed (Valve via GMTK 2023): teaching beats sit in valleys.
- Each level teaches or twists something new (Taylor 2013; Zelda dungeon item → boss twist).

## Director-style dynamic pacing (Left 4 Dead)
- AI Director tracks per-player "intensity" (damage, nearby deaths, incapacitation) and
  cycles Build Up → Sustain Peak → Peak Fade → Relax, spawning/withholding enemies
  accordingly (Booth, Valve, 2009). Use as a model for wave spawners and roguelike rooms:
  cap peak duration, guarantee relax windows.

## Combat encounter anatomy
- Build order (LDB): enemies → encounters → cover → map balance; each depends on the previous.
- Plot every fight as before / during / after: enemy state (unaware, alert, en route), who starts
  it, waves or stages, how the player knows it is over, alternative outcomes (LDB "Encounter").

| Element | Decide |
|---|---|
| Goal | kill all / survive N s / reach exit / protect / escape — vary across the level |
| Arena | size vs weapon ranges; cover (low/high), verticality, flanking routes, retreat space |
| Entry | player sees the arena before committing (prospect) where fairness matters; ambushes are deliberate, rare beats |
| Enemy composition | roles mix (below); first wave readable; elites later |
| Spawns | in front/peripheral vision; avoid behind-the-player spawns unless telegraphed; stagger waves by trigger/count/time |
| Resources | health/ammo placed to support intended pacing (more after peaks) |
| Exit/reward | clear end signal (music, door opens, loot); short breather |
| Difficulty knobs | enemy count, roles, aggression/accuracy, spawn rate, time limit, resource supply, arena hazards |

| Enemy role | Function | Example design note |
|---|---|---|
| Fodder | power fantasy, crowd | dies in 1–2 hits; groups |
| Soldier | baseline pressure | standard ranges, flanks occasionally |
| Ranged/sniper | forces movement/cover use | long sightline; reachable position |
| Tank/heavy | forces focus/weak points | slow, telegraphed attacks |
| Disruptor/flanker | breaks camping | approaches from side routes |
| Support | priority target | heals/buffs others; visually distinct |
| Elite/boss | test of mastery | phases, unique patterns |

- Readability: each attack has a telegraph (animation + audio + VFX) proportional to its
  damage; heavy hits telegraph longer. Limit simultaneous attackers on the player (token
  system: e.g. 1–3 melee attackers at once, heuristic) — request from unity-developer.
- Fairness: off-screen damage indicated; no unavoidable damage without a learnable cue.
- Telegraph danger and leave an escape so failure feels like the player's fault; follow wins with
  a payoff (Birdwell 1999, Half-Life).

## Opening the arena: footholds (LDB, after Yoder)
Without a foothold players fight from the doorway and the arena goes unused. Pick one per arena:
| Method | Setup | Watch for |
|---|---|---|
| Player ambushes | enemies unaware, visible from the entrance; reinforcements around a corner | entrance must give a safe survey spot |
| Enemies ambush | arena starts empty; spawn past a midfield threshold; bait item lures in | surprise works once - keep it moderate in difficulty |
| Vista + one-way entry | enemies seen from a high point out of reach; drop-in commits the player | testers skip the vista → add resources there, smooth the route |

## Enemy palette per encounter (LDB)
- 1 type: tutorial or rest; 2 types: a relationship (e.g. tank + ranged); 3: complex; 4: best as two
  factions fighting each other; 5+: chaos - players track only a subset.
- Difficulty also comes from layout: 3 enemies around one big central obstacle can be harder than
  5 beside two small blockers (Stout 2012, Zelda). Fewer types combined later > many new types.
- Personas: list the project's play styles (stealth, hacker, run-and-gun); state which ones each
  encounter supports and give each supported persona a tool (hack target, vent route).
  Nudge behaviour short-term: ammo starvation pushes an unused mechanic (LDB).

## Cover (LDB "Cover"; Uncharted 4 metrics)
| Cover height | Value | Reads as |
|---|---|---|
| High | ≥ 1.75 m (head) | full cover, blocks elevated shots, exposes on side-step |
| Low | 0.90-1.25 m (waist) | crouch cover, keeps awareness of the fight |
| Not cover | ≤ 0.5 m (knee) | decor / step; never ambiguous with low cover |
- Convert to your controller's crouch/stand eye heights (references/layout-and-flow.md, Metrics).
- Types by movement: maneuver (move around it, arcade), tactic (duck and pop), system (cover state).
- Attributes: height, width (narrow exposes), solidity (soft cover hides from AI only), facing,
  corner sharpness, permanence (breakables temporary; moving cover slow or huge).
- Shooter layout: enemies start covered, middle = no-man's-land, side paths reward with safety;
  stealth layout: enemies exposed, side paths critical. Swapping them changes behaviour.
- Mistakes: many tall wide blocks = maze, lost sightlines to threats; inconsistent cover shapes
  confuse cover systems; repetitive box cover looks artificial in realistic games.
- MP: low cover > tall cover for awareness (LDB).

## Boss design checklist
- [ ] Arena reinforces the fight (cover, hazards, phase changes alter the space).
- [ ] 2–4 phases; each adds/changes one pattern; phase transitions are breathers.
- [ ] Every pattern telegraphed and punishable (opening after the attack).
- [ ] Tests mechanics taught in the preceding levels — none new.
- [ ] Checkpoint right before; retry cost ≤ ~30 s to re-engage (heuristic).
- [ ] Fail telemetry: death cause by pattern/phase.

## Non-combat beats
- Traversal: rhythm via gap spacing and timing; escalate with hazards and moving parts;
  open/close camera framing to vary feel.
- Puzzles (in action games): goal visible, components visible, no pixel hunts; hint after N
  attempts or T seconds; solution uses mechanics in a new combination.
- Stealth: readable AI states (unaware/suspicious/alert), sightline cones, multiple routes,
  recoverable failure.
- Narrative beats: player keeps control where possible; short cutscenes at valleys, not peaks
  (→ narrative-designer).

## Session pacing by platform
- Mobile: levels/rounds 1–5 min; natural stop points every few minutes; progress saved at
  every stop; one peak per level.
- PC/console: 30–90 min sessions; chapters with save points every ~10–20 min of play
  (heuristic); bigger arcs per chapter.
- Multiplayer: match pacing via objective timers, respawn waves, map control shifts.

## Sources
- Booth, "The AI Systems of Left 4 Dead" (Valve, 2009) https://cdn.akamai.steamstatic.com/apps/valve/2009/ai_systems_of_l4d_mike_booth.pdf
- Totten, "An Architectural Approach to Level Design", 2nd ed. (CRC Press, 2019) — pacing, prospect/refuge
- The Level Design Book: https://book.leveldesignbook.com/process/preproduction/pacing ,
  https://book.leveldesignbook.com/process/combat/encounter , https://book.leveldesignbook.com/process/combat/cover
- Lopez, "Building a Pacing Structure" (2008) https://www.gamedeveloper.com/design/gameplay-fundamentals-revisited-part-2-building-a-pacing-structure
- Costiuc, "Charting Through Pacing of Uncharted 2" (2019) https://gamedeveloper.com/design/charting-through-pacing-of-uncharted-2-part-1---pacing-principles
- Stout, Zelda level design (2012) https://gamedeveloper.com/design/learning-from-the-masters-level-design-in-i-the-legend-of-zelda-i-
- Birdwell, "The Cabal" (1999) and Brown, "Valve's Secret Weapon" (2023): see references/learning-sources.md
- Game Maker's Toolkit (Mark Brown), "Super Mario 3D World's 4 Step Level Design" (YouTube, 2015-03-16) https://youtu.be/dBmIkEvEBtA
- Schell, "The Art of Game Design", 3rd ed. (CRC Press, 2019) — interest curves
