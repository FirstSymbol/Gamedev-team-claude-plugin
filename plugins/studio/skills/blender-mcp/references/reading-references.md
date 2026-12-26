# Reading a reference picture before modelling and texturing
Read when: a photo or painted reference must be turned into shape, scale, materials and light, and nobody gave you numbers.
Clean ortho views (front/side/top): use `ref_measure.py` instead (scripts-reference-tools.md). `<scripts>` = the scripts folder of blender-mcp.

Principle: your eyes name things (what it is, which material, why it is worn); the script measures things (colour, length, angle, period).
Write every value with its evidence: crop box, measured number, or the word "guess".

## Order
1. **Look at the whole.** Name the object, its parts, its materials and every hidden side. No numbers yet. Is it a real photo? A render or
   AI picture can show materials that cannot exist: find a real photo per material.
2. **Cut it up.** `view` with one region per material. Open `overview.png`, then each `region_X.png` one by one (stitched pictures are read worse).
   ```
   python <scripts>/ref_look.py view photo.jpg --region A=460,566,735,738 --region B=1170,441,1387,658 --out look
   ```
   `values.png` shows five greys: the big light and dark shapes your render has to match first.
3. **Scale.** Find one known size and its source. Two anchors that disagree by more than 5 % mean a wrong camera or a wrong anchor.
4. **Camera**, for any perspective photo: `cam_match.py` with 6 or more known points or two sets of parallel edges. Never judge shape before
   that: a silhouette under the wrong focal length reports errors that do not exist.
5. **Shape, big to small.** Big = 3-7 volumes that survive in a 64 px thumbnail; medium = parts, bevels, seams, about 3-20 % of the object;
   small = screws, chips, grain. Do not model the small before the big matches. Measure with `marks`.
6. **Light** before colour: you cannot judge a colour without knowing what lights it. `light`.
7. **Materials**, region by region: `measure`, then fill in the table below.
8. **Wear**, with a cause for each place. Then answer the questions at the end.

## Commands and how to read them
Every reading has `sure` (good, fair, low, none) and `why`. Build on good and fair. Low = second look or second method. None = write "unknown".

**marks**: sizes.
```
python <scripts>/ref_look.py marks photo.jpg --mark height=300,80,300,900 --mark lid=210,90,390,90 --length 300,80,300,900=240
python <scripts>/ref_look.py marks photo.jpg --camera cam.json --mark width=92,814,420,828:ground --mark height=420,828,420,600:up
```
- Without a camera only segments at the same distance and across the view compare. With a camera: `:ground` = both ends on the ground, `:up` = second end
  straight above the first. `low` with "not straight above" = the edge leans; mark another edge.

**light**: key light. Azimuth 0 = from behind the camera, + = from the right, 180 = from behind the object.
```
python <scripts>/ref_look.py light photo.jpg --camera cam.json --shadow "1138,667;1138,911;708,1059" --shadow "1506,645;1501,886;1107,1027" --penumbra 990,1015,990,1062
python <scripts>/ref_look.py light photo.jpg --camera cam.json --blockout rough.obj
```
- Prefer marks: tip of an edge; the ground point straight below it; the shadow of that tip. Two or three pairs. `marks_miss_px` over 6 = wrong foot.
- `--penumbra` crosses the edge of the first marked shadow at right angles, from even dark to even light. Read the result as a class, right to a factor
  of 2: under 5 degrees = hard (sun is 0.53), 5-20 = small softbox, over 20 = large softbox or overcast.
- `--blockout` is the fallback when no shadow tip is visible (10-40 s). With `fair` trust the azimuth to about 15 degrees, the elevation to about 25.

**measure**: values, colours, repeat.
```
python <scripts>/ref_look.py measure photo.jpg --region A=460,566,735,738 --neutral 105,609,376,778=0.18 --camera cam.json --blockout rough.obj --out look
```
- `values.stops`: light to dark range. `clipped_pct` over 5: the highlight has no colour or shape left, read them elsewhere.
- `palette.families`: linear colour and share. `cast: removed` = hue and saturation usable. **Brightness is not albedo** unless region and neutral
  face the light alike. Take brightness from a neighbour of known albedo in the same light, else from the material library.
- Several families on metal or gloss are reflections, not paints. Take the colour of a metal from the library, not from the picture.
- `repeat.mm` with a blockout = true spacing on the surface. Without one it is a lower limit: tilt shortens it.

| Finding | Cause | Fix |
|---|---|---|
| `cast: still in` | no neutral | mark a matte grey or white surface; else keep only the order of colours, not the values |
| neutral refused as clipped | card in glare or black | another neutral, another exposure |
| repeat none, "repeats only N times" | crop too short | longer region along the pattern, or count ribs by eye and divide the marked length |
| repeat none, "no clear repeat" | irregular detail, or finer than 6 px | correct for grain and blotches; for fine weave find a closer photo |
| light low, "confirm with shadow marks" | glossy or wrong blockout, several lights | shadow marks; if there is no shadow the light is large: say so |
| light and shading disagree | shadow from another lamp | follow the darkest shadow; note the second light as fill |
| camera refused, "solved for" | picture was resized | solve the camera on this very file |

## What to write down
- **Shape**: volumes as ratios to the height, then parts. **Scale**: anchor, mm, source. **Unknown**: hidden sides and the substitute chosen.
- **Light**: azimuth, elevation, class of softness, key to fill = (lit - shaded) / shaded in linear values on one material, tint of lit against shaded.
- **Materials**, one row per part:

| Column | How to get it |
|---|---|
| layers, base to top | what shows where the top is gone: metal, primer, paint, dirt |
| metal yes / no | metal: coloured reflections, no diffuse body, dark where the surroundings are dark. Paint on metal, rust and dirt are **not** metal |
| colour | `palette`, brightness checked against the library |
| roughness | from the reflection of an edge: sharp under 0.15; readable but soft 0.15-0.35; only a gradient 0.35-0.6; nothing over 0.6 (rough guide). No highlight in the picture = "unknown", take the library value |
| roughness spread | read clean, worn and dirty places separately: three values matter more than one average |
| detail | spacing in mm, and who carries it: geometry, normal map, or roughness only |

  Check roughness with a ladder: render the same shape in the found light at 0.1, 0.3, 0.5, 0.7, 0.9, show it beside the crop as separate pictures, then
  refine inside the best bracket.
- **Wear**, one row per place: place, cause (hand, foot, rain, sun, impact, heat, gravity), direction, what changes (colour, roughness, height).
  Impact sits on outer edges and corners, hands polish grips, dirt stays in recesses, water runs down. No cause = no wear.

## Questions that catch wrong guesses
- Would this colour be the same in the shaded part of the same material? If not, light is baked into it.
- Is the dark area dark paint, shadow, or metal that reflects something dark?
- Is it smooth, or is the photo blurred, denoised or enlarged? Compare a sharp edge nearby.
- Does the size of the detail fit a hand, a tool, a sheet, a brick? Work it out in mm.
- Which one picture proves this side? If none, is it listed as unknown?
- Left and right: say "smaller x", not "the object's left".
- Counting: list the position of each item, tile by tile, then count the list.
- Judging A against B: ask twice with the order swapped, keep only answers that agree. Show 2-4 pictures at a time, always with the reference.
- Comparing render and photo: compare each material region (mean colour, contrast, spacing), not pixel by pixel; blur wins on pixel scores.

## Limits
- The script does not estimate roughness, metal, wear share or true albedo: these stay your judgement, by the rules above.
- A photo carries its own white balance and tone curve: colours and light strengths are ratios, never kelvin or lux.
- Lens distortion is not modelled; keep marks away from the corners of wide shots.
- Web photos are for looking and measuring. Do not project them into shipped textures without a licence.

Test: `python tests/test_ref_look.py`.

## Sources
- https://platform.claude.com/docs/en/build-with-claude/vision (picture sizes, weak spots), https://platform.claude.com/cookbook/multimodal-crop-tool (crops)
- https://arxiv.org/abs/2509.11548 (stitching, grids, marks), https://arxiv.org/abs/2606.18451 (order bias), https://arxiv.org/abs/2606.20364 (picture count)
- https://arxiv.org/abs/2404.12390 (vision models confuse albedo and shading), https://arxiv.org/abs/2510.26865 (reading scales)
- https://arxiv.org/abs/2207.13686 (pixel metrics and shifts), https://nssdc.gsfc.nasa.gov/planetary/factsheet/sunfact.html (size of the sun)
- https://seblagarde.wordpress.com (Moving Frostbite to PBR: light and material values), https://80.lv (artist breakdowns)
