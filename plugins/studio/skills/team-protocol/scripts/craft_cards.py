#!/usr/bin/env python3
"""Search the studio's craft libraries: short cards on how named practitioners solved a design or art problem.

  python craft_cards.py find "<words>" [--lib ux,env] [--topic T] [--level L] [--lang en|ru] [--limit 5] [--full]
  python craft_cards.py show <ID> [<ID> ...]    whole cards with sources; also a guide (R06, ux-hud)
  python craft_cards.py guides ["<words>"] [--lib L]   step-by-step selections, templates, terms (all but level)
  python craft_cards.py topics [--lib L]        topic codes with card counts

Libraries: level (level design), game (game design), env (environment art), ux (UX/UI), narrative (story, quests, text),
economy (economy, monetization, LiveOps), tech (technical art: shaders, VFX, rigs, tools, pipeline, performance).
No --lib: the best of all, several times slower.
Card texts are Russian, queries work in English and Russian. Stdlib only, offline, read-only.
Exit codes: 0 found, 1 nothing found or unknown ID, 2 wrong arguments or a broken library.
"""
import argparse
import json
import math
import os
import re
import sys
import unicodedata
import zipfile
from collections import Counter

SKILLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIBS = {"level": "level-designer", "game": "game-designer", "env": "environment-artist",
        "ux": "ux-ui-designer", "narrative": "narrative-designer", "economy": "economy-monetization-designer",
        "tech": "technical-artist"}
LABELS = (("answer", "Advice (library editor)"), ("do", "Do (library editor)"), ("example", "Made-up example (library editor)"),
          ("risk", "Risk (library editor)"), ("check", "Check (library editor)"))


class Problem(Exception):
    pass


class Library:
    """One cards.zip and its search index. Words of a query are matched by stem, then by synonym group."""

    def __init__(self, name):
        self.name = name
        path = os.path.join(SKILLS, LIBS[name], "library", "cards.zip")
        try:
            with zipfile.ZipFile(path) as z:
                self.cards, self.sources, self.guides, w = (
                    json.loads(z.read(n + ".json")) for n in ("cards", "sources", "guides", "words"))
        except (OSError, KeyError, ValueError, zipfile.BadZipFile) as e:
            raise Problem(f"library '{name}' is unreadable ({path}): {e}")
        self.by_id = {c["id"]: c for c in self.cards}
        self.topics, self.words, self.index = w["topics"], w, None
        self.ends = sorted(w["ends"], key=len, reverse=True)
        self.stems = {}

    def stem(self, word):
        if word not in self.stems:
            root = word
            if not word.isascii():
                root = next((word[:-len(e)] for e in self.ends
                             if word.endswith(e) and len(word) - len(e) >= 4), word)
            elif len(word) > 4 and word.isalpha():
                for end, new in (("ies", "y"), ("ing", ""), ("ed", ""), ("s", "")):
                    if word.endswith(end) and not word.endswith("ss") and len(word) - len(end) >= 3:
                        root = word[:-len(end)] + new
                        break
                root = root[:-1] if root.endswith("e") and len(root) > 4 else root
            self.stems[word] = root
        return self.stems[word]

    def split(self, text):
        text = unicodedata.normalize("NFKC", str(text)).casefold().replace("\u0451", "\u0435")
        return [self.stem(w) for w in re.findall(r"[^\W_]+", text)]

    def build(self):
        self.stop = set(sum(map(self.split, self.words["stop"]), []))
        self.filler = set(sum(map(self.split, self.words["filler"]), []))
        self.same, self.phrases = {}, {}  # stem -> group numbers, tuple of stems -> group numbers
        for n, group in enumerate(self.words["groups"]):
            for term in group:
                key = tuple(self.split(term))
                if len(key) == 1:
                    self.same.setdefault(key[0], set()).add(n)
                elif key:
                    self.phrases.setdefault(key, set()).add(n)
        self.longest = max(map(len, self.phrases), default=1)
        self.boost = {}
        for terms, ids in self.words["boost"]:
            ranks = {i: 1 - n / len(ids) for n, i in enumerate(ids)}
            for term in terms:
                self.boost.setdefault(tuple(self.split(term)), []).append(ranks)
        self.index = {c["id"]: self.weigh(c) for c in self.cards}
        seen = Counter()
        for doc in self.index.values():
            seen.update(doc.keys())  # a bare dict would add up its weights
        total = len(self.index)
        self.rare = {k: math.log(1 + (total - n + .5) / (n + .5)) for k, n in seen.items()}

    def groups(self, stems):
        """Synonym groups of the words and of the two- to N-word phrases in a text."""
        found = [(self.same.get(s, ()), i, 1) for i, s in enumerate(stems)]
        for n in range(2, self.longest + 1):
            for i in range(len(stems) - n + 1):
                hit = self.phrases.get(tuple(stems[i:i + n]))
                if hit:
                    found.append((hit, i, n))
        return found

    def weigh(self, c):
        """Stem or synonym group -> weight of the best field that has it, plus a little for every other field."""
        fields = [(13, c["q"]), (13, c.get("q_en", "")), (14, " ".join(c.get("tags", ()))),
                  *((12, x) for x in c.get("also", ())), (3, c.get("example", "")),
                  (6, c.get("answer", "")), (4, " ".join(c.get("do", ()))), (4, c.get("risk", "")),
                  (4, c.get("check", "")), (4, c.get("hints", "")), (4, c.get("level", ""))]
        for t in c["topic"]:
            fields += [(7, t + " " + self.topics.get(t, "")), (3, self.words["context"].get(t, ""))]
        for claim, place, sid in c["said"]:
            s = self.sources[sid]
            fields += [(7, claim), (3, place), (6, f"{s['title']} {s['author']} {s.get('publisher', '')}"),
                       (7, s.get("about", "")), (2, f"{s['kind']} {s.get('year', '')} {s.get('role', '')}")]
        for s in map(self.sources.get, c.get("extra", ())):
            fields.append((6, f"{s['title']} {s['author']} {s.get('publisher', '')}"))
        doc = {}
        for weight, text in fields:
            stems = self.split(text)
            keys = set(stems) - self.stop
            for hit, _, _ in self.groups(stems):
                keys.update(hit)
            for k in keys:
                old = doc.get(k, 0)
                doc[k] = max(old, weight) + min(old, weight) * .1
        return doc

    def search(self, query, keep=lambda c: True):
        """(score, card) best first. Score also says how much of the query the card covers."""
        if self.index is None:
            self.build()
        stems = self.split(query)
        parts, covered = [], set()
        for hit, i, n in sorted(self.groups(stems), key=lambda g: -g[2]):
            if n > 1 and not covered & set(range(i, i + n)):  # a known phrase counts as one idea
                covered.update(range(i, i + n))
                parts.append((stems[i:i + n], hit))
        lone = [(s, hit) for (hit, i, n), s in zip(self.groups(stems), stems) if i not in covered]
        lone = [(s, hit) for s, hit in lone if s not in self.stop]
        lone = [(s, hit) for s, hit in lone if s not in self.filler] or ([] if parts else lone)
        parts += [([s], hit) for s, hit in dict(lone).items()]
        ranks = [r for n in range(1, len(stems) + 1) for i in range(len(stems) - n + 1)
                 for r in self.boost.get(tuple(stems[i:i + n]), ()) if n == len(stems) or n > 1]
        whole = self.boost.get(tuple(stems), ())
        out = []
        for c in self.cards:
            if not keep(c):
                continue
            doc, score = self.index[c["id"]], 0
            for words, hit in parts:
                direct = sum(self.value(doc, w) for w in words) / len(words)
                score += max([direct, *(.8 * self.value(doc, g) for g in hit)])
            for r in ranks:
                score += 12 * r.get(c["id"], 0)
            for r in whole:
                score += 100 * r.get(c["id"], 0)
            if score:
                out.append((score / max(1, len(parts)), c))
        return sorted(out, key=lambda r: (-r[0], r[1]["id"]))

    def value(self, doc, key):
        w = doc.get(key, 0)
        return self.rare[key] * w / (w + 25) * 20 if w else 0


def source_line(s):
    who = s["author"] + (f", {s['role']}" if s.get("role") else "")
    return f"{who}. \"{s['title']}\"" + (f", {s['year']}" if s.get("year") else "") + f" [{s['kind']}, {s['lang']}]"


def brief(lib, c):
    text, _, sid = c["said"][0]
    head = f"{c['id']} [{lib.name}: {', '.join(c['topic'])}{', ' + c['level'] if c.get('level') else ''}] {c['q']}"
    return f"{head}\n  {c.get('answer') or text}\n  {source_line(lib.sources[sid])}"


def whole(lib, c):
    out = [f"{c['id']} [{lib.name}: {', '.join(c['topic'])}{', ' + c['level'] if c.get('level') else ''}]",
           f"Question: {c['q']}"]
    for claim, place, sid in c["said"]:
        s = lib.sources[sid]
        out += [f"Source says: {claim}", f"  {source_line(s)}", f"  where: {place} | read as: {s['basis']}",
                f"  {c.get('jump') or s['url']}"]
        out += [f"  {k}: {s[k]}" for k in ("about", "alt", "note") if s.get(k)]
    for s in map(lib.sources.get, c.get("extra", ())):
        out.append(f"More on the subject: {source_line(s)} {s['url']}" + (f" | {s['alt']}" if s.get("alt") else ""))
    if c.get("rule"):
        out.append(f"Standard: {c['rule']}")
    for key, label in LABELS:
        if c.get(key):
            out.append(f"{label}: {' -> '.join(c[key]) if isinstance(c[key], list) else c[key]}")
    if c.get("see"):
        out.append("See also: " + "; ".join(i + (f" ({why})" if why else "") for i, why in c["see"]))
    if c.get("recheck"):
        out.append("Recheck before use: the rule may have changed or not apply to your market (library editor)")
    if c.get("tags"):
        out.append("Tags: " + ", ".join(c["tags"]))
    return "\n".join(out)


def guide(lib, g):
    out = [f"{g['id']} [{g['topic']}] {g['title']}", f"  {g['about']}"]
    out += [f"  {i} {text or lib.by_id[i]['q']}" for i, text in g["steps"]]
    return "\n".join(out + [f"  {x}" for x in g.get("more", ())])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=("find", "show", "guides", "topics"))
    p.add_argument("words", nargs="*")
    p.add_argument("--lib", default="")
    p.add_argument("--topic")
    p.add_argument("--level")
    p.add_argument("--lang", choices=("en", "ru"), help="language of the original source")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--full", action="store_true")
    a = p.parse_args(argv)
    names = [x.strip() for x in a.lib.split(",") if x.strip()] or list(LIBS)
    if set(names) - set(LIBS):
        raise Problem(f"unknown library in '{a.lib}'; use {', '.join(LIBS)}")
    if a.limit < 1:
        raise Problem("--limit must be 1 or more")
    libs = [Library(n) for n in names]
    if a.cmd == "topics":
        for lib in libs:
            count = Counter(t for c in lib.cards for t in set(c["topic"]))
            print(f"{lib.name} ({len(lib.cards)} cards, {len(lib.sources)} sources): "
                  + ", ".join(f"{t} {n}" for t, n in sorted(count.items())))
            levels = Counter(c["level"] for c in lib.cards if c.get("level"))
            if levels:
                print("  levels: " + ", ".join(f"{t} {n}" for t, n in levels.items()))
        return 0
    if a.cmd == "show":
        if not a.words:
            raise Problem("show needs at least one ID")
        missing = 0
        for key in a.words:
            hits = [whole(lib, c) for lib in libs for c in lib.cards if c["id"].casefold() == key.casefold()]
            hits += [guide(lib, g) for lib in libs for g in lib.guides if g["id"].casefold() == key.casefold()]
            for text in hits:  # two libraries may use one ID: show both, each names its library
                print(text, end="\n\n")
            if not hits:
                missing = 1
                print(f"no card {key}", file=sys.stderr)
        return missing
    query = " ".join(a.words)
    if a.cmd == "guides":
        shown = 0
        for lib in libs:
            if not lib.guides:
                continue
            lib.build()
            want = [{s, *lib.same.get(s, ())} for s in lib.split(query) if s not in lib.stop]
            for g in lib.guides:
                stems = lib.split(f"{g['id']} {g['title']} {g['about']} {g['topic']} {g.get('words', '')}")
                have = set(stems).union(*(hit for hit, _, _ in lib.groups(stems)))
                if all(w & have for w in want):
                    print(guide(lib, g) if want else f"{g['id']} {g['title']}")
                    shown += 1
        return 0 if shown else 1
    if not query.strip():
        raise Problem("find needs words; for a list of subjects use: topics")
    for flag, known in (("topic", {t for lib in libs for c in lib.cards for t in c["topic"]}),
                        ("level", {c.get("level") for lib in libs for c in lib.cards} - {None})):
        if getattr(a, flag) and getattr(a, flag) not in known:
            raise Problem(f"no --{flag} '{getattr(a, flag)}' in {', '.join(names)}; known: {', '.join(sorted(known))}")
    found = []
    for lib in libs:
        def keep(c):
            return ((not a.topic or a.topic in c["topic"]) and (not a.level or a.level == c.get("level"))
                    and (not a.lang or any(lib.sources[s]["lang"] == a.lang for _, _, s in c["said"])))
        found += [(score, lib, c) for score, c in lib.search(query, keep)[:a.limit]]
    found.sort(key=lambda r: -r[0])
    for _, lib, c in found[:a.limit]:
        print(whole(lib, c) if a.full else brief(lib, c), end="\n\n" if a.full else "\n")
    if not found:
        print("nothing found: use other or fewer words, drop a filter, or try the other language", file=sys.stderr)
    return 0 if found else 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except Problem as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)
