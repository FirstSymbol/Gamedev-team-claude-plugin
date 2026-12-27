---
name: blender-mcp
description: "Use when driving Blender via MCP or headless pack scripts - connection fixes, safe live scripts, paid-tool gate, look-verify, FBX export."
---
# Blender MCP (shared knowledge)
Mission: work in the human's live Blender without breaking it; prove every result with numbers and
`look` before anyone reports it. Preloaded by `blender-mcp-artist` and `blender-mcp-animator`.

## Version baseline (as of 2026-12; verify: PyPI mcp-for-blender, `get_addon_status`)
| Piece | Version | Notes |
|---|---|---|
| MCP server | `mcp-for-blender` 2.6.x (repo ahujasid/mcp-for-blender, GPLv3 since 2.4.0) | `claude mcp add blender uvx mcp-for-blender`; tools `mcp__blender__*` |
| Add-on | "Interface: MCP for Blender" (`uvx mcp-for-blender install-addon`) | TCP localhost:9876, no auth |
| Blender | the project's pinned line (5.2 LTS or 5.3) | `blender_version` in `get_addon_status`; bpy from memory → references/versions.md |
| Pack scripts | `${CLAUDE_PLUGIN_ROOT}/skills/blender-mcp/scripts/` (vendored EL4CTEO MIT + ours) | catalogue: references/scripts.md |
- Tools (13): `execute_blender_code`, `look`, `get_scene_info`, `get_addon_status`, `search_assets`,
  `import_asset`, `record_trajectory_feedback`, `disable_telemetry`, and the PAID ones (rule 11).

## Key concepts
- One server process per Claude session, but ONE Blender on port 9876: every agent edits the same
  scene. Commands run on Blender's main thread; the UI freezes while a script runs; 180 s socket limit.
- `execute_blender_code` = fresh namespace per call holding only `bpy`; only `print` output returns.
- Agent access: no `tools:` line = MCP tools inherited; a whitelist without `mcp__blender__*` removes them.
- Source of truth = deterministic generator scripts in git (project folder, e.g. `<blender-tools>/`)
  plus hand-authored layers saved as data (export-verify.md §Hand-authored data); the live scene is a
  preview; FBX only from headless runs.
- Headless = `run_in_blender.py` (low priority, `--timeout`); one process per agent, ≤ 3 light on the
  machine; heavy (Cycles, bake, SDF, big decimate) one at a time.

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
6. Never open/save/revert/new-file the human's `.blend`; backups only with `copy=True`. Pack scripts
   marked headless-only refuse to run live (`_live_guard.py`); never work around the refusal.
7. Archive before replace (rename with `_prev`/`_iterN`, hide); push an undo step.
8. After any timeout or error, re-query with `get_scene_info`; the script may have partly applied.
9. Look up shader nodes by `node.type`, read enum identifiers from `bl_rna` before setting them,
   set material colour on node inputs (`diffuse_color` is viewport-only), use absolute paths (G-127).
10. Every visual claim = numbers from a script + `look`/PNG at stated distance; label WIP until a
    fresh checker passes it (G-079); acceptance numbers come from the checker and the engine (G-126).
11. ANY tool that can spend the human's money or credits needs their explicit go, each time, and
    never for previews: `generate_3d`, `generate_gaussian_world`, `generate_image`, `generate_video`,
    `render_cloud` (a new tool not listed here: read its docstring; cost unclear = treat as paid).
    Imports pass the licence gate (tools.md). Telemetry and add-on settings are the human's.
12. Return every MCP change: scene, collections, object/armature/action names, evidence paths.
13. Prefer a pack script, then a modifier/GN stack (modifier-cookbook.md) or `polymodel.py` chains
    (editmode-cookbook.md), over vertex formulas; unsure of a name: `api_index.py`, don't recall.
    Pass explicit `objects=`; pack rules (Unity FBX axis, LOD caps) override script defaults.
14. Geometry changed → `qa_check.py` (profile `game`) passes before any handoff; rigs add `rig_check.py`.
Shape disputed → `studio:shape-outline` (ask the human first). Motion → `studio:motion-atlas`.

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
- references/connection.md — a call fails, tools missing, MCP/add-on change, before opening or closing Blender.
- references/tools.md — before the first `execute_blender_code`/`look`/asset/paid call in a task.
- references/export-verify.md — live push, FBX export, hand-authored data, headless facts, reporting.
- references/bpy-performance.md — loops over >10k elements, near the time limit, bulk builds.
- references/scripts.md — before running any pack script (catalogue).
- references/scripts-reference-tools.md — ref_measure, cam_match, ref_project, model_card, plan/verify.
- references/scripts-organic-tools.md — sculpt, face, retopo, shape_scan, template_fit, shell_cut, pose.
- references/reading-references.md — a photo must become shape, mm, materials and light.
- references/look-shots.md — judge a textured asset in fixed lights.
- references/joint-placement.md, references/skin-weights.md — joints first, then weights; both judged by script.
- references/gait-data.md — walk, run, attack, idle by numbers.
- references/clip-quality.md — before a clip leaves Blender or "looks wrong".
- references/design-sketch.md — no approved blueprint yet.
- references/modifier-cookbook.md — modelling a form by script: form → stack → tested snippet.
- references/editmode-cookbook.md — box/poly modelling with `polymodel.py` chains.
- references/face-sculpt-recipes.md — face relief with `face_features.py`.
- references/versions.md — bpy from memory, a new Blender line.
- references/api-changes-5x.md — AttributeError/KeyError/enum error, porting a 4.x snippet.
- references/expert-loop.md — multi-stage plans, review sheets, fix rounds, delivery gate.
