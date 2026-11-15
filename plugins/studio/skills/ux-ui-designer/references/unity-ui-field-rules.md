# Unity 6.3 UI: field-measured rules a spec must encode
Read when: writing the Unity implementation notes of a screen spec, choosing uGUI vs UI Toolkit per
screen, specifying scaling/touch sizes/layers/focus, a settings screen, a mixed-system UI, or
reviewing captured Unity UI. Engine detail stays in `studio:stack-unity` (input-and-ui); code in
unity-developer. Measured in 6000.3.21f1 on macOS by the source project (verify: Windows/device).

## Choose the system per screen (6.3 comparison matrix)
| Only UI Toolkit | Only uGUI | Both (never a reason to pick) |
|---|---|---|
| data binding, USS transitions, flexible layout, global styles, dynamic atlas, RTL and emoji, SVG | Animation Clips / Timeline, serialized events, Scene-view authoring | custom shaders (UI Shader Graph), world space |
- No blocker: keep the project's system. UI-heavy or designer-led projects lean UI Toolkit. Split
  by screen only when both columns are needed; then the spec carries a layer table and focus handoffs.
- Arabic/Hebrew text: UI Toolkit (RTL is UI Toolkit-only in 6.3 without a plugin).

## Scaling and touch size
- One reference resolution per project, written in the spec (default landscape 1920 x 1080, Scale
  With Screen Size). Match by orientation: both orientations -> Match 0.5. With a landscape
  reference, Match 0 shrinks a portrait phone to 0.5625x and Match 1 inflates it 1.78x. A
  portrait-only game uses a portrait reference (1080 x 1920) where width-match (0) is right.
- The two systems blend Match differently (uGUI log-space, UI Toolkit linear): same settings give
  1.0 vs 1.17 at 1080 x 1920 (1.20 vs 1.48 at 1170 x 2532). The spec states expected scale per
  system and device, or the HUD ends up 17 % larger in one system.
- Phones need a handheld multiplier derived from a touch-target check, not a smaller laptop layout:
  e.g. 88 reference px x 1.35 = 119 px vs a 7 mm target (116 px at 420 dpi). Thumb controls at
  Constant Physical Size.
- Anchors: corner widgets anchored to their corner while viewed at the design resolution, scale 1;
  center anchors on corner UI drift off screen on 21:9.
- Device matrix in every spec: phone portrait (1080 x 1920 @ 420 dpi), 16:9 laptop, 4K; plus
  tablet, 21:9, tall phone (1170 x 2532) when the brief names them.

## Safe area (mobile)
- HUD lives in ONE safe-area panel per UI system; render outside the safe area on, backgrounds bleed.
- UI Toolkit top inset = `Screen.height - safeArea.yMax` (y flips between screen and panel space).
- The Device Simulator is one finger, no performance, no native plug-ins: multitouch HUDs need a
  device check listed as Assumed until done.

## Layers, selection, focus
- One sort-order table for both systems, distinct values (e.g. HUD 0, menus 10, modal 20):
  `Canvas.sortingOrder` and `PanelSettings.sortingOrder` rank against each other for drawing and
  input; a tie leaves the top layer to Hierarchy order (pause menu under the HUD).
- Mouse, keyboard and gamepad share one selection: hover selects; first selection lands one frame
  after a screen shows; mouse exit then a gamepad press resumes on the last item. Spec the default
  and remembered selection per screen.
- Popups crossing systems: the spec names where focus goes on open and returns on close.
- Hidden screens: 0 interactable controls (a canvas hidden by render-disable alone stays navigable).
- Rebinds reach UI navigation only when the UI input module uses the project-wide actions: spec a
  rebind test that navigates a menu with the new binding.
- One UI scene (additive) holding the only EventSystem, shared across levels.

## Text and localization
- Outline/shadow/underlay in the font material, not as extra components (Shadow + Outline made
  28 triangles into 280; material effects stayed at 30).
- Each UI system has its own font fallback chain (TMP Settings vs Panel Text Settings): a CJK string
  covered in TMP still showed tofu in a UI Toolkit HUD. Spec the glyph gate per locale per system;
  fallback assets share one sampling size and padding (e.g. 80 pt / 8).
- Code-filled drop-downs (quality, resolution) must refill on locale change and keep the selection:
  edge case in every settings spec.
- Never break a line inside a word; truncation and overflow are review failures at every device.

## Settings screen specifics
- Quality list = the platform's levels only (runtime list differs from the editor list).
- Volumes in dB on mixer groups (Master/Music/SFX exposed); resolution list non-empty on desktop,
  hidden on mobile; rebinds saved as override JSON and restored at boot.

## Cost-aware layout decisions (spec level)
- Static and per-frame content on separate canvases/panels; no layout groups on per-frame UI.
- World-space bars (names, health): one shared canvas or UI Toolkit world space; one canvas per enemy
  means batches grow with enemies (400 plates = 400 batches).
- Round minimap or rounded clip: pre-cut frame art or a shader clip; stencil masks break batches.
- UI sprite atlases with rotation and tight packing off (else flipped or bleeding icons); an atlas
  took 40 batches to 14.
- Screen hidden for minutes: removed from the hierarchy (bindings stop); hidden briefly: display
  none; blinking: opacity/offscreen. State the screen's expected lifetime in the spec.
- Invisible UI still costs fill: covered or alpha-0 menus are disabled, not faded to 0.

## Review of captured Unity UI
- Look at the contact sheet AND a 4K crop at full size; HUD judged over the brightest, busiest
  frame of a real level; translucent panels read lighter in-engine (linear blending) than in a
  design tool: judge on the capture.
- Hierarchy: one title level, the only accent surface = the primary action; 8 px spacing scale;
  labels on one left edge, controls on one shared column at every width; dialogs top-anchored.
- Same composition on phone, laptop and 4K; the phone is not a shrunken laptop.
- Contrast 4.5:1 body / 3:1 large text on the worst backdrop (our accessibility.md thresholds win).
- Overlay canvases never reach a camera render target: screenshots for review come from a
  Screen Space Camera capture or a cloned PanelSettings target texture (tell unity-developer).

## Sources
- https://github.com/scenario-labs/skills (MIT; game-engines/unity/scenario-unity-ui, ported from edemaistre/unity-expert-skills)
- Unity Manual 6.3: Comparison of UI systems https://docs.unity3d.com/6000.3/Documentation/Manual/UI-system-compare.html
- Unity Manual 6.3: Panel Settings https://docs.unity3d.com/6000.3/Documentation/Manual/UIE-Runtime-Panel-Settings.html
- uGUI 2.0: Designing UI for multiple resolutions https://docs.unity3d.com/Packages/com.unity.ugui@2.0/manual/HOWTO-UIMultiResolution.html
- uGUI 2.0: TMP font asset fallback https://docs.unity3d.com/Packages/com.unity.ugui@2.0/manual/TextMeshPro/FontAssetsFallback.html
- Unity how-to: Unity UI optimization tips https://unity.com/how-to/unity-ui-optimization-tips
- Unity forum: mixing uGUI and UI Toolkit sorting order https://discussions.unity.com/t/mixing-unity-ui-ugui-and-ui-toolkit-sorting-order-not-working/890201
- Andy Touch, Optimizing Unity UI (Unite 2017) https://www.youtube.com/watch?v=eH-PdFKgctE
