#!/usr/bin/env python3
"""Tests for plugins/studio/hooks (guard_shell.py, check_unity_scene_tool.py).
Run: python tests/test_hooks.py   (exit 1 on failure). Stdlib only."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, "plugins", "studio", "hooks")
GUARD = os.path.join(HOOKS, "guard_shell.py")
SCENE = os.path.join(HOOKS, "check_unity_scene_tool.py")


def run(script, payload, env_extra=None, raw=None):
    env = dict(os.environ)
    env.pop("STUDIO_GUARD", None)
    env.update(env_extra or {})
    p = subprocess.run(
        [sys.executable, script], input=raw if raw is not None else json.dumps(payload),
        capture_output=True, text=True, env=env, timeout=20,
    )
    return p.returncode, p.stdout.strip()


def denied(tool, cmd, env=None):
    rc, out = run(GUARD, {"tool_name": tool, "tool_input": {"command": cmd}}, env)
    return rc == 0 and bool(out) and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"


DENY = [
    ("Bash", "cat > a.cs <<'EOF'\nclass A {}\nEOF"),
    ("Bash", "cat <<'EOF' > a.cs\nclass A {}\nEOF"),
    ("Bash", "cat >> notes.md <<EOF\nhello\nEOF"),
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


# G-456 short polling: (tool, command, extra tool_input, expect_deny); real commands from transcripts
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


def poll_denied(tool, cmd, extra):
    ti = {"command": cmd}
    ti.update(extra)
    rc, out = run(GUARD, {"tool_name": tool, "tool_input": ti})
    return rc == 0 and bool(out) and "G-456" in json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]


def scene_case(name, text, expect, tool="Write", path_suffix=".cs", env=None):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "Tool" + path_suffix)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        rc, out = run(SCENE, {"tool_name": tool, "tool_input": {"file_path": p}}, env)
        got = False
        if out:
            j = json.loads(out)["hookSpecificOutput"]
            got = j["hookEventName"] == "PostToolUse" and "G-107" in j["additionalContext"]
        return name, rc == 0 and got == expect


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


def main():
    fails = []
    for tool, cmd in DENY:
        if not denied(tool, cmd):
            fails.append(f"should DENY [{tool}] {cmd!r}")
    for tool, cmd in ALLOW:
        if denied(tool, cmd):
            fails.append(f"should ALLOW [{tool}] {cmd!r}")
    if denied("Bash", DENY[5][1], {"STUDIO_GUARD": "off"}):
        fails.append("STUDIO_GUARD=off not honored")
    for tool, cmd, extra, expect in POLL:
        if poll_denied(tool, cmd, extra) != expect:
            fails.append(f"poll should {'DENY' if expect else 'ALLOW'} [{tool}] {cmd!r} {extra}")
    for raw in ("", "not json", "[]", '{"tool_name":"Bash","tool_input":null}'):
        rc, out = run(GUARD, None, raw=raw)
        if rc != 0 or out:
            fails.append(f"fail-open broken for {raw!r}")
        rc, out = run(SCENE, None, raw=raw)
        if rc != 0 or out:
            fails.append(f"scene hook fail-open broken for {raw!r}")

    for name, ok in [
        scene_case("scene: bad", BAD_CS, True),
        scene_case("scene: bad via Edit", BAD_CS, True, tool="Edit"),
        scene_case("scene: alias", ALIAS_CS, True),
        scene_case("scene: saves first", OK_CS, False),
        scene_case("scene: batch-only no MenuItem", BATCH_CS, False),
        scene_case("scene: Save only in comment", COMMENT_CS, True),
        scene_case("scene: non-cs", BAD_CS, False, path_suffix=".txt"),
        scene_case("scene: opt-out", BAD_CS, False, env={"STUDIO_GUARD": "off"}),
        scene_case("scene: other tool", BAD_CS, False, tool="Read"),
    ]:
        if not ok:
            fails.append(name)

    total = len(DENY) + len(ALLOW) + 1 + len(POLL) + 8 + 9
    for f in fails:
        print("FAIL", f)
    print(f"{total - len(fails)}/{total} passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
