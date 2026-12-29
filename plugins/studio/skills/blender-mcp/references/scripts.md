# Pack bpy scripts: catalogue, contract, live vs headless
Read when: before running any pack script (QA, bake, LOD, UV, rig, clip, export, reference tools),
or choosing between a pack script and a hand-written one.

`<scripts>` = the scripts folder named in the blender-mcp SKILL.md version table (references do not
expand plugin variables): resolve it to an absolute, forward-slash path before passing it to Blender.
Vendored: EL4CTEO/blender-skills v1.3.1 (MIT, `VENDORED.md`); ours are marked *ours*. Target:
Blender 5.2 LTS+, verified on 5.3. Details per tool: scripts-reference-tools.md,
scripts-organic-tools.md, design-sketch.md; history and bench numbers live in each script's docstring.

## Contract
- Python: `run(**kw) -> dict`; CLI flags after `--` mirror the kwargs (`--max-tris` = `max_tris`).
- Headless (preferred for anything heavy, and for every FBX):
  `python <scripts>/run_in_blender.py --blend in.blend [--timeout 300] <scripts>/qa_check.py -- --objects SM_Crate --profile game`
  prints only the `@@JSON@@` result; exit 0 ok, 1 script error, 2 no Blender, 3 timeout (tree killed).
  Blender search: `$BLENDER_EXE` > PATH > install dirs > Steam libraries; `--which` prints the pick.
  Blender runs below normal priority; one process per agent, heavy ones one at a time on the machine (G-429: never wait on a hung run).
- Live (MCP `execute_blender_code`, fresh namespace each call, so re-import every call):
  ```python
  import sys, importlib; d = r"<scripts>"
  sys.path.insert(0, d) if d not in sys.path else None
  import qa_check; importlib.reload(qa_check); print(qa_check.run(objects=["SM_Crate"], profile="game"))
  ```
  `reload` only after the file changed. Print the dict or a slice; never dump full metrics.
- Scratch/caches: `$STUDIO_SCRATCH`, else the OS temp dir (`run_in_blender.scratch_dir`).
- Git Bash on Windows: MSYS rewrites `//out.png`; prefix `MSYS_NO_PATHCONV=1` or pass absolute paths.

## Live-scene safety (rules 6-7 of the SKILL still win)
- `_live_guard.py` makes headless-only paths REFUSE inside the live Blender (`LiveBlenderRefused`):
  opening/resetting files, saving without `copy=True`, clearing the scene. Run those headless.
- `--save` / `save=` writes a .blend: headless copies only, never the human's file.
- Live runs: pass `objects=[...]` of YOUR prefixed datablocks; never rely on "selected/visible".
- Never live: rows marked **H** below; `scene_audit.py` with `fix=` (purges foreign data);
  `make_lods`/`auto_retopo`/`bake_maps` on dense meshes (> ~20 s).
- Reversible layer scripts (`smart_material.py`, `toon_setup.py`) have `--remove`; still archive first.
- Script numbers are maker evidence; the checker reruns them (G-126).

## Catalogue (H = headless only; L = live OK with explicit `objects=`)
| Script | Use for | Mode | Owner |
|---|---|---|---|
| `build_log.py` *ours* | action log with times + fair GPU queue for several agents; wraps any command | host | any |
| `env_report.py` | version, engines, GPU, add-ons, units; first headless call | H/L | any |
| `scene_audit.py` | units, transforms, naming, orphans, paths; `--fix` only headless | L report | any |
| `qa_check.py` | QA gate: z-fight, floating, normals, manifold, scale, UVs, weights | L | maker + checker |
| `review_shots.py` | contact sheet: solid/wire/material/zebra/raking, `--compare` A/B | H | maker + checker |
| `mesh_stats.py` | tris/verts, slots, texture VRAM vs a budget hint | L | artist |
| `apply_stack.py` | hard-surface booleans, bevel, weighted normal | L | artist |
| `sculpt_ops.py` | remesh/symmetrize/multires/smooth without Sculpt Mode | H | artist |
| `sculpt_brush.py` *ours* | deterministic numpy brushes along strokes | L small / H | artist |
| `polymodel.py` *ours* | edit-mode chains: inset, extrude, bevel, bridge, spin, grid fill | L | artist |
| `api_index.py` *ours* | this Blender's modifier/GN/op names and enums | H/L | any |
| `face_features.py` *ours* | stylised face relief from measured centres | H | artist |
| `ref_compare.py` *ours* | model vs ref views: IoU, missing/extra, shading, overlays | H | artist |
| `silhouette_fit.py` *ours* | pull an existing mesh's proportions to ref silhouettes | H | artist |
| `ref_intake.py` / `ref_measure.py` *ours* | refs → calibrated pack → mm spec (no bpy) | host | artist |
| `ref_look.py` *ours* | photo → crops, palette, key light, repeat size, lengths in mm (reading-references.md; no bpy) | host | artist, art roles |
| `cam_match.py` *ours* | camera of a perspective ref; `--blend` writes a camera file | host / H | artist |
| `ref_project.py` *ours* | visual hull, contours in mm, ref lines → curves | H (own Blender) | artist |
| `model_card.py` *ours* | parts, prims, proportions of any mesh; compare to a plan | H | artist |
| `plan.py` / `plan_build.py` / `verify.py` *ours* | plan → build → one-call verify, stall rule | host / H | artist |
| `design_sketch.py` *ours* | spec → blueprint, ROM checks, variants, knee study | host | artist + owner |
| `sketch_sheet.py` *ours* | colour/joint concept sheet on a humanoid base body | host + H | artist + owner |
| `shade_refine.py` *ours* | relief from shaded refs (shape-from-shading) | H | artist |
| `rim_relax.py` *ours* | relax false rims before shade_refine | H | artist |
| `loop_retopo.py` *ours* | retopo with eye/mouth loops for deforming heads | H | artist |
| `auto_retopo.py` | low copy at a tri budget (QuadriFlow/decimate) | H | artist |
| `shape_scan.py` *ours* | curvature features, folds, pins; `diff` two meshes | H | artist |
| `template_fit.py` *ours* | humanoid vs base body: per-region mm, proportions apart | H (arrays: L) | artist |
| `shape_card.py` *ours* | humanoid torso shape numbers; compare, fit | H | artist |
| `defect_doctor.py` / `taste_log.py` *ours* | ranked defects + fix recipes; owner verdict log | host | artist + checker |
| `shell_cut.py` *ours* | clean analytic cut of a dense skin into parts | H / L (`out=` safe) | artist |
| `pose_check.py` *ours* | joint ROM sweep: penetration, gaps, strain, volume loss | H | animator |
| `uv_pack.py` | unwrap + pack in px margins; UV2 lightmap | L | artist |
| `texel_density.py` | measure/set px/m | L | artist |
| `make_lods.py` | decimate LOD chain `_LOD1..N` (pass our caps) | H | artist |
| `bake_set.py` *ours* | high→low for a whole asset: measured ray per texel, no ghosts, 16-bit masters, cache for surface_author | H | artist |
| `bake_check.py` *ours* | grades a normal map from any baker: faults by part, cause and fix, picture sheet | H | maker + checker |
| `surface_author.py` *ours* | baked asset + JSON spec → BaseColor, Normal, MaskMap with wear from causes | host / H | artist |
| `pbr_check.py` *ours* | texture set against measured materials: metal, gloss, colour, channels, seams | host / H | maker + checker |
| `cc0_fetch.py` *ours* | find and download CC0 scans, HDRIs, models with their real size | host | artist |
| `scene_check.py` *ours* | finished room: things with no real surface, plain boxes, opaque glass, scans that end on a ruler line, curves with corners, things in the air; drawn on the render | L / H | maker + checker |
| `look_shots.py` *ours* | standard pictures of a textured asset: three lights, macro, one map at a time (look-shots.md) | H | maker + checker |
| `bake_maps.py` | Cycles bakes: node tree → image, multires, vertex colours, ORM pack | H | artist |
| `build_pbr_material.py` | Principled from a texture folder or preset | L | artist |
| `smart_material.py` | live preview of edge wear, grime, dust, rust; finals: `surface_author.py` | L | artist |
| `decal.py` | conforming mesh decal 2 mm off the surface | L | artist |
| `gn_builder.py` | node trees from JSON; socket ids | L | artist |
| `kit_check.py` | modular kit grid, pivots, seam-only open edges | L | artist |
| `scatter.py` | Poisson scatter by slope/height/mask, fixed seeds | L | artist |
| `terrain.py` | noise/heightmap terrain, 16-bit heightmap + splat | H | artist |
| `toon_setup.py` | cel bands, rim, inverted-hull outline | L | artist |
| `groom.py` / `garment.py` | hair cards + atlas; garment shell + poke-through check | H | artist → animator |
| `turntable.py` | camera + light rig + orbit for review renders | H | artist |
| `rigify_build.py` | metarig, generate, GAME_ deform-only skeleton | H | animator |
| `joint_place.py` *ours* | bare humanoid mesh → proposed joints, hinge axes, X-ray picture (joint-placement.md) | H | animator |
| `joint_check.py` *ours* | armature vs mesh: wrong joint, value, limit, millimetres to move | H (small: L) | animator + checker |
| `skin_weights.py` *ours* | weights by distance inside the body, one band per joint, at most 4 influences (skin-weights.md) | H | animator |
| `skin_check.py` *ours* | bends and twists every bone: volume, stretch, tears, stray skin per joint | H | animator + checker |
| `bind_mesh.py` | heat weights, proxy fallback, limit influences: quick draft, tentacles and tails | H | animator |
| `rig_check.py` | skeleton + skin validation per profile | L | animator + checker |
| `rig_capture.py` *ours* | screenshot + GIF from a SEPARATE off-screen GUI Blender | own process | animator |
| `stress_poses.py` / `retarget.py` / `bake_action.py` | QA poses; retarget; control → export skeleton | H | animator |
| `atlas_clip.py` *ours* | a recording (atlas, BVH, animated armature) onto any humanoid rig, feet planted; lives in `studio:motion-atlas` | H | animator |
| `gait_clip.py` *ours* | walk or run at a given speed from measured joint curves, feet planted by IK (gait-data.md) | H | animator |
| `clip_check.py` *ours* | clip faults by frame and bone: foot slide, floor, hinges, pops, jumps, seam, balance, gait (clip-quality.md) | L / H with `--file` | animator + checker |
| `clip_sheet.py` *ours* | picture sheet and true-speed GIF of a clip: views, silhouettes, arcs, close-ups of the worst places, graphs | H | animator + checker |
| `loop_check.py` / `shapekeys.py` | loop seam pops, seam fix; ARKit/viseme sets | L | animator |
| `export_asset.py` | export + verify file (pack preset overrides below) | H | artist/animator |
| `batch_process.py` | many files: convert, inventory, run a script per file | H | any |

## Pack rules override script defaults
- Unity FBX: presets `unity` / `unity_skeletal` match our axis/scale (`-Z`, `FBX_SCALE_ALL`;
  export-verify.md, G-125); Unity keeps `bakeAxisConversion = false`. Add `path_mode="STRIP"`, no
  embedding, deform-only, no leaf bones with `--set`, or export with the shared preset.
- LOD ratios: `make_lods.py` halves by default; pass our caps (LOD1 <= 45 %, LOD2 <= 20 %).
- Bakes: `bake_set.py` + `surface_author.py` write our names and MaskMap. `bake_maps.py --pack-orm` writes glTF ORM,
  not the MaskMap; rename its outputs `T_<n>_N/BC` → `T_<Group>_<Name>_<Map>`.
- Look check in Unity: `run_parity.py` (technical-artist `scripts/look-parity/`, look-parity.md); plan checks of levels:
  `layout.py`, `level_metrics.py` (level-designer `scripts/`, layout-checks.md).
- UV padding: `uv_pack.py` defaults to 8 px; `--margin-px 16` at 2048. N-gon warnings on export
  meshes count as errors.
- Project specs and `.team/specs/art/tech-art-budget.md` beat script defaults (`--budget` is a hint).
- The project's generators stay the source of truth: call pack scripts from them, commit the args.
- Script fails on a newer Blender → api-changes-5x.md, patch in the project (not the vendored
  copy), record a lesson.

## Tests
`python tests/blender/test_live_guard.py` (no Blender: live refusal, copy=True, no machine paths);
per script `blender -b --factory-startup -P tests/blender/test_<script>.py` (exit 0 = pass; owner-only
data sets are opt-in by env var and skipped when absent).

## Sources
- https://github.com/EL4CTEO/blender-skills (MIT, v1.3.1, commit b1b21df; scripts and their docstrings)
- https://docs.blender.org/manual/en/latest/advanced/command_line/arguments.html
- https://docs.blender.org/api/current/bpy.ops.export_scene.html (FBX options; verify per version)
- Pack lessons G-125, G-126, G-127, G-429
