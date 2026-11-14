# Mechanics, stats → frames, moving parts, sockets, interaction points
Read when: writing the mechanics, sockets, parts/clips or interaction sections of an Asset spec, or
checking a part rig against it.

## Operating cycle first (before shapes)
- Weapon (fictional, generic magazine-fed, closed bolt): ready → trigger → shot (flash, recoil) → bolt
  back (case ejects) → bolt forward (next round) → ready. Reload: mag release → mag out → new mag in →
  (empty only: bolt release / charging handle) → ready. Map every step to a part and a hand.
- Gadget: one physical control per verb (button, push-to-talk, knob, trigger), a state indicator
  (screen, LED, needle), raise/lower pose, where it lives when stowed (holster, vest, belt, helmet).
- World prop with state: state machine (Intact/Broken, On/Off, Open/Closed) and one physical cue per
  state (door angle, light, smoke, sound event); the cue must read without colour alone.

## Stats → frames (derive, never guess)
- Frames = seconds × fps. Reload 1.8 s @30 = 54 frames, events e.g. OnMagOut ~f12, OnMagIn ~f36,
  OnReady f54 (fit to the motion).
- Fast fire: 8 shots/s = 0.125 s = 3.75 frames @30 → no full Fire clip per shot; use a short additive
  kick + procedural recoil (code) and bolt motion ≤ 3 frames, or state a deviation.
- Live-tunable stats (reload time in a range): author at the default value, code time-scales the clip;
  store events also as normalised times.
- One stat = one clip: tactical vs empty reload only if game-designer defines two stats.
- Infinite magazines: no pouches/pickups as gameplay; the spare mag mesh appears only in the reload.
- Device raise (e.g. a diegetic tablet): screen physical size (m) + canvas resolution so text meets the
  UX minimum size; raise/lower clips fit the lockout time; screen content → ux-ui-designer.
- Light sources: ask game-designer whether a light is helmet- or weapon-mounted before designing mounts.

## Moving-part table rules
- Each moving rigid part = separate object, origin on the real pivot (hinge axis, slide start), local
  axes aligned with the motion; one bone per part with 100 % weight (e.g. `Part_<Name>` under a root).
- Ranges: slide/bolt travel (mm), trigger angle (deg), mag drop path, safety positions; ranges cover
  every clip pose and no part passes through another at its extreme.
- Detachable parts (mag, battery) are separate meshes the animator re-parents to a hand; one mesh reused
  for old and new mag unless the spec asks for two.
- Skin only what bends (straps, cables, cloth covers); everything else rigid.

## Sockets (empties, +Z forward/out, +Y up; follow the project's naming, e.g. `SOCK_<Name>`)
| Socket | Where | Forward |
|---|---|---|
| Muzzle | centre of the muzzle face, on the bore axis | along the bore |
| Eject | centre of the ejection port | case direction (right, up, slightly back) |
| GripR | palm centre on the main grip | along the bore; +Y up the grip |
| GripL | support-hand contact (handguard/foregrip/device side) | along the bore |
| Sight | aiming point (front post tip / optic centre) | along the line of sight |
| Rail_<Pos>, Light, Screen | attachment, lens, screen centre | out of the surface |
| Mount | attachment to body/holster/vest | out of the body |
- Positions in mm in asset space, rounded to 0.5 mm; ask technical-artist for a validator rule if
  socket names are not checked by the pipeline yet.

## Interaction points (world props: doors, terminals, devices)
- Interaction volume (box, m) and approach side; prompt anchor empty; hand IK target if a hand touches it.
- Hold times come from stats; a prop shows progress physically (lever travel, light ring) only if
  game-designer and ux-ui-designer agree - the HUD owns the number.
- Handles/indicators out-read surroundings in value contrast; placement and clearance in rooms →
  environment-designer. Story props: environment-designer picks which and where; hardsurface-designer
  specs those that need more than a kit prop (hinged cabinet, appliance).

## Believability checks
- Ergonomics: trigger within finger reach of the grip; controls where a thumb reaches; balance near grip.
- Wear follows use: edge wear where hands and holsters rub, grime in recesses, none on untouched surfaces.
- Markings fictional, short, not gameplay-critical; readable text never baked into textures - leave a
  flat label area for a localised decal (narrative-designer supplies keys).

## Sources
- https://80.lv/articles/designing-guns-for-games-tips-and-tricks/ (believable proportions, function)
- https://cgmasteracademy.com/blog/how-to-model-your-first-hard-surface-weapon-from-common-mistakes-to-technical-triumphs.html
- https://polycount.com/discussion/comment/2731287/ (parts exposed by reloads)
- https://blog.unity.com/games/advanced-animation-rigging-character-and-props-interaction (weapon bone, hand IK targets)
