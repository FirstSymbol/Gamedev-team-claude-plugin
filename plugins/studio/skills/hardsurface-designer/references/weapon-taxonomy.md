# Weapon and device mechanism taxonomy
Read when: choosing the mechanism class of a weapon, throwable or gadget, writing its operating cycle,
reload stages or the list of parts that animate.

## Use
- One real mechanism class per item, fictional skin over real logic. Write the cycle as rows: step →
  part motion → hand → event. Stats (rate, capacity, reload s, ranges) are game-designer's; copy them.
- Mixed logic (pump that ejects a magazine, bolt with no handle) reads as fake to the audience that
  knows; mixing is allowed only as a named sci-fi rule (see Energy below).

## Manual firearm actions
| Action | Player-visible cycle per shot | Parts that animate | Reload shape |
|---|---|---|---|
| Break | latch → barrel hinges down → extractor lifts cases → load → close | barrel (hinge-pin axis), latch lever, extractor, hammers | per-shell loop or 1-2 shells, then close |
| Bolt (rotating) | handle up (lift 90° Mauser-type 2-lug, 60° 3-lug) → back → forward → down | bolt body (rotate + slide), handle, extractor, case | stripper/clip or loop per round; cock on open or on close |
| Straight-pull | handle back → forward, no rotation | bolt, handle, case | as bolt |
| Lever | lever down/forward → bolt back, carrier lifts round → lever up | lever (pivot below receiver), bolt, carrier, hammer | per-round loop through a side gate into a tube |
| Pump | fore-end back (eject) → forward (chamber) | fore-end, action bars, bolt, shell, loading gate | per-shell loop into a tube under the barrel |
| Revolver SA | thumb cocks hammer (cylinder indexes) → trigger | hammer, cylinder (index 360°/N), trigger | gate: one chamber at a time; swing-out/top-break: all at once (speedloader) |
| Revolver DA | long trigger pull cocks, indexes and fires | trigger, hammer, cylinder | as SA |
- Lever/pump/bolt clip length = shot interval stat; the cycle is the rate limiter and must fit it.

## Self-loading actions
- Operating systems: blowback (bolt unlocked, pushed by the case), recoil (barrel and bolt recoil locked
  together, then unlock), gas (piston or direct gas drives the carrier). Spec only what shows: slide or
  carrier travel, case ejection, hammer, recoil spring guide on pistols at slide lock.
- Closed bolt (most rifles, pistols): rests forward with a round chambered. Last round → bolt/slide
  locks back only if the class has a hold-open; then the empty reload ends with a release (button,
  lever or slingshot); no hold-open → empty reload ends with a charging-handle pull.
- Open bolt (many SMGs, MGs): rests back, chamber empty; trigger sends the bolt forward to fire. Reload
  normally needs no cycling; it needs a charge only if the bolt rode forward on empty.
- Semi vs auto: same parts; fire mode selector is a visible lever with a position per mode (deg per
  position in the moving-part table). Burst is a code concept with no extra part.

## Feed systems
| Feed | Reload unit | Loop? | Extra animated parts | Spec notes |
|---|---|---|---|---|
| Detachable box | magazine | no | mag, release button, (bolt release) | mag well flare; one mag mesh reused |
| Drum / helical | drum | no | drum, (wind key) | heavy: slower insert, two hands |
| Tube | shell/round | yes | loading gate/port, follower | interruptible per round |
| Internal box + clip | clip of N | sometimes | clip, follower, thumb push | clip ejects or is removed |
| En-bloc clip | clip of N | no | clip ejects on last shot | ejection is a strong audio cue |
| Belt + box | belt box | no | feed cover (hinge), belt links, box | longest reload; cover open angle |
| Cylinder | 1 or N rounds | gate: yes | crane, ejector rod, speedloader | ejector stroke = case length |
| Cell / battery | cell | no | cell door or eject slot | energy weapons, gadgets |
| Single shot | round/shell/bolt | per shot | breech, round | reload = every shot |

## Reload stages (closed-bolt box magazine; adapt per feed)
| # | Stage | Tactical (rounds left) | Empty | Event (example) |
|---|---|---|---|---|
| 1 | Tilt/lower, support hand moves | yes | yes | - |
| 2 | Release, old mag out | kept or dropped (design) | dropped | OnMagOut |
| 3 | New mag in, seated | yes | yes | OnMagIn |
| 4 | Ammo commit (point of no return) | design | design | OnAmmoCommit |
| 5 | Bolt release / charge | no | yes | OnBolt |
| 6 | Return to ready | yes | yes | OnReady |
- Tactical keeps the chambered round (capacity +1 is a game-designer rule, not an art choice); empty adds
  stage 5, so empty is longer. Two clips only when game-designer defines two reload times.
- Looped reloads (tube, gate, single rounds): Start → Loop ×N → End (+ chamber if empty); cancel only at
  a loop boundary; each loop credits one round on its event.
- Ammo commit frame decides what a cancelled reload keeps; game-designer owns it, the spec names the
  frame and event.

## Melee
- Classes: edge (knife, sword), blunt (bat, mace, wrench), axe/hook, polearm, fist/knuckle, tool
  (crowbar, shovel). Spec grip length, overall length, point of balance, contact zone (edge or head).
- Scale anchors: one-hand grip ≥ 100 mm, ~120 mm typical; longsword overall 100-140 cm, blade 80-110 cm,
  grip 20-30 cm, mass 1.8-3 kg. Reach and hit volume are gameplay stats (game-designer), not mesh size.
- Animated parts: usually one rigid mesh; folding, extending or powered tools (chain, piston) get a
  pivot each. Sockets: `Trail_Start`/`Trail_End` along the contact edge for swing VFX, `Impact`.

## Bows and crossbows
- Bow: limbs bend (bones or blend shapes, skinned), string (centre bone pulled to the nock), arrow
  (separate mesh, re-parented hand → string → projectile), grip at the pivot point. Cycle: nock → draw →
  hold → release → recover. Draw length ≈ arm span / 2.5 (178 cm span → ~71 cm).
- Crossbow: prod/limbs, stock (tiller), string, nut/latch, trigger, cocking aid (stirrup, lever, crank).
  Stays cocked indefinitely; historically ~2 shots/min vs 12+ for a skilled archer, so the reload is
  the long verb. Sockets: `Nock`, `Rest`, `StringCentre`, bolt groove line = aim line.

## Thrown
- Grenade class: pin + lever (spoon) are separate parts; events OnPinPull, OnLeverRelease (fuze timer
  starts; reference fuze 4-5 s, game value is a stat), OnThrow at the release frame from a `Release`
  socket. Reference size Ø 64 × 90 mm, 0.4 kg.
- The world/projectile model is the same mesh as the world LOD; it must read while spinning (silhouette,
  one bright cap or band per type, not colour alone).
- Knives, axes, charges: spec the throw grip, spin axis and where it sticks (contact socket).

## Energy and sci-fi
- Invent one operating logic and keep it: power source (cell, reactor, ammo block), what limits fire
  (heat, charge, cells), and the reset verb that replaces reload (vent, swap cell, cool). Write it in
  one sentence at the top of the spec.
- Every glowing or moving part reports state: charge in 3-4 discrete steps, heat on vents/coils,
  empty = dark. Emitter face = muzzle socket. Vents open on the overheat event, hinge or slide axis
  stated. Avoid gameplay-reserved hues unless the style guide assigns them.
- Keep real-world cues where the hands are: grip, trigger, guard, sight - players read those first.

## Gadgets and tools
| Device | Verbs | Controls (one per verb, thumb/finger reach) | State cue | Spec notes |
|---|---|---|---|---|
| Flashlight | on/off, mode | tail cap or side button | lens glow, beam | `Light` socket on the lens axis; mount (hand, rail, helmet) |
| Radio | talk, channel | push-to-talk, knob | LED, display | antenna, speaker grille; raise to face or stays on chest |
| Scanner/detector | scan, read | trigger, mode button | screen, needle, LED bar | emitter socket and cone; readout faces the camera when raised |
| Tablet/phone | read, select | touch screen, side button | screen | physical screen size + canvas px; text meets UX minimum |
| Repair/multi tool | use, switch head | trigger, rotating head | head position, light | each head = part with pivot |
- Diegetic screen sizing: char height on screen (px) = char height (m) × on-screen density (px/m, see
  references/fps-viewmodel.md). XAG minimum body height at 1080p: 26 px console, 18 px PC; screen
  content and font → ux-ui-designer.
- Stow place (holster, belt, vest, helmet) and raise/lower clips fit the switch time stat.

## Sources
- https://en.wikipedia.org/wiki/Action_(firearms) (action and operating system types)
- https://en.wikipedia.org/wiki/Open_bolt (open vs closed bolt, hold-open and reload)
- https://en.wikipedia.org/wiki/Revolver (SA/DA, gate, swing-out, top-break loading)
- https://en.wikipedia.org/wiki/Bolt_action (straight-pull, cock on open/close, clips)
- https://browning.com/news/tech-terms/bolt-action-rifle-60-degree-bolt-lift.html (60° lift, 3 lugs vs 90°)
- https://en.wikipedia.org/wiki/Tactical_reload (tactical vs speed reload)
- https://en.wikipedia.org/wiki/Longsword ; https://en.wikipedia.org/wiki/Crossbow ; https://en.wikipedia.org/wiki/M67_grenade
- https://www.bowhunter.com/editorial/how-to-measure-your-draw-length/374942 (arm span / 2.5, 2020)
- https://ccohs.ca/oshanswers/ergonomics/handtools/tooldesign.html (handle length 100-120 mm, rev. 2023)
- https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/101 (text size)
