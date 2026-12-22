#!/usr/bin/env python3
"""Build the "playbook in the agent body" A/B variant of the studio plugin.

Usage: python tests/ab/make_variant_agentbody.py --src <plugin dir> --dst <out plugin dir> [--force] [--relpaths]
  --relpaths  ablation: keep "Read before you work" rows relative (only the files-folder line resolves them)

For every role (a skill folder whose name equals an agent name, except the workflow skills
team-coach and team-recruiter):
  - the SKILL.md body is appended to agents/<role>.md, ordered: identity + mission, the agent's own
    hard rules, then Inputs/Outputs, Read before you work, Procedure, Quality bar, Risks, scope
    (Owns / Not mine), Handoffs, References; the return-contract line goes last;
  - the role leaves the agent's `skills:` line (and any other agent's `skills:` line);
  - skills/<role>/SKILL.md is deleted; references/, templates/, scripts/ stay where they are;
  - paths: one line names the files folder `${CLAUDE_PLUGIN_ROOT}/skills/<role>/` (substituted in
    agent bodies; probe 2026-12-16, CLI 2.1.349); rows of "Read before you work" get full paths.
Shared text: team-protocol gets a rule that resolves `studio:<role>` (<topic>) knowledge links to a
file path; "playbook in `studio:<role>`" becomes "the `studio:<role>` agent". The script never
writes into --src. Re-runnable: --force replaces --dst.
"""
import argparse
import os
import re
import shutil
import sys

WORKFLOW_ROLES = {"team-coach", "team-recruiter"}
FILES_VAR = "${{CLAUDE_PLUGIN_ROOT}}/skills/{role}"
# body order after the agent's own text (identity, hard rules); unknown sections keep their order at the end
ORDER = ["Inputs → Outputs", "Read before you work", "Procedure", "Quality bar", "Risks & anti-patterns",
         "Owns", "Not mine", "Handoffs", "References (read on demand)"]
REL_PATH = re.compile(r"(?<![\w/.$}-])((?:references|templates|scripts|data)/[\w./-]+)")
TP_RULE = ("- Knowledge links to a role, `studio:<role>` (<topic>): roles are agents, not skills. Read "
           "`${CLAUDE_PLUGIN_ROOT}/skills/<role>/references/<topic>.md`; never invoke Skill for a role name.")


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write(p, t):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(t)


def split_fm(text):
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        raise ValueError("no frontmatter")
    return m.group(1), m.group(2)


def parse_list(v):
    return [x.strip() for x in v.strip().strip("[]").split(",") if x.strip()]


def drop_preload(fm, names):
    """Remove names from the `skills:` line; return (new fm, removed names)."""
    m = re.search(r"^skills:\s*(.*)$", fm, re.M)
    if not m:
        return fm, []
    items = parse_list(m.group(1))
    removed = [x for x in items if x in names]
    keep = [x for x in items if x not in names]
    return fm[:m.start()] + f"skills: [{', '.join(keep)}]" + fm[m.end():], removed


def playbook_sentence(role):
    words = "Your playbook is the preloaded `%s` skill" % role
    p = r"\s+".join(re.escape(w) for w in words.split()) + r"(?:\s+\(plus\s+([^)]*)\))?;"
    p += r"\s+" + r"\s+".join(re.escape(w) for w in
                              ("if it is not in context, invoke Skill `studio:%s` first." % role).split())
    return re.compile(p + r"[ ]?")


def sections(body):
    """SKILL.md body -> (title, mission, [(heading, text)])."""
    lines = body.strip("\n").split("\n")
    title = lines[0][2:].strip() if lines and lines[0].startswith("# ") else ""
    rest = lines[1:] if title else lines
    mission, secs, cur, buf = "", [], None, []
    for ln in rest:
        if ln.startswith("## "):
            if cur is not None:
                secs.append((cur, "\n".join(buf).strip("\n")))
            cur, buf = ln[3:].strip(), []
        elif cur is None:
            if ln.strip():
                mission += ("\n" if mission else "") + ln
        else:
            buf.append(ln)
    if cur is not None:
        secs.append((cur, "\n".join(buf).strip("\n")))
    return title, mission.strip(), secs


def order_key(heading):
    for i, h in enumerate(ORDER):
        if heading == h or heading.startswith(h + " "):
            return i
    return len(ORDER)


def build_agent(role, agent_text, skill_text, extra_skills_removed, full_paths=True):
    fm, abody = split_fm(agent_text)
    fm, removed = drop_preload(fm, {role} | extra_skills_removed)
    _, sbody = split_fm(skill_text)
    title, mission, secs = sections(sbody)
    files = FILES_VAR.format(role=role)

    m = playbook_sentence(role).search(abody)
    if not m:
        raise ValueError(f"{role}: playbook sentence not found in agent body")
    plus = m.group(1)
    repl = "Your playbook is below" + (f" (plus preloaded {plus})" if plus else "") + ". "
    abody = abody[:m.start()] + repl + abody[m.end():]
    alines = abody.strip("\n").split("\n")
    # return contract line goes last
    ret_idx = max((i for i, ln in enumerate(alines) if "Return per team-protocol" in ln), default=None)
    ret_line = alines.pop(ret_idx) if ret_idx is not None else "Return per team-protocol §Return."
    # identity first, then mission (drop the SKILL title: it repeats the identity line)
    head = [alines[0]]
    if mission:
        head.append(mission if mission.lower().startswith("mission") else "Mission: " + mission)
    files_line = (f"Playbook files (references/, templates/, scripts/) live in `{files}/`; a relative "
                  f"`references/...` path below means that folder (if the variable shows unexpanded, use the "
                  f"folder `{role}` next to the team-protocol skill's Base directory).")
    rest = alines[1:]
    at = next((i + 1 for i, ln in enumerate(rest) if "Your playbook is below" in ln), 0)
    out = head + rest[:at] + [files_line] + rest[at:]

    for heading, text in sorted(secs, key=lambda s: order_key(s[0])):
        if full_paths and heading.startswith("Read before you work"):
            text = REL_PATH.sub(lambda mm: f"{files}/{mm.group(1)}", text)
        out += ["", f"## {heading}", text]
    out += ["", ret_line]
    new_body = "\n".join(out).replace("${CLAUDE_SKILL_DIR}", files) + "\n"
    return f"---\n{fm}\n---\n{new_body}", removed


def patch_role_refs(role_dir):
    """References/templates of a role talk about 'the SKILL.md ...' of that role: it is the playbook now."""
    n = 0
    for sub in ("references", "templates"):
        d = os.path.join(role_dir, sub)
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            if not fn.endswith(".md"):
                continue
            p = os.path.join(d, fn)
            t = read(p)
            t2 = re.sub(r"\bthe SKILL\.md\b", "the playbook", t)
            t2 = re.sub(r"(?<!blender-mcp )\bSKILL\.md\b", "playbook", t2)
            if t2 != t:
                write(p, t2)
                n += 1
    return n


def patch_shared(dst, roles):
    notes = []
    tp = os.path.join(dst, "skills", "team-protocol", "SKILL.md")
    t = read(tp)
    anchor = re.search(r"^- \"Read before you work\".*$", t, re.M)
    if anchor and TP_RULE not in t:
        t = t[:anchor.end()] + "\n" + TP_RULE + t[anchor.end():]
        write(tp, t)
        notes.append("team-protocol: added role knowledge-link rule under ## Reading")
    alt = "|".join(re.escape(r) for r in sorted(roles, key=len, reverse=True))
    pb = re.compile(r"playbook in `studio:(" + alt + r")`")
    skill_ref = re.compile(r"(?:Skill `studio:(" + alt + r")`|`?studio:(" + alt + r")`? skill\b)")
    for dp, _, fns in os.walk(os.path.join(dst, "skills")):
        for fn in fns:
            if not fn.endswith(".md"):
                continue
            p = os.path.join(dp, fn)
            t = read(p)
            t2 = pb.sub(lambda m: f"playbook in the `studio:{m.group(1)}` agent", t)
            if t2 != t:
                write(p, t2)
                notes.append(f"{os.path.relpath(p, dst)}: 'playbook in studio:<role>' -> agent")
            for m in skill_ref.finditer(t2):
                notes.append(f"CHECK {os.path.relpath(p, dst)}: '{m.group(0)}' still names a role as a skill")
    return notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--relpaths", action="store_true")
    a = ap.parse_args()
    src, dst = os.path.abspath(a.src), os.path.abspath(a.dst)
    if src == dst or dst.startswith(src + os.sep):
        sys.exit("dst must not be src or inside it")
    if os.path.exists(dst):
        if not a.force:
            sys.exit(f"{dst} exists (use --force)")
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    adir, sdir = os.path.join(dst, "agents"), os.path.join(dst, "skills")
    agents = sorted(f[:-3] for f in os.listdir(adir) if f.endswith(".md"))
    roles = [r for r in agents if os.path.isfile(os.path.join(sdir, r, "SKILL.md")) and r not in WORKFLOW_ROLES]
    report = []
    for r in roles:
        ap_ = os.path.join(adir, r + ".md")
        new, removed = build_agent(r, read(ap_), read(os.path.join(sdir, r, "SKILL.md")), set(),
                                   full_paths=not a.relpaths)
        write(ap_, new)
        os.remove(os.path.join(sdir, r, "SKILL.md"))
        n = patch_role_refs(os.path.join(sdir, r))
        body_lines = split_fm(new)[1].count("\n")
        report.append(f"{r}: body {body_lines} lines, {len(new)} chars, refs patched {n}")
    # other agents that preload a role playbook (e.g. a lead preloading a specialist)
    for a_ in agents:
        p = os.path.join(adir, a_ + ".md")
        fm, body = split_fm(read(p))
        fm2, removed = drop_preload(fm, set(roles) - {a_})
        if removed:
            hint = "\n".join(f"Playbook of `{x}` (was preloaded): Read `${{CLAUDE_PLUGIN_ROOT}}/agents/{x}.md` "
                             f"when the task needs it." for x in removed)
            write(p, f"---\n{fm2}\n---\n{hint}\n{body}")
            report.append(f"{a_}: dropped foreign playbook preloads {removed}")
    report += patch_shared(dst, roles)
    skills_left = sorted(d for d in os.listdir(sdir) if os.path.isfile(os.path.join(sdir, d, "SKILL.md")))
    print(f"roles moved: {len(roles)}; skills with SKILL.md: {len(skills_left)}; agents: {len(agents)}")
    for ln in report:
        print(ln)
    return 0


if __name__ == "__main__":
    sys.exit(main())
