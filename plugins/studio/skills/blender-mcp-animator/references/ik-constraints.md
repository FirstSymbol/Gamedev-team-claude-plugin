# IK/FK and constraints (Blender side; all baked before export)
Read when: adding IK, poles, IK/FK switching, spline IK, or any bone constraint.

## Principle
Constraints do not travel to Unity. The FBX exporter bakes the evaluated pose of exported bones per
frame (`bake_anim=True`), so constraints live on control/mechanism bones or on deform bones, and only
deform bones are exported. Runtime IK in Unity (foot placement, look-at, hand on grip) is
unity-developer's (Animation Rigging package).

## IK constraint
```python
pb = rig.pose.bones["Leg_L_Lower"]
c = pb.constraints.get("IK") or pb.constraints.new("IK")
c.target, c.subtarget = rig, "IK_Leg_L"           # target bone at the chain end
c.pole_target, c.pole_subtarget = rig, "POLE_Leg_L"
c.pole_angle = -1.5708                             # radians; tune until the knee points at the pole in rest
c.chain_count = 2                                  # bones affected counting up from owner; 0 = to root
```
- Chain length: 1 = owner only, 2 = owner + parent, 0 = all ancestors (rarely wanted).
- Pole target sets the chain's plane (elbow/knee direction). Wrong pole angle = chain twists in rest:
  check the rest pose is unchanged after adding IK (print max bone matrix delta).
- Pre-bend the rest pose; limit rotation (`pb.lock_ik_x`, `use_ik_limit_x` + `ik_min_x/ik_max_x`) to
  the spec's ROM.
- `IK_`/`POLE_` bones: not parented inside the chain (parent to `Root` or a `CTRL_` bone), `use_deform=False`.

## IK/FK switch
Custom property on a control bone (`pb["ik_fk"] = 1.0` with `id_properties_ui("ik_fk").update(min=0,
max=1)`), driver on the IK constraint `influence`; for snapping, FK bones with Copy Transforms from MCH
IK copies. Keep it simple: most game clips need either IK or FK per chain, not switching.

## Other constraints
| Constraint | Use | Notes |
|---|---|---|
| Damped Track | aim a bone (head, eye, turret) at a target with minimal twist | best "look at"; `track_axis="TRACK_Y"` |
| Copy Rotation / Copy Transforms | drive deform bones from controls; mirrored/offset motion | owner/target space LOCAL for layered motion |
| Limit Rotation / Limit Distance | enforce ROM from the spec | `use_transform_limit` also limits transform tools |
| Spline IK | tendrils, tails, root chains, cloth strips | fits a connected chain to a curve; `chain_count` = bones; animate curve hooks; read y-scale mode enum |
| Stretch To | squash/stretch rubber parts | bakes as scale curves: confirm Unity scale curves are wanted |
| Child Of | grabs, attachments, parent switching (hand ↔ weapon part) | key influence on whole frames; bake carefully |

## Spline IK recipe (tendril/root chains)
1. Connected chain of N bones along the path; curve object with N+1 points (`<ASSET>_CRV_<n>`).
2. Constraint on the LAST bone: `SPLINE_IK`, `target=curve`, `chain_count=N`.
3. Hook each curve point to a `CTRL_` bone (Hook modifier) and animate controls, or animate curve shape keys.
4. Bake to deform bones (the FBX bake does this); exclude the curve and controls from export.

## Rigid-part limbs (machines, mechs, spiders)
Two-pass IK + pole slider + per-joint Limit Rotation instead of `ik_stiffness` (G-453); full
recipe and verifier: `mech-rig.md` §3-4.

## Sources
- https://docs.blender.org/manual/en/latest/animation/constraints/tracking/ik_solver.html (chain length, pole target)
- https://docs.blender.org/manual/en/latest/animation/constraints/tracking/spline_ik.html
- https://docs.blender.org/manual/en/latest/animation/constraints/tracking/damped_track.html
- https://docs.blender.org/api/current/bpy.types.KinematicConstraint.html
- https://docs.blender.org/api/current/bpy.types.SplineIKConstraint.html
- https://docs.unity3d.com/Packages/com.unity.animation.rigging@1.3/manual/index.html (runtime rigging; verify version)
