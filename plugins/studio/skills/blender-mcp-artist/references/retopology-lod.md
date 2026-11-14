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

## Retopology rules (deforming meshes)
- Density follows silhouette and deformation, not surface detail: detail goes to the normal map.
- Joints: 3 loops per hinge (before/at/after the pivot, slightly wider on the outside of the bend);
  shoulders and hips get extra loops plus a twist region; follow the creature/character spec's ROM
  (`studio:creature-designer`, unity-rig-plan).
- Even quads where weights blend; triangles allowed in rigid, flat or hidden areas.
- Poles (5+ edges) away from bending areas; no long thin triangles across curved silhouettes.
- Faces, mouths and eyelids: loops around openings (concentric rings) if they animate.
- Separate rigid parts (armour plates, buckles) can stay separate, interpenetrating meshes: cheaper than
  merging, weight 100 % to one bone.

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

## Sources
- https://docs.blender.org/manual/en/latest/modeling/meshes/retopology.html (voxel/Quadriflow limits, retopology overlay, Poly Build; 5.3, 2026)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/decimate.html (Collapse, Un-Subdivide, Planar)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/deform/shrinkwrap.html
- https://docs.unity3d.com/Manual/ModelingOptimizedCharacters.html (vertex splits, one skinned mesh, 4 influences; redirects to docs.unity.com)
- https://gdcvault.com/play/1018085/LOD-Techniques-for-Boosting-Rendering (Simplygon, GDC 2013, free)
- https://studio.blender.org/tools/artist-guide/asset-creation/modeling (retopology after sculpt, even quads)
- https://docs.unity3d.com/6000.2/Documentation/Manual/lod/mesh-lod-introduction.html (Mesh LOD, Unity 6.2; generate-at-import page alongside)
