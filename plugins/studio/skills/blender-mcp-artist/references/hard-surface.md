# Hard-surface by script: bevels, weighted normals, booleans, trim UVs, FPS weapon topology
Read when: building weapons, gadgets, props or kit trims from a hard-surface/environment spec (not
organic SDF work).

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

## Sources
- https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/bevel.html (Limit Method, Harden Normals)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/normals/weighted_normal.html (Face Influence, Keep Sharp)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/booleans.html (Exact, Manifold, Hole Tolerant)
- https://gdcvault.com/play/1022323/The-Ultimate-Trim-Texturing-Techniques (trim layout, fake bevels)
- https://80.lv/articles/001agt-weapon-production-building-texturing-lighting/ (weapon production)
- https://polycount.com/discussion/comment/2317510 (mid-poly weighted normals practice)
- https://studio.blender.org/tools/artist-guide/asset-creation/modeling (blocking modifiers, retopology after booleans, delivery checklist)
