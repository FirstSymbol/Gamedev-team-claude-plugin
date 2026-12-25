"""`outline.py add` and `outline.py read`: put a new object into a data folder, print what the human traced.

Neither writes into DATA/saved. Standard library only. All lengths are mm.
"""
import json
import math
import re
import struct
import sys
from pathlib import Path

import outline_draft
import outline_sketch

VIEWS = {'front': ('Front', 'x', 1), 'left': ('Left', 'y', 1), 'back': ('Back', 'x', -1), 'right': ('Right', 'y', -1)}
FRONT, SIDE = ('front', 'back'), ('left', 'right')
COLOURS = ('#ff9f1c', '#4cc9f0', '#80ed99', '#ff5d8f', '#f9e64f', '#c77dff', '#00f5d4', '#a0c4ff')
# id, name, tool, views, drives, pair
DEFAULT_ZONES = (('edge', 'Side edges', 'line', FRONT, 'extent', True),
                 ('front_edge', 'Front edge (side view)', 'line', SIDE, 'front', False),
                 ('back_edge', 'Back edge (side view)', 'line', SIDE, 'back', False),
                 ('width', 'Width', 'width', FRONT, 'extent', False))
ZONE_KEYS = {'name', 'tool', 'views', 'pair', 'drives', 'part', 'colour', 'hint', 'compare'}


def fail(text):
    sys.exit('error: ' + text)


def picture_size(path):
    """(width, height, extension) of a PNG or JPEG."""
    data = Path(path).read_bytes()
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return (*struct.unpack('>II', data[16:24]), '.png')
    if data[:2] == b'\xff\xd8':
        i = 2
        while i + 9 < len(data) and data[i] == 0xff:
            marker = data[i + 1]
            if marker == 0xff:
                i += 1
                continue
            if 0xc0 <= marker <= 0xcf and marker not in (0xc4, 0xc8, 0xcc):
                height, width = struct.unpack('>HH', data[i + 5:i + 9])
                return width, height, '.jpg'
            i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
    fail(f'{path}: not a PNG or JPEG picture')


def per_view(items, what, count):
    """['front=1,2'] -> {'front': [1.0, 2.0]}"""
    out = {}
    for item in items or []:
        view, sep, rest = item.partition('=')
        try:
            numbers = [float(n) for n in rest.split(',')]
        except ValueError:
            numbers = []
        if not sep or view not in VIEWS or len(numbers) != count or not all(map(math.isfinite, numbers)):
            fail(f'{what} needs VIEW={",".join("N" * count)}, got "{item}"')
        out[view] = numbers
    return out


def parse_zone(text, index, views):
    """'id;name=Lid;tool=line;views=front+back;pair=1;drives=extent'"""
    zid, *pairs = text.split(';')
    if not re.fullmatch(r'[a-z0-9_]{1,40}', zid) or zid.startswith('own'):
        fail(f'zone id "{zid}": use a-z, 0-9 and _, not starting with "own"')
    z = dict(id=zid, name=zid.replace('_', ' ').capitalize(), tool='line', colour=COLOURS[index % len(COLOURS)],
             views=list(views), hint='')
    for pair in filter(None, pairs):
        key, sep, value = pair.partition('=')
        if not sep or key not in ZONE_KEYS:
            fail(f'zone {zid}: unknown setting "{pair}" (known: {", ".join(sorted(ZONE_KEYS))})')
        if key == 'views':
            value = value.split('+')
        elif key in ('pair', 'compare'):
            value = value.lower() in ('1', 'true', 'yes')
        z[key] = value
    if z['tool'] not in ('line', 'area', 'width', 'section'):
        fail(f'zone {zid}: tool is line, area, width or section')
    if z.get('drives') not in (None, 'extent', 'front', 'back'):
        fail(f'zone {zid}: drives is extent, front or back')
    missing = [v for v in z['views'] if v not in views]
    if missing:
        fail(f'zone {zid}: no picture for view {", ".join(missing)}')
    return z


def parse_line(text, index, views):
    """'id;name=Rim as it should be;color=#2ecc71': a line to paint."""
    lid, *pairs = text.split(';')
    if not re.fullmatch(r'[a-z0-9_]{1,40}', lid) or lid.startswith('own'):
        fail(f'line id "{lid}": use a-z, 0-9 and _, not starting with "own"')
    z = dict(id=lid, name=lid.replace('_', ' ').capitalize(), tool='line', colour=COLOURS[index % len(COLOURS)],
             views=list(views), hint='')
    for pair in filter(None, pairs):
        key, sep, value = pair.partition('=')
        if sep and key == 'name' and outline_sketch.good_name(value):
            z['name'] = value
        elif sep and key in ('color', 'colour') and outline_sketch.COLOUR.fullmatch(value):
            z['colour'] = value
        elif sep and key == 'kind' and value in outline_sketch.KINDS:
            z['kind'] = value
        elif sep and key == 'count' and value in outline_sketch.COUNTS:
            z['count'] = value
        else:
            fail(f'line {lid}: "{pair}" (name=up to 60 characters without < >, color=#rrggbb, '
                 'kind=line|measure|area, count=one|many)')
    if z.get('kind') == 'area':
        z['tool'] = 'area'
    elif z.get('kind') == 'measure':
        z['tool'] = 'section' if z.get('count') == 'many' else 'width'
    return z


def box_form(width, depth, height):
    """Start levels of a plain box of this size, standing on the ground and centred on the axis."""
    levels = [dict(h=round(height * t), L=round(-width / 2), R=round(width / 2), F=round(-depth / 2),
                   B=round(depth / 2), d=[1.41] * 4) for t in (.05, .25, .5, .75, .95)]
    return dict(box=True, levels=levels, tubes=[])


def add(a):
    data = Path(a.data)
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', a.id):
        fail('--id: letters, digits, _ and - only')
    index = data / 'objects.json'
    doc = json.loads(index.read_text(encoding='utf-8')) if index.is_file() else dict(objects=[])
    if any(o['id'] == a.id for o in doc['objects']) or (data / 'saved' / (a.id + '.json')).exists():
        fail(f'object "{a.id}" is already there (its traced lines belong to its pictures): pick another id')

    files = {}
    for item in a.view:
        view, sep, path = item.partition('=')
        if not sep or view not in VIEWS or view in files:
            fail(f'--view needs VIEW=FILE, VIEW one of {", ".join(VIEWS)}, each once; got "{item}"')
        if not Path(path).is_file():
            fail(f'no such picture: {path}')
        files[view] = path
    scales = per_view(a.scale, '--scale', 1)
    rulers = per_view(a.ruler, '--ruler', 5)
    origins = per_view(a.origin, '--origin', 2)
    unscaled = set(a.no_scale or [])
    stray = (set(scales) | set(rulers) | set(origins) | unscaled) - set(files)
    if stray:
        fail(f'no --view for {", ".join(sorted(stray))}')

    views, copies = [], []
    for vid, path in files.items():
        if (vid in scales) + (vid in rulers) + (vid in unscaled) != 1:
            fail(f'view {vid}: give exactly one of --scale {vid}=PX_PER_METRE, --ruler {vid}=x1,y1,x2,y2,MM '
                 f'or --no-scale {vid}')
        if vid in unscaled:
            ppm = 1000          # nominal, so the page works: one of its "mm" is one picture px
        elif vid in scales:
            ppm = scales[vid][0]
        else:
            x1, y1, x2, y2, mm = rulers[vid]
            ppm = math.hypot(x2 - x1, y2 - y1) * 1000 / mm if mm > 0 else 0
        if not ppm > 0:
            fail(f'view {vid}: the scale must be above zero')
        width, height, ext = picture_size(path)
        axis_x, ground_y = origins.get(vid, (width / 2, height))
        name, axis, sign = VIEWS[vid]
        img = f'img/{a.id}_{vid}{ext}'
        views.append(dict(id=vid, name=name, img=img, width=width, height=height, pxPerMetre=round(ppm, 3),
                          axisX=axis_x, groundY=ground_y, axis=axis, sign=sign, offset=0))
        if vid in unscaled:
            views[-1]['scale'] = 'none'
        copies.append((path, img))

    if a.zone or a.line:
        zones = [parse_zone(text, i, list(files)) for i, text in enumerate(a.zone or [])]
        zones += [parse_line(text, len(zones) + i, list(files)) for i, text in enumerate(a.line or [])]
    else:
        zones = []
        for i, (zid, name, tool, wanted, drives, pair) in enumerate(DEFAULT_ZONES):
            have = [v for v in wanted if v in files]
            if have:
                zones.append(dict(id=zid, name=name, tool=tool, colour=COLOURS[i], views=have, drives=drives,
                                  pair=pair, hint=''))
    if len({z['id'] for z in zones}) != len(zones):
        fail('a zone id is used twice')

    new = dict(id=a.id, name=a.name or a.id, unit='mm', views=views, zones=zones)
    if a.form:
        form = json.loads(Path(a.form).read_text(encoding='utf-8'))
        if not isinstance(form.get('levels'), list):
            fail('--form: JSON with "levels" (and optionally "tubes")')
        new['form'] = form
    elif a.size:
        try:
            size = [float(n) for n in a.size.split(',')]
        except ValueError:
            size = []
        if len(size) != 3 or not all(n > 0 and math.isfinite(n) for n in size):
            fail('--size needs width,depth,height in mm')
        new['form'] = box_form(*size)

    (data / 'img').mkdir(parents=True, exist_ok=True)
    for source, img in copies:
        (data / img).write_bytes(Path(source).read_bytes())
    doc['objects'].append(new)
    return index, json.dumps(doc, ensure_ascii=False, separators=(',', ':')) + '\n', new


def segment_distance(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def within(p, poly):
    hit = False
    for a, b in zip(poly, poly[1:] + poly[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            hit = not hit
    return hit


def difference(x, y, polys, ppm):
    """Signed mm from the model outline to a picture point: + outside our model, - inside."""
    d = min(segment_distance((x, y), a, b) for poly in polys for a, b in zip(poly, poly[1:] or poly))
    return round(d * 1000 / ppm) * (-1 if any(within((x, y), poly) for poly in polys) else 1)


def thinned(items, n):
    if len(items) <= n:
        return items
    return [items[round(i * (len(items) - 1) / (n - 1))] for i in range(n)]


def signed(n):
    return f'{n:+d}' if n else '0'


def line_report(line, zone, view, full):
    points = line['points']
    straight = zone.get('tool') in ('width', 'section')
    curve = line.get('curve') or [[p['mm'], p['h']] for p in points]
    polys = []
    if view and zone.get('compare', True) is not False:
        model = view.get('model') or []
        part = [m['points'] for m in model if m.get('part') == zone.get('part')]
        polys = part or [m['points'] for m in model]
    head = [f'{len(points)} pts']
    if straight:
        head.append(f'length {line.get("length", "?")}')
        if 'depth' in line:
            head.append(f'depth {line["depth"]}')
    else:
        head.append(f'length {round(sum(math.dist(a, b) for a, b in zip(curve, curve[1:])))}')
        if not line.get('curve'):
            head.append('straight segments (saved without a curve)')
    head.append(f'h {min(h for _, h in curve)}..{max(h for _, h in curve)}')
    head.append(f'mm {min(x for x, _ in curve)}..{max(x for x, _ in curve)}')
    at = []
    if polys:
        ppm, axis_x, ground = view['pxPerMetre'], view['axisX'], view['groundY']
        at = [difference(p['x'], p['y'], polys, ppm) for p in points]
        # A width or section line crosses the shape: only its two ends lie on the outline.
        if straight:
            head.append('diff at ends ' + ' '.join(map(signed, at)))
        else:
            along = [(difference(axis_x + x * ppm / 1000, ground - h * ppm / 1000, polys, ppm), h) for x, h in curve]
            low, high = min(along), max(along)
            head.append(f'diff mean {signed(round(sum(d for d, _ in along) / len(along)))}, '
                        f'min {signed(low[0])} at h {low[1]}, max {signed(high[0])} at h {high[1]}')
    out = [', '.join(head)]
    cells = [f'{p["mm"]},{p["h"]}' + ('*' if p.get('kind') == 'corner' else '') + (f'({signed(at[i])})' if at else '')
             for i, p in enumerate(points)]
    out.append('  points  ' + ' '.join(cells))
    if line.get('curve'):
        shown = curve if full else thinned(curve, 12)
        out.append(f'  curve   {" ".join(f"{x},{h}" for x, h in shown)}  ({len(shown)} of {len(curve)})')
    return out


def levels_report(doc):
    levels = doc.get('levels') or {}
    hand, result = levels.get('hand') or {}, levels.get('result') or {}
    out = []
    for level in result.get('levels', []):
        keys = [k for k, v in (level.get('from') or {}).items() if v == 'hand']
        if keys:
            out.append(f'  level h {level["h"]}: ' + ', '.join(f'{k} {level[k]}' for k in keys))
    for tube in result.get('tubes', []):
        for i, ring in enumerate(tube.get('rings', [])):
            ends = [k for k, v in (ring.get('from') or {}).items() if v == 'hand']
            if ends:
                out.append(f'  ring {tube["id"]}/{i} ({", ".join(ends)}): ' + ', '.join(
                    f'{k} {ring[k]}' for k in ('ax', 'az', 'bx', 'bz', 'F', 'B') if k in ring))
    if hand and not out:
        out.append('  ' + json.dumps(hand, ensure_ascii=False))
    return out


def origin(line, zone, view):
    """Whose line this is, for objects with a draft."""
    if not line.get('draft'):
        return 'own line'
    moved = outline_draft.shift(line, zone.get('tool', 'line'), view['pxPerMetre']) if view else None
    if not moved:
        return 'untouched draft'
    return f'corrected draft (shift largest {moved[0]} mm, median {moved[1]} mm)'


def model_difference(stroke, zone, view):
    """The same for a brush line: its distance from the outlines of our model, '' without them."""
    model = [] if zone.get('compare', True) is False or view.get('scale') == 'none' else view.get('model') or []
    polys = [m['points'] for m in model if m.get('part') == zone.get('part')] or [m['points'] for m in model]
    if not polys or stroke.get('kind') == 'area':
        return ''
    ppm, points = view['pxPerMetre'], outline_sketch.pixels(stroke['points'])
    if stroke.get('kind') == 'measure':
        return ', diff at ends ' + ' '.join(signed(difference(x, y, polys, ppm)) for x, y in points)
    step = max(1, len(points) // 300)
    along = [(difference(x, y, polys, ppm), round((view['groundY'] - y) * 1000 / ppm)) for x, y in points[::step]]
    low, high = min(along), max(along)
    return (f', diff mean {signed(round(sum(d for d, _ in along) / len(along)))}, '
            f'min {signed(low[0])} at h {low[1]}, max {signed(high[0])} at h {high[1]}')


def report(obj, doc, full=False, draft=None, sketch=None):
    traced, deleted, stale = outline_draft.merge(obj, doc, draft)
    drafted = bool(draft) or 'dropped' in doc
    ready = 'yes' if doc.get('ready') else 'NO (the human has not marked it ready; do not build from it yet)'
    if stale:
        ready = 'NO (our draft changed after the human marked it ready; ask them to look again)'
    out = [f'{obj["id"]}  "{obj.get("name", "")}"  rev {doc.get("rev", 0)}  {doc.get("updated", "never saved")}'
           f'  ready: {ready}']
    views = {v['id']: v for v in obj['views']}
    notes = doc.get('notes') or {}
    own = {o['id']: dict(id=o['id'], name=o.get('name', o['id']), tool='line')
           for o in [*(doc.get('own') or []), *((draft or {}).get('own') or [])]}
    own = list(own.values())
    zones = obj['zones'] + own
    known = {z['id'] for z in zones}
    sketch = sketch or {}
    traced, deleted = outline_sketch.without_taken(sketch, traced, deleted, draft)
    brush = outline_sketch.brush_lines(sketch)
    entries = {item['id']: item for item in sketch.get('lines') or []}
    for lid, item in entries.items():
        if lid not in known:
            zones.append(dict(id=lid, name=item.get('name', lid), tool='line', painted=True))
            known.add(lid)
    zones += [dict(id=zid, name=zid, tool='line') for zid in dict.fromkeys([*traced, *notes, *brush])
              if zid not in known]
    if sketch.get('rev'):
        out.append(f'brush: rev {sketch["rev"]}  {sketch.get("updated", "")}')
    empty = []
    for z in zones:
        lines = [(vid, line) for vid, items in (traced.get(z['id']) or {}).items() for line in items if line['points']]
        note = notes.get(z['id'])
        gone = [d.split('/') for d in deleted if d.split('/')[0] == z['id']]
        painted = brush.get(z['id']) or {}
        if not lines and not note and not gone and not painted:
            empty.append(z['id'])
            continue
        kind = ('brush line' if z.get('painted') else 'own line' if z['id'].startswith('own-') else
                'our named line' if z['id'].startswith('ours-') else z.get('tool', 'line'))
        entry = entries.get(z['id'], {})
        name = ' '.join(entry.get('name', z.get('name', '')).split())
        of_kind, count = outline_sketch.settings(z, entry)
        out.append(f'\n[{z["id"]}] {name} ({kind}) kind {of_kind}, count {count}')
        if note:
            out.append('  note: ' + ' '.join(note.split()))
        for vid, pieces in painted.items():
            for i, stroke in enumerate(pieces):
                head = f'  {vid} brush {i + 1}/{len(pieces)}: '
                if vid not in views:
                    out.append(head + 'no such view in objects.json')
                    continue
                rows = outline_sketch.piece_report(stroke, views[vid], full)
                whose = 'untouched draft: ' if stroke.get('draft') else 'corrected draft: ' if stroke.get('ours') else ''
                depth = f', depth {stroke["depth"]}' if 'depth' in stroke else ''
                out.append(head + whose + rows[0] + depth + model_difference(stroke, z, views[vid]))
                out += ['  ' + row for row in rows[1:]]
        if painted and lines:
            out.append(f'  traced by brush and by points: brush above, points below; the '
                       f'{outline_sketch.later(sketch, doc)} file was saved later')
        for vid, line in lines:
            rows = line_report(line, z, views.get(vid), full)
            whose = f'{origin(line, z, views.get(vid))}: ' if drafted else ''
            out.append(f'  {vid}{" " + line["side"] if line.get("side") else ""}: {whose}{rows[0]}')
            if views.get(vid, {}).get('scale') == 'none':
                out.append('    no true scale: the "mm" of these points are picture px')
            out += ['  ' + row for row in rows[1:]]
        for _, vid, key in gone:
            out.append(f'  {vid} {key}: deleted draft (the human removed our line)')
    out += outline_sketch.free_report(sketch)
    changed = levels_report(doc)
    out.append('\nlevels changed by hand:' if changed else '\nlevels changed by hand: none')
    out += changed
    out.append('not traced: ' + (', '.join(empty) or 'none'))
    out.append('mm = right of the picture axis, h = above the ground, * = corner.')
    if any(v.get('model') for v in obj['views']):
        out.append('diff = drawn minus our model: + outside our model (model too small there), - inside.')
    else:
        out.append('This object has no model outlines, so there is no diff.')
    return '\n'.join(out)


def read(data, object_id=None, full=False, png=None):
    data = Path(data)
    index = data / 'objects.json'
    if not index.is_file():
        fail(f'no objects.json in {data}')
    objects = json.loads(index.read_text(encoding='utf-8'))['objects']
    if object_id:
        objects = [o for o in objects if o['id'] == object_id]
    if not objects:
        fail('no such object' if object_id else 'no objects yet')
    reports = []
    for obj in objects:
        saved = data / 'saved' / (obj['id'] + '.json')
        doc = json.loads(saved.read_text(encoding='utf-8')) if saved.is_file() else {}
        draft = outline_draft.load(data, obj['id'])
        sketch = outline_sketch.read(data, obj['id'])
        reports.append(report(obj, doc, full, draft, sketch))
        if png:
            names = {z['id']: z['name'] for z in
                     [*obj['zones'], *(doc.get('own') or []), *((draft or {}).get('own') or []),
                      *(sketch.get('lines') or [])] if z.get('name')}
            written = outline_sketch.pictures(data, obj, sketch, names, png)
            reports[-1] += '\n' + ('\n'.join('picture: ' + p for p in written) or 'picture: no brush lines yet')
    return '\n\n'.join(reports)
