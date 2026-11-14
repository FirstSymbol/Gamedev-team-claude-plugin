# Iteration pitfalls: technique ceilings, regressions, reading traps, AI-generated meshes
Read when: starting or resuming a creature/organic asset iteration, using an image-to-3D or
text-to-3D mesh, or after two review rounds without visible progress.
Distilled from two production creatures (2026-11): one cloth-like floating figure, one fungal mass.

## Technique ceiling (case: faceted cloth figure)
- 5 rounds of face edits on lofts + flat panels; review verdict "craft = block-out": glow tied to
  coarse faces (stepped, 3 cm bands), two paired chest glows + a jagged glowing band read as a
  jack-o'-lantern face at 3/4 view and gameplay distance.
- Fix that worked: switch body/hood/shoulders to SDF smooth-union + Surface Nets, sleeves/train as thick
  sheets, analytic normal/AO, exactly the number of glow regions the brief allows, no paired bright
  spots, no jagged glow edges; keep proportions and readability gates unchanged.
- Rule: if the form does not get more organic after 2 rounds, change technique, not faces.

## Shared-library regression (case: fungal mass, iteration 20)
- After 14 good SDF iterations, one commit changed the albedo, the silhouette (cap/stalk became a
  hunched, limbed torso) and the glow beads at once; the Unity review came back REWORK:
  1. Pale pink/beige albedo + wet specular → flesh / human-remains reading (compliance risk). Target
     from the brief: earthy hues, low saturation (e.g. <= 0.25), no pink/red, low smoothness, mottling.
  2. Silhouette drift: the shared-library diff touched only bake arrays; the asset script and a
     creature helper changed geometry. Bisect by rendering the previous and current generators side by
     side (black fill, gameplay distance, 4 sides) before blaming a file.
  3. Glow beads as low-poly gems → visible facets at 3 m. Fix: subdivided icospheres with smooth
     normals, or smaller beads with 12-16 facets and Fresnel-softened emission.
  4. Glow area passed but peak value fell (0.84 → 0.71): gate on peak value too, recheck after albedo.
- Engine truths: Unity-rendered glow % differed from the Blender metric (5.5 % vs 8-10 %; a mask imported
  as sRGB was the cause). A mesh with a Basis-only shape key imports as SkinnedMeshRenderer.

## Interrupted work
- A session that hits its usage limit leaves half-done edits; salvage them as a WIP commit marked
  "unreviewed". Before reuse: `git show --stat <hash>`, test-merge with main (G-102), run headless with
  `--no-export --render`, compare against the last accepted renders, keep/drop per file (G-005).

## AI-generated meshes (image-to-3D, text-to-3D)
- Raw generated meshes are non-manifold: Decimate Collapse stalls (~45 %) and Voxel Remesh shatters thin
  cloth. Reach a preview budget with numpy vertex clustering (bisect the cell size) and check IoU vs
  reference silhouettes per view before and after.
- Generated ground slabs read as puddles: before texturing, measure flat up-facing area near z=0 outside
  the core and sink or trim it.
- Warping a generated mesh to reference silhouettes: warp per row only along axes without detached
  limbs (usually depth); per-row X extents drag the body after the sleeves.
- When a cleanup rule barely moves the count after 2 tries, inspect the remaining faces' labels and
  adjacency; report the residue instead of stacking heuristics.
- Vendor diffusion pipelines: grep for hard-coded `cuda` and expected weight file names before enabling
  CPU offload; custom pipelines often break offload. Pass array copies to consumers that edit in place
  (`torch.from_numpy` shares memory); never reuse the arrays afterwards.
- Generated assets are PLACEHOLDER until an art-director brief accepts them (G-105); paid generation
  needs the human's go each time.

## Generic rules distilled
- Read the asset at gameplay distance in black fill first, colour second, detail last.
- Shared-library edits need a regression render of every asset using them.
- Organic horror: avoid skin hues and wet clear-coat; avoid paired symmetric glows (faces); avoid
  unintended human/body shapes; run the compliance-sensitive list from the brief.
- Acceptance numbers come from the checker's scripts and Unity renders (G-126).

## Sources
- https://iquilezles.org/articles/smin/ (smooth-min blending used in the fix)
- https://huggingface.co/docs/diffusers/optimization/memory (CPU offload behaviour; verify for the pipeline used)
- https://pytorch.org/docs/stable/generated/torch.from_numpy.html (shared memory with the numpy array)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/remesh.html (voxel remesh limits)
- Pack lessons G-005, G-102, G-105, G-126 (`lessons/`); harvested project lessons and reviews (2026-11)
