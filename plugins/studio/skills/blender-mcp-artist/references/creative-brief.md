# Creative brief: from a short prompt to a design worth building
Read when: the request is a short prompt ("a female android", "a robot dog", "a sci-fi crate") with
no spec, refs or style guide, or with fewer than ~5 measurable targets. Owner rule: a simple prompt
must still give a beautiful model; the artist adds the missing design, never only the literal words.

## 0. Rule
Never model a short prompt literally. First write `brief.md` (this file's sections 1-6) in the asset
folder, build 3 fast direction thumbnails, then build the picked one. The owner's words are hard
constraints, quoted verbatim at the top; everything you add is labelled `proposed` so it can be cut.

## 1. Parse the prompt (5 lines max)
| Line | Example ("humanoid female robot, many joints, big chest, nice hips") |
|---|---|
| Said (verbatim, hard) | humanoid, female, rig/animation-ready, many joints and dependent moving parts, large bust, large realistic buttocks |
| Implied (use) | adult proportions, attractive = clean silhouette + flowing lines, game asset = budget + Unity |
| Open (you decide, label proposed) | style era, materials, colour, face, detail density, height |
| Ask first (changes everything) | the 1-2 axes where readings differ most (robot: how human it looks); one question with 3-4 named options |
| Never add | things that contradict the said line (no bulky armour hiding the asked figure) |
| Rating | game-safe default: no explicit anatomy unless the owner asks; shells and plates follow the form |

## 2. Three directions, then pick
- Each direction = name + 3 adjectives + design language (shape family, materials, detail density,
  era/reference genre) + one sentence "what makes it memorable".
- Make them DIFFERENT on at least 2 axes (shape family, material split, exposed vs covered mechanics).
  Robot examples: A "Ceramic android" (smooth white shells, thin seams, dark exposed joints, few
  glowing accents); B "Industrial frame" (painted steel plates, visible pistons, hazard decals,
  rugged bevels); C "Art-deco automaton" (brass/enamel, fan-shaped plates, rhythmic grooves).
- Directions differ in SILHOUETTE (black fill must tell them apart), not only in colour or trim:
  same body + different paint = one direction (fail, female android run 1). Vary at least two of:
  proportion system, shell coverage (full / partial / skeletal), limb construction (sleeves vs
  exposed frame), head and shoulder line, mechanism density.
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
the `links[]` rows with gain and range, and a collision sweep that poses links too (modeling.md G-447).
Plates over a 2-axis chain (neck, tail, spine): TELESCOPE them (each plate under the next, one
direction), never alternate two layers; gap = (overlap + plate half-height·sin(max bend))·sin(side
range). A mech-horse neck went 224 → 5 colliding poses in 4 builds before this rule.
Animator owns: drivers/constraints from `links[]` (mech-rig.md).

## 5. Beauty check (before showing the owner; fix the worst first)
1. Proportions match the chosen system (creature-designer humanoid-characters.md) within 3 %.
2. Silhouette reads the said traits from front, side, 3/4 at 25 % size.
3. No uniform detail: rest zones exist; detail density ramps toward focal points.
4. Every edge has a bevel / weighted normal that catches a highlight (no razor or blobby edges).
5. Seams flow with the form; every seam ends on a joint or another seam.
6. Material split ≥ 2 values apart; accent ≤ 8 %; no flat single colour.
7. Mechanisms explain themselves: each moving part has a visible pivot and a link row.
8. From the detail checkpoint on: Cycles 3-point studio + rim light (MechSpider `spider_studio.py`)
   before any verdict. Compare with the last accepted version side by side.

## 6. Brief file template (`<asset>/brief.md`)
`Said` · `Implied` · `Proposed` (style, materials, palette, height, budget) · `Directions A/B/C` +
pick + why · `Design language` (section 3 lines) · `Moving parts` (table: part, kind, driver, range)
· `Joint list` (name, DOF, min/max) · `Measurements` (table, one column per direction: height,
shoulder / waist / hip width, said-trait numbers, part count, deviations) · `Checkpoints` (directions sheet → blockout + sweep → detail
renders → rig) · `Out of scope`.

## Humanoid robots (worked case: female android, 2026-12)
- Build route (run 1 lesson: primitives gave a tube mannequin with stuck-on balls): body FIRST, shells
  FROM the body. Start from a human base mesh (the project's own base body, e.g. owner's
  `Human Template/female/female_high.blend`, or MPFB targets, modeling.md G-449); shape the asked
  volumes on it with ONE analytic displacement field per volume (G-442: zero slope at the rim, so
  the form grows out of the chest/pelvis, never a sphere added on top); then cut shells out of the
  body surface: select a region between seam lines, offset outward 4-10 mm, solidify 3-6 mm, bevel
  the rims. Never ellipsoids, superellipse balls or cylinders for torso, bust, glutes, thighs.
- The body is the VOLUME reference, not the surface to paint (run 2 lesson: an offset body with ring
  cuts reads as a nude body with stripes, not a robot). Shell surface = low-res cage of the region
  (remesh/decimate to 300-800 faces per shell) → subdivide 2 → shrinkwrap toward the body at 0.5 →
  offset; the cage cannot hold nipples, navel or groin detail, smoothing alone does not remove them.
  Check: no bump with radius < 15 mm on any shell (curvature scan), side view shows clean domes.
- Human-likeness is the FIRST open question for any humanoid robot: ask the owner before building
  (run 3 lesson: the owner wanted "looks like a human", the artist was adding machinery). Levels:
  0 human with thin panel seams (Detroit-style androids); 1 mannequin android: human form 1:1,
  smooth ceramic/plastic/metal surface, SOME visible ball/drum joints (ball-jointed-doll logic;
  owner's pick 2026-12-08); 2 human with mechanical inserts (Ava-style); 3 machine with human
  proportions (layer below in full). Owner away → build level 1 and say so.
- Level 1 recipe: the shell IS the (enlarged) body surface, smoothed of small anatomy; human hands
  with fingers, human feet, a calm stylised human face; cuts only at the visible joints (neck,
  shoulders, elbows, wrists, waist, hips, knees, ankles, finger knuckles as the owner allows), each a
  ball or drum seated in a socket with a 2-4 mm gap; dependent parts stay subtle (knee/elbow double
  joint, sliding seam plates, waist ring).
- Face (feminine): a landmark-driven subdiv cage (small nose, full lips, soft small chin, high
  cheekbones, almond eyes), judged on 3+ close-up renders; SDF blobs read masculine (owner: "the
  face looks like a man's"). Brow ridges displaced on a level-2 cage vanish on glossy white: make
  brows a slim arched pipe relief (r ≈ 1.7 mm, sunk ≈ 1 mm) on the rigid skull part.
- Level 1 lessons (run 4): a joint drawn as a 4 mm cut reads as a seam line, not a joint: widen the
  gap to 10-20 mm and show the ball/drum core in it (flush to the shell surface, k ≈ 0.98; inset
  cores render as black hairlines), shell rims rounded into the socket. Nipple-scale bumps survive
  Taubin and Laplacian: replace the bust region by a fitted smooth surface (low-res cage of the
  region → subdivide → shrinkwrap), then check curvature. "Beautiful" bust = lifted: fullness in the
  upper pole, lowest point no lower than mid upper-arm height in T-pose, not a hanging teardrop.
  Necks and limbs need closed cone-style cut fields (a tilted plane through a wide section makes a
  giant core). Studio light for ivory ≈ key 14·d² W; close-ups framed from each part's bbox.
- Enlarging bust/glutes (owner on run 4: "пирамиды на груди и заднице"): never push a region along
  one axis or by a peaked field (gives a cone/pyramid or a shelf). Scale the base body's own form
  about the region centroid with a smooth sphere falloff (bust ≈ 1.3-1.4× + 2-3 cm lift, glutes ≈
  1.2-1.3× about a centre inside the pelvis), then fit a smooth surface. Gate: side + 3/4 torso strip
  next to the unmodified body at the same camera; the forms must be round domes, same natural shapes
  only bigger (no apex, no ridge). No nipples by default.
  Bust = each breast separately (centroid 2-3 cm inside the chest, near-uniform scale, y ≤ 1.5×,
  falloff ≈ 1.3× the breast base radius, midline |x| < 2 cm and armpit masked); one region over the
  whole chest with a 2× forward scale gives a blob fused with the armpits (run 5 interim).
- Robotisation layer (levels 2-3; at level 1 only the joints):
  - Soft zones become mechanisms: neck = vertebra column + cables; waist = segmented rings over a
    visible spine column; shoulders, elbows, hips, knees, ankles = ball or drum cores, shells cut back
    15-40 mm around them so the core shows.
  - Hands = segmented fingers with knuckle drums and back-of-hand plate; feet = sole plate + toe
    plate + heel/ankle drum (no human toes); face = smooth faceplate mask with an integrated visor or
    eye lenses set into the head shell (no human nose/lip detail, no slab glued on).
  - Shell outlines are designed curves (tapered tips, chevrons, overlaps), not straight horizontal
    cuts; 1-2 secondary panel lines inside big shells; shell thickness visible (4-8 mm) at every rim.
  - Every piston/rod sits in clevis anchors ON the two parts it connects (≤ 5 mm from their
    surfaces), length from the joint geometry; nothing floats.
- Seams follow natural folds and joint breaks: under-bust, sternum line, iliac crest, gluteal fold,
  inguinal line, mid-thigh, above/below knee and elbow, deltoid edge, clavicle. Each shell is rigid
  on the bone above the fold; the gap at the fold shows a dark joint core or sliding plate.
- Female figure (adult): shoulder width ≈ hip width (0.24-0.26 H) in front view; waist WIDTH ≈
  0.70-0.75 of hip WIDTH (front view; measure the glute depth separately, side view), pelvis tilted
  forward 5-10 deg, small thigh gap, tapered calves, long thin neck, limbs with muscle taper (no
  constant-radius tubes).
- Volume numbers: ONLY from creature-designer `references/body-shape-atlas.md` +
  `body-shape-targets.json` (sourced, /H), measured with `shape_card.py`. Never invent them: the
  earlier guess "large bust 10-13 cm" was ~2× the sourced large band (≈ 0.039-0.048 H ≈ 6.5-8 cm)
  and produced every "strange bust" of runs 1-5. Owner-approved base body = the shape reference.
  Shape gate (blender-mcp `scripts/shape_card.py`): extract the card of the base and of every
  candidate, `compare`; FAIL if bust/glute apex radius < base (pyramid), bust_rim_concavity > 2× base
  (stuck-on dome; run 5 was 52×), or projection outside the atlas band. Metrics passing is necessary,
  not sufficient: the owner's eye on side + 3/4 renders still decides. Any other form or hollow
  on any part: blender-mcp `scripts/shape_scan.py` (`scan` shape-index/curvedness map + creases and
  blobs per body region, `diff` vs the base lists new/missing/changed features, `query`). Smooth
  shells: `review_shots.py --mode zebra|raking --compare` (same studio for all candidates). Joints:
  `pose_check.py` over the joint ranges before any hand-off (penetration, gap/void, strain, volume
  loss; run-4 joints failed 16/20 poses: pelvis/thigh 88 mm in a squat). Self-review loop before
  ANY checkpoint to the owner: `shape_scan.py scan --pins --out-md` (numbered features with region,
  landmark, vertex ids; folds included) + `template_fit.py fit` vs the approved template (per-region
  mm, proportions apart) -> `defect_doctor.py diagnose --scan --pose --qa --template --taste` -> fix
  the top items IN THE GENERATOR -> re-run; send the owner only what passes, with the pins sheet.
  Log every owner verdict verbatim with `taste_log.py add`. Medial side (owner: "резкая
  как стена"): never pin a sternum strip; the two breasts meet in a soft cleavage valley with a wide
  C1 falloff; check a top-down view with raking light. Nipple + areola: replace the apex patch by a
  fitted dome, smoothing does not remove them (even the base body's are poor). Fixed
  planes, taken ONCE on the unmodified base body and stored in the brief: bust = max forward extent
  of the final bust region minus the coronal plane through the most forward sternum point at
  4th-rib height; glutes = max backward extent of the glute region minus the coronal plane through
  the most posterior sacrum point. Waist/hip widths = outer silhouette (shell or body, whichever is
  outside) in the front view. Shape matters more than size: bust = teardrop with
  upper slope and under-bust fold, set slightly apart and outward; glutes = rounded mass whose peak
  sits at the lower third with a clean gluteal fold; both blend into the body. Side view in every
  checkpoint.
- Joint map (DOF, typical limits deg): clavicle 2 (±15), shoulder ball 3 (flex -60..180, abd 0..170,
  rot ±80), elbow hinge 1 (0..145) + forearm twist 1 (±85, split sleeve), wrist 2 (flex ±70, dev
  -20..30), fingers 3 hinges + MCP spread, spine 3-4 segments (share bend), neck 2 segments + head,
  hip ball 3 (flex -20..120, abd -30..45, rot ±40), knee hinge (0..145), ankle 2 (dorsi -20..45, inv
  ±25), toe hinge (0..50). Values are starting points; owner or creature-designer may change them.
- Dependent parts that sell "many joints": knee and elbow caps (gain 0.5), thigh / calf / forearm
  pistons, 3-ring abdomen (gain 1/3 each), neck cable bundle, shoulder pauldron that lifts with arm
  abduction (gain 0.4 above 60 deg), gluteal / hip plates that slide on hip flexion (gain 0.3),
  wrist twist sleeve (0.5), finger knuckle covers. List each in `links[]`.
- Exposed joint cores: dark metal ball or drum with a ring of bolts; shells overlap them by 5-15 mm
  so no gap shows at the full range (collision sweep proves it).

## Sources
- Pack: hardsurface-designer design-language.md (shape language, functional logic, wear, materials),
  creature-designer humanoid-characters.md (proportions, Winter/Drillis-Contini), art-director
  target-image-loop.md (judge rubric), blender-mcp-animator mech-rig.md (joints.json, actuators).
- https://docs.blender.org/manual/en/latest/animation/drivers/index.html (drivers for linked parts)
- Owner feedback 2026-12-08: short prompts gave plain models; the artist must add design itself.
