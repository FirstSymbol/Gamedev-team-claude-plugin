"""defect_doctor tests (pure python). Run: python -m pytest tests/test_defect_doctor.py  (or python tests/test_defect_doctor.py)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts")
FX = os.path.join(ROOT, "tests", "fixtures", "defect_doctor")
sys.path.insert(0, SCRIPTS)
import defect_doctor as dd  # noqa: E402
import taste_log  # noqa: E402


def fx(n):
    return dd.load_json(os.path.join(FX, n))


def by_rule(rep, rid):
    return [i for i in rep["items"] if i["rule"] == rid]


def test_rules_json_valid():
    r = dd.load_rules()
    ids = [x["id"] for x in r["rules"]]
    assert len(ids) == len(set(ids)) and len(ids) >= 20
    for x in r["rules"]:
        assert x["fix"]["en"].startswith("gen:") and x["name"]["ru"] and x["what"]["ru"]


def test_scan_v1_ranking_and_artifacts():
    rep = dd.diagnose(scan=fx("scan_v1.json"))
    assert rep["meta"]["n_suspect_artifacts"] == 1            # 108 mm foot ridge is not ranked
    ids = [i["rule"] for i in rep["items"]]
    assert "welded_patch_seam" in ids and "brow_extra_geometry" in ids and "conical_breast" in ids
    sev = [i["severity"] for i in rep["items"]]
    assert sev == sorted(sev, reverse=True) and [i["rank"] for i in rep["items"]] == list(range(1, len(sev) + 1))
    assert all(i["pin"] in {"1", "2", "3", "4", "5"} for i in rep["items"])      # pin = index+1 without v2 keys
    assert not any(i["pin"] == "5" for i in rep["items"])                        # flat dome: no defect


def test_v2_location_used():
    rep = dd.diagnose(scan=fx("scan_v2.json"))
    seam = by_rule(rep, "welded_patch_seam")
    assert [i["pin"] for i in seam] == ["7"]                  # landmark navel is not a groin seam
    assert "groin_centre" in seam[0]["where"] and "verts 101,102,103" in seam[0]["where"]


def test_groin_gap_is_not_a_welded_seam():
    rep = dd.diagnose(scan=fx("scan_v2_groin.json"))
    seam = by_rule(rep, "welded_patch_seam")
    assert [i["pin"] for i in seam] == ["18"]                 # 32 mm deep crotch gap (pin 17) is anatomy; the 3 mm line is a seam


def test_template_regions_as_list():
    t = {"regions": [{"region": "abdomen", "mean_mm": 8.0, "p95_mm": 15.0, "max_mm": 22.0}]}
    rep = dd.diagnose(template=t)
    assert any(i["pin"] == "tpl:abdomen" for i in rep["items"])


def test_taste_override_changes_ranking(tmp_path):
    base = dd.diagnose(scan=fx("scan_v1.json"))
    p = str(tmp_path / "t.jsonl")
    taste_log.add(verdict="ok brow", decision="accepted", asset="a", tags=["brow_ridge"], metrics={"depth_max_mm": 2.4}, path=p)
    taste_log.add(verdict="bad brow", decision="rejected", asset="a", tags=["brow_ridge"], metrics={"depth_max_mm": 2.6}, path=p)
    tuned = dd.diagnose(scan=fx("scan_v1.json"), taste_path=p)
    sb = by_rule(base, "brow_extra_geometry")[0]["severity"]
    st = by_rule(tuned, "brow_extra_geometry")[0]
    assert st["severity"] < sb                                  # owner tolerates up to 2.4 mm: onset moves 1.0 -> 2.5 mm, so the 2.5 mm brow ranks lower
    assert st["owner_rejected"] and st["owner_rejected"][0]["verdict"] == "bad brow"


def test_pose_uses_cfg_and_skips_ok_joint():
    rep = dd.diagnose(pose=fx("pose.json"))
    names = {(i["pin"], i["rule"]) for i in rep["items"]}
    assert ("joint:knee_L", "pose_interpenetration") in names and ("joint:knee_L", "pose_volume_loss") in names
    assert not any(p == "joint:elbow_R" for p, _ in names)


def test_qa_items():
    rep = dd.diagnose(qa=fx("qa.json"))
    ids = {i["rule"] for i in rep["items"]}
    assert {"qa_zfighting", "qa_back_to_back", "qa_text_negative_scale", "qa_text_geometry", "qa_text_budget"} <= ids
    assert rep["items"][0]["severity"] >= 0.75


def test_template_and_diff():
    rep = dd.diagnose(template=fx("template.json"), diff=fx("diff.json"))
    ids = [(i["rule"], i["region"]) for i in rep["items"]]
    assert ("template_deviation", "abdomen") in ids and ("diff_region_shift", "abdomen") in ids and ("diff_new_feature", "pelvis") in ids
    assert not any(r == "head" for _, r in ids)               # head deviation 0.5 mm is noise


def test_cli_writes_md_and_json(tmp_path):
    out, js = str(tmp_path / "r.md"), str(tmp_path / "r.json")
    assert dd.main(["diagnose", "--scan", os.path.join(FX, "scan_v1.json"), "--pose", os.path.join(FX, "pose.json"), "--top", "3", "--out", out, "--json", js]) == 0
    md = open(out, encoding="utf-8").read()
    assert "Как исправить" in md and "gen:" in md
    assert len(json.load(open(js, encoding="utf-8"))["items"]) == 3


if __name__ == "__main__":
    import tempfile
    import pathlib
    fails = 0
    for k, f in sorted(globals().items()):
        if k.startswith("test_"):
            try:
                f(pathlib.Path(tempfile.mkdtemp())) if f.__code__.co_argcount else f()
                print("ok  ", k)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FAIL", k, repr(e))
    sys.exit(1 if fails else 0)
