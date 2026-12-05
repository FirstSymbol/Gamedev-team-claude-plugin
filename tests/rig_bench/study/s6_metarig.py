import bpy
print(bpy.ops.preferences.addon_enable(module="rigify"))
meta = bpy.data.objects["mpfb_male.metarig"]
for n in ("thumb.01.L", "f_index.01.L", "f_pinky.01.L", "palm.01.L", "upper_arm.L", "forearm.L", "hand.L", "spine.004", "shoulder.L", "thigh.L"):
    pb = meta.pose.bones.get(n)
    if not pb:
        continue
    rp = pb.rigify_parameters
    d = {}
    for k in rp.bl_rna.properties.keys():
        if k in ("rna_type", "name"):
            continue
        try:
            v = getattr(rp, k)
        except Exception:
            continue
        if isinstance(v, (int, float, str, bool)) and not str(k).startswith(("rig_", "skin_", "relink", "bbones")) :
            d[k] = v
    keep = {k: v for k, v in d.items() if any(s in k for s in ("primary", "make", "bbone", "segments", "tweak", "ik_", "fk", "extra", "rotation", "limb", "stretch", "volume", "auto", "copy", "finger", "thumb", "use_"))}
    print("META", n, pb.rigify_type, "rotmode", pb.rotation_mode, keep)
    b = meta.data.bones[n]
    print("   roll axes: X", tuple(round(c, 2) for c in b.matrix_local.col[0][:3]), "Z", tuple(round(c, 2) for c in b.matrix_local.col[2][:3]))
