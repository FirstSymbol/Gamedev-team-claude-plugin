/* 3D screen: the shape built from levels and rings, the start form (our model) beside it. Own orbit controls. */
import * as THREE from './vendor/three.module.min.js';

const canvas = document.getElementById('three');
let renderer = null, scene, camera, content = null;
let yaw = .5, pitch = .15, zoom = 1, size = 1;
const target = new THREE.Vector3(), pointers = new Map();
let span = 0;

function init() {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setClearColor(0x14161a);
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(30, 1, .01, 1000);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x333a48, 2.2));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.position.set(2, 3, 4);
  camera.add(sun);
  scene.add(camera);
}

/* form x, y (back) and height h, mm -> scene metres with the front towards +Z. */
const vec = (x, y, h) => new THREE.Vector3(x / 1000, h / 1000, -y / 1000);

function loft(rings, colour, opacity) {
  const group = new THREE.Group();
  if (rings.length > 1) {
    const n = rings[0].length, index = [];
    for (let i = 0; i < rings.length - 1; i++) {
      for (let j = 0; j < n; j++) {
        const a = i * n + j, b = i * n + (j + 1) % n;
        index.push(a, b, a + n, b, b + n, a + n);
      }
    }
    const g = new THREE.BufferGeometry().setFromPoints(rings.flat());
    g.setIndex(index);
    g.computeVertexNormals();
    group.add(new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: colour, side: THREE.DoubleSide, roughness: .8,
      transparent: opacity < 1, opacity })));
  }
  const edge = new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: .35 * opacity });
  for (const r of rings) group.add(new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(r), edge));
  return group;
}

function build(shape, colour, opacity) {
  const group = new THREE.Group(), L = window.Levels;
  const levels = [...shape.levels].sort((a, b) => a.h - b.h);
  group.add(loft(levels.map(l => L.levelPath(l).map(([x, y]) => vec(x, y, l.h))), colour, opacity));
  for (const tube of shape.tubes) {
    group.add(loft(tube.rings.map(r => L.ringPath(r).map(([x, y, h]) => vec(x, y, h))), colour, opacity));
  }
  return group;
}

function render() {
  if (!renderer || canvas.hidden) return;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  renderer.setPixelRatio(window.devicePixelRatio || 1);
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  const tan = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const d = size / 2 / tan / Math.min(1, camera.aspect) * 1.15 / zoom;
  camera.position.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch))
    .multiplyScalar(d).add(target);
  camera.lookAt(target);
  renderer.render(scene, camera);
}

/* shape: the result to show; ours: the start form, or null. */
function show(shape, ours) {
  if (!renderer) init();
  if (content) {
    scene.remove(content);
    content.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); });
  }
  content = new THREE.Group();
  const mine = build(shape, 0x4da3ff, 1);
  content.add(mine);
  const box = new THREE.Box3().setFromObject(mine), dim = box.getSize(new THREE.Vector3());
  if (ours) {
    const other = build(ours, 0x8b929d, .85);
    other.position.x = Math.max(dim.x, dim.z) * 1.15;
    content.add(other);
  }
  scene.add(content);
  const all = new THREE.Box3().setFromObject(content), whole = all.getSize(new THREE.Vector3());
  all.getCenter(target);
  span = Math.max(whole.x, whole.y, whole.z);
  size = span;
  render();
}

function turn(dx, dy) {
  yaw -= dx * .01;
  pitch = Math.max(-1.45, Math.min(1.45, pitch + dy * .01));
  render();
}

function scale(k) {
  zoom = Math.max(.3, Math.min(8, zoom * k));
  render();
}

const gap = () => { const [a, b] = [...pointers.values()]; return Math.hypot(a.x - b.x, a.y - b.y) || 1; };
canvas.addEventListener('pointerdown', e => {
  e.preventDefault();
  canvas.focus();
  canvas.setPointerCapture(e.pointerId);
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
});
canvas.addEventListener('pointermove', e => {
  const last = pointers.get(e.pointerId);
  if (!last) return;
  const before = pointers.size === 2 ? gap() : 0;
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (pointers.size === 1) turn(e.clientX - last.x, e.clientY - last.y);
  else if (before) scale(gap() / before);
});
for (const type of ['pointerup', 'pointercancel']) canvas.addEventListener(type, e => pointers.delete(e.pointerId));
canvas.addEventListener('wheel', e => { e.preventDefault(); scale(Math.exp(-e.deltaY * .0015)); }, { passive: false });
canvas.addEventListener('keydown', e => {
  const step = { ArrowLeft: [15, 0], ArrowRight: [-15, 0], ArrowUp: [0, -15], ArrowDown: [0, 15] }[e.key];
  if (step) { e.preventDefault(); turn(...step); }
});

window.View3D = {
  show, render, zoom: scale,
  fit() { zoom = 1; yaw = .5; pitch = .15; render(); },
  face(angle) { yaw = angle; pitch = 0; render(); }
};
window.dispatchEvent(new Event('view3d-ready'));
