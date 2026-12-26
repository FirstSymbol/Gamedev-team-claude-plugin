# Checker method: captures, value checks, density maps, defect list
Read when: checking a built module, dressed room or zone against its spec, or writing
`.team/reports/art/env/<area>-check-<iter>.md`. Readability thresholds → readability-mood;
look/style verdict → art-director; perf numbers → technical-artist. Captures from inside the app only.

## Spec gate (before makers start; full form of the playbook Quality bar)
- Every greybox constraint listed and untouched: clear widths, cover heights, pipe clearance, steps.
- All pieces on the kit grid with contract pivots and sockets; new piece only if used ≥ 3 times;
  variants via markers, materials, wear, light - no unique textures.
- Each room: ≥ 3 of 5 wear types, 1 vignette readable at 5 m without text, every vital fact on
  ≥ 2 carriers (vignette, light, prop, sound) along the critical path.
- Gameplay objects carry the only saturated colour in frame and meet the value-contrast threshold
  (readability-mood); reserved hues listed in spec §7 and absent from dressing; nothing mimics
  interactables/enemies or looks climbable/usable when it is not.
- Detail in pockets with clean rest areas; frame reads at thumbnail size.
- Light plan within style-guide limits; budget table filled; checker captures named: far (C1),
  near (C2), dark (C6).
- Missing kit brief, style guide or budget: spec `status: draft-assumptions`; each assumption is an
  `A#` row in §11 with the owner who must confirm (kit brief/style → art-director, budget →
  technical-artist); assumed values never written as facts; not handed to makers until each owner
  confirms or accepts; status → draft when all are closed.

## Capture set (name files `<area>_<Cn>_<state>.png`)
| ID | Camera | Purpose |
|---|---|---|
| C1 | main entrance, 15 m, player eye height, game FOV | first read, guiding light, landmark |
| C2 | same line, 5 m | vignette read, dressing vs gameplay objects |
| C3 | reverse angle from the far exit | backtracking read, dead corners |
| C4 | each doorway/threshold reveal on the critical path | framing, leading lines |
| C5 | top-down orthographic, grid overlay | density, clear zones, clusters |
| C6 | C1 in dark/emergency state, player light on and off | darkness on paths, state lighting |
| C7 | scale shot with a 1.8 m dummy next to doors, stairs, fixtures | scale consistency |
- Fixed camera games: replace C1-C4 with the real pitch/zoom at the target device resolution.
- Same positions every iteration (store them in the spec §10) so diffs between iterations are valid.

## Value and colour checks
- Greyscale copy using Rec. 709 luma: Y' = 0.2126 R' + 0.7152 G' + 0.0722 B' (gamma-encoded
  values, as stored in the capture); judge the 3-4 value groups and the focal point.
- Blur/squint test: Gaussian blur at ~1-2 % of image width (heuristic); the goal object and exit
  still read as the strongest contrast; if dressing wins, the room fails.
- Posterise to 3 levels: gameplay objects must not merge into their surround's level.
- Histogram per capture: background median luma within the style-guide band; share of near-black
  pixels on paths = 0; saturated-pixel share outside threats/interactables under the cap.
- Albedo range: URP Rendering Debugger → Material → Material Override `Albedo`, or Material
  Validation Mode `Albedo` (Min/Max Luminance: red below, blue above): dielectrics 30-50 to 240 sRGB, raw metal 180-255 (Adobe PBR Guide).
- Colour-blind simulation of C1/C2 (deuteranopia, protanopia, tritanopia) when hue carries meaning.

## Density heatmap (from C5 or from the scene)
- Count props per grid cell (kit cell, e.g. 2 m) from the scene hierarchy or marker list; render a
  table or heat image; mark clear zones and interaction rings.
- Pass when: clusters of 3-7 with negative space between; no cell over the room cap; zero props in
  clear zones; density rises toward the story vignette/influence source.
- Fail signal "even sprinkle": low variation of counts across cells (e.g. coefficient of variation
  < 0.5, heuristic) = random clutter, no clusters.
- Same prop > 2 times in one view (C1-C4) = repetition defect.

## Unity debug views to request (Built-in Scene view draw modes; URP shows some via Rendering Debugger)
- Baked Lightmap (texel checkerboard), UV Charts, Texel Validity (red = invalid, rays hit backfaces),
  Light Overlap (red = Mixed light beyond the 4-per-texel shadowmask limit), Lightmap Indices,
  Contributors/Receivers (orange none, green lightmaps, blue probes), Shadowmask.
- Overdraw view for foliage, glass and decal stacks; Frame Debugger for decal/instancing batches
  (technical-artist reads the numbers).

## Common defects (number them; severity B blocker, M major, m minor)
| # | Defect | Sev | Typical cause |
|---|---|---|---|
| 1 | Dressing in clear path, door opening, interaction ring; fake cover | B | ignoring §1 |
| 2 | Sightline or landmark blocked by dressing/foliage | B | no C1/C4 check |
| 3 | Gameplay object loses to dressing in value/saturation; reserved hue on dressing | B | no greyscale pass |
| 4 | Darkness on critical path; flicker > 3 flashes/s | B | mood over readability |
| 5 | Floating or intersecting props, z-fighting at module joins | M | off-grid placement |
| 6 | Visible seams, open faces, light leaks at module joins | M | contract pivots/sockets broken |
| 7 | Texel density mismatch between neighbours | M | unique scale per piece |
| 8 | Visible tiling repetition, same decal or prop pattern repeated | M | no variants via markers |
| 9 | Wear not following cause (rust mid-wall, dust on vertical faces, uniform grime) | M | decoration not logic |
| 10 | Scale errors (oversized furniture vs doors, mixed scaling) | M | no C7 dummy |
| 11 | Dark/black dynamic objects (missing probes), lightmap seams, invalid texels | M | GI roles not set |
| 12 | Unmotivated light (no fixture), light pool leading to an empty corner | M | no lighting pass order |
| 13 | Colliders on small decor, missing colliders on large props | M | collision rule skipped |
| 14 | Vignette not readable at 5 m (blind read fails) | M | clutter without cause → effect |
| 15 | Readable real text/brands, baked-in text | M | labels not as decals with keys |
| 16 | Mixed style (stylized props in a realistic room or reverse) | m-M | no style rules |
| 17 | Albedo outside PBR range, LOD popping, decals on transparent surfaces | m | import/setup |
| 18 | False affordance: dressing looks climbable/passable/usable but is not (ledge, rope, gap, crate) | B-M | shape language ignored |
| 19 | Uniform detail density (no rest areas), surfaces split into even segments; fails thumbnail read | M | detail everywhere |
| 20 | Hero treatment (unique shape, light, colour) on mundane objects competing with landmarks | M | no attention hierarchy |
| 21 | Vital story fact carried by a single subtle element or only by text | M | no redundancy (§ story facts) |
| 22 | Ornamented dead-end or unimportant corridor; perfect symmetry with no off-line element | m | no restraint |
| 23 | Unfinished small object: flat colour, plain box, opaque glass, no fasteners | M | no object line in the spec; `scene_check.py` names them |
| 24 | Straight edge or clean reveal where the surface shows damage: the scan reads as wallpaper | M | the scan stops at the corner |
| 25 | Seam on a masonry corner (knife edge, material changes on the line), curve or handle with corners | M | no radius, too few segments; `scene_check.py` names them |
| 26 | The same detail of a scan seen twice or more, a beam with joints of a floor | M | one copy of the scan over the whole wall |
| 27 | Thing that could not work or stay: floats, balances, vice away from the edge, bucket without handle | M | nobody asked what holds it and who uses it |
- Check 18 with level-designer's affordance language (climb edges, vaults, breakables); fix by
  hiding (foliage, debris), reshaping out of the buffer zone or making it work (Schatz 2017).
- Beginner patterns to expect on first passes (80.lv pro panel 2016; LDB env-art; Kislitsin 2025):
  noise everywhere, over-detailed props starving the room budget, finishing single assets to 100%
  before seeing them in context, decorative grime without cause, props aligned to a grid not to use.

## Report shape (≤ 1 page)
`Verdict PASS | FAIL` · spec path + iteration · captures list · measured table (contrast, saturation,
median luma, density cap, budgets) · defects `D1..Dn: <#type> <where: cell/capture> <sev> <owner>` ·
what passed · re-check scope. Re-measure greybox numbers yourself; never copy the maker's.

## Sources
- https://docs.unity.com/en-us/engine/6000.0/manual/lighting-overview/lighting-reference/givis (debug draw modes)
- https://en.wikipedia.org/wiki/Rec._709 (luma coefficients)
- https://docs.unity.com/en-us/engine/current/manual/analysis/graphics-performance-profiling/in-urp/understand-performance/rendering-debugger/reference (Material Override, Material Validation)
- https://www.adobe.com/learn/substance-3d-designer/web/the-pbr-guide-part-2 (albedo ranges)
- https://80.lv/articles/designing-sci-fi-environments-workflow-tips (black-and-white value check)
- https://www.w3.org/WAI/WCAG21/Understanding/three-flashes-or-below-threshold.html (flash limit)
- https://book.leveldesignbook.com/process/env-art (clustering, functional env art)
- https://80.lv/articles/defining-environment-language-for-video-games/ (false affordances, Schatz 2017)
- https://80.lv/articles/professional-advice-improving-your-environment/ (noise, thumbnail read, 2016)
