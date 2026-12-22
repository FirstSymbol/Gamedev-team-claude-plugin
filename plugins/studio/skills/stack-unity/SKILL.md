---
name: stack-unity
description: Use when working in any Unity project - Unity 6.x versions and gates, assets/Addressables, input/UI, serialization, IL2CPP, VCS, pipelines, live/batch checks.
---
# Unity stack (shared knowledge)
Mission: one source of engine truth for every role touching a Unity project; roles link here
instead of restating engine facts.

## Version baseline (checked 2026-12-16; verify: unity.com/releases/unity-6-releases)
| Line | Type | Support | Use |
|---|---|---|---|
| 6.0 (6000.0) | LTS | ended Oct 2026 | upgrade (ADR); no new projects |
| 6.3 (6000.3) | LTS | to Dec 2027 (+1y Enterprise) | projects already shipping on it; upgrade only by ADR |
| 6.4-6.6 | Update | until the next release | superseded by 6.7 LTS |
| 6.7 (6000.7) | LTS, GA 2026-12-09 | 2 years of fixes | default for new projects; last Unity 6 line; bridge to Unity 7 |
| 7.0 | beta 7000.0.0b1 (2026-12-14), GA early 2027 | - | CoreCLR, no domain reload; evaluate only (verify: unity.com/releases/unity-7) |
- Always respect `ProjectSettings/ProjectVersion.txt`; never bump the editor version without an ADR
  (tech-lead-architect). Docs per line: `docs.unity.com/en-us/engine/6000.x/...`.
- Scripting: Mono/IL2CPP, C# 9, .NET Standard 2.1 or .NET Framework API level (CoreCLR player is
  experimental on 6.7 desktop only).
- Code from memory or on an unfamiliar line → references/versions.md first (version record, current vs
  old API pairs, compile proof).
### Version gates (details and code: references/version-gates.md)
- 6.4: Render Graph only (6.3 hides Compatibility Mode behind `URP_COMPATIBILITY_MODE`); Project
  Auditor built in (needs the Rules package).
- 6.5: `InstanceID` APIs are errors (`EntityId`, 8 bytes); UIDocument obsolete → Panel Renderer; BiRP
  deprecated; Editor.log moves to `<Project>/Logs/`.
- 6.6: `Dictionary` serialization; Fast Enter Play Mode default; `DEVELOPMENT_BUILD`/`UNITY_64`
  deprecated (Managed Code Variant); Burst, Performance Testing, Cinemachine 3 core; dynamic batching removed.
- 6.7: Input System core; Enlighten and baked occlusion culling deprecated → Surface Cache GI, GPU
  occlusion; static batching off in new projects; AgX, upscaler list; Migrate to CoreCLR audit.

## Rules that always apply
- **Meta/GUID**: every asset has a `.meta` with its GUID; references are by GUID. Commit
  `.meta` with its asset; move/rename inside the Editor (or move the `.meta` too); never
  delete/regenerate metas; duplicate GUIDs = silent broken refs.
- **Never commit/read**: `Library/`, `Temp/`, `Obj/`, `Logs/`, `UserSettings/`, `Build*/`,
  `*.csproj`, `*.sln`. `Library/` is a cache - deleting it forces a full reimport (slow, safe).
- **Asset Serialization = Force Text** and Visible Meta Files (VCS-friendly; see vcs ref).
- **Serialization basics**: fields that are `public` or `[SerializeField]`, non-static,
  non-readonly; no properties (use `[field: SerializeField]`), no `Dictionary` before 6.6, no
  polymorphism without `[SerializeReference]`; renames need `[FormerlySerializedAs]`. One
  MonoBehaviour/ScriptableObject per file, named like it (else `m_Script` fileID 0 = missing script).
  Saved scene/prefab/asset values override C# field initializers: gameplay numbers come from the
  shipped asset or server config. Never serialize per-developer credentials into shipped assets
  (EditorPrefs or UserSettings instead).
- **Main thread**: all `UnityEngine.Object` APIs on the main thread only. Background work =
  plain C#, Jobs/Burst on NativeContainers, or `Awaitable.BackgroundThreadAsync()` then back.
- **Unity null**: destroyed objects `== null` but are not C# null; never `?.`/`??`/`is null`
  on `UnityEngine.Object` or a `GetComponent` result (`TryGetComponent` instead).
- **Editor-only code**: `UnityEditor` APIs only in Editor asmdefs or `#if UNITY_EDITOR`.
- **Scene/prefab YAML**: do not hand-edit beyond trivial scalar fields; use editor scripts
  (`-executeMethod`) or give exact Editor steps.
- **Editor channel**: live editor vs sandbox batch copy follows ONE table, references/ai-tooling.md
  §Live editor vs batch copy. Tests, restarts or `EditorApplication.Exit` never run in the human's
  editor without their explicit go. Save modal → press only Cancel. Editor tools that open/create
  scenes call `SaveCurrentModifiedScenesIfUserWantsTo` first and restore the setup in `finally`.
- **Verification**: never claim "works" without a log or test result (ai-tooling.md ladder). After a
  recompile confirm it succeeded before testing; visual changes need a player screenshot of a dev scene.
- **Discovery**: run team-protocol `scan_unity_project.py` before reading project files.

## References (read on demand)
- references/versions.md — writing/reviewing C# from memory, new editor line, a remembered API fails.
- references/version-gates.md — project not on 6.3, upgrades, deprecations, Entities/CoreCLR.
- references/addressables-and-assets.md — loading/unloading, Addressables, bundles, leaks, remote content.
- references/input-and-ui.md — Input System, rebinding, UI Toolkit vs uGUI, text, safe areas, localization.
- references/serialization-and-platforms.md — SerializeReference, JSON, IL2CPP/stripping, defines, platforms, size.
- references/version-control-and-collab.md — Git LFS, .gitattributes, smart merge, prefab workflow, UVCS.
- references/rendering-and-pipelines.md — pipeline choice, batching, Render Graph, lighting basics.
- references/ai-tooling.md — Unity AI, MCP, Unity CLI, live editor vs batch copy, batch CLI, logs, ladder.
- references/unity-6.3-traps.md — code or editor jobs from memory; a batch job, test, capture or
  build behaves oddly.
- references/web-platform.md — Web build, host/portal choice, headers, black canvas, Web size/memory.

## Sources
- Unity blog: Unity 6.7 LTS is now available https://unity.com/blog/unity-6.7-lts-is-now-available
- Unity releases: Unity 6 releases (LTS support windows) https://unity.com/releases/unity-6-releases
- Unity: Unity 7 (GA early 2027) https://unity.com/releases/unity-7
- Unity editor release API (6000.7.0f1, 6000.3.30f1, 7000.0.0b1) https://services.api.unity.com/unity/editor/release/v1/releases
- Unity forum: CoreCLR, Scripting and .NET update, October 2026 https://discussions.unity.com/t/coreclr-scripting-and-net-update-october-2026/1738338
- Unity Manual 6.7: New in Unity 6.7 https://docs.unity.com/en-us/engine/6000.7/manual/whats-new/unity67
