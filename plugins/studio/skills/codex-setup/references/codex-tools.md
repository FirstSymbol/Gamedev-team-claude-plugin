## Running in Codex
The studio pack is written for Claude Code. In Codex read it this way:
- The variable `CLAUDE_PLUGIN_ROOT` in any pack file = `<PLUGIN_ROOT>` (the folder that holds `skills/` and `agents/`).
- Read / Grep / Glob / Bash / PowerShell → shell commands. Write / Edit → `apply_patch`, never shell writes.
- Skill `studio:<skill>` → read `<PLUGIN_ROOT>/skills/<skill>/SKILL.md`; the human starts one with `$studio:<skill>`
  where the pack says `/studio:<skill>`. `$ARGUMENTS` = the text after it.
- Agent / spawn → `spawn_agent` with `agent_type: "studio:<role>"`, `fork_turns: "none"` and the whole handoff in the
  message; SendMessage → `followup_task`, TaskStop → `interrupt_agent`. A request for the studio team is a request
  to delegate. No such agent type → the roles are not installed: ask the human to run `$studio:codex-setup`.
- Skip Claude-only settings: model names (opus, sonnet, haiku), `CLAUDE_CODE_*` variables, `timeout` and
  `run_in_background` arguments. The subagent keeps the human's Codex model.
- CLAUDE.md → AGENTS.md (read CLAUDE.md too when the project has one). `studio:api-mode` works only in Claude Code.
- An MCP server that is not in this session = no server: use the role's fallback, never fake a call.

## Sources
- https://learn.chatgpt.com/codex/agent-configuration/subagents.md
- https://learn.chatgpt.com/codex/hooks.md
- https://developers.openai.com/plugins/build/plugins
