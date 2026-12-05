import bpy, sys
rigname = sys.argv[sys.argv.index("--") + 1]
rig = bpy.data.objects[rigname]
print("=== NAMES", rigname)
defs = [b.name for b in rig.data.bones if b.use_deform]
print("deform count", len(defs))
print("DEF:", " ".join(defs))
# one-side only to cut noise
fk = [b.name for b in rig.pose.bones if b.name.endswith((".L", "_L", ".l")) and any(k in b.name.lower() for k in ("thumb", "hand", "palm", "index", "finger", "fng", "fing")) and not b.name.startswith("DEF")]
print("L hand ctrl/mch:", " ".join(fk[:120]))
print("props rig:", [k for k in rig.keys()][:30])
print("rig_ui?", [t.name for t in bpy.data.texts])
