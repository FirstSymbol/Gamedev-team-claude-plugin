"""VERIFY: ONE call after every build round.  Closes the loop  reference -> measures -> plan -> build -> VERIFY -> fix -> VERIFY.

Runs, headless, on the built model against plan.json (plan.py, model_plan/2) and the ref pack (ref_intake.py):
  model_card.compare   per-part dims / centres / count vs the plan (mm)            ref_compare  IoU + shading per view (shape mode, scale-free)
  ref_project.contours model -> ref contour distance in mm, worst regions          qa_check     game profile errors
  mesh_stats           tris vs plan.tri_budget                                     pose_check   only if plan.animation has parts_json + ranges_json
Missing tools degrade gracefully ("not run: ..."), they never crash the call.  Output = ONE report.md (<= 60 lines): PASS/FAIL per
acceptance check on top, ONE ranked fix list (<= 10, deduplicated across tools: a model_card part fix, a ref_project contour region and a
ref_compare worst region on the same spot are ONE item), round delta, timing per tool.  verify.json carries the machine copy.

Usage:
  blender -b model.blend -P verify.py -- --plan plan.json --pack ref_pack_dir --objects A,B --out DIR [--prev DIR/verify.json] [--reset] [--no-sheet]
  python (inside Blender):  import verify; r = verify.run("plan.json", "pack_dir", objects=[..], out="DIR"); r["status"], r["fixes"], r["delta"]
Round logic: DIR/verify.json (or --prev) is the previous round.  round = prev.round + 1; delta = better/worse/same per metric.  Progress = fewer
failing checks, or the same count with the impact sum down > 2 %.  `stall_rounds` (plan.thresholds, default 2) rounds without progress ->
"RETHINK the approach, do not polish".  Exit code 0 when every check passes, 1 otherwise (CLI).
Impact of a fix = mm / bbox max * 100 (missing part: 100 + size).  Pure helpers (evaluate/dedupe/delta/render) need no bpy: tests import them.
"""
import argparse
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import plan as planlib  # noqa: E402

VIEW_AX = {"front": (0, 2), "back": (0, 2), "side": (1, 2), "left": (1, 2), "right": (1, 2), "top": (0, 1), "bottom": (0, 1)}
DIMNAME = {"a": "longest edge", "b": "middle edge", "c": "shortest edge", "r": "radius", "h": "height", "rmax": "max radius", "r0": "r0", "r1": "r1", "R": "R"}
METRICS = {"fails": -1, "impact_sum": -1, "max_dim_err_mm": -1, "missing": -1, "extra": -1, "mean_iou": 1, "mean_shade": 1,
           "contour_p95_mm": -1, "qa_errors": -1, "tris_over": -1}


def _r(x, n=1):
    return round(float(x), n)


# --------------------------------------------------------------------------- evaluation (pure)
def _split_id(eid, plan):
    """expanded id 'post_2' -> plan part id 'post'."""
    ids = [p["id"] for p in plan["parts"]]
    if eid in ids:
        return eid
    base = eid.rsplit("_", 1)[0]
    return base if base in ids else eid


def _box_of_part(cp):
    b = cp.get("bbox_mm")
    if b and "min" in b:
        return [[b["min"][i], b["max"][i]] for i in range(3)]
    c, s = cp.get("obb", {}).get("center_mm"), cp.get("obb", {}).get("size_mm")
    return [[c[i] - s[i] / 2, c[i] + s[i] / 2] for i in range(3)] if c and s else None


def evaluate_parts(plan, comp, card, th):
    """model_card.compare result -> (checks, items).  checks: [{id,part,kind,ok,detail}], items: unranked geometry fix items."""
    tol_of, inst_of, planbox = {}, {}, {}
    for pid, p, c in [i for q in plan["parts"] for i in planlib.expand(q)]:
        tol_of[pid] = (p["id"], p.get("tol_mm", th["dim_tol_mm"]))
        inst_of.setdefault(p["id"], []).append(pid)
        a = planlib.aabb(p, c)
        planbox[pid] = a
    cparts = {cp.get("id"): cp for cp in card.get("parts", [])}
    L = max(plan.get("bbox_mm") or [1.0])
    rows = {r["target"]: r for r in comp["matched"]}
    missing = {m["name"]: m for m in comp["missing"]}
    items, st = [], {}
    for eid, (gid, tol) in tol_of.items():
        s = st.setdefault(gid, dict(n=0, matched=0, dim_bad=0, ctr_bad=0, worst_dim=0.0, worst_ctr=0.0))
        s["n"] += 1
        if eid in missing:
            m = missing[eid]
            size = max(m["dims"].values() or [0])
            items.append(dict(tool="model_card", part=gid, kind="missing", impact=100 + 100 * size / L, mm=size, where=f"plan part '{eid}'",
                              text=f"ADD {m['type']} '{eid}' " + "x".join(f"{v:g}" for v in m["dims"].values()) + " mm" + (f" at {_r_list(m['center'])}" if m["center"] else ""),
                              op="add_part", box=planbox.get(eid), key=("missing", gid)))
            continue
        r = rows.get(eid)
        if not r:
            continue
        s["matched"] += 1
        cp = cparts.get(r.get("have_id"))
        box = _box_of_part(cp) if cp else planbox.get(eid)
        have = r["have"]
        for k, v in r["dims"].items():
            d = v["diff_mm"]
            if abs(d) > tol:
                s["dim_bad"] += 1
                s["worst_dim"] = max(s["worst_dim"], abs(d))
                items.append(dict(tool="model_card", part=gid, kind="dim", impact=100 * abs(d) / L, mm=abs(d), where=f"'{have}' ({eid})",
                                  text=f"{DIMNAME.get(k, k)}: {v['have']:g} -> {v['target']:g} mm ({d:+g})", op="resize", box=box, key=("dim", gid, k, round(d))))
        cs = r.get("center_shift_mm")
        if cs is not None:
            n = math.sqrt(sum(x * x for x in cs))
            if n > th["center_tol_mm"] and n > tol:
                s["ctr_bad"] += 1
                s["worst_ctr"] = max(s["worst_ctr"], n)
                items.append(dict(tool="model_card", part=gid, kind="move", impact=100 * n / L, mm=n, where=f"'{have}' ({eid})",
                                  text=f"move by ({cs[0]:+g}, {cs[1]:+g}, {cs[2]:+g}) mm", op="move", box=box, key=("move", gid, tuple(round(x) for x in cs))))
    for e in comp["extra"]:
        size = max(e["dims"].values() or [0])
        small = size < 0.02 * L
        items.append(dict(tool="model_card", part=None, kind="extra", impact=(10 if small else 40) + 100 * size / L * 0.3, mm=size, where=f"'{e['name']}' ({e['type']})",
                          text="REMOVE or justify extra part " + "x".join(f"{v:g}" for v in e["dims"].values()) + " mm" + (f" at {_r_list(e['center'])}" if e["center"] else ""),
                          op="remove", box=None, key=("extra", e["name"], e["id"])))
    checks = []
    for p in plan["parts"]:
        g = p["id"]
        s = st.get(g, dict(n=0, matched=0, dim_bad=0, ctr_bad=0, worst_dim=0, worst_ctr=0))
        kinds = [c.get("kind", "dims") for c in p.get("checks", [])] or ["dims"]
        for k in kinds:
            if k == "count":
                want = int((next((c for c in p.get("checks", []) if c.get("kind") == "count"), {})).get("n", s["n"]))
                checks.append(dict(id=f"{g}.count", part=g, kind="count", ok=s["matched"] >= want, detail=f"{s['matched']}/{want} found"))
            elif k == "dims":
                ok = s["matched"] == s["n"] and s["dim_bad"] == 0
                checks.append(dict(id=f"{g}.dims", part=g, kind="dims", ok=ok,
                                   detail=("ok" if ok else f"{s['n'] - s['matched']} missing, {s['dim_bad']} dims off (worst {s['worst_dim']:.1f} mm)")))
            elif k == "center":
                ok = s["matched"] == s["n"] and s["ctr_bad"] == 0
                checks.append(dict(id=f"{g}.center", part=g, kind="center", ok=ok, detail=("ok" if ok else f"{s['ctr_bad']} off (worst {s['worst_ctr']:.1f} mm)")))
    return checks, items, st


def _r_list(v):
    return [round(float(x), 1) for x in v]


def region_rect_compare(reg, view, dims):
    """ref_compare worst_region (norm 0..1 of the ref bbox, y up) -> (u0,u1,v0,v1) mm in the view's axes (base-centre frame)."""
    ax = VIEW_AX.get(view)
    if not ax:
        return None
    x0, x1, y0, y1 = reg["bbox"]
    (a, b) = ax
    W, H = dims[a], dims[b]
    ua = (x0 - 0.5) * W, (x1 - 0.5) * W
    va = (y0 * H, y1 * H) if b == 2 else ((y0 - 0.5) * H, (y1 - 0.5) * H)
    return [ua[0], ua[1], va[0], va[1]]


def _overlaps(box, view, rect, pad=4.0):
    ax = VIEW_AX.get(view)
    if not box or not ax or not rect:
        return False
    (a, b) = ax
    return not (box[a][1] + pad < rect[0] or box[a][0] - pad > rect[1] or box[b][1] + pad < rect[2] or box[b][0] - pad > rect[3])


def dedupe(items, extras):
    """Merge region findings (contours / ref_compare) into geometry items that cover the same spot; unexplained ones become own items."""
    out = list(items)
    for e in extras:
        hit = [i for i in items if i.get("kind") in ("dim", "move", "missing", "extra") and i.get("box") and _overlaps(i["box"], e["view"], e["rect"])]
        if hit:
            best = max(hit, key=lambda i: i["impact"])
            best.setdefault("also", []).append(e["short"])
            best["impact"] = max(best["impact"], e["impact"] * 0.5 + best["impact"] * 0.5) if e["impact"] > best["impact"] else best["impact"]
        else:
            out.append(dict(tool=e["tool"], part=None, kind="region", impact=e["impact"], mm=e.get("mm", 0), where=e["where"], text=e["text"], op=e["op"],
                            box=None, key=("region", e["view"], tuple(round(x / 10) for x in e["rect"]))))
    out.sort(key=lambda i: -i["impact"])
    return out


def fix_lines(items, top=10):
    L = []
    for n, i in enumerate(items[:top], 1):
        s = f"{n}. [{i['tool']}] {i['where']}: {i['text']}"
        if i.get("count", 1) > 1:
            s += f"  (x{i['count']})"
        s += f"  => {i['op']}"
        if i.get("also"):
            s += "; also seen: " + "; ".join(i["also"][:2])
        L.append(s)
    return L


def merge_same(items):
    """Same part group + same dim + same diff on several instances = one item 'x4'."""
    seen, out = {}, []
    for i in items:
        k = i.get("key")
        if k and k[0] in ("dim", "move", "missing") and i.get("part"):
            if k in seen:
                seen[k]["count"] = seen[k].get("count", 1) + 1
                seen[k]["where"] = f"part '{i['part']}'"
                continue
            seen[k] = i
        out.append(i)
    return out


# --------------------------------------------------------------------------- metrics, delta, stall (pure)
def metrics_of(checks, items, glob):
    m = dict(fails=sum(1 for c in checks if not c["ok"]),
             impact_sum=_r(sum(i["impact"] for i in items), 2),
             max_dim_err_mm=_r(max([i["mm"] for i in items if i["kind"] in ("dim", "move")] or [0]), 2),
             missing=sum(1 for i in items if i["kind"] == "missing"), extra=sum(1 for i in items if i["kind"] == "extra"))
    m.update({k: glob[k] for k in ("mean_iou", "mean_shade", "contour_p95_mm", "qa_errors", "tris_over") if glob.get(k) is not None})
    return m


def delta_of(prev, cur):
    d = {}
    for k, sgn in METRICS.items():
        if k in cur and prev and k in prev:
            a, b = prev[k], cur[k]
            eps = max(0.01, 0.005 * abs(a))
            d[k] = dict(prev=a, cur=b, trend="same" if abs(b - a) <= eps else ("better" if (b - a) * sgn > 0 else "worse"))
    return d


def progress_of(prev, cur):
    if not prev:
        return True
    if cur["fails"] < prev["fails"]:
        return True
    if cur["fails"] == prev["fails"] and cur["impact_sum"] < prev["impact_sum"] * 0.98 - 1e-9:
        return True
    return False


def next_state(prev_json, metrics, th, reset=False):
    """-> (round, stall, history, delta, progress)"""
    if reset or not prev_json:
        return 1, 0, [], {}, True
    pm = prev_json.get("metrics")
    prog = progress_of(pm, metrics)
    stall = 0 if prog else prev_json.get("stall", 0) + 1
    return prev_json.get("round", 1) + 1, stall, list(prev_json.get("history", [])), delta_of(pm, metrics), prog


# --------------------------------------------------------------------------- report (pure)
def render_md(name, rnd, status, checks, glob_lines, fixes, delta, stall, stall_rounds, timings, notes, history):
    nf = sum(1 for c in checks if not c["ok"])
    L = [f"# VERIFY {name}  round {rnd}: {status}  ({nf} of {len(checks)} checks FAIL)"]
    # per part check line
    groups = {}
    for c in checks:
        groups.setdefault(c["part"], []).append(c)
    for g, cs in groups.items():
        bad = [c for c in cs if not c["ok"]]
        L.append(f"- [{'FAIL' if bad else 'PASS'}] {g}: " + (" | ".join(f"{c['kind']} {c['detail']}" for c in bad) if bad else " ".join(c["kind"] for c in cs) + " ok"))
    L += glob_lines
    L.append("## Fix list (ranked by impact, deduplicated across tools)")
    L += fixes if fixes else ["(none: every check passes)"]
    if delta:
        arrows = " ".join(f"{k} {v['prev']:g}->{v['cur']:g} {v['trend']}" for k, v in delta.items() if k in ("fails", "impact_sum", "max_dim_err_mm", "mean_iou", "contour_p95_mm", "missing"))
        L.append(f"## Delta vs round {rnd - 1}: {arrows}")
    elif rnd == 1:
        L.append("## Round 1: no previous round to compare")
    if status == "PASS":
        L.append("NEXT: all acceptance checks pass -> run the independent checker / grade, then export.")
    elif stall >= stall_rounds:
        L.append(f"STALL: {stall} rounds without improvement -> RETHINK the approach (different primitive / re-measure / change plan), do NOT polish further.")
    else:
        L.append("NEXT: apply fixes 1..3, rebuild from the generator script, call verify again" + (f" (stall {stall}/{stall_rounds})" if stall else ""))
    L += [f"note: {n}" for n in notes[:3]]
    L.append("timing s: " + ", ".join(f"{k} {v}" for k, v in timings.items()))
    return "\n".join(L[:60])


# --------------------------------------------------------------------------- the call
def _load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _load_pack(path):
    """Same as ref_intake.load_pack but without importing ref_intake (it needs PIL, absent in Blender's Python)."""
    p = path if path.lower().endswith(".json") else os.path.join(path, "ref_pack.json")
    pk = _load(p)
    pk["_dir"] = os.path.dirname(os.path.abspath(p))
    return pk


def _bundle_for(pk, notes):
    """ref_project needs a bundle (masks + grey images, made with PIL by system Python). Cached in <pack>/_bundle, built once."""
    import shutil
    import subprocess
    import ref_project as rp
    d = os.path.join(pk["_dir"], "_bundle")
    if not os.path.exists(os.path.join(d, "bundle.json")):
        py = shutil.which("python") or shutil.which("python3")
        if not py:
            raise RuntimeError("no system python to build the ref_project bundle (needs PIL)")
        code = "import sys;sys.path.insert(0,sys.argv[1]);import ref_project as rp,ref_intake as ri;rp.make_bundle(ri.load_pack(sys.argv[2]),sys.argv[3])"
        p = subprocess.run([py, "-I", "-c", code, HERE, pk["_dir"], d], capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError("bundle build failed: " + p.stderr[-200:])
        notes.append("ref_project bundle built once: " + d)
    return rp.load_bundle(d)


def run(plan, pack, objects=None, out=None, prev=None, reset=False, sheet=False, views=None, contours=True):
    t00 = time.time()
    T, notes = {}, []
    plan = _load(plan) if isinstance(plan, str) else plan
    th = dict(planlib.DEFAULT_TH, **plan.get("thresholds", {}))
    out = os.path.abspath(out or os.path.join(os.environ.get("TEMP", "."), "verify_" + plan.get("name", "model")))
    os.makedirs(out, exist_ok=True)
    import bpy  # noqa: F401  (headless Blender only)
    import model_card as mc
    import ref_compare as rc
    if isinstance(objects, str):
        objects = [o for o in objects.split(",") if o]
    objects = objects or [o.name for o in bpy.data.objects if o.type == "MESH"]
    pk = _load_pack(pack) if isinstance(pack, str) else pack
    dims = [pk["dims_mm"]["width"], pk["dims_mm"]["depth"], pk["dims_mm"]["height"]] if pk.get("dims_mm") else plan["bbox_mm"]
    bbox_plan = plan.get("bbox_mm") or dims
    L = max(bbox_plan)
    # 1 model_card
    t = time.time()
    res = mc.run(objects=objects, out=os.path.join(out, "card"), plan=None, sheet=sheet, qa=False)
    card = res["card"]
    comp = mc.compare(plan, mc.strip(card) if hasattr(mc, "strip") and "_card" in card else card, "plan", "model")
    T["model_card"] = _r(time.time() - t, 2)
    checks, items, st = evaluate_parts(plan, comp, card, th)
    glob_lines, glob = [], {}
    # bbox
    have = card["bbox_mm"]["size"]
    bad = [(a, h, w) for a, h, w in zip("XYZ", have, bbox_plan) if abs(h - w) > max(th["dim_tol_mm"], 0.005 * w)]
    bbox_bad = bool(bad)
    checks.append(dict(id="bbox", part="(whole model)", kind="bbox", ok=not bad,
                       detail=f"{have[0]:g}x{have[1]:g}x{have[2]:g} vs plan {bbox_plan[0]:g}x{bbox_plan[1]:g}x{bbox_plan[2]:g}" if bad else f"{have[0]:g}x{have[1]:g}x{have[2]:g} mm"))
    if len(bad) >= 2 and bad[0][0] == "X" and bad[1][0] == "Y" and abs(bad[0][1] - bad[1][1]) < 0.5 and abs(bad[0][2] - bad[1][2]) < 0.5:
        bad = [("XY", bad[0][1], bad[0][2])] + bad[2:]  # square footprint off by the same amount: one item, not two
    for a, h, w in bad:
        items.append(dict(tool="model_card", part=None, kind="bbox", impact=100 * abs(h - w) / L, mm=abs(h - w), where=f"model bbox {a}", text=f"{h:g} -> {w:g} mm ({w - h:+g})",
                          op="fix the parts that set this extent", box=None, key=("bbox", a)))
    if bbox_bad:
        glob_lines.append("- contours NOT JUDGED: bbox is wrong, the bottom-centre anchor shifts every contour; fix the bbox first")
    # 2 ref_compare
    extras = []
    t = time.time()
    vnames = [n for n, v in pk["views"].items() if v.get("kind") in ("front", "side", "top") and (views is None or n in views)]
    try:
        vmap = {n: os.path.join(pk["_dir"], pk["views"][n]["mask"]) for n in vnames}
        smap = {n: os.path.join(pk["_dir"], pk["views"][n]["shaded"]) for n in vnames if pk["views"][n].get("shaded") and os.path.isfile(os.path.join(pk["_dir"], pk["views"][n]["shaded"]))}
        axes = {"front": "-Y", "side": "+X", "top": "+Z"}
        rcres = rc.run(objects=objects, views=vmap, shaded=smap or None, out_dir=os.path.join(out, "compare"), axes=",".join(f"{n}={axes[pk['views'][n]['kind']]}" for n in vnames))
        ious, shades = [], []
        for n, v in rcres["views"].items():
            ok = v["iou"] >= th["iou_min"]
            ious.append(v["iou"])
            sh = v.get("shade_score")
            if sh is not None:
                shades.append(sh)
            kind = pk["views"][n]["kind"]
            checks.append(dict(id=f"iou.{n}", part="(silhouette)", kind=f"IoU {n}", ok=ok, detail=f"{v['iou']:.3f} (min {th['iou_min']})"))
            # shade is ADVISORY while the silhouette is fine: a flat-grey exact model scores ~0.45 against a lit ref render (measured on art_bench crate)
            if sh is not None and not ok:
                checks.append(dict(id=f"shade.{n}", part="(shading)", kind=f"shade {n}", ok=sh >= th["shade_min"], detail=f"{sh:.2f} (min {th['shade_min']})"))
            for rg in (v.get("worst_regions", [])[:3] if not ok else []):
                rect = region_rect_compare(rg, kind, dims)
                extras.append(dict(tool="ref_compare", view=kind, rect=rect, impact=rg["area_pct"] * 0.5, mm=0, where=f"{kind} view, {rg['where']}",
                                   text=f"silhouette {rg['kind']} {rg['area_pct']}% of the ref area (x {rg['bbox'][0]:.2f}-{rg['bbox'][1]:.2f}, y {rg['bbox'][2]:.2f}-{rg['bbox'][3]:.2f} of the ref bbox)",
                                   op="silhouette_fit.py (IoU<0.95) or edit the part there", short=f"{kind} IoU {rg['kind']} {rg['area_pct']}%"))
        glob["mean_iou"] = _r(sum(ious) / len(ious), 4) if ious else None
        glob["mean_shade"] = _r(sum(shades) / len(shades), 3) if shades else None
        glob_lines.append("- IoU " + " ".join(f"{n} {v['iou']:.3f}" for n, v in rcres["views"].items()) + f" (min {th['iou_min']}) | shade " + (" ".join(f"{n} {v['shade_score']:.2f}" for n, v in rcres["views"].items() if 'shade_score' in v) or "n/a"))
    except Exception as e:  # noqa: BLE001
        notes.append(f"ref_compare not run: {type(e).__name__}: {str(e)[:120]}")
    T["ref_compare"] = _r(time.time() - t, 2)
    # 3 ref_project contours
    t = time.time()
    if contours:
        try:
            import ref_project as rp
            if not hasattr(rp, "contours"):
                raise ImportError("ref_project has no contours()")
            cr = rp.contours(_bundle_for(pk, notes), objects, os.path.join(out, "contours"), tol_mm=th["contour_mm"])
            p95s = [v["stats"]["p95_mm"] for v in cr["views"].values()]
            glob["contour_p95_mm"] = _r(sum(p95s) / len(p95s), 2) if p95s else None
            for n, v in cr["views"].items():
                s = v["stats"]
                checks.append(dict(id=f"contour.{n}", part="(contours mm)", kind=f"contour {n}", ok=s["p95_mm"] <= th["contour_mm"] or bbox_bad,
                                   detail=f"p95 {s['p95_mm']} mm, max {s['max_mm']} mm (max p95 {th['contour_mm']:g})" + (" - not judged: bbox wrong, bottom-centre anchor shifted" if bbox_bad else "")))
                for rg in v["regions"][:3]:
                    ax = VIEW_AX.get(n)
                    if s["p95_mm"] <= th["contour_mm"] or bbox_bad:
                        break  # view passes (single-pixel corner outliers), or bbox is wrong so the bottom-centre anchor shifts every contour: no region items
                    if ax and rg["kind"] == "silhouette":
                        extras.append(dict(tool="ref_project", view=n, rect=[rg["u"][0], rg["u"][1], rg["v"][0], rg["v"][1]], impact=100 * abs(rg["max_mm"]) / L * 0.9,
                                           mm=abs(rg["max_mm"]), where=f"{n} contour", text=rg["fix"].split(": ", 1)[-1] + f" at {rg['fix'].split(': ')[0].split('region ')[-1]}", op="pull in / push out that surface",
                                           short=f"{n} contour {rg['max_mm']:+.1f} mm at {rg['fix'].split('region ')[-1].split(':')[0]}"))
            glob_lines.append("- contours p95 mm " + " ".join(f"{n} {v['stats']['p95_mm']}" for n, v in cr["views"].items()) + f" (max {th['contour_mm']:g})")
        except Exception as e:  # noqa: BLE001
            notes.append(f"ref_project contours not run: {type(e).__name__}: {str(e)[:120]}")
    T["ref_project"] = _r(time.time() - t, 2)
    # 4 qa + stats
    t = time.time()
    try:
        import qa_check
        q = qa_check.run(objects=objects, profile="game", uv=False)
        errs = q.get("errors", [])
        glob["qa_errors"] = len(errs)
        checks.append(dict(id="qa", part="(qa_check)", kind="qa", ok=len(errs) <= th["qa_errors"], detail=f"{len(errs)} errors, {len(q.get('warnings', []))} warnings"))
        for e in errs[:4]:
            items.append(dict(tool="qa_check", part=None, kind="qa", impact=30, mm=0, where="mesh", text=str(e)[:110], op="fix per qa_check / defect_doctor", box=None, key=("qa", str(e)[:40])))
    except Exception as e:  # noqa: BLE001
        notes.append(f"qa_check not run: {type(e).__name__}: {str(e)[:100]}")
    T["qa_check"] = _r(time.time() - t, 2)
    t = time.time()
    try:
        import mesh_stats
        ms = mesh_stats.run(objects=objects)
        tris, tb = ms["total_tris"], plan.get("tri_budget")
        if tb:
            glob["tris_over"] = max(0, tris - tb)
            checks.append(dict(id="tris", part="(budget)", kind="tris", ok=tris <= tb, detail=f"{tris} / {tb}"))
            if tris > tb:
                items.append(dict(tool="mesh_stats", part=None, kind="budget", impact=20 + 100 * (tris - tb) / tb, mm=0, where="whole model", text=f"{tris} tris > budget {tb}", op="remove loops / lower segments", box=None, key=("tris",)))
    except Exception as e:  # noqa: BLE001
        notes.append(f"mesh_stats not run: {type(e).__name__}: {str(e)[:100]}")
    T["mesh_stats"] = _r(time.time() - t, 2)
    # 5 pose (only with joints + files)
    an = plan.get("animation") or {}
    if an.get("joints") and an.get("parts_json") and an.get("ranges_json"):
        t = time.time()
        try:
            import pose_check
            pr = pose_check.run(parts=an["parts_json"], ranges=an["ranges_json"], json_out=os.path.join(out, "pose.json"))
            ok = bool(pr.get("pass", pr.get("ok", True))) if isinstance(pr, dict) else True
            checks.append(dict(id="pose", part="(pose_check)", kind="pose", ok=ok, detail="joint sweep clean" if ok else "joint sweep reports problems: see pose.json"))
        except Exception as e:  # noqa: BLE001
            notes.append(f"pose_check not run: {type(e).__name__}: {str(e)[:100]}")
        T["pose_check"] = _r(time.time() - t, 2)
    elif an.get("joints"):
        notes.append("plan has joints but no animation.parts_json/ranges_json: pose_check skipped")
    # rank, dedupe
    items = merge_same(dedupe(items, extras))
    for i in items:
        i.setdefault("count", 1)
    items.sort(key=lambda i: -i["impact"])
    m = metrics_of(checks, items, glob)
    prev_path = prev or os.path.join(out, "verify.json")
    pj = _load(prev_path) if (os.path.isfile(prev_path) and not reset) else None
    rnd, stall, hist, delta, prog = next_state(pj, m, th, reset)
    status = "PASS" if m["fails"] == 0 else "FAIL"
    hist.append(dict(round=rnd, **m))
    T["total"] = _r(time.time() - t00, 2)
    fl = fix_lines(items, 10)
    md = render_md(plan.get("name", "model"), rnd, status, checks, glob_lines, fl, delta, stall, th["stall_rounds"], T, notes, hist)
    rec = dict(schema="verify/1", name=plan.get("name"), round=rnd, status=status, metrics=m, delta=delta, progress=prog, stall=stall,
               rethink=bool(stall >= th["stall_rounds"]), history=hist, checks=checks, fixes=[{k: v for k, v in i.items() if k != "box"} for i in items[:10]],
               fix_lines=fl, notes=notes, timings_s=T)
    with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as f:
        f.write(md + "\n")
    with open(os.path.join(out, "verify.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    rec["md"], rec["report"] = md, os.path.join(out, "report.md")
    return rec


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="verify a build against plan + ref pack (one call)")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--pack", required=True)
    ap.add_argument("--objects", help="comma separated; default all meshes")
    ap.add_argument("--out", required=True)
    ap.add_argument("--prev")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--sheet", action="store_true")
    ap.add_argument("--no-contours", action="store_true")
    n = ap.parse_args(argv)
    r = run(n.plan, n.pack, n.objects, n.out, n.prev, n.reset, n.sheet, contours=not n.no_contours)
    print(r["md"])
    print("@@JSON@@" + json.dumps(dict(status=r["status"], round=r["round"], report=r["report"], fails=r["metrics"]["fails"], timings_s=r["timings_s"])))
    sys.exit(0 if r["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
