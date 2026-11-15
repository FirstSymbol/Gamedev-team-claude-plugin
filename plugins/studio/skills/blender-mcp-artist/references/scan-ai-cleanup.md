# Scanned and AI-generated meshes: intake, cleanup, bake to a game asset
Read when: the source is photogrammetry/scan data, an image-to-3D or text-to-3D result, or a
marketplace/CC0 import that must become a budgeted game asset. Case lessons: iteration-pitfalls.md.

## Intake gate (before any modeling time)
1. Licence and provenance (`studio:blender-mcp` tools, licence gate): who owns the photos/model,
   CC0/CC-BY only, AI tool terms allow commercial use, no recognisable trademark/person likeness;
   record in the art-sources register. Generated = PLACEHOLDER until briefed (G-105).
2. Measure and print: tris, vertices, loose parts, non-manifold edges, boundary (open) edges,
   zero-area faces, texture count/size, bbox in metres, ground contact.
3. Decide the route: keep as high poly and bake (default), or rebuild by script using it as reference
   only (when topology/scale/silhouette are far off the spec).

## Clean the high poly (scriptable, headless for big meshes)
| Problem | Fix |
|---|---|
| Wrong scale/orientation | scale to the spec's measured size (one known dimension), base on z = 0, apply transforms |
| Duplicate vertices, cracks | Merge by Distance (0.1-1 mm at prop scale), print merged count |
| Floaters, dust, scanned ground | delete islands below N faces / outside the object mask; trim flat up-facing slabs near z = 0 (G-151) |
| Holes | `bmesh.ops.holes_fill` for small boundaries; cap big ones with a plane and bake; report what was capped |
| Non-manifold, self-intersections | voxel remesh a copy (voxel >= half the smallest wanted feature) as the bake source |
| Huge input (millions of tris) | numpy vertex clustering or Decimate Collapse on a copy; Collapse stalls ~45 % on non-manifold AI meshes (G-149) |
| Flipped normals | recalc outside; for open scans check per-island orientation |
Log the counts per stage; when a rule barely moves the residue after 2 tries, inspect it and report
(G-153).
Scripted chain (scripted-pipeline.md): `scene_audit.py --fix purge scale` → `qa_check.py --profile
game` → `make_lods.py --cleanup` → `sculpt_ops.py remesh=<size>` (garbage topology only) →
`auto_retopo.py --method decimate --tris <budget>` → `uv_pack.py` → `bake_maps.py --high <original>`.

## Build the low and bake
- Low poly by method from retopology-lod.md (static: decimate to budget; deforming: retopo).
- UV the low (uv.md); measure low → high distance for the cage (texturing-baking.md).
- Bake high → low: normal (tangent), AO, and colour transfer (Cycles bake type Diffuse with only the
  Color pass, or Emit from an emission-wired copy of the scan material) into the low's UVs.
- Unity's free Photogrammetry Workflow ebook (2017) follows the same chain: capture, reconstruction,
  low-res mesh, bake, de-lighting, tiling - use it for capture and de-lighting detail.

## De-light the albedo
- Scan/AI textures carry baked light and shadow; PBR albedo must not (Adobe PBR Guide).
- Script route: divide albedo by a blurred luminance/AO estimate, clamp to the PBR range (dielectric
  ~30/50-240 sRGB), keep hue; compare a neutral-lit render before/after.
- Painted/stylised references: blur, keep ~45 % of value contrast, add mottling (G-156).
- Remove baked specular highlights (bright clipped spots) before packing; they read as wet patches.

## AI image-to-3D specifics (pack lessons)
- Expect non-manifold shells, fused parts, ground slabs, symmetric-but-wrong backs: check all 4 sides.
- Fit to reference silhouettes per view (IoU), warping along depth only (G-154); report IoU before/after.
- Never pass shared arrays to in-place consumers (`torch.from_numpy` shares memory, G-152).
- Generation costs the human's credit: explicit go each time.

## Done for a scan/AI asset
- Budget tris/slots met; open edges 0 on the low; normals outward; scale matches the spec within 1 %.
- Albedo in PBR range, no baked shadows or highlights at 1 m; normal bake has no projection waviness.
- Provenance and licence recorded; PLACEHOLDER label until the art-director brief accepts it.

## Sources
- https://images.response.unity3d.com/Web/Unity/%7Be238a943-f1d8-4689-b4ae-ca0df03641fd%7D_Unity-Photogrammetry-Workflow_2017-07_v2.pdf (Unity Photogrammetry Workflow, 2017, free)
- https://www.cgchannel.com/2017/08/download-unitys-free-photogrammetry-workflow-ebook/ (contents: capture, low-res mesh, baking, de-lighting; 96 pages)
- https://www.adobe.com/learn/substance-3d-designer/web/the-pbr-guide-part-2 (albedo ranges, no baked light)
- https://docs.blender.org/manual/en/latest/modeling/meshes/retopology.html (voxel remesh limits)
- https://docs.blender.org/manual/en/latest/render/cycles/baking.html (Selected to Active, cage)
- Pack lessons G-105, G-149, G-151 to G-156
- https://github.com/EL4CTEO/blender-skills (MIT; AI/downloaded asset cleanup recipe)
