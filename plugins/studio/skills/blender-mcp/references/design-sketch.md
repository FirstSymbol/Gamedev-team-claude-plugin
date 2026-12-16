# design_sketch.py: design on paper before any 3D
Read when: a humanoid model has no approved blueprint yet, the owner asks for sketches/variants, or
a joint design needs a ROM answer before modelling. Our script (numpy + cv2 + PIL, no .blend; scipy for ROM depth).

Design on paper first: the owner approves the sketch, then the model is built. Run:
`python design_sketch.py --spec d.json --out DIR [--variants 6] [--check-only]` or
`blender -b -P design_sketch.py -- ...` (delegates to host python, `$DESIGN_SKETCH_PYTHON` overrides).
Example spec: `scripts/examples/design_porcelain_android.json` (a shelled humanoid robot).
Body proxy = a humanoid template; props, vehicles and creatures use `sketch_sheet.py` instead.
- Spec keys: `name height proportions{mm overrides of the body template} materials{id:{rgb,role}} parts joints callouts refs vary`.
  Parts: `shell` (region seg+t / prim ellipsoid|box, offset, z clip, collide) `ball` (at, d, zs row) `rod` `cable`
  `rivets` `line` `face_detail` `hair_lines`; `sides:"LR"` mirrors, ids get .L/.R.
  Joints: `name bone at type dof axes{x|y|z:[min,max]} why`. Axes: x flexion (+ = distal end forward), y abduction (+ outward), z twist.
- Refs: `refs{view: mask.npy}`; paths may use `$VARS` (e.g. `$STUDIO_DESIGN_REFS`) or be relative to the
  spec file; missing masks are listed in `refs_missing` and the IoU is skipped, not failed.
- Art layer: part type `art` (vector-drawn on top, no voxels, no mask): `art: hair` (`style` bob|long|crop,
  `fringe` L|R, `eye_z`) = strand curves; `art: face` (`eye`, `lip` rgb, `eye_dx eye_z eye_w mouth_z`) = mask
  face + eyes; `art: hand` (`joint_mat`) = palm + 5 segmented fingers + knuckle balls; `art: foot` = toe block.
  A shell with `"draw": false` still collides/counts for IoU but is not painted. `"body":{"mat":"mech"}`
  colours the body underlay, so cut-backs show mechanism. Outlines are anti-aliased smoothed contours.
- Cut-backs: shell `cut_back:{at:<joint>, dz, above, below, ring, dome}` removes the rear behind the pivot
  (shifted by `dz`) over dz in [-below, above] (default ring+20), everything inside `ring`, and the far side
  of the pivot outside `dome`. Joint `double:{upper:[x,y,z], lower:[x,y,z]}` = double hinge, angle split in half.
- Options (structural variants): `options{group:{use, choices{name:{label, set{"part.key"|"joints.<name>.<key>": v},
  add[parts], remove[ids]}}}}`; `use` is applied to the main sheet. A `vary` entry `{"option": group, "title",
  "choices"?}` cycles the choices in `variants.png` with plain-word labels.
- Knee study: `knee_study:{option, choices[], joint}` (full run or `--knee-study`): each choice is built, the shin
  subtree rotated 5..165 deg in 5-deg steps; max clean flex = last step with no shell >= 3 mm deeper than at rest;
  rear opening = uncovered height behind the pivot at rest. Writes `knee_options.png/json`, `knee_table` in the result.
- Outputs: `blueprint.png` (views, tables, red checks), `checks.json` (ROM collisions with mm excess and `safe_deg`,
  symmetry, palette %, rig, `gaps` with options), `iou_<view>.png` when refs exist, `variants.png/json`, knee files.
- Gaps: every `gaps` entry carries 2-3 options; bring them to the owner as a choice instead of guessing.
- Speed (example spec, 2026-12): sheet ~7 s, 6 variants ~8 s, knee study 4 options ~6 s. Thick shells: the rear
  opening, not the hinge count, sets the knee fold (115 deg with a deep cut-back vs 75 deg with a short one).
- Limits: analytic proxy at 4 mm voxels, not the .blend body; shells are solid hulls (cables/rivets/art drawn, not
  collided); ROM tests the L side, one joint at a time; body shapes are template ellipsoids, blockier than a
  hand-drawn sheet; hands/face/hair are 2D art; text in English. Collisions are findings, not proof.

Test: `python tests/blender/test_design_sketch.py` (IoU check runs only when `$STUDIO_DESIGN_REFS` holds the masks).

## Sources
- In-house measurements on the example spec, 2026-12-14 (contest verdicts logged with `taste_log.py`).
