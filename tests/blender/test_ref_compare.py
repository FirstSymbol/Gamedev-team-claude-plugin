"""Test for ref_compare.py. Run: blender -b --factory-startup -P tests/blender/test_ref_compare.py (exit 0 = pass)."""
import os
import sys
import tempfile
import traceback

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
import ref_compare as rc  # noqa: E402

TMP = tempfile.mkdtemp(prefix="refcmp_")
FAILS = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def cube(name, loc, scale):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = scale
    return ob


def write_ref(path, mask, style):
    mask = np.pad(mask, 12)  # real concept images have a margin; the border pixels define the background
    h, w = mask.shape
    img = np.ones((h, w, 4), np.float32)
    if style == "bw":
        img[mask] = (0, 0, 0, 1)
    elif style == "grey":  # shaded fg on flat grey bg
        img[...] = (0.5, 0.5, 0.5, 1)
        g = 0.65 + 0.3 * np.linspace(0, 1, w)[None, :]
        img[mask, :3] = np.repeat(g, h, axis=0)[mask][:, None]
    elif style == "alpha":
        img[...] = (0, 0, 0, 0)
        img[mask] = (0.7, 0.7, 0.7, 1)
    rc.save_rgba(path, img)


def make_refs(objs, style, tag, views=("front", "side", "top")):
    axes = {"front": "-Y", "side": "+X", "top": "+Z"}
    paths, info = {}, {}
    for v in views:
        m, inf = rc.silhouette(objs, axes[v], res=256)
        p = os.path.join(TMP, f"{tag}_{v}.png")
        write_ref(p, m, style)
        paths[v], info[v] = p, inf
    return paths, info


def main():
    body = cube("Body", (0, 0, 1), (1, 1, 2))
    horn = cube("Horn", (-0.3, 0, 2.3), (0.4, 0.4, 0.6))
    both = [body, horn]
    refs, info = make_refs(both, "bw", "bw")

    r = rc.run(objects=["Body", "Horn"], views=refs, out_dir=os.path.join(TMP, "same"))
    for v in refs:
        check(r["views"][v]["iou"] >= 0.99, f"identical {v}: iou {r['views'][v]['iou']}")
    check(all(os.path.exists(os.path.join(TMP, "same", f"{v}_overlay.png")) for v in refs), "overlays written")
    check(os.path.exists(r["sheet"]) and os.path.exists(r["json"]), "sheet + json written")

    # black-on-white, shaded-on-grey, transparent all threshold to the same silhouette
    for style in ("grey", "alpha"):
        sp, _ = make_refs(both, style, style)
        rs = rc.run(objects=["Body", "Horn"], views=sp, out_dir=os.path.join(TMP, style))
        check(all(rs["views"][v]["iou"] >= 0.99 for v in sp), f"{style} bg thresholds: " +
              str({v: rs["views"][v]["iou"] for v in sp}))

    # scale x2: shape mode is scale-invariant, scale mode is not
    for ob in both:
        ob.location *= 2
        ob.scale *= 2
    bpy.context.view_layer.update()
    r2 = rc.run(objects=["Body", "Horn"], views=refs, out_dir=os.path.join(TMP, "x2shape"), mode="shape")
    check(all(r2["views"][v]["iou"] >= 0.97 for v in refs), "x2 shape mode iou " + str({v: r2["views"][v]["iou"] for v in refs}))
    p = info["front"]["m_per_px"]
    r3 = rc.run(objects=["Body", "Horn"], views={"front": refs["front"]}, out_dir=os.path.join(TMP, "x2scale"),
                mode="scale", scale_m_per_px=p)
    check(r3["views"]["front"]["iou"] < 0.6, f"x2 scale mode iou low: {r3['views']['front']['iou']}")
    check(r3["views"]["front"]["size_error_pct"]["z"] > 80, "x2 scale mode size error ~100%: " + str(r3["views"]["front"]["size_error_pct"]))
    for ob in both:
        ob.scale /= 2
        ob.location /= 2
    bpy.context.view_layer.update()

    r4 = rc.run(objects=["Body", "Horn"], views={"front": refs["front"]}, out_dir=os.path.join(TMP, "scale1"),
                mode="scale", scale_m_per_px=p)
    check(r4["views"]["front"]["iou"] >= 0.97, f"scale mode identical iou {r4['views']['front']['iou']}")
    r4b = rc.run(objects=["Body", "Horn"], views={"front": refs["front"]}, out_dir=os.path.join(TMP, "scaled"),
                 dims="1,1,2.6")
    check(r4b["mode"] == "scale" and r4b["views"]["front"]["iou"] >= 0.97, f"dims mode iou {r4b['views']['front']['iou']}")

    # missing part: model = Body only, reference has the horn (upper-left in the front view)
    r5 = rc.run(objects=["Body"], views={"front": refs["front"]}, out_dir=os.path.join(TMP, "missing"),
                mode="scale", scale_m_per_px=p)
    f = r5["views"]["front"]
    check(f["missing_pct"] > 5 and f["extra_pct"] < 1, f"missing {f['missing_pct']} extra {f['extra_pct']}")
    reg = f["worst_regions"][0] if f["worst_regions"] else {}
    ok = bool(reg) and reg["kind"] == "missing" and reg["bbox"][1] <= 0.55 and reg["bbox"][2] >= 0.7 and "upper-left" in reg["where"]
    check(ok, f"worst region is missing upper-left: {reg}")
    r6 = rc.run(objects=["Body"], views={"front": refs["front"]}, out_dir=os.path.join(TMP, "missing_shape"))
    check(r6["views"]["front"]["iou"] < 0.97, f"shape mode sees the missing part: iou {r6['views']['front']['iou']}")

    print("out dir:", TMP)
    return not FAILS


try:
    good = main()
except Exception:
    traceback.print_exc()
    good = False
print("RESULT:", "OK" if good else "FAILED")
sys.exit(0 if good else 1)
