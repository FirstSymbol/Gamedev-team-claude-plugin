'use strict';
/* Panels of the brush screen. Builds the elements once; update() shows the present state. No drawing logic here. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};
const B = Sketch.Brushes, K = Sketch.Keys;

const ICONS = {
  line: 'M3 18c5 1 5-5 9-6s4-7 9-6M3 18m-1 0a1 1 0 1 0 2 0a1 1 0 1 0-2 0M21 6m-1 0a1 1 0 1 0 2 0a1 1 0 1 0-2 0',
  points: 'M4 17C6 7 13 5 19 6M2 17h4v4H2zM17 4h4v4h-4zM8 6h4v4H8z',
  pull: 'M2 18c5 0 5-9 10-9s5 9 10 9M12 9V2M9 5l3-3 3 3',
  rub: 'M3 8l3-4 3 5 3-5 3 5 3-5 3 4M12 11v3M10 12.500l2 2 2-2M3 19h18',
  measure: 'M4 7v10M20 7v10M4 12h16M7 9.500L4.500 12 7 14.500M17 9.500l2.500 2.500-2.500 2.500',
  area: 'M5 9l7-5 7 6-2 9-9 1zM8 11l5 7M11 8l5 8',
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
const TOOLS = [['line', 'points', 'pull', 'rub', 'erase', 'whole'], ['pencil', 'ink', 'marker', 'shade', 'picker'], ['pan', 'rotate', 'zoom']];
const CAPTIONS = ['sk_lines', 'sk_notes', null];
const KEY_OF = { line: 'line', points: 'points', pull: 'pull', rub: 'rub', pencil: 'brush', ink: 'brush', marker: 'brush', shade: 'brush', erase: 'eraser', whole: 'eraser', picker: 'picker',
  pan: 'holdPan', rotate: 'holdRotate', zoom: 'holdZoom' };
const COLOURS = ['#111111', '#ffffff', '#8c8c8c', '#e5312b', '#ff8a1f', '#ffd91f', '#3ecf4a', '#16b9b0', '#2f8cff', '#8a4dff', '#ff5fc0', '#8a5a34'];
const FRESH = ['#ff8a1f', '#16b9b0', '#ff5fc0', '#ffd91f', '#8a4dff', '#3ecf4a', '#2f8cff', '#e5312b'];      // for a new line, the first one not in use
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
const dot = color => { const e = el('i', { className: 'sk-dot' }); if (color) e.style.background = color; return e; };
const pressed = (b, on) => b.setAttribute('aria-pressed', !!on);

/* c = the controller (main.js): t, settings, lines(), line(), trace, act(id), setTool, setBrush, setColor, setSetting, app ... */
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
  const tool = id => {
    const b = ui.tools[id] = btn(id, 'sk_' + id, () => c.setTool(id), icon(id), KEY_OF[id]);
    if (TOOLS[0].includes(id)) b.append(el('small', { textContent: t('sk_' + id) }));
    b.dataset.tool = id;
    return b;
  };
  const left = el('div', { className: 'sk-tools', role: 'group', 'aria-label': t('sk_tools') }, ...TOOLS.map((group, i) =>
    el('div', {}, CAPTIONS[i] && el('small', { textContent: t(CAPTIONS[i]) }), ...group.map(tool))));

  /* the lines */
  ui.list = el('div', { className: 'sk-list', role: 'group', 'aria-label': t('sk_lines') });
  ui.about = el('p', { className: 'sk-about' });
  ui.ready = el('button', { type: 'button', className: 'sk-ready', onclick: () => c.app.toggleReady() });
  const lines = el('div', { className: 'sk-lines' }, el('h2', { textContent: t('sk_lines') }), ui.list,
    el('button', { type: 'button', className: 'sk-add', textContent: t('sk_addLine'), onclick: () => ui.openEditor(null) }), ui.about);
  /* The depth of a cross section and the note of a line of the object: small, under the list. */
  const depthText = el('span'), depthRange = el('input', { type: 'range', min: 20, max: 500, step: 1,
    oninput: e => { depthText.textContent = t('depthLabel', { n: ui.depth.n, d: e.target.value }); }, onchange: e => c.setDepth(+e.target.value) });
  ui.depth = { label: el('label', { className: 'sk-depth' }, depthText, depthRange), text: depthText, range: depthRange, n: 1 };
  const noteArea = el('textarea', { rows: 2, maxLength: 2000, oninput: e => c.app.setNote(e.target.dataset.line, e.target.value) });
  ui.lineNote = { label: el('label', { className: 'sk-line-note' }, el('span', { textContent: t('note') }), noteArea), area: noteArea };
  lines.append(ui.depth.label, ui.lineNote.label, ui.ready);

  /* options of the tool */
  const slider = (name, min, max, input, keys) => {
    const range = el('input', { type: 'range', min, max, step: 1, oninput: e => input(+e.target.value) }), value = el('output');
    const label = el('label', { title: t(name) + (keys ? ` (${keyText(keys[0])} ${keyText(keys[1])})` : '') }, el('span', { textContent: t(name) }), range, value);
    return { label, range, value };
  };
  const segments = (name, key, values) => {
    const box = el('div', { className: 'segments', role: 'group', 'aria-label': t(name) }, ...values.map(([v, text, title]) => {
      const b = el('button', { type: 'button', textContent: t(text), title: title ? t(title) : '', onclick: () => c.setSetting(key, v) });
      b.dataset.value = v;
      return b;
    }));
    return { box, row: el('div', { className: 'sk-row' }, el('span', { textContent: t(name) }), box) };
  };
  ui.dot = dot();
  ui.name = el('strong');
  ui.size = slider('sk_size', 0, 100, v => c.setBrush({ width: round(MIN * (MAX / MIN) ** (v / 100)) }), ['smaller', 'bigger']);
  ui.opacity = slider('sk_opacity', 5, 100, v => c.setBrush({ opacity: v / 100 }), ['fainter', 'stronger']);
  ui.smooth = slider('sk_smooth', 0, 10, v => c.setSetting('stabiliser', v));
  ui.smooth.label.title = t('sk_smoothTip');
  ui.level = slider('sk_smooth', 0, 10, v => { ui.level.value.textContent = v; c.level(v, false); });
  ui.level.label.title = t('sk_levelTip');
  ui.level.range.addEventListener('change', e => c.level(+e.target.value, true));
  ui.when = segments('sk_when', 'when', [['after', 'sk_after', 'sk_afterTip'], ['live', 'sk_live', 'sk_liveTip']]);
  const closer = () => {
    const b = el('button', { type: 'button', title: tip(t('sk_do_close'), 'close'), onclick: () => c.act('close') });
    b.addEventListener('pointerenter', () => c.trace.preview(true));
    b.addEventListener('pointerleave', () => c.trace.preview(false));
    return b;
  };
  ui.close = closer();
  ui.remove = el('button', { type: 'button', title: tip(t('sk_do_remove'), 'remove'), textContent: t('sk_remove'), onclick: () => c.act('remove') });
  ui.hint = el('span', { className: 'sk-hint' });
  ui.note = el('span', { className: 'sk-note', role: 'alert', hidden: true });
  const options = el('div', { className: 'sk-options' }, el('div', { className: 'sk-title' }, ui.dot, ui.name), ui.size.label, ui.opacity.label, ui.smooth.label,
    ui.level.label, ui.when.box, ui.close, ui.remove, ui.hint, ui.note);

  /* right side: how it looks, colours of the notes, pen */
  ui.dim = slider('sk_dim', 10, 100, v => c.setSetting('picture', v));
  ui.thick = slider('sk_thick', 1, 10, v => c.setSetting('lineWidth', v));
  ui.fg = el('input', { type: 'color', title: t('sk_color'), 'aria-label': t('sk_color'), oninput: e => c.setColor(e.target.value), onchange: () => c.focus() });
  ui.bg = el('input', { type: 'color', title: t('sk_color2'), 'aria-label': t('sk_color2'), oninput: e => c.setSetting('second', e.target.value), onchange: () => c.focus() });
  const swatches = pick => COLOURS.map((v, i) => {
    const b = el('button', { type: 'button', title: t('sk_c' + (i + 1)), 'aria-label': t('sk_c' + (i + 1)), onclick: () => pick(v) });
    b.style.background = v;
    b.dataset.color = v;
    return b;
  });
  ui.swatches = swatches(v => c.setColor(v));
  ui.curve = segments('sk_curve', 'curve', [['soft', 'sk_soft'], ['normal', 'sk_normal'], ['hard', 'sk_hard']]);
  ui.barrel = segments('sk_barrel', 'barrel', [['pan', 'sk_barrelPan'], ['picker', 'sk_barrelPicker']]);
  ui.test = el('canvas', { className: 'sk-test', role: 'img', 'aria-label': t('sk_test') });
  ui.notes = el('div', { className: 'sk-part' },
    el('h2', { textContent: t('sk_colors') }),
    el('div', { className: 'sk-pair' }, ui.fg, btn('swap', 'sk_swap', () => c.act('swap'), icon('swap')), ui.bg,
      btn('defaults', 'sk_defaults', () => c.act('defaults'), t('sk_defaultsShort'))),
    el('div', { className: 'sk-swatches' }, ...ui.swatches));
  ui.pen = el('div', { className: 'sk-part' }, el('h2', { textContent: t('sk_pen') }), ui.curve.row,
    el('div', { className: 'sk-row' }, el('span', { textContent: t('sk_test') }), ui.test), ui.barrel.row);
  const right = el('div', { className: 'sk-side' }, el('div', { className: 'sk-part' }, el('h2', { textContent: t('sk_look') }), ui.dim.label, ui.thick.label),
    ui.notes, ui.pen);

  /* canvas */
  ui.picture = el('canvas');
  ui.ink = el('canvas');
  ui.lines = el('canvas');
  ui.live = el('canvas', { className: 'sk-live', tabIndex: 0, role: 'img', 'aria-label': t('sk_canvas') });
  ui.ring = el('div', { className: 'sk-ring', hidden: true });
  ui.tagDot = dot();
  ui.tagName = el('span');
  ui.tag = el('div', { className: 'sk-tag', hidden: true }, ui.tagDot, ui.tagName);
  ui.near = closer();
  ui.near.className = 'sk-near';
  ui.near.hidden = true;
  ui.angle = btn('upright', 'sk_upright', () => c.act('upright'), '0°');
  ui.zoom = btn('full', 'sk_full', () => c.act('full'), '100 %');
  ui.flip = btn('flip', 'sk_flip', () => c.act('flip'), icon('flip'));
  const bottom = el('div', { className: 'sk-bottom' }, btn('zoomOut', 'zoomOut', () => c.act('zoomOut'), '−'), ui.zoom,
    btn('zoomIn', 'zoomIn', () => c.act('zoomIn'), '+'), btn('fit', 'sk_fit', () => c.act('fit'), t('zoomFit')), ui.angle, ui.flip);
  ui.back = btn('panels', 'sk_showPanels', () => c.act('panels'), t('sk_showPanels'));
  ui.back.className = 'sk-back';

  /* the small window that changes a line or makes a new one */
  let draft = null;                       // { line: the one being changed or null, name, color, kind, count, sure }
  const choice = (key, values) => values.map(([v, text, picture]) => {
    const b = el('button', { type: 'button', onclick: () => { draft[key] = v; showDraft(); } }, picture && icon(picture), t(text));
    b.dataset.value = v;
    return b;
  });
  ui.edTitle = el('h2');
  ui.edName = el('input', { type: 'text', maxLength: 60, autocomplete: 'off', placeholder: t('sk_lineNameHint'), oninput: e => { draft.name = e.target.value; e.target.removeAttribute('aria-invalid'); } });
  ui.edColor = el('input', { type: 'color', 'aria-label': t('sk_anyColor'), title: t('sk_anyColor'), oninput: e => { draft.color = e.target.value; showDraft(); } });
  ui.edSwatches = swatches(v => { draft.color = v; showDraft(); });
  ui.edKinds = choice('kind', [['line', 'sk_kind_line', 'line'], ['measure', 'sk_kind_measure', 'measure'], ['area', 'sk_kind_area', 'area']]);
  ui.edCounts = choice('count', [['one', 'sk_one'], ['many', 'sk_many']]);
  ui.edDelete = el('button', { type: 'button', className: 'sk-danger', onclick: () => {
    if (c.drawn(draft.line.id, true) && !draft.sure) { draft.sure = true; return showDraft(); }
    const { line } = draft;
    ui.closeEditor();
    c.deleteLine(line);
    c.focus();
  } });
  ui.editor = el('form', { className: 'sk-editor', hidden: true, 'aria-label': t('sk_editLine'), onsubmit: e => {
    e.preventDefault();
    const { line, ...change } = draft;
    if (!c.saveLine(line, change)) { ui.edName.setAttribute('aria-invalid', 'true'); return ui.edName.focus(); }
    ui.closeEditor();
    c.focus();
  } }, ui.edTitle,
  el('label', { className: 'sk-row' }, el('span', { textContent: t('sk_lineName') }), ui.edName),
  el('div', { className: 'sk-row' }, el('span', { textContent: t('sk_lineColor') }), el('div', { className: 'sk-swatches' }, ...ui.edSwatches), ui.edColor),
  el('div', { className: 'sk-row' }, el('span', { textContent: t('sk_kind') }), el('div', { className: 'sk-kinds', role: 'group', 'aria-label': t('sk_kind') }, ...ui.edKinds)),
  el('div', { className: 'sk-row' }, el('span', { textContent: t('sk_count') }), el('div', { className: 'segments', role: 'group', 'aria-label': t('sk_count') }, ...ui.edCounts)),
  el('div', { className: 'sk-row sk-send' }, el('button', { type: 'submit', textContent: t('ok') }),
    el('button', { type: 'button', textContent: t('cancel'), onclick: () => { ui.closeEditor(); c.focus(); } })), ui.edDelete);
  function showDraft() {
    ui.edTitle.textContent = t(draft.line ? 'sk_editLine' : 'sk_newLine');
    ui.edColor.value = draft.color;
    for (const b of ui.edSwatches) pressed(b, b.dataset.color === draft.color);
    for (const b of ui.edKinds) pressed(b, b.dataset.value === draft.kind);
    for (const b of ui.edCounts) pressed(b, b.dataset.value === draft.count);
    ui.edDelete.hidden = !draft.line?.own;
    ui.edDelete.textContent = t(draft.sure ? 'sk_deleteSure' : 'sk_deleteLine');
  }
  ui.openEditor = line => {
    const taken = c.lines().map(l => l.color);
    draft = line ? { line, name: line.name, color: line.color, kind: line.kind, count: line.count }
      : { line: null, name: '', color: FRESH.find(v => !taken.includes(v)) ?? '#ffffff', kind: 'line', count: 'many' };
    ui.edName.value = draft.name;
    ui.edName.removeAttribute('aria-invalid');
    showDraft();
    ui.editor.hidden = false;
    ui.edName.focus();
    ui.edName.select();
  };
  ui.closeEditor = () => { ui.editor.hidden = true; draft = null; };

  ui.area = el('div', { className: 'sk-area' }, ui.picture, ui.ink, ui.lines, ui.live, ui.ring, ui.tag, ui.near, bottom, ui.back, ui.editor);

  /* all keys */
  ui.help = el('dialog', { className: 'sk-help', 'aria-label': t('sk_helpTitle') });
  const groups = ['tools', 'canvas', 'work', 'screen'].map(g => el('section', {}, el('h3', { textContent: t('sk_group_' + g) }),
    el('dl', {}, ...K.ACTIONS.filter(a => a.group === g).flatMap(a => [
      el('dt', {}, ...(a.show ? [a.show] : a.keys.filter(k => !k.includes('Shift+Equal'))).map(k => el('kbd', { textContent: (a.hold ? t('sk_hold') + ' ' : '') + K.label(k, names) }))),
      el('dd', { textContent: t('sk_do_' + a.id) })]))));
  ui.help.append(el('header', {}, el('h2', { textContent: t('sk_helpTitle') }),
    el('button', { type: 'button', textContent: t('sk_close'), onclick: () => ui.help.close() })),
    el('div', { className: 'sk-columns' }, ...groups),
    el('p', { textContent: t('sk_helpMouse') }), el('p', { textContent: t('sk_helpPen') }));
  ui.help.addEventListener('click', e => { if (e.target === ui.help) ui.help.close(); });
  ui.help.addEventListener('close', () => c.focus());

  root.append(top, options, left, lines, ui.area, right, ui.help);
  // A button used with pen or mouse gives the keys back to the canvas (Space must pan, not press it again).
  root.addEventListener('click', e => { if (e.detail && e.target.closest('button') && !ui.help.open && ui.editor.hidden) c.focus(); });
  root.addEventListener('pointerup', e => { if (e.target.matches('input[type=range], input[type=checkbox]')) setTimeout(() => c.focus()); });

  const round = v => v < 2 ? Math.round(v * 10) / 10 : v < 10 ? Math.round(v * 2) / 2 : Math.round(v);

  /* The list is built anew only when something in it changed. */
  let shown = '';
  function showLines(all, now) {
    const here = c.app.view()?.id, rows = all.map(l => ({ ...l, on: l.id === now.id, drawn: c.drawn(l.id), away: !l.views.includes(here) })), key = JSON.stringify(rows);
    if (key === shown) return;
    shown = key;
    const focused = ui.list.contains(document.activeElement) ? document.activeElement.dataset.key : null;
    ui.list.replaceChildren(...rows.map((l, i) => {
      const main = el('button', { type: 'button', className: 'sk-pick', title: l.name + (l.away ? '. ' + t('sk_away') : ''), onclick: () => c.pickLine(l.id) },
        el('small', { textContent: i + 1 }), dot(l.color), el('span', { textContent: l.name }), l.kind === 'line' ? null : icon(l.kind),
        el('b', { textContent: l.drawn ? '✓' : '', title: l.drawn ? t('sk_drawn') : '' }));
      const edit = el('button', { type: 'button', className: 'sk-edit', title: t('sk_editLine'), 'aria-label': t('sk_editLine') + ': ' + l.name,
        onclick: () => ui.openEditor(c.lines().find(q => q.id === l.id)) }, icon('pencil'));
      main.dataset.key = 'm' + l.id;
      edit.dataset.key = 'e' + l.id;
      main.dataset.line = l.id;
      pressed(main, l.on);
      return el('div', { className: 'sk-line' + (l.away ? ' sk-away' : '') }, main, edit);
    }));
    if (focused) [...ui.list.querySelectorAll('button')].find(b => b.dataset.key === focused)?.focus();
    ui.list.querySelector('[aria-pressed=true]')?.scrollIntoView({ block: 'nearest' });
  }

  ui.update = () => {
    const { settings: s, trace } = c, tool = s.tool, brush = s.brushes[tool], outline = ['line', 'points'].includes(tool), all = c.lines(), line = c.line(), measure = line.kind === 'measure';
    for (const [id, b] of Object.entries(ui.tools)) pressed(b, id === tool);
    showLines(all, line);
    ui.about.textContent = line.views.includes(c.app.view()?.id) ? line.hint ?? '' : t('sk_away');
    const section = c.section();
    ui.depth.label.hidden = !section;
    if (section) {
      ui.depth.n = section.n;
      ui.depth.range.value = section.depth;
      ui.depth.text.textContent = t('depthLabel', { n: section.n, d: section.depth });
    }
    ui.lineNote.label.hidden = line.own;
    // While the note is being typed its caret stays where it is.
    if (document.activeElement !== ui.lineNote.area || ui.lineNote.area.dataset.line !== line.id) {
      ui.lineNote.area.dataset.line = line.id;
      ui.lineNote.area.value = line.own ? '' : c.app.note(line.id);
    }
    ui.dot.style.background = ui.tagDot.style.background = line.color;
    ui.dot.hidden = !outline;
    ui.tagName.textContent = line.name;
    ui.name.textContent = ui.name.title = outline ? line.name : t('sk_' + tool);
    const chosen = trace?.chosen, able = trace?.closable, points = outline && !!chosen && Sketch.kindOf(chosen) !== 'measure' && !trace.pen;
    ui.hint.textContent = t('sk_hint_' + (trace?.pen ? 'pen' : points ? 'edit' : outline && measure ? 'measure' : tool === 'line' ? line.kind : tool));
    ui.size.label.hidden = !brush;
    ui.opacity.label.hidden = ui.smooth.label.hidden = !B.BRUSHES.includes(tool);
    if (brush) {
      ui.size.range.value = Math.round(100 * Math.log(brush.width / MIN) / Math.log(MAX / MIN));
      ui.size.value.textContent = String(Math.round(brush.width * 10) / 10).replace('.', t('sk_decimal'));
      ui.opacity.range.value = Math.round(brush.opacity * 100);
      ui.opacity.value.textContent = Math.round(brush.opacity * 100) + ' %';
    }
    ui.smooth.range.value = ui.smooth.value.textContent = s.stabiliser;
    ui.level.label.hidden = ui.close.hidden = !outline || measure;
    ui.when.box.hidden = tool !== 'line' || measure;
    ui.remove.hidden = !outline;
    ui.remove.textContent = t(points && trace.picked.size || trace?.pen ? 'sk_removePoint' : 'sk_remove');
    ui.level.range.value = ui.level.value.textContent = chosen?.smooth ?? s.smooth;
    ui.close.disabled = !able;
    ui.close.textContent = ui.near.textContent = t(able?.closed ? 'sk_open' : 'sk_shut');
    pressed(ui.close, trace?.opening);
    ui.remove.disabled = !chosen;
    ui.placeNear();
    ui.dim.range.value = s.picture;
    ui.dim.value.textContent = s.picture + ' %';
    ui.thick.range.value = ui.thick.value.textContent = s.lineWidth;
    ui.picture.style.opacity = s.picture / 100;
    ui.fg.value = s.color;
    ui.bg.value = s.second;
    ui.notes.hidden = ui.curve.row.hidden = ui.test.parentNode.hidden = c.outline();
    for (const b of ui.swatches) pressed(b, b.dataset.color === s.color);
    for (const [key, seg] of [['curve', ui.curve], ['barrel', ui.barrel], ['when', ui.when]]) for (const b of seg.box.children) pressed(b, b.dataset.value === s[key]);
    const ready = c.app.ready();
    pressed(ui.ready, ready);
    ui.ready.textContent = t(ready ? 'readyOn' : 'ready');
    root.classList.toggle('sk-bare', !!s.bare);
  };

  /* "Close" / "open" beside the end of the chosen line, inside the canvas; where it would lie on a point it is not shown. */
  ui.placeNear = () => {
    const { trace } = c, st = trace?.chosen, show = !!st && Sketch.kindOf(st) === 'line' && c.outline() && trace.editing && !trace.opening && !trace.pen;
    ui.near.hidden = !show;
    if (!show) return;
    const { points: p } = st, [x, y] = c.engine.toScreen(p.at(-2) / 100, p.at(-1) / 100), fit = (v, max) => Math.max(6, Math.min(max, v));
    const { offsetWidth: w, offsetHeight: h } = ui.near;
    for (const [dx, dy] of [[18, -46], [18, 18], [-18 - w, -46], [-18 - w, 18], [18, -90], [18, 62], [-18 - w, -90], [-18 - w, 62]]) {
      const u = fit(x + dx, ui.area.clientWidth - w - 6), v = fit(y + dy, ui.area.clientHeight - 90);
      if (trace.covers(u, v, w, h)) continue;
      ui.near.style.transform = `translate(${u}px, ${v}px)`;
      return;
    }
    ui.near.hidden = true;
  };

  /* A short notice in the place of the hint. */
  let quiet = 0;
  ui.say = (text, warn) => {
    ui.note.textContent = ui.note.title = text;
    ui.note.classList.toggle('sk-warn', !!warn);
    ui.note.hidden = false;
    ui.hint.hidden = true;
    clearTimeout(quiet);
    quiet = setTimeout(ui.hush, warn ? 7000 : 4000);
  };
  ui.hush = () => { ui.note.hidden = true; ui.hint.hidden = false; };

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
    const modes = c.app.modes();
    ui.modes.hidden = modes.length < 2;
    ui.modes.replaceChildren(...modes.map(m => {
      const b = el('button', { type: 'button', textContent: m.name, onclick: () => c.app.setMode(m.id) });
      b.dataset.mode = m.id;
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
