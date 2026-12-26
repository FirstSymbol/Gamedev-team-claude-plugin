# Texturing and baking: high→low, procedural→image, PBR packing, colour space
Read when: before any bake, texture write, channel packing or texture handoff.

## Which bake engine you actually have
- The human's live Blender (GUI): Cycles available → `bpy.ops.object.bake` (Selected to Active,
  cage). Long bakes freeze the UI and exceed the 180 s MCP limit → run them headless, not live.
- Headless `--factory-startup`: Cycles bakes work; the engine enum under-reports, so assign
  `"CYCLES"` in try/except (fact and measurement: `studio:blender-mcp` export-verify.md).
  Without Cycles (except fired): analytic numpy bakes (normal from the SDF gradient, iq-style AO, attribute masks for
  emissive/albedo) written straight into images.

## The bake flow (default for every new asset; scripts in `studio:blender-mcp`)
1. Triangulate the low; hard edges on UV seams; pair names `<part>_low` / `<part>_high*`.
2. `bake_set.py -- --low A_low B_low --high A_high B_high --res 2048 --out DIR --name <Name>` (headless). Rays are
   measured per texel: no extrusion to guess, neighbours and inverted hits excluded. A joined low is split by the
   face attribute `part` or by loose shells; odd names → `--pairs A_low=A_high,A_bolts;B_low=B_high`. Writes
   `textures/T_<Name>_Normal.png` plus working maps in `maps/` (16-bit normal, ao, cavity, curvature, bent, id, cache).
3. `bake_check.py -- --low ... --high ... --normal T_<Name>_Normal.png --out DIR` works for a map from ANY baker.
   `ok` false → read `faults` (part + cause + fix), worst first:
   | Fault | Do this |
   |---|---|
   | `inverted`, `inverted_texels`, `ghost`, `wrong_mesh` | the pair is wrong or parts overlap: fix `--pairs` or the high; from another baker: use `bake_set.py` |
   | `missing`, `forgotten_detail` | that high part was never given to the baker |
   | `hard_edge_without_uv_seam`, `seam_step` | split the UV there, or make the edge smooth |
   | `green_flipped`, `srgb_saved` | wrong convention: Unity wants OpenGL (Y+) and a linear file |
   | `skewed`, `shifted` | rays leaned over a detail: bake again with `bake_set.py`, or put the detail on a flat area |
   | `padding` | islands bleed at a distance: larger `--margin` |
   | `blur` | detail thinner than two texels: more texels or a wider detail |
   | `parallax` | too deep for a map: give the low that geometry |
4. Open the sheet (high, low + map, error). Never texture a bake that failed: every later round inherits it.
- Measured on our trap prop (1K): avoidable error 1.71 → 0.25 degrees, inverted texels 3.9 % → 0 against
  one global extrusion. Limits in the script: fault 0.5 % of the picture, 2 % of a part, inverted 0.2 %, seam 8 degrees.
- Normal map convention: OpenGL (Y+), as Blender writes and Unity expects. Tangents: MikkTSpace on both sides.
- Cycles `bake_maps.py` stays for procedural → image (below), vertex-colour bakes and multires.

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
- Banding in 8-bit normal maps: bake 16-bit (float buffer), then dither to 8-bit: enough (0.07 degrees mean error after a
  4x4 average, 0.21 without dither); 16-bit is allowed.
- Target needs a UV map and an active Image Texture node in every material slot of the low.

## Cycles bakes (`bake_maps.py`): procedural → image, multires, vertex colours
High → low goes through `bake_set.py`; use this one when the source is a node tree or a sculpt level.
- `bake_maps.py --low SM_X --high X_high [X_bolts] --maps normal ao curvature id --res 2048
  --samples 64 --margin-px 16 [--cage X_cage | --extrusion <measured>] --name <Group>_<Name>`.
  Picks GPU (OptiX/CUDA/HIP/Metal/oneAPI), falls back to CPU, sets colour spaces, cleans temp nodes.
  Self-bake (no `--high`): `--maps basecolor roughness metallic normal` turns procedurals into images.
- Outputs `T_<name>_N|AO|CURV|ID|BC|R|M|E|TH`: rename to the pack names (`_Normal`, `_BaseColor`,
  ...). Skip `--pack-orm` (glTF R=AO G=Rough B=Metal): pack MaskMap/URP maps per the contract below.
- Its extrusion is one number for the whole asset (default 2 % of the diagonal): measure it, or ghosts and inverted
  texels follow.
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

## Surface: finished maps from causes (`surface_author.py`), then `pbr_check.py`
Read photoreal-lowpoly.md first when the look must be realistic.
- Spec = JSON: `bake` (the json of `bake_set.py`), `state` (new, used, worn, neglected: `--list`), one material per
  part, optional `scan`, `touch` points, `decals`. Output `T_<Name>_BaseColor/_Normal/_MaskMap` in the pack contract:
  `python surface_author.py --spec crate.json --out textures [--explain]` (`--explain` prints which cause drew what).
- One mask drives colour, gloss, metal and relief of a layer, so they always agree:
  | Layer | Cause it reads from the bake |
  |---|---|
  | chips | convex edges and raised parts; primer rim, then bare metal |
  | rust | below chips and joints, on steel only; always dielectric |
  | grime | concave places and low openness; streaks run down from joints (`outdoor`) |
  | dust | faces that look up and are not touched |
  | touch | radius around the places hands go: smoother, a little darker |
- Scans: `cc0_fetch.py --search <words> --sheet found.png`, open the sheet, `--get <id> --out scans`. The scan must be
  larger than the longest face; `amount` 0.3-0.6 under paint, 1 for concrete, wood, stone, bark, leather.
- `pbr_check.py --set textures/T_<Name> --bake maps/T_<Name>_bake.json`: FAIL stops the asset (half metal, flat
  roughness, swapped channels, illegal colour, painted light); each WARN gets one line of answer.
  Checked on 51 CC0 sets: every seeded fault was named; a few true scans warn, `--allow` takes the named reason.
- Same spec + same seed = same pixels. Change ONE number per round and compare in the same light.
- `smart_material.py` (live node layers) is for fast previews: its curvature outline on every edge is the CG look.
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
| `T_*_MaskMap` (URP Lit: the same file in the Metallic and the Occlusion slot) | R metallic, G AO, B detail/aux mask, A smoothness | Non-Color → sRGB off |
| `T_*_Emissive` | glow colour | sRGB → sRGB on (only a mask for a custom shader: Non-Color, sRGB off) |
- URP Lit reads R and A from the Metallic slot and G from the Occlusion slot: put the one MaskMap into both, no custom
  shader needed (URP 17.7 shader source). Does it look the same in the engine? technical-artist look-parity.md.
- Smoothness = 1 - roughness. Albedo within the style guide's luma range; no pure black/white.
- PBR value ranges, unless the style guide overrides: dielectric albedo >= 30 sRGB (coal, rubber and fresh asphalt
  go down to 15-25, measured) and <= 240; metallic mostly binary (0 or 255; raw metal 235-255); raw metal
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
