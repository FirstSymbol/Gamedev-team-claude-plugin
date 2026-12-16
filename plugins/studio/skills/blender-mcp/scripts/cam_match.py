"""Recover the camera of a PERSPECTIVE reference photo/render: focal length, rotation, position, a matching Blender camera.

Why: a 3/4 or photo reference is not orthographic, so pixels are not mm. Two ways to get the camera, numpy only (bpy only for --blend):
  (a) vp   - vanishing points: >= 2 sets of pixel segments that are parallel in 3D (e.g. the box edges along world X, along Y, along Z).
             focal = sqrt(-(v1-p).(v2-p)); rotation from the VP directions; 3 sets also give the principal point (orthocentre of the VP
             triangle). Rotation + focal only; position needs >= 2 known 3D<->2D points (--points) or stays unscaled.
  (b) pnp  - n known 3D<->2D pairs: n >= 6 (not coplanar): DLT + Levenberg-Marquardt, focal solved. n = 4..5 (or coplanar): give --f
             (planar homography + LM). Principal point = image centre unless given.
Everything reports the reprojection error in px (rms/max/per point) and builds the Blender camera numbers (lens mm on a 36 mm sensor,
shift, location, rotation_euler deg, 4x4 matrix_world). --blend writes a .blend with the camera (+ optional empties at the points) headless.
Conventions: world = Blender world (X right, Y forward-depth, Z up). Pixels: origin top-left, y down. Camera "cv" = x right, y down, z forward;
Blender camera looks down -Z with +Y up, so R_blender = R_cv^T * diag(1,-1,-1).
Input JSON (cam.json):
  {"image_size":[w,h], "principal_point":[cx,cy]|null,
   "vp": {"x":[[x0,y0,x1,y1],...], "y":[...], "z":[...]},                 # pixel segments grouped by the WORLD axis they are parallel to
   "points": [{"xyz":[x,y,z], "uv":[u,v]}, ...], "f_px": null}
Usage:
  python cam_match.py vp  cam.json [--out cam_result.json] [--blend cam.blend]
  python cam_match.py pnp cam.json [--f 1500] [--out ...] [--blend ...]
  python: import cam_match as cm; res = cm.solve_pnp(X, uv, (w, h)); res = cm.solve_vp(lines, (w, h), points=pts)
"""
import argparse
import json
import math
import os
import sys
import time

import numpy as np


# ---------------------------------------------------------------- geometry helpers
def rodrigues(r):
    th = float(np.linalg.norm(r))
    if th < 1e-12:
        return np.eye(3)
    k = r / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K


def to_rvec(R):
    c = (np.trace(R) - 1) / 2
    th = math.acos(max(-1, min(1, c)))
    if th < 1e-9:
        return np.zeros(3)
    if abs(th - math.pi) < 1e-5:
        w, v = np.linalg.eigh((R + R.T) / 2)
        k = v[:, -1]
        return k * th
    k = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * math.sin(th))
    return k * th


def Kmat(f, pp):
    return np.array([[f, 0, pp[0]], [0, f, pp[1]], [0, 0, 1.0]])


def project(X, R, t, f, pp):
    Xc = (R @ np.asarray(X, float).T).T + t
    return np.c_[f * Xc[:, 0] / Xc[:, 2] + pp[0], f * Xc[:, 1] / Xc[:, 2] + pp[1]]


def orthonormalise(M):
    u, _, vt = np.linalg.svd(M)
    R = u @ vt
    if np.linalg.det(R) < 0:
        R = u @ np.diag([1, 1, -1]) @ vt
    return R


def look_at(cam_pos, target, up=(0, 0, 1)):
    """world->camera (cv) R, t for a camera at cam_pos looking at target (used by the synthetic tests)."""
    z = np.asarray(target, float) - np.asarray(cam_pos, float)
    z /= np.linalg.norm(z)
    x = np.cross(z, np.asarray(up, float))
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.array([x, y, z])
    return R, -R @ np.asarray(cam_pos, float)


# ---------------------------------------------------------------- vanishing points
def vanishing_point(segs):
    """Least-squares intersection of lines through the pixel segments (length weighted). Returns (vp xy or None if parallel, homogeneous)."""
    L = []
    for x0, y0, x1, y1 in segs:
        p0, p1 = np.array([x0, y0, 1.0]), np.array([x1, y1, 1.0])
        l = np.cross(p0, p1)
        n = np.hypot(l[0], l[1])
        if n < 1e-9:
            continue
        L.append(l / n * math.hypot(x1 - x0, y1 - y0) ** 0.5)
    L = np.array(L)
    if len(L) < 2:
        raise ValueError("need >= 2 segments per axis")
    u, s, vt = np.linalg.svd(L)
    v = vt[-1]
    resid = float(s[-1] / max(s[0], 1e-12))
    vp = None if abs(v[2]) < 1e-9 * np.linalg.norm(v) else v[:2] / v[2]
    return vp, v / np.linalg.norm(v), resid


def solve_vp(lines, size, pp=None, points=None, f_hint=None):
    """lines: {"x":[segs], "y":[segs], "z":[segs]} (>= 2 axes). Returns the camera dict."""
    t0 = time.perf_counter()
    w, h = size
    axes = [a for a in "xyz" if a in lines and len(lines[a]) >= 2]
    if len(axes) < 2:
        raise ValueError("need >= 2 axes with >= 2 segments each")
    vps = {}
    for a in axes:
        vp, hv, resid = vanishing_point(lines[a])
        vps[a] = {"vp": vp, "h": hv, "resid": resid}
    notes = []
    p = np.array(pp if pp else (w / 2.0, h / 2.0), float)
    if len(axes) == 3 and all(vps[a]["vp"] is not None for a in axes):
        v1, v2, v3 = (vps[a]["vp"] for a in axes)
        # principal point = orthocentre of the VP triangle
        A = np.array([v2 - v3, v3 - v1])
        b = np.array([np.dot(v1, v2 - v3), np.dot(v2, v3 - v1)])
        try:
            p_est = np.linalg.solve(A, b)
            if abs(p_est[0] - w / 2) < w and abs(p_est[1] - h / 2) < h and not pp:
                p = p_est
                notes.append("principal point from 3 VPs")
        except np.linalg.LinAlgError:
            pass
    fin = [a for a in axes if vps[a]["vp"] is not None]
    if len(fin) >= 2:
        a1, a2 = fin[0], fin[1]
        d = -np.dot(vps[a1]["vp"] - p, vps[a2]["vp"] - p)
        if d <= 0:
            raise ValueError("vanishing points not orthogonal for this principal point (f^2 < 0); check the segment groups")
        f = math.sqrt(d)
        if len(fin) == 3:
            fs = []
            for i in range(3):
                x, y = fin[i], fin[(i + 1) % 3]
                dd = -np.dot(vps[x]["vp"] - p, vps[y]["vp"] - p)
                if dd > 0:
                    fs.append(math.sqrt(dd))
            f_spread = (max(fs) - min(fs)) / np.mean(fs) if fs else 0
            f = float(np.mean(fs))
            notes.append(f"f from 3 pairs, spread {100 * f_spread:.1f} %")
    else:
        if not f_hint:
            raise ValueError("one VP at infinity (parallel lines): give f_px")
        f = f_hint
    dirs = {}
    for a in axes:
        if vps[a]["vp"] is not None:
            r = np.array([(vps[a]["vp"][0] - p[0]) / f, (vps[a]["vp"][1] - p[1]) / f, 1.0])
        else:
            r = np.array([vps[a]["h"][0], vps[a]["h"][1], 0.0])
        dirs[a] = r / np.linalg.norm(r)
    cols = {}
    idx = {"x": 0, "y": 1, "z": 2}
    have = list(dirs)
    if len(have) == 3:
        M = np.array([dirs["x"], dirs["y"], dirs["z"]]).T
    else:
        a, b = have
        c = [k for k in "xyz" if k not in have][0]
        third = np.cross(dirs[a], dirs[b]) if (idx[a], idx[b], idx[c]) in ((0, 1, 2), (1, 2, 0), (2, 0, 1)) else np.cross(dirs[b], dirs[a])
        d = dict(dirs)
        d[c] = third / np.linalg.norm(third)
        M = np.array([d["x"], d["y"], d["z"]]).T
    # sign: image-up must be world +Z, and x to the right, then right-handed
    R = orthonormalise(M)
    fix = np.ones(3)
    if R[1, 2] > 0:                       # world Z column must point up in the image (negative cam y)
        fix[2] = -1
    if R[0, 0] < 0:
        fix[0] = -1
    R = R * fix
    if np.linalg.det(R) < 0:
        fix[1] = -1
        R[:, 1] *= -1
    # R columns = world axes expressed in camera coords => R_w2c = R (R @ e_axis = column)
    Rw2c = R
    res = {"method": "vp", "f_px": round(float(f), 2), "principal_point": [round(float(p[0]), 2), round(float(p[1]), 2)], "R_w2c": Rw2c.tolist(), "image_size": [w, h],
           "vps": {a: (None if v["vp"] is None else [round(float(v["vp"][0]), 1), round(float(v["vp"][1]), 1)]) for a, v in vps.items()},
           "vp_fit_resid": {a: round(v["resid"], 4) for a, v in vps.items()}, "notes": notes}
    # segment residual: angle between each segment and the line to its VP (deg)
    ang = {}
    for a in axes:
        if vps[a]["vp"] is None:
            continue
        errs = []
        for x0, y0, x1, y1 in lines[a]:
            m = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
            d1 = np.array([x1 - x0, y1 - y0])
            d2 = vps[a]["vp"] - m
            c = abs(np.dot(d1, d2)) / (np.linalg.norm(d1) * np.linalg.norm(d2) + 1e-12)
            errs.append(math.degrees(math.acos(min(1, c))))
        ang[a] = {"mean_deg": round(float(np.mean(errs)), 3), "max_deg": round(float(np.max(errs)), 3)}
    res["segment_angle_err"] = ang
    if points and len(points) >= 2:
        X = np.array([q["xyz"] for q in points], float)
        uv = np.array([q["uv"] for q in points], float)
        t = solve_t(Rw2c, f, p, X, uv)
        res["t"] = t.tolist()
        res["reproj"] = reproj(X, uv, Rw2c, t, f, p)
    else:
        res["t"] = None
        res["notes"].append("no scale: position unknown (give >= 2 3D<->2D points to place the camera)")
    finish(res)
    res["time_s"] = round(time.perf_counter() - t0, 3)
    return res


def solve_t(R, f, pp, X, uv):
    """Translation for known R, f, pp from >= 2 point pairs: linear least squares."""
    A, b = [], []
    for Xw, (u, v) in zip(X, uv):
        Rx = R @ Xw
        A.append([f, 0, pp[0] - u])
        b.append((u - pp[0]) * Rx[2] - f * Rx[0])
        A.append([0, f, pp[1] - v])
        b.append((v - pp[1]) * Rx[2] - f * Rx[1])
    t = np.linalg.lstsq(np.array(A), np.array(b), rcond=None)[0]
    return t


# ---------------------------------------------------------------- PnP
def dlt(X, uv):
    X = np.asarray(X, float)
    uv = np.asarray(uv, float)
    mx, sx = X.mean(0), np.abs(X - X.mean(0)).mean() + 1e-12
    mu, su = uv.mean(0), np.abs(uv - uv.mean(0)).mean() + 1e-12
    T3 = np.array([[1 / sx, 0, 0, -mx[0] / sx], [0, 1 / sx, 0, -mx[1] / sx], [0, 0, 1 / sx, -mx[2] / sx], [0, 0, 0, 1]])
    T2 = np.array([[1 / su, 0, -mu[0] / su], [0, 1 / su, -mu[1] / su], [0, 0, 1]])
    Xn = (X - mx) / sx
    un = (uv - mu) / su
    A = []
    for (x, y, z), (u, v) in zip(Xn, un):
        A.append([x, y, z, 1, 0, 0, 0, 0, -u * x, -u * y, -u * z, -u])
        A.append([0, 0, 0, 0, x, y, z, 1, -v * x, -v * y, -v * z, -v])
    P = np.linalg.svd(np.array(A))[2][-1].reshape(3, 4)
    return np.linalg.inv(T2) @ P @ T3


def decompose(P, pp_default):
    M = P[:, :3]
    if np.linalg.det(M) < 0:
        P = -P
        M = P[:, :3]
    # RQ decomposition via QR of the row-reversed transpose
    Pm = np.flipud(M).T
    Q, Rr = np.linalg.qr(Pm)
    K = np.flipud(np.fliplr(Rr.T))
    Rm = np.flipud(Q.T)
    Dg = np.diag(np.sign(np.diag(K)))
    K = K @ Dg
    Rm = Dg @ Rm
    s = K[2, 2]
    K = K / s
    t = np.linalg.solve(K, P[:, 3] / s)
    if np.linalg.det(Rm) < 0:
        Rm, t = -Rm, -t
    if t[2] < 0:                                 # point in front of the camera
        pass
    return K, Rm, t


def homography_pose(X, uv, f, pp):
    """Planar target (z==const after a PCA frame): pose from a homography with known K."""
    X = np.asarray(X, float)
    c = X.mean(0)
    u_, s_, vt = np.linalg.svd(X - c)
    if s_[2] > 1e-6 * s_[0]:
        raise ValueError("points are not coplanar: need >= 6 points for the DLT, or coplanar points + --f")
    B = vt                                        # rows: plane basis e1, e2, normal
    P2 = (X - c) @ B[:2].T
    A = []
    Kinv = np.linalg.inv(Kmat(f, pp))
    q = (Kinv @ np.c_[uv, np.ones(len(uv))].T).T[:, :2]
    for (x, y), (u, v) in zip(P2, q):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y, -u])
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y, -v])
    Hm = np.linalg.svd(np.array(A))[2][-1].reshape(3, 3)
    lam = 1 / np.linalg.norm(Hm[:, 0])
    r1, r2, tt = Hm[:, 0] * lam, Hm[:, 1] * lam, Hm[:, 2] * lam
    if tt[2] < 0:
        r1, r2, tt = -r1, -r2, -tt
    Rp = orthonormalise(np.c_[r1, r2, np.cross(r1, r2)])
    # world -> plane frame: Xp = B (X - c); Xc = Rp Xp + tt
    R = Rp @ B
    t = tt - R @ c
    return R, t


def lm_refine(X, uv, R, t, f, pp, free_f=True, iters=60):
    X = np.asarray(X, float)
    uv = np.asarray(uv, float)
    x = np.r_[to_rvec(R), t, f]

    def res(x):
        Rr = rodrigues(x[:3])
        return (project(X, Rr, x[3:6], x[6], pp) - uv).ravel()

    lam = 1e-3
    r = res(x)
    for _ in range(iters):
        J = np.zeros((len(r), 7))
        for j in range(7):
            dx = np.zeros(7)
            dx[j] = 1e-6 * max(1.0, abs(x[j]))
            J[:, j] = (res(x + dx) - r) / dx[j]
        if not free_f:
            J[:, 6] = 0
        H = J.T @ J
        g = J.T @ r
        improved = False
        for _ in range(8):
            try:
                step = np.linalg.solve(H + lam * np.diag(np.diag(H) + 1e-9), -g)
            except np.linalg.LinAlgError:
                lam *= 10
                continue
            xn = x + step
            if not free_f:
                xn[6] = x[6]
            rn = res(xn)
            if rn @ rn < r @ r:
                x, r, lam, improved = xn, rn, max(lam / 3, 1e-9), True
                break
            lam *= 4
        if not improved or np.linalg.norm(step) < 1e-9:
            break
    return rodrigues(x[:3]), x[3:6], float(x[6])


def reproj(X, uv, R, t, f, pp):
    e = np.linalg.norm(project(X, R, t, f, pp) - np.asarray(uv, float), axis=1)
    return {"rms_px": round(float(np.sqrt((e ** 2).mean())), 3), "max_px": round(float(e.max()), 3), "per_point_px": [round(float(v), 3) for v in e]}


def solve_pnp(X, uv, size, f=None, pp=None):
    t0 = time.perf_counter()
    X = np.asarray(X, float)
    uv = np.asarray(uv, float)
    w, h = size
    p = np.array(pp if pp else (w / 2.0, h / 2.0), float)
    n = len(X)
    notes = []
    if n < 4:
        raise ValueError("need >= 4 points")
    planar = False
    try:
        c = X - X.mean(0)
        planar = np.linalg.svd(c)[1][2] < 1e-6 * np.linalg.svd(c)[1][0]
    except Exception:
        pass
    if f is None and (n < 6 or planar):
        raise ValueError(f"{'coplanar points' if planar else f'{n} points'}: focal is not observable, give f_px (n>=6 non-coplanar solves it)")
    if f is None:
        P = dlt(X, uv)
        K, R, t = decompose(P, p)
        f0 = float(0.5 * (K[0, 0] + K[1, 1]))
        if not (50 < f0 < 1e6) or t[2] <= 0:
            notes.append("DLT focal implausible; restarted with f = image width")
            f0 = float(w)
            R0, t0_ = look_at_guess(X, uv, f0, p)
            R, t = R0, t0_
        R, t, f = lm_refine(X, uv, orthonormalise(R), t, f0, p, True)
        free = True
    else:
        if planar:
            R, t = homography_pose(X, uv, f, p)
        else:
            P = dlt(X, uv) if n >= 6 else None
            if P is not None:
                K, R, t = decompose(P, p)
                R = orthonormalise(R)
            else:
                raise ValueError("4-5 non-coplanar points: add points or use coplanar ones")
        R, t, f = lm_refine(X, uv, R, t, float(f), p, False)
        free = False
    res = {"method": "pnp", "f_px": round(float(f), 2), "f_free": free, "principal_point": [round(float(p[0]), 2), round(float(p[1]), 2)], "R_w2c": R.tolist(), "t": t.tolist(),
           "image_size": [w, h], "n_points": n, "reproj": reproj(X, uv, R, t, f, p), "notes": notes}
    finish(res)
    res["time_s"] = round(time.perf_counter() - t0, 3)
    return res


def look_at_guess(X, uv, f, pp):
    """Crude start: camera on the axis through the centroid at a distance from the pixel spread."""
    c = X.mean(0)
    span3 = np.linalg.norm(X - c, axis=1).mean()
    span2 = np.linalg.norm(uv - uv.mean(0), axis=1).mean()
    d = f * span3 / max(span2, 1e-6)
    best = None
    for az in np.linspace(0, 2 * math.pi, 12, endpoint=False):
        for el in (0.3, 0.8):
            pos = c + d * np.array([math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)])
            R, t = look_at(pos, c)
            e = np.linalg.norm(project(X, R, t, f, pp) - uv, axis=1).mean()
            if best is None or e < best[0]:
                best = (e, R, t)
    return best[1], best[2]


# ---------------------------------------------------------------- Blender camera numbers
def finish(res):
    R = np.array(res["R_w2c"])
    f = res["f_px"]
    w, h = res["image_size"]
    pp = res["principal_point"]
    fl = {"fov_h_deg": round(2 * math.degrees(math.atan(w / (2 * f))), 2), "fov_v_deg": round(2 * math.degrees(math.atan(h / (2 * f))), 2)}
    res.update(fl)
    sensor = 36.0
    fit = "HORIZONTAL" if w >= h else "VERTICAL"
    m = max(w, h)
    lens = f * sensor / m
    bl = {"lens_mm": round(lens, 3), "sensor_mm": sensor, "sensor_fit": fit, "shift_x": round((w / 2 - pp[0]) / m, 5), "shift_y": round((pp[1] - h / 2) / m, 5),
          "resolution": [w, h]}
    if res.get("t") is not None:
        t = np.array(res["t"])
        C = -R.T @ t
        Rc2w = R.T @ np.diag([1, -1, -1])
        Mw = np.eye(4)
        Mw[:3, :3] = Rc2w
        Mw[:3, 3] = C
        # XYZ euler (Blender default) from Rc2w
        sy = -Rc2w[2, 0]
        ey = math.asin(max(-1, min(1, sy)))
        if abs(sy) < 0.99999:
            ex, ez = math.atan2(Rc2w[2, 1], Rc2w[2, 2]), math.atan2(Rc2w[1, 0], Rc2w[0, 0])
        else:
            ex, ez = math.atan2(-Rc2w[1, 2], Rc2w[1, 1]), 0.0
        bl.update(location=[round(float(v), 4) for v in C], rotation_euler_deg=[round(math.degrees(v), 3) for v in (ex, ey, ez)], matrix_world=Mw.tolist())
        res["camera_position"] = bl["location"]
    else:
        Rc2w = R.T @ np.diag([1, -1, -1])
        bl.update(rotation_matrix_c2w=Rc2w.tolist())
    res["blender"] = bl


def write_blend(res, path, points=None):
    """Headless only: creates scene with the camera (name 'CamMatch') [+ empties at the 3D points] and saves path. Needs bpy."""
    import bpy
    import mathutils
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _live_guard as lg
    lg.reset_empty()  # refuses in the live Blender (it would wipe the human's session)
    b = res["blender"]
    cam = bpy.data.cameras.new("CamMatch")
    cam.lens, cam.sensor_width, cam.sensor_fit = b["lens_mm"], b["sensor_mm"], b["sensor_fit"]
    cam.shift_x, cam.shift_y = b["shift_x"], b["shift_y"]
    ob = bpy.data.objects.new("CamMatch", cam)
    bpy.context.scene.collection.objects.link(ob)
    if "matrix_world" in b:
        ob.matrix_world = mathutils.Matrix(b["matrix_world"])
    bpy.context.scene.camera = ob
    bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y = b["resolution"]
    bpy.context.scene.render.resolution_percentage = 100
    for i, q in enumerate(points or []):
        e = bpy.data.objects.new(f"CamMatch_pt{i}", None)
        e.location = q["xyz"]
        e.empty_display_size = 0.05
        bpy.context.scene.collection.objects.link(e)
    lg.save_copy(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=["vp", "pnp"])
    ap.add_argument("json")
    ap.add_argument("--f", type=float, help="focal in px (pnp with <6 or coplanar points)")
    ap.add_argument("--out")
    ap.add_argument("--blend")
    a = ap.parse_args(argv)
    d = json.load(open(a.json))
    size = tuple(d["image_size"])
    pts = d.get("points")
    if a.mode == "vp":
        res = solve_vp(d["vp"], size, pp=d.get("principal_point"), points=pts, f_hint=a.f or d.get("f_px"))
    else:
        res = solve_pnp([q["xyz"] for q in pts], [q["uv"] for q in pts], size, f=a.f or d.get("f_px"), pp=d.get("principal_point"))
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)
    if a.blend:
        write_blend(res, a.blend, pts)
    s = {k: res.get(k) for k in ("method", "f_px", "fov_h_deg", "camera_position", "reproj", "segment_angle_err", "notes", "time_s")}
    s["blender"] = {k: v for k, v in res["blender"].items() if k != "matrix_world"}
    print(json.dumps(s, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
