import bpy
rig = bpy.data.objects["RIG-rain"]
w = rig.data.bones["DEF-Hand.L"].head_local.copy()
print("=== RAIN EXPLORE; height", max(v.co.z for v in bpy.data.objects["GEO-rain-body_nomask"].data.vertices) - min(v.co.z for v in bpy.data.objects["GEO-rain-body_nomask"].data.vertices))
print("rig matrix_world", [tuple(round(x, 3) for x in r) for r in rig.matrix_world])
for a in bpy.data.actions:
    print("ACTION", a.name)
for n in ("DEF-Hand.L", "DEF-Index1.L", "DEF-Index2.L", "DEF-Index3.L", "DEF-Index4.L", "DEF-Middle1.L", "DEF-Middle2.L", "DEF-Pinky1.L", "DEF-Pinky2.L", "DEF-Thumb1.L", "DEF-Thumb2.L", "DEF-Thumb3.L",
          "DEF-COR-Thumb_1.L", "DEF-COR-Thumb_2.L", "DEF-COR-Thumb_3.L", "DEF-COR-HLP-Thumb1.L", "DEF-COR-HLP-Thumb2.L", "FK-Thumb1.L", "FK-Index1.L", "CARP-Index.L", "FK-Hand.L"):
    b = rig.data.bones.get(n)
    if not b:
        print(n, "MISSING"); continue
    print("%-22s par=%-22s h=%s t=%s len=%.1fcm deform=%s" % (n, b.parent.name if b.parent else None, [round((x - y) * 100, 1) for x, y in zip(b.head_local, w)], [round((x - y) * 100, 1) for x, y in zip(b.tail_local, w)], b.length * 100, b.use_deform))
for n in ("DEF-Thumb1.L", "DEF-Thumb2.L", "DEF-Thumb3.L", "DEF-COR-Thumb_1.L", "DEF-COR-Thumb_2.L", "DEF-COR-Thumb_3.L", "DEF-COR-HLP-Thumb1.L", "DEF-COR-HLP-Thumb2.L", "FK-Thumb1.L", "FK-Thumb2.L", "FK-Thumb3.L", "CTR-COR-Thumb_1.L", "CTR-COR-Thumb_2.L", "DEF-Index2.L"):
    pb = rig.pose.bones.get(n)
    if not pb:
        continue
    for c in pb.constraints:
        d = {}
        for k in ("subtarget", "target_space", "owner_space", "influence", "use_x", "use_y", "use_z", "rotation_mode", "mix_mode", "use_offset", "map_from", "map_to", "from_min_x_rot", "from_max_x_rot", "to_min_x_rot", "to_max_x_rot", "from_min_z_rot", "from_max_z_rot", "to_min_x", "to_max_x", "head_tail", "use_limit_x", "min_x", "max_x", "use_limit_z", "min_z", "max_z", "pivot_type"):
            if hasattr(c, k):
                v = getattr(c, k)
                d[k] = round(v, 3) if isinstance(v, float) else v
        print("  CON", n, c.type, c.name, d)
    print("  LOCKS", n, "rotmode", pb.rotation_mode, "lock_rot", tuple(pb.lock_rotation), "ik_lim", pb.use_ik_limit_x, pb.ik_min_x, pb.ik_max_x)
# drivers on rig
ad = rig.animation_data
if ad:
    thumb = [d for d in ad.drivers if "humb" in d.data_path]
    print("rig drivers total", len(ad.drivers), "thumb-related", len(thumb))
    for d in thumb[:12]:
        print("  DRV", d.data_path, d.driver.type, d.driver.expression[:80], [(v.name, v.targets[0].data_path[:50]) for v in d.driver.variables])
ip = rig.pose.bones["Properties_IKFK"]
print("Properties_IKFK keys", [(k, ip[k]) for k in ip.keys() if not k.startswith("_")][:30])
print("rig custom props on FK-Thumb1/Hand", [(n, [k for k in rig.pose.bones[n].keys() if not k.startswith('_')]) for n in ("FK-Hand.L", "FK-Thumb1.L", "GRAB-Hand.L", "CARP-Index.L") if n in rig.pose.bones])
for t in bpy.data.texts:
    if t.name == "ReadMe.txt":
        print(t.as_string()[:600])
