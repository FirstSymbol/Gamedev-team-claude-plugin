# Operating cycle, stats → frames, moving-part table, clip lists
Read when: writing the mechanics, moving-part or clip sections of an Asset spec, or checking a part
rig and clip table against it. Mechanism classes: references/weapon-taxonomy.md.

## Operating cycle first (before shapes)
- Weapon (fictional, generic magazine-fed, closed bolt): ready → trigger → shot (flash, recoil) → bolt
  back (case ejects) → bolt forward (next round) → ready. Reload: mag release → mag out → new mag in →
  (empty only: bolt release / charging handle) → ready. Map every step to a part and a hand.
- Gadget: one physical control per verb (button, push-to-talk, knob, trigger), a state indicator
  (screen, LED, needle), raise/lower pose, where it lives when stowed (holster, vest, belt, helmet).
- World prop with state: references/interactive-props.md.
- Write the cycle as a table (template §2): step | trigger | part motion (axis, mm/deg, s) | hands | cue.

## Stats → frames (derive, never guess)
- Frames = seconds × fps. Reload 1.8 s @30 = 54 frames, events e.g. OnMagOut ~f12, OnMagIn ~f36,
  OnReady f54 (fit to the motion).
- Fast fire: 8 shots/s = 0.125 s = 3.75 frames @30 → no full Fire clip per shot; use a short additive
  kick + procedural recoil (code) and bolt motion ≤ 3 frames, or state a deviation.
- Manual actions: bolt/pump/lever cycle clip ≤ shot interval stat; at 60 rpm = 1.0 s = 30 frames, at
  90 rpm = 0.67 s = 20 frames - if the motion cannot fit, raise it with game-designer.
- Live-tunable stats (reload time in a range): author at the default value, code time-scales the clip;
  store events also as normalised times (OnMagIn at f36/54 = 0.667).
- One stat = one clip: tactical vs empty reload only if game-designer defines two stats.
- Infinite magazines: no pouches/pickups as gameplay; the spare mag mesh appears only in the reload.
- Device raise (e.g. a diegetic tablet): screen physical size (m) + canvas resolution so text meets the
  UX minimum size; raise/lower clips fit the lockout time; screen content → ux-ui-designer.
- Light sources: ask game-designer whether a light is helmet- or weapon-mounted before designing mounts.

## Moving-part table rules
- Each moving rigid part = separate object, origin on the real pivot (hinge axis, slide start), local
  axes aligned with the motion; one bone per part with 100 % weight (e.g. `Part_<Name>` under a root).
- Ranges: slide/bolt travel (mm), trigger angle (deg), mag drop path, safety/selector positions; ranges
  cover every clip pose and no part passes through another at its extreme.
- Detachable parts (mag, battery) are separate meshes the animator re-parents to a hand; one mesh reused
  for old and new mag unless the spec asks for two.
- Skin only what bends (straps, cables, cloth covers, bow limbs); everything else rigid.
- Every row names at least one clip that uses it; a moving part no clip uses is merged into the body.
- Many-joint machines (multi-leg walkers, arms, turrets on linkages): ship the joint table as data
  (`joints.json`: part, parent, pivot, axis, limits) plus a collision sweep over every range before
  freezing; the rig recipe is `studio:blender-mcp-animator` (mech-rig).
- Split, pivots and naming: references/attachments-sockets.md.

## Clip lists by class (frames from stats; keyframing is blender-mcp-animator's)
| Class | Clips | Key events |
|---|---|---|
| Box-mag firearm | Idle, Fire (additive), Fire_Last, Reload_Tac, Reload_Empty, Raise, Lower, ADS_In/Out, Inspect | OnShot, OnMagOut, OnMagIn, OnAmmoCommit, OnBolt, OnReady |
| Looped feed (tube, gate) | Reload_Start, Reload_Loop, Reload_End, Reload_EndEmpty, Pump/Cycle | OnRoundIn (per loop), OnCycle |
| Revolver | Fire, Cock (SA), Reload (open, eject, load, close) | OnEject, OnLoad, OnClose |
| Bow | Nock, Draw, Hold (loop), Release, Cancel | OnNock, OnFullDraw, OnRelease |
| Crossbow | Fire, Reload (cock + load bolt) | OnCocked, OnBoltIn |
| Throwable | PinPull/Ready, Cook (loop), Throw, Underhand | OnPinPull, OnLeverRelease, OnThrow |
| Melee | Swing variants, Heavy (wind-up, release), Block, Recover, Hit react | OnHitWindowOpen/Close |
| Energy | Fire, Charge (stages), Overheat/Vent, Cell swap | OnChargeStep, OnOverheat, OnVented |
| Gadget | Raise, Use (one-shot or loop), StateChange, Lower | OnUse, OnStateChanged |
- Loops state their loop range and exit rule (cancel at loop boundary only).

## First-person clip set baseline (Halo 2 MCC docs; adapt names to the project)
| Clip | Rule |
|---|---|
| Ready / Put-away | from off-screen to the idle pose / idle pose to fully off-screen |
| Idle | breathing idle + at least one variation; a longer "posing" fidget for long idles |
| Moving | arms and item sway with footsteps (or procedural bob, unity-developer) |
| Overlay poses | one-frame poses for procedural lag: arms back/front/left/right, item pitch up/down/left/right |
| Fire | additive overlay; shares timing with the third-person fire clip |
| Reload full / empty | per item; empty may reuse full only when the stats have one reload time |
| Melee chain | hit N ends in a hold pose, plus a quick return-to-idle clip per hit for interrupted combos |
- Frame the static idle pose on screen first (hip and ADS captures) and freeze it before authoring any
  clip; "the slightest movement can make or break" a first-person animation (Halo 2 docs).
- Character in the clip, numbers from the stats: Overwatch asked how the character would reload, then
  fit it into 45 frames (Boehm, GDC 2017). Personality goes into poses and timing accents, never into
  extra frames beyond the stat.
- Hit windows for melee are gameplay timing (game-designer); the spec places them on frames.
- Sounds per event → audio-designer (event list); visual events (flash, shell) → technical-artist.

## Ergonomics and believability checks (mechanics side)
- Trigger within finger reach of the grip; selector/release/buttons where a thumb reaches without
  regripping; balance near the grip for one-hand items. Sizes: references/design-language.md.
- Each hand has one job per stage; no stage needs a third hand; the support hand returns to `GripL`.
- Parts exposed by a clip (bolt face, mag top, cell contacts) get detail; the seen map follows the clips.

## Sources
- https://80.lv/articles/designing-guns-for-games-tips-and-tricks/ (believable proportions, function)
- https://cgmasteracademy.com/blog/how-to-model-your-first-hard-surface-weapon-from-common-mistakes-to-technical-triumphs.html
- https://polycount.com/discussion/comment/2731287/ (parts exposed by reloads)
- https://blog.unity.com/games/advanced-animation-rigging-character-and-props-interaction (weapon bone, hand IK targets)
- https://en.wikipedia.org/wiki/Open_bolt (empty reload depends on hold-open)
- https://learn.microsoft.com/en-us/halo-master-chief-collection/h2/art/animation/animationsfpanims (FP clip set, 2022)
- https://www.gdcvault.com/play/1024319/ (Boehm 2017, 45-frame reload)
