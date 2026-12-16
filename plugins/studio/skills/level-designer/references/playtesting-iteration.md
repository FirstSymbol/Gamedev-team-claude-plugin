# Playtest-driven iteration
Read when: planning or running a playtest, reading playtest results, deciding what to change in a
greybox. Telemetry events and heatmaps: references/blockout-unity.md (Instrumentation).
Test program and cadence across the game: lead-game-designer; level-level tests: here.

## Formats (use all three; Level Design Book, "Playtesting")
| Format | Who | When | Catches |
|---|---|---|---|
| Self-test | you, walking (gravity, collision, normal speed; never flying) | daily, after every change | metrics, blockers, obvious flow breaks |
| Critique | another designer | end of each phase: layout, blockout, scripting, art pass | intent vs result, craft issues |
| Blind test | fresh players with minimal guidance | teaching levels, readability, difficulty | wayfinding, teaching, real difficulty |
- Blind testers struggle with raw greybox; for readability tests add basic light/colour-coded
  affordances first (LDB). Repeat players lose blindness: Valve ran ~half of 200+ Half-Life
  sessions with repeat players, so plan fresh players for teaching beats (Birdwell 1999).
- Mix testers (staff, target audience, genre experts); target the intended audience - Valve's
  hardcore testers wanted a harder boss, which failed for others; challenge went optional (GMTK 2023).

## Session protocol
1. **Prepare**: scope (e.g. "first half of L2, ≤ 15 min"), 1-3 focus questions, data to collect,
   note format; treat it as an experiment with a stated expectation per question.
2. **Brief**: short - length, what feedback you want, content warnings (flashing lights, jump
   scares); get consent (recording, NDA, minors, incentives: checklist in `studio:lead-game-designer`
   (design-review-and-playtesting, ethics)). No design explanation, no apologies for greybox.
3. **Observe**: sit behind the player, silent; no hints, no answers, no "try the left door".
   Intervene only if truly stuck or the build is broken; log time + position + what happened.
   Watch body language and where the camera points; remote tests: screen recording.
4. **Debrief**: comprehension questions first ("What did the orange light mean?", "Where was the
   exit?"), then opinions. Accept suggestions; record the problem behind them, not the fix.
- Valve: observers silent, only crashes restarted; one 2-hour volunteer session produced ~100
  action items; the first 20-30 sessions mattered most (Birdwell 1999).

## Data to collect per session
| Metric | Source | Signals |
|---|---|---|
| Critical-path time vs target | timer / checkpoint events | too long = confusion or over-size |
| Deaths and retries by position + cause | telemetry | spike = unfair or untaught |
| Stuck/lost moments (no progress > N s) | observer log + `stuck` event | wayfinding gap |
| Missed intended content (key, vista, side route) | observer log | sightline/footing problem |
| Comprehension answers | debrief | teaching or affordance failure |
| Self-reported intensity per beat (1-5) | debrief chart | compare with planned pacing graph |
- Half-Life logged position, health, weapons, time and events; graphs flagged boring, too-easy and
  too-hard zones (Birdwell 1999). Rob Meyer's 20-player test charted gear use over time to spot
  unhealthy clumping (LDB).

## Analysis → change list
- Compare each observation with the stated expectation; act on patterns across testers, not on one
  outlier; one tester stuck = note, two or more at the same spot = fix (heuristic).
- Classify each finding: metrics, wayfinding, teaching, difficulty, pacing, bug. Fix the cheapest
  layer first: placement/light/affordance → geometry → mechanic request (game-designer).
- Tester-proposed solutions lack context; keep the symptom, design your own fix (Valve via GMTK).
- Write the change list with an expected effect per change; retest the same questions next round.
- Cadence model: Valve Portal - Friday test, Monday review, changes retested next Friday; iterate
  until sessions are "no longer painful to watch" (GMTK 2023). Monday goals → Friday test (LDB).
- Valve's fatigue fix: add a high point after a long combat stretch (LDB, HL2 Episode Two).

## Exit criteria (greybox → art handoff)
- [ ] Critical path finished by ≥ 80% of blind testers without help (heuristic; set per game).
- [ ] No unfixed blocker/stuck spot seen by ≥ 2 testers; soft-lock pass done.
- [ ] Measured critical-path time within ±20% of target (heuristic).
- [ ] Comprehension questions answered correctly for every taught mechanic.
- [ ] Felt intensity curve matches the planned pacing graph shape (peaks, valleys).

## Common mistakes
- Over-briefing, explaining or defending the level during the session.
- Treating a proposed fix as the problem; reacting to one loud tester.
- Surveys instead of observation (de Jongh via LDB): forms miss what players do.
- Testing only with designers or repeat players; no fresh players for teaching levels.
- Testing too late: art on top of an unproven layout; first blockout tests usually fail - expected.
- No stated expectation, so nothing is learned; no retest after the change.

## Sources
- https://book.leveldesignbook.com/process/blockout/playtesting (formats, protocol, mistakes)
- https://www.gamedeveloper.com/design/the-cabal-valve-s-design-process-for-creating-i-half-life-i- (Birdwell 1999)
- https://gmtk.substack.com/p/valves-secret-weapon (Brown 2023, Valve playtesting summary)
- https://cdn.fastly.steamstatic.com/apps/valve/2009/GDC2009_ValvesApproachToPlaytesting.pdf (Ambinder 2009)
- https://gdcvault.com/play/1023849/Level-Design-in-HITMAN-Guiding (playtest-driven guidance fix, 2016)
