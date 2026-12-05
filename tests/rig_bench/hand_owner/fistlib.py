import bpy, math
from collections import defaultdict
from mathutils import Vector

SIDES = ("L", "R")
FING = ("index", "middle", "ring", "pinky")
ORDER = ("thumb",) + FING
S_WEB = 0.012     # metres distal of the MCP over which neighbour weights fade out


def finfo(arm, s):
    out = {}
    for f in FING:
        ns = [f"DEF-f_{f}.0{i}.{s}" for i in (1, 2, 3)]
        out[f] = dict(segs=[(arm.bones[n].head_local.copy(), arm.bones[n].tail_local.copy()) for n in ns], groups=ns)
    ns = [f"DEF-thumb.0{i}.{s}" for i in (1, 2, 3)]
    out["thumb"] = dict(segs=[(arm.bones[n].head_local.copy(), arm.bones[n].tail_local.copy()) for n in ns[1:]], groups=ns)
    for v in out.values():
        v["mcp"] = v["segs"][0][0]
        v["axis"] = (v["segs"][-1][1] - v["mcp"]).normalized()
    return out


def segdist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (p - (a + ab * t)).length


def owners(arm, coords, rad=0.02):
    infos = {s: finfo(arm, s) for s in SIDES}
    res = {}
    for i, p in enumerate(coords):
        best = None
        for s in SIDES:
            if abs(p.x - infos[s]["middle"]["mcp"].x) > 0.15:
                continue
            for f, inf in infos[s].items():
                d = min(segdist(p, a, b) for a, b in inf["segs"])
                if best is None or d < best[0]:
                    best = (d, s, f)
        if best and best[0] < rad:
            _, s, f = best
            sax = (p - infos[s][f]["mcp"]).dot(infos[s][f]["axis"])
            if sax >= 0:
                res[i] = (s, f, sax)
    return res


def measure(arm, me, own, tag):
    gi = {vg.name: vg.index for vg in me.vertex_groups}
    infos = {s: finfo(arm, s) for s in SIDES}
    gs = {(s, f): {gi[n] for n in infos[s][f]["groups"] if n in gi} for s in SIDES for f in ORDER}
    cnt = defaultdict(int); far = defaultdict(int); mass = defaultdict(float)
    for i, (s, f, sax) in own.items():
        w = {g.group: g.weight for g in me.data.vertices[i].groups}
        for f2 in ORDER:
            if f2 == f:
                continue
            x = sum(w.get(g, 0.0) for g in gs[(s, f2)])
            if x > 0.01:
                cnt[(s, f, f2)] += 1; mass[(s, f, f2)] += x
                if sax >= S_WEB:
                    far[(s, f, f2)] += 1
    nown = defaultdict(int)
    for (s, f, _) in own.values():
        nown[(s, f)] += 1
    print("@@W", tag, "owned verts", dict((f"{k[0]}.{k[1]}", v) for k, v in nown.items()))
    adj = set(zip(ORDER, ORDER[1:])) | set(zip(ORDER[1:], ORDER))
    tot = 0
    for k in sorted(cnt):
        if (k[1], k[2]) in adj:
            print("@@W", tag, f"{k[0]} {k[1]} verts carrying {k[2]} weight>0.01: {cnt[k]} (distal of web {far[k]}), mean w {mass[k]/cnt[k]:.3f}")
        tot += cnt[k]
    print("@@W", tag, "total foreign-finger-weight verts (all pairs, both hands):", tot, "| distal:", sum(far.values()))
    return dict(cnt={f"{k[0]}.{k[1]}>{k[2]}": v for k, v in cnt.items()}, far={f"{k[0]}.{k[1]}>{k[2]}": v for k, v in far.items()})


def hist(me, tag):
    h = defaultdict(int); bad = 0
    for v in me.data.vertices:
        ws = [g.weight for g in v.groups if g.weight > 1e-4]
        h[len(ws)] += 1
        if ws and abs(sum(ws) - 1) > 1e-3:
            bad += 1
    print("@@W", tag, "influence histogram", dict(sorted(h.items())), "unnormalised verts", bad)


def fix(arm, me, own):
    infos = {s: finfo(arm, s) for s in SIDES}
    gi = {vg.name: vg.index for vg in me.vertex_groups}
    vgs = me.vertex_groups
    changed = 0
    for i, (s, f, sax) in own.items():
        v = me.data.vertices[i]
        w = {g.group: g.weight for g in v.groups}
        t = min(1.0, max(0.0, sax / S_WEB))
        removed = 0.0
        for f2 in ORDER:
            if f2 == f:
                continue
            for n in infos[s][f2]["groups"]:
                g = gi.get(n)
                if g in w and w[g] > 0:
                    d = w[g] * t
                    w[g] -= d; removed += d
        if removed <= 1e-6:
            continue
        # give the removed mass to the nearest own-finger bone
        p = v.co
        best = min(range(len(infos[s][f]["groups"])), key=lambda k: segdist(p, *(arm.bones[infos[s][f]["groups"][k]].head_local, arm.bones[infos[s][f]["groups"][k]].tail_local)))
        g = gi[infos[s][f]["groups"][best]]
        w[g] = w.get(g, 0.0) + removed
        for gg in [g_.group for g_ in v.groups]:
            vgs[gg].remove([i])
        for gg, ww in w.items():
            if ww > 1e-4:
                vgs[gg].add([i], ww, 'REPLACE')
        changed += 1
    # limit to 4 influences + normalise everywhere
    lim = 0
    for v in me.data.vertices:
        ws = [(g.group, g.weight) for g in v.groups if g.weight > 1e-4]
        tot = sum(x for _, x in ws)
        if len(ws) > 4 or (ws and abs(tot - 1) > 1e-3):
            ws.sort(key=lambda a: -a[1]); ws = ws[:4]; tot = sum(x for _, x in ws)
            for g in [g_.group for g_ in v.groups]:
                vgs[g].remove([v.index])
            for g, x in ws:
                vgs[g].add([v.index], x / tot, 'REPLACE')
            lim += 1
    print("@@W fix: verts reweighted", changed, "| verts limited/normalised", lim)
