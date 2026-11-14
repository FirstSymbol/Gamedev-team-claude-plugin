# Budgets per platform and LOD plan (weapons, gadgets, props)
Read when: filling the budget table of an Asset spec, proposing a deviation, or planning LODs and
texture sets for first-person and world models.

## Rule
- `.team/specs/art/tech-art-budget.md` wins; technical-artist signs. The tables below are starting
  proposals when no budget exists, to be replaced by measured project numbers. Texture formats, memory
  per pixel, Mesh LOD vs LOD Group: `studio:technical-artist` (asset-pipeline-budgets).
- Budget by what is on screen at once: one first-person item per client + N world models (other
  players, pickups, racks). A world model costs N times; a viewmodel costs once.

## Practitioner data points (dated; budgets rise with hardware)
| Source (year) | Number |
|---|---|
| 343 Industries artist, 80.lv (2019) | FP weapon: aim 20k tris, ceiling 30k |
| Lead 3D artist, 80.lv (2020) | FP revolver: limit 35k, final 32.7k |
| Production breakdown, 80.lv (2020) | FP rifle ~40k tris; base colour 1024, normal 4096, mask 512 |
| Treyarch artist, 80.lv (2017) | every gun has an FP model and a simpler world model + LODs |
| UE forum (2014) | ShooterGame weapons ~15k+ on PS4/Xbox One; Gears 3 TP weapons ~1.8-6.5k |
| Legacy UE wiki | FP, pickup and third-person weapon are separate models; world low-poly |

## Starting proposals by tier (tris LOD0; verify on min-spec with technical-artist)
| Asset | Mobile | Switch-class / low PC | Current console / PC |
|---|---|---|---|
| FP weapon | 3-8k, 1 slot, 1024² | 8-15k, 1-2 slots, 2048² | 20-40k, 2-3 slots, 2048-4096² |
| FP gadget | 1-3k, 1 slot, 512-1024² | 3-6k, 1 slot, 1024² | 6-15k, 1-2 slots, 2048² |
| World weapon | 0.5-1.5k, shared atlas | 1.5-3k, 1 slot, 512-1024² | 3-8k, 1 slot, 1024-2048² |
| Attachment (FP) | ≤ 1k | 1-3k | 2-6k |
| Interactive prop | 0.3-2k | 1-4k | 2-10k |
| Pickup | 0.2-1k | 0.5-2k | 1-4k |
- Mobile and Switch-class rows have no public studio source; treat them as guesses (verify against the
  project's measured frame budget).
- Bones: one per moving part + root; world model rigid or ≤ 3 bones (mag, bolt, trigger).
- Colliders: world weapon 1-3 boxes/capsules; props one primitive per moving part; no mesh colliders on
  moving parts.

## Texture sets and memory
- Spend texels where the camera is: top, right side, sight, mag well; lower density on stock, far
  muzzle and underside unless a clip brings them close (fps-viewmodel seen map).
- Rectangular sets (4096×2048, 2048×1024) fit long weapons better than squares.
- Memory example: 2048² BC7 = 4 MiB, ~5.3 MiB with mips; a 3-map set (base, normal, mask) ≈ 16 MiB.
  The same set at 1024² ≈ 4 MiB. Stream or drop the FP set on world-only clients.
- Low-resolution base colour + high-resolution normal is a valid split when form carries the read.
- Attachments: own small set or a shared attachment atlas; never a full-size set per scope.
- Bake moving parts apart from fixed parts (exploded or per-part bake groups): AO baked with the slide
  closed leaves a dark ghost when it moves (Llano/CGMA). Stack UVs only on never-seen parts.
- UV order: largest shells first, one texel density, check with a checker map before texturing;
  decals or emblems finer than the texel blur or alias, so size them to the density.

## LOD plan
- FP model: LOD0 only and never culled while held; confirm the engine/quality settings do not drop it
  (shared FP/world assets have shipped with visible FP LOD pops).
- World model: LOD0-2 + cull. Unity LOD Group thresholds are object screen height / screen height.
  Ratio = size / (2·d·tan(v/2)); distance for a ratio: d = size / (2·tan(v/2)·ratio).
| 0.9 m rifle, 60°v | LOD0→1 at 15 % | LOD1→2 at 7 % | cull at 1.5 % |
|---|---|---|---|
| distance | 5.2 m | 11.1 m | 52 m |
- Each LOD roughly halves tris (verify by capture); keep silhouette, muzzle and grip sockets; drop
  interior parts first, then bevels, then small forms. Quality-tier LOD Bias moves every threshold.
- Pickups and props on the floor are judged at standing eye height, so the read distance is ≥ 1.6 m.

## Deviation rule
- Every overrun = row in the spec: metric, budget, value, reason (what the player would lose), signer
  (technical-artist; art-director if look is cut). No silent overruns, no "temporary" without a date.

## Sources
- https://80.lv/articles/001agt-weapon-production-building-texturing-lighting/ (20k aim, 30k ceiling, 2019)
- https://80.lv/articles/revolver-redeemer-gun-modeling-texturing (35k limit, 32,668 final, 2020)
- https://80.lv/articles/weapon-art-plasma-akm-production-breakdown (40k, 1024/4096 split, 2020)
- https://80.lv/articles/production-of-3d-weapons-for-video-games/ (FP vs world model, LODs, 2017)
- https://forums.unrealengine.com/t/recommended-poly-count-for-player-models-and-weapons/7497 (2014 forum)
- https://unrealarchive.org/wikis/unreal-wiki/Legacy:Weapon_Modeling.html (three weapon models)
- https://docs.unity3d.com/2022.3/Documentation/Manual/class-LODGroup.html (screen-relative thresholds)
- https://forums.fatsharkgames.com/t/why-do-first-person-view-weapon-models-have-lod/87690 (FP LOD pops, forum)
- https://cgmasteracademy.com/blog/how-to-model-your-first-hard-surface-weapon-from-common-mistakes-to-technical-triumphs.html (bake groups, UVs)
