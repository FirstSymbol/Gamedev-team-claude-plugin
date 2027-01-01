"""lessons.py tests (pure python, no real ~/.claude). Run: python -m pytest tests/test_lessons.py"""
import contextlib
import datetime
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugins", "studio", "skills", "team-protocol", "scripts"))
import lessons as lc  # noqa: E402

OLD = ("# Lessons: {role}\n"
       "| ID | Date | Sev | Tags | Rule | Evidence | Hits |\n"
       "|---|---|---|---|---|---|---|\n")


def setup(tmp_path):
    """Project root + an isolated global store (never the real ~/.claude)."""
    proj = tmp_path / "proj"
    proj.mkdir()
    lc.GLOBAL_DIR = str(tmp_path / "global")
    return str(proj)


def run(*argv):
    out = io.StringIO()
    old = sys.argv
    sys.argv = ["lessons.py", *argv]
    try:
        with contextlib.redirect_stdout(out):
            code = lc.main()
    finally:
        sys.argv = old
    return code, out.getvalue()


def write_old(d, role, lines):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"{role}.md"), "w", encoding="utf-8") as f:
        f.write(OLD.format(role=role) + "".join(line + "\n" for line in lines))


def test_old_format_parses_and_upgrades_on_write(tmp_path):
    root = setup(tmp_path)
    d = os.path.join(root, ".team", "lessons")
    write_old(d, "qa-engineer", ["| L-001 | 2026-01-02 | S2 | ci | Do X when Y. | a.md:3 | 2 |",
                                 "| L-002 | 2026-01-02 | S3 | ui | Do Z when W. | - | x |"])
    rs = lc.rows(lc.read(os.path.join(d, "qa-engineer.md")))
    assert rs[0] == ["L-001", "2026-01-02", "S2", "ci", "Do X when Y.", "a.md:3", "2", "0"]
    assert lc.harm(rs[1]) == 0 and lc.hits(rs[1]) == 1                    # junk counters fall back
    code, out = run("list", root, "--role", "qa-engineer")
    assert code == 0 and "L-001 [S2|ci|x2] Do X when Y." in out and "harm" not in out
    assert run("bump", root, "--id", "L-001", "--role", "qa-engineer")[0] == 0
    text = lc.read(os.path.join(d, "qa-engineer.md"))
    assert "| Hits | Harm |" in text and "| L-001 | 2026-01-02 | S2 | ci | Do X when Y. | a.md:3 | 3 | 0 |" in text


def test_harm_vote_records_reason_and_shows_in_list_and_stats(tmp_path):
    root = setup(tmp_path)
    assert run("add", root, "--role", "qa-engineer", "--sev", "S2", "--tags", "ci",
               "--rule", "Always rerun the suite twice.", "--evidence", "t.md:1", "--id", "L-001")[0] == 0
    code, out = run("harm", root, "--id", "L-001", "--role", "qa-engineer", "--reason", "doubled CI | time")
    assert code == 0 and "harm 1 vs x1" in out and "prune candidate" in out
    r = lc.rows(lc.read(os.path.join(root, ".team", "lessons", "qa-engineer.md")))[0]
    assert r[6:] == ["1", "1"] and r[5].startswith("t.md:1; harm ") and r[5].endswith("doubled CI / time")
    assert "|harm 1]" in run("list", root, "--role", "qa-engineer")[1]
    assert "qa-engineer=1(1 harmful)" in run("stats", root)[1]
    assert run("harm", root, "--id", "L-001", "--role", "qa-engineer", "--reason", "  ")[0] == 1
    assert run("harm", root, "--id", "L-404", "--role", "qa-engineer", "--reason", "x")[0] == 1


def test_harm_finds_global_common_row(tmp_path):
    root = setup(tmp_path)
    run("add", root, "--role", "common", "--rule", "Shared rule.", "--global")
    code, out = run("harm", root, "--id", "G-001", "--role", "qa-engineer", "--reason", "wrong")
    assert code == 0 and "(common)" in out
    assert lc.rows(lc.read(os.path.join(lc.GLOBAL_DIR, "common.md")))[0][7] == "1"


def test_prune_candidates(tmp_path):
    root = setup(tmp_path)
    old = (datetime.date.today() - datetime.timedelta(days=200)).isoformat()
    new = datetime.date.today().isoformat()
    write_old(os.path.join(root, ".team", "lessons"), "dev", [
        f"| L-001 | {new} | S2 | a | Harmful rule. | - | 2 |",            # harm 2 >= hits 2 after votes
        f"| L-002 | {old} | S3 | a | Stale minor rule. | - | 1 |",        # stale
        f"| L-003 | {new} | S3 | a | Fresh minor rule. | - | 1 |",        # too young
        f"| L-004 | {old} | S3 | a | Recurring minor rule. | - | 3 |",    # recurred: keep
        f"| L-005 | {new} | S1 | a | Already global rule. | - | 1 |",     # dup of a global row
    ])
    write_old(lc.GLOBAL_DIR, "common", [f"| G-001 | {new} | S1 | a | Already global rule! | - | 1 |"])
    for _ in range(2):
        run("harm", root, "--id", "L-001", "--role", "dev", "--reason", "broke build")
    got = {(s, r[0]): why.split(":")[0] for s, _, r, why in lc.prune_candidates(root)}
    assert got == {("project", "L-001"): "harm", ("project", "L-002"): "stale", ("project", "L-005"): "dup"}
    assert lc.prune_candidates(root, stale_days=365) and ("project", "L-002") not in {
        (s, r[0]) for s, _, r, _ in lc.prune_candidates(root, stale_days=365)}
    code, out = run("prune", root, "--role", "dev")
    assert code == 0 and "Prune candidates: 3" in out and "L-004" not in out
    assert "prune candidates: 3" in run("stats", root)[1]


def test_export_import_round_trip_keeps_harm(tmp_path):
    root = setup(tmp_path)
    run("add", root, "--role", "dev", "--rule", "Rule one.", "--global")
    run("add", root, "--role", "dev", "--rule", "Rule two.", "--global")
    run("harm", root, "--id", "G-002", "--role", "dev", "--reason", "misled")
    backup = str(tmp_path / "backup")
    write_old(backup, "dev", ["| G-001 | 2026-01-01 | S2 | - | Rule one. | - | 4 |"])   # old-format backup
    assert run("export", backup)[0] == 0
    first = lc.read(os.path.join(backup, "dev.md"))
    rs = {r[4]: r for r in lc.rows(first)}
    assert rs["Rule one."][6:] == ["4", "0"] and rs["Rule two."][6:] == ["1", "1"]   # Hits/Harm = max
    lc.GLOBAL_DIR = str(tmp_path / "global2")                                       # new machine
    assert run("import", backup)[0] == 0
    assert lc.rows(lc.read(os.path.join(lc.GLOBAL_DIR, "dev.md"))) == lc.rows(first)
    assert run("export", backup, "--replace")[0] == 0
    assert lc.read(os.path.join(backup, "dev.md")) == first                         # idempotent


def test_move_sums_harm(tmp_path):
    root = setup(tmp_path)
    run("add", root, "--role", "a", "--rule", "Same rule.", "--id", "L-001")
    run("add", root, "--role", "b", "--rule", "Same rule.", "--id", "L-002")
    run("harm", root, "--id", "L-001", "--role", "a", "--reason", "x")
    run("harm", root, "--id", "L-002", "--role", "b", "--reason", "y")
    assert run("move", root, "--id", "L-001", "--role", "a", "--to", "b")[0] == 0
    r = lc.rows(lc.read(os.path.join(root, ".team", "lessons", "b.md")))[0]
    assert r[6:] == ["2", "2"]


def test_renamed_role_keeps_its_lessons(tmp_path):
    root = setup(tmp_path)
    new, old = next(iter(lc.RENAMED.items()))
    run("add", root, "--role", old, "--rule", "Old rule.", "--id", "L-001")
    assert "Old rule." in run("list", root, "--role", new)[1]
    assert sorted(os.listdir(os.path.join(root, ".team", "lessons"))) == [f"{new}.md"]


if __name__ == "__main__":
    import tempfile
    import pathlib
    fails = 0
    for k, f in sorted(globals().items()):
        if k.startswith("test_"):
            try:
                f(pathlib.Path(tempfile.mkdtemp()))
                print("ok  ", k)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FAIL", k, repr(e))
    sys.exit(1 if fails else 0)
