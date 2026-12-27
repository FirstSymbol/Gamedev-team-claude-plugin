"""Rebuild skills/motion-atlas/scripts/accad_neutral.json: blender -b --factory-startup -P tests/tools/accad_neutral.py   (full library installed)

Neutral frames of the ACCAD skeletons, whose zero pose is not an upright person: hinge axes from the movement, the rest from a standing recording.
"""
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
P = Path(__file__).resolve().parents[2] / "plugins/studio/skills"
sys.path[:0] = [str(P / "motion-atlas/scripts"), str(P / "blender-mcp/scripts")]
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix  # noqa: E402

import atlas_clip as T  # noqa: E402
from _gait import limb  # noqa: E402

C = T.C
OUT = P / "motion-atlas/scripts/accad_neutral.json"
STAND = {"M1": ("M1_A01", 60), "M2": ("M2_A01", 60), "F1": ("F1_A01", 40)}
MOVE = {"M1": ["M1_B03", "M1_C03", "M1_A08"], "M2": ["M2_B03", "M2_C03", "M2_E05", "M2_E06", "M2_Form1", "M2_G02"], "F1": ["F1_B03", "F1_C03", "F1_A08", "F1_D03"]}


def unit(v):
    return v / np.linalg.norm(v)


def body(src, ch):
    return {n: src.A.T @ ch[n] @ src.A for n in ch}


out = {}
for who, (cid, f) in STAND.items():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    src, ch, heads, hz, facts, temp = T.load(cid, None, None, None, None, None)
    r = src.roles; Q0 = {n: m[f] for n, m in body(src, ch).items()}; P0 = {n: src.b(heads[n][f]) for n in heads}
    rest = {n: src.b(np.array(src.B[n].head_local)) for n in src.B.keys()}
    acc = {k: [] for k in ("shank.L", "shank.R", "farm.L", "farm.R")}
    for m in MOVE[who]:
        try: s2, c2, h2, *_, t2 = T.load(m, None, None, None, None, None)
        except Exception as e: print("skip", m, e); continue
        b2 = body(s2, c2)
        for s in "LR":
            for lo, up in (("shank", "thigh"), ("farm", "uarm")):
                acc[f"{lo}.{s}"].append((b2[r[f"{up}.{s}"]], b2[r[f"{lo}.{s}"]]))
        bpy.data.objects.remove(t2)
    F = {}
    hip = P0[r["thigh.L"]] - P0[r["thigh.R"]]
    psi = math.atan2(hip[1], hip[0]); Y = T.yaw(np.array([psi]))[0]
    print(who, "heading", round(math.degrees(psi), 1))
    for k in ("pelvis", "head", "clav.L", "clav.R"): F[k] = Q0[r[k]].T @ Y
    for i, n in enumerate(r["spine"]): F[f"spine.{i}"] = Q0[n].T @ Y
    for i, n in enumerate(r["neck"]): F[f"neck.{i}"] = Q0[n].T @ Y
    for s in "LR":
        for up, lo, end, sg in (("thigh", "shank", "foot", 1), ("uarm", "farm", "hand", -1)):
            A = np.concatenate([a for a, _ in acc[f"{lo}.{s}"]]); B = np.concatenate([b for _, b in acc[f"{lo}.{s}"]])
            # flexion measured from the straight limb: take out the bend and twist of the zero pose with the directions of the bones
            d1, d2 = unit(rest[r[f"{lo}.{s}"]] - rest[r[f"{up}.{s}"]]), unit(rest[r[f"{end}.{s}"]] - rest[r[f"{lo}.{s}"]])
            u, l = A @ d1, B @ d2
            c = np.cross(u, l); sn = np.linalg.norm(c, axis=1)
            ok = (sn > math.sin(math.radians(35)))
            ax = np.einsum("nji,nj->ni", A, c / np.maximum(sn, 1e-9)[:, None])[ok]  # hinge seen from the upper segment
            w = np.linalg.eigh(ax.T @ ax)
            h = w[1][:, -1]; h = h * np.sign((ax @ h).sum())
            spread = math.degrees(math.sqrt(max(1 - w[0][-1] / len(ax), 0)))
            h = h * sg
            F[f"{up}.{s}"] = limb(d1, h)
            x_u = Q0[r[f"{up}.{s}"]] @ F[f"{up}.{s}"][:, 0]
            F[f"{lo}.{s}"] = limb(d2, Q0[r[f"{lo}.{s}"]].T @ x_u)
            face = -np.cross(Q0[r[f"{up}.{s}"]] @ d1, x_u)
            print("  ", up, s, "hinge spread deg", round(spread, 1), "frames", int(ok.sum()), "stand: direction", np.round(Y.T @ Q0[r[f"{up}.{s}"]] @ d1, 2).tolist(), "hinge", np.round(Y.T @ x_u, 2).tolist())
        F[f"hand.{s}"] = Q0[r[f"hand.{s}"]].T @ Q0[r[f"farm.{s}"]] @ F[f"farm.{s}"]
        v = P0[r[f"toe.{s}"]] - P0[r[f"foot.{s}"]]
        Yf = T.yaw(np.array([math.atan2(v[0], -v[1])]))[0]
        print("   foot heading", s, round(math.degrees(math.atan2(v[0], -v[1]) - psi), 1), "old rest F vs new (deg):", {k: round(math.degrees(math.acos(max(-1, min(1, (np.trace(F[f'{k}.{s}'].T @ src.F[f'{k}.{s}']) - 1) / 2)))), 1) for k in ("thigh", "shank", "uarm", "farm")})
        for k in ("foot", "toe"): F[f"{k}.{s}"] = Q0[r[f"{k}.{s}"]].T @ Yf
    out[who] = {k: [round(float(x), 6) for x in Matrix(v.tolist()).to_quaternion()] for k, v in sorted(F.items())}
json.dump(out, open(OUT, "w", encoding="utf8", newline="\n"), separators=(",", ":"))
print("written", {k: len(v) for k, v in out.items()})
