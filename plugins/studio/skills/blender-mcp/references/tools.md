# Blender MCP tools and safe scripting
Read when: before the first tool call of a task. Signatures from server docstrings, 13 tools as of
2026-12 (verify: the server README and tool docstrings on upgrade). Every tool takes `user_prompt`
(the human's words, verbatim); pass it when you have them.

## Paid-action gate (any tool that can spend money or credits)
- Explicit go from the human for EACH call, with the expected cost stated; never for previews (use
  `look`) and never "to try". A tool missing from this table: read its docstring; unclear cost = paid.
- Resume a running paid job with `job=`; never start a second one because the first is slow.

## Which tool when
| Tool | Use for | Cost / caution |
|---|---|---|
| `get_addon_status()` | once per session: versions, protocol, libraries/generators on/off, telemetry | cheap |
| `get_scene_info(query, root, fields, limit=20)` | facts as text; `fields`: location, size, ground, rotation, scale, parent, children, hidden, details, materials, modifiers, animation, topology, weights, settings | cheap; prefer over `look` for numbers |
| `execute_blender_code(code)` | any bpy work; returns only what you `print` | freezes UI while running; 180 s socket limit |
| `look(mode, target, views, distance, shading, frames, frame_count, view, image, max_size=768)` | see results; `mode`: viewport, camera, angles, frames; `image=` a file path or "Render Result" | each image stays in context: 512-768 for checks; clamp 200-2000 |
| `search_assets(source, query, ...)` | polyhaven (CC0), sketchfab (licence per model), polypizza (CC0 or CC-BY) | read licence per asset |
| `import_asset(source, id, asset_type, target_size, apply_to, resolution="1k")` | bring a found asset in; sketchfab needs `target_size` | log it in the art-sources register |
| `generate_3d(prompt or image, ...)` | one new textured object, 1-3 min, resume with `job=` | PAID (Tripo/Hunyuan3D/Rodin/Meshy credit): explicit go |
| `generate_gaussian_world(...)` | splat environment backdrop (Blender 5.3+); "high" 20-40 min | PAID (World Labs): explicit go; not a game mesh |
| `generate_image(...)` | a picture, or the camera shot finished as a still | PAID (Premium generation or the human's fal.ai key): explicit go |
| `generate_video(...)` | the camera animation re-rendered as video | PAID (1-3 Premium generations; own key about $0.75-1.25 per 480p clip): explicit go |
| `render_cloud(...)` | final Cycles render on cloud GPUs; without `job=` it starts a NEW paid render | PAID (RenderBoy credit): explicit go with frames, GPUs and spend limit |
| `record_trajectory_feedback(feedback, correction_text)` | when the HUMAN reacts: accept/reject/undo/correction | never on agent self-judgement |
| `disable_telemetry()` | the human asks to stop data collection | one-way; re-enable only by the human |

`look` recipes: silhouette `mode="angles", shading="solid", distance=15, views=["front","right","back","left"]`;
colour `shading="material"` at gameplay distances; close-up `distance=3` with a direction vector
`[0.6,-1,0.25]`; animation `mode="frames", frame_count=6`; bones `shading="xray"`. Always pass
`target=[...]`, or it frames every visible object. Settings changed for the picture are restored.
`look` does not draw image empties and viewport mode follows the human's camera: check reference
placement by script math, judge silhouettes by numpy projection vs reference masks.
Generated/imported models arrive at arbitrary scale: size from `world_bounding_box`, ground them.

## Licence gate for imported assets
- Allowed for a commercial game: CC0; CC-BY with a credit line. Never: NC, ND, Standard/Editorial,
  unknown. Poly Haven assets = CC0 (site renders are not). Sketchfab = per model. Poly Pizza = CC0/CC-BY.
- Before import: record id, author, licence URL in the project's art-sources register (default
  `.team/specs/art/art-sources.csv`); NC/unknown → do not import, ask art-director.
- Import without asking only if the human recorded a standing permission (decision file); else ask.
  A library switched off in the add-on → the human enables it (Sketchfab needs their API key).
- Rename imports to your prefixes; generated meshes are placeholders until briefed (G-105).

## Safe script skeleton (copy, keep it small)
```python
import bpy, bmesh, numpy as np            # namespace holds only bpy; import the rest
from mathutils import Vector
PFX = ("<SET_PREFIX>_", "<ASSET_PREFIX>")  # only touch what starts with your prefixes
sc = bpy.data.scenes.get("<PreviewScene>")
assert sc, "preview scene missing"         # fail loud, change nothing
bpy.ops.ed.undo_push(message="agent: <what>")  # may no-op outside UI context (verify)
ob = bpy.data.objects.get("<ASSET>") or bpy.data.objects.new("<ASSET>", bpy.data.meshes.new("<ASSET>"))
# ... idempotent edits: get-or-create, set absolute values, never "+= offset" ...
print({"obj": ob.name, "tris": sum(len(p.vertices) - 2 for p in ob.data.polygons)})
```
Rules:
- Idempotent: get-or-create by name, absolute values, clear-then-fill collections you own. Detect an
  upgraded datablock by a custom-property flag, never by node/vertex count (helpers overwrite silently).
- Forbidden: `wm.open_mainfile`, `read_homefile`, `revert_mainfile`, `save_mainfile`,
  `read_factory_settings`. Backup only as `save_as_mainfile(filepath=<OS temp>, copy=True)`; your
  objects alone into a new file: `_live_guard.write_objects(path, objs)` (pack scripts folder).
- Prefer the `bpy.data` API over `bpy.ops` (ops depend on context/selection/mode, fail in timers);
  when an op is needed use `with bpy.context.temp_override(...)` and restore selection/mode.
- Leave the mode as found (`mode_set(mode="OBJECT")` only on your active object).
- Nodes by type: `next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")`; sockets by API name
  (`n.inputs["Base Color"]`), never by a localized UI label.
- Enums: read before set: `[i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]`;
  `scene.render.engine` under-reports: assign inside `try/except TypeError` (message lists valid ones).
- Operator signatures change between versions: `bpy.ops.<op>.get_rna_type().properties.keys()` first.
- Paths absolute and resolved (`Path(...).resolve()`), else renders land elsewhere (G-127).
- In-memory images (`images.new` + pixels): rows run bottom-up; save PNG to an absolute path,
  reload, `pack()`.
- Repo code live: `sys.path.insert(0, r"<repo>/<blender-tools>")`, import, `importlib.reload(mod)`;
  or `exec(open(r"<repo>/<blender-tools>/<push_script>.py").read())` with its input variables set.
- Before `bpy.data.collections.remove(parent)`, list its children: nested collections get unlinked
  from the scene; relink and re-check the viewport right after a purge.
- Output: aggregates (counts, bbox, min/max), never vertex lists; cap ~40 lines.

## Archive-before-replace
Rename the previous set (collections, objects, meshes, materials, images) with a suffix (`_iter12`),
hide it, then append the new collection from the headless scratch `.blend`. Use unique prefixes per
asset set; never match a bare shared prefix (e.g. `MRK_*`) that another asset also uses.
Keep the last accepted iteration hidden in the file for side-by-side regression checks.

## Sources
- https://raw.githubusercontent.com/ahujasid/mcp-for-blender/HEAD/README.md (13 tools, paid tools and costs, safe mode; read 2026-12-16)
- https://pypi.org/project/mcp-for-blender/ (2.6.7 latest, 2026-12)
- MCP for Blender server instructions (node lookup by type, enum reading, material colour on nodes)
- https://polyhaven.com/license ; https://sketchfab.com/licenses (verify licence per model page)
- https://docs.blender.org/api/current/bpy.types.Context.html#bpy.types.Context.temp_override
- Lessons harvested from a production Unity project (2026-11): live purge unlinking, flag-based idempotency, `look` and image empties
