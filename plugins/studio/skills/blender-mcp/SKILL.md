---
name: blender-mcp
description: Shared Blender MCP knowledge - live Blender connection, failure fixes, tool choice, safe idempotent scripts, archive-before-replace, look-verify, headless FBX export.
---
# Blender MCP (shared knowledge)
Mission: work in the human's live Blender through MCP without breaking it, and prove every result
with numbers and `look` before anyone reports it. Preloaded by `blender-mcp-artist` and
`blender-mcp-animator`; any other role driving Blender links here.

## Version baseline (as of 2026-11)
| Piece | Version | Notes |
|---|---|---|
| MCP server | `mcp-for-blender` 2.2.x on PyPI (formerly `blender-mcp`, repo ahujasid/blender-mcp) | `claude mcp add blender uvx mcp-for-blender`; tools appear as `mcp__blender__*` (verify: server name in `/mcp`) |
| Add-on | "Interface: MCP for Blender" (`uvx mcp-for-blender install-addon`) | TCP localhost:9876, no auth; protocol checked by `get_addon_status` |
| Blender | 5.x; use the project's pinned line (verify: `blender_version` in `get_addon_status`) | 4.4+ slotted actions; 4.1+ no Auto Smooth; `generate_gaussian_world` needs 5.3+ |
| Pack scripts | 43 bpy tools in `${CLAUDE_PLUGIN_ROOT}/skills/blender-mcp/scripts/` (34 from EL4CTEO/blender-skills 1.3.1, MIT, + our `sculpt_brush.py`, `ref_compare.py`, `silhouette_fit.py`, `shade_refine.py`, `face_features.py`, `api_index.py`, `polymodel.py`, `loop_retopo.py`, `rig_capture.py`) | QA, bake, LOD, UV, rig, clips, export; `run(**kw) -> dict` live or headless |
- Tools: `execute_blender_code`, `look`, `get_scene_info`, `get_addon_status`, `search_assets`,
  `import_asset`, `generate_3d`, `generate_gaussian_world`, `record_trajectory_feedback`, `disable_telemetry`.

## Key concepts
- One server process per Claude session, but ONE Blender on port 9876: every agent edits the same
  scene. Commands run on Blender's main thread; the UI freezes while a script runs; 180 s socket limit.
- `execute_blender_code` = fresh namespace per call holding only `bpy`; only `print` output returns.
- Agent access: a plugin agent without a `tools:` line inherits MCP tools; a whitelist without
  `mcp__blender__*` removes them. MCP tools are deferred: load schemas with ToolSearch first.
- Source of truth = deterministic generator scripts in git (project folder, e.g. `<blender-tools>/`);
  the live scene is a preview. FBX comes from headless runs, never from the live scene.

## Rules that always apply
1. Load `mcp__blender__*` schemas with ToolSearch in ONE batched query. Not found → not wired:
   references/connection.md §Availability; never improvise with Bash.
2. `get_addon_status` once: `up_to_date`, protocol match, Blender version. "Could not connect" →
   connection.md §Fix table; never retry in a loop.
3. `get_scene_info(fields=["settings"])`, then `query="<prefix>"`: confirm file, scene and what is
   yours. Foreign datablocks are read-only.
4. One Blender MCP call per message, never two in parallel (the socket drops and status reads as a
   fake mismatch). One live-Blender driver at a time across agents; others work headless.
5. Small idempotent scripts (references/tools.md §Safe script): one concern, < ~20 s, prints
   <= ~40 lines of aggregates. Long work (SDF eval, bakes, big decimates) → headless.
6. Never open/save/revert/new-file the human's `.blend`; only a backup copy to the OS temp dir
   (`save_as_mainfile(..., copy=True)`). Touch only your prefixed datablocks.
7. Archive before replace (rename with `_prev`/`_iterN`, hide); push an undo step.
8. After any timeout or error, re-query with `get_scene_info`; the script may have partly applied.
9. Look up shader nodes by `node.type`, read enum identifiers from `bl_rna` before setting them,
   set material colour on node inputs (`diffuse_color` is viewport-only), use absolute paths (G-127).
10. Every visual claim = numbers from a script + `look`/PNG at stated distance; label WIP until a
    fresh checker passes it (G-079); acceptance numbers come from the checker and the engine (G-126).
11. Asset imports pass the licence gate (tools.md); `generate_3d`/`generate_gaussian_world` may spend
    the human's credit: explicit go each time. Telemetry and add-on settings are the human's.
12. Return every MCP change: scene, collections, object/armature/action names, evidence paths.
13. Prefer a pack script, then a modifier/GN stack (modifier-cookbook.md) or `polymodel.py` edit-mode
    chains (editmode-cookbook.md), over vertex formulas; unsure of a modifier/node/op name: `api_index.py`, don't recall. Pass explicit
    `objects=`, never `save=` on the human's file; pack rules (Unity FBX axis, LOD caps) override its defaults.
14. Geometry changed → `qa_check.py` (profile `game`) passes before any handoff; rigs add `rig_check.py`.

## Who does what
| Concern | Owner |
|---|---|
| Mesh, UV, bakes, Blender materials, static FBX | blender-mcp-artist |
| Armature, weights, constraints, actions, animated FBX | blender-mcp-animator |
| Paid Tripo web creature generation (owner's Chrome) | tripo-creature-artist |
| Unity import settings, URP materials/shaders, VFX, budgets | technical-artist |
| Animator Controller, events in code, runtime IK | unity-developer |
| Style, briefs, look acceptance | art-director |
| MCP config, add-on install/update, paid generation, telemetry | the human (give exact steps) |

## References (read on demand)
- references/connection.md — session start if any call fails, times out or tools are missing;
  after an MCP/add-on change; before opening or closing Blender.
- references/tools.md — before the first `execute_blender_code`/`look`/asset call in a task.
- references/export-verify.md — before a live push, an FBX export, or reporting any visual result.
- references/bpy-performance.md — script loops over >10k verts/loops/keys, nears the time limit,
  builds meshes/F-curves in bulk, or reads modifier/Geometry Nodes results.
- references/scripts.md — before running any pack script or writing bpy that one already covers.
- references/design-sketch.md — no approved blueprint yet: spec → blueprint, variants, ROM/knee study.
- references/modifier-cookbook.md — before modelling any form by script (lathe, mirror, shell, chain,
  boolean cuts, rock, retopo, multires, bend, scatter, cleanup): form -> stack -> tested snippet.
- references/editmode-cookbook.md — box/poly modelling with `polymodel.py` (inset, extrude, bevel,
  bridge, loop cut, spin, grid fill): panels, bolts, handles, lathe, holes, topology hygiene.
- references/face-sculpt-recipes.md — face relief (sockets, rims, brow, nose, mouth, ear cups) with `face_features.py`.
- references/api-changes-5x.md — AttributeError/KeyError/enum error, porting a 4.x snippet, new Blender line.
- references/expert-loop.md — planning a multi-stage asset, a non-trivial bpy script, review sheets,
  a fix round against a review or reference, the delivery gate before handoff, or headless-vs-live
  capability questions.
