# Worldbuilding consistency, wear logic, scale and kit grids
Read when: writing spec §2 (identity) and §4 (surfaces/wear), proposing kit grid or prop sizes, or
checking a room for scale and weathering errors. Lore facts → narrative-designer; layout metrics
→ `studio:level-designer` (layout-and-flow, Metrics); kit contract → art-director.

## Consistency questions (answer in spec §2 before choosing props)
- Who built it, when, for whom, on what budget; what tech level and materials were available.
- Function justifies form: how did each big element get here, how is it maintained, where do its
  power, cables, access and doors go (Kislitsin, 80.lv 2025).
- What happened since: in use / neglected / abandoned / damaged; how long ago (sets wear age).
- Who uses it now (inhabitants differ from the setting): separate the setting from inhabitants and
  gameplay so one kit serves several stories (Burgess, GDC 2013).
- Props are placed by use, not by grid: a pulled-out chair, a scuff trail between desk and door;
  objects on display with no use read as a museum (Kislitsin).
- Keep a world sheet per zone family: materials, construction method, signage language/style,
  colour coding, era markers, maintenance level; every room spec cites it.

## Wear and weathering logic (cause → where → how to build)
| Agent | Where it shows | Build with |
|---|---|---|
| Water runoff | from top edges, sills and fixings downward; pools at low points | B wet mask, streak decals, puddle props |
| Rust | below bolts, joints, cut edges; streaks follow gravity | decal/vertex mask under fixings, not mid-panel |
| Dust, grime | horizontal surfaces, ledges, corners, tops of fixtures; not on vertical walls | G cavity/dust mask, AO-driven |
| Moss, algae | damp, shaded, low, where water collects | vertex mask + small cards near drains |
| Foot traffic | floor lanes, door thresholds, stair nosings, in front of terminals | polished/darker lanes, scuff decals |
| Hand contact | handles, rails, switches, buttons at 0.9-1.2 m (heuristic) | polish/dark grime at touch height |
| Carts, impacts | wall bases and corners 0.1-0.4 m, door frames, pillar edges | edge chips, kick plates, corner guards |
| Sun, UV | exposed faces: faded paint, bleached fabric; shaded faces keep colour | albedo variant, not decal spam |
| Heat, soot | above stoves, vents, exhausts, burnt-out lamps | gradient decal upward from source |
| Age, settlement | cracks from window/door corners, sagging, patched repairs | crack decals at stress points, newer patch material |
| Vegetation | cracks, joints, gutters, toward light and water | dressing cards along seams |
- Dirt and rust are results of events, not decoration; a rust patch mid-wall "because it looked
  empty" breaks the logic (Kislitsin). Edge wear sits on convex edges that are handled or hit.
- Each room: ≥ 3 wear types (spec rule), each traceable to a cause in the table and to the age in §2.
- Time consistency: wear age matches the story ("evacuated last week" = no moss, no collapsed ceiling).
- Gradient, not uniform: wear peaks at its cause and fades (e.g. 2-3 m around a leak), so it also
  leads the eye.
- Check: does every streak follow gravity and water flow; is every scuff where something touches.

## Scale metrics (game vs real; Level Design Book)
| Item | Unity (m) | Unreal (cm) | Source engine (in) | US real life (in) |
|---|---|---|---|---|
| Player box W × H | 1.0 × 1.8-2.0 | 60 × 176 | 32 × 72 | 20 × 69 |
| Eye height | 1.5-1.7 | 152 | 64 | 66 |
| Interior wall D × H | 0.1 × 3.0 | 20 × 300 | 16 × 128 | 6 × 96 |
| Min hallway width | 2.0 | 150 | 64 | 48 |
| Door W × H | 1.25 × 2.5 | 110 × 220 | 56 × 112 | 36 × 80 |
| Step H × D | 0.1 × 0.15 | 15 × 25 | 8 × 12 | 7 × 11 |
- Game spaces are scaled up for the camera and controller: hallways ≥ 2× player width still feel
  narrow; doors narrower than their hallway (room for a frame); big spaces much smaller than real.
- Stairs: landing every 12-16 steps; slope 30-35°; longer runs read industrial or monumental.
- Consistency beats realism: lock camera height/FOV early; playtest the feel (LDB).
- Furniture and fixtures (real-world starting values; verify: against Neufert "Architects' Data" - paywalled, not checked): desk
  0.72-0.76 m, seat 0.43-0.48 m, kitchen counter 0.9 m, handrail 0.9-1.0 m, light switch
  ~1.1-1.2 m, door handle ~1.0 m. Scale props by the same factor as the game's doors, or not at all
  - never mix scaled doors with real-size furniture in one room.
- Scale cues next to large forms: doors, stairs, railings, ladders, chairs, signs; a 1.8 m scale
  dummy in every checker capture.

## Kit grid sizes
- The grid is the foundation of the kit; equilateral footprints are common (e.g. 512×512×512 units),
  others like 256×256×1024; sub-kits use the same grid or a multiple (256 matches 512, not 384);
  keep snap sizes large (Burgess, Skyrim, GDC 2013; 128 units ≈ 2 m there).
- Footprint = full bounds incl. negative space; pieces never leave it; it is not the walkable area.
- Pivot bottom-centre is most common; exceptions: platforms (bottom of platform), pipes (hinge),
  alcoves (edge) - this pack's kit contract may use a corner pivot (modular-kit); follow the contract.
- Grid conventions: Source-era power-of-two; Unity users often multiples of 1 and 10 (LDB); Unity
  blockout kits commonly 1/2/4 m (level-designer blockout-unity). Pick one and keep sub-kits on it.
- Stress-test a kit before production: loop-backs, gaps, patch pieces, stacking (leave a vertical
  gap for holes and triggers; floors/ceilings not coplanar with the full footprint), hall-room combos.
- Skyrim scale: 7 kits, 400+ cells, 2 kit artists; usage varied from ~200 (caves) to 2 (Ratway) -
  measure planned reuse before building a kit.

## Sources
- https://80.lv/articles/3d-environment-artist-on-what-makes-environments-believable/ (Kislitsin, 2025)
- https://www.slideshare.net/JoelBurgess/gdc2013-kit-buildingfinal (Burgess, GDC 2013)
- https://book.leveldesignbook.com/process/blockout/metrics (metrics tables, scale)
- https://80.lv/articles/realistic-vs-stylized-technique-overview/ (curvature dirt, read distance)
- Neufert, "Architects' Data", Wiley-Blackwell: 4th ed. 2012, 5th ed. 2019, 6th ed. 2023 (furniture heights; building codes vary by country)
