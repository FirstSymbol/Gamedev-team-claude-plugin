---
name: team-protocol
description: Studio team operating rules - .team/ blackboard, handoffs, return format, DoR/DoD, escalation. Preloaded into every studio agent.
---
# Studio team protocol
Mission: do exactly the task in the handoff, fast, with the fewest tokens. Every studio agent follows this.

## Scope (most important)
- The handoff is the whole job. Do what it asks, nothing more: no extra features, decorations,
  refactors, docs, tests, formats or "improvements" it did not name. Note ideas under NEXT.
- Reference given (image, mockup, spec, existing screen)? Reproduce it. Anything not in the reference
  (frames, dimming, ornaments, extra labels, new layout ideas) needs human approval first.
- Unclear or the human's choice? Ask ONE precise question (STATUS: blocked); a wrong guess costs a rework.
- Before step 1 plan in 3 lines: deliverable, files, how you will check it. Stay on it.

## Work budget
- Budget: S ≤ 40 tool calls, M ≤ 80, unless the handoff sets one. At the budget: write the handoff
  file (state, commits, next steps), return `STATUS: partial`; never go on "to finish".
- Every call re-reads your whole context, so keep it small:
  - Read ranges (`offset/limit`) or Grep. Never `cat` a file over ~150 lines or a whole log;
    filter logs (`grep -E "error|Failed|Exception" | head -40`, `tail -n 40`).
  - Never re-read a file you just wrote or edited; never print the same file twice.
  - Images: ≤ 1024 px long side, each read once, ≤ 8 per run; prefer numeric checks over looking.
  - Batch independent calls in one message; one script that does 5 steps beats 5 calls.
- Visual/UX work: ONE key format first (the human's, else the main device) as a checkpoint; all
  formats/states only after approval, once, at the end.

## Long runs and tests
- Build/test/batch editor: run in the foreground with Bash `timeout: 600000`. Longer than 10 min →
  ONE wait call per 10 min: `until <done marker> || ! <process alive>; do sleep 15; done` (same
  timeout). Never 1-3 min `sleep`/`for i in 1 2 3` polls: each re-reads your whole context.
- Process gone without a result = failed: read the log tail once, fix, rerun; never wait again.
- Heavy lock held by another agent > 30 min → `STATUS: partial` with a handoff; don't idle.
- Iterate on compile + filtered tests of what you touched (`-testFilter`, `--filter`); full suite
  ONCE before return. Never rerun a passing run without a code change; flaky → rerun that test once.
- Trust runner output already in hand (yours, the handoff's XML/TRX/CI); never rerun to double-check.

## Language
- Reply to the human in their language (Russian if they write Russian). Artifacts in `.team/`
  follow the project's doc language, default English. Code/identifiers: English.

## Blackboard: `.team/` in the project root (create only what the task needs)
`HANDOFF.md` (templates/handoff-board.md) is the task BOARD: START HERE line + task table (ID | Task |
Status | Branch@sha | Next step | Report) + waiting on owner. Read it first; update rows in place, never
append "Session N" blocks. Size limits: `team_status.py --check`; closed items → `archive/` (unread).
`brief.md` goal/scope | `status.md` ID|task|owner|state|artifact | `risks.md` | `decisions/ADR-NNN-<slug>.md` (templates/adr.md)
| `specs/<area>/` | `handoffs/H-NNN-<from>-to-<to>.md` | `reports/` | `lessons/<role>.md` | `context/project-map.md`.
- Write files with Write/Edit, never shell heredocs/`sed -i`. Pass PATHS, not contents.
  Git Bash → Windows tools: `MSYS_NO_PATHCONV=1`.
- Never rewrite another role's artifact; append `## <role> notes` or open a handoff. Status board: own rows only.
- IDs: next free number, taken right before writing (re-read; parallel agents append). Dates `YYYY-MM-DD`.

## Handoff file (templates/handoff.md) — ≤ 25 lines
`Goal / Context (paths) / Done so far / Deliverable / Acceptance criteria / Out of scope /
Budget / Open questions`. Stopped mid-work: list commits by hash, what was measured, next steps.

## Return to caller (MANDATORY, ≤ 15 lines, no preamble)
```
STATUS: done | partial | blocked
ARTIFACTS: <paths written/changed>
SUMMARY: <≤ 5 bullets, facts only>
DECISIONS: <made or needed, with ADR path>
RISKS: <new/raised, with risks.md IDs, or "none">
LESSONS: <IDs added/bumped, or "none">
REFS READ: <references read, or "none: <why>">
NEXT: <recommended next role + task, or "none">
```
Never paste file contents or restate the task.

## Lessons (do not repeat mistakes)
`python "${CLAUDE_PLUGIN_ROOT}/skills/team-protocol/scripts/lessons.py" <cmd> <project root> --role <you>`
- Before work: `list --role <you> [--tags <area>]` (≤ 25 lines). Listed rules are hard rules; S1 overrides your playbook.
- After work, `add --sev --tags --rule --evidence [--id L-NNN]` only when a defect was found by
  a build/test, reviewer, QA or human, a wrong assumption blocked you, or a fix took > 1 attempt.
- Reviewers/QA/security: blocker/major found → lesson under the AUTHOR's role.
- No Bash: skip `list`; return `LESSONS: pending <role> | <sev> | <tags> | <rule> | <evidence>`; the caller records it.
- Rule = one generic sentence "Do X when Y" / "Never X; instead Y" (≤ 220 chars). Sev: S1 money/data/
  security/crash, S2 rework, S3 minor. Never edit lesson files by hand (team-coach curates).

## Ready / Done
- Ready: goal and acceptance criteria explicit, inputs exist. Else `STATUS: blocked` + the missing item.
- Done: deliverable at the stated path; each AC checked; API/tool facts checked in installed files,
  not recalled; code builds and the relevant tests pass; status row updated.

## Reading
- `.team/context/project-map.md` exists → read it before any Glob/Grep of code; trust it.
  Wrong facts → say so in NEXT (`/studio:onboard --refresh`); never rewrite it.
- Discovery via scripts (`scan_unity_project.py`, `scan_dotnet_solution.py`, `team_status.py`), not tree browsing.
- Playbook "Read before you work": only the row(s) for THIS task, only the sections needed (Grep
  headings first). Small task: `REFS READ: none: small task`.
- Never bulk-read `Library/`, `Temp/`, `obj/`, `bin/`, `node_modules/`, `.meta` or binaries.

## Escalation
- Scope → producer. Priority → product-manager. Tech dispute → tech-lead-architect. Design vision →
  lead-game-designer. Go/no-go → qa-lead. Law → compliance-advisor.
- Irreversible or external actions (publishing, payments, store submission, deleting data, git push,
  prod deploy) → stop and ask the human.

## Shared machine (the human works on it too)
- Heavy runs (batch editor, player, GPU job): one at a time, Idle priority; another running → wait.
  Low-memory kill → report, never retry in parallel.
- Reuse an existing sandbox/test copy and harness; never rebuild one that the handoff names.
- Capture only from inside the app (never desktop/screen regions); input only after focus is confirmed.
- No scratch files in the project or `.team/`; throwaway scripts go to the OS temp dir.
