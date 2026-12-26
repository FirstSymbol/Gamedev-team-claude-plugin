# Unity Web platform: hosts, compression, headers, budgets, interop
Read when: building for Web/WebGL, choosing a host or portal, a Web build shows a black canvas or a
loader banner, or Web size/load time/memory is in scope. Numbers marked "measured" come from
scenario-labs live tests on Unity 6000.3.21f1, Chrome, macOS (verify: Windows editor + your host).

## Naming and versions
- Menus say "Web"; code keeps `BuildTarget.WebGL`, `PlayerSettings.WebGL`, `UNITY_WEBGL`,
  `Assets/WebGLTemplates`. `WebGLInput` lives in `UnityEngine.WebGLModule` (Web player only): guard
  with `#if UNITY_WEBGL && !UNITY_EDITOR`.
- 6.3 Manual default is gzip; the URP template ships Brotli, Code Optimization "Shorter Build Time",
  WebAssembly 2023 off, Minimal stripping (measured). WebAssembly 2023 default from 6.5.
- WebGPU: experimental, URP-only in 6.3-6.5; supported but opt-in from 6.6. Ship WebGL 2 and keep it
  in the Graphics API list below WebGPU; log `SystemInfo.graphicsDeviceType` (an insecure origin
  silently got WebGL 2, measured).
- Browser floor with WebAssembly 2023: Safari 16.4+, Chrome 91+, Firefox 89+ (Unity itself supports
  iOS Safari 15). CrazyGames disables Unity games on iOS by default.

## Host decides compression
| Host | Compression | Decompression Fallback | Notes |
|---|---|---|---|
| Own server / CDN over HTTPS | Brotli | off | per-file `Content-Encoding`, `application/wasm` |
| Plain HTTP (LAN, legacy) | gzip | off | Chrome refuses Brotli on insecure origins (`ERR_CONTENT_DECODING_FAILED`); `localhost` is exempt, so a localhost test proves nothing |
| itch.io | Brotli or gzip | on | upload a zip with `index.html` at the root |
| Poki | Disabled | - | portal recompresses; page logic lives in `.jslib`, not `index.html` |
| CrazyGames | per SDK docs | - | budget counted to first `gameplayStart` |
- Plain HTTP + default "Allow downloads over HTTP = NotAllowed": the game starts, then
  `UnityWebRequest` to its own StreamingAssets throws "Insecure connection not allowed" (measured).

## Server headers (Unity 6.3 Manual table)
| File | Content-Type | Content-Encoding |
|---|---|---|
| `*.wasm.br` / `*.wasm.gz` / `*.wasm` | `application/wasm` | `br` / `gzip` / - |
| `*.js.br` / `*.js.gz` | `application/javascript` | `br` / `gzip` |
| `*.data.br` | `application/octet-stream` | `br` |
| `*.data.gz` | `application/gzip` (Safari quirk) | `gzip` |
| `*.symbols.json.br/.gz` | `application/octet-stream` | `br` / `gzip` |
| `index.html` | `text/html` | `Cache-Control: no-cache` |
```nginx
# inside the site's location for the build; gzip off = no double compression
location ~ .+\.(data|symbols\.json)\.br$ { gzip off; add_header Content-Encoding br; default_type application/octet-stream; }
location ~ .+\.js\.br$   { gzip off; add_header Content-Encoding br; default_type application/javascript; }
location ~ .+\.wasm\.br$ { gzip off; add_header Content-Encoding br; default_type application/wasm; }
location ~ .+\.data\.gz$ { gzip off; add_header Content-Encoding gzip; default_type application/gzip; }
location ~ .+\.js\.gz$   { gzip off; add_header Content-Encoding gzip; default_type application/javascript; }
location ~ .+\.wasm\.gz$ { gzip off; add_header Content-Encoding gzip; default_type application/wasm; }
location ~ .+\.wasm$     { default_type application/wasm; }
```
- Apache (`mod_mime`): `RemoveType .gz .br`, `AddEncoding gzip .gz`, `AddEncoding br .br`, then
  `AddType` per suffix as in the table. IIS: `web.config` with the same MIME map (verify: Manual sample).

## Failure signatures → fix the server, not the build
| Console / banner | Cause |
|---|---|
| `SyntaxError: Invalid or unexpected token`, "Unable to parse ...framework.js.gz/.br", black canvas | no `Content-Encoding` (quick local server, `python -m http.server`) |
| "wasm streaming compile failed ... Expected 'application/wasm'" + Content-Type banner | `.wasm` served as `application/octet-stream`; loads but startup slower |
| "Unable to load file Build/...framework.js.br!" over `http://<LAN IP>` | Brotli on an insecure origin |
| `Could not produce class with ID 182` | Strip Engine Code removed a class only AssetBundles use → `link.xml` for bundle types |
- Audit with raw GETs (`curl -sI -H "Accept-Encoding: gzip, deflate, br" <url>` per file) on the real
  host; body bytes sent must equal bytes on disk.

## Budgets and load time
| Value | Relative to | Source |
|---|---|---|
| 20 MB mobile homepage / 50 MB general, 1,500 files | CrazyGames initial download until first `gameplayStart` | CrazyGames docs |
| 30 MB | studio "table stakes" binary rule | Loveridge talk |
| +3.6 / +1 / +0.7 MB | URP, URP post-processing, TextMeshPro resources | CrazyGames tests |
| -1.61 MB | URP renderer post data off | measured |
| 9.47 MB, 8.1 s | release demo (Disk Size + LTO) to `gameplay_start` at 20 Mbps, 40 ms, CPU x4 | measured |
| +0.83 s | same load at 250 ms latency (far regions) | measured |
| -25 % load time → +50 % sessions; gains flatten above ~86 Mbps | Poki data | Craven talk |
- Load time is the metric: test with CPU throttling x4 + latency, not on broadband. Defer content
  with Addressables (LZ4 groups) requested AFTER `gameplayStart`; preload tags only for bundles the
  first playable moment needs (they move bytes into the counted window).
- Design the wait: loading card with how-to text, then a tap-to-play that also unlocks audio.
- Cut what does not earn bytes: drop features that add 1-2 % fidelity; keep splash/post lean.

## Runtime rules
- One thread: `Task.Run`, `HttpClient`, `System.Threading.Timer`, ThreadPool APIs hang or never run
  (`Task.Run(...).Result` froze the tab, measured). Use `Awaitable`, coroutines, `UnityWebRequest`.
- Memory: size Initial Memory Size from a measured session (default 32 MB grew to 68-74 MB at
  startup; Initial 80 MB = no growth, measured); growth can crash phones (no contiguous block).
  Maximum Memory 2048 MB (bugs above it before Chrome/Firefox 119).
- Leave `Application.targetFrameRate = -1` (Unity cannot query the refresh rate). DPR 1 on phones.
- WebGL 2 skins on the CPU (30 skinned characters: 7 fps vs 30 on WebGPU) and supports
  non-directional lightmaps only; Frame Debugger unavailable; profile a running Web build over IP (6.3).
- `unityInstance.GetMetricsInfo()` (heap, fps, janked frames) works in release builds.
- Data Caching uses IndexedDB: warm reload fetched 0 bytes of `.data` (measured); Safari has no
  IndexedDB in iframes, so itch.io Safari players may redownload everything.
- Textures: dual data DXT (desktop) + ASTC (phones) when both matter.

## Audio (Unity 6.3 Manual; what to author instead → `studio:audio-designer`, unity-mixer-spatial)
- AudioMixer: Volume is the only property that works; filters, reverb, sends and Duck Volume do nothing. Duck in code
  by lowering group or source volume.
- Clips are re-encoded to AAC, live in memory (no streaming) and accept positive `pitch` only.
- No sound before the first user gesture: start music from the tap-to-play handler, not from `Start()`.
- Loops can click because the encoder touches the first 1,024 samples: ask for a file with a lead-in and its loop
  start behind it. On iOS the silent switch mutes Decompress On Load clips, not Compressed In Memory ones.
- The scriptable audio pipeline (`IAudioGenerator`, 6.3+) is not supported on Web.

## Page interop
- `.jslib` in ES5, no `{{{ }}}` macros even in comments; strings cross as heap pointers
  (`UTF8ToString`, `stringToUTF8`); replies via `makeDynCall` into a static `[MonoPInvokeCallback]`.
- `SendMessage("ExactObjectName", "Method", jsonString)`: one string arg; object name must match.
- Unity captures page-wide keyboard input: set `WebGLInput.captureAllKeyboardInput = false` while an
  HTML field has focus (a page name field received nothing otherwise, measured).
- No system fonts: CJK/Greek player text drew blank while `Font.HasCharacter` returned true (measured)
  → ship fallback fonts or render such text in HTML; screenshot every script players can type.
- Portals ignore or rewrite `index.html`: bridge code lives in `.jslib` or the portal SDK.
- Web templates never load third-party JS from a CDN with a floating version (supply-chain backdoor
  path, worst on real-money pages): self-host a pinned copy (or exact version + SRI) and serve a CSP
  with `script-src 'self'`.
- After editing the template or boot JS: check the real generated build at target sizes
  (`elementsFromPoint` at centre) and tag balance, not a stub with an empty canvas; CSS custom
  properties reach descendants only; look up URL-supplied keys with `hasOwnProperty`/`Map`; wrap
  decorative init in try/catch so it cannot abort boot.

## Settings that do not travel with the repo
- Code Optimization and the Build Profile's texture compression live in `Library/`: a fresh clone /
  CI reads "Shorter Build Time" and the default format (measured). Set both in every build job or
  commit a Build Profile; add an EditMode policy test that asserts release settings.
- Release: Code Optimization Disk Size with LTO, symbols archived per build, hashed file names,
  previous build kept, staged rollout (~5 %), an error collector endpoint per release.

## Sources
- https://github.com/scenario-labs/skills (MIT; skills/game-engines/unity/scenario-unity-web, 2026-11)
- https://docs.unity3d.com/6000.3/Documentation/Manual/webgl-deploying.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/web-optimization.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/webgl-technical-overview.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/webgl-interactingwithbrowserscripting.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/WebGPU.html
- https://docs.unity.com/en-us/engine/6000.3/manual/platform-specific/webgl/develop/audio
- https://docs.crazygames.com/resources/optimization-tips/
