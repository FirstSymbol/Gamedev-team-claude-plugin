#!/usr/bin/env python3
"""Tests for reading brush lines: `outline.py read` / `--png`, `add --line` / `--no-scale`, the sketch validation.
Run: python tests/test_outline_read_lines.py   or   python -m pytest tests/test_outline_read_lines.py"""
import json
import os
import sys
import tempfile

from test_shape_outline import TOOL, png, tool

sys.path.insert(0, os.path.dirname(TOOL))
import outline_sketch  # noqa: E402


def stroke(sid, line, points, **more):
    return dict(id=sid, tool="line", line=line, color="#2ecc71", width=3, opacity=1, layer="l1", part=None,
                points=[n * 100 for p in points for n in p], **more)


def make(tmp):
    """front: 1000 px/m, axis at x 300, ground at y 600. left: no true scale, 500x400."""
    front, left, data = (os.path.join(tmp, n) for n in ("f.png", "l.png", "data"))
    png(front, 600, 600, (100, 100, 500, 600))
    png(left, 500, 400, (100, 100, 400, 400))
    tool("add", "--data", data, "--id", "box", "--view", "front=" + front, "--view", "left=" + left,
         "--scale", "front=1000", "--no-scale", "left",
         "--line", "rim;name=Край как надо;color=#2ecc71", "--line", "seam;color=#ff0000",
         "--line", "gap;kind=measure;count=many", "--line", "patch;kind=area")
    return data, front


def sketch_doc():
    dense = [(90, y) for y in range(500, 299, -10)] + [(x, 300) for x in range(100, 191, 10)]    # corner at index 20
    square = [(200, 200), (300, 200), (300, 300), (200, 300)]
    views = dict(front=[
        stroke("a", "rim", dense, raw=[9000, 50000, 9000, 30000], smooth=4, corners=[20], live=True),
        stroke("b", "rim", [(400, 500), (400, 400)]),
        stroke("c", "brush-1", square, closed=True, corners=[0, 1, 2, 3]),
        stroke("g", "gap", [(400, 300), (300, 400)], kind="measure"),
        stroke("h", "patch", square, kind="area", closed=True, corners=[0, 1, 2, 3]),
        dict(id="d", tool="pencil", color="#e5312b", points=[100, 100], press=[50]),
        dict(id="e", tool="erase", color="#000000", points=[100, 100], press=[50])],
        left=[stroke("f", "rim", [(50, 100), (250, 100)]),
              stroke("i", "gap", [(0, 100), (250, 100)], kind="measure")])
    return dict(version=1, rev=2, updated="2026-01-02T10:00:00+0000", object="box", unit="mm", layers=[], parts=[],
                lines=[dict(id="brush-1", name="Дыра", color="#2ecc71", kind="line", count="one"),
                       dict(id="seam", name="Шов новый", color="#000000", kind="measure", count="many")], views=views)


def put(data, *parts, doc):
    path = os.path.join(data, "saved", *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f)


def has(out, *wants):
    for want in wants:
        assert want in out, f"missing {want!r} in\n{out}"


def test_add():
    with tempfile.TemporaryDirectory() as tmp:
        data, front = make(tmp)
        with open(os.path.join(data, "objects.json"), encoding="utf-8") as f:
            obj = json.load(f)["objects"][0]
        assert [(z["id"], z["tool"], z.get("kind"), z.get("count")) for z in obj["zones"]] == \
            [("rim", "line", None, None), ("seam", "line", None, None), ("gap", "section", "measure", "many"),
             ("patch", "area", "area", None)], obj["zones"]
        assert (obj["zones"][0]["name"], obj["zones"][1]["colour"]) == ("Край как надо", "#ff0000")
        assert [v.get("scale") for v in obj["views"]] == [None, "none"]
        base = ("add", "--data", data, "--id", "other", "--view", "front=" + front)
        for bad in ("../x", "own1", "a;name=<b>", "a;color=red", "a;color=#12345g", "a;tool=area", "a;kind=blob",
                    "a;count=2"):
            tool(*base, "--no-scale", "front", "--line", bad, ok=False)
        tool(*base, "--no-scale", "front", "--scale", "front=1000", ok=False)
        tool(*base, "--no-scale", "left", "--scale", "front=1000", ok=False)


def test_read():
    with tempfile.TemporaryDirectory() as tmp:
        data, _ = make(tmp)
        put(data, "sketch", "box.json", doc=sketch_doc())
        out = tool("read", "--data", data)
        print(out)
        has(out, "[rim] Край как надо (line) kind line, count one", "brush: rev 2",
            # 30 stored points become 3: the straight runs collapse, the corner stays
            "front brush 1/2: open, 3 pts, length 300 mm, h 100..300, mm -210..-110",
            "points  -210,100 -210,300* -110,300",
            "front brush 2/2: open, 2 pts, length 100 mm, h 100..200, mm 100..100",
            "[brush-1] Дыра (brush line) kind line, count one",
            "closed, 4 pts, length 400 mm, h 300..400, mm -100..0, size 100 x 100 mm (width x height), "
            "surface 10000 mm2",
            "points  -100,400* 0,400* 0,300* -100,300*",
            "left brush 1/1: open, 2 pts, length 200 px (50 % of the picture height), "
            "x 50..250 px (10..50 %), y 100..100 px (25..25 %)",
            "px      50,100 250,100", "percent 10,25 50,25",
            "kind measure, count many", "measure, length 141.4 mm, angle 45 deg", "points  0,200 100,300",
            "measure, length 250 px (50 % of the picture width), angle 0 deg",
            "kind area, count one",
            "area, 4 pts, size 100 x 100 mm (width x height), surface 10000 mm2, centre -50,350",
            "free brush notes", "front: 1 x #e5312b", "not traced: seam", "ready: NO")
        has(tool("read", "--data", data, "--full"), "front brush 1/2: open, 30 pts", "-210,110", "-210,300*")

        # The same line by points too: brush first, and which file is newer.
        traced = dict(rev=1, updated="2026-01-01T10:00:00+0000", ready=True, zones=dict(rim=dict(front=[dict(points=[
            dict(x=90, y=500, mm=-210, h=100), dict(x=90, y=200, mm=-210, h=400)])])))
        put(data, "box.json", doc=traced)
        out = tool("read", "--data", data)
        has(out, "ready: yes", "the brush file was saved later", "front: 2 pts")
        assert out.index("front brush 1/2") < out.index("front: 2 pts")
        put(data, "box.json", doc=dict(traced, updated="2026-01-03T10:00:00+0000"))
        has(tool("read", "--data", data), "the points file was saved later")


def test_png():
    with tempfile.TemporaryDirectory() as tmp:
        data, _ = make(tmp)
        put(data, "sketch", "box.json", doc=sketch_doc())
        out_dir = os.path.join(tmp, "out")
        try:
            from PIL import Image
        except ImportError:
            print("skip: no Pillow")
            has(tool("read", "--data", data, "--png", out_dir, ok=False), "Pillow")
            return
        has(tool("read", "--data", data, "--png", out_dir), "box_front.png", "box_left.png")
        with Image.open(os.path.join(out_dir, "box_front.png")) as image:
            assert image.width == 600 and image.height > 600
            assert image.getpixel((90, 400)) == (46, 204, 113), image.getpixel((90, 400))
        tool("read", "--data", data, "--png", os.path.join(data, "saved", "x"), ok=False)


def test_validation():
    def problem(change):
        doc = sketch_doc()
        change(doc)
        return outline_sketch.problem(dict(base=0, doc=doc))

    assert problem(lambda d: None) is None
    assert problem(lambda d: d.pop("lines")) is None                       # an old file
    assert problem(lambda d: d["lines"].append(dict(id="rim", kind="area"))) is None      # a partial override
    line = dict(id="brush-2", name="Seam", color="#000000")
    for key, value in (("id", "../x"), ("id", "brush-1"), ("id", "brush-<i>"), ("name", "<img>"),
                       ("name", "a\nb"), ("name", ""), ("name", "x" * 61), ("color", "red"),
                       ("color", "#fff;x:url(a)"), ("kind", "blob"), ("count", 2)):
        assert problem(lambda d: d["lines"].append(dict(line, **{key: value}))) == "bad lines", (key, value)
    assert problem(lambda d: d.update(lines={})) == "bad lines"
    for key, value in (("line", "../x"), ("line", None), ("color", "url(a)"), ("points", [1, 2, 3]), ("points", []),
                       ("points", [1.5, 2]), ("raw", [1]), ("raw", "x"), ("smooth", 11), ("smooth", "4"),
                       ("corners", [30]), ("corners", [-1]), ("corners", 3), ("closed", 1), ("press", [1] * 30),
                       ("kind", "blob"), ("kind", "measure"), ("live", "yes"), ("tool", "pencil")):
        assert problem(lambda d: d["views"]["front"][0].update({key: value})) == "bad stroke", (key, value)


if __name__ == "__main__":
    failed = 0
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            try:
                test()
                print("ok  ", name)
            except Exception as e:  # noqa: BLE001
                failed += 1
                print("FAIL", name, e)
    sys.exit(1 if failed else 0)
