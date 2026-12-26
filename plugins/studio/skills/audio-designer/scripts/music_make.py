"""Render game music from a written score: chords, melodies, rhythms -> checked, played by our instruments, mixed, cut into seamless loops and layers.

  python music_make.py score.json --out DIR [--bank BANK_DIR] [--picture] [--web] [--replace NAME]
  python music_make.py score.json --check          reads the score and renders nothing
  python music_make.py score.json --print          the same, and before it every bar: chord, and what each part plays, the automatic parts too
  python music_make.py --instruments               what can play, with its range
With --bank the instruments that were fetched by sound_fetch.py play as real recordings (CC0), the others as synthesis: draft without, finish with it.

Score (JSON): {"name", "bpm", "meter": 4, "key": "D dorian", "seed": 1, "form": ["A", "A", "B"], "tracks": [TRACK, ...],
 "sections": {"A": {"bars": 4, "chords": "Dm9 | G7/B | Am7 D7 | Gmaj7"}},
 "swing": 0-0.33, "swing_step": .5 beat (.25 = sixteenths swing), "lufs": -20, "ceiling": -1.5 dBTP,
 "loop": true; false = a one-shot (stinger, jingle, intro, end piece): nothing is folded, it rings out, the manifest gives beat1_ms,
 "room": {"size": [16, 11, 7], "rt60": 1.6, "damp": .55} the hall of all tracks}
TRACK {"name", "inst", "role": lead counter harmony arp pad bass drums colour, "lu": loudness against the whole mix, "pan": -1 to 1, "spread": .25 pan by pitch,
 "room": dB of the hall (-14), "layer": name of the stem, "on": [0, 0] intensity where it starts and is full, "feel": 0-2.5 looseness in time, "gate": .97 of the written length,
 "side": 0-0.3 most width, "low_cut": Hz (default .7 of the lowest note played, 30-110; drums and basses 28, low_strings 45), "real": false = keep the synth,
 "fx": [["hp", 180], ["peak", 420, .8, -3], ...], "play": {"A": PART, "A@3": PART only where A is the 3rd item of the form, "*": PART for all others}}
PART is one of
  "D5:1 F5:.5 E5:.5 -:2 | r:4 | B3+D4:4"   melody: note:beats, r = rest, - = hold on, + = together; ! accent, ? soft; every bar must add up
  {"chords": "hold"}                       whole chords; also "strum", "arp" with "order": [0, 1, 2, 3, 2, 1], "step": .5 and "ring": 2.2 steps,
                                           "pulse" with "rhythm": "x..x" and "length": .8 of a step. All: "voices": 4, "range": ["D3", "D5"], an octave or more
  {"bass": "x..x..x."}                     root (or /bass) of the chord in that rhythm; "5" plays the fifth of the chord, "8" the octave; a note lasts to the next one,
                                           "length" = most beats of a note. "bass" and "chords" may stand in one part and then share "length"
  {"kick": "x...x...", "hat": "x.x.x.x."}  drums; X accent, x hit, o ghost
Rhythms: . nothing new, - holds the note before it (a bass note then ends with its last -). Bars are parted by |, few bars are repeated.
 A bar has 1, 2, 3, 4, 6 or 8 signs per beat (4/4: 4, 8, 12, 16, 24, 32; 3/4: 3, 6, 9, 12, 18, 24) or one sign for several whole beats (4/4: 1, 2).
Writes NAME.wav (the loop, tails folded into the start), NAME_<layer>.wav stems of the same length that add up to it, NAME_Tail.wav (what rings on when the loop
is left at its end; not for a one-shot), manifest.json; --web adds NAME_Web.wav and stems with 100 ms in front of beat 1, for players that swallow the first samples.
A piece whose state in the manifest is "approved" is not written over without --replace NAME.
Exit code: 0 written, 1 the score is wrong, 2 written with warnings that need an answer.
"""
import argparse
import copy
import json
import math
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aud as A  # noqa: E402
import sampler as S  # noqa: E402
from sfx_make import effects, sha  # noqa: E402

VERSION = 2
SR = A.SR
ROLE = {"lead": -4, "counter": -10, "harmony": -8, "arp": -9, "pad": -13, "bass": -9, "drums": -9, "colour": -17}      # loudness of a part against the whole mix, LU: where a mix starts
SIDE = {"lead": .03, "counter": .08, "harmony": .12, "arp": .12, "pad": .30, "bass": .01, "drums": .10, "colour": .25}      # most energy at the sides against the middle: recordings are often far wider
CHORD = {"": [0, 4, 7], "maj": [0, 4, 7], "m": [0, 3, 7], "5": [0, 7], "6": [0, 4, 7, 9], "m6": [0, 3, 7, 9], "7": [0, 4, 7, 10], "maj7": [0, 4, 7, 11], "m7": [0, 3, 7, 10], "mmaj7": [0, 3, 7, 11], "9": [0, 4, 7, 10, 14], "maj9": [0, 4, 7, 11, 14],
         "m9": [0, 3, 7, 10, 14], "add9": [0, 4, 7, 14], "madd9": [0, 3, 7, 14], "69": [0, 4, 7, 9, 14], "11": [0, 7, 10, 14, 17], "m11": [0, 3, 7, 10, 14, 17], "13": [0, 4, 10, 14, 21], "maj7#11": [0, 4, 7, 11, 18], "sus2": [0, 2, 7], "sus4": [0, 5, 7],
         "7sus4": [0, 5, 7, 10], "9sus4": [0, 5, 7, 10, 14], "dim": [0, 3, 6], "dim7": [0, 3, 6, 9], "m7b5": [0, 3, 6, 10], "aug": [0, 4, 8], "7b9": [0, 4, 7, 10, 13], "7#9": [0, 4, 7, 10, 15], "7#5": [0, 4, 8, 10]}
MODE = {"major": [0, 2, 4, 5, 7, 9, 11], "ionian": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10], "aeolian": [0, 2, 3, 5, 7, 8, 10], "dorian": [0, 2, 3, 5, 7, 9, 10], "phrygian": [0, 1, 3, 5, 7, 8, 10], "lydian": [0, 2, 4, 6, 7, 9, 11],
        "mixolydian": [0, 2, 4, 5, 7, 9, 10], "locrian": [0, 1, 3, 5, 6, 8, 10], "harmonic": [0, 2, 3, 5, 7, 8, 11], "melodic": [0, 2, 3, 5, 7, 9, 11], "pentatonic": [0, 2, 4, 7, 9], "blues": [0, 3, 5, 6, 7, 10], "chromatic": list(range(12))}


def root(s):
    m = re.match(r"([A-G])([#b]*)", s)
    if not m:
        raise ValueError(f"no note name in '{s}'")
    return int(A.midi(m[1] + m[2] + "4")) % 12, s[m.end():]


def chord(s):
    """'Dm9/F' -> root, intervals, bass."""
    s, _, b = s.partition("/") if "/" in s and s[-1] not in "9" else (s, "", "")
    r, q = root(s)
    if q not in CHORD:
        raise ValueError(f"unknown chord '{s}': use one of {', '.join(k or 'major' for k in CHORD)}")
    return r, CHORD[q], root(b)[0] if b else r


def grid(text, bars, meter):
    """'Dm9 | G7 . C .' -> [(beat, beats, chord)]; the slots of a bar share it evenly, '.' keeps the chord."""
    b = [q.split() for q in text.split("|") if q.strip()]
    if bars % len(b):
        raise ValueError(f"{len(b)} bars of chords do not fit into a section of {bars}")
    ev = []
    for i in range(bars):
        row = b[i % len(b)]
        for j, c in enumerate(row):
            if c in ".-":
                if ev:
                    ev[-1][1] += meter / len(row)
            else:
                ev.append([i * meter + j * meter / len(row), meter / len(row), chord(c), c])
    return ev


TOK = re.compile(r"^(r|-|[A-G][#b]*-?\d)(?:\+[A-G][#b]*-?\d)*:([\d.]+)([!?]?)$")


def melody(text, bars, meter, where):
    """Notes -> [(beat, beats, midi, loudness 0-1)]. Every bar is counted."""
    b = [q.split() for q in text.split("|") if q.strip()]
    if bars % len(b):
        raise ValueError(f"{where}: {len(b)} bars written, the section has {bars}")
    ev, last = [], None
    for i in range(bars):
        t = 0.0
        for tok in b[i % len(b)]:
            m = TOK.match(tok)
            if not m:
                raise ValueError(f"{where}, bar {i + 1}: cannot read '{tok}'. Write note:beats, for example F#4:1.5")
            d = float(m[2])
            head = tok.split(":")[0]
            if head == "-":
                for e in last or []:
                    e[1] += d
            elif head == "r":
                last = None
            else:
                last = [[i * meter + t, d, A.midi(p), {"!": .95, "?": .5}.get(m[3], .74)] for p in head.split("+")]
                ev += last
            t += d
        if abs(t - meter) > .02:
            raise ValueError(f"{where}, bar {i % len(b) + 1} has {t:g} beats, not {meter}: {' '.join(b[i % len(b)])}")
    return ev


def rhythm(text, bars, meter, where, signs="Xxo"):
    """'x..x-' -> [(beat, step, sign, steps held on)]."""
    b = [q.strip().replace(" ", "") for q in text.split("|") if q.strip()]
    if not b:
        raise ValueError(f"{where}: the rhythm is empty")
    if bars % len(b):
        raise ValueError(f"{where}: {len(b)} bars of rhythm do not fit into {bars}")
    for i, q in enumerate(b):
        n = len(q) / meter                                                      # signs per beat, or beats per sign
        if not any(abs(n - k) < 1e-6 for k in (1, 2, 3, 4, 6, 8)) and abs(1 / n - round(1 / n)) > 1e-6:
            raise ValueError(f"{where}, bar {i + 1}: '{q}' has {len(q)} signs. A bar of {meter:g} beats takes {', '.join(f'{k * meter:g}' for k in (1, 2, 3, 4, 6, 8) if k * meter % 1 == 0)}")
        if set(q) - set(signs + ".-"):
            raise ValueError(f"{where}, bar {i + 1}: cannot read '{''.join(sorted(set(q) - set(signs + '.-')))}' in '{q}'. Signs: {' '.join(signs)} . -")
    ev, on = [], False
    for i in range(bars):
        row = b[i % len(b)]
        st = meter / len(row)
        for j, c in enumerate(row):
            if c == "-":
                if not on:
                    raise ValueError(f"{where}, bar {i + 1}: '-' in '{row}' has no note before it to hold. Write . for silence")
                ev[-1][3] += st / ev[-1][1]
            elif c != ".":
                ev.append([i * meter + j * st, st, c, 0])
            on = c != "."
    return ev


def half(meter):
    """The second strong beat of a bar: 4/4 beat 3, 6/8 the fourth eighth; a bar of 3 has none."""
    return meter / 2 if meter % 2 == 0 else None


def fifth(c, base, lo):
    """The fifth that the chord has (perfect, else diminished, else augmented), next to its bass note."""
    d = (c[0] + next((v for v in (7, 6, 8) if v in c[1]), 7) - base) % 12
    return base + (d - 12 if d > 7 and base + d - 12 >= lo else d)


def core(ch, k):
    """The notes of a chord that k voices have to bring."""
    r, iv, _ = ch
    pcs = [(r + v) % 12 for v in iv]
    if len(pcs) > k:                                                          # the fifth goes first, then the root (the bass has it)
        drop = [(r + 7) % 12, r]
        pcs = [p for p in pcs if p not in drop[:len(pcs) - k]][:k]
    return pcs


def voicing(ch, prev, lo, hi, k):
    """Notes of a chord inside a range that move least from the last chord and stay clear at the bottom."""
    pcs = core(ch, k)
    pool = [m for m in range(int(lo), int(hi) + 1) if m % 12 in pcs]
    best, cost = None, 1e9
    import itertools
    for c in itertools.combinations(pool, min(k, len(pool))):
        if len({m % 12 for m in c}) < min(len(set(pcs)), k):
            continue
        gaps = np.diff(c)
        q = sum(max(0, 5 - g) * 1.5 for g, m in zip(gaps, c) if m < 52) + sum(g == 1 for g in gaps) * 3 + sum(max(0, g - 9) for g in gaps) + abs(np.mean(c) - (lo + hi) / 2) * .15
        if prev:
            q += sum(min(abs(m - p) for p in prev) for m in c) + abs(c[-1] - prev[-1]) * .7
        if q < cost:
            best, cost = c, q
    return list(best or pool[:k])


# ---------------------------------------------------------------- instruments: fn(midi, seconds, loudness 0-1, rng) -> mono or stereo with its tail
def _tail(x):
    e = np.abs(A.two(x)).max(1)
    on = np.flatnonzero(e > max(e.max(), 1e-9) * 3e-4)
    return A.fade(x[:on[-1] + 200] if len(on) else x[:10], 0, .01)


def struck(ratios, amps, t60, bright, knock=0.0, knock_hz=(900, 5000), pairs=0.0, damp=0.0, spread=0.0, bend=0.0):
    """Bars, strings, tines: partials with their own ring time; louder = brighter."""
    def play(m, dur, vel, rng):
        f0 = A.hz(m)
        r, a = np.array(ratios(f0) if callable(ratios) else ratios, float), np.array(amps(f0) if callable(amps) else amps, float)
        f = f0 * r
        a = a * np.exp(-f / (bright * (.35 + 1.3 * vel ** 1.4)))
        T = t60(f0) * np.minimum(1, (f0 / f) ** (.55 + damp))
        n = int(SR * min(T.max() * 1.15 + .02, 12, dur + .45 if dur is not None else 12))
        if pairs:
            f, a, T = np.concatenate([f * (1 - pairs), f * (1 + pairs)]), np.concatenate([a, a * .8]) * .55, np.concatenate([T, T * 1.6])
        x = A.modes(n, f, a, T, phase=rng.uniform(-.5, .5, len(f)), bend=bend)
        k = int(.0008 * SR)
        x[:k] *= np.linspace(0, 1, k)
        if knock:
            z = A.noise(int(.03 * SR), rng, -3, *knock_hz) * A.pulse(int(.03 * SR), .0004, .02)
            A.lay(x, 0, z * knock * vel * np.abs(x).max() * .3)
        if dur is not None:                                                     # the damper falls
            i = int(dur * SR)
            if i < n:
                x[i:] *= np.exp(-np.arange(n - i) / (SR * .07))
        return x * vel ** 1.5
    return play


def string_amps(p, slope=1.0):
    return lambda f0: np.abs(np.sin(np.arange(1, max(4, int(9000 / f0))) * math.pi * p)) / np.arange(1, max(4, int(9000 / f0))) ** slope


def string_ratios(b):
    return lambda f0: (lambda n: n * np.sqrt(1 + b * n ** 2))(np.arange(1, max(4, int(9000 / f0))))


_tab = {}


def table(kind, f0, cut=None):
    """One cycle as 4096 points and their differences, nothing above 15 kHz, darkened above `cut` Hz."""
    k = max(1, int(15000 / f0))
    c = round(12 * math.log2(cut / f0)) if cut else 99                          # cut in semitones over the note: few different tables
    key = (kind, k if k < 24 else k // 8 * 8, c)
    if key not in _tab:
        n = np.arange(1, key[1] + 1)
        a = {"saw": 1 / n, "square": (n % 2) / n, "triangle": (n % 2) / n ** 2 * np.where(n % 4 == 1, 1, -1), "soft": 1 / n ** 1.8, "flute": np.where(n == 1, 1, .35 / n ** 1.5), "organ": np.isin(n, [1, 2, 3, 4, 6, 8]) / n ** .6}[kind]
        if cut:
            a = a / np.sqrt(1 + (n / 2 ** (c / 12)) ** 4)
        y = (a[:, None] * np.sin(n[:, None] * np.arange(4097)[None] / 4096 * 2 * math.pi)).sum(0).astype(np.float32)
        _tab[key] = (y[:-1], np.diff(y))
    return _tab[key]


def sustained(kind, voices=1, cents=6.0, attack=.02, release=.15, vib=(5.2, 0), cutoff=None, breath=0.0, width=.7, swell=0.0, formant=None):
    """Bowed, blown, sung or synth notes: detuned players, late vibrato, a tone that opens with loudness. cutoff = (dark Hz, bright Hz, seconds to close or 0)."""
    def play(m, dur, vel, rng):
        f0, dur = A.hz(m), max(dur or .2, .05)
        n = int((dur + release * 2.2) * SR)
        t = np.arange(n, dtype=np.float32) / SR
        y = np.zeros((n, 2), np.float32)
        if cutoff:
            lo, hi, d = cutoff
            top = lo + (hi - lo) * vel ** 1.5
            tabs = [table(kind, f0, lo * .7), table(kind, f0, top)]
            w = np.clip(t / (attack * 1.5), 0, 1) * (np.exp(-t / d) if d else 1)
        else:
            tabs, w = [table(kind, f0)], None
        for v in range(voices):
            c = (rng.normal(0, .35) + (v / max(1, voices - 1) * 2 - 1) * (voices > 1)) * cents
            if vib[1] or voices > 1:
                g = np.arange(0, n + 480, 480)                                  # pitch moves slowly: 100 values a second are enough
                q = g / SR
                c = c + (vib[1] * rng.uniform(.6, 1.3) * np.sin(2 * math.pi * vib[0] * rng.uniform(.88, 1.12) * q + rng.uniform(0, 6.28)) * np.clip((q - .18) / .35, 0, 1) if vib[1] else 0)
                c = c + np.interp(q, np.linspace(0, q[-1], 8), rng.normal(0, 1.2, 8)) if voices > 1 else c
                f = np.interp(np.arange(n), g, f0 * 2 ** (c / 1200))
                ph = np.cumsum(f) / SR + rng.uniform()
            else:
                ph = np.arange(n) * (f0 * 2 ** (c / 1200) / SR) + rng.uniform()
            ph = (ph % 1) * 4096
            i = ph.astype(np.int32)
            fr = (ph - i).astype(np.float32)
            i &= 4095
            x = tabs[0][0][i] + tabs[0][1][i] * fr
            if w is not None:
                x += w * (tabs[1][0][i] + tabs[1][1][i] * fr - x)
            late = int(rng.uniform(0, .018) * SR) if voices > 2 else 0
            p = (v / (voices - 1) * 2 - 1) * width if voices > 1 else 0
            y[late:, 0] += x[:n - late] * math.sqrt(.5 - p / 2)
            y[late:, 1] += x[:n - late] * math.sqrt(.5 + p / 2)
        y /= math.sqrt(voices)
        if breath:
            y += (A.noise(n, rng, -2, f0 * .8, min(9000, f0 * 6)) * breath * .12)[:, None].astype(np.float32)
        env = np.clip(t / attack, 0, 1) ** .8 * (1 - swell + swell * np.clip(t / max(dur * .6, .1), 0, 1)) * np.exp(-3.2 * np.maximum(t - dur, 0) / release)
        return y * env[:, None] * vel ** 1.2
    play.many = voices > 3
    play.formant = [["peak", f, q, g] for f, q, g in formant] + [["lp", 5200, .7]] if formant else []
    return play


def fm(ratio, index, decay, t60, tine=0.0):
    def play(m, dur, vel, rng):
        f0, T = A.hz(m), t60 * (440 / A.hz(m)) ** .35
        n = int(SR * min(T * 1.1, 9, dur + .5 if dur is not None else 9))
        t = np.arange(n) / SR
        w = 2 * math.pi * f0 * t
        x = np.sin(w + index * vel ** 1.3 * np.exp(-6.9 * t / decay) * np.sin(ratio * w)) * np.exp(-6.9 * t / T)
        x += tine * vel * np.sin(14 * w) * np.exp(-6.9 * t / .12) * (f0 * 14 < 16000)
        x[:48] *= np.linspace(0, 1, 48)
        if dur is not None and int(dur * SR) < n:
            i = int(dur * SR)
            x[i:] *= np.exp(-np.arange(n - i) / (SR * .09))
        return x * vel ** 1.4
    return play


def drum(name):
    """Kit and hand percussion, a new hit every time."""
    head = np.array([1, 1.593, 2.136, 2.296, 2.653, 2.918, 3.156, 3.501, 3.6, 4.06])

    def play(vel, rng):
        j = rng.uniform(.985, 1.015)
        if name in ("kick", "softkick", "taiko", "bigdrum", "tom", "lowtom", "frame"):
            f, T, fall, drop, click = {"kick": (52, .42, .035, 2.2, .5), "softkick": (56, .3, .03, 1.3, .12), "taiko": (72, 1.3, .06, .35, .3), "bigdrum": (43, 1.9, .08, .3, .2), "tom": (118, .55, .05, .35, .25), "lowtom": (84, .7, .05, .35, .25), "frame": (96, .7, .04, .2, .3)}[name]
            n = int(SR * T * 1.2)
            x = A.modes(n, f * j * head, np.array([1, .5, .34, .22, .2, .15, .12, .1, .08, .06]) * rng.uniform(.6, 1.3, 10) * (.25 if "kick" in name else .8) ** (head > 1), T / head ** .8, bend=drop, bend_t=fall)
            z = A.noise(n, rng, -3, 700, 6500) * A.pulse(n, .0004, .018 + .02 * (name in ("taiko", "bigdrum", "frame")))
            return (x + z * click * vel) * vel ** 1.3
        if name in ("snare", "brush", "rim", "clap"):
            n = int(SR * .4)
            if name == "clap":
                x = sum(np.roll(A.noise(n, rng, -1, 800, 7000) * A.pulse(n, .0004, d), int(o * SR)) for o, d in ((0, .03), (.011, .03), (.022, .03), (.031, .19)))
                return x * .5 * vel
            if name == "rim":
                return A.modes(n, np.array([480, 1720, 2900]) * j, [1, .7, .3], [.08, .05, .03]) * vel
            body = A.modes(n, np.array([186, 332, 470]) * j, [1, .55, .25], [.17, .12, .08], bend=.25, bend_t=.02) * (.2 if name == "brush" else .8)
            wire = A.noise(n, rng, 0, 1500, 11000) * A.pulse(n, .001 if name == "snare" else .012, (.2 if name == "snare" else .26) * rng.uniform(.9, 1.1))
            return (body + wire * .45) * vel ** 1.3
        if name in ("hat", "openhat", "ride", "crash", "tamb", "shaker"):
            T = {"hat": .055, "openhat": .42, "ride": 1.6, "crash": 2.6, "tamb": .16, "shaker": .09}[name]
            n = int(SR * T * 1.3) + 400
            if name in ("shaker", "tamb"):
                x = A.noise(n, rng, 1, 5200, 13500) * A.pulse(n, .014 if name == "shaker" else .001, T)
                return (x + (A.modes(n, rng.uniform(5200, 12000, 14), np.full(14, .12), np.full(14, T)) if name == "tamb" else 0)) * .4 * vel
            f = rng.uniform(.99, 1.01, 40) * np.geomspace(330 if name in ("ride", "crash") else 900, 14500, 40) * (1 + .13 * np.sin(np.arange(40) * 7.7))
            x = A.modes(n, f, rng.uniform(.3, 1, 40) * .1, np.full(40, T) * rng.uniform(.6, 1.1, 40)) + A.noise(n, rng, 1, 6500, 15000) * A.pulse(n, .0006 if name != "crash" else .004, T * .8) * .35
            if name == "ride":
                x += A.modes(n, [2900 * j, 4400 * j, 6100 * j], [.4, .2, .1], [.6, .4, .2]) * .5
            return A.eq(x, [["hp", {"hat": 6500, "openhat": 5500, "ride": 1500, "crash": 900}[name]]]) * vel ** 1.2
        raise ValueError(f"unknown drum '{name}': kick softkick snare brush rim clap hat openhat ride crash tom lowtom taiko bigdrum frame shaker tamb")
    return play


BARS, TUNED = [1, 2.756, 5.404, 8.933], [1, 3.95, 9.6, 17]
INST = {  # name: (player, lowest, highest, what it is for)
    "felt_piano": (struck(string_ratios(.0005), string_amps(.12, .8), lambda f: 9 * (220 / f) ** .55, 900, .5, (300, 2200), .00035), 33, 96, "calm, near, sad"),
    "piano": (struck(string_ratios(.0004), string_amps(.12, .55), lambda f: 11 * (220 / f) ** .55, 2600, .3, (900, 5000), .00035), 28, 100, "everything"),
    "e_piano": (fm(1, 1.6, 1.1, 3.6, .10), 36, 96, "warm, evening, shop"),
    "bell_fm": (fm(3.5, 2.2, 1.8, 5.0), 55, 100, "cold, magic"),
    "music_box": (struck([1, 6.27, 17.5], [1, .28, .06], lambda f: 2.6 * (880 / f) ** .4, 9000, .5, (3000, 9000), .0002), 60, 103, "childhood, uncanny"),
    "celesta": (struck(BARS, [1, .3, .1, .03], lambda f: 1.7 * (880 / f) ** .4, 7000, .3), 60, 108, "wonder"),
    "glock": (struck(BARS, [1, .5, .25, .1], lambda f: 2.4 * (1500 / f) ** .3, 14000, .4), 72, 108, "sparkle on top"),
    "vibes": (struck(TUNED, [1, .22, .05, .01], lambda f: 4.5 * (440 / f) ** .5, 5000, .15), 53, 89, "cool, night"),
    "marimba": (struck(TUNED, [1, .3, .08, .02], lambda f: .75 * (330 / f) ** .7, 4200, .35, (500, 3000)), 45, 96, "light, busy, puzzle"),
    "kalimba": (struck([1, 5.8, 13.2], [1, .18, .05], lambda f: 1.3 * (440 / f) ** .5, 5000, .6, (600, 4000)), 53, 93, "small, warm, handmade"),
    "harp": (struck(string_ratios(.00015), string_amps(.28, 1.0), lambda f: 3.4 * (330 / f) ** .5, 3800, .12), 31, 100, "arpeggios, dream"),
    "guitar": (struck(string_ratios(.0001), string_amps(.18, .9), lambda f: 2.6 * (220 / f) ** .5, 3000, .3, (400, 3500), damp=.15), 40, 84, "campfire, road"),
    "pluck": (struck(string_ratios(0), string_amps(.5, .8), lambda f: .55 * (330 / f) ** .3, 3500), 40, 100, "synthetic pulse"),
    "upright": (struck(string_ratios(.0002), string_amps(.22, 1.1), lambda f: 1.7 * (82 / f) ** .4, 900, .35, (200, 1800)), 28, 60, "bass: jazz, calm"),
    "pick_bass": (struck(string_ratios(.0001), string_amps(.12, .75), lambda f: 2.6 * (82 / f) ** .4, 2200, .4, (700, 4000)), 28, 62, "bass: rock"),
    "sub": (sustained("soft", 1, 0, .012, .06, cutoff=(90, 380, 0)), 24, 55, "bass: under synths"),
    "saw_bass": (sustained("saw", 2, 7, .006, .07, cutoff=(130, 2200, .22), width=.0), 24, 60, "bass: action"),
    "warm_pad": (sustained("saw", 6, 9, .55, .9, cutoff=(500, 1500, 0), width=.9), 36, 88, "bed, calm"),
    "dark_pad": (sustained("soft", 6, 12, .9, 1.4, cutoff=(220, 700, 0), width=.9), 28, 76, "bed, threat"),
    "strings": (sustained("saw", 8, 8, .14, .30, (5.6, 14), (1400, 5200, 0), .25, .8, .15, [(300, 1.2, 2.5), (1100, 1.4, -2), (2600, 1.2, 3)]), 36, 96, "emotion, size"),
    "short_strings": (sustained("saw", 8, 8, .012, .10, (5.6, 0), (900, 6000, .18), .3, .8, 0, [(300, 1.2, 2), (2600, 1.2, 3)]), 36, 96, "drive, chase"),
    "low_strings": (sustained("saw", 6, 7, .10, .28, (5.2, 10), (500, 2600, 0), .25, .5, .1, [(220, 1.2, 3)]), 28, 62, "weight, threat"),
    "brass": (sustained("saw", 4, 6, .055, .16, (5.0, 6), (500, 4200, .9), .1, .5, .25, [(500, 1.2, 2), (1300, 1.5, 2)]), 34, 79, "hero, power"),
    "horn": (sustained("soft", 3, 5, .09, .25, (5.0, 5), (450, 2000, 0), .1, .4, .2, [(450, 1.3, 3)]), 34, 77, "noble, far"),
    "choir": (sustained("saw", 8, 11, .30, .55, (5.3, 16), (700, 2600, 0), .5, .85, .1, [(650, 3, 8), (1080, 4, 5), (2650, 4, 3)]), 40, 84, "sacred, vast"),
    "flute": (sustained("flute", 1, 0, .05, .11, (5.1, 16), None, 1.1), 60, 96, "air, lonely"),
    "clarinet": (sustained("square", 1, 0, .035, .09, (5.0, 6), (600, 3000, 0), .25), 50, 89, "wry, warm"),
    "lead": (sustained("saw", 2, 6, .012, .12, (5.8, 12), (900, 5200, .7)), 48, 96, "synth tune"),
    "square_lead": (sustained("square", 1, 0, .004, .04, (6.0, 10)), 45, 100, "chip tune"),
    "tri_bass": (sustained("triangle", 1, 0, .003, .03), 28, 64, "chip bass"),
    "organ": (sustained("organ", 2, 3, .012, .06, (6.2, 4)), 36, 96, "church, haunted"),
}
GAIN, REAL, KIT = {}, {}, {"bank": "", "ready": []}                             # KIT: recorded drums that are in the bank
LONG, LEAD_IN = 16 * SR, 4800                                                    # room for the longest ring-out; what stands in front of a file for the web
DRUMS = "kick softkick snare brush rim clap hat openhat ride crash tom lowtom taiko bigdrum frame shaker tamb".split()
KEYS = {  # recordings that exist, as MIDI notes (first, last, ...); between and beyond them a neighbour is bent. Read from the .sfz files of the pinned commits in sampler.py
    "piano": (24, 103), "felt_piano": (24, 103), "harp": (28, 101), "strings": (30, 86), "low_strings": (30, 77), "cellos": (36, 77), "short_strings": (28, 86), "pizz": (28, 86), "tremolo": (28, 86), "violin": (55, 96),
    "upright": (28, 59), "flute": (60, 96), "oboe": (58, 89), "clarinet": (50, 89), "bassoon": (34, 75), "horn": (33, 60, 74, 77), "trumpet": (53, 84), "trombone": (34, 65), "brass": (29, 84), "short_brass": (34, 84),
    "glock": (67, 96), "marimba": (41, 96), "xylophone": (55, 96), "tubular_bells": (60, 77), "timpani": (42, 54), "timpani_roll": (42, 54), "organ": (36, 96), "vibes": (53, 88), "kalimba": (59, 83), "hand_chimes": (60, 96), "e_piano": (24, 108)}


def bent(name, m):
    """Semitones by which the nearest recording is bent to give this note."""
    k = KEYS.get(name, (0, 127))
    return 0 if any(a <= m <= b for a, b in zip(k[::2], k[1::2])) else int(min((m - q for q in k), key=abs))


def says(m, flat=False):
    """MIDI number -> C#4."""
    return ("C Db D Eb E F Gb G Ab A Bb B" if flat else "C C# D D# E F F# G G# A A# B").split()[int(m) % 12] + str(int(m) // 12 - 1)


def reach(name):
    """Lowest and highest note of an instrument, synthetic or recorded."""
    if name in INST:
        return INST[name][1:3]
    if name in S.BANK:
        return S.BANK[name][0][0][0], S.BANK[name][0][-1][1]
    raise ValueError(f"no instrument '{name}': {', '.join(INST)}, drums; only as recordings (--bank): {', '.join(k for k in S.BANK if k not in INST)}")


DRAFT = {"cellos": "low_strings", "violin": "strings", "pizz": "pluck", "tremolo": "strings", "oboe": "clarinet", "bassoon": "clarinet", "trumpet": "brass", "trombone": "brass", "short_brass": "brass", "xylophone": "marimba", "tubular_bells": "bell_fm",
         "hand_chimes": "glock", "timpani": "upright", "timpani_roll": "sub"}                                       # who stands in while the recording is not fetched


def voice(name):
    """The player: a recording when it was fetched, else synthesis."""
    return REAL[name] if name in REAL else INST[DRAFT.get(name, name) if name not in INST else name][0]


def level(name):
    """Every instrument starts equally loud: gain that brings a middle note to -20 LUFS (loudest 400 ms)."""
    if name in REAL:
        return 1.0
    name = name if name in INST else DRAFT[name]
    if name not in GAIN:
        p, lo, hi, _ = INST[name]
        x = p((lo + hi) // 2, 1.0, .74, np.random.default_rng(1))
        GAIN[name] = float(A.undb(-20 - A.loudness(x)["M"]))
    return GAIN[name]


# ---------------------------------------------------------------- score
def read_score(s):
    """Score -> events per track in beats, warnings."""
    meter, secs, form = float(s.get("meter", 4)), s["sections"], s["form"]
    for k in form:
        if k not in secs:
            raise ValueError(f"form names section {k}, sections has {', '.join(secs)}")
    r, mode = root(s["key"])
    mode = mode.strip() or "major"
    scale = {(r + v) % 12 for v in MODE[mode]}
    warn, tracks, at, starts, line = [], [], 0.0, [], []
    for k in form:
        starts.append((k, at))
        at += secs[k]["bars"] * meter
    harmony = [[b + a, d, c, n] for k, a in starts for b, d, c, n in grid(secs[k]["chords"], secs[k]["bars"], meter)]
    for k in ("fx", "bus", "master"):
        if s.get(k):
            raise ValueError(f"the score has no '{k}' of its own, the layers have to add up to the mix: write \"fx\" on the tracks")
    if set(s.get("room", {})) - {"size", "rt60", "damp"}:
        raise ValueError(f"room of the score takes size, rt60, damp, not {', '.join(set(s['room']) - {'size', 'rt60', 'damp'})}")
    bar = lambda b: int((b + 1e-6) // meter) + 1
    for tr in s["tracks"]:
        ev, hits, prev, poor = [], [], None, {}
        check_fx(tr.get("fx", []), tr["name"])
        for k in tr["play"]:
            q, _, i = k.partition("@")
            if k != "*" and q not in secs or i and not i.isdigit():
                raise ValueError(f"{tr['name']}: play names '{k}', the sections are {', '.join(secs)} (or * for all, A@3 for the 3rd item of the form)")
            if i and not (0 < int(i) <= len(form) and form[int(i) - 1] == q):
                warn.append({"code": "never", "track": tr["name"], "what": f"'{k}' never plays: item {i} of the form is {form[int(i) - 1] if 0 < int(i) <= len(form) else 'not there'}", "fix": f"count the items of the form {' '.join(form)}"})
        lo, hi = reach(tr["inst"]) if tr["inst"] != "drums" else (0, 127)
        for i, (k, a) in enumerate(starts):
            part = tr["play"].get(f"{k}@{i + 1}", tr["play"].get(k, tr["play"].get("*")))
            if not part:
                continue
            bars, where = secs[k]["bars"], f"{tr['name']} in {k}"
            ch = [e for e in harmony if a - 1e-6 <= e[0] < a + bars * meter - 1e-6]
            if isinstance(part, str):
                ev += [[a + b, d, m, v] for b, d, m, v in melody(part, bars, meter, where)]
                continue
            if "chords" in part:
                kv = int(part.get("voices", 4))
                rng_ = [A.midi(q) for q in part.get("range", [max(lo, 50), min(hi, 74)])]
                for b, d, c, called in ch:
                    v = prev = voicing(c, prev, *rng_, kv)
                    lost = [p for p in core(c, kv) if p not in {m % 12 for m in v}]
                    if lost:
                        poor[called] = f"{called} in {k} without {' '.join(says(p, 'b' in s['key'])[:-2] for p in lost)}"
                    style = part["chords"]
                    if style == "hold":
                        ev += [[b, d, m, .66] for m in v]
                    elif style == "strum":
                        ev += [[b + j * .045, d - j * .045, m, .7] for j, m in enumerate(v)]
                    elif style == "arp":
                        st, order = float(part.get("step", .5)), part.get("order", [0, 1, 2, 3, 2, 1])
                        ev += [[b + j * st, st * float(part.get("ring", 2.2)), v[order[(int(round((b - a) / st)) + j) % len(order)] % len(v)] + 12 * (order[(int(round((b - a) / st)) + j) % len(order)] // len(v)), .72 if abs((b + j * st) % meter) < .01 else .58] for j in range(int(round(d / st)))]
                    elif style == "pulse":
                        for q, st, sg, on in rhythm(part["rhythm"], bars, meter, where):
                            if b - 1e-6 <= a + q < b + d - 1e-6:
                                ev += [[a + q, st * (on + float(part.get("length", .8))), m, {"X": .9, "x": .68, "o": .42}.get(sg, .68)] for m in v]
                    else:
                        raise ValueError(f"{where}: chords must be hold, pulse, arp or strum")
            if "bass" in part:
                hit = rhythm(part["bass"], bars, meter, where, "Xxo58")
                for j, (q, st, sg, on) in enumerate(hit):
                    c = next(e for e in reversed(ch) if e[0] <= a + q + 1e-6)
                    base = c[2][2] + 12 * math.ceil((max(lo, 28) - c[2][2]) / 12)
                    m = fifth(c[2], base, max(lo, 28)) if sg == "5" else base + 12 * (sg == "8")
                    nxt = hit[j + 1][0] if j + 1 < len(hit) else bars * meter
                    ev.append([a + q, min(nxt - q, st * (on + 1) if on else 99, float(part.get("length", 99))), m, {"X": .92, "o": .45}.get(sg, .75)])
            for d_, pat in part.items():
                if d_ in ("chords", "bass", "rhythm", "voices", "range", "step", "order", "ring", "length"):
                    continue
                if tr["inst"] != "drums":
                    raise ValueError(f"{where}: unknown key '{d_}'")
                if d_ not in DRUMS:
                    raise ValueError(f"{where}: unknown drum '{d_}': {' '.join(DRUMS)}")
                hits += [[a + q, d_, {"X": 1.0, "x": .74, "o": .38}.get(sg, .74)] for q, st, sg, on in rhythm(pat, bars, meter, where)]
        if not ev and not hits:
            warn.append({"code": "silent", "track": tr["name"], "what": "plays nothing in this form", "fix": f"its play names {', '.join(tr['play']) or 'nothing'}, the form is {' '.join(form)}"})
        if poor:
            warn.append({"code": "narrow", "track": tr["name"], "what": f"the range is too small for {'; '.join(list(poor.values())[:4])}", "fix": "a \"range\" of an octave or more, or fewer \"voices\""})
        out = [e for e in ev if not lo <= e[2] <= hi]
        if tr["inst"] in S.BANK and tr.get("real", True):                        # it will be a recording: what counts is where recordings exist
            far, a, b = {}, S.BANK[tr["inst"]][0][0][0], S.BANK[tr["inst"]][0][-1][1]
            for e in sorted(ev):
                q = bent(tr["inst"], e[2])
                if abs(q) > (3 if a <= e[2] <= b else 0):
                    far.setdefault(e[2], (bar(e[0]), q))
            if far:
                k = KEYS[tr["inst"]]
                warn.append({"code": "bent", "track": tr["name"], "what": f"{tr['inst']} has recordings for {' and '.join(says(x) + '-' + says(y) for x, y in zip(k[::2], k[1::2]))}; bent: " + ", ".join(f"{says(m)} bar {i} {q:+d} st" for m, (i, q) in list(far.items())[:6]) + (f" and {len(far) - 6} more" if len(far) > 6 else ""), "fix": "other octave, other instrument, or \"real\": false for the synth"})
        elif out:
            warn.append({"code": "range", "track": tr["name"], "what": f"{len(out)} notes outside {tr['inst']} ({lo}-{hi})", "fix": "move the octave or change the instrument"})
        single = [k for k in tr["play"].values() if isinstance(k, str)]
        if single and ev and role(tr) in ("lead", "counter"):
            warn += judge_melody(tr["name"], ev, harmony, scale, meter, at, 60 / float(s["bpm"]), tr["inst"])
            line += [e for e in ev if role(tr) == "lead"]
        tracks.append({"tr": tr, "notes": ev, "hits": hits})
    w, n = judge_song(tracks, meter, at, harmony, s.get("loop", True))
    if line:
        w2, n2 = judge_theme(line, meter, at)
        w, n = w2 + w, {**n2, **n}
    s["_numbers"] = n
    return tracks, harmony, at, meter, warn + w


FX = {"hp": (1, 2), "lp": (1, 2), "bp": (1, 2), "notch": (1, 2), "hp4": (1, 1), "lp4": (1, 1), "peak": (3, 3), "low": (2, 3), "high": (2, 3), "drive": (1, 3), "comp": (0, 6), "shape": (0, 2), "room": (1, 1), "body": (1, 1), "radio": (0, 0), "wide": (1, 1), "gain": (1, 1), "reverse": (0, 0)}


def check_fx(chain, who):
    """Names and numbers of an effect list, then every effect once over a tenth of a second of noise: what would stop the render stops here."""
    if not isinstance(chain, list) or any(not isinstance(op, list) or not op for op in chain):
        raise ValueError(f"{who}: fx is a list of lists, for example [[\"hp\", 180], [\"peak\", 420, 0.8, -3]]")
    for op in chain:
        k, v = op[0], op[1:]
        if k not in FX:
            raise ValueError(f"{who}: unknown effect '{k}' in fx: {', '.join(FX)}")
        lo, hi = FX[k]
        if not lo <= len(v) <= hi:
            raise ValueError(f"{who}: fx {json.dumps(op)}: {k} takes {lo if lo == hi else f'{lo} to {hi}'} values, not {len(v)} (filters: Hz, Q, dB; shelves: Hz, dB)")
        if k in ("hp", "lp", "bp", "notch", "hp4", "lp4", "peak", "low", "high") and not (isinstance(v[0], (int, float)) and 10 <= v[0] <= 24000):
            raise ValueError(f"{who}: fx {json.dumps(op)}: the first value is a frequency, 10 to 24000 Hz")
        if k == "room" and (not isinstance(v[0], dict) or set(v[0]) - {"size", "rt60", "db", "damp", "seed", "wide", "predelay"}):
            raise ValueError(f"{who}: fx {json.dumps(op)}: room takes {{\"size\": [6, 5, 3], \"rt60\", \"db\", \"damp\", \"seed\", \"wide\", \"predelay\"}}")
        try:
            good = np.isfinite(A.two(effects(np.random.default_rng(1).standard_normal((4800, 2)) * .1, [op], np.random.default_rng(1), True))).all()
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, ZeroDivisionError) as e:
            raise ValueError(f"{who}: fx {json.dumps(op)}: {type(e).__name__} {e}") from None
        if not good:
            raise ValueError(f"{who}: fx {json.dumps(op)}: gives no usable sound")


WIND = {"flute": 8, "oboe": 10, "clarinet": 9, "bassoon": 8, "horn": 7, "trumpet": 7, "trombone": 6, "brass": 6, "choir": 8}      # seconds of one breath


def related(a, b):
    """Two pieces of a tune are the same idea: three quarters of the onsets are shared and the line goes the same way."""
    p, q = dict(a), dict(b)
    both = sorted(set(p) & set(q))
    if len(both) < 2 or len(both) / len(set(p) | set(q)) < .75:
        return False
    way = lambda x: np.sign(np.diff([x[o] for o in both]))
    return float(np.mean(way(p) == way(q))) >= .75


def judge_melody(name, ev, harmony, scale, meter, total, spb=.5, inst=""):
    """What a teacher would mark in a tune, counted. Limits: 427 game loops played by people, 4 kinds of random music (music-composition.md)."""
    w, ev = [], sorted(ev)
    say = lambda code, what, fix: w.append({"code": code, "track": name, "what": what, "fix": fix})
    pcs = lambda c: {(c[0] + v) % 12 for v in c[1]} | {c[2]}
    at = lambda b: next((h[2] for h in reversed(harmony) if h[0] <= b + 1e-6), harmony[0][2])
    bar, mid = lambda b: int((b + 1e-6) // meter) + 1, half(meter) if meter > 2 else None
    strong = lambda b: min(b % meter, meter - b % meter) < .01 or mid is not None and abs(b % meter - mid) < .01
    odd = [e for e in ev if e[2] % 12 not in scale and e[2] % 12 not in pcs(at(e[0]))]
    if len(odd) > .08 * len(ev):
        say("outside", f"{len(odd)} of {len(ev)} notes are neither in the key nor in the chord", "check the key or the accidentals")
    clash = []
    for i, e in enumerate(ev):
        if e[1] >= .9 and strong(e[0]) and e[2] % 12 not in pcs(at(e[0])):
            nx = ev[i + 1] if i + 1 < len(ev) else None
            if not nx or abs(nx[2] - e[2]) > 2 or nx[2] % 12 not in pcs(at(nx[0])):
                clash.append(bar(e[0]))
    if clash:
        say("clash", f"long strong notes foreign to the chord and not led by step into it, bars {clash[:6]}", "use a chord note there or resolve it by step")
    step = np.abs(np.diff([e[2] for e in ev]))
    leaps = [bar(b[0]) for a, b, c in zip(ev, ev[1:], ev[2:]) if abs(b[2] - a[2]) > 7 and (c[2] - b[2]) * (b[2] - a[2]) > 0]
    if len(leaps) > max(1, len(ev) * .04):
        say("leap", f"leaps over a fifth that go on in the same direction, bars {leaps[:6]}", "turn back by step after a leap")
    if len(step) > 8 and (step >= 8).mean() > .4:
        say("jumps", f"{(step >= 8).mean():.0%} of the moves are a sixth or more (people: 8 %)", "move by step, keep leaps for the high points")
    if len(step) > 24 and step.max() < 5:
        say("wandering", "the tune only walks up and down the scale", "give the idea one leap that is recognised again")
    busy = sum(e[1] for e in ev) / total
    if busy > .93:
        say("no_breath", f"the tune sounds {busy:.0%} of the time", "end phrases with a rest, 15-40 % silence")
    if inst in WIND:
        run, start = 0.0, ev[0][0]
        for a, b in zip(ev, ev[1:]):
            if b[0] - (a[0] + a[1]) > .2:
                start = b[0]
            run = max(run, (b[0] + b[1] - start) * spb)
        if run > WIND[inst]:
            say("breath", f"{run:.0f} s without a rest: a {inst} player has about {WIND[inst]} s", "write a rest of half a beat where the phrase ends")
    return w


def judge_theme(ev, meter, total):
    """The leading line as a whole, whoever plays it: is there an idea that comes back, and does it change."""
    w, ev = [], sorted(ev)
    say = lambda code, what, fix: w.append({"code": code, "what": what, "fix": fix})
    bars, units, step = {}, {}, np.abs(np.diff([e[2] for e in ev]))
    for e in ev:
        bars.setdefault(int(e[0] // meter), []).append((round(e[0] % meter, 2), round(e[1], 2), e[2]))
        units.setdefault(int(e[0] // (2 * meter)), []).append((round((e[0] % (2 * meter)) * 4), e[2]))
    n = {"notes_per_bar": round(len(ev) / max(1, len(bars)), 1), "steps": round(float((step <= 2).mean()), 2) if len(step) else 1.0}
    rows = [tuple(v) for _, v in sorted(bars.items())]
    if total / meter < 8 or len(units) < 3:
        return w, n
    u = list(units.values())
    n["theme"] = round(sum(any(related(a, b) for j, b in enumerate(u) if j != i) for i, a in enumerate(u)) / len(u), 2)
    n["repeats"] = round(sum(r in rows[:i] for i, r in enumerate(rows)) / len(rows), 2)
    rh = [tuple((o, d) for o, d, _ in r) for r in rows]
    if n["theme"] < .30:
        say("no_theme", f"only {n['theme']:.0%} of the two-bar pieces come back in some form (people: 76 %, at least 33 %)", "build the tune from one idea of 1-2 bars: repeat it, move it, change its end")
    elif n["theme"] < .5 and len(set(rh)) / len(rh) > .7:
        say("no_motif", "every bar has a rhythm of its own", "let the rhythm of the idea return")
    if n["repeats"] > .62:
        say("copy", f"{n['repeats']:.0%} of the bars are exact copies (people: 11-45 %)", "vary the return: new ending, other octave, one note more")
    if len(set(rh)) <= 1:
        say("one_rhythm", "every bar has the same rhythm", "change the last bar of each phrase")
    top = max(e[2] for e in ev)
    k = sum(e[2] == top for e in ev)
    n["top_note"] = f"{k} times, first at {next(e[0] for e in ev if e[2] == top) / total:.0%}"
    if k > max(4, 10 * total / meter / 32):
        say("no_peak", f"the highest note comes {k} times", "keep it for one place, 50-80 % into the section")
    return w, n


def judge_song(tracks, meter, total, harmony, loop=True):
    """Arrangement and loop: does it move, and does the end lead back to the start."""
    w, n = [], {}
    say = lambda code, what, fix: w.append({"code": code, "what": what, "fix": fix})
    on = sorted([e[0] for t in tracks for e in t["notes"]] + [h[0] for t in tracks for h in t["hits"]])
    bars = round(total / meter)
    if not on:
        raise ValueError("the score plays nothing")
    d = np.histogram(on, bars, (0, total))[0]
    if bars >= 16:
        e = np.array([d[i:i + 8].sum() for i in range(0, bars - 7, 8)])
        n["contrast"] = round(float(e.max() / max(1, e.min())), 2)
        parts = [frozenset(t["tr"]["name"] for t in tracks if any(i <= x[0] / meter < i + 8 for x in t["notes"] + t["hits"])) for i in range(0, bars - 7, 8)]
        if n["contrast"] < 1.05 and len(set(parts)) == 1:
            say("flat", "all eight-bar sections are equally busy and have the same players", "let one part enter or leave every 8 bars; the densest against the thinnest section 1.3 : 1")
        block = [tuple(sorted((t["tr"]["name"], round(x[0] - i * meter, 2), x[1] if isinstance(x[1], str) else x[2]) for t in tracks for x in t["notes"] + t["hits"] if i * meter <= x[0] < (i + 4) * meter)) for i in range(0, bars - 3, 4)]
        if any(a == b == c for a, b, c in zip(block, block[1:], block[2:])):
            say("copy_block", "the same four bars three times in a row", "nobody writes that: change a part in the third")
    for t in tracks:
        if t["hits"]:
            r = {}
            for h in t["hits"]:
                r.setdefault(int(h[0] // meter), []).append((round(h[0] % meter, 2), h[1], h[2]))
            r = [sorted(r.get(i, [])) for i in range(bars)]
            if bars >= 8 and any(r[i] and all(r[i] == r[i + j] for j in range(8)) for i in range(bars - 7)):
                say("machine", f"{t['tr']['name']}: eight equal bars in a row", "change 1-3 hits every second bar, a short fill in bar 4 and a longer one in bar 8")
    if loop and bars >= 4:
        n["last_bar"] = round(float(d[-1] / max(d.mean(), 1e-9)), 2)
        if n["last_bar"] < .6:
            say("stops", f"the last bar has {n['last_bar']:.0%} of the usual notes: the loop comes to a halt", "keep the pulse going to the last half beat (people: 94-102 %)")
        a, z = harmony[0], harmony[-1]
        if (z[2][0] - a[2][0]) % 12 == 0 and z[1] >= 2 * meter:
            say("closed", "the piece ends on a long home chord: every pass sounds finished", "end on V, IV or bVII and let bar 1 resolve it")
    low = [(t["tr"]["name"], e[0]) for t in tracks for i, e in enumerate(t["notes"]) for f in t["notes"][i + 1:i + 6] if abs(e[0] - f[0]) < .01 and max(e[2], f[2]) < 52 and 0 < abs(e[2] - f[2]) < 5]
    if len(low) > 2:
        say("mud", f"thirds and seconds under E3 in {sorted({x[0] for x in low})}", "below E3 only octaves and fifths; move the chord up")
    n["onsets_per_beat"] = round(len(on) / total, 1)
    return w, n


# ---------------------------------------------------------------- playing
def role(tr):
    r = tr.get("role")
    if r:
        return r
    i = tr["inst"]
    if i == "drums":
        return "drums"
    if i in ("upright", "pick_bass", "sub", "saw_bass", "tri_bass"):
        return "bass"
    if "pad" in i:
        return "pad"
    return "lead" if any(isinstance(p, str) for p in tr["play"].values()) else "arp" if any(isinstance(p, dict) and p.get("chords") == "arp" for p in tr["play"].values()) else "harmony"


def drift(n, sd, seed):
    """Slow wandering of the common pulse (1/f), closed in a ring so that it survives the loop."""
    f = np.fft.rfft(np.random.default_rng(seed).standard_normal(max(4, n)))
    f = f / np.sqrt(np.maximum(np.arange(len(f)), 1))
    f[0] = 0
    e = np.fft.irfft(f, max(4, n))
    return np.clip(e / (e.std() + 1e-12) * sd, -3 * sd, 3 * sd)


def play(t, spb, total, s, rng, swing, n=0, pre=0):
    """One track, dry -> (sound, what comes after it). Loop (n = 0): `total` samples as a ring, what sounds on after the end goes to the start; beside it the same
    ring-out on a line, for the way out. One-shot: `n` samples on a line with beat 1 at sample `pre`, nothing is folded."""
    tr, ring = t["tr"], not n
    out, after = np.zeros((n or total, 2)), np.zeros((LONG if ring else 0, 2))
    who, meter = role(tr), float(s.get("meter", 4))
    human = float(tr.get("feel", 0 if tr["inst"] in ("square_lead", "tri_bass", "pluck") else 1))
    shared = drift(round(float(s["_beats"]) * 2), .0032, int(s.get("seed", 1)))                       # the same for all players
    early = {"lead": -.010, "pad": -.060, "bass": .002}.get(who, 0) * (human > 0)
    own = {"bass": .004, "drums": .003, "pad": .010}.get(who, .005)
    cache = {}

    def when(b, extra=0.0):
        half = float(s.get("swing_step", .5))
        k = b / half
        late = swing * half if abs(k - round(k)) < 1e-3 and round(k) % 2 else 0
        q = (b + late) * spb + early + extra + human * (shared[int(round(b * 2)) % len(shared)] + float(np.clip(rng.normal(0, own), -3 * own, 3 * own)))
        return round(q * SR)

    def put(x, i):
        """A note at sample i, counted from beat 1; players who start early have i < 0."""
        for c in (0, 1):
            A.lay(out[:, c], i if ring else max(0, i + pre), x[:, c], ring)
        if ring and i < 0:                                                       # the first notes of the next lap have begun before the bar line: they are let go there
            z = x[-i:][:LONG]
            after[:len(z)] += z * np.exp(-np.arange(len(z)) / (SR * .07))[:, None]
        for j in range(total - i, len(x), total) if ring else ():                # every lap that still rings
            z = x[max(0, j):][:LONG - max(0, -j)]
            after[max(0, -j):max(0, -j) + len(z)] += z

    def accent(b):
        """dB: the beat, the place in a phrase of four bars."""
        q = b % meter
        d = 1.5 if q < .01 else .8 if half(meter) and abs(q - half(meter)) < .01 else 0 if abs(q - round(q)) < .01 else -1.5 if abs(q * 2 - round(q * 2)) < .02 else -2.5
        u = (b % (4 * meter)) / (4 * meter)
        return d + (np.interp(u, [0, .65, 1], [-1, 2, -2.5]) if who in ("lead", "counter", "arp", "harmony") else 0)
    if t["notes"]:
        p, g = voice(tr["inst"]), level(tr["inst"])
        real, ends = getattr(p, "sampled", False), {round(b + d, 3) for b, d, _, _ in t["notes"]}
        lone = len({round(e[0], 3) for e in t["notes"]}) == len(t["notes"])                          # one line: notes that touch are slurred
        mean = float(np.mean([e[2] for e in t["notes"]]))
        for b, d, m, v in t["notes"]:
            v = v * 10 ** ((accent(b) + (m - mean) / 4 * (who == "lead") + rng.normal(0, .8)) / 30)
            sec, vel = d * spb * float(tr.get("gate", .97)), float(np.clip(v, .05, 1))
            key = (m, round(sec, 1), round(vel, 1)) if getattr(p, "many", False) else None      # a section of players sounds the same twice, one player never
            x = cache.get(key) if key else None
            if x is None and real:
                x = p(m, sec, vel, rng, slur=lone and round(b, 3) in ends)
            if x is None:
                x = _tail(p(m, sec, vel, rng)) * g
                if key:
                    cache[key] = x
            x = A.pan(x, float(tr.get("pan", 0)) + (m - mean) / 60 * float(tr.get("spread", .25))) if x.ndim == 1 else x
            if real and tr.get("pan"):
                x = np.stack([x[:, 0] * min(1, 1 - tr["pan"]), x[:, 1] * min(1, 1 + tr["pan"])], 1)
            put(x, when(b) - (p.lead if real else 0))                             # a recorded note speaks late, so it starts early
        if real:
            p.save()
    place = {"kick": 0, "softkick": 0, "snare": .05, "brush": .05, "rim": -.25, "clap": .1, "hat": .35, "openhat": .35, "ride": -.4, "crash": .3, "tom": .2, "lowtom": -.3, "shaker": -.45, "tamb": .5}
    turn = {}
    for b, name, v in t["hits"]:
        vel, side = float(np.clip(v * 10 ** (rng.normal(0, .8) / 26), .05, 1)), place.get(name, 0)
        at = when(b, human * {"hat": .002, "ride": .002, "kick": -.002, "softkick": -.002}.get(name, 0))
        if name in KIT["ready"] and tr.get("real", True):                         # a recorded hit, the next take of its layer every time
            k = (name, S.drum_layer(name, vel))
            x = S.drum(name, vel, turn.get(k, 0), KIT["bank"]) * .32                # as loud as the synthetic hit it replaces
            turn[k] = turn.get(k, 0) + 1
            put(np.stack([x[:, 0] * min(1, 1 - side), x[:, 1] * min(1, 1 + side)], 1), at - S.DRUM_LEAD)
        else:
            put(A.pan(_tail(drum(name)(vel, rng)) * .22, side), at)
    return out, after


def low_cut(t):
    """Default low cut in Hz: just under the lowest note that is played, so nothing of the part is lost and nothing below it is kept."""
    i = t["tr"]["inst"]
    if i in ("sub", "saw_bass", "upright", "pick_bass", "tri_bass", "drums"):
        return 28
    return 45 if "low" in i else float(np.clip(.7 * A.hz(min(e[2] for e in t["notes"])), 30, 110)) if t["notes"] else 110


def masking(parts):
    """Pairs of tracks that fight for the same bands: [(a, b, share)]. Only the half seconds in which both play are compared, against all that the weaker one plays."""
    e, on, n = {}, {}, SR // 2
    f = np.fft.rfftfreq(n, 1 / SR)
    edge = np.searchsorted(f, np.array([A.BANDS[0] / 2 ** (1 / 6), *[v * 2 ** (1 / 6) for v in A.BANDS]]))
    for k, x in parts.items():
        y = np.pad(x, ((0, -len(x) % n), (0, 0))).reshape(-1, n, 2)
        c = np.concatenate([np.cumsum((np.abs(np.fft.rfft(y[i:i + 64], axis=1)) ** 2).sum(2), 1) for i in range(0, len(y), 64)])
        p = np.diff(c[:, edge], axis=1)
        s = p.sum(1)
        if s.max() > 0:
            on[k] = s > .1 * s.mean()
            e[k] = p * 10 ** (A.loudness(x)["I"] / 10) / s[on[k]].mean()
    tot, r, names = sum(e.values()) + 1e-12, [], list(e)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            t = on[a] & on[b]
            both = np.minimum(e[a][t].sum(0), e[b][t].sum(0))
            both = both * (both / (tot[t].sum(0) + 1e-12) > .28)
            q = both.sum() / min(e[a].sum(), e[b].sum())
            if q > .45:
                r.append((a, b, round(float(q), 2)))
    return r


def make(score=None, out="", check=False, picture=False, instruments=False, bank="", show=False, web=False, replace=""):
    REAL.clear()
    if instruments:
        return {"ok": True, "instruments": {k: f"{v[1]}-{v[2]} {v[3]}" for k, v in INST.items()}, "drums": " ".join(DRUMS), "only_recorded": [k for k in S.BANK if k not in INST], "better_recorded": [k for k in S.BANK if k in INST]}
    if not score:
        raise ValueError("name a score.json, or --instruments")
    s = json.load(open(score, encoding="utf-8"))
    tracks, harmony, beats, meter, warn = read_score(s)
    spb, s["_beats"] = 60 / float(s["bpm"]), beats
    total = round(beats * spb * SR)
    info = {"name": s["name"], "bars": round(beats / meter), "seconds": round(total / SR, 2), "samples": total, "tracks": {t["tr"]["name"]: len(t["notes"]) + len(t["hits"]) for t in tracks}, "numbers": s["_numbers"]}
    if show:
        print("\n".join(sheet(s, tracks, harmony, beats, meter)))
    if check or show or not out:
        return {"ok": not warn, **info, "warnings": warn}
    name, mf, ring = s["name"], os.path.join(out, "manifest.json"), bool(s.get("loop", True))
    man = json.load(open(mf, encoding="utf-8")) if os.path.exists(mf) else {}
    if man.get(name, {}).get("state") == "approved" and name not in replace.split(","):
        raise ValueError(f"{name} is approved by the human: --replace {name} only on their word, or another --out folder")
    ready = S.available(bank) if bank else []
    stand = sorted({t["tr"]["inst"] for t in tracks if t["tr"]["inst"] in DRAFT and t["tr"]["inst"] not in ready})
    if stand:
        warn.append({"code": "draft", "what": f"{', '.join(stand)} played by a stand-in synth", "fix": "sound_fetch.py bank --to BANK_DIR --score SCORE, then --bank BANK_DIR"})
    KIT.update(bank=bank, ready=S.drums_ready(bank))
    hit = {h[1] for t in tracks for h in t["hits"] if t["tr"].get("real", True)}
    REAL.update({t["tr"]["inst"]: S.Player(t["tr"]["inst"], bank) for t in tracks if t["tr"]["inst"] in ready and t["tr"].get("real", True)})
    seed, parts = int(s.get("seed", 1)), {}
    hall = {"size": [16, 11, 7], "rt60": 1.6, "damp": .55, **s.get("room", {})}
    ir = A.room(hall["size"], hall["rt60"], seed=7, damp=hall["damp"], predelay=.018)
    ir[int(.018 * SR)] -= 1
    ir /= math.sqrt((ir ** 2).sum() / 2)
    pre, n, afters = SR // 2, 0 if ring else SR // 2 + total + LONG, {}
    for i, t in enumerate(tracks):
        tr, rng = t["tr"], np.random.default_rng([seed, i])
        x, after = play(t, spb, total, s, rng, float(s.get("swing", 0)), n, pre)
        chain = lambda x, loop, dice, k=None: process(x, tr, float(tr.get("low_cut", low_cut(t))), ir, loop, dice, k)
        dice = copy.deepcopy(rng)
        parts[tr["name"]], k = chain(x, ring, rng)
        if ring:
            afters[tr["name"]] = way_out(x, after, parts[tr["name"]], tr, lambda y: chain(y, False, dice, k)[0])
    want = {t["tr"]["name"]: float(t["tr"].get("lu", ROLE[role(t["tr"])])) for t in tracks}
    own = {k: A.loudness(x)["I"] for k, x in parts.items()}
    gains = {k: float(A.undb(-20 + want[k] - own[k])) for k in parts}
    parts = {k: x * gains[k] for k, x in parts.items()}
    mix = sum(parts.values())
    shot = {}
    if not ring:                                                                 # from 10 ms before the first sound to where the ring-out is 60 dB down
        a, z = sounding(mix)
        a = max(0, a - SR // 100)
        parts = {k: A.fade(x[a:z + SR // 10], .005, .1) for k, x in parts.items()}
        mix = sum(parts.values())
        k = next((k for k in range(info["bars"]) if pre + k * meter * spb * SR - a > -.05 * SR), 0)
        shot = {"beat1_ms": round((pre + k * meter * spb * SR - a) / SR * 1000, 1), "beat1_bar": k + 1}
        info |= {"seconds": round(len(mix) / SR, 2), "samples": len(mix)}
    q, lap = A.loudness(mix)["I"], len(mix) if ring else 0
    glue = A.compress(np.ones(lap + len(mix)), q + 2, 2.0, .030, .220, 8, key=np.concatenate([mix, mix]) if ring else mix)[lap:]          # a loop: second lap, so the seam has the same gain
    g = A.undb(float(s.get("lufs", -20)) - A.loudness(mix * glue[:, None])["I"]) * glue
    lim = A.limit_curve(mix * g[:, None], float(s.get("ceiling", -1.5)), look=.003, release=.12, loop=ring)
    last, held = g[-1], 0.0
    if lim is not None:
        g, held = g * lim, float(A.db(lim[-1]))
        if -A.db(lim.min()) > 3:
            warn.append({"code": "limited", "what": f"the limiter takes {-A.db(lim.min()):.1f} dB at the loudest place", "fix": "lower the drums or the target loudness"})
    parts = {k: v * g[:, None] for k, v in parts.items()}
    mix = sum(parts.values())
    for a, b, share in masking(parts):
        warn.append({"code": "masking", "what": f"{a} and {b} sit in the same bands ({share:.0%})", "fix": "move one by an octave, cut it with fx peak -4, or pan them apart"})
    os.makedirs(out, exist_ok=True)
    groups, stems, files = {}, [], {name: mix}
    for t in tracks:
        groups.setdefault(t["tr"].get("layer", t["tr"]["name"]), []).append(t["tr"])
    if len(groups) > 1:
        for k, trs in groups.items():
            x = files[f"{name}_{k}"] = sum(parts[tr["name"]] for tr in trs)
            lv = A.loudness(x)
            stems.append({"file": f"{name}_{k}.wav", "layer": k, "on": trs[0].get("on", [0, 0]), "lufs": lv["I"]})
            if lv["tp"] > 0:
                free = 1.0 if lim is None else 1 / lim[:, None]
                for less in range(1, 40):                                                # the first lower target with which the stem fits
                    c = A.limit_curve(mix * free * A.undb(-less), float(s.get("ceiling", -1.5)), look=.003, release=.12, loop=ring)
                    if A.true_peak(x * free * A.undb(-less) * (1 if c is None else c[:, None])) <= 0:
                        break
                gone = float(np.abs(x - np.clip(x, -1, 1)).max())
                warn.append({"code": "stem_over", "what": f"layer {k} alone peaks at {lv['tp']:+.1f} dBTP, the other layers hide it in the mix ({A.true_peak(mix):.1f})" + (f": its file is clipped and the stems miss the mix by {A.db(gone):.0f} dBFS" if gone else ""), "fix": f"\"lufs\": {float(s.get('lufs', -20)) - less:g}, or lower \"lu\" in {k}"})
    for f, x in files.items():
        A.write(os.path.join(out, f + ".wav"), x, loop=(0, total) if ring else None)
        if web:                                                                  # what a player swallows at the start is the loop's own end (a one-shot: silence)
            A.write(os.path.join(out, f + "_Web.wav"), np.concatenate([A.fade(A.before(x, LEAD_IN)[:LEAD_IN], .08) if ring else np.zeros((LEAD_IN, 2)), x]), loop=(LEAD_IN, LEAD_IN + total) if ring else None)
    if web:
        shot["web"] = {"files": [f + "_Web.wav" for f in files], "start": LEAD_IN}
    if ring:
        x = sum(v * gains[k] for k, v in afters.items()) * (last * A.undb(held * np.exp(-np.arange(LONG) / (SR * .12))))[:, None]      # the limiter lets go, the compressor stays
        z = sounding(x, np.abs(mix).max())[1]
        tail = A.fade(x[:z + SR // 10], 0, .1)
        A.write(os.path.join(out, name + "_Tail.wav"), tail)
        shot |= {"tail_s": round(len(tail) / SR, 2), "tail_db": step_at(mix, tail)}
    lv = A.loudness(mix)
    man[name] = {"class": "music", "state": "candidate", "engine": VERSION, "recipe": sha(json.dumps(s, sort_keys=True).encode()), "seed": seed, "loop": ring, **{k: v for k, v in shot.items() if k[:4] != "tail"}, "sources": sorted({f"{q[2]} {q[3]} CC0-1.0" for n in REAL for q in S.BANK[n][0]} | {f"{S.DRUMS[n]['lib']} {S.DRUMS[n]['dir']} CC0-1.0" for n in hit & set(KIT["ready"])}), "origin": ["cc0", "synth"] if REAL or hit & set(KIT["ready"]) else ["synth"], "bpm": s["bpm"], "bars": info["bars"],
                 "takes": [{"file": name + ".wav", "hash": sha(open(os.path.join(out, name + ".wav"), "rb").read()), "lufs": lv["I"], "tp": lv["tp"], "s": info["seconds"]}], "stems": stems}
    json.dump(man, open(mf, "w", encoding="utf-8"), indent=1)
    res = {"ok": not warn, **info, "lufs": lv["I"], "tp": lv["tp"], "range_lu": lv["LRA"], **({"seam_db": step_at(mix, mix)} if ring else {}), **shot, "stems": {x["layer"]: x["lufs"] for x in stems}, "recorded": sorted(REAL) + sorted(hit & set(KIT["ready"])), "still_synth": sorted({t["tr"]["inst"] for t in tracks if t["tr"]["inst"] in S.BANK and t["tr"]["inst"] not in REAL}) + sorted(hit - set(KIT["ready"])), "warnings": warn}
    if picture:
        res["picture"] = A.picture(os.path.join(out, name + ".png"), [mix, *[parts[k] for k in list(parts)[:5]]], w=1100, h=150)
    return res


def process(x, tr, cut, ir, loop, rng, k=None):
    """The way of one track from the dry notes into the hall. k = the narrowing found before, so that the ring-out gets the same."""
    y = A.eq(x, [["hp", cut]] + colour(tr), loop=loop)
    y = A.two(effects(y, tr.get("fx", []), rng, loop))[:len(x)]
    y, k = narrow(y, float(tr.get("side", SIDE[role(tr)])), k)
    wet = A.convolve(A.eq(y, [["hp", 220], ["lp", 7500]], loop=loop), ir, loop=loop, full=False)
    return y + wet * A.undb(float(tr.get("room", -14))), k


def narrow(x, most, k=None):
    """Brings a part that is too wide to its share of side sound, so that it survives one speaker."""
    m, s = x.mean(1), (x[:, 0] - x[:, 1]) / 2
    if k is None:
        a, b = float((m ** 2).mean()), float((s ** 2).mean())
        k = 1.0 if b <= most * a else math.sqrt(most * a / b)
    return (x if k == 1 else np.stack([m + s * k, m - s * k], 1)), k


def way_out(x, after, done, tr, chain):
    """What a track leaves behind when the loop is left at its end: the last seconds of the ring and then only its ring-out, through the same effects in one go."""
    fx = [op[0] for op in tr.get("fx", [])]
    if "reverse" in fx:                                                          # a ring that runs backwards has no ring-out: it is let go
        return A.before(done, 0)[np.arange(LONG) % len(done)] * np.exp(-np.arange(LONG) / (SR * .07))[:, None]
    back = 8 * SR
    y = chain(np.concatenate([A.fade(A.before(x, back)[:back], .5), after]))
    if {"drive", "room"} & {*fx}:                                                # these set their level by the whole piece: match it where the loop ends
        a, b = A.before(done, SR)[:SR], y[back - SR:back]
        y = y * ((a * b).sum() / max((b * b).sum(), 1e-20))
    return y[back:]


def sounding(x, top=None):
    """First and last sample that are less than 60 dB under the peak."""
    e = np.abs(A.two(x)).max(1)
    on = np.flatnonzero(e > (top or e.max()) * 1e-3)
    return (int(on[0]), int(on[-1])) if len(on) else (0, 0)


def colour(tr):
    n = tr["inst"]
    return S.BANK[n][2] if n in REAL else getattr(INST[n][0], "formant", []) if n in INST else []


def step_at(x, then):
    """Jump from the end of x to the start of what follows against the usual step between neighbouring samples there, dB (0 or less is seamless)."""
    d = np.abs(np.diff(np.concatenate([A.two(x)[-2000:], A.two(then)[:2000]]), axis=0)).max(1)
    return round(float(A.db(d[min(len(x), 2000) - 1]) - A.db(np.percentile(d, 99))), 1)


def sheet(s, tracks, harmony, beats, meter):
    """Bar by bar what is played: a line with the chords, then one line per group of parts. 2.5:D4+F4 = beat and notes, (G2) = still held from the bar before."""
    r, mode = root(s["key"])
    flat = "b" in s["key"].split()[0] or r in ((5,) if set(MODE[mode.strip() or "major"]) & {4} else (0, 2, 5, 7))
    place, group = [], {"lead": "tune", "counter": "tune", "arp": "harmony", "pad": "harmony", "colour": "harmony"}
    for q in s["form"]:
        place += [f"{q}.{i + 1}" for i in range(s["sections"][q]["bars"])]
    lines, beat = [], lambda b, a: f"{round(b - a + 1, 2):g}"
    for i in range(round(beats / meter)):
        a, z = i * meter - 1e-6, (i + 1) * meter - 1e-6
        now = [h for h in harmony if a <= h[0] < z] or [h for h in harmony if h[0] < a][-1:]
        lines.append(f"{i + 1} [{place[i]}] " + " ".join(h[3] + (f"@{beat(h[0], i * meter)}" if len(now) > 1 else "") for h in now))
        sign = re.search("[A-G]([#b])|[CFG]m(?!aj)", " ".join(h[3] for h in now))
        name = lambda m: says(m, sign[1] != "#" if sign else flat and (r - m) % 12 != 1)      # as the chords spell it; a leading note stays sharp
        rows = {}
        for t in tracks:
            at, held = {}, sorted({e[2] for e in t["notes"] if e[0] < a and e[0] + e[1] > a + 1})
            for e in sorted(e for e in t["notes"] if a <= e[0] < z):
                at.setdefault(beat(e[0], i * meter), []).append(name(e[2]))
            txt = [f"({'+'.join(name(m) for m in held)})"] * bool(held) + [f"{b}:{'+'.join(v)}" for b, v in at.items()]
            hits = {}
            for b, d, v in t["hits"]:
                if a <= b < z:
                    hits.setdefault(d, []).append((b - i * meter, "X" if v > .9 else "x" if v > .5 else "o"))
            for d, v in hits.items():
                n = next((n for n in (4, 6, 8) if all(abs(b * n - round(b * n)) < 1e-3 for b, _ in v)), 24)
                row = ["."] * round(n * meter)
                for b, c in v:
                    row[round(b * n)] = c
                txt.append(f"{d} {''.join(row)}")
            if txt:
                g = role(t["tr"])
                rows.setdefault(group.get(g, g), []).append(f"{t['tr']['name']} {' '.join(txt)}")
        lines += [f"  {g:8}" + " | ".join(rows[g]) for g in ("tune", "harmony", "bass", "drums") if g in rows]
    return lines


def work(**a):
    """Whatever a broken score does, the caller gets one clear line."""
    try:
        return make(**a)
    except (TypeError, IndexError, AttributeError, ZeroDivisionError, RuntimeError, StopIteration) as e:
        raise ValueError(f"the score is not built as --help shows: {type(e).__name__} {e}") from e


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("score", nargs="?")
    p.add_argument("--out", default="")
    p.add_argument("--check", action="store_true")
    p.add_argument("--picture", action="store_true")
    p.add_argument("--instruments", action="store_true")
    p.add_argument("--bank", default="")
    p.add_argument("--print", dest="show", action="store_true", help="every bar with its chord and the notes of all parts, renders nothing")
    p.add_argument("--web", action="store_true", help="also NAME_Web.wav (and stems): 100 ms in front of beat 1, loop start behind it")
    p.add_argument("--replace", default="", help="NAME[,NAME] of approved pieces that may be written over, only on the human's word")
    A.cli(work, p)
