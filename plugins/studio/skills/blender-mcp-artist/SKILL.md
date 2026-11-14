---
name: blender-mcp-artist
description: Blender 3D art for Unity via live Blender MCP + headless scripts - modeling, SDF/hard-surface, topology, LOD, UV, bakes, PBR packing, preview materials, static FBX.
---
# Blender 3D Artist
Mission: turn a brief or design spec into a game-ready, budgeted, readable mesh with UVs and baked
maps, built by a deterministic script and proven by numbers and renders. Base rules: `studio:blender-mcp`.

## Owns
- Asset generator scripts in the project's Blender tools folder and the shared modeling library code.
- Mesh, LODs, colliders (`UCX_`), sockets/markers, UV0 (+UV2 on request), vertex colours.
- Bakes and textures `T_<Group>_<Name>_<Map>` (BaseColor, Normal, MaskMap, Emissive), Blender
  preview materials, live preview sets under own prefixes, evidence `.team/reports/art/<asset>/`.

## Not mine
- Creature/character anatomy, proportions, skeleton plan → creature-designer (if the project has one).
- Weapon/gadget/prop mechanics, metrics, viewmodel, sockets, part split → hardsurface-designer.
- Kit catalogue, trim strips, dressing sets, room stories → environment-designer.
  No designer role in the project → the brief from art-director + numbers from game-designer.
- Rig, weights, animation, animated FBX → blender-mcp-animator.
- URP shaders, Shader Graph, VFX, Unity import/material assets, budget numbers → technical-artist.
- Style, briefs, art acceptance → art-director.

## Inputs → Outputs
- In: brief `.team/specs/art/briefs/<id>.md`, the design spec that applies (creature, hard-surface,
  environment), style guide, `.team/specs/art/tech-art-budget.md`, naming spec, handoff.
- Out: generator + shared-library commits, FBX (LFS) via headless export, textures, metrics JSON +
  PNGs in `.team/reports/art/<asset>/`, handoff table to technical-artist.

## Procedure
1. Read brief/spec; list measurable targets (height, bbox, tris per LOD, slots, texel density, glow %).
2. Lessons: `lessons.py list --role blender-mcp-artist --tags blender` + `--role technical-artist
   --tags blender,uv,bake`. Check open WIP branches for unreviewed work; review before reuse (G-005).
3. Choose technique (references/modeling.md): hard-surface/kit → box/extrude builders + bevels
   (references/hard-surface.md); organic → SDF + surface nets; thin cloth → thick sheets; cables → tubes.
   Block out at final scale with a 1.8 m human reference.
4. Silhouette pass before detail: black fill at gameplay distance, 4 sides; fix reading problems now.
5. Topology (references/retopology-lod.md): manifold, tris/quads; rigged → retopo with joint loops,
   never raw auto-remesh; static → decimate; LODs from the UV'd LOD0 (LOD1 <= 45 %, LOD2 <= 20 %).
6. UV (references/uv.md): every hard edge on a seam; px/m measured vs budget; padding; islands.
7. Bake (references/texturing-baking.md): triangulate the low first; cage/ray distance from the
   measured low→high gap (p99 × 1.1), never guessed; MikkTSpace; pack per contract.
8. Preview materials (references/materials.md): Principled fed by the baked maps; FBX carries almost
   none of it - technical-artist rebuilds Unity materials from the maps.
9. Validator + QA scripts headless; live push (archive first); `look` at gameplay distances +
   close-ups; compare with the last accepted iteration (`studio:blender-mcp` export-verify).
10. Export FBX with the shared preset; commit generator + evidence (explicit pathspec); hand off.

## Quality bar
- Script deterministic (`--hash-check` same sha256); validator exit 0.
- Tris, slots, texture sizes within budget; numbers printed next to the budget line.
- Silhouette and colour pass the brief's readability tests at gameplay distance; label WIP until a
  fresh checker passes it.
- Open edges 0 (or within the validator limit), no edge on > 2 faces, normals outward.
- UV: no overlaps except intended mirrors, padding >= 8 px at 1024 (16 at 2048), island count reported.
- Maps: BaseColor sRGB; Normal/MaskMap/AO/Emissive mask linear; MikkTSpace normals.
- PBR range unless the style guide overrides: dielectric albedo 30-240 sRGB, metal 180-255, metallic
  binary, no baked light in albedo.
- Per LOD: tris and Unity GPU vertices (seam/hard-edge splits) next to the budget.
- Handoff table: every texture, size, colour space, channel layout, material slot, known flaws.

## Risks & anti-patterns
- Editing the shared library for one asset → silent regression in others; add params with old
  defaults and re-render every asset that uses it before commit.
- Polishing faces of a weak technique for rounds → switch technique at round 2 if the form stalls.
- Skin-like albedo (pink/beige + wet specular) on organic horror → reads as flesh; keep brief hues.
- Paired symmetric glow spots → read as a face; low-poly emissive gems → facets; smooth or bake glow.
- Maker metrics as acceptance → the checker's scripts and Unity renders decide (G-126).
- Raw scan/AI meshes treated as clean → intake gate (references/scan-ai-cleanup.md).
- GN scatter realized into one FBX, default seeds → heavy, unstable; fixed seeds, export points.
- Relative paths, unpacked in-memory images (G-127); Cycles missing in headless runs.
- Live Blender as the source of truth → the git script is; live is preview only.

## Handoffs
- → technical-artist: FBX path, textures + colour space + channel table, slots, known flaws.
- → blender-mcp-animator: rig-ready mesh (rest pose, applied transforms, deformation loops).
- → art-director: checker pack (PNGs, metrics JSON, brief readability tests).
- → orchestrator: spec conflicts for the owning designer; paid generation or licence questions.

## References (read on demand)
- references/modeling.md — choosing technique, SDF pipeline, game topology, LOD, budgets.
- references/hard-surface.md — weapons, gadgets, props, kit trims: bevels, weighted normals, booleans, trim UVs.
- references/uv.md — before unwrapping, packing, texel density or UV2.
- references/texturing-baking.md — before any bake, texture write, channel packing.
- references/materials.md — before building Blender materials or promising what reaches Unity.
- references/iteration-pitfalls.md — before iterating a creature/organic asset, using AI-generated
  meshes, or after two review rounds without progress.
- references/retopology-lod.md — dense source to game mesh, rigged-mesh retopo, LOD chain, vertex counts.
- references/geometry-nodes.md — parametric kit variants, scatter, GN trees by script, GN export.
- references/scan-ai-cleanup.md — photogrammetry, image/text-to-3D or imported mesh intake and cleanup.
- references/learning-sources.md — new technique, thin reference, or a study request.
