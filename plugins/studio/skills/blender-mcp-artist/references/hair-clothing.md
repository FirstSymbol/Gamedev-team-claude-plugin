# Hair cards and game clothing: groom → cards, body-fitted garments → animator
Read when: a character needs hair/fur/beard cards, or garments/armour/layered or swappable outfits.
Weights refinement, stress poses and clips: blender-mcp-animator. Anatomy and proportions:
`studio:creature-designer`.

## Groom (`groom.py`, `studio:blender-mcp` scripts)
- Surface first: the scalp/head needs UVs (hair attaches by UV) and a painted vertex group (density
  mask; soft edges = natural hairline). Apply the head's scale; groom LAST (topology changes break
  attachment).
- `groom.py --surface Head --mask Scalp --length 0.15 --children 150000 --clump 0.5` builds 5.2 hair
  curves with bundled node assets: Generate → Interpolate → Clump → Curl → Displace+Shrinkwrap (droop,
  2 mm above surface) → Noise → Curve Profile (tip taper). Each stays a live modifier.
- Clump/curl guide distance = 10 % of length (the asset default 0.1 m collapses a head into tufts).
- Report: curves, mean length, max root gap to the surface (~0). Keep `--viewport <= 0.2` on full heads.
- Shape in layers: length → clump → curl/wave → frizz → tip profile; style guides, never children.
- Expert groom rules (Schmidbauer, Thommes, Bystedt via scenario-labs): guides 2 points until every
  direction is right (3 short fur, 8 long hair; 15 for long human hair before shaping); space guides
  evenly and ALWAYS mask Interpolate (children far from guides go wild; gaps become bald spots that
  grow in pose; separate the mouth interior). Density per m² is huge and radius drops with it: long
  fur ~1,000,000/m² at ~0.2 mm radius. Randomize per curve: ~80 % of strands without frizz, ~10 %
  strays with strong noise. Trim with Replace Length OFF + random offset (defaults make every strand
  1 m). Negative Frizz Shape keeps curl/clump tips. Duplicate layers need new seeds. Human
  hairstyles grow on a separate hair cap split along the part. Edits to the surface after grooming
  float or sink roots: snap roots to the surface again.
- Judge at full density, in pose and in a render (4 % viewport density hides uniform clumps).
  Principled Hair BSDF renders dark/flat in EEVEE; Comb strokes cannot be scripted.

## Game hair cards (`groom.py --cards <groom> --card-count 150 --atlas-res 2048 --out //textures`)
- Picks well-spread strands (farthest-point sampling) and builds a tapered ribbon per strand (tip 30 %
  width) lying on the surface; UV v root 0 → tip 1, one atlas column per card.
- Renders the atlas with Cycles: `T_<name>_BC` (darker roots, coverage in alpha), `T_<name>_RootTip`,
  `T_<name>_ID` (linear data). Rename to pack names; card material Dithered alpha, no backface culling.
- Layer from the scalp out: dense wide opaque cards hide skin → mid layers → thin flyaways. Bend
  cards in S/C shapes, check every angle. Budgets (verify vs brief): hero 20-60k tris, NPC 5-15k.
- Unity shader needs: alpha test/dither + depth prepass, root-tip for darkening/AO, ID for per-strand
  variation, a flow/tangent map along V for anisotropic spec (technical-artist).
- Strand-hair export (Alembic/USD) is not a Unity runtime path; cards are.

## Garments (`garment.py`)
- `garment.py --body Body --group Torso --name Shirt --offset 0.008 --thickness 0.003 --hide-body`;
  band alternative `--zmin 0.45 --zmax 1.05`. Faces copied from the body, pushed out by ease, then
  Solidify outward; UVs carry over from the body.
- Ease (offset): fitted cotton 5-10 mm, jackets 10-20 mm, armour 15-30 mm. Thickness: fabric 2-4 mm,
  leather/armour 5-10 mm.
- Weights: Data Transfer from the body (`POLYINTERP_NEAREST`, all groups by name), limited to
  `--max-influences 4`, normalized, cleaned; body Armature modifier added, parented to the rig.
- `--hide-body`: `Hidden_<name>` group (region shrunk one ring) + inverted Mask on the body; for
  export delete those faces on a body copy (saves tris, stops poke-through); keep one skin ring under
  cuffs/collars.
- `--drape 30-60`: cloth sim settles gravity folds (top 8 % pinned, body collision 3 mm), applied.
  Decimate a collision proxy when the body is > 50k verts. Folds for games → bake into normal maps
  from the sim result, retopo the game mesh (3 loops at elbows/knees/shoulders).
- `--morphs`: garment shape key per body shape key (Surface Deform bound in rest pose, then removed -
  live Surface Deform + Armature applies the pose twice). `shape_key_add()` creates keys at 1.0:
  set `.value = 0`.
- Poke check `garment.py --check Shirt --body Body` (pose the rig first): rays along body normals;
  reports `covered_verts`, `poke_verts`, `poke_max_m`. Gate: 0 poke verts in every stress pose
  (stress poses come from the animator). Fix with ease, body smoothing, weights, or hiding.
- Layering: skin → base → shirt → vest → jacket → armour; each layer offsets from the layer below
  (`--body Shirt` for a vest) but copies weights from the BODY, so layers move together.

## Fit and shape rules (field, 2026-12)
- Panel sewn on a round surface (pocket, patch): points along every long edge, chart laid out in surface
  coordinates. A straight edge in front of a curved grid turns facets inside out and folds the UVs.
- Widening a sleeve or limb by an offset: fade it out over at least the limb's half width at the joint; a short
  fade leaves a ledge. Check back and 3/4 views in rest pose without gear.
- Pushing cloth under gear near an approved outline: hold the points that form the outline, move only the
  hidden side, measure the line deviation before the full build.
- Skin weights picked by penetration depth: render the winner in every required pose; a part sunk in or behind
  a limb can still score as clear.
- Judge clothing in the engine in the pose the player sees (item in hand), close up on cuffs, collar and
  tinted cloth: wrists centred in sleeves, tint keeps folds and dirt.

## Handoff → blender-mcp-animator
- Garment/hair meshes parented to the rig, weights transferred and limited to 4, masks or deleted
  body faces listed, shape keys named like the body's, poke report in rest pose; ask for stress poses
  and run `--check` on each before the asset goes to technical-artist.

## Sources
- https://github.com/EL4CTEO/blender-skills (MIT; groom.py, garment.py, ease/thickness/density numbers, measured poke results)
- https://docs.blender.org/manual/en/latest/modeling/curves/primitives.html#empty-hair (hair curves; verify per version)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/edit/data_transfer.html (weight transfer)
- https://docs.blender.org/manual/en/latest/physics/cloth/index.html (cloth settings)
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-hair: guide counts, density/radius, trim and frizz rules)
