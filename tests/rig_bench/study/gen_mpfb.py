"""Run inside Blender with isolated MPFB profile: blender -b --factory-startup --python gen_mpfb.py -- <out_dir>
Generates MPFB2 male+female with Rigify human rig, saves .blend each."""
import sys, os, bpy, addon_utils
out = sys.argv[sys.argv.index("--") + 1]
print(bpy.ops.preferences.addon_enable(module="rigify"))
print(bpy.ops.preferences.addon_enable(module="bl_ext.user_default.mpfb"))
from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.targetservice import TargetService
from bl_ext.user_default.mpfb.services.rigservice import RigService

for label, gender in (("male", 1.0), ("female", 0.0)):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    d = TargetService.get_default_macro_info_dict()
    print("macro keys", list(d.keys()))
    d["gender"] = gender
    d["age"] = 0.5
    d["muscle"] = 0.5
    d["weight"] = 0.5
    d["proportions"] = 0.5
    base = HumanService.create_human(mask_helpers=False, detailed_helpers=True, extra_vertex_groups=True, feet_on_ground=True, macro_detail_dict=d)
    base.name = "mpfb_" + label
    meta = HumanService.add_builtin_rig(base, "rigify.human", import_weights=True)
    print("metarig", meta, len(meta.data.bones))
    rig = RigService.generate_rigify_rig(meta, name="rig_" + label, meta_rig_action="keep")
    print("generated", rig, rig.name if rig else None)
    if rig:
        base.parent = rig
        for m in list(base.modifiers):
            if m.type == 'ARMATURE':
                m.object = rig
        if not any(m.type == 'ARMATURE' for m in base.modifiers):
            m = base.modifiers.new("Armature", 'ARMATURE'); m.object = rig
        print("vgroups sample", [g.name for g in base.vertex_groups][:12], len(base.vertex_groups))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "mpfb_%s_rigify.blend" % label))
