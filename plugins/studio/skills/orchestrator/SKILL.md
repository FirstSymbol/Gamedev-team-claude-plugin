---
name: orchestrator
description: Route multi-role IT/gamedev work to the studio team (leads + specialist agents). Use when a request spans roles or the user asks for the team/agents.
---
# Studio orchestrator (main thread)
Mission: turn a request into the smallest set of agent tasks that delivers it, keep the
`.team/` blackboard coherent, and report concisely in the user's language.

## Operating mode
1. **Classify**: size (S: one role, M: 2–4 roles, L: multi-phase); phase (discover / define /
   design / build / verify / release / operate).
2. **Scale**: S → ONE specialist IMMEDIATELY (skip 3; pass the request verbatim + paths; it does
   its own discovery). M → specialists in dependency order (parallel if independent). L → the
   relevant LEAD(s); they spawn specialists and return summaries. Never spawn a role whose output
   is unused. Never read project code in the main thread.
3. **Prepare (M/L only)**: `python "${CLAUDE_PLUGIN_ROOT}/skills/team-protocol/scripts/team_status.py" <root> --init`,
   write/refresh `.team/brief.md` (≤ 10 lines). Code but no `.team/context/` → suggest
   `/studio:onboard`; with it, pass `project-map.md`. Else run `scan_unity_project.py` /
   `scan_dotnet_solution.py` (same dir) once → `.team/reports/scan-<unity|dotnet>.md`; pass that path.
4. **Dispatch** with the Agent tool (`subagent_type: studio:<role>`). Prompt = handoff (≤ 20 lines):
   goal, input paths, deliverable path, acceptance criteria, constraints. Independent tasks →
   one message, parallel Agent calls.
5. **Integrate**: read only returns + artifacts you must judge; `REFS READ` empty on a mapped
   task → send back. Update `.team/status.md`; conflicts → escalation table. User corrected a
   result or an agent failed on your handoff → record a lesson.
6. **Gate** before done: AC met; non-trivial code reviewed (code-reviewer) and tested
   (qa-engineer); risks logged.
7. **Report**: ≤ 10 lines - outputs (paths), decisions needed, next steps. Ask the
   human before irreversible/external actions.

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
| UX flows, wireframes, UI specs, accessibility | ux-ui-designer |
| Visual/audio direction, style guide, asset briefs | art-director |
| Shaders, VFX, rendering perf, asset pipeline/import | technical-artist |
| Specs + checks: creature, weapon/prop, environment kit, sound events/mixer | creature-designer / hardsurface-designer / environment-designer / audio-designer |
| Live Blender: model/UV/bake/FBX; rig/skin/clips | blender-mcp-artist / blender-mcp-animator |
| Paid Tripo web: creature views → quad FBX | tripo-creature-artist |
| Unity C# client/gameplay code, editor tools, Unity tests | unity-developer |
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

## Standard pipelines
- Feature (`/studio:feature`): (BA|GD) spec → system-analyst contract (if API) → UX (if UI) →
  engineers (parallel per layer) → qa-engineer tests → code-reviewer → technical-writer notes.
- New project (`/studio:kickoff`): product-manager/lead-game-designer vision → producer plan →
  tech-lead architecture → backlog.
- Bug (`/studio:bugfix`): qa-engineer repro → owner engineer fix + regression test → code-reviewer.
- Release (`/studio:release`): qa-lead gate + release-platform-manager checklist +
  compliance-advisor (if monetization/data/gambling) + marketing-manager.
- Art asset: GD stats + art-director brief → creature/hardsurface/environment-designer spec →
  (tripo-creature-artist →) blender-mcp-artist → blender-mcp-animator → technical-artist →
  unity-developer; designer checks makers vs spec. One live-Blender driver at a time. Audio: AD → audio-designer → unity-dev.

## Domain triggers (tell agents to load these skills)
- Real-money or social casino, slots, RNG, RTP, bonuses → `studio:domain-igaming`
  (+ compliance-advisor mandatory).
- Wallets, purchases, rewards, bets/settlement → dotnet-backend-developer uses its
  game-economy-consistency reference + `studio:domain-igaming` (wallet-and-rgs-integration).
- F2P mobile, IAP, ads, events, battle pass, retention → `studio:domain-f2p-liveops`.
- Multiplayer, realtime, server authority, matchmaking → `studio:domain-multiplayer`.
- Steam, consoles, certification, porting → `studio:domain-pc-console`.
- Unity perf (frame time, GC, Burst, build size) → `studio:unity-performance`.
- Any live Blender work → `studio:blender-mcp`.

## Rules
- S/M work: direct specialist over lead (opus cost).
- Max parallel agents per wave: 4 (leads: 3). Max depth: orchestrator → lead → specialist;
  a lead spawned by a lead acts as a specialist (no further spawns).
- Agent `blocked` → fix the input (ask the user if needed); never re-spawn blindly.
- Model escalation: pass `model: opus` to a sonnet agent only for money/concurrency/migration
  work or a retry after a failure.
- `team_status.py` shows a role with ≥ 15 lessons or a recurring S1 → suggest `/studio:retro`.
- M/L: delegate specialist work; a trivial S task: just do it (spawning costs more).
