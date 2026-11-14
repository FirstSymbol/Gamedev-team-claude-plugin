# Genre and setting playbooks
Read when: starting a room/zone family in a given genre, setting or camera; pick the matching block
and copy its rules into spec §2, §5, §7, §8. The project style guide overrides every default here.

## Quick matrix (starting defaults)
| Setting | Value key | Palette | Light | Dressing density | Main pitfall |
|---|---|---|---|---|---|
| Horror / tension | low key, 8:1+ off-path | desaturated, one threat hue | 1-few sources, pools | sparse, implied absence | unplayable darkness |
| Sci-fi industrial | mid key | neutral greys + coded accents | practicals, emissive panels | high on service walls | greeble noise |
| Fantasy | mid-high key | regional, earthy + one magic hue | sun/fire, warm vs cool | culture kits | theme-park generic |
| Urban | mid key | district-coded | street lamps, windows, signs | highest at street level | flat repeated facades |
| Nature / terrain | sky-driven | biome-coded | sun + sky + fog | ecological gradients | uniform scatter |
| Mobile / top-down | mid-high key | high local contrast on props | baked, vertex colour | clusters on top faces | floor noise |

## Horror / tension
- Fear = uncertainty: withhold information (dog-legs, half-open doors, occluded corners); show,
  then hide, the threat route (End of Abyss, 80.lv).
- Light with one or a few sources and a custom ambient level so parts stay dark; dust/fog particles
  sell volume (same source). Light is currency: safe rooms warm, lit, enclosed; threat zones cold.
- Darkness never on the critical path or interaction slots: keep readability rules
  (readability-mood) and a minimum floor luma on paths; balance visibility vs dread every room.
- Silhouettes against lit backgrounds beat detail in the dark; top light leaving eyes in shadow
  unsettles faces/statues.
- Tension curve: alternate dread and relief zones; tag each zone in spec §8 (tension/relief/reveal).
- Implied absence (empty coats, wet footprints, a door left open) over gore; content limits per the
  project's compliance notes; flicker within photosensitivity limits.

## Sci-fi industrial
- Function justifies form: each element answers how it arrived, is maintained, where power, cables,
  access and doors go (Kislitsin, 80.lv 2025). Greebles go where systems live (service walls,
  ceilings, machinery), never as random panel noise.
- Build from real industrial references, then exaggerate (Hillman, 80.lv 2020); trims early - a good
  trim sheet tells you how little to model; decals carry signage and break kit repetition.
- Scale cues at the base of big structures: handrails, ladders, doors, stairs, maintenance hatches.
- Colour coding consistent per system (fluid, power, data, hazard); hazard stripes only on real
  hazards and never in a reserved gameplay hue.
- Clean vs worn: maintenance level is a story fact (in use, neglected, abandoned) - wear follows it
  (worldbuilding-wear-scale).

## Fantasy
- Believability, not realism: weather, local biome and history decide how a place looks; each region
  has its own palette and vegetation; culture kits (fishing village, monastery, slum) hint at past
  events (Diablo IV quarterly update, 2022).
- Materials from local geology and flora: walls built from the stone of the nearby cliffs; timber
  where forests are; imported materials only for the rich or sacred.
- Age layering: old foundations, newer upper floors, visible repairs in different stone/timber.
- Magic light gets the reserved hue and a motivated source (rune, crystal, ritual); never on dressing.
- Avoid generic tavern clutter: every prop list answers who lives here and what they produce.

## Urban
- Districts differ by era, wealth and function (facade kit, materials, signage density); orientation
  elements (paths, edges, districts, nodes, landmarks) → `studio:level-designer` (layout-and-flow).
- Detail is densest at street level (0-4 m: shopfronts, doors, street furniture, signage, litter);
  upper floors repeat with variation in windows, AC units, balconies, laundry, damage.
- Street furniture follows rules: lamp posts at regular spacing, bins near benches and stops,
  bollards at crossings, drains at kerbs; traffic wear at crossings, junctions and doorways.
- Signage and graffiti: fictional brands, reachable heights (heuristic: graffiti at 0.5-2.5 m unless
  a story explains the climb), localisable decals.
- Break facade repetition with light (lit/unlit windows), awnings, damage and props, not new modules.

## Nature, foliage and terrain
- Ecology drives placement: density maps per layer with ecotopes deciding asset types, colour,
  weather, effects, sound, wildlife (Horizon Zero Dawn, van Muijden, GDC 2017 slides). Artists paint rules and masks; the system places. Spec rules, not hand scatter.
- Placement rules per species: slope, altitude, moisture/near water, shade, distance from paths;
  three height layers (ground cover, shrubs, canopy) with gradients, not hard biome borders.
- Cluster species (groups of 3-7 with a dominant), leave clearings; keep paths, sightlines and cover
  free of blocking foliage; grass never hides interactables or enemies.
- Rocks share one family per biome and sink into terrain with blend/dirt at the base; no floating.
- Wind, birds, particles as guidance and life (Ghost of Tsushima guiding wind, GDC 2021).
- Terrain layers, foliage overdraw and tree LOD/billboards are cost items → technical-artist.

## Stylized vs realistic
| Aspect | Realistic | Stylized (Kim Aava, 80.lv 2017) |
|---|---|---|
| Silhouette | organic, uneven | simplified, straighter |
| Medium/small detail | many fine breaks | fewer, enlarged, exaggerated |
| Microsurface | layered, noisy roughness | large shapes, few bumps, no noise |
| Albedo | flat, light from engine | may hold painted highlights/shadows |
| Inputs | albedo, normal, roughness/gloss, AO | often colour only, no normal map |
- Both: curvature dirt in crevices at low strength (~5 %); drop details that do not survive the
  read distance (silhouette carries the object).
- Never mix styles in one frame without shared rules for materials, lighting and proportions.

## Mobile and top-down / isometric cameras
- Fixed camera: detail is added or removed for the known view; foreground pieces may frame the play
  space without blocking it; silhouette the player area (Diablo IV, 2022).
- The floor is the main canvas: low-contrast floor patterns, high-contrast props and edges; top
  faces carry wear and detail, vertical walls less.
- Occluding walls: cutaway, fade or low walls toward the camera (technical-artist implements).
- Judge captures at the real pitch, zoom and device resolution; minimum read size of interactables in
  screen pixels comes from ux-ui-designer/art-director.
- Lighting mostly baked and vertex colour; few realtime lights; fog and post per technical-artist tier.

## Sources
- https://80.lv/articles/end-of-abyss-devs-explain-how-they-made-top-down-horror-feel-unsettling
- https://gdcvault.com/play/1029307/Shape-and-Shadow-Creating-Horror (Callisto Protocol art/lighting, GDC 2023)
- https://80.lv/articles/3d-environment-artist-on-what-makes-environments-believable/ (Kislitsin, 2025)
- https://80.lv/articles/designing-sci-fi-environments-workflow-tips (Hillman, 2020)
- https://news.blizzard.com/en-us/article/23788294/diablo-iv-quarterly-updatemarch-2022
- https://www.guerrilla-games.com/media/News/Files/GDC2017_VanMuijden_GPUBasedProceduralPlacementInHorizonZeroDawn.pdf (GDC 2017 slides)
- https://80.lv/articles/realistic-vs-stylized-technique-overview/ (2017)
- https://gdconf.com/news/see-how-ghost-tsushima%E2%80%99s-guiding-wind-came-life-gdc-2021 (Rockenbeck, 2021)
