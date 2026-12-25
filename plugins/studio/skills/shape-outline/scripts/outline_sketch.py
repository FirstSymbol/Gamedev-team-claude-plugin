"""Saved sketches of the outline page: DIR/saved/sketch/<object id>.json, older versions in DIR/saved/history/.

A stroke with tool "line" is a piece of an outline line painted by hand (kind line, measure or area); `read` prints
those. Lengths are mm, or picture px for a view without a true scale.
"""
import json
import math
import re
import time
from datetime import datetime
from pathlib import Path

import outline_data
import outline_draft

LIMIT = 64 * 1024 * 1024
KEEP = 20                # older versions per object
EVERY = 120              # seconds between two of them
COLOUR = re.compile(r'#[0-9a-fA-F]{6}')
LINE_ID = re.compile(r'[A-Za-z0-9_-]{1,64}')       # a zone, an own line or a "brush-..." line of the sketch
STAMP = re.compile(r'[0-9a-f]{8}')
KINDS = ('line', 'measure', 'area')
COUNTS = ('one', 'many')


def path_of(data, url):
    m = re.fullmatch(r'/api/sketch/([A-Za-z0-9_-]{1,64})', url)
    return data / 'saved' / 'sketch' / (m.group(1) + '.json') if m else None


def load(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else dict(rev=0)


def strokes(doc):
    return [s for view in doc.get('views', {}).values() for s in view]


def good_name(name):
    return isinstance(name, str) and 0 < len(name.strip()) and len(name) <= 60 and name.isprintable() \
        and not set('<>') & set(name)


def good_colour(value):
    return isinstance(value, str) and COLOUR.fullmatch(value) is not None


def whole_pairs(v):
    return isinstance(v, list) and len(v) >= 2 and len(v) % 2 == 0 and all(type(n) is int for n in v)


def good_node(n):
    """One of the few points a line is held by: {x, y, kind?, a?: [dx, dy], b?: [dx, dy], hand?}, 1/100 picture px."""
    return isinstance(n, dict) and type(n.get('x')) is int and type(n.get('y')) is int \
        and n.get('kind', 'corner') == 'corner' and type(n.get('hand', False)) is bool \
        and all(whole_pairs(n[k]) and len(n[k]) == 2 for k in ('a', 'b') if k in n)


def bad_line_stroke(s):
    points, raw, level, corners = s.get('points'), s.get('raw'), s.get('smooth'), s.get('corners', [])
    nodes = s.get('nodes')
    if nodes is not None and not (isinstance(nodes, list) and len(nodes) >= 2 and all(map(good_node, nodes))
                                  and s.get('kind') != 'measure'):
        return True
    return not (isinstance(s.get('line'), str) and LINE_ID.fullmatch(s['line']) and whole_pairs(points)
                and 'press' not in s
                and good_colour(s.get('color'))
                and (raw is None or whole_pairs(raw))
                and (level is None or type(level) is int and 0 <= level <= 10)
                and isinstance(corners, list) and all(type(n) is int and 0 <= n < len(points) // 2 for n in corners)
                and type(s.get('closed', False)) is bool
                and s.get('kind', 'line') in KINDS and (s.get('kind') != 'measure' or len(points) == 4))


def bad_lines(lines):
    """The line list of the sketch screen: own "brush-..." lines and overrides of zones and traced lines."""
    if not isinstance(lines, list) or len(lines) > 200:
        return True
    seen = set()
    for item in lines:
        if not (isinstance(item, dict) and isinstance(item.get('id'), str) and LINE_ID.fullmatch(item['id'])
                and item['id'] not in seen):
            return True
        new = item['id'].startswith('brush-')       # a new line has nothing to fall back on
        if ((new or 'name' in item) and not good_name(item.get('name'))) \
                or ((new or 'color' in item) and not good_colour(item.get('color'))) \
                or item.get('kind', 'line') not in KINDS or item.get('count', 'one') not in COUNTS:
            return True
        seen.add(item['id'])
    return False


def settings(zone, entry):
    """(kind, count) of a line: the sketch's entry, else the zone's own setting, else by the zone's tool."""
    tool = zone.get('tool', 'line')
    own = zone.get('painted') or zone['id'].startswith(('own-', 'ours-', 'brush-'))
    kind = {'area': 'area', 'width': 'measure', 'section': 'measure'}.get(tool, 'line')
    count = 'many' if own or tool == 'section' else 'one'
    return (entry.get('kind') or zone.get('kind') or kind, entry.get('count') or zone.get('count') or count)


def problem(body):
    """Why the request cannot be saved, or None."""
    if not isinstance(body, dict) or type(body.get('base')) is not int or not isinstance(body.get('doc'), dict):
        return 'bad request'
    doc = body['doc']
    views = doc.get('views')
    if not isinstance(views, dict) or not all(isinstance(v, list) for v in views.values()):
        return 'no views'
    if not all(isinstance(doc.get(k), list) for k in ('layers', 'parts')):
        return 'no layers'
    if bad_lines(doc.get('lines', [])):
        return 'bad lines'
    taken = doc.get('taken', [])
    if not isinstance(taken, list) or not all(isinstance(k, str) and STAMP.fullmatch(k) for k in taken):
        return 'bad lines'
    seen = set()
    for s in strokes(doc):
        if not isinstance(s, dict) or not isinstance(s.get('id'), str) or s['id'] in seen \
                or type(s.get('live', False)) is not bool:
            return 'bad stroke'
        seen.add(s['id'])
        if s.get('tool') == 'line':
            if bad_line_stroke(s):
                return 'bad stroke'
            continue
        if {'line', 'raw', 'smooth', 'corners', 'closed', 'nodes'} & set(s):
            return 'bad stroke'
        points, press = s.get('points'), s.get('press')
        if not isinstance(points, list) or not isinstance(press, list) or not press or len(points) != 2 * len(press) \
                or not all(type(n) is int for n in points) or not all(type(n) is int for n in press):
            return 'bad stroke'
    return None


def readable(doc):
    """One stroke per line."""
    def line(v):
        return json.dumps(v, ensure_ascii=False, separators=(',', ':'))
    head = {k: v for k, v in doc.items() if k != 'views'}
    views = ',\n'.join(line(name) + ': [' + ','.join('\n' + line(s) for s in items) + ']'
                       for name, items in doc['views'].items())
    return line(head)[:-1] + ',"views":{\n' + views + '}}\n'


def save(path, old, doc, write):
    """Writes doc over old and returns it. A copy of old is kept every EVERY seconds and before a large loss."""
    before = {s['id'] for s in strokes(old)}
    if before:
        history = path.parent.parent / 'history'
        name = path.stem + '.sketch.'
        copies = sorted(p for p in history.glob(name + '*.json') if p.name[len(name):-5].isdigit())
        lost = len(before - {s['id'] for s in strokes(doc)})
        now = int(time.time() * 1000)
        if not copies or now - int(copies[-1].name[len(name):-5]) >= EVERY * 1000 or lost > max(3, len(before) // 10):
            write(history / f'{name}{now}.json', readable(old))
            for p in copies[:max(0, len(copies) + 1 - KEEP)]:
                p.unlink(missing_ok=True)
    doc = dict(doc, rev=old.get('rev', 0) + 1, updated=time.strftime('%Y-%m-%dT%H:%M:%S%z'))
    write(path, readable(doc))
    return doc


# ---------- reading ----------

def read(data, object_id):
    path = Path(data) / 'saved' / 'sketch' / (object_id + '.json')
    try:
        return load(path)
    except ValueError:
        outline_data.fail(f'{path} is not valid JSON')


def brush_lines(sketch):
    """{line id: {view: [stroke, ...]}} of the painted outline."""
    out = {}
    for view, items in (sketch.get('views') or {}).items():
        for s in items:
            if s.get('tool') == 'line' and s.get('line') and len(s.get('points') or []) >= 2:
                out.setdefault(s['line'], {}).setdefault(view, []).append(s)
    return out


def stamp(*parts):
    """The key of a line of the former screen "by points"; page/sketch/old.js counts the same."""
    h = 0x811c9dc5
    for b in '|'.join(parts).encode():
        h = (h ^ b) * 0x01000193 & 0xffffffff
    return f'{h:08x}'


def without_taken(sketch, traced, deleted, draft):
    """(traced, deleted) without the lines the sketch has taken over: they are printed as its own. A proposal that was
    taken over and is not there any more was deleted by the human."""
    taken = set(sketch.get('taken') or [])
    if not taken:
        return traced, deleted

    def proposal(zid, vid, key):
        return stamp(zid, vid, 'draft', key) in taken

    def gone(zid, vid, line):
        own = stamp(zid, vid, *(f'{math.floor(p["x"] * 100 + .5)},{math.floor(p["y"] * 100 + .5)}'
                                + ('c' if p.get('kind') == 'corner' else '') for p in line['points']))
        return own in taken or bool(line.get('draft') and outline_draft.signature(line) == line.get('base')
                                    and proposal(zid, vid, line['draft']))
    traced = {zid: {vid: [line for line in lines if not gone(zid, vid, line)] for vid, lines in views.items()}
              for zid, views in traced.items()}
    here = {(line, view, s.get('draft') or s.get('ours')) for line, views in brush_lines(sketch).items()
            for view, items in views.items() for s in items}
    lost = {f'{zid}/{vid}/{d["id"]}' for zid, views in ((draft or {}).get('zones') or {}).items()
            for vid, lines in views.items() for d in lines
            if proposal(zid, vid, d['id']) and (zid, vid, d['id']) not in here}
    return traced, sorted({*deleted, *lost})


def later(sketch, traced):
    """Which file was saved last: 'brush' or 'points'. The files carry no time per line."""
    def when(doc):
        try:
            return datetime.strptime(doc['updated'], '%Y-%m-%dT%H:%M:%S%z').timestamp()
        except (KeyError, ValueError):
            return 0
    return 'points' if when(traced) > when(sketch) else 'brush'


def pixels(flat):
    return [(flat[i] / 100, flat[i + 1] / 100) for i in range(0, len(flat) - 1, 2)]


def simplified(points, fixed, tolerance):
    """Indices of a Douglas-Peucker pass that keeps the ends and the indices in fixed."""
    anchors = sorted({0, len(points) - 1, *fixed})
    keep, spans = set(anchors), list(zip(anchors, anchors[1:]))
    while spans:
        a, b = spans.pop()
        far, at = tolerance, None
        for i in range(a + 1, b):
            d = outline_data.segment_distance(points[i], points[a], points[b])
            if d > far:
                far, at = d, i
        if at is not None:
            keep.add(at)
            spans += [(a, at), (at, b)]
    return sorted(keep)


def number(v):
    return f'{round(v, 1) + 0.0:.1f}'.removesuffix('.0')


def values(points, view):
    """Picture px -> what is printed: (mm right of the axis, mm above the ground), or px without a true scale."""
    if view.get('scale') == 'none':
        return points
    ppm = view['pxPerMetre']
    return [((x - view['axisX']) * 1000 / ppm, (view['groundY'] - y) * 1000 / ppm) for x, y in points]


def percent(points, view):
    return [(x * 100 / view['width'], y * 100 / view['height']) for x, y in points]


def rows_of(points, marks, view):
    """The rows of the points: "points mm,h", or "px" and "percent" without a true scale."""
    def row(label, pairs):
        return f'  {label:<8}' + ' '.join(f'{number(x)},{number(y)}{m}' for (x, y), m in zip(pairs, marks))
    if view.get('scale') == 'none':
        return [row('px', points), row('percent', percent(points, view))]
    return [row('points', values(points, view))]


def measure_report(points, view):
    """A straight measure: length, both ends (the left one first), angle to the horizontal."""
    ends = sorted([points[0], points[-1]], key=lambda p: (p[0], -p[1]))
    (ax, ay), (bx, by) = ends
    angle = math.degrees(math.atan2(ay - by, bx - ax))        # picture y grows downwards
    length = math.dist(*ends)
    if view.get('scale') == 'none':
        size = f'{number(length)} px ({number(length * 100 / view["width"])} % of the picture width)'
    else:
        size = f'{number(length * 1000 / view["pxPerMetre"])} mm'
    return [f'measure, length {size}, angle {number(angle)} deg', *rows_of(ends, ['', ''], view)]


def around(points):
    return list(zip(points, points[1:] + points[:1]))


def size_and_surface(points, view):
    """Of a closed outline (picture px)."""
    surface = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in around(points))) / 2
    w, h = (max(p[i] for p in points) - min(p[i] for p in points) for i in (0, 1))
    if view.get('scale') == 'none':
        return [f'size {number(w)} x {number(h)} px',
                f'surface {number(surface * 100 / (view["width"] * view["height"]))} % of the picture']
    k = 1000 / view['pxPerMetre']
    return [f'size {number(w * k)} x {number(h * k)} mm (width x height)', f'surface {round(surface * k * k)} mm2']


def area_report(points, shown, marks, view):
    """A marked patch: size, surface and centre of the closed outline, then its points."""
    cross = [a[0] * b[1] - b[0] * a[1] for a, b in around(points)]
    double = sum(cross)
    if abs(double) > 1e-9:
        centre = tuple(sum((a[i] + b[i]) * c for (a, b), c in zip(around(points), cross)) / (3 * double)
                       for i in (0, 1))
    else:
        centre = tuple(sum(p[i] for p in points) / len(points) for i in (0, 1))
    head = ['area', f'{len(shown)} pts', *size_and_surface(points, view)]
    if view.get('scale') == 'none':
        share = percent([centre], view)[0]
        head.append(f'centre {number(centre[0])},{number(centre[1])} px ({number(share[0])},{number(share[1])} %)')
    else:
        at = values([centre], view)[0]
        head.append(f'centre {number(at[0])},{number(at[1])}')
    return [', '.join(head), *rows_of([points[i] for i in shown], marks, view)]


def piece_report(stroke, view, full):
    """Rows for one painted piece; view = its entry in objects.json."""
    points = pixels(stroke['points'])
    kind = stroke.get('kind', 'line')
    if kind == 'measure':
        return measure_report(points, view)
    closed, corners = bool(stroke.get('closed')) or kind == 'area', set(stroke.get('corners') or [])
    if closed and points[0] != points[-1]:
        points.append(points[0])
    if closed and 0 in corners:
        corners.add(len(points) - 1)
    scaled = view.get('scale') != 'none'
    ppm = view['pxPerMetre']
    shown = list(range(len(points))) if full else \
        simplified(points, corners, max(0.5, 0.3 * ppm / 1000) if scaled else 0.5)
    if closed and len(shown) > 1:
        shown.pop()                      # the first point again
    marks = ['*' if i in corners else '' for i in shown]
    ring = points[:-1] if closed and len(points) > 1 else points
    if kind == 'area':
        return area_report(ring, shown, marks, view)
    length = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
    head = ['closed' if closed else 'open', f'{len(shown)} pts']

    def box(pairs, i):
        return f'{number(min(p[i] for p in pairs))}..{number(max(p[i] for p in pairs))}'

    if scaled:
        at = values(points, view)
        head += [f'length {number(length * 1000 / ppm)} mm', f'h {box(at, 1)}', f'mm {box(at, 0)}']
    else:
        share = percent(points, view)
        head += [f'length {number(length)} px ({number(length * 100 / view["height"])} % of the picture height)',
                 f'x {box(points, 0)} px ({box(share, 0)} %)', f'y {box(points, 1)} px ({box(share, 1)} %)']
    if closed:
        head += size_and_surface(ring, view)
    return [', '.join(head), *rows_of([points[i] for i in shown], marks, view)]


def free_report(sketch):
    """Count of the free brush strokes (remarks, not outline) per view and colour."""
    rows = []
    for view, items in (sketch.get('views') or {}).items():
        count = {}
        for s in items:
            if s.get('tool') not in ('line', 'erase'):
                colour = ' '.join(str(s.get('color', '?')).split())
                count[colour] = count.get(colour, 0) + 1
        if count:
            rows.append(f'  {view}: ' + ', '.join(f'{n} x {c}' for c, n in count.items()))
    return ['\nfree brush notes (not outline, not measured):', *rows] if rows else []


def pictures(data, obj, sketch, names, folder):
    """DIR/<object>_<view>.png: the picture with its painted lines and a legend. Returns the paths."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        outline_data.fail('--png needs Pillow (pip install pillow); the numbers print without --png')
    data, folder = Path(data), Path(folder)
    if (data / 'saved').resolve() in (folder.resolve(), *folder.resolve().parents):
        outline_data.fail('--png: not into saved/')
    folder.mkdir(parents=True, exist_ok=True)
    for name in ('arial.ttf', 'DejaVuSans.ttf', None):      # the first two have Cyrillic
        try:
            font = ImageFont.truetype(name, 16) if name else ImageFont.load_default()
            break
        except OSError:
            continue
    lines, written = brush_lines(sketch), []
    for view in obj['views']:
        mine = [(lid, by[view['id']]) for lid, by in lines.items() if view['id'] in by]
        if not mine:
            continue
        with Image.open(data / view['img']) as source:
            picture = source.convert('RGBA')
        sheet = Image.new('RGB', (max(picture.width, 360), picture.height + 24 * len(mine) + 8), 'white')
        sheet.paste(picture, (0, 0), picture)
        draw = ImageDraw.Draw(sheet, 'RGBA')
        width = max(2, round(max(picture.size) / 400))
        for row, (lid, pieces) in enumerate(mine):
            for s in pieces:
                points = pixels(s['points'])
                if s.get('kind') == 'area' and len(points) > 2:
                    draw.polygon(points, fill=s['color'] + '40')
                if s.get('closed') or s.get('kind') == 'area':
                    points.append(points[0])
                draw.line(points if len(points) > 1 else points * 2, fill=s['color'], width=width, joint='curve')
            y = picture.height + 8 + 24 * row
            draw.rectangle((8, y, 36, y + 16), fill=pieces[-1]['color'], outline='black')
            draw.text((44, y), f'{names.get(lid, lid)} [{lid}]', fill='black', font=font)
        path = folder / f'{obj["id"]}_{view["id"]}.png'
        sheet.save(path)
        written.append(str(path))
    return written
