# Free learning sources for a Blender game artist (verified 2026-11-14)
Read when: a technique is new to you, a reference file lacks depth for the task, or the human asks
what to study. Distilled rules already live in the topical references; read the source for detail.
Free = no payment needed to read/watch the parts listed. Levels: B beginner, I intermediate, A advanced.

## Official documentation
| Source | Free / licence | Level | What to take |
|---|---|---|---|
| Blender Manual 5.3 - https://docs.blender.org/manual/en/latest/ | free, CC-BY-SA 4.0 | B-A | modifiers (Bevel, Weighted Normal, Boolean, Decimate, Shrinkwrap), Retopology page, Cycles Render Baking (cage, extrusion, max ray distance, margin), Geometry Nodes, Instances |
| Blender Python API - https://docs.blender.org/api/current/ | free | I-A | `bpy_prop_collection.foreach_get/set`, `bmesh`, best practice, gotchas; read the installed version's page |
| Blender Studio Artist Guide, modeling - https://studio.blender.org/tools/artist-guide/asset-creation/modeling | free, (CC) Blender Foundation | B-I | studio delivery checklist (merge, normals, applied scale, naming, pivots as empties), retopo after sculpt/booleans |
| Unity Manual, modeling optimized characters - https://docs.unity3d.com/Manual/ModelingOptimizedCharacters.html | free docs | B | vertex splits at seams, one skinned mesh, few materials, 4 influences |
| Unity Manual, FBX importer / model import - https://docs.unity3d.com/Manual/FBXImporter-Model.html | free docs | B-I | what the importer does with normals, tangents, scale (technical-artist owns settings) |

## Free courses and books
| Source | Free / licence | Level | What to take |
|---|---|---|---|
| Blender Studio "Geometry Nodes from Scratch" (Simon Thommes) - https://studio.blender.org/training/geometry-nodes-from-scratch/ | partial: 8 of 16 videos free (Basics theory + all Extras); examples need membership | I | data structure, fields, attribute propagation, instances; Extras: node tools, for-each zone (4.3) |
| Arm & Unity "3D Art Optimization for Mobile Applications" - https://learn.unity.com/course/3d-art-optimization-for-mobile-gaming-5474 | free Unity Learn course (Unity ID only for progress; Learn Premium made free 2020), 605 min, Unity 2019.4 | I | tris/LOD, texture size/compression, atlases, channel packing, UV, lit vs unlit, light probes |
| Adobe "The PBR Guide" part 1 + 2 (Wes McDermott) - https://www.adobe.com/learn/substance-3d-designer/web/the-pbr-guide-part-2 | free web + PDF of both parts | B-I | albedo 30/50-240 sRGB, metal 180-255, binary metallic, no baked light, AO only on diffuse |
| Unity "Photogrammetry Workflow" ebook (Lachambre, Lagarde, Jover, 2017) - https://images.response.unity3d.com/Web/Unity/%7Be238a943-f1d8-4689-b4ae-ca0df03641fd%7D_Unity-Photogrammetry-Workflow_2017-07_v2.pdf | free PDF, 96 pages | I-A | capture, reconstruction, low mesh, bake, de-lighting; tools dated (2017) |

## Articles and talk recordings
| Source | Free / licence | Level | What to take |
|---|---|---|---|
| Marmoset "Toolbag Baking Tutorial" - https://marmoset.co/posts/toolbag-baking-tutorial/ | free article | B-I | cage "just far enough", triangulate first, hard edges = seams, MikkTSpace, 16-bit vs banding, floaters, skew |
| GDC 2015 "The Ultimate Trim" (Morten Olsen, Insomniac) - https://gdcvault.com/play/1022323/The-Ultimate-Trim-Texturing-Techniques | free content (GDC Vault) | I | trim layout + normal structure, UV script for trims, memory/perf gains |
| GDC 2013 "LOD Techniques for Boosting Rendering Performance" (Simplygon) - https://gdcvault.com/play/1018085/LOD-Techniques-for-Boosting-Rendering | free content | I | LODs cut tris, draw calls, skinning and material cost; hide the switch |
| Inigo Quilez, smooth minimum - https://iquilezles.org/articles/smin/ | free article | A | polynomial smin for SDF organic forms (modeling.md) |
| Polycount forum, mid-poly / weighted normals - https://polycount.com/discussion/comment/2317510 | free forum | I | practitioner mid-poly settings (fetch tool got 403; read in a browser) |
| Polycount wiki (Texel density, Normal map, Face weighted normals) - http://wiki.polycount.com/wiki/Texel_density | free wiki (verify: host refused connections 2026-11-14 and 2026-11-15; archive.org blocked for the fetch tool) | B-I | classic definitions and pitfalls; cross-check against the manual |

## YouTube (no transcripts available; watch for these points)
| Channel | Level | What to take |
|---|---|---|
| Josh Gambrell / Blender Bros - https://www.youtube.com/@JoshGambrell | I | hard-surface boolean + bevel + weighted normal workflows; the channel also sells paid courses (skip) |
| Grant Abbitt - https://www.youtube.com/@grabbitt | B | low-poly game assets, UV and texture basics, beginner mistakes |
| Blender (official) - https://www.youtube.com/@BlenderOfficial | B-I | release feature videos: check what changed in the version the project pins |

## How to use
- Start from the manual page of the exact Blender version (`get_addon_status` → version) before
  trusting a video; UI and API names change between 4.x and 5.x.
- Record a new verified rule in the topical reference with source + year; never paste source text.

## Sources
- https://docs.blender.org/manual/en/latest/render/cycles/baking.html (licence footer CC-BY-SA 4.0, 5.3)
- https://studio.blender.org/training/geometry-nodes-from-scratch/ (free/paid split checked)
- https://gdcvault.com/play/1022323/The-Ultimate-Trim-Texturing-Techniques (free content tag checked)
- https://www.cgchannel.com/2017/08/download-unitys-free-photogrammetry-workflow-ebook/ (free, 96 pages)
- https://www.adobe.com/learn/substance-3d-designer/web/the-pbr-guide-part-2 (PDF of both parts offered)
- https://gamedeveloper.com/business/unity-s-learn-premium-suite-of-game-dev-courses-is-now-available-for-free (Unity Learn free, 2020)
