# Tripo web studio: routing, models, budget, costs, licence (read before the plan card)
Studio prices and flows were verified on screen 2026-11-17 (Pro account, localized UI); API prices re-fetched
2026-11-18. Studio and API share models and options, but **studio labels and credit prices can differ and drift**:
read the label and the cost on the button, record both. `(verify)` items are confirmed in the UI on first use.

## Routing
- Organic / sculpted forms (creatures, characters, organic shapes the brief routes here) → Tripo.
- Hard-surface (frames, tubes, weapons, mechanical props) → local Blender pipeline (blender-mcp-artist).
- Mixed creature: keep the organic generation; list mushy hard parts in the handoff for Blender; no extra
  paid attempts for them.
- Separate parts needed for the rig → the dispatch decides: Tripo segmentation or generate-by-parts
  (paid, studio-ui-map.md) or blender-mcp-artist `shell_cut.py` (free, clean rims). Not stated → local cut.

## Plans and rights
- Read the plan from the studio header; never open billing pages to check. Log `plan: <name>` on every row.
- Terms (tripo3d.ai/terms, last update 2025-07-11 per Tripo blog, verify): §5.2.2 paid users hold rights to
  inputs and outputs incl. commercial use, and Tripo does not train on them; §5.2.1 free users: Tripo retains
  rights, outputs are public (CC BY 4.0 per Tripo blog). Rights follow the plan active at generation time.
- Free plan → stop and ask: outputs would be public and not owned, unless the brief accepts that.
- Tripo disclaims third-party copyright in outputs → inputs must be the project's own approved sheets.
- Privacy per generation: always Private; never Public or share-only. Final verdict: compliance-advisor.

## Models
| Studio tab / label (verify wording) | API id | Use | Faces |
|---|---|---|---|
| HD Model → H3.1 "max quality" (default) | v3.1-20260211 | dense, shape fidelity; default source | slider 500-50,000 |
| HD Model → H3.0 "balance" / H2.5 "legacy" | - | only when the dispatch asks | same |
| Smart Mesh → P2.0 | P2-20260801 | direct native-quad low poly | 500-25,000 |
| Smart Mesh → P1.0 "fast" | P1-20260311 | cheap low poly, no quad | - |
Third-party reports (2026-09) say P2 is being folded into 3.1 Smart Mesh options (verify the tabs live).

## Inputs
- Multiview: front required, ≥ 2 views, slots front / left / right / back; JPG/PNG/WEBP ≤ 20 MB each.
- Never use Tripo text-to-image, image-to-multiview or edit-multiview to make inputs: views come from art-director.
- Hand-bearing creatures: open relaxed hands with visible gaps between all fingers on front/back/side; fused
  fingers or mitts (unless the spec asks) generate webbed hands → blocked, back to art-director.

## Budget maths (retopology target)
- Quads = spec tris ÷ 2 (a quad counts as two tris).
- Smart-mesh retopology lands above the target: field data 2026-11-17 (target → faces) 500 → 634, 950 → 1,158,
  3,600 → 4,218, 6,500 → 7,029 (6,075 quads + 954 tris); once 1,000 → 988. Output keeps ~14 % tris.
- Set target ≈ 0.85 × spec quad target, never above 0.93 × quad ceiling; read faces in the viewer after.
- Floor 500 faces: specs below ~500 quads need a Blender reduction step → say so in the plan card and the handoff.
- Thin torn cloth (large tears, holes): target ≥ ~1,000 quads or plan a Blender retopo from the dense source;
  ~500 shreds faces around the tears and costs a second 40-credit pass.

## Recipes
- Plan A (default, verified): HD Model → multiview → H3.1, ultra mesh on, texture 4K, PBR on, delight off,
  topology quad, polygon count 20,000 → Retopology: quad + Smart Mesh on + target per §Budget → export FBX
  preset Blender, texture size per spec (2k default). Export the dense generation version too.
- Plan B (A fails topology or silhouette): Smart Mesh tab, P2.0, quad, target per §Budget; texture after (20) + PBR (5).
- Plan C (dispatch only): H3.1 + smart low poly + quad (hand-made low-poly look; check fidelity).
- 8K texture, generate-by-parts, extra re-rolls: only when the dispatch asks.
- Orientation: set at the final export only (generation-time orientation is not inherited).

## Costs
Studio, verified 2026-11-17 (read the button every time):
| Action | Credits |
|---|---|
| H3.1 multiview generate (ultra mesh + 4K texture + PBR + quad) | 60 |
| Smart Mesh P2.0 (1/2/4 generations per click; trial runs may show 0) | 100 |
| Retopology (quad, smart mesh) | 40 |
| Texture / PBR | 20 / 5 |
| Segmentation | ~40 (verify) |
| Auto-rig / text-to-animation clip | 20 / 20 per click |
| Export, history restore, preset animation retarget | 0 |
API list prices 2026-11-18 (1 credit = 0.01 USD; reference only): multiview 20 / 30 with texture; add-ons HD
texture +10, ultra texture +20, HD geometry +20, quad +5, smart low poly +10, parts +20; retopology v3.0 tri 35 /
quad 40, v2.0 30, v1.0 10; segmentation 40; convert 5 / 10 advanced; auto-rig 25; retarget 10 per clip.
- Plan A attempt ≈ 60 + 40 = 100; a 300-credit cap ≈ 2-3 attempts. A generation may offer free re-rolls (×3,
  verify conditions); use them before any paid retry.
- API failed tasks are refunded; in the studio confirm by the balance delta.

## Export
- Formats USD, FBX, OBJ, STL, GLB, 3MF; quad meshes as FBX. FBX presets Blender / Mixamo / 3dsmax; texture
  512 / 1k / 2k / 4k (8k disabled on Pro, 2026-11-17); free; ~90-150 s; zip with FBX + `.fbm/` JPG maps
  (BaseColor, Normal, metallic, roughness); mesh normalised to ~1 unit → scale in Blender to the spec height.
- History keeps versions (generation, retopology, rig) for a limited time (7 days on Pro, verify).

## Rig and animation (off by default)
- Rig types humanoid / other with skeleton presets (e.g. Mixamo); auto-rig 20. Custom creature skeletons from
  creature-designer specs are rigged by blender-mcp-animator; use the Tripo rig only when the dispatch asks.
- Preset animations: ~100, free retarget; search may match only the UI language; no crouch, strafe, backpedal,
  crawl, revive or reload presets (2026-11-17, verify).
- Text-to-animation: prompt + duration 1-10 s, 20 per click, no confirm dialog. It ignores arm/hand position
  instructions on hit, crawl and jump clips ("hands low" kept hands at the face): accept the body motion and
  plan the arm fix in Blender; never re-generate only for the arms.

## Sources
- Tripo API pricing: https://developers.tripo3d.ai/en/pricing (fetched 2026-11-18)
- Tripo models and versions: https://developers.tripo3d.ai/en/docs/models-and-versions (fetched 2026-11-17)
- Tripo retopology API: https://developers.tripo3d.com/en/docs/mesh-decimate.md (fetched 2026-11-18)
- Tripo help, commercial use: https://www.tripo3d.ai/help/privacy-policy/how-to-use-tripo-models-commercially (search summary; page blocks fetchers)
- Tripo blog, ownership: https://www.tripo3d.ai/blog/who-owns-ai-generated-3d-models (search summary)
- Tripo terms: https://www.tripo3d.ai/terms (compliance-advisor reads it in a browser; blocks fetchers)
- Digital Production, Tripo P2.0 quad test: https://digitalproduction.com/2026/09/29/tripo-p2-0-put-quad-mesh-generation-to-the-test/
- tripo-cli 0.11.2 bundled docs (npm package, read 2026-11-17); on-screen studio checks 2026-11-17 (field notes)
