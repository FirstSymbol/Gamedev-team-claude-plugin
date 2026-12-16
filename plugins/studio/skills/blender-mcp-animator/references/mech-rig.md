# Mechanical / rigid-part rigs: joints.json to a verified, animator-ready rig
Read when: rigging a machine, robot, vehicle, turret, mech or any asset made of rigid parts (no skin
weights) that an animator will pose by hand. Proven on a large multi-legged walker (112 parts,
59 joints, 26 actuators, 337 bones). The project's own builder, verifier, preview and panel scripts
are written per asset in the project's Blender tools folder from this recipe (none ships in the pack).
Rules: G-436, G-441, G-453, G-454.

## Scale to the asset
| Asset | What applies |
|---|---|
| 1-3 rigid parts (door, lever, turret, chest lid) | §1 joints.json (or the spec table), §2 DEF + one CTRL each, §3 limits, `rig_check.py` + a pose strip; no phases, panel, widget sheet or GIF |
| Machine / vehicle with chains, actuators, links | everything below; widgets + sheet + GIF when an animator will pose it |
| Character or creature handed to animators | everything below + rig-ux.md |

## 0. Phase flow (big rigs: each phase = separate agent + checkpoint, owner approves between)
1. Design: blockout as data (`joints.json`) + FK/BVH collision sweep (artist `modeling.md`, G-447).
   Checkpoint: contact sheet + sweep result `0 of N poses collide`.
2. Detail + materials + renders on the SAME part names; never move a pivot. Checkpoint: renders.
3. Rig + verify + preview sheet + walk GIF. Checkpoint: `VERDICT: PASS` + sheet + GIF.
Rig edits go into the builder script and are rebuilt; hand edits in the .blend are lost.

## 1. joints.json = single source of truth
Written by the design script, read by the builder, the verifier and the UI. Schema that worked:
- `conventions` (units, facing, up, left = +X `.L`, naming `<Part>.<index>.<L|R>`, rotation order,
  leg frame, pitch sign), `parts[]` (name, parent, group, pivot, role), `joints[]` (name, parent,
  pivot, kind, drive, `axes[]` {axis, min, max}), `actuators[]` (name, drives_joint, cylinder, rod,
  cylinder_parent, rod_parent, anchors, stroke), `show_poses`, `stats`, `checks`.
- Limits live ONLY here; the builder asserts `min <= 0 <= max` (rest inside range) and the verifier
  reads the same file, so a limit change cannot drift between rig and test.
- `links[]` = dependent parts (caps, sliding plates, segmented columns, twist sleeves, gears) from
  the artist (`blender-mcp-artist` creative-brief.md §4): each row = one driver or constraint
  (`gain * driver angle + offset`, clamped); the verifier checks every row in every pose.
- Mirror deviation recorded in `checks` (1e-7 m): build `.R` from `.L` by script.

## 2. Bone layers
| Layer | Bones | Notes |
|---|---|---|
| DEF | one per rigid part, named exactly like the part | part is bone-parented (`parent_type="BONE"`), `matrix_parent_inverse` from rest matrices, object transforms locked, `hide_select=True`. No skin weights at all |
| MCH | IK solver chains, roll/tilt pivots, foot target, actuator anchors | collection `Mechanics`, hidden; animator never touches |
| CTRL | `CTRL_`/`IK_`/`FK_` with widgets | the only selectable bones; lock scale, lock unused loc/rot axes |
- Bone axes: hinge = bone X on limb bones, so a joint limit is one `ik_min_x/max_x` pair. Write a
  `blim(part)` that converts joints.json axes to bone axes once and use it everywhere.
- Part rest pose after rig build must equal blockout: print max part-matrix delta (target < 1e-3 mm).

## 3. Limits on every layer
```python
c = pb.constraints.new("LIMIT_ROTATION"); c.owner_space = "LOCAL"       # on EVERY DEF joint bone
for ax, a in enumerate("xyz"):
    lo, hi = lims.get(ax, (0, 0)); setattr(c, "use_limit_"+a, True)
    setattr(c, "min_"+a, radians(lo)); setattr(c, "max_"+a, radians(hi))
c.use_transform_limit = True            # on CTRL/FK bones too: the gizmo stops at the limit
# IK solver chain: lock_ik_y = lock_ik_z = True; use_ik_limit_x; ik_min_x/max_x; ik_stretch = 0
```
- Stretch OFF (`ik_stretch = 0`, `use_stretch = False`): out-of-reach foot = leg fully extended, the
  control separates from the foot. Document that in the guide as normal, with a measured example.
- Both IK and FK paths clamp, so no control can push a joint past its mechanical stop.

## 4. IK recipe
- Two-pass IK, never `ik_stiffness` bias (G-453): pass 1 = N-bone IK on `MCH_IK_*` to the foot
  target (exact, `iterations = 500`, `use_tail=True`); pass 2 = `MCH_K_*` chain whose first hinge
  = pass-1 angle (Copy Rotation, mix AFTER) + pole offset driven from the pole bone, then a shorter
  IK (chain_count N-1) to the SAME target so the foot stays on target.
- Pole as a 1-axis slider: pole bone `lock_location = (True, True, False)`, driver
  `rot = -z * POLE_GAIN` (0.6 rad/m). Up = knee up. Guide says it is an offset, not a pole target.
- Hip yaw automatic: `LOCKED_TRACK` (TRACK_X, lock Z) to the foot target + Limit Rotation.
- IK/FK switch: float `ik_fk` 0..1 on the foot control; driver `1 - f` on the influence of the Copy
  Rotation (DEF <- MCH) while FK rings are always copied underneath. Show FK rings only in the FK
  collection; the panel toggles it.
- Foot roll/tilt: props `roll` (-30..30), `tilt` (-25..25) on the foot control, drivers rotate
  nested MCH pivots (`RollOut` = max(r,0), `RollIn` = min(r,0), `Tilt`); foot orientation from the
  ground target (WORLD copy-rotation) so it stays flat.
- Aim parts (head to an aim control): Damped Track + `head_track` 0..1 slider as influence.

## 5. Actuators and hoses
- Piston = two DEF bones (cylinder, rod), each `DAMPED_TRACK` (TRACK_X) to an MCH anchor empty
  carried by the OTHER part's bone: both halves always point at each other, stroke follows the joint.
  Stroke = distance between anchors; verify it stays inside [min, max] of the joints.json pair.
- Hoses: curve objects with Hook modifiers to the two end parts' bones, or hooks on the end rings;
  keep slack in the rest curve so the full joint range does not pull them taut.
- Measure the hose gap on a rest-identified end ring carried rigidly with its part, never on
  `to_mesh` vertex order or on a hook empty (G-454).

## 6. Widgets, colours, collections, panel (see `rig-ux.md` §3-6 for the general rules)
- HUD-style custom shapes built by script (`wgt(name, polys)`: compass for root, hex frame for
  body, hex clamp for foot, diamond reticle for pole, small ring for FK, chevron arc for gimbal);
  `custom_shape_wire_width` 1.5-2.5, `use_custom_shape_bone_size = False`.
- Colour = meaning: L cyan, R magenta, centre amber, FK rings muted (same hue, lower value).
  Store the colour in the bone (`pb["ctrl_color"]`) so the headless preview can reuse it.
- Collections: Main, Body, Legs.IK, Legs.FK (hidden by default), Face/Mouth, Mechanics (hidden),
  Deform (hidden). `arm.display_type = "STICK"`, `rig.show_in_front = True`.
- N-panel (`<Rig>_rig_ui.py`) stored as a text block with `use_module = True` (Register). It finds
  the rig by `arm["rig_id"]`, has IK/FK sliders per leg + All IK/All FK, roll/tilt of the selected
  foot, head tracking, mandibles, layer toggles, Select All Feet, Reset Pose. Auto Run Python must be
  on; the guide says so and gives the fallback (Text Editor, Run Script once).
- Rest pose at frame 0, demo action `Walk_Demo` (fake user) from frame 1; never overwrite it.

## 7. Headless widget preview (`rig_render.py` idea)
Workbench cannot draw custom shapes in `-b`. Convert each visible control's widget mesh edges into
POLY curve splines with a bevel (coloured tubes via `ob.color` from `ctrl_color`), transformed by
`rig.matrix_world @ pb.matrix`, over the model, then render overview, IK and walk views; combine
into a sheet + GIF with Pillow. Delete the overlay objects afterwards (nothing saved to the blend).

## 8. Verification (headless, read-only, prints `VERDICT: PASS|FAIL`)
Measure the PARTS (matrix_world of mesh objects), not the bones. Pose torture, then the demo clip:
- limits: every joint angle vs joints.json (tol 0.05 deg) and rotation leaking onto locked axes
  (tol 0.1 deg) at rest and in all poses;
- strokes of all actuators inside range (tol 0.1 mm); actuator aim error; hose gaps (tol < 0.3 mm);
- poses: foot grid (reach beyond the limits: -0.5..0.8 m), roll/tilt extremes, pole extremes with
  coxa +-40, body move/tilt, root move, 12 random FK poses at +-200 deg, head/mouth extremes;
- rest restored after reset (< 1e-3 mm); IK feet on target in the demo (384 of 384);
- demo clip: 0 part collisions (BVH over the design checker), loop seam delta (frame 49 = frame 1),
  ground contact on stance feet, no sliding;
- numbers in the guide (poses, samples, worst limit overshoot) come from this run, not from memory.
- Reset every pose bone before each pose set (G-235); a frame-by-frame look at the sheet/GIF closes
  the gate, numbers alone miss visual defects (G-236).

## 9. Deliverables
`<asset>_rigged.blend`, `RIG_GUIDE.md` (first run, colours table, controls table, switches, limits as
normal behaviour with measured examples, demo clip, rebuild + verify commands, last check numbers),
widget sheet PNG, demo GIF, `verify.json`. Guide language = the owner's.

## Example values from the multi-legged walker (do not copy blindly)
Segment names (Hip, Coxa, Femur, Tibia, Tarsus, Foot), 8-leg tetrapod gait (48 frames, stride
0.34 m, lift 0.15 m), mouth parts, abdomen gimbal with twin actuators, POLE_GAIN 0.6.
Reuse the structure, replace the vocabulary.

## Sources
- https://docs.blender.org/manual/en/latest/animation/constraints/transform/limit_rotation.html
- https://docs.blender.org/manual/en/latest/animation/constraints/tracking/locked_track.html
- https://docs.blender.org/manual/en/latest/animation/constraints/tracking/damped_track.html
- https://docs.blender.org/manual/en/latest/animation/constraints/tracking/ik_solver.html
- https://docs.blender.org/manual/en/latest/animation/drivers/index.html
- In-house walker rig build and verifier run, 2026-12-05 (lessons G-441, G-453, G-454).
