# Expert loop: stage gates, review sheets, delivery gate, bpy reliability
Read when: planning any multi-stage Blender task, before writing a non-trivial bpy script, before a
handoff or export, before a fix round against a review or reference, or when a result must be
judged like a senior artist would.

## The loop (every domain)
1. Brief in numbers: purpose (game/still/anim), budgets (tris, texture size, frames), style, refs.
   Brief silent → pick the domain default from the role references and write it down.
2. Plan stages big to small; never start with detail (blockout → forms → topology → UV → bake → mats).
3. Build one stage with the smallest idempotent scripts.
4. Gate the stage: measured checks (`qa_check.py`, domain checks) AND a review sheet you open.
   Experts orbit constantly; the review sheet is the agent's orbit.
5. Fix before advancing: a blockout problem costs one script, after texturing it costs the stage.
6. Deliver with evidence: delivery gate on all parts of the asset, then renders, numbers, and an
   explicit "not verified" list. Never report a model, rig or clip done without a render looked at.
- Numbers flatter agents: a mesh that passes every metric can still read lumpy or broken in a
  render (measured in retopo, rig and plane-cut tests upstream). The picture has a veto.

## Review sheet (the agent's orbit)
- Rows = modes, columns = views; views front, side, three-quarter, low; modes silhouette (black
  fill), matcap (forms), wire (topology); hard-surface adds a shiny/reflection row (stripes must run
  continuous over bevels) and per-cut close-ups. MCP: `look` per mode; headless: `review_shots.py`.
- Image budget: each image stays in context. Quick looks ~768 px wide; contact sheets ~1600 px total
  (e.g. 4 views x 3 modes at ~400 px cells). Close-ups only on flagged spots.
- Engines cull back faces: render once with back-face culling on (inward faces show through); a
  sheet without culling hides inside-out parts.
- A straight-down shiny view saturates white: judge the top in matcap or grey.
- Build sheets from the gate JSON of the same run (counts in titles never typed) and compare against
  the build the owner last judged (ref / owner-seen / new), not only the previous round (G-220).

## Fix rounds against a review or reference (pack lessons)
- Before building to a reviewer's numbers, script the measure and reproduce the reviewer's figures
  on the old build, locating the same bands in the reference file; resolve method/offset first (G-213).
- Judge each feature by its own local measure on every cut/view that shows it, then re-check all
  views after each form change: whole-view IoU hides local losses; smoother is not closer (G-215).
- Prove the rest unchanged after a local edit: surface-distance diff vs the accepted build outside the
  edit zone (self-test the tool on a copy: 0); never "unchanged" from counts or by eye (G-214).

## Delivery gate (what an engine receives, one asset at a time)
- Errors in every profile: mesh with no faces after modifiers, floating parts/fragments, closed parts
  inside out, negative scale, z-fighting between parts. Game profile adds: unapplied scale, faces
  pointing into a part (error from 0.1 % of its surface), duplicate faces, no UV map under an image
  texture. `qa_check.py --profile game` covers these; tolerances scale with the asset diagonal.
- Gate separate props one by one: in a combined run every prop but the largest reads as floating.
- glTF imports split UV seams into loose verts: weld (merge by distance) a copy before topology
  checks, or seams read as holes; LOD decimation on unwelded seams cracks LOD1/LOD2.
- Fixes: apply scale (`ob.data.transform(Matrix.Diagonal(ob.scale).to_4x4()); ob.scale = (1,1,1)`;
  scale on a parent → apply on parent + children), `bmesh.ops.recalc_face_normals` for inside-out
  parts, `bmesh.ops.reverse_faces` for inward faces, delete/offset the hidden face of a z-fight pair.

## Capability matrix (verified upstream on 5.2.1)
| Action | Headless (`-b`) | Live GUI |
|---|---|---|
| Voxel remesh, QuadriFlow, multires subdivide, modifiers, bmesh, UV ops with edit-mode context, renders, Cycles bakes | yes | yes |
| `bpy.ops.brush.asset_activate`, dyntopo toggle | yes | yes |
| Brush strokes (`sculpt.brush_stroke`, `paint.image_paint`, `paint.weight_paint`) | no (poll fails) | yes, needs a 3D View region override |
| `paint.mask_flood_fill`, `sculpt.mesh_filter` | CRASHES Blender | yes |
| `view3d.*`, timers, modal operators, `ed.undo` | no | yes |
| Hair Comb strokes from script | PASS_THROUGH, nothing happens | write positions instead |
- Programmatic sculpting = edit mesh data (numpy/bmesh, `sculpt_ops.py`); concept quality only.
  Finished organic surfaces need real brushes in a live session or the human.

## bpy reliability checklist (beyond tools.md / bpy-performance.md)
- Launch: `blender -b f.blend --factory-startup --python-exit-code 1 -P x.py -- args`. Without
  `--python-exit-code` a failing script exits 0; `argparse` errors exit 2. Render flags order: file,
  `-P`, `-E`, `-o`, `-F`, then `-f N` / `-a` last (a later `-o` is ignored for that render).
- Operator context: `bpy.ops.x.y.poll()` first; `with bpy.context.temp_override(...) as o:
  o.logging_set(True)` (5.0) prints which context members the op reads.
- Names: the name you request is not the name you get (`demo.001`); keep the returned object.
  `bpy.data.node_groups["Geometry Nodes"]` after `new_geometry_nodes_modifier()` returns the OLD
  group: take `ob.modifiers[-1].node_group`.
- Iterate copies (`bpy.data.objects[:]`) when the loop renames/links/removes: renaming inside the
  loop re-sorts it (a "z"-prefix loop never ended on its own in 5.2.1).
- References die after `mode_set`, bulk adds, `remove()` and undo: store names, re-fetch.
- Edit Mode keeps its own mesh copy: `ob.update_from_editmode()` before reading `ob.data`.
- mathutils values are live (`start = ob.location` moves with the object): `.copy()`.
- Datablocks with 0 users are not saved (a new unlinked collection vanished on reload): link or
  `use_fake_user = True`. Objects must sit in a collection of the active view layer to be selected
  (`select_set` raises otherwise).
- Visibility has three levels: `collection.hide_*` (global), layer-collection `exclude`/`hide_viewport`,
  `ob.hide_set()` (per view layer) vs `ob.hide_viewport`; `visible_get()` is the combined answer.
- Float data images: set `colorspace_settings.name = "Non-Color"` BEFORE writing pixels, or `save()`
  writes sRGB-encoded values (a stored -1.0 read back as -12.92). A float image saved as PNG is 16-bit.
- No `bpy` from Python threads; parallel work = more `blender -b` processes.
- `//` paths resolve to bare names in an unsaved file; linked data needs
  `bpy.path.abspath(p, library=id.library)`.
- `hasattr(bpy.types.Mesh, "color_attributes")` is False for RNA properties: test
  `"prop" in T.bl_rna.properties` or on an instance. Keymaps are empty in `-b`.
- `bpy.app.debug_wm = True` prints every operator call (also headless): use it to find API names,
  then rewrite the Info-log call as data assignments.
- Idempotence test: run the script twice; object/mesh/material/node-group counts identical, no `.001`
  twins, `bpy.data.orphans_purge(do_recursive=True)` removes nothing new.

## Factory defaults that surprise (5.2.1)
- Engine `BLENDER_EEVEE`, 1920x1080 @ 24 fps, view transform AgX; Cycles 4096 samples, denoise on,
  device CPU: set samples and device explicitly in every headless render/bake.
- Rigify and Node Wrangler ship disabled: `bpy.ops.preferences.addon_enable(module="rigify")` in the
  headless run (never change the human's live add-on settings).
- `--background` disables audio; user site-packages are not loaded (`--python-use-user-env`).

## Sources
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-expert SKILL.md, references/bpy-reliability.md, blender-5.2-deltas.md; ported from edemaistre/blender-expert-skills)
- https://docs.blender.org/api/current/info_gotchas.html (operators, crashes, meshes, threading, file paths)
- https://docs.blender.org/api/current/info_best_practice.html
- https://docs.blender.org/manual/en/latest/advanced/command_line/arguments.html (argument order, exit code)
- https://developer.blender.org/docs/release_notes/5.0/python_api/ (temp_override logging, props split)
- Pack lessons G-213, G-214, G-215, G-220 (`lessons/blender-mcp-artist.md`)
