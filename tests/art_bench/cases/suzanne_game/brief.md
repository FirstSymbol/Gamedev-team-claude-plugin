# Brief: suzanne_game

A cartoon monkey head for a game: brow ridge, two eye sockets with eyes, a muzzle with nostril
area, a pair of large flared ears at the sides, and a flat-ish back of the skull. It faces -Y.
You must build it from the views. Blender's built-in monkey primitive is off limits (using it,
or any generator that places it, disqualifies the run with score 0).

This is a hero asset: the face relief (sockets, rims, brow, nose, mouth) must survive in the game.
Decimating the sculpt to the triangle budget destroys it, so the pipeline is:
high-resolution sculpt (kept) -> retopology to the budget with loops -> normal map baked from the sculpt.

- Real size: about 0.265 m wide (X), 0.16 m deep (Y), 0.19 m tall (Z). Exact bbox in `inputs/dims.json`.
- Conventions: metres, Z up, front = -Y, origin at the bottom-centre of the bbox, transforms applied.
- Low (`Candidate`): <= 6000 triangles, quads >= 90 % before triangulation, UV-unwrapped, symmetric across
  X = 0, concentric edge loops around both eyes and the mouth (>= 2 each), no poles inside those loops.
- High (`High`): the sculpt, any density (it is judged for shape, not for triangles).
- Normal map: 2048x2048 PNG, tangent space, OpenGL (green = +Y), on Candidate's UVs, with margin.
- Views: `inputs/front_*.png`, `side_*.png`, `top_*.png` are orthographic at a known scale
  (see dims.json); `threequarter_shaded.png` helps with the brow, muzzle and ear depth.
- Deliver `out/high.blend`, `out/candidate.blend`, `out/normal.png` and `out/preview.png`.
- Scoring compares the low's shape, topology (quads, loops, poles, symmetry, UV), the normal map against a
  hidden target, and how the shaded low looks with the map.
