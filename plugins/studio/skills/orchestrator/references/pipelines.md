# M/L pipelines (orchestrator)
Read when: planning an M/L task, before spawning the first wave, or any 3D modeling task (§3D split).
Drop every step the task does not need; S tasks never use a pipeline (fast lane; 3D split is the
exception). One writer per file set (SKILL.md §6) holds in every row.

## Art handoff
- Model from ref views → AC: per-view IoU.
- Split every asset first: static or moved only by its rig = 3D model; length or shape that changes per level
  or at runtime (vines, cables, beams) = shader, spline or code. Say so, or modelers copy it from the picture.
- Look, feel, placement: a rough draft (1-3 variants, labelled rough) first; full checks after the human's pick.
- Shape or motion disputed → human-tools.md.
- Short art prompt → verbatim; checkpoint = brief + 3-direction sheet.
- Owner art verdicts → `taste_log.py add --verdict "<verbatim>"` (in the
  `blender-mcp` skill folder next to this skill, `scripts/`).

## 3D split (owner, 2026-12-22: one agent took modeling tasks that three or four could share)
1. Cut into 2-4 pieces that need nothing from each other: separate assets; kit modules; parts of one
   model (head / torso / arms / legs, hull / turret / tracks). Mirrored or repeated parts = one piece.
   Do not split a continuous surface (one organic skin) or a job one agent ends in ~15 calls.
2. Freeze the shared contract BEFORE spawning, in one file all handoffs cite: approved blueprint,
   units and axes, origin + pivot per part, joint positions, seam/overlap sizes, bbox and tris budget
   per part, naming prefix, materials and palette. No approved blueprint yet → one agent makes it first.
3. Spawn all part agents in ONE message (`studio:blender-mcp-artist`, ≤ 4). Each handoff: its piece,
   the contract path, its OWN generator + output files (never a shared library: propose changes in
   NEXT), headless only, light checks, no commits outside its files.
4. When all return, one agent (fresh, or the author of the biggest part) assembles: joins the parts,
   fixes seams, then runs UV pack, bake, LODs, final renders, validator, FBX and the single live push.
5. One part late or `partial` → respawn only that part; the assembler never remodels a part.
- Blender load: up to 3 light headless processes at once (geometry, checks, small stills); heavy
  ones (Cycles, bakes, SDF, big decimates) one at a time, so they belong to the assembler.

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
