# Fast build: the default way to make a NEW model or scene
Read when: any NEW object, room, building or environment, with or without references. Owner's pick of 2026-12-30
after side-by-side tests: this order gave the best result for the time. Not for the fix lane.
Goal: an excellent, realistic result as fast as possible. Most of the time goes into thinking and writing code, not
into rendering, so plan short, write once, look carefully, fix in batches.

## Rules
- Headless scripts, not the live Blender: `--factory-startup --python-exit-code 1` (without it a script error still
  returns 0). Write files with the Write tool, not shell heredocs. Own flags go after `--`.
- Order: big shapes and everything the brief asks for first, then detail where the cameras look. Save a complete,
  valid `.blend` early and keep it valid.
- ALL renders and checks: Cycles on the GPU, 32 samples, OpenImageDenoise with `scene.cycles.denoising_use_gpu = True`.
  No EEVEE, no lower "draft" setting. 128 samples only for a showcase picture with visible noise.
- All views in ONE run. A full-size check picture without remarks, model unchanged since, IS the final: no second render.
- Several agents share one GPU: wrap each Blender run in `build_log.py` (scripts path in `studio:blender-mcp`
  SKILL.md), `--gpu` when it renders. It queues renders first come first served and logs where the time went.
- No `sleep` or wait loops. Write the next piece while a run goes on.
- A time limit exists only if the handoff names one: then valid `.blend` at 60 % of it, last render started at 85 %.

## Way of working
1. Plan, ≤ 60 s (a scene ≤ 90 s): at most 8 lines in `CARD.md`: the facts that make the shape (how many, which
   direction, what is wide or narrow, which parts touch and where), the 3 riskiest zones, a triangle budget per part that
   adds up to 85 % of the limit.
2. Cameras.
   - With a photo, ≤ 90 s: solve the main camera from 8-15 landmark points (`cam_match.py`, or one short least-squares
     script without Blender). About 2 % of the picture width is good enough: go on, do not polish. Points must differ in
     depth; a lens far over 150 mm for a normal photo means they do not. Close-ups: same method or by eye.
   - Without a photo, ≤ 60 s: place the cameras by numbers from your own plan (place, target, lens).
3. Write the whole object or scene in one go: parametric modules, separate real parts, real sizes in metres.
4. Trial picture = all views at full size in one run, final settings. Look twice:
   a) the whole picture, like a stranger (next to the photo if there is one): silhouette, how neighbouring parts meet,
      does each part read as the real thing;
   b) the risky zones enlarged, next to their reference crops, going through the card and the brief.
   Also look for burnt-out highlights and flat, empty surfaces. Rate each fault 1-5.
5. Fix all faults of 3 and more in one batch. Up to 4 rounds, more on request in hard cases. What counts is the result
   for the time: stop when nothing of 3 or more is left or a round brings no visible gain.
6. The build itself prints triangles (evaluated, with modifiers and copies), size and lowest point. No other checking
   scripts at this stage, unless the brief sets a measured gate (IoU: reference-to-model.md §Gates).
7. Materials by principle: the structure of the real material, wear where hands and feet touch, dirt in corners, varied
   roughness. Every separate part carries its own random number that shifts tone and roughness slightly. Amount of wear
   as in the photo; without one, believable.

## Traps that cost a round each
| Trap | Instead |
|---|---|
| Helper puts lids on open rings, hides what is inside | caps off by default for shells, globes, gauges, lamps |
| Flipped normals on panels and boolean cutters | orient outward in the helper, once |
| Glass goes black or hides what is behind it | Fresnel on front faces only; nothing opaque in front of what must be seen |
| Two noise-displaced layers cut through each other | same seed for both |
| First build far over the triangle budget | count per part in the first build; bolts, grips, tyres and copies first |
| A failed build, then a render of the old file | check the exit code before the render |
| Overlapping faces at wall joints (black patches) | join walls with openings into one outline; faces ≥ 1 cm apart |
| Studio floor rises in front of a distant fitted camera | let the backdrop rise behind the object only |
| Late-bound function in a loop (one house gets the roof of another) | bind loop values as default arguments |

## Scenes and buildings
- One agent builds a whole small scene (6 furnished houses, gardens and a square took 32 min in one agent).
- Every house or room its own plan: footprint, height, roof, facade; rooms with walls, doorways, stairs, furniture for
  their use, appliances and small things of daily life. Furniture on the floor, along walls, clear of doors and walkways.
- No empty or unfinished patch, no visible end of the world in any picture: fill behind the houses and at the edges too.
- Collections per house (`H1_roof`, `H1_floor0`, ...), so roofs lift off. Render each floor without its roof in the FIRST
  round: clashes of walls, roofs and furniture found late cost most.
- Interior pictures need their own light or exposure; check them in the same run as the outside.
- Leaves: small, bent, more than one shape; flat diamonds show at once on near trees.

## Then
- Picture or `.blend` asked → done: report.
- Game asset (FBX, engine, LODs, bake) → playbook steps 5-10 on the accepted model. Moving parts stay separate, with
  named pivots, from the first build on, so the animation-ready rule costs nothing later.

## Report
`NOTES.md` ≤ 15 lines: what took time, what was redone, number of rounds, what would speed you up. Open the final renders
and compare them with refs and brief before you return. Return: paths, minutes, triangles, checks, known flaws.

## Sources
- Own tests, 2026-12-29/30, Blender 5.3.1, RTX 3060 Laptop: motorcycle, armchair, lantern in 4 variants, a district in 2;
  render presets against a 2048-sample reference (Cycles 32 + OIDN: 1.2 % error, about 2.6 s a frame; EEVEE: 7.2 %).
- https://docs.blender.org/manual/en/latest/render/cycles/render_settings/sampling.html (denoiser, GPU option)
- https://docs.blender.org/manual/en/latest/advanced/command_line/arguments.html (`--python-exit-code`)
