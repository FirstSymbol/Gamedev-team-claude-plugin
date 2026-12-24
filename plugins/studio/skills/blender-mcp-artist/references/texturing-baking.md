# Texturing and baking: high→low, procedural→image, PBR packing, colour space
Read when: before any bake, texture write, channel packing or texture handoff.

## Which bake engine you actually have
- The human's live Blender (GUI): Cycles available → `bpy.ops.object.bake` (Selected to Active,
  cage). Long bakes freeze the UI and exceed the 180 s MCP limit → run them headless, not live.
- Headless `--factory-startup`: Cycles bakes work; the engine enum under-reports, so assign
  `"CYCLES"` in try/except (fact and measurement: `studio:blender-mcp` export-verify.md).
  Without Cycles (except fired): analytic numpy bakes (normal from the SDF gradient, iq-style AO, attribute masks for
  emissive/albedo) written straight into images.

## High → low (Cycles path)
- Low poly active, high poly selected; `bake_type` NORMAL (space TANGENT), AO, EMIT; Selected to Active
  with cage extrusion (or a cage with identical topology); margin >= 8 px (Adjacent Faces).
- Tangent basis must match Unity: MikkTSpace. Blender bakes and Unity import (Calculate Mikktspace)
  agree only if low-mesh normals and triangulation match the export: triangulate before the bake or
  make both sides triangulate identically; never hand-roll tangents (noise).
- Normal map convention: Blender writes OpenGL (Y+); Unity expects OpenGL (Y+) - no green flip.
- Curvature/cavity: Cycles has no curvature pass; derive from the high-poly (Geometry Pointiness in a
  material baked as EMIT) or analytically from the SDF (mean curvature of the field).

## Cage, extrusion, ray distance (measure, never guess)
- Blender casts rays inward from the low (or its cage) to the high. No cage: rays follow the low's
  normals (edge glitches at hard edges, but best for flat planes) and start at Max Ray Distance.
  Cage: rays start from a ballooned copy (Cage Extrusion) or a Cage Object with identical topology
  and face order (Blender manual 5.3).
- Set the distance from data: BVHTree of the high, nearest/ray hits from each low vertex along its
  normal both ways; extrusion = p99 of the outward gap × 1.1, max ray distance = p99 of both gaps
  × 1.1. Print p50/p99/max; a max far above p99 marks a part that needs its own bake group.
- "Just far enough to cover the highest points" (Marmoset): too far → rays hit neighbouring parts
  (projected ghosts); too short → misses (flat or red areas).
- Exploded bake: move interpenetrating parts apart by the same offset in high and low (or bake per
  group) so rays never hit a neighbour; put them back after.

## Bake checklist (Marmoset tutorial + Blender manual)
- Low triangulated before the bake and exported with the same triangulation (X-shaped shading errors
  otherwise); tangent space MikkTSpace on both sides.
- Every hard edge sits on a UV seam (split islands), or the bake smears across the edge; hard edges at
  seams also hold up better at low mips and on LODs.
- High and low names paired (`<part>_high` / `<part>_low`); join many high objects before baking
  (each high object has a fixed CPU memory cost in Cycles).
- Parallel faces record nothing: details need slopes or bevels on the high to show in a normal map.
- Holes in the high: cap them or model matching holes in the low. Floaters are fine for normals, wrong
  for height/AO/position.
- Hide every other object from render (other LODs, `UCX_` proxies, archived sets) before AO/Bevel-driven
  bakes: coincident surfaces self-occlude into blotchy grime (G-129).
- Banding in 8-bit normal maps: bake 16-bit (float buffer) then dither to 8-bit, or ship 16-bit when
  technical-artist allows.
- Target needs a UV map and an active Image Texture node in every material slot of the low.

## Scripted bake (`bake_maps.py`, `studio:blender-mcp` scripts)
- `bake_maps.py --low SM_X --high X_high [X_bolts] --maps normal ao curvature id --res 2048
  --samples 64 --margin-px 16 [--cage X_cage | --extrusion <measured>] --name <Group>_<Name>`.
  Picks GPU (OptiX/CUDA/HIP/Metal/oneAPI), falls back to CPU, sets colour spaces, cleans temp nodes.
  Self-bake (no `--high`): `--maps basecolor roughness metallic normal` turns procedurals into images.
- Outputs `T_<name>_N|AO|CURV|ID|BC|R|M|E|TH`: rename to the pack names (`_Normal`, `_BaseColor`,
  ...). Skip `--pack-orm` (glTF R=AO G=Rough B=Metal): pack MaskMap/URP maps per the contract below.
- Default extrusion is 2 % of the low's diagonal; replace it with the measured value (cage section).
| Map | Space | Notes |
|---|---|---|
| ao | Non-Color | 64-256 samples; high only (no ground) unless contact AO is wanted |
| curvature | Non-Color, 0.5 = flat | derived from the baked normal; drives edge wear |
| id | sRGB | one flat colour per high-poly material → masks |
| thickness | Non-Color | AO with inside rays, dark = thin; SSS/translucency masks |
| basecolor/metallic/opacity | via emission override | reads Principled inputs, procedural chains too |
| Symptom | Fix |
|---|---|
| Wavy lines on cylinders | more low segments, a cage, or more support on the low |
| Skewed details (bolts lean) | hard edges + seams, a cage, or bake the floater separately |
| Black/garbage areas | raise extrusion, fix flipped normals (`qa_check.py` on low and high) |
| Neighbour part projected in | explode the bake or bake per pair |
- Vertex-colour bake: `bake.target = "VERTEX_COLORS"` with an active colour attribute (mobile masks).
- Multires as high: `bake.use_multires=True`, `bake.type="NORMALS"`, `use_lores_mesh=True`,
  `bpy.ops.object.bake_image()` (viewport level = low).
- Images are not saved automatically: `img.save()`; packed/internal images vanish on reload.

## Bake gates in pixels (measured upstream on 5.2.1)
- Iterate: bake 512 with low samples, final 2048. Samples: 16 for normals, 128 for AO (1 only while
  iterating). AO distance ~0.2 x asset bbox diagonal (Blender default 10 units → all dark or flat).
- Read the normal map numerically: blue < 0.5 = rays hit the far side (inverted texels), exactly flat
  (128,128,255) = rays missed, all-white AO = distance too small. Gate: inverted texels < 2 %
  (investigate from 0.2 %). Inverted pixels that do not move when extrusion changes = geometry
  problem (holes, thin parts, bad fit): fix the mesh, not the numbers.
- One global extrusion is scene-specific: the value that fixed the face broke the armpit. Per-texel
  adaptive extrusion (smallest that hits a front face) cut inverted texels 7.5 % → 1.2 % on a
  character; otherwise explode or bake per pair. `max_ray_distance` counts from the extruded start:
  ray = extrusion + inward depth, or 90 % of the map comes out flat.
- Projection pre-check from the low: miss < 2 %, wrong-part hits < 1 %, else cage/explode/per-pair.
- Hide every other object from render during AO (else black AO); a low carrying Multires must bake
  at render level 0 (else an almost flat normal map).
- Target node selected AND active (5.0) or the bake CANCELs silently; pass every bake setting to the
  operator (its defaults differ from the scene's).
- Cycles-only and stochastic: Bevel, AO node, Pointiness, Random Per Island. Thresholding them live
  gave 17-18 % fractional metallic at any sample count: bake first, then threshold. Procedural
  channels bake via Emission with >= 30 samples; validate by rebuilding the material from the maps.
- Judge the bake on the low under a raking light next to the high (same views); it must read alike.
- Audit the WHOLE normal map for texels with blue < 0.5 (black render dots = rays hit a surface nearer
  than the cage), print the owning faces, retake only those from shorter cages (1.5/0.7/0.3 mm). Pick
  extrusion from the zone's max gap after emulating rays at 2-3 values (1.5 mm: 8 miss; 3 mm: 0) (G-438).
- `bake_maps.run`: bake into a folder on the .blend's drive (relpath crashes across drives), explicit
  extrusion = max(gap p99 x 1.1, 1.5 mm), then copy the map out (G-439).

## Surface story: wear, grime, decals (`smart_material.py`, `decal.py`)
| Layer (inside → out) | Mask (physical cause) | Look |
|---|---|---|
| Edge wear | convex curvature × chip noise | reveals under-material (bare metal, primer, raw wood) |
| Rust | cavities + worn edges × blotch noise | orange-brown, metallic 0, roughness ~0.85 |
| Grime | concave curvature + (1 - AO) | darker, rougher, dielectric |
| Dust | world up-facing normal × patch noise | light, roughness ~0.9 |
| Breakup | fine noise on roughness ±25 % | never ship a flat roughness |
- Wear 0.2-0.4 reads "used", 0.7+ "abandoned"; always multiply curvature by noise (pure curvature
  looks procedural).
- `smart_material.py --objects X --wear 0.3 --grime 0.3 --dust 0.2 [--rust 0.6]` inserts one
  `TX_Layers` group per Principled (`--remove` restores exactly). Live curvature (`TX_Curvature`,
  `--edge-width` ≈ bevel width, 1-3 cm props) needs mid-poly density; on low game meshes pass
  `--curvature-map`/`--ao-map` from the bake. Noise is object-space (`--scale` = feature size m).
  Then self-bake to the texture set: Unity never sees the node tree.
- `decal.py --target Wall --at x y z --image //decals/x.png --size 0.4 --offset 0.002`: shrinkwrapped
  plane, subdivided until it stops dipping over creases (reports gap min/max); never 0 offset
  (z-fighting). Unity: merge atlas decals into one mesh, URP Decal Projector for dynamic ones, or
  bake into the base texture.
- Tiling + vertex-colour blend for big surfaces: height-blend `t = clamp((hB - hA + (mask*2 - 1)) *
  contrast + 0.5)`; agree the colour channel meaning with technical-artist.

## Procedural → image
- Procedural node textures do NOT survive FBX/Unity. Bake every procedural look (noise, mottling,
  wear) into BaseColor/MaskMap, or keep it in vertex colours (e.g. R wear, G dirt, B wet, A emission -
  agree channel meaning with technical-artist).
- Per-vertex wear masks: zero them on the corners of large flat faces; vertex interpolation smears a
  corner value across the whole face (speckles on thin plates) (G-234).
- Images from numpy: `images.new(name, w, h, alpha=True, float_buffer=False)`, `pixels.foreach_set`
  with rows bottom→top; set `colorspace_settings.name` ("sRGB"/"Non-Color"), absolute `filepath_raw`,
  `file_format="PNG"`, `save()`, then reload and `pack()` before a live push (G-127).
- Projecting a painted reference sheet as albedo: blur it, keep ~45 % of its value contrast and add
  procedural mottling; painted outlines never sit on the 3D folds and smear at 1 m.

## Channel contract (technical-artist owns it; confirm before packing)
| Texture | Channels | Colour space (Blender → Unity import) |
|---|---|---|
| `T_*_BaseColor` | RGB albedo, A opacity/clip mask if used | sRGB → sRGB on |
| `T_*_Normal` | tangent-space OpenGL | Non-Color → Texture Type Normal map |
| `T_*_MaskMap` (custom shader) | R metallic, G AO, B detail/aux mask, A smoothness | Non-Color → sRGB off |
| `T_*_Emissive` | mask or colour as the brief says | mask: Non-Color → sRGB off |
- URP Lit stock layout differs: Metallic map (R metallic, A smoothness) + separate Occlusion (G). Use
  it when technical-artist says the asset uses URP Lit; a MaskMap needs a custom/Shader Graph shader.
- Smoothness = 1 - roughness. Albedo within the style guide's luma range; no pure black/white.
- PBR value ranges (Adobe PBR Guide, 2018 ed.), unless the style guide overrides: dielectric albedo
  >= 30 sRGB (strict 50) and <= 240; metallic mostly binary (0 or 255; raw metal 235-255); raw metal
  base colour 180-255 sRGB (70-100 % reflectance); oxidised/painted metal = dielectric; no baked
  light/AO in albedo; AO affects diffuse only (separate channel).
- Sizes: powers of two; env tile 2048², creature body 1024², small parts 512², props <= 1024²
  unless the budget says otherwise. VRAM (BC7/BC5 ~1 B/px, +33 % mips): 1024² ≈ 1.33 MiB, 2048² ≈ 5.33 MiB.

## Checks before handoff
- Before UV freeze and bake: winding and inside-out gate on the LOW mesh. A cap wound inwards is invisible in
  two-sided renders and later costs new UVs, high poly, bake and paint.
- Delete the old bake output before a headless bake and require its done marker: Blender exits 0 after a
  Python error, so later steps silently use stale maps (sign: identical missing-ray counts).
- Many high-poly parts on one atlas: join them into one mesh before selected-to-active; each extra object
  costs a scene rebuild (66 parts: 1760 s apart, 27 s joined, same maps; 2026-12).
- Sample 5-10 known texels (print values) to prove channel content; histogram per channel (no all-zero AO).
- Seams: close-up at 1 m across UV seams in material view; normal seams = tangent or margin issue.
- Glow area/HSV measured from renders (8-bit PNG, no extra sRGB decode, G-130); final numbers come from
  Unity renders by technical-artist (G-126). A mask imported as sRGB shifts glow % noticeably.

## Sources
- https://docs.blender.org/manual/en/latest/render/cycles/baking.html (Selected to Active, cage, margin, tangent space)
- https://docs.unity3d.com/Manual/FBXImporter-Model.html (tangents: Calculate Mikktspace)
- https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@17.0/manual/lit-shader.html (URP Lit maps; verify version)
- https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@17.0/manual/Mask-Map-and-Detail-Map.html (MaskMap RGBA convention)
- http://www.mikktspace.com/
- https://marmoset.co/posts/toolbag-baking-tutorial/ (cage, triangulation, hard edges vs seams, 16-bit, floaters)
- https://www.adobe.com/learn/substance-3d-designer/web/the-pbr-guide-part-2 (albedo/metal ranges, free)
- https://github.com/EL4CTEO/blender-skills (MIT; bake_maps.py, smart_material.py, decal.py, artifact table, layer stack)
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-uv-baking and -texturing-shading: pixel sanity gates, adaptive extrusion, sample counts)
