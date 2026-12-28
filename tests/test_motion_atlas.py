"""motion-atlas: the shipped core, search, reading, install and repair. Run: python tests/test_motion_atlas.py

A small made-up library is installed from a folder and from a zip; the full library is used only when it is installed on this machine.
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent / "plugins/studio/skills/motion-atlas"
ATLAS = SKILL / "scripts/atlas.py"
sys.dont_write_bytecode = True
FAIL = []


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name, "" if ok else info, flush=True)
    if not ok:
        FAIL.append(name)


def call(*args, root=None, home=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    env.pop("MOTION_ATLAS_DIR", None)
    if root:
        env["MOTION_ATLAS_DIR"] = str(root)
    r = subprocess.run([sys.executable, str(ATLAS), *map(str, args)], capture_output=True, text=True, encoding="utf8", env=env, timeout=110)
    return r.returncode, r.stdout + r.stderr


def sha(b):
    return hashlib.sha256(b).hexdigest()


tmp = Path(tempfile.mkdtemp(prefix="atlas_test_"))
os.environ["TEMP"] = os.environ["TMP"] = os.environ["TMPDIR"] = str(tmp)
try:
    # the shipped core
    meta = json.loads((SKILL / "library/library.json").read_text(encoding="utf8"))
    with zipfile.ZipFile(SKILL / "library/core.zip") as z:
        names = z.namelist()
        raw = z.read("CHECKSUMS.sha256")
        rows = dict(reversed(x.split("  ", 1)) for x in raw.decode("utf8").splitlines() if x.strip())
        bad = [n for n in names if n != "CHECKSUMS.sha256" and sha(z.read(n)) != rows.get(n)]
    check("core: every file is the library's own, unchanged", not bad and len(names) == meta["core_files"], bad[:5])
    check("core: the list belongs to the library it names", sha(raw) == meta["list_sha256"] and len(rows) + 1 == meta["files"])
    check("core: no recordings, pictures or scenes inside", not [n for n in names if re.search(r"\.(blend|glb|mp4|npz|gz|zip|png|jpg)$", n)])
    check("core: small enough to ship", (SKILL / "library/core.zip").stat().st_size < 8e6)
    for need in ("CC BY 3.0", "ACCAD", "mocap.cs.cmu.edu", "10.5281/zenodo.3469380"):
        check(f"notice names {need}", need in (SKILL / "library/NOTICE.txt").read_text(encoding="utf8"))

    # search and reading from the core alone
    none = tmp / "none"
    sys.path.insert(0, str(SKILL / "scripts"))
    os.environ["MOTION_ATLAS_DIR"] = str(none)
    import atlas as A
    root = A.library()
    check("without the full library the core is used", not A.is_full(root) and (root / "docs/gait.md").is_file(), root)
    miss = []
    for line in (HERE / "motion_atlas_queries.tsv").read_text(encoding="utf8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        q, kind, want = line.split("\t")
        got = [r["id"] for r in A.find(root, q.split(), None if kind == "-" else kind, 12)[0]]
        if not any(g == w or g.startswith(w + "#") for g in got for w in want.split()):
            miss.append((q, got[:5]))
    total = sum(1 for x in (HERE / "motion_atlas_queries.tsv").read_text(encoding="utf8").splitlines() if x.strip() and not x.startswith("#"))
    check(f"search: at least 95 % of {total} questions in two languages find the right record", len(miss) <= 0.05 * total, miss)
    ids = {r["id"] for r in A.records(root)}
    guides, tools = {p.stem for d in A.GUIDES for p in (root / d).glob("*.md")}, {p.stem for p in (root / "tools").glob("*.py")} | {"fps/" + p.stem for p in (root / "fps/tools").glob("*.py")}
    lost = []
    shape = r"(\d\d+_\d\d|[MF][12]_[A-Z]\d\d(_2)?|akb/[\w-]+|motion/[\w-]+|task/\d+|L\d\d|(lower|upper|axial|animals|design)\.\w+|A\d\d|(bf|r6|mw|ah)\.\d+|\d\d\.\d\d|(fix|pair|source)/[\w-]+)"
    for f in [SKILL / "SKILL.md", *sorted((SKILL / "references").glob("*.md"))]:
        for m in re.findall(r"`([^`\n]+)`|\[([^\]\n]+)\]", f.read_text(encoding="utf8")):
            for x in re.split(r"[,;]\s*", m[0] or m[1]):
                g = re.match(r"doc (?:hand/)?([\w-]+)", x.strip())
                if re.fullmatch(shape, x.strip()) and x.strip() not in ids or g and g.group(1) not in guides or re.match(r"data/[\w./-]+\.\w+$", x) and x not in rows:
                    lost.append((f.name, x))
    check("guides name only records, guides and files that exist", not lost, lost)
    named = set(re.findall(r"^\| `((?:fps/)?\w+)[` ]", (SKILL / "references/tools.md").read_text(encoding="utf8"), re.M))
    check("tools named in the guide exist and are allowed", named and all(t in tools and not A.OWN.match(t) for t in named), [t for t in named if t not in tools or A.OWN.match(t)])
    code, out = call("show", "L05", root=none)
    check("show prints a record", code == 0 and "L05" in out, out[:200])
    code, out = call("doc", root=none)
    check("doc lists the guides", code == 0 and "gait |" in out and out.count("\n") > 20, out[:200])
    code, out = call("doc", "gait", "2", root=none)
    check("doc prints a section", code == 0 and "02_01" in out, out[:200])
    code, out = call("doc", "nothing", root=none)
    check("an unknown guide is refused with the list", code == 1 and "gait" in out, out[:200])
    code, out = call("clip", "02_01", root=none)
    check("a recording without the full library says how to get it", code == 1 and "install --from" in out, out[:200])
    code, out = call("show", "fix/arm-bow", root=none)
    check("a first-person repair names its pairs and guides", code == 0 and "pair/clearance" in out and "atlas.py doc 03-hands" in out, out[:300])
    dead = [(r["id"], x) for r in A.records(root) if r["kind"] == "fix" for x in A.detail(root, r)["pairs"] + A.detail(root, r)["refs"] + [f"fps/docs/{d.split()[-1]}#0" for d in A.detail(root, r)["docs"]] if x not in ids]
    check("repairs point only at records that exist", not dead, dead[:5])
    code, out = call("run", "fps/trace", "--", root / "fps/data/trace-example.json", root=none)
    code2, out2 = call("run", "fps/trace", "--", root / "fps/data/trace-example-bad.json", root=none)
    check("the trace tool passes the good grip and catches the bad one", (code, code2) == (0, 1), (code, code2, out2[-300:]))
    code, out = call("run", "fps/verify", root=none)
    check("first-person tools that rebuild or check the library are refused", code == 1 and '"ok": false' in out, out[:200])
    (none / "CHECKSUMS.sha256").write_text("0" * 64 + "  docs/gait.md\n", encoding="utf8")
    (none / "fps/data/cases.json").unlink()
    check("a core left by an earlier version is refreshed", A.library() == root and (none / "fps/data/cases.json").is_file() and not A.older(root))
    # one library for both clients: a copy in the Codex cache finds the full one of Claude Code
    cx, cl = tmp / "codexhome", tmp / "claudehome"
    mine = cx / "plugins/cache/studio-market/studio/9.9.9/skills/motion-atlas"
    shutil.copytree(SKILL, mine)
    lib2 = cl / "plugins/data/studio-studio-market/motion-atlas"
    (lib2 / "data").mkdir(parents=True)
    (lib2 / "data/cmu_bvh.zip").write_bytes(b"x")
    (lib2 / "CHECKSUMS.sha256").write_bytes(raw)
    env2 = {k: v for k, v in os.environ.items() if k not in ("MOTION_ATLAS_DIR", "CLAUDE_PLUGIN_DATA")} | {"CLAUDE_CONFIG_DIR": str(cl), "CODEX_HOME": str(cx), "PYTHONIOENCODING": "utf-8"}
    ask = lambda: json.loads(subprocess.run([sys.executable, str(mine / "scripts/atlas.py"), "status"], capture_output=True, text=True, encoding="utf8", env=env2, timeout=60).stdout)["root"]
    check("Codex uses the library Claude Code installed", Path(ask()) == lib2, ask())
    shutil.rmtree(cl)
    check("Codex alone keeps its own", Path(ask()) == cx / "plugins/data/studio-studio-market/motion-atlas", ask())
    code, out = call("run", "build_viewer", root=none)
    check("tools that rebuild the library are refused", code == 1 and "ok" in out, out[:200])

    # install, repair, refusal, on a small library with its own list
    lib = tmp / "small"
    files = {"docs/a.md": b"# A\n", "data/index.json": b"{}", "data/big.bin": os.urandom(300000), "sub/x y.txt": "текст".encode()}
    for n, b in files.items():
        (lib / n).parent.mkdir(parents=True, exist_ok=True)
        (lib / n).write_bytes(b)
    listing = "".join(f"{sha(b)}  {n}\n" for n, b in files.items()).encode("utf8")
    (lib / "CHECKSUMS.sha256").write_bytes(listing)
    fake = tmp / "skill/skills/motion-atlas"
    shutil.copytree(SKILL / "scripts", fake / "scripts")
    (fake / "library").mkdir()
    (fake / "library/library.json").write_text(json.dumps(dict(meta, files=5, bytes=sum(map(len, files.values())) + len(listing), list_sha256=sha(listing))), encoding="utf8")
    shutil.copy(SKILL / "library/core.zip", fake / "library/core.zip")
    keep, ATLAS = ATLAS, fake / "scripts/atlas.py"
    to = tmp / "data/motion-atlas"
    code, out = call("install", "--from", lib, root=to)
    check("install from a folder", code == 0 and all((to / n).read_bytes() == b for n, b in files.items()), out[-400:])
    code, out = call("status", "--check", root=to)
    check("status finds nothing wrong", code == 0 and '"damaged_count": 0' in out and '"full"' in out, out[-400:])
    (to / "data/big.bin").write_bytes(b"broken")
    (to / "docs/a.md").unlink()
    code, out = call("status", "--check", root=to)
    check("a damaged and a missing file are found", "data/big.bin" in out and "docs/a.md" in out, out[-400:])
    pack = tmp / "small.zip"
    with zipfile.ZipFile(pack, "w") as z:
        for n, b in {**files, "CHECKSUMS.sha256": listing}.items():
            z.writestr("Top/" + n, b)
    code, out = call("install", "--from", pack, root=to)
    check("install from the zip repairs only what is broken", code == 0 and all((to / n).read_bytes() == b for n, b in files.items()) and '"copied": 2' in out, out[-400:])
    # download: resumes a broken one, refuses a damaged one, downloads nothing when all is there (file:// stands in for GitHub, so no 206)
    def edition(**z):
        (fake / "library/library.json").write_text(json.dumps(dict(meta, files=5, bytes=1, list_sha256=sha(listing), zip=dict(
            {"name": pack.name, "bytes": pack.stat().st_size, "sha256": sha(pack.read_bytes()), "url": pack.as_uri()}, **z))), encoding="utf8")
    edition(url=(tmp / "gone.zip").as_uri())
    code, out = call("install", root=to)
    check("a whole library is not downloaded again", code == 0 and "nothing downloaded" in out, out[-300:])
    shutil.rmtree(to)
    code, out = call("install", root=to)
    check("a failed download is told in words", code == 1 and "run the same command again" in out and "Traceback" not in out, out[-300:])
    edition(sha256="0" * 64)
    code, out = call("install", root=to)
    check("a damaged download is deleted", code == 1 and "damaged" in out and not list(to.parent.glob("*.zip")), out[-300:])
    edition()
    code, out = call("install", root=to)
    check("install downloads the library and removes the zip", code == 0 and all((to / n).read_bytes() == b for n, b in files.items()) and not list(to.parent.glob("*.zip")), out[-400:])
    (lib / "data/index.json").write_bytes(b"[1]")
    shutil.rmtree(to)
    code, out = call("install", "--from", lib, root=to)
    check("a changed source file is reported, not installed", code == 1 and "data/index.json" in out, out[-400:])
    evil = listing + f"{sha(b'x')}  ../evil.txt\n".encode()
    (lib / "CHECKSUMS.sha256").write_bytes(evil)
    (fake / "library/library.json").write_text(json.dumps(dict(meta, files=6, bytes=1, list_sha256=sha(evil))), encoding="utf8")
    code, out = call("install", "--from", lib, root=to)
    check("a path that leaves the folder is refused", code == 1 and not (to.parent / "evil.txt").exists(), out[-300:])
    code, out = call("install", "--from", tmp / "nowhere", root=to)
    check("a missing source is refused in words", code == 1 and "Traceback" not in out, out[-300:])
    ATLAS = keep

    # with the full library, when this machine has it
    os.environ.pop("MOTION_ATLAS_DIR")
    full = next((p for p in [Path(os.environ.get("ATLAS_TEST_LIBRARY", "-")), *(Path.home() / ".claude/plugins/data").glob("studio*/motion-atlas")] if (p / "data/cmu_bvh.zip").is_file()), None)
    if full:
        for cid, rowsn in (("02_01", None), ("M2_G04", 83), ("F1_D06", 144)):
            code, out = call("clip", cid, "--out", tmp / "c.bvh", root=full)
            text = (tmp / "c.bvh").read_text(encoding="ascii") if code == 0 else ""
            n = int(re.search(r"Frames: (\d+)", text).group(1)) if text else 0
            check(f"recording {cid} comes out whole", code == 0 and n == len(text.split("Frame Time:")[1].strip().splitlines()) - 1 and (rowsn in (None, n)), out[:200])
        code, out = call("clip", "02_01", "--first", "5", "--last", "99999", root=full)
        check("frames outside the recording are refused", code == 1 and "Traceback" not in out, out[:200])
    else:
        print("SKIP recordings: the full library is not installed here")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("FAILED: " + ", ".join(FAIL) if FAIL else "all passed")
sys.exit(bool(FAIL))
