# Modifier cookbook: forms -> stacks -> copy-ready bpy (Blender 5.2)
Read when: you are about to hand-write bmesh/vertex loops for a form. Reach for a modifier first.
Every snippet below is executed headless by `tests/blender/test_modifier_recipes.py` (API drift check).
Unsure of a property or enum name: run `scripts/api_index.py` (`--filter modifiers`) instead of recalling.
Technique choice stays in blender-mcp-artist `references/modeling.md`; hard-surface edge rules in `hard-surface.md`.
Snippet contract: first line `# recipe: <id> | input: <kind>`; `ob = bpy.context.active_object` is the input.

| Form | Stack (order matters) | When not to use |
|---|---|---|
| Lathe: vase, column, bottle, wheel | profile polyline -> Screw | non-round parts; profile crossing the axis |
| Symmetric organic blockout | half mesh -> Mirror -> Subsurf -> Remesh VOXEL -> Smooth | UV-ed meshes (Remesh drops UVs); asymmetric poses |
| Shell, cloth, thin wall, armor plate | open sheet -> Solidify | closed volumes (use Boolean or inset) |
| Chain, cable, fence, rail | one link -> Array (FIT_CURVE/FIT_LENGTH) -> Curve | rigid parts that must not bend; use Array alone |
| Panel cuts, vents, holes | Boolean EXACT -> Bevel ANGLE -> Weighted Normal | organic shapes; > ~10 cutters live (apply in steps) |
| Rock, cliff, terrain breakup | Remesh VOXEL -> Displace(texture) -> Decimate | hero props needing authored silhouette |
| Retopo / fit low mesh to a sculpt | low mesh -> Shrinkwrap | target with holes/thin shells |
| Detail sculpt base | low mesh -> Multires (subdivide) -> sculpt -> reshape | meshes with n-gons/tri poles you need kept |
| Bend, twist, taper | Simple Deform (needs edge loops along the axis) | when a Lattice gives local control |
| Local free-form warp | Lattice | long shapes: use Curve |
| Scatter + variants | Geometry Nodes: Distribute -> Instance -> Realize | few hand-placed props |
| Cleanup | Weld -> Decimate (DISSOLVE/COLLAPSE) -> Triangulate (export only) | meshes with UV seams you must keep: Weld and Collapse move seam verts |

General rules:
- Stack order = evaluation order. Mirror/Array first, Subsurf/Remesh next, deformers (Curve, Simple Deform, Lattice, Shrinkwrap) after topology, Weighted Normal last (Triangulate after it).
- Keep live while iterating; apply (or bake with `new_from_object`, last recipe) before UV, bake, LOD or FBX. Modifier names are the handle: `ob.modifiers["Name"]`.
- Real-world scale first: thickness, width, voxel_size are metres at scale 1 (apply scale, `scene_audit.py`).
- After applying run `qa_check.py --profile game` (rule 14 of SKILL.md).

## Lathe (Screw)
Profile: an open polyline in the XZ plane, x >= 0, first/last vertices on the axis (x = 0) for a closed solid.
```python
# recipe: lathe | input: profile
import bpy, math
ob = bpy.context.active_object
m = ob.modifiers.new("Lathe", 'SCREW')
m.axis, m.angle, m.steps, m.render_steps = 'Z', math.tau, 24, 24
m.use_merge_vertices, m.merge_threshold = True, 0.0005   # welds the seam and the axis poles
m.use_normal_calculate = True                              # outward normals; if inside out: use_normal_flip = True
m.use_smooth_shade = True
```
Keep live to tune `steps` (game: 12-24); apply once. Pitfalls: no merge = open seam and doubled axis verts; angle < tau leaves an open wedge; the axis is the object's LOCAL axis through its origin; `screw_offset` makes a spiral, keep 0.

## Symmetric organic blockout (Mirror + Subsurf + Remesh + Smooth)
Model one half open at x = 0.
```python
# recipe: organic | input: halfbox
import bpy
ob = bpy.context.active_object
mir = ob.modifiers.new("Mirror", 'MIRROR')
mir.use_axis[0] = True
mir.use_clip, mir.use_mirror_merge, mir.merge_threshold = True, True, 0.001
sub = ob.modifiers.new("Subsurf", 'SUBSURF'); sub.levels = sub.render_levels = 2
rem = ob.modifiers.new("Voxel", 'REMESH')
rem.mode, rem.voxel_size, rem.use_smooth_shade = 'VOXEL', 0.06, True
sm = ob.modifiers.new("Relax", 'SMOOTH'); sm.factor, sm.iterations = 0.5, 4
```
Apply Mirror early (before Remesh) if you need to sculpt across the middle. Pitfalls: Remesh destroys UVs and vertex groups (unwrap after, `uv_pack.py`); `voxel_size` below ~1/200 of the object size explodes (a 2 m body at 0.01 = millions of verts); `use_clip` stops centre verts leaving x = 0 only while editing, not in the stack result; Corrective Smooth (`CORRECTIVE_SMOOTH`, `rest_source='ORCO'`) only works on same-topology deform stacks (armature work), not after Remesh.

## Shells, cloth, thin walls (Solidify)
```python
# recipe: shell | input: sheet
import bpy
ob = bpy.context.active_object
s = ob.modifiers.new("Wall", 'SOLIDIFY')
s.solidify_mode = 'EXTRUDE'
s.thickness, s.offset = 0.03, -1.0        # offset -1 = inward of normals, 0 = centred, 1 = outward
s.use_even_offset, s.use_quality_normals, s.use_rim = True, True, True
```
Tune: `use_even_offset` keeps wall thickness on slopes; `thickness_clamp` + `use_thickness_angle_clamp` stop self-intersection at tight bends; `material_offset_rim` gives the rim its own slot. Pitfalls: normals must face the visible side first (offset sign depends on it); thin cloth under 1 cm shows z-fight with the body, offset outward 2 mm (`garment.py` does this from a body); `NON_MANIFOLD` mode is for messy sheets only.

## Chains, cables, fences (Array + Curve)
Link/post origin at its start, length along local +X. One recipe per length mode.
```python
# recipe: chain | input: link
import bpy
ob = bpy.context.active_object
cu = bpy.data.curves.new("Path", 'CURVE'); cu.dimensions = '3D'
sp = cu.splines.new('POLY'); sp.points.add(2)
for p, xyz in zip(sp.points, [(0, 0, 0), (3, 1, 0), (6, 0, 0)]):
    p.co = (*xyz, 1.0)
path = bpy.data.objects.new("Path", cu); bpy.context.collection.objects.link(path)
a = ob.modifiers.new("Chain", 'ARRAY')
a.fit_type, a.curve = 'FIT_CURVE', path
a.use_relative_offset, a.relative_offset_displace = True, (0.9, 0, 0)   # < 1 overlaps so links touch
a.use_merge_vertices, a.merge_threshold = True, 0.001
c = ob.modifiers.new("Follow", 'CURVE'); c.object, c.deform_axis = path, 'POS_X'
```
```python
# recipe: fence | input: link
import bpy
ob = bpy.context.active_object
a = ob.modifiers.new("Rail", 'ARRAY')
a.fit_type, a.fit_length = 'FIT_LENGTH', 3.0              # measured: 3 m / 1 m link = 4 copies (last starts AT fit_length)
a.use_relative_offset, a.relative_offset_displace = True, (1.0, 0, 0)
a.use_merge_vertices, a.merge_threshold = True, 0.001
```
Pitfalls: relative offset is a fraction of the object's bounding box, constant offset (`use_constant_offset`) is metres, both add; `FIT_CURVE` needs the curve (spline length), the Curve modifier then bends the result: object origin at the curve origin or it shifts; Array is before Curve; dense links need `use_merge_vertices` or a visible seam; `start_cap`/`end_cap` take posts for fences. Link count appears only after evaluation.

## Panels and hard-surface cuts (Boolean + Bevel + Weighted Normal)
```python
# recipe: hardsurface | input: cube
import bpy, math
ob = bpy.context.active_object
bpy.ops.mesh.primitive_cylinder_add(radius=0.4, depth=3.0, location=(0.3, 0, 0))   # longer than the body: no coplanar faces
cut = bpy.context.active_object; cut.display_type = 'WIRE'; cut.hide_render = True
bpy.context.view_layer.objects.active = ob
b = ob.modifiers.new("Cut", 'BOOLEAN')
b.object, b.operation, b.solver = cut, 'DIFFERENCE', 'EXACT'
bv = ob.modifiers.new("Bevel", 'BEVEL')
bv.limit_method, bv.angle_limit = 'ANGLE', math.radians(30)
bv.width, bv.segments, bv.miter_outer, bv.harden_normals = 0.02, 2, 'MITER_ARC', True
ob.data.shade_smooth()                                        # Weighted Normal needs smooth shading
wn = ob.modifiers.new("WeightedNormal", 'WEIGHTED_NORMAL'); wn.keep_sharp = True
```
Same stack with presets, several cutters, apply and report: `scripts/apply_stack.py --preset midpoly --cutters ...` (hard-surface.md has the numbers). Pitfalls: coplanar cutter faces leave slivers: overshoot every face by >= 1 mm; `MANIFOLD` is faster but needs closed manifold operands; `use_self` only for self-intersecting inputs; Bevel `width` ~1% of the largest dimension; keep cutters out of the export (delete or `hide_render`); do not Weighted-Normal a mesh you will decimate after.

## Rocks, cliffs, terrain breakup (Remesh + Displace + Decimate)
```python
# recipe: rock | input: ico
import bpy
ob = bpy.context.active_object
tex = bpy.data.textures.new("RockNoise", 'CLOUDS'); tex.noise_scale, tex.noise_depth = 0.5, 3
r = ob.modifiers.new("Voxel", 'REMESH'); r.mode, r.voxel_size = 'VOXEL', 0.08
d = ob.modifiers.new("Break", 'DISPLACE')
d.texture, d.texture_coords, d.direction = tex, 'LOCAL', 'NORMAL'
d.strength, d.mid_level = 0.35, 0.5
dc = ob.modifiers.new("Budget", 'DECIMATE'); dc.decimate_type, dc.ratio = 'COLLAPSE', 0.25
ob.data.shade_flat()
```
Tune: `strength` 10-25% of the radius; `noise_scale` small = fine grit; add a second Displace with a bigger scale for large masses. Pitfalls: Displace needs vertex density first (Remesh or Subsurf before it); `mid_level` 0.5 keeps volume; Decimate `COLLAPSE` ignores UVs (unwrap afterwards); texture coords `LOCAL` move with the object; for tiling terrain use `terrain.py`.

## Retopo projection (Shrinkwrap)
```python
# recipe: retopo | input: sheet
import bpy
ob = bpy.context.active_object
ob.location.z = 1.5
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1.0)       # the high-poly target
hi = bpy.context.active_object; bpy.context.view_layer.objects.active = ob
w = ob.modifiers.new("Wrap", 'SHRINKWRAP')
w.target, w.wrap_method, w.wrap_mode, w.offset = hi, 'TARGET_PROJECT', 'ON_SURFACE', 0.0
```
```python
# recipe: retopo_project | input: sheet
import bpy
ob = bpy.context.active_object
ob.location.z = 1.5
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1.0)
hi = bpy.context.active_object; bpy.context.view_layer.objects.active = ob
w = ob.modifiers.new("Wrap", 'SHRINKWRAP')
w.target, w.wrap_method = hi, 'PROJECT'
w.use_project_z, w.use_negative_direction, w.use_positive_direction = True, True, False
```
`TARGET_PROJECT` keeps vertex spacing (best for retopo); `NEAREST_SURFACEPOINT` snaps to the closest point (can slide); `PROJECT` along an axis. Pitfalls: `PROJECT` with no direction flags does nothing; vertices missing the target stay put; `offset` > 0 only with `ON_SURFACE`/`OUTSIDE`; apply before export; for whole-mesh automatic retopo use `auto_retopo.py`.

## Detail sculpt base (Multires)
```python
# recipe: multires | input: cube
import bpy
ob = bpy.context.active_object
bpy.context.view_layer.objects.active = ob
m = ob.modifiers.new("Multires", 'MULTIRES')
for _ in range(3):
    bpy.ops.object.multires_subdivide(modifier=m.name, mode='CATMULL_CLARK')
m.levels = m.sculpt_levels = m.render_levels = 3
```
Detail workflow: subdivide, duplicate and apply the duplicate as the dense sculpt (`sculpt_brush.py` needs dense applied geometry), then bring it back to the low mesh with reshape (keep the `reshape` recipe below):
```python
# recipe: multires_reshape | input: cube
import bpy
ob = bpy.context.active_object
m = ob.modifiers.new("Multires", 'MULTIRES')
for _ in range(2):
    bpy.ops.object.multires_subdivide(modifier=m.name, mode='CATMULL_CLARK')
dg = bpy.context.evaluated_depsgraph_get()
me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))     # same topology as the top level
for v in me.vertices:
    v.co.z += 0.2 * (v.co.x > 0)                               # stand-in for sculpt_brush.py output
tgt = bpy.data.objects.new("Sculpt", me); bpy.context.collection.objects.link(tgt)
bpy.ops.object.select_all(action='DESELECT')
tgt.select_set(True); ob.select_set(True); bpy.context.view_layer.objects.active = ob
bpy.ops.object.multires_reshape(modifier=m.name)               # copies tgt coordinates into ob's displacement
```
Pitfalls: the target must have exactly the same topology as the Multires level; the base mesh needs quads (tris/n-gons shade badly after Catmull-Clark); subdividing again after sculpting loses nothing, applying the base (`multires_base_apply`) can; bake normals from the top level (`bake_maps.py`) rather than shipping it.

## Bend and warp (Simple Deform, Lattice)
```python
# recipe: bend | input: tallbox
import bpy, math
ob = bpy.context.active_object
d = ob.modifiers.new("Bend", 'SIMPLE_DEFORM')
d.deform_method, d.deform_axis = 'BEND', 'Z'
d.angle = math.radians(45)             # BEND/TWIST use angle; TAPER/STRETCH use factor
d.limits = (0.0, 1.0)                  # fraction of the bound box that deforms
```
```python
# recipe: lattice | input: tallbox
import bpy
ob = bpy.context.active_object
ld = bpy.data.lattices.new("Lat"); ld.points_u, ld.points_v, ld.points_w = 2, 2, 3
lat = bpy.data.objects.new("Lat", ld); bpy.context.collection.objects.link(lat)
lat.location, lat.scale = ob.location, ob.dimensions                  # lattice spans the bounding box
for p in ld.points:
    if p.co_deform.z > 0.2:
        p.co_deform.x += 0.5               # lattice units, scaled by lat.scale
m = ob.modifiers.new("Warp", 'LATTICE'); m.object = lat
```
Pitfalls: both need edge loops across the deform direction (cut loops first); `deform_axis` is the bend axis, so a vertical pole bends around X or Y of its own origin, set the origin at the base; Lattice and Simple Deform work in object space and scale (apply scale first); a lattice moved or rotated after binding warps differently.

## Scatter and variants (Geometry Nodes)
Built by script; `gn_builder.py --spec` does the same from JSON (and `--describe <NodeIdName>` prints sockets).
```python
# recipe: scatter | input: sheet
import bpy
ground = bpy.context.active_object
bpy.ops.mesh.primitive_cone_add(radius1=0.1, depth=0.4); src = bpy.context.active_object
src.hide_render = True; bpy.context.view_layer.objects.active = ground
ng = bpy.data.node_groups.new("Scatter", 'GeometryNodeTree')
ng.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
nd, ln = ng.nodes, ng.links
def sock(node, name, out=False):   # by name: identifiers differ between Random Value data types
    return next(s for s in (node.outputs if out else node.inputs) if s.name == name and s.enabled)
gin, gout = nd.new('NodeGroupInput'), nd.new('NodeGroupOutput')
dist = nd.new('GeometryNodeDistributePointsOnFaces'); dist.distribute_method = 'RANDOM'
dist.inputs['Density'].default_value = 40.0
oi = nd.new('GeometryNodeObjectInfo'); oi.inputs['Object'].default_value = src
oi.inputs['As Instance'].default_value = True
rv = nd.new('FunctionNodeRandomValue'); rv.data_type = 'FLOAT'
sock(rv, 'Min').default_value, sock(rv, 'Max').default_value = 0.6, 1.4
sc = nd.new('ShaderNodeCombineXYZ')
iop = nd.new('GeometryNodeInstanceOnPoints')
real = nd.new('GeometryNodeRealizeInstances'); join = nd.new('GeometryNodeJoinGeometry')
for a, b in [(gin.outputs[0], dist.inputs['Mesh']), (gin.outputs[0], join.inputs[0]),
             (dist.outputs['Points'], iop.inputs['Points']), (dist.outputs['Rotation'], iop.inputs['Rotation']),
             (oi.outputs['Geometry'], iop.inputs['Instance']),
             (sock(rv, 'Value', True), sc.inputs['X']), (sock(rv, 'Value', True), sc.inputs['Y']),
             (sock(rv, 'Value', True), sc.inputs['Z']), (sc.outputs['Vector'], iop.inputs['Scale']),
             (iop.outputs['Instances'], real.inputs['Geometry']), (real.outputs['Geometry'], join.inputs[0]),
             (join.outputs['Geometry'], gout.inputs[0])]:
    ln.new(a, b)
mod = ground.modifiers.new("Scatter", 'NODES'); mod.node_group = ng
```
For several variants: Collection Info (Separate Children, Reset Children) with `Pick Instance`, or Random Value INT into `Instance Index`. Pitfalls: links across node trees silently do nothing; keep Realize only for export (instances stay light in the viewport and in Unity as GPU-instanced prefabs, so for Unity prefer `scatter.py` with kept instances); two Random Value nodes with equal seed correlate: offset `Seed`; set group inputs via `mod.properties.inputs.<id>.value` then `ob.update_tag()` (api-changes-5x.md); the one-Join-input trick above keeps the ground mesh.

## Cleanup (Weld, Decimate, Triangulate)
```python
# recipe: weld | input: dupcube
import bpy
ob = bpy.context.active_object
w = ob.modifiers.new("Weld", 'WELD'); w.mode, w.merge_threshold = 'ALL', 0.0001
```
```python
# recipe: planar | input: tallbox
import bpy, math
ob = bpy.context.active_object
d = ob.modifiers.new("Planar", 'DECIMATE'); d.decimate_type = 'DISSOLVE'
d.angle_limit, d.delimit = math.radians(5), {'UV', 'SHARP'}
```
```python
# recipe: collapse | input: ico
import bpy
ob = bpy.context.active_object
d = ob.modifiers.new("Collapse", 'DECIMATE'); d.decimate_type = 'COLLAPSE'
d.ratio, d.use_symmetry, d.symmetry_axis = 0.3, True, 'X'
```
```python
# recipe: triangulate | input: cube
import bpy
ob = bpy.context.active_object
t = ob.modifiers.new("Tris", 'TRIANGULATE')
t.quad_method, t.ngon_method, t.min_vertices, t.keep_custom_normals = 'BEAUTY', 'BEAUTY', 4, True
```
Pitfalls: Weld `ALL` merges any close pair (can fuse thin walls); threshold above the smallest feature collapses it; `DISSOLVE` leaves n-gons (Triangulate or inspect); `COLLAPSE` ratio is faces, use `make_lods.py` for a LOD chain; Triangulate last, only for export-matched counts (Unity triangulates anyway, so keep quads in the source `.blend`).

## Apply a stack (bake the result)
```python
# recipe: apply | input: cube
import bpy
ob = bpy.context.active_object
ob.modifiers.new("Bevel", 'BEVEL').width = 0.05
dg = bpy.context.evaluated_depsgraph_get()
new = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
old = ob.data
ob.data = new; ob.modifiers.clear()
bpy.data.meshes.remove(old)
```
Prefer this over `bpy.ops.object.modifier_apply` (no context needed; fails on shape keys and multi-user data: make single user first). Name the baked mesh, archive the old one with `_prev` when other objects use it (SKILL.md rule 7).

## Sources
- https://docs.blender.org/api/current/bpy.types.Modifier.html (every modifier class and property)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/index.html
- https://docs.blender.org/api/current/bpy.types.NodesModifier.html and `scripts/gn_builder.py --describe`
- Verified by `tests/blender/test_modifier_recipes.py` on Blender 5.2.5 LTS; names cross-checked with `scripts/api_index.py`
