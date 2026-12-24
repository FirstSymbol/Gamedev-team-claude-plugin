#!/usr/bin/env python3
"""Tests for the sketch screen of skills/shape-outline: texts, the saving rules, and the page in headless Chrome.
Run: python tests/test_outline_sketch.py   (exit 1 on failure)   or   python -m pytest tests/test_outline_sketch.py
The logic of strokes, keys and undo is tested in tests/test_outline_sketch.mjs (node), started from here."""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_shape_outline as base

SCRIPTS = Path(base.TOOL).parent
sys.path.insert(0, str(SCRIPTS))
import outline_sketch


def test_logic():
    node = shutil.which("node")
    if not node:
        print("skipped logic test: no node")
        return
    p = subprocess.run([node, "--test", os.path.join(base.ROOT, "tests", "test_outline_sketch.mjs")],
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert p.returncode == 0, p.stdout


def test_strings():
    en, ru = (json.loads((SCRIPTS / "page" / f"strings.{lang}.json").read_text(encoding="utf-8")) for lang in ("en", "ru"))
    assert set(ru) == set(en) | {"lang"}, set(ru) ^ set(en)


def stroke(n):
    return dict(id=f"s{n}", tool="ink", color="#000000", width=3, opacity=1, layer="l1", part=None,
                points=[100, 100, 200 + n, 300], press=[90, 200])


def sketch(count, first=0):
    return dict(version=1, object="box", unit="mm", layers=[], parts=[], views=dict(front=[stroke(i) for i in range(first, count)]))


def test_saving():
    with tempfile.TemporaryDirectory() as tmp:
        path = outline_sketch.path_of(Path(tmp), "/api/sketch/box")
        assert outline_sketch.path_of(Path(tmp), "/api/sketch/../box") is None
        history = Path(tmp) / "saved" / "history"

        def write(p, text):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")

        def save(doc):
            outline_sketch.save(path, outline_sketch.load(path), doc, write)

        save(sketch(20))
        assert outline_sketch.load(path)["views"] == sketch(20)["views"] and not history.exists()
        for n in range(21, 25):
            save(sketch(n))
        assert len(list(history.iterdir())) == 1, "copies are spaced"
        save(sketch(24, first=6))
        copies = sorted(history.iterdir())
        assert len(copies) == 2 and len(json.loads(copies[-1].read_text(encoding="utf-8"))["views"]["front"]) == 24
        assert outline_sketch.load(path)["rev"] == 6
        for i in range(30):
            write(history / f"box.sketch.{i}.json", "{}")
        save(sketch(24, first=20))
        assert len(list(history.iterdir())) == outline_sketch.KEEP
        good = sketch(2)
        assert outline_sketch.problem(dict(base=0, doc=good)) is None
        twice, odd = sketch(2), sketch(2)
        twice["views"]["left"] = [stroke(1)]
        odd["views"]["front"][0]["press"].append(5)
        for body in ([], dict(base="0", doc=good), dict(base=0, doc={}), dict(base=0, doc=twice), dict(base=0, doc=odd)):
            assert outline_sketch.problem(body), body


def saved(data):
    path = os.path.join(data, "saved", "sketch", "box.json")
    if not os.path.isfile(path):
        return dict(rev=0, views={})
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def front(data):
    return saved(data)["views"].get("front", [])


def http(url, method="GET", body=None, **headers):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    r = urllib.request.Request(url, method=method, data=body and json.dumps(body).encode(),
                               headers={"Content-Type": "application/json", **headers})
    try:
        with opener.open(r, timeout=10) as got:
            return got.status, json.load(got)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


async def drag(p, points, pen=None, button="left", buttons=1, modifiers=0):
    """Mouse, or a pen with the given pressures, along screen points."""
    async def send(kind, i, down):
        more = dict(pointerType="pen", force=pen[min(i, len(pen) - 1)]) if pen else {}
        await p["call"]("Input.dispatchMouseEvent", type=kind, x=points[i][0], y=points[i][1], button=button if down else "none",
                        buttons=buttons if down else 0, clickCount=1 if kind != "mouseMoved" else 0, modifiers=modifiers, **more)
    await send("mouseMoved", 0, False)
    await send("mousePressed", 0, True)
    for i in range(1, len(points)):
        await send("mouseMoved", i, True)
    await send("mouseReleased", len(points) - 1, True)


async def key(p, code, name="", number=0, modifiers=0, kinds=("rawKeyDown", "keyUp")):
    for kind in kinds:
        await p["call"]("Input.dispatchKeyEvent", type=kind, code=code, key=name, windowsVirtualKeyCode=number, modifiers=modifiers)


AREA = "(r => [r.x, r.y, r.width, r.height])(document.querySelector('.sk-live').getBoundingClientRect())"
ALT, CTRL, SHIFT = 1, 2, 8


async def line(p, y, x0=.3, x1=.7, **more):
    r = await p["js"](AREA)
    await drag(p, [(r[0] + r[2] * (x0 + (x1 - x0) * i / 12), r[1] + r[3] * y) for i in range(13)], **more)


async def ink(p, x, y):
    """Opacity 0..255 of the ink at a share of the canvas, read from a copy."""
    return await p["js"](f"""(() => {{ const c = document.querySelectorAll('.sk-area canvas')[1], o = new OffscreenCanvas(1, 1).getContext('2d');
        o.drawImage(c, Math.round(c.width * {x}), Math.round(c.height * {y}), 1, 1, 0, 0, 1, 1); return o.getImageData(0, 0, 1, 1).data[3]; }})()""")


async def drive(p):
    js, data = p["js"], p["data"]
    url = await js("location.origin") + "/api/sketch/box"

    async def shown():
        await asyncio.sleep(.35)
        await p["until"]("document.querySelector('.sk-status').dataset.kind === 'saved'")
        await asyncio.sleep(1)

    async def enter():
        await js("document.querySelector('#modes [data-mode=sketch]').click()")
        await shown()

    await enter()
    assert not front(data)
    # Mouse line with the pen brush, then a pen line with growing pressure.
    await js("document.querySelectorAll('.sk-tools button')[1].click()")
    await line(p, .3)
    assert await ink(p, .5, .3) > 200, "a finished line is not on the picture"
    await line(p, .5, pen=[.1, .2, .3, .4, .5, .6, .7, .8, .9, 1])
    await shown()
    a, b = front(data)
    assert a["tool"] == "ink" and len(set(a["press"])) == 1 and len(a["press"]) >= 12, a
    assert b["press"][0] < 60 and b["press"][-1] > 200 and b["press"] == sorted(b["press"]), b["press"]
    # The left edge of the box is 100 px from the left of a 600 px picture: places are picture pixels.
    r = await js(AREA)
    s = min(r[2] / 600, r[3] / 600) * .96
    assert abs(a["points"][0] / 100 - ((r[2] * .3 - (r[2] - 600 * s) / 2) / s)) < 1.5, a["points"][:2]

    # Eraser of parts: a cross through the first line; both lines stay as strokes.
    await key(p, "KeyE", "у", 69)
    mid = r[0] + r[2] * .5
    await drag(p, [(mid, r[1] + r[3] * f) for f in (.25, .28, .3, .32, .35)])
    assert await ink(p, .5, .3) < 20 and await ink(p, .4, .3) > 200, "the eraser did not rub out only its place"
    await key(p, "KeyZ", "я", 90, CTRL)
    assert await ink(p, .5, .3) > 200, "undo of the eraser"
    # Line eraser, undo, redo through the keys, in the Russian layout.
    await key(p, "KeyE", "у", 69)
    await line(p, .3, .45, .46)
    await shown()
    assert [q["id"] for q in front(data)] == [b["id"]] and await ink(p, .4, .3) == 0
    await key(p, "KeyZ", "я", 90, CTRL)
    await shown()
    assert [q["id"] for q in front(data)] == [a["id"], b["id"]] and await ink(p, .4, .3) > 200
    await key(p, "KeyZ", "Я", 90, CTRL | SHIFT)
    await key(p, "KeyZ", "я", 90, CTRL)

    # Zoom at the pointer, turn, mirror: the next line lands under the pen; Space moves.
    await key(p, "KeyB", "и", 66)
    await p["call"]("Input.dispatchMouseEvent", type="mouseWheel", x=mid, y=r[1] + r[3] * .5, deltaX=0, deltaY=-240)
    await key(p, "KeyH", "р", 72)
    await key(p, "KeyR", "к", 82, kinds=("rawKeyDown",))
    await drag(p, [(mid + 200, r[1] + r[3] * .5), (mid + 190, r[1] + r[3] * .5 + 60), (mid + 150, r[1] + r[3] * .5 + 120)])
    await key(p, "KeyR", "к", 82, kinds=("keyUp",))
    await key(p, "Space", " ", 32, kinds=("rawKeyDown",))
    await drag(p, [(mid, r[1] + 300), (mid + 40, r[1] + 330)])
    await key(p, "Space", " ", 32, kinds=("keyUp",))
    assert await js("document.querySelector('[aria-pressed=true][title*=\"(H)\"]') !== null")
    assert await js("parseInt(document.querySelector('[title*=\"Shift+R\"]').textContent) !== 0")
    await line(p, .4)
    await asyncio.sleep(.4)
    assert await ink(p, .5, .4) > 200, "a line on the turned picture is not under the pen"
    await shown()
    assert await ink(p, .5, .4) > 200 and len(front(data)) == 3

    # The other view; undo there goes back to the view of the last step.
    await key(p, "Digit2", "2", 50, ALT)
    await line(p, .5)
    await shown()
    assert len(saved(data)["views"]["left"]) == 1 and len(front(data)) == 3
    for _ in range(2):
        await key(p, "KeyZ", "я", 90, CTRL)
    await shown()
    assert len(saved(data)["views"]["left"]) == 0 and len(front(data)) == 2
    assert await js("document.querySelector('.sk-views [aria-pressed=true]').dataset.id") == "front"

    # Another window saved meanwhile: both drawings stay.
    status, theirs = http(url)
    theirs["views"]["front"].append(stroke(999))
    assert http(url, "PUT", dict(base=theirs["rev"], doc=theirs))[0] == 200
    assert http(url, "PUT", dict(base=0, doc=theirs))[0] == 409
    assert http(url, "PUT", dict(base=0, doc=theirs), Origin="http://evil.example")[0] == 403
    await line(p, .7)
    await shown()
    ids = [q["id"] for q in front(data)]
    assert len(ids) == 4 and {"s999", a["id"], b["id"]} <= set(ids), ids

    # Reload right after a line: it is not lost although nothing was sent yet.
    await line(p, .8)
    await asyncio.sleep(.2)
    await p["open"]()
    await enter()
    assert len(front(data)) == 5 and await ink(p, .5, .3) > 0, [q["id"] for q in front(data)]

    # A finger draws, but not after the pen was seen: then it moves the picture.
    async def finger(y):
        r = await js(AREA)
        for kind, x in (("touchStart", .3), ("touchMove", .4), ("touchMove", .6), ("touchEnd", None)):
            await p["call"]("Input.dispatchTouchEvent", type=kind, touchPoints=[] if x is None else [dict(x=r[0] + r[2] * x, y=r[1] + r[3] * y)])
        await shown()
    await finger(.2)
    assert len(front(data)) == 6
    await line(p, .9, .5, .6, pen=[.5])
    await asyncio.sleep(.6)
    await finger(.2)
    assert len(front(data)) == 7, "a finger drew after the pen was seen"

    # Keys on one sheet, panels, and the tracing page underneath untouched.
    await key(p, "F1", "F1", 112)
    assert await js("document.querySelector('.sk-help').open")
    await key(p, "F1", "F1", 112)
    await key(p, "Tab", "Tab", 9)
    assert await js("document.querySelector('.sk-tools').offsetParent === null")
    await key(p, "Tab", "Tab", 9)
    await js("[...document.querySelectorAll('.sk-top .segments')[0].children][0].click()")
    assert await js("document.body.dataset.mode === 'trace' && document.querySelector('#sketch').hidden")
    assert not base.edge(data) and len(front(data)) == 7
    assert "box" in base.tool("read", "--data", data)


def test_page():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        data, _ = base.make_box(tmp)
        base.run_page(tmp, data, drive)


if __name__ == "__main__":
    for case in (test_logic, test_strings, test_saving, test_page):
        case()
        print("ok", case.__name__)
