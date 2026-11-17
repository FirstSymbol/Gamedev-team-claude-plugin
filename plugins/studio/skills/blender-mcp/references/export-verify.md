# Pipeline pattern: headless generators, FBX export, render-and-look verification
Read when: before a live push, an FBX export, or reporting any visual result.

## Pipeline pattern (record the project's real paths in `.team/context/project-map.md`)
- Source of truth = deterministic bpy script per asset in git, e.g. `<blender-tools>/assets/<category>/<asset>.py`,
  plus a shared library (`<blender-tools>/<lib>/`: geometry, kit, sdf, uv, materials, lod, validate, export).
- Headless run: `blender -b --factory-startup --python-exit-code 1 --python <script> -- [--out DIR]
  [--no-export] [--hash-check] [--render DIR] [--blend FILE]`. Validator fails → non-zero exit, no FBX.
- `--factory-startup` runs load no user add-ons (no MCP) and may lack Cycles in the engine enum:
  check the enum before promising a Cycles bake; analytic (numpy) bakes work everywhere.
- Live preview: build a scratch `.blend` headless (outside the repo or git-ignored), then append its
  collection into the live preview scene with a push script that archives the old set first.
- QA scripts that the CHECKER runs live in the repo (`<blender-tools>/qa/`); maker numbers are hints.
- Self-tests for the shared library run headless in CI or before commit.
- Never run headless-scale work inside the human's live Blender.

## Static FBX preset (one shared preset; per-asset overrides, never edits)
```python
FBX_PRESET = dict(axis_forward="-Z", axis_up="Y", apply_unit_scale=True, apply_scale_options="FBX_SCALE_ALL",
    bake_space_transform=True, use_mesh_modifiers=True, mesh_smooth_type="OFF", colors_type="LINEAR",
    use_tspace=False, add_leaf_bones=False, bake_anim=False, path_mode="STRIP", embed_textures=False,
    use_custom_props=False, use_triangles=False, object_types={"MESH", "EMPTY"}, use_selection=True)
```
- Unity side: `ModelImporter.bakeAxisConversion = false`. Measured 2026-11-15 in Unity 6000.3.28f1 with
  a probe (G-125): Blender (x,y,z) → Unity (-x,z,-y); Blender front (-Y) faces Unity +Z, left (+X) lands
  at -X (no mirroring), root rotation 0, scale 1; the same settings work for rigs (animator
  unity-export.md). The old `axis_forward="Z"` + bake axis conversion faced statics -Z and gave rigs
  node scale 100. Same as `export_asset.py --preset unity` (`studio:blender-mcp` scripts).
- Kits: a piece authored in Blender's +X,+Y quadrant lands in Unity's -X,-Z. Author modules so their
  Unity footprint is +X,+Z (Blender -X,-Y from the pivot) or set the project's pivot/grid rule and
  prove it on the first import. A project with assets already shipped on the old preset keeps it until
  an ADR migrates (mixing presets rotates assets 180°).
- Prove it per project with the probe (`studio:technical-artist` (fbx-axis-probe)); technical-artist owns the importer side.
- Reproducible FBX: pin the exporter timestamp and sort bmesh elements by geometry (G-128); then
  `--hash-check` (same sha256 on two runs) catches nondeterminism.
- Prove it across two SEPARATE Blender processes writing to the same `--out` dir (`path_mode="STRIP"`
  embeds the dir name): `io_scene_fbx` derives UIDs and the animated-wrapper order from Python's
  per-process salted `hash()`, so an in-run double export matches while runs differ. Pin UIDs and
  `ObjectWrapper.__hash__` to a stable digest (md5/sha1 of the name/key); sort faces after extrude ops
  (side faces come in run-dependent order); hash verts, face sets and face order separately to find drift (G-212).
- Rigged/animated assets extend the preset (ARMATURE, `bake_anim=True`, ...): skill
  `blender-mcp-animator` references/unity-export.md.
- Units: Z-up, 1 unit = 1 m, transforms applied. Pivot rule per category in the naming spec
  (kit modules: floor corner; creatures/props: centre of base at z=0).
- Naming: follow the project's naming spec (art-director/technical-artist), typically category
  prefixes (`MOD_`, `PRP_`, `CHR_`, `WPN_`, `FX_`), `_LOD0..2`, colliders `UCX_<mesh>_NN`, sockets
  `SOCK_`, markers `MRK_`, textures `T_<Group>_<Name>_<Map>`. File name = main collection = Unity mesh.
- Budgets: `.team/specs/art/tech-art-budget.md`, `.team/specs/architecture/perf-budget.md`, the brief.

## Round-trip verification (export is not done until re-imported)
- Re-import every exported file in a fresh headless Blender and compare with the scene: object and
  mesh counts, tris, bbox (mm tolerance), materials and which image maps each one carries, armature
  bone count, action names, shape-key names. Size/floor check: base at z = 0, pivot per naming spec.
- FBX map transport (measured 5.2.1): base colour, normal (through a Normal Map node) and emission
  travel; metallic/roughness travel only when an image links straight to the Principled input.
  A glTF-style Separate Color layout (G roughness, B metallic) loses both. Unity ignores them from
  FBX anyway: textures are assigned by technical-artist from the handed-off files.
- Packed images: name them with their file extension before export, or Unity's Extract Textures
  writes `Image_0` with no extension, never imports it, and the model stays untextured silently.
  Our default (`path_mode="STRIP"`, no embedding) avoids this; textures ship as separate files.
- Unity 6000.3.21f1 import results upstream (batch mode, 2026-10): static FBX scale 1 / rotation 0 /
  size kept; `Name_LOD0..2` under one parent → LOD Group with 3 levels; an FBX written with Unreal
  units imports as file scale 0.01 / node scale 100. Their static preset (`-Z`, FBX_SCALE_ALL,
  Apply Transform) matches ours since G-125 was re-measured (2026-11-15).
- `bake_space_transform` is documented by Blender as experimental and broken with armatures: never on
  rigged exports (animator `unity-export.md`).

## Git rules
- `.blend` scratch files are never committed. FBX/PNG/EXR go through Git LFS: the pattern must be in
  `.gitattributes` before the file is added. Unity `.meta` files are created by Unity import
  (technical-artist), never hand-written.
- Commit only your paths with an explicit pathspec, Conventional Commits; never push.

## Verify before reporting (QA-before-showing)
1. Numbers from a script: bbox vs brief (body parts only, exclude helpers), tris per LOD vs budget,
   material slots, UV islands, non-manifold/open edges, weights (animator), glow area % and HSV from
   8-bit PNG without re-applying sRGB (G-130).
2. Pictures: black-fill silhouette at gameplay distance (4 sides), colour at near and far gameplay
   distances, close-ups at 3 m and 1 m, a human-height reference (1.8 m) in frame; zoom on facets,
   seams, glow edges. Hide collider helpers before renders (G-129). Own headless renders (not
   `review_shots.py`): delete the factory Cube/Camera/Light, clear `hide_render` on collections you
   render, re-look objects up by name after each render - else frames come out blank (G-227).
3. Compare with the previous accepted iteration side by side (archived set): catches regressions
   from shared-library edits.
4. Save evidence PNG/JSON under `.team/reports/art/<asset>/` with the iteration tag; label WIP (G-079).
5. Hand to a fresh checker (art-director for look; the spec author for dimensions/rig); target-engine
   renders by technical-artist win over Blender numbers (G-126).

## Sources
- https://docs.blender.org/api/current/bpy.ops.export_scene.html (FBX exporter options; verify per Blender version)
- https://docs.blender.org/manual/en/latest/advanced/command_line/arguments.html (`-b`, `--factory-startup`, `--python-exit-code`)
- https://docs.unity3d.com/Manual/FBXImporter-Model.html (Bake Axis Conversion, Unity 6.3 LTS)
- https://docs.github.com/en/repositories/working-with-files/managing-large-files/configuring-git-large-file-storage
- Pack lessons G-079, G-125, G-126, G-127, G-128, G-129, G-130 (`lessons/technical-artist.md`);
  G-212, G-227 (`lessons/blender-mcp-artist.md`)
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-export references/engines.md, Unity 6000.3 import measurements)
- https://docs.unity3d.com/6000.3/Documentation/Manual/FBXImporter-Materials.html (Extract Textures)
- https://docs.unity3d.com/6000.0/Documentation/Manual/importing-lod-meshes.html (LOD naming)
