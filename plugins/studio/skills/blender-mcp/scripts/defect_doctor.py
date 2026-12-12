#!/usr/bin/env python3
"""defect_doctor: check outputs -> ranked "what is wrong / where / how bad / how to fix". Pure Python (no bpy).

  python defect_doctor.py diagnose --scan a.json [--diff d.json] [--pose p.json] [--qa q.json] [--template t.json]
         [--taste .team/taste/owner_taste.jsonl] [--top 15] --out report.md [--json report.json]

Inputs (give at least one):
  scan/diff  shape_scan.py JSON (v1; v2 keys `location` {region, landmark, offset_mm, vertex_ids, centre} and `pin` are used when present)
  pose       pose_check.py JSON            qa  qa_check.py JSON
  template   generic {region: {mean_mm, p95_mm, max_mm}} (or {"regions": {...}}), e.g. template_fit output
Rules are DATA (defect_rules.json next to this file): match -> name/what/where/fix + severity 0..1 (see its _doc).
Owner taste (taste_log.py thresholds) replaces the onset of the matching rule term, and items whose tag the owner
rejected before carry his verbatim quote. Fix recipes start with 'gen:' = fix in the generator, never post-clean the mesh.
Features deeper than `implausible_depth_mm` are counted as suspect scan artifacts (T-pose / big scale) and not ranked.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import taste_log  # noqa: E402

NUM = (int, float)


# ---------------------------------------------------------------- loading
def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def load_rules(path=None):
    return load_json(path or os.path.join(HERE, "defect_rules.json"))


# ---------------------------------------------------------------- normalizers -> findings
def _num(x, d=None):
    return float(x) if isinstance(x, NUM) and not isinstance(x, bool) else d


def _fmt_loc(f):
    loc = f.get("location") or {}
    bits = []
    reg = loc.get("region") or f.get("region")
    if reg:
        bits.append(str(reg))
    if loc.get("landmark"):
        off = loc.get("offset_mm")
        if isinstance(off, (list, tuple)):
            off = "(" + ", ".join("%+.0f" % v for v in off) + ")"
        elif isinstance(off, NUM):
            off = "%.0f" % off
        bits.append("landmark %s%s" % (loc["landmark"], (" offset %s mm" % off) if off not in (None, "") else ""))
    if f.get("zH") and isinstance(f["zH"], (list, tuple)) and len(f["zH"]) == 2:
        bits.append("z/H %.3f-%.3f" % tuple(f["zH"]))
    vids = loc.get("vertex_ids")
    if vids:
        bits.append("verts " + ",".join(str(v) for v in list(vids)[:6]) + ("..." if len(vids) > 6 else ""))
    c = loc.get("centre") or loc.get("center") or f.get("center")
    if isinstance(c, (list, tuple)) and len(c) == 3:
        bits.append("centre (%.3f, %.3f, %.3f) m" % tuple(c))
    return "; ".join(bits) or str(f.get("where", ""))


def norm_scan(scan):
    out = []
    for i, f in enumerate(scan.get("features", [])):
        loc = f.get("location") or {}
        m = {k: float(v) for k, v in f.items() if isinstance(v, NUM) and not isinstance(v, bool)}
        if "height_mm" in f:
            m["height_abs_mm"] = abs(_num(f["height_mm"], 0.0))
        zh = f.get("zH")
        if isinstance(zh, (list, tuple)) and len(zh) == 2:
            m["zH_mid"] = (zh[0] + zh[1]) / 2.0
        c = loc.get("centre") or loc.get("center") or f.get("center")
        if isinstance(c, (list, tuple)) and len(c) == 3:
            m["abs_x_mm"] = abs(c[0]) * 1000.0
        region = str(loc.get("region") or f.get("region") or "other")
        pin = f.get("pin") or f.get("id") or (i + 1)
        out.append(dict(source="scan", pin=str(pin), region=region, type=f.get("type"), kind=f.get("kind"), cls=f.get("cls"),
                        landmark=loc.get("landmark"), metrics=m, where=_fmt_loc(f), loc=loc, key="scan#%s" % pin,
                        ctx=dict(kind=f.get("kind") or "", cls=f.get("cls") or "", region=region)))
    return out


_REGION_NAMES = ["head", "neck", "chest", "breast_L", "breast_R", "back", "lumbar", "abdomen", "pelvis", "glute_L", "glute_R", "arm_upper_L",
                 "arm_upper_R", "arm_fore_L", "arm_fore_R", "hand_L", "hand_R", "leg_upper_L", "leg_upper_R", "leg_lower_L", "leg_lower_R",
                 "foot_L", "foot_R"]


def norm_diff(d):
    out = []
    for name, r in (d.get("regions") or {}).items():
        m = {k: float(v) for k, v in r.items() if isinstance(v, NUM)}
        m["shift_mm"] = max(abs(m.get("mean_mm", 0.0)), m.get("max_out_mm", 0.0), m.get("max_in_mm", 0.0))
        m["dC_dev"] = abs(m.get("dC_ratio", 1.0) - 1.0)
        ctx = dict(region=name, mean_mm=m.get("mean_mm", 0.0), max_out_mm=m.get("max_out_mm", 0.0), max_in_mm=m.get("max_in_mm", 0.0), dC_ratio=m.get("dC_ratio", 1.0))
        out.append(dict(source="diff", pin="diff:" + name, region=name, metrics=m, where="region %s" % name, ctx=ctx, key="diff:" + name))
    for i, t in enumerate(d.get("new") or []):
        mm = re.search(r"([\d.]+)\s*mm\s*(?:deep|high|tall)", str(t))
        reg = next((r for r in _REGION_NAMES if re.search(r"\b%s\b" % re.escape(r), str(t))), "other")
        out.append(dict(source="diff_new", pin="new:%d" % (i + 1), region=reg, metrics=dict(depth_mm=float(mm.group(1)) if mm else 0.0),
                        where=str(t), ctx=dict(text=str(t), region=reg), key="diff_new:%d" % i))
    return out


def norm_pose(p):
    out = []
    cfg = p.get("thresholds") or {}
    for j in p.get("joints", []):
        m = {k: float(v) for k, v in j.items() if isinstance(v, NUM) and not isinstance(v, bool)}
        ctx = dict(joint=j.get("joint", "?"), worst_pose=j.get("worst_pose", "?"), region=str(j.get("joint", "?")))
        for k in ("pen_inc_mm", "gap_open_mm", "vol_loss_pct", "edge_p99", "selfpen_mm"):
            ctx[k] = m.get(k, 0.0)
        out.append(dict(source="pose", pin="joint:%s" % ctx["joint"], region="joint", metrics=m, where="joint %s, pose %s" % (ctx["joint"], ctx["worst_pose"]),
                        ctx=ctx, cfg=cfg, key="pose:%s" % ctx["joint"]))
    return out


def norm_qa(q):
    out = []
    for i, s in enumerate(q.get("errors") or []):
        out.append(dict(source="qa_text", pin="qa-err:%d" % (i + 1), region="qa", metrics={}, text=str(s), is_error=True, where=str(s)[:80], ctx=dict(text=str(s)), key="qa_e%d" % i))
    for i, s in enumerate(q.get("warnings") or []):
        out.append(dict(source="qa_text", pin="qa-warn:%d" % (i + 1), region="qa", metrics={}, text=str(s), is_error=False, where=str(s)[:80], ctx=dict(text=str(s)), key="qa_w%d" % i))
    for src, key in (("qa_zf", "zfighting"), ("qa_b2b", "back_to_back")):
        for i, z in enumerate(q.get(key) or []):
            z = z if isinstance(z, dict) else dict(where=str(z), tri_pairs=1)
            tp = _num(z.get("tri_pairs"), 1.0)
            w = str(z.get("where", "?"))
            out.append(dict(source=src, pin="%s:%d" % (key, i + 1), region="qa", metrics=dict(tri_pairs=tp), where=w, ctx=dict(where=w, tri_pairs=int(tp)), key="%s%d" % (src, i)))
    for i, z in enumerate(q.get("floating") or []):
        txt = z if isinstance(z, str) else json.dumps(z, ensure_ascii=False)
        out.append(dict(source="qa_float", pin="floating:%d" % (i + 1), region="qa", metrics={}, where=txt[:80], ctx=dict(text=txt), key="qa_f%d" % i))
    return out


def norm_template(t):
    out = []
    regs = t.get("regions") or t
    if isinstance(regs, list):         # template_fit.json: regions = list of rows {region, mean_mm, ...}
        regs = {r.get("region", "?"): r for r in regs if isinstance(r, dict)}
    for name, r in regs.items():
        if not isinstance(r, dict) or "mean_mm" not in r:
            continue
        mean = _num(r.get("mean_mm"), 0.0)
        p95 = _num(r.get("p95_mm"), abs(mean))
        mx = _num(r.get("max_mm"), p95)
        m = dict(mean_mm=mean, abs_mean_mm=abs(mean), p95_mm=p95, max_mm=mx)
        ctx = dict(region=name, mean_mm=mean, p95_mm=p95, max_mm=mx, dir_en="too big / outside" if mean > 0 else "too small / inside",
                   dir_ru="больше шаблона (снаружи)" if mean > 0 else "меньше шаблона (внутри)")
        out.append(dict(source="template", pin="tpl:" + name, region=name, metrics=m, where="region %s" % name, ctx=ctx, key="tpl:" + name))
    return out


# ---------------------------------------------------------------- rule engine
def _match(rule, fd, thr=None):
    mt = rule.get("match", {})
    if rule["source"] != fd["source"]:
        return False
    m = fd["metrics"]
    if "type" in mt and fd.get("type") != mt["type"]:
        return False
    if "kind" in mt and fd.get("kind") != mt["kind"]:
        return False
    if "cls" in mt and fd.get("cls") != mt["cls"]:
        return False
    if "cls_re" in mt and not re.search(mt["cls_re"], fd.get("cls") or "", re.I):
        return False
    if "region_re" in mt and not re.search(mt["region_re"], fd.get("region") or "", re.I):
        return False
    if "text_re" in mt and not re.search(mt["text_re"], fd.get("text", ""), re.I):
        return False
    if "is_error" in mt and bool(mt["is_error"]) != bool(fd.get("is_error")):
        return False
    lm = fd.get("landmark")
    if lm:
        if "landmark_re" in mt and not re.search(mt["landmark_re"], str(lm), re.I):
            return False
    mins, maxs = dict(mt.get("min", {})), dict(mt.get("max", {}))
    if not lm:
        mins.update(mt.get("min_nolm", {}))
        maxs.update(mt.get("max_nolm", {}))
    tz = rule.get("taste")
    if tz and thr:
        t = (thr.get(tz["tag"]) or {}).get(tz["metric"])
        if t and t.get("threshold") is not None and tz["metric"] in mins:
            mins[tz["metric"]] = min(mins[tz["metric"]], t["threshold"])
    for k, v in mins.items():
        if m.get(k) is None or m[k] < v:
            return False
    for k, v in maxs.items():
        if m.get(k) is None or m[k] > v:
            return False
    return True


def _ramp(v, lo, hi):
    if lo == hi:
        return 1.0 if v >= hi else 0.0
    return max(0.0, min(1.0, (v - lo) / (hi - lo)))


def _visibility(rules, region):
    for rx, w in rules["visibility"]:
        if re.search(rx, region, re.I):
            return w
    return 0.7


def severity(rule, fd, rules, thr=None):
    sv = rule["severity"]
    terms = sv.get("terms", [])
    tz = rule.get("taste")
    s = None
    if terms:
        tot = wsum = 0.0
        for t in terms:
            lo, hi, w = float(t["lo"]), float(t["hi"]), float(t.get("w", 1))
            if t.get("cfg") and fd.get("cfg") and _num(fd["cfg"].get(t["cfg"])) not in (None, 0.0):
                lo = float(fd["cfg"][t["cfg"]])
                hi = max(hi, lo * 4.0)
            if tz and thr and t["m"] == tz["metric"] and lo < hi:
                ent = (thr.get(tz["tag"]) or {}).get(tz["metric"])
                if ent and ent.get("threshold"):
                    new = float(ent["threshold"])
                    hi = hi * (new / lo) if lo else hi
                    lo = new
            tot += w * _ramp(fd["metrics"].get(t["m"], 0.0), lo, hi)
            wsum += w
        s = tot / wsum if wsum else 0.0
    if "floor" in sv:
        s = max(s or 0.0, float(sv["floor"]))
    s = (s or 0.0) * float(sv.get("scale", 1.0)) * float(rule.get("boost", 1.0))
    if fd["source"] in ("scan", "template", "diff", "diff_new"):
        s *= _visibility(rules, fd.get("region") or "")
    return max(0.0, min(1.0, s))


class _Safe(dict):
    def __missing__(self, k):
        return "?"


def _fill(tpl, ctx):
    try:
        return tpl.format_map(_Safe(ctx))
    except (ValueError, KeyError, IndexError):
        return tpl


def _ctx(fd):
    c = dict(fd.get("ctx", {}))
    for k, v in fd["metrics"].items():
        c.setdefault(k, v)
    c.setdefault("where", fd.get("where", ""))
    c.setdefault("text", fd.get("text", ""))
    for k in ("kind", "cls", "region"):
        c.setdefault(k, fd.get(k) or "")
    for k in ("peak_radius_mm", "peakedness", "radius_mm", "width_mm", "sharpness_radius_mm", "length_mm", "depth_max_mm", "height_abs_mm"):
        c.setdefault(k, 0.0)
    return c


def taste_notes(entries, tag):
    return [e for e in entries if tag in e.get("tags", []) and e.get("decision") == "rejected"]


def diagnose(scan=None, diff=None, pose=None, qa=None, template=None, taste_path=None, top=15, rules=None):
    rules = rules or load_rules()
    entries = taste_log.load(path=taste_path) if taste_path else []
    thr = taste_log.thresholds_from(entries) if entries else {}
    findings = []
    if scan:
        findings += norm_scan(scan)
    if diff:
        findings += norm_diff(diff)
    if pose:
        findings += norm_pose(pose)
    if qa:
        findings += norm_qa(qa)
    if template:
        findings += norm_template(template)
    items, suspect, below = [], [], 0
    imp = float(rules.get("implausible_depth_mm", 40))
    for fd in findings:
        if fd["source"] == "scan":
            m = fd["metrics"]
            if max(m.get("depth_max_mm", 0.0), m.get("height_abs_mm", 0.0)) > imp:
                suspect.append(fd)
                continue
        best = []
        for r in rules["rules"]:
            if _match(r, fd, thr):
                best.append((severity(r, fd, rules, thr), r))
        if not best:
            continue
        if fd["source"] in ("scan", "template", "diff", "diff_new"):
            best = [max(best, key=lambda x: x[0])]
        elif fd["source"] == "qa_text":
            best = [best[0]]   # rules are ordered specific -> generic
        for sev, r in best:
            if sev < float(rules.get("min_severity", 0.08)):
                below += 1
                continue
            ctx = _ctx(fd)
            notes = taste_notes(entries, r.get("tag", ""))
            items.append(dict(pin=fd["pin"], rule=r["id"], source=fd["source"], severity=round(sev, 3), region=fd.get("region"),
                              name=r["name"], what=dict(en=_fill(r["what"]["en"], ctx), ru=_fill(r["what"]["ru"], ctx)),
                              where=fd.get("where", ""), fix=r["fix"]["en"], script=r["fix"].get("script", ""), tag=r.get("tag"),
                              owner_rejected=[dict(id=e["id"], verdict=e["verdict"], asset=e.get("asset", "")) for e in notes[:2]],
                              metrics={k: round(v, 3) for k, v in fd["metrics"].items() if isinstance(v, NUM)}))
    items.sort(key=lambda x: -x["severity"])
    for i, it in enumerate(items, 1):
        it["rank"] = i
    meta = dict(n_findings=len(findings), n_defects=len(items), n_suspect_artifacts=len(suspect), n_below_min_severity=below,
                taste_entries=len(entries), taste_thresholds={t: {m: v["threshold"] for m, v in ms.items() if v.get("threshold") is not None} for t, ms in thr.items()},
                sources=sorted({f["source"] for f in findings}), rules_version=rules.get("version"),
                suspect=[dict(pin=s["pin"], region=s["region"], where=s["where"], metrics={k: round(v, 1) for k, v in s["metrics"].items() if k in ("depth_max_mm", "height_abs_mm")}) for s in suspect[:12]])
    return dict(meta=meta, items=items[:top], all_count=len(items))


# ---------------------------------------------------------------- report
def _bar(s):
    n = int(round(s * 10))
    return "#" * n + "." * (10 - n)


def render_md(rep, title="Defect report"):
    m = rep["meta"]
    L = ["# %s" % title, "",
         "Findings checked: %d | defects: %d (shown %d) | suspect scan artifacts (depth > threshold, not ranked): %d | below min severity: %d | taste entries: %d"
         % (m["n_findings"], m["n_defects"], len(rep["items"]), m["n_suspect_artifacts"], m["n_below_min_severity"], m["taste_entries"]),
         "Sources: %s. Severity 0..1 = defect strength x region visibility (head/breast/pelvis weigh most)." % ", ".join(m["sources"]), ""]
    if m["taste_thresholds"]:
        L += ["Owner-tuned thresholds in use: `%s`" % json.dumps(m["taste_thresholds"], ensure_ascii=False), ""]
    L += ["| # | pin | severity | defect | region | source |", "|---|---|---|---|---|---|"]
    for it in rep["items"]:
        L.append("| %d | %s | %.2f %s | %s | %s | %s |" % (it["rank"], it["pin"], it["severity"], _bar(it["severity"]), it["name"]["ru"], it["region"], it["source"]))
    L.append("")
    for it in rep["items"]:
        L += ["## %d. %s  (pin %s, severity %.2f)" % (it["rank"], it["name"]["ru"], it["pin"], it["severity"]),
              "*%s*" % it["name"]["en"], "",
              "- Что: %s" % it["what"]["ru"], "- What: %s" % it["what"]["en"], "- Где / where: %s" % (it["where"] or it["region"])]
        for o in it["owner_rejected"]:
            L.append("- Owner rejected this kind before (%s, %s): «%s»" % (o["id"], o["asset"], o["verdict"]))
        L += ["- Как исправить / fix: %s" % it["fix"], "- Tools: `%s`" % it["script"], ""]
    if m["suspect"]:
        L += ["## Suspect scan artifacts (not ranked)",
              "Depth/height beyond `implausible_depth_mm` - usually a T-pose / big-scale artefact of shape_scan (limbs, hands, feet), not a real defect. Re-scan with a smaller `--scales` or `--region` before trusting:", ""]
        for s in m["suspect"]:
            L.append("- pin %s %s: %s %s" % (s["pin"], s["region"], s["metrics"], s["where"]))
        L.append("")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("diagnose")
    for k in ("scan", "diff", "pose", "qa", "template", "taste", "out", "json", "rules"):
        d.add_argument("--" + k)
    d.add_argument("--top", type=int, default=15)
    d.add_argument("--title", default="Defect report")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ld = lambda p: load_json(p) if p else None  # noqa: E731
    if not any([a.scan, a.diff, a.pose, a.qa, a.template]):
        ap.error("give at least one of --scan --diff --pose --qa --template")
    rep = diagnose(ld(a.scan), ld(a.diff), ld(a.pose), ld(a.qa), ld(a.template), a.taste, a.top, load_rules(a.rules))
    md = render_md(rep, a.title)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(md)
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=1)
    m = rep["meta"]
    print("defect_doctor: %d defects (%d suspect artifacts) -> %s" % (m["n_defects"], m["n_suspect_artifacts"], a.out or "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
