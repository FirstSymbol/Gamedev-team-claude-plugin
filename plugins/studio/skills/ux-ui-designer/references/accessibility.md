# Accessibility (games + web admin)

## Which standard applies
| Product | Baseline | Notes |
|---|---|---|
| Unity game, any platform | Game Accessibility Guidelines (GAG) Basic, then Intermediate | design guidance, not law |
| Xbox / PC Game Pass / Windows | Xbox Accessibility Guidelines (XAG) v3.2 (2023) | best practice; not cert requirements |
| Web admin / back-office / player web portal | WCAG 2.2 AA | legal baseline in many jurisdictions |
| Text/voice chat in games (US) | CVAA advanced communications (since 2019) | route to compliance-advisor |
| EU consumer e-commerce flows | European Accessibility Act (EAA) | see EAA note below |
Rule: never claim "compliant/certified"; write "designed against <guideline> <level>, gaps: …".

## GAG tiers (gameaccessibilityguidelines.com)
- **Basic** (easy, wide reach - do all): remappable controls; simple controls or alternative;
  UI reachable with gameplay input; adjustable sensitivity; haptics toggle; large well-spaced
  touch controls; game speed option; no flicker/repetitive patterns; self-paced text prompts;
  interactive tutorials; clear language; start game without menu chains; readable default font;
  high contrast text/UI; no info by color alone; subtitles for important speech, clear and
  readable; no info by sound alone; separate volume for SFX/speech/music; speech input never
  required; wide difficulty choice; settings saved; a11y features described in-game and on
  store page; solicit a11y feedback.
- **Intermediate** (more effort): e.g. subtitle customization (size, background), captions for
  key sounds, colorblind-friendly cues, hold-to-toggle options, adjustable timing, practice modes.
- **Advanced** (complex/niche; site list checked 2026-11): screen-reader support incl. menus
  and installers; pre-recorded voiceover for all text; audio description track; signing;
  simple controls compatible with switch/eye tracking; 0.5 s post-acceptance delay between
  inputs; no essential precise timing; landscape + portrait; hide non-interactive elements;
  replayable narrative/instructions; no sudden unexpected movement; blood/gore toggle;
  sonar-style audio map / voiced GPS; subtitle words-per-minute for the age group;
  settings profiles; playtesters covering every relevant impairment category.
- Categories: motor, cognitive, vision, hearing, speech, general.

## XAG numbers to design against (docs.xbox.com; learn.microsoft.com copies archived, as of 2026-12)
| XAG | Topic | Concrete requirement |
|---|---|---|
| 101 | Text display | min body height (descender→ascender): console 26 px @1080p (52 @4K); PC/VR 18 px @1080p (36 @4K); mobile 18 px @100 DPI, 72 px @400 DPI |
| 101 | Text scaling | up to 200% of minimum without loss; scroll in one direction only; glyph text also ≥ min |
| 101 | Spacing | ≤ 80 chars/line (40 CJK); line spacing ≥ 1.5; paragraph ≥ 2x line; letter ≥ 0.12x; word ≥ 0.16x font size; sentence case option; ≥ 1 sans-serif font |
| 102 | Contrast | standard text/elements ≥ 4.5:1; large ≥ 3:1 (large = console 52 px @1080p, PC/VR 36 px @1080p, mobile 36 px @100 DPI); inactive-element text ≥ 3:1; input/placeholder 4.5:1; high-contrast mode ≥ 7:1 for all UI; measure against the lowest-contrast area of a non-solid background; no text inside images (logos exempt); read platform high-contrast setting at launch (page dated 2026-11) |
| 104 | Subtitles/captions | speaker name on change; on by default or set before first audio; ≤ 40 chars/line, ≤ 2 lines; mixed case; background 0-100% opacity configurable; size ≥ XAG 101 min, scalable 200%; preview in settings |
| 112 | UI navigation | a11y settings reachable at first launch; full digital (d-pad/keyboard) navigation; consistent prompts (A select, B back); linear menus wrap; focus order follows visual layout; always a way back |
Full XAG list (docs.xbox.com, checked 2026-11): 103 Additional cues, 105 Audio
accessibility, 106 Screen narration, 107 Input, 108 Difficulty options, 109 Object clarity,
110 Haptic feedback, 111 Audio description, 113 UI focus handling, 114 UI context, 115 Error
messages, 116 Time limits, 117 Visual distractions and motion, 118 Photosensitivity, 119 Chat
(STT/TTS), 120 Communication experiences, 121 Accessible feature documentation, 122
Accessible customer support, 123 Mental health best practices.

## Vision
- Contrast: text ≥ 4.5:1, large text (≥ 18 pt or 14 pt bold) ≥ 3:1, UI components and
  meaningful graphics ≥ 3:1 (WCAG 1.4.3/1.4.11). Game text over 3D scenes: outline/shadow or
  plate behind text; test on brightest and darkest scene.
- Text size floor = max(XAG 101, GAG): console/TV ≥ 28 px body height at 1080p (GAG cites Amazon's
  10-foot 28 px as a minimum, not a target; XAG 101 says 26 px), desk-distance PC ≥ 18 px at 1080p
  (XAG; GAG's 28 px is TV guidance), mobile ≥ 18 px at 100 DPI (XAG); prefer adjustable size (as of 2026-12).
- Desk-distance PC: size HUD text to PC norms, not 10-foot TV minimums (oversized HUD crowds the
  view), and ship a UI-scale setting (≥ 200 % text) for players who need more (G-137).
- Scrims: before replacing a text plate with a gradient scrim, measure the dimmest text over pure
  white at the scrim's hold alpha; 4.5:1 typically needs about 85 % opacity (G-138).
- In-world text (terminals, signs): measure contrast on a player-camera capture (≥ 4.5:1); dark
  emissive screens behind light text; no fill light on the text surface (G-199).
- Color vision deficiency: ~8% of men, ~0.5% of women (Northern European ancestry). Deuter-
  anomaly most common. Always pair color with shape/icon/pattern/text.
- Colorblind-safe categorical palette (Okabe-Ito): `#E69F00 #56B4E9 #009E73 #F0E442 #0072B2
  #D55E00 #CC79A7 #000000`. Avoid red/green-only win/lose or rarity tiers; rarity = color + gem
  shape + label.
- Colorblind "filters" (full-screen daltonization) are a weak substitute; prefer selectable cue
  colors for key gameplay signals (enemy outline, team color).
- New accent hues: before showing mocks, check dE00 (normal and CVD-simulated) against reserved and
  status tokens and their CVD alternates; shader overlays rendered by the spec formula and checked
  against its own AC (G-295). Numbers from a tool run (measured-by), never by eye.
- Simulate: no CVD mode found in the URP/HDRP Rendering Debugger docs (2026-11); the legacy
  Post Processing v2 debug overlay has a color-blindness simulation. Otherwise Color Oracle,
  Chrome DevTools "Emulate vision deficiencies", or Figma plugins on screenshots.

## Hearing
- Subtitles for all speech, captions for gameplay-relevant sounds with direction (`< footsteps`).
- Subtitle spec numbers (Hamilton 2015; Netflix TTSG): ≤ ~38-42 chars/line, 2 lines (3
  exceptional), reading speed ≤ 20 chars/s adults / 17 children, ~0.25 s gap between
  subtitles; HD broadcast size reference 46 px @1080p (Channel 4) vs XAG 104 minimum; black
  stroke at minimum (shadow alone fails), default box ~50% opacity; bottom centre, new lines
  at the bottom; speaker colour/name (avoid mid-red); presets for size/box/edge.
- Separate volume sliders: master, music, SFX, voice, UI (+ mono audio toggle).
- Slots/casino: win tiers must be visible without sound (big-win banner, not only fanfare).

## Motor
- Full remapping (keyboard, gamepad), including UI confirm/back; hold ↔ toggle option;
  adjustable QTE/timing or skip; no simultaneous multi-button chords required.
- Unity Input System supports runtime rebinding (`PerformInteractiveRebinding`) and saving
  overrides as JSON (`SaveBindingOverridesAsJson`). See studio:stack-unity input-and-ui.
- Touch: targets ≥ 44 pt / 48 dp; no precision drag-only actions; avoid long-press as sole path.

## Cognitive
- Plain language; consistent terms; one new concept at a time; objective reminder on demand;
  pause anywhere in single-player; replayable tutorials; text at own pace (no auto-advance only).
- Timers: let players extend/disable non-core timers; real-money/social casino: show session
  time and spend on request (responsible-gaming tools; see studio:domain-igaming).

## Motion and photosensitivity
- No content flashing > 3 times/s (WCAG 2.3.1, A; XAG 118). For console/broadcast-heavy
  titles run a Harding FPA or PEAT test on trailers/cutscenes; ask the publisher/platform
  holder whether a report is required (it varies by publisher).
- Provide "reduce motion": disable screen shake, camera bob, parallax, zoom bursts, flashing
  win effects; shorten transitions. Respect OS setting where available: iOS
  `UIAccessibility.isReduceMotionEnabled`, Android "Remove animations", web
  `@media (prefers-reduced-motion: reduce)`.
- Auto-moving content > 5 s needs pause/stop/hide (WCAG 2.2.2) - e.g. admin dashboard tickers.
- Camera: FOV slider (take the default from genre comparables), motion-blur toggle.

## Screen readers / narration
- Unity: Accessibility module screen-reader API (`AccessibilityHierarchy`, `AccessibilityNode`,
  `AssistiveSupport`) for iOS VoiceOver / Android TalkBack since 2023.2; Windows Narrator
  (Win10 21H1+) and macOS VoiceOver (11+) since Unity 6.3. Screen-reader focus on an
  `AccessibilityNode` does not move keyboard focus - sync both. Otherwise: TTS plugin.
- Spec narration labels per component (role, name, value, hint) in the screen spec.

## WCAG 2.2 AA checklist for web admin panels
- [ ] All function by keyboard (2.1.1); no keyboard trap (2.1.2); visible focus (2.4.7).
- [ ] Focus not hidden by sticky headers/toasts (2.4.11 AA, new in 2.2).
- [ ] Targets ≥ 24×24 CSS px or spaced (2.5.8 AA, new); drag actions have click alternative (2.5.7 AA, new).
- [ ] Contrast 4.5:1 text, 3:1 large text and UI parts (1.4.3, 1.4.11); reflow at 320 CSS px (1.4.10).
- [ ] Text resize 200% without loss (1.4.4); text spacing override safe (1.4.12).
- [ ] Form labels + instructions (3.3.2); errors identified in text with suggestion (3.3.1, 3.3.3).
- [ ] Don't re-ask entered data in same process (3.3.7 A, new); login without cognitive test,
      allow paste/password managers (3.3.8 AA, new); help in consistent place (3.2.6 A, new).
- [ ] Data tables with `<th scope>`; status messages via `aria-live` (4.1.3); name/role/value (4.1.2).
- [ ] Session timeouts warn and allow extension (2.2.1).
- 4.1.1 Parsing was removed in 2.2. Test: axe DevTools/Lighthouse (Deque 2021, vendor study:
  axe-core found ~57% of issues by volume, but only 16 of 50 WCAG 2.1 AA criteria are
  automatable) + manual keyboard + screen-reader pass (NVDA/VoiceOver).

## European Accessibility Act (EAA) note
- Directive (EU) 2019/882 applies since 2025-06-28. Video games are not a listed product, but
  in-scope services can touch games: e-commerce (buying in apps/web stores), consumer
  banking/payments, electronic communications (chat). Interpretation for in-game purchases is
  contested → compliance-advisor (needs human legal review).
- Microenterprises providing services (< 10 staff and ≤ EUR 2M turnover/balance) are exempt;
  document the assessment.
- Practical target for web/admin/store checkout: EN 301 549. v4.1.1 (published 2026-09-02)
  is based on WCAG 2.2 A/AA; v3.2.1 (WCAG 2.1) stays the OJEU-cited version until v4.1.1 is
  cited (status 2026-11). Designing to WCAG 2.2 AA covers both.

## Accessibility pass (per screen, step 8 of the playbook)
- [ ] Contrast (XAG 102) on the worst background; info never by color alone.
- [ ] Text size ≥ max(XAG 101, GAG) minimum and scaling to 200%; subtitles per XAG 104.
- [ ] Contrast measured on the worst capture (tool output, `measured-by`); token-pair ratios computed
      from hex values are labelled `computed from tokens`.
- [ ] Targets ≥ platform minimum (game-ui-patterns.md touch table); no gesture-only actions.
- [ ] Remapping, hold/toggle, adjustable timing; full digital navigation (XAG 112).
- [ ] Focus visible, default focus and order defined; narration labels (role, name, value).
- [ ] Reduced-motion and flash checks; captions for gameplay-relevant sounds.
- [ ] Gaps recorded as risks with the guideline ID.

## Barrier brainstorm: AbleGamers APX lenses
- Use the 22 Accessible Player Experiences pattern names as review prompts per screen/mechanic.
- Access (input and information): Second Channel, Flexible Text Entry, Clear Text, Leave It
  There, Same Controls But Different, Improved Precision, Do More With Less, Flexible
  Displays, Personal Interface, Flexible Controllers, Distinguish This From That, Clear Channels.
- Challenge (keep challenge, add flexibility): Moderation In All Things, House Rules, Bypass,
  Undo Redo, Helping Hand, Training Ground, Play Alongside, Slow It Down, Total Recall,
  Save Early Save Often. Difficulty/assist rules → game-designer.

## Accessibility settings menu (spec checklist)
- First-launch prompt (or defaults meeting guidelines); reachable from title and pause.
- Sections: Text (size, background, font), Subtitles/captions, Color (cue colors, contrast),
  Audio (mixer, mono, visual cues), Controls (remap, toggle/hold, sensitivity, aim assist),
  Motion (shake, blur, flashes, FOV), Difficulty/assist, Narration.
- Live preview for subtitle/text changes; all settings persisted and cloud-synced if accounts.

## Sources
- Game Accessibility Guidelines (incl. Advanced list) https://gameaccessibilityguidelines.com/ ; https://gameaccessibilityguidelines.com/advanced/
- Xbox Accessibility Guidelines (moved to docs.xbox.com; learn.microsoft.com pages archived, as of 2026-12): XAG 101 https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-101-text-display ; 102 https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-102-contrast ; 104 https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-104-subtitles-captions ; 112 https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-112-ui-navigation
- GAG, "Use an easily readable default font size" (28 px at 1080p minimum) https://gameaccessibilityguidelines.com/use-an-easily-readable-default-font-size/
- Pack lessons G-137, G-138, G-199, G-295 (`lessons/ux-ui-designer.md`)
- AbleGamers, Accessible Player Experiences https://accessible.games/accessible-player-experiences/
- Hamilton, "How to do subtitles well" (2015) https://www.gamedeveloper.com/audio/how-to-do-subtitles-well-basics-and-good-practices
- WCAG 2.2 (W3C Recommendation) https://www.w3.org/TR/WCAG22/ (2.3.1 three flashes)
- Unity 6.3 manual, Accessibility (desktop screen readers) https://docs.unity3d.com/Manual/accessibility.html ; Post Processing v2 OverlaySettings (color blindness) https://docs.unity3d.com/Packages/com.unity.postprocessing@3.5/api/UnityEngine.Rendering.PostProcessing.PostProcessDebugLayer.OverlaySettings.html
- Deque, "Automated testing study identifies 57 percent of digital accessibility issues" (2021) https://www.deque.com/blog/automated-testing-study-identifies-57-percent-of-digital-accessibility-issues
- Deque, "EN 301 549 v4.1.1 is final" (2026) https://www.deque.com/blog/en-301-549-v4-1-1-is-final-what-changed-what-it-means-and-what-you-should-do/ ; NDA Ireland https://nda.ie/news/en301549-published
- IGDA GA-SIG, "Demystifying EAA & GPSR" https://igda-gasig.org/what-and-why/demystifying-eaa-gpsr/ ; Taylor Wessing (2025-03) https://www.taylorwessing.com/en/insights-and-events/insights/2025/03/accessibility-in-the-gaming-industry
- M. Okabe & K. Ito, "Color Universal Design (CUD)" (2002, rev. 2008)
