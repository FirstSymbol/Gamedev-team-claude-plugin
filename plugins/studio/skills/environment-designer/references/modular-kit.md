# Modular kit: contract, pieces, variants, trims and tiling
Read when: choosing modules/kit pieces for a room, proposing a new piece, planning trims/tiling, budgets.

## Kit contract (owned by art-director + technical-artist; read it, never change it silently)
Read the values from the kit brief and the pipeline constants (if code and brief differ, the code
wins - report the mismatch). Fields every spec must restate:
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

## Trims and tiling (decide with art-director + technical-artist)
- Structure: world-space/tiling projection in metres (seamless across modules and rotations).
- Trim sheet (e.g. 2048²): full-width horizontal strips tiling in U; strip heights map to metres at
  the texel rate (at 512 px/m: 64 px = 0.125 m, 128 px = 0.25 m, 256 px = 0.5 m). Propose a strip
  table: name, px, m, uses (skirting, door frame, panel seam, pipe, cable tray, floor plate, lamp housing).
- Bevel strips (Ultimate Trim) fake rounded edges on low-poly trims; modeled bevels win on silhouettes.
- Decals for stains/signage only if technical-artist confirms URP decal cost; otherwise vertex colour + props.

## Budgets (starting proposals; technical-artist signs)
- Tris per grid cell by space type (e.g. corridor ≤ 1,500, room ≤ 1,200, hall ≤ 1,000) with a
  per-module cap; collision hulls per module (e.g. corridor ≤ 16, room ≤ 40); ≤ 2 glass surfaces and
  ≤ 4 non-shadow lights per corridor module.
- Frame and texture memory caps per quality tier come from `.team/specs/art/tech-art-budget.md`;
  see `studio:unity-performance` for measurement.
- Dressing props: 1-3 prop atlases per family; propose instance caps per room (e.g. ≤ 40 props in an
  8×8 m room) as a deviation line until measured.

## Sources
- https://www.slideshare.net/JoelBurgess/gdc2013-kit-buildingfinal (Skyrim modular level design, GDC 2013)
- https://ianlondon.github.io/posts/modular-level-kit-geometry (kit geometry considerations)
- https://gdcvault.com/play/1022323/The-Ultimate-Trim-Texturing-Techniques (GDC 2015, trim layout)
- https://80.lv/articles/building-huge-open-worlds-modularity-kits-art-fatigue (repetition, art fatigue)
