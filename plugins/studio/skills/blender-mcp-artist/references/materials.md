# Blender materials and shader nodes (preview side) and what reaches Unity
Read when: building/editing Blender materials, or promising a look that must survive into Unity.

## Build materials by script (locale-safe)
```python
import bpy
m = bpy.data.materials.get("M_<ASSET>_Body") or bpy.data.materials.new("M_<ASSET>_Body")
m.use_nodes = True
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
