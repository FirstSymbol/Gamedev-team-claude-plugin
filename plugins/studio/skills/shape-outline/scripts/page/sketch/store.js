'use strict';
/* The sketch of one object: strokes per view, undo, saving. No stroke is lost: every change goes to the browser's own
   database at once and to the server a little later; what the server does not have yet ("delta") is laid over whatever
   version the server holds, so two windows, a crash or a dead server only ever add up. Strokes never change. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};
const STEPS = 1000;
const LAYER = { id: 'l1', name: '', show: true, lock: false, opacity: 1 };

const texts = new WeakMap();
const text = st => {
  let s = texts.get(st);
  if (!s) texts.set(st, s = JSON.stringify(st));
  return s;
};

/* transport: get() and put(parts) -> { status, body }, both may throw when there is no connection.
   local: read() -> records, write(record), drop(records) or null. on: edit(view, added, removed), reset(), status(kind). */
class Store {
  constructor({ object, transport, local = null, on = {}, delays = {} }) {
    Object.assign(this, { object, transport, local, on });
    this.delays = { local: 120, server: 600, retry: 5000, ...delays };
    this.doc = { version: 1, rev: 0, object, unit: 'mm', layers: [LAYER], parts: [], views: {} };
    this.synced = new Map();          // stroke id -> view: what the server is known to hold
    this.gone = new Set();            // removed ids: an older copy in the browser may still add them
    this.loaded = false;
    this.undone = []; this.done = [];
    this.saving = null; this.again = false;
    this.used = [];                   // recovered records, dropped after the next good save
    this.kept = true;                 // is everything new in the browser's database?
    this.kind = 'wait';
  }

  strokes(view) { return this.doc.views[view] ?? (this.doc.views[view] = []); }
  status(kind) { this.kind = kind; this.on.status?.(kind); }

  /* ---------- editing ---------- */

  add(view, stroke) {
    const list = this.strokes(view);
    const step = { view, add: [[list.length, stroke]], remove: [] };
    list.push(stroke);
    this.push(step);
    this.changed(view, [stroke], []);
  }

  /* One sweep of the stroke eraser: start, take any number of times, end = one undo step. */
  sweep(view) { return { view, add: [], remove: [] }; }
  take(step, ids) {
    const list = this.strokes(step.view), out = [];
    for (const id of ids) {
      const i = list.findIndex(s => s.id === id);
      if (i < 0) continue;
      step.remove.push([i, list[i]]);
      this.gone.add(id);
      out.push(...list.splice(i, 1));
    }
    if (out.length) this.changed(step.view, [], out);
    return out;
  }
  end(step) { if (step.remove.length) this.push(step); }

  push(step) {
    this.done.push(step);
    if (this.done.length > STEPS) this.done.shift();
    this.undone = [];
    this.on.steps?.();
  }

  undo() {
    const step = this.done.pop();
    if (!step) return null;
    this.undone.push(step);
    this.swap(step.view, step.add, step.remove);
    return step.view;
  }
  redo() {
    const step = this.undone.pop();
    if (!step) return null;
    this.done.push(step);
    this.swap(step.view, step.remove, step.add, true);
    return step.view;
  }
  /* The view the next undo or redo happens in, to show it first. */
  next(redo) { return (redo ? this.undone : this.done).at(-1)?.view ?? null; }

  swap(view, out, back, forward) {
    const list = this.strokes(view), removed = [], added = [];
    for (const [, st] of out) {
      const i = list.findIndex(s => s.id === st.id);
      if (i >= 0) removed.push(...list.splice(i, 1));
      this.gone.add(st.id);
    }
    // Removed one after another: put back in the opposite order, so every index is right again.
    for (const [i, st] of forward ? back : [...back].reverse()) {
      if (list.some(s => s.id === st.id)) continue;
      list.splice(Math.min(i, list.length), 0, st);
      added.push(st);
    }
    this.changed(view, added, removed);
  }

  changed(view, added, removed) {
    this.on.edit?.(view, added, removed);
    this.kept = false;
    clearTimeout(this.localTimer);
    this.localTimer = setTimeout(() => this.keep(), this.delays.local);
    this.schedule(this.delays.server);
    if (this.kind === 'saved') this.status('saving');
  }

  /* ---------- what the server does not have ---------- */

  delta() {
    const add = {}, here = new Set();
    let count = 0;
    for (const [view, list] of Object.entries(this.doc.views)) {
      for (const st of list) {
        here.add(st.id);
        if (!this.synced.has(st.id)) { (add[view] ??= []).push(st); count++; }
      }
    }
    const remove = [...new Set([...this.synced.keys(), ...this.gone])].filter(id => !here.has(id));
    return { add, remove, count: count + remove.length };
  }

  lay({ add, remove }) {
    const out = new Set(remove);
    for (const id of out) this.gone.add(id);
    for (const [view, list] of Object.entries(this.doc.views)) this.doc.views[view] = list.filter(s => !out.has(s.id));
    const have = new Set(Object.values(this.doc.views).flat().map(s => s.id));
    for (const [view, list] of Object.entries(add)) {
      for (const st of list) if (!have.has(st.id)) { have.add(st.id); this.strokes(view).push(st); }
    }
  }

  /* Takes the server's version and lays our unsaved changes over it. */
  adopt(theirs) {
    const mine = this.delta(), layers = this.doc.layers, parts = this.doc.parts;
    // The file is gone or an older one was put back: that is no removal, everything of ours goes in again.
    if ((theirs.rev ?? 0) < this.doc.rev) mine.add = this.doc.views;
    this.doc = { ...this.doc, ...theirs, rev: theirs.rev ?? 0, object: this.object, views: {} };
    this.doc.layers = [...theirs.layers ?? [], ...layers.filter(l => !theirs.layers?.some(q => q.id === l.id))];
    this.doc.parts = [...theirs.parts ?? [], ...parts.filter(p => !theirs.parts?.some(q => q.id === p.id))];
    this.synced = new Map();
    for (const [view, list] of Object.entries(theirs.views ?? {})) {
      this.doc.views[view] = [...list];
      for (const st of list) this.synced.set(st.id, view);
    }
    this.loaded = true;
    this.lay(mine);
    this.on.reset?.();
  }

  /* ---------- the browser's own copy ---------- */

  async open() {
    let records = [];
    try { records = await this.local?.read() ?? []; } catch { this.local = null; }
    await this.pull();
    for (const r of records) this.lay(r);
    // A removal wins over another copy that still holds the stroke, in whatever order the copies are read.
    this.lay({ add: {}, remove: records.flatMap(r => r.remove) });
    this.used = records;
    if (records.length) this.on.reset?.();
    this.opened = true;
    if (this.delta().count) { this.kept = false; await this.keep(); await this.save(); }
    else if (this.loaded) { this.settle(); this.status('saved'); }
    else this.schedule(this.delays.retry);
  }

  async keep() {
    clearTimeout(this.localTimer);
    if (!this.local) return;
    const d = this.delta();
    this.kept = true;
    try {
      if (d.count) await this.local.write({ base: this.doc.rev, add: d.add, remove: d.remove });
      else await this.local.drop([]);
    } catch { this.kept = false; this.local = null; }
  }

  /* Everything is on the server: the browser's copies are not needed any more. */
  settle() {
    if (!this.local) return;
    const used = this.used;
    this.used = [];
    this.local.drop(used).catch(() => {});
  }

  /* ---------- the server ---------- */

  schedule(ms) {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.save(), ms);
  }

  async pull() {
    let r;
    try { r = await this.transport.get(); } catch { r = { status: 0 }; }
    if (r.status === 200) this.adopt(r.body);
    else this.fail(r.status);
    return this.loaded;
  }

  /* 404: the running program is older than this page. Nothing is lost, it stays in the browser. */
  fail(status) {
    this.status(!this.local ? 'unsaved' : status === 404 ? 'old' : 'local');
    this.schedule(this.delays.retry);
  }

  save() {
    if (this.saving) { this.again = true; return this.saving; }
    clearTimeout(this.timer);
    this.saving = this.send().finally(() => {
      this.saving = null;
      if (this.again) { this.again = false; this.schedule(this.delays.server); }
    });
    return this.saving;
  }

  async send() {
    if (this.hold?.()) return this.schedule(200);        // never in the middle of a stroke
    for (let attempt = 0; attempt < 6; attempt++) {
      if (!this.loaded && !await this.pull()) return;
      if (!this.delta().count) { this.settle(); return this.status('saved'); }
      this.status('saving');
      const sent = new Map();
      for (const [view, list] of Object.entries(this.doc.views)) for (const st of list) sent.set(st.id, view);
      let r;
      try { r = await this.transport.put(this.parts()); } catch { r = { status: 0 }; }
      if (r.status === 409) { this.adopt(r.body); continue; }
      if (r.status !== 200) return this.fail(r.status);
      this.doc.rev = r.body.rev;
      this.synced = sent;
      for (const id of this.gone) if (!sent.has(id)) this.gone.delete(id);    // the server is without them now
      if (this.delta().count) { this.kept = false; this.keep(); return this.schedule(this.delays.server); }
      this.settle();
      return this.status('saved');
    }
    this.fail(0);
  }

  /* The request as text pieces: only new strokes are turned into JSON. */
  parts() {
    const { views, ...head } = this.doc, out = [`{"base":${this.doc.rev},"doc":`, JSON.stringify(head).slice(0, -1), ',"views":{'];
    Object.entries(views).forEach(([view, list], n) => {
      out.push((n ? ',' : '') + JSON.stringify(view) + ':[');
      list.forEach((st, i) => out.push(i ? ',' : '', text(st)));
      out.push(']');
    });
    out.push('}}}');
    return out;
  }
}

/* ---------- browser side ---------- */

const answer = async r => ({ status: r.status, body: await r.json().catch(() => null) });
function server(object) {
  const url = '/api/sketch/' + object;
  return {
    get: async () => answer(await fetch(url, { cache: 'no-store', signal: AbortSignal.timeout(10000) })),
    put: async parts => answer(await fetch(url, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: new Blob(parts), signal: AbortSignal.timeout(30000) })),
  };
}

const done = q => new Promise((ok, no) => { q.onsuccess = () => ok(q.result); q.onerror = q.onabort = () => no(q.error); });
/* A promise that gives up: a silent server or database must not hold the page. */
const within = (ms, promise) => new Promise((ok, no) => {
  const timer = setTimeout(() => no(new Error('timeout')), ms);
  promise.then(ok, no).finally(() => clearTimeout(timer));
});

/* The data folder the program serves; the last known one when it does not answer (asked again next time). */
let folder = null;
function folderName() {
  return folder ??= within(3000, fetch('/api/ping', { cache: 'no-store' }).then(r => r.json())).then(r => r.data)
    .catch(() => null).then(name => {
      if (!name) folder = null;
      try {
        if (name) localStorage.setItem('outline-sketch-folder', name);
        return name || localStorage.getItem('outline-sketch-folder') || '';
      } catch { return name || ''; }
    });
}

let base = null;
/* One record per window and object: { key, folder, object, stamp, add, remove }. */
async function database(folder, object, window) {
  base ??= (() => {
    const q = indexedDB.open('outline-sketch', 1);
    q.onupgradeneeded = () => q.result.createObjectStore('unsaved', { keyPath: 'key' });
    return within(3000, done(q));
  })().catch(e => { base = null; throw e; });
  const db = await base, key = [folder, object, window].join('|');
  const store = mode => db.transaction('unsaved', mode).objectStore('unsaved');
  let stamp = 0;
  return {
    read: async () => (await done(store('readonly').getAll()))
      // '' = written while the folder was unknown; saved again under the folder's name, then dropped.
      .filter(r => (r.folder === folder || r.folder === '') && r.object === object),
    write: record => done(store('readwrite').put({ ...record, key, folder, object, stamp: ++stamp })),
    // Our own record, and recovered ones unless their window has written again since.
    drop: async records => {
      await done(store('readwrite').delete(key));
      for (const r of records) {
        const now = await done(store('readonly').get(r.key));
        if (now && now.stamp === r.stamp) await done(store('readwrite').delete(r.key));
      }
    },
  };
}

Sketch.Store = Store;
Sketch.server = server;
Sketch.database = database;
Sketch.folderName = folderName;
})();
