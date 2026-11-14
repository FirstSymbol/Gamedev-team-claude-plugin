# Modeling for games: technique, topology, LOD, budgets
Read when: starting or restructuring an asset, or when two review rounds did not improve the form.

## Pick the technique by form
| Form | Technique | Library building blocks |
|---|---|---|
| Architecture, kit modules, props with flat faces | box/extrude builders, axis-aligned, sockets/markers, UCX boxes; bevel + weighted normals (hard-surface.md) | kit/module/geometry helpers |
| Organic masses, fungus, cloth bodies, creatures | analytic SDF primitives + polynomial smooth-min → voxel grid → naive Surface Nets → cleanup → decimate | sdf/creature/growth helpers |
| Thin cloth, flaps, sleeves | closed "thick sheet" (>= ~3.4 cm thick, 2 fold harmonics, noisy edge) | sdf helpers |
| Roots, hyphae, cables, rods | curve path + tube sweep (too thin for voxels) | growth/tube helpers |
| Concept-matching hero shapes | image-to-3D generation as a base, then cleanup (iteration-pitfalls.md) | only with the human's go (paid) |
Production evidence: faceted lofts for organic cloth hit a ceiling (5 review rounds, still "block-out");
the SDF approach produced continuous organic forms. Switch technique at round 2, not after 5.

## SDF pipeline numbers that worked (one production creature, 14 iterations)
- smooth-min `k` 0.04-0.07 for plates/cords; up to 0.2 only for big masses; large k = "pudding".
- Voxel 0.04 m body, 0.02 m small nodes, 0.006 m tiny minions; features < 1.5 voxels go non-manifold.
- Cleanup: 2 Laplacian iterations + 2 Newton steps to the iso-surface; fix manifold (drop faces on
  edges with > 2 faces, islands < 24 faces, negative-volume cavities); close pin-holes by shortest
  boundary cycles fanned around a surface-projected centre (open edges 620 → 0); then decimate
  (collapse) to budget; prune tiny triangle islands after. Log open edges per stage.
- Floor contact: clipping `max(d, -z)` leaves a ring of holes; sink-and-flatten works for small parts only.
- Asymmetry: move mass-carrying primitives (centre of mass), never cut with clip walls.
- Reading traps: centred column + ball = finger/pot; radial symmetric tiers = pagoda; paired bright
  patches on a chest = face.
- Smooth-min reference: Inigo Quilez (polynomial smin); Surface Nets on GPU/CPU: arXiv 2204.06396.

## Topology for games
- Export mesh: tris/quads only (no n-gons > 4), manifold where closed, outward normals, applied
  transforms (scale 1, rotation 0), no unapplied modifiers unless the preset applies them.
- Deforming parts (from the design spec): 2-3 edge loops around each bending joint, following the bend
  axis. Decimation keeps silhouette, not loops: for rigged organic meshes use voxel remesh + targeted
  loop cuts or a retopo proxy, then bake detail.
- Hard edges = UV seams (same split in both). With `mesh_smooth_type="OFF"` normals export as-is, so
  set custom/weighted normals in Blender before export.
- Silhouette carries readability; interior detail goes to normal/AO maps, not geometry.
- Reproducibility: sort bmesh elements by geometry before export (G-128).

## LOD
- Names `<mesh>_LOD0/1/2` (Unity builds a LOD Group from them). Defaults: LOD1 <= 45 % of LOD0,
  LOD2 <= 20 %; small kit pieces under ~8k tris often need no LOD (technical-artist decides; Unity 6.2+
  Mesh LOD can auto-generate).
- LODs share UV0 and textures: decimate copies of LOD0 after UV; check UV stretch did not jump.
- Rigged meshes: every LOD keeps the same vertex groups/armature; decimate before skinning or transfer
  weights after (Data Transfer: nearest face interpolated).
- Validate LOD bounds unchanged; `look` at each LOD at its switch distance.

## Budgets (numbers come from technical-artist's tech-art-budget.md and the brief)
- Example ranges seen in a PC/console first-person project: corridor <= 1500 tris per 4 m cell;
  rooms <= 1200 per cell; halls <= 1000 per cell; <= 2 material slots per kit module; hero creature
  LOD0 <= 12k tris. Treat as defaults to question, never as the budget.
- Texel density: environment ~512 px/m (2048² covers 4 m); close props up to ~1024 px/m; FPS weapons
  higher by on-screen calc (signed by art-director + technical-artist).
- Over budget → cut in this order: hidden faces, interior loops, small details into the normal map, LOD bias.

## Sources
- https://iquilezles.org/articles/smin/ (polynomial smooth minimum)
- https://arxiv.org/abs/2204.06396 (Surface Nets meshing)
- https://arxiv.org/abs/2306.09310 (Infinigen: procedural natural assets)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/decimate.html
- https://docs.blender.org/manual/en/latest/modeling/modifiers/edit/data_transfer.html
- https://docs.unity3d.com/Manual/LevelOfDetail.html (LOD Group naming; verify Mesh LOD page for 6.2+)
