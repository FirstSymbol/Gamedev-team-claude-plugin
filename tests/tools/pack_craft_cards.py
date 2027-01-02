#!/usr/bin/env python3
"""Pack the owner datasets into skills/<role>/library/cards.zip, the form craft_cards.py searches.

Usage: python -X utf8 tests/tools/pack_craft_cards.py --level <LevelDesign-KB> --game <game-design-library> --env <Environment-Artist-KB> <environment-artist>
       ... --ux <UI-UX-Designer-KB> --narrative <Narrative-Designer-KB> --economy <Economy-LiveOps-...> --tech <Technical-Artist-KB>
Each argument is a folder with the unpacked dataset zip (--env takes both environment datasets, in this order). Name only the library that has a new edition: the others stay.
The dataset code is imported from those folders (its search vocabulary), so run it on your own datasets only.
Then: python -m pytest -q tests/test_craft_cards.py
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILLS = os.path.join(ROOT, "plugins", "studio", "skills")
ENDS = ("иями ями ами иях иям ием ией ении ение ения ению его ого ому ему ыми ими цией цию ции ция ться тся "
        "ается аются яется яются ется ются ится ятся аться иться "
        "ает ают яет яют ать еть ить уть их ых ии ют ут ет ит ся ым им ом ем ов ев ах ях ам ям ый ий ой ая яя ую юю ые ие ое "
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


# a topic of the first environment dataset -> the same topic of the second one
SAME_TOPIC = {"texturing": "textures", "vegetation": "foliage", "style": "stylization", "optimization": "performance"}


def env(d, d2):
    """Both environment datasets in one library."""
    cards, sources, _, words = env_first(d)
    more, more_sources, guides, second = env_second(d2)
    for c in cards:
        c["topic"] = [SAME_TOPIC.get(t, t) for t in c["topic"]]
    if set(sources) & set(more_sources):
        sys.exit("env: the datasets share a source ID")
    context = {}
    for t, text in words["context"].items():
        context[SAME_TOPIC.get(t, t)] = text
    return cards + more, {**sources, **more_sources}, guides, {
        "groups": second["groups"], "stop": sorted({*words["stop"], *second["stop"]}), "filler": [],
        "topics": {**{k: v for k, v in words["topics"].items() if k not in SAME_TOPIC}, **second["topics"]},
        "context": context, "boost": []}


def psv_groups(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return [x.strip().split("|") for x in f if x.strip() and not x.startswith("#")]


def env_second(d):
    tax = load(d, "data", "taxonomy.json")
    stop = vocab(d, "from eakb import terms as s;print(json.dumps(sorted(s.STOP)))")
    jump = {c["id"]: c["metadata"].get("timestamp_url") for c in jsonl(d, "data", "chunks.jsonl")}
    sources = {s["id"]: clean({"title": s["title"], "author": s["author"] or s["publisher"], "role": s["role"],
                               "year": s["year"], "lang": s["language"], "kind": s["type"], "basis": s["basis"],
                               "publisher": s["publisher"], "url": s["url"],
                               "alt": " ".join(x for x in (s["media_url"], s["extra_url"]) if x)})
               for s in jsonl(d, "data", "sources.jsonl")}
    cards = [clean({"id": c["id"], "topic": [c["topic"]], "level": c["grade"], "tags": c["tools"] + c["tags"],
                    "q": c["question"], "said": [[c["evidence"], c["locator"], c["source_id"]]], "do": [c["action"]],
                    "risk": c["caveat"], "check": c["check"], "jump": jump[c["id"]]})
             for c in jsonl(d, "data", "cards.jsonl")]
    guides = [{"id": "env-" + k, "title": g["title"], "about": g["goal"], "topic": "route",
               "steps": [[i, "" if n else f"{s['title']}. Проверка: {s['check']}"]
                         for s in g["steps"] for n, i in enumerate(s["ids"])]}
              for k, g in load(d, "data", "collections.json").items()]
    topics = {k: f"{ru} / {en}" for k, (_, ru, en) in tax["topics"].items()}
    return cards, sources, guides, {"groups": psv_groups(d, "data", "aliases.txt"), "stop": stop, "topics": topics}


def narrative(d):
    tax = load(d, "data", "taxonomy.json")
    stop = vocab(d, "from narrative import retrieval as s;print(json.dumps(sorted(s.STOP)))")
    sources = {s["id"]: clean({"title": s["title"], "author": s["author"], "role": s["role"], "year": s["year"],
                               "lang": s["lang"], "kind": s["format"], "basis": s["basis"],
                               "publisher": s["publisher"], "url": s["url"], "alt": s["transcript_url"]})
               for s in jsonl(d, "data", "sources.jsonl")}
    cards = [clean({"id": c["id"], "topic": [c["topic"]], "level": c["level"], "tags": c["keywords"], "q": c["question"],
                    "said": [[c["finding"], c["locator"], c["source_id"]]], "do": [c["practice"]], "check": c["check"]})
             for c in jsonl(d, "data", "cards.jsonl")]
    guides = [{"id": "nar-" + g["id"], "title": g["title"], "about": g["deliverable"], "topic": "route",
               "steps": [[i, "" if n else s["action"]] for s in g["steps"] for n, i in enumerate(s["card_ids"])]}
              for g in jsonl(d, "data", "workflows.jsonl")]
    return cards, sources, guides, {"groups": psv_groups(d, "narrative", "lexicon.txt"), "stop": stop, "filler": [],
                                    "topics": {k: f"{t['ru']} / {t['en']}" for k, t in tax["topics"].items()},
                                    "context": {}, "boost": []}


def people(rows, author, *keys):
    """Who speaks in a source; the name is left out when it is the author's, shown right before."""
    return "; ".join(", ".join(p[k] for k in keys if p.get(k) and p[k] != author) for p in rows or ())


def economy(d):
    """One library for economy-monetization-designer and liveops-manager."""
    topics = {t["id"]: t for t in load(d, "data", "topics.json")}
    terms, templates = jsonl(d, "data", "glossary.jsonl"), jsonl(d, "data", "templates.jsonl")
    sources = {s["id"]: clean({"title": s["title"], "author": s["by"], "year": s["source_date"],
                               "role": people(s["practitioners"], s["by"], "name", "role_at_source", "organization"),
                               "lang": s["lang"], "kind": s["format"], "basis": s["basis"], "url": s["url"],
                               "note": s["access_note"]}) for s in jsonl(d, "data", "sources.jsonl")}
    cards = [clean({"id": c["id"], "topic": list(dict.fromkeys([c["topic"], c["domain"], c["role"]])), "level": c["grade"], "tags": c["tags"],
                    "q": c["question"], "q_en": c["title_en"], "also": [c["title"], c["search_hint_ru"]],
                    "answer": c["principle"], "do": [c["actions"]], "example": c["example"], "risk": c["pitfall"],
                    "check": c["check"], "recheck": c["review_before_use"] or None,
                    "said": [[s["finding"], s["locator"], s["id"]] for s in c["sources"]]})
             for c in jsonl(d, "data", "knowledge.jsonl")]
    name = {t["id"]: t["title"] for t in templates}
    guides = [{"id": "eco-" + g["id"], "title": g["title"], "about": g["purpose"], "topic": "route", "steps": g["steps"],
               "words": f"{g['title_en']} {g['keywords']}",
               "more": [f"Шаблон результата: eco-{g['template_id'].lower()} {name[g['template_id']]}"]}
              for g in load(d, "data", "routes.json")]
    guides += [{"id": "eco-" + t["id"].lower(), "title": t["title"], "about": t["question"], "topic": "template",
                "steps": [], "more": [*t["prompts"], "Приёмка: " + t["acceptance"]]} for t in templates]
    guides += [{"id": "eco-" + t["id"].lower(), "title": f"{t['ru']} / {t['en']}", "about": t["definition"],
                "topic": "term", "steps": [[i, ""] for i in t["card_ids"]]} for t in terms]
    stop = vocab(d, "from tools import lexicon as s;print(json.dumps(sorted(s.STOP)))")
    with open(os.path.join(d, "research", "aliases.txt"), encoding="utf-8") as f:
        groups = [x.split() for x in f if x.strip() and not x.startswith("#")]
    names = [[x.strip() for x in [t["ru"], *t["en"].split(",")]] for t in terms]
    labels = {t["domain"]: t["domain_ru"] for t in topics.values()}
    labels.update({"liveops": "LiveOps", "both": "Economy and LiveOps"})
    for k, t in topics.items():
        labels[k] = f"{labels[k]} / {t['label']}" if k in labels and labels[k] != t["label"] else t["label"]
    return cards, sources, guides, {
        "groups": groups + [g for g in names if len(g) > 1], "stop": stop, "filler": [], "topics": labels,
        "context": {k: " ".join(t["keywords"]) for k, t in topics.items()},
        "boost": [[g, t["card_ids"]] for g, t in zip(names, terms)]}


def ux(d):
    tax = load(d, "dataset", "taxonomy.json")
    stop, filler = vocab(d, "import uxlib as s;print(json.dumps([sorted(s.STOP),sorted(s.PREAMBLE)]))")
    stop = [w for w in stop if w not in ("ux", "ui")]  # the base stops them, so "UX or UI" would search for nothing
    rows, sources = jsonl(d, "dataset", "cards.jsonl"), {}
    for c in rows:
        for s in c["sources"]:
            who = people(s.get("contributors"), s["author"], "name", "position", "organization")
            old = sources.setdefault(s["id"], clean({
                "title": s["title"], "author": s["author"] or s["publisher"], "year": s["date"], "role": who,
                "lang": s["language"], "kind": s["type"], "basis": s["evidence"], "publisher": s["publisher"],
                "url": s["url"]}))
            if who and who not in old.get("role", ""):
                old["role"] = "; ".join(x for x in (old.get("role"), who) if x)
    cards = []
    for c in rows:
        linked = [[x["id"], x["reason"]] for x in c["connections"]]
        rule = c.get("standard") or {}
        cards.append(clean({
            "id": c["id"], "topic": list(dict.fromkeys([c["area"], c["module"]])), "level": c["level"], "tags": c["tags"], "q": c["question"],
            "q_en": c["title_en"], "also": [c["title"], *c["aliases"]], "answer": c["decision"], "do": c["steps"],
            "example": c["example"], "risk": c["pitfall"], "check": c["check"],
            "rule": " ".join(rule[k] for k in ("name", "criterion", "level", "status", "url") if rule.get(k)),
            "see": linked + [[i, ""] for i in c["related_ids"] if i not in {x for x, _ in linked}],
            "said": [[s["note"], s["locator"], s["id"]] for s in c["sources"]]}))
    guides = [{"id": "ux-" + k, "title": g["title"], "about": g["goal"], "topic": "route",
               "steps": [[i, ""] for i in g["card_ids"]], "more": ["Результат: " + g["deliverable"]]}
              for k, g in load(d, "dataset", "routes.json").items()]
    guides += [{"id": "ux-" + v["id"], "title": v["title"], "about": v["prompt"], "topic": "screen",
                "steps": [[i, ""] for i in v["card_ids"]],
                "more": ["Было: " + v["baseline"], "Стало: " + v["proposal"], "Граница: " + v["limit"],
                         "Проверка: " + v["test"]]} for v in jsonl(d, "dataset", "visuals.jsonl")]
    topics, context = {}, {}
    for part in ("areas", "modules"):
        for k, t in tax[part].items():
            topics[k] = f"{topics[k]} / {t['title']}" if k in topics and topics[k] != t["title"] else t["title"]
            context[k] = " ".join([context.get(k, ""), *t.get("aliases", [])]).strip()
    return cards, sources, guides, {"groups": psv_groups(d, "content", "concepts.psv") + [["отличается", "отличие", "разница", "difference"]], "stop": stop, "filler": filler,
                                    "topics": topics, "context": context, "boost": []}


def tech(d):
    stop = vocab(d, "import takb as s;print(json.dumps(sorted(s.STOP)))")
    topics = {t["id"]: t for t in jsonl(d, "data", "topics.jsonl")}
    terms = jsonl(d, "data", "terms.jsonl")
    sources = {}
    for s in jsonl(d, "data", "sources.jsonl"):
        known = s["roles"] or ""
        artists = s.get("technical_artists", ())
        named = [f"{p['name']}, {p['role']}" + (" (only mentioned there)" if p["scope"] == "mention" else "")
                 for p in artists if p["scope"] == "mention" or p["role"].casefold() not in known.casefold()]
        notes = [p["note"] for p in artists if p["note"]]
        if s["access"] != "reachable":
            notes.append("the page did not open to an automatic check")
        sources[s["id"]] = clean({
            "title": s["title"], "author": s["people"] or s["publisher"], "role": "; ".join([known, *named]).strip("; "),
            "year": s["year"], "lang": s["lang"], "kind": s["kind"], "basis": s["basis"],
            "publisher": s["publisher"] if s["people"] else None, "url": s["url"],
            "alt": " ".join(x for x in (s.get("episode_url"), s.get("snapshot", {}).get("permalink")) if x),
            "note": " ".join(dict.fromkeys(notes))})
    rows = jsonl(d, "data", "cards.jsonl")
    cards = [clean({"id": c["id"], "topic": [c["topic"]], "level": c["level"], "tags": list(dict.fromkeys(c["tools"] + c["tags"])),
                    "q": c["question"], "answer": c["decision"], "do": c["steps"], "example": c["example"],
                    "risk": c["pitfall"], "check": c["check"], "see": [[i, ""] for i in c["related"]],
                    "said": [[c["finding"], c["locator"], c["source_ids"][0]]], "extra": c["source_ids"][1:]}) for c in rows]
    guides = [{"id": "ta-" + g["id"].removeprefix("route-"), "title": g["name"], "about": g["goal"], "topic": "route",
               "steps": [[i, ""] for i in g["card_ids"]], "more": ["Результат: " + g["result"]]}
              for g in jsonl(d, "data", "routes.jsonl")]
    guides += [{"id": "ta-" + g["id"], "title": g["title"], "about": g["situation"] + " " + g["prompt"], "topic": "case",
                "steps": [[e["card_id"], f"{e['finding']} ({e['locator']}, {e['url']})"] for e in g["evidence"]],
                "more": [*("Гипотеза: " + x for x in g["hypotheses"]), *("Опыт: " + x for x in g["experiments"]),
                         *("Приёмка: " + x for x in g["acceptance"]), "Ошибка: " + g["pitfall"],
                         "Дальше: " + g["follow_up"]]} for g in jsonl(d, "data", "cases.jsonl")]
    guides += [{"id": "ta-" + g["id"], "title": g["title"], "about": g["prompt"], "topic": "calculation",
                "steps": [[i, ""] for i in g["card_ids"]],
                "more": [f"Расчёт: {g['formula']} {g['unit']}", "Пояснение: " + g["explanation"], "Граница: " + g["model"]]}
               for g in jsonl(d, "data", "calculations.jsonl")]
    # the two pictures of a visual exercise stay out: its rule, check and model are text
    guides += [{"id": "ta-" + g["id"], "title": g["title"], "about": g["explanation"], "topic": "visual-check",
                "steps": [[i, ""] for i in g["card_ids"]], "more": ["Проверка: " + g["check"], "Модель: " + g["model"]]}
               for g in jsonl(d, "data", "labs.jsonl")]
    guides += [{"id": "ta-" + t["id"], "title": f"{t['ru']} / {t['en']}", "about": t["definition"], "topic": "term",
                "steps": [[i, ""] for i in t["card_ids"]], "words": " ".join(t["aliases"])} for t in terms]
    return cards, sources, guides, {
        "groups": [[t["ru"], t["en"], *t["aliases"]] for t in terms], "stop": stop, "filler": [],
        "topics": {k: f"{t['name']} / {t['group']}" for k, t in topics.items()},
        "context": {k: " ".join([*t["aliases"], t["goal"]]) for k, t in topics.items()}, "boost": []}


def env_first(d):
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
    if len(ids) != len(cards) or not {s for c in cards for s in [x[2] for x in c["said"]] + c.get("extra", [])} <= set(sources):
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


MAKERS = {"level": ("level-designer", level), "game": ("game-designer", game), "env": ("environment-artist", env),
          "ux": ("ux-ui-designer", ux), "narrative": ("narrative-designer", narrative),
          "economy": ("economy-monetization-designer", economy), "tech": ("technical-artist", tech)}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in MAKERS:
        p.add_argument("--" + name, nargs=2 if name == "env" else 1)
    a = p.parse_args()
    for name, (role, make) in MAKERS.items():
        if getattr(a, name):
            pack(role, make(*map(os.path.abspath, getattr(a, name))))
