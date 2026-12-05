# Blender materials and shader nodes (preview side) and what reaches Unity
Read when: building/editing Blender materials, or promising a look that must survive into Unity.

## Build materials by script (locale-safe)
```python
import bpy
m = bpy.data.materials.get("M_<ASSET>_Body") or bpy.data.materials.new("M_<ASSET>_Body")
if m.node_tree is None: m.use_nodes = True    # 5.x: use_nodes deprecated, new materials have nodes
nt = m.node_tree
bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")     # never nodes["Principled BSDF"]
out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
bsdf.inputs["Base Color"].default_value = (0.18, 0.20, 0.14, 1.0)   # scene-linear RGBA, not sRGB 0-255
bsdf.inputs["Roughness"].default_value = 0.8
tex = next((n for n in nt.nodes if n.type == "TEX_IMAGE" and n.label == "albedo"), None) or nt.nodes.new("ShaderNodeTexImage")
tex.label = "albedo"; tex.image = bpy.data.images.get("T_<Group>_<ASSET>_BaseColor")
nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
m["agent_upgraded"] = 1                                               # idempotency flag, not node count
print([s.identifier for s in bsdf.inputs][:12])                       # socket names change between versions
```
- Socket names are API names (English) regardless of UI language; print them once per Blender version
  (4.x renamed several: "Specular" → "Specular IOR Level", "Emission" → "Emission Color"). Use
  `n.inputs.get(...)` with a fallback list.
- Node colour values are scene-linear: convert sRGB hex from the style guide (`((c+0.055)/1.055)**2.4`
  above 0.04045, else `c/12.92`).
- Normal map: `ShaderNodeNormalMap` (space TANGENT) between the image (Non-Color) and BSDF `Normal`.
- Packed channels: `ShaderNodeSeparateColor` (mode RGB) from the MaskMap image (Non-Color);
  smoothness → `1 - x` (Math SUBTRACT) → Roughness.
- Emission: `Emission Color` + `Emission Strength`; EEVEE bloom/glare is preview only.
- `material.diffuse_color` affects Solid view only; `look(shading="material")` shows the nodes.
- A "basic material" helper must not overwrite an upgraded material: check a custom-property flag.
- Preview materials need shader nodes: `diffuse_color` alone renders white in Cycles. Never rebuild an
  image path via `os.path.basename` of a blend-relative `//x.png` (empty on Windows, pink texture): set
  it from the known name and check the normal map rendered as emission is blue (G-439).

## Scripted preview materials (`build_pbr_material.py`, `studio:blender-mcp` scripts)
- `--name M_X --textures //textures --objects SM_X`: detects maps by filename suffix (Substance,
  Poly Haven, ambientCG, UE), sets colour spaces, splits packed maps, flips DirectX normals
  (`--dx-normal`). `--preset iron|gold|plastic|rubber|wood|glass|skin ... [--color R G B]` for a
  plausible solid; `--alpha clip` = Dithered render method (cards, foliage).
- Rename produced nodes/slots to the pack names; it is preview, not the Unity material.

## Measured values (linear for `default_value`; sRGB 8-bit for textures)
| Material | Base colour sRGB | Metallic | Roughness |
|---|---|---|---|
| Iron/steel | 196,199,199 (lin 0.56,0.57,0.58) | 1 | 0.3-0.6 |
| Aluminium | 245,246,246 | 1 | 0.2-0.5 |
| Gold / copper | 255,226,155 / 250,208,192 | 1 | 0.1-0.45 |
| Chromium | 196,197,196 | 1 | 0.02-0.15 |
| Black plastic / rubber | 30-45 / ~50 | 0 | 0.3-0.6 / 0.8-0.95 |
| Concrete | 130-150 | 0 | 0.8-0.95 |
| Wood (oak, raw) | 160,120,80 | 0 | 0.6-0.8 |
| Skin light / dark | 230,180,160 / 90,60,45 | 0 | 0.4-0.6 |
| Fresh snow | 240 | 0 | 0.6-0.8 |
Texture-set sanity (numpy on `img.pixels`): dielectric mean luma sRGB 50-200; metal base colour
< 180 = wrong mask (dirt should be dielectric); roughness std dev < 0.02 = add breakup; normal map
mean ≈ (128,128,255), blue < 200 = wrong colour space or a height map.

## Judge looks under neutral light
- Review in view transform **Khronos PBR Neutral** (albedo stays the albedo) or Standard; never
  author under AgX/Filmic with an extreme Look. Toon work uses Standard (stylized-npr.md).
- `turntable.py --objects X --rig studio --backdrop --frames 120 --lens 85` (`studio:blender-mcp`
  scripts): key/fill/rim scaled to the asset, 18 % grey cyclorama, camera orbits (asset untouched),
  all in `LD_Lookdev`; set render resolution first. Check materials under 2-3 HDRIs.
- 3-point: key 45° side, 30-40° up; fill opposite at 1/3; rim behind. 85-135 mm for props/characters.
- Unity-like screenshot: one directional + ambient, no fancy GI.
- Honest-judgement rigs (Kaspar, Price): neutral mid-grey background; Base Color temporarily black
  to read roughness alone; a hard backlight (SSS glows only where flesh is thin: ears, nostrils,
  lips, fingers) and a light from below; grazing light for relief (no terracing); unlit for
  hand-painted albedo. EEVEE for iteration, Cycles as the truth: the two must nearly match.
- Rules: data maps Non-Color ("what's correct, not what looks better"); normal map OR displacement,
  never both (Node Wrangler wires both by default); Bump Distance = the real height of the map's 0-1
  (~0.001-0.01 m, gate <= 0.05; pre-4.5 Distance 1.0 looks stepped); micro detail for skin in
  roughness, not bump; Noise Detail <= 5 (cost doubles per level); masks need contrast (ramp/Map
  Range) or the effect barely shows; colour lives in the Mix inputs, the mask in the factor.
- Value gates (bake source): dielectric albedo 30-243 sRGB with < 2 % texels outside, metal > 180,
  fractional metallic < 5 % of texels, roughness std > 0.01. Skin roughness 0.68-0.72 (lips ~0.4);
  5.2 SSS scale 0.005-0.04 m on a 0.33 m head (older 0.02-0.15 values look waxy since 5.2).
- Live painting in a factory 5.2 session paints BLACK until the brush and unified colour are set;
  the first stroke right after setup can land partially (redraw first). Images painted or written by
  script are never saved with the .blend: `img.save()` (texturing-baking.md).

## What survives FBX → Unity (Blender FBX exporter)
| Survives | Lost |
|---|---|
| Material slot names and order → Unity sub-meshes + remap by name | Node graph logic (Mix, Math, ColorRamp, Noise/Voronoi, Geometry, Attribute) |
| Simple Principled values/images via `PrincipledBSDFWrapper`: base colour (+texture), alpha, emission colour, normal map, specular, roughness/metallic as legacy Phong-like fields | Emission strength curves, drivers, animated node values |
| UV layers, vertex colours, custom normals | Procedural textures (bake them), EEVEE settings, world/HDRI |
With `path_mode="STRIP"` and `embed_textures=False` Unity gets slot names only; technical-artist builds
URP materials from the delivered textures. The Blender material is preview + bake source, never the
deliverable.

## Handoff to technical-artist (rule)
Per asset a table: slot name → Unity material name; per texture: path, size, colour space, channel
layout (MaskMap RGBA meaning), intended values (albedo luma, smoothness range, emissive hue/sat/value and
pulse from the brief), vertex-colour channel meanings, and what the shader must do (wave, dissolve,
glow pulse). Shader Graph / URP / VFX implementation is technical-artist's; do not edit Unity materials.

## Sources
- MCP for Blender server instructions (node lookup by type, colours on node inputs)
- https://projects.blender.org/blender/blender/src/branch/main/scripts/addons_core/io_scene_fbx/export_fbx_bin.py (PrincipledBSDFWrapper use; verify per version)
- https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html
- https://docs.blender.org/api/current/bpy.types.ShaderNodeBsdfPrincipled.html
- https://docs.unity3d.com/Manual/FBXImporter-Materials.html (material import/remap)
- https://github.com/EL4CTEO/blender-skills (MIT; build_pbr_material.py, turntable.py, measured values from UE PBR docs/physicallybased.info)
- https://physicallybased.info/ (measured albedo/F0 values)
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-texturing-shading: judgement rigs, value gates, EEVEE/Cycles node limits)
