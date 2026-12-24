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
const STILL = 90;               // ms without camera movement before the sharp bitmap is redrawn

class Engine {
  constructor({ picture, ink, live }) {
    this.canvas = { picture, ink, live };
    this.ctx = { picture: picture.getContext('2d'), ink: ink.getContext('2d'), live: live.getContext('2d') };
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
    if (this.next) { this.spare.push(this.next); this.next = null; }
    this.need.picture = this.need.ink = true;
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
    this.need.picture = this.need.ink = true;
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
    return { w, h, m, layers, at: 0, done: false,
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
    if (this.drawing?.st.tool === 'erase') return true;      // it works on the ready sheets, they must not be swapped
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
    return !this.whole().done && !this.fill(this.whole());
  }
  fill(sheet) {
    const list = this.list(), end = performance.now() + (this.drawing ? SLICE / 2 : SLICE);
    for (let n = 0; sheet.at < list.length && n < CHUNK && performance.now() < end; n++) this.put(sheet, list[sheet.at++]);
    return sheet.done = sheet.at >= list.length;
  }

  ready() { return [this.sharp, this.wholes.get(this.key)].filter(s => s?.done); }

  /* A new stroke on top. Sheets still being redrawn reach it by themselves. */
  added(st) {
    for (const s of this.ready()) { this.put(s, st); s.at = this.list().length; }
    this.need.ink = true;
    this.ask();
  }

  /* Strokes came or went anywhere in the order: redraws only the rectangle they cover. */
  changed(strokes) {
    if (this.next) { this.spare.push(this.next); this.next = null; }
    const whole = this.wholes.get(this.key);
    if (whole && !whole.done) this.wholes.delete(this.key);
    let area = null;
    for (const st of strokes) area = B.join(area, B.bounds(st));
    if (!area) return;
    const list = this.list();
    for (const s of this.ready()) {
      const [a, b, c, d, e, f] = s.m, xs = [], ys = [];
      for (const [x, y] of [[0, 1], [2, 1], [0, 3], [2, 3]]) {
        xs.push(a * area[x] + c * area[y] + e);
        ys.push(b * area[x] + d * area[y] + f);
      }
      const x0 = Math.max(0, Math.floor(Math.min(...xs)) - 1), x1 = Math.min(s.w, Math.ceil(Math.max(...xs)) + 1);
      const y0 = Math.max(0, Math.floor(Math.min(...ys)) - 1), y1 = Math.min(s.h, Math.ceil(Math.max(...ys)) + 1);
      if (x0 >= x1 || y0 >= y1) continue;
      const corners = [[x0, y0], [x1, y0], [x0, y1], [x1, y1]].map(([x, y]) => back(s.m, x, y));
      const box = [Math.min(...corners.map(p => p[0])), Math.min(...corners.map(p => p[1])),
        Math.max(...corners.map(p => p[0])), Math.max(...corners.map(p => p[1]))];
      const hit = list.filter(st => B.meets(B.bounds(st), box));
      for (const layer of s.layers.values()) {
        layer.save();
        layer.setTransform(1, 0, 0, 1, 0, 0);
        layer.beginPath();
        layer.rect(x0, y0, x1 - x0, y1 - y0);
        layer.clip();
        layer.clearRect(x0, y0, x1 - x0, y1 - y0);
        layer.setTransform(...s.m);
      }
      for (const st of hit) this.put(s, st);
      for (const layer of s.layers.values()) layer.restore();
      s.at = list.length;
    }
    this.need.ink = true;
    this.ask();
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
    if (this.asked) {
      this.times.push(performance.now() - this.asked);
      if (this.times.length > 2000) this.times.shift();
      this.asked = 0;
    }
    if (more || this.drawing) this.ask();
  }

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

  paintInk() {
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
    live.style.opacity = st.tool === 'shade' ? 1 : B.covers(st);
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
    let area = d.tail;
    if (to > d.settled) {
      const s = B.samples(st, d.settled, to);
      if (erase) {
        for (const sheet of this.ready()) B.paint(this.layerOf(sheet, st), st, s, 1, this.unit, d.dab);
        this.need.ink = true;
      } else {
        this.buf.setTransform(...m);
        B.paint(this.buf, st, s, 1, this.unit, d.dab);
        area = B.join(area, around(s));
      }
      d.settled = to;
    }
    if (erase) return;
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
    B.paint(c, st, tail, 1, this.unit, { ...d.dab });
  }
  layerOf(sheet, st) { return sheet.layers.get(st.layer) ?? sheet.layers.values().next().value; }
  device(area, [a, b, c, d, e, f]) {
    const xs = [], ys = [];
    for (const [x, y] of [[0, 1], [2, 1], [0, 3], [2, 3]]) { xs.push(a * area[x] + c * area[y] + e); ys.push(b * area[x] + d * area[y] + f); }
    const x0 = B.clamp(Math.floor(Math.min(...xs)) - 2, 0, this.canvas.live.width), y0 = B.clamp(Math.floor(Math.min(...ys)) - 2, 0, this.canvas.live.height);
    return [x0, y0, B.clamp(Math.ceil(Math.max(...xs)) + 2, 0, this.canvas.live.width) - x0,
      B.clamp(Math.ceil(Math.max(...ys)) + 2, 0, this.canvas.live.height) - y0];
  }

  /* Ends the live stroke. The caller adds the finished one in the same turn, so nothing blinks. */
  finish() {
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
