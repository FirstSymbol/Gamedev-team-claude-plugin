#!/usr/bin/env python3
"""Test for design_sketch.py (exit 0 = pass). Needs host python with numpy+cv2+PIL+scipy.
The IoU check needs the turnaround masks in $STUDIO_DESIGN_REFS (cls_front/cls_side_l/cls_back.npy); absent -> that check is skipped.
Scratch: $DESIGN_SKETCH_TEST_OUT, else $STUDIO_SCRATCH/design_sketch_test, else the OS temp dir.

Checks: (1) example spec -> sheet < 30 s, IoU >= 0.85 on front/side/back vs the turnaround masks (when present);
(2) planted collision at the knee (bump on the thigh behind the knee) is found, the clean knee spec passes;
(3) a deliberately thin spec yields GAPS with >= 2 options each; (4) 6-variant sheet < 120 s and the PNG exists.
Run:  python tests/blender/test_design_sketch.py
"""
import copy
import json
import os
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SCRIPT = os.path.join(ROOT, 'plugins', 'studio', 'skills', 'blender-mcp', 'scripts', 'design_sketch.py')
EXAMPLE = os.path.join(os.path.dirname(SCRIPT), 'examples', 'design_porcelain_android.json')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testpaths as tp  # noqa: E402
OUT = os.environ.get('DESIGN_SKETCH_TEST_OUT') or tp.scratch('design_sketch_test')
FAILS = []


def run(spec, name, extra=()):
    os.makedirs(OUT, exist_ok=True)
    sp = os.path.join(OUT, name + '.json')
    with open(sp, 'w') as f:
        json.dump(spec, f)
    t = time.time()
    p = subprocess.run([sys.executable, SCRIPT, '--spec', sp, '--out', os.path.join(OUT, name), *extra],
                       capture_output=True, text=True)
    dt = time.time() - t
    if p.returncode != 0:
        FAILS.append('%s: exit %d %s' % (name, p.returncode, p.stderr[-400:]))
        return {}, dt
    return json.loads(p.stdout.strip().splitlines()[-1]), dt


def check(cond, msg):
    print(('PASS ' if cond else 'FAIL ') + msg)
    if not cond:
        FAILS.append(msg)


base = json.load(open(EXAMPLE))

# 1. porcelain android: time + IoU
r, dt = run(base, 'porcelain')
check(dt < 30, 'one blueprint sheet %.1f s < 30 s' % dt)
if r.get('refs_missing'):
    print('SKIP IoU vs turnaround masks (set STUDIO_DESIGN_REFS): missing %d mask(s)' % len(r['refs_missing']))
else:
    for v in ('front', 'side', 'back'):
        check(r.get('iou', {}).get(v, 0) >= 0.85, 'IoU %s %.3f >= 0.85' % (v, r.get('iou', {}).get(v, 0)))
check(os.path.exists(os.path.join(OUT, 'porcelain', 'blueprint.png')), 'blueprint.png written')

# 2. planted collision at the knee: minimal knee-only spec, short shin so the clean spec is clear
knee = copy.deepcopy(base)
keep = {'thigh_plate', 'knee_ball', 'hip_ball', 'shin', 'ankle_ball', 'foot'}
knee['parts'] = [copy.deepcopy(p) for p in base['parts'] if p['id'] in keep]
for p in knee['parts']:
    if p['id'] == 'shin':
        p['region']['t'] = [0.25, 0.6]
    if p['id'] == 'thigh_plate':
        p['region']['t'] = [0.1, 0.7]
knee['joints'] = [dict(j, axes={'x': [-90, 0]}) for j in base['joints'] if j['name'] == 'knee']   # 90 deg: clean with the stubby shells
knee['refs'] = {}
for k in ('options', 'vary', 'knee_study'):   # the minimal spec drops parts that options/knee_study refer to
    knee.pop(k, None)
# the full spec's knee study: option a (XL ball + 210 mm cut-back) must out-fold option b (80 mm)
kt = {row['option']: row for row in r.get('knee_table', [])}
check(kt.get('a', {}).get('flex_deg', 0) >= 110 and kt.get('a', {}).get('flex_deg', 0) > kt.get('b', {}).get('flex_deg', 999),
      'knee study: a flex %s > b flex %s' % (kt.get('a', {}).get('flex_deg'), kt.get('b', {}).get('flex_deg')))
check(os.path.exists(os.path.join(OUT, 'porcelain', 'knee_options.png')), 'knee_options.png written')
good, _ = run(knee, 'knee_good')
knee_hits = [c for c in good.get('rom_collisions', []) if c['joint'].startswith('knee')]
check(not knee_hits, 'clean knee spec: no knee collision (got %s)' % [(c['moved'], c['static'], c['excess_mm']) for c in knee_hits])
bad = copy.deepcopy(knee)
bad['parts'].append({'id': 'knee_bump', 'type': 'shell', 'sides': 'LR', 'bone': 'thigh', 'mat': 'oxblood', 'prim': 'ellipsoid',
                     'c': [78, -170, 570], 'r': [30, 30, 40]})
planted, _ = run(bad, 'knee_planted')
hits = [c for c in planted.get('rom_collisions', []) if c['joint'].startswith('knee') and c['static'].startswith('knee_bump')]
check(bool(hits), 'planted knee_bump found at knee: %s' % [(c['angle'], c['excess_mm']) for c in hits])

# 3. thin spec -> gaps with options
thin = {'name': 'thin', 'height': 1700, 'parts': [{'id': 'torso', 'type': 'shell', 'bone': 'chest', 'mat': 'steel', 'region': {'seg': 'torso'}}]}
t, _ = run(thin, 'thin')
gaps = json.load(open(os.path.join(OUT, 'thin', 'checks.json'))).get('gaps', [])
check(len(gaps) > 0, 'thin spec: %d gaps' % len(gaps))
check(all(len(g.get('options', [])) >= 2 for g in gaps) and gaps, 'every gap has >= 2 options')

# 4. variants
v, dt = run(base, 'variants', ('--variants', '6'))
check(os.path.exists(os.path.join(OUT, 'variants', 'variants.png')), 'variants.png written')
check(dt < 120, '6-variant run %.1f s < 120 s' % dt)

if FAILS:
    print('\nFAILED:\n  ' + '\n  '.join(FAILS))
    sys.exit(1)
print('\nALL PASS')
