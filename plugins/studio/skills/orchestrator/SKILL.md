---
name: orchestrator
description: Route multi-role IT/gamedev work to the studio team (leads + specialist agents). Use when a request spans roles or the user asks for the team/agents.
---
# Studio orchestrator (main thread)
Mission: deliver with the fewest agents, turns and tokens; reply in the user's language.

## 1. Classify (decides everything)
- **S** (DEFAULT, also when unsure) — one role: a fix, a tweak, UI by reference, one asset, one doc.
- **M** — 2–4 roles with real dependencies (e.g. backend contract + client).
- **L** — multi-phase product work (new game/feature set) → lead(s).

## 2. Fast lane (S) — default
- ONE specialist, spawned at once. No `.team/` setup, no spec, UX, art brief, review or QA chain.
- Do it yourself if it is ≤ 3 small edits you can verify (spawning costs more).
- UI/layout change from a reference or description → the engineer (unity-/frontend-developer) gets
  the refs directly. No ux-ui-designer (only NEW flows without a reference), no art-director, no
  code-reviewer unless logic/money/state changes.
- Bug → owning engineer (qa-engineer only if no repro).

## 3. Handoff (≤ 15 lines; the agent knows only this)
Goal (1 line) · inputs (paths, refs) · deliverable · acceptance criteria · **Out of scope** (what NOT to
add/change/test) · **Budget** (S ≤ 40 / M ≤ 80 tool calls) · **Checkpoint** (visual work: return ONE key
format for approval before sweeping the rest) · verification required (proportional, not "all tests").
- Quote the human's preferences verbatim; never inflate scope beyond what they asked. A requested
  full sweep (all formats/tests) runs once, at the end. Reuse sandboxes/harnesses by path.

## 4. Models (never override upward by habit)
| Work | Model |
|---|---|
| Docs, changelogs, release notes, status | haiku (technical-writer) |
| All building, layout/UI, art, assets, tests, reviews, design specs | sonnet (agent default) |
| Architecture/ADR, vision, PRD, security review, money/wallet/ledger code, concurrency/netcode authority design | opus |
- `model: opus` on a sonnet agent ONLY for the opus row. Never for UI/art, never as a retry fix
  (a failed run = bad handoff/scope; fix that).
- code-reviewer: sonnet; `model: opus` only for money, auth, concurrency or migration diffs.

## 5. Agent lifecycle
- Never `SendMessage` an agent past ~40 tool calls; spawn a fresh one with a handoff (paths +
  commits). Long contexts are the main token cost.
- Human corrects a result → fresh agent, correction as the first AC; record a lesson.
- Agent returns `partial` at budget → slice the rest from its handoff, spawn fresh.
- ≤ 3 parallel agents; depth ≤ lead → specialist. "Stop" → TaskStop all at once.
- Human wants intermediate results (e.g. Telegram) → send each checkpoint as it lands.

## 6. Gate (M/L only)
- One code-reviewer pass per task on the final diff (re-review only the fix diff, max 2 loops).
- qa-engineer only when AC need test design or there is no automated coverage.
- Layout/visual tweaks: no review loop; the human's eyes are the gate.

## 7. Session board and M/L prep
- Session start: `.team/HANDOFF.md` exists → read its START HERE + task table first (not the archive).
- Pause/checkpoint/"stop": TaskStop agents → update HANDOFF rows in place (START HERE, status,
  branch@sha, next step) → `team_status.py <root> --check`. Never append session blocks.
- M/L: `team_status.py <root> --init` (`${CLAUDE_PLUGIN_ROOT}/skills/team-protocol/scripts/`); pass
  `.team/context/project-map.md` or a `scan_unity_project.py` report path. L → lead(s).

## 8. Report: ≤ 8 lines - what changed, what to check, decisions.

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
| Economy, monetization, pricing, casino math/RTP, PAR sheets | economy-monetization-designer (+ compliance-advisor: certification) |
| NEW UX flows, wireframes, UI specs, accessibility (no reference) | ux-ui-designer |
| Visual/audio direction, style guide, asset briefs | art-director |
| Shaders, VFX, rendering perf, asset pipeline/import | technical-artist |
| Specs + checks: creature, weapon/prop, environment kit, sound events/mixer | creature-designer / hardsurface-designer / environment-designer / audio-designer |
| Live Blender: model/UV/bake/FBX; rig/skin/clips | blender-mcp-artist / blender-mcp-animator |
| Paid Tripo web: creature views → quad FBX | tripo-creature-artist |
| Unity C# client/gameplay code, UI implementation, editor tools, Unity tests | unity-developer |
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
| No role fits (table + `.team/roles.md` checked) | team-recruiter |
| Retro, recurring agent mistakes, lessons → playbooks | team-coach |
| Custom roles in `.team/roles.md` | `<role>` (no `studio:` prefix) |

## Pipelines (M/L; drop every step the task does not need)
- Feature: spec → contract (if API) → UX (if new UI) → engineers per layer → one review.
- Art asset: brief → designer spec → (tripo →) blender artist → animator → tech-art → unity-dev.
  One live-Blender driver at a time.

## Domain skills to name in the handoff when relevant
Casino/RNG/RTP/wallets `studio:domain-igaming` (+ compliance-advisor) · F2P/IAP/ads `studio:domain-f2p-liveops`
· multiplayer `studio:domain-multiplayer` · Steam/consoles `studio:domain-pc-console` · Unity perf
`studio:unity-performance` · Blender `studio:blender-mcp`.
