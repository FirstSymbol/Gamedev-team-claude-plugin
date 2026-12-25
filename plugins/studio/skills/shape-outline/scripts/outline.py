"""Local server of the outline page: the owner traces shapes over reference pictures, artists read exact numbers.

    python outline.py serve --data DIR [--port 8947] [--open]
    python outline.py init DIR            make an empty data folder
    python outline.py add --data DIR --id ID --view front=FILE --scale front=PX_PER_METRE [--size W,D,H]
    python outline.py draft --data DIR --object ID --lines FILE|-    lay our lines in DIR/draft/<id>.json
    python outline.py read --data DIR [--object ID] [--full]

Standard library only. Binds 127.0.0.1 only. Serves page/ and, under /data/, the pictures and JSON of the data folder.
Results are written to DIR/saved/<object id>.json (the previous version stays next to it as .bak);
sketches to DIR/saved/sketch/<object id>.json with older versions in DIR/saved/history/.
"""
import argparse
import json
import os
import re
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
import outline_data
import outline_draft
import outline_sketch

PAGE = Path(__file__).resolve().parent / 'page'
APP = 'shape-outline'
LIMIT = 5 * 1024 * 1024
TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
         '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}
DATA_TYPES = {'.json', '.jpg', '.jpeg', '.png', '.webp'}
CSP = "default-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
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

    def other_folder(self):
        """Refuses a tab that was loaded from another data folder served earlier at this address.
        No header: a page older than the check."""
        folder = self.headers.get('X-Data-Folder')
        if folder is None or unquote(folder) == str(self.data):
            return False
        self.reply(412, dict(error='another data folder'))
        return True

    def state_path(self, url):
        m = re.fullmatch(r'/api/state/([A-Za-z0-9_-]{1,64})', url)
        return self.data / 'saved' / (m.group(1) + '.json') if m else None

    def get_sketch(self, path):
        if self.other_folder():
            return
        with LOCK:
            try:
                return self.reply(200, outline_sketch.load(path))
            except ValueError:
                return self.reply(500, dict(error='saved file is not valid JSON'))

    def put_sketch(self, path):
        body = self.json_body(outline_sketch.LIMIT)
        if body is None or self.other_folder():       # after the body: unread bytes would cut the answer off
            return
        problem = outline_sketch.problem(body)
        if problem:
            return self.reply(400, dict(error=problem))
        with LOCK:
            try:
                old = outline_sketch.load(path)
                if old.get('rev', 0) != body['base']:
                    return self.reply(409, old)
                doc = outline_sketch.save(path, old, body['doc'], write_atomic)
            except ValueError:
                return self.reply(500, dict(error='saved file is not valid JSON'))
            except OSError as e:
                return self.reply(500, dict(error=str(e)))
        self.reply(200, dict(rev=doc['rev'], updated=doc['updated']))

    def json_body(self, limit):
        """The JSON of a request, or None when the refusal is already sent."""
        if not (self.headers.get('Content-Type') or '').startswith('application/json'):
            self.reply(415, dict(error='json only'))
            return None
        try:
            size = int(self.headers.get('Content-Length', ''))
            if not 0 < size <= limit:
                self.reply(413, dict(error='too large'))
                return None
            body = json.loads(self.rfile.read(size).decode('utf-8'))
        except ValueError:
            body = None
        if body is None:
            self.reply(400, dict(error='bad request'))
        return body

    def do_GET(self):
        if not self.local():
            return self.reply(403, dict(error='foreign host'))
        url = unquote(urlsplit(self.path).path)
        if url == '/api/ping':
            return self.reply(200, dict(app=APP, data=str(self.data)))
        sketch = outline_sketch.path_of(self.data, url)
        if sketch:
            return self.get_sketch(sketch)
        state = self.state_path(url)
        if state:
            if self.other_folder():
                return
            with LOCK:
                if not state.is_file():
                    return self.reply(200, dict(rev=0))
                try:
                    return self.reply(200, json.loads(state.read_text(encoding='utf-8')))
                except ValueError:
                    return self.reply(500, dict(error='saved file is not valid JSON'))
        if url.startswith('/data/'):
            path = inside(self.data, url[6:])
            if path and path.suffix.lower() not in DATA_TYPES:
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
        sketch = outline_sketch.path_of(self.data, urlsplit(self.path).path)
        if sketch:
            return self.put_sketch(sketch)
        state = self.state_path(urlsplit(self.path).path)
        if not state:
            return self.reply(404, dict(error='not found'))
        body = self.json_body(LIMIT)
        if body is None or self.other_folder():
            return
        try:
            base, doc = int(body['base']), body['doc']
            assert isinstance(doc, dict) and isinstance(doc.get('zones'), dict)
        except (ValueError, KeyError, TypeError, AssertionError):
            return self.reply(400, dict(error='bad request'))
        with LOCK:
            try:
                old = json.loads(state.read_text(encoding='utf-8')) if state.is_file() else dict(rev=0)
            except ValueError:
                return self.reply(500, dict(error='saved file is not valid JSON'))
            if old.get('rev', 0) != base:
                return self.reply(409, old)
            for key in ('levels', 'own', 'dropped', 'draftRev'):    # a page opened before these existed
                if key not in doc and key in old:
                    doc[key] = old[key]
            doc['rev'] = base + 1
            doc['updated'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
            try:
                if base:
                    write_atomic(state.with_suffix('.bak'), state.read_text(encoding='utf-8'))
                write_atomic(state, readable(doc) + '\n')
            except OSError as e:
                return self.reply(500, dict(error=str(e)))
        self.reply(200, dict(rev=doc['rev'], updated=doc['updated']))


def readable(doc):
    """Indented JSON with every point on one line."""
    text = json.dumps(doc, ensure_ascii=False, indent=1)
    return re.sub(r'\{\s+("x": [^{}\[\]]*?)\s+\}', lambda m: '{' + re.sub(r'\s*\n\s*', ' ', m.group(1)) + '}', text)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64              # a page asks for many files at once; the default 5 refuses some
    allow_reuse_address = os.name != 'nt'    # on Windows it would let two servers share one port

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):     # a closed tab is no error
            super().handle_error(request, client_address)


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
    if not (data / 'objects.json').is_file():
        sys.exit(f'No objects.json in {data}')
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


def init(data):
    data = Path(data)
    (data / 'img').mkdir(parents=True, exist_ok=True)
    if (data / 'objects.json').exists():
        sys.exit('objects.json is already there')
    write_atomic(data / 'objects.json', '{"objects": []}\n')
    print('Created', data.resolve())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('serve')
    s.add_argument('--data', required=True)
    s.add_argument('--port', type=int, default=8947)
    s.add_argument('--open', action='store_true')
    sub.add_parser('init').add_argument('data')
    n = sub.add_parser('add', help='put a new object into the data folder (never touches saved/)')
    n.add_argument('--data', required=True)
    n.add_argument('--id', required=True)
    n.add_argument('--name')
    n.add_argument('--view', action='append', required=True, metavar='VIEW=FILE', help='front, left, back, right')
    n.add_argument('--scale', action='append', metavar='VIEW=PX_PER_METRE')
    n.add_argument('--ruler', action='append', metavar='VIEW=x1,y1,x2,y2,MM', help='two points and their distance')
    n.add_argument('--origin', action='append', metavar='VIEW=X,Y',
                   help='pixel of the object axis on the ground (default: middle of the bottom edge)')
    n.add_argument('--zone', action='append', metavar='ID;key=value', help='name, tool, views=front+back, pair, drives')
    n.add_argument('--line', action='append', metavar='ID;name=..;color=#rrggbb', help='a line to paint')
    n.add_argument('--no-scale', action='append', metavar='VIEW', help='picture without a true scale: read gives px')
    n.add_argument('--size', metavar='W,D,H', help='mm; start shape for heights and 3D')
    n.add_argument('--form', metavar='FILE', help='JSON with start levels and tubes instead of --size')
    d = sub.add_parser('draft', help='lay our lines before the human corrects them (never touches saved/)')
    d.add_argument('--data', required=True)
    d.add_argument('--object', required=True)
    d.add_argument('--lines', required=True, metavar='FILE|-', help='JSON; replaces the whole draft of the object')
    r = sub.add_parser('read', help='print what was traced')
    r.add_argument('--data', required=True)
    r.add_argument('--object')
    r.add_argument('--full', action='store_true', help='every curve point')
    r.add_argument('--png', metavar='DIR', help='pictures with the brush lines drawn on them (needs Pillow)')
    a = ap.parse_args()
    if a.cmd == 'init':
        init(a.data)
    elif a.cmd == 'add':
        index, text, new = outline_data.add(a)
        write_atomic(index, text)
        print(f'Added {new["id"]}: views {", ".join(v["id"] for v in new["views"])}; '
              f'zones {", ".join(z["id"] for z in new["zones"])}')
    elif a.cmd == 'draft':
        path, new, summary = outline_draft.make(a.data, a.object, a.lines)
        if new:
            write_atomic(path, readable(new) + '\n')
        print(summary)
    elif a.cmd == 'read':
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        print(outline_data.read(a.data, a.object, a.full, a.png))
    else:
        serve(a.data, a.port, a.open)


if __name__ == '__main__':
    main()
