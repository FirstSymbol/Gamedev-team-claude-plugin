# Target-image loop: build to a locked in-engine target, judged by a fresh critic
Read when: a scene, level slice, key asset or style target must reach a look ("make it look like X"),
when review rounds stall, or when a maker asks for look acceptance.

## The target
- One locked image per shot: `.team/specs/art/targets/<id>.png` + camera (position, FOV/lens),
  resolution, platform tier. Human-supplied or approved; a generated one passes the AI-art gate
  (references/ai-assisted-art.md: tool licence, IP look-alikes, disclosure).
- It must read as an in-engine screenshot from the game camera, not concept art, a cinematic, photo
  or painting: makers try to match it pixel for pixel. Prompt/brief it that way.
- Existing product: capture the current build at the same camera first and refine FROM it, so the
  target is an improvement, not a different game.
- Lock it before the loop starts (and the clock, if there is a time box). Changing the target
  mid-loop = new loop, new baseline score.

## Loop (maker: technical-artist, level-designer, blender-mcp-artist, unity-developer)
1. Implement a pass; self-test (runs, no errors, FPS measured on the target tier).
2. Capture at the target camera and resolution (in-app capture, `studio:mcp-live-apps`).
3. Judge = a FRESH agent each round (no maker context): gets target, current capture, the previous
   capture + verdict. Art-director owns the rubric and the final call.
4. Maker fixes every listed gap; self-test; recapture; repeat.

## Judge rubric (score out of 10, fractions allowed)
| Axis | Points | Checks |
|---|---|---|
| Composition | 0-3 | camera, framing, layout; position and scale of every major element |
| Lighting | 0-3 | palette, exposure, shadows, contrast, atmosphere, reflections, glows; not darker/brighter overall |
| Materials | 0-3 | each surface: texture, roughness, translucency, wetness; nothing blocky/plastic/fake unless the target is |
| Details | 0-1 | small props, specks, edges, decals; fine-toothed comb |
- Every gap is actionable: name the element, what is wrong, and the fix ("tree canopy reads as one
  sphere: split into 3-5 card clusters, add translucency"), never "looks fake". Long lists are fine.
- Redesign is allowed: if a model, the lighting rig or the camera must be redone, say so.
- With a previous verdict: stay consistent; a regression scores lower.

## Exit rules
| State | Action |
|---|---|
| score >= 8 and FPS within budget | stop; show the capture; ask the human about more rounds |
| score >= 8, FPS over budget | optimise lossless first, then minimal-visual-impact; re-judge (no visual regression) |
| best score not up by a full point in 2 rounds, or the same gap named twice in a row | stall approaching: stop tweaking; rethink assets, placement, lighting rig, camera; aim for a big jump |
| the big rethink scored the same or worse | stalled: stop and ask the human whether it is good enough or what is off |
- Never trade fidelity for the time box; better a beautiful partial than an ugly complete.
- Asset sourcing order when a look needs geometry: licensed library asset (licence gate) →
  image-to-3D from a crop of the target (paid credit: human go each time) → Blender build
  (blender-mcp-artist) → procedural. Generated textures/normals beat flat or noise substitutes.

## Sources
- https://github.com/achimala/dream-loop (MIT, 2026-09; judge rubric, exit criteria, asset order)
- Pack lessons G-079 (WIP until a fresh checker passes), G-126 (acceptance from the checker and engine renders)
