"""Real instruments for music_make.py: plays free (CC0) sample libraries described by .sfz files, note by note, in numpy.

  python sampler.py --list                       the instruments and the library files behind them
  python sampler.py --measure DIR [NAME ...]     measure start, loudness and tuning of every sample that is there (kept in DIR/_measured.json)

Files come from sound_fetch.py. Raw libraries are uneven: keys differ by up to 20 dB, bowed notes speak 5-140 ms late, some keys are 20 cents off.
So every sample is measured once and corrected here: equal loudness per key, right pitch, the audible start on the beat. Notes longer than the recording go on
from its own middle. Notes that touch in a wind or bowed line are slurred: the new note starts without its attack.
"""
import argparse
import json
import math
import os
import posixpath
import re
import sys
from fractions import Fraction

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aud as A  # noqa: E402

SR = A.SR
LIBS = {  # name: (repository, commit, licence)
    "VSCO": ("sgossner/VSCO-2-CE", "6dd651d55dde97fd4028699be9d4481f26917891", "CC0-1.0"),
    "VCSL": ("sgossner/VCSL", "dfcf4a4918771eee884b96ad4493de82ef84daf6", "CC0-1.0"),
}
V, C = "VSCO", "VCSL"
BANK = {  # name: ([(lowest, highest, library, sfz)], how it sounds: struck (rings and is damped), long (held), short (always plays out), extra effects)
    "piano": ([(21, 108, V, "VSUpright1.sfz")], "struck", []),
    "felt_piano": ([(21, 108, V, "VSUpright1.sfz")], "struck", [["lp", 2600, .6], ["low", 200, .7, 2]]),
    "harp": ([(28, 101, V, "Harp.sfz")], "short", []),
    "strings": ([(24, 42, V, "ContrabassSusVB.sfz"), (43, 54, V, "CelloEnsSusVib.sfz"), (55, 66, V, "ViolaEnsSusVib.sfz"), (67, 86, V, "ViolinEnsSusVib.sfz")], "long", []),
    "low_strings": ([(24, 40, V, "ContrabassSusVB.sfz"), (41, 64, V, "CelloEnsSusVib.sfz")], "long", []),
    "cellos": ([(36, 77, V, "CelloEnsSusVib.sfz")], "long", []),
    "short_strings": ([(24, 40, V, "ContrabassSpic.sfz"), (41, 54, V, "CelloEnsSpic.sfz"), (55, 66, V, "ViolaEnsSpic.sfz"), (67, 86, V, "ViolinEnsSpic.sfz")], "short", []),
    "pizz": ([(24, 40, V, "ContrabassPizz.sfz"), (41, 54, V, "CelloEnsPizz.sfz"), (55, 66, V, "ViolaEnsPizz.sfz"), (67, 86, V, "ViolinEnsPizz.sfz")], "short", []),
    "tremolo": ([(24, 40, V, "ContrabassTrem.sfz"), (41, 54, V, "CelloEnsTrem.sfz"), (55, 66, V, "ViolaEnsTrem.sfz"), (67, 86, V, "ViolinEnsTrem.sfz")], "long", []),
    "violin": ([(55, 96, V, "SViolinVib.sfz")], "long", []),
    "upright": ([(24, 60, V, "ContrabassPizz.sfz")], "struck", []),
    "flute": ([(60, 96, V, "FluteSusVib.sfz")], "long", []),
    "oboe": ([(58, 89, V, "OboeSusVib.sfz")], "long", []),
    "clarinet": ([(50, 90, V, "ClarinetSus.sfz")], "long", []),
    "bassoon": ([(34, 75, V, "BassoonSus.sfz")], "long", []),
    "horn": ([(33, 77, V, "FHornSus.sfz")], "long", []),
    "trumpet": ([(52, 84, V, "TrumpetSusVib.sfz")], "long", []),
    "trombone": ([(34, 65, V, "TromboneSus.sfz")], "long", []),
    "brass": ([(29, 39, V, "TubaSus.sfz"), (40, 57, V, "TromboneSus.sfz"), (58, 84, V, "TrumpetSus.sfz")], "long", []),
    "short_brass": ([(29, 39, V, "TubaStac.sfz"), (40, 57, V, "TromboneStac.sfz"), (58, 84, V, "TrumpetStac.sfz")], "short", []),
    "glock": ([(67, 96, V, "Glockenspiel.sfz")], "short", []),
    "marimba": ([(41, 96, V, "Marimba.sfz")], "short", []),
    "xylophone": ([(55, 96, V, "Xylophone.sfz")], "short", []),
    "tubular_bells": ([(60, 79, V, "TubularBells.sfz")], "short", []),
    "timpani": ([(36, 60, V, "Timpani.sfz")], "short", []),
    "timpani_roll": ([(36, 60, V, "TimpaniRolls.sfz")], "long", []),
    "organ": ([(36, 96, V, "OrganQuiet.sfz")], "long", []),
    "vibes": ([(53, 89, C, "Idiophones/Struck Idiophones/Vibraphone - Soft Mallets.sfz")], "struck", []),
    "kalimba": ([(40, 96, C, "Idiophones/Plucked Idiophones/Kalimba, Kenya.sfz")], "short", []),
    "hand_chimes": ([(55, 96, C, "Idiophones/Struck Idiophones/Hand Chimes.sfz")], "short", []),
    "e_piano": ([(24, 108, C, "Electrophones/TX81Z - FM Piano.sfz")], "struck", []),
}
KEYS = {  # the notes that were really recorded: everything between and beyond them is bent from a neighbour
    "piano": "24 31 36 43 48 55 60 67 72 79 84 91 96 103", "felt_piano": "24 31 36 43 48 55 60 67 72 79 84 91 96 103", "harp": "28 31 35 38 41 45 48 52 55 59 62 65 69 72 76 79 83 86 89 93 95 98 101",
    "strings": "30 31 34 36 38 40 42 43 47 50 53 55 59 62 65 66 69 72 76 79 83 86", "low_strings": "30 31 34 36 38 40 43 47 50 53 57 60 64", "cellos": "36 40 43 47 50 53 57 60 64 67 71 74 77",
    "short_strings": "28 30 31 34 36 38 40 43 47 50 53 55 59 62 65 66 69 72 76 79 83 86", "pizz": "28 30 31 34 36 38 40 43 47 50 53 55 59 62 65 66 69 72 76 79 83 86",
    "tremolo": "28 31 36 40 43 47 50 53 55 59 62 65 66 69 72 76 79 83 86", "violin": "55 57 60 64 67 69 72 76 79 81 84 88 91 93 96", "upright": "28 30 31 34 36 38 40 42 44 45 49 52 56 59",
    "flute": "60 64 69 72 76 81 84 88 93 96", "oboe": "58 62 65 70 74 77 82 86 89", "clarinet": "50 53 58 62 65 70 74 77 82 86 89", "bassoon": "34 37 41 45 46 48 55 60 63 68 69 72 75",
    "horn": "33 36 39 43 46 50 53 57 60 74 77", "trumpet": "53 57 60 63 65 67 70 74 77 81 84", "trombone": "34 37 39 41 46 50 53 60 61 63 65", "brass": "29 34 39 41 46 50 53 57 60 63 67 70 74 77 81 84",
    "short_brass": "34 39 41 46 53 57 58 60 63 65 67 70 74 77 81 84", "glock": "67 72 79 84 91 96", "marimba": "41 48 55 59 65 72 79 83 89 96", "xylophone": "55 60 67 72 79 84 91 96", "tubular_bells": "60 67 72 77",
    "timpani": "42 46 49 52 54", "timpani_roll": "42 46 49 52 54", "organ": "36 39 42 45 48 51 54 57 60 63 66 69 72 75 78 81 84 87 90 93 96", "vibes": "53 57 60 64 67 71 74 77 81 84 88",
    "kalimba": "59 61 63 66 68 71 73 75 78 81 83", "hand_chimes": "60 62 64 66 68 70 72 74 76 78 80 81 84 86 88 90 92 94 96", "e_piano": "24 28 32 36 40 44 48 52 56 60 64 68 72 76 80 84 88 92 96 100 104 108",
}
for _n, _k in KEYS.items():                                                           # 4th entry of BANK: lowest and highest recorded note, holes = neighbours between which a note is bent by more than 4 semitones
    _k = [int(q) for q in _k.split()]
    BANK[_n] += ({"low": _k[0], "high": _k[-1], "holes": [[a, b] for a, b in zip(_k, _k[1:]) if b - a > 8], "keys": _k},)
_I, _M = "Idiophones/Struck Idiophones/", "Membranophones/Struck Membranophones/"
DRUMS = {  # drum names of music_make.py that have a good recording. takes: layers from soft to loud, "a b" = takes of one layer; cut: Hz, room rumble below it goes; lu: loudest 400 ms of a hit with vel 1, the same as the synth drum
    "softkick": {"lib": C, "dir": _I + "Cajon", "takes": ["Cajon_hit3_p_rr1 Cajon_hit3_p_rr2", "Cajon_hit3_mp_rr1 Cajon_hit3_mp_rr2", "Cajon_hit3_f_rr1 Cajon_hit3_f_rr2"], "cut": 0, "lu": -18.1, "class": "cc0", "what": "bass stroke of a cajon"},
    "snare": {"lib": C, "dir": _M + "Legacy Snares/drum1", "takes": ["snare1_mp_rr1 snare1_mp_rr2 snare1_p_rr1 snare1_pp_rr1", "snare1_f_rr1 snare1_f_rr2 snare1_f_rr3", "snare1_ff_rr1 snare1_fff_rr1 snare1_fff_rr2"], "cut": 60, "lu": -16.0, "class": "cc0", "what": "snare drum, wires on"},
    "rim": {"lib": C, "dir": _M + "Snare Drum, Modern 2", "takes": ["Snare3M_Xstick_v2_rr1_Mid Snare3M_Xstick_v2_rr2_Mid"], "cut": 120, "lu": -20.0, "class": "cc0", "what": "cross-stick"},
    "clap": {"lib": C, "dir": _I + "Claps", "takes": ["Clap_rr1 Clap_rr2 Clap_rr3 Clap_rr4 Clap_rr5 Clap_rr6"], "cut": 150, "lu": -16.1, "class": "cc0", "what": "several people clap"},
    "hat": {"lib": C, "dir": _I + "Hi-Hat Cymbal", "takes": ["HiHat_HitC_v2_rr1_Mid HiHat_HitC_v2_rr2_Mid", "HiHat_HitC_v3_rr1_Mid HiHat_HitC_v3_rr2_Mid HiHat_HitC_v4_rr1_Mid HiHat_HitC_v4_rr2_Mid"], "cut": 300, "lu": -25.9, "class": "cc0", "what": "closed hi-hat"},
    "openhat": {"lib": C, "dir": _I + "Hi-Hat Cymbal", "takes": ["HiHat_HitLoose_rr1_Mid HiHat_HitLoose_rr2_Mid"], "cut": 300, "lu": -17.1, "class": "cc0", "what": "half-open hi-hat, .4 s"},
    "ride": {"lib": V, "dir": "Percussion", "takes": ["susCymb1-hitstick_pp_rr1 susCymb1-hitstick_pp_rr2", "susCymb1-hitstick_mp_rr1 susCymb1-hitstick_mp_rr2", "susCymb1-hitstick_f_rr1 susCymb1-hitstick_f_rr2"], "cut": 150, "lu": -10.3, "class": "cc0", "what": "suspended cymbal, stick"},
    "crash": {"lib": V, "dir": "Percussion", "takes": ["cymbal-crash1_mp_rr1 cymbal-crash1_mp_rr2", "cymbal-crash1_mf_rr1 cymbal-crash1_mf_rr2", "cymbal-crash1_ff_rr1 cymbal-crash1_ff_rr2"], "cut": 150, "lu": -8.6, "class": "cc0", "what": "pair of hand cymbals"},
    "tom": {"lib": C, "dir": _M + "Tom 1/Stick", "takes": ["TomH_HitS_v2_rr1_Mid TomH_HitS_v2_rr2_Mid", "TomH_HitS_v3_rr1_Mid TomH_HitS_v3_rr2_Mid", "TomH_HitS_v4_rr1_Mid TomH_HitS_v4_rr2_Mid"], "cut": 0, "lu": -13.8, "class": "cc0", "what": "high tom, stick"},
    "lowtom": {"lib": C, "dir": _M + "Tom 2/Stick", "takes": ["TomL_HitS_v2_rr1_Mid TomL_HitS_v2_rr2_Mid", "TomL_HitS_v3_rr1_Mid TomL_HitS_v3_rr2_Mid", "TomL_HitS_v4_rr1_Mid TomL_HitS_v4_rr2_Mid"], "cut": 0, "lu": -13.3, "class": "cc0", "what": "low tom, stick"},
    "bigdrum": {"lib": C, "dir": _M + "Bass Drum 2", "takes": ["bassdrum_hit_pp1 bassdrum_hit_pp2 bassdrum_hit_mp1 bassdrum_hit_mp2", "bassdrum_hit_mf1 bassdrum_hit_mf2", "bassdrum_hit_f bassdrum_hit_ff"], "cut": 0, "lu": -11.8, "class": "cc0", "what": "orchestra bass drum"},
    "frame": {"lib": C, "dir": _M + "Frame Drum", "takes": ["HDrumL_Hit_v2_rr1_Sum HDrumL_Hit_v2_rr2_Sum", "HDrumL_Hit_v3_rr1_Sum HDrumL_Hit_v3_rr2_Sum"], "cut": 0, "lu": -13.1, "class": "cc0", "what": "large frame drum"},
    "shaker": {"lib": C, "dir": _I + "Shaker, Small", "takes": ["Mid_ShakerHighFaster_Up_rr1 Mid_ShakerLowFaster_Up_rr1 Mid_ShakerHighFaster_Up_rr2 Mid_ShakerLowFaster_Up_rr2"], "cut": 1500, "lu": -20.0, "class": "cc0", "what": "small shaker, single strokes"},
    "tamb": {"lib": C, "dir": _I + "Tambourine 5 - Legacy", "takes": ["tamb3_rr1 tamb3_rr2 tamb3_rr3 tamb3_rr4 tamb3_rr5 tamb3_rr6 tamb3_rr7 tamb3_rr8"], "cut": 600, "lu": -19.5, "class": "cc0", "what": "tambourine, hit"},
}  # kick, brush and taiko stay synthetic: neither library holds a kick drum, brushes on a snare or a taiko
TUNE = {  # cents a sample is too high, where measure() cannot tell. Kettledrums: (3 x principal tone + 2 x its fifth + octave) / 6 of the modes near 1 : 1.5 : 2, read from the ringing drum, for rolls from the average of the whole roll (loud rolls stand 10-45 cents above the ringing drum). There is no fundamental, and the modes of one drum disagree by 25-75 cents
    "Timpani1_Hit": -36, "Timpani2_Hit": 60, "Timpani3_Hit": 34, "Timpani4_Hit": 17, "Timpani5_Hit": 38, "Timpani1_Roll_v3": -8, "Timpani1_Roll_v5": 30, "Timpani2_Roll_v3": 128, "Timpani2_Roll_v5": 132,
    "Timpani3_Roll_v3": 18, "Timpani3_Roll_v5": 53, "Timpani4_Roll_v3": -25, "Timpani4_Roll_v5": 34, "Timpani5_Roll_v3": 120, "Timpani5_Roll_v4": 73,
}
DRUM_LEAD, HITS = 96, {}                                                              # the hit stands 2 ms after the first sample, in every take
OP = re.compile(r"(\w+)=(.*?)(?=\s+\w+=|\s*$)")


def regions(path, home=""):
    """The .sfz as a list of dictionaries: one per sample, with everything it inherits. home = folder of the .sfz inside its library: sample paths count from there."""
    lv, res, now, names = {k: {} for k in ("control", "global", "master", "group")}, [], None, {}
    for line in open(path, encoding="utf-8", errors="replace"):
        line = line.split("//")[0]
        d = re.match(r"\s*#(define|include)\s+(\S+)\s*(\S*)", line)
        if d and d[1] == "include":
            raise ValueError(f"{os.path.basename(path)} is made of several files (#include), which this reader does not follow")
        if d:
            names[d[2]] = d[3]
            continue
        for k in sorted(names, key=len, reverse=True):                                # $KEYS before $KEY
            line = line.replace(k, names[k])
        for part in re.split(r"(<\w+>)", line):
            h = re.match(r"<(\w+)>", part)
            if h:
                now = h[1]
                if now == "region":
                    res.append({**lv["global"], **lv["master"], **lv["group"], "_": lv["control"].get("default_path", "")})
                elif now in lv:
                    lv[now] = {}
                    if now == "global":
                        lv["master"], lv["group"] = {}, {}
                    if now == "master":
                        lv["group"] = {}
            elif now:
                for k, v in OP.findall(part.strip()):
                    (res[-1] if now == "region" else lv.setdefault(now, {}))[k] = v.strip()
    out = []
    for r in res:
        if "sample" not in r or r.get("trigger", "attack") != "attack" or r["sample"].startswith("*"):
            continue
        key = r.get("key")
        num = lambda k, d: float(A.midi(r[k]) if re.match(r"^[a-gA-G]", r.get(k, "")) else r.get(k, d))
        c = num("pitch_keycenter", key or 60)
        f = posixpath.normpath(posixpath.join(home, (r["_"] + r["sample"]).replace("\\", "/")))
        if f.startswith(("../", "/")) or ":" in f:
            raise ValueError(f"{os.path.basename(path)} names a sample outside its library: {f}")
        out.append({"file": f, "lo": num("lokey", key or 0), "hi": num("hikey", key or 127), "key": c, "vlo": num("lovel", 0), "vhi": num("hivel", 127),
                    "seq": (int(num("seq_length", 1)), int(num("seq_position", 1))), "rnd": (num("lorand", 0), num("hirand", 1)), "tune": num("tune", 0) + 100 * num("transpose", 0), "release": num("ampeg_release", .3), "sw": r.get("sw_last")})
    first = min((r["sw"] for r in out if r["sw"]), default=None)
    return [r for r in out if r["sw"] in (None, first)]


def measure(x, sr, key, pitched=True):
    """Start (10 % and 50 % of the peak), loudness of the loudest 400 ms and how far the pitch is off, in cents."""
    m = A.two(x).mean(1)
    h = max(1, sr // 1000)
    e = np.sqrt((m[:len(m) // h * h].reshape(-1, h) ** 2).mean(1))
    e = np.convolve(e, np.ones(5) / 5, "same")
    on = int(np.argmax(e > (e[:3000].max() + 1e-12) * .03))
    near = e[on:on + 450].max()                                                       # slow swells: what counts is when the note is there, not when it is loudest
    r = {"on": on * h, "half": (on + int(np.argmax(e[on:] > near * .5))) * h, "s": round(len(m) / sr, 2)}
    a = r["on"]
    q = A.db(e + 1e-9)
    alive = len(q) - int(np.argmax(q[::-1] > -96))                                     # before the digital silence at the end
    k, w = on + int((alive - on) * .68), max(60, int((alive - on) * .17))
    z = m[k * h:(k + w) * h]
    r["clean"], r["end"] = 90.0, len(m)
    if len(z) > 2048:
        P = np.mean([np.abs(np.fft.rfft(z[i:i + 2048] * np.hanning(2048))) ** 2 for i in range(0, len(z) - 2047, 1024)], 0)[8:360] + 1e-20
        if np.exp(np.log(P).mean()) / P.mean() > .12:                                  # flat like hiss, no tone left in it
            floor = float(np.median(q[k:k + w]))
            over = np.flatnonzero(q[on:alive] > floor + 6)
            r["clean"], r["end"] = round(float(q[on:].max()) - floor, 1), (on + int(over[-1]) if len(over) else alive) * h
    r["loud"] = round(A.loudness(A.resample(A.two(x)[a:a + 2 * sr], sr, SR) if sr != SR else A.two(x)[a:a + 2 * sr])["M"], 2)
    r["cents"] = 0.0
    if pitched:
        i = r["half"] + int(.06 * sr)
        z = m[i:i + int(.8 * sr)]
        f0 = A.hz(key)
        if len(z) > 6 * sr / f0:
            z = (z - z.mean()) * np.hanning(len(z))
            n = 4 * A.smooth_size(len(z))
            F = np.abs(np.fft.rfft(z, n))
            lag = np.fft.irfft(F ** 2, n)[:int(6 * sr / f0)]
            best = None
            for k in (4, 2, 1):                                                       # the fourth period tells it four times finer
                c = k * sr / f0 if best is None else best * k * sr / f0
                w = c * (2 ** (70 / 1200) - 1)
                j = np.arange(max(1, int(c - w)), min(len(lag) - 1, int(c + w) + 2))
                if len(j) < 3:
                    continue
                p = j[np.argmax(lag[j])]
                if lag[p] < .35 * lag[0] or p in (j[0], j[-1]):
                    continue
                y0, y1, y2 = lag[p - 1], lag[p], lag[p + 1]
                best = (p + .5 * (y0 - y2) / (y0 - 2 * y1 + y2 + 1e-12)) / (k * sr / f0)
                break
            if best:
                r["cents"] = round(float(np.clip(-1200 * math.log2(best), -60, 60)), 1)
    return r


def extend(x, n):
    """Hold a note longer than it was recorded: a stretch from its own middle follows its end, in phase and equally loud."""
    if len(x) >= n:
        return x[:n]
    w, e, s0, span = int(.12 * SR), int(len(x) * .82), int(len(x) * .40), int(.02 * SR)
    if s0 - w - span < 0 or e - s0 < w * 2:
        return x
    m = x.mean(1)
    end, field = m[e - w:e], m[s0 - w - span:s0 + span]
    c = np.correlate(field, end, "valid") / np.sqrt(np.convolve(field ** 2, np.ones(w), "valid") + 1e-12)
    s = s0 - span + int(np.argmax(c))
    seg = x[s - w:e] * math.sqrt((end ** 2).mean() / ((m[s - w:s] ** 2).mean() + 1e-12))
    out, u = [x[:e - w]], ((np.arange(w) + .5) / w)[:, None]
    have, last = e - w, x[e - w:e]
    while have < n:
        out += [last * (1 - u) + seg[:w] * u, seg[w:-w]]
        have += len(seg) - w
        last = seg[-w:]
    return np.concatenate(out + [last])[:n]


class Player:
    """fn(midi, seconds, loudness 0-1, rng, slur) -> stereo; .lead = samples by which it has to start earlier."""
    many = False
    sampled = True

    def __init__(self, name, folder):
        parts, self.kind, self.fx = BANK[name][:3]
        self.name, self.folder, self.lead, self.formant = name, folder, 0, []
        self.parts = [(lo, hi, os.path.join(folder, lib), regions(os.path.join(folder, lib, sfz), posixpath.dirname(sfz))) for lo, hi, lib, sfz in parts]
        self.book = os.path.join(folder, "_measured.json")
        self.known = json.load(open(self.book, encoding="utf-8")) if os.path.exists(self.book) else {}
        self.raw, self.turn, self.made = {}, {}, {}

    def choose(self, m, vel, rng=None):
        """All samples that could play this note at this loudness."""
        part = next((p for p in self.parts if p[0] <= m <= p[1]), min(self.parts, key=lambda p: min(abs(m - p[0]), abs(m - p[1]))))
        d = min(max(r["lo"] - m, m - r["hi"], 0) for r in part[3])
        near = [r for r in part[3] if max(r["lo"] - m, m - r["hi"], 0) == d]
        v = min(127, max(1, vel * 127))
        rs = [r for r in near if r["vlo"] <= v <= r["vhi"]] or [min(near, key=lambda r: min(abs(r["vlo"] - v), abs(r["vhi"] - v)))]
        return part[2], rs

    def load(self, base, r):
        p = os.path.join(base, r["file"])
        if p not in self.raw:
            if not os.path.exists(p):
                raise FileNotFoundError(f"sample missing for {self.name}: {r['file']}. Fetch it: sound_fetch.py bank --score SCORE --to {self.folder}")
            x, sr, _ = A.read(p)
            k = os.path.relpath(p, self.folder).replace("\\", "/")
            if k not in self.known:
                self.known[k] = measure(x, sr, r["key"])
                self.dirty = True
            tune = next((c for n, c in TUNE.items() if n in k), None)
            self.raw[p] = (A.two(x) if x.ndim > 1 and x.shape[1] > 1 else np.repeat(A.two(x), 2, 1), sr, self.known[k] if tune is None else {**self.known[k], "cents": tune})
        return self.raw[p]

    def save(self):
        if getattr(self, "dirty", False):
            old = json.load(open(self.book, encoding="utf-8")) if os.path.exists(self.book) else {}
            json.dump({**old, **self.known}, open(self.book, "w", encoding="utf-8"), indent=0, sort_keys=True)

    def __call__(self, m, dur, vel, rng, slur=False):
        base, rs = self.choose(m, vel)
        k = (m, tuple(r["file"] for r in rs))
        self.turn[k] = self.turn.get(k, int(rng.integers(8))) + 1
        rs = sorted(rs, key=lambda q: (q["seq"][1], q["rnd"][0], q["file"]))
        x, sr, q = self.load(base, rs[self.turn[k] % len(rs)])                           # takes in turn, never the same twice
        r = rs[self.turn[k] % len(rs)]
        if q["clean"] < 34 and self.kind != "long":                                      # a hissing soft layer: take the cleanest one of this key
            near = [z for z in self.choose(m, .97)[1] + self.choose(m, .75)[1] if os.path.exists(os.path.join(base, z["file"]))]
            for z in near:
                x2, sr2, q2 = self.load(base, z)
                if q2["clean"] > q["clean"] + 4:
                    r, x, sr, q = z, x2, sr2, q2
        key = (r["file"], m)
        if key not in self.made:
            a = max(0, q["on"] - int(.004 * sr))
            step = 2 ** ((m - r["key"] - (q["cents"] - 0) / 100) / 12) * sr / SR             # source samples per output sample
            f = Fraction(step).limit_denominator(320)
            z = x[a:a + int(14 * SR * step) + 1]
            if self.kind != "long" and q["end"] - a > .15 * sr:
                k0, w = q["end"] - a, int(.25 * sr)
                z = z[:k0 + w] * np.interp(np.arange(min(len(z), k0 + w)), [k0 - w, k0 + w], [1, 0])[:, None]
            y = A.repitch(z, f.numerator, f.denominator)
            y, half = y * A.undb(-20 - q["loud"]), int((q["half"] - a) / step)
            late = half - int(.12 * SR)
            if late > 0:                                                                # a player who swells in slowly is cut to a normal start
                y, half = A.fade(y[late:], .05, 0), half - late
            self.made[key] = (y, half)
        y, half = self.made[key]
        if self.kind == "short" or dur is None:
            y, self.lead = y.copy(), half
            y = A.fade(y, 0, .05) if len(y) > SR // 10 else y
        else:
            rel = {"long": .16, "struck": .22}[self.kind]
            skip = int(half * .8) if slur and self.kind == "long" else 0
            self.lead = int(.03 * SR) if skip else min(half, int(.16 * SR))
            n = int((dur + .02) * SR) + self.lead
            y = y[skip:]
            y = extend(y, n + int(rel * 4 * SR)) if self.kind == "long" else y[:n + int(rel * 4 * SR)]
            y = y.copy()
            if len(y) > n:
                y[n:] *= np.exp(-np.arange(len(y) - n) / (SR * rel))[:, None]
            if skip:
                y = A.fade(y, .05, .01)
        return y * vel ** 1.5


def drum_files(name):
    """Sample files of a drum inside its library, layer by layer."""
    return [[f"{DRUMS[name]['dir']}/{f}.wav" for f in la.split()] for la in DRUMS[name]["takes"]]


def drum_layer(name, vel):
    """Which layer a loudness 0-1 plays. The borders lie between the marks o .38, x .74 and X 1 of a score, so that small differences of a player never jump over one."""
    return min(len(DRUMS[name]["takes"]) - 1, int(vel >= .55) + int(vel >= .87))


def drums_ready(bank):
    """Drums whose every take is in the bank."""
    return [n for n, d in DRUMS.items() if bank and all(os.path.exists(os.path.join(bank, d["lib"], f)) for la in drum_files(n) for f in la)]


def blow(x, sr, cut):
    """A take at 48 kHz without rumble, and the sample where the blow itself rises (not the first rustle)."""
    y = A.resample(A.two(x), sr, SR)
    y = A.eq(y, [["hp", cut]]) if cut else y
    y = np.concatenate([np.zeros((1024, y.shape[1])), y])
    w = np.hanning(98)[1:-1]
    e = np.sqrt(np.convolve((y ** 2).mean(1), w / w.sum(), "same") + 1e-16)
    on = int(np.argmax(e > .1 * e.max()))
    return y, on + int(np.argmax(e[on:] > .2 * e[on:on + int(.08 * SR)].max()))


def later(a, i, b, j, most=240, n=12000):
    """By how many samples the start j of take b has to move so that both waves run together (skins and boxes: same tone in every take); 0 when they are too different to tell."""
    u, v = a[i - most:i + n].mean(1), b[j - most:j + n].mean(1)
    k = min(len(u), len(v))
    r = np.fft.irfft(np.conj(np.fft.rfft(u[:k], 2 * k)) * np.fft.rfft(v[:k], 2 * k))
    r = np.concatenate([r[-most:], r[:most + 1]]) / math.sqrt((u[:k] ** 2).sum() * (v[:k] ** 2).sum() + 1e-20)
    return int(np.argmax(r)) - most if r.max() > .75 else 0


def ready_hit(y, s, lu):
    """Cut a take: the blow after DRUM_LEAD samples, the tail out of the noise, loudness lu."""
    y, h = y[s - DRUM_LEAD:], SR // 50
    q = 10 * np.log10((y[:len(y) // h * h] ** 2).mean(1).reshape(-1, h).mean(1) + 1e-16)
    loud = np.flatnonzero(q > min(q.max() - 12, max(q.max() - 60, np.median(q[-5:]) + 6)))
    y = A.fade(y[:(int(loud[-1]) + 3) * h], .0015, .04)
    return y * A.undb(lu - A.loudness(y)["M"])


def drum(name, vel, k, bank):
    """One recorded hit: 48 kHz, (samples, 2), or None when the drum has no recording or was not fetched. Take k of the layer that vel plays: count k up per drum and layer and no take comes twice in a row."""
    if name not in DRUMS or not bank:
        return None
    key, d = (os.path.abspath(bank), name), DRUMS[name]
    if key not in HITS:
        if name not in drums_ready(bank):
            return None
        raw = [[blow(*A.read(os.path.join(bank, d["lib"], f))[:2], d["cut"]) for f in la] for la in drum_files(name)]
        ref, HITS[key] = raw[-1][0], []
        for la in raw:
            first = (la[0][0], la[0][1] + later(*ref, *la[0]))
            HITS[key].append([ready_hit(y, s + (later(*ref, y, s) or later(*first, y, s)), d["lu"]) for y, s in la])
    la = HITS[key][drum_layer(name, vel)]
    return la[int(k) % len(la)] * float(vel) ** 1.3


def available(folder):
    return [n for n, v in BANK.items() if folder and all(os.path.exists(os.path.join(folder, lib, sfz)) for _, _, lib, sfz in v[0])]


def main(list=False, measure=None, names=None):
    if list:
        return {"ok": True, "libraries": {k: f"{v[0]}@{v[1][:10]} {v[2]}" for k, v in LIBS.items()}, "instruments": {k: f"{v[0][0][0]}-{v[0][-1][1]} (recorded {v[3]['low']}-{v[3]['high']}" + "".join(f", hole {a}-{b}" for a, b in v[3]["holes"]) + f") {v[1]}: " + ", ".join(p[3].split("/")[-1] for p in v[0]) for k, v in BANK.items()},
                "drums": {k: f"{len(v['takes'])} layers, {sum(len(q.split()) for q in v['takes'])} takes, {v['what']}: {v['lib']}/{v['dir']}" for k, v in DRUMS.items()}}
    done = {}
    for n in names or available(measure):
        p = Player(n, measure)
        for _, _, base, rs in p.parts:
            for r in rs:
                if os.path.exists(os.path.join(base, r["file"])):
                    q = p.load(base, r)[2]
                    done.setdefault(n, []).append((q["half"] / 48, q["cents"], q["loud"], q["s"]))
                    p.raw.clear()
        p.save()
    return {"ok": True, "measured": {n: {"samples": len(v), "speaks_after_ms": [round(min(a[0] for a in v)), round(max(a[0] for a in v))], "off_by_cents": [min(a[1] for a in v), max(a[1] for a in v)], "loudness": [min(a[2] for a in v), max(a[2] for a in v)], "shortest_s": min(a[3] for a in v)} for n, v in done.items()}}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--list", action="store_true")
    p.add_argument("--measure", default="")
    p.add_argument("names", nargs="*")
    A.cli(main, p)
