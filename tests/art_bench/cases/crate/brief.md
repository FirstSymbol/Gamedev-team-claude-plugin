# Brief: crate

A hard-surface wooden crate: a bevelled box body wrapped in horizontal planks (three per side,
slightly raised with small gaps between them), four vertical corner posts, and two rope-style
handle frames (rectangular frames with an opening) mounted on the two short sides.

- Real size: about 0.64 m (X, including handles) x 0.40 m (Y) x 0.40 m (Z). Exact bbox in `inputs/dims.json`.
- Conventions: metres, Z up, front = -Y, origin at the centre of the bottom face, transforms applied.
- Triangle budget: 3000 tris. Edges are bevelled (small, a few mm). Overlapping/touching closed
  parts are fine (separate shells allowed), but avoid non-manifold geometry and stray vertices.
- Views: `inputs/front_*.png`, `side_*.png`, `top_*.png` are orthographic at a known scale
  (see dims.json); `threequarter_shaded.png` shows plank layout and handle placement.
- Deliver `out/candidate.blend` (object named `Candidate`) and `out/preview.png`.
- Scoring compares silhouettes, surface distance, bbox and topology against a hidden target.
