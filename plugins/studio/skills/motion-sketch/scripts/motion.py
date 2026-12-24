"""Motion sketch: the agent prepares a task, the human drags shapes into poses, animators read the numbers.

    python motion.py init DIR
    python motion.py add --data DIR --id NAME --say "Show how ..." --example stab [--background FILE] [--open-now]
    python motion.py serve --data DIR [--port 8948] [--open]
    python motion.py read --data DIR [--id NAME] [--sample OUT.json]

Standard library only. Binds 127.0.0.1 only. Serves page/ and, under /data/, the tasks and pictures of the data folder.
Work is written to DIR/saved/<task id>.json (the previous version stays next to it as .bak).
"""
import argparse
import json
import math
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.dont_write_bytecode = True

PAGE = Path(__file__).resolve().parent / 'page'
APP = 'motion-sketch'
LIMIT = 4 * 1024 * 1024
TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
         '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.glb': 'model/gltf-binary'}
DATA_TYPES = {'.json', '.jpg', '.jpeg', '.png', '.webp', '.glb'}
EXAMPLES = ('stab', 'throw', 'fall', 'bounce', 'arms-rifle', 'arms-pistol', 'arms-knife', 'arms-empty', 'figure')
PARTS = ('handR', 'handL', 'elbowR', 'elbowL', 'weapon', 'mag', 'pelvis', 'chest', 'head', 'footR', 'footL', 'kneeR', 'kneeL')
CSP = "default-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
NAME = r'[A-Za-z0-9_-]{1,64}'
LOCK = threading.Lock()


def inside(root, rel):
    """The file root/rel, or None if rel leaves root."""
    parts = rel.split('/')
    if any(p in ('', '.', '..') or '\\' in p or ':' in p or '\0' in p for p in parts):
        return None
    root = root.resolve()
    path = root.joinpath(*parts).resolve()
    return path if root in path.parents and path.is_file() else None


def write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(20):       # a sync client or antivirus may hold the old file for a moment
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(.05)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class Handler(BaseHTTPRequestHandler):
    server_version = APP
    timeout = 30
    data = None                          # set by serve()

    def log_message(self, *args):
        pass

    def send(self, code, body=b'', kind='application/json'):
        self.send_response(code)
        self.send_header('Content-Type', kind + ('; charset=utf-8' if kind[:4] in ('text', 'appl') else ''))
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', CSP)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def reply(self, code, value):
        self.send(code, json.dumps(value, ensure_ascii=False).encode('utf-8'))

    def local(self):
        """Refuses DNS rebinding (foreign Host) and pages of other sites (foreign Origin)."""
        port = self.server.server_address[1]
        hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}
        host, origin = self.headers.get('Host'), self.headers.get('Origin')
        return host in hosts and (origin is None or origin == 'http://' + host)

    def state_path(self, url):
        m = re.fullmatch(r'/api/state/(' + NAME + ')', url)
        return self.data / 'saved' / (m.group(1) + '.json') if m else None

    def do_GET(self):
        if not self.local():
            return self.reply(403, dict(error='foreign host'))
        url = unquote(urlsplit(self.path).path)
        if url == '/api/ping':
            return self.reply(200, dict(app=APP, data=str(self.data)))
        state = self.state_path(url)
        if state:
            with LOCK:
                if not state.is_file():
                    return self.reply(200, dict(rev=0))
                try:
                    return self.reply(200, json.loads(state.read_text(encoding='utf-8')))
                except ValueError:
                    return self.reply(500, dict(error='saved file is not valid JSON'))
        if url.startswith('/data/'):
            path = inside(self.data, url[6:])
            if path and (path.suffix.lower() not in DATA_TYPES or url.startswith('/data/saved/')):
                path = None
        else:
            path = inside(PAGE, url[1:] or 'index.html')
        if not path:
            return self.reply(404, dict(error='not found'))
        self.send(200, path.read_bytes(), TYPES.get(path.suffix.lower(), 'application/octet-stream'))

    do_HEAD = do_GET

    def do_PUT(self):
        if not self.local():
            return self.reply(403, dict(error='foreign origin'))
        state = self.state_path(urlsplit(self.path).path)
        if not state:
            return self.reply(404, dict(error='not found'))
        if not (self.headers.get('Content-Type') or '').startswith('application/json'):
            return self.reply(415, dict(error='json only'))
        try:
            size = int(self.headers.get('Content-Length', ''))
            if not 0 < size <= LIMIT:
                return self.reply(413, dict(error='too large'))
            body = json.loads(self.rfile.read(size).decode('utf-8'))
            base, doc = int(body['base']), body['doc']
            assert isinstance(doc, dict) and isinstance(doc.get('keys'), list)
        except (ValueError, KeyError, TypeError, AssertionError):
            return self.reply(400, dict(error='bad request'))
        with LOCK:
            try:
                old = json.loads(state.read_text(encoding='utf-8')) if state.is_file() else dict(rev=0)
            except ValueError:
                return self.reply(500, dict(error='saved file is not valid JSON'))
            if old.get('rev', 0) != base:
                return self.reply(409, old)
            new = dict(rev=base + 1, doc=doc)
            try:
                if base:
                    write_atomic(state.with_suffix('.bak'), state.read_text(encoding='utf-8'))
                write_atomic(state, json.dumps(new, ensure_ascii=False, separators=(',', ':')) + '\n')
            except OSError as e:
                return self.reply(500, dict(error=str(e)))
        self.reply(200, dict(rev=new['rev']))


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != 'nt'    # on Windows it would let two servers share one port


def running(port, data):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f'http://127.0.0.1:{port}/api/ping', timeout=1) as r:
            got = json.load(r)
        return got.get('app') == APP and got.get('data') == str(data)
    except (OSError, ValueError):
        return False


def serve(data, port, open_page):
    data = Path(data).resolve()
    if not (data / 'tasks.json').is_file():
        sys.exit(f'No tasks.json in {data} (make one with: motion.py init, then add)')
    Handler.data = data
    for p in range(port, port + 10):
        url = f'http://127.0.0.1:{p}/'
        if running(p, data):
            print('Already running:', url)
            if open_page:
                webbrowser.open(url)
            return
        try:
            server = Server(('127.0.0.1', p), Handler)
            break
        except OSError:
            continue
    else:
        sys.exit(f'No free port from {port} to {port + 9}')
    print('Serving', url, '(Ctrl+C to stop)', flush=True)
    if open_page:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def read_json(path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else default


def pretty(value):
    return json.dumps(value, ensure_ascii=False, indent=1) + '\n'


def init(data):
    data = Path(data)
    if (data / 'tasks.json').exists():
        sys.exit('tasks.json is already there')
    (data / 'tasks').mkdir(parents=True, exist_ok=True)
    write_atomic(data / 'project.json', '{}\n')
    write_atomic(data / 'tasks.json', '{"tasks": []}\n')
    print('Created', data.resolve())


def add(a):
    """Write one task (never touches saved/). The newest task is listed first, so the page opens on it."""
    data = Path(a.data)
    if not (data / 'tasks.json').is_file():
        sys.exit('Run "motion.py init" on this folder first')
    if a.background:
        source = Path(a.background)
        if source.suffix.lower() not in ('.jpg', '.jpeg', '.png', '.webp'):
            sys.exit('The background must be a JPEG, PNG or WebP picture')
        project = read_json(data / 'project.json', {})
        project['background'] = 'background' + source.suffix.lower()
        shutil.copyfile(source, data / project['background'])
        write_atomic(data / 'project.json', pretty(project))
        print('Background set')
    if not a.id:
        return
    if not re.fullmatch(NAME, a.id):
        sys.exit('--id: letters, digits, - and _ only')
    path = data / 'tasks' / (a.id + '.json')
    if path.exists():
        sys.exit(f'Task "{a.id}" exists: a changed task gets a new id, so saved work stays true')
    if not a.say or not (a.example or a.motion or a.model):
        sys.exit('A task needs --say and either --example, --motion or --model')
    task = dict(say=a.say)
    if a.model:
        import model
        task.update(model.prepare(data, a))
    elif a.motion:
        task['motion'] = json.loads(Path(a.motion).read_text(encoding='utf-8'))
        task['motion'] = task['motion'].get('doc', task['motion'])
    else:
        task['example'] = a.example
    if a.move:
        move = a.move.split(',')
        bad = [p for p in move if p not in PARTS and not re.fullmatch(r'b\d+', p)]
        if bad:
            sys.exit(f'--move: unknown part {bad[0]}; known: {", ".join(PARTS)}, b1, b2, ...')
        task['move'] = move
    for key, value in (('view', a.view), ('length', a.length)):
        if value:
            task[key] = value
    if a.no_blocks:
        task['blocks'] = False
    write_atomic(path, pretty(task))
    index = read_json(data / 'tasks.json', dict(tasks=[]))
    index['tasks'].insert(0, dict(id=a.id, title=a.title or a.say))
    write_atomic(data / 'tasks.json', pretty(index))
    print('Added task', a.id)


# ---- the curve maths of page/motion.js, on the saved numbers (x right, y up, z forward, Unity Euler) ----

def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz]


def qconj(q):
    return [-q[0], -q[1], -q[2], q[3]]


def rotate(q, v):
    return qmul(qmul(q, [*v, 0]), qconj(q))[:3]


def quat(deg):
    """Unity Euler degrees: z, then x, then y."""
    x, y, z = (math.radians(d) / 2 for d in deg)
    return qmul(qmul([0, math.sin(y), 0, math.cos(y)], [math.sin(x), 0, 0, math.cos(x)]), [0, 0, math.sin(z), math.cos(z)])


def angle_between(a, b):
    return math.degrees(2 * math.acos(min(1, abs(sum(x * y for x, y in zip(a, b))))))


def slerp(a, b, u):
    d = sum(x * y for x, y in zip(a, b))
    if d < 0:
        b, d = [-x for x in b], -d
    if d > .9995:
        out = [x + (y - x) * u for x, y in zip(a, b)]
    else:
        th = math.acos(min(1, d))
        out = [(math.sin((1 - u) * th) * x + math.sin(u * th) * y) / math.sin(th) for x, y in zip(a, b)]
    n = math.sqrt(sum(x * x for x in out))
    return [x / n for x in out]


def hermite(values, times, i, u):
    a, b, h, n = values[i], values[i + 1], times[i + 1] - times[i], len(values)
    out = []
    for k, x in enumerate(a):
        y = b[k]
        if abs(y - x) < 1e-5:
            out.append(x)
            continue
        m0 = (y - values[i - 1][k]) / (times[i + 1] - times[i - 1]) if i > 0 else 0
        m1 = (values[i + 2][k] - x) / (times[i + 2] - times[i]) if i + 2 < n else 0
        u2, u3 = u * u, u * u * u
        out.append((2 * u3 - 3 * u2 + 1) * x + (u3 - 2 * u2 + u) * h * m0 + (-2 * u3 + 3 * u2) * y + (u3 - u2) * h * m1)
    return out


def parent_of(att, part):
    if 'on' in att:                      # model tasks: the clip says what hangs on what
        return att['on'].get(part)
    if part == 'weapon':
        return {'R': 'handR', 'RL': 'handR', 'L': 'handL'}.get(att.get('weapon'))
    if part == 'handL':
        return 'weapon' if att.get('weapon') == 'RL' else None
    if part == 'mag':
        return {'W': 'weapon', 'L': 'handL', 'R': 'handR'}.get(att.get('mag'))
    return None


def to_local(parent, child):
    inv = qconj(parent['q'])
    return dict(child, p=rotate(inv, [c - p for c, p in zip(child['p'], parent['p'])]), q=qmul(inv, child['q']))


def to_world(parent, local):
    return dict(local, p=[a + b for a, b in zip(rotate(parent['q'], local['p']), parent['p'])], q=qmul(parent['q'], local['q']))


def parsed(keys):
    def state(raw):
        return dict(p=raw['p'], q=quat(raw['r']), **({'s': raw['s']} if 's' in raw else {}))
    return [dict(t=k['t'], att=k.get('att') or {}, slip=k.get('slip') or [], parts={n: state(v) for n, v in k['parts'].items()}) for k in keys]


def sample(keys, t):
    """{part: {p, q[, s]}} at time t; keys as returned by parsed()."""
    for k in keys:
        if abs(k['t'] - t) < 1e-6:
            return k['parts']
    if t >= keys[-1]['t']:
        return keys[-1]['parts']
    if t <= keys[0]['t']:
        return keys[0]['parts']
    i = 0
    while keys[i + 1]['t'] < t:
        i += 1
    times = [k['t'] for k in keys]
    u = (t - times[i]) / (times[i + 1] - times[i])
    att, out = keys[i]['att'], {}

    def solve(part):
        if part in out:
            return out[part]
        parent = parent_of(att, part)
        rel = parent is not None and parent_of(keys[i + 1]['att'], part) == parent
        states = []
        for n, k in enumerate(keys):
            if not rel:
                states.append(k['parts'][part])
            elif n in (i, i + 1) or parent_of(k['att'], part) == parent:
                states.append(to_local(k['parts'][parent], k['parts'][part]))
            else:
                states.append(None)
        states = [s or states[i if n < i else i + 1] for n, s in enumerate(states)]
        value = dict(p=hermite([s['p'] for s in states], times, i, u), q=slerp(states[i]['q'], states[i + 1]['q'], u))
        if 's' in states[i]:
            value['s'] = hermite([s['s'] for s in states], times, i, u)
        out[part] = to_world(solve(parent), value) if rel else value
        return out[part]

    for part in keys[i]['parts']:
        solve(part)
    return out


def two_bone(root, target, pole, upper, lower):
    to = [b - a for a, b in zip(root, target)]
    d = max(math.sqrt(sum(x * x for x in to)), 1e-4)
    u = [x / d for x in to]
    stretch = max(1, d / ((upper + lower) * .999))
    l1, l2 = upper * stretch, lower * stretch
    a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(0, l1 * l1 - a * a))
    side = [p - r for p, r in zip(pole, root)]
    along = sum(x * y for x, y in zip(side, u))
    side = [x - along * y for x, y in zip(side, u)]
    n = math.sqrt(sum(x * x for x in side)) or 1
    return [list(root), [r + x * a + s / n * h for r, x, s in zip(root, u, side)], list(target)]


def joints(scene, parts):
    """Shoulder/elbow/wrist and hip/knee/ankle points; same numbers as page/motion.js (z forward here)."""
    out = {}
    for side, m in (('R', 1), ('L', -1)):
        if scene == 'eye':
            hand = parts['hand' + side]
            wrist = [a + b for a, b in zip(rotate(hand['q'], [.028 * m, -.02, -.075]), hand['p'])]
            out['arm' + side] = two_bone([.2 * m, -.3, 0], wrist, parts['elbow' + side]['p'], .3, .28)
        elif scene == 'body':
            chest, pelvis = parts['chest'], parts['pelvis']
            shoulder = [a + b for a, b in zip(rotate(chest['q'], [.2 * m, .13, 0]), chest['p'])]
            hip = [a + b for a, b in zip(rotate(pelvis['q'], [.1 * m, -.06, 0]), pelvis['p'])]
            out['arm' + side] = two_bone(shoulder, parts['hand' + side]['p'], parts['elbow' + side]['p'], .29, .28)
            out['leg' + side] = two_bone(hip, parts['foot' + side]['p'], parts['knee' + side]['p'], .45, .44)
    return out


def blender_point(p):
    """Saved space (x right, y up, z forward) to Blender (x right, y forward, z up)."""
    return [round(p[0], 5), round(p[2], 5), round(p[1], 5)]


def blender(s):
    x, y, z, w = s['q']
    out = dict(location=blender_point(s['p']), quaternion=[round(v, 6) for v in (w, -x, -z, -y)])
    if 's' in s:
        out['scale'] = blender_point(s['s'])
    return out


def sampled(doc, clip=None, fps=60):
    keys = parsed(doc['keys'])
    end = keys[-1]['t']
    frames = []
    for f in range(int(round(end * fps)) + 1):
        parts = clip.compose(keys, f / fps)['parts'] if clip else sample(keys, min(end, f / fps))
        fingers = clip.fingers if clip else {}

        def finger(n, s):
            own = fingers[n]
            row = dict(curl=round(s['p'][0], 2), bones=own['bones'], axis=own['axis'], share=own['share'])
            return {**row, 'spread': round(s['p'][1], 2), 'spreadAxis': own['spread']['axis']} if own.get('spread') else row
        frames.append(dict(frame=f, t=round(f / fps, 5),
                           parts={n: finger(n, s) if n in fingers else blender(s) for n, s in parts.items()},
                           joints={} if clip else {n: [blender_point(p) for p in pts]
                                                   for n, pts in joints(doc['scene'], parts).items()}))
    return dict(task=doc.get('task'), scene=doc['scene'], fps=fps,
                space='Blender: x right, y forward, z up, metres; quaternion w,x,y,z', frames=frames)


def changes(doc, clip=None):
    """What differs from the start of the task: at every moment that is a pose in either version."""
    if not doc.get('start'):
        return []
    new, old = parsed(doc['keys']), parsed(doc['start'])
    lines = []
    times = sorted({k['t'] for k in new} | {k['t'] for k in old})

    def alone(only, other, key):
        hidden = {k['t'] for k in doc[key] if k.get('h')}
        return [k['t'] for k in only if k['t'] not in hidden and all(abs(k['t'] - o['t']) > .04 for o in other)]

    gone = set(alone(old, new, 'start'))
    for t in times:
        if t in gone:          # a removed pose is reported as removed, not as a change there too
            continue
        a, b = (clip.original(t)['parts'], clip.compose(new, t)['parts']) if clip else (sample(old, t), sample(new, t))
        rows = []
        for part in b:
            if clip and part in clip.fingers:
                bend = b[part]['p'][0] - a[part]['p'][0]
                aside = b[part]['p'][1] - a[part]['p'][1]
                if abs(bend) >= 1:
                    rows.append(f'{part} curled {bend:+.0f} deg')
                if abs(aside) >= 1:
                    rows.append(f'{part} spread {aside:+.0f} deg')
                continue
            if part not in a:
                rows.append(f'{part}: new')
                continue
            move = [(y - x) * 1000 for x, y in zip(a[part]['p'], b[part]['p'])]
            turn = angle_between(a[part]['q'], b[part]['q'])
            text = []
            if max(map(abs, move)) >= 2:
                text.append('moved ' + ' '.join(f'{n}{v:+.0f}' for n, v in zip('xyz', move) if abs(v) >= 2) + ' mm')
            if turn >= 1 and not part.startswith(('elbow', 'knee')):
                text.append(f'turned {turn:.0f} deg')
            if text:
                rows.append(f'{part} ' + ', '.join(text))
        if rows:
            lines.append(f'  t={t}: ' + '; '.join(rows))
    for name, extra in (('added', alone(new, old, 'keys')), ('removed', alone(old, new, 'start'))):
        if extra:
            lines.append(f'  poses {name} at t=' + ', '.join(map(str, extra)))
    return lines


def speed(seconds):
    return 'fast' if seconds <= .22 else 'slow' if seconds >= .7 else 'normal'


def report(doc, mid, clip=None):
    lines = [f'== {mid}: "{doc.get("say", "")}" scene={doc["scene"]} weapon={doc.get("weapon")} '
             f'length={doc["keys"][-1]["t"]}s ready={"yes" if doc.get("ready") else "no"} saved={doc.get("savedAt", "?")}']
    if doc.get('note'):
        lines.append(f'note from the human: {doc["note"]}')
    for b in doc.get('blocks', []):
        lines.append(f'block {b["id"]}: {b["type"]} "{b["name"]}"')
    previous = None
    if clip:
        lines.append('a game clip with changes on top; keys at t=' + ', '.join(str(k['t']) for k in doc['keys'] if not k.get('h')))
    for n, k in enumerate([] if clip else doc['keys'], 1):
        head = f'pose {n} t={k["t"]}'
        if previous is not None:
            head += f' (after {k["t"] - previous["t"]:.2f}s, {speed(k["t"] - previous["t"])})'
        if k.get('att'):
            head += ' ' + ' '.join(f'{a}={v}' for a, v in k['att'].items())
        lines.append(head)
        for name, s in k['parts'].items():
            if previous is not None and previous['parts'].get(name) == s:
                continue
            row = f'  {name:8} p={s["p"]} r={s["r"]}'
            if name.startswith(('elbow', 'knee')):
                row = f'  {name:8} bends towards {s["p"]}'
            lines.append(row + (f' size={s["s"]}' if 's' in s else ''))
        previous = k
    diff = changes(doc, clip)
    lines.append('changed from the start:' if diff else 'changed from the start: nothing')
    return '\n'.join(lines + diff)


def read(data, mid, out):
    saved = Path(data) / 'saved'
    names = [mid] if mid else sorted(p.stem for p in saved.glob('*.json'))
    if not names:
        print('Nothing saved yet.')
        return
    if out and len(names) != 1:
        sys.exit('--sample needs --id')
    for name in names:
        if not re.fullmatch(NAME, name) or not (saved / (name + '.json')).is_file():
            sys.exit(f'No saved work "{name}"')
        doc = json.loads((saved / (name + '.json')).read_text(encoding='utf-8'))['doc']
        clip = None
        if any('on' in (k.get('att') or {}) for k in doc['keys']):
            import model
            clip = model.of_task(data, name)
        print(report(doc, name, clip))
    print('Units: metres, seconds, degrees; x right, y up, z forward (Unity Euler). Rows equal to the pose before are left out.')
    print('This is intent: the animator finishes timing, arcs and contacts. Build only from ready=yes.')
    if out:
        write_atomic(Path(out), json.dumps(sampled(doc, clip), separators=(',', ':')))
        print('60 fps samples (Blender space):', Path(out).resolve())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('serve')
    s.add_argument('--data', required=True)
    s.add_argument('--port', type=int, default=8948)
    s.add_argument('--open', action='store_true')
    sub.add_parser('init').add_argument('data')
    n = sub.add_parser('add', help='prepare a task for the human (never touches saved/)')
    n.add_argument('--data', required=True)
    n.add_argument('--id')
    n.add_argument('--say', help='the one sentence on top of the page')
    n.add_argument('--title', help='short name in the task list')
    n.add_argument('--example', choices=EXAMPLES, help='built-in start motion or pose')
    n.add_argument('--motion', metavar='FILE', help='start from a saved file or motion JSON of this format')
    n.add_argument('--model', metavar='FILE.glb', help='skinned model posed by handles (see model.py)')
    n.add_argument('--rig', metavar='FILE.json', help='handles of the model')
    n.add_argument('--clip', metavar='FILE.json', help='current animation of the model, loaded ready to correct')
    n.add_argument('--move', metavar='PART,PART', help='only these parts can be dragged')
    n.add_argument('--view', choices=('side', 'front', 'top', 'angle'), help='start camera (figure and shapes)')
    n.add_argument('--length', type=float, help='seconds shown on the time bar')
    n.add_argument('--no-blocks', action='store_true', help='no extra shapes')
    n.add_argument('--background', metavar='FILE', help='picture behind the first-person view')
    r = sub.add_parser('read', help='print saved work')
    r.add_argument('--data', required=True)
    r.add_argument('--id')
    r.add_argument('--sample', metavar='OUT.json', help='60 fps positions and quaternions for a Blender script')
    a = ap.parse_args()
    if a.cmd == 'init':
        init(a.data)
    elif a.cmd == 'add':
        add(a)
    elif a.cmd == 'read':
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        read(a.data, a.id, a.sample)
    else:
        serve(a.data, a.port, a.open)


if __name__ == '__main__':
    main()
