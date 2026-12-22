#!/usr/bin/env python3
"""Routing/trigger test: does a natural request reach the right studio AGENT (and only when it should)?

Usage: python tests/run_triggers.py [--cases tests/trigger_cases.json] [--jobs 4] [--only id1,id2]
                                    [--model opus] [--timeout 240] [--runs 1] [--runs-weak N]
                                    [--plugin DIR] [--out triggers.json] [--resume]
  Each finished trial is appended to <out>.partial.jsonl at once; --resume continues a killed run from it.
  --runs N       repeats per case (default 1); --runs-weak N repeats for the weak kinds
                 (implicit = no word studio/команд/студи, negative, near-miss ids "nm-"), default = --runs.
                 Repeats show flaky routing: a case that routes right 80 % of the time passes 3/3 half the time.
  --plugin DIR   plugin folder to test (default plugins/studio): A/B a snapshot against a variant.
                 Run the arms at the same time (one process per arm, own --out), not one after another.
  --kinds a,b    only these kinds: explicit, implicit, near-miss, negative.
  --work DIR     where the sandbox copies live (default <temp>/studio_triggers).
       python tests/run_triggers.py --merge full.json patch.json   (re-print stats; patch cases replace by id)
For each case runs `claude -p <prompt> --plugin-dir <plugin> --output-format stream-json` in a fresh
copy of tests/sandbox, with no MCP servers (never touches a live Unity/Blender) and no auto memory,
and watches the main thread's tool calls until the first Agent call (or the end):
  - positive case (`expect` = roles): PASS only if the first Agent call spawns studio:<role> with
    <role> in `expect`. A main-thread Skill call to a role playbook (studio:<role> skill) is NOT a
    route: it loads the playbook into the main context instead of delegating. It is recorded
    (`playbook_in_main`) and the run keeps watching for an Agent call. Orchestrator/shared/
    workflow skills are skipped as before.
  - negative case (`expect` = []): PASS if no studio:* agent is spawned.
Results: tests/out/triggers.json + summary on stdout. The same cases as a `claude plugin eval`
suite: python tests/make_evals.py (writes plugins/studio/evals/triggers/).
"""
import json
import math
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugins", "studio")
SANDBOX = os.path.join(ROOT, "tests", "sandbox")
OUT = os.path.join(ROOT, "tests", "out")
# skills that never count as a route (they lead to a later Agent call or are shared knowledge)
NON_ROUTING_SKILLS = {"orchestrator", "team-protocol", "stack-unity", "stack-dotnet", "domain-igaming",
                      "domain-f2p-liveops", "domain-multiplayer", "domain-pc-console", "unity-performance",
                      "blender-mcp", "mcp-live-apps"}
HELPER_AGENTS = {"web-fetch", "Explore"}  # the main thread's own lookups: keep watching for the real route


def role_names(plugin=PLUGIN):
    return {f[:-3] for f in os.listdir(os.path.join(plugin, "agents")) if f.endswith(".md")}


def kind(case):
    """explicit / implicit / negative / near-miss (same 'explicit' test as tests/make_evals.py)."""
    if not case["expect"]:
        return "negative"
    if case["id"].startswith("nm-"):
        return "near-miss"
    p = case["prompt"].lower()
    return "explicit" if any(w in p for w in ("studio", "команд", "студи")) else "implicit"


def wilson(k, n, z=1.96):
    """95 % Wilson interval for k successes of n, in percent."""
    if not n:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(100 * max(0.0, c - h), 1), round(100 * min(1.0, c + h), 1)


def fresh_sandbox(slot):
    """Clean copy of tests/sandbox in `slot`: no trial sees files that an earlier trial wrote."""
    shutil.rmtree(slot, ignore_errors=True)
    shutil.copytree(SANDBOX, slot, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".team"))
    left = {os.path.relpath(os.path.join(d, f), slot) for d, _, fs in os.walk(slot) for f in fs}
    want = {os.path.relpath(os.path.join(d, f), SANDBOX) for d, _, fs in os.walk(SANDBOX) for f in fs
            if ".team" not in os.path.relpath(d, SANDBOX).split(os.sep)}
    if left != want:
        raise RuntimeError(f"sandbox {slot} is not clean: {sorted(left ^ want)[:5]}")


def run_case(case, timeout=240, model=None, plugin=PLUGIN, cwd=SANDBOX):
    cmd = ["claude", "-p", case["prompt"], "--plugin-dir", plugin, "--output-format", "stream-json",
           "--verbose", "--max-turns", "10", "--strict-mcp-config", "--no-session-persistence", "--allowedTools",
           "Agent,Skill,Read,Glob,Grep,Write,Edit,Bash(python *),PowerShell(python *),Bash(ls *),Bash(mkdir *)"]
    if model:
        cmd += ["--model", model]
    roles = role_names(plugin)
    t0 = time.time()
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, encoding="utf-8", errors="replace",
                            env={**os.environ, "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"})
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    routed, trail, plugin_ok, playbooks, timed_out, final = None, [], None, [], False, ""
    end = None  # subtype of the result event: success / error_max_turns / an API or limit error
    try:
        for line in proc.stdout:
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("type") == "system" and ev.get("subtype") == "init":
                plugin_ok = not ev.get("plugin_errors") and any(
                    (p.get("name") if isinstance(p, dict) else p) == "studio" for p in ev.get("plugins", []))
            if ev.get("type") == "result":
                final = str(ev.get("result") or "")[:160].replace("\n", " ")
                end = ev.get("subtype")
                if ev.get("is_error") and end != "error_max_turns":
                    end = "api_error"
            if ev.get("type") != "assistant" or ev.get("parent_tool_use_id"):
                continue
            for block in ev.get("message", {}).get("content", []):
                if block.get("type") != "tool_use":
                    continue
                name, inp = block.get("name"), block.get("input", {})
                if name in ("Agent", "Task"):
                    st = inp.get("subagent_type", "") or ""
                    trail.append(f"Agent:{st}")
                    if st in HELPER_AGENTS:
                        continue  # a page fetch or a file search, not a choice of who does the work
                    routed = st if st else "general-purpose"
                    break
                if name == "Skill":
                    sk = (inp.get("skill") or inp.get("command") or "").lstrip("/")
                    trail.append(f"Skill:{sk}")
                    short = sk.split(":", 1)[-1]
                    if short in roles and short not in NON_ROUTING_SKILLS:
                        playbooks.append(short)  # playbook loaded in the main thread: not a route
                else:
                    trail.append(name)  # the main thread did the work itself (Read, Bash, ...)
            if routed:
                break
    finally:
        timer.cancel()
        if proc.poll() is None:
            timed_out = time.time() - t0 >= timeout - 1
            proc.kill()
    studio_role = routed.split(":", 1)[1] if routed and routed.startswith("studio:") else None
    if case["expect"]:
        ok = studio_role in case["expect"]
    else:
        ok = studio_role is None
    return {"id": case["id"], "ok": ok, "routed": routed, "expect": case["expect"], "trail": trail,
            "playbook_in_main": playbooks, "plugin_loaded": plugin_ok, "timed_out": timed_out,
            "final": final, "end": end,
            "secs": round(time.time() - t0, 1)}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]

    def opt(name, default=None):
        return args[args.index(name) + 1] if name in args else default

    if "--merge" in args:
        return merge(args[args.index("--merge") + 1:])

    cases_path = opt("--cases", os.path.join(ROOT, "tests", "trigger_cases.json"))
    jobs = int(opt("--jobs", 4))
    timeout = int(opt("--timeout", 240))
    model = opt("--model")
    runs = int(opt("--runs", 1))
    runs_weak = int(opt("--runs-weak", runs))
    plugin = os.path.abspath(opt("--plugin", PLUGIN))
    out_name = opt("--out", "triggers.json")
    only = set(opt("--only").split(",")) if "--only" in args else None
    kinds = set(opt("--kinds").split(",")) if "--kinds" in args else None
    with open(cases_path, encoding="utf-8") as f:
        cases = json.load(f)
    if only:
        cases = [c for c in cases if c["id"] in only]
    if kinds:
        cases = [c for c in cases if kind(c) in kinds]
    os.makedirs(OUT, exist_ok=True)
    out_path = out_name if os.path.isabs(out_name) else os.path.join(OUT, out_name)
    # every finished trial is appended to <out>.partial.jsonl; --resume skips trials already there
    partial = out_path + ".partial.jsonl"
    done = []
    if "--resume" in args and os.path.exists(partial):
        with open(partial, encoding="utf-8") as f:
            done = [json.loads(line) for line in f if line.strip()]
    elif os.path.exists(partial):
        os.remove(partial)
    have = {}
    for r in done:
        have[r["id"]] = have.get(r["id"], 0) + 1
    todo = {c["id"]: max(0, (runs if kind(c) == "explicit" else runs_weak) - have.get(c["id"], 0)) for c in cases}
    # round by round, so a killed run still holds every case
    jobs_list = [c for i in range(max(todo.values(), default=0)) for c in cases if todo[c["id"]] > i]
    lock = threading.Lock()
    work = os.path.join(opt("--work", os.path.join(tempfile.gettempdir(), "studio_triggers")),
                        os.path.splitext(os.path.basename(out_path))[0])
    slots = queue.Queue()
    for i in range(jobs):
        slots.put(os.path.join(work, f"w{i}"))

    def one(c):
        slot = slots.get()
        try:
            fresh_sandbox(slot)
            r = run_case(c, timeout, model, plugin, slot)
        finally:
            slots.put(slot)
        r["kind"] = kind(c)
        if r["end"] == "api_error":  # not a routing result: not stored, --resume runs it again
            print(f"API ERROR {c['id']}: {r['final']}", flush=True)
            return None
        with lock, open(partial, "a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return r

    print(f"{len(jobs_list)} trials to run ({len(done)} resumed)", flush=True)
    with ThreadPoolExecutor(jobs) as ex:
        results = done + [r for r in ex.map(one, jobs_list) if r]
    shutil.rmtree(work, ignore_errors=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"plugin": plugin, "model": model, "runs": runs, "runs_weak": runs_weak,
                   "results": results}, f, indent=1, ensure_ascii=False)
    return summarize(results, plugin, model, runs, runs_weak, out_path)


def merge(paths):
    """--merge full.json patch.json [...]: later files replace whole cases (by id) of earlier ones."""
    data = None
    for p in paths:
        p = p if os.path.isabs(p) or os.path.exists(p) else os.path.join(OUT, p)
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        if data is None:
            data = d
            continue
        ids = {r["id"] for r in d["results"]}
        data["results"] = [r for r in data["results"] if r["id"] not in ids] + d["results"]
    return summarize(data["results"], data["plugin"], data["model"], data["runs"], data["runs_weak"],
                     " + ".join(paths))


def summarize(results, plugin, model, runs, runs_weak, out_path):
    by_case = {}
    for r in results:
        by_case.setdefault(r["id"], []).append(r)
    for cid, rs in by_case.items():
        k, n = sum(r["ok"] for r in rs), len(rs)
        mark = "PASS" if k == n else ("FLAKY" if k else "FAIL")
        exp = "/".join(rs[0]["expect"]) or "(no studio agent)"
        routes = {}
        for r in rs:
            routes[str(r["routed"])] = routes.get(str(r["routed"]), 0) + 1
        print(f"{mark:<5} {k}/{n} {cid:<26} [{rs[0]['kind']}] expect={exp}  routed="
              + ", ".join(f"{rt} x{m}" for rt, m in sorted(routes.items(), key=lambda x: -x[1]))
              + f"  {round(sum(r['secs'] for r in rs) / n, 1)}s avg"
              + (f"  [playbook in main x{sum(bool(r['playbook_in_main']) for r in rs)}]"
                 if any(r["playbook_in_main"] for r in rs) else "")
              + (f"  [TIMEOUT x{sum(r['timed_out'] for r in rs)}]" if any(r["timed_out"] for r in rs) else "")
              + ("" if all(r["plugin_loaded"] in (True, None) for r in rs) else "  [PLUGIN NOT LOADED]"))
        bad = next((r for r in rs if not r["ok"]), None)
        if bad:
            print(f"      e.g. trail={' > '.join(bad['trail'])}"
                  + (f" | answered itself: {bad['final'][:110]}" if bad["final"] else ""))
    print(f"\nplugin={plugin}  model={model or 'default'}  runs={runs}/{runs_weak}")
    print(f"{'kind':<10} {'trials':>6} {'pass':>6} {'rate':>6}  95% CI       cases all-pass (pass^k)")
    for kd in ("explicit", "implicit", "near-miss", "negative", "ALL"):
        rs = [r for r in results if kd == "ALL" or r["kind"] == kd]
        if not rs:
            continue
        k, n = sum(r["ok"] for r in rs), len(rs)
        cs = {r["id"] for r in rs}
        allpass = sum(all(x["ok"] for x in by_case[c]) for c in cs)
        lo, hi = wilson(k, n)
        print(f"{kd:<10} {n:>6} {k:>6} {100 * k / n:>5.1f}%  [{lo:>5.1f}, {hi:>5.1f}]  {allpass}/{len(cs)}")
    pim = sum(bool(r["playbook_in_main"]) for r in results)
    print(f"playbook loaded in main thread: {pim}/{len(results)} trials;  results -> {out_path}")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
