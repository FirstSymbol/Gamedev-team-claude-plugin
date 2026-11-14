# bpy performance: bulk data access, bmesh, evaluated meshes, fast keyframes
Read when: a script touches more than ~10k vertices/loops/keys, nears the 180 s MCP limit, or
builds meshes/F-curves in a loop.

## Rules
- Never loop Python over `mesh.vertices`/`loops`/`keyframe_points` for reads or writes; use
  `foreach_get`/`foreach_set` with flat numpy buffers. The API docs call per-element loops "much slower"
  than the bulk call (Blender API, `bpy_prop_collection`, 5.x).
- Never call `bpy.ops` inside a loop: each call resolves context, may push undo and redraw. Use the data
  API or one bmesh pass, then one op if no data API exists.
- Time every heavy block (`time.perf_counter()`), print the seconds; live calls stay < ~20 s
  (`studio:blender-mcp` tools), larger work goes headless.

## Bulk read/write with numpy
```python
import bpy, numpy as np
me = bpy.data.objects["<ASSET>_LOD0"].data
n = len(me.vertices)
co = np.empty(n * 3, dtype=np.float32); me.vertices.foreach_get("co", co); co = co.reshape(n, 3)
co[:, 2] -= co[:, 2].min()                                # e.g. put the base on z = 0
me.vertices.foreach_set("co", co.ravel()); me.update()
uv = me.uv_layers["UVMap"]                                # re-fetch after any edit-mode round trip (G-155)
uvs = np.empty(len(me.loops) * 2, dtype=np.float32); uv.data.foreach_get("uv", uvs)
print(n, "verts", co.min(0).round(3), co.max(0).round(3))
```
- Buffer length = `len(collection) * array_length`; dtype must match (float32 for `co`/`uv`/`normal`,
  int32 for indices, bool for flags), else a slow conversion or a TypeError.
- Generic attributes: `me.attributes["<name>"].data.foreach_get("value"|"vector"|"color", buf)`
  (read `attr.data_type` and `attr.domain` first; field names differ per type - verify per version).
- Areas for texel density: `me.polygons.foreach_get("area", a)`; UV areas from the loop UVs with
  `loop_start`/`loop_total` arrays (vectorised shoelace per polygon).

## Build big meshes fast
- `me.from_pydata(verts, [], faces)` is fine up to ~100k faces. Above that: `me.vertices.add(n)`,
  `me.loops.add(m)`, `me.polygons.add(k)`, then `foreach_set` on `co`, `vertex_index`, `loop_start`
  (and `loop_total` where the version requires it - verify), `me.update(calc_edges=True)`,
  `me.validate()` and print what it fixed.
- Sort elements by geometry before export for reproducible files (G-128).

## bmesh (topology edits)
- `bm = bmesh.new(); bm.from_mesh(me); ...; bm.to_mesh(me); bm.free()` - always `free()`, BMesh data is
  owned by Python and large (bmesh docs). Object mode needed; in Edit mode use `from_edit_mesh` +
  `update_edit_mesh(me, destructive=True)` after adding/removing geometry.
- After adding elements call `bm.verts.ensure_lookup_table()` (and edges/faces) before indexing.
- Use `bmesh.ops` for bevel, dissolve, bisect, remove_doubles, holes_fill, triangulate - one call over
  the whole selection, not per element. `bmesh.new(use_operators=False)` saves memory when no ops run.
- UV/deform layers: `bm.loops.layers.uv.active`, `bm.verts.layers.deform.active`.
- bmesh results must stay valid (no duplicate faces, faces >= 3 verts); Blender does not enforce it.

## Evaluated (modifier/Geometry Nodes) data
```python
dg = bpy.context.evaluated_depsgraph_get()
ev = ob.evaluated_get(dg); m = ev.to_mesh()               # temp mesh with modifiers applied
try: print(len(m.vertices), "evaluated verts")
finally: ev.to_mesh_clear()                              # always release
for inst in dg.object_instances:                        # GN/collection instances with world matrices
    if inst.is_instance: pass                           # inst.object.name, inst.matrix_world.copy()
```

## Fast keyframes
- Per-frame `keyframe_insert` on thousands of keys is slow. Create the F-curve once (one
  `keyframe_insert`, or the channelbag API - animator `animation.md`), then
  `fc.keyframe_points.add(k)`, `fc.keyframe_points.foreach_set("co", flat_xy)` (frame, value pairs),
  `fc.update()`. Set interpolation per key only if not the default.
- Read curves: `fc.keyframe_points.foreach_get("co", buf)`; evaluate a pose numerically with
  `fc.evaluate(frame)` for loop-seam and foot-slide checks.

## Python habits (Blender best-practice page)
- Build strings with `"".join(...)`; avoid `try` inside tight loops (slower than `if`); prefer list
  comprehensions to repeated `remove()`; print aggregates, not per-element lines.

## Sources
- https://docs.blender.org/api/current/bpy.types.bpy_prop_collection.html (foreach_get/foreach_set)
- https://docs.blender.org/api/current/bmesh.html (ownership, free, edit-mode update, layers, use_operators)
- https://docs.blender.org/api/current/info_best_practice.html (list/string/try performance)
- https://docs.blender.org/api/current/bpy.types.Depsgraph.html (object_instances, evaluated_get; verify per version)
- Pack lessons G-128, G-155
