"""taste_log tests (pure python). Run: python -m pytest tests/test_taste_log.py"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts"))
import taste_log as tl  # noqa: E402


def test_add_list_idempotent(tmp_path):
    e, new = tl.add(str(tmp_path), "лишняя геометрия", "rejected", "suz", ["brow", "x"], {"depth_max_mm": 3}, date="2026-01-01")
    assert new and e["id"] == "T-001" and e["verdict"] == "лишняя геометрия"
    e2, new2 = tl.add(str(tmp_path), "лишняя геометрия", "rejected", "suz", ["brow"])
    assert not new2 and len(tl.load(str(tmp_path))) == 1
    raw = open(tl.log_path(str(tmp_path)), encoding="utf-8").read()
    assert "лишняя геометрия" in raw                                   # stored as real UTF-8, not \u escapes


def test_thresholds_midpoint_and_conflict(tmp_path):
    r = str(tmp_path)
    tl.add(r, "a", "accepted", "x", ["seam"], {"depth_max_mm": 0.5})
    tl.add(r, "b", "rejected", "x", ["seam"], {"depth_max_mm": 1.5})
    th = tl.thresholds_from(tl.load(r))
    assert th["seam"]["depth_max_mm"]["threshold"] == 1.0
    tl.add(r, "c", "accepted", "x", ["seam"], {"depth_max_mm": 2.0})   # accepted deeper than a rejected one
    th = tl.thresholds_from(tl.load(r))
    assert th["seam"]["depth_max_mm"]["conflict"] and th["seam"]["depth_max_mm"]["threshold"] is None


def test_only_rejected_and_no_metrics(tmp_path):
    r = str(tmp_path)
    tl.add(r, "no numbers", "rejected", "x", ["groove"])
    assert tl.thresholds_from(tl.load(r)) == {}
    tl.add(r, "bad", "rejected", "x", ["groove"], {"depth_max_mm": 2.0})
    assert tl.thresholds_from(tl.load(r))["groove"]["depth_max_mm"]["threshold"] == 1.8


def test_bad_decision_and_empty_verdict(tmp_path):
    for args in (("v", "maybe"), ("  ", "rejected")):
        try:
            tl.add(str(tmp_path), args[0], args[1], "x", [])
        except ValueError:
            continue
        raise AssertionError("expected ValueError")


def test_seed_handoff_verbatim(tmp_path):
    h = tmp_path / ".team"
    h.mkdir()
    (h / "HANDOFF.md").write_text('x OWNER (TG): "шов виден" -> genital patch y\nRound 2 DONE (owner TG: "лишняя геометрия")\n', encoding="utf-8")
    res = tl.seed_handoff(str(tmp_path))
    assert [e["verdict"] for e, _ in res] == ["шов виден", "лишняя геометрия"]
    assert all(not new or e["decision"] == "rejected" for e, new in res)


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
