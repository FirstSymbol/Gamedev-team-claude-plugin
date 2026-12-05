import bpy, math, os
# Output dir: $HAND_SCR, else ./out next to this script.
SCR = os.environ.get("HAND_SCR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
os.makedirs(SCR, exist_ok=True)
R = math.radians; TL = 0.045
rig = bpy.data.objects["RIG_Human"]; P = rig.pose.bones
FING = ("thumb", "index", "middle", "ring", "pinky")
rig.animation_data_create()
act = bpy.data.actions.new("A_Human_HandV3"); rig.animation_data.action = act

def sl(f, vals, fr):
    for n in FING:
        pb = P[f"curl_{n}.L"]; pb.location.y = vals.get(n, 0.0) * TL; pb.keyframe_insert("location", index=1, frame=fr)

def rot(bone, axis, deg, fr):
    pb = P[bone]; e = [0, 0, 0]; e["xyz".index(axis)] = R(deg); pb.rotation_euler = e; pb.keyframe_insert("rotation_euler", frame=fr)

# poses, each held 3 frames: 1-3 slider 0, 4-6 0.5, 7-9 1.0, 10-12 open, 13-15 index PIP 90, 16-18 middle spread 15, 19-21 thumb slider 1, 22-24 open
allv = {n: 1.0 for n in FING}
poses = [(1, 0.0, {}), (4, 0.5, None), (7, 1.0, None), (10, 0.0, {}), (13, 0.0, {}), (16, 0.0, {}), (19, 0.0, {"thumb": 1.0}), (22, 0.0, {})]
for fr, v, d in poses:
    vals = {n: v for n in FING} if d is None else d
    for k in (fr, fr + 2):
        sl(None, vals, k)
for fr, deg in ((1, 0), (13, 90), (16, 0)):
    for k in (fr, fr + 2):
        rot("f_index.02.L", "x", deg if fr == 13 else 0, k)
for fr, deg in ((1, 0), (16, 15), (19, 0)):
    for k in (fr, fr + 2):
        rot("f_middle.01.L", "z", deg if fr == 16 else 0, k)
fcs = [fc for l in act.layers for st in l.strips for cb in st.channelbags for fc in cb.fcurves]
for fc in fcs:
    for kp in fc.keyframe_points:
        kp.interpolation = "CONSTANT"
bpy.context.scene.frame_start = 1; bpy.context.scene.frame_end = 24
bpy.ops.wm.save_as_mainfile(filepath=SCR + "/hand_v3_anim.blend", copy=True)
print("@@A saved")
