# UI accessibility implementation (screen readers, text scale, colour, motion, focus)
Read when: a spec or market asks for accessibility, a screen ships to console/mobile/PC players, or you
add settings, menus or HUD. What to support (requirements, WCAG targets, wording) comes from the
ux-ui-designer spec; legal obligations (e.g. EU Accessibility Act, CVAA) from `studio:compliance-advisor`.
API facts: Unity 6.3 Accessibility module (as of 2026-12; verify: docs.unity.com 6000.x accessibility).

## Screen readers (Unity 6.3+: Windows, macOS, Android 8.0+, iOS)
- Unity UI is invisible to screen readers by default: build an `AccessibilityHierarchy` per screen and
  assign it to `AssistiveSupport.activeHierarchy` while the screen shows; set it to `null` on hide.
  Works for uGUI, UI Toolkit and world objects alike (the API is UI-system agnostic).
- Per control: `AccessibilityNode` with `label` (visible text or localized key), `role`
  (`AccessibilityRole.Button`, ...), `state` (e.g. `Disabled`), `frame` in screen pixels updated on
  layout change (UI Toolkit: `GeometryChangedEvent`, `worldBound` x `panel.scaledPixelsPerPoint`).
- Activation: handle `node.invoked` (called `selected` before 6.3) by sending the control's own submit
  path (UI Toolkit `NavigationSubmitEvent`, uGUI `onClick`), never a parallel code path.
- Re-assign the hierarchy on `AssistiveSupport.screenReaderStatusChanged` (the OS sets it to null when
  the reader turns off). On screen swaps call `AssistiveSupport.notificationDispatcher.SendScreenChanged`;
  on partial changes `SendLayoutChanged`; toasts and results `SendAnnouncement` (rapid repeats get dropped).
- 6.7+ (experimental): Project Settings > UI Toolkit > Accessibility > "Generate Accessibility
  Hierarchies for Runtime Panels" derives nodes for Label, Button, Toggle, TextField, Slider,
  ScrollView; still check labels/order and add nodes for custom controls and uGUI.
- Labels are localized strings, never sprite names; decorative images get no node; reading order =
  visual order (sort nodes top-left to bottom-right per group).

## Text scale and readability
- Read `AccessibilitySettings.fontScale` and `isBoldTextEnabled` (Android/iOS) at start and on
  `fontScaleChanged`/`boldTextStatusChanged`; desktop/console → an in-game text size option.
- Scale text via a token multiplier (uGUI font sizes / UI Toolkit USS variables), never the whole
  canvas; re-check the longest localized string at the largest step (layouts must wrap or scroll).
- Subtitles/captions: honour `isClosedCaptioningEnabled` as the default for the in-game subtitle setting.

## Colour, motion, input
- Never colour alone for state (locked, rarity, team, damage type): add icon, shape or text. A colour-
  blind option swaps palette tokens (USS variables or a ScriptableObject palette), not per-screen art.
- Contrast 4.5:1 body / 3:1 large text and UI parts (WCAG); check on captures over real backgrounds.
- Reduced motion option (no OS API in Unity): gate screen shake, parallax, flashing, looping
  tweens and auto-scrolling text behind one setting; no flashing above 3 per second regardless.
- Focus: every control reachable by keyboard/gamepad in visual order, visible focus ring, no focus
  traps; hold-to-confirm and timed prompts get a toggle or longer timing option; remappable inputs
  via Input System rebinding (`studio:stack-unity` input-and-ui).

## Test (add to the screen's done list)
1. Editor: Play mode, Window > Accessibility > Hierarchy Viewer: every interactive control has a
   node with label, role, state and a frame matching the capture.
2. Device: one pass with the platform reader (Narrator, VoiceOver, TalkBack): reach and activate
   every control, hear each screen change; record the platform in the impl report.
3. Largest text scale + longest locale capture; colour-blind and reduced-motion modes captured once.
- No device or reader available → report "screen reader: hierarchy viewer only, device pass pending".

## Sources
- Unity Manual 6.3: Get started with screen reader support https://docs.unity.com/en-us/engine/6000.3/manual/accessibility/screen-readers-get-started
- Scripting API 6.3: AssistiveSupport https://docs.unity.com/en-us/engine/6000.3/script-reference/unityengine/accessibility/assistivesupport
- Scripting API 6.3: IAccessibilityNotificationDispatcher https://docs.unity.com/en-us/engine/6000.3/script-reference/unityengine/accessibility/iaccessibilitynotificationdispatcher
- Scripting API 6.3: AccessibilitySettings https://docs.unity.com/en-us/engine/6000.3/script-reference/unityengine/accessibility/accessibilitysettings
- Unity Manual 6.7: New in Unity 6.7 (UI Toolkit accessibility hierarchy generation) https://docs.unity.com/en-us/engine/6000.7/manual/whats-new/unity67
- Unity accessible sample project (LetterSpell) https://github.com/Unity-Technologies/a11y-public-sample
- W3C WCAG 2.2: contrast minimum and three flashes https://www.w3.org/TR/WCAG22/
- Game Accessibility Guidelines https://gameaccessibilityguidelines.com/
