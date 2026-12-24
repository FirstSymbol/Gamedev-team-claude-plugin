# Pack Blender scripts per art stage: calls, our overrides, gates
Read when: running any modeling/UV/bake/LOD/QA stage with the pack's Blender scripts, or choosing
headless vs live. Script catalogue and run contract: `studio:blender-mcp` (scripts). Vendored from
EL4CTEO/blender-skills (MIT), verified by the author on Blender 5.3; our rules win on conflict.

## Run them
- Dir `S` = the pack scripts folder named in the preloaded blender-mcp SKILL.md table (use the
  absolute path; Blender's Python does not expand env vars). Every script: `run(**kw) -> dict`.
- Headless (default for heavy work: bakes, Quadriflow, CONCAVE packs, LOD chains):
  `python "$S/run_in_blender.py" --timeout 600 --blend in.blend "$S/qa_check.py" -- --objects SM_X --profile game`
  prints only the `@@JSON@@` result (exit 3 on timeout). Git Bash: `MSYS_NO_PATHCONV=1` for `//` paths.
- Live (MCP `execute_blender_code`, one call per message, < ~20 s): re-import every call:
  ```python
  import sys, importlib; sys.path.insert(0, r"<S>"); import qa_check; importlib.reload(qa_check)
  print(qa_check.run(objects=["SM_X"], profile="game"))
  ```
- Scripts touch only the named objects; still archive before replace (`studio:blender-mcp`).
- Changed a constant in a generator → grep the file for a later redefinition and print the value from the running
  build. Changed its shape → run the real package writer once at once: shape-only checks skip its main block.

## Stage → script (with pack overrides)
| Stage | Call | Override / note |
|---|---|---|
| File hygiene | `scene_audit.py` (`--fix purge scale paths` only on own files) | issues empty or explained |
| Hard-surface stack | `apply_stack.py --preset midpoly --width <spec> --cutters ...` | width from the part-class table (hard-surface.md), not the 1 %-of-size default; `--apply --triangulate` only on the export copy |
| Organic base | `sculpt_ops.py --ops remesh=0.02 symmetrize=+X smooth=3` | never Sculpt Mode headless (crashes) |
| Retopo | `auto_retopo.py --method decimate\|planar\|quadriflow --tris N` | rigged → draft only (retopology-lod.md) |
| UV | `uv_pack.py --method seams --seams-from-sharp 60 --res 2048 --margin-px 16` | margin 16 px at 2048, 8 at 1024 (script default 8 is too low at 2k) |
| Texel density | `texel_density.py --res 2048 [--set 512]` | per-island ±15 % rule (uv.md) beats the script's spread ≤ 1.3 |
| Bake | `bake_maps.py --low SM_X --high X_high --maps normal ao curvature id --margin-px 16` | no `--pack-orm` for Unity (glTF ORM ≠ our MaskMap); rename `T_<n>_N/BC/...` → `T_<Group>_<Name>_<Map>` |
| Preview material | `build_pbr_material.py --name M_X --textures //textures --objects SM_X` | preview only; Unity materials are technical-artist's |
| Wear / decals | `smart_material.py --wear 0.3 --grime 0.3 --curvature-map ... --ao-map ...`, `decal.py` | engines: self-bake to textures (texturing-baking.md) |
| LODs | `make_lods.py --objects SM_X --ratios 0.45 0.2 --rename` | our ratios, not 0.5/0.25/0.125 |
| Budget | `mesh_stats.py --budget pc\|console\|mobile` | the brief + tech-art-budget.md are the budget; script tables are hints |
| GN trees | `gn_builder.py --describe <types>`, then `--spec tree.json --apply Obj --set Seed=7` | fixed seeds; spec in geometry-nodes.md |
| Kits / terrain / scatter | `kit_check.py --grid 0.5 --fix`, `terrain.py`, `scatter.py` | environment-kits.md |
| Toon / outline | `toon_setup.py --bands 2 --outline 0.004 --smooth-normals` | stylized-npr.md |
| Hair cards / garments | `groom.py`, `garment.py` | hair-clothing.md |
| QA gate | `qa_check.py --objects <asset parts> --profile game` | pass = no errors; n-gon warnings are errors on the export mesh (pack topology rule) |
| Visual review | `look` live; headless `review_shots.py --mode solid\|wire\|random\|material` | `random` exposes detached parts |
| Presentation | `turntable.py --rig studio --backdrop --frames 120 --lens 85` | orbits camera, asset untouched; set resolution first |
| Export | `studio:blender-mcp` (export-verify) preset | `export_asset.py --preset unity` has the same axes (-Z / FBX_SCALE_ALL, G-125) but not our STRIP/no-embed fields; Unity bake axis conversion OFF |

## Recipe: mid-poly prop (no bake)
1. Blockout at spec scale; gate `ob.dimensions` vs spec (±1 %).
2. UV the blockout before bevels (Bevel/Boolean carry UVs; after bevel no edge is sharp enough to
   auto-seam): `uv_pack.py --method seams --seams-from-sharp 60` → `texel_density.py --set <budget>`.
3. `apply_stack.py --preset midpoly` (keep live), preview material, `qa_check.py` + `look`.
4. `mesh_stats.py` → `make_lods.py` → QA every LOD → export copy (`--apply --triangulate`).

## Recipe: high → low (hero)
1. High (`apply_stack.py --preset subd` or `sculpt_ops.py`) named `X_high`; low via `auto_retopo.py`
   or manual, named `SM_X`; `uv_pack.py --margin-px 16`.
2. Gate: `qa_check.py --profile game` on the low **and** `--profile render` on the high.
3. `bake_maps.py`; curvature/AO → `smart_material.py --curvature-map --ao-map`; self-bake
   basecolor/roughness/metallic; pack per channel contract; `look` in material shading.

## Recipe: AI / downloaded asset intake (after the scan-ai-cleanup.md licence gate)
`scene_audit.py --fix purge scale` → `qa_check.py --profile game` (expect non-manifold, duplicate
verts, inverted islands, floaters, z-fight shells) → `make_lods.py --cleanup` (merge 0.1 mm,
degenerate, loose) → recalc normals / `sculpt_ops.py remesh` for garbage topology →
`auto_retopo.py --method decimate` to budget → `uv_pack.py` → `bake_maps.py --high <original>`.

## qa_check.py reads (profile game)
- Errors: z-fighting, floating parts (islands far from the rest of the asset), inverted and
  inconsistent normals, degenerate faces, unapplied scale, UV problems, bad weights, material faults
  (empty slots, missing files, data maps set to sRGB). Warnings: non-manifold, duplicates, n-gons.
- Pass ALL parts of one asset in one call: islands are "floating" relative to the others.
- `--profile render` for bake sources (inverted = warning). Re-run after every topology change.

## Sources
- https://github.com/EL4CTEO/blender-skills (MIT; scripts, workflow recipes; verified on Blender 5.3 per the author)
- https://docs.blender.org/manual/en/latest/advanced/command_line/arguments.html (background `-b`, `-P`, `--python-exit-code`)
- https://docs.blender.org/api/current/bpy.types.Context.html#bpy.types.Context.temp_override
- Pack lesson G-125 (FBX axis/scale for Unity; `studio:blender-mcp` export-verify)
