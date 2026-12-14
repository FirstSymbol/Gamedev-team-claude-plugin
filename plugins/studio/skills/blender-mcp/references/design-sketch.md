# design_sketch.py: design on paper before any 3D
Read when: a model has no approved blueprint yet, the owner asks for sketches/variants, or a joint
design needs a ROM answer before modelling. Our script (numpy + cv2 + PIL, no .blend; scipy for ROM depth).

Design on paper first: the owner approves the sketch, then the model is built. Run:
`python design_sketch.py --spec d.json --out DIR [--variants 6] [--check-only]` or
`blender -b -P design_sketch.py -- ...` (delegates to host python, `$DESIGN_SKETCH_PYTHON` overrides). Example spec:
`scripts/examples/design_porcelain_android.json` (v4 numbers, re-created without tracing).
- Spec keys: `name height proportions{mm overrides of the female template} materials{id:{rgb,role}} parts joints callouts refs vary`.
  Parts: `shell` (region seg+t / prim ellipsoid|box, offset, z clip, collide) `ball` (at, d, zs row) `rod` `cable` `rivets` `line` `face_detail` `hair_lines`; `sides:"LR"` mirrors, ids get .L/.R. Joints: `name bone at type dof axes{x|y|z:[min,max]} why`.
  Axes: x flexion (+ = distal end forward), y abduction (+ outward), z twist.
- Art layer: part type `art` (vector-drawn on top, no voxels, no mask): `art: hair` (`style` bob|long|crop, `fringe` L|R, `eye_z`) = strand curves; `art: face` (`eye`, `lip` rgb, `eye_dx eye_z eye_w mouth_z`) = mannequin mask + amber eyes; `art: hand` (`joint_mat`) = palm + 5 segmented fingers + knuckle balls; `art: foot` = toe block. Any shell with `"draw": false` still collides/counts for IoU but is not painted (the art part replaces it). `"body":{"mat":"mech"}` colours the body underlay, so cut-backs show mechanism. Outlines are anti-aliased smoothed contours (no voxel steps).
- Cut-backs: shell `cut_back:{at:<joint>, dz, above, below, ring, dome}` removes the rear behind the pivot (shifted by `dz`) over dz in [-below, above] (default ring+20, which clears the rounded tail), everything inside `ring`, and the far side of the pivot outside `dome` (an upper shell loses below the pivot, a lower one above it). Joint `double:{upper:[x,y,z], lower:[x,y,z]}` = BJD double hinge, and the angle is split in half across the two pivots.
- Options (structural variants): `options{group:{use, choices{name:{label, set{"part.key"|"joints.<name>.<key>": v}, add[parts], remove[ids]}}}}`; `use` is applied to the main sheet (`apply_options`). A `vary` entry `{"option": group, "title", "choices"?}` cycles the choices in `variants.png` and puts the plain-word labels under each thumbnail.
- Knee study: `knee_study:{option, choices[], joint}`, run on a full run or with `--knee-study` alone: each choice is built, the shin subtree is rotated 5..165 deg in 5-deg steps, max clean flex = last step with no shell >= 3 mm deeper than at rest, rear opening = uncovered height behind the pivot at rest. Writes `knee_options.png` (insets at rest / 90 / max, the same 1.6 mm/px) + `knee_options.json`, and `knee_table` in the result.
- Outputs: `blueprint.png` (views, tables, red checks), `checks.json` (ROM collisions with mm excess and `safe_deg`, symmetry, palette %, rig, `gaps` with options, applied `options`), `iou_<view>.png` when `refs` given, `variants.png` + `variants.json` with `--variants N` (the `vary` block steps parameters or options), `knee_options.png/json`.
- Gaps: every `gaps` entry carries 2-3 options; bring them to the owner as a choice instead of guessing.
- Measured (porcelain android, 2026-12-14): sheet 6.5 s, 6 variants 8.2 s, knee study 4 options 6.2 s, wall 22 s; IoU vs turnaround front 0.862 / side 0.874 / back 0.862. Knee table: a) XL ball + 210 mm cut-back 115 deg / 212 mm; b) 80 mm cut-back 75 deg / 80 mm; c) BJD double, 2x15 mm cuts 80 deg / 76 mm; c2) BJD double, 2x50 mm cuts 110 deg / 144 mm. With thick porcelain shells the rear opening, not the hinge count, sets the fold.
- Limits: analytic proxy at 4 mm voxels, not the .blend body; shells are solid hulls (cables/rivets/art are drawn, not collided); ROM tests the L side, one joint at a time, and the knee study tests knee flexion only; body shapes are template ellipsoids, so the anatomy is blockier than a traced or hand-drawn sheet (thighs, side profile); hands/face/hair are 2D art, not volumes; text in English. Collisions are findings, not proof: the porcelain spec honestly reports knee 140 deg hitting the thigh plate (clear to 112-115 deg).

Test: `blender -b --factory-startup -P tests/blender/test_design_sketch.py` (exit 0 = ALL PASS; needs the v4 turnaround masks on D:).

## Sources
- Own measurements, porcelain android contest 2026-12-14 (owner verdicts T-018..T-025 in `.team/taste/owner_taste.jsonl`).
