# Environment: terrain heightmaps, biome scatter, kit metrics, vegetation for Unity
Read when: building terrain or heightmaps/splat maps for Unity Terrain, scattering biome layers,
validating modular kit pieces, or making trees/plants/grass. Kit catalogue and metrics owner:
`studio:environment-designer`; GN tree building: geometry-nodes.md.

## Terrain (`terrain.py`, `studio:blender-mcp` scripts)
- `terrain.py --size 400 --res 513 --height 60 --type ridged --erosion 30 --flatten 0 0 40 --material`
  or `--heightmap //hm.png`. Types: `fbm` rolling, `ridged` mountains, `hills` hetero; `--scale` =
  feature size m; `--erosion N` thermal steps (talus 33°); `--terrace` m; `--flatten X Y R` = level
  play area with smoothstep falloff.
- Unity Terrain: resolution 2^n + 1 (513 / 1025 / 2049; Unity accepts 33-4097), 16-bit RAW little-endian
  (Windows byte order) via `--export-heightmap //hm.raw`; use the reported `heightmap_z_scale_m` as
  the terrain height. Row 0 = -Y edge: flip vertically on import if mirrored (verify in a capture).
- `--export-splat //T_Splat.png`: 16-bit RGBA weights (R grass, G rock, B snow, sum 1) → terrain
  layers. Both written Raw (no view transform); round-trip error < 0.001 per the author.
- Writes `ENV_Slope` (deg/90) and `ENV_Height` (0-1) point attributes; `--material` = rock above 35°,
  snow above 75 % height on slopes < ~40°, noise-broken edges (preview only).
- Above 1025, tile the terrain; apply terrain scale before scattering (densities/slopes are world).

## Scatter (`scatter.py`)
- One GN modifier per layer: Poisson disk (`--density` per m² max, `--min-distance` m), kept where the
  interpolated surface normal is within `--max-slope` and Z within `--height-min/max` (object space);
  `--mask` = vertex group or float attribute as density factor; `--seed` fixed.
- `--align 0` upright trees, 0.6-1 rocks hugging the slope; `--scale 0.8 1.2`; children of the source
  collection instanced at their own origins with random yaw.
- Densities: trees 0.01-0.05/m² (min distance 4-8 m), bushes 0.05-0.2, rocks 0.01-0.1, grass clumps
  2-20/m² near camera only. Layer big → small; mask bushes away from trunks.
- Unity: `--export-points file.json` (world transforms, Blender Z-up metres, wxyz quaternions) →
  convert to Unity axes with the same mapping as the pack FBX preset (`studio:blender-mcp`
  export-verify) and prove it on one known prop before placing all; unity-developer/technical-artist
  places prefabs with GPU instancing or Terrain details. Never `--realize` into one FBX.
- The result verifies each instance against the surface (`slope_max_deg`, `height_range`) - quote it.

## Modular kit validation (`kit_check.py`)
- Quadrant: the pack FBX preset maps Blender (x,y,z) → Unity (-x,z,-y) (G-125), so a piece built in
  Blender +X,+Y from its corner pivot lands in Unity -X,-Z. Agree the kit's Unity footprint with
  level-designer and build toward Blender -X,-Y if it must be +X,+Z; `kit_check.py --pivot corner`
  (bbox min) then means the far corner: pass the project's pivot rule, check the first import.
- `kit_check.py --objects SM_Wall_4m SM_Floor_4m --grid 0.5 --pivot corner --texture 2048 --fix`:
  footprint multiples of the grid, pivot convention, open edges only on outer seam faces (inner holes
  = error), seam verts on grid, texel density vs kit median, `SM_` prefix.
- Our tolerance wins: texel within ±15 % (uv.md), not the script's 25 %; end-ring match < 0.1 mm.
- `--fix` applies rotation/scale and moves origins to the pivot without moving geometry; linked
  duplicates share data, fix the source once. Mirrored variants flip normals → `qa_check.py`.
- Default metrics if the spec is silent (question them): interior walls 3-4 m, doors >= 1 x 2.2 m,
  stairs 0.18 m rise / 0.28 m run, floors 4 x 4 m, grid 0.5 m snap; Unity works in metres.

## Vegetation (game plants)
| Part | Build |
|---|---|
| Trunk / main branches | opaque mesh, own material slot |
| Twigs + leaves | alpha cards from one leaf atlas (all species variants), pivot at the stem |
| Far LOD | crown card clusters, then a billboard impostor |
- LOD chain: LOD0 trunk + branches + cards → LOD1 fewer cards, twigs merged → LOD2 crown card clusters
  → LOD3 billboard impostor. Dense forests always get an impostor LOD.
- Never a unique leaf mesh per leaf; cards alpha-tested/dithered (`surface_render_method="DITHERED"`).
- Wind data for the shader: vertex colour channel 0 at the trunk → 1 at the tips (name/channel agreed
  with technical-artist, e.g. `VC_Wind`); plant origin at the ground base so scatter and wind pivot
  agree. Document the expected channel meaning in the handoff. GN wind = preview/cinematic only.
- Grass: cards + GN scatter; same atlas density as the kit.

## Sources
- https://github.com/EL4CTEO/blender-skills (MIT; terrain.py, scatter.py, kit_check.py, densities, kit metrics)
- https://github.com/arjun988/blender-skills (MIT; vegetation-artist: tree LOD chain, leaf atlas, wind vertex colours)
- https://docs.unity3d.com/Manual/terrain-Heightmaps.html (RAW 16-bit import, byte order, resolution)
- https://docs.unity3d.com/Manual/terrain-OtherSettings.html (heightmap resolution range; verify per version)
- https://docs.blender.org/manual/en/latest/modeling/geometry_nodes/point/distribute_points_on_faces.html (Poisson disk)
