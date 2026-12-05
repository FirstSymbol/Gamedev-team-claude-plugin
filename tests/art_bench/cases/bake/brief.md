# Brief: bake (sci-fi wall panel, normal-map bake)

You are given a low-poly wall panel (`inputs/low.blend`, object `Low`: a 1.0 x 0.1 x 1.0 m box with a
small 4 mm chamfer, 44 tris, flat shaded, already UV-unwrapped: UV map `UVMap`, one island per face,
no overlaps). The front face (the -Y one, at y = -0.05) has the biggest texel density.

Your job: build the HIGH-poly detail version from the reference images and the table below, then bake a
tangent-space normal map of High onto Low. The score measures how well Low + your normal map reproduce
the detail of the true panel (the angular error of the decoded normals, not how the model looks).

- Conventions: metres, Z up, front = -Y, origin at the centre of the bottom face, transforms applied.
  Low and High must occupy the same space (High sits on top of Low; raised details stick out of the
  front plane y = -0.05, recesses go into it).
- Do not edit Low (geometry, UVs, shading). Do not add or change its UV map.

## Detail table (all in mm unless noted; also in `inputs/dims.json`)

| detail | what | numbers |
|---|---|---|
| border | chamfer on all 12 edges of the panel | 10 mm wide, single flat 45 deg bevel |
| grooves | 2 horizontal recessed grooves | z centres 0.78 m and 0.84 m, x from -0.40 to +0.40 m, 12 mm wide at the face, 5 mm deep, floor 6 mm wide (walls tapered, 3 mm run over 5 mm) |
| bolts | 4 hex bolts in the corners | centres (x, z) = (+-0.43, 0.07) and (+-0.43, 0.93) m, raised 8 mm, circumradius 22 mm at the face, walls tapered 3 mm, vertex pointing along X |
| emblem | 1 raised hexagon in the centre | centre (0, 0.5) m, raised 6 mm, circumradius 150 mm at the face, walls tapered 2.5 mm, vertex pointing along X |
| vent grid | 3 rows x 9 columns of recessed slots | row z = 0.14 / 0.19 / 0.24 m, column x = -0.32 ... +0.32 m every 0.08 m, slot 50 x 12 mm at the face, 5 mm deep, floor 44 x 6 mm |
| back, sides | flat | nothing but the border chamfer |

## Inputs

- `inputs/front_shaded.png` - orthographic front, 1024 px, 1000 px/m, centred on x = 0, z = 0.5 (shaded with a depth cue).
- `inputs/front_heightmap.png` - same framing, grey 128 = panel face, +12 levels per mm raised, -12 per mm recessed.
- `inputs/section_x0.png`, `inputs/section_x043.png` - side profile at x = 0 and through the right-hand bolts (scales in dims.json).
- `inputs/closeup_bolt.png`, `inputs/closeup_emblem.png` - oblique orthographic close-ups.

## Deliverables

- `out/high.blend` - one mesh object `High`, at most 2,000,000 triangles (modifiers evaluate to the real count).
- `out/normal.png` - 2048 x 2048 PNG, tangent-space normal map of High baked onto `Low` using Low's MikkTSpace
  tangents, OpenGL convention (green = +Y, up in UV space), 8 or 16 bit, with margin/padding around the islands.
- `out/preview.png` - a render or view (e.g. Low with the map applied next to High).

## Scoring (hidden grader)

Decodes your map at sample points of Low's front and side faces (with Low's own tangent basis) and compares
with the true panel's surface normal found by casting rays from Low (+-normal). Metrics: mean and p90
angular error, share of points off by more than 15 deg, errors next to UV island borders (seams) and map
padding, map validity (size, normalised vectors, blue channel), and a light check that High matches the panel
(bbox, surface distance). A DirectX (Y-) map or a wrong tangent basis shows up as a large error.
