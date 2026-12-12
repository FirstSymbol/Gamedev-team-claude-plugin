"""Pose a model through its joint ranges and MEASURE whether it survives animation: penetration, gaps, strain, volume loss, limits.

Two inputs (mode is picked from the flags):
  RIGID   rigid parts + joints (parts.json from the build script, ranges.json with the joints): FK sweep of every joint
          min..max (+ --margin beyond), `links[]` rows as driven parts (double-joint rings). Per pose: BVH penetration
          between parts (depth in mm, INCREASE over rest + absolute), gap opening of shell rims to the nearest other
          shell / core (mm, vs rest), and void visibility (rays from a sphere toward the joint centre: first hit is a
          back face or nothing = you can see into the hollow; delta vs rest).
  SKINNED mesh + armature: poses from stress_poses roles (default) and/or ranges.json (per-bone sweeps + named poses,
          `--ranges auto` = LIMIT_ROTATION constraints). Per pose: edge/area strain vs rest (p1/p99/max, worst faces),
          volume loss in a band around each moved joint (candy-wrapper / collapsing elbow), self-intersection between
          non-neighbouring regions (depth mm, region pair), limit overshoot.
Output: JSON (verdict, worst poses, per-joint table), markdown summary, contact sheet of the worst N poses (Workbench,
red heat = strain / penetration, cyan = open gap rim). Headless only (`run_in_blender.py`); no .blend is saved.
Usage:
  python run_in_blender.py --blend a.blend pose_check.py -- --parts parts.json --ranges ranges_rigid.json \
         --sheet out.png --md out.md
  python run_in_blender.py --blend h.blend pose_check.py -- --armature RIG --mesh BODY --ranges poses.json --sheet o.png
  ranges.json (rigid): {"joints":[{"name":"Knee.L","part":"KneeRing.L","axis":"x","sign":1,"min":0,"max":145,
                         "pivot":[x,y,z]?,"link_offset":0?}], "poses":{"name":{"Knee.L":90}}}
  ranges.json (skinned): {"bones":[{"bone":"f_index.01.L","axis":"x","min":-10,"max":90}],
                         "poses":{"fist":{"f_index.01.L":[90,0,0]}}}   (degrees, local euler)
  MCP/tests: import pose_check as pc; pc.run(parts=..., ranges=..., sheet=...)
"""
import json
import math
import os
import re
import sys
import time

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as bx  # noqa: E402

DEFAULTS = dict(max_pen_mm=2.0, max_gap_open_mm=8.0, max_void_pct=0.5, edge_p99=1.35, edge_max=2.0, area_p99=1.8,
                area_p1=0.5, max_vol_loss=20.0, max_overshoot_deg=0.5, joint_radius=0.08, crop_radius=0.30,
                band_frac=0.5, band_radius=None, rays=512, ring=2, steps=3, margin=0.0)
AXV = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
LEGEND = "RED=STRAIN/PENETRATION CYAN=OPEN GAP RIM"


def _mm():
    return 1000.0 * bpy.context.scene.unit_settings.scale_length


def _cfg(kw):
    c = dict(DEFAULTS)
    for k, v in kw.items():
        if k in c and v is not None:
            c[k] = v
    return c


def _rot4(pivot, axis, rad):
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    R = np.eye(3) + math.sin(rad) * K + (1 - math.cos(rad)) * (K @ K)
    M = np.eye(4)
    M[:3, :3] = R
    p = np.asarray(pivot, float)
    M[:3, 3] = p - R @ p
    return M


def _bvh(V, T):
    return BVHTree.FromPolygons(V.tolist(), T.tolist(), epsilon=0.0)


def _mesh_arrays(ob):
    """World verts (n,3), loop-triangles (m,3), boundary-vertex mask from the EVALUATED mesh (modifiers included)."""
    dg = bpy.context.evaluated_depsgraph_get()
    oe = ob.evaluated_get(dg)
    me = oe.to_mesh()
    try:
        n = len(me.vertices)
        co = np.empty(n * 3)
        me.vertices.foreach_get("co", co)
        me.calc_loop_triangles()
        T = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
        me.loop_triangles.foreach_get("vertices", T)
        ed = np.empty(len(me.edges) * 2, dtype=np.int64)
        me.edges.foreach_get("vertices", ed)
        lo = np.empty(len(me.loops), dtype=np.int64)
        me.loops.foreach_get("edge_index", lo)
    finally:
        oe.to_mesh_clear()
    M = np.array(ob.matrix_world)
    V = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    cnt = np.bincount(lo, minlength=len(ed) // 2)
    rim = np.zeros(n, bool)
    be = ed.reshape(-1, 2)[cnt == 1]
    rim[be.ravel()] = True
    return V, T.reshape(-1, 3), rim, ed.reshape(-1, 2)


def _label(s, n=34):
    s = re.sub(r"[^A-Za-z0-9_./+ -]", "-", str(s)).upper()
    return s[:n]


# ----------------------------------------------------------------------------------------------- RIGID
class Rigid:
    """Rigid parts + joints (+ links) with FK in REST world axes. Joint rotation = R(axis, sign*deg) about the pivot."""

    def __init__(self, parts, joints, links=None, cfg=None):
        self.cfg = cfg or _cfg({})
        self.parts = {p["name"]: p for p in parts}
        self.joints = {j["name"]: j for j in joints}
        self.links = links or []
        self.named = None
        bpy.context.view_layer.update()
        self.d = {}
        for n, p in self.parts.items():
            ob = bpy.data.objects[n]
            V, T, rim, _ = _mesh_arrays(ob)
            if not len(T):
                continue
            self.d[n] = dict(V=V, T=T, rim=rim, cent=V[T].mean(axis=1), role=p.get("role", "core" if n.startswith("Core") else "shell"))
            if p.get("pivot") is None:
                p["pivot"] = list(ob.matrix_world.translation)
            if p.get("parent") is None and ob.parent is not None and ob.parent.name in self.parts:
                p["parent"] = ob.parent.name
        self.order = []
        seen = set()

        def visit(n):
            if n in seen or n not in self.parts:
                return
            seen.add(n)
            visit(self.parts[n].get("parent"))
            self.order.append(n)
        for n in self.parts:
            visit(n)
        self._crop = {}
        self._rest = {}

    def piv(self, j):
        return np.asarray(j.get("pivot") or self.parts[j["part"]]["pivot"], float)

    def transforms(self, angles):
        D = {}
        for n in self.order:
            p = self.parts[n]
            par = D.get(p.get("parent"), np.eye(4))
            J = np.eye(4)
            for j in self.joints.values():
                if j["part"] == n and angles.get(j["name"], 0.0):
                    J = _rot4(self.piv(j), AXV[j["axis"]], math.radians(j.get("sign", 1) * angles[j["name"]])) @ J
            for lk in self.links:
                if lk["driven"] != n or lk["driver"] not in self.joints:
                    continue
                dj = self.joints[lk["driver"]]
                off = dj.get("link_offset", 0.0)
                cl = lk.get("clamp")
                val = angles.get(dj["name"], 0.0) + off
                rest = off
                if cl:
                    val, rest = min(max(val, cl[0]), cl[1]), min(max(rest, cl[0]), cl[1])
                ang = lk.get("gain", 1.0) * (val - rest) + lk.get("offset", 0.0)
                if ang:
                    J = _rot4(np.asarray(p["pivot"], float), AXV[dj["axis"]], math.radians(dj.get("sign", 1) * ang)) @ J
            D[n] = par @ J
        return D

    def joint_centres(self, jname):
        """Pivot of the swept joint + pivots of parts driven by it through links."""
        j = self.joints[jname]
        cs = [self.piv(j)]
        for lk in self.links:
            if lk["driver"] == jname and lk["driven"] in self.parts:
                cs.append(np.asarray(self.parts[lk["driven"]]["pivot"], float))
        return cs

    def crop(self, centres):
        key = tuple(round(float(x), 5) for c in centres for x in c)
        if key in self._crop:
            return self._crop[key]
        out = {}
        for n, d in self.d.items():
            dist = np.min([np.linalg.norm(d["cent"] - c, axis=1) for c in centres], axis=0)
            sel = np.where(dist < self.cfg["crop_radius"])[0]
            if not len(sel):
                continue
            vs, inv = np.unique(d["T"][sel].ravel(), return_inverse=True)
            out[n] = dict(vs=vs, T=inv.reshape(-1, 3), role=d["role"], closed=not bool(d["rim"].any()))
        self._crop[key] = out
        return out

    @staticmethod
    def _apply(D, V):
        return V @ D[:3, :3].T + D[:3, 3]

    def _depth(self, A, B):
        """Max penetration depth (m) of overlapping triangles of A into B and back + overlapping tri ids."""
        ov = A["bvh"].overlap(B["bvh"])
        if not ov:
            return 0.0, None
        ia = np.unique([o[0] for o in ov])
        ib = np.unique([o[1] for o in ov])
        best = 0.0
        for X, Y, ix in ((A, B, ia), (B, A, ib)):
            pts = np.vstack([X["V"][X["T"][ix]].reshape(-1, 3), X["V"][X["T"][ix]].mean(axis=1)])
            if len(pts) > 4000:
                pts = pts[np.linspace(0, len(pts) - 1, 4000).astype(int)]
            for p in pts:
                loc, nrm, idx, dist = Y["bvh"].find_nearest(Vector(p))
                if loc is None or dist <= best or (Vector(p) - loc).dot(nrm) >= 0:
                    continue
                # the face-normal sign is unreliable far from a concave surface: confirm by ray parity on closed solids
                if Y.get("closed") and not self._inside(Y["bvh"], Vector(p)):
                    continue
                best = dist
        return best, (ia, ib)

    @staticmethod
    def _inside(bvh, p):
        """Ray-parity point-in-solid (closed mesh): majority vote of 3 directions."""
        votes = 0
        for d in ((0.577, 0.601, 0.552), (-0.318, 0.83, -0.456), (0.2, -0.45, 0.87)):
            dv, o, n = Vector(d).normalized(), Vector(p), 0
            for _ in range(40):
                h = bvh.ray_cast(o, dv)
                if h[0] is None:
                    break
                n += 1
                o = h[0] + dv * 1e-6
            votes += n % 2
        return votes >= 2

    def _pairs(self, D, crop):
        P = {}
        for n, c in crop.items():
            V = self._apply(D[n], self.d[n]["V"][c["vs"]])
            P[n] = dict(V=V, T=c["T"], lo=V.min(axis=0), hi=V.max(axis=0), D=D[n], closed=c["closed"])
        names = sorted(P)
        res = {}
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                A, B = P[a], P[b]
                if np.allclose(A["D"], B["D"], atol=1e-9):
                    continue
                if np.any(A["lo"] > B["hi"]) or np.any(B["lo"] > A["hi"]):
                    continue
                for X in (A, B):
                    if "bvh" not in X:
                        X["bvh"] = _bvh(X["V"], X["T"])
                res[(a, b)] = self._depth(A, B)
        return res, P

    def rest_pairs(self, crop, centres):
        key = tuple(sorted(crop)) + tuple(round(float(x), 4) for c in centres for x in c)
        if key not in self._rest:
            P = {}
            for n, c in crop.items():
                V = self.d[n]["V"][c["vs"]]
                P[n] = dict(V=V, T=c["T"], lo=V.min(axis=0), hi=V.max(axis=0), closed=c["closed"])
            names = sorted(P)
            res = {}
            for i, a in enumerate(names):
                for b in names[i + 1:]:
                    A, B = P[a], P[b]
                    if np.any(A["lo"] > B["hi"]) or np.any(B["lo"] > A["hi"]):
                        continue
                    for X in (A, B):
                        if "bvh" not in X:
                            X["bvh"] = _bvh(X["V"], X["T"])
                    res[(a, b)] = self._depth(A, B)[0]
            self._rest[key] = (res, self._gap_rest(crop, centres, P))
        return self._rest[key]

    def _rim_set(self, crop, centres):
        out = {}
        for n, c in crop.items():
            if c["role"] != "shell":
                continue
            V = self.d[n]["V"][c["vs"]]
            m = self.d[n]["rim"][c["vs"]]
            near = np.min([np.linalg.norm(V - ce, axis=1) for ce in centres], axis=0) < self.cfg["joint_radius"]
            idx = np.where(m & near)[0]
            if not self.d[n]["rim"].any():  # closed solid shell: candidates = every vertex near the joint, filtered to the contact surface later
                idx = np.where(near)[0]
            if len(idx):
                out[n] = idx
        return out

    def _gap_dists(self, P, crop, rims):
        shell, core = {}, {}
        for n, X in P.items():
            if "bvh" not in X:
                X["bvh"] = _bvh(X["V"], X["T"])
            if crop[n]["role"] == "shell":
                shell[n] = X
            elif crop[n]["role"] == "core":
                core[n] = X
        res = {}
        for n, idx in rims.items():
            ds, dc = [], []
            for k in idx:
                p = Vector(P[n]["V"][k])
                best = 0.25
                for m_, Y in shell.items():
                    if m_ == n:
                        continue
                    loc, _, _, dist = Y["bvh"].find_nearest(p, best)
                    if loc is not None:
                        best = min(best, dist)
                bc = 0.25
                for m_, Y in core.items():
                    loc, _, _, dist = Y["bvh"].find_nearest(p, bc)
                    if loc is not None:
                        bc = min(bc, dist)
                ds.append(best)
                dc.append(bc)
            res[n] = (np.array(ds), np.array(dc))
        return res

    def _gap_rest(self, crop, centres, P0):
        rims = self._rim_set(crop, centres)
        d = self._gap_dists(P0, crop, rims)
        for n in list(rims):
            if self.d[n]["rim"].any():
                continue
            ds, dc = d[n]  # closed shell: keep only the vertices that touch (<10 mm) a neighbour shell at rest = the seam surface
            k = ds < 0.01
            if k.any():
                rims[n], d[n] = rims[n][k], (ds[k], dc[k])
            else:
                del rims[n], d[n]
        return dict(rims=rims, d=d)

    def _rays(self, P, centre, n_rays):
        """Count rays aimed at the joint centre whose first hit is a back face or nothing (void) / valid rays."""
        Vs, Ts, off = [], [], 0
        for n, X in P.items():
            Vs.append(X["V"])
            Ts.append(X["T"] + off)
            off += len(X["V"])
        bvh = _bvh(np.vstack(Vs), np.vstack(Ts))
        k = np.arange(n_rays) + 0.5
        z = 1 - 2 * k / n_rays
        r = np.sqrt(1 - z * z)
        ph = k * math.pi * (3 - math.sqrt(5))
        dirs = np.stack([r * np.cos(ph), r * np.sin(ph), z], axis=1)
        R0 = 3.0 * self.cfg["joint_radius"]
        valid = void = 0
        c = np.asarray(centre, float)
        for d in dirs:
            o = Vector(c + d * R0)
            dv = Vector(d)
            hit = bvh.ray_cast(o, dv, 10.0)  # outward: inside a solid -> back face first
            if hit[0] is not None and hit[1].dot(dv) > 0:
                continue
            valid += 1
            h = bvh.ray_cast(o, -dv, 2.0 * R0)
            if h[0] is None or h[1].dot(-dv) > 0:
                void += 1
        return void, valid

    def measure(self, angles, jname=None, label=None):
        cfg = self.cfg
        t0 = time.time()
        if jname:
            ctr = self.joint_centres(jname)
            j0 = self.joints[jname]
            cparts = [j0["part"]] + [lk["driven"] for lk in self.links if lk["driver"] == jname and lk["driven"] in self.parts]
        else:
            js = [j for j in self.joints.values() if angles.get(j["name"])]
            ctr, cparts = [self.piv(j) for j in js], [j["part"] for j in js]
        if not ctr:
            j0 = next(iter(self.joints.values()))
            ctr, cparts = [self.piv(j0)], [j0["part"]]
        crop = self.crop(ctr)
        D = self.transforms(angles)
        # a pivot is a fixed point of its own joint, so its POSED position = the part's world transform applied to it;
        # downstream pivots (knee in a squat) move with their parents: aiming void rays at the rest pivot gave ~50 % false void
        pctr = [(D.get(p, np.eye(4)) @ np.append(np.asarray(c, float), 1.0))[:3] for c, p in zip(ctr, cparts)]
        pairs, P = self._pairs(D, crop)
        rest, grest = self.rest_pairs(crop, ctr)
        best_abs = (0.0, None)
        best_inc = (0.0, None)
        hot = []
        mm = _mm()
        for key, (dep, idx) in pairs.items():
            inc = dep - rest.get(key, 0.0)
            if dep > best_abs[0]:
                best_abs = (dep, key)
            if inc > best_inc[0]:
                best_inc = (inc, key)
            if inc * mm > 0.05 and idx is not None:
                hot.append((key, idx, inc * mm))
        gd = self._gap_dists(P, crop, grest["rims"])
        gap_open = gap_pose = core_open = 0.0
        gworst = None
        rimheat = {}
        for n in gd:
            ds, dc = gd[n]
            ds0, dc0 = grest["d"][n]
            if len(ds):
                op = (ds - ds0) * mm
                if op.max() > gap_open:
                    gap_open, gworst = float(op.max()), n
                gap_pose = max(gap_pose, float(ds.max() * mm))
                core_open = max(core_open, float(((dc - dc0) * mm).max()))
                rimheat[n] = (grest["rims"][n], op)
        vv = vn = rv = rn = 0
        P0 = {n: dict(V=self.d[n]["V"][c["vs"]], T=c["T"]) for n, c in crop.items()}
        for ce, pce in zip(ctr, pctr):
            a, b = self._rays(P, pce, cfg["rays"])
            vv, vn = vv + a, vn + b
            a, b = self._rays(P0, ce, cfg["rays"])
            rv, rn = rv + a, rn + b
        vp = 100.0 * vv / max(vn, 1)
        vr = 100.0 * rv / max(rn, 1)
        pair = best_inc[1] if best_inc[0] > 0 else best_abs[1]
        rec = dict(id=label or "pose", pen_abs_mm=round(best_abs[0] * mm, 3), pen_inc_mm=round(best_inc[0] * mm, 3),
                   pen_pair="|".join(pair) if pair else None, gap_open_mm=round(gap_open, 2),
                   gap_pose_mm=round(gap_pose, 2), gap_part=gworst, core_open_mm=round(core_open, 2),
                   void_pct=round(vp, 2), void_rest_pct=round(vr, 2), void_delta_pct=round(vp - vr, 2),
                   secs=round(time.time() - t0, 2))
        mv = self.joints[jname] if jname else next((self.joints[k] for k in angles if k in self.joints and angles[k]), None)
        rec["_render"] = dict(P=P, crop=crop, hot=hot, rim=rimheat, centre=tuple(np.mean(pctr, axis=0)), spread=float(max(np.linalg.norm(np.asarray(c) - np.mean(pctr, axis=0)) for c in pctr)), axis=mv["axis"] if mv else "z")
        return rec


def _score_rigid(rec, cfg):
    r = {"pen": max(rec["pen_inc_mm"], 0) / cfg["max_pen_mm"], "gap": max(rec["gap_open_mm"], 0) / cfg["max_gap_open_mm"],
         "void": max(rec["void_delta_pct"], 0) / cfg["max_void_pct"],
         "limit": rec.get("overshoot_deg", 0.0) / cfg["max_overshoot_deg"] if cfg["max_overshoot_deg"] else 0}
    rec["ratios"] = {k: round(v, 3) for k, v in r.items()}
    rec["score"] = round(max(r.values()), 3)
    rec["fails"] = [k for k, v in r.items() if v > 1.0]
    return rec


def _rigid_poses(rg, cfg, only=None):
    poses = []
    for j in rg.joints.values():
        if only and not re.search(only, j["name"]):
            continue
        lo, hi = j["min"], j["max"]
        angs = list(np.linspace(lo, hi, max(int(cfg["steps"]), 2)))
        beyond = []
        if cfg["margin"]:
            beyond = [lo - cfg["margin"], hi + cfg["margin"]]
        for a in angs + beyond:
            if abs(a) < 1e-6:
                continue
            poses.append(dict(id=f'{j["name"]} {a:+.0f}', joint=j["name"], angles={j["name"]: float(a)}, beyond=a in beyond,
                              overshoot=max(0.0, a - hi, lo - a)))
    for nm, d in (rg.named or {}).items():
        over = max([max(0.0, v - rg.joints[k]["max"], rg.joints[k]["min"] - v) for k, v in d.items() if k in rg.joints] or [0])
        poses.append(dict(id=f"POSE {nm}", joint=None, angles=dict(d), beyond=False, overshoot=over))
    return poses


def check_rigid(parts, joints, links=None, named=None, cfg=None, only=None, **kw):
    cfg = cfg or _cfg(kw)
    t0 = time.time()
    rg = Rigid(parts, joints, links, cfg)
    rg.named = named
    out = []
    for ps in _rigid_poses(rg, cfg, only):
        rec = rg.measure(ps["angles"], ps["joint"], ps["id"])
        rec.update(joint=ps["joint"], angle=ps["angles"].get(ps["joint"]) if ps["joint"] else None, beyond=ps["beyond"],
                   overshoot_deg=round(ps["overshoot"], 2))
        out.append(_score_rigid(rec, cfg))
    return dict(mode="rigid", poses=out, secs=round(time.time() - t0, 1), rg=rg)


# ----------------------------------------------------------------------------------------------- SKINNED
def _tri_area(V, T):
    return 0.5 * np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1)


class Skin:
    def __init__(self, mesh, arm, cfg):
        self.mesh, self.arm, self.cfg = mesh, arm, cfg
        self.reset()
        self.V0, self.T, _, self.E = _mesh_arrays(mesh)
        self.n = len(self.V0)
        self.a0 = _tri_area(self.V0, self.T)
        self.e0 = np.linalg.norm(self.V0[self.E[:, 0]] - self.V0[self.E[:, 1]], axis=1)
        M = np.array(arm.matrix_world)
        self.head = {pb.name: M[:3, :3] @ np.array(pb.head) + M[:3, 3] for pb in arm.pose.bones}
        self.blen = {pb.name: pb.length * float(arm.matrix_world.to_scale()[0]) for pb in arm.pose.bones}
        names = [g.name for g in mesh.vertex_groups]
        dom = np.full(self.n, -1)
        for v in mesh.data.vertices:
            if v.groups:
                dom[v.index] = max(v.groups, key=lambda g: g.weight).group
        self.region = np.array(names + ["-"])[dom]
        self._nb = None
        self._rest_ov = None

    def reset(self):
        for pb in self.arm.pose.bones:
            pb.matrix_basis = Matrix()
        bpy.context.view_layer.update()

    def axis_world(self, bone, ax):
        pb = self.arm.pose.bones[bone]
        M = np.array(self.arm.matrix_world) @ np.array(pb.bone.matrix_local)
        v = M[:3, :3] @ np.array(AXV[ax])
        return v / np.linalg.norm(v)

    def apply(self, eulers=None, roles=None):
        import stress_poses as sp
        self.reset()
        for pb in self.arm.pose.bones:
            if "IK_FK" in pb.keys():
                pb["IK_FK"] = 1.0
        for bone, e in (eulers or {}).items():
            pb = self.arm.pose.bones[bone]
            rad = [math.radians(x) for x in e]
            if pb.rotation_mode in ("QUATERNION", "AXIS_ANGLE"):
                pb.rotation_mode = "QUATERNION"
                pb.rotation_quaternion = Euler(rad, "XYZ").to_quaternion()
            else:
                pb.rotation_euler = Vector(rad)
        moved = list((eulers or {}).keys())
        for role, side, axis, deg in roles or []:
            pb = sp._find(self.arm, role, side)
            if pb:
                sp._rotate(self.arm, pb, axis, deg)
                moved.append(pb.name)
        bpy.context.view_layer.update()
        return moved

    def verts(self):
        return _mesh_arrays(self.mesh)[0]

    def _ring(self, tri):
        if self._nb is None:
            nb = [set() for _ in range(self.n)]
            for a, b in self.E:
                nb[a].add(b)
                nb[b].add(a)
            self._nb, self._cache = nb, {}
        key = tuple(self.T[tri])
        s = self._cache.get(key)
        if s is None:
            s = set(key)
            fr = set(key)
            for _ in range(self.cfg["ring"]):
                nxt = set()
                for v in fr:
                    nxt |= self._nb[v]
                fr = nxt - s
                s |= nxt
            self._cache[key] = s
        return s

    def selfpen(self, V):
        """Self intersections between non-neighbouring triangles -> (pairs (K,2), depth (K,) in BU)."""
        tree = _bvh(V, self.T)
        ov = np.array(tree.overlap(tree), dtype=np.int64).reshape(-1, 2)
        ov = ov[ov[:, 0] < ov[:, 1]]
        Ta, Tb = self.T[ov[:, 0]], self.T[ov[:, 1]]
        ov = ov[~(Ta[:, :, None] == Tb[:, None, :]).any(axis=(1, 2))]
        if len(ov):
            keep = np.array([not (self._ring(a) & set(self.T[b].tolist())) for a, b in ov], bool)
            ov = ov[keep]
        if not len(ov):
            return ov, np.zeros(0)
        A, B = V[self.T[ov[:, 0]]], V[self.T[ov[:, 1]]]
        return ov, np.minimum(self._plane_depth(A, B), self._plane_depth(B, A))

    @staticmethod
    def _plane_depth(A, B):
        n = np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-18)
        d = np.einsum("kvc,kc->kv", B - A[:, :1], n)
        return np.minimum(np.maximum(d.max(axis=1), 0), np.maximum(-d.min(axis=1), 0))

    def rest_selfpen(self):
        if self._rest_ov is None:
            ov, dep = self.selfpen(self.V0)
            self._rest_ov = (ov[dep > 0, 0] * len(self.T) + ov[dep > 0, 1]) if len(ov) else np.zeros(0, np.int64)
        return self._rest_ov

    def measure(self, label, eulers=None, roles=None, joints=None, ranges=None):
        cfg = self.cfg
        t0 = time.time()
        moved = self.apply(eulers, roles)
        joints = joints or moved
        V = self.verts()
        mm = _mm()
        ar = _tri_area(V, self.T) / np.maximum(self.a0, 1e-12)
        okf = self.a0 > 1e-10
        er = np.linalg.norm(V[self.E[:, 0]] - V[self.E[:, 1]], axis=1) / np.maximum(self.e0, 1e-12)
        oke = self.e0 > 1e-9
        adev = np.where(okf, np.maximum(ar, 1 / np.maximum(ar, 1e-9)), 1.0)
        edev = np.where(oke, np.maximum(er, 1 / np.maximum(er, 1e-9)), 1.0)
        per = []
        bandv_all = np.zeros(self.n, bool)
        for jn in dict.fromkeys(joints):
            if jn not in self.head:
                continue
            rb = cfg["band_radius"] or cfg["band_frac"] * max(self.blen[jn], 1e-3)
            bv = np.linalg.norm(self.V0 - self.head[jn], axis=1) < rb
            bt = bv[self.T].all(axis=1) & okf
            be = bv[self.E].all(axis=1) & oke
            if bt.sum() < 4:
                continue
            c, c0 = V[bv].mean(axis=0), self.V0[bv].mean(axis=0)

            def cone(X, cc, bt=bt):
                a, b, d = X[self.T[bt, 0]] - cc, X[self.T[bt, 1]] - cc, X[self.T[bt, 2]] - cc
                return abs(np.einsum("kc,kc->k", a, np.cross(b, d)).sum() / 6.0)
            v0, v1 = cone(self.V0, c0), cone(V, c)
            ed = edev[be]
            per.append(dict(joint=jn, band_r_mm=round(rb * mm, 1), vol_loss_pct=round(float(100.0 * (v0 - v1) / max(v0, 1e-12)), 1),
                            edge_p99=round(float(np.percentile(ed, 99)), 3) if len(ed) else 1.0,
                            edge_max=round(float(ed.max()), 3) if len(ed) else 1.0,
                            area_p1=round(float(np.percentile(ar[bt], 1)), 3), area_p99=round(float(np.percentile(ar[bt], 99)), 3)))
            bandv_all |= bv
        if per:
            fm, em = bandv_all[self.T].all(axis=1) & okf, bandv_all[self.E].all(axis=1) & oke
        else:
            mv = np.linalg.norm(V - self.V0, axis=1) > 1e-4
            fm, em = mv[self.T].any(axis=1) & okf, mv[self.E].any(axis=1) & oke
        ed, ar_ = edev[em], ar[fm]
        worst = np.argsort(-adev * fm)[:5]
        wf = [dict(face=int(i), area_ratio=round(float(ar[i]), 3), region=str(self.region[self.T[i, 0]]),
                   at=[round(float(x), 4) for x in V[self.T[i]].mean(axis=0)]) for i in worst if fm[i]]
        ov, dep = self.selfpen(V)
        key = ov[:, 0] * len(self.T) + ov[:, 1] if len(ov) else np.zeros(0, np.int64)
        new = (dep > 1e-6) & ~np.isin(key, self.rest_selfpen())
        sp_mm, sp_pair = 0.0, None
        if new.any():
            k = int(np.argmax(np.where(new, dep, -1)))
            sp_mm = float(dep[k] * mm)
            sp_pair = f"{self.region[self.T[ov[k, 0], 0]]}|{self.region[self.T[ov[k, 1], 0]]}"
        over = 0.0
        for bone, e in (eulers or {}).items():
            for i, ax in enumerate("xyz"):
                lim = (ranges or {}).get((bone, ax))
                if lim and e[i]:
                    over = max(over, e[i] - lim[1], lim[0] - e[i])
        hv = np.zeros(self.n)
        np.maximum.at(hv, self.T.ravel(), np.repeat(adev, 3))
        he = np.zeros(self.n)
        np.maximum.at(he, self.E.ravel(), np.repeat(edev, 2))
        heat = np.clip((np.maximum(hv, he) - 1.0) / 2.0, 0, 1)
        for k in np.where(new)[0]:
            heat[self.T[ov[k, 0]]] = 1.0
            heat[self.T[ov[k, 1]]] = 1.0
        wj = max(per, key=lambda p: max(p["vol_loss_pct"] / cfg["max_vol_loss"], p["edge_p99"] / cfg["edge_p99"]))["joint"] if per else None
        rec = dict(id=label, joints=list(dict.fromkeys(joints)), worst_joint=wj, per_joint=per,
                   edge_p1=round(float(np.percentile(er[em], 1)), 3) if len(ed) else 1.0,
                   edge_p99=round(float(np.percentile(ed, 99)), 3) if len(ed) else 1.0, edge_max=round(float(ed.max()), 3) if len(ed) else 1.0,
                   area_p1=round(float(np.percentile(ar_, 1)), 3) if len(ar_) else 1.0,
                   area_p99=round(float(np.percentile(ar_, 99)), 3) if len(ar_) else 1.0,
                   vol_loss_pct=max([p["vol_loss_pct"] for p in per] or [0.0]), selfpen_mm=round(sp_mm, 2), selfpen_pair=sp_pair,
                   selfpen_n=int(new.sum()), overshoot_deg=round(over, 2), worst_faces=wf, secs=round(time.time() - t0, 2))
        rec["_render"] = dict(V=V, heat=heat)
        return rec


def _score_skin(rec, cfg):
    r = {"edge_p99": rec["edge_p99"] / cfg["edge_p99"], "edge_max": rec["edge_max"] / cfg["edge_max"],
         "area_p99": rec["area_p99"] / cfg["area_p99"], "area_p1": cfg["area_p1"] / max(rec["area_p1"], 1e-3),
         "volume": max(rec["vol_loss_pct"], 0) / cfg["max_vol_loss"], "selfpen": rec["selfpen_mm"] / cfg["max_pen_mm"],
         "limit": rec["overshoot_deg"] / cfg["max_overshoot_deg"] if cfg["max_overshoot_deg"] else 0}
    rec["ratios"] = {k: round(v, 3) for k, v in r.items()}
    rec["score"] = round(max(r.values()), 3)
    rec["fails"] = [k for k, v in r.items() if v > 1.0]
    return rec


def auto_ranges(arm, bone_re=None):
    out = []
    for pb in arm.pose.bones:
        if bone_re and not re.search(bone_re, pb.name):
            continue
        for c in pb.constraints:
            if c.type == "LIMIT_ROTATION" and not c.mute:
                for ax in "xyz":
                    if getattr(c, f"use_limit_{ax}"):
                        lo, hi = math.degrees(getattr(c, f"min_{ax}")), math.degrees(getattr(c, f"max_{ax}"))
                        if hi - lo > 1e-3:
                            out.append(dict(bone=pb.name, axis=ax, min=lo, max=hi))
    return out


def check_skinned(mesh, arm, bones=None, poses=None, roles=None, cfg=None, **kw):
    cfg = cfg or _cfg(kw)
    t0 = time.time()
    sk = Skin(mesh, arm, cfg)
    lim = {(b["bone"], b["axis"]): (b["min"], b["max"]) for b in (bones or [])}
    out = []
    ai = {"x": 0, "y": 1, "z": 2}
    for b in bones or []:
        if arm.pose.bones.get(b["bone"]) is None:
            continue
        for a in np.linspace(b["min"], b["max"], max(int(cfg["steps"]), 2)):
            if abs(a) < 1e-6:
                continue
            e = [0.0, 0.0, 0.0]
            e[ai[b["axis"]]] = float(a)
            rec = sk.measure(f'{b["bone"]} {b["axis"]}{a:+.0f}', eulers={b["bone"]: e}, ranges=lim)
            rec["joint"], rec["angle"], rec["axis"] = b["bone"], float(a), b["axis"]
            out.append(_score_skin(rec, cfg))
    for nm, d in (poses or {}).items():
        rec = sk.measure(f"POSE {nm}", eulers={k: list(v) for k, v in d.items()}, ranges=lim)
        rec["joint"], rec["angle"] = None, None
        out.append(_score_skin(rec, cfg))
    if roles:
        import stress_poses as sp
        for fr, ops in sp.POSES.items():
            if ops:
                rec = sk.measure(f"STRESS {fr}", roles=ops)
                rec["joint"], rec["angle"] = None, None
                out.append(_score_skin(rec, cfg))
    sk.reset()
    return dict(mode="skinned", poses=out, secs=round(time.time() - t0, 1), sk=sk)


# ----------------------------------------------------------------------------------------------- RENDER
def _colors(n, heat, base, rim=None):
    col = np.zeros((n, 4))
    col[:, :3] = base
    col[:, 3] = 1.0
    if heat is not None:
        t = np.clip(heat, 0, 1)[:, None]
        yel, red = np.array([1.0, 0.62, 0.02]), np.array([0.85, 0.01, 0.0])
        lo, hi = np.clip(t * 2, 0, 1), np.clip(t * 2 - 1, 0, 1)
        c = col[:, :3] * (1 - lo) + yel * lo
        c = c * (1 - hi) + red * hi
        col[:, :3] = np.where(t > 0.02, c, col[:, :3])
    if rim is not None:
        col[rim, :3] = np.array([0.0, 0.75, 1.0])
    return col


def _mk_obj(name, V, T, col):
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.tolist(), [], T.tolist())
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    at = me.color_attributes.new("pc_heat", "FLOAT_COLOR", "POINT")
    at.data.foreach_set("color", col.ravel().astype(np.float32))
    me.color_attributes.active_color = at
    me.color_attributes.render_color_index = me.color_attributes.find("pc_heat")
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def render_sheet(cells, out, cell=336, cols=3, legend=LEGEND):
    """cells: [dict(label, items=[(V,T,col)], centre, view(dir), radius)] -> one PNG. Workbench, headless only."""
    if not bpy.app.background:
        raise RuntimeError("contact sheet renders headless only: use run_in_blender.py (no touching the live scene)")
    import review_shots as rs
    sc = bpy.context.scene
    keep = {o.name: o.hide_render for o in sc.objects}
    st = dict(engine=sc.render.engine, rx=sc.render.resolution_x, ry=sc.render.resolution_y, cam=sc.camera,
              vt=sc.view_settings.view_transform, fp=sc.render.filepath, pct=sc.render.resolution_percentage)
    tmp = os.path.splitext(out)[0] + "__cell.png"
    try:
        for o in sc.objects:
            o.hide_render = True
        sc.render.engine = "BLENDER_WORKBENCH"
        sc.render.resolution_x = sc.render.resolution_y = cell
        sc.render.resolution_percentage = 100
        sc.view_settings.view_transform = "Standard"
        sh = sc.display.shading
        sh.light, sh.color_type, sh.show_cavity, sh.show_object_outline = "STUDIO", "VERTEX", False, False
        sc.display.render_aa = "8"
        if sc.world is None:
            sc.world = bpy.data.worlds.new("pc_world")
        sc.world.color = (0.16, 0.17, 0.2)
        cam = bpy.data.cameras.new("pc_cam")
        cam.type = "ORTHO"
        co = bpy.data.objects.new("pc_cam", cam)
        sc.collection.objects.link(co)
        sc.camera = co
        imgs = []
        for ce in cells:
            objs = [_mk_obj(f"pc_{i}", V, T, col) for i, (V, T, col) in enumerate(ce["items"])]
            c = Vector(ce["centre"])
            d = Vector(ce["view"]).normalized()
            cam.ortho_scale = 2.0 * ce["radius"]
            co.location = c + d * 3.0
            co.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
            sc.render.filepath = tmp
            bpy.ops.render.render(write_still=True)
            im = rs._read_raw(tmp)
            rs._stamp(im, _label(ce["label"]), 4, 4, 2)
            imgs.append(im)
            for ob in objs:
                me = ob.data
                bpy.data.objects.remove(ob)
                bpy.data.meshes.remove(me)
        rows = (len(imgs) + cols - 1) // cols
        sheet = np.full((rows * cell + 22, cols * cell, 4), 0.1, np.float32)
        sheet[..., 3] = 1.0
        for i, im in enumerate(imgs):
            r, k = divmod(i, cols)
            sheet[r * cell:(r + 1) * cell, k * cell:(k + 1) * cell] = im
        rs._stamp(sheet, _label(legend, 80), 4, rows * cell + 4, 1)
        rs._write_raw(out, sheet)
    finally:
        for n, h in keep.items():
            if n in bpy.data.objects:
                bpy.data.objects[n].hide_render = h
        if "pc_cam" in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects["pc_cam"])
        if "pc_cam" in bpy.data.cameras:
            bpy.data.cameras.remove(bpy.data.cameras["pc_cam"])
        sc.render.engine, sc.render.resolution_x, sc.render.resolution_y = st["engine"], st["rx"], st["ry"]
        sc.camera, sc.render.filepath, sc.render.resolution_percentage = st["cam"], st["fp"], st["pct"]
        sc.view_settings.view_transform = st["vt"]
        if os.path.exists(tmp):
            os.remove(tmp)
    return out


def _view_dir(axis, up=(0, 0, 1), tilt=35.0):
    a = Vector(axis).normalized()
    u = Vector(up)
    if abs(a.dot(u)) > 0.95:
        u = Vector((1, 0, 0))
    p = a.cross(u).normalized().cross(a).normalized()
    t = math.radians(tilt)
    return a * math.cos(t) + p * math.sin(t)


def _cells_rigid(res, worst, cfg, view_r):
    rg = res["rg"]
    cells = []
    for rec in worst:
        rd = rec["_render"]
        items = []
        hotv = {}
        for key, idx, mm_ in rd["hot"]:
            for nm, ti in zip(key, idx):
                h = hotv.setdefault(nm, {})
                for v in np.unique(rd["P"][nm]["T"][ti].ravel()):
                    h[v] = max(h.get(v, 0), min(1.0, mm_ / (2 * cfg["max_pen_mm"])))
        for nm, P in rd["P"].items():
            n = len(P["V"])
            heat = np.zeros(n)
            for v, t in hotv.get(nm, {}).items():
                heat[v] = t
            rim = None
            if nm in rd["rim"]:
                ids, op = rd["rim"][nm]
                rim = np.zeros(n, bool)
                rim[ids[op > cfg["max_gap_open_mm"] * 0.5]] = True
            base = 0.03 if rd["crop"][nm]["role"] == "core" else 0.28
            items.append((P["V"], P["T"], _colors(n, heat, base, rim)))
        view = _view_dir(AXV[rd["axis"]])
        cells.append(dict(label=f'{rec["id"]} S{rec["score"]:.1f}', items=items, centre=rd["centre"], view=view, radius=max(view_r, rd["spread"] + 0.12)))
    return cells


def _cells_skin(res, worst, cfg, view, view_r):
    sk = res["sk"]
    cells = []
    for rec in worst:
        rd = rec["_render"]
        V, heat = rd["V"], rd["heat"]
        col = _colors(len(V), heat, 0.28)
        if rec.get("joint") and rec["joint"] in sk.head:
            ctr = sk.head[rec["joint"]]
            vw = Vector(view) if view else _view_dir(sk.axis_world(rec["joint"], rec.get("axis", "x")))
            rad = view_r or 3.0 * (cfg["band_radius"] or cfg["band_frac"] * max(sk.blen[rec["joint"]], 1e-3))
        else:
            hot = heat > 0.3
            pts = V[hot] if hot.sum() > 3 else V
            ctr = (pts.min(axis=0) + pts.max(axis=0)) / 2
            rad = view_r or max(float((pts.max(axis=0) - pts.min(axis=0)).max()) * 0.75, 0.05)
            vw = Vector(view) if view else Vector((0.5, -1.0, 0.6))
        m = np.linalg.norm(V - ctr, axis=1) < rad * 2.2
        keep = m[sk.T].any(axis=1)
        vs, inv = np.unique(sk.T[keep].ravel(), return_inverse=True)
        cells.append(dict(label=f'{rec["id"]} S{rec["score"]:.1f}', items=[(V[vs], inv.reshape(-1, 3), col[vs])],
                          centre=tuple(ctr), view=vw, radius=rad))
    return cells


# ----------------------------------------------------------------------------------------------- REPORT
def _table(rows, cols):
    s = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    for r in rows:
        s += "| " + " | ".join(str(r.get(c, "")) for c in cols) + " |\n"
    return s


def summarize(res, cfg, worst_n=6):
    poses = res["poses"]
    bad = [p for p in poses if not p.get("beyond") and p["fails"]]
    ranked = sorted(poses, key=lambda p: -p["score"])
    joints = {}
    for p in poses:
        j = p.get("joint") or p["id"]
        e = joints.setdefault(j, dict(joint=j, poses=0, worst_score=0, worst_pose=None, fails=set()))
        e["poses"] += 1
        if not p.get("beyond"):
            e["fails"] |= set(p["fails"])
        if p["score"] > e["worst_score"]:
            e["worst_score"], e["worst_pose"] = p["score"], p["id"]
        for k in ("pen_inc_mm", "gap_open_mm", "void_delta_pct", "edge_p99", "edge_max", "area_p99", "vol_loss_pct", "selfpen_mm"):
            if k in p:
                e[k] = max(e.get(k, p[k]), p[k])
        if "area_p1" in p:
            e["area_p1"] = min(e.get("area_p1", p["area_p1"]), p["area_p1"])
    for e in joints.values():
        e["fails"] = sorted(e["fails"])
        e["verdict"] = "FAIL" if e["fails"] else "PASS"
    return dict(verdict="FAIL" if bad else "PASS", n_poses=len(poses), n_fail=len(bad),
                worst=[dict((k, v) for k, v in p.items() if not k.startswith("_")) for p in ranked[:worst_n]],
                joints=sorted(joints.values(), key=lambda e: -e["worst_score"]))


def to_markdown(res, summ, cfg, title, sheet=None):
    rig = res["mode"] == "rigid"
    s = f"# Pose check: {title}\n\nMode: {res['mode']} | poses: {summ['n_poses']} | in-range failures: {summ['n_fail']} | **{summ['verdict']}** | {res['secs']} s\n\n"
    if sheet:
        s += f"![sheet]({os.path.basename(sheet)})\n\n"
    keys = ("max_pen_mm", "max_gap_open_mm", "max_void_pct", "max_overshoot_deg", "joint_radius") if rig else \
        ("edge_p99", "edge_max", "area_p99", "area_p1", "max_vol_loss", "max_pen_mm", "max_overshoot_deg")
    s += "Thresholds: " + ", ".join(f"{k}={cfg[k]}" for k in keys) + "\n\n## Worst poses\n\n"
    cols = (["id", "score", "fails", "pen_inc_mm", "pen_abs_mm", "pen_pair", "gap_open_mm", "gap_pose_mm", "core_open_mm", "void_pct", "void_rest_pct"] if rig else
            ["id", "score", "fails", "worst_joint", "edge_p99", "edge_max", "area_p1", "area_p99", "vol_loss_pct", "selfpen_mm", "selfpen_pair"])
    s += _table(summ["worst"], cols)
    s += "\n## Per joint\n\n" + _table(summ["joints"], ["joint", "verdict", "worst_pose", "worst_score", "fails"] + (
        ["pen_inc_mm", "gap_open_mm", "void_delta_pct"] if rig else ["edge_p99", "area_p1", "area_p99", "vol_loss_pct", "selfpen_mm"]))
    if not rig and summ["worst"]:
        s += "\n## Worst faces of the worst pose\n\n" + _table(summ["worst"][0].get("worst_faces", []), ["face", "area_ratio", "region", "at"])
    return s


def _load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def run(parts=None, ranges=None, armature=None, mesh=None, bones=None, roles=None, only=None, sheet=None, md=None, json_out=None,
        worst=6, cell=336, cols=3, view=None, view_radius=None, title=None, **kw):
    """parts+ranges -> rigid FK sweep; armature+mesh -> skinned. Thresholds = DEFAULTS keys (as kwargs/flags)."""
    cfg = _cfg(kw)
    if view and isinstance(view, str):
        view = [float(x) for x in view.split(",")]
    if parts:
        pj = _load_json(parts) if isinstance(parts, str) else parts
        rj = _load_json(ranges) if isinstance(ranges, str) else ranges
        res = check_rigid(pj["parts"], rj["joints"], pj.get("links", []), rj.get("poses"), cfg, only=only)
        title = title or os.path.basename(str(parts))
    else:
        arm, ob = bpy.data.objects[armature], bpy.data.objects[mesh]
        rj, bl = {}, []
        if ranges == "auto":
            bl = auto_ranges(arm, bones)
        elif ranges:
            rj = _load_json(ranges) if isinstance(ranges, str) else ranges
            bl = [b for b in rj.get("bones", []) if not bones or re.search(bones, b["bone"])]
        res = check_skinned(ob, arm, bl, rj.get("poses"), roles if roles is not None else not ranges, cfg)
        title = title or f"{armature}/{mesh}"
    summ = summarize(res, cfg, worst)
    out = dict(ok=True, mode=res["mode"], title=title, verdict=summ["verdict"], n_poses=summ["n_poses"], n_fail=summ["n_fail"],
               secs=res["secs"], thresholds=cfg, worst=summ["worst"], joints=summ["joints"],
               poses=[dict((k, v) for k, v in p.items() if not k.startswith("_") and k not in ("per_joint", "worst_faces")) for p in res["poses"]])
    if res["mode"] == "rigid":
        out["rest_void_pct"] = max([p["void_rest_pct"] for p in res["poses"]] or [0])
        if out["rest_void_pct"] > 80:
            out["warning"] = "rest void >80%: part normals probably point inward, void metric unreliable"
    ranked = sorted(res["poses"], key=lambda p: -p["score"])[:worst]
    if sheet:
        cells = (_cells_rigid(res, ranked, cfg, view_radius or 0.2) if res["mode"] == "rigid"
                 else _cells_skin(res, ranked, cfg, view, view_radius))
        out["sheet"] = render_sheet(cells, sheet, cell, cols)
    if md:
        with open(md, "w", encoding="utf-8") as f:
            f.write(to_markdown(res, summ, cfg, title, sheet))
        out["md"] = md
    if json_out:
        with open(json_out, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1, default=str)
    return out


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--parts", help="parts.json (rigid mode; needs --ranges with joints)")
    p.add_argument("--ranges", help="ranges.json, or 'auto' (skinned: LIMIT_ROTATION constraints)")
    p.add_argument("--armature")
    p.add_argument("--mesh")
    p.add_argument("--bones", help="regex filter on bone names for ranges")
    p.add_argument("--roles", action="store_true", default=None, help="skinned: also run stress_poses roles")
    p.add_argument("--only", help="rigid: regex filter on joint names")
    p.add_argument("--sheet", help="contact sheet PNG of the worst poses")
    p.add_argument("--md")
    p.add_argument("--json-out", dest="json_out")
    p.add_argument("--worst", type=int, default=6)
    p.add_argument("--cell", type=int, default=336)
    p.add_argument("--cols", type=int, default=3)
    p.add_argument("--view", help="camera direction x,y,z for skinned cells")
    p.add_argument("--view-radius", dest="view_radius", type=float)
    p.add_argument("--title")
    for k, v in DEFAULTS.items():
        p.add_argument("--" + k.replace("_", "-"), dest=k, type=type(v) if v is not None else float, default=None)
    bx.cli(run, p)
