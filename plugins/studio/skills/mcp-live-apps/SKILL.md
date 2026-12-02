---
name: mcp-live-apps
description: Shared rules for driving the owner's live apps via MCP (Unity editor, Figma, Blender) - detect servers, project check, focus, in-app capture, backup, verify, fallback.
---
# MCP live apps (shared knowledge)
Mission: use the owner's open apps through MCP only when they hold THIS project, change only
what is yours, prove every change, and fall back to text artifacts when a server is missing.
Preloaded by technical-artist, ux-ui-designer, art-director, unity-developer, unity-ui-developer, level-designer,
qa-engineer, tripo-creature-artist. Blender: `studio:blender-mcp` rules apply on top.

## Key concepts
- Access: an agent without a `tools:` line inherits the session's MCP tools; `disallowedTools`
  still removes what it lists. A `tools:` whitelist without `mcp__<server>__*` has no MCP at all.
- MCP tools are deferred: their schemas load through ToolSearch. Server names differ per install
  (`unity`, `unity-mcp`, `figma-console`, `blender`...): discover them, never hardcode them.
- Each server drives ONE live app instance that the owner uses too, shared by every agent. An
  edit lands in the owner's open file or scene at once; there is no sandbox and no review step.
- The live app is a workbench and preview. Source of truth stays in git (code, generator
  scripts, specs, exported tokens/PNGs); work that lives only in the live app is lost work.
- MCP calls run arbitrary code in the app (editor scripts, plugin API, bpy): same care as code.

## Rules that always apply
1. Discover first: ONE batched ToolSearch at task start (e.g. "unity figma blender"); note which
   servers answered. Never call a tool whose schema is not loaded or guess its name.
2. Server absent or failing after one status check → no live work this task (§Fallback). Never
   emulate it with desktop control, GUI automation via shell, or raw sockets; never retry in a loop.
3. Identify before acting: call the server's status/project call and compare the open project or
   file with this project (root path, file name/key from `.team/context/` or the brief).
   Mismatch or doubt → stop, touch nothing, report what is open.
4. One live driver per app across agents: check `.team/status.md` for another row driving the
   same app and serialize. Socket servers: one call per message, never parallel calls.
5. Read before write: inspect the target (hierarchy, page, node, selection) and change only what
   you created or the task names. Foreign objects, pages and scenes are read-only. Name or scope
   your own objects per the project convention (brief or `.team/context/project-map.md`).
6. Backup before destructive edits: commit or stash before a batch of Unity scene/asset edits;
   duplicate or archive (rename `_prev`, hide) before replacing; never delete the owner's work.
7. Never open, close, revert, save-as or switch the owner's projects, files or scenes unless the
   task says so. Save only what you changed, explicitly, and report the save.
8. Input only after confirming the right app/window has focus; never steal focus or send
   OS-level keys/clicks (G-179, G-026). Desktop-control MCPs (computer-use and similar) are not
   live-app tools: do not use them for this work.
9. Capture only from inside the app (Figma node export, Blender `look`, Unity camera or Game
   view capture); never the desktop, screen regions or other apps (G-179).
10. Verify after every write: re-read state (console errors/warnings, node properties, scene
    info) and capture the result. A timeout or error means a partial apply: re-query first.
11. Small steps: one concern per call, short scripts, print aggregates (not dumps), then check.
12. Return every live change: app, project/file, scene/page, object names, saves, evidence
    paths. Visual results stay WIP until an independent checker passes them (G-080, G-078).

## Per-app rules
- **Unity editor** (official `com.unity.ai.assistant` relay, deprecated in 2.18 for Unity CLI
  `unity mcp`, or community servers; see `studio:stack-unity` (ai-tooling); tool names vary by version, list them): identify via the project-info call (e.g. `Unity_GetProjectData`)
  and compare with this project's Unity root. Allowed: read console, hierarchy, assets, settings;
  scoped scene/prefab/material edits, then read the console and save the scenes you changed.
  Never via MCP: tests, editor restarts, `EditorApplication.Exit`, build-target or package
  changes, Project Settings edits without an ADR (G-001, G-063). Play mode only when the human
  asked for a live check in this task; exit it afterwards. Setup and tool list: `studio:stack-unity`
  (ai-tooling); batch-mode verification stays the default for tests.
- **Figma** (figma-console): identify via `figma_get_status` / `figma_list_open_files` and compare
  the file name/key with the project's; switch files only with the human's go. Create/edit only
  the pages or frames the project convention assigns; never rename, move or delete other pages.
  Re-search components each session (node IDs are session-scoped); place new nodes inside a
  Section/Frame; verify with the server's in-app screenshot. Plugin-API pitfalls: role lessons.
- **Blender**: `studio:blender-mcp` (prefixed datablocks only, archive before replace, `look`
  verify, headless export). Building is blender-mcp-artist/animator work; other roles read and
  `look` only.

## Who drives what
| Live work | Driver | Others |
|---|---|---|
| Unity scene, prefab, editor tooling, console | unity-developer | qa-engineer reads + captures repro evidence |
| Unity greybox scenes | level-designer | unity-developer builds tooling |
| Tripo web studio in the owner's Chrome | tripo-creature-artist | others never drive it |
| Unity URP materials, lighting, import checks | technical-artist | art-director reviews captures |
| Figma frames, components, tokens | ux-ui-designer | art-director reviews; developers read only |
| Blender assets, rigs | blender-mcp-artist / blender-mcp-animator | technical-artist, art-director `look` only |
| MCP config, installs, paid features | the human (give exact steps) | - |

## Fallback when the server is absent
- Deliver the role's text artifact instead (spec, editor steps, script, test command) plus a
  handoff naming who runs it live: the human, or a role whose session has the server.
- Never claim a live change, capture or check you did not make; mark it "not verified live".
- Setup needed → exact steps for the human (`/mcp`; install notes in `studio:stack-unity`
  (ai-tooling) and `studio:blender-mcp` (connection)). MCP config is the human's.

## Sources
- Claude Code subagents (tools inheritance, disallowedTools, MCP entries) https://code.claude.com/docs/en/sub-agents
- Unity AI Assistant: Unity MCP get started https://docs.unity3d.com/Packages/com.unity.ai.assistant@2.17/manual/integration/unity-mcp-get-started.html
- Figma Console MCP (status, open files, screenshots; v1.46 as of 2026-11) https://github.com/southleft/figma-console-mcp
