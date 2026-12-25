'use strict';
/* The outline on the sketch screen: strokes with tool "line" that belong to a named line. Drawing, correcting by drawing
   over, measuring, cutting, rubbing smooth, closing, choosing, and showing them. The geometry itself is in lines.js.
   Stroke: { id, tool: 'line', line, kind?: 'measure' | 'area', color, width, opacity, layer, part, points, corners?,
   closed?, raw?, smooth?, live?, unit? }. A closed one ends exactly in its first point, an open one never does.
   raw = the hand's path the slider smooths again from; it is left out where the line was changed afterwards (cut,
   rubbed, drawn over): from then on what is seen is the ground. unit = 1/100 px per screen px at drawing time. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};
const REACH = 14;                // screen px: so near counts as "on the line" or "at its end"
const GRAB = 10, CLICK = 5;      // screen px: choosing by a click; a shorter way is a click, not a line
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

/* What a new stroke does to the strokes of its own line: { points, used: [strokes it takes the place of] } or null. */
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

/* An end of the line taken to u, v: the line follows, less and less along its way. */
function bend(p, first, u, v, unit) {
  const total = length(p), i0 = first ? 0 : p.length - 2, dx = u - p[i0], dy = v - p[i0 + 1];
  const far = Math.min(total * .6, Math.max(60 * unit, 1.5 * dist(dx, dy))), out = p.slice();
  for (let i = i0, l = 0; ;) {
    const w = Math.max(0, 1 - l / far), k = w * w * (3 - 2 * w);
    out[i] = Math.round(p[i] + dx * k);
    out[i + 1] = Math.round(p[i + 1] + dy * k);
    const j = i + (first ? 2 : -2);
    if (j < 0 || j >= p.length || !w) break;
    l += dist(p[j] - p[i], p[j + 1] - p[i + 1]);
    i = j;
  }
  return out;
}

/* host: engine, settings, store(), view(), line() -> { id, name, color, kind, count, pair }, name(id), choose(line id),
   side(points), text(points of a measure), pointLines(), say(key, args, warn), update() */
class Trace {
  constructor(host) {
    this.host = host;
    this.shown = new Map();              // stroke id -> [{ points, corners? }] shown instead while a tool is at work
    this.clear();
  }
  /* Another view or object. */
  clear() {
    this.selected = this.last = null;    // stroke ids
    this.work = this.sweep = this.morph = null;
    this.first = this.hover = null;      // a measure begun with a click, and where its other end would be
    this.opening = false;                // the next click opens the closed line
    this.shown.clear();
  }

  strokes() { return this.host.store().strokes(this.host.view()).filter(isLine); }
  unit() { return 100 / this.host.engine.cam.s; }
  at(x, y) { return this.host.engine.toPicture(x, y).map(v => Math.round(v * 100)); }
  find(id) { return id ? this.strokes().find(s => s.id === id) ?? null : null; }
  get chosen() { return this.find(this.selected); }
  /* The line the smoothing slider and "close" work on. */
  get target() {
    const st = this.chosen ?? this.find(this.last);
    return st && kindOf(st) !== 'measure' ? st : null;
  }
  show() { this.host.engine.askLines(); }

  make(old, change) {
    const { raw, corners, closed, live, ...rest } = old, st = { ...rest, ...change, id: Sketch.newId() };
    if (kindOf(st) === 'area') st.points = seal(st.points);
    st.corners = (st.corners ?? []).filter(i => i < st.points.length / 2);
    if (!st.corners.length) delete st.corners;
    if (!st.raw) delete st.raw;
    if (isClosed(st.points)) st.closed = true;
    return st;
  }
  replace(olds, news, more = []) {
    const view = this.host.view();
    this.host.store().change(view, [{ view, remove: olds.map(s => s.id), add: [...news, ...more] }]);
  }
  /* One stroke in the place of another, and it stays chosen. */
  put(old, change) {
    const st = this.make(old, change), chosen = this.selected === old.id;
    this.replace([old], [st]);
    if (chosen) this.selected = st.id;
    this.last = st.id;
    this.host.update();
    this.show();
  }
  /* After an edit from anywhere (undo too): what was chosen follows the one that took its place. */
  follow(added, removed) {
    for (const key of ['selected', 'last']) {
      const old = removed.find(s => s.id === this[key]), now = old && added.filter(s => isLine(s) && s.line === old.line);
      if (old) this[key] = (now.length === 1 ? now[0] : now.find(s => s.points === old.points))?.id ?? null;
    }
    if (!this.chosen?.closed) this.opening = false;
  }
  select(id) {
    this.selected = id;
    this.opening = false;
    this.host.update();
    this.show();
  }

  /* ---------- drawing: x, y in css px of the canvas ---------- */

  /* The free end under the pointer: of the chosen line, or of any measure while measuring. */
  endAt(x, y) {
    const [u, v] = this.at(x, y), measuring = this.host.line().kind === 'measure';
    let best = null, near = GRAB * this.unit();
    for (const st of this.strokes()) {
      if (st.closed || !(st.id === this.selected || (measuring && kindOf(st) === 'measure'))) continue;
      const [ax, ay, bx, by] = ends(st.points);
      for (const [first, d] of [[true, dist(u - ax, v - ay)], [false, dist(u - bx, v - by)]]) if (d <= near) { near = d; best = { st, first }; }
    }
    return best;
  }

  begin(x, y, time) {
    const p = this.at(x, y), { settings } = this.host, line = this.host.line(), end = !this.first && this.endAt(x, y);
    this.morph = null;
    if (this.opening) this.work = { kind: 'open', p };
    else if (end) this.work = { kind: 'end', p, ...end };
    else if (line.kind === 'measure') this.work = { kind: 'measure', p, a: this.first ?? p, b: p };
    else {
      this.work = { kind: 'free', p, raw: [...p], path: [...p], smooth: settings.when === 'live' && settings.smooth ? new Sketch.Stabiliser(settings.smooth) : null };
      this.work.smooth?.add(x, y, 1, 0, 0);
    }
    this.show();
  }

  move(x, y, time, level) {
    const w = this.work, p = this.at(x, y), unit = this.unit();
    if (dist(p[0] - w.p[0], p[1] - w.p[1]) > CLICK * unit) w.moved = true;
    if (w.kind === 'free') {
      if (dist(p[0] - w.raw.at(-2), p[1] - w.raw.at(-1)) >= .8 * unit) {
        w.raw.push(...p);
        if (!w.smooth) w.path.push(...p);
      }
      // Time stands still for the stabiliser: a line that catches up while the hand rests would follow its shake.
      if (w.smooth) this.lead(w.smooth.add(x, y, 1, 0, 0));
      w.home = this.host.line().kind === 'line' && Sketch.Lines.closes(w.raw, REACH * unit);
    } else if (w.kind === 'measure') w.b = level ? this.level(w.a, p) : p;
    else if (w.kind === 'end' && w.moved) {
      w.result = this.pulled(p, level);
      this.shown.set(w.st.id, [{ points: w.result.points, corners: w.st.corners }]);
    }
    this.show();
  }
  lead(points) { for (const q of points) this.work.path.push(...this.at(q.x, q.y)); }
  /* Level or upright as seen on the screen. */
  level(a, b) {
    const { engine } = this.host, p = engine.toScreen(a[0] / 100, a[1] / 100), q = engine.toScreen(b[0] / 100, b[1] / 100);
    return Math.abs(q[0] - p[0]) > Math.abs(q[1] - p[1]) ? this.at(q[0], p[1]) : this.at(p[0], q[1]);
  }
  /* The line with the end being dragged; near its other end or the end of a sister piece it is drawn there. */
  pulled(p, level) {
    const { st, first } = this.work, unit = this.unit(), [ax, ay, bx, by] = ends(st.points), other = first ? [bx, by] : [ax, ay];
    if (kindOf(st) === 'measure') {
      const q = level ? this.level(other, p) : p;
      return { points: first ? [...q, ...other] : [...other, ...q] };
    }
    const near = q => dist(q[0] - p[0], q[1] - p[1]) <= REACH * unit;
    if (length(st.points) > 4 * REACH * unit && near(other)) return { points: bend(st.points, first, ...other, unit) };
    for (const s of this.strokes()) {
      if (s === st || s.line !== st.line || s.closed || kindOf(s) !== 'line') continue;
      const [cx, cy, dx, dy] = ends(s.points), q = [[cx, cy], [dx, dy]].find(near);
      if (q) return { points: bend(st.points, first, ...q, unit), sister: s };
    }
    return { points: bend(st.points, first, ...p, unit) };
  }

  finish(open) {
    const w = this.work;
    this.work = null;
    this.shown.clear();
    this.show();
    if (w.kind === 'free') { if (length(w.raw) < CLICK * this.unit()) this.click(...w.p); else this.draw(w, open); return; }
    if (w.kind === 'open') return this.openAt(...w.p);
    if (w.kind === 'measure') return this.measured(w);
    if (!w.result) { this.host.choose(w.st.line); return this.select(w.st.id); }
    const { points, sister } = w.result, joined = sister && Sketch.Lines.join(points, sister.points);
    if (!joined) return this.put(w.st, { points, corners: w.st.corners });
    const st = this.make(w.st, { points: joined, corners: marks(joined, { points, corners: w.st.corners }, sister) });
    this.replace([w.st, sister], [st]);
    this.host.say('joined', { line: this.host.name(st.line) });
    this.last = st.id;
    this.select(st.id);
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
    let met = loop ? null : meet(mine, w.smooth ? path : L.smooth(raw, level, unit).points, reach);
    if (met && area && !isClosed(met.points)) met = null;
    if (loop || (area && !met)) { raw = seal(raw); path = seal(path); }
    else if (!met) { raw = unseal(raw); path = unseal(path); }
    const fresh = L.smooth(w.smooth ? path : raw, w.smooth ? 0 : level, unit);
    const base = { ...this.base(line), smooth: level, unit: Math.round(unit * 100) / 100 };
    let st, from = raw, said = loop ? 'closed' : null, gone;
    if (met) {
      gone = met.used;
      st = this.make({ ...gone[0], ...base }, { points: met.points, corners: marks(met.points, fresh, ...gone) });
      from = meet(gone, raw, reach)?.points ?? met.points;
      said = st.closed && !gone[0].closed ? 'closed' : gone.length > 1 ? 'joined' : 'fixed';
    } else {
      gone = this.rivals(line, fresh.points);
      if (gone.length) said = 'replaced';
      st = this.make(base, { points: loop ? seal(fresh.points) : area ? fresh.points : unseal(fresh.points), corners: fresh.corners, raw,
        ...w.smooth && { live: true } });
    }
    this.selected = null;
    this.replace(gone, [st]);
    this.last = st.id;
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
    if (!this.first) return;
    const p = this.at(x, y);
    this.hover = level ? this.level(this.first, p) : p;
    this.show();
  }

  /* Chooses the line at a place (1/100 px); true when there is one. */
  click(x, y) {
    let best = null, near = GRAB * this.unit();
    for (const s of this.strokes()) {
      const d = away(s.points, x, y);
      if (d <= near) { near = d; best = s; }
    }
    best ??= this.strokes().findLast(s => kindOf(s) === 'area' && within(s.points, x, y));
    if (best) this.host.choose(best.line);
    this.select(best?.id ?? null);
    return !!best;
  }
  remove() {
    const st = this.chosen;
    if (!st) return this.host.say('pickFirst', {}, true);
    this.selected = null;
    this.replace([st], []);
    this.host.update();
  }
  /* Forgets a measure or an opening just begun; true when there was one. */
  drop() {
    const begun = this.opening || !!this.first;
    this.opening = false;
    this.first = this.hover = null;
    if (begun) { this.host.update(); this.show(); }
    return begun;
  }
  /* Esc: gives up the step begun; an opening is done at the old start. */
  escape() {
    if (this.opening) this.openAt();
    else if (!this.drop()) this.select(null);
  }

  /* ---------- closing and opening ---------- */

  get closable() { const st = this.target; return st && kindOf(st) === 'line' ? st : null; }
  bridged(st) {
    const got = Sketch.Lines.close(st.points, st.corners ?? []);
    return { points: seal(got.points), corners: got.corners };
  }
  toggle() {
    const st = this.closable;
    if (!st) return this.host.say('pickFirst', {}, true);
    this.shown.clear();
    if (!st.closed) return this.put(st, this.bridged(st));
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
    const got = x === undefined ? st : Sketch.Lines.open(st.points, st.corners ?? [], x, y);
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
    const raw = st.raw ?? st.points, now = Sketch.Lines.smooth(raw, level, st.unit ?? this.unit());
    now.points = st.closed ? seal(now.points) : unseal(now.points);
    if (done) this.put(st, { ...now, raw, smooth: level });
    else this.shown.set(st.id, [now]);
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
      const old = this.sweep.get(st.id) ?? [{ points: st.points, corners: st.corners ?? [] }];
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
    return [now];
  }
  /* more: strokes that belong to the same step (the eraser line of the notes). */
  end(more = []) {
    const done = this.sweep;
    this.sweep = null;
    this.shown.clear();
    const olds = this.strokes().filter(s => done?.has(s.id));
    if (olds.length || more.length) this.replace(olds, olds.flatMap(s => done.get(s.id).map(q => this.make(s, q))), more);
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
    if (settings.points) {
      ctx.setLineDash([6 * px, 6 * px]);
      ctx.globalAlpha = .85;
      for (const l of this.host.pointLines()) stroke(polyline(l.points, 1), l.color, 1.5 * px);
      ctx.globalAlpha = 1;
      ctx.setLineDash([]);
    }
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
        stroke(path, st.color, width);
        if (measure) labels.push([part.points, st.color]);
        if (measure || (st.id === this.selected && !isClosed(part.points))) squares.push([part.points, st.color]);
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
    // Handles, lengths and the ring at the start have a fixed size on the screen and stand upright.
    ctx.save();
    ctx.setTransform(engine.ratio, 0, 0, engine.ratio, 0, 0);
    const to = (x, y) => engine.toScreen(x / 100, y / 100);
    for (const [p, color] of squares) for (const [x, y] of [to(p[0], p[1]), to(p.at(-2), p.at(-1))]) {
      ctx.fillStyle = color; ctx.strokeStyle = '#000'; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.rect(x - 4.5, y - 4.5, 9, 9); ctx.fill(); ctx.stroke();
    }
    if (w?.home) {
      const [x, y] = to(w.raw[0], w.raw[1]);
      for (const [color, size] of [['#000', 6], ['#fff', 3]]) { ctx.strokeStyle = color; ctx.lineWidth = size; ctx.beginPath(); ctx.arc(x, y, 12, 0, 7); ctx.stroke(); }
    }
    for (const [p, color] of labels) this.label(ctx, to(p[0], p[1]), to(p[2], p[3]), this.host.text(p), color);
    ctx.restore();
    return !!this.morph;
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

/* ---------- paths (browser only) ---------- */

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
