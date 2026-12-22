#!/usr/bin/env python3
"""A/B runner: the same studio subagent tasks against two plugin copies (arms), graded from stream-json.

Usage:
  python tests/ab/run_ab.py --arm base=<plugin dir> --arm agentbody=<plugin dir> --out <dir>
         [--runs 2] [--parallel 2] [--timeout 240] [--only id,id] [--model opus]
  python tests/ab/run_ab.py --smoke --arm ... --out <dir>     # init counts + one routing case per arm
  python tests/ab/run_ab.py --grade --out <dir>               # re-grade saved transcripts only

Each run gets a fresh copy of tests/sandbox under <out>/ws/ (git init + base commit, then the task's
fixture overlay as uncommitted changes), so nothing is written into the repo. Grading uses only the
subagent's own events (parent_tool_use_id = the main thread's Agent call), the Agent result, and the
files it left under .team/. Markers are regexes from ab_tasks.json; refs = reference files the
playbook maps to the task, counted when the subagent Read a path ending in that name.
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SANDBOX = os.path.join(ROOT, "tests", "sandbox")
ALLOWED = ("Agent,Skill,Read,Glob,Grep,Write,Edit,Bash(git *),Bash(ls *),Bash(mkdir *),Bash(python *),"
           "PowerShell(git *),PowerShell(python *)")
SMOKE = {"id": "smoke-review-route", "role": "code-reviewer", "fixture": "cr1",
         "prompt": "studio team: review server/Casino.Api/Program.cs for bugs and readability before I merge it."}


def make_ws(ws, fixture):
    if os.path.exists(ws):
        shutil.rmtree(ws)
    shutil.copytree(SANDBOX, ws, ignore=shutil.ignore_patterns(".team", "bin", "obj", "Library", "Temp"))
    git = ["git", "-c", "user.name=ab", "-c", "user.email=ab@example.invalid", "-c", "core.autocrlf=false"]
    subprocess.run(git + ["init", "-q"], cwd=ws, check=True)
    subprocess.run(git + ["add", "-A"], cwd=ws, check=True)
    subprocess.run(git + ["commit", "-qm", "base"], cwd=ws, check=True)
    if fixture:
        src = os.path.join(HERE, "fixtures", fixture)
        shutil.copytree(src, ws, dirs_exist_ok=True)


def run_claude(prompt, plugin, ws, transcript, timeout, model, stop_on_spawn=False):
    cmd = ["claude", "-p", prompt, "--plugin-dir", plugin, "--output-format", "stream-json", "--verbose",
           "--model", model, "--max-turns", "8", "--allowedTools", ALLOWED]
    t0 = time.time()
    timed_out = False
    with open(transcript, "w", encoding="utf-8") as out:
        proc = subprocess.Popen(cmd, cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, encoding="utf-8", errors="replace")
        timer = threading.Timer(timeout, proc.kill)
        timer.start()
        try:
            for line in proc.stdout:
                out.write(line)
                if stop_on_spawn and '"name":"Agent"' in line.replace(" ", "") and '"parent_tool_use_id":null' in line.replace(" ", ""):
                    break
        finally:
            timer.cancel()
            if proc.poll() is None:
                timed_out = not stop_on_spawn and time.time() - t0 >= timeout - 1
                proc.kill()
    return round(time.time() - t0, 1), timed_out


def parse(transcript):
    info = {"skills": None, "agents": None, "plugin_errors": None, "spawned": [], "main_skills": [],
            "duration": None, "cost": None, "sub_text": [], "reads": [], "touches": [], "writes": [], "result": "", "sub_tools": 0}
    agent_ids = set()
    with open(transcript, encoding="utf-8") as f:
        events = [json.loads(l) for l in f if l.strip().startswith("{")]
    for ev in events:
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            info["skills"] = sum(1 for s in ev.get("skills", []) if str(s).startswith("studio:"))
            info["agents"] = sum(1 for a in ev.get("agents", []) if str(a).startswith("studio:"))
            info["plugin_errors"] = ev.get("plugin_errors")
        if ev.get("type") == "result":
            info["result"] = str(ev.get("result") or "")
            info["duration"] = round((ev.get("duration_ms") or 0) / 1000, 1)
            info["cost"] = ev.get("total_cost_usd")
        msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
        content = msg.get("content") if isinstance(msg.get("content"), list) else []
        parent = ev.get("parent_tool_use_id")
        if ev.get("type") == "assistant" and not parent:
            for b in content:
                if b.get("type") == "tool_use" and b.get("name") in ("Agent", "Task"):
                    agent_ids.add(b.get("id"))
                    info["spawned"].append(b.get("input", {}).get("subagent_type", ""))
                if b.get("type") == "tool_use" and b.get("name") == "Skill":
                    info["main_skills"].append(b.get("input", {}).get("skill", ""))
        if ev.get("type") == "user" and not parent:
            for b in content:  # the Agent result = the subagent's final report
                if b.get("type") == "tool_result" and b.get("tool_use_id") in agent_ids:
                    c = b.get("content")
                    info["sub_text"].append(json.dumps(c, ensure_ascii=False) if not isinstance(c, str) else c)
        if parent and parent in agent_ids and ev.get("type") == "assistant":
            for b in content:
                if b.get("type") == "text":
                    info["sub_text"].append(b.get("text", ""))
                elif b.get("type") == "tool_use":
                    info["sub_tools"] += 1
                    inp = b.get("input", {})
                    if b.get("name") == "Read":
                        info["reads"].append(inp.get("file_path", ""))
                    if b.get("name") in ("Grep", "Glob", "Bash", "PowerShell"):  # partial reads, lookups
                        info["touches"].append(" ".join(str(inp.get(k, "")) for k in
                                                        ("path", "pattern", "glob", "command")))
                    if b.get("name") in ("Write", "Edit"):
                        info["writes"].append(inp.get("file_path", ""))
                        info["sub_text"].append(inp.get("file_path", "") + "\n" +
                                                (inp.get("content") or inp.get("new_string") or ""))
    return info


def team_files(ws):
    out = []
    d = os.path.join(ws, ".team")
    for dp, _, fns in os.walk(d):
        for fn in fns:
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, ws).replace("\\", "/")
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    out.append(rel + "\n" + f.read())
            except OSError:
                pass
    return out


def grade(task, info, files):
    text = "\n".join(info["sub_text"] + files)
    marks = {k: bool(re.search(rx, text)) for k, rx in task.get("markers", {}).items()}
    reads = [r.replace("\\", "/") for r in info["reads"]]
    refs = {r: any(p.endswith("/" + r) for p in reads) for r in task.get("refs", [])}
    touched = {r: refs[r] or any(r in x.replace("\\", "/") for x in info["touches"]) for r in refs}
    return marks, refs, touched


def job(task, arm, plugin, n, a):
    tag = f"{arm}-{task['id']}-r{n}"
    ws = os.path.join(a.out, "ws", tag)
    tr = os.path.join(a.out, "transcripts", tag + ".jsonl")
    done = os.path.isfile(tr) and '"type":"result"' in open(tr, encoding="utf-8").read().replace(" ", "")
    if not a.grade and not (done and not a.rerun):  # finished transcripts are kept (resume)
        make_ws(ws, task.get("fixture"))
        secs, timed_out = run_claude(task["prompt"], plugin, ws, tr, a.timeout, a.model, stop_on_spawn=a.smoke)
    else:
        secs, timed_out = None, None
    info = parse(tr)
    marks, refs, touched = grade(task, info, team_files(ws) if os.path.isdir(ws) else [])
    rec = {"tag": tag, "task": task["id"], "role": task["role"], "arm": arm, "run": n,
           "secs": secs if secs is not None else info["duration"], "cost_usd": info["cost"],
           "timed_out": timed_out, "init_skills": info["skills"], "init_agents": info["agents"],
           "plugin_errors": info["plugin_errors"], "spawned": info["spawned"],
           "spawned_ok": f"studio:{task['role']}" in info["spawned"],
           "playbook_in_main": [s for s in info["main_skills"] if s.split(":")[-1] == task["role"]],
           "sub_tools": info["sub_tools"], "writes": info["writes"], "markers": marks, "refs": refs, "refs_touched": touched,
           "reads": info["reads"]}
    print(f"{tag}: spawned={rec['spawned_ok']} markers={sum(marks.values())}/{len(marks)} "
          f"refs={sum(refs.values())}/{len(refs)} touched={sum(touched.values())} secs={secs} timeout={timed_out} "
          f"init={info['skills']}/{info['agents']}", flush=True)
    return rec


def summarize(recs, out):
    rows = {}
    for r in recs:
        k = (r["role"], r["arm"])
        s = rows.setdefault(k, {"m": 0, "mn": 0, "r": 0, "rn": 0, "t": 0, "runs": 0, "spawn": 0, "to": 0})
        s["t"] += sum(r["refs_touched"].values())
        s["runs"] += 1
        s["spawn"] += r["spawned_ok"]
        s["to"] += bool(r["timed_out"])
        s["m"] += sum(r["markers"].values())
        s["mn"] += len(r["markers"])
        s["r"] += sum(r["refs"].values())
        s["rn"] += len(r["refs"])
    lines = ["| role | arm | runs | spawned | timeouts | markers | refs Read | refs Read or grepped |",
             "|---|---|---|---|---|---|---|---|"]
    for (role, arm), s in sorted(rows.items()):
        lines.append(f"| {role} | {arm} | {s['runs']} | {s['spawn']} | {s['to']} | "
                     f"{s['m']}/{s['mn']} ({100 * s['m'] // max(1, s['mn'])}%) | "
                     f"{s['r']}/{s['rn']} ({100 * s['r'] // max(1, s['rn'])}%) | "
                     f"{s['t']}/{s['rn']} ({100 * s['t'] // max(1, s['rn'])}%) |")
    tot = {}
    for r in recs:
        t = tot.setdefault(r["arm"], [0, 0, 0, 0, 0])
        t[4] += sum(r["refs_touched"].values())
        t[0] += sum(r["markers"].values()); t[1] += len(r["markers"])
        t[2] += sum(r["refs"].values()); t[3] += len(r["refs"])
    for arm, t in sorted(tot.items()):
        lines.append(f"| ALL | {arm} | | | | {t[0]}/{t[1]} ({100 * t[0] // max(1, t[1])}%) | "
                     f"{t[2]}/{t[3]} ({100 * t[2] // max(1, t[3])}%) | {t[4]}/{t[3]} ({100 * t[4] // max(1, t[3])}%) |")
    # per-marker breakdown
    lines += ["", "| task | marker | " + " | ".join(sorted(tot)) + " |", "|---|---|" + "---|" * len(tot)]
    per = {}
    for r in recs:
        for k, v in list(r["markers"].items()) + [("ref:" + k, v) for k, v in r["refs"].items()]:
            per.setdefault((r["task"], k), {}).setdefault(r["arm"], []).append(v)
    for (task, k), arms in sorted(per.items()):
        lines.append(f"| {task} | {k} | " + " | ".join(
            f"{sum(arms.get(a, []))}/{len(arms.get(a, []))}" for a in sorted(tot)) + " |")
    text = "\n".join(lines)
    with open(os.path.join(out, "summary.md"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(text)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", action="append", default=[], help="name=plugin dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tasks", default=os.path.join(HERE, "ab_tasks.json"))
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--parallel", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--model", default="opus")
    ap.add_argument("--only", default="")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--grade", action="store_true")
    ap.add_argument("--rerun", action="store_true", help="rerun jobs that already have a finished transcript")
    a = ap.parse_args()
    a.timeout = min(a.timeout, 240)
    os.makedirs(os.path.join(a.out, "transcripts"), exist_ok=True)
    with open(a.tasks, encoding="utf-8") as f:
        tasks = json.load(f)["tasks"]
    if a.only:
        tasks = [t for t in tasks if t["id"] in a.only.split(",")]
    if a.smoke:
        tasks, a.runs = [SMOKE], 1
    arms = dict(x.split("=", 1) for x in a.arm)
    if a.grade and not arms:
        arms = {t.split("-")[0]: "" for t in os.listdir(os.path.join(a.out, "transcripts"))}
    jobs = [(t, arm, arms[arm], n) for n in range(1, a.runs + 1) for t in tasks for arm in arms]
    if a.grade:
        jobs = [j for j in jobs if os.path.isfile(os.path.join(a.out, "transcripts",
                                                               f"{j[1]}-{j[0]['id']}-r{j[3]}.jsonl"))]
    with cf.ThreadPoolExecutor(max_workers=max(1, min(a.parallel, 2))) as ex:
        futs = [ex.submit(job, *j, a) for j in jobs]
        recs = []
        for f in futs:
            try:
                recs.append(f.result())
            except Exception as e:  # one broken transcript must not cancel the other runs
                print(f"job failed: {e!r}", flush=True)
    with open(os.path.join(a.out, "results.json"), "w", encoding="utf-8") as f:
        json.dump(recs, f, indent=1, ensure_ascii=False)
    if not a.smoke:
        summarize(recs, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
