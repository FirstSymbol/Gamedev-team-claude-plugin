'use strict';
/* Shows picture, ink and the live stroke on three canvases laid over each other.
   Ink of every layer is kept as bitmaps ("sheets"): one sharp at the size of the window for the present camera, one of
   the whole picture. While the canvas moves the ready bitmaps are moved too; the sharp one is redrawn in small slices
   when it stands still. So a new stroke never costs more because there are thousands of old ones. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};
const B = Sketch.Brushes;
const WHOLE = 2048;             // px, long side of the whole-picture bitmap
const SLICE = 7, CHUNK = 120;   // ms and strokes per frame while a bitmap is redrawn
const RECENT = 100;             // new strokes whose undo is a copy from the kept ground
const AT_ONCE = 120;            // strokes redrawn within one frame after a change in the middle
const STILL = 90;              // ms without camera movement before the sharp bitmap is redrawn

class Engine {
  constructor({ picture, ink, lines, live }) {
    this.canvas = { picture, ink, lines, live };
    this.ctx = { picture: picture.getContext('2d'), ink: ink.getContext('2d'), lines: lines.getContext('2d'), live: live.getContext('2d') };
    this.buffer = new OffscreenCanvas(1, 1);
    this.buf = this.buffer.getContext('2d');
    this.cam = { s: 1, x: 0, y: 0, rot: 0, flip: 1 };
    this.layers = [];
    this.view = null; this.image = null; this.list = () => [];
    this.sharp = null; this.next = null; this.spare = [];
    this.wholes = new Map();
    this.drawing = null;
    this.queued = false;
    this.moved = 0;
    this.need = { picture: true, ink: true };
    this.times = [];                       // ms from a pointer event to the end of its frame
  }

  /* ---------- camera: picture px <-> css px of the canvas ---------- */

  matrix(k = 1) {
    const { s, x, y, rot, flip } = this.cam, c = Math.cos(rot) * s * k, n = Math.sin(rot) * s * k;
    return [c * flip, n * flip, -n, c, x * k, y * k];
  }
  toPicture(px, py) {
    const [a, b, c, d, e, f] = this.matrix(), q = a * d - b * c;
    return [(d * (px - e) - c * (py - f)) / q, (a * (py - f) - b * (px - e)) / q];
  }
  toScreen(x, y) {
    const [a, b, c, d, e, f] = this.matrix();
    return [a * x + c * y + e, b * x + d * y + f];
  }
  move(change) {
    if (this.drawing) return;
    Object.assign(this.cam, change);
    this.moved = performance.now();
    if (this.next) { this.reuse(this.next); this.next = null; }
    this.need.picture = this.need.ink = this.need.lines = true;
    this.ask();
    this.onmove?.();
  }
  /* Scale limits follow the picture, so small pictures can be enlarged as much as big ones. */
  limits() { return [this.fitted * .2, Math.max(this.fitted * 40, 8)]; }
  zoom(px, py, k) {
    const [lo, hi] = this.limits(), s = B.clamp(this.cam.s * k, lo, hi), q = s / this.cam.s;
    this.move({ s, x: px - (px - this.cam.x) * q, y: py - (py - this.cam.y) * q });
  }
  turn(px, py, angle) {
    const c = Math.cos(angle), n = Math.sin(angle), dx = this.cam.x - px, dy = this.cam.y - py;
    this.move({ rot: Math.atan2(Math.sin(this.cam.rot + angle), Math.cos(this.cam.rot + angle)),
      x: px + c * dx - n * dy, y: py + n * dx + c * dy });
  }
  flip() { this.move({ rot: -this.cam.rot, flip: -this.cam.flip, x: this.w - this.cam.x }); }
  fit() {
    const { width: w, height: h } = this.view, c = Math.abs(Math.cos(this.cam.rot)), n = Math.abs(Math.sin(this.cam.rot));
    const s = Math.min(this.w / (w * c + h * n), this.h / (w * n + h * c)) * .96 || 1;
    this.fitted = Math.min(this.w / w, this.h / h) * .96 || 1;
    this.cam.s = s;
    this.center();
  }
  center() {
    const { width: w, height: h } = this.view, [a, b, c, d] = this.matrix();
    this.move({ x: this.w / 2 - (a * w + c * h) / 2, y: this.h / 2 - (b * w + d * h) / 2 });
  }

  /* ---------- size, view ---------- */

  resize(w, h, ratio) {
    if (w === this.w && h === this.h && ratio === this.ratio) return;
    const old = this.w ? this.toPicture(this.w / 2, this.h / 2) : null;
    Object.assign(this, { w, h, ratio });
    for (const c of [...Object.values(this.canvas), this.buffer]) { c.width = Math.round(w * ratio); c.height = Math.round(h * ratio); }
    this.next = null;
    this.spare = [];
    this.stale = !!this.sharp;                // still good to look at until the new size is drawn
    if (old && this.view) {
      const [x, y] = this.toScreen(...old);
      this.fitted = Math.min(w / this.view.width, h / this.view.height) * .96 || 1;
      this.move({ x: this.cam.x + w / 2 - x, y: this.cam.y + h / 2 - y });
      this.paintPicture();
      this.paintInk();
      this.paintLines();
    }
  }
  reuse(sheet) { if (sheet && sheet.w === this.canvas.ink.width && sheet.h === this.canvas.ink.height) this.spare.push(sheet); }

  /* list() returns the strokes of the view in drawing order. */
  show(key, view, image, list, layers) {
    Object.assign(this, { key, view, image, list, layers });
    this.unit = Math.max(view.width / 1.4, view.height) / 1000;    // one "point" of brush size, about 1 px at whole size
    this.fitted = Math.min(this.w / view.width, this.h / view.height) * .96 || 1;
    this.reuse(this.sharp);
    this.reuse(this.next);
    this.sharp = this.next = null;
    this.stale = false;
    this.moved = 0;
    this.need.picture = this.need.ink = this.need.lines = true;
    this.ask();
  }

  /* Everything is redrawn: the strokes changed in a way that cannot be told. */
  reset() {
    this.wholes.clear();
    if (this.sharp) { this.next = null; this.stale = true; }
    this.moved = 0;
    this.need.ink = true;
    this.ask();
  }

  /* ---------- sheets ---------- */

  sheet(w, h, m, old) {
    const layers = old?.layers ?? new Map();
    for (const l of this.layers) {
      let c = layers.get(l.id);
      if (!c) layers.set(l.id, c = new OffscreenCanvas(w, h).getContext('2d'));
      c.setTransform(1, 0, 0, 1, 0, 0);
      c.clearRect(0, 0, w, h);
      c.setTransform(...m);
    }
    const box = [[0, 0], [w, 0], [0, h], [w, h]].map(([x, y]) => back(m, x, y));
    const base = old?.base && Object.assign(old.base, { at: Infinity });
    return { w, h, m, layers, base, at: 0, done: false,
      box: [Math.min(...box.map(p => p[0])), Math.min(...box.map(p => p[1])), Math.max(...box.map(p => p[0])), Math.max(...box.map(p => p[1]))] };
  }

  put(sheet, st) {
    const c = sheet.layers.get(st.layer) ?? sheet.layers.values().next().value;
    if (B.meets(B.bounds(st), sheet.box)) B.draw(c, st, this.unit);
  }

  whole() {
    let s = this.wholes.get(this.key);
    if (!s) {
      const k = WHOLE / Math.max(this.view.width, this.view.height);
      s = this.sheet(Math.ceil(this.view.width * k), Math.ceil(this.view.height * k), [k, 0, 0, k, 0, 0]);
      this.wholes.set(this.key, s);
      if (this.wholes.size > 6) this.wholes.delete(this.wholes.keys().next().value);
    }
    return s;
  }

  current() { return !!this.sharp && !this.stale && same(this.sharp.m, this.matrix(this.ratio)); }

  /* One slice of redrawing; true while there is more to do. */
  work(now) {
    if (!this.current()) {
      if (now - this.moved < STILL) return true;
      if (!this.next) this.next = this.sheet(this.canvas.ink.width, this.canvas.ink.height, this.matrix(this.ratio), this.spare.pop());
      if (this.fill(this.next)) {
        this.reuse(this.sharp);
        this.sharp = this.next;
        this.next = null;
        this.stale = false;
        this.need.ink = true;
      } else if (!this.sharp && !this.wholes.get(this.key)?.done) this.need.ink = true;
      return true;
    }
    if (this.sharp.fix) { this.mend(this.sharp); return true; }
    const whole = this.whole();
    if (whole.fix) this.mend(whole);
    else if (!whole.done) this.fill(whole);
    return !whole.done || !!whole.fix;
  }
  /* Calls draw(stroke) for the next strokes of a list, as many as fit in a frame. */
  some(job, list, draw) {
    const end = performance.now() + (this.drawing ? SLICE / 2 : SLICE);
    for (let n = 0; job.at < list.length && n < CHUNK && performance.now() < end; n++) draw(list[job.at++]);
    return job.at >= list.length;
  }
  fill(sheet) {
    sheet.done = this.some(sheet, this.list(), st => this.put(sheet, st));
    if (sheet.done) this.keep(sheet);
    return sheet.done;
  }

  ready() { return [this.sharp, this.wholes.get(this.key)].filter(s => s?.done); }

  /* A new stroke on top. Sheets still being redrawn reach it by themselves. */
  added(st) {
    const list = this.list();
    for (const s of this.ready()) {
      this.put(s, st);
      if (s.fix && B.meets(B.bounds(st), s.fix.box)) s.fix.hit.push(st);
      if (s.base && list.length - s.base.at > RECENT) {
        s.base.top = list[s.base.at++];
        this.put(s.base, s.base.top);
      }
    }
    this.need.ink = true;
    this.ask();
  }

  /* A copy of the sheet without the last strokes: undo of a new stroke takes the ground from here. */
  keep(sheet) {
    const list = this.list(), base = sheet.base ??= { layers: new Map(), box: sheet.box };
    base.box = sheet.box;
    for (const [id, c] of sheet.layers) {
      let b = base.layers.get(id);
      if (!b) base.layers.set(id, b = new OffscreenCanvas(sheet.w, sheet.h).getContext('2d'));
      b.setTransform(1, 0, 0, 1, 0, 0);
      b.clearRect(0, 0, sheet.w, sheet.h);
      b.drawImage(c.canvas, 0, 0);
      b.setTransform(...sheet.m);
    }
    base.at = list.length;
    base.top = list.at(-1);
  }

  /* Strokes came (`added`) or went (`gone`) anywhere in the order: redraws only the rectangle they cover, at once when
     that is little work. Otherwise the change is shown roughly at once and the rectangle is redrawn in slices. */
  changed(added, gone) {
    if (this.next) { this.reuse(this.next); this.next = null; }
    const whole = this.wholes.get(this.key);
    if (whole && !whole.done) this.wholes.delete(this.key);
    let area = null;
    for (const st of [...added, ...gone]) area = B.join(area, B.bounds(st));
    if (!area) return;
    const list = this.list();
    for (const s of this.ready()) {
      const [x, y, w, h] = this.device(B.join(area, s.fix?.area), s.m, s);
      if (!w || !h) continue;
      const corners = [[x, y], [x + w, y], [x, y + h], [x + w, y + h]].map(q => back(s.m, ...q));
      const box = [Math.min(...corners.map(p => p[0])), Math.min(...corners.map(p => p[1])),
        Math.max(...corners.map(p => p[0])), Math.max(...corners.map(p => p[1]))];
      const ground = s.base && s.base.at <= list.length && (!s.base.at || list[s.base.at - 1] === s.base.top);
      const hit = (ground ? list.slice(s.base.at) : list).filter(st => B.meets(B.bounds(st), box));
      if (!ground && hit.length > AT_ONCE) {
        for (const st of gone) if (st.tool !== 'erase') B.wipe(s.layers.get(st.layer) ?? this.layerOf(s, st), st);
        for (const st of added) this.put(s, st);
        s.fix = { area: B.join(area, s.fix?.area), box, hit, at: 0, x, y, w, h, layers: new Map() };
        for (const id of s.layers.keys()) {
          const c = new OffscreenCanvas(w, h).getContext('2d');
          c.setTransform(s.m[0], s.m[1], s.m[2], s.m[3], s.m[4] - x, s.m[5] - y);
          s.fix.layers.set(id, c);
        }
        if (s.base) s.base.at = Infinity;                 // no ground until it is mended
        continue;
      }
      s.fix = null;
      for (const [id, layer] of s.layers) {
        layer.save();
        layer.setTransform(1, 0, 0, 1, 0, 0);
        layer.beginPath();
        layer.rect(x, y, w, h);
        layer.clip();
        layer.clearRect(x, y, w, h);
        if (ground) layer.drawImage(s.base.layers.get(id).canvas, x, y, w, h, x, y, w, h);
        layer.setTransform(...s.m);
      }
      for (const st of hit) this.put(s, st);
      for (const layer of s.layers.values()) layer.restore();
      if (!ground) this.keep(s);
    }
    this.need.ink = true;
    this.ask();
  }

  /* Goes on with a rectangle that is redrawn aside; puts it in when it is ready. */
  mend(sheet) {
    const f = sheet.fix;
    if (!this.some(f, f.hit, st => B.draw(f.layers.get(st.layer) ?? this.layerOf(f, st), st, this.unit))) return;
    for (const [id, c] of sheet.layers) {
      c.save();
      c.setTransform(1, 0, 0, 1, 0, 0);
      c.clearRect(f.x, f.y, f.w, f.h);
      c.drawImage(f.layers.get(id).canvas, f.x, f.y);
      c.restore();
    }
    sheet.fix = null;
    this.keep(sheet);
    this.need.ink = true;
  }

  /* ---------- frames ---------- */

  ask() {
    if (this.queued || !this.w || !this.view) return;
    this.queued = true;
    requestAnimationFrame(now => {
      this.queued = false;
      this.frame(now);
    });
  }

  frame(now) {
    if (this.need.picture) this.paintPicture();
    if (this.drawing) {
      this.tick?.(now);
      if (this.drawing) this.paintLive();
    }
    const more = this.work(performance.now());
    if (this.need.ink) this.paintInk();
    this.need.picture = this.need.ink = false;
    const moving = this.need.lines && this.paintLines();
    if (this.asked) {
      this.times.push(performance.now() - this.asked);
      if (this.times.length > 2000) this.times.shift();
      this.asked = 0;
    }
    if (more || this.drawing || moving) this.ask();
  }

  /* The outline (trace.js) is drawn anew as a whole: few lines, sharp and equally thick at any zoom. onlines(ctx,
     picture px per screen px) returns true while something still moves by itself. */
  paintLines() {
    const c = this.ctx.lines;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.clearRect(0, 0, c.canvas.width, c.canvas.height);
    c.setTransform(...this.matrix(this.ratio));
    return this.need.lines = !!this.onlines?.(c, 1 / this.cam.s);
  }
  askLines() { this.need.lines = true; this.ask(); }

  paintPicture() {
    const c = this.ctx.picture;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.fillStyle = '#4a4a4a';
    c.fillRect(0, 0, c.canvas.width, c.canvas.height);
    if (!this.image?.naturalWidth) return;
    c.setTransform(...this.matrix(this.ratio));
    c.imageSmoothingQuality = 'high';
    c.drawImage(this.image, 0, 0, this.view.width, this.view.height);
  }

  /* A live eraser line is a mask on the invisible live canvas, cut out of the ink shown; the sheets get it when it ends.
     TODO stage B, several layers: cut it out of its own layer only. */
  paintInk() {
    this.layInk();
    const st = this.drawing?.st, c = this.ctx.ink;
    if (st?.tool !== 'erase') return;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.globalCompositeOperation = 'destination-out';
    c.globalAlpha = B.covers(st);
    c.drawImage(this.canvas.live, 0, 0);
    c.globalAlpha = 1;
    c.globalCompositeOperation = 'source-over';
  }
  layInk() {
    const c = this.ctx.ink, now = this.matrix(this.ratio);
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.clearRect(0, 0, c.canvas.width, c.canvas.height);
    const lay = (sheet, m) => {
      c.setTransform(...m);
      for (const l of this.layers) {
        if (!l.show) continue;
        c.globalAlpha = l.opacity;
        c.drawImage(sheet.layers.get(l.id).canvas, 0, 0);
      }
      c.globalAlpha = 1;
    };
    if (this.sharp && same(this.sharp.m, now)) return lay(this.sharp, [1, 0, 0, 1, 0, 0]);
    const whole = this.wholes.get(this.key);
    if (whole?.done) lay(whole, times(now, inverse(whole.m)));
    if (this.sharp) {
      const m = times(now, inverse(this.sharp.m));
      c.setTransform(...m);
      c.clearRect(0, 0, this.sharp.w, this.sharp.h);
      lay(this.sharp, m);
    } else if (!whole?.done && this.next) lay(this.next, [1, 0, 0, 1, 0, 0]);
  }

  /* ---------- the stroke being drawn ---------- */

  begin(st) {
    this.drawing = { st, settled: 0, dab: {}, tail: null, ahead: [] };
    const live = this.canvas.live;
    live.style.opacity = st.tool === 'erase' ? 0 : st.tool === 'shade' ? 1 : B.covers(st);
    for (const c of [this.buf, this.ctx.live]) {
      c.setTransform(1, 0, 0, 1, 0, 0);
      c.clearRect(0, 0, live.width, live.height);
    }
    this.ask();
  }

  /* Fixed spans go once to the buffer; only the last span and the expected points are drawn anew every frame. */
  paintLive() {
    const d = this.drawing, st = d.st, n = st.press.length, m = this.matrix(this.ratio);
    const to = Math.max(0, n - 2), erase = st.tool === 'erase';
    const look = erase ? { ...st, tool: 'ink', color: '#000000' } : st;
    let area = d.tail;
    if (to > d.settled) {
      const s = B.samples(st, d.settled, to);
      this.buf.setTransform(...m);
      B.paint(this.buf, look, s, 1, this.unit, d.dab);
      area = B.join(area, around(s));
      d.settled = to;
    }
    if (erase) this.need.ink = true;
    const from = Math.max(0, to - 1), rest = { ...st, points: st.points.slice(2 * from), press: st.press.slice(from), tilt: st.tilt?.slice(from) };
    for (const [x, y, p, t] of d.ahead) { rest.points.push(x, y); rest.press.push(p); rest.tilt?.push(t); }
    const tail = B.samples(rest, to - from);
    d.tail = around(tail);
    area = B.join(area, d.tail);
    const c = this.ctx.live, r = this.device(area, m);
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.clearRect(...r);
    if (r[2] > 0 && r[3] > 0) c.drawImage(this.buffer, ...r, ...r);
    c.setTransform(...m);
    B.paint(c, look, tail, 1, this.unit, { ...d.dab });
  }
  layerOf(sheet, st) { return sheet.layers.get(st.layer) ?? sheet.layers.values().next().value; }
  /* Whole bitmap pixels around an area of the picture: [x, y, width, height]. */
  device(area, [a, b, c, d, e, f], { w, h } = { w: this.canvas.live.width, h: this.canvas.live.height }) {
    const xs = [], ys = [];
    for (const [x, y] of [[0, 1], [2, 1], [0, 3], [2, 3]]) { xs.push(a * area[x] + c * area[y] + e); ys.push(b * area[x] + d * area[y] + f); }
    const x0 = B.clamp(Math.floor(Math.min(...xs)) - 2, 0, w), y0 = B.clamp(Math.floor(Math.min(...ys)) - 2, 0, h);
    return [x0, y0, B.clamp(Math.ceil(Math.max(...xs)) + 2, 0, w) - x0, B.clamp(Math.ceil(Math.max(...ys)) + 2, 0, h) - y0];
  }

  /* Ends the live stroke. The caller adds the finished one in the same turn, so nothing blinks. */
  finish() {
    if (this.drawing?.st.tool === 'erase') { this.need.ink = true; this.ask(); }
    this.drawing = null;
    const c = this.ctx.live;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.clearRect(0, 0, c.canvas.width, c.canvas.height);
    if (!this.current()) this.moved = 0;
  }

  /* The colour seen at a place of the canvas (css px), '#rrggbb'. */
  colorAt(px, py) {
    this.probe ??= new OffscreenCanvas(1, 1).getContext('2d', { willReadFrequently: true });
    const x = Math.round(px * this.ratio), y = Math.round(py * this.ratio);
    for (const c of [this.canvas.picture, this.canvas.ink]) this.probe.drawImage(c, x, y, 1, 1, 0, 0, 1, 1);
    return '#' + [...this.probe.getImageData(0, 0, 1, 1).data].slice(0, 3).map(v => v.toString(16).padStart(2, '0')).join('');
  }
}

const same = (a, b) => a.every((v, i) => Math.abs(v - b[i]) < 1e-6);
const inverse = ([a, b, c, d, e, f]) => {
  const q = a * d - b * c;
  return [d / q, -b / q, -c / q, a / q, (c * f - d * e) / q, (b * e - a * f) / q];
};
const times = (p, q) => [p[0] * q[0] + p[2] * q[1], p[1] * q[0] + p[3] * q[1], p[0] * q[2] + p[2] * q[3], p[1] * q[2] + p[3] * q[3],
  p[0] * q[4] + p[2] * q[5] + p[4], p[1] * q[4] + p[3] * q[5] + p[5]];
const back = (m, x, y) => { const [a, b, c, d, e, f] = inverse(m); return [a * x + c * y + e, b * x + d * y + f]; };
function around(s) {
  const b = [Infinity, Infinity, -Infinity, -Infinity];
  for (let i = 0; i < s.x.length; i++) {
    b[0] = Math.min(b[0], s.x[i] - s.r[i]); b[1] = Math.min(b[1], s.y[i] - s.r[i]);
    b[2] = Math.max(b[2], s.x[i] + s.r[i]); b[3] = Math.max(b[3], s.y[i] + s.r[i]);
  }
  return b;
}

Sketch.Engine = Engine;
})();
