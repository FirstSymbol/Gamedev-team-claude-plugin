# Hands, props, weapons, first person: order of work

## The prop leads
1. Pose the prop first: position and direction at every beat, its own arc (grip, middle and tip as three curves). Then solve the hands to grip points that are
   children of the prop, then elbows, shoulders, last the fingers. A hand that rotates in one place makes the prop weightless.
2. Write the contact windows before posing: `hand | point on the prop | first frame | last frame | fixed or sliding along which axis`. Outside a window the hand is
   free; the owner of the prop changes at one named frame, with both hands on it for a short overlap (`doc ik`, `doc matching`).
3. Between keys the held point follows the prop, not a straight line: a baked rigid part drifts along the chord (1.3 mm at half frames in `Beat`,
   `doc impact`). Bake at the game's rate and check half frames.
4. Shoulders first when a hand cannot reach: collar bone and chest turn towards the prop, then the elbow. Never stretch the arm.

## Two-handed long weapon (staff, spear, rifle, axe)
- Two grips on the shaft with their own role: the rear hand drives, the front hand guides and may slide along the shaft only (one axis) [props 5].
- Thrust: the rear hand pushes along the shaft through the front hand; hips and rear leg start, the tip travels on a line, not an arc. Swing: hands apart, the
  tip draws a circle, the chest turns with it. Spin: the shaft turns around a point near a hand, wrists cross once per turn; plan the regrip there.
- Change of sides: free one hand, turn the shoulders, take the new grip before the other hand moves.
- Check: elbow against the ribs, tip against the floor and the legs, butt end against the back at every fast pass (`mesh_contact`).

## Fingers
- Start from a worked grip and move it onto your hand: `run grasp -- list`, `run hand_action` with a bone map (`doc transfer`), then `run fit_contacts` presses
  pads onto the surface. Straight FK finger bones; keep your own thumb axes.
- Fingers close in a wave, the thumb last; they open thumb first. The wrist settles after the tips have stopped [task/41].
- Real ranges and timing for everyday actions: `show A08` (key), `A01` ... `A26`; phases in `show`.
- Fingers of one hand never do the same thing at the same time; neighbours follow a little (`show upper.enslave`, search `finger coupling`).

## Reloads and other first-person work
1. `find <action> --kind fps`: two or three shots, read the phases and their times. Times are of what is visible, not of the game's code.
2. Events on one list: old part free, new part taken, seated, hand off, ready. Animation, sound and game state use the same list; test an interruption one frame
   before and after each.
3. Seating: sideways error reaches zero before the parts overlap; a short press; the hand leaves along the free direction (`doc exchange`, `doc props`).
4. Stress changes decisions (a miss, a second try, a look), not only the speed. Fast version: fewer waypoints, not the same ones compressed.
5. Camera: separate player input, body motion, small leftover head motion, weapon motion. Do not add the same turn twice. Judge at the real field of view, both hands
   readable in silhouette; the screen space around the sight stays clear.
6. Worked scenes: `Reload_01` to `05`, `Key`, `Zip`, `Lid`, `Phone`, `Torch`, `Before/At/After` (cancel before, at and after a hand-over): `doc practice`.

7. Stages, curves, weight, sight and review of a first-person clip: `first-person.md`.

## Body recordings with a prop
`atlas_clip.py` gives the body with empty hands. Then: key the prop to the chest or a control, solve the arms to the grips, and let the chest turn a little into the
work so that both arms reach. Sword and bat recordings: `02_07`, `02_09`, `124_07`; carrying: `69_70`; throwing and catching: `141_11`.

## Checks
Contact distance on the skin (not the bones) at whole and half frames; the same grip from the player's camera, both sides and along the prop; wrist angle; elbow side; prop
through body, sleeve or sight line. Tools and example configs: `tools.md`.

## Sources
- Library guides props, impact, ik, matching, transfer, practice, exchange, fps (`doc <name>`), KIN-MUS UJI hand data (doi 10.5281/zenodo.3469380); checked 27 Dec 2026.
