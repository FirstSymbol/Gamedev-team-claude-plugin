# Tripo web studio: UI map and verified flows (read inside the studio)
Mapped on screen 2026-11-17 from a localized studio UI; English names below are translations (the English UI
wording may differ, verify). Record the exact labels you see in `manifest.md`. Prices: tripo-web.md §Costs.

## Layout
- Workspace URL `https://studio.tripo3d.ai/<locale>/workspace/generate` (new) and
  `.../workspace/<tool>/<asset uuid>` for an opened asset (verify; else tripo3d.ai → Studio).
- Header: workspace menu, Home, Assets; right side **credit balance badge** (coin icon + number) next to an
  Upgrade/Update button (billing: never click), notifications, avatar (account: never open).
- Left rail tools: Image (not used), **Model** (generate), **Segment**, **Remesh** (retopology), Smart UV,
  **Texture** (sub: Edit, Upscale, PBR), **Rig** (sub: Animation).
- Right panel: Assets tab (your models, newest first; upload OBJ/FBX/STL/GLB ≤ 150 MB) and Properties.
- Viewer top-right: **Topology (Quad/Tri), Faces, Vertices** - the face count to log.
- Viewer bottom bar: view modes (textured, clay, wireframe, normals, material), 3D print, **Share (never)**,
  **Export**. History button (clock): versions per asset (generation, retopology, rig).

## Generate (Model → Generate model)
- Tabs **HD Model** (H series) and **Smart Mesh** (P series).
- Input mode icons above the drop area: single image, **multiview (2nd icon)**, image set, text.
- Multiview slots: **Front** (large), **Left**, **Right**, **Back**. Each slot has a hidden `<input type=file>`:
  `find` "file input in Front/Left/Right/Back slot" after switching to multiview, then `file_upload` one file
  per call from the session scratchpad (session-runbook.md §Upload).
- HD Model settings (General settings → Geometry and texture; saved for the next run): ultra mesh quality,
  texture on/off, texture quality 2K/4K/8K (8K trial), remove lighting (delight), PBR, **Topology quad/tri**,
  **Polygon count slider 500-50,000**.
- Subscriber block: generate by parts (trial), 8K texture (trial), **Privacy: Public / Private / Share-only →
  always Private** (the Smart Mesh tab defaulted to Share-only once: set it every time).
- AI model dropdown: H3.1 max quality (default), H3.0 balance, H2.5 legacy.
- **Create** button shows the price; one click starts a paid job. Generation takes minutes; never click again
  while it runs. Result may offer a free retry (×3) in the bottom bar.
- Smart Mesh tab: topology quad/tri, polygon count 500-25,000 (+ same count for all), number of generations
  1/2/4, model P2.0 or P1.0 fast; no texture options (Texture tool afterwards).

## Retopology (Remesh, needs an opened asset)
- Panel: Topology quad/tri, **Smart Mesh (P1.0) toggle**, polygon count 500-10,000; button **Retopology** (paid).
- Result = new History version; textures re-baked onto it (BaseColor, Normal bake, metallic, roughness).
- Example: H3.1 generation → retopology, smart mesh on, read as 5,520 faces / 5,080 verts = 4,637 quads + 883 tris.

## Texture, segmentation, Smart UV
- Texture generator: image / multiview / text reference, remove lighting, resolution 4K (8K trial); Create
  texture (paid). PBR sub-tool: Create PBR (paid). Edit and Upscale not mapped.
- Segment (`.../workspace/segmentation/<uuid>`): Custom (text prompt describing the split) / Auto; second item
  part completion. Start segmentation ≈ 40 (digits partly hidden: verify before the click).
- Smart UV: fill-ratio option and a warning box; price not captured (verify). Blender roles own UV by default.

## Rig and animation (dispatch only)
- 3D Rig: rig type Humanoid / Other, skeleton preset (e.g. Mixamo), **Auto-rig** (paid).
- Animation needs the rigged version current; cards saying "rig first" → History → Restore the rig version (free).
- Tabs Presets (~100; search matched only UI-language terms; categories basic, interactive, scripted, emotions,
  combat) and AI animation (your generated clips, reusable like presets).
- Preset click = free retarget. Text animation: prompt box + duration 1-10 s (number field + slider) + Create
  (paid, **no confirm dialog**). Multi-stage motion exists (price not read).
- Export with animations: animation count → choose animations (multi-select), then "animation in place"
  toggle; a paused timeline adds "export current frame". Free, ~60 s.
- Previews: the timeline is an `input[type=range]` in seconds; scrub it and capture viewer frames for GIFs
  (canvas `captureStream` records empty video).

## Export and history
- Export dialog: file name, format USD / **FBX** / OBJ / STL / GLB / 3MF, FBX preset **Blender** / Mixamo /
  3dsmax, texture 512 / 1k / 2k / 4k; buttons "Send to" (DCC bridge, not used) and **Export** (crown icon =
  subscriber feature; free, confirm by balance).
- Conversion runs ~90-150 s with a Cancel button, then Chrome saves `tripo_convert_<uuid>.zip` to Downloads.
- **Export on a History preview does nothing.** To export an older version (the dense source): History → that
  version → **Restore** (free; the newer version stays in History) → Export. Restore the low version again if
  more work follows.

## Safe clicking near paid buttons
- Paid buttons have no confirm dialog and panels scroll: never triple-click to select a field and never click by
  remembered coordinates near Create/Retopology.
- Set numbers by element ref (`form_input`) or a short JS setter, re-read the value, then single-click the paid
  button by element ref and read the balance right after; an unexpected job → log it and stop.

## Sources
- Tripo Studio entry point: https://studio.tripo3d.ai (verify URL; reached via https://www.tripo3d.ai)
- Tripo blog, Studio topology/polycount/export options: https://www.tripo3d.ai/blog/ai-retopology-uv-cleanup
- Tripo guide, AI retopology workflow: https://www.tripo3d.ai/tutorials/master-ai-retopology-workflow-guide
- Scenario, Tripo family guide (quad → FBX, triangle → GLB): https://help.scenario.com/articles/4692888910-tripo-family-the-complete-guide
- On-screen mapping of the studio UI and paid flows, 2026-11-17 (pack field notes, Pro account)
