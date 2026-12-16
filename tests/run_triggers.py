#!/usr/bin/env python3
"""Routing/trigger test: does a natural request reach the right studio AGENT (and only when it should)?

Usage: python tests/run_triggers.py [--cases tests/trigger_cases.json] [--jobs 4] [--only id1,id2]
                                    [--model sonnet] [--timeout 240]
For each case runs `claude -p <prompt> --plugin-dir plugins/studio --output-format stream-json`
in tests/sandbox and watches the main thread's tool calls until the first Agent call (or the end):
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
import os
import shutil
import subprocess
import sys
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


def role_names():
    return {f[:-3] for f in os.listdir(os.path.join(PLUGIN, "agents")) if f.endswith(".md")}


def run_case(case, timeout=240, model=None):
    cmd = ["claude", "-p", case["prompt"], "--plugin-dir", PLUGIN, "--output-format", "stream-json",
           "--verbose", "--max-turns", "10", "--allowedTools",
           "Agent,Skill,Read,Glob,Grep,Write,Edit,Bash(python *),PowerShell(python *),Bash(ls *),Bash(mkdir *)"]
    if model:
        cmd += ["--model", model]
    roles = role_names()
    t0 = time.time()
    proc = subprocess.Popen(cmd, cwd=SANDBOX, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, encoding="utf-8", errors="replace")
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    routed, trail, plugin_ok, playbooks, timed_out, final = None, [], None, [], False, ""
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
            if ev.get("type") != "assistant" or ev.get("parent_tool_use_id"):
                continue
            for block in ev.get("message", {}).get("content", []):
                if block.get("type") != "tool_use":
                    continue
                name, inp = block.get("name"), block.get("input", {})
                if name in ("Agent", "Task"):
                    st = inp.get("subagent_type", "") or ""
                    trail.append(f"Agent:{st}")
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
            "final": final,
            "secs": round(time.time() - t0, 1)}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]

    def opt(name, default=None):
        return args[args.index(name) + 1] if name in args else default

    cases_path = opt("--cases", os.path.join(ROOT, "tests", "trigger_cases.json"))
    jobs = int(opt("--jobs", 4))
    timeout = int(opt("--timeout", 240))
    model = opt("--model")
    only = set(opt("--only").split(",")) if "--only" in args else None
    with open(cases_path, encoding="utf-8") as f:
        cases = json.load(f)
    if only:
        cases = [c for c in cases if c["id"] in only]
    os.makedirs(OUT, exist_ok=True)
    with ThreadPoolExecutor(jobs) as ex:
        results = list(ex.map(lambda c: run_case(c, timeout, model), cases))
    shutil.rmtree(os.path.join(SANDBOX, ".team"), ignore_errors=True)
    with open(os.path.join(OUT, "triggers.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1, ensure_ascii=False)
    passed = sum(r["ok"] for r in results)
    for r in results:
        mark = "PASS" if r["ok"] else "FAIL"
        exp = "/".join(r["expect"]) or "(no studio agent)"
        print(f"{mark} {r['id']:<26} routed={r['routed']!s:<34} expect={exp}"
              f"  trail={' > '.join(r['trail'])}  {r['secs']}s"
              + (f"  [playbook in main: {','.join(r['playbook_in_main'])}]" if r["playbook_in_main"] else "")
              + ("  [TIMEOUT]" if r["timed_out"] else "")
              + ("" if r["plugin_loaded"] in (True, None) else "  [PLUGIN NOT LOADED]")
              + (f"\n     answered itself: {r['final'][:120]}" if not r["ok"] and r["final"] else ""))
    pos = [r for r in results if r["expect"]]
    neg = [r for r in results if not r["expect"]]
    print(f"\n{passed}/{len(results)} passed ({100 * passed // max(1, len(results))}%): "
          f"positive {sum(r['ok'] for r in pos)}/{len(pos)}, negative {sum(r['ok'] for r in neg)}/{len(neg)}, "
          f"playbook loaded in main thread: {sum(bool(r['playbook_in_main']) for r in results)}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
