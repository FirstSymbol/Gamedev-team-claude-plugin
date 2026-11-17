# Animation runtime: Animator, blend trees, root motion, import rules, rigging, Cinemachine, Timeline
Read when: wiring an Animator Controller, locomotion blend trees, root motion, model/clip import
postprocessors, Animation Rigging, Cinemachine 3 cameras or Timeline cutscenes. Authoring rigs and
clips in Blender: blender-mcp-animator. "Measured" = scenario-labs live tests on 6000.3.21f1.

## Animator order rules
- Lower layers in the list win (override the ones above); additive layers stop at the first Override.
- Transitions are uninterruptible by default. With Ordered Interruption only transitions listed
  above the running one cut in; ties go to list order. An interruption blends from a frozen snapshot
  pose (0 deg/s on the interruption frame): keep interrupting transitions short.
- Override layer without an Avatar Mask replaces the whole body. Additive clips only work over the
  base pose they were authored on. Import masks drop fingers/IK goals a clip does not need (cost).
- Apply Optimize Game Objects late, before shipping (exposed transforms vanish from the scene).
- Gameplay states: allow each trigger from every state where code fires it (async-and-lifecycle.md).
- Transform or camera bug: before compensating in code, list every writer (clip curves on the object
  AND its children, other scripts) and keep one; camera follow anchors to the target's real position,
  never a constant from the camera's initial pose (two writers = orbits, spirals).
- Changing reference speeds or cycle caps: check which clips the controller actually plays first.
- Parameter hashes (`Animator.StringToHash`) in one static class; `Animator.ResetControllerState` (6.3).

## Blend trees
- Child positions = measured clip `averageSpeed` / `averageAngularSpeed` in gameplay units (m/s,
  deg/s), not 0 / 0.5 / 1. Unity sample mocap: Walk 1.08, Jog 3.51 m/s; turns -98 / +77 deg/s.
- Clamp the runtime parameter to the children's extents, or the edge pose holds while speed rises.
- Script speed that disagrees with the clip slides feet (slide p50 0.19 vs 1.14 m/s measured).
  Gate: ground speed within 5 % of the clip, slide p50 < 0.25 m/s.
- Idle is its own state when its pose differs from walk (no exit time on IsMoving); the tree then
  starts at a slow walk. Idle at the tree origin only for in-place clips driven by script speed.
- One-shot blend time: Clamp(0.1 x length, 0.1 s, 0.5 x length); blend out at length minus blend.

## Root motion (per clip, per axis)
| Clip | Bake Into Pose |
|---|---|
| idle | rotation, Y, XZ |
| straight locomotion | rotation, Y |
| turns | Y (keep rotation as motion) |
| height-changing (jump, climb) | leave Y unbaked, Based Upon Feet |
- "Based Upon" never causes drift: a baked axis has zero delta; it only picks where the pose sits
  (Original keeps the file's facing/position; Body Orientation re-centres mocap). Measured over 30 s
  idle: XZ baked 0 m drift, XZ unbaked 0.246 m.
- Apply exactly one move per frame in `OnAnimatorMove`:
  ```csharp
  void OnAnimatorMove() {
      var d = _animator.deltaPosition;          // already per-frame; never multiply by Time.deltaTime
      d.y = _verticalVelocity * Time.deltaTime;  // vertical from code when Y is unbaked/jumping
      _controller.Move(d);
      transform.rotation *= _animator.deltaRotation;
  }
  ```
- `Animator.gravityWeight` is 1 on Y-baked clips, 0 on Y-unbaked ones, blended across transitions.
- Generic rigs: root motion through the Root Node setting.

## Import rules (AssetPostprocessor)
- Scope by folder or a rules file (an unscoped processor turns every FBX Humanoid); rig in
  `OnPreprocessModel`, clips in `OnPreprocessAnimation`; bump `GetVersion()` when rules change;
  never trigger a reimport inside the callbacks.
- Clip roles (loop, bake flags) from file names or rules, never take names: every Mixamo take is
  "mixamo.com". Mixamo download: FBX for Unity, 30 fps, keyframe reduction none, Without Skin for
  clips; In Place off for root motion.
- Reference FBX sub-asset clips. A `.anim` duplicated BEFORE the Humanoid switch keeps bone paths and
  plays on no humanoid (moved it 0.0 deg vs 40.1 deg for a post-switch copy).
- Copy From Other avatar on a different hierarchy imports zero clips, reported only in the import log.
- Translation DoF is off by default on Humanoid.

## Animation Rigging (1.4.x)
- Constraints solve depth-first in hierarchy order: spine before head or hand (wrong order: head
  error 17.9 deg vs 0.0). Chest weight 0.7 under a hand aim, 0.3 under a head look; head aim limits
  -100..100 deg, fade the rig weight as the target goes behind.
- Move one target object at runtime; never rebind constraints (`RigBuilder.Build`) per frame.

## Cinemachine 3 (pin `com.unity.cinemachine@3.1.7`)
- Namespace `Unity.Cinemachine`; `CinemachineCamera` + components. CM2 upgrade: retype to
  `CinemachineVirtualCameraBase`, then Upgrade Entire Project (no Undo: commit first).
- One Brain; move targets, never parent a procedural camera to a mover. Brain Smart Update + Late
  Update blend first on jitter.
- Rig by game type: Third Person Follow for over-the-shoulder; FreeLook + Camera Offset +
  Deoccluder fight each other.
- Cameras on opposite sides blend through the target: set CylindricalPosition blend hint on both
  (closest approach 0.5 m without vs 5.02 m with).
- Deoccluder: Ignore Tag the player; glass on Transparent Layers; triggers never count.
- State-Driven camera: Min 1 s, Wait 0 against flicker. ClearShot priorities: primary 2, fallback 1.
- Switch cameras with `cam.Prioritize()` (setting `Priority` from an editor script left the Brain on
  the old camera). Timeline owns the Brain while it plays: priority changes are ignored until it stops.
- Reset temporal effects (TAA/motion blur) on camera cuts (technical-artist).

## Timeline (1.8)
- Tracks for continuous actions, markers for instants, Signals when there is no payload.
- A receiver gets every notification routed to it: `if (notification is MyMarker m)` type check.
- Mixers run while scrubbing: spawn in `OnGraphStart`, destroy after; test markers and the camera
  handback in Play mode (scrubbing fires no markers).
- `editorSettings.frameRate`; 30 fps default for cutscenes unless the project says otherwise.

## Sources
- https://github.com/scenario-labs/skills (MIT; scenario-unity-animation, measured on 6000.3.21f1, 2026-09)
- https://docs.unity3d.com/6000.3/Documentation/Manual/RootMotion.html
- https://unity.com/blog/engine-platform/state-machine-transition-interruptions
- https://docs.unity3d.com/Packages/com.unity.animation.rigging@1.3/manual/RiggingWorkflow.html
- https://docs.unity3d.com/Packages/com.unity.cinemachine@3.1/manual/CinemachineUpgradeFrom2.html
- https://unity.com/blog/engine-platform/extending-timeline-practical-guide
- https://docs.unity3d.com/6000.3/Documentation/Manual/Playables-Graph.html
