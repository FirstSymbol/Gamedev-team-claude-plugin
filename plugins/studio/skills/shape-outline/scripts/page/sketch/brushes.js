'use strict';
/* Brushes of the sketch screen: stroke geometry (pure, unit-tested in node) and its drawing on a canvas.
   Stroke: { id, tool, color, width, opacity, layer, part, points: [x, y, ...] in 1/100 picture px,
   press: [0..255] with the pressure curve already applied, tilt?: [degrees from upright] }. Strokes never change. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};
const BRUSHES = ['pencil', 'ink', 'marker', 'shade'];
const MARKER = .4, DAB = .28;

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const CURVES = { soft: .55, normal: 1, hard: 1.8 };
const curve = (kind, p) => clamp(p, 0, 1) ** (CURVES[kind] ?? 1);

function radius(tool, width, p, tilt) {
  const half = width / 2;
  if (tool === 'marker') return half;
  if (tool === 'ink') return Math.max(.05, half * (.12 + .88 * p));
  if (tool === 'erase') return half * (.4 + .6 * p);
  if (tool === 'shade') return half * (.6 + .4 * p);
  // Pencil on its side draws wide. An ordinary grip is 30-50 degrees from upright and must not count.
  return Math.max(.05, half * (.5 + .5 * p) * (1 + 4 * clamp(((tilt || 0) - 52) / 23, 0, 1)));
}

/* Curve samples of the spans from..to-1 (span i joins points i and i+1): { x, y, r, p } arrays in picture px. */
function samples(st, from = 0, to = st.press.length - 1) {
  const out = { x: [], y: [], r: [], p: [] };
  const at = i => ({ x: st.points[2 * i] / 100, y: st.points[2 * i + 1] / 100 });
  const put = (x, y, p, tilt) => {
    const n = out.x.length, r = radius(st.tool, st.width, p, tilt);
    if (n && Math.hypot(x - out.x[n - 1], y - out.y[n - 1]) < 1e-3) {
      out.r[n - 1] = Math.max(out.r[n - 1], r);
      out.p[n - 1] = Math.max(out.p[n - 1], p);
      return;
    }
    out.x.push(x); out.y.push(y); out.r.push(r); out.p.push(p);
  };
  const last = st.press.length - 1, tilt = i => st.tilt ? st.tilt[i] : 0;
  if (from >= to) {
    const a = at(from);
    put(a.x, a.y, st.press[from] / 255, tilt(from));
    return out;
  }
  const { handle, mirror } = globalThis.Curve;
  for (let i = from; i < to; i++) {
    const p1 = at(i), p2 = at(i + 1);
    const b1 = handle(i ? at(i - 1) : mirror(p1, p2), p1, p2);
    const b2 = handle(i + 2 <= last ? at(i + 2) : mirror(p2, p1), p2, p1);
    const a = st.press[i] / 255, b = st.press[i + 1] / 255, ta = tilt(i), tb = tilt(i + 1);
    const n = clamp(Math.ceil(Math.hypot(p2.x - p1.x, p2.y - p1.y) / Math.max(.75, st.width / 6)), 1, 24);
    for (let s = 0; s < n; s++) {
      const u = s / n, v = 1 - u, c0 = v * v * v, c1 = 3 * v * v * u, c2 = 3 * v * u * u, c3 = u * u * u;
      put(c0 * p1.x + c1 * b1.x + c2 * b2.x + c3 * p2.x, c0 * p1.y + c1 * b1.y + c2 * b2.y + c3 * p2.y,
        a + (b - a) * u, ta + (tb - ta) * u);
    }
  }
  const e = at(to);
  put(e.x, e.y, st.press[to] / 255, tilt(to));
  return out;
}

function circle(path, x, y, r) {
  path.moveTo(x + r, y);
  path.arc(x, y, r, 0, 2 * Math.PI, true);
}

/* Outline of the samples: strips and circles that all turn the same way, so one fill has no holes, no darker joints. */
function ribbon(path, s) {
  const n = s.x.length;
  circle(path, s.x[0], s.y[0], s.r[0]);
  if (n === 1) return;
  const dx = [], dy = [], len = [];
  for (let i = 0; i < n - 1; i++) {
    const x = s.x[i + 1] - s.x[i], y = s.y[i + 1] - s.y[i], l = Math.hypot(x, y);
    dx.push(x / l); dy.push(y / l); len.push(l);
  }
  const steep = i => Math.abs(s.r[i + 1] - s.r[i]) > .6 * len[i];
  let left = [], right = [];
  const put = (i, nx, ny) => {
    left.push(s.x[i] + nx * s.r[i], s.y[i] + ny * s.r[i]);
    right.push(s.x[i] - nx * s.r[i], s.y[i] - ny * s.r[i]);
  };
  const close = () => {
    path.moveTo(left[0], left[1]);
    for (let i = 2; i < left.length; i += 2) path.lineTo(left[i], left[i + 1]);
    for (let i = right.length - 2; i >= 0; i -= 2) path.lineTo(right[i], right[i + 1]);
    path.closePath();
    left = []; right = [];
  };
  put(0, -dy[0], dx[0]);
  for (let i = 1; i < n - 1; i++) {
    const cos = dx[i - 1] * dx[i] + dy[i - 1] * dy[i];
    const half = Math.sqrt(Math.max(0, (1 - cos) / (1 + cos || 1e-9)));       // tan of half the turn
    if (cos > .85 && s.r[i] * half < .4 * Math.min(len[i - 1], len[i]) && !steep(i - 1) && !steep(i)) {
      const nx = -(dy[i - 1] + dy[i]), ny = dx[i - 1] + dx[i], l = Math.hypot(nx, ny);
      put(i, nx / l, ny / l);
    } else {
      put(i, -dy[i - 1], dx[i - 1]);
      close();
      circle(path, s.x[i], s.y[i], s.r[i]);
      put(i, -dy[i], dx[i]);
    }
  }
  put(n - 1, -dy[n - 2], dx[n - 2]);
  close();
  circle(path, s.x[n - 1], s.y[n - 1], s.r[n - 1]);
}

/* Even dabs along the samples. state.left = way to the next dab, so a stroke may be fed piece by piece. */
function dabs(s, state, put) {
  if (state.left === undefined) { put(s.x[0], s.y[0], s.r[0], s.p[0]); state.left = Math.max(.25, s.r[0] * .25); }
  for (let i = 0; i < s.x.length - 1; i++) {
    const l = Math.hypot(s.x[i + 1] - s.x[i], s.y[i + 1] - s.y[i]);
    let at = state.left;
    while (at <= l) {
      const u = at / l, r = s.r[i] + (s.r[i + 1] - s.r[i]) * u;
      put(s.x[i] + (s.x[i + 1] - s.x[i]) * u, s.y[i] + (s.y[i + 1] - s.y[i]) * u, r, s.p[i] + (s.p[i + 1] - s.p[i]) * u);
      at += Math.max(.25, r * .25);
    }
    state.left = at - l;
  }
}

/* Pieces of the samples where the pressure is above `level` (the denser pencil grain). */
function above(s, level) {
  const out = [];
  let run = null;
  for (let i = 0; i < s.x.length; i++) {
    if (s.p[i] > level) {
      if (!run) out.push(run = { x: [], y: [], r: [], p: [] });
      run.x.push(s.x[i]); run.y.push(s.y[i]); run.r.push(s.r[i]); run.p.push(s.p[i]);
    } else run = null;
  }
  return out;
}

const boxes = new WeakMap();
/* [x0, y0, x1, y1] in picture px, with room for the width and the swing of the curve. */
function bounds(st) {
  let b = boxes.get(st);
  if (b) return b;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, step = 0;
  const p = st.points;
  for (let i = 0; i < p.length; i += 2) {
    x0 = Math.min(x0, p[i]); x1 = Math.max(x1, p[i]); y0 = Math.min(y0, p[i + 1]); y1 = Math.max(y1, p[i + 1]);
    if (i) step = Math.max(step, Math.hypot(p[i] - p[i - 2], p[i + 1] - p[i - 1]));
  }
  let r = 0;
  for (let i = 0; i < st.press.length; i++) r = Math.max(r, radius(st.tool, st.width, st.press[i] / 255, st.tilt?.[i]));
  r += step / 400 + .5;
  b = [x0 / 100 - r, y0 / 100 - r, x1 / 100 + r, y1 / 100 + r];
  boxes.set(st, b);
  return b;
}

const meets = (a, b) => a[0] <= b[2] && b[0] <= a[2] && a[1] <= b[3] && b[1] <= a[3];
const join = (a, b) => !a ? b : !b ? a : [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])];

/* Does a round tip of radius r at x, y touch the stroke? */
function touches(st, x, y, r) {
  if (!meets(bounds(st), [x - r, y - r, x + r, y + r])) return false;
  const p = st.points, n = st.press.length;
  for (let i = 0; i < n; i++) {
    const ax = p[2 * i] / 100, ay = p[2 * i + 1] / 100, j = Math.min(i + 1, n - 1);
    const bx = p[2 * j] / 100 - ax, by = p[2 * j + 1] / 100 - ay, l = bx * bx + by * by;
    const u = l ? clamp(((x - ax) * bx + (y - ay) * by) / l, 0, 1) : 0;
    if (Math.hypot(x - ax - u * bx, y - ay - u * by) <= r + radius(st.tool, st.width, st.press[i] / 255, st.tilt?.[i])) return true;
  }
  return false;
}

/* ---------- drawing (browser only) ---------- */

const GRAIN = 256, LEVELS = [.45, .24, .03], SOFT = .3;   // paper heights the pencil reaches at light, middle and full pressure
let paper = null;
const grains = new Map(), stamps = new Map();

/* Paper heights 0..1, tileable: two sizes of smooth noise plus a fine one, from a fixed seed. */
function heights() {
  if (paper) return paper;
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const layer = cell => {
    const n = GRAIN / cell, v = Array.from({ length: n * n }, random);
    return (x, y) => {
      const gx = x / cell, gy = y / cell, i = Math.floor(gx), j = Math.floor(gy), u = gx - i, w = gy - j;
      const q = (a, b) => v[((b % n) * n) + (a % n)];
      return (q(i, j) * (1 - u) + q(i + 1, j) * u) * (1 - w) + (q(i, j + 1) * (1 - u) + q(i + 1, j + 1) * u) * w;
    };
  };
  const a = layer(4), b = layer(2), c = layer(1);
  paper = new Float32Array(GRAIN * GRAIN);
  for (let y = 0; y < GRAIN; y++) for (let x = 0; x < GRAIN; x++) paper[y * GRAIN + x] = .15 * a(x, y) + .35 * b(x, y) + .5 * c(x, y);
  const sorted = Float32Array.from(paper).sort();         // even spread, so LEVELS are shares of the paper
  for (let i = 0; i < paper.length; i++) {
    let lo = 0, hi = sorted.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (sorted[m] < paper[i]) lo = m + 1; else hi = m; }
    paper[i] = lo / sorted.length;
  }
  return paper;
}

const rgb = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16));

/* Pattern of one level: only the paper this level adds to the one before, so nothing is painted twice. */
function grain(ctx, color, level, scale) {
  const key = color + level;
  let tile = grains.get(key);
  if (!tile) {
    if (grains.size > 60) grains.clear();
    tile = new OffscreenCanvas(GRAIN, GRAIN);
    const g = tile.getContext('2d'), img = g.createImageData(GRAIN, GRAIN), h = heights(), [r, gr, b] = rgb(color);
    const reach = l => l < 0 ? () => 0 : v => clamp((v - LEVELS[l]) / SOFT + .5, 0, 1);
    const now = reach(level), before = reach(level - 1);
    for (let i = 0; i < h.length; i++) img.data.set([r, gr, b, 255 * Math.max(0, now(h[i]) - before(h[i]))], i * 4);
    g.putImageData(img, 0, 0);
    grains.set(key, tile);
  }
  const p = ctx.createPattern(tile, 'repeat');
  p.setTransform(new DOMMatrix([scale * .8, 0, 0, scale * .8, 0, 0]));
  return p;
}

function stamp(color) {
  let c = stamps.get(color);
  if (!c) {
    if (stamps.size > 60) stamps.clear();
    c = new OffscreenCanvas(64, 64);
    const g = c.getContext('2d'), f = g.createRadialGradient(32, 32, 0, 32, 32, 32), [r, gr, b] = rgb(color);
    for (let i = 0; i <= 8; i++) f.addColorStop(i / 8, `rgba(${r},${gr},${b},${(Math.cos(Math.PI * i / 8) + 1) / 2})`);
    g.fillStyle = f;
    g.fillRect(0, 0, 64, 64);
    stamps.set(color, c);
  }
  return c;
}

/* Paints samples with the brush of st. alpha = opacity laid on the paint; the live stroke passes 1 and lets CSS do it. */
function paint(ctx, st, s, alpha, unit, state, paths) {
  ctx.globalCompositeOperation = st.tool === 'erase' ? 'destination-out' : 'source-over';
  if (st.tool === 'shade') {
    const tip = stamp(st.color);
    dabs(s, state, (x, y, r, p) => {
      ctx.globalAlpha = DAB * p * st.opacity;
      ctx.drawImage(tip, x - r, y - r, 2 * r, 2 * r);
    });
  } else {
    ctx.globalAlpha = alpha;
    paths = paths || shape(st, s);
    paths.forEach((path, level) => {
      ctx.fillStyle = st.tool === 'pencil' ? grain(ctx, st.color, level, unit) : st.color;
      ctx.fill(path);
    });
  }
  ctx.globalAlpha = 1;
  ctx.globalCompositeOperation = 'source-over';
}

function shape(st, s) {
  const first = new Path2D();
  ribbon(first, s);
  if (st.tool !== 'pencil') return [first];
  return [first, ...[.3, .62].map(level => {
    const path = new Path2D();
    for (const run of above(s, level)) ribbon(path, run);
    return path;
  })];
}

const shapes = new WeakMap();
const covers = st => st.opacity * (st.tool === 'marker' ? MARKER : 1);
/* A finished stroke; ctx carries the picture -> bitmap matrix. unit = size of a paper grain in picture px. */
function draw(ctx, st, unit) {
  if (st.tool === 'shade') return paint(ctx, st, samples(st), 1, unit, {});
  let paths = shapes.get(st);
  if (!paths) shapes.set(st, paths = shape(st, samples(st)));
  paint(ctx, st, null, covers(st), unit, null, paths);
}

/* Takes the place of a stroke out at once, with whatever lies there, until the ink around it is redrawn. */
function wipe(ctx, st) {
  const path = new Path2D();
  ribbon(path, samples(st));
  ctx.globalCompositeOperation = 'destination-out';
  ctx.fillStyle = '#000';
  ctx.fill(path);
  ctx.globalCompositeOperation = 'source-over';
}

Sketch.Brushes = { wipe, BRUSHES, CURVES, curve, radius, samples, ribbon, dabs, above, bounds, meets, join, touches,
  paint, draw, covers, clamp };
})();
