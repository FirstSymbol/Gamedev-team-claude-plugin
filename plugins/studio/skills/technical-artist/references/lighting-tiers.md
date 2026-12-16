# Lighting setup and URP quality tiers (Unity 6.3 / URP 17.3)
Cost levers and GPU diagnosis → rendering-performance.md. Pipeline mechanics → `studio:stack-unity`
(rendering-and-pipelines). Numbers marked "observed" come from the scenario-labs Unity skills run in
6000.3.21f1 on macOS (verify: Windows, the project's devices). 6.7 lighting changes (Surface Cache GI,
AgX, baked occlusion culling deprecated): rows below and `studio:stack-unity` (version-gates).

## Order of work
1. Report the pipeline first: URP asset per Quality level, its renderer, features, its Volume profile.
   The asset that renders is the active Quality level's - edit that one, on every tier.
2. Tiers as data (asset + renderer + quality settings + profile per tier), read back in a fresh
   process: 0 mismatches before lighting work.
3. Bookmark cameras + 18% gray cards (sun, shade, one per zone) + a chrome ball indoors.
4. Exposure first, lights second (Donzallaz): URP 6.3 has Fixed exposure only (no EV, no physical
   light units) → one Post Exposure per zone under the chosen tonemapper, then solve the sun from the
   sunlit card (`I_new = I × 2^-EV(card)`), other lights by ratio. Gate: sunlit card within half a
   stop; sun-to-shade ≤ 4 stops.
5. Audit, bake preview, bake final. 6. Reflection probes and leaks. 7. Grade. 8. Measure per tier.

## Tonemapper and grade
- Choose the tonemapper early: Neutral for lookdev; ACES darkens (≈ -1.4 EV measured) → re-solve
  exposure under it. 6.7+: AgX (desaturates bright areas toward white, keeps hue; Contrast and Mid
  Grey knobs) - pick it before lookdev too and re-solve the gray cards under it. Expect gray after baking; fix in post (contrast, saturation, Shadows Midtones
  Highlights pushed too far, then dialled back). Gate: clipped ≤ 5%, crushed ≤ 30%.
- One Grading Mode (HDR) and one LUT size on every tier, or tiers drift apart after grading.
- Volume stacking in Unity 6: Graphics default profile → active URP asset's profile → scene volumes
  (per parameter). Cost fields (bloom quality, DoF, SSAO, APV leak mode) go on each TIER's asset
  profile; scene volumes win on every tier, so per-tier cost set there leaks PC cost to mobile (measured).
- EV100 anchors (real world, use as ratios): sun 14, overcast 10, sunset 8, bright interior 6, dark interior 1.

## Tier defaults (starting point; device tests decide)
| Setting | PC | Mobile |
|---|---|---|
| Rendering path | Forward+ | Forward |
| Depth / Opaque Texture | depth on | off unless needed (Opaque Texture also drops MSAA without StoreAndResolve) |
| MSAA / AA | 4x or TAA/STP | 2x or FXAA; render scale 0.85 |
| HDR | 32-bit | per art need |
| Main shadows | 2048 over 60 m, 2 cascades, soft Medium | 1024 over 30 m, 1 cascade, soft off, bias 0.1 / 0.5 |
| Additional-light shadows | on | off |
| Mixed lighting | Distance Shadowmask | Shadowmask (static sun shadows baked) |
| Post | SSAO Downsample, APV leak Quality | Bloom Kawase/Dual, Half/Quarter, ≤ 5 iterations, no HQ filtering, no DoF, no SSAO, APV leak Performance |
| GPU Resident Drawer | when draw calls bind the CPU | no GLES |
- Wide device spread: add a low tier (Simple Lit, no realtime shadows). TAA/STP never with MSAA,
  camera stacking or dynamic resolution; STP forces TAA, needs compute, never GLES.
- Template mobile shadow bias 1 / 1 leaked a sawtooth sun along a wall-ceiling joint (1,723 px);
  0.1 / 0.5 → 9 px; baked sun (Shadowmask/Subtractive) → 0 (observed).
- Distance Shadowmask rendered on Forward+ exactly as on Forward in 6000.3.21f1 despite the feature
  table (observed; verify on your build).

## Shadows
- Distance before resolution: 1024 over 10 m (102 texels/m) beats 2048 over 40 m (51 texels/m).
  Max Distance = farthest dynamic shadow the player sees; last cascade ends at the last caster.
- Stylized soft-shadow rooms: 1024 was the sweet spot; higher read "too crisp" (URP e-book).
- Additional-light shadow atlas: spot 1 map, point 6, max 16 maps (6.3 Manual).
- A shadowmask texel holds 4 shadowed Mixed lights: a 5th overlapping Mixed light is frozen as fully
  baked → make extras Baked or Realtime.

## Global illumination
- Bake what does not move. Memory knobs: texel density, max lightmap size, directional mode,
  shadowmask. Bake-time-only knobs: samples, bounces (denoiser floor ~256 samples).
- Scale In Lightmap: 0.2 background, 1 play area (Continisio). Small props: Contribute GI ON with
  Receive GI = Light Probes (else no contact shadow, and realtime shadows under Shadowmask).
- Lightmaps vs APV: lightmaps sample 3-4x cheaper (0.20 vs 0.67-0.83 ms, PS4 1080p) but use ~3x the
  memory (42.7 vs 14.5 MB) - Unity APV talk 2024. Phones: lightmaps for static geometry, APV (or
  Light Probe Groups without compute) for dynamic objects; open/changing layouts: APV only.
- Subtractive = cheapest mixed mode for low-end stylized (interior set 0.67 MB vs 1.33 MB Shadowmask, observed).
- APV leak ladder: wall thickness near probe spacing → APV biases (0.1 / 0.175) → Rendering Layer
  masks (max 4, needs Use Rendering Layers on EVERY URP asset, rebake) → Probe Adjustment Volume last.
- GPU lightmapper only on Apple Silicon (no CPU fallback); CPU lightmapper deprecated in 6.6 (→ Unity
  Compute Light Baker or Progressive GPU; re-check the look), OptiX in 6.5. Bakes need a graphics
  device: `-nographics` cannot bake (verify: Windows build machine GPU).
- Realtime GI by version: up to 6.6 Enlighten Realtime GI (BiRP/HDRP); 6.7+ Enlighten is deprecated
  and URP gets **Surface Cache GI** (realtime indirect diffuse, no bake, no lightmap UVs; renderer
  feature + Volume override; replaces baked GI rather than adding to it; needs Static Batching off and
  Default Mesh Buffer Target = Raw). Choose per tier with device numbers; default stays baked on phones
  until measured (verify: platform support in the 6.7 Manual).
- Custom/toon shaders on lightmapped geometry must sample lightmaps, shadowmask and probes and have a
  Meta pass, or the bake vanishes (shader-recipes-urp17.md).

## Reflections and interiors
- The sky is the default interior light: without baked GI and a local probe, glossy interiors
  reflect sky blue (a smoothness-0.3 table read gray-blue until a probe existed).
- One box reflection probe per zone (importance 2, blend 0.25 m). Gate: mid-smooth surfaces indoors
  not sky-tinted (blue minus red ≤ 0 on the chrome ball/card).

## Tile-based GPUs (bandwidth is the budget)
- Forward, no depth/opaque texture unless needed (copy After Transparents), no soft shadows, MSAA 2x;
  each extra full-screen pass costs ~1-2 ms on a Quest 2-class GPU (Keeble).
- Render Graph native passes (mobile, observed): depth off 6, depth copy After Opaques 8, After
  Transparents 7 - a depth copy After Opaques or the Opaque Texture splits the opaque/skybox/transparent
  pass. Check in the Render Graph Viewer (can attach to a device player in 6.3).
- Depth Priming on + custom shaders without DepthOnly/DepthNormals → objects vanish once MSAA is off.
- GPU Resident Drawer prerequisites: BRG Variants Keep All, SRP Batcher, Forward+, static batching
  off - else nothing batches (observed 2,450 → 22-38 draw calls for 900 cubes when the chain is right).

## Stylized lighting
- Stylized is a production choice: one palette texture, triplanar world noise, one shared shader
  (Kyle Banks: 7 samples over 3 textures, fine on Switch); Simple Lit on the low tier.
- Toon ramp on the URP Unlit target with Keep Lighting Variants that still samples lightmaps,
  shadowmask and APV; Simple Lit variants for the low tier.

## Checklist
- [ ] Every Quality level has its own URP asset; tiers read back with 0 mismatches.
- [ ] Gray cards within band under the final tonemapper; clipped ≤ 5%, crushed ≤ 30%.
- [ ] Shadow distance set by the farthest visible dynamic shadow; bias tested on thin walls.
- [ ] Bake within memory budget; no lightmap UV warnings; ≤ 4 shadowed Mixed lights per surface.
- [ ] Box probe per interior zone; no sky tint indoors; leak ladder applied.
- [ ] Cost fields on tier profiles only; mobile reads as the same image (≈ 0.35 EV, 15% saturation of PC).
- [ ] Opaque/skybox/transparent in one native pass on phones (Render Graph Viewer).

## Sources
- https://github.com/scenario-labs/skills (MIT; skills/game-engines/unity/scenario-unity-rendering-lighting)
- Pierre Yves Donzallaz, lighting and exposure https://www.youtube.com/watch?v=yqCHiZrgKzs
- Ciro Continisio, baked lighting in Unity https://www.youtube.com/watch?v=hMnetI4-dNY
- Unity, Adaptive Probe Volumes (2024) https://www.youtube.com/watch?v=IpVuIZYFRg4
- Kyle Banks, stylized lighting https://www.youtube.com/watch?v=1agSNKuAfTM
- Ryan Keeble, mobile/XR bandwidth https://www.youtube.com/watch?v=bl0vKZkzNOs
- Unity e-book: Introduction to URP for advanced creators (Unity 6) https://unity.com/resources/introduction-to-urp-advanced-creators-unity-6
- Unity Manual 6.7: New in Unity 6.7 (Surface Cache GI, Enlighten deprecation, AgX) https://docs.unity.com/en-us/engine/6000.7/manual/whats-new/unity67
- Unity Manual: Upgrade to Unity 6.6 (CPU lightmapper deprecated) https://docs.unity.com/en-us/engine/6000.7/manual/upgrade-guides/upgrade-guide-unity66
