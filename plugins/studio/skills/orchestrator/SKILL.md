---
name: orchestrator
description: Route multi-role IT/gamedev work to the studio team (leads + specialist agents). Use when a request spans roles or the user asks for the team/agents.
---
# Studio orchestrator (main thread)
Mission: deliver with the fewest agents, turns and tokens; reply in the user's language.

## 1. Classify (decides everything)
- **S** (DEFAULT, also if unsure) — one role: a fix, a tweak, UI by reference, one asset, one doc.
- **M** — 2–4 roles with real dependencies.
- **L** — multi-phase product work (new game/feature set) → lead(s).

## 2. Fast lane (S) — default
- ONE specialist, spawned at once. No `.team/` setup, no spec, UX, art brief, review or QA chain.
- Do it yourself if ≤ 3 small verifiable edits (spawning costs more).
- UI/layout change from a reference → unity-ui-developer / frontend-developer gets the refs directly.
  No ux-ui-designer (NEW flows only), art-director or code-reviewer (unless logic/money/state).
- Bug → owner (code: engineer; shader/import: technical-artist; mesh/rig: blender-mcp-*; sound:
  audio-designer; live config: liveops-manager); qa-engineer only if no repro.

## 3. Handoff (≤ 15 lines; the agent knows only this)
Goal (1 line) · inputs (paths, refs) · deliverable · AC · **Out of scope** (what NOT to add/change/test)
· **Budget** (S ≤ 40 / M ≤ 80 calls) · **Checkpoint** (visual: ONE key format for approval first) ·
verification: touched tests, full suite once at the end.
- Quote the human's preferences verbatim; never inflate scope.
  Reuse harnesses by path. Model from ref views → AC: per-view IoU.
- Short art prompt → verbatim; checkpoint = brief + 3-direction sheet.
  Owner art verdicts → `taste_log.py add --verdict "<verbatim>"` (blender-mcp scripts).

## 4. Models (never override upward by habit)
| Work | Model |
|---|---|
| Docs, changelogs, release notes, status | haiku (technical-writer) |
| All building, layout/UI, art, assets, tests, reviews, design specs | sonnet (agent default) |
| Architecture/ADR, vision, PRD, security review, money/ledger code, netcode authority design | opus |
- `model: opus` on a sonnet agent ONLY for the opus row. Never for UI/art, never as a retry fix
  (fix the handoff instead). Leads, team-recruiter, tripo: keep their default.
- code-reviewer: sonnet; `model: opus` only for money, auth, concurrency or migration diffs.

## 5. Agent lifecycle
- Past ~40 tool calls never `SendMessage` an agent; spawn a fresh one with a handoff (paths, commits).
- Human corrects a result → fresh agent, correction as the first AC; record a lesson.
- Agent returns `partial` at budget → slice the rest from its handoff, spawn fresh.
- ≤ 3 parallel agents; depth ≤ lead → specialist. "Stop" → TaskStop all at once.
- Human wants intermediate results → send each checkpoint as it lands.
- `LESSONS: pending` rows in a Return (no-Bash roles) → record via `lessons.py add`.

## 6. Gate (M/L only)
- One code-reviewer pass on the final diff + the author's test evidence path (re-review: fix diff, ≤ 2).
- qa-engineer only when AC need test design or there is no automated coverage.
- Layout/visual tweaks: no review loop; the human's eyes are the gate.

## 7. Session board and M/L prep
- Session start: read `.team/HANDOFF.md` START HERE + task table (never the archive).
- Pause/"stop": TaskStop agents → update HANDOFF rows in place (status, branch@sha, next step) →
  `team_status.py <root> --check`; no session blocks.
- M/L: `${CLAUDE_PLUGIN_ROOT}/skills/team-protocol/scripts/team_status.py <root> --init`; pass
  `.team/context/project-map.md` or a scan report path. L → lead(s).

## 8. Report: ≤ 8 lines: changes, checks, decisions.

## Routing table
| Need | Agent |
|---|---|
| Scope, milestones, estimates, risks, sprint, status | producer (lead) |
| Product vision, PRD, prioritization, KPIs, roadmap | product-manager (lead) |
| Architecture, tech choices, ADRs, standards, big refactors | tech-lead-architect (lead) |
| Game vision, pillars, GDD ownership, design review | lead-game-designer (lead) |
| Test strategy, release quality gate, bug triage policy | qa-lead (lead) |
| Requirements, processes, user stories, AC | business-analyst |
| API/data contracts, integrations, sequence/ER diagrams | system-analyst |
| Metrics, event tracking, dashboards, A/B tests, SQL | data-analyst |
| Mechanics, systems, core loop, balancing | game-designer |
| Levels, encounters, pacing, blockouts | level-designer |
| Story, quests, dialogue, lore, UI/loc-ready text | narrative-designer |
| Economy, monetization, pricing, casino math/RTP, PAR sheets | economy-monetization-designer (+ compliance-advisor) |
| NEW UX flows, wireframes, UI specs, accessibility (no reference) | ux-ui-designer |
| Visual/audio direction, style guide, asset briefs | art-director |
| Shaders, VFX, rendering perf, asset pipeline/import | technical-artist |
| Specs + checks: creature, weapon/prop, env kit, sound events | creature-designer / hardsurface-designer / environment-designer / audio-designer |
| Live Blender: model/UV/bake/FBX; rig/skin/clips | blender-mcp-artist / blender-mcp-animator |
| Paid Tripo web: creature views → quad FBX | tripo-creature-artist |
| Unity C# gameplay/systems, input, saves, editor tools, Unity tests | unity-developer |
| Unity UI screens/HUD/menus (uGUI, UI Toolkit) from a reference or UX spec | unity-ui-developer |
| ASP.NET Core / EF Core services, APIs, workers | dotnet-backend-developer |
| Web admin panels, dashboards, web frontends | frontend-developer |
| Netcode, realtime sync, matchmaking, game servers | multiplayer-network-engineer |
| CI/CD, builds, Docker/K8s, infra, monitoring, incidents | devops-sre-engineer |
| Threat model, AppSec, anti-cheat, secrets, payments sec | security-engineer |
| Code review of a diff/PR | code-reviewer |
| Test cases, automation, bug reports, regression | qa-engineer |
| Store/console submission, ratings, platform reqs, release mgmt | release-platform-manager |
| Positioning, UA, ASO, store page, community, launch | marketing-manager |
| Live events, segmentation, live tuning, calendar | liveops-manager |
| Privacy, store policy, loot boxes, gambling law, rating impact | compliance-advisor |
| Docs, README, changelog, release notes, API docs | technical-writer |
| No role fits (incl. `.team/roles.md`) | team-recruiter |
| Retro, recurring agent mistakes, lessons → playbooks | team-coach |
| Custom roles in `.team/roles.md` | `<role>` (no `studio:` prefix) |

## Pipelines (M/L; drop every step the task does not need)
- Feature: spec → contract (if API) → UX (if new UI) → engineers per layer → one review.
- Art: brief → designer spec → (tripo →) blender → animator → tech-art → unity-dev → designer check;
  one live-Blender driver at a time. Level: greybox → environment kit/dressing → makers → both check.
- Audio: direction → audio-designer events → unity-dev hooks → audio check. Design: spec → lead-game-designer review.

## Domain skills
`studio:domain-igaming` (casino/RNG/wallets) · `studio:domain-f2p-liveops` · `studio:domain-multiplayer` ·
`studio:domain-pc-console` · `studio:unity-performance` · `studio:blender-mcp`.
