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
| `review_shots.py` | contact sheet when `look` is unavailable (headless Workbench) | `--mode solid/random/wire/material` `--views` | maker + checker |
| `mesh_stats.py` | tris/verts, slots, texture VRAM vs a budget | `--budget mobile/pc/console/vr/web` | artist |
| `apply_stack.py` | hard-surface stack: booleans, bevel, weighted normal | `--preset midpoly` `--cutters` `--solver EXACT/MANIFOLD` | artist |
| `sculpt_ops.py` | headless remesh/symmetrize/multires/inflate/noise/smooth (Sculpt Mode crashes in `-b`) | `--ops remesh=0.02 smooth=5` | artist |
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
| `stress_poses.py` | QA_Stress action (frames 1-50) for deformation review | `--armature` `--clear` | animator |
| `retarget.py` | constraint-free retarget (Mixamo/BVH/Rigify auto map) | `--map auto` `--in-place` `--show-map` | animator |
| `bake_action.py` | control rig -> export skeleton per clip, root motion | `--source --target --root-motion xy` | animator |
| `loop_check.py` | pop/hitch at the loop seam; `--fix` keys first onto last | `--tol-deg 0.5` `--root-motion` | animator |
| `shapekeys.py` | ARKit-52/viseme sets, L/R split, mirror, drivers | `--create arkit` `--split` | animator |
| `export_asset.py` | export + verify file | see Unity override below | artist/animator |
| `batch_process.py` | many files: convert, inventory, run any script per file, shards | `--op report/convert/script` `--shard i/N` | headless only |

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
