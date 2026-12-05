# Vendored bpy scripts: catalogue, contract, safe use
Read when: before running any pack script (QA, bake, LOD, UV, rig, clip, export), or choosing
between a pack script and a hand-written one.

Folder: `${CLAUDE_PLUGIN_ROOT}/skills/blender-mcp/scripts/` (resolve to an absolute, forward-slash
path before passing it into Blender; Blender does not expand the variable). Source: EL4CTEO/blender-skills
v1.3.1 (MIT), copied verbatim, see `VENDORED.md` there. Target: Blender 5.2 LTS+, verified on 5.3.

## Contract (every script)
- Python: `run(**kw) -> dict`; CLI flags after `--` mirror the kwargs (`--max-tris` = `max_tris`).
- All import only `_bpyx.py` from the same folder (argv, JSON emit, object resolve).
- Headless (preferred for anything heavy, and for every FBX):
  `python <dir>/run_in_blender.py --blend in.blend <dir>/qa_check.py -- --objects SM_Crate --profile game`
  prints only the `@@JSON@@` result; exit 0 ok, 1 script error, 2 Blender not found
  (search order `$BLENDER_EXE` > PATH > standard install dirs; `--which` prints the pick).
- Live (MCP `execute_blender_code`, fresh namespace each call, so re-import every call):
  ```python
  import sys, importlib; d = r"<abs>/skills/blender-mcp/scripts"
  sys.path.insert(0, d) if d not in sys.path else None
  import qa_check; importlib.reload(qa_check); print(qa_check.run(objects=["SM_Crate"], profile="game"))
  ```
  `reload` only after the file changed. Print the dict or a slice; never dump full metrics on big scenes.
- Git Bash on Windows: MSYS rewrites `//out.png`; prefix `MSYS_NO_PATHCONV=1` or pass absolute paths
  (G-127 wants absolute anyway).

## Live-scene safety (rules 6-7 of the SKILL still win)
- `--save` / `save=` writes a .blend: headless copies only, never the human's file.
- Live runs: pass `objects=[...]` of YOUR prefixed datablocks; never rely on "selected/visible" defaults.
- Never live: `batch_process.py` (replaces the open file), `scene_audit.py` with `fix=` (purges and
  applies on foreign data), `make_lods.py`/`auto_retopo.py`/`bake_maps.py` on dense meshes (> ~20 s).
- Reversible layer scripts (`smart_material.py`, `toon_setup.py`) have `--remove`; still archive first.
- Script numbers are maker evidence; the checker reruns them (G-126).

## Catalogue
| Script | Use for | Key args | Owner |
|---|---|---|---|
| `env_report.py` | first headless call: version, engines (Cycles present?), GPU, add-ons, units | - | any |
| `scene_audit.py` | units, transforms, naming, orphans, paths (report; fixes headless only) | `--fix purge scale paths` | any |
| `qa_check.py` | QA gate: z-fight, floating parts, normals, non-manifold, degenerate, scale, UVs, weights, materials | `--objects` (one asset) `--profile game` `--max-tris` | maker + checker |
| `review_shots.py` | contact sheet when `look` is unavailable (headless Workbench) | `--mode solid/random/wire/material` (wire = thin flat dark lines for the owner, never lit Wireframe-modifier tubes, G-434) `--views` | maker + checker |
| `mesh_stats.py` | tris/verts, slots, texture VRAM vs a budget | `--budget mobile/pc/console/vr/web` | artist |
| `apply_stack.py` | hard-surface stack: booleans, bevel, weighted normal | `--preset midpoly` `--cutters` `--solver EXACT/MANIFOLD` | artist |
| `sculpt_ops.py` | headless remesh/symmetrize/multires/inflate/noise/smooth (Sculpt Mode crashes in `-b`) | `--ops remesh=0.02 smooth=5` | artist |
| `sculpt_brush.py` | deterministic numpy sculpt brushes along stroke paths (draw clay crease inflate pinch smooth flatten grab), symmetry, mask; no Sculpt Mode | `--strokes s.json` `--symmetry X` `--mask-group` | artist |
| `ref_compare.py` | model vs concept/reference views: silhouette IoU, missing/extra %, worst regions, shading structure + concavity (holes/sockets) check, optional depth, 3/4 views, overlay PNGs, verdict (headless ray-cast) | `--views front=a.png ...` `--shaded front=s.png` `--depth front=d.png` `--out dir` `--dims x,y,z` / `--scale m_per_px` `--axes` `--light` | artist |
| `silhouette_fit.py` | fit an EXISTING mesh's PROPORTIONS to ortho reference silhouettes (shrink/grow like a grab pass; rim vertices move toward the ref outline, smooth falloff, field smoothing keeps interior detail; no remesh) | `--views front=a.png ...` `--framing dims.json` / `--extent` / `--dims` `--iterations` `--step` `--smooth` `--protect-group` `--symmetry X` `--max-move` `--out dir` | artist |
| `shade_refine.py` | RELIEF from SHADED refs: shape-from-shading. Fits the light, then solves a per-pixel depth offset along the view so the High's Lambert render matches the ref's shading (Adam on a Laplacian-regularised delta, clipped, silhouette ring fixed), applies it to the front-facing verts. Measured on the suzanne_game run-1 High: relief vs input 0.377/0.452 -> 0.758/0.756 (front/3-4), ~10 s a pass. Needs a dense High (voxel <= 3 mm) or `--subdivide`; run after `silhouette_fit`, before retopo | `--blend h.blend --obj High --ref ".../{view}_shaded.png" --dims dims.json --views front,threequarter,front` `--lam` `--iters` `--res` `--subdivide` `--out` `--report` | artist |
| `api_index.py` | index of THIS Blender's modifiers (+props/enums/defaults), Geometry Nodes idnames by category, mesh/object/sculpt ops, brush assets; run when unsure of a name | `--out f.json` `--md f.md` `--filter modifiers/gn/ops` | any |
| `polymodel.py` | edit-mode toolkit on bmesh: selectors (normal/angle/region/loop/ring) + extrude, inset, bevel, bridge, loop cut, knife, spin, screw, grid fill, dissolve, symmetrize, solidify, mark; each op returns the new geometry so steps chain; `report` | library `import polymodel as pm`; CLI `--objects X`/`--new X` `--steps steps.json` (`{"op","on","as",...}`) `--save` | artist |
| `face_features.py` | stylised face relief via sculpt_brush strokes sized from measured centres: eye socket + rim, brow, nose ball, nostrils, mouth line, ear cup; `--measure` estimates eye/nose/mouth centres from front/side shaded refs (recipes: face-sculpt-recipes.md) | `--objects Head --features specs.json --symmetry X [--dry-run]` or `--auto FRONT.png SIDE.png --framing dims.json` (absolute paths) | artist |
| `loop_retopo.py` | practitioner retopo of a dense sculpt that must deform: half-head QuadriFlow base + mirror, concentric edge loops carved around eyes/mouth (poles kept outside the zones), shrinkwrap + tangent relax, X-symmetric, budgeted; self-check (loops per feature, zone poles, p95 distance, symmetry) + wire preview; `--auto-features` finds eye/mouth centres in the front ortho view | `--objects Sculpt --budget 3000 --features feats.json` or `--auto-features front_shaded.png --dims dims.json` `--preview sheet.png` `--save` | artist |
| `auto_retopo.py` | low copy of sculpt/scan/AI mesh at a tri budget | `--method quadriflow/decimate/planar` `--tris` | artist |
| `uv_pack.py` | unwrap + pack in px margins; seams from sharp; UV2 lightmap | `--method seams` `--seams-from-sharp 60` `--margin-px` `--lightmap` | artist |
| `texel_density.py` | measure/set px/m and island spread | `--res 2048` `--set 512` | artist |
| `make_lods.py` | Decimate LOD chain `_LOD1..N` | `--ratios 0.45 0.2` (our caps) `--rename` | artist |
| `bake_maps.py` | Cycles bakes high->low or self-bake; curvature; ORM pack | `--maps normal ao curvature` `--extrusion` `--cage` `--margin-px 16` | artist |
| `build_pbr_material.py` | Principled from a texture folder or measured preset; colour spaces | `--textures` `--preset` `--alpha clip` | artist |
| `smart_material.py` | edge wear, grime, dust, rust from curvature/AO (then self-bake) | `--wear --grime --dust` `--curvature-map` | artist |
| `decal.py` | conforming mesh decal 2 mm off the surface (above the 1 mm z-fight test) | `--target --at --image --offset` | artist |
| `gn_builder.py` | node trees (GN/shader/compositor) from JSON; describe socket ids | `--spec` `--describe-types` | artist |
| `kit_check.py` | modular kit: grid footprint, pivots, seam-only open edges, texel density | `--grid 0.5` `--pivot corner` `--fix` | artist |
| `scatter.py` | Poisson scatter by slope/height/mask, instances kept | `--min-distance` `--max-slope` `--seed` `--export-points` | artist |
| `terrain.py` | noise/heightmap terrain, erosion, 16-bit heightmap + splat for Unity Terrain | `--res 257/513/1025` `--export-heightmap .raw` | artist |
| `toon_setup.py` | cel bands, rim, inverted-hull outline, smoothed outline normals | `--bands` `--outline` `--smooth-normals` | artist |
| `groom.py` | hair curves groom and game hair cards + strand atlas | `--surface --mask` `--cards` | artist |
| `garment.py` | garment shell from body region, weight transfer, poke-through check | `--body --group` `--hide-body` `--check` | artist -> animator |
| `turntable.py` | look-dev camera + light rig + orbit for review renders | `--rig studio` `--frames 120` | artist |
| `rigify_build.py` | metarig add/fit, generate, GAME_ deform-only skeleton | `--add basic_human --fit Body --generate --game-skeleton` | animator |
| `bind_mesh.py` | heat weights, proxy fallback, clean + limit influences | `--method auto/proxy` `--limit 4` `--clean 0.01` | animator |
| `rig_check.py` | skeleton + skin validation per profile | `--profile unity` `--limit 4` `--fix` | animator + checker |
| `rig_capture.py` | evidence for humans: screenshot of a SEPARATE GUI Blender (viewport with rig overlay + N-panel rig properties + bone collections) and a GIF of poses; isolated user config, quits itself; never the owner's Blender; opens OFF-SCREEN without focus so it never covers the owner's apps (`--visible` only to debug) | run with system python: `--blender EXE --blend rig.blend --armature RIG --action A --out DIR` `--method window/area/opengl` `--frames 16` `--gif PATH`; face/hand close-up `--focus ORG-head,ORG-jaw --focus-size 0.32` | animator |
| `stress_poses.py` | QA_Stress action (frames 1-50) for deformation review | `--armature` `--clear` | animator |
| `retarget.py` | constraint-free retarget (Mixamo/BVH/Rigify auto map) | `--map auto` `--in-place` `--show-map` | animator |
| `bake_action.py` | control rig -> export skeleton per clip, root motion | `--source --target --root-motion xy` | animator |
| `loop_check.py` | pop/hitch at the loop seam; `--fix` keys first onto last | `--tol-deg 0.5` `--root-motion` | animator |
| `shapekeys.py` | ARKit-52/viseme sets, L/R split, mirror, drivers | `--create arkit` `--split` | animator |
| `export_asset.py` | export + verify file | see Unity override below | artist/animator |
| `batch_process.py` | many files: convert, inventory, run any script per file, shards | `--op report/convert/script` `--shard i/N` | headless only |

## api_index.py and the modifier cookbook (our files, not vendored)
Model memory of modifier/node names drifts between Blender lines. Before writing modelling bpy, pick the
stack from `references/modifier-cookbook.md` (form -> stack -> snippet, every snippet executed by the
test); when a name, enum or default is unclear, ask the running Blender:
```
blender -b --factory-startup -P <dir>/api_index.py -- --out api_index.json --md api_index.md --filter modifiers
```
MCP: `import api_index; d = api_index.run(filter="modifiers")["data"]["modifiers"]; print(d["SCREW"])`
(prints props as `type[enum values]=default`). Filters: `modifiers` (83 types on 5.2.5), `gn` (node
idnames by add-menu category), `ops` (`bpy.ops.mesh/object/sculpt` names, brush asset names). Read the
`.md`, not the JSON, with grep; do not paste it whole into context.
Tests: `blender -b --factory-startup -P tests/blender/test_modifier_recipes.py` (exit 0 = pass; also run
after every Blender upgrade).

## sculpt_brush.py (our script, not vendored)
Use for hand-sculpting forms (brow, nose, folds, jaw) after `sculpt_ops.py remesh=...`. It edits mesh
vertices in numpy: no Sculpt Mode, no `bpy.ops`, same input gives identical positions. Needs a dense
mesh (apply Multires / subdivide / voxel remesh first, about 1 vertex per radius/4); to carry the
detail onto a retopo use `multires_reshape`. Mirrors across the object's LOCAL axis (centre origin).
Stroke keys: `brush` draw|clay|crease|inflate|pinch|smooth|flatten|grab; `points` (world xyz, resampled
every `spacing` x radius, default 0.25) or `curve` (curve object name); `radius` m; `strength` 0..1
(negative subtracts for draw/clay/inflate/crease); `falloff` smooth|sphere|sharp|linear;
`normal_mode` area|vertex; `pinch` (crease); `grab_vector` (grab: single dab at points[0]).
A single point is ONE dab (weak); strength 1 on a stroke is about 0.8 x radius deep, so repeat or
widen. `--mask-group G` limits to vertices in group G (weight scales). Result per stroke: dabs, verts
touched, max/mean displacement; per object: non-manifold edge count before/after.
```
blender -b head.blend -P <dir>/sculpt_brush.py -- --objects Head --strokes strokes.json --symmetry X --save out.blend
strokes.json: [{"brush":"draw","points":[[0.1,-0.9,0.3],[0.5,-0.7,0.3]],"radius":0.14,"strength":0.8},
               {"brush":"crease","points":[[0,-0.95,-0.5],[0.4,-0.8,-0.5]],"radius":0.07,"strength":0.9}]
```
Test: `blender -b --factory-startup -P tests/blender/test_sculpt_brush.py` (exit 0 = pass).

## ref_compare.py (our script, not vendored)
Use on EVERY fix round against reference views (concept sheet crops, approved views): it measures, so you
iterate instead of shipping the first pass. The reference is thresholded against its own border
background (black-on-white, shaded on flat grey, transparent PNG); keep a margin of background around the
subject. The model is ray-cast orthographically (no render). `--axes` names the camera side per view
(defaults: front -Y, side +X, back +Y, left -X, top +Z); image up = world Z (Y for top/bottom).
- `shape` (default, scale unknown): both masks tight-cropped and resampled to one size, so only shape and
  aspect count (`iou`, `aspect_error_pct`). `scale` (`--dims x,y,z` real metres or `--scale m_per_px`):
  true scale anchored at the base centre, adds `size_error_pct` per axis and `centroid_offset_m`.
- Per view: `iou`, `missing_pct` (in the reference, not the model), `extra_pct` (in the model, not the
  reference; both as % of reference area), `centroid_offset`, `worst_regions` (up to 3, bbox in reference
  bbox coords x right / y up, e.g. `missing: upper-left x 0.00-0.40 y 0.76-1.00`).
- Read `<view>_overlay.png` and `compare_sheet.png` with the image viewer: grey = both, RED = missing in
  the model (add or grow), BLUE = extra (cut or shrink). Fix the largest red/blue region, rebuild, rerun;
  stop when every view reaches the project's IoU target (a sheet of unknown scale: about 0.85-0.9).
```
blender -b m.blend -P <dir>/ref_compare.py -- --objects Candidate --views front=f.png side=s.png top=t.png --out out/cmp --dims 1.2,0.6,0.9
```
Silhouette IoU alone can be gamed: a visual hull (intersected extruded silhouettes) scores ~0.98 with no holes,
sockets or ridges. Add shaded (and optionally depth) references, same pixel framing as the view image:
- `--shaded front=fs.png ...`: the model is ray-cast with a fixed rig (ambient + headlight + key from camera
  upper-left, `--light x,y,z` = world direction to the key; 8-ray ambient occlusion so recesses go dark) and only
  STRUCTURE inside the ref mask is compared (correlation of locally normalised intensity and Sobel magnitude).
  Per view: `shade_score` 0..1, `concavity_missing_pct` (dark in ref, flat in model: absent hole/socket),
  `concavity_extra_pct`, `shade_regions` (top 3, same format as `worst_regions`), `<view>_shade_overlay.png`
  (orange ref edges, blue model edges, red outline = missing concavity). Top level: `mean_shade_score`,
  `shade_flags`, one-line `verdict` ("silhouette matches, form does not: ..." when IoU >= 0.95 but
  `shade_score` < `--shade-threshold`, default 0.6). Fix the red outlined regions, not the silhouette.
- `--depth front=h.png [--depth-range near,far] [--depth-invert]`: 0..1 = near..far; `depth_mae` after median
  offset removal, metres in scale mode with `--depth-range`, else relative to the depth range; `<view>_depth_overlay.png`.
- 3/4 reference: `--axes "threequarter=-0.75,1.0,-0.7"` = look direction (camera to model, up +Z); always shape mode
  (orthographic tight-crop, perspective of the sheet ignored, no metric scale).
Limits: shade is a heuristic (a concept render with different light/materials lowers `shade_score`; judge by the
overlays and regions, calibrate on the true-vs-own-render score ~1.0), no perspective, one scale per call, empty-border
images need a margin (transparent PNG is safest for shaded refs). Tests: `blender -b --factory-startup -P
tests/blender/test_ref_compare.py` and `.../test_ref_compare_shading.py`.

## silhouette_fit.py (our script, not vendored)
Use when the FEATURES are right but the PROPORTIONS are off (muzzle too short, ears wrong extent, head too narrow) and
`ref_compare` IoU stalls at 0.85-0.95: instead of hand-tuning SDF parameters per round, it nudges the existing vertices
toward the reference outlines (a sculptor's grab pass). Same views/axes syntax as `ref_compare`; it needs to know where the
reference image sits in the world: `--framing dims.json` (`extent_m` + `bbox_center`, the art_bench inputs), or
`--extent M --center x,y,z`, or `--dims x,y,z` / `--scale` (scale mode; canvas frozen from the start model). Without any of
them it falls back to shape mode (tight-fit to the model bbox: only aspect changes, weakest).
- Per iteration and view: model silhouette (ray-cast) + exact SDF of ref and model masks; rim vertices (projected onto the
  model silhouette edge, normal ~perpendicular to the view) move along their own in-plane outward normal to the ref boundary
  (outward = missing, inward = extra; the nearest-boundary shortcut fails inside thin parts, so it is only a fallback).
  Moves from all views are averaged per world axis with a compact kernel (radius = min(`--radius` x diagonal, `--thin` x local
  thickness); a pair uses the smaller radius, so ears/fins follow only their own rim), the radius shrinks each iteration,
  the displacement FIELD is Laplacian-smoothed `--smooth` passes (never the positions), protect weight and mirror applied,
  then x `--step`; total travel capped by `--max-move` (default 0.2 x diagonal). Stops when mean IoU stops improving (step
  halves on regression, best state restored). Topology and vertex count never change.
- Result: `before`/`after` IoU per view, `log` (per iteration IoU, `max_move_m`, `mean_move_m`, anchors, radius),
  `total_move_m`, `<view>_before/after.png` + `fit_sheet.png` (top row before, bottom after; grey match, red missing, blue
  extra) in `--out`. `silhouette_fit.measure(...)` = IoU only. The base mesh is edited: no vertex-count-changing modifiers,
  `--save` to keep, work on a duplicate to compare.
- Measured on the Suzanne bench (muzzle y x0.6, ears x0.8, width x1.1): IoU front/side/top 0.93/0.85/0.89 -> 0.98/0.98/0.98 in
  ~20 s (2k verts, 256 px), chamfer to the undistorted mesh -48 %, Laplacian-coordinate detail cosine 0.85, eye/brow relief
  ratio 1.13. Limits: silhouettes cannot see depth, so relief inside the outline is only carried along, not restored (the
  nose "ball" on a stretched muzzle stays a ball: fix it with `sculpt_brush`/`polymodel` after the fit and re-run
  `ref_compare --shaded`); front-view `shade_score` is pixel-sensitive and may drop a little (the eyes shift a few px);
  a part absent from the model is not created; ~1.5 s per iteration per 2k vertices (anchors x vertices kernel, chunked).
Test: `blender -b --factory-startup -P tests/blender/test_silhouette_fit.py` (exit 0 = pass; writes a before/after PNG).
```
blender -b head.blend -P <dir>/silhouette_fit.py -- --objects Head --views front=f.png side=s.png top=t.png --framing dims.json --protect-group Eyes --out out/fit --save fitted.blend
```

## Pack rules override script defaults
- Unity FBX: the script presets `unity` (static) / `unity_skeletal` match our measured axis/scale
  (`-Z`, `FBX_SCALE_ALL`; export-verify.md, G-125); the Unity importer must keep
  `bakeAxisConversion = false`. The script lacks our other preset fields (`path_mode="STRIP"`, no
  embedding, deform-only, no leaf bones): pass them with `--set`, or export with the shared preset.
- LOD ratios: `make_lods.py` halves by default (0.5/0.25/0.125); pass our caps (LOD1 <= 45 %, LOD2 <= 20 %).
- Bakes: `bake_maps.py --pack-orm` writes glTF ORM (R=AO G=Rough B=Metal), not the URP/HDRP MaskMap
  the technical-artist contract asks for; output names `T_<n>_N/BC` → rename to `T_<Group>_<Name>_<Map>`.
- UV padding: `uv_pack.py` defaults to 8 px; pass `--margin-px 16` at 2048. QA: treat `qa_check.py`
  n-gon warnings on export meshes as errors.
- Naming/budgets/padding: project specs and `.team/specs/art/tech-art-budget.md` beat script defaults
  (`mesh_stats.py` budgets are generic; `--budget` is a hint, not acceptance).
- The project's own generator scripts stay the source of truth; call pack scripts from them or after
  them, and commit the call (args) with the generator so runs stay reproducible.
- Script fails on a newer Blender → read the error, check references/api-changes-5x.md, patch in the
  project (not the vendored copy), record a lesson.

## Sources
- https://github.com/EL4CTEO/blender-skills (MIT, v1.3.1, commit b1b21df; scripts and their docstrings)
- https://docs.blender.org/manual/en/latest/advanced/command_line/arguments.html
- https://docs.blender.org/api/current/bpy.ops.export_scene.html (FBX options; verify per version)
- Pack lessons G-125, G-126, G-127 (`lessons/technical-artist.md`)
