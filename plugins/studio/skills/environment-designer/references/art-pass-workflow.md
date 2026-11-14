# Art-pass workflow: from approved greybox to dressed area
Read when: planning the order of an area's art pass in a spec, setting checker milestones, or a
pass stalls (polish before structure, rework after layout changes). Light pass order:
lighting-composition; capture set and defects: review-method.

## Entry gate (do not start before)
- Level-designer sign-off on the blockout: flow, metrics, encounters playtested; art on an
  unproven layout is the most expensive rework (LDB env-art: art pass starts after a mature
  blockout; Valorant example: greybox phase ~1 month).
- Locked list copied into spec §1: footprint, clear widths, cover heights, sightlines, door
  sockets, jump gaps; "fixed vs cosmetic" surfaces from the blockout notes (Yang 2017).
- What the blockmesh already does that art must keep (Shaver, GDC 2018): affordance shapes and
  colours, openings that pull, pinch points before reveals, framing, light hierarchy of routes.

## Plan (LDB env-art)
1. Theme: time, climate, location, who uses the place; gameplay emphasis per zone; style; palette.
2. Asset list with priority and time estimate: core geometry (kit) first, then materials, then
   detail props; hero props few and only where a landmark or key place needs grounding.
3. Production order by area or theme, not by asset type across the whole level.
4. Validation scene: a prop/kit "warehouse" map walked in engine before set dressing starts.

## Passes (each ends with captures and a short check)
| Pass | Content | Checker looks at |
|---|---|---|
| P1 Massing | big shapes, silhouettes, height changes, landmark volumes | thumbnail read, landmark visible from decision points |
| P2 Kit | modules replace greybox, sockets, joins | no metric drift vs §1, seams, pivots, scale dummy |
| P3 Surfaces | tiling + trims, material family, wear masks | texel consistency, PBR albedo range, repetition |
| P4 Dressing | fixtures → clutter → vignette → influence gradient | clear zones, density, false affordances, story read |
| P5 Light/mood | light anchors, temperatures, fog, emitters (technical-artist builds) | gameplay contrast, critical path lit, darkness off paths |
| P6 Polish/opt | variation, LODs, occluders, fixes from tests | budgets, level-designer re-walk of paths/cover/sightlines |
- Work big → small inside every pass; one area at a time so feedback is local (LDB).
- Bring several assets to ~50% and judge them together in context before finishing any one
  (LDB); a single prop at 100% next to grey boxes cannot be judged.
- After P2 and P4, level-designer re-walks the area: any drift in widths, cover or sightlines
  goes back as a defect, never "accepted as art".

## Functional environment art (every element has a job)
- Decoration carries readability: ivy marks closed buildings, lit doorway marks the open one
  (LDB env-art); dressing that has no story or wayfinding job is cut first when over budget.
- Materials read as distinct real materials at gameplay distance (wood still reads as wood at
  ~50 m - LDB example); check at the far capture.
- Colour coding stays reserved for gameplay meaning; keep material values close and saturation
  moderate so the reserved hues pop (LDB; readability-mood).
- Shape/colour "psychology" is not universal (red = luck in China; ~8% of European men are
  red-green colourblind): meaning comes from the game's own conventions (LDB "Psychology").

## Common mistakes in art passes
- Art passing haphazardly across the whole level (feedback diffuse, nothing finished).
- Finishing assets to 100% before seeing them in context; over-detailed props eating the room budget.
- Noise everywhere: uniform detail density, no rest areas (detail belongs in pockets - 80.lv 2016).
- Hero treatment for mundane objects; canopy on every tree, no base detail (LDB).
- Contrast and clutter added late that hide the route or gameplay objects.
- Starting the art pass before the blockout is mature; changing layout numbers during it.

## Sources
- https://book.leveldesignbook.com/process/env-art (steps, functional art, 50% rule, mistakes)
- https://book.leveldesignbook.com/process/env-art/psychology (shape/colour meaning is contextual)
- https://80.lv/articles/blockmesh-tips-from-david-shaver/ (Shaver, GDC 2018: what blockmesh does)
- https://www.blog.radiator.debacle.us/2017/09/how-to-graybox-blockout-3d-video-game.html (fixed vs cosmetic)
- https://80.lv/articles/professional-advice-improving-your-environment/ (detail pockets, budgets, 2016)
