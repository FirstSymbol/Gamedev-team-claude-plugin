"""Run clip_check.py and the old way (loop_check.py) on clean clips and on clips with one seeded fault.

Runs in Blender. For every prepared asset it opens the prepared rig, writes each clip as an action, calls the tool through its
public run(), seeds the faults of faults.py on copies and calls it again. Writes results_<asset>.json; grade_clips.py reads them.
Action names carry the clip name and a number, never the fault.
Usage:
  blender -b --factory-startup --python-exit-code 1 -P run_cases.py -- --tracks DIR --out DIR [--only qhuman proc]
      [--per-fault 2] [--levels visible mild] [--clean-only] [--baseline-only]
"""
import argparse
import hashlib
import json
import os
import sys
import time
import traceback

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "studio", "skills", "blender-mcp", "scripts"))
sys.path[:0] = [HERE, SCRIPTS]
import caserig  # noqa: E402
import faults  # noqa: E402
import proc_biped  # noqa: E402


def contacts_of(track, spec):
    c = spec.get("contacts") or {}
    if c == "both":
        c = {f: [[0, track.T - 1]] for f in ["L", "R"] + (["front_L", "front_R"] if track.has("front_foot.L") else [])}
    return c


def load(asset, spec, folder):
    """(rig, {clip: (track, contacts, kind)})."""
    if asset == "proc":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        rig, _ = proc_biped.build()
        return rig, {n: (t, c, "loop" if t.loop else "shot") for n, (t, c) in proc_biped.clips().items()}
    if not os.path.isfile(os.path.join(folder, asset + ".blend")):
        return None, None
    rig = caserig.open_rig(asset, folder)
    out = {}
    for n in caserig.clips(asset, folder):
        t = caserig.load_track(asset, n, folder)
        out[n] = (t, contacts_of(t, spec["clips"].get(n, {})), t.meta["kind"]["kind"])
    return rig, out


def brief(r):
    """The part of the tool's answer that the grader needs: {check: [status, [[frame, bone, value, status], ...]]}, worst place first.
    Frames become indices of the track (its first key sits on frame 1)."""
    c, out = r["clips"][0], {}
    for x in c["checks"]:
        st = lambda v: "PASS" if v < x.get("warn", 0) else "WARN" if x.get("fail") is None or v < x["fail"] else "FAIL"  # noqa: E731, B023
        places = [[x.get("frame"), x.get("bone"), x.get("value"), x["status"]]] + [[f, b, v, st(v)] for f, b, v in x.get("also") or []]
        out[x["id"]] = [x["status"], [[None if f is None else f - 1, b, v, s] for f, b, v, s in places]]
    return dict(verdict=c["verdict"], kind=c["kind"], checks=out, info=c["info"])


def call(fn, **kw):
    t0 = time.time()
    try:
        r = fn(**kw)
    except Exception as e:  # a crash is a result: the grader counts it as a miss and a false alarm
        traceback.print_exc()
        r = dict(error=f"{type(e).__name__}: {e}")
    return r, round(1000 * (time.time() - t0))


def one(rig, track, clip, number, args):
    """Write the track as an action, measure it, remove it."""
    act = caserig.write_action(rig, track, f"{clip}_c{number:03d}")
    sc = bpy.context.scene
    sc.render.fps, sc.render.fps_base = int(round(track.fps)), int(round(track.fps)) / track.fps
    out = {}
    if not args.baseline_only:
        import clip_check
        r, ms = call(clip_check.run, rig=rig.name, action=act.name, full=True)
        out.update(tool=r if "error" in r else brief(r), ms=ms)
    import loop_check
    b, ms = call(loop_check.run, object=rig.name, action=act.name)
    out.update(base=dict(error=b["error"]) if "error" in b else dict(loops=b["loops"], pops=len(b["pops"]), hitches=len(b["hitches"])), base_ms=ms)
    bpy.data.actions.remove(act)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--tracks", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--only", nargs="*")
    p.add_argument("--per-fault", type=int, default=2)
    p.add_argument("--levels", nargs="+", default=["visible", "mild"])
    p.add_argument("--clean-only", action="store_true")
    p.add_argument("--baseline-only", action="store_true")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
    with open(os.path.join(HERE, "cases.json"), encoding="utf-8") as f:
        assets = json.load(f)["assets"]
    names = [*assets, "proc"]
    os.makedirs(a.out, exist_ok=True)
    for asset in names:
        if a.only and asset not in a.only:
            continue
        t0 = time.time()
        rig, clips = load(asset, assets.get(asset, {}), a.tracks)
        if rig is None:
            print("SKIP", asset, "is not prepared", flush=True)
            continue
        res, n = [], 0
        for clip, (t, c, kind) in clips.items():
            res.append(dict(id=f"{asset}/{clip}", clip=clip, kind=kind, fault=None, frames=t.T, **one(rig, t, clip, n, a)))
            n += 1
        if not a.clean_only:
            for fault in faults.FAULTS:
                order = sorted(clips, key=lambda x: hashlib.md5(f"{asset}|{x}|{fault}".encode()).hexdigest())
                done = 0
                for clip in order:
                    t, c, kind = clips[clip]
                    got = [(lv, *faults.seed(fault, t, lv, c, f"{asset}/{clip}")) for lv in a.levels]
                    if any(g[1] is None for g in got):
                        continue
                    for lv, bad, truth in got:
                        res.append(dict(id=f"{asset}/{clip}/{fault}/{lv}", clip=clip, kind=kind, fault=fault, level=lv, truth=truth, frames=bad.T, **one(rig, bad, clip, n, a)))
                        n += 1
                    done += 1
                    if done >= a.per_fault:
                        break
        with open(os.path.join(a.out, f"results_{asset}.json"), "w", encoding="utf-8") as f:
            json.dump(dict(asset=asset, roles=next(iter(clips.values()))[0].roles, cases=res), f)
        print("DONE", json.dumps(dict(asset=asset, cases=len(res), seconds=round(time.time() - t0, 1))), flush=True)


if __name__ == "__main__":
    main()
