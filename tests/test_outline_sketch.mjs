/* Unit tests of the sketch screen's logic. Run: node --test tests/test_outline_sketch.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';

const PAGE = new URL('../plugins/studio/skills/shape-outline/scripts/page/', import.meta.url);
for (const f of ['curve.js', 'sketch/brushes.js', 'sketch/keys.js', 'sketch/store.js', 'sketch/input.js']) await import(new URL(f, PAGE));
const { Brushes: B, Keys: K, Store } = globalThis.Sketch;

let number = 0;
const stroke = (points = [[10, 10], [20, 10]], more = {}) => ({ id: 's' + ++number, tool: 'ink', color: '#000000', width: 4,
  opacity: 1, layer: 'l1', part: null, points: points.flat().map(v => Math.round(v * 100)), press: points.map(() => 255), ...more });
const ids = (store, view = 'front') => store.strokes(view).map(s => s.id);

/* Collects the closed loops of a path as point lists. */
class Path {
  loops = [];
  moveTo(x, y) { this.loops.push([[x, y]]); }
  lineTo(x, y) { this.loops.at(-1).push([x, y]); }
  closePath() {}
  arc(x, y, r, a, b, back) {
    this.loops.pop();
    this.loops.push(Array.from({ length: 24 }, (_, i) => {
      const t = (back ? -1 : 1) * 2 * Math.PI * i / 24;
      return [x + r * Math.cos(t), y + r * Math.sin(t)];
    }));
  }
}
const area = l => l.reduce((s, [x, y], i) => { const [u, v] = l[(i + 1) % l.length]; return s + x * v - u * y; }, 0) / 2;
const winding = (loops, x, y) => loops.reduce((w, l) => w + l.reduce((s, [ax, ay], i) => {
  const [bx, by] = l[(i + 1) % l.length], side = (bx - ax) * (y - ay) - (x - ax) * (by - ay);
  return s + (ay <= y && by > y && side > 0 ? 1 : by <= y && ay > y && side < 0 ? -1 : 0);
}, 0), 0);

test('a stroke outline has no holes: straight, sharp turn, tight loop, changing pressure', () => {
  const loop = Array.from({ length: 40 }, (_, i) => [50 + 6 * Math.cos(i / 4), 50 + 6 * Math.sin(i / 4)]);
  for (const [points, width] of [[[[10, 10], [60, 10]], 8], [[[10, 10], [60, 10], [12, 14]], 10], [loop, 9], [loop, 2]]) {
    const st = stroke(points, { width, press: points.map((_, i) => 60 + (i * 53) % 196) });
    const s = B.samples(st), path = new Path();
    B.ribbon(path, s);
    assert.ok(path.loops.every(l => area(l) < 1e-9), 'a piece turns the other way');
    for (let i = 0; i < s.x.length; i++) for (const k of [0, .45, .8]) for (let a = 0; a < 6; a++) {
      assert.notEqual(winding(path.loops, s.x[i] + k * s.r[i] * Math.cos(a), s.y[i] + k * s.r[i] * Math.sin(a)), 0,
        `hole at sample ${i} of ${points.length} points`);
    }
  }
});

test('a dot, equal points and a stroke cut in pieces', () => {
  const dot = new Path();
  B.ribbon(dot, B.samples(stroke([[5, 5]])));
  assert.equal(dot.loops.length, 1);
  B.ribbon(new Path(), B.samples(stroke([[5, 5], [5, 5], [5, 5]])));
  const st = stroke([[0, 0], [10, 3], [18, 14], [30, 15], [44, 2]]);
  const all = B.samples(st), a = B.samples(st, 0, 2), b = B.samples(st, 2, 4);
  assert.deepEqual([...a.x, ...b.x.slice(1)], all.x);
  // Shading fed in pieces puts the same dabs as at once.
  const put = list => (x, y, r) => list.push([x, y, r].map(v => v.toFixed(6)).join());
  const one = [], two = [], state = {};
  B.dabs(all, {}, put(one));
  B.dabs(a, state, put(two));
  B.dabs(b, state, put(two));
  assert.ok(one.length > 20);
  assert.deepEqual(two, one);
});

test('pressure, tilt, bounds and touching', () => {
  assert.ok(B.curve('soft', .3) > .3 && B.curve('hard', .3) < .3 && B.curve('normal', .3) === .3);
  assert.equal(B.curve('hard', 1), 1);
  assert.ok(B.radius('ink', 10, 1) > B.radius('ink', 10, .2));
  assert.equal(B.radius('marker', 10, .1), 5);
  assert.equal(B.radius('pencil', 10, 1, 45), B.radius('pencil', 10, 1, 0));
  assert.ok(B.radius('pencil', 10, 1, 75) > 3 * B.radius('pencil', 10, 1, 0));
  const st = stroke([[10, 10], [60, 10], [60, 60]]), s = B.samples(st), b = B.bounds(st);
  s.x.forEach((x, i) => assert.ok(x - s.r[i] >= b[0] && s.y[i] - s.r[i] >= b[1] && x + s.r[i] <= b[2] && s.y[i] + s.r[i] <= b[3]));
  assert.ok(B.touches(st, 35, 13, 2) && !B.touches(st, 35, 20, 2) && !B.touches(st, 200, 10, 2));
});

test('keys: physical, Russian layout, held keys, a tablet without codes', () => {
  const key = (code, more = {}) => K.find({ code, key: '', keyCode: 0, ...more })?.id;
  assert.equal(key('KeyZ', { key: 'я', ctrlKey: true }), 'undo');
  assert.equal(key('KeyZ', { ctrlKey: true, shiftKey: true }), 'redo');
  assert.equal(key('KeyZ'), 'holdZoom');
  assert.equal(key('KeyR'), 'holdRotate');
  assert.equal(key('KeyR', { shiftKey: true }), 'upright');
  assert.equal(key('KeyR', { ctrlKey: true }), undefined);          // reload stays the browser's
  assert.equal(key('Digit1', { altKey: true }), 'view1');
  assert.equal(key('Digit7', { key: '?', shiftKey: true }), 'help');
  assert.equal(key('', { keyCode: 219 }), 'smaller');
  assert.equal(key('', { keyCode: 90, ctrlKey: true }), 'undo');
  assert.equal(K.label('Ctrl+Shift+KeyZ'), 'Ctrl+Shift+Z');
  assert.equal(K.label('Space', { Space: 'Пробел' }), 'Пробел');
  const all = K.ACTIONS.flatMap(a => a.keys);
  assert.equal(new Set(all).size, all.length, 'two actions on one key');
});

/* ---------- store ---------- */

function fakeServer() {
  const s = { file: { rev: 0 }, up: true, old: false, puts: 0 };
  const copy = v => JSON.parse(JSON.stringify(v));
  s.transport = {
    get: async () => { if (!s.up) throw new Error('down'); return s.old ? { status: 404 } : { status: 200, body: copy(s.file) }; },
    put: async parts => {
      if (!s.up) throw new Error('down');
      if (s.old) return { status: 404 };
      const { base, doc } = JSON.parse(parts.join(''));
      s.puts++;
      if (base !== s.file.rev) return { status: 409, body: copy(s.file) };
      s.file = { ...doc, rev: base + 1 };
      return { status: 200, body: { rev: base + 1 } };
    },
  };
  return s;
}
function fakeLocal() {
  const db = { records: [] };
  let window = 0;
  db.open = () => {
    const key = ++window;
    return {
      read: async () => JSON.parse(JSON.stringify(db.records)),
      write: async r => { db.records = [...db.records.filter(q => q.key !== key), JSON.parse(JSON.stringify({ ...r, key }))]; },
      drop: async list => { db.records = db.records.filter(q => q.key !== key && !list.some(r => r.key === q.key)); },
    };
  };
  return db;
}
async function page(srv, db, on) {
  const store = new Store({ object: 'box', transport: srv.transport, local: db?.open() ?? null, on,
    delays: { local: 1e6, server: 1e6, retry: 1e6 } });
  await store.open();
  return store;
}
const quit = (...stores) => { for (const s of stores) { clearTimeout(s.timer); clearTimeout(s.localTimer); } };
const onServer = (s, view = 'front') => (s.file.views?.[view] ?? []).map(q => q.id);

test('undo and redo: 300 steps, views, a sweep, the order of strokes', async () => {
  const store = await page(fakeServer()), all = [];
  for (let i = 0; i < 300; i++) { all.push(stroke()); store.add(i % 2 ? 'front' : 'left', all.at(-1)); }
  const before = ids(store);
  const step = store.sweep('front');
  store.take(step, [before[3], before[1]]);
  store.take(step, [before[2], before[2], 'nothing']);
  store.end(step);
  store.end(store.sweep('front'));                                   // touched nothing: no step
  assert.deepEqual(ids(store), before.filter((_, i) => ![1, 2, 3].includes(i)));
  assert.equal(store.next(false), 'front');
  store.undo();
  assert.deepEqual(ids(store), before);
  store.redo();
  assert.equal(ids(store).length, 147);
  let n = 0;
  while (store.undo()) n++;
  assert.equal(n, 301);
  assert.equal(ids(store).length + ids(store, 'left').length, 0);
  while (store.redo());
  assert.deepEqual(ids(store), before.filter((_, i) => ![1, 2, 3].includes(i)));
  assert.equal(store.undo(), 'front');
  store.add('left', stroke());
  assert.equal(store.redo(), null);
  quit(store);
});

test('saving, reload, and an edit made while a save is on its way', async () => {
  const srv = fakeServer(), a = await page(srv);
  a.add('front', stroke());
  const saving = a.save();
  a.add('front', stroke());
  await saving;
  await a.save();
  assert.deepEqual(onServer(srv), ids(a));
  const b = await page(srv);
  assert.deepEqual(ids(b), ids(a));
  const puts = srv.puts;
  await b.save();
  assert.equal(srv.puts, puts, 'nothing new, but saved again');
  quit(a, b);
});

test('conflict: strokes of both windows stay, removals of both count, undo still works', async () => {
  const srv = fakeServer(), a = await page(srv);
  for (let i = 0; i < 4; i++) a.add('front', stroke());
  await a.save();
  const b = await page(srv), [s0, s1, s2, s3] = ids(a);
  a.add('front', stroke()); a.add('left', stroke());
  let step = a.sweep('front'); a.take(step, [s0]); a.end(step);
  const mine = ids(a).at(-1);
  b.add('front', stroke());
  step = b.sweep('front'); b.take(step, [s3]); b.end(step);
  const other = ids(b).at(-1);
  await a.save();
  await b.save();
  assert.deepEqual(onServer(srv).sort(), [s1, s2, mine, other].sort());
  assert.equal(onServer(srv, 'left').length, 1);
  assert.deepEqual(ids(b).sort(), onServer(srv).sort());
  b.undo();
  await b.save();
  assert.ok(onServer(srv).includes(s3) && onServer(srv).includes(mine));
  quit(a, b);
});

test('the saved file vanished while the page was open: the drawing is written again', async () => {
  const srv = fakeServer(), a = await page(srv);
  a.add('front', stroke()); a.add('left', stroke());
  await a.save();
  srv.file = { rev: 0 };
  a.add('front', stroke());
  await a.save();
  assert.equal(ids(a).length, 2);
  assert.deepEqual([onServer(srv).length, onServer(srv, 'left').length], [2, 1]);
  quit(a);
});

test('no server: the browser keeps the work, the next page brings it back, nothing twice', async () => {
  const srv = fakeServer(), db = fakeLocal(), a = await page(srv, db);
  for (let i = 0; i < 3; i++) a.add('front', stroke());
  await a.save();
  assert.equal(db.records.length, 0);
  const kept = ids(a);
  srv.up = false;
  a.add('front', stroke());
  const step = a.sweep('front'); a.take(step, [kept[0]]); a.end(step);
  await a.keep();
  await a.save();
  assert.equal(a.kind, 'local');
  const b = await page(srv, db);                                     // crash, opened again, still no server
  assert.deepEqual(ids(b), [ids(a).at(-1)]);
  b.add('front', stroke());
  await b.keep();
  srv.up = true;
  await b.save();
  assert.equal(b.kind, 'saved');
  assert.deepEqual(onServer(srv).sort(), [kept[1], kept[2], ids(a).at(-1), ids(b).at(-1)].sort());
  assert.equal(db.records.length, 0);
  await a.save();                                                    // the first window wakes up
  assert.equal(new Set(onServer(srv)).size, onServer(srv).length);
  assert.equal(onServer(srv).length, 4);
  quit(a, b);
});

test('a program older than the page: work stays local; no storage at all is said aloud', async () => {
  const srv = fakeServer(), db = fakeLocal();
  srv.old = true;
  const a = await page(srv, db);
  a.add('front', stroke());
  await a.keep();
  await a.save();
  assert.equal(a.kind, 'old');
  const b = await page(srv, db);
  assert.deepEqual(ids(b), ids(a));
  srv.up = false;
  const c = await page(srv, null);
  c.add('front', stroke());
  await c.save();
  assert.equal(c.kind, 'unsaved');
  assert.equal(c.kept, false);
  quit(a, b, c);
});

test('a recovered stroke erased while there is no server stays erased', async () => {
  const srv = fakeServer(), db = fakeLocal(), a = await page(srv, db);
  srv.up = false;
  a.add('front', stroke());
  a.add('front', stroke());
  await a.keep();
  const [gone, stays] = ids(a);
  const b = await page(srv, db);                                     // opened again, the program is still stopped
  const step = b.sweep('front'); b.take(step, [gone]); b.end(step);
  await b.keep();
  const c = await page(srv, db);
  assert.deepEqual(ids(c), [stays]);
  srv.up = true;
  await c.save();
  assert.deepEqual(onServer(srv), [stays]);
  assert.equal(db.records.length, 0);
  assert.equal(c.delta().count, 0);
  quit(a, b, c);
});

/* Just enough of indexedDB for Sketch.database: one store, requests answered on the next tick. */
function fakeIndexedDB() {
  const rows = new Map();
  const request = value => { const q = {}; setImmediate(() => { q.result = value(); q.onsuccess(); }); return q; };
  const store = {
    getAll: () => request(() => structuredClone([...rows.values()])),
    get: key => request(() => structuredClone(rows.get(key))),
    put: row => request(() => { rows.set(row.key, structuredClone(row)); }),
    delete: key => request(() => { rows.delete(key); }),
  };
  return { rows, open: () => request(() => ({ transaction: () => ({ objectStore: () => store }) })) };
}

test('work kept while the data folder was unknown comes back and moves under its name', async () => {
  const srv = fakeServer(), rows = () => [...globalThis.indexedDB.rows.values()];
  globalThis.indexedDB = fakeIndexedDB();
  const open = async folder => {
    const local = await globalThis.Sketch.database(folder, 'box', 'w' + ++number);
    const store = new Store({ object: 'box', transport: srv.transport, local, delays: { local: 1e6, server: 1e6, retry: 1e6 } });
    await store.open();
    return store;
  };
  srv.up = false;
  const a = await open('');
  a.add('front', stroke());
  await a.keep();
  const b = await open('D:/data');
  assert.deepEqual(ids(b), ids(a));
  assert.ok(rows().some(r => r.folder === 'D:/data' && r.add.front.length === 1));
  srv.up = true;
  await b.save();
  assert.deepEqual(onServer(srv), ids(a));
  await new Promise(done => setTimeout(done, 30));
  assert.equal(rows().length, 0);
  delete globalThis.indexedDB;
  quit(a, b);
});

/* ---------- smoothing ---------- */

const drawn = (level, points, ms = 8) => {
  const s = new globalThis.Sketch.Stabiliser(level), out = [];
  points.forEach(([x, y], i) => out.push(...s.add(x, y, .5, 0, i * ms)));
  return [...out, ...s.flush()];
};

test('smoothing keeps circles their size, corners in place, and ends at the pen', () => {
  const circle = Array.from({ length: 80 }, (_, i) => [200 + 100 * Math.cos(i / 79 * 6.28), 200 + 100 * Math.sin(i / 79 * 6.28)]);
  for (const q of drawn(10, circle)) assert.ok(Math.abs(Math.hypot(q.x - 200, q.y - 200) - 100) < 2, `radius at ${q.x},${q.y}`);
  const corner = [...Array.from({ length: 6 }, (_, i) => [i * 30, 0]), ...Array.from({ length: 5 }, (_, i) => [150, (i + 1) * 30])];
  const out = drawn(2, corner);
  assert.ok(Math.min(...out.map(q => Math.hypot(q.x - 150, q.y))) < 2.5, 'the corner is cut');
  assert.deepEqual([out.at(-1).x, out.at(-1).y], [150, 150]);
  const shaky = Array.from({ length: 101 }, (_, i) => [i * 3, i % 2 ? 2 : -2]);
  assert.ok(Math.max(...drawn(5, shaky).filter(q => q.x > 30 && q.x < 270).map(q => Math.abs(q.y))) < .7, 'the shake stays');
  const still = new globalThis.Sketch.Stabiliser(10);
  still.add(0, 0, .5, 0, 0);
  still.add(100, 0, .5, 0, 10);
  assert.ok(still.go(20).every(q => q.x < 75) && still.go(400).at(-1).x === 100, 'a resting pen is caught up with');
});
