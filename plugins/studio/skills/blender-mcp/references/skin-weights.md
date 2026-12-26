# Skin weights: bind a mesh to a rig, then judge the weights in motion
Read when: a mesh gets its first weights, a limb drags skin of another limb, bone heat failed or left vertices
unweighted, or somebody asks whether the weights of a rig are good. Cleanup, clothes and hand painting: skinning.md.

| Tool | Does |
|---|---|
| `skin_weights.py` | writes weights: distance through the inside of the body, one blend band per joint sized by limb girth, at most 4 influences |
| `skin_check.py` | changes nothing: bends and twists every bone, lists the worst joints with the reason |

## Order of work
1. Fix joint positions first. A joint outside the middle of the limb cannot be saved by weights.
2. Turn off Deform on control bones. Only deform bones get weight.
3. Join nothing. Name the body and tight clothes in `--meshes`, hard things in `--rigid`.
4. Bind into a new file, check, fix the worst joint, check again. Compare with the old weights by the same command.
5. Look at the deep poses (`stress_poses.py`, `look`). Numbers do not see an ugly crease.

## Bind
```
python <scripts>/run_in_blender.py --blend in.blend --timeout 300 <scripts>/skin_weights.py -- --armature Rig \
    --meshes Body Shirt --rigid Sword=hand.R Helmet --save out.blend
```
- `--rigid OBJECT` gives every loose piece of the object one bone: a leaf bone that starts inside the piece, else the
  main bone of the skin it touches. `OBJECT=BONE` sets it: always do that for things held in a hand (a sword touches a
  thumb first) and for buckles. Read `rigid` in the result: it names the bone of every piece.
- `--rigid-islands` does the same for the loose pieces inside a `--meshes` object (all but the largest). Do not use it
  when straps, belts or a tongue are loose pieces of that object: they would go stiff. Separate them first.
- `--width 0.5..2` scales all blend bands. Narrower keeps volume and stretches the outside; wider does the opposite.
- It replaces all weights of this armature on the named meshes. Groups that are not bones stay. It adds the Armature
  modifier and the parent when they are missing.
- Holes, flipped faces, unwelded triangles, overlapping shells, rotation, negative scale and tiny scale need no cleanup.
- Eyes, teeth, buttons inside the body object bend when they are not named as hard. Use `--rigid-islands` or `--rigid`.

Which binder first:
| Mesh | Use |
|---|---|
| flipped faces, triangle soup, turned or scaled objects, many shells, limbs close to each other | `skin_weights.py` |
| one clean closed shell, low-poly (under about 1000 vertices), tentacle or tail | bind with both, keep the better one |

On clean meshes `bind_mesh.py` (bone heat) was sometimes closer to the hand-made weights, on one low-poly body clearly
(knee and elbow). On damaged ones it leaked, and once it crashed Blender. Bind to two files, run the check on both, and
look at elbow, knee and shoulder at 90 deg: the check alone does not see that a bend sits in a slightly wrong place.

Read the warnings:
| Warning | Do |
|---|---|
| deform bones without skin | End bones: fine. Others: the bone lies outside the mesh or inside a neighbour; move it or turn off Deform |
| vertices could not be reached through the body | Flat cards (hair, cape): copy weights from the body or bind to one bone |
| too long for a fine grid | A thin, very long limb: split the bone into two |
| other armature modifiers | Remove them, or the mesh deforms twice |
| Preserve Volume is on | Turn it off: engines do not have it |

## Check
```
python <scripts>/run_in_blender.py --blend out.blend <scripts>/skin_check.py -- --armature Rig --meshes Body Shirt [--bones shin.L]
python <scripts>/run_in_blender.py --blend out.blend <scripts>/skin_check.py -- --armature Rig --meshes Body --poses poses.json
```
Default poses: 60 deg to four sides (25 deg where the joint is thicker than 0.55 of its bones) and 45 deg twist both ways.
`--poses`: `{"knee": {"shin.L": [[1,0,0], 130]}}`, axis in world space, angle in degrees. Use it for real maximum angles:
elbow 145, knee 140, hip 130 forward and 18 back, ankle 14 up and 60 down, forearm roll 80.

`verdict` is FAIL when any limit is broken; `worst` lists the worst pose of each joint, worst joint first.
FAIL is a place to look at, not a ban on shipping: hand-made production weights also break a limit here and there.
| Sign, limit | Cause | Fix |
|---|---|---|
| `stray_pct` > 1 % of model size | skin far from the limb follows it; `stray_at` names vertex, group, weight | Remove that group from the vertices, normalize |
| `torn_edges` > 3 anywhere on the mesh | two limbs are mixed up: a patch of one follows the other | The limbs intersect in the bind pose: spread them and bind again |
| `stretch_p99` > 2.5 | band too narrow, or too few loops | Smooth that joint, add loops (3 is the floor, 5 for a hero), or `--width 1.3` |
| `volume_loss_pct` > 20 | band too wide, or one joint does all the bending | `--width 0.8`; past 60 deg add a half-angle helper bone |
| `thickness` < 0.70 | plain two-bone joint at a large angle, or a twist in one step | Helper bone at half the angle; two twist bones in the forearm |
| `tear_pct` > 0.1 | vertices in one place have different weights | Merge by distance or copy the weights across the seam |
| `unweighted`, `not_normalised`, `over_4` | dirty groups | Bind again, or limit to 4 and normalize |
| `weight_on_control_bones` | the binding used non-deform bones | Delete those groups, normalize |

## Rules and numbers
- Weights cannot beat geometry. A 50/50 vertex keeps cos(angle/2) of its distance to the joint: 0.71 at 90 deg, 0.42 at 130.
  One helper bone that turns half as far lifts this to 0.92 and 0.84. Add it at elbows and knees that bend past 60 deg.
- Twist: at most 30 deg between neighbouring bones is good (0.97 of the radius), 45 is the limit (0.92).
  A 90 deg wrist roll needs two twist bones.
- Half width of the band: 0.8-1.0 of the limb radius without a helper, 1.0-1.25 with one. One loop lies exactly on the joint.
- Never cut to 4 influences by "keep the top 4 and renormalize": it leaves visible steps. Subtract the fifth weight first.
  `skin_weights.py` does this; Blender's Limit Total does not.
- Hard parts: one bone, weight 1. Never smooth over them.
- Drive helper bones after IK, in the engine. A clip baked in Blender does not move them on a Humanoid rig.

## Limits
- Limbs that intersect in the bind pose (feet or hands sunk into each other) get mixed up. The check shows it as `torn_edges`.
  A gap of 4 mm on a person is enough.
- It makes no helper or twist bones and does not fit weights to sculpted poses.
- The jaw and eyelids need lip and lid work by hand: distance cannot tell the upper lip from the lower one.
- `skin_check.py` tests one bone at a time by default and does not look for skin that passes through skin: use `pose_check.py`.
- Inner thigh: in the first 5 cm under the crotch (person size) up to a quarter of the weight comes from the other leg. Raise
  one leg by 90 deg and look; when the other thigh is pulled along, remove the far thigh's group there and normalize.
- US patent 9836879 claims a voxel method that multiplies the distance of ways through boundary voxels and takes the weight from
  that distance. This script closes such ways and uses distance only to find the owner bone. Never add a distance penalty for
  cells at the skin. Compared claim by claim (2026-12), which is not legal advice.

## Sources
- https://people.csail.mit.edu/ibaran/papers/2007-SIGGRAPH-Pinocchio.pdf (bone heat)
- https://raw.githubusercontent.com/blender/blender/main/source/blender/editors/armature/meshlaplacian.cc (Blender heat, its limits)
- https://people.engr.tamu.edu/schaefer/research/weightreduction.pdf (cutting influences)
- https://igl.ethz.ch/projects/bbw/bounded-biharmonic-weights-siggraph-2011-jacobson-et-al.pdf (smooth weights)
- https://patents.google.com/patent/US9836879B2/en (voxel distance binding)
- https://archive.cdc.gov/www_cdc_gov/ncbddd/jointrom/index.html (joint range of motion)
- https://unity.com/blog/engine-platform/mecanim-humanoids (unmapped bones, twist)
- https://github.com/Lida-V/3DCharaMakeSkills-Lida (half-angle helper, edge limits)
- https://www.3dfiggins.com/writeups/paintingWeights/ (weight painting practice)
