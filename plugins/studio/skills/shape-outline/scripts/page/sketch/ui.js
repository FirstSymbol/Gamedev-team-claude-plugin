'use strict';
/* Panels of the sketch screen. Builds the elements once; update() shows the present state. No drawing logic here. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};
const B = Sketch.Brushes, K = Sketch.Keys;

const ICONS = {
  pencil: 'M4 20l1-5L16 4l4 4L9 19zM14 6l4 4',
  ink: 'M12 3l5 9-3 7h-4l-3-7zM12 3v9M10.5 13.5a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0M9 22h6',
  marker: 'M8 14L15 3l5 3-6 12zM8 14l6 4-2 2H6zM3 21h8',
  shade: 'M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8M12 11v2',
  erase: 'M4 15L14 5l6 6-9 9H8zM9 10l6 6M12 20h8',
  whole: 'M4 15L14 5l6 6-9 9H8zM3 4l5 5M8 4L3 9',
  picker: 'M14 6l4 4M12 8l4 4-8 8H4v-4zM15 5l2-2 4 4-2 2z',
  pan: 'M8 12V6a1.5 1.5 0 0 1 3 0v5V4.500a1.500 1.500 0 0 1 3 0V11V6a1.500 1.500 0 0 1 3 0v8c0 4-2 7-6 7c-3 0-4-2-7-7a1.500 1.500 0 0 1 3-1z',
  rotate: 'M19 12a7 7 0 1 1-3-5.700M16 2v5h5',
  zoom: 'M10 4a6 6 0 1 0 0 12a6 6 0 1 0 0-12M15 15l6 6M7 10h6M10 7v6',
  undo: 'M8 5L4 9l4 4M4 9h10a5 5 0 0 1 0 10h-4',
  redo: 'M16 5l4 4-4 4M20 9H10a5 5 0 0 0 0 10h4',
  flip: 'M12 3v18M9 7L4 17h5zM15 7l5 10h-5z',
  swap: 'M5 9h12l-3-3M19 15H7l3 3',
  panels: 'M3 5h18v14H3zM8 5v14M16 5v14',
};
const TOOLS = [['pencil', 'ink', 'marker', 'shade'], ['erase', 'whole'], ['picker', 'pan', 'rotate', 'zoom']];
const KEY_OF = { pencil: 'brush', ink: 'brush', marker: 'brush', shade: 'brush', erase: 'eraser', whole: 'eraser', picker: 'picker',
  pan: 'holdPan', rotate: 'holdRotate', zoom: 'holdZoom' };
const COLOURS = ['#111111', '#ffffff', '#8c8c8c', '#e5312b', '#ff8a1f', '#ffd91f', '#3ecf4a', '#16b9b0', '#2f8cff', '#8a4dff', '#ff5fc0', '#8a5a34'];
const MIN = .2, MAX = 200;

function el(tag, props = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k in e && k !== 'list') e[k] = v;
    else e.setAttribute(k, v);
  }
  e.append(...children.filter(c => c != null));
  return e;
}
function icon(name) {
  const NS = 'http://www.w3.org/2000/svg', s = document.createElementNS(NS, 'svg'), p = document.createElementNS(NS, 'path');
  s.setAttribute('viewBox', '0 0 24 24');
  s.setAttribute('aria-hidden', 'true');
  p.setAttribute('d', ICONS[name]);
  s.append(p);
  return s;
}

/* c = the controller (main.js): t, settings, act(id), setTool, setBrush, setColor, setSetting, app. */
function build(root, c) {
  const { t } = c, names = { Space: t('sk_space') };
  const keyText = id => { const a = K.ACTIONS.find(q => q.id === id); return a ? K.label(a.keys[0], names) : ''; };
  const tip = (text, id) => id ? `${text} (${keyText(id)})` : text;
  const btn = (id, name, onclick, content, key = id) => el('button', { type: 'button', title: tip(t(name), key), 'aria-label': t(name), onclick },
    ...(content ? [].concat(content) : []));
  const ui = {};

  /* top */
  ui.modes = el('div', { className: 'segments', role: 'group', 'aria-label': t('modes') });
  ui.object = el('select', { 'aria-label': t('objectLabel'), onchange: e => { c.focus(); c.app.pickObject(e.target.value); } });
  ui.views = el('div', { className: 'segments sk-views', role: 'group', 'aria-label': t('views') });
  ui.status = el('span', { className: 'sk-status', role: 'status' });
  ui.undo = btn('undo', 'undo', () => c.act('undo'), icon('undo'));
  ui.redo = btn('redo', 'redo', () => c.act('redo'), icon('redo'));
  const top = el('div', { className: 'sk-top' }, ui.modes, ui.object, ui.views, ui.status, el('div', { className: 'sk-group' }, ui.undo, ui.redo,
    btn('panels', 'sk_panels', () => c.act('panels'), icon('panels')),
    btn('help', 'sk_help', () => c.act('help'), t('sk_help'))));

  /* tools */
  ui.tools = {};
  const left = el('div', { className: 'sk-tools', role: 'group', 'aria-label': t('sk_tools') }, ...TOOLS.map(group =>
    el('div', {}, ...group.map(id => ui.tools[id] = btn(id, 'sk_' + id, () => c.setTool(id), icon(id), KEY_OF[id])))));

  /* options of the tool */
  const slider = (name, min, max, input, keys) => {
    const range = el('input', { type: 'range', min, max, step: 1, oninput: e => input(+e.target.value) }), value = el('output');
    const label = el('label', { title: t(name) + (keys ? ` (${keyText(keys[0])} ${keyText(keys[1])})` : '') }, el('span', { textContent: t(name) }), range, value);
    return { label, range, value };
  };
  ui.name = el('strong');
  ui.size = slider('sk_size', 0, 100, v => c.setBrush({ width: round(MIN * (MAX / MIN) ** (v / 100)) }), ['smaller', 'bigger']);
  ui.opacity = slider('sk_opacity', 5, 100, v => c.setBrush({ opacity: v / 100 }), ['fainter', 'stronger']);
  ui.smooth = slider('sk_smooth', 0, 10, v => c.setSetting('stabiliser', v));
  ui.smooth.label.title = t('sk_smoothTip');
  ui.hint = el('span', { className: 'sk-hint' });
  const options = el('div', { className: 'sk-options' }, ui.name, ui.size.label, ui.opacity.label, ui.smooth.label, ui.hint);

  /* colour */
  ui.fg = el('input', { type: 'color', title: t('sk_color'), 'aria-label': t('sk_color'), oninput: e => c.setColor(e.target.value), onchange: () => c.focus() });
  ui.bg = el('input', { type: 'color', title: t('sk_color2'), 'aria-label': t('sk_color2'), oninput: e => c.setSetting('second', e.target.value), onchange: () => c.focus() });
  ui.swatches = COLOURS.map((v, i) => {
    const b = el('button', { type: 'button', title: t('sk_c' + (i + 1)), 'aria-label': t('sk_c' + (i + 1)), onclick: () => c.setColor(v) });
    b.style.background = v;
    b.dataset.color = v;
    return b;
  });
  /* pen */
  const segments = (name, key, values) => {
    const box = el('div', { className: 'segments', role: 'group', 'aria-label': t(name) }, ...values.map(([v, text]) => {
      const b = el('button', { type: 'button', textContent: t(text), onclick: () => c.setSetting(key, v) });
      b.dataset.value = v;
      return b;
    }));
    return { box, row: el('div', { className: 'sk-row' }, el('span', { textContent: t(name) }), box) };
  };
  ui.curve = segments('sk_curve', 'curve', [['soft', 'sk_soft'], ['normal', 'sk_normal'], ['hard', 'sk_hard']]);
  ui.dim = slider('sk_dim', 10, 100, v => c.setSetting('picture', v));
  ui.barrel = segments('sk_barrel', 'barrel', [['pan', 'sk_barrelPan'], ['picker', 'sk_barrelPicker']]);
  ui.test = el('canvas', { className: 'sk-test', role: 'img', 'aria-label': t('sk_test') });
  const right = el('div', { className: 'sk-side' },
    el('h2', { textContent: t('sk_colors') }),
    el('div', { className: 'sk-pair' }, ui.fg, btn('swap', 'sk_swap', () => c.act('swap'), icon('swap')), ui.bg,
      btn('defaults', 'sk_defaults', () => c.act('defaults'), t('sk_defaultsShort'))),
    el('div', { className: 'sk-swatches' }, ...ui.swatches),
    ui.dim.label,
    el('h2', { textContent: t('sk_pen') }), ui.curve.row,
    el('div', { className: 'sk-row' }, el('span', { textContent: t('sk_test') }), ui.test), ui.barrel.row);

  /* canvas */
  ui.picture = el('canvas');
  ui.ink = el('canvas');
  ui.live = el('canvas', { className: 'sk-live', tabIndex: 0, role: 'img', 'aria-label': t('sk_canvas') });
  ui.ring = el('div', { className: 'sk-ring', hidden: true });
  ui.angle = btn('upright', 'sk_upright', () => c.act('upright'), '0°');
  ui.zoom = btn('full', 'sk_full', () => c.act('full'), '100 %');
  ui.flip = btn('flip', 'sk_flip', () => c.act('flip'), icon('flip'));
  const bottom = el('div', { className: 'sk-bottom' }, btn('zoomOut', 'zoomOut', () => c.act('zoomOut'), '−'), ui.zoom,
    btn('zoomIn', 'zoomIn', () => c.act('zoomIn'), '+'), btn('fit', 'sk_fit', () => c.act('fit'), t('zoomFit')), ui.angle, ui.flip);
  ui.back = btn('panels', 'sk_showPanels', () => c.act('panels'), t('sk_showPanels'));
  ui.back.className = 'sk-back';
  ui.area = el('div', { className: 'sk-area' }, ui.picture, ui.ink, ui.live, ui.ring, bottom, ui.back);

  /* all keys */
  ui.help = el('dialog', { className: 'sk-help', 'aria-label': t('sk_helpTitle') });
  const groups = ['tools', 'canvas', 'work', 'screen'].map(g => el('section', {}, el('h3', { textContent: t('sk_group_' + g) }),
    el('dl', {}, ...K.ACTIONS.filter(a => a.group === g).flatMap(a => [
      el('dt', {}, ...a.keys.filter(k => !k.includes('Shift+Equal')).map(k => el('kbd', { textContent: (a.hold ? t('sk_hold') + ' ' : '') + K.label(k, names) }))),
      el('dd', { textContent: t('sk_do_' + a.id) })]))));
  ui.help.append(el('header', {}, el('h2', { textContent: t('sk_helpTitle') }),
    el('button', { type: 'button', textContent: t('sk_close'), onclick: () => ui.help.close() })),
    el('div', { className: 'sk-columns' }, ...groups),
    el('p', { textContent: t('sk_helpMouse') }), el('p', { textContent: t('sk_helpPen') }));
  ui.help.addEventListener('click', e => { if (e.target === ui.help) ui.help.close(); });
  ui.help.addEventListener('close', () => c.focus());

  root.append(top, options, left, ui.area, right, ui.help);
  // A button used with pen or mouse gives the keys back to the canvas (Space must pan, not press it again).
  root.addEventListener('click', e => { if (e.detail && e.target.closest('button') && !ui.help.open) c.focus(); });
  root.addEventListener('pointerup', e => { if (e.target.matches('input[type=range]')) setTimeout(() => c.focus()); });

  const round = v => v < 2 ? Math.round(v * 10) / 10 : v < 10 ? Math.round(v * 2) / 2 : Math.round(v);
  const pressed = (b, on) => b.setAttribute('aria-pressed', !!on);

  ui.update = () => {
    const { settings: s } = c, tool = s.tool, brush = s.brushes[tool];
    for (const [id, b] of Object.entries(ui.tools)) pressed(b, id === tool);
    ui.name.textContent = t('sk_' + tool);
    ui.hint.textContent = t('sk_hint_' + tool);
    ui.size.label.hidden = !brush;
    ui.opacity.label.hidden = !brush || tool === 'whole';
    ui.smooth.label.hidden = !brush || tool === 'whole';
    if (brush) {
      ui.size.range.value = Math.round(100 * Math.log(brush.width / MIN) / Math.log(MAX / MIN));
      ui.size.value.textContent = String(Math.round(brush.width * 10) / 10).replace('.', t('sk_decimal'));
      ui.opacity.range.value = Math.round(brush.opacity * 100);
      ui.opacity.value.textContent = Math.round(brush.opacity * 100) + ' %';
    }
    ui.smooth.range.value = ui.smooth.value.textContent = s.stabiliser;
    ui.dim.range.value = s.picture;
    ui.dim.value.textContent = s.picture + ' %';
    ui.picture.style.opacity = s.picture / 100;
    ui.fg.value = s.color;
    ui.bg.value = s.second;
    for (const b of ui.swatches) pressed(b, b.dataset.color === s.color);
    for (const [key, seg] of [['curve', ui.curve], ['barrel', ui.barrel]]) for (const b of seg.box.children) pressed(b, b.dataset.value === s[key]);
    root.classList.toggle('sk-bare', !!s.bare);
  };

  ui.camera = cam => {
    ui.zoom.textContent = Math.round(cam.s * 100) + ' %';
    ui.angle.textContent = Math.round(cam.rot * 180 / Math.PI) + '°';
    pressed(ui.flip, cam.flip < 0);
  };

  ui.place = () => {
    const { objects, obj, view } = c.app, all = objects();
    if (ui.object.length !== all.length) ui.object.replaceChildren(...all.map(o => new Option(o.name, o.id)));
    ui.object.value = obj().id;
    ui.object.hidden = all.length < 2;
    ui.modes.replaceChildren(...c.app.modes().map(m => {
      const b = el('button', { type: 'button', textContent: m.name, onclick: () => c.app.setMode(m.id) });
      pressed(b, m.id === 'sketch');
      return b;
    }));
    ui.views.replaceChildren(...obj().views.map(v => {
      const n = c.viewNumber(v), b = el('button', { type: 'button', textContent: v.name, title: n ? tip(v.name, 'view' + n) : v.name,
        onclick: () => c.app.setView(v.id) });
      b.dataset.id = v.id;
      pressed(b, v.id === view().id);
      return b;
    }));
  };
  // The bar has one line: the text is short (and may be cut), the tip says it all.
  ui.saved = kind => {
    ui.status.textContent = t('sk_st_' + kind);
    ui.status.title = ['local', 'other'].includes(kind) ? t('sk_tip_' + kind) : ui.status.textContent;
    ui.status.dataset.kind = kind;
  };
  ui.steps = store => { ui.undo.disabled = !store.next(false); ui.redo.disabled = !store.next(true); };
  testField(ui.test, c);
  return ui;
}

/* The small field where pressure and brush can be tried; nothing of it is kept. */
function testField(canvas, c) {
  let st = null;
  const paint = () => {
    const k = devicePixelRatio, ctx = canvas.getContext('2d');
    canvas.width = canvas.clientWidth * k;
    canvas.height = canvas.clientHeight * k;
    if (!st) return;
    ctx.setTransform(k, 0, 0, k, 0, 0);
    B.paint(ctx, st, B.samples(st), B.covers(st), .8, {});
  };
  const put = e => {
    const r = canvas.getBoundingClientRect();
    for (const q of e.getCoalescedEvents?.().length ? e.getCoalescedEvents() : [e]) {
      st.points.push(Math.round((q.clientX - r.left) * 100), Math.round((q.clientY - r.top) * 100));
      st.press.push(Math.round(255 * (q.pointerType === 'pen' ? B.curve(c.settings.curve, q.pressure || .5) : .75)));
    }
    paint();
  };
  canvas.addEventListener('pointerdown', e => {
    e.preventDefault();
    canvas.setPointerCapture(e.pointerId);
    const tool = B.BRUSHES.includes(c.settings.tool) ? c.settings.tool : c.settings.lastBrush, b = c.settings.brushes[tool];
    st = { tool, color: c.settings.color, width: Math.min(60, b.width), opacity: b.opacity, points: [], press: [] };
    put(e);
  });
  canvas.addEventListener('pointermove', e => { if (st && canvas.hasPointerCapture(e.pointerId)) put(e); });
  canvas.addEventListener('contextmenu', e => e.preventDefault());
  canvas.addEventListener('touchstart', e => e.preventDefault(), { passive: false });
}

Sketch.build = build;
})();
