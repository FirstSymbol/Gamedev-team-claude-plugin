# URP 17.3 (Unity 6.3) shader traps and recipes: passes, Forward+, Render Graph, toon/water/dissolve/outline
Basics (SRP Batcher layout, keywords, variants, warmup) → shaders-urp.md. This file = what breaks in
6.3 and copyable recipe shapes. Facts marked "observed" were measured by the scenario-labs Unity skills
in 6000.3.21f1 on macOS/Metal (verify: Windows/DX12 and Vulkan on the project's devices).

## Every pass must agree
- Displacement and `clip()` must run in ForwardLit, ShadowCaster, DepthOnly AND DepthNormals: clip only
  in forward → a dissolved object still casts its full shadow. Put clip/displace in one shared include
  (`#define` helpers) used by all passes.
- Opaque custom shader with no DepthOnly pass vanishes when Depth Priming is on (Forced, or Auto with
  MSAA off) (6.3 Manual; observed). No DepthNormals pass → missing from SSAO and normal-based outlines.
- DepthNormals writes the RAW world normal (URP 17.3 `DepthNormalsPass.hlsl`; `SampleSceneNormals`
  does not decode). The Manual's `normal * 0.5 + 0.5` example reads back wrong in SSAO/outlines (observed).
- Lightmapped geometry with a custom/toon shader needs a Meta pass and `LIGHTMAP_ON` +
  `SHADOWS_SHADOWMASK` variants, or the bake disappears (lighting-tiers.md).
- One `UnityPerMaterial` CBUFFER inside `HLSLINCLUDE` so all passes share it; `UsePass` or copied
  `LitInput.hlsl` redefines it and breaks the SRP Batcher (Cyanilux). Non-material values → `Shader.SetGlobalX`;
  global arrays max 1023 elements, else `StructuredBuffer`.
- Extra unnamed passes break batching. Second look on the same object: second material (few objects),
  RenderObjects override material (many, loses properties), or custom LightMode drawn by RenderObjects.

## Lights under Forward+ / Deferred+
- `_CLUSTER_LIGHT_LOOP` replaced `_FORWARD_PLUS` (6.1); `_ADDITIONAL_LIGHTS` is ignored by Forward+.
  Copy keyword blocks from the installed `Lit.shader`, not from tutorials (soft shadows have
  `_LOW/_MEDIUM/_HIGH` variants in 6.3).
- `LIGHT_LOOP_BEGIN` skips extra DIRECTIONAL lights (`lightIndex += URP_FP_DIRECTIONAL_LIGHTS_COUNT`):
  loop them first, or a second directional light lights nothing under Forward+ (observed; Unity's own
  Shader Graph 17.3 Toon custom-lighting sample has the same gap).
```hlsl
#if USE_CLUSTER_LIGHT_LOOP   // (verify: macro name in the installed RealtimeLights.hlsl / Core.hlsl)
for (uint li = 0; li < min(URP_FP_DIRECTIONAL_LIGHTS_COUNT, MAX_VISIBLE_LIGHTS); li++) {
    Light l = GetAdditionalLight(li, inputData.positionWS, shadowMask); c += Shade(l, n); }
#endif
uint count = GetAdditionalLightsCount();          // InputData inputData must be in scope
LIGHT_LOOP_BEGIN(count)
    Light l = GetAdditionalLight(lightIndex, inputData.positionWS, shadowMask); c += Shade(l, n);
LIGHT_LOOP_END
```
- Deprecated, still in tutorials: `SHADOWS_SCREEN`, `ComputeScreenPos` → `GetMainLight(shadowCoord)`,
  `GetNormalizedScreenSpaceUV(positionCS)`; screen UV = `positionCS.xy / _ScaledScreenParams.xy`.
- Built-in → URP: `UnityObjectToClipPos`→`TransformObjectToHClip`, `ShadeSH9`→`SampleSH`,
  `UNITY_APPLY_FOG`→`MixFog`, `tex2Dlod`→`SAMPLE_TEXTURE2D_LOD`, `GrabPass`→`SampleSceneColor`
  (transparent queue only). ShadowCaster: `_LightDirection` outside the CBUFFER, `ApplyShadowBias`.
- Mirrored meshes: bitangent = `cross(n, t) * tangent.w * unity_WorldTransformParams.w`.

## Shader Graph 17.3 traps
- Alpha Clipping on WITHOUT "Allow Material Override" writes `#define _ALPHATEST_ON 1` into all 8
  generated passes; no keyword removes it → whole object alpha-tested everywhere (observed). Enable
  the override or use a second opaque material.
- Custom lighting = Unlit target + Keep Lighting Variants (Forward/Forward+ only); multi-light loops
  need a Custom Function (graphs have no `for`).
- Custom Function File mode: unique include guard, every function suffixed `_float`/`_half`, Name
  without suffix, inputs then `out`s, `#ifdef SHADERGRAPH_PREVIEW` branch; uniforms in the file are
  globals only. Agents edit the `.hlsl`, artists keep the graph.
- Shader Graph particle shaders do not implement procedural instancing: mesh particles silently fall
  back to CPU dynamic batching (vfx.md §Particle shaders).
- Graph Settings bind every pass; keyword Reference names get a leading `_`; Enum keywords become
  `REFERENCE_SUFFIX`.

## Render Graph renderer feature (Compatibility Mode hidden behind `URP_COMPATIBILITY_MODE` in 6.3, removed in 6.4)
- Post effects missing for no reason: check the URP Renderer's `postProcessData` is assigned before
  debugging Volumes; when it is null every post effect is silently off (G-132).
- Feature = manager (settings, gate), pass = worker. `RecordRenderGraph` only declares; render
  functions are `static`; `AddRenderPasses` runs per camera per frame: no allocations, check the
  Volume component there (not in Record), skip preview/reflection cameras.
- Blit once into a new texture, then `resourceData.cameraColor = destination` (no copy-back: one fewer
  full-screen pass on TBDR). Never read and write the same texture in one pass; temp textures without
  MSAA/depth (`GetTextureDesc(src)`, rename, `clearBuffer = false`).
- Inject post effects at After Rendering Post Processing; After Rendering follows the final blit
  (6.2+) and fails on the back buffer. `ConfigureInput(Depth/Normal)` or the pass's
  `requiresIntermediateTexture` makes the inputs exist.
- `AddUnsafePass` forfeits pass merging; framebuffer fetch (`SetInputAttachment`,
  `LOAD_FRAMEBUFFER_X_INPUT`) keeps TBDR passes on chip. A pass nobody reads is culled.
- Zero-code option: Full Screen Pass Renderer Feature + Fullscreen Shader Graph (Fetch Color Buffer
  binds `_BlitTexture`; keep Pass index 0; no Volume blending). Custom feature when you need Volume
  control, several passes or custom textures.
- "Effect does nothing" → the feature is missing from one renderer/quality level; list features on
  every URP asset. Shader via `Shader.Find` → serialized reference or `Resources`.

## Recipe shapes (one 0..1 field, one threshold, two colours; verify by probing pixels)
| Effect | Core | Gotchas |
|---|---|---|
| Toon | half-Lambert → `smoothstep(t, t + soft, x) * shadowAtten`, then tint floor; rim = Fresnel × N.L step 0.5 | `soft` floor > 0 (smoothstep divides by it); sample lightmap/probes or the bake vanishes; extra lights via the loop above |
| Water | depth fade = saturate((sceneEyeDepth − surfaceEyeDepth) / d) drives colour, alpha AND normal strength (calm shore) | needs Depth Texture on EVERY URP asset that renders it (mobile template has it off → solid foam, observed); two normal maps panning opposite (Time/50, −Time/25), blend with RNM not add; world-XZ UVs; Cast Shadows off |
| Dissolve | object/world-space noise vs per-object `_Amount` → `clip`; emissive band = same test shifted by edge width | clip in all passes; edge HDR (1.2, 0.35, 0.03) kept orange, (4, 1.1, 0.15) washed to cream under Neutral (observed) → 1-1.5x + Bloom; per-object amount via `SetShaderUserValue`, not Sine Time |
| Outline (full-screen) | Roberts cross on depth + normals; colour edges only for flat-coloured scenes | threshold floor 0.01; needs DepthNormals passes on custom shaders |
| Outline (hull) | inverted hull pass along smoothed normals baked into UV/vertex colour | second material or RenderObjects (batching rule above); normals from `studio:blender-mcp` (scripts) toon_setup.py |
| Ghost behind walls | `ZTest GEqual`, transparent queue | extra pass → second material |
- Per-object values: `MeshRenderer`/`SkinnedMeshRenderer.SetShaderUserValue(uint)` (not on `Renderer`),
  read `unity_RendererUserValue`; SRP Batcher friendly. `MaterialPropertyBlock` breaks the batcher.
- Rec. 709 luminance (0.2126, 0.7152, 0.0722) on linear colour; queues Geometry 2000, AlphaTest 2450,
  Transparent 3000. Transparent = `ZWrite Off` + Transparent queue (RenderType is only a tag).

## Compute shaders
- Runs on Metal, Vulkan, DX11/12, GLES 3.1+ (4 buffers guaranteed); not GLES 3.0 / WebGL 2; Web only
  via WebGPU (experimental in 6.3). Same for GPU Resident Drawer and STP: no GLES.
- Thread groups 64x1x1 or 8x8x1, ceil-divided dispatch + bounds check (out-of-bounds can crash non-DX
  GPUs); bind every declared resource; new buffers can hold NaN; ping-pong, never blur in place.
- Metal: no texture atomics, no `GetDimensions` on buffers (pass sizes); `RWTexture<T>` must match the
  RT format on GL/GLES/Vulkan; no `//` comment on a `#pragma kernel` line; geometry shaders don't run on Metal.
- GPU-driven grass/instances: compute writes instance data, `Graphics.RenderMeshIndirect` +
  `GraphicsBuffer.IndirectDrawIndexedArgs` reads it; avoid per-frame CPU→GPU copies.

## Graphics API portability
- Flat (`nointerpolation`) per-primitive values read the provoking vertex: LAST on GLES/WebGL, FIRST on
  D3D/Metal/Vulkan. Order indices per API (keep a desktop OpenGL fallback) (G-069).
- New graphics API (e.g. WebGPU): prove shaders compile in an editor test with
  `ShaderUtil.GetShaderData(shader).GetPass(p).CompileVariant(..., ShaderCompilerPlatform.X, ...)`
  instead of waiting for a player build (G-074).

## Measuring shader cost
- Instruction count is a poor proxy (loops count at max trip, float4 ≈ 4x float, `sin` ~16 cycles vs
  4 for a multiply on Radeon - Cloward). Observed per 1080p full-screen draw (Apple M5 Max): 64 MADs
  0.007-0.033 ms, 64 `sin` 0.29-0.42 ms, 64 float4 `sin` 0.89-1.66 ms.
- Desktop PlatformDefault compiles `half` as `float`: half gains are proven only on the mobile device.
- Editor A/B: interleave runs, warm up, `ShaderUtil.allowAsyncCompilation = false` or the placeholder
  shader gets timed. Device numbers and method → `studio:unity-performance`.

## Sources
- https://github.com/scenario-labs/skills (MIT; skills/game-engines/unity/scenario-unity-shaders, ported from edemaistre/unity-expert-skills)
- https://docs.unity3d.com/6000.3/Documentation/Manual/urp/writing-custom-shaders-urp.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/urp/render-graph.html
- Unity forum: Planned breaking changes in Unity 6.4 (URP_COMPATIBILITY_MODE in 6.3, removal in 6.4) https://discussions.unity.com/t/planned-breaking-changes-in-unity-6-4/1682100
- https://docs.unity3d.com/Packages/com.unity.shadergraph@17.3/manual/Custom-Function-Node.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/class-ComputeShader.html
- https://www.cyanilux.com/tutorials/urp-shader-code/
- https://www.youtube.com/watch?v=E82XxlXMJs4 (Ben Cloward, shader cost)
