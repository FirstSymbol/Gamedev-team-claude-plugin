# Unity 6.x version gates: what changes from 2022 LTS through 6.7 LTS
Read when: the project is not on 6.3, you move between lines, a remembered rule fails on the installed
editor, or code must compile on several lines. Read `ProjectSettings/ProjectVersion.txt` first and
apply a row only from its version on: a 6.6+ rule is wrong on a 6.3 project, and the reverse.
This file is the single home for version-gated engine facts; other roles link here.
(as of 2026-12; verify: docs.unity.com "New in Unity 6.x" and "Upgrade to Unity 6.x" for the line)

## Changed vs 2022 LTS (every 6.x line)
- Async: `Awaitable` (pooled, main-thread) + `destroyCancellationToken` (unity-developer async refs).
- URP: Render Graph for custom passes; Forward+, GPU Resident Drawer, GPU occlusion culling, APV, STP.
- API renames: `Rigidbody.velocity`→`linearVelocity`, `drag`→`linearDamping`;
  `FindObjectsOfType`→`FindObjectsByType`. Build Profiles replace Build Settings.
- UI Toolkit: runtime data binding (6.0), world-space UI (6.2), USS filters (6.3). Unity AI replaced
  Muse (6.2). Android min API 25 (6.3). HDRP in maintenance (no new features).

## 6.3 LTS (the shipping baseline of most current projects)
- Render Graph Compatibility Mode exists only when `URP_COMPATIBILITY_MODE` is defined.
- Project Auditor is a package (`com.unity.project-auditor` 1.1).
- Screen reader API (`UnityEngine.Accessibility`: `AccessibilityHierarchy`, `AssistiveSupport`) on
  Windows, macOS, Android, iOS (unity-ui-developer ui-implementation §Accessibility).
- Scriptable audio pipeline: own Burst sound generators (`IAudioGenerator`, `GeneratorInstance.IRealtime`) in the
  "Generator" field of an AudioSource; not on Web. The stock mixer still has no limiter (native plugin until 6.7).

## 6.4
- Render Graph Compatibility Mode removed: every custom pass uses the Render Graph API.
- Project Auditor built into the Editor (Window > Analysis > Project Auditor); it needs the
  `com.unity.project-auditor-rules` package installed before it can analyze.
- `EntityId` (type since 6.2) replaces the `InstanceID` APIs, obsolete warnings until 6.5;
  `[Serializable]` required on every `[SerializeReference]` type.

## 6.5
- `InstanceID` APIs are compile errors. `EntityId` is 8 bytes: never store it in an `int`, never key a
  dictionary by its `GetHashCode()`, never round-trip it through `int.Parse`.
- UIDocument is obsolete and cannot be added to new GameObjects: `AddComponent<PanelRenderer>()` and
  `RegisterUIReloadCallback`; existing UIDocuments keep working. Panel Renderer keeps content when disabled.
- Built-in RP deprecated (supported through the 6.7 LTS lifecycle). Web defaults to WebAssembly 2023.
- Editor log is project-local by default: `<Project>/Logs/Editor.log` (`-useGlobalLog` restores the
  old global path); scripts pass `-logFile` or read `Application.consoleLogPath`.
- Android: minimum API 26, x86-64 removed, Gradle 9.1 / AGP 9.0.
- Unity ships `System.Text.Json`, `System.Collections.Immutable`, `System.Reflection.Metadata` and
  `System.Runtime.CompilerServices.Unsafe`; Unity's copy wins, remove your own DLL copies.
- Entities: `Entities.ForEach`, `Job.WithCode`, `IAspect` removed → `IJobEntity`, `SystemAPI.Query`, `IJob`.

## 6.6
- `Dictionary<TKey,TValue>` fields serialize with `[SerializeField]` (prefab per-entry overrides).
  Existing wrapper types keep working; to migrate, add the new field, copy data with an editor
  script, check, then delete the old field (deleting first loses the data).
- Fast Enter Play Mode ("Reload Scene only", no domain reload) is the default for new projects:
  reset statics explicitly (unity-developer async-and-lifecycle §Domain reload).
- Burst is a built-in module (`Unity.Burst`); Performance Testing, Cinemachine 3, Timeline and
  Animation Rigging are core packages: don't pin them in `manifest.json`. Cinemachine 2 projects
  auto-upgrade to CM3 (new API and data); keep a local CM2 copy only on purpose.
- Dynamic batching is obsolete (removed). Progressive CPU lightmapper deprecated → Unity Compute
  Light Baker or Progressive GPU (re-check the look after switching).
- Android: OpenGL ES 3.1 minimum (ES 3.0-only devices without Vulkan are filtered out).
- Entities: all ECS packages are core; managed components deprecated → unmanaged structs +
  `UnityObjectRef<T>`; `CompanionComponent<T>` for baked `Light`/`MeshRenderer` (warning EA0017).
- YAML word wrap is off for good: unrelated YAML diffs after the upgrade → one
  `AssetDatabase.ForceReserializeAssets` commit on its own. UXML Factory/Traits removed (`[UxmlElement]`).
- Legacy Input Manager: deprecated in the docs (6.4: "will be removed"); new code uses the Input System.

### `DEVELOPMENT_BUILD` and `UNITY_64` (deprecated 6.6, warnings UAC0009 / UAC0008)
A per-platform **Managed Code Variant** setting (Release, Instrumented, Checked, Debug) now decides
the diagnostic defines. Default Release: a Development Build no longer gets SRP debug views, Render
Graph Viewer or Rendering Debugger resources: set Checked on platforms where you tick Development Build.
| Old use | 6.6+ |
|---|---|
| safety checks, validation, asserts | `#if UNITY_ENABLE_CHECKS` (Debug, Checked) |
| profiler markers, debug names, diagnostic logs, `[Conditional]` loggers | `UNITY_INCLUDE_INSTRUMENTATION` (Debug, Checked, Instrumented) |
| "is this a development player" at runtime; logs that may leak secrets | `Debug.isDebugBuild` (a release player can ship the Checked variant) |
| `#if UNITY_64` | runtime `IntPtr.Size == 8`, or bitness-independent code |
| `BuildOptions.ForceEnableAssertions` | `PlayerSettings.SetManagedCodeVariant(target, ManagedCodeVariant.Checked)` |
- 6.5 and older: `DEVELOPMENT_BUILD` is still the right define. Code for several lines:
  `#if UNITY_6000_6_OR_NEWER` `[Conditional("UNITY_INCLUDE_INSTRUMENTATION")]` `#else`
  `[Conditional("DEVELOPMENT_BUILD")]` `#endif`.
- Warnings-as-errors turn UAC0008/UAC0009 into build errors at once; Unity announced removal for
  "6.8" (the line after 6.7, verify which release drops them).

## 6.7 LTS (GA 2026-12-09)
- Input System is a core package versioned with the Editor: on 6.7+ don't pin `com.unity.inputsystem`
  1.x; on 6.6 and older keep 1.x.
- Lighting: Enlighten Realtime GI deprecated → **Surface Cache GI** (URP renderer feature + Volume
  override; replaces baked GI rather than adding to it; needs Static Batching off and Default Mesh
  Buffer Target = Raw). Baked occlusion culling deprecated (window hidden in new projects) → GPU
  occlusion culling with GPU Resident Drawer.
- Static batching is off by default in new URP/HDRP projects; upgraded projects keep their setting.
- URP: GTAO is the default ambient occlusion; Tonemapping gains AgX (with Neutral, ACES); an
  Upscaler Priority list replaces the single filter (FSR3/FSR4, DLSS 4.5, MetalFX, PSSR on PS5 Pro).
- Text and UI: TMP Advanced Text Generator (experimental: RTL, complex scripts, emoji; dynamic font
  assets only); uGUI `LayoutGroup.WaitForLayoutAsync()`; UI Toolkit `z-index`; experimental
  auto-generated accessibility hierarchy for UI Toolkit runtime panels.
- Audio: scriptable effects (an own limiter becomes possible), Enhanced Audio Foundation, 7.1.4 output, built-in
  ambisonic decoder.
- CoreCLR scripting backend: experimental, desktop players only, never production. Project Auditor
  adds "Migrate to CoreCLR" (blockers list) and a "Migrate to URP" wizard. Unity CLI `render_graph`.

## Entities and CoreCLR readiness
- Choose Entities early (large CPU-driven counts, determinism, competitive netcode) and only with
  unmanaged components; GameObject code works on `EntityId`, never `int` ids.
- Unity 7 (beta 7000.0.0b1 on 2026-12-14, GA early 2027) is CoreCLR-based with no domain reload: code that
  resets statics explicitly and has no Mono-only behaviour moves cleanly.
- On 6.7: run Project Auditor "Migrate to CoreCLR", fix its list, smoke an experimental CoreCLR
  desktop player on a branch; keep shared libraries `netstandard2.1` until Unity 7 documents its .NET.

## Sources
- Unity blog: Unity 6.7 LTS is now available (2026-12-09) https://unity.com/blog/unity-6.7-lts-is-now-available
- Unity Manual 6.7: New in Unity 6.7 https://docs.unity.com/en-us/engine/6000.7/manual/whats-new/unity67 , New in Unity 6.3 https://docs.unity.com/en-us/engine/6000.7/manual/whats-new/unity63
- Unity Manual 6.7: New in Unity 6.6 https://docs.unity.com/en-us/engine/6000.7/manual/whats-new/unity66
- Unity Manual: Upgrade to Unity 6.6 (DEVELOPMENT_BUILD, Managed Code Variant, Dictionary) https://docs.unity.com/en-us/engine/6000.7/manual/upgrade-guides/upgrade-guide-unity66
- Unity Manual: Upgrade to Unity 6.5 (EntityId, BCL, Editor.log, Android) https://docs.unity.com/en-us/engine/6000.5/manual/upgrade-guides/upgrade-guide-unity65
- Unity Manual 6.5: UI Document component (obsolete, migration) https://docs.unity.com/en-us/engine/6000.5/manual/uitoolkits/uielements/uie-support-for-runtime-ui/uie-render-runtime-ui/uie-create-ui-document-component
- Unity forum: Planned breaking changes in Unity 6.4 (Compatibility Mode) https://discussions.unity.com/t/planned-breaking-changes-in-unity-6-4/1682100
- Unity Manual 6.4: Project Auditor Rules package https://docs.unity3d.com/Manual/com.unity.project-auditor-rules.html
- Unity forum: ECS development status for Unity 6.6 https://discussions.unity.com/t/ecs-development-status-for-unity-6-6/1724480
- Unity Manual 6.4: Input Manager (legacy) https://docs.unity3d.com/6000.4/Documentation/Manual/InputLegacy.html
- Unity: Unity 7 release page https://unity.com/releases/unity-7
- Unity Manual 6.3: Screen reader support https://docs.unity.com/en-us/engine/6000.3/manual/accessibility/screen-readers-get-started
