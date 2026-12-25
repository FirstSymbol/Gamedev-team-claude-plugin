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
import urllib.parse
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
    """Opacity 0..255 of the ink at a share of the canvas, read from a copy, after the page has painted."""
    await p["call"]("Runtime.evaluate", awaitPromise=True,
                    expression="new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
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
    await js("document.querySelector('.sk-tools [data-tool=ink]').click()")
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
    await key(p, "KeyN","и", 66)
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
    cam = "(c => [c.s, c.x, c.y, c.rot, c.flip].map(v => +v.toFixed(2)).join())(Sketch.screen.debug().engine.cam)"
    place = await js(cam)
    await p["open"]()
    await shown()                                       # the page itself comes back to the sketch screen
    assert await js("document.body.dataset.mode") == "sketch" and await js(cam) == place, (await js(cam), place)
    await js("(e => { e.move({ rot: 0, flip: 1 }); e.fit(); })(Sketch.screen.debug().engine)")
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
    await js("document.querySelector('#modes [data-mode=trace]').click()")
    assert await js("document.body.dataset.mode === 'trace' && document.querySelector('#sketch').hidden")
    assert not base.edge(data) and len(front(data)) == 7
    assert "box" in base.tool("read", "--data", data)


def test_page():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        data, _ = base.make_box(tmp)
        base.run_page(tmp, data, drive)


PIXELS = """(() => { const out = {}, e = Sketch.screen.debug().engine;
  for (const [name, s] of [['sharp', e.sharp], ['whole', e.wholes.get(e.key)]]) {
    const c = new OffscreenCanvas(s.w, s.h).getContext('2d');
    c.drawImage([...s.layers.values()][0].canvas, 0, 0);
    out[name] = c.getImageData(0, 0, s.w, s.h).data; }
  return out; })()"""


async def same_as_new(p):
    """After quick undo and eraser repairs the ink must look as if all strokes were drawn anew."""
    js, until = p["js"], p["until"]
    ready = ("(e => e.list().length && e.current() && !e.sharp.fix && e.wholes.get(e.key)?.done && !e.wholes.get(e.key).fix)"
             "(Sketch.screen.debug().engine)")
    count = "Sketch.screen.debug().engine.list().length"

    async def compare(what):
        await until(ready)
        await js(f"window.quick = {PIXELS}; Sketch.screen.debug().engine.reset()")
        await until(ready)
        far = await js(f"""(() => {{ const anew = {PIXELS}, out = [];
          for (const k of ['sharp', 'whole']) {{ let n = 0, ink = 0; const a = window.quick[k], b = anew[k];
            for (let i = 3; i < a.length; i += 4) {{ if (b[i]) ink++; if (Math.abs(a[i] - b[i]) > 24) n++; }} out.push(n, ink); }}
          return out; }})()""")
        assert far[1] > 5000 and far[3] > 5000, (what, "no ink", far)
        # Chrome's own first redraw differs in 0.2 % of the pixels (line edges); a line erased twice would be about 5 %.
        assert far[0] < far[1] * .01 and far[2] < far[3] * .01, (what, "differs [sharp, ink, whole, ink]", far)

    await js("document.querySelector('#modes [data-mode=sketch]').click()")
    await until(ready)
    assert await js(count) == 400
    await line(p, .4)
    await compare("new line")
    await key(p, "KeyE", "e", 69)
    for _ in range(5):                                  # 50 %: erasing twice in one place would show
        await key(p, "BracketLeft", "{", 219, SHIFT)
    shown = """(() => { const c = document.querySelector('.sk-area canvas:nth-of-type(2)'), k = devicePixelRatio;
      return [...c.getContext('2d').getImageData(c.width * .35 | 0, c.height * .5 | 0, c.width * .25 | 0, 1).data].filter((v, i) => i % 4 === 3); })()"""
    r, before = await js(AREA), await js(shown)
    send = lambda kind, x, down: p["call"]("Input.dispatchMouseEvent", type=kind, x=r[0] + r[2] * x, y=r[1] + r[3] * .5,
                                           button="left" if down else "none", buttons=down, clickCount=1)
    await send("mouseMoved", .3, 0)
    await send("mousePressed", .3, 1)
    for i in range(1, 13):
        await send("mouseMoved", .3 + .4 * i / 12, 1)
    await asyncio.sleep(.3)
    live = await js(shown)
    await send("mouseReleased", .7, 1)
    await asyncio.sleep(.3)
    after = await js(shown)
    assert sum(before) > 5000 and .4 < sum(live) / sum(before) < .6, (sum(before), sum(live))
    assert max(abs(a - b) for a, b in zip(live, after)) < 24, "the ink jumps when the eraser is lifted"
    assert await js("(e => e.list().at(-1).tool +e.list().at(-1).opacity)(Sketch.screen.debug().engine)") == "erase0.5"
    await compare("eraser")
    await key(p, "KeyZ", "z", 90, CTRL)
    assert await js(count) == 401
    await compare("undo of eraser")
    await key(p, "KeyZ", "z", 90, CTRL)
    await compare("undo of line")
    await key(p, "KeyE", "e", 69)
    await line(p, .5)
    left = await js(count)
    assert left < 380, left
    await compare("line eraser")
    await key(p, "KeyZ", "z", 90, CTRL)
    await key(p, "KeyN","b", 66)
    await line(p, .6)                                   # while the ink is still being mended
    await until(f"{count} === 401")
    await compare("undo of line eraser")


def test_same_as_new():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        data, _ = base.make_box(tmp)
        w = h = 600 * 100                               # the front picture, in hundredths of a pixel
        tools = (("pencil", 6), ("ink", 6), ("marker", 20), ("shade", 30), ("erase", 10))
        views = {"front": [dict(stroke(i), tool=tools[i % 5][0], width=tools[i % 5][1],
                                points=[int(w * (.1 + .8 * (i * 37 % 100) / 100)), int(h * (.1 + .8 * (i * 61 % 100) / 100)),
                                        int(w * (.1 + .8 * (i * 53 % 100) / 100)), int(h * (.1 + .8 * (i * 29 % 100) / 100))],
                                press=[200, 120]) for i in range(400)]}
        path = os.path.join(data, "saved", "sketch", "box.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(dict(sketch(1), rev=1, layers=[dict(id="l1", name="", show=True, lock=False, opacity=1)], views=views), f)
        base.run_page(tmp, data, same_as_new)


def start_server(data):
    """On the port of base.run_page: the address an open tab keeps asking."""
    p = subprocess.Popen([sys.executable, base.TOOL, "serve", "--data", data, "--port", "8961"],
                         stdout=subprocess.PIPE, text=True)
    url = p.stdout.readline().split()[1]
    assert url == "http://127.0.0.1:8961/", url
    return p, url


def stop(server):
    server.terminate()
    server.wait(60)


def files(data):
    root = Path(data) / "saved"
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_refusal():
    """A tab of folder A against the program of folder B: another object, a higher rev, an equal rev."""
    with tempfile.TemporaryDirectory() as tmp:
        a, b = os.path.join(tmp, "a"), os.path.join(tmp, "b")
        for d in (a, b):
            os.makedirs(d)
            base.make_box(d)
        a, b = (str(Path(d, "data").resolve()) for d in (a, b))
        of_a, of_b = ({"X-Data-Folder": urllib.parse.quote(d, safe="")} for d in (a, b))
        server, url = start_server(b)
        try:
            for rev in range(3):
                assert http(url + "api/sketch/box", "PUT", dict(base=rev, doc=sketch(rev + 1)), **of_b)[0] == 200
            assert http(url + "api/state/box", "PUT", dict(base=0, doc=dict(zones={})), **of_b)[0] == 200
            before = files(b)
            for name, rev in (("only-in-a", 0), ("box", 1), ("box", 3)):
                got = http(url + "api/sketch/" + name, "PUT", dict(base=rev, doc=sketch(9)), **of_a)
                assert got[0] == 412, (name, rev, got)
                assert http(url + "api/sketch/" + name, **of_a)[0] == 412
            for name, rev in (("only-in-a", 0), ("box", 0), ("box", 1)):
                got = http(url + "api/state/" + name, "PUT", dict(base=rev, doc=dict(zones={})), **of_a)
                assert got[0] == 412, (name, rev, got)
                assert http(url + "api/state/" + name, **of_a)[0] == 412
            assert files(b) == before
            assert http(url + "api/sketch/box", **of_b)[1]["rev"] == 3
        finally:
            stop(server)


async def tap(p, selector):
    x, y = await p["js"](f"(r => [r.x + r.width / 2, r.y + r.height / 2])(document.querySelector('{selector}').getBoundingClientRect())")
    await p["click"](x, y)


async def swapped_folders(p, other, shots):
    js, until, a = p["js"], p["until"], p["data"]
    status = "document.querySelector('.sk-status').dataset.kind"
    plain = "document.querySelector('#status').dataset.kind"
    servers = []

    async def serve(data):
        if servers:
            stop(servers.pop())
        else:
            stop(p["server"])
        if data:
            servers.append(start_server(data)[0])

    async def shot(name):
        if shots:
            import base64
            got = await p["call"]("Page.captureScreenshot", format="png")
            Path(shots, name + ".png").write_bytes(base64.b64decode(got["data"]))

    try:
        await tap(p, "#modes [data-mode=sketch]")
        await until(f"{status} === 'saved'")
        area = await js(AREA)
        await line(p, .3)
        await until(f"{status} === 'saved'")
        for _ in range(100):
            if front(a):
                break
            await asyncio.sleep(.1)
        assert len(front(a)) == 1

        await serve(None)
        await line(p, .4)
        await until(f"{status} === 'local'")
        assert await js(AREA) == area, "the status text moved the canvas"
        await shot("no-program")

        await serve(other)                              # B: the same object id, the same rev
        before = files(other)
        await until(f"{status} === 'other'")
        await line(p, .5)
        await asyncio.sleep(6)                          # one retry
        assert files(other) == before, "folder A's strokes reached folder B"
        assert await js(AREA) == area
        text, cut = await js("(e => [e.textContent, e.scrollWidth > e.clientWidth])(document.querySelector('.sk-status'))")
        assert "другая папка" in text.lower() and not cut, (text, cut)
        assert await js("(e => e.scrollWidth <= e.clientWidth)(document.querySelector('.sk-top'))")
        await shot("other-folder")

        await serve(a)
        await until(f"{status} === 'saved'")            # by itself
        assert len(front(a)) == 3 and files(other) == before

        # Sizes: 0.2 .4 .6 .8 1 2 and back.
        size = "document.querySelector('.sk-options output').textContent"
        for _ in range(12):
            await key(p, "BracketLeft", "[", 219)
        seen = [await js(size)]
        for _ in range(6):
            await key(p, "BracketRight", "]", 221)
            seen.append(await js(size))
        for _ in range(6):
            await key(p, "BracketLeft", "[", 219)
            seen.append(await js(size))
        assert seen == "0,2 0,4 0,6 0,8 1 2 3 2 1 0,8 0,6 0,4 0,2".split(), seen

        # "Всё обвёл" with a sketch only, the sketch screen not shown since the reload.
        x, y = await js("""(() => { const name = document.querySelector('#modes [data-mode=levels]').textContent,
            r = [...document.querySelectorAll('.sk-top .segments button')].find(b => b.textContent === name).getBoundingClientRect();
            return [r.x + r.width / 2, r.y + r.height / 2]; })()""")
        await p["click"](x, y)
        await p["open"]()
        assert await js("!!document.querySelector('#sketch').hidden")
        await tap(p, "#ready")
        await until("document.querySelector('#ready').getAttribute('aria-pressed') === 'true'")
        await asyncio.sleep(1)
        assert base.saved_doc(a)["ready"]

        # The tracing screen: the same refusal, and A's draft in the browser is not B's.
        def edge(data):
            return base.edge(data)
        await serve(other)
        before = files(other)
        await js("document.querySelector('#modes [data-mode=trace]').click()")     # the former screen, hidden now
        await asyncio.sleep(.3)
        area =await js("(r => [r.x, r.y, r.width, r.height])(document.querySelector('canvas').getBoundingClientRect())")
        for fy in (.3, .6):
            await p["click"](area[0] + area[2] * .4, area[1] + area[3] * fy)
        await p["press"]("Enter", 13)
        await until(f"{plain} === 'unsaved'")
        await asyncio.sleep(2.5)                        # one retry
        assert files(other) == before
        assert "другая папка" in await js("document.querySelector('#status').textContent")
        await shot("other-folder-tracing")
        await js("Object.defineProperty(BeforeUnloadEvent.prototype, 'returnValue', { set() {} }); Event.prototype.preventDefault = () => {}")
        await p["open"]()                               # the tab is now B's own
        await asyncio.sleep(1)
        assert files(other) == before, "A's draft was saved into B"
        await serve(a)
        await p["open"]()
        await asyncio.sleep(1)
        assert edge(a), "A's draft did not come back"
    finally:
        for s in servers:
            stop(s)


def test_other_folder():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        data, _ = base.make_box(tmp)
        os.makedirs(os.path.join(tmp, "b"))
        other = base.make_box(os.path.join(tmp, "b"))[0]
        path = Path(other, "saved", "sketch", "box.json")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(sketch(1), rev=1)), encoding="utf-8")
        base.run_page(tmp, data, lambda p: swapped_folders(p, other, os.environ.get("SKETCH_SHOTS")),
                      size="1366,768", lang="ru-RU")


if __name__ == "__main__":
    for case in (test_logic, test_strings, test_saving, test_refusal, test_page, test_same_as_new, test_other_folder):
        case()
        print("ok", case.__name__)
