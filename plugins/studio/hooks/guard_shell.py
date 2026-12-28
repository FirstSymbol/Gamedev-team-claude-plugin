#!/usr/bin/env python3
"""PreToolUse guard for Bash/PowerShell (lessons G-006, G-456). Stdlib only, fail-open.

Scope (plugin hooks fire in every session and project where the plugin is enabled):
  - studio subagents: hook input `agent_type` starts with "studio:" (plugin-scoped agent id);
  - the main thread (no `agent_type`) only in a studio project: `.team/` in CLAUDE_PROJECT_DIR or cwd;
  - any other agent (Explore, other plugins, the user's own agents) is never checked.
  Env STUDIO_GUARD=off disables the guard, STUDIO_GUARD=all enforces it everywhere;
  STUDIO_GUARD_DEBUG=<file> appends each call's tool_name/agent_type/cwd there (scope diagnosis).

G-006: denies only clear cases of writing/patching files through the shell:
  - heredoc into cat/tee that writes a file; PowerShell here-string into Set-Content/Out-File/...
  - sed -i / perl -pi on files; PowerShell -replace/.Replace + Set-Content/WriteAllText
  - inline python/node (heredoc, -c, -e) whose script writes files
  Quoted strings (grep patterns, commit messages, echo data) are blanked before the redirect checks.
  Allows: git commit -F - <<EOF, heredocs to read-only commands, plain one-liners, and heredoc /
  here-string writes whose every target is in a temp dir (TMP, TEMP, TMPDIR, the OS temp dir, or
  STUDIO_GUARD_SCRATCH, a list of extra dirs separated by os.pathsep).
Codex runs it too (hooks/codex.json): its input has `turn_id`, and on Windows its "Bash" is PowerShell.
G-456 (studio subagents in Claude Code only: a Codex call has no timeout to check): denies short sleep-polling (sleep >= 5 s in a loop, or a bare
  sleep >= 20 s) unless the call sets timeout >= 300000 or runs in the background.
"""
import json
import os
import sys


def in_scope(payload):
    """Studio subagents always; the main thread only in a project with a .team/ blackboard."""
    mode = os.environ.get("STUDIO_GUARD", "").lower()
    if mode == "off":
        return False
    if mode in ("all", "on"):
        return True
    agent = payload.get("agent_type")
    if agent:
        return isinstance(agent, str) and agent.startswith("studio:")
    for root in (os.environ.get("CLAUDE_PROJECT_DIR"), payload.get("cwd")):
        if isinstance(root, str) and root and os.path.isdir(os.path.join(root, ".team")):
            return True
    return False


_PAYLOAD = None
if __name__ == "__main__":  # fast exit before compiling the rules: most calls are out of scope
    try:
        _PAYLOAD = json.load(sys.stdin)
        if os.environ.get("STUDIO_GUARD_DEBUG") and isinstance(_PAYLOAD, dict):
            try:  # diagnose scope: which agent_type / cwd does Claude Code send?
                with open(os.environ["STUDIO_GUARD_DEBUG"], "a", encoding="utf-8") as _f:
                    _f.write(json.dumps({k: _PAYLOAD.get(k) for k in
                                         ("tool_name", "agent_type", "agent_id", "cwd")}) + "\n")
            except OSError:
                pass
        if not (isinstance(_PAYLOAD, dict) and _PAYLOAD.get("tool_name") in ("Bash", "PowerShell")
                and in_scope(_PAYLOAD)):
            sys.exit(0)
    except Exception:
        sys.exit(0)  # fail-open

import re  # noqa: E402

REASON = (
    "Studio guard (G-006): do not write or patch files through shell heredocs, here-strings, "
    "sed -i, or inline python/node scripts (encoding/escaping breaks, patches apply twice). "
    "Use the Edit/Write tools (Codex: apply_patch) instead, one file per call (temp-dir scratch files are allowed). "
    "Set STUDIO_GUARD=off to bypass."
)

HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_]\w*)\1")
HEREDOC_QUOTED_TAG = re.compile(r"(<<-?\s*)(['\"])([A-Za-z_]\w*)\2")
QUOTED = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"|'[^'\n]*'")
# a '>' that is a real file redirect (not 2>&1, >&2, >/dev/null, >(...), $null)
FILE_REDIR = re.compile(r"(?<![0-9&<>-])>>?\s*(?!&|/dev/null|\(|\$null)[^\s>&|;]")
TEE_FILE = re.compile(r"\btee\b\s+(?:-[A-Za-z]+\s+)*(?!/dev/null)[^\s|;&-]")
TARGET = r"(\"[^\"]*\"|'[^']*'|[^\s;&|<>()]+)"
REDIR_TARGET = re.compile(r"(?<![0-9&<>-])>>?\s*(?!&|/dev/null|\(|\$null)" + TARGET)
TEE_TARGETS = re.compile(r"\btee\b((?:\s+(?:-[A-Za-z-]+|" + TARGET[1:-1] + r"))+)")
SED_I = re.compile(
    r"(?:^|[;&|(\s])sed\s+(?:[^\s;&|]+\s+)*?(?:-[A-Za-z]*i[A-Za-z.]*|--in-place(?:=\S*)?)(?=\s|$)"
)
PERL_I = re.compile(r"(?:^|[;&|(\s])perl\s+(?:\S+\s+)*?-[pnal0-9]*i[\w.]*(?=\s|$)")
PS_WRITE = re.compile(
    r"\b(?:Set-Content|Out-File|Add-Content|WriteAllText|WriteAllLines|WriteAllBytes)\b|"
    r"(?<![0-9&<>-])>>?\s*(?!&|\$null|\()[^\s>&|;=]",
    re.I,
)
PS_WRITE_CMDLET = re.compile(
    r"\b(?:Set-Content|Out-File|Add-Content|WriteAllText|WriteAllLines)\b", re.I
)
PS_CMDLET_TARGET = re.compile(
    r"\b(?:Set-Content|Out-File|Add-Content)\b((?:\s+(?:-[A-Za-z]+|" + TARGET[1:-1] + r"))+)", re.I
)
PS_FILE_TARGET = re.compile(r"::Write\w*\(\s*" + TARGET, re.I)
PS_REPLACE = re.compile(r"-c?replace\b|\.Replace\(", re.I)
INLINE_SCRIPT = re.compile(
    r"\b(?:python3?|py|node)(?:\.exe)?\b(?:\s+-[\w-]+)*\s+(?:-c\b|-e\b|--eval\b|-(?=\s|$)|<<)"
)
PIPE_TO_SCRIPT = re.compile(r"\|\s*(?:python3?|py|node)(?:\.exe)?\s+-(?=\s|$)")
SCRIPT_WRITES = re.compile(
    r"open\([^)]*?,\s*(?:mode\s*=\s*)?['\"][wax]|\.write_text\(|\.write_bytes\(|"
    r"(?<!stdout)(?<!stderr)\.write\(|writeFileSync|writeFile\(|appendFileSync|appendFile\(|"
    r"fs\.createWriteStream"
)
MSG_ARGS = re.compile(
    r"(?:-m|--message|--body|--title|-t|-b)(?:\s+|=)(\"(?:[^\"\\]|\\.)*\"|'[^']*')", re.S
)
PS_HERE = re.compile(r"@(['\"])[ \t]*\r?\n.*?\r?\n[ \t]*\1@", re.S)
# PowerShell options of the write cmdlets that take a value which is not the target path
PS_VALUE_OPTS = {"-encoding", "-value", "-inputobject", "-width", "-delimiter", "-stream"}


def blank_quotes(text):
    """Blank single/double-quoted strings on each line (newlines kept, so line numbers match).
    Heredoc tags are unquoted first: <<'EOF' -> <<EOF (same detection, nothing to blank)."""
    text = HEREDOC_QUOTED_TAG.sub(lambda m: m.group(1) + m.group(3), text)
    return QUOTED.sub("''", text)


def split_heredocs(cmd):
    """Return (kept_text, intro_line_indexes). Heredoc bodies whose introducing line has no
    inline interpreter are dropped (they are stdin data, e.g. commit messages)."""
    lines = cmd.splitlines()
    out, intros, i = [], [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        m = HEREDOC.search(line)
        if m and "<<<" not in line:
            intros.append(i)
            tag = m.group(2)
            j = i + 1
            body = []
            while j < len(lines) and lines[j].strip() != tag:
                body.append(lines[j])
                j += 1
            if INLINE_SCRIPT.search(line):
                out.extend(body)
            i = j  # skip body (and terminator line is skipped by +1 below)
        i += 1
    return "\n".join(out), intros


# ---- temp-dir targets ---------------------------------------------------------------------

_TEMP_VARS = ("TMPDIR", "TMP", "TEMP")


def _norm(p):
    p = p.replace("\\", "/")
    m = re.match(r"^/([A-Za-z])(/|$)", p)
    if m and os.name == "nt":  # MSYS drive path /c/x -> c:/x
        p = m.group(1) + ":/" + p[3:]
    p = os.path.normpath(p).replace("\\", "/")
    return p.lower() if os.name == "nt" else p


def temp_roots():
    roots = []
    for v in _TEMP_VARS:
        if os.environ.get(v):
            roots.append(os.environ[v])
    try:
        import tempfile
        roots.append(tempfile.gettempdir())
    except Exception:
        pass
    roots += [d for d in os.environ.get("STUDIO_GUARD_SCRATCH", "").split(os.pathsep) if d]
    roots += ["/tmp", "/var/tmp"]
    return [_norm(r).rstrip("/") for r in roots if r]


def is_temp_path(target, cwd):
    t = target.strip().strip("'\"")
    if not t:
        return False
    for v in _TEMP_VARS:  # $TMPDIR/x, ${TMP}/x, $env:TEMP\x, %TEMP%\x
        for pat in (f"${v}", f"${{{v}}}", f"$env:{v}", f"%{v}%"):
            if t.lower().startswith(pat.lower()):
                val = os.environ.get(v)
                if not val:
                    return False
                t = val + t[len(pat):]
                break
    if "$" in t or "%" in t or "`" in t:  # any other expansion: cannot tell
        return False
    if not (os.path.isabs(t) or re.match(r"^/|^[A-Za-z]:[\\/]", t)):
        t = os.path.join(cwd or os.getcwd(), t)
    p = _norm(t)
    return any(p == r or p.startswith(r + "/") for r in temp_roots())


def _targets(regex, text, multi=False, ps=False):
    out = []
    for m in regex.finditer(text):
        if not multi:
            out.append(m.group(1))
            continue
        toks = re.findall(r"\"[^\"]*\"|'[^']*'|\S+", m.group(1))
        skip = False
        for tok in toks:
            if skip:
                skip = False
                continue
            if tok.startswith("-"):
                skip = ps and tok.lower() in PS_VALUE_OPTS
                continue
            out.append(tok)
            if ps:
                break  # first positional argument of Set-Content/Out-File is the path
    return out


def all_temp(targets, cwd):
    return bool(targets) and all(is_temp_path(t, cwd) for t in targets)


# ---- checks -------------------------------------------------------------------------------

def check_bash_like(cmd, is_ps, cwd=None):
    # PowerShell here-strings: drop bodies unless piped into an inline interpreter
    work = cmd
    if is_ps or "@'" in cmd or '@"' in cmd:
        has_here = bool(PS_HERE.search(work))
        if has_here:
            piped = bool(PIPE_TO_SCRIPT.search(PS_HERE.sub("", work)))
            stripped = PS_HERE.sub("@HERESTRING@", work)
            probe = blank_quotes(stripped)
            if PS_WRITE.search(probe) and (is_ps or PS_WRITE_CMDLET.search(probe)):
                tg = (_targets(PS_CMDLET_TARGET, stripped, multi=True, ps=True)
                      + _targets(PS_FILE_TARGET, stripped)
                      + _targets(REDIR_TARGET, stripped))  # extra matches only make it stricter
                if not all_temp(tg, cwd):
                    return "here-string written to a file"
            if piped and SCRIPT_WRITES.search(work):
                return "inline script via here-string writes files"
            work = stripped
    if is_ps and PS_REPLACE.search(work) and PS_WRITE_CMDLET.search(work):
        tg = _targets(PS_CMDLET_TARGET, work, multi=True, ps=True) + _targets(PS_FILE_TARGET, work)
        if not all_temp(tg, cwd):
            return "PowerShell -replace/.Replace + Set-Content/WriteAllText"

    blanked = blank_quotes(work)
    raw_lines = HEREDOC_QUOTED_TAG.sub(lambda m: m.group(1) + m.group(3), work).splitlines()
    kept_b, intros = split_heredocs(blanked)
    b_lines = blanked.splitlines()
    for i in intros:
        line, raw = b_lines[i], raw_lines[i] if i < len(raw_lines) else b_lines[i]
        if re.search(r"\bgit\b", line.split("<<")[0]) and not re.search(r"\b(cat|tee)\b", line):
            continue
        if re.search(r"\bcat\b", line) and FILE_REDIR.search(line):
            if not all_temp(_targets(REDIR_TARGET, raw), cwd):
                return "heredoc redirected into a file"
        if TEE_FILE.search(line):
            if not all_temp(_targets(TEE_TARGETS, raw, multi=True), cwd):
                return "heredoc piped into tee"
    if SED_I.search(kept_b):
        return "sed -i on files"
    if PERL_I.search(kept_b):
        return "perl -i on files"

    kept, _ = split_heredocs(work)
    probe = MSG_ARGS.sub("", kept)
    if INLINE_SCRIPT.search(probe) and SCRIPT_WRITES.search(probe):
        return "inline python/node script writes files"
    return None


POLL_REASON = (
    "Studio guard (G-456): short sleep-polling re-reads your whole context on every call. Wait in ONE "
    "call: run the build/test in the foreground with timeout 600000, or loop "
    "`until <done marker> || ! <process alive>; do sleep 15; done` with timeout 600000 "
    "(team-protocol: Long runs and tests). Set STUDIO_GUARD=off to bypass."
)
SLEEP_S = re.compile(r"(?:^|[;&|(\s])sleep\s+(\d+)", re.I)
PS_SLEEP_S = re.compile(r"\bStart-Sleep\b(?:\s+-s(?:econds)?)?\s+(\d+)", re.I)
LOOP = re.compile(r"(?:^|[;&|(\s])(?:until|while|for|foreach)\b|\bdo\s*\{", re.I)
LONG_WAIT_MS = 300000
SQ_STRING = re.compile(r"'[^'\n]*'")


def check_poll(cmd, tool_input):
    """Short polling: a sleep >= 5 s inside a loop, or a bare sleep >= 20 s, in a call whose
    timeout is under 5 min (default 2 min). Background launches are fine."""
    if tool_input.get("run_in_background"):
        return False
    try:
        timeout = int(tool_input.get("timeout") or 0)
    except (TypeError, ValueError):
        timeout = 0
    if timeout >= LONG_WAIT_MS:
        return False
    kept, _ = split_heredocs(cmd)
    # quoted data (commit messages, grep patterns, JSON for echo) is not a wait
    kept = SQ_STRING.sub("''", MSG_ARGS.sub("", kept))
    secs = [int(s) for s in SLEEP_S.findall(kept) + PS_SLEEP_S.findall(kept)]
    if not secs:
        return False
    return (bool(LOOP.search(kept)) and max(secs) >= 5) or max(secs) >= 20


def decide(payload):
    tool = payload.get("tool_name")
    if tool not in ("Bash", "PowerShell"):
        return None
    if not in_scope(payload):
        return None
    tool_input = payload.get("tool_input") or {}
    cmd = tool_input.get("command")
    if not isinstance(cmd, str) or not cmd.strip():
        return None
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    codex = "turn_id" in payload
    why = check_bash_like(cmd, tool == "PowerShell" or (codex and os.name == "nt"), cwd)
    if why:
        return f"{REASON} (matched: {why})"
    if codex:
        return None
    agent = payload.get("agent_type")
    studio_agent = isinstance(agent, str) and agent.startswith("studio:")
    if (studio_agent or os.environ.get("STUDIO_GUARD", "").lower() in ("all", "on")) \
            and check_poll(cmd, tool_input):
        return POLL_REASON  # G-456 is a studio-agent rule (team-protocol), not for the main thread
    return None


def main():
    try:
        payload = _PAYLOAD if _PAYLOAD is not None else json.load(sys.stdin)
        why = decide(payload)
        if why:
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": why,
                }
            }))
    except Exception:
        pass  # fail-open: any internal error lets the call through
    return 0


if __name__ == "__main__":
    sys.exit(main())
