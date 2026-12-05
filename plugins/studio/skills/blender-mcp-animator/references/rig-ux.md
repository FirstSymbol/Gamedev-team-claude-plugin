# Rig UX: rigs a human animator wants to pick up (controls, colours, collections, panel, snapping)
Read when: building or reviewing a CONTROL rig (what the animator touches in Blender), choosing Rigify vs
CloudRig vs hand-built, or preparing evidence screenshots. Deform/skin/export rules are NOT repeated here:
armature + naming + budget -> rigging.md; IK/constraint recipes -> ik-constraints.md; weights -> skinning.md;
face/correctives -> facial-shapekeys.md; Humanoid/Unity -> humanoid-retarget.md, unity-export.md.
Tags: [T] = measured on Blender 5.2.5 (2026-12-02), [D] = from docs/source, [K] = rigger practice, verify.

## 1. Two skeletons, two audiences
- Control rig (human-facing, Blender only): CTRL/MCH/ORG + widgets + panel. Deform skeleton (engine-facing):
  DEF bones only, baked + exported (rigging.md "Rigify" and humanoid-retarget.md). Never judge UX on the export.
- The animator (human or agent) must be able to: select by clicking a shape, pose without reading bone
  names, flip IK/FK with one click without the pose jumping, find every hidden thing in the panel, reset
  the whole rig to rest with Alt+G/R/S (zero-rest controls, section 8).

## 2. Naming (UX side; engine names stay in rigging.md)
- Control rig prefixes as Rigify: `DEF-` deform, `ORG-` original/ref, `MCH-` mechanism, `VIS_` helper lines;
  controls have NO prefix in Rigify (`hand_ik.L`, `upper_arm_fk.L`, `torso`, `root`) [T]. Hand-built rigs
  use `CTRL_`, `MCH_`, `IK_`, `POLE_` (rigging.md). Pick ONE per rig, regex-checkable.
- Side suffix `.L/.R` (Blender mirror tools work); mode in the name: `_fk`, `_ik`, `_tweak`, `_pole`.
- Control names read as intent: `hand_ik.L`, `thigh_ik_pole.L`, `foot_heel_ik.L`, `jaw_master`.
- Rigify full human [T]: 222 bones = 76 controls + 35 DEF + 78 MCH + 29 ORG + 4 VIS; 80 custom widgets.
  Basic human is the same order of size; fingers/face push 350-600. Hide ORG/MCH/DEF, never delete.

## 3. Colours (what Rigify does, adopt it) [T][D]
Colour = control TYPE, not side (left/right is told apart by position + `.L/.R`). Palette on the bone:
`pb.color.palette = 'CUSTOM'; pb.color.custom.normal/select/active = (r,g,b)` (stored on the pose bone, so
shared mesh data does not leak colours; `bone.color` = armature-data level). `arm.show_bone_colors=True`.
| Type | normal RGB (Rigify standard set) | Notes |
|---|---|---|
| Root / world | 0.435, 0.184, 0.416 (purple) | one control, biggest widget |
| IK | 0.604, 0.0, 0.0 (red) | hands/feet/poles |
| FK | 0.118, 0.569, 0.035 (green) | per-limb rotation circles |
| Special (torso, head, neck, master/COG) | 0.957, 0.788, 0.047 (yellow) | |
| Tweak / secondary | 0.039, 0.212, 0.580 (blue) | shown only when asked |
| Extra / props | 0.969, 0.251, 0.094 (orange) | finger masters, face groups |
- select = (0.314, 0.784, 1.0), active = (0.549, 1.0, 1.0) for every type. Read from Rigify, do not retype:
  `armature.rigify_use_standard_colors` / `rigify_add_color_sets` operators fill `arm.rigify_colors`.
- Hand-built rigs: reuse this exact table so a studio rig and a Rigify rig look alike. Optional side tint is
  allowed only as +-10 % brightness, never a hue change. Test: every non-hidden CTRL has palette CUSTOM or a
  theme palette (not DEFAULT) and its colour is one of the table's six.

## 4. Widgets (custom shapes) [T][D][K]
- Wire meshes (no faces) in a hidden collection `WGTS_<rig>` (Rigify: `WGT-<bone>` objects, 80 for the human
  rig), `hide_viewport=True`, excluded from render and export. One widget object can serve many bones.
- Bone props: `pb.custom_shape`, `custom_shape_scale_xyz`, `custom_shape_translation`,
  `custom_shape_rotation_euler`, `custom_shape_transform` (display at another bone), `custom_shape_wire_width`
  (1.0 normal, 2.0 for roots/masters), `use_custom_shape_bone_size` (False when the mesh is authored in metres).
  Armature `show_bone_custom_shapes=True`, `display_type='OCTAHEDRAL'` or `'STICK'` for control-less bones.
- Shape language (one shape = one meaning; the animator learns it in a minute):
| Control | Widget | Size rule |
|---|---|---|
| root | flat ring + 4 arrows on ground | radius ~0.5 x character height |
| torso/COG/hips | rounded square/cube or ring around waist | ~0.6 x shoulder width |
| spine/neck/head FK | circle around the bone axis; head = sphere or box | ~0.8-1.2 x bone width, 0.25 x bone length min |
| limb FK | circle perpendicular to the bone | ~1.0 x limb thickness at joint |
| hand/foot IK | box or foot outline at the effector | ~1.2 x hand/foot size |
| pole | small sphere/diamond 1 x limb length off the joint + dashed line (`VIS_` bone, Rigify) | ~0.05 x height |
| finger | small circle per phalanx; one "master" bar/slider for curl | circle ~ finger width |
| face | brows/lids/lips: tiny circles or arrows (move = direction of the shape) | 0.01-0.02 m |
| props / switches | not in the viewport: panel (section 6) | |
- Rules: no widget hides the mesh (wire only, show_in_front on the armature); no two controls with the same
  widget at the same place; arrows show allowed translation (a face control that only moves in Y is a bar);
  rotation-only controls are circles, translation controls are boxes/arrows.
- Size by script: build widgets at unit size, then `custom_shape_scale_xyz` from bone length/limb thickness
  so a re-fit does not need new meshes.
- OWNER RULE (2026-12, "controls must be stylish and convenient, be creative"): the
  table above is the baseline for legibility, not the final look. Every rig gets a themed widget set that
  fits the asset, while the function stays readable. Mech: HUD language (hex clamp foot, targeting-diamond
  pole, compass root, scope-reticle head aim, chevron gimbal, bracket glyphs, tick marks). Creature:
  organic arcs, claw or paw outlines. Weapon: sight rings, trigger bars. Colour by side (L cyan, R magenta,
  centre amber, FK muted). Consistent line weights. Sized to read at default zoom. The owner judges the
  style on the preview sheet; plain default circles or octahedra are a fail.

## 5. Bone collections (replace layers since 4.0) [T][D]
API: `arm.collections.new(name, parent=)`, `coll.assign(bone)`, `coll.is_visible`, `coll.is_solo`,
`arm.collections_all`. A new edit bone joins NO collection: assign explicitly. 5.2 `BoneCollection` has no
colour field (colour lives on bones). Rigify stores panel layout as custom props `rigify_ui_row`,
`rigify_ui_title` and a colour-set reference on the collection [T].
- Generated humanoid [T], visible by default: Torso, Torso (Tweak), Arm.L/R (IK), (FK), (Tweak), Leg.L/R
  (IK), (FK), (Tweak), Root; hidden: ORG, MCH, DEF. Panel rows: Torso 1-2, Arms 4-6, Legs 8-10, Root 13.
- Our minimum for any control rig: `Root`, `Torso`, `Arms IK`, `Arms FK`, `Legs IK`, `Legs FK`, `Fingers`,
  `Face`, `Tweak`, then hidden `MCH`, `ORG`, `DEF`. One collection per (limb x mode), so FK/IK sets toggle
  per limb. Default visible = what is needed for blocking (IK + torso + head + root); FK, tweak, face off or
  on a second panel row. DEF/MCH/ORG always hidden and non-selectable (`bone.hide_select` is not needed when
  hidden). Parent collections for groups (`Arms` > `Arm.L (IK)`...), `is_expanded` on the main ones only.
- Check: every bone is in >=1 collection; every visible collection contains only CTRL bones; DEF only in DEF.

## 6. Properties panel (what the animator toggles) [T][D]
Rigify generates `rig_ui.py` (text datablock, runs on file open if "Auto-Run Python" is on; headless/CLI
generation re-registers it) and shows it in the 3D viewport N-panel > Item: "Rig Main Properties" (per active
limb: `IK-FK` slider, `FK->IK` and `IK->FK` snap buttons each with Action/Clear for frame range bake, `IK
Stretch`, `Toggle Pole`, `IK Parent` and `Pole Parent` pickers) and "Rig Layers" (one button per collection,
laid out by row) [T, screenshot in rig_capture.py sample]. Contents to copy in hand-built rigs:
- Per limb: IK/FK slider (custom prop on a control bone; Rigify 0 = IK, 1 = FK; keep to exactly 0 or 1 in
  keys), snap buttons (both directions, current frame + range), IK stretch 0..1, pole on/off, parent switch
  enum (root / torso / world / head) with snap-preserving operator, `FK follow` (0 = free, 1 = inherits).
- Per rig: collection toggles (one click = hide/show), "reset pose" (clear all pose transforms), "Hide
  MCH/ORG/DEF", mirror-pose paste, facial group solo (brows/eyes/mouth), finger fist/spread sliders,
  eye/head look-at follow weight, `Rest Pose / Pose Position` toggle.
- Implementation: custom props with `id_properties_ui(...).update(min=, max=, soft_min=, description=)`;
  panel = a text datablock with a `bpy.types.Panel` (`bl_space_type='VIEW_3D'`, `bl_region_type='UI'`,
  `bl_category='Item'`, poll = active armature has the marker prop) plus operators for snap. The script must be
  stored in the .blend (`bpy.data.texts[..].use_module=True` registers on load) and the .blend must not
  depend on the plugin repo. Library/linked rigs: use Rigify's own UI, it already handles it.
- Evidence gate: screenshot with the panel visible (rig_capture.py), 1600x900 minimum.

## 7. IK/FK switch with snapping [D][K]
- Structure per limb: FK chain (rotation circles), IK chain (+pole), MCH result chain with Copy Transforms
  from FK and IK weighted by `IK_FK` (driver or Transformation constraint, not a custom-shape trick); DEF
  copies the result chain. Snap FK->IK (when you leave IK): copy IK result pose onto FK bones
  by matrices parent-first (`pb.matrix = result.matrix`, `view_layer.update()` after each). Snap IK->FK: put
  IK target at the FK end bone matrix, pole at the FK knee/elbow plane position (`pole = mid + normal * L`),
  and IK stretch/roll fields to their rest values. Key before and after on the switch frame (both sets) when
  auto-key is on. Roll/pole-angle is stored once on the IK constraint; mirror it for the other side.
- Test numbers: after snapping each direction in 5 poses: end-effector position error <= 1 mm, rotation <= 0.1
  deg, mid-joint (knee/elbow) position <= 2 mm; FK->IK->FK roundtrip drift <= 1e-3 m. Switching with weight
  0 or 1 changes the visible pose by 0 (that is the snap purpose).
- Rigify does this for you (`IK_FK`, snap operators `pose.rigify_*`); for hand-built use the same data layout
  so the same panel code works.
- Owner's out-of-the-box rule (2026-12-03): EVERY chain whose end an artist places by hand works by IK
  out of the box - drag the end and the chain follows logically. Legs: lift the foot -> shin + thigh rotate, knee
  bends toward its pole (not a foot rotating alone). Arms: move the hand -> forearm + upper arm follow, elbow to
  its pole. Head/eyes: a look-at target. Torso: hips control moves the body, spine follows (Rigify torso). Tails,
  tentacles, ropes: spline IK. Deliver limbs in IK (`IK_FK` = 0), the IK effector + pole the most visible
  controls, FK collections hidden by default so the first bone grabbed is the IK one. Verify per limb: move the
  effector 15 cm -> mid joint (knee/elbow) moves >= 5 cm, end follows <= 1 mm, no flip at the pole.

## 8. Zero-rest, dependency, safety [K]
- Every control has loc=0, rot=identity (quaternion or Euler 0), scale=1 at rest; rest pose = bind pose = FK
  and IK coincide. Offsets come from bone placement/roll or a parent offset bone, never from baked pose
  values. Test: after `pose.transforms_clear` the mesh equals rest (max vertex delta <= 1e-5 m).
- Lock what must not move (FK scale, IK rotation locks) with `lock_*` flags; set `rotation_mode` per control
  (QUATERNION for ball joints, XYZ for hinges and the Rigify default for fingers); rotation limits on FK
  hinges from section 10, not on IK controls.
- Dependency cycles = 0 (Blender reports "dependency cycle" in console); control moved by hand never
  breaks another control (parent switching holds it in place).
- Never rely on drivers to a bone the animator keys in a loop; Transformation constraints + custom props.

## 9. Rigify vs CloudRig vs hand-built
| | Rigify (built in 5.2: `addons_core/rigify`) | CloudRig (Blender Studio extension) | Hand-built (our scripts) |
|---|---|---|---|
| Use when | any standard biped/quadruped; fastest to evidence | stylised/production characters, bendy limbs, many parent switches, Blender 4.x/5.0 | creatures, props, spline/tendril, <= 40 bones, exact game skeleton |
| Cost | 222-600 bones, 80+ widgets | extension install (network); [D] README: Add > Armature > CloudRig MetaRigs > Cloud Human, then Object Data > CloudRig > Generate | all by us; most work, full control |
| Panel | auto (`rig_ui.py`) | auto (CloudRig sidebar, own IK/FK + bone collections list) | write section 6 |
| Face | `human` metarig has legacy face; Rigify face rigs (eyes, jaw, lips, teeth, tongue) | separate face rig/shape-key approach | shape keys + jaw/eye bones (facial-shapekeys.md) |
| Export | extra step: game skeleton (rigify_build.py) | same extra step | direct |
CloudRig status [D, 2026-12]: extensions.blender.org add-on `cloudrig`, repo projects.blender.org/Mets/CloudRig, used for
Snow (4.1-4.5) and Storm (5.0, body only). Not installed here; 5.2 compatibility untested: install
`blender -b --command extension install --enable cloudrig` (needs network), then generate with its operator.
Decision: Rigify by default for human/quadruped; hand-built for everything else; CloudRig only on request.

### Rigify headless recipe (5.2, tested in rig_capture.py and rigprobe)
1. `addon_utils.enable("rigify", default_set=True, persistent=False)` (disabled on factory start).
2. `bpy.ops.object.armature_basic_human_metarig_add()` (or `armature_human_metarig_add`, animals in
   rigify_build.ADD_OPS); metarig must be active + selected; fit/place joints (rigging.md steps 1-3).
   `basic_human` has NO fingers and no face: characters with fingers/face need `armature_human_metarig_add`.
   Fitting joints by script: `EditBone.transform` on a subtree double-moves connected children -
   set `use_connect = False` first (or move heads/tails per bone), then reconnect.
3. Metarig bone params before generating: limb `rigify_parameters.segments` (default 2 = one twist split;
   forearm/shin 3 for our twist rule), `bbones` (B-Bone segments, default 10; Blender-only deformation, OFF for
   game export), `rotation_axis` ('auto'/'x'/'z'), `make_custom_pivot`, fk/ik/tweak collection ids.
4. `bpy.ops.pose.rigify_generate()` -> `rig = meta.data.rigify_target_rig`; metarig hidden, rig named `rig`
   (`meta.data.rigify_rig_basename` to rename). The UI text block is `<rig name>_ui.py` (match `*_ui.py`,
   not `rig_ui.py`); it only runs with auto-run scripts on (captures: `rig_capture.py` passes `--enable-autoexec`). Print count of bones/collections (222 / 18 [T]).
5. Customise AFTER generation by script, idempotently (regeneration wipes it): colours (section 3 is already
   Rigify default - override only for studio palette), widget scale (`pb.custom_shape_scale_xyz`),
   collection visibility, extra props. Everything that must survive regeneration goes into metarig
   parameters or a post-generate function in the project generator.
6. Game skeleton + bake: rigify_build.py `--game-skeleton`, retarget/bake (humanoid-retarget.md).

## 10. Anatomical setup (humans; later realistic male/female, A-pose, face, fingers) [K]
- Pose: A-pose 30-45 deg for shoulder deformation; Humanoid import wants T-pose-compatible Avatar (re-pose
  at export, humanoid-retarget.md). Realistic adults 1.65-1.90 m, female hip/shoulder ratio and pelvis
  tilt differ: separate metarigs or one metarig with fitted joint positions, never scale a male rig.
- Joint placement: at the centre of rotation (rigging.md); shoulder centre sits inside the humeral head ~ 4-5
  cm below the clavicle end; hip joint at the femoral head, knee/ankle axes at condyle/malleoli level.
- Axes: hinges (elbow, knee, finger IP) rotate on ONE local axis (roll so it is local X); ball joints
  (shoulder, hip, wrist-radial) 3 axes; twist is always the bone's local Y.
- Typical ROM to set as limits (degrees, adult healthy, from standard goniometry): elbow flex 0-145; forearm
  pronation/supination 80-90 each; shoulder flex 180 / abd 180 / ext 60 / int-rot 70 / ext-rot 90; hip flex 120
  / ext 20 / abd 45 / add 30 / int-rot 40 / ext-rot 45; knee flex 0-135, no hyperextension; ankle dorsi 20 /
  plantar 50; wrist flex 80 / ext 70 / radial 20 / ulnar 30; neck rot 80 each, flex 50 / ext 60; spine total
  per segment 5-12 over 3-5 bones; finger MCP 90 / PIP 100 / DIP 80, thumb CMC 3 axes. Limits go on FK controls
  (`use_ik_limit_*` on IK chains), expressed in the spec; never on DEF.
- Twist distribution (candy-wrapper, [K] + rigging.md game rule): forearm = 3 twist bones driven by the HAND
  roll, weights from elbow to wrist 0.33 / 0.66 / 1.0 (Rigify `segments=3` does the equivalent with B-Bones);
  upper arm = 2 twist bones from the forearm side; thigh 2 (small), shin 1-2; neck 1 optional. Twist is a
  Copy Rotation on local Y only (`use_x=False,use_z=False`, mix = replace, space LOCAL). Unity Humanoid
  does not retarget non-mapped bones: twist bones stay as plain child transforms, so bake them as clip curves
  and import as Generic extras, or accept constraint-less rest (verify in Unity with the handoff probe).
- Shoulder/hip correctives: clavicle auto-follow (clavicle rotation 0.3-0.5 x of arm raise above 90 deg,
  Rigify `FK_limb_follow`), scapula slide optional; pose-space correctives = shape keys driven by the angle of
  the bone (driver on shape-key `value` from a rotation-difference variable or a `Rotational difference`
  with 0..1 range at the max ROM); sculpt the key ONLY after weights and constraints are frozen. Export:
  correctives are Blender-only unless baked to blendshapes with a driver in Unity; judge game value first
  (facial-shapekeys.md "Correctives").
- Face (realistic): jaw bone rotation X 0-25 deg (open ~35 mm at 20 deg) with a mouth-open shape; eyes = 2 bones
  aimed by Damped Track to one `eyes_target` control (+ per-eye offsets); upper/lower lids follow eye pitch
  (lid rotation ~ 0.5-0.7 x eye pitch up, lower lid 0.2-0.3) via Transformation/Copy Rotation, with blink
  control overriding; lips: corner bones x2, upper/lower mid bones, 6-8 tweak controls per lip for hero faces;
  brows 3 per side; cheeks, nose wings, tongue 3-4 bones, teeth with jaw. Prefer bones for controls, shape
  keys for final shape (Unity: 52 ARKit-style blendshapes if lip-sync/face capture is wanted).
- Rigify `human` face traps (5.2.5, rig bench case C) [T]: it generates NO deform eye bone (only `ORG-eye`,
  `MCH-eye`, the `eye.L` aim control): add `DEF-eye.L/R` (Copy Transforms from `ORG-eye.*`, use_deform) for
  the FBX (Humanoid LeftEye/RightEye) and parent the SEPARATE eyeball objects to them (parent_type BONE
  follows the bone TAIL: set `matrix_parent_inverse` from the tail matrix, then check eye centre drift <=
  0.5 mm at 20 deg). The default face fit can put the `jaw_master` hinge at eye height (chin slides back,
  no drop): place the jaw hinge at the ear/condyle in the METARIG and regenerate; moving generated jaw bones
  breaks Rigify's Stretch To chains and zero-rest.
- Correctives: shape keys driven by `TRANSFORMS` variables on the DEF bone, LOCAL space, value 0 at rest
  (shoulder raise, elbow bend at minimum); test the driven value in the pose.
- Fingers: 3 phalanx bones + metacarpal per finger (thumb 3 incl. metacarpal), curl on local X with a master
  slider (Rigify finger masters, orange); spread on Z; thumb its own axes. Humanoid import maps 15 finger bones.
  Rigify `*_master` curls by SCALE; for a scripted fist rotate the `*.01/.02/.03` controls (sign depends on
  roll: test one finger first).
- Hands (rig bench case C fist, measured) [T]: fit EACH finger chain to the mesh finger (knuckle -> farthest
  finger verts; bone vs mesh centroid per phalanx <= 1 cm), not only the hand extreme - 5 cm short bones left
  tips dangling and the fist could not close. A relaxed A-pose hand is already 20-40 deg flexed at the MCP:
  judge/key a fist by ABSOLUTE flexion vs the palm bone (MCP 85, PIP ~85, DIP ~50), not by control rotation.
  After auto weights move cross-finger bleed onto the same phalanx of the vertex's own finger (never just
  delete it; leave the thumb web soft).
- Thumb as pro rigs build it (measured on Blender Studio Rain, CC-BY, and MPFB2 Rigify, 2026-12-02;
  tests/rig_bench/study/hand-study.md) [T]: REST - the metacarpal is NOT in the palm plane: 17-42 deg palmar of
  it and 35-60 deg off the hand axis toward the index; CMC head 12-37 % of palm length distal of the wrist; thumb MCP
  1.5-2.7 cm above the knuckle plane, ~2 cm outside the index knuckle; chain nearly planar. ROLL - thumb local Z ~
  across the palm (tilted ~30 deg distal), local X ~ dorsal normal (= finger roll turned 90 deg about Y); fingers
  curl on local X, thumb joints flex on local Z, thumb local X = ADDUCTION (30 deg sweeps the tip ~5 cm across the
  palm). FIST thumb (owner-approved shape, MPFB hand 2026-12-03): CMC (thumb.01) opposition ~45 deg about local X
  + thumb.02 adduction ~30 about X + FLEX thumb.02 ~30 / thumb.03 ~45 about Z into the palm -> the thumb lies
  across the index/middle middle phalanges. A slider that only sweeps the base (adduction, no MCP/IP flex) was
  rejected by the owner (moves it at the base toward the wrist, does not clench). Too much CMC (60) sinks the
  thumb under the fingers; flex sign: render it, the wrong sign bends the thumb backwards. LIMIT SIGNS: after
  adding Limit Rotation, rotate every joint control +60 and -60 on the deformed mesh and check that the LARGE
  allowed bend goes into the palm (the owner could not bend the thumb: its limits were mirrored, -80..10 instead of
  -10..80). Anatomical: thumb MCP 60, IP 80, hyperextension 10; finger MCP 90, PIP 100, DIP 80.
  HINGE AXIS FROM THE MESH: a phalanx cross-section is wider side-to-side than nail-to-pad; its major PCA axis
  (verts of that DEF bone, middle 20-85 % of the length) is the true hinge. Roll every bone of the chain (ORG/DEF/
  MCH/ctrl) so local Z (thumb) / X (fingers) = that axis (`EditBone.align_roll`); rest skin must not move. The owner
  saw the thumb tip "rotate sideways, not inward": thumb IP axis was 32 deg off (46 % of tip motion sideways). Fingers
  MCP 80-90 / PIP ~85 / DIP ~50: the pad TOUCHES the palm, nothing sinks into it (meshes have no collision; the
  textbook PIP 100 / DIP 70 pushed the last two phalanges through the palm - owner review). Check on the deformed
  MESH: tip rests on the index/middle middle phalanges; no finger verts below the palm surface.
- Hand weights (pros): thenar mass > 90 % thumb bones (Rain Thumb1 91 %, hand 1 %); web shared index metacarpal
  ~44 % / thumb1 27 % / thumb2 14 % / index2 10 %; knuckle blend band 1.6-1.9 cm (2-3 loops). Thenar/web bulge:
  Rain uses corrective helper bones (Stretch To a target driven by thumb rotation) + shape keys driven by finger
  rotation; cheap equivalent = 2 helper bones Stretch To'd by the thumb. Open a close-up (`rig_capture.py --focus
  ORG-hand.L --yaw -90`) of the fist; the numbers alone passed a fist a human called broken.
- Volume/stretch: IK stretch capped (`IK_Stretch` 0..1, max 1.0-1.1 x limb length); Stretch To volume
  `volume='VOLUME_XZ'` only on non-exported cartoon rigs; armature modifier `use_deform_preserve_volume`
  (dual quaternion) and Corrective Smooth are Blender-only: do not sign off a rig that only works with them.

## 11. Testing checklist with numbers (extends skinning.md pose gate)
| Test | Method | Pass |
|---|---|---|
| Zero-rest | clear pose, compare evaluated mesh to rest | max delta <= 1e-5 m; all CTRL loc/rot/scale identity |
| Rest = bind | mesh evaluated vs original verts | max delta <= 1e-5 m |
| UX audit | every CTRL: widget set, palette not DEFAULT, in >=1 visible collection; DEF/MCH/ORG hidden | 0 violations |
| Collections | no empty collection, no CTRL in DEF/MCH | 0 |
| Weights | sum 1 +- 1e-3, <= 4 influences, 0 unweighted, 0 empty DEF groups (rig_check.py) | 0 violations |
| Test poses | stress_poses.py frames + ROM extremes per joint (section 10) | edge-length p99 <= 1.35, max <= 2.0 |
| Volume | cross-section/joint-band volume per pose vs rest | 0.85-1.25 (skinning.md); knee/elbow max flex 0.80 floor |
| Candy-wrapper | forearm/thigh roll 90 deg, ring area at mid-segment vs rest | >= 0.75 with twist bones (target; without twist bones expect < 0.3) |
| Symmetry | mirror poses L vs R, vertex delta | <= 1e-4 m |
| IK/FK snap | section 7 numbers, both directions, 5 poses | pos <= 1 mm, rot <= 0.1 deg |
| Parent switch | switch IK parent at frame N, effector world pos before/after | <= 1 mm |
| Reach | IK hand to 5 world targets in reach, foot plant: no slip | error <= 5 mm; stretch only when beyond reach |
| Loops | cycle first = last | bone delta < 1e-4 (loop_check.py) |
| Export | game skeleton FBX re-import: bone count, no ORG/MCH/CTRL, no leaf bones | = DEF count (+root) |
| Humanoid | 15 mandatory mapped, Avatar valid in Unity | tech-artist probe |
| Panel | screenshot shows panel + bone collections | rig_capture.py, 1600x900 |
Always open the renders: numbers have passed on broken arms (skinning.md).
Rigid-part machines (no skin weights): replace Weights/Volume/Candy-wrapper rows with the joint-limit,
locked-axis-leak, actuator-stroke and collision-in-demo rows of `mech-rig.md` §8; widget preview in
`-b` via bevelled curve tubes (§7). Colour-by-meaning and HUD widgets: `mech-rig.md` §6 (G-454).

## 12. Evidence capture (rig_capture.py) [T]
`blender-mcp/scripts/rig_capture.py` runs a separate GUI Blender (isolated config, no splash) and writes a
window screenshot (viewport + overlay bones/widgets/colours + N-panel Rig UI + bone collections list +
outliner) and a frame series -> GIF (Pillow). `--method opengl` = viewport render with overlays at scene
resolution, no panels. Use window shots for UX evidence, opengl for clean motion frames.
Face/hand evidence needs a close-up: `--focus ORG-head,ORG-jaw --focus-size 0.32` (fist: `--focus ORG-hand.L
--focus-size 0.3`); in a full-body 1600x900 shot jaw, eyes and fingers are a few pixels.

## Sources
- Rigify source, Blender 5.2.5 install `scripts/addons_core/rigify` (ui.py standard colour sets, rigs/limbs
  limb_rigs.py segments/bbones, generated rig measured 2026-12-02). Primary for sections 3, 5, 6, 9.
- Blender manual 5.x: Bone Viewport Display (colours, custom shapes) https://docs.blender.org/manual/en/latest/animation/armatures/bones/properties/display.html
- Blender manual: Rigify Generated Rig Features (red IK / green FK, IK-FK slider 0 = IK, snap buttons, parent
  switching) https://docs.blender.org/manual/en/latest/addons/rigging/rigify/rig_features.html (reached via search
  excerpts; fetch was blocked 403 for the tool, verify page)
- Blender manual: Rigify meta-rigs (Bone Collections UI, colour sets) https://docs.blender.org/manual/en/5.1/addons/rigging/rigify/metarigs.html
- CloudRig README + rig UI: https://projects.blender.org/Mets/CloudRig , https://studio.blender.org/tools/addons/cloudrig/rig-ui ,
  https://extensions.blender.org/add-ons/cloudrig/ (features: IK/FK switching and snapping, bone collection list in sidebar)
- Blender Studio, pose shape keys (corrective keys driven by rig; freeze weights/constraints first)
  https://studio.blender.org/training/blender-studio-rigging-tools/pose-shape-keys/
- Unity manual, Humanoid avatar (>= 15 bones, naming, <= 4 influences) https://docs.unity3d.com/Manual/UsingHumanoidChars.html
- Joint ROM values: standard goniometry (AAOS/Norkin-White); rigger practice items marked [K] are unreferenced, verify before relying.
- Companion in repo: rigging.md, ik-constraints.md, skinning.md (CGDive/Demeter/Wayne Dixon via scenario-labs summaries).
- Accessed 2026-12-02.
