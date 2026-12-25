/* Lines of the former screen "by points" become lines of the sketch. Run: node --test tests/test_outline_old.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';

const PAGE = new URL('../plugins/studio/skills/shape-outline/scripts/page/', import.meta.url);
globalThis.window = globalThis;
for (const f of ['curve.js', 'sketch/store.js', 'sketch/lines.js', 'sketch/nodes.js', 'sketch/old.js']) await import(new URL(f, PAGE));
const { Sketch, Curve } = globalThis;

const at = (x, y, kind) => ({ x, y, ...kind && { kind } });
const EDGE = [at(100, 100), at(150.5, 220.3), at(120, 300, 'corner'), at(260.7, 340), at(300, 200)];
const RING = [at(400, 100, 'corner'), at(500, 120), at(480, 260), at(390, 240), at(400, 100, 'corner')];
const q = (zone, points, more) => ({ zone, view: 'front', points, kind: 'line', color: '#2ecc71', width: 3, ...more });
const store = () => {
  const s = new Sketch.Store({ object: 'o', transport: null });
  s.changed = () => {};                // nothing is saved here
  return s;
};
const px = st => Array.from({ length: st.points.length / 2 }, (_, i) => [st.points[2 * i] / 100, st.points[2 * i + 1] / 100]);
function gap(a, b) {
  let most = 0;
  for (const [x, y] of a) {
    let best = Infinity;
    for (let i = 1; i < b.length; i++) {
      const [x0, y0] = b[i - 1], dx = b[i][0] - x0, dy = b[i][1] - y0, l = dx * dx + dy * dy, t = l ? Math.min(1, Math.max(0, ((x - x0) * dx + (y - y0) * dy) / l)) : 0;
      best = Math.min(best, Math.hypot(x - x0 - dx * t, y - y0 - dy * t));
    }
    most = Math.max(most, best);
  }
  return most;
}
/* The old curve itself, 60 steps a piece; the old page drew it in 4-24 straight chords. */
function drawn(p) {
  const out = [];
  for (let i = 0; i < p.length - 1; i++) {
    const a = p[i], b = p[i + 1];
    const c = Curve.handle(i && a.kind !== 'corner' ? p[i - 1] : Curve.mirror(a, b), a, b);
    const d = Curve.handle(i + 2 < p.length && b.kind !== 'corner' ? p[i + 2] : Curve.mirror(b, a), b, a);
    for (let s = 0; s <= 60; s++) {
      const u = s / 60, v = 1 - u, at = k => v * v * v * a[k] + 3 * v * v * u * c[k] + 3 * v * u * u * d[k] + u * u * u * b[k];
      out.push([at('x'), at('y')]);
    }
  }
  return out;
}

test('nothing is lost or moved, corners and rings stay', () => {
  const s = store(), list = [q('edge', EDGE), q('ring', RING), q('patch', RING.slice(0, 4), { kind: 'area' }),
    q('width', [at(10, 20), at(110, 30)], { kind: 'measure', depth: 120 })];
  Sketch.takeOld(s, list);
  const [edge, ring, patch, width] = s.strokes('front');
  assert.equal(s.strokes('front').length, 4);
  for (const [st, points] of [[edge, EDGE], [ring, RING]]) {
    const off = Math.max(gap(px(st), drawn(points)), gap(drawn(points), px(st)));
    assert.ok(off < .1, `off by ${off} px`);
  }
  assert.equal(edge.nodes.length, 5);
  assert.ok(ring.closed && ring.nodes.length === 4 && !edge.closed);
  assert.ok(patch.closed && patch.kind === 'area');
  assert.deepEqual(width.points, [1000, 2000, 11000, 3000]);
  assert.equal(width.depth, 120);
  assert.equal(s.done.length, 0, 'taking over is no step to undo');
});

test('a line is taken once: deleted or changed here it does not come back, a new one is added', () => {
  const s = store(), list = [q('edge', EDGE)];
  Sketch.takeOld(s, list);
  Sketch.takeOld(s, list);
  assert.equal(s.strokes('front').length, 1);
  s.change('front', [{ view: 'front', remove: [s.strokes('front')[0].id] }]);
  Sketch.takeOld(s, list);
  assert.equal(s.strokes('front').length, 0);
  // Also after a reload, when only the saved document is left.
  const again = store();
  again.doc = JSON.parse(JSON.stringify(s.doc));
  Sketch.takeOld(again, [...list, q('edge', RING)]);
  assert.equal(again.strokes('front').length, 1);
  assert.ok(again.strokes('front')[0].closed);
});

test('an untouched proposal follows its new version, a changed one stays', () => {
  const s = store(), moved = EDGE.map(p => ({ ...p, x: p.x + 5 }));
  Sketch.takeOld(s, [q('edge', EDGE, { draft: 'd1' })]);
  assert.equal(s.strokes('front')[0].draft, 'd1');
  Sketch.takeOld(s, [q('edge', moved, { draft: 'd1' })]);
  assert.deepEqual(s.strokes('front').map(st => st.nodes[0].x), [10500]);
  const [old] = s.strokes('front'), { draft, ...rest } = old;
  s.change('front', [{ view: 'front', remove: [old.id], add: [{ ...rest, ours: draft, id: 'mine' }] }]);
  Sketch.takeOld(s, [q('edge', EDGE, { draft: 'd1' })]);
  assert.deepEqual(s.strokes('front').map(st => st.id), ['mine']);
  Sketch.takeOld(s, [q('seam', EDGE, { draft: 'd2' })]);
  Sketch.takeOld(s, []);
  assert.deepEqual(s.strokes('front').map(st => st.id), ['mine'], 'a withdrawn proposal goes');
});

test('back to points for the heights, and the keys Python counts too', () => {
  const s = store();
  Sketch.takeOld(s, [q('edge', EDGE), q('width', [at(10, 20), at(110, 30)], { kind: 'measure', depth: 7 })]);
  const out = Sketch.asOld(s);
  assert.deepEqual(out.edge.front[0].points, EDGE.map(p => ({ x: p.x, y: p.y, kind: p.kind ?? 'smooth' })));
  assert.deepEqual(out.width.front, [{ points: [at(10, 20), at(110, 30)], depth: 7 }]);
  // The same numbers stand in tests/test_outline_read_lines.py.
  const k = store();
  Sketch.takeOld(k, [q('edge', EDGE), q('edge', EDGE, { draft: 'd1' })]);
  assert.deepEqual(k.doc.taken, KEYS);
});
const KEYS = ['97d9ebe5', '58a200db'];
