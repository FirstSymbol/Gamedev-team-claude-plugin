# Facial and corrective shape keys: ARKit-style sets, visemes, drivers, Unity blend shapes
Read when: a spec asks for facial expressions, lip sync, eye blinks, corrective shapes on joints,
or any blend shape that must reach Unity. Bones vs blend shapes for the face is the spec's call
(`studio:creature-designer`, unity-rig-plan §Face).

## Choose the set
| Need | Set | Notes |
|---|---|---|
| Face capture or many expressions | ARKit-style 52 (Apple `ARFaceAnchor.BlendShapeLocation`) | eyes 14, jaw 4, mouth 23, brows 5, cheeks 3, nose 2, tongue 1; use the exact camelCase names (`eyeBlinkLeft`, `jawOpen`, `mouthSmileLeft`) so capture tools map without a table |
| Lip sync only | viseme set from the chosen lip-sync tool (often ~15 visemes; verify the tool's list) + `eyeBlink` L/R | names and count from the tool, not invented |
| Stylised / mobile | 6-12 keys: blink L/R, brows up/down, smile, frown, jaw open via bone, 2-4 mouth shapes | cheapest; most games need no more |
| Joint correctives | one key per problem pose (elbow 120°, knee 130°, shoulder up) | driven by bone angle |
- Jaw open: bone (weights) + `jawOpen` shape for lips/cheeks; ARKit `mouthClose` is a corrective meant
  to be combined with `jawOpen` (closes lips while the jaw is open).
- Eyes: bones with Damped Track for look direction; lids follow by correctives, not by look shapes.

## Author by script (deterministic)
- `ob.shape_key_add(name="Basis", from_mix=False)` once, then one key per shape; write offsets with
  numpy: `kb.data.foreach_get("co", buf)`, add the delta, `foreach_set` (`studio:blender-mcp`, bpy-performance).
- Left/right split: author the symmetric shape, then two keys with a vertex-group mask whose weight
  fades across the midline over a 2-4 cm band (starting point), or Blender's Flip (Topology) for
  meshes that are not perfectly symmetric (Blender manual: Flip needs symmetric vertices).
- Keep `slider_min = 0`, `slider_max = 1`, `relative_key = Basis` unless the spec needs overshoot.
- Shape keys evaluate before the Armature modifier: author in rest pose. A corrective sculpted in
  the posed state must be converted to rest-space offsets (inverse of the skinning at that pose;
  verify the tool/script used) or it double-transforms.

## Correctives with drivers
```python
kb = ob.data.shape_keys.key_blocks["Corr_Elbow_L_120"]
d = kb.driver_add("value").driver; d.type = "SCRIPTED"
v = d.variables.new(); v.name = "a"; v.type = "ROTATION_DIFF"   # or TRANSFORMS with rotation in LOCAL_SPACE
v.targets[0].id, v.targets[0].bone_target = rig, "UpperArm_L"
v.targets[1].id, v.targets[1].bone_target = rig, "LowerArm_L"
d.expression = "min(max((a - 1.2) / (2.1 - 1.2), 0), 1)"        # radians: 0 at ~69°, 1 at ~120°
```
- Drivers do not travel through FBX. For Unity either bake the corrective value into each clip (key
  the shape value per frame from the driver, then remove the driver before export) or hand the
  driver table (key, bone, axis, angle range) to unity-developer for a runtime driver. State which.

## What reaches Unity
- FBX exports shape keys as blend shapes; Unity Import BlendShapes on; Import Deform Percent brings
  the imported weights (else 0). Blend-shape weight curves arrive only if the Key datablock's
  action is exported with the clip - test on the first import (animation.md).
- Unity blend-shape weights run between the model's frame min/max, usually 0-100 from DCC files
  (Blender 1.0 → Unity 100); tell unity-developer the scale.
- Blend Shape Normals should match the Normals setting; importing blend-shape normals needs
  smoothing groups in the FBX (Unity Manual). With the pack's normals-only export, expect technical-artist
  to choose Calculate (same logic as mesh normals) or to request smoothing-group export; Tangents
  Calculate if blend shapes need tangents (Unity Manual, FBX Model tab). Record the choice at first import.
- A Basis-only key turns a static mesh into a SkinnedMeshRenderer: delete empty keys.
- Cost: every active blend shape is evaluated per frame on the skinned mesh; keep the count to the
  spec and remove keys with zero delta.

## Checks before handoff
- Print per key: max vertex offset (mm), vertices moved, L/R pair mirror error (< 0.1 mm).
- Combination test: jawOpen + smile, blink + browDown, corrective + its pose: no lip, lid or teeth
  intersection in a `look` close-up.
- Name list equals the spec/capture set exactly (diff the lists).
- Driver-baked correctives: value curve 0 at rest, 1 at the problem pose.

## Beginner mistakes
- Keys sculpted on a posed mesh without rest-space conversion → shapes fly off when posed.
- Renaming ARKit keys "for clarity" → capture tools stop mapping.
- One symmetric blink → no winks or asymmetric expressions later; split L/R from the start.
- Drivers left in the file as the only corrective logic → nothing happens in Unity.
- Dozens of unused keys on a mobile character → CPU/GPU cost for nothing.

## Sources
- https://developer.apple.com/documentation/arkit/arfaceanchor/blendshapelocation (52 locations; free docs)
- https://docs.blender.org/manual/en/latest/animation/shape_keys/shape_keys_panel.html (relative keys, range, vertex group, Flip, Apply)
- https://docs.blender.org/manual/en/latest/animation/drivers/index.html (driver variables; verify per version)
- https://docs.unity.com/en-us/engine/current/manual/assets-and-media/asset-types/models/importing/fbximporter-model (Import BlendShapes, Deform Percent, Blend Shape Normals)
- https://docs.unity.com/en-us/engine/current/script-reference/unityengine/skinnedmeshrenderer/setblendshapeweight (weight range from the model)
