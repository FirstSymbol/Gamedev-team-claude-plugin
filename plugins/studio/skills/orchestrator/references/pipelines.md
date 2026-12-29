# M/L pipelines (orchestrator)
Read when: planning an M/L task, before spawning the first wave, or any 3D modeling task (§3D).
Drop every step the task does not need; S tasks never use a pipeline (fast lane). One writer per file set
(SKILL.md §6) holds in every row.

## Art handoff
- Model from ref views → AC: per-view IoU.
- Split every asset first: static or moved only by its rig = 3D model; length or shape that changes per level
  or at runtime (vines, cables, beams) = shader, spline or code. Say so, or modelers copy it from the picture.
- Look, feel, placement: a rough draft (1-3 variants, labelled rough) first; full checks after the human's pick.
- Shape or motion disputed → human-tools.md.
- Short art prompt → verbatim; checkpoint = brief + 3-direction sheet.
- Owner art verdicts → `taste_log.py add --verdict "<verbatim>"` (in the
  `blender-mcp` skill folder next to this skill, `scripts/`).

## 3D (owner's pick, 2026-12-30: fast build, one agent per object or scene; replaces the split of 2026-12-22)
1. One agent makes the whole object, building or small scene. Reference: a district of 6 furnished houses,
   gardens and a square took one agent 32 min; a single prop 6-10 min.
2. Handoff = the human's wish verbatim + photos (paths) or "no references, invent it" + what must be there + real
   sizes + triangle limit + which views to render + output folder. Way of working: the agent's own fast-build.md; do
   not add sketches, directions, spec chains, measured gates or extra checks the human did not ask for.
3. Time limit only if the human names one. Budget: object ≤ 40 calls, scene ≤ 80. Rounds ≤ 4, more on request.
4. Several independent assets → one agent each in ONE message (≤ 4), own folder and files. They share the GPU through
   `build_log.py --gpu`; no other render lock.
5. Split ONE model or scene only if the human asks, or it is far bigger than a district: freeze a contract file first
   (axes, origins, seams, budgets, names, materials), own files per part, one agent assembles.
6. The human compares variants → same brief for all, one page with the renders side by side and the times.
7. Game asset → the same agent goes on to UV, bake, LODs, FBX after the look is accepted (its playbook, steps 5-10).

## Pipelines
- Feature: spec → contract (if API) → UX (if new UI) → engineers per layer (waves of ≤ 3) → one review.
- Art: brief → designer spec → (tripo →) blender → animator → tech-art → unity-dev → designer check;
  one live-Blender driver at a time. Level: greybox → environment kit/dressing → makers → both check.
- Audio: audio-designer direction + events → renders with checker pass → owner listens → unity-dev hooks → audio check.
- Design: spec → lead-game-designer review.
- Name the shared skills each step needs in its brief (e.g. `studio:domain-igaming`).

## Sources
- Cognition, multi-agent systems in practice (one writer; extra agents add intelligence, not actions) https://cognition.com/blog/multi-agents-working
- LangChain, benchmarking multi-agent architectures (supervisor forwarding verbatim) https://www.langchain.com/blog/benchmarking-multi-agent-architectures
- Anthropic, how we built our multi-agent research system (brief contents) https://www.anthropic.com/engineering/multi-agent-research-system
