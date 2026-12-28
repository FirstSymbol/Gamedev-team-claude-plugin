# What to search and what to open

`python $A find <words>`; words are matched by meaning groups: "elbow pops", "heavy box lift", or the same in Russian. Result: `ID | kind | title`, then a line
of text. `(not found: ...)` names the words no record of the list has: reword them. `--json` gives scores.

## Kinds of records
| Kind | IDs | What it gives |
|---|---|---|
| clip | `02_01` (CMU), `M2_G04` (ACCAD), passage clips | a whole-body recording for `atlas_clip.py`; `show` lists still hands and feet, lowest and fastest frames, steps |
| figure | `motion/...` | a built 30 fps example with contacts and events: timing and pose order |
| action | `03.11` | what to look at in real footage of an action: phases, conditions, links |
| practice | `task/50` | a finished posing exercise with numbers and a demo scene |
| rule | `akb/...` | one checked rule: when it holds, what breaks, source, limits |
| body | `lower.knee`, `upper.pip`, `axial.breath`, `animals.dog_tail` | joint by joint: axes, ranges, coupling, what the skin does |
| fps | `bf.063`, `r6.012`, `mw.`, `ah.` | a first-person shot of a game taken apart by time |
| hand | `A01` ... `A26` | joint angles of 22 people for everyday hand actions, by phase |
| lesson | `L01` ... `L30` | an animation lesson with an exercise |
| fix | `fix/arm-bow` | first-person symptom: how to diagnose, repair, retest, and when it is a false alarm |
| pair | `pair/raise` | one move in version A and B with keys: what changed and why B reads better |
| source | `source/dice` | what a studio talk or paper says, and where its use ends |
| guide | `docs/ik#3` | a section of a guide, open with `doc ik 3` |

## Problem -> search -> guide
| Problem | Search words | Guide (`doc <name>`) |
|---|---|---|
| Walk, run, start, stop, turn, stairs, crouch, crawl | the action + `--kind clip`; `stop`, `turn`, `stairs` | `body`, `gait`, `pace` (loops) |
| Foot slides, floats, sinks; which frames are planted | `foot slides`, `support` | `gait` 1-4, `ferry` (moving floor), `qa` |
| Jump, landing, roll, dive, fall, get up, lose balance | `landing`, `fall`, `get up`, `lose balance` | `body` (error, fall, clumsiness) |
| Hit, miss, glance, block, recoil of the target | `hit miss`, `impact`, `block` | `impact` |
| Combat body motion: punches, kicks, stances, forms | `kick`, `punch`, `stance`, `form` with `--kind clip` (M2_D-M2_G) | `impact`, `accad` |
| Long or two-handed prop, tool, bow, door, box | `two-handed`, `bow`, `door`, `box lift` | `props` 5, `bow`, `practice` |
| Reload, switch, inspect, inject, first-person arms | `reload`, `inspect`, then `--kind fps` | `fps`, `props`, `exchange`, `games` |
| First-person clip feels slow, floaty, robotic, weightless; sight, cancel, doorway | the symptom + `--kind fix`, then its `pair/` | `02-timing`, `01-production` |
| Fist does not close, crease gap, thumb base caves in, bent phalanx | `fist`, `phalanx` | `10-hand`, `03-hands`, `hand/QA` |
| Hand off between hands, regrip, transfer of the owner | `handover`, `regrip` | `ik`, `matching`, `transfer` |
| Finger collapses, thumb web, palm folds, grip pose | `finger collapses`, `thumb`, `grasp` | `hand`, `glove`, `correctives` |
| Elbow or knee pops, flips; IK/FK switch jumps | `elbow pops`, `pole`, `ik fk` | `ik`, `elbow`, `matching` |
| Forearm candy-wrapper, sleeve twist | `forearm twist` | `rig`, `elbow` |
| Skin loses volume, weights, corrective bone or shape | `volume`, `corrective` | `rig`, `correctives`, `qa` |
| Cloth, tail, hair, straps lag wrongly | `follow through`, `lag`, `tail` | lessons L05, `creatures` |
| A creature: gait, number of legs, mass, wings | the animal + `gait`, `six legs` | `creatures`, `biomechanics` |
| Timing feels mechanical, even, weightless | `weight`, `anticipation`, `spacing` | `impact` 4, lessons |
| Breath, fatigue, fear, idle life | `breath`, `tired`, `idle` | `bio_axial` |
| Clip changes after export, 30/60 fps, slow motion | `export`, `retime` | `export`, `bow` (time axis) |

`doc` without a name lists all guides with their size; `doc <name>` lists the sections, `doc <name> <number>` prints one.

## Reading a record
- `evidence` / `coverage`: `direct` = seen or measured; other words = a neighbour, a phase, an analogy. Say which it was.
- A clip's title is what the actor was asked to do. Look at the real frames before cutting: `show` gives the marks, `atlas_clip.py` + `clip_sheet.py` the picture.
- Numbers of angles depend on the axes of that skeleton. Between rigs compare directions and contacts, not Euler values.

## Sources
- The library's own README, docs/reading.md, docs/references.md (`doc reading`, `doc references`), checked for this skill on 27 Dec 2026.
