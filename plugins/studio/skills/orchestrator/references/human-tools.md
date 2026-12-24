# Human-input tools: when to offer them, how to run them
Read when: a shape, pose, grip or movement is disputed or hard to describe, an agent returned `OFFER:`,
or the human corrects the look of a model or an animation.

## Which tool
| Sign (in the human's words or an agent's return) | Offer | What it gives the agents |
|---|---|---|
| "Not that shape", too wide/thin/flat; the outline hides under straps or folds; references contradict each other; a shape was sent back | `studio:shape-outline` | outlines, heights and depth in exact mm |
| "The hand holds it wrong", a grip, stance, pose | `studio:motion-sketch` (one pose) | positions, angles, finger curl and spread |
| "I cannot explain how it moves", reload, stab, throw, fall, hit, climb; a clip was sent back; a motion nobody can film | `studio:motion-sketch` (a few poses) | poses, timing, who holds what, 60 fps samples |
| A new image-to-3D run would only fix a disputed shape | `studio:shape-outline` before spending credits | a target the next run or a Blender fix is measured against |

Do not offer for one number or a yes/no question (just ask), for 3/4 or perspective pictures (outline has no
scale there), for taste (colour, mood: show variants), or when the human already decided.

## Offering
- Offer on the FIRST correction that is about shape or motion, not after a third failed round. At the
  start of a new weapon, character or signature move, mention once that the tool exists.
- One yes/no question in the human's language: which object, what they would do there, what gets better.
  Away from the PC → the same question through their messenger tool, if one is connected.
- Yes → prepare, check, then open it for them. No or no answer → do not open it; the agents finish the work.
- "Not now", "stop offering", or signs of tiredness → record it (`HANDOFF.md` or memory) and stay silent
  until the human brings it up. Ask for one object at a time, only the zones that matter.

## Running it (who does what)
1. The owning role prepares: outline → blender-mcp-artist lays draft lines first (`outline.py draft`), so
   the human only corrects; motion → blender-mcp-animator loads the current clip, or our own first motion,
   or an example (`motion.py add`). The human never starts from an empty page or fills in settings.
2. Readiness check by a fresh agent on a COPY of the data folder: do the human's real task by mouse (move
   what they will move, play it, undo, reload, mark ready). What is held stays held at the poses and between
   them; every drawn handle can be grabbed. An unchecked item on that path blocks opening; other gaps are told plainly.
3. The main thread opens the page (`serve --open`, background) and says in one sentence what to do there.
4. Human done (`ready`) → `read`, pass the output or its path in the handoff. Their lines and poses outrank
   measured ones and our model; zones they skipped are ours to finish without asking.
5. Show the result against their sketch. Stop only the server you started; keep the data folder.

## Specialists
Subagents cannot ask the human. They return `OFFER: shape-outline|motion-sketch - <object, zone or pose> -
<why>` under NEXT and go on with the best guess; the main thread asks. Roles that raise it:
| Role | Typical moment |
|---|---|
| blender-mcp-artist | a shape sent back, contradicting references |
| blender-mcp-animator | a clip or grip sent back, no reference footage |
| art-director | a review verdict that words cannot pin down |
| creature-designer, hardsurface-designer, environment-designer | proportions, silhouette, grip or part travel open in the spec |
| game-designer | the feel or timing of an attack, dodge or reload is described only in words |
| unity-developer | first-person holds and code-driven motion tuned by eye |
| tripo-creature-artist | before paying for another run because of the shape |

## Sources
- `studio:shape-outline`, `studio:motion-sketch` (commands, data formats, page rules)
- Field use on a first-person co-op game, 2026-12: traced outlines and sketched grips settled disputes that
  several art rounds had missed; a page opened without the readiness check lost the held item and cost trust
