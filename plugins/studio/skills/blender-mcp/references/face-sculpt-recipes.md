# Face sculpt recipes: readable stylised features with `face_features.py` / `sculpt_brush.py`

Read when: the head blob has the right proportions (silhouette IoU high) but the eyes are flat discs or balls on a flat face,
the brow is a bar, the nose and mouth are missing, ears have no cup. Brush API and stroke JSON: `scripts/sculpt_brush.py`
docstring; proportions: `silhouette_fit.py`; checks: `ref_compare.py --shaded`. Style of the other cookbooks: copy, change the numbers.
Verified on Blender 5.2.5 headless by `tests/blender/test_face_features.py` (measure error, brush calibration, mask, symmetry, manifold, determinism,
ref_compare shade, Chamfer). Everything is in metres; all numbers are fractions of a MEASURED feature size, never absolute.

## Workflow order (a stylised head)
1. Blockout masses: cranium, muzzle, ears as overlapping ellipsoids, joined, then **voxel remesh**. Eyeballs are separate spheres
   (or part of the mesh with a mask group, see Mask). One origin at the head centre so `symmetry="X"` mirrors correctly.
2. `silhouette_fit.py` on the head (not on the eyeballs) with front/side/top silhouettes: proportions first, no features yet.
3. Re-mesh to sculpt density: `voxel size <= brush_radius / 3` of the smallest feature (eye R 16 mm, rim brush 6 mm -> voxel 2.2 mm, ~30k verts).
   silhouette_fit is slow on dense meshes (40 s at 7.5k verts): fit coarse (4.5 mm), then remesh finer.
4. Seat the eyeballs on the FITTED surface (raycast along +Y from the measured x,z, centre at surface + 0.4 R: 60 % of the ball shows).
5. Measure feature centres from the refs (next section), then `face_features.run(features=..., symmetry="X")`. Fixed stroke order:
   sockets, rims, brow, nose ball, nostrils, mouth, ear cups, then smooth passes. One side only (x > 0): mirrored dabs do the other.
5b. **When the refs include SHADED views, do not tune brush heights by eye: run `shade_refine.py`** on the sculpted High
   (`--views front,threequarter,front`, ref pattern `{view}_shaded.png`). The shaded image encodes the surface normals; the tool fits
   the light, then moves the front-facing vertices along the view ray until the High's own Lambert render matches the ref. It fixes
   what guessed brushes get wrong: sockets/rims heights, brow and nose profile, mouth, ear cups. Measured on the bench High
   (suzanne_game run 1): relief vs input 0.377 front / 0.452 3/4 -> 0.758 / 0.756. Brushes give the big forms, shade_refine the rest.
   The loss in that bench was in the SCULPT (High 0.38 vs Candidate+map 0.34), not in the bake: grade the High first
   (`ref_compare --shaded` on the High) before touching retopo or bake settings.
   Needs the High dense enough (voxel <= 3 mm) and the background luma from the corner pixel (the tool does it).
6. Check: `ref_compare --shaded front=... threequarter=...` (front AND 3/4: front alone hides depth errors), read
   `concavity_missing_pct` and the `*_shade_overlay.png` (red outline = socket still missing). Fix the biggest red area, repeat.

## Measure feature centres from the ortho refs
`face_features.py --measure front_shaded.png side_shaded.png --framing dims.json` (or `ff.measure(...)`) returns eye centre + radius, nose, mouth.
Pixel to metres (art_bench framing: square, centred on `bbox_center`, `ppm = image_px / extent_m`; image rows count from the top in PNG viewers):
`x = cx + (u - W/2)/ppm`, `z = cz + (H/2 - v)/ppm` (front); side: `y = cy + (u - W/2)/ppm` (face = left edge, -Y). Do it by hand the same way for a feature
the helper misses; the helper only prints what it found, check it against the overlay.
What it looks for (so you know when it fails):
- Eye: dark local concavities of the symmetrised front view (pixel darker than the box mean, thin features only: a grey top-hat removes wide cheek
  shadows), then lower half-annulus correlation over radii 4-7.5 % of the silhouette width. The key light darkens the LOWER arc of a socket, so the arc
  sits below the centre; `radius = 1.5 x arc radius` (eyeball). Needs a shaded ref with ambient occlusion-like recesses. Flat-lit refs: read by hand.
- Nose: bump of the SIDE silhouette's front profile (profile minus its morphological opening) below the eyes; radius = 1.5 x half-width at half height.
- Mouth: strongest dark midline blob below the nose in the front view (chin underside excluded by an eroded mask); half-width from the blob extent.
- y of each feature = front profile of the side silhouette at that z (a surface point; strokes re-project, so +-2 mm in y is harmless).
Bench result (suzanne): eye centre 3.0 mm off (R about 16 mm), nose 0.2 mm, mouth height 1.1 mm. Eye radius is the weakest value: if the overlay shows the
eyeball bigger/smaller, set `radius` by hand. Reading the ref by hand beats the helper when the style is unusual.

## Stroke recipes (R = eyeball radius; displacement of a ring stroke ~= strength x brush radius, so strength = wanted height / brush radius)
| Feature | Brush, path, radius, strength | Notes |
|---|---|---|
| Socket | `draw` negative, ring r = 0.5 R (10 dabs), brush 1.25 R, strength = -depth/(1.6 x brush); depth 0.3 R | bowl, not a trench; keep depth <= the sphere's embedded part (0.4 R) or a gap shows |
| Eye rim (lip) | `draw` positive, ring r = 1.8 R (20 dabs), brush 0.38 R, strength = h/brush; h 0.25 R | rim ring centres must be >= 3 brush radii apart or the two eyes merge into goggles |
| Rim blend | `smooth` along the same ring, brush 0.7 R, strength 0.3 | softens the lip, never merges it; do it last |
| Brow | `draw` along a 7-point line from inner to outer end, brush 0.2 x length, h 0.45 x brush; plus `crease` 0.75 brush below it, depth 0.3 x brush, pinch 0.6 | inner end near 0.25 x eye x, outer 1.75 x; end 0.4 R higher than the eye centre at the outer end gives anger/sad |
| Nose ball | `draw` ring r 0.25 R_n (8 dabs), brush 0.9 R_n, strength = h/(1.6 brush), h 0.45 R_n; `smooth` dab 1.3 R_n strength 0.2 | R_n = ball radius (measured) |
| Nostrils | 2 `crease` dabs at +-0.45 R_n x, 0.4 R_n below centre, brush 0.28 R_n, depth 0.15 R_n, pinch 0.4 | one side + symmetry |
| Mouth line | `crease` along centre -> corner (9 points, half line only), brush max(0.16 x width, 4 mm), depth 0.5 brush, pinch 0.5; then `pinch` 0.8 brush strength 0.25 | corner_lift 2-5 mm = smile; never draw the full line with symmetry (doubles the centre) |
| Ear cup | `draw` negative ring r 0.3 R_e brush 0.8 R_e depth 0.25 R_e, then positive ring r 0.88 R_e brush 0.2 R_e h 0.12 R_e, then `smooth` | normal = outward face of the ear; R_e = ear radius |
`face_features.py` writes these strokes for you (`--dry-run` prints them, edit and feed them to `sculpt_brush.py` for anything custom).
Spec JSON, one side only: `{"type":"eye_socket_rim","center":[0.036,-0.073,0.12],"radius":0.016}`, `{"type":"brow","from":..,"to":..}`,
`{"type":"nose_ball",..}`, `{"type":"nostrils",..}`, `{"type":"mouth_line","from":..,"to":..,"corner_lift":0.003}`, `{"type":"ear_cup","center":..,"radius":..,"normal":..}`.
Override any size with `socket_depth`, `rim_height`, `rim_radius`, `rim_brush`, `height`, `depth`, `spread`, `drop`.

## Mask (merged eyeball)
If the eyeball is part of the head mesh (no separate sphere), carving the socket would eat it. `{"type":"eye_socket_rim",..,"mask":true}` builds the
vertex group `ff_eye_mask` (weight 0 inside 0.95 R of both eyes, ramping to 1 at 1.3 R) and runs the socket stroke through `mask_group`: the dome moved
< 0.01 mm in the test (3.4 mm unmasked). The rim stroke runs unmasked. With separate spheres no mask is needed: the sphere is not in `objects`.

## Common failures
- **Goggles**: rims of both eyes merge, or one ring links brow and eye. Rim radius <= 0.35 x interocular distance; brush <= 1/3 of the gap.
- **Over-inflated rim / spikes**: strength is clamped to 1; a stroke needing more means the brush is too small for the height. Raise the brush radius or lower h. Max vertex move in the test stayed < 12 mm on a 16 mm eye.
- **Eyeball floating in a pit**: socket deeper than the embedded part; reseat the sphere (step 4) or lower `socket_depth`.
- **Eyeball vanishes after fitting**: the fit moved the face 5-10 mm forward; place the spheres after the fit, not before.
- **Symmetry seam / double ridge on the midline**: features at x ~ 0 (nose, mouth, brow centre) get mirrored dabs on top of themselves. Give half lines (mouth does it), put the brow ends at x > 0.25 x eye x, and keep the origin at x = 0.
  Voxel meshes have no mirror vertices: mirrored surface gap stayed 0.4 mm (voxel noise), identical before and after the features.
- **Ring too jagged**: brush radius under 3 edge lengths; remesh finer or enlarge the brush.
- **Shade score flat on the front view**: rim edges 2-3 mm off the ref cost correlation (front shade 0.320 -> 0.315 while 3/4 0.239 -> 0.286 and
  concavity_missing 4.5 % -> 2.1 % in the bench). Re-centre `center` from the shade overlay before adding more rim height.
- **Brow bump above the nose root**: the brow `from` end too close to x = 0; start at 0.3 x eye x or raise `radius` down.

## Reproducible High from shading (bench Suzanne, relief round 1), headless, one `timeout 900 blender -b --factory-startup --python` per step
1. `shade_refine.py -- --blend <bench High> --obj High --ref "<inputs>/{view}_shaded.png" --dims <inputs>/dims.json --views front,threequarter,front --tblur 4 --hf_max 0.002 --sym 1 --slope_max 2 --out hr.blend` (absolute paths; QUOTE every path, they contain spaces). r1 was the same without `--slope_max`.
2. `tests/art_bench/results/relief_train/r1_mouth.py -- hr.blend high.blend 0.012 0.8 0.2` (smooth the dimple: flatten 1.6 hw @0.9, smooth 2.2 hw x4; then a horizontal `mouth_line` slot, X-mirror strokes; r2 adds a small Suzanne-specific forehead-rim smooth, weak, 0.4 mm).
3. `rebuild2.py -- high.blend <out> 3,0.006` (x3, loop_retopo, bake, grade); QuadriFlow is voxel-sensitive: sweep 4-8 mm, each try its own process.
- **Cracks on forehead/cheeks**: low-poly facets in the reference shading become shading steps that the fit sculpts as creases. `--tblur N` low-passes the target, `--hf_max` caps high-frequency relief (metres) (G-430, G-433).
- **Wedge between the brows / diagonal ridges / T nicks (r1)**: the bench High has a flat plateau with steep walls there (no V notch); the fit cannot lower a plateau and turns steep walls into ridge lines (bas-relief ambiguity). `--slope_max S` drops pixels whose target gradient exceeds S (dilated 2 px) from the fit mask, so steep walls and rims are left as they are. S=2 cleans the glabella; S=1 is stronger. A sharp rim that already exists in the bench High (forehead seam, z~0.166) is NOT removed by the fit: fix it in the bench High or with a wider smooth. Cost in r2: relief 0.720 -> 0.709.
- **Symmetry**: the face is X-symmetric, so use `--sym 1` (averages each vertex move with its mirror partner and symmetrizes the point cloud afterwards; `bpy.ops.mesh.symmetrize` needs mirrored topology that a voxel mesh lacks) and `symmetry="X"` in every brush/feature call. Bench High asymmetry (nearest-vertex distance to the mirrored point): mean 0.014 -> 0.001 mm, p95 0.035 -> 0.0 mm (G-430).

## rim_relax width (Suzanne r4)
`rim_relax.py` defaults (`--dilate 12`, `--sigma_mm 6`) flatten real volume next to the seam (brow band in 3/4). Narrow it: `--dilate 4 --sigma_mm 3 --max_move_mm 40` keeps the band (relief 0.708 vs 0.677; G-433) but a faint forehead arc returns; `max_move_mm 12` clips the seam step (0.689); `--dilate 7 --sigma_mm 4` was worse (0.702, topology 0.94). Chain: `tests/art_bench/results/relief_train/run_chain.sh OUT` with env `RR_EXTRA="--dilate 4 --sigma_mm 3 --max_move_mm 40"` and `VOX`. Remaining: V notch is weak, so a post-relax X-mirror inflate stroke along the band is still open.

## Sources
- `scripts/sculpt_brush.py` (stroke JSON, brushes, mask_group, symmetry), `scripts/face_features.py`, `scripts/silhouette_fit.py`, `scripts/ref_compare.py`.
- `tests/blender/test_face_features.py` (every number above: calibration on a sphere, bench head pipeline, demo `face_features_demo.png`).
- Blender manual, Sculpt brushes (Draw, Clay, Crease, Inflate, Pinch, Smooth, Flatten) and Remesh voxel: docs.blender.org/manual/en/latest/sculpt_paint/sculpting/tools/.
