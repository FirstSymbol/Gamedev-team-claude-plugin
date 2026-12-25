/* The points a line is held by. Run: node --test tests/test_outline_nodes.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';

const PAGE = new URL('../plugins/studio/skills/shape-outline/scripts/page/', import.meta.url);
for (const f of ['curve.js', 'sketch/lines.js', 'sketch/nodes.js']) await import(new URL(f, PAGE));
const { Lines: L, Nodes: N } = globalThis.Sketch;

const U = 100, TOL = .8 * U;                    // one screen px = one picture px
function random(seed) { return () => (seed = (seed * 48271) % 2147483647) / 2147483647; }
/* A shape drawn by a shaky hand, in 1/100 px. */
function hand(shape, n, seed = 1, shake = 1) {
  const r = random(seed);
  return Array.from({ length: n + 1 }, (_, i) => {
    const [x, y] = shape(i / n), k = i && i < n ? shake : 0, w = .8 * Math.sin(i / 3);
    return [Math.round((x + k * (w + 1.4 * r() - .7)) * U), Math.round((y + k * (.6 * w + 1.4 * r() - .7)) * U)];
  }).flat();
}
function away(p, x, y) {
  let best = Infinity;
  for (let i = 0; i + 3 < p.length; i += 2) {
    const dx = p[i + 2] - p[i], dy = p[i + 3] - p[i + 1], l = dx * dx + dy * dy, t = l ? Math.min(1, Math.max(0, ((x - p[i]) * dx + (y - p[i + 1]) * dy) / l)) : 0;
    best = Math.min(best, Math.hypot(x - p[i] - dx * t, y - p[i + 1] - dy * t));
  }
  return best;
}
const apart = (p, q) => Math.max(...[[p, q], [q, p]].map(([a, b]) => { let m = 0; for (let i = 0; i < b.length; i += 2) m = Math.max(m, away(a, b[i], b[i + 1])); return m; }));
const line = (nodes, closed) => N.flatten(nodes, closed).points;

const wave = u => [100 + 700 * u, 300 + 120 * Math.sin(2 * Math.PI * u)];
const circle = u => [400 + 150 * Math.cos(2 * Math.PI * u), 400 + 150 * Math.sin(2 * Math.PI * u)];
/* A finger: up, round the tip, down. */
const finger = u => u < .4 ? [200, 600 - 1000 * u] : u < .6 ? [240 - 40 * Math.cos((u - .4) * 5 * Math.PI), 200 - 40 * Math.sin((u - .4) * 5 * Math.PI)] : [280, 200 + 1000 * (u - .6)];
const square = u => { const s = u * 4 % 4, k = Math.min(3, Math.floor(s)), f = s - k; return [[100 + 300 * f, 100], [400, 100 + 300 * f], [400 - 300 * f, 400], [100, 400 - 300 * f]][k]; };
/* Bends a point of which can be moved without touching the others. */
const long = u => [100 + 1500 * u, 400 + 120 * Math.sin(12 * u)];

function drawn(shape, n, { level = 4, closed = false, seed = 1 } = {}) {
  let raw = hand(shape, n, seed);
  if (closed) raw = [...raw.slice(0, -2), raw[0], raw[1]];
  const s = L.smooth(raw, level, U), nodes = N.renew(s.points, s.corners, [], TOL);
  return { raw, s, nodes, points: line(nodes, closed), closed };
}

test('a hand-drawn line becomes a few points and stays within one screen px', () => {
  for (const [name, shape, n, closed, most] of [['wave', wave, 400, false, 9], ['circle', circle, 380, true, 9], ['finger', finger, 400, false, 14], ['square', square, 500, true, 12]]) {
    const d = drawn(shape, n, { closed }), far = apart(d.s.points, d.points) / U;
    assert.ok(far <= 1, `${name}: ${far.toFixed(2)} px`);
    assert.ok(d.nodes.length <= most && d.nodes.length >= 2, `${name}: ${d.nodes.length} points`);
    const corners = d.nodes.filter(q => q.kind === 'corner').length;
    assert.equal(corners, name === 'square' ? 4 : 0, `${name}: ${corners} corners`);
  }
});

test('smooth points have no kink, more smoothing means no more points', () => {
  for (const q of drawn(wave, 400).nodes.slice(1, -1)) {
    const turn = Math.atan2(q.a[0] * q.b[1] - q.a[1] * q.b[0], -(q.a[0] * q.b[0] + q.a[1] * q.b[1]));
    assert.ok(Math.abs(turn) < .03, `turn ${turn}`);
  }
  assert.ok(drawn(wave, 400, { level: 9 }).nodes.length <= drawn(wave, 400, { level: 1 }).nodes.length);
});

test('3000 raw samples: fast', () => {
  const raw = hand(u => [200 + 1500 * u, 500 + 200 * Math.sin(14 * u) + 60 * Math.sin(41 * u)], 3000);
  L.smooth(raw, 4, U);
  const t = performance.now(), s = L.smooth(raw, 4, U), nodes = N.renew(s.points, s.corners, [], TOL), took = performance.now() - t;
  assert.ok(took < 100, `${took.toFixed(0)} ms`);
  assert.ok(nodes.length < 40, `${nodes.length} points`);
  const m = performance.now();
  for (let i = 0; i < 60; i++) N.flatten(N.move(nodes, false, new Set([5]), i * 10, i * 10), false);
  assert.ok((performance.now() - m) / 60 < 8, 'a drag step');
});

test('moving, adding, turning and removing one point changes only its neighbourhood', () => {
  const { nodes, points } = drawn(long, 900), i = 4, q = nodes[i];
  assert.ok(nodes.length > 8);
  const far = p => { const out = []; for (let k = 0; k < p.length; k += 2) if (p[k] < nodes[i - 2].x || p[k] > nodes[i + 2].x) out.push(p[k], p[k + 1]); return out; };
  const moved = N.move(nodes, false, new Set([i]), 3000, 2000);
  assert.deepEqual([moved[i].x, moved[i].y], [q.x + 3000, q.y + 2000]);
  assert.deepEqual(far(line(moved)), far(points));
  assert.deepEqual(far(line(N.turn(nodes, i))), far(points));
  const added = N.insert(nodes, false, (nodes[i].x + nodes[i + 1].x) / 2, (nodes[i].y + nodes[i + 1].y) / 2);
  assert.equal(added.nodes.length, nodes.length + 1);
  assert.ok(apart(line(added.nodes), points) < 15, 'adding a point keeps the shape');
  assert.ok(apart(line(N.remove(added.nodes, false, new Set([added.index]))), points) < 40, 'taking it away brings the old shape back');
  assert.deepEqual(far(line(N.remove(nodes, false, new Set([i])))), far(points));
  assert.equal(N.remove(nodes.slice(0, 2), false, new Set([0])), null);
});

test('handles: the other side turns along at a smooth point, not at a corner, not alone', () => {
  const nodes = [{ x: 0, y: 0 }, { x: 10000, y: 0 }, { x: 20000, y: 0 }], p = N.pull(nodes, false, 1, 'b', 0, 5000)[1];
  assert.deepEqual(p.b, [0, 5000]);
  assert.ok(p.a[1] < -3000 && Math.abs(p.a[0]) < 2);
  assert.equal(N.pull(nodes, false, 1, 'b', 0, 5000, true)[1].kind, 'corner');
  const c = N.pull(N.turn(nodes, 1), false, 1, 'b', 0, 5000)[1];
  assert.ok(Math.abs(c.a[0] + 3333) < 2 && c.a[1] === 0);
});

/* The hand-made edits every tool must respect. */
function edited() {
  let { nodes } = drawn(long, 900);
  nodes = N.move(nodes, false, new Set([1]), 0, 4000);
  nodes = N.turn(nodes, nodes.length - 2);
  return { nodes, closed: false, ...N.flatten(nodes, false) };
}
const has = (nodes, q) => nodes.some(p => p.x === q.x && p.y === q.y && p.kind === q.kind && !!p.hand === !!q.hand && p.b?.join() === q.b?.join() && p.a?.join() === q.a?.join());
const marks = (points, old) => { const at = new Set(old.corners.map(i => old.points[2 * i] + ',' + old.points[2 * i + 1])); return Array.from({ length: points.length / 2 }, (_, i) => i).filter(i => at.has(points[2 * i] + ',' + points[2 * i + 1])); };

test('redraw, rub, cut, close, open and join keep the points put by hand elsewhere', () => {
  const old = edited(), first = old.nodes[1], last = old.nodes.at(-2), mid = old.points.length / 4 | 0;
  assert.ok(first.hand && last.hand && last.kind === 'corner');
  const [ax, ay] = old.points.slice(2 * mid), [bx, by] = old.points.slice(2 * mid + 80);
  const stroke = Array.from({ length: 41 }, (_, i) => [ax + (bx - ax) * i / 40, ay + (by - ay) * i / 40 - 4000 * Math.sin(Math.PI * i / 40)].map(Math.round));
  for (const s of [stroke.flat(), stroke.toReversed().flat()]) {
    const path = L.redraw(old.points, s, 14 * U), nodes = N.renew(path, marks(path, old), [old], TOL);
    assert.ok(has(nodes, first) && has(nodes, last), 'redraw');
    assert.ok(apart(line(nodes), path) <= U * 1.05, 'redraw keeps to what was drawn: ' + apart(line(nodes), path));
    assert.ok(nodes.length < old.nodes.length + 8);
  }
  const rubbed = L.rub(old.points, old.corners, ax, ay, 40 * U, 1), smooth = N.renew(rubbed.points, rubbed.corners, [old], TOL);
  assert.ok(has(smooth, first) && has(smooth, last), 'rub');
  const pieces = L.cut(old.points, [ax, ay], 20 * U).map(q => N.renew(q.points, marks(q.points, old), [old], TOL));
  assert.equal(pieces.length, 2);
  assert.ok(has(pieces[0], first) && has(pieces[1], last), 'cut');
  const joined = L.join(...pieces.map(q => line(q))), one = N.renew(joined, marks(joined, old), pieces.map(nodes => ({ nodes, closed: false })), TOL);
  assert.ok(has(one, first) && has(one, last), 'join');
  const shut = L.close(old.points, old.corners), ring = N.renew(shut.points, shut.corners, [old], TOL);
  assert.ok(has(ring, first) && has(ring, last), 'close');
  const flat = N.flatten(ring, true), open = L.open(flat.points, flat.corners, ax, ay), again = N.renew(open.points, open.corners, [{ nodes: ring, closed: true }], TOL);
  assert.ok(has(again, first) && has(again, last), 'open');
  assert.ok(apart(line(again), flat.points) <= U, 'opening moves nothing');
});

test('nothing changed: the same nodes come back, whichever kind they are', () => {
  const old = edited();
  assert.deepEqual(N.renew(old.points, old.corners, [old], TOL), old.nodes);
  const own = [{ x: 0, y: 0 }, { x: 9000, y: 3000 }, { x: 15000, y: -2000, kind: 'corner' }, { x: 26000, y: 1000 }, { x: 30000, y: 9000 }];
  for (const closed of [false, true]) {
    const f = N.flatten(own, closed);
    assert.deepEqual(N.renew(f.points, f.corners, [{ nodes: own, closed }], TOL), own);
  }
});

test('the slider leaves points put by hand and what is between two of them', () => {
  const old = edited(), nodes = N.move(old.nodes, false, new Set([2]), 0, 2500), f = N.flatten(nodes, false);
  const part = all => { const g = N.flatten(all, false), [i, j] = [1, 2].map(k => all.findIndex(p => p.x === nodes[k].x && p.y === nodes[k].y)); return g.points.slice(2 * g.at[i], 2 * g.at[j]); };
  for (const level of [0, 2, 9]) {
    const now = N.resmooth(f.points, nodes, false, level, U, TOL);
    for (const q of nodes.filter(p => p.hand)) assert.ok(now.some(p => p.x === q.x && p.y === q.y && p.hand), `level ${level}`);
    assert.ok(apart(part(now), part(nodes)) < 3);
  }
  const one = [{ x: 0, y: 0, hand: true }, { x: 9000, y: 3000, hand: true }, { x: 15000, y: -2000, hand: true }], p = N.flatten(one, false);
  assert.ok(apart(line(N.resmooth(p.points, one, false, 10, U, TOL)), p.points) < 3);
});

test('a line of the points page is exactly the same line here and back', () => {
  const list = [{ x: 10, y: 20 }, { x: 60.5, y: 33.3 }, { x: 120, y: 15, kind: 'corner' }, { x: 180, y: 80 }, { x: 140, y: 160 }];
  for (const points of [list, [...list, { ...list[0] }]]) {
    const { nodes, closed } = N.fromPoints(points), old = globalThis.Curve.sample(points).flatMap(q => [q.x * 100, q.y * 100]);
    assert.equal(closed, points.length > 5);
    // Every place the old page drew through lies on the line (its chords cut the bends, so only this way round).
    for (let i = 0; i < old.length; i += 2) assert.ok(away(line(nodes, closed), old[i], old[i + 1]) < 5);
    const back = N.toPoints(nodes, closed);
    assert.ok(apart(globalThis.Curve.sample(back).flatMap(q => [q.x * 100, q.y * 100]), old) < 2);
    assert.equal(back.length, points.length);
  }
});

test('a brush stroke saved before there were points stays within half a picture px', () => {
  for (const [shape, closed] of [[wave, false], [finger, false], [circle, true], [square, true]]) {
    const { s } = drawn(shape, 400, { closed }), st = { points: s.points, corners: s.corners, ...closed && { closed } }, g = N.of(st);
    assert.ok(apart(g.points, s.points) <= 50, String(apart(g.points, s.points)));
    assert.equal(g.closed, closed);
    assert.equal(g, N.of(st));
    assert.ok(apart(globalThis.Curve.sample(N.toPoints(g.nodes, g.closed)).flatMap(q => [q.x * 100, q.y * 100]), g.points) < 40);
  }
});
