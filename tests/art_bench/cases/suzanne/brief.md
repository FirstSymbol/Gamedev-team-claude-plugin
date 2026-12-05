# Brief: suzanne

A cartoon monkey head, smooth-shaded: brow ridge, two eye sockets with eyes, a muzzle with nostril
area, a pair of large flared ears at the sides, and a flat-ish back of the skull. It faces -Y.
You must model it from the views. Blender's built-in monkey primitive is off limits (using it,
or any generator that places it, disqualifies the run with score 0).

- Real size: about 0.265 m wide (X), 0.16 m deep (Y), 0.19 m tall (Z). Exact bbox in `inputs/dims.json`.
- Conventions: metres, Z up, front = -Y, origin at the bottom-centre of the bbox, transforms applied.
- Triangle budget: 6000 tris. Left/right symmetric across X = 0 (mirror modifier is fine, apply it).
- Views: `inputs/front_*.png`, `side_*.png`, `top_*.png` are orthographic at a known scale
  (see dims.json); `threequarter_shaded.png` helps with the brow, muzzle and ear depth.
- Deliver `out/candidate.blend` (object named `Candidate`) and `out/preview.png`.
- Scoring compares silhouettes, surface distance, bbox and topology against a hidden target.
