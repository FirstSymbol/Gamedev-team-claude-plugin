import bpy, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import study_lib as SL
spec = sys.argv[sys.argv.index("--") + 1]
S = SL.SPECS[spec]
rig = bpy.data.objects[S["rig"]]
fr = SL.palm_frame(rig, S)
for f in (1, 4, 7, 10):
    bpy.context.scene.frame_set(f)
    print("== frame", f)
    for n in S["fing_def"]["index"] + S["thumb_def"] + S["fing_ctrl"]["index"][:1]:
        pb = rig.pose.bones[n]
        print("  %-14s head=%s tail=%s" % (n, SL.fmt(SL.to_frame(pb.head, fr)), SL.fmt(SL.to_frame(pb.tail, fr))))
print("props", {k: rig.pose.bones["Properties_IKFK"][k] for k in ("ik_fingers_left", "ik_arm_left")} if spec == "rain" else "")
