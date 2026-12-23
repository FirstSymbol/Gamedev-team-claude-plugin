'use strict';
/* «Height and depth» screen: an elevation to pick a section, a view from above to drag its edges. */
window.ShapeScreen = app => {
const $ = id => document.getElementById(id);
const canvas = $('shape'), ctx = canvas.getContext('2d');
const { t } = app;
let picked = 'level:0', handle = null, drag = null, hits = [], handles = [], plan = null, fieldArmed = true;

const data = () => window.Levels.compute(app.obj(), app.doc());

/* The section picked in the list: a level of the body or a ring of a tube. */
function current(shape) {
  const [kind, i] = picked.split(':');
  if (kind === 'level' && shape.levels[i]) return { kind, item: shape.levels[i], name: t('levelName', { h: shape.levels[i].h }) };
  if (kind === 'ring') {
    const [tube, at] = i.split('/');
    const found = shape.tubes.find(q => q.id === tube);
    if (found?.rings[at]) return { kind, item: found.rings[at], tube: found, at: +at,
      name: t('ringName', { name: found.name, n: +at + 1 }) };
  }
  picked = shape.levels.length ? 'level:0' : 'ring:' + shape.tubes[0].id + '/0';
  return current(shape);
}

const width = r => Math.hypot(r.bx - r.ax, r.bz - r.az);

/* Editable values of a section, as the owner reads them. L and F are shown as distance from the middle. */
function fields(s) {
  const r = s.item;
  if (s.kind === 'ring') return [['w', Math.round(width(r))], ['F', -r.F], ['B', r.B]];
  return [['L', -r.L], ['R', r.R], ['F', -r.F], ['B', r.B],
    ...r.d.map((v, i) => ['d' + i, v])];
}

/* Writes one value into the hand overrides. */
function put(s, name, value) {
  const hand = app.doc().hand ??= {};
  const r = s.item;
  if (s.kind === 'level') {
    const o = (hand.levels ??= {})[r.h] ??= {};
    if (name[0] === 'd' && name.length === 2) {
      r.d[+name[1]] = Math.min(1.6, Math.max(.6, Math.round(value * 100) / 100));
      o.d = r.d.slice();
    } else r[name] = o[name] = Math.round(name === 'L' || name === 'F' ? -value : value);
    return;
  }
  const o = (hand.rings ??= {})[window.Levels.key(s.tube, s.at)] ??= {};
  if (name === 'F' || name === 'B') r[name] = o[name] = Math.round(name === 'F' ? -value : value);
  else {                              // 'w' keeps the centre; 'a' and 'b' move one end along the ring
    const dx = r.bx - r.ax, dz = r.bz - r.az, len = Math.hypot(dx, dz) || 1, ux = dx / len, uz = dz / len;
    const cx = (r.ax + r.bx) / 2, cz = (r.az + r.bz) / 2;
    const ends = {};
    if (name === 'w') {
      const half = Math.max(5, value) / 2;
      Object.assign(ends, { ax: cx - ux * half, az: cz - uz * half, bx: cx + ux * half, bz: cz + uz * half });
    } else {
      const end = value.end, along = value.along;
      ends[end + 'x'] = cx + ux * along;
      ends[end + 'z'] = cz + uz * along;
    }
    for (const k in ends) r[k] = o[k] = Math.round(ends[k]);
  }
}

/* ---------- drawing ---------- */

function line(points, colour, w, close) {
  ctx.beginPath();
  points.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
  if (close) ctx.closePath();
  ctx.strokeStyle = colour;
  ctx.lineWidth = w;
  ctx.stroke();
}

function label(text, x, y, align = 'center') {
  ctx.font = '13px system-ui, sans-serif';
  ctx.textAlign = align;
  ctx.textBaseline = 'middle';
  ctx.lineWidth = 3;
  ctx.strokeStyle = '#000c';
  ctx.strokeText(text, x, y);
  ctx.fillStyle = '#fff';
  ctx.fillText(text, x, y);
}

function elevation(shape, box) {
  const us = [], hs = [];
  for (const l of shape.levels) { us.push(l.L, l.R); hs.push(l.h); }
  for (const tube of shape.tubes) for (const r of tube.rings) { us.push(r.ax, r.bx); hs.push(r.az, r.bz); }
  const u0 = Math.min(...us), u1 = Math.max(...us), h0 = Math.min(...hs), h1 = Math.max(...hs);
  const s = Math.min((box.w - 76) / (u1 - u0 || 1), (box.h - 40) / (h1 - h0 || 1));
  const X = u => box.x + 56 + (box.w - 76) / 2 + (u - (u0 + u1) / 2) * s;
  const Y = h => box.y + box.h / 2 - (h - (h0 + h1) / 2) * s;
  const view = app.obj().views.find(v => v.axis === 'x');
  const img = view && app.image(view);
  if (img?.complete && img.naturalWidth) {
    const k = s * 1000 / view.pxPerMetre;
    ctx.save();
    ctx.beginPath();
    ctx.rect(box.x, box.y, box.w, box.h);
    ctx.clip();
    ctx.globalAlpha = .35;
    ctx.drawImage(img, X(0) - view.axisX * k * view.sign, Y(0) - view.groundY * k, view.width * k * view.sign, view.height * k);
    ctx.restore();
  }
  shape.levels.forEach((l, i) => {
    const on = picked === 'level:' + i, y = Y(l.h);
    line([[X(l.L), y], [X(l.R), y]], on ? '#fff' : '#4da3ff', on ? 4 : 2);
    label(String(l.h), box.x + 30, y);
    hits.push({ id: 'level:' + i, a: [box.x, y], b: [X(l.R), y] });
  });
  for (const tube of shape.tubes) {
    tube.rings.forEach((r, i) => {
      const id = 'ring:' + window.Levels.key(tube, i), on = picked === id;
      const a = [X(r.ax), Y(r.az)], b = [X(r.bx), Y(r.bz)];
      line([a, b], on ? '#fff' : '#ffb347', on ? 4 : 2);
      hits.push({ id, a, b });
    });
  }
}

/* View from above (a ring: along the tube): the front of the object is at the bottom. */
function above(s, box) {
  const r = s.item, ring = s.kind === 'ring';
  const u0 = ring ? -width(r) / 2 : r.L, u1 = ring ? width(r) / 2 : r.R;
  if (!drag) {
    const k = Math.min((box.w - 110) / (u1 - u0 || 1), (box.h - 90) / (r.B - r.F || 1));
    plan = { k, u: (u0 + u1) / 2, v: (r.F + r.B) / 2, x: box.x + box.w / 2, y: box.y + box.h / 2 };
  }
  const X = u => plan.x + (u - plan.u) * plan.k, Y = v => plan.y - (v - plan.v) * plan.k;
  line([[box.x + 8, Y(0)], [box.x + box.w - 8, Y(0)]], '#ffffff30', 1);
  line([[X(0), box.y + 8], [X(0), box.y + box.h - 8]], '#ffffff30', 1);
  const points = ring
    ? window.Levels.ringPath(r, 48).map(([x, y], i) => [X(width(r) / 2 * Math.cos(i / 48 * Math.PI * 2)), Y(y)])
    : window.Levels.levelPath(r).map(([x, y]) => [X(x), Y(y)]);
  ctx.fillStyle = '#4da3ff30';
  ctx.beginPath();
  points.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
  ctx.fill();
  line(points, '#4da3ff', 3, true);
  const mu = (u0 + u1) / 2, mv = (r.F + r.B) / 2;
  handles = [
    { name: ring ? 'a' : 'L', x: X(u0), y: Y(mv) }, { name: ring ? 'b' : 'R', x: X(u1), y: Y(mv) },
    { name: 'F', x: X(mu), y: Y(r.F) }, { name: 'B', x: X(mu), y: Y(r.B) }];
  if (!ring) {
    const path = window.Levels.levelPath(r, 8);
    for (const [i, at] of [[0, 7], [1, 1], [2, 3], [3, 5]]) handles.push({ name: 'd' + i, x: X(path[at][0]), y: Y(path[at][1]) });
  }
  for (const h of handles) {
    ctx.beginPath();
    ctx.arc(h.x, h.y, h.name[0] === 'd' ? 6 : 8, 0, 7);
    ctx.fillStyle = h.name === handle ? '#fff' : h.name[0] === 'd' ? '#80ed99' : '#4da3ff';
    ctx.fill();
    ctx.strokeStyle = '#000';
    ctx.lineWidth = 2;
    ctx.stroke();
  }
  label(t('mm', { n: Math.round(u1 - u0) }), X(mu), Y(r.B) - 24);
  label(t('mm', { n: Math.round(r.B - r.F) }), X(u1) + 12, Y(mv), 'left');
  label(t('frontSide'), X(mu), Y(r.F) + 24);
}

function draw() {
  const shape = data();
  if (!shape || canvas.hidden) return;
  const dpr = window.devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
  if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) {
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  ctx.lineJoin = ctx.lineCap = 'round';
  hits = [];
  const s = current(shape);
  const beside = W > H * .8;
  const a = beside ? { x: 0, y: 0, w: W * .45, h: H } : { x: 0, y: 0, w: W, h: H * .46 };
  const b = beside ? { x: a.w, y: 0, w: W - a.w, h: H } : { x: 0, y: a.h, w: W, h: H - a.h };
  elevation(shape, a);
  line(beside ? [[a.w, 8], [a.w, H - 8]] : [[8, a.h], [W - 8, a.h]], '#343a44', 1);
  above(s, b);
}

/* ---------- panel ---------- */

function panel() {
  const shape = data();
  if (!shape) return;
  const s = current(shape);
  const chips = [...shape.levels.map((l, i) => ['level:' + i, t('levelName', { h: l.h })]),
    ...shape.tubes.flatMap(tube => tube.rings.map((r, i) =>
      ['ring:' + window.Levels.key(tube, i), t('ringName', { name: tube.name, n: i + 1 })]))];
  const list = $('sections');
  if (list.dataset.of !== app.obj().id) {
    list.dataset.of = app.obj().id;
    list.replaceChildren(...chips.map(([id, text]) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = text;
      b.dataset.id = id;
      b.addEventListener('click', () => pick(id));
      return b;
    }));
  }
  for (const b of list.children) b.setAttribute('aria-pressed', b.dataset.id === picked);
  const box = $('fields'), want = fields(s);
  if (box.dataset.of !== s.kind) {
    box.dataset.of = s.kind;
    box.replaceChildren(...want.map(([name]) => {
      const l = document.createElement('label'), span = document.createElement('span'), input = document.createElement('input');
      span.textContent = t('field_' + name);
      input.type = 'number';
      input.name = name;
      input.step = name.length === 2 ? '0.01' : '1';
      input.addEventListener('input', () => {
        const v = input.valueAsNumber, shape = data();
        if (!Number.isFinite(v) || Math.abs(v) > 100000 || !app.loaded()) return;
        if (fieldArmed) { app.remember(); fieldArmed = false; }
        put(current(shape), name, v);
        app.changed();
      });
      input.addEventListener('blur', () => { fieldArmed = true; panel(); });
      l.append(span, input);
      return l;
    }));
  }
  for (const [name, value] of want) {
    const input = box.querySelector(`[name="${name}"]`);
    if (input !== document.activeElement) input.value = value;
  }
  const r = s.item, from = new Set(Object.values(r.from));
  $('sectionFacts').textContent = [s.name,
    t('factSize', { w: Math.round(s.kind === 'ring' ? width(r) : r.R - r.L), d: r.B - r.F }),
    t(from.has('hand') ? 'fromHand' : from.has('lines') ? 'fromLines' : 'fromModel')].join('\n');
  const stored = s.kind === 'level' ? app.doc().hand?.levels?.[r.h] : app.doc().hand?.rings?.[window.Levels.key(s.tube, s.at)];
  $('reset').disabled = !stored;
}

function pick(id) {
  picked = id;
  handle = null;
  fieldArmed = true;
  app.refresh();
  $('sections').querySelector(`[data-id="${CSS.escape(id)}"]`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

$('reset').addEventListener('click', () => {
  const s = current(data());
  app.remember();
  const hand = app.doc().hand;
  if (s.kind === 'level') delete hand.levels[s.item.h];
  else delete hand.rings[window.Levels.key(s.tube, s.at)];
  app.changed();
});

/* ---------- pointer ---------- */

const at = e => {
  const r = canvas.getBoundingClientRect();
  return { x: e.clientX - r.left, y: e.clientY - r.top };
};

function distance(p, [ax, ay], [bx, by]) {
  const dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy;
  const k = l ? Math.max(0, Math.min(1, ((p.x - ax) * dx + (p.y - ay) * dy) / l)) : 0;
  return Math.hypot(p.x - ax - k * dx, p.y - ay - k * dy);
}

canvas.addEventListener('pointerdown', e => {
  if (!app.loaded() || !e.isPrimary || e.button) return;
  e.preventDefault();
  document.activeElement?.blur();
  const p = at(e), radius = e.pointerType === 'mouse' ? 12 : 22;
  let best = null;
  for (const h of handles) {
    const d = Math.hypot(h.x - p.x, h.y - p.y);
    if (d <= radius && (!best || d < best.d)) best = { name: h.name, d };
  }
  if (best) {
    canvas.setPointerCapture(e.pointerId);
    handle = best.name;
    drag = { start: p, moved: false, before: app.content() };
    return draw();
  }
  let near = null;
  for (const h of hits) {
    const d = distance(p, h.a, h.b);
    if (d <= radius && (!near || d < near.d)) near = { id: h.id, d };
  }
  if (near) pick(near.id);
});

canvas.addEventListener('pointermove', e => {
  if (!drag || !e.isPrimary) return;
  const p = at(e);
  if (!drag.moved && Math.hypot(p.x - drag.start.x, p.y - drag.start.y) < 4) return;
  drag.moved = true;
  const s = current(data()), r = s.item;
  const u = plan.u + (p.x - plan.x) / plan.k, v = plan.v - (p.y - plan.y) / plan.k;
  if (handle === 'F') put(s, 'F', -Math.min(v, r.B - 5));
  else if (handle === 'B') put(s, 'B', Math.max(v, r.F + 5));
  else if (handle === 'L') put(s, 'L', -Math.min(u, r.R - 5));
  else if (handle === 'R') put(s, 'R', Math.max(u, r.L + 5));
  else if (handle === 'a') put(s, 'a', { end: 'a', along: Math.min(u, -5) });
  else if (handle === 'b') put(s, 'b', { end: 'b', along: Math.max(u, 5) });
  else {                                  // corner: how far it bulges compared with the ellipse
    const nx = (u - (r.L + r.R) / 2) / ((r.R - r.L) / 2), ny = (v - (r.F + r.B) / 2) / ((r.B - r.F) / 2);
    put(s, handle, Math.hypot(nx, ny));
  }
  app.live();
});

function release() {
  if (!drag) return;
  const g = drag;
  drag = null;
  handle = null;
  if (g.moved) { app.push(g.before); app.changed(); }
  else app.refresh();
}
canvas.addEventListener('pointerup', release);
canvas.addEventListener('pointercancel', release);

return { draw, panel, data, reset: () => { picked = 'level:0'; $('sections').dataset.of = ''; } };
};
