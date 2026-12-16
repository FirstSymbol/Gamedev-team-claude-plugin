# Unity 6.3 traps: remembered code and agent runs that break
Read when: writing Unity code or editor jobs from memory, a batch job/test/capture behaves oddly,
or upgrading within 6.x. "Measured" = live on 6000.3.21f1 by scenario-labs (macOS; verify on
Windows). Precedence: the installed editor > 6.3 Manual > package docs > tutorials.
Basic API renames and 6.4-6.7 changes (linearVelocity, Build Profiles, EntityId, DEVELOPMENT_BUILD)
are in version-gates.md.

## Code that compiles but behaves wrong
| Trap | Symptom | Fix |
|---|---|---|
| `GetComponent<T>() ?? AddComponent<T>()` | nothing added (missing component is fake null), next access throws `MissingComponentException` | `if (c == null) c = go.AddComponent<T>();` or `TryGetComponent` |
| `x ?? fallback` on a destroyed object | returns the destroyed object (`== null` true, `ReferenceEquals` false) | `==` / implicit bool only |
| `Object.Destroy` hierarchy | 6000.3.21f1 calls `OnDisable` on ALL descendants, then `OnDestroy` (docs say direct children before 6.4) | unregister in `OnDisable` and again, idempotently, in `OnDestroy` |
| `Lightmapping.lightingSettings` getter | throws when the scene has no Lighting Settings asset | `Lightmapping.TryGetLightingSettings(out var s)` |
| `PlayerSettings.SetScriptingDefineSymbols` then build | defines apply only after a domain reload | two invocations, or `-activeBuildProfile` |
| `Time.maximumDeltaTime = x` / `Time.*` setters in an editor job | reverts next launch | edit `ProjectSettings/TimeManager.asset` via `SerializedObject` |
| `[SerializeReference]` class renamed | entries load as null | `[MovedFrom]` in the same change; `[Serializable]` on every type (required from 6.4) |
| `AssetDatabase.MoveAsset` to "archive" | GUID moves with the file: scenes now reference the archive | copy to the archive, rebuild in place |
| `InputSystem.actions` in tests | null after any `InputTestFixture` test in the same run | `EditorBuildSettings.TryGetConfigObject("com.unity.input.settings.actions", out InputActionAsset a)` |
| `using UnityEngine.UI` + `UnityEngine.UIElements` | CS0104 ambiguous `Image`/`Button`/`Slider` | `using UIImage = UnityEngine.UI.Image;` aliases |
| One USS parse error | whole StyleSheet imports EMPTY (`importedWithErrors`), UI unstyled | check import result: rule count > 0 per sheet |
| `EditorSceneManager.NewScene` after loading UXML | unreferenced assets unloaded | create the scene first, then load assets |
| Legacy `Input.GetAxis` in a 6.3 template project | throws at runtime (templates = Input System only) | Input System actions, or Active Input Handling = Both (editor restart) |
| `-createProject` without `-cloneFromTemplate` | Built-in RP project | clone a URP template |
| Reflection `GetMethod`/`GetField` by name | null on a wrong kind (property looked up as field), `AmbiguousMatchException` after an overload | check name + kind (P: vs F:) in the installed XML docs, pass explicit parameter types, assert non-null |
| `Object.Destroy` then rebuild in the same frame | `GetComponentsInChildren` still finds the old subtree (Destroy is deferred) | `SetActive(false)` + detach first |
| Bare `GameObject.CreatePrimitive` in runtime code under URP | magenta in players (default material is editor-only) | helper that assigns a real material; check in a player (G-409) |
| `SkinnedMeshRenderer` culling from imported `localBounds` | character culled while on screen (bounds hold only the file's node pose) | fit bounds from the bind-pose mesh bounds too (G-410) |
| Lazily created `DontDestroyOnLoad` singleton reached from shared code | throws in EditMode tests and batch tools | return null / a no-op when `!Application.isPlaying` (G-356) |
| Undoable component swap destroys the target | other holders keep a dead reference after Undo | `Undo.RegisterCompleteObjectUndo` every holder first; compare by id after undo (G-052) |
| `new LocalKeyword(shader, name)` for a keyword the shader lacks | logs an error, fails tests | `shader.keywordSpace.FindKeyword(name).isValid` (G-053) |
| Legacy `TextMesh` world labels | draw through walls (font shader ZTest Always) | show only in the viewer's zone or use a depth-tested text shader (G-354) |

## Packages that lag the docs
- Cinemachine: manifest default 2.10.7, a bare `Client.Add` installed 3.1.7 (measured): pin
  `com.unity.cinemachine@3.1.7` explicitly. CM3 namespace `Unity.Cinemachine`.
- Editor defaults IAP 4.15.1 and LevelPlay 8.10.1 while docs describe IAP 5 / LevelPlay 9: upgrade
  explicitly before following docs.
- TextMeshPro ships inside `com.unity.ugui` 2.0; in batch mode `TMP_PackageResourceImporter` finds no
  package path (import TMP Essentials from the package folder by script).
- Pin every package version in `manifest.json`; CI and teammates must resolve identically.

## Batch / agent-run traps
| Trap | Symptom | Fix |
|---|---|---|
| Compile error in ANY assembly | every batch job aborts: "Aborting batchmode due to failure: Scripts have compiler errors." on stdout (not in the log), exit 1 | scan stdout AND log; fix the first error before anything else (live editor twin: Safe Mode) |
| asmdef reference errors | no `error CS` line ("Assembly has duplicate references: UnityEngine.TestRunner") | one style: `overrideReferences` + `nunit.framework.dll` + TestRunner refs; never mixed with `optionalUnityReferences` |
| `-nographics` for captures, bakes, profiling | empty frames, no GI bake (`graphicsDeviceType == Null`) | drop `-nographics` for those jobs; imports and tests are fine with it |
| `-quit` with `-runTests` | quits before the XML exists | never combine |
| `Shader.isSupported` under `-nographics` | meaningless on the Null device: materials and asserts gated on it break | check `SystemInfo.graphicsDeviceType` first; headless tests use `ShaderUtil.ShaderHasError` (G-357) |
| Native plugin named `audioplugin_*` + Mono P/Invoke in a batch editor | `DllNotFoundException`; the failed lookup is cached for the domain | `LoadLibrary` it by full path before the first `DllImport` (G-355) |
| `[InitializeOnLoad]` / `delayCall` setup before `-executeMethod` | has not run yet in batch mode | run checks synchronously at the entry point (G-122) |
| Target switch inside a job | silently does nothing | `-buildTarget` / `-activeBuildProfile` at launch, one process per target |
| Unpinned target per stage | editor reopens on the LAST active platform; textures reimport per stage | pass the same `-buildTarget` on import, tests and build |
| "Access token is unavailable; failed to update" | appears in successful offline runs: not a failure | real refusal: "No valid Unity Editor license found" / offline validity expired (Personal: sign in to Hub every 30 days) |
| Editor hangs after its result line | job done, process never exits (once 9 min) | timeout on log silence after the result, then end THAT PID only |
| Killing by name (`taskkill /IM Unity.exe`, `pkill Unity`) | the human's and other agents' editors die | stop by PID you started |
| First frame in the same update as a scene load | all materials flat white | render one discarded warm-up frame |
| Batch Play mode | no Game view: Draw Calls 0; uncapped 37k-61k fps | measure with a camera targetTexture; wait on time, not frames |
| `WaitForEndOfFrame` in batch PlayMode tests | never fires or hangs; runner logs an exception | `yield return null`, `Canvas.ForceUpdateCanvases()`, `camera.Render()` into a RenderTexture |
| Animator Culling Mode not Always Animate | batch samples/captures show the bind pose | force Always Animate while sampling, never save it |
| Screen Space Overlay canvas | 0 UI pixels in camera captures | capture via Screen Space Camera on a hidden camera, or in a player |
| Baked reflection probes in batch captures | metals render black (players fine) | judge metal reflections in a player build |
| Editor GPU timings | `GPU Frame Time` reads 0 on most frames, Render Thread counter missing | GPU numbers from a development player on the device |
| Editor Play mode GC | ~88 B/frame baseline with no gameplay code; agent polling added ~4.7 KB/frame | pause own tooling while measuring; judge zero-alloc in a development player |

## Build traps
- BuildReport `totalSize` counts IL2CPP's `<Name>_BackUpThisFolder_ButDontShipItWithYourGame`
  (1.9 GB reported for an 8.1 MB game): size the output on disk; never ship that folder nor
  `<Product>_BurstDebugInformation_DoNotShip`.
- Build Profile texture compression overrides Player Settings and lives in `Library/` (also Web Code
  Optimization): CI and a fresh clone differ from your machine → set in the job or commit the profile.
- An `EditorUserBuildSettings` change on an active platform profile applies to all platform profiles.
- `IPreprocessBuildWithContext` replaces `...WithReport` (also fires for AssetBundle builds); no public
  API creates a Build Profile before 6.5.
- Android keystore passwords never persist across processes: set both from environment variables
  in the same process as every release build ("Unable to sign the application" otherwise).
- Android 6000.3.17f1+: Gradle 9.1.0, AGP 9.0.0; Google Play target API 36 since 2026-08-31
  (verify: current Play policy). iOS: App Store needs Xcode 26 + iOS 26 SDK.
- Before any build: the scene list (shared or profile) is non-empty and points at existing scenes.

## Sources
- https://github.com/scenario-labs/skills (MIT; scenario-unity-expert references/unity-6.3-traps.md, 2026-11)
- https://docs.unity3d.com/6000.3/Documentation/Manual/EditorCommandLineArguments.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/test-framework/reference-command-line.html
- https://docs.unity3d.com/6000.3/Documentation/ScriptReference/BuildPipeline.BuildPlayer.html
- https://docs.unity3d.com/6000.4/Documentation/Manual/UpgradeGuideUnity64.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/UpgradeGuideUnity63.html
