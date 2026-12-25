'use strict';
/* The sketch screen: joins store, engine, input, keys and panels, and talks to the tracing page (app.js) through `app`. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};
const B = Sketch.Brushes, K = Sketch.Keys;
const ERASERS = ['erase', 'whole'];
const VIEWS = ['front', 'left', 'back', 'right'];
const HELD = { holdPan: 'pan', holdZoom: 'zoom', holdRotate: 'rotate', holdPicker: 'picker' };
const DEFAULTS = {
  tool: 'pencil', lastBrush: 'pencil', eraser: 'erase', color: '#e5312b', second: '#ffffff', stabiliser: 2, curve: 'normal', barrel: 'pan', bare: false, picture: 100,
  brushes: { pencil: { width: 4, opacity: 1 }, ink: { width: 4, opacity: 1 }, marker: { width: 26, opacity: 1 }, shade: { width: 50, opacity: 1 },
    erase: { width: 26, opacity: 1 }, whole: { width: 8, opacity: 1 } },
};

/* app: { t, objects(), obj(), view(), image(view), modes(), setMode(id), setView(id), pickObject(id) } */
Sketch.start = app => {
  const root = document.getElementById('sketch'), settings = load();
  const stores = new Map(), cams = savedCams(), holds = new Map();
  let store = null, engine = null, input = null, ui = null, active = false, key = '', ring = null, tap = null, used = false;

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
    const s = { ...DEFAULTS, ...old, brushes: {} };
    for (const id of Object.keys(DEFAULTS.brushes)) s.brushes[id] = { ...DEFAULTS.brushes[id], ...old.brushes?.[id] };
    if (!s.brushes[s.tool]) s.tool = s.lastBrush;
    return s;
  }
  function remember() {
    try { localStorage.setItem('outline-sketch', JSON.stringify(settings)); } catch { /* full or forbidden */ }
    ui.update();
    drawRing();
  }

  /* ---------- what buttons and keys do ---------- */

  const c = {
    t: app.t, app, settings,
    focus: () => ui.live.focus({ preventScroll: true }),
    viewNumber: v => VIEWS.indexOf(v.id) + 1,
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
      settings.tool = id;
      remember();
    },
    act,
  };

  function act(id) {
    const s = settings, brush = s.brushes[s.tool], mid = [engine.w / 2, engine.h / 2];
    const next = (list, now) => list[(list.indexOf(now) + 1) % list.length];
    const size = d => {
      // 0.2 .4 .6 .8 1 2 ... 10 15 ... 50 60 ..., the same steps up and down.
      const w = brush.width, under = n => d > 0 ? w < n : w <= n;
      const step = under(1) ? .2 : under(10) ? 1 : under(50) ? 5 : 10;
      let to = step > 1 ? Math.round((w + d * step) / step) * step : w + d * step;
      if (d > 0 && w < 1) to = Math.min(to, 1);
      if (d < 0 && w > 1) to = Math.max(to, 1);
      c.setBrush({ width: B.clamp(Math.round(to * 10) / 10, .2, 200) });
    };
    const actions = {
      brush: () => c.setTool(B.BRUSHES.includes(s.tool) ? next(B.BRUSHES, s.tool) : s.lastBrush),
      eraser: () => c.setTool(ERASERS.includes(s.tool) ? next(ERASERS, s.tool) : s.eraser),
      picker: () => c.setTool('picker'),
      smaller: () => brush && size(-1),
      bigger: () => brush && size(1),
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
    if (input.busy()) return;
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
    if (e.code === 'Escape') { c.focus(); return; }
    // With a button or a slider reached by keyboard the ordinary keys belong to it.
    if (control() && (a?.id === 'panels' || ['Space', 'Enter'].includes(e.code) || e.code.startsWith('Arrow'))) return;
    if (!a) return;
    e.preventDefault();
    if (a.hold) {
      if (!holds.has(e.code)) { holds.set(e.code, HELD[a.id]); used = true; drawRing(); }
      return;
    }
    if (e.repeat && !a.repeat) return;
    if (['brush', 'eraser', 'picker'].includes(a.id)) {
      tap = { code: e.code, tool: settings.tool, time: performance.now() };
      used = false;
    }
    act(a.id);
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

  const kindNow = () => [...holds.values()].at(-1) ?? settings.tool;
  function drawRing() {
    if (!ui || !engine.view) return;
    const kind = ring?.kind && ring.kind !== 'stroke' ? ring.kind : kindNow(), brush = settings.brushes[kind];
    const d = brush ? brush.width * engine.unit * engine.cam.s : 0, show = !!ring && d >= 6;
    ui.ring.hidden = !show;
    if (show) {
      ui.ring.style.width = ui.ring.style.height = d + 'px';
      ui.ring.style.transform = `translate(${ring.x - d / 2}px, ${ring.y - d / 2}px)`;
    }
    ui.live.style.cursor = { pan: ring?.kind ? 'grabbing' : 'grab', rotate: ring?.kind ? 'grabbing' : 'grab', zoom: 'zoom-in' }[kind] ?? 'crosshair';
  }

  /* ---------- object and view ---------- */

  function openStore(object) {
    const s = new Sketch.Store({ object, transport: Sketch.server(object, app.folder), on: {
      edit(view, added, removed) {
        if (s === store && view === app.view().id) {
          if (added.length === 1 && !removed.length && s.strokes(view).at(-1) === added[0]) engine.added(added[0]);
          else engine.changed(added, removed);
        } else engine?.wholes.delete(object + '/' + view);
        if (s === store) ui.steps(s);
      },
      steps() { if (s === store) ui.steps(s); },
      reset() { if (s === store) engine.layers = s.doc.layers; engine?.reset(); },
      status(kind) { if (s === store) ui.saved(kind); },
    } });
    s.hold = () => s === store && input.busy();
    stores.set(object, s);
    return s.ready = (async () => {
      try { s.local = await Sketch.database(app.folder, object, Sketch.newId()); } catch { /* private window: said by the status */ }
      await s.open();
    })();
  }

  /* Is there a drawing of this object? For "ready" on the tracing page, also before this screen was ever shown. */
  async function has(object) {
    if (!stores.has(object)) openStore(object);
    const s = stores.get(object);
    await s.ready;
    return Object.values(s.doc.views).some(list => list.some(st => st.tool !== 'erase'));
  }

  function saveCam() { if (key) cams.set(key, { ...engine.cam }); }

  /* Shows the object and view chosen on the tracing page. */
  function sync() {
    if (!active) return;
    input.stop();
    saveCam();
    const obj = app.obj(), view = app.view(), img = app.image(view);
    if (!stores.has(obj.id)) openStore(obj.id);
    store = stores.get(obj.id);
    key = obj.id + '/' + view.id;
    engine.show(key, view, img, () => stores.get(obj.id).strokes(view.id), store.doc.layers);
    ui.place();                        // first the bars get their final size, then the kept view is exact
    ui.size0();
    const cam = cams.get(key);
    if (cam) engine.move(cam);
    else { engine.cam.rot = 0; engine.cam.flip = 1; engine.fit(); }
    engine.moved = 0;
    if (!img.complete) img.addEventListener('load', () => { engine.need.picture = true; engine.ask(); }, { once: true });
    ui.steps(store);
    ui.saved(store.kind);
    drawRing();
  }

  function setup() {
    ui = Sketch.build(root, c);
    engine = new Sketch.Engine({ picture: ui.picture, ink: ui.ink, live: ui.live });
    engine.onmove = () => { ui.camera(engine.cam); drawRing(); };
    input = Sketch.attach(ui.live, {
      engine, settings, focus: c.focus, open: () => active && !ui.help.open && key === app.obj().id + '/' + app.view().id,       // not while another object loads
      store: () => store, view: () => app.view().id, tool: () => settings.tool, held: () => [...holds.values()].at(-1) ?? null,
      brush: tool => ({ ...settings.brushes[tool], color: tool === 'erase' ? '#000000' : settings.color }),
      pick(color, done) {
        settings.color = color;
        used = true;
        ui.update();
        if (done) { if (settings.tool === 'picker' && !tap) settings.tool = settings.lastBrush; remember(); }
      },
      used: () => { used = true; },
      cursor(x, y, kind) { ring = x === null ? null : { x, y, kind }; drawRing(); },
    });
    const size = () => { if (active) engine.resize(ui.area.clientWidth, ui.area.clientHeight, devicePixelRatio); };
    new ResizeObserver(size).observe(ui.area);
    ui.size0 = size;
    ui.update();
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

  /* The covered tracing page must not take the focus. */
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
    sync,
    has,
    debug: () => ({ engine, store, input, settings }),
  };
};
})();
