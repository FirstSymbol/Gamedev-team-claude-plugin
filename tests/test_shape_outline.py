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


def test_page():
    try:
        import websockets
    except ImportError:
        websockets = None
    if not websockets or not os.path.isfile(CHROME):
        print("skipped test_page: no Chrome or no websockets package")
        return
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        data, _ = make_box(tmp)
        server = subprocess.Popen([sys.executable, TOOL, "serve", "--data", data, "--port", "8961"],
                                  stdout=subprocess.PIPE, text=True)
        chrome = None
        try:
            url = server.stdout.readline().split()[1]
            profile = os.path.join(tmp, "profile")
            chrome = subprocess.Popen([CHROME, "--headless=new", "--remote-debugging-port=0", "--no-first-run",
                                       "--window-size=1440,900", "--user-data-dir=" + profile, "about:blank"],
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
            asyncio.run(drive(websockets, target, url, os.path.join(data, "saved", "box.json")))
        finally:
            for p in (chrome, server):
                if p:
                    p.terminate()
                    p.wait(10)


async def drive(websockets, target, url, saved):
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
            raise AssertionError("page never reached: " + text)

        async def click(x, y):
            for kind in ("mousePressed", "mouseReleased"):
                await call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)

        async def press(key, code):
            for kind in ("keyDown", "keyUp"):
                await call("Input.dispatchKeyEvent", type=kind, key=key, code=key, windowsVirtualKeyCode=code)

        def lines():
            with open(saved, encoding="utf-8") as f:
                return json.load(f)["zones"].get("edge", {}).get("front", [])

        await call("Runtime.enable")
        await call("Page.enable")
        await call("Page.navigate", url=url)
        await until("document.querySelectorAll('#zones > *').length === 4 && !document.querySelector('#undo').hidden")
        await asyncio.sleep(1)
        r = await js("(r => [r.x, r.y, r.width, r.height])(document.querySelector('canvas').getBoundingClientRect())")
        for fy in (.3, .6):
            await click(r[0] + r[2] * .4, r[1] + r[3] * fy)
        await press("Enter", 13)
        for _ in range(50):
            if os.path.isfile(saved) and lines():
                break
            await asyncio.sleep(.1)
        assert lines(), "tracing did not save a line"
        # Delete typed into the name of a new own line must not delete the traced line.
        await js("document.querySelector('#addOwn').click(); document.querySelector('#name').focus()")
        await press("Delete", 46)
        await asyncio.sleep(1)
        assert lines(), "Delete in the name field removed the traced line"
        await js("document.querySelector('#nameCancel').click(); document.querySelector('#modes [data-mode=\"3d\"]').click()")
        await until("!!window.View3D")
        await asyncio.sleep(1)
        assert not errors, errors


if __name__ == "__main__":
    for case in (test_add_read, test_page):
        case()
        print("ok", case.__name__)
