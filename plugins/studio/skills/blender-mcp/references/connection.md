# Blender MCP: wiring, checks, failure modes
Read when: session start, any `mcp__blender__*` error/timeout, tools missing, after a config/add-on
change, or before opening/closing Blender.

## How it is wired (server 2.6.x as of 2026-12, add-on "MCP for Blender"; verify against installed files)
```
Claude Code session --stdio--> MCP server `uvx mcp-for-blender` (one process per Claude session)
                                  \--TCP localhost:9876--> Blender add-on "MCP for Blender"
                                                           (socket thread -> queue -> main-thread timer -> exec)
```
- Client config: `claude mcp add blender uvx mcp-for-blender` (user or project scope). GUI clients
  without uv on PATH need the absolute `uvx` path. Describe the config by structure only; never print
  or copy `~/.claude.json` (it holds other servers' tokens).
- Add-on: installed by `uvx mcp-for-blender install-addon` (`addon-paths` lists targets, env
  `BLENDERMCP_ADDONS_DIR` overrides). Enable "Interface: MCP for Blender" in Preferences → Add-ons;
  sidebar 3D Viewport → `N` → tab "MCP for Blender" → Start MCP Server. Auto-start on file load unless
  the port is taken (verify: add-on prefs). Installed per Blender version folder: a new Blender line
  needs a new install.
- Host/port: `BLENDER_HOST` (localhost), `BLENDER_PORT` (9876); CLI `--host/--port` override env.
  No auth or encryption: keep it on localhost (SSH tunnel for remote).
- Optional env: `BLENDER_MCP_SAFE_MODE=1` (off by default) blocks direct file I/O (`open()`), other
  programs, network and persistent code; modelling, materials, rendering, saving and import/export
  still work, and a blocked script returns the reason (as of 2026-12; verify: README). Pack scripts that
  write their own files (PNG sheets, JSON) need safe mode off or a headless run. `DISABLE_TELEMETRY=true`.
- Handshake: `get_addon_status` reports `up_to_date`, `protocol_version` vs expected,
  `blender_version`, libraries/generators on/off, telemetry consent, update command.
- Execution: each command is queued and run on Blender's MAIN thread by a short timer; the human's UI
  is frozen while it runs. Socket timeout 180 s per response (verify: server source); calls from one
  session are serialized by a lock, so a slow call blocks all later calls.
- `execute_blender_code` runs `exec(code, {"bpy": bpy})`: import bmesh/mathutils/numpy yourself; no
  variables survive between calls; only stdout returns. Errors return `exception_type/message/
  traceback` with line numbers into your code.
- Connection is lazy: if Blender was closed at session start, the first call after the add-on server
  starts connects. No Claude restart needed.

## Availability in agents
- Plugin and project agents inherit MCP tools when `tools:` is omitted (`disallowedTools` still
  applies). A `tools:` whitelist must list `mcp__blender__*` explicitly or the tools are gone.
- Background subagents keep every MCP tool but lose most built-ins (Read/Grep/Glob/Bash/Edit/Write/
  WebFetch/Skill/ToolSearch remain). Fine for Blender work.
- MCP tools are deferred: load schemas with ToolSearch (one batched query) before the first call.
- All sessions talk to the ONE Blender on 9876: parallel agents interleave edits in one scene.
  Rule: one live-Blender driver at a time; other agents work headless (`blender -b`).

## Fix table (symptom → cause → fix)
| Symptom | Likely cause | Fix |
|---|---|---|
| `Could not connect to Blender. Make sure the Blender addon is running.` | Blender closed, add-on server not started, or add-on disabled | Ask the human: open Blender, `N` → "MCP for Blender" → Start MCP Server; no tab → enable the add-on in Preferences. Then `get_addon_status`. |
| Connects, but wrong `blender_version` or unknown scene | another Blender instance owns 9876 (auto-start skips a busy port) | `get_scene_info(fields=["settings"])` file line; ask the human to stop the server in the wrong instance. |
| `Addon handshake failed: Connection to Blender lost: [WinError 10053]` and/or `up_to_date: false` with null fields | two Blender MCP calls sent in the same message collided on the socket | Not a version mismatch. Re-run the call alone; one Blender MCP call per message. |
| `up_to_date: false` / protocol mismatch | server updated, add-on old (or reverse) | Human runs `uvx mcp-for-blender install-addon`, toggles the add-on or restarts Blender, Start MCP Server. Stale uv cache: `uv cache clean mcp-for-blender blender-mcp && uvx --refresh mcp-for-blender`. |
| Timeout after ~180 s ("Socket timeout while waiting for response") | script too long (bake, decimate, big loops) or Blender stuck in a modal dialog | Do not resend: Blender may still apply it. Wait, `get_scene_info`, then split (< ~20 s per call) or go headless. |
| `ModuleNotFoundError: No module named 'scipy'` | Blender bundles numpy, not scipy | Rewrite with numpy; never pip-install into the human's Blender. |
| Old geometry/material after editing a shared repo module | module cached in Blender's `sys.modules` | `importlib.reload` it, or `exec(open(path).read())` the push script. |
| `mcp__blender__*` not found | schemas not loaded, `tools:` whitelist, or server failed to start | ToolSearch first; then agent frontmatter; else the human runs `/mcp`. |
| `spawn uvx ENOENT` | GUI client without uv on PATH | Absolute uvx path in config (`where uvx`/`which uvx`), full client restart. |
| Freeze during Poly Haven import | downloads run on the main thread | `resolution="1k"`/`"2k"`. |
| Poly Pizza Cloudflare challenge | datacenter/VPN IP | Retry later or the human imports the `.glb` by hand. |
| Huge tool output, context bloat | printing meshes, `look` at 2000 px | Print aggregates; `max_size` 512-768; one composite `look`. |

## After config or add-on changes
- Client config edits apply after the human reconnects (`/mcp`) or restarts Claude Code.
- Add-on update: toggle the add-on or restart Blender, then Start MCP Server.
- Opening another `.blend` re-triggers auto-start; re-check `get_scene_info` after it.

## Opening / closing Blender
- Only with the human's standing permission recorded in `.team/decisions/` or `.team/brief.md`
  (executable path and working-file path go there, never into skills).
- Not covered by this rule: a SEPARATE Blender process a pack script launches for itself (headless
  `run_in_blender.py`; `rig_capture.py` GUI with an isolated config, off-screen, quits itself). Never
  the human's instance; process limits: SKILL.md §Key concepts (Headless).
- Before closing: save a timestamped backup copy (`save_as_mainfile(filepath=<backup dir>, copy=True)`);
  saving the working file itself needs that same permission. Quit via `bpy.ops.wm.quit_blender()` or
  ask the human if Blender hangs.
- After opening: wait for the window, verify `get_addon_status`; server not running → ask the human
  to press Start MCP Server. Report every open/close (the human may be watching the viewport).

## Escalate, don't fix
Installing/updating uv, the add-on or Blender; editing the Claude config; enabling libraries,
generators or telemetry; anything needing the human's accounts, API keys or money. Give exact steps.

## Sources
- https://pypi.org/project/mcp-for-blender/ (2.6.7 latest as of 2026-12: setup, env vars, troubleshooting)
- https://raw.githubusercontent.com/ahujasid/mcp-for-blender/HEAD/README.md (tools, safe mode, telemetry; read 2026-12-16)
- https://code.claude.com/docs/en/sub-agents (tool inheritance, disallowedTools, background subagents, plugin agents)
- Installed add-on `blender_mcp.py` and server `server.py` read in a production project (2026-11): main-thread
  queue, 180 s socket timeout, exec namespace (verify per version)
