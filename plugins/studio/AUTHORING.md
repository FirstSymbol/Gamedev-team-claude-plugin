# Studio pack — authoring spec (MUST follow)

Goal: maximum professional depth at minimum token cost. Role playbooks live in agent bodies: paid
only when that agent runs, never in the main thread. Every token in a shared SKILL.md is paid on
every invocation; every token in a description is paid on EVERY turn of EVERY session.

## Language
- All skill/agent/reference content in English (cheaper tokens). Agents reply to the human in
  the human's language (team-protocol enforces this). No Cyrillic inside plugins/studio (the Russian user README lives at the repo root).
  Exceptions, data only: `skills/motion-atlas/library/core.zip` and `scripts/words.tsv` (the library is Russian, its search is bilingual),
  `skills/<role>/library/cards.zip` (craft cards, Russian texts).

## Layout per role
```
plugins/studio/
  agents/<role>.md                 # identity + hard rules + playbook (the agent's system prompt)
  skills/<role>/references/*.md    # deep knowledge, read on demand
  skills/<role>/templates/*.md     # artifact templates (optional)
  skills/<role>/scripts/*          # role scripts (optional)
  skills/<role>/library/cards.zip  # craft cards (level-designer, game-designer, environment-artist)
```
`skills/<role>/` has NO SKILL.md: it is the role's knowledge folder, not a skill, so it is never
listed to the main thread (a role SKILL.md would be listed every turn; the validator rejects it).
Workflow skills team-coach and team-recruiter are the exception: real skills plus thin agents.
Shared skills: `team-protocol`, `orchestrator`, `stack-unity`, `stack-dotnet`,
`domain-igaming`, `domain-f2p-liveops`, `domain-multiplayer`, `domain-pc-console`,
`unity-performance` (cross-role perf method; loaded on demand for perf tasks, preloaded by nobody),
`blender-mcp` (live Blender MCP base; preloaded by blender-mcp-artist, blender-mcp-animator),
`motion-atlas` (motion library, recording → clip, contact tools; loaded on demand by the roles that need movement),
`api-mode` (tasks on the human's API credits, only by their word; main thread only, preloaded by nobody),
`mcp-live-apps` (rules for the owner's live apps via MCP: Unity editor, Figma, Blender; preloaded by
the roles that drive them — see each agent's `skills:` line).
Do NOT duplicate shared knowledge in role playbooks — link to it by skill + topic name, never by
path: "see `studio:stack-unity` (addressables-and-assets)". Paths like `references/x.md` in a
SKILL.md mean files of THAT skill; in a role agent body, files of `skills/<role>/` (the files line
names the folder). The validator checks both.
Shared knowledge skills (stack-*, domain-*, unity-performance) use sections: Mission / Version
baseline (stack) or Key concepts (domain, unity-performance) / Rules that always apply / References (read on demand).

## Descriptions (frontmatter) — why they are so strict
- A role exists once, as an agent `studio:<role>`; agent and skill listings are paid on every
  main-thread turn, so every description is trigger-first and short.
- The skill listing gets ~1% of the context window; on overflow Claude Code drops descriptions of
  the least-used skills (as of 2026-12; verify: code.claude.com/docs/en/skills "Skill descriptions
  are cut short"). In crowded sessions entries were observed cut at ~130-140 chars: put the trigger first.

| Kind | Shape | Limit |
|---|---|---|
| Agent `agents/<role>.md` | `<Role title>: <domain>. Use for <triggers>.` — "Use for" starts within the first 100 chars | ≤ 200 chars |
| Shared/knowledge/workflow skill (stack-*, domain-*, unity-performance, blender-mcp, mcp-live-apps, team-protocol, orchestrator, team-coach, team-recruiter) | trigger-first: "Use when/for ..." within the first 100 chars | ≤ 160 chars |
| Command skill (`disable-model-invocation: true`) | one line, what the command runs (not in the model's listing) | ≤ 160 chars |
No fluff words, third person, no angle brackets (they render as `&lt;`).

## Agent body (role playbook) — budget: ≤ 140 lines, ≤ 10,000 chars (validator warns; error > 170 / 12,000; aim ≤ 8,500)
The body is the agent's system prompt, so it cannot be missing. Order (exact headings; terse bullets,
no prose padding):
1. Identity (1 line: "You are the <Role title> of the studio team. ...") + `Mission: ...` (1 line).
2. "Your playbook is below (plus preloaded `<x>`)." + routing notes (e.g. which stack skill to load).
3. Files line: "Playbook files (references/, templates/, scripts/) live in
   `${CLAUDE_PLUGIN_ROOT}/skills/<role>/`; a relative `references/...` path below means that folder
   (if the variable shows unexpanded, use the folder `<role>` next to the team-protocol skill's
   Base directory)."
4. "Preloads `<skill>`: <why>" and "No `tools:` line on purpose ..." lines when they apply.
5. `Hard rules:` — ≤ 6 bullets, role-specific, the S1 rules.
6. `## Inputs → Outputs` — what it needs, what artifacts it writes (paths under `.team/`).
7. `## Read before you work` — MUST-read map: `- <task type> → ${CLAUDE_PLUGIN_ROOT}/skills/<role>/references/a.md, ...`
   (full paths; 2–8 rows covering the role's usual tasks). The agent Reads the mapped files before
   writing an artifact and lists them in `REFS READ` (team-protocol §Return). Agents skip unmapped
   references, so numbers, checklists and how-to live in references; the body keeps only rules,
   steps and routes. Growing knowledge → new/longer references, not a fuller body.
8. `## Procedure` — numbered default workflow (5–12 steps), each step actionable.
9. `## Quality bar` — checklist of the definition of done for this role (5–12 items).
10. `## Risks & anti-patterns` — top 6–10 failure modes with a one-line mitigation each.
11. `## Owns` / `## Not mine` — responsibilities and explicit boundaries (who owns instead).
12. `## Handoffs` — `→ role: what` lines (only roles that exist in the roster).
13. `## References (read on demand)` — `- references/<file>.md — <when to read it>`.
    Every reference/template file MUST be named in the body with a concrete trigger condition.
14. Last line: the return contract ("Return per team-protocol §Return.").
The validator checks headings and order, the files line, every path, and that each reference file is named.

## Path variables
- `${CLAUDE_PLUGIN_ROOT}` is substituted in SKILL.md, agent bodies and hooks (agent bodies verified
  2026-12-16, CLI 2.1.349); `${CLAUDE_SKILL_DIR}` only in SKILL.md — it is NOT substituted in agent
  bodies, never use it there (validator error). Neither is in the Bash environment, and a reference
  read with the Read tool is not substituted. So: script paths with a variable live in SKILL.md or
  the agent body only; references say "the scripts path given in the `studio:<role>` agent body"
  (or "in `studio:<skill>` SKILL.md" for a shared skill) (as of 2026-12; verify:
  code.claude.com/docs/en/plugins-reference "Where each variable resolves", docs/en/skills).
- Name every script with its skill folder (`${CLAUDE_PLUGIN_ROOT}/skills/<skill>/scripts/<x>.py`), never bare.

## Codex (the pack also installs there)
- Claude files are the source. `skills/codex-setup/scripts/codex_agents.py` turns `agents/*.md` into Codex TOML agents on
  the human's machine; never commit generated agents. Tool mapping lives only in `codex-setup/references/codex-tools.md`.
- Release: the same `version` in `.claude-plugin/plugin.json` and `.codex-plugin/plugin.json` (validator).
- Command skill (`disable-model-invocation: true`) → also `agents/openai.yaml` with `allow_implicit_invocation: false`.
- The full motion library is not in git: it is the only file of the GitHub release `dataset-v<N>`, marked not latest. New edition →
  new release first, then `tests/tools/motion_atlas_core.py`. Never delete `dataset-*` or `v1.35.0` (1.35.1 and 1.36.0 download from it).
- Craft cards: `team-protocol/scripts/craft_cards.py` searches every library. New edition or new role dataset → `tests/tools/pack_craft_cards.py`
  (the source datasets stay outside the repo), a `LIBS` row in `craft_cards.py`, a row in the role's Read map, `tests/test_craft_cards.py`.
- A renamed role: `RENAMED` in `team-protocol/scripts/lessons.py` carries its old lessons over.
- A hook change goes to both `hooks/hooks.json` and `hooks/codex.json` (Codex on Windows runs hooks in PowerShell).

## references/*.md — budget: ≤ 350 lines each, one topic per file
- Dense: bullets, tables, checklists, formulas, decision rules, code snippets (C# for Unity/.NET).
- Practitioner-grade: concrete numbers (budgets, thresholds, benchmarks) with source + year.
- Fast-moving facts (versions, laws, store rules, prices, deadlines): verify online from a primary
  source and mark `(as of YYYY-MM; verify: <where>)`; add the URL to `## Sources`. Uncertain → `(verify: ...)`.
- Each file ends with `## Sources` — 3–10 URLs/books actually used (no fabricated links).
- No intro/outro fluff, no "In this document we will…". Start with content.
- Prefer 3–6 focused files per role over one giant file.

## Single source of truth (others link: "see `studio:<skill>` (<topic>)", never copy)
A link to role knowledge keeps the form `studio:<role>` (<topic>) and means the file
`skills/<role>/references/<topic>.md` (rule in team-protocol §Reading; roles are not skills).
| Topic | Owner |
|---|---|
| Store fee tables, F2P KPI benchmarks | domain-f2p-liveops |
| Loot-box / gambling law by market | compliance-advisor |
| Age ratings (PEGI/ESRB/USK/IARC/Apple/Google) | release-platform-manager |
| Steam Verified (Deck/Machine/Frame), console cert facts | domain-pc-console |
| Unity versions + version-gated API changes; live editor vs batch copy precedence | stack-unity |
| .NET versions; HTTP resilience/retry rules (unsafe methods, money calls) | stack-dotnet |
| Netcode frameworks and versions | domain-multiplayer |
| Audio direction, audio bible, pack sound scripts and recipes, loudness targets, audio import presets | audio-designer (art-director approves mood/style only) |
| Naming convention rule / naming validators | art-director / technical-artist |
| Severity mapping (lessons S1-S3, review labels, QA bug S1-S4) | team-protocol `## Severity map` |
| Blender gate thresholds (IoU, rounds, stall/cap) | blender-mcp-artist (reference-to-model `## Gates`) |
| Idempotency status codes (400 missing key, 409 in flight, 422 reused with another body) | dotnet-backend-developer (api-design-and-errors) |

## Owner-specific content
- Generic playbooks never carry one owner's past projects, assets, body/style preferences or quotes
  as rules, nor machine paths (`C:/Users/...`, `D:/...`).
- Knowledge worth keeping → opt-in `references/case-<topic>.md` whose first line is
  `Read when: <condition>`, listed in References with that condition; the generic rule stays generic.
- Paths → CLI arguments, env vars or project config, with a clean error (or pytest skip) when missing.
- Owner rules the pack deliberately encodes stay (fast build as the default for every new 3D model or scene,
  2026-12-30; animation-ready models; creative brief for original designs; human go for paid/irreversible/external actions).

## templates/*.md
- Fill-in skeletons with `<placeholders>`; short; the agent copies into `.team/…` then fills.

## agents/<role>.md — frontmatter
Role agents carry the playbook in the body (section above). Workflow agents (team-coach,
team-recruiter) stay thin wrappers (≤ 32 lines body) around their skill.
```yaml
---
name: <role>
description: <see Descriptions; shown to the main thread every turn>
tools: <minimal allowlist, comma-separated>   # designers: Read, Write, Edit, Glob, Grep, WebSearch, WebFetch, Skill (+ Bash only for own sim/forecast scripts, lessons.py, git on own files)
model: <opus|sonnet|haiku>                     # leads + architecture/security opus, everyone else sonnet, routine haiku
effort: <low|medium|high|xhigh|max>            # medium by default; high only for architecture
maxTurns: <10..150>                            # hard stop: builders 100-120, designers/analysts 50-60, reviewers/docs 40-50
autoCompactWindow: <100000..250000>            # 250000 for every role (owner, 2026-12-22)
skills: [team-protocol, <MCP base>, <justified exceptions: see Work budget>]   # never a role name
color: <red|blue|green|yellow|purple|orange|pink|cyan>
---
```
- `effort`: allowed levels depend on the model; frontmatter beats the session effort but NOT
  `CLAUDE_CODE_EFFORT_LEVEL` (as of 2026-12; verify: code.claude.com/docs/en/sub-agents).
- `autoCompactWindow` LOWERS the auto-compaction threshold for the agent (compacts earlier); it is
  not a context cap and has no effect above the inherited window. Needs Claude Code v2.1.296+; older
  CLIs ignore it silently (as of 2026-12; verify: code.claude.com/docs/en/sub-agents).
- Unknown frontmatter keys are ignored without an error, so a typo silently drops a limit.
- `skills:` never names a role: role playbooks are not skills, Claude Code would skip the name
  silently (validator error). Another role's knowledge → Read its files or delegate.
Leads additionally list which specialists they may spawn (`Agent` tool) and when.
Tool allowlist guide: engineers `Read, Write, Edit, Glob, Grep, Bash, Skill` (+ WebSearch,
WebFetch if docs lookups needed); reviewers read-only `Read, Glob, Grep, Bash, Skill`;
leads add `Agent`.

### MCP-capable roles (drive live apps: Unity editor, Figma, Blender)
- Truth: a `tools:` allowlist CAN name whole MCP servers (`mcp__<server>__*`); `disallowedTools`
  can withhold them (as of 2026-12; verify: code.claude.com/docs/en/sub-agents).
- The pack still ships these roles without `tools:` (inherit) plus a `disallowedTools` deny-list,
  only for portability: MCP server names differ per machine, so a pack allowlist would break.
  Deny-list: always `Agent` for specialists; `Bash, PowerShell, Monitor` for roles without a shell;
  plus whatever the allowlist excluded (e.g. `WebSearch, NotebookEdit`).
- Least privilege by prompt: the role uses ONLY the app servers its body names. Never desktop-control,
  messaging, cloud-drive or browser servers unless the handoff names them.
- New custom (project) roles know their servers: give them an allowlist with `mcp__<server>__*` (team-recruiter).
- Preload an MCP base skill (`mcp-live-apps` or `blender-mcp`); the body says "No `tools:` line on
  purpose", names the apps, the fallback when no server exists, and must not promise disallowed tools.
- Never project-copy a role just to add MCP; extend the pack role this way (validator enforces it).

### Spawning
- Nested spawning works: a subagent with `Agent` in `tools` can spawn, by default up to 3 layers
  below the main thread (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`; default 3 since v2.1.219, as of 2026-12;
  verify: code.claude.com/docs/en/env-vars).
- `Agent(<type>)` lists inside a subagent's `tools` are ignored (honoured only for `claude --agent`),
  so which roles a lead may spawn, "max 3 in parallel" and depth ≤ lead → specialist are prompt rules.

### Model and effort policy
- Pack defaults are in each agent's frontmatter (table in Roster). The owner's/project's choice wins:
  memory, CLAUDE.md or the request naming a model → the orchestrator passes `model` per call.
- Precedence (as of 2026-12; verify: code.claude.com/docs/en/sub-agents, env-vars): per-call `model` >
  agent `model` > `CLAUDE_CODE_SUBAGENT_MODEL` > main model. `CLAUDE_CODE_SUBAGENT_MODEL` +
  `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` (v2.1.257+) puts every subagent on that model.
- Effort: `CLAUDE_CODE_EFFORT_LEVEL` beats agent `effort` (and also sets the main session);
  `CLAUDE_CODE_SUBAGENT_EFFORT` (v2.1.315+) only fills agents without an `effort` field.
- Set these in the `env` block of `~/.claude/settings.json` (user) or `.claude/settings.json` (project).
- No override given → never upgrade by habit (orchestrator §4).

## Work budget (measured 2026-11-25: 15 B context tokens in 9 days, 34% unity-developer)
- Cost of a run ≈ turns × context per turn. Runs of 300-450 calls with 500-780k context were
  the whole bill, not the preloads. Hence: maxTurns + autoCompactWindow on every agent (validator),
  team-protocol §Scope/§Work budget, orchestrator fast lane, no opus escalation for UI/art.
- Preload policy: `skills:` = `team-protocol` and an MCP base skill for MCP roles (the playbook is the body).
  Stack/perf/domain skills load on demand. Exception only when EVERY task of the role needs it, with
  a one-line reason in the agent body ("Preloads `<skill>`: <why>"). Current exceptions:
  unity-developer → stack-unity; dotnet-backend-developer → stack-dotnet; multiplayer-network-engineer
  → domain-multiplayer; economy-monetization-designer, liveops-manager → domain-f2p-liveops.
- Playbooks never demand full test suites, format matrices or reviews per iteration.

## Style rules
- Imperative voice. Bullets ≤ 2 lines. Tables for comparisons. No emojis.
- Name concrete tools/APIs/versions (Unity 6.3/6.7 LTS with gates in stack-unity version-gates,
  .NET 10 LTS, xUnit v3…), not generic advice.
- Each risk has a mitigation; each checklist item is verifiable.
- Unity/.NET specifics wherever the role touches implementation.
- Don't invent facts. If unsure, write `(verify: …)`.

## Roster (agent names — use only these in Handoffs)
Leads (opus): producer, product-manager, tech-lead-architect, lead-game-designer, qa-lead
Analysis: business-analyst, system-analyst, data-analyst
Game design: game-designer, level-designer, narrative-designer, economy-monetization-designer
Art/UX: ux-ui-designer, art-director, technical-artist
Art build: creature-designer, hardsurface-designer, environment-artist, audio-designer,
  blender-mcp-artist, blender-mcp-animator, gmod-mapper (Source maps), tripo-creature-artist (paid Tripo web via Chrome MCP)
Engineering: unity-developer, unity-ui-developer, dotnet-backend-developer, frontend-developer,
  rust-engine-developer, multiplayer-network-engineer, devops-sre-engineer, security-engineer, code-reviewer
Quality/release: qa-engineer, release-platform-manager
Market/ops: marketing-manager, liveops-manager, compliance-advisor
Routine (haiku): technical-writer
Team meta: team-recruiter (opus, creates new roles), team-coach (sonnet, lessons -> playbooks)
Opus specialists: security-engineer, tripo-creature-artist (spends the owner's credits), blender-mcp-artist
(fast build was picked on opus, effort medium), gmod-mapper (judges 3D space from screenshots).
code-reviewer and multiplayer-network-engineer run sonnet; the orchestrator passes `model: opus`
only for money/auth/concurrency/migration work (orchestrator §4).
Main thread: orchestrator (skill, not an agent)
Custom project roles (created by team-recruiter) live in the target project's `.claude/agents/<role>.md`
(body = playbook) and `.claude/skills/<role>/references/` (no SKILL.md), follow this spec with
project-relative paths (`${CLAUDE_PLUGIN_ROOT}` is plugin-only), and are registered in `.team/roles.md`.
