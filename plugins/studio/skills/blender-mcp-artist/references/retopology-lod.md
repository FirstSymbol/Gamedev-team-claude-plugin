# Retopology and LOD for games: from dense source to budgeted LOD chain
Read when: a source mesh is dense (sculpt, SDF, scan, AI, boolean mess), a mesh will be rigged, or
an LOD chain must be built or checked.

## Pick the reduction method
| Source → target | Method | Why |
|---|---|---|
| Static prop/rock/scan, no deformation | Decimate (Collapse) to budget, bake detail | silhouette kept, topology irrelevant |
| Flat hard-surface after booleans | Decimate Planar (Dissolve, angle ~1-5°) + triangulate | removes coplanar splits without moving shape |
| Subdivided/quad-based source | Decimate Un-Subdivide, then Collapse | keeps quad flow for LODs |
| Organic static mass, messy input | Voxel remesh → Collapse | watertight, uniform; voxel size >= half the smallest feature |
| Rigged/deforming character or creature | manual or scripted retopo (Shrinkwrap + loops); Quadriflow as a draft only | deformation needs loops at joints |
Blender manual (5.3): voxel remesh is "not suited for animated character topology"; Quadriflow gives
better quads but does not clean intersecting geometry; automatic remeshing usually does not give
deformation-friendly topology. Treat any auto result on a rigged mesh as a draft.

## Scripted reduction (`studio:blender-mcp` scripts)
| Call | Use | Notes |
|---|---|---|
| `loop_retopo.py --budget N --features f.json` (or `--auto-features front.png --dims dims.json`) | deforming heads/faces: concentric loops around eyes/mouth, poles outside zones, X-symmetric | measure feature centres from the front ortho view; radius ≈ 1.7× lid/lip outline; prefer `--auto-features`; open `--preview`; hand off only with `ac_pass: true` (≥ 2 loops/feature, 0 zone poles; `ac_fails` says what to change). Front-facing features only; ears/limb joints still by hand (bridge rings with polymodel) |
| `auto_retopo.py --method quadriflow --tris N` | static organics, scans, draft for rigged | voxel-remeshes first (manifold input), targets N/2 quads, loses UVs, shrinkwraps back; result `<src>_low` |
| `auto_retopo.py --method decimate --tris N` | background props, AI meshes, LODs | keeps UVs/shape, triangles |
| `auto_retopo.py --method planar` | boolean/CAD hard-surface | dissolves flats, keeps seam/sharp/material/UV borders |
| `make_lods.py --objects SM_X --ratios 0.45 0.2 --rename [--cleanup]` | LOD chain from LOD0 | default ratios 0.5/0.25/0.125 are not ours; `--cleanup` merges 0.1 mm, deletes loose/degenerate; evaluates modifiers first |
| `mesh_stats.py --budget pc` | tris, materials (≈ draw calls), texture VRAM, bones vs budget | script budgets are hints; tech-art-budget.md rules |
- Decimate Planar delimit `{"SEAM","SHARP","MATERIAL","UV"}` keeps the silhouette and UV borders.
- Join merges UV maps by NAME: rename UV maps identically before joining or UVs are lost.
- Weld modifier = non-destructive merge by distance; `mode="CONNECTED"` keeps separate parts apart.

## Retopology rules (deforming meshes)
- Density follows silhouette and deformation, not surface detail: detail goes to the normal map.
- Joints: 3 loops per hinge (before/at/after the pivot, slightly wider on the outside of the bend);
  shoulders and hips get extra loops plus a twist region; follow the creature/character spec's ROM
  (`studio:creature-designer`, unity-rig-plan).
- Even quads where weights blend; triangles allowed in rigid, flat or hidden areas.
- Poles (5+ edges) away from bending areas; no long thin triangles across curved silhouettes.
- Faces, mouths and eyelids: loops around openings (concentric rings, >= 3) if they animate; the
  nasolabial loop runs from the nose wing to the mouth corner; shoulders need extra loops for arm raise.
- Manual retopo setup: Shrinkwrap (PROJECT, target = sculpt) on the new mesh, snapping
  `FACE_PROJECT`, source in x-ray; even loops with built-in LoopTools (5.3: `mesh.relax_edge_loops`,
  `space_edge_loops_evenly`).
- Character tris (2026 guidance, verify against the budget): mobile 5-15k, PC/console third-person
  30-80k, hero/cinematic 100k+.
- Separate rigid parts (armour plates, buckles) can stay separate, interpenetrating meshes: cheaper than
  merging, weight 100 % to one bone.

## Expert retopo practice (scenario-labs, Kaspar/Dikko/SpeedChar, measured on a sculpted sheep)
- Map first, as data: write landmarks (coordinates), loop counts per feature, crease list (from
  expression shapes) and per-part density BEFORE any vertex; read the sculptor's face sets first.
- Loops are the budget: lids, lips, brows with upper count = lower count; eye ring ~24 (12/12),
  mouth ~30 (15/15) measured clean; 3 loops per joint; a crease = 1 loop on it + 2 hugging it.
  Limb start ring 8 verts (arms 8-12, legs 12-18).
- Poles valence 3 or 5 only where nothing moves; never on a crease loop, a shell rim or the face
  centre line. Each ring-count reduction costs ~4 poles: give counts as ranges, not exact targets.
  Studio meshes: 99.9 % quads, 0-4 valence-6+ poles (each justified), poles ~2 % head / ~5 % body.
- Loops close on themselves; a spiral around eyes or lips = rebuild.
- Process hygiene (G-429): every QuadriFlow/`loop_retopo` try is its own process under
  `run_in_blender.py --timeout 180` (kills the process tree; a good run ~40 s), one voxel per run, log to a file, absolute output paths; after 2 hangs on one
  High stop sweeping and report. Never scale a head x10 for QuadriFlow.
- Eye/feature rings (G-431): cap the ring count by the inner radius, close the centre with a quad
  patch (aspect <= 3); after any ring-layout change compare the feature's relief with the previous
  version (a fan or grid centre turned eyeballs into dimples).
- Never front-ray snap verts during relax or on overhangs (lids, brows, ears: the mesh folds); build
  concentric loops with poles, not a box lattice; force x = 0 on the midline set after every
  relax/shrinkwrap step before the mirror weld, or the seam opens (G-432).
- Judge the subdivided or final surface, not the cage: a snapped cage shrinks inside when subdivided
  (87 % of its surface inside the sculpt); Shrinkwrap offset fixes convex areas and worsens cavities.
  Fit target: mean error <= 0.3 % of size with 40-60 % of the surface inside. Never re-shrinkwrap
  after Multires Apply Base (volume lost again). Mean error flatters: a lumpy fit scored better
  than a clean hand cage; matcap review decides.
- Auto-remesh (QuadriFlow) fits static, scanned, background and bake-only assets; on deforming
  characters it gave no rings around eyes or mouth and tore a thin ear. Do not relax an auto-remesh
  (tips and ears shrink); relax hand-built layouts only. QuadriFlow `symmetry=False` unless the mesh
  is symmetric (> ~98 %).
- Build parts as islands, connect last by equal boundary counts (reduce the larger side first);
  grid fill on an odd loop returns FINISHED with 0 faces: count first.
- Game low: face ~3x body density; head 2,000-3,000 tris, both hands ~1,000, body 5,000-6,000
  (SpeedChar, third-person); low slightly proud of the high; triangulate twisted (non-planar) quads
  by hand so baker and engine agree (else lines in the normal map); cylinders >= 6 sides, 8 preferred.
- Do not use Mark Sharp/Seam as reminders (4.1+ shading honours `sharp_edge`); use a custom
  attribute.

## Scripted retopo pass (draft → snapped low)
1. Draft: Quadriflow (`bpy.ops.object.quadriflow_remesh`, read its props first) on a copy, or a
   hand/library cage mesh in the spec proportions.
2. Shrinkwrap modifier on the low (target = high, wrap method Nearest Surface Point or Project, small
   offset 0.5-1 mm), apply.
3. Relax: 1-2 Laplacian/smooth iterations with the boundary/silhouette pinned, re-shrinkwrap.
4. Measure: max distance low → high (BVHTree, mathutils) - this also sets the bake cage (texturing-baking.md).
5. Retopo overlay + `look` at the joints; then UV (uv.md) before any LOD copy.

## LOD chain
- Build LODs from the finished, UV'd LOD0 copies so UVs, materials and sockets stay shared.
- Ratios (pack default, modeling.md): LOD1 <= 45 %, LOD2 <= 20 % of LOD0; each step about half the
  previous. Small kit props under ~8k tris may need none (technical-artist decides).
- Keep per LOD: silhouette (black-fill compare at the switch distance), material slot count (fewer is
  better: drop a slot on far LODs only if technical-artist agrees), same bounds, same pivot.
- Remove first: interior loops, small bevels (bevel segments drop to 0-1), hidden faces, tiny parts
  (screws, cables < ~2 px at the switch distance).
- Rigged LODs: same armature and vertex groups; decimate before skinning or transfer weights after
  (Data Transfer, nearest face interpolated); re-limit to 4 influences on each LOD.
- LOD pop: LOD-switch distances and fade are Unity side (technical-artist): give the screen-height
  each LOD was checked at. Simplygon's GDC talk frames LODs as cutting triangles, draw calls, skinning
  and material cost together, not tris alone (GDC 2013).
- Unity 6.2+ can generate Mesh LODs at import (Model Inspector "Generate mesh LODs",
  `ModelImporter.generateMeshLods`; levels live in the mesh index buffer; triangles only; slower import;
  not with a LOD Group; skinned meshes deform at LOD0). Check the project's importer setting; if on,
  deliver LOD0 only and say so in the handoff.

## Count what Unity counts
- Unity's vertex count is higher than Blender's: a vertex splits wherever normals, UVs or colours
  differ (Unity Manual, modeling optimized characters). Hard edges, UV seams and vertex-colour seams
  all add vertices.
- Typical ratio GPU/Blender vertices 1.5-3x; skip unused vertex colours and UV sets (each adds splits).
- Report both: tris and "GPU vertices" = unique (position, normal, UV0, colour) tuples per loop
  (numpy `np.unique` on stacked loop data, bpy-performance in `studio:blender-mcp`).
- One SkinnedMeshRenderer per character: two skinned meshes can roughly double rendering cost
  (Unity Manual). Merge body parts unless the spec needs swaps.

## Beginner mistakes
- Decimating a rigged mesh after skinning without re-transferring weights → torn LODs.
- Collapse decimation moves vertices along UV seams → stretch and seam gaps; measure stretch after
  each LOD, not only on LOD0.
- LODs made from the high poly instead of LOD0 → different UVs, textures do not match.
- Auto-remesh as final topology for a character → joints crease and collapse in poses.
- Counting Blender vertices against the budget → Unity counts more.
- Two parts mating at a loop (sleeve and arm, glove edge and finger) thinned separately → turned faces at the
  opening on lower LODs. Build the inner ring of each LOD from the finished outer ring of that LOD.
- Lower LODs approved without the baked maps → parts lifted or dropped there expose texels baked dark under
  other parts. Render every LOD with the final maps.
- Welded part shades crumpled or leaves light "ears" in the normal map → find valence-2 doublets and
  compressed edge clusters first (a cage fold the subdiv High inherits; map blur only hides it), join
  them, subdivide the part plus 1 body ring, pair the pentagon ring into quads (nested again for a
  dense core), re-project on the High; take the midline set and mirror map before projecting (G-437).
- Never test BMVert/BMFace wrappers in a set built before `bmesh.ops.subdivide_edges`; match by exact
  coordinate (G-443).

## Sources
- https://docs.blender.org/manual/en/latest/modeling/meshes/retopology.html (voxel/Quadriflow limits, retopology overlay, Poly Build; 5.3, 2026)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/decimate.html (Collapse, Un-Subdivide, Planar)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/deform/shrinkwrap.html
- https://docs.unity3d.com/Manual/ModelingOptimizedCharacters.html (vertex splits, one skinned mesh, 4 influences; redirects to docs.unity.com)
- https://gdcvault.com/play/1018085/LOD-Techniques-for-Boosting-Rendering (Simplygon, GDC 2013, free)
- https://studio.blender.org/tools/artist-guide/asset-creation/modeling (retopology after sculpt, even quads)
- https://docs.unity3d.com/6000.2/Documentation/Manual/lod/mesh-lod-introduction.html (Mesh LOD, Unity 6.2; generate-at-import page alongside)
- https://github.com/EL4CTEO/blender-skills (MIT; auto_retopo.py, make_lods.py, mesh_stats.py, edge-flow and budget guidance)
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-retopology: loop budgets, pole rules, subdivided-fit gates, sheep measurements)
