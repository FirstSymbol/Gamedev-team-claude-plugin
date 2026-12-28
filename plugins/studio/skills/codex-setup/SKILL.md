---
name: codex-setup
description: Codex only - install, refresh or remove the 38 studio roles as Codex custom agents.
disable-model-invocation: true
argument-hint: "[install|check|remove] [--project <dir>]"
---
# $studio:codex-setup — studio roles in Codex
Input: $ARGUMENTS (default: `install`)

A Codex plugin cannot ship agents, so this script writes each role as `studio-<role>.toml` into the
human's Codex agents folder. In Claude Code the roles come with the plugin: say so and stop.

1. Script: `${CLAUDE_PLUGIN_ROOT}/skills/codex-setup/scripts/codex_agents.py` (Python 3.8+, standard library only;
   the variable shows unexpanded in Codex → `scripts/codex_agents.py` next to this SKILL.md).
2. Run `python <script> install`. It writes to `$CODEX_HOME/agents` or `~/.codex/agents`; `--project <dir>` writes to
   `<dir>/.codex/agents` for one project. The folder is outside the workspace, so ask for approval if the sandbox blocks it.
3. Tell the human: the count, the folder, "start a new Codex session to see the roles", and "run this again after each
   plugin update" (the files hold the path of the installed version).

`check` = are the files current (exit 1 if not). `remove` = delete them. The script touches only files it generated.
How pack instructions map to Codex tools: references/codex-tools.md (the script puts it into every role).
