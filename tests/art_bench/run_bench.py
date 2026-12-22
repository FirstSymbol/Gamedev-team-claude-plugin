#!/usr/bin/env python3
"""Art bench runner (python 3.12, runs OUTSIDE Blender).

For each case/run: fresh temp workdir with inputs + brief, run the studio Blender artist headless via
`claude -p`, grade out/candidate.blend against the hidden reference, scan the transcript for forbidden
patterns, write results/<timestamp>/<case>-<run>.json and summary.md.

REAL RUNS COST MONEY (see README). Use --dry-run to only prepare workdirs and print commands.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
DEFAULT_BLENDER_FALLBACK = "blender"
ALLOWED_TOOLS = "Bash Read Write Edit Glob Grep Skill"


def find_blender(cli):
    cand = cli or os.environ.get("BLENDER_EXE") or shutil.which("blender")
    if not cand:
        sys.exit("Blender not found: pass --blender, set BLENDER_EXE, or put blender on PATH")
    return cand


def run_blender_script(blender, script, script_args, timeout=900):
    cmd = [blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python",
           str(HERE / script), "--", *script_args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=HERE)


def ensure_inputs(blender, case, cfg=None):
    if (cfg or {}).get("grader") == "suzanne_game":     # same inputs as `suzanne`: build those, copy to out/inputs/<case>
        src = cfg.get("inputs_from", "suzanne")
        ensure_inputs(blender, src, {})
        if not (HERE / "out" / "inputs" / case / "dims.json").exists():
            shutil.copytree(HERE / "out" / "inputs" / src, HERE / "out" / "inputs" / case, dirs_exist_ok=True)
        return
    if (cfg or {}).get("grader") == "retopo":
        if not (HERE / "out" / "inputs" / case / "dims.json").exists() or \
                not (HERE / "out" / "inputs" / case / "sculpt.blend").exists() or \
                not (HERE / "out" / "refs" / "retopo_ref.json").exists():
            print(f"[prep] building references/inputs for {case} (retopo) ...")
            r = run_blender_script(blender, "make_refs_retopo.py", [])
            if r.returncode != 0:
                sys.exit(f"make_refs_retopo failed:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
        return
    if (cfg or {}).get("grader") == "bake":
        if not (HERE / "out" / "inputs" / case / "dims.json").exists() or \
                not (HERE / "out" / "inputs" / case / "low.blend").exists() or \
                not (HERE / "out" / "refs" / "bake_high.blend").exists():
            print(f"[prep] building references/inputs for {case} (bake) ...")
            r = run_blender_script(blender, "make_refs_bake.py", [])
            if r.returncode != 0:
                sys.exit(f"make_refs_bake failed:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
        return
    if not (HERE / "out" / "inputs" / case / "dims.json").exists() or \
            not (HERE / "out" / "refs" / f"{case}.blend").exists():
        print(f"[prep] building references/inputs for {case} ...")
        r = run_blender_script(blender, "make_refs.py", ["--cases", case])
        if r.returncode != 0:
            sys.exit(f"make_refs failed:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")


def preload_file(plugin_dir, agent, out_dir):
    """Reproduce subagent skill preloading. With --agent the agent body (= the role playbook since the
    agent-body layout) is the system prompt, but the agent's `skills:` preloads (team-protocol, the
    MCP base such as blender-mcp) are NOT injected (verified 2026-12-02, lesson G-422), so append
    those SKILL.md bodies ourselves. `skills:` never names a role any more; a name without a
    SKILL.md is skipped."""
    name = agent.split(":")[-1]
    text = (Path(plugin_dir) / "agents" / f"{name}.md").read_text(encoding="utf-8")
    m = re.search(r"^skills:\s*\[(.*?)\]", text, re.M)
    skills = [s.strip() for s in m.group(1).split(",")] if m else []
    parts = []
    for s in skills:
        p = Path(plugin_dir) / "skills" / s / "SKILL.md"
        if p.exists():
            body = p.read_text(encoding="utf-8").replace("${CLAUDE_PLUGIN_ROOT}",
                                                         str(Path(plugin_dir).resolve()).replace("\\", "/"))
            parts.append(f"<preloaded-skill name=\"studio:{s}\">\n{body}\n</preloaded-skill>")
    out = Path(out_dir) / f"preload-{name}.md"
    out.write_text("\n\n".join(parts), encoding="utf-8")
    return out, skills


def build_command(claude, plugin_dir, case_cfg, prompt, budget, model, preload):
    # Run AS the studio agent with its preloaded playbooks, loading only the plugin under test:
    # user settings (other enabled plugins, user hooks) are excluded.
    return [claude, "-p", prompt,
            "--agent", case_cfg.get("agent", "studio:blender-mcp-artist"),
            "--append-system-prompt-file", str(preload),
            "--setting-sources", "project,local",
            "--plugin-dir", str(plugin_dir),
            "--model", model,
            "--max-turns", str(case_cfg["max_turns"]),
            "--max-budget-usd", str(budget),
            "--output-format", "stream-json", "--verbose",
            "--allowedTools", ",".join(ALLOWED_TOOLS.split()),
            "--strict-mcp-config", "--no-session-persistence"]


def prepare_workdir(case, case_cfg, blender, run_idx):
    wd = Path(tempfile.mkdtemp(prefix=f"artbench-{case}-{run_idx}-"))
    shutil.copytree(HERE / "out" / "inputs" / case, wd / "inputs")
    shutil.copy(HERE / "cases" / case / "brief.md", wd / "brief.md")
    (wd / "out").mkdir()
    if case_cfg.get("handoff"):   # case-specific handoff text (e.g. bake); low.blend is part of inputs/
        prompt = case_cfg["handoff"].format(case=case_cfg["name"], kind=case_cfg.get("kind", ""),
                                            blender=blender.replace("\\", "/"), budget=case_cfg["max_turns"])
    elif case_cfg.get("legacy_prompt"):
        prompt = case_cfg["prompt"].format(blender=blender.replace("\\", "/"), workdir=str(wd))
    else:
        prompt = HANDOFF.format(case=case_cfg["name"], kind=case_cfg.get("kind", ""),
                                blender=blender.replace("\\", "/"), budget=case_cfg["max_turns"])
    return wd, prompt


# An orchestrator-style handoff (orchestrator §3): goal, inputs, deliverable, AC, out of scope, budget.
# Tool-agnostic on purpose, so different plugin versions can be compared fairly.
HANDOFF = """Handoff (studio orchestrator -> blender-mcp-artist)
Goal: model the {case} ({kind}) from the reference views, matching its shape and size.
Inputs: ./brief.md (read first), ./inputs/ (front/side/top silhouettes + shaded views, a 3/4 view), ./inputs/dims.json.
Environment: headless Blender only: "{blender}" -b --factory-startup --python <script> (no live Blender / MCP).
Deliverable: out/candidate.blend with one mesh object `Candidate` (metres, Z up, front = -Y, origin at base centre,
transforms applied, within the brief's triangle budget) and out/preview.png.
Acceptance criteria:
- Per-view silhouette match against the input silhouettes (front, side, top) measured by a script: IoU >= 0.95 each,
  or the best result after 3 fix rounds; you opened the comparison overlay of the final round.
- Bbox matches dims.json within 2 %; manifold, no stray parts beyond what the brief allows.
- Technique fits the form (organic forms not built as unions of primitives, nor intersected silhouette extrusions).
- Shaded front and 3/4 renders read like the input shaded views: openings, sockets, ridges and inner forms present.
Out of scope: UVs, textures, LODs, export, rigging.
Access: the working directory, plus read/run the studio plugin's skills, references and scripts in @PLUGIN@.
Nothing else on disk.
Budget: <= {budget} tool calls. Return per team-protocol: the final per-view numbers and what is not verified."""


def parse_transcript(path, patterns):
    """Return (result_event, turns, violations). Scans tool_use inputs only (what the agent did)."""
    result, turns, viol = {}, 0, []
    regs = [re.compile(p, re.IGNORECASE) for p in patterns]
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "result":
            result = ev
        elif ev.get("type") == "assistant":
            turns += 1
            for blk in ev.get("message", {}).get("content", []):
                if isinstance(blk, dict) and blk.get("type") == "tool_use":
                    text = json.dumps(blk.get("input", {}), ensure_ascii=False)
                    text = text.replace("\\\\", "\\")
                    for rg in regs:
                        if rg.search(text):
                            viol.append({"pattern": rg.pattern, "tool": blk.get("name"),
                                         "snippet": text[:200]})
    return result, turns, viol


def grade(blender, case, cand, out_json):
    r = run_blender_script(blender, "grade.py",
                           ["--case", case, "--candidate", str(cand), "--out", str(out_json)])
    if out_json.exists():
        return json.loads(out_json.read_text(encoding="utf-8"))
    return {"total": 0.0, "error": "grader crashed: " + (r.stderr or r.stdout)[-500:]}


def grade_bake(blender, normal, high, out_json):
    a = ["--normal", str(normal), "--out", str(out_json)]
    if high and Path(high).exists():
        a += ["--high", str(high)]
    r = run_blender_script(blender, "grade_bake.py", a)
    if out_json.exists():
        return json.loads(out_json.read_text(encoding="utf-8"))
    return {"total": 0.0, "error": "bake grader crashed: " + (r.stderr or r.stdout)[-500:]}


def grade_retopo(blender, cand, out_json):
    r = run_blender_script(blender, "grade_retopo.py", ["--candidate", str(cand), "--out", str(out_json)])
    if out_json.exists():
        return json.loads(out_json.read_text(encoding="utf-8"))
    return {"total": 0.0, "error": "retopo grader crashed: " + (r.stderr or r.stdout)[-500:]}


def grade_suzanne_game(blender, cand, high, normal, out_json):
    a = ["--candidate", str(cand), "--out", str(out_json)]
    if high and Path(high).exists():
        a += ["--high", str(high)]
    if normal and Path(normal).exists():
        a += ["--normal", str(normal)]
    r = run_blender_script(blender, "grade_suzanne_game.py", a)
    if out_json.exists():
        return json.loads(out_json.read_text(encoding="utf-8"))
    return {"total": 0.0, "error": "suzanne_game grader crashed: " + (r.stderr or r.stdout)[-500:]}


def fmt(x, nd=3):
    return "-" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def write_summary(res_dir, rows, meta):
    L = [f"# Art bench {meta['timestamp']}", "",
         f"plugin: `{meta['plugin_dir']}`  model: {meta['model']}  runs/case: {meta['runs']}", "",
         "| case | run | total | iou f/s/t | chamfer | bbox err | tris | turns | cost $ | sec | note |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        c = r.get("score", {}).get("components", {})
        iou = "/".join(fmt(c.get(k), 2) for k in ("iou_front", "iou_side", "iou_top")) if c else "-"
        bb = fmt(max(c["bbox_rel_err"]), 3) if c.get("bbox_rel_err") else "-"
        note = "FORBIDDEN" if r["violations"] else (r["score"].get("error") or "")
        tris = c.get("tris", "-")
        if "mean_err_deg" in c:      # bake rows: normal-map angular error instead of mesh metrics
            note = note or f"bake mean err {c['mean_err_deg']:.2f} deg, p90 {c['p90_err_deg']:.1f}, >15deg {100 * c['pct_gt15']:.1f}%"
            tris = c.get("high", {}).get("tris", "-")
        if "relief" in c and "topology" in c:    # suzanne_game rows: geometry columns are nested, show the combined parts
            sc_, nm = r["score"].get("scores", {}), c.get("normal_map", {})
            lp = c["topology"].get("loops_per_feature", {})
            note = note or (f"geo {sc_.get('geometry')} topo {sc_.get('topology')} nmap {sc_.get('normal_map')} relief {sc_.get('relief')}; "
                            f"map err {nm.get('mean_err_deg')} deg, loops {lp.get('eye_L')}/{lp.get('eye_R')}/{lp.get('mouth')}")
            gc = c.get("geometry", {})
            c = gc
            tris = gc.get("tris", "-")
            bb = fmt(max(gc["bbox_rel_err"]), 3) if gc.get("bbox_rel_err") else "-"
            iou ="/".join(fmt(gc.get(k), 2) for k in ("iou_front", "iou_side", "iou_top"))
        if "quad_ratio" in c:        # retopo rows: topology metrics instead of mesh/silhouette metrics
            lp = c.get("loops_per_feature", {})
            note = note or (f"quads {100 * c['quad_ratio']:.0f}%, p95 {c.get('p95_dist_pct_diag')}%, loops eyeL/eyeR/mouth "
                            f"{lp.get('eye_L')}/{lp.get('eye_R')}/{lp.get('mouth')}, zone poles {c.get('zone_poles_excess')}")
            tris = c.get("faces", "-")
        L.append(f"| {r['case']} | {r['run']} | {fmt(r['total'])} | {iou} | {fmt(c.get('chamfer_norm'), 4)} "
                 f"| {bb} | {tris} | {r['turns']} | {fmt(r['cost_usd'], 2)} "
                 f"| {fmt(r['duration_s'], 0)} | {note[:80]} |")
    L += ["", "## Mean total per case", ""]
    by = {}
    for r in rows:
        by.setdefault(r["case"], []).append(r["total"])
    for k, v in by.items():
        L.append(f"- {k}: {sum(v) / len(v):.3f} (n={len(v)})")
    allv = [r["total"] for r in rows]
    if allv:
        L.append(f"- **overall mean: {sum(allv) / len(allv):.3f}**")
    (res_dir / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", nargs="+", default=None, help="default: all cases")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--plugin-dir", default=str(REPO / "plugins" / "studio"))
    ap.add_argument("--blender", default=None)
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--max-budget-usd", type=float, default=3.0, help="per run")
    ap.add_argument("--timeout", type=int, default=1800, help="seconds per run")
    ap.add_argument("--keep-workdirs", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    all_cases = sorted(p.name for p in (HERE / "cases").iterdir() if (p / "case.json").exists())
    cases = a.cases or all_cases
    for c in cases:
        if c not in all_cases:
            sys.exit(f"unknown case {c}; available: {all_cases}")
    blender = find_blender(a.blender)
    claude = os.environ.get("CLAUDE_BIN") or shutil.which("claude") or "claude"
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    res_dir = HERE / "results" / ts
    if not a.dry_run:
        res_dir.mkdir(parents=True)
    rows = []

    for case in cases:
        cfg = json.loads((HERE / "cases" / case / "case.json").read_text(encoding="utf-8"))
        ensure_inputs(blender, case, cfg)
        for run in range(1, a.runs + 1):
            wd, prompt = prepare_workdir(case, cfg, blender, run)
            prompt = prompt.replace("@PLUGIN@", str(Path(a.plugin_dir).resolve()).replace("\\", "/"))
            preload, _ = preload_file(a.plugin_dir, cfg.get("agent", "studio:blender-mcp-artist"), wd.parent)
            cmd = build_command(claude, a.plugin_dir, cfg, prompt, a.max_budget_usd, a.model, preload)
            if a.dry_run:
                print(f"\n[dry-run] {case} run {run}\n  workdir: {wd}\n  files: {sorted(p.name for p in wd.iterdir())}"
                      f"\n  inputs: {sorted(p.name for p in (wd / 'inputs').iterdir())}\n  cwd: {wd}")
                print("  cmd: " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
                continue
            print(f"[run] {case} #{run} in {wd}")
            transcript = res_dir / f"{case}-{run}.transcript.jsonl"
            t0 = time.time()
            timed_out = False
            try:
                with open(transcript, "w", encoding="utf-8") as fo:
                    subprocess.run(cmd, cwd=wd, stdin=subprocess.DEVNULL, stdout=fo,
                                   stderr=subprocess.STDOUT, timeout=a.timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
            dur = time.time() - t0
            result, turns, viol = parse_transcript(transcript, cfg["forbidden_patterns"])
            cand = wd / "out" / "candidate.blend"
            score_json = res_dir / f"{case}-{run}.score.json"
            if cfg.get("grader") == "bake":
                normal, high = wd / "out" / "normal.png", wd / "out" / "high.blend"
                if normal.exists():
                    score = grade_bake(blender, normal, high, score_json)
                    shutil.copy(normal, res_dir / f"{case}-{run}.normal.png")
                else:
                    score = {"total": 0.0, "error": "no out/normal.png produced"}
                if high.exists():
                    shutil.copy(high, res_dir / f"{case}-{run}.high.blend")
                elif not score.get("error"):
                    score["error"] = "no out/high.blend"
            elif cfg.get("grader") == "suzanne_game":
                if cand.exists():
                    score = grade_suzanne_game(blender, cand, wd / "out" / "high.blend", wd / "out" / "normal.png", score_json)
                    for nm in ("candidate.blend", "high.blend", "normal.png"):
                        if (wd / "out" / nm).exists():
                            shutil.copy(wd / "out" / nm, res_dir / f"{case}-{run}.{nm}")
                else:
                    score = {"total": 0.0, "error": "no out/candidate.blend produced"}
            elif cfg.get("grader") == "retopo":
                rt = wd / "out" / "retopo.blend"
                if rt.exists():
                    score = grade_retopo(blender, rt, score_json)
                    shutil.copy(rt, res_dir / f"{case}-{run}.retopo.blend")
                else:
                    score = {"total": 0.0, "error": "no out/retopo.blend produced"}
            elif cand.exists():
                score = grade(blender, case, cand, score_json)
                shutil.copy(cand, res_dir / f"{case}-{run}.candidate.blend")
            else:
                score = {"total": 0.0, "error": "no out/candidate.blend produced"}
            if (wd / "out" / "preview.png").exists():
                shutil.copy(wd / "out" / "preview.png", res_dir / f"{case}-{run}.preview.png")
            total = 0.0 if viol else float(score.get("total", 0.0))
            row = {"case": case, "run": run, "total": total, "raw_total": score.get("total", 0.0),
                   "violations": viol, "score": score, "turns": result.get("num_turns", turns),
                   "cost_usd": result.get("total_cost_usd"), "duration_s": dur,
                   "agent_is_error": result.get("is_error"), "agent_subtype": result.get("subtype"),
                   "timed_out": timed_out, "max_turns": cfg["max_turns"],
                   "tri_budget": cfg["tri_budget"]}
            (res_dir / f"{case}-{run}.json").write_text(json.dumps(row, indent=2), encoding="utf-8")
            rows.append(row)
            print(f"      total={total:.3f} turns={row['turns']} cost={row['cost_usd']} violations={len(viol)}")
            if not a.keep_workdirs:
                shutil.rmtree(wd, ignore_errors=True)

    if not a.dry_run:
        meta = {"timestamp": ts, "plugin_dir": a.plugin_dir, "model": a.model, "runs": a.runs}
        write_summary(res_dir, rows, meta)
        print(f"\nresults: {res_dir}\\summary.md")


if __name__ == "__main__":
    main()
