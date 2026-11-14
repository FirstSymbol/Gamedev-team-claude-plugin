# UV: seams, unwrap by script, texel density, packing, UV2
Read when: before unwrapping, packing, changing texel density, or deciding on lightmap UVs.

## Rules for Unity targets
- UV0 = textures. Unity reads UV0 (`uv`), UV1 (`uv2`, lightmaps), up to 8 channels.
- No UDIM: Unity samples one 0-1 texture per material; UDIM tiles need custom shaders. Use more
  material slots (within budget) or a larger atlas.
- Seams on hard edges and hidden areas (under, behind, inside folds); mirror/overlap only for symmetric
  non-unique detail, never with baked AO/lighting.
- Texel density from the budget (environment ~512 px/m: UV 1 = 4 m on 2048²), stretch <= 10 %;
  unique creature textures per brief. Report measured px/m, not intended.
- Padding: >= 8 px at 1024², >= 16 px at 2048² (mip bleeding); bake margin the same or larger.

## Unwrap by script (data API first, ops need context)
```python
import bpy
ob = bpy.data.objects["<ASSET>_LOD0"]
uv = ob.data.uv_layers.get("UVMap") or ob.data.uv_layers.new(name="UVMap")
with bpy.context.temp_override(active_object=ob, object=ob, selected_objects=[ob], selected_editable_objects=[ob]):
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004)   # radians: float, default 1.15192 (66°), max π/2
    bpy.ops.uv.pack_islands(margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")
uv = ob.data.uv_layers["UVMap"]   # re-fetch after the edit-mode round trip before foreach_get/set
print(len(ob.data.uv_layers), "uv layers")
```
- Read operator properties first: `bpy.ops.uv.smart_project.get_rna_type().properties.keys()` -
  signatures change across 4.x/5.x (pack options, angle units).
- A stale `uv_layers[...]` reference after an edit-mode round trip silently drops writes: re-fetch.
- Mark seams by script (`edge.use_seam = True` by angle/material boundary), then
  `bpy.ops.uv.unwrap(method="ANGLE_BASED"|"CONFORMAL"|"MINIMUM_STRETCH")` (default CONFORMAL; Blender
  API bpy.ops.uv, current).
- Organic SDF meshes: unwrap a Laplacian-smoothed copy with the same topology and copy UVs back
  (~3x fewer islands; a noisy decimated mesh gave ~1,500 islands, most of 1-2 faces). Report count.
- LODs: unwrap LOD0, decimate copies after (shared UV/textures); re-check stretch.

## Measure (print, don't guess)
- Islands: union-find on UV-connected loops; report count and smallest area.
- Texel density: 3D area vs UV area × texture px² → px/m per island; flag islands off by > 15 %.
- Overlaps: rasterize UV triangles at 256² and count pixels with > 1 owner (except intended mirrors).
- Out-of-bounds: any UV outside 0-1 is an error for unique (baked) textures.

## Texel density math
- Density: `px/m = tex_px * sqrt(A_uv / A_3d)` (A_uv in 0-1 units², A_3d in m², per island or
  whole mesh). Example: a 4 m × 4 m wall filling 0-1 on 2048² → 2048 / 4 = 512 px/m.
- Tiling repeats: `repeats = metres * px/m / tex_px` (2 m wall, 1024 px/m, 512² tile → 4 repeats).
- Density the camera needs: on-screen px per metre = `H / (2 * d * tan(vFOV / 2))` (H = screen height px,
  d = distance m). 1080p, 60° vertical FOV: d = 2 m → ~468 px/m; d = 0.5 m → ~1,870 px/m. Matches
  the ~512 px/m environment and ~2,000 px/m viewmodel defaults (modeling.md); more texels than the
  closest common view needs only costs memory (mips hide them).
- Keep density within ±15 % across an asset set that sits side by side; deviations (hero face, gun
  sight) are listed in the handoff.

## Straight islands (hard surface, trims, kits)
- Quad strips: unwrap one quad, then Follow Active Quads (`bpy.ops.uv.follow_active_quads(mode=
  "LENGTH_AVERAGE")`, modes EVEN/LENGTH/LENGTH_AVERAGE) for straight, pixel-aligned islands; align islands to U or V so tiling detail and mip
  filtering stay clean.
- Trim strips: fit V to the strip exactly, U by world length × density (hard-surface.md).

## Beginner mistakes
- Hard edge without a UV seam → bake smear across the edge; every hard edge is a seam.
- Extra seams on smooth areas → more GPU vertices (each seam splits vertices) and visible bake seams.
- Islands scaled by eye → mixed blurry/sharp neighbours; measure px/m per island.
- Padding below 8 px at 1024² → mip bleeding at distance.
- UV0 overlaps kept from a mirror on a baked-AO asset → wrong AO on one side.

## UV2 / lightmaps
- Only static, lightmapped environment needs UV2. Creatures and dynamic props use light probes: no UV2.
  Default for environment: Unity "Generate Lightmap UVs" on import (technical-artist decides).
- Author UV2 in Blender only on request: non-overlapping, all islands in 0-1, uniform scale, margin
  for the lightmap resolution, second layer named e.g. `UVMap_Lightmap` (exports as UV1).

## Sources
- https://docs.blender.org/manual/en/latest/modeling/meshes/editing/uv.html (Smart UV Project, Pack Islands)
- https://docs.blender.org/api/current/bpy.ops.uv.html (operator signatures; verify per version)
- https://docs.unity3d.com/Manual/LightingGiUvs-GeneratingLightmappingUVs.html (Generate Lightmap UVs)
- https://docs.unity3d.com/ScriptReference/Mesh-uv2.html (UV channels)
- https://marmoset.co/posts/toolbag-baking-tutorial/ (hard edges on UV seams)
- https://docs.unity3d.com/Manual/ModelingOptimizedCharacters.html (vertex splits at UV/normal seams)
