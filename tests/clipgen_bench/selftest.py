"""Known answers and seeded faults for metrics.py (host Python, numpy only, about a second). Nothing here uses the tool.

A synthetic walker is built from formulas: the feet are boxes that stand still on a moving belt, the joints follow the published mean curves where
the test needs them. Then one fault of known size goes in at a time and the metric that is responsible must read that size, the others must stay quiet.
Usage: python selftest.py
"""
import sys

import numpy as np

import metrics as M

N = M.norms()
FAIL = []


def check(name, ok, got):
    print(("PASS " if ok else "FAIL ") + name + f"  [{got}]")
    if not ok:
        FAIL.append(name)


def near(a, b, tol):
    return abs(a - b) <= tol


def walker(n=33, fps=30, beta=0.61, slide_mm=0.0, lift_mm=0.0, sink_mm=0.0, arms_with_same_leg=False, one_bump=False, spike=0.0, seam=0.0):
    """Feet planted on the belt for beta of the cycle; the knee follows the measured mean curve, the hip is placed above it by construction."""
    ref = N["walk"]["normal"]
    T = n / fps
    leg = 0.9
    belt = ref["vhat"] * np.sqrt(M.G / leg)  # leg lengths per second
    stride = belt * T
    f = np.arange(n + 1)
    ph = np.array(N["phase"]) / 100
    c = {"fps": fps, "leg_m": leg, "loop": True, "belt": belt, "n": n + 1, "rot": {}, "loc": {}}
    K = {k: [] for k in ("hip", "knee", "ankle", "shoulder", "elbow", "wrist", "foot", "sole")}
    for s in (0, 1):
        p = (f / n - 0.5 * s) % 1.0
        cur = {k: np.interp(p, ph, ref[k]["mean"]) for k in ("thigh", "knee", "ankle")}
        if one_bump:
            cur["knee"] = 5 + 52 * np.exp(-((p - 0.72) / 0.13) ** 2)
        if spike:
            cur["knee"] = cur["knee"].copy()
            cur["knee"][int(0.3 * n)] += spike
        if seam and s == 0:
            cur["knee"] = cur["knee"] + seam * (f == n)
        th, sh = np.radians(cur["thigh"]), np.radians(cur["thigh"] - cur["knee"])
        x = 0.1 if s == 0 else -0.1
        hip = np.stack([np.full(n + 1, x), np.zeros(n + 1), 0.97 + 0.02 * np.cos(4 * np.pi * (f / n - 0.3))], 1)
        knee = hip + 0.46 * np.stack([0 * th, -np.sin(th), -np.cos(th)], 1)
        ank = knee + 0.46 * np.stack([0 * sh, -np.sin(sh), -np.cos(sh)], 1)
        pit = np.radians(cur["ankle"]) + sh
        # the sole is placed on the belt independently of the leg: slide and joints are tested apart
        st = p < beta
        y = np.where(st, -0.35 * stride + stride * p, 0)
        sw = np.clip((p - beta) / (1 - beta), 0, 1)
        y = np.where(st, y, (-0.35 * stride + stride * beta) + (sw * sw * (3 - 2 * sw)) * (-stride * beta))
        z = np.where(st, 0, 0.09 * np.sin(np.pi * sw))
        y = y + np.where(st, slide_mm / M.MM * (p * n), 0)
        z = z + lift_mm / M.MM * st - sink_mm / M.MM * st
        box = np.array([[dx, dy, 0.0] for dx in (-0.04, 0.04) for dy in (0.05, -0.08, -0.2)])
        K["sole"].append(np.stack([np.full(n + 1, x), y, z], 1)[:, None] + box[None])
        K["foot"].append(np.stack([0 * pit, -np.cos(pit), np.sin(pit)], 1))
        arm = -20 * np.cos(2 * np.pi * (p - 0.0)) * (-1 if arms_with_same_leg else 1)
        a = np.radians(arm)
        sho = np.stack([np.full(n + 1, 2 * x), 0 * a, np.full(n + 1, 1.5)], 1)
        el = sho + 0.33 * np.stack([0 * a, -np.sin(a), -np.cos(a)], 1)
        wr = el + 0.28 * np.stack([0 * a, -np.sin(a + 0.4), -np.cos(a + 0.4)], 1)
        for k, v in (("hip", hip), ("knee", knee), ("ankle", ank), ("shoulder", sho), ("elbow", el), ("wrist", wr)):
            K[k].append(v)
        q = np.stack([np.cos((th - sh) / 2), np.sin((th - sh) / 2), 0 * th, 0 * th], 1)
        c["rot"][f"shank{s}"] = q
    for k, v in K.items():
        c[k] = np.array(v)
    yw = 5 * np.cos(2 * np.pi * f / n)
    R = lambda d: np.stack([np.stack([np.cos(np.radians(d)), -np.sin(np.radians(d)), 0 * d], 1), np.stack([np.sin(np.radians(d)), np.cos(np.radians(d)), 0 * d], 1),  # noqa: E731
                            np.stack([0 * d, 0 * d, 0 * d + 1], 1)], 1)
    c["pelvis"], c["chest"], c["head"] = R(yw), R(-yw), R(0 * yw)
    return c


def flight(rise=0.4, g=9.81, fps=60):
    """A body that leaves the ground and lands: the centre of mass is a true parabola for gravity g."""
    ta = np.sqrt(8 * rise / g)
    t = np.arange(int(1.6 * fps)) / fps
    z = np.where((t > 0.5) & (t < 0.5 + ta), rise - 0.5 * g * (t - 0.5 - ta / 2) ** 2, 0) / 0.9
    c = {"fps": fps, "leg_m": 0.9, "n": len(t), "belt": 0.0}
    base = {"hip": (0.1, 1.0), "knee": (0.1, 0.55), "ankle": (0.1, 0.08), "shoulder": (0.2, 1.55), "elbow": (0.25, 1.2), "wrist": (0.25, 0.95)}
    for k, (x, h) in base.items():
        c[k] = np.array([np.stack([np.full(len(t), x * sg), 0 * t, h + z], 1) for sg in (1, -1)])
    c["sole"] = [np.stack([np.full((len(t), 4), 0.1), np.tile([0.05, -0.1, 0.05, -0.1], (len(t), 1)), np.repeat(z[:, None], 4, 1)], 2)] * 2
    return c


def main():
    r = M.gait(walker(), "walk")
    check("clean walker: thigh, knee and ankle inside the band all the way", min(r["in_band"].values()) >= 0.99, r["in_band"])
    check("clean walker: no slide", r["slide_mm"]["max"] < 0.05, r["slide_mm"])
    check("clean walker: stance 0.61", all(near(x, 0.61, 0.035) for x in r["stance"]), r["stance"])
    check("clean walker: two knee peaks", r["knee_peaks"] == [2, 2], r["knee_peaks"])
    check("clean walker: closed seam, no pop", r["seam_deg"] < 0.01 and near(r["knee_pop"], 1.0, 0.35), (r["seam_deg"], r["knee_pop"]))
    check("clean walker: arms swing against the same-side leg", all(abs(x) < 25 for x in r["arm_leg_phase_deg"]), r["arm_leg_phase_deg"])
    check("clean walker: chest turns against the pelvis", r["chest_vs_pelvis_deg"] > 170, r["chest_vs_pelvis_deg"])
    check("clean walker: height curve in the right phase", r["bounce_phase_ok"], r["vertical"])
    for mm in (0.5, 1.0, 3.0, 8.0):
        s = M.gait(walker(slide_mm=mm), "walk")["slide_mm"]
        check(f"slide of {mm} mm per frame is read as that", near(s["p50"], mm, 0.08 + 0.05 * mm), s)
    c = walker()
    c["belt"] = None
    b = M.fit_belt(c)
    check("unknown ground speed is found within 1 %", near(b / walker()["belt"], 1, 0.01), round(b / walker()["belt"], 4))
    r = M.gait(walker(lift_mm=5), "walk")
    check("a foot that hovers 5 mm is seen", near(r["float_mm"], 5, 0.3), r["float_mm"])
    r = M.gait(walker(sink_mm=12), "walk")
    check("a foot 12 mm under the floor is seen", near(r["penetration_mm"], 12, 0.3), r["penetration_mm"])
    r = M.gait(walker(one_bump=True), "walk")
    check("a walk with one knee bend per step is seen", r["knee_peaks"] == [1, 1] and r["in_band"]["knee"] < 0.95, (r["knee_peaks"], r["in_band"]["knee"]))
    r = M.gait(walker(spike=14), "walk")
    check("a 14 deg knee pop is seen", r["knee_pop"] > 2.0, r["knee_pop"])
    r = M.gait(walker(seam=3), "walk")
    check("a 3 deg seam is read as that", near(r["seam_deg"], 3, 0.05), r["seam_deg"])
    r = M.gait(walker(arms_with_same_leg=True), "walk")
    check("arms swinging with the same-side leg are seen", all(abs(x) > 150 for x in r["arm_leg_phase_deg"]), r["arm_leg_phase_deg"])
    r = M.gait(walker(beta=0.52), "walk")
    check("a stance that is too short is read as that", all(near(x, 0.52, 0.035) for x in r["stance"]), r["stance"])
    for g in (9.81, 4.36, 16.0):
        j = M.jump(flight(g=g))
        check(f"flight under {g} m/s2 is read as that", near(j["gravity"], g, 0.05 * g) and near(j["rise_m"], 0.4, 0.03) and near(j["time_vs_physics"], np.sqrt(9.81 / g), 0.07), j)
    t = np.arange(60)
    for lag in (0.0, 2.0, 3.5):
        a = np.array([np.sin(2 * np.pi * (t - lag * i) / 60) * 10 for i in range(4)])
        got = M.chain_lag(a, 30)
        check(f"a chain with {lag} frames of drag per link is read as that", all(near(x * 30, lag, 0.1) for x in got), [round(x * 30, 2) for x in got])
    c = walker(n=40)
    R = lambda d: np.array([[[np.cos(x), -np.sin(x), 0], [np.sin(x), np.cos(x), 0], [0, 0, 1]] for x in np.radians(d)])  # noqa: E731
    sm = lambda u: u * u * (3 - 2 * u)  # noqa: E731
    for name, sh, ok in (("hips lead the hand by 4 frames", 4, True), ("the hand leads the hips", -4, False)):
        late = lambda k: np.clip((np.arange(41) - 10 - k) / 6.0, 0, 1)  # noqa: E731
        c["pelvis"], c["chest"] = R(50 * sm(late(0))), R(60 * sm(late(sh / 2)))
        w = np.zeros((41, 3))
        w[:, 1] = -0.7 * sm(late(sh))
        for k in ("hip", "knee", "ankle", "shoulder"):
            c[k] = np.repeat(c[k][:, :1], 41, 1)
        c["wrist"] = np.array([w + [0.3, 0, 1.3], w + [-0.3, 0, 1.3]])
        c["elbow"] = np.array([w * 0.5 + [0.3, 0, 1.3]] * 2)
        a = M.attack(c, 0)
        check(name, a["sequence_ok"] == ok, (a["peak_frame"], a["hips_lead_ms"]))
    beat = {"LH": 0.0, "LF": 0.22, "RH": 0.5, "RF": 0.72}
    n, belt = 40, 1.2
    paw = {}
    for k, a in beat.items():
        p = (np.arange(n + 1) / n - a) % 1
        st = p < 0.63
        str_ = belt * n / 30
        paw[k] = np.stack([0 * p, np.where(st, str_ * (p - 0.315), str_ * 0.315 - str_ * 0.63 * (p - 0.63) / 0.37), np.where(st, 0, 0.1 * np.sin(np.pi * (p - 0.63) / 0.37))], 1)
    q = M.quad(paw, belt, 30)
    check("quadruped beat and duty are read back", all(near(q[k]["phase"], beat[k], 0.026) and near(q[k]["duty"], 0.63, 0.04) and q[k]["slide_mm_p95"] < 0.01 for k in beat), q)
    print(f"{len(FAIL)} failed" if FAIL else "all passed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
