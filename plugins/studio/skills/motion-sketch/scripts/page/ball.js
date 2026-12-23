// The turning control of a hand (or of the thing in it): a clear ball with three rings that stands in free space beside
// the hand, never on it, so turning and taking hold of the model cannot be mistaken for each other. Six buttons under it
// say the same words. Every word is true by the picture: it is worked out from where the palm, fingers or blade are now.
import * as THREE from './vendor/three.module.min.js';

const SIZE = 180;                       // the canvas of the ball
const C = SIZE / 2;
const RINGS = [{ id: 'twist', r: 76, color: '#ffd23f' }, { id: 'flex', r: 66, color: '#3ddc84' }, { id: 'side', r: 56, color: '#ff62c8' }];
const GRAB = 13;                        // half the width a ring can be taken by
const STEP = 5;                         // degrees per click
const AT = 3;                           // nearer than this to the goal: it is there
const WIDTH = 256;
const HEIGHT = SIZE + 22 + 3 * 34;
const v = (x, y, z) => new THREE.Vector3(x, y, z);
const UP = v(0, 1, 0);
const RIGHT = v(1, 0, 0);
const OUT = v(0, 0, 1);                 // toward the viewer
// With the thing only, the rings are the picture's own three turns, tilted so that none is seen edge-on.
const TILT = new THREE.Quaternion().setFromEuler(new THREE.Euler(0.5, -0.55, 0));
const rad = THREE.MathUtils.degToRad;
const deg = THREE.MathUtils.radToDeg;

export function createBall({ stage, t, begin, turn }) {
  const make = (tag, css, parent) => {
    const el = document.createElement(tag);
    el.style.cssText = css;
    parent?.append(el);
    return el;
  };
  const line = make('div', 'position:absolute;height:2px;background:rgba(255,255,255,.55);transform-origin:0 50%;pointer-events:none;z-index:3', stage);
  const box = make('div', `position:absolute;width:${WIDTH}px;height:${HEIGHT}px;z-index:4;cursor:default;font:600 14px/1.1 inherit;text-align:center`, stage);
  box.id = 'ball';
  const title = make('div', 'height:22px;text-shadow:0 0 4px #000,0 0 4px #000', box);
  const canvas = make('canvas', `display:block;position:static;width:${SIZE}px;height:${SIZE}px;margin:0 auto;touch-action:none`, box);
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = canvas.height = SIZE * ratio;
  const pen = canvas.getContext('2d');
  const grid = make('div', 'display:grid;grid-template-columns:1fr 1fr;gap:4px', box);
  const words = [0, 1].map(() => make('div', 'position:absolute;display:none;padding:3px 8px;border-radius:6px;background:rgba(0,0,0,.85);white-space:nowrap;pointer-events:none;z-index:1', box));
  const buttons = Array.from({ length: 6 }, (_, i) => {
    const b = make('button', 'height:30px;min-height:0;padding:0 4px;margin:0;font-size:13px;white-space:nowrap;overflow:hidden', grid);
    b.type = 'button';
    b.dataset.ball = i;
    return b;
  });
  for (const el of [box, line]) el.hidden = true;
  box.style.display = line.style.display = 'none';

  let state = null;                     // what the page gave last
  let placed = null;                    // {key, x, y}
  let hover = null;                     // {ring, ...} or {free}
  let drag = null;
  let held = null;                      // a button being held: {i, timer}
  const last = {};                      // the way a pair went last, for «further»

  // ---------- turns as the picture shows them (all vectors in the view) ----------
  const look = (a) => a.clone().applyQuaternion(state.view);
  const axesNow = () => (state.thing
    ? { twist: RIGHT.clone().applyQuaternion(TILT), flex: UP.clone().applyQuaternion(TILT), side: OUT.clone().applyQuaternion(TILT) }
    : Object.fromEntries(Object.entries(state.axes).map(([id, a]) => [id, look(a).normalize()])));

  // The shortest turn about `axis` that brings `from` toward `to`: degrees with a sign, or null if it cannot.
  function toward(axis, from, to) {
    const flat = (a) => a.clone().addScaledVector(axis, -a.dot(axis));
    const [a, b] = [flat(from), flat(to)];
    if (a.length() < 0.15 || b.length() < 0.15) return null;
    return deg(Math.atan2(axis.dot(a.clone().cross(b)), a.dot(b)));
  }
  // The six buttons: {word, axis, step (degrees), there (nothing left to reach: «further»)}.
  function six() {
    const list = [];
    const aim = (key, axis, angle, i) => {
      const there = angle !== null && Math.abs(angle) < AT;
      const way = there || angle === null ? (last[i] || 1) : Math.sign(angle);
      list.push({ key, axis, there, off: angle === null, step: way * (there || angle === null ? STEP : Math.min(STEP, Math.abs(angle))) });
    };
    if (state.thing) {
      const tip = look(state.tip).normalize();
      for (const [key, goal] of [['up', UP], ['down', UP.clone().negate()], ['right', RIGHT], ['left', RIGHT.clone().negate()]]) {
        const axis = tip.clone().cross(goal);
        if (axis.length() < 0.05) axis.copy(Math.abs(goal.y) ? RIGHT : UP);
        axis.normalize();
        aim(`dir_${state.kind}_${key}`, axis, deg(tip.angleTo(goal)), list.length);
      }
      list.push({ key: 'dir_cw', axis: OUT, step: -STEP }, { key: 'dir_ccw', axis: OUT, step: STEP });
    } else {
      const axes = axesNow();
      const n = look(state.n);
      const f = look(state.f);
      aim('dir_up', axes.twist, toward(axes.twist, n, UP), 0);
      aim('dir_down', axes.twist, toward(axes.twist, n, UP.clone().negate()), 1);
      list.push({ key: 'dir_flex', axis: axes.flex, step: STEP }, { key: 'dir_extend', axis: axes.flex, step: -STEP });
      aim('dir_right', axes.side, toward(axes.side, f, RIGHT), 4);
      aim('dir_left', axes.side, toward(axes.side, f, RIGHT.clone().negate()), 5);
    }
    return list;
  }
  // The words of the two ways round a ring: [positive way, negative way].
  function ringWords(id, axis) {
    if (state.thing) {
      const tip = look(state.tip).normalize();
      return [1, -1].map((way) => {
        const goes = axis.clone().multiplyScalar(way).cross(tip);
        // Mostly a roll about its own length. Said as «clockwise» only while the tip does not visibly go the other way.
        const tipGoes = tip.x * goes.y - tip.y * goes.x;                              // positive: the tip goes ccw
        if (goes.length() < 0.35 && (Math.abs(tipGoes) < 0.02 || Math.sign(tipGoes) === Math.sign(axis.z * way))) {
          return t(axis.z * way < 0 ? 'dir_cw' : 'dir_ccw');
        }
        const side = Math.abs(goes.y) >= Math.abs(goes.x) ? (goes.y >= 0 ? 'up' : 'down') : (goes.x >= 0 ? 'right' : 'left');
        return t(`dir_${state.kind}_${side}`);
      });
    }
    if (id === 'flex') return [t('dir_flex'), t('dir_extend')];
    const [yes, no, from, goal] = id === 'twist' ? ['dir_up', 'dir_down', look(state.n), UP] : ['dir_right', 'dir_left', look(state.f), RIGHT];
    const angle = toward(axis, from, goal);
    const off = angle === null ? 90 : Math.abs(angle);
    const way = (angle ?? 1) >= 0 ? 1 : -1;
    const pair = off < AT ? [t('dir_more'), t(no)] : off > 180 - AT ? [t(yes), t('dir_more')] : [t(yes), t(no)];
    return way > 0 ? pair : pair.reverse();
  }

  // ---------- the picture of the ball ----------
  // A ring as seen: points {x, y, z} on the canvas, z toward the viewer.
  function ringPoints(axis, r) {
    const a = Math.abs(axis.z) < 0.9 ? axis.clone().cross(OUT).normalize() : axis.clone().cross(UP).normalize();
    const b = axis.clone().cross(a);
    return Array.from({ length: 96 }, (_, i) => {
      const p = a.clone().multiplyScalar(Math.cos(i / 96 * Math.PI * 2)).addScaledVector(b, Math.sin(i / 96 * Math.PI * 2));
      return { x: C + p.x * r, y: C - p.y * r, z: p.z, p };
    });
  }
  const rings = () => { const axes = axesNow(); return RINGS.map((ring) => ({ ...ring, axis: axes[ring.id], points: ringPoints(axes[ring.id], ring.r) })); };

  // Which way on the canvas turns a ring forward at one of its points; where that is not seen, at the point in front.
  function tangent(ring, i) {
    const at = (p) => { const d = ring.axis.clone().cross(p); return { x: d.x, y: -d.y, length: Math.hypot(d.x, d.y) }; };
    let d = at(ring.points[i].p);
    if (d.length < 0.4) d = at(ring.points.reduce((a, b) => (b.z > a.z ? b : a)).p);
    return { x: d.x / (d.length || 1), y: d.y / (d.length || 1) };
  }
  function hit(x, y) {
    if (!state) return null;
    let best = null;
    for (const ring of rings()) {
      ring.points.forEach((p, i) => {
        const d = Math.hypot(p.x - x, p.y - y);
        const score = d + (p.z < 0 ? 0.6 : 0);
        if (d <= GRAB && (!best || score < best.score)) best = { score, ring, i };
      });
    }
    if (best) return { ring: best.ring.id, axis: best.ring.axis, radius: best.ring.r, ...tangent(best.ring, best.i) };
    return Math.hypot(x - C, y - C) <= RINGS[0].r + GRAB ? { free: true } : null;
  }

  function arrow(x, y, dx, dy, size, color) {
    pen.fillStyle = color;
    pen.beginPath();
    pen.moveTo(x + dx * size, y + dy * size);
    pen.lineTo(x - dy * size * 0.6, y + dx * size * 0.6);
    pen.lineTo(x + dy * size * 0.6, y - dx * size * 0.6);
    pen.fill();
  }
  // The hand (or the thing) inside the ball, as it really lies.
  function figure() {
    const to = (p) => [C + p.x * 40, C - p.y * 40];
    const shape = (points, fill) => {
      pen.beginPath();
      points.forEach((p, i) => (i ? pen.lineTo(...to(p)) : pen.moveTo(...to(p))));
      pen.closePath();
      pen.fillStyle = fill;
      pen.fill();
      pen.strokeStyle = '#10151a';
      pen.lineWidth = 1.5;
      pen.stroke();
    };
    if (state.thing) {
      const d = look(state.tip).normalize();
      const [a, b] = [d.clone().multiplyScalar(0.95), d.clone().multiplyScalar(-0.8)];
      const w = d.clone().cross(OUT).normalize().multiplyScalar(0.13);
      shape([a, a.clone().multiplyScalar(0.6).add(w), b.clone().add(w), b.clone().sub(w), a.clone().multiplyScalar(0.6).sub(w)], '#cfd8e0');
      return;
    }
    const f = look(state.f).normalize();
    const n = look(state.n).normalize();
    const s = f.clone().cross(n).multiplyScalar(state.left ? -1 : 1).normalize();     // toward the thumb
    const at = (u, side) => f.clone().multiplyScalar(u).addScaledVector(s, side);
    const skin = n.z > 0 ? '#f2b98f' : '#8d6a58';                                     // light: the palm; dark: the back
    shape([at(-0.6, 0.3), at(0.05, 0.38), at(0.85, 0.3), at(0.95, -0.32), at(-0.6, -0.3)], skin);
    shape([at(-0.3, 0.3), at(0.05, 0.75), at(0.35, 0.72), at(0.15, 0.34)], skin);
    pen.strokeStyle = '#10151a';
    for (const side of [-0.16, 0.02, 0.18]) {
      pen.beginPath();
      pen.moveTo(...to(at(0.3, side)));
      pen.lineTo(...to(at(0.9, side)));
      pen.stroke();
    }
  }

  function draw() {
    pen.setTransform(ratio, 0, 0, ratio, 0, 0);
    pen.clearRect(0, 0, SIZE, SIZE);
    pen.fillStyle = 'rgba(20,28,36,.55)';
    pen.strokeStyle = 'rgba(255,255,255,.45)';
    pen.lineWidth = 1;
    pen.beginPath();
    pen.arc(C, C, RINGS[0].r + GRAB, 0, Math.PI * 2);
    pen.fill();
    pen.stroke();
    const all = rings();
    const hot = drag?.ring || hover?.ring;
    const stroke = (ring, front) => {
      pen.strokeStyle = ring.color;
      pen.globalAlpha = (front ? 1 : 0.4) * (hot && hot !== ring.id ? 0.5 : 1);
      pen.lineWidth = (front ? 4 : 2.5) + (hot === ring.id ? 3 : 0);
      pen.beginPath();
      ring.points.forEach((p, i) => {
        const q = ring.points[(i + 1) % 96];
        if ((p.z + q.z >= -1e-6) !== front) return;
        pen.moveTo(p.x, p.y);
        pen.lineTo(q.x, q.y);
      });
      pen.stroke();
      pen.globalAlpha = 1;
    };
    all.forEach((ring) => stroke(ring, false));
    figure();
    all.forEach((ring) => stroke(ring, true));
    words.forEach((el) => { el.style.display = 'none'; });
    all.forEach((ring, k) => {
      // Two arrows on the near side, at a different place on each ring.
      const near = ring.points.map((p, i) => ({ i, score: p.z + 0.35 * Math.cos(i / 96 * Math.PI * 2 - k * 2.1) })).reduce((a, b) => (b.score > a.score ? b : a)).i;
      const names = ringWords(ring.id, ring.axis);
      [1, -1].forEach((way, n) => {
        const p = ring.points[(near + way * 7 + 96) % 96];
        const d = tangent(ring, (near + way * 7 + 96) % 96);
        arrow(p.x, p.y, d.x * way, d.y * way, hot === ring.id ? 12 : 9, ring.color);
        if (hot !== ring.id) return;
        const el = words[n];
        el.textContent = names[n];
        el.style.display = 'block';
        const left = p.x + d.x * way * 10 < C;
        el.style.left = (WIDTH - SIZE) / 2 + p.x + (left ? -el.offsetWidth - 8 : 12) + 'px';
        el.style.top = 22 + p.y - 28 + 'px';
      });
      if (state.strain === ring.id) {
        pen.fillStyle = '#ff3b30';
        pen.beginPath();
        pen.arc(ring.points[near].x, ring.points[near].y, 6, 0, Math.PI * 2);
        pen.fill();
      }
    });
    six().forEach((b, i) => {
      buttons[i].textContent = b.there ? t('dir_more') : t(b.key);
      buttons[i].title = t(b.key);
      buttons[i].disabled = !!b.off;
    });
    title.textContent = drag ? `${drag.total > 0 ? '+' : ''}${Math.round(drag.total)}°` : t(state.thing ? 'ball_title_thing' : 'ball_title');
  }

  // ---------- where it stands ----------
  // The free place nearest to the hand, on the side that has more room.
  function place() {
    const { cell, cols, rows, data } = state.occupied();
    const sum = new Int32Array((cols + 1) * (rows + 1));
    for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
      sum[(y + 1) * (cols + 1) + x + 1] = data[y * cols + x] + sum[y * (cols + 1) + x + 1] + sum[(y + 1) * (cols + 1) + x] - sum[y * (cols + 1) + x];
    }
    const [w, h] = [stage.clientWidth, stage.clientHeight];
    const count = (x, y, bw, bh) => {
      const [a, b] = [Math.max(0, Math.floor(x / cell)), Math.max(0, Math.floor(y / cell))];
      const [c, d] = [Math.min(cols, Math.ceil((x + bw) / cell)), Math.min(rows, Math.ceil((y + bh) / cell))];
      return c <= a || d <= b ? 0 : sum[d * (cols + 1) + c] - sum[b * (cols + 1) + c] - sum[d * (cols + 1) + a] + sum[b * (cols + 1) + a];
    };
    const wrist = state.wrist;
    const right = wrist.x < w / 2;
    let best = null;
    for (let y = 8; y <= Math.max(8, h - HEIGHT - 50); y += 12) {
      for (let x = 8; x <= Math.max(8, w - WIDTH - 8); x += 12) {
        const middle = x + WIDTH / 2;
        const score = count(x - 8, y - 8, WIDTH + 16, HEIGHT + 16) * 1e5 + Math.hypot(middle - wrist.x, y + 22 + C - wrist.y) + ((middle > wrist.x) === right ? 0 : 140);
        if (!best || score < best.score) best = { score, x, y };
      }
    }
    return best;
  }
  // Has something of the picture come to lie under it?
  function covers() {
    const { cell, cols, data } = state.occupied();
    return data.some((on, i) => {
      const [x, y] = [(i % cols) * cell + cell / 2, Math.floor(i / cols) * cell + cell / 2];
      return !!on && x > placed.x && x < placed.x + WIDTH && y > placed.y && y < placed.y + HEIGHT;
    });
  }
  function connect() {
    const c = { x: placed.x + WIDTH / 2, y: placed.y + 22 + C };
    const [dx, dy] = [c.x - state.wrist.x, c.y - state.wrist.y];
    const length = Math.hypot(dx, dy) - RINGS[0].r - GRAB;
    line.style.display = length > 4 ? 'block' : 'none';
    line.style.left = state.wrist.x + 'px';
    line.style.top = state.wrist.y + 'px';
    line.style.width = Math.max(0, length) + 'px';
    line.style.transform = `rotate(${Math.atan2(dy, dx)}rad)`;
  }

  // ---------- the pointer ----------
  const local = (e) => { const r = canvas.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
  for (const type of ['pointerdown', 'pointerup', 'pointermove', 'wheel', 'dblclick']) box.addEventListener(type, (e) => e.stopPropagation());
  canvas.addEventListener('pointerdown', (e) => {
    const at = local(e);
    const h = hit(at.x, at.y);
    if (!h || e.button) return;
    e.preventDefault();
    canvas.setPointerCapture(e.pointerId);
    drag = { ...h, at, total: 0, started: false, back: state.view.clone().invert() };
    draw();
  });
  canvas.addEventListener('pointermove', (e) => {
    const at = local(e);
    if (!drag) {
      hover = hit(at.x, at.y);
      canvas.style.cursor = hover ? 'grab' : 'default';
      canvas.dataset.hover = hover ? hover.ring || 'free' : '';
      if (state) draw();
      return;
    }
    const [dx, dy] = [at.x - drag.at.x, at.y - drag.at.y];
    drag.at = at;
    let axis;
    let angle;
    if (drag.free) {
      angle = Math.hypot(dx, dy) / RINGS[0].r;
      axis = v(dy, dx, 0).normalize();
    } else {
      angle = (dx * drag.x + dy * drag.y) / drag.radius;
      axis = drag.axis;
    }
    if (!angle) return;
    if (!drag.started) begin();
    drag.started = true;
    drag.total += drag.free ? Math.abs(deg(angle)) : deg(angle);
    turn(new THREE.Quaternion().setFromAxisAngle(axis.clone().applyQuaternion(drag.back).normalize(), angle));
  });
  const release = () => { if (drag) { drag = null; if (state) draw(); } };
  canvas.addEventListener('pointerup', release);
  canvas.addEventListener('pointercancel', release);
  canvas.addEventListener('pointerleave', () => { if (!drag) { hover = null; if (state) draw(); } });

  // One step of a button; held, it goes on until the goal is reached.
  function step(i, first) {
    if (!state) return false;
    const b = six()[i];
    if (b.off || (!first && b.there && !held?.further)) return false;
    last[i] = Math.sign(b.step);
    const world = b.axis.clone().applyQuaternion(state.view.clone().invert()).normalize();
    turn(new THREE.Quaternion().setFromAxisAngle(world, rad(b.step)));
    return true;
  }
  const stop = () => { if (held) { clearTimeout(held.timer); held = null; } };
  buttons.forEach((b, i) => {
    b.addEventListener('pointerdown', (e) => {
      if (e.button || b.disabled) return;
      stop();
      held = { i, further: six()[i].there };
      begin();
      step(i, true);
      const again = (wait) => setTimeout(() => { if (held && step(i)) held.timer = again(70); }, wait);
      held.timer = again(350);
    });
    b.addEventListener('click', (e) => { if (!e.detail) { begin(); step(i, true); } });     // the keyboard
    b.addEventListener('pointerleave', stop);
  });
  // On the way down to the target: the box stops these events from bubbling up to the page.
  addEventListener('pointerup', stop, true);
  addEventListener('pointercancel', stop, true);
  addEventListener('blur', stop);

  let over = false;                     // the pointer is on it: it must not run away
  box.addEventListener('pointerenter', () => { over = true; });
  box.addEventListener('pointerleave', () => { over = false; if (state && !drag) api.show(state); });

  const api = {
    /** null hides it. It moves when the key changes (another pose, part or picture), or, with the pointer away from it,
     *  when the hand or the thing has come to lie under it and there is a free place. */
    show(next) {
      state = next;
      box.hidden = !next;
      line.hidden = !next;
      box.style.display = next ? 'block' : 'none';
      if (!next) { line.style.display = 'none'; over = false; stop(); return; }
      const busy = drag || held;
      let best = null;
      if (!placed || (placed.key !== next.key && !busy)) best = place();
      else if (!busy && !over && !next.busy && covers()) {
        const free = place();
        if (free.score < 1e5) best = free;
      }
      if (best) {
        placed = { key: next.key, ...best };
        box.style.left = placed.x + 'px';
        box.style.top = placed.y + 'px';
      }
      connect();
      draw();
    },
    /** For the checks: the points of each ring on the page, and the six turns as they are now. */
    probe() {
      if (!state) return null;
      const r = canvas.getBoundingClientRect();
      const seen = (a) => (a ? look(a).normalize().toArray() : null);
      const b = box.getBoundingClientRect();
      const s = stage.getBoundingClientRect();
      const { cell, cols, data } = state.occupied();
      let taken = 0;
      data.forEach((on, i) => {
        const [x, y] = [s.left + (i % cols) * cell + cell / 2, s.top + Math.floor(i / cols) * cell + cell / 2];
        if (on && x > b.left && x < b.right && y > b.top && y < b.bottom) taken++;
      });
      const arrows = [];
      rings().forEach((ring, k) => {
        const near = ring.points.map((p, i) => ({ i, score: p.z + 0.35 * Math.cos(i / 96 * Math.PI * 2 - k * 2.1) })).reduce((c, d) => (d.score > c.score ? d : c)).i;
        const names = ringWords(ring.id, ring.axis);
        [1, -1].forEach((way, n) => {
          const i = (near + way * 7 + 96) % 96;
          const d = tangent(ring, i);
          arrows.push({ ring: ring.id, x: r.left + ring.points[i].x, y: r.top + ring.points[i].y, dx: d.x * way, dy: d.y * way, word: names[n] });
        });
      });
      return { box: b, stage: s, taken, thing: state.thing, n: seen(state.n), f: seen(state.f), tip: seen(state.tip), arrows,
        six: six().map((c) => ({ key: c.key, word: c.there ? t('dir_more') : t(c.key), there: c.there, off: !!c.off })),
        rings: rings().map((ring) => ({ id: ring.id, points: ring.points.map((p) => ({ x: r.left + p.x, y: r.top + p.y })) })) };
    },
  };
  return api;
}
