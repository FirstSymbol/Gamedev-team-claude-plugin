"""audio-designer scripts: the meter reads known levels, the checker passes clean files and names every seeded fault, the makers are exact, repeatable and never write over approved work.

Test tones are made here by formulas and files are read back with the wave module of Python, not with the tool's own reader. No network, no sound bank, no Blender.
Run: python -m pytest tests/test_audio_scripts.py  (or python tests/test_audio_scripts.py), about half a minute
"""
import base64
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "plugins", "studio", "skills", "audio-designer")
TOOL = os.path.join(BASE, "scripts")
SR = 48000


def run(script, *args):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "SOUND_CLIPS": "", "SOUND_BANK": ""}
    p = subprocess.run([sys.executable, os.path.join(TOOL, script), *map(str, args)], capture_output=True, text=True, encoding="utf-8", env=env)
    m = re.search(r"@@JSON@@(\{.*)", p.stdout)
    return p.returncode, json.loads(m.group(1)) if m else {}, p.stdout + p.stderr


def put(path, x):
    """24 bit PCM, written here on purpose."""
    x = np.asarray(x, float)
    x = np.stack([x, x], 1) if x.ndim == 1 else x
    v = np.clip(np.round(x * 8388607), -8388608, 8388607).astype("<i4")
    with wave.open(path, "wb") as w:
        w.setnchannels(x.shape[1]); w.setsampwidth(3); w.setframerate(SR)
        w.writeframes(v.view(np.uint8).reshape(-1, 4)[:, :3].tobytes())
    return path


def get(path):
    with wave.open(path, "rb") as w:
        assert w.getframerate() == SR and w.getsampwidth() == 3, (path, w.getparams())
        b = np.frombuffer(w.readframes(w.getnframes()), np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | b[:, 1] << 8 | b[:, 2] << 16
        return (np.where(v > 8388607, v - 16777216, v) / 8388608).reshape(-1, w.getnchannels())


def t(s):
    return np.arange(int(s * SR)) / SR


def knock(seed=1, f=420, late=0.0, tail=0.0):
    """A small knock: six decaying partials and a breath of noise."""
    r = np.random.default_rng(seed); q = t(.35)
    x = sum(10 ** (-k * .35) * np.exp(-q * (18 + 14 * k)) * np.sin(2 * np.pi * f * m * (1 + r.normal(0, .02)) * q) for k, m in enumerate((1, 2.3, 3.9, 5.2, 7.7, 11.1)))
    x = x + .3 * np.exp(-q * 260) * r.normal(0, 1, len(q)); x[:12] *= np.linspace(0, 1, 12); x[-480:] *= np.linspace(1, 0, 480)
    return np.r_[np.zeros(int(late * SR)), .5 * x / abs(x).max(), np.zeros(int(tail * SR))]


def codes(path, *args):
    rc, r, log = run("audio_check.py", path, *args)
    assert r.get("sounds"), log[-600:]
    return rc, {f["code"]: f["level"] for s in r["sounds"] for f in s["findings"]}


def test_meter_reads_known_levels():
    sys.path.insert(0, TOOL)
    import aud as A
    x = 10 ** (-23 / 20) * np.sin(2 * np.pi * 1000 * t(6))                                   # EBU Tech 3341, case 1: stereo 1 kHz at -23 dBFS reads -23.0 LUFS
    m = A.loudness(np.stack([x, x], 1))
    assert abs(m["I"] + 23) < .1 and abs(m["M"] + 23) < .1, m
    q = np.sin(2 * np.pi * 12000 * t(1) + np.pi / 4) * .5 * np.hanning(SR)                     # the samples miss the crest by 3 dB
    tp, sample = A.true_peak(np.stack([q, q], 1)), 20 * np.log10(abs(q).max())
    assert abs(tp + 6.02) < .4 and sample < -8.9, (tp, sample)


def test_checker_passes_clean_and_names_faults():
    with tempfile.TemporaryDirectory() as d:
        p = lambda n: os.path.join(d, n)
        k = knock()
        rc, c = codes(put(p("clean.wav"), k), "--kind", "sfx")
        assert rc == 0 and "fail" not in c.values(), c
        for name, x, code, level in (("clipped", np.clip(k * 6, -.9, .9), "clipped", "fail"), ("dc", k * .8 + .05, "dc", "fail"), ("silent", k * 0, "silent", "fail"),
                                     ("late", knock(late=.12), "late", "fail"), ("dead", knock(tail=1.5), "dead_air", "warn")):
            rc, c = codes(put(p(name + ".wav"), x), "--kind", "sfx")
            assert c.get(code) == level and rc == (2 if level == "fail" else 0), (name, rc, c)


def test_checker_judges_the_loop_point():
    r = np.random.default_rng(3); n = 6 * SR
    f = np.fft.rfftfreq(n, 1 / SR); s = np.fft.rfft(r.normal(0, 1, n)) / np.maximum(f, 80) ** .7
    s[(f < 60) | (f > 9000)] = 0; x = np.fft.irfft(s, n); x *= .2 / abs(x).max()               # noise made in the spectrum: its end runs into its start
    with tempfile.TemporaryDirectory() as d:
        rc, c = codes(put(os.path.join(d, "good.wav"), x), "--kind", "loop")
        assert rc == 0 and "seam" not in c, c
        y = x + np.linspace(0, .25, n)                                                         # a step at the loop point
        rc, c = codes(put(os.path.join(d, "step.wav"), y - y.mean()), "--kind", "loop")
        assert "seam" in c, c


def test_sfx_are_repeatable_and_approved_ones_are_safe():
    rec = {"sounds": [{"name": "SFX_T", "class": "impact", "seed": 5, "length": .5, "takes": 3, "layers": [{"gen": "tone", "hz": 700, "partials": [[1, 0, .2], [2.7, -9, .1]], "env": [.001, .3, 0, .05]}, {"gen": "noise", "band": [900, 6000], "attack": .0005, "decay": .02, "db": -8}]}]}
    with tempfile.TemporaryDirectory() as d:
        j = os.path.join(d, "r.json"); json.dump(rec, open(j, "w"))
        a, b = os.path.join(d, "a"), os.path.join(d, "b")
        for o in (a, b):
            rc, r, log = run("sfx_make.py", j, "--only", "SFX_T", "--out", o); assert rc == 0 and r["ok"], log[-600:]
        F = sorted(f for f in os.listdir(a) if f.endswith(".wav")); assert len(F) == 3, F
        raw = lambda o, f: open(os.path.join(o, f), "rb").read()
        assert all(raw(a, f) == raw(b, f) for f in F), "same recipe, other bytes"
        assert len({raw(a, f) for f in F}) == 3, "takes are copies of one another"
        m = json.load(open(os.path.join(a, "manifest.json"))); m["SFX_T"]["state"] = "approved"; json.dump(m, open(os.path.join(a, "manifest.json"), "w"))
        rec["sounds"][0]["seed"] = 6; json.dump(rec, open(j, "w")); was = raw(a, F[0])
        rc, r, log = run("sfx_make.py", j, "--only", "SFX_T", "--out", a); assert rc != 0 and raw(a, F[0]) == was, "an approved sound was written over"
        rc, r, log = run("sfx_make.py", j, "--only", "SFX_T", "--out", a, "--replace", "SFX_T"); assert rc == 0 and raw(a, F[0]) != was, log[-400:]


def test_recipe_book_is_whole():
    S = json.load(open(os.path.join(BASE, "assets", "sfx_book.json"), encoding="utf-8"))["sounds"]
    assert len({s["name"] for s in S}) == len(S) >= 50 and all(s.get("accepted") and s.get("say") for s in S)
    ids = [q for s in S for la in s["layers"] for q in (la.get("id") or [])]
    assert ids and all(re.fullmatch(r"\d+((:\d+)|(@[\d.]+(-[\d.]+)?))?", str(q)) for q in ids), [q for q in ids if not re.fullmatch(r"\d+((:\d+)|(@[\d.]+(-[\d.]+)?))?", str(q))][:5]
    rc, r, log = run("sfx_make.py", os.path.join(BASE, "assets", "sfx_book.json"), "--list"); assert rc == 0 and len(r["sounds"]) == len(S), log[-400:]


def test_music_has_the_exact_length_and_layers_add_up():
    s = json.load(open(os.path.join(BASE, "assets", "scores", "calm_exploration.json"), encoding="utf-8")); s = copy.deepcopy(s); s["form"] = ["A1"]
    s["tracks"] = [q for q in s["tracks"] if any(k.split("@")[0] in ("A1", "*") for k in q.get("play", {}))]
    with tempfile.TemporaryDirectory() as d:
        j, o = os.path.join(d, "s.json"), os.path.join(d, "o"); json.dump(s, open(j, "w"))
        rc, r, log = run("music_make.py", j, "--out", o); assert rc in (0, 2) and {w["code"] for w in r["warnings"]} <= {"masking"}, r.get("warnings") or log[-900:]   # four bars alone: a hint about two instruments is allowed
        m = json.load(open(os.path.join(o, "manifest.json")))[s["name"]]; x = get(os.path.join(o, s["name"] + ".wav"))
        assert abs(len(x) - 4 * s["meter"] * 60 / s["bpm"] * SR) <= 1, len(x)
        y = sum(get(os.path.join(o, q["file"])) for q in m["stems"]); rest = 20 * np.log10(np.sqrt(((x - y) ** 2).mean()) / np.sqrt((x ** 2).mean()) + 1e-12)
        assert rest < -40, f"the layers miss the mix by {rest:.0f} dB"
        f = open(os.path.join(o, "manifest.json")).read().replace('"candidate"', '"approved"'); open(os.path.join(o, "manifest.json"), "w").write(f)
        was = open(os.path.join(o, s["name"] + ".wav"), "rb").read(); rc, r, log = run("music_make.py", j, "--out", o)
        assert rc != 0 and open(os.path.join(o, s["name"] + ".wav"), "rb").read() == was, "an approved piece was written over"


def test_listening_page_holds_every_take_and_no_outside_address():
    with tempfile.TemporaryDirectory() as d:
        o = os.path.join(d, "set"); os.makedirs(o)
        for i in range(3): put(os.path.join(o, f"SFX_Knock_{i + 1:02d}.wav"), knock(i + 1))
        page = os.path.join(d, "p.html"); rc, r, log = run("listen_page.py", o, "--out", page, "--title", "Three knocks"); assert rc == 0 and r["ok"], log[-600:]
        h = open(page, encoding="utf-8").read(); assert "Three knocks" in h
        assert all(base64.b64encode(open(os.path.join(o, f), "rb").read()).decode() in h for f in os.listdir(o) if f.endswith(".wav")), "a take is missing in the page"
        assert not re.search(r"""(src|href)=["']?(https?:)?//""", h), "the page loads something from outside"


if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor

    def one(n):
        try: globals()[n]()
        except Exception as e: print("FAIL", n, type(e).__name__, str(e)[:500], flush=True); return 1
        print("ok  ", n, flush=True); return 0
    with ThreadPoolExecutor(4) as ex:                                                          # the work is done in processes of their own
        bad = sum(ex.map(one, [n for n in list(globals()) if n.startswith("test_")]))
    print("PASS test_audio_scripts" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)
