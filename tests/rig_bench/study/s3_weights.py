"""blender -b --factory-startup --disable-autoexec <blend> --python s3_weights.py -- <spec>   (skin weight study, rest pose, numbers only)"""
import bpy, sys, os, re, math
import numpy as np
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import study_lib as SL
spec = sys.argv[sys.argv.index("--") + 1]
S = SL.SPECS[spec]
rig = bpy.data.objects[S["rig"]]
body = bpy.data.objects[S["body"]]
B = rig.data.bones
me = body.data
nv = len(me.vertices)
gname = {g.index: g.name for g in body.vertex_groups}
for m_ in body.modifiers:
    m_.show_viewport = (m_.type == 'ARMATURE' and m_.object == rig)  # evaluated coords = basis + shape keys (MPFB macro targets) + rest-pose armature
for c_ in bpy.data.collections:
    c_.hide_viewport = False
body.hide_viewport = False
bpy.context.view_layer.update()
_ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get()); _me = _ev.to_mesh()
co = np.empty(len(_me.vertices) * 3); _me.vertices.foreach_get("co", co); co = co.reshape(-1, 3); _ev.to_mesh_clear()
assert len(co) == nv
mw = np.array(rig.matrix_world.inverted() @ body.matrix_world); co = co @ mw[:3, :3].T + mw[:3, 3]  # armature space
sel = np.ones(nv, bool)
if spec != "rain" and "body" in body.vertex_groups:
    gi = body.vertex_groups["body"].index
    sel = np.array([any(g.group == gi and g.weight > 0.5 for g in v.groups) for v in me.vertices])
W = [dict() for _ in range(nv)]
for v in me.vertices:
    for g in v.groups:
        n = gname[g.group]
        if n in B and B[n].use_deform and g.weight > 1e-4:
            W[v.index][n] = g.weight
H = co[sel][:, 2].max() - co[sel][:, 2].min()
sc = H / 1.75
print("=== WEIGHTS", spec, "height %.2f m, body verts %d, deform bones %d, deform groups on mesh %d" % (H, sel.sum(), sum(b.use_deform for b in B), sum(1 for n in gname.values() if n in B and B[n].use_deform)))
# influence histogram
cnt = np.array([sum(1 for w in W[i].values() if w > 0.01) for i in range(nv)])
hist = {k: int(((cnt == k) & sel).sum()) for k in range(0, 9)}
hist[">=9"] = int(((cnt >= 9) & sel).sum())
tot = np.array([sum(W[i].values()) for i in range(nv)])
print("influences/vertex (w>0.01) histogram:", hist, "| mean %.2f | weight-sum mean %.3f min %.3f" % (cnt[sel].mean(), tot[sel].mean(), tot[sel].min()))
for m in body.modifiers:
    if m.type == 'ARMATURE':
        print("body ARMATURE modifier: preserve_volume=%s use_vertex_groups=%s" % (m.use_deform_preserve_volume, m.use_vertex_groups))
for o in bpy.data.objects:
    for m in o.modifiers:
        if m.type == 'CORRECTIVE_SMOOTH':
            print("CORRECTIVE_SMOOTH on %s: factor=%.2f iterations=%d smooth_type=%s rest_source=%s only_smooth=%s pin_boundary=%s scale=%.2f vgroup=%r" % (o.name, m.factor, m.iterations, m.smooth_type, m.rest_source, m.use_only_smooth, m.use_pin_boundary, m.scale, m.vertex_group))
sk = me.shape_keys
if sk:
    names = [k.name for k in sk.key_blocks]
    print("body shape keys %d: %s" % (len(names), names[:40]))
    if sk.animation_data:
        ds = sk.animation_data.drivers
        print("shape-key drivers: %d" % len(ds))
        for d in list(ds)[:10]:
            print("   DRV", d.data_path, d.driver.type, d.driver.expression[:60], [(v.name, v.type, (v.targets[0].data_path or v.targets[0].transform_type)[:60] if v.targets else "") for v in d.driver.variables][:2])
helpers = [b.name for b in B if b.use_deform and re.search(S["helpers"], b.name)]
print("helper/corrective deform bones (%d): %s" % (len(helpers), helpers))
hs = {}
for h in helpers:
    ws = [W[i].get(h, 0) for i in range(nv) if sel[i]]
    hs[h] = (sum(1 for w in ws if w > 0.01), max(ws) if ws else 0)
print("helper bone vertex counts (w>0.01) / max weight:", {k: v for k, v in hs.items() if v[0] > 0 and (".L" in k or not k.endswith(".R"))})
print("bbone_segments (DEF limb bones):", {b.name: b.bbone_segments for b in B if b.use_deform and b.bbone_segments > 1 and re.search(r"(?i)upper|fore|thigh|shin|arm", b.name) and not b.name.endswith(".R")})

def region(name, r):
    a = np.array(B[r["a"]].head_local); bb = np.array(B[r["b"]].tail_local); J = np.array(B[r["jb"]].head_local)
    d = bb - a; d /= np.linalg.norm(d)
    rel = co - J
    s = rel @ d
    rad = np.linalg.norm(rel - np.outer(s, d), axis=1)
    R = r["R"] * sc
    m = sel & (rad < R) & (np.abs(s) < 0.16 * sc)
    prox = np.array([sum(w for n, w in W[i].items() if re.search(r["prox"], n)) for i in range(nv)])
    dist = np.array([sum(w for n, w in W[i].items() if re.search(r["dist"], n)) for i in range(nv)])
    helper = np.array([sum(w for n, w in W[i].items() if re.search(S["helpers"], n)) for i in range(nv)])
    f = dist / np.maximum(prox + dist, 1e-6)
    ok = m & ((prox + dist) > 0.5)
    step = 0.008 * sc
    centers = np.arange(-0.16 * sc, 0.16 * sc + 1e-9, step)
    med = []
    for c in centers:
        k = ok & (np.abs(s - c) < step * 0.75)
        med.append(np.median(f[k]) if k.sum() >= 3 else np.nan)
    med = np.array(med)
    def cross(level):
        for i in range(len(med) - 1):
            if not (np.isnan(med[i]) or np.isnan(med[i + 1])) and (med[i] - level) * (med[i + 1] - level) <= 0 and med[i] != med[i + 1]:
                return centers[i] + (level - med[i]) * (centers[i + 1] - centers[i]) / (med[i + 1] - med[i])
        return None
    s10, s50, s90 = cross(0.1), cross(0.5), cross(0.9)
    # mean axial edge length in the zone
    e = np.empty(len(me.edges) * 2, dtype=np.int64); me.edges.foreach_get("vertices", e); e = e.reshape(-1, 2)
    em = m[e[:, 0]] & m[e[:, 1]]
    ev = co[e[em][:, 0]] - co[e[em][:, 1]]
    el = np.linalg.norm(ev, axis=1)
    axial = np.abs(ev @ d) / np.maximum(el, 1e-9) > 0.6
    mean_el = el[axial].mean() if axial.any() else float("nan")
    width = (s90 - s10) / sc * 100 if (s10 is not None and s90 is not None) else float("nan")
    fm = lambda x: "n/a" if x is None else "%.1f" % (x / sc * 100)
    print("REGION %-9s verts %4d | s10=%s s50=%s s90=%s cm (joint=0, +distal; @1.75m) | 10-90%% band width %.1f cm = %.1f axial edge loops (mean axial edge %.2f cm) | helper share in zone %.2f | inf mean %.2f" % (
        name, m.sum(), fm(s10), fm(s50), fm(s90), width, width / (mean_el / sc * 100) if mean_el == mean_el and width == width else float("nan"), mean_el / sc * 100, helper[m].mean(), cnt[m].mean()))
    # dominant bones in +-3cm zone
    z = m & (np.abs(s) < 0.03 * sc)
    acc = {}
    for i in np.nonzero(z)[0]:
        for n, w in W[i].items():
            acc[n] = acc.get(n, 0) + w
    top = sorted(acc.items(), key=lambda kv: -kv[1])[:6]
    tt = sum(acc.values()) or 1
    print("          mean share within +-3 cm of joint:", ", ".join("%s %.0f%%" % (n, 100 * v / tt) for n, v in top))
for name, r in S["regions"].items():
    try:
        region(name, r)
    except Exception as ex:
        print("REGION", name, "failed", ex)
# twist distribution
for name, (rx, b0, b1) in S["twist"].items():
    a = np.array(B[b0].head_local); bb = np.array(B[b1].tail_local); d = bb - a; Ln = np.linalg.norm(d); d /= Ln
    rel = co - a; t = (rel @ d) / Ln; rad = np.linalg.norm(rel - np.outer(rel @ d, d), axis=1)
    m = sel & (rad < 0.07 * sc) & (t > -0.05) & (t < 1.05)
    bones = [n for n in B.keys() if re.search(rx, n)]
    rows = []
    for t0 in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
        k = m & (np.abs(t - t0) < 0.1)
        if k.sum() < 3:
            continue
        rows.append("t=%.1f " % t0 + "/".join("%.2f" % np.mean([W[i].get(n, 0) for i in np.nonzero(k)[0]]) for n in bones))
    print("TWIST %-9s bones=%s bbone_segments=%s | weights by t along limb (%s): %s" % (name, bones, [B[n].bbone_segments for n in bones], "/".join(bones), " ; ".join(rows)))
# hand: thenar / web / knuckles
fr = SL.palm_frame(rig, S)
def seg_mask(p, q, rad):
    p = np.array(p); q = np.array(q); d = q - p; L2 = d @ d
    t = np.clip(((co - p) @ d) / L2, 0, 1)
    dist = np.linalg.norm(co - (p + np.outer(t, d)), axis=1)
    return sel & (dist < rad * sc)
def report(tag, m, extra=""):
    acc = {}
    for i in np.nonzero(m)[0]:
        for n, w in W[i].items():
            acc[n] = acc.get(n, 0) + w
    tt = sum(acc.values()) or 1
    top = sorted(acc.items(), key=lambda kv: -kv[1])[:7]
    print("HAND %-8s verts %3d inf mean %.2f %s: %s" % (tag, m.sum(), cnt[m].mean() if m.any() else 0, extra, ", ".join("%s %.0f%%" % (n, 100 * v / tt) for n, v in top)))
t1, t2 = B[S["thumb_def"][0]], B[S["thumb_def"][1]]
pl = np.array([[(Vector(c) - fr[0]).dot(fr[3]) for c in co[i:i + 1]][0] for i in range(0)]) if False else None
zpal = (co - np.array(fr[0])) @ np.array(fr[3])
report("thenar", seg_mask(t1.head_local, t1.tail_local, 0.018) & (zpal > 0.0), "(<=1.8cm of thumb metacarpal, palmar side)")
report("thumbMC", seg_mask(t1.head_local, t1.tail_local, 0.018), "(all sides)")
report("web", seg_mask(t2.head_local, B[S["mcp"]["index"]].head_local, 0.025), "(<=2.5cm of thumb-MCP -> index-MCP line)")
report("idxknuck", seg_mask(B[S["mcp"]["index"]].head_local, B[S["mcp"]["middle"]].head_local, 0.025), "(<=2.5cm of index-middle MCP line)")
report("wristpalm", seg_mask(B[S["wrist"]].head_local, B[S["mcp"]["middle"]].head_local, 0.03), "(<=3cm of wrist -> middle MCP)")
# jaw (Rain: separate head mesh)
jb = B.get(S["jaw"])
jo = bpy.data.objects.get("GEO-rain-head") if spec == "rain" else body
if jb and jo:
    me2 = jo.data
    nv2 = len(me2.vertices)
    g2 = {g.index: g.name for g in jo.vertex_groups}
    co2 = np.empty(nv2 * 3); me2.vertices.foreach_get("co", co2); co2 = co2.reshape(-1, 3)
    p = np.array(jb.head_local); q = np.array(jb.tail_local); d = q - p
    t = np.clip(((co2 - p) @ d) / (d @ d), 0, 1)
    dd = np.linalg.norm(co2 - (p + np.outer(t, d)), axis=1)
    k = dd < 0.05 * sc
    acc = {}; ninf = []
    for i in np.nonzero(k)[0]:
        ws = {g2[g.group]: g.weight for g in me2.vertices[i].groups if g2[g.group] in B and B[g2[g.group]].use_deform and g.weight > 1e-4}
        ninf.append(sum(1 for w in ws.values() if w > 0.01))
        for n, w in ws.items():
            acc[n] = acc.get(n, 0) + w
    tt = sum(acc.values()) or 1
    print("JAW zone on %s verts %d inf mean %.2f: %s" % (jo.name, k.sum(), np.mean(ninf) if ninf else 0, ", ".join("%s %.0f%%" % (n, 100 * v / tt) for n, v in sorted(acc.items(), key=lambda kv: -kv[1])[:6])))
