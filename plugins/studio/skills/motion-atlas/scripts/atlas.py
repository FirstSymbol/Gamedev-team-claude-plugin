#!/usr/bin/env python3
"""Motion atlas: search, read and use the motion library - recordings of people, measured hands, first-person studies, anatomy and gait
rules, practice scenes, contact checks for Blender.

The library is one folder (2045 files, 1 GB) in the plugin's data folder: plugin updates leave it alone, Claude Code and Codex share it. The plugin carries a small
knowledge core (texts, tables, tools) that unpacks there on first use; `install` adds the rest. Its texts are Russian: search with Russian
words; English ones are translated by words.tsv. Stdlib only.

  python atlas.py find crouch walk back [--kind clip] [--limit 12]     what to start from
  python atlas.py show 05.05                                          one record in full
  python atlas.py doc gait [3]                                        sections of a guide, or one section
  python atlas.py clip 02_01 --out walk.bvh [--first 0 --last 300]    a recording as BVH (frames of the recording, from 0)
  python atlas.py run mesh_contact --blend hero.blend -- --config pairs.json --out report.json     a library tool, Blender or not
  python atlas.py path demos/Pace.blend                               full path of a library file (address for .html pages)
  python atlas.py status [--check]                                    what is installed; --check reads every file
  python atlas.py install [--from FOLDER_OR_ZIP]                      copy the whole library in, check every file; without --from it is
                                                                      downloaded from the plugin's GitHub release (0.5 GB, resumes)
"""
import argparse
import collections
import concurrent.futures
import datetime
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
CORE = SKILL / "library" / "core.zip"
INFO = SKILL / "library" / "library.json"
NAME = "motion-atlas"
LIST = "CHECKSUMS.sha256"
KINDS = {  # where a record comes from -> kind
    "data/accad/": "clip", "data/index.json": "clip", "data/passage/": "clip", "data/akb-1.1.11/animations/": "figure", "data/akb-1.1.11/cards.json": "rule",
    "data/biomechanics.json": "body", "data/references.json": "action", "data/tasks.json": "practice", "data/lessons.json": "lesson", "data/hands/": "hand",
    "data/fp_studies/": "fps", "data/fps": "fps", "docs/": "guide", "fps/data/cases.json": "fix", "fps/data/pairs.json": "pair", "fps/data/sources.json": "source",
    "fps/docs/": "guide", "fps/hand/": "guide"}
KIND_HELP = ("clip recorded person, figure small authored motion, action game movement with references, practice finished scene, rule finding with numbers, "
             "body anatomy, fps first-person study, fix symptom with cause, repair and retest, pair the same move done badly and well, source studio or research page, "
             "hand measured fingers, lesson, guide")
OWN = re.compile(r"^(build_|test_|verify|compare$|trace_browser$|passage_data$|fps_flow$|avatar_blend$|creature_cycle$|fps/(build_|compile_|derive$|evidence$|pack_|test_|verify$))")  # rebuild or check the library itself
GUIDES = ("docs", "fps/docs", "fps/hand")
HIDE = {"sha256", "offsets", "parent", "channels", "leg_source", "L_source", "origin", "dt_source", "sk", "source", "offset", "basis"}


class Problem(Exception):
    """A message for the user, no traceback."""


# ---------------------------------------------------------------------------------------------- where the library is
def cached():
    """Path parts when this file runs from a client's plugin cache: <home>/plugins/cache/<market>/<plugin>/<version>/skills/motion-atlas/scripts."""
    p = HERE.parents
    return p if len(p) > 7 and p[5].name == "cache" and p[6].name == "plugins" else None


def homes():
    """Settings folders of the clients on this machine, the one that runs this copy first. Claude Code and Codex use one library together."""
    p = cached()
    out = ([p[7]] if p else []) + [Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude"), Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")]
    return list(dict.fromkeys(out))


def data_dir():
    """The plugin's own data folder, kept by updates."""
    if os.environ.get("CLAUDE_PLUGIN_DATA"):
        return Path(os.environ["CLAUDE_PLUGIN_DATA"])
    p = cached()
    return homes()[0] / "plugins" / "data" / (f"{p[3].name}-{p[4].name}" if p else "studio-studio-market")


def places():
    if os.environ.get("MOTION_ATLAS_DIR"):
        return [Path(os.environ["MOTION_ATLAS_DIR"])]
    own = data_dir() / NAME
    return [own] + [p for h in homes() for p in sorted((h / "plugins" / "data").glob(f"studio*/{NAME}")) if p != own]


def installed():
    """The library in use: a full one of any client before a core, else None."""
    found = [p for p in places() if (p / LIST).is_file()]
    return next((p for p in found if (p / "data" / "cmu_bvh.zip").is_file()), found[0] if found else None)


def older(root):
    """True when the library is another edition than the one this plugin carries."""
    known = info().get("list_sha256")
    return bool(known) and sha(root / LIST) != known


def unpack(dest):
    with zipfile.ZipFile(CORE) as z:
        for n in z.namelist():
            if n.startswith(("/", "\\")) or ".." in Path(n).parts or ":" in n:
                raise Problem(f"unsafe path in core.zip: {n}")
        z.extractall(dest)


def listed(root):
    """{relative path: sha256} from the library's own list."""
    out = {}
    for line in (root / LIST).read_text(encoding="utf8").splitlines():
        h, _, p = line.strip().partition("  ")
        if len(h) == 64 and p:
            if p.startswith(("/", "\\")) or ".." in Path(p).parts or ":" in p:
                raise Problem(f"unsafe path in {LIST}: {p}")
            out[p] = h
    return out


def library(core=True):
    """Folder of the library; without one the core of the plugin is unpacked first."""
    root = installed()
    if root:
        if core and CORE.is_file() and older(root):
            if (root / "data" / "cmu_bvh.zip").is_file():
                print("note: the installed library is another edition than this plugin's: with the owner's yes run `atlas.py install` (0.5 GB download)", file=sys.stderr)
            else:
                try:
                    unpack(root)  # a core left by an earlier plugin version
                except OSError:
                    return spare()
        return root
    if not core or not CORE.is_file():
        raise Problem(f"no motion library in {places()[0]}: run `atlas.py install` (0.5 GB download) or `atlas.py install --from <the library folder or its zip>`")
    dest = places()[0]
    if dest.exists() and any(dest.iterdir()):
        raise Problem(f"{dest} exists but is not the motion library: look at it, or point MOTION_ATLAS_DIR somewhere else")
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix=NAME + ".", dir=dest.parent))
    except OSError:  # a sandbox (Codex) that only lets us write to the project and the temp folder
        return spare()
    try:
        unpack(tmp)
        if dest.exists():
            dest.rmdir()
        try:
            tmp.rename(dest)
        except OSError:  # another agent was faster
            if not (dest / LIST).is_file():
                raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return dest


def spare():
    """The core in the temp folder, for a sandbox where the data folder is read-only."""
    dest = Path(tempfile.gettempdir()) / f"{NAME}-{info().get('list_sha256', 'core')[:12]}"
    if not (dest / LIST).is_file():
        tmp = Path(tempfile.mkdtemp(prefix=NAME + "."))
        unpack(tmp)
        try:
            tmp.rename(dest)
        except OSError:  # another agent was faster
            shutil.rmtree(tmp, ignore_errors=True)
    return dest


def is_full(root):
    return (root / "data" / "cmu_bvh.zip").is_file() and (root / "viewer" / "models").is_dir()


def need(root, rel):
    p = root / rel
    if not p.is_file():
        raise Problem(f"{rel} is part of the full library, only the knowledge core is here ({root}): with the owner's yes run `atlas.py install` (0.5 GB download) or `atlas.py install --from <folder or zip>`")
    return p


def read(root, rel):
    return json.loads(need(root, rel).read_text(encoding="utf-8-sig"))


# ---------------------------------------------------------------------------------------------- install and check
def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def info():
    return json.loads(INFO.read_text(encoding="utf8")) if INFO.is_file() else {}


def check(root, want, workers=8):
    """(missing, damaged) files of the list."""
    miss = [p for p in want if not (root / p).is_file()]
    left = [p for p in want if (root / p).is_file()]
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        bad = [p for p, h in zip(left, ex.map(lambda p: sha(root / p), left)) if h != want[p]]
    return miss, bad


def download(log=print):
    """The library zip of this plugin's edition from its GitHub release. A broken download goes on where it stopped."""
    z = info().get("zip", {})
    if not z.get("url"):
        raise Problem("this plugin does not say where the library is: use `install --from <folder or zip>`")
    part = places()[0].parent / f"{NAME}-{z['sha256'][:12]}.zip"
    part.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.is_file() else 0
    free = shutil.disk_usage(part.parent).free
    need_room = z["bytes"] - have + info()["bytes"] * 1.02 + 200e6  # the zip and the unpacked library
    if free < need_room:
        raise Problem(f"not enough room on the disk of {part.parent}: {need_room / 1e9:.2f} GB needed, {free / 1e9:.2f} GB free")
    if have < z["bytes"]:
        log(f"downloading {z['bytes'] / 1e6:.0f} MB from {z['url']}" + (f", {have / 1e6:.0f} MB are here already" if have else ""), file=sys.stderr)
        try:
            ask = urllib.request.Request(z["url"], headers={"User-Agent": "motion-atlas", **({"Range": f"bytes={have}-"} if have else {})})
            with urllib.request.urlopen(ask, timeout=60) as f, open(part, "ab" if f.status == 206 else "wb") as g:
                shutil.copyfileobj(f, g, 1 << 20)
        except (OSError, urllib.error.URLError) as e:
            raise Problem(f"the download stopped ({e}): run the same command again, it goes on from there")
        if part.stat().st_size < z["bytes"]:
            raise Problem("the download stopped early: run the same command again, it goes on from there")
    if sha(part) != z["sha256"]:
        part.unlink()
        raise Problem("the downloaded file is damaged and was deleted: run the same command again")
    return part


def install_online():
    r = status(deep=True)
    if r["level"] == "full" and r["ok"] and "edition" not in r:
        return {**r, "note": "already installed, nothing downloaded"}
    part = download()
    r = install(part)
    if r["ok"]:
        part.unlink()
    return r


def install(source, workers=8, log=print):
    """Copy every file of the library into the data folder. Files already right are kept, wrong ones replaced, nothing else is touched."""
    src = Path(source).expanduser().resolve()
    dest = installed() or places()[0]
    box = None
    if src.is_file() and zipfile.is_zipfile(src):
        box = zipfile.ZipFile(src)
        tops = sorted((n for n in box.namelist() if n == LIST or n.endswith("/" + LIST)), key=len)
        if not tops:
            raise Problem(f"{src} has no {LIST}: this is not the motion library")
        top = tops[0][:-len(LIST)]
        text = box.read(tops[0])
    elif (src / LIST).is_file():
        text = (src / LIST).read_bytes()
    else:
        raise Problem(f"{src} is neither the library folder (no {LIST} in it) nor its zip")
    if src == dest.resolve():
        raise Problem("the source is the installed library itself: use `status --check`")
    known = info().get("list_sha256")
    if known and hashlib.sha256(text).hexdigest() != known:
        log("note: this is another edition of the library than the one this plugin was tested with")
    dest.mkdir(parents=True, exist_ok=True)
    side = dest / (LIST + ".new")
    side.write_bytes(text)
    lines = side.read_text(encoding="utf8").splitlines()
    want = {}
    for line in lines:
        h, _, p = line.strip().partition("  ")
        if len(h) == 64 and p:
            if p.startswith(("/", "\\")) or ".." in Path(p).parts or ":" in p:
                side.unlink()
                raise Problem(f"unsafe path in {LIST}: {p}")
            want[p] = h
    if box:
        size = {i.filename: i.file_size for i in box.infolist()}
        size = {p: size.get(top + p) for p in want}
    else:
        size = {p: (src / p).stat().st_size if (src / p).is_file() else None for p in want}
    gone = [p for p, n in size.items() if n is None]
    if gone:
        side.unlink()
        raise Problem(f"the source is incomplete: {len(gone)} listed files are missing, first {gone[0]}")
    todo = [p for p in want if not (dest / p).is_file() or (dest / p).stat().st_size != size[p]]
    free, more = shutil.disk_usage(dest).free, sum(size[p] for p in todo)
    if free < more * 1.02 + 200e6:
        side.unlink()
        raise Problem(f"not enough room on the disk of {dest}: {more / 1e9:.2f} GB needed, {free / 1e9:.2f} GB free")

    def one(p):
        out = dest / p
        if out.is_file() and out.stat().st_size == size[p] and sha(out) == want[p]:
            return "kept"
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + f".{os.getpid()}.part")
        h = hashlib.sha256()
        try:
            with (zipfile.ZipFile(src).open(top + p) if box else open(src / p, "rb")) as f, open(tmp, "wb") as g:
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
                    g.write(b)
            if h.hexdigest() != want[p]:
                return "damaged in the source: " + p
            os.replace(tmp, out)
        finally:
            if tmp.exists():
                tmp.unlink()
        return "copied"
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        done = list(ex.map(one, want))
    bad = [d for d in done if d not in ("kept", "copied")]
    os.replace(side, dest / LIST)
    if box:
        box.close()
    note = {"list_sha256": hashlib.sha256(text).hexdigest(), "files": len(want) + 1, "bytes": sum(size.values()) + len(text),
            "installed": datetime.datetime.now().isoformat(timespec="seconds"), "damaged": bad}
    (dest.parent / (NAME + ".json")).write_text(json.dumps(note, indent=1), encoding="utf8")
    return {"ok": not bad, "root": str(dest), "files": len(want) + 1, "copied": done.count("copied"), "kept": done.count("kept"), "damaged": bad,
            "gb": round(note["bytes"] / 1e9, 3)}


def status(deep=False):
    try:
        root = library(core=False)
    except Problem as e:
        return {"ok": CORE.is_file(), "level": "core not unpacked yet" if CORE.is_file() else "none", "root": str(places()[0]), "note": str(e)}
    want = listed(root)
    miss = [p for p in want if not (root / p).is_file()]
    level = "full"
    if miss:
        with zipfile.ZipFile(CORE) as z:
            core = set(z.namelist())
        level = "core" if core >= set(want) - set(miss) and not core & set(miss) else "incomplete"
    r = {"ok": level != "incomplete", "level": level, "root": str(root), "files": len(want) + 1 - len(miss), "of": len(want) + 1}
    if level == "incomplete":
        r.update(missing=miss[:20], missing_count=len(miss), note="run the same install command again: it copies only what is missing or damaged")
    if deep:
        _, bad = check(root, {p: h for p, h in want.items() if p not in set(miss)})
        r.update(ok=r["ok"] and not bad, damaged=bad[:20], damaged_count=len(bad))
    if older(root):
        r["edition"] = "not the one of this plugin version: run `atlas.py install` (0.5 GB download) or give it the new folder or zip with --from"
    if level == "core":
        r["note"] = "recordings, scenes, videos and 3D pages need the full library: atlas.py install (0.5 GB download) or atlas.py install --from <folder or zip>"
    return r


# ---------------------------------------------------------------------------------------------- search
def fold(s):
    return str(s).casefold().replace("\u0451", "\u0435")


def tokens(s):
    return re.findall(r"[^\W_]+", fold(s))


def words():
    """(word or phrase, mostly English -> groups of Russian stems, Russian endings longest first, words to skip) from words.tsv."""
    table, ends, skip = {}, [], set()
    for line in (HERE / "words.tsv").read_text(encoding="utf8").splitlines():
        if not line.strip() or line.startswith("# "):
            continue
        k, _, v = line.partition("\t")
        if k == "#endings":
            ends = sorted(v.split(), key=len, reverse=True)
        elif k == "#skip":
            skip |= set(v.split())
        else:
            for one in k.split("|"):
                table[one.strip()] = [g.split() for g in v.split(" + ")]
    return table, ends, skip


def latin(w):
    for e in ("ing", "ies", "es", "ed", "s"):
        if w.endswith(e) and len(w) - len(e) >= 3:
            return w[:-len(e)]
    return w


def stem(w, ends):
    if w.isascii():
        return latin(w)
    for e in ends:
        if w.endswith(e) and len(w) - len(e) >= (4 if len(e) > 1 else 3):
            return w[:-len(e)]
    return w


def concepts(query, table, ends, skip):
    """Query -> [(word as typed, [stems that mean it])]."""
    t, out, i = tokens(query), [], 0
    keys = {}
    for k in table:
        keys.setdefault(" ".join(stem(x, ends) for x in k.split()), k)
    while i < len(t):
        for n in (3, 2, 1):
            part = t[i:i + n]
            k = keys.get(" ".join(stem(x, ends) for x in part)) if len(part) == n else None
            if k:
                own = [stem(part[0], ends)] if n == 1 else []
                out += [(" ".join(part) + ("" if g == 0 else f" ({g + 1})"), own + stems) for g, stems in enumerate(table[k])]
                i += n
                break
        else:
            w = t[i]
            if w not in skip and (len(w) > 2 or w.isdigit()):
                out.append((w, [stem(w, ends)]))
            i += 1
    return out


def kind_of(rec):
    return next((k for p, k in KINDS.items() if rec["path"].startswith(p)), "other")


def sections(text):
    """Markdown -> [(level, heading, body)], the part before the first heading below the title included."""
    out, code = [], False
    level, head, body = 1, "", []
    for line in text.splitlines():
        if line.startswith("```"):
            code = not code
        m = None if code else re.match(r"^(#{1,4})\s+(.+)", line)
        if m:
            if head or any(b.strip() for b in body):
                out.append((level, head, "\n".join(body).strip()))
            level, head, body = len(m[1]), m[2].strip(), []
        else:
            body.append(line)
    out.append((level, head, "\n".join(body).strip()))
    return out


def camel(s):
    return re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=\d)", " ", s)


def records(root):
    s = need(root, "viewer/search.data.js").read_text(encoding="utf8")
    rows = json.loads(s.split("=", 1)[1].rstrip(";\r\n "))["records"]
    out = []
    cards = read(root, "data/akb-1.1.11/cards.json")
    acts = {r["id"]: r for r in read(root, "data/references.json")["rows"]}
    for r in rows:
        k, extra = kind_of(r), ""
        if k == "guide":
            continue  # replaced by the sections below
        if k == "rule":
            c = cards.get(r["id"].split("/")[-1], {})
            extra = " ".join(str(c.get(x, "")) for x in ("symptom", "action", "topic", "phase", "principle", "body"))
        elif k == "action":
            extra = " ".join(e["title"] + " " + e["observation"][:300] for e in acts[r["id"]].get("examples", [])) if r["id"] in acts else ""
        out.append({"id": r["id"], "kind": k, "title": r["title"], "brief": r["brief"], "open": r["open"], "path": r["path"], "links": r["links"],
                    "w": ((r["id"] + " " + r["title"], 6), (str(r["tags"]) + " " + (extra if k == "rule" else ""), 3), (camel(r["brief"]), 2.5),
                          (json.dumps(r["fields"], ensure_ascii=False) + (extra if k == "action" else ""), 1))})
    p = root / "data/passage/index.json"
    if p.is_file():
        have = {r["id"] for r in out}
        for c in json.loads(p.read_text(encoding="utf8"))["clips"]:
            if c["id"] not in have:
                out.append({"id": c["id"], "kind": "clip", "title": c["title"], "brief": f"{c['samples']} samples, {c['hz']} Hz, low passage", "open": "",
                            "path": "data/passage/index.json", "links": [], "w": ((c["id"] + " " + c["title"], 6),)})
    out += first_person(root)
    for f in [p for d in GUIDES for p in sorted((root / d).glob("*.md"))] + [root / "lab" / "tasks.md"]:
        if f.is_file() and not f.name.startswith(("bio_", "ref_", "fps_")):  # those repeat the records above
            parts = sections(f.read_text(encoding="utf8"))
            top = parts[0][1]
            for n, (_, h, b) in enumerate(parts):
                rel = f.relative_to(root).as_posix()
                text = re.sub(r"\s+", " ", re.sub(r"\]\([^)]*\)|[*`|\[]", " ", b))
                out.append({"id": f"{rel[:-3]}#{n}", "kind": "guide", "title": top if n == 0 else f"{top} / {h}", "brief": text[:240], "open": rel, "path": rel, "links": [],
                            "w": ((h, 6), (top, 2), (text[:400], 2), (text, 1))})
    return out


def first_person(root):
    """Records of the first-person part: symptoms with a repair, pairs of one move, studio and research sources."""
    out = []
    for name, k, page, title, brief, strong in (("cases", "fix", "cases", "title", "symptom", ("tags",)), ("pairs", "pair", "lab", "title", "why", ("group", "edit")),
                                                ("sources", "source", "", "title", "finding", ("type", "use"))):
        rel = f"fps/data/{name}.json"
        if (root / rel).is_file():
            for r in read(root, rel):
                rest = {x: v for x, v in r.items() if x not in ("id", "title", "pairs", "refs", "records", "docs", "url", *strong)}
                out.append({"id": f"{k}/{r['id']}", "kind": k, "title": r[title], "brief": r[brief], "open": f"fps/START.html#{page}/{r['id']}" if page else "", "path": rel,
                            "links": [(r["title"], r["url"])] if r.get("url") else [],
                            "w": ((r["id"] + " " + r[title], 6), (" ".join(str(r.get(x, "")) for x in strong), 4), (r[brief], 2.5), (json.dumps(rest, ensure_ascii=False), 1))})
    return out


def find(root, query, kind="", limit=12):
    """Best records for the words; every word may be missing, more words found ranks higher."""
    table, ends, skip = words()
    recs = records(root)
    exact = [r for r in recs if fold(query).strip() in (fold(r["id"]), fold(r["id"]).split("/")[-1])]
    want = concepts(query, table, ends, skip)
    if kind:
        kinds = set(kind.split(","))
        bad = kinds - set(KINDS.values())
        if bad:
            raise Problem(f"unknown kind {', '.join(sorted(bad))}; kinds: {KIND_HELP}")
        recs = [r for r in recs if r["kind"] in kinds]
    where = collections.defaultdict(dict)  # token -> {record number: best weight}
    for n, r in enumerate(recs):
        for text, w in r["w"]:
            for t, c in collections.Counter(tokens(text)).items():
                s = w * (1 + 0.25 * math.log(c))
                if s > where[t].get(n, 0):
                    where[t][n] = s
    vocab = list(where)
    hits, score = collections.defaultdict(set), collections.Counter()
    for i, (_, stems) in enumerate(want):
        best = {}
        for j, st in enumerate(stems):
            if not st:
                continue
            for t in vocab:
                if t.startswith(st) if len(st) > 2 else t == st:
                    q = (1.0 if len(t) - len(st) <= 4 else 0.7) * (1.0 if j < 3 else 0.85)
                    for n, s in where[t].items():
                        if s * q > best.get(n, 0):
                            best[n] = s * q
        idf = math.log(1 + len(recs) / (1 + len(best)))
        for n, s in best.items():
            score[n] += s * idf
            hits[n].add(i)
    total = max(1, len(want))
    order = sorted(score, key=lambda n: (-score[n] * (len(hits[n]) / total) ** 1.5, n))
    out, per = list(exact), collections.Counter()
    for n in order:
        r = recs[n]
        if r in exact or (not kind and per[r["kind"]] >= 3):
            continue
        per[r["kind"]] += 1
        out.append(dict(r, found=[want[i][0] for i in sorted(hits[n])]))
        if len(out) >= limit:
            break
    return out[:limit], [w for w, _ in want]


# ---------------------------------------------------------------------------------------------- one record
def lines(v, pad=0, most=40):
    """Readable text of nested data."""
    sp = "  " * pad
    if isinstance(v, dict):
        out = []
        for k, x in v.items():
            if k in HIDE or x in (None, "", [], {}):
                continue
            if isinstance(x, (dict, list)) and len(json.dumps(x, ensure_ascii=False)) > 110:
                out += [f"{sp}{k}:"] + lines(x, pad + 1, most)
            else:
                out.append(f"{sp}{k}: {x if not isinstance(x, (dict, list)) else json.dumps(x, ensure_ascii=False)}")
        return out
    if isinstance(v, list):
        out = []
        for x in v[:most]:
            if isinstance(x, dict) and len(json.dumps(x, ensure_ascii=False)) > 110:
                a = lines(x, pad + 1, most)
                out += [f"{sp}- {a[0].strip()}"] + a[1:] if a else []
            else:
                out.append(f"{sp}- {x if not isinstance(x, (dict, list)) else json.dumps(x, ensure_ascii=False)}")
        return out + ([f"{sp}... {len(v) - most} more"] if len(v) > most else [])
    return [f"{sp}{v}"]


def clip_row(root, cid):
    """(archive, member, meta) of a recording."""
    for rel, box in (("data/index.json", "data/cmu_bvh.zip"), ("data/accad/index.json", "data/accad/bvh.zip"), ("data/passage/index.json", "data/passage/passage_bvh.zip")):
        if not (root / rel).is_file():
            continue
        for c in read(root, rel)["clips"]:
            if c["id"].casefold() == cid.casefold():
                acc = "accad" in rel
                n, hz = (c["frames"], c["hz"]) if acc else (c["samples"], c.get("hz", 120))
                return box, c["name"] if acc else c["id"] + ".bvh", dict(c, frames=n, hz=hz, seconds=round((n - 1) / hz, 3), library="ACCAD, CC BY 3.0" if acc else "CMU",
                                                                         t_pose_first=not acc)
    raise Problem(f"no recording '{cid}': look with `atlas.py find <words> --kind clip`")


def detail(root, rec):
    """Everything the library knows about a record."""
    i, k = rec["id"], rec["kind"]
    if k == "clip":
        meta = clip_row(root, i)[2]
        p = root / "data/strides/index.json"
        if p.is_file():
            s = json.loads(p.read_text(encoding="utf8")).get(i)
            if s:
                meta = dict(meta, support=s)
        return meta
    if k == "rule":
        return read(root, "data/akb-1.1.11/cards.json").get(i.split("/")[-1], {})
    if k == "figure":
        m = read(root, rec["path"])
        return {x: m[x] for x in m if x not in ("frames", "links", "nodes", "faults")} | {"nodes": ", ".join(m["nodes"]), "frame_count": len(m["frames"])}
    if k == "action":
        return next((r for r in read(root, "data/references.json")["rows"] if r["id"] == i), {})
    if k == "practice":
        return read(root, "data/tasks.json").get(i.split("/")[-1], {})
    if k == "lesson":
        d = read(root, "data/lessons.json")
        return next((v for v in (d.values() if isinstance(d, dict) else d) if isinstance(v, dict) and v.get("id") == i), {})
    if k == "hand":
        return dict(read(root, "data/hands/index.json")["actions"].get(i, {}), use=f"atlas.py run hand -- {i} --phase 2 --channels MCP2_F PIP2_F")
    if k in ("fix", "pair", "source"):
        r = dict(next(x for x in read(root, rec["path"]) if x["id"] == i.split("/")[-1]))
        if k == "fix":
            r.update(pairs=[f"pair/{x}" for x in r["pairs"]], refs=[f"source/{x}" for x in r["refs"]], docs=[f"atlas.py doc {x}" for x in r["docs"]])
        elif k == "pair":
            r["use"] = f"atlas.py run fps/fps -- sample {r['id']} 150   (both versions at 150 ms: position, speed)"
        return r
    if k == "guide":
        return {"text": "atlas.py doc " + i.replace("fps/hand/", "hand/").replace("fps/docs/", "").replace("docs/", "").replace("#", " ")}
    s = need(root, "viewer/search.data.js").read_text(encoding="utf8")
    return next((r["fields"] for r in json.loads(s.split("=", 1)[1].rstrip(";\r\n "))["records"] if r["id"] == i), {})


def by_id(root, rid):
    f = fold(rid)
    rs = records(root)
    hit = [r for r in rs if fold(r["id"]) == f] or [r for r in rs if fold(r["id"]).split("/")[-1] == f]
    if not hit:
        near = [r["id"] for r in rs if f in fold(r["id"])][:8]
        raise Problem(f"no record '{rid}'" + (f"; close: {', '.join(near)}" if near else "; look with `atlas.py find <words>`"))
    return hit[0]


def address(root, rel):
    file, _, tail = rel.partition("#")
    p = (root / file).resolve()
    if root.resolve() not in p.parents:
        raise Problem("give a path inside the library")
    if not p.exists():
        need(root, file)
    return p.as_uri() + ("#" + tail if tail else "") if p.suffix == ".html" else str(p)


def doc(root, name=None, part=None):
    if not name:
        rows = []
        for p in [p for d in GUIDES for p in sorted((root / d).glob("*.md"))]:
            text = p.read_text(encoding="utf8")
            rows.append(f"{'hand/' if p.parent.name == 'hand' else ''}{p.stem} | {next((x.lstrip('# ').strip() for x in text.splitlines() if x.startswith('#')), '')} | {len(text) // 1000 + 1}k")
        return "\n".join(rows)
    n = name[:-3] if name.endswith(".md") else name
    n, _, h = n.partition("#")
    part = part or h
    for c in (f"docs/{n}.md", f"fps/docs/{n}.md", f"fps/{n}.md", f"{n}.md", f"lab/{n}.md", f"data/{n}.md"):
        if (root / c).is_file():
            break
    else:
        raise Problem("no such guide; there are: " + ", ".join([p.stem for d in GUIDES[:2] for p in sorted((root / d).glob("*.md"))]))
    parts = sections((root / c).read_text(encoding="utf8"))
    if not part:
        return f"{c}\n" + "\n".join(f"{i:3d} {'  ' * (lv - 1)}{t or '(start)'} [{len(b)}]" for i, (lv, t, b) in enumerate(parts))
    if part.isdigit() and int(part) < len(parts):
        i = int(part)
    else:
        _, ends, _ = words()
        st = [stem(w, ends) for w in tokens(part)]
        rank = [sum(any(t.startswith(s) for t in tokens(h)) for s in st) for _, h, _ in parts]
        i = max(range(len(parts)), key=lambda k: rank[k])
        if not rank[i]:
            raise Problem(f"no section like '{part}' in {c}; list them with `atlas.py doc {n}`")
    j = i + 1  # with its subsections
    while j < len(parts) and parts[j][0] > parts[i][0] > 1:
        j += 1
    return f"{c} #{i}\n" + "\n\n".join(f"{'#' * lv} {t}\n{b}" for lv, t, b in parts[i:j])


# ---------------------------------------------------------------------------------------------- recordings
def bvh(root, cid, first=None, last=None):
    """(BVH text, meta): the T-pose row some recordings start with is dropped, frames count from 0 as in the library's tables."""
    box, member, meta = clip_row(root, cid)
    with zipfile.ZipFile(need(root, box)) as z:
        raw = z.read(member)
    if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
        raise Problem(f"{member} is damaged: run `atlas.py status --check`")
    head, _, tail = raw.decode("ascii").replace("\r", "").partition("MOTION")
    head = re.sub(r"(\bROOT\s+\S+\s*{\s*OFFSET\s+)[^\n]+", r"\g<1>0 0 0", head, count=1)
    row = tail.strip().split("\n")
    rows = row[2:][1 if meta["t_pose_first"] else 0:]
    if len(rows) != meta["frames"]:
        raise Problem(f"{cid}: {len(rows)} rows in the file, {meta['frames']} in the index")
    a, b = first or 0, meta["frames"] - 1 if last is None else last
    if not 0 <= a < b < meta["frames"]:
        raise Problem(f"{cid} has frames 0 to {meta['frames'] - 1}: --first {a} --last {b} does not fit")
    rows = rows[a:b + 1]
    return f"{head}MOTION\nFrames: {len(rows)}\nFrame Time: {1 / meta['hz']:.10f}\n" + "\n".join(rows) + "\n", dict(meta, first=a, last=b)


# ---------------------------------------------------------------------------------------------- tools of the library
def run_tool(root, tool, blend=None, args=(), timeout=300):
    tool = tool[:-3] if tool.endswith(".py") else tool
    names = sorted(p.stem for p in (root / "tools").glob("*.py")) + sorted("fps/" + p.stem for p in (root / "fps" / "tools").glob("*.py"))
    if tool not in names:
        raise Problem(f"no tool '{tool}'; there are: " + ", ".join(n for n in names if not OWN.match(n)))
    if OWN.match(tool) and tool != "verify":
        raise Problem(f"'{tool}' rebuilds or checks the library itself: run it in a copy of the library, not in the installed one")
    p = root / "fps" / "tools" / f"{tool[4:]}.py" if tool.startswith("fps/") else root / "tools" / f"{tool}.py"
    bpy = re.search(r"^\s*(import|from)\s+(bpy|mathutils)\b", p.read_text(encoding="utf-8-sig"), re.M)
    sys.path.insert(0, str(SKILL.parent / "blender-mcp" / "scripts"))
    import run_in_blender as B
    tmp = B.scratch_dir(NAME)
    env = {"TEMP": tmp, "TMP": tmp, "TMPDIR": tmp, "REF_TMP": tmp, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    if not bpy:
        r = subprocess.run([sys.executable, str(p), *args], env=dict(os.environ, **env), timeout=timeout)
        return r.returncode
    exe = B.find_blender()
    if not exe:
        raise Problem("Blender not found: set BLENDER_EXE")
    os.environ.update(env)
    cmd = [exe, "-b"] + ([str(Path(blend).resolve())] if blend else ["--factory-startup"])
    code, out, err = B.run_blender(cmd + ["--disable-autoexec", "--python-exit-code", "1", "-P", str(p), "--", *args], timeout)
    skip = re.compile(r"^(Blender \d|Read blend|Blender quit|Saved|Info:|\s*$)")
    print("\n".join(x for x in out.splitlines() if not skip.match(x))[-8000:])
    if code != 0:
        print((err or "")[-3000:], file=sys.stderr)
        print(f"{tool}: " + ("stopped by the time limit" if code is None else f"exit code {code}"), file=sys.stderr)
    return 3 if code is None else code


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf8")
    argv = list(sys.argv[1:] if argv is None else argv)
    rest = []
    if "--" in argv:
        i = argv.index("--")
        argv, rest = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("find", help="search")
    p.add_argument("words", nargs="+")
    p.add_argument("--kind", default="", help=KIND_HELP + "; several with commas")
    p.add_argument("--limit", type=int, default=12)
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("show", help="one record in full")
    p.add_argument("id")
    p.add_argument("--max", type=int, default=7000, help="cut after so many characters")
    p = sub.add_parser("doc", help="a guide; without a name: the list of guides")
    p.add_argument("name", nargs="?")
    p.add_argument("part", nargs="*", help="section number or words of its heading")
    p.add_argument("--max", type=int, default=16000)
    p = sub.add_parser("clip", help="recording to BVH")
    p.add_argument("id")
    p.add_argument("--out")
    p.add_argument("--first", type=int)
    p.add_argument("--last", type=int)
    p = sub.add_parser("run", help="run a tool of the library")
    p.add_argument("tool")
    p.add_argument("--blend")
    p.add_argument("--timeout", type=float, default=300)
    p = sub.add_parser("path", help="full path of a file")
    p.add_argument("rel")
    p = sub.add_parser("status")
    p.add_argument("--check", action="store_true")
    p = sub.add_parser("install")
    p.add_argument("--from", dest="source", help="the library folder or its zip; without it the zip is downloaded from the plugin's GitHub release")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "status":
            r = status(a.check)
            print(json.dumps(r, ensure_ascii=False, indent=1))
            return 0 if r["ok"] else 1
        if a.cmd == "install":
            r = install(a.source) if a.source else install_online()
            print(json.dumps(r, ensure_ascii=False, indent=1))
            return 0 if r["ok"] else 1
        root = library()
        if a.cmd == "find":
            got, used = find(root, " ".join(a.words), a.kind, a.limit)
            if a.json:
                print(json.dumps([{k: r[k] for k in ("id", "kind", "title", "brief", "open", "path")} | {"found": r.get("found", [])} for r in got], ensure_ascii=False, indent=1))
                return 0
            for r in got:
                miss = [w for w in used if w not in r.get("found", used)]
                print(f"{r['id']} | {r['kind']} | {r['title']}" + (f"  (not found: {', '.join(miss)})" if miss else ""))
                print("    " + re.sub(r"\s+", " ", r["brief"])[:190])
            if not got:
                print("nothing found: try Russian words (the texts are Russian), fewer words, or another --kind")
            elif all(len(r.get("found", used)) < len(used) for r in got) and all(w.isascii() for w in used):
                print("(no record has all the words: add Russian words, the texts are Russian)")
        elif a.cmd == "show":
            r = by_id(root, a.id)
            out = [f"{r['id']} | {r['kind']} | {r['title']}", r["brief"], *lines(detail(root, r))]
            here = [(t, u) for t, u in r["links"] if "://" not in u]
            out += [f"file ({t}): {root / u.split('#')[0]}" + ("" if (root / u.split("#")[0]).exists() else "  [full library]") for t, u in here]
            if r["kind"] == "clip":
                out.append(f"on your rig: atlas_clip.py -- --clip {r['id']}; as a file: atlas.py clip {r['id']} --out x.bvh")
            if r["open"].startswith(("viewer/", "fps/")) and (root / r["open"].split("#")[0]).is_file():
                out.append("page for a person: " + address(root, r["open"]))
            text = "\n".join(x for x in out if x.strip())
            print(text[:a.max] + (f"\n... cut, {len(text)} characters: --max" if len(text) > a.max else ""))
        elif a.cmd == "doc":
            text = doc(root, a.name, " ".join(a.part))
            print(text[:a.max] + (f"\n... cut, {len(text)} characters: --max" if len(text) > a.max else ""))
        elif a.cmd == "clip":
            text, meta = bvh(root, a.id, a.first, a.last)
            if a.out:
                Path(a.out).write_bytes(text.encode("ascii"))
            print(json.dumps({"ok": True, "out": a.out, "id": meta["id"], "title": meta.get("title") or meta.get("ru"), "hz": meta["hz"], "first": meta["first"], "last": meta["last"],
                              "seconds": round((meta["last"] - meta["first"]) / meta["hz"], 3), "licence": meta["library"]}, ensure_ascii=False))
        elif a.cmd == "path":
            print(address(root, a.rel))
        elif a.cmd == "run":
            code = run_tool(root, a.tool, a.blend, rest, a.timeout)
            if code and not is_full(root):
                print("only the knowledge core is installed: this tool may need the full library", file=sys.stderr)
            return code
    except Problem as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
