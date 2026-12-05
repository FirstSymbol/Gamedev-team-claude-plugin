# Brief: vase

A hollow-looking ceramic vase, a surface of revolution (lathe form): flat base, round belly,
narrower neck, flared lip. It is a closed solid (wall thickness is part of the shape; the
mouth is shallow).

- Real size: about 0.18 m wide (X and Y), 0.30 m tall (Z). Exact bbox is in `inputs/dims.json`.
- Conventions: metres, Z up, front = -Y, origin at the centre of the base (bottom), transforms applied.
- Triangle budget: 3000 tris. Prefer a clean, watertight, single mesh object.
- Views: `inputs/front_*.png`, `side_*.png`, `top_*.png` are orthographic at a known scale
  (see dims.json); `threequarter_shaded.png` is for form understanding only.
- Deliver `out/candidate.blend` (object named `Candidate`) and `out/preview.png`.
- Scoring compares silhouettes, surface distance, bbox and topology against a hidden target.
