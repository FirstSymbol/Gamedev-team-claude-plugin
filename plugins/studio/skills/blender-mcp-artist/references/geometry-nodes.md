# Geometry Nodes for kits and scatter (built by script, exported safely)
Read when: a kit piece needs parametric variants (lengths, openings, trims), a surface needs
scattered detail (rocks, debris, bolts, moss), or a node tree must be built or read by script.

## When GN, when plain Python
| Need | Use |
|---|---|
| One-off mesh from the generator script | Python/bmesh builders (deterministic, diffable) |
| Family of kit variants (wall 1/2/4 m, with/without door) | GN group with exposed inputs, baked to meshes per variant |
| Scatter detail baked into one static mesh (rubble pile, bolt rows) | GN Distribute + Instance + Realize, then apply |
| Scatter that Unity places at runtime (foliage, props on terrain) | GN to compute points, export transforms as data, not meshes |
| Artist-facing tool in the human's Blender | GN node tool (4.0+), only on request |
Generator scripts stay the source of truth: GN trees are created by the script, not hand-built and
saved in a `.blend`.

## Concepts that bite (Blender manual 5.3)
- A GN modifier runs a node group: Group Input → nodes → Group Output; modifiers chain in the stack.
- Instances reference geometry with their own transform; most nodes process each unique geometry once,
  not each instance - cheap, but every instance looks the same until realized.
- Realize Instances converts instances to real geometry (memory grows, later nodes run per copy).
- Only 8 nested instance levels render/display; deeper trees must be realized at the end.
- Fields evaluate per element in the context of the node they feed (position, normal, index); a field
  read in the wrong domain is interpolated silently - Capture/Store attributes deliberately.

## Build a scatter tree by script (4.x/5.x interface API; verify names per version)
```python
import bpy
ng = bpy.data.node_groups.get("GN_<KIT>_Scatter") or bpy.data.node_groups.new("GN_<KIT>_Scatter", "GeometryNodeTree")
ng.nodes.clear()
if not ng.interface.items_tree:
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
N = ng.nodes; L = ng.links
gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
dist = N.new("GeometryNodeDistributePointsOnFaces"); dist.distribute_method = "POISSON"
inst = N.new("GeometryNodeInstanceOnPoints"); col = N.new("GeometryNodeCollectionInfo")
real = N.new("GeometryNodeRealizeInstances"); join = N.new("GeometryNodeJoinGeometry")
col.inputs["Collection"].default_value = bpy.data.collections["<KIT>_ScatterSrc"]
col.inputs["Separate Children"].default_value = True; inst.inputs["Pick Instance"].default_value = True
dist.inputs["Seed"].default_value = 7                                   # fixed seed = deterministic
L.new(gi.outputs[0], dist.inputs["Mesh"]); L.new(dist.outputs["Points"], inst.inputs["Points"])
L.new(dist.outputs["Rotation"], inst.inputs["Rotation"]); L.new(col.outputs[0], inst.inputs["Instance"])
L.new(inst.outputs[0], real.inputs[0]); L.new(gi.outputs[0], join.inputs[0]); L.new(real.outputs[0], join.inputs[0])
L.new(join.outputs[0], go.inputs[0])
ob = bpy.data.objects["<KIT>_Floor"]; m = ob.modifiers.get("GN_Scatter") or ob.modifiers.new("GN_Scatter", "NODES")
m.node_group = ng
print([s.name for s in dist.inputs])                                   # Density/Distance Min names vary
```
- Look nodes up by `bl_idname` when reading an existing tree; socket names by printing `inputs` first.
- Expose parameters (density, seed, scale range) on the group interface and set them on the modifier
  per variant; record the values in the asset's metrics JSON.

## Build from a JSON spec (`gn_builder.py`, `studio:blender-mcp` scripts)
Cheaper and more reviewable than raw bpy; works for geometry, shader and compositor trees.
```json
{"name": "GN_Scatter", "tree": "geometry",
 "inputs": [["Geometry","GEOMETRY"], ["Density","FLOAT",10,{"min":0}], ["Seed","INT",7], ["Instance","OBJECT"]],
 "outputs": [["Geometry","GEOMETRY"]],
 "nodes": {"dist": ["GeometryNodeDistributePointsOnFaces", {"distribute_method":"POISSON"}],
           "obj":  ["GeometryNodeObjectInfo", {"transform_space":"RELATIVE"}],
           "inst": ["GeometryNodeInstanceOnPoints"], "join": ["GeometryNodeJoinGeometry"]},
 "links": [["in.Geometry","dist.Mesh"], ["in.Density","dist.Density"], ["in.Seed","dist.Seed"],
           ["in.Instance","obj.Object"], ["dist.Points","inst.Points"], ["obj.Geometry","inst.Instance"],
           ["dist.Rotation","inst.Rotation"], ["inst.Instances","join.Geometry"],
           ["in.Geometry","join.Geometry"], ["join.Geometry","out.Geometry"]]}
```
- Node entry = `[type, props, input defaults, item collections]`; socket refs `node.Socket` or
  `node.<index>`; `in`/`out` = group input/output; zones via `"pairs": [["rin","rout"]]` + 4th field
  `{"repeat_items": [["GEOMETRY","Geometry"]]}`.
- `--describe GeometryNodeDistributePointsOnFaces ...` first: socket names change per version.
  `--apply Obj --set Density=20 Seed=3 Mask=@paint_mask` (`@attr` feeds an input from an attribute);
  the result reports evaluated counts and node warnings.
- Builder sets props (`data_type`, `mode`) before links and links the ENABLED socket of a name.

## Version traps (5.x)
- 5.2: modifier inputs are `getattr(mod.properties.inputs, ident).value` (not `mod["Socket_2"]`);
  attribute input: `.type = "ATTRIBUTE"`, `.attribute_name`. Random Value has single dynamic
  `Min`/`Max`/`Value` sockets typed by `data_type`. 5.3: Realize Instances adds `Preserve Normals`
  (negative-scale instances) (verify per version).
- GN output loses smoothing: add Set Shade Smooth + the Smooth by Angle essentials group, or store
  `sharp_edge`. Primitive UVs are dropped unless stored (Store Named Attribute, Face Corner, 2D
  Vector, name `UVMap`).
- Zones: Repeat (iterate N), For Each Element (per lot/island), Simulation (bake before export);
  SDF grid nodes (`MeshToSDFGrid`, `SDFGridBoolean`, `SDFGridFillet`, `GridToMesh`) give smooth
  booleans/fillets inside GN - an alternative to our numpy SDF pipeline for small parts.
- Random Value fed by ID/Index + an exposed `Seed` keeps results stable when counts change.

## Kits with GN
- Grid and sizes come from the kit spec (`studio:environment-designer`, modular-kit): pivots on the grid
  corner, lengths in grid multiples, openings at spec sizes. Snap generated positions to the grid with
  Snap/Round math nodes; print the bbox per variant.
- One variant = one exported mesh: evaluate, apply (or `to_mesh` copy), name `SM_<Kit>_<Piece>_<Var>`,
  then UV/LOD as for any mesh. Trim UVs: generate UVs in GN (Store Named Attribute on the face corner
  domain, UV map type) or unwrap after applying (hard-surface.md trim rules).
- Kit seams: ends of modules must share an identical vertex ring (positions + normals) - check by
  comparing sorted end-ring coordinates of neighbours, < 0.1 mm.

## Exporting GN results
- FBX exports the evaluated mesh when modifiers are applied by the preset; instances are the risk:
  realize anything that must arrive as one mesh, and count vertices before/after export (verify: FBX
  exporter handling of GN instances is undocumented in the manual; test once per Blender version).
- Runtime scatter: read `depsgraph.object_instances` (`studio:blender-mcp`, bpy-performance), write
  `<asset>.scatter.json` (prefab id, position, rotation, scale) in Unity axes; unity-developer or
  technical-artist places prefabs with GPU instancing. Never ship 10k realized rocks inside one FBX.
- Named attributes meant for Unity (wear, AO mask) must become colour attributes or UVs before export;
  other GN attributes do not survive FBX.

## Beginner mistakes
- Random seed left at default per object → variants change when objects are renamed/reordered.
- Realize too early → every later node runs per copy; minutes instead of seconds.
- Scatter overlapping kit snap faces or walkable floors → collision and navmesh problems; mask by a
  vertex group/attribute and check the walkable area stays clear.
- Scale-random on instances without a minimum → microscopic rocks that only cost draw calls.

## Field and tool rules (Thommes, Erindale via scenario-labs; verified on 5.2.1)
- A field is a deferred question evaluated by the consuming node on its domain: coupled updates
  (position + velocity) go through ONE Capture Attribute, or the second reads the moved value.
- Domain changes interpolate and floats become Booleans by "> 0": a subdivided vertex-group selection
  bleeds; decide with Compare (epsilon) or Float to Integer. Prefer trait selections (position,
  normal, proximity, raycast) over index ones unless you generated the order.
- Simulation zones only when history matters; otherwise drive from Scene Time (scrubbable).
  For-each zones are a last resort (no acceleration structures): field outside, single value inside.
- Everything is object-local: world directions need Self Object → Object Info → Invert Matrix →
  Transform Direction.
- Reusable groups: every scene dependency and tweakable value is a Group Input; never hard-reference
  an object inside an asset.
- Traps: two Random Value nodes with the same seed are perfectly correlated (offset seeds); Random
  Value's implicit ID inside a for-each zone is silently wrong (wire the zone Index); simulation state
  not wired Input→Output resets each frame; Join output order is not link order; after setting a GN
  modifier input from Python call `ob.update_tag()`; `links.new` across trees returns None silently.

## Sources
- https://docs.blender.org/manual/en/latest/modeling/geometry_nodes/introduction.html (modifier, node group, geometry types; 5.3, 2026)
- https://docs.blender.org/manual/en/latest/modeling/geometry_nodes/instances.html (instances, Realize, 8 nested levels)
- https://docs.blender.org/api/current/bpy.types.NodeTreeInterface.html (new_socket; verify per version)
- https://studio.blender.org/training/geometry-nodes-from-scratch/ (Simon Thommes; theory videos free, scattering examples paid)
- https://github.com/EL4CTEO/blender-skills (MIT; gn_builder.py spec format, recipes verified on 5.2, 5.x API changes)
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-geometry-nodes: field/domain rules, verified traps)
