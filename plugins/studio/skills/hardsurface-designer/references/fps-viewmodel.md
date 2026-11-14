# FPS viewmodel rules (held weapons and gadgets)
Read when: speccing or checking any item held in first person: FOV, framing per aspect, ADS, eye
relief, near clip, recoil/sway handoff, seen map, texel, first-person vs world model.

## Cameras and FOV
- Unity `Camera.fieldOfView` is VERTICAL. Horizontal at 16:9 = 2·atan(tan(v/2)·16/9): 50°v → 79.3°h,
  55°v → 85.6°h, 60°v → 91.5°h, 63.3°v → 95.2°h, 80°v → 112.3°h. Unreal FOV values are horizontal.
- Read the project's camera FOV, near clip and eye height from the camera/controller setup (Grep) before
  each spec; default player FOV and slider range belong to game-designer.
- The viewmodel must not change with the player FOV slider: held items get their own fixed projection.
  URP options (technical-artist chooses): Render Objects renderer feature with a camera FOV override on a
  `Viewmodel` layer plus depth handling (Unity "First Person Objects" sample); overlay camera stacking
  (forum reports 1-3.5 ms overhead; profile on min-spec); vertex-shader projection. Unreal 5.5+
  (experimental in 5.5, beta in 5.6 per Epic forum reports): native
  First Person Rendering (`First Person Field Of View`, `First Person Scale` squashes items toward the
  camera so they do not enter walls; first-person primitives cast no scene shadows, a hidden
  "World Space Representation" casts them). Source engines expose `viewmodel_fov` (CS2 54-68, def. 60).
- State the target viewmodel FOV (start 50-60°v, tune by capture) and the world FOV range it survives.
- A separate projection can break screen-space AO/shadows on the item: say whether the item must receive
  flashlight/environment shadow; default: receives light, casts no shadow in first person.

## Scale and framing
- Model at real scale. Frame with camera-space offset and viewmodel FOV, never non-uniform scale; a
  uniform tweak ≤ ±10 % only with art-director sign-off; the world model stays at real scale.
- Uniform scale about the eye point changes nothing on screen (angles are kept); it only moves the item
  relative to near clip and walls. Fix framing with offset/FOV, not scale.
- Hip frame: item enters bottom-right (right-handed); starting targets ≤ 25 % of screen area for rifles,
  ≤ 15 % for gadgets; keep crosshair and critical HUD zones clear (confirm with ux-ui-designer).
- Grips, triggers and controls sized from the character hand; FP arms belong to creature-designer.

## Framing per aspect ratio (Unity fixed vertical FOV = Hor+)
- Vertical framing is identical at every aspect; horizontal NDC of a point = x / (z·tan(v/2)·aspect).
  Item at NDC x = 0.60 at 16:9 → 0.80 at 4:3, 0.67 at 16:10, 0.49 at 19.5:9, 0.45 at 21:9, 0.30 at 32:9.
- Frame at 16:9; check captures at 4:3/16:10 (item pushed to the edge or cropped: hand, mag well) and
  21:9 (item drifts toward the centre, bare right edge, covers more of the crosshair zone).
- If any check fails, spec a per-aspect horizontal offset (m, camera space) for unity-developer; never
  scale the item per aspect. Mobile landscape (19.5-20:9) behaves like ultrawide.

## ADS, sight alignment, eye relief
- With hitscan rays from the camera centre the sight is cosmetic but must not lie: at ADS the aiming
  point (front post tip / optic centre) sits within 1 px of screen centre at 1080p.
- ADS camera = `Sight` socket + eye relief back along the line of sight. Real references: telescopic
  sights 25-100 mm, binoculars 15-17 mm; reflex/red-dot sights are forgiving, so games pull the eye
  back for a wider ring. Spec eye relief (m), sight height over bore (mm), rear-to-front sight distance,
  ADS FOV (game-designer stat).
- Judge the ADS pose from a 1080p capture in world degrees, not by eye: receiver top ≥ 8° below the aim
  point, sight housing width ≤ ±4° around it, shot feedback (flash, kick, tracer start) visible.
  Vertical px from centre = tan(angle)/tan(v/2) × 540. At 55°v: 8° → 146 px, 4° → 73 px; at 60°v: 8° →
  131 px, 4° → 65 px. Use the FOV of the projection that draws the item.
- Optics change sight height: each optic spec lists its own aiming-point height over the rail; the ADS
  offset is per optic (references/attachments-sockets.md).
- Sight picture readable in the dark: post/reticle value contrast ≥ the style-guide threshold against
  fog; reticle glow neutral unless the style guide says otherwise. Iron sights may be thicker than real
  ones for readability; say so in the spec.

## Recoil, sway and bob (handoff, not stats)
| Item | Owner | Spec gives |
|---|---|---|
| Recoil pattern, spread, ADS kick size | game-designer (stats) | link only |
| Visual kick (additive clip or procedural) | blender-mcp-animator / unity-developer | pivot, axes, max deg/mm |
| Camera recoil vs weapon recoil split | unity-developer | which part may leave the aim point |
| Sway, bob, inertia lag | unity-developer | max offsets keeping sight and HUD clear |
- Recoil pivot: an empty near the shoulder pocket or grip (`SOCK_RecoilPivot`), not the mesh origin.
- Shot layers to list per item (The Astronauts 2019): hand motion (in ADS "the gun is an immobile
  object, it's the hands that move"), weapon part motion, short camera kick, camera recoil, muzzle
  flash, short muzzle smoke, impact decal, impact smoke denser and longer than muzzle smoke so the two
  read apart. Owners: clips → blender-mcp-animator, camera → unity-developer, VFX → technical-artist.
- Recoil recovery split for unity-developer: horizontal resets faster than vertical, so the tail of
  recoil is vertical only and sustained fire stays controllable (same source).
- Keep the camera still in reloads and inspects unless game-designer asks otherwise (players dislike
  view movement in reloads; practitioner consensus, verify: playtest).
- Limits: at peak kick the rear of the item stays outside near clip + 0.01 m and the sight stays on
  screen; recovery finishes within the shot interval at the stat fire rate (else visual stacking).

## Near clip and close geometry
- Rule: in every clip frame (reload, inspect, raise) no vertex is closer than near clip + 0.01 m;
  the animator checks extreme frames; the spec lists frames at risk.
- Wall clipping: a separate viewmodel pass draws over walls; a single camera needs lower/raise-near-wall
  behaviour (code); Unreal First Person Scale compresses toward the eye. The spec names the approach.

## Seen and never-seen map
- Hero surfaces: top, right side, sight, ejection port, mag well (reload), muzzle (inspect) get bevels
  and texel. Stock and far muzzle get less unless an animation brings them close.
- Never seen (under the palm, inside the barrel beyond 3 cm, inner receiver unless shown) → cut or
  minimal. Decide Inspect yes/no first: it exposes the left side and underside.

## First-person vs world model
| Aspect | First-person (owner only) | World / third-person (others, pickups) |
|---|---|---|
| Seen at | 0.2-0.8 m, one per client | 2-30 m, many at once |
| Detail | hero bevels, interior where reloads show | silhouette + top/right side; behind-shoulder view |
| Rig | bone per moving part | rigid, or mag + bolt only |
| LOD | LOD0 only (verify engine does not drop it) | LOD0-2 + cull |
| Shadows | none cast (proxy if needed) | cast |
| Sockets | full set | same names for muzzle, eject, grips, mount |
- Same silhouette and readable markings as the FP model; dropped pickups use the world model.

## Texel density from on-screen size
- On-screen density px/m = H / (2·d·tan(v/2)). 1080p at 55°v: d 0.3 m → 3,458; 0.5 m → 2,075;
  1.0 m → 1,037. At 63.3°v: 2,920 / 1,752 / 876.
- Target texel ≈ on-screen density of the main visible surfaces at 1080p (texel:pixel ~1). If the style
  guide caps held props lower (e.g. 1024 px/m, ≤ 1024²), request an art-director + technical-artist
  exception (e.g. one 2048² set per hero weapon) or record accepted softness.
- AAA references quote 120-170 px/cm for 4K and inspect; not a min-spec target.
- Never mirror UVs on camera-facing surfaces; keep seams off the top surface.
- Tris, slots and texture sizes per platform: references/budgets-lod.md.

## Sources
- https://docs.unity3d.com/Manual/urp/renderer-features/renderer-feature-render-objects.html (Render Objects)
- https://github.com/Unity-Technologies/UniversalRenderingExamples (First Person Objects sample; URP 7.2 / Unity 2019.3, unmaintained, does not open in 2022+; reuse the Render Objects technique only)
- https://forums.unrealengine.com/t/how-to-use-first-person-rendering-5-5-new-experimental-feature/2122644 (UE 5.5 experimental)
- https://dev.epicgames.com/documentation/en-us/unreal-engine/first-person-rendering (UE FP FOV/scale, shadows)
- https://issuetracker.unity3d.com/issues/ambient-occlusion-appears-incorrect-when-character-is-rendered-with-a-fixed-fov-using-render-objects
- https://discussions.unity.com/t/reducing-rendering-cost-of-secondary-camera/913279 (stacking overhead, forum)
- https://www.setup.gg/game/cs2/fov-viewmodel/ (CS2 viewmodel_fov range, 2026)
- https://en.wikipedia.org/wiki/Eye_relief (scope eye relief ranges)
- https://80.lv/articles/production-of-3d-weapons-for-video-games/ (FP vs world model, Treyarch, 2017)
- https://80.lv/articles/001agt-weapon-production-building-texturing-lighting/ (texel/tris practice)
- https://polycount.com/discussion/comment/2317510 (FP weapon optimisation, seams; forum)
- https://www.theastronauts.com/2019/03/making-gun-come-to-life/ (shot layers, recoil reset, 2019)
