// Where the work is kept: the local server of motion.py, or the database of a published claude.ai page.
// get(id) -> document or null. set(id, document) resolves when stored; throws {conflict:true} if another window saved meanwhile.
const revs = {};

const local = {
  async get(id) {
    const r = await fetch('api/state/' + id, { cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const got = await r.json();
    revs[id] = got.rev || 0;
    return got.rev ? got.doc : null;
  },
  async set(id, doc) {
    const r = await fetch('api/state/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ base: revs[id] || 0, doc }) });
    if (r.status === 409) throw Object.assign(new Error('conflict'), { conflict: true });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    revs[id] = (await r.json()).rev;
  },
};

/** Returns the store, or null when this page has nowhere to save. */
export async function openStore() {
  if (window.claude && window.claude.use) {
    const db = await window.claude.use('db');
    if (!db) return null;
    return {
      async get(id) {
        const snap = await db.doc('examples/' + id).get();
        return snap.exists ? snap.data() : null;
      },
      async set(id, doc) { await db.doc('examples/' + id).set(doc); },
    };
  }
  return location.protocol.startsWith('http') ? local : null;
}
