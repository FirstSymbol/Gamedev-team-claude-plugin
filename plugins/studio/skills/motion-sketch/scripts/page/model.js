// Skinned GLB models posed through handles. The task gives the model, the rig description and the dense original clip
// (all numbers in saved space: z forward; the GLB is ordinary glTF space). What the human changes is a layer on top of
// the clip: at each key only the difference from the original is blended, so untouched spans stay exactly the original.
// motion.py repeats compose() for `read`: change both together.
import * as THREE from './vendor/three.module.min.js';
import { V, Q, clone, toLocal, toWorld, total, hermite } from './motion.js';

const COLOR = { R: 0xffa53a, L: 0x4fb4ff };
const SIZES = { 5120: Int8Array, 5121: Uint8Array, 5122: Int16Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array };
const COUNT = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };

// ---------- GLB (the plain subset Blender writes: no compression, no sparse accessors, no morphs) ----------
export async function loadGlb(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error('model ' + r.status);
  const data = await r.arrayBuffer();
  const head = new DataView(data);
  const jsonLength = head.getUint32(12, true);
  const json = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 20, jsonLength)));
  const bin = data.slice(20 + jsonLength + 8);
  const view = (i) => {
    const v = json.bufferViews[i];
    return { offset: v.byteOffset || 0, length: v.byteLength, stride: v.byteStride };
  };
  const accessor = (i) => {
    const a = json.accessors[i];
    const v = view(a.bufferView);
    const Type = SIZES[a.componentType];
    const n = COUNT[a.type];
    const size = n * Type.BYTES_PER_ELEMENT;
    const stride = v.stride || size;
    const bytes = new Uint8Array(size * a.count);
    for (let k = 0; k < a.count; k++) bytes.set(new Uint8Array(bin, v.offset + (a.byteOffset || 0) + k * stride, size), k * size);
    return new THREE.BufferAttribute(new Type(bytes.buffer), n, !!a.normalized);
  };
  const textures = await Promise.all((json.images || []).map(async (im) => {
    const v = view(im.bufferView);
    const bitmap = await createImageBitmap(new Blob([new Uint8Array(bin, v.offset, v.length)], { type: im.mimeType }));
    const t = new THREE.Texture(bitmap);
    t.flipY = false;
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = 8;
    t.needsUpdate = true;
    return t;
  }));
  const texture = (ref, colour) => {
    if (!ref) return null;
    const t = textures[json.textures[ref.index].source];
    if (colour) t.colorSpace = THREE.SRGBColorSpace;
    return t;
  };
  return { json, accessor, texture };
}

// A fresh scene graph of the loaded file.
function instantiate(glb) {
  const { json, accessor, texture } = glb;
  const joints = new Set((json.skins || []).flatMap((s) => s.joints));
  const nodes = json.nodes.map((n, i) => {
    const o = joints.has(i) ? new THREE.Bone() : new THREE.Group();
    o.name = n.name || 'node' + i;
    if (n.matrix) new THREE.Matrix4().fromArray(n.matrix).decompose(o.position, o.quaternion, o.scale);
    if (n.translation) o.position.fromArray(n.translation);
    if (n.rotation) o.quaternion.fromArray(n.rotation);
    if (n.scale) o.scale.fromArray(n.scale);
    return o;
  });
  const root = new THREE.Group();
  json.nodes.forEach((n, i) => (n.children || []).forEach((c) => nodes[i].add(nodes[c])));
  for (const i of json.scenes[json.scene || 0].nodes) root.add(nodes[i]);
  root.updateMatrixWorld(true);
  json.nodes.forEach((n, i) => {
    if (n.mesh === undefined) return;
    for (const prim of json.meshes[n.mesh].primitives) {
      const g = new THREE.BufferGeometry();
      const names = { POSITION: 'position', NORMAL: 'normal', TEXCOORD_0: 'uv', JOINTS_0: 'skinIndex', WEIGHTS_0: 'skinWeight' };
      for (const [from, to] of Object.entries(names)) if (prim.attributes[from] !== undefined) g.setAttribute(to, accessor(prim.attributes[from]));
      if (prim.indices !== undefined) g.setIndex(accessor(prim.indices));
      if (!g.attributes.normal) g.computeVertexNormals();
      const m = (json.materials || [])[prim.material] || {};
      const pbr = m.pbrMetallicRoughness || {};
      const material = new THREE.MeshStandardMaterial({
        map: texture(pbr.baseColorTexture, true),
        normalMap: texture(m.normalTexture, false),
        roughness: pbr.roughnessFactor ?? 0.8,
        metalness: Math.min(pbr.metallicFactor ?? 0, 0.4),   // no environment map: full metal would be black
        side: m.doubleSided ? THREE.DoubleSide : THREE.FrontSide,
      });
      if (!prim.attributes.TANGENT) material.normalScale.set(1, -1);   // tangents from screen derivatives: glTF convention
      if (pbr.baseColorFactor) material.color.setRGB(...pbr.baseColorFactor.slice(0, 3));
      let mesh;
      if (n.skin === undefined) mesh = new THREE.Mesh(g, material);
      else {
        const skin = json.skins[n.skin];
        const inverse = accessor(skin.inverseBindMatrices).array;
        mesh = new THREE.SkinnedMesh(g, material);
        mesh.bind(new THREE.Skeleton(skin.joints.map((j) => nodes[j]),
          skin.joints.map((j, k) => new THREE.Matrix4().fromArray(inverse, k * 16))), new THREE.Matrix4());
      }
      mesh.frustumCulled = false;
      nodes[i].add(mesh);
    }
  });
  const byName = Object.fromEntries(nodes.map((o) => [o.name, o]));
  return { root, byName };
}

// ---------- the clip ----------
const mirrorP = (a, i = 0) => [a[i], a[i + 1], -a[i + 2]];
const mirrorQ = (a, i = 0) => [-a[i], -a[i + 1], a[i + 2], a[i + 3]];

export const DOT_FROM_HAND = 0.09;
export function prepare(rig, clip) {
  const info = Object.fromEntries(rig.parts.map((p) => [p.id, p]));
  const frames = Object.fromEntries(Object.entries(clip.parts).map(([id, list]) => [id,
    list.map((a) => ({ p: mirrorP(a), q: mirrorQ(a, 3) }))]));
  const bones = Object.fromEntries(Object.entries(clip.bones || {}).map(([name, list]) => [name, list.map((a) => mirrorQ(a))]));
  // The elbow dot sits on the sleeve, DOT_FROM_HAND up from the wrist: clear of the hand and still in sight.
  const reach = Object.fromEntries((rig.limbs || []).map((l) => [l.bend, V(frames[l.end][0].p).distanceTo(V(frames[l.bend][0].p))]));
  const model = { rig, info, frames, bones, reach, length: clip.length, count: Object.values(frames)[0].length, hang: clip.hang || [] };
  // Hands that take hold of the weapon at some moment (the other hand of a two-handed gun).
  // A one-pose grip task is about where the hand goes on the gun, so nothing ties it there.
  model.followers = rig.still ? [] : (rig.limbs || []).map((l) => l.end).filter((id) => model.hang.some((h) => h.on[id] === 'weapon'));
  model.windows = windows(model);
  return model;
}

// Moments when such a hand must be exactly where the game has it, or something would jump out of it: a thing changes
// hands (the magazine leaves the well, is taken, is seated) and the time it works a bolt or slide.
const NEAR_PART = 0.125;
function windows(model) {
  if (!model.followers.length) return [];
  const list = [];
  for (let i = 1; i < model.hang.length; i++) {
    const was = model.hang[i - 1].on;
    const now = model.hang[i].on;
    const changed = [...new Set([...Object.keys(was), ...Object.keys(now)])].filter((id) => was[id] !== now[id]);
    // Also when the hand itself takes or leaves the gun: there it meets the pose of the side that holds.
    if (changed.some((id) => !model.followers.includes(id))) list.push([model.hang[i].t, model.hang[i].t, false]);
    else if (changed.length) list.push([model.hang[i].t, model.hang[i].t, true]);
  }
  const sliding = Object.keys(model.frames).filter((id) => model.rig.parts.some((p) => p.id === id && p.drag === false));
  const step = model.length / Math.max(1, model.count - 1);
  for (const id of sliding) {
    const inGun = (i) => toLocal({ p: model.frames.weapon[i].p.toArray?.() || model.frames.weapon[i].p, q: model.frames.weapon[i].q }, model.frames[id][i]).p;
    let from = null;
    for (let i = 1; i <= model.count; i++) {
      const busy = i < model.count && V(inGun(i)).distanceTo(V(inGun(i - 1))) > 0.001
        && model.followers.some((h) => V(model.frames[h][i].p).distanceTo(V(model.frames[id][i].p)) < NEAR_PART);
      if (busy && from === null) from = (i - 1) * step;
      if (!busy && from !== null) { list.push([from, (i - 1) * step]); from = null; }
    }
  }
  return list.sort((a, b) => a[0] - b[0]);
}
/** The window a moment falls into (within a frame or so), if any. */
export const fixedAt = (model, t) => model.windows.find((w) => t >= w[0] - 0.02 && t <= w[1] + 0.02) || null;

function between(model, t) {
  const f = model.length > 0 ? Math.min(1, Math.max(0, t / model.length)) * (model.count - 1) : 0;
  const a = Math.floor(f);
  return [a, Math.min(model.count - 1, a + 1), f - a];
}
const hangAt = (model, t) => {
  let on = {};
  for (const h of model.hang) if (h.t <= t + 1e-4) on = h.on;
  return on;
};

/** The untouched clip at time t: {att, parts}. */
export function original(model, t) {
  const [a, b, u] = between(model, t);
  const parts = {};
  for (const [id, list] of Object.entries(model.frames)) {
    parts[id] = {
      p: V(list[a].p).lerp(V(list[b].p), u).toArray(),
      q: Q(list[a].q).slerp(Q(list[b].q), u).toArray(),
    };
  }
  return { att: { on: hangAt(model, t) }, parts };
}

function inHolder(model, pose, id, on) {
  const holder = anchorOf(model, on, id);
  return holder && pose.parts[holder] ? toLocal(pose.parts[holder], pose.parts[id]) : pose.parts[id];
}
function difference(model, key, id) {
  const base = original(model, key.t);
  const on = base.att.on;
  const a = inHolder(model, key, id, on);
  const o = inHolder(model, base, id, on);
  return { p: V(a.p).sub(V(o.p)).toArray(), q: Q(a.q).multiply(Q(o.q).invert()).normalize().toArray() };
}

// The bend handle is the root of the last bone: it keeps its distance to the end and turns to face it.
// The forearm takes its roll from the hand, so that the sleeve turns with the palm.
const SHARE = 0.85;     // less left for the wrist skin to take: it narrows like a sweet wrapper when twisted

// ---------- what a hand holds ----------
// A held thing (a `lead` part that hangs on another) keeps the clip's place in its holder, whatever is done to the arm.
// Only a key that names it in `slip` (moved on purpose in the fist) may differ, and by no more than SLIP.
export const SLIP = 0.015;
const SLIP_HAND = 0.08;     // a hand moved on purpose along what it holds
export const holderOf = (model, on, id) => (on[id] && model.frames[on[id]]
  && (model.info[id]?.lead || (on[id] === 'weapon' && model.followers.includes(id))) ? on[id] : null);
const slipOf = (model, id) => (model.followers.includes(id) ? SLIP_HAND : SLIP);
const short = (p, most) => { const v = V(p); return (v.length() > most ? v.setLength(most) : v).toArray(); };
/** What a part travels with: its holder; in a two-handed task a free hand or magazine travels with the weapon. */
export const anchorOf = (model, on, id) => {
  if (on[id] && model.frames[on[id]]) return on[id];
  const free = model.followers.length && id !== 'weapon' && (model.followers.includes(id) || model.info[id]?.lead);
  return free && model.frames.weapon ? 'weapon' : null;
};
const depthOf = (model, on, id) => (holderOf(model, on, id) ? 1 + depthOf(model, on, on[id]) : 0);
/** Puts every held thing of a key back into its holder. Returns how many had moved (0.5 mm, 0.1 degrees) unasked. */
export function seat(model, key) {
  const base = original(model, key.t);
  const on = base.att.on;
  let moved = 0;
  for (const id of Object.keys(on).filter((x) => holderOf(model, on, x)).sort((a, b) => depthOf(model, on, a) - depthOf(model, on, b))) {
    const holder = key.parts[on[id]];
    if (!holder || !key.parts[id]) continue;
    // Saved numbers are rounded: a quaternion that is not of length one would read as a turn that never happened.
    const unit = (s) => ({ p: s.p, q: Q(s.q).normalize().toArray() });
    const own = toLocal(unit(base.parts[on[id]]), unit(base.parts[id]));
    const now = toLocal(unit(holder), unit(key.parts[id]));
    const off = V(now.p).sub(V(own.p));
    if (key.slip?.includes(id)) {
      const most = slipOf(model, id);
      if (off.length() > most) key.parts[id] = toWorld(holder, { p: V(own.p).add(off.setLength(most)).toArray(), q: now.q });
    } else {
      if (off.length() > 0.0005 || Q(now.q).angleTo(Q(own.q)) > 0.00175) moved++;
      key.parts[id] = toWorld(holder, own);
    }
  }
  // At a hand-over the free hand is where the game has it, relative to the weapon.
  if (fixedAt(model, key.t)) {
    for (const id of Object.keys(key.parts)) {
      if (holderOf(model, on, id) || anchorOf(model, on, id) !== 'weapon' || !key.parts.weapon) continue;
      if (model.followers.includes(id) || model.info[id]?.lead) key.parts[id] = toWorld(key.parts.weapon, toLocal(base.parts.weapon, base.parts[id]));
    }
  }
  return moved;
}
function aim(model, pose, base) {
  for (const limb of model.rig.limbs || []) {
    const end = V(pose.parts[limb.end].p);
    const from = V(base.parts[limb.end].p).sub(V(base.parts[limb.bend].p));
    const to = end.clone().sub(V(pose.parts[limb.bend].p));
    const length = from.length();
    if (length < 1e-6 || to.length() < 1e-6) continue;
    to.normalize();
    const turn = new THREE.Quaternion().setFromUnitVectors(from.normalize(), to);
    // The hand's own turn beyond the forearm's, and of that the part that goes about the forearm.
    const own = Q(pose.parts[limb.end].q).multiply(turn.clone().multiply(Q(base.parts[limb.end].q)).invert());
    if (own.w < 0) own.set(-own.x, -own.y, -own.z, -own.w);
    const angle = 2 * Math.atan2(to.dot(new THREE.Vector3(own.x, own.y, own.z)), own.w);
    pose.parts[limb.bend] = {
      p: end.addScaledVector(to, -length).toArray(),
      q: new THREE.Quaternion().setFromAxisAngle(to, angle * SHARE).multiply(turn).multiply(Q(base.parts[limb.bend].q)).toArray(),
    };
  }
}

/** How far the wrist and the elbow are from the clip, in degrees. The wrist's turn is split: `twist` about the forearm
    (the forearm's roll takes most of it) and `swing`, the bend that only the wrist itself can give. */
export function strain(model, pose, t, limb) {
  const base = original(model, t);
  const from = V(base.parts[limb.end].p).sub(V(base.parts[limb.bend].p)).normalize();
  const to = V(pose.parts[limb.end].p).sub(V(pose.parts[limb.bend].p)).normalize();
  const carried = new THREE.Quaternion().setFromUnitVectors(from, to).multiply(Q(base.parts[limb.end].q));
  const own = Q(pose.parts[limb.end].q).normalize().multiply(carried.normalize().invert());
  if (own.w < 0) own.set(-own.x, -own.y, -own.z, -own.w);
  const along = to.dot(new THREE.Vector3(own.x, own.y, own.z));
  const twist = new THREE.Quaternion(to.x * along, to.y * along, to.z * along, own.w).normalize();
  const swing = own.multiply(twist.clone().invert());
  return { twist: THREE.MathUtils.radToDeg(2 * Math.atan2(along, own.w)),
    swing: THREE.MathUtils.radToDeg(angleOf(swing)),
    swingAxis: new THREE.Vector3(swing.x, swing.y, swing.z).multiplyScalar(swing.w < 0 ? -1 : 1),
    elbow: THREE.MathUtils.radToDeg(from.angleTo(to)) };
}

// The change of a free hand or magazine: as between the keys, but through nothing at every hand-over.
function throughWindows(model, times, of, t, through) {
  const knots = times.map((x, n) => ({ x, v: fixedAt(model, x) ? null : of(n) })).filter((k) => k.v);
  for (const w of model.windows) knots.push({ x: w[0], v: through(w) }, ...(w[1] > w[0] ? [{ x: w[1], v: through(w) }] : []));
  knots.sort((a, b) => a.x - b.x);
  const inside = model.windows.find(([a, b]) => t >= a && t <= b);
  if (inside) return through(inside);
  let i = 0;
  while (i < knots.length - 2 && knots[i + 1].x < t) i++;
  if (knots.length === 1) return knots[0].v;
  const h = knots[i + 1].x - knots[i].x;
  const u = h > 1e-9 ? Math.min(1, Math.max(0, (t - knots[i].x) / h)) : 1;
  const from = Math.max(0, i - 1);
  const near = knots.slice(from, i + 3);
  return {
    p: hermite(near.map((k) => k.v.p), near.map((k) => k.x), i - from, u),
    q: Q(knots[i].v.q).slerp(Q(knots[i + 1].v.q), u).toArray(),
  };
}

/** Original plus the changes held by the keys: {att, parts}. */
export function compose(model, keys, t) {
  const base = original(model, t);
  const on = base.att.on;
  let i = 0;
  while (i < keys.length - 2 && keys[i + 1].t < t) i++;
  const last = keys.length - 1;
  const clamped = Math.min(keys[last].t, Math.max(keys[0].t, t));
  const times = keys.map((k) => k.t);
  const u = last > 0 ? (clamped - times[i]) / (times[i + 1] - times[i]) : 0;
  const none = { p: [0, 0, 0], q: [0, 0, 0, 1] };
  const cache = new Map();
  const delta = (n, id) => {
    const key = n + id;
    if (!cache.has(key)) cache.set(key, difference(model, keys[n], id));
    return cache.get(key);
  };
  const out = {};
  const solve = (id) => {
    if (out[id]) return out[id];
    const local = inHolder(model, base, id, on);
    let p;
    let q;
    // A held thing differs from the clip only where it was moved in the fist on purpose.
    const grip = holderOf(model, on, id);
    const of = (n) => (grip && !keys[n].slip?.includes(id) ? none : delta(n, id));
    const loose = !grip && model.windows.length && anchorOf(model, on, id) === 'weapon'
      && (model.followers.includes(id) || model.info[id]?.lead);
    // The keys' changes at any moment.
    const between_ = (at, value) => {
      if (last === 0) return value(0);
      let j = 0;
      while (j < keys.length - 2 && times[j + 1] < at) j++;
      const v = Math.min(1, Math.max(0, (at - times[j]) / (times[j + 1] - times[j])));
      // hermite() looks at one key on each side only.
      const from = Math.max(0, j - 1);
      const near = times.slice(from, j + 3);
      return { p: hermite(near.map((x, n) => value(from + n).p), near, j - from, v),
        q: Q(value(j).q).slerp(Q(value(j + 1).q), v).toArray() };
    };
    // When the hand only takes or leaves the gun, it passes through what a switched («only the hand») grip holds there.
    const through = (w) => (w[2] ? between_(w[0], (n) => (keys[n].slip?.includes(id) ? delta(n, id) : none)) : none);
    if (loose) ({ p, q } = throughWindows(model, times, of, clamped, through));
    else ({ p, q } = between_(clamped, of));
    if (grip) p = short(p, slipOf(model, id));
    const changed = { p: V(local.p).add(V(p)).toArray(), q: Q(q).multiply(Q(local.q)).normalize().toArray() };
    const holder = anchorOf(model, on, id);
    out[id] = holder && base.parts[holder] ? toWorld(solve(holder), changed) : changed;
    return out[id];
  };
  Object.keys(base.parts).forEach(solve);
  const pose = { att: base.att, parts: out };
  aim(model, pose, base);
  return pose;
}

// ---------- editing ----------
const angleOf = (q) => 2 * Math.acos(Math.min(1, Math.abs(q.w)));

/** Keeps a hand within its reach and the elbow at the forearm's length. Turning is free: the page only warns. */
export function limit(model, key) {
  const base = original(model, key.t);
  const bends = new Set((model.rig.limbs || []).map((l) => l.bend));
  for (const info of model.rig.parts) {
    const s = key.parts[info.id];
    const move = info.limits?.move;
    if (!s || move === undefined || bends.has(info.id)) continue;
    // A hand on or beside the gun is measured from the gun: moving the gun does not stretch it.
    const gun = model.followers.includes(info.id) && key.parts.weapon;
    const home = gun ? toWorld(key.parts.weapon, toLocal(base.parts.weapon, base.parts[info.id])) : base.parts[info.id];
    const off = V(s.p).sub(V(home.p));
    if (off.length() > move) s.p = off.setLength(move).add(V(home.p)).toArray();
  }
  const posed = { att: key.att, parts: Object.fromEntries(Object.entries(key.parts).map(([id, s]) => [id, { p: [...s.p], q: [...s.q] }])) };
  aim(model, posed, base);
  for (const limb of model.rig.limbs || []) key.parts[limb.bend] = posed.parts[limb.bend];
  seat(model, key);     // after the clamp: the hand may just have been pulled back without what it holds
}

/** What keys near t moved in the fist on purpose: a key made between them keeps it. */
export const slipNear = (model, keys, t) => [...new Set(keys.filter((k) => Math.abs(k.t - t) <= (model.rig.blend ?? 0.2) + 1e-3)
  .flatMap((k) => k.slip || []))];

// How far a change at t reaches on one side (-1, 1): the blend range, but never past a pose shown on the bar. Those poses
// are the human's: editing one must not move another.
function side(model, keys, t, way) {
  const gaps = keys.filter((k) => !k.h && (k.t - t) * way > 1e-6).map((k) => Math.abs(k.t - t));
  return Math.min(model.rig.blend ?? 0.2, ...gaps);
}

/** Hidden keys at both ends of the blend range around t, so that a change at t fades out there and nowhere else.
 *  Not needed on a side where a shown pose comes first: it stays as it is and ends the change. */
export function anchors(model, keys, t) {
  const range = model.rig.blend ?? 0.2;
  if (!range) return;
  const made = [-1, 1].filter((way) => side(model, keys, t, way) >= range - 1e-6).map((way) => t + way * range)
    .filter((x) => x > 0 && x < total(keys) && keys.every((k) => Math.abs(k.t - x) >= 0.045))
    .map((x) => ({ t: Math.round(x * 1000) / 1000, h: true, ...compose(model, keys, Math.round(x * 1000) / 1000) }));
  for (const k of made) {
    const slip = slipNear(model, keys, k.t);
    if (slip.length) k.slip = slip;
  }
  keys.push(...made);
  keys.sort((a, b) => a.t - b.t);
}

const sameTime = (a, b) => Math.abs(a - b) < 1e-6;
const reach = (model) => (model.rig.blend ?? 0.2) - 1e-3;

/** On a pose they add: what the keys were just before, so that removing it can take the whole change back. */
export function noteAdd(model, before, keys, key) {
  key.added = {
    parts: clone(key.parts),
    was: before.find((b) => sameTime(b.t, key.t)) || null,     // it was a hidden blend key
    made: keys.filter((k) => k !== key && !before.some((b) => sameTime(b.t, k.t))).map((k) => k.t),
    around: before.filter((b) => b.h && !sameTime(b.t, key.t) && Math.abs(b.t - key.t) < reach(model))
      .map(({ t, parts, slip }) => ({ t, parts, slip })),
  };
}

/** A pose they change by hand keeps what it has now: removing an added neighbour must not take it back. */
export function ownEdit(model, keys, key) {
  const clear = (t) => Math.abs(t - key.t) >= reach(model);
  for (const k of keys) {
    if (k === key || !k.added) continue;
    k.added.around = k.added.around.filter((a) => clear(a.t));
    k.added.made = k.added.made.filter(clear);
  }
}

/** The keys without the added pose `key`: its fading shares are taken back and the blend keys made for it go. */
export function withdraw(model, keys, key) {
  const { parts, was, made, around } = key.added;
  const had = key.parts;
  key.parts = clone(parts);
  spread(model, keys, key, had);
  for (const old of around) {
    const k = keys.find((x) => x !== key && sameTime(x.t, old.t));
    if (!k) continue;
    k.parts = clone(old.parts);
    if (old.slip) k.slip = [...old.slip];
    else delete k.slip;
  }
  const left = keys.filter((k) => k !== key && !(k.h && made.some((t) => sameTime(t, k.t))));
  if (was) left.push(clone(was));
  return left.sort((a, b) => a.t - b.t);
}

/** Gives the hidden keys around `key` a fading share of the change it just got. Shown poses never move with it. */
export function spread(model, keys, key, was) {
  if (!(model.rig.blend ?? 0.2)) return;
  for (const other of keys) {
    if (other === key || !other.h) continue;
    const x = Math.abs(other.t - key.t) / side(model, keys, key.t, Math.sign(other.t - key.t));
    if (x >= 0.999) continue;
    const w = 1 - x * x * (3 - 2 * x);
    const on = original(model, other.t).att.on;
    const here = original(model, key.t).att.on;
    // In the frame of what each part travels with, so that a turned gun keeps its hand.
    const local = (parts, id, table) => {
      const holder = anchorOf(model, table, id);
      return holder && parts[holder] ? toLocal(parts[holder], parts[id]) : parts[id];
    };
    const depth = (id) => (anchorOf(model, on, id) ? 1 + depth(anchorOf(model, on, id)) : 0);
    const before = Object.fromEntries(Object.keys(other.parts).map((id) => [id, local(other.parts, id, on)]));
    for (const id of Object.keys(other.parts).sort((a, b) => depth(a) - depth(b))) {
      const holder = anchorOf(model, on, id);
      const same = holder === anchorOf(model, here, id);
      const a = same ? local(was, id, here) : was[id];
      const b = same ? local(key.parts, id, here) : key.parts[id];
      const move = V(b.p).sub(V(a.p));
      const turn = Q(b.q).multiply(Q(a.q).invert());
      const moved = move.lengthSq() >= 1e-12 || angleOf(turn) >= 1e-4;
      const s = before[id];
      const next = moved ? { p: V(s.p).addScaledVector(move, w).toArray(),
        q: new THREE.Quaternion().slerp(turn, w).multiply(Q(s.q)).normalize().toArray() } : s;
      other.parts[id] = holder && other.parts[holder] ? toWorld(other.parts[holder], next) : next;
    }
    limit(model, other);
  }
}

// ---------- the drawing ----------
const depth = (o) => (o.parent ? 1 + depth(o.parent) : 0);
const dot = new THREE.SphereGeometry(1, 16, 12);

/** Same shape as buildRig(): {root, groups (the handles), update(parts, t), dispose}. */
export function buildModel(model, glb, ghost) {
  const { root: scene, byName } = instantiate(glb);
  const root = new THREE.Group();
  root.add(scene);
  const order = model.rig.parts.filter((p) => byName[p.node]).sort((a, b) => depth(byName[a.node]) - depth(byName[b.node]));
  for (const name of model.rig.hide || []) if (byName[name]) byName[name].scale.setScalar(0);
  if (ghost) {
    scene.traverse((o) => {
      if (o.material) o.material = new THREE.MeshBasicMaterial({ color: 0x8fd0ff, transparent: true, opacity: 0.22, depthWrite: false,
        polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 4 });     // unchanged surfaces stay untinted
    });
  }
  const groups = {};
  const grabs = {};
  if (!ghost) {
    for (const info of model.rig.parts) {
      if (info.drag === false) continue;
      const g = new THREE.Group();
      const m = new THREE.Mesh(dot, new THREE.MeshBasicMaterial({ color: COLOR[info.color] || 0xffffff, depthTest: false, transparent: true, opacity: 0.85 }));
      m.scale.setScalar(0.008);
      m.renderOrder = 2;
      if (info.finger) m.scale.setScalar(0.006);
      g.add(m);
      root.add(g);
      groups[info.id] = g;
      grabs[info.id] = V(mirrorP(model.reach[info.id] ? [0, 0, model.reach[info.id] - DOT_FROM_HAND] : info.grab || [0, 0, 0]));
    }
  }

  function update(parts, t) {
    const [a, b, u] = between(model, t);
    for (const [name, list] of Object.entries(model.bones)) if (byName[name]) byName[name].quaternion.copy(Q(list[a]).slerp(Q(list[b]), u));
    root.updateMatrixWorld(true);
    // A finger holds one number, its extra curl in degrees, shared between its bones.
    for (const info of model.rig.parts) {
      if (!info.finger || !parts[info.id]) continue;
      const axis = V(mirrorP(info.finger.axis)).negate();     // a mirrored rotation turns about the opposite axis
      info.finger.bones.forEach((name, k) => {
        if (byName[name]) byName[name].quaternion.multiply(new THREE.Quaternion().setFromAxisAngle(axis,
          THREE.MathUtils.degToRad(parts[info.id].p[0] * (info.finger.share?.[k] ?? 1))));
      });
      // Sideways after the bend: the axis goes with the finger, so at any bend it moves aside and never twists.
      const spread = info.finger.spread;
      if (spread && byName[info.finger.bones[0]]) byName[info.finger.bones[0]].quaternion.multiply(new THREE.Quaternion()
        .setFromAxisAngle(V(mirrorP(spread.axis)).negate(), THREE.MathUtils.degToRad(parts[info.id].p[1])));
    }
    root.updateMatrixWorld(true);
    for (const info of order) {
      const s = parts[info.id];
      if (!s) continue;
      const o = byName[info.node];
      const above = o.parent.matrixWorld.clone().invert();
      above.multiply(new THREE.Matrix4().compose(V(s.p), Q(s.q), new THREE.Vector3(1, 1, 1))).decompose(o.position, o.quaternion, new THREE.Vector3());
      o.updateMatrixWorld(true);
    }
    root.updateMatrixWorld(true);
    for (const [id, g] of Object.entries(groups)) {
      const finger = model.info[id].finger;
      const last = finger && byName[finger.bones[finger.bones.length - 1]];
      if (last) g.position.copy(last.localToWorld(V(mirrorP(finger.tip))));
      else g.position.copy(grabs[id]).applyQuaternion(Q(parts[id].q)).add(V(parts[id].p));
    }
    root.updateMatrixWorld(true);
  }

  const dispose = () => root.traverse((o) => { if (o.material) o.material.dispose(); });
  // The meshes of the things that can be grabbed anywhere, not only by the dot (the smallest first).
  const bodies = model.rig.parts.filter((p) => p.lead && byName[p.node]).sort((a, b) => depth(byName[b.node]) - depth(byName[a.node]))
    .map((p) => [p.id, byName[p.node]]);
  return { root, groups, bodies, byName, update, dispose };
}

/** A point given in saved space, local to a part. */
export const localPoint = (p) => mirrorP(p);