"""Draft lines: the team lays them first, the human only corrects them.

`outline.py draft` writes DATA/draft/<object id>.json and never touches DATA/saved. The page shows a draft line
wherever the human has none of their own; `read` compares what was saved with the draft. All lengths are mm.

A saved line made from a draft line carries `draft` (its key) and `base` ([[[x, y, kind], ...], depth]) as it was
first shown. The saved file lists the removed draft lines in `dropped` ("zone/view/key").
"""
import json
import math
import re
import statistics
import sys
import time
from pathlib import Path

STRAIGHT = ('width', 'section')
COLOURS = ('#e0ff4f', '#ff6b6b', '#6bffea', '#b794ff', '#ffd6a5', '#ffffff', '#ff7ad9', '#7aa2ff')


def fail(text):
    sys.exit('error: ' + text)


def draft_path(data, object_id):
    return Path(data) / 'draft' / (object_id + '.json')


def load(data, object_id):
    path = draft_path(data, object_id)
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None


def sample(points):
    """The curve through the points, as in page/curve.js. points: [(x, y, kind)] -> [(x, y)]."""
    def mirror(a, b):
        return 2 * a[0] - b[0], 2 * a[1] - b[1]

    def handle(before, p1, after):
        a, b = math.sqrt(math.dist(before[:2], p1[:2])), math.sqrt(math.dist(p1[:2], after[:2]))
        if not a or not b:
            return p1[:2]
        k, m = 3 * a * (a + b), 2 * a * a + 3 * a * b + b * b
        return tuple((a * a * after[i] - b * b * before[i] + m * p1[i]) / k for i in (0, 1))

    out = []
    for i in range(len(points) - 1):
        p1, p2 = points[i], points[i + 1]
        p0 = points[i - 1] if i and p1[2] != 'corner' else mirror(p1, p2)
        p3 = points[i + 2] if i + 2 < len(points) and p2[2] != 'corner' else mirror(p2, p1)
        b1, b2 = handle(p0, p1, p2), handle(p3, p2, p1)
        n = min(24, max(4, math.ceil(math.dist(p1[:2], p2[:2]) / 12)))
        for s in range(n):
            u = s / n
            v = 1 - u
            out.append(tuple(v ** 3 * p1[j] + 3 * v * v * u * b1[j] + 3 * v * u * u * b2[j] + u ** 3 * p2[j]
                             for j in (0, 1)))
    if points:
        out.append(tuple(points[-1][:2]))
    return out


def signature(line):
    return [[[p['x'], p['y'], p.get('kind') or 'smooth'] for p in line['points']], line.get('depth')]


def distance(p, poly):
    best = math.inf
    for a, b in zip(poly, poly[1:] or poly):
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1)))
        best = min(best, math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy))
    return best


def shift(line, tool, ppm):
    """(largest, median) mm between the line and the draft it was made from, or None if unchanged."""
    if signature(line) == line.get('base'):
        return None
    old = [(x, y, kind) for x, y, kind in line['base'][0]]
    new = [(x, y, kind) for x, y, kind in signature(line)[0]]
    if tool not in STRAIGHT:
        old, new = sample(old), sample(new)
    # Both directions, so a shortened or lengthened line counts too.
    far = [distance(p, old) for p in new] + [distance(p, new) for p in old]
    return round(max(far) * 1000 / ppm), round(statistics.median(far) * 1000 / ppm)


def side_of(view, points):
    s = view['sign'] * (sum(p['x'] for p in points) / len(points) - view['axisX'])
    if view['axis'] == 'x':
        return 'his_left' if s >= 0 else 'his_right'
    return 'back' if s >= 0 else 'front'


def number(value, where):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        fail(f'{where}: not a number: {value!r}')
    return value


def point(given, view, where):
    """{'x','y'} picture px, [x, y], or {'mm','h'} -> a full point."""
    if isinstance(given, list) and len(given) == 2:
        given = dict(x=given[0], y=given[1])
    if not isinstance(given, dict):
        fail(f'{where}: a point is [x,y], {{"x","y"}} or {{"mm","h"}}')
    ppm = view['pxPerMetre']
    if 'x' in given:
        x, y = number(given['x'], where), number(given.get('y'), where)
    else:
        x = view['axisX'] + number(given.get('mm'), where) * ppm / 1000
        y = view['groundY'] - number(given.get('h'), where) * ppm / 1000
    x, y = round(x, 1), round(y, 1)
    if not (0 <= x <= view['width'] and 0 <= y <= view['height']):
        fail(f'{where}: ({x}, {y}) is outside the picture {view["width"]}x{view["height"]}')
    kind = given.get('kind', 'smooth')
    if kind not in ('smooth', 'corner'):
        fail(f'{where}: kind is smooth or corner')
    return dict(x=x, y=y, mm=round((x - view['axisX']) / ppm * 1000),
                h=round((view['groundY'] - y) / ppm * 1000), kind=kind)


def build(obj, given):
    """The validated draft of one object, without rev and time."""
    if not isinstance(given, dict) or not isinstance(given.get('zones'), dict):
        fail('the lines file is {"zones": {zone: {view: [line, ...]}}, "own": [{"id", "name"}]}')
    views = {v['id']: v for v in obj['views']}
    zones = {z['id']: z for z in obj['zones']}
    own = []
    for i, o in enumerate(given.get('own') or []):
        oid, name = str(o.get('id', '')), str(o.get('name', '')).strip()
        if not re.fullmatch(r'ours-[a-z0-9_]{1,40}', oid) or not name or oid in zones:
            fail(f'own line "{oid}": needs a unique id "ours-..." (a-z, 0-9, _) and a name')
        own.append(dict(id=oid, name=name[:60], colour=o.get('colour') or COLOURS[i % len(COLOURS)]))
        zones[oid] = dict(id=oid, tool='line', views=list(views))
    out = {}
    for zid, per_view in given['zones'].items():
        zone = zones.get(zid)
        if not zone:
            fail(f'no zone "{zid}" in {obj["id"]} (zones: {", ".join(zones)})')
        tool = zone.get('tool', 'line')
        for vid, lines in per_view.items():
            if vid not in zone['views']:
                fail(f'zone {zid}: not traced in view "{vid}" (views: {", ".join(zone["views"])})')
            # A new stroke of the human replaces the whole line there; only section zones hold several.
            if len(lines) > (99 if tool == 'section' else 2 if zone.get('pair') else 1):
                fail(f'zone {zid}/{vid}: one line per view (a pair zone: one per side); join the pieces into one')
            keys = set()
            for i, line in enumerate(lines):
                where = f'{zid}/{vid} line {i + 1}'
                points = [point(p, views[vid], where) for p in line.get('points') or []]
                if len(points) < 2 or (tool in STRAIGHT and len(points) != 2):
                    fail(f'{where}: ' + ('exactly 2 points' if tool in STRAIGHT else 'at least 2 points'))
                new = dict(points=points)
                if zone.get('pair'):
                    new['side'] = side_of(views[vid], points)
                    if line.get('side') not in (None, new['side']):
                        fail(f'{where}: these points are on the {new["side"]} side, not {line["side"]}')
                if tool in STRAIGHT:
                    ppm = views[vid]['pxPerMetre']
                    new['length'] = round(math.dist(*((p['x'], p['y']) for p in points)) / ppm * 1000)
                    if tool == 'section':
                        new['depth'] = round(number(line.get('depth', min(500, max(20, new['length']))), where))
                else:
                    curve = sample([(p['x'], p['y'], p['kind']) for p in points])
                    ppm, ax, ground = (views[vid][k] for k in ('pxPerMetre', 'axisX', 'groundY'))
                    new['curve'] = [[round((x - ax) / ppm * 1000), round((ground - y) / ppm * 1000)] for x, y in curve]
                key = str(line.get('id') or new.get('side') or i + 1)
                if not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', key) or key in keys:
                    fail(f'{where}: line id "{key}" is not usable or used twice (a pair zone has one line per side)')
                keys.add(key)
                new['id'] = key
                out.setdefault(zid, {}).setdefault(vid, []).append(new)
    if not out:
        fail('no lines')
    return dict(object=obj['id'], own=own, zones=out)


def make(data, object_id, source):
    """(path, document to write or None when unchanged, summary)."""
    index = Path(data) / 'objects.json'
    if not index.is_file():
        fail(f'no objects.json in {data}')
    objects = {o['id']: o for o in json.loads(index.read_text(encoding='utf-8'))['objects']}
    if object_id not in objects:
        fail(f'no object "{object_id}" (objects: {", ".join(objects)})')
    text = sys.stdin.buffer.read().decode('utf-8-sig') if source == '-' else Path(source).read_text(encoding='utf-8-sig')
    try:
        given = json.loads(text)
    except ValueError as e:
        fail(f'--lines is not JSON: {e}')
    new = build(objects[object_id], given)
    old = load(data, object_id) or {}
    count = sum(len(lines) for per_view in new['zones'].values() for lines in per_view.values())
    if all(old.get(k) == new[k] for k in ('own', 'zones')):
        return draft_path(data, object_id), None, f'Draft of {object_id} unchanged (rev {old["rev"]}, {count} lines)'
    new['rev'] = old.get('rev', 0) + 1
    new['updated'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
    return draft_path(data, object_id), new, f'Draft of {object_id}: rev {new["rev"]}, {count} lines'


def merge(obj, doc, draft):
    """What the page shows: (zones, deleted draft lines as "zone/view/key", ready is out of date)."""
    zones = json.loads(json.dumps(doc.get('zones') or {}))
    if not draft:
        return zones, sorted(doc.get('dropped') or []), False
    stale = doc.get('draftRev') != draft['rev']
    dropped = set(doc.get('dropped') or [])
    pair = {z['id']: z.get('pair') for z in obj['zones']}
    present = set()
    for zid, per_view in zones.items():
        for vid, lines in per_view.items():
            if stale:           # accepted but unchanged lines follow the new draft
                lines[:] = [l for l in lines if not (l.get('draft') and signature(l) == l.get('base'))]
            present.update(f'{zid}/{vid}/{l["draft"]}' for l in lines if l.get('draft'))
    for zid, per_view in draft['zones'].items():
        for vid, lines in per_view.items():
            for line in lines:
                full = f'{zid}/{vid}/{line["id"]}'
                have = zones.get(zid, {}).get(vid, [])
                taken = any(not l.get('draft') and (not pair.get(zid) or l.get('side') == line.get('side'))
                            for l in have)
                if full in present or full in dropped or taken:
                    continue
                copy = {k: v for k, v in line.items() if k != 'id'}
                zones.setdefault(zid, {}).setdefault(vid, []).append(
                    dict(copy, draft=line['id'], base=signature(line)))
    return zones, sorted(dropped - present), bool(doc.get('ready')) and stale
