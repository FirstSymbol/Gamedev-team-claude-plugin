// Pure motion data: poses, keys, curves, attachments, IK and the saved format.
// Internal space is three.js (x right, y up, z towards the viewer). Saved files use z forward and Unity-style Euler degrees.
// motion.py repeats sample() and bodyLimbs() for animators: change both together.
import * as THREE from './vendor/three.module.min.js';

export const V = (a) => new THREE.Vector3().fromArray(a);
export const Q = (a) => new THREE.Quaternion().fromArray(a);
export const clone = (o) => JSON.parse(JSON.stringify(o));
export const EPS = 0.04;          // closer than this is the same moment
export const SPEEDS = { fast: 0.15, normal: 0.4, slow: 0.9 };

export function part(p, deg = [0, 0, 0], s) {
  const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(...deg.map(THREE.MathUtils.degToRad), 'YXZ'));
  const out = { p: [...p], q: q.toArray() };
  if (s) out.s = [...s];
  return out;
}

export function parentOf(att, id) {
  if (!att) return null;
  if (att.on) return att.on[id] || null;          // models: the task's clip says what hangs on what
  if (id === 'weapon') return { R: 'handR', RL: 'handR', L: 'handL' }[att.weapon] || null;
  if (id === 'handL') return att.weapon === 'RL' ? 'weapon' : null;
  if (id === 'mag') return { W: 'weapon', L: 'handL', R: 'handR' }[att.mag] || null;
  return null;
}

export function toLocal(parent, child) {
  const inv = Q(parent.q).invert();
  return { p: V(child.p).sub(V(parent.p)).applyQuaternion(inv).toArray(), q: inv.multiply(Q(child.q)).toArray(), s: child.s };
}

export function toWorld(parent, local) {
  return { p: V(local.p).applyQuaternion(Q(parent.q)).add(V(parent.p)).toArray(), q: Q(parent.q).multiply(Q(local.q)).toArray(), s: local.s };
}

// Cubic Hermite through the keys; a part that does not move in a segment stays still, the ends ease in and out.
export function hermite(values, times, i, u) {
  const n = values.length;
  const a = values[i];
  const b = values[i + 1];
  const h = times[i + 1] - times[i];
  return a.map((x, k) => {
    const y = b[k];
    if (Math.abs(y - x) < 1e-5) return x;
    const m0 = i > 0 ? (y - values[i - 1][k]) / (times[i + 1] - times[i - 1]) : 0;
    const m1 = i + 2 < n ? (values[i + 2][k] - x) / (times[i + 2] - times[i]) : 0;
    const u2 = u * u;
    const u3 = u2 * u;
    return (2 * u3 - 3 * u2 + 1) * x + (u3 - 2 * u2 + u) * h * m0 + (-2 * u3 + 3 * u2) * y + (u3 - u2) * h * m1;
  });
}

export const total = (keys) => keys[keys.length - 1].t;
/** The key at t: the nearest one closer than EPS (a game clip may have poses a frame apart), or -1. */
export function keyAt(keys, t) {
  let best = -1;
  keys.forEach((k, i) => {
    const d = Math.abs(k.t - t);
    if (d < EPS && (best < 0 || d < Math.abs(keys[best].t - t))) best = i;
  });
  return best;
}
const copyKey = (k) => ({ att: clone(k.att), parts: clone(k.parts) });

/** The pose at time t: {att, parts}. A new object, safe to change. */
export function sample(keys, t) {
  const exact = keys.findIndex((k) => Math.abs(k.t - t) < 1e-6);
  if (exact >= 0) return copyKey(keys[exact]);
  if (t >= total(keys)) return copyKey(keys[keys.length - 1]);
  if (t <= keys[0].t) return copyKey(keys[0]);
  let i = 0;
  while (keys[i + 1].t < t) i++;
  const times = keys.map((k) => k.t);
  const u = (t - times[i]) / (times[i + 1] - times[i]);
  const att = keys[i].att;
  const out = {};
  const solve = (id) => {
    if (out[id]) return out[id];
    // Attached parts are blended relative to what holds them.
    const parent = parentOf(att, id);
    const local = !!parent && parentOf(keys[i + 1].att, id) === parent;
    const states = keys.map((k, n) => {
      if (!local) return k.parts[id];
      return n === i || n === i + 1 || parentOf(k.att, id) === parent ? toLocal(k.parts[parent], k.parts[id]) : null;
    });
    const all = states.map((s, n) => s || states[n < i ? i : i + 1]);
    const value = { p: hermite(all.map((s) => s.p), times, i, u), q: Q(all[i].q).slerp(Q(all[i + 1].q), u).toArray() };
    if (all[i].s) value.s = hermite(all.map((s) => s.s), times, i, u);
    out[id] = local ? toWorld(solve(parent), value) : value;
    return out[id];
  };
  Object.keys(keys[i].parts).forEach(solve);
  return { att: clone(att), parts: out };
}

/** Two bones from root to target, bent towards pole. Returns [joint, end]; bones stretch if too short. */
export function twoBone(root, target, pole, upper, lower) {
  const to = target.clone().sub(root);
  const d = Math.max(to.length(), 1e-4);
  const dir = to.clone().divideScalar(d);
  const stretch = Math.max(1, d / ((upper + lower) * 0.999));
  const l1 = upper * stretch;
  const l2 = lower * stretch;
  const a = (l1 * l1 - l2 * l2 + d * d) / (2 * d);
  const h = Math.sqrt(Math.max(0, l1 * l1 - a * a));
  const side = pole.clone().sub(root);
  side.addScaledVector(dir, -side.dot(dir));
  if (side.lengthSq() < 1e-8) side.set(0, 0, 1).addScaledVector(dir, -dir.z);
  side.normalize();
  return [root.clone().addScaledVector(dir, a).addScaledVector(side, h), target.clone()];
}

// Fixed points of the simple skeletons (three.js space).
export const ARMS = { upper: 0.3, lower: 0.28, shoulder: [0.2, -0.3, 0], wrist: [0.028, -0.02, 0.075] };
export const BODY = { upper: 0.29, lower: 0.28, thigh: 0.45, shin: 0.44, shoulder: [0.2, 0.13, 0], hip: [0.1, -0.06, 0], spine: 0.32, neck: 0.29 };

/** Shoulder-elbow-wrist and hip-knee-ankle points of a pose. */
export function bodyLimbs(scene, parts) {
  const out = {};
  const offset = (base, v, m) => V([v[0] * m, v[1], v[2]]).applyQuaternion(Q(base.q)).add(V(base.p));
  const chain = (root, target, pole, a, b) => [root, ...twoBone(root, target, V(pole.p), a, b)];
  for (const [side, m] of [['R', 1], ['L', -1]]) {
    if (scene === 'eye') {
      const shoulder = V([ARMS.shoulder[0] * m, ARMS.shoulder[1], ARMS.shoulder[2]]);
      out['arm' + side] = chain(shoulder, offset(parts['hand' + side], ARMS.wrist, m), parts['elbow' + side], ARMS.upper, ARMS.lower);
    } else if (scene === 'body') {
      out['arm' + side] = chain(offset(parts.chest, BODY.shoulder, m), V(parts['hand' + side].p), parts['elbow' + side], BODY.upper, BODY.lower);
      out['leg' + side] = chain(offset(parts.pelvis, BODY.hip, m), V(parts['foot' + side].p), parts['knee' + side], BODY.thigh, BODY.shin);
    }
  }
  return out;
}

const round = (v, n = 4) => Math.round(v * 10 ** n) / 10 ** n + 0;

export function exportPart(s) {
  const e = new THREE.Euler().setFromQuaternion(Q(s.q), 'YXZ');
  const deg = THREE.MathUtils.radToDeg;
  const out = { p: [round(s.p[0]), round(s.p[1]), round(-s.p[2])], r: [round(-deg(e.x), 2), round(-deg(e.y), 2), round(deg(e.z), 2)] };
  if (s.s) out.s = s.s.map((v) => round(v));
  return out;
}

export const importPart = (s) => part([s.p[0], s.p[1], -s.p[2]], [-s.r[0], -s.r[1], s.r[2]], s.s);

export function exportKeys(m) {
  const flip = (p) => [round(p.x), round(p.y), round(-p.z)];
  return m.keys.map((k) => ({
    t: round(k.t, 3),
    ...(k.h ? { h: true } : {}),
    att: k.att,
    ...(k.slip?.length ? { slip: k.slip } : {}),
    ...(k.added ? { added: k.added } : {}),            // page space, as it is: only the page reads it back
    parts: Object.fromEntries(Object.entries(k.parts).map(([id, s]) => [id, exportPart(s)])),
    joints: Object.fromEntries(Object.entries(k.att.on ? {} : bodyLimbs(m.scene, k.parts)).map(([id, pts]) => [id, pts.map(flip)])),
  }));
}

export function exportMotion(m) {
  return { v: 1, scene: m.scene, note: m.note, weapon: m.weapon, pins: m.pins, blocks: m.blocks, keys: exportKeys(m),
    ...(m.removed?.length ? { removed: exportKeys({ ...m, keys: m.removed }) } : {}) };
}

export const importKeys = (keys) => keys.map((k) => ({
  t: k.t,
  ...(k.h ? { h: true } : {}),
  att: clone(k.att || {}),
  ...(k.slip ? { slip: [...k.slip] } : {}),
  ...(k.added ? { added: clone(k.added) } : {}),
  parts: Object.fromEntries(Object.entries(k.parts).map(([id, s]) => [id, importPart(s)])),
}));

export function importMotion(d) {
  return {
    scene: d.scene,
    note: String(d.note || ''),
    weapon: d.weapon || 'none',
    pins: { ...(d.pins || {}) },
    blocks: clone(d.blocks || []),
    keys: importKeys(d.keys),
    ...(d.removed ? { removed: importKeys(d.removed) } : {}),
  };
}

const triple = (a) => Array.isArray(a) && a.length === 3 && a.every(Number.isFinite);
export const validKeys = (keys) => Array.isArray(keys) && keys.length > 0
  && keys.every((k) => Number.isFinite(k.t) && k.parts && Object.values(k.parts).every((s) => triple(s.p) && triple(s.r)));
export const valid = (d) => !!d && ['eye', 'body', 'free'].includes(d.scene) && validKeys(d.keys);
