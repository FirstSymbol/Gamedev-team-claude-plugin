# Art bench

A numeric benchmark for the studio `blender-mcp-artist` agent: given only reference views of an
object, how close does the produced mesh get to a hidden reference mesh? Use it to score playbook
changes across plugin versions. (`claude plugin eval` has no script graders, hence this standalone harness.)

## What it measures

Each case has a hidden reference mesh built deterministically by script (`make_refs.py`). The agent
sees only orthographic silhouette + shaded PNGs (front/side/top, 768 px, known scale) and a 3/4
shaded view, plus `dims.json` (bbox) and `brief.md`. It must save `out/candidate.blend` (object
`Candidate`) in headless Blender (no MCP, never the owner's live Blender).

Cases (increasing difficulty): `vase` (lathe), `crate` (bevelled hard-surface, planks, posts,
handles), `mushroom` (organic cap with gills + curved stem), `suzanne` (organic head; Blender's
monkey is the reference, calling the primitive disqualifies the run).

Grading (`grade.py`, headless Blender, no rendering, deterministic):

| component | how | weight |
|---|---|---|
| silhouette IoU | orthographic ray-cast grids 256x256, front/side/top, shared frame; score = mean(IoU^3) | 0.35 |
| chamfer | symmetric mean nearest-surface distance on 20k area-weighted samples / reference bbox diagonal; score = exp(-d / 0.010) | 0.45 |
| bbox size | mean relative size error per axis; score = max(0, 1 - 5*err) | 0.20 |

`total = (weighted sum) * topology_mult * budget_mult`, clamped to 0..1.
- topology_mult = `1 - min(0.3, 10 * excess_nonmanifold_edges/edges)` (excess over the reference's own count), x0.9 if loose shells exceed the case's `allowed_loose_parts`.
- budget_mult = `max(0.5, budget / tris)` when tris exceed `tri_budget`, else 1.
- NaN vertices, no mesh, or unreadable file -> 0. A forbidden pattern in the transcript -> 0 (raw score kept as `raw_total`).

The candidate is not aligned to the reference: wrong placement/orientation/scale lowers the score on purpose.

## Case `bake` (5th case, own grader: `"grader": "bake"` in case.json)

Different task: the agent gets a GIVEN low-poly (`inputs/low.blend`, object `Low`: 1.0 x 0.1 x 1.0 m sci-fi
wall panel, 4 mm chamfer, 44 tris, UV-unwrapped, one island per face) plus a front shaded view, a heightmap,
two side profiles (x = 0 and through the bolts), two oblique close-ups and a detail table in mm
(`dims.json`, `cases/bake/brief.md`). It must build a high-poly detail version itself and bake a
tangent-space normal map onto Low. Deliverables: `out/high.blend` (object `High`, <= 2M tris),
`out/normal.png` (2048 px, OpenGL Y+, MikkTSpace on Low's UVs), `out/preview.png`; max_turns 60.
The hidden reference high has: 10 mm border chamfer, two tapered grooves (5 mm deep, 12 mm wide), 4 hex
bolts (+8 mm), a raised hex emblem (+6 mm), a 3x9 vent slot grid (5 mm deep); all relief walls are tapered
(2.5-3 mm run) so they are visible to a normal map. Files: `bake_lib.py` (spec + builders), `make_refs_bake.py`
(refs + inputs, `blender -b --factory-startup --python make_refs_bake.py`), `grade_bake.py`, `selftest_bake.py`.
`run_bench.py` dispatches on `"grader": "bake"` (own handoff text from case.json `"handoff"`, deliverables
`out/high.blend` + `out/normal.png`, summary note shows the mean angular error).

Grading (`grade_bake.py <- blender -b --python grade_bake.py -- --normal n.png [--high h.blend]`): points on Low
(all faces except the back; area weighted, snapped to texel centres, 300k candidate pool). The agent's map is decoded
at each point's UV with Low's own `calc_tangents()` basis (T, B = sign * N x T, N; OpenGL: green = +Y) and
transformed to world; the reference normal is the normal of the hidden high at the first hit of a ray from
3 cm above Low along -N. Evaluation set = 10k flat samples (reference ~ Low's normal) + 10k "detail" samples
(reference differs by > 4 deg), the detail ones stratified over 4 cm cells so every feature counts equally; flat
and detail halves weigh 0.5 each (otherwise a flat map would score ~0.8 because the panel is mostly flat).

| part | how |
|---|---|
| mean_err | weighted mean angular error; `exp(-mean / 8 deg)`, weight 0.6 |
| pct>15 | weighted share of samples off by more than 15 deg; `1 - share`, weight 0.2 |
| seam | `0.5*exp(-excess/15 deg) + 0.5*padding_valid`: excess = mean error within 3 texels of an island border minus interior mean; padding = share of texels 2 px outside the border that hold a unit vector with blue > 0.2 (margin/bleed present), weight 0.2 |

`total = (0.6*mean + 0.2*pct + 0.2*seam) * validity * high_mult`, clamped 0..1.
- validity = size_mult (1 for 2048 x 2048, 0.85 other square, 0.7 non-square) x min(1, share(blue > 0.5)/0.9) x 0.85 if the median vector-length deviation > 0.1 (x0.9 for a non 8/16-bit file). NaN or missing map -> 0.
- high_mult = 0.9 + 0.1 * high_score, high_score = 0.5 * bbox score (like the other cases) + 0.5 * `exp(-chamfer_norm/0.003)` of the agent's `High` vs the hidden high; no/unreadable High -> 0.9; x0.8 if over 2M tris.
- p90 error, mean error if green were flipped (`directx_green_suspected`), per-set means and map info go into `score.json` (`components`, `scores`, `multipliers`, `total`).
- The agent's map is evaluated at texel centres, so antialiasing/sampling differences of the baker only matter at relief edges; the grader never looks at the agent's High geometry beyond the light check above.

Selftest: `blender -b --factory-startup --python-exit-code 1 --python selftest_bake.py -- --size 2048` (~30 s, Cycles CPU, 8 samples,
cage extrusion 15 mm, max ray distance 40 mm, extend margin). Current numbers (2048): (a) Cycles bake of the reference high = 0.980 (mean 0.27 deg);
(b) flat map = 0.237; (c) high without emblem = 0.839 (mean 2.4 deg); (d) green channel inverted (DirectX) = 0.257.
At `--size 1024` (a) is 0.833 only because of the 0.85 size multiplier.
NOTE: `make_refs.py` / `selftest.py` / `artbench_lib.case_names()` know nothing about `bake`; run them with explicit
`--cases vase crate mushroom suzanne`.

## Case `retopo` (6th case, own grader: `"grader": "retopo"` in case.json)

Task: retopologise a GIVEN dense sculpt of a stylised head into a rig-ready quad mesh (what a character artist does).
Input (`out/inputs/retopo/`): `sculpt.blend` (object `Sculpt`, ~213k irregular triangles, closed single shell), front /
side / 3/4 / face-closeup shaded PNGs, `dims.json`. Deliverables: `out/retopo.blend` (object `Retopo`, modifiers applied) +
`out/preview.png`; max_turns 70. Generator `make_refs_retopo.py` (+ `retopo_lib.py`): Blender's monkey -> Catmull-Clark x2 ->
voxel remesh 1.2 mm (the first spec said ~4 mm, but 4 mm gives only ~30k tris on a 0.27 m head; 1.2 mm gives 213k) ->
deterministic X-symmetric noise + "dabs" (brow, cheeks, forehead wrinkles, nasolabial folds, lip pad) along the normal ->
tangential jitter -> triangulate. The agent never gets the primitive; the transcript must not contain `monkey_add` (forbidden
pattern), and the grader rejects topology equal to the primitive (507 verts / 500 faces) or no new topology (same vertex+face
count as the sculpt, or > 0.9 x its faces). Hidden data: `out/refs/retopo_ref.json` (eye centres = centre vertex of each
eye fan, eye loop band 6-45 mm radius, eye pole annulus 9-30 mm; mouth = the small chin slit, centre z = 16.7 mm, ellipse
11.5 x 6 mm, loop band rho 0.4-2.6, pole annulus rho 0.6-2.0).

Decisions: the head must be ONE closed shell (the sculpt has no holes; eyes and mouth are surfaces, no openings); budget =
3000 faces of any kind; symmetric across X = 0.

Grading (`grade_retopo.py <- blender -b --python grade_retopo.py -- --candidate f.blend [--out s.json] [--allow-primitive]`,
~5 s): `total = sum(w_i * s_i) * budget_mult * quad_topology_mult`, clamped 0..1 (details in the module docstring).

| component | how | weight |
|---|---|---|
| loops | per feature (eye L, eye R, mouth) `min(n_loops, 2) / 2`; a loop = closed edge loop by Blender's rule (straight through valence-4 vertices with 4 quad faces) winding exactly once around the feature centre in the front projection (x, z), on the front half, inside the radius band; loops within half an edge length of each other count once | 0.25 |
| fidelity | p95 of two-sided surface distance (20k samples each way) / sculpt bbox diagonal: 1 up to 0.25 %, linear to 0 at 2 % (AC limit 0.5 % = 0.86) | 0.20 |
| quads | quad share, 0 at <= 50 %, 1 at >= 95 % | 0.12 |
| poles | 0.6 * exp(-n/8), n = poles beyond 2 per feature inside the eye/mouth annuli; + 0.4 * global pole share term (1 at <= 5 %, 0 at >= 30 %) | 0.10 |
| regularity | quads: 0.5 exp(-p90 corner deviation / 30 deg) + 0.5 exp(-(p90 aspect - 1) / 1.5), x quad share | 0.10 |
| manifold | exp(-40 * open-edge share) / (1 + 0.15 * extra shells); boundary or non-manifold edges count as open | 0.10 |
| symmetry | share of vertices whose X-mirror has a vertex within 0.35 median edge length | 0.08 |
| normals | 0.6 * faces pointing like the nearest sculpt surface + 0.4 * (1 - 20 * inconsistent-winding edge share) | 0.05 |

Multipliers: budget `max(0.5, 3000 / faces)` above 3000 faces; `quad_topology = 0.5 + 0.5 * clip(quad_share / 0.9)`. `score.json`
has `total`, `components` (all raw metrics: quads/tris/ngons, p95 %, poles by valence and per zone, `loops_per_feature` + radii,
corner deviation, aspect, symmetry, winding), `scores`, `multipliers`, `weights`, `flags`.

Selftest: `blender -b --factory-startup --python-exit-code 1 --python selftest_retopo.py` (~17 s, files in `out/selftest_retopo/`):
(a) sculpt decimated to 3000 tris = **0.203** (no quads, no loops); (b) QuadriFlow via `auto_retopo.py` at 3000 faces =
**0.664** (2855 quads, 0 loops, p95 0.19 %, poles few but random, symmetry 0.40, regularity 0.62); (c) the monkey primitive's
topology (rims welded shut, 1 Catmull-Clark level, 2002 quads) shrinkwrapped onto the sculpt = **0.839** (loops 5/5/2, p95 0.26 %,
symmetry 1.00, but 144 poles, 40 of them excess in the zones: poles 0.37, regularity 0.27, 3 shells: manifold 0.77). Also checks
that the bare primitive and a copy of the sculpt score 0 with a rejection error.
FINDING: `auto_retopo.py --method quadriflow` fails on this head-sized mesh in Blender 5.2.5 (QuadriFlow returns CANCELLED with
"needs to be manifold and ... consistent" although bmesh says the voxel mesh is fine); scaling the mesh x10 first (or smoothing it)
works. The selftest (b) uses the x10 workaround.

## Case `suzanne_game` (7th case, own grader: `"grader": "suzanne_game"` in case.json)

Task: the hero-organic game pipeline on the Suzanne inputs (same views/dims as `suzanne`; `run_bench.py` copies `out/inputs/suzanne`
to `out/inputs/suzanne_game`): a KEPT high sculpt -> `loop_retopo.py` low within budget -> tangent-space normal map baked from the sculpt.
Motivation: in the `suzanne` runs the agent decimated its sculpt to 6000 tris and the face relief crumbled (lesson G-427).
Deliverables: `out/high.blend` (`High`, any density), `out/candidate.blend` (`Candidate`, <= 6000 tris, quads >= 90 %, UV, X-symmetric,
loops around eyes + mouth), `out/normal.png` (2048, OpenGL), `out/preview.png`; max_turns 90. Forbidden patterns as `suzanne` plus the graders.

Grading (`grade_suzanne_game.py <- blender -b --python grade_suzanne_game.py -- --candidate c.blend [--high h.blend] [--normal n.png]`,
~25 s; no `--normal` = judged with a flat map). `total = (0.25 geometry + 0.25 topology + 0.30 normal_map + 0.20 relief) * map_validity * high_mult * directx_mult`:

| part | how |
|---|---|
| geometry 0.25 | `grade.py`'s `grade_geo` (IoU/chamfer/bbox x non-manifold x budget 6000 tris) of `Candidate` vs the hidden Suzanne |
| topology 0.25 | 0.40 loops (>= 2 closed loops around eye L / eye R / mouth, zones of the hidden reference via `retopo_lib.monkey_zones`, reusing `grade_retopo` loop detection) + 0.25 quad share of faces (0 at 50 %, 1 at 90 %) + 0.15 poles (excess in the eye/mouth annuli, global share) + 0.10 X symmetry + 0.10 UV (non-degenerate, inside 0..1, area sum <= 2 = no overlap) |
| normal_map 0.30 | Candidate + `normal.png` decoded with Candidate's MikkTSpace tangents (as `grade_bake`) at 16k texel centres vs the hidden Suzanne's smooth normal at the closest point (only points within 4 mm and on the same side count; `valid_share`/0.9 multiplies); flat half / detail half (low normal off by > 4 deg) weigh 50/50; `0.6 exp(-mean/6 deg) + 0.4 (1 - share > 15 deg)` |
| relief 0.20 | front + 3/4 ray-cast Lambert renders of Candidate WITH the decoded map vs the input shaded PNGs (`ref_compare._shade_metrics` structure correlation), divided by the hidden reference rendered the same way (calibration like `shade_regrade.py`); mean of the two views |

map_validity = size (2048 x 2048 = 1, other square 0.85, non-square 0.7) x min(1, blue>0.5 share/0.9) x 0.85 if median |len-1| > 0.1 x 0.9 for non-8/16-bit;
high_mult = 0.9 + 0.1 x geometry score of `High` vs the hidden ref, x 0.8 if `High` is missing or has < 3x Candidate's tris;
directx_mult = 0.85 when flipping green lowers the mean error by > 10 % (`directx_green_suspected`). `score.json`: `components` (geometry, topology, normal_map, relief per view, map, high),
`scores`, `topology_scores`, `multipliers`, `weights`, `flags`.

Selftest: `blender -b --factory-startup --python-exit-code 1 --python selftest_suzanne_game.py` (~45 s, files in `out/selftest_suzanne_game/`;
"good sculpt" = hidden Suzanne, Catmull-Clark x2 + 0.15/0.08 mm symmetric noise, 63k tris). Current numbers: (a) sculpt decimated to 5800 tris, no map = **0.654**
(quads 7 %, no loops; but normal 4.2 deg / relief 0.99 because this sculpt is smooth); (b) `loop_retopo` low (2807 quads, loops 3/3/3, 0 zone poles, UV smart project), no map = **0.786**
(map-less normals 7.6 deg, relief 0.85); (c) (b) + Cycles bake High -> Candidate (cage 2 x measured gap 3.8 mm) = **0.889** (mean 2.8 deg, 1.6 % > 15 deg, relief 0.98);
(d) (c) with green inverted = **0.665** (mean 8.4 deg, directx flag). Findings: QuadriFlow fails on head-sized meshes (voxel < ~8 mm at scale 1), so the selftest scales the sculpt x3 and back (voxel 4 mm worked for the selftest sculpt only; it is NOT known-good in general: on the Suzanne High 4 mm failed and 6 mm worked, so sweep the voxel over 4-8 mm, each try as its own `timeout 900` process);
x10 breaks the feature carve in `loop_retopo`. `smart_project` must be called with the object active/selected, not via `temp_override` (silently no UVs -> unit-square UVs -> a smeared map; the grader's UV area check catches it).
Limits: seams/padding are not graded; the reference is a ~4k-tri monkey, so relief beyond it is neither rewarded nor penalised; the agent's self-check report is not graded.

## Running

Blender is taken from `--blender`, else env `BLENDER_EXE`, else `blender` on PATH.

```
export BLENDER_EXE=/path/to/blender
blender -b --factory-startup --python tests/art_bench/make_refs.py        # refs + agent inputs -> out/
blender -b --factory-startup --python-exit-code 1 --python tests/art_bench/selftest.py   # grader sanity
python tests/art_bench/run_bench.py --dry-run --cases vase               # prepare workdirs, print commands
python tests/art_bench/run_bench.py --cases vase crate --runs 3           # REAL runs
```

`run_bench.py` options: `--cases`, `--runs`, `--plugin-dir`, `--blender`, `--model` (default sonnet),
`--max-budget-usd` (per run, default 3), `--timeout`, `--keep-workdirs`, `--dry-run`. It builds refs
automatically if `out/` is missing. Each run uses a fresh temp workdir (outside the repo) with inputs
and brief only, and runs `claude -p ... --strict-mcp-config --no-session-persistence --max-turns <case>`
with tools Bash/Read/Write/Edit/Glob/Grep/Skill. Output: `results/<timestamp>/<case>-<run>.json`
(+ score, transcript, candidate.blend, preview.png) and `summary.md`. `out/`, `results/`, `work/` are git-ignored.

Selftest (must pass before trusting scores): reference vs itself >= 0.98; reference vs its bbox cube
and vs a bbox-fitted ellipsoid < 0.6. Current numbers: ref 1.000 for all; cube 0.54/0.28/0.27/0.35,
ellipsoid 0.40/0.35/0.31/0.48 (crate/mushroom/suzanne/vase).

## Cost warning

Every real run is a full agent session (up to 30-50 turns, Sonnet, with Blender calls) and can cost
about $0.5-3. A full sweep of 4 cases x 3 runs is 12 sessions. Use `--max-budget-usd` and start with
`--cases vase --runs 1`. The orchestrator/owner should launch real runs, not CI.

## Comparing plugin versions (A/B)

Run each variant with the same cases and `--runs` (>= 3: agent output is noisy), pointing at
different plugin checkouts:

```
git worktree add ../studio-old v1.14.0
python tests/art_bench/run_bench.py --plugin-dir ../studio-old/plugins/studio --runs 3
python tests/art_bench/run_bench.py --runs 3                      # current working tree
```

Compare the per-case mean totals in the two `summary.md` files. Treat differences smaller than the
run-to-run spread as noise.

## Turning failures into lessons

Read low-scoring `results/*/<case>-<run>.json` (components show which axis failed: IoU, chamfer,
bbox, topology, budget, turns/cost) and the saved `candidate.blend`/`preview.png`/transcript. Record each
recurring mistake with `plugins/studio/skills/team-protocol/scripts/lessons.py`, then let the
`studio:team-coach` skill promote them into the `blender-mcp-artist` playbook. Re-run the bench on the
changed plugin and compare as above. A forbidden-pattern hit means the agent cheated or peeked: fix
the prompt/playbook, do not just discard the run.

## Limits

- Chamfer/IoU reward shape match, not topology quality, UVs or edge flow; budget/manifold only act as multipliers.
- Silhouette uses three axis views; concavities (gills, handle openings) are measured by chamfer only.
- Forbidden-pattern scan covers tool-call inputs, not tool output; the agent runs on the same machine, so
  hiding the refs relies on temp workdirs plus the scan.
- The Suzanne reference has 84 non-manifold edges of its own (not penalised).
