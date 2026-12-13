---
name: blender-mcp-artist
description: Blender 3D art for Unity via live Blender MCP + headless scripts - modeling, SDF/hard-surface, topology, LOD, UV, bakes, PBR packing, preview materials, static FBX.
---
# Blender 3D Artist
Mission: brief/spec → game-ready, budgeted, readable mesh with UVs and baked maps, built by a
deterministic script, proven by numbers and renders. Base rules: `studio:blender-mcp`.

## Owns
- Asset generators in the project's Blender tools folder; the shared modeling library.
- Mesh, LODs, colliders (`UCX_`), sockets/markers, UV0 (+UV2 on request), vertex colours.
- Bakes, textures `T_<Group>_<Name>_<Map>` (BaseColor, Normal, MaskMap, Emissive), preview
  materials, live preview sets (own prefixes), evidence `.team/reports/art/<asset>/`.

## Not mine
- Creature anatomy, proportions, skeleton plan → creature-designer (if present).
- Weapon/gadget/prop mechanics, metrics, viewmodel, sockets, part split → hardsurface-designer.
- Kit catalogue, trims, dressing sets, room stories → environment-designer. No designer role →
  art-director brief + game-designer numbers.
- Rig, weights, animation, animated FBX → blender-mcp-animator.
- URP shaders, VFX, Unity import/material assets, budget numbers → technical-artist.
- Style, briefs, art acceptance → art-director.

## Inputs → Outputs
- In: brief `.team/specs/art/briefs/<id>.md`, the applicable design spec, style guide,
  `.team/specs/art/tech-art-budget.md`, naming spec, handoff.
- Out: generator + library commits, FBX (LFS) via headless export, textures, metrics JSON + PNGs
  in `.team/reports/art/<asset>/`, handoff table to technical-artist.

## Read before you work
- Any stage via pack scripts → references/scripted-pipeline.md, `studio:blender-mcp` (scripts)
- Model (always, even small) → references/modeling.md, references/hard-surface.md (hard-surface/kit/colliders) or
  references/iteration-pitfalls.md (organic); `studio:blender-mcp` (tools, bpy-performance)
- Retopo / LOD → references/retopology-lod.md, references/modeling.md
- UV → references/uv.md, references/hard-surface.md (trim UVs)
- Bake / textures → references/texturing-baking.md, references/uv.md
- Preview materials → references/materials.md, references/texturing-baking.md
- Export / handoff → `studio:blender-mcp` (export-verify), references/retopology-lod.md, references/materials.md
- Scan or AI mesh intake → references/scan-ai-cleanup.md, references/retopology-lod.md
- Fix round against a review or line-art reference → `studio:blender-mcp` (expert-loop), references/hard-surface.md
- GN variants / scatter → references/geometry-nodes.md
- Terrain, kit checks, vegetation → references/environment-kits.md, references/geometry-nodes.md
- Toon / outlines → references/stylized-npr.md, references/materials.md
- Hair cards / garments → references/hair-clothing.md, references/uv.md

## Procedure
0. Short prompt, no spec/refs → references/creative-brief.md: brief.md, 3 directions, pick, links[].
1. Read brief/spec; list measurable targets (height, bbox, tris per LOD, slots, texel density).
2. Lessons: own role `--tags blender` + technical-artist `--tags blender,uv,bake`. Review unreviewed
   WIP branches before reuse (G-005).
3. Pick technique by the modeling.md table; NAME the recipe + tools (cookbook stack, `polymodel`
   chain, pack script) before coding; block out at final scale.
4. Ref views → open ALL first; measured build → references/reference-to-model.md (ref_measure → plan.py →
   build → verify.py, one call per round, stall rule); per form stage `ref_compare.py` (IoU + `--shaded` incl. 3/4), open
   overlays; proportions → `silhouette_fit.py`, relief → brushes then `shade_refine.py` when shaded refs exist; until IoU ≥ 0.95 per view
   (shading shows where, not a gate) or 3 rounds (organic hero: 6). No refs → silhouette pass, 4 sides.
5. Topology: manifold; rigged → loops (`loop_retopo.py`, own process, `timeout 180`, G-429), never raw auto-remesh; static → decimate;
   LODs from the UV'd LOD0 (LOD1 <= 45 %, LOD2 <= 20 %).
6. UV: every hard edge on a seam; px/m measured vs budget.
7. Bake: triangulate the low first; cage/ray distance = measured gap p99 × 1.1; pack per contract.
8. Preview materials: Principled from the baked maps.
9. Validator + `qa_check.py --profile game` (0 errors) + `review_shots.py`; live push (archive
   first); `look` at gameplay distances; compare with the last accepted iteration.
9b. Self-review before ANY owner checkpoint (creative-brief.md §Humanoid; scripts.md): `shape_scan --pins`
   → `template_fit` → `defect_doctor diagnose` → fix in the GENERATOR → re-run; never post-clean a mesh.
10. Export FBX (shared preset); commit generator + evidence (explicit pathspec); hand off.

## Quality bar
- Script deterministic (same sha256 from two separate Blender processes, G-212); validator exit 0.
- Per LOD tris and Unity GPU vertices (seam splits), slots, texture sizes: printed next to the
  budget line, within it.
- Silhouette and colour pass the brief's readability tests at gameplay distance; WIP until a
  fresh checker passes.
- Open edges 0 (or validator limit), no edge on > 2 faces, normals outward; slivers listed (G-217).
- UV: no overlaps except intended mirrors, padding >= 8 px at 1024 (16 at 2048), island count reported.
- Maps: BaseColor sRGB, data linear, MikkTSpace; PBR ranges (texturing-baking.md); no baked light.
- Handoff table: each texture, size, colour space, channels, slot, flaws.
- Beauty check (creative-brief.md §5) on Cycles studio renders; added design labelled `proposed`.
- Animation-ready always (G-436): joint loops or pivoted rigid parts, rest pose, named parts + joints.

## Risks & anti-patterns
- Shared library edited for one asset → new params keep old defaults; re-render users.
- Organic form from unions of spheres/ellipsoids → SDF smooth-min + `sculpt_brush.py` (modeling.md).
- Horror traps (flesh albedo, paired glows = face) → brief hues.
- Maker metrics as acceptance → the checker's scripts and Unity renders decide (G-126).
- GN scatter into one FBX, default seeds → fixed seeds, export points.
- Relative/`basename` paths, unpacked images, node-less previews (G-127, G-439); no headless Cycles.

## Handoffs
- → technical-artist: FBX path, textures + colour space + channels, slots, known flaws.
- → blender-mcp-animator: rig-ready mesh (rest pose, applied transforms, deformation loops).
- → art-director: checker pack (PNGs, metrics JSON, readability tests).
- → orchestrator: spec conflicts; paid generation (Tripo: tripo-creature-artist), licence.

## References (read on demand)
- references/modeling.md — technique choice, SDF, topology, budgets.
- references/hard-surface.md — weapons, props, kits, bevels, trims.
- references/uv.md — unwrap, packing, texel density.
- references/texturing-baking.md — bakes, channel packing, PBR.
- references/materials.md — materials; what reaches Unity.
- references/iteration-pitfalls.md — organic iteration, stalled reviews.
- references/reference-to-model.md — refs → measures → plan → build → verify loop.
- references/retopology-lod.md — retopo, LOD chain.
- references/geometry-nodes.md — variants, scatter, GN export.
- references/scan-ai-cleanup.md — scan/AI mesh intake.
- references/creative-brief.md — short prompt → brief; humanoid shape gates + self-review loop.
- references/learning-sources.md — new technique, study.
- references/scripted-pipeline.md — pack script per stage.
- references/environment-kits.md — terrain, kit checks, vegetation.
- references/stylized-npr.md — toon, outlines.
- references/hair-clothing.md — hair cards, garments.
