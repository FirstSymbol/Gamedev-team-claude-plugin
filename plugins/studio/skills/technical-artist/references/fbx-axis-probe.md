# FBX axis probe: prove Blender -> Unity facing, handedness, scale and root motion
Read when: a new project, Unity line or Blender/exporter version; any report of models facing
backward, mirrored, rotated -90 X or imported at scale 100/0.01; before changing the FBX preset.

Kit: `scripts/fbx-axis-probe/` (`make_probe.py`, `ProbeTool.cs`, `summarize.py`). Run on a scratch
project or a COPY of the project, never the human's open editor (G-001). ~3-5 min in batch mode.

## Probe
- Blender: a 1.8 m figure facing -Y (nose marker at -Y, left marker at +X), static (`SM_Probe` +
  `MRK_` empties) and rigged (`Root/Hips/Head/Nose/LeftHand`, clip moving `Root` 1 m toward -Y).
- Exports 5 FBX variants: `static_ours`/`rig_ours`(old `Z` + FBX_SCALE_NONE), `rig_ours_apply`
  (+ Apply Transform), `static_theirs`/`rig_theirs` (`-Z` + FBX_SCALE_ALL). Edit `VARIANTS` to test a
  candidate preset.
- Unity: every file imported twice (`_bON`/`_bOFF` = Bake Axis Conversion), Generic rig for `rig_*`,
  instanced at the origin; measures marker world positions, node rotation/scale, skinned bounds and
  root motion from sampling the clip.

## Run (Windows; paths absolute)
```
blender -b --factory-startup --python-exit-code 1 -P <kit>/make_probe.py -- <work>/fbx
Unity.exe -batchmode -nographics -createProject <work>/UnityProbe -quit -logFile <work>/create.log
copy <kit>/ProbeTool.cs -> <work>/UnityProbe/Assets/Editor/
copy each <work>/fbx/<v>.fbx -> Assets/Probe/<v>_bON.fbx and <v>_bOFF.fbx
Unity.exe -batchmode -nographics -projectPath <work>/UnityProbe -executeMethod ProbeTool.Measure -quit -logFile <work>/measure.log
python -I <kit>/summarize.py <work>/UnityProbe/probe_result.json
```
- Batch mode needs a signed-in Unity Hub licence; "Access token is unavailable" = sign in first.
- PASS = faces +Z, left at -X, no mirror, every node scale 1, size 1.8 m, root motion +Z.

## Result 2026-11-15 (Unity 6000.3.28f1, Blender 5.2.4 LTS) -> pack preset (G-125)
| Variant | bake ON | bake OFF |
|---|---|---|
| static `-Z` + FBX_SCALE_ALL + Apply Transform | faces -Z | PASS |
| rig `-Z` + FBX_SCALE_ALL, Apply Transform off | faces -Z, root motion backward | PASS (armature X 270 / Root X 90 cancel) |
| static `Z` + FBX_SCALE_NONE + Apply Transform (old G-125) | faces -Z | faces -Z |
| rig `Z` + FBX_SCALE_NONE (+/- Apply Transform) | faces -Z, node scale 100 | faces +Z, node scale 100 |
- No variant mirrored; wrong variants are 180° yaw turns or scale-100 nodes. Mapping of the pass
  preset: Blender (x,y,z) -> Unity (-x,z,-y).
- `SkinnedMeshRenderer.BakeMesh(m, true)` + `TransformPoint` gives true world bounds; other
  combinations misreport by the node scale (probe bug fixed the same day).

## Sources
- https://docs.unity3d.com/Manual/FBXImporter-Model.html (Bake Axis Conversion, Scale Factor)
- https://docs.unity3d.com/ScriptReference/SkinnedMeshRenderer.BakeMesh.html
- https://docs.blender.org/api/current/bpy.ops.export_scene.html (FBX axis, scale, Apply Transform)
- https://docs.unity3d.com/Manual/EditorCommandLineArguments.html (-batchmode, -createProject, -executeMethod)
- Pack lessons G-001, G-125
