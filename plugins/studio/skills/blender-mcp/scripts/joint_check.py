"""Judge the joints of a humanoid armature against its mesh: names the joint, the value, the limit, the fix and the millimetres to move.

Checks: joint inside the body, front/back fraction and centring in the limb section, left against right, sides swapped, pre-bend
direction, hinge axis against the limb plane, mirrored roll, zero-length bones, distance to where the body shape puts the joint,
segment lengths (advice, realistic bodies only). Reads the rest pose; changes nothing in the scene.
Usage:
  blender -b f.blend --python-exit-code 1 -P joint_check.py -- --armature RIG [--meshes Body] [--front=-Y] [--style realistic|stylised]
      [--map map.json] [--no-landmarks] [--png xray.png]
  map.json: {"hip.L": "LeftUpLeg", ...} joint name -> bone whose HEAD is that joint; needed only for names the tool cannot read.
  MCP: import joint_check; print(joint_check.run(armature="RIG", meshes=["Body"], landmarks=False))
Result: verdict PASS (no error) or FAIL, findings worst first {level, check, joint, bone, value, limit, fix, move_mm, to},
map (joint -> bone), missing (main joints without a bone), not_checked (what could not be judged and why).
"""
import json
import os
import re
import sys

import numpy as np

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as bx  # noqa: E402
import _joints as jt  # noqa: E402

DIRS = {"X": (1, 0, 0), "-X": (-1, 0, 0), "Y": (0, 1, 0), "-Y": (0, -1, 0), "Z": (0, 0, 1), "-Z": (0, 0, -1)}
# side-free, lower-case bone name without separators -> joint at its head
NAMES = {"hip": ("thigh", "upleg", "upperleg", "legupper"), "knee": ("shin", "calf", "leg", "lowerleg", "legupper1", "leglower", "knee"),
         "ankle": ("foot", "ankle"), "ball": ("toe", "toes", "toebase", "ball"), "clavicle": ("shoulder", "clavicle", "collar"),
         "shoulder": ("upperarm", "arm", "armupper"), "elbow": ("forearm", "lowerarm", "armlower", "elbow"), "wrist": ("hand", "wrist", "fist"),
         "neck": ("neck", "neck01", "neck1"), "head": ("head", "spine006"), "pelvis": ("hips", "pelvis", "hip")}
DIGIT = {"thumb": "thumb", "index": "index", "point": "index", "middle": "middle", "ring": "ring", "pinky": "pinky", "little": "pinky"}
PART = {"1": 1, "01": 1, "2": 2, "02": 2, "3": 3, "03": 3, "proximal": 1, "intermediate": 2, "distal": 3}
MAIN = [f"{j}.{s}" for j in ("hip", "knee", "ankle", "shoulder", "elbow", "wrist") for s in "LR"]


def split_side(name):
    """('forearm', 'L') from DEF-forearm.L, mixamorig:LeftForeArm, lowerarm_l; side '' for the middle."""
    n = re.sub(r"^(.*:|DEF-|ORG-|GAME_|Bip\d+[ _])", "", name)
    for s, pat in (("L", r"(^left[ _.]?|[ _.\-]l$|[ _.]?left$)"), ("R", r"(^right[ _.]?|[ _.\-]r$|[ _.]?right$)")):
        if re.search(pat, n, re.I):
            return re.sub(r"[ _.\-]", "", re.sub(pat, "", n, count=1, flags=re.I)).lower(), s
    return re.sub(r"[ _.\-]", "", n).lower(), ""


def read_names(names):
    """{joint: bone name}. Twist, control and mechanism bones do not match any pattern and stay out."""
    out = {}
    deform_first = sorted(names, key=lambda n: (n.startswith(("ORG-", "MCH-")), len(n)))
    for n in deform_first:
        base, s = split_side(n)
        j = next((k for k, v in NAMES.items() if base in v and bool(s) == (k not in ("neck", "head", "pelvis"))), None)
        if j is None and s:
            m = re.fullmatch(r"f?(?:hand)?(thumb|index|point|middle|ring|pinky|little)(?:finger)?(\d\d?|proximal|intermediate|distal)", base)
            j = f"{DIGIT[m[1]]}{PART[m[2]]}" if m and m[2] in PART else None
        if j:
            out.setdefault(f"{j}.{s}" if s else j, n)
    return out


def rest_mesh(obs, arm):
    """World-space points and triangles of the meshes as the rest pose shows them."""
    old, arm.data.pose_position = arm.data.pose_position, "REST"
    try:
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        return mesh_arrays(obs, dg)
    finally:
        arm.data.pose_position = old
        bpy.context.view_layer.update()


def mesh_arrays(obs, dg):
    Vs, Fs, n = [], [], 0
    for ob in obs:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        v, f = np.empty(len(me.vertices) * 3), np.empty(len(me.loop_triangles) * 3, np.int64)
        me.vertices.foreach_get("co", v)
        me.loop_triangles.foreach_get("vertices", f)
        ev.to_mesh_clear()
        M = np.array(ev.matrix_world)
        Vs.append(v.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
        Fs.append(f.reshape(-1, 3) + n)
        n += len(Vs[-1])
    V, F = np.concatenate(Vs), np.concatenate(Fs)
    if not len(F):
        raise ValueError("the meshes have no faces")
    return V, F


def run(armature=None, meshes=None, front="-Y", up="Z", style="realistic", map=None, landmarks=True, png=None):
    arm = bpy.data.objects.get(armature or "")
    if arm is None or arm.type != "ARMATURE":
        raise ValueError(f"--armature: no armature named {armature!r}; have {[o.name for o in bpy.data.objects if o.type == 'ARMATURE']}")
    if arm.mode == "EDIT":
        raise ValueError("leave Edit Mode first: the bones are not written back yet")
    obs = bx.objects(meshes) if meshes else [o for o in bpy.context.scene.objects if o.type == "MESH" and (
        any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers) or o.parent == arm) and o.visible_get()]
    if not obs:
        raise ValueError("no visible mesh is bound to this armature: pass --meshes")
    B = arm.data.bones
    if isinstance(map, str):
        with open(map, encoding="utf8") as f:
            map = json.load(f)
    names = {**read_names([b.name for b in B]), **(map or {})}
    lost = [n for n in names.values() if n not in B]
    if lost:
        raise ValueError(f"--map names bones that do not exist: {lost}")
    missing = [j for j in MAIN if j not in names]
    if len(missing) > 4:
        raise ValueError(f"cannot read the bone names, no bone for {missing}: pass --map")
    W = np.array(arm.matrix_world)
    at = lambda v: (W @ np.append(np.array(v), 1))[:3]
    J, X, L = {}, {}, {}
    for j, n in names.items():
        J[j] = at(B[n].head_local)
        A = W[:3, :3] @ np.array(B[n].matrix_local)[:3, :3]
        X[j] = (A / np.linalg.norm(A, axis=0)).T
        L[j] = float(np.linalg.norm(at(B[n].tail_local) - J[j]))
    for s in "LR":
        for f in jt.DIGITS:
            if f"{f}3.{s}" in names:
                J[f"{f}_tip.{s}"] = at(B[names[f"{f}3.{s}"]].tail_local)
    V, F = rest_mesh(obs, arm)
    u, f = DIRS[up.upper()], DIRS[front.upper()]
    unit_mm = 1000.0 * (bpy.context.scene.unit_settings.scale_length or 1.0)
    r = jt.judge(V, F, J, X, L, u, f, style, landmarks, unit_mm)
    for q in r["findings"]:
        q["bone"] = names.get(q["joint"], "")
    n = {k: sum(q["level"] == k for q in r["findings"]) for k in ("error", "warning", "advice")}
    out = dict(ok=True, verdict="FAIL" if n["error"] else "PASS", counts=n, findings=r["findings"], hinge_axis=r["hinge_axis"], map=names, missing=missing,
               not_checked=r["not_checked"], height_mm=round(float(np.ptp(V @ np.array(u, float))) * unit_mm, 1), meshes=[o.name for o in obs])
    if png:
        bad = {q["joint"] for q in r["findings"] if q["level"] == "error"}
        out["png"] = jt.picture(V, F, J, png, u, f, jt.BONES, bad, r["proposal"])
    return out


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--armature", required=True)
    p.add_argument("--meshes", nargs="*", default=None, help="default: visible meshes bound to the armature")
    p.add_argument("--front", default="-Y", choices=list(DIRS), help="world direction the character faces (write --front=-Y)")
    p.add_argument("--up", default="Z", choices=list(DIRS))
    p.add_argument("--style", default="realistic", choices=["realistic", "stylised"], help="stylised: no segment length advice")
    p.add_argument("--map", default=None, help="json file: joint name -> bone name")
    p.add_argument("--no-landmarks", dest="landmarks", action="store_false", help="skip the comparison with the body shape (faster)")
    p.add_argument("--png", default=None, help="X-ray sheet: green joints, red = error, blue = where the body shape puts them")
    bx.cli(run, p)
