import bpy
print("=== STRUCT", bpy.data.filepath)
for o in bpy.data.objects:
    extra = ""
    if o.type == 'ARMATURE':
        extra = "bones=%d" % len(o.data.bones)
    if o.type == 'MESH':
        extra = "v=%d vg=%d mods=%s sk=%s" % (len(o.data.vertices), len(o.vertex_groups), [(m.type, m.name) for m in o.modifiers], (len(o.data.shape_keys.key_blocks) if o.data.shape_keys else 0))
    print(o.type, o.name, "hide" if o.hide_viewport or o.hide_get() else "", "par=", o.parent.name if o.parent else None, extra, [c.name for c in o.users_collection])
for a in bpy.data.actions:
    print("ACTION", a.name, len(a.fcurves) if hasattr(a, "fcurves") else "")
for o in bpy.data.objects:
    if o.type == 'ARMATURE':
        names = [b.name for b in o.data.bones if any(k in b.name.lower() for k in ("thumb", "hand", "palm", "index", "f_index"))]
        print("ARM", o.name, "hand-ish bones:", names[:60])
