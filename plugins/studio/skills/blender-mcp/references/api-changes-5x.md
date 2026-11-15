# bpy 4.x -> 5.3 changes that break old tutorials and model memory
Read when: a script fails with AttributeError/KeyError/TypeError on a property or enum, before
porting a 4.x snippet, or when the project moves to a new Blender line.
Format: old -> new (version). Rows verified upstream on 5.2.3 / 5.3.0 (verify: the project's line via
`get_addon_status` or `env_report.py`). Unknown name: `dir(obj)`, `T.bl_rna.properties.keys()`,
`T.bl_rna.functions.keys()` beat docs.

## Core / properties
| Old | New |
|---|---|
| `scene["cycles"]`, dict access to `bpy.props` values | attribute access only; ID-props and RNA props are separate (5.0) |
| `bpy.props` `get` without `set` for read-only | `options={'READ_ONLY'}`; `set` without `get` errors (5.0) |
| user site-packages auto-loaded | not loaded by default (5.1); Python 3.13 (5.1) |
| - | `gpu.init()` required for `gpu` in `--background` (5.2); `bgl` gone (5.0) |
| mathutils float64 buffers | float32; numpy views are non-contiguous (5.0) |
| - | `bpy.data.all_ids` (5.2); its order is undocumented (5.3) |

## Mesh / modeling
| Old | New |
|---|---|
| `mesh.use_auto_smooth`, `auto_smooth_angle` | removed (4.1): `shade_smooth_by_angle(angle=)` or the Smooth by Angle modifier |
| `calc_normals_split()`, `loop.normal` | `mesh.corner_normals` (read-only), `mesh.normals_domain` (4.1) |
| custom normals need auto smooth | `normals_split_custom_set(...)` works directly (4.1) |
| face maps | boolean face attribute (4.0) |
| Boolean solver `FAST` | `FLOAT`; solvers `EXACT` (default), `FLOAT`, `MANIFOLD` (4.5+) (5.0) |
| per-UV-map selection, `BMLoopUV.select*` | shared `.uv_select_*` attributes; `bm.uv_select_flush()` (5.0) |
| UV pin auto-creates attribute | `*_ensure()` functions (5.0) |
| `brush.sculpt_tool` | `brush.sculpt_brush_type` (5.0); brushes are assets (4.3) |
| `brush.use_automasking_*` | `brush.mesh_automasking_settings.*` (5.2) |
| LoopTools add-on | built in: `mesh.relax_edge_loops`, `space_edge_loops_evenly`, ... (5.3) |

## Nodes / materials
| Old | New |
|---|---|
| `ng.inputs.new()` / `ng.outputs.new()` | `ng.interface.new_socket(name, in_out='INPUT', socket_type='NodeSocketFloat')` (4.0) |
| `mod["Socket_2"] = 1.0` | `mod.properties.inputs.Socket_2.value`; `.type = "ATTRIBUTE"`, `.attribute_name` (5.2); use `getattr(mod.properties.inputs, sock.identifier)` |
| Compare / Random Value socket identifiers | changed (5.2): look up by name |
| `material.use_nodes = True` | deprecated (5.0): new materials already have Principled + Output; same for worlds |
| Principled `Subsurface`, `Specular`, `Transmission`, `Coat`, `Sheen`, `Emission` | `Subsurface Weight`, `Specular IOR Level`, `Transmission Weight`, `Coat Weight`, `Sheen Weight`, `Emission Color` (4.0) |
| - | Principled `Thin Wall` (5.2), `Diffuse Roughness`, `Thin Film *` (4.2-4.3) |
| `material.blend_method`, `shadow_method` | `surface_render_method` = `DITHERED`/`BLENDED`; shadows via object `visible_shadow` (4.2) |
| `scene.node_tree`, `scene.use_nodes` | `scene.compositing_node_group` (5.0); 5.3 effects stack `scene.compositor_effects` (the old property maps to the active effect) |
| Color node output "RGBA" | "Color" (5.0) |
| Point Density texture node | removed (5.0) |

## Rendering / export
| Old | New |
|---|---|
| `BLENDER_EEVEE_NEXT` (4.2-4.5) | `BLENDER_EEVEE` (5.0) |
| `scene.eevee.use_gtao` | removed; `view_layer.eevee.ambient_occlusion_distance` (5.0) |
| `image_settings.file_format = "FFMPEG"` alone | set `image_settings.media_type` first (5.0) |
| render pass names `DiffCol`, `Z` | `Diffuse Color`, `Depth` (5.0) |
| Filmic default | AgX (4.0); Standard / Khronos PBR Neutral for flat or PBR checks |
| glTF `export_image_add_webp` | `export_image_add_compressed_images` + `export_compressed_images_type` (`WEBP`/`KTX2`) (5.3) |
| glTF `at_collection_center` | `collection_center_mode` (5.3) |
| Sky texture sun disc only visible | the disc now lights the scene (5.3): `sun_disc=False` when a Sun lamp is the sun |
| GPU backend OpenGL | Vulkan default on Windows/Linux (5.3) |

## Animation / rigging
| Old | New |
|---|---|
| `action.fcurves`, `action.groups`, `action.id_root` | slotted/layered actions: `cb = anim_utils.action_ensure_channelbag_for_slot(action, slot)` -> `cb.fcurves.new/ensure/find`, `cb.groups` (slots 4.4; old API removed 5.0) |
| `fcurves.new(path, index, action_group)` | `cb.fcurves.new(path, index=0, group_name="")` |
| assigning `animation_data.action` was enough | also check `animation_data.action_slot` |
| legacy action conversion operator | removed; all actions layered (5.1) |
| `armature.layers`, bone groups | bone collections: `arm.collections.new()`, `bcoll.assign(bone)`, `bone.color.palette` (4.0) |
| `bone.select*` | `pose_bone.select` / `edit_bone.select*` (5.0) |
| Rigify `pose.convert_rotation` | `bpy.ops.anim.rotation_mode_convert(mode=, bake=)` or `pose_bone.convert_rotation_mode(...)` (5.3) |
| `con = constraints.new(t); con.name = n` | `constraints.new(t, name=n)` (5.3) |
| Weight Paint defaults off | auto-normalize, multipaint, mirror vertex groups default ON (5.3): check before painting |
| `bl_info` add-on | extension with `blender_manifest.toml` (4.2); legacy still loads |

## More traps (measured upstream on 5.2.1)
| Old belief | 5.x reality |
|---|---|
| `paint.brush_set`, assign `tool_settings.sculpt.brush` | brushes are assets (4.3), `paint.brush` read-only (4.4): `bpy.ops.brush.asset_activate(asset_library_type='ESSENTIALS', asset_library_identifier="", relative_asset_identifier="brushes/essentials_brushes-mesh_sculpt.blend/Brush/Clay Strips")` |
| brush Radius 50 px | `brush.size` is a diameter (5.0): 100; Flatten/Fill/Scrape merged into `PLANE` (4.4) |
| `uv.unwrap()` defaults to Angle Based | RNA default is `CONFORMAL`: always pass `method=`; on failure it returns FINISHED, keeps the old UVs and repacks them |
| UV sync select off, per-map selection | sync on by default, selection shared across UV maps (5.0) |
| bake writes to every active image node | only to the SELECTED and active Image node (5.0); not selected → CANCELED, no error |
| `object.bake` operator defaults = scene bake settings | they differ (`use_clear`, margin type): pass every setting explicitly |
| Emission Color alone makes glow | Emission Strength defaults to 0 (Principled v2) |
| QuadriFlow `symmetry` off | defaults True: wrong half on a posed mesh; pass `symmetry=False`; small dense meshes CANCEL "needs to be manifold" |
| `shape_key_add` creates keys at 0 | new keys sit at value 1.0 (5.2.1): set 0 before driving or export |
| `edit_bones.new()` joins the active bone collection | joins none: assign explicitly |
| `ob.modifiers.move()` reorders anything | silently refuses moves that cross pinned modifiers; unpin, move, re-pin bottom-up |
| `bmesh.ops.bevel` sane defaults | `segments=0, profile=0.0`: always pass both |
| Reused action animates another object | `action_slot` is None until set (`ad.action_slot = ad.action_suitable_slots[0]`) |
| `action.layers.new()` for anim layers | one layer per action in 5.2 ("may not have more than one layer"): layer through the NLA |
| `anim.keyframe_insert` / `pose.breakdown` headless | the first fails; the second needs explicit `prev_frame`/`next_frame`; `render.opengl` refuses (playblast = Workbench render) |
| "Only Insert Available" off | on by default (5.2); Python `keyframe_insert` unaffected |
| Up/Down arrows = next/previous key | reversed in 5.0 (Up = previous) |
| `VertexGroup.remove` tolerant | out-of-range indices crash 5.2.1 |
| GN modifier input set = re-evaluated | set `...properties.inputs.<id>.value`, then `ob.update_tag()` |
| Two Random Value nodes, same seed | perfectly correlated outputs: offset seeds |
| `tree.links.new` across node trees | returns None, links nothing, no error |
| `import_scene.fbx`, Collada | C++ `wm.fbx_import` is default (5.0); Collada removed (5.0); OBJ/PLY via `wm.obj_import`/`wm.ply_import` |
| Principled Hair BSDF in EEVEE | renders dark and flat; EEVEE also ignores Bevel, AO node, Pointiness, Random Per Island, anisotropy |

## Sources
- https://github.com/EL4CTEO/blender-skills (MIT; skills/blender-core/references/api-changes-5x.md, v1.3.1)
- https://github.com/scenario-labs/skills (MIT; dcc/blender references/blender-5.2-deltas.md and per-domain "Blender 5.2 notes", measured on 5.2.1)
- https://developer.blender.org/docs/release_notes/ (per-version Python API sections; verify per line)
- https://docs.blender.org/api/current/bpy_types_enum_items/index.html
- https://docs.blender.org/api/current/bpy.types.Action.html (slotted actions, channelbags)
