"""Run tasks through the Claude Agent SDK on the human's API key. COSTS MONEY.

Only for `studio:api-mode`, after the human turned it on. Python 3.10+, stdlib until `run`.
Key: per user, outside every repo (Windows: DPAPI-encrypted; elsewhere: file mode 600).
A project must be connected first (.claude/studio-api.json, no secrets).

  connect [--budget N] [--model ID] [--key NAME]   disconnect   status
  set-key | key-window | forget-key [--key NAME]
  run [--budget N] [--model ID] [--cwd DIR] [--read-only] [--mcp A,B] [--resume ID] < task

Exit: 0 ok, 1 run failed, 2 no key or bad usage, 3 wrong credential, 4 project not connected.
"""
import argparse
import asyncio
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path(os.environ.get("STUDIO_API_HOME") or Path.home() / ".claude" / "studio" / "api")
VENV = HOME / "venv"
VENV_PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
SPEND = HOME / "spend.jsonl"
CONFIG = Path(".claude") / "studio-api.json"
DEFAULTS = {"key": "default", "budget": 5.0, "model": "claude-opus-5-6"}
NESTED = "STUDIO_API_RUN"
WRITE_TOOLS = ["Bash", "PowerShell", "Edit", "Write", "NotebookEdit"]
READ_TOOLS = ["Read", "Glob", "Grep", "WebFetch", "WebSearch", "Skill", "Agent"]
NEVER = ["Bash(git push:*)", "PowerShell(git push:*)"]


def say(text):
    print(f"[api] {text}", file=sys.stderr)


# --- key store ---------------------------------------------------------------

def dpapi(name, data):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    src, dst = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
    func = getattr(ctypes.WinDLL("crypt32", use_last_error=True), name)
    if not func(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(dst)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(dst.data, dst.size)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(ctypes.cast(dst.data, ctypes.c_void_p))


def key_file(name):
    if not re.fullmatch(r"[\w-]{1,40}", name):
        sys.exit("[api] key name: letters, digits, - and _ only")
    return HOME / "keys" / f"{name}.bin"


def save_key(name, key):
    path = key_file(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        path.write_bytes(dpapi("CryptProtectData", key.encode()))
        return
    path.unlink(missing_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(key.encode())


def load_key(name):
    path = key_file(name)
    if not path.exists():
        return None
    data = path.read_bytes()
    return (dpapi("CryptUnprotectData", data) if os.name == "nt" else data).decode()


def set_key(name):
    if not sys.stdin.isatty():
        say("set-key needs the human's own terminal; use key-window")
        return 2
    print(f"Claude API key for '{name}'. Create it at https://platform.claude.com/keys/api-keys")
    print("The key is visible while you paste it. Empty line = cancel.\n")
    while True:
        # visible on purpose: hidden input (getpass) takes Ctrl+V as a control character on Windows
        key = clean_key(input("Paste the key and press Enter: "))
        if not key:
            print("Cancelled. Nothing saved.")
            return 2
        problem = key_problem(key)
        if problem is None:
            break
        print(f"  Not saved: {problem} Got {len(key)} characters. Try again.\n")
    save_key(name, key)
    os.system("cls" if os.name == "nt" else "clear")
    print(f"Saved: {key[:12]}...{key[-4:]} ({len(key)} characters). You can close this window.")
    return 0


def clean_key(text):
    """Drop what a paste can add: spaces, line breaks, control characters, quotes, a variable name."""
    text = "".join(c for c in text if c.isprintable() and not c.isspace())
    return text.removeprefix("ANTHROPIC_API_KEY=").strip("\"'")


def key_problem(key):
    if key.startswith("sk-ant-admin"):
        return "this is an Admin key; create a key on the API keys page."
    if not key.startswith("sk-ant-"):
        return "a Claude API key starts with sk-ant-."
    if "..." in key or "*" in key or len(key) < 40:
        return "this is a shortened key; the full one is shown once, when you create it."
    return None


def key_window(name):
    key_file(name)
    cmd = [sys.executable, str(Path(__file__).resolve()), "set-key", "--key", name]
    if os.name != "nt":
        say("ask the human to run in their own terminal: " + " ".join(f'"{c}"' for c in cmd))
        return 0
    subprocess.Popen(cmd + ["--pause"], creationflags=subprocess.CREATE_NEW_CONSOLE)
    say("a window is open: the human pastes the key there")
    return 0


# --- project -----------------------------------------------------------------

def find_root(start):
    start = Path(start).resolve()
    for folder in (start, *start.parents):
        if (folder / CONFIG).is_file():
            return folder
    return None


def load_config(root):
    return {**DEFAULTS, **json.loads((root / CONFIG).read_text(encoding="utf-8"))}


def install_sdk():
    if VENV_PY.exists() and subprocess.run([str(VENV_PY), "-c", "import claude_agent_sdk"],
                                           capture_output=True).returncode == 0:
        return
    say("installing the Agent SDK (once per computer)...")
    subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True, stdout=sys.stderr)
    subprocess.run([str(VENV_PY), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                    "claude-agent-sdk"], check=True, stdout=sys.stderr)


def connect(args):
    root = find_root(".") or Path.cwd()
    if root == Path.home():
        say("this is the home folder, not a project")
        return 2
    config = load_config(root) if (root / CONFIG).is_file() else dict(DEFAULTS)
    config.update({k: v for k in DEFAULTS if (v := getattr(args, k)) is not None})
    has_key = key_file(config["key"]).exists()
    install_sdk()
    (root / CONFIG).parent.mkdir(exist_ok=True)
    (root / CONFIG).write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    say(f"connected: {root} | {config['model']} | ${config['budget']:g} per run | key '{config['key']}'")
    return 0 if has_key else key_window(config["key"])


def month_spend():
    month, total, by_project = datetime.date.today().isoformat()[:7], 0.0, {}
    if SPEND.exists():
        for line in SPEND.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["date"].startswith(month):
                total += row["usd"]
                by_project[row["project"]] = by_project.get(row["project"], 0) + row["usd"]
    return month, total, by_project


def status():
    root = find_root(".")
    if root:
        config = load_config(root)
        print(f"project: connected ({root})\nmodel: {config['model']} | ${config['budget']:g} per run")
        print(f"key '{config['key']}': {'stored' if key_file(config['key']).exists() else 'MISSING'}")
    else:
        print("project: not connected")
    print(f"SDK: {'installed' if VENV_PY.exists() else 'not installed'}")
    month, total, by_project = month_spend()
    print(f"spent in {month} through this tool, estimate: ${total:.2f}")
    for project, usd in sorted(by_project.items(), key=lambda x: -x[1]):
        print(f"  ${usd:.2f}  {project}")
    print("exact balance: https://platform.claude.com/spending/billing")
    return 0


# --- run ---------------------------------------------------------------------

def clean_env():
    """Drop inherited credentials, endpoints and session variables: only our key may be used."""
    for name in list(os.environ):
        if name.upper().startswith(("ANTHROPIC_", "CLAUDE")):
            del os.environ[name]
    os.environ[NESTED] = "1"


async def run_task(args, config, root, task, key):
    from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ResultMessage,
                                  SystemMessage, ToolUseBlock, query)

    budget = args.budget if args.budget is not None else config["budget"]
    servers = [s.strip() for s in (args.mcp or "").split(",") if s.strip()]
    options = ClaudeAgentOptions(
        cwd=args.cwd or str(root),
        env={"ANTHROPIC_API_KEY": key},
        model=args.model or config["model"],
        max_budget_usd=budget,
        resume=args.resume,
        system_prompt={"type": "preset", "preset": "claude_code"},
        setting_sources=["user", "project", "local"],  # plugins, CLAUDE.md, agents, skills
        strict_mcp_config=not servers,
        max_buffer_size=sys.maxsize,  # no limit: at the SDK default of 1 MB one viewed image kills the run
        permission_mode="dontAsk",
        allowed_tools=READ_TOOLS + ([] if args.read_only else WRITE_TOOLS)
        + [f"mcp__{s}" for s in servers],
        disallowed_tools=NEVER + (WRITE_TOOLS if args.read_only else []),
    )
    result = None
    try:
        async for msg in query(prompt=task, options=options):
            if isinstance(msg, SystemMessage) and msg.subtype == "init":
                source = msg.data.get("apiKeySource")
                plugins = ", ".join(p["name"] for p in msg.data.get("plugins", []))
                say(f"credential: {source} | {msg.data.get('model')} | plugins: {plugins}")
                if source != "ANTHROPIC_API_KEY":
                    say("STOP: the run would not use the API key")
                    return 3
            elif isinstance(msg, AssistantMessage):
                for block in msg.content:
                    if isinstance(block, ToolUseBlock):
                        say(block.name)
            elif isinstance(msg, ResultMessage):
                result = msg
    except Exception as err:  # the SDK also raises after an error result
        if result is None:
            say(f"failed: {err}")
    if result is None:
        say("no result; the cost of this run is unknown, check the Console")
        return 1
    usd = result.total_cost_usd or 0.0
    with SPEND.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"date": datetime.date.today().isoformat(), "project": str(root),
                            "usd": round(usd, 4), "session": result.session_id}) + "\n")
    print(result.result or f"(no text: {result.subtype})")
    say(f"{'FAILED' if result.is_error else 'done'} ({result.subtype}) | ~${usd:.2f} of ${budget:g} | "
        f"month ~${month_spend()[1]:.2f} | continue: --resume {result.session_id}")
    return 1 if result.is_error else 0


def run(args):
    if os.environ.get(NESTED):
        say("already inside an API run: do the task yourself")
        return 2
    root = find_root(".")
    if root is None:
        say("this project is not connected")
        return 4
    config = load_config(root)
    key = load_key(config["key"])
    if key is None:
        say(f"no key '{config['key']}': run key-window")
        return 2
    if Path(sys.prefix).resolve() != VENV.resolve():
        install_sdk()
        return subprocess.run([str(VENV_PY), str(Path(__file__).resolve()), *sys.argv[1:]]).returncode
    task = "" if sys.stdin.isatty() else sys.stdin.buffer.read().decode("utf-8").strip()
    if not task:
        say("no task on stdin")
        return 2
    clean_env()
    return asyncio.run(run_task(args, config, root, task, key))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", line_buffering=True)
    p = argparse.ArgumentParser(description="Claude API runs for studio:api-mode")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("disconnect", "status"):
        sub.add_parser(name)
    for name in ("set-key", "key-window", "forget-key"):
        sub.add_parser(name).add_argument("--key")
    sub.choices["set-key"].add_argument("--pause", action="store_true")
    for name in ("connect", "run"):
        sub.add_parser(name).add_argument("--budget", type=float, help="USD per run")
        sub.choices[name].add_argument("--model")
    sub.choices["connect"].add_argument("--key")
    r = sub.choices["run"]
    r.add_argument("--cwd")
    r.add_argument("--read-only", action="store_true")
    r.add_argument("--mcp", help="comma-separated MCP server names")
    r.add_argument("--resume")
    args = p.parse_args()
    if getattr(args, "budget", None) is not None and not args.budget > 0:
        p.error("--budget must be above 0")

    if args.cmd == "connect":
        return connect(args)
    if args.cmd == "status":
        return status()
    if args.cmd == "run":
        return run(args)
    root = find_root(".")
    if args.cmd == "disconnect":
        if root:
            (root / CONFIG).unlink()
        say(f"disconnected: {root}" if root else "this project was not connected")
        return 0
    name = args.key or (load_config(root)["key"] if root else DEFAULTS["key"])
    if args.cmd == "forget-key":
        key_file(name).unlink(missing_ok=True)
        say(f"key '{name}' deleted here; revoke it in the Console too")
        return 0
    if args.cmd == "key-window":
        return key_window(name)
    code = set_key(name)
    if args.pause:
        input("Press Enter to close.")
    return code


if __name__ == "__main__":
    sys.exit(main())
