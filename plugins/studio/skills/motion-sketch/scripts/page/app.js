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
let future = [];         // what Undo took back, for Redo
let showWas = true;      // the thin outline of the original over the edited hand
let hover = null;        // what a press here would take
let pointer = null;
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
let rings = [];          // as drawn: {id, px, points (screen), depths, words}
let pinned = {};         // bend handles that are off the picture: {id: screen point on its edge}
let palm = null;         // the fingers' and the palm's directions in the hand's own frame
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

// What a held thing is called in the words: the magazine, a gun (two hands) or the knife.
const kindOf = (id) => (id === 'Part_Mag' ? 'mag' : model.followers.length ? 'gun' : 'knife');
// The point of a thing its rings are named by.
const pointOf = (id) => (info(id).tip ? localPoint(info(id).tip) : [0, 0.1, 0]);
// The hand the rings belong to and the part they turn.
function ringTarget() {
  if (!model || !selected || !shown) return null;
  const att = sample(current().keys, time).att;
  const limb = (model.rig.limbs || []).find((l) => l.end === selected || l.bend === selected || l.end === parentOf(att, selected));
  if (!limb) return null;
  const child = Object.keys(model.info).find((id) => model.info[id].lead && parentOf(att, id) === limb.end);
  // A hand on the weapon: the rings turn the weapon with both hands, or the hand alone under the switch.
  const grip = !child && onGun(att, limb.end);
  const part = grip ? (knifeOnly ? limb.end : att.on.weapon || limb.end) : knifeOnly && child ? child : limb.end;
  return { limb, child, grip, part };
}
// Where the fingers and the palm look, read from the bones of the model once.
function handFrame(limb) {
  if (palm && palm.id === limb.end) return palm;
  const node = info(limb.end).node || '';
  const at = (bone) => rig.byName[node.replace('Hand', bone)]?.getWorldPosition(new THREE.Vector3());
  const [wrist, index, middle, pinky] = [at('Hand'), at('Index1'), at('Middle1'), at('Pinky1')];
  if (!shown || !wrist || !index || !middle || !pinky || index === wrist) return null;
  const inverse = Q(shown.parts[limb.end].q).invert();
  const n = index.sub(wrist).cross(pinky.sub(wrist)).normalize();
  if (limb.end.endsWith('L')) n.negate();
  palm = { id: limb.end, f: middle.sub(wrist).normalize().applyQuaternion(inverse), n: n.applyQuaternion(inverse) };
  return palm;
}
const fingersOf = (parts, limb) => handFrame(limb)?.f.clone().applyQuaternion(Q(parts[limb.end].q));
const palmOf = (parts, limb) => handFrame(limb)?.n.clone().applyQuaternion(Q(parts[limb.end].q));
// Along the forearm, and the two ways a wrist bends; all turn about the hand.
function ringAxes(parts, limb) {
  const hand = parts[limb.end];
  const twist = V(hand.p).sub(V(parts[limb.bend].p)).normalize();
  const frame = handFrame(limb);
  const flex = frame ? fingersOf(parts, limb).cross(palmOf(parts, limb)) : new THREE.Vector3(0, 1, 0).applyQuaternion(Q(hand.q));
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
  $('applyAsk').hidden = true;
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
  el.style.left = angleShown.x + 'px';
  el.style.top = angleShown.y + 'px';
}
// Which ring is past what a person can do: the forearm's roll carries the palm a long way, so only the rest counts.
function strained(limb) {
  const s = strain(model, shown, time, limb);
  if (Math.abs(s.twist) > 165) return 'twist';
  if (s.swing > 70) {
    const axes = ringAxes(shown.parts, limb);
    return Math.abs(s.swingAxis.dot(axes.flex)) >= Math.abs(s.swingAxis.dot(axes.side)) ? 'flex' : 'side';
  }
  return s.elbow > 75 ? 'elbow' : null;
}
// The word for turning a ring the positive way, and the word for the other way.
function ringWords(id, axis, limb) {
  const f = fingersOf(shown.parts, limb);
  const n = palmOf(shown.parts, limb);
  if (!f) return ['', ''];
  const pair = (yes, a, b) => (yes ? [t(a), t(b)] : [t(b), t(a)]);
  const part = ringTarget()?.part;
  if (part !== limb.end) {
    // Only the knife turns: say where its blade goes, as seen.
    const blade = V(pointOf(part)).applyQuaternion(Q(shown.parts[part].q)).normalize();
    const goes = axis.clone().cross(blade);
    const x = goes.dot(new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion));
    const y = goes.dot(new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion));
    if (goes.length() < 0.35) return pair(axis.dot(blade) < 0, 'dir_cw', 'dir_ccw');
    const k = 'dir_' + kindOf(part);
    return Math.abs(y) >= Math.abs(x) ? pair(y >= 0, k + '_up', k + '_down') : pair(x >= 0, k + '_right', k + '_left');
  }
  if (id === 'twist') return pair(axis.clone().cross(n).y >= 0, 'dir_up', 'dir_down');
  if (id === 'flex') return pair(axis.clone().cross(f).dot(n) > 0, 'dir_flex', 'dir_extend');
  return pair(axis.clone().cross(f).dot(new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion)) >= 0, 'dir_right', 'dir_left');
}
const depthAt = (p) => -p.clone().applyMatrix4(camera.matrixWorldInverse).z;
// How many screen pixels a metre is at a point.
const perMetre = (p) => 1 / pixel(p);
const handRadius = () => (shown && ringTarget() ? 0.085 * perMetre(V(shown.parts[ringTarget().limb.end].p)) : 90);

function drawRings(target) {
  const centre = V(shown.parts[target.limb.end].p);
  // A hand near or past the edge (fetching a magazine): its rings move inside, where they can be reached.
  if (eyeView()) pullIn(centre, 110, 130);
  const axes = ringAxes(shown.parts, target.limb);
  const warn = strained(target.limb);
  const [w, h] = [stage.clientWidth, stage.clientHeight];
  // Smaller on a small picture, and pulled inside it when the hand is near an edge.
  const scale = Math.min(1.1, Math.max(0.62, h / 870));
  const room = RINGS[RINGS.length - 1].px * scale * 1.2 + 16;     // a circle near the edge is drawn wider than its radius
  const wrist = screen(centre);
  const middle = { x: Math.min(Math.max(wrist.x, room), Math.max(room, w - room)), y: Math.min(Math.max(wrist.y, room), Math.max(room, h - room)) };
  const moved = Math.hypot(middle.x - wrist.x, middle.y - wrist.y) > 2;
  const at = moved ? onPlane(middle, centre) || centre : centre;
  if (moved) {
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([centre, at]), new THREE.LineBasicMaterial({ color: 0xffffff, depthTest: false, transparent: true, opacity: 0.6 }));
    overlay.add(line);
    dots.push(line);
  }
  const unit = pixel(at);
  const hot = drag?.kind === 'ring3' ? drag.id : hover?.kind === 'ring3' ? hover.ring.id : null;
  for (const ring of RINGS) {
    const radius = ring.px * scale;
    const tube = hot === ring.id ? 4.6 : 2.4;
    const torus = new THREE.Mesh(new THREE.TorusGeometry(radius * unit, tube * unit, 6, 96), onTop(ring.color, hot && hot !== ring.id ? 0.4 : hot ? 1 : 0.92));
    torus.position.copy(at);
    torus.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), axes[ring.id]);
    torus.renderOrder = 3;
    overlay.add(torus);
    dots.push(torus);
    const world = [];
    for (let i = 0; i < 96; i++) {
      const a = i / 96 * Math.PI * 2;
      world.push(new THREE.Vector3(Math.cos(a), Math.sin(a), 0).multiplyScalar(radius * unit).applyQuaternion(torus.quaternion).add(at));
    }
    rings.push({ ...ring, px: radius, points: world.map(screen), depths: world.map(depthAt), world, torusAxis: axes[ring.id], centre: screen(at) });
  }
  const taken = [];
  for (const ring of rings) {
    const { points, depths, world } = ring;
    // The two arrows sit on the near half, off the hand, the knife and the other rings, inside the picture.
    let best = 0;
    let score = -Infinity;
    for (let i = 0; i < 96; i += 6) {
      const p = points[i];
      const free = !probe(p, 9).red && !probe(p, 9).blue;
      const inside = p.x > 70 && p.x < w - 70 && p.y > 30 && p.y < h - 30;
      const clear = (q) => Math.hypot(q.x - p.x, q.y - p.y);
      const crossed = [i, (i + 5) % 96, (i + 91) % 96].some((j) => rings.some((r) => r !== ring && r.points.some((q) => Math.hypot(q.x - points[j].x, q.y - points[j].y) < 14)));
      const value = (inside ? 8000 : 0) + (crossed ? 0 : 4000) + (free ? 2000 : 0) + (depths[i] <= depthAt(at) + 1e-3 ? 1000 : 0)
        + Math.min(120, ...taken.map(clear)) * 8 - p.y * 0.3 + p.x * 0.2;
      if (value > score) [best, score] = [i, value];
    }
    taken.push(points[best]);
    const words = ringWords(ring.id, ring.torusAxis, target.limb);
    const arrows = [1, -1].map((way, n) => {
      const i = (best + way * 5 + 96) % 96;
      const cone = new THREE.Mesh(coneGeo, onTop(ring.color));
      cone.position.copy(world[i]);
      cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), world[(i + way + 96) % 96].clone().sub(world[i]).normalize());
      cone.scale.setScalar(unit * (hot === ring.id ? 17 : 11));
      cone.renderOrder = 4;
      overlay.add(cone);
      dots.push(cone);
      return { at: points[i], word: words[n] };
    });
    ring.arrows = arrows;
    if (warn === ring.id) {
      const spot = new THREE.Mesh(dotGeo, onTop(0xff3b30));
      spot.position.copy(world[best]);
      spot.scale.setScalar(unit * 8);
      spot.renderOrder = 5;
      overlay.add(spot);
      dots.push(spot);
    }
  }
}
// The ring under the pointer and the screen direction that turns it forward there (works edge-on too).
function ringAt(pointer) {
  let best = null;
  for (const ring of rings) {
    ring.points.forEach((p, i) => {
      const d = Math.hypot(p.x - pointer.x, p.y - pointer.y);
      // Where two halves of a ring lie over each other, the near one is what the eye holds.
      const score = d + ring.depths[i] * 40;
      if (d <= 11 && (!best || score < best.score)) best = { score, ring, i };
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

// ---------- what is where on the picture ----------
// Flat copies of the picture: red the arm, blue the knife, green the original. They tell what is under the pointer,
// and give the thin outlines.
let mask = null;
const flat = (color) => new THREE.MeshBasicMaterial({ color, blending: THREE.AdditiveBlending, depthTest: false, depthWrite: false, transparent: true });
const flats = { arm: flat(0xff0000), knife: flat(0x0000ff), was: flat(0x00ff00) };
const outline = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
  transparent: true, depthTest: false, depthWrite: false,
  uniforms: { map: { value: null }, one: { value: null }, px: { value: new THREE.Vector2() }, was: { value: 0 }, hover: { value: 0 }, hand: { value: new THREE.Vector2() }, hand2: { value: new THREE.Vector2(-9999, -9999) }, radius: { value: 0 } },
  vertexShader: 'varying vec2 at; void main() { at = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
  fragmentShader: `uniform sampler2D map; uniform sampler2D one; uniform vec2 hand2; uniform vec2 px; uniform float was; uniform int hover; uniform vec2 hand; uniform float radius; varying vec2 at;
    void main() {
      vec3 c = texture2D(map, at).rgb; vec3 lo = c; vec3 hi = c;
      for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++) {
        vec3 n = texture2D(map, at + vec2(float(x), float(y)) * 2.0 * px).rgb; lo = min(lo, n); hi = max(hi, n);
      }
      bool near = distance(at / px, hand) < radius;
      float mine = texture2D(one, at).b; float round1 = 0.0;
      for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++) round1 = max(round1, texture2D(one, at + vec2(float(x), float(y)) * 2.0 * px).b);
      bool far = !near && distance(at / px, hand2) >= radius;
      if ((hover == 1 && mine < 0.5 && round1 > 0.5) || (((hover == 2 && near) || (hover == 3 && far)) && c.r < 0.5 && hi.r > 0.5)) { gl_FragColor = vec4(1.0, 0.92, 0.35, 1.0); return; }
      if (was > 0.5 && c.r < 0.5 && c.b < 0.5 && c.g > 0.5 && lo.g < 0.5) { gl_FragColor = vec4(0.56, 0.82, 1.0, 0.9); return; }
      discard;
    }`,
}));
outline.frustumCulled = false;

function paintMask(was) {
  const [w, h] = [stage.clientWidth, stage.clientHeight];
  if (!mask) mask = new THREE.WebGLRenderTarget(w, h, { depthBuffer: false });
  else if (mask.width !== w || mask.height !== h) mask.setSize(w, h);
  const paint = (root, material) => {
    const back = [];
    root.traverse((o) => { if (o.isMesh) { back.push([o, o.material]); o.material = material; } });
    renderer.render(root, camera);
    for (const [o, m] of back) o.material = m;
  };
  const colour = renderer.getClearColor(new THREE.Color());
  const alpha = renderer.getClearAlpha();
  renderer.setRenderTarget(mask);
  renderer.setClearColor(0x000000, 0);
  renderer.clear();
  renderer.autoClear = false;
  const handles = Object.values(rig.groups);
  for (const g of handles) g.visible = false;
  // Two hands: the arms without the gun, or a hand's outline would run round the whole gun.
  const things = model.followers.length ? rig.bodies.map(([, node]) => node) : [];
  for (const node of things) node.visible = false;
  paint(rig.root, flats.arm);
  for (const node of things) node.visible = true;
  for (const [, node] of rig.bodies) paint(node, flats.knife);
  for (const g of handles) g.visible = true;
  if (was) { ghost.root.visible = true; paint(ghost.root, flats.was); ghost.root.visible = false; }
  renderer.autoClear = true;
  renderer.setRenderTarget(null);
  renderer.setClearColor(colour, alpha);
}
let solo = null;    // the hovered thing alone, for its outline
function paintOne(name) {
  if (!solo) solo = new THREE.WebGLRenderTarget(mask.width, mask.height, { depthBuffer: false });
  else if (solo.width !== mask.width || solo.height !== mask.height) solo.setSize(mask.width, mask.height);
  const node = rig.bodies.find(([id]) => id === name)[1];
  // Things that hang on this one (the magazine in the gun) are left out; one it hangs on is not drawn anyway.
  const inside = [];
  node.traverse((o) => { if (o !== node && rig.bodies.some(([, other]) => other === o)) inside.push(o); });
  for (const o of inside) o.visible = false;
  const back = [];
  node.traverse((o) => { if (o.isMesh) { back.push([o, o.material]); o.material = flats.knife; } });
  const colour = renderer.getClearColor(new THREE.Color());
  const alpha = renderer.getClearAlpha();
  renderer.setRenderTarget(solo);
  renderer.setClearColor(0x000000, 0);
  renderer.clear();
  renderer.autoClear = false;
  renderer.render(node, camera);
  renderer.autoClear = true;
  renderer.setRenderTarget(null);
  renderer.setClearColor(colour, alpha);
  for (const [o, m] of back) o.material = m;
  for (const o of inside) o.visible = true;
  return solo.texture;
}
// Is the arm or the knife within r pixels of a point of the picture?
function probe(at, r) {
  const found = { red: false, blue: false };
  if (!mask) return found;
  const x0 = Math.max(0, Math.round(at.x) - r);
  const y0 = Math.max(0, mask.height - 1 - Math.round(at.y) - r);
  const w = Math.min(mask.width, Math.round(at.x) + r + 1) - x0;
  const h = Math.min(mask.height, mask.height - Math.round(at.y) + r) - y0;
  if (w < 1 || h < 1) return found;
  const data = new Uint8Array(w * h * 4);
  renderer.readRenderTargetPixels(mask, x0, y0, w, h, data);
  for (let i = 0; i < data.length; i += 4) {
    if (data[i] > 127) found.red = true;
    if (data[i + 2] > 127) found.blue = true;
  }
  return found;
}
function paintOutline(was) {
  const u = outline.material.uniforms;
  const held = drag ? null : hover;
  const target = ringTarget();
  let mode = 0;
  if (held?.kind === 'part') mode = model.info[held.name].lead ? 1 : model.reach[held.name] ? 3 : 2;
  if (mode === 2 && !knifeOnly) mode = 2;
  if (!was && !mode) return;
  u.map.value = mask.texture;
  u.px.value.set(1 / mask.width, 1 / mask.height);
  u.was.value = was ? 1 : 0;
  u.hover.value = mode;
  if (target) {
    // With two hands the outline goes round the one under the pointer.
    const ends = (model.rig.limbs || []).map((l) => l.end);
    const at = (id) => { const c = screen(rig.groups[id].position); return [c.x, mask.height - c.y]; };
    const first = mode === 2 && ends.includes(held.name) ? held.name : target.limb.end;
    const second = mode === 3 && ends.find((id) => id !== first);
    u.hand.value.set(...at(first));
    u.hand2.value.set(...(second ? at(second) : [-9999, -9999]));
    u.radius.value = handRadius();
  }
  u.one.value = mode === 1 && rig.bodies.length > 1 ? paintOne(held.name) : mask.texture;
  renderer.autoClear = false;
  renderer.render(outline, camera);
  renderer.autoClear = true;
}

// A handle that is off the picture stays on its edge, with an arrow toward where it is.
function pinHandles() {
  pinned = {};
  if (!model || playing) return;
  const [w, h] = [stage.clientWidth, stage.clientHeight];
  for (const id of Object.keys(model.reach)) {
    const g = rig.groups[id];
    if (!g || !shown.parts[id]) continue;
    const seen = g.position.clone().applyMatrix4(camera.matrixWorldInverse);
    const s = seen.z < -0.05 ? screen(g.position) : { x: w / 2 + seen.x * w * 9, y: h / 2 - seen.y * h * 9 };
    const inside = s.x >= 24 && s.x <= w - 24 && s.y >= 24 && s.y <= h - 24;
    g.visible = inside;
    if (inside) continue;
    const at = { x: Math.min(w - 30, Math.max(30, s.x)), y: Math.min(h - 30, Math.max(30, s.y)) };
    pinned[id] = at;
    const through = V(shown.parts[model.rig.limbs.find((l) => l.bend === id).end].p);
    const world = onPlane(at, through);
    const away = onPlane({ x: at.x + Math.sign(s.x - at.x) * 20, y: at.y + Math.sign(s.y - at.y) * 20 }, through);
    if (!world || !away) continue;
    const dotm = new THREE.Mesh(dotGeo, onTop(0xd9a441));
    dotm.position.copy(world);
    dotm.scale.setScalar(pixel(world) * 11);
    const cone = new THREE.Mesh(coneGeo, onTop(0xffffff));
    cone.position.copy(world).lerp(away, 0.8);
    cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), away.clone().sub(world).normalize());
    cone.scale.setScalar(pixel(world) * 14);
    overlay.add(dotm, cone);
    dots.push(dotm, cone);
  }
}

// The words of the ring under the pointer, at its arrows; the name of the part otherwise; the strain sentence below.
function showWords() {
  const ring = !playing && !showBefore && (drag?.kind === 'ring3' ? rings.find((r) => r.id === drag.id) : hover?.kind === 'ring3' ? rings.find((r) => r.id === hover.ring.id) : null);
  ['dirA', 'dirB'].forEach((id, n) => {
    const el = $(id);
    el.hidden = !ring;
    if (!ring) return;
    el.textContent = ring.arrows[n].word;
    // Each word outward from the other arrow, so that the two never cross.
    const [mine, other] = [ring.arrows[n].at, ring.arrows[1 - n].at];
    const left = mine.x < other.x || (mine.x === other.x && n === 1);
    el.style.left = Math.min(stage.clientWidth - el.offsetWidth - 4, Math.max(4, mine.x + (left ? -el.offsetWidth - 10 : 12))) + 'px';
    el.style.top = Math.min(stage.clientHeight - 32, Math.max(4, mine.y - (mine.y <= other.y ? 30 : 4))) + 'px';
  });
  const target = ringTarget();
  const warn = !!target && !showBefore && !playing && !!strained(target.limb);
  $('strain').hidden = !warn;
  $('strain').textContent = warn ? t('strain') : '';
}

function drawPath() {
  for (const d of dots) if (d.geometry !== dotGeo && d.geometry !== coneGeo) d.geometry.dispose();
  rings = [];
  overlay.clear();
  if (pathLine) { pathLine.geometry.dispose(); pathLine.material.dispose(); pathLine = null; }
  for (const c of dots) c.material.dispose();
  dots = [];
  pinHandles();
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
  let was = false;
  if (model) {
    // The outline is the game's own animation at the same moment; never in the way of a drag or of playback.
    const own = sample(original.keys, time).parts;
    was = showWas && !showBefore && !playing && !drag && Object.entries(own).some(([id, s]) => V(s.p).distanceTo(V(shown.parts[id].p)) > 0.002
      || Q(s.q).angleTo(Q(shown.parts[id].q)) > 0.02);
    if (was) ghost.update(own, time);
    ghost.root.visible = false;
    handFrame(model.rig.limbs[0]);
    paintMask(was);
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
  if (model) { paintOutline(was); showWords(); }
  syncTime();
}

// From the eyes a handle can be outside the picture (the elbows, below): it waits at the edge, where it can be grabbed.
function keepInFrame() {
  const made = [];
  for (const [id, g] of Object.entries(rig.groups)) {
    if (model.reach[id]) continue;     // elbows wait at the edge: see pinHandles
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
  if (i < 0) {
    const close = motion.keys.find((k) => Math.abs(k.t - time) <= 0.021);
    if (close) { time = close.t; i = keyAt(motion.keys, time); }
  }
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
  future = [];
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
  if (knifeOnly && (info(name).lead || model.followers.includes(name))) return name;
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

// The thing under the pointer (the smallest first). A nearer hand wins over a gun it covers; a lone knife is always taken.
function bodyAt(at, r) {
  const bodies = rig.bodies.filter(([id]) => movable(id));
  if (rig.bodies.length < 2) return bodies[0]?.[0] || null;
  const owned = new Set(rig.bodies.map(([, node]) => node));
  const inThing = (o) => { for (let p = o; p; p = p.parent) if (owned.has(p)) return true; return false; };
  for (const [ox, oy] of [[0, 0], [r, 0], [-r, 0], [0, r], [0, -r]]) {
    cast({ x: at.x + ox, y: at.y + oy });
    for (const [id, node] of bodies) {
      const on = ray.intersectObject(node, true)[0];
      if (!on) continue;
      const over = ray.intersectObject(rig.root, true).find((h) => h.object.isSkinnedMesh && !inThing(h.object));
      return over && over.distance < on.distance - 0.004 ? null : id;
    }
  }
  return null;
}

function hit(at, finger) {
  const reach = finger ? 24 : 13;
  if (model) {
    const away = (n) => { const s = pinned[n] || screen(rig.groups[n].position); return Math.hypot(s.x - at.x, s.y - at.y); };
    const found = Object.keys(rig.groups).filter(movable).sort((a, b) => away(a) - away(b))[0];
    // A dot first, then the knife anywhere on it, then the hand; rings only on their own line clear of both.
    if (found && away(found) <= (finger ? 24 : pinned[found] ? 24 : 15)) return { kind: 'part', name: found };
    const under = probe(at, finger ? 14 : 6);
    const thing = under.blue ? bodyAt(at, finger ? 14 : 6) : null;
    if (thing) return { kind: 'part', name: thing };
    const arm = probe(at, 1).red;
    const limbs = arm ? model.rig.limbs || [] : [];
    const hand = limbs.map((l) => l.end).filter((id) => movable(id) && away(id) <= handRadius()).sort((a, b) => away(a) - away(b))[0];
    if (hand) return { kind: 'part', name: hand };
    const onRing = ringAt(at);
    if (onRing) return onRing;
    // The forearm: of two, the one whose line from the wrist passes nearer to the pointer.
    const off = (l) => {
      const [a, b] = [l.end, l.bend].map((id) => screen(V(shown.parts[id].p)));
      const [x, y] = [b.x - a.x, b.y - a.y];
      const u = Math.min(1, Math.max(0, ((at.x - a.x) * x + (at.y - a.y) * y) / (x * x + y * y || 1)));
      return Math.hypot(a.x + x * u - at.x, a.y + y * u - at.y);
    };
    const bend = limbs.filter((l) => movable(l.bend)).sort((a, b) => off(a) - off(b))[0];
    if (bend) return { kind: 'part', name: bend.bend };
    if (found && away(found) <= (finger ? 50 : 30)) return { kind: 'part', name: found };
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
  hover = null;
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
    // A handle pinned to the edge is moved on the hand's plane.
    if (pinned[h.name]) drag.through = V(pose.parts[model.rig.limbs.find((l) => l.bend === h.name).end].p);
  }
  if (drag.kind === 'move') drag.last = onPlane(at, drag.through);
  refresh();
});

stage.addEventListener('pointermove', (e) => {
  const was = pointers.get(e.pointerId);
  if (!pointers.size && e.pointerType === 'mouse') point(at_(e));
  if (!was || !drag) return;
  stage.style.cursor = drag.kind === 'move' || drag.kind === 'ring3' ? 'grabbing' : '';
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
    shown = sample(motion.keys, time);
    angleShown = { text: `${knifeOnly && !$('knife').hidden ? $('knife').textContent : t('ring_' + drag.id)}: ${drag.total > 0 ? '+' : ''}${Math.round(drag.total)}°`,
      x: at.x + 18, y: at.y + 18 };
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
    stage.style.cursor = '';
    angleShown = null;
    showAngle();
    if (history[history.length - 1] === snapshot()) history.pop();
    if (motion) refresh();
  }
}
// Before a press: light up what would be taken and say what it does.
let pointing = 0;
function point(at) {
  pointer = at;
  if (pointing) return;
  pointing = requestAnimationFrame(() => {
    pointing = 0;
    if (!model || !motion || drag || playing || drawing) return;
    const h = pointer && hit(pointer, false);
    const key = (x) => (x ? x.kind + (x.name || x.ring?.id || '') : '');
    const changedHover = key(h) !== key(hover);
    hover = h;
    stage.style.cursor = !h ? (eyeView() ? 'default' : '') : h.kind === 'part' ? 'move' : h.kind === 'dot' ? 'pointer' : 'grab';
    let text = '';
    if (h?.kind === 'part') {
      text = t(info(h.name).lead ? `hover_${{ mag: 'mag', gun: 'weapon', knife: 'knife' }[kindOf(h.name)]}${knifeOnly ? '_only' : ''}` : model.reach[h.name] ? 'hover_elbow' : 'hover_hand');
    }
    angleShown = text ? { text, x: pointer.x + 18, y: pointer.y + 18 } : null;
    showAngle();
    if (changedHover) draw();
  });
}
stage.addEventListener('pointerleave', () => { if (drag) return; pointer = null; hover = null; angleShown = null; showAngle(); draw(); });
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
  const close = current().keys.find((k) => Math.abs(k.t - time) <= 0.021);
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
    const [gone] = motion.keys.splice(i, 1);
    const first = motion.keys[0].t;
    for (const k of motion.keys) k.t = Math.round((k.t - first) * 100) / 100;
    const was = gone.t - first;
    const poses = motion.keys.filter((k) => !k.h);
    time = poses.reduce((a, b) => (Math.abs(b.t - was) < Math.abs(a.t - was) ? b : a)).t;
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
  future.push(snapshot());
  restore(history.pop());
}
function redo() {
  look();
  if (!future.length) return;
  history.push(snapshot());
  restore(future.pop());
}
function restore(text) {
  const was = JSON.parse(text);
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
  $('knife').textContent = target?.grip ? t('hand_only') : target?.child ? t({ mag: 'mag_only', gun: 'weapon_only', knife: 'knife_only' }[kindOf(target.child)]) : '';
  $('knife').setAttribute('aria-pressed', String(knifeOnly));
  $('applyAll').hidden = !lastTurn || showBefore;
  if ($('applyAll').hidden) $('applyAsk').hidden = true;
  $('showWas').hidden = !model;
  $('showWas').setAttribute('aria-pressed', String(showWas));
  $('redo').disabled = future.length === 0;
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
  future = [];
  hover = null;
  palm = null;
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
$('redo').addEventListener('click', redo);
$('showWas').addEventListener('click', () => { showWas = !showWas; refresh(); });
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
  const close = current().keys.find((k) => Math.abs(k.t - v) <= 0.021);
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
  future = [];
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
  } else if (e.key.toLowerCase() === 'z' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    if (e.shiftKey) redo();
    else undo();
  } else if (e.key.toLowerCase() === 'y' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    redo();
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
$('applyAll').addEventListener('click', () => { $('applyAsk').hidden = false; $('applyNo').focus(); });
$('applyYes').addEventListener('click', applyToAll);
$('applyNo').addEventListener('click', () => { $('applyAsk').hidden = true; });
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
