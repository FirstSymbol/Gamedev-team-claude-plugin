"""Assert that a rig-bench input .blend is a BARE mesh (blender -b): no armature objects, and on every mesh object no
vertex groups, no Armature modifier (no modifiers at all), no parent, no shape keys. Case C additionally needs the two
separate eye objects Eye.L / Eye.R.
Usage: blender -b --factory-startup --python check_input.py -- --blend out/inputs/<case>/human.blend [--case realistic_human]
Prints `INPUTCHECK {json}` and exits 1 on any violation."""
import json
import sys

import bpy

a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
g = lambda k, d=None: a[a.index(k) + 1] if k in a else d
bpy.ops.wm.open_mainfile(filepath=g("--blend"))
bad = []
for o in bpy.data.objects:
    if o.type == "ARMATURE":
        bad.append(f"{o.name}: armature object in the input")
    if o.type != "MESH":
        continue
    if len(o.vertex_groups):
        bad.append(f"{o.name}: {len(o.vertex_groups)} vertex groups")
    if len(o.modifiers):
        bad.append(f"{o.name}: modifiers {[m.type for m in o.modifiers]}")
    if o.parent is not None:
        bad.append(f"{o.name}: parent {o.parent.name}")
    if o.data.shape_keys is not None:
        bad.append(f"{o.name}: shape keys")
if g("--case") == "realistic_human":
    for n in ("Human_Mesh", "Eye.L", "Eye.R"):
        if n not in bpy.data.objects:
            bad.append(f"missing object {n}")
print("INPUTCHECK", json.dumps({"meshes": [o.name for o in bpy.data.objects if o.type == "MESH"], "violations": bad}))
sys.exit(1 if bad else 0)
