"""Readers of the three open gait data sets the bench is built on (host Python, numpy + scipy). Nothing here ships in the pack.

  milan  Lencioni et al. 2019, Sci Data 6:309, doi:10.6084/m9.figshare.c.4494755 (data CC0): full body, 45 subjects -> walking tables of the tool
  wbds   Fukuchi, Fukuchi, Duarte 2018, PeerJ 6:e4640, doi:10.6084/m9.figshare.5722711 (CC BY 4.0)               -> walking bands of the grader
  rbds   Fukuchi, Fukuchi, Duarte 2017, PeerJ 5:e3298, doi:10.6084/m9.figshare.4543435 (CC BY 4.0)               -> odd subjects tool, even subjects grader
Angles in degrees: flexion, dorsiflexion, toes up, forward lean, "this side up" and "this side forward" are positive. 0 % = foot strike.
"""
import csv
import glob
import os
import re

import numpy as np
from scipy.signal import butter, filtfilt, find_peaks

G = 9.81
P = np.linspace(0, 1, 101)


def deg(a, b):
    return np.degrees(np.arctan2(a, b))


def table(f, sep=None):
    with open(f) as h:
        head = [c.strip() for c in h.readline().rstrip("\n").split(sep)]
    return head, np.genfromtxt(f, skip_header=1, delimiter=sep)


def fill(x):
    n = np.isnan(x)
    if n.any():
        x = x.copy()
        x[n] = np.interp(np.flatnonzero(n), np.flatnonzero(~n), x[~n])
    return x


# ------------------------------------------------------------------ milan
def milan(src, cache=None):
    """Per-stride curves of adults 17-60: {channel: [stride, 101]} and per-stride scalars. Lengths in units of the standing hip-joint height H."""
    import scipy.io as sio
    if cache and os.path.isfile(cache):
        z = np.load(cache)
        return {k: z[k] for k in z.files if not k.startswith("m_")}, {k[2:]: z[k] for k in z.files if k.startswith("m_")}
    rows, meta = {}, {}
    for f in sorted(glob.glob(os.path.join(src, "Subject*.mat")), key=lambda p: int(re.search(r"(\d+)\.mat", p).group(1))):
        sid = int(re.search(r"(\d+)\.mat", f).group(1))
        s = sio.loadmat(f, struct_as_record=False, squeeze_me=True)["s"]
        if not 17 <= float(s.Age) <= 60:
            continue
        idx = {n.strip()[1:]: i for i, n in enumerate(s.MarkerVarName) if n.strip()[0] == "X"}

        def grab(M, n, sgn, side):
            a = np.asarray(M, float)[idx[n]:idx[n] + 3]
            return np.array([a[0] * sgn, a[1], a[2] * sgn * side])  # forward, up, lateral (+ towards the stride leg)

        def pelvis(M, sgn, side, ip, co):
            """ASIS, PSIS and the hip joint centres by the regression of Harrington et al. 2007."""
            ai, ac, ps = grab(M, ip + "Asis", sgn, side), grab(M, co + "Asis", sgn, side), grab(M, "Psis", sgn, side)
            ma = (ai + ac) / 2
            pw, pd = np.linalg.norm(ai - ac, axis=0).mean(), np.linalg.norm(ma - ps, axis=0).mean()
            x = (ma - ps) / np.linalg.norm(ma - ps, axis=0)
            z = ai - ac
            z = z - (z * x).sum(0) * x
            z /= np.linalg.norm(z, axis=0)
            y = np.cross(z.T, x.T).T
            y = y * np.sign(y[1])
            h = {k: ma + x * (-0.24 * pd - 0.0099) + y * (-0.30 * pw - 0.0109) + z * m * (0.33 * pw + 0.0073) for k, m in ((ip, 1), (co, -1))}
            return ai, ac, ps, ma, h

        st = np.asarray(s.StandingData.Marker, float).reshape(-1, 1)
        sg = np.sign(st[idx["RxToe1"]] - st[idx["RxHeel"]])[0]
        S = {}
        for side, ip, co in ((1, "Rx", "Lx"), (-1, "Lx", "Rx")):
            ai, ac, ps, ma, h = pelvis(st, sg, side, ip, co)
            g = lambda n: grab(st, n, sg, side)  # noqa: E731,B023
            he, to, me, c7, si, sc, kn, an = (g(n) for n in (ip + "Heel", ip + "Toe1", ip + "Meta5", "C7", ip + "Should", co + "Should", ip + "LatCon", ip + "LatMal"))
            S[ip] = {"foot": deg(me[1] - he[1], me[0] - he[0])[0], "toe": deg(to[1] - me[1], to[0] - me[0])[0], "tilt": deg(ps[1] - ma[1], ma[0] - ps[0])[0],
                     "list": deg(ai[1] - ac[1], ai[2] - ac[2])[0], "tl": deg(si[1] - sc[1], si[2] - sc[2])[0], "lean": deg(c7[0] - ps[0], c7[1] - ps[1])[0],
                     "H": h[ip][1][0], "pel": ((ma + ps) / 2)[1][0],
                     "knee": (deg((kn - h[ip])[0], -(kn - h[ip])[1]) - deg((an - kn)[0], -(an - kn)[1]))[0]}
        H = (S["Rx"]["H"] + S["Lx"]["H"]) / 2
        for d in np.atleast_1d(s.Data):
            M = np.asarray(d.Marker, float)
            if d.Task.strip() != "Walking" or np.isnan(M).any():
                continue
            n, fs = M.shape[1], float(s.KinFreq)
            ip, co, side = ("Rx", "Lx", 1) if d.Foot.strip() == "RX" else ("Lx", "Rx", -1)
            b, a = butter(2, min(10 / (fs / 2), 0.9))
            M = filtfilt(b, a, M, axis=1, padlen=min(15, n - 1))
            sgn = np.sign(M[idx["Psis"], -1] - M[idx["Psis"], 0])
            g = lambda k: grab(M, k, sgn, side)  # noqa: E731,B023
            ai, ac, ps, ma, h = pelvis(M, sgn, side, ip, co)
            T, t, q = (n - 1) / fs, np.linspace(0, 1, n), S[ip]
            R = lambda y: np.interp(P, t, y)  # noqa: E731,B023
            kn, an, he, to, me, an2 = (g(k) for k in (ip + "LatCon", ip + "LatMal", ip + "Heel", ip + "Toe1", ip + "Meta5", co + "LatMal"))
            pc = (ma + ps) / 2
            fwd = pc[0] - np.linspace(pc[0][0], pc[0][-1], n)
            mid = (np.mean(an[2][int(.1 * n):int(.5 * n)]) + np.mean(an2[2][int(.6 * n):])) / 2
            si, sc, c7 = g(ip + "Should"), g(co + "Should"), g("C7")

            def arm(s_, e_, w_, m):
                u, f_ = e_ - s_, w_ - e_
                cu = (u * f_).sum(0) / np.linalg.norm(u, axis=0) / np.linalg.norm(f_, axis=0)
                return deg(u[0], -u[1]), deg(u[2] * m, -u[1]), np.degrees(np.arccos(np.clip(cu, -1, 1)))
            a1, a2 = arm(si, g(ip + "Elbow"), g(ip + "Wrist"), 1), arm(sc, g(co + "Elbow"), g(co + "Wrist"), -1)
            am = []
            for x, y in zip(a1, a2):  # both arms on the phase of their own leg
                z = (R(x)[:-1] + np.roll(R(y)[:-1], -50)) / 2
                am.append(np.append(z, z[0]))
            th, sh = deg((kn - h[ip])[0], -(kn - h[ip])[1]), deg((an - kn)[0], -(an - kn)[1])
            val = {"thigh": R(th), "shank": R(sh), "foot": R(deg(me[1] - he[1], me[0] - he[0])) - q["foot"], "toe": R(deg(to[1] - me[1], to[0] - me[0])) - q["toe"],
                   "up": (R(pc[1]) - q["pel"]) / H, "lat": R(pc[2] - np.linspace(0, pc[2][-1] - pc[2][0], n) - mid) / H, "fwd": R(fwd - fwd.mean()) / H,
                   "tilt": R(deg(ps[1] - ma[1], ma[0] - ps[0])) - q["tilt"], "list": R(deg(ai[1] - ac[1], ai[2] - ac[2])) - q["list"],
                   "rot": R(deg(ai[0] - ac[0], ai[2] - ac[2])), "lean": R(deg(c7[0] - ps[0], c7[1] - ps[1])) - q["lean"],
                   "tlist": R(deg(si[1] - sc[1], si[2] - sc[2])) - q["tl"], "trot": R(deg(si[0] - sc[0], si[2] - sc[2])), "arm": am[0], "abd": am[1], "elbow": am[2]}
            fz = np.nan_to_num(np.asarray(d.Grf, float)[1])
            on = np.flatnonzero(fz > 20)
            for k, x in val.items():
                rows.setdefault(k, []).append(x)
            v = float(d.speed)
            for k, x in {"sid": sid, "vhat": v / np.sqrt(G * H), "cycle": T * np.sqrt(G / H), "step": float(d.strideLength) / H / 2, "width": float(d.stepWidth) / H,
                         "stance": (on.max() - on.min() + 1) / float(s.GrfFreq) / T if len(on) else np.nan, "stand_knee": q["knee"]}.items():
                meta.setdefault(k, []).append(x)
    rows, meta = {k: np.array(x) for k, x in rows.items()}, {k: np.array(x) for k, x in meta.items()}
    if cache:
        np.savez(cache, **rows, **{"m_" + k: x for k, x in meta.items()})
    return rows, meta


# ------------------------------------------------------------------ wbds
def wbds(src):
    """Overground walking of the young adults: {speed letter: (curves {channel: [subject, 101]}, vhat list, stance list)}."""
    info = list(csv.DictReader(open(os.path.join(src, "WBDSinfo.csv"), encoding="utf-8-sig")))
    young = {int(r["Subject"]) for r in info if r["AgeGroup"] == "Young"}
    leg = {int(r["Subject"]): float(r["LegLength"]) for r in info}
    out = {}
    for sp in "SCF":
        ch, vh, stance = {}, [], []
        for f in sorted(glob.glob(os.path.join(src, "ang", f"*walkO{sp}ang.txt"))):
            s = int(re.search(r"WBDS(\d+)", f).group(1))
            head, d = table(f)
            if s not in young or len(d) < 101 or np.isnan(d[:101]).any():
                continue
            i = {c: k for k, c in enumerate(head)}
            q = lambda n: (d[:101, i["R" + n]] + d[:101, i["L" + n]]) / 2  # noqa: E731,B023
            pt = q("PelvisAngleZ")
            val = {"thigh": q("HipAngleZ") - pt, "hip": q("HipAngleZ") - pt.mean(), "knee": q("KneeAngleZ"), "ankle": q("AnkleAngleZ"),
                   "foot": q("FootAngleZ"), "tilt": pt - pt.mean()}
            for n, c in (("list", "X"), ("rot", "Y")):
                # "this side up / forward" for either leg: the data set already mirrors the left side
                val[n] = sum(d[:101, i[a + "PelvisAngle" + c]] - d[:101, i[a + "PelvisAngle" + c]].mean() for a in "RL") / 2
            for n, x in val.items():
                ch.setdefault(n, []).append(x)
            v = [float(r["GaitSpeed(m/s)"]) for r in info if int(r["Subject"]) == s and re.search(rf"walkO\d+{sp}\.c3d", r["FileName"])
                 and r["GaitSpeed(m/s)"] not in ("--", "")]
            vh.append(np.mean(v) / np.sqrt(G * leg[s]))
            kf = os.path.join(src, "knt", os.path.basename(f).replace("ang", "knt"))
            if os.path.isfile(kf):
                kh, kd = table(kf)
                stance += [stance_ratio(kd[:101, kh.index(c)], 80) for c in ("RGRFY", "LGRFY")]
        out[sp] = ({n: np.array(x) for n, x in ch.items()}, np.array(vh), np.array([x for x in stance if x]))
    return out


def stance_ratio(y, last):
    y = np.nan_to_num(y)
    if y.max() <= 1:
        return None
    on = np.flatnonzero(y > 0.05 * y.max())
    return (on[on < last].max() + 0.5) / 100


# ------------------------------------------------------------------ rbds
def rbds(src, parity):
    """Treadmill running of the subjects with odd (1) or even (0) numbers: {'25': (curves, stance list, cycle s list)}. Pelvis from 12 marker files."""
    raw = {}
    for f in sorted(glob.glob(os.path.join(src, "*processed.txt"))):
        s = int(re.search(r"RBDS(\d+)", f).group(1))
        if s % 2 != parity:
            continue
        head, d = table(f, "\t")
        for i, c in enumerate(head):
            if i < d.shape[1]:
                raw.setdefault(c, {})[s] = d[:101, i]
    out = {}
    for sp in ("25", "35", "45"):
        pel, cyc = {}, []
        for f in sorted(glob.glob(os.path.join(src, f"*runT{sp}markers.txt"))):
            s = int(re.search(r"RBDS(\d+)", f).group(1))
            if s % 2 == parity:
                for side, (q, T) in _run_cycles(f).items():
                    c = raw.get(f"{side}hipAngZ{sp}", {}).get(s)
                    if c is None or np.isnan(c).any():
                        continue
                    # the marker cycles start at the most forward heel; put them on the force-plate phase with the hip curve (correlation > 0.99)
                    w = q["thigh_cluster"] + q["tilt"]
                    cc = [np.corrcoef(np.roll(w, -k), c[:100])[0, 1] for k in range(100)]
                    if max(cc) < 0.98:
                        continue
                    for n, x in q.items():
                        pel.setdefault(n, []).append(np.roll(x, -int(np.argmax(cc))))
                    cyc.append(T)
        pel = {n: np.array(x) for n, x in pel.items()}
        tilt = np.append(pel["tilt"].mean(0), pel["tilt"].mean(0)[0])
        ch = {}
        for n, c in (("hip", "hip"), ("knee", "knee"), ("ankle", "ankle")):
            r_, l_ = raw[f"R{c}AngZ{sp}"], raw[f"L{c}AngZ{sp}"]
            x = np.array([(r_[s] + l_[s]) / 2 for s in sorted(r_) if s in l_])
            ch[n] = x[~np.isnan(x).any(1)]
        ch["thigh"] = ch["hip"] - tilt
        ch["shank"] = ch["thigh"] - ch["knee"]
        ch["foot"] = ch["shank"] + ch["ankle"]
        ch["foot"] = ch["foot"] - ch["foot"].mean(0)[14:19].mean()  # shoe marker offset: the sole is flat at 14-18 %
        ch.update({n: np.c_[x, x[:, :1]] for n, x in pel.items() if n in ("up", "lat", "fwd", "tilt", "list", "rot")})
        st = [stance_ratio(y, 60) for side in "RL" for y in raw[f"{side}grfY{sp}"].values()]
        out[sp] = (ch, np.array([x for x in st if x]), np.array(cyc))
    return out


def _run_cycles(f, fs=150.0):
    head, d = table(f, "\t")
    m = {c: d[:, i] for i, c in enumerate(head) if i < d.shape[1]}
    b, a = butter(2, 12 / (fs / 2))
    g = lambda k: np.array([filtfilt(b, a, fill(m[k + ax])) for ax in "XYZ"])  # noqa: E731
    try:
        ra, la, rp, lp = (g(q) for q in ("R.ASIS", "L.ASIS", "R.PSIS", "L.PSIS"))
    except (KeyError, ValueError):
        return {}
    pel, A, Q, out = (ra + la + rp + lp) / 4000, (ra + la) / 2, (rp + lp) / 2, {}
    for side, sg, (ip, co) in (("R", 1, (ra, la)), ("L", -1, (la, ra))):
        try:
            he, tt, tb = g(side + ".Heel.Bottom"), g(side + ".Thigh.Top.Lateral"), g(side + ".Thigh.Bottom.Lateral")
        except (KeyError, ValueError):
            continue
        S = {"up": pel[1], "lat": sg * pel[2], "fwd": pel[0], "tilt": deg(Q[1] - A[1], A[0] - Q[0]), "list": deg(ip[1] - co[1], np.abs(ip[2] - co[2])),
             "rot": deg(ip[0] - co[0], np.abs(ip[2] - co[2])), "thigh_cluster": deg(tb[0] - tt[0], tt[1] - tb[1])}
        h = he[0] - pel[0] * 1000
        pk = find_peaks(h, distance=int(fs * .45), prominence=100)[0]
        T = np.median(np.diff(pk))
        acc = {k: [] for k in S}
        for i, j in zip(pk[:-1], pk[1:]):
            if abs(j - i - T) <= .1 * T:
                t = np.linspace(i, j, 101)[:100]
                for k in S:
                    acc[k].append(np.interp(t, np.arange(len(h)), S[k]))
        q = {k: np.median(x, 0) for k, x in acc.items()}
        for k in ("up", "lat", "fwd"):
            q[k] = q[k] - q[k].mean()
        out[side] = (q, T / fs)
    return out
