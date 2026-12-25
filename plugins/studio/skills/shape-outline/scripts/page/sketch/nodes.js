'use strict';
/* The few points a line of the outline is held by: pure functions, no DOM, nothing changed in place. Units are 1/100
   picture px. Node: { x, y, kind?: 'corner', a?: [dx, dy], b?: [dx, dy], hand?: true }. a and b are the handles of the
   curve towards the point before and after; without them the curve finds its own way (the one of curve.js: smooth
   through the point, straight on at a corner). hand = put, moved or shaped by hand: no tool that smooths moves it.
   The last node of a closed line leads back to the first; it is not repeated. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};
const APART = 400;                       // longest step between two points of the flattened line
const FLAT = 5;                          // how far the flattened line may leave the curve
const CALM = 60;                         // how strongly the shake of the hand is taken out before the points are placed
const BEND = 35 * Math.PI / 180;         // sides that meet at more than this are a corner

const hypot = Math.hypot, round = v => Math.round(v) || 0;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const unitOf = (x, y) => { const l = hypot(x, y); return l > 1e-9 ? [x / l, y / l] : null; };
const angle = (d, e) => Math.abs(Math.atan2(d[0] * e[1] - d[1] * e[0], d[0] * e[0] + d[1] * e[1]));
const isRing = p => p.length > 6 && p[0] === p.at(-2) && p[1] === p.at(-1);
const ring = p => isRing(p) || p.length < 6 ? p : [...p, p[0], p[1]];

/* Both ends of the handles of every node, as places. */
function handles(nodes, closed) {
  const { handle, mirror } = globalThis.Curve, n = nodes.length;
  return nodes.map((p, i) => {
    const before = i || closed ? nodes[(i + n - 1) % n] : null, after = i < n - 1 || closed ? nodes[(i + 1) % n] : null;
    const free = p.kind !== 'corner', way = (from, to) => to ? handle((free && from) || mirror(p, to), p, to) : p;
    const a = p.a ? { x: p.x + p.a[0], y: p.y + p.a[1] } : way(after, before), b = p.b ? { x: p.x + p.b[0], y: p.y + p.b[1] } : way(before, after);
    return { ax: a.x, ay: a.y, bx: b.x, by: b.y };
  });
}
/* The curves between the nodes: [x0, y0, x1, y1, x2, y2, x3, y3] each. */
function curves(nodes, closed) {
  const h = handles(nodes, closed), n = nodes.length;
  return Array.from({ length: closed ? n : n - 1 }, (_, k) => {
    const p = nodes[k], j = (k + 1) % n, q = nodes[j];
    return [p.x, p.y, h[k].bx, h[k].by, h[j].ax, h[j].ay, q.x, q.y];
  });
}
function on(c, u) {
  const v = 1 - u, a = v * v * v, b = 3 * v * v * u, d = 3 * v * u * u, e = u * u * u;
  return [a * c[0] + b * c[2] + d * c[4] + e * c[6], a * c[1] + b * c[3] + d * c[5] + e * c[7]];
}

/* What is shown, erased and read: { points, corners, at }, at[k] = place of node k in points (closed: one more). */
function flatten(nodes, closed) {
  const points = [round(nodes[0].x), round(nodes[0].y)], at = [0];
  for (const c of curves(nodes, closed)) {
    const bow = Math.max(hypot(c[0] - 2 * c[2] + c[4], c[1] - 2 * c[3] + c[5]), hypot(c[2] - 2 * c[4] + c[6], c[3] - 2 * c[5] + c[7]));
    const long = hypot(c[2] - c[0], c[3] - c[1]) + hypot(c[4] - c[2], c[5] - c[3]) + hypot(c[6] - c[4], c[7] - c[5]);
    const n = Math.max(1, Math.ceil(Math.sqrt(.75 * bow / FLAT)), Math.ceil(long / APART));
    for (let s = 1; s <= n; s++) {
      const [x, y] = (s < n ? on(c, s / n) : [c[6], c[7]]).map(round);
      if (x !== points.at(-2) || y !== points.at(-1)) points.push(x, y);
    }
    at.push(points.length / 2 - 1);
  }
  const corners = nodes.flatMap((p, k) => p.kind === 'corner' ? [at[k]] : []);
  return { points, corners: [...new Set(corners)], at };
}

/* ---------- a curve through many points ---------- */

function run(points) {
  const x = [], y = [], s = [0];
  for (let i = 0; i + 1 < points.length; i += 2) {
    if (x.length) s.push(s.at(-1) + hypot(points[i] - x.at(-1), points[i + 1] - y.at(-1)));
    x.push(points[i]); y.push(points[i + 1]);
  }
  return { x, y, s };
}
/* The place `l` along the path. */
function place(p, l) {
  let lo = 0, hi = p.s.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (p.s[mid] > l) hi = mid; else lo = mid; }
  const d = p.s[hi] - p.s[lo], u = d ? clamp((l - p.s[lo]) / d, 0, 1) : 0;
  return [p.x[lo] + (p.x[hi] - p.x[lo]) * u, p.y[lo] + (p.y[hi] - p.y[lo]) * u];
}
/* Where the path is heading as it leaves point i towards point end (either way along it). */
function leaving(p, i, end, w) {
  const dir = Math.sign(end - i), far = Math.abs(p.s[end] - p.s[i]);
  const at = l => { const [x, y] = place(p, p.s[i] + dir * Math.min(l, far)); return unitOf(x - p.x[i], y - p.y[i]); };
  w = Math.min(w, far / 2);
  const near = at(w), next = at(2 * w);        // a chord lags behind a bend by half its turn
  if (!near || !next) return next ?? near ?? [1, 0];
  return (angle(near, next) < .6 && unitOf(2 * near[0] - next[0], 2 * near[1] - next[1])) || near;
}

/* One curve from point i to point j that leaves along t0 and arrives against t1: { c, off } with the handle lengths of
   the least squares. off = the largest distance; it is counted over every point only when that can matter. */
function cubic(p, i, j, t0, t1, tol, turns = 5) {
  const x0 = p.x[i], y0 = p.y[i], x3 = p.x[j], y3 = p.y[j], total = p.s[j] - p.s[i], chord = hypot(x3 - x0, y3 - y0);
  const curve = (a, b) => [x0, y0, x0 + t0[0] * a, y0 + t0[1] * a, x3 + t1[0] * b, y3 + t1[1] * b, x3, y3];
  if (j - i < 2 || !total) return { c: curve(chord / 3, chord / 3), off: 0 };
  const some = [], every = Math.max(1, Math.floor((j - i) / 40));
  for (let k = i + 1; k < j; k += every) some.push(k);
  const near = (c, k, u) => {                  // one step of Newton towards the nearest place of the curve
    const [x, y] = on(c, u), v = 1 - u, dx = x - p.x[k], dy = y - p.y[k];
    const d1 = q => 3 * (v * v * (c[2 + q] - c[q]) + 2 * v * u * (c[4 + q] - c[2 + q]) + u * u * (c[6 + q] - c[4 + q]));
    const d2 = q => 6 * (v * (c[4 + q] - 2 * c[2 + q] + c[q]) + u * (c[6 + q] - 2 * c[4 + q] + c[2 + q]));
    const fx = d1(0), fy = d1(1), low = fx * fx + fy * fy + dx * d2(0) + dy * d2(1);
    return low > 1e-9 ? clamp(u - (dx * fx + dy * fy) / low, 0, 1) : u;
  };
  const off = (c, k, u) => { const [x, y] = on(c, u); return hypot(x - p.x[k], y - p.y[k]); };
  let us = some.map(k => (p.s[k] - p.s[i]) / total), best = null;
  for (let turn = 0; turn < turns; turn++) {
    let c00 = 0, c01 = 0, c11 = 0, r0 = 0, r1 = 0;
    const cross = t0[0] * t1[0] + t0[1] * t1[1];
    some.forEach((k, n) => {
      const u = us[n], v = 1 - u, b1 = 3 * v * v * u, b2 = 3 * v * u * u, b0 = v * v * v + b1, b3 = b2 + u * u * u;
      const dx = p.x[k] - x0 * b0 - x3 * b3, dy = p.y[k] - y0 * b0 - y3 * b3;
      c00 += b1 * b1; c01 += b1 * b2 * cross; c11 += b2 * b2;
      r0 += b1 * (dx * t0[0] + dy * t0[1]); r1 += b2 * (dx * t1[0] + dy * t1[1]);
    });
    const det = c00 * c11 - c01 * c01, sound = det > 1e-9 * c00 * c11, least = .02 * total, most = 1.2 * total;
    let a = sound ? (r0 * c11 - r1 * c01) / det : -1, b = sound ? (c00 * r1 - c01 * r0) / det : -1;
    if (!(a > least && a < most && b > least && b < most)) {
      if (best) break;
      a = clamp(a > least ? a : chord / 3, least, most); b = clamp(b > least ? b : chord / 3, least, most);
    }
    const c = curve(a, b);
    us = us.map((u, n) => near(c, some[n], u));
    const worst = Math.max(...some.map((k, n) => off(c, k, us[n])));
    if (!best || worst < best.off) best = { c, off: worst };
    if (worst <= tol * .5 || (turn === 1 && turns === 5 && worst > 12 * tol)) break;        // hopeless: a shorter stretch is tried
  }
  if (best.off <= tol && every > 1) {
    for (let k = i + 1; k < j; k++) {
      let u = clamp((p.s[k] - p.s[i]) / total, 0, 1);
      for (let n = 0; n < 4; n++) u = near(best.c, k, u);
      best.off = Math.max(best.off, off(best.c, k, u));
    }
  }
  return best;
}

/* The path without the shake of the hand that is left in it between point i and point j, nowhere further than `slack`
   from where it was: a curve through the middle of the shake needs far fewer points. */
function calm(p, i, j, slack) {
  const n = j - i + 1, w = Array.from({ length: n }, (_, k) => k && k < n - 1 ? (p.s[i + k] - p.s[i + k - 1]) / (p.s[i + k + 1] - p.s[i + k - 1]) : 0);
  const even = from => {
    let v = from;
    for (let turn = 0; turn < CALM; turn++) v = v.map((q, k) => k && k < n - 1 ? (q + v[k - 1] + (v[k + 1] - v[k - 1]) * w[k]) / 2 : q);
    return v;
  };
  // What was smoothed away is smoothed too and given back: bends keep their size.
  const mild = from => { const v = even(from), rest = even(from.map((q, k) => q - v[k])); return v.map((q, k) => q + rest[k]); };
  const x = mild(p.x.slice(i, j + 1)), y = mild(p.y.slice(i, j + 1));
  for (let k = 1; k < n - 1; k++) {
    const dx = x[k] - p.x[i + k], dy = y[k] - p.y[i + k], by = Math.min(1, slack / (hypot(dx, dy) || 1));
    p.x[i + k] += dx * by; p.y[i + k] += dy * by;
  }
}

/* Curves from point i to point j, each as long as it can be: [{ to, c }]. t0 leaves i, t1 leaves j backwards. */
function chain(p, i, j, t0, t1, tol) {
  const w = Math.max(3 * tol, 2 * (p.s[j] - p.s[i]) / (j - i));
  const across = k => {
    const l = Math.min(w, p.s[k] - p.s[i], p.s[j] - p.s[k]), [ax, ay] = place(p, p.s[k] - l), [bx, by] = place(p, p.s[k] + l);
    return unitOf(bx - ax, by - ay) ?? leaving(p, k, j, w);
  };
  const walk = limit => {
    const out = [];
    for (let from = i, t = t0; from < j;) {
      const go = to => {
        const back = to === j ? t1 : across(to).map(v => -v), got = cubic(p, from, to, t, back, limit);
        return got.off <= limit ? { to, c: got.c, back } : null;
      };
      let good = go(from + 1), bad = null;
      for (let step = 8; !bad && good.to < j; step *= 2) {
        const next = go(Math.min(j, from + step));
        if (next) good = next; else bad = Math.min(j, from + step);
      }
      while (bad - good.to > 1) {
        const mid = (good.to + bad) >> 1, next = go(mid);
        if (next) good = next; else bad = mid;
      }
      out.push(good);
      from = good.to;
      t = good.back.map(v => -v);
    }
    return out;
  };
  let best = walk(tol);
  // As many curves, but nearer to the line and more even.
  for (const k of [.7, .5, .35]) {
    const next = walk(tol * k);
    if (next.length > best.length) break;
    best = next;
  }
  return best;
}

/* The curves of old lines by the place they start from, in both directions, and their nodes by place. */
function library(olds) {
  const starts = new Map(), known = new Map(), add = (k, v) => starts.has(k) ? starts.get(k).push(v) : starts.set(k, [v]);
  for (const old of olds) {
    const { nodes, closed } = old, h = handles(nodes, closed), { points, at } = flatten(nodes, closed), n = nodes.length;
    for (let k = 0; k + 1 < at.length; k++) {
      const way = points.slice(2 * at[k], 2 * at[k + 1] + 2), back = [], j = (k + 1) % n, p = nodes[k], q = nodes[j];
      if (way.length < 4) continue;
      for (let i = way.length - 2; i >= 0; i -= 2) back.push(way[i], way[i + 1]);
      const b = [h[k].bx - p.x, h[k].by - p.y], a = [h[j].ax - q.x, h[j].ay - q.y];
      add(way[0] + ',' + way[1], { old, way, from: k, to: j, b, a });
      add(back[0] + ',' + back[1], { old, way: back, from: j, to: k, b: a, a: b, turned: true });
      for (const [node, beside] of [[p, way.slice(2, 4)], [q, back.slice(2, 4)]]) {
        const key = node.x + ',' + node.y;
        if (!known.has(key)) known.set(key, { node, beside: new Set() });
        known.get(key).beside.add(beside.join());
      }
    }
  }
  return { starts, known };
}

/* The nodes of a path. What the path took over unchanged from the lines `olds` ([{ nodes, closed }]) keeps its nodes
   and its exact curve; only the rest is fitted, within `tol`. pins: [{ node, a, b }], nodes the path runs through that
   stay whatever happens around them, with their handles. */
function renew(path, corners, olds, tol, pins = []) {
  const closed = isRing(path), marks = new Set(corners), { starts, known } = library(olds);
  let xy = [], sharp = new Set();
  for (let i = 0; i < path.length; i += 2) {
    if (!xy.length || xy.at(-2) !== path[i] || xy.at(-1) !== path[i + 1]) xy.push(path[i], path[i + 1]);
    if (marks.has(i / 2)) sharp.add(xy.length / 2 - 1);
  }
  const last = xy.length / 2 - 1, key = i => xy[2 * i] + ',' + xy[2 * i + 1];
  if (last < 1) return [{ x: xy[0], y: xy[1] }];
  if (closed && sharp.delete(last)) sharp.add(0);

  const fixed = new Map(pins.map(pin => [pin.node.x + ',' + pin.node.y, pin]));
  const same = i => (starts.get(key(i)) ?? []).find(({ way }) => {
    if (2 * i + way.length > xy.length) return false;
    for (let k = 2; k < way.length; k++) if (way[k] !== xy[2 * i + k]) return false;
    return true;
  });
  const beside = i => closed ? [(i + last - 1) % last, (i + 1) % last] : [i - 1, i + 1].filter(j => j >= 0 && j <= last);
  const stays = i => fixed.has(key(i)) || (known.has(key(i)) && beside(i).some(j => known.get(key(i)).beside.has(key(j))));

  // A closed line starts at a node that stays, or at a corner.
  if (closed) {
    let first = 0;
    while (first < last && !stays(first)) first++;
    if (first === last) first = Math.min(...sharp, last) % last;
    if (first) {
      xy = [...xy.slice(2 * first, 2 * last), ...xy.slice(0, 2 * first + 2)];
      sharp = new Set([...sharp].map(i => (i - first + last) % last));
    }
  }

  const right = new Map(), left = new Map(), stops = new Set([0, last, ...sharp]);
  for (let i = 0; i < last;) {
    const seg = same(i);
    if (!seg) { if (stays(i)) stops.add(i); i++; continue; }
    const to = i + seg.way.length / 2 - 1;
    right.set(i, seg); left.set(to, seg);
    stops.add(i); stops.add(to);
    i = to;
  }
  const order = [...stops].sort((a, b) => a - b), p = run(xy), w = Math.max(3 * tol, 2 * p.s[last] / last);
  order.slice(1).forEach((j, k) => { if (!right.has(order[k])) calm(p, order[k], j, tol / 2); });
  const count = closed ? order.length - 1 : order.length, dir = v => v && hypot(...v) > 1 ? unitOf(...v) : null;
  const joints = order.slice(0, count).map((i, k) => {
    const pin = fixed.get(key(i)), was = pin?.node ?? known.get(key(i))?.node, here = closed && !k ? last : i;
    const l = left.get(here), r = right.get(i), inner = closed || (k > 0 && k < count - 1);
    const node = { x: xy[2 * i], y: xy[2 * i + 1] };
    if (was?.kind === 'corner' || sharp.has(i)) node.kind = 'corner';
    if (was?.hand) node.hand = true;
    let back = k || closed ? dir(l?.a) ?? dir(inner && pin?.a) ?? leaving(p, here, order[k ? k - 1 : order.length - 2], w) : null;
    let on = closed || k < count - 1 ? dir(r?.b) ?? dir(inner && pin?.b) ?? leaving(p, i, order[k + 1], w) : null;
    if (inner && node.kind !== 'corner' && !pin?.a) {
      const turn = angle(back.map(v => -v), on);
      if (turn > (l && r ? .2 : l || r ? BEND : 2 * BEND)) node.kind = 'corner';
      else if (l) on = back.map(v => -v);
      else if (r) back = on.map(v => -v);
      else { on = unitOf(on[0] - back[0], on[1] - back[1]) ?? on; back = on.map(v => -v); }
    }
    // A curve that found its own way goes on doing so where everything it looks at is still there.
    const whole = l && r && l.old === r.old && l.to === r.from && !l.turned === !r.turned;
    const own = (seg, side, at) => !was?.[side] && (node.kind === 'corner' || whole || (!inner && !seg.old.closed && (!at || at === seg.old.nodes.length - 1)));
    if (l && !own(l, l.turned ? 'b' : 'a', l.to)) node.a = l.a.map(round);
    if (r && !own(r, r.turned ? 'a' : 'b', r.from)) node.b = r.b.map(round);
    return { node, back, on };
  });
  const out = [];
  joints.forEach(({ node, on }, k) => {
    out.push(node);
    const i = order[k], j = order[k + 1], next = joints[(k + 1) % count];
    if (j === undefined || right.has(i)) return;
    let from = node;
    for (const { to, c } of chain(p, i, j, on, next.back, tol / 2)) {
      from.b = [round(c[2] - c[0]), round(c[3] - c[1])];
      const a = [round(c[4] - c[6]), round(c[5] - c[7])];
      if (to === j) next.node.a = a;
      else out.push(from = { x: round(p.x[to]), y: round(p.y[to]), a });
    }
  });
  return out;
}

const spot = q => q.x + ',' + q.y;
/* The points put by hand as pins for renew(). */
function pinned(nodes, closed) {
  const h = handles(nodes, closed);
  return nodes.flatMap((q, i) => q.hand ? [{ node: q, a: [h[i].ax - q.x, h[i].ay - q.y], b: [h[i].bx - q.x, h[i].by - q.y] }] : []);
}

/* The path of the hand smoothed anew at another level: stretches between two points put by hand side by side stay
   exactly as they are, the others are smoothed with their ends held. `raw` runs through every such point. */
function resmooth(raw, nodes, closed, level, unit, tol) {
  const { smooth } = Sketch.Lines, n = nodes.length, places = new Map(nodes.flatMap((q, i) => q.hand ? [[spot(q), i]] : []));
  if (!places.size) { const { points, corners } = smooth(raw, level, unit); return renew(closed ? ring(points) : points, corners, [], tol); }
  const seek = xy => { const out = []; for (let i = 0; i < xy.length; i += 2) { const k = places.get(xy[i] + ',' + xy[i + 1]); if (k !== undefined) out.push([i / 2, k]); } return out; };
  let xy = raw, stops = seek(xy);
  if (closed && stops.length && stops[0][0]) { const i = 2 * stops[0][0]; xy = [...raw.slice(i, -2), ...raw.slice(0, i + 2)]; stops = seek(xy); }
  const last = xy.length / 2 - 1, points = xy.slice(0, 2), corners = [];
  if (!stops.length || stops[0][0]) stops.unshift([0, -1]);
  if (stops.at(-1)[0] !== last) stops.push([last, -1]);
  for (let s = 1; s < stops.length; s++) {
    const [i, k] = stops[s - 1], [j, m] = stops[s], way = xy.slice(2 * i, 2 * j + 2), gap = Math.abs(m - k), base = points.length / 2 - 1;
    const got = k >= 0 && m >= 0 && (gap === 1 || (closed && gap === n - 1)) ? { points: way, corners: [] } : smooth(way, level, unit);
    points.push(...got.points.slice(2));
    corners.push(...got.corners.map(c => c + base));
  }
  return renew(points, corners, [{ nodes, closed }], tol, pinned(nodes, closed));
}

/* ---------- editing the points ---------- */

/* A round brush put on a line at x, y: { points, corners, pins, w }, w = how much of the way of the brush every point goes
   (all of it in the middle, nothing from the rim on, without a step anywhere). Enough points are put in to bend it; null =
   the brush does not reach the line. ground: { points, corners, nodes?, closed }. */
function seize({ points: p, corners, nodes, closed }, x, y, radius) {
  const weight = (u, v) => { const t = Math.min(1, hypot(u - x, v - y) / radius); return (1 - t * t) ** 2; };
  if (!nodes) {                                // a measure: only its ends
    const w = [weight(p[0], p[1]), weight(p[2], p[3])];
    return w[0] || w[1] ? { points: p, corners: [], pins: [], w } : null;
  }
  const marks = new Set(corners), out = [], sharp = [], step = Math.max(50, radius / 20);
  for (let i = 0; i < p.length; i += 2) {
    if (marks.has(i / 2)) sharp.push(out.length / 2);
    out.push(p[i], p[i + 1]);
    if (i + 3 >= p.length) break;
    const dx = p[i + 2] - p[i], dy = p[i + 3] - p[i + 1], l = hypot(dx, dy), t = l ? clamp(((x - p[i]) * dx + (y - p[i + 1]) * dy) / (l * l), 0, 1) : 0;
    const n = hypot(p[i] + dx * t - x, p[i + 1] + dy * t - y) < radius ? Math.ceil(l / step) : 1;
    for (let k = 1; k < n; k++) out.push(round(p[i] + dx * k / n), round(p[i + 1] + dy * k / n));
  }
  const w = Array.from({ length: out.length / 2 }, (_, i) => weight(out[2 * i], out[2 * i + 1]));
  if (!w.some(Boolean)) return null;
  const places = new Map();
  for (let i = out.length - 2; i >= 0; i -= 2) places.set(out[i] + ',' + out[i + 1], i / 2);
  return { points: out, corners: sharp, w, pins: pinned(nodes, closed).map(pin => ({ ...pin, at: places.get(spot(pin.node)) })) };
}
/* The line after the brush went dx, dy: { points, corners, pins } for renew(). */
function drag({ points, corners, pins, w }, dx, dy) {
  const out = points.map((v, i) => w[i >> 1] ? round(v + w[i >> 1] * (i & 1 ? dy : dx)) : v);
  return { points: out, corners, pins: pins.map(pin => {
    if (!w[pin.at]) return pin;
    const { a: _a, b: _b, ...node } = pin.node;
    return { node: { ...node, x: out[2 * pin.at], y: out[2 * pin.at + 1] } };
  }) };
}

const freeze = (nodes, h, i) => { const q = nodes[i]; return { ...q, a: [round(h[i].ax - q.x), round(h[i].ay - q.y)], b: [round(h[i].bx - q.x), round(h[i].by - q.y)] }; };

/* The nearest place of the line: { d, k: number of the curve, u, x, y }. */
function nearest(nodes, closed, x, y) {
  let best = { d: Infinity };
  curves(nodes, closed).forEach((c, k) => {
    let u = 0, d = Infinity;
    const look = v => { const [a, b] = on(c, v), l = hypot(a - x, b - y); if (l < d) { d = l; u = v; } };
    for (let i = 0; i <= 40; i++) look(i / 40);
    for (let step = 1 / 80; step > 1e-4; step /= 2) for (const v of [u - step, u + step]) if (v > 0 && v < 1) look(v);
    if (d < best.d) { const [a, b] = on(c, u); best = { d, k, u, x: a, y: b }; }
  });
  return best;
}

/* A new point on the line, whose shape stays as it is: { nodes, index }. */
function insert(nodes, closed, x, y) {
  const { k, u } = nearest(nodes, closed, x, y), c = curves(nodes, closed)[k], h = handles(nodes, closed), j = (k + 1) % nodes.length;
  const mix = (p, q) => [p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u], at = i => [c[2 * i], c[2 * i + 1]];
  const p01 = mix(at(0), at(1)), p12 = mix(at(1), at(2)), p23 = mix(at(2), at(3)), l = mix(p01, p12), r = mix(p12, p23), m = mix(l, r).map(round);
  const out = nodes.slice(), less = (p, q) => [round(p[0] - q[0]), round(p[1] - q[1])];
  out[k] = { ...freeze(nodes, h, k), b: less(p01, at(0)) };
  out[j] = { ...(j === k ? out[k] : freeze(nodes, h, j)), a: less(p23, at(3)) };
  out.splice(k + 1, 0, { x: m[0], y: m[1], a: less(l, m), b: less(r, m), hand: true });
  return { nodes: out, index: k + 1 };
}

/* Without the points of `gone` (a set of indices): the curve between their neighbours stays as near to the old one as a
   single curve can. null = too little is left for a line. */
function remove(nodes, closed, gone) {
  const n = nodes.length, left = nodes.map((_, i) => i).filter(i => !gone.has(i));
  if (left.length < (closed ? 3 : 2)) return null;
  const h = handles(nodes, closed), { points, at } = flatten(nodes, closed), plain = i => !nodes[i].a && !nodes[i].b;
  const out = new Map(left.map(i => [i, nodes[i]]));
  const hold = k => out.get(k).a || out.get(k).b ? out.get(k) : freeze(nodes, h, k);
  for (let s = 0; s < left.length; s++) {
    const i = left[s], j = left[(s + 1) % left.length];
    if ((!closed && s === left.length - 1) || j === (i + 1) % n || (plain(i) && plain(j))) continue;
    const way = j > i ? points.slice(2 * at[i], 2 * at[j] + 2) : [...points.slice(2 * at[i], -2), ...points.slice(0, 2 * at[j] + 2)];
    const p = run(way), last = p.x.length - 1, w = Math.max(200, 2 * p.s[last] / last);
    const t0 = unitOf(h[i].bx - nodes[i].x, h[i].by - nodes[i].y) ?? leaving(p, 0, last, w);
    const t1 = unitOf(h[j].ax - nodes[j].x, h[j].ay - nodes[j].y) ?? leaving(p, last, 0, w), { c } = cubic(p, 0, last, t0, t1, 1, 60);
    out.set(i, { ...hold(i), b: [round(c[2] - c[0]), round(c[3] - c[1])] });
    out.set(j, { ...hold(j), a: [round(c[4] - c[6]), round(c[5] - c[7])] });
  }
  return left.map(i => out.get(i));
}

/* The points of `set` moved together. The handles between a moved and a resting point grow with their distance. */
function move(nodes, closed, set, dx, dy) {
  const n = nodes.length, out = nodes.map((q, i) => set.has(i) ? { ...q, x: round(q.x + dx), y: round(q.y + dy), hand: true } : q);
  for (let k = 0; k < (closed ? n : n - 1); k++) {
    const j = (k + 1) % n;
    if (set.has(k) === set.has(j)) continue;
    const old = hypot(nodes[j].x - nodes[k].x, nodes[j].y - nodes[k].y), now = hypot(out[j].x - out[k].x, out[j].y - out[k].y);
    const by = v => v.map(q => round(q * clamp(old ? now / old : 1, .05, 20)));
    if (out[k].b) out[k] = { ...out[k], b: by(out[k].b) };
    if (out[j].a) out[j] = { ...out[j], a: by(out[j].a) };
  }
  return out;
}

/* The handle `side` ('a' or 'b') of point i taken to dx, dy from it; the other one turns along unless `alone`. */
function pull(nodes, closed, i, side, dx, dy, alone) {
  const q = { ...freeze(nodes, handles(nodes, closed), i), hand: true }, other = side === 'a' ? 'b' : 'a';
  q[side] = [round(dx), round(dy)];
  if (alone) q.kind = 'corner';
  else if (q.kind !== 'corner') { const l = hypot(...q[other]), d = unitOf(dx, dy); if (d) q[other] = [round(-d[0] * l), round(-d[1] * l)]; }
  return nodes.map((p, k) => k === i ? q : p);
}

/* A corner becomes smooth, a smooth point a corner. */
const turn = (nodes, i) => nodes.map((q, k) => k !== i ? q : { x: q.x, y: q.y, hand: true, ...q.kind !== 'corner' && { kind: 'corner' } });

const reverse = nodes => nodes.map(({ a, b, ...q }) => ({ ...q, ...b && { a: b }, ...a && { b: a } })).reverse();

/* Two nodes in the same place (the ends of a line that closes, or of two lines that join) as one. */
function merge(end, start) {
  const { a } = end, { b } = start, hand = end.hand || start.hand;
  const smooth = end.kind !== 'corner' && start.kind !== 'corner' && (!a || !b || angle(a.map(v => -v), b) < BEND);
  return { x: start.x, y: start.y, ...hand && { hand }, ...!smooth && { kind: 'corner' }, ...a && { a }, ...b && { b } };
}
/* The handles of the first and the last node written down, so what is added beyond them does not bend the line. */
function held(nodes) {
  const h = handles(nodes, false), last = nodes.length - 1, out = nodes.slice();
  if (last < 1) return out;
  if (!out[0].b) out[0] = { ...out[0], b: freeze(nodes, h, 0).b };
  if (!out[last].a) out[last] = { ...out[last], a: freeze(nodes, h, last).a };
  return out;
}
/* An open line whose end lies on its start, as a closed one. */
function shut(nodes) {
  const all = held(nodes);
  return [merge(all.at(-1), all[0]), ...all.slice(1, -1)];
}
/* The second line goes on where the first one ends. */
function join(one, two) {
  const l = held(one), r = held(two), end = l.at(-1), start = r[0];
  return hypot(end.x - start.x, end.y - start.y) < 1.5 ? [...l.slice(0, -1), merge(end, start), ...r.slice(1)] : [...l, ...r];
}

/* A line of the former points page: [{ x, y, kind }] in picture px, closed by repeating its first point (it had a joint
   without smoothness there, so that is a corner here). */
function fromPoints(list) {
  const nodes = list.map(q => ({ x: round(q.x * 100), y: round(q.y * 100), ...q.kind === 'corner' && { kind: 'corner' }, hand: true }));
  const closed = nodes.length > 3 && spot(nodes[0]) === spot(nodes.at(-1));
  if (closed) { nodes.pop(); nodes[0].kind = 'corner'; }
  return { nodes, closed };
}
/* The other way: points whose Curve.sample is this line, for the heights, the 3D view and older readers. */
function toPoints(nodes, closed) {
  const px = q => ({ x: round(q.x) / 100, y: round(q.y) / 100, kind: q.kind === 'corner' ? 'corner' : 'smooth' });
  if (nodes.every(q => !q.a && !q.b) && (!closed || nodes[0].kind === 'corner')) return [...nodes, ...closed ? [nodes[0]] : []].map(px);
  const { points, corners } = flatten(nodes, closed);
  return Sketch.Lines.nodes(points, corners, 30).map(px);
}

/* A stroke with its nodes: { st, points, corners, nodes, closed }. A stroke from before there were nodes gets some that
   stay within half a picture px of it. */
const grounds = new WeakMap();
function of(st) {
  let g = grounds.get(st);
  if (g) return g;
  if (st.nodes) g = { st, points: st.points, corners: st.corners ?? [], nodes: st.nodes, closed: !!st.closed };
  else {
    const path = st.closed || st.kind === 'area' ? ring(st.points) : st.points, nodes = renew(path, st.corners ?? [], [], 30), closed = isRing(path);
    const { points, corners } = flatten(nodes, closed);
    g = { st, points, corners, nodes, closed };
  }
  grounds.set(st, g);
  return g;
}

Sketch.Nodes = { handles, curves, flatten, renew, resmooth, pinned, nearest, seize, drag, insert, remove, move, pull, turn, reverse, held, shut, join, fromPoints, toPoints, of };
})();
