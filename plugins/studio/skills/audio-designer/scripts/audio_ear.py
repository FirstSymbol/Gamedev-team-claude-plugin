#!/usr/bin/env python3
"""Machine ear: which name fits a sound best, on a fixed board of names. It knows WHAT a sound is taken for, never whether it is good.

  python audio_ear.py --setup EARS_DIR                                 fetch the three free models once (180 MB, hashes checked)
  python audio_ear.py DIR_or_WAV [more ...] --ears EARS_DIR            the first three names; with a manifest also the verdict for the wanted one
  python audio_ear.py FILE.wav --ears EARS_DIR --kind door_creak --licence own
  python audio_ear.py --kinds                                          the names of the board and how often the ear is right on real recordings

Two models that compare sound with words (LAION CLAP, MS CLAP 2023) vote; a tagger (CED) spots bare beeps and plain noise. Everything runs on this computer.
Read the names first: what it says instead is what a listener will say ("coin", "ding", "slap", "motor"). The verdict (recognised, unsure, not recognised) is weak:
it was "recognised" for 12 of 16 sounds a human accepted and for 8 of 15 the human sent back. A cut start, a wrong size or pitch, clicks and hiss pass.
Never let it choose the best of many tries or steer a search: the best of 30 wrong sounds passes in every fourth case. Look at most five times per recipe.
Sounds with a licensed or uncleared layer are refused. Exit code: 0 nothing against it, 2 a wanted sound was not recognised, 1 error."""
import argparse
import base64
import csv
import hashlib
import json
import os
import sys
import urllib.request

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aud as A  # noqa: E402

BOARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "ear_board.json")
HF = "https://huggingface.co/{}/resolve/{}/{}"
# file: (repository on huggingface.co, pinned commit, path, bytes, sha256, licence)
MODELS = {
    "laion_audio.onnx": ("Xenova/clap-htsat-unfused", "c28f2883575e590e04d3146ff0713c2448d691ba", "onnx/audio_model.onnx", 117528416, "a1c2b43c44f71e0fa841a4b86700886c199bf87699ea45632c4d831bc6c88957", "Apache-2.0"),
    "ms_audio.onnx": ("codebucketsolutions/msclap-2023-onnx", "59488022da170205188a2348d7f6ec44cffd0049", "audio.int8.onnx", 39214043, "6fd3df2da800f977680aa1fdb8ac0d2dc32e91354236dadaf077552e9eee74f8", "MS-PL"),
    "ced.onnx": ("k2-fsa/sherpa-onnx-ced-small-audio-tagging-2024-04-19", "afbf166bdf847d68f2adfe0c358be20d704c2289", "model.int8.onnx", 22626947, "ccb9f661014c047e5878a140eda1d816b5579a9ac32a196f062240872e32f489", "Apache-2.0"),
    "ced_labels.csv": ("k2-fsa/sherpa-onnx-ced-small-audio-tagging-2024-04-19", "afbf166bdf847d68f2adfe0c358be20d704c2289", "class_labels_indices.csv", 14675, "cdd1049833c4b86127c2773ac0d14a2754b6a6d0d1798002ed5c66e699708429", "Apache-2.0"),
}
SIGNAL = ("Sine wave", "Beep, bleep", "White noise", "Pink noise", "Static", "Noise", "Synthesizer", "Dial tone", "Busy signal", "Chirp tone", "Hum", "Mains hum", "Harmonic", "Electronic tuner")


def mel(sr, nfft, n, lo, hi, slaney):
    """Triangle filters [n, nfft/2+1]."""
    if slaney:
        a = lambda f: np.where(f < 1000, f * 3 / 200, 15 + np.log(np.maximum(f, 1) / 1000) * 27 / np.log(6.4))
        b = lambda m: np.where(m < 15, m * 200 / 3, 1000 * np.exp(np.log(6.4) / 27 * (m - 15)))
    else:
        a, b = lambda f: 2595 * np.log10(1 + f / 700), lambda m: 700 * (10 ** (m / 2595) - 1)
    p = b(np.linspace(a(np.float64(lo)), a(np.float64(hi)), n + 2))
    s, d = p[:, None] - np.linspace(0, sr / 2, nfft // 2 + 1), np.diff(p)[:, None]
    return np.maximum(0, np.minimum(-s[:-2] / d[:-1], s[2:] / d[1:])) * (2 / (p[2:] - p[:-2])[:, None] if slaney else 1)


def spec(x, nfft, hop, fb):
    w = .5 - .5 * np.cos(2 * np.pi * np.arange(nfft) / nfft)
    y = np.lib.stride_tricks.sliding_window_view(np.pad(x, nfft // 2, mode="reflect"), nfft)[::hop] * w
    return 10 * np.log10(np.maximum(np.abs(np.fft.rfft(y)) ** 2 @ fb.T, 1e-10)).astype(np.float32)


def fill(x, n):
    """Cut the silence, repeat a short sound until the window is full (a pause of zeros costs 7-23 points of hits)."""
    i = np.flatnonzero(np.abs(x) > 1e-3 * np.abs(x).max())
    x = x[i[0]:i[-1] + 1]
    return np.tile(x, n // len(x) + 1)[:n]


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


class Ears:
    def __init__(self, folder, threads=0):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = threads
        o.log_severity_level = 3
        miss = [n for n in MODELS if not os.path.exists(os.path.join(folder, n))]
        if miss:
            raise ValueError(f"models are missing in {folder}: audio_ear.py --setup {folder}")
        self.s = {k: ort.InferenceSession(os.path.join(folder, f), o, providers=["CPUExecutionProvider"]) for k, f in (("laion", "laion_audio.onnx"), ("ms", "ms_audio.onnx"), ("tag", "ced.onnx"))}
        self.labels = [r["display_name"] for r in csv.DictReader(open(os.path.join(folder, "ced_labels.csv"), encoding="utf-8"))]
        self.fb48, self.fb16 = mel(48000, 1024, 64, 50, 14000, True), mel(16000, 512, 64, 0, 8000, False)

    def hear(self, x, sr):
        """x [n, ch] -> two vectors and 527 tag probabilities."""
        m = A.two(x).mean(1)
        m = m / max(np.abs(m).max(), 1e-9) * .7
        at = lambda r: np.asarray(m if sr == r else A.resample(m, sr, r), np.float64).reshape(-1)
        a = unit(self.s["laion"].run(None, {"input_features": spec(fill(at(48000), 480000), 1024, 480, self.fb48)[None, None]})[0][0])
        b = unit(self.s["ms"].run(None, {"audio": fill(at(44100), 308700)[None].astype(np.float32)})[0][0])
        y = at(16000)[:160000]
        f = spec(np.pad(y, (0, 160000 - len(y))), 512, 160, self.fb16).T
        return {"laion": a, "ms": b, "tag": self.s["tag"].run(None, {"feats": np.maximum(f, f.max() - 120)[None]})[0][0]}


def board(path=BOARD):
    b = json.load(open(path, encoding="utf-8"))
    un = lambda s, n: unit(np.frombuffer(base64.b64decode(s), np.int8).reshape(n, -1).astype(np.float32))
    n = len(b["kinds"])
    return b, {k: un(b["vectors"][k], n) for k in ("laion", "ms")}


def z_of(heard, vec):
    """Mean over the two ears of the z-score of every name."""
    z = []
    for k in ("laion", "ms"):
        s = vec[k] @ heard[k]
        z.append((s - s.mean()) / s.std())
    return np.mean(z, 0)


def judge(heard, b, vec, labels, want=""):
    """heard = list of takes of one sound."""
    names = list(b["kinds"])
    z = np.mean([z_of(h, vec) for h in heard], 0)
    top = np.argsort(-z)
    tags = [[labels[i] for i in np.argsort(-h["tag"])[:3]] for h in heard]
    crude = float(np.mean([any(t in SIGNAL for t in q) for q in tags]))
    r = {"sounds_like": [names[i] for i in top[:3]], "z_best": round(float(z[top[0]]), 2), "tagger": max((q for q in tags), key=tags.count)}
    if want:
        k = b["kinds"][want]
        i = names.index(want)
        near = set(k.get("near", [])) | {want}
        rank = 1 + sum(1 for j in top if z[j] > z[i] and names[j] not in near)
        r |= {"wanted": want, "z": round(float(z[i]), 2), "rank": rank, "crude": crude > .5}
        lim = b["limits"]
        v = "recognised" if z[i] >= lim["pass"] and rank <= 3 else "unsure" if z[i] >= lim["unsure"] or rank <= 3 else "not recognised"
        why = []
        if v == "recognised" and crude > .5:
            v = "unsure"
            why.append("the tagger hears a bare beep or plain noise")
        if k.get("top3", 0) < 60:                                                         # the ear is no judge of these
            v = "unsure"
            why.append(f"weak kind: the ear finds only {k['top3']} % of real ones" if k.get("n") else "this name was never tested on real recordings")
        r["verdict"] = v
        if why:
            r["why"] = "; ".join(why)
    return r


def setup(folder):
    os.makedirs(folder, exist_ok=True)
    got = []
    for name, (repo, rev, path, size, digest, lic) in MODELS.items():
        p = os.path.join(folder, name)
        if not os.path.exists(p):
            with urllib.request.urlopen(HF.format(repo, rev, path), timeout=120) as r, open(p + ".part", "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            os.replace(p + ".part", p)
        h = hashlib.sha256()
        with open(p, "rb") as f:
            while chunk := f.read(1 << 20):
                h.update(chunk)
        if h.hexdigest() != digest:
            os.remove(p)
            raise ValueError(f"{name}: the file is not the pinned one, removed. Run the setup again")
        got.append({"file": name, "mb": round(size / 1e6, 1), "licence": lic, "from": repo})
    return {"ok": True, "folder": folder, "models": got}


def main(paths=(), ears="", setup_to="", kind="", kinds=False, licence="", takes=4):
    if setup_to:
        return setup(setup_to)
    b, vec = board()
    if kinds:
        return {"ok": True, "limits": b["limits"], "kinds": {k: {"found_first": v.get("top1"), "found_in_three": v.get("top3"), "tested_on": v.get("n", 0)} for k, v in b["kinds"].items()}}
    if kind and kind not in b["kinds"]:
        raise ValueError(f"'{kind}' is not on the board: {', '.join(b['kinds'])}")
    jobs = []
    for p in paths:
        mf = os.path.join(p, "manifest.json")
        if os.path.isdir(p) and os.path.exists(mf):
            for name, e in json.load(open(mf, encoding="utf-8")).items():
                bad = set(e.get("origin", [])) & {"licensed", "ai", "unknown"}
                w = kind or e.get("ear") or e.get("like", "")
                jobs.append((name, [os.path.join(p, t["file"]) for t in e.get("takes", [])], w if w in b["kinds"] else "", sorted(bad)))
        else:
            fs = sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith(".wav")) if os.path.isdir(p) else [p]
            if licence not in ("own", "cc0", "synth"):
                raise ValueError("no manifest here: say --licence own, cc0 or synth (licensed and generated sounds stay out)")
            jobs.append((os.path.basename(os.path.normpath(p)), fs, kind, []))
    e, out, bad = Ears(ears or os.environ.get("SOUND_EARS", "")), [], False
    for name, files, want, stop in jobs:
        if stop:
            out.append({"name": name, "verdict": "refused", "why": f"a layer is {', '.join(stop)}"})
            continue
        heard = [e.hear(*A.read(f)[:2]) for f in files[:int(takes)]]
        r = judge(heard, b, vec, e.labels, want)
        bad |= r.get("verdict") == "not recognised"
        out.append({"name": name, **r})
    return {"ok": not bad, "sounds": out, "note": "recognised is not believable: the human's ear decides"}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--ears", default="", help="folder of the models (or the variable SOUND_EARS)")
    ap.add_argument("--setup", dest="setup_to", default="")
    ap.add_argument("--kind", default="")
    ap.add_argument("--kinds", action="store_true")
    ap.add_argument("--licence", default="")
    ap.add_argument("--takes", type=int, default=4)
    A.cli(main, ap)
