"""Known answers and seeded faults for the grader itself: a tube with two / three bones, no Blender and no pack tool needed.

Run: python tests/weights_bench/test_wb_grade.py       PASS / FAIL per check, exit 1 on a failure.
"""
import json
import os
import shutil
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wb_grade as G  # noqa: E402
import wb_lib as L  # noqa: E402

bad = 0


def check(name, ok, info=""):
    global bad
    bad += not ok
    print(("PASS " if ok else "FAIL ") + name + (f"  [{info}]" if info != "" else ""))


def tube(r=0.05, z0=-0.5, z1=0.5, seg=32, rings=101, at=(0, 0, 0)):
    a = np.arange(seg) * 2 * np.pi / seg
    z = np.linspace(z0, z1, rings)
    V = np.stack([np.tile(r * np.cos(a), rings), np.tile(r * np.sin(a), rings), np.repeat(z, seg)], 1)
    q = lambda k, i: k * seg + i % seg
    P = [(q(k, i), q(k, i + 1), q(k + 1, i + 1), q(k + 1, i)) for k in range(rings - 1) for i in range(seg)]
    n = len(V)
    V = np.concatenate([V, [[0, 0, z0], [0, 0, z1]]])
    T = [t for p in P for t in ((p[0], p[1], p[2]), (p[0], p[2], p[3]))]
    T += [(n, q(0, i + 1), q(0, i)) for i in range(seg)] + [(n + 1, q(rings - 1, i), q(rings - 1, i + 1)) for i in range(seg)]
    return V + np.array(at), np.array(T)


def case(root, name, V, T, W, head, tail, par, poses, isl=None, parts=(), src=None):
    d = os.path.join(root, name)
    os.makedirs(d, exist_ok=True)
    n = len(V)
    D = np.array([p.pop("D") for p in poses])
    np.savez(os.path.join(d, "case.npz"), V=V, T=T, E=L.edges_of(T), W=W, isl=np.zeros(n, int) if isl is None else isl, src=np.arange(n) if src is None else src,
             D=D, head=head, tail=tail, parent=np.array(par), weld=L.weld_ids(V, 1e-6))
    info = dict(name=name, set="dev", kind="synthetic", truth="analytic", H=1.75, bones=[f"b{i}" for i in range(len(par))], parts=list(parts), merge={},
                poses=poses, notes=[], verts=n, tris=len(T), front=[0, -1, 0], bone_map=None)
    with open(os.path.join(d, "case.json"), "w", encoding="utf-8") as f:
        json.dump(info, f)
    return d


def smooth(z, h):
    x = np.clip((z + h) / (2 * h), 0, 1)
    return x * x * (3 - 2 * x)


def main():
    root = tempfile.mkdtemp(prefix="wbgrade_", dir=os.environ.get("STUDIO_TEST_TMP"))
    try:
        run(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ALL PASS" if not bad else f"FAILED: {bad}")
    sys.exit(bool(bad))


def run(root):
    r = 0.05
    # library
    V, T = tube(r)
    check("ring area of a tube", abs(L.loop_area(L.ring_pts(V, L.ring(V, T, np.array([0, 0, 0.003]), np.array([0, 0, 1.0]), np.zeros(3)))) / (np.pi * r * r) - 1) < 0.01)
    check("volume of a closed tube", abs(L.closed_volume(V, T, L.boundary(T), L.loop_ids(L.boundary(T))) / (np.pi * r * r) - 1) < 0.01)
    t = T[(np.abs(V[T][:, :, 2]) < 0.105).all(1)]
    B = L.boundary(t)
    check("volume of an open piece closed by fans", abs(L.closed_volume(V + 7.0, t, B, L.loop_ids(B)) / (np.pi * r * r * 0.2) - 1) < 0.01)
    g = np.random.default_rng(0)
    P = np.repeat(g.random((500, 3)), 3, 0) + g.normal(0, 1e-8, (1500, 3))
    check("near-coincident vertices weld", len(np.unique(L.weld_ids(P, 1e-5))) == 500, len(np.unique(L.weld_ids(P, 1e-5))))
    head = np.array([[0, 0, -0.5], [0, 0, 0.0]])
    D = L.fk(head, [-1, 0], {1: [L.rot((0, 1, 0), 90)]})
    check("rotation about the joint keeps the joint", np.allclose(D[1] @ [0, 0, 0, 1], [0, 0, 0, 1]) and np.allclose((D[1] @ [0, 0, 1, 1])[:3], [1, 0, 0]))
    A = g.random((50, 3))
    check("rigid residual: rigid = 0, bent > 0", L.rigid_residual(A, A @ L.rot((1, 2, 3), 77).T + 4) < 1e-9 and L.rigid_residual(A, A * [1, 1, 1.5]) > 0.05)

    # two bones, one bend and one twist
    W = np.zeros((len(V), 2))
    W[:, 1] = smooth(V[:, 2], 0.05)
    W[:, 0] = 1 - W[:, 1]
    tail = np.array([[0, 0, 0.0], [0, 0, 0.5]])
    J = lambda kind: dict(c=[0, 0, 0], a=[0, 0, 1], r=r, limb=[0, 1], kind=kind)
    poses = lambda: [dict(name="bend", group="elbow", moved=[1], joints=[J("bend")], first=[1], D=D),
                     dict(name="twist", group="roll", moved=[1], joints=[J("twist")], first=[1], D=L.fk(head, [-1, 0], {1: [L.rot((0, 0, 1), 90)]}))]
    d = case(root, "tube", V, T, W, head, tail, [-1, 0], poses())
    nm = ["b0", "b1"]
    b = G.grade(d, W, nm)
    p = {q["name"]: q for q in b["poses"]}
    check("truth against itself is zero", b["l1"] == 0 and b["mean"]["rms_mm"] == 0 and b["bleed"] == 0 and b["worst"]["leak_mm"] == 0)
    check("bend 90 at a 50/50 ring: area = cos(45)", abs(p["bend"]["ring_area"] - np.cos(np.pi / 4)) < 0.02, round(p["bend"]["ring_area"], 3))
    check("twist 90 at a 50/50 ring: area = cos(45)^2", abs(p["twist"]["ring_area"] - 0.5) < 0.02, round(p["twist"]["ring_area"], 3))
    check("a wide band loses more volume", G.grade(d, np.stack([1 - smooth(V[:, 2], 0.12), smooth(V[:, 2], 0.12)], 1), nm)["mean"]["vol_loss"] > b["mean"]["vol_loss"] + 0.02)
    H = np.stack([V[:, 2] < 0, V[:, 2] >= 0], 1).astype(float)
    h = G.grade(d, H, nm)
    check("a hard cut stretches more", h["mean"]["stretch_p99"] > 1.5 * b["mean"]["stretch_p99"], (round(h["mean"]["stretch_p99"], 2), round(b["mean"]["stretch_p99"], 2)))
    z = W.copy()
    z[:100] = 0
    q = G.grade(d, z, nm)
    check("vertices without weight are counted", abs(q["hygiene"]["unweighted"] - 100 / len(V)) < 1e-9 and q["hygiene"]["not_normal"] > 0)
    q = G.grade(d, np.concatenate([W * 0.9, np.full((len(V), 1), 0.1)], 1), nm + ["ctrl"])
    check("weight on control bones is counted", abs(q["hygiene"]["control"] - 0.1) < 1e-6 and q["l1"] < 1e-6)
    q = G.grade(d, np.full((len(V), 2), 0.5), nm)
    check("L1 of half-half against a mostly hard truth is near 0.5", 0.44 < q["l1"] < 0.5, round(q["l1"], 3))

    # leak: a second tube 20 mm away takes 10 % of the moving bone
    V2, T2 = tube(r, 0.05, 0.45, at=(0.12, 0, 0))
    Va, Ta = np.concatenate([V, V2]), np.concatenate([T, T2 + len(V)])
    Wa = np.zeros((len(Va), 3))
    Wa[:len(V), :2] = W
    Wa[len(V):, 2] = 1
    hd, tl = np.concatenate([head, [[0.12, 0, 0.05]]]), np.concatenate([tail, [[0.12, 0, 0.45]]])
    d = case(root, "leak", Va, Ta, Wa, hd, tl, [-1, 0, 0], [dict(name="bend", group="elbow", moved=[1], joints=[J("bend")], first=[1], D=L.fk(hd, [-1, 0, 0], {1: [L.rot((0, 1, 0), 90)]}))])
    nm3 = ["b0", "b1", "b2"]
    Wl = Wa.copy()
    Wl[len(V):] = (0, 0.1, 0.9)
    q0, q = G.grade(d, Wa, nm3), G.grade(d, Wl, nm3)
    far = max(np.linalg.norm(0.1 * ((np.array([x, y, z_]) @ L.rot((0, 1, 0), 90).T) - [x, y, z_])) for x, y, z_ in V2[np.linalg.norm(V2, axis=1) > 0.15]) * 1000
    check("a leak is measured in mm", q0["worst"]["leak_mm"] < 0.01 and abs(q["worst"]["leak_mm"] - far) < 0.5, (round(q["worst"]["leak_mm"], 1), round(far, 1)))
    Wg = Wa.copy()
    Wg[:len(V)][V[:, 2] > 0.3] = (0.1, 0.9, 0)
    check("a moved limb that lags is measured", G.grade(d, Wg, nm3)["mean"]["lag_mm"] > 20 and q0["mean"]["lag_mm"] < 0.01)

    # loose parts: a box that must stay rigid and a soft band on the skin
    from itertools import product
    box = np.array(list(product((-0.02, 0.02), (0.052, 0.07), (-0.04, 0.04))))
    f = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
    band = np.nonzero(np.abs(V[:, 2]) < 0.031)[0]
    new = np.full(len(V), -1)
    new[band] = np.arange(len(band))
    tb = new[T[(new[T] >= 0).all(1)]]
    Vb = np.concatenate([V, box, V[band] * [1.1, 1.1, 1]])
    Tb = np.concatenate([T, f + len(V), tb + len(V) + 8])
    Wb = np.concatenate([W, np.tile([1.0, 0], (8, 1)), W[band]])
    isl = np.concatenate([np.zeros(len(V), int), np.full(8, 1), np.full(len(band), 2)])
    src = np.concatenate([np.arange(len(V)), np.full(8, -1), band])
    d = case(root, "parts", Vb, Tb, Wb, head, tail, [-1, 0], poses(), isl, [dict(name="box", kind="rigid", hosts=["b0"]), dict(name="band", kind="soft", hosts=[])], src)
    q = {p["name"]: p for p in G.grade(d, Wb, nm)["parts"]}
    ws = Wb.copy()
    ws[len(V):len(V) + 8] = np.stack([1 - smooth(box[:, 2], 0.05), smooth(box[:, 2], 0.05)], 1)
    ws[len(V) + 8:] = (0, 1)
    s = {p["name"]: p for p in G.grade(d, ws, nm)["parts"]}
    check("rigid part: clean, and the smeared one bends", q["box"]["host_ok"] and q["box"]["bend_mm"] < 1e-6 and s["box"]["bend_mm"] > 5, round(s["box"]["bend_mm"], 1))
    check("soft band: stays on the skin, and the wrong one parts", q["band"]["part_mm"] < 8 and s["band"]["part_mm"] > 15, (round(q["band"]["part_mm"], 1), round(s["band"]["part_mm"], 1)))

    # soup: copies of a vertex with different weights tear
    lv = T.ravel()
    d = case(root, "soup", V[lv], np.arange(len(lv)).reshape(-1, 3), W[lv], head, tail, [-1, 0], poses())
    q0 = G.grade(d, W[lv], nm)
    noisy = np.clip(W[lv, 1] + g.normal(0, 0.05, len(lv)), 0, 1)
    q = G.grade(d, np.stack([1 - noisy, noisy], 1), nm)
    check("soup: equal copies hold, unequal copies tear", q0["seam_diff"] < 1e-6 and q0["seam_tear_mm"] < 1e-3 and q["seam_tear_mm"] > 5, round(q["seam_tear_mm"], 1))
    check("soup measures like the welded mesh", abs(q0["mean"]["ring_area"] - b["mean"]["ring_area"]) < 0.005 and abs(q0["mean"]["vol_loss"] - b["mean"]["vol_loss"]) < 0.005)


main()
