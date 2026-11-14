# Lighting, colour and composition for environments
Read when: writing the mood/light section of a zone spec, a colour script, landmark treatment, or
judging composition on captures. Style-guide colour rules → `studio:art-director` (visual-direction);
landmark placement and sightlines → `studio:level-designer` (layout-and-flow); light cost →
`studio:technical-artist` (rendering-performance). This file covers what the environment shows.

## Colour script (per area, before any dressing)
- Value script first: one greyscale thumbnail per beat (entry, travel, set piece, reveal, exit),
  then assign hues; a beat that does not read in greyscale will not read in colour.
- Per beat record: dominant hue, accent hue (reserved meaning), key value (light/mid/dark),
  contrast range (low/high), key temperature, saturation level, focal object.
- Build a colour vocabulary and keep it fixed: e.g. warm yellow = safe/home, magenta = corruption,
  white player that reads on every background (Beast Breaker colour script, 2022).
- Each zone gets its own identity (hue family + material family + silhouette motif); adjacent
  zones differ in at least two of hue, value key, temperature, so players feel progress.
- Shift shape language with the arc: organic → angular as danger rises (same source).
- Thumbnail loop: 6-12 tiny thumbnails → 2-3 greyscale block-ins → palette tests on greybox
  captures (6-12 thumbnails and 2-3 greyscale block-ins per the GamineAI concept-art guide; the
  greybox-capture palette test is a practitioner heuristic).

## Value grouping (the frame reads as 3-4 shapes)
- Group every frame into 3 values (light, mid, dark) plus one accent; squint or blur the capture:
  the focal object must sit where the strongest value contrast is.
- Background compressed (narrow value range, low contrast); foreground framing darker or silhouetted;
  midground holds gameplay and the highest local contrast.
- Albedo stays in PBR range so light, not texture, makes the values: dielectrics no darker than
  30-50 sRGB, no brighter than 240 sRGB; raw metal 180-255 sRGB (Adobe PBR Guide pt. 2).
- Dark albedo kills bounce light after a bake regardless of light intensity (Level Design Book).
- Judge light values in black and white; add a few "fake" lights to separate focal silhouettes
  (Hillman, 80.lv 2020).
- Example value split for a hero area: ~70% midtone, 10-20% dark, ~10% bright; no pure black or
  white (room for post); mid-grey base + few accents lets light carry mood (J. Kim, 80.lv 2017).
- Set value with modelled forms first (real shadows, AO), textures reinforce it; flat even
  subdivision of surfaces and detail everywhere leave no rest for the eye (same source).
- Thumbnail test: shrink the capture to ~10% or squint; if the focal point and route do not read,
  fix composition before adding detail (80.lv pro panel 2016).
- Under baked GI aim albedo at upper midtones, light colour mixes with albedo (check clashes),
  and test lighting on every player-character skin tone (Yang, GDC 2018).

## Key / fill / rim per zone (intent table)
Lighting ratio = (key + fill) : fill (ASC); 2 stops = 4:1, 3 stops = 8:1 (Wikipedia, Lighting ratio).
| Zone purpose | Key (motivated source) | Fill | Rim/separation | Starting ratio |
|---|---|---|---|---|
| Safe / hub / relief | warm practicals 2400-3000 K, broad | high ambient/bounce | soft, low | 2:1-3:1 |
| Exploration | window or work light, directional | medium, cool bias | on landmarks only | 4:1 |
| Combat space | even enough to read enemies | medium | rim on enemy lanes/cover edges | 3:1-4:1 |
| Tension / horror | single small source, pools | low, cool | silhouettes against lit backgrounds | 8:1+, never on paths |
| Reveal / vista | backlight or sky behind the landmark | atmospheric | landmark silhouette | high, focal only |
- Ratios are starting proposals for technical-artist; the style guide overrides them.
- Three-point theory comes from film; in 3D spaces think in zones of light and shadow (LDB, D6 note).
- Warm key + cool fill (or inverse) separates planes without raising contrast.
- Every light is motivated by a visible fixture, window or emitter; one fixture may justify several
  engine lights (LDB example: 2 visible fixtures, 11+ lights).

## Colour temperature reference (Wikipedia, Color temperature)
| Source | K |
|---|---|
| Candle flame | 1,850 |
| Standard incandescent | 2,400 |
| Fluorescent (types range) | 2,700-5,000 |
| Horizon daylight | 5,000 |
| Overcast / daylight LED | 6,500 |
| Clear blue poleward sky | 15,000-27,000 |
- Mixed temperatures in one frame tell the story (cold daylight vs warm interior); keep one dominant.

## Guiding light and lighting passes
- Pass order (LDB): global → wayfinding/critical path → gameplay → detail and mood → optimisation;
  never let a detail pass undo the wayfinding pass.
- Light the next exit/objective from the approach side; the brightest, highest-contrast point in a
  room is where the player should go; dark = not the main route.
- Major routes get stronger, more focused light; side spaces dimmer and diffuse.
- Selective lighting guides through dark corridors; fog, soft shadows and bounce ground the tone
  (Diablo IV quarterly update, 2022).
- Strong spots may foreshadow encounters or silhouette enemies; agree with level-designer first.

## Landmarks and weenies (visual treatment only)
- Flags: tall, above the skyline (towers, smoke, a red tree, birds). Short flags: eye-catching but
  visible only nearby. Breadcrumbs: ground-level markers spaced as a soft countdown (gates).
- Something should call the player every ≤ 30 s of travel (Ghost of Tsushima, GDC 2021).
- Make flags visible day and night: particles (smoke, birds, fireflies), light, colour; remove
  dressing that occludes them (decorative trees hid campfire smoke - same source).
- Landmark contrast: unique silhouette + value opposite to its background + accent colour that
  dressing never uses.

## Leading lines and composition at player eye height
- Compose at the player camera: eye 1.5-1.7 m (Unity metrics, LDB) or the game's real pitch/zoom,
  game FOV, standard aspect; composition from a free-fly camera is invalid.
- Leading lines: floor trims, cables, pipes, light strips, kerbs, roof edges converge on the goal;
  no strong line ending in a dead wall or pointing off-route.
- Caveat (LDB "Composition"): leading lines are weak - perspective makes them in any screenshot
  and players mostly look elsewhere. Use them only as support for light, landmarks and openings;
  never as the only route signal; the level-designer playtest decides if guidance works.
- Player-controlled camera: a rim light from one approach is a key light from another; place
  lights for the approaches the layout allows and check from each (Yang, GDC 2018).
- Frame within frame: doorways, arches, pillars frame the reveal at thresholds; place the focal
  object off-centre near a thirds line, not behind a pillar from the entry point.
- Depth layers: dark foreground frame → lit gameplay midground → hazy, lower-contrast background.
- Atmospheric perspective: contrast and saturation fall with distance; landmarks keep silhouette.
- Avoid tangents (edges just touching), stacked verticals that align from the entry, and
  symmetrical layouts that hide the exit.

## Sources
- https://book.leveldesignbook.com/process/lighting (lighting purposes, passes, albedo, fixtures)
- https://gamineai.com/blog/environment-concept-art-games-mood-palette-reference (thumbnail loop counts)
- https://www.gamedeveloper.com/art/how-color-scripting-conveyed-the-emotional-arcs-of-beast-breaker (2022)
- https://www.adobe.com/learn/substance-3d-designer/web/the-pbr-guide-part-2 (albedo ranges)
- https://80.lv/articles/designing-sci-fi-environments-workflow-tips (Hillman, 2020; greyscale, fake lights)
- https://gamedeveloper.com/design/a-taxonomy-of-weenies-the-landmarks-that-define-i-ghost-of-tsushima-i- (2021)
- https://news.blizzard.com/en-us/article/23788294/diablo-iv-quarterly-updatemarch-2022
- https://en.wikipedia.org/wiki/Lighting_ratio and https://en.wikipedia.org/wiki/Color_temperature
- https://book.leveldesignbook.com/process/blockout/massing/composition (leading-line caveat)
- https://80.lv/articles/environment-done-right-geometry-space-light/ (J. Kim, 2017; value split)
- https://www.blog.radiator.debacle.us/2018/03/gdc-2018-how-to-light-level-slides-and.html (Yang, 2018)
