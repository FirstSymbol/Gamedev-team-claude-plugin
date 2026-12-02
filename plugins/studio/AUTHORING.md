# Studio pack — authoring spec (MUST follow)

Goal: maximum professional depth at minimum token cost. Every token in a SKILL.md is paid on
every invocation; every token in a description is paid on EVERY turn of EVERY session.

## Language
- All skill/agent/reference content in English (cheaper tokens). Agents reply to the human in
  the human's language (team-protocol enforces this). No Cyrillic inside plugins/studio (the Russian user README lives at the repo root).

## Layout per role
```
plugins/studio/
  agents/<role>.md                 # thin wrapper: identity + preloaded skills
  skills/<role>/SKILL.md           # lean playbook (core, always loaded with the agent)
  skills/<role>/references/*.md    # deep knowledge, read on demand
  skills/<role>/templates/*.md     # artifact templates (optional)
```
Shared skills: `team-protocol`, `orchestrator`, `stack-unity`, `stack-dotnet`,
`domain-igaming`, `domain-f2p-liveops`, `domain-multiplayer`, `domain-pc-console`,
`unity-performance` (cross-role perf method; loaded on demand for perf tasks, preloaded by nobody),
`blender-mcp` (live Blender MCP base; preloaded by blender-mcp-artist, blender-mcp-animator),
`mcp-live-apps` (rules for the owner's live apps via MCP: Unity editor, Figma, Blender; preloaded by
technical-artist, ux-ui-designer, art-director, unity-developer, unity-ui-developer, level-designer, qa-engineer,
tripo-creature-artist).
Do NOT duplicate shared knowledge in role skills — link to it by skill + topic name, never by
path: "see `studio:stack-unity` (addressables-and-assets)". Paths like `references/x.md` in a
SKILL.md always mean files of THAT skill (the validator checks them).
Shared knowledge skills (stack-*, domain-*, unity-performance) use sections: Mission / Version
baseline (stack) or Key concepts (domain, unity-performance) / Rules that always apply / References (read on demand).

## SKILL.md (role) — budget: ≤ 130 lines, ≤ 7,000 chars (validator limits; aim lower)
Frontmatter:
```yaml
---
name: <role>                 # kebab-case, equals folder name
description: <≤ 170 chars, trigger-first: WHAT domain + WHEN to use. No fluff words.>
---
```
Body sections, in this order (use exactly these headings; terse bullets, no prose padding):
1. `# <Role title>` + one-line **Mission**.
2. `## Owns` / `## Not mine` — responsibilities and explicit boundaries (who owns instead).
3. `## Inputs → Outputs` — what it needs, what artifacts it writes (paths under `.team/`).
3a. `## Read before you work` — MUST-read map: `- <task type> → references/a.md, references/b.md`
   (2–8 rows covering the role's usual tasks). The agent Reads the mapped files before writing an
   artifact and lists them in `REFS READ` (team-protocol §Return). Agents skip unmapped
   references, so numbers, checklists and how-to live in references; SKILL.md keeps only rules,
   steps and routes. Growing knowledge → new/longer references, not a fuller SKILL.md (aim ≤ 6,000 chars).
4. `## Procedure` — numbered default workflow (5–12 steps), each step actionable.
5. `## Quality bar` — checklist of the definition of done for this role (5–12 items).
6. `## Risks & anti-patterns` — top 6–10 failure modes with a one-line mitigation each.
7. `## Handoffs` — `→ role: what` lines (only roles that exist in the roster).
8. `## References (read on demand)` — `- references/<file>.md — <when to read it>`.
   Every reference file MUST be listed here with a concrete trigger condition.

## references/*.md — budget: ≤ 350 lines each, one topic per file
- Dense: bullets, tables, checklists, formulas, decision rules, code snippets (C# for Unity/.NET).
- Practitioner-grade: concrete numbers (budgets, thresholds, benchmarks) with source + year.
- Mark uncertain or fast-moving facts with `(verify: <what/where>)`.
- Each file ends with `## Sources` — 3–10 URLs/books actually used (no fabricated links).
- No intro/outro fluff, no "In this document we will…". Start with content.
- Prefer 3–6 focused files per role over one giant file.

## templates/*.md
- Fill-in skeletons with `<placeholders>`; short; the agent copies into `.team/…` then fills.

## agents/<role>.md — thin wrapper (≤ 32 lines body)
```yaml
---
name: <role>
description: <≤ 210 chars. "<Role>: <scope>. Use for <triggers>." Shown to the orchestrator every turn.>
tools: <minimal whitelist, comma-separated>   # designers: Read, Write, Edit, Glob, Grep, WebSearch, WebFetch, Skill (+ Bash only for own sim/forecast scripts, lessons.py, git on own files)
# MCP-capable roles: no tools: line; disallowedTools: <denylist> instead (see below)
model: <opus|sonnet|haiku>                     # leads + architecture/security opus, everyone else sonnet, routine haiku
effort: <low|medium|high>                      # medium by default; high only for architecture
maxTurns: <10..150>                            # hard stop: builders 100-120, designers/analysts 50-60, reviewers/docs 40-50
autoCompactWindow: <100000..200000>            # builders 150000, others 120000 (caps context per call)
skills: [team-protocol, <role>, <shared/domain skills it always needs>]
color: <red|blue|green|yellow|purple|orange|pink|cyan>
---
```
Body: identity (1–2 lines), "Your playbook is the preloaded `<role>` skill; if it is not in
context, invoke Skill `studio:<role>` first.", role-specific hard rules (≤ 6 bullets),
and the return contract reminder ("Return per team-protocol §Return").
Leads additionally list which specialists they may spawn (`Agent` tool) and when.
Tool whitelist guide: engineers `Read, Write, Edit, Glob, Grep, Bash, Skill` (+ WebSearch,
WebFetch if docs lookups needed); reviewers read-only `Read, Glob, Grep, Bash, Skill`;
leads add `Agent`.
MCP-capable roles (drive live apps: Unity editor, Figma, Blender): a `tools:` whitelist strips
every MCP tool, so omit `tools:` (inherit the session's tools) and keep the whitelist intent with
`disallowedTools`: always `Agent` for specialists; `Bash, PowerShell, Monitor` for roles without a
shell; plus whatever else the whitelist excluded (e.g. `WebSearch, NotebookEdit`). Preload an MCP
base skill (`mcp-live-apps` or `blender-mcp`); the body says "No `tools:` line on purpose", names the
apps, the fallback when no server exists, and must not promise tools that are disallowed.
Never project-copy a role just to add MCP; extend the pack role this way (validator enforces it).

## Work budget (measured 2026-11-25: 15 B context tokens in 9 days, 34% unity-developer)
- Cost of a run ≈ turns × context per turn. Runs of 300-450 calls with 500-780k context were
  the whole bill, not the preloads. Hence: maxTurns + autoCompactWindow on every agent (validator),
  team-protocol §Scope/§Work budget, orchestrator fast lane, no opus escalation for UI/art.
- Preload only what EVERY task of the role needs; stack/perf/domain skills load on demand.
- Playbooks never demand full test suites, format matrices or reviews per iteration.

## Style rules
- Imperative voice. Bullets ≤ 2 lines. Tables for comparisons. No emojis.
- Name concrete tools/APIs/versions (Unity 6.3 LTS, .NET 10 LTS, xUnit v3…), not generic advice.
- Each risk has a mitigation; each checklist item is verifiable.
- Unity/.NET specifics wherever the role touches implementation.
- Don't invent facts. If unsure, write `(verify: …)`.

## Roster (agent names — use only these in Handoffs)
Leads (opus): producer, product-manager, tech-lead-architect, lead-game-designer, qa-lead
Analysis: business-analyst, system-analyst, data-analyst
Game design: game-designer, level-designer, narrative-designer, economy-monetization-designer
Art/UX: ux-ui-designer, art-director, technical-artist
Art build: creature-designer, hardsurface-designer, environment-designer, audio-designer,
  blender-mcp-artist, blender-mcp-animator, tripo-creature-artist (paid Tripo web via Chrome MCP)
Engineering: unity-developer, unity-ui-developer, dotnet-backend-developer, frontend-developer,
  multiplayer-network-engineer, devops-sre-engineer, security-engineer, code-reviewer
Quality/release: qa-engineer, release-platform-manager
Market/ops: marketing-manager, liveops-manager, compliance-advisor
Routine (haiku): technical-writer
Team meta: team-recruiter (opus, creates new roles), team-coach (sonnet, lessons -> playbooks)
Opus specialists: security-engineer, tripo-creature-artist (spends the owner's credits).
code-reviewer and multiplayer-network-engineer run sonnet; the orchestrator passes `model: opus`
only for money/auth/concurrency/migration work (orchestrator §4).
Main thread: orchestrator (skill, not an agent)
Custom project roles (created by team-recruiter) live in the target project's `.claude/agents/`
and `.claude/skills/`, follow this spec, and are registered in `.team/roles.md`.
