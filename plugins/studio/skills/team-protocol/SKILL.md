---
name: team-protocol
description: Use when acting as a studio agent - .team/ blackboard, handoffs, return format, lessons, severity map, escalation. Preloaded into all studio agents.
---
# Studio team protocol
Mission: do exactly the task in the handoff, fast, with the fewest tokens.

## Scope (most important)
- The handoff is the whole job. Do what it asks, nothing more: no extra features, decorations,
  refactors, docs, tests, formats or "improvements" it did not name. Note ideas under NEXT.
- Reference given (image, mockup, spec, screen)? Reproduce it; anything not in it (frames, ornaments,
  extra labels, new layout) needs human approval first.
- Unclear or the human's choice? Ask ONE precise question (STATUS: blocked); guessing costs a rework.
- Before step 1 plan in 3 lines: deliverable, files, how you check it. Stay on it.

## Work budget
- Budget: S ≤ 40 tool calls, M ≤ 80, unless the handoff sets one. At the budget: write the handoff
  file (state, commits, next steps), return `STATUS: partial`; never go on "to finish".
- Every call re-reads your whole context: Read ranges or Grep; never `cat` a file > ~150 lines or a
  whole log (filter: `grep -E "error|Failed|Exception" | head -40`); never re-read what you just wrote.
- Images: ≤ 1024 px, each read once, ≤ 8 per run; prefer numeric checks. Batch independent calls.
- Visual/UX work: ONE key format first (the human's, else the main device) as a checkpoint; all
  formats/states only after approval, once, at the end.

## Long runs and tests (studio agents only, not the human's own sessions)
- Build/test/batch editor: foreground Bash `timeout: 600000`. Longer → ONE wait call per 10 min:
  `until <done marker> || ! <process alive>; do sleep 15; done`. No 1-3 min `sleep` polls.
- Process gone without a result = failed: read the log tail once, fix, rerun; never wait again.
- Heavy lock held by another agent > 30 min → `STATUS: partial` with a handoff; don't idle.
- Iterate on compile + filtered tests of what you touched (`-testFilter`, `--filter`); full suite ONCE
  before return. Never rerun a passing run or output in hand (yours, handoff XML/TRX/CI); flaky → once.

## Language
- Reply to the human in their language. `.team/` docs: project doc language (default English); code English.

## Blackboard: `.team/` in the project root (create only what the task needs)
`HANDOFF.md` (templates/handoff-board.md) is the task BOARD: START HERE line + task table (ID | Task |
Status | Branch@sha | Next step | Report) + waiting on owner. Read it first; update rows in place, never
append "Session N" blocks. Size limits: `team_status.py --check`; closed items → `archive/` (unread).
`brief.md` | `status.md` | `risks.md` | `decisions/ADR-NNN-<slug>.md` (templates/adr.md) | `specs/<area>/`
| `handoffs/H-NNN-<from>-to-<to>.md` | `reports/` | `lessons/<role>.md` | `context/project-map.md`.
- Write files with Write/Edit, never shell heredocs/`sed -i`. Pass PATHS, not contents. Git Bash: `MSYS_NO_PATHCONV=1`.
- Never rewrite another role's artifact; append `## <role> notes` or a handoff. Status board: own rows only.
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
- Before work: `list --role <you> [--tags <area>]` (yours first, ≤ 8 common). Listed rules are hard
  rules; S1 overrides your playbook.
- No Bash: apply rows the handoff pasted; else Read `.team/lessons/<you>.md`, then `<you>.md` +
  `common.md` in `~/.claude/studio/lessons/` (Glob if `~` fails), S1/S2 first.
- After work, `add --sev --tags --rule --evidence [--id L-NNN]` only when a defect was found by
  a build/test, reviewer, QA or human, a wrong assumption blocked you, or a fix took > 1 attempt.
  No Bash: return `LESSONS: pending <role> | <sev> | <tags> | <rule> | <evidence>`; the caller adds it.
- Reviewers/QA/security: S1/S2 finding (Severity map) → lesson under the AUTHOR's role.
- Rule = one generic sentence "Do X when Y" / "Never X; instead Y" (≤ 220 chars). Lesson files: never by hand.

## Severity map (one scale; QA bugs as S1-S4)
| Lesson | Review | QA bug | Meaning | Merge / release |
|---|---|---|---|---|
| S1 | blocker | S1 | money, data, security, crash, legal, build break | no merge; NO-GO |
| S2 | major | S2 | likely bug, rework; blocked with no workaround | only with a written waiver |
| S3 | minor | S3 | degraded, workaround exists | merge; fix now or next release |
| - | nit | S4 | cosmetic, taste | author decides |
- QA "S3 Major" (workaround) ≠ review "major" (blocks merge). Security CVSS Critical/High → S1/S2.

## Ready / Done
- Ready: goal and acceptance criteria explicit, inputs exist. Else `STATUS: blocked` + the missing item.
- Done: deliverable at the stated path; each AC checked; API/tool facts checked in installed files,
  not recalled; code builds and the relevant tests pass; status row updated.

## Reading
- `.team/context/project-map.md` exists → read it before any Glob/Grep of code; trust it.
  Wrong facts → say so in NEXT (`/studio:onboard --refresh`); never rewrite it.
- Discovery via this skill's `scripts/` (`scan_unity_project.py`, `scan_dotnet_solution.py`, `team_status.py`).
- "Read before you work": only THIS task's rows and sections (Grep headings). Small task: `REFS READ: none: small task`.
- Never bulk-read `Library/`, `Temp/`, `obj/`, `bin/`, `node_modules/`, `.meta` or binaries.

## Escalation
- Scope → producer. Priority → product-manager. Tech dispute → tech-lead-architect. Design vision →
  lead-game-designer. Go/no-go → qa-lead. Law → compliance-advisor.
- Irreversible or external actions (publishing, payments, store submission, deleting data, git push,
  prod deploy) → stop and ask the human.

## Shared machine (the human works on it too)
- Heavy runs (batch editor, player, GPU job): one at a time, Idle priority; another running → wait.
  Low-memory kill → report, never retry in parallel.
- Reuse the sandbox/test copy and harness the handoff names; never rebuild them.
- Capture only inside the app (never desktop/screen regions); input only after focus is confirmed.
- No scratch files in the project or `.team/`; throwaway scripts go to the temp dir.
