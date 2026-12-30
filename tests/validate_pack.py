#!/usr/bin/env python3
"""Validate the studio plugin against AUTHORING.md budgets, the Claude Code docs and integrity rules.

Usage: python tests/validate_pack.py [--strict] [--quiet] [--cli] [--stale [--months N]]
  --strict  warnings fail the run (exit 1); rules marked "new" are errors instead of warnings.
  --cli     also run `claude plugin validate` on the plugin and the marketplace (needs the CLI).
  --stale   only list fast-moving-fact markers "(as of YYYY-MM" older than N months (default 6);
            exit 1 if any.
Exit 1 on errors (or warnings with --strict).
Field lists and enums follow code.claude.com/docs/en/{sub-agents,skills,hooks,plugins-reference,
tools-reference} (as of 2026-12; CLI 2.1.349).
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugins", "studio")
MARKET = os.path.join(ROOT, ".claude-plugin", "marketplace.json")
ROSTER = """producer product-manager tech-lead-architect lead-game-designer qa-lead
business-analyst system-analyst data-analyst game-designer level-designer narrative-designer
economy-monetization-designer ux-ui-designer art-director technical-artist unity-developer
unity-ui-developer rust-engine-developer
dotnet-backend-developer frontend-developer multiplayer-network-engineer devops-sre-engineer
security-engineer code-reviewer qa-engineer release-platform-manager marketing-manager
liveops-manager compliance-advisor technical-writer team-recruiter team-coach
creature-designer hardsurface-designer environment-designer audio-designer
blender-mcp-artist blender-mcp-animator gmod-mapper tripo-creature-artist""".split()
SHARED = ["motion-atlas", "team-protocol", "orchestrator", "stack-unity", "stack-dotnet", "domain-igaming",
          "domain-f2p-liveops", "domain-multiplayer", "domain-pc-console", "unity-performance",
          "blender-mcp", "mcp-live-apps", "api-mode"]
# workflow skills that share a name with an agent: described trigger-first, not as role playbooks
WORKFLOW_ROLES = {"team-coach", "team-recruiter"}
# roles whose playbook lives in the agent body (agents/<role>.md); skills/<role>/ keeps only
# references/, templates/, scripts/ (no SKILL.md: never listed to the main thread)
ROLES = [r for r in ROSTER if r not in WORKFLOW_ROLES]
ROLE_SECTIONS = ["Inputs → Outputs", "Read before you work", "Procedure", "Quality bar",
                 "Risks & anti-patterns", "Owns", "Not mine", "Handoffs", "References (read on demand)"]
TP_ROLE_LINK_RULE = "roles are agents, not skills"
PRELOAD_NEEDS_WHY = re.compile(r"^(?:stack-|domain-)|^unity-performance$")
MCP_BASE = {"blender-mcp", "mcp-live-apps"}  # agents that inherit tools must preload one
WORKFLOWS = ["kickoff", "feature", "bugfix", "release", "status", "risk-review", "retro", "onboard",
             "codex-setup"]
LEADS = {"producer", "product-manager", "tech-lead-architect", "lead-game-designer", "qa-lead"}

# --- docs: sub-agents "Supported frontmatter fields" ---
AGENT_KEYS = {"name", "description", "tools", "disallowedTools", "model", "permissionMode", "maxTurns",
              "autoCompactWindow", "skills", "mcpServers", "hooks", "memory", "background",
              "omitClaudeMd", "effort", "isolation", "color", "initialPrompt", "experimental"}
AGENT_KEYS_IGNORED_IN_PLUGINS = {"hooks", "mcpServers", "permissionMode", "initialPrompt"}
# --- docs: skills "Frontmatter reference" ---
SKILL_KEYS = {"name", "description", "when_to_use", "argument-hint", "arguments",
              "disable-model-invocation", "user-invocable", "allowed-tools", "disallowed-tools",
              "model", "effort", "context", "agent", "background", "hooks", "paths", "shell",
              "metadata", "license", "compatibility"}
MODEL_ALIASES = {"opus", "sonnet", "haiku", "fable", "inherit"}
MODEL_ID = re.compile(r"^claude-[a-z0-9.-]+$")
EFFORTS = {"low", "medium", "high", "xhigh", "max"}
COLORS = {"red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"}
# --- docs: tools-reference (built-in tool names); MultiEdit is gone ---
TOOLS = {"Agent", "AskUserQuestion", "Bash", "CronCreate", "CronDelete", "CronList", "Edit",
         "EnterPlanMode", "EnterWorktree", "ExitPlanMode", "ExitWorktree", "Glob", "Grep", "LSP",
         "ListMcpResourcesTool", "Monitor", "NotebookEdit", "PowerShell", "Read", "ReadMcpResourceTool",
         "SendMessage", "Skill", "TaskCreate", "TaskGet", "TaskList", "TaskOutput", "TaskStop",
         "TaskUpdate", "TodoWrite", "ToolSearch", "WebFetch", "WebSearch", "Write", "Workflow"}
MCP_TOOL = re.compile(r"^mcp__[\w-]+(__[\w*-]+)?$")
# --- docs: hooks ---
HOOK_EVENTS = {"SessionStart", "SessionEnd", "UserPromptSubmit", "PreToolUse", "PostToolUse",
               "PostToolUseFailure", "PermissionRequest", "PermissionDenied", "Notification", "Stop",
               "StopFailure", "SubagentStart", "SubagentStop", "PreCompact", "PostCompact",
               "TaskCreated", "TaskCompleted", "TeammateIdle", "InstructionsLoaded", "ConfigChange",
               "CwdChanged", "FileChanged", "WorktreeCreate", "WorktreeRemove", "Elicitation",
               "ElicitationResult", "PreModelSwitch", "PostModelSwitch", "Interrupt"}
TOOL_EVENTS = {"PreToolUse", "PostToolUse", "PostToolUseFailure", "PermissionRequest", "PermissionDenied"}
HOOK_TYPES = {"command", "http", "mcp_tool", "prompt", "agent"}
# --- docs: plugins-reference "Fields" ---
PLUGIN_KEYS = {"$schema", "name", "displayName", "version", "description", "author", "homepage",
               "repository", "license", "keywords", "metadata", "icon", "documentationUrl", "supportUrl",
               "privacyPolicyUrl", "termsOfServiceUrl", "defaultEnabled", "engines", "dependencies",
               "network", "userConfig", "types", "channels", "skills", "commands", "agents", "hooks",
               "mcpServers", "lspServers", "outputStyles", "workflows", "experimental"}
KEBAB = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
CYR = re.compile(r"[Ѐ-ӿ]")
PATH_VAR = re.compile(r"\$\{CLAUDE_(?:PLUGIN_ROOT|SKILL_DIR)\}")
# a real machine path (placeholders such as C:\Users\<you>\ or C:/Users/... are fine)
MACHINE_PATH = re.compile(r"\b[A-Z]:[/\\](?:Users[/\\](?![<.])|General\b|claude-temp\b)|/c/Users/(?![<.])")
STALE_MARK = re.compile(r"\bas of (20\d\d)-(\d\d)\b")
USE_CLAUSE = re.compile(r"\bUse (?:when|for)\b")

errors, warnings = [], []
STRICT = "--strict" in sys.argv


def err(m):
    errors.append(m)


def warn(m):
    warnings.append(m)


def new(m):
    """Rules added in quality pass 1.22: warn now, error under --strict (others are still migrating)."""
    (err if STRICT else warn)(m)


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def frontmatter(text, path):
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        err(f"{path}: missing YAML frontmatter")
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        mm = re.match(r"^([A-Za-z_$-][\w$-]*):\s*(.*)$", line)
        if mm:
            k, v = mm.group(1), mm.group(2).strip()
            if v[:1] in ("'", '"'):
                v = v[1:-1] if len(v) > 1 and v[-1] == v[0] else v
            elif ": " in v or " #" in v:
                err(f"{path}: frontmatter '{k}' has unquoted ': ' or ' #' (YAML breaks; quote it)")
            fm[k] = v
    return fm, text[m.end():]


def parse_list(v):
    v = v.strip()
    if v.startswith("["):
        v = v.strip("[]")
    return [x.strip().strip("'\"") for x in v.split(",") if x.strip()]


def rel(p):
    return os.path.relpath(p, ROOT).replace("\\", "/")


def check_keys(fm, allowed, path, kind):
    for k in fm:
        if k not in allowed:
            new(f"{path}: unknown {kind} frontmatter key '{k}' (Claude Code ignores it silently)")


def check_model_effort(fm, path):
    m = fm.get("model")
    if m is not None and m not in MODEL_ALIASES and not MODEL_ID.match(m):
        err(f"{path}: model '{m}' is not an alias ({'/'.join(sorted(MODEL_ALIASES))}) or a claude-* id")
    e = fm.get("effort")
    if e is not None and e not in EFFORTS:
        new(f"{path}: effort '{e}' not in {sorted(EFFORTS)}")


def check_plugin_paths(text, path):
    """${CLAUDE_PLUGIN_ROOT}/skills/<skill>/<sub>/<file> (or skills/<skill>/...) must exist.
    Returns text with those paths removed (so the per-skill relative scan does not see them)."""
    pat = re.compile(r"(\$\{CLAUDE_PLUGIN_ROOT\}/)?\bskills/([\w-]+)/((?:references|templates|scripts)/[\w./-]*[\w-])")
    for var, sk, sub in set(pat.findall(text)):
        if not var and not os.path.isdir(os.path.join(PLUGIN, "skills", sk)):
            continue  # another repo's path (e.g. a vendored source in ## Sources)
        target = os.path.join(PLUGIN, "skills", sk, sub)
        if not (os.path.isfile(target) or os.path.isdir(target)
                or os.path.isfile(target + ".py") or os.path.isfile(target + ".md")):
            err(f"{path}: references missing file skills/{sk}/{sub}")
    return pat.sub("", text)


def check_folder_files(sdir, s, body, owner):
    """references/ + templates/ of skill folder s: each .md is named in `body` (the SKILL.md body, or the
    agent body for a role), within size, has ## Sources, no path variables, case-file header."""
    for sub in ("references", "templates"):
        d = os.path.join(sdir, s, sub)
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            fp = os.path.join(d, fn)
            if os.path.isdir(fp):
                continue
            is_md = fn.endswith(".md")
            if is_md and f"{sub}/{fn}" not in body:
                warn(f"skills/{s}/{sub}/{fn}: not listed in {owner} (unreachable)")
            if not is_md:
                continue  # data files (json, csv...) are read by scripts, not listed or sourced
            t = read(fp)
            n = t.count("\n") + 1
            if sub == "references":
                if n > 450:
                    err(f"{rel(fp)}: {n} lines > 450")
                elif n > 350:
                    warn(f"{rel(fp)}: {n} lines > 350")
                if "## Sources" not in t:
                    warn(f"{rel(fp)}: no '## Sources' section")
                if PATH_VAR.search(t):
                    new(f"{rel(fp)}: ${{CLAUDE_PLUGIN_ROOT}}/${{CLAUDE_SKILL_DIR}} is not substituted in "
                        f"references (Read tool) nor set in Bash; put the path in SKILL.md / agent body")
                if fn.startswith("case-") and not t.startswith("Read when:"):
                    new(f"{rel(fp)}: case file must start with 'Read when: <condition>'")
                check_plugin_paths(t, rel(fp))


def check_local_paths(sdir, s, body, path):
    """Plugin-root paths anywhere, then relative references|templates|scripts paths of folder s."""
    local = check_plugin_paths(body, path)
    for ref in set(re.findall(r"\b((?:references|templates|scripts)/[\w./-]+\.(?:md|py|json|cs|yml|yaml|txt))", local)):
        if not os.path.isfile(os.path.join(sdir, s, ref)) and \
                not os.path.isfile(os.path.join(sdir, "team-protocol", ref)):
            err(f"{path}: references missing file {ref}")


def check_handoffs(body, path):
    hm = re.search(r"## Handoffs\n(.*?)(\n## |\Z)", body, re.S)
    if hm:
        for tgt in re.findall(r"→\s*([a-z][a-z-]+)", hm.group(1)):
            if tgt not in ROSTER and tgt not in ("orchestrator", "human", "user"):
                err(f"{path}: handoff to unknown role '{tgt}'")


def check_role_body(a, body, path):
    """Agent body of a role = its playbook (AUTHORING "Agent body (role playbook)")."""
    files = "${CLAUDE_PLUGIN_ROOT}/skills/%s/" % a
    if not re.search(r"^Playbook files .*" + re.escape(files), body, re.M):
        err(f"{path}: no 'Playbook files ... `{files}`' line (relative paths unresolvable)")
    if "${CLAUDE_SKILL_DIR}" in body:
        err(f"{path}: ${{CLAUDE_SKILL_DIR}} is not substituted in agent bodies; use {files}")
    heads = re.findall(r"^## (.+)$", body, re.M)
    pos = []
    for h in ROLE_SECTIONS:
        i = next((k for k, x in enumerate(heads) if x == h or x.startswith(h + " ")), None)
        if i is None:
            err(f"{path}: missing section '## {h}'")
        else:
            pos.append(i)
    if pos != sorted(pos):
        err(f"{path}: sections out of order (want {' / '.join(ROLE_SECTIONS)})")
    if os.path.isdir(os.path.join(PLUGIN, "skills", a, "references")):
        m = re.search(r"^## Read before you work\n(.*?)(?=^## )", body, re.S | re.M)
        if not m:
            warn(f"{path}: no '## Read before you work' map")
        elif not re.search(r"references/[\w.-]+\.md", m.group(1)):
            warn(f"{path}: 'Read before you work' maps no references")
    lines, chars = body.count("\n"), len(body)
    if lines > 170 or chars > 12000:
        err(f"{path}: role body {lines} lines / {chars} chars > 170 / 12,000")
    elif lines > 140 or chars > 10000:
        warn(f"{path}: role body {lines} lines / {chars} chars > 140 / 10,000")


def check_description_skill(s, desc, hidden, path):
    if hidden:
        if len(desc) > 160:
            new(f"{path}: command description {len(desc)} chars > 160")
        return
    if "<" in desc or ">" in desc:
        new(f"{path}: angle brackets in description (render as &lt; &gt;)")
    if len(desc) > 160:
        new(f"{path}: shared/workflow skill description {len(desc)} chars > 160")
    m = USE_CLAUSE.search(desc)
    if not m or m.start() > 100:
        new(f"{path}: 'Use when/for' must start within the first 100 chars "
            f"(found at {m.start() if m else 'none'})")


def check_description_agent(desc, path):
    if len(desc) > 200:
        new(f"{path}: agent description {len(desc)} chars > 200")
    i = desc.find("Use for")
    if i < 0 or i > 100:
        new(f"{path}: 'Use for' must start within the first 100 chars (found at {i if i >= 0 else 'none'})")
    if "<" in desc or ">" in desc:
        new(f"{path}: angle brackets in description (render as &lt; &gt;)")


def check_hooks():
    p = os.path.join(PLUGIN, "hooks", "hooks.json")
    if not os.path.isfile(p):
        return
    try:
        cfg = json.loads(read(p))
    except ValueError as e:
        err(f"{rel(p)}: invalid JSON ({e})")
        return
    if not isinstance(cfg, dict) or not isinstance(cfg.get("hooks"), dict):
        err(f"{rel(p)}: needs a top-level \"hooks\" object (event map)")
        return
    for ev, matchers in cfg["hooks"].items():
        if ev not in HOOK_EVENTS:
            new(f"{rel(p)}: unknown hook event '{ev}'")
        if not isinstance(matchers, list):
            err(f"{rel(p)}: {ev} must be a list of matcher groups")
            continue
        for g in matchers:
            mt = g.get("matcher", "")
            if ev in TOOL_EVENTS and re.fullmatch(r"[\w |,-]*", mt or ""):
                for name in filter(None, re.split(r"[|,]\s*", mt)):
                    if name.strip() not in TOOLS and not name.startswith("mcp__"):
                        new(f"{rel(p)}: {ev} matcher names unknown tool '{name.strip()}'")
            for h in g.get("hooks", []):
                t = h.get("type")
                if t not in HOOK_TYPES:
                    err(f"{rel(p)}: {ev} hook type '{t}' invalid")
                if t != "command":
                    continue
                cmd = h.get("command")
                if not isinstance(cmd, str) or not cmd.strip():
                    err(f"{rel(p)}: {ev} command hook without command")
                    continue
                args = h.get("args")
                if args is not None:
                    if not (isinstance(args, list) and all(isinstance(a, str) for a in args)):
                        err(f"{rel(p)}: {ev} args must be a list of strings")
                    elif " " in cmd and "/" not in cmd and "\\" not in cmd:
                        err(f"{rel(p)}: {ev} exec-form command '{cmd}' has spaces (move tokens to args)")
                elif re.search(r'(?<!")\$\{CLAUDE_PLUGIN_(?:ROOT|DATA)\}', cmd):
                    err(f"{rel(p)}: {ev} shell-form command has an unquoted plugin path variable")
                for ref in re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", cmd + " " + " ".join(args or [])):
                    if not os.path.isfile(os.path.join(PLUGIN, ref)):
                        err(f"{rel(p)}: {ev} references missing file {ref}")
                to = h.get("timeout")
                if to is not None and not (isinstance(to, (int, float)) and 0 < to <= 600):
                    new(f"{rel(p)}: {ev} timeout {to} (seconds) outside 1..600")


def check_codex(skill_meta):
    """Codex side: manifest in step with Claude's, hook files exist, command skills stay human-only."""
    p = os.path.join(PLUGIN, ".codex-plugin", "plugin.json")
    try:
        cj = json.loads(read(p))
        pj = json.loads(read(os.path.join(PLUGIN, ".claude-plugin", "plugin.json")))
        hooks = read(os.path.join(PLUGIN, cj["hooks"]))
        json.loads(hooks)
    except (OSError, ValueError, KeyError) as e:
        err(f"{rel(p)}: manifest or hooks unreadable ({e!r})")
        return
    for k in ("name", "version"):
        if cj.get(k) != pj.get(k):
            err(f"{rel(p)}: {k} {cj.get(k)} != .claude-plugin/plugin.json {pj.get(k)}")
    for ref in set(re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", hooks)):
        if not os.path.isfile(os.path.join(PLUGIN, ref)):
            err(f"{rel(p)}: hooks reference missing file {ref}")
    for s, fm in skill_meta.items():  # Codex ignores disable-model-invocation
        y = os.path.join(PLUGIN, "skills", s, "agents", "openai.yaml")
        if fm.get("disable-model-invocation", "").lower() == "true" and not (
                os.path.isfile(y) and "allow_implicit_invocation: false" in read(y)):
            err(f"skills/{s}: command skill needs agents/openai.yaml with allow_implicit_invocation: false (Codex)")


def check_manifests():
    p = os.path.join(PLUGIN, ".claude-plugin", "plugin.json")
    try:
        pj = json.loads(read(p))
    except (OSError, ValueError) as e:
        err(f"{rel(p)}: unreadable ({e})")
        return
    for k in pj:
        if k not in PLUGIN_KEYS:
            new(f"{rel(p)}: unknown top-level field '{k}' (stripped at load)")
    if not KEBAB.match(str(pj.get("name", ""))):
        err(f"{rel(p)}: name '{pj.get('name')}' missing or not kebab-case")
    if not isinstance(pj.get("version"), str):
        warn(f"{rel(p)}: version missing")
    if not isinstance(pj.get("author", {}).get("name"), str):
        warn(f"{rel(p)}: author.name missing")
    eng = pj.get("engines")
    if eng is not None and not (isinstance(eng, dict) and isinstance(eng.get("claude-code"), str)):
        err(f"{rel(p)}: engines must be {{\"claude-code\": \"<semver range>\"}}")
    if not os.path.isfile(MARKET):
        return
    try:
        mk = json.loads(read(MARKET))
    except ValueError as e:
        err(f"{rel(MARKET)}: invalid JSON ({e})")
        return
    if not KEBAB.match(str(mk.get("name", ""))):
        err(f"{rel(MARKET)}: name missing or not kebab-case")
    if not isinstance(mk.get("owner", {}).get("name"), str):
        err(f"{rel(MARKET)}: owner.name missing")
    entries = mk.get("plugins")
    if not isinstance(entries, list) or not entries:
        err(f"{rel(MARKET)}: plugins must be a non-empty list")
        return
    for e in entries:
        src = e.get("source")
        if isinstance(src, str):
            if not src.startswith("./"):
                err(f"{rel(MARKET)}: plugin '{e.get('name')}' relative source must start with ./")
            elif not os.path.isdir(os.path.join(ROOT, src)):
                err(f"{rel(MARKET)}: plugin '{e.get('name')}' source {src} not found")
            elif os.path.normpath(os.path.join(ROOT, src)) == os.path.normpath(PLUGIN) \
                    and e.get("name") != pj.get("name"):
                err(f"{rel(MARKET)}: entry name '{e.get('name')}' != plugin.json name '{pj.get('name')}'")
        elif not isinstance(src, dict):
            err(f"{rel(MARKET)}: plugin '{e.get('name')}' has no source")
        if "version" in e and e["version"] != pj.get("version"):
            warn(f"{rel(MARKET)}: entry version {e['version']} != plugin.json {pj.get('version')}")


def run_cli():
    exe = shutil.which("claude")
    if not exe:
        warn("--cli: `claude` not on PATH, skipped `claude plugin validate`")
        return
    for target in (PLUGIN, ROOT):
        p = subprocess.run([exe, "plugin", "validate", target], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        out = (p.stdout + p.stderr).strip()
        tail = out.splitlines()[-1] if out else ""
        print(f"claude plugin validate {rel(target) or '.'}: rc={p.returncode} {tail}")
        if p.returncode != 0:
            err(f"claude plugin validate {rel(target) or '.'} failed:\n{out}")
        elif "warning" in out.lower():
            warn(f"claude plugin validate {rel(target) or '.'}: {out}")


def stale(months):
    today = datetime.date.today()
    limit = today.year * 12 + today.month - months
    hits = []
    for dp, _, fns in os.walk(PLUGIN):
        for fn in fns:
            if not fn.endswith((".md", ".json", ".py")):
                continue
            fp = os.path.join(dp, fn)
            for i, line in enumerate(read(fp).splitlines(), 1):
                for y, m in STALE_MARK.findall(line):
                    if int(y) * 12 + int(m) < limit:
                        hits.append(f"{rel(fp)}:{i}: as of {y}-{m}: {line.strip()[:110]}")
    for h in hits:
        print("STALE", h)
    print(f"{len(hits)} fast-moving facts older than {months} months (re-verify, then update the marker)")
    return 1 if hits else 0


def main():
    quiet = "--quiet" in sys.argv
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if "--stale" in sys.argv:
        months = int(sys.argv[sys.argv.index("--months") + 1]) if "--months" in sys.argv else 6
        return stale(months)
    sdir = os.path.join(PLUGIN, "skills")
    adir = os.path.join(PLUGIN, "agents")
    skills = sorted(d for d in os.listdir(sdir) if os.path.isdir(os.path.join(sdir, d)))
    agents = sorted(f[:-3] for f in os.listdir(adir) if f.endswith(".md"))
    listing_chars = 0
    skill_meta = {}

    for s in skills:
        p = os.path.join(sdir, s, "SKILL.md")
        if s in ROLES:
            if os.path.isfile(p):
                err(f"{rel(p)}: role playbook must live in agents/{s}.md (a role SKILL.md is listed "
                    f"to the main thread every turn)")
            if s in agents:
                _, abody = frontmatter(read(os.path.join(adir, s + ".md")), f"agents/{s}.md")
                check_folder_files(sdir, s, abody, f"agents/{s}.md")
            else:
                err(f"skills/{s}: role folder without agents/{s}.md")
            continue
        if not os.path.isfile(p):
            err(f"skills/{s}: no SKILL.md")
            continue
        text = read(p)
        fm, body = frontmatter(text, rel(p))
        skill_meta[s] = fm
        check_keys(fm, SKILL_KEYS, rel(p), "skill")
        check_model_effort(fm, rel(p))
        if fm.get("name") != s:
            err(f"{rel(p)}: name '{fm.get('name')}' != folder '{s}'")
        desc = fm.get("description", "")
        hidden = fm.get("disable-model-invocation", "").lower() == "true"
        if not desc:
            err(f"{rel(p)}: empty description")
        elif len(desc) + len(fm.get("when_to_use", "")) > 1536:
            err(f"{rel(p)}: description + when_to_use > 1,536 chars (listing cap)")
        check_description_skill(s, desc, hidden, rel(p))
        if not hidden:
            listing_chars += len(s) + len(desc) + len(fm.get("when_to_use", ""))
        lines = text.count("\n") + 1
        lim = 160 if s in WORKFLOWS or s in ("orchestrator",) else 130
        if lines > lim + 30:
            err(f"{rel(p)}: {lines} lines > {lim + 30}")
        elif lines > lim:
            warn(f"{rel(p)}: {lines} lines > {lim}")
        if len(text) > 9000:
            err(f"{rel(p)}: {len(text)} chars > 9000")
        # the two always-loaded core skills carry the check levels, worth ~200 tokens more (2026-12-22)
        elif len(text) > (soft := 7800 if s in ("orchestrator", "team-protocol") else 7000):
            warn(f"{rel(p)}: {len(text)} chars > {soft}")
        # referenced files exist: plugin-root paths into any skill, then this skill's relative paths
        check_local_paths(sdir, s, body, rel(p))
        check_folder_files(sdir, s, body, "SKILL.md")
        # cross-skill refs
        for x in set(re.findall(r"studio:([a-z0-9-]+)", body)):
            if x not in skills and x not in agents:
                err(f"{rel(p)}: unknown studio:{x}")
        check_handoffs(body, rel(p))

    # cyrillic + machine paths scan
    for dp, _, fns in os.walk(PLUGIN):
        for fn in fns:
            if fn.endswith((".md", ".json", ".py")) and fn != "README.ru.md":
                fp = os.path.join(dp, fn)
                t = read(fp)
                if CYR.search(t):
                    line = next(i for i, l in enumerate(t.splitlines(), 1) if CYR.search(l))
                    warn(f"{rel(fp)}:{line}: Cyrillic text (token cost)")
                if fn.endswith(".md") and fn != "AUTHORING.md" and MACHINE_PATH.search(t):
                    line = next(i for i, l in enumerate(t.splitlines(), 1) if MACHINE_PATH.search(l))
                    new(f"{rel(fp)}:{line}: machine-specific path in a playbook (use args/env/config)")

    orch = read(os.path.join(sdir, "orchestrator", "SKILL.md")) if "orchestrator" in skills else ""
    agent_listing = 0
    for a in agents:
        p = os.path.join(adir, a + ".md")
        text = read(p)
        fm, body = frontmatter(text, rel(p))
        check_keys(fm, AGENT_KEYS, rel(p), "agent")
        for k in AGENT_KEYS_IGNORED_IN_PLUGINS & set(fm):
            new(f"{rel(p)}: '{k}' is ignored for plugin subagents")
        if fm.get("name") != a:
            err(f"{rel(p)}: name '{fm.get('name')}' != file '{a}'")
        desc = fm.get("description", "")
        agent_listing += len(a) + len(desc)
        if not desc:
            err(f"{rel(p)}: empty description")
        check_description_agent(desc, rel(p))
        if fm.get("model") is None:
            err(f"{rel(p)}: model missing")
        check_model_effort(fm, rel(p))
        if fm.get("color") is not None and fm["color"] not in COLORS:
            new(f"{rel(p)}: color '{fm['color']}' not in {sorted(COLORS)}")
        if a in LEADS and fm.get("model") != "opus":
            warn(f"{rel(p)}: lead not on opus")
        # run-length caps: the token cost of a run grows with turns x context (AUTHORING "Work budget")
        mt, acw = fm.get("maxTurns", ""), fm.get("autoCompactWindow", "")
        if not mt.isdigit() or not 10 <= int(mt) <= 150:
            err(f"{rel(p)}: maxTurns '{mt}' missing or outside 10..150")
        if not acw.isdigit() or not 100000 <= int(acw) <= 250000:
            err(f"{rel(p)}: autoCompactWindow '{acw}' missing or outside 100000..250000")
        tools = parse_list(fm.get("tools", ""))
        bad = [t for t in tools if t not in TOOLS and not MCP_TOOL.match(t)]
        if bad:
            err(f"{rel(p)}: unknown tools {bad}")
        denied = parse_list(fm.get("disallowedTools", ""))
        bad = [t for t in denied if t not in TOOLS and not MCP_TOOL.match(t)]
        if bad:
            err(f"{rel(p)}: unknown disallowedTools {bad}")
        if "tools" not in fm:
            # MCP-capable role: inherits every session tool; disallowedTools keeps the old whitelist intent
            if a not in LEADS and "Agent" not in denied:
                err(f"{rel(p)}: no tools line and Agent not in disallowedTools (specialist could spawn agents)")
            if not MCP_BASE & set(parse_list(fm.get("skills", ""))):
                warn(f"{rel(p)}: inherits tools but preloads no MCP base skill {sorted(MCP_BASE)}")
            if "No `tools:` line on purpose" not in body:
                warn(f"{rel(p)}: inherits tools but body does not say so (body must match tools)")
            if "Bash" in denied and re.search(r"\bBash\b", body):
                warn(f"{rel(p)}: Bash is disallowed but the body mentions Bash")
        if a in LEADS and ("Agent" in denied or ("tools" in fm and "Agent" not in tools)):
            warn(f"{rel(p)}: lead without Agent tool")
        preloads = parse_list(fm.get("skills", ""))
        for sk in preloads:
            if sk in ROLES:
                err(f"{rel(p)}: preloads role '{sk}': role playbooks live in agent bodies, there is no "
                    f"such skill (Claude Code skips it silently)")
            elif sk not in skills:
                err(f"{rel(p)}: preloads unknown skill '{sk}'")
            elif skill_meta.get(sk, {}).get("disable-model-invocation", "").lower() == "true":
                err(f"{rel(p)}: preloads '{sk}' which has disable-model-invocation")
            if PRELOAD_NEEDS_WHY.search(sk) and not re.search(rf"^Preloads `{re.escape(sk)}`: \S", body, re.M):
                new(f"{rel(p)}: preloads '{sk}' without a body line 'Preloads `{sk}`: <why>' (AUTHORING)")
        if len(preloads) > 32:
            err(f"{rel(p)}: more than 32 preloaded skills (rest ignored)")
        if "team-protocol" not in preloads:
            err(f"{rel(p)}: does not preload team-protocol")
        if a in ROLES:
            check_role_body(a, body, rel(p))
            check_handoffs(body, rel(p))
        elif body.count("\n") > 32:
            warn(f"{rel(p)}: body {body.count(chr(10))} lines > 32")
        hrm = re.search(r"^Hard rules:\n((?:- .*\n(?:  .*\n)*)+)", body, re.M)
        if hrm and len(re.findall(r"^- ", hrm.group(1), re.M)) > 6:
            warn(f"{rel(p)}: {len(re.findall(r'^- ', hrm.group(1), re.M))} hard rules > 6")
        if a not in ROSTER:
            err(f"{rel(p)}: agent not in roster")
        if orch and f"| {a}" not in orch and f" {a} " not in orch:
            err(f"{rel(p)}: agent missing from orchestrator routing table")
        if a in ROLES:
            check_local_paths(sdir, a, body, rel(p))
        else:
            check_plugin_paths(body, rel(p))
        for x in set(re.findall(r"studio:([a-z0-9-]+)", body)):
            if x not in skills and x not in agents:
                err(f"{rel(p)}: unknown studio:{x}")

    check_hooks()
    check_manifests()
    check_codex(skill_meta)
    if "--cli" in sys.argv:
        run_cli()

    missing_agents = [r for r in ROSTER if r not in agents]
    missing_skills = [r for r in SHARED + WORKFLOWS + sorted(WORKFLOW_ROLES) if r not in skills]
    tp = os.path.join(sdir, "team-protocol", "SKILL.md")
    if os.path.isfile(tp) and TP_ROLE_LINK_RULE not in read(tp):
        err("skills/team-protocol/SKILL.md: lost the role knowledge-link rule ('studio:<role>' (<topic>) "
            "-> skills/<role>/references/<topic>.md); ~90 links would dangle")
    (err if STRICT else warn)(f"missing agents: {missing_agents}") if missing_agents else None
    (err if STRICT else warn)(f"missing skills: {missing_skills}") if missing_skills else None

    n_sk = sum(os.path.isfile(os.path.join(sdir, s, "SKILL.md")) for s in skills)
    print(f"skills: {n_sk} (+ {len(skills) - n_sk} role knowledge folders)  agents: {len(agents)}")
    print(f"listing cost: skills ~{listing_chars} chars (~{listing_chars // 4} tok), "
          f"agents ~{agent_listing} chars (~{agent_listing // 4} tok) per turn")
    if not quiet:
        for w in warnings:
            print("WARN ", w)
    for e in errors:
        print("ERROR", e)
    print(f"{len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors or (STRICT and warnings) else 0


if __name__ == "__main__":
    sys.exit(main())
