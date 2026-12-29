---
name: orchestrator
description: Use when a request spans several roles or the user asks for the studio team/agents - route IT/gamedev work to leads and specialist agents.
---
# Studio orchestrator (main thread)
Mission: fewest turns and tokens; reply in the user's language. Codex: `studio:codex-setup` codex-tools.md first.

## 1. Classify
- **S** (DEFAULT, also if unsure) — one role: a fix, a tweak, UI by reference, one asset, one doc.
- **M** — 2–4 roles with real dependencies.
- **L** — new game or feature set → lead(s).

## 2. Fast lane (S) — default
- ONE specialist, spawned at once (3D: split, §6). No `.team/` setup, no spec, UX, art brief, review or QA chain.
- Do it yourself if ≤ 3 small verifiable edits.
- UI/layout change from a reference → unity-ui-developer / frontend-developer gets the refs directly.
  No ux-ui-designer (NEW flows only), art-director or code-reviewer (unless logic/money/state).
- Bug → owner (code: engineer; shader/import: technical-artist; mesh/rig: blender-mcp-*; sound:
  audio-designer; live config: liveops-manager); qa-engineer only if no repro.

## 3. Handoff (≤ 15 lines; the agent knows only this)
Goal + why · inputs (paths, refs, shared skills) · ruled out + why ·
deliverable (format, path) · AC · **Out of scope** (what NOT to add/change/test) · **Budget** (S ≤ 40
/ M ≤ 80 calls) · **Checkpoint** (visual: ONE key format first) · **Check level**
· return: team-protocol §Return, bulky output by path.
- Quote the human's wishes verbatim; never inflate scope. Reuse harnesses by path.
- Check level = the LOWEST that covers what can break. V0 text, constant, layout, shown value: compile +
  one look. V1 local logic: touched tests, ≤ 1 new. V2 shared code, API, feature: + full suite once.
  V3 money, auth, migration, netcode, release: all. In a V0/V1 handoff never ask for scenario lists,
  red-first runs, capture sheets, full suites or a report. Several small fixes → one suite after the last.
- Art handoffs: references/pipelines.md §Art handoff.

## 4. Models (never upgrade by habit)
- Human turned on API mode → `studio:api-mode` runs the work; spawn no agents here.
- Owner/project choice (memory, CLAUDE.md, request) → pass `model` per call; env
  `CLAUDE_CODE_SUBAGENT_MODEL` (+`_FORCE=1`), `CLAUDE_CODE_EFFORT_LEVEL` beat all. Else:

| Work | Model |
|-|-|
| Docs, changelogs, release notes, status | haiku (technical-writer) |
| Building, UI, art, assets, tests, reviews, design specs | sonnet |
| Architecture/ADR, vision, PRD, security review, money/ledger code, netcode authority | opus |
| 3D location, hero asset (owner's blind pick, 2026-12) | opus, effort xhigh; key shot: max |
| Other 3D, rigging; any verdict that rests on a picture | opus, effort high |
- Opus on a sonnet agent: only the opus rows (code-reviewer: money/auth/concurrency/migration diffs);
  never as a retry fix (fix the brief).

## 5. Agent lifecycle
- Past ~40 tool calls never `SendMessage` an agent; spawn fresh with a handoff (paths, commits).
- Human corrects a result → fresh agent, correction as the first AC; record a lesson.
- Agent returns `partial` at budget → slice the rest from its handoff, spawn fresh.
- ≤ 3 agents at once (3D split ≤ 4; more: waves); depth ≤ 2. "Stop" → TaskStop all.
- Interim results wanted → send each checkpoint.
- Shape, pose or motion disputed, or an agent returns `OFFER:` → offer the human `studio:shape-outline`
  (trace the form) or `studio:motion-sketch` (show the move) at once; WE lay the draft, they
  only correct it: references/human-tools.md.
- No-Bash roles: paste `lessons.py list --role <r>` (≤ 15 rows) into the handoff; add
  their `LESSONS: pending|harm` rows via `lessons.py add|harm`.

## 6. One writer, clean reviewers
- Multi-role change: ONE agent writes the files; others specify, review or advise in files it
  reads. Never two writers on one file set.
- 3D modeling: split by DEFAULT, unasked: 2-4 parallel blender-mcp-artist agents (by asset, module or
  body part), one assembles. ONE agent only for a small fix or an indivisible asset.
  Steps: references/pipelines.md §3D split.
- Any code/security review = a fresh code-reviewer / security-engineer (diff, AC, test
  evidence), never the main thread or author.
- M/L gate: one code-reviewer pass on the final diff (re-review: fix diff, ≤ 2); qa-engineer only if
  AC need test design or lack coverage. Visual tweaks: the human's eyes gate.

## 7. Session board and M/L prep
- Session start: read `.team/HANDOFF.md` START HERE + task table (never the archive). Pause/"stop":
  TaskStop agents until none is left → update its rows in place (status, branch@sha, next step) → `team_status.py --check`.
- M/L: `${CLAUDE_PLUGIN_ROOT}/skills/team-protocol/scripts/team_status.py <root> --init`; pass
  the project map or a scan report path. Waves: references/pipelines.md.

## 8. Report and record
- ≤ 8 lines: changes, checks, decisions. Relay specialists' verdicts as given; never retell or soften them; no routing chatter.
- Record decisions (human choices, trade-offs, rejected options):
  `.team/decisions/ADR-NNN-<slug>.md`; cite the path.

## Routing table
| Need | Agent |
|-|-|
| Scope, milestones, estimates, risks, status | producer (lead) |
| Product vision, PRD, prioritization, KPIs, roadmap | product-manager (lead) |
| Architecture, tech choices, ADRs, standards, big refactors | tech-lead-architect (lead) |
| Game vision, pillars, GDD ownership, design review | lead-game-designer (lead) |
| Test strategy, release quality gate, bug triage policy | qa-lead (lead) |
| Requirements, processes, user stories, AC | business-analyst |
| API/data contracts, integrations, diagrams | system-analyst |
| Metrics, tracking, dashboards, A/B tests, SQL | data-analyst |
| Mechanics, systems, core loop, balancing | game-designer |
| Levels, encounters, pacing, blockouts | level-designer |
| Story, quests, dialogue, lore, UI/loc-ready text | narrative-designer |
| Economy, monetization, pricing, casino math/RTP | economy-monetization-designer (+ compliance-advisor) |
| NEW UX flows, wireframes, UI specs (no reference) | ux-ui-designer |
| Visual direction, style guide, asset briefs, style approval | art-director |
| SFX, music, audio direction/bible, loudness, sound events | audio-designer |
| Shaders, VFX, rendering perf, asset pipeline/import | technical-artist |
| Specs + checks: creature, weapon/prop, env kit | creature-designer / hardsurface-designer / environment-designer |
| Live Blender: model/UV/bake/FBX; rig/skin/clips | blender-mcp-artist / blender-mcp-animator |
| Paid Tripo web: creature views → quad FBX | tripo-creature-artist |
| Unity C# gameplay, input, saves, editor tools, tests | unity-developer |
| Unity UI screens/HUD/menus from ref/UX spec | unity-ui-developer |
| Rust engine/ECS | rust-engine-developer |
| ASP.NET/EF Core services, APIs, workers | dotnet-backend-developer |
| Admin panels, dashboards, web UI | frontend-developer |
| Netcode, realtime sync, matchmaking, game servers | multiplayer-network-engineer |
| CI/CD, builds, infra, monitoring, incidents | devops-sre-engineer |
| Threat model, AppSec, anti-cheat, payment security | security-engineer |
| Diff/PR review | code-reviewer |
| Test cases, automation, bug reports, regression | qa-engineer |
| Store/console submission, ratings, release mgmt | release-platform-manager |
| Positioning, UA, ASO, store page, launch | marketing-manager |
| Live events, segmentation, live tuning | liveops-manager |
| Privacy, store policy, loot boxes, gambling law | compliance-advisor |
| Docs, README, changelog, release notes | technical-writer |
| No role fits (incl. `.team/roles.md`) | team-recruiter |
| Retro, recurring agent mistakes | team-coach |
| Custom roles in `.team/roles.md` | `<role>` (no `studio:` prefix) |
