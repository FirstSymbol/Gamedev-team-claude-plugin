# Rigging: armature conventions, deform vs control, naming, roll, Rigify, custom rigs
Read when: creating or changing an armature, naming bones, or deciding on Rigify.

## Conventions
- Armature object `<Asset>_Rig`; armature data same name; one armature per asset; mesh parented to it
  with an Armature modifier. Root bone `Root` at the pivot (0,0,0).
- Facing: characters face Blender -Y (front view, Rigify, `stress_poses.py`). With the pack preset
  (`axis_forward="-Z"`, FBX_SCALE_ALL, Unity bake axis conversion OFF) Blender (x,y,z) → Unity
  (-x,z,-y): -Y front faces Unity +Z, left (+X) lands at Unity -X, root motion toward -Y moves +Z
  (measured 2026-11-15, Unity 6000.3.28f1, G-125). Verify on each new project with the probe.
- Bone names: spec names win. Sides: Blender mirrors names ending `.L/.R`, `_L/_R`, `-L/-R`
  (symmetrize, X-mirror, paste flipped); one style per rig. No spaces, ASCII only, unique.
- Prefixes: deform bones plain names (they become Unity transforms and clip curves); control `CTRL_`,
  mechanism `MCH_`, IK targets `IK_`, poles `POLE_` - all `use_deform = False`.
- Units: metres; armature object scale 1 and rotation 0 before binding; transforms applied on mesh and rig.

## Build by script (edit bones need EDIT mode on the armature only)
```python
import bpy
arm = bpy.data.armatures.get("<ASSET>_Rig") or bpy.data.armatures.new("<ASSET>_Rig")
rig = bpy.data.objects.get("<ASSET>_Rig") or bpy.data.objects.new("<ASSET>_Rig", arm)
col = bpy.data.collections["<SET_COLLECTION>"]
if rig.name not in col.objects: col.objects.link(rig)
with bpy.context.temp_override(active_object=rig, object=rig, selected_objects=[rig]):
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.edit_bones
    root = eb.get("Root") or eb.new("Root"); root.head, root.tail, root.roll = (0,0,0), (0,0.3,0), 0.0
    # ... chain: child.parent = prev; child.use_connect = True when head == parent.tail
    bpy.ops.object.mode_set(mode="OBJECT")
for b in arm.bones: b.use_deform = not b.name.startswith(("CTRL_", "MCH_", "IK_", "POLE_"))
print(len(arm.bones), "bones;", sum(b.use_deform for b in arm.bones), "deform")
```
- Bone local Y runs head→tail; roll sets X/Z. Keep roll consistent along a chain (e.g. Z toward the
  bend's outside) so rotations key on one axis; recalc with `bpy.ops.armature.calculate_roll(type=...)`
  (read the enum first) or set `roll` explicitly. Inconsistent roll = flipping IK and noisy curves.
- Chains that bend: slight pre-bend in the rest pose toward the bend (IK solves the right way).
- Connected chains for tendrils/roots/tails (`use_connect=True`); floating bones for flaps, caps,
  jaw-like parts, mechanical parts.

## Bone budget (starting points; technical-artist owns the final number)
| Asset | Deform bones |
|---|---|
| Hero creature / boss | <= 64 |
| Minion / swarm unit | <= 20, or none (vertex shader motion) |
| Humanoid character | Humanoid avatar core (>= 15 mapped) + fingers/twist only if needed; often 50-70 |
| Prop with moving parts | one bone per moving part + root |
Fewer bones beat more: every bone costs skinning and curves (mobile tiers tighter).

## Rigify: when yes, when no
- Yes: humanoids or standard quadrupeds that need animator-friendly controls (IK/FK switches, foot
  roll). Workflow: meta-rig → fit → Generate; keep the meta-rig to regenerate; deform bones live in
  the DEF collection.
- No: unusual creatures (floating cloth, fungal masses, root chains) - Rigify adds hundreds of
  ORG/MCH/CTRL bones for little gain. Write a small custom rig.
- If Rigify is used: never export the generated rig. Export a clean deform-only skeleton (copy of DEF
  bones with a proper parent chain) driven by Copy Transforms, bake actions to it, export that.
- Production rig layers: `DEF` (deforming, the only exported/weighted bones), `ORG` (metarig copy),
  `MCH` (mechanism), controls (animator-facing). Never weight to ORG/MCH/control bones.
- Bone collections replace bone layers since 4.0: `arm.collections.new("FK")`, `bcoll.assign(bone)`.

## Rigify pipeline by script (`rigify_build.py`, `studio:blender-mcp` scripts)
Path: `<scripts>/rigify_build.py` (`<scripts>` = pack scripts folder in the preloaded blender-mcp SKILL.md); MCP: `import rigify_build as r;
r.run(...)`; headless: `run_in_blender.py --blend in.blend rigify_build.py -- <flags>` (prints `@@JSON@@`).
1. Mesh ready: scale applied, feet at Z=0, centred on X=0, symmetric, T- or A-pose (A 30-45° deforms
   shoulders better; Unity Humanoid prefers T - see humanoid-retarget.md). Facing: the script and
   `stress_poses.py` assume Blender front (-Y), which matches the pack facing rule above (G-125).
2. `--add basic_human --fit Body` (games: `basic_human`, or `human --no-face` + shape keys; also
   `basic_quadruped|horse|wolf|cat|bird|shark`). The fit only scales and centres:
   joints stay about 6 % of the height off (median of 20 bodies). Run `joint_place.py`, move the metarig joints to its points.
3. Place joints by hand/script in X-ray: joints at the pivot of rotation (inside the volume, not on the
   surface); elbow pre-bent back, knee forward; `armature.symmetrize()`; `look(shading="xray")`, then
   `joint_check.py --png`: no error may stay open before `--generate` (`studio:blender-mcp` joint-placement.md).
4. `--metarig META_Body --generate` → `RIG_Body` (FK/IK, snapping, tweak bones, collections). Keep the
   metarig to regenerate. `rigify_generate` needs the metarig selected AND active (temp_override is
   not enough; the script handles it).
5. `--rig RIG_Body --game-skeleton` → `GAME_RIG_Body`: `root` + DEF bones, `DEF-` stripped
   (`--keep-prefix` keeps it), clean hierarchy, Copy Transforms to the control rig, skinned meshes
   re-targeted. Rename to the spec names (and `root` → `Root`) before baking any clip.
6. Validate: `rig_check.py -- --armature GAME_RIG_Body --meshes Body --profile unity [--fix]` - applied
   transforms, single root at origin, zero-length bones, L/R pairs + mirrored roll, deform count,
   constraints on deform bones (must be baked), Humanoid name mapping; skin side: unweighted verts,
   > 4 influences, non-normalized, weights on non-deform/root bones, orphan groups, L/R asymmetry.
   Treat `--fix` output as a diff to review, then re-run without `--fix` until clean.

## Expert rigging practice (CGDive, Demeter, Wayne Dixon via scenario-labs; tested on 5.2.1)
- Placement is the specification: joints at the pivot of rotation, not always the centre: elbow and
  spine sit towards the back, knee a little to the front (`studio:blender-mcp` joint-placement.md); knee/elbow
  pre-bend 1-3° (fit used 1.2 % of limb length ≈ 2.7°; flag outside 1-15°) because the chain's
  curvature IS the IK plane; rolls put each hinge on one local axis (one animation curve).
- The metarig is the source, the generated rig is disposable: every fix goes into metarig bones,
  Rigify parameters or a post-generation script; regenerating keeps control names, so weights and
  clips survive. Rigify errors name the bone ("Cannot connect chain - bone position is disjoint" =
  a joint moved without its neighbour: move shared points as units).
- Model check before fitting: transforms applied (shape keys too), feet on Z = 0, centred on X,
  ~1.8 m adult, Mirror applied. Landmarks from cross-sections (crotch, hips, ankle, neck, armpit,
  wrist), eye centres from the eye mesh. Look at a placement sheet (front, right, top + head zoom)
  before generating.
- Game export decides the tools: segmented twist bones (4 per segment, Copy Rotation 1.0 / 0.66 /
  0.33 / 0.1 from the driving end) instead of Preserve Volume, Corrective Smooth or B-bone
  deformation (Blender-only). Max 4 influences.
- Numbers: IK chain length 2, IK Stretch 0.1, lock IK Y/Z on shin and forearm; foot roll heel X
  [-90, 0], toe X [0, 90]; IK/FK switches exactly 0 or 1 (0.86 = unreadable mix).
- Manual-rig gates: no dependency cycles, root test < 1e-4 (moving Root moves everything rigidly),
  FK and IK coincide at rest, solved pole angle error < 1e-3.
- The animator is the client: cut unused features, keep automated bones hand-animatable (constraint
  + child, Copy Rotation Mix Add, Transformation instead of drivers on animatable channels), IK
  targets never parented inside their own chain (jitter, flips), re-parenting a connected bone first
  clears `use_connect` (else its head jumps). Symmetrize does not mirror drivers.
- Rigify ships disabled on factory startup; the Human metarig still has the legacy face (upgrade is
  irreversible); `edit_bones.new()` joins no bone collection; setting a parent's `tail` moves a
  connected child's `head`.

## Gotchas (5.x)
- Roll: from the bend plane, set last (snippet: `studio:blender-mcp` joint-placement.md §4); mirrored bones need mirrored
  roll; `joint_check.py` reports both.
- Connected bones (`use_connect`) cannot translate: hips/pelvis must be unconnected from `Root`.
- `bone.select` was removed in 5.0: use `pose_bone.select` / `edit_bone.select`; `bone.hide` also hides
  edit bones (verify per version).
- Spine 3-5 bones, neck 1-2; upper arm/forearm twist segments (Rigify `.001`) stop candy-wrapping.
- Non-uniform bone scale animation breaks engines; keep bone scale keys out of game clips.

## Custom rig patterns
- Floating humanoid figure (no feet): shared humanoid rig with scaled bones + flap bones; legs hidden
  and unanimated; locomotion = root slide driven by code; cloth hem lag in a shader, optional 2-3 bone
  ribbons only if the spec asks.
- Static organic mass: Generic rig - `Root`, a few cap/limb bones with small sway (±2°), N tendril chains
  of 4-6 bones (spline IK candidates); breathing via shape key + shader; minions without skeleton.
- Mechanical prop: `Root` + one rigid bone per moving part, pivots and axes from the spec table.
- New creatures: follow the design spec's skeleton table; non-humanoid → Generic.

## Sources
- https://docs.blender.org/manual/en/latest/animation/armatures/bones/properties/relations.html (parent/connect, deform)
- https://docs.blender.org/manual/en/latest/animation/armatures/bones/editing/bone_roll.html
- https://docs.blender.org/manual/en/latest/addons/rigging/rigify/basics.html (meta-rig, Generate, DEF collection; verify path in 5.x)
- https://docs.blender.org/api/current/bpy.types.EditBone.html
- https://docs.unity3d.com/Manual/ConfiguringtheAvatar.html (Humanoid required bones)
- https://github.com/EL4CTEO/blender-skills (MIT; blender-character-rigging, rigify_build.py, rig_check.py; 2026-11)
- https://github.com/scenario-labs/skills (MIT; dcc/blender/scenario-blender-rigging: placement, metarig-as-source, numbers, gates)
