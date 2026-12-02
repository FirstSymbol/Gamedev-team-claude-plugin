# VFX: Particle System (Shuriken) vs VFX Graph, budgets, optimization

## Decision
| Criterion | Particle System (built-in, CPU) | VFX Graph (`com.unity.visualeffectgraph`, GPU) |
|---|---|---|
| Scale | hundreds-thousands of particles | up to millions |
| Platforms | everything incl. GLES, low-end mobile, Web | needs compute + SSBO; no OpenGL ES; mobile and URP "not out of preview" per package docs (still so in 17.3 / Unity 6.3) |
| Physics | collides with Unity physics, triggers, `OnParticleCollision` | depth-buffer collision, SDFs, signed-distance/vector fields; no physics callbacks |
| CPU access | per-particle read/write from C# (`GetParticles`/`SetParticles`) | exposed properties + events (`SendEvent`, `VFXEventAttribute`); GPU readback costly |
| Authoring | Inspector modules | node graph, Shader Graph outputs, subgraphs |
| Pipelines | BiRP, URP, HDRP | URP, HDRP (URP: no gamma color space) |
| Culling / bounds | automatic bounds | must set bounds (manual or recorded) - wrong bounds = popping or no culling |
- Rule: mobile/Web/low-end or gameplay-coupled effects (hits that need callbacks) → Particle System.
  PC/console/high-end, massive ambient effects (rain, swarms, magic storms) → VFX Graph.
- Mixed projects fine; one effect = one system. Check `SystemInfo.supportsComputeShaders` and provide
  a Particle System fallback when shipping VFX Graph on mixed-capability platforms.

## Budgets (set per tier in the tech-art budget; heuristics, verify on device)
| Tier | Live CPU particles on screen | Overdraw layers in hot spots | Notes |
|---|---|---|---|
| Low mobile | ≤ ~300-500 total | ≤ 2-3 | unlit, small sprites, no soft particles |
| Mid mobile | ≤ ~1000-2000 | ≤ 4 | limited lit particles |
| PC/console | 10k+ CPU, 100k-1M+ GPU (VFX Graph) | measure | lit, soft, distortion OK within budget |
- Fill-rate (overdraw) usually limits mobile VFX before particle count does: large transparent quads
  near the camera are the classic killer.

## Particle System optimization
- Max Particles cap per system; Ring Buffer mode for persistent decals/trails.
- Culling: offscreen systems pause only in procedural mode. Procedural mode is lost with World
  simulation space, Collision, Sub Emitters, Trails, External Forces, complex curves, or values
  changed from script at runtime - Inspector icon tooltip lists the reasons
  (`ParticleSystem.proceduralSimulationSupported`). Keep ambient looping effects procedural.
- Prefer Simulation Space Local for attached effects; scaling mode explicit.
- Collision module: Planes or low-quality World collision with collides-with layer mask; it's CPU-expensive.
- Mesh particles: low-poly meshes, GPU instancing on the renderer (`Enable GPU Instancing` in Renderer module).
- Sorting: one material per effect where possible (shared atlas texture) to keep batching;
  sort mode only when needed.
- Trails/Ribbons: cap vertices (lifetime, min vertex distance).
- Pool effect instances (`ObjectPool` / pre-instantiated), `Play/Stop` not `Instantiate/Destroy`; stop
  emission with `StopEmitting` so live particles finish.
- Sub-emitters multiply counts - budget them explicitly.

## VFX Graph optimization
- Capacity per system = memory reserved upfront; set realistic capacity, not 1M by default.
- Bounds: use "Recorded" bounds or explicit; enable culling flags; set Culling State to pause when invisible.
- Update/Output contexts cost per particle; strip unused attributes; use `Particle Strip` carefully.
- Shader Graph outputs: keep shader cheap; lit outputs and soft particles cost depth texture reads.
- Instancing (VFX Graph 17 / Unity 6): on by default; many identical VFX instances batch. Assets using
  Output Mesh or Output Event Handlers can't be instanced (17.3 manual).
- Events from gameplay via `VisualEffect.SendEvent(id, attr)`; cache `Shader.PropertyToID`/`VisualEffect` IDs.
- Scalability: expose spawn-rate/capacity multipliers per quality level.

## Content techniques (cheap looks)
- Flipbooks (texture sheet animation) instead of high counts; motion vectors flipbook blending for smoothness.
- Pack masks in RGBA (alpha + emission + distortion mask).
- Cut out transparent waste: use tight meshes (Sprite mesh type Tight / custom quad shapes)
  instead of full quads for large sprites - reduces overdraw significantly.
- Fake lighting in texture/vertex colors; HDR color + bloom for glow rather than many additive layers.
- Distortion/refraction requires opaque texture copy (URP) - one effect class per tier.
- Shaders for VFX: unlit, `half`, 1-2 samples; additive/premultiplied blend; avoid alpha test on big quads.

## Gameplay readability first (Keyser, ex-Riot; Nordeus)
- Primary shape = the gameplay boundary (visual radius 0.85-1.2x the damage radius); secondary shapes
  add flavour and never override it. Effect ends with its gameplay state (tail < 0.5 s after stop).
- Brightness is a budget by importance: idle < basic attack < defensive < damaging < game changer <
  ultimate; review with the worst-case copy count on screen (default 20), not one effect.
- Mobile low-end LOD: drop the least important layer (fluff particles) first - tag primary vs
  secondary at authoring time.
- Hit feedback keys on the hit collider's identity in the shot-feedback path (analytic segment test
  for cosmetic shells sized around the gameplay collider); never a volume test or an extra collider on
  the shot layer - one changes other impacts, the other changes hit claims (G-273).

## Mobile backbone: textures moving over meshes (Nordeus, shipped mobile PvP)
- ~90% of shipped effects = scrolling/eroding textures on meshes; particles are fluff, max 100 per
  emitter. Overdraw hurts more than draw calls. Observed: one ring mesh shockwave drew 1 layer
  (0.037 full-screen equivalents at peak) vs 5-7 layers / 0.35 FSE for a 36-puff ring.
- Draw calls per spell (by gameplay level): high-level 8-10, low-level 5-6, multi-target 2-3 per
  instance. VFX textures 256 typical, 512 max; everything compressed except LUTs; VFX meshes
  triangulated before export (vertex alpha interpolates as authored); max 10 bones, 2 influences.
- No post on the low tier → fake glow with an extra additive element. Renderer Max Particle Size
  (~0.35 on mobile) stops a close explosion filling the screen.

## Uber VFX shader + Custom Data (one material, many variants)
- Grayscale R coloured by a LUT ramp, G emission, B alpha override, linear UV fade, erosion with
  black/white points, optional second alpha texture; Blend/Cull per material; `shader_feature_local`
  per feature set on the material asset, never toggled at runtime.
- Per-particle values (erosion curve, random UV offset, wipe, hue) come from the Custom Data module
  through custom vertex streams ("a random number cannot be made in a shader" - Hovl). Stream order is
  a contract: wrong/default streams → the shader reads zeros (flat, no erosion). `SetActiveVertexStreams`
  (6.3; `EnableVertexStreams` deprecated).
- Channel-packed data textures import sRGB OFF (as sRGB a 0.5 gray reads 0.21 → dark, over-eroded).
- Mesh particles read mesh vertex colours as 8-bit: author with `Mesh.SetColors(List<Color32>)`;
  float colours arrive as garbage (observed).

## Particle shaders in 6.3 (Fred Moreau, Unity)
- Shader Graph shaders do not implement procedural instancing: a Shader Graph material on Mesh-mode
  particles silently falls back to CPU dynamic batching (observed: 5,000 mesh particles 1.51 ms vs
  0.89 ms main thread with URP Particles/Unlit, same draw calls). Fix in 6.3: String-mode Custom
  Function injecting `#pragma instancing_options procedural:ParticleInstancingSetup` + include URP
  `ShaderLibrary/ParticlesInstancing.hlsl`; never add `PROCEDURAL_INSTANCING_ON` as a multi_compile.
  6.6 adds Preprocessor Directives and particle nodes.
- Instanced particle data lives in `unity_ParticleInstanceData[unity_InstanceID]` (not vertex colour/UV);
  custom data needs a redefined `UNITY_PARTICLE_INSTANCE_DATA` struct ordered like the streams.
- URP particle shaders have no ShadowCaster pass ("Cast Shadows" does nothing); URP distortion samples
  the opaque texture (no transparents) → draw distortion BEFORE the glow it surrounds (lower order /
  Sorting Fudge), else the glow vanishes (31% light left, observed).
- Legacy particle shaders still draw in URP 6.3 (nobody notices) but get no URP features: migrate.

## Craft rules with numbers
| Element | Value | Source |
|---|---|---|
| Muzzle flash life | 0.1-0.2 s, burst only, cone sparks angle 10-15 | Gabriel Aguiar |
| Fast projectile trail time | 0.15-0.2 s (preview at 1 s) | Gabriel Aguiar |
| Slash | mesh particle + dissolving texture, 1 burst, lifetime ≈ swing (~0.3 s) | Hovl Studio |
| Explosion layers | sparks (life 0.2-0.8, burst 15-25) + flash (life 0.1, burst 1) + fire + smoke (Order -1) | Gabriel Aguiar |
| Impact decals | dark scorch 1.75-2 then emissive core 0.75-1.3 (relative size) | Gabriel Aguiar |
- Layers with one job: dark alpha body, additive heat, glow on top ("always above all else"), sparks;
  distinct sorting orders (equal orders flicker). No linear curves except loops; fast + slow mixed; a
  burst when a loop starts; variant sheets as a random FIXED frame per particle; sparks shrink, fire grows.
- Soft edges from motion blur, not Gaussian; pixels never touch the texture border; import at the
  size the particle reaches on screen at its closest. Shaped elements (slashes, trails) erode; soft
  volumes fade alpha. Emissive energy stays unlit; smoke lit or six-way when lighting changes.
- Spawn code reseeds per instance (fixed seeds = identical shots); pool with Clear + Play, prewarm at load.

## VFX Graph facts (17.3)
- Memory = stored attributes × capacity: attributes written in Initialize/Update are stored, in
  Output are not (moving Set Color to Output: 4.2 → 3.4 MB). Capacity near the real alive count.
- `SendEvent`/`Simulate` are deferred to the next `VisualEffect.Update`; `aliveParticleCount` reads
  -1 until the first readback, then refreshes ~every 60 frames - never assert on the send frame.
- Bounds too large silently disable culling (check `VisualEffect.culled` after turning the camera
  away); Recorded bounds ship placeholders until recorded and applied. Sorting costs a dispatch: off
  where order doesn't matter. Output Mesh / Output Event Handlers disable instancing.
- Over-life blocks after a Set block must use Multiply composition or they overwrite it. Wiring an
  Event context into Spawn removes the implicit OnPlay. Spawn Over Distance skips frames above
  50 units/s (VelocityThreshold). Missing exposed property `GetX` returns the default silently.
- Six-way smoke: bake light not colour; cheap ALU, heavy memory → small motion-vector texture
  (~256²), halve frames; octagon/subdivided quads for per-vertex probe lighting.
- One global drives a phenomenon everywhere (rain intensity): shared `.hlsl` for Shader Graph Custom
  Function and VFX Custom HLSL; give level designers one MonoBehaviour that drives VFX props, light and material.
- VFX Graph on Android only on a high-end URP subset; Web only via WebGPU (experimental in 6.3).

## Debug & measure
- Scene view Overdraw / URP Rendering Debugger (Overdraw mode) to see hot spots.
- Particle System: Profiler `ParticleSystem.Update`/`ScheduleGeometryJobs`; VFX Graph: VFX
  Control panel + GPU timings in Frame Debugger / platform tools.
- Test worst case: max simultaneous effects in a real combat scene on the lowest device; record
  GPU ms with and without VFX.
- Full-screen overlay vs a reference: gate where and how the darkness is built (edge-mid vs corner
  p90, clear-zone outline, zone ahead of a growth front, darkening derived from the pattern's own
  density), measured the same way on the reference; total coverage alone passes a vignette with
  stickers (G-244). Dense fractal detail (branches, cracks): bake an offline data mask (thickness
  relative to radius inside, absolute px outside, min drawn width, ink-density channel) and drive
  levels by thresholds within the GPU budget; preview on CPU first (G-305).
- Linear project: CPU previews model the exact sRGB transfer (linear toe, not pow 2.2); a spec's
  perceptual overlay alpha a is output as 1-(1-a)^2.2 under `#ifndef UNITY_COLORSPACE_GAMMA`; verify
  luma on a grey-128 frame (G-245).

## Checklist
- [ ] System choice matches platform tier; VFX Graph has fallback if any target lacks compute.
- [ ] Max particles/capacity, bounds and culling configured; effects pooled.
- [ ] Overdraw in worst-case scene within tier limit (screenshot of overdraw view attached).
- [ ] Materials shared/atlased; shaders unlit/half on mobile.
- [ ] Scalability multipliers wired to quality levels.

## Sources
- Unity Manual: Choosing your particle system solution https://docs.unity3d.com/Manual/ChoosingYourParticleSystem.html
- VFX Graph 17.3: System requirements https://docs.unity3d.com/Packages/com.unity.visualeffectgraph@17.3/manual/System-Requirements.html
- VFX Graph 17.3: Instancing https://docs.unity3d.com/Packages/com.unity.visualeffectgraph@17.3/manual/Instancing.html
- Unity e-book: The definitive guide to advanced visual effects (Unity 6 ed.) https://unity.com/resources/creating-advanced-vfx-unity6
- Unity how-to: Mobile optimization part 2 (transparency, overdraw) https://unity.com/how-to/mobile-game-optimization-tips-part-2
- Unity blog: #UnityTips ParticleSystem performance - culling https://unity.com/blog/engine-platform/particlesystem-performance-culling-tips
- Scripting API: ParticleSystemCullingMode https://docs.unity3d.com/ScriptReference/ParticleSystemCullingMode.html
- scenario-labs Unity expert skills (MIT), scenario-unity-vfx https://github.com/scenario-labs/skills
- Fred Moreau (Unity): Shuriken particles and Shader Graph https://discussions.unity.com/t/shuriken-particles-shader-graph/1669355
- VFX Graph 17.3: Component API https://docs.unity3d.com/Packages/com.unity.visualeffectgraph@17.3/manual/ComponentAPI.html
- Jason Keyser, VFX for gameplay https://www.youtube.com/watch?v=BOE8osaPzOY ; Nordeus Spellsouls VFX (Unite Europe 2017) https://www.youtube.com/watch?v=YZWKdw03Gls
- Pack lessons G-244, G-245, G-273 (`lessons/technical-artist.md`)
