# Sockets, attachment systems, pivots, part split, naming
Read when: writing the sockets, attachments, part-split or naming sections of an Asset spec, or
checking sockets/pivots in a delivered model.

## Socket conventions (empties; Unity +Z forward/out, +Y up; follow project naming, e.g. `SOCK_<Name>`)
| Socket | Where | Forward |
|---|---|---|
| Muzzle | centre of the muzzle face, on the bore axis | along the bore |
| Eject | centre of the ejection port | case direction (right, up, slightly back) |
| GripR | palm centre on the main grip | along the bore; +Y up the grip |
| GripL | support-hand contact (handguard/foregrip/device side) | along the bore |
| Sight | aiming point (front post tip / optic centre) | along the line of sight |
| MagWell | mag catch point, top centre of the well | insertion direction (up into the well) |
| Rail_<Pos>_<NN> / Rail_<Pos> | top centre of slot NN, or of slot 0 + pitch | out of the surface |
| Muzzle_Thread | thread shoulder (where a device seats) | along the bore |
| Light, Laser, Screen | lens centre / emitter / screen centre | out of the surface |
| RecoilPivot | shoulder pocket or grip, for procedural kick | along the bore |
| Mount | attachment to body/holster/vest | out of the body |
- Positions in mm in asset space, rounded to 0.5 mm. DCC axis mapping, units and transform apply are
  maker craft: see `studio:blender-mcp-artist` (modeling, static FBX export). Unity imports at
  1 unit = 1 m (Scale Factor 1, Convert Units; Bake Axis Conversion OFF with the pack's Blender preset).
  Blender front (-Y) becomes Unity +Z and Blender +X becomes Unity -X: write socket axes in Unity terms.
- Ask technical-artist for a validator rule if socket names are not checked by the pipeline yet.

## Rail and slot standards (real geometry gives believable spacing; skin stays fictional)
| Interface | Key numbers | Use in spec |
|---|---|---|
| Picatinny (MIL-STD-1913, 1995) | slot width 5.23 mm (0.206 in), pitch 10.01 mm (0.394 in), depth 3.00 mm; profile width max 21.2 mm (0.835 in) | snap attachments to slot index × 10.01 mm |
| NATO accessory rail (STANAG 4694, 2009) | metric, backward-compatible with 1913 | same pitch in practice |
| M-LOK (2014) | slots ~32 × 7 mm, ~8 mm apart | handguard accessories, no full-length rail |
| Muzzle thread | device seats on the shoulder | device length moves the muzzle socket |
- Fictional rails keep one pitch per game so attachments can be positioned by index in code.
- Mark slot 0 and count direction (rear → front) in the spec; attachments list allowed slot ranges.

## Attachment system rules
- Each attachment is its own asset with origin at its mount interface (rail clamp centre on the rail
  top; thread shoulder for muzzle devices) and carries override sockets with the base names: a
  suppressor carries `Muzzle`, a foregrip `GripL`, an optic `Sight`, a light `Light`. Code uses the
  attachment socket when present (unity-developer).
- Compatibility matrix in the spec: slot × attachment, plus conflicts (optic vs folding irons,
  foregrip vs underbarrel device, long mag vs bipod/ground, light vs support hand).
- Optics: per optic, aiming-point height over the rail top (mm), eye relief, reticle type; ADS offset
  is per optic; backup irons fold (part with hinge pivot) or hide when an optic is mounted.
- Muzzle devices: added length (mm) moves the flash origin; check near-clip margin only at Inspect.
- Magazines: each variant lists length below the well, hand pose change (if any) and reload clip
  impact; same `MagWell` contact point for all variants.
- Every attachment states: tris/slots (budgets-lod), seen map, which clips change (reload with drum,
  ADS with optic), events it adds (laser toggle).

## Pivots (origins)
- Held item: origin at `GripR` palm centre. World prop: base centre on the floor. Wall prop: wall
  contact centre. Attachment: mount interface. Detachable part (mag, cell): its attach point, so swaps
  line up without per-variant offsets.
- Hinged part: origin on the hinge axis, local axis along it. Sliding part: origin at rest position,
  local axis along the travel. Rotating knob/cylinder: origin on the rotation axis.
- Pivot error tolerance: ≤ 0.5 mm off the axis for parts seen in first person (a 1 mm offset on a
  90° hinge shows as wobble).

## Part split for rigging
- Split = every part that moves relative to another in any clip, plus every detachable part. Static
  parts merge into one body mesh (fewer draw calls).
- Example hierarchy (generic closed-bolt rifle):
  `Root(GripR) > Body; Part_Trigger; Part_MagRelease; Part_Selector; Part_Bolt > Part_ChargingHandle;
  Part_Mag (detachable); Part_BoltCatch; Part_DustCover; SOCK_*`.
- One bone per rigid part (100 % weight); skin only what bends (sling, cable, cloth). Rig craft:
  `studio:blender-mcp-animator` (rigging, weapons-fp).
- Parts that only one clip needs (inspect-only cover) still get a pivot; parts no clip moves stay merged.
- Decide before modeling whether the viewmodel is mirrored so the bolt/charging side faces the camera
  (some studios do); it flips markings, ejection side and the world-model match.

## Naming (defaults; the project's asset-naming rules win)
| Thing | Pattern | Example |
|---|---|---|
| Asset / part mesh | `<Asset>_<Part>` | `RifleA_Bolt` |
| Bone | `Part_<Part>` | `Part_Bolt` |
| Socket | `SOCK_<Name>` | `SOCK_Muzzle` |
| Attachment | `ATT_<Slot>_<Name>` | `ATT_Optic_Reflex01` |
| LOD | `<Mesh>_LOD<N>` | `RifleA_Body_LOD1` |
| Collider | project rule (e.g. `COL_<Name>`) | `COL_RifleA_Box` |
| Event | `On<Verb>` | `OnMagIn` |

## Checks (as checker)
1. Every socket in the spec exists once, correct parent, position within 0.5 mm, axis direction right.
2. Muzzle socket on the bore axis (≤ 0.5 mm); Sight socket on the ADS line; GripR/L match hand poses.
3. Each attachment overrides only the sockets it should; matrix conflicts covered by a rule.
4. Pivots on real axes (rotate the part 90° in capture: no drift); split matches the moving-part table.

## Sources
- https://en.wikipedia.org/wiki/Picatinny_rail (slot width, pitch, depth; STANAG 4694)
- https://www.shootingillustrated.com/content/is-your-rail-truly-mil-spec (1913 tolerances, 0.835 in max width, 2012)
- https://en.wikipedia.org/wiki/M-LOK (slot size, spacing, 2014)
- https://docs.unity.com/en-us/engine/current/manual/assets-and-media/asset-types/models/importing/fbximporter-model (units, axis conversion)
- https://blog.unity.com/games/advanced-animation-rigging-character-and-props-interaction (weapon bone, hand IK targets)
- https://80.lv/articles/thoughts-on-weapons-for-games (moving parts facing the player, 2019)
