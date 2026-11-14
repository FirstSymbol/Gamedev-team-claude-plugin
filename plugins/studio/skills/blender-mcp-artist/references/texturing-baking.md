# Texturing and baking: high→low, procedural→image, PBR packing, colour space
Read when: before any bake, texture write, channel packing or texture handoff.

## Which bake engine you actually have
- The human's live Blender (GUI): Cycles available → `bpy.ops.object.bake` (Selected to Active,
  cage). Long bakes freeze the UI and exceed the 180 s MCP limit → run them headless, not live.
- Headless `--factory-startup`: Cycles may be missing from the engine enum. Check before promising a
  Cycles bake: `[e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]`.
  Fallback: analytic numpy bakes (normal from the SDF gradient, iq-style AO, attribute masks for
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
- Banding in 8-bit normal maps: bake 16-bit (float buffer) then dither to 8-bit, or ship 16-bit when
  technical-artist allows.
- Target needs a UV map and an active Image Texture node in every material slot of the low.

## Procedural → image
- Procedural node textures do NOT survive FBX/Unity. Bake every procedural look (noise, mottling,
  wear) into BaseColor/MaskMap, or keep it in vertex colours (e.g. R wear, G dirt, B wet, A emission -
  agree channel meaning with technical-artist).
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
