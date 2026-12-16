# Organic and joint tools: sculpt, relief, retopo, shape reading, cuts, joint ROM
Read when: sculpting or refining an organic form by script, retopologising a deforming head/body,
reading or diagnosing a surface, cutting a skin into parts, or proving joints over their range.
`<scripts>` = the folder in the blender-mcp SKILL.md version table. Measured history: script docstrings.

## sculpt_brush.py (numpy, deterministic, no Sculpt Mode)
- Strokes JSON: `brush` draw|clay|crease|inflate|pinch|smooth|flatten|grab, `points` (world xyz) or
  `curve`, `radius` m, `strength` 0..1 (negative subtracts), `falloff`, `normal_mode`, `grab_vector`.
- `blender -b head.blend -P <scripts>/sculpt_brush.py -- --objects Head --strokes s.json --symmetry X --save out.blend`
- Needs a dense mesh (about 1 vertex per radius/4); strength 1 ≈ 0.8 x radius deep; one point = one weak dab.
- Mirrors across the object's LOCAL axis; `--mask-group G` limits the edit. Reports non-manifold before/after.
- Big soft volumes: ONE analytic displacement field with zero slope at the rim, not stacked grabs (G-442).

## shade_refine.py / rim_relax.py (headless CLI)
- shade_refine: relief from SHADED refs (fit the light, solve a per-pixel depth offset, apply to
  front-facing verts). Needs a dense High (voxel <= 3 mm) or `--subdivide`; after silhouette_fit,
  before retopo; ~10 s a pass. `rim_relax` first removes false rims the shading says are smooth.
- `--blend h.blend --obj High --ref ".../{view}_shaded.png" --dims dims.json --views front,threequarter --out o.blend`

## face_features.py
Stylised face relief from measured centres (eye socket + rim, brow, nose, nostrils, mouth, ear cup);
recipes and numbers: face-sculpt-recipes.md.

## loop_retopo.py (headless, own process, short timeout: G-429)
- Retopo of a dense sculpt that must deform: QuadriFlow half base + mirror, concentric loops around
  eyes/mouth (poles outside the zones), shrinkwrap + relax, X-symmetric, within `--budget`.
- `--objects Sculpt --budget 3000 --features feats.json` or `--auto-features front_shaded.png --dims dims.json`.
- Self-check: loops per feature, zone poles, p95 distance, symmetry; `--preview` wire sheet.

## shape_scan.py (any surface, any part)
- `scan --object X --out j.json --map m.png [--pins p.png --out-md s.md]`: principal curvatures at
  5/15/40 mm, shape index, creases and blobs with region, folds (`fold=True`), numbered pins with
  vertex ids (select them to fix). `diff a.json b.json` lists new/missing/changed features.
- Body-map regions are humanoid; other assets: `--bodymap off` (features keep a bbox location).
- ~48 s for a full body. Thin parts (fingers, ears) can read as folds.

## template_fit.py (humanoid only)
- Fits a base body (`--template`, or `$STUDIO_HUMAN_TEMPLATE`) onto a standing T/A-pose humanoid:
  proportions reported APART from shape; per-region signed mm (+ = target out), hotspots with
  "pull in/out by X mm", heat-map PNG.
- `blender -b --factory-startup -P <scripts>/template_fit.py -- fit --target-blend t.blend --out D [--template base.blend]`
  (opens files: headless only). Live: `run(template_arrays=(V,F), target_arrays=(V,F))`.
- ~20 s for 40k points. Not for bent/raised limbs, quadrupeds, props.

## shape_card.py (humanoid torso only)
- Numeric torso card (bust/glute projection, apex radius, rim concavity, profiles, polar sections):
  `extract`, `compare a b --png`, `fit` a region to target projections, `scale-target`.
- Numbers come from a sourced atlas (creature-designer body-shape refs), never invented.
- Case notes for humanoid robots: blender-mcp-artist references/case-humanoid-robot.md.

## defect_doctor.py / taste_log.py (pure Python)
- `python <scripts>/defect_doctor.py diagnose --scan a.json [--diff --pose --qa --template --taste] --out r.md [--json]`
  → ranked defects: what / where (pin, region, verts) / severity / generator fix recipe.
- Rules are data (`defect_rules.json`); output is English, translate for the human yourself.
- `taste_log.py add --verdict "<words>" --decision accepted|rejected --asset A --tags t` logs human
  verdicts in `.team/taste/owner_taste.jsonl`; `thresholds` feeds diagnose.
- Loop: scan / pose / qa / template → diagnose → fix the top items IN THE GENERATOR → re-run.

## shell_cut.py (clean cut of a dense closed skin)
- `shell_cut(V, F, Cylinder(p, axis, R) | Plane | Sphere | Field(fn), clearance=0.001, band=None)`:
  exact iso split, rim resampled (2 mm) and faired on the surface, quad strip, cap ON the surface.
- `run(npz=..., surface="plane:px,py,pz,nx,ny,nz", out=parts.blend)` writes ONLY the `SC_*` parts
  to a new file (live-safe); CLI `--blend` opens a file, so the CLI is headless only.
- Limits: cap must be a disc on the cut surface; near-tangent skin gives long thin rims.
- Owner of the split: the dispatch picks Tripo segmentation (paid) or shell_cut (free, default when
  the Blender gate needs clean rims).

## pose_check.py (headless; animator owns, artist runs before hand-off)
- Rigid: parts + ranges JSON, FK about joint axes → penetration mm, open gaps, void, overshoot.
- Skinned: armature + stress poses or `--ranges auto` → stretch/squash, volume loss, self-intersection.
- `--sheet out.png --md out.md --worst N`; per-pose PASS/FAIL. Sweep links (driven parts) too (G-447).

## Tests
In Blender: `test_sculpt_brush.py`, `test_face_features.py`, `test_loop_retopo.py`, `test_shape_scan.py`,
`test_template_fit.py`, `test_shape_card.py`, `test_shell_cut.py`, `test_pose_check.py`;
host: `python -m pytest tests/test_defect_doctor.py tests/test_taste_log.py`.

## Sources
- In-house measurements on tests/art_bench and tests/blender synthetic bodies, 2026-12.
- Pack lessons G-429, G-442, G-447 (`lessons/blender-mcp-artist.md`)
