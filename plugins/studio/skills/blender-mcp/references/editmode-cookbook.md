# Edit-mode cookbook: box-modelling recipes with `polymodel`

Read when: you are about to model a prop, hard-surface part or stylised object and would otherwise write vertex
formulas. Human modellers build forms by chaining a few edit-mode tools; `scripts/polymodel.py` exposes those tools
as deterministic bmesh calls that return the new geometry, so each step is the next selection. Bevel/weighted-normal
numbers and booleans live in `hard-surface.md`; topology budgets and LOD in `modeling.md`; this file is the how-to-shape-it part.
Verified on Blender 5.2.5 headless (`tests/blender/test_polymodel.py`, 14 checks + 3 recipes below).

## Setup (every recipe)
```python
import sys; sys.path.insert(0, r"<plugin>/skills/blender-mcp/scripts")
import polymodel as pm
bm = pm.new_bm()                 # or pm.obj_bm(ob) to edit an existing object
...                              # steps below
pm.recalc_normals(bm); print(pm.report(bm))   # tris, quads, ngons, non_manifold, loose_*, volume (>0 = normals outward)
pm.bm_to_obj(bm, ob)             # writes the mesh and frees bm
```
Rules: local space; every op returns a `Geo` (`.faces .edges .verts`, extras `.side .rim .cut .ordered`) sorted by
position, so two runs give identical meshes (the test compares them). Selectors take plain Blender-space numbers:
`sel_faces(bm, normal=(0,0,1), angle=10, region=((lo),(hi)), where=lambda c: ..., material=i)`,
`sel_edges_by_angle(bm, 30)`, `edge_loop/edge_ring(bm, edge)`, `boundary_loops(bm[, faces])`, `grow/shrink`.
Same chain without Python: `polymodel.py -- --new Name --steps steps.json` (selectors `{"faces": {...}}`, saved names via `"as"`).

## Tool map (what a modeller presses -> call)
| Edit-mode tool | polymodel | Typical numbers |
|---|---|---|
| Extrude (E), individual | `extrude_faces(bm, faces, offset=, individual=)`, `extrude_edges` | negative offset cuts in; first push = 1-2 % of the part size for panels |
| Inset (I) | `inset(bm, faces, thickness, depth, individual)` | thickness 2-8 % of the face's short side; depth +/- 0.3-1 x thickness |
| Bevel (Ctrl+B) | `bevel_edges(bm, edges, width, segments, profile)`, `bevel_verts` | width 0.5-2 % of the longest dimension; segments 2 (game), 3-4 (hero); profile 0.5 |
| Loop cut (Ctrl+R) | `loop_cut(bm, edge, cuts, slide)` | cuts 1 for a belt, 2 for a support pair; slide -1..1 |
| Knife / Bisect | `knife_plane(bm, co, normal, clear=)` | plane through a part boundary, then work on `.cut` |
| Bridge Edge Loops | `bridge(bm, a, b, cuts, twist)` | loops same vertex count; cuts 2-4 for a curved handle |
| Spin / Screw | `spin(bm, edges, axis, angle_deg, steps)`, `screw(...)` | steps 16 (props) - 32 (round hero); 360 closes and merges the seam |
| Merge by distance | `merge_by_distance(bm, dist=1e-4)` | after spin/array/mirror |
| Dissolve | `dissolve_edges/verts`, `dissolve_limited(bm, 1-5)` | limited 1 deg for coplanar clean-up, 5 deg after booleans |
| Grid Fill | `grid_fill(bm, loop)` | EVEN vertex count; rebuilds `bm` (re-select afterwards) |
| Fill / Fill holes | `fill(bm, loop)` (n-gon), `fill_holes(bm, sides=4)` | n-gon only for flat caps |
| Subdivide | `subdivide(bm, edges, cuts, smooth)` | |
| Edge/vertex slide | `edge_slide(bm, edges, factor, toward)` | factor 0.1-0.5 of the side edge |
| Poke, Split, Solidify | `poke`, `split`, `solidify(bm, faces, t)` | solidify thickness 1-3 % of size |
| Mirror / Symmetrize | `symmetrize(bm, "X", positive=)` | cut the mesh on the axis plane first (`knife_plane`) |
| Array | `array(bm, geom, count, offset)` | then `merge_by_distance` if ends touch |
| Sharp / seam / crease / bevel weight | `mark(bm, edges, sharp=, seam=, crease=, bevel_weight=)` | sharp on bevel limit edges |
| Triangulate (last) | `triangulate(bm)`; `to_quads` reverses | only for export / bakes |

## 1. Box-modelling workflow (blockout -> detail)
Order humans use, and the one that keeps quads: **block out with a cube, cut loops where the form changes, extrude
parts out of faces, inset to define panels, bevel, add support loops last.**
```python
bm = pm.new_bm(); pm.cube(bm, (0.5, 0.5, 0.06), center=(0, 0, 0.45))          # seat slab
for t in (-0.15, 0.15):                                                       # cuts that define the leg squares
    pm.knife_plane(bm, (t, 0, 0), (1, 0, 0)); pm.knife_plane(bm, (0, t, 0), (0, 1, 0))
legs = pm.sel_faces(bm, normal=(0, 0, -1), where=lambda c: abs(c.x) > .15 and abs(c.y) > .15)
pm.extrude_faces(bm, legs.faces, offset=0.42, individual=True)                # 4 legs
back = pm.sel_faces(bm, normal=(0, 0, 1), where=lambda c: c.y > .15)
pm.extrude_faces(bm, back.faces, offset=0.45)                                 # one backrest from 3 faces
pm.dissolve_limited(bm, 1.0)
pm.bevel_edges(bm, pm.sel_edges_by_angle(bm, 50).edges, width=0.008, segments=2)
pm.recalc_normals(bm)                                                         # = recipe_chair in the test
```
- Cut with `knife_plane` when you want an exact position (it cuts the whole mesh); use `loop_cut` on an `edge_ring` when you
  want a belt through one ring only. A loop cut on a cube vertical edge: `loop_cut(bm, e, cuts=1)` -> 10 faces.
- Extrude **individual** for legs/studs (each face its own limb); extrude **as a region** for one connected part.
- Chair numbers that read well: leg = 20 % of seat width, seat 6-12 % of seat width thick, bevel 1.5 % of seat width.
- Support loops: put them at 0.5-1x the bevel width inside the flat area so shading stays hard on the flat; with
  `bevel_edges` the bevel itself is the support loop, so skip extra loops unless you subdivide later.
- Pitfall: `extrude_face_region` keeps the source faces; `extrude_faces` removes them (otherwise internal faces,
  non-manifold 4 on a cube).

## 2. Panel lines and vents
Inset a face, push the inset face in (negative extrude), bevel the rim: the three-step panel.
```python
bm = pm.new_bm(); pm.cube(bm, (2.0, 1.0, 0.1))
for x in (-0.6, -0.3, 0.0, 0.3, 0.6): pm.knife_plane(bm, (x, 0, 0), (1, 0, 0))   # strips
vent = pm.sel_faces(bm, normal=(0, 0, 1), where=lambda c: abs(c.x) < .75 and round(c.x/0.3 + .5) % 2 == 0)
slots = pm.inset(bm, vent.faces, thickness=0.03, individual=True)
pm.extrude_faces(bm, slots.faces, offset=-0.04, individual=True)              # slots 40 % of the slab depth
pm.bevel_edges(bm, pm.sel_edges_by_angle(bm, 60).edges, width=0.008, segments=2)
```
- Panel gap = inset thickness 1-2 % of the part, depth about equal; vents: slot width 2-3x the bar between slots.
- Use `individual=True` on inset when faces are neighbours that should stay separate slots; without it they merge into one recess.
- Pitfall: negative extrude deeper than the slab thickness pokes through; keep depth < 60 % of the thickness.
- Boundary of a recess: `sel_edges_by_angle(bm, 60)` picks both the slot rim and the slab outline; bevel them together.

## 3. Bolts and rivets
Cylinder (8-12 sides), bevel the cap edge, place on the surface. Never mesh threads; a bevelled cylinder + normal map is enough.
```python
b = pm.cylinder(bm, radius=0.05, depth=0.04, segments=8, center=(sx, sy, 0.06))
pm.bevel_edges(bm, [e for e in bm.edges if all(v.co.z > 0.075 and abs(v.co.x-sx) < .06 and abs(v.co.y-sy) < .06 for v in e.verts)],
               width=0.01, segments=2)
```
- Head radius 2-3 % of the part's long side; head height 40-60 % of radius; bevel 20 % of radius.
- Hex bolt: `cylinder(segments=6)` then `inset` the top (0.2 r) and `extrude_faces(-0.3 * depth)` for the socket.
- Many bolts: build one, `array` it, or duplicate by loop; sink the base 10 % into the surface so there is no gap (no weld needed).
- `bevel_verts` on a cap ring gives a chamfered rivet dome (width 30 % of radius, segments 2).

## 4. Handles, pipes, bridges
Extrude two stubs from the body, delete the stub caps, bridge the two open loops, bend the middle.
```python
for z0, z1 in ((0.58, 0.78), (0.03, 0.22)):                                   # mug handle ends
    f = pm.sel_faces(bm, normal=(1, 0, 0), angle=25, region=((0.3, -0.1, z0), (0.5, 0.1, z1)))
    caps.append(pm.extrude_faces(bm, f.faces, offset=0.12).faces)
pm.delete(bm, [f for c in caps for f in c], "FACES")                          # FACES, not FACES_ONLY (see pitfalls)
top, bot = sorted([l for l in pm.boundary_loops(bm) if len(l.edges) == 6], key=lambda g: -pm._key(g.edges[0])[0])
pm.bridge(bm, bot, top, cuts=4)
pm.transform(bm, pm.sel_verts(bm, where=lambda c: c.x > .45 and .25 < c.z < .6).verts, move=(0.12, 0, 0), pivot=(0, 0, 0))
pm.recalc_normals(bm)
```
- Both loops must have the same vertex count. Handle cross-section = 2x2 faces region -> 8 verts; here 2x1 -> 6.
- Twisted strip (an hourglass in the middle): rerun with `twist=` 1..n-1 until the quads run parallel.
- Curved pipe: `cuts` 4-8, then move the middle rings with `transform(..., pivot=)` or use `spin` on the profile for a true arc.
- Handle thickness 30-45 % of the wall height it bridges; stub length 25-35 % of the body radius.

## 5. Lathe forms (vases, mugs, bottles, wheels)
One profile in the XZ plane, `spin` around Z. This is the highest-value shortcut: 6 points make a mug.
```python
pts = [(0,0,0),(0.4,0,0),(0.4,0,0.8),(0.36,0,0.8),(0.36,0,0.06),(0,0,0.06)]   # outer wall, rim, inner wall, floor
vs = [bm.verts.new(p) for p in pts]; es = [bm.edges.new((vs[i], vs[i+1])) for i in range(5)]
pm.spin(bm, es, axis=(0, 0, 1), steps=24); pm.recalc_normals(bm)             # closed, manifold, poles on the axis
```
- Wall thickness 8-12 % of the radius for ceramics; profile points where the curvature changes, not evenly spaced.
- Start and end the profile **on the axis** (x = 0) to close the solid; leave the axis ends off to make an open tube.
- Spin with `steps` 16 for props, 24-32 hero; remember a 360 spin merges the seam and drops axis-collapsed wires itself.
- Normals come out inside or outside depending on profile direction: always `recalc_normals`.
- Banding for the handle: `knife_plane(bm, (0,0,z), (0,0,1))` at the z-range edges so wall faces align with the extrude.
- Screw threads/springs: `screw(bm, [edge], turns=2, height=1, steps=12)`, then `merge_by_distance` only if the ends meet.

## 6. Tyres and treads
Spin the tyre profile (sidewall + crown), then build the tread block once and repeat it.
- Profile: 10-14 points, crown flat 60 % of the width, shoulder radius 25 %; `spin(steps=32)`.
- Tread block: select crown faces by `sel_faces(bm, normal=(0,0,1), region=...)`, `inset(..., individual=True)`, `extrude_faces(+0.015 * radius)`; on a circular crown do this on one segment (a face column), then `array` a copy rotated with `transform(rotate_deg=...)`.
- Cheaper: carve the groove with `loop_cut` rings across the crown + `extrude_faces(-)` of alternate rings, no array at all.
- Verify with `report`: 0 non-manifold after the final `merge_by_distance(dist=1e-4)`.

## 7. Holes in curved surfaces
Knife the plane through the hole, delete the disc, then close with a grid fill or turn the rim into a collar.
```python
cut = pm.knife_plane(bm, (0, 0, z0), (0, 0, 1))                               # ring around the surface, .cut = edges
pm.delete(bm, pm.sel_faces(bm, where=lambda c: dist(c) < r), "FACES")         # punch the hole
rim = pm.boundary_loops(bm)[0]
pm.extrude_edges(bm, rim, vector=(0, 0, -0.02))                               # lip; then bevel or scale the new loop
# to close a window instead: pm.grid_fill(bm, rim)  (loop vertex count must be even; re-select afterwards)
```
- Hole loop = 8, 12, 16 or 24 verts so a grid fill (even) and the later bevel stay quad-only.
- Support loops: second ring at 1-1.5 x bevel width outside the hole; cheaper than bevel segments on a curved surface.
- `grid_fill` on an odd loop raises; `fill_holes(bm, sides=4)` closes small 3-4 edge holes with tris/quads; `fill(bm, loop)` makes one n-gon (flat caps only).
- Pole placement: five-edge poles at hole corners are fine; keep them out of high-curvature shoulders.

## 8. Topology hygiene
- Quads first. Check with `report(bm)`: `ngons` should be 0 on deforming parts; flat panels and caps may keep n-gons that you triangulate at export.
- Cleanup order after tool work: `merge_by_distance` -> `dissolve_limited(1-5)` -> fix poles -> `recalc_normals` -> `triangulate` (last, never before bevel or subdivision).
- Edge flow: loops follow form changes and surround holes; supports on both sides of a hard edge, never one.
- Poles: allowed (3 or 5 valence) on flat areas and at the end of a spin; avoid on silhouettes.
- N-gon dissolve left by booleans or insets: `dissolve_limited` then re-bevel; tris from a bevel corner stay (8 on a cube is correct).
- Shading: bevel + weighted normals or sharp marks (`mark(bm, edges, sharp=True)`), see `hard-surface.md`.

## Pitfalls seen while building the library (verified 5.2.5)
- Inverted normals appear after spin, bridge and mirror; call `recalc_normals` at the end (`report()["volume"] < 0` = inside out).
- `bmesh.ops.grid_fill` returns no faces headless; `pm.grid_fill` uses the operator on a temp mesh and **invalidates elements you hold**.
- `bmesh.ops.extrude_face_region` leaves the originals; `bmesh.ops.poke` centre mode is `MEAN|MEAN_WEIGHTED|BOUNDS` (not MEDIAN).
- `delete(..., "FACES_ONLY")` leaves wire edges between deleted neighbouring faces (loose_edges, non_manifold); use `"FACES"`.
- Python wrapper identity and `.tag` flags do not survive bmesh ops: new geometry is found by position; never hold elements across `grid_fill`.
- Bevel overlap: `clamp=True` keeps neighbours from crossing; widths above half the shortest adjacent edge are clamped, so check the visual.
- A single-edge `split` on a closed mesh does nothing; split a loop or two adjacent edges.
- Symmetrize needs a cut on the axis plane; keep the half you want with `positive=`.
- Chain results, not indices: edge/face indices change after every op; the JSON runner exposes `"as"` names for that reason.

## Sources
- Blender Python API, `bmesh.ops` (extrude_face_region, inset_region, bevel, bridge_loops, subdivide_edges, bisect_plane, spin, dissolve_limit, symmetrize): https://docs.blender.org/api/current/bmesh.ops.html
- Blender manual, Mesh editing tools (Extrude, Inset, Bevel, Loop Cut, Bridge Edge Loops, Grid Fill, Dissolve, Spin, Screw): https://docs.blender.org/manual/en/latest/modeling/meshes/editing/index.html
- Blender manual, Bevel and Weighted Normal modifier workflow: https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/bevel.html
- Polycount wiki, Edge loops and Topology (edge flow, poles, support loops): http://wiki.polycount.com/wiki/Edge_Loop
- Measured here: `tests/blender/test_polymodel.py` (Blender 5.2.5, headless, 3 recipes + preview `polymodel_demo.png`).
