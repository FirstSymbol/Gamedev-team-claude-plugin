# Library tools worth using on your own scene

`python $A run <tool> [--blend scene.blend] -- <arguments>`: starts Python or a background Blender, never saves the opened scene. Write outputs to new files (most
tools refuse an existing one). Start from the example config (`python $A path <file>`), copy it into the project, change the object names. `run <tool> -- --help` lists
arguments. The plugin's own scripts of the same name (`skin_check.py`, `retarget.py` in `studio:blender-mcp`) are different programs.

## Read only
| Tool | Answers | Example config or call |
|---|---|---|
| `audit_blend` | weights, unnormalised or lost vertices, scale; with `--checks` distances of named points over time | `--out r.json --limit 4`; probes: `data/reload.probes.json` |
| `mesh_contact` | do two evaluated meshes intersect, where, also between frames | `data/practice/Key.detail.json` |
| `support` | sole against a flat rectangular support, also a moving one | `data/pace/Run.support.json` |
| `rolling_contact` | distance and creep of a pad on a held or rolling object | `data/practice/Dorsal.roll.json` |
| `impact` | first touch, release, speed along the normal (ball tip against a flat round pad) | `data/practice/Beat.impact.json` |
| `visibility` | is a point visible from each camera, hidden by what | `data/practice/Crossover.view.json` |
| `skin_check` | area and thickness of rings through a fold, self-intersection | `--mesh M --sections data/finger.sections.json --out r.json` (rings: `capture_loop`) |
| `trace_blend` | world, relative and screen positions of any bones or empties per frame | `--config`, then `dynamics` |
| `fps/blender_trace` | exports named bones, points and camera projections of a clip to a trace, also between frames | `--plan fps/data/trace-example-blender.json --output t.json` |

## Reading without Blender
| Tool | Use |
|---|---|
| `fps/trace t.json --report r.json` | judges the trace: grip drift, foot slip, bone length, joint angle, event time, speed; exit 1 = a limit broken |
| `fps/fps -- sample raise 150` | position and speed of both versions of a `pair/` at a moment (ms) |
| `fps/review -- init review.json --task clip --asset x.blend` | review journal that notices when the file changed after a check |
| `study 50 --take At --frames 54 --markers wrist_L wrist_R --angles` | exact poses of a practice scene |
| `gait 02_01` or `gait --csv own.csv --hz 60 --ground 0` | support windows of a recording or of your own positions |
| `dynamics 02_07 --first 1392 --last 1500 --markers Hips RightHand` | who peaks when |
| `hand A08 --phase 2 --type median`, `grasp list`, `grasp bar --radius 15 --side R --brief` | hand statistics, computed grips |
| `fps`, `lessons` | search in Russian words only: use `atlas.py find` instead, it takes both languages |

## Writing a new copy
| Tool | Does | Example |
|---|---|---|
| `loop_clip` | cuts a straight travelling cycle out of a baked action, seam checked | `data/pace/Run.loop.json` with `--save-copy new.blend --report r.json` |
| `match_limb` | carries a limb pose between FK and IK in time windows | `data/IK.match.json` |
| `space_switch` | attaches controls to moving supports for given spans without a jump | `data/Ferry.lock.json` |
| `fit_contacts` | moves finger angles or an IK target until chosen skin points touch | `data/ContactFit.json` |
| `hand_action` | puts a grip or a finger performance on your FK hand | `--pose data/grasp/bar15.L.json --map my_map.json --out new.blend` |
| `twist_chain` | shares forearm twist over helper bones | `data/Twist.json` |
| `corrective_bone`, `hinge_fit` | helper bone that keeps the volume of a finger or knee fold | `data/hinge/contour.json` |
| `pose_samples`, `pose_correct` | sculpted corrections driven by the pose | `data/Elbow.json` |
| `cord` | string or strap between two moving objects | `data/Taut.json` |
| `retime` | keeps the clip's real clock when the frame rate or speed changes | `--config --out --fps` |
| `weights` | plan for limiting weights, locked ones kept; preview first | `--mesh M --limit 4 --threshold 0.0001` |

Not for your files: `build_*`, `verify`, `render_*` and everything in `lab/` rebuild the library itself; `run` refuses them.

## Limits
- Configs name objects and bones of the demo scenes; names, scale (mm or m) and axes must be set for yours. Blender 5.x, background mode.
- Run on their own scenes and passed on 27 Dec 2026: audit_blend, mesh_contact, rolling_contact, visibility, impact, support, loop_clip, match_limb, space_switch, twist_chain,
  fit_contacts, cord. Run and answered: gait, study, dynamics, hand, grasp. `audit_blend` also on a foreign rig. The others were not run for this page.
- 29 Dec 2026: `fps/blender_trace` + `fps/trace` ran on the library's mannequin (289 samples, no remarks) and found the planted 4 mm slip in the bad example.
- `rolling_contact` and `cord` take half a minute and more on long scenes; `periodic` needs the Python package `osqp`; several need NumPy.
- Driver scripts are off (`--disable-autoexec`): a rig that depends on Python drivers gives an incomplete answer.

## Sources
- Tool sources and guides qa, transfer, matching, pace, impact of the library, runs with Blender 5.3.1.
