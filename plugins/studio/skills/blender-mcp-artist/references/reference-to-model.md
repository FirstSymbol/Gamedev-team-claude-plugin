# Reference-to-model loop and gates (use whenever a reference image or spec exists)
Read when: a reference image, sheet or measured spec exists; or you need any IoU/round threshold.

Owner's goal: maximum result in minimum time. One CLI call per step; read the ≤ 60-line report, act on the ranked fixes.
Tool details: `studio:blender-mcp` (scripts-reference-tools).

## Gates (the ONE source of these numbers; other files link here)
| Gate | Value | Notes |
|---|---|---|
| IoU per view, calibrated ortho refs (known scale: blueprints, renders, measured photos) | ≥ 0.95 | below → `silhouette_fit.py`, then re-measure |
| IoU per view, concept sheet / unknown scale / hand-drawn turnaround | 0.85-0.90 | the sheet itself is inconsistent; do not chase 0.95 |
| Shading (`ref_compare --shaded`) | advisory | shows where, never a pass/fail gate |
| verify.py dims / contours | dim_tol_mm 1.0, contour_mm 1.5 (1.0 when grade ≥ 0.9 is the target) | bbox item first |
| Stall | 2 rounds without progress (verify delta) | rethink the plan (profile, part split); no polishing |
| Round cap | 4 build-verify rounds | hand back with the open list; the handoff may set another cap |
| Done | PASS + a fresh checker agrees | maker numbers alone never close it (G-126) |
| Before any handoff | `qa_check.py --profile game` 0 errors | rigs add `rig_check.py` |

1. `ref_measure.py --views ... --known-dim height=H --out D` -> pack + spec with measured mm values (never eyeball sizes).
2. Optional blockout: `ref_project.py hull` (max envelope of the silhouettes, < 15 s; concavities missing).
   Seams/grooves as guides: `ref_project.py lines`.
3. `plan.py init` -> edit -> `plan.py check`: fix every ERR/BLOCK. Each part needs source (view + dim), method, checks.
   Show `plan.py md` as the checkpoint.
4. Thresholds: §Gates.
5. Build from the headless generator (plan_build.py for primitives/lathes); the plan stays the source of numbers.
6. `verify.py --plan --pack --out DIR` once per build (about 5 s; `--reset` on round 1). Open report.md and the PNGs it points to.
7. Apply the top 3 fixes of the ranked list, rebuild, verify again; the report shows the delta vs the previous round.
8. Stop rules: §Gates (done / stall / round cap).
9. Fix the bbox item first when listed: contours are not judged until the bbox matches.
10. Hollow or recessed object (vase, cup, housing), or silhouettes pass but the grade is low -> front/side/top cannot
    recover the interior (vase stalled at 0.795). Ask for a section/bottom view (or a wall/base spec) up front, add it to
    the pack as `section=...`; plan.py measures inner_mm from it (vase 0.987 in 1 round). Do not polish without it.
11. Organic/humanoid: `model_card.py card` names the parts (18 humanoid parts, sections, proportions) — compare its
    proportions with the spec before detailing.
12. shell_cut / pose_check stay separate tools; verify calls pose_check only with `--pose`.
13. Never trust shade alone: it is advisory and listed only when an IoU view already fails.
14. Record rounds, seconds and final score in the return.

## Sources
- In-house measurements on tests/art_bench (crate, vase, mushroom, Suzanne, CC0 body), 2026-12-13; tests in tests/blender.
