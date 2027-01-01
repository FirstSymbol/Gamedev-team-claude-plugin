# Readability of gameplay objects vs dressing; zone mood and lighting intent
Read when: placing dressing near interactables/cover/spawns, writing the mood/light section, or checking captures.
Deeper: colour script, key/fill ratios, landmarks → lighting-composition; Unity light modes and
probes → urp-implementation-intent; full capture set and defect list → review-method.

## Attention hierarchy (map it to the project's style guide)
1. Danger: enemies, threats, hazard objects - the only saturated colour in frame (reserved hues).
2. Team signals: pings, marks (HUD) - never on dressing.
3. Interactables: doors, terminals, devices, note spots - one consistent neutral language (handle
   shape, neutral indicator light, value contrast).
4. Cover and paths: low walls, columns, door frames - read as solid.
5. Dressing - lowest: low saturation (starting cap S ≤ 0.25), family palettes.

## Rules for dressing around gameplay objects
- No dressing in reserved hue bands above a low saturation (starting cap S 0.35); no emissive dressing
  except lamps and screens.
- Value: an object of interest differs from its 1 m surround by ≥ the style-guide threshold in greyscale
  (starting value 25 Luma on 0-255); check with the player light on and off.
- Shape: dressing never repeats interactable or enemy silhouettes (no small dark blobs near spawns that
  read as crawlers); interactables keep one handle/indicator language.
- Space: keep interaction volumes plus a ring (starting 1.5 m, confirm with level-designer) free of
  clutter; sightlines named in the level doc stay clear.
- Light leads: pools of light lead to goals (objective, exit), not into empty corners.

## Mood per zone (intent; technical-artist implements)
| Element | Intent field | Typical limits (style guide overrides) |
|---|---|---|
| Work light | fluorescent 4000-5000 K, % dead / flickering | few non-shadow lights per module, 0 shadowed |
| Emergency light | 2200-2600 K, low saturation, rhythm ≤ 1 Hz with gaps | not in reserved hues; flicker toggle (accessibility) |
| Threat/objective light | reserved colour, radius 6-10 m, rhythm per state | counts within the shadowed-light cap |
| Darkness | dark pockets off paths; background median luma (e.g. 28-70) | cap % of near-black pixels; never on paths |
| Fog | density grows toward the threat; low saturation | GPU cost per technical-artist (e.g. ≤ 1.5 ms) |
| Influence gradient | share of frame in threat colour near the source | saturated fog only near a source |
- Write intent per zone as: purpose (tension, relief, reveal), light anchors (marker positions), states
  (normal / emergency / objective changed) and the 3 captures the checker should take.
- Emitters: audio-emitter markers with intent (vent hum, drip, pipe knock); sound choice → audio-designer.
- Flicker and strobe follow photosensitivity limits (≤ 3 flashes/s).

## Capture checks (for the checker)
- Far (e.g. 15 m) and near (5 m) from the main entrance at player eye height, game FOV, player light on;
  same frame light off with emergency light; greyscale copy.
- Measure by script: Luma contrast of each gameplay object vs a 1 m surround ring, % saturated pixels
  outside threat/interactable objects, background median luma. Blind read of the vignette by a fresh
  agent ("what happened here?").

## Sources
- https://80.lv/articles/defining-environment-language-for-video-games/ (shape language, affordance)
- https://gamedeveloper.com/design/level-design-understanding-a-level (consistent visual language)
- https://book.leveldesignbook.com/process/env-art (readability, clustering)
- https://www.w3.org/WAI/WCAG21/Understanding/three-flashes-or-below-threshold.html (flash threshold)
