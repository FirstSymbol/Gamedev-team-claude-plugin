# Learning sources: game UX, UI, accessibility (free)
Checked 2026-11. "Free" = readable/viewable without payment at check time; GDC Vault items
carry the vault's "free content" tag (most vault talks are paywalled; re-check before linking).
Level: B beginner, I intermediate, A advanced. Prefer text/slides over video when both exist.

## Game UX foundations
- **Hodent, "The Gamer's Brain, Part 2: UX of Onboarding and Player Engagement"** (GDC 2016) - slides + notes on blog; free; B-I.
  https://celiahodent.com/gamers-brain-ux-onboarding/
  Take: learning by doing in context, ~3 new items at a time, memory deficits and fixes,
  signifiers/affordances, motivation; distilled in cognition-and-onboarding.md.
- **Hodent, "The Gamer's Brain: How Neuroscience and UX Can Impact Design"** (GDC 2015) - slides + notes; free; B.
  https://celiahodent.com/video-game-ux-psychology/
  Take: perception, attention, memory limits as design constraints; usability vs engage-ability.
- **Hodent, "Understanding the Success of Fortnite: A UX & Psychology Perspective"** - article; free; I.
  https://celiahodent.com/understanding-the-success-of-fortnite-ux/
  Take: her game UX framework (usability + engage-ability pillars) applied to a live game.
- **Brown, "Bridging the Gap Between UX Principles and Game Design"** (Epic, GDC 2018) - video; I.
  https://gdcvault.com/play/1025073/Bridging-the-Gap-Between-UX
  Take: where UX and game design overlap; using UX checks without killing intended challenge.

## Accessibility
- **Game Accessibility Guidelines** - guideline site, Basic/Intermediate/Advanced; free (licence not stated); B-I.
  https://gameaccessibilityguidelines.com/
  Take: tiered checklist; e.g. default text ≥ 28 px at 1080p as a floor, not a target.
- **Xbox Accessibility Guidelines (XAG)** (Microsoft Learn) - guidelines; free; I.
  https://learn.microsoft.com/en-us/gaming/accessibility/guidelines
  Take: measurable rules - text size (101), contrast incl. 7:1 high-contrast mode (102),
  subtitles (104), UI navigation (112); distilled in accessibility.md.
- **AbleGamers, Accessible Player Experiences (APX)** - 22 design patterns; free to read
  (trademarked; card deck and training paid); I.
  https://accessible.games/accessible-player-experiences/
  Take: Access + Challenge pattern names as brainstorming lenses for barriers, not disabilities.
- **Hamilton, "How to do subtitles well"** (Game Developer, 2015) - article; free; B.
  https://www.gamedeveloper.com/audio/how-to-do-subtitles-well-basics-and-good-practices
  Take: size, line length, background box, speaker ID, presets for subtitle settings specs.
- **Can I Play That?** - accessibility reviews and reference guides; free to read (donation-funded); B-I.
  https://caniplaythat.com/
  Take: how disabled players judge shipped games; use reviews as comparables in audits.
- **WCAG 2.2** (W3C Recommendation) - standard; free (W3C licence); I-A.
  https://www.w3.org/TR/WCAG22/
  Take: web admin baseline (AA); target size, focus, contrast success criteria.
- **WebAIM Contrast Checker** - tool; free web tool; B.
  https://webaim.org/resources/contrastchecker/
  Take: AA 4.5:1 / AAA 7:1 text, 3:1 large text and UI parts; quick token checks.

## Usability and interaction (general)
- **NN/g, "10 Usability Heuristics"** (rev. 2024) - article; free; B.
  https://www.nngroup.com/articles/ten-usability-heuristics/
  Take: heuristic review frame and severity scale (ux-process.md).
- **NN/g, "Response Times: The 3 Important Limits"** - article; free; B.
  https://www.nngroup.com/articles/response-times-3-important-limits/
  Take: 0.1 s instant / 1 s flow / 10 s attention thresholds for feedback specs.
- **NN/g, "Progressive Disclosure"** (Nielsen 2006) - article; free; B-I.
  https://www.nngroup.com/articles/progressive-disclosure/
  Take: few core options first; ≤ 2 disclosure levels; obvious, well-labelled path to more.
- **NN/g, "Why You Only Need to Test with 5 Users"** (2000) - article; free; B.
  https://www.nngroup.com/articles/why-you-only-need-to-test-with-5-users/
  Take: many small test rounds beat one large one.
- **Laws of UX** (Yablonski) - reference cards; free to read; B.
  https://lawsofux.com/
  Take: Hick, Fitts, Miller/chunking, Jakob, Doherty (< 400 ms), peak-end, Von Restorff.
- **Hoober, "How Do Users Really Hold Mobile Devices?"** (UXmatters 2013) - article; free; B.
  https://www.uxmatters.com/mt/archives/2013/02/how-do-users-really-hold-mobile-devices.php
  Take: grip data behind thumb-zone placement.

## Platform guidelines
- **Apple HIG, Accessibility** - guidelines; free; B-I.
  https://developer.apple.com/design/human-interface-guidelines/accessibility
  Take: 44×44 pt targets, Dynamic Type, Reduce Motion (verify: page is script-rendered and
  not fetchable; 44 pt confirmed only via secondary sources, 2026-11).
- **Android, "Make apps more accessible"** - docs; free (documentation incl. code: Apache 2.0;
  other site content CC BY 2.5 - developer.android.com/license, checked 2026-11); B.
  https://developer.android.com/guide/topics/ui/accessibility/apps
  Take: 48×48 dp targets; 4.5:1 for text < 18 sp (or < 14 sp bold), else 3:1; content descriptions.

## Reference libraries and engine docs
- **Game UI Database** (Edd Coates) - screenshot/video library, filters by screen type, HUD
  element, controls; free to browse (v2.0, 2024: 55,000+ screenshots, 1,700 videos, 1,341
  games per Game Developer; no paid tier found 2026-11); B-A.
  https://www.gameuidatabase.com/
  Take: comparables for each screen archetype before wireframing; screenshots are publishers' IP.
- **Unity, "User interface design and implementation in Unity"** - e-book, 130+ pages; free
  ("Read now" link, no form, checked 2026-11); I.
  https://unity.com/resources/user-interface-design-and-implementation-in-unity
  Take: uGUI vs UI Toolkit workflows, styling with USS, fonts, Dragon Crashers sample.
- **Unity Manual, UI Toolkit** (6000.x) - docs; free; I.
  https://docs.unity.com/en-us/engine/current/manual/uitoolkits/uielements
  Take: UXML/USS/UI Builder, events, data binding, runtime UI - for implementation notes.

## Sources
- https://celiahodent.com/gamers-brain-ux-onboarding/
- https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/102
- https://accessible.games/accessible-player-experiences/
- https://www.nngroup.com/articles/progressive-disclosure/
- https://gameaccessibilityguidelines.com/use-an-easily-readable-default-font-size/
- https://developer.android.com/guide/topics/ui/accessibility/apps
- https://unity.com/resources/user-interface-design-and-implementation-in-unity
- https://developer.android.com/license
- https://gamedeveloper.com/design/game-ui-database-relaunches-with-new-features-video-support-and-over-55-000-screenshots
