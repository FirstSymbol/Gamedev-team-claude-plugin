# World building in Unity 6.3: terrain, kits, graybox gates, edges, streaming, tours
Read when: building outdoor terrain or an island/open area, a modular-kit level, the graybox exit
gate, guidance for an open space, deciding on scene streaming, or profiling a world by viewpoint.
Packages: Terrain Tools 5.3.x, ProBuilder 6.1.x, Splines 2.9.x, AI Navigation 2.0.x (verify in
Package Manager). Field numbers come from one example project run (Unity 6000.3, macOS): they
illustrate the rules, they are not defaults - re-measure in your own gym.

## Lock structure before content
- Terrain: size and every resolution (heightmap, control/splat, base texture) before sculpting;
  changing them later resamples or rescales the sculpt. Heightmap 2^n+1 (513/1025/2049), 1025+ for
  erosion detail. Detail Resolution Per Patch 16 (higher only for sparse far grass).
- Fix the terrain layer palette before painting (reordering corrupts the splat); height blend
  supports 4 layers per splat map; tiling per layer at the material's real scale (snow ~10 m vs dirt ~100 m).
- Metrics from the character AND its camera before blockout (gym table below); rebuild the gym
  whenever the controller changes.
- Kit grid from the kit, e.g. walls 2.5 x 3 m (slim 1.25), floors 2.5 x 2.5, stories at Y = 3 m
  (4.5 with half walls); place one story at a time so the snap increment never changes.
- In code, persist the `TerrainData` asset before writing alphamaps (else the splat is lost in a
  fresh editor) (owner: unity-developer).

## Example gym run (one project: 0.4 x 1.8 m capsule, 3.5 m boom at 20 degrees)
Use the Rule column; the Result column is that project's evidence only. Default metrics
(capsule, door, corridor sizes): layout-and-flow.md.
| Test | Example result | Rule (generic) |
|---|---|---|
| Door width | 1.0 m passes NavMesh, 0.8 m fails | door >= capsule diameter + margin, from the gym |
| Camera through door | boom blocked at 80 % of positions (1.4 x 2.4 m door), 27 % (2 x 3 m) | third person: size doors from the camera too, or switch to an interior camera |
| Ramp at slope limit 45 | 40 deg passes, 45 deg fails (NavMesh and CharacterController agree) | design ramps >= 5 deg under the limit |
| Stairs height error | 0.13 m -> 0.06 m with Build Height Mesh | enable Build Height Mesh on multi-story NavMesh |

## Graybox exit gate (mechanical, before playtest sign-off)
- NavMesh over every whole floor: door leaves excluded with `NavMeshModifier` (ignore from build),
  roofs Not Walkable, upper floors linked (stairs or `NavMeshLink`), one NavMesh Surface per area
  (a stale overlapping surface answered paths through walls).
- Clutter never splits a room: keep a ~1.2 m door zone; six crates left 25 % of a small room
  reachable for a 0.5 m agent. Stealth rooms answer "where can I hide" with quick exits; too many
  colliders make movement unfun.
- Path complete into every building and back from every POI; spawn faces the intended direction.
- After each bake, measure NavMesh path lengths between key points (`NavMesh.CalculatePath`, sum
  corners) before trusting plan-line distances or timing; baked paths differ from the plan
  centre line (one run: 0.91x) (G-142).
- Quick lightmap bake (~2 texels/unit) to find dark zones; UV2 on every graybox mesh.
- Blockout legibility: names carry purpose and size (`P_GenericWall_200x300cm`), shared colour
  legend, notes readable in a build. A layout change takes an hour on graybox, about a week on art.

## Kit placement workflow
- Outline with one generic wall, then bulk-replace with doors/windows; prefab every piece and every
  compound (filled shelf, roof + overhang, container + contents) so one prefab edit fixes all.
- Scripted replacement: call `PrefabUtility.RecordPrefabInstancePropertyModifications` after
  placing; without it `ReplacePrefabAssetOfPrefabInstance` kept 0 of 30 placements (walls stacked
  at the origin) while a grid audit stayed clean: audit slots and perimeter, not only the grid.
- ProBuilder: the `ProBuilderMesh` is the truth; re-entering the Shape/PolyShape tool (or rebuilding
  from the footprint in script) drops later extrusions (12 faces -> 7): lock footprints, keep the
  recipe. `ToMesh()` drops UV2: re-run Optimize. Black faces: disable Auto Lightmap UVs, then weld.
  Bezier shapes and Boolean are experimental: keep them out of pipelines.
- Architecture on 90/45 degree angles; Insert Edge Loop over Connect Edges (no T-junctions).
- Polybrush is deprecated from 6.3 and never worked on Terrain: scatter by raycast instead.
- Symmetric MP map: build half, duplicate with Z scale -1.

## Procedural content needs a second layer
- Noise needs erosion; WFC needs authored tiles (one module with mesh variants, restart on contradiction);
  roads need routing: slope-aware A* cut 2.6 m where straight knots cut a 9.1 m canyon; road grade <= 10 %.
- fBm: amplitude x persistence, frequency x lacunarity; keep Perlin offsets within ~±100,000
  (`Mathf.PerlinNoise` goes constant); normalize globally, not per chunk (seams).
- Dungeons: Delaunay candidates -> MST for reachability -> ~12.5 % of leftover edges as loops;
  re-check connectivity after carving.
- Splines: one spline per street, junctions built from spline ends; URP decals need a shared
  Rendering Layer with the road.
- Author non-destructively and regenerate deterministically (Alba: features -> heightmap -> roads ->
  biome foliage -> splat -> colliders -> NavMesh -> lightmaps -> occlusion, skippable steps, CI
  regenerates before device builds). Procedural rules need automated runs over several hundred
  generations per rule change.
- Brushes vs regenerated features: solo/small scope paints; a team that moves areas late regenerates.

## Terrain detail, trees, foliage
- Instanced detail meshes (recommended) lose Healthy/Dry Color and per-instance probe lighting:
  vary colour in the shader (technical-artist). Two detail prototypes with the same Noise Seed overlap exactly.
- LOD Group trees (and SpeedTree) ignore `Terrain.treeDistance`, Billboard Start, Fade Length: tune the
  LOD Group cull (700 m vs 350 m tree distance gave identical frames).
- Bake Light Probes For Trees does nothing unless tree renderers receive GI from probes.
- Mass Place Trees without Keep Existing wipes the tile; ~1,500-2,000 trees read as a healthy forest
  on roughly 0.25 km^2 (verify); wind low.
- Far foliage: opaque LOD geometry on tile-based mobile GPUs (alpha-tested impostors cost 7.12 of a
  32.5 ms iPad Mini 4 frame); distance alpha cutoff is a PC/console choice.
- Detail budget as language: world assets shape-only, narrative props detailed; "if you need three
  rocks, don't make a fourth"; tall trees need detail only where the player reaches.
- Judge pops with eye-height captures at detail, LOD and cull distances (field: 0.1-0.3 % of pixels
  changed; light fog hid almost none). Judge layout with fog off; look with fog on.

## Guidance in open spaces
- Ladder: landmarks and curiosity first -> breadcrumbs and paths that always lead back -> inclines
  toward the goal -> signs last. Natural gates (cliffs tied to an ability) over literal gates.
- Players test the edge first: put content and a way back on every stretch of coast. Audit: no
  bearing without a POI within ~150 m, longest empty coast arc <= ~300 m (defaults to tune; field:
  32 of 36 bearings were empty). Spawn view dot to the goal >= 0.7.
- Silent repetition: several identical pickups teach without text; the first pickup removes the rest.
- Build the hardest, most constrained area first.

## Streaming (only if memory demands it)
- Decide from memory on the lowest device, not from "open world" (Alba stayed resident with LOD and
  relevance). Distance loaders for open ground, trigger loaders for interiors and mazes.
- A persistent core scene owns RenderSettings, lightmaps and fog (the active scene supplies them);
  load chunks by full path (names are case-insensitive, first match wins); scan already-loaded
  scenes in `Start` (else a chunk opened in the Editor loads twice).
- Never hold `allowSceneActivation = false` in play: it stalls the whole async queue (a queued
  unload froze ~1 s). `UnloadSceneAsync` frees GameObjects, not assets: sweep with
  `Resources.UnloadUnusedAssets` (meshes 52 -> 134 -> 134 -> 52 across load, unload, sweep).
- `backgroundLoadingPriority` integration budget per frame: Low 2 / BelowNormal 4 / Normal 10 /
  High 50 ms, Player only (no effect in the Editor). Gate on the "Application.Integrate Assets in
  Background" marker in a development Player and memory back near baseline after the sweep.
- Show a merged proxy while a visible chunk is out. Addressable assets dropped into a non-Addressable
  scene are duplicated into scene data: use `AssetReference` fields (pipeline owner: unity-developer).

## Tour profiling (with technical-artist / qa-engineer)
- Teleport to anchors, turn 360 degrees in each camera mode, keep the worst heading; judge spikes and
  worst cases, not averages. Compare ~200 frames per side in Profile Analyzer, one change at a time.
- Counts (batches, triangles) decide in the Editor; milliseconds only from the device.
- Per-system GPU ms from `FrameTimingManager` is the whole frame: toggle the system and diff, or GPU capture.

## Sources
- https://github.com/scenario-labs/skills (MIT; game-engines/unity/scenario-unity-world-building, ported from edemaistre/unity-expert-skills)
- Unity Manual 6.3: Terrain settings https://docs.unity3d.com/6000.3/Documentation/Manual/terrain-OtherSettings.html
- Unity Manual 6.3: Multi-scene editing https://docs.unity3d.com/6000.3/Documentation/Manual/MultiSceneEditing.html
- ProBuilder 6.1 manual https://docs.unity3d.com/Packages/com.unity.probuilder@6.1/manual/index.html
- Unity e-book: Introduction to level design https://unity.com/resources/introduction-to-level-design-in-game-development-and-in-unity
- Manesh Mistry, "Making Alba" (Unite 2022) https://www.youtube.com/watch?v=YOtDVv5-0A4
- Adam Robinson-Yu, "A Short Hike" postmortem (GDC 2020) https://www.youtube.com/watch?v=ZW8gWgpptI8
- Jane Ng, "The Art of Firewatch" (GDC 2015) https://www.youtube.com/watch?v=ZYnS3kKTcGg
- Christina Creates Games, modular asset packs https://www.youtube.com/watch?v=0o-QnNs-stc
- Unity, ProBuilder for gray-boxing https://www.youtube.com/watch?v=YsBniZ5ya7k
