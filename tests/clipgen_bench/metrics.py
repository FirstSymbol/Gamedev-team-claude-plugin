"""Clip metrics on plain arrays (numpy only). Written without looking at the tool: nothing here imports gait_clip.py or its helpers.

A clip is a dict of tracks in the character's own space (x = left, y = back, z = up, ground at z = 0), lengths in leg lengths (hip joint above
the sole, standing), n frames, for loops the last frame repeats the first:
  fps, leg_m, loop, belt (leg/s, speed of the ground under an in-place clip, 0 for root motion, None = unknown),
  hip knee ankle shoulder elbow wrist [2, n, 3], sole [2][n, m, 3], foot [2, n, 3] (unit heading of the flat foot), pelvis chest head [n, 3, 3] (from rest),
  rot {bone: [n, 4]} local quaternions, loc {bone: [n, 3]}
All millimetres are given for a leg of 0.9 m, so numbers of different characters can be compared.
"""
import json
import os

import numpy as np

MM = 900.0
G = 9.81
HERE = os.path.dirname(os.path.abspath(__file__))
MASS = {"head": 0.069 + 0.0, "trunk": 0.435, "uarm": 0.027, "farm": 0.022, "thigh": 0.142, "shank": 0.043, "foot": 0.014}  # de Leva 1996, limbs per side


def norms():
    with open(os.path.join(HERE, "norms.json"), encoding="utf-8") as f:
        return json.load(f)


def pitch(v):
    """Angle of a hanging segment from the vertical, forward positive, degrees."""
    return np.degrees(np.arctan2(-v[..., 1], -v[..., 2]))


def leg_angles(c, s):
    th, sh = pitch(c["knee"][s] - c["hip"][s]), pitch(c["ankle"][s] - c["knee"][s])
    f = c["foot"][s]
    ft = np.degrees(np.arctan2(f[:, 2], np.hypot(f[:, 0], f[:, 1]) * np.sign(-f[:, 1] + 1e-9)))
    ft = np.unwrap(ft, period=360)
    ft = ft - 360 * np.round(ft.mean() / 360)
    return {"thigh": th, "shank": sh, "knee": th - sh, "foot": ft, "ankle": ft - sh}


# ------------------------------------------------------------------ contact and slide
def contacts(c, tol=9.0):
    """[2, n] bool: the lowest sole point is within tol mm of the ground and does not travel with the swing."""
    out = []
    dt = 1 / c["fps"]
    belt = c["belt"] or 0.0
    for s in (0, 1):
        P = c["sole"][s]
        i = P[:, :, 2].argmin(1)
        n = len(P)
        low = P[np.arange(n), i, 2] * MM
        v = np.full(n, np.inf)  # still over at least one of the two neighbouring frames
        for k in range(n):
            for a, b in ((k - 1, k), (k, k + 1)):
                if a >= 0 and b < n:
                    d = (P[b, i[k], :2] - P[a, i[k], :2]) / dt
                    v[k] = min(v[k], np.hypot(d[0], d[1] - belt))
        lim = 0.45 * max(belt, 0.6)
        out.append((low < tol) & (v < lim))
    return np.array(out)


def slide(c, on, tol=6.0):
    """Per foot the horizontal movement (mm per frame) of the stillest sole point that stays on the ground between two contact frames."""
    out = []
    dt = 1 / c["fps"]
    for s in (0, 1):
        P, r = c["sole"][s], []
        low = P[:, :, 2].min(1) * MM
        level = np.median(low[on[s]]) if on[s].any() else 0.0
        for k in range(len(P) - 1):
            # an interval in which the foot is already lifting or still landing is not a slide
            if not (on[s][k] and on[s][k + 1]) or max(low[k], low[k + 1]) > level + 3.0:
                r.append(np.nan)
                continue
            z0, z1 = P[k, :, 2] * MM, P[k + 1, :, 2] * MM
            q = (z0 < z0.min() + tol) & (z1 < z1.min() + tol)
            if not q.any():
                q = (z0 < z0.min() + 2 * tol) | (z1 < z1.min() + 2 * tol)
            d = P[k + 1, q, :2] - P[k, q, :2]
            r.append(float(np.hypot(d[:, 0], d[:, 1] - (c["belt"] or 0.0) * dt).min() * MM))
        out.append(np.array(r))
    return out


def relevel(c, kind):
    """Move the ground to the level this clip really stands on (clips made elsewhere often float or sink as a whole). Returns the clip and the shift in mm."""
    low = np.min([p[:, :, 2].min(1) for p in c["sole"]], 0)
    z = float(np.median(low) if kind == "walk" else np.percentile(low, 12))
    d = dict(c)
    for k in ("hip", "knee", "ankle", "shoulder", "elbow", "wrist"):
        if c.get(k) is not None:
            d[k] = c[k] - [0, 0, z]
    d["sole"] = [p - [0, 0, z] for p in c["sole"]]
    return d, z * MM


def fit_belt(c):
    """Ground speed that makes the feet slide least (for clips without a stated speed)."""
    best, d = None, dict(c)
    vs = np.linspace(0.05, 4.5, 90)
    for step in range(2):
        for v in vs:
            d["belt"] = float(v)
            on = contacts(d)
            if min(on.sum(1)) < 3:
                continue
            e = np.concatenate(slide(d, on))
            e = e[~np.isnan(e)]
            if len(e) < 4:
                continue
            k = float(np.mean(np.minimum(e, 60))) - 0.35 * len(e) / len(on[0])  # reward long contacts a little
            if best is None or k < best[0]:
                best = (k, float(v))
        if best is None:
            return None
        vs = np.linspace(max(best[1] - 0.06, 0.02), best[1] + 0.06, 25)
    return best[1]


# ------------------------------------------------------------------ gait
def strikes(on, loop):
    """Contact intervals of one foot in a loop: [(start, length)] in frames, wrapped."""
    n = len(on) - 1 if loop else len(on)
    o = on[:n]
    if o.all() or not o.any():
        return []
    out = []
    for i in range(n):
        if o[i] and not o[i - 1 if (loop or i) else 0]:
            k = 0
            while k < n and o[(i + k) % n]:
                k += 1
            out.append((i, k))
    return out


def in_band(curve, norm, phase, shift=0.0):
    """Share of the cycle within mean +- 2 SD, and the RMS distance in SD."""
    ph = np.array(norm["phase"]) / 100
    p = (phase + shift) % 1.0
    o = np.argsort(p)
    x = np.interp(ph, np.r_[p[o] - 1, p[o], p[o] + 1], np.tile(curve[o], 3))
    z = (x - np.array(norm["mean"])) / np.array(norm["sd"])
    return float(np.mean(np.abs(z) <= 2)), float(np.sqrt(np.mean(z ** 2)))


def gait(c, kind="walk", speed=None, own_floor=False):
    """Everything about a looping walk or run. `speed` = norm set to compare with (default: the one nearest to the clip's own speed);
    own_floor = judge a clip of unknown origin on the level it stands on (the shift is reported)."""
    N = norms()
    r = {}
    c = dict(c)
    if own_floor:
        c, r["floor_shift_mm"] = relevel(c, kind)
        r["floor_shift_mm"] = round(r["floor_shift_mm"], 1)
    if c["belt"] is None:
        c["belt"] = fit_belt(c)
        r["belt_fitted"] = True
        if c["belt"] is None:
            return {"error": "no ground speed gives two stance phases"}
    vhat = c["belt"] / np.sqrt(G / c["leg_m"]) if c["belt"] else c.get("vhat", 0)
    if not c["belt"] and c.get("travel"):
        vhat = c["travel"] / np.sqrt(G / c["leg_m"])
    sets = N[kind]
    name = speed or min(sets, key=lambda k: abs(sets[k]["vhat"] - vhat))
    ref = sets[name]
    on = contacts(c)
    n = c["n"] - 1
    st = [strikes(on[s], True) for s in (0, 1)]
    r.update(norm=name, vhat=round(float(vhat), 3), cycle_s=round(n / c["fps"], 3), contacts=[len(x) for x in st])
    if min(len(x) for x in st) == 0:
        r["error"] = "a foot never touches down or never leaves"
        return r
    main = [max(x, key=lambda q: q[1]) for x in st]
    r["stance"] = [round(m[1] / n, 3) for m in main]
    r["stance_norm"] = ref["stance"][0]
    r["double_support"] = round(float((on[0][:n] & on[1][:n]).mean()), 3)
    r["airborne"] = round(float((~on[0][:n] & ~on[1][:n]).mean()), 3)
    r["step_phase"] = round(((main[1][0] - main[0][0]) / n) % 1.0, 3)
    sl = np.concatenate(slide(c, on))
    sl = sl[~np.isnan(sl)]
    r["slide_mm"] = {"p50": round(float(np.median(sl)), 2), "p95": round(float(np.percentile(sl, 95)), 2), "max": round(float(sl.max()), 2)} if len(sl) else None
    low = np.array([p[:, :, 2].min(1) for p in c["sole"]]) * MM
    r["penetration_mm"] = round(float(-min(low.min(), 0)), 1)
    r["float_mm"] = round(float(max(np.median(low[s][on[s]]) for s in (0, 1) if on[s].any())), 1)
    sw = [low[s][:n][~on[s][:n]] for s in (0, 1)]
    r["swing_height_mm"] = round(float(max(x.max() for x in sw if len(x))), 1)
    # joint curves: both legs, phase from their own strike; the frame grid leaves +-1 frame of doubt, so every clip gets the best shift within 2 %
    best = None
    curves = [leg_angles(c, s) for s in (0, 1)]
    for sh in np.linspace(-0.02, 0.02, 9):
        q = {}
        for k in ("thigh", "knee", "ankle"):
            q[k] = np.mean([in_band(curves[s][k][:n], {**ref[k], "phase": N["phase"]}, (np.arange(n) - main[s][0]) / n, sh) for s in (0, 1)], 0)
        t = sum(v[0] for v in q.values())
        if best is None or t > best[0]:
            best = (t, q, sh)
    r["in_band"] = {k: round(float(v[0]), 3) for k, v in best[1].items()}
    r["in_band"]["all"] = round(float(np.mean([v[0] for v in best[1].values()])), 3)
    r["z_rms"] = {k: round(float(v[1]), 2) for k, v in best[1].items()}
    r["foot_strike_deg"] = round(float(np.mean([curves[s]["foot"][main[s][0]] for s in (0, 1)])), 1)
    k = np.array([curves[s]["knee"][:n] for s in (0, 1)])
    r["knee_range"] = [round(float(k.min()), 1), round(float(k.max()), 1)]
    r["knee_peaks"] = [peaks(k[s]) for s in (0, 1)]
    r["knee_pop"] = round(pop(k, ref["knee"]["mean"], N["phase"], n), 2)
    hip = (c["hip"][0] + c["hip"][1]) / 2
    z = hip[:n, 2]
    path = N["path"][kind]
    vv = [p["vhat"] for p in path]
    pn = {q: [float(np.interp(vhat, vv, [p[q][i] for p in path])) for i in (0, 1)] for q in ("step", "vertical", "lateral")}
    r["vertical"] = [round(float(np.ptp(z)), 4), round(pn["vertical"][0], 4)]
    r["lateral"] = [round(float(np.ptp(hip[:n, 0])), 4), round(pn["lateral"][0], 4)]
    stp = (c["belt"] or c.get("travel") or 0) * n / c["fps"] / 2
    r["step"] = [round(float(stp), 3), round(pn["step"][0], 3)]
    # height at double support (walk) or mid stance (run) against mid stance / flight: positive = right phase
    m0 = main[0][0]
    a, b = (m0 + 0.05 * n, m0 + main[0][1] / 2) if kind == "walk" else (m0 + main[0][1] / 2, m0 + main[0][1] / 2 + 0.25 * n)
    r["bounce_phase_ok"] = bool(np.interp(b % n, np.arange(n), z) > np.interp(a % n, np.arange(n), z))
    r.update(upper(c, n, main))
    r.update(seam(c))
    return r


def peaks(k, prom=4.0):
    """Number of flexion peaks per cycle that stand out by at least `prom` degrees (a real walk has two)."""
    n, c = len(k), 0
    for i in range(n):
        if k[i] >= k[i - 1] and k[i] > k[(i + 1) % n]:
            lo = []
            for d in (1, -1):
                j, m = i, k[i]
                for _ in range(n):
                    j = (j + d) % n
                    m = min(m, k[j])
                    if k[j] > k[i]:
                        break
                lo.append(m)
            c += k[i] - max(lo) >= prom
    return int(c)


def pop(k, mean, phase, n):
    """Largest knee acceleration per frame against the largest one of the measured curve sampled at the same frame count."""
    ph = np.array(phase) / 100
    ref = max(np.abs(np.roll(q, 1) - 2 * q + np.roll(q, -1)).max() for q in
              (np.interp((np.arange(n) + o) / n % 1.0, ph, mean) for o in np.linspace(0, 1, 8, endpoint=False)))
    return float(np.abs(np.roll(k, 1, 1) - 2 * k + np.roll(k, -1, 1)).max() / max(ref, 1e-6))


def first_harmonic(x):
    f = np.fft.rfft(x - x.mean())
    return 2 * np.abs(f[1]) / len(x), np.degrees(np.angle(f[1]))


def upper(c, n, main):
    r = {}
    if c.get("shoulder") is not None:
        arm = [pitch(c["elbow"][s] - c["shoulder"][s])[:n] for s in (0, 1)]
        leg = [leg_angles(c, s)["thigh"][:n] for s in (0, 1)]
        r["arm_swing_deg"] = [round(float(np.ptp(a)), 1) for a in arm]
        lag = []
        for s in (0, 1):  # 0 = the arm swings with the opposite leg
            aa, pa = first_harmonic(arm[s])
            _, pl = first_harmonic(leg[1 - s])
            if aa > 1.0:
                lag.append((pa - pl + 180) % 360 - 180)
        r["arm_leg_phase_deg"] = [round(float(x), 0) for x in lag] or None
        e = [np.degrees(np.arccos(np.clip(((c["elbow"][s] - c["shoulder"][s]) * (c["wrist"][s] - c["elbow"][s])).sum(1) / np.linalg.norm(
            c["elbow"][s] - c["shoulder"][s], axis=1) / np.linalg.norm(c["wrist"][s] - c["elbow"][s], axis=1), -1, 1)))[:n] for s in (0, 1)]
        r["elbow_deg"] = [round(float(np.mean(e)), 1), round(float(np.mean([np.ptp(x) for x in e])), 1)]
    if c.get("chest") is not None:
        yp, yc = yaw(c["pelvis"])[:n], yaw(c["chest"])[:n]
        r["yaw_pp_deg"] = {"pelvis": round(float(np.ptp(yp)), 1), "chest": round(float(np.ptp(yc)), 1)}
        if np.ptp(yp) > 1 and np.ptp(yc) > 1:
            r["chest_vs_pelvis_deg"] = round(float(abs((first_harmonic(yc)[1] - first_harmonic(yp)[1] + 180) % 360 - 180)), 0)
        if c.get("head") is not None:
            up = c["head"][:n, :, 2]
            r["head_tilt_pp_deg"] = round(float(np.degrees(np.ptp(np.arctan2(-up[:, 1], up[:, 2])))), 1)
    return r


def yaw(R):
    return np.unwrap(np.degrees(np.arctan2(R[:, 1, 0], R[:, 0, 0])), period=360)


def qdeg(a, b):
    return np.degrees(2 * np.arccos(np.clip(np.abs((a * b).sum(-1)), 0, 1)))


def seam(c):
    """Closing frame against the first one: worst bone (deg), hip offset (mm), and the jump of the angular speed across the seam."""
    worst = max((float(qdeg(q[0], q[-1])) for q in c["rot"].values()), default=0.0)
    h = (c["hip"][0] + c["hip"][1]) / 2
    d = h[-1] - h[0]
    if c.get("travel"):
        d = d.copy()
        d[1] = 0.0
    P = np.concatenate([c["ankle"], c["knee"]] + ([c["wrist"]] if c.get("wrist") is not None else []))
    vb, va = P[:, -1] - P[:, -2], P[:, 1] - P[:, 0]
    inner = np.linalg.norm(np.diff(P, n=2, axis=1), axis=2)
    j = np.linalg.norm(va - vb, axis=1)
    flips = sum(int(((q[1:] * q[:-1]).sum(1) < 0).sum()) for q in c["rot"].values())
    return {"seam_deg": round(worst, 3), "seam_mm": round(float(np.linalg.norm(d) * MM), 2),
            "seam_speed_ratio": round(float((j / np.maximum(np.percentile(inner, 95, axis=1), 1e-4)).max()), 2), "quat_flips": flips}


# ------------------------------------------------------------------ actions
def com(c):
    """Whole-body centre of mass from joint positions (de Leva segment masses; the feet and hands go with the shank and forearm ends)."""
    h, k, a = c["hip"], c["knee"], c["ankle"]
    m = (h[0] + h[1]) / 2
    sh = (c["shoulder"][0] + c["shoulder"][1]) / 2
    top = sh + (sh - m) * 0.35
    P = MASS["trunk"] * (m * 0.45 + sh * 0.55) + MASS["head"] * top
    w = MASS["trunk"] + MASS["head"]
    for s in (0, 1):
        for ma, p in ((MASS["thigh"], h[s] * 0.59 + k[s] * 0.41), (MASS["shank"], k[s] * 0.55 + a[s] * 0.45), (MASS["foot"], a[s]),
                      (MASS["uarm"], c["shoulder"][s] * 0.42 + c["elbow"][s] * 0.58), (MASS["farm"], c["elbow"][s] * 0.35 + c["wrist"][s] * 0.65)):
            P = P + ma * p
            w += ma
    return P / w


def jump(c):
    """Airborne time, rise and the gravity the flight shows. Physics: time = sqrt(8 h / g)."""
    low = np.min([p[:, :, 2].min(1) for p in c["sole"]], 0) * MM
    air = low > 12.0
    if not air.any():
        return {"error": "never airborne"}
    i = int(np.argmax(air))
    j = i + int(np.argmin(air[i:])) if not air[i:].all() else len(air)
    C = com(c) * c["leg_m"]
    t = np.arange(len(air)) / c["fps"]
    a, b = i, j - 1
    if b - a < 3:
        return {"error": "airborne for fewer than 4 frames"}
    k = np.polyfit(t[a:b + 1], C[a:b + 1, 2], 2)
    ga = -2 * k[0]
    # the flight starts between frames i-1 and i: use the parabola's own top above the last ground frame
    top = np.polyval(k, -k[1] / (2 * k[0]))
    rise = top - (C[max(i - 1, 0), 2] + C[min(j, len(air) - 1), 2]) / 2
    v = np.diff(C[a:b + 1, 1]) * c["fps"]
    return {"air_frames": int(j - i), "air_s": round((j - i) / c["fps"], 3), "rise_m": round(float(rise), 3), "gravity": round(float(ga), 2),
            "time_vs_physics": round(float((j - i) / c["fps"] / np.sqrt(8 * max(rise, 1e-3) / G)), 2),
            "horizontal_dv": round(float(np.ptp(v)) if len(v) else 0.0, 3)}


def speeds(c, side):
    """Speed curves (per second) of the kinetic chain for a strike with one arm."""
    f = c["fps"]
    s = side
    y = {"hips": yaw(c["pelvis"]), "chest": yaw(c["chest"])}
    out = {k: np.abs(np.gradient(v) * f) for k, v in y.items()}
    for k, p in (("elbow", c["elbow"][s]), ("hand", c["wrist"][s])):
        out[k] = np.linalg.norm(np.gradient(p, axis=0), axis=1) * f
    return out


def attack(c, side, contact=None):
    """Order of the peak speeds, wind-up, spacing and settling of a strike."""
    v = speeds(c, side)
    n = c["n"]
    w = c["wrist"][side] - (c["hip"][0] + c["hip"][1]) / 2
    pk = int(np.argmax(v["hand"]))
    ct = contact if contact is not None else pk
    lo = max(0, pk - int(0.5 * c["fps"]))
    order = {k: int(lo + np.argmax(x[lo:min(ct + 2, n)])) for k, x in v.items()}
    h = v["hand"]
    fwd = -w[:, 1]
    wind = float(fwd[0] - fwd[:pk + 1].min()) * MM
    stop = {}
    for k, x in v.items():
        big = np.flatnonzero(x > 0.06 * x.max())
        stop[k] = int(big.max()) if len(big) else 0
    on = contacts({**c, "belt": 0.0})
    sl = np.concatenate(slide({**c, "belt": 0.0}, on))
    sl = sl[~np.isnan(sl)]
    d = np.linalg.norm(np.diff(c["wrist"][side], axis=0), axis=1)
    still = longest(d * MM < 0.05)
    return {"peak_frame": order, "sequence_ok": order["hips"] <= order["chest"] <= order["hand"] and order["hips"] < order["hand"],
            "hips_lead_ms": round((order["hand"] - order["hips"]) / c["fps"] * 1000), "windup_mm": round(wind, 0), "hand_peak_m_s": round(float(h.max() * c["leg_m"]), 2),
            "spacing_contrast": round(float(h.max() / max(np.mean(h), 1e-6)), 2), "stop_frame": stop, "stop_spread": int(np.ptp(list(stop.values()))),
            "frozen_frames": still, "slide_mm_p95": round(float(np.percentile(sl, 95)), 2) if len(sl) else None, **limits(c)}


def longest(m):
    best = k = 0
    for x in m:
        k = k + 1 if x else 0
        best = max(best, k)
    return int(best)


def limits(c):
    """Knees and elbows that bend the wrong way (deg beyond straight)."""
    r = {}
    k = np.array([leg_angles(c, s)["knee"] for s in (0, 1)])
    r["knee_back_deg"] = round(float(max(-k.min(), 0)), 1)
    return r


def chain_lag(ang, fps):
    """ang [links, n] deg, root first: lag of every link behind the one before it, in seconds, from the cross-correlation of a loop."""
    n = ang.shape[1]
    out = []
    for a, b in zip(ang[:-1], ang[1:]):
        a, b = a - a.mean(), b - b.mean()
        cc = np.fft.irfft(np.fft.rfft(b) * np.conj(np.fft.rfft(a)), n)
        i = int(np.argmax(cc[: n // 2]))
        l, m, u = cc[i - 1], cc[i], cc[(i + 1) % n]
        out.append((i + 0.5 * (l - u) / (l - 2 * m + u + 1e-12)) / fps)
    return out


def idle(c):
    h = (c["hip"][0] + c["hip"][1]) / 2 * MM
    sh = (c["shoulder"][0] + c["shoulder"][1]) / 2 * MM
    low = [c["sole"][s] for s in (0, 1)]
    drift = max(float(np.linalg.norm(np.diff(p[:, :, :2], axis=0), axis=2).max()) for p in low) * MM
    d = np.linalg.norm(np.diff(c["wrist"][0], axis=0), axis=1) * MM
    return {"seconds": round((c["n"] - 1) / c["fps"], 2), "hip_sd_mm": [round(float(x), 1) for x in h.std(0)], "chest_sd_mm": [round(float(x), 1) for x in sh.std(0)],
            "foot_move_mm": round(drift, 2), "frozen_frames": longest(d < 0.02), **seam(c)}


# ------------------------------------------------------------------ quadruped
def quad(paw, belt, fps, tol=9.0):
    """paw {LH LF RH RF: [n, 3] lowest point}: duty factor, strike phase after LH, slide in mm per frame."""
    n = len(paw["LH"]) - 1
    out, t0 = {}, None
    for k in ("LH", "LF", "RF", "RH"):
        P = paw[k]
        d = np.abs(np.diff(P[:, 1]) * fps - belt)
        v = np.minimum(np.r_[d[-1], d], np.r_[d, d[0]])
        on = (P[:, 2] * MM < tol) & (v < 0.45 * max(belt, 0.5))
        st = strikes(on, True)
        if not st:
            out[k] = None
            continue
        a, l_ = max(st, key=lambda q: q[1])
        t0 = a if k == "LH" else t0
        d = np.array([np.hypot(P[i + 1, 0] - P[i, 0], P[i + 1, 1] - P[i, 1] - belt / fps) for i in range(n) if on[i] and on[i + 1]]) * MM
        out[k] = {"duty": round(l_ / n, 3), "phase": round(((a - (t0 or 0)) / n) % 1.0, 3), "slide_mm_p95": round(float(np.percentile(d, 95)), 2) if len(d) else None}
    return out
