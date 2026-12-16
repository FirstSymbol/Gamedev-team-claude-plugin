#!/usr/bin/env python3
"""design_sketch: invent a character/robot DESIGN AS A SPEC, get a technical blueprint + logic checks + variant sheets
BEFORE any 3D model (cheap mistakes on paper; the owner approves the sketch first).

  blender -b -P design_sketch.py -- --spec design.json --out DIR [--variants N] [--check-only] [--vox 4] [--strict]
  python  design_sketch.py            --spec design.json --out DIR ...        (same code, host python)

Blender's bundled python has no cv2/PIL, so under `blender -b -P` the script hands the same arguments to the host python
($DESIGN_SKETCH_PYTHON or `python` on PATH: numpy + opencv + PIL, scipy optional). No bpy API is needed: the proxy is an
analytic voxel model (tubes with elliptic sections, ellipsoids, boxes, balls) built from the spec in a few seconds.

What it does
 1. Body template (built-in 'female_170' profile table; every height/width/depth overridable in mm via spec.proportions).
 2. PROXY: each spec part is voxelised (default 4 mm). Shells are offsets of a body region (segment + t/z band, front/back half).
 3. SHEET: FRONT / SIDE / BACK orthographic line art (flat fills, dark outlines, ground line, cm ruler, mm callouts measured
    from the proxy, parts table rigid part -> bone, joint table with one cause -> effect line). All views come from ONE proxy.
 4. CHECKS (printed, drawn in red on the sheet, written to checks.json): ROM sweep (rotate the child chain to its limits, report
    shell-shell penetration in mm beyond the rest overlap), L/R symmetry, palette area %, silhouette readability, rig-ready
    (a part per bone, pivot inside ball, joint ends overlap), optional silhouette IoU against reference masks, and GAPS =
    what the spec leaves undefined, each with 2-3 concrete options (ask the owner).
 5. --variants N: spec['vary'] lists params that may change; N variants as front+side thumbnails on one contact sheet.

Outputs in --out: blueprint.png, checks.json, [variants.png, variants.json], [iou_<view>.png overlays].
stdout: ONE JSON line {"ok","sheet","time_s","rom_collisions","gaps","iou",...}. Exit 0 (1 only with --strict and a failed check, 2 on error).

SPEC (JSON; mm; +x = character left '.L' = image right in FRONT view; +y = front; +z up; 'LR' = mirrored pair)
 {"name","height":1700,"proportions":{shoulder_h,bust_h,waist_h,hip_h,knee_h,ankle_h,... bust_w,hip_w,thigh_w,knee_w,calf_w,
   ankle_w,bust_d,hip_d,calf_d,elbow,wrist,hand_tip,...}   # see DEF below; anything omitted = template value (listed as a gap)
  "bones":{"name":"parent"}                      # extra bones; default skeleton hips>spine>chest>neck>head, chest>upper_arm.X>forearm.X>hand.X, hips>thigh.X>shin.X>foot.X
  "materials":{"ivory":{"rgb":"#d9c8ae","role":"shell"}, ... "role":"accent" marks accent colours (area warn > 10 %)}
  "parts":[ {"id","type","bone","mat","sides":"LR"|"L"|"R"|"" , ...type keys...} ]
     shell   : region {"seg":"thigh","t":[0,1]} | {"seg":"torso","z":[1122,1237]} | prim "ellipsoid" {"c":[x,y,z],"r":[rx,ry,rz]} | "box" {"c","h"};
               offset (mm), half "front"|"back"|"all", z [z0,z1] clip, "collide":true
     ball    : at "knee"|"hip"|"shoulder"|"elbow"|"wrist"|"ankle"|"waist"|"neck"|[x,y,z] (+dx,dy,dz), d (diameter), "visible", "zs":[..] for a row
     rod/cable: from/to or path:[landmark|[x,y,z],...], r, "only":["back","side"]       (analytic, drawn on the views)
     rivets  : on <part id>, edges:true and/or z_rows:[...], pitch      line: pts_front/pts_back/pts_side (x|y,z) kintsugi/plate lines
     face_detail: on <part id> eyes/brows/mouth (front)     hair_lines: on <part id> strands (back)
  "joints":[{"name","bone"(child bone),"at":landmark,"type":"ball|hinge","dof","axes":{"x":[lo,hi],"y":[..],"z":[..]},"why":"cause -> effect"}]
     axis x = flexion (+ moves the distal end FORWARD, so knee = [-140,0]); y = abduction, + = outward; z = twist.
  "callouts":[{"label","z","view":"front|side","ids":[part id prefixes],"side":"L"}]  (default set measured from the proxy)
  "refs":{"front":{"mask":"cls_front.npy","top":13,"bot":709}, ...}   # reference silhouettes -> IoU per view
  "vary":[{"param":"<part id>.<key> | proportions.<key> | materials.<m>.rgb","choices":[..]} | {"param":..,"range":[a,b]}]}
Limits: analytic proxy (not the .blend body); ROM tests the L side only (spec marked symmetric); shells are solid hulls;
rods/cables are analytic overlays (no collision); fingers/face are schematic shapes; sheet text is English only.
"""
import sys, os, json, math, time, argparse, copy, subprocess, shutil
import numpy as np

try:
    import cv2
    from PIL import Image, ImageDraw, ImageFont
except Exception:                         # Blender's python
    cv2 = None
try:
    from scipy import ndimage as ndi
except Exception:
    ndi = None

# ------------------------------------------------------------------ constants / style (v4 look)
IV, OX, BR = (217, 200, 174), (74, 22, 24), (168, 122, 60)
LINE, GOLD, BLUE, REDC = (38, 26, 20), (214, 172, 80), (40, 70, 160), (200, 30, 30)
BASEC = (150, 150, 150)
SS, CW, CH, GROUND, HF = 2, 2680, 1600, 1470, 1240
VIEW_CX = {'front': 560, 'side': 1190, 'back': 1640}
GX0, GX1, GY0, GY1, GZ0, GZ1 = -520.0, 520.0, -220.0, 300.0, -10.0, 1730.0

DEF = dict(height=1700, chin_h=1478, neck_h=1450, shoulder_h=1367, bust_h=1312, corset_top=1237, waist_h=1194,
           corset_bot=1122, waist_ball_h=1088, pelvis_top=1068, hip_h=948, crotch_h=911, knee_h=559, ankle_h=151,
           shoulder_x=127, shoulder_cap_w=364, bust_w=205, waist_w=156, hip_w=327, pelvis_w=250, thigh_w=147,
           knee_w=85, calf_w=100, ankle_w=51, hip_dx=95, knee_dx=76, ankle_dx=73, bust_d=208, waist_d=167,
           hip_d=194, calf_d=115, foot_len=255, elbow=[238, 8, 1174], wrist=[385, 18, 978], hand_tip=[431, 18, 787],
           arm_r=[27, 34, 28], hand_w=62, hand_d=15, head_z=1598, head_r=[100, 100, 102],
           calf_y=-8, ankle_y=0, foot_dy=0, waist_dy=0)     # side-view offsets (mm, +y = front)
SKEL = {'hips': None, 'spine': 'hips', 'chest': 'spine', 'neck': 'chest', 'head': 'neck'}
for _s in ('L', 'R'):
    SKEL.update({'upper_arm.' + _s: 'chest', 'forearm.' + _s: 'upper_arm.' + _s, 'hand.' + _s: 'forearm.' + _s,
                 'thigh.' + _s: 'hips', 'shin.' + _s: 'thigh.' + _s, 'foot.' + _s: 'shin.' + _s})


def sgn(s):
    return 1.0 if s == 'L' else -1.0


# ------------------------------------------------------------------ body template
def body_template(P):
    """segments: name -> dict(kind tube|ellipsoid, plane xz|yz, pts, a, b). a ~ lateral radius, b ~ depth radius."""
    pa = P['pelvis_w'] / 2
    bw, ww = P['bust_w'] / 2, P['waist_w'] / 2
    bb, wb, hb = P['bust_d'] / 2 * 0.9, P['waist_d'] / 2, P['hip_d'] / 2
    cyb = P['bust_d'] / 2 * 0.1
    rows = [(P['crotch_h'], 0.85 * pa, 0.8 * hb, 0), (P['hip_h'], pa, hb, 0), (P['pelvis_top'], 0.74 * pa, 0.9 * hb, 0),
            (P['waist_ball_h'], ww * 0.86, wb * 0.82, P['waist_dy']), (P['corset_bot'], ww * 1.02, wb, P['waist_dy']),
            (P['waist_h'], ww, wb, P['waist_dy']), (P['corset_top'], ww * 1.08, wb * 1.0, 3 + P['waist_dy'] * 0.5), (P['bust_h'], bw, bb, cyb),
            (P['shoulder_h'], bw * 1.0, bb * 0.88, cyb * 0.6), (P['shoulder_h'] + 40, bw * 0.72, bb * 0.7, 0)]
    segs = {'torso': dict(kind='tube', plane='xz', pts=[(0, r[3], r[0]) for r in rows], a=[r[1] for r in rows],
                          b=[r[2] for r in rows]),
            'neck': dict(kind='tube', plane='xz', pts=[(0, 0, P['shoulder_h'] + 30), (0, 6, P['chin_h'] + 10)],
                         a=[24, 24], b=[24, 24]),
            'head': dict(kind='ellipsoid', c=(0, -12, P['head_z']), r=tuple(P['head_r']))}
    ar = P['arm_r']
    for s in 'LR':
        k = sgn(s)
        sh = (k * P['shoulder_x'], 0, P['shoulder_h'])
        el = (k * P['elbow'][0], P['elbow'][1], P['elbow'][2])
        wr = (k * P['wrist'][0], P['wrist'][1], P['wrist'][2])
        ht = (k * P['hand_tip'][0], P['hand_tip'][1], P['hand_tip'][2])
        lerp = lambda p, q, t: tuple(p[i] + (q[i] - p[i]) * t for i in range(3))
        # anatomical tapers: deltoid/biceps bulge high on the upper arm, flexor bulge near the elbow, slim wrist
        segs['upper_arm.' + s] = dict(kind='tube', plane='xz', pts=[sh, lerp(sh, el, 0.3), lerp(sh, el, 0.7), el],
                                      a=[ar[0] * 1.05, ar[0] * 1.08, ar[0] * 0.95, ar[0] * 0.86],
                                      b=[ar[0] * 1.05, ar[0] * 1.1, ar[0] * 0.98, ar[0] * 0.86])
        segs['forearm.' + s] = dict(kind='tube', plane='xz', pts=[el, lerp(el, wr, 0.25), lerp(el, wr, 0.7), wr],
                                    a=[ar[1] * 0.95, ar[1] * 1.08, ar[2] * 1.02, ar[2] * 0.86],
                                    b=[ar[1] * 0.9, ar[1] * 1.0, ar[2] * 0.9, ar[2] * 0.72])
        segs['hand.' + s] = dict(kind='tube', plane='xz', pts=[wr, ht], a=[P['hand_w'] / 2, P['hand_w'] * 0.38],
                                 b=[P['hand_d'], P['hand_d'] * 0.8])
        hip = (k * P['hip_dx'], 0, P['hip_h'] + 12)
        mid = (k * (P['hip_dx'] - 8), 0, 760)
        low = (k * P['knee_dx'], 0, 610)
        kn = (k * P['knee_dx'], 0, P['knee_h'])
        tw = P['thigh_w'] / 2
        segs['thigh.' + s] = dict(kind='tube', plane='xz', pts=[hip, mid, low, kn],
                                  a=[tw * 1.08, tw * 0.95, tw * 0.74, P['knee_w'] / 2 * 1.08],
                                  b=[hb * 0.85, hb * 0.66, hb * 0.5, 48])
        cf = (k * P['knee_dx'], P['calf_y'], 400)
        an = (k * P['ankle_dx'], P['ankle_y'], P['ankle_h'])
        segs['shin.' + s] = dict(kind='tube', plane='xz', pts=[kn, cf, an], a=[P['knee_w'] / 2, P['calf_w'] / 2, P['ankle_w'] / 2],
                                 b=[48, P['calf_d'] / 2, 28])
        ax = k * P['ankle_dx']
        fl = P['foot_len']
        fy = P['ankle_y'] + P['foot_dy']
        segs['foot.' + s] = dict(kind='tube', plane='yz', pts=[(ax, -35 + fy, 75), (ax, 35 + fy, 70), (ax, 140 + fy, 32), (ax, fl - 40 + fy, 18)],
                                 a=[27, 34, 36, 30], b=[75, 62, 30, 18])
    return segs


def landmarks(P):
    lm = {'waist': (0, 0, P['waist_ball_h']), 'neck': (0, 4, P['neck_h']), 'chest': (0, 0, P['bust_h']),
          'head': (0, -12, P['head_z']), 'chin': (0, 60, P['chin_h'])}
    for s in 'LR':
        k = sgn(s)
        lm['shoulder.' + s] = (k * P['shoulder_x'], 0, P['shoulder_h'])
        lm['elbow.' + s] = (k * P['elbow'][0], P['elbow'][1], P['elbow'][2])
        lm['wrist.' + s] = (k * P['wrist'][0], P['wrist'][1], P['wrist'][2])
        lm['hip.' + s] = (k * P['hip_dx'], 0, P['hip_h'])
        lm['knee.' + s] = (k * P['knee_dx'], 0, P['knee_h'])
        lm['ankle.' + s] = (k * P['ankle_dx'], P['ankle_y'], P['ankle_h'])
        lm['toe.' + s] = (k * P['ankle_dx'], P['foot_len'] - 60 + P['ankle_y'] + P['foot_dy'], 40)
    return lm


# ------------------------------------------------------------------ voxel grid + primitives
class Grid:
    def __init__(s, vox):
        s.v = float(vox)
        s.n = (int(math.ceil((GX1 - GX0) / vox)), int(math.ceil((GY1 - GY0) / vox)), int(math.ceil((GZ1 - GZ0) / vox)))
        s.o = np.array([GX0, GY0, GZ0])

    def box(s, lo, hi):
        i0 = np.maximum(np.floor((np.array(lo) - s.o) / s.v).astype(int), 0)
        i1 = np.minimum(np.ceil((np.array(hi) - s.o) / s.v).astype(int) + 1, s.n)
        if np.any(i1 <= i0):
            return None
        ax = [s.o[k] + (np.arange(i0[k], i1[k]) + 0.5) * s.v for k in range(3)]
        X, Y, Z = np.meshgrid(ax[0], ax[1], ax[2], indexing='ij', sparse=True)
        return i0, X, Y, Z

    def mm(s, idx):
        return s.o + (np.asarray(idx, float) + 0.5) * s.v


def tube_mask(seg, X, Y, Z, off=0.0, t_rng=(0, 1), z_rng=None, half='all'):
    P = [np.array(p, float) for p in seg['pts']]
    A, B = seg['a'], seg['b']
    L = [float(np.linalg.norm(P[i + 1] - P[i])) for i in range(len(P) - 1)]
    cum = np.concatenate([[0], np.cumsum(L)])
    tot = cum[-1]
    out = np.zeros(np.broadcast(X, Y, Z).shape, bool)
    for i in range(len(P) - 1):
        p0, p1 = P[i], P[i + 1]
        d = (p1 - p0) / L[i]
        rx, ry, rz = X - p0[0], Y - p0[1], Z - p0[2]
        t = (rx * d[0] + ry * d[1] + rz * d[2]) / L[i]
        ar = A[i] + (A[i + 1] - A[i]) * t + off
        br = B[i] + (B[i + 1] - B[i]) * t + off
        if seg['plane'] == 'xz':
            e1 = -rx * d[2] + rz * d[0]
            e2 = Y - (p0[1] + t * (p1[1] - p0[1]))
            hf = e2
        else:
            e1 = X - (p0[0] + t * (p1[0] - p0[0]))
            e2 = -ry * d[2] + rz * d[1]
            hf = None
        q1, q2 = e1 / ar, e2 / br
        m = (t >= 0) & (t <= 1) & (q1 * q1 + q2 * q2 <= 1.0)
        tg = (cum[i] + t * L[i]) / tot
        m &= (tg >= t_rng[0] - 1e-9) & (tg <= t_rng[1] + 1e-9)
        if half == 'front' and hf is not None:
            m &= hf >= 0
        elif half == 'back' and hf is not None:
            m &= hf < 0
        out |= m
    if z_rng is not None:
        out &= (Z >= z_rng[0]) & (Z <= z_rng[1])
    return out


def seg_bbox(seg, pad):
    if seg['kind'] == 'ellipsoid':
        c, r = np.array(seg['c']), np.array(seg['r'])
        return c - r - pad, c + r + pad
    P = np.array(seg['pts'], float)
    m = max(max(seg['a']), max(seg['b']))
    return P.min(0) - m - pad, P.max(0) + m + pad


class Part:
    def __init__(s, spec, pid, bone, side):
        s.spec, s.id, s.bone, s.side = spec, pid, bone, side
        s.type, s.mat = spec.get('type', 'shell'), spec.get('mat', 'base')
        s.mask, s.i0, s.n = None, None, 0
        s.collide = spec.get('collide', s.type == 'shell')
        s.center, s.d, s.pivot, s.path = None, spec.get('d'), None, None
        s.idx = 0


def mirror_x(v, side):
    return [v[0] * sgn(side), v[1], v[2]] if side in ('L', 'R') else list(v)


def resolve_point(spec, side, lm, key='at'):
    at = spec.get(key)
    if isinstance(at, str):
        if at in lm:
            p = np.array(lm[at], float)
        else:
            p = np.array(lm[at + '.' + (side or 'L')], float)
    else:
        p = np.array(mirror_x(at, side), float)
    k = sgn(side) if side in ('L', 'R') else 1.0
    return p + np.array([spec.get('dx', 0) * k, spec.get('dy', 0), spec.get('dz', 0)])


def SKEL_ALL(spec):
    d = dict(SKEL)
    d.update(spec.get('bones', {}))
    return d


def build_parts(spec, P, grid):
    segs = body_template(P)
    lm = landmarks(P)
    skel = SKEL_ALL(spec)
    parts = []
    bmat = spec.get('body', {}).get('mat', 'base')
    if spec.get('body', {}).get('show', True):
        base = [('torso', 'body_pelvis', 'hips', [P['crotch_h'], P['pelvis_top']]),
                ('torso', 'body_abdomen', 'spine', [P['pelvis_top'], P['corset_top']]),
                ('torso', 'body_chest', 'chest', [P['corset_top'], P['shoulder_h'] + 45]),
                ('neck', 'body_neck', 'neck', None), ('head', 'body_head', 'head', None)]
        for seg, pid, bone, z in base:
            sp = dict(type='body', id=pid, bone=bone, mat=bmat, region=dict(seg=seg), collide=False)
            if z:
                sp['z'] = z
            parts.append(make_shell(sp, pid, bone, '', segs, grid))
        for b in ('upper_arm', 'forearm', 'hand', 'thigh', 'shin', 'foot'):
            for s in 'LR':
                sp = dict(type='body', id='body_%s.%s' % (b, s), bone='%s.%s' % (b, s), mat=bmat, region=dict(seg=b), collide=False)
                parts.append(make_shell(sp, sp['id'], sp['bone'], s, segs, grid))
    arts = {p.get('art') for p in spec['parts'] if p.get('type') == 'art'}
    hide = {'hand': ('body_hand',), 'foot': ('body_foot',), 'face': ('body_head',)}
    for p in parts:                      # body under a vector-drawn hand/foot/head is not drawn (checks still use it)
        if p.type == 'body' and any(p.id.startswith(h) for a in arts for h in hide.get(a, ())):
            p.spec = dict(p.spec, draw=False)
    for sp in spec['parts']:
        sides = sp.get('sides', '')
        for side in (list(sides) if sides else ['']):
            pid = sp['id'] + ('.' + side if side else '')
            bone = sp['bone'] + ('.' + side if side and sp['bone'] + '.' + side in skel else '')
            typ = sp.get('type', 'shell')
            if typ == 'shell':
                parts.append(make_shell(sp, pid, bone, side, segs, grid))
                if sp.get('cut_back'):
                    cut_back(parts[-1], sp['cut_back'], side, lm, grid)
            elif typ == 'ball':
                zs = sp.get('zs')
                for k, zz in enumerate(zs if zs else [None]):
                    s2 = dict(sp)
                    if zz is not None:
                        s2['at'] = [0, sp.get('y', -80), zz]
                    parts.append(make_ball(s2, pid + ('_%d' % k if zs else ''), bone, side, lm, grid))
            elif typ in ('rod', 'cable'):
                pt = Part(sp, pid, bone, side)
                pt.path = [resolve_point(dict(at=q), side, lm) for q in (sp.get('path') or [sp['from'], sp['to']])]
                pt.center = np.mean(pt.path, 0)
                parts.append(pt)
            else:                                    # rivets / line / face_detail / hair_lines: overlays
                parts.append(Part(sp, pid, bone, side))
    for i, p in enumerate(parts):
        p.idx = i + 1
    return parts, segs, lm


def make_shell(sp, pid, bone, side, segs, grid):
    p = Part(sp, pid, bone, side)
    off = sp.get('offset', 0.0)
    half = sp.get('half', 'all')
    reg = sp.get('region')
    zc = sp.get('z')
    if reg is None:
        prim = sp.get('prim', 'ellipsoid')
        c = np.array(mirror_x(sp['c'], side), float)
        r = np.array(sp.get('r') or sp.get('h'), float)
        bb = grid.box(c - r - off - 3, c + r + off + 3)
        if bb is None:
            return p
        i0, X, Y, Z = bb
        if prim == 'ellipsoid':
            m = ((X - c[0]) / (r[0] + off)) ** 2 + ((Y - c[1]) / (r[1] + off)) ** 2 + ((Z - c[2]) / (r[2] + off)) ** 2 <= 1
        else:
            m = (abs(X - c[0]) <= r[0] + off) & (abs(Y - c[1]) <= r[1] + off) & (abs(Z - c[2]) <= r[2] + off)
        if half == 'front':
            m &= Y >= c[1]
        elif half == 'back':
            m &= Y < c[1]
        if zc:
            m &= (Z >= zc[0]) & (Z <= zc[1])
    else:
        name = reg['seg'] + ('.' + side if side and reg['seg'] + '.' + side in segs else '')
        seg = segs[name]
        lo, hi = seg_bbox(seg, max(off, 0) + 3)
        if zc:
            lo[2], hi[2] = max(lo[2], zc[0] - 3), min(hi[2], zc[1] + 3)
        bb = grid.box(lo, hi)
        if bb is None:
            return p
        i0, X, Y, Z = bb
        if seg['kind'] == 'ellipsoid':
            c, r = np.array(seg['c']), np.array(seg['r'])
            m = ((X - c[0]) / (r[0] + off)) ** 2 + ((Y - c[1]) / (r[1] + off)) ** 2 + ((Z - c[2]) / (r[2] + off)) ** 2 <= 1
            if zc:
                m &= (Z >= zc[0]) & (Z <= zc[1])
            if half == 'front':
                m &= Y >= c[1]
            elif half == 'back':
                m &= Y < c[1]
        else:
            m = tube_mask(seg, X, Y, Z, off, tuple(reg.get('t', (0, 1))), zc, half)
    if m.any():
        p.mask, p.i0 = m, i0
        p.n = int(m.sum())
        p.center = grid.mm(np.argwhere(m).mean(0) + i0)
    return p


def cut_back(p, cb, side, lm, grid):
    """rear cut-back of a shell at a hinge: clear a ring around the pivot (ball r + clearance) and everything
    behind the axis within `above`/`below` mm of it. cb = {at, above, below, ring, dy}."""
    if p.mask is None:
        return
    key = cb.get('at', 'knee')
    pv = np.array(lm[key + '.' + side] if side and key + '.' + side in lm else lm[key], float)
    pv = pv + np.array([0.0, 0.0, cb.get('dz', 0.0)])          # own pivot of this shell (double knee: +-22)
    idx = np.argwhere(p.mask)
    xyz = grid.mm(idx + p.i0)
    dz = xyz[:, 2] - pv[2]
    tail = cb.get('ring', 0.0) + 20.0          # the shell's rounded end past the pivot is always cleared on the rear
    above, below = cb.get('above', tail), cb.get('below', tail)
    rear = (xyz[:, 1] < pv[1] + cb.get('dy', 0.0)) & (dz <= above) & (dz >= -below)
    dist = np.linalg.norm(xyz - pv, axis=1)
    ring = dist < cb.get('ring', 0.0)
    kill = rear | ring
    if 'dome' in cb:                            # end past the pivot trimmed to a sphere: upper shell loses dz<0, lower dz>0
        upper = (p.center[2] if p.center is not None else pv[2]) > pv[2]
        kill |= ((dz < 0) if upper else (dz > 0)) & (dist > cb['dome'])
    p.mask[tuple(idx[kill].T)] = False
    p.n = int(p.mask.sum())
    if p.n:
        p.center = grid.mm(np.argwhere(p.mask).mean(0) + p.i0)


def make_ball(sp, pid, bone, side, lm, grid):
    p = Part(sp, pid, bone, side)
    c = resolve_point(sp, side, lm)
    r = sp['d'] / 2.0
    p.pivot, p.center = c, c
    bb = grid.box(c - r - 2, c + r + 2)
    if bb is None:
        return p
    i0, X, Y, Z = bb
    m = (X - c[0]) ** 2 + (Y - c[1]) ** 2 + (Z - c[2]) ** 2 <= r * r
    p.mask, p.i0, p.n = m, i0, int(m.sum())
    return p


# ------------------------------------------------------------------ volume + views
def paint(parts, grid):
    vol = np.zeros(grid.n, np.int16)
    for p in sorted(parts, key=lambda q: q.type == 'ball'):     # balls last: they stay visible over shells
        if p.mask is None:
            continue
        sl = tuple(slice(p.i0[k], p.i0[k] + p.mask.shape[k]) for k in range(3))
        v = vol[sl]
        v[p.mask] = p.idx
    return vol


def view_ids(vol, view, grid):
    """returns (img[rows z asc, cols u asc], u0): id of the visible part per pixel."""
    occ = vol > 0
    if view == 'side':                      # camera at -x looking +x; face (+y) on the left, u = -y
        idx = np.argmax(occ, axis=0)
        has = occ.any(0)
        ids = np.take_along_axis(vol, idx[None, :, :], 0)[0]
        ids = np.where(has, ids, 0)         # (ny, nz)
        img = ids[::-1, :].T
        u0 = -(grid.o[1] + grid.n[1] * grid.v)
    else:
        if view == 'front':                 # camera at +y: nearest = max y
            idx = grid.n[1] - 1 - np.argmax(occ[:, ::-1, :], axis=1)
        else:
            idx = np.argmax(occ, axis=1)
        has = occ.any(1)
        ids = np.take_along_axis(vol, idx[:, None, :], 1)[:, 0, :]
        ids = np.where(has, ids, 0)         # (nx, nz)
        if view == 'front':
            img = ids.T
            u0 = grid.o[0]
        else:
            img = ids[::-1, :].T
            u0 = -(grid.o[0] + grid.n[0] * grid.v)
    return np.ascontiguousarray(img), u0


def uv_of(view, p):
    return (p[0] if view == 'front' else -p[0] if view == 'back' else -p[1]), p[2]


class Canvas:
    def __init__(s, w=CW, h=CH):
        s.img = np.full((h * SS, w * SS, 3), (240, 247, 250), np.uint8)   # BGR cream
        s.S = HF / DEF['height']

    def P(s, view, u, z):
        return int(round((VIEW_CX[view] + u * s.S) * SS)), int(round((GROUND - z * s.S) * SS))


def warp_part_mask(m2d, u0, z0, vox, cv_, view):
    ys, xs = np.where(m2d)
    if len(ys) == 0:
        return None
    r0, r1 = max(ys.min() - 3, 0), min(ys.max() + 4, m2d.shape[0])
    c0, c1 = max(xs.min() - 3, 0), min(xs.max() + 4, m2d.shape[1])
    sub = cv2.GaussianBlur(m2d[r0:r1, c0:c1].astype(np.float32), (0, 0), BLUR_VOX[0])
    a = cv_.S * SS * vox
    # pixel (c, r) of sub -> canvas: x = SS*(cx + S*(u0 + c*vox)), y = SS*(GROUND - S*(z0 + (r+1)*vox)) (row r spans z0+r*vox..)
    X0 = int(math.floor(SS * (VIEW_CX[view] + cv_.S * (u0 + c0 * vox)))) - 2
    Y0 = int(math.floor(SS * (GROUND - cv_.S * (z0 + r1 * vox)))) - 2
    h, w = sub.shape
    Wd, Hd = int(math.ceil(a * w)) + 6, int(math.ceil(a * h)) + 6
    tx = SS * (VIEW_CX[view] + cv_.S * (u0 + c0 * vox)) - X0
    ty = SS * (GROUND - cv_.S * (z0 + r1 * vox)) - Y0
    M = np.float32([[a, 0, tx], [0, a, ty]])
    sub_flip = sub[::-1]                    # image rows top = highest z
    M = np.float32([[a, 0, tx], [0, a, ty]])
    dst = cv2.warpAffine(sub_flip, M, (Wd, Hd), flags=cv2.INTER_CUBIC)
    return (dst > 0.5).astype(np.uint8), X0, Y0


BLUR_VOX = [1.35]     # contour smoothing (voxels): kills the 4 mm stair-steps, keeps 20 mm features


def fill_mask(cnv, m, X0, Y0, col, lw=3):
    H, W = cnv.img.shape[:2]
    h, w = m.shape
    x0, y0, x1, y1 = max(X0, 0), max(Y0, 0), min(X0 + w, W), min(Y0 + h, H)
    if x1 <= x0 or y1 <= y0:
        return
    sub = m[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] > 0
    cnv.img[y0:y1, x0:x1][sub] = col
    cs, _ = cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(cnv.img, cs, -1, LINE[::-1], lw, cv2.LINE_AA, offset=(X0, Y0))


def hex2bgr(h):
    h = h.lstrip('#')
    return (int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16))


def mat_color(spec, name):
    m = spec.get('materials', {}).get(name)
    return hex2bgr(m['rgb']) if m and 'rgb' in m else (BASEC[2], BASEC[1], BASEC[0])


def draw_views(spec, parts, vol, grid, P, lm, cnv, views=('front', 'side', 'back'), detail=True):
    info = {}
    S = cnv.S
    for view in views:
        img, u0 = view_ids(vol, view, grid)
        info[view] = (img, u0)
        for p in parts:
            if p.mask is None or p.type == 'ball' or not p.spec.get('draw', True):
                continue
            m2 = img == p.idx
            if m2.sum() < 2:
                continue
            w = warp_part_mask(m2, u0, grid.o[2], grid.v, cnv, view)
            if w is None:
                continue
            mk, X0, Y0 = w
            fill_mask(cnv, mk, X0, Y0, tuple(int(c) for c in mat_color(spec, p.mat)), 3 if detail else 2)
        draw_art(spec, parts, P, lm, cnv, view)
        for p in parts:
            if p.type == 'ball' and p.mask is not None and p.spec.get('visible', True):
                vis = (img == p.idx).sum()
                expect = math.pi * (p.d / 2.0 / grid.v) ** 2
                if vis < 0.25 * expect:
                    continue
                u, z = uv_of(view, p.pivot)
                c = cnv.P(view, u, z)
                r = int(p.d / 2.0 * S * SS)
                cv2.circle(cnv.img, c, r, tuple(int(v) for v in mat_color(spec, p.mat)), -1, cv2.LINE_AA)
                cv2.circle(cnv.img, c, r, LINE[::-1], 3 if detail else 2, cv2.LINE_AA)
                cv2.circle(cnv.img, (c[0] - r // 3, c[1] - r // 3), max(2, r // 4), (150, 205, 235), -1, cv2.LINE_AA)
        if not detail:
            continue
        for p in parts:
            sp = p.spec
            if p.type in ('rod', 'cable'):
                only = sp.get('only')
                if only and view not in only:
                    continue
                q = np.array([cnv.P(view, *uv_of(view, pt)) for pt in p.path], np.int32)
                wd = max(2, int(sp.get('r', 3) * 2 * S * SS))
                cv2.polylines(cnv.img, [q], False, LINE[::-1], wd + 4, cv2.LINE_AA)
                cv2.polylines(cnv.img, [q], False, tuple(int(v) for v in mat_color(spec, p.mat)), wd, cv2.LINE_AA)
            elif p.type == 'line':
                key = 'pts_' + view
                if key not in sp:
                    continue
                k = sgn(p.side) if p.side else 1.0
                pts = [((x if view == 'side' else (x * k if view == 'front' else -(x * k))), z) for x, z in sp[key]]
                q = np.array([cnv.P(view, u, z) for u, z in pts], np.int32)
                cv2.polylines(cnv.img, [q], False, mat_color(spec, p.mat) if p.mat in spec.get('materials', {}) else GOLD[::-1], 3, cv2.LINE_AA)
            elif p.type == 'rivets':
                tgt = [q for q in parts if q.id == sp['on'] + ('.' + p.side if p.side else '')]
                if not tgt or tgt[0].mask is None or view == 'side':
                    continue
                m2 = img == tgt[0].idx
                if not m2.any():
                    continue
                col = tuple(int(v) for v in mat_color(spec, p.mat))
                pitch = sp.get('pitch', 10)
                rr = max(2, int(2.2 * S * SS))
                if sp.get('edges', True):
                    rows = np.where(m2.any(1))[0]
                    last = -1e9
                    for r_ in rows:
                        zz = grid.o[2] + (r_ + 0.5) * grid.v
                        if zz - last >= pitch:
                            cols = np.where(m2[r_])[0]
                            for cj in (cols.min() + 1.2, cols.max() - 0.2):
                                cv2.circle(cnv.img, cnv.P(view, u0 + (cj + 0.5) * grid.v + (4 if cj == cols.min() + 1.2 else -4), zz), rr, col, -1, cv2.LINE_AA)
                            last = zz
                for zr in sp.get('z_rows', []):
                    r_ = int((zr - grid.o[2]) / grid.v)
                    if 0 <= r_ < m2.shape[0] and m2[r_].any():
                        cols = np.where(m2[r_])[0]
                        for uu in np.arange(u0 + (cols.min() + 2) * grid.v, u0 + (cols.max() - 1) * grid.v, pitch):
                            cv2.circle(cnv.img, cnv.P(view, uu, zr), rr, col, -1, cv2.LINE_AA)
            elif p.type == 'face_detail' and view == 'front':
                f = sp
                ez = f.get('eye_z', 1590)
                for s_ in (-1, 1):
                    ex = s_ * f.get('eye_dx', 30)
                    cv2.ellipse(cnv.img, cnv.P(view, ex, ez), (int(f.get('eye_w', 12) * S * SS), int(f.get('eye_w', 12) * 0.55 * S * SS)), 0, 0, 360, (40, 150, 236), -1, cv2.LINE_AA)
                    cv2.polylines(cnv.img, [np.array([cnv.P(view, ex + d, ez + 16 + 0.12 * abs(d)) for d in (-15, 0, 15)], np.int32)], False, LINE[::-1], 2, cv2.LINE_AA)
                mz = f.get('mouth_z', 1522)
                cv2.polylines(cnv.img, [np.array([cnv.P(view, x, mz + dz) for x, dz in ((-18, 0), (0, 4), (18, 0), (0, -6))], np.int32)], True, LINE[::-1], 2, cv2.LINE_AA)
                cv2.polylines(cnv.img, [np.array([cnv.P(view, x, z) for x, z in ((0, ez - 12), (-5, ez - 46), (5, ez - 46))], np.int32)], False, LINE[::-1], 2, cv2.LINE_AA)
            elif p.type == 'hair_lines' and view == 'back':
                z0, z1 = sp.get('z', [1510, 1680])
                for x in np.linspace(-sp.get('w', 110), sp.get('w', 110), sp.get('n', 11)):
                    cv2.line(cnv.img, cnv.P(view, x * 0.6, z1), cnv.P(view, x, z0), (60, 80, 100), 2, cv2.LINE_AA)
    return info


# ------------------------------------------------------------------ vector art layer: hands, feet, face, hair
# Drawn as smooth anti-aliased vectors on top of the shells (the voxel body under them still feeds IoU/ROM checks).
# Spec: {"type": "art", "art": "hand"|"foot"|"face"|"hair", "bone": ..., "mat": ..., ...} - see references/scripts.md.
FING = [(-27, (43, 26, 20), 20, -6), (-9, (47, 29, 22), 21, -2), (9, (44, 27, 20), 20, 2), (26, (35, 21, 18), 18, 7)]
PALM_L, PALM_W, THUMB = 90.0, 80.0, (42, 33, 27)


def bez(p0, p1, p2, p3, n=24):
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2, p3 = (np.asarray(q, float) for q in (p0, p1, p2, p3))
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


def _col(spec, m, default=None):
    if m and m.startswith('#'):
        return hex2bgr(m)
    if m in spec.get('materials', {}):
        return tuple(int(v) for v in mat_color(spec, m))
    return default if default is not None else tuple(int(v) for v in mat_color(spec, m))


def _shade(c, f):
    return tuple(int(max(0, min(255, v * f))) for v in c)


def _poly(cnv, view, pts, col, lw=3, closed=True, fill=True, lc=None):
    q = np.array([cnv.P(view, u, z) for u, z in pts], np.int32)
    if fill:
        cv2.fillPoly(cnv.img, [q], col, cv2.LINE_AA)
    if lw:
        cv2.polylines(cnv.img, [q], closed, (lc or LINE[::-1]), lw, cv2.LINE_AA)


def _ball2(cnv, view, u, z, d, col, lw=2):
    c = cnv.P(view, u, z)
    r = max(2, int(d / 2.0 * cnv.S * SS))
    cv2.circle(cnv.img, c, r, col, -1, cv2.LINE_AA)
    cv2.circle(cnv.img, c, r, LINE[::-1], lw, cv2.LINE_AA)
    cv2.circle(cnv.img, (c[0] - r // 3, c[1] - r // 3), max(1, r // 4), (150, 205, 235), -1, cv2.LINE_AA)


def _capsule(a, b, ra, rb, n=9):
    a, b = np.asarray(a, float), np.asarray(b, float)
    t = b - a
    t = t / (np.linalg.norm(t) + 1e-9)
    nr = np.array([-t[1], t[0]])
    pts = [b + rb * (t * math.cos(x) + nr * math.sin(x)) for x in np.radians(np.linspace(-90, 90, n))]
    pts += [a + ra * (t * math.cos(x) + nr * math.sin(x)) for x in np.radians(np.linspace(90, 270, n))]
    return pts


def _rot2(v, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([c * v[0] - s * v[1], s * v[0] + c * v[1]])


def draw_hand(cnv, view, spec, sp, side, P, lm):
    k = sgn(side)
    w = np.array(uv_of(view, lm['wrist.' + side]), float)
    tip3 = (k * P['hand_tip'][0], P['hand_tip'][1], P['hand_tip'][2])
    t = np.array(uv_of(view, tip3), float) - w
    L = np.linalg.norm(t)
    d = t / (L + 1e-9)
    s = L / (PALM_L + 98.0)
    col, jc = _col(spec, sp.get('mat', 'base')), _col(spec, sp.get('joint_mat', 'brass'))
    lw = 2
    if view == 'side':                       # edge-on: palm slab, index finger curled forward (-u = face side), thumb in front
        fw = np.array([-1.0, 0.0])
        nr = np.array([-d[1], d[0]])
        if nr @ fw < 0:
            nr = -nr
        pk = w + d * PALM_L * s
        _poly(cnv, view, _capsule(w, pk, 15 * s, 13 * s), col, lw)
        b = pk + nr * 2 * s
        ax = d.copy()
        segs = []
        for ln, curl in zip((47, 29, 22), (10, 18, 22)):
            ax = _rot2(ax, curl if (_rot2(d, 1) @ fw) > (d @ fw) else -curl)
            e = b + ax * ln * s
            segs.append((b, e))
            b = e
        for (a_, e_), r in zip(segs, (10, 9, 8)):
            _poly(cnv, view, _capsule(a_, e_, r * s, r * s * 0.9), col, lw)
        for (a_, e_), dd in zip(segs, (13, 11, 10)):
            _ball2(cnv, view, a_[0], a_[1], dd * s, jc, 2)
        tb = w + d * 26 * s + nr * 13 * s
        te = tb + (d * 0.55 + nr * 0.55) * 58 * s
        _poly(cnv, view, _capsule(tb, te, 11 * s, 9 * s), col, lw)
        _ball2(cnv, view, tb[0], tb[1], 12 * s, jc, 2)
        return
    nr = np.array([-d[1], d[0]])
    if nr @ (-np.sign(w[0]) * np.array([1.0, 0.0])) < 0:    # +nr = toward the body midline (thumb side)
        nr = -nr
    W = PALM_W * s
    pk = w + d * PALM_L * s
    palm = [w - nr * W * 0.36, w + d * PALM_L * s * 0.55 - nr * W * 0.5, pk - nr * W * 0.46 + d * 2 * s,
            pk + d * 7 * s - nr * W * 0.12, pk + d * 7 * s + nr * W * 0.14, pk + nr * W * 0.46,
            w + d * PALM_L * s * 0.45 + nr * W * 0.52, w + nr * W * 0.36]
    # thumb first (behind the palm edge)
    tb = w + d * 24 * s + nr * W * 0.40
    ax = _rot2(d, 34 if (_rot2(d, 34) @ nr) > (d @ nr) else -34)
    joints, b = [], tb
    for ln, r in zip(THUMB, (12, 10.5, 9)):
        e = b + ax * ln * s * 0.82
        _poly(cnv, view, _capsule(b, e, r * s, r * s * 0.9), col, lw)
        joints.append(b)
        b = e
        ax = _rot2(ax, -8 if (_rot2(ax, -8) @ nr) < (ax @ nr) else 8)
    _poly(cnv, view, palm, col, lw)
    if view == 'back':
        cv2.polylines(cnv.img, [np.array([cnv.P(view, *(w + d * PALM_L * s * f + nr * W * g)) for f, g in ((0.25, -0.2), (0.6, -0.25))], np.int32)], False, _shade(col, 0.75), 2, cv2.LINE_AA)
    kn = []
    for off, lens, fwid, spread in FING:
        b = pk - nr * off * s + d * (2 if abs(off) < 15 else -2) * s       # index (off -27) sits next to the thumb (+nr)
        ax = _rot2(d, -spread if (_rot2(d, 1) @ nr) > (d @ nr) else spread)
        r = fwid / 2.0 * s
        for i, ln in enumerate(lens):
            e = b + ax * ln * s
            _poly(cnv, view, _capsule(b, e, r * (1 - 0.06 * i), r * (1 - 0.06 * (i + 1))), col, lw)
            kn.append((b, r * 1.25 * (1 - 0.08 * i)))
            b = e
    for c_, dd in kn + [(j, 11 * s) for j in joints]:
        _ball2(cnv, view, c_[0], c_[1], dd, jc, 2)


def draw_foot(cnv, view, spec, sp, side, P, lm):
    k = sgn(side)
    an = lm['ankle.' + side]
    col = _col(spec, sp.get('mat', 'base'))
    tc = _shade(col, 0.92)
    lw = 3
    if view == 'side':
        hy = an[1] - 55
        ty = hy + P['foot_len'] + P['foot_dy'] * 0
        prof = [(hy + 12, 0), (hy - 2, 18), (hy, 52), (hy + 14, 88), (an[1] - 26, P['ankle_h'] - 12), (an[1] + 22, P['ankle_h'] - 8),
                (an[1] + 62, 96), (ty - 70, 54), (ty - 62, 48), (ty - 62, 0)]
        toe = [(ty - 62, 0), (ty - 62, 48), (ty - 30, 38), (ty - 6, 26), (ty, 12), (ty - 10, 0)]
        sm = lambda pts: [(-y, z) for y, z in pts]
        _poly(cnv, view, sm(prof), col, lw)
        _poly(cnv, view, sm(toe), tc, lw)
        return
    u = an[0] if view == 'front' else -an[0]
    o = (1 if u > 0 else -1) * 6                      # foot splays slightly outward
    aw = P['ankle_w'] / 2.0 + 4
    if view == 'front':
        body = [(u - aw, P['ankle_h'] - 10), (u + aw, P['ankle_h'] - 10), (u + o + 40, 40), (u + o + 44, 30), (u + o - 44, 30), (u + o - 40, 40)]
        toe = [(u + o - 46, 32), (u + o + 46, 32), (u + o + 47, 10), (u + o + 40, 0), (u + o - 40, 0), (u + o - 47, 10)]
        _poly(cnv, view, body, col, lw)
        _poly(cnv, view, toe, tc, lw)
        for f in (-0.45, 0.05, 0.5):
            cv2.line(cnv.img, cnv.P(view, u + o + f * 46 + 8, 30), cnv.P(view, u + o + f * 46 + 8, 6), _shade(col, 0.7), 2, cv2.LINE_AA)
    else:
        heel = [(u - aw, P['ankle_h'] - 10), (u + aw, P['ankle_h'] - 10), (u + 34, 60), (u + 32, 14), (u + 20, 0), (u - 20, 0), (u - 32, 14), (u - 34, 60)]
        _poly(cnv, view, heel, col, lw)


def face_profile(P, hy):
    """(y forward, z) outline of a mannequin head: front profile then back of the skull."""
    hz = P['head_z']
    fr = [(hy + 60, hz + 90), (hy + 84, hz + 56), (hy + 96, hz + 16), (hy + 99, hz - 2), (hy + 92, hz - 12), (hy + 98, hz - 22),
          (hy + 114, hz - 48), (hy + 112, hz - 54), (hy + 100, hz - 58), (hy + 104, hz - 68), (hy + 98, hz - 76), (hy + 102, hz - 84),
          (hy + 94, hz - 96), (hy + 100, hz - 112), (hy + 92, hz - 122), (hy + 70, hz - 128), (hy + 42, hz - 134), (hy + 34, hz - 160)]
    bk = [(hy + 98 * math.cos(math.radians(a)), hz + 102 * math.sin(math.radians(a))) for a in np.linspace(80, 235, 18)]
    return fr[::-1] + [(hy - 4, hz + 104)] + bk + [(hy - 30, hz - 120), (hy - 18, hz - 160)]


def draw_face(cnv, view, spec, sp, P, lm):
    col = _col(spec, sp.get('mat', 'base'))
    eye = _col(spec, sp.get('eye', '#e0a030'))
    lip = _col(spec, sp.get('lip', '#b07a6c'))
    hz, chin = P['head_z'], P['chin_h']
    hy = lm['head'][1]
    ez = sp.get('eye_z', hz - 8)
    mz = sp.get('mouth_z', chin + 42)
    if view == 'side':
        _poly(cnv, view, [(-y, z) for y, z in face_profile(P, hy)], col, 3)
        ex = -(hy + 88)
        _poly(cnv, view, [(ex - 6, ez), (ex + 2, ez + 5), (ex + 8, ez), (ex + 2, ez - 3)], eye, 2)
        cv2.line(cnv.img, cnv.P(view, -(hy + 100), mz - 8), cnv.P(view, -(hy + 86), mz - 8), LINE[::-1], 2, cv2.LINE_AA)
        return
    if view != 'front':
        _poly(cnv, view, [(96 * math.cos(a), hz + 102 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 40)], col, 3)
        return
    rx, top = sp.get('w', 132) / 2.0, hz + 104
    pts = []
    for a in np.linspace(0, 2 * math.pi, 64, endpoint=False):
        sa = math.sin(a)
        if sa >= 0:
            pts.append((rx * 1.12 * math.cos(a), ez + (top - ez) * sa))
        else:
            q = -sa
            pts.append((rx * math.cos(a) * (1 - 0.42 * q ** 2.2), ez - (ez - chin) * q))
    _poly(cnv, view, pts, col, 3)
    for s_ in (-1, 1):
        ex, ew = s_ * sp.get('eye_dx', 30), sp.get('eye_w', 26) / 2.0
        up = [(ex - ew, ez), (ex - ew * 0.4, ez + 7), (ex + ew * 0.5, ez + 6), (ex + ew, ez + 1)]
        lo = [(ex + ew, ez + 1), (ex + ew * 0.3, ez - 5), (ex - ew * 0.5, ez - 4)]
        _poly(cnv, view, [(ex * 1.0 + (u - ex) * s_, z) for u, z in up + lo], eye, 2)
        cv2.circle(cnv.img, cnv.P(view, ex, ez + 1), max(2, int(3.2 * cnv.S * SS)), (30, 40, 60), -1, cv2.LINE_AA)
        cv2.polylines(cnv.img, [np.array([cnv.P(view, ex + (u - ex) * s_, z) for u, z in up], np.int32)], False, LINE[::-1], 3, cv2.LINE_AA)
        brow = bez((ex - s_ * 16, ez + 15), (ex - s_ * 4, ez + 22), (ex + s_ * 8, ez + 22), (ex + s_ * 18, ez + 16), 12)
        cv2.polylines(cnv.img, [np.array([cnv.P(view, u, z) for u, z in brow], np.int32)], False, _shade(col, 0.55), 2, cv2.LINE_AA)
    nose = [(-3, ez - 6), (-6, ez - 38), (-9, ez - 46), (0, ez - 50), (9, ez - 46)]
    cv2.polylines(cnv.img, [np.array([cnv.P(view, u, z) for u, z in nose], np.int32)], False, _shade(col, 0.6), 2, cv2.LINE_AA)
    lips = [(-17, mz), (-6, mz + 5), (0, mz + 3), (6, mz + 5), (17, mz), (8, mz - 6), (-8, mz - 6)]
    _poly(cnv, view, lips, lip, 2)
    cv2.line(cnv.img, cnv.P(view, -16, mz), cnv.P(view, 16, mz), LINE[::-1], 2, cv2.LINE_AA)


HAIR = {  # half-outline (x >= 0) per style: outer edge from crown to the tips; z_end = tip height
    'bob': dict(outer=[(0, 1712), (64, 1700), (108, 1666), (128, 1612), (131, 1560), (126, 1518), (114, 1496)], inner=[(94, 1502), (80, 1540), (72, 1600)],
                back=[(0, 1712), (-70, 1700), (-110, 1650), (-118, 1590), (-112, 1530), (-96, 1494), (-74, 1500)], front_y=92, nape=1500),
    'long': dict(outer=[(0, 1712), (64, 1700), (108, 1666), (128, 1612), (134, 1540), (146, 1440), (156, 1340), (146, 1290)], inner=[(118, 1300), (96, 1420), (78, 1530), (72, 1600)],
                 back=[(0, 1712), (-70, 1700), (-110, 1650), (-120, 1560), (-118, 1440), (-104, 1320), (-84, 1290), (-60, 1330)], front_y=92, nape=1320),
    'crop': dict(outer=[(0, 1708), (62, 1696), (100, 1664), (110, 1620), (108, 1578)], inner=[(98, 1580), (90, 1630)],
                 back=[(0, 1708), (-70, 1694), (-104, 1640), (-104, 1580), (-90, 1536), (-70, 1540)], front_y=86, nape=1540),
}


def draw_hair(cnv, view, spec, sp, P, lm):
    style = sp.get('style', 'bob')
    H = HAIR.get(style, HAIR['bob'])
    col = _col(spec, sp.get('mat', 'hair'))
    dark, light = _shade(col, 0.62), _shade(col, 1.35)
    k = sgn(sp.get('fringe', 'R'))
    hy = lm['head'][1]
    rng = np.random.RandomState(7)
    full = H['outer'] + [(-x, z) for x, z in H['outer'][::-1]][:-1]

    def strands(p0, ends, bulge, c, n_w=2):
        for e in ends:
            m = (np.asarray(p0) + np.asarray(e)) / 2
            p1 = (p0[0] + (e[0] - p0[0]) * 0.35 + bulge[0] * np.sign(e[0] - p0[0] + 1e-6), p0[1] + bulge[1])
            p2 = (e[0] + (e[0] - m[0]) * 0.18 + bulge[0] * 0.5 * np.sign(e[0] + 1e-6), m[1] - bulge[1] * 0.4)
            q = bez(p0, p1, p2, e, 20)
            cv2.polylines(cnv.img, [np.array([cnv.P(view, u, z) for u, z in q], np.int32)], False, c, n_w, cv2.LINE_AA)

    if view in ('front', 'back'):
        mir = 1 if view == 'front' else -1
        if view == 'back':
            _poly(cnv, view, full, col, 3)
            ends = [(x, z) for x, z in (H['outer'][3:] + [(x * 0.6, H['outer'][-1][1] + 2) for x in (60, 30, 0)])]
            ends = ends + [(-x, z) for x, z in ends]
            strands((0, H['outer'][0][1] - 4), ends, (18, 2), dark)
            strands((0, H['outer'][0][1] - 4), [(x * 0.8 + rng.uniform(-6, 6), z + 20) for x, z in ends[::2]], (12, 2), light, 1)
            return
        return  # front-view hair is split into back mass (before face) and curtains/fringe (after): see draw_hair_front
    # side view: hair cap over the skull, tips at the nape/jaw; the face (-u side) stays open
    fy = hy + H['front_y']
    cap = [(fy - 8, 1650), (fy - 30, 1684), (hy + 20, 1712)] + [(hy + x, z) for x, z in H['back'][1:]] + \
          [(hy - 10, H['nape'] + 14), (hy + 30, 1530 if style != 'crop' else 1580), (hy + 52, 1572 if style != 'crop' else 1600), (hy + 62, 1612), (fy + 2, 1600), (fy + 6, 1618)]
    _poly(cnv, view, [(-y, z) for y, z in cap], col, 3)
    ends = [(hy + x, z) for x, z in H['back'][2:]] + [(hy - 10, H['nape'] + 16), (hy + 30, 1534 if style != 'crop' else 1582), (hy + 56, 1576 if style != 'crop' else 1602), (fy + 2, 1604)]
    p0 = (-(hy + 20), 1708)
    strands(p0, [(-y, z) for y, z in ends], (10, 4), dark)
    strands(p0, [(-y + rng.uniform(-8, 8), z + 18) for y, z in ends[::2]], (8, 3), light, 1)


def draw_hair_front(cnv, spec, sp, P, lm, layer):
    view = 'front'
    style = sp.get('style', 'bob')
    H = HAIR.get(style, HAIR['bob'])
    col = _col(spec, sp.get('mat', 'hair'))
    dark, light = _shade(col, 0.62), _shade(col, 1.35)
    k = sgn(sp.get('fringe', 'R'))
    rng = np.random.RandomState(11)
    top = H['outer'][0][1]
    if layer == 'back':
        _poly(cnv, view, H['outer'] + [(-x, z) for x, z in H['outer'][::-1]][:-1], _shade(col, 0.8), 3)
        return
    part = (-k * 22, top - 4)
    ez = sp.get('eye_z', P['head_z'] - 8)
    for s_ in (-1, 1):                     # side curtains over the face edges
        cur = [(s_ * x, z) for x, z in H['outer'][1:]] + [(s_ * x, z) for x, z in H['inner']] + [(s_ * 50, top - 40)]
        _poly(cnv, view, cur, col, 3)
    if style == 'crop':
        fr = [part, (-k * 64, top - 30), (-k * 58, top - 58), (-k * 10, top - 64), (k * 40, top - 70), (k * 76, top - 60), (k * 70, top - 26)]
    else:                                  # asymmetric fringe: sweeps from the parting across the forehead, tip over one eye
        fr = [part, (-k * 60, top - 30), (-k * 58, top - 58), (-k * 22, top - 70), (k * 8, ez + 30), (k * 28, ez + 6), (k * 40, ez - 16),
              (k * 52, ez - 6), (k * 64, ez + 14), (k * 80, ez + 48), (k * 84, top - 50), (k * 54, top - 14)]
    _poly(cnv, view, fr, col, 3)
    ends_l = [(s_ * x + rng.uniform(-4, 4), z + 4) for s_ in (-1, 1) for x, z in (H['outer'][3:] + H['inner'][:2])]
    ends_f = [fr[i] for i in range(3, len(fr) - 2)]
    for ends, w_, c in ((ends_l, 2, dark), (ends_f, 2, dark)):
        for e in ends:
            p0 = np.array(part, float)
            e = np.array(e, float)
            out_ = np.sign(e[0] - p0[0] + 1e-6)
            p1 = p0 + np.array([out_ * abs(e[0] - p0[0]) * 0.55 + out_ * 14, 6.0])
            p2 = np.array([e[0] + out_ * 10 * (abs(e[0]) > 90), (p0[1] + e[1]) / 2 + 10])
            q = bez(p0, p1, p2, e, 22)
            cv2.polylines(cnv.img, [np.array([cnv.P(view, u, z) for u, z in q], np.int32)], False, c, w_, cv2.LINE_AA)
    for e in ends_f[::2] + ends_l[::3]:
        p0 = np.array(part, float) + (rng.uniform(-6, 6), -2)
        e = np.array(e, float) + (rng.uniform(-8, 8), 14)
        q = bez(p0, p0 + ((e[0] - p0[0]) * 0.6, 4), (e[0], (p0[1] + e[1]) / 2), e, 18)
        cv2.polylines(cnv.img, [np.array([cnv.P(view, u, z) for u, z in q], np.int32)], False, light, 1, cv2.LINE_AA)


def draw_art(spec, parts, P, lm, cnv, view):
    arts = [p for p in parts if p.type == 'art']
    if not arts:
        return
    by = {}
    for p in arts:
        by.setdefault(p.spec['art'], []).append(p)
    hair = by.get('hair', [None])[0]
    # far side first in the side view (camera at -x: the +x side is behind)
    order = sorted(by.get('foot', []) + by.get('hand', []), key=lambda p: -sgn(p.side) if view == 'side' else 0)
    for p in order:
        (draw_foot if p.spec['art'] == 'foot' else draw_hand)(cnv, view, spec, p.spec, p.side, P, lm)
    if hair is not None and view == 'front':
        draw_hair_front(cnv, spec, hair.spec, P, lm, 'back')
    for p in by.get('face', []):
        draw_face(cnv, view, spec, p.spec, P, lm)
    if hair is not None:
        if view == 'front':
            draw_hair_front(cnv, spec, hair.spec, P, lm, 'front')
        else:
            draw_hair(cnv, view, spec, hair.spec, P, lm)


# ------------------------------------------------------------------ sheet text helpers
def font(sz, bold=False):
    for f in (('arialbd.ttf' if bold else 'arial.ttf'), 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'):
        try:
            return ImageFont.truetype(f, sz)
        except Exception:
            pass
    return ImageFont.load_default()


def wrap(txt, w):
    out, cur = [], ''
    for wd in txt.split():
        if len(cur) + len(wd) + 1 > w:
            out.append(cur)
            cur = wd
        else:
            cur = (cur + ' ' + wd).strip()
    return out + ([cur] if cur else [])


def width_at(info, view, grid, z, ids=None, side=None, exclude=None):
    img, u0 = info[view]
    r = int((z - grid.o[2]) / grid.v)
    if not (0 <= r < img.shape[0]):
        return None
    row = img[r]
    sel = row > 0
    if ids is not None:
        sel = np.isin(row, ids)
    elif exclude is not None:
        sel &= ~np.isin(row, exclude)
    cols = np.where(sel)[0]
    if side:
        uc = u0 + (cols + 0.5) * grid.v
        cols = cols[(uc > 0) if side == 'L' else (uc < 0)]
    if len(cols) == 0:
        return None
    return (u0 + cols.min() * grid.v, u0 + (cols.max() + 1) * grid.v)


DEF_CALLOUTS = [('shoulder caps', 'shoulder_h', 'front', 'cap', None), ('bust', 'bust_h', 'front', None, None),
                ('waist', 'waist_h', 'front', None, None), ('hips', 'hip_h', 'front', None, None),
                ('thigh', 760, 'front', None, 'L'), ('knee', 'knee_h', 'front', None, 'L'), ('calf', 400, 'front', None, 'L'),
                ('ankle', 'ankle_h', 'front', None, 'L'), ('bust D', 'bust_h', 'side', None, None),
                ('waist D', 'waist_h', 'side', None, None), ('hip D', 'hip_h', 'side', None, None), ('calf D', 400, 'side', None, None)]


def draw_callouts(spec, P, parts, info, grid, cnv, texts):
    S = cnv.S
    res = []
    cl = spec.get('callouts')
    items = [(c['label'], c['z'], c.get('view', 'front'), c.get('ids'), c.get('side')) for c in cl] if cl else DEF_CALLOUTS
    arms = [p.idx for p in parts if p.bone.split('.')[0] in ('upper_arm', 'forearm', 'hand')]
    for label, z, view, idsel, side in items:
        z = P[z] if isinstance(z, str) else z
        ids = None
        if idsel:
            sel = [idsel] if isinstance(idsel, str) else idsel
            ids = [p.idx for p in parts if p.mask is not None and any(x in p.id for x in sel)]
        w = width_at(info, view, grid, z, ids, side, None if idsel or view != 'front' else arms)
        if w is None:
            continue
        mm = w[1] - w[0]
        res.append((label, round(mm)))
        col = BLUE[::-1] if view == 'front' else REDC[::-1]
        a, b = cnv.P(view, w[0], z), cnv.P(view, w[1], z)
        cv2.line(cnv.img, a, b, col, 3, cv2.LINE_AA)
        for pt in (a, b):
            cv2.line(cnv.img, (pt[0], pt[1] - 8), (pt[0], pt[1] + 8), col, 2, cv2.LINE_AA)
        xe = b[0] + 20 * SS + (int(120 * S * SS) if view == 'front' and label != 'shoulder caps' else 0)
        if view == 'front' and label != 'shoulder caps':
            xe = int((VIEW_CX['front'] + 215 * S) * SS) + 10
        cv2.line(cnv.img, (b[0] + 6, b[1]), (xe, b[1]), (150, 150, 150), 1, cv2.LINE_AA)
        texts.append(('%s %d' % (label, round(mm)), xe // SS + 4, b[1] // SS - 8, col[::-1], 14))
    return res


def ruler_and_levels(cnv, P, texts):
    S = cnv.S
    x0 = 140
    cv2.line(cnv.img, (x0 * SS, int((GROUND - P['height'] * S) * SS)), (x0 * SS, GROUND * SS), LINE[::-1], 4, cv2.LINE_AA)
    cv2.line(cnv.img, (x0 * SS, GROUND * SS), (1990 * SS, GROUND * SS), LINE[::-1], 5, cv2.LINE_AA)
    for cm in range(0, int(P['height'] / 10) + 1, 5):
        y = int((GROUND - cm * 10 * S) * SS)
        ln = 22 if cm % 10 == 0 else 12
        cv2.line(cnv.img, (x0 * SS, y), ((x0 + ln) * SS, y), LINE[::-1], 2, cv2.LINE_AA)
        if cm % 10 == 0:
            texts.append(('%d' % cm, x0 + 28, y // SS - 9, LINE, 14))
    texts.append(('cm', 124, int(GROUND - P['height'] * S) - 40, LINE, 15))
    for name, key in (('top of head', 'height'), ('chin', 'chin_h'), ('shoulder', 'shoulder_h'), ('bust', 'bust_h'), ('waist', 'waist_h'),
                      ('hip joint', 'hip_h'), ('crotch', 'crotch_h'), ('knee', 'knee_h'), ('ankle', 'ankle_h')):
        y = int((GROUND - P[key] * S) * SS)
        for xx in range(190 * SS, 1990 * SS, 28):
            cv2.line(cnv.img, (xx, y), (xx + 14, y), (200, 200, 200), 1)
        texts.append(('%s %d' % (name, P[key]), 8, y // SS - 9, BLUE, 14))


# ------------------------------------------------------------------ checks
def rot_matrix(axis, deg):
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    if axis == 'x':
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if axis == 'y':
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def descendants(skel, bone):
    out = {bone}
    ch = True
    while ch:
        ch = False
        for b, par in skel.items():
            if par in out and b not in out:
                out.add(b)
                ch = True
    return out


GRID_VOX = [4.0]


def depth_est(solid, kh):
    """penetration depth (mm) of hit voxels into the static solid: distance to its surface."""
    if ndi is None or len(kh) == 0:
        return np.full(len(kh), GRID_VOX[0])
    lo, hi = np.maximum(kh.min(0) - 10, 0), np.minimum(kh.max(0) + 11, solid.shape)
    crop = np.pad(solid[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]], 1)
    dist = ndi.distance_transform_edt(crop)
    return dist[kh[:, 0] - lo[0] + 1, kh[:, 1] - lo[1] + 1, kh[:, 2] - lo[2] + 1] * GRID_VOX[0]


def rom_sweep(spec, parts, grid, lm, tol=3.0, steps=(0.2, 0.4, 0.55, 0.7, 0.8, 0.9, 1.0)):
    skel = SKEL_ALL(spec)
    out = []
    shells = [p for p in parts if p.collide and p.mask is not None]
    own = np.zeros(grid.n, np.int16)
    for p in shells:
        sl = tuple(slice(p.i0[k], p.i0[k] + p.mask.shape[k]) for k in range(3))
        own[sl][p.mask] = p.idx
    by = {p.idx: p for p in shells}
    for j in spec.get('joints', []):
        if 'axes' not in j:
            continue
        side = 'L' if (j['bone'] + '.L') in skel else ''
        bone = j['bone'] + ('.' + side if side else '')
        desc = descendants(skel, bone)
        pv = np.array(lm[j['at'] + '.' + side] if side and (j['at'] + '.' + side) in lm else lm[j['at']], float)
        moved = [p for p in shells if p.bone in desc]
        static = [p for p in shells if p.bone not in desc]
        if not moved or not static:
            continue
        solid = np.isin(own, [p.idx for p in static])
        # voxels inside the joint's own ball are hidden by it: not a collision
        rb = max([b.d / 2.0 for b in parts if b.type == 'ball' and b.pivot is not None and np.linalg.norm(b.pivot - pv) < 1.0] + [0.0])
        mpts = []
        for p in moved:
            xyz = grid.mm(np.argwhere(p.mask) + p.i0)
            mpts.append((p, xyz[np.linalg.norm(xyz - pv, axis=1) > rb]))

        dbl = j.get('double')
        if dbl:                       # BJD double hinge: link turns half about the upper pivot, the shin the other half about the lower
            p1, p2 = pv + np.array(dbl.get('upper', [0, 0, 22]), float), pv + np.array(dbl.get('lower', [0, 0, -22]), float)

        def collide(R):
            hits = {}
            for p, xyz in mpts:
                if dbl:
                    Rh = rot_matrix('x', math.degrees(math.atan2(R[2, 1], R[1, 1])) / 2.0)
                    q = ((xyz - p2) @ Rh.T + p2 - p1) @ Rh.T + p1
                else:
                    q = (xyz - pv) @ R.T + pv
                k = np.floor((q - grid.o) / grid.v).astype(int)
                okk = np.all((k >= 0) & (k < np.array(grid.n)), axis=1)
                kk = k[okk]
                inside = solid[kk[:, 0], kk[:, 1], kk[:, 2]]
                if not inside.any():
                    continue
                kh = kk[inside]
                sid = own[kh[:, 0], kh[:, 1], kh[:, 2]]
                depth = depth_est(solid, kh)
                for s_id in np.unique(sid):
                    sel = sid == s_id
                    hits[(p.id, by[int(s_id)].id)] = float(depth[sel].max())
            return hits
        rest = collide(np.eye(3))
        for ax, (lo, hi) in j['axes'].items():
            for lim in (lo, hi):
                if abs(lim) < 1e-6:
                    continue
                worst, safe = None, 0.0
                for f in steps:
                    ang = lim * f
                    hits = collide(rot_matrix(ax, -ang if ax == 'y' else ang))   # +y = outward on the L side
                    bad = False
                    for key, d in hits.items():
                        ex = d - rest.get(key, 0.0)
                        if ex >= tol:
                            bad = True
                            if worst is None or ex > worst['excess_mm']:
                                worst = dict(joint=j['name'] + ('.' + side if side else ''), axis=ax, angle=round(ang, 1), limit=lim,
                                             moved=key[0], static=key[1], excess_mm=round(ex, 1), at=j['at'])
                    if not bad and worst is None:
                        safe = ang
                if worst:
                    worst['safe_deg'] = round(safe, 1)
                out.append(worst or dict(joint=j['name'] + ('.' + side if side else ''), axis=ax, limit=lim, ok=True))
    return out


def check_symmetry(parts, info):
    res = {'pairs': [], 'view_iou': {}}
    byid = {p.id: p for p in parts}
    for p in parts:
        if p.id.endswith('.L') and p.id[:-2] + '.R' in byid:
            q = byid[p.id[:-2] + '.R']
            res['pairs'].append((p.id[:-2], round(min(p.n, q.n) / max(p.n, q.n), 3) if max(p.n, q.n) else 1.0))
    for v in ('front', 'back'):
        s = info[v][0] > 0
        n = s.shape[1]
        m0 = int(round(-info[v][1] / GRID_VOX[0] - 0.5 + 0.5))
        a = np.zeros_like(s)
        for j in range(n):
            jj = 2 * m0 - 1 - j
            if 0 <= jj < n:
                a[:, j] = s[:, jj]
        res['view_iou'][v] = round(float((s & a).sum() / max((s | a).sum(), 1)), 3)
    res['ok'] = all(r >= 0.9 for _, r in res['pairs']) and all(v >= 0.9 for v in res['view_iou'].values())
    return res


def check_palette(spec, parts, info):
    mats = spec.get('materials', {})
    cnt, tot = {}, 0
    byi = {p.idx: p for p in parts}
    for v in ('front', 'back', 'side'):
        img = info[v][0]
        for i in np.unique(img[img > 0]):
            n = int((img == i).sum())
            cnt[byi[int(i)].mat] = cnt.get(byi[int(i)].mat, 0) + n
            tot += n
    pct = {k: round(100.0 * v / max(tot, 1), 1) for k, v in cnt.items()}
    warn = [k for k, v in pct.items() if mats.get(k, {}).get('role') == 'accent' and v > 10]
    return dict(percent=pct, warn_accent_over_10=warn)


def check_silhouette(info, grid):
    out = {}
    for v in ('front', 'side', 'back'):
        s = (info[v][0] > 0).astype(np.uint8)
        ys, xs = np.where(s)
        n, lab, st, _ = cv2.connectedComponentsWithStats(s)
        comps = int((st[1:, cv2.CC_STAT_AREA] > 20).sum())
        bb = (xs.max() - xs.min() + 1) * (ys.max() - ys.min() + 1)
        rows = s.sum(1)
        out[v] = dict(area_cm2=round(float(s.sum()) * grid.v ** 2 / 100), fill=round(float(s.sum() / bb), 3), components=comps,
                      width_mm=round(float((xs.max() - xs.min() + 1) * grid.v)),
                      thin_rows=int(((rows > 0) & (rows * grid.v < 25)).sum()))
    out['ok'] = all(out[v]['components'] == 1 for v in ('front', 'side', 'back'))
    return out


def check_rig(spec, parts, lm, grid):
    skel = SKEL_ALL(spec)
    res = {'bones_without_part': [], 'pivot_not_in_ball': [], 'no_parent_overlap': []}
    used = {p.bone for p in parts if p.type in ('shell', 'ball', 'rod', 'cable')}
    for b in skel:
        if b not in used:
            res['bones_without_part'].append(b)
    balls = [p for p in parts if p.type == 'ball' and p.pivot is not None]
    for j in spec.get('joints', []):
        if j.get('type') != 'ball':
            continue
        for s in (('L', 'R') if (j['at'] + '.L') in lm else ('',)):
            pv = np.array(lm[j['at'] + ('.' + s if s else '')], float)
            if not any(np.linalg.norm(b.pivot - pv) <= b.d / 2.0 for b in balls):
                res['pivot_not_in_ball'].append(j['name'] + ('.' + s if s else ''))
                break
    shells = [p for p in parts if p.type in ('shell', 'ball') and p.mask is not None]
    for b, par in skel.items():
        if par is None:
            continue
        mine, theirs = [p for p in shells if p.bone == b], [p for p in shells if p.bone == par]
        if not mine or not theirs:
            continue
        occ = np.zeros(grid.n, bool)
        for p in theirs:
            sl = tuple(slice(p.i0[k], p.i0[k] + p.mask.shape[k]) for k in range(3))
            occ[sl] |= p.mask
        hit = False
        for p in mine:
            ii = np.argwhere(p.mask) + p.i0
            for d in [(0, 0, 0), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]:
                k = np.clip(ii + np.array(d), 0, np.array(grid.n) - 1)
                if occ[k[:, 0], k[:, 1], k[:, 2]].any():
                    hit = True
                    break
            if hit:
                break
        if not hit:
            res['no_parent_overlap'].append('%s->%s' % (b, par))
    res['ok'] = not any(res[k] for k in ('bones_without_part', 'pivot_not_in_ball', 'no_parent_overlap'))
    return res


def find_gaps(spec, parts, lm):
    gaps = []
    bones = {p.bone.split('.')[0] for p in parts if p.type != 'body'}

    def G(gid, what, opts):
        gaps.append(dict(id=gid, what=what, options=opts))
    for need, nice, opts in (
            ('hand', 'hands', ['mitten plate (one rigid shell, 1 bone)', '3-phalanx fingers with S knuckle balls (15 bones)', 'gloved 2-part hand: palm shell + fused finger fan']),
            ('head', 'head/face', ['sealed mask + hair shell', 'mask with open mechanical skull back', 'full helmet, no face']),
            ('foot', 'feet', ['block foot + toe hinge', 'heeled boot shell with toe plate', 'bare foot shell, 2 bones']),
            ('neck', 'neck', ['two rods + ball under the jaw', 'ribbed sleeve', 'single collar ring over a ball']),
            ('chest', 'chest shell', ['bust shell + collar', 'plate cuirass', 'open ribcage cage'])):
        if need not in bones:
            G('no_' + need, 'no %s design: no part on bone %s*, the grey template body shows instead' % (nice, need), opts)
    if not any(p.spec.get('half') == 'back' or (p.type == 'line' and 'pts_back' in p.spec) or p.type == 'hair_lines'
               or (p.type == 'ball' and p.spec.get('zs')) for p in parts):
        G('no_back_detail', 'no back-view detail (no back-half shell, back line, spine row or hair strands)',
          ['spine ball column along the back', 'back plate with seam + kintsugi lines', 'plain back, silhouette-only (state it)'])
    for j in spec.get('joints', []):
        base = j['at']
        key = base + '.L' if base + '.L' in lm else base
        if j.get('type') == 'ball' and key in lm:
            cover = [p for p in parts if p.type == 'ball' and p.pivot is not None and np.linalg.norm(p.pivot - np.array(lm[key], float)) <= p.d / 2.0 + 1]
            if not cover:
                G('joint_no_ball_' + j['name'], 'joint "%s" has no ball part at its pivot (exposed gap)' % j['name'],
                  ['add a visible ball (diameter = 0.8 x limb width)', 'hide it under an overlapping sleeve/cover shell', 'fill with a flexible bellows band'])
        if not j.get('why'):
            G('joint_no_why_' + j['name'], 'joint "%s" has no cause -> effect line' % j['name'], ['write one line: what the shape lets the joint do'])
        if 'axes' not in j:
            G('joint_no_rom_' + j['name'], 'joint "%s" has no ROM axes: cannot be swept' % j['name'],
              ['use the human ROM preset', 'reduce to a hinge (one axis)', 'set ROM from the animation list'])
    jn = {j['at'] for j in spec.get('joints', [])}
    for need in ('neck', 'shoulder', 'elbow', 'wrist', 'waist', 'hip', 'knee', 'ankle'):
        if need not in jn:
            G('no_joint_' + need, 'no joint declared for %s' % need, ['ball joint (3 DOF)', 'hinge (1 DOF)', 'fixed / no joint (rigid, state it)'])
    if not spec.get('proportions'):
        G('default_proportions', 'proportions come entirely from the female_170 template',
          ['give key heights (shoulder, hip, knee) from the brief', 'pick a stylisation: heroic 8 heads / realistic 7.5 / chibi 5', 'add refs and fit'])
    mats = spec.get('materials', {})
    for m in {p.mat for p in parts if p.type != 'body'}:
        if m not in mats and m != 'base':
            G('mat_undefined_' + m, 'material "%s" is used by a part but not in the palette' % m, ['add it to materials with rgb + role', 'reuse an existing palette colour', 'drop the part'])
    for m, v in mats.items():
        if 'role' not in v:
            G('mat_no_role_' + m, 'palette colour "%s" has no role' % m, ['shell (large calm area)', 'accent (<10 % of area)', 'structure (joints, frame)'])
    if not any(p.type in ('rivets', 'line') for p in parts):
        G('no_decoration', 'no surface decoration (rivets / plate lines / kintsugi): large flat areas',
          ['rivet rows on plate edges', 'gold crack lines (kintsugi)', 'engraved panel seams'])
    return gaps


def iou_check(spec, info, grid, out, vox):
    res = {}
    for v, r in spec.get('refs', {}).items():
        mp = os.path.expandvars(r['mask'])                       # $VARS allowed; relative = next to the spec file
        mp = mp if os.path.isabs(mp) else os.path.join(spec.get('_dir', '.'), mp)
        if not os.path.isfile(mp):
            spec.setdefault('_refs_missing', []).append(mp)      # reported, never a crash: IoU skipped for that view
            continue
        ref = np.load(mp) if mp.endswith('.npy') else np.array(Image.open(mp).convert('L')) > 127
        ref = ref > 0
        top, bot = r['top'], r['bot']
        mmpx = spec.get('height', 1700) / float(bot - top)
        img, u0 = info[v]
        sil = img > 0
        ys, xs = np.where(sil)
        ucen = u0 + (xs.mean() + 0.5) * vox
        rys, rxs = np.where(ref)
        H, W = ref.shape
        rr, cc = np.mgrid[0:H, 0:W]
        z = (bot - rr - 0.5) * mmpx
        ii = np.floor((z - grid.o[2]) / vox).astype(int)
        best = (-1.0, None, 0)
        for sh in range(-6, 7):          # register: best lateral shift of +-6 voxels (+-24 mm) around the centroid match
            u = (cc - rxs.mean()) * mmpx + ucen + sh * vox
            jj = np.floor((u - u0) / vox).astype(int)
            ok = (ii >= 0) & (ii < sil.shape[0]) & (jj >= 0) & (jj < sil.shape[1])
            m = np.zeros(ref.shape, bool)
            m[ok] = sil[ii[ok], jj[ok]]
            iou = float((m & ref).sum()) / max(float((m | ref).sum()), 1)
            if iou > best[0]:
                best = (iou, m, sh)
        mine = best[1]
        res[v] = round(best[0], 3)
        ov = np.full((H, W, 3), 255, np.uint8)
        ov[ref & ~mine] = (60, 60, 230)
        ov[mine & ~ref] = (230, 120, 40)
        ov[mine & ref] = (170, 170, 170)
        cv2.imwrite(os.path.join(out, 'iou_%s.png' % v), ov)
    return res


# ------------------------------------------------------------------ sheet
def build(spec, vox):
    P = dict(DEF)
    P.update(spec.get('proportions', {}))
    GRID_VOX[0] = vox
    grid = Grid(vox)
    parts, segs, lm = build_parts(spec, P, grid)
    return P, grid, parts, segs, lm, paint(parts, grid)


def render_sheet(spec, P, grid, parts, lm, vol, checks, path):
    cnv = Canvas()
    texts = []
    info = draw_views(spec, parts, vol, grid, P, lm, cnv)
    ruler_and_levels(cnv, P, texts)
    cres = draw_callouts(spec, P, parts, info, grid, cnv, texts)
    for v, nm in (('front', 'FRONT'), ('side', 'SIDE'), ('back', 'BACK')):
        texts.append((nm, VIEW_CX[v] - 28, GROUND + 14, LINE, 22, True))
    for c in checks['rom']:
        if 'excess_mm' in c:
            side = c['joint'].split('.')[1] if '.' in c['joint'] else ''
            pv = lm.get(c['at'] + '.' + side, lm.get(c['at']))
            for v in ('front', 'side'):
                u, z = uv_of(v, pv)
                cv2.circle(cnv.img, cnv.P(v, u, z), int(46 * cnv.S * SS), (30, 30, 200), 5, cv2.LINE_AA)
    img = cv2.resize(cnv.img, (CW, CH), interpolation=cv2.INTER_AREA)
    im = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(im)
    for t in texts:
        d.text((t[1], t[2]), t[0], fill=t[3], font=font(t[4], len(t) > 5))
    d.text((38, 18), '%s - DESIGN BLUEPRINT (orthographic FRONT / SIDE / BACK, one scale: 1 px = %.2f mm, height %d mm)' % (spec.get('name', 'design'), 1 / cnv.S, P['height']), fill=(30, 24, 20), font=font(30, True))
    d.text((38, 62), 'Generated from the spec by design_sketch.py (analytic proxy, no tracing). Dimensions in mm. Red = failed logic check.', fill=(60, 50, 40), font=font(15))
    px0 = 1992
    d.rectangle([px0 - 6, 92, CW - 28, CH - 30], outline=(30, 24, 20), width=2)
    y = 104
    f12, f13b = font(12), font(15, True)
    d.text((px0 + 4, y), 'PARTS = RIG SEGMENTS (rigid shell -> bone)', fill=(30, 24, 20), font=f13b)
    y += 22
    rows = {}
    for p in parts:
        if p.type in ('body', 'rivets', 'line', 'face_detail', 'hair_lines', 'art'):
            continue
        rows.setdefault(p.bone.replace('.R', '.L/R').replace('.L/R', '.L/R') if p.bone.endswith('.R') else p.bone, []).append(p.id.rsplit('.', 1)[0] if p.side else p.id)
    for b, ids in rows.items():
        if b.endswith('.L'):
            continue
        ids = list(dict.fromkeys(ids))
        for k, ln in enumerate(wrap(', '.join(ids), 50)):
            d.text((px0 + 4, y), ln, fill=(30, 24, 20), font=f12)
            if k == 0:
                d.text((px0 + 420, y), '-> ' + b.replace('.R', '.L/R').replace('.L/R', '.L/R'), fill=BLUE, font=f12)
            y += 15
    y += 6
    d.text((px0 + 4, y), 'JOINTS (type | DOF | ROM deg) -> why it looks like this', fill=(30, 24, 20), font=f13b)
    y += 22
    for j in spec.get('joints', []):
        rom = ', '.join('%s %d..%d' % (a, r[0], r[1]) for a, r in j.get('axes', {}).items())
        d.text((px0 + 4, y), j['name'], fill=(30, 24, 20), font=font(12, True))
        d.text((px0 + 110, y), '%s | %s DOF | %s' % (j.get('type', '?'), j.get('dof', '?'), rom or 'ROM?'), fill=BLUE, font=f12)
        y += 15
        for ln in wrap('-> ' + j.get('why', '(no cause -> effect line)'), 80)[:2]:
            d.text((px0 + 110, y), ln, fill=(70, 60, 50), font=font(11))
            y += 13
    y += 6
    d.text((px0 + 4, y), 'PALETTE (area % of all 3 views)', fill=(30, 24, 20), font=f13b)
    y += 22
    for m, pc in checks['palette']['percent'].items():
        c = mat_color(spec, m)
        d.rectangle([px0 + 4, y, px0 + 24, y + 12], fill=(c[2], c[1], c[0]), outline=(30, 24, 20))
        d.text((px0 + 32, y - 1), '%s  %.1f %%  (%s)' % (m, pc, spec.get('materials', {}).get(m, {}).get('role', '?')), fill=(30, 24, 20), font=f12)
        y += 16
    y += 6
    d.text((px0 + 4, y), 'CHECKS', fill=REDC, font=f13b)
    y += 22
    lines = []
    for c in checks['rom']:
        if 'excess_mm' in c:
            lines.append('!ROM %s %s %+d deg: %s hits %s by %.0f mm (clear up to %g deg)' % (c['joint'], c['axis'], c['limit'], c['moved'], c['static'], c['excess_mm'], c['safe_deg']))
    lines.append('ROM: %d limits clear, %d collisions' % (sum(1 for c in checks['rom'] if c.get('ok')), sum(1 for c in checks['rom'] if 'excess_mm' in c)))
    s = checks['symmetry']
    lines.append(('!' if not s['ok'] else '') + 'L/R: view IoU front %.2f back %.2f, %d part pairs %s' % (s['view_iou']['front'], s['view_iou']['back'], len(s['pairs']), 'ok' if s['ok'] else 'ASYMMETRIC'))
    r = checks['rig']
    lines.append('rig-ready: ok' if r['ok'] else '!rig-ready FAIL: no part %s | pivot %s | no overlap %s' % (r['bones_without_part'], r['pivot_not_in_ball'], r['no_parent_overlap']))
    for v in ('front', 'side', 'back'):
        q = checks['silhouette'][v]
        lines.append(('!' if q['components'] != 1 else '') + 'silhouette %s: %d cm2, fill %.2f, %d component(s)' % (v, q['area_cm2'], q['fill'], q['components']))
    if checks.get('iou'):
        lines.append('IoU vs refs: ' + ', '.join('%s %.2f' % kv for kv in checks['iou'].items()))
    lines.append('!GAPS: %d open (checks.json has options)' % len(checks['gaps']))
    for g in checks['gaps'][:8]:
        lines.append('! - ' + g['what'][:80])
    for ln in lines:
        bad = ln.startswith('!')
        ln = ln.lstrip('!')
        for w in wrap(ln, 88):
            d.text((px0 + 4, y), w, fill=REDC if bad else (60, 50, 40), font=font(11))
            y += 13
    im.save(path)
    return info, cres


def thumb(spec, vox):
    P, grid, parts, segs, lm, vol = build(spec, vox)
    cnv = Canvas()
    draw_views(spec, parts, vol, grid, P, lm, cnv, views=('front', 'side'), detail=False)
    img = cv2.resize(cnv.img, (CW, CH), interpolation=cv2.INTER_AREA)
    s = HF / DEF['height']
    y0, y1 = int(GROUND - P['height'] * s - 20), GROUND + 12
    return img[y0:y1, 150:1420]          # front view incl. both hands + side view (arms never cropped)


def apply_options(spec, sel=None):
    """structural options: spec['options'][group] = {use, choices: {name: {label, set{param: val}, add[parts], remove[ids]}}}.
    sel overrides the 'use' per group. Returns {group: label} of what was applied."""
    sel = sel or {}
    labels = {}
    for g, od in spec.get('options', {}).items():
        name = sel.get(g, od.get('use'))
        if name is None:
            continue
        ch = od['choices'][name]
        rm = set(ch.get('remove', []))
        if rm:
            spec['parts'] = [p for p in spec['parts'] if p['id'] not in rm]
        spec['parts'] += copy.deepcopy(ch.get('add', []))
        for k, v in ch.get('set', {}).items():
            set_param(spec, k, copy.deepcopy(v))
        labels[g] = ch.get('label', name)
    return labels


def set_param(spec, key, val):
    if key.startswith('joints.'):
        _, jn, k = key.split('.', 2)
        for j in spec.get('joints', []):
            if j['name'] == jn:
                j[k] = val
                return
        raise KeyError('no joint ' + jn)
    if key.startswith('proportions.'):
        spec.setdefault('proportions', {})[key.split('.', 1)[1]] = val
    elif key.startswith('materials.'):
        _, m, k = key.split('.')
        spec['materials'][m][k] = val
    else:
        pid, k = key.rsplit('.', 1)
        for p in spec['parts']:
            if p['id'] == pid:
                p[k] = val
                return
        raise KeyError('vary: no part id ' + pid)


def make_variants(spec, n, vox, out):
    vary = spec.get('vary', [])
    if not vary:
        raise SystemExit('spec has no "vary" block')
    tiles, labels = [], []
    for i in range(n):
        sp = copy.deepcopy(spec)
        lab = []
        sel = {}
        for k, v in enumerate(vary):
            if 'option' in v:                  # structural choice: cycle the option's choices (offset per group -> mixed combos)
                names = v.get('choices') or list(spec['options'][v['option']]['choices'])
                sel[v['option']] = names[(i + k) % len(names)] if k % 2 == 0 else names[(i // 2 + k) % len(names)]
        labs = apply_options(sp, sel)
        for k, v in enumerate(vary):
            if 'option' in v:
                lab.append('%s: %s' % (v.get('title', v['option'].replace('_', ' ')), labs[v['option']]))
                continue
            if 'choices' in v:
                val = v['choices'][(i + k * 2) % len(v['choices'])]
            else:
                a, b = v['range']
                f = i / max(n - 1, 1)
                val = round(a + (b - a) * (f if k % 2 == 0 else 1 - f), 1)
            set_param(sp, v['param'], val)
            lab.append('%s=%s' % (v['param'].split('.', 1)[-1], val))
        tiles.append(thumb(sp, vox))
        labels.append('v%d  %s' % (i + 1, ' | '.join(lab)))
    cols = 3 if n > 4 else 2
    rows = int(math.ceil(n / cols))
    th, tw = tiles[0].shape[:2]
    sc = 0.5
    tw2, th2 = int(tw * sc), int(th * sc)
    lab_h = 92
    sheet = Image.new('RGB', (cols * (tw2 + 10) + 10, 70 + rows * (th2 + lab_h)), (250, 247, 240))
    d = ImageDraw.Draw(sheet)
    d.text((14, 14), '%s - %d VARIANTS (front + side, same scale): choose a direction' % (spec.get('name', 'design'), n), fill=(30, 24, 20), font=font(26, True))
    for i, t in enumerate(tiles):
        im = Image.fromarray(cv2.cvtColor(cv2.resize(t, (tw2, th2), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))
        x, y = 10 + (i % cols) * (tw2 + 10), 66 + (i // cols) * (th2 + lab_h)
        sheet.paste(im, (x, y))
        d.rectangle([x, y, x + tw2, y + th2], outline=(120, 110, 100))
        for k, w in enumerate(labels[i].split(' | ')[:5]):
            d.text((x + 4, y + th2 + 4 + 17 * k), w, fill=(30, 24, 20), font=font(15 if k == 0 else 14, k == 0))
    path = os.path.join(out, 'variants.png')
    sheet.save(path)
    json.dump(labels, open(os.path.join(out, 'variants.json'), 'w'), indent=1)
    return path


# ------------------------------------------------------------------ knee study: compare knee designs (options) side by side
def _leg_xf(pv, dbl, phi):
    """returns f(xyz) for the shin chain at total flex phi (deg, + = shin folds back)."""
    if dbl:
        p1, p2 = pv + np.array(dbl.get('upper', [0, 0, 22]), float), pv + np.array(dbl.get('lower', [0, 0, -22]), float)
        Rh = rot_matrix('x', -phi / 2.0)
        return (lambda q: ((q - p2) @ Rh.T + p2 - p1) @ Rh.T + p1), (lambda q: (q - p1) @ Rh.T + p1)
    R = rot_matrix('x', -phi)
    return (lambda q: (q - pv) @ R.T + pv), (lambda q: (q - pv) @ R.T + pv)


def knee_study(spec, out, vox, side='L', tol=3.0):
    ks = spec.get('knee_study', {})
    group = ks.get('option', 'knee')
    names = ks.get('choices') or list(spec['options'][group]['choices'])
    res = []
    for nm in names:
        sp = copy.deepcopy(spec)
        lab = apply_options(sp, {group: nm})[group]
        P, grid, parts, segs, lm, vol = build(sp, vox)
        skel = SKEL_ALL(sp)
        j = next(q for q in sp['joints'] if q['name'] == ks.get('joint', 'knee'))
        desc = descendants(skel, j['bone'] + '.' + side)
        pv = np.array(lm[j['at'] + '.' + side], float)
        dbl = j.get('double')
        legb = ('thigh', 'shin', 'foot')
        leg = [p for p in parts if p.mask is not None and p.side == side and p.bone.split('.')[0] in legb]
        shells = [p for p in parts if p.collide and p.mask is not None]
        static = [p for p in shells if p.bone not in desc]
        own = np.zeros(grid.n, np.int16)
        for p in static:
            sl = tuple(slice(p.i0[k], p.i0[k] + p.mask.shape[k]) for k in range(3))
            own[sl][p.mask] = p.idx
        solid = own > 0
        by = {p.idx: p for p in static}
        rb = max([b.d / 2.0 for b in parts if b.type == 'ball' and b.pivot is not None and np.linalg.norm(b.pivot - pv) < 1.0] + [0.0])
        mpts = []
        for p in shells:
            if p.bone in desc:
                xyz = grid.mm(np.argwhere(p.mask) + p.i0)
                mpts.append((p, xyz[np.linalg.norm(xyz - pv, axis=1) > rb]))

        def hits(phi):
            f, _ = _leg_xf(pv, dbl, phi)
            out_ = {}
            for p, xyz in mpts:
                k = np.floor((f(xyz) - grid.o) / grid.v).astype(int)
                kk = k[np.all((k >= 0) & (k < np.array(grid.n)), axis=1)]
                ins = solid[kk[:, 0], kk[:, 1], kk[:, 2]]
                if not ins.any():
                    continue
                kh = kk[ins]
                sid = own[kh[:, 0], kh[:, 1], kh[:, 2]]
                dep = depth_est(solid, kh)
                for s_id in np.unique(sid):
                    out_[(p.id, by[int(s_id)].id)] = float(dep[sid == s_id].max())
            return out_
        rest = hits(0.0)
        maxc, worst = 0, None
        for phi in range(5, 166, 5):
            h = hits(float(phi))
            ex = max([d - rest.get(kk, 0.0) for kk, d in h.items()] + [0.0])
            if ex >= tol:
                worst = dict(angle=phi, excess_mm=round(ex, 1), pair=max(h, key=lambda kk: h[kk] - rest.get(kk, 0.0)))
                break
            maxc = phi
        # rear opening at rest: z-rows near the knee where no leg shell covers the back (y behind the axis)
        zr = np.arange(pv[2] - 200, pv[2] + 200, grid.v)
        cov = np.zeros(len(zr), bool)
        for p in shells:
            if p.side != side or p.bone.split('.')[0] not in legb:
                continue
            xyz = grid.mm(np.argwhere(p.mask) + p.i0)
            b = xyz[xyz[:, 1] < pv[1] - 12]
            ii = np.floor((b[:, 2] - zr[0]) / grid.v).astype(int)
            cov[ii[(ii >= 0) & (ii < len(zr))]] = True
        runs, cur = [], 0
        for c in cov:
            cur = 0 if c else cur + 1
            runs.append(cur)
        opening = int(max(runs + [0]) * grid.v)
        res.append(dict(name=nm, label=lab, max_clean_flex=maxc, first_hit=worst, rear_opening_mm=opening,
                        double=bool(dbl), insets=[_knee_inset(sp, parts, grid, lm, pv, dbl, desc, leg, side, a) for a in (0, 90, maxc)],
                        angles=(0, 90, maxc)))
    path = os.path.join(out, 'knee_options.png')
    _knee_sheet(spec, res, path)
    for r in res:
        r.pop('insets')
    json.dump(res, open(os.path.join(out, 'knee_options.json'), 'w'), indent=1, default=_js)
    return path, res


KMM = 1.6        # inset scale mm/px


def _knee_inset(spec, parts, grid, lm, pv, dbl, desc, leg, side, phi):
    u0, z1 = -pv[1] - 200, pv[2] + 320
    W, H = int(620 / KMM), int(760 / KMM)
    img = np.full((H * 2, W * 2, 3), (240, 247, 250), np.uint8)
    f, flink = _leg_xf(pv, dbl, float(phi))
    order = sorted(leg, key=lambda p: (p.type != 'body', p.bone in desc))
    for p in order:
        if p.type == 'ball':
            continue
        xyz = grid.mm(np.argwhere(p.mask) + p.i0)
        if p.bone in desc:
            xyz = f(xyz)
        c = ((-xyz[:, 1] - u0) / KMM * 2).astype(int)
        r = ((z1 - xyz[:, 2]) / KMM * 2).astype(int)
        ok = (c >= 0) & (c < W * 2) & (r >= 0) & (r < H * 2)
        if not ok.any():
            continue
        m = np.zeros((H * 2, W * 2), np.float32)
        m[r[ok], c[ok]] = 1
        rad = int(grid.v / KMM * 2 / 2) + 2
        m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rad + 1, 2 * rad + 1)))
        m = (cv2.GaussianBlur(m, (0, 0), rad * 0.9) > 0.5).astype(np.uint8)
        img[m > 0] = tuple(int(v) for v in mat_color(spec, p.mat))
        cs, _ = cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
        cv2.drawContours(img, cs, -1, LINE[::-1], 3, cv2.LINE_AA)
    for b in parts:
        if b.type != 'ball' or b.pivot is None or b.side != side or b.bone.split('.')[0] not in ('thigh', 'shin', 'foot'):
            continue
        q = np.array(b.pivot, float)[None]
        q = flink(q) if b.spec.get('link') else (f(q) if b.bone in desc else q)
        cc = (int((-q[0, 1] - u0) / KMM * 2), int((z1 - q[0, 2]) / KMM * 2))
        rr = int(b.d / 2.0 / KMM * 2)
        if b.spec.get('visible', True):
            cv2.circle(img, cc, rr, tuple(int(v) for v in mat_color(spec, b.mat)), -1, cv2.LINE_AA)
            cv2.circle(img, cc, rr, LINE[::-1], 3, cv2.LINE_AA)
            cv2.circle(img, (cc[0] - rr // 3, cc[1] - rr // 3), max(2, rr // 4), (150, 205, 235), -1, cv2.LINE_AA)
        else:                                  # hidden ball/link: dashed outline
            for a in range(0, 360, 30):
                cv2.ellipse(img, cc, (rr, rr), 0, a, a + 16, (160, 60, 30), 3, cv2.LINE_AA)
    return cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)


def _knee_sheet(spec, res, path):
    th, tw = res[0]['insets'][0].shape[:2]
    tx = 3 * (tw + 8) + 24
    Wt, Ht = tx + 430, 96 + len(res) * (th + 30)
    sheet = Image.new('RGB', (Wt, Ht), (250, 247, 240))
    d = ImageDraw.Draw(sheet)
    d.text((14, 12), 'KNEE OPTIONS - side view, same scale (%.1f mm/px): rest | 90 deg | max clean flex' % KMM, fill=(30, 24, 20), font=font(24, True))
    d.text((14, 46), 'max clean flex = last 5-deg step where no shell digs >= 3 mm deeper than at rest; rear opening = uncovered height behind the knee at rest', fill=(70, 60, 50), font=font(14))
    for i, r in enumerate(res):
        y = 80 + i * (th + 30)
        for k, (im, a) in enumerate(zip(r['insets'], r['angles'])):
            x = 14 + k * (tw + 8)
            sheet.paste(Image.fromarray(cv2.cvtColor(im, cv2.COLOR_BGR2RGB)), (x, y))
            d.rectangle([x, y, x + tw, y + th], outline=(120, 110, 100))
            d.text((x + 6, y + 4), ('%d deg' % a) + ('  (max clean)' if k == 2 else ''), fill=(30, 24, 20), font=font(15, True))
        yy0 = y + 6
        for w in wrap('%s) %s' % (r['name'], r['label']), 38):
            d.text((tx, yy0), w, fill=(30, 24, 20), font=font(17, True)); yy0 += 22
        lines = ['max clean flex: %d deg' % r['max_clean_flex'],
                 'rear opening at rest: %d mm' % r['rear_opening_mm'],
                 ('first hit at %d deg: %s vs %s (+%.0f mm)' % (r['first_hit']['angle'], r['first_hit']['pair'][0], r['first_hit']['pair'][1], r['first_hit']['excess_mm'])) if r['first_hit'] else 'no hit up to 165 deg',
                 'mechanism: ' + ('double hinge (link turns half)' if r['double'] else 'single hinge')]
        yy = yy0 + 8
        for k, ln in enumerate(lines):
            for w in wrap(ln, 46):
                d.text((tx, yy), w, fill=(30, 24, 20) if k < 2 else (80, 70, 60), font=font(16 if k < 2 else 13, k < 2))
                yy += 22 if k < 2 else 18
    sheet.save(path)


# ------------------------------------------------------------------ main
def delegate(argv):
    py = os.environ.get('DESIGN_SKETCH_PYTHON') or shutil.which('python') or shutil.which('python3')
    if not py:
        print('design_sketch: no host python with numpy/opencv/PIL found (set DESIGN_SKETCH_PYTHON)')
        return 2
    return subprocess.call([py, os.path.abspath(__file__)] + argv)


def _js(o):
    return o.tolist() if hasattr(o, 'tolist') else str(o)


def run(spec_path, out, variants=0, check_only=False, vox=4.0, strict=False, knee=False):
    t0 = time.time()
    raw = json.load(open(spec_path, encoding='utf-8'))
    raw['_dir'] = os.path.dirname(os.path.abspath(spec_path))  # relative ref masks resolve next to the spec
    spec = copy.deepcopy(raw)
    opts = apply_options(spec)              # the 'use' choice of every option group = the main design
    if os.name != 'nt' and len(out) > 2 and out[1] == ':' and out[2] in '/\\':
        # a POSIX python (WSL, MSYS) reads "D:/x" as RELATIVE and would create a folder literally named "D:" in the cwd
        raise SystemExit('--out %r is a Windows drive path but this python is POSIX: use a Windows python or a POSIX path' % out)
    out = os.path.abspath(out)
    os.makedirs(out, exist_ok=True)
    P, grid, parts, segs, lm, vol = build(spec, vox)
    t_build = time.time() - t0
    info = {v: view_ids(vol, v, grid) for v in ('front', 'side', 'back')}
    checks = dict(rom=rom_sweep(spec, parts, grid, lm), symmetry=check_symmetry(parts, info),
                  palette=check_palette(spec, parts, info), silhouette=check_silhouette(info, grid),
                  rig=check_rig(spec, parts, lm, grid), gaps=find_gaps(spec, parts, lm),
                  iou=iou_check(spec, info, grid, out, vox) if spec.get('refs') else {})
    coll = [c for c in checks['rom'] if 'excess_mm' in c]
    checks['ok'] = not coll and checks['symmetry']['ok'] and checks['rig']['ok'] and checks['silhouette']['ok']
    sheet = None
    if not check_only:
        sheet = os.path.join(out, 'blueprint.png')
        _, checks['callouts_mm'] = render_sheet(spec, P, grid, parts, lm, vol, checks, sheet)
    result = dict(name=spec.get('name'), ok=checks['ok'], sheet=sheet, time_s=round(time.time() - t0, 1), build_s=round(t_build, 1),
                  rom_collisions=coll, gaps=[g['id'] for g in checks['gaps']], iou=checks['iou'],
                  symmetry_ok=checks['symmetry']['ok'], rig_ok=checks['rig']['ok'], palette=checks['palette']['percent'])
    if spec.get('_refs_missing'):
        result['refs_missing'] = spec['_refs_missing']
    json.dump(checks, open(os.path.join(out, 'checks.json'), 'w'), indent=1, default=_js)
    if opts:
        result['options'] = opts
    if variants:
        t1 = time.time()
        result['variants_sheet'] = make_variants(raw, variants, vox, out)
        result['variants_time_s'] = round(time.time() - t1, 1)
    if raw.get('knee_study') and (knee or not check_only):
        t1 = time.time()
        result['knee_sheet'], ks = knee_study(raw, out, vox)
        result['knee_table'] = [dict(option=r['name'], flex_deg=r['max_clean_flex'], rear_open_mm=r['rear_opening_mm']) for r in ks]
        result['knee_time_s'] = round(time.time() - t1, 1)
    print(json.dumps(result, default=_js))
    return 1 if strict and not checks['ok'] else 0


def main(argv=None):
    if argv is None:
        argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--spec', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--variants', type=int, default=0)
    ap.add_argument('--check-only', action='store_true')
    ap.add_argument('--vox', type=float, default=4.0)
    ap.add_argument('--strict', action='store_true')
    ap.add_argument('--knee-study', action='store_true', help='run the spec knee_study even with --check-only')
    a = ap.parse_args(argv)
    if cv2 is None:
        return delegate(argv)
    try:
        return run(a.spec, a.out, a.variants, a.check_only, a.vox, a.strict, a.knee_study)
    except SystemExit:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(json.dumps(dict(ok=False, error=str(e))))
        return 2


if __name__ == '__main__':
    sys.exit(main())
