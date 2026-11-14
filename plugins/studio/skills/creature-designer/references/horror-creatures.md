# Horror creature design: uncanny, partial reveal, sound/light cues, exposure pacing
Read when: the game or encounter is horror/tension, or the brief asks for dread rather than spectacle.
Readability rules (`references/readability.md`) and telegraphs (`references/combat-readability.md`)
still apply: scary must stay fair.

## Uncanny on purpose
- Uncanny valley (Mori 1970): affinity drops for figures that are almost but not quite human, and
  movement amplifies the effect. Likely triggers: conflicting cues (human look + mechanical motion),
  violated expectations of human form or behaviour, disease-like defects.
- Hostile characters in survival horror can exaggerate uncanniness deliberately (Tinwell's research).
- Pick ONE or TWO violations, keep the rest plausible (a fully alien body is not uncanny, just alien;
  the "familiar + strange" method of Once Human, GDC 2024, works the same way):
| Lever | Example in the spec | Cost |
|---|---|---|
| Proportion | limbs 15-30 % too long, neck too long, head too small (starting values) | modeling only |
| Count | one joint too many, extra arm pair, missing face features | +bones |
| Direction | elbow/knee bends the wrong way in one clip only | ROM table entry |
| Timing | stillness → snap (0-2 frame transitions), stop-motion holds, perfect stillness while player moves | clip notes |
| Context | everyday object absorbed into the body, clothing on a non-human mass | modeling |
| Absence | void where a face/torso should be, hollow clothing | shader |
- Motion uncanny is cheaper than mesh uncanny: freeze-snap, frame-skipped steps, crawling with the
  head steady, turning the head before the body. Write them as clip notes with frame counts.
- Keep the species cue and one focal point across iterations (drift into a generic hunched humanoid
  is the common review finding).

## Exposure pacing (plan per creature; level-designer places the beats)
| Stage | Player gets | Light / distance | Duration | Spec needs |
|---|---|---|---|---|
| 1 Signs | traces, damage, sound only | n/a | minutes | ambient sound list, decals brief |
| 2 Glimpse | part or silhouette crossing a gap/window | backlit or edge of light, ≥ 15 m | ≤ 1-2 s | cross/retreat clips, LOD readable dark |
| 3 Partial reveal | head/limb/outline, never whole + lit | fog, strobe-free flicker, mid range | 2-5 s | reveal pose, rim/back light read |
| 4 Full reveal | whole creature, lit, threatening | gameplay range | one beat | hero pose, all attack reads |
| 5 Encounter | known creature, learned tells | gameplay | repeated | moveset, reactions, tells |
- Durations and distances are starting values; take beat placement from level-designer and the
  tension plan from audio-designer (`studio:audio-designer` (sound-design)).
- Less is more: brief partial glimpses and passive presence (the creature walking past a window)
  build dread without confrontation (Saturnalia, 2024).
- Build-up needs release: constant encounters dull fear; fewer, more dangerous enemies work better
  than frequent weak ones (Bycer 2015).
- Anticipation with no creature in view and hearing it before seeing it carried much of SOMA's fear
  (Grip, 2015); players need a readable mental model plus some unknowns, not pure randomness.
- After deaths/reloads the next encounter needs a cooldown (pacing rule for game-designer).

## Sound and light cues (hand to audio-designer and technical-artist)
- Per state, one signature sound: presence (idle, audible radius m), approach (footfall/drag), alert,
  attack tell, hurt, retreat. List them as events with clip frames; audio-designer owns the sound.
- Audible before visible: the presence cue radius ≥ the glimpse distance (starting rule).
- Silence is a cue too: stopping the presence loop when the creature freezes must be a readable state.
- Light behaviour (state it): avoids light, is drawn to it, is only visible in it, or ignores it.
  Glow parts: never paired so they form a face unless the brief wants it; slow pulses ≤ 2 Hz,
  never > 3 flashes/s.
- Darkness test: the stage-2/3 silhouette must read against the darkest planned background
  (backlight or rim); if it only reads by glow, the glow becomes the creature's identity.

## Horror defects to catch in review
- Over-exposure: whole creature seen lit in the first minute; no glimpse/partial clips in the moveset.
- Hidden tells: attack wind-up readable only in light the player does not have.
- Uncanny everywhere: too many violations → reads alien or comic.
- Accidental face, flesh tones, remains beyond the rating (`references/readability.md`).
- Sound-only threat with no visual confirmation ever → players stop believing the cue.

## Sources
- https://en.wikipedia.org/wiki/Uncanny_valley (Mori 1970, motion amplifies, causes, Tinwell on horror)
- https://www.gamedeveloper.com/design/the-tricky-design-problem-of-i-soma-i-s-memorable-monsters (Graft 2015, Grip interview)
- https://www.gamedeveloper.com/design/the-enduring-horror-of-monster-encounters-in-saturnalia (Kerr 2024)
- https://www.gamedeveloper.com/design/the-balancing-act-of-tension-in-horror-game-design (Bycer 2015)
- https://www.w3.org/WAI/WCAG21/Understanding/three-flashes-or-below-threshold.html (three-flash threshold)
- https://gdcvault.com/play/1034822/The-Strange-Within-the-Familiar (Sun 2024, familiar + strange)
