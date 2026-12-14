# Directions

## A Lantern Tide - Soft painted island where one warm lantern carries the night.
- References (3 real works/artists, what to take from each):
  - Spirited Away (Studio Ghibli): layered atmospheric depth, cozy houses against a vast sky. Take the soft haze between planes.
  - The Legend of Zelda: The Wind Waker (Nintendo): stylised cel shading on small islands. Take readable island silhouettes from distance.
  - Journey (thatgamecompany): one warm light in a dark landscape. Take the rule that warm is the only important value at night.
- Shape language: rounded organic forms, slopes under 30 degrees, no sharp rock edges; trees as simple two- or three-clump blobs; lanterns are the only round-glowing forms.
- Palette (5 hex + area %): day sky #9FD8E6 30%, sea #2E8FA3 20%, sand #F2DFB0 15%, foliage #6DAE6A 25%, lantern accent #FFB347 10%. Night: sky and sea drop to value 20 or below; the lantern accent stays the only warm mass.
- Materials / rendering recipe: 3-step toon ramp, flat albedo, one fog layer (density x2 at night), one point light per lantern; no coloured rim light on characters; target 60 fps on a mid-range phone.
- Motion personality: slow and breathing. Foliage sway 4-6 s cycles; lantern flicker at 1 Hz with 5 percent amplitude; the sea moves less than the trees.
- Signature detail: at dusk, small spirit lights appear along the paths and lead the player to the lantern.
- Risk: the warm accent can look like a generic "cozy" trope and flatten at night if other lights are added. Check value in grayscale: lantern must be the brightest mass at night.

## B Salt Dusk - Gouache-muted pastel island that turns cool and quiet at night.
- References (3 real works/artists, what to take from each):
  - Moomin books (Tove Jansson): cozy isolated island life with a gentle unease. Take the mood of small houses under big weather.
  - Gris (Nomada Studio): palette shifts that carry the emotion of the scene. Take the rule that each zone owns one colour family.
  - Monument Valley (ustwo): flat geometric shapes and minimal layout. Take the discipline of few shapes per screen.
- Shape language: flat planes, hard-edged geometric islets, simple architecture with triangular roofs; circles only for lamps and moon.
- Palette (5 hex + area %): cream #F6E7D8 25%, sage #A7C4B5 25%, peach #E9A87C 15%, slate sea #3F5F6B 25%, night ink #1E2A36 10%. Night: cream and sage shift to slate values; peach is the only lamp colour.
- Materials / rendering recipe: flat albedo, no specular; 512 px painted texture multiplied at 10 percent opacity; night is a blue-grey hue shift with peach emissive lamps; one directional light.
- Motion personality: stepwise and deliberate. Props tick like stop-motion at 12 fps feel; characters idle slowly; eerie comes from stillness: one in three ambient sway cycles is missing at night.
- Signature detail: the island's shadow crosses the sea as one clean silhouette at dusk.
- Risk: flat style can read empty in open exploration. Needs a dense set of scale props per zone, or the island feels like a diagram.

## C Tidewood - Chunky diorama island with bioluminescent nights.
- References (3 real works/artists, what to take from each):
  - Animal Crossing: New Horizons (Nintendo): chunky readable props and a daily loop. Take the prop-first readability.
  - Ori and the Blind Forest (Moon Studios): glow lighting in a dark forest. Take the rule that light marks the path.
  - Abzu (Giant Squid): scale and eerie open water. Take the sense of a vast, quiet sea at night.
- Shape language: chunky blocks with 2 cm bevelled edges, tall spire trees, round shell-like rocks; glow sources are always small and round.
- Palette (5 hex + area %): mint lagoon #7CC6A4 25%, driftwood #C9A27A 20%, sand #F3D9A4 20%, deep pine #3D7A6E 20%, bioglow cyan #5CE1E6 15% (night accent, reads on day as water highlights).
- Materials / rendering recipe: vertex-coloured low poly, one ambient plus one directional light; bioglow is emissive with bloom threshold capped; about 2 draw calls per island cluster; scene budget 150k tris.
- Motion personality: bouncy squash-and-stretch on critters, wind particles; at night the glow pulses at 0.5 Hz.
- Signature detail: the tide rolls in at dusk and reveals glowing tidepools that lead to a small shrine.
- Risk: bloom and glow can wash out UI and overload mobile GPUs. Cap bloom, test on device, keep UI outside the bloom pass.

# Pick
A Lantern Tide. One warm value carries the whole day-to-night contrast, so the rule is simple to hold across assets and cheapest to render on mobile. B risks feeling empty in open exploration, and C's glow budget is a risk for mobile. Keep C's bioglow idea as an optional later accent.
