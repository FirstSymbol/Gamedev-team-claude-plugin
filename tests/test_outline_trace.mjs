/* Pressing on a line that is not chosen: its points, the line between them, and drawing close by.
   Run: node --test tests/test_outline_trace.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';

const PAGE = new URL('../plugins/studio/skills/shape-outline/scripts/page/', import.meta.url);
for (const f of ['curve.js', 'sketch/brushes.js', 'sketch/input.js', 'sketch/lines.js', 'sketch/nodes.js', 'sketch/trace.js']) await import(new URL(f, PAGE));
const { Nodes: N, Trace } = globalThis.Sketch;

/* A screen where one css px is one picture px, with one line through points `gap` px apart. */
function screen(tool, { gap = 100, chosen = 'edge', count = 6 } = {}) {
  const nodes = Array.from({ length: count }, (_, i) => ({ x: (100 + gap * i) * 100, y: 30000 }));
  let list = [{ id: 'old', tool: 'line', line: 'edge', smooth: 0, unit: 100, nodes, ...N.flatten(nodes, false) }];
  const lines = { edge: { id: 'edge', name: 'edge', kind: 'line', count: 'many', color: '#0f0' }, fold: { id: 'fold', name: 'fold', kind: 'line', count: 'many', color: '#00f' } };
  const said = [], host = {
    engine: { cam: { s: 1 }, unit: 1, layers: [{ id: 'l1' }], toPicture: (x, y) => [x, y], toScreen: (x, y) => [x, y], askLines() {} },
    settings: { tool, smooth: 0, when: 'after', lineWidth: 3 }, view: () => 'front', line: () => lines[chosen], choose: id => { chosen = id; }, name: id => id,
    side: () => 0, update() {}, say: what => said.push(what),
    store: () => ({ strokes: () => list, change: (_, [{ remove, add = [] }]) => { list = [...list.filter(s => !remove.includes(s.id)), ...add]; } }),
  };
  const trace = new Trace(host);
  return { trace, said, lines: () => list, drag(a, b) {
    trace.over(...a);
    trace.begin(...a, 0, false);
    for (let i = 1; i <= 10; i++) trace.move(a[0] + (b[0] - a[0]) * i / 10, a[1] + (b[1] - a[1]) * i / 10, i);
    trace.finish(false);
  } };
}
const at = (s, x, y) => s.nodes.some(q => Math.hypot(q.x / 100 - x, q.y / 100 - y) < 1);

for (const tool of ['line', 'points']) {
  test(`${tool}: a point of a line that is not chosen is dragged, also when pressed a little beside`, () => {
    for (const off of [0, 6, 8.5]) {
      const s = screen(tool);
      s.drag([300, 300 + off], [310, 260 + off]);
      assert.equal(s.lines().length, 1, `off ${off}`);
      assert.equal(s.lines()[0].nodes.length, 6);
      assert.ok(at(s.lines()[0], 310, 260), `off ${off}`);
      assert.equal(s.trace.selected, s.lines()[0].id);
    }
  });
}

test('by points: dragging between two points bends the line and begins no other', () => {
  const s = screen('points');
  s.drag([350, 300], [355, 250]);
  assert.equal(s.lines().length, 1);
  assert.equal(s.lines()[0].nodes.length, 7);
  assert.ok(at(s.lines()[0], 355, 250));
  assert.equal(s.trace.pen, null);
});

test('by points: beside the line, and on it with another colour, a new line begins', () => {
  for (const [chosen, y] of [['edge', 330], ['fold', 300]]) {
    const s = screen('points', { chosen });
    s.drag([350, y], [380, y + 30]);
    assert.ok(s.trace.pen);
    assert.equal(s.lines()[0].id, 'old');
  }
});

test('brush: pressed between two points it redraws, however close together they are', () => {
  for (const gap of [100, 13]) {
    const s = screen('line', { gap, count: 30 }), x = 100 + gap * 10.5;
    s.trace.over(x, 300);
    s.trace.begin(x, 300, 0, false);
    for (let i = 1; i <= 60; i++) s.trace.move(x + 2 * i, 300 - 30 * Math.sin(Math.PI * i / 60), i);
    s.trace.finish(false);
    assert.deepEqual(s.said, ['fixed'], `gap ${gap}`);
    assert.equal(s.lines().length, 1);
  }
});

test('brush: another colour begins 8 px beside a point as a line of its own', () => {
  const s = screen('line', { chosen: 'fold' });
  s.drag([300, 308], [360, 380]);
  assert.equal(s.lines().length, 2);
  assert.equal(s.lines()[0].id, 'old');
  assert.equal(s.lines()[1].line, 'fold');
});
