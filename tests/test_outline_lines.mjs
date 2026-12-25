/* Geometry of the brush outline. Run: node --test tests/test_outline_lines.mjs */
import test from 'node:test';
import assert from 'node:assert/strict';

const PAGE = new URL('../plugins/studio/skills/shape-outline/scripts/page/', import.meta.url);
for (const f of ['curve.js', 'sketch/lines.js']) await import(new URL(f, PAGE));
const L = globalThis.Sketch.Lines;

const U = 50;                                   // picture zoomed to 2 screen px per picture px
const pairs = a => Array.from({ length: a.length / 2 }, (_, i) => [a[2 * i], a[2 * i + 1]]);
const flat = pts => pts.flatMap(([x, y]) => [Math.round(x * U), Math.round(y * U)]);
const screen = a => pairs(a).map(([x, y]) => [x / U, y / U]);

function random(seed) { return () => (seed = (seed * 48271) % 2147483647) / 2147483647; }

/* The shape drawn by a shaky hand: `shape(u)` in screen px, u 0..1; samples every `step` px (speed / rate).
   Tremor is a slow wobble plus sample noise; both ends are where the true shape is. */
function hand(shape, length, step = 2.5, seed = 1, wobble = .8, noise = .7) {
  const r = random(seed), n = Math.round(length / step), phase = r() * 7;
  return Array.from({ length: n + 1 }, (_, i) => {
    const [x, y] = shape(i / n), k = i === 0 || i === n ? 0 : 1, w = wobble * Math.sin(2 * Math.PI * i * step / 23 + phase);
    return [x + k * (w + noise * (2 * r() - 1)), y + k * (w * .6 + noise * (2 * r() - 1))];
  });
}

const off = ([x, y], [ax, ay], [bx, by]) => {
  const dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy;
  const t = l ? Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / l)) : 0;
  return Math.hypot(x - ax - dx * t, y - ay - dy * t);
};
const toLine = (p, line) => line.length === 1 ? Math.hypot(p[0] - line[0][0], p[1] - line[0][1])
  : Math.min(...line.slice(1).map((b, i) => off(p, line[i], b)));
/* Densify so that the error is measured along the line, not only at its points. */
const dense = line => line.slice(1).flatMap((b, i) => Array.from({ length: 8 }, (_, k) =>
  [line[i][0] + (b[0] - line[i][0]) * k / 8, line[i][1] + (b[1] - line[i][1]) * k / 8]));
function error(line, truth) {
  const d = dense(line).map(p => toLine(p, truth));
  return { rms: Math.sqrt(d.reduce((s, v) => s + v * v, 0) / d.length), max: Math.max(...d) };
}
const truthOf = (shape, n = 800) => Array.from({ length: n + 1 }, (_, i) => shape(i / n));
const area = l => Math.abs(l.reduce((s, [x, y], i) => { const [u, v] = l[(i + 1) % l.length]; return s + x * v - u * y; }, 0) / 2);
/* Sum of direction changes: a measure of how wavy a line still is. */
const waviness = line => line.slice(2).reduce((s, c, i) => {
  const a = line[i], b = line[i + 1];
  const u = [b[0] - a[0], b[1] - a[1]], v = [c[0] - b[0], c[1] - b[1]];
  return s + Math.abs(Math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]));
}, 0);

const circle = R => u => [200 + R * Math.cos(2 * Math.PI * u), 200 + R * Math.sin(2 * Math.PI * u)];
const straight = u => [20 + 300 * u, 40 + 110 * u];
const sCurve = u => [30 + 320 * u, 200 + 60 * Math.sin(2 * Math.PI * u)];
const square = u => u < .5 ? [50 + 400 * u, 50] : [250, 50 + 400 * (u - .5)];   // one right angle at (250, 50)
const SHAPES = [['circle', circle(80), 503], ['small circle', circle(25), 157], ['straight', straight, 320],
  ['S-curve', sCurve, 500], ['square corner', square, 400]];

test('a shaky hand at 60-120 Hz: level 4 cuts the jitter three times and keeps the shape', () => {
  for (const [name, shape, length] of SHAPES) {
   let drawn = 0, left = 0;                      // jitter summed over the three sample rates
   for (const [step, seed] of [[1.7, 3], [2.5, 11], [3.4, 29]]) {
    const raw = hand(shape, length, step, seed), truth = truthOf(shape), closed = name.includes('circle');
    if (closed) raw.push(raw[0]);
    const { points, corners } = L.smooth(flat(raw), 4, U), out = screen(points);
    const before = error(raw, truth), after = error(out, truth), note = `${name} step ${step}`;
    drawn += before.rms; left += after.rms;
    assert.ok(after.max < 1.5, `${note}: shift ${after.max.toFixed(2)}`);
    for (const p of dense(truth.filter((_, i) => i % 20 === 0))) assert.ok(toLine(p, out) < 1.5, `${note}: shape lost`);
    if (closed) {
      // a 25 px circle loses .4 % to the 4 px chords of the output alone
      const lost = name === 'small circle' ? .02 : .01;
      assert.ok(Math.abs(area(out) / area(truth) - 1) < lost, `${note}: area ${area(out) / area(truth)}`);
      assert.deepEqual(points.slice(0, 2), points.slice(-2));
    } else {
      assert.deepEqual(points.slice(0, 2), flat([raw[0]]), `${note}: start moved`);
      assert.deepEqual(points.slice(-2), flat([raw.at(-1)]), `${note}: end moved`);
    }
    assert.equal(corners.length, name === 'square corner' ? 1 : 0, `${note}: corners ${corners}`);
    if (name === 'square corner') {
      const [x, y] = out[corners[0]];
      assert.ok(Math.hypot(x - 250, y - 50) < 2, `corner at ${x} ${y}`);
    }
    const gaps = out.slice(1).map((p, i) => Math.hypot(p[0] - out[i][0], p[1] - out[i][1]));
    assert.ok(Math.max(...gaps) < 6 && gaps.reduce((a, b) => a + b) / gaps.length > 3, `${note}: density`);
   }
   // the small circle is mostly its own curvature: the wobble (23 px) is near its size
   assert.ok(drawn / left >= (name === 'small circle' ? 2.5 : 3), `${name}: jitter falls ${(drawn / left).toFixed(2)} times`);
  }
});

/* A zoomed-out picture (58 %): a shake of 7 picture px is 4 px on the screen, as sharp over 8 px as a corner. */
test('level 10 takes a coarse shake out of a line and keeps the real corners', () => {
  const unit = 100 / .58, px = a => Math.round(a * 100);
  const shaken = (shape, n) => Array.from({ length: n + 1 }, (_, i) => {
    const [x, y] = shape(i / n), k = i === 0 || i === n ? 0 : 7;
    return [px(x + k * Math.sin(i * 2.1)), px(y + k * Math.cos(i * 1.7))];
  }).flat();
  const bow = u => [370 + 60 * Math.sin(Math.PI * u), 812 + 516 * u];
  for (const n of [50, 100, 200]) {
    const { points, corners } = L.smooth(shaken(bow, n), 10, unit);
    assert.ok(corners.length <= 1, `${n} samples: false corners ${corners}`);
    for (const [x, y] of pairs(points)) {
      const u = (y / 100 - 812) / 516;
      if (u > .05 && u < .95) assert.ok(Math.abs(x / 100 - bow(u)[0]) * .58 < 1.5, `${n} samples: wave at ${u.toFixed(2)}`);
    }
  }
  // The release point shakes as well: it must not turn the last stretch into a little foot.
  const let_go = shaken(u => [369.6 + 60 * Math.sin(Math.PI * u), 811.8 + 516.6 * u], 50);
  let_go.splice(-2, 2, px(369.6 - 6.8), px(1328.4 - 6.9));
  assert.deepEqual(L.smooth(let_go, 10, unit).corners, []);
  for (const turn of [90, 60]) {
    const a = turn * Math.PI / 180;
    const bent = u => u < .5 ? [100 + 600 * u, 100] : [400 + 600 * (u - .5) * Math.cos(a), 100 + 600 * (u - .5) * Math.sin(a)];
    const { points, corners } = L.smooth(shaken(bent, 100), 10, unit);
    const near = corners.map(i => Math.hypot(points[2 * i] / 100 - 400, points[2 * i + 1] / 100 - 100));
    assert.ok(near.length === 1 && near[0] < 8, `${turn} degrees: corners ${corners} off ${near}`);
  }
});

/* "While drawing": the live line runs smooth and drops onto the shaking hand path just before its ends. */
test('settle: the ends of a line smoothed while drawn lose their hook, the middle and the end points stay', () => {
  const clean = x => [x * 100, 10000], raw = [], live = [];
  for (let x = 100; x <= 400; x += 2) raw.push(x * 100, x === 400 ? 10000 : Math.round((100 + 3 * Math.sin(x * 1.05)) * 100));
  for (let x = 100; x <= 400; x += 2) live.push(...(x > 112 && x < 388 ? clean(x) : raw.slice(x - 100, x - 98)));
  const out = L.settle(live, L.smooth(raw, 10, 100).points, 3000);
  const worst = (p, from, to) => Math.max(...pairs(p).filter(([x]) => x >= from * 100 && x <= to * 100).map(([, y]) => Math.abs(y - 10000)));
  assert.ok(worst(live, 388, 400) > 250);
  assert.ok(worst(out, 385, 400) < 120, `hook ${worst(out, 385, 400)}`);
  assert.deepEqual(out.slice(-2), raw.slice(-2));
  assert.deepEqual(out.slice(100, 200), live.slice(100, 200));
  assert.deepEqual(L.settle([0, 0, 100, 0], [], 3000), [0, 0, 100, 0]);
});

test('level 10 is smoother than 4, level 0 is as drawn without duplicates', () => {
  for (const [, shape, length] of SHAPES) {
    const raw = flat(hand(shape, length, 2.5, 7, 1.2, 1));
    const four = screen(L.smooth(raw, 4, U).points), ten = screen(L.smooth(raw, 10, U).points);
    const excess = l => Math.abs(waviness(l) - waviness(truthOf(shape, 100)));   // turning beyond the true shape's
    assert.ok(excess(ten) < excess(four) + .1, `${excess(ten)} ${excess(four)}`);
    assert.ok(error(ten, truthOf(shape)).max < 2);
  }
  const raw = flat(hand(sCurve, 500)), twice = pairs(raw).flatMap(p => [...p, ...p]), copy = twice.slice();
  assert.deepEqual(L.smooth(twice, 0, U).points, raw);
  L.smooth(twice, 4, U);
  assert.deepEqual(twice, copy, 'input changed');
});

test('a closed line has no kink at the joint', () => {
  const raw = hand(circle(80), 503, 2.5, 5);
  raw.push(raw[0]);
  for (const level of [4, 10]) {
    const out = screen(L.smooth(flat(raw), level, U).points).slice(0, -1);
    const turn = i => waviness([out.at(i - 1), out[i % out.length], out[(i + 1) % out.length]]);
    const usual = Math.max(...out.map((_, i) => i).slice(10, -10).map(turn));
    for (const i of [-2, -1, 0, 1, 2]) assert.ok(turn((i + out.length) % out.length) <= usual + .02, `kink at ${i}`);
  }
});

test('one point, two points, repeated points', () => {
  for (const level of [0, 4, 10]) {
    assert.deepEqual(L.smooth([500, 700], level, U), { points: [500, 700], corners: [] });
    assert.deepEqual(L.smooth([500, 700, 500, 700, 500, 700], level, U), { points: [500, 700], corners: [] });
    assert.deepEqual(L.smooth([], level, U), { points: [], corners: [] });
    const two = L.smooth([0, 0, 10000, 0], level, U).points;
    assert.deepEqual([...two.slice(0, 2), ...two.slice(-2)], [0, 0, 10000, 0]);
    assert.ok(two.every((v, i) => i % 2 === 0 || v === 0));
  }
  assert.deepEqual(L.cut([500, 700], [500, 700], 100), []);
  assert.deepEqual(L.cut([500, 700], [5000, 700], 100), [{ points: [500, 700] }]);
  assert.equal(L.redraw([500, 700], [0, 0, 10, 10], 100), null);
  assert.equal(L.closes([500, 700], 100), false);
  assert.equal(L.nodes([500, 700], [], 10).length, 1);
  assert.equal(L.nodes([500, 700, 500, 700, 900, 700], [], 10).length, 2);
  assert.deepEqual(L.rub([500, 700, 900, 700], [], 500, 700, 100, 1).points, [500, 700, 900, 700]);
});

const line = (x0, x1, y = 0, step = 200) => Array.from({ length: Math.abs(x1 - x0) / step + 1 }, (_, i) =>
  [x0 + Math.sign(x1 - x0) * i * step, y]).flat();

test('cut: two pieces with ends at the rim, no crumbs, a miss changes nothing', () => {
  const whole = line(0, 10000), two = L.cut(whole, [5000, -900, 5000, 900], 500);
  assert.equal(two.length, 2);
  assert.deepEqual(two[0].points.slice(0, 2), [0, 0]);
  assert.deepEqual(two[0].points.slice(-2), [4500, 0]);
  assert.deepEqual(two[1].points.slice(0, 2), [5500, 0]);
  assert.deepEqual(two[1].points.slice(-2), [10000, 0]);
  assert.deepEqual(L.cut(whole, [5000, 900], 500), [{ points: whole }]);
  assert.deepEqual(L.cut(whole, [0, 3000, 9000, 3000], 500), [{ points: whole }]);
  assert.equal(L.cut(whole, [600, 0], 500).length, 1, 'a crumb of 100 stays');
  assert.deepEqual(L.cut(whole, [0, 0, 10000, 0], 500), []);
  // a round rim: the eraser beside the line takes a shorter bit
  const beside = L.cut(whole, [5000, 300], 500);
  assert.deepEqual([beside[0].points.at(-2), beside[1].points[0]], [4600, 5400]);
  // a closed line cut once stays one piece
  const ring = flat(truthOf(circle(80), 100));
  const open = L.cut(ring, [200 * U, 280 * U], 10 * U);
  assert.equal(open.length, 1);
  assert.equal(L.cut(ring, [280 * U, 200 * U], 10 * U).length, 1, 'cut at the joint');
});

test('redraw: replace, continue, a separate piece, either direction', () => {
  const old = line(0, 10000), bump = [3000, 100, 4000, 800, 5000, 900, 6000, 800, 7000, -100];
  const back = pairs(bump).reverse().flat();
  const a = L.redraw(old, bump, 300), b = L.redraw(old, back, 300);
  assert.deepEqual(a, b);
  assert.deepEqual(a.slice(0, 2), [0, 0]);
  assert.deepEqual(a.slice(-2), [10000, 0]);
  assert.ok(pairs(a).some(([x, y]) => x === 5000 && y === 900) && !pairs(a).some(([x, y]) => x === 5000 && y === 0));
  assert.ok(pairs(a).every(([x], i, l) => !i || x >= l[i - 1][0]), 'the line runs one way');
  for (const [stroke, ends] of [[[10100, 0, 12000, 500], [0, 0, 12000, 500]], [[12000, 500, 10100, 0], [0, 0, 12000, 500]],
    [[-100, 0, -2000, 500], [-2000, 500, 10000, 0]], [[-2000, 500, -100, 0], [-2000, 500, 10000, 0]]]) {
    const r = L.redraw(old, stroke, 300);
    assert.deepEqual([...r.slice(0, 2), ...r.slice(-2)], ends);
  }
  assert.equal(L.redraw(old, [3000, 2000, 6000, 2000], 300), null);
  assert.equal(L.redraw(old, [5000, 0, 5000, 4000], 300), null, 'a branch from the middle is its own piece');
  // an open ring: its missing part drawn from end to end closes it, a full redraw replaces it
  const arc = flat(truthOf(u => circle(80)(u * .9), 90)), gap = flat(truthOf(u => circle(80)(.9 + u * .1), 10));
  const shut = L.redraw(arc, gap, 6 * U);
  assert.ok(L.closes(shut, 6 * U) && shut.length > arc.length);
  const again = flat(truthOf(u => circle(83)(u * .9), 90));          // 3 screen px off: drawn over it
  assert.ok(L.redraw(arc, again, 12 * U).length < arc.length + 40);
  // on a closed line only the nearer way round is replaced
  const ring = flat(truthOf(circle(80), 100)), dent = flat(truthOf(u => {
    const [x, y] = circle(80 - 20 * Math.sin(Math.PI * u))(.9 + .2 * u);
    return [x, y];
  }, 30));
  const r = L.redraw(ring, dent, 4 * U);
  assert.deepEqual(r.slice(0, 2), r.slice(-2));
  assert.ok(pairs(r).some(([x, y]) => Math.hypot(x - 260 * U, y - 200 * U) < U) && area(screen(r)) > .9 * area(screen(ring)));
});

test('closed: true, the rim of a marked area', () => {
  const drawn = hand(circle(80), 503, 2.5, 5), open = flat(drawn.slice(0, -4)), o = { closed: true };
  const done = L.smooth(open, 4, U, o), out = screen(done.points);
  assert.deepEqual(done.points.slice(0, 2), done.points.slice(-2));
  assert.ok(error(out, truthOf(circle(80))).max < 1.5 && Math.abs(area(out) / area(truthOf(circle(80))) - 1) < .01);
  const ring = out.slice(0, -1), turn = i => waviness([ring.at(i - 1), ring.at(i), ring[(i + 1) % ring.length]]);
  assert.ok(Math.max(turn(0), turn(-1), turn(1)) < .2, 'kink at the joint');
  // the same rim without the repeated point: cut and rub still go round
  const rim = flat(truthOf(circle(80), 100).slice(0, -1));
  const pieces = L.cut(rim, [120 * U, 200 * U], 10 * U, o);
  assert.equal(pieces.length, 1);
  assert.ok(!L.closes(pieces[0].points, 10 * U) && pieces[0].points.length > rim.length - 20);
  assert.equal(L.cut(rim, [280 * U, 199 * U], 10 * U, o).length, 1, 'cut at the joint');
  assert.deepEqual(L.cut(rim, [200 * U, 200 * U], 10 * U, o), [{ points: rim }]);
  const rubbed = L.rub(rim, [], 280 * U, 200 * U, 30 * U, 1, o);
  assert.equal(rubbed.points.length, rim.length);
  assert.notDeepEqual(rubbed.points.slice(0, 2), rim.slice(0, 2), 'the joint is rubbed like any point');
});

const sharpest = a => {
  const l = screen(a), ring = l.slice(0, -1);
  return Math.max(...ring.map((_, i) => waviness([ring.at(i - 1), ring[i], ring[(i + 1) % ring.length]])));
};

test('close: a smooth bridge over a small or a large gap, the start is not doubled', () => {
  for (const part of [.97, .75, .55]) {
    const arc = flat(truthOf(u => circle(80)(u * part), 100)), copy = arc.slice();
    const done = L.close(arc, []);
    assert.deepEqual(done.points.slice(-2), arc.slice(0, 2));
    assert.notDeepEqual(done.points.slice(-4, -2), arc.slice(0, 2));
    assert.ok(sharpest(done.points) < .3, `kink ${sharpest(done.points)} at ${part}`);
    assert.ok(error(screen(done.points), truthOf(circle(80))).max < (part > .7 ? 4 : 15), `bridge of ${part}`);
    assert.deepEqual(L.close(done.points, []), done);
    assert.deepEqual(arc, copy);
  }
  const past = flat(truthOf(u => circle(80)(u * 1.02), 100)), done = L.close(past, []);      // ran past the start
  assert.ok(sharpest(done.points) < .3, `overshoot ${sharpest(done.points)}`);
  assert.deepEqual(L.close([0, 0, 500, 0], []).points, [0, 0, 500, 0]);
});

test('open: at the clicked place, nothing lost; the eraser then treats it as open', () => {
  const ring = flat(truthOf(circle(80), 100)), o = L.open(ring, [25], 120 * U, 200 * U);
  assert.ok(Math.hypot(o.points[0] - 120 * U, o.points[1] - 200 * U) < U);
  const gap = Math.hypot(o.points.at(-2) - o.points[0], o.points.at(-1) - o.points[1]);
  assert.ok(gap > 0 && gap <= 3);
  assert.ok(Math.abs(area(screen(o.points)) / area(screen(ring)) - 1) < .001);
  assert.deepEqual(o.points.slice(2 * o.corners[0], 2 * o.corners[0] + 2), ring.slice(50, 52));
  assert.equal(L.cut(o.points, [280 * U, 200 * U], 10 * U).length, 2);
  const between = L.open(ring.slice(0, -2), [], 500 * U, 201 * U);
  assert.equal(between.points.length, ring.length);
});

test('a closed outline: one gap leaves one piece, two gaps two', () => {
  const ring = flat(truthOf(circle(80), 100)), o = { closed: true };
  for (const at of [[280, 200], [200, 280], [120, 200]])
    assert.equal(L.cut(ring, [at[0] * U, at[1] * U], 10 * U, o).length, 1);
  assert.equal(L.cut(ring, [200 * U, 100 * U, 200 * U, 140 * U], 10 * U, o).length, 1);
  const two = L.cut(ring, [280 * U, 200 * U], 10 * U)[0].points;
  assert.equal(L.cut(two, [120 * U, 200 * U], 10 * U).length, 2);
});

test('join: the nearest ends, whichever way the pieces were drawn', () => {
  const a = line(0, 4000), b = line(6000, 10000), turned = p => pairs(p).reverse().flat();
  for (const [p, q] of [[a, b], [b, a], [a, turned(b)], [turned(a), b]]) {
    const r = L.join(p, q), xs = pairs(r).map(v => v[0]);
    assert.ok(pairs(r).every(([, y]) => y === 0));
    assert.deepEqual([Math.min(xs[0], xs.at(-1)), Math.max(xs[0], xs.at(-1))], [0, 10000]);
    assert.ok(xs.every((x, i) => !i || Math.sign(x - xs[i - 1]) === Math.sign(xs.at(-1) - xs[0])), `${xs}`);
  }
  assert.deepEqual(L.join(a, line(4000, 6000)), line(0, 6000));
  assert.equal(L.join(a, [1, 1]), null);
});

test('closes: the end is back at the start of a line that went somewhere', () => {
  const ring = flat(truthOf(circle(80), 60));
  assert.ok(L.closes(ring.slice(0, -4), 20 * U));
  assert.ok(!L.closes(ring.slice(0, 60), 20 * U));
  assert.ok(!L.closes([0, 0, 100, 0, 200, 0], 1000), 'a tiny dash is not closed');
});

test('rub: only under the brush, ends stay, a flattened corner is forgotten', () => {
  const raw = hand(straight, 320, 3, 9, 1.5, 1), points = flat(raw), [cx, cy] = straight(.5);
  let now = { points, corners: [] };
  for (let i = 0; i < 6; i++) now = L.rub(now.points, now.corners, cx * U, cy * U, 60 * U, .8);
  const truth = truthOf(straight), mid = a => screen(a).filter(p => Math.hypot(p[0] - cx, p[1] - cy) < 25);
  assert.ok(error(mid(now.points), truth).rms < error(mid(points), truth).rms / 2);
  pairs(points).forEach(([x, y], i) => {
    if (Math.hypot(x - cx * U, y - cy * U) >= 60 * U) assert.deepEqual(now.points.slice(2 * i, 2 * i + 2), [x, y]);
  });
  assert.equal(now.points.length, points.length);
  const bent = L.smooth(flat(truthOf(square, 100)), 4, U);
  assert.equal(bent.corners.length, 1);
  assert.deepEqual(L.rub(bent.points, bent.corners, 50 * U, 50 * U, 30 * U, 1).corners, bent.corners);
  let r = bent;
  for (let i = 0; i < 8; i++) r = L.rub(r.points, r.corners, 250 * U, 50 * U, 60 * U, 1);
  assert.deepEqual(r.corners, []);
});

test('nodes: few points, the curve stays within the tolerance, corners kept', () => {
  for (const [name, shape, length] of SHAPES) {
    const raw = hand(shape, length, 2.5, 13);
    if (name.includes('circle')) raw.push(raw[0]);
    const { points, corners } = L.smooth(flat(raw), 4, U), tolerance = 1 * U;
    const list = L.nodes(points, corners, tolerance);
    const curve = globalThis.Curve.sample(list).map(p => [p.x, p.y]);
    for (const p of pairs(points)) assert.ok(toLine(p, curve) <= tolerance + 1e-6, `${name}: ${toLine(p, curve)}`);
    for (const p of curve) assert.ok(toLine(p, pairs(points)) <= 1.5 * tolerance, `${name}: overshoot`);
    assert.ok(list.length <= 20 && list.length < points.length / 6, `${name}: ${list.length} nodes`);
    assert.equal(list.filter(q => q.kind === 'corner').length, corners.length);
  }
});

test('fast enough for 3000 points', () => {
  const raw = flat(hand(u => [200 + 900 * Math.cos(9 * u), 200 + 500 * Math.sin(13 * u)], 7500, 2.5, 2));
  assert.ok(raw.length >= 6000);
  const best = run => Math.min(...Array.from({ length: 7 }, () => { const t = performance.now(); run(); return performance.now() - t; }));
  const done = L.smooth(raw, 4, U);
  const times = { smooth: best(() => L.smooth(raw, 4, U)), ten: best(() => L.smooth(raw, 10, U)),
    cut: best(() => L.cut(raw, [200 * U, 200 * U, 210 * U, 205 * U], 20 * U)),
    rub: best(() => L.rub(done.points, done.corners, done.points[600], done.points[601], 30 * U, .5)) };
  assert.ok(times.smooth < 10 && times.ten < 10 && times.cut < 2 && times.rub < 2, JSON.stringify(times));
});

test('redraw: a line drawn beside another is a new one, one drawn over it still corrects it', () => {
  const R = 14 * U, row = (x0, x1, y) => Array.from({ length: 21 }, (_, i) => [x0 + (x1 - x0) * i / 20, y]).flat().map(Math.round);
  const stitch = row(0, 200 * U, 0);
  for (const gap of [7, 10, 14]) for (const [x0, x1] of [[0, 200], [5, 190], [-4, 260], [40, 150], [200, 0]]) {
    assert.equal(L.redraw(stitch, row(x0 * U, x1 * U, gap * U), R), null, `neighbour ${gap} px, ${x0}..${x1}`);
  }
  const dent = [50, 2, 80, 25, 120, 25, 150, -2].map(v => v * U);
  const fixed = L.redraw(stitch, dent, R);
  assert.ok(Math.max(...fixed.filter((v, i) => i % 2)) > 20 * U, 'the stretch is replaced');
  assert.deepEqual([...fixed.slice(0, 2), ...fixed.slice(-2)], [0, 0, 200 * U, 0]);
  const on = L.redraw(stitch, row(200 * U, 300 * U, 9 * U), R);
  assert.ok(on && on.at(-2) === 300 * U, 'still continued from a loosely met end');
  // closed, redrawn across its start
  const ring = Array.from({ length: 73 }, (_, i) => [100 * U * Math.cos(i * Math.PI / 36), 100 * U * Math.sin(i * Math.PI / 36)]).flat().map(Math.round);
  ring.splice(-2, 2, ring[0], ring[1]);
  const bulge = [-40, -15, 0, 15, 40].flatMap(deg => {
    const r = 100 * U * (Math.abs(deg) === 40 ? 1 : 1.3), a = deg * Math.PI / 180;
    return [Math.round(r * Math.cos(a)), Math.round(r * Math.sin(a))];
  });
  const shut = L.redraw(ring, bulge, R);
  assert.ok(shut && shut[0] === shut.at(-2) && shut[1] === shut.at(-1), 'stays closed');
  assert.ok(Math.max(...shut.filter((v, i) => !(i % 2))) > 120 * U, 'the stretch across the start is replaced');
});
