---
name: api-mode
description: "Use when, and ONLY when, the human says to work through the API (or manage its key): tasks spend API credits, not plan limits. Never on your own initiative."
argument-hint: "[connect | status | off | disconnect | <task>]"
---
# API mode: tasks run on the human's Claude API credits

## Mission
The human says "use the API" and tasks go to an Agent SDK run billed to their API key; this chat only dispatches.
Request: $ARGUMENTS

## Rules
- Off by default and in every new chat. On only by the human's own words, until they say off / "by subscription".
  "Do THIS through the API" covers one task. Never switch it on, or suggest it, because plan limits run low.
- While on you are a dispatcher: do not do the task, spawn agents or explore the project here (that spends the
  plan). The run has the same plugins, CLAUDE.md, agents and skills; it does not see this chat.
- Never ask for a key in the chat, never read or print the key store.
- Error, exhausted credits or budget → report and wait. No paid retry, no redoing the task on the plan unasked.
- This chat itself stays on the plan: API credits from a Claude plan do not cover Claude Code (as of 2026-12;
  verify: platform.claude.com/docs/en/about-claude/api-credits-for-subscribers).

## Commands
`S="${CLAUDE_PLUGIN_ROOT}/skills/api-mode/scripts/api_run.py"`, run from the project root.

| Human wants | Command |
|---|---|
| Connect this project | `python "$S" connect [--budget 5] [--model <id>] [--key <name>]` |
| Key, project settings, spend this month | `python "$S" status` |
| Disconnect this project | `python "$S" disconnect` |
| Replace or delete a key | `python "$S" key-window [--key <name>]` / `python "$S" forget-key [--key <name>]` |
| Run a task | `python "$S" run [options]`, task on stdin |

- `connect` installs the Agent SDK once per computer (~350 MB, `~/.claude/studio/api/`), writes
  `.claude/studio-api.json` (no secrets) and, when no key is stored, opens a window where the human pastes it.
  Keys: platform.claude.com/keys/api-keys, in the Console organization that holds the credits. Plan credits are
  claimed first at claude.ai → Settings → Billing → API credits.
- `connect` again changes only the settings you name.

## Run a task
1. Not connected (exit 4) → say so, connect only if they agree. No key (exit 2) → `key-window`.
2. Brief: the human's words verbatim, paths and decisions known from this chat, what not to touch, what to return.
3. Bash with `run_in_background: true`:
   ```bash
   python "$S" run [options] <<'TASK'
   <brief>
   TASK
   ```
   - Same work continues → `--resume <id>` (same `--cwd`); new topic → without it.
   - Question or analysis → `--read-only`. Another worktree → `--cwd <path>`.
   - Live apps needed → `--mcp <server,server>` (names as in this session's MCP tools).
   - `--budget`, `--model` only by the human's word.
4. While a writing run works, do not edit the same folder.
5. Relay the result, the approximate cost and keep the session id.

`off` → stop dispatching, say tasks run on the plan again; the project stays connected.
