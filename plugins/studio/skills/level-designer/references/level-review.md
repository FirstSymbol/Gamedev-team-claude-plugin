# Level review checklist (self-review, peer review, greybox → art gate)

Score each item pass / issue (blocker|major|minor) / n.a.; every issue gets an owner and a fix.
Thresholds marked (heuristic) are defaults: set per game in the level doc and keep them there.

## Metrics and geometry
- [ ] Every geometric size derives from the metrics set; no "eyeballed" gaps or heights
  (metrics tables: layout-and-flow.md "Metrics").
- [ ] Jumps tested at comfortable values (≈ 70–80% of max), not at the limit (heuristic).
- [ ] Greybox runs within the perf budget on the min-spec device: draw calls, NavMesh,
  colliders, per-area targets from `gdd/85-tech-constraints.md` (blockout-unity.md handoff).

## Purpose and sequence
- [ ] The level has one stated purpose (teach / develop / test / twist / breather) and a
  difficulty target (pass rate, deaths, or time) recorded in the level doc.
- [ ] Difficulty across the sequence moves in waves with breathers; spikes come after mastery,
  never right after an intro.

## Flow, orientation, gating
- [ ] Critical path readable without UI markers in ≥ 80% of fresh-player tests (heuristic;
  playtesting-iteration.md exit criteria).
- [ ] A landmark is visible from each major decision point; no indistinguishable junctions.
- [ ] No unintended dead ends or soft-locks: from every reachable state the critical path stays
  completable.
- [ ] Every lock is seen before its key, and the key spot re-shows the lock; multi-key locks show
  their count (layout-and-flow.md "Gating").
- [ ] Critical information carried by ≥ 2 non-subtle carriers; stronger aids added only where
  tests showed players lost (wayfinding-guidance.md aid ladder).

## Pacing and encounters
- [ ] Pacing graph rates stakes/suspense, not difficulty or enemy count.
- [ ] Each key peak is bookended by lulls; no sustained peak stretch > ~10 min (LDB); intensity
  trend rises level to level; the final peak is readable, not maximum chaos.
- [ ] Felt intensity curve from playtests matches the planned graph (peaks, valleys).
- [ ] Each combat arena has a foothold: survey spot, ambush or vista (pacing-and-encounters.md).
- [ ] ≤ 3 enemy types at once; 4+ only as factions fighting each other.
- [ ] Checkpoints/respawns ≤ the agreed replay cost (boss: re-engage ≤ ~30 s, heuristic);
  the fail reason is legible.

## Documentation and data
- [ ] Level doc complete (templates/level-doc.md): goals, metrics, beats, encounter/puzzle
  params, telemetry events, risks.
- [ ] Telemetry instrumented: positions, deaths with cause, checkpoints, quits (blockout-unity.md).
- [ ] Puzzle/casual levels: target pass rate / attempts set and verified by bots or live data
  (casual-puzzle-levels.md bands).

## Greybox → art gate
- [ ] All playtesting-iteration.md exit criteria met (blind completion, no repeated stuck spot,
  critical-path time within ±20% of target, comprehension answers correct).
- [ ] Handoff package per blockout-unity.md "Greybox → art handoff": landmark list, moods,
  kit usage, collision notes, do-not-change metrics.

## Sources
- The Level Design Book, "Pacing" https://book.leveldesignbook.com/process/preproduction/pacing
- The Level Design Book, "Encounter design" https://book.leveldesignbook.com/process/combat/encounter
- The Level Design Book, "Gates" https://book.leveldesignbook.com/process/layout/typology/gates
- The Level Design Book, "Wayfinding" https://book.leveldesignbook.com/process/blockout/wayfinding
- The Level Design Book, "Playtesting" https://book.leveldesignbook.com/process/blockout/playtesting
- Lee, "8 Common Problems With Level Layouts" (80.lv, 2023) https://80.lv/articles/8-common-problems-with-level-layouts-explained-by-dishinored-2-level-designer
