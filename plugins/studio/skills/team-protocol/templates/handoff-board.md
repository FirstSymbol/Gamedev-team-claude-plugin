# HANDOFF - task board (not a session journal)

Updated: <YYYY-MM-DD>, <state: running | paused by owner | checkpoint>. Old history: git log and `.team/archive/` (do not read unless needed).

**START HERE (<YYYY-MM-DD>):** <running agents or "none">, <heavy-run lanes free/busy>, <branch@sha / worktree>. Next: (1) <first task> (2) <second task>. Not committed: <paths, or "nothing">.

## Standing rules (beyond CLAUDE.md)
- <owner rule that applies to every session, with date>

## Tasks
| ID | Task | Status | Branch@sha / worktree | Next step | Report |
|---|---|---|---|---|---|
| <ID> | <what, one line> | <not started / in progress / blocked / done> | <branch@sha> | <one concrete step> | <report path> |

## Owner decisions (current session)
- <decision, date>

## Waiting on owner
- <question or approval needed>

## Upkeep
Update cells in place; never append "Session N" blocks. Delete done rows older than one session
(history lives in git and reports). Limits: this file 25 KB, status.md 40 KB, risks.md 85 KB;
move closed items to `.team/archive/`. Check: `team_status.py <root> --check`.
