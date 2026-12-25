'use strict';
/* Tracing page. All user-visible text comes from strings.en.json overlaid by the data folder's strings.json;
   object, view and zone names and hints come from objects.json. Picture px -> mm:
   mm = (x - axisX) / pxPerMetre * 1000, h = (groundY - y) / pxPerMetre * 1000. */
(() => {
const $ = id => document.getElementById(id);
const canvas = $('canvas'), ctx = canvas.getContext('2d');
const clone = v => JSON.parse(JSON.stringify(v));

let T = {}, objects = [], obj = null, view = null, zone = null;
let doc = null, rev = 0, loaded = false;
let draft = null, dropped = [];       // our draft lines of the object; saved ids of the ones the owner removed
let derived = 0;              // `changes` when only the heights built from the sketch wait to be saved: no question on leaving
let changes = 0, savedChanges = 0, saving = false, saveTimer = 0, toastTimer = 0;
let undo = [], redo = [], selected = null, selPoint = null;
let cam = { s: 1, x: 0, y: 0 }, fitted = true, mode = 'trace', shapes = null, sketch = null;
let pen = null;               // the unfinished curve: { index: line being continued or null, points, hover }
let drawMode = localStorage.getItem('outline-draw-mode') || (matchMedia('(pointer: fine)').matches ? 'curve' : 'free');
const images = {}, pointers = new Map();
let gesture = null, noteArmed = true, depthArmed = true;

const t = (key, args) => String(T[key] ?? key).replace(/\{(\w+)\}/g, (m, k) => args?.[k] ?? m);
// The data folder this tab was loaded from: the program at this address may later serve another one.
let folder = '';
const fromFolder = () => ({ 'X-Data-Folder': encodeURIComponent(folder) });
const draftKey = () => 'outline-draft:' + folder + '|' + obj.id;
const dirty = () => changes !== savedChanges;

async function getJson(url, optional) {
  const r = await fetch(url, { cache: 'no-store', headers: fromFolder() });
  if (!r.ok) {
    if (optional) return {};
    throw new Error(url + ' ' + r.status);
  }
  return r.json();
}

function toast(text) {
  $('toast').textContent = text;
  $('toast').hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, 6000);
}

function hideToast() {
  clearTimeout(toastTimer);
  $('toast').hidden = true;
}

function status(kind, key) {
  $('status').dataset.kind = kind;
  $('status').textContent = t(key);
}

/* ---------- document ---------- */

const emptyDoc = () => ({ object: obj.id, unit: 'mm', ready: false, zones: {}, notes: {}, hand: {}, own: [] });
const content = () => clone({ zones: doc.zones, notes: doc.notes, hand: doc.hand, own: doc.own });
const OWN_COLOURS = ['#e0ff4f', '#ff6b6b', '#6bffea', '#b794ff', '#ffd6a5', '#ffffff', '#ff7ad9', '#7aa2ff'];
/* The zones of the object, our named lines of the draft and the owner's own named lines (these two in every view). */
const named = (o, custom) => ({ ...o, tool: 'line', custom, views: obj.views.map(v => v.id),
  hint: custom ? t('ownHint') : '' });
const zones = () => [...obj.zones, ...(draft?.own ?? []).map(o => named(o, false)),
  ...(doc?.own ?? []).filter(o => !draft?.own.some(q => q.id === o.id)).map(o => named(o, true))];

/* ---------- our draft lines ---------- */

/* What a line looks like; equal to its `base` = the owner has not changed it. */
const signature = l => [l.points.map(p => [p.x, p.y, p.kind || 'smooth']), l.depth ?? null];
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const untouched = l => !!l.draft && same(signature(l), l.base);
const draftLines = (zid, vid) => draft?.zones[zid]?.[vid] ?? [];
const fromDraft = line => {
  const { id, curve, ...rest } = clone(line);
  return { ...rest, draft: id, base: signature(line) };
};
const isOurs = (zid, vid, line) => draftLines(zid, vid).some(d => d.id === line.draft && same(signature(d), signature(line)));
/* Does the owner's line `l` stand where our line `d` would be? */
const sameSlot = (z, l, d) => !z.pair || l.side === d.side;

function withoutUntouched(all) {
  for (const [id, views] of Object.entries(all)) {
    for (const [vid, list] of Object.entries(views)) {
      views[vid] = list.filter(l => !untouched(l));
      if (!views[vid].length) delete views[vid];
    }
    if (!Object.keys(views).length) delete all[id];
  }
}

/* Draft ids "zone/view/key" that no line on the screen stands for: the owner removed or replaced them. */
function removed() {
  const out = [], known = new Set();
  for (const [zid, views] of Object.entries(draft?.zones ?? {})) {
    for (const [vid, list] of Object.entries(views)) {
      for (const d of list) {
        const id = `${zid}/${vid}/${d.id}`;
        known.add(id);
        if (!linesOf(zid, vid).some(l => l.draft === d.id)) out.push(id);
      }
    }
  }
  return [...dropped.filter(id => !known.has(id)), ...out];
}

/* Adds our lines where the owner has none and did not remove them; unchanged ones follow the current draft. */
function addDraft(gone) {
  if (!draft) return;
  withoutUntouched(doc.zones);
  for (const [zid, views] of Object.entries(draft.zones)) {
    const z = zones().find(q => q.id === zid);
    if (!z) continue;
    for (const [vid, list] of Object.entries(views)) {
      const mine = [...linesOf(zid, vid)];
      for (const d of list) {
        if (gone.includes(`${zid}/${vid}/${d.id}`) || mine.some(l => l.draft ? l.draft === d.id : sameSlot(z, l, d))) continue;
        ((doc.zones[zid] ??= {})[vid] ??= []).push(fromDraft(d));
      }
    }
  }
}

/* Our lines of this zone and view that are not on the screen exactly as we laid them. */
const changedDrafts = () => draftLines(zone.id, view.id)
  .filter(d => !lines().some(l => l.draft === d.id && same(signature(l), signature(d))));

function restore(d) {
  finishPen();
  remember();
  // A section zone holds several lines; elsewhere our line takes the place of the owner's.
  const list = lines().filter(l => l.draft ? l.draft !== d.id : zone.tool === 'section' || !sameSlot(zone, l, d));
  selected = list.push(fromDraft(d)) - 1;
  selPoint = null;
  setLines(list);
  changed();
}
/* Values moved by hand, without the empty groups an Undo or a reset leaves. */
const tidy = hand => Object.fromEntries(Object.entries(hand ?? {}).filter(([, v]) => Object.keys(v).length));
const linesOf = (zid, vid) => doc.zones[zid]?.[vid] ?? [];
const lines = () => linesOf(zone.id, view.id);
const zoneDone = z => Object.values(doc.zones[z.id] ?? {}).some(l => l.length);

function setLines(list) {
  const z = doc.zones[zone.id] ??= {};
  if (list.length) z[view.id] = list;
  else delete z[view.id];
  if (!Object.keys(z).length) delete doc.zones[zone.id];
}

function remember() {
  undo.push(content());
  if (undo.length > 200) undo.shift();
  redo = [];
}

function changed() {
  doc.ready = false;
  touch();
}

function touch() {
  changes++;
  // The draft survives a reload or a crash while the server is down.
  try {
    localStorage.setItem(draftKey(), JSON.stringify({ base: rev, doc, dropped: removed() }));
  } catch { /* storage full or off */ }
  status('wait', 'saving');
  schedule(300);
  refresh();
}

function schedule(ms) {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(save, ms);
}

/* Fills the numbers artists read, from picture px. */
function measured() {
  const out = clone(doc);
  out.views = {};
  for (const v of obj.views) {
    out.views[v.id] = { axis: v.axis, sign: v.sign, offset: v.offset, pxPerMetre: v.pxPerMetre, axisX: v.axisX,
      groundY: v.groundY, img: v.img };
  }
  delete out.hand;
  if (draft) {
    out.dropped = removed();
    out.draftRev = draft.rev;
  }
  // Curved lines carry the kind of every point and the curve itself in mm, so a script needs no curve maths.
  for (const z of zones()) {
    if (z.tool !== 'line' && z.tool !== 'area') continue;
    for (const [vid, list] of Object.entries(out.zones[z.id] ?? {})) {
      const v = obj.views.find(q => q.id === vid);
      if (!v) continue;
      for (const line of list) {
        for (const p of line.points) p.kind ??= 'smooth';
        line.curve = window.Curve.sample(line.points).map(p => [Math.round((p.x - v.axisX) / v.pxPerMetre * 1000),
          Math.round((v.groundY - p.y) / v.pxPerMetre * 1000)]);
        if (z.custom || z.id.startsWith('ours-')) line.name = z.name;    // survives even a save by an older page
      }
    }
  }
  if (!doc.ready) withoutUntouched(out.zones);      // our unchanged lines are written only when the owner accepts them
  // `result` is what artists read; `hand` is what the page needs to build it again.
  out.levels = { hand: tidy(doc.hand), result: window.Levels.compute(obj, whole()) };
  if (out.levels.result) for (const s of [...out.levels.result.levels, ...out.levels.result.tubes.flatMap(q => q.rings)]) {
    if (!Object.keys(s.from).length) delete s.from;
  }
  return out;
}

async function save() {
  if (!loaded || saving || !dirty()) return;
  saving = true;
  const sent = changes, key = draftKey(), id = obj.id;
  try {
    const r = await fetch('/api/state/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json', ...fromFolder() },
      body: JSON.stringify({ base: rev, doc: measured() }), signal: AbortSignal.timeout(8000) });
    if (r.status === 412) {
      status('unsaved', 'otherFolder');
      schedule(2000);
    } else if (r.status === 409) {
      conflict(await r.json(), content());
    } else {
      if (!r.ok) throw new Error(r.status);
      rev = (await r.json()).rev;
      savedChanges = sent;
      if (!dirty()) {
        localStorage.removeItem(key);
        status('saved', 'saved');
      } else schedule(100);
    }
  } catch {
    status('unsaved', 'unsaved');
    schedule(2000);
  } finally {
    saving = false;
  }
}

/* Another window saved first: show its version and keep ours one Undo away. */
function conflict(stored, mine) {
  take(stored);
  undo.push(mine);
  redo = [];
  savedChanges = changes;
  localStorage.removeItem(draftKey());
  status('saved', 'saved');
  toast(t('conflict'));
  refresh();
}

function take(stored) {
  rev = stored.rev ?? 0;
  doc = emptyDoc();
  if (rev) Object.assign(doc, { ready: !!stored.ready, zones: stored.zones ?? {}, notes: stored.notes ?? {},
    hand: stored.levels?.hand ?? {}, own: stored.own ?? [] });
  dropped = stored.dropped ?? [];
  if (draft && stored.draftRev !== draft.rev) doc.ready = false;     // our lines changed: to be looked at again
  for (const [id, views] of Object.entries(doc.zones)) {
    for (const line of Object.values(views).flat()) {
      if (/^(own|ours)-/.test(id) && !doc.own.some(o => o.id === id) && !draft?.own.some(o => o.id === id)) {
        doc.own.push({ id, name: line.name ?? id, colour: OWN_COLOURS[doc.own.length % OWN_COLOURS.length] });
      }
      delete line.curve;          // built again when saving
      delete line.name;
    }
  }
  addDraft(dropped);
  pen = null;
  selected = selPoint = null;
  $('note').value = doc.notes[zone.id] ?? '';
}

async function openObject(id) {
  loaded = false;
  hideToast();                     // what it said was about the object left
  obj = objects.find(o => o.id === id);
  view = obj.views[0];
  zone = obj.zones.find(z => z.views.includes(view.id)) ?? obj.zones[0];
  undo = []; redo = []; changes = savedChanges = 0;
  doc = emptyDoc();
  status('wait', 'loading');
  // A draft of an older page has no folder in its name: it moves to this one.
  const old = localStorage.getItem('outline-draft:' + obj.id);
  if (old !== null) {
    if (localStorage.getItem(draftKey()) === null) localStorage.setItem(draftKey(), old);
    localStorage.removeItem('outline-draft:' + obj.id);
  }
  const [stored, ours] = await Promise.all([getJson('/api/state/' + obj.id),
    getJson(`/data/draft/${obj.id}.json`, true)]);
  draft = ours.zones ? ours : null;
  $('lineLegend').hidden = !draft;
  take(stored);
  loaded = true;
  let copy = null;
  try { copy = JSON.parse(localStorage.getItem(draftKey())); } catch { /* broken copy */ }
  const unchanged = d => same([d.zones, d.notes, d.ready, tidy(d.hand ?? doc.hand), d.own ?? doc.own],
    [doc.zones, doc.notes, doc.ready, tidy(doc.hand), doc.own]);
  let recovered = false;
  if (copy?.doc && (!unchanged(copy.doc) || !same(copy.dropped ?? removed(), removed()))) {
    // A copy of the first version of the page has no `hand`: keep the saved one.
    const mine = { zones: copy.doc.zones, notes: copy.doc.notes, hand: copy.doc.hand ?? clone(doc.hand),
      own: copy.doc.own ?? clone(doc.own) };
    if (copy.base === rev) {
      Object.assign(doc, mine, { ready: copy.doc.ready });
      dropped = copy.dropped ?? dropped;
      addDraft(dropped);
      $('note').value = doc.notes[zone.id] ?? '';
      recovered = true;
    } else {
      undo.push(mine);
      toast(t('conflict'));
      localStorage.removeItem(draftKey());
    }
  } else localStorage.removeItem(draftKey());
  buildViews();
  shapes.reset();
  for (const b of $('modes').children) b.disabled = !['trace', 'sketch'].includes(b.dataset.mode) && !obj.form;
  if (!obj.form && ['levels', '3d'].includes(mode)) setMode('sketch');
  setView(view.id);
  if (recovered) touch();
  else status('saved', 'saved');
}

/* ---------- panel ---------- */

function button(label, onClick) {
  const b = document.createElement('button');
  b.type = 'button';
  b.textContent = label;
  b.addEventListener('click', onClick);
  return b;
}

function buildViews() {
  $('views').replaceChildren(...obj.views.map(v => {
    const b = button(v.name, () => pickView(v));
    b.dataset.id = v.id;
    return b;
  }));
  $('zones').dataset.of = '';
}

function buildZones() {
  const list = zones(), of = JSON.stringify(list.map(z => [z.id, z.name]));
  if ($('zones').dataset.of === of) return;
  $('zones').dataset.of = of;
  $('zones').replaceChildren(...list.map(z => {
    const b = button('', () => setZone(z.id));
    const dot = document.createElement('i');
    dot.style.color = z.colour;
    b.append(dot, z.name);
    b.dataset.id = z.id;
    return b;
  }));
}

/* ---------- own lines ---------- */

let naming = null;            // 'new', the id being renamed, or null

function askName(id) {
  finishPen();
  naming = id;
  $('nameRow').hidden = false;
  $('name').value = id === 'new' ? '' : doc.own.find(o => o.id === id).name;
  $('name').focus();
}

function closeName() {
  naming = null;
  $('nameRow').hidden = true;
}

function saveName() {
  const name = $('name').value.trim();
  if (!name || !loaded) return $('name').focus();
  remember();
  let id = naming;
  if (id === 'new') {
    let n = 1;
    while (doc.own.some(o => o.id === 'own-' + n) || doc.zones['own-' + n]) n++;
    id = 'own-' + n;
    doc.own.push({ id, name, colour: OWN_COLOURS[(n - 1) % OWN_COLOURS.length] });
  } else doc.own.find(o => o.id === id).name = name;
  closeName();
  changed();
  setZone(id);
}

function deleteOwn() {
  if (!zone.custom) return;
  pen = null;
  closeName();
  remember();
  const id = zone.id;
  doc.own = doc.own.filter(o => o.id !== id);
  delete doc.zones[id];
  delete doc.notes[id];
  selected = selPoint = null;
  changed();
  toast(t('ownDeleted'));
}

/* ---------- pen: a curve by points ---------- */

const curved = () => zone.tool === 'line' || zone.tool === 'area';
const byPoints = () => curved() && drawMode === 'curve';

/* A view holds one line (a pair zone: one per side); own lines and sections pile up. A new line never
   writes over an old one: the old one is deleted first. */
const single = () => !zone.custom && zone.tool !== 'section';
const taken = side => single() && lines().some(l => !zone.pair || l.side === side);
const full = () => single() && lines().length >= (zone.pair ? 2 : 1);

function refuse() {
  toast(t('lineTaken'));
  refresh();
}

/* Puts the unfinished line into the document; one point is not a line. */
function finishPen() {
  if (!pen) return;
  const p = pen;
  pen = null;
  if (p.points.length < 2) return refresh();
  const line = { points: p.points.map(q => ({ ...point(q.x, q.y), ...(q.kind ? { kind: q.kind } : {}) })) };
  const list = clone(lines());
  let at = p.index;
  if (at != null && list[at].draft) Object.assign(line, { draft: list[at].draft, base: list[at].base });
  if (zone.pair) line.side = at == null ? sideOf(line.points) : list[at].side;
  if (at == null) {
    if (taken(line.side)) return refuse();
    at = list.push(line) - 1;
  } else list[at] = line;
  remember();
  setLines(list);
  selected = at;
  selPoint = null;
  changed();
}

function cancelPen() {
  pen = null;
  refresh();
}

function backPen() {
  pen.points.pop();
  if (!pen.points.length) pen = null;
  refresh();
}

/* Goes on from the end of the selected line (from its start if the first point is selected). */
function continueLine() {
  const at = selected ?? lines().length - 1;
  const line = lines()[at];
  if (!line || !curved()) return;
  const points = clone(line.points);
  if (selPoint === 0) points.reverse();
  drawMode = 'curve';
  localStorage.setItem('outline-draw-mode', drawMode);
  pen = { index: at, points };
  selPoint = null;
  refresh();
}

function toggleKind() {
  const p = current()?.points[selPoint];
  if (!p) return;
  remember();
  p.kind = p.kind === 'corner' ? 'smooth' : 'corner';
  changed();
}

function setView(id) {
  if (loaded) finishPen();
  view = obj.views.find(v => v.id === id);
  if (!zone.views.includes(id)) zone = zones().find(z => z.views.includes(id)) ?? zone;
  selected = selPoint = null;
  $('note').value = doc.notes[zone.id] ?? '';
  noteArmed = true;
  image(view);
  fit();
  refresh();
  if (mode === 'sketch') sketch.sync();
}

function image(v) {
  if (!images[v.img]) {
    const img = images[v.img] = new Image();
    img.onload = () => { draw(); if (mode === 'levels') shapes.draw(); };
    img.src = '/data/' + v.img;
  }
  return images[v.img];
}

function setZone(id) {
  finishPen();
  closeName();
  zone = zones().find(z => z.id === id);
  selected = selPoint = null;
  $('note').value = doc.notes[zone.id] ?? '';
  noteArmed = true;
  if (!zone.views.includes(view.id)) setView(zone.views[0]);
  else refresh();
  $('zones').querySelector(`[data-id="${CSS.escape(id)}"]`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

const mmX = x => Math.round((x - view.axisX) / view.pxPerMetre * 1000);
const mmH = y => Math.round((view.groundY - y) / view.pxPerMetre * 1000);
const point = (x, y) => ({ x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10, mm: mmX(x), h: mmH(y) });
const lengthMm = p => Math.round(Math.hypot(p[1].x - p[0].x, p[1].y - p[0].y) / view.pxPerMetre * 1000);
const straight = () => zone.tool === 'width' || zone.tool === 'section';
/* The line the facts and the depth slider speak about. */
const current = () => lines()[selected ?? lines().length - 1];

function facts() {
  const line = current();
  if (!line) return '';
  const p = line.points, hs = p.map(q => q.h), xs = p.map(q => q.mm);
  if (straight()) {
    const out = [t('factWidth', { w: line.length, h: Math.round((hs[0] + hs[1]) / 2) })];
    if (zone.tool === 'section') out.push(t('factDepth', { d: line.depth }));
    return out.join('\n');
  }
  return [...(draft ? [t(isOurs(zone.id, view.id, line) ? 'lineOurs' : 'lineYours')] : []),
    t('factHeight', { a: Math.min(...hs), b: Math.max(...hs) }),
    t('factAxis', { a: Math.min(...xs.map(Math.abs)), b: Math.max(...xs.map(Math.abs)) }),
    t('factPoints', { n: p.length })].join('\n');
}

function refresh() {
  // Undo may remove the own line that was open; a renamed one is a new object.
  zone = zones().find(z => z.id === zone.id) ?? obj.zones.find(z => z.views.includes(view.id)) ?? obj.zones[0];
  buildZones();
  for (const b of $('views').children) b.setAttribute('aria-pressed', b.dataset.id === view.id);
  for (const b of $('zones').children) {
    const z = zones().find(q => q.id === b.dataset.id);
    b.setAttribute('aria-pressed', z.id === zone.id);
    b.classList.toggle('done', zoneDone(z));
    b.classList.toggle('away', !z.views.includes(view.id));
    b.classList.toggle('drafted', zoneDone(z) &&Object.entries(doc.zones[z.id])
      .every(([vid, list]) => list.every(l => isOurs(z.id, vid, l))));
  }
  $('restoreRow').replaceChildren(...(mode === 'trace' ? changedDrafts() : []).map(d => {
    const which = d.side ? t('side_' + d.side) : draftLines(zone.id, view.id).length > 1 ? d.id : '';
    return button(which ? t('restoreWhich', { which }) : t('restore'), () => restore(d));
  }));
  $('hint').textContent = zone.views.includes(view.id) ? zone.hint : t('awayZone');
  $('facts').textContent = facts() || t(byPoints() ? 'drawPoints' : 'draw');
  const line = zone.tool === 'section' ? current() : null;
  $('depthRow').hidden = !line;
  if (line) {
    $('depth').value = line.depth;
    $('depthText').textContent = t('depthLabel', { n: (selected ?? lines().length - 1) + 1, d: line.depth });
  }
  $('undo').disabled = !undo.length && !pen;
  $('redo').disabled = !redo.length;
  $('delPoint').disabled = !(selPoint != null && !straight() && current()?.points.length > 2);
  $('delLine').disabled = !current() || !!pen;
  $('drawMode').hidden = !curved();
  for (const b of $('drawMode').children) b.setAttribute('aria-pressed', b.dataset.draw === drawMode);
  $('penRow').hidden = !pen;
  $('kind').disabled = !(curved() && !pen && current()?.points[selPoint]);
  $('kind').textContent = t(current()?.points[selPoint]?.kind === 'corner' ? 'toSmooth' : 'toCorner');
  $('extend').disabled = !(curved() && current() && !pen);
  $('renameOwn').hidden = $('deleteOwn').hidden = !zone.custom;
  $('ready').setAttribute('aria-pressed', !!doc.ready);
  $('ready').textContent = t(doc.ready ? 'readyOn' : 'ready');
  draw();
  if (mode === 'levels') { shapes.panel(); shapes.draw(); }
  if (mode === '3d') show3d();
  if (mode === 'sketch') sketch.refresh();
}

/* All lines of this document for the brush screen, which takes them over: see sketch/old.js. */
const oldLines = () => loaded ? zones().flatMap(z => obj.views.flatMap(v => linesOf(z.id, v.id).map(l =>
  ({ zone: z.id, view: v.id, points: l.points, depth: l.depth, draft: untouched(l) ? l.draft : null,
    straight: ['width', 'section'].includes(z.tool), size: Math.max(v.width / 1.4, v.height) / 1000 })))) : null;
/* The document as the heights and the 3D view read it: with the lines of the brush screen as they are now. */
function whole() {
  const drawn = obj.form && sketch?.zones(obj.id);
  if (!drawn) return doc;
  const tools = Object.fromEntries(zones().map(z => [z.id, z.tool]));
  for (const [zid, views] of Object.entries(drawn)) {
    for (const [vid, list] of Object.entries(views)) {
      const v = obj.views.find(q => q.id === vid);
      if (!v) continue;
      for (const line of list) {
        for (const p of line.points) { p.mm = Math.round((p.x - v.axisX) / v.pxPerMetre * 1000); p.h = Math.round((v.groundY - p.y) / v.pxPerMetre * 1000); }
        // levels.js reads the size of a measure, and of a cross section its depth too.
        if (tools[zid] !== 'width' && tools[zid] !== 'section') continue;
        const [a, b] = [line.points[0], line.points.at(-1)];
        line.length = Math.round(Math.hypot(b.x - a.x, b.y - a.y) / v.pxPerMetre * 1000);
        if (tools[zid] === 'section') line.depth ??= Math.min(500, Math.max(20, line.length));
      }
    }
  }
  return { ...doc, zones: drawn };
}

async function toggleReady() {
  if (!loaded) return;
  finishPen();
  const ready = !doc.ready, at = doc;
  if (ready && !zones().some(zoneDone) && !await sketch.has(obj.id)) return toast(t('readyEmpty'));
  if (doc !== at) return;          // another object or version was opened meanwhile
  doc.ready = ready;
  touch();
  if (!doc.ready) return hideToast();
  // Each object is marked by itself: say which are and which are not yet.
  const marked = await Promise.all(objects.map(async o => o === obj || (await getJson('/api/state/' + o.id, true)).ready === true));
  if (doc !== at || !doc.ready) return;
  const names = yes => objects.filter((o, i) => marked[i] === yes).map(o => '«' + o.name + '»').join(', ');
  toast(t(marked.every(Boolean) ? 'readyAll' : 'readyToast').replace('{done}', names(true)).replace('{left}', names(false)));
}

/* ---------- screens ---------- */

function show3d() {
  const shape = shapes.data();
  const model = !!shape && !obj.form.box;
  $('oursShapeRow').hidden = !model;
  $('legendOurs').hidden = !model || !$('oursShape').checked;
  if (shape) window.View3D?.show(shape, model && $('oursShape').checked
    ? window.Levels.compute(obj, { zones: {}, hand: {} }) : null);
}

function setMode(next) {
  if (view) finishPen();
  mode = next;
  document.body.dataset.mode = mode;
  for (const b of $('modes').children) b.setAttribute('aria-pressed', b.dataset.mode === mode);
  $('canvas').hidden = mode !== 'trace';
  $('shape').hidden = mode !== 'levels';
  $('three').hidden = mode !== '3d';
  $('views').hidden = mode === 'levels';
  for (const id of ['zoomIn', 'zoomOut', 'zoomFit']) $(id).hidden = mode === 'levels';
  if (!view) return;
  if (mode === 'sketch') return sketch.show();
  sketch.hide();
  refresh();
  if (mode === 'trace' && fitted) fit();
  else if (mode !== 'trace') sketch.has(obj.id).then(() => { if (mode === next) refresh(); });     // its lines shape the figure
}

/* A view button in 3D turns the camera instead of switching the picture. */
function pickView(v) {
  if (mode !== '3d') return setView(v.id);
  window.View3D?.face(v.axis === 'x' ? (v.sign > 0 ? 0 : Math.PI) : v.sign * Math.PI / 2);
}

function zoomButton(k) {
  if (mode === '3d') window.View3D?.zoom(k);
  else zoomAt(canvas.clientWidth / 2, canvas.clientHeight / 2, k);
}

/* ---------- picture ---------- */

function fit() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const s = Math.min(w / view.width, h / view.height) * .98 || 1;
  cam = { s, x: (w - view.width * s) / 2, y: (h - view.height * s) / 2 };
  fitted = true;
  draw();
}

function zoomAt(px, py, k) {
  const s = Math.min(8, Math.max(.1, cam.s * k));
  cam.x = px - (px - cam.x) * s / cam.s;
  cam.y = py - (py - cam.y) * s / cam.s;
  cam.s = s;
  fitted = false;
  draw();
}

function trace(points) {
  ctx.beginPath();
  points.forEach((p, i) => {
    const x = cam.x + (p.x ?? p[0]) * cam.s, y = cam.y + (p.y ?? p[1]) * cam.s;
    if (i) ctx.lineTo(x, y);
    else ctx.moveTo(x, y);
  });
}

function stroke(colour, width) {
  ctx.strokeStyle = '#000a';
  ctx.lineWidth = width + 2;
  ctx.stroke();
  ctx.strokeStyle = colour;
  ctx.lineWidth = width;
  ctx.stroke();
}

function draw() {
  if (!view) return;
  const dpr = window.devicePixelRatio || 1;
  const w = Math.round(canvas.clientWidth * dpr), h = Math.round(canvas.clientHeight * dpr);
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, canvas.clientWidth, canvas.clientHeight);
  ctx.lineJoin = ctx.lineCap = 'round';
  const img = images[view.img];
  if (img?.complete && img.naturalWidth) ctx.drawImage(img, cam.x, cam.y, view.width * cam.s, view.height * cam.s);
  if ($('ours').checked) {
    for (const m of view.model ?? []) {
      trace(m.points);
      ctx.setLineDash([6, 4]);
      stroke('#fff', 1.5);
      ctx.setLineDash([]);
    }
  }
  const width = +$('lineWidth').value;
  for (const z of zones()) {
    if (z.id === zone.id) continue;
    ctx.globalAlpha = .45;
    for (const line of linesOf(z.id, view.id)) paint(line, z, width);
    ctx.globalAlpha = 1;
  }
  const dot = (p, on) => {
    const x = cam.x + p.x * cam.s, y = cam.y + p.y * cam.s, r = width / 2 + (on ? 6 : 3.5);
    ctx.beginPath();
    if (p.kind === 'corner') ctx.rect(x - r, y - r, r * 2, r * 2);
    else ctx.arc(x, y, r, 0, 7);
    ctx.fillStyle = on ? '#fff' : zone.colour;
    ctx.fill();
    ctx.strokeStyle = '#000';
    ctx.lineWidth = 1.5;
    ctx.stroke();
  };
  lines().forEach((line, i) => {
    if (pen && pen.index === i) return;
    paint(line, zone, width);
    line.points.forEach((p, j) => dot(p, i === selected && j === selPoint));
  });
  if (pen) {
    trace(shaped(pen.points, zone));
    stroke(zone.colour, width);
    if (pen.hover) {          // live preview from the last point to the cursor
      const all = window.Curve.sample([...pen.points, pen.hover]);
      ctx.setLineDash([7, 5]);
      trace(all.filter(p => p.seg >= pen.points.length - 1));
      stroke(zone.colour, Math.max(1, width - 1));
      ctx.setLineDash([]);
    }
    pen.points.forEach((p, j) => dot(p, j === pen.points.length - 1));
  }
  if (gesture?.kind === 'draw' && gesture.path.length > 1 && !byPoints()) {
    trace(straight() ? [gesture.path[0], gesture.path.at(-1)] : gesture.path);
    stroke(zone.colour, width);
  }
}

/* Our unchanged line is dashed, the owner's is solid. */
function paint(line, z, width) {
  trace(shaped(line.points, z));
  if (isOurs(z.id, view.id, line)) ctx.setLineDash([9, 7]);
  stroke(z.colour, width);
  ctx.setLineDash([]);
}

const shaped = (points, z) => z.tool === 'line' || z.tool === 'area' ? window.Curve.sample(points) : points;

/* ---------- strokes ---------- */

function segmentDistance(p, a, b) {
  const dx = b.x - a.x, dy = b.y - a.y, l = dx * dx + dy * dy;
  const k = l ? Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l)) : 0;
  return Math.hypot(p.x - a.x - k * dx, p.y - a.y - k * dy);
}

function reduce(path, eps) {
  if (path.length < 3) return path;
  let best = 0, at = 0;
  for (let i = 1; i < path.length - 1; i++) {
    const d = segmentDistance(path[i], path[0], path.at(-1));
    if (d > best) { best = d; at = i; }
  }
  if (best <= eps) return [path[0], path.at(-1)];
  return [...reduce(path.slice(0, at + 1), eps).slice(0, -1), ...reduce(path.slice(at), eps)];
}

/* A freehand path becomes a smooth line of about 8-14 points. */
function simplify(path) {
  let smooth = path;
  for (let n = 0; n < 2; n++) {
    smooth = smooth.map((p, i) => i && i < smooth.length - 1
      ? { x: (smooth[i - 1].x + 2 * p.x + smooth[i + 1].x) / 4, y: (smooth[i - 1].y + 2 * p.y + smooth[i + 1].y) / 4 } : p);
  }
  let eps = 1 / cam.s, out = reduce(smooth, eps);
  while (out.length > 14) out = reduce(smooth, eps *= 1.25);
  while (out.length < 8) {          // split the longest gap along the drawn path
    let gap = 0, add = null;
    for (let i = 0; i < out.length - 1; i++) {
      const a = smooth.indexOf(out[i]), b = smooth.indexOf(out[i + 1]);
      const len = Math.hypot(out[i + 1].x - out[i].x, out[i + 1].y - out[i].y);
      if (b - a > 1 && len > gap) { gap = len; add = { at: i + 1, p: smooth[(a + b) >> 1] }; }
    }
    if (!add) break;
    out.splice(add.at, 0, add.p);
  }
  return out;
}

/* Which side of the axis a line of a paired zone is on, in the words of the model. */
function sideOf(points) {
  const s = view.sign * (points.reduce((a, p) => a + p.x, 0) / points.length - view.axisX);
  return view.axis === 'x' ? (s >= 0 ? 'his_left' : 'his_right') : (s >= 0 ? 'back' : 'front');
}

function addStroke(path) {
  const list = clone(lines());
  let at;
  if (straight()) {
    const p = [point(path[0].x, path[0].y), point(path.at(-1).x, path.at(-1).y)];
    const line = { points: p, length: lengthMm(p) };
    if (zone.tool === 'section') line.depth = Math.min(500, Math.max(20, line.length));
    else if (taken()) return refuse();
    at = list.push(line) - 1;
  } else {
    const line = { points: simplify(path).map(p => point(p.x, p.y)) };
    if (zone.pair) line.side = sideOf(line.points);
    if (taken(line.side)) return refuse();
    at = list.push(line) - 1;
  }
  remember();
  setLines(list);
  selected = at;
  selPoint = null;
  changed();
}

function hitPoint(s, radius) {
  let best = null;
  lines().forEach((line, i) => line.points.forEach((p, j) => {
    const d = Math.hypot(cam.x + p.x * cam.s - s.x, cam.y + p.y * cam.s - s.y);
    if (d <= radius && (!best || d < best.d)) best = { i, j, d };
  }));
  return best;
}

function hitLine(at, radius) {
  let best = null;
  lines().forEach((line, i) => {
    const p = shaped(line.points, zone);
    for (let n = 0; n < p.length - 1; n++) {
      const d = segmentDistance(at, p[n], p[n + 1]) * cam.s;
      if (d <= radius && (!best || d < best.d)) best = { i, j: p[n].seg ?? n, d };
    }
  });
  return best;
}

const screen = e => {
  const r = canvas.getBoundingClientRect();
  return { x: e.clientX - r.left, y: e.clientY - r.top };
};
const picture = s => ({
  x: Math.min(view.width, Math.max(0, (s.x - cam.x) / cam.s)),
  y: Math.min(view.height, Math.max(0, (s.y - cam.y) / cam.s))
});
const pinch = () => {
  const [a, b] = [...pointers.values()];
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) || 1 };
};

canvas.addEventListener('pointerdown', e => {
  if (!loaded) return;
  e.preventDefault();
  document.activeElement?.blur();
  canvas.setPointerCapture(e.pointerId);
  const s = screen(e);
  pointers.set(e.pointerId, s);
  if (pointers.size === 2) {          // a second finger cancels the stroke and moves the picture
    if (gesture?.kind === 'drag' && gesture.moved) Object.assign(doc, gesture.before);
    gesture = { kind: 'pinch', ...pinch() };
    return refresh();
  }
  if (pointers.size > 2) return;
  if (e.button === 1 || e.button === 2) { gesture = { kind: 'pan', ...s }; return; }
  const radius = e.pointerType === 'mouse' ? 10 : 18;
  if (pen) {
    // A second click on the last point (a double click) finishes; on an earlier point moves it; elsewhere adds one.
    const j = pen.points.findLastIndex(p => Math.hypot(cam.x + p.x * cam.s - s.x, cam.y + p.y * cam.s - s.y) <= radius);
    if (j >= 0 && j === pen.points.length - 1) return finishPen();
    gesture = { kind: 'pen', j: j < 0 ? pen.points.push(picture(s)) - 1 : j };
    pen.hover = null;
    return refresh();
  }
  const hit = hitPoint(s, radius);
  if (hit) {
    selected = hit.i; selPoint = hit.j;
    gesture = { kind: 'drag', start: s, moved: false, before: content() };
  } else if (zone.views.includes(view.id)) {
    if (byPoints() && !full() && !hitLine(picture(s), radius)) {
      pen = { index: null, points: [picture(s)] };
      selected = selPoint = null;
      gesture = { kind: 'pen', j: 0 };
    } else gesture = { kind: 'draw', start: s, radius, far: 0, path: [picture(s)] };
  }
  refresh();
});

canvas.addEventListener('pointermove', e => {
  if (!pointers.has(e.pointerId)) {
    if (pen && e.pointerType === 'mouse') { pen.hover = picture(screen(e)); draw(); }
    return;
  }
  const s = screen(e);
  pointers.set(e.pointerId, s);
  if (!gesture) return;
  if (gesture.kind === 'pinch') {
    if (pointers.size < 2) return;
    const now = pinch();
    cam.x += now.x - gesture.x;
    cam.y += now.y - gesture.y;
    zoomAt(now.x, now.y, now.d / gesture.d);
    Object.assign(gesture, now);
  } else if (gesture.kind === 'pan') {
    cam.x += s.x - gesture.x;
    cam.y += s.y - gesture.y;
    gesture.x = s.x; gesture.y = s.y;
    fitted = false;
    draw();
  } else if (gesture.kind === 'pen') {
    if (pen) Object.assign(pen.points[gesture.j], picture(s));
    draw();
  } else if (gesture.kind === 'drag') {
    if (!gesture.moved && Math.hypot(s.x - gesture.start.x, s.y - gesture.start.y) < 4) return;
    gesture.moved = true;
    const line = lines()[selected], at = picture(s);
    Object.assign(line.points[selPoint], point(at.x, at.y));
    if (straight()) line.length = lengthMm(line.points);
    $('facts').textContent = facts();
    draw();
  } else {
    gesture.far = Math.max(gesture.far, Math.hypot(s.x - gesture.start.x, s.y - gesture.start.y));
    gesture.path.push(picture(s));
    draw();
  }
});

function release(e, cancelled) {
  if (!pointers.delete(e.pointerId)) return;
  const g = gesture;
  if (!g) return;
  if (g.kind === 'pinch') { if (!pointers.size) gesture = null; return; }
  gesture = null;
  if (g.kind === 'drag' && g.moved) {
    undo.push(g.before);
    redo = [];
    changed();
  } else if (g.kind === 'draw' && !cancelled) {
    if (g.far >= 12 && !byPoints()) return addStroke(g.path);
    const hit = hitLine(g.path[0], g.radius);
    if (hit && !straight()) {
      remember();
      const at = point(g.path[0].x, g.path[0].y);
      lines()[hit.i].points.splice(hit.j + 1, 0, at);
      selected = hit.i; selPoint = hit.j + 1;
      changed();
    } else {
      if (hit) selected = hit.i;
      selPoint = null;
      if (!hit && full()) refuse();
      else refresh();
    }
  } else refresh();
}
canvas.addEventListener('pointerup', e => release(e, false));
canvas.addEventListener('pointercancel', e => release(e, true));
canvas.addEventListener('contextmenu', e => e.preventDefault());
canvas.addEventListener('wheel', e => {
  e.preventDefault();
  const s = screen(e);
  zoomAt(s.x, s.y, Math.exp(-e.deltaY * .0015));
}, { passive: false });

/* ---------- controls ---------- */

function step(from, to) {
  if (!from.length) return;
  to.push(content());
  Object.assign(doc, from.pop());
  selected = selPoint = null;
  $('note').value = doc.notes[zone.id] ?? '';
  noteArmed = true;
  if (document.activeElement?.matches('input[type=number]')) document.activeElement.blur();
  changed();
}

function wire() {
  $('undo').addEventListener('click', () => pen ? backPen() : step(undo, redo));
  $('redo').addEventListener('click', () => step(redo, undo));
  for (const b of $('drawMode').children) {
    b.addEventListener('click', () => {
      finishPen();
      drawMode = b.dataset.draw;
      localStorage.setItem('outline-draw-mode', drawMode);
      refresh();
    });
  }
  $('penDone').addEventListener('click', finishPen);
  $('penCancel').addEventListener('click', cancelPen);
  $('kind').addEventListener('click', toggleKind);
  $('extend').addEventListener('click', continueLine);
  $('addOwn').addEventListener('click', () => loaded && askName('new'));
  $('renameOwn').addEventListener('click', () => askName(zone.id));
  $('deleteOwn').addEventListener('click', deleteOwn);
  $('nameOk').addEventListener('click', saveName);
  $('nameCancel').addEventListener('click', closeName);
  $('name').addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); saveName(); }
    else if (e.key === 'Escape') closeName();
  });
  document.addEventListener('keydown', e => {
    if (!pen || mode !== 'trace' || e.target.matches('textarea, select, input[type=text]')) return;
    const act = { Enter: finishPen, NumpadEnter: finishPen, Escape: cancelPen, Backspace: backPen, Delete: backPen }[e.code]
      ?? ((e.ctrlKey || e.metaKey) && e.code === 'KeyZ' ? backPen : null);
    if (!act) return;
    e.preventDefault();               // also keeps Enter from clicking the focused button
    e.stopImmediatePropagation();
    act();
  }, true);
  canvas.addEventListener('pointerleave', () => { if (pen?.hover) { pen.hover = null; draw(); } });
  $('delPoint').addEventListener('click', () => {
    remember();
    current().points.splice(selPoint, 1);
    selPoint = null;
    changed();
  });
  $('delLine').addEventListener('click', () => {
    remember();
    const list = lines();
    list.splice(selected ?? list.length - 1, 1);
    setLines(list);
    selected = selPoint = null;
    changed();
  });
  $('depth').addEventListener('input', () => {
    const line = current();
    if (!line) return;
    if (depthArmed) { remember(); depthArmed = false; }
    line.depth = +$('depth').value;
    changed();
  });
  $('depth').addEventListener('change', () => { depthArmed = true; });
  $('note').addEventListener('input', () => {
    if (!loaded) return;
    if (noteArmed) { remember(); noteArmed = false; }
    if ($('note').value) doc.notes[zone.id] = $('note').value;
    else delete doc.notes[zone.id];
    changed();
  });
  $('note').addEventListener('blur', () => { noteArmed = true; });
  $('next').addEventListener('click', () => {
    finishPen();
    const list = zones(), at = list.findIndex(z => z.id === zone.id);
    const rest = [...list.slice(at + 1), ...list.slice(0, at)];
    setZone((rest.find(z => !zoneDone(z)) ?? rest[0] ?? zone).id);
  });
  $('ready').addEventListener('click', toggleReady);
  $('ours').addEventListener('change', draw);
  $('lineWidth').value = localStorage.getItem('outline-line-width') || 3;
  $('lineWidth').addEventListener('input', () => {
    localStorage.setItem('outline-line-width', $('lineWidth').value);
    draw();
  });
  $('zoomIn').addEventListener('click', () => zoomButton(1.3));
  $('zoomOut').addEventListener('click', () => zoomButton(1 / 1.3));
  $('zoomFit').addEventListener('click', () => mode === '3d' ? window.View3D?.fit() : fit());
  for (const b of $('modes').children) b.addEventListener('click', () => setMode(b.dataset.mode));
  $('oursShape').addEventListener('change', show3d);
  window.addEventListener('view3d-ready', () => { if (mode === '3d') show3d(); });
  new ResizeObserver(() => {
    if (mode === 'levels') shapes.draw();
    else if (mode === '3d') window.View3D?.render();
  }).observe($('stage'));
  $('object').addEventListener('change', async () => {
    finishPen();
    await save();
    openObject($('object').value).catch(() => {
      status('unsaved', 'loadFailed');
      if (mode === 'sketch') { toast(t('loadFailed')); sketch.sync(); }
    });
  });
  document.addEventListener('keydown', e => {
    // Delete and Ctrl+Z typed into a field edit the text, never the drawing.
    if (!loaded || e.target.matches('textarea, select, input[type=number], input[type=text]')) return;
    const key = e.code;
    if ((e.ctrlKey || e.metaKey) && key === 'KeyZ') { e.preventDefault(); $(e.shiftKey ? 'redo' : 'undo').click(); }
    else if ((e.ctrlKey || e.metaKey) && key === 'KeyY') { e.preventDefault(); $('redo').click(); }
    else if (key === 'Delete' && mode === 'trace') $(!$('delPoint').disabled ? 'delPoint' : 'delLine').click();
  });
  new ResizeObserver(() => { if (view) { if (fitted) fit(); else draw(); } }).observe($('stage'));
  window.addEventListener('beforeunload', e => { if (loaded) finishPen(); if (loaded && dirty()) { save(); if (changes !== derived) { e.preventDefault(); e.returnValue = ''; } } });
  window.addEventListener('online', save);
}

/* Where the page was left: object, mode, view and zoom, back after F5 or reopening. */
const PAGE = 2;
function lastPlace() {
  try { return JSON.parse(localStorage.getItem('outline-place')) ?? {}; } catch { return {}; }
}
function keepPlace() {
  if (!loaded) return;
  try {
    localStorage.setItem('outline-place', JSON.stringify({ page: PAGE, object: obj.id, mode, view: view.id, cam: fitted ? null : cam }));
  } catch { /* full or forbidden */ }
}
function returnTo(place) {
  if (obj.views.some(v => v.id === place.view)) setView(place.view);
  if (['s', 'x', 'y'].every(k => Number.isFinite(place.cam?.[k]))) {
    cam = place.cam;
    fitted = false;
    draw();
  }
}
/* The brush screen comes first. A screen left before it was there (another PAGE) is not returned to. */
function firstMode(place) {
  const kept = place.page === PAGE && [...$('modes').children].some(b => b.dataset.mode === place.mode && !b.disabled && !b.hidden);
  setMode(kept ? place.mode : 'sketch');
}

async function start() {
  const own = await getJson('/data/strings.json', true);
  const russian = (own.lang ?? navigator.language).toLowerCase().startsWith('ru');
  T = { ...await getJson('strings.en.json'), ...russian ? await getJson('strings.ru.json') : {}, ...own };
  document.documentElement.lang = T.lang || 'en';
  document.title = t('title');
  for (const b of $('modes').children) b.disabled = true;      // openObject enables them
  for (const el of document.querySelectorAll('[data-t]')) el.textContent = t(el.dataset.t);
  for (const el of document.querySelectorAll('[data-t-label]')) el.setAttribute('aria-label', t(el.dataset.tLabel));
  $('views').setAttribute('aria-label', t('views'));
  canvas.setAttribute('aria-label', t('canvas'));
  status('wait', 'loading');
  folder = (await getJson('/api/ping')).data;
  objects = (await getJson('/data/objects.json')).objects;
  if (!objects.length) return status('unsaved', 'noObjects');
  $('object').replaceChildren(...objects.map(o => new Option(o.name, o.id)));
  $('shape').setAttribute('aria-label', t('shapeCanvas'));
  $('three').setAttribute('aria-label', t('threeCanvas'));
  $('modes').setAttribute('aria-label', t('modes'));
  shapes = window.ShapeScreen({ t, image, remember, changed, refresh, content, obj: () => obj, doc: whole,
    loaded: () => loaded, push: before => { undo.push(before); redo = []; },
    live: () => { shapes.panel(); shapes.draw(); } });
  sketch = window.Sketch.start({ t, folder, image, setMode, setView, objects: () => objects, obj: () => obj, view: () => view,
    zones, oldLines, toggleReady, ready: () => !!doc?.ready,
    note: id => loaded ? doc.notes[id] ?? '' : '',
    setNote(id, text) {
      if (!loaded) return;
      if (text) doc.notes[id] = text;
      else delete doc.notes[id];
      changed();
    },
    // The heights are built from the lines, so they are saved again with every change.
    unready: () => { if (loaded && doc.ready) changed(); else if (loaded && obj.form) { const clean = !dirty(); touch(); if (clean) derived = changes; } },
    side: flat => sideOf(flat.flatMap((x, i) => i % 2 ? [] : [{ x: x / 100 }])),
    modes: () => [...$('modes').children].filter(b => !b.disabled && !b.hidden).map(b => ({ id: b.dataset.mode, name: b.textContent })),
    pickObject: id => { $('object').value = id; $('object').dispatchEvent(new Event('change')); } });
  wire();
  const place = lastPlace(), first = objects.find(o => o.id === place.object);
  $('object').value = (first ?? objects[0]).id;
  await openObject($('object').value);
  if (first) returnTo(place);
  firstMode(first ? place : {});
  window.addEventListener('pagehide', keepPlace);
}

start().catch(() => status('unsaved', 'loadFailed'));
})();
