"""Shared helpers for the rig bench (run inside Blender): bone classification, role/slot detection by name,
rig/mesh discovery, evaluated-mesh access, geometry helpers. No grading policy lives here (see grade_rig.py)."""
import re

import bpy
import numpy as np
from mathutils import Matrix, Vector

# ---------------------------------------------------------------- names
def kind(bone):
    """DEF / ORG / MCH / VIS / CTRL. Prefix wins; otherwise use_deform decides DEF vs CTRL."""
    m = re.match(r"^(def|org|mch|vis)[-_.]", bone.name, re.I)
    if m:
        return m.group(1).upper()
    return "DEF" if bone.use_deform else "CTRL"


def norm(name):
    """-> (base, side, nums): 'DEF-upper_arm.L.001' -> ('upperarm', 'L', ['001']); 'mixamorig:LeftForeArm' -> ('forearm','L',[])."""
    n = name.lower().replace("mixamorig:", "").replace("bip01_", "")
    n = re.sub(r"^(def|org|mch|ctrl|vis)[-_.]", "", n)
    side = None
    toks = [t for t in re.split(r"[._\-:\s]+", n) if t]
    if "l" in toks or any(t.startswith("left") for t in toks) or n.startswith("left"):
        side = "L"
    if "r" in toks or any(t.startswith("right") for t in toks) or n.startswith("right"):
        side = "R"
    nums = [t for t in toks if t.isdigit()]
    words = [re.sub(r"^(left|right)", "", t) for t in toks if not t.isdigit() and t not in ("l", "r")]
    base = "".join(w for w in words if w)
    return base, side, nums


SLOT_RX = [  # (slot, regex on base)  - first match wins
    ("clavicle", r"^(shoulder|clavicle|collar)$"),
    ("upper_arm", r"^(upperarm|uparm|arm)$"),
    ("forearm", r"^(forearm|lowerarm|lowarm)$"),
    ("hand", r"^hand$"),
    ("thigh", r"^(thigh|upperleg|upleg)$"),
    ("shin", r"^(shin|calf|lowerleg|lowleg|leg)$"),
    ("foot", r"^foot$"),
    ("toe", r"^(toe|toes|toebase|ball)$"),
    ("head", r"^head$"),
    ("neck", r"^neck$"),
    ("hips", r"^(hips?|pelvis|roothips)$"),
    ("spine", r"^(chest|upperchest|spine|abdomen|torso)\d*$"),
]
FINGER_RX = re.compile(r"(index|middle|ring|pinky|pinkie|little|thumb)")


def slot_of(name):
    """Anatomical slot of a bone name -> (slot, side) or (None, side). Rigify spine.00x numbering handled."""
    base, side, nums = norm(name)
    if base == "spine" and nums and len(nums[0]) == 3:      # Rigify: spine.001-.003 spine, .004-.005 neck, .006 head
        k = int(nums[0])
        return ("spine" if k <= 3 else "neck" if k <= 5 else "head"), None
    if base == "spine" and not nums:
        return "hips", None
    for slot, rx in SLOT_RX:
        if re.match(rx, base):
            if slot in ("hips", "head", "neck", "spine"):
                if slot == "hips" and base == "pelvis" and side:
                    return None, side      # Rigify DEF-pelvis.L is a helper, not the hips bone
                return slot, None
            return slot, side
    return None, side


def finger_chain(name):
    base, side, _ = norm(name)
    m = FINGER_RX.search(base)
    return (side, m.group(1)) if m else None


# ---------------------------------------------------------------- discovery
def find_rig(rig_name="RIG_Human"):
    ob = bpy.data.objects.get(rig_name)
    if ob and ob.type == "ARMATURE":
        return ob
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    # a Rigify metarig is not the deliverable: prefer rigs that generated from nothing (no rigify_target_rig)
    arms.sort(key=lambda o: (-len(o.data.bones), o.name))
    return arms[0] if arms else None


def skinned_meshes(rig):
    out = []
    for o in bpy.data.objects:
        if o.type != "MESH" or len(o.data.polygons) == 0:
            continue
        if any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers):
            out.append(o)
    out.sort(key=lambda o: -len(o.data.vertices))
    return out


def any_mesh(rig):
    ms = skinned_meshes(rig)
    if ms:
        return ms[0]
    cand = [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.polygons) > 100]
    cand.sort(key=lambda o: -len(o.data.vertices))
    return cand[0] if cand else None


# ---------------------------------------------------------------- evaluated geometry
def eval_arrays(ob):
    """(co_world (N,3), edges (E,2), tris (T,3), polys list) of the evaluated object."""
    dg = bpy.context.evaluated_depsgraph_get()
    eo = ob.evaluated_get(dg)
    me = eo.to_mesh()
    try:
        n = len(me.vertices)
        co = np.empty(n * 3, dtype=np.float64)
        me.vertices.foreach_get("co", co)
        co = co.reshape(n, 3)
        mw = np.array(ob.matrix_world)
        co = co @ mw[:3, :3].T + mw[:3, 3]
        e = np.empty(len(me.edges) * 2, dtype=np.int64)
        me.edges.foreach_get("vertices", e)
        me.calc_loop_triangles()
        t = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
        me.loop_triangles.foreach_get("vertices", t)
        polys = [tuple(p.vertices) for p in me.polygons]
        return co, e.reshape(-1, 2), t.reshape(-1, 3), polys
    finally:
        eo.to_mesh_clear()


def update():
    bpy.context.view_layer.update()


# ---------------------------------------------------------------- geometry
def hull2d(pts):
    pts = sorted(set((round(float(x), 7), round(float(y), 7)) for x, y in pts))
    if len(pts) < 3:
        return []

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def poly_area(h):
    return abs(sum(h[i][0] * h[(i + 1) % len(h)][1] - h[(i + 1) % len(h)][0] * h[i][1] for i in range(len(h)))) / 2 if h else 0.0


def hull_volume(pts):
    import bmesh
    if len(pts) < 5:
        return 0.0
    bm = bmesh.new()
    for p in pts:
        bm.verts.new(tuple(float(x) for x in p))
    bm.verts.ensure_lookup_table()
    try:
        bmesh.ops.convex_hull(bm, input=bm.verts[:])      # interior verts stay loose, volume counts hull faces only
        return abs(bm.calc_volume())
    except Exception:
        return 0.0
    finally:
        bm.free()
