# Directions
## A Paper Lantern Isle - hand-painted gouache island that flips to an ink-and-lantern night
- References (3 real works/artists, what to take from each): The Legend of Zelda: The Wind Waker (flat-lit cel shapes, expressive sea and clouds); Hayao Miyazaki / Studio Ghibli background paintings (soft painted foliage, warm light, quiet dread in dusk scenes); Tove Jansson's Moomin illustrations (rounded friendly forms with lonely, melancholic night mood).
- Shape language: Rounded, chunky, slightly leaning silhouettes by day (huts, palms, rocks, 1:1.3 height to width). At night the same shapes get taller, thinner shadows (shadow length x2.5) and negative-space eyes in the trees, with no change to the geometry.
- Palette (5 hex + area %): #F2D79B sand 25%; #6FB58A foliage 30%; #4FA3B8 shallow sea 25%; #2B2A52 night indigo 15% (replaces the sea and foliage mid-tones at night); #FFC85A lantern glow 5%.
- Materials / rendering recipe: Unlit/toon ramp (3 bands), painterly paper-grain overlay at 8% opacity, hand-painted textures at 512px per prop, soft outline in a darker hue of the fill (not black), 1.5px at 1080p. Night: fog 40%, value range compressed to 10-60%, light only from lanterns (warm point, radius 6m).
- Motion personality: Bouncy, squash-and-stretch by day (0.4s settle). At night motion slows to about 70% speed and objects hold a beat too long. Wind sway on 2s sine by day, irregular stalls at night.
- Signature detail (the one thing people remember): Lanterns that you light by day get seen from across the sea at night. In the dark the unlit shapes slowly turn to face you.
- Risk: Painterly look is expensive in hand-made textures, and the day-to-night swap can read as a simple filter if the shapes do not change.

## B Low-Poly Tidepool Noir - faceted miniature diorama, saturated candy day and bioluminescent night
- References (3 real works/artists, what to take from each): Monument Valley (clean geometry, a limited palette per scene); Abzu (readable sea life, light shafts, calm color); Firewatch (a gradient sky as the main mood driver, with flat color shapes).
- Shape language: Faceted low-poly with 6-8 sided trunks, triangle-dominant rocks, a hard horizon line. Night adds sharp spiky silhouettes (crystals, bones of driftwood) of the same polygon count.
- Palette (5 hex + area %): #FFE08A sun sand 20%; #3DBE9A lagoon 30%; #FF7B6B coral accent 10%; #0E1B3D deep night 30%; #3CF2D0 bioluminescence 10%.
- Materials / rendering recipe: Flat shaded vertex color, no textures, one directional light plus a gradient sky skybox, SSAO light, water as scrolling emissive faceted plane. Night: emissive-only accents, bloom threshold 0.8, vignette 25%.
- Motion personality: Precise and floaty. Eased 0.6s transitions, slow drifting particles, crisp snap on interaction. At night the particles move against the wind.
- Signature detail (the one thing people remember): Footsteps in the wet sand leave glowing prints at night that fade over 20s, so you can see your own trail.
- Risk: Low-poly is a crowded market, so it can look generic. Bloom and emissive look can clash with a cozy mood at night.

## C Storybook Linocut - warm block-print island that darkens into a two-color woodcut
- References (3 real works/artists, what to take from each): Hokusai's The Great Wave and Japanese woodblock prints (bold outline, flat color fields); Kamome Shirahama and children's picture-book illustration (warm texture, simple forms); Return of the Obra Dinn (strict limited palette and dithered night rendering).
- Shape language: Thick-thin outlined silhouettes, stamped repeated leaf and wave motifs, strong horizontal stripes for sea. Night reduces everything to big black shapes with carved white highlights.
- Palette (5 hex + area %): #F4E6C8 paper cream 30%; #D9694A terracotta 15%; #3E7C6B pine 25%; #1D3557 ink blue 25%; #E8E1D0 moon white 5%.
- Materials / rendering recipe: Post-process posterize to 5 values, paper texture and ink misregistration (1-2px offset), hatching in shadow via screen-space texture. Night: switch to 2-ink palette (ink blue plus cream), hatch density x2, no smooth gradients.
- Motion personality: Stop-motion at 12 fps for foliage and water, characters at 24 fps. Night drops everything to 8 fps so it feels like a flicker.
- Signature detail (the one thing people remember): At night, the island map you carried by day re-prints itself with new carved marks showing things that were not there before.
- Risk: Posterize and hatch shaders need real performance and readability testing, and low-contrast dark areas can hurt gameplay readability on mobile.

# Pick
A. It carries both moods through the same shapes with the least rendering risk, and the warm lantern is a gameplay-linked hook (a pull toward the lights). It also allows reuse of one asset set for day and night. Prove it first with one day and one night capture of the same camera angle, reviewed at gameplay size and in grayscale.
