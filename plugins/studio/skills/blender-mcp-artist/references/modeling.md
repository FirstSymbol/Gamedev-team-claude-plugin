# Modeling for games: technique, topology, LOD, budgets
Read when: starting or restructuring an asset, or when two review rounds did not improve the form.

## Pick the technique by form
| Form | Technique | Library building blocks |
|---|---|---|
| Architecture, kit modules, props with flat faces | box/extrude builders, axis-aligned, sockets/markers, UCX boxes; bevel + weighted normals (hard-surface.md) | kit/module/geometry helpers |
| Organic masses, fungus, cloth bodies, creatures | analytic SDF primitives + polynomial smooth-min → voxel grid → naive Surface Nets → cleanup → decimate | sdf/creature/growth helpers |
| Thin cloth, flaps, sleeves | closed "thick sheet" (>= ~3.4 cm thick, 2 fold harmonics, noisy edge) | sdf helpers |
| Roots, hyphae, cables, rods | curve path + tube sweep (too thin for voxels) | growth/tube helpers |
| Concept-matching hero shapes | image-to-3D generation as a base, then cleanup (iteration-pitfalls.md) | only with the human's go (paid) |
Build it the way a modeller would, not from vertex formulas:
- Box/hard-surface parts, panels, bolts, handles, holes → `polymodel.py` chains (select by normal/
  region/loop → inset → extrude → bevel → bridge / loop cut), recipes in `studio:blender-mcp`
  references/editmode-cookbook.md.
- Lathe, shells, arrays/chains, boolean cuts, rocks, retopo, multires, bends, scatter → modifier/GN
  stacks from references/modifier-cookbook.md (each snippet tested on the installed Blender).
- Organic masses → SDF below (all parts present: features are not created later), then
  `silhouette_fit.py` to pull proportions to the ortho refs (rims move, interior detail rides along), then, if the refs have
  shaded views, `shade_refine.py` for the relief (sockets, brow, nose, mouth: shape-from-shading, see face-sculpt-recipes 5b),
  then relief the silhouettes cannot show (sockets, rims, brow, nose, mouth, ear cups) with
  `face_features.py --auto` (recipes: `studio:blender-mcp` references/face-sculpt-recipes.md) or
  `sculpt_brush.py` strokes, checked with `ref_compare.py --shaded` incl. the 3/4 view. Unsure of a modifier/node/op
  name → run `api_index.py`; never recall 4.x names.
Production evidence: faceted lofts for organic cloth hit a ceiling (5 review rounds, still "block-out");
the SDF approach produced continuous organic forms. Switch technique at round 2, not after 5.

## SDF pipeline numbers that worked (one production creature, 14 iterations)
- smooth-min `k` 0.04-0.07 for plates/cords; up to 0.2 only for big masses; large k = "pudding".
- Voxel 0.04 m body, 0.02 m small nodes, 0.006 m tiny minions; features < 1.5 voxels go non-manifold.
- Cleanup: 2 Laplacian iterations + 2 Newton steps to the iso-surface; fix manifold (drop faces on
  edges with > 2 faces, islands < 24 faces, negative-volume cavities); close pin-holes by shortest
  boundary cycles fanned around a surface-projected centre (open edges 620 → 0); then decimate
  (collapse) to budget; prune tiny triangle islands after. Log open edges per stage.
- Floor contact: clipping `max(d, -z)` leaves a ring of holes; sink-and-flatten works for small parts only.
- Asymmetry: move mass-carrying primitives (centre of mass), never cut with clip walls.
- Reading traps: centred column + ball = finger/pot; radial symmetric tiers = pagoda; paired bright
  patches on a chest = face.
- Smooth-min reference: Inigo Quilez (polynomial smin); Surface Nets on GPU/CPU: arXiv 2204.06396.

## Sculpt route (agents: procedural ops, not brushes)
- Sculpt Mode operators (incl. `mesh_filter`) crash Blender in background mode: never enter Sculpt
  Mode headless. Use `sculpt_ops.py --ops remesh=0.02 symmetrize=+X multires=3 inflate=0.002
  detail=0.01,0.05 smooth=3 apply` (`studio:blender-mcp` scripts) + SDF/GN, then `look`.
- Brush work: default is `sculpt_brush.py` (numpy brushes along stroke paths: draw/clay/crease/inflate/
  pinch/smooth/flatten/grab, `--symmetry X`, `--mask-group`; deterministic, headless-safe, on a dense
  mesh; spec in blender-mcp `references/scripts.md`). `sculpt.brush_stroke` stays fragile (needs a 3D
  View override): do not use it; hand real brushwork to the human.
- Voxel remesh 0.02 m for a 2 m figure while big forms change; a 2 m figure at 0.005 is already
  millions of polys. Remesh destroys UVs, vertex groups and multires: before UV/rig only.
- `symmetrize` mirrors across the object's LOCAL axis: centre the origin on the symmetry plane first.
- Multires on a clean quad base only; never edit base topology after subdividing.
  `multires_rebuild_subdiv` recovers levels from a dense subdivided import; `multires_reshape` moves
  detail onto a same-topology retopo.
- Form order: primary masses must read at ~5 % of screen before secondary (muscle groups, folds) or
  tertiary (pores, scratches → normal maps). Check proportions orthographic vs a 1.75 m human
  (realistic 7.5 heads, stylized 5-7, chibi 2-4; head ≈ 0.22 m).
- Sculpt judgement (Thelen, Naydenov, Zarins, Kaspar via scenario-labs): planes are stated (cut by a
  given plane/point+normal), not found with flatten dabs (dabs follow the brush ball → facets); if
  re-cutting planes does not fix a look, the mass or proportion is wrong: rebuild it first. Stay low
  resolution as long as possible, symmetrize after every remesh, indicate small landmarks (nostrils,
  brows, eyes) early: they expose width errors. Stylize by consistent exaggeration. Expression and
  asymmetry live on shape keys; the basis stays neutral and symmetric. Concept heads need their cues
  (hair, costume) or read as bald mannequins. A remesh can leave a mask that blocks every brush:
  clear masks after remesh. Expression tests: a mouth-corner move of 1-2 mm is invisible; ~1/8 of
  mouth width reads.
- Bake source: >= ~1 high face per target texel over the region (2k map on a 1 m prop ≈ 2-4 M faces);
  Decimate collapse 0.2-0.4 on the high before baking keeps normals and cuts memory; chamfer high
  edges 0.5-2 mm so normals capture them.

## Hero organic for games (sculpt kept -> loop retopo -> normal bake)
Never decimate the sculpt to the budget: relief (sockets, rims, brow, lips) crumbles into facets (G-427). Order:
1. Sculpt the high (any density, `High`), check front + 3/4 shaded vs the refs (`ref_compare.py --shaded`); save it, keep it.
2. Low: `loop_retopo.py --objects High --budget <tris/2> --features ... --name Candidate` (eyes, mouth; `ac_pass` true: >= 2
   loops per feature, 0 poles in the zones, quads >= 90 %, X symmetric). If QuadriFlow fails on a head-sized mesh try
   `--voxel 0.004` after scaling the High x3 (or x10) and scale back; the voxel must stay below the thinnest part (ears).
3. UV the low (smart project / seams, margin >= 8 px at 2k), then measure the High-low gap (max nearest distance, Candidate -> High).
4. Bake tangent-space normals High -> Low: `bake_maps.py --maps normal --res 2048 --margin-px 16 --extrusion <2 x gap>`,
   max ray distance ~2 x extrusion, OpenGL (green +Y). Check the map is not flat (std of rgb > 0.02) and not a smear.
5. Self-check: decode the map with the low's tangents vs the High normals at sample points; report mean deg (target < 5)
   and % > 15 deg; look at the front/3-4 render WITH the map. Deliver low + `normal.png` (+ the kept High).
AC: silhouette IoU per view at the reference-to-model.md §Gates value; relief visible in the shaded front/3-4; low <= budget, quads >= 90 %, UV unwrapped.

## Topology for games
- Export mesh: tris/quads only (no n-gons > 4), manifold where closed, outward normals, applied
  transforms (scale 1, rotation 0), no unapplied modifiers unless the preset applies them.
- Deforming parts (from the design spec): 2-3 edge loops around each bending joint, following the bend
  axis. Decimation keeps silhouette, not loops: for rigged organic meshes use voxel remesh + targeted
  loop cuts or a retopo proxy, then bake detail.
- Hard edges = UV seams (same split in both). With `mesh_smooth_type="OFF"` normals export as-is, so
  set custom/weighted normals in Blender before export.
- Silhouette carries readability; interior detail goes to normal/AO maps, not geometry.
- Reproducibility: sort bmesh elements by geometry before export (G-128).

## LOD
- Names `<mesh>_LOD0/1/2` (Unity builds a LOD Group from them). Defaults: LOD1 <= 45 % of LOD0,
  LOD2 <= 20 %; small kit pieces under ~8k tris often need no LOD (technical-artist decides; Unity 6.2+
  Mesh LOD can auto-generate).
- LODs share UV0 and textures: decimate copies of LOD0 after UV; check UV stretch did not jump.
- Rigged meshes: every LOD keeps the same vertex groups/armature; decimate before skinning or transfer
  weights after (Data Transfer: nearest face interpolated).
- Validate LOD bounds unchanged; `look` at each LOD at its switch distance.

## Budgets (numbers come from technical-artist's tech-art-budget.md and the brief)
- Example ranges seen in a PC/console first-person project: corridor <= 1500 tris per 4 m cell;
  rooms <= 1200 per cell; halls <= 1000 per cell; <= 2 material slots per kit module; hero creature
  LOD0 <= 12k tris. Treat as defaults to question, never as the budget.
- Texel density: environment ~512 px/m (2048² covers 4 m); close props up to ~1024 px/m; FPS weapons
  higher by on-screen calc (signed by art-director + technical-artist).
- Over budget → cut in this order: hidden faces, interior loops, small details into the normal map, LOD bias.

## Animation-ready by default and creature pitfalls (owner rule, asked or not)
- Every model (G-436): deform loops at joints, or rigid parts with pivots at joints and overlapping
  joint ends; clean rest pose; named parts + a joint list in the handoff. Rigid multi-part bakes use
  exploded joined copies and copy the closed mesh's normals onto split parts (G-441).
- Creatures from photos (G-440): key knee and foot points explicitly, never IK from free segment
  lengths; key every horn/spike in BOTH lateral and dorsal views (end-on tube = eye disc).
- Big soft volumes (G-442): ONE analytic displacement field (zero slope at the rim, weighted by depth,
  not by vertex normal) or single-dab grab domes; never stacked grabs or draw pads.

## Mech / multi-part machine blockout as data (G-447)
- One design script writes the blockout AND `joints.json` (parts, parent, pivot, axes min/max, actuator
  pairs, show poses); never hand-place pivots. Build `.R` from `.L` by script, record the mirror delta.
- Collision sweep before approval: FK each joint through its range (+ show poses) and run a BVH overlap
  test per part pair; report `0 of N poses collide`. Fix by moving pivots or limits in the script.
- Later phases (detail, materials, rig) keep part names and pivots; rebuild from scripts, no hand edits.

## MakeHuman / MPFB targets (G-449)
- Before sculpting or analytic-field shaping an organic body, inspect the installed base-mesh add-on
  zip (MPFB/MakeHuman) for morph targets that already give the form; drive them by script (set, then
  apply), log the values, check against the proportion table before retopo or rigging.
- Relax over a sculpted dome: never pin a pole vertex in the relax weight (G-448).

## Sources
- https://iquilezles.org/articles/smin/ (polynomial smooth minimum)
- https://arxiv.org/abs/2204.06396 (Surface Nets meshing)
- https://arxiv.org/abs/2306.09310 (Infinigen: procedural natural assets)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/decimate.html
- https://docs.blender.org/manual/en/latest/modeling/modifiers/edit/data_transfer.html
- https://docs.unity3d.com/Manual/LevelOfDetail.html (LOD Group naming; verify Mesh LOD page for 6.2+)
- https://github.com/EL4CTEO/blender-skills (MIT; sculpt_ops.py, headless sculpt limits, proportions, bake-source density)
- https://docs.blender.org/manual/en/latest/sculpt_paint/sculpting/introduction/general.html (sculpt workflow; verify per version)
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-sculpting: plane/mass diagnostics, sculpt mistakes table)
