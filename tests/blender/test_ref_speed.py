"""Speed test: one CLI call (pack + spec + sheet) on a synthetic 2048 px full-body reference must take <= 60 s.

Run: python tests/blender/test_ref_speed.py
"""
import json
import os
import subprocess
import sys
import time

from PIL import Image, ImageDraw

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SC = os.path.join(ROOT, "plugins", "studio", "skills", "blender-mcp", "scripts", "ref_measure.py")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testpaths as tp  # noqa: E402
WORK = os.path.join(os.environ.get("REF_TRUTH_DIR") or tp.scratch("ref_truth"), "body2048")
N = 2048


def body(front=True):
    im = Image.new("RGB", (N, N), (255, 255, 255))
    d = ImageDraw.Draw(im)
    k = 0 if front else 1
    c = N // 2
    ink = (60, 60, 60)
    d.ellipse([c - 90, 80, c + 90, 300], fill=ink)                      # head
    d.rectangle([c - 40, 290, c + 40, 350], fill=ink)                   # neck
    d.rounded_rectangle([c - (230 if front else 110), 340, c + (230 if front else 110), 1000], 40, fill=ink)  # torso
    if front:
        d.rectangle([c - 330, 360, c - 230, 1050], fill=ink)            # arms
        d.rectangle([c + 230, 360, c + 330, 1050], fill=ink)
    d.rectangle([c - (200 if front else 110), 990, c - 20, 1950], fill=ink)  # legs
    d.rectangle([c + 20, 990, c + (200 if front else 110), 1950], fill=ink)
    d.ellipse([c - (240 if front else 120), 1880, c - 10, 1990], fill=ink)   # feet
    d.ellipse([c + 10, 1880, c + (240 if front else 120), 1990], fill=ink)
    return im


def main():
    os.makedirs(WORK, exist_ok=True)
    f, s = os.path.join(WORK, "front.png"), os.path.join(WORK, "side.png")
    body(True).save(f)
    body(False).save(s)
    t0 = time.perf_counter()
    p = subprocess.run([sys.executable, SC, "--views", "front=" + f, "side=" + s, "--known-dim", "height=1.80", "--out", os.path.join(WORK, "out"),
                        "--regions", "head=0.85:1.0", "legs=0:0.5"], capture_output=True, text=True)
    dt = time.perf_counter() - t0
    ok = p.returncode == 0 and os.path.exists(os.path.join(WORK, "out", "spec.json")) and os.path.exists(os.path.join(WORK, "out", "spec.md"))
    ok_sheet = os.path.exists(os.path.join(WORK, "out", "sheet.png"))
    print(("PASS" if ok and dt <= 60 else "FAIL"), f"full-body 2048 px one call: {dt:.1f} s (limit 60), spec.json/spec.md written={ok}, sheet={ok_sheet}")
    if not ok:
        print(p.stdout[-800:], p.stderr[-800:])
    if ok:
        sp = json.load(open(os.path.join(WORK, "out", "spec.json")))
        print("timings_s:", sp.get("timings_s"))
        print("lines in spec.md:", len(open(os.path.join(WORK, "out", "spec.md"), encoding="utf-8").read().splitlines()))
    return 0 if ok and dt <= 60 else 1


if __name__ == "__main__":
    sys.exit(main())
