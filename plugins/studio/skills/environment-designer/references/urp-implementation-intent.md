# Unity URP implementation intent (what the spec states; technical-artist implements)
Read when: writing spec §8-9 for a Unity URP project, or checking a built room's light/probe/decal setup.
No shader or engine work here. Cost tables and tier budgets → `studio:technical-artist`
(rendering-performance, asset-pipeline-budgets); pipeline choice → `studio:stack-unity`.
Facts below are from the Unity 6.0 manual (read 2026); confirm in the project's editor version.

## Light mode per light anchor (decide from behaviour, not from looks)
| Anchor behaviour | Light mode | Note for the spec |
|---|---|---|
| Never changes, no moving shadow needed | Baked | cheapest; static props only get its shadows |
| Static, but dynamic objects need its shadows | Mixed | behaviour set by the scene Lighting Mode below |
| Switches, flickers, moves, colour changes, alarms | Realtime | counts against the realtime/shadowed caps |
| Whole-zone state change (normal → emergency) | Baked/Mixed per state | APV Lighting Scenarios blend, see probes |
Scene Lighting Mode (applies to all Mixed lights; highest fidelity first):
| Mode | Behaviour | When |
|---|---|---|
| Distance Shadowmask | realtime static shadows to Shadow Distance, baked beyond | open worlds, mid/high-end; most cost |
| Shadowmask | direct realtime, static shadows baked everywhere | less cost than distance variant |
| Baked Indirect | direct realtime, indirect baked, realtime shadows to Shadow Distance only | lit interiors needing dynamic shadows |
| Subtractive | static direct+indirect baked; one directional light casts realtime shadows | low-end, few lights, stylized |
- Shadowmask stores ≤ 4 overlapping Mixed lights per texel (RGBA); a 5th falls back to Baked. Check
  with the Light Overlap debug draw mode. Spec: ≤ 4 overlapping Mixed anchors per surface.
- Per anchor write: ID, marker cell, fixture, mode, shadows (none/soft/hard), temperature, relative
  intensity (key/fill tier), range, states, flicker pattern (≤ 3 flashes/s).

## Static flags and GI role per element class (intent table)
| Element | Contribute GI | GI from | Occluder / Occludee | Reflection Probe Static |
|---|---|---|---|---|
| Structure modules (walls, floors, ceilings) | yes | lightmaps | both | yes |
| Large fixtures (racks, benches, pumps) | yes | lightmaps | occludee (occluder if solid, > Smallest Occluder) | yes |
| Small clutter (< ~0.5 m, starting value) | no | light probes | occludee | no |
| Moving/interactive props, doors | no (dynamic) | light probes | occludee only | no |
| Glass, grating, foliage cards | per technical-artist | probes or lightmaps | never occluder | no |
- Small objects on lightmaps waste atlas space and seam; probes light them (verify per project).
- Contributors/Receivers draw mode shows orange (not contributing), green (lightmaps), blue (probes).

## Probes
| | Light Probe Groups | Adaptive Probe Volumes (APV) |
|---|---|---|
| Sampling | per object | per pixel, fewer seams |
| Placement | manual | automatic by geometry density |
| Streaming / scenario blending | no / no | yes / yes |
- APV bricks hold 4×4×4 = 64 probes; default spacing levels 1, 3, 9, 27 m; each pixel samples the
  8 nearest probes. Denser interiors via local volumes with Override Probe Spacing.
- Lighting Scenarios store per-state probe lighting and can blend at runtime; geometry must not move
  between scenario bakes. Use for normal/emergency/power-off zone states in the spec.
- APV probes cannot be hand-moved; thin walls leak light - keep kit wall thickness (contract) and
  name leak-risk walls; rendering layer masks can isolate (technical-artist).
- Light Probe Groups (if used): probes at light-to-shadow transitions, along paths at standing and
  crouch height, denser where light changes (practitioner rule; verify with technical-artist).
- Reflection probes: Baked (only Reflection Probe Static objects, frozen, lowest cost), Custom
  (own cubemap or dynamic objects frozen at bake), Realtime (updates at runtime, high cost, time
  slicing). Place where reflections change: tunnels, near buildings, ground colour changes.
- Spec: one baked probe per room with glossy/wet/metal surfaces, box matched to room bounds, plus
  probes at strong light transitions; realtime probes only with technical-artist approval.

## Lightmap UVs (UV1 / Mesh.uv2)
- Kit modules: authored UV2 (no overlaps, inside 0-1, margins, angles and relative areas close to
  the mesh); generated UV2 acceptable for props: Hard Angle 88°, Angle Error 8 %, Area Error 15 %,
  Pack Margin 4 px for a 1024 map (Manual), or Calculate from Min Lightmap Resolution/Object Scale.
- State per piece class: UV2 source (authored/generated), Scale in Lightmap intent (hero rooms
  higher, background lower), "probe-lit" flag. Texel numbers: technical-artist (rendering-performance).
- After LOD boundaries change, Recalculate Lightmap Scale on the LOD Group.

## Decals (URP Decal Renderer Feature + Decal Projector)
- Material uses Shader Graphs/Decal; projects onto opaque meshes only (never on transparent glass).
- Technique: DBuffer (albedo / +normal / +metallic, smoothness, AO; needs DepthNormal prepass, not on
  OpenGL/GLES) vs Screen Space (normals reconstructed from depth; recommended on mobile/TBDR).
- No SRP Batcher for decals; batch via GPU instancing with a shared material; pack decals in an atlas
  and pick tiles with the projector UV offset.
- Spec per room: decal list (stain, leak, signage, markings), atlas tile, projector size, count
  cap, max draw distance intent; fallback when decals are off: vertex colour + mesh decal props.
- Text and signage decals take localisation keys (narrative-designer) - see dressing-storytelling.

## Vertex painting (Polybrush 1.1)
- Modes: Sculpt, Smooth, Color, Texture blend, Prefab scatter; not for Unity Terrain; data lives on a
  PolybrushMesh component; needs a vertex-colour-aware shader (technical-artist).
- Spec: channel map from the kit contract (e.g. R wear, G cavity, B wet, A emissive), where each mask
  goes (floor bands, wall bases, under leaks), and the vertex density needed: ask the modeler for edge
  loops where paint must vary (e.g. a 0.3 m floor-wall band).

## LOD, culling, batching (intent fields)
- LOD Group switches by screen-relative height; Cross Fade blends levels (shader must support it).
  Spec per class: LOD count and cull %; interior modules usually rely on occlusion; clutter culls
  early; landmarks never cull inside their intended view distance.
- Occlusion culling suits rooms joined by corridors; dynamic objects can be hidden but never hide;
  doors that open = Occlusion Portals; set Smallest Occluder/Hole with technical-artist (Backface
  Threshold default 100). Mark solid occluder walls; dog-leg corridors break sight (level-designer).
- URP GPU occlusion culling works with the GPU Resident Drawer (Forward+, compute shaders, not GLES).
- Static batching: Mesh Renderers only, ≤ 64,000 vertices per combined buffer; with GPU Resident
  Drawer the manual suggests turning static batching off - the pipeline choice is technical-artist's.
- Repeated props: same mesh + same material (instancing-friendly); no per-instance material copies;
  one master material per family with variants.

## Spec block template (§8-9 add-on)
`Lighting Mode: <mode> | Anchors: <id, cell, mode, shadow, K, tier, states> | Probes: <APV/LPG,
density override, scenarios> | Reflection: <probe per room, box> | UV2: <authored/generated> |
Decals: <technique intent, atlas, cap> | Paint: <channels, bands> | LOD/cull: <per class> |
Occluders/portals: <list> | Static flags: <per class>`

## Sources
- https://docs.unity.com/en-us/engine/6000.0/manual/lighting-overview/lighting-light-sources/components/configuring/lighting-mode/lighting-mode
- https://docs.unity.com/en-us/engine/6000.0/manual/lighting-overview/lighting/probevolumes/concept
- https://docs.unity.com/en-us/engine/6000.0/manual/lighting-overview/reflections/ref-probe-types
- https://docs.unity.com/en-us/engine/current/manual/lighting-overview/direct-and-indirect-lighting/lightmapping/lighting-gi-uvs/reference
- https://docs.unity.com/en-us/engine/6000.0/manual/visual-effects/decals/renderer-feature-decal/reference
- https://docs.unity3d.com/Packages/com.unity.polybrush@1.1/manual/index.html
- https://docs.unity.com/en-us/engine/6000.0/manual/analysis/graphics-performance-profiling/simplifying-distant-meshes-with-level-of-detail-lod/class-lodgroup
- https://docs.unity.com/en-us/engine/6000.0/manual/cameras/occlusion-culling/window
- https://docs.unity.com/en-us/engine/6000.0/manual/analysis/graphics-performance-profiling/in-urp/reduce-draw-calls-urp/reduce-rendering-work-on-cpu/gpu-resident-drawer
- https://docs.unity.com/en-us/engine/6000.0/manual/analysis/graphics-performance-profiling/reduce-draw-calls/draw-call-batching/draw-call-batching
