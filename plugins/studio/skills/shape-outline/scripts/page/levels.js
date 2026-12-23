'use strict';
/* Height levels and tube rings. All numbers are mm from the picture axis (mm * view.sign) and above the ground:
   x grows to the right of the front picture, y grows to the back. Order of precedence: the start form of the
   object, then the traced lines, then values moved by hand. */
window.Levels = (() => {
const clone = v => JSON.parse(JSON.stringify(v));
const mean = list => list.reduce((a, b) => a + b, 0) / list.length;
const key = (tube, i) => tube.id + '/' + i;

/* u positions where a polyline [{u,h}] passes height h. */
function crossings(p, h) {
  const out = [];
  for (let i = 0; i < p.length - 1; i++) {
    const a = p[i], b = p[i + 1];
    if ((a.h - h) * (b.h - h) > 0) continue;
    if (a.h === b.h) out.push(a.u, b.u);
    else out.push(a.u + (b.u - a.u) * (h - a.h) / (b.h - a.h));
  }
  return out;
}

/* Where the polyline meets the straight line through a ring, the point closest to `near`. */
function ringHit(p, a, b, near) {
  const dx = b.u - a.u, dh = b.h - a.h;
  let best = null;
  for (let i = 0; i < p.length - 1; i++) {
    const ex = p[i + 1].u - p[i].u, eh = p[i + 1].h - p[i].h, den = dx * eh - dh * ex;
    if (!den) continue;
    const s = ((p[i].u - a.u) * dh - (p[i].h - a.h) * dx) / den;
    if (s < 0 || s > 1) continue;
    const at = { u: p[i].u + ex * s, h: p[i].h + eh * s };
    const d = Math.hypot(at.u - near.u, at.h - near.h);
    if (d <= 100 && (!best || d < best.d)) best = { ...at, d };
  }
  return best;
}

const traced = (obj, doc, zone) => obj.views.filter(v => zone.views.includes(v.id)).map(v => ({
  view: v,
  lines: (doc.zones[zone.id]?.[v.id] ?? []).map(l => ({ ...l,
    p: (zone.tool === 'line' || zone.tool === 'area' ? window.Curve.sample(l.points) : l.points)
      .map(q => ({ u: v.sign * (q.x - v.axisX) / v.pxPerMetre * 1000, h: (v.groundY - q.y) / v.pxPerMetre * 1000 })) }))
})).filter(x => x.lines.length);

const nearest = (list, score) => list.reduce((best, item) => !best || score(item) < score(best) ? item : best, null);

function compute(obj, doc) {
  if (!obj.form) return null;
  const out = clone({ levels: obj.form.levels ?? [], tubes: obj.form.tubes ?? [] });
  for (const l of out.levels) { l.d ??= [1, 1, 1, 1]; l.from = {}; }
  for (const t of out.tubes) for (const r of t.rings) r.from = {};
  const heights = out.levels.map(l => l.h).sort((a, b) => a - b);
  const reach = Math.min(40, ...heights.slice(1).map((h, i) => (h - heights[i]) / 2).filter(v => v > 0));

  /* Silhouette lines: outermost point per view, averaged between views. */
  for (const level of out.levels) {
    const got = { L: [], R: [], F: [], B: [] };
    for (const v of obj.views) {
      const side = v.axis === 'x' ? ['L', 'R'] : ['F', 'B'];
      let lo = null, hi = null;
      const low = u => { lo = lo == null ? u : Math.min(lo, u); };
      const high = u => { hi = hi == null ? u : Math.max(hi, u); };
      for (const z of obj.zones) {
        if (!z.drives || z.tool === 'section') continue;
        for (const line of traced(obj, doc, z).find(x => x.view === v)?.lines ?? []) {
          if (z.tool === 'width') {
            const h = mean(line.p.map(q => q.h));
            if (nearest(out.levels, l => Math.abs(l.h - h)) !== level || Math.abs(level.h - h) > reach * 2) continue;
            low(Math.min(line.p[0].u, line.p[1].u));
            high(Math.max(line.p[0].u, line.p[1].u));
            continue;
          }
          for (const u of crossings(line.p, level.h)) {
            if (z.drives === 'front') { if (v.axis === 'y') low(u); }
            else if (z.drives === 'back') { if (v.axis === 'y') high(u); }
            else if (u < 0) low(u);
            else high(u);
          }
        }
      }
      if (lo != null) got[side[0]].push(lo);
      if (hi != null) got[side[1]].push(hi);
    }
    for (const k in got) if (got[k].length) { level[k] = Math.round(mean(got[k])); level.from[k] = 'lines'; }
  }

  /* Outer and inner edges of a tube move the ends of its rings. */
  for (const tube of out.tubes) {
    for (const ring of tube.rings) {
      const a = { u: ring.ax, h: ring.az }, b = { u: ring.bx, h: ring.bz };
      for (const [zid, end, near] of [[tube.inner, 'a', a], [tube.outer, 'b', b]]) {
        const zone = obj.zones.find(z => z.id === zid);
        if (!zone) continue;
        const hits = traced(obj, doc, zone).filter(x => x.view.axis === 'x')
          .map(x => nearest(x.lines.map(l => ringHit(l.p, a, b, near)).filter(Boolean), h => h.d)).filter(Boolean);
        if (!hits.length) continue;
        ring[end + 'x'] = Math.round(mean(hits.map(h => h.u)));
        ring[end + 'z'] = Math.round(mean(hits.map(h => h.h)));
        ring.from[end] = 'lines';
      }
    }
  }

  /* Cross sections: resize the nearest ring, or the nearest level if the object has no tube for the zone. */
  for (const z of obj.zones.filter(q => q.tool === 'section')) {
    for (const { view, lines } of traced(obj, doc, z)) {
      for (const line of lines) {
        const u = mean(line.p.map(q => q.u)), h = mean(line.p.map(q => q.h));
        const front = view.axis === 'x';
        const tubes = out.tubes.filter(t => t.section === z.id && (front || view.near == null || t.side === view.near));
        const ring = nearest(tubes.flatMap(t => t.rings), r => Math.hypot(front ? (r.ax + r.bx) / 2 - u : (r.F + r.B) / 2 - u,
          (r.az + r.bz) / 2 - h));
        if (ring) {
          const width = front ? line.length : line.depth, depth = front ? line.depth : line.length;
          const dx = ring.bx - ring.ax, dz = ring.bz - ring.az, k = width / (Math.hypot(dx, dz) || 1);
          const cx = (ring.ax + ring.bx) / 2, cz = (ring.az + ring.bz) / 2, cy = (ring.F + ring.B) / 2;
          Object.assign(ring, { ax: Math.round(cx - dx * k / 2), az: Math.round(cz - dz * k / 2),
            bx: Math.round(cx + dx * k / 2), bz: Math.round(cz + dz * k / 2),
            F: Math.round(cy - depth / 2), B: Math.round(cy + depth / 2) });
          ring.from.a = ring.from.b = ring.from.F = ring.from.B = 'lines';
        } else if (!out.tubes.some(t => t.section === z.id)) {
          const level = nearest(out.levels, l => Math.abs(l.h - h));
          if (!level || Math.abs(level.h - h) > reach * 2) continue;
          const [a, b, c, d] = front ? ['L', 'R', 'F', 'B'] : ['F', 'B', 'L', 'R'];
          const mid = (level[c] + level[d]) / 2;
          level[a] = Math.round(u - line.length / 2);
          level[b] = Math.round(u + line.length / 2);
          level[c] = Math.round(mid - line.depth / 2);
          level[d] = Math.round(mid + line.depth / 2);
          level.from.L = level.from.R = level.from.F = level.from.B = 'lines';
        }
      }
    }
  }

  for (const level of out.levels) {
    for (const [k, v] of Object.entries(doc.hand?.levels?.[level.h] ?? {})) {
      level[k] = Array.isArray(v) ? v.slice() : v;
      level.from[k] = 'hand';
    }
  }
  for (const tube of out.tubes) {
    tube.rings.forEach((ring, i) => {
      for (const [k, v] of Object.entries(doc.hand?.rings?.[key(tube, i)] ?? {})) {
        ring[k] = v;
        ring.from[k[1] ? k[0] : k] = 'hand';
      }
    });
  }
  return out;
}

/* Outline of a level seen from above, [x, y] points. d = corners front right, back right, back left, front left. */
function levelPath(l, n = 48) {
  const cx = (l.L + l.R) / 2, cy = (l.F + l.B) / 2, rx = (l.R - l.L) / 2, ry = (l.B - l.F) / 2;
  const d = l.d ?? [1, 1, 1, 1];
  return Array.from({ length: n }, (_, i) => {
    const a = i / n * Math.PI * 2, c = Math.cos(a), s = Math.sin(a);
    const corner = d[c >= 0 ? (s < 0 ? 0 : 1) : (s >= 0 ? 2 : 3)];
    const k = 1 + (corner - 1) * Math.sin(2 * a) ** 2;
    return [cx + rx * k * c, cy + ry * k * s];
  });
}

/* A tube ring as [x, y, h] points. */
function ringPath(r, n = 32) {
  const hx = (r.bx - r.ax) / 2, hz = (r.bz - r.az) / 2;
  return Array.from({ length: n }, (_, i) => {
    const a = i / n * Math.PI * 2;
    return [(r.ax + r.bx) / 2 + hx * Math.cos(a), (r.F + r.B) / 2 + (r.B - r.F) / 2 * Math.sin(a), (r.az + r.bz) / 2 + hz * Math.cos(a)];
  });
}

return { compute, levelPath, ringPath, key };
})();
