# look-parity: does the asset look the same in Unity URP as in Blender?

Compares numbers, not screenshots: world normal in degrees, albedo, metallic, AO, smoothness and lit frames, part by part.
Names, channels, FBX preset and importer values come from one file, `../texture_contract.json`.
How to use and read it: `references/look-parity.md` of this skill.

**Status.** Run and tested: the Blender side, the comparer, project setup and error reports of the runner. NOT run yet: everything
inside Unity (`LookParity.cs`, `LookParityView.shader`, `ArtImport.cs`); the C# was only compiled against the editor assemblies with
stand-ins for the URP types. The first real run may need a fix. Do not quote a Unity result before a `report.json` exists.

## Check an asset
```
python run_parity.py --unity <Unity.exe> --work <empty folder> --blend crate.blend --objects SM_Crate --maps textures [--fbx SM_Crate.fbx]
```
- `--maps` holds `T_Crate_BaseColor.png`, `T_Crate_Normal.png`, `T_Crate_MaskMap.png`. Without `--fbx` a fresh FBX is exported.
- A scratch Unity project is made in the work folder (a project that this script did not make is refused). Reuse it with `--project`.
- Exit code 0 PASS, 1 FAIL, 2 not checked. Every FAIL line names the cause and the setting to change. Look at `sheet.png` too.
- Unity needs a graphics device: never `-nographics`.

## Check the tool chain (new Unity, Blender or URP version)
```
python run_parity.py --unity <Unity.exe> --work <empty folder> --test 1 [--cases base green_directx ...]
```
Builds an asset with known normals and values, imports it once per entry of `parity_cases.json` and says whether each result is as
expected. `report.json` holds the measured errors per setting. Start with `--cases base`: all cases together write more than 0.5 GB.

## Import art in a real project
1. Copy `ArtImport.cs` and `texture_contract.json` into one `Editor` folder. Unity reimports all textures and models once, because a
   new asset postprocessor changes the import of every file: do it when the team can wait.
2. Put an `art_manifest.json` into the asset's folder. Only files in or below such a folder are touched:
```json
{"schema": 1, "asset": "Crate", "model": "SM_Crate.fbx", "rig": false,
 "materials": [{"name": "M_Crate", "textures": [{"map": "BaseColor", "file": "T_Crate_BaseColor.png"},
   {"map": "Normal", "file": "T_Crate_Normal.png"}, {"map": "MaskMap", "file": "T_Crate_MaskMap.png"}]}],
 "overrides": [{"target": "BaseColor", "key": "maxTextureSize", "value": "1024"}]}
```
   `name` is the material slot in the FBX. `overrides` change a contract value for this folder; `Android.format` style keys set one platform.
3. `-executeMethod ArtImport.BuildAll` (or Tools > Art Import > Build) makes the materials and connects them to the model.
4. `-executeMethod ArtImport.CheckAll -artFolder Assets/Art` lists every wrong importer or material setting, also in folders without a
   manifest. Exit code 1 when there are any.

## Files
| File | Runs in | Does |
|---|---|---|
| `run_parity.py` | host Python | the whole chain, one command |
| `parity_scene.py` | Blender | reference pictures, FBX, manifest; builds the known-answer asset |
| `LookParity.cs`, `LookParityView.shader` | Unity | imports, builds the material, writes the same pictures |
| `parity_compare.py` | host Python or Blender | numbers per part, cause, PASS or FAIL, `sheet.png` |
| `ArtImport.cs` | Unity | importer settings, materials and validator for real projects |

## Limits
- Compares the material on an unshadowed object. Shadows, probes, post-processing and tone mapping are switched off on purpose.
- Mip 0 only (case `mips` shows what mip maps change). Desktop texture formats; check mobile formats with an override.
- The Normal Map node of Cycles bends normals where the low mesh normals turn strongly (0.8 degrees mean on a bevelled block, 2.1 at
  most, Blender 5.3.1). The reference is therefore decoded with plain MikkTSpace; `cycles_node` in the report of the
  known-answer asset shows the difference.
- Maps must use the first UV map of the mesh.
