"""Saved sketches of the outline page: DIR/saved/sketch/<object id>.json, older versions in DIR/saved/history/."""
import json
import re
import time

LIMIT = 64 * 1024 * 1024
KEEP = 20                # older versions per object
EVERY = 120              # seconds between two of them


def path_of(data, url):
    m = re.fullmatch(r'/api/sketch/([A-Za-z0-9_-]{1,64})', url)
    return data / 'saved' / 'sketch' / (m.group(1) + '.json') if m else None


def load(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else dict(rev=0)


def strokes(doc):
    return [s for view in doc.get('views', {}).values() for s in view]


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
    seen = set()
    for s in strokes(doc):
        if not isinstance(s, dict) or not isinstance(s.get('id'), str) or s['id'] in seen:
            return 'bad stroke'
        seen.add(s['id'])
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
