"""Shared specs/helpers for the pro-rig hand + weight study. Import inside Blender via sys.path insert of this dir."""
import bpy
from mathutils import Vector, Quaternion, Matrix

SPECS = {
    "rain": dict(
        rig="RIG-rain", body="GEO-rain-body_nomask", blend="rain/rain_v4.blend",
        props={"Properties_IKFK": {"ik_fingers_left": 0.0}},
        hand="DEF-Hand.L", wrist="DEF-Hand.L",
        mcp={"index": "DEF-Index2.L", "middle": "DEF-Middle2.L", "pinky": "DEF-Pinky2.L"},
        thumb_def=["DEF-Thumb1.L", "DEF-Thumb2.L", "DEF-Thumb3.L"],
        thumb_ctrl=["FK-Thumb1.L", "FK-Thumb2.L", "FK-Thumb3.L"],
        fing_def={"index": ["DEF-Index2.L", "DEF-Index3.L", "DEF-Index4.L"], "middle": ["DEF-Middle2.L", "DEF-Middle3.L", "DEF-Middle4.L"],
                  "ring": ["DEF-Ring2.L", "DEF-Ring3.L", "DEF-Ring4.L"], "pinky": ["DEF-Pinky2.L", "DEF-Pinky3.L", "DEF-Pinky4.L"]},
        fing_ctrl={"index": ["FK-Index1.L", "FK-Index2.L", "FK-Index3.L"], "middle": ["FK-Middle1.L", "FK-Middle2.L", "FK-Middle3.L"],
                   "ring": ["FK-Ring1.L", "FK-Ring2.L", "FK-Ring3.L"], "pinky": ["FK-Pinky1.L", "FK-Pinky2.L", "FK-Pinky3.L"]},
        # weight/deform study
        fk=dict(upperarm="FK-Upperarm.L", forearm="FK-Forearm.L", hand="FK-Hand.L", thigh="FK-Thigh.L", shin="FK-Shin.L"),
        regions=dict(
            shoulder=dict(prox=r"^DEF-(Spine\d|Clavicle\.L|COR-Clavicle_Front\.L)$", dist=r"^DEF-(Upperarm\d\.L|COR-Upperarm_.*\.L)$", jb="DEF-Upperarm1.L", a="DEF-Upperarm1.L", b="DEF-Upperarm2.L", R=0.09),
            elbow=dict(prox=r"^DEF-Upperarm\d\.L$", dist=r"^DEF-Forearm\d\.L$", jb="DEF-Forearm1.L", a="DEF-Upperarm1.L", b="DEF-Forearm2.L", R=0.06),
            wrist=dict(prox=r"^DEF-Forearm\d\.L$", dist=r"^DEF-(Hand|Thumb\d|Index\d|Middle\d|Ring\d|Pinky\d)\.L$", jb="DEF-Hand.L", a="DEF-Forearm1.L", b="DEF-Hand.L", R=0.05),
            hip=dict(prox=r"^DEF-(Pelvis|Spine1)$", dist=r"^DEF-(Thigh\d\.L|COR-Thigh_Back\.L)$", jb="DEF-Thigh1.L", a="DEF-Thigh1.L", b="DEF-Thigh2.L", R=0.10),
            knee=dict(prox=r"^DEF-Thigh\d\.L$", dist=r"^DEF-(Shin\d\.L|COR-Shin.*\.L)$", jb="DEF-Shin1.L", a="DEF-Thigh1.L", b="DEF-Shin2.L", R=0.08),
            neck=dict(prox=r"^DEF-(Spine\d|Neck)$", dist=r"^DEF-(Head|Jaw|Head_Top)$", jb="DEF-Head", a="DEF-Neck", b="DEF-Head", R=0.07),
            knuckle=dict(prox=r"^DEF-(Hand|Index1|Middle1|Ring1|Pinky1)\.L$", dist=r"^DEF-(Index|Middle|Ring|Pinky)[234]\.L$", jb="DEF-Middle2.L", a="DEF-Middle1.L", b="DEF-Middle2.L", R=0.02),
        ),
        twist=dict(upperarm=(r"^DEF-Upperarm\d\.L$", "DEF-Upperarm1.L", "DEF-Upperarm2.L"), forearm=(r"^DEF-Forearm\d\.L$", "DEF-Forearm1.L", "DEF-Forearm2.L"),
                   thigh=(r"^DEF-Thigh\d\.L$", "DEF-Thigh1.L", "DEF-Thigh2.L")),
        helpers=r"^DEF-COR|HLP",
        jaw="DEF-Jaw",
    ),
    "mpfb_male": dict(
        rig="rig_male", body="mpfb_male", blend="mpfb/mpfb_male_rigify.blend", meta="mpfb_male.metarig",
        props={},
        hand="DEF-hand.L", wrist="DEF-hand.L",
        mcp={"index": "DEF-f_index.01.L", "middle": "DEF-f_middle.01.L", "pinky": "DEF-f_pinky.01.L"},
        thumb_def=["DEF-thumb.01.L", "DEF-thumb.02.L", "DEF-thumb.03.L"],
        thumb_ctrl=["thumb.01.L", "thumb.02.L", "thumb.03.L"],
        fing_def={f: ["DEF-f_%s.0%d.L" % (f, i) for i in (1, 2, 3)] for f in ("index", "middle", "ring", "pinky")},
        fing_ctrl={f: ["f_%s.0%d.L" % (f, i) for i in (1, 2, 3)] for f in ("index", "middle", "ring", "pinky")},
        fk=dict(upperarm="upper_arm_fk.L", forearm="forearm_fk.L", hand="hand_fk.L", thigh="thigh_fk.L", shin="shin_fk.L"),
        regions=dict(
            shoulder=dict(prox=r"^DEF-(spine(\.00[0-3])?|shoulder\.L|shoulder-helper\.L|breast\.L)$", dist=r"^DEF-upper_arm\.L(\.001)?$", jb="DEF-upper_arm.L", a="DEF-upper_arm.L", b="DEF-upper_arm.L.001", R=0.09),
            elbow=dict(prox=r"^DEF-upper_arm\.L(\.001)?$", dist=r"^DEF-forearm\.L(\.001)?$", jb="DEF-forearm.L", a="DEF-upper_arm.L", b="DEF-forearm.L.001", R=0.06),
            wrist=dict(prox=r"^DEF-forearm\.L(\.001)?$", dist=r"^DEF-(hand|thumb\.0\d|palm\.0\d|f_\w+\.0\d)\.L$", jb="DEF-hand.L", a="DEF-forearm.L", b="DEF-hand.L", R=0.05),
            hip=dict(prox=r"^DEF-(spine|pelvis\.L|pelvis-helper.*)$", dist=r"^DEF-thigh\.L(\.001)?$", jb="DEF-thigh.L", a="DEF-thigh.L", b="DEF-thigh.L.001", R=0.10),
            knee=dict(prox=r"^DEF-thigh\.L(\.001)?$", dist=r"^DEF-shin\.L(\.001)?$", jb="DEF-shin.L", a="DEF-thigh.L", b="DEF-shin.L.001", R=0.08),
            neck=dict(prox=r"^DEF-spine(\.00[1-5])?$", dist=r"^DEF-(spine\.006|jaw.*|chin.*)$", jb="DEF-spine.006", a="DEF-spine.004", b="DEF-spine.006", R=0.07),
            knuckle=dict(prox=r"^DEF-(hand|palm\.0\d)\.L$", dist=r"^DEF-f_\w+\.0\d\.L$", jb="DEF-f_middle.01.L", a="DEF-palm.02.L", b="DEF-f_middle.01.L", R=0.02),
        ),
        twist=dict(upperarm=(r"^DEF-upper_arm\.L(\.001)?$", "DEF-upper_arm.L", "DEF-upper_arm.L.001"), forearm=(r"^DEF-forearm\.L(\.001)?$", "DEF-forearm.L", "DEF-forearm.L.001"),
                   thigh=(r"^DEF-thigh\.L(\.001)?$", "DEF-thigh.L", "DEF-thigh.L.001")),
        helpers=r"helper",
        jaw="DEF-jaw",
    ),
}
SPECS["mpfb_female"] = dict(SPECS["mpfb_male"], rig="rig_female", body="mpfb_female", blend="mpfb/mpfb_female_rigify.blend", meta="mpfb_female.metarig")


def fmt(v, nd=1, s=100.0):
    return "(" + ", ".join("%.*f" % (nd, x * s) for x in v) + ")"


def palm_frame(rig, S):
    """Return (origin, X across (toward thumb side positive), Y along hand, Z palmar normal, L palm length). armature space."""
    B = rig.data.bones
    w = B[S["wrist"]].head_local.copy()
    mid = B[S["mcp"]["middle"]].head_local.copy()
    idx = B[S["mcp"]["index"]].head_local.copy()
    pk = B[S["mcp"]["pinky"]].head_local.copy()
    L = (mid - w).length
    Y = (mid - w).normalized()
    X = (idx - pk)
    X = (X - Y * X.dot(Y)).normalized()
    Z = X.cross(Y).normalized()
    if Z.z > 0:  # palm faces down in T/A pose: palmar normal must point down
        Z = -Z  # frame is deliberately not right-handed: X toward index side, Y along hand, Z palmar
    return w, X, Y, Z, L


def to_frame(p, fr):
    o, X, Y, Z, L = fr
    d = p - o
    return Vector((d.dot(X), d.dot(Y), d.dot(Z)))
