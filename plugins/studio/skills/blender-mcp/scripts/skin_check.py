"""Judge skin weights in motion: bend and twist every deform bone and report volume loss, stretch, tears and stray influences per joint.

Volume loss is given in % of a limb piece 2 radii long to each side of the joint; thickness is what is left of the distance skin to joint.
The posed mesh is computed from the vertex groups alone (linear blend skinning, normalised, no Preserve Volume): what an engine shows.
Nothing in the file is changed. Default poses: every bone that has skin bends to four sides by --angle (a joint of a thick, short part by
--trunk-angle) and twists by --twist about its own axis, both ways. --poses replaces them by exact poses, [world axis, degrees] per bone:
  {"elbow": {"forearm.L": [[1, 0, 0], 90]}, "squat": {"thigh.L": [[1, 0, 0], -90], "shin.L": [[1, 0, 0], 110]}}
  blender -b f.blend -P skin_check.py -- --armature Rig --meshes Body [--bones forearm.L shin.L] [--angle 60] [--trunk-angle 25]
          [--twist 45] [--poses poses.json] [--worst 12]
  MCP: import skin_check; print(skin_check.run(armature="Rig", meshes=["Body"]))
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skin_weights import bpy, components, seg_dist, unit, weld  # noqa: E402

if bpy:
    import _bpyx as bx
    from skin_weights import deform_bones, mesh_world

LIMITS = dict(volume_loss_pct=20.0, stretch_p99=2.5, thickness=0.70, tear_pct=0.1, stray_pct=1.0, torn_edges=3)      # tear and stray in % of the model size


def rot(axis, deg):
    a, t = unit(axis), np.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * (K @ K)


def motion(head, par, rots):
    """World matrices rest -> posed (bones, 3, 4); rots = {bone: 3x3 about its own head in rest world axes}."""
    D, done = np.zeros((len(par), 3, 4)), set()

    def go(b):
        if b in done:
            return
        P = np.eye(3, 4)
        if par[b] >= 0:
            go(par[b])
            P = D[par[b]]
        R = rots.get(b, np.eye(3))
        D[b] = np.column_stack([P[:, :3] @ R, P[:, :3] @ (head[b] - R @ head[b]) + P[:, 3]])
        done.add(b)
    for b in range(len(par)):
        go(b)
    return D


def skinned(V, W, D):
    M = np.tensordot(W, D, 1)
    return np.einsum("nij,nj->ni", M[:, :, :3], V) + M[:, :, 3]


def volume(X, T, rim, loop):
    """Volume of the mesh, every open rim closed by a fan. Parts that only move do not change it, so a difference is made by the joints."""
    X = X - X[T[:, 0]].mean(0)
    v = np.einsum("ij,ij->", X[T[:, 0]], np.cross(X[T[:, 1]], X[T[:, 2]]))
    if len(rim):
        n = np.maximum(np.bincount(loop), 1)
        C = np.stack([np.bincount(loop, X[rim[:, 0], k]) for k in range(3)], 1) / n[:, None]
        v += np.einsum("ij,ij->", C[loop], np.cross(X[rim[:, 1]], X[rim[:, 0]]))
    return v / 6


def rim_of(T, n):
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    e = e[~np.isin(e[:, 0] * n + e[:, 1], e[:, 1] * n + e[:, 0])]
    if not len(e):
        return e, np.zeros(0, int)
    u, i = np.unique(e, return_inverse=True)
    i = i.reshape(-1, 2)
    return e, components(len(u), i[:, 0], i[:, 1])[i[:, 0]]


def check(V, T, bones, W, only=None, angle=60.0, trunk_angle=25.0, twist=45.0, poses=None):
    """V, T world mesh; bones [dict(name, head, tail, parent)]; W verts x bones as stored in the file -> (rows, one per joint and pose; hygiene)."""
    names, par = [b["name"] for b in bones], [b["parent"] for b in bones]
    head, tail = np.array([b["head"] for b in bones], float), np.array([b["tail"] for b in bones], float)
    size, nb = float(np.ptp(V, axis=0).max()), len(bones)
    s = W.sum(1)
    hyg = dict(verts=len(V), unweighted=int((s < 1e-3).sum()), over_4=int(((W > 1e-5).sum(1) > 4).sum()), not_normalised=int((np.abs(s - 1) > 1e-2).sum()))
    W = np.where(s[:, None] > 1e-3, W / np.maximum(s, 1e-9)[:, None], 0)
    held = s > 1e-3
    w = weld(V, 2e-6 * size)
    first = np.unique(w, return_index=True)[1]
    Tw = first[w[T]]
    Tw = Tw[(Tw[:, 0] != Tw[:, 1]) & (Tw[:, 1] != Tw[:, 2]) & (Tw[:, 0] != Tw[:, 2])]
    E = np.unique(np.sort(np.concatenate([Tw[:, [0, 1]], Tw[:, [1, 2]], Tw[:, [2, 0]]]), 1), axis=0)
    rest = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
    E, rest = E[rest > 1e-7 * size], rest[rest > 1e-7 * size]
    dist = np.stack([seg_dist(V, head[b], tail[b])[0] for b in range(nb)], 1)
    main = W.argmax(1)
    girth = np.array([dist[held & (main == b), b].mean() if (held & (main == b)).sum() > 3 else np.nan for b in range(nb)])
    length = np.linalg.norm(tail - head, axis=1)
    under = np.eye(nb, dtype=bool)
    for b in range(nb):
        p = par[b]
        while p >= 0:
            under[p, b] = True
            p = par[p]

    def zone(b):
        r = np.nanmax([np.nanmean([girth[b], girth[par[b]]]) if np.isfinite([girth[b], girth[par[b]]]).any() else 0, 0.004 * size])
        band = (W[:, under[b]].sum(1) > 0.2) & (W[:, under[b]].sum(1) < 0.8)          # a joint buried in a thick part (palm, hip) moves more flesh than its own
        r = max(r, float(np.linalg.norm(V[band] - head[b], axis=1).mean()) if band.any() else 0)
        near = (np.linalg.norm(V - head[b], axis=1) < 2.5 * r) & (W[:, [b, par[b]]].sum(1) > 0.2)
        return r, near, near[E].all(1)

    rim, loop = rim_of(Tw, len(V))
    v0 = volume(V, Tw, rim, loop)
    zones, todo, unknown = {}, [], []
    if poses:
        for name, p in poses.items():
            unknown += [q for q in p if q not in names]
            todo.append((name, {names.index(q): (unit(v[0]), float(v[1])) for q, v in p.items() if q in names}))
        if unknown:
            raise ValueError(f"poses name bones that are not deform bones: {sorted(set(unknown))}")
    else:
        for b in range(nb):
            if par[b] < 0 or not np.isfinite(girth[b]) or (only and names[b] not in only):
                continue
            d, d0 = unit(tail[b] - head[b]), unit(tail[par[b]] - head[par[b]])
            u = np.cross(d0, d)
            u = unit(u if np.linalg.norm(u) > 0.09 else np.cross(d, np.eye(3)[np.abs(d).argmin()]))        # the rest bend shows the hinge
            zones[b] = zone(b)
            a = trunk_angle if zones[b][0] > 0.55 * min(length[b], length[par[b]]) else angle
            for tag, ax, x in (("bend +a", u, a), ("bend -a", u, -a), ("bend +b", np.cross(d, u), a), ("bend -b", np.cross(d, u), -a), ("twist +", d, twist), ("twist -", d, -twist)):
                todo.append((f"{names[b]} {tag} {abs(x):.0f}", {b: (ax, x)}))
    if not todo:
        raise ValueError("no joint to test: the bones have no weights, no parent, or --bones matches none of them")
    rows = []
    for name, R in todo:
        turn = {b: rot(*q) for b, q in R.items()}
        X = skinned(V, W, motion(head, par, turn))
        X[~held] = V[~held]
        moved = under[list(R)].any(0)
        far = np.linalg.norm(X - V, axis=1)
        gap = np.linalg.norm(X - X[first[w]], axis=1)
        now = np.linalg.norm(X[E[:, 0]] - X[E[:, 1]], axis=1)
        torn = int(((now > 4 * rest) & (now - rest > 0.02 * size)).sum())          # anywhere on the mesh, not only at the joint
        dm, ds = dist[:, moved].min(1), dist[:, ~moved].min(1) if not moved.all() else np.full(len(V), np.inf)
        reach = np.nanmax(np.where(moved, girth, np.nan)) if np.isfinite(girth[moved]).any() else 0.01 * size
        out = np.nonzero((dm > 2.5 * reach) & (dm > 1.5 * ds) & (far > 1e-3 * size))[0]
        lost, piece = v0 - volume(X, Tw, rim, loop), sum(4 * np.pi * zones.setdefault(b, zone(b))[0] ** 3 for b in R if par[b] >= 0)
        for b in R:
            if par[b] < 0:
                continue
            r, near, e = zones[b]
            row = dict(joint=names[b], pose=name, stretch_p99=1.0, volume_loss_pct=float(max(lost * np.sign(v0) / piece, 0) * 100), thickness=1.0)
            if e.any():
                row["stretch_p99"] = float(np.percentile(now[e] / rest[e], 99))
            core = near & (np.linalg.norm(V - head[b], axis=1) < 1.3 * r) & held
            if core.sum() > 5:
                P = motion(head, par, {k: q for k, q in turn.items() if k != b})[par[b]]
                c, ax = P[:, :3] @ head[b] + P[:, 3], P[:, :3] @ unit(tail[b] - head[b])
                q0, q1 = V[core] - head[b], X[core] - c
                if abs(R[b][0] @ unit(tail[b] - head[b])) > 0.9:          # a twist keeps the height, so look at the distance to the axis
                    q0, q1 = q0 - np.outer(q0 @ unit(tail[b] - head[b]), unit(tail[b] - head[b])), q1 - np.outer(q1 @ ax, ax)
                l0 = np.linalg.norm(q0, axis=1)
                ok = l0 > 0.3 * r
                if ok.any():
                    row["thickness"] = float(np.percentile(np.linalg.norm(q1[ok], axis=1) / l0[ok], 5))
            row.update(torn_edges=torn, tear_pct=float(gap.max() / size * 100), stray_verts=len(out), stray_pct=float(far[out].max() / size * 100) if len(out) else 0.0)
            if len(out):
                k = out[far[out].argmax()]
                g = int(np.where(moved, W[k], 0).argmax())
                row["stray_at"] = dict(vertex=int(k), group=names[g], weight=round(float(W[k, g]), 3), closest_bone=names[int(dist[k].argmin())])
            row["fails"] = [m for m, x in LIMITS.items() if (row[m] < x if m == "thickness" else row[m] > x)]
            row["score"] = max((LIMITS[m] / max(row[m], 1e-6)) if m == "thickness" else row[m] / x for m, x in LIMITS.items())
            rows.append({k: round(x, 3) if isinstance(x, float) else x for k, x in row.items()})
    return rows, hyg


def groups(ob, names):
    """Weights of the deform bones, verts x bones."""
    ix = {g.index: names.index(g.name) for g in ob.vertex_groups if g.name in names}
    W = np.zeros((len(ob.data.vertices), len(names)))
    for v in ob.data.vertices:
        for g in v.groups:
            if g.group in ix:
                W[v.index, ix[g.group]] = g.weight
    return W


def run(armature=None, meshes=None, bones=None, angle=60.0, trunk_angle=25.0, twist=45.0, poses=None, worst=12, **_):
    arm = bpy.data.objects.get(armature)
    if arm is None or arm.type != "ARMATURE":
        raise ValueError(f"{armature!r} is not an armature in this file")
    if isinstance(poses, str):
        with open(poses, encoding="utf-8") as f:
            poses = json.load(f)
    bl = deform_bones(arm)
    names = [b["name"] for b in bl]
    if [b for b in bones or [] if b not in names]:
        raise ValueError(f"not deform bones of {arm.name}: {[b for b in bones if b not in names]}")
    control = {b.name for b in arm.data.bones if not b.use_deform}
    Vs, Ts, Ws, n, hidden, per = [], [], [], 0, {}, {}
    for ob in bx.objects(meshes):
        V, T = mesh_world(ob)
        Vs.append(V)
        Ts.append(T + n)
        Ws.append(groups(ob, names))
        n += len(V)
        per[ob.name] = int((Ws[-1].sum(1) < 1e-3).sum())
        bad = {g.index: g.name for g in ob.vertex_groups if g.name in control}
        used = {bad[g.group] for v in ob.data.vertices for g in v.groups if g.group in bad and g.weight > 1e-4}
        if used:
            hidden[ob.name] = sorted(used)
    rows, hyg = check(np.concatenate(Vs), np.concatenate(Ts), bl, np.concatenate(Ws), bones, angle, trunk_angle, twist, poses)
    rows.sort(key=lambda r: -r["score"])
    joints = {}
    for r in rows:
        joints.setdefault(r["joint"], r)
    fails = sorted({m for r in rows for m in r["fails"]}) + [k for k in ("unweighted", "over_4", "not_normalised") if hyg[k]] + (["weight_on_control_bones"] if hidden else [])
    return {"ok": True, "verdict": "FAIL" if fails else "PASS", "fails": fails, "hygiene": dict(hyg, unweighted_per_mesh=per, weight_on_control_bones=hidden), "limits": LIMITS,
            "joints_tested": len(joints), "joints_failed": sum(1 for j in joints if any(r["fails"] for r in rows if r["joint"] == j)), "worst": list(joints.values())[:int(worst)]}


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--armature", required=True)
    p.add_argument("--meshes", nargs="+", required=True)
    p.add_argument("--bones", nargs="*", default=None, help="only these joints")
    p.add_argument("--angle", type=float, default=60.0)
    p.add_argument("--trunk-angle", type=float, default=25.0)
    p.add_argument("--twist", type=float, default=45.0)
    p.add_argument("--poses", default=None, help="JSON file with exact poses, replaces the default ones")
    p.add_argument("--worst", type=int, default=12, help="how many joints to list")
    bx.cli(run, p)
