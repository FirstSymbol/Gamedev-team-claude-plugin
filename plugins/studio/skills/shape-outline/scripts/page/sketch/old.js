'use strict';
/* Lines of the former screen "by points" (saved/<object>.json and our draft/<object>.json). When an object opens they
   become ordinary lines of the sketch, once: doc.taken holds the keys of the ones already here, so a line deleted or changed
   on this screen does not come back. The old file stays as it is. outline_sketch.py counts the same keys for `read`. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};

/* FNV-1a, 32 bits. */
function stamp(text) {
  let h = 0x811c9dc5;
  for (const b of new TextEncoder().encode(text)) h = Math.imul(h ^ b, 0x01000193) >>> 0;
  return h.toString(16).padStart(8, '0');
}
const whole = v => Math.floor(v * 100 + .5);
const written = q => stamp([q.zone, q.view, ...q.points.map(p => `${whole(p.x)},${whole(p.y)}${p.kind === 'corner' ? 'c' : ''}`)].join('|'));
/* Our proposal is known by its name (a new version replaces it), a line of the human by what it is. */
const keyOf = q => q.draft ? stamp([q.zone, q.view, 'draft', q.draft].join('|')) : written(q);

/* q: { zone, view, points: [{ x, y, kind? }] in picture px, kind, color, width, depth?, draft? = id of our untouched proposal }. */
function stroke(q, id, layer) {
  const st = { id, tool: 'line', line: q.zone, color: q.color, width: q.width, opacity: 1, layer, part: null };
  if (q.kind !== 'line') st.kind = q.kind;
  if (q.depth != null) st.depth = q.depth;
  if (q.draft) st.draft = q.draft;
  if (q.kind === 'measure') return { ...st, points: [q.points[0], q.points.at(-1)].flatMap(p => [whole(p.x), whole(p.y)]) };
  let { nodes, closed } = Sketch.Nodes.fromPoints(q.points);
  if (q.kind === 'area' && !closed && nodes.length > 1) {
    // An area was filled straight from its last point to the first.
    for (const n of [nodes[0], nodes.at(-1)]) n.kind = 'corner';
    closed = true;
  }
  const { points, corners } = Sketch.Nodes.flatten(nodes, closed);
  return { ...st, points, ...corners.length && { corners }, ...closed && { closed }, smooth: 0, nodes };
}

/* Brings the lines `list` (all of the object) into its store; what is there already stays. */
function takeOld(store, list) {
  const taken = new Set(store.doc.taken), before = taken.size, edits = new Map(), ours = new Set();
  const at = view => edits.get(view) ?? edits.set(view, { view, remove: [], add: [] }).get(view);
  for (const q of list) {
    if (q.points.length < 2) continue;
    const key = keyOf(q), id = `old-${key}-${written(q)}`, here = store.strokes(q.view);
    const proposal = q.draft && here.find(s => s.draft && s.id.startsWith(`old-${key}-`));
    if (q.draft) ours.add(key);
    if (proposal ? proposal.id !== id : !taken.has(key) && !store.gone.has(id) && !here.some(s => s.id === id)) {
      if (proposal) at(q.view).remove.push(proposal.id);
      at(q.view).add.push(stroke(q, id, store.doc.layers[0].id));
    }
    taken.add(key);
  }
  // A proposal nobody touched goes when it is no longer proposed.
  for (const [view, strokes] of Object.entries(store.doc.views)) {
    for (const s of strokes) if (s.draft && s.id.startsWith('old-') && !ours.has(s.id.split('-')[1])) at(view).remove.push(s.id);
  }
  if (!edits.size && taken.size === before) return;
  store.doc.taken = [...taken];
  if (edits.size) store.bring([...edits.values()]);
}

/* The other way, for the heights and the 3D view: { zone: { view: [{ points: [{ x, y, kind }], depth? }] } }. */
function asOld(store) {
  const out = {};
  for (const [view, strokes] of Object.entries(store.doc.views)) {
    for (const s of strokes) {
      if (s.tool !== 'line') continue;
      const p = s.points, points = s.kind === 'measure' ? [0, 2].map(i => ({ x: p[i] / 100, y: p[i + 1] / 100 }))
        : (g => Sketch.Nodes.toPoints(g.nodes, g.closed))(Sketch.Nodes.of(s));
      ((out[s.line] ??= {})[view] ??= []).push({ points, ...s.depth != null && { depth: s.depth } });
    }
  }
  return out;
}

Sketch.takeOld = takeOld;
Sketch.asOld = asOld;
})();
