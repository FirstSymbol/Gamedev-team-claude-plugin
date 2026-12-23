// Skinned GLB models posed through handles. The task gives the model, the rig description and the dense original clip
// (all numbers in saved space: z forward; the GLB is ordinary glTF space). What the human changes is a layer on top of
// the clip: at each key only the difference from the original is blended, so untouched spans stay exactly the original.
// motion.py repeats compose() for `read`: change both together.
import * as THREE from './vendor/three.module.min.js';
import { V, Q, toLocal, toWorld, total, hermite } from './motion.js';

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
  return { rig, info, frames, bones, reach, length: clip.length, count: Object.values(frames)[0].length, hang: clip.hang || [] };
}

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

function inHolder(pose, id, on) {
  const holder = on[id];
  return holder && pose.parts[holder] ? toLocal(pose.parts[holder], pose.parts[id]) : pose.parts[id];
}
function difference(model, key, id) {
  const base = original(model, key.t);
  const on = base.att.on;
  const a = inHolder(key, id, on);
  const o = inHolder(base, id, on);
  return { p: V(a.p).sub(V(o.p)).toArray(), q: Q(a.q).multiply(Q(o.q).invert()).normalize().toArray() };
}

// The bend handle is the root of the last bone: it keeps its distance to the end and turns to face it.
// The forearm takes its roll from the hand, so that the sleeve turns with the palm.
const SHARE = 0.85;     // less left for the wrist skin to take: it narrows like a sweet wrapper when twisted

// ---------- what a hand holds ----------
// A held thing (a `lead` part that hangs on another) keeps the clip's place in its holder, whatever is done to the arm.
// Only a key that names it in `slip` (moved on purpose in the fist) may differ, and by no more than SLIP.
export const SLIP = 0.015;
const holderOf = (model, on, id) => (model.info[id]?.lead && on[id] && model.frames[on[id]] ? on[id] : null);
const short = (p) => { const v = V(p); return (v.length() > SLIP ? v.setLength(SLIP) : v).toArray(); };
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
      if (off.length() > SLIP) key.parts[id] = toWorld(holder, { p: V(own.p).add(off.setLength(SLIP)).toArray(), q: now.q });
    } else {
      if (off.length() > 0.0005 || Q(now.q).normalize().angleTo(Q(own.q).normalize()) > 0.00175) moved++;
      key.parts[id] = toWorld(holder, own);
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
  const cache = new Map();
  const delta = (n, id) => {
    const key = n + id;
    if (!cache.has(key)) cache.set(key, difference(model, keys[n], id));
    return cache.get(key);
  };
  const out = {};
  const solve = (id) => {
    if (out[id]) return out[id];
    const local = inHolder(base, id, on);
    let p;
    let q;
    // A held thing differs from the clip only where it was moved in the fist on purpose.
    const grip = holderOf(model, on, id);
    const of = (n) => (grip && !keys[n].slip?.includes(id) ? { p: [0, 0, 0], q: [0, 0, 0, 1] } : delta(n, id));
    if (last === 0) ({ p, q } = of(0));
    else {
      // hermite() looks at one key on each side only.
      const from = Math.max(0, i - 1);
      const near = times.slice(from, i + 3);
      const values = near.map((x, n) => of(from + n).p);
      p = hermite(values, near, i - from, u);
      q = Q(of(i).q).slerp(Q(of(i + 1).q), u).toArray();
    }
    if (grip) p = short(p);
    const changed = { p: V(local.p).add(V(p)).toArray(), q: Q(q).multiply(Q(local.q)).normalize().toArray() };
    const holder = on[id];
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
    const home = base.parts[info.id];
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

/** Keys at both ends of the blend range around t, so that a change at t fades out there and nowhere else. */
export function anchors(model, keys, t) {
  const range = model.rig.blend ?? 0.2;
  if (!range) return;
  const made = [t - range, t + range]
    .filter((x) => x > 0 && x < total(keys) && keys.every((k) => Math.abs(k.t - x) >= 0.045))
    .map((x) => ({ t: Math.round(x * 1000) / 1000, h: true, ...compose(model, keys, Math.round(x * 1000) / 1000) }));
  for (const k of made) {
    const slip = slipNear(model, keys, k.t);
    if (slip.length) k.slip = slip;
  }
  keys.push(...made);
  keys.sort((a, b) => a.t - b.t);
}

/** Gives the keys around `key` a fading share of the change it just got. */
export function spread(model, keys, key, was) {
  const range = model.rig.blend ?? 0.2;
  if (!range) return;
  for (const other of keys) {
    const x = Math.abs(other.t - key.t) / range;
    if (other === key || x >= 0.999) continue;
    const w = 1 - x * x * (3 - 2 * x);
    for (const [id, s] of Object.entries(other.parts)) {
      const move = V(key.parts[id].p).sub(V(was[id].p));
      const turn = Q(key.parts[id].q).multiply(Q(was[id].q).invert());
      if (move.lengthSq() < 1e-12 && angleOf(turn) < 1e-4) continue;
      s.p = V(s.p).addScaledVector(move, w).toArray();
      s.q = new THREE.Quaternion().slerp(turn, w).multiply(Q(s.q)).normalize().toArray();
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
    for (const info of order) {
      const s = parts[info.id];
      if (!s) continue;
      const o = byName[info.node];
      const above = o.parent.matrixWorld.clone().invert();
      above.multiply(new THREE.Matrix4().compose(V(s.p), Q(s.q), new THREE.Vector3(1, 1, 1))).decompose(o.position, o.quaternion, new THREE.Vector3());
      o.updateMatrixWorld(true);
    }
    for (const [id, g] of Object.entries(groups)) g.position.copy(grabs[id]).applyQuaternion(Q(parts[id].q)).add(V(parts[id].p));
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