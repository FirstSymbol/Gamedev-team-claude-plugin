# Fictional-design gate, spec self-review, model check method, common defects, worked example
Read when: freezing an Asset spec, checking a delivered model/part rig, or when a design resembles a
real product, brand or vehicle.

## Fictional-design gate (not legal advice; doubt → compliance-advisor, "needs human legal review")
| Case (year) | What happened | Lesson for the spec |
|---|---|---|
| EA vs Textron/Bell, Battlefield 3 helicopters (2012-2013) | EA sued first claiming expressive use; Textron counter-sued; settled, terms undisclosed | even a defensible depiction costs a lawsuit |
| EA drops gun-maker licences (2013) | EA kept depicting branded guns without licences, claiming expression | publishers differ on risk appetite; ask, do not assume |
| AM General v. Activision, Humvees in Call of Duty (S.D.N.Y., 2020) | summary judgment for Activision under the Rogers test: artistically relevant, not explicitly misleading | US-only test, one district; not a licence |
| Jack Daniel's v. VIP Products (US Supreme Court, 2023) | Rogers does not apply when a mark is used as a source identifier | names, logos on store art, merch and titles get ordinary trademark analysis |
- Default for this role: fictional equipment. No real brand names, logos, model designations, proof
  or factory marks, serial formats or slogans; no trace-over of one real product's silhouette.
- Method: list 3-6 references by mechanism class (never one product); per reference, list the
  features that identify it (silhouette breaks, receiver profile, signature cut-outs, grip shape,
  markings). Change those, keep only generic mechanism logic (grip + trigger + mag well positions).
- Blind read: show the silhouette and a hip capture to 3 people who know the genre; anyone naming a
  real product → redesign that feature or escalate to compliance-advisor before modeling.
- Names: fictional, not resembling a real model code; the trademark search and naming sign-off belong
  to compliance-advisor; store/marketing use of an item name or look is a separate review
  (marketing-manager + compliance-advisor).
- Vehicles, aircraft, insignia, real organisations' equipment: same gate; real military insignia may
  be restricted by national law (verify per market with compliance-advisor).

## Spec self-review before freeze
1. Stats copied with source; every derived number shows the formula (frames, px, degrees).
2. Units on every number; part sizes sum to overall size; mass and balance point stated.
3. Operating cycle covers every verb; every moving part has pivot, axis, range and a clip.
4. Sockets complete (incl. attachment overrides); origins and axis convention stated.
5. Viewmodel: FOVs, hip offset, ADS geometry checked in degrees (fps-viewmodel), aspect checks;
   FP clip set covers the baseline (mechanics-parts); controls meet the human-factors table.
6. Budgets filled or deviation with signer; seen map decided; LOD plan for world model.
7. Fictional-design gate passed; open questions have owners.
8. Numeric gates (full form of the playbook Quality bar):
   - Real-world class plausible (± 10 % of the class's size); muzzle on the bore axis; grip sockets
     match the FP arms hand poses.
   - Controls: button Ø ≥ 9.5 mm, centres ≥ 19 mm, travel ≥ 2 mm (design-language table) or a named deviation.
   - Hip/ADS frames state FOV and camera offset; ADS aim point within 1 px of screen centre at 1080p;
     receiver top ≥ 8° below it, rear parts ≤ ±4°; no vertex closer than near clip + 0.01 m in any clip frame.
   - Clip durations equal the stats (1.8 s = 54 f @30) or a named deviation; FP set covers Ready,
     Put-away, idle + variant, overlay poses, Fire, reloads; events per clip.
   - Budget table filled or signed deviation; style-guide material limits kept; reserved hues only
     where the style guide names them.

## Model / part-rig check method (as checker)
- Inputs: maker's captures at spec FOVs (1920×1080, crosshair overlay), metrics/validator output
  (dimensions, socket positions, pivots, tris, slots, texture sizes), clip table with frames/events.
  Never the maker's prose claims; request missing evidence instead of assuming.
- Order: scale and units → sockets and pivots → ADS and hip captures → clip table and extreme frames →
  budgets → look notes for art-director. Stop at the first S1 and return early.
- Report `.team/reports/art/<asset>/hs-check-<iter>.md`: verdict PASS/FAIL, numbered defects with
  severity, measured vs expected, evidence path, owner. S1 = blocks build/gameplay (scale, ADS line,
  missing socket, real marking); S2 = rework (pivot, clip length, near clip); S3 = polish.

## Common defects
| # | Defect | Detect by | Owner |
|---|---|---|---|
| 1 | Scale off ×100 or ×0.01 (cm vs m), or non-uniform scale | bounds in metrics vs spec L×H×W | blender-mcp-artist |
| 2 | Pivot off the real axis (wobble on hinge/bolt) | rotate part 90° in capture | blender-mcp-artist |
| 3 | Muzzle socket off the bore axis | socket vs bore line in metrics | blender-mcp-artist |
| 4 | ADS aim point off-centre, or rear parts hide the target/flash | ADS capture: px offset, degrees | animator / technical-artist |
| 5 | Near-clip cut in reload/inspect extremes | frame captures at listed frames | blender-mcp-animator |
| 6 | Clip length ≠ stat; events missing or wrong frame | clip table vs spec | blender-mcp-animator |
| 7 | Floating fingers: grip sockets do not match hand poses | hand-pose capture | animator / creature-designer |
| 8 | Part moves that has no job, or a job with no part | cycle table vs model | hardsurface-designer |
| 9 | World model silhouette differs from FP model | side-by-side capture | blender-mcp-artist |
| 10 | Baked text, real logo, mirrored UV on top surface | texture review, UV capture | blender-mcp-artist |
| 11 | Gameplay-reserved hue on the body | greyscale + hue capture | art-director |
| 12 | Budget overrun without a signer | metrics vs budget table | technical-artist |
| 13 | Bevels/detail on a blockout whose silhouette was never approved | iteration log vs approval | blender-mcp-artist |
| 14 | AO/curvature baked across moving parts (dark ghost when the part moves) | capture at the part's extreme | blender-mcp-artist |
| 15 | Control under human-factors minimum (button Ø, spacing, travel) | metrics vs design-language table | hardsurface-designer |
| 16 | FP set incomplete: no Ready/Put-away, single idle, no overlay poses, idle pose not frozen first | clip list vs mechanics-parts baseline | blender-mcp-animator |

## Worked example (generic, fictional; numbers illustrate the method)
- Item: compact carbine, closed bolt, detachable box mag, bolt hold-open. Stats (game-designer): 600
  rpm, 30 rounds, tactical reload 2.0 s, empty 2.6 s; world FOV 60-90°v slider.
- Frames @30: shot interval 0.1 s = 3 frames → additive kick + procedural recoil, no Fire clip per shot.
  Reload_Tac 60 f (OnMagOut f14, OnMagIn f40 = 0.667, OnReady f60); Reload_Empty 78 f (OnBolt f66).
- Metrics: L 780 mm, sight line 65 mm over bore, origin at GripR; mass 3.2 kg, balance 60 mm ahead of
  the grip. Viewmodel FOV 55°v fixed; hip offset (0.12, -0.14, 0.32) m camera space (example).
- ADS: eye 0.10 m behind the rear aperture; receiver top 45 mm under the sight line at 0.15 m from the
  eye → atan(45/150) = 16.7° ≥ 8°, PASS. Rear sight ears at 0.20 m, half-width 12 mm → 3.4° ≤ 4°, PASS.
- Aspect: hand at NDC 0.62 at 16:9 → 0.83 at 4:3 (wrist cut by edge) → per-aspect offset -0.02 m for
  ≤ 4:3, handed to unity-developer.
- Sockets: Muzzle, Eject, GripR, GripL, Sight, MagWell, Rail_Top_00..11 (pitch 10.01 mm), Light.
- Budget: FP 18k tris, 2 slots, 2048² ×2; world 3k, 1 slot 1024²; within the PC/console proposal.
- Acceptance: A1 bounds 780×210×62 mm ±1 %; A2 Muzzle on bore ≤ 0.5 mm; N1 Reload_Tac = 60 f and events
  at f14/f40/f60; N2 no vertex < near clip + 0.01 m at f20-f45; L1 blind read names no real product.

## Sources
- https://www.engadget.com/2013/08/16/ea-settles-battlefield-3-and-textron-helicopter-lawsuit/ (2013)
- https://www.nbcnews.com/tech/tech-news/video-game-maker-drops-gun-makers-not-their-guns-flna1c9840069 (2013)
- https://www.aipla.org/detail/news/2020/04/08/activision-beats-humvee-trademark-claims-over-call-of-duty (2020)
- https://en.wikipedia.org/wiki/Jack_Daniel%27s_Properties,_Inc._v._VIP_Products_LLC (2023)
- https://80.lv/articles/designing-guns-for-games-tips-and-tricks/ (believable design from research, 2018)
- https://80.lv/articles/visual-weapon-design-tutorial/ (detail too early, 2018)
- https://learn.microsoft.com/en-us/halo-master-chief-collection/h2/art/animation/animationsfpanims (FP clip set)
