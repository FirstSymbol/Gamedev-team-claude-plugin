"""body_seg: skeleton-driven segmentation of organic / humanoid shells for model_card.py (helper module, numpy only, no bpy).

humanoid_segments(V, T, tris, lo, hi)  -> (tri labels, info[role,parent], extra) or None   (standing T / A / mild pose, Z up, L = +X)
  1. voxel-cell surface graph (diag/130); root = cell nearest to the cell centroid
  2. tips = farthest-first geodesic search with a 0.22 H exclusion radius -> head (top, centred), 2 hands (lateral, mid height), 2 feet (low)
  3. per tip: level sets of the tip distance; the limb ends at the first ring that suddenly widens (shoulder / hip / neck base):
     ring perimeter > 0.42 H, or > 0.28 H and 1.5x the minimum of the 3 previous rings
  4. limb cells = tip distance < that ring; axial coordinate t = L - (distance from the base ring);
     joints at the ring-population minimum (wrist / elbow / ankle / knee) within +-7 % of the anthropometric fraction
  5. trunk = the rest, cut pelvis / abdomen / chest at 27 % / 63 % of its height; labels smoothed by an edge-neighbour majority filter
section_metrics(S, ctr, R, ext, up) : length + width / depth / circumference (convex hull) at proximal / mid / distal.
"""
import heapq

import numpy as np

MM = 1000.0


def _r(x, n=1):
    return np.round(np.asarray(x, float), n)


def components(n, a, b):
    lab = np.arange(n)
    if len(a) == 0:
        return lab
    while True:
        m = np.minimum(lab[a], lab[b])
        new = lab.copy()
        np.minimum.at(new, a, m)
        np.minimum.at(new, b, m)
        new = new[new]
        if np.array_equal(new, lab):
            return lab
        lab = new


def dijkstra_multi(adj, srcs, n):
    d = np.full(n, np.inf)
    h = []
    for s0 in np.atleast_1d(srcs):
        d[s0] = 0.0
        h.append((0.0, int(s0)))
    heapq.heapify(h)
    while h:
        du, u = heapq.heappop(h)
        if du > d[u]:
            continue
        for v, w in adj[u]:
            nd = du + w
            if nd < d[v]:
                d[v] = nd
                heapq.heappush(h, (nd, v))
    return d


def tri_pairs(Tl):
    """Edge-adjacent triangle pairs of a (n,3) index array -> (t1, t2)."""
    e = np.concatenate([Tl[:, [0, 1]], Tl[:, [1, 2]], Tl[:, [2, 0]]])
    tid = np.tile(np.arange(len(Tl)), 3)
    k = np.sort(e, axis=1)
    key = k[:, 0].astype(np.int64) * (int(Tl.max()) + 1) + k[:, 1]
    o = np.argsort(key, kind="stable")
    ks, ts = key[o], tid[o]
    same = ks[1:] == ks[:-1]
    i = np.nonzero(same)[0]
    return ts[i], ts[i + 1]


def build_graph(V, T, tris, div):
    """Voxel-cell surface graph of a shell: cells, vertex -> cell map, weighted adjacency lists."""
    verts = np.unique(T[tris])
    P = V[verts]
    diag = float(np.linalg.norm(P.max(0) - P.min(0)))
    s = diag / div
    ijk = np.floor((P - P.min(0)) / s).astype(np.int64)
    _, vc = np.unique(ijk, axis=0, return_inverse=True)
    vc = vc.ravel()
    nc = int(vc.max()) + 1
    cnt = np.bincount(vc, minlength=nc)
    cpos = np.stack([np.bincount(vc, P[:, k], minlength=nc) for k in range(3)], 1) / cnt[:, None]
    vmap = np.full(len(V), -1, np.int64)
    vmap[verts] = vc
    tv = vmap[T[tris]]
    ed = np.concatenate([tv[:, [0, 1]], tv[:, [1, 2]], tv[:, [2, 0]]])
    ed = ed[ed[:, 0] != ed[:, 1]]
    ed = np.unique(np.sort(ed, axis=1), axis=0)
    w = np.linalg.norm(cpos[ed[:, 0]] - cpos[ed[:, 1]], axis=1)
    adj = [[] for _ in range(nc)]
    for (u, v), ww in zip(ed.tolist(), w.tolist()):
        adj[u].append((v, ww))
        adj[v].append((u, ww))
    return dict(s=s, nc=nc, cpos=cpos, vmap=vmap, adj=adj, ed=ed, cnt=cnt)


def _med3(x):
    x = np.asarray(x, float)
    y = x.copy()
    if len(y) > 2:
        y[1:-1] = np.median(np.stack([x[:-2], x[1:-1], x[2:]]), axis=0)
    return y


def smooth_tri_labels(Tl, lab, passes=3):
    """Majority filter over edge neighbours (kills salt-and-pepper labels)."""
    t1, t2 = tri_pairs(Tl)
    lab = lab.copy()
    n = len(lab)
    a = np.concatenate([t1, t2])
    b = np.concatenate([t2, t1])
    o = np.argsort(a, kind="stable")
    a, b = a[o], b[o]
    start = np.searchsorted(a, np.arange(n))
    for _ in range(passes):
        nl = np.full((n, 3), -1, np.int64)
        for k in range(3):
            idx = start + k
            ok = (idx < len(a)) & (a[np.minimum(idx, len(a) - 1)] == np.arange(n))
            nl[ok, k] = lab[b[idx[ok]]]
        c01, c02, c12 = nl[:, 0] == nl[:, 1], nl[:, 0] == nl[:, 2], nl[:, 1] == nl[:, 2]
        cand = np.where(c01 | c02, nl[:, 0], np.where(c12, nl[:, 1], lab))
        new = np.where((cand >= 0) & (cand != lab), cand, lab)
        if np.array_equal(new, lab):
            break
        lab = new
    return lab


def keep_largest(Tl, lab):
    """Every label keeps its largest edge-connected piece; small pieces join the neighbour label they touch most."""
    t1, t2 = tri_pairs(Tl)
    lab = lab.copy()
    for _ in range(4):
        ok = lab[t1] == lab[t2]
        comp = components(len(lab), t1[ok], t2[ok])
        _, ci = np.unique(comp, return_inverse=True)
        ci = ci.ravel()
        size = np.bincount(ci)
        main = np.zeros(len(size), bool)
        seen = set()
        first = np.zeros(len(size), np.int64)
        first[ci[::-1]] = np.arange(len(lab))[::-1]
        for c in np.argsort(-size):
            l_ = int(lab[first[c]])
            if l_ not in seen:
                seen.add(l_)
                main[c] = True
        stray = ~main[ci]
        if not stray.any():
            break
        cross = ~ok
        cnt = {}
        for i, j in zip(np.concatenate([t1[cross], t2[cross]]).tolist(), np.concatenate([t2[cross], t1[cross]]).tolist()):
            if stray[i]:
                d = cnt.setdefault(int(ci[i]), {})
                d[int(lab[j])] = d.get(int(lab[j]), 0) + 1
        if not cnt:
            break
        for c, d in cnt.items():
            lab[ci == c] = max(d, key=d.get)
    return lab


# fractions of the limb length from the tip (anthropometry: hand .108 / forearm .146 / upper arm .186 H;
# foot ~.14 / shin .246 / thigh .215 H; head .13 of head+neck .21 H)
LIMB_CUTS = {"arm": [("hand", 0.245), ("forearm", 0.575), ("upper_arm", 1.0)],
             "leg": [("foot", 0.23), ("shin", 0.64), ("thigh", 1.0)],
             "head": [("head", 0.68), ("neck", 1.0)]}


def chin_z(P, lo, hi):
    """Chin underside height (absolute z) from the sagittal front profile of the head: scanning down from 0.93 H, the first slice whose
    front-most y (front = -Y) retreats > 0.02 H behind the face front (jaw -> throat).  None when no clear step."""
    H = float(hi[2] - lo[2])
    cx = 0.5 * float(lo[0] + hi[0])
    m = (np.abs(P[:, 0] - cx) < 0.03 * H) & (P[:, 2] > lo[2] + 0.78 * H)
    if m.sum() < 50:
        return None
    Q = P[m]
    zb = np.floor((Q[:, 2] - lo[2]) / (0.005 * H)).astype(int)
    fy = {b: float(Q[zb == b, 1].min()) for b in np.unique(zb)}
    top = int(0.93 * 200)
    face = min(v for b, v in fy.items() if b >= top - 20)
    for b in range(top, int(0.78 * 200), -1):
        if b in fy and fy[b] > face + 0.02 * H:
            return float(lo[2] + (b + 1) * 0.005 * H)
    return None


def humanoid_segments(V, T, tris, lo, hi, div=130, debug=False):
    size = hi - lo
    H = float(size[2])
    P0 = V[np.unique(T[tris])]
    zchin = chin_z(P0, lo, hi)
    g = build_graph(V, T, tris, div)
    nc, cpos, adj, s, vmap = g["nc"], g["cpos"], g["adj"], g["s"], g["vmap"]
    if nc < 300:
        return None
    wb = 1.5 * s
    root = int(np.argmin(np.linalg.norm(cpos - cpos.mean(0), axis=1)))
    dr = dijkstra_multi(adj, root, nc)
    dm = np.where(np.isfinite(dr), dr, -1.0)
    dm0 = dm.copy()
    tips, dts = [], []
    for _ in range(7):
        t = int(np.argmax(dm))
        if dm[t] < 0.25 * H:
            break
        dt = dijkstra_multi(adj, t, nc)
        tips.append(t)
        dts.append(dt)
        dm[dt < 0.22 * H] = -1.0
    if debug:
        print("graph nc", nc, "s", round(s, 4), "H", round(H, 3), "tips", len(tips))
    if len(tips) < 5:
        return None
    pts = cpos[tips]
    cx = float(cpos[:, 0].mean())
    zr = (pts[:, 2] - lo[2]) / H
    xr = (pts[:, 0] - cx) / H
    if debug:
        print("tips d01..", [[round(float(dts[a][tips[b]]) / H, 2) for b in range(len(tips))] for a in range(len(tips))])
        print("tips xyz", np.round((pts - lo) / H, 3).tolist(), "droot", [round(float(dm0[t]) / H, 3) for t in tips])
        print("tips zr",np.round(zr, 2).tolist(), "xr", np.round(xr, 2).tolist())
    ih = [i for i in range(len(tips)) if zr[i] > 0.78 and abs(xr[i]) < 0.12]
    if not ih:
        return None
    ih = max(ih, key=lambda i: zr[i])
    feet = [i for i in range(len(tips)) if zr[i] < 0.2 and i != ih]
    hands = [i for i in range(len(tips)) if zr[i] >= 0.2 and abs(xr[i]) > 0.07 and i != ih]
    if len(feet) < 2 or len(hands) < 2:
        return None
    hands = sorted(hands, key=lambda i: pts[i, 0])
    fl = [i for i in feet if pts[i, 0] <= cx] or feet
    fr = [i for i in feet if pts[i, 0] >= cx] or feet
    feet = [min(fl, key=lambda i: (round(zr[i] / 0.03), pts[i, 0])), min(fr, key=lambda i: (round(zr[i] / 0.03), -pts[i, 0]))]  # per side the LOWEST tip: no calf/heel spur as a foot
    hands = [hands[0], hands[-1]]
    if pts[feet[0], 0] > cx or pts[feet[1], 0] < cx or pts[hands[0], 0] > cx or pts[hands[1], 0] < cx:
        return None
    specs = [("head", ih, ""), ("arm", hands[1], "_L"), ("arm", hands[0], "_R"), ("leg", feet[1], "_L"), ("leg", feet[0], "_R")]
    owner = np.full(nc, -1, np.int64)
    score = np.full(nc, np.inf)
    limbs, pre = [], []
    for k, (kind, ti, sfx) in enumerate(specs):
        dt = dts[ti]
        fin = np.isfinite(dt)
        band = np.where(fin, np.floor(np.where(fin, dt, 0) / wb), -1).astype(np.int64)
        nb = int(band.max()) + 1
        Pb = np.bincount(band[fin], minlength=nb) * s * s / wb / 1.35
        Pm = _med3(Pb)
        b0 = int((0.15 if kind == "head" else 0.30) * H / wb)
        J = None
        if kind == "head":   # neck waist = ring minimum 0.14..0.24 H from the crown; the neck runs ~0.045 H below it
            a_, b_ = int(0.14 * H / wb), min(int(0.24 * H / wb), nb - 2)
            if b_ > a_:
                J = a_ + int(np.argmin(Pm[a_:b_ + 1])) + int(0.045 * H / wb) + 1
        else:
            for b in range(b0, nb - 1):
                prev = Pm[max(0, b - 3):b].min()
                if Pm[b] > 0.42 * H or (Pm[b] > 0.28 * H and Pm[b] > 1.5 * prev):
                    J = b
                    break
        if debug:
            print("limb", kind, sfx, "J", J, "nb", nb, "P/H", np.round(Pm[::4] / H, 2).tolist())
        if J is None:
            return None
        pre.append((kind, sfx, k, dt, fin, band, J))
    for a_, b_ in ((1, 2), (3, 4)):   # L/R pairs share the base ring -> symmetric limb lengths
        Jm = int(round((pre[a_][6] + pre[b_][6]) / 2))
        for i_ in (a_, b_):
            pre[i_] = pre[i_][:6] + (Jm,)
    for kind, sfx, k, dt, fin, band, J in pre:
        Jd = J * wb
        base = np.nonzero((band >= J - 1) & (band <= J))[0]
        sd = dijkstra_multi(adj, base, nc)
        cells = np.nonzero(fin & (dt < Jd))[0]
        sc = dt[cells] / Jd
        upd = sc < score[cells]
        owner[cells[upd]] = k
        score[cells[upd]] = sc[upd]
        L = float(sd[cells][np.isfinite(sd[cells])].max())
        limbs.append(dict(kind=kind, sfx=sfx, k=k, sd=sd, L=L, J=Jd))
    for lim in limbs:
        lo_f, hi_f = {"arm": (0.22, 0.7), "leg": (0.3, 0.62), "head": (0.08, 0.32)}[lim["kind"]]
        if debug:
            print("limb length/H", lim["kind"], lim["sfx"], round(lim["L"] / H, 3))
        if not lo_f * H <= lim["L"] <= hi_f * H:
            return None
    info = []
    seg = np.full(nc, -1, np.int64)

    def new_seg(role, parent):
        info.append(dict(role=role, parent=parent, is_root=False))
        return len(info) - 1
    tr = np.nonzero(owner < 0)[0]
    if len(tr) < 20:
        return None
    zt = cpos[tr, 2]
    z0, z1 = float(zt.min()), float(zt.max())
    ids_tr = [new_seg("pelvis", None), new_seg("abdomen", None), new_seg("chest", None)]
    info[ids_tr[0]]["is_root"] = True
    info[ids_tr[1]]["parent"] = ids_tr[0]
    info[ids_tr[2]]["parent"] = ids_tr[1]
    u = (zt - z0) / max(z1 - z0, 1e-9)
    seg[tr] = np.where(u < 0.27, ids_tr[0], np.where(u < 0.63, ids_tr[1], ids_tr[2]))
    joints = {}
    nbl = 48
    hist = {}
    for lim in limbs:
        cells = np.nonzero(owner == lim["k"])[0]
        lim["cells"] = cells
        mate0 = {1: 2, 2: 1, 3: 4, 4: 3}.get(lim["k"])
        Lm = np.mean([lim["L"]] + [x["L"] for x in limbs if x["k"] == mate0])   # distance from the joint J, pair mean -> mirrored lengths
        lim["tfrac"] = np.clip(1.0 - lim["sd"][cells] / Lm, 0, 1)
        bi = np.clip((lim["tfrac"] * nbl).astype(int), 0, nbl - 1)
        hist[lim["k"]] = np.bincount(bi, minlength=nbl).astype(float)
    for lim in limbs:
        cells, tfrac = lim["cells"], lim["tfrac"]
        mate = {1: 2, 2: 1, 3: 4, 4: 3}.get(lim["k"])
        Pl = _med3(hist[lim["k"]] + (hist[mate] if mate else 0))     # pooled L+R profile -> mirrored cuts
        spec = LIMB_CUTS[lim["kind"]]
        cuts = []
        for (nm, f) in spec[:-1]:
            a, b = max(0, int((f - 0.07) * nbl)), min(nbl - 1, int((f + 0.07) * nbl))
            if b > a:
                f = (a + int(np.argmin(Pl[a:b + 1])) + 0.5) / nbl
            cuts.append(f)
        if lim["kind"] == "head" and zchin is not None:     # head = crown -> chin measured on the mesh, not a fixed fraction
            band_ = np.abs(cpos[cells, 2] - zchin) < 0.012 * H     # tfrac is geodesic: take it where the cells really sit at chin height
            f_ = float(np.median(tfrac[band_])) if band_.sum() >= 5 else (float(hi[2]) - zchin) / lim["L"]
            cuts = [float(np.clip(f_, 0.5, 0.9))]
        if debug:
            print("cuts", lim["kind"], lim["sfx"], np.round(cuts, 3).tolist(), "Lm/H", round(lim["L"] / H, 3), "Pl", Pl.astype(int).tolist())
        parent = {"head": ids_tr[2], "arm": ids_tr[2], "leg": ids_tr[0]}[lim["kind"]]
        names = [nm for nm, _ in spec][::-1]
        edges_f = [1.0 + 1e-9] + cuts[::-1] + [-1e-9]
        prev = parent
        for j, nm in enumerate(names):
            sid = new_seg(nm + lim["sfx"], prev)
            prev = sid
            m = (tfrac < edges_f[j]) & (tfrac >= edges_f[j + 1])
            seg[cells[m]] = sid
        jl = []
        for c in cuts:
            mm = np.abs(tfrac - c) < 0.04
            jl.append(_r(cpos[cells[mm]].mean(0) * MM, 1).tolist() if mm.any() else None)
        joints[lim["kind"] + lim["sfx"]] = jl
    miss = np.nonzero(seg < 0)[0]
    if len(miss):
        have = np.nonzero(seg >= 0)[0]
        for c in miss.tolist():
            seg[c] = seg[have[int(np.argmin(((cpos[have] - cpos[c]) ** 2).sum(1)))]]
    vs = seg[vmap[T[tris]]]
    lab = np.where((vs[:, 0] == vs[:, 1]) | (vs[:, 0] == vs[:, 2]), vs[:, 0], np.where(vs[:, 1] == vs[:, 2], vs[:, 1], vs[:, 0]))
    Tl = T[tris]
    lab = smooth_tri_labels(Tl, lab, 3)
    lab = keep_largest(Tl, lab)
    lab = _mirror_limb_cuts(V, Tl, lab, info)
    return lab, info, dict(joints_mm=joints, tips_mm=_r(pts * MM, 1).tolist())


def _mirror_limb_cuts(V, Tl, lab, info):
    """Voxel-grid noise (~1 cell) makes L/R joint cuts differ by a few mm.  Re-cut every limb chain with PLANES perpendicular to its axis,
    at the L/R-averaged distance (from the chain's proximal end), so mirrored segments get equal lengths."""
    ids = {d["role"]: i for i, d in enumerate(info)}
    cen = V[Tl].mean(1)
    chains = {"arm": ["upper_arm", "forearm", "hand"], "leg": ["thigh", "shin", "foot"]}
    for kind, names in chains.items():
        side = {}
        for sfx in ("_L", "_R"):
            sid = [ids.get(n + sfx) for n in names]
            if None in sid:
                continue
            m = np.isin(lab, sid)
            if m.sum() < 30:
                continue
            c0 = cen[lab == sid[0]].mean(0)
            c2 = cen[lab == sid[2]].mean(0)
            ax = c2 - c0
            ax /= np.linalg.norm(ax) + 1e-12
            d = (cen - c0) @ ax
            d0 = np.percentile(d[m], 1)
            rel = []
            for a, b in ((sid[0], sid[1]), (sid[1], sid[2])):
                da, db = d[lab == a], d[lab == b]
                rel.append(0.5 * (np.percentile(da, 97) + np.percentile(db, 3)) - d0)
            side[sfx] = (sid, m, d, d0, rel)
        if len(side) == 2:
            mrel = np.mean([side[s][4] for s in side], axis=0)
            for sfx, (sid, m, d, d0, rel) in side.items():
                pos = d - d0
                lab[m & (pos < mrel[0])] = sid[0]
                lab[m & (pos >= mrel[0]) & (pos < mrel[1])] = sid[1]
                lab[m & (pos >= mrel[1])] = sid[2]
    return lab


# ------------------------------------------------------------------ per-segment numbers
def hull_perimeter(P2):
    """Perimeter of the 2D convex hull (monotone chain)."""
    P = np.unique(np.round(P2, 7), axis=0)
    if len(P) < 3:
        return 0.0
    P = P[np.lexsort((P[:, 1], P[:, 0]))]

    def half(pts):
        h = []
        for p in pts:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h
    hull = np.array(half(P)[:-1] + half(P[::-1])[:-1])
    return float(np.linalg.norm(hull - np.roll(hull, -1, axis=0), axis=1).sum())


def section_metrics(S, ctr, R, up=None):
    """Length along the principal axis + width / depth / circumference (hull) at proximal, mid, distal (mm).
    up = hint vector: the axis is flipped so that it points along it."""
    a = R[:, 0]
    if up is not None and float(np.dot(a, up)) < 0:
        a = -a
    z = (S - ctr) @ a
    L = float(z.max() - z.min())
    out = dict(length_mm=round(L * MM, 1))
    if L < 1e-9:
        return out
    for key, f in (("prox", 0.08), ("mid", 0.5), ("dist", 0.92)):
        zz = z.min() + f * L
        m = np.abs(z - zz) < max(0.035 * L, 1e-4)
        if m.sum() < 8:
            continue
        Q = S[m] - ctr
        Q = Q - np.outer(Q @ a, a)
        e1 = np.linalg.svd(Q - Q.mean(0), full_matrices=False)[2][0]
        e2 = np.cross(a, e1)
        P2 = np.stack([Q @ e1, Q @ e2], 1)
        out[key] = dict(width_mm=round(float(np.ptp(P2[:, 0])) * MM, 1), depth_mm=round(float(np.ptp(P2[:, 1])) * MM, 1),
                        circ_mm=round(hull_perimeter(P2) * MM, 1))
    return out
