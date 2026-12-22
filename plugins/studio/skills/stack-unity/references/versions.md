# Unity version baseline, current vs old patterns, compile proof
Read when: writing or reviewing Unity C# from memory, a project's editor line is new to you, or an
API "should exist" but fails. Naming the version does not stop old APIs; the pairs below and the
installed docs do. Deep per-line gates: version-gates.md.

## Version record (CCGS style)
| Field | Value |
|---|---|
| Pack baseline (pinned) | new projects 6.7 LTS (6000.7); existing projects keep their line (6.3 LTS most often) |
| Latest seen | 6000.7.0f1 LTS (2026-12-09); 6000.3.30f1 LTS (2026-12-03); 6000.6.12f1 Update (2026-12-03); Unity 7 7000.0.0b1 beta (2026-12-14) |
| Installed | NOT DETERMINED per project: read `ProjectVersion.txt` (`m_EditorVersion`) and the Hub/editor actually launched |
| Last docs verified | 2026-12-16 (Unity release API, 6.7 LTS blog, Unity 6 releases page) |
| LLM knowledge cutoff | NOT DETERMINED for the running model: read it from your system prompt; every release after it is a gap |
| Support | 6.0 LTS ended Oct 2026; 6.3 LTS to Dec 2027; 6.7 LTS 2 years of fixes; Unity 7 GA "early 2027" |
NOT DETERMINED means the gap is unknown, not absent: verify before relying on memory.
Three gaps to check: model vs project line (memory may predate it), project vs installed editor
(Hub may open another patch), project vs latest (fixes and deprecations you may be missing).

## Current pattern vs old pattern (where models most often emit stale code)
| Area | Old (do not write in new code) | Current | Gate |
|---|---|---|---|
| Input | `Input.GetKey`, `Input.GetAxis`, Input Manager axes | Input System: `InputAction`/`InputActionReference`, `ReadValue<Vector2>()`, `WasPressedThisFrame()` | legacy deprecated (6.4 docs); Input System is core on 6.7 (don't pin 1.x) |
| Async | coroutines for new flows; UniTask by default | `async Awaitable` + `Awaitable.WaitForSecondsAsync(t, destroyCancellationToken)`, `NextFrameAsync`, `BackgroundThreadAsync`/`MainThreadAsync` | 2023.1+; never await one Awaitable twice (pooled); await many times or `WhenAll` → `Task`; UniTask only if the project already uses it |
| Physics | `rb.velocity`, `rb.drag`, `rb.angularDrag` | `rb.linearVelocity`, `rb.linearDamping`, `rb.angularDamping` | 6.0 |
| Find | `FindObjectOfType<T>()`, `FindObjectsOfType<T>()` | `FindFirstObjectByType`/`FindAnyObjectByType`, `FindObjectsByType<T>(FindObjectsSortMode.None)`; better: serialized refs | obsolete since 2023.1 |
| Object IDs | `GetInstanceID()` → `int`, dictionaries keyed by it | `EntityId` (8 bytes, never in an `int`) | errors on 6.5+ |
| UI Toolkit | `UIDocument` on new objects; `UxmlFactory`/`UxmlTraits` | `PanelRenderer` (6.5+); `[UxmlElement]` + `[UxmlAttribute]` | Factory/Traits removed 6.6 |
| URP passes | `Execute(ScriptableRenderContext, ref RenderingData)`, Compatibility Mode | `RecordRenderGraph(RenderGraph, ContextContainer)` | Render Graph only on 6.4+ |
| Defines | `#if DEVELOPMENT_BUILD`, `#if UNITY_64` | `UNITY_ENABLE_CHECKS`, `UNITY_INCLUDE_INSTRUMENTATION`, `Debug.isDebugBuild` | deprecated 6.6 (version-gates.md) |
| Serialization | `[Serializable]` key/value list wrappers for every dictionary | `[SerializeField] Dictionary<K,V>` | 6.6+ only; wrappers stay below 6.6 |
| Entities | `Entities.ForEach`, `Job.WithCode`, `IAspect`, `GameObjectConversionSystem` | `IJobEntity`, `SystemAPI.Query`, `Baker<T>` | ForEach/IAspect removed 6.5 |
| NGO RPCs | `[ServerRpc]`/`[ClientRpc]` (pre-1.8 style) | `[Rpc(SendTo.Server)]`, `SendTo.ClientsAndHost`, ... | NGO 1.8.0+; versions: `studio:domain-multiplayer` (topology-and-stack-choice) |
A row applies only from its gate on: on an older project line keep the old pattern that compiles there.

## Verify on the target version (before claiming "works")
1. Line: `ProjectSettings/ProjectVersion.txt` + `Packages/manifest.json` / `packages-lock.json` for package versions.
2. API facts from the installed line, not memory: `docs.unity.com/en-us/engine/6000.<x>/...` for that
   line, package source in `Library/PackageCache/<pkg>@<ver>/` (read, never edit).
3. Compile through the channel ai-tooling.md §Live editor vs batch copy picks: live editor → console
   after the recompile; batch copy → `-batchmode -nographics -quit -logFile <path>`, then grep the log
   for `error CS` and `Scripts have compiler errors`.
4. No new obsolete diagnostics in touched files: grep `warning CS0618` (obsolete) and `CS0619` (obsolete as error).
5. Behaviour: touched EditMode/PlayMode tests (`-runTests -testFilter`), full suite once at V2+ (team-protocol §Checks); evidence path
   per the ai-tooling.md ladder.

## Sources
- Unity editor release API (versions, streams, dates; queried 2026-12-16) https://services.api.unity.com/unity/editor/release/v1/releases
- Unity blog: Unity 6.7 LTS is now available (2026-12-09) https://unity.com/blog/unity-6.7-lts-is-now-available
- Unity 6 releases (6.0 LTS end Oct 2026, 6.3 LTS to Dec 2027) https://unity.com/releases/unity-6-releases
- Unity 7 (early 2027) https://unity.com/releases/unity-7
- Unity Manual 6.3: Awaitable introduction (pooling, single await, vs Task) https://docs.unity.com/en-us/engine/6000.3/manual/scripting/programming-distribute-work-threads/async-await-support/async-awaitable-introduction
- NGO 2.6 manual: RPCs (`Rpc` attribute covers all directions since 1.8.0) https://docs.unity3d.com/Packages/com.unity.netcode.gameobjects@2.6/manual/advanced-topics/message-system/rpc.html
- CCGS Unity VERSION.md (record format) https://github.com/Donchitos/Claude-Code-Game-Studios/blob/main/docs/engine-reference/unity/VERSION.md
