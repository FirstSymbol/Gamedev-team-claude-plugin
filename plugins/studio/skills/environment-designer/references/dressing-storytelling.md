# Set dressing and environmental storytelling
Read when: writing the dressing and story sections of a room/zone spec, or prop lists per room type.

## Dressing layers (place in this order; each layer survives removal of the next)
1. Structure - modules and kit pieces (walls, pillars, ceilings, floors).
2. Fixtures - what the room was built for: benches, hoods, pumps, racks, lockers (on walls, out of paths).
3. Clutter - small use traces: papers, tools, cables, boxes (clusters, not even sprinkles).
4. Story vignette - one per room, the "what happened here" moment.
5. Influence gradient - decay, growth, frost, damage; density grows toward the threat or goal.

## Density and placement rules
- Cluster: 3-7 objects, odd counts, one dominant item; negative space between clusters.
- Clear zones: nothing in clear path widths, door openings, interaction volumes or cover lines; small
  decor (e.g. < 0.3 m) gets no collider and never sits where players path.
- Wall-hugging first; floor clutter only in corners/edges; never fake cover: props 0.8-1.5 m tall in a
  fight space need level-designer approval (they change combat). Keep combat rings clear.
- Repetition: the same prop at most twice per view; vary rotation and wear; one prop atlas per family.
- Labels: fictional, short (≤ 2 words), not gameplay-critical; never baked into textures - text is a
  decal driven by a localisation key (narrative-designer owns keys and limits).

## Environmental storytelling ("What happened here?")
- Stage space so players infer a sequence: cause → action → consequence (alarm → hasty evacuation →
  overturned chair, half-packed box, door wedged open).
- Readable at 5 m without text; notes add to the story, never carry it alone (texts by narrative-designer).
- Keep the time consistent: "abandoned recently" means papers, cups, coats - no decay older than the event.
- Respect content limits (bodies, remains, gore) from the project's compliance notes; implied absence
  (empty coats, dropped bags) often reads stronger.
- Every vignette lists its props, positions (grid cell), read distance and the narrative fact it supports.
- Hero objects of a room (interactables, threats) stay the focus: benches low and dark along walls,
  no glints next to them; light leads to them.
- Place by use, not by grid: pulled-out chair = someone sat; scuffs trace foot traffic; objects with
  no use read as a museum display (Kislitsin, 80.lv 2025). Wear causes: worldbuilding-wear-scale.
- Separate setting from inhabitants: the kit is the setting; who lives there now is dressing, so one
  kit carries several stories (Burgess, GDC 2013).

## Story facts: what to say and where (LDB "Storytelling"; Jenkins; Carson)
1. List the vital facts only (what the player must know); cut secondary lore to notes or nothing.
2. Order them by dependency: a fact that needs another comes later; a fact placed after a related
   event hits harder. Map each fact to a beat on the level-designer's critical path.
3. Give each vital fact ≥ 2 carriers (vignette + light, prop + note, sign + sound): players miss
   things, so embedded story is redundant (Jenkins, "embedded narrative").
4. Prefer facts the player acts on (a jammed door explains the detour) over facts only seen (LDB).
5. Optional facts go on side routes and in dead-end rewards, never as the only path signal.
- Environmental storytelling shows past, static events; present action needs scripting
  (→ narrative-designer, unity-developer).
- "Where am I?" answered within ~15 s of entering a new zone by its identity props and light;
  then the player's role (Carson 2000).
- Restraint: keep unimportant corridors plain; save one ornate or lit detail to lure players on;
  nudge one element out of line - perfect grids and symmetry read artificial (Carson 2000).
- Revisits: change the space (damage, light, occupants) so time is felt; persist player damage.
- Clustering method (LDB): duplicate one element, then scale, rotate and offset copies into an
  asymmetric group; repeat at smaller scale around it (fractal), instead of scattering singles.
- Mistakes: "cool" props with no story job, unanchored alien spaces with no familiar reference,
  every surface ornamented, rust or grime with no cause (Kislitsin 2025).

## Example prop lists per room type (industrial/research setting; adapt to the game)
| Room | Fixtures | Clutter | Story hooks |
|---|---|---|---|
| Corridor | wall panels, lamps, pipes/trays, hose box, sign frame, vent grilles | cable ends, papers, trolley | evacuation arrows, dropped bag, wedged door |
| Lab | benches, fume hood, sink, shelving, sample fridge, glass cabinet | glassware, racks, binders, stools | experiment left running, broken glass trail |
| Office | desks, filing cabinets, whiteboard (no readable text), coat rack | folders, mugs, lamp, phone | packed box, open drawers, note spot |
| Plant room | pumps, valves, manifolds, gauges, control panel, grating | toolbox, rags, buckets, hoses | leak puddle, valve forced open |
| Server room | racks, cable trays, cooling units, raised floor | patch cords, spare drives | rack pulled out, cables cut |
| Storage | shelving, crates, pallet, cage | boxes, drums | toppled shelf (not cover unless approved) |
| Locker room | lockers, benches, hooks | coats, helmets, towels | lockers emptied in a hurry |

## Sources
- Smith, Worch "What Happened Here? Environmental Storytelling", GDC 2010 - https://www.gdcvault.com/play/1012647
- https://niemanstoryboard.org/2011/01/14/harvey-smith-on-environmental-storytelling-and-embedding-narrative/
- https://80.lv/articles/defining-environment-language-for-video-games/ (environment language, affordance)
- https://book.leveldesignbook.com/process/env-art (env art keeps gameplay functional; clustering)
- https://80.lv/articles/3d-environment-artist-on-what-makes-environments-believable/ (Kislitsin, 2025)
- https://www.slideshare.net/JoelBurgess/gdc2013-kit-buildingfinal (setting vs inhabitants, GDC 2013)
- https://book.leveldesignbook.com/process/env-art/storytelling (vital facts, dependency, act on facts)
- https://web.mit.edu/~21fms/People/henry3/games&narrative.html (Jenkins, embedded narrative)
- https://www.gamedeveloper.com/design/environmental-storytelling-creating-immersive-3d-worlds-using-lessons-learned-from-the-theme-park-industry (Carson 2000)
