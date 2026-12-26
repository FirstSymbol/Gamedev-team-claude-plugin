# Joint placement: propose, judge, fix
Read when: rigging a humanoid, before weights or animation; or when a rig bends badly at an elbow, knee, hip or shoulder.

Wrong joints cannot be repaired by weights or by animation. Judge the joints first, bind second.
Scripts: `joint_place.py` (bare mesh -> joints), `joint_check.py` (armature + mesh -> findings), `_joints.py` (shared numpy code).

## 1. Propose joints for a bare body
Use on an upright body in T-pose or A-pose with free arms and separate legs. Pass the body mesh, not the clothes.
```
python <scripts>/run_in_blender.py --blend body.blend <scripts>/joint_place.py -- --meshes Body --front=-Y --out joints.json --png xray.png
```
- Add `--armature RIG_Body --save rigged.blend` to build a new armature. Shin and forearm bend about local X, the right side is the mirror.
- Write `--front=-Y` with the equals sign. A wrong front gives a refusal or nonsense: check the picture.
- Read `doubt` first, then the picture. `side_gap_mm` is how far left and right were apart before they were averaged.
- You get hips, knees, ankles, ball, toe, shoulders, elbows, wrists, neck, head. Place spine, clavicles and fingers by hand (section 4).
- Expect a few % of the height as error (section 5). Treat the result as a start, then run joint_check.
- The mesh is read as it is posed now: put a rigged source into its rest position first.
- An error message names the landmark that was not found. Do what it says; do not guess joints around it.

## 2. Judge an armature
```
python <scripts>/run_in_blender.py --blend rig.blend <scripts>/joint_check.py -- --armature RIG --meshes Body --front=-Y --png check.png
```
- Stylised or chibi body: add `--style stylised` (no segment length advice).
- Unknown bone names: `--map map.json` with `{"hip.L": "Bone_12", ...}`. The HEAD of that bone is the joint.
- Live Blender: `joint_check.run(armature="RIG", meshes=["Body"], landmarks=False)`. It changes nothing. The landmark check takes seconds.

Read the result in this order:
1. `missing` and `not_checked`: what was not judged. A PASS says nothing about these.
2. `map`: is every joint read from the right bone? Fix the map before you believe any finding.
3. `findings`: errors first. `move_mm` is the way to go in world X, Y, Z; `to` is the target point in world units.
4. The picture: green = joint, red = error, blue = where the body shape puts it.

`verdict` is FAIL when there is an error. Warnings are not noise: look at each one in the picture and decide.

## 3. Finding -> cause -> fix
| check | Cause | Fix |
|---|---|---|
| `side` | names swapped, or wrong `--front` | rename; if every joint is named, correct `--front` first |
| `inside` | joint outside the body | move to `to`, or to the middle of the limb |
| `front_fraction` | joint too near the front or back skin | move by `move_mm` along the depth |
| `centring` | joint beside the axis of the limb | move by `move_mm` |
| `symmetry` | one side was moved | mirror the good side: `armature.symmetrize` |
| `pre_bend` negative | knee or elbow bends backwards, IK will flip | move across the line of the two neighbours |
| `pre_bend` near 0 | straight limb, IK has no plane | knee forward, elbow back, 1-3 deg |
| `hinge` | no local axis is the bend axis | set the roll from the plane (section 4), last of all |
| `roll_mirror` | left and right roll differ | copy the roll by symmetrize |
| `landmark` | joint is far from where the body shape puts it | compare green and blue in the picture; move the one that is wrong |
| `length` | zero-length bone | put the tail on the next joint |
| `proportion` | segment unlike a realistic adult | advice only; check against the concept |

After every change run the check again. Move shared points together (thigh tail and shin head).

## 4. Craft rules
- "Inside the mesh" is not enough: a joint half a limb radius off is still inside. Look at the front fraction (0 = back skin, 1 = front skin).
- Do not centre every joint. Elbow about 0.34-0.38, wrist and hip 0.5, ankle about 0.42, knee 0.5-0.7, finger joints 0.5.
- Hips are high and narrow: about 52 % of the height, about 5 % above the crotch, 9.5-10.5 % apart on a realistic adult.
- Shoulder: about 2 % of the height below the acromion, not at the outer silhouette. The clavicle starts near the sternum, inside the chest.
- Knee: about half way from hip to ankle. Ankle: at the malleoli, about 4 % of the height; never at the thinnest section, that is higher.
- Wrist: a little further to the hand than the thinnest section.
- Finger root joint (MCP): at the knuckle, 14-20 mm towards the wrist from the web of the finger.
- Spine: in the back 18-37 % of the depth, as an S-curve, not a straight line through the middle.
- Clothes and armour: place joints from the body under them. Never use the middle of a skirt or coat.
- Hinge axis = normalised cross(upper, lower) when the limb is bent; on a straight limb declare it (knee: sideways).
  To put it on local X:
  ```python
  y = (tail - head).normalized(); x = (hinge - y * hinge.dot(y)).normalized(); edit_bone.align_roll(x.cross(y))
  ```
  Set the roll last: moving head or tail can change it.
- Unity's T-pose test reads joint positions only. It does not see a wrong roll.

## 5. How far to trust it
- joint_place on five hand-rigged bodies that were not used for tuning: median distance to the hand-placed joint 1.8 % of the height,
  90 % of joints within 3.5 %, worst 5.1 % (a hip). Hand-placed joints differ from each other too.
- joint_check, faults seeded on the same five rigs, which also helped to decide what is an error and what a warning (joint moved 4 %, sides swapped, joint outside, roll 40 deg, reversed bend): 156 of 164
  named. Weak spots: joints moved on both sides alike, and a roll error on both sides (5 of 10; the others already had that warning before).
- Two of seven hand-made rigs FAIL as delivered: one has thumb joints outside the mesh, one has knee axes 40 deg off the bend plane.
- The ranges for front fraction and centring come from a few rigs. That is why they only warn.
- The hinge check accepts local X or Z, whichever fits better, and reports it as `hinge_axis`. It tells you which axis bends, not which one your
  animation setup expects.

## 6. Limits
- Upright humanoids only. No animals, no mechanical props. Seated or crouched bodies, closed legs, robes and arms on the body are refused
  by joint_place; joint_check then runs without `landmark` and says so.
- The front is an argument; it is not detected.
- Finger roll is judged only where the finger is bent by more than 10 deg, and only warns above 40 deg. The thumb is checked for "inside" and symmetry only.
- Spine bones, twist bones and the armature object's own transform are not judged: use `rig_check.py` for export rules and weights.

## Sources
- https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5121588/ and https://pmc.ncbi.nlm.nih.gov/articles/PMC4893978 (hip centre, error of the methods)
- https://ebm.ufabc.edu.br/wp-content/uploads/2013/12/Leva-1996.pdf (joint offsets, segment lengths)
- https://pubmed.ncbi.nlm.nih.gov/8222413/ (finger creases against joints) and https://pubmed.ncbi.nlm.nih.gov/670263/ (wrist axis)
- https://pubmed.ncbi.nlm.nih.gov/19428014/ (shoulder centre error) and https://pubmed.ncbi.nlm.nih.gov/7217119/ (elbow axis)
- https://github.com/facebookresearch/MHR and https://github.com/makehumancommunity/makehuman (reference rigs, measured)
- https://docs.blender.org/api/current/bpy.types.EditBone.html (align_roll) and https://projects.blender.org/blender/blender/issues/88581 (roll flip)
- https://github.com/Unity-Technologies/UnityCsReference/tree/6000.7 (AvatarSetupTool: T-pose test)
