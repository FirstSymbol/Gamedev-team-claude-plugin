# Unity architecture patterns (practitioner reference)

## Layering for a feature
| Layer | Type | Unity-free? | Tested in |
|---|---|---|---|
| Config/data | ScriptableObject, JSON, Remote Config | data only | EditMode |
| Domain logic | plain C# classes/structs, interfaces | yes | EditMode (fast) |
| Services | plain C# + Unity API adapters (time, input, save, net) | adapters no | EditMode with fakes |
| View/presenter | MonoBehaviour, UI Toolkit controllers | no | PlayMode |
Rule: MonoBehaviours translate engine events into domain calls and render state. Keep them thin.

## Composition / DI options
| Option | Use when | Notes |
|---|---|---|
| Composition root (default) | every project; enough for small and mid games | one `Bootstrap` MonoBehaviour wires services in `Awake`; constructor injection into plain C# |
| VContainer | a container is warranted (many scopes, services, entry points) | fast, IL2CPP-friendly, source-gen; `LifetimeScope` per scene |
| Extenject/Zenject | existing project uses it | heavier, reflection; keep, don't mix with another container |
| Service locator | legacy | allowed only behind an interface; never `static` grab-bag |
Avoid: `FindObjectOfType`/`FindAnyObjectByType` at runtime, `GameObject.Find`, static singletons with
state that survives domain reload off (Enter Play Mode Options) — reset statics with
`[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]`.

```csharp
public sealed class GameLifetimeScope : LifetimeScope {
    [SerializeField] RewardsConfig rewardsConfig;
    protected override void Configure(IContainerBuilder b) {
        b.RegisterInstance(rewardsConfig);
        b.Register<IClock, UnityClock>(Lifetime.Singleton);
        b.Register<DailyRewardService>(Lifetime.Singleton);
        b.RegisterComponentInHierarchy<DailyRewardView>();
        b.RegisterEntryPoint<DailyRewardPresenter>(); // IStartable/ITickable without MonoBehaviour
    }
}
```

## Communication patterns
| Pattern | Use | Pitfall |
|---|---|---|
| C# events / `Action` | 1:N inside a module | must unsubscribe; leaks keep destroyed objects alive |
| ScriptableObject event channels | designer-wired cross-scene signals | hard to trace; name channels clearly |
| Message bus (MessagePipe, custom) | decoupled modules, many publishers | overuse = invisible control flow |
| Reactive (R3/UniRx) | UI binding, streams | learning curve; dispose subscriptions (`AddTo(this)`) |
| Direct interface call | clear owner relationship | fine — prefer it when coupling is legitimate |
| UnityEvent | rare designer-wired responses | serialized hard refs resolved by method name; 0 B per invoke after warm-up (measured) |
- Event channels: iterate listeners BACKWARDS (a self-removing listener skips the next otherwise);
  ship a debug plan: listener count, a log toggle, a `RaiseDebug()` callable from tests/editor.
- Composition root runs first: `[DefaultExecutionOrder(-1000)]` on the bootstrap/LifetimeScope
  (without it a consumer's `Awake` found no service, measured) and fails loudly on missing config.
- Every prefab must run alone in an empty scene (no hidden dependency on scene singletons): one
  PlayMode test per key prefab.

## State management
- Game flow: explicit state machine (`IState { Enter; Tick; Exit }`) owned by a plain class;
  avoid booleans like `isPaused && !isLoading && ...`.
- Character/AI: hierarchical FSM or behaviour tree; Animator state machine only for animation.
- UI screens: stack-based navigator (push/pop), each screen = presenter + view.

## Data with ScriptableObjects
- Static config (items, levels, balance tables) → SO assets; runtime state → plain C# objects.
- Never mutate SO assets at runtime in builds expecting persistence (edits persist in Editor only).
  Measured on 6.3: a Play-mode write lives only in Editor memory (`IsDirty` false, `.asset` unchanged
  even after `SaveAssets`), so a file-hash test never catches it; guard in the playing process
  (snapshot SO values before Play, compare after). Builds restart from the baked value every launch.
- Runtime modifiers apply to a struct copy of the SO data (`var stats = config.Stats;`).
- Session state kept in an unreferenced SO resets after a scene load in builds: keep it referenced
  or hold it in C#. Live registries = runtime sets (objects register in `OnEnable`), not scene searches.
- Enums only for sets fixed "by some law"; categories designers extend become SO assets.
- Large tables: import from CSV/Sheets via editor tool into SOs; keep source of truth explicit.
- Use `[CreateAssetMenu]`, validation in `OnValidate`, and unique IDs (string/GUID) not list indices.

## Object lifetime & pooling
- `UnityEngine.Pool.ObjectPool<T>` for bullets/VFX/UI rows; reset state on `actionOnGet`.
- Scene loading: additive scenes for persistent systems (Bootstrap scene) + content scenes.
- `DontDestroyOnLoad` only for a single root object owned by the composition root.
- Components that register with a scene object via a serialized reference get it the same way as
  their siblings (incl. scene overrides); check them in Play mode, not only in an editor preview.
- Camera/aspect changes: measure gameplay-relevant visibility at the narrowest and widest
  supported aspects vs the old baseline; never reduce it without a design decision.
- Builder/generator batch runs churn unrelated assets: revert those; commit the scene + prefabs of one run together.
- Pooled/hidden views: cache render state (property-block tint, renderer enabled) per model or
  renderer and restore each one's own value; skip renderers a self-timed effect (muzzle flash) owns;
  never one view-wide flag or a snapshot taken mid-effect.

## Platform and module guards
- Platform code behind `#if UNITY_ANDROID`/`UNITY_IOS`/…; IL2CPP-safe (no unpreserved reflection:
  `link.xml` / `[Preserve]`).
- Optional modules/packages via asmdef `versionDefines`, not hard references; limit per-platform
  assets/native plugins with the importer's platform settings.

## Save/load
- Versioned DTOs (`saveVersion` int + migrations), never serialize MonoBehaviours directly.
- Write to temp file then atomic replace; `Application.persistentDataPath`; handle corrupt files.
- Save ids, not object references; keep a backup of the previous file; tests: EditMode round trip,
  corrupt-file fallback, v1 → vN migration; persistence claims proven by running a built player twice.
- Corrupt = parse/format failure only. IO/permission errors (file locked by a second instance, ACL)
  → retry 3x, then "unavailable": in-memory session, persistence off, files untouched (treating them
  as corrupt rolled progress back to the backup). Test: hold the file with `FileShare.None`.
- Newer schema than this build reads → read-only, never quarantine or replace. Tightened validation
  limits degrade old values at read (drop + note), never throw from the reader.
- Persisting services never throw save IO into gameplay after mutating state: dirty flag, retry on
  the next change, flush on quit. Dev/cheat tools write only a sandbox profile dir or no-persist session.
- Renamed `[SerializeReference]` classes need `[MovedFrom]` in the same change (entries load as null
  otherwise); `[Serializable]` on every such type (required from 6.4).
- Server-authoritative economies: client save is cache only (see `studio:domain-f2p-liveops`).

## Shared code with .NET backend
- Put DTOs/contracts/pure rules in a `netstandard2.1` library; consume in Unity as a
  local package (`file:` path in manifest) or prebuilt DLL in `Assets/Plugins`; no Unity refs in it.
- Avoid APIs Unity's Mono/IL2CPP lacks: Unity 6.x exposes only .NET Standard 2.1 / C# 9
  (Unity 7's .NET level: verify when it ships). `System.Text.Json` ships with Unity from 6.5 (bring
  NuGet DLLs before); Newtonsoft `com.unity.nuget.newtonsoft-json` stays the safe client default.

## Folder/asmdef layout (typical)
```
Assets/_Project/
  Runtime/Core (Game.Core.asmdef)        domain + services, no UI
  Runtime/Features/<Feature>/ (Game.<Feature>.asmdef → Core)
  Runtime/UI (Game.UI.asmdef → Core, Features)
  Editor/ (Game.Editor.asmdef, includePlatforms: Editor)
  Tests/EditMode (Game.Tests.EditMode.asmdef, UNITY_INCLUDE_TESTS)
  Tests/PlayMode (Game.Tests.PlayMode.asmdef)
```
- Dependencies point inward (Features → Core, never Core → Features). Cycles = compile error.
- Core asmdef with `noEngineReferences: true` holds rules testable in milliseconds. A runtime asmdef
  referencing an editor asmdef compiles in the Editor and fails the player build (measured): check
  the asmdef graph in CI.
- Split asmdefs to cut iteration time; don't over-split (< ~20 lines each is noise).

## Sources
- Unity e-book "Level up your code with design patterns and SOLID" (Unity, 2024 ed.) https://unity.com/resources/design-patterns-solid-ebook
- Unity e-book "Create modular game architecture with ScriptableObjects" https://unity.com/resources/create-modular-game-architecture-with-scriptable-objects-ebook
- VContainer docs https://vcontainer.hadashikick.jp/
- Unity Manual: Assembly definitions https://docs.unity3d.com/Manual/assembly-definition-files.html
- Unity Manual: Object pooling API https://docs.unity3d.com/ScriptReference/Pool.ObjectPool_1.html
- Unity Manual: Configurable Enter Play Mode https://docs.unity3d.com/Manual/configurable-enter-play-mode.html
- Unity forum: CoreCLR, Scripting and .NET update, October 2026 (7.0 alpha still .NET Std 2.1 / C# 9) https://discussions.unity.com/t/coreclr-scripting-and-net-update-october-2026/1738338
- Unity Manual: Upgrade to Unity 6.5 (Base Class Library adds System.Text.Json) https://docs.unity.com/en-us/engine/6000.5/manual/upgrade-guides/upgrade-guide-unity65
- scenario-labs/skills (MIT), scenario-unity-architecture (measured on 6000.3.21f1) https://github.com/scenario-labs/skills
- Unity: Organizing your project https://unity.com/how-to/organizing-your-project
