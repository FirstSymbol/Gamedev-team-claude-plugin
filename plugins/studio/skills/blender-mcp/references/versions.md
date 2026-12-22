# Blender version baseline, current vs old bpy patterns, run proof
Read when: writing bpy from memory, before the first script on a Blender line new to you, or when a
remembered name fails. Naming the version does not stop old APIs; the pairs below and the running
build do. Full rename list: api-changes-5x.md.

## Version record (CCGS style)
| Field | Value |
|---|---|
| Pack baseline (pinned) | the project's line: 5.2 LTS or 5.3 stable |
| Latest seen | 5.3.1 stable (2026-12-08); 5.2.6 LTS (2026-12-15); 4.5.18 LTS; 5.4 in alpha; `mcp-for-blender` 2.6.7 (PyPI, 2026-12-16) |
| Installed | NOT DETERMINED per machine: `get_addon_status` → `blender_version` (live), `env_report.py` (headless) |
| Last docs verified | 2026-12-16 (release notes index, download.blender.org, PyPI) |
| LLM knowledge cutoff | NOT DETERMINED for the running model: read it from your system prompt; every release after it is a gap |
| Support | 5.2 LTS to July 2028; 4.5 LTS to July 2027; 5.3 until 5.4 ships; 4.2 LTS ended July 2026 |
NOT DETERMINED means the gap is unknown, not absent: verify before relying on memory.
Live and headless Blender can differ (two installs): check both versions before comparing results.

## Current pattern vs old pattern (where models most often emit stale bpy)
| Area | Old (do not write) | Current | Since |
|---|---|---|---|
| Render engine | `scene.render.engine = "BLENDER_EEVEE_NEXT"` | `"BLENDER_EEVEE"`; read valid ids from `bl_rna`, assign in `try/except TypeError` | 5.0 |
| Drawing | `import bgl` | `gpu` module (`gpu.shader`, `gpu.state`); `gpu.init()` first in `--background` | bgl gone 5.0; init 5.2 |
| Smoothing | `mesh.use_auto_smooth`, `auto_smooth_angle`, `calc_normals_split()` | `shade_smooth_by_angle(angle=)` or Smooth by Angle modifier; `mesh.corner_normals` | 4.1 |
| Keyframes | `action.fcurves.new(...)`, `action.groups` | channelbag per slot: `anim_utils.action_ensure_channelbag_for_slot(action, slot).fcurves`; set `animation_data.action_slot` | slots 4.4; old API removed 5.0 |
| Node groups | `ng.inputs.new()` / `ng.outputs.new()` | `ng.interface.new_socket(name, in_out='INPUT', socket_type=...)` | 4.0 |
| Principled BSDF | sockets `Specular`, `Emission`, `Subsurface`, `Transmission` | `Specular IOR Level`, `Emission Color` (+ `Emission Strength` > 0), `Subsurface Weight`, `Transmission Weight` | 4.0 |
| Material setup | `material.use_nodes = True`; `blend_method`, `shadow_method` | new materials already have nodes; `surface_render_method` (`DITHERED`/`BLENDED`) | use_nodes deprecated 5.0; 4.2 |
| Bones | `armature.layers`, bone groups | bone collections: `arm.collections.new()`, `bcoll.assign(bone)`, `bone.color.palette` | 4.0 |
| Compositor | `scene.use_nodes`, `scene.node_tree` | `scene.compositing_node_group` | 5.0 |
| Sculpt brushes | `brush.sculpt_tool`, assigning `tool_settings.sculpt.brush` | `brush.sculpt_brush_type`; brushes are assets (`bpy.ops.brush.asset_activate`) | 4.3-5.0 |
On 4.5 LTS keep what compiles there (e.g. `BLENDER_EEVEE_NEXT`); never hardcode either id.

## Verify on the target version (before claiming "works")
1. Version: live `get_addon_status`; headless `env_report.py` (scripts path in `studio:blender-mcp` SKILL.md).
2. Names from this build, not memory: `api_index.py`, `T.bl_rna.properties.keys()`, enum identifiers
   from `bl_rna`, `hasattr` before setting; docs for the line at `docs.blender.org/api/<major.minor>/`.
3. Run: live → one small idempotent script that prints the proof (tools.md §Safe script); headless →
   `run_in_blender.py`, or `blender --background --factory-startup --python-exit-code 1 --python <x.py>`;
   pass = exit code 0 and no `Traceback`, `AttributeError` or `KeyError` in the output.
4. Result: `qa_check.py` (and `rig_check.py` for rigs) plus `look`, per SKILL.md rules 10 and 14.

## Sources
- Blender release notes index (5.3 stable 2026-11-10, 5.2 LTS to July 2028, 4.5 LTS to July 2027, 5.4 alpha) https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/index.md
- Blender downloads, 5.3.x patch list (5.3.1, 2026-12-08) https://download.blender.org/release/Blender5.3/
- Blender downloads, 5.2.x patch list (5.2.6, 2026-12-15) https://download.blender.org/release/Blender5.2/
- PyPI mcp-for-blender (2.6.7, 2026-12-16) https://pypi.org/project/mcp-for-blender/
- Blender Python API, slotted actions and channelbags https://docs.blender.org/api/current/bpy.types.Action.html
- CCGS VERSION.md (record format) https://github.com/Donchitos/Claude-Code-Game-Studios/blob/main/docs/engine-reference/unity/VERSION.md
