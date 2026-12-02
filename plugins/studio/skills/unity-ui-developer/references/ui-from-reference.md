# UI from a reference: inventory, measure, build, capture
Read when: building or matching a screen/HUD from a reference image, Figma frame or UX spec.
Engine details (scaling, canvases, focus): ui-implementation.md.

## 1. Inventory first
- Write the list before touching Unity: every element, its order, alignment, parent group, size,
  states shown, text, icon/art asset, and which existing sprite/prefab covers it.
- Mark each item: shown / implied / not shown. Only "shown" is built. "Implied" and "not shown"
  (empty state, error, disabled, long text) go to the gap list and are ASKED, not invented.
- Check the UX spec (`.team/specs/<feature>/ux/`) for loc keys, states, events; the reference
  wins on look, the spec on behavior; a conflict is a gap.

## 2. Measure
- Pick the reference resolution (1920x1080 or the reference's own) and read sizes in reference px.
  Figma: read frame size, auto-layout gap/padding, text style via read-only MCP calls.
- Image only: measure on the pixel grid (crop and zoom); take edge-to-edge distances, not eyeballed.
  Record as numbers: x, y, w, h, gap, font size, corner radius.
- Convert once: ref px to canvas units at the project's scaler (ui-implementation.md Scaling).
  Neighbour top + height + gap from constants, never typed per-element offsets.
- Anchor each element to its own corner or edge; stretch only what the reference stretches.
- Reuse existing sprites, 9-slices, fonts, prefabs; a missing asset is a handoff to
  art-director, not a placeholder shipped silently.

## 3. Touch targets
- Meet the platform minimum (about 7-9 mm; 44x44 pt iOS, 48x48 dp Android) with a transparent
  padded hit rect (Image with alpha 0 and raycast on, or UI Toolkit padding/pickingMode), never by
  enlarging or stretching the visible art away from the reference.
- Spare panel height: fill with designed elements from the reference, never by stretching art.
- Neighbouring hit rects must not overlap; check on a capture with the debug overlay.

## 4. Aspect checks
- Test the narrowest and widest layouts the product ships (e.g. 9:16 phone portrait, 16:9, 21:9).
- Checklist per aspect: nothing clipped, safe area respected, no overlap between HUD, toasts and
  overlays, longest localized string fits, anchors keep edges.
- "Nothing overlaps" needs a capture with all overlays visible at the narrowest layout; otherwise
  report "frame fit only".
- Camera/aspect changes: visibility measured against baseline; never reduced without a design decision.

## 5. Capture
- ONE format first: the human's device (or the reference's), downscaled (long edge about 1280);
  compare side by side with the reference; list differences in numbers.
- After the human approves, run the remaining formats in ONE batch run and review them together.
- Methods: uGUI overlay canvases do not reach a camera RenderTexture, so use Screen Space Camera on
  a hidden camera; UI Toolkit via a cloned PanelSettings with `targetTexture`; or a player
  build. Capture only from inside the app (Game view or camera), never the desktop (mcp-live-apps).
- Before capturing: set locale, state and data to the reference's; same time, same selection.
- Never run capture or tests in the human's open editor unless the handoff says so; batch mode on a
  clean copy (team-protocol §Shared machine).
- Keep one capture per format in the report; mention what was not checked.

## 6. Figma intake (read-only)
- Open file must be this project's (`figma_get_status`, `figma_list_open_files`); read the node, its
  auto-layout, styles, variables and export PNG/SVG of art; never edit, rename or move.
- Tokens (colors, spacing, type) map to existing project styles; a new token is a handoff to
  ux-ui-designer/art-director.
- Exports: use only what the spec lists; check licence and size; no Figma = work from the image.

## 7. Done check
- Side-by-side diff has no unexplained difference; gaps and deviations listed in the report.
- Values bound to the authority; no regulated figure hard-coded; hidden screens not navigable.

## Sources
- https://docs.unity3d.com/Packages/com.unity.ugui@2.0/manual/HOWTO-UIMultiResolution.html
- https://docs.unity3d.com/6000.3/Documentation/Manual/UIE-Runtime-Panel-Settings.html
- https://developer.apple.com/design/human-interface-guidelines/accessibility (touch target 44 pt)
- https://developer.android.com/guide/topics/ui/accessibility/principles (48 dp touch target)
- https://github.com/scenario-labs/skills (MIT; scenario-unity-ui)
