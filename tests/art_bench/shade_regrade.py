"""Supplementary FORM metric for finished bench runs: ref_compare.py shading score (front/side/top/3-4)
of each candidate against the case's shaded input views. Silhouette IoU alone rewards visual hulls;
this catches missing openings, sockets and inner form.
Usage: blender -b --factory-startup --python shade_regrade.py -- <results dir> [<results dir> ...]
Writes <results dir>/shade.json {"<case>-<run>": {"mean_shade_score", "views", "verdict"}}.
"""
import glob
import json
import os
import sys
import tempfile

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
sys.path.insert(0, SCRIPTS)
import ref_compare  # noqa: E402

AXES = {"front": "-Y", "side": "+X", "top": "+Z", "threequarter": "-0.75,1.0,-0.7"}


def score(blend, case):
    """Raw ref_compare shade scores per view of the meshes in `blend` vs the case's shaded inputs."""
    inp = os.path.join(HERE, "out", "inputs", case)
    shaded = {v: os.path.join(inp, f"{v}_shaded.png") for v in AXES
              if os.path.exists(os.path.join(inp, f"{v}_shaded.png"))}
    if not shaded:
        return None, None
    bpy.ops.wm.open_mainfile(filepath=blend)
    objs = [o.name for o in bpy.context.scene.objects if o.type == "MESH"]
    named = [n for n in objs if n == "Candidate"]
    r = ref_compare.run(objects=named or objs, shaded=shaded, axes={k: AXES[k] for k in shaded},
                        out_dir=tempfile.mkdtemp(prefix="shade-"), mode="shape")
    return {k: v.get("shade_score") for k, v in r.get("views", {}).items()}, r.get("verdict")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    calib = {}  # the hidden reference scored the same way: renderer/light mismatch baseline per view
    for rd in map(os.path.abspath, argv):
        out = {}
        for cand in sorted(glob.glob(os.path.join(rd, "*.candidate.blend"))):
            base = os.path.basename(cand)[: -len(".candidate.blend")]
            case = base.rsplit("-", 1)[0]
            try:
                if case not in calib:
                    calib[case] = score(os.path.join(HERE, "out", "refs", case + ".blend"), case)[0]
                views, verdict = score(cand, case)
            except Exception as e:  # keep going; record the failure
                out[base] = {"error": repr(e)}
                print("shade", base, "ERROR", e)
                continue
            if not views or not calib.get(case):
                continue
            rel = {k: round(min(1.0, max(0.0, views[k]) / max(calib[case][k], 1e-3)), 3) for k in views}
            out[base] = {"form_score": round(sum(rel.values()) / len(rel), 4), "views_rel": rel,
                         "views_raw": views, "ref_raw": calib[case], "verdict": verdict}
            print("shade", base, out[base]["form_score"], rel)
        with open(os.path.join(rd, "shade.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1)


main()
