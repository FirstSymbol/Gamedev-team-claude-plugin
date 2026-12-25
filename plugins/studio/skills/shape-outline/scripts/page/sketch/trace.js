'use strict';
/* The outline on the sketch screen: strokes with tool "line" that belong to a named line. Drawing by hand and point by
   point, editing the points, correcting by drawing over, pulling, measuring, cutting, rubbing smooth, closing, choosing,
   and showing them. The geometry itself is in lines.js and nodes.js.
   Stroke: { id, tool: 'line', line, kind?: 'measure' | 'area', color, width, opacity, layer, part, points, nodes?, corners?,
   closed?, raw?, smooth?, live?, unit?, draft? }. nodes = the few points that hold the line, points = the same line in short
   steps; only measures and strokes from before there were nodes have none. A closed line ends exactly in its first point,
   an open one never does. raw = the hand's path the slider smooths again from; it is left out where the line was changed
   afterwards: from then on what is seen is the ground. unit = 1/100 px per screen px at drawing time. draft = a proposal
   nobody has touched yet. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};
const REACH = 14;                // screen px: so near counts as "on the line" or "at its end"
const GRAB = 10, CLICK = 5;      // screen px: choosing by a click; a shorter way is a click, not a line
const HOLD = 9, TOUCH = 6;       // screen px: taking a point of the chosen line or colour, of a line of another colour
const STALK = 14;                // screen px: a shorter handle lies under its point and is not shown
const FIT = .8;                  // screen px: how far the line through few points may leave the line drawn by hand
const TWICE = 400;               // ms between the two clicks of a double click
const MORPH = 140;               // ms from the drawn to the smoothed line
const DAB = .3;                  // strength of one dab of the smoothing brush

const isLine = st => st.tool === 'line';
const kindOf = st => st.kind ?? 'line';
const dist = Math.hypot;
const ends = p => [p[0], p[1], p.at(-2), p.at(-1)];
const isClosed = p => p.length > 6 && p[0] === p.at(-2) && p[1] === p.at(-1);
const seal = p => isClosed(p) || p.length < 6 ? p : [...p, p[0], p[1]];
/* An opened outline has a gap of 1/100 px. */
const unseal = p => isClosed(p) ? [...p.slice(0, -2), p[0] + (p.at(-4) < p[0] ? -1 : 1), p[1]] : p;
const equal = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
const samePlace = (a, b) => a.x === b.x && a.y === b.y;
/* What the tools work on: { st, points, corners, nodes, closed }; a measure has no nodes. */
const ground = st => kindOf(st) === 'measure' ? { st, points: st.points, corners: [], closed: false } : Sketch.Nodes.of(st);

const boxes = new WeakMap();
function box(p) {
  let b = boxes.get(p);
  if (b) return b;
  b = [Infinity, Infinity, -Infinity, -Infinity];
  for (let i = 0; i < p.length; i += 2) {
    b[0] = Math.min(b[0], p[i]); b[1] = Math.min(b[1], p[i + 1]); b[2] = Math.max(b[2], p[i]); b[3] = Math.max(b[3], p[i + 1]);
  }
  boxes.set(p, b);
  return b;
}
const meets = (p, x0, y0, x1, y1, r) => {
  const b = box(p);
  return Math.min(x0, x1) - r <= b[2] && Math.max(x0, x1) + r >= b[0] && Math.min(y0, y1) - r <= b[3] && Math.max(y0, y1) + r >= b[1];
};

/* Distance from x, y to a path, everything in 1/100 px. */
function away(p, x, y) {
  let best = Infinity;
  for (let i = 0; i + 3 < p.length; i += 2) {
    const dx = p[i + 2] - p[i], dy = p[i + 3] - p[i + 1], l = dx * dx + dy * dy;
    const t = l ? Math.min(1, Math.max(0, ((x - p[i]) * dx + (y - p[i + 1]) * dy) / l)) : 0;
    best = Math.min(best, dist(x - p[i] - dx * t, y - p[i + 1] - dy * t));
  }
  return best;
}
function within(p, x, y) {
  let odd = false;
  for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2) {
    if ((p[i + 1] > y) !== (p[j + 1] > y) && x < (p[j] - p[i]) * (y - p[i + 1]) / (p[j + 1] - p[i + 1]) + p[i]) odd = !odd;
  }
  return odd;
}
function length(p) {
  let l = 0;
  for (let i = 2; i < p.length; i += 2) l += dist(p[i] - p[i - 2], p[i + 1] - p[i - 1]);
  return l;
}
/* Mean distance of path q from path p. */
function apart(p, q) {
  const step = 2 * Math.max(1, Math.floor(q.length / 80));
  let sum = 0, n = 0;
  for (let i = 0; i < q.length; i += step, n++) sum += away(p, q[i], q[i + 1]);
  return sum / n;
}
/* Corners after a change: the old places that are still points of the line. */
function marks(points, ...olds) {
  const places = new Set(olds.flatMap(o => (o.corners ?? []).map(i => o.points[2 * i] + ',' + o.points[2 * i + 1])));
  const out = [];
  if (places.size) for (let i = 0; i < points.length; i += 2) if (places.has(points[i] + ',' + points[i + 1])) out.push(i / 2);
  return out;
}
/* n points spread evenly over the length of the path. */
function spread(p, n) {
  const total = length(p), out = [];
  for (let k = 0, i = 0, done = 0; k < n; k++) {
    const at = total * k / (n - 1);
    let l = dist(p[i + 2] - p[i], p[i + 3] - p[i + 1]);
    while (i + 5 < p.length && done + l < at) { done += l; i += 2; l = dist(p[i + 2] - p[i], p[i + 3] - p[i + 1]); }
    const u = l ? Math.min(1, (at - done) / l) : 0;
    out.push(p[i] + (p[i + 2] - p[i]) * u, p[i + 1] + (p[i + 3] - p[i + 1]) * u);
  }
  return out;
}

/* A stroke that leaves one end of the line and comes to the other one along another way: both make one closed line. */
function around(old, fresh, reach) {
  if (isClosed(old)) return null;
  const [ax, ay, bx, by] = ends(old), [cx, cy, dx, dy] = ends(fresh);
  const on = dist(cx - bx, cy - by) <= reach && dist(dx - ax, dy - ay) <= reach;
  const back = dist(cx - ax, cy - ay) <= reach && dist(dx - bx, dy - by) <= reach;
  if (!on && !back) return null;
  if (apart(old, fresh) < Math.max(2 * reach, .1 * length(old))) return null;          // the same way: a correction
  const way = [];
  for (let i = 0; i < fresh.length; i += 2) way.push([fresh[i], fresh[i + 1]]);
  if (!on) way.reverse();
  return [...old, ...way.slice(1, -1).flat(), ax, ay];
}

/* What a new stroke does to the lines `olds` (grounds): { points, used: [those it takes the place of] } or null. */
function meet(olds, fresh, reach) {
  for (const old of olds) {
    let points = around(old.points, fresh, reach) ?? Sketch.Lines.redraw(old.points, fresh, reach);
    if (!points) continue;
    const used = [old];
    // Drawn from one piece to another: the gap is bridged.
    for (const other of olds) {
      if (other === old || isClosed(points) || isClosed(other.points)) continue;
      const [ax, ay, bx, by] = ends(other.points), [cx, cy, dx, dy] = ends(fresh), [ex, ey, fx, fy] = ends(points);
      const near = (x, y, u, v) => dist(x - u, y - v) <= reach;
      const free = [[ex, ey], [fx, fy]].some(([x, y]) => (near(x, y, cx, cy) || near(x, y, dx, dy)) && (near(x, y, ax, ay) || near(x, y, bx, by)));
      const more = free && Sketch.Lines.redraw(other.points, points, reach);
      if (more) { points = more; used.push(other); }
    }
    return { points, used };
  }
  return null;
}

/* host: engine, settings, store(), view(), line() -> { id, name, color, kind, count, pair }, name(id), choose(line id),
   side(points), text(points of a measure), say(key, args, warn), update(), aim() = something else is under the pointer now */
class Trace {
  constructor(host) {
    this.host = host;
    this.shown = new Map();              // stroke id -> [{ points, corners?, nodes? }] shown instead while a tool is at work
    this.clear();
  }
  /* Another view or object. */
  clear() {
    this.selected = this.last = null;    // stroke ids
    this.picked = new Set();             // chosen points of the chosen line, by their number
    this.under = this.hot = this.tap = null;     // line under the pointer (id); point or handle under it; the last click on a point
    this.work = this.sweep = this.morph = null;
    this.first = this.hover = null;      // a measure begun with a click, and where its other end would be
    this.pen = null;                     // drawing point by point: { line, id, first, before, start, base }
    this.opening = false;                // the next click opens the closed line
    this.shown.clear();
  }

  strokes() { return this.host.store().strokes(this.host.view()).filter(isLine); }
  unit() { return 100 / this.host.engine.cam.s; }
  at(x, y) { return this.host.engine.toPicture(x, y).map(v => Math.round(v * 100)); }
  to(x, y) { return this.host.engine.toScreen(x / 100, y / 100); }
  find(id) { return id ? this.strokes().find(s => s.id === id) ?? null : null; }
  get chosen() { return this.find(this.selected); }
  /* The line the smoothing slider and "close" work on. */
  get target() {
    const st = this.chosen ?? this.find(this.last);
    return st && kindOf(st) !== 'measure' ? st : null;
  }
  show() { this.host.engine.askLines(); }

  /* change: { nodes, closed } or { points, corners?, pins? }; olds: the strokes whose nodes stay where the line does. */
  make(old, change, olds = old.id ? [old] : []) {
    const { raw, corners, closed, live, nodes, draft, ...rest } = old, { pins, closed: shut, ...more } = change, N = Sketch.Nodes;
    const st = { ...rest, ...more, ...draft && { ours: draft }, id: Sketch.newId() };       // ours = made from this proposal
    if (!st.raw) delete st.raw;
    if (kindOf(st) === 'measure') { delete st.corners; return st; }
    let ring = kindOf(st) === 'area' || !!shut;
    if (!st.nodes) {
      if (ring) st.points = seal(st.points);
      ring = isClosed(st.points);
      st.nodes = N.renew(st.points, st.corners ?? [], olds.filter(s => kindOf(s) !== 'measure').map(N.of), FIT * this.unit(), pins);
    } else if (!ring && st.nodes.length > 2 && samePlace(st.nodes[0], st.nodes.at(-1))) { st.nodes = N.shut(st.nodes); ring = true; }
    const flat = N.flatten(st.nodes, ring);
    st.points = flat.points;
    st.corners = flat.corners;
    if (!st.corners.length) delete st.corners;
    if (ring) st.closed = true;
    return st;
  }
  replace(olds, news, more = []) {
    const view = this.host.view();
    this.host.store().change(view, [{ view, remove: olds.map(s => s.id), add: [...news, ...more] }]);
  }
  /* One stroke in the place of another, and it stays chosen. */
  put(old, change) {
    const st = this.make(old, change), chosen = this.selected === old.id, { picked } = this;
    this.replace([old], [st]);
    if (chosen) { this.selected = st.id; this.picked = picked; }
    this.last = st.id;
    this.host.update();
    this.show();
    return st;
  }
  /* After an edit from anywhere (undo too): what was chosen follows the one that took its place. */
  follow(added, removed) {
    // undefined: not touched; null: gone.
    const heir = id => {
      const old = removed.find(s => s.id === id), now = old && added.filter(s => isLine(s) && s.line === old.line);
      return old && ((now.length === 1 ? now[0] : now.find(s => s.points === old.points)) ?? null);
    };
    for (const key of ['selected', 'last']) {
      const now = heir(this[key]);
      if (now === undefined) continue;
      if (key === 'selected' && removed.find(s => s.id === this.selected).nodes?.length !== now?.nodes?.length) this.picked = new Set();
      this[key] = now?.id ?? null;
    }
    this.followPen(added, removed, heir);
    if (!this.chosen?.closed) this.opening = false;
    this.hot = null;
  }
  /* Undo and redo go through the points of the line being drawn, and drawing goes on from there. */
  followPen(added, removed, heir) {
    const { pen } = this;
    if (!pen) return;
    if (!pen.id) {
      const now = added.find(s => s.line === pen.line && s.nodes?.length === 2 && samePlace(s.nodes[0], pen.first));
      if (now) pen.id = this.selected = now.id;
      return;
    }
    const now = heir(pen.id);
    if (now === undefined) return;
    if (!now) {
      const { nodes } = removed.find(s => s.id === pen.id);
      this.pen = pen.before || nodes?.length !== 2 ? null : { ...pen, id: null, first: nodes[0] };
      return;
    }
    pen.id = now.id;
    if (!pen.before) return;
    const { nodes } = ground(now);
    if (nodes.length < pen.base || (nodes.length === pen.base && ![nodes[0], nodes.at(-1)].some(q => samePlace(q, pen.start)))) this.pen = null;
  }
  select(id, picked = []) {
    this.selected = id;
    this.picked = new Set(picked);
    this.opening = false;
    this.host.update();
    this.show();
  }

  /* ---------- the points under the pointer: x, y in css px of the canvas ---------- */

  get editing() { return ['line', 'points'].includes(this.host.settings.tool); }
  /* The lines whose points are shown and can be taken: [{ st, g, small, skip }]; skip = without the ends, so a stroke of the
     brush can go on from there. */
  open() {
    const { tool } = this.host.settings, out = [], st = this.chosen, over = this.find(this.under);
    if (!this.editing || this.opening) return out;
    if (st && kindOf(st) !== 'measure') out.push({ st, g: ground(st), small: false, skip: false });
    if (over && over !== st && !this.pen && kindOf(over) !== 'measure' && (tool === 'line' || over.line === this.host.line().id)) {
      const g = ground(over);
      out.push({ st: over, g, small: true, skip: tool === 'line' && !g.closed });
    }
    return out;
  }
  /* The handles of the one chosen point: [{ side, x, y, x0, y0, u, v }], x, y on the screen, u, v in the picture. */
  stalks() {
    const st = this.chosen;
    if (!st || this.picked.size !== 1 || this.pen || !this.editing || this.opening || kindOf(st) === 'measure') return [];
    const part = this.shown.get(st.id)?.[0], { nodes, closed } = part?.nodes ? part : ground(st), [i] = this.picked, q = nodes[i];
    if (!q) return [];
    const h = Sketch.Nodes.handles(nodes, closed)[i], [x0, y0] = this.to(q.x, q.y);
    return [['a', h.ax, h.ay, closed || i > 0], ['b', h.bx, h.by, closed || i < nodes.length - 1]].flatMap(([side, u, v, there]) => {
      const [x, y] = this.to(u, v);
      return there && dist(x - x0, y - y0) >= STALK ? [{ side, x, y, x0, y0, u, v }] : [];
    });
  }
  /* The point or handle at a place: { st, g, i, side?, u?, v? } or null. */
  grip(x, y) {
    for (const { st, g, small, skip } of this.open()) {
      let best = null, near = small && st.line !== this.host.line().id ? TOUCH : HOLD;
      const brush = small && this.host.settings.tool === 'line';
      g.nodes.forEach((q, i) => {
        if (skip && (!i || i === g.nodes.length - 1)) return;
        const [u, v] = this.to(q.x, q.y), d = dist(u - x, v - y);
        if (d <= near && (!brush || d <= this.room(g, i))) { near = d; best = { st, g, i }; }
      });
      if (!small) for (const s of this.stalks()) {
        const d = dist(s.x - x, s.y - y);
        if (d <= near) { near = d; best = { st, g, i: [...this.picked][0], side: s.side, u: s.u, v: s.v }; }
      }
      if (best) return best;                 // the chosen line comes first
    }
    return null;
  }
  /* How near the brush takes point i: where points are close together there is room to press between them and redraw. */
  room({ nodes, closed }, i) {
    const n = nodes.length, [x, y] = this.to(nodes[i].x, nodes[i].y);
    const next = [i - 1, i + 1].map(k => nodes[closed ? (k + n) % n : k]).filter(Boolean).map(q => { const [u, v] = this.to(q.x, q.y); return dist(u - x, v - y); });
    return Math.max(4, Math.min(...next) / 3);
  }
  /* The line at a place (1/100 px); the chosen one comes first. */
  lineAt(u, v) {
    const reach = GRAB * this.unit();
    let best = null, near = reach;
    for (const s of this.strokes()) {
      if (!meets(s.points, u, v, u, v, reach)) continue;
      const d = away(s.points, u, v);
      if (d <= reach && s.id === this.selected) return s;
      if (d <= near) { near = d; best = s; }
    }
    return best;
  }
  /* The free end of a measure under the pointer. */
  endAt(x, y) {
    const [u, v] = this.at(x, y), measuring = this.host.line().kind === 'measure';
    let best = null, near = GRAB * this.unit();
    for (const st of this.strokes()) {
      if (kindOf(st) !== 'measure' || !(measuring || st.id === this.selected)) continue;
      const [ax, ay, bx, by] = ends(st.points);
      for (const [first, d] of [[true, dist(u - ax, v - ay)], [false, dist(u - bx, v - by)]]) if (d <= near) { near = d; best = { st, first }; }
    }
    return best;
  }
  /* Another open piece of the same line that ends near u, v: { s, nodes } with that end first. */
  sisterAt(st, u, v, reach = REACH) {
    for (const s of this.strokes()) {
      if (s === st || s.line !== st.line || s.closed || kindOf(s) !== 'line') continue;
      const { nodes } = ground(s), near = q => dist(q.x - u, q.y - v) <= reach * this.unit();
      if (near(nodes[0])) return { s, nodes };
      if (near(nodes.at(-1))) return { s, nodes: Sketch.Nodes.reverse(nodes) };
    }
    return null;
  }

  /* ---------- pressing, dragging, letting go ---------- */

  begin(x, y, time, shift) {
    const p = this.at(x, y), { settings } = this.host, measure = this.host.line().kind === 'measure', idle = !this.first && !this.pen;
    const end = idle && this.endAt(x, y), grip = idle && !end && this.grip(x, y);
    this.morph = null;
    if (this.opening) this.work = { kind: 'open', p };
    else if (end) this.work = { kind: 'end', p, ...end };
    else if (grip) this.take(grip, p, shift);
    else if (measure) this.work = { kind: 'measure', p, a: this.first ?? p, b: p };
    else if (shift && !this.pen) this.work = { kind: 'frame', p, a: [x, y], b: [x, y] };
    else if (settings.tool === 'points') this.work = { kind: 'pen', p, q: p, on: idle ? this.bodyAt(p) : null };
    else {
      this.work = { kind: 'free', p, raw: [...p], path: [...p], smooth: settings.when === 'live' && settings.smooth ? new Sketch.Stabiliser(settings.smooth) : null };
      this.work.smooth?.add(x, y, 1, 0, 0);
    }
    this.show();
  }
  take({ st, g, i, side, u, v }, p, shift) {
    if (this.selected !== st.id) { this.host.choose(st.line); this.select(st.id); }
    if (side) { this.work = { kind: 'handle', p, st, g, i, side, dx: u - g.nodes[i].x, dy: v - g.nodes[i].y }; return; }
    // One of several chosen points takes the others along; Shift adds one to them or takes it out.
    const had = this.picked.has(i);
    if (!had) this.picked = new Set(shift ? [...this.picked, i] : [i]);
    this.work = { kind: 'node', p, st, g, i, set: this.picked, shift, had };
    this.host.update();
  }

  move(x, y, time, level, alone) {
    const w = this.work, p = this.at(x, y), unit = this.unit(), N = Sketch.Nodes;
    if (dist(p[0] - w.p[0], p[1] - w.p[1]) > CLICK * unit) w.moved = true;
    if (w.on && w.moved) this.bend(w);
    if (w.kind === 'free') {
      if (dist(p[0] - w.raw.at(-2), p[1] - w.raw.at(-1)) >= .8 * unit) {
        w.raw.push(...p);
        if (!w.smooth) w.path.push(...p);
      }
      // Time stands still for the stabiliser: a line that catches up while the hand rests would follow its shake.
      if (w.smooth) this.lead(w.smooth.add(x, y, 1, 0, 0));
      w.home = this.host.line().kind === 'line' && Sketch.Lines.closes(w.raw, REACH * unit);
    } else if (w.kind === 'measure') w.b = level ? this.level(w.a, p) : p;
    else if (w.kind === 'frame') w.b = [x, y];
    else if (w.kind === 'pen') w.q = p;
    else if (w.moved && w.kind === 'end') {
      const [ax, ay, bx, by] = w.st.points, other = w.first ? [bx, by] : [ax, ay], q = level ? this.level(other, p) : p;
      w.result = { points: w.first ? [...q, ...other] : [...other, ...q] };
      this.shown.set(w.st.id, [w.result]);
    } else if (w.moved && w.kind !== 'open') {
      const dx = p[0] - w.p[0], dy = p[1] - w.p[1], { nodes, closed } = w.g;
      w.result = w.kind === 'node' ? this.dragged(w, dx, dy) : { nodes: N.pull(nodes, closed, w.i, w.side, w.dx + dx, w.dy + dy, alone), closed };
      this.shown.set(w.st.id, [{ ...w.result, ...N.flatten(w.result.nodes, w.result.closed) }]);
    }
    this.show();
  }
  /* By points, the line of the chosen colour under a press between its points. */
  bodyAt(p) {
    const st = this.lineAt(...p);
    return st && st.line === this.host.line().id && kindOf(st) !== 'measure' ? st : null;
  }
  /* Dragging there bends that line with a new point instead of beginning another line on top of it. */
  bend(w) {
    const { on: st, p } = w, g = ground(st), { nodes, index: i } = Sketch.Nodes.insert(g.nodes, g.closed, ...p);
    this.select(st.id, [i]);
    Object.assign(w, { kind: 'node', on: null, st, i, set: this.picked, g: { ...g, nodes } });
  }
  lead(points) { for (const q of points) this.work.path.push(...this.at(q.x, q.y)); }
  /* Level or upright as seen on the screen. */
  level(a, b) {
    const p = this.to(a[0], a[1]), q = this.to(b[0], b[1]);
    return Math.abs(q[0] - p[0]) > Math.abs(q[1] - p[1]) ? this.at(q[0], p[1]) : this.at(p[0], q[1]);
  }
  /* The line with the chosen points moved. An end dropped on the other end closes the line, on another piece joins it. */
  dragged({ st, g, i, set }, dx, dy) {
    const N = Sketch.Nodes, { nodes, closed } = g, last = nodes.length - 1, near = REACH * this.unit();
    if (!closed && set.size === 1 && (i === 0 || i === last)) {
      const x = nodes[i].x + dx, y = nodes[i].y + dy, other = nodes[last - i], to = q => N.move(nodes, false, set, q.x - nodes[i].x, q.y - nodes[i].y);
      if (last > 1 && length(g.points) > 4 * near && dist(other.x - x, other.y - y) <= near) return { nodes: N.shut(to(other)), closed: true, home: other };
      const sister = this.sisterAt(st, x, y), [home] = sister?.nodes ?? [];
      if (sister) return { nodes: N.join(i ? to(home) : N.reverse(to(home)), sister.nodes), closed: false, sister: sister.s, home };
    }
    return { nodes: N.move(nodes, closed, set, dx, dy), closed };
  }

  finish(open) {
    const w = this.work, { result } = w;
    this.work = null;
    this.shown.clear();
    this.show();
    if (w.kind === 'free') { if (length(w.raw) < CLICK * this.unit()) this.click(...w.p); else this.draw(w, open); return; }
    if (w.kind === 'open') return this.openAt(...w.p);
    if (w.kind === 'measure') return this.measured(w);
    if (w.kind === 'frame') return w.moved ? this.framed(w) : void this.click(...w.p);
    if (w.kind === 'pen') return this.point(w);
    if (w.kind === 'node') return result ? this.moved(w) : this.clicked(w);
    if (result) this.put(w.st, result);
    else if (w.kind === 'end') { this.host.choose(w.st.line); this.select(w.st.id); }
  }
  moved({ st, g, result }) {
    const { nodes, closed, sister } = result;
    if (!sister && closed === g.closed) { this.put(st, { nodes, closed }); return; }
    const now = this.make(st, { nodes, closed });
    this.replace(sister ? [st, sister] : [st], [now]);
    this.host.say(sister ? 'joined' : 'closed', { line: this.host.name(st.line) });
    this.last = now.id;
    this.select(now.id);
  }
  /* A click on a point chooses it, a second one turns a corner into a smooth point and back. */
  clicked({ st, g, i, shift, had }) {
    const now = performance.now(), { tap } = this, end = !g.closed && (!i || i === g.nodes.length - 1);
    this.tap = null;
    if (shift) { if (had) this.picked = new Set([...this.picked].filter(k => k !== i)); return this.host.update(); }
    // By points: a click on a free end goes on from there.
    if (end && this.host.settings.tool === 'points') return this.goOn(st, g, i);
    this.picked = new Set([i]);
    if (tap && now - tap.time < TWICE && tap.i === i && tap.id === st.id) { this.put(st, { nodes: Sketch.Nodes.turn(g.nodes, i), closed: g.closed }); return; }
    this.tap = { time: now, i, id: st.id };
    this.host.update();
  }
  /* A frame chooses the points inside it: of the chosen line, else of the line with the most of them. */
  framed({ a, b }) {
    const inside = st => ground(st).nodes.flatMap((q, i) => {
      const [x, y] = this.to(q.x, q.y);
      return (x - a[0]) * (x - b[0]) <= 0 && (y - a[1]) * (y - b[1]) <= 0 ? [i] : [];
    });
    const chosen = this.chosen, some = this.strokes().filter(s => kindOf(s) !== 'measure').map(st => ({ st, list: inside(st) })).filter(q => q.list.length);
    const best = some.find(q => q.st === chosen) ?? some.reduce((m, q) => q.list.length > (m?.list.length ?? 0) ? q : m, null);
    if (!best) return this.host.say('noPoints', {}, true);
    this.host.choose(best.st.line);
    this.select(best.st.id, best.list);
  }
  /* The gesture turned out to be something else: nothing happened. */
  cancel() {
    this.work = this.sweep = null;
    this.shown.clear();
    this.show();
  }

  base(line) {
    const { engine, settings } = this.host;
    const st = { tool: 'line', line: line.id, color: line.color, width: Math.round(settings.lineWidth * engine.unit * 1000) / 1000,
      opacity: 1, layer: engine.layers[0].id, part: null };
    if (line.kind !== 'line') st.kind = line.kind;
    return st;
  }
  /* The strokes a new one takes the place of, when the line may be drawn only once (a pair: once per side). */
  rivals(line, points) {
    if (line.count !== 'one') return [];
    return this.strokes().filter(s => s.line === line.id && kindOf(s) === line.kind &&
      (!line.pair || this.host.side(s.points) === this.host.side(points)));
  }

  draw(w, open) {
    const unit = this.unit(), { settings } = this.host, reach = REACH * unit, L = Sketch.Lines;
    const line = this.host.line(), area = line.kind === 'area', level = settings.smooth, mine = [], others = [];
    for (const s of this.strokes()) {
      if (s.line !== line.id) { if (kindOf(s) !== 'measure') others.push(s); } else if (kindOf(s) === line.kind) mine.push(s);
    }
    mine.sort((a, b) => (b.id === this.selected) - (a.id === this.selected));
    if (w.smooth) for (const q of w.smooth.flush()) w.path.push(...this.at(q.x, q.y));
    let { raw, path } = w;
    if (w.smooth) path = L.settle(path, L.smooth(raw, level, unit).points, 3 * level * unit);
    // An area is first tried as a correction of its rim, then closed.
    const loop = !open && !area && L.closes(raw, reach);
    let met = loop ? null : meet(mine.map(ground), w.smooth ? path : L.smooth(raw, level, unit).points, reach);
    if (met && area && !isClosed(met.points)) met = null;
    if (loop || (area && !met)) { raw = seal(raw); path = seal(path); }
    else if (!met) { raw = unseal(raw); path = unseal(path); }
    const fresh = L.smooth(w.smooth ? path : raw, w.smooth ? 0 : level, unit);
    const base = { ...this.base(line), smooth: level, unit: Math.round(unit * 100) / 100 };
    let st, from = raw, said = loop ? 'closed' : null, gone;
    if (met) {
      gone = met.used.map(g => g.st);
      st = this.make({ ...gone[0], ...base }, { points: met.points, corners: marks(met.points, fresh, ...met.used) }, gone);
      from = meet(met.used, raw, reach)?.points ?? met.points;
      said = st.closed && !gone[0].closed ? 'closed' : gone.length > 1 ? 'joined' : 'fixed';
    } else {
      gone = this.rivals(line, fresh.points);
      if (gone.length) said = 'replaced';
      st = this.make(base, { points: loop ? seal(fresh.points) : area ? fresh.points : unseal(fresh.points), corners: fresh.corners, raw,
        ...w.smooth && { live: true } });
    }
    this.selected = null;
    this.replace(gone, [st]);
    this.last = this.under = st.id;
    if (!w.smooth) this.morph = { id: st.id, from: spread(from, 160), to: spread(st.points, 160), start: performance.now() };
    // Drawn along another line: probably that one was meant.
    const wrong = !met && !area && length(raw) > 4 * reach && others.find(s => apart(s.points, fresh.points) < .6 * reach);
    if (wrong) this.host.say('wrong', { line: line.name, other: this.host.name(wrong.line) }, true);
    else if (said) this.host.say(said, { line: line.name });
    this.host.update();
  }

  measured(w) {
    const line = this.host.line();
    if (dist(w.b[0] - w.a[0], w.b[1] - w.a[1]) < CLICK * this.unit()) {
      // A click: an existing line is chosen, elsewhere the measure begins here and ends with the next click.
      if (this.first) this.first = null;
      else if (!this.click(...w.p)) this.first = w.a;
      this.hover = this.first;
      return this.host.update();
    }
    this.first = this.hover = null;
    const points = [...w.a, ...w.b], gone = this.rivals(line, points), st = this.make(this.base(line), { points });
    this.selected = null;
    this.replace(gone, [st]);
    this.last = st.id;
    if (gone.length) this.host.say('replaced', { line: line.name });
    this.host.update();
  }

  /* The pointer moves without a button. */
  over(x, y, level) {
    const p = this.at(x, y), { hot, under } = this, busy = this.pen || this.first;
    if (this.first) this.hover = level ? this.level(this.first, p) : p;
    else if (this.pen) this.hover = p;
    // The line stays under the pointer while one of its points can still be reached.
    const grip = busy ? null : this.grip(x, y);
    this.under = this.lineAt(...p)?.id ?? (grip?.st.id === under ? under : null);
    const now = busy ? null : this.under === under ? grip : this.grip(x, y);
    this.hot = now && { id: now.st.id, i: now.i, side: now.side };
    if (busy || this.under !== under || ['id', 'i', 'side'].some(k => this.hot?.[k] !== hot?.[k])) { this.show(); this.host.aim?.(); }
  }
  leave() {
    if (!this.under && !this.hot) return;
    this.under = this.hot = null;
    this.show();
  }

  /* Chooses the line at a place (1/100 px), and adds a point to it if it was chosen; true when there is a line. */
  click(x, y) {
    const near = this.lineAt(x, y), best = near ?? this.strokes().findLast(s => kindOf(s) === 'area' && within(s.points, x, y));
    if (near && near.id === this.selected && kindOf(near) !== 'measure' && this.editing) {
      const g = ground(near), { nodes, index } = Sketch.Nodes.insert(g.nodes, g.closed, x, y);
      this.select(this.put(near, { nodes, closed: g.closed }).id, [index]);
      return true;
    }
    if (best) this.host.choose(best.line);
    this.select(best?.id ?? null);
    return !!best;
  }
  /* Delete: the chosen points, or the chosen line when none of its points is. */
  remove() {
    const st = this.chosen;
    if (this.pen) return this.back();
    if (!st) return this.host.say('pickFirst', {}, true);
    if (this.picked.size && kindOf(st) !== 'measure') return this.without(st, this.picked);
    this.selected = null;
    this.replace([st], []);
    this.host.update();
  }
  without(st, set) {
    const g = ground(st), nodes = Sketch.Nodes.remove(g.nodes, g.closed, set);
    if (!nodes) return this.host.say('fewPoints', {}, true);
    if (st.id === this.selected) this.picked = new Set();
    this.put(st, { nodes, closed: g.closed });
  }
  /* The right button on a point removes it. */
  rightClick(x, y) {
    const grip = !this.pen && !this.first && this.grip(x, y);
    if (grip && !grip.side) this.without(grip.st, new Set([grip.i]));
  }

  /* ---------- point by point ---------- */

  /* The nodes of the line being drawn, its growing end last. */
  penNodes() {
    const { pen } = this, st = this.find(pen.id);
    if (!st) return [pen.first];
    const { nodes } = ground(st);
    return pen.start && nodes.length === pen.base && samePlace(nodes[0], pen.start) ? Sketch.Nodes.reverse(nodes) : nodes;
  }
  /* A press with the tool "by points" was let go: a new point, or something with the line under it. */
  point({ p, q, moved }) {
    const { pen } = this, line = this.host.line(), unit = this.unit(), near = a => dist(a.x - p[0], a.y - p[1]) <= HOLD * unit;
    const node = { x: p[0], y: p[1], hand: true }, out = [q[0] - p[0], q[1] - p[1]];
    if (moved) { node.a = out.map(v => -v || 0); node.b = out; }
    if (!pen) {
      if (!moved && this.lineAt(...p)?.line === line.id) { this.click(...p); return; }
      this.pen = { line: line.id, id: null, first: node, before: null };
      this.hover = p;
      return this.select(null);
    }
    const st = this.find(pen.id), nodes = this.penNodes(), last = nodes.at(-1), before = nodes.slice(0, -1);
    if (near(last) && moved) {                                // the last point again, and a curve pulled out of it
      if (st) this.put(st, { nodes: [...before, { ...last, b: out }] });
      else pen.first = { ...last, b: out };
      return;
    }
    if (!st) {
      if (near(last)) return;                                 // the second click of a double click
      const now = this.make({ ...this.base(line), smooth: 0, unit: Math.round(unit * 100) / 100 }, { nodes: [pen.first, node] });
      pen.id = now.id;
      this.replace([], [now]);
      return this.select(now.id);
    }
    if (near(last)) return this.endPen();
    if (near(nodes[0]) && nodes.length > 2) {
      this.put(st, { nodes, closed: true });
      this.endPen();
      return this.host.say('closed', { line: line.name });
    }
    const sister = !moved && kindOf(st) === 'line' && this.sisterAt(st, ...p, HOLD);
    if (sister) {
      const now = this.make(st, { nodes: Sketch.Nodes.join([...nodes, { ...sister.nodes[0], a: undefined, b: undefined }], sister.nodes) });
      pen.id = now.id;
      this.replace([st, sister.s], [now]);
      this.endPen();
      return this.host.say('joined', { line: line.name });
    }
    // A line drawn by hand goes on without a kink.
    const l = last.a && !last.b && last.kind !== 'corner' && dist(...last.a), far = dist(p[0] - last.x, p[1] - last.y) / 3;
    this.put(st, { nodes: [...before, l ? { ...last, b: last.a.map(v => Math.round(-v / l * far) || 0) } : last, node] });
  }
  goOn(st, g, i) {
    this.pen = { line: st.line, id: st.id, first: g.nodes[0], before: st, start: g.nodes[i], base: g.nodes.length };
    this.hover = null;
    this.host.choose(st.line);
    this.select(st.id);
    this.host.say('goOn');
  }
  /* The last point again, a double click, Enter, another tool: the line is done. */
  endPen() {
    const { pen } = this, st = pen && this.find(pen.id);
    if (!pen) return;
    this.pen = this.hover = null;
    if (st) {
      const line = this.host.line(), gone = line.id === st.line ? this.rivals(line, st.points).filter(s => s.id !== st.id) : [];
      if (gone.length) { this.replace(gone, []); this.host.say('replaced', { line: line.name }); }
      this.last = st.id;
      this.select(st.id);
    }
    this.host.update();
    this.show();
  }
  /* Backspace: without the last point. */
  back() {
    const { pen } = this, st = this.find(pen.id), nodes = this.penNodes();
    if (!st) { this.pen = this.hover = null; this.host.update(); return this.show(); }
    if (pen.before && nodes.length <= pen.base) return;
    if (nodes.length > 2) this.put(st, { nodes: nodes.slice(0, -1) });
    else { this.replace([st], []); this.host.update(); }      // its first point stays, see followPen
  }
  /* Esc: the line is as it was before its first point. */
  giveUp() {
    const { pen } = this, st = this.find(pen.id);
    this.pen = this.hover = null;
    if (st && st.id !== pen.before?.id) this.replace([st], pen.before ? [{ ...pen.before, id: Sketch.newId() }] : []);
    this.host.update();
    this.show();
  }

  /* Forgets a measure, a first point or an opening just begun; true when there was one. */
  drop() {
    const begun = this.opening || !!this.first || (!!this.pen && !this.pen.id);
    this.opening = false;
    if (begun) { this.first = this.hover = null; if (!this.pen?.id) this.pen = null; this.host.update(); this.show(); }
    return begun;
  }
  /* Another tool or line is taken. */
  rest() { this.endPen(); this.drop(); this.leave(); }
  /* Esc: gives up the step begun; an opening is done at the old start. */
  escape() {
    if (this.opening) this.openAt();
    else if (this.pen) this.giveUp();
    else if (!this.drop()) this.select(this.picked.size ? this.selected : null);
  }

  /* ---------- closing and opening ---------- */

  get closable() { const st = this.target; return st && kindOf(st) === 'line' ? st : null; }
  bridged(st) {
    const g = ground(st), got = Sketch.Lines.close(g.points, g.corners);
    return { points: seal(got.points), corners: got.corners };
  }
  toggle() {
    this.endPen();
    const st = this.closable;
    if (!st) return this.host.say('pickFirst', {}, true);
    this.shown.clear();
    this.picked = new Set();
    if (!st.closed) { this.put(st, this.bridged(st)); return; }
    this.selected = st.id;
    this.opening = !this.opening;
    if (this.opening) this.host.say('openWhere');
    this.host.update();
    this.show();
  }
  /* Shows what closing would do while the pointer is on its button. */
  preview(on) {
    const st = this.closable;
    if (this.work || this.sweep) return;
    this.shown.clear();
    if (on && st && !st.closed) this.shown.set(st.id, [this.bridged(st)]);
    this.show();
  }
  openAt(x, y) {
    const st = this.closable;
    this.opening = false;
    if (!st?.closed) return;
    const g = ground(st), got = x === undefined ? g : Sketch.Lines.open(g.points, g.corners, x, y);
    this.selected = st.id;
    this.put(st, { points: unseal(got.points), corners: got.corners });
    this.host.say('opened');
  }

  /* ---------- the slider ---------- */

  smooth(level, done) {
    const st = this.target;
    if (!st) return;
    this.morph = null;
    this.shown.clear();
    this.show();
    if (st.smooth === level) return;
    const { nodes, closed, points } = ground(st), unit = st.unit ?? this.unit(), raw = closed ? seal(st.raw ?? points) : unseal(st.raw ?? points);
    const now = { nodes: Sketch.Nodes.resmooth(raw, nodes, closed, level, unit, FIT * unit), closed };
    this.picked = new Set();
    if (done) this.put(st, { ...now, raw, smooth: level });
    else this.shown.set(st.id, [{ ...now, ...Sketch.Nodes.flatten(now.nodes, closed) }]);
  }

  /* ---------- eraser and smoothing brush: one sweep = one undo step ---------- */

  hits(st, x, y, radius) {                // picture px, for the eraser of whole lines
    const r = Math.max(radius * 100, 4 * this.unit());
    return meets(st.points, x * 100, y * 100, x * 100, y * 100, r) && away(st.points, x * 100, y * 100) <= r;
  }
  start() { this.sweep = new Map(); this.place = null; this.morph = null; }
  /* Works on every line from the last place to x, y (picture px); radius in picture px. */
  sweepTo(tool, x, y, radius) {
    const u = x * 100, v = y * 100, r = Math.max(radius * 100, 3 * this.unit()), [a, b] = this.place ?? [u, v];
    this.place = [u, v];
    for (const st of this.strokes()) {
      const measure = kindOf(st) === 'measure';
      if (measure && tool === 'rub') continue;
      const old = this.sweep.get(st.id) ?? (meets(st.points, a, b, u, v, r + 100) ? [ground(st)] : []);
      let touched = false;
      const now = old.flatMap(piece => {
        if (!meets(piece.points, a, b, u, v, r)) return [piece];
        const out = tool === 'erase' ? this.cut(piece, [a, b, u, v], r) : this.rub(piece, a, b, u, v, r);
        if (out.length === 1 && equal(out[0].points, piece.points)) return [piece];
        touched = true;
        return measure ? [] : out;
      });
      if (touched) { this.sweep.set(st.id, now); this.shown.set(st.id, now); this.show(); }
    }
  }
  cut(piece, path, r) {
    return Sketch.Lines.cut(piece.points, path.map(Math.round), r).map(({ points }) => ({ points, corners: marks(points, piece) }));
  }
  rub(piece, a, b, u, v, r) {
    const n = Math.max(1, Math.round(dist(u - a, v - b) / (r / 4)));
    let now = piece;
    for (let i = 1; i <= n; i++) now = Sketch.Lines.rub(now.points, now.corners, a + (u - a) * i / n, b + (v - b) * i / n, r, DAB);
    return [{ points: now.points, corners: now.corners }];
  }
  /* more: strokes that belong to the same step (the eraser line of the notes). */
  end(more = []) {
    const done = this.sweep;
    this.sweep = null;
    this.shown.clear();
    const olds = this.strokes().filter(s => done?.has(s.id));
    if (olds.length || more.length) this.replace(olds, olds.flatMap(s => done.get(s.id).map(({ points, corners }) => this.make(s, { points, corners }))), more);
    this.host.update();
    this.show();
  }

  /* ---------- pulling a line with a round brush: one drag = one undo step ---------- */

  /* x, y in css px; radius in picture px; all = every line under the brush, else the chosen or the nearest one. */
  hold(x, y, radius, all) {
    const [u, v] = this.at(x, y), r = Math.max(radius * 100, 3 * this.unit()), list = this.strokes(), { chosen } = this;
    let use = all ? list : chosen ? [chosen] : [], near = r;
    if (!all && !chosen) for (const s of list) {
      const d = meets(s.points, u, v, u, v, near) ? away(s.points, u, v) : Infinity;
      if (d < near) { near = d; use = [s]; }
    }
    const parts = use.flatMap(st => { const held = Sketch.Nodes.seize(ground(st), u, v, r); return held ? [{ st, held }] : []; });
    this.morph = null;
    this.work = { kind: 'pull', p: [u, v], parts };
  }
  pull(x, y) {
    const w = this.work, [u, v] = this.at(x, y), dx = u - w.p[0], dy = v - w.p[1];
    if (dist(dx, dy) > 2 * this.unit()) w.moved = true;
    if (!w.moved) return;
    for (const part of w.parts) { part.now = Sketch.Nodes.drag(part.held, dx, dy); this.shown.set(part.st.id, [part.now]); }
    this.show();
  }
  letGo() {
    const { parts, moved, p } = this.work, olds = parts.map(q => q.st), i = olds.findIndex(s => s.id === this.selected);
    this.cancel();
    if (!moved) { this.click(...p); return; }
    if (!olds.length) return this.host.say(this.chosen ? 'pullChosen' : 'pullNear', {}, true);
    const news = parts.map(({ st, now }) => this.make(st, now));
    this.replace(olds, news);
    if (i >= 0) { this.selected = news[i].id; this.picked = new Set(); }
    this.last = news.at(-1).id;
    this.host.update();
    this.show();
  }

  /* ---------- showing ---------- */

  /* px = picture px per screen px. Returns true while something still moves by itself. */
  paint(ctx, px) {
    const { settings, engine } = this.host, width = settings.lineWidth * px, line = this.host.line(), w = this.work, labels = [], squares = [];
    ctx.lineCap = ctx.lineJoin = 'round';
    const stroke = (path, color, size) => {
      ctx.strokeStyle = '#000a'; ctx.lineWidth = size + 2 * px; ctx.stroke(path);
      ctx.strokeStyle = color; ctx.lineWidth = size; ctx.stroke(path);
    };
    const fill = (path, color) => { ctx.globalAlpha = .28; ctx.fillStyle = color; ctx.fill(path); ctx.globalAlpha = 1; };
    const now = this.morph ? (performance.now() - this.morph.start) / MORPH : 1;
    if (now >= 1) this.morph = null;
    for (const st of this.strokes()) {
      const measure = kindOf(st) === 'measure', parts = this.morph?.id === st.id
        ? [{ points: this.morph.from.map((v, i) => v + (this.morph.to[i] - v) * (1 - (1 - now) ** 2)) }] : this.shown.get(st.id) ?? [st];
      for (const part of parts) {
        const path = curve(part);
        if (kindOf(st) === 'area') fill(path, st.color);
        if (st.id === this.selected) {
          ctx.strokeStyle = '#000'; ctx.lineWidth = width + 8 * px; ctx.stroke(path);
          ctx.strokeStyle = '#fff'; ctx.lineWidth = width + 5 * px; ctx.stroke(path);
        }
        if (st.draft) ctx.setLineDash([9 * px, 6 * px]);
        stroke(path, st.color, width);
        ctx.setLineDash([]);
        if (measure) { labels.push([part.points, st.color]); squares.push([part.points, st.color]); }
      }
    }
    const begun = w?.kind === 'measure' ? [...w.a, ...w.b] : this.first && !w ? [...this.first, ...this.hover] : null;
    if (begun) {
      stroke(polyline(begun, 100), line.color, width);
      labels.push([begun, line.color]);
      squares.push([begun, line.color]);
    }
    if (w?.kind === 'free') {
      const path = polyline(w.path, 100);
      if (line.kind === 'area') fill(path, line.color);
      stroke(path, line.color, width);
    }
    const tail = this.pen && this.tail();
    if (tail) { ctx.globalAlpha = .7; stroke(curve(tail), line.color, width); ctx.globalAlpha = 1; }
    // Points, lengths and the ring at the start have a fixed size on the screen and stand upright.
    ctx.save();
    ctx.setTransform(engine.ratio, 0, 0, engine.ratio, 0, 0);
    for (const [p, color] of squares) for (const [x, y] of [this.to(p[0], p[1]), this.to(p.at(-2), p.at(-1))]) dot(ctx, x, y, 4.5, color, true);
    if (!this.morph && w?.kind !== 'free') this.points(ctx);
    const home = w?.home ? w.raw : w?.result?.home && [w.result.home.x, w.result.home.y];
    if (home) ringAt(ctx, ...this.to(home[0], home[1]));
    if (w?.kind === 'frame') {
      const frame = [Math.min(w.a[0], w.b[0]), Math.min(w.a[1], w.b[1]), Math.abs(w.b[0] - w.a[0]), Math.abs(w.b[1] - w.a[1])];
      ctx.fillStyle = '#ffffff22'; ctx.fillRect(...frame);
      for (const [color, size] of [['#000', 3], ['#fff', 1]]) { ctx.strokeStyle = color; ctx.lineWidth = size; ctx.strokeRect(...frame); }
    }
    for (const [p, color] of labels) this.label(ctx, this.to(p[0], p[1]), this.to(p[2], p[3]), this.host.text(p), color);
    ctx.restore();
    return !!this.morph;
  }
  /* The line on its way from the last point to the pointer. */
  tail() {
    const { hover, work } = this, nodes = this.penNodes(), last = nodes.at(-1), [x, y] = work?.kind === 'pen' ? work.p : hover ?? [last.x, last.y];
    if (last.x === x && last.y === y) return null;
    const next = { x, y, ...work?.moved && { a: [x - work.q[0], y - work.q[1]] } }, { points, at } = Sketch.Nodes.flatten([...nodes.slice(-2), next], false);
    return points.length - 2 * at.at(-2) >= 4 ? { points: points.slice(2 * at.at(-2)) } : null;
  }
  /* The points of the lines, and what is being placed. */
  points(ctx) {
    const { hot, pen, work, picked } = this, wire = (a, b) => {
      for (const [color, size] of [['#000', 3.5], ['#fff', 1.5]]) { ctx.strokeStyle = color; ctx.lineWidth = size; ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.stroke(); }
    };
    for (const { st, g, small, skip } of this.open().reverse()) {
      const part = this.shown.get(st.id)?.[0], { nodes } = part?.nodes ? part : g;
      if (part && !part.nodes) continue;
      if (!small) for (const s of this.stalks()) {
        wire([s.x0, s.y0], [s.x, s.y]);
        dot(ctx, s.x, s.y, hot?.side === s.side ? 6 : 4.5, '#fff');
      }
      nodes.forEach((q, i) => {
        if (skip && (!i || i === nodes.length - 1)) return;
        const warm = hot && !hot.side && hot.id === st.id && hot.i === i, on = !small && picked.has(i);
        dot(ctx, ...this.to(q.x, q.y), (small ? 3 : 4.5) + (warm ? 2.5 : 0), on ? '#fff' : st.color, q.kind === 'corner', on);
      });
    }
    if (!pen) return;
    const nodes = this.penNodes(), color = this.host.line().color, first = this.to(nodes[0].x, nodes[0].y), at = this.hover && this.to(...this.hover);
    if (!pen.id) dot(ctx, ...first, 4.5, color);
    if (at && nodes.length > 2 && dist(at[0] - first[0], at[1] - first[1]) <= HOLD) ringAt(ctx, ...first);
    if (work?.kind !== 'pen') return;
    const [u, v] = this.to(...work.p), [a, b] = this.to(...work.q);
    if (work.moved) {
      wire([2 * u - a, 2 * v - b], [a, b]);
      for (const q of [[a, b], [2 * u - a, 2 * v - b]]) dot(ctx, ...q, 4.5, '#fff');
    }
    dot(ctx, u, v, 4.5, color);
  }
  /* Would a box (css px) cover a point or a handle that can be taken? */
  covers(x, y, w, h) {
    const st = this.chosen, inside = (u, v) => u >= x - HOLD && u <= x + w + HOLD && v >= y - HOLD && v <= y + h + HOLD;
    return !!st && kindOf(st) !== 'measure' && (ground(st).nodes.some(q => inside(...this.to(q.x, q.y))) || this.stalks().some(s => inside(s.x, s.y)));
  }
  /* The length beside the middle of a measure, always on its upper or right side. */
  label(ctx, [ax, ay], [bx, by], text, color) {
    ctx.font = '600 13px system-ui, "Segoe UI", sans-serif';
    const wide = ctx.measureText(text).width + 12, l = dist(bx - ax, by - ay) || 1;
    let nx = (by - ay) / l, ny = -(bx - ax) / l;
    if (ny > .01 || (Math.abs(ny) <= .01 && nx < 0)) { nx = -nx; ny = -ny; }
    const x = (ax + bx) / 2 + nx * (wide / 2 + 10), y = (ay + by) / 2 + ny * 22;
    ctx.fillStyle = '#1b1b1be6';
    ctx.beginPath(); ctx.roundRect(x - wide / 2, y - 11, wide, 22, 5); ctx.fill();
    ctx.fillStyle = color;
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(text, x, y + .5);
  }
}

/* ---------- drawing helpers (browser only) ---------- */

function dot(ctx, x, y, r, color, square, strong) {
  ctx.beginPath();
  if (square) ctx.rect(x - r, y - r, 2 * r, 2 * r); else ctx.arc(x, y, r, 0, 7);
  ctx.fillStyle = color; ctx.strokeStyle = '#000'; ctx.lineWidth = strong ? 3 : 1.5;
  ctx.fill(); ctx.stroke();
}
function ringAt(ctx, x, y) {
  for (const [color, size] of [['#000', 6], ['#fff', 3]]) { ctx.strokeStyle = color; ctx.lineWidth = size; ctx.beginPath(); ctx.arc(x, y, 12, 0, 7); ctx.stroke(); }
}
function polyline(p, k) {
  const path = new Path2D();
  path.moveTo(p[0] / k, p[1] / k);
  for (let i = 2; i < p.length; i += 2) path.lineTo(p[i] / k, p[i + 1] / k);
  return path;
}

const paths = new WeakMap();
/* The curve through the points (the one of curve.js), so a line stays round at any zoom; corners stay sharp. */
function curve({ points: p, corners }) {
  let path = paths.get(p);
  if (path) return path;
  paths.set(p, path = new Path2D());
  const { handle, mirror } = globalThis.Curve, n = p.length / 2, at = i => ({ x: p[2 * i] / 100, y: p[2 * i + 1] / 100 });
  const sharp = new Set(corners), loop = isClosed(p);
  path.moveTo(p[0] / 100, p[1] / 100);
  for (let i = 0; i < n - 1; i++) {
    const p1 = at(i), p2 = at(i + 1);
    const before = !sharp.has(i) && (i ? at(i - 1) : loop && at(n - 2));
    const after = !sharp.has(i + 1) && (i + 2 < n ? at(i + 2) : loop && !sharp.has(0) && at(1));
    const b1 = handle(before || mirror(p1, p2), p1, p2), b2 = handle(after || mirror(p2, p1), p2, p1);
    path.bezierCurveTo(b1.x, b1.y, b2.x, b2.y, p2.x, p2.y);
  }
  return path;
}

Sketch.Trace = Trace;
Sketch.isLine = isLine;
Sketch.kindOf = kindOf;
})();
