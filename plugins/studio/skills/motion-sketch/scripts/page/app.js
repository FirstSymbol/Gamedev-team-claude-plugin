import * as THREE from './vendor/three.module.min.js';
import { V, Q, clone, EPS, SPEEDS, BODY, sample as curve, keyAt, total, part, parentOf, toLocal, toWorld,
  exportMotion, exportKeys, importKeys, importMotion, valid, validKeys } from './motion.js';
import { loadGlb, prepare, compose, original as clipAt, strain, limit, anchors, spread as share, buildModel, localPoint, DOT_FROM_HAND, seat, slipNear, holderOf, anchorOf, fixedAt } from './model.js';
import { BUILTIN, supportGrip, magSeat, palmSeat } from './examples.js';
import { buildRig } from './rigs.js';
import { openStore } from './store.js';

const $ = (id) => document.getElementById(id);
const TIPS = { long: [0, 0.055, -0.52], short: [0, 0.045, -0.14], blade: [0, 0.004, -0.26] };
const VIEWS = { side: [Math.PI / 2, 0.08], front: [Math.PI, 0.08], top: [Math.PI / 2, 1.5], angle: [2.4, 0.3] };
const COLORS = ['#d9a441', '#6c8fb5', '#7fae72', '#b5728f', '#9b8fd0'];

// ---------- texts ----------
let T = {};
const t = (key) => T[key] ?? key;

async function readJson(url) {
  try {
    const r = await fetch(url, { cache: 'no-store' });
    return r.ok ? await r.json() : null;
  } catch (error) {
    return null;
  }
}
const safePath = (p) => typeof p === 'string' && /^[\w./-]+$/.test(p) && !p.includes('..');

// ---------- state ----------
let tasks = [];          // [{id, title}] prepared by the agent
let project = {};
let task = null;         // the scene file of the chosen task
let motion = null;       // what the human is shaping
let original = null;     // as the task gave it
let history = [];
let time = 0;
let selected = null;
let playing = false;
let showBefore = false;
let slow = false;
let loop = true;
let drawing = false;
let clipboard = null;
let shown = null;        // the pose on screen
let ready = false;       // the human pressed Done and changed nothing since

let store = null;
let readId = null;       // the document that was read; nothing else may be written
let savedText = null;
let saving = false;
let problem = '';        // '', 'load', 'nodb', 'offline', 'conflict'

const snapshot = () => JSON.stringify({ motion, ready });
const docText = () => JSON.stringify([exportMotion(motion), ready]);
const current = () => (showBefore ? original : motion);
let model = null;        // the task's GLB rig and clip, when it has one
const sample = (keys, at) => (model ? compose(model, keys, at) : curve(keys, at));
const info = (id) => (model && model.info[id]) || {};
const draftKey = () => 'motion-draft:' + task.id;

// The three wrist rings of a model hand: their size on screen never changes.
const RINGS = [{ id: 'twist', color: 0xffd23f, px: 72 }, { id: 'flex', color: 0x3ddc84, px: 98 }, { id: 'side', color: 0xff62c8, px: 124 }];
let rings = [];          // as drawn: {id, px, points (screen)}
let side = false;        // a first-person task looked at from aside
let knifeOnly = false;   // the rings turn the knife in the fist, not the hand
let lastTurn = null;     // the part the rings or sliders turned last

// ---------- three ----------
const stage = $('stage');
const renderer = new THREE.WebGLRenderer({ canvas: $('canvas'), alpha: true, antialias: true });
const scene = new THREE.Scene();
const behind = new THREE.Scene();     // the see-through original, drawn before the edited model
const camera = new THREE.PerspectiveCamera(55, 16 / 9, 0.01, 50);
const sun = new THREE.DirectionalLight(0xfff2e2, 2.2);
sun.position.set(-1, 2, 1.5);
scene.add(sun, new THREE.HemisphereLight(0xcfe0ff, 0x3a3430, 1.6));
const floor = new THREE.GridHelper(6, 24, 0x6a7682, 0x333c45);
scene.add(floor);
let rig = null;
let ghost = null;
const overlay = new THREE.Group();   // path, dots, ring: always on top
scene.add(overlay);

const orbit = { yaw: Math.PI / 2, pitch: 0.12, radius: 3.6, target: new THREE.Vector3() };
const isEye = () => motion.scene === 'eye';
const eyeView = () => isEye() && !side;

function setCamera() {
  if (eyeView()) {
    camera.fov = 55;
    camera.position.set(0, 0, 0);
    camera.rotation.set(0, 0, 0);
  } else {
    camera.fov = 40;
    const c = Math.cos(orbit.pitch);
    camera.position.set(Math.sin(orbit.yaw) * c, Math.sin(orbit.pitch), Math.cos(orbit.yaw) * c).multiplyScalar(orbit.radius).add(orbit.target);
    camera.lookAt(orbit.target);
  }
  camera.updateProjectionMatrix();
  camera.updateMatrixWorld(true);
}

function rebuild() {
  for (const r of [rig, ghost]) if (r) { r.root.removeFromParent(); r.dispose(); }
  rig = model ? buildModel(model, model.glb, false) : buildRig(current(), false);
  ghost = model ? buildModel(model, model.glb, true) : buildRig(current(), true);
  (model ? behind : scene).add(ghost.root);
  scene.add(rig.root);
  floor.visible = !isEye() && !still();
  $('bg').hidden = !(eyeView() && $('bg').getAttribute('src'));
  layout();
}

function layout() {
  if (!motion) return;
  const box = $('view').getBoundingClientRect();
  let w = Math.floor(box.width);
  let h = Math.floor(box.height);
  if (eyeView()) {
    w = Math.floor(Math.min(box.width, box.height * 16 / 9));
    h = Math.round(w * 9 / 16);
  }
  if (w < 10 || h < 10) return;
  stage.style.width = w + 'px';
  stage.style.height = h + 'px';
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  draw();
}

const onTop = (color, opacity = 1) => new THREE.MeshBasicMaterial({ color, depthTest: false, transparent: true, opacity });
const dotGeo = new THREE.SphereGeometry(1, 12, 8);
const coneGeo = new THREE.ConeGeometry(0.5, 1.4, 10);
// The turn knob: a small ring beside the chosen part, joined to it by a line.
const knob = new THREE.Mesh(new THREE.TorusGeometry(1, 0.26, 8, 24, Math.PI * 1.6), onTop(0xffffff, 0.95));
const stem = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0xffffff, depthTest: false, transparent: true, opacity: 0.5 }));
const mark = new THREE.Mesh(dotGeo, onTop(0xffd36a));
let dots = [];
let pathLine = null;

// World size of one screen pixel at a point.
function pixel(point) {
  const depth = Math.max(0.05, -point.clone().applyMatrix4(camera.matrixWorldInverse).z);
  return 2 * depth * Math.tan(camera.fov * Math.PI / 360) / Math.max(1, stage.clientHeight);
}
// The path follows the muzzle or blade point when the chosen hand holds the weapon.
function pathSource() {
  const att = sample(current().keys, time).att;
  if (model) return Object.keys(model.info).find((id) => model.info[id].tip && parentOf(att, id) === selected) || selected;
  return isEye() && motion.weapon !== 'none' && parentOf(att, 'weapon') === selected ? 'weapon' : selected;
}
function tipAt(pose, source) {
  const s = pose.parts[source];
  const offset = model ? localPoint(info(source).tip || info(source).grab || [0, 0, 0])
    : (source === 'weapon' && TIPS[motion.weapon]) || [0, 0, 0];
  return V(offset).applyQuaternion(Q(s.q)).add(V(s.p));
}

// The hand the rings belong to and the part they turn.
function ringTarget() {
  if (!model || !selected || !shown) return null;
  const att = sample(current().keys, time).att;
  const limb = (model.rig.limbs || []).find((l) => l.end === selected || l.bend === selected || l.end === parentOf(att, selected));
  if (!limb) return null;
  const child = Object.keys(model.info).find((id) => model.info[id].tip && parentOf(att, id) === limb.end);
  // A hand on the weapon: the rings turn the weapon with both hands, or the hand alone under the switch.
  const grip = !child && onGun(att, limb.end);
  const part = grip ? (knifeOnly ? limb.end : att.on.weapon || limb.end) : knifeOnly && child ? child : limb.end;
  return { limb, child, grip, part };
}
// Along the forearm, and the two ways a wrist bends; all turn about the hand.
function ringAxes(parts, limb) {
  const hand = parts[limb.end];
  const twist = V(hand.p).sub(V(parts[limb.bend].p)).normalize();
  const flex = new THREE.Vector3(0, 1, 0).applyQuaternion(Q(hand.q));
  flex.addScaledVector(twist, -flex.dot(twist)).normalize();
  return { twist, flex, side: new THREE.Vector3().crossVectors(twist, flex).normalize() };
}
function turnAbout(id, degrees) {
  const target = ringTarget();
  if (!target || showBefore || !degrees) return;
  const k = editKey();
  const axis = ringAxes(k.parts, target.limb)[id];
  const q = new THREE.Quaternion().setFromAxisAngle(axis, THREE.MathUtils.degToRad(degrees));
  const next = { q: q.clone().multiply(Q(k.parts[target.part].q)).normalize().toArray() };
  // Turning the weapon by the hand on it: about that hand.
  if (target.part !== target.limb.end && target.grip) {
    const pivot = V(k.parts[target.limb.end].p);
    next.p = V(k.parts[target.part].p).sub(pivot).applyQuaternion(q).add(pivot).toArray();
  }
  place(k, target.part, next);
  lastTurn = target.grip && !knifeOnly ? null : target.part;
  changed();
}
// The turn of this pose (against the clip) given to every pose of the clip.
function applyToAll() {
  const name = lastTurn;
  if (!name) return;
  edit(() => {
    const k = editKey();
    const holder = clipAt(model, k.t).att.on[name];
    const local = (parts) => (holder ? Q(parts[holder].q).invert().multiply(Q(parts[name].q)) : Q(parts[name].q));
    const turn = local(clipAt(model, k.t).parts).invert().multiply(local(k.parts));
    for (const other of motion.keys) {
      if (other === k || (!knifeOnly && holderOf(model, other.att.on, name))) continue;
      const want = local(clipAt(model, other.t).parts).multiply(turn);
      const q = holder ? Q(other.parts[holder].q).multiply(want) : want;
      place(other, name, { q: q.normalize().toArray() }, true);
    }
    lastTurn = null;
  });
}

let angleShown = null;   // {text, x, y, warn}
function showAngle() {
  const el = $('angle');
  el.hidden = !angleShown;
  if (!angleShown) return;
  el.textContent = angleShown.text;
  el.classList.toggle('warn', angleShown.warn);
  el.style.left = angleShown.x + 'px';
  el.style.top = angleShown.y + 'px';
}
function strained(limb) {
  const s = strain(model, shown, time, limb);
  return s.wrist > 75 || s.elbow > 60;
}

function drawRings(target) {
  const centre = V(shown.parts[target.limb.end].p);
  // A hand near or past the edge (fetching a magazine): its rings move inside, where they can be reached.
  if (eyeView()) pullIn(centre, 110, 130);
  const axes = ringAxes(shown.parts, target.limb);
  const warn = strained(target.limb);
  for (const ring of RINGS) {
    const unit = pixel(centre);
    const torus = new THREE.Mesh(new THREE.TorusGeometry(ring.px * unit, 2.6 * unit, 6, 96), onTop(warn ? 0xff4040 : ring.color, 0.92));
    torus.position.copy(centre);
    torus.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), axes[ring.id]);
    torus.renderOrder = 3;
    overlay.add(torus);
    dots.push(torus);
    const points = [];
    for (let i = 0; i < 96; i++) {
      const a = i / 96 * Math.PI * 2;
      points.push(screen(new THREE.Vector3(Math.cos(a), Math.sin(a), 0).multiplyScalar(ring.px * unit).applyQuaternion(torus.quaternion).add(centre)));
    }
    rings.push({ ...ring, points, centre: screen(centre) });
  }
}
// The ring under the pointer and the screen direction that turns it forward there (works edge-on too).
function ringAt(pointer) {
  let best = null;
  for (const ring of rings) {
    if (Math.hypot(pointer.x - ring.centre.x, pointer.y - ring.centre.y) < 40) continue;   // there the hand is moved
    ring.points.forEach((p, i) => {
      const d = Math.hypot(p.x - pointer.x, p.y - pointer.y);
      if (d <= 14 && (!best || d < best.d)) best = { d, ring, i };
    });
  }
  if (!best) return null;
  for (let step = 2; step <= 24; step += 2) {
    const a = best.ring.points[(best.i + 96 - step) % 96];
    const b = best.ring.points[(best.i + step) % 96];
    const length = Math.hypot(b.x - a.x, b.y - a.y);
    if (length > 6) return { kind: 'ring3', ring: best.ring, tx: (b.x - a.x) / length, ty: (b.y - a.y) / length };
  }
  return null;
}

function drawPath() {
  for (const d of dots) if (d.geometry !== dotGeo && d.geometry !== coneGeo) d.geometry.dispose();
  rings = [];
  overlay.clear();
  if (pathLine) { pathLine.geometry.dispose(); pathLine.material.dispose(); pathLine = null; }
  for (const c of dots) c.material.dispose();
  dots = [];
  if (!selected || !shown.parts[selected]) return;
  if (still() && info(selected).finger) return;
  const keys = current().keys;
  const source = pathSource();
  const end = total(keys);
  const points = [];
  for (let i = 0; i <= 90; i++) points.push(tipAt(sample(keys, end * i / 90), source));
  if (!still() && points.some((p) => p.distanceTo(points[0]) > 0.005)) {
    pathLine = new THREE.Line(new THREE.BufferGeometry().setFromPoints(points), new THREE.LineBasicMaterial({ color: 0xffd36a, depthTest: false, transparent: true }));
    overlay.add(pathLine);
    for (const i of [15, 40, 65, 88]) {
      const d = points[i + 2].clone().sub(points[i - 2]);
      if (d.length() < 0.004) continue;
      const cone = new THREE.Mesh(coneGeo, onTop(0xffd36a));
      cone.position.copy(points[i]);
      cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize());
      cone.scale.setScalar(pixel(points[i]) * 11);
      overlay.add(cone);
      dots.push(cone);
    }
  }
  if (playing) return;
  const addDot = (at, key, color, size) => {
    const m = new THREE.Mesh(dotGeo, onTop(color));
    m.position.copy(at);
    m.scale.setScalar(pixel(at) * size);
    m.userData = { time: key };
    overlay.add(m);
    dots.push(m);
  };
  const posed = still() ? [] : keys.filter((k) => !k.h);
  posed.forEach((k, i) => {
    addDot(tipAt(sample(keys, k.t), source), k.t, Math.abs(k.t - time) < EPS ? 0xffffff : 0xffa53a, 6);
    const next = posed[i + 1];
    if (next) {
      const mid = (k.t + next.t) / 2;
      const at = tipAt(sample(keys, mid), source);
      if (at.distanceTo(tipAt(sample(keys, k.t), source)) > pixel(at) * 24) addDot(at, mid, 0x8fd0ff, 4);
    }
  });
  const centre = model && rig.groups[selected] ? rig.groups[selected].position.clone() : V(shown.parts[selected].p);
  const target = ringTarget();
  if (target && !showBefore) drawRings(target);
  if (!model && rotatable(selected) && !showBefore) {
    const c = screen(centre);
    // Up and to the left of the part; to the other side near an edge.
    const dx = c.x > 110 ? -64 : 64;
    const dy = c.y > 110 ? 64 : -64;
    knob.position.copy(centre)
      .addScaledVector(new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion), dx * pixel(centre))
      .addScaledVector(new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion), dy * pixel(centre));
    knob.quaternion.copy(camera.quaternion);
    knob.scale.setScalar(pixel(knob.position) * 13);
    stem.geometry.setFromPoints([centre, knob.position]);
    overlay.add(stem, knob);
  }
  mark.position.copy(centre);
  mark.scale.setScalar(pixel(centre) * 4);
  overlay.add(mark);
}

let queued = false;
function draw() {
  if (queued) return;
  queued = true;
  requestAnimationFrame(render);
}
function render() {
  queued = false;
  if (!motion || !rig) return;
  setCamera();
  const keys = current().keys;
  shown = sample(keys, time);
  rig.update(shown.parts, time);
  if (model) {
    // The ghost is the game's own animation at the same moment.
    const own = sample(original.keys, time).parts;
    ghost.root.visible = !showBefore && !playing && Object.entries(own).some(([id, s]) => V(s.p).distanceTo(V(shown.parts[id].p)) > 0.002
      || Q(s.q).angleTo(Q(shown.parts[id].q)) > 0.02);
    if (ghost.root.visible) ghost.update(own, time);
  } else {
    const before = [...keys].reverse().find((k) => k.t < time - EPS);
    ghost.root.visible = !!before && !playing;
    if (before) ghost.update(before.parts);
  }
  const outside = model && eyeView() ? keepInFrame() : [];
  drawPath();
  for (const o of outside) edgeArrow(o);
  renderer.autoClear = false;
  renderer.clear();
  // The original first, the edited model over it: it shows only where the model does not cover it.
  renderer.render(behind, camera);
  renderer.clearDepth();
  renderer.render(scene, camera);
  syncTime();
}

// From the eyes a handle can be outside the picture (the elbows, below): it waits at the edge, where it can be grabbed.
function keepInFrame() {
  const made = [];
  for (const g of Object.values(rig.groups)) {
    const dot_ = g.children[0];
    dot_.userData.size ??= dot_.scale.x;
    const way = pullIn(g.position, 30, 75);     // clear of the hint line at the bottom
    dot_.scale.setScalar(way ? pixel(g.position) * 10 : dot_.userData.size);
    if (way) made.push({ at: g.position.clone(), way });
  }
  return made;
}
// Moves a point of the first-person view (camera space) inside the frame, the given pixels from its edges.
// Returns the screen direction towards where it really is, or null when it was inside already.
function pullIn(point, marginX, marginY) {
  const tan = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const depth = -point.z > 0.12 ? -point.z : 0.4;
  const n = { x: point.x / (depth * tan * camera.aspect), y: point.y / (depth * tan) };
  const over = Math.max(Math.abs(n.x) / (1 - 2 * marginX / stage.clientWidth), Math.abs(n.y) / (1 - 2 * marginY / stage.clientHeight));
  if (over <= 1 && -point.z > 0.12) return null;
  const s = Math.max(1, over);
  point.set(n.x / s * depth * tan * camera.aspect, n.y / s * depth * tan, -depth);
  return new THREE.Vector3(n.x * camera.aspect, n.y, 0).normalize();
}
function edgeArrow({ at, way }) {
  const cone = new THREE.Mesh(coneGeo, onTop(0xffffff));
  const unit = pixel(at);
  cone.position.copy(at).addScaledVector(way, 20 * unit);
  cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), way);
  cone.scale.setScalar(14 * unit);
  cone.renderOrder = 3;
  overlay.add(cone);
  dots.push(cone);
}

// ---------- editing ----------
const still = () => !!(model && model.rig.still);     // one pose: no time
const rotatable = (p) => (model ? info(p).turn !== false && info(p).drag !== false : !/^(elbow|knee)/.test(p));
const movable = (p) => (!task.move || task.move.includes(p)) && info(p).drag !== false;
const partIds = () => Object.keys(motion.keys[0].parts);

function remember() {
  const text = snapshot();
  if (history[history.length - 1] !== text) history.push(text);
  if (history.length > 80) history.shift();
}

// The pose at the current time; made from the curve when there is none yet.
function editKey() {
  let i = keyAt(motion.keys, time);
  if (model) {
    if (i >= 0) delete motion.keys[i].h;
    anchors(model, motion.keys, i < 0 ? Math.round(time * 100) / 100 : motion.keys[i].t);
    i = keyAt(motion.keys, time);
  }
  if (i < 0) {
    const pose = sample(motion.keys, time);
    const k = { t: Math.round(time * 100) / 100, att: pose.att, parts: pose.parts };
    const slip = model ? slipNear(model, motion.keys, k.t) : [];
    if (slip.length) k.slip = slip;
    motion.keys.push(k);
    motion.keys.sort((a, b) => a.t - b.t);
    i = motion.keys.indexOf(k);
  }
  time = motion.keys[i].t;
  return motion.keys[i];
}

function changed() {
  if (still()) for (const k of motion.keys.slice(1)) k.parts = clone(motion.keys[0].parts);
  // Whatever the edit was, what a hand holds stays in it.
  if (model) for (const k of motion.keys) seat(model, k);
  repaired = 0;
  ready = false;
  storeDraft();
  autosave();
  refresh();
}

// Put one part of a pose at a new place; whatever hangs on it goes along.
function place(k, name, next, quiet) {
  const parts = k.parts;
  const was = model ? clone(parts) : null;
  const locals = {};
  for (const child of Object.keys(parts)) {
    const parent = model ? anchorOf(model, k.att.on, child) : parentOf(k.att, child);
    if (parent && parts[parent]) locals[child] = toLocal(parts[parent], parts[child]);
  }
  const old = parts[name];
  parts[name] = { ...old, ...next };
  // Moving a held thing itself (the «only the knife» mode) is the one change of its place that is kept.
  if (model && holderOf(model, k.att.on, name)) k.slip = [...new Set([...(k.slip || []), name])];
  if (motion.scene === 'body') follow(parts, name, old);
  const settle = () => {
    const done = new Set([name]);
    const one = (child) => {
      if (done.has(child)) return;
      done.add(child);
      const parent = model ? anchorOf(model, k.att.on, child) : parentOf(k.att, child);
      if (!parent || !locals[child]) return;
      one(parent);
      parts[child] = toWorld(parts[parent], locals[child]);
    };
    Object.keys(locals).forEach(one);
  };
  settle();
  if (model) {
    // A limit may pull a holder back; what hangs on it must come along, then the elbows follow again.
    limit(model, k);
    settle();
    limit(model, k);
    if (!quiet && motion.keys.includes(k)) share(model, motion.keys, k, was);
  }
}

// The figure: hips carry the body, the chest carries head and arms, the floor stops everything.
function follow(parts, name, old) {
  const now = parts[name];
  if (/^(foot|hand|pelvis|head)/.test(name) && now.p[1] < 0.04) now.p = [now.p[0], 0.04, now.p[2]];
  if (name.startsWith('foot') && motion.pins[name]) now.p = [now.p[0], 0.05, now.p[2]];
  const carry = (names, from, to, turn) => {
    for (const n of names) {
      const s = parts[n];
      if (!s || motion.pins[n]) continue;
      s.p = V(s.p).sub(from).applyQuaternion(turn).add(to).toArray();
      s.q = turn.clone().multiply(Q(s.q)).toArray();
    }
  };
  const upper = ['head', 'handR', 'handL', 'elbowR', 'elbowL'];
  const turn = Q(now.q).multiply(Q(old.q).invert());
  if (name === 'pelvis') {
    carry(['footR', 'footL'], V(old.p), V(now.p), new THREE.Quaternion());
    carry(['chest', ...upper, 'kneeR', 'kneeL'], V(old.p), V(now.p), turn);
  } else if (name === 'chest') {
    const from = V(old.p).sub(V(parts.pelvis.p)).normalize();
    const to = V(now.p).sub(V(parts.pelvis.p)).normalize();
    const bend = new THREE.Quaternion().setFromUnitVectors(from, to);
    now.p = to.multiplyScalar(BODY.spine).add(V(parts.pelvis.p)).toArray();
    now.q = bend.clone().multiply(Q(now.q)).toArray();
    carry(upper, V(old.p), V(now.p), bend.multiply(turn));
  } else if (name === 'head') {
    now.p = V(now.p).sub(V(parts.chest.p)).setLength(BODY.neck).add(V(parts.chest.p)).toArray();
  }
}

// What is held is moved by what holds it: a magazine by its hand, the weapon (and the hand on it) by the right hand.
// The switch «only ...» moves the knife, or the hand on the weapon, by itself.
const handle = (k, name) => {
  if (!model) return (name === 'weapon' && parentOf(k.att, name)) || name;
  if (knifeOnly && (info(name).tip || model.followers.includes(name))) return name;
  const up = holderOf(model, k.att.on, name);
  return up ? handle(k, up) : name;
};
const onGun = (att, id) => !!model && model.followers.includes(id) && att.on[id] === 'weapon';

function moveBy(delta) {
  if (info(selected).finger) return;
  const k = editKey();
  const name = handle(k, selected);
  place(k, name, { p: V(k.parts[name].p).add(delta).toArray() });
  changed();
}
function turnBy(turn) {
  if (!rotatable(selected)) return;
  const k = editKey();
  const name = handle(k, selected);
  place(k, name, { q: turn.clone().multiply(Q(k.parts[name].q)).toArray() });
  changed();
}

function setAttach(kind, value) {
  edit(() => {
    const k = editKey();
    k.att = { ...k.att, [kind]: value };
    const parts = k.parts;
    if (kind === 'weapon') {
      if (value === 'RL') { parts.weapon = { ...parts.handR }; parts.handL = toWorld(parts.weapon, supportGrip(motion.weapon)); }
      else if (value === 'R' || value === 'L') parts.weapon = { ...parts['hand' + value] };
      if (parts.mag && parentOf(k.att, 'mag') === 'weapon') parts.mag = toWorld(parts.weapon, magSeat(motion.weapon));
    } else if (value === 'W') parts.mag = toWorld(parts.weapon, magSeat(motion.weapon));
    else if (value !== 'none') parts.mag = toWorld(parts['hand' + value], palmSeat(value));
  });
}

// Every change from a button: leave "before" and playback, remember for Undo, save.
function edit(change) {
  look();
  remember();
  change();
  changed();
}
function look() {
  stop();
  if (showBefore) { showBefore = false; rebuild(); }
}

// ---------- pointer ----------
const ray = new THREE.Raycaster();
const pointers = new Map();
let drag = null;
let stroke = [];
const ink = $('ink');

function screen(point) {
  const p = point.clone().project(camera);
  return { x: (p.x + 1) / 2 * stage.clientWidth, y: (1 - p.y) / 2 * stage.clientHeight };
}
function at_(e) {
  const box = stage.getBoundingClientRect();
  return { x: e.clientX - box.left, y: e.clientY - box.top };
}
function cast(at) {
  ray.setFromCamera(new THREE.Vector2(at.x / stage.clientWidth * 2 - 1, 1 - at.y / stage.clientHeight * 2), camera);
}
// The point under the pointer on the plane through `through` that faces the camera.
function onPlane(at, through) {
  cast(at);
  const normal = camera.getWorldDirection(new THREE.Vector3());
  return ray.ray.intersectPlane(new THREE.Plane().setFromNormalAndCoplanarPoint(normal, through), new THREE.Vector3());
}
const near = (at, point, pixels) => {
  const s = screen(point);
  return Math.hypot(s.x - at.x, s.y - at.y) <= pixels;
};

function hit(at, finger) {
  const reach = finger ? 24 : 13;
  if (model) {
    // Models are pulled by their dots only: the nearest one within reach wins.
    const away = (g) => { const s = screen(g.position); return Math.hypot(s.x - at.x, s.y - at.y); };
    if (knob.parent && near(at, knob.position, finger ? 30 : 22)) return { kind: 'ring', centre: screen(mark.position) };
    const found = Object.entries(rig.groups).filter(([n]) => movable(n)).sort((a, b) => away(a[1]) - away(b[1]))[0];
    // Right on a dot: move. On a ring: turn. Near a dot: move.
    if (found && away(found[1]) <= (finger ? 24 : 16)) return { kind: 'part', name: found[0] };
    const onRing = ringAt(at);
    if (onRing) return onRing;
    // The knife (or magazine) itself, anywhere on it.
    for (const [ox, oy] of [[0, 0], [7, 0], [-7, 0], [0, 7], [0, -7]]) {
      cast({ x: at.x + ox, y: at.y + oy });
      const body = rig.bodies.find(([id, node]) => movable(id) && ray.intersectObject(node, true).length);
      if (body) return { kind: 'part', name: body[0] };
    }
    if (found && away(found[1]) <= (finger ? 50 : 38)) return { kind: 'part', name: found[0] };
    const step = dots.find((d) => d.userData.time !== undefined && near(at, d.position, reach));
    return step ? { kind: 'dot', dot: step } : null;
  }
  const joint = Object.keys(rig.groups).find((n) => /^(elbow|knee)/.test(n) && movable(n) && near(at, rig.groups[n].position, reach));
  if (joint) return { kind: 'part', name: joint };
  const dot = dots.find((d) => d.userData.time !== undefined && near(at, d.position, reach));
  if (dot) return { kind: 'dot', dot };
  if (knob.parent && near(at, knob.position, finger ? 30 : 22)) return { kind: 'ring', centre: screen(mark.position) };
  cast(at);
  const found = ray.intersectObject(rig.root, true).find((h) => h.object.userData.part && movable(h.object.userData.part));
  if (found) return { kind: 'part', name: found.object.userData.part };
  const close = Object.entries(rig.groups).find(([n, g]) => g.visible && movable(n) && near(at, g.position, reach));
  return close ? { kind: 'part', name: close[0] } : null;
}

const spread = () => {
  const [a, b] = [...pointers.values()];
  return Math.hypot(a.x - b.x, a.y - b.y);
};

stage.addEventListener('pointerdown', (e) => {
  if (e.button > 0 || !motion) return;
  e.preventDefault();
  stage.setPointerCapture(e.pointerId);
  const at = at_(e);
  pointers.set(e.pointerId, at);
  if (pointers.size === 2) { drag = { kind: 'pinch', d: spread() }; return; }
  stop();
  if (drawing) {
    stroke = [{ ...at, ms: performance.now() }];
    drag = { kind: 'stroke' };
    return;
  }
  const h = hit(at, e.pointerType !== 'mouse');
  if (!h) { drag = eyeView() ? null : { kind: 'orbit' }; return; }
  if (showBefore) look();
  remember();
  if (h.kind === 'ring') {
    drag = { kind: 'ring', centre: h.centre, angle: Math.atan2(at.y - h.centre.y, at.x - h.centre.x) };
    return;
  }
  if (h.kind === 'ring3') {
    drag = { kind: 'ring3', id: h.ring.id, px: h.ring.px, tx: h.tx, ty: h.ty, total: 0 };
    return;
  }
  if (h.kind === 'part' && info(h.name).finger) {
    selected = h.name;
    const tip = screen(rig.groups[h.name].position);
    drag = { kind: 'curl', id: h.name, off: { x: tip.x - at.x, y: tip.y - at.y } };
  } else if (h.kind === 'dot') {
    time = h.dot.userData.time;
    drag = { kind: 'move', source: pathSource(), through: h.dot.position.clone() };
  } else {
    selected = h.name;
    const pose = sample(motion.keys, time);
    drag = { kind: 'move', through: model || /^(elbow|knee)/.test(h.name) ? rig.groups[h.name].position.clone() : V(pose.parts[h.name].p) };
  }
  if (drag.kind === 'move') drag.last = onPlane(at, drag.through);
  refresh();
});

stage.addEventListener('pointermove', (e) => {
  const was = pointers.get(e.pointerId);
  if (!was || !drag) return;
  const at = at_(e);
  pointers.set(e.pointerId, at);
  if (drag.kind === 'pinch' && pointers.size === 2) {
    const d = spread();
    if (drag.d > 0 && d > 0) zoom(drag.d / d);
    drag.d = d;
  } else if (drag.kind === 'orbit') {
    orbit.yaw -= (at.x - was.x) * 0.008;
    orbit.pitch = Math.min(1.5, Math.max(-0.2, orbit.pitch + (at.y - was.y) * 0.006));
    draw();
  } else if (drag.kind === 'ring3') {
    const degrees = THREE.MathUtils.radToDeg(((at.x - was.x) * drag.tx + (at.y - was.y) * drag.ty) / drag.px);
    drag.total += degrees;
    turnAbout(drag.id, degrees);
    const target = ringTarget();
    shown = sample(motion.keys, time);
    angleShown = { text: `${t('ring_' + drag.id)}: ${drag.total > 0 ? '+' : ''}${Math.round(drag.total)}°`,
      x: at.x + 18, y: at.y - 36, warn: !!target && strained(target.limb) };
    showAngle();
    dismissHint();
  } else if (drag.kind === 'ring') {
    const angle = Math.atan2(at.y - drag.centre.y, at.x - drag.centre.x);
    turnBy(new THREE.Quaternion().setFromAxisAngle(camera.getWorldDirection(new THREE.Vector3()), angle - drag.angle));
    drag.angle = angle;
  } else if (drag.kind === 'curl') {
    curl(drag.id, { x: at.x + drag.off.x, y: at.y + drag.off.y });
    dismissHint();
  } else if (drag.kind === 'move') {
    const now = onPlane(at, drag.through);
    if (!now || !drag.last || now.distanceTo(drag.last) < 1e-5) return;
    const delta = now.clone().sub(drag.last);
    drag.last = now;
    // The elbow goes farther than its dot, so that the dot stays under the pointer.
    if (!drag.source && model && model.reach[selected]) delta.multiplyScalar(model.reach[selected] / DOT_FROM_HAND);
    if (drag.source) {
      // A dot on the path: move whatever carries the drawn point, at that moment.
      const k = editKey();
      const name = handle(k, drag.source);
      place(k, name, { p: V(k.parts[name].p).add(delta).toArray() });
      changed();
    } else moveBy(delta);
    dismissHint();
  } else if (drag.kind === 'stroke') {
    stroke.push({ ...at, ms: performance.now() });
    paintStroke();
  }
});

// The fingertip follows the pointer: the curl whose tip lands nearest to it on screen.
function curl(id, want) {
  const k = editKey();
  const was = k.parts[id].p[0];
  const most = info(id).limits?.move ?? 60;
  let best = was;
  let score = Infinity;
  for (let c = -most; c <= most; c += 1) {
    rig.update({ ...k.parts, [id]: { ...k.parts[id], p: [c, 0, 0] } }, time);
    const s = screen(rig.groups[id].position);
    const d = Math.hypot(s.x - want.x, s.y - want.y) + Math.abs(c - was) * 0.05;
    if (d < score) [best, score] = [c, d];
  }
  k.parts[id] = { ...k.parts[id], p: [best, 0, 0] };
  changed();
}

function release(e) {
  if (!pointers.delete(e.pointerId)) return;
  if (drag && drag.kind === 'stroke') finishStroke();
  if (pointers.size === 0) {
    drag = null;
    angleShown = null;
    showAngle();
    if (history[history.length - 1] === snapshot()) history.pop();
    if (motion) refresh();
  }
}
stage.addEventListener('pointerup', release);
stage.addEventListener('pointercancel', release);

function paintStroke() {
  ink.width = stage.clientWidth;
  ink.height = stage.clientHeight;
  const g = ink.getContext('2d');
  g.strokeStyle = '#ffd36a';
  g.lineWidth = 4;
  g.lineCap = g.lineJoin = 'round';
  g.beginPath();
  stroke.forEach((p, i) => (i ? g.lineTo(p.x, p.y) : g.moveTo(p.x, p.y)));
  g.stroke();
}

// One drawn line becomes up to five poses of the chosen part; how fast it was drawn becomes the timing.
function finishStroke() {
  ink.getContext('2d').clearRect(0, 0, ink.width, ink.height);
  setDrawing(false);
  const length = [0];
  for (let i = 1; i < stroke.length; i++) length.push(length[i - 1] + Math.hypot(stroke[i].x - stroke[i - 1].x, stroke[i].y - stroke[i - 1].y));
  const all = length[length.length - 1];
  if (all < 20 || !selected) return;
  look();
  remember();
  const start = editKey();
  const name = handle(start, selected);
  const t0 = time;
  const seconds = Math.min(4, Math.max(0.3, (stroke[stroke.length - 1].ms - stroke[0].ms) / 1000));
  const origin = tipAt(start, pathSource());
  const first = onPlane(stroke[0], origin);
  const count = Math.min(5, Math.max(2, Math.round(all / 70)));
  const before = [...motion.keys];
  const made = [];
  for (let n = 1; n <= count; n++) {
    let i = length.findIndex((l) => l >= all * n / count - 1e-6);
    if (i < 0) i = stroke.length - 1;
    const time_ = Math.round((t0 + seconds * n / count) * 100) / 100;
    const k = { t: time_, att: clone(start.att), parts: sample(before, time_).parts };
    // Keep the tilt and the hold of the starting pose.
    for (const p of Object.keys(k.parts)) if (p === name || parentOf(start.att, p) === name) k.parts[p] = clone(start.parts[p]);
    place(k, name, { p: V(start.parts[name].p).add(onPlane(stroke[i], origin).sub(first)).toArray() });
    made.push(k);
  }
  motion.keys = motion.keys.filter((k) => k.t <= t0 + EPS || k.t > t0 + seconds + EPS).concat(made).sort((a, b) => a.t - b.t);
  changed();
}

function zoom(factor) {
  if (eyeView()) stepDepth((factor - 1) * 0.5);
  else {
    const near_ = still() ? model.rig.orbit.radius : 0;
    orbit.radius = Math.min(near_ ? near_ * 2.5 : 8, Math.max(near_ ? near_ * 0.4 : model ? 0.35 : 1, orbit.radius * factor));
    draw();
  }
}
function stepDepth(metres) {
  if (!selected || !shown.parts[selected] || showBefore) return;
  const from = isEye() ? V(shown.parts[selected].p).normalize() : camera.getWorldDirection(new THREE.Vector3());
  moveBy(from.multiplyScalar(metres));
}

let wheelTimer = 0;
stage.addEventListener('wheel', (e) => {
  e.preventDefault();
  if (!motion) return;
  stop();
  if (!eyeView()) return zoom(1 + Math.sign(e.deltaY) * 0.08);
  if (showBefore) return;
  if (!wheelTimer) remember();
  clearTimeout(wheelTimer);
  wheelTimer = setTimeout(() => { wheelTimer = 0; }, 400);
  stepDepth(Math.sign(e.deltaY) * 0.012);
}, { passive: false });

// ---------- time ----------
let last = 0;
function tick(now) {
  if (!playing) return;
  time += Math.min(0.05, (now - last) / 1000) * (slow ? 0.25 : 1);
  last = now;
  const end = total(current().keys);
  if (time > end + (loop ? 0.3 : 0)) {
    if (loop) time = 0;
    else { time = end; stop(); }
  }
  draw();
  requestAnimationFrame(tick);
}
function play() {
  if (still() || total(current().keys) <= 0) return;
  playing = true;
  setDrawing(false);
  time = 0;
  last = performance.now();
  requestAnimationFrame(tick);
  refresh();
}
function stop() {
  if (!playing) return;
  playing = false;
  time = Math.min(time, total(current().keys));
  const close = current().keys.find((k) => Math.abs(k.t - time) < 0.1);
  if (close) time = close.t;
  refresh();
}
function jump(to) {
  stop();
  time = to;
  refresh();
}
// A game clip has its own length (often well under a second); the bar shows just that.
const span = () => (model ? total(current().keys) * 1.04 : Math.max(task.length || 0, 2, total(current().keys) + (playing ? 0 : 0.8)));

// The movement that ends at the current pose, or the one that contains the current moment.
function segment() {
  const i = motion.keys.findIndex((k) => k.t >= time - EPS);
  return i < 0 ? motion.keys.length - 1 : Math.max(1, i);
}
function setSpeed(seconds) {
  if (motion.keys.length < 2) return;
  edit(() => {
    const i = segment();
    const shift = motion.keys[i - 1].t + seconds - motion.keys[i].t;
    for (let n = i; n < motion.keys.length; n++) motion.keys[n].t = Math.round((motion.keys[n].t + shift) * 100) / 100;
    time = motion.keys[i].t;
  });
}
function deleteKey() {
  const i = keyAt(motion.keys, time);
  if (i < 0 || motion.keys.length < 2) return;
  edit(() => {
    motion.keys.splice(i, 1);
    const first = motion.keys[0].t;
    for (const k of motion.keys) k.t = Math.round((k.t - first) * 100) / 100;
    time = motion.keys[Math.max(0, i - 1)].t;
  });
}
// Poses the task came with and that are no longer on the bar.
const NEAR = 0.045;
const lost = () => original.keys.filter((o) => !o.h && !motion.keys.some((k) => !k.h && Math.abs(k.t - o.t) < NEAR));
function restorePose(pose) {
  if (!pose) return;
  edit(() => {
    motion.keys = motion.keys.filter((k) => Math.abs(k.t - pose.t) >= NEAR).concat(clone(pose)).sort((a, b) => a.t - b.t);
    time = pose.t;
  });
}
function undo() {
  look();
  if (!history.length) return;
  const was = JSON.parse(history.pop());
  motion = was.motion;
  ready = was.ready;
  time = Math.min(time, span());
  if (!partIds().includes(selected)) selected = partIds().find(movable);
  rebuild();
  storeDraft();
  autosave();
  refresh();
}

// ---------- blocks ----------
function addBlock(type) {
  if (motion.blocks.length >= 12) return;
  edit(() => {
    let n = 1;
    while (motion.blocks.some((b) => b.id === 'b' + n)) n++;
    const id = 'b' + n;
    motion.blocks.push({ id, type, name: t('block_' + type) + ' ' + n, color: COLORS[n % COLORS.length] });
    const size = isEye() ? 0.07 : 0.25;
    const at = isEye() ? [0, 0, -0.5] : [0, 0.15, -0.7 - 0.35 * ((n - 1) % 4)];   // on the floor, in front
    for (const k of motion.keys) k.parts[id] = part(at, [0, 0, 0], [size, size, size]);
    selected = id;
  });
  rebuild();
  refresh();
}
function removeBlock() {
  if (!motion.blocks.some((b) => b.id === selected) || partIds().length < 2) return;
  edit(() => {
    motion.blocks = motion.blocks.filter((b) => b.id !== selected);
    for (const k of motion.keys) delete k.parts[selected];
    selected = partIds().find(movable);
  });
  rebuild();
  refresh();
}
function scaleBlock(axis, factor) {
  const k = editKey();
  const s = k.parts[selected] && k.parts[selected].s;
  if (!s) return;
  k.parts[selected] = { ...k.parts[selected], s: s.map((v, i) => (axis < 0 || axis === i ? Math.min(2, Math.max(0.02, v * factor)) : v)) };
}

// ---------- panel ----------
function chips(box, items, value, pick) {
  const signature = JSON.stringify([items, value]);
  if (box.dataset.sig === signature) return;
  box.dataset.sig = signature;
  const focused = box.contains(document.activeElement) ? document.activeElement.dataset.value : null;
  box.textContent = '';
  for (const [v, label] of items) {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = label;
    b.dataset.value = v;
    b.setAttribute('aria-pressed', String(v === value));
    b.addEventListener('click', () => pick(v));
    box.append(b);
    if (v === focused) b.focus();
  }
}

function syncTime() {
  const keys = current().keys;
  const length = span();
  const scrub = $('scrub');
  scrub.max = String(length);
  scrub.value = String(time);
  $('clock').textContent = time.toFixed(model ? 2 : 1) + ' ' + t('seconds');
  const marks = $('marks');
  const chosen = keyAt(keys, time);
  const gone = lost();
  const signature = keys.map((k) => k.t + (k.h ? 'h' : '')).join() + '|' + length + '|' + chosen + '|' + gone.map((k) => k.t).join();
  if (marks.dataset.sig !== signature) {
    marks.dataset.sig = signature;
    marks.textContent = '';
    keys.filter((k) => !k.h).forEach((k, i) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = String(i + 1);
      b.style.left = (k.t / length * 100) + '%';
      b.setAttribute('aria-label', t('pose') + ' ' + (i + 1));
      b.setAttribute('aria-pressed', String(keys[chosen] === k));
      b.addEventListener('click', () => jump(k.t));
      marks.append(b);
    });
    for (const k of gone) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'lost';
      b.textContent = '↩';
      b.style.left = (k.t / length * 100) + '%';
      b.title = t('restore_pose');
      b.setAttribute('aria-label', t('restore_pose'));
      b.addEventListener('click', () => restorePose(k));
      marks.append(b);
    }
  }
}

function hintText() {
  if (drawing) return t('hint_draw');
  if (still()) return t('hint_grip');
  if (model) return t('hint_model');
  if (motion.keys.length < 3) return t('hint_first');
  return '';
}
function dismissHint() {
  if (motion.keys.length < 3) return;
  try { localStorage.setItem('motion-knows', '1'); } catch (error) { /* private mode */ }
}
function showHint() {
  let knows = false;
  try { knows = localStorage.getItem('motion-knows') === '1'; } catch (error) { /* private mode */ }
  const text = drawing ? t('hint_draw') : knows ? '' : hintText();
  $('hint').textContent = text;
  $('hint').hidden = !text || playing;
}

function refresh() {
  if (!motion) return;
  const view = current();
  if (!partIds().includes(selected)) selected = partIds().find(movable);
  const pose = sample(view.keys, time);
  const eye = isEye();
  const armed = !model && eye && motion.weapon !== 'none';
  $('holdBox').hidden = !armed || !movable('weapon');
  chips($('hold'), ['R', 'L', 'RL', 'none'].map((v) => [v, t('hold_' + v)]), pose.att.weapon, (v) => setAttach('weapon', v));
  $('magBox').hidden = !(armed && pose.parts.mag && movable('mag'));
  chips($('magHold'), ['W', 'L', 'R', 'none'].map((v) => [v, t('mag_' + v)]), pose.att.mag, (v) => setAttach('mag', v));
  $('pinBox').hidden = !(motion.scene === 'body' && selected && selected.startsWith('foot'));
  $('pin').setAttribute('aria-pressed', String(!!motion.pins[selected]));
  $('blockBox').hidden = !motion.blocks.some((b) => b.id === selected);
  $('addBox').hidden = task.blocks === false;
  $('turnBox').hidden = !selected || (!rotatable(selected) && !ringTarget());
  $('views').hidden = eye && !side;
  const target = ringTarget();
  $('turnBox').classList.toggle('model', !!model);
  $('ringBox').hidden = !target;
  $('sideView').hidden = !model || !eye;
  $('sideView').textContent = side ? t('eye_view') : t('side_view');
  $('restorePose').hidden = !lost().length;
  $('knife').hidden = !(target && (target.child || target.grip));
  $('knife').textContent = target?.grip ? t('hand_only') : model && model.info.Part_Mag ? t('weapon_only') : t('knife_only');
  $('knife').setAttribute('aria-pressed', String(knifeOnly));
  $('applyAll').hidden = !lastTurn || showBefore;
  const i = segment();
  const length = motion.keys.length > 1 ? motion.keys[i].t - motion.keys[i - 1].t : 0;
  $('speedBox').hidden = !!model || motion.keys.length < 2;          // a game clip keeps its timing
  document.querySelectorAll('[data-speed]').forEach((b) => b.setAttribute('aria-pressed', String(Math.abs(length - SPEEDS[b.dataset.speed]) < 0.005)));
  if (document.activeElement !== $('note')) $('note').value = motion.note;
  $('play').textContent = playing ? t('stop') : t('play');
  $('compare').textContent = showBefore ? t('now') : t('before');
  $('compare').setAttribute('aria-pressed', String(showBefore));
  $('slow').setAttribute('aria-pressed', String(slow));
  $('loop').setAttribute('aria-pressed', String(loop));
  $('drawPath').setAttribute('aria-pressed', String(drawing));
  $('undo').disabled = history.length === 0;
  const here = keyAt(motion.keys, time);
  $('delKey').disabled = here < 0 || motion.keys.length < 2 || !!motion.keys[here].h
    || (!!model && (here === 0 || here === motion.keys.length - 1));
  $('paste').disabled = !clipboard;
  $('done').textContent = ready ? t('done_sent') : t('done');
  const two = !!model?.followers.length;
  const fixed = two && !playing && fixedAt(model, time) && (model.followers.includes(selected) || selected === 'Part_Mag');
  const line = showBefore ? t('showing_before') : knifeOnly && !$('knife').hidden ? t(two ? 'hold_mode' : 'knife_mode')
    : repaired ? t(two ? 'hold_repaired' : 'knife_repaired') : fixed ? t('hold_handover') : '';
  $('knifeBack').textContent = t(two ? 'hold_back' : 'knife_back');
  $('tag').textContent = line;
  $('tag').hidden = !line;
  $('knifeBack').hidden = showBefore || !motion.keys.some((k) => k.slip?.length);
  showHint();
  showSaveState();
  draw();
}

function setDrawing(on) {
  drawing = on;
  stage.classList.toggle('draw', on);
}
function setMore(open) {
  $('more').hidden = !open;
  $('moreButton').setAttribute('aria-expanded', String(open));
}

// ---------- saving ----------
function showSaveState() {
  const el = $('status');
  let text = '';
  let kind = '';
  if (problem === 'nodb') [text, kind] = [t('no_store'), 'bad'];
  else if (problem) [text, kind] = [t(problem === 'load' ? 'load_failed' : problem), 'bad'];
  else if (saving) text = t('saving');
  else if (readId !== task.id) text = t('loading');
  else if (savedText === docText()) [text, kind] = [t('saved'), 'ok'];
  if (el.textContent !== text) el.textContent = text;
  el.className = kind;
  $('retry').hidden = !(problem === 'load' || problem === 'conflict');
  $('retry').textContent = problem === 'conflict' ? t('take_saved') : t('retry');
  $('done').disabled = !!problem && problem !== 'offline';
}

function documentNow() {
  return {
    ...exportMotion(motion),
    task: task.id,
    say: task.say || '',
    ready,
    start: exportKeys(original),
    unit: 'metres, seconds, degrees; x right, y up, z forward; rotation Unity order (z, x, y); eye scene: camera space',
    savedAt: new Date().toISOString(),
  };
}

function storeDraft() {
  try {
    localStorage.setItem(draftKey(), JSON.stringify({ doc: documentNow(), base: savedText }));
  } catch (error) { /* private mode: the work lives until the page closes */ }
}
function readDraft() {
  try {
    const d = JSON.parse(localStorage.getItem(draftKey()));
    return d && valid(d.doc) ? d : null;
  } catch (error) {
    return null;
  }
}

let saveTimer = 0;
function autosave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(save, 900);
}
async function save() {
  clearTimeout(saveTimer);
  if (!store || readId !== task.id || problem === 'conflict') return;
  if (saving) return autosave();
  const text = docText();
  if (text === savedText && problem !== 'offline') return;
  saving = true;
  showSaveState();
  const id = task.id;
  try {
    await store.set(id, documentNow());
    problem = '';
    if (id === task.id) { savedText = text; storeDraft(); }
  } catch (error) {
    console.error(error);
    problem = error.conflict ? 'conflict' : 'offline';
  }
  saving = false;
  showSaveState();
}
// After a failed save the page keeps trying and saves as soon as the store answers again.
setInterval(() => { if (problem === 'offline') save(); }, 4000);
window.addEventListener('beforeunload', (e) => { if (problem === 'offline') e.preventDefault(); });

// ---------- tasks ----------
function startMotion(file) {
  let m = file.motion && valid(file.motion) ? importMotion(file.motion) : null;
  if (!m) m = (BUILTIN[file.example] || BUILTIN.stab)();
  for (const b of m.blocks) b.name = b.name || t('block_' + b.type);
  return m;
}
let repaired = 0;     // keys of the opened work whose knife had left the hand
// Work saved by an earlier version could leave the knife beside the hand; it goes back, the arm stays as it was made.
const inHand = (m) => ({ m, moved: model ? m.keys.reduce((n, k) => n + (seat(model, k) ? 1 : 0), 0) : 0 });
function fromDoc(doc) {
  ({ m: motion, moved: repaired } = inHand(importMotion(doc)));
  ready = !!doc.ready;
}

let opening = 0;
async function open(id) {
  const mine = ++opening;
  clearTimeout(saveTimer);
  const file = (await readJson('data/tasks/' + id + '.json')) || { example: BUILTIN[id] ? id : 'stab' };
  let next = null;
  if (file.model && safePath(file.model) && safePath(file.clip)) {
    try {
      next = prepare(file.rig, await readJson('data/' + file.clip));
      next.glb = await loadGlb('data/' + file.model);
    } catch (error) {
      console.error(error);
      if (mine === opening) $('say').textContent = t('load_failed');
      return;
    }
  }
  if (mine !== opening) return;
  model = next;
  task = { ...file, id };
  original = startMotion(task);
  motion = clone(original);
  ready = false;
  readId = null;
  savedText = null;
  problem = store ? '' : 'nodb';
  history = [];
  side = false;
  knifeOnly = false;
  lastTurn = null;
  playing = false;
  showBefore = false;
  setDrawing(false);
  setMore(false);
  const draft = readDraft();
  if (draft) fromDoc(draft.doc);
  present();
  $('say').textContent = task.say || t('say_' + motion.scene);
  document.title = task.say || t('title');
  $('tasks').value = id;
  if (!store) return;
  const limit = setTimeout(() => { if (mine === opening && readId !== id) { problem = 'load'; showSaveState(); } }, 10000);
  try {
    const doc = await store.get(id);
    if (mine !== opening) return;
    const usable = doc && valid(doc) ? doc : null;
    if (usable && validKeys(usable.start)) original = { ...original, keys: importKeys(usable.start) };
    // A repair on opening is not a change of theirs: it is not written until they change something.
    const raw = usable ? JSON.stringify([exportMotion(importMotion(usable)), !!usable.ready]) : null;
    savedText = usable ? JSON.stringify([exportMotion(inHand(importMotion(usable)).m), !!usable.ready]) : null;
    readId = id;
    problem = '';
    // Unsaved work wins only if nothing newer was saved since it was made.
    const touched = history.length > 0;
    if (usable && !touched && !(draft && (draft.base === savedText || draft.base === raw))) { fromDoc(usable); present(); }
    else { refresh(); if (draft || touched) autosave(); }
  } catch (error) {
    if (mine !== opening) return;
    console.error(error);
    problem = 'load';
    showSaveState();
  } finally {
    clearTimeout(limit);
  }
}

function present() {
  const keys = motion.keys;
  time = keys[Math.min(1, keys.length - 1)].t;
  selected = partIds().find((p) => movable(p) && (p === 'handR' || !partIds().includes('handR'))) || partIds().find(movable);
  if (!isEye()) {
    [orbit.yaw, orbit.pitch] = VIEWS[task.view] || (motion.scene === 'body' ? VIEWS.side : [0.25, 0.25]);
    orbit.radius = 3.6;
    orbit.target.set(0, motion.scene === 'body' ? 0.85 : 0.6, -0.1);
  }
  if (model) {
    const marks = keys.filter((k) => !k.h);
    time = still() ? 0 : marks[Math.floor((marks.length - 1) / 2)].t;
  }
  document.body.classList.toggle('still', still());
  if (still() && model.rig.orbit) {
    // Start by looking at the hand from where the player's eye is.
    const [x, y, z] = model.rig.orbit.target;
    orbit.target.set(x, y, -z);
    orbit.radius = model.rig.orbit.radius;
    const from = orbit.target.clone().negate().normalize();
    orbit.yaw = Math.atan2(from.x, from.z);
    orbit.pitch = Math.asin(from.y);
  }
  rebuild();
  refresh();
}

// ---------- buttons ----------
$('play').addEventListener('click', () => (playing ? stop() : play()));
$('compare').addEventListener('click', () => {
  stop();
  showBefore = !showBefore;
  time = Math.min(time, total(current().keys));
  rebuild();
  refresh();
});
$('undo').addEventListener('click', undo);
$('moreButton').addEventListener('click', () => setMore($('more').hidden));
$('closeMore').addEventListener('click', () => { setMore(false); $('moreButton').focus(); });
$('done').addEventListener('click', () => {
  look();
  if (!ready) remember();
  ready = true;
  storeDraft();
  refresh();
  save();
});
$('retry').addEventListener('click', () => {
  if (problem === 'conflict') { try { localStorage.removeItem(draftKey()); } catch (error) { /* private mode */ } }
  open(task.id);
});
$('tasks').addEventListener('change', async (e) => {
  const id = e.target.value;
  await save();
  window.history.replaceState(null, '', '#' + id);   // a reload stays on this task
  open(id);
});
$('scrub').addEventListener('input', (e) => {
  stop();
  let v = Math.round(Number(e.target.value) * 100) / 100;
  const close = current().keys.find((k) => Math.abs(k.t - v) < 0.07);
  if (close) v = close.t;
  time = v;
  refresh();
});
$('slow').addEventListener('click', () => { slow = !slow; refresh(); });
$('loop').addEventListener('click', () => { loop = !loop; refresh(); });
document.querySelectorAll('[data-speed]').forEach((b) => b.addEventListener('click', () => setSpeed(SPEEDS[b.dataset.speed])));
$('delKey').addEventListener('click', deleteKey);
$('copyPose').addEventListener('click', () => { clipboard = sample(current().keys, time); refresh(); });
$('paste').addEventListener('click', () => {
  if (!clipboard) return;
  edit(() => {
    const k = editKey();
    for (const n of Object.keys(k.parts)) if (clipboard.parts[n]) k.parts[n] = clone(clipboard.parts[n]);
    k.att = { ...k.att, ...clone(clipboard.att) };
  });
});
$('drawPath').addEventListener('click', () => { look(); setDrawing(!drawing); setMore(false); refresh(); });
document.querySelectorAll('[data-depth]').forEach((b) => b.addEventListener('click', () => {
  look();
  remember();
  stepDepth(Number(b.dataset.depth) * (isEye() ? 0.02 : 0.05));
}));
// Spring sliders: they turn by the distance moved and return to the middle.
document.querySelectorAll('[data-turn]').forEach((el) => {
  let was = 0;
  let held = false;
  el.addEventListener('input', () => {
    look();
    if (!held) { remember(); held = true; }
    const value = Number(el.value);
    const axis = new THREE.Vector3(...[[1, 0, 0], [0, 1, 0]][el.dataset.turn]).applyQuaternion(camera.quaternion);
    turnBy(new THREE.Quaternion().setFromAxisAngle(axis, THREE.MathUtils.degToRad(value - was)));
    was = value;
  });
  el.addEventListener('change', () => { held = false; was = 0; el.value = '0'; });
});
$('pin').addEventListener('click', () => edit(() => {
  motion.pins[selected] = !motion.pins[selected];
  if (motion.pins[selected]) {
    const at = sample(motion.keys, time).parts[selected].p;
    for (const k of motion.keys) k.parts[selected].p = [at[0], 0.05, at[2]];
  }
}));
document.querySelectorAll('[data-add]').forEach((b) => b.addEventListener('click', () => addBlock(b.dataset.add)));
$('removeBlock').addEventListener('click', removeBlock);
document.querySelectorAll('[data-scale]').forEach((b) => b.addEventListener('click', () => {
  const [axis, factor] = b.dataset.scale.split(',').map(Number);
  edit(() => scaleBlock(axis, factor));
}));
$('note').addEventListener('input', (e) => {
  motion.note = e.target.value.slice(0, 1000);
  ready = false;
  storeDraft();
  autosave();
  $('done').textContent = t('done');
});
document.querySelectorAll('[data-view]').forEach((b) => b.addEventListener('click', () => {
  [orbit.yaw, orbit.pitch] = VIEWS[b.dataset.view];
  draw();
}));
$('restorePose').addEventListener('click', () => restorePose(lost().sort((a, b) => Math.abs(a.t - time) - Math.abs(b.t - time))[0]));
$('startOver').addEventListener('click', () => {
  edit(() => { motion = clone(original); time = motion.keys[0].t; });
  rebuild();
  refresh();
});
$('copy').addEventListener('click', async () => {
  const area = $('copyText');
  area.hidden = false;
  area.value = JSON.stringify(documentNow());
  try {
    await navigator.clipboard.writeText(area.value);
    $('copy').textContent = t('copied');
  } catch (error) {
    area.focus();
    area.select();
    $('copy').textContent = t('selected');
  }
  setTimeout(() => { $('copy').textContent = t('copy_numbers'); }, 2500);
});

document.addEventListener('keydown', (e) => {
  if (!motion || e.target.matches('input, textarea, select')) return;
  const move = { ArrowUp: [0, 1], ArrowDown: [0, -1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }[e.key];
  if (move) {
    e.preventDefault();
    look();
    remember();
    const step = isEye() ? 0.01 : 0.03;
    moveBy(new THREE.Vector3(move[0] * step, move[1] * step, 0).applyQuaternion(camera.quaternion));
  } else if (e.key === 'z' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    undo();
  } else if (e.key === 'Escape') {
    setMore(false);
  } else if (e.key === ' ' && !e.target.matches('button, summary')) {
    e.preventDefault();
    if (playing) stop();
    else play();
  }
});

// ---------- wrist ----------
$('knife').addEventListener('click', () => { knifeOnly = !knifeOnly; lastTurn = null; refresh(); });
$('applyAll').addEventListener('click', applyToAll);
$('knifeBack').addEventListener('click', () => edit(() => { knifeOnly = false; for (const k of motion.keys) delete k.slip; }));
$('sideView').addEventListener('click', () => {
  side = !side;
  if (side) {
    const target = ringTarget();
    orbit.target.copy(V(shown.parts[target ? target.limb.end : selected].p));
    [orbit.yaw, orbit.pitch, orbit.radius] = [Math.PI / 2, 0.1, 0.9];
  }
  rebuild();
  refresh();
});
// The same three turns as rows: a spring slider and steps of 5 degrees.
function ringRows() {
  for (const ring of RINGS) {
    const label = document.createElement('p');
    label.textContent = t('ring_' + ring.id);
    label.style.color = '#' + ring.color.toString(16).padStart(6, '0');
    const row = document.createElement('div');
    row.className = 'ringRow';
    const slider = document.createElement('input');
    Object.assign(slider, { type: 'range', min: '-120', max: '120', value: '0' });
    slider.id = 'ring_' + ring.id;
    slider.setAttribute('aria-label', label.textContent);
    let was = 0;
    let held = false;
    slider.addEventListener('input', () => {
      look();
      if (!held) { remember(); held = true; }
      turnAbout(ring.id, Number(slider.value) - was);
      was = Number(slider.value);
    });
    slider.addEventListener('change', () => { held = false; was = 0; slider.value = '0'; });
    const step = (degrees) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = (degrees > 0 ? '+' : '−') + Math.abs(degrees) + '°';
      b.dataset.step = ring.id + degrees;
      b.addEventListener('click', () => { look(); remember(); turnAbout(ring.id, degrees); });
      return b;
    };
    row.append(step(-5), slider, step(5));
    $('ringBox').append(label, row);
  }
}

// ---------- start ----------
async function start() {
  T = (await readJson('strings.en.json')) || {};
  Object.assign(T, (await readJson('data/strings.json')) || {});
  project = (await readJson('data/project.json')) || {};
  const index = await readJson('data/tasks.json');
  tasks = ((index && index.tasks) || []).filter((x) => /^[\w-]{1,64}$/.test(x.id));
  if (!tasks.length) tasks = [{ id: 'stab', title: t('title') }];
  document.documentElement.lang = t('lang');
  for (const el of document.querySelectorAll('[data-t]')) el.textContent = t(el.dataset.t);
  for (const el of document.querySelectorAll('[data-label]')) el.setAttribute('aria-label', t(el.dataset.label));
  ringRows();
  if (safePath(project.background)) $('bg').src = 'data/' + project.background;
  for (const x of tasks) $('tasks').append(new Option(x.title || x.id, x.id));
  $('tasks').hidden = tasks.length < 2;
  new ResizeObserver(layout).observe($('view'));
  try {
    store = await openStore();
  } catch (error) {
    console.error(error);
  }
  const asked = location.hash.slice(1);
  await open(tasks.some((x) => x.id === asked) ? asked : tasks[0].id);
  document.body.classList.add('started');
}
start();
