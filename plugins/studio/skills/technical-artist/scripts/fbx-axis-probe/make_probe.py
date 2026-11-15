"""Build a facing/handedness probe (static + rigged) and export FBX variants for the Unity axis test.

Blender convention: character faces -Y, Z up, left hand at +X.
Correct Unity result: faces +Z (nose z > 0), left hand at -X, height 1.8, scale 1, root motion toward +Z.
Usage: blender -b --factory-startup --python-exit-code 1 -P make_probe.py -- <out_dir>
"""
import json
import os
import sys

import bmesh
import bpy
from mathutils import Matrix

out = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
os.makedirs(out, exist_ok=True)

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)

# parts: name, center, size, bone
PARTS = [
    ("base", (0, 0, 0.05), (0.5, 0.3, 0.1), "Root"),
    ("body", (0, 0, 0.7), (0.5, 0.3, 1.2), "Hips"),
    ("head", (0, 0, 1.55), (0.3, 0.3, 0.5), "Head"),
    ("nose", (0, -0.25, 1.5), (0.1, 0.2, 0.1), "Nose"),
    ("left", (0.35, 0, 1.0), (0.2, 0.1, 0.1), "LeftHand"),
]


def build_mesh(name, groups):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    spans = []
    for _, c, s, bone in PARTS:
        r = bmesh.ops.create_cube(bm, size=1.0)
        vs = r["verts"]
        bmesh.ops.scale(bm, vec=s, verts=vs)
        bmesh.ops.translate(bm, vec=c, verts=vs)
        spans.append((bone, [v for v in vs]))
    bm.verts.index_update()
    idx = [(bone, [v.index for v in vs]) for bone, vs in spans]
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    if groups:
        for bone, ids in idx:
            vg = ob.vertex_groups.new(name=bone)
            vg.add(ids, 1.0, "REPLACE")
    return ob


# ---- static probe
sm = build_mesh("SM_Probe", groups=False)
for nm, loc in (("MRK_Nose", (0, -0.35, 1.5)), ("MRK_Left", (0.45, 0, 1.0))):
    e = bpy.data.objects.new(nm, None)
    bpy.context.collection.objects.link(e)
    e.location = loc
    e.parent = sm

# ---- rigged probe
arm_data = bpy.data.armatures.new("RIG_Probe")
rig = bpy.data.objects.new("RIG_Probe", arm_data)
bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
BONES = [
    ("Root", None, (0, 0, 0), (0, 0, 0.3)),
    ("Hips", "Root", (0, 0, 1.0), (0, 0, 1.3)),
    ("Head", "Hips", (0, 0, 1.4), (0, 0, 1.7)),
    ("Nose", "Head", (0, -0.3, 1.5), (0, -0.45, 1.5)),
    ("LeftHand", "Hips", (0.3, 0, 1.0), (0.45, 0, 1.0)),
]
for nm, parent, h, t in BONES:
    b = arm_data.edit_bones.new(nm)
    b.head, b.tail = h, t
    if parent:
        b.parent = arm_data.edit_bones[parent]
bpy.ops.object.mode_set(mode="OBJECT")
sk = build_mesh("SK_Probe", groups=True)
sk.parent = rig
mod = sk.modifiers.new("Armature", "ARMATURE")
mod.object = rig

# root motion: 1 m forward (Blender -Y) over frames 1..11
rig.animation_data_create()
act = bpy.data.actions.new("A_Probe_Walk")
rig.animation_data.action = act
pb = rig.pose.bones["Root"]
for f, y in ((1, 0.0), (11, -1.0)):
    # set the pose in world space (bone-local axes differ from world axes)
    pb.location = (0, 0, 0)
    bpy.context.scene.frame_set(f)
    pb.matrix = rig.matrix_world.inverted() @ Matrix.Translation((0, y, 0)) @ pb.bone.matrix_local
    pb.keyframe_insert("location", frame=f)
bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 11
bpy.context.scene.frame_set(1)

STATIC = dict(axis_forward="Z", axis_up="Y", apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE",
              bake_space_transform=True, use_mesh_modifiers=True, mesh_smooth_type="OFF", colors_type="LINEAR",
              use_tspace=False, add_leaf_bones=False, bake_anim=False, path_mode="STRIP", embed_textures=False,
              use_custom_props=False, use_triangles=False, object_types={"MESH", "EMPTY"}, use_selection=True)
RIG = dict(STATIC)
RIG.update(object_types={"ARMATURE", "MESH", "EMPTY"}, use_armature_deform_only=True, add_leaf_bones=False,
           primary_bone_axis="Y", secondary_bone_axis="X", armature_nodetype="NULL",
           bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
           bake_anim_use_all_bones=True, bake_anim_force_startend_keying=True,
           bake_anim_step=1.0, bake_anim_simplify_factor=0.0, bake_space_transform=False)
THEIRS = dict(axis_forward="-Z", apply_scale_options="FBX_SCALE_ALL")

VARIANTS = {
    "static_ours": ([sm], STATIC),
    "static_theirs": ([sm], {**STATIC, **THEIRS}),
    "rig_ours": ([rig, sk], RIG),
    "rig_ours_apply": ([rig, sk], {**RIG, "bake_space_transform": True}),
    "rig_theirs": ([rig, sk], {**RIG, **THEIRS}),
}
report = {"blender": bpy.app.version_string, "files": {}}
for name, (objs, opts) in VARIANTS.items():
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
        for c in o.children:
            c.select_set(True)
    path = os.path.join(out, name + ".fbx")
    res = bpy.ops.export_scene.fbx(filepath=path, **opts)
    report["files"][name] = {"result": sorted(res), "bytes": os.path.getsize(path)}
# sanity: Blender-side positions (world) at frame 1 and 11
bpy.context.scene.frame_set(11)
report["blender_root_f11"] = list(rig.matrix_world @ rig.pose.bones["Root"].head)
print("@@JSON@@" + json.dumps(report))
