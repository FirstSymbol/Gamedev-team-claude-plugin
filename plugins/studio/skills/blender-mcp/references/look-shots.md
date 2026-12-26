# Judge a finished material from standard pictures (`look_shots.py`)
Read when: an asset has its textures and somebody must say whether the material is good, or a texture round needs a
before / after.

The script renders every asset with the same lights, floor, balls and exposure. Change one map, render again with the
same command, compare the two pictures. Run `pbr_check.py` first: it finds wrong numbers without a render.

## Commands
```
python <scripts>/run_in_blender.py --timeout 600 <scripts>/look_shots.py -- --src SM_Crate.fbx --textures maps/T_Crate --out look/r1
   ... --views front macro --macro 0.22 -0.21 0.90 --macro-mm 150 --lights sun lamp      # one patch, metres, Blender world
   ... --modes clay --lights sun --views front                                           # shape and normal map only
   ... --modes basecolor normal roughness metallic ao --views front macro                # one map at a time, no light
```
- Input `.blend`, `.fbx`, `.glb`, `.gltf`. `--textures DIR/T_Name` reads `_BaseColor`, `_Normal` (+Y) and `_MaskMap`
  (R metallic, G AO, A smoothness) and puts them on every slot. Without it the materials of the file are used.
- Collision hulls (`UCX_`...) and `_LOD1`+ are left out and listed in `skipped`. A .blend that also holds the high-poly:
  name the low with `--objects`.
- Default: beauty, three lights, front and back = 6 pictures at 700 px. `--seconds` limits the sampling of one picture.
- For a quick round: `--res 400 --samples 32 --views front macro --lights sun lamp`.
- Pick the macro point where the most happens: a used edge next to a flat face, a bolt, a joint.

## Read the output
- `sheet`: open it first. Then open single pictures at full size: the sheet hides fine roughness and noise.
- `ball_mm`: diameter of both balls, the scale of the picture. `macro.width_mm`: width of the macro picture.
- `grey_ball`: picture value (0-1) of the 0.18 ball. Differs per light, must match between two rounds of one asset.
- Roughness, metallic, ao and normal pictures show the stored value: picture value .55 = roughness .55.
- `warnings`: fix them before judging (missing map, no UV map, macro blocked, lamp does not reach the point).

| Picture | Good for | Blind for |
|---|---|---|
| overcast | colour, value against the 0.18 floor, dirt, contact | roughness errors: never accept gloss here |
| sun (rakes the front at 15 degrees) | relief, normal map, dents, bevels | colour |
| lamp (highlight on the front) | roughness, its variation, fine relief, metal or not | total brightness; a black left side is normal here |
| clay | form and normal map without colour | everything else |
| one map (blue = background) | which map carries the fault | how it looks in light |

## Order of checks (stop at the first failure, fix it, render again)
1. **Scale.** Compare a known feature with the ball: bolt head, plank, brick, finger-wide handle. Off by more than 25 % → fix.
2. **Form.** Clay + sun: outline, bevels, no black or bent shading. A fault here is geometry or bake, not texture.
3. **Value and colour.** Overcast: is it lighter or darker than the 0.18 floor, as the real material is?
4. **Metal or not.** Lamp: bare metal has a coloured highlight and a dark body, paint and rust keep their own colour.
5. **Gloss.** Lamp, front and macro: width of the highlight, then how it breaks up across the surface. Flat roughness hardly
   shows in overcast or sun, and a strong normal map can hide it in the lamp picture: always open the roughness map too.
6. **Relief.** Sun, macro: small unevenness visible, lit from the correct side.
7. **Wear and dirt.** Each mark has a cause: edge, touch, rain, joint, ground.
8. **Whole picture** next to the reference photo, same view. Name the one largest difference.

## Finding → map → fix
| What you see | Map | Cause | Fix |
|---|---|---|---|
| Plastic: one smooth, even highlight; every part has the same gloss | MaskMap A | flat roughness | base value from the sheen table, then variation with a cause; p95-p5 about .11 in library scans, under .013 = flat |
| Highlight fine, still plastic | Normal, BaseColor | perfectly even surface, one flat colour | small waviness and .05-.2 stops of colour change over several sizes |
| Roughness picture looks like the inverted colour picture | MaskMap A | roughness made from colour | rebuild from wear, touch, dust, wetness |
| Toy or giant: grain, scratches, bricks too large or too small | all | pattern scale | set the real size of the scan in mm; one scale for all maps |
| Light or shadow stays in place in all three lights, also in `basecolor` | BaseColor | painted light or AO in colour | remove it (divide by the low-pass), put AO in MaskMap G |
| Edges as clean as the faces on a used object | BaseColor + MaskMap | no edge wear | chips from the curvature map, on handled edges, 1-4 mm band; same mask in colour, metal, roughness, height |
| Damaged wall looks like wallpaper | geometry | edge straight, or another material, where the scan shows damage | scan round the corner, edge broken from its height map (photoreal-lowpoly.md §Rooms) |
| Marks look printed on: colour changes, gloss does not | MaskMap A | wear only in colour | write every layer to all maps |
| Dirty black or grey metal | MaskMap R | grey metallic, or rust and dirt marked as metal | metal 0 or 1; paint, rust, dirt = 0 |
| White rim around chips | BaseColor / MaskMap R | the two edges differ in width | one mask, one filter |
| Bolts look like holes, relief lit from the wrong side | Normal | green channel is DirectX | flip G |
| No relief in `clay` + sun | Normal | map missing, flat or too weak | bake the real slope, strength 1.0 |
| Glowing cracks | MaskMap A | smooth cavities | roughness +.1 to +.2 in cavities |
| Same dirt or noise everywhere | all | noise without cause | mask by curvature, AO, up-facing, height |
| Chalky, brighter than white paint | BaseColor | dielectric above .80 linear | lower it; p99 at most .87 linear |

## Numbers to compare with
- Paint sheen → roughness: matte .44+, eggshell .25-.35, satin .21-.27, semi-gloss .12-.21, gloss .07-.12.
- Library scans, mean roughness (std): painted .76 (.035), wood .57 (.027), concrete .90 (.018), leather .63 (.105).
  Authored by libraries, not measured: a guide, not a law.
- Dielectric colour .032-.80 linear (median). Old concrete .17-.30, tyre rubber .02, white paint .75-.85, fresh snow .81-.90.
- Metal colour, linear: iron .53, aluminium .91, copper .95 .64 .54, titanium .44 .40 .36.
- Uneven surfaces raised "looks real" votes from 27 to 77 % in one small study; more objects did not help. Fix the surface first.

## Limits
- These are Cycles pictures: they judge the maps, not the engine. The final verdict comes from a capture in the engine;
  there rough metal (r above .6) is darker and very smooth surfaces have brighter highlights than here.
- The sky is a plain gradient: polished metal looks empty in overcast. Judge it in the lamp picture.
- One texture set per run. An asset with several sets: assign the materials in the file and leave `--textures` out.
- No cut-out alpha, emission, detail map or height from the texture set. AO is only shown as a map, it does not darken the lit pictures.
- The denoiser can smooth noise-like detail. In doubt look at the map picture or raise `--samples` and `--seconds`.
- The macro has no balls. Its lights turn with the surface, so do not compare its brightness with the front view.

## Sources
- https://seblagarde.wordpress.com/2011/08/17/feeding-a-physical-based-lighting-mode/ (colour ranges)
- https://api.physicallybased.info/materials (metal and rubber colours)
- https://www.adobe.com/learn/substance-3d-designer/web/the-pbr-guide-part-2 (legal ranges, metal logic)
- https://github.com/Unity-Technologies/Graphics (MaskMap packing, URP against Blender)
- https://api.polyhaven.com (166 CC0 texture sets measured for roughness and colour life)
- https://techreports.cs.unc.edu/papers/03-031.pdf (surface unevenness and shadow softness)
