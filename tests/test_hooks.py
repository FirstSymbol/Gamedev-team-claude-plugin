#!/usr/bin/env python3
"""Tests for plugins/studio/hooks (guard_shell.py, check_unity_scene_tool.py, run_python.sh, hooks.json).
Run: python tests/test_hooks.py   (exit 1 on failure)   or   python -m pytest tests/test_hooks.py
Stdlib only. Each case runs the hook script in a subprocess, the way Claude Code runs it."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugins", "studio")
HOOKS = os.path.join(PLUGIN, "hooks")
GUARD = os.path.join(HOOKS, "guard_shell.py")
SCENE = os.path.join(HOOKS, "check_unity_scene_tool.py")
STUDIO = "studio:unity-developer"  # agent_type of a studio subagent (plugin-scoped id)
# cwd for most cases: no .team/ (main thread out of scope) and NOT a temp dir (temp writes are allowed)
NO_TEAM = os.path.join(ROOT, "tests")
NOT_TEMP = os.path.join(ROOT, "tests", "no_such_dir").replace("\\", "/")  # never created


def run(script, payload, env_extra=None, raw=None):
    env = dict(os.environ)
    for k in ("STUDIO_GUARD", "STUDIO_GUARD_SCRATCH", "CLAUDE_PROJECT_DIR"):
        env.pop(k, None)
    env.update(env_extra or {})
    p = subprocess.run(
        [sys.executable, script], input=raw if raw is not None else json.dumps(payload),
        capture_output=True, text=True, env=env, timeout=30,
    )
    return p.returncode, p.stdout.strip()


def guard_reason(tool, cmd, env=None, agent=STUDIO, cwd=NO_TEAM, extra=None):
    """Deny reason or None. Default caller: a studio subagent."""
    ti = {"command": cmd}
    ti.update(extra or {})
    pl = {"tool_name": tool, "tool_input": ti, "cwd": cwd}
    if agent:
        pl["agent_type"] = agent
    rc, out = run(GUARD, pl, env)
    assert rc == 0, f"guard exit {rc}"
    if not out:
        return None
    j = json.loads(out)["hookSpecificOutput"]
    assert j["hookEventName"] == "PreToolUse" and j["permissionDecision"] == "deny"
    return j["permissionDecisionReason"]


def denied(tool, cmd, env=None, **kw):
    return guard_reason(tool, cmd, env, **kw) is not None


def check_all(cases, fn):
    """Run cases in parallel; return the failure messages."""
    with ThreadPoolExecutor(8) as ex:
        return [msg for msg in ex.map(fn, cases) if msg]


# ---- G-006 shell writes (studio subagent) -----------------------------------------------------

DENY = [
    ("Bash", "cat > a.cs <<'EOF'\nclass A {}\nEOF"),
    ("Bash", "cat <<'EOF' > a.cs\nclass A {}\nEOF"),
    ("Bash", "cat >> notes.md <<EOF\nhello\nEOF"),
    ("Bash", "cat > \"my notes.md\" <<'EOF'\nhello\nEOF"),
    ("Bash", "cat <<EOF | tee out.txt\nx\nEOF"),
    ("Bash", "tee a.txt <<'EOF'\nx\nEOF"),
    ("Bash", "sed -i 's/a/b/' src/A.cs"),
    ("Bash", "sed -i.bak -e 's/a/b/' src/A.cs"),
    ("Bash", "sed --in-place 's/a/b/' f"),
    ("Bash", "perl -pi -e 's/a/b/' f.txt"),
    ("Bash", "python - <<'EOF'\nfrom pathlib import Path\nPath('a.cs').write_text('x')\nEOF"),
    ("Bash", "python3 - <<EOF\nwith open('a.txt','w') as f:\n    f.write('x')\nEOF"),
    ("Bash", "python -c \"open('a.txt','w').write('x')\""),
    ("Bash", "node -e \"require('fs').writeFileSync('a.txt','x')\""),
    ("PowerShell", "@'\nclass A {}\n'@ | Set-Content -Path a.cs"),
    ("PowerShell", "@\"\nhello\n\"@ | Out-File a.txt -Encoding utf8"),
    ("PowerShell", "$c = @'\nx\n'@\n$c | Set-Content a.txt"),
    ("PowerShell", "(Get-Content a.cs) -replace 'a','b' | Set-Content a.cs"),
    ("PowerShell", "$t = [IO.File]::ReadAllText('a'); [IO.File]::WriteAllText('a', $t.Replace('x','y'))"),
    ("PowerShell", "@'\nimport pathlib\npathlib.Path('a').write_text('x')\n'@ | python -"),
]

ALLOW = [
    ("Bash", "git commit -F - <<'EOF'\nFix thing\n\nUses sed -i and open('a','w') in text\nEOF"),
    ("Bash", "git commit -m \"$(cat <<'EOF'\nmsg with cat > file and sed -i\nEOF\n)\""),
    ("Bash", "gh pr create --title t --body-file - <<'EOF'\nbody > quoted\nEOF"),
    ("Bash", "cat <<'EOF'\njust print\nEOF"),
    ("Bash", "python - <<'EOF'\nprint(open('a.txt').read())\nEOF"),
    ("Bash", "python -c \"print(1+1)\""),
    ("Bash", "python tests/validate_pack.py --strict"),
    ("Bash", "sed -n '1,20p' file.txt"),
    ("Bash", "sed -n '40,47p' a.md; grep -n -i handoff b.md | head"),
    ("Bash", "sed -n 1,5p a.md | grep -i x"),
    ("Bash", "sed -e 's/a/b/' file.txt | head"),
    ("Bash", "git commit -m \"docs: mention python -c open(x,'w') and sed -i\""),
    ("Bash", "echo hi > out.txt"),
    ("Bash", "ls 2>/dev/null; npm test 2>&1 | tail -5"),
    ("Bash", "sqlite3 db.sqlite <<EOF\nselect 1;\nEOF"),
    ("Bash", "python -m pytest -q"),
    ("PowerShell", "git commit -m @'\nFix\n\nmentions Set-Content and sed -i\n'@"),
    ("PowerShell", "$msg = @'\nFix thing\n'@\ngit commit -m $msg"),
    ("PowerShell", "Get-Content a.txt | Select-String foo"),
    ("PowerShell", "python -c \"print(1)\""),
    ("PowerShell", "(Get-Content a.txt) -replace 'a','b'"),
    ("PowerShell", "git status 2>&1 | Out-Null"),
    ("Read", "sed -i x"),
]

# patterns inside quoted strings are data, not commands
QUOTED_ALLOW = [
    ("Bash", "grep -n 'cat > out <<EOF' docs/README.md"),
    ("Bash", "grep -rn \"cat > out.txt <<'EOF'\" tests/ | head"),
    ("Bash", "printf 'cat > notes.txt <<EOF\\nx\\nEOF\\n' | python plugins/studio/hooks/guard_shell.py"),
    ("Bash", "git commit -m \"fix: never cat > f <<EOF or sed -i 's/a/b/' f\""),
    ("Bash", "echo \"use: tee out.txt <<EOF\""),
    ("Bash", "rg -n 'sed -i' plugins/ | head"),
    ("Bash", "echo 'perl -pi -e s/a/b/ f'"),
    ("PowerShell", "Select-String -Pattern 'Set-Content a.cs' -Path docs/*.md"),
]


def test_shell_write_rules():
    fails = check_all(DENY, lambda c: None if denied(*c) else f"should DENY [{c[0]}] {c[1]!r}")
    fails += check_all(ALLOW + QUOTED_ALLOW,
                       lambda c: f"should ALLOW [{c[0]}] {c[1]!r}" if denied(*c) else None)
    assert not fails, "\n".join(fails)


# ---- temp-dir targets are scratch, not project files ------------------------------------------

def test_temp_dir_writes_allowed():
    tmp = tempfile.mkdtemp(prefix="studio_tmp_")
    scratch = NOT_TEMP + "/scratch"  # path checks need no existing dir
    env = {"TMP": tmp, "TEMP": tmp, "TMPDIR": tmp}
    t = tmp.replace("\\", "/")
    s = scratch
    allow = [
        ("Bash", "cat > $TMP/x.txt <<'EOF'\nx\nEOF", env),
        ("Bash", "cat > \"${TMPDIR}/x y.txt\" <<EOF\nx\nEOF", env),
        ("Bash", f"cat > '{t}/notes.md' <<'EOF'\nx\nEOF", env),
        ("Bash", f"cat <<EOF | tee {t}/a.txt\nx\nEOF", env),
        ("Bash", "cat > /tmp/x.txt <<'EOF'\nx\nEOF", env),
        ("PowerShell", "@'\nx\n'@ | Set-Content -Path $env:TEMP\\x.txt", env),
        ("PowerShell", f"@'\nx\n'@ | Out-File -Encoding utf8 '{tmp}\\x.txt'", env),
        ("Bash", f"cat > \"{s}/a.txt\" <<EOF\nx\nEOF", {**env, "STUDIO_GUARD_SCRATCH": scratch}),
    ]
    deny = [
        ("Bash", f"cat > {t}/../a.cs <<'EOF'\nx\nEOF", env),
        ("Bash", f"cat <<EOF | tee {t}/a.txt src/A.cs\nx\nEOF", env),
        ("Bash", "cat > $HOME/a.cs <<'EOF'\nx\nEOF", env),
        ("Bash", f"cat > \"{s}/a.txt\" <<EOF\nx\nEOF", env),  # scratch dir not configured
        ("PowerShell", "@'\nx\n'@ | Set-Content -Path src\\a.cs", env),
        ("Bash", f"sed -i 's/a/b/' {t}/x.txt", env),  # patching stays denied everywhere
    ]
    fails = check_all(allow, lambda c: f"temp write should ALLOW {c[1]!r}" if denied(c[0], c[1], c[2]) else None)
    fails += check_all(deny, lambda c: None if denied(c[0], c[1], c[2]) else f"should DENY {c[1]!r}")
    assert not fails, "\n".join(fails)


# ---- scope: studio subagents, .team/ projects, opt-out / opt-in -------------------------------

def test_scope():
    cmd = f"cat > {NOT_TEMP}/a.cs <<'EOF'\nclass A {{}}\nEOF"  # absolute non-temp target, any cwd
    team = tempfile.mkdtemp(prefix="studio_team_")
    os.makedirs(os.path.join(team, ".team"))
    sub = os.path.join(team, "src")
    os.makedirs(sub)
    cases = [
        ("studio subagent, no .team", dict(agent=STUDIO, cwd=NO_TEAM), None, True),
        ("studio lead subagent", dict(agent="studio:producer", cwd=NO_TEAM), None, True),
        ("main thread, no .team", dict(agent=None, cwd=NO_TEAM), None, False),
        ("main thread, cwd has .team", dict(agent=None, cwd=team), None, True),
        ("main thread, project dir has .team, cwd below", dict(agent=None, cwd=sub),
         {"CLAUDE_PROJECT_DIR": team}, True),
        ("built-in subagent in .team project", dict(agent="Explore", cwd=team), None, False),
        ("other plugin agent", dict(agent="other-plugin:reviewer", cwd=team), None, False),
        ("bare role name is not a studio id", dict(agent="unity-developer", cwd=team), None, False),
        ("STUDIO_GUARD=off", dict(agent=STUDIO, cwd=team), {"STUDIO_GUARD": "off"}, False),
        ("STUDIO_GUARD=all, main thread", dict(agent=None, cwd=NO_TEAM), {"STUDIO_GUARD": "all"}, True),
    ]

    def one(c):
        name, kw, env, expect = c
        got = denied("Bash", cmd, env, **kw)
        return None if got == expect else f"scope '{name}': expected deny={expect}, got {got}"

    fails = check_all(cases, one)
    assert not fails, "\n".join(fails)


# ---- G-456 short polling (studio subagents only) ----------------------------------------------

POLL = [
    ("Bash", 'f=out.txt; for i in 1 2 3; do [ -s "$f" ] && break; sleep 55; done; cat "$f"', {}, True),
    ("Bash", 'until grep -q "PASS1 END" steps.txt; do sleep 30; done; cat steps.txt', {}, True),
    ("Bash", "until grep -q built b.out; do sleep 5; done; tail -5 b.out", {"timeout": 120000}, True),
    ("Bash", "sleep 100; cat build1.out", {}, True),
    ("Bash", "cd /d/x && until mkdir lock 2>/dev/null; do sleep 60; done; echo acquired", {}, True),
    ("PowerShell", "while (-not (Test-Path done.txt)) { Start-Sleep -Seconds 30 }", {}, True),
    ("PowerShell", "Start-Sleep 60; Get-Content log.txt -Tail 5", {}, True),
    ("Bash", "until grep -q built b.out || ! tasklist | grep -qi unity; do sleep 15; done",
     {"timeout": 600000}, False),
    ("Bash", "sleep 400; cat oldB.txt", {"timeout": 600000}, False),
    ("Bash", "until grep -q done x.log; do sleep 10; done", {"run_in_background": True}, False),
    ("Bash", "(python perf.py build > b.out 2>&1 &) ; sleep 2; echo started", {}, False),
    ("Bash", "for i in 1 2 3; do curl -fs localhost:5000/health && break; sleep 2; done", {}, False),
    ("Bash", "dotnet test --filter Wallet 2>&1 | tail -20", {}, False),
    ("Bash", "git commit -F - <<'EOF'\nwait loop: until x; do sleep 60; done\nEOF", {}, False),
    ("Bash", "echo '{\"command\":\"until grep -q d x; do sleep 30; done\"}' | python hooks/guard_shell.py", {}, False),
    ("Bash", "git commit -m \"docs: never until x; do sleep 60; done\"", {}, False),
    ("Bash", "grep -rn 'sleep 30' tools/ | head", {}, False),
]


def test_poll_rules():
    def one(c):
        tool, cmd, extra, expect = c
        why = guard_reason(tool, cmd, extra=extra)
        got = bool(why) and "G-456" in why
        return None if got == expect else f"poll should {'DENY' if expect else 'ALLOW'} [{tool}] {cmd!r} {extra}"

    fails = check_all(POLL, one)
    team = tempfile.mkdtemp(prefix="studio_team_")
    os.makedirs(os.path.join(team, ".team"))
    if denied("Bash", POLL[3][1], agent=None, cwd=team):  # .team project: G-006 applies, G-456 not
        fails.append("poll rule fired for the main thread (studio agents only)")
    if denied("Bash", POLL[3][1], agent=None):
        fails.append("poll rule fired outside studio scope")
    assert not fails, "\n".join(fails)


# ---- fail-open --------------------------------------------------------------------------------

def test_fail_open():
    raws = ["", "not json", "[]", "null", '{"tool_name":"Bash","tool_input":null}',
            '{"tool_name":"Bash","agent_type":"studio:x","tool_input":{"command":["ls"]}}',
            '{"tool_name":"Bash","agent_type":5,"cwd":7,"tool_input":{"command":"cat > a <<EOF\\nx\\nEOF"}}',
            '{"tool_name":"Bash","agent_type":"studio:x","cwd":7,"tool_input":{"command":"cat > a <<EOF"}}',
            '{"tool_name":"PowerShell","agent_type":"studio:x","tool_input":{"command":"@\'\\nx"}}']
    fails = []
    for raw in raws:
        rc, out = run(GUARD, None, raw=raw)
        if rc != 0 or (out and '"deny"' not in out):
            fails.append(f"guard fail-open broken for {raw!r}: rc={rc} out={out!r}")
        rc, out = run(SCENE, None, raw=raw)
        if rc != 0 or out:
            fails.append(f"scene hook fail-open broken for {raw!r}")
    # debug log of the scope fields; an unwritable log path must not break the guard
    d = tempfile.mkdtemp(prefix="studio_dbg_")
    log = os.path.join(d, "guard.jsonl")
    pl = {"tool_name": "Bash", "agent_type": STUDIO, "cwd": NO_TEAM, "tool_input": {"command": "ls"}}
    rc, out = run(GUARD, pl, {"STUDIO_GUARD_DEBUG": log})
    with open(log, encoding="utf-8") as f:
        if json.loads(f.readline()).get("agent_type") != STUDIO:
            fails.append("STUDIO_GUARD_DEBUG did not log agent_type")
    rc, out = run(GUARD, {**pl, "tool_input": {"command": DENY[0][1]}}, {"STUDIO_GUARD_DEBUG": d})
    if rc != 0 or '"deny"' not in out:
        fails.append("guard broke when the debug log path is a directory")
    shutil.rmtree(d, ignore_errors=True)
    assert not fails, "\n".join(fails)


# ---- G-107 scene-safety note (PostToolUse) ----------------------------------------------------

BAD_CS = """using UnityEditor;
using UnityEditor.SceneManagement;
public static class T {
    [MenuItem("Tools/Open")]
    static void Go() { EditorSceneManager.OpenScene("a.unity"); }
}
"""
ALIAS_CS = """using UnityEditor;
using ESM = UnityEditor.SceneManagement.EditorSceneManager;
public static class T {
    [MenuItem("Tools/New")]
    static void Go() { ESM.NewScene(0); }
}
"""
OK_CS = BAD_CS.replace(
    "EditorSceneManager.OpenScene",
    "if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return; EditorSceneManager.OpenScene",
)
BATCH_CS = BAD_CS.replace('[MenuItem("Tools/Open")]', "// batch only")
COMMENT_CS = BAD_CS.replace("static void", "// SaveCurrentModifiedScenesIfUserWantsTo\n    static void")


def scene_case(c):
    name, text, expect, tool, suffix, env = c
    d = tempfile.mkdtemp(prefix="studio_scene_")
    try:
        p = os.path.join(d, "Tool" + suffix)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        rc, out = run(SCENE, {"tool_name": tool, "tool_input": {"file_path": p}}, env)
        got = False
        if out:
            j = json.loads(out)["hookSpecificOutput"]
            got = j["hookEventName"] == "PostToolUse" and "G-107" in j["additionalContext"]
        return None if rc == 0 and got == expect else name
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_scene_hook():
    cases = [
        ("scene: bad", BAD_CS, True, "Write", ".cs", None),
        ("scene: bad via Edit", BAD_CS, True, "Edit", ".cs", None),
        ("scene: alias", ALIAS_CS, True, "Write", ".cs", None),
        ("scene: saves first", OK_CS, False, "Write", ".cs", None),
        ("scene: batch-only no MenuItem", BATCH_CS, False, "Write", ".cs", None),
        ("scene: Save only in comment", COMMENT_CS, True, "Write", ".cs", None),
        ("scene: non-cs", BAD_CS, False, "Write", ".txt", None),
        ("scene: opt-out", BAD_CS, False, "Write", ".cs", {"STUDIO_GUARD": "off"}),
        ("scene: other tool", BAD_CS, False, "Read", ".cs", None),
    ]
    fails = check_all(cases, scene_case)
    assert not fails, "\n".join(fails)


# ---- hooks.json + run_python.sh: invoke the hook exactly as Claude Code does ------------------

def find_shell():
    """The shell Claude Code uses for shell-form hooks: Git Bash on Windows, sh elsewhere."""
    if os.name == "nt":
        for c in (os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"),
                  r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files (x86)\Git\bin\bash.exe"):
            if c and os.path.isfile(c):
                return c
        git = shutil.which("git")
        if git:
            c = os.path.join(os.path.dirname(os.path.dirname(git)), "bin", "bash.exe")
            if os.path.isfile(c):
                return c
        return None
    return shutil.which("sh")


def load_hooks():
    with open(os.path.join(HOOKS, "hooks.json"), encoding="utf-8") as f:
        return json.load(f)["hooks"]


def test_hooks_json_shape():
    fails = []
    for ev, matchers in load_hooks().items():
        for m in matchers:
            if "MultiEdit" in m.get("matcher", ""):
                fails.append(f"{ev}: MultiEdit is not a tool any more")
            for h in m["hooks"]:
                cmd = h["command"] + " " + " ".join(h.get("args", []))
                if "args" not in h and re.search(r'(?<!")\$\{CLAUDE_PLUGIN_ROOT\}', h["command"]):
                    fails.append(f"{ev}: unquoted ${{CLAUDE_PLUGIN_ROOT}} in a shell-form command")
                for ref in re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", cmd):
                    if not os.path.isfile(os.path.join(PLUGIN, ref)):
                        fails.append(f"{ev}: missing {ref}")
    with open(os.path.join(HOOKS, "run_python.sh"), "rb") as f:
        if b"\r" in f.read():
            fails.append("run_python.sh has CR line endings (sh breaks)")
    assert not fails, "\n".join(fails)


def run_hook_command(cmd, payload, env_extra=None):
    sh = find_shell()
    root = PLUGIN.replace("\\", "/") if os.name == "nt" else PLUGIN  # Git Bash gets forward slashes
    env = dict(os.environ)
    for k in ("STUDIO_GUARD", "STUDIO_GUARD_SCRATCH", "CLAUDE_PROJECT_DIR", "PYTHONUTF8"):
        env.pop(k, None)
    env["CLAUDE_PLUGIN_ROOT"] = root
    env.update(env_extra or {})
    p = subprocess.run([sh, "-c", cmd.replace("${CLAUDE_PLUGIN_ROOT}", root)],
                       input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                       capture_output=True, env=env, timeout=30)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()


def test_hook_command_via_shim():
    if not find_shell():
        _skip("no Git Bash / sh to run shell-form hooks")
    hooks = load_hooks()
    pre = hooks["PreToolUse"][0]["hooks"][0]["command"]
    post = hooks["PostToolUse"][0]["hooks"][0]["command"]
    fails = []
    deny_pl = {"tool_name": "Bash", "agent_type": STUDIO, "cwd": NO_TEAM, "tool_input": {"command": DENY[0][1]}}
    rc, out, err = run_hook_command(pre, deny_pl)
    if rc != 0 or '"deny"' not in out:
        fails.append(f"PreToolUse via shim: rc={rc} out={out!r} err={err!r}")
    rc, out, err = run_hook_command(pre, {**deny_pl, "agent_type": None})
    if rc != 0 or out:
        fails.append(f"PreToolUse via shim, out of scope: rc={rc} out={out!r} err={err!r}")
    # non-ASCII payload (raw UTF-8 on stdin) survives: the shim sets PYTHONUTF8=1
    cyr = "cat > \u0437\u0430\u043c\u0435\u0442\u043a\u0438.md <<'EOF'\n\u043f\u0440\u0438\u0432\u0435\u0442\nEOF"
    rc, out, err = run_hook_command(pre, {**deny_pl, "tool_input": {"command": cyr}})
    if rc != 0 or '"deny"' not in out:
        fails.append(f"PreToolUse via shim, Cyrillic: rc={rc} out={out!r} err={err!r}")
    d = tempfile.mkdtemp(prefix="studio_scene_")
    p = os.path.join(d, "Tool.cs")
    with open(p, "w", encoding="utf-8") as f:
        f.write(BAD_CS)
    rc, out, err = run_hook_command(post, {"tool_name": "Write", "tool_input": {"file_path": p}})
    if rc != 0 or "G-107" not in out:
        fails.append(f"PostToolUse via shim: rc={rc} out={out!r} err={err!r}")
    shutil.rmtree(d, ignore_errors=True)
    # no Python on PATH: the shim exits 0 silently (fail-open, no hook error noise)
    rc, out, err = run_hook_command(pre, deny_pl, {"PATH": "/nonexistent"})
    if rc != 0 or out:
        fails.append(f"shim without Python: rc={rc} out={out!r} err={err!r}")
    assert not fails, "\n".join(fails)


class _Skip(Exception):
    pass


def _skip(msg):
    if "pytest" not in sys.modules:  # run as a script
        raise _Skip(msg)
    sys.modules["pytest"].skip(msg)


TESTS = [test_shell_write_rules, test_temp_dir_writes_allowed, test_scope, test_poll_rules,
         test_fail_open, test_scene_hook, test_hooks_json_shape, test_hook_command_via_shim]


def main():
    failed = 0
    for t in TESTS:
        try:
            t()
            print("PASS", t.__name__)
        except _Skip as e:
            print("SKIP", t.__name__, e)
        except AssertionError as e:
            failed += 1
            print("FAIL", t.__name__)
            print("   ", str(e).replace("\n", "\n    "))
    print(f"{len(TESTS) - failed}/{len(TESTS)} test groups passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
