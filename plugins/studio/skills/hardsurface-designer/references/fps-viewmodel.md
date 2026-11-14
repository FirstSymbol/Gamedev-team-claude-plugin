# FPS viewmodel rules (held weapons and gadgets)
Read when: speccing any item held in first person: FOV, scale, ADS, near clip, coverage, texel, budgets.

## Cameras and FOV
- Unity `Camera.fieldOfView` is VERTICAL. Horizontal at 16:9 = 2·atan(tan(v/2)·16/9): 50°v → 79.3°h,
  55°v → 85.6°h, 60°v → 91.5°h, 63.3°v → 95.2°h, 80°v → 112.3°h.
- Read the project's camera FOV, near clip and eye height from the camera/controller setup (Grep) before
  each spec; default player FOV and slider range belong to game-designer.
- The viewmodel must not change with the player FOV slider: held items get their own fixed projection.
  URP options (technical-artist chooses): Render Objects renderer feature with a camera FOV override on a
  `Viewmodel` layer plus depth handling (Unity "First Person Objects" sample); overlay camera stacking
  (reported ~1-1.5 ms overhead, verify on min-spec); vertex-shader projection. State the target
  viewmodel FOV (start 50-60°v, tune by capture) and the world FOV range it must survive.
- A separate projection can break screen-space AO/shadows on the item: say whether the item must receive
  flashlight/environment shadow; default: receives light, casts no shadow in first person.

## Scale and framing
- Model at real scale. Frame with camera-space offset and viewmodel FOV, never non-uniform scale; a
  uniform tweak ≤ ±10 % only with art-director sign-off; the world model stays at real scale.
- Hip frame: item enters bottom-right (right-handed); starting targets ≤ 25 % of screen area for rifles,
  ≤ 15 % for gadgets; keep crosshair and critical HUD zones clear (confirm with ux-ui-designer).
- Grips, triggers and controls sized from the character hand; FP arms belong to creature-designer.

## ADS and sight alignment
- With hitscan rays from the camera centre the sight is cosmetic but must not lie: at ADS the aiming
  point (front post tip / optic centre) sits within 1 px of screen centre at 1080p.
- Specify sight line height above bore (mm), rear-to-front sight distance, eye relief, ADS FOV
  (game-designer stat). Muzzle effects start at the muzzle socket; tracers converge on the hit point in
  code (note for unity-developer).
- Sight picture readable in the dark: post/reticle value contrast ≥ the style-guide threshold against
  fog; reticle glow neutral unless the style guide says otherwise.

## Near clip and close geometry
- Rule: in every clip frame (reload, inspect, raise) no vertex is closer than near clip + 0.01 m;
  the animator checks extreme frames; the spec lists frames at risk.
- Wall clipping: a separate viewmodel pass draws over walls; a single camera needs lower/raise-near-wall
  behaviour (code). The spec names which one is assumed.

## Seen and never-seen map
- Hero surfaces: top, right side, sight, ejection port, mag well (reload), muzzle (inspect) get bevels
  and texel.
- Never seen (under the palm, inside the barrel beyond 3 cm, inner receiver unless shown) → cut or
  minimal. Decide Inspect yes/no first: it exposes the left side and underside.
- World (third-person) model, seen by other players at 2-30 m: separate LOD, same sockets and silhouette.

## Texel density from on-screen size
- On-screen density px/m = H / (2·d·tan(v/2)). 1080p at 55°v: d 0.3 m → 3,458; 0.5 m → 2,075;
  1.0 m → 1,037. At 63.3°v: 2,920 / 1,752 / 876.
- Target texel ≈ on-screen density of the main visible surfaces at 1080p (texel:pixel ~1). If the style
  guide caps held props lower (e.g. 1024 px/m, ≤ 1024²), request an art-director + technical-artist
  exception (e.g. one 2048² set per hero weapon) or record accepted softness.
- AAA references quote 120-170 px/cm for 4K and inspect; not a min-spec target.
- Never mirror UVs on camera-facing surfaces; keep seams off the top surface.

## Budgets (starting proposal until technical-artist signs)
- Viewmodel weapon LOD0 ≤ 15k tris, ≤ 2 slots; world model ≤ 3k tris, 1 slot; gadgets ≤ 5k viewmodel /
  ≤ 1k world. One viewmodel per client plus up to N-1 world models visible. AAA FP weapons use 20-30k.
- Bones: one per moving part + root; no skinning on rigid parts.

## Sources
- https://docs.unity3d.com/Manual/urp/renderer-features/renderer-feature-render-objects.html (Render Objects)
- https://github.com/Unity-Technologies/UniversalRenderingExamples (First Person Objects sample; verify for current URP)
- https://issuetracker.unity3d.com/issues/ambient-occlusion-appears-incorrect-when-character-is-rendered-with-a-fixed-fov-using-render-objects
- https://discussions.unity.com/t/reducing-rendering-cost-of-secondary-camera/913279 (stacking overhead, forum)
- https://80.lv/articles/001agt-weapon-production-building-texturing-lighting/ (texel/tris practice)
- https://polycount.com/discussion/comment/2317510 (FP weapon optimisation, seams; forum)
