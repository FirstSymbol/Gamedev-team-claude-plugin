'use strict';
/* The brush screen: joins store, engine, outline, input, keys and panels, and talks to the page (app.js) through `app`. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};
const B = Sketch.Brushes, K = Sketch.Keys;
const ERASERS = ['erase', 'whole'];
const DRAW = ['line', 'points'];                   // tools that draw the chosen line and edit its points
const OUTLINE = [...DRAW, 'pull', 'rub', ...ERASERS];       // tools of the outline; the brushes only leave notes
const VIEWS = ['front', 'left', 'back', 'right'];
const HELD = { holdPan: 'pan', holdZoom: 'zoom', holdRotate: 'rotate', holdPicker: 'picker' };
const DEFAULTS = {
  tool: 'line', lastBrush: 'pencil', eraser: 'erase', color: '#e5312b', second: '#ffffff', stabiliser: 2, curve: 'normal', barrel: 'pan', bare: false, picture: 100,
  smooth: 4, when: 'after', lineWidth: 3, lines: {},      // outline: slider, "after"/"live", thickness, object -> chosen line
  brushes: { pencil: { width: 4, opacity: 1 }, ink: { width: 4, opacity: 1 }, marker: { width: 26, opacity: 1 }, shade: { width: 50, opacity: 1 },
    erase: { width: 26, opacity: 1 }, whole: { width: 8, opacity: 1 }, rub: { width: 60, opacity: 1 }, pull: { width: 160, opacity: 1 } },
};
const KINDS = { area: 'area', width: 'measure', section: 'measure' };       // tool of a zone in objects.json -> type of the line
const SCISSORS = `url("data:image/svg+xml,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="26" height="26" fill="none" stroke-linecap="round"><g id="a" stroke="#000" stroke-width="5"><path d="M13 13L22 3M13 13L4 3"/><circle cx="8" cy="19" r="3.500"/><circle cx="18" cy="19" r="3.500"/><path d="M13 13L10 16M13 13L16 16"/></g><use href="#a"/><g stroke="#fff" stroke-width="2"><path d="M13 13L22 3M13 13L4 3"/><circle cx="8" cy="19" r="3.500"/><circle cx="18" cy="19" r="3.500"/><path d="M13 13L10 16M13 13L16 16"/></g></svg>')}") 13 13, crosshair`;

/* Any CSS colour as #rrggbb. */
const hex = (() => {
  const known = new Map();
  let ctx = null;
  return v => {
    if (!known.has(v)) {
      ctx ??= document.createElement('canvas').getContext('2d');
      ctx.fillStyle = '#ffffff';
      ctx.fillStyle = v;
      known.set(v, ctx.fillStyle[0] === '#' ? ctx.fillStyle : '#ffffff');
    }
    return known.get(v);
  };
})();
const cleanName = v => [...String(v).replace(/[<>\p{C}\s]+/gu, ' ').trim()].slice(0, 60).join('').trim();

/* app: { t, objects(), obj(), view(), image(view), modes(), setMode(id), setView(id), pickObject(id), zones(),
   oldLines() -> [{ zone, view, points, straight, size, depth?, draft? }] or null, side(points), ready(), toggleReady(), unready() } */
Sketch.start = app => {
  const root = document.getElementById('sketch'), settings = load();
  const stores = new Map(), cams = savedCams(), holds = new Map();
  let store = null, engine = null, trace = null, input = null, ui = null, active = false, key = '', ring = null, tap = null, used = false;

  /* Zoom, place, turn and mirror of every object/view, kept over a reload. */
  function savedCams() {
    try {
      const all = Object.entries(JSON.parse(localStorage.getItem('outline-sketch-cams')) ?? {});
      return new Map(all.filter(([, q]) => ['s', 'x', 'y', 'rot', 'flip'].every(k => Number.isFinite(q?.[k]))));
    } catch { return new Map(); }
  }
  function keepCams() {
    if (active) saveCam();
    if (!cams.size) return;
    try { localStorage.setItem('outline-sketch-cams', JSON.stringify(Object.fromEntries(cams))); } catch { /* full or forbidden */ }
  }
  function load() {
    let old = {};
    try { old = JSON.parse(localStorage.getItem('outline-sketch')) ?? {}; } catch { /* broken or forbidden */ }
    const s = { ...DEFAULTS, ...old, lines: { ...old.lines }, brushes: {} };
    for (const id of Object.keys(DEFAULTS.brushes)) s.brushes[id] = { ...DEFAULTS.brushes[id], ...old.brushes?.[id] };
    // Settings from before the outline could be drawn here: it starts with the outline.
    if (old.lineWidth === undefined || !s.brushes[s.tool]) s.tool = 'line';
    return s;
  }
  function keepSettings() {
    try { localStorage.setItem('outline-sketch', JSON.stringify(settings)); } catch { /* full or forbidden */ }
  }
  function remember() {
    keepSettings();
    ui.update();
    drawRing();
    engine?.askLines();
  }

  /* ---------- the lines ---------- */

  /* All lines of the object: { id, name, color, kind, count, pair, hint, views, own }. What the owner changed here wins
     over the zone, then the zone's own kind and count, then what its tool means. */
  function lines() {
    if (!store) return [];
    const mine = new Map(store.doc.lines.map(l => [l.id, l])), all = app.obj().views.map(v => v.id);
    const zones = app.zones().map(z => {
      const l = mine.get(z.id) ?? {}, many = z.painted || /^(own|ours|brush)-/.test(z.id) || z.tool === 'section';
      mine.delete(z.id);
      return { id: z.id, name: l.name ?? z.name, color: hex(l.color ?? z.colour), kind: l.kind ?? z.kind ?? KINDS[z.tool] ?? 'line',
        count: l.count ?? z.count ?? (many ? 'many' : 'one'), pair: !!z.pair, hint: z.hint ?? '', views: z.views ?? all, own: false };
    });
    return [...zones, ...[...mine.values()].filter(l => l.id.startsWith('brush-'))
      .map(l => ({ kind: 'line', count: 'many', ...l, color: hex(l.color), pair: false, hint: '', views: all, own: true }))];
  }
  function line() {
    const all = lines(), here = app.view().id;
    return all.find(l => l.id === settings.lines[app.obj().id]) ?? all.find(l => l.views.includes(here)) ?? all[0] ??
      { id: 'line', name: '', color: '#ffffff', kind: 'line', count: 'many', views: [here] };
  }
  const nameOf = id => lines().find(l => l.id === id)?.name ?? id;
  const say = (what, args, warn) => ui.say(app.t('sk_say_' + what, args), warn);
  const strokesOf = id => Object.entries(store.doc.views).map(([view, list]) => [view, list.filter(s => Sketch.isLine(s) && s.line === id)]).filter(q => q[1].length);

  /* What the change means for the drawings: they follow a new colour, and nothing is deleted by a new type. */
  function saveLine(old, draft) {
    const name = cleanName(draft.name);
    if (!name) return false;
    const { color, kind, count } = draft, id = old?.id ?? 'brush-' + Sketch.newId(), next = { id, name, color, kind, count };
    if (!old || ['name', 'color', 'kind', 'count'].some(k => old[k] !== next[k])) {
      const edits = !old || old.color === color ? [] : strokesOf(id).map(([view, list]) =>
        ({ view, remove: list.map(s => s.id), add: list.map(s => ({ ...s, id: Sketch.newId(), color })) }));
      store.change(app.view().id, edits, [[id, store.doc.lines.find(l => l.id === id) ?? null, next]]);
      const most = Math.max(0, ...strokesOf(id).map(q => q[1].filter(s => Sketch.kindOf(s) === kind).length));
      if (count === 'one' && most > (old?.pair ? 2 : 1)) say('allStay', { line: name, n: most });
    }
    // The line just made or changed is the one drawn next.
    if (!old || id !== line().id) c.pickLine(id);
    else trace.rest();
    remember();
    return true;
  }
  function deleteLine(l) {
    trace.rest();
    const edits = strokesOf(l.id).map(([view, list]) => ({ view, remove: list.map(s => s.id) }));
    store.change(app.view().id, edits, [[l.id, store.doc.lines.find(q => q.id === l.id) ?? null, null]]);
    say('lineGone', { line: l.name });
    remember();
  }

  /* ---------- what buttons and keys do ---------- */

  const c = {
    t: app.t, app, settings, lines, line, saveLine, deleteLine,
    get trace() { return trace; },
    get engine() { return engine; },
    focus: () => ui.live.focus({ preventScroll: true }),
    viewNumber: v => VIEWS.indexOf(v.id) + 1,
    drawn: (id, everywhere) => !!store && strokesOf(id).some(([view]) => everywhere || view === app.view().id),
    outline: () => OUTLINE.includes(settings.tool),
    setSetting(name, value) { settings[name] = value; remember(); },
    setColor(value) {
      settings.color = value;
      if (!B.BRUSHES.includes(settings.tool)) c.setTool(settings.lastBrush);
      else remember();
    },
    setBrush(change) { Object.assign(settings.brushes[settings.tool], change); remember(); },
    setTool(id) {
      if (input.busy()) return;
      if (B.BRUSHES.includes(id)) settings.lastBrush = id;
      if (ERASERS.includes(id)) settings.eraser = id;
      if (id !== settings.tool) {
        trace.rest();
        // The brush goes on from the end of a line just made by points; the end of a chosen line would be dragged.
        if (settings.tool === 'points' && id === 'line') trace.select(null);
      }
      settings.tool = id;
      remember();
    },
    /* The cross section whose depth the slider sets: the chosen measure of the chosen line, else its last one in this view. */
    section() {
      const id = line().id;
      if (!store || app.zones().find(z => z.id === id)?.tool !== 'section') return null;
      const list = store.strokes(app.view().id).filter(s => Sketch.kindOf(s) === 'measure' && s.line === id);
      const st = list.find(s => s.id === trace.selected) ?? list.at(-1);
      if (!st) return null;
      const [ax, ay, bx, by] = st.points, mm = Math.round(Math.hypot(bx - ax, by - ay) / 100 / app.view().pxPerMetre * 1000);
      return { st, n: list.indexOf(st) + 1, depth: st.depth ?? Math.min(500, Math.max(20, mm)) };
    },
    setDepth(depth) {
      const q = !input.busy() && c.section();
      if (!q || q.st.depth === depth) return;
      const { draft, ...rest } = q.st, next = { ...rest, ...draft && { ours: draft }, id: Sketch.newId(), depth };
      store.change(app.view().id, [{ view: app.view().id, remove: [q.st.id], add: [next] }]);
      trace.select(next.id);
    },

    /* The line to draw now. The slider and "close" no longer mean a stroke of another line. */
    pickLine(id) {
      if (input.busy()) return;
      trace.rest();
      settings.lines[app.obj().id] = id;
      trace.selected = null;
      if (trace.find(trace.last)?.line !== id) trace.last = null;
      c.setTool(DRAW.includes(settings.tool) ? settings.tool : 'line');
    },
    level(value, done) {
      settings.smooth = value;
      trace.smooth(value, done);
      if (done) remember(); else keepSettings();
    },
    act,
  };

  function act(id, e) {
    const s = settings, brush = s.brushes[s.tool], mid = [engine.w / 2, engine.h / 2];
    const next = (list, now) => list[(list.indexOf(now) + 1) % list.length];
    const size = d => {
      if (DRAW.includes(s.tool)) return c.setSetting('lineWidth', B.clamp(s.lineWidth + d, 1, 10));
      if (!brush) return;
      // 0.2 .4 .6 .8 1 2 ... 10 15 ... 50 60 ..., the same steps up and down.
      const w = brush.width, below = n => d > 0 ? w < n : w <= n;
      const step = below(1) ? .2 : below(10) ? 1 : below(50) ? 5 : 10;
      let to = step > 1 ? Math.round((w + d * step) / step) * step : w + d * step;
      if (d > 0 && w < 1) to = Math.min(to, 1);
      if (d < 0 && w > 1) to = Math.max(to, 1);
      c.setBrush({ width: B.clamp(Math.round(to * 10) / 10, .2, 200) });
    };
    const actions = {
      line: () => c.setTool('line'),
      pickLine: () => { const l = lines()[K.code(e).slice(-1) - 1]; if (l) c.pickLine(l.id); },
      points: () => c.setTool('points'),
      pull: () => c.setTool('pull'),
      rub: () => c.setTool('rub'),
      close: () => { if (input.busy()) return; if (!DRAW.includes(s.tool)) c.setTool('line'); trace.toggle(); },
      remove: () => { if (!input.busy()) trace.remove(); },
      brush: () => c.setTool(B.BRUSHES.includes(s.tool) ? next(B.BRUSHES, s.tool) : s.lastBrush),
      eraser: () => c.setTool(ERASERS.includes(s.tool) ? next(ERASERS, s.tool) : s.eraser),
      picker: () => c.setTool('picker'),
      smaller: () => size(-1),
      bigger: () => size(1),
      fainter: () => brush && c.setBrush({ opacity: B.clamp(Math.round(brush.opacity * 10 - 1) / 10, .1, 1) }),
      stronger: () => brush && c.setBrush({ opacity: B.clamp(Math.round(brush.opacity * 10 + 1) / 10, .1, 1) }),
      swap: () => { [s.color, s.second] = [s.second, s.color]; remember(); },
      defaults: () => { s.color = '#111111'; s.second = '#ffffff'; remember(); },
      undo: () => back(false),
      redo: () => back(true),
      save: () => { store.keep(); store.save(); },
      upright: () => engine.turn(...mid, -engine.cam.rot),
      zoomIn: () => engine.zoom(...mid, 1.25),
      zoomOut: () => engine.zoom(...mid, .8),
      fit: () => engine.fit(),
      full: () => engine.zoom(...mid, 1 / engine.cam.s),
      flip: () => engine.flip(),
      panels: () => c.setSetting('bare', !s.bare),
      buttons: () => { if (s.bare) act('panels'); ui.tools[s.tool].focus(); },
      help: () => { if (ui.help.open) ui.help.close(); else ui.help.showModal(); },
    };
    if (id.startsWith('view')) {
      const v = app.obj().views.find(q => q.id === VIEWS[id.at(-1) - 1]);
      if (v && !input.busy()) app.setView(v.id);
    } else actions[id]?.();
  }

  /* Undo works over views: the view of the step is shown first. */
  function back(redo) {
    if (input.busy() || (!redo && trace.drop())) return;
    const view = store.next(redo);
    if (!view) return;
    if (view !== app.view().id && app.obj().views.some(v => v.id === view)) app.setView(view);
    if (redo) store.redo(); else store.undo();
  }

  /* ---------- keys ---------- */

  const control = () => document.activeElement?.closest('#sketch button, #sketch input, #sketch select');
  function down(e) {
    if (!active) return;
    e.stopImmediatePropagation();                       // the tracing page behind must not undo or delete
    const a = K.find(e);
    if (ui.help.open) {
      if (a?.id === 'help') { e.preventDefault(); ui.help.close(); }
      return;
    }
    if (e.code === 'Escape') {
      if (!ui.editor.hidden) ui.closeEditor(); else trace.escape();
      return c.focus();
    }
    // In a text field every key belongs to the text; Enter sends the form.
    if (e.target.closest?.('#sketch input[type=text], #sketch textarea')) return;
    // With a button or a slider reached by keyboard the ordinary keys belong to it.
    if (control() && (a?.id === 'panels' || ['Space', 'Enter'].includes(e.code) || e.code.startsWith('Arrow'))) return;
    if (trace.pen && ['Enter', 'NumpadEnter'].includes(e.code)) { e.preventDefault(); if (!input.busy()) trace.endPen(); return; }
    if (!a) return;
    e.preventDefault();
    if (a.hold) {
      if (!holds.has(e.code)) { holds.set(e.code, HELD[a.id]); used = true; drawRing(); }
      return;
    }
    if (e.repeat && !a.repeat) return;
    if (['line', 'points', 'pull', 'rub', 'brush', 'eraser', 'picker'].includes(a.id)) {
      tap = { code: e.code, tool: settings.tool, time: performance.now() };
      used = false;
    }
    act(a.id, e);
  }
  /* A tool key held while drawing was only borrowed: the former tool comes back. */
  function up(e) {
    if (!active) return;
    e.stopImmediatePropagation();
    if (holds.delete(e.code)) { e.preventDefault(); drawRing(); }
    if (tap?.code === e.code) {
      const { tool, time } = tap;
      tap = null;
      if (used && performance.now() - time > 250) { input.stop(); c.setTool(tool); }
    }
  }
  function release() { holds.clear(); tap = null; input?.stop(); drawRing(); }

  /* ---------- cursor ---------- */

  /* Alt held while drawing an outline keeps it open; it is no colour picker there. */
  const held = () => { const h = [...holds.values()].at(-1) ?? null; return h === 'picker' && c.outline() ? null : h; };
  function drawRing() {
    if (!ui || !engine.view) return;
    const kind = ['pan', 'zoom', 'rotate', 'picker'].includes(ring?.kind) ? ring.kind : held() ?? settings.tool, brush = settings.brushes[kind];
    const d = brush ? brush.width * engine.unit * engine.cam.s : 0, show = !!ring && d >= 6, tag = !!ring && !ring.kind && DRAW.includes(kind) && !trace.opening && !trace.hot;
    ui.ring.hidden = !show;
    if (show) {
      ui.ring.style.width = ui.ring.style.height = d + 'px';
      ui.ring.style.transform = `translate(${ring.x - d / 2}px, ${ring.y - d / 2}px)`;
    }
    ui.tag.hidden = !tag;
    if (tag) ui.tag.style.transform = `translate(${ring.x + 16}px, ${ring.y + 18}px)`;
    ui.live.style.cursor = DRAW.includes(kind) && trace.opening ? SCISSORS : DRAW.includes(kind) && trace.hot ? 'move'
      : { pan: ring?.kind ? 'grabbing' : 'grab', rotate: ring?.kind ? 'grabbing' : 'grab', zoom: 'zoom-in' }[kind] ?? 'crosshair';
  }

  /* ---------- object and view ---------- */

  const free = list => list.filter(st => !Sketch.isLine(st));
  function openStore(object) {
    const s = new Sketch.Store({ object, transport: Sketch.server(object, app.folder), on: {
      edit(view, added, removed) {
        const more = free(added), less = free(removed);
        if (s === store && view === app.view().id) {
          if (more.length === 1 && !less.length && free(s.strokes(view)).at(-1) === more[0]) engine.added(more[0]);
          else if (more.length || less.length) engine.changed(more, less);
          trace.follow(added, removed);
          engine.askLines();
        } else if (more.length || less.length) engine?.wholes.delete(object + '/' + view);
        if (s !== store) return;
        if (s.quiet) return ui?.update();
        app.unready();
        ui.hush();                       // a notice belongs to the last step only; its own comes after this
        ui.steps(s);
        ui.update();
      },
      steps() { if (s === store) ui.steps(s); },
      reset() {
        if (s === store) engine.layers = s.doc.layers;
        engine?.reset();
        if (s === store) { engine.askLines(); ui.update(); }
      },
      status(kind) { if (s === store) ui.saved(kind); },
    } });
    s.hold = () => s === store && input.busy();
    stores.set(object, s);
    return s.ready = (async () => {
      try { s.local = await Sketch.database(app.folder, object, Sketch.newId()); } catch { /* private window: said by the status */ }
      await s.open();
      takeOld(s);
    })();
  }

  /* The lines of the former screen "by points" (old.js), of the object on the screen only: the page holds no other. */
  function takeOld(s) {
    const list = s.object === app.obj().id && s.opened && s.loaded && app.oldLines();
    if (!list) return;
    const now = store;
    store = s;                          // lines() speaks of the open store
    const kinds = new Map(lines().map(l => [l.id, l]));
    store = now;
    Sketch.takeOld(s, list.flatMap(({ straight, size, ...q }) => {
      const l = kinds.get(q.zone);
      return l ? [{ ...q, color: l.color, width: Math.round(settings.lineWidth * size * 1000) / 1000,
        kind: straight ? 'measure' : l.kind === 'area' ? 'area' : 'line' }] : [];
    }));
  }

  /* Is there a drawing of this object? For "ready" on the tracing page, also before this screen was ever shown. */
  async function has(object) {
    if (!stores.has(object)) openStore(object);
    const s = stores.get(object);
    await s.ready;
    return Object.values(s.doc.views).some(list => list.some(st => st.tool !== 'erase'));
  }

  function saveCam() { if (key) cams.set(key, { ...engine.cam }); }

  /* Shows the object and view chosen on the page. */
  function sync() {
    if (!active) return;
    input.stop();
    saveCam();
    const obj = app.obj(), view = app.view(), img = app.image(view);
    if (!stores.has(obj.id)) openStore(obj.id);
    store = stores.get(obj.id);
    key = obj.id + '/' + view.id;
    takeOld(store);
    trace.clear();
    ui.closeEditor();
    engine.show(key, view, img, () => free(stores.get(obj.id).strokes(view.id)), store.doc.layers);
    ui.place();                        // first the bars get their final size, then the kept view is exact
    ui.size0();
    const cam = cams.get(key);
    if (cam) engine.move(cam);
    else { engine.cam.rot = 0; engine.cam.flip = 1; engine.fit(); }
    engine.moved = 0;
    if (!img.complete) img.addEventListener('load', () => { engine.need.picture = true; engine.ask(); }, { once: true });
    ui.steps(store);
    ui.saved(store.kind);
    ui.update();
    drawRing();
  }

  /* The length of a measure: mm, or per cent of the picture's width when nobody knows its scale. */
  function text([ax, ay, bx, by]) {
    const v = app.view(), d = Math.hypot(bx - ax, by - ay) / 100, scaled = v.pxPerMetre && v.scale !== 'none';
    const n = scaled ? d / v.pxPerMetre * 1000 : d / v.width * 100;
    return app.t(scaled ? 'sk_mm' : 'sk_percent', { n: String(n < 100 ? Math.round(n * 10) / 10 : Math.round(n)).replace('.', app.t('sk_decimal')) });
  }

  function setup() {
    ui = Sketch.build(root, c);
    engine = new Sketch.Engine({ picture: ui.picture, ink: ui.ink, lines: ui.lines, live: ui.live });
    trace = new Sketch.Trace({ engine, settings, store: () => store, view: () => app.view().id, line, name: nameOf, side: app.side, text, say,
      aim: () => drawRing(),
      choose(id) { if (lines().some(l => l.id === id)) { settings.lines[app.obj().id] = id; keepSettings(); } },
      update() { ui.update(); drawRing(); } });
    engine.onlines = (ctx, px) => trace.paint(ctx, px);
    engine.onmove = () => { ui.camera(engine.cam); ui.placeNear(); drawRing(); };
    input = Sketch.attach(ui.live, {
      engine, trace, settings, focus: c.focus, open: () => active && !ui.help.open && key === app.obj().id + '/' + app.view().id,       // not while another object loads
      store: () => store, view: () => app.view().id, tool: () => settings.tool, held,
      brush: tool => ({ ...settings.brushes[tool], color: tool === 'erase' ? '#000000' : settings.color }),
      pick(color, done) {
        settings.color = color;
        used = true;
        ui.update();
        if (done) { if (settings.tool === 'picker' && !tap) settings.tool = settings.lastBrush; remember(); }
      },
      used: () => { used = true; },
      size: d => act(d > 0 ? 'bigger' : 'smaller'),
      cursor(x, y, kind) { ring = x === null ? null : { x, y, kind }; drawRing(); },
    });
    const size = () => { if (active) engine.resize(ui.area.clientWidth, ui.area.clientHeight, devicePixelRatio); };
    new ResizeObserver(size).observe(ui.area);
    ui.size0 = size;
    window.addEventListener('blur', release);
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) return;
      release();
      for (const s of stores.values()) if (s.opened) { s.keep(); s.save(); }
    });
    window.addEventListener('beforeunload', e => {
      input.stop();
      for (const s of stores.values()) {
        if (s.kept || !s.delta().count) continue;
        s.keep(); s.save();
        e.preventDefault();
        e.returnValue = '';
      }
    });
    window.addEventListener('online', () => { for (const s of stores.values()) s.save(); });
  }

  window.addEventListener('pagehide', keepCams);

  /* The covered page must not take the focus. */
  const cover = on => { for (const e of document.querySelectorAll('body > header, body > nav, body > main')) e.inert = on; };
  window.addEventListener('keydown', down, true);
  window.addEventListener('keyup', up, true);
  return Sketch.screen = {
    show() {
      active = true;
      root.hidden = false;
      cover(true);
      if (!ui) setup();
      ui.size0();
      sync();
      c.focus();
    },
    hide() {
      if (!active) return;
      release();
      saveCam();
      active = false;
      root.hidden = true;
      cover(false);
      if (store.opened) store.save();
    },
    /* Something of the page's own document changed: "ready", or another window saved. */
    refresh() { if (active && ui && store) { takeOld(store); ui.update(); engine.askLines(); } },
    /* The lines of an object as the heights and the 3D view read them; null while it is not open here. */
    zones: object => stores.get(object)?.loaded ? Sketch.asOld(stores.get(object)) : null,
    sync,
    has,
    debug: () => ({ engine, store, input, settings, trace, lines: lines() }),
  };
};
})();
