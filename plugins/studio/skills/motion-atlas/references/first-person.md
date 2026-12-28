# First-person arms: from brief to review

`A` = atlas.py. Guides: `doc 01-production` ... `doc 10-hand`. Symptom known → start with `find <symptom> --kind fix`, one short symptom at a time, then
`show fix/<name>`: diagnosis, repair, retest, false alarm. Its `pair/...` shows the same move done badly (A) and well (B).

## Before the first key
- Write down: action and intent, start and end pose, frame rate, FOV of model and world, input delay, who owns the camera, event frames, where it may be cancelled.
- One example for the action, one for the problem (`--kind fps`, `fix`). Separate what was seen in a game, a teaching curve and a measurement of your rig.
- Biomechanics before keys and again before handoff: joint centres and axes on the real mesh, supports, load path from the chest to the finger pads.

## Stages
1. Block rest, entry, action, contact, return. Check from the eyes and from outside. Mark input, first visible answer, point of no return, ready again.
2. Flat material: silhouette, gaps at hands, tip and sight line. Fix bone axes and weights before any secondary motion.
3. Spacing: same length and event, other distribution of the path. Early travel reads as quick answer, the rest settles (`pair/raise`: 170 mm lift in 500 ms).
   Keep speed through passing keys; split tangents only at a hard contact.
4. Weight: shoulder work, slow gain of turning speed, path of the far end, resistance at the stop. Not camera shake: switch the shake off and look again.
5. Fingers, overlap only where a part is free, loop, transitions. Watch at full speed first, then frame by frame and between frames.
6. Interactive: repeat, cancel on both sides of the event, first entry, fast switch, step while aiming. Then the exported clip in the target.

## Hand and fist
- Finger bends in the middle of a phalanx = joint centre or axis, not weights (`fix/joint-axis`). Forearm bows or the elbow swaps sides → `fix/arm-bow`.
- A full fist needs three checks: pads against the palm, skin gap inside each fold, thumb base from the side. Pads that touch can still leave a hole in the fold
  (`doc 10-hand`). Close it with a local shape that fades when the hand opens, not with more finger rotation.
- A loose grip with air inside is not a fist; around a handle the prop carries part of the contact. Glove: mark contact on the outer surface again.
- The library's millimetres belong to its own hand mesh. Take the method, set your own tolerance.
- For a person to look at: `python $A path "fps/hand/fist.html#"`, `fps/START.html` (pairs with curves), `fps/mannequin/index.html`; scenes
  `fps/hand/FPS-Hand.blend`, `fps/mannequin/FPS-Mannequin.blend` (full library).

## Measure a clip
1. Copy `fps/data/trace-example-blender.json` into the project; set your bones, supports, contact windows, events, limits (`doc 07-trace`).
2. `python $A run fps/blender_trace --blend clip.blend -- --plan plan.json --output t.json`, then `python $A run fps/trace -- t.json --report r.json`.
3. Measure a held hand in the axes of the prop, a foot in the axes of the floor. Exit 1 lists the broken limits with frames. High speed alone is no defect.
4. Several rounds → `run fps/review` keeps the journal (`doc 08-review`). Export done is not import checked; a person's answer is recorded only when given.

## Report
Defects first: moment, view, evidence, likely cause, smallest repair, retest. Then what was checked, what was not, what the human must decide by eye.

## Sources
- Library part `fps` (guides 01-10, cases, pairs, hand QA), read and run with Blender 5.3.1 on 29 Dec 2026.
