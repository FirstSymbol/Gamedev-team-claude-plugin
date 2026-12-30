# Own models and textures

## Model: `python tools/mdl.py <map> <name> <file>`
- Input .blend .glb .gltf .fbx .obj. Output in `content/<map>/`: .mdl with LODs, collision and materials; the build packs it into the bsp.
- `--height <units>` or real metres (1 m = 52.49 units). Front +X, origin bottom centre (`--keep-origin` to keep it).
- `--collision parts` (each loose part = one convex piece), `hull`, `none`; own collision = objects named `COL_*`.
- One model works as `prop_static`, `prop_physics` and `prop_dynamic`. `--mass`, `--surface wood|metal|...`.
- Transparency from an image is not carried over (the tool warns).
- Size: 20,000 triangles compile, 40,000 took studiomdl longer than a minute. Aim for hundreds to a few thousand.

## High-poly detail on a low-poly model
- Put both into one file, same place; name the detailed one `HIGH_*`. Cycles bakes relief into the normal map, colour and AO into the base texture.
- Stains or missing relief → `--cage` (default 0.04 of the size). `--tex 1024` for a hero prop.
- Checked in the game: a 556-triangle vase shows the ornament of a 20,096-triangle one, as a static and as a dynamic prop.
- The silhouette does not change: model big shapes.
- A static prop with `$bumpmap` or `$phong` loses per-vertex light and is lit as one point: split a large object that crosses light and shadow.

## Materials
| Source has | Meaning |
|---|---|
| `VertexLitGeneric` | models; `LightmappedGeneric` for brushes |
| `$bumpmap` | tangent normal map, green down (the tool flips it) |
| `$phong`, `$phongexponent`, `$phongboost` | gloss |
| `$envmap env_cubemap` | reflections; need a `--cubemaps` pass |
| no PBR | roughness and metal are translated into the three rows above |
- `vtf.save(map, name, PIL image)` own texture, sides are powers of two; `vtf.sign(map, name, text)` a sign, any language.
- Own files only under `content/<map>/{materials,models}/<map>/`.
- Complex new model → order it from blender-mcp-artist: give height in cm, triangle budget, `COL_*` and `HIGH_*` naming, front +X.

## Sources
- https://developer.valvesoftware.com/wiki/Prop_static
- https://developer.valvesoftware.com/wiki/Phong_materials
- https://developer.valvesoftware.com/wiki/Per-vertex_lighting
- Own runs of this kit, 2026-12
