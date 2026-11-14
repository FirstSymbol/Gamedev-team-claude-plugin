# Rigging: armature conventions, deform vs control, naming, roll, Rigify, custom rigs
Read when: creating or changing an armature, naming bones, or deciding on Rigify.

## Conventions
- Armature object `<Asset>_Rig`; armature data same name; one armature per asset; mesh parented to it
  with an Armature modifier. Root bone `Root` at the pivot (0,0,0).
- Facing: with the shared static preset (`axis_forward="Z"` + Unity bake axis conversion) Blender
  (x,y,z) → Unity (x,z,y), so Blender +Y becomes Unity forward +Z. Blender's "front" view and `look`
  view "front" show the -Y side. Model the face toward the side the spec names and verify Unity
  forward with an import test (G-125); never assume.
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
