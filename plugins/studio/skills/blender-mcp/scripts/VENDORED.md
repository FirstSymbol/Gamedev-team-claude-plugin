# Vendored scripts
- Upstream: https://github.com/EL4CTEO/blender-skills (MIT, see LICENSE-blender-agent-skills.txt)
- Version: plugin 1.3.1, commit b1b21dfb73bc40b874ebf2aa12645931bfed3523 (2026-11-14)
- Copied verbatim except one local safety patch: `batch_process.load()` calls
  `_live_guard.require_background()` first (it opens/resets files, which would replace the human's
  live session under MCP). Re-apply it after an update. `_bpyx.py` from `shared/`; every other file from
  `skills/<skill>/scripts/`. Docstrings mention upstream skill names/paths (e.g.
  `skills/blender-asset-qa/scripts/qa_check.py`, `blender-rendering/render_batch.py`): here all
  scripts sit in this one folder; `render_batch.py` was not vendored.
- Not vendored (out of scope for Unity game assets): render_batch, scene_mood, precipitation,
  surface_weather, lightning, vse_edit, track_camera, sim_setup.
- Usage and pack overrides (Unity FBX axis, LOD ratios): `../references/scripts.md`.
- Update: re-clone upstream, diff against this folder, copy changed files verbatim, bump the commit
  above, rerun the pack validator, and re-read the changed docstrings into references/scripts.md.
  Never patch a copy in place (the safety patch above is the one exception); project-specific
  fixes go in the project's tools folder.
