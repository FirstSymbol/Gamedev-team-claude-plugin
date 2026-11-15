# Stylized / toon look: Blender preview, Unity-ready outline and normal data
Read when: the style guide asks for toon/cel/anime shading, outlines, or flat unlit assets.
Blender node toon shading never reaches Unity: the deliverables are textures, outline mesh/normal
data and custom normals; the URP toon shader is technical-artist's.

## Preview setup (`toon_setup.py`, `studio:blender-mcp` scripts)
- `toon_setup.py --objects Hero Sword --bands 2 --rim 0.4 --outline 0.004 --smooth-normals`;
  `--remove` restores materials and view transform exactly; re-running updates in place.
- `--lighting key` (default): bands from N·L against one sun (`NPR_Key` created if missing), like an
  engine toon shader - rotate the sun to art-direct the shadow shape. `--lighting scene` (Shader to
  RGB) is EEVEE-only: in Cycles it returns a constant (measured by the author).
- Bands 2 (lit/shadow) or 3 (mid band); `--softness 0.02` half-width (0 aliases). Shadow tint cool and
  saturated (0.6, 0.55, 0.75), never grey/black - grey shadows read dirty. `--spec 0.2-0.4` for
  hair/metal, 0 for skin; `--rim 0-1`.
- Sets view transform **Standard** (AgX/Filmic desaturate flat colours): pick albedo under Standard.
- Keep world dim and uniform; bloom and AO fight the flat look.

## Outlines
| Method | Reaches Unity? | Notes |
|---|---|---|
| Inverted hull (`--outline` m) | yes, as a 2nd material slot on an applied Solidify | width 2-6 mm on a 1.75 m character; `--outline-group` vertex group tapers width (0 in the mouth); apply scale first |
| Smoothed outline normals (`--smooth-normals`) | yes, colour attribute | `NPR_OutlineNormal` corner colour = position-welded normal in tangent space (0.5 + 0.5n); decode `n = TBN·(c·2-1)`; hard edges/UV splits no longer open gaps |
| Line Art / Freestyle | no (renders only) | concept/marketing stills |
- Hull limits: no lines at intersections or inner creases; hard edges split the hull (merge by distance
  before Solidify in Blender; in Unity use the smoothed normals).
- Agree with technical-artist which channel carries outline normals (vertex colour vs a UV channel)
  - vertex colour conflicts with other vertex-colour masks.

## Faces and hair
- Blotchy face shadows: transfer custom normals from an ellipsoid proxy (Data Transfer,
  `use_loop_data=True`, `data_types_loops={'CUSTOM_NORMAL'}`, `loop_mapping='POLYINTERP_NEAREST'`,
  masked by a face vertex group); FBX carries custom normals (Unity Normals: Import).
- Stylized nose/cheek shadows: an SDF face-shadow threshold texture sampled with the light angle in
  the shader; author it as a grayscale map, not nodes.
- Hair: strong spec + a hand-painted highlight band ("angel ring") in the base colour.

## Handoff
- Base colour textures (flat, no baked shading unless the style guide says so), outline slot or
  outline-normal channel, custom normals present, band count/threshold/tint/rim values as the
  target for the Unity shader, a Standard-view reference render.

## Sources
- https://github.com/EL4CTEO/blender-skills (MIT; toon_setup.py, measured Cycles/EEVEE behaviour, outline normals)
- https://docs.blender.org/manual/en/latest/render/shader_nodes/converter/shader_to_rgb.html (EEVEE only)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/solidify.html (flip normals, material offset)
- https://docs.blender.org/manual/en/latest/modeling/modifiers/edit/data_transfer.html (custom normals transfer)
