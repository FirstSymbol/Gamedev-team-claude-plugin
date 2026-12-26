# Gameplay systems: physics, characters, NavMesh AI, update scheduling, audio code
Read when: implementing or debugging physics, projectiles, character controllers, enemy AI or
NavMesh, many-object updates, gameplay audio code, native plugins/devices or client RPCs. "Measured" = scenario-labs live tests on
6000.3.21f1 (macOS; verify on target). Perf method/budgets: `studio:unity-performance`. Netcode
design: multiplayer-network-engineer. Sound specs: audio-designer.

## Physics: frequency first
- Fixed Timestep 0.02 s (50 Hz) default; 1/60 gives one step per 60 fps frame. Cost multiplies with
  steps per frame: `Physics.Processing` call count near 10 per frame = problem (6.3 Manual).
- Maximum Allowed Timestep default 0.333 s (about 16 steps at 50 Hz): a 400 ms hitch ran 17 catch-up
  steps; cap 0.1 s = 5 steps and the world runs at 0.25x during the hitch. The cap trades the spiral
  for slow motion; pick per game.
- Set Time/Physics settings via `SerializedObject` on `ProjectSettings/TimeManager.asset` /
  `DynamicsManager.asset` and read them back in a new process (`Time.*` setters do not persist).
- Layers: one table (e.g. Environment 8, Player 9, Enemy 10, Projectile 11), Projectile x Projectile
  and Enemy x Enemy off in the matrix unless designed. Queries take explicit layer masks.

## Projectiles and queries
- Discrete tunnels above about `(thickness + 2r + 0.02) / dt` (20 m/s through a 5 cm wall at 50 Hz).
- CCD ladder per object on observed tunneling: Discrete → Continuous Speculative ("often the best
  choice") → Continuous → Continuous Dynamic. Measured: all CCD modes held a static 5 cm wall to
  300 m/s; vs a thin DYNAMIC plate Continuous tunneled from 50 m/s, Continuous Dynamic from 100.
- Fast or fat shots: sweep the projectile's own shape each step (`Physics.SphereCast`/`CapsuleCast`
  from last to next position) - a 0.25 m sphere sweep hit a post a centre ray missed.
- NonAlloc queries: loop to the returned COUNT, never the buffer length; flag `count == buffer.Length`
  (dropped hits); sort by distance when order matters.
- `Physics.autoSyncTransforms` is deprecated: call `Physics.SyncTransforms()` once before querying
  colliders moved by transform. `RaycastCommand` takes `QueryParameters`; batch line-of-sight checks
  with it at scale. Use `QueryTriggerInteraction.Ignore` for sight rays.
- Pools: `ObjectPool<T>` with `collectionCheck` on in development; `CountActive` returns to 0 after a
  wave (test it).

## Characters
| Need | Choice | Numbers |
|---|---|---|
| No physics interplay in the design | `CharacterController` | skin width >= max(0.01, 10 % radius); step 0.1-0.4 m; min move 0 |
| Player pushes / is pushed | floating capsule (Rigidbody + spring ray to ground) | sag = m x g / k; double acceleration on direction reversals for snappy feel |
- One `Move` per frame. Root-motion characters: animation-runtime.md (`OnAnimatorMove`).
- Re-seat a `CharacterController` whenever code or netcode places it (disable, set
  `transform.position`, enable): its cached position otherwise overrides the transform and peers
  see a teleport or a rollback to the origin (G-121).
- Input receiver swaps (weapon switch, possession): keep feeding trigger state while it cannot act
  and sync its previous-press state on the swap frame, or a held button reads as a new press; test
  the swap with one long frame (>= 0.2 s).

## NavMesh (AI Navigation 2.0.x)
- Bake per NavMesh Surface (the Navigation window has no Bake); one Surface per agent type; OffMesh
  Link deprecated (NavMesh Link).
- Voxel size = agent radius / 3 (default); 4-6 per radius indoors; > 8 rarely helps. A door 1.2x
  the agent diameter was closed at 3 voxels per radius, open at 6: doors >= about 1.5x diameter.
- Stairs: Build Height Mesh, or agents read 0.17-0.26 m off the treads.
- Save baked data as an asset: `surface.BuildNavMesh(); AssetDatabase.CreateAsset(surface.navMeshData, path);`
  then save the scene (saving first embeds data and the scene turns binary).
- Scope collection: Collect Objects = Volume or Modifier-only; NavMesh Modifier "Remove Object" on foliage.
- Prove with queries, not pictures: `NavMesh.CalculatePath` PathComplete through every door,
  `SamplePosition` on spawns and treads, data present after reopening the scene.
- Carving reaches queries one frame later (repath next frame); Carve Only Stationary re-carves after
  0.5 s still. On death: disable the agent BEFORE enabling an obstacle (an agent avoids its own obstacle).
- One writer per transform: agent + non-kinematic Rigidbody race. Agent-driven: root motion off,
  animator speed from agent velocity. Animation-driven: `agent.updatePosition = false`, move by
  `deltaPosition`, pull the agent back (0.9 x drift) when drift > agent radius (measured max drift
  0.41-0.45 m at r 0.4 vs 1.84 m without the pull).

## AI structure and update scheduling
| Behaviours | Structure |
|---|---|
| 1-2 | unstructured code |
| few transitions | FSM (transitions grow toward N^2) |
| priorities/interrupts | behaviour tree |
| chained goals | GOAP |
- Brains tick from one director at a chosen rate (e.g. 10 Hz), not per-object `Update`: 200 agents
  measured 0.10-0.15 ms per frame in Update vs about 0.01 ms from a 10 Hz director.
- Mixed object types register with one update hub sorted by type (Survival Kids: mean -12 %, worst
  frame 2.18 → 1.43 ms; measured 7-14 % lower at 1,000-10,000 objects). Statics in hubs need the
  `SubsystemRegistration` reset.
- Perception cheapest first (distance, angle), then one ray on an occluder mask. Visibility/occlusion
  culls: list what shares the mask (low cover props) and test a crouched viewer behind cover inside
  the target room, not only across walls.
- Jobs: a main-thread write to a transform held by a running `TransformAccessArray` job waits for
  the whole job (22-38 ms vs 0.003 ms). Copy transforms out in a small read-only job; write after
  `Complete()`. Build the TAA from your own list, never `FindObjectsByType<Transform>`.
- Burst parallel was slower than managed at 200 agents, faster from 2,000. Proximity queries: grid
  0.3-1.3 ms vs brute force 14-15 ms at 10,000 items x 200 queries. Measure before proposing DOTS;
  decide Entities early (large CPU-driven counts, competitive netcode, determinism).
- Triggers for "anything near me" at scale cost a transform sync per mover: own list + grid instead.
- Zone/aura effects: gate every tick by the liveness of its SOURCE, not only the target; client
  fires only while alive, host rejects claims from dead sources; track life-state edges in a step
  that runs in every state; add a post-death regression test (G-416).

## Device, native and shipping hygiene
- Devices kept warm for fast restart (microphone, camera): close them on every exit path of every
  user (menus, tests, monitors) and test the closed state after each path (G-344).
- Native plugins: release native handles before a domain reload and check the handle before every
  native call; size per-index arrays from the enum/serialized array they index, never a typed count.
- A change that ships a third-party binary in player builds adds its licence notices to the
  credits file shipped with the build in the same change (G-346).

## Netcode facts that change plans (details: multiplayer-network-engineer; versions: `studio:domain-multiplayer`)
- NGO 3.2+ on Unity 6.7+: GhostObjects prediction (early stage), see `studio:domain-multiplayer`
  (topology-and-stack-choice).
- NGO 2.x: NO full client-side prediction/reconciliation and
  no server rewind; client anticipation (`AnticipatedNetworkVariable`, `AnticipatedNetworkTransform`)
  is the building block. `[Rpc(SendTo.Server)]`; `HasAuthority` over `IsServer`; override `OnUpdate`,
  not `NetworkTransform.Update`. Multiplayer Services replaces Lobby/Relay.
- Client→host RPCs: owner-only invoke permission (default lets any client call it on any object;
  check the member name in the installed NGO); no `FixedString*` parameters (the length prefix is
  trusted); strip rich-text tags from player text; one host rate budget per actor across weapons/
  actions that also charges and caps refused requests (uncapped refusal logs = host DoS).

## Audio implementation
- Every AudioSource routes to a mixer group: Output None (default) bypasses the mixer and sliders
  do nothing (also `PlayClipAtPoint`) → pooled emitters routed to SFX.
- Attenuation and distance low-pass happen at the source before any group: muffling = an
  `AudioLowPassFilter` + custom cutoff curve per source (22,000 → 10 Hz), never a low-pass on the
  SFX group.
- Logarithmic rolloff keeps attenuating past Max Distance (gain = min/d, audible far away); Linear
  hits 0 at Max Distance; or cull by distance.
- Volume slider 0.0001..1 → `20 * log10(v)` dB on an exposed parameter NO snapshot drives (a
  snapshot-driven parameter set by script freezes that group's moods until `ClearFloat`).
- Voices: 32 real / 512 virtual (default). Priority, voice split and caps per category come from the one voice
  table in `studio:audio-designer` (unity-mixer-spatial, Budgets); implement the caps in the emitter pool.
  Why: 60 uncapped looping weapon sounds erased the music bed; 8 shooters x impact + casing filled a
  24-voice pool, so in multiplayer cap per source too (drop new at the cap). Steal the lowest priority
  first, then the oldest. Per-frame fades end with a volume-0 step and `Stop` a frame later (at 30 fps
  a 30 ms fade was one hard stop). Pool timing logic in plain C# (EditMode).
- Loops: `loop = true` on a WAV with loop points in its `smpl` chunk plays from the stored loop point; don't trim
  or resample such a file. Test the seam in the target build, not only in the Editor.
- Web builds: duck and filter are not available in the mixer → lower group or source volume in code
  (`studio:stack-unity`, web-platform, Audio).
- Pause via `AudioListener.pause`: menu/UI cues need `ignoreListenerPause` and an unpaused clock.

## Checklist
- [ ] Fixed step and max timestep chosen and persisted; layer matrix set.
- [ ] Tunneling test at the real speed and thickness; sweeps for fast or fat shots.
- [ ] NavMesh saved as asset; path query through every door; Height Mesh on stairs.
- [ ] One writer per transform (agent/physics/animation coupling chosen and tested).
- [ ] AI ticked from a director; worst frame measured at the real agent count in a development player.
- [ ] Every AudioSource routed; frequent sounds capped.

## Sources
- https://github.com/scenario-labs/skills (MIT; scenario-unity-gameplay, measured on 6000.3.21f1, 2026-09)
- https://docs.unity3d.com/6000.3/Documentation/Manual/physics-optimization.html
- https://docs.unity3d.com/Packages/com.unity.ai.navigation@2.0/manual/index.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/job-system-overview.html
- https://docs.unity3d.com/Packages/com.unity.netcode.gameobjects@2.7/manual/learn/dealing-with-latency.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/AudioOverview.html
- https://docs.unity3d.com/Packages/com.unity.entities@1.4/manual/index.html
