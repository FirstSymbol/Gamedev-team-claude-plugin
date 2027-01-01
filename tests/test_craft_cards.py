"""craft_cards.py on the shipped libraries: data is whole, known questions find their card, CLI contract.
Run: python -m pytest -q tests/test_craft_cards.py"""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "plugins", "studio", "skills", "team-protocol", "scripts", "craft_cards.py")
sys.path.insert(0, os.path.dirname(SCRIPT))
import craft_cards as cc  # noqa: E402

LIBS = {n: cc.Library(n) for n in cc.LIBS}
# questions from the datasets' own test sets: any of the named cards must be in the top five
QUERIES = [
    ("level", "метрики прыжка", "fnc16 pac10"),
    ("level", "Как светом направить игрока к выходу без маркера?", "ixc01 vic10 gdc04"),
    ("level", "spawn camping", "tpc01 tpc02 tpc03 tpc04"),
    ("level", "wayfinding landmarks", "fnc19 gvc18"),
    ("game", "what does a game designer do", "WK011-04"),
    ("game", "player retention", "DA016-01"),
    ("game", "матчмейкинг", "MP004-01"),
    ("game", "три в ряд", "PU010-01"),
    ("env", "hard edges and UV seams", "craft-toolbag-8ea4087d74995fe0"),
    ("env", "почему на запечённой карте нормалей видны кресты", "craft-toolbag-6600b91a8b32d9e4"),
    ("env", "Why do I get dark seams around UV islands when I zoom out?", "craft-padding-2215d21bd45bed70"),
]


def cli(*args):
    return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, encoding="utf-8")


@pytest.mark.parametrize("name,cards,sources", [("level", 414, 200), ("game", 1084, 501), ("env", 703, 247)])
def test_library_is_whole(name, cards, sources):
    lib = LIBS[name]
    assert (len(lib.by_id), len(lib.sources)) == (cards, sources)
    for c in lib.cards:
        assert c["q"] and c["topic"] and c["check"] and c["said"]
        for claim, place, sid in c["said"]:
            assert claim and place and lib.sources[sid]["url"].startswith("http")
    assert all(i in lib.by_id for g in lib.guides for i, _ in g["steps"])


@pytest.mark.parametrize("name,query,ids", QUERIES)
def test_known_question_finds_its_card(name, query, ids):
    assert {c["id"] for _, c in LIBS[name].search(query)[:5]} & set(ids.split())


def test_common_words_never_lower_a_score():
    for lib in LIBS.values():
        lib.build()
        assert min(lib.rare.values()) > 0


def test_cli_find_filters_and_show():
    r = cli("find", "lighting", "--lib", "env", "--topic", "lighting", "--lang", "en", "--limit", "3")
    heads = [x for x in r.stdout.splitlines() if not x.startswith(" ")]
    assert r.returncode == 0 and len(heads) == 3 and all("[env: lighting" in h for h in heads)
    r = cli("show", "FNC16", "r06")
    assert r.returncode == 0 and "https://" in r.stdout and "R06 [" in r.stdout


def test_cli_errors():
    assert cli("find", "zzqqxx").returncode == 1
    assert cli("show", "nope").returncode == 1
    for bad in (("find",), ("find", "x", "--topic", "nope"), ("topics", "--lib", "nope")):
        r = cli(*bad)
        assert r.returncode == 2 and r.stderr.startswith("ERROR") and "Traceback" not in r.stderr


def test_guides_by_word_in_both_languages():
    en, ru = cli("guides", "playtest"), cli("guides", "плейтест")
    assert en.returncode == 0 and en.stdout == ru.stdout
