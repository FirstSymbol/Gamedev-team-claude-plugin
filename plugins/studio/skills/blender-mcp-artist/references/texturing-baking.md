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
