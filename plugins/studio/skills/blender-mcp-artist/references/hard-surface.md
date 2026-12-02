# Hard-surface by script: bevels, weighted normals, booleans, trim UVs, FPS weapon topology
Read when: building weapons, gadgets, props or kit trims from a hard-surface/environment spec (not
organic SDF work), or authoring collision proxies.

## Choose the edge technique first
| Technique | Use for | Notes |
|---|---|---|
| Mid-poly: Bevel modifier + weighted normals, no bake | weapons, gadgets, props, kit trims | deterministic, parametric, cheap textures (tiling/trim + masks) |
| Support loops + Subdivision → high-poly, bake to low | hero curved forms when the brief asks for a bake | slower; bake rules in texturing-baking.md |
| Trim-sheet bevel strips (fake bevel in the normal map) | flat kit panels, long frames | silhouettes still need real bevels |
Default for a scripted pipeline: mid-poly. Bevels are generator parameters (width, segments), never hand edits.

## Bevel + weighted normals (Blender 5.x; verify option names in the manual for your version)
- Bevel modifier: Limit Method Angle (~30°) or Weight (bevel weights set by script on chosen edges);
  width by part size (starting point: 1-2 mm small parts, 3-5 mm housings, 10-20 mm kit trims);
  segments 1-2 at game scale (3 only on hero edges facing the camera); Clamp Overlap on; Harden Normals on.
- Then Weighted Normal modifier: Face Influence (uses bevel face strength), Keep Sharp on; order
  Bevel → Weighted Normal. Since 4.1 Auto Smooth is gone; custom normals work without it.
- Export keeps custom normals (`mesh_smooth_type="OFF"`); Unity must import normals (Normals: Import,
  technical-artist's postprocessor) with MikkTSpace tangents. Check large flat faces in a Unity capture.

## Booleans by script
- `ob.modifiers.new(name, type="BOOLEAN")`, operation DIFFERENCE/UNION/INTERSECT; solver Exact
  (robust, slow; Hole Tolerant only for non-manifold input) or Manifold (fast, newer; fails on
  non-manifold input). Read the solver enum from RNA, never hardcode identifiers.
- Cutters: generated primitives `CUT_<part>_NN`, hidden, deleted after apply; operands manifold, no
  coplanar faces (offset cutters 0.1 mm past the surface).
- After apply: merge by distance (0.01 mm), dissolve degenerate, limited dissolve on flats,
  triangulate n-gons > 4, then bevel. Booleans before bevel, never after.
- Cleanup check after apply (print each): non-manifold edges 0, faces < 1e-8 m² 0, vertices with
  > 8 edges on curved faces (fan poles that shade badly) listed, n-gons on curved faces 0 (n-gons on
  truly flat faces are fine until the final triangulate).
- Curved surface cut by a boolean: add a support ring on the curve around the cut (or retopologise the
  area) so weighted normals do not smear the cut; Blender Studio's guide calls for retopology after
  booleans when curvature breaks.
- Many cutters: put them in a `Cutters` collection (display WIRE, `hide_render=True`) and use one
  Boolean with `operand_type="COLLECTION"`. FLOAT solver (legacy fast) breaks on coplanar faces.
- Scripted stack: `apply_stack.py --preset midpoly --width <m> --cutters ...` builds Mirror →
  Booleans → Bevel (angle 30°, harden normals, clamp) → Weighted Normal (face area, keep sharp,
  weight 50) live; `--apply --triangulate` only on the export copy (scripted-pipeline.md).

## Expert gates (scenario-labs, du Mont/Gambrell/Ryuu, verified on 5.2.1)
- Stack order: design bevel (weight-limited, 8-12 segments, before cuts) → booleans → micro bevel
  (angle 30°, Harden Normals, Miter Outer Arc) → Weighted Normal last; a late Mirror above WN. Pinned
  modifiers keep their order and new ones land above them: pin bottom-up; `modifiers.move()`
  silently refuses moves across pinned ones (api-changes-5x in `studio:blender-mcp`).
- Clamp Overlap limits the bevel over the WHOLE object: a slot 0.7° off a facet edge wiped a 3 mm
  bevel elsewhere. Every wall, step, groove and rounding facet must be wider than 2x the micro bevel
  width (1 mm floors, 1.5 mm walls and 30° facets all clamped). Probe: measured displacement over
  10 % of the bevel width = clamping; find the cut that causes it.
- Cutter placement: clearly away from target edges or exactly on them, never "near"; round cutters
  offset by half a segment against a target with the same segment count (same phase gave 10
  non-manifold edges and streaks); cutter corner rounding >= 4 segments per 90°; cutters smooth-shaded.
- Solver: EXACT by default; MANIFOLD only with manifold operands (an open cutter made Manifold skip
  the cut silently, Exact left 19 non-manifold edges); FLOAT only to diagnose (16 non-manifold edges
  on a coplanar cutter). Exact misbehaving = the operand is broken; repair it.
- If Harden Normals/Weighted Normal change nothing, the face is not flat: flatten it (planarity
  tolerance 1e-4 x size). Smear = corner normal leaning > 3° on a flat face.
- Pick the school per part: planar machined parts → n-gons + booleans + bevel + custom normals (~4x
  faster, stays editable); continuous curvature or a bake/sculpt high → quad cage + subdivision with
  support loops, not creases (36,800 vs 3,600 tris at equal quality for creased primary edges).
- Micro width default when unknown: ~0.5 % of the largest dimension (du Mont: ~3 mm body, 1 mm
  small parts, 0.1 mm collar). Game mid-poly: 1-2 segments; glTF kept the custom normals 100 %.
- EXACT copies the target's vertex-group weights onto cutter-made vertices: a vertex group cannot
  keep Data Transfer off cut walls. The game copy shares the cutters: keep it in place or collapse
  the stack before moving it.
- Judge in a shiny matcap and close up on every cut; whole-object sheets hide smears and shrunken
  bevels.

## Topology numbers (mid-poly)
- Cylinder sides by on-screen size: bolts 6-8, handles 12-16, barrels 24-32, hero close-up 48+; use
  multiples of 4/8 so booleans and mirrors meet existing loops.
- Poles (5+ edges) on flat areas, never on a curvature peak or bevel; n-gons only on flat,
  non-deforming faces until the export triangulate.
- Mirror: model x >= 0, `use_clip=True`, `use_mirror_merge=True`.
- Triangulate (BEAUTY, `keep_custom_normals=True`) identically for bake and export meshes.
- Edge data from Python (4.0+ attribute names): `bevel_weight_edge` (FLOAT, EDGE), `sharp_edge`
  (BOOLEAN, EDGE), `crease_edge`; seams stay `me.edges[i].use_seam`. Sharp by angle in bmesh:
  `e.calc_face_angle(0) > math.radians(30)`. No creases on engine assets (Subdivision only).
- 5.3: LoopTools is built in (`mesh.relax_edge_loops`, `space_edge_loops_evenly`);
  `mesh.primitive_quad_sphere_add(segments=4)` gives an all-quad sphere (no pinched poles) (verify per version).

## Generator-built parts traced from line-art (pack lessons, weapon rounds 2026-11)
- Trace edges at the centre of the reference's black outline, row by row (luma map), then cross-check
  mask IoU; a threshold mask counts the halo (thin parts 2-4 px fat). Recesses: one step per value
  band of a luma profile across them, not one groove at the darkest rows (G-216).
- Curved bands (round-overs, fillets) = strip grids, rows at equal turns of the profile; a feature
  line turning across the grid = a ring between two stations with rows running through, corner
  diagonal written by hand; free triangulation only on true planes (G-218).
- Cap long lofts (rounded-rect, rippled drape) with a quad strip or by bridging rim vertices; a
  centre fan needs corner chords sized so every fan angle clears the sliver limit (G-402).
- Sliver gate by script on the whole mesh, hidden caps included: needle faces and edges folded > 30°
  listed (the n-gon gate passes them). Plane cuts cut every face they cross; rounding width constant
  around a corner fillet and below its radius; narrow strips end in one point or a full cell (G-217).
- Part junctions: end one solid at the other's seam plane or sink it by a depth computed against the
  parent contour, re-checked after each contour edit; no stubs, floating tabs, coplanar overlaps or
  shallow visible interpenetration (BVH triangle-overlap test). Deep hidden overlap of separate rigid
  parts stays fine (retopology-lod.md) (G-219).

## Collision proxies (`UCX_<mesh>_NN`)
| Asset | Proxy |
|---|---|
| Crate, wall, door | 1 box (door: thin box) |
| Chair, table | top/seat box + leg boxes or capsules |
| Stairs | ramp box, or one box per step if feet must catch |
| Pole, character | capsule |
| Vehicle, complex prop | 3-8 convex pieces |
- Each piece convex, closed, scale applied, origin = render mesh origin; slightly inset where
  players snag (project rule). Keep proxies in their own collection, hidden in renders (G-129).
- Unity: prefer engine primitive colliders; a convex MeshCollider (needed on dynamic rigidbodies) is
  limited to 255 triangles. Unity has no built-in UCX import: the project's importer postprocessor
  (technical-artist) maps `UCX_` meshes to colliders - confirm it exists before relying on it.
- Never ship the render LOD0 as the physics mesh for anything that moves.

## Mid-poly checklist (no bake)
- Apply scale before bevel: width is measured in object space, unapplied scale gives uneven bevels.
- Every edge > ~30° gets a bevel or a hard edge; no 90° corner left smooth-shaded (gradients).
- Bevel width consistent per part class (spec table); segments 1-2 so tris go to the silhouette.
- Weighted Normal last in the stack; check flats in `look` at a grazing light - no dark gradients.
- Detail too small for geometry (< ~2 px at gameplay distance) → trim/decal/normal detail, not bevels.

## Trim-sheet UVs by script
- Strip table from the environment/hard-surface spec: name, V range (px of the sheet), metres at the
  target density.
- Per face group: unwrap straight along its long axis, scale U by world length × density (U may exceed
  0-1 and tile), fit V exactly into the strip minus 4 px padding each side; snap island edges to the
  strip bounds.
- Mixed slots: structure faces keep world-planar projection, trim faces get strips; report measured
  px/m per strip.

## FPS weapon topology and texel
- Silhouette first: cylinders seen up close 16-24 sides (barrel, scope tube), hidden ones 8-12; no
  long thin triangles across large flats; weighted normals keep flats flat.
- Spend tris and texels on what the camera sees (top, right side, sight, ejection port, mag well);
  cut never-seen faces.
- Moving parts are separate objects with origins on the spec pivots; no shared vertices between parts
  that move apart.
- Texel density from the spec's on-screen calc (often ~2,000 px/m at 1080p for a rifle viewmodel - an
  exception to prop caps, signed by art-director + technical-artist); no mirrored UVs on
  camera-facing surfaces; seams underneath. World-model LOD keeps the same sockets.
- Report: tris per part and total, slots, px/m per part, socket positions vs spec (mm), bevel widths.

## Beginner mistakes
- Boolean on unapplied scale or with coplanar cutter faces → slivers and holes.
- Bevel after Weighted Normal, or Harden Normals off → flats shade curved.
- Mirror modifier without Clipping/Merge → open seam on the symmetry plane (check boundary edges).
- Subdivision on a low with no support loops → rounded "soap" forms; mid-poly needs no Subdivision.
- Long thin triangles across a curved panel → shading streaks; add loops or re-triangulate.
- Shared vertices between parts that move apart (spec moving parts) → stretched faces when animated.
- Blobby or flipped bevel → unapplied/non-uniform scale or overlapping geometry; turn on clamp.
- Boolean returns nothing/garbage → cutter not closed or normals inverted (Exact copes, Manifold fails).
- Weighted Normal has no effect → faces flat-shaded, or an earlier modifier dropped custom normals.

## Sources
- https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/bevel.html (Limit Method, Harden Normals)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/normals/weighted_normal.html (Face Influence, Keep Sharp)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/booleans.html (Exact, Manifold, Hole Tolerant)
- https://gdcvault.com/play/1022323/The-Ultimate-Trim-Texturing-Techniques (trim layout, fake bevels)
- https://80.lv/articles/001agt-weapon-production-building-texturing-lighting/ (weapon production)
- https://polycount.com/discussion/comment/2317510 (mid-poly weighted normals practice)
- https://studio.blender.org/tools/artist-guide/asset-creation/modeling (blocking modifiers, retopology after booleans, delivery checklist)
- https://github.com/EL4CTEO/blender-skills (MIT; apply_stack.py, cylinder segments, edge attributes, gotchas)
- https://github.com/arjun988/blender-skills (MIT; collider recipes)
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-hard-surface: stack order, clamp and cutter rules, solver tests on 5.2.1)
- https://docs.unity3d.com/Manual/class-MeshCollider.html (convex mesh collider 255-triangle limit)
- Pack lessons G-216 to G-219 (`lessons/blender-mcp-artist.md`)
