# Reference tools: refs → mm spec → plan → build → verify
Read when: a reference image, sheet or measured spec exists and you build or check a model against it.
Loop and stop rules: blender-mcp-artist references/reference-to-model.md (§Gates owns every threshold).
`<scripts>` = the folder in the blender-mcp SKILL.md version table. All of these run headless or on
the host; none edits the human's live file.

## ref_intake.py / ref_measure.py (pure numpy + PIL)
- One call: `python <scripts>/ref_measure.py --views front=F.png side=S.png top=T.png [--shaded front=Fs.png]
  --known-dim height=1.70 --out D [--regions head=0.8:1.0]` → `ref_pack.json`, `sheet.png`, `spec.json`, `spec.md`.
- Spec: bbox mm, width/centre profiles, landmarks, steps, holes, arcs, chamfers, seams (shaded refs),
  symmetry, per-value `confidence`, and a `build_inputs` block to copy into the plan.
- Axes as ref_compare (front: right = +X; side: right = +Y; top: up = +Y). 3/4 and photos are free
  views: no mm from ref_measure. Solve the camera with `cam_match.py`, then `ref_look.py marks` gives mm on the ground
  or straight above it (reading-references.md).
- Routine: run → open `sheet.png` + `*_annot.png` → read `consistency`/`scale_trust`, fix refs that
  disagree → plan from `build_inputs` → check with ref_compare/silhouette_fit on the same refs.
- Accuracy on the art_bench refs: bbox <= 0.55 mm, profile RMS 0.07-0.97 %; 2-4 s per case.
- Limits: shaded-ref seams biased 1-4 mm by bevels; perspective views give unreliable mm.

## cam_match.py (numpy; bpy only for `--blend`)
- `vp` = vanishing points from >= 2 line sets → focal, rotation (+ position from >= 2 3D↔2D points);
  `pnp` = DLT + LM from >= 6 point pairs (4-5 or coplanar need `--f`). Reports reprojection px.
- `--blend cam.blend` writes a camera file in its OWN headless Blender (refused live).
- Measured: PnP rms 0.25-0.35 px, f within 0.4 %; VP rotation 0.2 deg. VP needs near-orthogonal axes.

## ref_compare.py
- `blender -b m.blend -P <scripts>/ref_compare.py -- --objects Obj --views front=f.png side=s.png --out D
  [--dims x,y,z | --scale m_per_px] [--shaded front=fs.png] [--depth front=d.png] [--axes ...]`.
- Shape mode (no scale) compares aspect only; scale mode adds `size_error_pct` and centroid offset.
- Per view: `iou`, `missing_pct`, `extra_pct`, `worst_regions`; overlays grey = both, RED = missing
  (grow), BLUE = extra (cut). Fix the largest region, rerun.
- IoU alone can be gamed by a visual hull: add `--shaded` (structure correlation, concavity missing/extra,
  verdict "silhouette matches, form does not"). Shade is advisory, never a gate.
- 3/4 view: `--axes "threequarter=-0.75,1.0,-0.7"` (shape mode only). Keep a background margin.

## silhouette_fit.py
- Use when features are right but proportions are off and IoU stalls: moves rim vertices toward the
  ref outlines with a smoothed displacement field; topology never changes.
- Needs the ref placement: `--framing dims.json`, `--extent M --center x,y,z`, or `--dims`/`--scale`.
- Out: before/after IoU per view, `fit_sheet.png`; `--save` to keep, work on a duplicate to compare.
- Limits: depth/relief is carried, not restored (follow with sculpt_brush/polymodel, re-run
  `ref_compare --shaded`); a part absent from the model is not created; ~1.5 s per 2k verts per iteration.

## ref_project.py (host Python launches its own headless Blender)
- `hull` = visual-hull blockout from 2-3 calibrated silhouettes (max envelope: concavities missing).
- `contours --pack D --blend m.blend --objects Obj --out D` = signed mm per view (+ = model outside),
  ranked "region x..z: model 6.2 mm outside - pull in", overlay PNG. Ortho views only.
- `lines` = ref seams/edges (ortho, or perspective via cam_match) → curves `PRJ_lines_<view>`.
- 2-3 s per call on the crate. Limits: perspective error up to ~14 mm where a line grazes the silhouette.

## model_card.py
- `blender -b f.blend -P <scripts>/model_card.py -- card --objects Obj --out D [--plan plan.json]`
  → `card.json`, `card.md` (<= 60 lines), `parts_sheet.png`; `compare` runs on plain Python (< 1 s).
- Parts as box/cylinder/cone/sphere/capsule/torus/lathe/sweep fits with mm error, symmetry, holes.
- Humanoid (T/A pose, Z up): 18 named parts with sections and proportions; other organics: Reeb
  split + mirrored lateral appendages. Strong poses fall back to generic parts.
- Plan schema `model_plan/1|2` (box size_mm, cylinder r/h, lathe profile ...); a card works as a plan.

## plan.py / plan_build.py / verify.py
1. `plan.py init --spec spec.json [--pack D] --out plan.json` drafts model_plan/2 (parts, stations,
   thresholds, open questions); lathes get `inner_mm` from a section or top-shaded view.
2. `plan.py check plan.json` must be OK before geometry; `plan.py md` = the human checkpoint text.
3. Build with the generator or `plan_build.py` (box/cylinder/lathe; `--drop`/`--tweak` fault injection).
   Headless CLI; live `build(..., clear=False)` only adds objects.
4. `verify.py --plan --pack --out D [--reset]` = one call per build: model_card compare, ref_compare,
   contours, qa_check, mesh_stats, optional pose_check → report.md (ranked fixes <= 10, round delta,
   stall counter). About 5 s on the crate.
- Hollow/recessed objects: front/side/top cannot see the interior (vase stalled at 0.795); add a
  section view to the pack (`section=...`): vase 0.987 in one round.
- When bbox fails, contours are NOT judged: fix the bbox item first.

## Tests
`python tests/blender/test_ref_measure.py`, `test_cam_match.py`, `test_ref_speed.py`,
`test_ref_project.py`, `test_plan_verify.py`, `python tests/test_ref_look.py`; in Blender: `test_ref_compare.py`,
`test_ref_compare_shading.py`, `test_silhouette_fit.py`, `test_model_card.py`.

## Sources
- In-house measurements on tests/art_bench (crate, vase, mushroom, Suzanne), 2026-12; tests in tests/blender.
- https://docs.blender.org/api/current/mathutils.bvhtree.html (ray casts used by the checks)
