#!/usr/bin/env python3
"""Rig bench runner (system Python, runs OUTSIDE Blender). Adapted from tests/art_bench/run_bench.py (imported, not copied:
find_blender, preload_file, build_command, parse_transcript, fmt).

For each case/run: fresh temp workdir with inputs + brief, run the studio rigger-animator headless via `claude -p
--agent studio:blender-mcp-animator` (its skills preloaded, only the plugin under test loaded), grade out/rig.blend +
out/game_skeleton.fbx with grade_rig.py, scan the transcript for forbidden patterns, and ALWAYS produce visuals:
if the agent did not deliver out/shot.png / out/poses.gif they are made here with rig_capture.py (GUI Blender in its
own process, never the owner's). results/<timestamp>/ gets <case>-<run>.json/.score.json/.transcript.jsonl, the rig,
fbx, report.md, shot.png/poses.gif (agent's own as -agent.*, fallback as plain), summary.md and sheet.png.

REAL RUNS COST MONEY (see README). Use --dry-run to only prepare workdirs and print commands.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "tests" / "art_bench"))
import run_bench as ab  # noqa: E402  (art bench harness: reused, not modified)

GROUPS = ["structure", "ux", "zero_rest", "skin", "deform", "export"]
C_EXTRA = ["fist", "eyes", "jaw", "correctives", "twist"]      # extra groups of case C (grade_rig_c.py)


def run_blender_script(blender, script, script_args, timeout=1200):
    cmd = [blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(HERE / script), "--", *script_args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=HERE)


def ensure_inputs(blender, case, cfg):
    d = HERE / "out" / "inputs" / case
    if not (d / cfg.get("input_blend", "human.blend")).exists():
        print(f"[prep] building inputs for {case} ...")
        r = run_blender_script(blender, "make_input.py", ["--out", str(d), "--case", case])
        if r.returncode != 0:
            sys.exit(f"make_input failed:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")


def prepare_workdir(case, cfg, blender, run_idx):
    wd = Path(tempfile.mkdtemp(prefix=f"rigbench-{case}-{run_idx}-"))
    shutil.copytree(HERE / "out" / "inputs" / case, wd / "inputs", ignore=shutil.ignore_patterns("sources.txt", "reference_joints.json"))
    shutil.copy(HERE / "cases" / case / "brief.md", wd / "brief.md")
    (wd / "out").mkdir()
    text = (HERE / "cases" / case / "handoff.md").read_text(encoding="utf-8")
    prompt = text.replace("{blender}", blender.replace("\\", "/")).replace("{budget}", str(cfg["max_turns"]))
    return wd, prompt


def grade(blender, cfg, wd, out_json):
    out = wd / "out"
    args = ["--blend", str(out / "rig.blend"), "--out", str(out_json), "--height", str(cfg.get("height_m", 1.8265))]
    if (out / "game_skeleton.fbx").exists():
        args += ["--fbx", str(out / "game_skeleton.fbx")]
    # case C (realistic_human) has its own grader (grade_rig_c.py: shared parts imported from grade_rig.py + face/fingers)
    r = run_blender_script(blender, cfg.get("grader_script", "grade_rig.py"), args)
    if out_json.exists():
        return json.loads(out_json.read_text(encoding="utf-8"))
    return {"total": 0.0, "error": "grader crashed: " + (r.stderr or r.stdout)[-600:]}


def gui_wrapper(blender, folder):
    """rig_capture.py builds its own command line; this wrapper adds --enable-autoexec so the Rigify rig UI script runs
    (otherwise the 'automatic execution disabled' popup covers the viewport and the rig panel is empty)."""
    folder.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        w = folder / "blender_gui.cmd"
        w.write_text(f'@echo off\r\n"{blender}" --enable-autoexec %*\r\n', encoding="utf-8")
    else:
        w = folder / "blender_gui.sh"
        w.write_text(f'#!/bin/sh\nexec "{blender}" --enable-autoexec "$@"\n', encoding="utf-8")
        w.chmod(0o755)
    return str(w)


def capture(blender, plugin_dir, rig_blend, out_dir, frames=12, case_c=False):
    """Fallback evidence: key stress poses on a copy of the rig, then GUI capture (shot.png + rig.gif).
    Case C keys fist / jaw open / eyes look-around instead (make_capture_c.py, action QA_C)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    scripts = Path(plugin_dir) / "skills" / "blender-mcp" / "scripts"
    cap_blend = out_dir / "capture.blend"
    if case_c:
        r = run_blender_script(blender, "make_capture_c.py", ["--blend", str(rig_blend), "--out", str(cap_blend)])
    else:
        r = run_blender_script(blender, "make_capture_blend.py",
                               ["--blend", str(rig_blend), "--out", str(cap_blend), "--scripts", str(scripts)])
    if not cap_blend.exists():
        return {"error": "capture blend failed: " + (r.stdout + r.stderr)[-400:]}
    wrapper = gui_wrapper(blender, out_dir / "_wrapper")
    cmd = [sys.executable, str(scripts / "rig_capture.py"), "--blender", wrapper, "--blend", str(cap_blend),
           "--armature", "RIG_Human", "--action", "QA_C" if case_c else "QA_Stress", "--out", str(out_dir), "--frames", str(frames),
           "--shot", "shot", "--front", "--gif", str(out_dir / "poses.gif")]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if case_c:   # close-ups: face (jaw, eyes) and left hand (fist) are unreadable in the full-body shot
        for tag, focus, size, front in (("face", "ORG-head,ORG-jaw", "0.32", True), ("hand", "ORG-hand.L", "0.3", False)):
            sub = out_dir / tag
            c2 = [sys.executable, str(scripts / "rig_capture.py"), "--blender", wrapper, "--blend", str(cap_blend),
                  "--armature", "RIG_Human", "--action", "QA_C", "--out", str(sub), "--frames", str(frames),
                  "--shot", "shot", "--focus", focus, "--focus-size", size, "--gif", str(out_dir / f"{tag}.gif")]
            gif = out_dir / f"{tag}.gif"
            for _ in range(2):   # GUI capture is flaky now and then (tiny window -> black 2 KB gif): retry once
                subprocess.run(c2 + (["--front"] if front else []), capture_output=True, text=True, timeout=900)
                if gif.exists() and gif.stat().st_size > 50_000:
                    break
    return {"ok": (out_dir / "shot.png").exists(), "log": (r.stdout + r.stderr)[-300:]}


def fmt(x, nd=3):
    return "-" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def make_sheet(res_dir, rows):
    """One row per run: input front view | the rig shot | numbers. Needs Pillow."""
    try:
        from PIL import Image, ImageDraw
        import contact_sheet as cs
    except ImportError:
        return None
    cell_w, cell_h = 640, 360
    H = len(rows) * (cell_h + 90) + 10
    sheet = Image.new("RGB", (2 * cell_w + 30, H), (245, 245, 245))
    dr = ImageDraw.Draw(sheet)
    y = 10
    for r in rows:
        front = HERE / "out" / "inputs" / r["case"] / "front.png"
        shot = next((p for p in (res_dir / f"{r['case']}-{r['run']}.shot.png", res_dir / f"{r['case']}-{r['run']}.shot-agent.png") if p.exists()), None)
        x = 10
        for i, p in enumerate((front, shot)):
            if p and p.exists():
                im = Image.open(p).convert("RGB")
                im.thumbnail((cell_h if i == 0 else cell_w, cell_h))
            else:
                im = cs.blank("no image")
            sheet.paste(im, (x, y))
            x += (cell_h if i == 0 else cell_w) + 10
        sc = r["score"].get("scores", {})
        dr.text((10, y + cell_h + 6), f"{r['case']} #{r['run']}  total {r['total']:.3f}" + ("  FORBIDDEN" if r["violations"] else ""), fill=(0, 0, 0), font=cs.font(20))
        dr.text((10, y + cell_h + 34), "  ".join(f"{k} {sc.get(k, 0):.2f}" for k in GROUPS + (C_EXTRA if "fist" in sc else [])), fill=(40, 40, 40), font=cs.font(16))
        y += cell_h + 90
    out = res_dir / "sheet.png"
    sheet.save(out)
    return out


def write_summary(res_dir, rows, meta):
    L = [f"# Rig bench {meta['timestamp']}", "",
         f"plugin: `{meta['plugin_dir']}`  model: {meta['model']}  runs/case: {meta['runs']}", "",
         "| case | run | total | " + " | ".join(GROUPS) + " | turns | cost $ | sec | note |",
         "|---|---|---|" + "---|" * len(GROUPS) + "---|---|---|---|"]
    for r in rows:
        sc = r["score"].get("scores", {})
        note = "FORBIDDEN" if r["violations"] else (r["score"].get("error") or "")
        if "fist" in sc:        # case C: show the face/hands sub-scores in the note
            note = (note + " " if note else "") + " ".join(f"{k} {sc[k]:.2f}" for k in C_EXTRA)
        L.append(f"| {r['case']} | {r['run']} | {fmt(r['total'])} | " + " | ".join(fmt(sc.get(k), 2) for k in GROUPS) +
                 f" | {r['turns']} | {fmt(r['cost_usd'], 2)} | {fmt(r['duration_s'], 0)} | {note[:90]} |")
    L += ["", "## Mean total per case", ""]
    by = {}
    for r in rows:
        by.setdefault(r["case"], []).append(r["total"])
    for k, v in by.items():
        L.append(f"- {k}: {sum(v) / len(v):.3f} (n={len(v)})")
    allv = [r["total"] for r in rows]
    if allv:
        L.append(f"- **overall mean: {sum(allv) / len(allv):.3f}**")
    L += ["", "Visuals: `sheet.png` (input front view | rig screenshot), per run `<case>-<run>.shot.png` / `.poses.gif`."]
    (res_dir / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", nargs="+", default=None, help="default: all cases")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--plugin-dir", default=str(REPO / "plugins" / "studio"))
    ap.add_argument("--blender", default=None)
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--max-budget-usd", type=float, default=4.0, help="per run")
    ap.add_argument("--timeout", type=int, default=2400, help="seconds per run")
    ap.add_argument("--keep-workdirs", action="store_true")
    ap.add_argument("--no-capture", action="store_true", help="skip the fallback rig_capture.py visuals")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    all_cases = sorted(p.name for p in (HERE / "cases").iterdir() if (p / "case.json").exists())
    cases = a.cases or all_cases
    for c in cases:
        if c not in all_cases:
            sys.exit(f"unknown case {c}; available: {all_cases}")
    blender = ab.find_blender(a.blender)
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
            agent = cfg.get("agent", "studio:blender-mcp-animator")
            preload, skills = ab.preload_file(a.plugin_dir, agent, wd.parent)
            cmd = ab.build_command(claude, a.plugin_dir, cfg, prompt, a.max_budget_usd, a.model, preload)
            if a.dry_run:
                print(f"\n[dry-run] {case} run {run}\n  workdir: {wd}\n  files: {sorted(p.name for p in wd.iterdir())}"
                      f"\n  inputs: {sorted(p.name for p in (wd / 'inputs').iterdir())}\n  preloaded skills: {skills}\n  cwd: {wd}")
                print("  cmd: " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
                continue
            print(f"[run] {case} #{run} in {wd}")
            transcript = res_dir / f"{case}-{run}.transcript.jsonl"
            t0 = time.time()
            timed_out = False
            try:
                with open(transcript, "w", encoding="utf-8") as fo:
                    subprocess.run(cmd, cwd=wd, stdin=subprocess.DEVNULL, stdout=fo, stderr=subprocess.STDOUT, timeout=a.timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
            dur = time.time() - t0
            result, turns, viol = ab.parse_transcript(transcript, cfg["forbidden_patterns"])
            out = wd / "out"
            score_json = res_dir / f"{case}-{run}.score.json"
            if (out / "rig.blend").exists():
                score = grade(blender, cfg, wd, score_json)
                shutil.copy(out / "rig.blend", res_dir / f"{case}-{run}.rig.blend")
            else:
                score = {"total": 0.0, "error": "no out/rig.blend produced"}
            for f in ("game_skeleton.fbx", "report.md"):
                if (out / f).exists():
                    shutil.copy(out / f, res_dir / f"{case}-{run}.{f}")
            for f in ("shot.png", "poses.gif"):
                if (out / f).exists():
                    shutil.copy(out / f, res_dir / f"{case}-{run}.{f.split('.')[0]}-agent.{f.split('.')[1]}")
            visuals = {}
            if (out / "rig.blend").exists() and not a.no_capture:
                need = [f for f in ("shot.png", "poses.gif") if not (out / f).exists()]
                if cfg.get("grader") == "rig_c":   # always our own capture: same poses + face/hand close-ups per run
                    need = ["shot.png", "poses.gif", "face.gif", "hand.gif"]
                if need:
                    cap = capture(blender, a.plugin_dir, out / "rig.blend", wd / "capture", case_c=cfg.get("grader") == "rig_c")
                    visuals = {"fallback_capture": cap.get("ok", False), "log": cap.get("log") or cap.get("error")}
                    for f in need:
                        src = wd / "capture" / f
                        if src.exists():
                            shutil.copy(src, res_dir / f"{case}-{run}.{f}")
                else:
                    for f in ("shot.png", "poses.gif"):
                        shutil.copy(out / f, res_dir / f"{case}-{run}.{f}")
            total = 0.0 if viol else float(score.get("total", 0.0))
            row = {"case": case, "run": run, "total": total, "raw_total": score.get("total", 0.0), "violations": viol,
                   "score": score, "turns": result.get("num_turns", turns), "cost_usd": result.get("total_cost_usd"),
                   "duration_s": dur, "agent_is_error": result.get("is_error"), "agent_subtype": result.get("subtype"),
                   "timed_out": timed_out, "max_turns": cfg["max_turns"], "visuals": visuals,
                   "agent_made_visuals": [f for f in ("shot.png", "poses.gif") if (out / f).exists() and not visuals]}
            (res_dir / f"{case}-{run}.json").write_text(json.dumps(row, indent=2), encoding="utf-8")
            rows.append(row)
            print(f"      total={total:.3f} turns={row['turns']} cost={row['cost_usd']} violations={len(viol)}")
            if not a.keep_workdirs:
                shutil.rmtree(wd, ignore_errors=True)

    if not a.dry_run:
        meta = {"timestamp": ts, "plugin_dir": a.plugin_dir, "model": a.model, "runs": a.runs}
        write_summary(res_dir, rows, meta)
        sheet = make_sheet(res_dir, rows)
        print(f"\nresults: {res_dir}\\summary.md" + (f"  sheet: {sheet}" if sheet else ""))


if __name__ == "__main__":
    main()
