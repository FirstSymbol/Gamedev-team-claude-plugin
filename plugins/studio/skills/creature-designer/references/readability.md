# Silhouette readability, horror that stays readable, content limits
Read when: shaping the silhouette, choosing threat cues, or checking a design for unwanted readings.

## Readability tests (the brief's tests override these starting values)
- Black-fill silhouette at the gameplay read distance (brief; e.g. 15 m for a first-person shooter),
  4 sides + 3/4, at 1080p and the game FOV: must read as "not a player" among a full squad, and its
  class (boss/elite/minion) must be clear.
- Measure, do not eyeball: render captures (e.g. Blender MCP `look` in solid shading at the distance)
  plus a silhouette script - connected components ≥ 40 px, holes, IoU with a scaled player silhouette.
- Starting thresholds: IoU with the player silhouette ≤ ~0.55-0.6; protrusions breaking the outline
  ≥ 15 % of height; gaps between parts ≥ 6 px at the read distance; one unique idle motion signature
  (breath ~0.3 Hz, sway, slide without steps) readable at that distance.
- Size cue: height/width stated as ratios to the player.
- Value and colour after shape: glow marks threat level and weak point; never let glow form a face.
- Negative space (holes between parts) is the cheapest way to make a mass read as a creature, not a rock.
- Test also at the LOD2 / fog distance (e.g. 30 m): the big shape and glow must still read.

## Horror that stays readable (when the game is horror)
- Unsettling = familiar structure used wrongly: wrong number or placement of parts, motion that freezes
  and snaps, emptiness where a body should be, growth that absorbed everyday objects.
- Readable = one dominant shape, one focal point (core/weak point), one motion signature, a clear front.
- Keep the species cue (e.g. cap/gill/stalk for a fungus) in every iteration; reviews often catch drift
  into a generic hunched limbed torso.

## Accidental readings (check in black fill from all sides)
- Paired symmetric bright spots + a band below = face / jack-o'-lantern.
- Centred column + ball = finger or pot; elongated rounded shapes = phallic or banana reads.
- Tall faceless thin figure in a suit = a famous internet monster (IP risk); avoid derivative silhouettes.
- Exactly as many glow regions as the brief allows; no paired glows on the chest or head unless intended.

## Content limits
- Take limits from the project's rating target and compliance notes: blood, gore, skin/flesh tones,
  skulls, organs, corpses, remains, faces. Pale pink/beige wet albedo often reads as flesh.
- Religious/political symbols: avoid unless the brief requires them.
- Photosensitivity: no more than 3 flashes per second; slow pulses only (style guide may set ≤ 2 Hz).
- Anything doubtful → compliance-advisor (needs human legal review); never guess.

## What to write in the spec
Silhouette per view with numbers, the focal point, the motion signature, forbidden readings for this
creature, colour/glow zones and which readability tests are mandatory.

## Sources
- https://steamcdn-a.akamaihd.net/apps/valve/2007/NPAR07_IllustrativeRenderingInTeamFortress2.pdf (silhouette readability; verify link)
- https://www.gamedeveloper.com/game-platforms/designing-for-difficulty-readability-in-arpgs (readability as fairness)
- https://www.w3.org/WAI/WCAG21/Understanding/three-flashes-or-below-threshold.html (three-flash threshold)
