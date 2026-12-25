#!/usr/bin/env python3
"""Tests for skills/shape-outline: `outline.py add` and `read`, and the page in headless Chrome.
Run: python tests/test_shape_outline.py   (exit 1 on failure)   or   python -m pytest tests/test_shape_outline.py
The browser case needs Chrome (CHROME=path) and the `websockets` package, and is skipped without them."""
import asyncio
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "plugins", "studio", "skills", "shape-outline", "scripts", "outline.py")
CHROME = os.environ.get("CHROME") or shutil.which("chrome") or shutil.which("chromium") or \
    r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def png(path, width, height, box):
    """White picture with a dark box (x0, y0, x1, y1)."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    x0, y0, x1, y1 = box
    rows = b"".join(b"\0" + bytes(90 if x0 <= x < x1 and y0 <= y < y1 else 255 for x in range(width))
                    for y in range(height))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)) +
                chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def tool(*args, ok=True):
    p = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert (p.returncode == 0) == ok, f"{args}: {p.returncode}\n{p.stdout}{p.stderr}"
    return p.stdout + p.stderr


def make_box(tmp):
    """A 400x300x500 mm box: front picture at 1000 px/m from --scale, left picture at 1000 px/m from --ruler."""
    front, left, data = (os.path.join(tmp, n) for n in ("f.png", "l.png", "data"))
    png(front, 600, 600, (100, 100, 500, 600))
    png(left, 500, 600, (100, 100, 400, 600))
    tool("add", "--data", data, "--id", "box", "--view", "front=" + front, "--view", "left=" + left,
         "--scale", "front=1000", "--ruler", "left=100,100,400,100,300", "--size", "400,300,500")
    return data, front


def test_add_read():
    with tempfile.TemporaryDirectory() as tmp:
        data, front = make_box(tmp)
        index = os.path.join(data, "objects.json")
        with open(index, encoding="utf-8") as f:
            doc = json.load(f)
        obj = doc["objects"][0]
        v = {w["id"]: w for w in obj["views"]}
        assert (v["front"]["axisX"], v["front"]["groundY"], v["left"]["pxPerMetre"]) == (300, 600, 1000)
        assert obj["form"]["box"] and obj["form"]["levels"][2] == dict(h=250, L=-200, R=200, F=-150, B=150, d=[1.41] * 4)
        assert "already there" in tool("add", "--data", data, "--id", "box", "--view", "front=" + front,
                                       "--scale", "front=1000", ok=False)
        assert not os.path.exists(os.path.join(data, "saved"))

        # Our model: the dark box, mm -200..200, h 0..500. A line 10 mm outside its left side, then 20 mm inside.
        v["front"]["model"] = [dict(part="outline", points=[[100, 100], [500, 100], [500, 600], [100, 600], [100, 100]])]
        with open(index, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        os.mkdir(os.path.join(data, "saved"))
        saved = dict(rev=3, updated="now", ready=False, own=[dict(id="own-1", name="Seam")], notes=dict(edge="a\nnote"),
                     zones={"edge": {"front": [dict(side="his_right", curve=[[-210, 100], [-210, 400]], points=[
                         dict(x=90, y=500, mm=-210, h=100, kind="corner"), dict(x=90, y=200, mm=-210, h=400)])]},
                         "own-1": {"front": [dict(points=[dict(x=120, y=300, mm=-180, h=300),
                                                          dict(x=120, y=200, mm=-180, h=400)])]}},
                     levels=dict(hand={"250": dict(L=-222)}, result=dict(
                         levels=[{"h": 250, "L": -222, "from": {"L": "hand"}}], tubes=[])))
        with open(os.path.join(data, "saved", "box.json"), "w", encoding="utf-8") as f:
            json.dump(saved, f)
        out = tool("read", "--data", data)
        for want in ("ready: NO", "note: a note", "front his_right: 2 pts, length 300, h 100..400, mm -210..-210",
                     "diff mean +10, min +10", "-210,100*(+10) -210,400(+10)", "[own-1] Seam (own line)",
                     "diff mean -20", "level h 250: L -222", "not traced: front_edge, back_edge, width"):
            assert want in out, f"missing {want!r} in:\n{out}"


def box_lines(left=100, right=500):
    """Draft of the box: both side edges of the front view and one named line."""
    edge = [dict(points=[[x, 150], [x, 350], [x, 550]]) for x in (left, right)]
    return dict(zones={"edge": {"front": edge}, "ours-seam": {"front": [dict(points=[[150, 400], [450, 400]])]}},
                own=[dict(id="ours-seam", name="Seam")])


def lay(data, lines):
    path = os.path.join(data, "..", "lines.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(lines, f)
    return tool("draft", "--data", data, "--object", "box", "--lines", path)


def test_draft():
    with tempfile.TemporaryDirectory() as tmp:
        data, _ = make_box(tmp)
        path = os.path.join(data, "draft", "box.json")
        assert "rev 1, 3 lines" in lay(data, box_lines())
        assert "unchanged (rev 1" in lay(data, box_lines())
        assert "rev 2" in lay(data, box_lines(left=110))
        with open(path, encoding="utf-8") as f:
            draft = json.load(f)
        first = draft["zones"]["edge"]["front"][0]
        assert (first["id"], first["side"], first["points"][0]["mm"], first["points"][0]["h"]) == \
            ("his_right", "his_right", -190, 450)
        assert draft["zones"]["edge"]["front"][1]["id"] == "his_left" and draft["own"][0]["name"] == "Seam"
        assert not os.path.exists(os.path.join(data, "saved"))
        out = tool("read", "--data", data)
        assert out.count("untouched draft") == 3 and "ready: NO" in out and "[ours-seam] Seam" in out, out
        bad = box_lines()
        bad["zones"]["edge"]["front"][0]["points"][0] = [9000, 0]
        for lines, want in ((bad, "outside the picture"), (dict(zones=dict(nope={})), 'no zone "nope"')):
            with open(os.path.join(tmp, "bad.json"), "w", encoding="utf-8") as f:
                json.dump(lines, f)
            assert want in tool("draft", "--data", data, "--object", "box", "--lines",
                                os.path.join(tmp, "bad.json"), ok=False)


def test_page_draft():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        data, _ = make_box(tmp)
        lay(data, box_lines())
        run_page(tmp, data, drive_draft)


def test_page():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        data, _ = make_box(tmp)
        run_page(tmp, data, drive)


def run_page(tmp, data, scenario, size="1440,900", lang="en-US"):
    try:
        import websockets
    except ImportError:
        websockets = None
    if not websockets or not os.path.isfile(CHROME):
        print("skipped page test: no Chrome or no websockets package")
        return
    server = subprocess.Popen([sys.executable, TOOL, "serve", "--data", data, "--port", "8961"],
                              stdout=subprocess.PIPE, text=True)
    chrome = None
    try:
        url = server.stdout.readline().split()[1]
        profile = os.path.join(tmp, "profile")
        chrome = subprocess.Popen([CHROME, "--headless=new", "--remote-debugging-port=0", "--no-first-run",
                                   "--window-size=" + size, "--lang=" + lang, "--accept-lang=" + lang,
                                   "--user-data-dir=" + profile, "about:blank"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = os.path.join(profile, "DevToolsActivePort")
        for _ in range(200):
            if os.path.isfile(port_file) and os.path.getsize(port_file):
                break
            time.sleep(.1)
        with open(port_file, encoding="utf-8") as f:
            port = f.readline().strip()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/json/list", timeout=5) as r:
            target = next(t for t in json.load(r) if t["type"] == "page")["webSocketDebuggerUrl"]
        asyncio.run(with_page(websockets, target, scenario, url, data, server))
    finally:
        for p in (server, chrome):          # the server first: a browser slow to end must not leave it running
            if p:
                p.terminate()
        for p in (server, chrome):
            if p:
                p.wait(60)


async def with_page(websockets, target, scenario, url, data, server):
    async with websockets.connect(target, max_size=None) as ws:
        errors, number = [], 0

        async def call(method, **params):
            nonlocal number
            number += 1
            await ws.send(json.dumps(dict(id=number, method=method, params=params)))
            while True:
                got = json.loads(await asyncio.wait_for(ws.recv(), 20))
                if got.get("method") == "Runtime.exceptionThrown":
                    errors.append(got["params"]["exceptionDetails"])
                if got.get("id") == number:
                    assert "error" not in got, got
                    return got["result"]

        async def js(text):
            return (await call("Runtime.evaluate", expression=text, returnByValue=True))["result"].get("value")

        async def until(text):
            for _ in range(100):
                if await js(text):
                    return
                await asyncio.sleep(.1)
            state = await js("[location.href, document.readyState, document.querySelector('#status')?.outerHTML,"
                             " Math.round(performance.now()) + ' ms'].join(' | ')")
            raise AssertionError(f"page never reached: {text}\npage: {state}\nerrors: {errors}")

        async def click(x, y):
            for kind in ("mousePressed", "mouseReleased"):
                await call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)

        async def press(key, code):
            for kind in ("keyDown", "keyUp"):
                await call("Input.dispatchKeyEvent", type=kind, key=key, code=key, windowsVirtualKeyCode=code)

        async def open_page():
            await call("Page.navigate", url=url)
            await until("document.querySelector('#status')?.dataset.kind === 'saved'")
            await asyncio.sleep(.5)

        await call("Runtime.enable")
        await call("Page.enable")
        # The page opens on the brush screen with the outline tool. These tests begin on the screen by points, and the
        # brush screen with a free brush, as a browser that was left there.
        await call("Page.addScriptToEvaluateOnNewDocument", source="""if (location.protocol === 'http:' && !localStorage.getItem('outline-sketch'))
            localStorage.setItem('outline-sketch', JSON.stringify({ tool: 'pencil', lineWidth: 3 }))""")
        await open_page()
        assert await js("document.body.dataset.mode") == "sketch", "the brush screen is not the first one"
        await js("document.querySelector('#modes [data-mode=trace]').click()")
        await scenario(dict(js=js, until=until, click=click, press=press, call=call, open=open_page, data=data,
                            server=server, url=url))
        assert not errors, errors


def saved_doc(data):
    path = os.path.join(data, "saved", "box.json")
    if not os.path.isfile(path):
        return dict(zones={})
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def edge(data):
    return saved_doc(data)["zones"].get("edge", {}).get("front", [])


async def settled():
    await asyncio.sleep(1.2)          # the page saves 0.3 s after a change


async def canvas_point(js, x, y):
    """Screen place of a pixel of the 600x600 front picture at the fitted zoom."""
    r = await js("(r => [r.x, r.y, r.width, r.height])(document.querySelector('canvas').getBoundingClientRect())")
    s = min(r[2] / 600, r[3] / 600) * .98
    return r[0] + (r[2] - 600 * s) / 2 + x * s, r[1] + (r[3] - 600 * s) / 2 + y * s


async def drive(p):
    js, data = p["js"], p["data"]
    r = await js("(r => [r.x, r.y, r.width, r.height])(document.querySelector('canvas').getBoundingClientRect())")
    for fy in (.3, .6):
        await p["click"](r[0] + r[2] * .4, r[1] + r[3] * fy)
    await p["press"]("Enter", 13)
    await settled()
    assert edge(data), "tracing did not save a line"
    assert await js("document.querySelector('#lineLegend').hidden && !document.querySelector('#restoreRow').children.length")
    # Delete typed into the name of a new own line must not delete the traced line.
    await js("document.querySelector('#addOwn').click(); document.querySelector('#name').focus()")
    await p["press"]("Delete", 46)
    await asyncio.sleep(1)
    assert edge(data), "Delete in the name field removed the traced line"
    await js("document.querySelector('#nameCancel').click(); document.querySelector('#modes [data-mode=\"3d\"]').click()")
    await p["until"]("!!window.View3D")
    await asyncio.sleep(1)


async def drive_draft(p):
    js, data = p["js"], p["data"]
    facts = "document.querySelector('#facts').textContent"
    restores = "[...document.querySelectorAll('#restoreRow button')].map(b => b.textContent)"

    async def tap(x, y):
        await p["click"](*await canvas_point(js, x, y))

    async def press_button(name):
        await js(f"document.querySelector('{name}').click()")
        await settled()

    def read():
        return tool("read", "--data", data)

    # Shown, but not written until accepted.
    assert await js("!document.querySelector('#lineLegend').hidden") and await js(restores) == []
    assert "Our line" in await js(facts) and not edge(data)
    await press_button("#ready")
    doc = saved_doc(data)
    assert doc["ready"] and doc["draftRev"] == 1 and len(edge(data)) == 2 and doc["zones"]["ours-seam"], doc
    assert read().count("untouched draft") == 3 and "ready: yes" in read(), read()

    # Correct the right-hand side: drag its middle point 20 px (20 mm) outwards.
    start, end = await canvas_point(js, 500, 350), await canvas_point(js, 520, 350)
    for kind, at in (("mousePressed", start), ("mouseMoved", end), ("mouseReleased", end)):
        await p["call"]("Input.dispatchMouseEvent", type=kind, x=at[0], y=at[1], button="left", buttons=1, clickCount=1)
    await settled()
    assert [l["draft"] for l in edge(data)] == ["his_left"] and "Your line" in await js(facts), edge(data)
    assert await js(restores) == ["Restore ours: their left"]
    out = read()
    assert "his_left: corrected draft (shift largest 20 mm" in out and "his_right: untouched draft" in out, out

    # Delete the other side; a reload must not bring it back.
    await tap(100, 350)
    await press_button("#delLine")
    assert saved_doc(data)["dropped"] == ["edge/front/his_right"]
    assert "front his_right: deleted draft" in read(), read()
    await p["open"]()
    assert await js(restores) == ["Restore ours: their right", "Restore ours: their left"]
    await press_button("#restoreRow button")
    assert saved_doc(data)["dropped"] == [] and await js(restores) == ["Restore ours: their left"]
    await press_button("#undo")
    assert saved_doc(data)["dropped"] == ["edge/front/his_right"]
    await press_button("#redo")
    await press_button("#restoreRow button")
    assert await js(restores) == [] and not edge(data)
    assert read().count("untouched draft") == 3, read()

    # A new draft: untouched lines follow it, a corrected one stays; accepted lines do not stay accepted.
    start, end = await canvas_point(js, 500, 350), await canvas_point(js, 520, 350)
    for kind, at in (("mousePressed", start), ("mouseMoved", end), ("mouseReleased", end)):
        await p["call"]("Input.dispatchMouseEvent", type=kind, x=at[0], y=at[1], button="left", buttons=1, clickCount=1)
    await settled()
    await press_button("#ready")
    lay(data, box_lines(left=110, right=490))
    assert "our draft changed" in read(), read()
    await p["open"]()
    assert await js("document.querySelector('#ready').getAttribute('aria-pressed')") == "false"
    await press_button("#ready")
    xs = {l["draft"]: l["points"][1]["x"] for l in edge(data)}
    assert xs["his_right"] == 110 and abs(xs["his_left"] - 520) < 1, xs

    # Delete ours, draw an own line instead, then take ours back in its place.
    await tap(110, 350)
    await press_button("#delLine")
    for y in (200, 500):
        await tap(60, y)
    await p["press"]("Enter", 13)
    await settled()
    assert [l.get("draft") for l in edge(data)] == ["his_left", None] and "front his_right: own line" in read(), read()
    await p["open"]()
    await press_button("#restoreRow button")
    assert [l.get("draft") for l in edge(data)] == ["his_left"], edge(data)

    # A file saved before there was a draft: the human's line stands, ours is not put over it.
    old = dict(rev=1, ready=True, zones=dict(edge=dict(front=[dict(side="his_right", points=[
        dict(x=80, y=500, mm=-220, h=100), dict(x=80, y=200, mm=-220, h=400)])])))
    with open(os.path.join(data, "saved", "box.json"), "w", encoding="utf-8") as f:
        json.dump(old, f)
    out = read()
    assert "his_right: own line" in out and "his_left: untouched draft" in out and "ready: NO" in out, out
    await js("localStorage.clear()")
    await p["open"]()
    assert await js(restores) == ["Restore ours: their right"]
    await press_button("#ready")
    assert [l.get("draft") for l in edge(data)] == [None, "his_left"], edge(data)


if __name__ == "__main__":
    for case in (test_add_read, test_draft, test_page, test_page_draft):
        case()
        print("ok", case.__name__)
