#!/usr/bin/env python3
"""PreToolUse guard for Bash/PowerShell (lessons G-006, G-456). Stdlib only, fail-open.

G-456: denies short sleep-polling (sleep >= 5 s in a loop, or a bare sleep >= 20 s) unless the
call sets timeout >= 300000 or runs in the background; one long wait call beats many short ones.


Denies only clear cases of writing/patching files through the shell:
  - heredoc into cat/tee that writes a file; PowerShell here-string into Set-Content/Out-File/...
  - sed -i / perl -pi on files; PowerShell -replace/.Replace + Set-Content/WriteAllText
  - inline python/node (heredoc, -c, -e) whose script writes files
Allows: git commit -F - <<EOF, heredocs to read-only commands, plain one-liners.
Opt-out: env STUDIO_GUARD=off.
"""
import json
import os
import re
import sys

REASON = (
    "Studio guard (G-006): do not write or patch files through shell heredocs, here-strings, "
    "sed -i, or inline python/node scripts (encoding/escaping breaks, patches apply twice). "
    "Use the Edit/Write tools instead, one file per call. "
    "Set STUDIO_GUARD=off to bypass."
)

HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_]\w*)\1")
# a '>' that is a real file redirect (not 2>&1, >&2, >/dev/null, >(...), $null)
FILE_REDIR = re.compile(r"(?<![0-9&<>-])>>?\s*(?!&|/dev/null|\(|\$null)[^\s>&|;]")
TEE_FILE = re.compile(r"\btee\b\s+(?:-[A-Za-z]+\s+)*(?!/dev/null)[^\s|;&-]")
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


def split_heredocs(cmd):
    """Return (kept_text, intro_lines_with_heredoc). Heredoc bodies whose introducing line
    has no inline interpreter are dropped (they are stdin data, e.g. commit messages)."""
    lines = cmd.splitlines()
    out, intros, i = [], [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        m = HEREDOC.search(line)
        if m and "<<<" not in line:
            intros.append(line)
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


def check_bash_like(cmd, is_ps):
    # PowerShell here-strings: drop bodies unless piped into an inline interpreter
    work = cmd
    if is_ps or "@'" in cmd or '@"' in cmd:
        has_here = bool(PS_HERE.search(work))
        if has_here:
            piped = bool(PIPE_TO_SCRIPT.search(PS_HERE.sub("", work)))
            stripped = PS_HERE.sub("@HERESTRING@", work)
            if PS_WRITE.search(stripped) and (
                is_ps or PS_WRITE_CMDLET.search(stripped)
            ):
                return "here-string written to a file"
            if piped and SCRIPT_WRITES.search(work):
                return "inline script via here-string writes files"
            work = stripped
    if is_ps and PS_REPLACE.search(work) and PS_WRITE_CMDLET.search(work):
        return "PowerShell -replace/.Replace + Set-Content/WriteAllText"

    kept, intros = split_heredocs(work)
    for line in intros:
        if re.search(r"\bgit\b", line.split("<<")[0]) and not re.search(r"\b(cat|tee)\b", line):
            continue
        if re.search(r"\bcat\b", line) and FILE_REDIR.search(line):
            return "heredoc redirected into a file"
        if TEE_FILE.search(line):
            return "heredoc piped into tee"
    if SED_I.search(kept):
        return "sed -i on files"
    if PERL_I.search(kept):
        return "perl -i on files"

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
    if os.environ.get("STUDIO_GUARD", "").lower() == "off":
        return None
    tool = payload.get("tool_name")
    if tool not in ("Bash", "PowerShell"):
        return None
    tool_input = payload.get("tool_input") or {}
    cmd = tool_input.get("command")
    if not isinstance(cmd, str) or not cmd.strip():
        return None
    why = check_bash_like(cmd, tool == "PowerShell")
    if why:
        return f"{REASON} (matched: {why})"
    if check_poll(cmd, tool_input):
        return POLL_REASON
    return None


def main():
    try:
        payload = json.load(sys.stdin)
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
        pass  # fail-open
    return 0


if __name__ == "__main__":
    sys.exit(main())
