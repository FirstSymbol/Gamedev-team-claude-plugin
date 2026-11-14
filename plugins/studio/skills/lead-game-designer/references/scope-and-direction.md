# Creative direction, scope control, kill gates, postmortems

## Externalised creative core (Bourassa GDC 2016; Keenan GDC 2017; Brier GDC 2023)
- Write the vision down where every discipline sees it: one-pager + pillars + 1 reference
  board (art-director) + 1 target-emotion sentence. A vision only in the lead's head can't
  settle disputes or cuts.
- Derive pillars from the experience: list adjectives for the target feeling → cluster →
  keep 3 (Unpacking: contemplation, discovery, expression). Duskers framed pillars as
  emotions to evoke, refined by experiments, not as features.
- Use the core as the cut tool: "does this make the player feel <target>?" No → cut or park.
- Subtractive pass in prototyping (cheap, nothing built yet): question every element; drop
  features present only because genre peers have them.

## Giving direction and feedback (leads)
| Do | Don't |
|---|---|
| Critique the work against pillars/target emotion | critique the author |
| State the problem and the player impact; let the owner propose the fix | hand over your solution as an order |
| Rank notes blocker/major/minor; ≤ 5 headline notes per review (heuristic) | 40 unranked nits |
| Decide and log (ADR) when the team is split; explain why | leave conflicts open "for later" |
| Ask experts from every affected discipline into the review | debate areas nobody present understands |
- Valve's Cabal (Birdwell, 1999): cross-discipline design groups with at least one expert per
  functional area; ideas from anyone, but a proposal affecting others must convince the
  group; write everything down (unrecorded ideas vanish within days); playtest results are
  the arbiter and failed content is cut whoever made it.
- Pair with team-protocol: notes go in `## lead-game-designer notes`, owner keeps the pen.

## Why projects overrun (postmortem research)
- Petrillo et al. (2009, 20 Gamasutra postmortems): most-cited problems were unrealistic
  scope and feature creep, then cutting features late, design-phase problems and optimistic
  schedules; mostly management, not technical, problems (ranking as restated by Politowski
  et al. 2020, arXiv 2001.00491; read counts in the paper itself before quoting numbers).
- Washburn et al. (ICSE 2016, 155 Gamasutra postmortems 1998-2015, 22 categories) link dev
  characteristics to good/bad outcomes and distill best practices and pitfalls (abstract)
  (verify: the item list is only in the paper's figures, which could not be read as text
  here; check the PDF before citing items).
- Valve's Half-Life (Birdwell): first target Nov 1997 missed; the game was found not fun in
  late Sep 1997 and every stage was rebuilt; the team had badly underestimated workload.
- Heat Signature took ~3× Gunpoint's time from open-ended scope (Francis, GDC 2018).

## Scope control (design side; schedule/budget → producer)
1. Size the project by what this team has already finished, not by ambition (Yu).
2. Pre-production proves the core; production builds content on a proven core. Greenlight
   production at a "publishable" first playable that shows final quality for a small slice
   (Cerny "Method", per unofficial slide copy slideshare.net/holtt/cerny-method; no official
   deck found); no content ramp
   before that.
3. Each feature carries: pillar score (0-2 per pillar), content cost (producer/art), risk.
   Rank by value per cost; the cut line is drawn at each milestone, not at the end.
4. Revise scope early and often; teams delay cuts out of fear of a scope they treat as fixed
   (Zywiczynski, GDC 2022). Cut in pre-production is cheap; after content exists it is waste.
5. Feature creep gate: any addition after the milestone plan names what it replaces.
6. Keep a "parked" list (cut ≠ dead): cut ideas with rationale, revisit only at the next
   milestone planning.
7. Watch death loops (Yu): restarting early work to make it better; endless polishing near
   the end. Rule: polish only after the whole game is playable end to end.

### Cut order (first cut first)
| Rank | Cut | Rationale |
|---|---|---|
| 1 | serves no pillar | pure cost |
| 2 | serves only the lowest pillar, high cost | weakest value per cost |
| 3 | duplicates another feature's job | redundancy |
| 4 | arc content (one-off set pieces) over loop content | loops pay per hour of play |
| 5 | breadth (more of X) before depth of the core | depth carries the pillars |
- Never cut: the core loop, FTUE, accessibility basics, legally required items
  (compliance-advisor), telemetry needed for go/no-go.

## Kill / pivot gates (Wooga "hit filter", Telfer GDC Europe 2014)
- Agree kill criteria per gate *before* the build is seen; a gate passes on evidence, not
  enthusiasm. Example gate set (tune per project with product-manager):
| Gate | Evidence | Kill/pivot when |
|---|---|---|
| Concept | one-pager + comparables | no USP visible in 30 s; no pillar test |
| Prototype | core loop playable | target players don't repeat the loop unprompted; Wooga asked whether it could stay fun for ~a month |
| Vertical slice | final-quality slice | pillar moments not observed in ≥ half of testers (heuristic) |
| Soft launch (F2P) | KPI read | below hard KPI bars set beforehand (`studio:domain-f2p-liveops`) |
- Killing is normal output of a pipeline, not a failure: record why, keep reusable learning,
  move people fast. Human confirmation required for kill/pivot (irreversible) → ADR.

## Postmortem practice (each milestone + project end)
- Format: what went right (≤ 5), what went wrong (≤ 5), each with evidence and one
  actionable rule; owner per rule. Classic Game Developer format; MIT CMS.611 grades a team
  and a written postmortem per project.
- Turn rules into lessons (`lessons.py add`, team-protocol) and into checklist changes; a
  postmortem that changes no process is a diary.
- Blameless: describe decisions and information available at the time, not people.

## Sources
- Bourassa, "A Torch in the Dark" (GDC 2016) https://gdcvault.com/play/1023082/A-Torch-in-the-Dark
- Keenan, "Finding Duskers" (GDC 2017) https://gdcvault.com/play/1024176/Finding-Duskers-Innovation-Through-Better
- Game Developer, "Unpacking the design pillars of a chill puzzle game" https://www.gamedeveloper.com/design/unpacking-the-design-pillars-of-a-chill-puzzle-game
- Birdwell, "The Cabal: Valve's Design Process for Creating Half-Life" (1999) https://www.gamedeveloper.com/design/the-cabal-valve-s-design-process-for-creating-i-half-life-i-
- Petrillo et al., "What went wrong? A survey of problems in game development", ACM CIE 7(1), 2009 https://doi.org/10.1145/1486508.1486521 (ACM DL free to read since 2026-01-01); restated in Politowski et al. (2020) https://arxiv.org/abs/2001.00491
- Washburn et al., "What Went Right and What Went Wrong", ICSE 2016 https://thomas-zimmermann.com/publications/files/washburn-icse-2016.pdf ; abstract https://www.microsoft.com/en-us/research/publication/what-went-right-and-what-went-wrong-an-analysis-of-155-postmortems-from-game-development/- Zywiczynski, "Fear of Scope" (GDC 2022) https://gdcvault.com/play/1027880/Fear-of-Scope-The-1
- Telfer, "The Art of Killing Games" (GDC Europe 2014) https://gdcvault.com/play/1020855/The-Art-of-Killing ; summary https://mobilefreetoplay.com/gdc-europe-2014-the-art-of-killing-games/
- Yu, "Indie Game Dev: Death Loops" https://derekyu.com/makegames/deathloops.html
- Game Developer, Tom Francis on scope change (GDC 2018) https://www.gamedeveloper.com/production/video-how-tom-francis-dealt-with-scope-change-while-making-i-heat-signature-i-
