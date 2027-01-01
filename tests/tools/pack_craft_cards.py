#!/usr/bin/env python3
"""Pack the three owner datasets into skills/<role>/library/cards.zip, the form craft_cards.py searches.

Usage: python -X utf8 tests/tools/pack_craft_cards.py --level <LevelDesign-KB> --game <game-design-library> --env <Environment-Artist-KB>
Each argument is a folder with the unpacked dataset zip. Name only the library that has a new edition: the others stay.
The dataset code is imported from those folders (its search vocabulary), so run it on your own datasets only.
Then: python -m pytest -q tests/test_craft_cards.py
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILLS = os.path.join(ROOT, "plugins", "studio", "skills")
ENDS = ("иями ями ами иях иям ием ией ении ение ения ению его ого ому ему ыми ими цией цию ции ция ться тся "
        "ать еть ить уть их ых ии ют ут ет ит ся ым им ом ем ов ев ах ях ам ям ый ий ой ая яя ую юю ые ие ое "
        "ее ей ия ию а я ы и е о у ю ь").split()


def jsonl(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return json.load(f)


def clean(d):
    return {k: v for k, v in d.items() if v not in ("", "-", None, [])}


def vocab(folder, code):
    """Run a snippet against the dataset's own search module, in its own process."""
    r = subprocess.run([sys.executable, "-X", "utf8", "-c",
                        "import json,sys;sys.path.insert(0,sys.argv[1]);" + code, folder],
                       capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(r.stdout)


def level(d):
    phrases, groups, stop, filler, context, topics, grades = vocab(
        d, "from ldbase import search as s,dataset as t;"
           "print(json.dumps([s.PHRASES,s.GROUPS,sorted(s.STOP),s.FILLER,s.CONTEXT,t.TOPICS,t.GRADES]))")
    groups = [g.split() for g in groups] + [[word, phrase] for phrase, word in phrases.items()]
    sources = {s["id"]: clean({"title": s["title"], "author": s["author"], "role": s["role"], "year": s["year"],
                               "lang": s["lang"], "kind": s["kind"], "basis": s["basis"], "publisher": s["publisher"],
                               "url": s["url"], "alt": s["alternate_url"], "note": s["access_note_ru"]})
               for s in jsonl(d, "output", "sources.jsonl")}
    cards = [clean({"id": c["id"], "topic": [c["topic"]], "level": c["grade"], "tags": c["tags"], "q": c["question_ru"],
                    "answer": c["answer_ru"], "do": c["steps_ru"], "risk": c["pitfall_ru"], "check": c["test_ru"],
                    "said": [[e["claim_ru"], e["locator"], e["source_id"]] for e in c["evidence"]]})
             for c in jsonl(d, "output", "cards.jsonl")]
    return cards, sources, [], {"groups": groups, "stop": stop, "filler": filler, "topics": topics,
                                "context": context, "boost": []}


def game(d):
    tax, search = load(d, "data", "taxonomy.json"), load(d, "metadata", "search.json")
    sources = {s["source_id"]: clean({"title": s["title"], "author": s["author"], "year": s["year"],
                                      "lang": s["language"], "kind": s["format"], "basis": s["access"],
                                      "url": s["url"], "alt": s["media_url"], "about": s["context"]})
               for s in jsonl(d, "data", "sources.jsonl")}
    cards = [clean({"id": c["id"], "topic": [c["role"], c["sector"], c["stage"]], "tags": c["tools"], "q": c["question"],
                    "said": [[c["summary"], c["locator"], c["source_id"]]], "do": [c["artifact"]], "check": c["check"],
                    "jump": c["jump_url"]}) for c in jsonl(d, "data", "practices.jsonl")]
    guides = [{"id": r["id"], "title": r["title"], "about": r["description"], "topic": r["topic"],
               "steps": [[s["id"], s["instruction"]] for s in r["steps"]]} for r in jsonl(d, "data", "routes.jsonl")]
    guides += [{"id": "T%02d" % i, "title": t["tool"], "about": t["purpose"], "topic": t["section"],
                "steps": [[x, ""] for x in t["examples"]]}
               for i, t in enumerate(load(d, "metadata", "tool_guides.json"), 1)]
    labels = {}
    for part in ("role", "sector", "stage"):  # a code may be both a role and a sector or a stage: keep both names
        for k, name in tax["labels"][part].items():
            labels[k] = f"{labels[k]} / {name}" if k in labels and labels[k] != name else name
    return cards, sources, guides, {"groups": search["aliases"], "stop": search["stop"], "filler": [], "topics": labels,
                                    "context": {},
                                    "boost": [[[t["name"], *t["terms"]], t["ids"]] for t in search["topics"]]}


def env(d):
    aliases, stop, topics, hints = vocab(
        d, "from tools import lexicon as s,corpus as t;from pathlib import Path;"
           "rows=[json.loads(x) for x in (Path(sys.argv[1])/'dist'/'cards.jsonl').read_text('utf-8').splitlines()];"
           "print(json.dumps([s.ALIASES,sorted(s.STOP),t.TOPICS,{c['id']:s.hints(c) for c in rows}]))")
    sources = {s["id"]: clean({"title": s["title"], "author": s["author"], "role": s["credit"], "year": s["year"],
                               "lang": s["lang"], "kind": s["kind"], "basis": s["basis"],
                               "publisher": s["publisher"], "url": s["url"]})
               for s in jsonl(d, "dist", "sources.jsonl")}
    cards = [clean({"id": c["id"], "topic": [c["topic"]], "level": c["level"], "tags": c["terms"], "q": c["question"],
                    "q_en": c["question_en"], "said": [[c["insight"], c["locator"], c["source_id"]]],
                    "do": [c["action"]], "check": c["check"], "hints": hints[c["id"]]})
             for c in jsonl(d, "dist", "cards.jsonl")]
    return cards, sources, [], {"groups": [], "stop": stop, "filler": [], "topics": topics, "context": aliases,
                                "boost": []}


def pack(role, data):
    cards, sources, guides, words = data
    ids = {c["id"] for c in cards}
    if len(ids) != len(cards) or not {s for c in cards for _, _, s in c["said"]} <= set(sources):
        sys.exit(f"{role}: repeated card ID or a card without its source")
    if not all(s[0] in ids for g in guides for s in g["steps"]):
        sys.exit(f"{role}: a guide names an unknown card")
    words["ends"] = ENDS
    parts = {"cards.json": cards, "sources.json": sources, "guides.json": guides, "words.json": words}
    out = os.path.join(SKILLS, role, "library", "cards.zip")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with zipfile.ZipFile(out, "w") as z:
        for name, value in parts.items():  # fixed date: the same data gives the same file
            info = zipfile.ZipInfo(name, (2027, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, json.dumps(value, ensure_ascii=False, separators=(",", ":")), compresslevel=9)
    with open(out, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()[:12]
    print(f"{role}: {len(cards)} cards, {len(sources)} sources, {len(guides)} guides, "
          f"{os.path.getsize(out) // 1024} KB, sha256 {digest}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("level", "game", "env"):
        p.add_argument("--" + name)
    a = p.parse_args()
    for folder, role, make in ((a.level, "level-designer", level), (a.game, "game-designer", game),
                               (a.env, "environment-artist", env)):
        if folder:
            pack(role, make(os.path.abspath(folder)))
