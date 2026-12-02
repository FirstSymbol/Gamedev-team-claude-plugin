# UI implementation: scaling, canvases, layout, focus, text, UI Toolkit costs, capture
Read when: building or fixing menus, HUD, settings or rebinding screens in uGUI or UI Toolkit.
System choice, Input System basics, safe areas, localization: `studio:stack-unity` (input-and-ui).
Screen specs: ux-ui-designer. "Measured" = scenario-labs live tests on 6000.3.21f1.

## System choice deltas (6.3 Manual matrix)
- uGUI is still the 6.3 runtime recommendation. UI Toolkit only: data binding, USS transitions,
  flexible layout, global styles, dynamic atlas, RTL and emoji, SVG. uGUI only: Animation Clips and
  Timeline, serialized events, Scene-view authoring.
- Custom shaders (UI Shader Graph) and world space exist in BOTH in 6.3: never a reason to pick uGUI.
- No blocker → keep the project's system; split by screen when both columns are needed and record
  the layer table below.

## Scaling
- One reference resolution 1920x1080, Scale With Screen Size, Match 0.5 when both orientations
  ship. With a landscape reference, Match 0 shrinks a portrait phone to 0.5625x; Match 1 inflates 1.78x.
- uGUI blends Match in log space, UI Toolkit linearly: at 1080x1920 uGUI 1.0 vs UI Toolkit 1.17
  (1170x2532: 1.195 vs 1.477) → compute the PanelSettings scale separately; same Match ≠ same size.
- Anchor each element to its own corner/edge (centre anchors drift off screen on 21:9); keep scale 1.
- Phones: a handheld multiplier from a touch-target check (e.g. 88 ref px x 1.35 = 119 px ≈ 7 mm at
  420 dpi). World-space canvas: scale 0.01 (100 px = 1 unit).

## uGUI canvases and layout
- A Canvas is the rebuild AND batch unit; canvases never batch with each other (400 world-space name
  plates = 400 batches → shared canvas, UI Toolkit world space or sprites).
- Hide with `Canvas.enabled = false` (0 mesh regenerations vs 200 for `SetActive` on 200 graphics) plus
  `CanvasGroup.interactable = false`, or hidden buttons stay navigable.
- Layout resolves preferred, else min, else 0: an empty child under Control Child Size collapses (add
  a Layout Element floor). Content Size Fitter only at the top; pivot sets growth direction; no layout
  groups on per-frame UI. Explain surprises by reading min/preferred/flexible of parent and children.
- Sprite Atlas for UI: rotation and tight packing OFF (upside-down/bleeding icons); 40 → 14 batches.
- Text effects in the TMP material: Shadow + Outline components turned 28 triangles into 280; TMP
  outline/underlay stayed at 30.

## Selection, focus, layers (both systems)
- First selection lands one frame after a screen shows; remember the last selection for gamepad;
  hover selects. A screen without a first selection = dead keyboard/gamepad.
- One sort-order table for both systems (e.g. HUD 0, menus 10, modal 20): `Canvas.sortingOrder` and
  `PanelSettings.sortingOrder` rank against each other for drawing and input; a tie falls back to
  Hierarchy order → distinct values only.
- Focus crosses systems through the EventSystem: `element.Focus()` selects the panel;
  `EventSystem.current.SetSelectedGameObject(uguiButton)` blurs it. Return focus explicitly after a
  uGUI popup over UI Toolkit.
- UI in its own additive scene holding the only EventSystem.
- Subscribe in `OnEnable`, `-=` in `OnDisable` (handlers pile up on reloads otherwise).
- Shared global state (cursor lock, input block, timeScale): one owner bit per screen; each overlay
  sets/clears only its bit and restores only what it changed; never open over another owner's screen.

## HUD geometry and state (field rules)
- Positions come from shared constants (neighbour top + height + grid gap; one sort-order table),
  never typed offsets; tests read the BUILT RectTransforms (`anchoredPosition` vs spec, no overlap
  with every element in that corner on all canvases). Pure helper tests do not prove the view uses them.
- An element drawn on a semi-opaque plate is created after it (`SetAsLastSibling`); measure its
  pixels on a capture. Narrowing a text box: check the longest localized string at its font size;
  size text boxes only after a forced layout rebuild, never from bounds read in the frame the text changed.
- "Nothing overlaps" claims need a capture with the HUD, toasts and every overlay at the narrowest
  layout; otherwise say "frame fit only".
- What a widget shows (locked/ready, totals, "+N") comes from the authority's own predicate or pure
  function and a source-confirmed baseline (never the pre-sync placeholder); fade/hold timers in a
  plain class with explicit dt. Trace who feeds the data in each scene; moving an element to another
  canvas keeps its hide path.

## Text and fonts
- TMP fallbacks never reach UI Toolkit text: UI Toolkit resolves its own font and Panel Text Settings
  (a CJK font in TMP Settings still left "設定" missing in the HUD). Gate every locale per system.
- All fallback assets share one sampling point size and padding (~1/10, e.g. 80/8); split CJK across
  assets; RTL means UI Toolkit.
- Code-filled drop-downs refill on the locale-changed event.
- `enableWordWrapping` is obsolete in 6.3 (use `textWrappingMode`; verify: ugui 2.0 TMP API).

## UI Toolkit costs
- At most 8 textures per batch (batches = ceil(N/8)); dynamic atlas filters by size (256 px in the demo).
- A static panel split across vertex buffers draws twice: raise `PanelSettings.vertexBudget`
  (12,000 vertices: 3 batches at 0, 1 at 20000).
- Stencil masks (rounded `overflow: hidden`) break batches; 7 nesting levels max: pre-cut a round
  minimap frame or clip in a shader. One big class swap cost 18 ms of Update Style: no class toggles
  on big containers; animate transforms with usage hints.
- Hide by duration: `RemoveFromHierarchy` for long absences (0.005 ms/frame; re-adding a 120-row
  screen 2.2-3.3 ms), `display: none` between (bindings keep running, ~0.9 ms/frame), opacity or
  off-screen for blinking.
- Runtime binding: `[GeneratePropertyBag]` on the class needs `[assembly: GeneratePropertyBagsForAssembly]`
  too, or bindings fall back to reflection. Markers: `UIElements.UpdateRuntimeBindings`,
  `.UpdateLayout`, `.UpdateStyle`; find idle invalidations with `SetPanelChangeReceiver`.
- A stylesheet loads every asset it references. One USS error empties the sheet (unity-6.3-traps).
- Budget default: idle HUD adds 0 GC, 1 batch, 0 panel changes per frame. Gate with the
  `Render/Batches Count` profiler recorder, not the Frame Debugger.
- After 6.3: Panel Renderer replaces UIDocument (6.5, UIDocument keeps working); UXML Factory/Traits
  removed in 6.6 (`[UxmlElement]`).

## Capture and tests
- Overlay canvases never reach a camera RenderTexture: capture uGUI via Screen Space Camera on a
  hidden camera, UI Toolkit via a cloned PanelSettings with `targetTexture`, or in a player.
- Check device sizes: phone portrait 1080x1920, laptop 1920x1080, 4K (look at a 4K crop).
- Tests: PlayMode for selection, gamepad navigation, hidden screens, rebind, additive UI scene, layers
  and focus, locale switch; EditMode UI interaction tests with `com.unity.ui.test-framework` (6.3).
- Contrast 4.5:1 body / 3:1 large text (WCAG; details ux-ui-designer).

## Sources
- https://github.com/scenario-labs/skills (MIT; scenario-unity-ui, measured on 6000.3.21f1, 2026-09)
- https://docs.unity3d.com/6000.3/Documentation/Manual/UI-system-compare.html
- https://docs.unity3d.com/Packages/com.unity.ugui@2.0/manual/HOWTO-UIMultiResolution.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/UIE-Runtime-Panel-Settings.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/UIE-best-practices-for-managing-elements.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/UIE-runtime-binding-types.html
- https://docs.unity3d.com/Packages/com.unity.ugui@2.0/manual/TextMeshPro/FontAssetsFallback.html
- https://unity.com/how-to/unity-ui-optimization-tips
- https://discussions.unity.com/t/mixing-unity-ui-ugui-and-ui-toolkit-sorting-order-not-working/890201
