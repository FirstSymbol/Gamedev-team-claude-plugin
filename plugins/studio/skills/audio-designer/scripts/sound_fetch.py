"""Fetch free sounds with a clean licence, each file checked against the hash of its source and written into a register.

  python sound_fetch.py bank --to BANK_DIR --score score.json [more.json]     the real instruments and drums a score needs, only the notes it plays
  python sound_fetch.py bank --to BANK_DIR piano strings snare                whole instruments (5-240 MB each) and drums (.1-14 MB); names: sampler.py --list
  python sound_fetch.py find --to CLIP_DIR "glass break"                      real recordings (CC0): list what fits, download nothing
  python sound_fetch.py clips --to CLIP_DIR "glass break" [--most 8]          the same and download them, or give ids: clips --to DIR 423337 363089
  python sound_fetch.py clips --to CLIP_DIR --recipes book.json [--only NAME]  every clip that recipes of sfx_make.py name by id
  python sound_fetch.py hits --to CLIP_DIR 405112 [more ids]                  the single hits of fetched clips, numbered, with the reason why one is not usable

Sources: VSCO 2 CE and VCSL (CC0 instrument libraries, pinned commits, git hashes), FSD50K (single clips whose own licence is CC0, CRC of the official archive).
Nothing else is allowed here: a sound from anywhere else enters the project by hand, with its licence in the source register (G-320). No account, no key, no upload.
CC0 says what the uploader allowed, not that the uploader owned it: titles that name films, games, radio or people are skipped. Keep DIR outside the plugin and the game repository.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import struct
import sys
import time
import urllib.parse
import urllib.request
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aud as A  # noqa: E402
import audio_check as C  # noqa: E402
import sampler as S  # noqa: E402

AGENT = {"User-Agent": "audio-asset-fetcher/1.0 (automated client)"}
FSD = "https://zenodo.org/api/records/4060432/files/{}/content"
FSD_FILES = {"FSD50K.metadata.zip": "b9ea0c829a411c1d42adb9da539ed237", "FSD50K.ground_truth.zip": "ca27382c195e37d2269c4c866dd73485"}
FSD_INDEX = {"dev": ("FSD50K.dev_audio.zip", 2302700512, 3962717), "eval": ("FSD50K.eval_audio.zip", 3036675385, 1000284)}
RISK = re.compile(r"youtube|\b(movie|film|tv show|television|trailer|video ?game|nintendo|playstation|xbox|mario|minecraft|ripped|sampled from|taken from|extracted from|recorded from|radio|song|lyrics|voice of|speech by|president|announcer)\b"
                  r"|non.?commercial|not for commercial|credit me|please credit|attribution", re.I)


def get(url, part=None, tries=4):
    for i in range(tries):
        try:
            h = {**AGENT, **({"Range": f"bytes={part[0]}-{part[0] + part[1] - 1}"} if part else {})}
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=90) as r:
                return r.read()
        except OSError as e:
            if i == tries - 1 or getattr(e, "code", 0) in (403, 404, 410):
                raise OSError(f"{url.split('/')[2]} answers: {e}") from e
            time.sleep(2 ** i)


def keep(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)


def register(folder, rows):
    p = os.path.join(folder, "SOURCES.csv")
    old = list(csv.DictReader(open(p, encoding="utf-8", newline=""))) if os.path.exists(p) else []
    names = ["file", "source", "url", "id", "sha256", "licence", "class", "date", "author", "title"]
    have = {r["file"]: r for r in old}
    have.update({r["file"]: r for r in rows})
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, names)
        w.writeheader()
        w.writerows(have[k] for k in sorted(have))


# ---------------------------------------------------------------- instruments
def tree(folder, lib):
    """Path -> (git hash, size) of a library at its pinned commit."""
    p = os.path.join(folder, lib, "_tree.json")
    if not os.path.exists(p):
        repo, commit, _ = S.LIBS[lib]
        t = json.loads(get(f"https://api.github.com/repos/{repo}/git/trees/{commit}?recursive=1"))
        if t.get("truncated"):
            raise OSError("the file list of the library came back incomplete")
        keep(p, json.dumps({e["path"]: [e["sha"], e["size"]] for e in t["tree"] if e["type"] == "blob"}).encode())
    return json.load(open(p, encoding="utf-8"))


def pull(folder, lib, paths):
    """Download files of one library side by side; every one must have the git hash of the pinned commit."""
    repo, commit, licence = S.LIBS[lib]
    t, lower = tree(folder, lib), None
    todo, rows = [], []
    for q in paths:
        if q not in t:                                                          # .sfz files are written on Windows: upper and lower case may differ
            lower = lower or {k.lower(): k for k in t}
            if q.lower() not in lower:
                raise ValueError(f"{lib} has no file {q}")
        real = q if q in t else lower[q.lower()]
        if not os.path.exists(os.path.join(folder, lib, q)):
            todo.append((q, real))

    def one(a):
        q, real = a
        d = get(f"https://raw.githubusercontent.com/{repo}/{commit}/{urllib.parse.quote(real)}")
        if hashlib.sha1(b"blob %d\0" % len(d) + d).hexdigest() != t[real][0]:
            raise OSError(f"{q}: the file is not the one of the pinned commit")
        keep(os.path.join(folder, lib, q), d)
        return {"file": f"{lib}/{q}", "source": repo, "url": f"https://github.com/{repo}/tree/{commit[:12]}", "id": t[real][0], "sha256": hashlib.sha256(d).hexdigest(), "licence": licence, "class": "cc0", "date": time.strftime("%Y-%m-%d"), "author": "Versilian Studios", "title": os.path.basename(q)}, len(d)
    size = 0
    with ThreadPoolExecutor(8) as ex:
        for r, n in ex.map(one, todo):
            rows.append(r)
            size += n
    if rows:
        register(folder, rows)
    return len(rows), size


def bank(to, names=(), scores=()):
    need, drums, synth = {n: None for n in names if n not in S.DRUMS}, {n for n in names if n in S.DRUMS}, set()
    for s in scores:
        import music_make as M
        for t in M.read_score(json.load(open(s, encoding="utf-8")))[0]:
            n = t["tr"]["inst"]
            if n in S.BANK and t["notes"]:
                need.setdefault(n, set())
                if need[n] is not None:
                    need[n] |= {int(e[2]) for e in t["notes"]}
            for h in t["hits"]:
                (drums if h[1] in S.DRUMS else synth).add(h[1])
    if not need and not drums:
        raise ValueError("nothing to fetch: name instruments or drums (sampler.py --list) or give a score that uses them" + (f"; only as synthesis: {', '.join(sorted(synth))}" if synth else ""))
    unknown = [n for n in need if n not in S.BANK]
    if unknown:
        raise ValueError(f"unknown instruments {unknown}: {', '.join(S.BANK)}; drums: {', '.join(S.DRUMS)}")
    done, files, size = {}, 0, 0
    for n, notes in need.items():
        for _, _, lib, sfz in S.BANK[n][0]:
            k, z = pull(to, lib, [sfz])
            files, size = files + k, size + z
        p, want = S.Player(n, to), {}
        for lo, hi, base, rs in p.parts:
            for r in rs:
                want.setdefault(os.path.basename(base), set())
                if notes is None:
                    want[os.path.basename(base)].add(r["file"])
        for m in notes or ():
            for v in (.35, .5, .65, .8, .95):
                base, rs = p.choose(m, v)
                want[os.path.basename(base)] |= {r["file"] for r in rs}
        for lib, fs in want.items():
            k, z = pull(to, lib, sorted(fs))
            files, size = files + k, size + z
        done[n] = {k: len(v) for k, v in want.items() if v}
    kit = {}
    for n in sorted(drums):                                                       # a drum always comes whole: its takes are aligned to each other
        fs = [f for la in S.drum_files(n) for f in la]
        k, z = pull(to, S.DRUMS[n]["lib"], fs)
        files, size, kit[n] = files + k, size + z, {S.DRUMS[n]["lib"]: len(fs)}
    return {"ok": True, "to": os.path.abspath(to), "instruments": done, **({"drums": kit} if kit else {}), **({"drums_only_synth": sorted(synth)} if synth else {}), "new_files": files, "mb": round(size / 1e6, 1), "licence": "CC0-1.0, no credit needed", "next": f"music_make.py SCORE --out DIR --bank {to}"}


# ---------------------------------------------------------------- recordings
def catalogue(folder):
    """id -> title, tags, labels, part and checksum for every FSD50K clip whose own licence is CC0 and whose text raises no doubt."""
    p = os.path.join(folder, "_fsd50k_cc0.json")
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    z = {}
    for n, md5 in FSD_FILES.items():
        d = get(FSD.format(n))
        if hashlib.md5(d).hexdigest() != md5:
            raise OSError(f"{n} has another checksum than published")
        z[n] = zipfile.ZipFile(io.BytesIO(d))
    pick = lambda q, e: next(q.open(n) for n in q.namelist() if n.endswith(e))
    m, g = z["FSD50K.metadata.zip"], z["FSD50K.ground_truth.zip"]
    r = {}
    for part, (f, a, k) in FSD_INDEX.items():
        info = json.load(pick(m, f"{part}_clips_info_FSD50K.json"))
        labels = {q["fname"]: q["labels"].split(",") for q in csv.DictReader(io.TextIOWrapper(pick(g, f"{part}.csv"), "utf-8"))}
        c, i, crc = get(FSD.format(f), (a, k)), 0, {}
        while c[i:i + 4] == b"PK\x01\x02":
            v = struct.unpack("<IHHHHHHIIIHHHHHII", c[i:i + 46])
            crc[os.path.basename(c[i + 46:i + 46 + v[10]].decode())] = [v[7], v[9]]
            i += 46 + v[10] + v[11] + v[12]
        for k_, q in info.items():
            text = f"{q['title']} {' '.join(q['tags'])} {q['description']}"
            if "publicdomain/zero" in q["license"] and not RISK.search(text) and f"{k_}.wav" in crc:
                r[k_] = {"title": q["title"], "tags": q["tags"], "labels": labels.get(k_, []), "by": q["uploader"], "part": part, "crc": crc[f"{k_}.wav"], "text": q["description"][:300]}
    keep(p, json.dumps(r).encode())
    return r


def fit(q, words):
    """How well a clip answers the words: labels and titles count most."""
    s = 0
    for w in words:
        w = w.lower().rstrip("s")
        s += 3 * (w in " ".join(q["labels"]).lower()) + 3 * (w in q["title"].lower()) + 1.5 * any(w in t.lower() for t in q["tags"]) + .5 * (w in q["text"].lower())
    return s if s >= 2.5 * len(words) else 0


def judge(x, sr):
    """What makes a recording useless as a source: clipped, noisy, once an MP3."""
    y = A.two(x).mean(1)
    pk = np.abs(y).max()
    hot = np.abs(y) >= .9999 * pk
    w = int(.05 * sr)
    e = np.sqrt(np.convolve(y ** 2, np.ones(w) / w, "valid")[::w // 5] + 1e-14) if len(y) > w else np.array([1e-7])
    n = 4096
    z = np.pad(y, (0, max(0, n - len(y))))
    P = np.mean([np.abs(np.fft.rfft(z[a:a + n] * np.hanning(n))) ** 2 for a in range(0, len(z) - n + 1, n // 2)], 0)
    f = np.fft.rfftfreq(n, 1 / sr)
    band = lambda a, b: 10 * np.log10(P[(f >= a) & (f < b)].mean() + 1e-20)
    bad = []
    if pk > .98 and bool(np.any(hot[:-2] & hot[1:-1] & hot[2:])):
        bad.append("clipped")
    if A.db(e.max() / e.min()) < 30:
        bad.append("noisy or without silence")
    if band(19000, 20500) - band(12000, 15000) < -20:
        bad.append("was an MP3")
    return bad


def clips(to, words, most=8, load=True):
    cat, ids = catalogue(to), [w for w in words if w.isdigit()]
    if ids:
        hit = [(9, i) for i in dict.fromkeys(ids) if i in cat]
        most = len(hit)                                                                       # clips asked for by number all come, the limit is for a search by words
        miss = [i for i in ids if i not in cat]
        if miss:
            raise ValueError(f"not in the list of clean CC0 clips: {miss}")
    else:
        q = " ".join(words).split()
        hit = sorted(((fit(v, q), k) for k, v in cat.items()), reverse=True)
        hit = [(s, k) for s, k in hit if s > 0]
    shown = [{"id": k, "title": cat[k]["title"], "labels": cat[k]["labels"][:3], "kb": cat[k]["crc"][1] // 1000} for _, k in hit[:max(most * 3, 12) if not load else most]]
    note = {} if ids or 0 < len(hit) <= len(shown) else {"note": "no clean CC0 clip fits: try fewer or other words" if not hit else f"{len(hit)} clips fit, only the best {len(shown)} are {'fetched' if load else 'shown'}: --most {'N' if load else math.ceil(len(hit) / 3)} brings {'more' if load else 'all of them'}, more words narrow the search"}
    if not load:
        return {"ok": bool(hit), "found": len(hit), "shown": len(shown), **note, "clips": shown, "next": "clips --to DIR id id ..."}

    def one(k):
        c = cat[k]
        d = get(f"https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/main/clips/{c['part']}/{k}.wav")
        if zlib.crc32(d) != c["crc"][0] or len(d) != c["crc"][1]:
            raise OSError(f"clip {k} is not the one of the official archive")
        f = os.path.join(to, f"{k}.wav")
        keep(f, d)
        x, sr, _ = A.read(f)
        return k, {"title": c["title"], "s": round(len(x) / sr, 2), "faults": judge(x, sr)}, {"file": f"{k}.wav", "source": "FSD50K / Freesound", "url": f"https://freesound.org/s/{k}/", "id": k, "sha256": hashlib.sha256(d).hexdigest(), "licence": "CC0-1.0", "class": "cc0", "date": time.strftime("%Y-%m-%d"), "author": c["by"], "title": c["title"]}
    with ThreadPoolExecutor(6) as ex:
        got = list(ex.map(one, [k for _, k in hit[:most]]))
    register(to, [r for _, _, r in got])
    return {"ok": bool(got), "to": os.path.abspath(to), "found": len(hit), "fetched": len(got), **note, "clips": {k: v for k, v, _ in got}, "clean": [k for k, v, _ in got if not v["faults"]], "licence": "CC0-1.0 per clip; name FSD50K in the credits as a courtesy"}


def hits(to, ids):
    """Numbers for "id": "405112:3" in a recipe. "the next sound cuts its tail" on a door or a lock means: take the passage, "405112@1.2-1.9"."""
    r = {}
    for i in ids:
        x, sr, _ = A.read(os.path.join(to, f"{i}.wav"))
        r[i] = {"s": round(len(x) / sr, 1), "clip": judge(x, sr), "hits": C.hits(x, sr)}
    return {"ok": True, "clips": r, "good": {i: [h["hit"] for h in v["hits"] if "fault" not in h] for i, v in r.items()}}


def main(what, to, words, score, most, recipes="", only=""):
    if what == "bank":
        return bank(to, words, score)
    if what == "hits":
        return hits(to, words)
    if recipes:
        b = json.load(open(recipes, encoding="utf-8"))
        b = b if isinstance(b, list) else b.get("sounds", [b])
        words = sorted({re.split("[:@]", str(i))[0] for q in b if not only or q["name"] in only.split(",") for la in q["layers"] if la.get("id") for i in (la["id"] if isinstance(la["id"], list) else [la["id"]])})
        words, most = [w for w in words if not os.path.exists(os.path.join(to, w + ".wav"))], 10 ** 6
        if not words:
            return {"ok": True, "to": os.path.abspath(to), "clips": {}, "note": "every clip of these recipes is already there"}
    if not words:
        raise ValueError("say what to look for")
    return clips(to, words, most, what == "clips")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=["bank", "find", "clips", "hits"])
    p.add_argument("words", nargs="*")
    p.add_argument("--to", required=True)
    p.add_argument("--score", nargs="+", default=[])
    p.add_argument("--most", type=int, default=8)
    p.add_argument("--recipes", default="")
    p.add_argument("--only", default="")
    A.cli(main, p)
