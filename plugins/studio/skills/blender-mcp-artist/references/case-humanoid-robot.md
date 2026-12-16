Read when: the asset is a humanoid robot/android/mannequin (human body as the volume reference), or a humanoid body needs its torso volumes reshaped.
# Case: humanoid robots and body-derived shells
Opt-in case notes from past humanoid-robot runs. Generic rules stay in creative-brief.md and
modeling.md; numbers here are starting points, the brief and the human decide.

## Build route
- Body FIRST, shells FROM the body: start from a human base mesh (the project's base body, or MPFB
  targets, G-449); primitives give a tube mannequin with stuck-on balls.
- Shape asked volumes with ONE analytic displacement field per volume, zero slope at the rim (G-442);
  never ellipsoids, superellipse balls or cylinders for torso, bust, glutes, thighs.
- The body is the VOLUME reference, not the surface: shell = low-res cage of the region (300-800
  faces) → subdivide 2 → shrinkwrap 0.5 → offset 4-10 mm → solidify 3-6 mm → bevel the rims.
  An offset body with ring cuts reads as a nude body with stripes.
- The cage drops small anatomy (nipples, navel, groin); smoothing alone does not. Gate: no bump with
  radius < 15 mm on any shell (shape_scan), side view shows clean domes.

## Human-likeness is the first open question (ask before building)
| Level | Reading |
|---|---|
| 0 | human with thin panel seams |
| 1 | mannequin android: human form 1:1, smooth ceramic/plastic/metal, SOME visible ball/drum joints |
| 2 | human with mechanical inserts |
| 3 | machine with human proportions (robotisation layer in full) |
Human away → build level 1 (the least risky reading) and say so in the brief.

## Level 1 recipe
- Shell = enlarged body surface smoothed of small anatomy; human hands with fingers, human feet,
  a calm stylised face; cuts only at visible joints, each a ball or drum in a socket.
- A joint drawn as a 4 mm cut reads as a seam: widen the gap to 10-20 mm, show the core flush with
  the shell (k ≈ 0.98; inset cores render as black hairlines), round the rims into the socket.
- Necks and limbs need closed cone-style cut fields (a tilted plane through a wide section makes a
  giant core). Ivory studio light ≈ key 14·d² W; close-ups framed from each part's bbox.
- Face: landmark-driven subdiv cage (feature sizes from the brief), judged on 3+ close-ups; SDF
  blobs read heavy. Brows on glossy white: a slim arched pipe relief (r ≈ 1.7 mm, sunk ≈ 1 mm).

## Reshaping torso volumes (bust, glutes)
- Never push a region along one axis or by a peaked field (cone, pyramid or shelf). Scale the base
  body's own form about the region centroid with a smooth sphere falloff, then fit a smooth surface.
- Each breast separately (centroid 2-3 cm inside the chest, near-uniform scale, y <= 1.5x, falloff
  ≈ 1.3x the base radius, midline and armpit masked); one region over the chest fuses with the armpits.
- Medial side: soft cleavage valley with a wide C1 falloff, never a pinned sternum strip; check a
  top-down raking view. Apex detail: replace the apex patch by a fitted dome.
- Volume numbers ONLY from creature-designer body-shape-atlas.md / body-shape-targets.json (/H),
  measured with `shape_card.py`; an invented "10-13 cm" was ~2x the sourced band.
- Shape gate (`shape_card.py compare` vs the base): FAIL if apex radius < base (pyramid), rim
  concavity > 2x base (stuck-on dome), or projection outside the atlas band. The human's eye on
  side + 3/4 renders still decides. Fixed measuring planes are taken once on the base body.
- Female figure (adult) starting ratios: shoulder ≈ hip width (0.24-0.26 H); waist width ≈ 0.70-0.75
  hip width; pelvis tilted 5-10 deg; tapered limbs, no constant-radius tubes.

## Self-review loop before a humanoid checkpoint
`shape_scan.py scan --pins --out-md` → `template_fit.py fit` vs the approved base body →
`pose_check.py` over joint ranges → `defect_doctor.py diagnose --scan --pose --qa --template --taste`
→ fix the top items IN THE GENERATOR → re-run; send only what passes, with the pins sheet. Log every
human verdict verbatim with `taste_log.py add`. Smooth shells: `review_shots.py --mode zebra|raking --compare`.

## Robotisation layer (levels 2-3)
- Soft zones become mechanisms: neck = vertebra column + cables; waist = segmented rings over a
  spine column; shoulder/elbow/hip/knee/ankle = ball or drum cores, shells cut back 15-40 mm.
- Hands = segmented fingers + knuckle drums + back plate; feet = sole + toe plate + heel drum; face
  = smooth faceplate with integrated visor or lenses.
- Shell outlines are designed curves (tapered tips, chevrons, overlaps); 1-2 panel lines inside big
  shells; shell thickness visible (4-8 mm) at every rim. Pistons sit in clevises ON both parts.
- Seams follow folds and joint breaks (under-bust, sternum, iliac crest, gluteal fold, inguinal,
  mid-thigh, around knee/elbow, deltoid, clavicle); each shell rigid on the bone above the fold.

## Joint map (DOF, typical limits deg; creature-designer may change them)
Clavicle 2 (±15); shoulder 3 (flex -60..180, abd 0..170, rot ±80); elbow 1 (0..145) + forearm twist
(±85, split sleeve); wrist 2 (±70, dev -20..30); fingers 3 hinges + spread; spine 3-4 segments; neck
2 + head; hip 3 (flex -20..120, abd -30..45, rot ±40); knee (0..145); ankle 2 (-20..45, inv ±25); toe (0..50).
Dependent parts: knee/elbow caps (gain 0.5), limb pistons, 3-ring abdomen (1/3 each), neck cables,
pauldron lift above 60 deg abduction (0.4), hip plates (0.3), wrist sleeve (0.5); each in `links[]`.
Exposed cores: dark ball/drum with a bolt ring; shells overlap them 5-15 mm (collision sweep proves it).

## Sources
- In-house humanoid-robot runs 2026-12 (lessons G-442, G-449 in `lessons/blender-mcp-artist.md`).
- Pack: creature-designer humanoid-characters.md, body-shape-atlas.md; blender-mcp-animator mech-rig.md.
