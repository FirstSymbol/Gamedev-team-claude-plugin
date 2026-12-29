"""Rebuild the part of the motion library that ships inside the plugin: python tests/tools/motion_atlas_core.py <library folder> [<library zip>]

Writes skills/motion-atlas/library/core.zip (texts, tools, indexes, small tables: same relative paths, same bytes, plus the full CHECKSUMS.sha256) and
library.json (size and hash of the full library that `atlas.py install` accepts). Refuses files that differ from the list, private paths and mail addresses.
"""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "plugins/studio/skills/motion-atlas/library"
WHOLE = ("docs/", "tools/", "lab/", "data/akb-1.1.11/", "data/fp_studies/", "data/practice/", "data/pace/", "data/grasp/", "data/hinge/", "data/handle/",
         "fps/docs/", "fps/tools/", "fps/data/")
ONE = {"viewer/search.data.js", "data/accad/index.json", "data/strides/index.json", "data/passage/index.json"}
HEAVY = re.compile(r"\.(npz|gz|zip|blend|glb|mp4|webm|png|jpg|csv)$", re.I)
CREDIT = {"data/CMU-NOTICE.txt"}  # names the author of the conversion, must stay as published
PRIVATE = re.compile(rb"[A-Za-z]:[\\/]+(Users|General|Work)\b|/home/[a-z]|OneDrive|[\w.+-]+@[\w-]+\.(com|ru|net|org|io)\b")


def wanted(p):
    if HEAVY.search(p):
        return False
    if "/" not in p or p in ONE or p.startswith(WHOLE) or re.fullmatch(r"fps/(hand/)?[^/]+\.md", p):
        return True
    top, _, name = p.rpartition("/")
    return top in ("data", "data/fps", "data/hands") and name.endswith((".json", ".txt", ".md")) or (top in ("data/accad", "data/passage") and name.endswith((".txt", ".md")))


def main(root, archive=None):
    root = Path(root)
    raw = (root / "CHECKSUMS.sha256").read_bytes()
    rows = dict(reversed(x.split("  ", 1)) for x in raw.decode("utf8").splitlines() if x.strip())
    OUT.mkdir(parents=True, exist_ok=True)
    n = size = 0
    with zipfile.ZipFile(OUT / "core.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(rows) + ["CHECKSUMS.sha256"]:
            if p in rows and not wanted(p):
                continue
            b = (root / p).read_bytes()
            if p in rows and hashlib.sha256(b).hexdigest() != rows[p]:
                raise SystemExit(f"{p} differs from CHECKSUMS.sha256")
            hit = PRIVATE.search(b)
            if hit and p not in CREDIT:
                raise SystemExit(f"{p} holds a private path or address: {hit.group()!r}")
            z.writestr(zipfile.ZipInfo(p, (2026, 1, 1, 0, 0, 0)), b, zipfile.ZIP_DEFLATED, 9)
            n, size = n + 1, size + len(b)
    meta = {"name": "motion-atlas library", "files": len(rows) + 1, "bytes": sum((root / p).stat().st_size for p in rows) + len(raw), "list_sha256": hashlib.sha256(raw).hexdigest(),
            "core_files": n}
    if archive:
        h = hashlib.sha256()
        with open(archive, "rb") as f:
            for part in iter(lambda: f.read(1 << 22), b""):
                h.update(part)
        edition = re.search(r"-v(\d+)\.zip$", Path(archive).name)
        if not edition:
            sys.exit("name the zip Animation-Dataset-RU-v<N>.zip: the plugin downloads it from the GitHub release dataset-v<N>")
        meta["zip"] = {"name": Path(archive).name, "bytes": Path(archive).stat().st_size, "sha256": h.hexdigest(),
                       "url": f"https://github.com/FirstSymbol/Gamedev-team-claude-plugin/releases/download/dataset-v{edition[1]}/{Path(archive).name}"}  # upload it there first
    (OUT / "library.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf8", newline="\n")
    print(f"{n} files, {size / 1e6:.1f} MB -> core.zip {(OUT / 'core.zip').stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(*sys.argv[1:3])
