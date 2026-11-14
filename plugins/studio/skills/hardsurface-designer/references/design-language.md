# Hard-surface design language: shape, function, detail, wear, materials, ergonomics
Read when: writing the intent/references, shape and materials sections of an Asset spec, judging a
concept or model for believability, or sizing grips and controls.

## Shape language and form hierarchy
- Three levels: primary (whole mass, silhouette), secondary (receiver, handguard, housing, grip),
  tertiary (fasteners, vents, textures, labels). Size contrast between levels; equal-sized parts read
  as noise. Approve the silhouette (thumbnails, blockout) before secondary forms.
- Contrast: mix curved and angular forms at macro and micro scale so front/back and parts read; mix
  hard and soft edges; avoid all-hard or all-soft.
- Detail distribution: dense vs calm areas (often quoted as 70/30); group details, leave rest areas;
  place them in a zig-zag around one or two main axes; echo angles, shapes and spacing across the item.
- Avoid large flat planes on camera-facing surfaces: add plane changes, steps, depth; darken deep cuts.
- Faction/style rules come from the art-director style guide (shape vocabulary, hue, wear level);
  the spec cites the section and does not restyle.

## Process gate: form before detail
1. Goals and functional requirements as a list (verbs, mechanism, who holds it); research the class.
2. Blockout the whole item evenly at real scale; judge it from every view incl. top and width, and in
   the poses clips will show (a one-view blockout came out "too thick and clunky", Llano/CGMA).
3. Approve silhouette and proportions; only then secondary forms, then bevels and tertiary detail.
- "99% of the time" people struggle because they "went into detail far too soon" (Senechal, 80.lv
  2018); early bevels lock big decisions. Defect 13 in spec-review-legal.md.
- Rams's "honest" and "thorough" principles (Vitsoe) map to game props: no feature that fakes a
  capability, nothing arbitrary; every visible part has a job.

## Functional logic ("if you figure out how it works it will design itself")
- Answer the viewer's questions with form: who uses it, how it is held, how it works, how it is fed,
  how it is fixed and serviced. Every extra question a reviewer asks is a design gap.
- Consequences of the mechanism get parts: heat → vents/shroud; recoil → mass and stock; power →
  cell door and contacts; moving parts → clearance slots and guards; seals → gaskets where it opens.
- Greebles only with a job, mapped to a reason:
| Detail | Belongs where |
|---|---|
| Screws, rivets, pins | where parts join or rotate (pivot pins on the real pivot) |
| Vents, fins | near heat sources, muzzle, emitters, power units |
| Grip texture, rubber | only where hands touch |
| Parting lines, draft | moulded polymer parts |
| Machining marks, chamfers | CNC metal |
| Bends, spot welds | stamped sheet metal |
| Labels, plates | flat label areas (localised decals, no baked text) |
- Manufacturing coherence: one maker logic per part (cast, machined, stamped, moulded, printed);
  mixed logic on one part reads as a prop.

## Edges and bevels by material
- Rubber: soft, large radii. Moulded plastic: medium bevels, rounded outer corners. CNC metal: crisp
  chamfers. Cast metal: soft fillets. Vary bevel sizes; one bevel width everywhere looks generated.
- Size bevels to show ≥ 2 px of highlight at the view distance: bevel (m) ≥ 2 / on-screen density
  (px/m, references/fps-viewmodel.md); 0.5 m at 55°v, 1080p → ≥ 1 mm. World model: main edges only
  (topology craft: `studio:blender-mcp-artist` hard-surface).

## Wear and use marks (story through use)
| Where | What | Why |
|---|---|---|
| Grip, controls, trigger face | polish, paint worn to primer/metal | hands |
| Edges, corners, slide serrations | chips on paint, bright metal | handling, holster |
| Muzzle, ejection port, vents | carbon/heat discolouration | shots, heat |
| Mag well lip, mag base | scuffs | reload contact |
| Underside, base | scratches, dirt | set down on ground |
| Recesses | grime, dust, oil | collects, not rubbed |
- Untouched surfaces stay clean. Wear level (new, issued, battered) is a style-guide setting per
  faction; polymer scuffs and shines, it does not chip to metal.

## Materials (PBR metal/roughness, values for base colour in sRGB)
- Dielectric base colour 30-50 (dark limit) to 240 (bright limit); raw metal 180-255 (70-100 %
  reflectance). Dielectric F0 ~2-5 % (0.04 if unknown). Metallic map binary: 0 non-metal, 235-255 raw
  metal; greys only for thin layers (dirt, dust) over metal.
| Surface | Metallic | Reads by |
|---|---|---|
| Bare/machined steel, aluminium | 1 | colour 180-255, roughness variation, machining direction |
| Painted / coated / anodised metal | 0 (paint is a dielectric), 1 in chips | matte vs gloss contrast with bare edges |
| Polymer, rubber | 0 | roughness, texture, moulded logic |
| Glass, lenses | 0 | reflection; tint from the style guide |
- Contrast matte vs gloss to separate materials and guide the eye; most texture effort goes into
  roughness. Check under 2-3 lighting setups (bright, dark interior, flashlight).
- Start values for real materials: physicallybased.info (CC0 data, measured colour and IOR), then tune
  to the style guide. Set metallic and roughness before albedo (Llano/CGMA); albedo distracts.

## Beginner mistakes (breakdowns and reviews)
| Mistake | Fix |
|---|---|
| Few or one-angle references | references per mechanism class from all sides, incl. exposed states (slide back) |
| Detail and bevels before the form is approved | process gate above |
| All boxy, one bevel width everywhere | curved vs angular contrast, bevels per material |
| Function unclear or impractical (enthusiasts notice) | operating cycle table first (mechanics-parts.md) |
| Materials that do not read as their real counterpart | rubber soft, plastic bevelled, CNC chamfered |
| Never-seen parts fully detailed | seen map (fps-viewmodel.md); delete or stack UVs |
| Defaults left on presets and smart materials | tune every preset; defaults look generic |
- Material group limits and slot counts come from the style guide and tech-art budget; shader and
  packing implementation → technical-artist (shaders) and blender-mcp-artist (materials).

## Scale references and ergonomics
| Item | Number | Source |
|---|---|---|
| Power grip diameter | 40 mm preferred, 30-50 mm range | CCOHS |
| Precision grip diameter | 12 mm, 8-16 mm range | CCOHS |
| Handle length | ≥ 100 mm, ~120 mm typical | CCOHS |
| Two-handle span (pliers, levers) | 65-90 mm | CCOHS |
| Tool weight, one hand | ≤ 1.4 kg; precision ≤ 0.4 kg; away from body ≤ 2.3 kg | CCOHS |
| Push button | Ø ≥ 9.5 mm, travel ≥ 2 mm, force 2.8-11 N, centres ≥ 19 mm apart (16 mm vertical) | FAA 6.4 (2013) |
| Toggle switch | lever 13-51 mm long, throw 30° (2-pos) / 17° (3-pos), centres 13-19 mm | FAA 6.4 |
| Rotary knob | Ø ≥ 10 mm, height ≥ 13 mm, centres ≥ 25 mm (51 mm preferred), detents ≥ 15° | FAA 6.4, table 6.4.1.1 (single knob column) |
- FAA figures are bare-hand flight-deck minimums; the source gives no glove values, so add margin for
  gloved hands (verify: glove margins - NASA HIDH ch. 4 has hand anthropometry, no glove table
  located yet) and keep game controls larger for screen readability.
- Hand size comes from the character spec (creature-designer); scale grips and guards to it, check
  the gloved variant if the game has gloves. Trigger guard and control openings clear the gloved finger.
- Weight drives animation weight: heavy items move slower in raise/lower; state mass (kg) and balance
  point in the spec so the animator and audio-designer match it.
- Every concept gets a scale check against a human silhouette and a known object (hand, door, crate)
  before secondary forms.

## Sources
- https://80.lv/articles/visual-weapon-design-tutorial/ (shape and edge contrast, functional questions)
- https://80.lv/articles/003qxl-working-on-visual-weapon-design (form hierarchy, rest areas, detail flow)
- https://80.lv/articles/thoughts-on-weapons-for-games (wear by hand, readable iron sights, 2019)
- https://www.adobe.com/learn/substance-3d-designer/web/the-pbr-guide-part-2 (PBR value ranges)
- https://ccohs.ca/oshanswers/ergonomics/handtools/tooldesign.html (grip sizes, weights, rev. 2023)
- https://80.lv/articles/designing-guns-for-games-tips-and-tricks/ (believable proportions)
- https://hfcc.dot.gov/publications/docs/GeneralGuidance/zz_FAA_GeneralGuidanceDoc_Chapter_06_Section_04.html (FAA controls, 2013)
- https://cgmasteracademy.com/blog/how-to-model-your-first-hard-surface-weapon-from-common-mistakes-to-technical-triumphs.html (Llano)
- https://www.vitsoe.com/us/about/good-design (Rams) ; https://physicallybased.info/ (CC0 values)
