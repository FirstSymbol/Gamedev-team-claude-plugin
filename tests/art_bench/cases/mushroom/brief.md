# Brief: mushroom

A stylised toadstool: a domed cap with a slightly drooping rim and a ring of radial gills on
its underside (visible from below the rim), on a stem that curves sideways and tapers from a
bulbous base. The cap is centred over the top of the stem, not over the stem base.

- Real size: cap about 0.21 m across, total height about 0.235 m. Exact bbox in `inputs/dims.json`
  (note the bbox is not centred on X because the stem leans).
- Conventions: metres, Z up, front = -Y, origin at the centre of the stem base (z = 0), transforms applied.
- Triangle budget: 5000 tris. Smooth organic surfaces; SDF/remesh or subdivision workflows are fine.
  Cap and stem may be one welded mesh or two overlapping closed shells (max 3 shells).
- Views: `inputs/front_*.png`, `side_*.png`, `top_*.png` are orthographic at a known scale
  (see dims.json); `threequarter_shaded.png` shows the gills side-on. The gills are only
  readable by the shading, not the silhouette.
- Deliver `out/candidate.blend` (object named `Candidate`) and `out/preview.png`.
- Scoring compares silhouettes, surface distance, bbox and topology against a hidden target.
