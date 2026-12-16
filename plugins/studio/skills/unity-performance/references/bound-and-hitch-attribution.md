# Bound classification, hitch attribution, field numbers (Unity 6.3)
Read when: classifying what bounds a frame, attributing a spike or first-use hitch, forecasting a
settings win (GRD, graphics jobs, warm-up), or reviewing a perf pass for classic mistakes.
Field numbers below come from Unity talks and a live 6000.3.21f1 / URP 17.3 run on macOS (Apple
Silicon) by the source project; re-measure on your target (verify: Windows/DX12, Android/Vulkan).

## Classify the bound (signature -> next tool)
| Signature | Bound | Next step |
|---|---|---|
| Main thread long; render thread waits in `Gfx.WaitForGfxCommandsFromMainThread` | main thread | scripts, physics, animation, UI rebuild markers |
| Main short, render thread long, many SetPass, GPU starved | render thread (submission) | SRP Batcher compatibility, GRD, fewer cameras (routing table in platform-il2cpp-mobile-web.md) |
| Main waits in `Gfx.WaitForPresentOnGfxThread`; Display Stats "CPU Present Wait" high | GPU | native GPU timing, then pixel-bound test |
| Main waits in `WaitForJobGroupID` | worker threads / sync points | job sizes, schedule early and complete late, Burst (burst-jobs-collections.md) |
| Main idles in `WaitForTargetFPS` | within budget | nothing to fix on this row; check thermals over time |
| Frame time flat, one frame huge | hitch | attribution table below |
- GPU timing needs a native tool: PIX, Nsight, RenderDoc (Windows/Android), Xcode GPU capture /
  Metal System Trace (Apple). The Frame Debugger shows structure, never timings.
- Rendering Debugger > Display Stats (CPU main, CPU render, Present Wait, GPU frame, per-pass GPU
  table under Profiling Scopes) is the fastest first read in a windowed player.
- Pixel-bound test: lower render scale, lower texture Max Size or a trivial shader; frame drops =
  pixel bound (then STP at a fixed scale for a fixed device class, dynamic resolution when load or
  heat varies, depth priming, less transparency). Field case: 4x pixels gave 1.2x GPU time and the
  CPU main thread was longer than GPU: render scale would not have helped.
- GPU occlusion culling only pays when vertex bound (it adds a visibility buffer).
- Polygon density beats polygon count: a one-pixel triangle costs 4 pixel-shader invocations (2x2
  quads). Gate: <= 1 triangle per rendered pixel; Mesh LOD (6.2+) took a dense scene from 7.1 to 0.12.
- Black-box an unknown system by changing one input (collider shape, canvas count, hierarchy depth).

## Attribute every hitch before fixing
| Marker / sign in the spike frame | Cause | Fix |
|---|---|---|
| your `ProfilerMarker` + `ProfilerCounterValue` jump (e.g. Spawned 0 -> 3,000) | burst spawn | pool and prewarm behind a transition; `InstantiateAsync` alone moved a 17 ms spike to 83 ms later |
| `GC.Collect` | allocations | count bytes and calls; GC.Alloc sample ms is NOT the cost (54,021 allocs shown 1.01 ms caused 19.97 ms of collection) |
| `Shader.CreateGPUProgram` (render thread) | first-use shader/PSO compile, ~250 ms each on modern APIs | trace a `GraphicsStateCollection` in a dev player, `WarmUp()` during loading (field: 18 compiles -> 0 for 3.6 ms at load) |
| `Physics.BakePhysXCollisionMeshData` | MeshCollider cooking on instantiate/activate | Prebake Collision Meshes; runtime meshes `Physics.BakeMesh` in a job at load (48-80 ms -> 0) |
| `Mono.JIT`, FMOD/SDK init in frame 0 | JIT / plugin init | IL2CPP for verdicts; stagger SDK init; warm-up does not fix it |
| several physics steps in the next frame | catch-up after a long frame | fix the long frame; never raise Maximum Allowed Timestep without design sign-off |
| sync load / `Resources.Load` | blocking IO | async load behind a transition |
| `Debug.Log` per frame | logging (48.55 of an 80 ms dev frame; 33 us per call with ScriptOnly stack traces vs 3 us with None) | strip logs in hot paths; stack traces None for timing builds |
- Keep markers and counters in streaming, spawn and pooling code permanently; Deep Profile only to
  find what fills an unexplained gap, then replace it with a marker (Deep Profile timings inflate).
- Allocation call stacks find the real allocator (Hierarchy blames the caller, the stack shows
  `String.Format` elsewhere). A closure in a rarely taken branch still allocates: move captured
  locals inside the branch.
- Monitor/probe code must itself be allocation-free (preallocated buffers, no per-frame formatting).

## Field numbers (forecast with the conservative column)
| Change | Stress case | Shipped-game expectation |
|---|---|---|
| GPU Resident Drawer | 4.4x (2M instances); 2.7-2.8x player on 3,000 spheres | ~1.45-1.5x standalone (2.07x in Editor for the same game) |
| MPB tint -> 8 Material Variants | 5,946 -> 33 SetPass; 58 -> 6.2 ms player frame | GRD cannot take MPB renderers: fix MPB first |
| Graphics jobs on DX12 | Split 217 / Legacy 199 / plain 176 / Native 161 fps | confirm Split on DX12/Vulkan targets; A/B on Android |
| Extra camera on low-end mobile | up to 1 ms CPU each (preparation can exceed rendering) | one camera, lean renderer if a second is unavoidable |
| Autoconnect Profiler | up to 10 s startup | off in builds you time |
| First launch of a new build | 212 vs 22 ms frame | discard the first launch |
- GRD prerequisites (silent no-op otherwise): BatchRendererGroup Variants = Keep All, every URP
  renderer Forward+ or Deferred+, static batching off, material GPU Instancing off. GRD draws show
  as "Hybrid Batch Group" in the Frame Debugger; every other draw is a fallout (MPB, LPPV, realtime
  GI, non-DOTS shader, skinned) to explain.
- GameObjects in URP 6.3: SRP Batcher + GRD; non-GameObject masses: `Graphics.RenderMeshInstanced`
  / `RenderMeshIndirect`; meshes under 256 vertices: combine instead of instancing.
- Invisible UI still costs fill: disable covered or alpha-0 canvases, never fade to 0 and leave them.
- Memory: resident is the number (0.75 GB untracked was 140 MB resident); Editor memory ~5x the
  player's; budget System Used Memory <= 70 % of RAM (50 % on 2 GB phones); on laptops check Gfx
  Used Memory vs VRAM: paging and VRAM overflow stutter on their own.
- Data layout first: 200,000 objects' Update 27 ms -> 0.13 ms via manager + structs + Burst + SoA;
  spreading work over frames lowers the peak, not the total - measure unamortized first.
- Size: measure the shipped folder or `bundletool get-size total`, never `BuildReport.summary.totalSize`
  (1.9 GB reported for a 178 MB app; 789.8 MB for a 53.9 MB AAB).

## Mobile deltas (beyond the thermals section of platform-il2cpp-mobile-web.md)
- Sustained budget = 65 % of 1000/fps (10.8 ms at 60, 21.7 ms at 30), judged on p95 and max on the
  lowest phone; 10-15 min cooldown between device captures; assume vsync (a missed refresh halves fps).
- Under heat lower render scale only when GPU bound; CPU bound -> lodBias, shadows, tick rates.
  Prove the policy with synthetic thermal events in a test, then a 20+ min device soak.
- Editor timings are relative on mobile targets; draw and SetPass counts are the stable Editor evidence.
- Quality-tier trap: a batch editor launched for Android still reported Quality "PC": set the editor
  quality level per tier before captures; one URP asset per mobile tier, PC level excluded.
- After `QualitySettings.SetQualityLevel`, read `QualitySettings.renderPipeline`;
  `GraphicsSettings.currentRenderPipeline` returned the previous asset that frame.
- Bandwidth is heat: on-tile deferred beat Forward+ on a Mali G57 (25.3 -> 30.2 fps); GRD needs
  Forward+/Deferred+: decide per device A/B. Mobile URP settings: `studio:technical-artist`.
- Effective format check: a texture the GPU cannot sample is decompressed to RGBA32 on the CPU; an
  HDR map without an ASTC HDR override imported as ETC2_RGBA8. Verify imported formats per target,
  not the import settings (asset rules: `studio:technical-artist`).
- Android ANR timeout 5 s (10 s on some Samsung): nothing heavy in `OnApplicationPause`; SDK init
  staggered after first milestones; first-scene `Awake` and the Resources index run under the splash.

## Do not change without sign-off
Fixed timestep, Maximum Allowed Timestep, animation timing, input and AI ticks (game feel); texture
sizes, lights, LOD thresholds, render scale without before/after captures (art); pipeline or engine
version; incremental GC off (only with 0 B/frame proven and an A/B gain; its write barriers cost up
to ~1 ms/frame); `asyncUploadBufferSize` raised blindly (memory is never returned); VSync off in
release; the benchmark path between before and after.

## Sources
- https://github.com/scenario-labs/skills (MIT; game-engines/unity scenario-unity-performance and scenario-unity-mobile, ported from edemaistre/unity-expert-skills)
- Unity: Ultimate guide to profiling Unity games (Unity 6 e-book) https://unity.com/resources/ultimate-guide-to-profiling-unity-games-unity-6
- Unity e-book: Console and PC game performance optimization (Unity 6) https://unity.com/resources/console-pc-game-performance-optimization-unity-6
- Unity e-book: Mobile, XR and Web performance optimization (Unity 6) https://unity.com/resources/mobile-xr-web-game-performance-optimization-unity-6
- Unity Manual 6.3: texture formats by platform https://docs.unity3d.com/6000.3/Documentation/Manual/texture-choose-format-by-platform.html
- Unity talk: Unity 6 graphics performance (Schnabel, Nachman) https://www.youtube.com/watch?v=Oc6T4hh5gaI
- Unity talk: Profiler and optimization (Peter Hall) https://www.youtube.com/watch?v=_cV1B2hqXGI
- Unity talk: performance tips (Nicolas Borromeo) https://www.youtube.com/watch?v=CmD8MVGkDxQ
- Unity Android team: ANRs and vitals https://www.youtube.com/watch?v=pezwIhA0e04
