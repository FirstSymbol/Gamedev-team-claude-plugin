# Modular kit: contract, pieces, variants, trims and tiling
Read when: choosing modules/kit pieces for a room, proposing a new piece, planning trims/tiling, budgets.

## Kit contract (read it, never change it silently)
art-director authors `.team/specs/art/kit-brief-<family>.md` (grid, pivots, sockets, trims, naming);
technical-artist signs budgets/texel and owns the pipeline constants and validators. Read the values
from both (if code and brief differ, the code wins - report the mismatch). Fields every spec must restate:
| Field | Example values (one modular kit) |
|---|---|
| Grid / floor height | cell 2 m; floor 4 m (double height 8 m); walls/slabs 0.2 m inside the footprint |
| Pivot | footprint corner (min X/Z) on the floor; footprint in +X/+Z; rotations 0/90/180/270 |
| Door sockets | small and large door classes with clear openings (e.g. 1.6×2.3 m, 3.6×3.8 m); ±1 mm |
| Markers | `MRK_<Type>_NN`: spawn, interaction slot, loot, note, light anchor, cover hint, audio emitter |
| Clearances | main corridor clear width/height, overhead pipes ≥ head clearance (e.g. 2.6 m), step ≤ 0.05 m |
| Player metrics | capsule radius/height, crouch height, low cover height (from level-designer) |
| Materials | ≤ 2 slots: tiling structure + trim sheet; vertex colours e.g. R wear, G cavity, B stain/wet, A emissive |
| Texel | e.g. 512 px/m ±15 % (2048² = 4 m); close props up to 1024 px/m |

## Kit families and pieces
- Families by room type (e.g. corridor: concrete + painted panel; lab: tile, stainless, glass;
  technical: pipes, grating, cable trays; hall: double height, catwalks). Each family = one material
  family + a short piece list (wall insets, pillars, door frames, ceiling fixtures, floor trims).
- Footprint discipline (Skyrim kit practice): every piece snaps to the grid footprint; off-grid
  "floating" pieces (pipes, debris, growth) only as dressing that hides seams and repetition.
- New module/piece only when used ≥ 3 times in planned areas; otherwise it is a dressing set on markers.
- Variants: same module + prop marker sets + wear/vertex-colour masks + light state (dead lamps,
  emergency light); no unique textures per module (VRAM, repo size).
- Joins: open faces on socket edges; continuous floor; no z-fighting at grid offsets and 90° rotations.
- Budget head-room on built modules goes to wear geometry and dressing sets, not new corridor variants.
- Footprint = full bounds incl. negative space; sub-kits on the same grid or a multiple; stress-test
  loop-backs, gaps, stacking and hall-room combos before production (Burgess, GDC 2013; details and
  grid conventions in worldbuilding-wear-scale).
- Name pieces by topology early (hall 1Way/2Way/3Way/4Way/DeadEnd, room Corner/Mid/Wall/WallDoor/
  ICorner) with a `01` variant suffix; renames later are expensive (same source).
- Kit fit for Unity URP (UV2, static flags, LOD, occluders per piece class) → urp-implementation-intent.
- Build order (Burgess 2013): grey "core" versions of the high-use pieces of every sub-kit first,
  stress-test them in non-ideal layouts, then polish; kit phases Concept ~1 wk → Proof 1-3 wk →
  Graybox 1-4 wk → Build-out → Polish, with level designers in the loop from the start.
- Usage is uneven (Skyrim: cave kit ~200 uses, ratway kit 2): rank pieces by planned uses and
  spend detail on the top of the list; a low-use family is a candidate for dressing on markers.
- Off-grid joins cannot snap: let modules intersect and cover the seam with a prop (LDB env-art).

## Trims and tiling (decide with art-director + technical-artist)
- Structure: world-space/tiling projection in metres (seamless across modules and rotations).
- Trim sheet (e.g. 2048²): full-width horizontal strips tiling in U; strip heights map to metres at
  the texel rate (at 512 px/m: 64 px = 0.125 m, 128 px = 0.25 m, 256 px = 0.5 m). Propose a strip
  table: name, px, m, uses (skirting, door frame, panel seam, pipe, cable tray, floor plate, lamp housing).
- Bevel strips (Ultimate Trim) fake rounded edges on low-poly trims; modeled bevels win on silhouettes.
- Decals for stains/signage only if technical-artist confirms URP decal cost; otherwise vertex colour + props.
- Trim rules (Frozenbyte wiki): every strip tiles in ≥ 1 direction; regions rectangular and
  separated; pseudo-decal strips use alpha test, never alpha blend (changes the whole sheet's
  rendering); unique non-tiling props get their own texture, not atlas space; set scale before
  texturing (rescaling later costs quality and perf).
- Tiling textures: no directional or large distinctive shapes (repeat shows); spread detail
  evenly; scale matches the massing (brick on a 2 cm wall is wrong); walls: detail at top and
  bottom edges, plain repeatable middle so heights can change (LDB "Texturing").
- Consistent texel density beats raw resolution: a sharp wall next to blurry plaster reads worse
  than both at medium (Teichmann, 80.lv pro panel 2016). Example density elsewhere: 200 px/m
  (Frozenbyte) vs the 512 px/m example above - the project contract decides.
- Trim sheets are not a shortcut; they can be harder to use than tiling + modelled bevels (LDB).

## Budgets (starting proposals; technical-artist signs)
- Tris per grid cell by space type (e.g. corridor ≤ 1,500, room ≤ 1,200, hall ≤ 1,000) with a
  per-module cap; collision hulls per module (e.g. corridor ≤ 16, room ≤ 40); ≤ 2 glass surfaces and
  ≤ 4 non-shadow lights per corridor module.
- Frame and texture memory caps per quality tier come from `.team/specs/art/tech-art-budget.md`;
  see `studio:unity-performance` for measurement.
- Dressing props: 1-3 prop atlases per family; propose instance caps per room (e.g. ≤ 40 props in an
  8×8 m room) as a deviation line until measured.
- Sanity scale for draw calls per frame (LDB "Optimization", approximate): old mobile/Quest 50-100,
  modern mobile 100-400, low-spec/VR desktop 500-1,000, PS4/XB1/Switch ~1,000, mid desktop ~2,000,
  PS5/Series X ~3,000. Profile, never guess; the tech-art budget file is the authority.
- Identical kit pieces instance well; opaque beats alpha; model a complex silhouette rather than
  alpha-mask it; avoid hand-placing every foliage clump (LDB "Optimization").

## Sources
- https://www.slideshare.net/JoelBurgess/gdc2013-kit-buildingfinal (Skyrim modular level design, GDC 2013)
- https://ianlondon.github.io/posts/modular-level-kit-geometry (kit geometry considerations)
- https://gdcvault.com/play/1022323/The-Ultimate-Trim-Texturing-Techniques (GDC 2015, trim layout)
- https://80.lv/articles/building-huge-open-worlds-modularity-kits-art-fatigue (repetition, art fatigue)
- https://wiki.frozenbyte.com/index.php/3D_Asset_Workflow:_Tile_Textures_and_Trimsheets (trim/tiling rules)
- https://book.leveldesignbook.com/process/env-art/texturing (tiling scale, wall edges, trim caveat)
- https://book.leveldesignbook.com/process/env-art/optimization (draw-call scale, instancing, alpha)
- https://80.lv/articles/professional-advice-improving-your-environment/ (texel consistency, 2016)
