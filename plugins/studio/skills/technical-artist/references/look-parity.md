# Look parity: does the baked asset look the same in Unity URP as in Blender?
Read when: textures or an FBX go from Blender to Unity; a normal map looks wrong in the engine; metal, gloss or
colour differs from the Blender render; a new Unity, URP or Blender version; before you set importer values.

Files: `scripts/texture_contract.json` (names, channels, FBX preset, importer and material values) and
`scripts/look-parity/` (`run_parity.py`, `parity_scene.py`, `parity_compare.py`, `LookParity.cs`, `ArtImport.cs`).

## Status: what is proven
| Part | State |
|---|---|
| Blender reference pictures, FBX and manifest | run, checked against formulas |
| Comparer and its causes | run on synthetic and on rendered Blender pictures with seeded faults |
| Runner: scratch project, error reports | run with a stand-in editor |
| Unity import, capture, `ArtImport` | NOT run. C# compiled with stand-ins for the URP types only |

Never write "same as in Unity" before a `report.json` of a real run exists. Fix the C# first if Unity reports errors.

## Texture contract
Name `T_<Name>_<Map>.png`; `<Name>` may hold a group: `T_Props_Crate_Normal.png`.
| Map | Channels | Blender | Unity importer | URP Lit slot |
|---|---|---|---|---|
| `BaseColor` | RGB albedo, A opacity if used | sRGB | Default, sRGB on | `_BaseMap` |
| `Normal` | tangent space, green up (OpenGL) | Non-Color | Normal map, Flip Green off | `_BumpMap` |
| `MaskMap` | R metallic, G AO, B detail mask, A smoothness | Non-Color | Default, sRGB off | `_MetallicGlossMap` AND `_OcclusionMap` |
| `Emissive` | RGB glow | sRGB | Default, sRGB on | `_EmissionMap` |
| `Height` | grey | Non-Color, 16 bit | Default, sRGB off | none |
- URP Lit reads metallic from R and smoothness from A of one slot, AO from G of the other: one texture serves both,
  no custom shader is needed. HDRP Mask Map uses the same channel order.
- Smoothness = 1 - roughness. Never put a glTF ORM file (AO, roughness, metallic) into the metallic slot: AO is read
  as metal and the missing alpha as full gloss.
- Normal bit depth: 8 bit WITH dither is enough, 16 bit is allowed. Measured on a 1024 px map against 16 bit: dithered
  0.31 degrees mean per texel but 0.07 after a 4x4 average; without dither 0.26 and 0.21, so its bands stay visible.
- Material: `_Smoothness` 1 (the slider multiplies the map), `_BumpScale` 1, `_OcclusionStrength` 1, `_BaseColor` white,
  keywords on. A material made by script has no keywords: the maps are ignored until they are set.

## Model
1. Freeze the triangles BEFORE the bake (Triangulate modifier, keep custom normals) and export that same mesh. A quad
   split along the other diagonal shades wrongly.
2. Split the UV at every hard edge; mirrored islands need their own border.
3. Export with `fbx_static` of the contract: `-Z` forward, `Y` up, FBX_SCALE_ALL, Apply Transform, smoothing OFF, no tangents.
4. Unity model: Normals = Import (Calculate destroys weighted normals), Tangents = Calculate MikkTSpace, Scale Factor 1,
   Convert Units on, Bake Axis Conversion off, Mesh Compression off.
5. Project colour space = Linear.

## Run the check
One Unity start; needs a graphics device (never `-nographics`), a signed-in licence and an empty work folder.
Close or finish other builds first: the first import of a scratch project loads every core.
```
python scripts/look-parity/run_parity.py --unity <Unity.exe> --work <empty folder> --test 1 --cases base
python scripts/look-parity/run_parity.py --unity <Unity.exe> --work <empty folder> --blend crate.blend --objects SM_Crate --maps textures --fbx SM_Crate.fbx
```
- First line: known-answer asset. Run it once per Unity, URP or Blender version, then without `--cases` for every experiment.
- Second line: your asset. Without `--fbx` a fresh FBX is exported with the contract preset.
- `--project <folder>` reuses the scratch project of an earlier run. A project the script did not make is refused.
- Blender half alone (no Unity): `blender -b crate.blend -P scripts/look-parity/parity_scene.py -- --out <work> --objects SM_Crate --maps //textures`
  finds missing maps and a wrong UV map before the engine step.

## Read the result
Exit code 0 PASS, 1 FAIL, 2 not checked (treat as FAIL). `report.json` holds mean, p95, max and the worst part; open `sheet.png` too.
Limits: normal 1 degree, albedo, metallic, AO, smoothness 0.02 (mean, also of the worst part), URP formula 1 %, light 3 %.
| Cause in the report | Do |
|---|---|
| `scale`, `axes` | export again with the contract preset; Scale Factor 1, Bake Axis Conversion off |
| `position` | other mesh version, unapplied modifier or mesh compression |
| `vertex_normals` | Normals = Import; export the mesh that was baked |
| `tangents` | Calculate MikkTSpace; triangulate before the bake, bake again |
| `mirror_sign` | split the UV border of the mirrored island, MikkTSpace tangents |
| `green_flipped` | bake OpenGL; or Flip Green Channel for a bought DirectX map |
| `normal_srgb` | Texture Type = Normal map |
| `normal_map_off`, `ao_off`, `smoothness_constant` | fill the slot, set the keyword, check that the file has an alpha |
| `mask_srgb`, `albedo_linear` | sRGB off on masks, on for BaseColor |
| `smoothness_inverted`, `smoothness_halved` | store 1 - roughness; slider to 1 |
| `channel_order` | repack: R metallic, G AO, B detail, A smoothness |
| `light_formula` | tone mapping, exposure, fog or another shader is on |
| none, but light `total` is high while `asset` is low | URP and Cycles shade differently: not a fault, do not repaint maps for it |
Fix causes from top to bottom and run again: a wrong mesh makes every later number wrong.

## Import art in a real project (`ArtImport.cs`, not run in Unity yet: try it in a copy)
1. Copy `ArtImport.cs` and `texture_contract.json` into one `Editor` folder. A new postprocessor reimports the project once.
2. Put `art_manifest.json` into the asset folder (example in `scripts/look-parity/README.md`). Folders without one are not changed.
3. `-executeMethod ArtImport.BuildAll` builds materials; `-executeMethod ArtImport.CheckAll -artFolder Assets/Art` lists wrong settings.

## Limits
- No shadows, probes, post-processing or mip maps in the comparison. Desktop formats; check mobile compression separately.
- Maps must use the first UV map. Cycles' Normal Map node itself is off by 0.8 degrees mean on a bevelled block (2.1 at most):
  do not take a Cycles frame as the exact normal reference, the tool decodes MikkTSpace itself.

## Sources
- https://docs.unity3d.com/6000.3/Documentation/Manual/FBXImporter-Model.html (normals, tangents, scale)
- https://docs.unity3d.com/6000.3/Documentation/Manual/StandardShaderMaterialParameterNormalMap.html (green up)
- https://docs.unity3d.com/6000.3/Documentation/Manual/texture-type-normal-map.html
- https://docs.unity3d.com/Manual/urp/lit-shader.html (slots, channels)
- https://docs.unity3d.com/Manual/urp/shaders-in-universalrp-channel-packed-texture.html (one packed texture)
- https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@17.7/manual/Mask-Map-and-Detail-Map.html
- https://github.com/Unity-Technologies/Graphics (LitInput.hlsl, BRDF.hlsl)
- https://github.com/mmikk/MikkTSpace (tangent basis, diagonal warning)
- https://marmoset.co/posts/toolbag-baking-tutorial/ (triangulation, hard edges, dither)
