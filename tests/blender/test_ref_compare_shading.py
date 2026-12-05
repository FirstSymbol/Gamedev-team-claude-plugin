"""Test for ref_compare.py shading/depth/3-4 view. Run: blender -b --factory-startup -P tests/blender/test_ref_compare_shading.py (exit 0 = pass).

(a) true mesh vs its own renders -> high shade_score, no concavity flags, depth error ~0
(b) visual hull (intersected extruded silhouettes) of the same mesh -> IoU high but shade_score clearly lower, verdict flags it
(c) vase with a closed mouth vs open-mouth reference -> concavity_missing flags the mouth
(d) arbitrary 3/4 view direction.
"""
import math
import os
import sys
import tempfile
import traceback

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
import ref_compare as rc  # noqa: E402

TMP = tempfile.mkdtemp(prefix="refcmp_shade_")
FAILS = []
AXES = {"front": "-Y", "side": "+X", "top": "+Z"}


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def write_png(path, mask, val):
    mask, val = np.pad(mask, 12), np.pad(np.nan_to_num(val), 12)  # transparent margin = background
    img = np.zeros(mask.shape + (4,), np.float32)
    img[..., :3] = val[..., None]
    img[..., 3] = mask
    rc.save_rgba(path, img)


def make_refs(objs, tag, sides=AXES, light=None):
    shaded, depth = {}, {}
    for v, s in sides.items():
        m, sh, d, _ = rc.shaded_render(objs, s, res=256, light=light)
        shaded[v] = os.path.join(TMP, f"{tag}_{v}_shaded.png")
        depth[v] = os.path.join(TMP, f"{tag}_{v}_depth.png")
        write_png(shaded[v], m, sh)
        dn = (d - np.nanmin(d)) / max(np.nanmax(d) - np.nanmin(d), 1e-9)
        write_png(depth[v], m, dn)
    return shaded, depth


def mesh_obj(name, verts, faces):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def lathe(name, profile, seg=48):
    """Surface of revolution from (r, z) points; r == 0 points become a single vertex (triangle fan)."""
    verts, ring = [], []
    for r, z in profile:
        if r < 1e-9:
            ring.append([len(verts)] * seg)
            verts.append((0.0, 0.0, z))
        else:
            ring.append(list(range(len(verts), len(verts) + seg)))
            verts += [(r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), z) for i in range(seg)]
    faces = []
    for a, b in zip(ring[:-1], ring[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            quad = [a[i], a[j], b[j], b[i]]
            faces.append(list(dict.fromkeys(quad)) if len(set(quad)) >= 3 else None)
    return mesh_obj(name, verts, [f for f in faces if f])


def visual_hull(src, n=72):
    """Voxel visual hull of `src` from its front/side/top silhouettes (what a silhouette-only match can reach)."""
    co = np.array([tuple(v.co) for v in src.data.vertices])
    lo, hi = co.min(0), co.max(0)
    masks = {v: rc.silhouette([src], s, res=256)[0] for v, s in AXES.items()}
    step = (hi - lo) / n
    c = [lo[a] + (np.arange(n) + 0.5) * step[a] for a in range(3)]

    def idx(arr, a, m):
        return np.minimum(((arr - lo[a]) / (hi[a] - lo[a]) * m).astype(int), m - 1)
    f, s, t = masks["front"], masks["side"], masks["top"]
    mf = f[np.ix_(idx(c[2], 2, f.shape[0]), idx(c[0], 0, f.shape[1]))].T[:, None, :]  # [x, z]
    ms = s[np.ix_(idx(c[2], 2, s.shape[0]), idx(c[1], 1, s.shape[1]))].T[None, :, :]  # [y, z]
    mt = t[np.ix_(idx(c[1], 1, t.shape[0]), idx(c[0], 0, t.shape[1]))].T[:, :, None]  # [x, y]
    fill = mf & ms & mt
    pad = np.pad(fill, 1)
    verts, faces = [], []
    for ax in range(3):
        u, v = [a for a in range(3) if a != ax]
        for sign in (-1, 1):
            nb = np.roll(pad, -sign, axis=ax)[1:-1, 1:-1, 1:-1]
            for p in np.argwhere(fill & ~nb):
                base = p.astype(float)
                base[ax] += 1 if sign > 0 else 0
                k = len(verts)
                for du, dv in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    q = base.copy()
                    q[u] += du
                    q[v] += dv
                    verts.append(tuple(lo + q * step))
                faces.append([k, k + 1, k + 2, k + 3])
    return mesh_obj("Hull", verts, faces)


def main():
    bpy.ops.mesh.primitive_monkey_add(size=2, location=(0, 0, 0))
    suz = bpy.context.active_object
    suz.name = "Suz"
    bpy.context.view_layer.update()
    shaded, depth = make_refs([suz], "suz")

    # (a) true mesh vs its own renders
    a = rc.run(objects=["Suz"], views=shaded, shaded=shaded, depth=depth, res=256, out_dir=os.path.join(TMP, "true"))
    print("true:", {v: (a["views"][v]["iou"], a["views"][v]["shade_score"], a["views"][v]["concavity_missing_pct"],
                        a["views"][v]["concavity_extra_pct"], a["views"][v]["depth_mae"]) for v in shaded})
    for v in shaded:
        r = a["views"][v]
        check(r["iou"] >= 0.98 and r["shade_score"] >= 0.9, f"true {v}: iou {r['iou']} shade {r['shade_score']}")
        check(r["concavity_missing_pct"] < 0.5 and r["concavity_extra_pct"] < 0.5,
              f"true {v}: no concavity flags ({r['concavity_missing_pct']}/{r['concavity_extra_pct']})")
        check(r["depth_mae"] < 0.02 and r["depth_unit"] == "relative", f"true {v}: depth mae {r['depth_mae']}")
        check(os.path.exists(r["shade_overlay"]) and os.path.exists(r["depth_overlay"]), f"true {v}: overlays written")
    check(a["mean_shade_score"] >= 0.9 and a["verdict"].startswith("ok"), f"true verdict: {a['verdict']}")
    check(a["shade_flags"] == [], "true: no shade flags")

    # (b) visual hull: silhouettes match, form does not
    hull = visual_hull(suz)
    bpy.context.view_layer.update()
    b = rc.run(objects=["Hull"], views=shaded, shaded=shaded, depth=depth, res=256, out_dir=os.path.join(TMP, "hull"))
    print("hull:", {v: (b["views"][v]["iou"], b["views"][v]["shade_score"], b["views"][v]["concavity_missing_pct"],
                        b["views"][v]["concavity_extra_pct"], b["views"][v]["depth_mae"]) for v in shaded})
    print("verdict:", b["verdict"])
    check(all(b["views"][v]["iou"] >= 0.9 for v in shaded), "hull iou >= 0.9: " + str({v: b["views"][v]["iou"] for v in shaded}))
    check(b["mean_shade_score"] <= a["mean_shade_score"] - 0.3 and b["mean_shade_score"] < 0.6,
          f"hull shade clearly lower: {b['mean_shade_score']} vs {a['mean_shade_score']}")
    check(b["verdict"].startswith("silhouette matches, form does not") and len(b["shade_flags"]) >= 1,
          f"hull verdict flags it: {b['verdict']}")
    check("front" in b["shade_flags"], "hull front flagged: " + str(b["shade_flags"]))
    check(bool(b["views"]["front"]["shade_regions"]), "hull front lists shade regions")

    # (c) vase: closed mouth vs open-mouth reference
    outer = [(0.0, 0.0), (0.6, 0.0), (0.65, 0.3), (0.8, 0.9), (0.55, 1.7), (0.4, 2.0)]
    vase_open = lathe("VaseOpen", outer + [(0.32, 2.0), (0.32, 0.3), (0.0, 0.3)])
    vase_closed = lathe("VaseClosed", outer + [(0.0, 2.0)])
    bpy.context.view_layer.update()
    vs, _ = make_refs([vase_open], "vase", sides={"front": "-Y", "top": "+Z"})
    c = rc.run(objects=["VaseClosed"], views=vs, shaded=vs, res=256, out_dir=os.path.join(TMP, "vase"))
    top, fr = c["views"]["top"], c["views"]["front"]
    print("vase closed:", {v: (c["views"][v]["iou"], c["views"][v]["shade_score"], c["views"][v]["concavity_missing_pct"]) for v in vs})
    check(top["iou"] >= 0.99 and fr["iou"] >= 0.99, f"vase silhouettes identical: top {top['iou']} front {fr['iou']}")
    check(top["concavity_missing_pct"] >= 3, f"vase top concavity_missing {top['concavity_missing_pct']}")
    reg = top["shade_regions"][0] if top["shade_regions"] else {}
    check(bool(reg) and reg["kind"] == "concavity_missing" and reg["where"] == "centre" and 0.2 <= reg["bbox"][0] and reg["bbox"][1] <= 0.8,
          f"vase worst region = missing mouth in the centre: {reg}")
    check("top" in c["shade_flags"], f"vase verdict flags top: {c['verdict']}")
    d = rc.run(objects=["VaseOpen"], views=vs, shaded=vs, res=256, out_dir=os.path.join(TMP, "vase_ok"))
    check(all(d["views"][v]["concavity_missing_pct"] < 0.5 and d["views"][v]["shade_score"] >= 0.9 for v in vs),
          "open vase vs own refs: clean " + str({v: (d["views"][v]["shade_score"], d["views"][v]["concavity_missing_pct"]) for v in vs}))

    # (d) arbitrary 3/4 look direction (+ axes string with commas inside the vector)
    tq = [-0.75, 1.0, -0.7]
    ax = rc.parse_axes("front=-Y,threequarter=-0.75,1.0,-0.7,top=+Z")
    check(isinstance(ax["threequarter"], np.ndarray) and ax["front"] == (-1, 1) and ax["top"] == (1, 2), "axes parser keeps vectors")
    qs, _ = make_refs([suz], "tq", sides={"threequarter": tq})
    e = rc.run(objects=["Suz"], views=qs, shaded=qs, res=256, axes="threequarter=-0.75,1.0,-0.7", mode="scale",
               scale_m_per_px=0.01, out_dir=os.path.join(TMP, "tq"))["views"]["threequarter"]
    check(e["mode"] == "shape" and e["iou"] >= 0.98 and e["shade_score"] >= 0.9, f"3/4 view: {e['mode']} iou {e['iou']} shade {e['shade_score']}")
    eh = rc.run(objects=["Hull"], views=qs, shaded=qs, res=256, axes="threequarter=-0.75,1.0,-0.7", out_dir=os.path.join(TMP, "tq_hull"))
    check(eh["views"]["threequarter"]["shade_score"] < e["shade_score"] - 0.3, "3/4 view: hull scores lower: " + str(eh["views"]["threequarter"]["shade_score"]))

    # sheet has the extra rows (silhouette + shading + depth)
    img = rc.load_rgba(a["sheet"])
    check(img.shape[0] > 300, f"sheet written with several rows: {img.shape}")
    print("out dir:", TMP)
    return not FAILS


try:
    good = main()
except Exception:
    traceback.print_exc()
    good = False
print("RESULT:", "OK" if good else "FAILED")
sys.exit(0 if good else 1)
