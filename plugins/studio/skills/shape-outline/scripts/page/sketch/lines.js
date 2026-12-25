'use strict';
/* Geometry of the brush outline: pure functions, no DOM. Every path is a flat [x, y, ...] array in 1/100 picture px
   and is never changed in place. `unit` = 1/100 px per screen px at drawing time. A closed line ends where it starts:
   to close a stroke, append its first point before smooth(). `{closed: true}` (rim of a marked area) says the path
   goes round even if its last point is not the first one. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};

const SIGMA = 3;            // screen px of smoothing window (Gaussian sigma) per level
const STEP = 4;                  // screen px between output points
const SHORT = 8, LONG = 22;      // screen px: arms over which the turn of a corner is measured
const CALM = 7;                  // screen px each way averaged away before a turn counts as a corner
const TURN = 48 * Math.PI / 180; // a corner turns at least this much over the short arm,
const HELD = .6;                 // and that is most of its turn over the long one (a bend keeps on turning)

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const dist = (ax, ay, bx, by) => Math.hypot(bx - ax, by - ay);

/* Flat array -> {x, y} without repeated points. */
function clean(path) {
  const x = [], y = [];
  for (let i = 0; i + 1 < path.length; i += 2) {
    if (x.length && x.at(-1) === path[i] && y.at(-1) === path[i + 1]) continue;
    x.push(path[i]); y.push(path[i + 1]);
  }
  return { x, y };
}

const flat = p => p.x.flatMap((v, i) => [Math.round(v) || 0, Math.round(p.y[i]) || 0]);       // no -0

function lengths(p) {
  const s = [0];
  for (let i = 1; i < p.x.length; i++) s.push(s[i - 1] + dist(p.x[i - 1], p.y[i - 1], p.x[i], p.y[i]));
  return s;
}

/* Evenly spaced points along p, both ends included. */
function resample(p, step) {
  const s = lengths(p), total = s.at(-1);
  if (!total) return { x: p.x.slice(0, 1), y: p.y.slice(0, 1) };
  const n = Math.max(1, Math.round(total / step)), x = [], y = [];
  for (let k = 0, i = 0; k <= n; k++) {
    const at = total * k / n;
    while (i < s.length - 2 && s[i + 1] < at) i++;
    const u = s[i + 1] > s[i] ? clamp((at - s[i]) / (s[i + 1] - s[i]), 0, 1) : 0;
    x.push(p.x[i] + (p.x[i + 1] - p.x[i]) * u);
    y.push(p.y[i] + (p.y[i + 1] - p.y[i]) * u);
  }
  return { x, y };
}

/* Weighted fit of a + b*t + c*t^2 (a parabola keeps curved lines from shrinking), value at t = `at`. */
function fit(ts, vs, ws, at) {
  let s0 = 0, s1 = 0, s2 = 0, s3 = 0, s4 = 0, v0 = 0, v1 = 0, v2 = 0;
  for (let i = 0; i < ts.length; i++) {
    const t = ts[i], w = ws[i], tt = t * t, wv = w * vs[i];
    s0 += w; s1 += w * t; s2 += w * tt; s3 += w * tt * t; s4 += w * tt * tt;
    v0 += wv; v1 += wv * t; v2 += wv * tt;
  }
  const A = s2 * s4 - s3 * s3, B = s2 * s3 - s1 * s4, C = s1 * s3 - s2 * s2, det = s0 * A + s1 * B + s2 * C;
  if (ts.length > 2 && Math.abs(det) > 1e-9 * s0 * s2 * s4) {
    const D = s0 * s4 - s2 * s2, E = s1 * s2 - s0 * s3, F = s0 * s2 - s1 * s1;
    return (v0 * A + v1 * B + v2 * C + at * (v0 * B + v1 * D + v2 * E) + at * at * (v0 * C + v1 * E + v2 * F)) / det;
  }
  const d = s0 * s2 - s1 * s1;
  return d > 1e-9 * s0 * s2 ? (v0 * s2 - v1 * s1 + at * (v1 * s0 - v0 * s1)) / d : v0 / s0;
}

/* Smooths evenly spaced points (spacing h). Open: the ends stay; loop: no ends, point n follows point n-1. */
function relax(p, h, sigma, loop) {
  const n = p.x.length, last = n - 1;
  sigma = Math.min(sigma, (loop ? n / 16 : last / 6) * h);
  if (n < 4 || sigma < h / 2) return { x: p.x.slice(), y: p.y.slice() };
  const q = sigma / h, reach = Math.min(Math.ceil(3 * q), loop ? (n - 1) >> 1 : last);
  const g = [];
  for (let k = 0; k <= 2 * reach; k++) g.push(Math.exp(-((k / q) ** 2) / 2));
  const x = [], y = [];
  for (let i = 0; i < n; i++) {
    // near an end the window stays put inside the line and the fitted curve is read off at the point
    const c = loop ? i : clamp(i, Math.round(Math.min(q, last / 2)), Math.round(Math.max(last - q, last / 2)));
    const ts = [], xs = [], ys = [], ws = [];
    for (let k = -reach; k <= reach; k++) {
      let j = c + k;
      if (loop) j = (j + n) % n;
      else if (j < 0 || j > last) continue;
      ts.push(k / q); xs.push(p.x[j] - p.x[i]); ys.push(p.y[j] - p.y[i]); ws.push(g[Math.abs(k)]);
    }
    x.push(p.x[i] + fit(ts, xs, ws, (i - c) / q));
    y.push(p.y[i] + fit(ts, ys, ws, (i - c) / q));
  }
  if (!loop) for (const [end, v, o] of [[0, x, p.x], [0, y, p.y], [last, x, p.x], [last, y, p.y]]) {
    const off = o[end] - v[end];
    for (let i = 0; i < n; i++) v[i] += off * Math.exp(-((Math.abs(i - end) / q) ** 2));
  }
  return { x, y };
}

/* Direction and centre of the best straight line through points from..to (indices may wrap). */
function axis(p, from, to) {
  const n = p.x.length, at = i => ((i % n) + n) % n;
  let cx = 0, cy = 0, xx = 0, xy = 0, yy = 0;
  const m = to - from + 1;
  for (let i = from; i <= to; i++) { cx += p.x[at(i)] / m; cy += p.y[at(i)] / m; }
  for (let i = from; i <= to; i++) {
    const dx = p.x[at(i)] - cx, dy = p.y[at(i)] - cy;
    xx += dx * dx; xy += dx * dy; yy += dy * dy;
  }
  const a = Math.atan2(2 * xy, xx - yy) / 2;
  return { x: cx, y: cy, dx: Math.cos(a), dy: Math.sin(a) };
}

/* Sharp corners of evenly spaced points: [{i, x, y}], the place where the two straight runs meet. */
function findCorners(p, h, unit, loop) {
  const n = p.x.length, at = i => ((i % n) + n) % n;
  const arm = Math.max(1, Math.round(SHORT * unit / h)), far = Math.max(arm + 1, Math.round(LONG * unit / h));
  if (n < 2 * arm + 1) return [];
  const average = blur => {
    const out = { x: [], y: [] };
    for (let i = 0; i < n; i++) {
      let x = 0, y = 0, sum = 0;
      const half = loop ? blur : Math.min(blur, i, n - 1 - i);
      for (let k = -half; k <= half; k++) { x += p.x[at(i + k)]; y += p.y[at(i + k)]; sum++; }
      out.x.push(x / sum); out.y.push(y / sum);
    }
    return out;
  };
  const soft = average(Math.max(1, Math.round(2 * unit / h)));
  const turn = (q, i, len) => {
    const a = loop ? at(i - len) : Math.max(0, i - len), b = loop ? at(i + len) : Math.min(n - 1, i + len);
    const ux = q.x[i] - q.x[a], uy = q.y[i] - q.y[a];
    const vx = q.x[b] - q.x[i], vy = q.y[b] - q.y[i];
    return Math.abs(Math.atan2(ux * vy - uy * vx, ux * vx + uy * vy));
  };
  // A shaking hand turns as sharply as a corner over a short arm, but not once the shake is averaged out.
  const calm = average(Math.max(1, Math.round(CALM * unit / h)));
  const found = [];
  // Closer to an open end there is too little line to tell a corner from the shake of the hand as it lets go.
  const tip = 2 * arm;
  for (let i = loop ? 0 : tip; i < (loop ? n : n - tip); i++) {
    const t = turn(soft, i, arm);
    if (t >= TURN && t >= HELD * turn(soft, i, far) && turn(calm, i, far) >= TURN) found.push({ i, t });
  }
  const taken = [];
  for (const c of found.sort((a, b) => b.t - a.t)) {
    const gap = d => loop ? Math.min(d, n - d) : d;
    if (taken.every(o => gap(Math.abs(o.i - c.i)) > 1.5 * arm)) taken.push(c);
  }
  taken.sort((a, b) => a.i - b.i);
  const skip = Math.max(1, Math.round(4 * unit / h));
  return taken.map(({ i }, k) => {
    let before = far, after = far;
    if (taken.length > 1) {
      before = Math.min(far, at(i - taken.at(k - 1).i) - skip);
      after = Math.min(far, at(taken[(k + 1) % taken.length].i - i) - skip);
    }
    if (!loop) { before = Math.min(before, i); after = Math.min(after, n - 1 - i); }
    const here = { i, x: p.x[i], y: p.y[i] };
    if (before <= skip || after <= skip) return here;
    const a = axis(p, i - before, i - skip), b = axis(p, i + skip, i + after);
    const cross = a.dx * b.dy - a.dy * b.dx;
    if (Math.abs(cross) < .2) return here;
    const t = ((b.x - a.x) * b.dy - (b.y - a.y) * b.dx) / cross, x = a.x + a.dx * t, y = a.y + a.dy * t;
    return dist(x, y, here.x, here.y) <= 6 * unit ? { i, x, y } : here;
  });
}

const isLoop = (p, gap) => p.x.length > 3 && dist(p.x[0], p.y[0], p.x.at(-1), p.y.at(-1)) <= gap;

/* The path with its first point repeated at the end. */
function shut(path) {
  const n = path.length;
  return n < 4 || (path[0] === path[n - 2] && path[1] === path[n - 1]) ? path : [...path, path[0], path[1]];
}

function smooth(raw, level, unit, { closed = false } = {}) {
  const p = clean(closed ? shut(raw) : raw), s = p.x.length > 1 ? lengths(p) : [0], total = s.at(-1);
  if (total < SHORT * unit) return { points: flat(p), corners: [] };
  const sigma = SIGMA * clamp(level, 0, 10) * unit, loop = closed ? p.x.length > 2 : isLoop(p, unit / 2) && total > 6 * SHORT * unit;
  const h = Math.max(clamp(sigma / 6, 2 * unit, 3 * unit), total / 6000);
  const even = resample(p, h), step = total / (even.x.length - 1 || 1);
  if (loop) { even.x.pop(); even.y.pop(); }
  const corners = findCorners(even, step, unit, loop);

  if (!(level > 0)) {
    const marks = corners.map(c => {
      let best = 0;
      for (let i = 1; i < p.x.length; i++)
        if (dist(p.x[i], p.y[i], c.x, c.y) < dist(p.x[best], p.y[best], c.x, c.y)) best = i;
      return best;
    });
    return { points: flat(p), corners: [...new Set(marks)].sort((a, b) => a - b) };
  }

  const out = { x: [], y: [] }, marks = [];
  const push = (q, from) => { for (let i = from; i < q.x.length; i++) { out.x.push(q.x[i]); out.y.push(q.y[i]); } };
  if (loop && !corners.length) {
    const ring = relax(even, step, sigma, true);
    ring.x.push(ring.x[0]); ring.y.push(ring.y[0]);
    push(resample(ring, STEP * unit), 0);
  } else {
    const n = even.x.length;
    const ends = loop ? [...corners, { ...corners[0], i: corners[0].i + n }]
      : [{ i: 0, x: p.x[0], y: p.y[0] }, ...corners, { i: n - 1, x: p.x.at(-1), y: p.y.at(-1) }];
    for (let k = 1; k < ends.length; k++) {
      const a = ends[k - 1], b = ends[k], seg = { x: [a.x], y: [a.y] };
      for (let i = a.i + 1; i < b.i; i++) {
        const x = even.x[i % n], y = even.y[i % n];
        if (dist(x, y, a.x, a.y) < 2 * unit || dist(x, y, b.x, b.y) < 2 * unit) continue;
        seg.x.push(x); seg.y.push(y);
      }
      seg.x.push(b.x); seg.y.push(b.y);
      const fine = resample(seg, h), len = lengths(seg).at(-1);
      const done = relax(fine, len / (fine.x.length - 1 || 1), sigma, false);
      push(resample(done, STEP * unit), k > 1 ? 1 : 0);
      if (k < ends.length - 1) marks.push(out.x.length - 1);
    }
    if (loop) marks.unshift(0);
  }
  return { points: flat(out), corners: marks };
}

/* The «smooth» brush: what is under the round brush moves towards the smooth line, less towards the rim. */
function rub(points, corners, x, y, radius, strength, { closed = false } = {}) {
  const whole = closed ? shut(points) : points;
  if (whole !== points) {
    const done = rub(whole, corners, x, y, radius, strength);
    return { points: done.points.slice(0, -2), corners: done.corners };
  }
  const p = { x: [], y: [] };
  for (let i = 0; i + 1 < points.length; i += 2) { p.x.push(points[i]); p.y.push(points[i + 1]); }
  const out = points.slice(), n = p.x.length;
  if (n < 3 || !(radius > 0) || !(strength > 0)) return { points: out, corners: corners.slice() };
  const loop = n > 3 && p.x[0] === p.x[n - 1] && p.y[0] === p.y[n - 1], m = loop ? n - 1 : n;
  const s = lengths(p), total = s[n - 1], sigma = Math.min(radius / 2, total / 6);
  const pos = j => loop ? s[((j % m) + m) % m] + Math.floor(j / m) * total : s[j];
  const moved = [];
  for (let i = loop ? 0 : 1; i < (loop ? m : n - 1); i++) {
    const d = dist(p.x[i], p.y[i], x, y);
    if (d >= radius) continue;
    // near an end of an open line the window stays inside the line, as in smooth()
    const c = loop ? s[i] : clamp(s[i], Math.min(sigma, total / 2), Math.max(total - sigma, total / 2));
    let lo = i, hi = i;
    while ((loop ? i - lo < m >> 1 : lo > 0) && pos(lo - 1) >= c - 3 * sigma) lo--;
    while ((loop ? hi - i < (m - 1) >> 1 : hi < n - 1) && pos(hi + 1) <= c + 3 * sigma) hi++;
    const ts = [], xs = [], ys = [], ws = [], every = Math.max(1, Math.ceil((hi - lo) / 80));
    for (let j = lo; j <= hi; j += every) {
      const k = ((j % m) + m) % m, t = (pos(j) - c) / sigma;
      // a point stands for the stretch of line around it, so uneven spacing does not weigh in
      const span = Math.max(1, pos(loop ? j + 1 : Math.min(j + 1, n - 1)) - pos(loop ? j - 1 : Math.max(j - 1, 0)));
      ts.push(t); xs.push(p.x[k] - p.x[i]); ys.push(p.y[k] - p.y[i]); ws.push(Math.exp(-t * t / 2) * span);
    }
    const w = clamp(strength, 0, 1) * (1 - (d / radius) ** 2) ** 2, at = (s[i] - c) / sigma;
    const nx = Math.round(p.x[i] + w * fit(ts, xs, ws, at)), ny = Math.round(p.y[i] + w * fit(ts, ys, ws, at));
    out[2 * i] = nx; out[2 * i + 1] = ny;
    if (loop && i === 0) { out[2 * m] = nx; out[2 * m + 1] = ny; }
    moved.push(i);
  }
  // a corner that has been rubbed flat is no corner any more
  const turn = i => {
    const arm = dir => {
      let j = i;
      while ((loop ? Math.abs(j - i) < m >> 1 : j + dir >= 0 && j + dir < n) && Math.abs(pos(j) - pos(i)) < radius / 3) j += dir;
      return ((j % m) + m) % m;
    };
    const a = arm(-1), b = arm(1);
    const ux = out[2 * i] - out[2 * a], uy = out[2 * i + 1] - out[2 * a + 1];
    const vx = out[2 * b] - out[2 * i], vy = out[2 * b + 1] - out[2 * i + 1];
    return Math.abs(Math.atan2(ux * vy - uy * vx, ux * vx + uy * vy));
  };
  return { points: out, corners: corners.filter(i => !moved.includes(i) || turn(i) >= TURN * .75) };
}

/* A line smoothed while it was drawn falls back onto the shaking hand near its ends, where the window runs out: within
   `reach` of an end its points move onto `better` (the same hand path smoothed as a whole), fading out by twice that. */
function settle(points, better, reach) {
  if (points.length < 4 || better.length < 4 || !(reach > 0)) return points.slice();
  const run = path => {
    const p = { x: [], y: [] };
    for (let i = 0; i + 1 < path.length; i += 2) { p.x.push(path[i]); p.y.push(path[i + 1]); }
    const s = lengths(p);
    return { ...p, s, total: s.at(-1) };
  };
  const p = run(points), b = run(better);
  return p.x.flatMap((x, i) => {
    const y = p.y[i], head = p.s[i] < p.total - p.s[i], from = head ? p.s[i] : p.total - p.s[i];
    const w = clamp(2 - from / reach, 0, 1);
    if (!w) return [x, y];
    let near = Infinity, nx = x, ny = y;
    for (let j = 1; j < b.x.length; j++) {
      // only the same end of the other line: a line that comes back past itself must not catch on it
      if ((head ? b.s[j - 1] : b.total - b.s[j]) > 3 * reach) continue;
      const ax = b.x[j - 1], ay = b.y[j - 1], dx = b.x[j] - ax, dy = b.y[j] - ay, l = dx * dx + dy * dy;
      const t = l ? clamp(((x - ax) * dx + (y - ay) * dy) / l, 0, 1) : 0, d = Math.hypot(x - ax - dx * t, y - ay - dy * t);
      if (d < near) { near = d; nx = ax + dx * t; ny = ay + dy * t; }
    }
    return [Math.round(x + w * (nx - x)) || 0, Math.round(y + w * (ny - y)) || 0];
  });
}

/* Distance from (x, y) to the segment a-b. */
function off(x, y, ax, ay, bx, by) {
  const dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy;
  const t = l ? clamp(((x - ax) * dx + (y - ay) * dy) / l, 0, 1) : 0;
  return Math.hypot(x - ax - dx * t, y - ay - dy * t);
}

/* The part [from, to] of segment a-b (0..1) within `radius` of the eraser's segment c-d, or null. */
function covered(ax, ay, bx, by, cx, cy, dx, dy, radius) {
  const d = t => off(ax + (bx - ax) * t, ay + (by - ay) * t, cx, cy, dx, dy);
  let lo = 0, hi = 1;                        // the distance to a segment is convex along another one
  for (let k = 0; k < 40; k++) {
    const u = lo + (hi - lo) / 3, v = hi - (hi - lo) / 3;
    if (d(u) < d(v)) hi = v; else lo = u;
  }
  const mid = (lo + hi) / 2;
  if (d(mid) >= radius) return null;
  const rim = end => {
    if (d(end) < radius) return end;
    let inside = mid, outside = end;
    for (let k = 0; k < 30; k++) {
      const t = (inside + outside) / 2;
      if (d(t) < radius) inside = t; else outside = t;
    }
    return outside;
  };
  return [rim(0), rim(1)];
}

function cut(points, path, radius, { closed = false } = {}) {
  const whole = closed ? shut(points) : points;
  if (whole !== points) {
    const pieces = cut(whole, path, radius), same = pieces.length === 1 && pieces[0].points.join() === whole.join();
    return same ? [{ points: points.slice() }] : pieces;
  }
  const n = points.length / 2, rubber = path.length > 2 ? path : [...path, ...path];
  const boxes = [];
  for (let k = 0; k + 3 < rubber.length; k += 2) {
    const [cx, cy, dx, dy] = rubber.slice(k, k + 4);
    boxes.push([cx, cy, dx, dy, Math.min(cx, dx) - radius, Math.min(cy, dy) - radius,
      Math.max(cx, dx) + radius, Math.max(cy, dy) + radius]);
  }
  if (n === 1) {
    const hit = boxes.some(([cx, cy, dx, dy]) => off(points[0], points[1], cx, cy, dx, dy) < radius);
    return hit ? [] : [{ points: points.slice() }];
  }
  const pieces = [];
  let run = null, touched = false;
  const end = () => { if (run) pieces.push(run); run = null; };
  for (let i = 0; i < n - 1; i++) {
    const ax = points[2 * i], ay = points[2 * i + 1], bx = points[2 * i + 2], by = points[2 * i + 3];
    const gone = [];
    for (const [cx, cy, dx, dy, x0, y0, x1, y1] of boxes) {
      if (Math.max(ax, bx) < x0 || Math.min(ax, bx) > x1 || Math.max(ay, by) < y0 || Math.min(ay, by) > y1) continue;
      const part = covered(ax, ay, bx, by, cx, cy, dx, dy, radius);
      if (part) gone.push(part);
    }
    gone.sort((a, b) => a[0] - b[0]);
    if (gone.length) touched = true;
    const at = t => [Math.round(ax + (bx - ax) * t), Math.round(ay + (by - ay) * t)];
    let from = 0;
    const keep = to => {
      if (to - from <= 1e-6) return;
      run = run ?? [...at(from)];
      const [x, y] = at(to);
      if (x !== run.at(-2) || y !== run.at(-1)) run.push(x, y);
    };
    for (const [a, b] of gone) {
      if (a > from) keep(a);
      if (b > from) { end(); from = b; }
    }
    if (from < 1) keep(1);
  }
  end();
  if (!touched) return [{ points: points.slice() }];
  // a closed line cut elsewhere stays whole across its joint
  const x = points[0], y = points[1];
  if (pieces.length > 1 && x === points[2 * n - 2] && y === points[2 * n - 1]) {
    const first = pieces[0], last = pieces.at(-1);
    if (first[0] === x && first[1] === y && last.at(-2) === x && last.at(-1) === y) {
      pieces[0] = [...last, ...first.slice(2)];
      pieces.pop();
    }
  }
  return pieces.filter(q => q.length > 3 && lengths(clean(q)).at(-1) >= radius).map(q => ({ points: q }));
}

/* Nearest place of the line to (x, y): {d, at: length along the line, x, y}. */
function nearest(p, s, x, y) {
  let best = { d: Infinity };
  for (let i = 0; i < p.x.length - 1; i++) {
    const dx = p.x[i + 1] - p.x[i], dy = p.y[i + 1] - p.y[i], l = dx * dx + dy * dy;
    const t = l ? clamp(((x - p.x[i]) * dx + (y - p.y[i]) * dy) / l, 0, 1) : 0;
    const qx = p.x[i] + dx * t, qy = p.y[i] + dy * t, d = Math.hypot(x - qx, y - qy);
    if (d < best.d) best = { d, at: s[i] + Math.sqrt(l) * t, x: qx, y: qy };
  }
  return best;
}

/* The points of the line strictly between two lengths, with the exact places at both. */
function stretch(p, s, from, to) {
  const at = v => {
    let i = 0;
    while (i < s.length - 2 && s[i + 1] < v) i++;
    const u = s[i + 1] > s[i] ? clamp((v - s[i]) / (s[i + 1] - s[i]), 0, 1) : 0;
    return [p.x[i] + (p.x[i + 1] - p.x[i]) * u, p.y[i] + (p.y[i + 1] - p.y[i]) * u];
  };
  const out = [at(from)];
  for (let i = 0; i < s.length; i++) if (s[i] > from && s[i] < to) out.push([p.x[i], p.y[i]]);
  out.push(at(to));
  return out;
}

/* reach: so near counts as "at the line's end". To replace a stretch, a stroke must start and end ON the line. */
const ON = .4;

function redraw(points, stroke, reach) {
  const p = clean(points), q = clean(stroke);
  if (p.x.length < 2 || q.x.length < 2) return null;
  const s = lengths(p), total = s.at(-1), sq = lengths(q), len = sq.at(-1);
  const loop = isLoop(p, 0), last = q.x.length - 1, fade = Math.max(1, Math.min(2 * reach, len / 2));
  let a = nearest(p, s, q.x[0], q.y[0]), b = nearest(p, s, q.x[last], q.y[last]);
  const nearA = a.d <= reach, nearB = b.d <= reach, on = reach * ON;
  // most of the line has the stroke beside it
  const alongside = () => {
    let n = 0;
    for (let k = 0; k <= 40; k++) {
      const [x, y] = stretch(p, s, total * k / 40, total * k / 40)[0];
      if (nearest(q, sq, x, y).d <= reach) n++;
    }
    return n > 20;
  };
  // a neighbour: it runs along most of the line and does not touch the end it is by
  const beside = h => h.d > on && total > 3 * reach && alongside();
  // the stroke with its ends moved onto the given places, the shift fading along it
  const bent = (from, to) => q.x.map((x, i) => {
    const wa = from ? Math.max(0, 1 - sq[i] / fade) : 0, wb = to ? Math.max(0, 1 - (len - sq[i]) / fade) : 0;
    return [x + (from ? (from.x - q.x[0]) * wa : 0) + (to ? (to.x - q.x[last]) * wb : 0),
      q.y[i] + (from ? (from.y - q.y[0]) * wa : 0) + (to ? (to.y - q.y[last]) * wb : 0)];
  });
  const join = (...parts) => {
    const all = parts.flat().map(([x, y]) => [Math.round(x), Math.round(y)]);
    return all.filter((v, i) => !i || v[0] !== all[i - 1][0] || v[1] !== all[i - 1][1]).flat();
  };
  const atEnd = h => loop ? 0 : h.at <= reach ? -1 : h.at >= total - reach ? 1 : 0;

  if (nearA && nearB) {
    // from one end to the other across the small gap between them: the stroke closes the line
    const gx = p.x[0], gy = p.y[0], hx = p.x.at(-1), hy = p.y.at(-1), gap = dist(gx, gy, hx, hy);
    if (atEnd(a) * atEnd(b) === -1 && gap < .4 * total &&
        q.x.every((x, i) => dist(x, q.y[i], (gx + hx) / 2, (gy + hy) / 2) <= .75 * gap + reach)) {
      const head = { x: gx, y: gy }, tail = { x: hx, y: hy };
      const way = atEnd(a) === 1 ? bent(tail, head) : bent(head, tail).reverse();
      return join(stretch(p, s, 0, total), way);
    }
    if (a.d > on || b.d > on) return null;          // drawn next to the line: another line
    let mid = bent(a, b);
    if (a.at > b.at) { mid.reverse(); [a, b] = [b, a]; }
    if (!loop) return join(stretch(p, s, 0, a.at), mid, stretch(p, s, b.at, total));
    // on a closed line the stroke replaces whichever of the two ways round it runs nearer to
    let half = 0;
    while (half < last && sq[half] < len / 2) half++;
    const m = nearest(p, s, q.x[half], q.y[half]);
    if (m.at >= a.at && m.at <= b.at) {
      const out = join(stretch(p, s, b.at, total), stretch(p, s, 0, a.at), mid);
      return out.concat(out[0], out[1]);
    }
    const out = join(stretch(p, s, a.at, b.at), mid.reverse());
    return out.concat(out[0], out[1]);
  }
  if (nearA && atEnd(a) && !beside(a)) {
    return atEnd(a) > 0 ? join(stretch(p, s, 0, a.at), bent(a, null))
      : join(bent(a, null).reverse(), stretch(p, s, a.at, total));
  }
  if (nearB && atEnd(b) && !beside(b)) {
    return atEnd(b) > 0 ? join(stretch(p, s, 0, b.at), bent(null, b).reverse())
      : join(bent(null, b), stretch(p, s, b.at, total));
  }
  return null;
}

/* Which way the line is heading at its end, judged over its last stretch. */
function heading(p, s) {
  const n = p.x.length, back = Math.min(s.at(-1) / 8, 1500);
  const chord = long => {
    let i = n - 2;
    while (i > 0 && s.at(-1) - s[i] < long) i--;
    return Math.atan2(p.y[n - 1] - p.y[i], p.x[n - 1] - p.x[i]);
  };
  // a chord lags behind a bending line by half its turn: two lengths of chord make that up
  const near = chord(back / 2), lag = Math.atan2(Math.sin(near - chord(back)), Math.cos(near - chord(back)));
  const a = near + clamp(lag, -.3, .3);
  return [Math.cos(a), Math.sin(a)];
}

/* The way from the end of `a` to the start of `b` that leaves and arrives along them. Both are {x, y}; `a` loses
   the few points with which the hand had run past the start of `b`. Returns the points in between. */
function bridge(a, b) {
  const back = p => ({ x: p.x.slice().reverse(), y: p.y.slice().reverse() });
  const sa = lengths(a), sb = lengths(b), total = sa.at(-1);
  const step = Math.max(100, total / Math.max(1, a.x.length - 1));
  const t0 = heading(a, sa), t1 = heading(back(b), lengths(back(b))).map(v => -v);
  const sx = b.x[0], sy = b.y[0], ex = a.x.at(-1), ey = a.y.at(-1), first = dist(ex, ey, sx, sy);
  if (first < total / 10 && (sx - ex) * t0[0] + (sy - ey) * t0[1] < 0 && (sx - ex) * t1[0] + (sy - ey) * t1[1] < 0) {
    while (a.x.length > 2 && (a.x.at(-1) - sx) * t1[0] + (a.y.at(-1) - sy) * t1[1] >= 0 &&
        dist(a.x.at(-1), a.y.at(-1), sx, sy) <= 2 * first) { a.x.pop(); a.y.pop(); }
  }
  const x0 = a.x.at(-1), y0 = a.y.at(-1), gap = dist(x0, y0, sx, sy), out = { x: [], y: [] };
  if (gap <= 1.5 * step) return out;
  const cx = (sx - x0) / gap, cy = (sy - y0) / gap;
  // handle length of a circular arc leaving the chord at this angle
  const handle = t => 2 * gap / (3 * (1 + clamp(t[0] * cx + t[1] * cy, -.5, 1)));
  const k0 = handle(heading(a, lengths(a))), k1 = handle(t1), h0 = heading(a, lengths(a));
  const x1 = x0 + h0[0] * k0, y1 = y0 + h0[1] * k0, x2 = sx - t1[0] * k1, y2 = sy - t1[1] * k1;
  const fine = { x: [], y: [] };
  for (let i = 0; i <= 200; i++) {
    const u = i / 200, v = 1 - u, c0 = v * v * v, c1 = 3 * v * v * u, c2 = 3 * v * u * u, c3 = u * u * u;
    fine.x.push(c0 * x0 + c1 * x1 + c2 * x2 + c3 * sx); fine.y.push(c0 * y0 + c1 * y1 + c2 * y2 + c3 * sy);
  }
  const even = resample(fine, step);
  out.x = even.x.slice(1, -1); out.y = even.y.slice(1, -1);
  return out;
}

const loose = points => {
  const p = { x: [], y: [] };
  for (let i = 0; i + 1 < points.length; i += 2) { p.x.push(points[i]); p.y.push(points[i + 1]); }
  return p;
};

/* Closes an outline: a bridge from the end to the start; the closed line ends with its first point. */
function close(points, corners) {
  const p = loose(points), n = p.x.length;
  if (n < 3 || isLoop(p, 0)) return { points: points.slice(), corners: corners.slice() };
  const over = bridge(p, { x: points.filter((_, i) => i % 2 === 0), y: points.filter((_, i) => i % 2 === 1) });
  p.x.push(...over.x, points[0]); p.y.push(...over.y, points[1]);
  return { points: flat(p), corners: corners.filter(i => i < p.x.length - over.x.length - 1) };
}

/* Opens a closed outline at the place nearest to (x, y). The gap is 2/100 px: nothing is lost, and the line no longer
   counts as closed. */
function open(points, corners, x, y) {
  const ring = loose(points);
  if (ring.x.length > 1 && isLoop({ x: ring.x, y: ring.y }, 0)) { ring.x.pop(); ring.y.pop(); }
  const n = ring.x.length;
  if (n < 3) return { points: points.slice(), corners: corners.slice() };
  const round = { x: [...ring.x, ring.x[0]], y: [...ring.y, ring.y[0]] }, s = lengths(round);
  const at = nearest(round, s, x, y);
  let i = 0;
  while (i < n - 1 && s[i + 1] <= at.at) i++;
  const px = Math.round(at.x), py = Math.round(at.y), out = { x: [px], y: [py] }, marks = [];
  const sharp = new Set(corners.map(c => c % n));
  for (let k = 1; k <= n; k++) {
    const j = (i + k) % n;
    if (ring.x[j] === px && ring.y[j] === py) continue;
    if (sharp.has(j)) marks.push(out.x.length);
    out.x.push(ring.x[j]); out.y.push(ring.y[j]);
  }
  const dx = out.x.at(-1) - px, dy = out.y.at(-1) - py, d = Math.hypot(dx, dy);
  if (d > 4) { out.x.push(px + Math.round(2 * dx / d)); out.y.push(py + Math.round(2 * dy / d)); }
  return { points: flat(out), corners: marks };
}

/* Two open pieces as one line: the nearest ends are bridged. null when there is nothing to join. */
function join(a, b) {
  const p = clean(a), q = clean(b);
  if (p.x.length < 2 || q.x.length < 2 || isLoop(p, 0) || isLoop(q, 0)) return null;
  const turned = l => ({ x: l.x.slice().reverse(), y: l.y.slice().reverse() });
  const gap = (l, r) => dist(l.x.at(-1), l.y.at(-1), r.x[0], r.y[0]);
  // the first piece keeps its direction unless only turning it brings the ends together
  const [left, right] = [[p, q], [q, p], [p, turned(q)], [turned(q), p]]
    .reduce((best, pair) => gap(...pair) < gap(...best) ? pair : best);
  const l = { x: left.x.slice(), y: left.y.slice() }, over = bridge(l, right);
  const skip = l.x.at(-1) === right.x[0] && l.y.at(-1) === right.y[0] ? 1 : 0;
  return flat({ x: [...l.x, ...over.x, ...right.x.slice(skip)], y: [...l.y, ...over.y, ...right.y.slice(skip)] });
}

/* The end has come back to the start (and the line went somewhere in between). */
function closes(points, reach) {
  const p = clean(points);
  return p.x.length > 2 && isLoop(p, reach) && lengths(p).at(-1) > 4 * reach;
}

/* Few points whose Curve.sample passes within `tolerance` of every point of the line. */
function nodes(points, corners, tolerance) {
  const p = clean([]), index = [];       // index[k]: place in p of the k-th input point
  for (let i = 0; i + 1 < points.length; i += 2) {
    if (!p.x.length || p.x.at(-1) !== points[i] || p.y.at(-1) !== points[i + 1]) { p.x.push(points[i]); p.y.push(points[i + 1]); }
    index.push(p.x.length - 1);
  }
  const n = p.x.length, sharp = new Set(corners.map(i => index[i]));
  const chosen = new Set([0, n - 1, ...sharp].filter(i => i >= 0 && i < n));
  if (isLoop(p, 0)) for (const k of [1, 2, 3]) chosen.add(Math.round(k * (n - 1) / 4));
  const node = i => ({ x: p.x[i], y: p.y[i], kind: sharp.has(i) ? 'corner' : 'smooth' });
  for (;;) {
    const at = [...chosen].sort((a, b) => a - b), list = at.map(node);
    const curve = at.length > 1 ? globalThis.Curve.sample(list) : [], spans = at.slice(1).map(() => []);
    curve.forEach((c, k) => {
      spans[c.seg].push(c);
      if (curve[k + 1] && curve[k + 1].seg !== c.seg) spans[c.seg].push(curve[k + 1]);
    });
    let added = false;
    for (let k = 0; k < spans.length; k++) {
      let worst = tolerance, found = -1;
      for (let i = at[k] + 1; i < at[k + 1]; i++) {
        let d = Infinity;
        for (let j = 1; j < spans[k].length && d > worst; j++)
          d = Math.min(d, off(p.x[i], p.y[i], spans[k][j - 1].x, spans[k][j - 1].y, spans[k][j].x, spans[k][j].y));
        if (d > worst) { worst = d; found = i; }
      }
      if (found >= 0) { chosen.add(found); added = true; }
    }
    if (!added) return list;
  }
}

Sketch.Lines = { smooth, settle, rub, cut, redraw,closes, nodes, close, open, join };
})();
