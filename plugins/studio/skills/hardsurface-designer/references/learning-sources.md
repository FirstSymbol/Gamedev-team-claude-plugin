# Free learning sources for hard-surface, weapon and viewmodel design (checked 2026-11-14)
Read when: a spec needs depth you lack (industrial design, controls, first-person animation, PBR),
you train a reviewer, or a decision needs a citable free source. Each entry: type | free status /
licence | level; then what to take. Distilled rules live in the topical references already.
Video talks: transcripts are rarely fetchable; take the listed points, watch for the rest.

## First-person animation and feel (free talks and docs)
- **Giving Purpose to First-Person Animation** (R. Duffin, EA/Danger Close, GDC 2013) - talk |
  GDC Vault free content | mid. https://gdcvault.com/play/1017633/Animation-Bootcamp-Giving-Purpose-to
  Take: hands, body and weapon needs in first person; "more than a camera on a stick" without hurting
  responsiveness or causing motion sickness.
- **The Art of First Person Animation for Destiny** (D. Helsby, Bungie, GDC 2015) - talk | Vault free |
  mid-adv. https://gdcvault.com/play/1022297/The-Art-of-First-Person
  Take: arms, weapon and camera are the most persistent motions in an FPS; polish vs gameplay limits.
- **The First Person Animation of Overwatch** (M. Boehm, Blizzard, GDC 2017) - talk | Vault free +
  YouTube | mid. https://www.youtube.com/watch?v=7t0hLZd_8Z4
  Take: "how would this character do it?" within a fixed frame budget (a revolver reload in 45 frames).
- **Halo 2 first-person animations** (Microsoft Learn, MCC modding docs, 2022) - official doc | free |
  beginner-mid. https://learn.microsoft.com/en-us/halo-master-chief-collection/h2/art/animation/animationsfpanims
  Take: the full FP clip set (ready, put-away, idle + variant, posing, moving, overlays, reload full/
  empty, melee chain); start with a static idle pose on screen before any clip.
- **Making a gun come to life** (A. Chmielarz, The Astronauts, 2019) - dev blog | free | mid.
  https://www.theastronauts.com/2019/03/making-gun-come-to-life/
  Take: layer list of one shot: hand animation, weapon motion, kick, camera recoil, muzzle flash and
  smoke, impact decal and smoke; horizontal recoil resets faster than vertical.
- **Tools of Destruction: creating the perfect shooter firearm** (M. Sabbagh, Game Developer, 2015) -
  article | free | beginner. https://gamedeveloper.com/design/tools-of-destruction-creating-the-perfect-shooter-firearm
  Take: size, build and visible components signal power before the first shot; sound sells it.

## Weapon visual design and production (80.lv and blogs, free)
- **Visual weapon design tutorial** (A. Senechal, 80.lv 2018) - interview | free | beginner-mid.
  https://80.lv/articles/visual-weapon-design-tutorial/
  Take: answer the viewer's questions with form; mixed hard/soft edges per material; no detail early.
- **Working on visual weapon design** (80.lv) - interview | free | mid.
  https://80.lv/articles/003qxl-working-on-visual-weapon-design
  Take: form hierarchy, rest areas, detail flow along main axes (in design-language.md).
- **Thoughts on weapons for games** (80.lv 2019) - interview | free | mid.
  https://80.lv/articles/thoughts-on-weapons-for-games
  Take: wear follows hands, moving parts face the player, readable iron sights.
- **Designing guns for games: tips and tricks** (80.lv 2018) - interview | free | beginner.
  https://80.lv/articles/designing-guns-for-games-tips-and-tricks/
  Take: believable proportions from research; function before style.
- **Weapon production: building, texturing, lighting** (343 artist, 80.lv 2019) and **Production of
  3D weapons for video games** (Treyarch artist, 80.lv 2017) - interviews | free | mid-adv.
  https://80.lv/articles/001agt-weapon-production-building-texturing-lighting/
  Take: FP tris targets (20k aim, 30k ceiling), FP vs world model split (in budgets-lod.md).
- **How to model your first hard-surface weapon: common mistakes** (M. Llano, CGMA blog, ~2021) -
  article | free | beginner. https://cgmasteracademy.com/blog/how-to-model-your-first-hard-surface-weapon-from-common-mistakes-to-technical-triumphs.html
  Take: 16 beginner mistakes with fixes: references from all angles, blockout from every view, delete
  unseen parts, bake moving parts apart, test in engine early.
- **Polycount forum, hard-surface and weapon threads** - forum | free | mid-adv.
  https://polycount.com/discussions/tagged/hard-surface (verify: bots get 403; open in a browser)
  Take: block out major forms, fix topology flow at low density, then support loops; bevel-generated
  loops over hand-placed ones.

## Industrial design, ergonomics, controls (free, mostly public domain)
- **Ten principles for good design** (D. Rams, Vitsoe) - web page | free | beginner.
  https://www.vitsoe.com/us/about/good-design
  Take: useful, understandable, honest (no faked capability), thorough (nothing arbitrary): the
  same test as "every visible part has a job".
- **Product Design and Development, 15.783J** (MIT OCW, 2006) - course notes | CC BY-NC-SA 4.0 | mid.
  https://ocw.mit.edu/courses/15-783j-product-design-and-development-spring-2006/pages/lecture-notes/
  Take: industrial design, concept generation and selection, prototyping, design for manufacturing.
- **Human Factors for Flight Deck Displays and Controls, ch. 6.4** (FAA, 2013 chg 1) - guidance |
  US government, free | mid. https://hfcc.dot.gov/publications/docs/GeneralGuidance/zz_FAA_GeneralGuidanceDoc_Chapter_06_Section_04.html
  Take: button, toggle and knob sizes, travel, force and spacing (table in design-language.md).
- **Human Integration Design Handbook, Rev. 1** (NASA/SP-2010-3407/REV1) - handbook | US government,
  free | adv. https://www.nasa.gov/human-integration-design-handbook/
  Take: anthropometry, reach and strength data for hands and gloves (verify: chapter numbers in PDF).
- **Hand tool ergonomics: tool design** (CCOHS, rev. 2023) - fact sheet | free | beginner.
  https://ccohs.ca/oshanswers/ergonomics/handtools/tooldesign.html
  Take: grip diameters, handle lengths, one-hand weights (in design-language.md).

## Materials and rendering (free)
- **The PBR Guide, parts 1-2** (Adobe Substance) - guide + free PDF | free | beginner-mid.
  https://www.adobe.com/learn/substance-3d-designer/web/the-pbr-guide-part-1
  Take: metal vs dielectric, F0 2-5 % dielectric, painted/rusted metal is dielectric, sRGB vs linear maps.
- **Physically Based** (A. Palmqvist) - value database + API | data CC0 1.0 | all.
  https://physicallybased.info/
  Take: measured base colour/IOR per real material as a start value before artistic tuning.
- **First Person Rendering** (Epic, UE docs) and **Render Objects renderer feature** (Unity URP docs) -
  docs | free | mid. https://dev.epicgames.com/documentation/en-us/unreal-engine/first-person-rendering
  Take: separate FP FOV and scale, shadow proxies (in fps-viewmodel.md).

## Mechanisms (free encyclopedia)
- **Action (firearms), Open bolt, Revolver, Bolt action** (Wikipedia) - encyclopedia | CC BY-SA |
  beginner. https://en.wikipedia.org/wiki/Action_(firearms)
  Take: mechanism classes and operating cycles (in weapon-taxonomy.md).

## Video channels (no transcript; watch selectively)
- GDC YouTube channel (free): "Animation Bootcamp" first-person talks above; slides on gdcvault.com.
- FZD School / Feng Zhu Design Cinema (YouTube, free): form-follows-function episodes for props and
  vehicles (verify: no weapon-specific episode confirmed).

## Sources
- https://gdcvault.com/play/1017633/Animation-Bootcamp-Giving-Purpose-to
- https://gdcvault.com/play/1022297/The-Art-of-First-Person
- https://www.gdcvault.com/play/1024319/
- https://learn.microsoft.com/en-us/halo-master-chief-collection/h2/art/animation/animationsfpanims
- https://www.theastronauts.com/2019/03/making-gun-come-to-life/
- https://hfcc.dot.gov/publications/docs/GeneralGuidance/zz_FAA_GeneralGuidanceDoc_Chapter_06_Section_04.html
- https://github.com/AntonPalmqvist/physically-based-api (CC0 1.0 statement)
- https://ocw.mit.edu/courses/15-783j-product-design-and-development-spring-2006/pages/lecture-notes/
