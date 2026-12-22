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
- A stale `uv_layers[...]` reference after an edit-mode round trip silently drops writes: re-fetch (G-155).
- Joined or API-built meshes in Blender 5 can name the layer `Float2`, not `UVMap`: rename or assert the
  layer name before a material samples a named UV map (G-155, G-401).
- `smart_project` under `temp_override` without a real edit-mode selection can silently leave every face
  on the unit square (bake comes out smeared): after any unwrap assert the summed UV area is < 1 and
  islands > 1 before baking.
- Mark seams by script (`edge.use_seam = True` by angle/material boundary), then
  `bpy.ops.uv.unwrap(method="ANGLE_BASED"|"CONFORMAL"|"MINIMUM_STRETCH")` (default CONFORMAL; Blender
  API bpy.ops.uv, current).
- Organic SDF meshes: unwrap a Laplacian-smoothed copy with the same topology and copy UVs back
  (~3x fewer islands; a noisy decimated mesh gave ~1,500 islands, most of 1-2 faces). Report count.
- LODs: unwrap LOD0, decimate copies after (shared UV/textures); re-check stretch.

## Scripted route (`studio:blender-mcp` scripts)
- `uv_pack.py --method seams --seams-from-sharp 60 --res 2048 --margin-px 16`: marks every edge
  > 60° as seam (hard edge = seam), Angle Based unwrap, pack with pixel margin. `--method
  min_stretch` (SLIM, 4.3+) for organics, `smart --angle 66` for quick hard-surface,
  `--lightmap` writes `UVMap_Lightmap` (UV2) and keeps UV0 active.
- `--shape AABB` (default, instant) while iterating; `CONCAVE` packs tightest but takes 2-25 s
  headless even on small meshes - final pass only.
- `texel_density.py --res 2048` reports mean/min/max px/m and spread per object; `--set 512` scales
  islands to the target and repacks; `fits_0_1: false` → change resolution or density.
- Mid-poly: unwrap the blockout before Bevel/Boolean modifiers (they carry UVs; after bevels no
  edge is sharp enough to auto-seam).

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

## Seam placement and special cases
- Hide seams under arms, inner legs, back of the head, under parts; cut cylinders on the back side.
- Texel baselines (px/m, studio defaults to question): FPS hero/weapon 1024-2048, FPS environment
  512-1024, third-person 512 (PC/console) / 256 (mobile), top-down 128-256. Hero assets within 2x of
  the scene density.
- Mirrored/stacked islands: during a unique bake move duplicates exactly +1 U (outside 0-1), bake,
  move back; the normal map stays mirror-safe with MikkTSpace.
- Trim strips snapped by numpy: `a[sel,1] = v0 + (a[sel,1]-a[sel,1].min())/np.ptp(a[sel,1])*(v1-v0)`
  on `uv.foreach_get("vector")` data; strip heights powers of two (32-512 px), 4-8 px gutters.
- 5.0+: UV selection is shared across UV maps (`.uv_select_*` attributes); old `BMLoopUV.select`
  code fails (verify per version).
- "Failed to solve island" → a closed shape without seams; add a seam.

## Expert gates (measured upstream on 5.2.1)
- Pre-flight: apply scale; if UVs exist, mark Seams from Islands first: seam flags in received files
  are often leftover retopo marks.
- Only closed shells and long tubes need extra cuts; an island with holes (face with eye holes,
  washer) flattens fine. Test-unwrap and cut only what stretches; cutting everything folds islands.
- Unwrap method is a measurement: Minimum Stretch gives the most even density on organics, Angle
  Based the best angles; Conformal fails by area (spread 5.89 vs 1.38 on Suzanne). Flat hard-surface
  islands: all three converge. Zero the UVs before re-unwrap and check for unsolved/zero-area faces:
  FINISHED is returned even when an island failed. Reject islands that fold over themselves.
- Angle error p95 <= 15° organic, <= 3° flat islands.
- Importance weights: `uv.unwrap(method="MINIMUM_STRETCH", use_weights=True, weight_group=
  "uv_importance")` gave a weighted top half 74 % of UV area instead of 31 % (face/front priority).
- Straighten, then equalize, then pack WITHOUT tilting: Follow Active Quads from a truly rectangular
  quad, pin, unwrap the rest, pack with rotation CARDINAL (ANY after straightening tilts grids).
- Pixel-true padding: pack margin method FRACTION with margin = gap / (2 * res) gives gap = 2m and
  border = m; gap res/128 (16 px at 2048, matches our rule). Fixed margins like 0.005 scale with the
  islands, not the texture.
- Coverage >= 70 % of 0-1 (75 % studio minimum); Blender's packer reaches only 55-62 % on an
  organic character at a 16 px gap: report it, or pack islands by hand/priority, not as a failure.
- Density targets in px/cm (Huge Menace): FPS world 10.24, FPS weapon 20.48, third person 5.12,
  top-down 2.56 (= 1024 / 2048 / 512 / 256 px/m, same as the baselines above). 10-20 % mismatch
  between islands is invisible. Match sets by scaling the denser set down, never the other up.
- Never edit UVs after a bake: seams and tangent mismatch; re-bake.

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
- https://github.com/EL4CTEO/blender-skills (MIT; uv_pack.py, texel_density.py, texel baselines, trim snapping)
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-uv-baking: unwrap measurements, pack margin, coverage, density targets)
- https://docs.blender.org/api/current/bpy.ops.uv.html#bpy.ops.uv.pack_islands (margin_method, rotate_method)
