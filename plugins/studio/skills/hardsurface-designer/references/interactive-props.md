# Interactive world props: doors, levers, terminals, containers, pickups
Read when: speccing a world prop the player operates or picks up, or checking its states, pivots,
interaction points and readability. Placement and room metrics stay with environment-designer and
level-designer.

## Affordance and signifiers
- Affordance = what the object allows; signifier = what tells the player (Norman). Handle = pull,
  plate = push, lever = rotate, button = press, slot = insert. One signifier per verb, at the hand
  position, never only a HUD prompt.
- One interactable language game-wide (handle shape, indicator light, accent material) agreed with
  art-director and environment-designer; dressing never copies it (environment-designer readability).
- State readable without colour alone: angle, light on/off, position, motion, sound event.

## Interaction points (every operable prop)
| Field | Rule |
|---|---|
| Interaction volume | box (m) on the approach side; does not intersect walls or the open leaf |
| Prompt anchor | empty at the signifier (handle, screen), not at the mesh origin |
| Hand IK target | empty + forward axis where the hand touches (`SOCK_HandR`), if a hand animation exists |
| Hold time | game-designer stat; physical progress (lever travel, light ring) only if game-designer and ux-ui-designer agree, HUD owns the number |
| States | state machine with one physical cue per state + audio event |
| Collision | collider per moving part follows it; blocked state defined (who stops: door or player) |
| Animation | prop clip (animator) or code tween (unity-developer); spec says which, with duration |

## Real-world anchors (accessibility standards make believable defaults)
- Door clear opening ≥ 815 mm (32 in); hardware operable parts 865-1220 mm (34-48 in) above floor,
  usable with a closed fist; reach range 380-1220 mm (15-48 in); operating force ≤ 22.2 N (5 lb).
- Game doors are often larger for camera and collision; door classes and openings come from the
  environment kit (environment-designer modular kit); the spec designs the leaf, frame details,
  hinge and hardware inside that opening.

## Per class
| Class | Moving parts, pivot, range | State cues | Notes |
|---|---|---|---|
| Hinged door | leaf on hinge axis, 90-110° swing; handle 30-45° | gap, handle, lock light | swing side vs approach; leaf thickness 40-50 mm reads solid |
| Sliding / blast door | panel along a rail, travel = opening width | lights, gap, motion | panels hide in a pocket; no visible gap when closed |
| Hatch / lid | hinge axis, end-stop angle | angle, latch | gas strut or counterweight shows how it stays open |
| Lever / switch | pivot axis, travel 60-120° deg, end positions | angle + light | detent positions per state |
| Valve / wheel | rotation axis, turns × 360° | indicator flag or gauge | hold-to-turn maps turns to time |
| Button / keypad | press depth 2-5 mm | backlight, display | key size from the hand (≥ precision grip) |
| Terminal / console | screen, keyboard, (seat) | screen on/off/locked | screen size + canvas px; zoom-in camera pose if used |
| Container / locker / drawer | lid/door hinge or drawer slide | open angle, contents lit | interior modelled only if opened in play |
| Pickup | none (code bob/spin) | silhouette per type, glint | world model = pickup; origin at base or centre of mass (physics) |
| Breakable | pre-split chunks, pivotless | intact / damaged / broken meshes | chunk count and debris lifetime in budget |
- Angles, travel and thickness in this table are starting proposals (verify against the chosen
  reference photos per class); stats-driven times come from game-designer.

## Readability at distance and in hand
- Signifier size on screen (px) = size (m) × H / (2·d·tan(v/2)). 1080p at 60°v: a 0.10 m handle at
  5 m → 19 px, at 10 m → 9 px. Agree a minimum with art-director (start ~16 px at the approach distance,
  verify by capture); grow the signifier (frame, plate, light) rather than the whole prop.
- Pickups: unique silhouette per type at pickup distance, one value/hue accent from the style guide,
  same shape as the HUD icon (ux-ui-designer); no two types differ only in colour.
- In hand (inspect, carry): the readable face points to the camera in the carry pose; labels are
  flat decal areas for localisation, no baked text.

## Terminals and screens
- Physical screen size (m) and canvas resolution so the smallest UX text meets the ux-ui-designer
  minimum at the read distance (in-world or zoom-in camera); screen-facing angle toward the player
  eye height (1.6-1.7 m standing, per character spec).
- Bezel/frame shows device class (rugged, office, industrial); screen content, fonts, flows →
  ux-ui-designer; emissive levels → technical-artist.

## Checks
1. Every state has a physical cue and an audio event; cues readable in a greyscale capture.
2. Prompt anchor on the signifier; hand IK target matches the hand pose; volume clear of walls/leaf.
3. Pivots on real axes; ranges reach end-stops without passing through frames or neighbours.
4. Signifier on-screen size at the approach distance meets the agreed minimum.

## Sources
- https://www.access-board.gov/ada/ (2010 ADA Standards: 308.2.1 reach, 309.4 force, 404.2.3 width, 404.2.7 hardware)
- Don Norman, The Design of Everyday Things, revised ed., 2013 (affordances, signifiers)
- https://80.lv/articles/defining-environment-language-for-video-games/ (environment language, affordance)
- https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/101 (text size on screens)
- https://ccohs.ca/oshanswers/ergonomics/handtools/tooldesign.html (grip sizes for handles and keys)
