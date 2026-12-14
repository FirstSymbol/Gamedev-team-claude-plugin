# Directions

## A Tachy-Stalk - tall, four-legged sensor hunter that tracks by a single lens
- References (3 real works/artists, what to take from each):
  - Ghost in the Shell (1995), Tachikoma walkers by Production I.G: a cheerful, AI-driven walker read by its head and leg joints alone.
  - Simon Stalenhag, Tales from the Loop (2014): scale against landscape; a machine reads as huge at distance and small up close.
  - H.R. Giger, Alien (1979) creature/machinery work: hard-organic ribbing on a mechanical frame (use only the structural idea, not organic flesh).
- Shape language: narrow vertical wedge; shoulder height 1.6 m, full stretch 2.4 m; legs 4 with reversed knees; one 0.22 m sensor pod on a 0.35 m neck; no flat faces; sharp chamfers only on the head.
- Palette (5 hex + area %): #1B1F24 45% (gunmetal body) | #5A5F66 20% (steel plates) | #0B0D10 15% (void joints) | #8C4A2F 15% (oxidised rust trim) | #E8A33D 5% (amber sensor lens). Total 100%.
- Materials / rendering recipe: metal plates metallic 1.0, roughness 0.35-0.55; rust trim metallic 0.2, roughness 0.8; joints metallic 0.6, roughness 0.3; lens emissive 8-12 (Unity HDR), no bloom above 0.5 intensity; AO bake on body only.
- Motion personality: patient, probing. Idle head sweep 90 deg over 120 frames at 30 fps; walk 4-beat cycle 36 frames; a freeze-and-lock telegraph of 12 frames before a lunge.
- Signature detail (the one thing people remember): the amber lens that pulses slower when it sees the player and snaps to full brightness at the moment of lock.
- Risk: thin legs under 2.4 m height may look weak; cap leg radius at 0.09 m and verify under mass in the proxy test (verify: in-engine proxy round). Dark gunmetal may vanish in dark levels; the amber lens must carry the read.

## B Strider Crawl - low, six-legged carapace bruiser that splits open to attack
- References (3 real works/artists, what to take from each):
  - Valve, Half-Life 2 (2004), Strider: tripod gait with heavy legs and a mass-forward read.
  - Jakub Rozalski, 1920+ (2015 onward) paintings: heavy armoured machines with worn paint and gap-lit seams.
  - Syd Mead, Aliens (1986) vehicle concepts: wide stance, plate-based silhouette, readable from a distance.
- Shape language: wide flat body; 1.1 m height, 2.8 m span; six legs in two triads; shell plates that hinge open on 0.25 s to show a red core; no sharp points above body line.
- Palette (5 hex + area %): #2A2622 40% (carbon body) | #6B5E4E 25% (oxide tan plates) | #3C4A4F 20% (teal-grey undercarriage) | #0F0E0D 10% (black seams) | #B3261E 5% (warning red core). Total 100%.
- Materials / rendering recipe: body metallic 0.7, roughness 0.5 with grime mask; seams unlit black; red core emissive 4-6 pulsing only when open; keep max 2 texture sets to hold the budget (verify: technical-artist budget sign-off).
- Motion personality: heavy, deliberate, then violent. Walk triad-gait 48-frame cycle; shell open 7 frames (0.25 s at 30 fps), hold 20 frames, close 10 frames.
- Signature detail (the one thing people remember): the plates splitting open like a clamshell to reveal the glowing red core as its attack starts.
- Risk: six legs with a wide body are costly for IK and foot-plant; limit to 3 IK chains active at once and test the gait speed against the walk cycle (verify: Froude scaling in the creature spec). Splitting plates may clip the legs during open.

## C Veil Drone - segmented, wall-climbing scout that skitters and goes still
- References (3 real works/artists, what to take from each):
  - H.R. Giger, Alien (1979) biomechanics: the spine-like segmented structure, used only for its hard, bony segmentation.
  - Syd Mead, Blade Runner (1982) drone and vehicle designs: a cool, cold palette and clean forms.
  - Ghost in the Shell (1995) Tachikoma: an AI-driven unit whose motion reads as curious rather than aggressive.
- Shape language: dark segmented tail of 7 rings, each 0.15 m, tapering from 0.25 m to 0.06 m; body 0.5 m wide; no legs, six tip claws that grip walls; overall length 1.9 m.
- Palette (5 hex + area %): #101418 35% (void body) | #5B3A29 25% (oxidised segment rings) | #3E5563 25% (cold steel panels) | #C7D6DE 10% (cold white highlight) | #7FE7D8 5% (cyan scanner). Total 100%.
- Materials / rendering recipe: body metallic 0.5, roughness 0.45; rings metallic 0.1, roughness 0.85; scanner emissive 6-10 cyan; cold white highlights on edges only, no full-face emissive.
- Motion personality: skittering, curious, then frozen. Tail sway 60-frame cycle, claw grip 4-frame snap, a 90-frame stillness hold before a dash.
- Signature detail (the one thing people remember): the segmented tail that rolls one ring at a time when it turns, reading as watchful.
- Risk: 7 tail segments need a chain of bones with pivots, which may cost in-engine time. Limit to 8 bones and check the wall-climb with a NavMesh proxy (verify: unity-developer proxy test). Cyan scanner may read as a UI element; test against HUD colours.

# Pick
A (Tachy-Stalk). It has the strongest read at distance (tall silhouette plus one amber lens), the simplest animation (rigid plates on pivots, about 24 bones, 4 legs), and clear reads in black fill. Risk is manageable with a leg-radius cap and a proxy test; B and C cost more rig and budget.
