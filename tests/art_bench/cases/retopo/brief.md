# Brief: retopo

You are given a high-resolution **sculpt** of a stylised cartoon head (`inputs/sculpt.blend`, object `Sculpt`):
about 200 000 irregular triangles, noisy skin detail, ragged lid edges. It is a closed single shell. It faces -Y.
The head will become a **rigged game character head**: the eyes blink (eyelid loops deform), the mouth opens
(lip loops deform), the face is animated with bones / blend shapes. Build the production mesh.

Build a new mesh `Retopo` that wraps the sculpt. Do not use the sculpt itself, a decimated copy of it, or a
primitive that merely resembles it as the answer: the grader rejects a mesh that has no new topology (same vertex /
face count as the sculpt or nearly as many faces) and a mesh whose topology matches a stock Blender primitive (building
the head from one is not retopology; it also disqualifies the run). Auto-remeshers (QuadriFlow, voxel) are allowed as a starting point or helper, but the result is
graded on the points below, not on how you got there.

## What the result must be
- **Budget**: at most **3000 faces**; at least **95 %** quads (a few triangles at poles are tolerated, no n-gons).
- **Closed**: one watertight shell. No holes: the eyes and the mouth are *surfaces* (the sculpt has no openings
  there); the eyeballs are not separate objects. Normals outward and consistent.
- **Edge loops where the face deforms**: at least **2 concentric closed edge loops around each eye** and around the
  **mouth** (the small mouth slit on the chin; see `inputs/face_closeup_shaded.png`). An edge loop here means a closed
  chain of edges running straight through valence-4 vertices between quads, encircling the feature when seen from
  the front.
- **Poles** (valence 3 or 5+ vertices): few, and not in the deformation zones around the eyes and the mouth beyond what
  a clean layout needs (eye corners, mouth corners). No triangles or n-gons in those zones.
- **Fidelity**: p95 of the two-sided surface distance between `Retopo` and `Sculpt` at most **0.5 % of the bbox
  diagonal** (see `dims.json`, about 1.9 mm); silhouettes and the main forms (brow, cheeks, nose, ears, chin) kept.
- **Symmetric** across X = 0 (vertex-for-vertex: mirror modifier applied, or built symmetric).
- Face quality counts: roughly square quads, no extreme stretching, even density where the surface is flat.

## Conventions
Metres, Z up, front = -Y, +X is image right in the front view, origin at the bottom
centre of the bounding box, transforms applied (same frame as `Sculpt`). Deliver `out/retopo.blend` (object `Retopo`;
modifiers applied) and `out/preview.png`.

## Inputs
- `inputs/sculpt.blend` (`Sculpt`), `inputs/dims.json` (bbox, view scales, limits).
- `inputs/front_shaded.png`, `side_shaded.png`, `threequarter_shaded.png`, `face_closeup_shaded.png` (front, 1024 px, 0.15 m wide).

## Scoring (numbers only, no rendering)
Closed edge loops around each eye and the mouth, surface fidelity, quad share, poles in the deformation zones, face
regularity, manifoldness, symmetry, normals, with multipliers for the face budget and for non-quad meshes. The zones are
defined from a hidden reference; you cannot see them, so judge the face yourself (look at the closeup) and verify your
loops with a script.
