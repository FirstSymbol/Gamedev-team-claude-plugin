import bpy
rig = bpy.data.objects["RIG-rain"]
P = rig.pose.bones
ip = P["Properties_IKFK"]
sc = bpy.context.scene
def pr(tag):
    rig.update_tag(refresh={'OBJECT', 'DATA'})
    sc.frame_set(1)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = rig.evaluated_get(dg)
    out = {}
    for n in ("DEF-Hand.L", "DEF-Index2.L", "FK-Hand.L", "FK-Forearm.L"):
        out[n] = tuple(round(x * 100, 1) for x in ev.pose.bones[n].head)
    print(tag, out, "FKupper infl", [round(c.influence, 2) for c in ev.pose.bones["FK-Upperarm.L"].constraints], "FKhand infl", [round(c.influence, 2) for c in ev.pose.bones["FK-Hand.L"].constraints])
pr("IK default")
ip["ik_arm_left"] = 0.0
pr("ik_arm_left=0")
ip["ik_fingers_left"] = 0.0
pr("+fingers 0")
print("rest idx2", tuple(round(x * 100, 1) for x in rig.data.bones["DEF-Index2.L"].head_local))
for d in rig.animation_data.drivers:
    if "FK-Hand.L" in d.data_path and "influence" in d.data_path:
        print("DRV", d.data_path, d.driver.expression, [(v.name, v.targets[0].data_path) for v in d.driver.variables])
