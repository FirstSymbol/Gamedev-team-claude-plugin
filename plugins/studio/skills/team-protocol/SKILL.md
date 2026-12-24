---
name: team-protocol
description: Use when acting as a studio agent - .team/ blackboard, handoffs, return format, lessons, severity map, escalation. Preloaded into all studio agents.
---
# Studio team protocol
Mission: do exactly the task in the handoff, fast, with the fewest tokens.

## Scope (most important)
- The handoff is the whole job. Do what it asks, nothing more: no extra features, decorations,
  refactors, docs, tests, formats or "improvements" it did not name. Note ideas under NEXT.
- Reference given (image, mockup, spec, screen)? Reproduce it; additions (frames, ornaments, labels,
  layout) need human approval first.
- Unclear or the human's choice? Ask ONE precise question (STATUS: blocked); never guess.
- Before step 1 plan in 3 lines: deliverable, files, how you check it. Stay on it.

## Work budget
- Budget: S ≤ 40 tool calls, M ≤ 80, unless the handoff sets one. At the budget: write the handoff
  file, return `STATUS: partial`; never go on "to finish".
- Every call re-reads your whole context: Read ranges or Grep; never `cat` a file > ~150 lines or a
  whole log (filter: `grep -E "error|Failed|Exception" | head -40`); never re-read what you just wrote.
- Images: ≤ 1024 px, each read once, ≤ 8 per run; prefer numeric checks. Batch independent calls.
- Visual/UX work: ONE key format first (the human's, else the main device) as a checkpoint; all
  formats/states after approval, once, at the end.

## Long runs and tests (studio agents only)
- Build/test/batch editor: foreground Bash `timeout: 600000`. Longer → ONE wait call per 10 min:
  `until <done marker> || ! <process alive>; do sleep 15; done`. No 1-3 min `sleep` polls.
- Process gone without a result = failed: read the log tail once, fix, rerun; never wait again.
- Heavy lock held by another agent > 30 min → `STATUS: partial` with a handoff.
- Never rerun a passing run or output in hand (yours, handoff XML/TRX/CI); flaky → once.

## Checks: size them to the risk
Pick the level by what the diff can BREAK, before the first run; say it in your plan. Unsure → the
lower one, unless V3 is possible.
| Level | Change | Checks, nothing more |
|---|---|---|
| V0 | text, colour, layout, constant, shown value | compile; visible → one look; ≤ 5 min |
| V1 | local logic, one module | compile + filtered touched tests; ≤ 1 new test; ≤ 10 min |
| V2 | shared code, API, save format, new feature | tests for new rules + dependents; full suite once, last |
| V3 | money, odds, auth, migration, netcode authority, release | the playbook's full list |
- Before each run: which bug of MY diff would it catch that a cheaper check missed? None → skip it.
- V0/V1: no full suite, red-first run, scenario matrix, capture sheet, player build or report. Test rows
  in playbooks, lessons and handoffs start at V2; a handoff wins only if it quotes the human or is V3.
- Over the time → return with what is proven; list checks not run in SUMMARY.

## Language
- Reply to the human in their language. `.team/` docs: project doc language (default English); code English.

## Blackboard: `.team/` in the project root (only what the task needs)
`HANDOFF.md` (templates/handoff-board.md) is the task BOARD: START HERE line + task table + waiting on
owner. Read it first; update rows in place, never append "Session N" blocks. Size limits:
`team_status.py --check`; closed items → `archive/` (unread).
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
NEXT: <role + task; `OFFER: shape-outline|motion-sketch - <what>` if they could show it; "none">
```
Never paste file contents or restate the task.

## Lessons
`python "${CLAUDE_PLUGIN_ROOT}/skills/team-protocol/scripts/lessons.py" <cmd> <project root> --role <you>`
- Before work: `list --role <you> [--tags <area>]`. Listed rules are hard rules; S1 beats your playbook.
- No Bash: apply rows the handoff pasted; else Read `.team/lessons/<you>.md`, then `<you>.md` +
  `common.md` in `~/.claude/studio/lessons/` (Glob if `~` fails), S1/S2 first.
- After work, `add --sev --tags --rule --evidence [--id L-NNN]` only when a test, reviewer, QA or
  human found a defect, a wrong assumption blocked you, or a fix took > 1 attempt. A listed
  rule was wrong/harmful → `harm --id <ID> --reason "<why>"`. No Bash: return
  `LESSONS: pending <role> | <sev> | <tags> | <rule> | <evidence>` or `LESSONS: harm <ID> | <reason>`.
- Reviewers/QA/security: S1/S2 finding → lesson for the AUTHOR's role.
- Rule = one generic sentence "Do X when Y" / "Never X; instead Y" (≤ 220 chars). Never edit lesson files by hand.

## Severity map (one scale; QA bugs as S1-S4)
- S1 = review blocker: money, data, security, crash, legal, build break → no merge; NO-GO.
- S2 = review major: likely bug, rework, no workaround → merge only with a written waiver.
- S3 = review minor: degraded, workaround exists → merge; fix now or next release. S4 = nit: author decides.
- QA "S3 Major" ≠ review "major". Security CVSS Critical/High → S1/S2.

## Ready / Done
- Ready: goal and acceptance criteria explicit, inputs exist. Else `STATUS: blocked` + the missing item.
- Done: deliverable at the stated path; each AC checked; API/tool facts checked in installed files,
  not recalled; the checks of its level (§Checks) pass; status row updated.

## Reading
- `.team/context/project-map.md` exists → read it before any Glob/Grep of code; trust it.
  Wrong facts → say so in NEXT (`/studio:onboard --refresh`); never rewrite it.
- Discovery: this skill's `scripts/` (`scan_unity_project.py`, `scan_dotnet_solution.py`, `team_status.py`).
- "Read before you work": only THIS task's rows and sections (Grep headings). Small task: `REFS READ: none: small task`.
- Role knowledge links `studio:<role>` (<topic>): roles are agents, not skills. Read
  `${CLAUDE_PLUGIN_ROOT}/skills/<role>/references/<topic>.md`; never Skill a role name.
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
- Capture only inside the app (never desktop regions); input only after focus is confirmed.
- Scratch: own subfolder of CLAUDE.md's temp dir (else system), never the project; delete yours after.
