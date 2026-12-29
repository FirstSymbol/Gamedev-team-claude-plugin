# Creative brief: from a short prompt to a design worth building
Read when: an ORIGINAL design (creature, character, robot, hero prop) is requested by a short prompt with no
spec, refs or style guide. Not for known things, photos, rooms and places: those go straight to fast-build.md. Owner rule: a simple prompt must
still give a beautiful model; the artist adds the missing design, never only the literal words.
Not for edits of an existing asset (fix lane, `studio:blender-mcp` export-verify.md).
Humanoid robots/androids: also read case-humanoid-robot.md.

## 0. Rule
Never model a short prompt literally. First write `brief.md` (this file's sections 1-6) in the asset
folder, build 3 fast direction thumbnails, then build the picked one. The owner's words are hard
constraints, quoted verbatim at the top; everything you add is labelled `proposed` so it can be cut.

## 1. Parse the prompt (5 lines max)
| Line | Example ("a four-legged scout robot, lots of moving parts, friendly") |
|---|---|
| Said (verbatim, hard) | four legs, robot, many moving parts, friendly, rig/animation-ready |
| Implied (use) | readable silhouette, game asset = budget + Unity, moving parts must work |
| Open (you decide, label proposed) | style era, materials, colour, head shape, detail density, size |
| Ask first (changes everything) | the 1-2 axes where readings differ most (e.g. how animal-like); one question with 3-4 named options |
| Never add | things that contradict the said line (no aggressive weapons on a "friendly" robot) |
| Rating | game-safe default: no explicit anatomy unless the owner asks; shells and plates follow the form |

## 2. Three directions, then pick
- Each direction = name + 3 adjectives + design language (shape family, materials, detail density,
  era/reference genre) + one sentence "what makes it memorable".
- Make them DIFFERENT on at least 2 axes (shape family, material split, exposed vs covered mechanics).
  Robot examples: A "Ceramic android" (smooth white shells, thin seams, dark exposed joints, few
  glowing accents); B "Industrial frame" (painted steel plates, visible pistons, hazard decals,
  rugged bevels); C "Art-deco automaton" (brass/enamel, fan-shaped plates, rhythmic grooves).
- Directions differ in SILHOUETTE (black fill must tell them apart), not only in colour or trim:
  same body + different paint = one direction (fail). Vary at least two of: proportion system,
  shell coverage (full / partial / skeletal), limb construction (sleeves vs exposed frame), head and
  shoulder line, mechanism density.
- Thumbnail = the blockout at final scale, 3 views (front, side, 3/4) in flat colours of the
  material split, one sheet for all 3 (`<asset>/previews/directions.png`). Primitive blockouts: ≤ 15 %
  of budget; body-derived humanoids: one shared body + per-direction shell/mechanism scripts, ≤ 100 calls.
  Render: Workbench/EEVEE for this sheet only (Cycles starts at the detail checkpoint); delete the
  factory cube first; Workbench `shading.light = "FLAT"` or studio light with exposure +0.5..+1 so
  light materials stay light. Build one direction per Blender process (or a prefixed collection),
  else names get `.001`. Sheet: `tests/art_bench/contact_sheet.py` or PIL, labels + numbers per row.
- Pick rubric (owner away; owner present → send the sheet and ask, a mix is allowed): 1) said traits
  read in black fill, front + side; 2) moving parts visible and plausible; 3) memorable in one
  sentence; 4) fewest build risks. Score 0-2 each, say why in one line, keep the others for a swap.
- Phase 1 writes parts + pivots (`parts_<dir>.json`); full `joints.json` with limits, `links[]` and
  the collision sweep is phase 2 on the picked direction only.

## 3. Design language (write it down before modeling)
- Shape family: dominant primitive (ovoid / box / wedge) + one secondary; repeat both at 3 scales.
- Big / medium / small = 60 / 30 / 10 % of surface; leave REST zones (large calm surfaces) so the
  detail zones read; detail clusters at joints, waist, neck, hands, face edge.
- Lines: panel seams follow the form's flow lines (muscle direction on a body, airflow on a
  vehicle), never a random grid; seams meet at joints, wrap around tangents, end on another seam.
- Contrast pairs that make a model pretty: soft shell vs hard mechanism, light shell vs dark
  joints, matte vs glossy, calm vs busy, warm accent vs cool base.
- Accent colour ≤ 5-8 % of area, placed on the focal points (face, chest core, joint lights).
- Silhouette test: black fill front + side must read the said traits at 25 % size.

## 4. Function and dependent motion (moving parts that depend on each other)
"If you figure out how it works, it designs itself" (hardsurface-designer design-language.md).
Every visible mechanism has a cause and a range; write it into `joints.json` `links[]`:
```json
{"links": [
 {"driven": "KneeCap.L", "driver": "Knee.L", "axis": "x", "gain": 0.5, "offset": 0, "clamp": [0, 70],
  "why": "cap rotates half the knee angle so it covers the gap"},
 {"driven": "Piston.Thigh.L", "kind": "actuator", "anchors": ["Thigh.L", "Shin.L"], "stroke": [0.21, 0.29]},
 {"driven": "Spine.02", "driver": "CTRL_Torso", "axis": "x", "gain": 0.35,
  "why": "bend shared over 3 vertebra rings"}]}
```
Kinds that look rich and stay riggable (pick 6-12 per character, not all):
| Kind | How it moves | Rig (animator) |
|---|---|---|
| Cover plate / cap | rotates a fraction of the joint (0.3-0.6) to hide the gap | driver on the joint angle |
| Piston / actuator | cylinder + rod between two parts, stroke follows the joint | Damped Track pair (mech-rig.md §5) |
| Sliding plates (scales) | overlapping shells slide along the bend, each a fraction | chained drivers, gain 1/N |
| Segmented column | spine / neck / waist rings share one rotation | Copy Rotation 1/N or spline IK |
| Twist sleeve | forearm / upper-arm split ring turns with the wrist twist | Copy Rotation Y, influence 0.5 |
| Counter-rotating ring / gear | turns opposite to its neighbour by ratio | driver `-ratio * angle` |
| Cables / hoses | hang between two parts, slack at rest | hooked curve (mech-rig.md §5) |
| Fans / vents / lights | open with a pose value or a custom prop | driver on a custom property |
Artist owns: separate named parts, pivots at the true axis, overlap so no gap at the full range,
the `links[]` rows with gain and range, and a collision sweep that poses links too (G-447).
Plates over a 2-axis chain (neck, tail, spine): TELESCOPE them (each plate under the next, one
direction), never alternate two layers; gap = (overlap + plate half-height·sin(max bend))·sin(side
range). Measured on a quadruped neck: 224 → 5 colliding poses in 4 builds after this rule.
Animator owns: drivers/constraints from `links[]` (mech-rig.md).

## 5. Beauty check (before showing the owner; fix the worst first)
1. Proportions match the chosen system (creature-designer humanoid-characters.md) within 3 %.
2. Silhouette reads the said traits from front, side, 3/4 at 25 % size.
3. No uniform detail: rest zones exist; detail density ramps toward focal points.
4. Every edge has a bevel / weighted normal that catches a highlight (no razor or blobby edges).
5. Seams flow with the form; every seam ends on a joint or another seam.
6. Material split ≥ 2 values apart; accent ≤ 8 %; no flat single colour.
7. Mechanisms explain themselves: each moving part has a visible pivot and a link row.
8. From the detail checkpoint on: Cycles 3-point studio + rim light (`review_shots.py --studio
   standard` or `turntable.py --rig studio`) before any verdict. Compare with the last accepted
   version side by side.

## 6. Brief file template (`<asset>/brief.md`)
`Said` · `Implied` · `Proposed` (style, materials, palette, height, budget) · `Directions A/B/C` +
pick + why · `Design language` (section 3 lines) · `Moving parts` (table: part, kind, driver, range)
· `Joint list` (name, DOF, min/max) · `Measurements` (table, one column per direction: height,
key widths, said-trait numbers, part count, deviations) · `Checkpoints` (directions sheet →
blockout + sweep → detail renders → rig) · `Out of scope`.

## Sources
- Pack: hardsurface-designer design-language.md (shape language, functional logic, wear, materials),
  creature-designer humanoid-characters.md (proportions, Winter/Drillis-Contini), art-director
  target-image-loop.md (judge rubric), blender-mcp-animator mech-rig.md (joints.json, actuators).
- https://docs.blender.org/manual/en/latest/animation/drivers/index.html (drivers for linked parts)
- Owner feedback 2026-12-08: short prompts gave plain models; the artist must add design itself.
