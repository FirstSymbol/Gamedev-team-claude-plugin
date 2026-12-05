"""Grade a retopology result (case `retopo`).

Usage: blender -b --factory-startup --python grade_retopo.py -- --candidate out/retopo.blend [--out score.json]
           [--sculpt out/inputs/retopo/sculpt.blend] [--ref out/refs/retopo_ref.json] [--allow-primitive]
Candidate = object `Retopo` (evaluated, i.e. modifiers count), else the largest mesh that is not `Sculpt`.
`--allow-primitive` disables the anti-cheat topology rejection (selftest only).

Score (0..1) = (sum_i w_i * s_i) * budget_mult * loose_mult, every s_i in 0..1 (deterministic, no rendering):
  loops        0.25  per feature (eye L, eye R, mouth): min(n_loops, 2) / 2, n_loops = closed EDGE LOOPS (Blender edge-loop
                     rule: continue straight through valence-4 vertices whose 4 faces are quads) that wind exactly once around
                     the feature centre in the front-plane projection (x, z), lie on the front half of the head, and stay
                     inside the feature's radius band; loops closer than half an edge length in mean radius count once.
  fidelity     0.20  two-sided surface distance (20k area-weighted samples each way, nearest point on the other mesh),
                     p95 / sculpt bbox diagonal: 1 up to 0.25 %, linear down to 0 at 2 % (the AC limit 0.5 % gives 0.86).
  quads        0.12  quad share of faces: 0 at <= 50 %, 1 at >= 95 %.
  poles        0.10  0.6 * exp(-n / 8) with n = sum over eye L / eye R / mouth of max(0, poles - 2): poles = valence 3 or >= 5
                     interior verts inside the feature's deformation annulus (eye-centre fan and mouth centre are outside
                     the annulus on purpose; 2 poles per feature are free: eye / mouth corners)
                     + 0.4 * clip(1 - (pole_share - 0.05) / 0.25) with pole_share = poles / interior verts.
  regularity   0.10  quads only: 0.5 * exp(-p90 corner deviation from 90 deg / 30 deg) + 0.5 * exp(-(p90 aspect - 1) / 1.5).
  manifold     0.10  exp(-40 * open_edge_share) (boundary + non-manifold edges; NO holes allowed: eyes and mouth are closed
                     surfaces in this sculpt) x 1/(1 + 0.15 * extra_shells).
  symmetry     0.08  share of vertices whose X-mirror image has a vertex within 0.35 median edge length.
  normals      0.05  0.6 * share of faces pointing the same way as the nearest sculpt surface + 0.4 * (1 - 20 * share of
                     edges with inconsistent winding), clipped.
  budget_mult  faces <= 3000 -> 1, else max(0.5, 3000 / faces).
  quad_topology_mult  0.5 + 0.5 * clip(quad_share / 0.9): an all-triangle mesh can lose at most half its score.
Rejections (total 0): topology equal to Blender's monkey primitive (507 verts / 500 faces) unless --allow-primitive; no new
topology (same vertex+face count as the sculpt, or > 0.9 * sculpt faces); NaN / no mesh / unreadable file.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
import artbench_lib as L
import retopo_lib as R

W = {"loops": 0.25, "fidelity": 0.20, "quads": 0.12, "poles": 0.10, "regularity": 0.10, "manifold": 0.10,
     "symmetry": 0.08, "normals": 0.05}
N_SAMPLES = 20000


def arg(args, key, default=None):
    return args[args.index(key) + 1] if key in args else default


def clip01(x):
    return float(min(1.0, max(0.0, x)))


class G:
    pass


def mesh_geo(ob):
    """Evaluated mesh -> arrays + BVH in world space."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    g = G()
    try:
        n = len(me.vertices)
        co = np.empty(n * 3, np.float32)
        me.vertices.foreach_get("co", co)
        mw = np.array(ob.matrix_world)
        g.V = co.reshape(n, 3).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]
        me.calc_loop_triangles()
        t = np.empty(len(me.loop_triangles) * 3, np.int32)
        me.loop_triangles.foreach_get("vertices", t)
        g.T = t.reshape(-1, 3).astype(np.int64)
        g.polys = [tuple(p.vertices) for p in me.polygons]
        g.finite = bool(np.isfinite(g.V).all())
    finally:
        ev.to_mesh_clear()
    g.V = np.nan_to_num(g.V)
    g.bvh = BVHTree.FromPolygons(g.V.tolist(), g.T.tolist()) if len(g.T) else None
    g.bmin, g.bmax = (g.V.min(0), g.V.max(0)) if n else (np.zeros(3), np.zeros(3))
    g.size = g.bmax - g.bmin
    g.tris = len(g.T)
    return g


def distances(src, dst_bvh, seed):
    pts = L.sample_surface(src, seed, N_SAMPLES)
    fn = dst_bvh.find_nearest
    out = np.empty(len(pts))
    for i, p in enumerate(pts):
        r = fn(Vector(p))
        out[i] = r[3] if r[0] is not None else 1e3
    return out


# ------------------------------------------------------------------ topology helpers (bmesh)
def build_bm(g):
    bm = bmesh.new()
    verts = [bm.verts.new(p) for p in g.V.tolist()]
    bm.verts.ensure_lookup_table()
    for pv in g.polys:
        try:
            bm.faces.new([verts[i] for i in pv])
        except ValueError:      # duplicate face
            pass
    for s in (bm.verts, bm.edges, bm.faces):         # new elements have index -1 until updated
        s.index_update()
        s.ensure_lookup_table()
    bm.normal_update()
    return bm


def is_interior(v):
    return len(v.link_edges) > 0 and all(len(e.link_faces) == 2 for e in v.link_edges)


def edge_loops(bm):
    """Closed edge loops by Blender's rule. Returns list of vertex-index lists."""
    opp = {}
    for v in bm.verts:
        if len(v.link_edges) != 4 or len(v.link_faces) != 4:
            continue
        if any(len(f.verts) != 4 for f in v.link_faces) or any(len(e.link_faces) != 2 for e in v.link_edges):
            continue
        for e in v.link_edges:
            adj = set()
            for f in e.link_faces:
                for e2 in f.edges:
                    if e2 != e and v in e2.verts:
                        adj.add(e2.index)
            rest = [x for x in v.link_edges if x != e and x.index not in adj]
            if len(rest) == 1:
                opp[(v.index, e.index)] = rest[0]
    seen, loops = set(), []
    for e0 in bm.edges:
        if e0.index in seen:
            continue
        seen.add(e0.index)
        a, b = e0.verts
        ring, chain, e, v, closed = [a.index], [e0.index], e0, b, False
        for _ in range(len(bm.edges) + 2):
            if v.index == a.index:
                closed = True
                break
            ring.append(v.index)
            nxt = opp.get((v.index, e.index))
            if nxt is None:
                break
            v = nxt.other_vert(v)
            e = nxt
            chain.append(e.index)
        if closed and len(ring) >= 3 and len(set(ring)) == len(ring):
            loops.append(ring)
            seen.update(chain)
    return loops


def loop_stats(bm, V, loops, centre_xz, scale_xz, band, y_front):
    """Loops that wind once around centre (x,z scaled by scale_xz), inside band (normalised radius), on the front."""
    found = []
    for ring in loops:
        P = V[ring]
        if (P[:, 1] > y_front).any():
            continue
        q = np.stack([(P[:, 0] - centre_xz[0]) / scale_xz[0], (P[:, 2] - centre_xz[1]) / scale_xz[1]], 1)
        r = np.hypot(q[:, 0], q[:, 1])
        if r.min() < band[0] or r.max() > band[1]:
            continue
        ang = np.unwrap(np.arctan2(q[:, 1], q[:, 0]))
        d = np.angle(np.exp(1j * (ang[0] - ang[-1])))              # closing step
        wind = (ang[-1] - ang[0] + d) / (2 * math.pi)
        if abs(abs(round(wind)) - 1) > 0 or abs(wind - round(wind)) > 0.25:
            continue
        el = np.linalg.norm(P - np.roll(P, 1, 0), axis=1)
        found.append({"rmean": float(r.mean()), "n": len(ring), "edge": float(np.median(el)),
                      "spread": float(r.max() / max(r.min(), 1e-9))})
    found.sort(key=lambda x: x["rmean"])
    out = []                                      # concentric: distinct mean radius (> half an edge length apart)
    for f in found:
        if out and abs(f["rmean"] - out[-1]["rmean"]) * min(scale_xz) < 0.5 * f["edge"]:
            continue
        out.append(f)
    return out


# ------------------------------------------------------------------ main grading
def grade(cand_path, sculpt_path, ref_path, allow_primitive=False):
    ref = json.load(open(ref_path, encoding="utf-8"))
    bpy.ops.wm.open_mainfile(filepath=sculpt_path)
    sc_ob = bpy.data.objects["Sculpt"]
    sc = mesh_geo(sc_ob)
    sc_faces = len(sc_ob.data.polygons)
    sc_verts = len(sc_ob.data.vertices)
    diag = float(np.linalg.norm(sc.size))
    sc_normals = {}
    res = {"case": "retopo", "components": {}, "scores": {}, "multipliers": {}, "flags": []}

    bpy.ops.wm.open_mainfile(filepath=cand_path)
    cands = [o for o in bpy.data.objects if o.type == 'MESH']
    ob = bpy.data.objects.get("Retopo")
    how = "named Retopo"
    if ob is None or ob.type != 'MESH':
        cands = [o for o in cands if o.name != "Sculpt"]
        if not cands:
            res.update(total=0.0, error="no mesh object `Retopo` in candidate")
            return res
        ob = max(cands, key=lambda o: len(o.data.polygons))
        how = f"fallback: largest mesh '{ob.name}' (object `Retopo` missing)"
        res["flags"].append("no_object_named_Retopo")
    res["candidate_selection"] = how
    g = mesh_geo(ob)
    nV, nF = len(g.V), len(g.polys)
    c = res["components"]
    c.update(verts=nV, faces=nF)
    if nF == 0 or not g.finite:
        res.update(total=0.0, error="empty mesh or NaN vertices")
        return res
    sig = ref["primitive_sig"]
    if not allow_primitive and nV == sig["verts"] and nF == sig["faces"]:
        res.update(total=0.0, error="rejected: topology equals Blender's monkey primitive (507 verts / 500 faces)")
        return res
    if (nV == sc_verts and nF == sc_faces) or nF > 0.9 * sc_faces:
        res.update(total=0.0, error="rejected: no new topology (the sculpt itself or a near copy)")
        return res

    nq = sum(1 for p in g.polys if len(p) == 4)
    nt = sum(1 for p in g.polys if len(p) == 3)
    ng = nF - nq - nt
    c.update(quads=nq, tris=nt, ngons=ng, quad_ratio=round(nq / nF, 4), triangles_after_triangulation=g.tris)
    budget = R.SPEC["budget_faces"]
    c["budget_faces"] = budget
    res["multipliers"]["budget"] = 1.0 if nF <= budget else max(0.5, budget / nF)
    res["multipliers"]["quad_topology"] = 0.5 + 0.5 * clip01(nq / nF / 0.9)    # a triangle soup is not a rigging mesh

    # --- fidelity (two-sided)
    d1 = distances(g, sc.bvh, 1)                                       # candidate -> sculpt
    d2 = distances(sc, g.bvh, 2)                                       # sculpt -> candidate
    both = np.concatenate([d1, d2])
    p95 = float(np.percentile(both, 95))
    c.update(p95_dist_m=round(p95, 6), p95_dist_pct_diag=round(100 * p95 / diag, 4),
             cand_to_sculpt_p95_pct=round(100 * float(np.percentile(d1, 95)) / diag, 4),
             sculpt_to_cand_p95_pct=round(100 * float(np.percentile(d2, 95)) / diag, 4),
             mean_dist_pct_diag=round(100 * float(both.mean()) / diag, 4), bbox_diag_m=round(diag, 4))
    s_fid = clip01(1 - max(0.0, p95 / diag - 0.0025) / 0.0175)

    # --- topology
    heavy = nF > 30000
    bm = build_bm(g)
    edges = len(bm.edges)
    boundary = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    nonman = sum(1 for e in bm.edges if len(e.link_faces) > 2)
    incons = sum(1 for e in bm.edges if len(e.link_faces) == 2 and not e.is_contiguous)
    seen, shells = set(), 0
    for v in bm.verts:
        if v.index in seen:
            continue
        shells += 1
        st = [v]
        seen.add(v.index)
        while st:
            x = st.pop()
            for e in x.link_edges:
                o = e.other_vert(x)
                if o.index not in seen:
                    seen.add(o.index)
                    st.append(o)
    open_share = (boundary + nonman) / max(edges, 1)
    c.update(edges=edges, boundary_edges=boundary, nonmanifold_edges=nonman, shells=shells,
             inconsistent_winding_edges=incons)
    s_man = math.exp(-40 * open_share) / (1 + 0.15 * max(0, shells - 1))

    s_quads = clip01((nq / nF - 0.5) / 0.45)

    # --- poles
    val = np.array([len(v.link_edges) for v in bm.verts])
    inter = np.array([is_interior(v) for v in bm.verts])
    is_pole = inter & (val != 4)
    p3, p5 = int((inter & (val == 3)).sum()), int((inter & (val >= 5)).sum())
    pole_share = float(is_pole.sum() / max(inter.sum(), 1))
    c.update(poles_total=int(is_pole.sum()), poles_valence3=p3, poles_valence5plus=p5,
             pole_share=round(pole_share, 4), interior_verts=int(inter.sum()))
    V = g.V
    zones = ref["zones"]
    y_front = float(sc.bmin[1] + sc.size[1] * 0.5)
    feats = {}
    for name in ("eye_L", "eye_R"):
        z = zones[name]
        cx, cz = z["centre"][0], z["centre"][2]
        feats[name] = dict(centre=(cx, cz), scale=(1.0, 1.0), band=z["band_r"], pole=z["pole_annulus_r"])
    zm = zones["mouth"]
    feats["mouth"] = dict(centre=(zm["centre"][0], zm["centre"][2]), scale=tuple(zm["axes"]), band=zm["band_rho"],
                          pole=zm["pole_annulus_rho"])
    zone_poles, zone_nonquad = {}, {}
    for name, f in feats.items():
        rr = np.hypot((V[:, 0] - f["centre"][0]) / f["scale"][0], (V[:, 2] - f["centre"][1]) / f["scale"][1])
        m = is_pole & (rr >= f["pole"][0]) & (rr <= f["pole"][1]) & (V[:, 1] < y_front)
        zone_poles[name] = int(m.sum())
        cnt = 0
        for p in g.polys:
            if len(p) != 4:
                pc = V[list(p)].mean(0)
                r2 = math.hypot((pc[0] - f["centre"][0]) / f["scale"][0], (pc[2] - f["centre"][1]) / f["scale"][1])
                if f["pole"][0] <= r2 <= f["pole"][1] and pc[1] < y_front:
                    cnt += 1
        zone_nonquad[name] = cnt
    n_zone = sum(max(0, n - 2) for n in zone_poles.values())      # 2 poles per feature are fine (eye corners, mouth corners)
    c.update(zone_poles=zone_poles, zone_non_quad_faces=zone_nonquad, zone_poles_excess=n_zone)
    s_pole = 0.6 * math.exp(-n_zone / 8.0) + 0.4 * clip01(1 - (pole_share - 0.05) / 0.25)

    # --- loops
    loop_counts, loop_info = {}, {}
    if heavy:
        res["flags"].append("loops_skipped_heavy_mesh")
        for name in feats:
            loop_counts[name], loop_info[name] = 0, []
    else:
        loops = edge_loops(bm)
        c["closed_edge_loops_total"] = len(loops)
        for name, f in feats.items():
            ls = loop_stats(bm, V, loops, f["centre"], f["scale"], f["band"], y_front)
            loop_counts[name] = len(ls)
            loop_info[name] = [{"mean_radius": round(x["rmean"], 3), "verts": x["n"]} for x in ls]
    c["loops_per_feature"] = loop_counts
    c["loops_detail"] = loop_info
    s_loops = float(np.mean([min(n, 2) / 2 for n in loop_counts.values()]))

    # --- regularity (quads)
    quads = [p for p in g.polys if len(p) == 4]
    if quads:
        Q = V[np.array(quads)]
        E = np.roll(Q, -1, 1) - Q
        El = np.linalg.norm(E, axis=2)
        a = -np.roll(E, 1, 1)
        b = E
        cosang = (a * b).sum(2) / np.maximum(np.linalg.norm(a, axis=2) * El, 1e-12)
        dev = np.abs(np.degrees(np.arccos(np.clip(cosang, -1, 1))) - 90.0)
        asp = El.max(1) / np.maximum(El.min(1), 1e-12)
        p90d, p90a = float(np.percentile(dev, 90)), float(np.percentile(asp, 90))
        c.update(quad_corner_dev_mean_deg=round(float(dev.mean()), 2), quad_corner_dev_p90_deg=round(p90d, 2),
                 quad_aspect_p50=round(float(np.median(asp)), 3), quad_aspect_p90=round(p90a, 3))
        s_reg = 0.5 * math.exp(-p90d / 30.0) + 0.5 * math.exp(-(p90a - 1) / 1.5)
        s_reg *= nq / nF                                                # tris/ngons are not regular quads
    else:
        s_reg = 0.0

    # --- symmetry (topological, X mirror)
    kd = KDTree(nV)
    for i, p in enumerate(V):
        kd.insert(Vector(p), i)
    kd.balance()
    ed = np.array([(V[e.verts[0].index] - V[e.verts[1].index]) for e in bm.edges])
    med_edge = float(np.median(np.linalg.norm(ed, axis=1))) if len(ed) else 1e-3
    ok = 0
    for p in V:
        _, _, dd = kd.find(Vector((-p[0], p[1], p[2])))
        ok += dd <= 0.35 * med_edge
    sym = ok / nV
    c.update(symmetry_share=round(sym, 4), median_edge_m=round(med_edge, 5))
    s_sym = sym

    # --- normals
    pts, same = [], 0
    for f in bm.faces:
        r = sc.bvh.find_nearest(f.calc_center_median())
        if r[0] is not None and f.normal.dot(r[1]) > 0:
            same += 1
    out_share = same / max(len(bm.faces), 1)
    c.update(normals_outward_share=round(out_share, 4), inconsistent_winding_share=round(incons / max(edges, 1), 4))
    s_norm = clip01(0.6 * out_share + 0.4 * (1 - 20 * incons / max(edges, 1)))
    bm.free()

    S = {"loops": s_loops, "fidelity": s_fid, "quads": s_quads, "poles": s_pole, "regularity": s_reg,
         "manifold": s_man, "symmetry": s_sym, "normals": s_norm}
    res["scores"] = {k: round(v, 4) for k, v in S.items()}
    res["weights"] = W
    raw = sum(W[k] * S[k] for k in W)
    res["multipliers"] = {k: round(v, 4) for k, v in res["multipliers"].items()}
    tot = raw
    for v in res["multipliers"].values():
        tot *= v
    res["total"] = round(clip01(tot), 4)
    res["raw_weighted"] = round(raw, 4)
    return res


def main():
    args = L.script_args()
    cand = arg(args, "--candidate")
    out = arg(args, "--out", os.path.join(os.path.dirname(cand), "score.json"))
    sculpt = arg(args, "--sculpt", R.SCULPT_BLEND)
    ref = arg(args, "--ref", R.REF_JSON)
    try:
        result = grade(cand, sculpt, ref, allow_primitive="--allow-primitive" in args)
    except Exception as e:  # unreadable/corrupt candidate scores 0, never crashes the bench
        import traceback
        result = {"case": "retopo", "total": 0.0, "error": f"{type(e).__name__}: {e}",
                  "trace": traceback.format_exc()[-800:]}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print("SCORE_JSON " + json.dumps(result))


if __name__ == "__main__":
    main()
