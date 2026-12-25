'use strict';
/* Smooth curve THROUGH the points: centripetal Catmull-Rom (no overshoot between unevenly spaced points).
   A point of kind 'corner' breaks the smoothness there. Returns [{x, y, seg}], seg = index of the point before. */
globalThis.Curve =(() => {
const dist = (a, b) => Math.sqrt(Math.hypot(b.x - a.x, b.y - a.y));
const mirror = (a, b) => ({ x: 2 * a.x - b.x, y: 2 * a.y - b.y });

/* Bezier handle next to p1: before = neighbour on the far side of p1, after = the other end of the segment. */
function handle(before, p1, after) {
  const a = dist(before, p1), b = dist(p1, after);
  if (!a || !b) return p1;
  const k = 3 * a * (a + b), m = 2 * a * a + 3 * a * b + b * b;
  return { x: (a * a * after.x - b * b * before.x + m * p1.x) / k, y: (a * a * after.y - b * b * before.y + m * p1.y) / k };
}

function sample(points) {
  const out = [];
  for (let i = 0; i < points.length - 1; i++) {
    const p1 = points[i], p2 = points[i + 1];
    const p0 = i && p1.kind !== 'corner' ? points[i - 1] : mirror(p1, p2);
    const p3 = i + 2 < points.length && p2.kind !== 'corner' ? points[i + 2] : mirror(p2, p1);
    const b1 = handle(p0, p1, p2), b2 = handle(p3, p2, p1);
    const n = Math.min(24, Math.max(4, Math.ceil(Math.hypot(p2.x - p1.x, p2.y - p1.y) / 12)));
    for (let s = 0; s < n; s++) {
      const u = s / n, v = 1 - u, a = v * v * v, b = 3 * v * v * u, c = 3 * v * u * u, d = u * u * u;
      out.push({ x: a * p1.x + b * b1.x + c * b2.x + d * p2.x, y: a * p1.y + b * b1.y + c * b2.y + d * p2.y, seg: i });
    }
  }
  if (points.length) out.push({ x: points.at(-1).x, y: points.at(-1).y, seg: Math.max(0, points.length - 2) });
  return out;
}

return { sample, handle, mirror };
})();
