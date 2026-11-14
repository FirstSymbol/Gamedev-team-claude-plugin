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

## Sources
- https://docs.blender.org/manual/en/latest/modeling/geometry_nodes/introduction.html (modifier, node group, geometry types; 5.3, 2026)
- https://docs.blender.org/manual/en/latest/modeling/geometry_nodes/instances.html (instances, Realize, 8 nested levels)
- https://docs.blender.org/api/current/bpy.types.NodeTreeInterface.html (new_socket; verify per version)
- https://studio.blender.org/training/geometry-nodes-from-scratch/ (Simon Thommes; theory videos free, scattering examples paid)
