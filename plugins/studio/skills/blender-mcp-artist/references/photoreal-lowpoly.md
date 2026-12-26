# Photoreal look on low and mid poly: where the realism comes from
Read when: the brief says realistic / photoreal / "like the photo", an asset looks like plastic or CG, or somebody
wants to add polygons to make it look better.

Realism here is made of true sizes, a clean bake, materials with causes, and light. Polygons only draw the outline.

## Order of work (each step has a script and a gate)
1. Read the reference: parts, sizes in mm, material and sheen per part, wear and what caused it, light
   (`studio:blender-mcp` reading-references.md). No reference → get one before texturing, not after.
2. Low: triangles only for the outline, holes, curves seen as outline, edges near the camera. Flat faces get none.
3. UV: every hard edge on a seam, texel density from the nearest view (table below).
4. `bake_set.py` → `bake_check.py`: `ok` true, then look at the sheet. Texturing a bad bake wastes the round.
5. `cc0_fetch.py --search` → open the thumbnail sheet → `--get` the scan whose real size covers the largest face.
6. `surface_author.py`: one spec, one material per part, wear from causes.
7. `pbr_check.py --set ... --bake ...`: 0 FAIL; every WARN answered in one line.
8. `look_shots.py`: soft light, grazing light, dark room, macro. Judge by look-shots.md, change ONE thing, repeat.
Stop after 3 rounds without a named improvement: the cause is upstream (reference, form, bake), not the texture.

## Where triangles go
- Sides of a round outline: `n = ceil(pi / acos(1 - e/R))`, R = radius on screen in px, e = 0.5 px hero, 1 px normal:
  R 25 → 16 / 12, R 50 → 23 / 16, R 100 → 32 / 23, R 200 → 45 / 32.
- No razor edges. Bevel at least 1.5 px wide at the nearest camera: 0.8 mm at 0.5 m, 1.6 mm at 1 m, 3.2 mm at 2 m
  (1080p, 60 degrees vertical). In a bake the rounded edge needs 2-3 texels.
- Depth the camera can see from the side (recess deeper than about 4 px, handles, big bolts on the outline) is
  geometry; `bake_check.py` calls it `parallax`.
- Unique bake or tiling? Longest side in m x needed px/m over 4096 → tiling material + trim + decals with weighted
  normals, no bake. Close, handled, organic or damaged → bake. Mostly flat with bolts and labels → mesh decals.

## Texel density from distance
`px_per_m = screen_height / (2 * d * tan(vfov / 2))`, 1080p and 60 degrees vertical:
0.3 m → 3118, 0.5 m → 1871, 1 m → 935, 2 m → 468, 5 m → 187. Neighbours in one view differ by at most 2x.
A feature thinner than two texels must not be drawn as noise: it goes into roughness or a tiling detail map
(`surface_author.py` does that by itself).

## Materials: numbers that decide
| Thing | Value |
|---|---|
| Metal | 0 or 1. Paint, rust, dirt, oxide, blued or anodised steel = 0 |
| Metal colour (linear) | iron .53, steel .56, aluminium .91, brass .91 .78 .42, copper .95 .64 .54 |
| Dielectric colour (linear) | rubber .023, black plastic .05, old concrete .17-.30, wood .1-.3, white paint .75-.85; never under .01 or over .87 |
| Sheen → roughness | matte .55, eggshell .33, satin .25, semi-gloss .18, gloss .10 (worn or orange-peel paint +.05-.10) |
| Roughness life inside one clean material | std .02-.06; under .004 it reads as CG |
| Colour life | .05-.2 stops spread over 3-1000 mm, never one noise at one scale |
- Real scans are calm. Big contrast needs a cause: wear on convex edges, dirt in concave rims, dust on top,
  streaks below joints, polish where hands go. Even noise on everything is the plainest sign of a script.
- Roughness is not the inverted colour. Stains darken without changing gloss, touch changes gloss without colour.
- Paint chips sit on edges and raised parts, show a primer rim, then bare metal. On flat faces they come in clusters.
- Colour never contains light or AO: AO goes into MaskMap G.
- Uneven surface and soft shadow edges are the two cues with experimental proof (Rademacher: "real" votes 27 → 77 %
  with uneven surfaces, 38 → 72 % with a 1.5 degree penumbra). More objects and more shapes did not help.

## Why it still looks CG: look in this order
| Sign | Cause | Fix |
|---|---|---|
| Plastic all over | one roughness value, no fine colour change | scan at true size, `amount` .5-.8 |
| Soapy up close | one tint with big soft stains and no fine pattern (measured: stains 12, fine detail 1.5 of 255); a longer render changes nothing | a scan or fine map whose weave, grain or pores show at the closest camera: crop at 100 % and look |
| Toy, wrong size | scale of the pattern | set `size_mm` from the scan, measure one known feature (bolt, plank, brick) |
| Confetti chips | chips not tied to edges | lower `chips`, check the curvature map |
| Dirty everywhere | grime film too strong | `state` one step down; dirt only where rain and hands do not reach |
| Glowing cracks | cavities smooth | grime and AO there; smoothness low in cavities |
| Razor outline | no bevel | bevel width by the rule above |
| Floats | no contact | penetrate or touch the ground, dirt at the contact line, contact shadow |
| Copies | same mesh, same yaw, same texture offset | rotate, mirror, second state |
| Good in Blender, dull in Unity | import settings, no reflections | technical-artist look-parity.md |

## Rooms
**First, one line per object, small ones too.** No line, no modelling. This is where scenes are won: people forgive a wall and
see the bracket, the bulb and the box.
| Object | Made of, how | Parts it needs to work | Held by | Used, aged by | So it shows |
|---|---|---|---|---|---|
| pipe bracket | bent flat steel | plate, strap round the pipe, bolts | anchors in the wall | damp | rust, bolt heads, dust on top |
| old bottle | glass 3 mm | neck ring, dent in the foot, label | stands | years of dust | see-through, dusty shoulder, torn label |
| filament lamp | thin CLEAR glass | screw cap, stem, 2 wires, filament | socket in an enamelled shade | heat, dust | filament, white inside of the shade |
| wall switch | cast box | plate, lid, 4 screws, knob, cable gland | screws, pipe | hands | worn knob edge, dirt round the lid |
| carton | board 4 mm | flaps, tape, label | stands | damp floor | bulged walls, soft corners, stain from below |
| window opening | brick, 2 cm plaster | reveal, mortar round the frame, sill | is the wall | frost, knocks | broken edge, brick on the reveal, rubble on the sill |

Then ask of the whole list: same year, same place, same damage? What is broken next to it must have fallen somewhere.

Worked example: a workshop corner, 374 objects, 94,000 triangles, 6 CC0 scans, one sky picture. What made it real:
1. Big faces first: wall, floor, wood from scans at TRUE size (UVs in metres / `size_mm`). Flat quads are enough in the middle.
2. **Where a scan ends, the shape must agree with it.** If the picture has lost 3 cm of plaster, the edge has lost them too. A ruler-straight
   edge or a clean white reveal turns the wall into wallpaper. Openings, corners, broken floors:
   - carry the scan round the corner: UV = distance along the surface, so both sides read the same height at the same place;
   - **a masonry corner is never a line.** Light changes exactly there (sun on the reveal, shade on the wall), so a knife edge shows as a seam even
     when the picture runs on. One skin goes round: rays that turn with the corner, sunk by the scan's height at the same UV (up to 26 mm),
     radius 10-20 mm on plaster, 5-10 on brick, 20-40 where it broke off, the edge wanders 5 mm, normals taken from the dense version;
   - no change of material ON the edge: sand, cement and soot start 3-10 cm away and end in a mask;
   - 0.2 m wide, 7 mm grid, then decimated: 9,000 triangles for a 1.1 m window. The rest of the wall stays flat;
   - chips on the edge in groups: long whole stretches, a few losses of 1-3 cm. An even rhythm looks bitten;
   - mortar between reveal and frame, rubble on the sill and on the floor below.
3. **A curve has no corners at the nearest planned view.** Outline within 0.4 px: a full circle needs 3.5 x root(radius in px) segments
   (a drum 157 px wide per radius: 44; a bend every 8 degrees). A handle is a bent rod or strap with a grip and feet, not three boxes.
4. **No detail twice.** Lay two more copies of the wall scan (turned 180 degrees at .86, mirrored at 1.12) in patches of about a metre, mixed by height;
   turn the slopes of the normal map with the copy; take the colour out of landmark spots. One beam is one board of the wood scan, never a
   floor with joints; neighbours use different boards; sawn ends get rings.
5. **Everything is held and works.** Boards rest on the rim, books on the box, the vice hangs over the front edge so that its bar can turn, the
   cord enters through a gland, pipes go through the floor in mortar, straps hold every metre of pipe. Somebody works here: 4-5 tools.
6. One strong light through a real opening, a weak cool sky, a weak bounce. Sun angle 0.5-1 degree (the real sun has 0.53). Outside there is
   something pale and soft (trees, a wall), and dirt sits at the foot of the pane, not in clouds.
7. Value: check the scan. The floor scan was .09 linear, too dark for dusty concrete, and went up to .22. Black rubber needs .006 to stay black in sun.
8. Contact layer by position: dirt rises 0.1-0.5 m up the walls, a low heap of dust runs along them, dust lies on faces that look up, flat pieces
   and crumbs lie under damaged plaster. Oil has an edge of 3-10 mm and drops round it; a soft dark cloud reads as airbrush.
9. Slow colour change over 1-2 m on every tiling surface (multiply .6-1.0, strength about a third).
10. Nothing exactly straight: boards 0.1-0.5 degrees, crates 5-20, gaps of 2-5 mm that differ. No two tins alike: label, handle, height, colour.
11. Small metal parts: a large scan gives them one flat colour. Give them edge wear, rust round it, dirt in the corners (`surface_author.py` layers).
    Primer under dark paint is dark: light primer draws a white outline. Zinc varies in gloss, not in colour.
12. Haze: density .02 washed the picture out, .007 was enough.

Gate before anybody sees the picture:
1. `scene_check.py --picture render.png` 0 FAIL, every WARN looked at. It finds missing surfaces, plain boxes, opaque glass, scans that end on a
   ruler line, curves with corners and things that touch nothing. It named 8 of the 9 things the owner had marked by eye in two rounds.
2. It cannot see a picture that repeats, camouflage noise, a wrong logic or an empty view. So cut the render into 2x crops of EVERY region and give
   them to fresh readers, one lens each: shape, surface, light, logic. On a render that had passed point 1 they found 30 flaws, 13 seen at once.
In the engine points 4, 8, 9 and 11 are baked maps, vertex colours or decals: Blender node layers do not travel.

## Limits
- Procedural layers do not replace a scan for concrete, bark, leather, wood and stone: those presets ask for one.
- Skin, eyes and hair need their own shaders: not covered here.
- Passed checks are the floor. Keep one round only for looks: light, wear, small things people left behind. Opus 5.6 keeps
  visual work simple unless the brief asks for more, so the brief says it.
- A texture set cannot fix proportions. Compare the grey model with the reference first.

## Sources
- https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 (visual work stays simple unless asked)
- https://techreports.cs.unc.edu/papers/03-031.pdf (Rademacher 2002: which cues make pictures look real; small tests, simple shapes)
- https://marmoset.co/posts/toolbag-baking-tutorial/ (cage, skew, hard edges)
- http://wiki.polycount.com/wiki/Normal_Map_Technical_Details ; http://wiki.polycount.com/wiki/Edge_padding
- https://physicallybased.info/ ; https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@17.0/manual/lit-shader.html
- https://api.polyhaven.com/ (CC0 scans with real sizes; 166 sets measured for the roughness and colour ranges)
- https://media.gdcvault.com/gdc2015/presentations/Olsen_Morten_TheUltimateTrim.pdf (trim bevels)
