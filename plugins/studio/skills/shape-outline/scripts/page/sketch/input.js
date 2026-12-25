'use strict';
/* Pen, mouse and fingers on the canvas -> strokes, outline, erasing, picking a colour, moving the canvas.
   Once a pen was seen fingers only move and zoom the canvas, and near the pen they do nothing (the palm). */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};
const B = Sketch.Brushes;
const MOUSE = .75;                 // pressure of a mouse and of a finger
const PALM = 500;                  // ms after the pen left during which fingers are ignored

/* Smoothing along the path of the pen: the line runs behind it by up to 3 px of path per level (0..10) and each of its
   points is a weighted middle of the path on both sides, so corners stay where they are and circles keep their size.
   A pen that stands still is caught up with. Points are { x, y, p, t }; add, go and flush return the new ones. */
const STEP = 2.5, CATCH = 250;
class Stabiliser {
  constructor(level) { this.reach = 3 * level; this.path = []; this.done = 0; this.moved = 0; }

  add(x, y, p, t, time) {
    const last = this.path.at(-1), d = last ? Math.hypot(x - last.x, y - last.y) : 0;
    if (!last || d > .5) {
      this.path.push({ x, y, p, t, l: last ? last.l + d : 0 });
      this.moved = time;
    } else Object.assign(last, { p, t });
    if (!this.reach || this.path.length === 1) return [{ x, y, p, t }];
    return this.go(time);
  }

  go(time) {
    const head = this.path.at(-1).l, lag = this.reach * Math.max(0, 1 - Math.max(0, time - this.moved) / CATCH);
    return this.walk(head - lag);
  }

  flush() { return this.reach && this.path.length > 1 ? this.walk(this.path.at(-1).l) : []; }

  walk(to) {
    const out = [];
    while (to - this.done > .05) {
      this.done = Math.min(to, this.done + STEP);
      out.push(this.smooth(this.done));
    }
    return out;
  }

  smooth(l) {
    const half = Math.min(this.reach, l, this.path.at(-1).l - l), here = this.point(l);
    if (half <= 0) return here;
    let x = 0, y = 0, sum = 0;
    for (let i = -7; i <= 7; i++) {
      const q = this.point(l + half * i / 8), w = 8 - Math.abs(i);
      x += q.x * w; y += q.y * w; sum += w;
    }
    return { x: x / sum, y: y / sum, p: here.p, t: here.t };
  }

  /* The point of the path `l` px from its start. */
  point(l) {
    const path = this.path;
    let lo = 0, hi = path.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (path[mid].l > l) hi = mid; else lo = mid;
    }
    const a = path[lo], b = path[hi], u = b.l > a.l ? B.clamp((l - a.l) / (b.l - a.l), 0, 1) : 1;
    return { x: a.x + (b.x - a.x) * u, y: a.y + (b.y - a.y) * u, p: a.p + (b.p - a.p) * u, t: u < .5 ? a.t : b.t };
  }
}

/* host: engine, trace, store(), view(), tool(), brush() -> { tool, color, width, opacity }, settings,
   held() -> held action or null, pick(color, done), used(), cursor(x, y, kind) */
function attach(canvas, host) {
  const { engine, trace } = host, fingers = new Map();
  let act = null, penSeen = false, penLast = -Infinity, penHere = false, moves = null;
  const place = e => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const penNear = () => penHere || performance.now() - penLast < PALM;
  const notes = () => host.store().strokes(act.view).filter(st => !Sketch.isLine(st));

  function pressure(e) {
    if (e.pointerType !== 'pen') return MOUSE;
    // A pen without a pressure sensor reports 0 while it touches.
    return B.curve(host.settings.curve, e.pressure > 0 || e.type === 'pointerup' ? e.pressure : .5);
  }
  function tilt(e) {
    if (e.pointerType !== 'pen' || !(e.tiltX || e.tiltY)) return 0;
    const t = v => Math.tan(B.clamp(v, -89, 89) * Math.PI / 180);
    return Math.round(Math.atan(Math.hypot(t(e.tiltX), t(e.tiltY))) * 180 / Math.PI);
  }

  /* ---------- a stroke ---------- */

  function start(e, tool) {
    const brush = host.brush(tool), st = { id: Sketch.newId(), tool, color: brush.color, width: brush.width * engine.unit,
      opacity: brush.opacity, layer: engine.layers.find(l => !l.lock)?.id ?? engine.layers[0].id, part: null, points: [], press: [] };
    st.width = Math.round(st.width * 1000) / 1000;
    if (e.pointerType === 'pen' && tool === 'pencil') st.tilt = [];
    act = { kind: 'stroke', st, smooth: new Stabiliser(tool === 'erase' ? 0 : host.settings.stabiliser), last: null, raw: null, view: host.view(),
      begun: performance.now(), way: 0 };
    if (tool === 'erase') trace.start();
    engine.begin(st);
    engine.tick = tick;
    sample(e);
    host.used();
  }

  function sample(e) {
    const [x, y] = place(e);
    act.raw = { x, y, p: pressure(e), t: tilt(e) };
    draw(act.smooth.add(x, y, act.raw.p, act.raw.t, e.timeStamp));
    if (act.st.tool === 'erase') rubOut(x, y);
  }

  /* The eraser cuts the outline at once. Its own line is only kept when it met a free stroke. */
  function rubOut(x, y) {
    const [u, v] = engine.toPicture(x, y), r = act.st.width / 2;
    trace.sweepTo('erase', u, v, r);
    if (!act.hit) act.hit = along(u, v, r, (a, b) => notes().some(st => st.tool !== 'erase' && B.touches(st, a, b, r)));
  }
  /* Calls check at places close to each other from the last place to u, v; true as soon as one says so. */
  function along(u, v, r, check) {
    const from = act.at ?? [u, v], n = Math.max(1, Math.ceil(Math.hypot(u - from[0], v - from[1]) / Math.max(r, .5)));
    act.at = [u, v];
    for (let i = 1; i <= n; i++) if (check(from[0] + (u - from[0]) * i / n, from[1] + (v - from[1]) * i / n)) return true;
    return false;
  }

  const draw = points => { for (const q of points) put(q.x, q.y, q.p, q.t); };

  function put(x, y, p, t, force) {
    const st = act.st, n = st.press.length, byte = Math.round(p * 255);
    if (n) {
      const d = Math.hypot(x - act.last.x, y - act.last.y);
      if (d < (force ? .05 : .8)) {            // the pen presses on the spot: a dot grows
        if (n === 1 && byte > st.press[0]) { st.press[0] = byte; if (st.tilt) st.tilt[0] = t; }
        return;
      }
      act.way += d;
    }
    act.last = { x, y };
    const [u, v] = engine.toPicture(x, y);
    st.points.push(Math.round(u * 100), Math.round(v * 100));
    st.press.push(byte);
    st.tilt?.push(t);
  }

  /* Before every frame: the smoothed line goes on while the pen stands still; the expected points are only shown. */
  function tick(now) {
    if (act?.kind !== 'stroke') return;
    const d = engine.drawing;
    if (act.smooth.reach) draw(act.smooth.go(now));
    d.ahead = (act.ahead ?? []).map(({ x, y, p, t }) => {
      const [u, v] = engine.toPicture(x, y);
      return [Math.round(u * 100), Math.round(v * 100), Math.round(p * 255), t];
    });
    act.ahead = null;
  }

  function finish(keep) {
    const { st, raw, view, hit } = act;
    if (keep && raw) {                  // the smoothed line catches up with the pen along its path
      draw(act.smooth.flush());
      put(raw.x, raw.y, raw.p, raw.t, true);
    }
    act = null;
    engine.finish();
    if (st.tool === 'erase') { if (keep) trace.end(hit ? [st] : []); else trace.cancel(); }
    else if (keep) host.store().add(view, st);
  }

  /* ---------- the eraser of whole strokes, the smoothing brush, the outline ---------- */

  function wipe(e) {
    const r = host.brush('whole').width * engine.unit / 2, store = host.store(), out = new Set();
    along(...engine.toPicture(...place(e)), r, (u, v) => {
      for (const st of store.strokes(act.view)) {
        if (st.tool !== 'erase' && !out.has(st.id) && (Sketch.isLine(st) ? trace.hits(st, u, v, r) : B.touches(st, u, v, r))) out.add(st.id);
      }
    });
    if (out.size) store.take(act.step, out);
  }

  const rub = e => trace.sweepTo('rub', ...engine.toPicture(...place(e)), host.brush('rub').width * engine.unit / 2);
  const every = (e, f) => { const all = e.getCoalescedEvents?.() ?? []; for (const q of all.length ? all : [e]) f(q); };
  const lead = e => trace.move(...place(e), e.timeStamp, e.shiftKey, e.altKey);
  const outlining = kind => kind === 'line' || kind === 'points';

  /* ---------- pointers ---------- */

  function begin(e) {
    const held = host.held(), pen = e.pointerType === 'pen', side = e.button === 2 || (pen && (e.buttons & 2));
    let kind = held ?? host.tool();
    if (e.button === 1 || (side && !(pen && host.settings.barrel === 'picker'))) kind = 'pan';
    else if (side) kind = 'picker';
    else if (pen && (e.button === 5 || (e.buttons & 32))) kind = host.settings.eraser;
    const [x, y] = place(e);
    if (kind === 'pan' || kind === 'zoom' || kind === 'rotate') act = { kind, x, y, x0: x, y0: y, right: side };
    else if (kind === 'picker') { act = { kind }; host.pick(engine.colorAt(x, y), false); }
    else if (kind === 'whole') { act = { kind, view: host.view(), step: host.store().sweep(host.view()) }; wipe(e); host.used(); }
    else if (kind === 'rub') { act = { kind }; trace.start(); rub(e); host.used(); }
    else if (kind === 'pull') { act = { kind }; trace.hold(x, y, host.brush('pull').width * engine.unit / 2, e.shiftKey); host.used(); }
    else if (outlining(kind)) { act = { kind: 'line', begun: performance.now(), way: 0, x, y }; trace.begin(x, y, e.timeStamp, e.shiftKey); host.used(); }
    else start(e, kind);
    act.pointer = e.pointerId;
    act.type = e.pointerType;
    host.cursor(x, y, act.kind);
  }

  function end(e, keep = true) {
    if (!act) return;
    if (act.kind === 'stroke') return finish(keep);
    const done = act;
    act = null;
    if (done.kind === 'line') { if (keep) trace.finish(!!e?.altKey); else trace.cancel(); }
    if (done.kind === 'pull') { if (keep) trace.letGo(); else trace.cancel(); }
    // The right button moves the picture; without a move it removes the point under it.
    if (done.right && e && outlining(host.tool()) && Math.hypot(done.x - done.x0, done.y - done.y0) < 4) trace.rightClick(done.x0, done.y0);
    if (done.kind === 'rub') { if (keep) trace.end(); else trace.cancel(); }
    if (done.kind === 'whole') host.store().end(done.step);
    if (done.kind === 'picker' && e) host.pick(engine.colorAt(...place(e)), true);
    // Z and a click without a drag: one step closer.
    if (done.kind === 'zoom' && e && Math.hypot(done.x - done.x0, done.y - done.y0) < 4) engine.zoom(done.x, done.y, 1.5);
  }

  canvas.addEventListener('pointerdown', e => {
    e.preventDefault();
    if (!host.open()) return;
    host.focus();
    if (e.pointerType === 'touch') {
      if (penNear()) return;
      fingers.set(e.pointerId, place(e));
      canvas.setPointerCapture(e.pointerId);
      if (fingers.size > 1) {
        // A second finger: the beginning of a short line was no line.
        if (act?.type === 'touch') end(null, ['stroke', 'line'].includes(act.kind) && (performance.now() - act.begun > 250 || act.way > 30));
        if (!act) moves = pinch();
        return;
      }
      if (penSeen) { moves = pinch(); return; }
    }
    if (e.pointerType === 'pen') {
      penSeen = penHere = true;
      penLast = performance.now();
      fingers.clear(); moves = null;
      if (act?.type === 'touch') end(null, false);
    }
    if (act) return;
    canvas.setPointerCapture(e.pointerId);
    begin(e);
    if (act.kind === 'stroke') engine.asked ||= e.timeStamp;
  });

  function pinch() {
    const list = [...fingers.values()];
    if (!list.length) return null;
    const [a, b] = list;
    return b ? { n: 2, x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, d: Math.hypot(b[0] - a[0], b[1] - a[1]), t: Math.atan2(b[1] - a[1], b[0] - a[0]) }
      : { n: 1, x: a[0], y: a[1], d: 1, t: 0 };
  }

  canvas.addEventListener('pointermove', e => {
    const [x, y] = place(e);
    if (e.pointerType === 'pen') { penSeen = penHere = true; penLast = performance.now(); }
    if (e.pointerType === 'touch' && fingers.has(e.pointerId)) {
      fingers.set(e.pointerId, [x, y]);
      if (moves) {
        const now = pinch();
        if (now.n === moves.n) {
          const dx = now.x - moves.x, dy = now.y - moves.y;
          engine.move({ x: engine.cam.x + dx, y: engine.cam.y + dy });
          if (now.n === 2) {
            engine.zoom(now.x, now.y, now.d / Math.max(1, moves.d));
            engine.turn(now.x, now.y, Math.atan2(Math.sin(now.t - moves.t), Math.cos(now.t - moves.t)));
          }
        }
        moves = now;
        return;
      }
    }
    if (!act && outlining(host.tool()) && e.pointerType !== 'touch') trace.over(x, y, e.shiftKey);
    if (e.pointerType !== 'touch') host.cursor(x, y, act?.kind ?? null);
    if (!act || act.pointer !== e.pointerId) return;
    if (act.kind !== 'picker') engine.asked ||= e.timeStamp;
    if (act.kind === 'stroke') {
      every(e, sample);
      act.ahead = e.pointerType === 'pen' && !act.smooth.reach
        ? (e.getPredictedEvents?.() ?? []).slice(0, 2).map(q => { const [u, v] = place(q); return { x: u, y: v, p: act.raw.p, t: act.raw.t }; }) : null;
      engine.ask();
    } else if (act.kind === 'line') { act.way += Math.hypot(x - act.x, y - act.y); every(e, lead); }
    else if (act.kind === 'pull') trace.pull(x, y);
    else if (act.kind === 'rub') every(e, rub);
    else if (act.kind === 'whole') wipe(e);
    else if (act.kind === 'picker') host.pick(engine.colorAt(x, y), false);
    else if (act.kind === 'pan') engine.move({ x: engine.cam.x + x - act.x, y: engine.cam.y + y - act.y });
    else if (act.kind === 'zoom') engine.zoom(act.x0, act.y0, Math.exp((x - act.x) / 160));
    else if (act.kind === 'rotate') {
      const a = Math.atan2(act.y - engine.h / 2, act.x - engine.w / 2), b = Math.atan2(y - engine.h / 2, x - engine.w / 2);
      engine.turn(engine.w / 2, engine.h / 2, Math.atan2(Math.sin(b - a), Math.cos(b - a)));
    }
    act.x = x; act.y = y;
  });

  const up = e => {
    if (e.pointerType === 'pen') penLast = performance.now();
    if (fingers.delete(e.pointerId)) moves = moves && fingers.size ? pinch() : null;
    if (!act || act.pointer !== e.pointerId) return;
    // A finger lifted by the system (a palm) leaves nothing; a pen or mouse line is kept whatever ended it.
    end(e.type === 'pointerup' ? e : null, e.type === 'pointerup' || act.type !== 'touch');
    if (e.pointerType !== 'touch') host.cursor(...place(e), null);
  };
  canvas.addEventListener('pointerup', up);
  canvas.addEventListener('pointercancel', up);
  canvas.addEventListener('lostpointercapture', up);
  canvas.addEventListener('pointerleave', e => { if (e.pointerType === 'pen') { penHere = false; penLast = performance.now(); } if (!act) { trace.leave(); host.cursor(null); } });
  canvas.addEventListener('contextmenu', e => e.preventDefault());
  // Windows draws its press-and-hold ring only for touches the page did not take.
  canvas.addEventListener('touchstart', e => e.preventDefault(), { passive: false });
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    if (e.altKey && host.tool() === 'pull') { if (host.open() && !act) host.size(e.deltaY < 0 ? 1 : -1); return; }
    if (host.open() && !['line', 'pull'].includes(act?.kind)) engine.zoom(...place(e), Math.exp(-B.clamp(e.deltaY * (e.deltaMode ? 30 : 1), e.ctrlKey ? -30 : -240, e.ctrlKey ? 30 : 240) *
      (e.ctrlKey ? .006 : .0016)));
  }, { passive: false });

  return {
    busy: () => !!act,
    /* Before a view change, a closed page or a lost window: the line so far is kept. */
    stop: () => end(null),
  };
}

let own = '';
/* Unique over windows and computers. */
Sketch.newId = () => {
  own ||= [...crypto.getRandomValues(new Uint8Array(6))].map(v => (v % 36).toString(36)).join('') + Date.now().toString(36);
  return own + '-' + (Sketch.count = (Sketch.count ?? 0) + 1).toString(36);
};
Sketch.Stabiliser = Stabiliser;
Sketch.attach = attach;
})();
